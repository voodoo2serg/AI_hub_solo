import asyncio,dataclasses,json,os,unittest,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
from hub.openrouter import MODEL,CANONICAL,PIN,OpenRouter,CostUnverified
from hub.provider import payload_bytes
from hub.control import table
from sqlalchemy import select
spec=importlib.util.spec_from_file_location('or_core',Path(__file__).parents[1]/'g2/test_core.py');core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)

class OpenRouterTests(unittest.TestCase):
    req=core.CoreTests.req
    op=core.CoreTests.op
    create=core.CoreTests.create
    history=core.CoreTests.history
    def setUp(self):
        core.CoreTests.setUp(self)
        (self.root/'or-key').write_text('sk-or-v1-'+('fixture'*10))
        (self.root/'or-flag').write_text(json.dumps({'enabled':True}))
        self.extra=patch.dict(os.environ,{'HUB_OPENROUTER_KEY_FILE':str(self.root/'or-key'),'HUB_OPENROUTER_FLAGS_FILE':str(self.root/'or-flag')});self.extra.start()
        self.remote=dataclasses.replace(self.s,model=MODEL,model_digest=PIN)
    def tearDown(self):self.extra.stop();core.CoreTests.tearDown(self)
    def remote_spec(self):
        current=self.op('settings.get').json()
        r=self.op('settings.save',{**current['spec'],'fixed_model':MODEL,'mode':'free-only','local_only':False,'external_enabled':True},rev=current['revision'])
        self.assertEqual(r.status_code,200,r.text)
    def mock(self,cost=0,pricing='0',canonical=CANONICAL,status=200):
        calls=[]
        def handler(req):
            calls.append(req)
            if req.url.path.endswith('/models'):return httpx.Response(status,json={'data':[{'id':MODEL,'canonical_slug':canonical,'pricing':{'prompt':pricing,'completion':'0'}}]})
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':'Учебный ответ','reasoning_details':[{'text':'never-publish'}]}}],'usage':{'cost':cost,'prompt_tokens':12,'completion_tokens':5}})
        original=httpx.AsyncClient
        return calls,patch('hub.openrouter.httpx.AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    def test_explicit_server_admission_and_no_arbitrary_endpoint(self):
        self.remote.validate();self.assertIn(MODEL,self.s.admitted_models())
        (self.root/'or-flag').write_text(json.dumps({'enabled':False}))
        with self.assertRaises(ValueError):self.s.for_model(MODEL)
        with patch.dict(os.environ,{'HUB_OPENROUTER_URL':'https://other.invalid/api/v1'}):
            with self.assertRaises(ValueError):self.remote.validate()
    def test_zero_priced_route_final_text_only_and_key_not_in_payload(self):
        calls,mock=self.mock()
        with mock:answer,usage=asyncio.run(OpenRouter(self.remote).chat([{'role':'user','content':'Привет'}]))
        self.assertEqual(answer,'Учебный ответ');self.assertNotIn('reasoning',str(usage));self.assertEqual(usage['provider_cost_usd'],'0')
        body=json.loads(calls[-1].content);self.assertEqual(body['provider']['max_price'],{'prompt':0,'completion':0,'request':0});self.assertFalse(body['provider']['allow_fallbacks'])
        self.assertFalse(body['reasoning']['enabled']);self.assertTrue(body['reasoning']['exclude']);self.assertNotIn('sk-or-',calls[-1].content.decode());self.assertNotIn('Authorization',calls[0].headers)
        self.assertEqual(payload_bytes(self.remote,[{'role':'user','content':'Привет'}]),calls[-1].content)
    def test_changed_alias_nonzero_price_or_security_denial_prevent_post(self):
        for kwargs in [{'pricing':'0.01'},{'canonical':'changed'},{'status':403}]:
            calls,mock=self.mock(**kwargs)
            with mock:
                with self.assertRaises((ValueError,httpx.HTTPError)):asyncio.run(OpenRouter(self.remote).chat([{'role':'user','content':'Привет'}]))
            self.assertEqual(len(calls),1)
    def test_unknown_or_nonzero_cost_is_not_reported_as_free(self):
        for cost in [None,'0.5','NaN']:
            _,mock=self.mock(cost=cost)
            with mock:
                with self.assertRaises(CostUnverified):asyncio.run(OpenRouter(self.remote).chat([{'role':'user','content':'Привет'}]))
    def test_external_route_requires_current_model_and_explicit_confirmation(self):
        self.remote_spec();cid=self.create()
        automation=self.op('jobs.create',{'conversation_id':cid,'operation_key':'remote-workflow-1','steps':[{'key':'reply','operation':'agent.invoke','input':{'text':'Привет'},'depends_on':[]}]})
        self.assertEqual(automation.status_code,422)
        turn={'text':'Привет','version':0,'request_key':'remote-test-1','synthetic_confirmed':True}
        path='/v1/conversations/'+cid+'/messages'
        self.assertEqual(self.req('POST',path,turn).status_code,422)
        self.assertEqual(self.req('POST',path,{**turn,'expected_model':'llama3.2:1b','external_confirmed':True}).status_code,409)
        r=self.req('POST',path,{**turn,'expected_model':MODEL,'external_confirmed':True});self.assertEqual(r.status_code,200,r.text)
        asyncio.run(self.app.state.runtime.once());self.assertEqual(self.history(cid)['jobs'][0]['state'],'COMPLETED')
        trace=self.op('trace.get',id=r.json()['job_id']).json()['context']['manifest']
        self.assertTrue(trace['route']['external']);self.assertEqual(trace['data_transfer']['recipient'],'openrouter.ai');self.assertEqual(trace['route']['digest_kind'],'admission-policy-sha256')
    def test_unknown_cost_preserves_unknown_ledger_and_stops_next_cloud_job(self):
        self.remote_spec();cid=self.create()
        class BadCost:
            async def chat(self,rows):raise CostUnverified('0.01')
        self.app.state.runtime.provider=BadCost()
        body={'text':'Привет','version':0,'request_key':'unknown-cost-1','synthetic_confirmed':True,'expected_model':MODEL,'external_confirmed':True}
        r=self.req('POST','/v1/conversations/'+cid+'/messages',body);self.assertEqual(r.status_code,200)
        asyncio.run(self.app.state.runtime.once());h=self.history(cid);self.assertEqual(h['jobs'][0]['error'],'provider_cost_unverified');self.assertEqual(len(h['messages']),1)
        with self.app.state.store.engine.connect() as db:self.assertEqual(db.scalar(select(table('reservations').c.state)),'UNKNOWN')
        body.update(version=2,request_key='unknown-cost-2')
        self.assertEqual(self.req('POST','/v1/conversations/'+cid+'/messages',body).status_code,503)

    def test_cloud_preflight_does_not_claim_local_only_or_generate(self):
        self.remote_spec();calls,mock=self.mock()
        with mock:r=self.op('pilot.run')
        self.assertEqual(r.status_code,200,r.text)
        checks={x['key']:x for x in r.json()['report']['checks']}
        self.assertFalse(checks['policy']['evidence']['local_only'])
        self.assertTrue(checks['policy']['evidence']['external_enabled'])
        self.assertEqual(checks['model']['status'],'PASS')
        self.assertEqual(len(calls),1)
