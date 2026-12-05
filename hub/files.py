"""Staged writes, quarantine and reconciliation; original objects are never public."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from fastapi import HTTPException
from sqlalchemy import insert, select, update
from hub.db import uid
from hub.control import table, need, lock, digest
from hub.policy import clean
from hub.storage import Keyring, PrivateS3, MAX_FILE
from hub.scanner import ClamdScanner

class Files:
    def __init__(self,control,backend=None,keyring=None,scanner=None):
        self.control=control;self.store=control.store;self.backend=backend;self.keyring=keyring;self.scanner=scanner or ClamdScanner()
    def crypto(self):return self.keyring or Keyring()
    def objects(self,p):
        from hub.vault import Vault
        return self.backend or PrivateS3(Vault(self.control).read(p.workspace,'storage'))
    @staticmethod
    def extract(data,name,production=False):
        ext=name.rsplit(".",1)[-1].lower()
        if ext not in {"txt","md","json","pdf","docx"}:raise HTTPException(422,"quarantined_file")
        env={"PYTHONDONTWRITEBYTECODE":"1","PYTHONIOENCODING":"utf-8","PYTHONPATH":str(Path(__file__).resolve().parents[1])}
        try:
            result=subprocess.run([sys.executable,"-m","hub.extractor",ext],input=data,capture_output=True,timeout=5,env=env)
            if result.returncode or len(result.stdout)>500000:raise ValueError()
            text=json.loads(result.stdout)["text"];clean(text,production)
            return text
        except (ValueError,OSError,KeyError,subprocess.TimeoutExpired):raise HTTPException(422,"quarantined_file") from None
    async def upload(self,p,data,name,confirmed):
        need(p,"knowledge.manage")
        if confirmed is not True and not self.control.settings.production(p):raise HTTPException(422,"synthetic_confirmation_required")
        if not 0<len(data)<=MAX_FILE or not isinstance(name,str) or not name or len(name)>150 or "/" in name or "\\" in name or "\x00" in name:raise HTTPException(413,"file_limit")
        clean(name,self.control.settings.production(p));crypto=self.crypto();backend=self.objects(p)
        fid=uid();sha=hashlib.sha256(data).hexdigest();key="hub/"+hashlib.sha256(p.workspace.encode()).hexdigest()+"/"+fid
        key_id,cipher=crypto.seal(data,"hub-file:"+p.workspace+":"+fid+":"+sha)
        with self.store.engine.begin() as db:
            lock(db);self.control.ensure(db,p)
            db.execute(insert(table("files")).values(id=fid,workspace=p.workspace,scope=p.scope,owner=p.actor,name=name,hash=sha,size=len(data),media_type="application/octet-stream",object_key=key,key_id=key_id,state="STAGED",created=time.time()))
            self.control.emit(db,p,"file.staged",fid)
        try:
            await backend.put(key,cipher)
            await self.scanner.scan(data)
            text=self.extract(data,name,True) if self.control.settings.production(p) else self.extract(data,name);state="READY"
        except HTTPException as error:
            with self.store.engine.begin() as db:
                db.execute(update(table("files")).where(table("files").c.id==fid,table("files").c.state=="STAGED").values(state="QUARANTINED" if error.status_code==422 else "STAGED",reason=str(error.detail)[:80]))
                self.control.emit(db,p,"file.quarantined" if error.status_code==422 else "file.storage_pending",fid)
            if error.status_code==422:return {"id":fid,"state":"QUARANTINED"}
            raise
        with self.store.engine.begin() as db:
            db.execute(update(table("files")).where(table("files").c.id==fid,table("files").c.state=="STAGED").values(state=state,reason=None if state=="READY" else "quarantined_file"))
            self.control.emit(db,p,"file.ready",fid)
        return {"id":fid,"state":state,"hash":sha,"size":len(data)}
    def owned(self,db,p,fid,ready=True):
        row=db.execute(select(table("files")).where(table("files").c.id==fid,table("files").c.workspace==p.workspace,table("files").c.scope.in_(p.grants or (p.scope,)))).mappings().first()
        if not row or (row["owner"]!=p.actor and "knowledge.manage" not in p.caps):raise HTTPException(404,"file_not_found")
        if ready and row["state"]!="READY":raise HTTPException(409,"file_not_ready")
        return row
    async def read(self,p,fid):
        with self.store.engine.begin() as db:
            row=dict(self.owned(db,p,fid));self.control.emit(db,p,"file.downloaded",fid)
        cipher=await self.objects(p).get(row["object_key"])
        data=self.crypto().open(row["key_id"],cipher,"hub-file:"+p.workspace+":"+fid+":"+row["hash"])
        if len(data)!=row["size"] or hashlib.sha256(data).hexdigest()!=row["hash"]:raise HTTPException(503,"object_integrity_failed")
        return data,row["name"]
    async def reconcile(self,p,fid):
        need(p,"knowledge.manage")
        with self.store.engine.connect() as db:row=dict(self.owned(db,p,fid,False))
        if row["state"]!="STAGED":return {"id":fid,"state":row["state"]}
        cipher=await self.objects(p).get(row["object_key"])
        data=self.crypto().open(row["key_id"],cipher,"hub-file:"+p.workspace+":"+fid+":"+row["hash"])
        if len(data)!=row["size"] or hashlib.sha256(data).hexdigest()!=row["hash"]:raise HTTPException(503,"object_integrity_failed")
        try:
            await self.scanner.scan(data)
            self.extract(data,row["name"],True) if self.control.settings.production(p) else self.extract(data,row["name"]);state="READY"
        except HTTPException as error:
            if error.status_code!=422:raise
            state="QUARANTINED"
        with self.store.engine.begin() as db:
            db.execute(update(table("files")).where(table("files").c.id==fid,table("files").c.state=="STAGED").values(state=state,reason=None if state=="READY" else "quarantined_file"))
            self.control.emit(db,p,"file.reconciled",fid)
        return {"id":fid,"state":state}
    def revoke(self,p,fid):
        need(p,"knowledge.manage")
        with self.store.engine.begin() as db:
            lock(db);self.owned(db,p,fid,False)
            db.execute(update(table("files")).where(table("files").c.id==fid).values(state="REVOKED"))
            items=table("knowledge_items");versions=table("knowledge_versions")
            for row in db.execute(select(items).join(versions,versions.c.id==items.c.head_id).where(versions.c.file_id==fid,items.c.workspace==p.workspace,items.c.state.in_(["ACTIVE","PENDING"]))).mappings():
                db.execute(update(items).where(items.c.id==row["id"]).values(state="REVOKED",revision=row["revision"]+1))
                self.control.emit(db,p,"knowledge.revoked",row["id"])
            self.control.bump(db,p);self.control.emit(db,p,"file.revoked",fid)
        return {"id":fid,"state":"REVOKED"}
