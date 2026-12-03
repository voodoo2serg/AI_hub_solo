import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, insert, update, func
from hub.api import create_app
from hub.auth import sign_headers
from hub.config import Settings
from hub.control import table, digest
from hub.contracts import DEFAULT_AGENT
from hub.db import messages, jobs, versions

KEY="synthetic-g2-bridge-fixture-key-never-use-in-production"
CAPS=["chat","history.export","memory.write","memory.review","knowledge.manage","hub.manage","inspect"]
class Provider:
    def __init__(self):self.calls=[];self.delay=0;self.answer="Учебный ответ"
    async def chat(self,rows):
        self.calls.append(rows);await asyncio.sleep(self.delay)
        return self.answer,{"prompt_eval_count":50,"eval_count":5}
class MemoryObjects:
    def __init__(self):self.values={}
    async def put(self,key,data):self.values[key]=data
    async def get(self,key):return self.values[key]
class Scanner:
    async def scan(self,data):return None

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        for name,value in [("keys",{"signal":KEY}),("bindings",{"signal":{"brand":"workspace"}}),("flags",{"enabled":True}),("keyring",{"current":"fixture","keys":{"fixture":base64.b64encode(b"a"*32).decode()}})]:
            p=self.root/name;p.write_text(json.dumps(value));p.chmod(0o600)
        self.env=patch.dict(os.environ,{"HUB_KEYRING_FILE":str(self.root/"keyring")});self.env.start()
        self.s=Settings("sqlite:///"+str(self.root/"db.sqlite"),str(self.root/"keys"),str(self.root/"bindings"),str(self.root/"flags"),"sha256:"+"1"*64)
        self.provider=Provider();self.app=create_app(self.s,self.provider);self.app.state.store.migrate();self.client=TestClient(self.app)
        self.p={"actor":"owner","workspace":"workspace","scope":"brand","audience":"solo-ai-hub","data_class":"synthetic","caps":CAPS}
    def tearDown(self):
        self.client.close();self.app.state.store.engine.dispose();self.env.stop();self.tmp.cleanup()
    def req(self,method,path,body=None,p=None):
        raw=json.dumps(body).encode() if body is not None else b""
        return self.client.request(method,path,content=raw,headers={**sign_headers(KEY,"signal",p or self.p,method,path,raw),"content-type":"application/json"})
    def op(self,op,data=None,id=None,rev=None,p=None):
        return self.req("POST","/v1/workspace",{"op":op,"data":data or {},"id":id,"expected_revision":rev},p)
    def create(self):return self.req("POST","/v1/conversations",{}).json()["id"]
    def turn(self,cid,text="Привет",version=0,key="fixture-request-key"):
        return self.req("POST",f"/v1/conversations/{cid}/messages",{"text":text,"version":version,"request_key":key,"synthetic_confirmed":True})
    def history(self,cid):return self.req("GET","/v1/conversations/"+cid).json()
    def memory(self,text="Кратко",visibility="personal",kind="preference"):
        r=self.op("memory.propose",{"text":text,"kind":kind,"visibility":visibility,"source":{"kind":"manual"},"synthetic_confirmed":True});self.assertEqual(r.status_code,200,r.text);row=r.json()
        row=self.op("memory.review",id=row["id"],rev=row["revision"]).json()
        row=self.op("memory.approve",id=row["id"],rev=row["revision"]).json()
        return row
    def test_role_intersection_and_no_client_escalation(self):
        ordinary={**self.p,"caps":["chat","memory.write"]}
        self.assertEqual(self.op("status",p=ordinary).status_code,200)
        for op in ["settings.get","trace.get","connections.status"]:
            self.assertEqual(self.op(op,id="missing",p=ordinary).status_code,403)
        forged={**self.p,"caps":["chat","superuser"]}
        self.assertEqual(self.op("status",p=forged).status_code,401)
        self.assertEqual(self.op("settings.save",{"external_enabled":True},rev=1).status_code,422)
        self.assertEqual(self.op("settings.save",{"paid_enabled":True},rev=1).status_code,422)
    def test_memory_candidate_approval_revoke_and_preserved_versions(self):
        candidate=self.op("memory.propose",{"text":"Кратко","source":{"kind":"manual"},"synthetic_confirmed":True}).json()
        cid=self.create();self.turn(cid);asyncio.run(self.app.state.runtime.once())
        self.assertNotIn("Approved reference note",str(self.provider.calls[-1]))
        self.assertEqual(self.op("memory.approve",id=candidate["id"],rev=1).status_code,409)
        self.op("memory.review",id=candidate["id"],rev=1);self.op("memory.approve",id=candidate["id"],rev=2)
        cid=self.create();self.turn(cid);asyncio.run(self.app.state.runtime.once());self.assertIn("Кратко",str(self.provider.calls[-1]))
        self.assertEqual(self.op("memory.revoke",id=candidate["id"],rev=2).status_code,409)
        self.op("memory.revoke",id=candidate["id"],rev=3)
        cid=self.create();self.turn(cid);asyncio.run(self.app.state.runtime.once());self.assertNotIn("Кратко",str(self.provider.calls[-1]))
        with self.app.state.store.engine.connect() as db:self.assertEqual(db.scalar(select(func.count()).select_from(table("memory_versions"))),4)
    def test_private_memory_never_crosses_actor(self):
        self.memory()
        other={**self.p,"actor":"other"}
        self.assertEqual(self.op("memory.list",p=other).json()["items"],[])
        ordinary={**self.p,"caps":["chat","memory.write"]}
        w=self.op("memory.propose",{"text":"Общее","visibility":"workspace","synthetic_confirmed":True},p=ordinary).json()
        self.assertEqual(self.op("memory.review",id=w["id"],rev=1,p=ordinary).status_code,403)
    def test_settings_versions_and_running_generation_revocation(self):
        self.memory();cid=self.create();self.turn(cid);self.provider.delay=1
        async def run():
            work=asyncio.create_task(self.app.state.runtime.once())
            while not self.provider.calls:await asyncio.sleep(.01)
            item=self.op("memory.list").json()["items"][0]
            self.op("memory.revoke",id=item["id"],rev=item["revision"])
            await work
        asyncio.run(run())
        self.assertEqual(len(self.history(cid)["messages"]),1)
        self.assertEqual(self.history(cid)["jobs"][0]["state"],"CANCELLED")
    def test_payload_hash_tokens_and_inspector_acl(self):
        cid=self.create();jid=self.turn(cid).json()["job_id"];asyncio.run(self.app.state.runtime.once())
        trace=self.op("trace.get",{"include_payload":True},id=jid).json()
        self.assertEqual(set(trace["context"]["manifest"]["layers"]),{f"C{i}" for i in range(1,8)})
        from hub.provider import payload_bytes
        raw=payload_bytes(self.s,self.provider.calls[-1])
        self.assertEqual(trace["context"]["hash"],hashlib.sha256(raw).hexdigest())
        limits=trace["context"]["manifest"]["context"]
        self.assertLessEqual(limits["conservative_input"]+limits["reserved_output"]+limits["safety_margin"],limits["effective_window"])
        self.assertEqual(trace["reservation"]["state"],"SETTLED")
        self.assertEqual(self.op("trace.get",id=jid,p={**self.p,"caps":["chat"]}).status_code,403)
    def test_agent_requires_actual_test_of_current_draft(self):
        spec={**DEFAULT_AGENT,"name":"Автор"}
        draft=self.op("agents.save",spec).json()
        self.assertEqual(self.op("agents.publish",id=draft["id"],rev=1).status_code,409)
        test=self.op("agents.test",id=draft["id"]).json();asyncio.run(self.app.state.runtime.once())
        self.assertEqual(self.history(test["conversation_id"])["jobs"][0]["state"],"COMPLETED")
        published=self.op("agents.publish",id=draft["id"],rev=1);self.assertEqual(published.status_code,200,published.text)
        self.op("agents.save",{**spec,"instructions":"Пиши кратко"},id=draft["id"],rev=1)
        self.assertEqual(self.op("agents.publish",id=draft["id"],rev=2).status_code,409)
    def test_encrypted_secret_never_returns_or_enters_model(self):
        secret="fixture-raga-secret-token-for-tests-only"
        r=self.op("connections.save",{"kind":"raga","token":secret})
        self.assertEqual(r.status_code,200,r.text)
        self.assertNotIn(secret,self.op("connections.status").text)
        with self.app.state.store.engine.connect() as db:
            row=db.execute(select(table("connection_versions"))).mappings().one()
            self.assertNotIn(secret.encode(),row["cipher"])
        cid=self.create();self.turn(cid);asyncio.run(self.app.state.runtime.once())
        self.assertNotIn(secret,str(self.provider.calls))
    def test_private_encrypted_files_and_reconciliation(self):
        from hub.auth import Principal
        p=Principal("owner","workspace","signal:brand","signal",tuple(CAPS))
        service=self.app.state.workspace.files;objects=MemoryObjects();service.backend=objects;service.scanner=Scanner()
        row=asyncio.run(service.upload(p,"Учебный документ".encode(),"guide.txt",True))
        self.assertEqual(row["state"],"READY")
        self.assertNotIn("Учебный документ".encode(),next(iter(objects.values.values())))
        data,name=asyncio.run(service.read(p,row["id"]));self.assertEqual(data,"Учебный документ".encode())
        with self.assertRaises(HTTPException):asyncio.run(service.read(Principal("other","foreign","signal:foreign","signal",tuple(CAPS)),row["id"]))
        bad=asyncio.run(service.upload(p,b"<script>bad</script>","unsafe.html",True));self.assertEqual(bad["state"],"QUARANTINED")
    def test_readonly_dag_uses_one_runtime_and_outbox(self):
        cid=self.create();body={"conversation_id":cid,"operation_key":"workflow-fixture-key","steps":[{"key":"hello","operation":"agent.invoke","input":{"text":"Привет"},"depends_on":[]}]}
        result=self.op("jobs.create",body);self.assertEqual(result.status_code,200,result.text);jid=result.json()["id"]
        self.assertTrue(self.op("jobs.create",body).json()["duplicate"])
        state="CREATED"
        for _ in range(4):
            result=self.op("jobs.advance",{"expected_state":state},id=jid);self.assertEqual(result.status_code,200,result.text);state=result.json()["state"]
        self.assertEqual(state,"RUNNING")
        engine=self.app.state.workspace.jobs
        asyncio.run(engine.once());asyncio.run(self.app.state.runtime.once());asyncio.run(engine.once());asyncio.run(engine.once())
        state=self.op("jobs.list").json()["items"][0]["state"]
        self.assertEqual(state,"COMPLETED");self.assertEqual(len(self.provider.calls),1)
        with self.app.state.store.engine.connect() as db:self.assertGreater(db.scalar(select(func.count()).select_from(table("outbox"))),0)
    def test_forbidden_operation_and_history_export_scope(self):
        cid=self.create()
        bad=self.op("jobs.create",{"conversation_id":cid,"operation_key":"bad-operation-key","steps":[{"key":"payment","operation":"payment.send","input":{"text":"x"},"depends_on":[]}]})
        self.assertEqual(bad.status_code,422)
        self.turn(cid);asyncio.run(self.app.state.runtime.once())
        self.assertEqual(len(self.op("history.export",{"conversation_id":cid}).json()["items"]),2)
        self.assertEqual(self.op("history.export",{"conversation_id":cid},p={**self.p,"actor":"other"}).status_code,404)

    def test_project_scope_and_explicit_alias_only(self):
        bindings={"signal":{"brand":"workspace","other-brand":"workspace"}}
        (self.root/"bindings").write_text(json.dumps(bindings))
        cid=self.create()
        other_scope={**self.p,"scope":"other-brand"}
        self.assertEqual(self.req("GET","/v1/conversations/"+cid,p=other_scope).status_code,404)
        aliases=self.root/"aliases";aliases.write_text(json.dumps([["signal:brand","signal:other-brand"]]))
        with patch.dict(os.environ,{"HUB_SCOPE_ALIASES_FILE":str(aliases)}):
            self.assertEqual(self.req("GET","/v1/conversations/"+cid,p=other_scope).status_code,200)
        self.assertEqual(self.req("GET","/v1/conversations/"+cid,p=other_scope).status_code,404)
    def test_g1_migration_and_compatibility_rollback_keep_history(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location("frozen_g1",Path(__file__).parent/"fixtures"/"g1_db.py")
        old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
        path=self.root/"g1.sqlite";url="sqlite:///"+str(path);legacy=old.Store(url);legacy.migrate()
        cid="00000000-0000-4000-8000-000000000001"
        with legacy.engine.begin() as db:
            db.execute(insert(old.conversations).values(id=cid,workspace="workspace",actor="owner",scope="signal:brand",version=2,created=time.time()))
            db.execute(insert(old.messages).values(id=old.uid(),conversation_id=cid,seq=1,role="user",content="Исходный вопрос",created=time.time()))
            db.execute(insert(old.messages).values(id=old.uid(),conversation_id=cid,seq=2,role="assistant",content="Исходный ответ",created=time.time()))
        from hub.db import Store
        modern=Store(url);modern.migrate();modern.ready()
        (self.root/"disabled").write_text('{"enabled":false}')
        modern.rollback_g1(str(self.root/"disabled"));legacy.ready()
        with legacy.engine.connect() as db:
            rows=list(db.scalars(select(old.messages.c.content).order_by(old.messages.c.seq)))
        self.assertEqual(rows,["Исходный вопрос","Исходный ответ"])
        modern.migrate();modern.ready();modern.engine.dispose();legacy.engine.dispose()
    def test_revoked_memory_does_not_return_via_old_history(self):
        memory=self.memory("Кратко",kind="decision");cid=self.create()
        self.turn(cid);asyncio.run(self.app.state.runtime.once())
        self.op("memory.revoke",id=memory["id"],rev=memory["revision"])
        self.turn(cid,version=2,key="second-fixture-request");asyncio.run(self.app.state.runtime.once())
        self.assertNotIn("Кратко",str(self.provider.calls[-1]))
        self.assertEqual(len(self.history(cid)["messages"]),4)
    def test_unknown_reserve_is_not_released(self):
        from hub.accounting import Ledger
        cid=self.create();jid=self.turn(cid).json()["job_id"]
        with self.app.state.store.engine.begin() as db:
            rid=Ledger(self.app.state.store).reserve(db,"workspace","agent",jid,"run",0,{"currency":"RUB","version":"fixture","expires":time.time()+30})
            Ledger(self.app.state.store).settle(db,jid,unknown=True)
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(table("reservations").c.state).where(table("reservations").c.id==rid)),"UNKNOWN")
    def test_scanner_missing_never_marks_file_ready(self):
        from hub.auth import Principal
        p=Principal("owner","workspace","signal:brand","signal",tuple(CAPS))
        service=self.app.state.workspace.files;service.backend=MemoryObjects()
        with patch.dict(os.environ,{"HUB_CLAMD_HOST":""}):
            with self.assertRaises(HTTPException):asyncio.run(service.upload(p,b"Safe synthetic text","example.txt",True))
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(table("files").c.state)),"STAGED")


    def test_draft_test_stops_when_elevated_rights_revoked(self):
        draft=self.op("agents.save",DEFAULT_AGENT).json()
        test=self.op("agents.test",id=draft["id"]).json()
        downgraded={**self.p,"caps":["chat","memory.write"]}
        response=self.req("GET","/v1/conversations/"+test["conversation_id"],p=downgraded)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["jobs"][0]["state"],"CANCELLED")
        asyncio.run(self.app.state.runtime.once())
        self.assertEqual(self.provider.calls,[])

    def test_staged_file_reconciles_using_workspace_credentials(self):
        from hub.auth import Principal
        from hub.files import Files
        from hub.storage import Keyring
        objects=MemoryObjects();p=Principal("owner","workspace","signal:brand","signal",tuple(CAPS),("signal:brand",))
        files=Files(self.app.state.runtime.control,objects,Keyring(),Scanner())
        with patch.object(files.scanner,"scan",side_effect=HTTPException(503,"scanner_unavailable")):
            with self.assertRaises(HTTPException):asyncio.run(files.upload(p,b"Training material","notes.txt",True))
        listed=self.op("files.list").json()["items"];fid=listed[0]["id"]
        result=asyncio.run(files.reconcile(p,fid))
        self.assertEqual(result["state"],"READY")
        row=self.op("files.list").json()["items"][0]
        self.assertIsNone(row["reason"])
        self.assertEqual(asyncio.run(files.read(p,fid))[0],b"Training material")


    def test_signed_multipart_auth_precedes_form_consumption(self):
        service=self.app.state.workspace.files
        service.backend=MemoryObjects();service.scanner=Scanner()
        request=self.client.build_request("POST","/v1/files",files={"file":("test.txt",b"Training material","text/plain")},data={"synthetic_confirmed":"true"})
        raw=request.read();request.headers.update(sign_headers(KEY,"signal",self.p,"POST","/v1/files",raw))
        response=self.client.send(request)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["state"],"READY")
        path="/v1/files/"+response.json()["id"]
        self.assertEqual(self.req("GET",path).content,b"Training material")
        self.assertEqual(self.req("GET",path,p={**self.p,"actor":"other","caps":["chat"]}).status_code,404)


    def test_connection_status_includes_server_file_and_explicit_disable_wins(self):
        path=self.root/"storage-credentials"
        path.write_text(json.dumps({"access_key":"fixture","secret_key":"fixture-storage-secret-key"}))
        with patch.dict(os.environ,{"HUB_STORAGE_CREDENTIALS_FILE":str(path)}):
            item=self.op("connections.status").json()["items"][0]
            self.assertTrue(item["configured"]);self.assertEqual(item["source"],"server")
            self.assertNotIn("fixture-storage",json.dumps(item))
            self.op("connections.save",{"kind":"storage","enabled":False})
            self.assertFalse(self.op("connections.status").json()["items"][0]["configured"])

if __name__=="__main__":unittest.main()
