import asyncio
import json
import os
import pathlib
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select,update

from hub.api import create_app
from hub.control import table
from hub.db import jobs
from hub.policy import clean
from hub.working_mode import sign,verify
from tests.g1 import test_runtime


class WorkingModeTests(unittest.TestCase):
    def setUp(self):
        self.h=test_runtime.RuntimeTests();self.h.setUp()
        self.policy=self.h.root/'working.json'
        self.policy.write_text(json.dumps({'version':1,'workspaces':{'workspace-one':['signal:brand-one']}}))
        self.env=patch.dict(os.environ,{'HUB_WORKING_SCOPES_FILE':str(self.policy)})
        self.env.start()
        self.h.principal.update(data_class='production',caps=['chat','hub.manage','memory.write','memory.review','inspect'])

    def tearDown(self):
        self.env.stop();self.h.tearDown()

    def op(self,op,data=None,iid=None,revision=None):
        return self.h.request('POST','/v1/workspace',{'op':op,'data':data or {},'id':iid,'expected_revision':revision})

    def send(self,cid,text='Свяжись с client@example.org, телефон +7 999 123 45 67'):
        return self.h.request('POST',f'/v1/conversations/{cid}/messages',{'text':text,'request_key':'working-mode-request','version':0})

    def test_real_text_without_checkbox_is_persisted_with_correct_context_class(self):
        cid=self.h.create();response=self.send(cid);self.assertEqual(response.status_code,200,response.text)
        self.h.provider.answer='Контакт client@example.org сохранён в переписке.'
        asyncio.run(self.h.app.state.runtime.once())
        history=self.h.history(cid);self.assertEqual(history['jobs'][0]['state'],'COMPLETED',history)
        self.assertIn('client@example.org',history['messages'][0]['content'])
        with self.h.app.state.store.engine.connect() as db:
            context=db.execute(select(table('run_contexts'))).mappings().one()
            self.assertEqual(context['manifest']['data_transfer']['class'],'production')
            self.assertEqual(context['manifest']['context']['reserved_output'],256)
            self.assertEqual(context['manifest']['context']['effective_window'],4096)
        self.assertIn('real work',self.h.provider.calls[0][0]['content'])
        fresh=create_app(self.h.settings,self.h.provider)
        with TestClient(fresh) as client:self.assertEqual(client.get('/health/ready').status_code,200)
        fresh.state.store.engine.dispose()

    def test_contact_and_secret_filters_are_distinct(self):
        clean('client@example.org +7 999 123 45 67',True)
        for text in ['secret=example-credential','пароль=пример-секрета','sk-or-v1-'+'a'*64]:
            with self.assertRaises(HTTPException):clean(text,True)
            cid=self.h.create();self.assertEqual(self.send(cid,text).status_code,422)
            self.assertEqual(self.h.history(cid)['messages'],[])

    def test_scope_and_workspace_cannot_be_forged(self):
        other={**self.h.principal,'scope':'unlisted-brand'}
        self.assertEqual(self.h.request('POST','/v1/conversations',{},principal=other).status_code,401)
        self.assertEqual(self.h.request('POST','/v1/conversations',{},principal={**self.h.principal,'workspace':'other'}).status_code,401)
        self.assertEqual(self.h.request('POST','/v1/conversations',{},principal={**self.h.principal,'data_class':'synthetic'}).status_code,401)
        mapping=json.loads((self.h.root/'bindings').read_text());mapping['signal']['other-brand']='workspace-one';(self.h.root/'bindings').write_text(json.dumps(mapping))
        other={**self.h.principal,'scope':'other-brand'}
        self.assertEqual(self.h.request('POST','/v1/conversations',{},principal=other).status_code,401)
        synthetic={**other,'data_class':'synthetic'}
        r=self.h.request('POST','/v1/conversations',{},principal=synthetic);self.assertEqual(r.status_code,200)
        cid=r.json()['id']
        body={'text':'buyer@example.org','request_key':'synthetic-request','version':0,'synthetic_confirmed':True}
        self.assertEqual(self.h.request('POST',f'/v1/conversations/{cid}/messages',body,principal=synthetic).status_code,422)
        self.assertEqual(self.h.request('GET',f'/v1/conversations/{cid}',principal=self.h.principal).status_code,404)

    def test_missing_corrupt_or_revoked_policy_fails_closed(self):
        for value in ['{}','{bad',json.dumps({'version':True,'workspaces':{'workspace-one':['signal:brand-one']}})]:
            self.policy.write_text(value)
            self.assertEqual(self.h.request('GET','/v1/conversations').status_code,401)
        self.policy.unlink();self.assertFalse(self.h.settings.production_allowed('signal:brand-one','workspace-one'))

    def test_revoke_cancels_pending_and_running_production(self):
        cid=self.h.create();self.assertEqual(self.send(cid).status_code,200)
        self.policy.write_text('{"version":1,"workspaces":{}}')
        asyncio.run(self.h.app.state.runtime.once())
        with self.h.app.state.store.engine.connect() as db:self.assertEqual(db.scalar(select(jobs.c.error)),'profile_changed')
        self.assertEqual(self.h.provider.calls,[])

    def test_memory_and_history_survive_model_change(self):
        cid=self.h.create();self.send(cid);asyncio.run(self.h.app.state.runtime.once())
        response=self.op('memory.propose',{'text':'Организатор: client@example.org','source':{'kind':'manual'},'visibility':'personal','kind':'fact'})
        self.assertEqual(response.status_code,200,response.text);m=response.json()
        r=self.op('memory.review',iid=m['id'],revision=m['revision']);self.assertEqual(r.status_code,200,r.text)
        r=self.op('memory.approve',iid=m['id'],revision=r.json()['revision']);self.assertEqual(r.status_code,200,r.text)
        catalog=self.h.root/'catalog';catalog.write_text(json.dumps({'llama3.2:1b':self.h.settings.model_digest,'llama3.2:3b':'sha256:'+'3'*64}))
        with patch.dict(os.environ,{'HUB_MODEL_CATALOG_FILE':str(catalog)}):
            current=self.op('settings.get').json()
            with self.h.app.state.store.engine.begin() as db:
                version=db.execute(select(table('agent_versions'))).mappings().one()
                db.execute(update(table('agent_versions')).where(table('agent_versions').c.id==version['id']).values(spec={**version['spec'],'instructions':'Use the course rule: never invent a course date.'}))
            result=self.op('settings.save',{**current['spec'],'fixed_model':'llama3.2:3b'},revision=current['revision'])
            self.assertEqual(result.status_code,200,result.text)
            next_cid=self.h.create();self.assertEqual(self.send(next_cid,'Напомни, кто организатор').status_code,200)
            asyncio.run(self.h.app.state.runtime.once())
            self.assertTrue(any('client@example.org' in row['content'] for row in self.h.provider.calls[-1]))
            self.assertIn('never invent a course date',self.h.provider.calls[-1][0]['content'])
        self.assertEqual(len(self.h.history(cid)['messages']),2)
        self.assertEqual(self.op('memory.list').json()['items'][0]['state'],'approved')
        with self.h.app.state.store.engine.connect() as db:
            self.assertEqual(len(list(db.scalars(select(table('agent_versions').c.id)))),2)
            self.assertEqual(len(list(db.scalars(select(table('config_versions').c.id)))),2)

    def test_running_answer_is_discarded_when_policy_is_revoked(self):
        async def exercise():
            cid=self.h.create();self.send(cid);self.h.provider.delay=1
            worker=asyncio.create_task(self.h.app.state.runtime.once())
            while not self.h.provider.active:await asyncio.sleep(.01)
            self.policy.write_text('{"version":1,"workspaces":{}}')
            await worker
            from hub.db import messages
            with self.h.app.state.store.engine.connect() as db:
                self.assertEqual(db.scalar(select(jobs.c.state)),'CANCELLED')
                self.assertEqual(len(list(db.scalars(select(messages.c.id)))),1)
        asyncio.run(exercise())

    def test_real_history_is_never_reclassified_as_synthetic_after_revocation(self):
        cid=self.h.create();self.send(cid);asyncio.run(self.h.app.state.runtime.once())
        self.policy.write_text('{"version":1,"workspaces":{}}')
        downgraded={**self.h.principal,'data_class':'synthetic'}
        self.assertEqual(self.h.request('GET','/v1/conversations/'+cid,principal=downgraded).status_code,401)
        self.assertEqual(self.h.request('POST','/v1/conversations',{},principal=downgraded).status_code,401)

    def test_working_grant_is_bound_to_body_scope_and_expiry(self):
        body=b'{"max_tokens":256}';secret='fixture-key-not-real'
        token=sign(secret,'signal:brand-one','workspace-one',body)
        self.assertTrue(verify(secret,token,body))
        self.assertFalse(verify(secret,token,body+b' '))
        self.assertFalse(verify('other',token,body))
        self.assertFalse(verify(secret,sign(secret,'signal:unlisted','workspace-one',body),body))
        with patch('hub.working_mode.time.time',return_value=0):self.assertFalse(verify(secret,token,body))

    def test_existing_readonly_jobs_work_with_production_data(self):
        cid=self.h.create()
        response=self.op('jobs.create',{'conversation_id':cid,'operation_key':'working-readonly-job','steps':[{'key':'draft','operation':'agent.invoke','input':{'text':'Подготовь письмо для client@example.org'},'depends_on':[]}]})
        self.assertEqual(response.status_code,200,response.text);jid=response.json()['id']
        state='CREATED'
        for expected in ['PLANNING','VALIDATING','SIMULATING','RUNNING']:
            r=self.op('jobs.advance',{'expected_state':state},iid=jid);self.assertEqual(r.status_code,200,r.text)
            state=r.json()['state'];self.assertEqual(state,expected)
        async def work():
            for _ in range(5):
                await self.h.app.state.workspace.jobs.once();await self.h.app.state.runtime.once()
        asyncio.run(work())
        with self.h.app.state.store.engine.connect() as db:self.assertEqual(db.scalar(select(jobs.c.state).where(jobs.c.id==jid)),'COMPLETED')


if __name__=='__main__':unittest.main()
