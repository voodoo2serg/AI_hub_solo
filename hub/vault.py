"""Write-only connection secrets, encrypted independently from prompts and trace payloads."""
import json
import os
from pathlib import Path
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
            items=[]
            for kind in ["storage","raga"]:
                row=self.latest(db,p.workspace,kind)
                configured=bool(row and row["enabled"]);source="workspace" if row else None
                if row is None:
                    try:
                        name="HUB_STORAGE_CREDENTIALS_FILE" if kind=="storage" else "HUB_RAGA_CREDENTIALS_FILE"
                        value=json.loads(Path(os.environ[name]).read_text())
                        value=value if kind=="storage" else value[p.workspace]
                        configured=isinstance(value,dict) and (bool(value.get("access_key")) and isinstance(value.get("secret_key"),str) and len(value["secret_key"])>=16 if kind=="storage" else isinstance(value.get("token"),str) and len(value["token"])>=16)
                        if configured:source="server"
                    except (OSError,ValueError,TypeError,KeyError):configured=False
                items.append({"kind":kind,"configured":bool(configured),"revision":row["revision"] if row else 0,"source":source})
            return {"items":items}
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
