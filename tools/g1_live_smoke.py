"""Explicit isolated G1 acceptance. Never point these fixture-only settings at production."""
import json,os,pathlib,re,secrets,subprocess,sys,tempfile,time
import httpx
from sqlalchemy import select,text,update,func
from sqlalchemy.exc import DBAPIError
from hub.auth import sign_headers
from hub.db import Store,jobs,messages,slot

def main():
    if os.getenv('G1_ISOLATED_ACCEPTANCE')!='1':raise SystemExit('Explicit isolated acceptance required')
    interfaces=[x.split(':',1)[0].strip() for x in pathlib.Path('/proc/net/dev').read_text().splitlines()[2:]]
    if interfaces!=['lo']:raise SystemExit('An offline network namespace is required')
    migrate=Store(os.environ['G1_MIGRATOR_URL']);migrate.migrate();migrate.migrate()
    runtime=Store(os.environ['G1_RUNTIME_URL'])
    with runtime.engine.connect() as db:
        role=db.execute(text('SELECT current_user,rolsuper,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=current_user')).one()
        assert role[0]=='hub_runtime' and not any(role[1:])
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp);key=secrets.token_urlsafe(48)
        for name,value in [('keys',{'signal':key}),('bindings',{'signal':{'fixture-brand':'fixture-workspace'}}),('flags',{'enabled':True})]:(root/name).write_text(json.dumps(value))
        with httpx.Client(trust_env=False) as client:tags=client.get('http://127.0.0.1:11434/api/tags').json()
        digest=next(x['digest'] for x in tags['models'] if x['name']=='llama3.2:1b')
        if not digest.startswith('sha256:'):digest='sha256:'+digest
        env={k:v for k,v in os.environ.items() if not k.startswith(('G1_','POSTGRES_'))}
        env.update(HUB_DATABASE_URL=os.environ['G1_RUNTIME_URL'],HUB_KEYS_FILE=str(root/'keys'),HUB_BINDINGS_FILE=str(root/'bindings'),HUB_FLAGS_FILE=str(root/'flags'),HUB_MODEL_DIGEST=digest,HUB_OLLAMA_URL='http://127.0.0.1:11434')
        principal={'actor':'fixture-actor','workspace':'fixture-workspace','scope':'fixture-brand','audience':'solo-ai-hub','data_class':'synthetic'}
        log=(root/'services.log').open('wb');api=None;worker=None
        try:
            api=subprocess.Popen([sys.executable,'-m','uvicorn','hub.api:create_app','--factory','--host','127.0.0.1','--port','8090','--no-access-log'],env=env,stdout=log,stderr=log)
            with httpx.Client(base_url='http://127.0.0.1:8090',trust_env=False,timeout=8) as client:
                for _ in range(60):
                    try:
                        if client.get('/health/ready').status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.25)
                else:raise RuntimeError('API did not become ready')
                worker=subprocess.Popen([sys.executable,'-m','hub.worker'],env=env,stdout=log,stderr=log)
                def request(method,path,payload=None,p=principal):
                    raw=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else b''
                    response=client.request(method,path,content=raw,headers={**sign_headers(key,'signal',p,method,path,raw),'content-type':'application/json'})
                    assert response.status_code==200,(path,response.status_code,response.text[:200])
                    return response.json()
                assert client.get('/v1/conversations').status_code==401
                cid=request('POST','/v1/conversations',{})['id'];version=0;answers=[];latencies=[]
                for index,prompt in enumerate(['Коротко поздоровайся с участником учебного курса.','Предложи короткое название учебного курса по коммуникациям.','Одним предложением объясни, что такое учебный пример.']):
                    began=time.monotonic()
                    request('POST',f'/v1/conversations/{cid}/messages',{'text':prompt,'version':version,'request_key':'live-fixture-'+str(index),'synthetic_confirmed':True})
                    while time.monotonic()-began<65:
                        history=request('GET','/v1/conversations/'+cid)
                        state=history['jobs'][0]['state']
                        if state not in {'CREATED','RUNNING'}:break
                        time.sleep(.6)
                    assert state=='COMPLETED',history['jobs'][0]
                    answer=history['messages'][-1]['content'];assert re.search('[А-Яа-яЁё]',answer)
                    answers.append(answer);latencies.append(round(time.monotonic()-began,2));version=history['version']
                raw=b'';path='/v1/conversations/'+cid;headers=sign_headers(key,'signal',{**principal,'actor':'other'},'GET',path)
                assert client.get(path,headers=headers).status_code==404
                api.terminate();api.wait(timeout=10)
                api=subprocess.Popen([sys.executable,'-m','uvicorn','hub.api:create_app','--factory','--host','127.0.0.1','--port','8090','--no-access-log'],env=env,stdout=log,stderr=log)
                for _ in range(40):
                    try:
                        if client.get('/health/ready').status_code==200:break
                    except httpx.HTTPError:pass
                    time.sleep(.25)
                assert len(request('GET','/v1/conversations/'+cid)['messages'])==6
                try:
                    with runtime.engine.begin() as db:db.execute(update(messages).values(content='forbidden update'))
                except DBAPIError:immutable=True
                else:raise AssertionError('Runtime role could rewrite history')
                # Actual process death plus an explicit simulated expired lease.
                jid=request('POST',f'/v1/conversations/{cid}/messages',{'text':'Напиши короткое приветствие','version':version,'request_key':'interrupted-fixture','synthetic_confirmed':True})['job_id']
                for _ in range(50):
                    h=request('GET','/v1/conversations/'+cid)
                    if h['jobs'][0]['state']=='RUNNING':break
                    time.sleep(.05)
                worker.kill();worker.wait(timeout=10)
                with runtime.engine.begin() as db:
                    db.execute(update(jobs).where(jobs.c.id==jid).values(lease_until=0))
                    db.execute(update(slot).where(slot.c.id==1).values(until=0))
                worker=subprocess.Popen([sys.executable,'-m','hub.worker'],env=env,stdout=log,stderr=log)
                for _ in range(30):
                    h=request('GET','/v1/conversations/'+cid)
                    if h['jobs'][0]['state']=='FAILED':break
                    time.sleep(.2)
                assert h['jobs'][0]['error']=='interrupted_unknown_no_retry'
                assert len(h['messages'])==7
                with runtime.engine.connect() as db:assert db.scalar(select(func.sum(jobs.c.spent_minor)))==0
                (root/'flags').write_text('{"enabled":false}')
                assert client.get('/v1/conversations').status_code==503
                result={'status':'PASS','scope':'offline PostgreSQL + real local Ollama; native sessions tested separately; interactive Keycloak login not tested','model_digest':digest,'answers':answers,'latency_seconds':latencies,'api_restart_preserved_messages':6,'runtime_role_immutable_history':immutable,'worker_crash_recovery':'failed_unknown_without_retry; expired lease simulated','external_network_interfaces':interfaces,'paid_minor':0}
                print(json.dumps(result,ensure_ascii=False),flush=True)
        finally:
            for process in [api,worker]:
                if process and process.poll() is None:process.terminate();process.wait(timeout=15)
            log.close();runtime.engine.dispose();migrate.engine.dispose()
if __name__=='__main__':main()
