import asyncio,json,pathlib,tempfile,time,unittest
from fastapi.testclient import TestClient
from sqlalchemy import select,update,insert,func
from hub.api import create_app
from hub.auth import sign_headers
from hub.config import Settings
from hub.db import jobs,messages,slot,uid,versions,audit

KEY='g1-unit-test-fixture-key-not-for-deployment-0001'
DIGEST='sha256:'+'1'*64
class Provider:
    def __init__(self):self.calls=[];self.delay=0;self.answer='Учебный ответ';self.active=0;self.maximum=0
    async def chat(self,rows):
        self.calls.append(rows);self.active+=1;self.maximum=max(self.maximum,self.active)
        try:
            await asyncio.sleep(self.delay)
            return self.answer,{'prompt_eval_count':30,'eval_count':5}
        finally:self.active-=1

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        for name,value in [('keys',{'signal':KEY}),('bindings',{'signal':{'brand-one':'workspace-one'}}),('flags',{'enabled':True})]:(self.root/name).write_text(json.dumps(value))
        self.settings=Settings('sqlite:///'+str(self.root/'hub.sqlite'),str(self.root/'keys'),str(self.root/'bindings'),str(self.root/'flags'),DIGEST)
        self.provider=Provider();self.app=create_app(self.settings,self.provider);self.app.state.store.migrate();self.client=TestClient(self.app)
        self.principal={'actor':'actor-one','workspace':'workspace-one','scope':'brand-one','audience':'solo-ai-hub','data_class':'synthetic'}
    def tearDown(self):self.client.close();self.app.state.store.engine.dispose();self.tmp.cleanup()
    def request(self,method,path,body=None,principal=None):
        raw=json.dumps(body).encode() if body is not None else b''
        return self.client.request(method,path,content=raw,headers={**sign_headers(KEY,'signal',principal or self.principal,method,path,raw),'content-type':'application/json'})
    def create(self):return self.request('POST','/v1/conversations',{}).json()['id']
    def turn(self,cid,key='request-key-0001',text='Напиши приветствие',version=0):
        return self.request('POST',f'/v1/conversations/{cid}/messages',{'text':text,'request_key':key,'version':version,'synthetic_confirmed':True})
    def history(self,cid):return self.request('GET','/v1/conversations/'+cid).json()
    def test_roundtrip_restart_and_idempotency(self):
        cid=self.create();r=self.turn(cid);self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(asyncio.run(self.app.state.runtime.once()))
        history=self.history(cid);self.assertEqual([x['role'] for x in history['messages']],['user','assistant'])
        self.assertEqual(self.turn(cid).json()['duplicate'],True)
        self.assertEqual(self.turn(cid,text='Изменённый текст').status_code,409)
        self.assertEqual(len(self.provider.calls),1)
        with self.app.state.store.engine.connect() as db:
            completed=db.execute(select(audit.c.actor,audit.c.workspace).where(audit.c.kind=='generation.completed')).mappings().one()
            self.assertEqual(dict(completed),{'actor':'actor-one','workspace':'workspace-one'})
        fresh=create_app(self.settings,self.provider)
        with fresh.state.store.engine.connect() as db:self.assertEqual(db.scalar(select(func.count()).select_from(messages)),2)
        fresh.state.store.engine.dispose()
    def test_auth_replay_actor_scope_and_audience(self):
        self.assertEqual(self.client.get('/v1/conversations').status_code,401)
        headers=sign_headers(KEY,'signal',self.principal,'GET','/v1/conversations')
        self.assertEqual(self.client.get('/v1/conversations',headers=headers).status_code,200)
        self.assertEqual(self.client.get('/v1/conversations',headers=headers).status_code,401)
        cid=self.create()
        self.assertEqual(self.request('GET','/v1/conversations/'+cid,principal={**self.principal,'actor':'other'}).status_code,404)
        for field,value in [('workspace','foreign'),('scope','foreign'),('audience','wrong'),('data_class','production')]:
            self.assertEqual(self.request('GET','/v1/conversations',principal={**self.principal,field:value}).status_code,401)
        (self.root/'bindings').write_text('{}');self.assertEqual(self.request('GET','/v1/conversations').status_code,401)
    def test_privacy_validation_never_echoes_or_stores_rejected_input(self):
        cid=self.create()
        for text in ['secret=not-a-real-fixture-key','buyer@example.com','+7 999 123 45 67']:
            r=self.turn(cid,text=text);self.assertEqual(r.status_code,422);self.assertNotIn(text,r.text)
        body={'text':'x','request_key':'fixture-request','version':0,'synthetic_confirmed':True,'actor':'spoof'}
        r=self.request('POST',f'/v1/conversations/{cid}/messages',body);self.assertEqual(r.status_code,422);self.assertNotIn('spoof',r.text)
        self.assertEqual(self.history(cid)['messages'],[])
    def test_feature_flag_and_unknown_operations(self):
        (self.root/'flags').write_text('{"enabled":false}')
        self.assertEqual(self.request('GET','/v1/conversations').status_code,503)
        self.assertEqual(self.client.get('/health/live').status_code,200)
        self.assertEqual(self.client.get('/health/ready').status_code,200)
        (self.root/'flags').write_text('{"enabled":1}')
        self.assertEqual(self.request('GET','/v1/conversations').status_code,503)
        (self.root/'flags').write_text('broken')
        self.assertEqual(self.request('GET','/v1/conversations').status_code,503)
    def test_stale_version_busy_and_context_bound(self):
        cid=self.create();self.assertEqual(self.turn(cid,version=2).status_code,409)
        self.assertEqual(self.turn(cid,text='я'*500).status_code,422)
        self.assertEqual(self.turn(cid).status_code,200)
        self.assertEqual(self.turn(cid,key='request-key-0002',version=2).status_code,409)
        self.assertEqual(len(self.history(cid)['messages']),1)
    def test_cancel_and_kill_switch_discard_running_answer(self):
        async def exercise(kill=False):
            cid=self.create();jid=self.turn(cid,key='request-'+str(kill)).json()['job_id'];self.provider.delay=2
            worker=asyncio.create_task(self.app.state.runtime.once())
            while not self.provider.active:await asyncio.sleep(.01)
            if kill:(self.root/'flags').write_text('{"enabled":false}')
            else:self.request('POST',f'/v1/conversations/{cid}/jobs/{jid}/cancel',{})
            await worker
            with self.app.state.store.engine.connect() as db:
                self.assertEqual(db.scalar(select(func.count()).select_from(messages).where(messages.c.conversation_id==cid)),1)
                self.assertEqual(db.scalar(select(jobs.c.state).where(jobs.c.id==jid)),'CANCELLED')
        asyncio.run(exercise());asyncio.run(exercise(True))
    def test_output_guard_no_hidden_reasoning_and_zero_spend(self):
        cid=self.create();self.turn(cid);self.provider.answer='bearer fixture-forbidden'
        asyncio.run(self.app.state.runtime.once());history=self.history(cid)
        self.assertEqual(len(history['messages']),1);self.assertEqual(history['jobs'][0]['error'],'output_filtered')
        with self.app.state.store.engine.connect() as db:self.assertEqual(db.scalar(select(jobs.c.spent_minor)),0)
    def test_expired_running_is_failed_without_retry(self):
        cid=self.create();jid=self.turn(cid).json()['job_id']
        with self.app.state.store.engine.begin() as db:db.execute(update(jobs).where(jobs.c.id==jid).values(state='RUNNING',lease_until=0,worker='lost'))
        asyncio.run(self.app.state.runtime.once());self.assertEqual(self.history(cid)['jobs'][0]['error'],'interrupted_unknown_no_retry');self.assertEqual(self.provider.calls,[])
    def test_generation_slot_and_queue_limit(self):
        for n in range(5):self.assertEqual(self.turn(self.create(),key='queue-key-'+str(n)).status_code,200)
        self.assertEqual(self.turn(self.create(),key='queue-key-overflow').status_code,429)
        async def two():
            self.provider.delay=.3
            await asyncio.gather(self.app.state.runtime.once(),self.app.state.runtime.once())
        asyncio.run(two());self.assertEqual(self.provider.maximum,1);self.assertEqual(len(self.provider.calls),1)
    def test_status_cursor_is_replayable_and_scoped(self):
        cid=self.create();self.turn(cid)
        r=self.request('GET',f'/v1/conversations/{cid}/events');self.assertIn('event: status',r.text)
        event=r.text.split('id: ')[1].split('\n')[0]
        path=f'/v1/conversations/{cid}/events';headers=sign_headers(KEY,'signal',self.principal,'GET',path)
        self.assertEqual(self.client.get(path,headers={**headers,'Last-Event-ID':event}).text,'')
    def test_local_provider_configuration_cannot_enable_external_routes(self):
        from dataclasses import replace
        for url in ['https://api.openai.com','http://169.254.169.254:11434','http://user:pass@ollama:11434','http://ollama:11434/evil']:
            with self.assertRaises(ValueError):replace(self.settings,ollama_url=url).validate()
    def test_profile_change_does_not_run_queued_job(self):
        cid=self.create();jid=self.turn(cid).json()['job_id']
        with self.app.state.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id==jid).values(model_digest='sha256:'+'2'*64))
        asyncio.run(self.app.state.runtime.once())
        self.assertEqual(self.history(cid)['jobs'][0]['error'],'profile_changed')
        self.assertEqual(self.provider.calls,[])
    def test_latest_history_window_retains_all_raw_messages(self):
        cid=self.create()
        with self.app.state.store.engine.begin() as db:
            db.execute(insert(messages),[{'id':uid(),'conversation_id':cid,'seq':i,'role':'user','content':'Учебный пример','created':time.time()} for i in range(1,206)])
        rows=self.history(cid)['messages']
        self.assertEqual([x['seq'] for x in rows],list(range(6,206)))
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(messages)),205)
        page=self.request('GET',f'/v1/conversations/{cid}?after=200').json()
        self.assertEqual([x['seq'] for x in page['messages']],[201,202,203,204,205])
    def test_non_hex_model_digest_is_not_admitted(self):
        from dataclasses import replace
        with self.assertRaises(ValueError):replace(self.settings,model_digest='sha256:'+'z'*64).validate()
    def test_unknown_schema_version_is_not_silently_admitted(self):
        with self.app.state.store.engine.begin() as db:
            db.execute(insert(versions).values(version='future_unsupported'))
        self.assertEqual(self.client.get('/health/ready').status_code,503)
        with self.assertRaises(RuntimeError):self.app.state.store.migrate()
if __name__=='__main__':unittest.main()


