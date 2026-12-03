"""Write-only connection secrets, encrypted independently from prompts and trace payloads."""
import json
import time
from fastapi import HTTPException
from sqlalchemy import select, insert, func
from hub.control import table, need, lock
from hub.storage import Keyring
from hub.db import uid

class Vault:
    def __init__(self,control):self.control=control;self.store=control.store
    def latest(self,db,workspace,kind):
        t=table("connection_versions")
        return db.execute(select(t).where(t.c.workspace==workspace,t.c.kind==kind).order_by(t.c.revision.desc()).limit(1)).mappings().first()
    def status(self,p):
        need(p,"hub.manage")
        with self.store.engine.connect() as db:
            return {"items":[{"kind":kind,"configured":bool((r:=self.latest(db,p.workspace,kind)) and r["enabled"]),"revision":r["revision"] if r else 0} for kind in ["storage","raga"]]}
    def save(self,p,data):
        need(p,"hub.manage");data=dict(data);kind=data.pop("kind",None);enabled=data.pop("enabled",True)
        if kind not in {"storage","raga"} or type(enabled) is not bool:raise HTTPException(422,"invalid_connection")
        fields={"storage":{"access_key","secret_key"},"raga":{"token"}}[kind]
        if enabled and (set(data)!=fields or any(not isinstance(v,str) or not 1<=len(v)<=1000 for v in data.values())):raise HTTPException(422,"invalid_connection")
        if not enabled and data:raise HTTPException(422,"invalid_connection")
        if enabled and len(data.get("token",data.get("secret_key","")))<16:raise HTTPException(422,"invalid_connection")
        crypto=Keyring();iid=uid()
        with self.store.engine.begin() as db:
            lock(db);self.control.ensure(db,p);old=self.latest(db,p.workspace,kind);rev=old["revision"]+1 if old else 1
            key_id,cipher=crypto.seal(json.dumps(data).encode(),"hub-connection:"+p.workspace+":"+kind+":"+iid)
            db.execute(insert(table("connection_versions")).values(id=iid,workspace=p.workspace,kind=kind,revision=rev,key_id=key_id,cipher=cipher,actor=p.actor,enabled=enabled,created=time.time()))
            self.control.bump(db,p);self.control.emit(db,p,"connection.saved",iid,{"kind":kind,"enabled":enabled})
        return {"configured":enabled,"revision":rev}
    def read(self,workspace,kind):
        with self.store.engine.connect() as db:row=self.latest(db,workspace,kind)
        if not row:return None
        if not row["enabled"]:raise HTTPException(503,"connection_disabled")
        raw=Keyring().open(row["key_id"],row["cipher"],"hub-connection:"+workspace+":"+kind+":"+row["id"])
        return json.loads(raw)
