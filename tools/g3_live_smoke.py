"""Offline G3 acceptance against exact private native source snapshots.
Only synthetic data and separate databases, no business transport, no production apps.
"""
import json,os,pathlib,secrets,subprocess,sys,tempfile,time
import httpx
from sqlalchemy import select,func
from hub.auth import sign_headers
from hub.db import Store,messages
from hub.control import table
def main():
    if os.getenv("G3_ISOLATED_ACCEPTANCE")!="1":raise SystemExit("Explicit isolated acceptance required")
    assert [x.split(":",1)[0].strip() for x in pathlib.Path("/proc/net/dev").read_text().splitlines()[2:]]==["lo"]
    Store(os.environ["G3_MIGRATOR_URL"]).migrate()
    root=pathlib.Path("/fixture")
    key=json.loads((root/"hub-keys.json").read_text())["signal"]
    env={k:v for k,v in os.environ.items() if not k.startswith("G3_")}
    env.update(HUB_DATABASE_URL=os.environ["G3_RUNTIME_URL"],HUB_KEYS_FILE=str(root/"hub-keys.json"),HUB_BINDINGS_FILE=str(root/"hub-bindings.json"),HUB_FLAGS_FILE=str(root/"flags.json"),HUB_BUILDER_BINDINGS_FILE=str(root/"builder-bindings.json"),HUB_MODEL_DIGEST="sha256:baf6a787fdffd633537aa2eb51cfd54cb93ff08e28040095462bb63daf552878",HUB_OLLAMA_URL="http://127.0.0.1:11434")
    p={"actor":"fixture-owner","workspace":"fixture-workspace","scope":"00000000-0000-4000-8000-000000000001","audience":"solo-ai-hub","data_class":"synthetic","caps":["chat","builder.write","memory.write","memory.review","hub.manage","inspect"]}
    log=open("/tmp/hub-fixture.log","wb");api=None;worker=None
    try:
        api=subprocess.Popen([sys.executable,"-m","uvicorn","hub.api:create_app","--factory","--host","127.0.0.1","--port","8090","--no-access-log"],env=env,stdout=log,stderr=log)
        with httpx.Client(base_url="http://127.0.0.1:8090",trust_env=False,timeout=40) as c:
            for _ in range(100):
                try:
                    if c.get("/health/ready").status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.2)
            else:raise RuntimeError("Hub fixture not ready")
            worker=subprocess.Popen([sys.executable,"-m","hub.worker"],env=env,stdout=log,stderr=log)
            def op(name,data=None,id=None,rev=None,expected=200):
                path="/v1/workspace";raw=json.dumps({"op":name,"id":id,"data":data or {},"expected_revision":rev},ensure_ascii=False).encode()
                r=c.post(path,content=raw,headers={**sign_headers(key,"signal",p,"POST",path,raw),"content-type":"application/json"})
                assert r.status_code==expected,(name,r.status_code,r.text)
                return r.json()
            note=op("memory.propose",{"text":"Кратко","kind":"decision","synthetic_confirmed":True})
            note=op("memory.review",id=note["id"],rev=note["revision"]);op("memory.approve",id=note["id"],rev=note["revision"])
            def prepare(count):
                value=op("builder.create",{"request":"Учебные коммуникации","count":count,"delay_seconds":3600,"synthetic_confirmed":True})
                began=time.monotonic()
                while time.monotonic()-began<150:
                    value=op("builder.get",id=value["id"])
                    if value["state"]!="GENERATING":break
                    time.sleep(.5)
                assert value["state"]=="DRAFT",value["state"]
                assert all(x["body"] for x in value["spec"]["steps"])
                op("builder.simulate",id=value["id"],rev=value["revision"])
                op("builder.approve",id=value["id"],rev=value["revision"])
                return value
            first=prepare(2)
            # Native commits, but the fixture intentionally delays the response past the Hub timeout.
            assert httpx.post("http://127.0.0.1:8091/fixture/timeout",trust_env=False).status_code==200
            op("builder.execute",id=first["id"],rev=first["revision"],expected=503)
            saved=op("builder.execute",id=first["id"],rev=first["revision"])
            assert saved["state"]=="SAVED" and len(saved["results"])==2
            with httpx.Client(trust_env=False) as local:
                sc=local.get("http://127.0.0.1:8091/fixture/counts").json()
                vc=local.get("http://127.0.0.1:8092/fixture/counts").json()
                assert sc["message_sets"]==1 and sc["documents"]==2 and sc["document_revisions"]==2
                assert vc["funnels"]==1 and vc["versions"]==1
                assert sc["email_queue_jobs"]==sc["message_set_runs"]==vc["entries"]==vc["runs"]==vc["outbox"]==0
            store=Store(os.environ["G3_RUNTIME_URL"])
            with store.engine.connect() as db:
                effect=db.execute(select(table("builder_effects")).where(table("builder_effects").c.item_id==first["id"],table("builder_effects").c.service=="voronka")).mappings().one()
                fid=effect["receipt"]["objects"]["funnel_id"]
                contexts=list(db.execute(select(table("run_contexts").c.manifest)).scalars())
                assert contexts and all(x["layers"]["C4"] for x in contexts)
            # A real concurrent native edit must block compensation, not be overwritten.
            assert httpx.post("http://127.0.0.1:8092/fixture/manual-edit",json={"id":fid},trust_env=False).status_code==200
            op("builder.compensate",id=first["id"],rev=first["revision"],expected=409)
            second=prepare(1)
            assert op("builder.execute",id=second["id"],rev=second["revision"])["state"]=="SAVED"
            assert op("builder.compensate",id=second["id"],rev=second["revision"])["state"]=="COMPENSATED"
            with httpx.Client(trust_env=False) as local:
                signal=local.get("http://127.0.0.1:8091/fixture/counts").json()
                crm=local.get("http://127.0.0.1:8092/fixture/counts").json()
            assert signal["documents"]==signal["document_revisions"]==3 and signal["message_sets"]==2
            assert crm["funnels"]==crm["versions"]==2
            assert signal["email_queue_jobs"]==signal["message_set_runs"]==crm["entries"]==crm["runs"]==crm["outbox"]==0
            with store.engine.connect() as db:raw_count=db.scalar(select(func.count()).select_from(messages))
            assert raw_count==6
            print(json.dumps({"status":"PASS","profile":"g3-inactive-email-1","model_calls":3,"shared_runtime_memory_C4":True,"native_timeout_after_commit":"recovered_by_readback_no_duplicate","foreign_native_edit":"compensation_blocked","compensation":"second_plan_archived_without_deletion","raw_messages":raw_count,"signal":signal,"voronka":crm,"network_interfaces":["lo"],"sent_messages":0,"business_runs":0,"paid_minor":0}),flush=True)
            store.engine.dispose()
    finally:
        for proc in [api,worker]:
            if proc and proc.poll() is None:proc.terminate();proc.wait(timeout=15)
        log.close()
if __name__=="__main__":main()
