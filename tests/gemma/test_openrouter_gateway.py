import json,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from hub.openrouter_gateway import create_app
from hub.openrouter import wire

class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.flag=Path(self.tmp.name)/'flags';self.flag.write_text('{"enabled":true}')
        self.env=patch.dict(os.environ,{'HUB_OPENROUTER_FLAGS_FILE':str(self.flag)});self.env.start();self.client=TestClient(create_app())
        self.auth={'Authorization':'Bearer sk-or-v1-'+'fixture'*10}
    def tearDown(self):self.client.close();self.env.stop();self.tmp.cleanup()
    def test_disabled_or_unapproved_routes_never_forward(self):
        self.flag.write_text('{"enabled":false}')
        self.assertEqual(self.client.get('/api/v1/models').status_code,503)
        self.assertEqual(self.client.get('/anything').status_code,404)
        self.assertEqual(self.client.get('/api/v1/chat/completions').status_code,405)
    def test_only_exact_free_body_is_admitted(self):
        body=wire(SimpleNamespace(output_tokens=48),[{'role':'user','content':'Привет'}])
        self.assertEqual(self.client.post('/api/v1/chat/completions',json=body).status_code,401)
        for mutate in [lambda x:x.update(model='paid:model'),lambda x:x.update(max_tokens=999),lambda x:x.update(provider={})]:
            bad={**body};mutate(bad)
            self.assertEqual(self.client.post('/api/v1/chat/completions',json=bad,headers=self.auth).status_code,422)
    def test_target_is_fixed_https_and_provider_denial_is_not_bypassed(self):
        calls=[]
        def handler(req):calls.append(req);return httpx.Response(403,json={'error':'security policy'})
        original=httpx.AsyncClient
        with patch('hub.openrouter_gateway.httpx.AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            self.assertEqual(self.client.get('/api/v1/models').status_code,403)
        self.assertEqual(len(calls),1);self.assertEqual(str(calls[0].url),'https://openrouter.ai/api/v1/models');self.assertNotIn('Authorization',calls[0].headers)
