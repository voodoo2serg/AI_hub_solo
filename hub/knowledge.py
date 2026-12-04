"""Publishing is explicit. Failed projections remain pending and never become trusted context."""
import hashlib
import time
from fastapi import HTTPException
from sqlalchemy import select, insert, update
from hub.db import uid
from hub.control import table, need, lock
from hub.policy import clean

class Knowledge:
    def __init__(self,runtime,files):self.runtime=runtime;self.control=runtime.control;self.store=runtime.store;self.files=files
    async def publish(self,p,data,iid,expected):
        need(p,"knowledge.manage")
        if set(data)!={"file_id","title"} or not isinstance(data["title"],str) or not 1<=len(data["title"])<=150:raise HTTPException(422,"invalid_document")
        clean(data["title"],self.control.settings.production(p));raw,name=await self.files.read(p,data["file_id"])
        await self.files.scanner.scan(raw)
        text=self.files.extract(raw,name,True) if self.control.settings.production(p) else self.files.extract(raw,name)
        sha=hashlib.sha256(text.encode()).hexdigest()
        with self.store.engine.begin() as db:
            lock(db);self.control.ensure(db,p);items=table("knowledge_items");vers=table("knowledge_versions")
            if iid:
                old=db.execute(select(items).where(items.c.id==iid,items.c.workspace==p.workspace,items.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
                if not old:raise HTTPException(404,"knowledge_not_found")
                if old["revision"]!=expected:raise HTTPException(409,"version_conflict")
                rev=expected+1
            else:
                iid=uid();rev=1
                db.execute(insert(items).values(id=iid,workspace=p.workspace,scope=p.scope,owner=p.actor,head_id=None,revision=0,state="PENDING"))
            vid=uid();db.execute(insert(vers).values(id=vid,item_id=iid,file_id=data["file_id"],revision=rev,title=data["title"],text=text,hash=sha,actor=p.actor,created=time.time()))
            db.execute(update(items).where(items.c.id==iid).values(head_id=vid,revision=rev,state="PENDING"))
            self.control.bump(db,p);self.control.emit(db,p,"knowledge.publish_requested",iid,{"version":vid})
        return {"id":iid,"revision":rev,"state":"PENDING"}
    def revoke(self,p,iid,expected):
        need(p,"knowledge.manage")
        with self.store.engine.begin() as db:
            lock(db);t=table("knowledge_items")
            row=db.execute(select(t).where(t.c.id==iid,t.c.workspace==p.workspace,t.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
            if not row:raise HTTPException(404,"knowledge_not_found")
            if row["revision"]!=expected:raise HTTPException(409,"version_conflict")
            db.execute(update(t).where(t.c.id==iid).values(state="REVOKED",revision=expected+1))
            self.control.bump(db,p);self.control.emit(db,p,"knowledge.revoked",iid,{"version":row["head_id"]})
            memories=table("memory_items");versions=table("memory_versions")
            for m in list(db.execute(select(memories,versions.c.text,versions.c.kind,versions.c.source,versions.c.state).join(versions,versions.c.id==memories.c.head_id).where(memories.c.workspace==p.workspace)).mappings()):
                if m["source"].get("version_id")!=row["head_id"] or m["state"]!="approved":continue
                vid=uid();rev=m["revision"]+1
                db.execute(insert(versions).values(id=vid,item_id=m["id"],revision=rev,kind=m["kind"],state="revoked",text=m["text"],source=m["source"],actor=p.actor,created=time.time()))
                db.execute(update(memories).where(memories.c.id==m["id"]).values(head_id=vid,revision=rev))
                self.control.emit(db,p,"memory.revoked",m["id"],{"reason":"source_revoked","version":vid})
        return {"id":iid,"revision":expected+1,"state":"REVOKED"}
    def projection(self,db,p,event):
        iid=event["subject"]
        if event["type"].startswith("memory."):
            items=table("memory_items");vers=table("memory_versions")
            row=db.execute(select(items,vers.c.text,vers.c.state).join(vers,vers.c.id==items.c.head_id).where(items.c.id==iid,items.c.workspace==p.workspace)).mappings().first()
            if not row:return None
            return {"id":iid,"version":row["head_id"],"revision":row["revision"],"hash":hashlib.sha256(row["text"].encode()).hexdigest(),"actor":row["owner"],"visibility":row["visibility"],"text":row["text"],"title":"Утверждённая заметка","active":row["state"]=="approved"}
        items=table("knowledge_items");vers=table("knowledge_versions")
        row=db.execute(select(items,vers.c.hash,vers.c.text,vers.c.title).join(vers,vers.c.id==items.c.head_id).where(items.c.id==iid,items.c.workspace==p.workspace)).mappings().first()
        if not row:return None
        return {"id":iid,"version":row["head_id"],"revision":row["revision"],"hash":row["hash"],"actor":row["owner"],"visibility":"workspace","text":row["text"],"title":row["title"],"active":row["state"] in {"ACTIVE","PENDING"}}
    async def flush_one(self):
        # A receipt is a real local consumer. Projection acknowledgement is separate.
        outbox=table("outbox");receipt=table("event_receipts")
        with self.store.engine.begin() as db:
            lock(db)
            row=db.execute(select(outbox).where(outbox.c.published.is_(None),outbox.c.next_attempt<=time.time()).order_by(outbox.c.created,outbox.c.id).limit(1)).mappings().first()
            if not row:return False
            if not db.scalar(select(receipt.c.event_id).where(receipt.c.event_id==row["id"])):
                db.execute(insert(receipt).values(event_id=row["id"],received=time.time()))
            project=row["type"] in {"memory.approved","memory.review","memory.revoked","memory.rejected","knowledge.publish_requested","knowledge.revoked"}
            p=type("ProjectionPrincipal",(),{"workspace":row["workspace"],"actor":row["envelope"].get("actor","worker")})()
            source=self.projection(db,p,row) if project else None
            if not source:
                db.execute(update(outbox).where(outbox.c.id==row["id"]).values(published=time.time()));return True
        try:await self.runtime.gateway.sync(p,source)
        except HTTPException:
            with self.store.engine.begin() as db:
                db.execute(update(outbox).where(outbox.c.id==row["id"]).values(attempts=outbox.c.attempts+1,next_attempt=time.time()+min(300,2**min(row["attempts"]+1,8))))
            return False
        with self.store.engine.begin() as db:
            lock(db)
            if row["type"].startswith("knowledge.") and source["active"]:
                changed=db.execute(update(table("knowledge_items")).where(table("knowledge_items").c.id==source["id"],table("knowledge_items").c.head_id==source["version"],table("knowledge_items").c.revision==source["revision"],table("knowledge_items").c.state=="PENDING").values(state="ACTIVE"))
                if changed.rowcount:self.control.bump(db,p)
            db.execute(update(outbox).where(outbox.c.id==row["id"]).values(published=time.time()))
        return True
