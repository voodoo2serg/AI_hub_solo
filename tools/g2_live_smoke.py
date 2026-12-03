"""Offline acceptance using disposable PostgreSQL, MinIO, ClamAV and local Ollama.
Never point fixture credentials/databases at production. RAGA code is mounted from the reviewed PR.
"""
import asyncio,base64,hashlib,json,os,pathlib,re,secrets,subprocess,sys,tempfile,time,uuid
import httpx
from sqlalchemy import select,text,update,func,create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import DBAPIError
from hub.auth import sign_headers,Principal
from hub.db import Store,jobs,messages
from hub.control import table
from hub.storage import PrivateS3
from hub.scanner import ClamdScanner

def main():
    if os.getenv("G2_ISOLATED_ACCEPTANCE")!="1":raise SystemExit("Explicit isolated acceptance required")
    interfaces=[x.split(":",1)[0].strip() for x in pathlib.Path("/proc/net/dev").read_text().splitlines()[2:]]
    assert interfaces==["lo"],interfaces
    import importlib.util
    spec=importlib.util.spec_from_file_location("frozen_g1",pathlib.Path("tests/g2/fixtures/g1_db.py"))
    legacy_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy_module)
    legacy=legacy_module.Store(os.environ["G2_MIGRATOR_URL"]);legacy.migrate()
    from sqlalchemy import insert
    old_cid=str(uuid.uuid4())
    with legacy.engine.begin() as db:
        db.execute(insert(legacy_module.conversations).values(id=old_cid,workspace="fixture-workspace",actor="previous-owner",scope="signal:fixture-brand",version=2,created=time.time()))
        for seq,role,content in [(1,"user","Исходный вопрос"),(2,"assistant","Исходный ответ")]:
            db.execute(insert(legacy_module.messages).values(id=str(uuid.uuid4()),conversation_id=old_cid,seq=seq,role=role,content=content,created=time.time()))
    migrate=Store(os.environ["G2_MIGRATOR_URL"]);migrate.migrate();migrate.migrate()
    with migrate.engine.connect() as db:
        assert list(db.scalars(select(messages.c.content).where(messages.c.conversation_id==old_cid).order_by(messages.c.seq)))==["Исходный вопрос","Исходный ответ"]
    runtime=Store(os.environ["G2_RUNTIME_URL"]);runtime.ready()
    from fastapi import FastAPI
    from app import models
    from app.api import hub_projection as projection
    from app.hub_projection_models import HubProjectionHead,HubProjectionVersion,HubProjectionChunk
    from app.core.service_auth import hash_service_token
    engine=create_engine(os.environ["G2_RAGA_DB_URL"])
    for model in [models.User,models.Project,models.ApiClient,HubProjectionHead,HubProjectionVersion,HubProjectionChunk]:
        model.__table__.create(engine,checkfirst=True)
    Session=sessionmaker(engine,expire_on_commit=False)
    owner=uuid.uuid4();project=uuid.uuid4();token=secrets.token_urlsafe(32)
    with Session() as db:
        db.add(models.User(id=owner,email=str(owner)+"@example.test",name="Fixture",password_hash="unusable"));db.flush()
        db.add(models.Project(id=project,owner_id=owner,name="Hub synthetic",slug=str(project),created_by_type="ai_hub_synthetic"));db.flush()
        db.add(models.ApiClient(id=uuid.uuid4(),user_id=owner,name="Fixture only",token_hash=hash_service_token(token),scopes=["project:"+str(project),"hub:projection"]));db.commit()
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp);key=secrets.token_urlsafe(48);workspace="fixture-workspace"
        values={"keys":{"signal":key},"bindings":{"signal":{"fixture-brand":workspace}},"flags":{"enabled":True},
          "keyring":{"current":"fixture","keys":{"fixture":base64.b64encode(secrets.token_bytes(32)).decode()}},
          "raga-bindings":{workspace:str(project)},"raga-credentials":{workspace:{"token":token}},
          "storage":{"access_key":os.environ["G2_MINIO_ACCESS"],"secret_key":os.environ["G2_MINIO_SECRET"],"bucket":"fixture-hub"}}
        for name,value in values.items():
            path=root/name;path.write_text(json.dumps(value));path.chmod(0o600)
        os.environ["RAGA_HUB_BINDINGS_FILE"]=str(root/"raga-bindings")
        # A separate HTTP server uses the reviewed real RAGA router, models and retrieval primitives.
        import threading,uvicorn
        ragapp=FastAPI();ragapp.include_router(projection.router)
        def get_db():
            with Session() as db:yield db
        ragapp.dependency_overrides[projection.get_db]=get_db
        server=uvicorn.Server(uvicorn.Config(ragapp,host="127.0.0.1",port=8000,log_level="error",access_log=False))
        thread=threading.Thread(target=server.run,daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        else:raise RuntimeError("RAGA fixture not ready")
        # Create ONLY the disposable bucket using this container's fresh fixture credentials.
        os.environ.update(HUB_MINIO_URL="http://127.0.0.1:9000",HUB_CLAMD_HOST="127.0.0.1")
        s3=PrivateS3(values["storage"]);path="/fixture-hub"
        with httpx.Client(trust_env=False) as client:
            response=client.put(s3.url+path,content=b"",headers=s3.headers("PUT",path,b""));assert response.status_code in {200,204},response.text
        # The standard harmless AV test signature must be rejected by the actual scanner.
        from fastapi import HTTPException
        eicar=b"X5O!P%@AP[4"+b"\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
        try:asyncio.run(ClamdScanner().scan(eicar))
        except HTTPException as error:assert error.status_code==422,error.detail
        else:raise AssertionError("AV test signature was accepted")
        env={k:v for k,v in os.environ.items() if not k.startswith(("G2_","POSTGRES_"))}
        env.update(HUB_DATABASE_URL=os.environ["G2_RUNTIME_URL"],HUB_KEYS_FILE=str(root/"keys"),HUB_BINDINGS_FILE=str(root/"bindings"),
          HUB_FLAGS_FILE=str(root/"flags"),HUB_KEYRING_FILE=str(root/"keyring"),HUB_STORAGE_CREDENTIALS_FILE=str(root/"storage"),
          HUB_RAGA_CREDENTIALS_FILE=str(root/"raga-credentials"),HUB_RAGA_URL="http://127.0.0.1:8000",
          HUB_MODEL_DIGEST="sha256:baf6a787fdffd633537aa2eb51cfd54cb93ff08e28040095462bb63daf552878",HUB_OLLAMA_URL="http://127.0.0.1:11434")
        principal={"actor":"fixture-actor","workspace":workspace,"scope":"fixture-brand","audience":"solo-ai-hub","data_class":"synthetic","caps":["chat","history.export","memory.write","memory.review","knowledge.manage","hub.manage","inspect"]}
        log=(root/"services.log").open("wb");api=None;worker=None
        try:
            api=subprocess.Popen([sys.executable,"-m","uvicorn","hub.api:create_app","--factory","--host","127.0.0.1","--port","8090","--no-access-log"],env=env,stdout=log,stderr=log)
            with httpx.Client(base_url="http://127.0.0.1:8090",trust_env=False,timeout=20) as client:
                for _ in range(80):
                    try:
                        if client.get("/health/ready").status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.2)
                else:raise RuntimeError("Hub fixture not ready")
                def request(method,path,payload=None,p=principal):
                    raw=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else b""
                    response=client.request(method,path,content=raw,headers={**sign_headers(key,"signal",p,method,path,raw),"content-type":"application/json"})
                    assert response.status_code==200,(path,response.status_code,response.text[:300])
                    return response.json()
                def op(name,data=None,id=None,revision=None):
                    return request("POST","/v1/workspace",{"op":name,"data":data or {},"id":id,"expected_revision":revision})
                # Multipart body signed exactly, including fixture file bytes.
                upload=client.build_request("POST","/v1/files",files={"file":("course.txt","Учебный курс".encode(),"text/plain")},data={"synthetic_confirmed":"true"})
                raw=upload.read();upload.headers.update(sign_headers(key,"signal",principal,"POST","/v1/files",raw))
                response=client.send(upload)
                if response.status_code!=200:
                    detail=(root/"services.log").read_text()[-6000:]
                    for value in [key,token,os.environ["G2_MINIO_SECRET"],os.environ["G2_MIGRATOR_URL"],os.environ["G2_RUNTIME_URL"],os.environ["G2_RAGA_DB_URL"]]:detail=detail.replace(value,"[redacted]")
                    from unittest.mock import patch
                    from hub.config import Settings
                    from hub.control import Control
                    from hub.files import Files
                    with patch.dict(os.environ,env):
                        service=Files(Control(runtime,Settings.environment()))
                        p=Principal("fixture-actor",workspace,"signal:fixture-brand","signal",tuple(principal["caps"]),("signal:fixture-brand",))
                        asyncio.run(service.upload(p,"Учебный курс".encode(),"debug.txt",True))
                    raise AssertionError(response.text+" "+detail)
                fid=response.json()["id"]
                assert response.json()["state"]=="READY"
                body,name=request_file(client,key,principal,fid)
                assert body=="Учебный курс".encode()
                with runtime.engine.connect() as db:
                    row=db.execute(select(table("files")).where(table("files").c.id==fid)).mappings().one()
                cipher=asyncio.run(s3.get(row["object_key"]));assert body not in cipher
                doc=op("knowledge.publish",{"file_id":fid,"title":"Учебный курс"})
                assert op("connections.test",{"kind":"storage"})["status"]=="ready"
                assert op("connections.test",{"kind":"raga"})["status"]=="ready"
                # Worker can process outbox even while no model is started.
                worker=subprocess.Popen([sys.executable,"-m","hub.worker"],env=env,stdout=log,stderr=log)
                for _ in range(80):
                    docs=op("knowledge.list")["items"]
                    if docs and docs[0]["state"]=="ACTIVE":break
                    time.sleep(.2)
                else:raise RuntimeError("Knowledge did not become active")
                note=op("memory.propose",{"text":"Кратко","kind":"decision","synthetic_confirmed":True})
                note=op("memory.review",id=note["id"],revision=note["revision"])
                note=op("memory.approve",id=note["id"],revision=note["revision"])
                config=op("settings.get")
                op("settings.save",{**config["spec"],"knowledge":True},revision=config["revision"])
                draft=op("agents.save",{"name":"Учебный помощник","instructions":"Кратко по-русски.","knowledge":True})
                print("UPLOAD_AND_KNOWLEDGE_READY",flush=True)
                for _ in range(120):
                    if pathlib.Path("/tmp/model-ready").exists():break
                    time.sleep(.5)
                else:raise RuntimeError("Model staging timed out")
                test=op("agents.test",{"text":"Что такое учебный курс?"},id=draft["id"]);wait_job(request,test["conversation_id"],test["job_id"])
                published=op("agents.publish",id=draft["id"],revision=draft["revision"])
                config=op("settings.get");op("settings.save",{**config["spec"],"default_agent_id":published["id"]},revision=config["revision"])
                cid=request("POST","/v1/conversations",{})["id"]
                turn=request("POST",f"/v1/conversations/{cid}/messages",{"text":"Что такое учебный курс?","version":0,"request_key":"g2-offline-first","synthetic_confirmed":True})
                hist=wait_job(request,cid,turn["job_id"]);assert re.search("[А-Яа-яЁё]",hist["messages"][-1]["content"])
                trace=op("trace.get",{"include_payload":True},id=turn["job_id"])
                with runtime.engine.connect() as db:
                    ctx=db.execute(select(table("run_contexts")).where(table("run_contexts").c.job_id==turn["job_id"])).mappings().one()
                manifest=ctx["manifest"]
                assert manifest["layers"]["C4"] and manifest["layers"]["C6"]
                assert "Кратко" in str(ctx["payload"]) and "Учебный курс" in str(ctx["payload"])
                assert manifest["context"]["conservative_input"]+48+128<=1024
                # Revocation must prevent source retrieval; no rewriting of old history.
                op("knowledge.revoke",id=doc["id"],revision=docs[0]["revision"])
                op("memory.revoke",id=note["id"],revision=note["revision"])
                from hub.config import Settings
                from hub.control import Control
                from hub.knowledge_gateway import KnowledgeGateway
                settings=Settings(os.environ["G2_RUNTIME_URL"],str(root/"keys"),str(root/"bindings"),str(root/"flags"),env["HUB_MODEL_DIGEST"])
                os.environ["HUB_RAGA_CREDENTIALS_FILE"]=str(root/"raga-credentials");os.environ["HUB_KEYRING_FILE"]=str(root/"keyring")
                gateway=KnowledgeGateway(Control(runtime,settings))
                p=Principal("fixture-actor",workspace,"signal:fixture-brand","signal",tuple(principal["caps"]),("signal:fixture-brand",))
                assert asyncio.run(gateway.search(p,"учебный курс"))==[]
                config=op("settings.get");op("settings.save",{**config["spec"],"default_agent_id":None,"knowledge":False},revision=config["revision"])
                turn2=request("POST",f"/v1/conversations/{cid}/messages",{"text":"Кратко поздоровайся","version":2,"request_key":"g2-offline-second","synthetic_confirmed":True})
                hist=wait_job(request,cid,turn2["job_id"]);assert len(hist["messages"])==4
                with runtime.engine.connect() as db:
                    newctx=db.execute(select(table("run_contexts")).where(table("run_contexts").c.job_id==turn2["job_id"])).mappings().one()
                assert newctx["manifest"]["layers"]["C4"]==[] and newctx["manifest"]["layers"]["C6"]==[]
                assert not any(m["role"]=="assistant" for m in newctx["payload"]["messages"])
                try:
                    with runtime.engine.begin() as db:db.execute(update(table("run_contexts")).values(hash="0"*64))
                except DBAPIError:immutable=True
                else:raise AssertionError("Runtime could rewrite context")
                with runtime.engine.connect() as db:assert db.scalar(select(func.sum(jobs.c.spent_minor)))==0
                (root/"flags").write_text('{"enabled":false}')
                migrate.rollback_g1(str(root/"flags"));legacy.ready()
                with legacy.engine.connect() as db:
                    assert db.scalar(select(func.count()).select_from(legacy_module.messages))==8
                migrate.migrate();migrate.ready();legacy.engine.dispose()
                print(json.dumps({"status":"PASS","g1_postgresql_upgrade_and_compatibility_rollback":"PASS; original 2 messages and 6 new messages retained","model_calls":3,"scope":"offline real PostgreSQL + MinIO + ClamAV + RAGA router + Ollama; synthetic fixtures only","ciphertext_verified":True,"av_signature_rejected":True,"knowledge_actual_http":True,"context_layers":["C4","C6"],"revocation_history_preserved":4,"immutable_context":immutable,"external_network_interfaces":interfaces,"paid_minor":0,"crypto_version":__import__("cryptography").__version__},ensure_ascii=False),flush=True)
        finally:
            for process in [api,worker]:
                if process and process.poll() is None:process.terminate();process.wait(timeout=15)
            log.close();server.should_exit=True;thread.join(timeout=10)
            runtime.engine.dispose();migrate.engine.dispose();engine.dispose()

def request_file(client,key,p,fid):
    path="/v1/files/"+fid;response=client.get(path,headers=sign_headers(key,"signal",p,"GET",path))
    assert response.status_code==200,response.text
    return response.content,response.headers.get("content-disposition","")

def wait_job(request,cid,jid):
    began=time.monotonic()
    while time.monotonic()-began<65:
        h=request("GET","/v1/conversations/"+cid)
        item=next(x for x in h["jobs"] if x["id"]==jid)
        if item["state"] not in {"CREATED","RUNNING"}:break
        time.sleep(.4)
    else:raise RuntimeError("Generation timed out")
    assert item["state"]=="COMPLETED",item
    return h
if __name__=="__main__":main()
