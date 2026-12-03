"""Temporary offline fixture; never imported by a native production application."""
import asyncio,json,os,pathlib,sys
def main():
    if os.getenv("G3_ISOLATED_ACCEPTANCE")!="1":raise SystemExit("Explicit isolated fixture required")
    assert [x.split(":",1)[0].strip() for x in pathlib.Path("/proc/net/dev").read_text().splitlines()[2:]]==["lo"]
    service=os.environ["G3_SERVICE"];database=os.environ["G3_NATIVE_DB_URL"]
    if service=="signal":
        os.environ.update(DATABASE_URL=database,SIGNAL_ENV="test",STAFF_SESSION_SECRET="fixture-never-use-in-production-session-key",SIGNAL_READY_REQUIRE_DB="false",SIGNAL_READY_REQUIRE_REDIS="false")
    else:os.environ.update(DATABASE_URL=database,REDIS_URL="redis://127.0.0.1:6379/15")
    os.environ.update(AI_HUB_BUILDER_ENABLED="1",AI_HUB_BUILDER_KEYS_FILE="/fixture/keys.json",AI_HUB_BUILDER_BINDINGS_FILE="/fixture/bindings.json")
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from fastapi import FastAPI,Request
    from app.db import Base
    engine=create_engine(database);Session=sessionmaker(engine,expire_on_commit=False)
    if service=="signal":
        from app.routers import hub_builder
        from app.db import get_db
        from app.models import Workspace,Brand,Staff
        Base.metadata.create_all(engine)
        with Session.begin() as db:
            db.add(Workspace(id="00000000-0000-4000-8000-000000000002",slug="fixture",name="Fixture"));db.flush()
            db.add(Brand(id="00000000-0000-4000-8000-000000000001",workspace_id="00000000-0000-4000-8000-000000000002",slug="fixture",name="Учебный проект",product_tag="ai_hub_test"))
            db.add(Staff(id="00000000-0000-4000-8000-000000000003",email="fixture@example.test",password_hash=None,is_active=True,is_workspace_admin=True,workspace_id="00000000-0000-4000-8000-000000000002"))
        app=FastAPI()
        def get_session():
            with Session() as db:yield db
        app.dependency_overrides[get_db]=get_session
    else:
        from app.crm_routers import hub_builder
        from app import crm_deps
        from app.db import Project,Admin
        Base.metadata.create_all(engine)
        with Session.begin() as db:
            db.add(Project(id="00000000-0000-4000-8000-000000000004",name="Учебный проект",status="ai_hub_test"))
            db.add(Admin(telegram_id=123,role="owner",active=True,connection_ids=[]))
        crm_deps.Session=Session;app=FastAPI()
    armed={"timeout":False}
    route=next(x for x in hub_builder.router.routes if getattr(x,"path",None)=="/internal/ai-hub/builder")
    original=route.endpoint
    from functools import wraps
    @wraps(original)
    async def delayed(*args,**kwargs):
        result=await original(*args,**kwargs)
        request=kwargs["request"];body=json.loads(await request.body())
        if armed["timeout"] and body["operation"]=="create":
            armed["timeout"]=False
            await asyncio.sleep(12)
        return result
    route.dependant.call=delayed
    route.endpoint=delayed
    app.include_router(hub_builder.router)
    route.endpoint=delayed
    @app.get("/fixture/ready")
    def ready():return {"ready":True,"service":service}
    @app.post("/fixture/timeout")
    def arm_timeout():armed["timeout"]=True;return {"armed":True}
    @app.post("/fixture/manual-edit")
    async def edit(request:Request):
        body=await request.json()
        with Session.begin() as db:
            from app.db import Funnel
            row=db.get(Funnel,body["id"]);row.revision+=1
        return {"changed":True}
    @app.get("/fixture/counts")
    def counts():
        from sqlalchemy import text
        names=["documents","document_revisions","message_sets","message_set_runs","email_queue_jobs"] if service=="signal" else ["funnels","versions","entries","runs","outbox"]
        with engine.connect() as db:
            result={name:db.scalar(text("SELECT COUNT(*) FROM "+name)) for name in names}
        return result
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8091 if service=="signal" else 8092,log_level="error",access_log=False)
if __name__=="__main__":main()
