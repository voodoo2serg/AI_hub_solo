"""Only the existing RAGA owns retrieval. Hub always rechecks canonical source heads."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from fastapi import HTTPException
from sqlalchemy import select
from hub.control import table
from hub.vault import Vault

class KnowledgeGateway:
    def __init__(self,control,transport=None):
        self.control=control;self.store=control.store;self.transport=transport
    def config(self,workspace):
        url=os.getenv("HUB_RAGA_URL","http://raga-backend:8000").rstrip("/");u=urlsplit(url)
        if u.scheme!="http" or u.hostname not in {"raga-backend","127.0.0.1","localhost"} or u.port!=8000 or u.path or u.username or u.password or u.query or u.fragment:raise HTTPException(503,"raga_endpoint_forbidden")
        credentials=Vault(self.control).read(workspace,"raga")
        if credentials is None:
            try:credentials=json.loads(Path(os.environ["HUB_RAGA_CREDENTIALS_FILE"]).read_text())[workspace]
            except (OSError,ValueError,TypeError,KeyError):raise HTTPException(503,"knowledge_not_configured") from None
        token=credentials.get("token")
        if not isinstance(token,str) or len(token)<16:raise HTTPException(503,"knowledge_not_configured")
        return url,token
    async def call(self,workspace,path,payload):
        url,token=self.config(workspace)
        try:
            async with httpx.AsyncClient(trust_env=False,follow_redirects=False,timeout=10,transport=self.transport) as client:
                response=await client.post(url+"/api/hub/v1/"+path,json=payload,headers={"X-Service-Token":token})
                response.raise_for_status()
                if len(response.content)>150000:raise HTTPException(503,"retrieval_limit")
                return response.json()
        except (httpx.HTTPError,ValueError):raise HTTPException(503,"knowledge_unavailable") from None
    def active_sources(self,db,p):
        out={}
        for m in self.control.memory_list(db,p,True):
            out[m["head_id"]]={"id":m["id"],"version":m["head_id"],"hash":hashlib.sha256(m["text"].encode()).hexdigest(),"revision":m["revision"],"actor":m["owner"],"visibility":m["visibility"],"text":m["text"],"title":"Утверждённая заметка"}
        items=table("knowledge_items");vers=table("knowledge_versions")
        for r in db.execute(select(items,vers.c.hash,vers.c.text,vers.c.title).join(vers,vers.c.id==items.c.head_id).where(items.c.workspace==p.workspace,items.c.scope.in_(p.grants or (p.scope,)),items.c.state=="ACTIVE")).mappings():
            out[r["head_id"]]={"id":r["id"],"version":r["head_id"],"hash":r["hash"],"revision":r["revision"],"actor":r["owner"],"visibility":"workspace","text":r["text"],"title":r["title"]}
        return out
    async def search(self,p,query,limit=3):
        from hub.policy import clean
        clean(query,self.control.settings.production(p))
        with self.store.engine.begin() as db:
            self.control.ensure(db,p);sources=self.active_sources(db,p)
        if len(sources)>100:raise HTTPException(413,"retrieval_scope_limit")
        if not sources:return []
        result=await self.call(p.workspace,"search",{"workspace":p.workspace,"actor":p.actor,"query":query,"limit":limit,"allowed_versions":list(sources)})
        # A stale/malicious projection cannot reactivate knowledge or forge provenance.
        with self.store.engine.connect() as db:current=self.active_sources(db,p)
        out=[]
        for row in result.get("items",[]):
            if not isinstance(row,dict):raise HTTPException(503,"invalid_retrieval")
            source=current.get(row.get("source_version"))
            if not source or row.get("source_id")!=source["id"] or row.get("source_hash")!=source["hash"] or row.get("revision")!=source["revision"]:continue
            text=row.get("text");sha=row.get("chunk_hash")
            if not isinstance(text,str) or len(text)>1000 or text not in source["text"] or hashlib.sha256(text.encode()).hexdigest()!=sha:raise HTTPException(503,"invalid_retrieval")
            clean(text,self.control.settings.production(p));out.append({**row,"text":text})
        return out[:limit]
    async def sync(self,p,source):
        payload={"workspace":p.workspace,"actor":source["actor"],"source_id":source["id"],"source_version":source["version"],"revision":source["revision"],"source_hash":source["hash"],"visibility":source["visibility"],"active":source.get("active",True),"title":source["title"],"text":source["text"] if source.get("active",True) else ""}
        return await self.call(p.workspace,"projection",payload)
