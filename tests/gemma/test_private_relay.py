import asyncio,hashlib,http.client,importlib.util,json,os,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import httpx
from hub.openrouter import MODELS,PINS,OpenRouter,provider_data_policy,wire
from hub.openrouter_gateway import upstream

spec=importlib.util.spec_from_file_location('private_relay',Path(__file__).parents[2]/'deploy/openrouter_us_gateway.py')
relay=importlib.util.module_from_spec(spec);spec.loader.exec_module(relay)

class ModelPolicyTests(unittest.TestCase):
    def test_retention_and_training_require_separate_exact_opt_in(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'policy'
            with patch.dict(os.environ,{'HUB_OPENROUTER_DATA_POLICY_FILE':str(path)}):
                self.assertEqual(provider_data_policy(),'deny')
                for bad in [{},{'allow_provider_retention_and_training':False,'models':sorted(MODELS)},
                            {'allow_provider_retention_and_training':True,'models':['paid:model']},
                            {'allow_provider_retention_and_training':1,'models':sorted(MODELS)}]:
                    path.write_text(json.dumps(bad));self.assertEqual(provider_data_policy(),'deny')
                path.write_text(json.dumps({'allow_provider_retention_and_training':True,'models':sorted(MODELS)}))
                self.assertEqual(provider_data_policy(),'allow')
                for model in MODELS:
                    body=wire(SimpleNamespace(model=model,output_tokens=48),[{'role':'user','content':'Synthetic test'}])
                    self.assertTrue(relay.validate_request(body,True));self.assertFalse(relay.validate_request(body,False))
                    self.assertEqual(body['provider']['max_price'],{'prompt':0,'completion':0,'request':0})
    def test_only_fixed_tailnet_peer_and_port_can_be_selected(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'upstream'
            with patch.dict(os.environ,{'HUB_OPENROUTER_UPSTREAM_FILE':str(path)}):
                good={'base_url':'http://100.107.20.101:18089/api/v1','tailnet_peer':'100.107.20.101'}
                path.write_text(json.dumps(good));self.assertEqual(upstream(),good['base_url'])
                for url in ['http://example.org:18089/api/v1','http://127.0.0.1:18089/api/v1','http://100.107.20.101:80/api/v1','http://100.107.20.101:18089/api/v1?x=1','http://secret@100.107.20.101:18089/api/v1']:
                    path.write_text(json.dumps({**good,'base_url':url}))
                    with self.assertRaises(ValueError):upstream()
    def test_distinct_pins_and_no_paid_model_or_silent_fallback(self):
        self.assertEqual(len(set(PINS.values())),2)
        for model in MODELS:
            data=wire(SimpleNamespace(model=model,output_tokens=48),[{'role':'user','content':'Test'}])
            self.assertFalse(data['provider']['allow_fallbacks'])
        with self.assertRaises(ValueError):wire(SimpleNamespace(model='paid:model',output_tokens=48),[])

class RelayHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(('127.0.0.1',0),relay.Handler)
        self.token='sk-or-v1-'+('synthetic'*8)
        self.server.allowed_source='127.0.0.1';self.server.key_hash=hashlib.sha256(self.token.encode()).hexdigest()
        self.server.allow_data_use=False
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def request(self,method,path,body=None,token=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        headers={'Authorization':'Bearer '+token} if token else {}
        connection.request(method,path,body=json.dumps(body) if body is not None else None,headers=headers)
        response=connection.getresponse();status=response.status;response.read();connection.close();return status
    def test_wrong_peer_and_unknown_routes_are_rejected(self):
        self.assertEqual(self.request('GET','/api/v1/auth/key'),404)
        self.assertEqual(self.request('GET','/api/v1/models?url=https://other.invalid'),404)
        self.server.allowed_source='100.82.237.123'
        self.assertEqual(self.request('GET','/api/v1/models'),403)
    def test_missing_or_different_api_key_and_invalid_policy_never_forward(self):
        body=wire(SimpleNamespace(output_tokens=48),[{'role':'user','content':'Synthetic'}])
        with patch.object(relay.urllib.request,'build_opener') as opener:
            self.assertEqual(self.request('POST','/api/v1/chat/completions',body),401)
            self.assertEqual(self.request('POST','/api/v1/chat/completions',body,'sk-or-v1-'+'wrong'*20),401)
            for change in [{'model':'paid:model'},{'max_tokens':10000},{'provider':{}},{'messages':[{'role':'user','content':'x'*1001}]}]:
                self.assertEqual(self.request('POST','/api/v1/chat/completions',{**body,**change},self.token),422)
            opener.assert_not_called()
    def test_admitted_model_forwards_only_fixed_https_target(self):
        body=wire(SimpleNamespace(model='nvidia/nemotron-3.5-lightning:free',output_tokens=48),[{'role':'user','content':'Synthetic'}])
        class Reply:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,limit):return b'{"usage":{"cost":0},"choices":[]}'
        with patch.object(relay.urllib.request,'build_opener') as opener:
            opener.return_value.open.return_value=Reply()
            self.assertEqual(self.request('POST','/api/v1/chat/completions',body,self.token),200)
            request=opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url,'https://openrouter.ai/api/v1/chat/completions')
            self.assertNotIn(self.token,request.data.decode())

spec=importlib.util.spec_from_file_location('relay_core',Path(__file__).parents[1]/'g2/test_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)

class NvidiaWorkspaceTests(unittest.TestCase):
    req=core.CoreTests.req
    op=core.CoreTests.op
    create=core.CoreTests.create
    history=core.CoreTests.history
    def setUp(self):
        core.CoreTests.setUp(self)
        (self.root/'or-key').write_text('sk-or-v1-'+'fixture'*10)
        (self.root/'or-flag').write_text('{"enabled":true}')
        self.env=patch.dict(os.environ,{'HUB_OPENROUTER_KEY_FILE':str(self.root/'or-key'),'HUB_OPENROUTER_FLAGS_FILE':str(self.root/'or-flag')});self.env.start()
    def tearDown(self):self.env.stop();core.CoreTests.tearDown(self)
    def test_nvidia_is_external_in_catalog_contract_settings_and_trace(self):
        name='nvidia/nemotron-3.5-lightning:free'
        models=self.op('models.list').json()['items'];row=next(m for m in models if m['name']==name)
        self.assertTrue(row['external']);self.assertEqual(row['admission'],'openrouter-free-text')
        current=self.op('settings.get').json()
        r=self.op('settings.save',{**current['spec'],'fixed_model':name,'mode':'free-only','local_only':False,'external_enabled':True},rev=current['revision'])
        self.assertEqual(r.status_code,200,r.text)
        cid=self.create();body={'text':'Synthetic task','version':0,'request_key':'nvidia-1','synthetic_confirmed':True,'expected_model':name}
        path='/v1/conversations/'+cid+'/messages'
        self.assertEqual(self.req('POST',path,body).status_code,422)
        r=self.req('POST',path,{**body,'external_confirmed':True});self.assertEqual(r.status_code,200,r.text)
        asyncio.run(self.app.state.runtime.once())
        trace=self.op('trace.get',id=r.json()['job_id']).json()['context']['manifest']
        self.assertTrue(trace['route']['external']);self.assertEqual(trace['route']['chosen'],name)
        self.assertEqual(trace['data_transfer']['recipient'],'openrouter.ai')

if __name__=='__main__':unittest.main()
