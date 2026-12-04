"""Loopback-only fixture. Uses the actual Signal app; model output is synthetic.

Used by the native Signal repository's CI browser job. No fixture authentication
route or model substitution is included in the production Hub application.
"""
import asyncio,json,os,pathlib,secrets,sys,tempfile,threading,uuid

def main():
    if os.getenv('G1_BROWSER_FIXTURE')!='1':raise SystemExit('Explicit browser fixture opt-in required')
    root=pathlib.Path(__file__).resolve().parents[1]
    source=pathlib.Path(os.environ['G1_SIGNAL_SOURCE']).resolve()
    private=pathlib.Path(os.environ['G1_FIXTURE_DIR']);private.mkdir(parents=True,exist_ok=True)
    sys.path[:0]=[str(source/'apps/api'),str(root)]
    for key in list(os.environ):
        if key.startswith(('SMTP_','OPENAI_','OPENROUTER_','YOOKASSA_','ROBOKASSA_','RAGA_','LMS_M2M','SIGNAL_EVENTS_SECRET')):os.environ.pop(key)
    bridge_key=secrets.token_urlsafe(48);password=secrets.token_urlsafe(20)
    brand='00000000-0000-4000-8000-000000000001';workspace='00000000-0000-4000-8000-000000000002';staff='00000000-0000-4000-8000-000000000003'
    for name,value in [('keys',{'signal':bridge_key}),('hub-bindings',{'signal':{brand:workspace}}),('host-bindings',{brand:workspace}),('flags',{'enabled':True})]:(private/name).write_text(json.dumps(value),encoding='utf-8')
    (private/'host-key').write_text(bridge_key,encoding='utf-8')
    os.environ.update(DATABASE_URL='sqlite:///'+str(private/'signal.sqlite'),SIGNAL_ENV='test',STAFF_SESSION_SECRET=secrets.token_urlsafe(48),SIGNAL_READY_REQUIRE_DB='false',SIGNAL_READY_REQUIRE_REDIS='false',MEDIA_ROOT=str(private/'media'),MEDIA_WRITE_ORIGINALS_TO_SIGNAL='true',AI_HUB_ENABLED='1',AI_HUB_BRIDGE_KEY_FILE=str(private/'host-key'),AI_HUB_BINDINGS_FILE=str(private/'host-bindings'),AI_HUB_URL='http://127.0.0.1:8090',AI_HUB_BROWSER_ORIGINS='http://127.0.0.1:8091')
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.config import get_settings
    get_settings.cache_clear()
    from app.db import Base,get_db
    from app.models import Brand,Staff,Workspace
    from app.auth.passwords import hash_password
    from app.main import app as signal
    from hub.api import create_app
    from hub.config import Settings
    import uvicorn
    engine=create_engine(os.environ['DATABASE_URL'],connect_args={'check_same_thread':False});Base.metadata.create_all(engine);Session=sessionmaker(engine,expire_on_commit=False)
    with Session.begin() as db:
        db.add(Workspace(id=workspace,slug='fixture',name='Учебная команда'));db.flush()
        db.add(Brand(id=brand,workspace_id=workspace,slug='fixture',name='Учебный проект',product_tag='fixture'))
        db.add(Staff(id=staff,email='operator@example.test',password_hash=hash_password(password),display_name='Учебный оператор',workspace_id=workspace,is_workspace_admin=True))
    def database():
        with Session() as db:yield db
    signal.dependency_overrides[get_db]=database
    class FixtureProvider:
        async def chat(self,messages):
            await asyncio.sleep(.8)
            return 'Добро пожаловать на учебный курс!',{'prompt_eval_count':35,'eval_count':12}
    settings=Settings('sqlite:///'+str(private/'hub.sqlite'),str(private/'keys'),str(private/'hub-bindings'),str(private/'flags'),'sha256:'+'1'*64,model=os.getenv('G1_FIXTURE_MODEL','llama3.2:1b'))
    if os.getenv("G1_FIXTURE_CATALOG")=="1":
        catalog=private/"local-models.json"
        catalog.write_text(json.dumps({"llama3.2:1b":"sha256:"+"1"*64,"llama3.2:3b":"sha256:"+"2"*64}))
        os.environ["HUB_MODEL_CATALOG_FILE"]=str(catalog)
    if os.getenv("G1_FIXTURE_OPENROUTER")=="1":
        (private/"or-key").write_text("sk-or-v1-"+"fixture"*10)
        (private/"or-flags").write_text(json.dumps({"enabled":True}))
        os.environ["HUB_OPENROUTER_KEY_FILE"]=str(private/"or-key")
        os.environ["HUB_OPENROUTER_FLAGS_FILE"]=str(private/"or-flags")
    hub=create_app(settings,FixtureProvider());hub.state.store.migrate()
    async def worker():
        while True:
            await hub.state.workspace.knowledge.flush_one()
            await hub.state.workspace.jobs.once()
            await hub.state.runtime.once()
            await asyncio.sleep(.1)
    threading.Thread(target=lambda:asyncio.run(worker()),daemon=True).start()
    threading.Thread(target=lambda:uvicorn.run(hub,host='127.0.0.1',port=8090,log_level='error',access_log=False),daemon=True).start()
    (private/'login.json').write_text(json.dumps({'email':'operator@example.test','password':password}),encoding='utf-8')
    uvicorn.run(signal,host='127.0.0.1',port=8091,log_level='error',access_log=False)
if __name__=='__main__':main()
