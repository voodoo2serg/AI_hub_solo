import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch

from fastapi.testclient import TestClient

from hub.openrouter import wire
from hub.openrouter_gateway import create_app
from hub.working_mode import sign


def check_real_data_requires_body_bound_grant_for_authorized_project(tmp_path):
    secret='sk-or-v1-'+'fixture'*10
    (tmp_path/'key').write_text(secret);(tmp_path/'flags').write_text('{"enabled":true}')
    (tmp_path/'working').write_text(json.dumps({'version':1,'workspaces':{'course':['signal:course']}}))
    env={'HUB_OPENROUTER_KEY_FILE':str(tmp_path/'key'),'HUB_OPENROUTER_FLAGS_FILE':str(tmp_path/'flags'),'HUB_WORKING_SCOPES_FILE':str(tmp_path/'working')}
    with patch.dict(os.environ,env),patch('hub.openrouter_gateway.bounded',new_callable=AsyncMock) as upstream:
        upstream.return_value={'choices':[],'usage':{'cost':0}}
        body=json.dumps(wire(SimpleNamespace(model='nvidia/nemotron-3.5-lightning:free',output_tokens=256),[{'role':'user','content':'Письмо для client@example.org'}]),ensure_ascii=False).encode()
        headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json'}
        with TestClient(create_app()) as client:
            assert client.post('/api/v1/chat/completions',content=body,headers=headers).status_code==403
            for scope,workspace,key in [('signal:foreign','course',secret),('signal:course','foreign',secret),('signal:course','course','wrong-secret')]:
                assert client.post('/api/v1/chat/completions',content=body,headers={**headers,'X-Hub-Working-Grant':sign(key,scope,workspace,body)}).status_code==403
            upstream.assert_not_called()
            grant=sign(secret,'signal:course','course',body)
            assert client.post('/api/v1/chat/completions',content=body+b' ',headers={**headers,'X-Hub-Working-Grant':grant}).status_code==403
            assert client.post('/api/v1/chat/completions',content=body,headers={**headers,'X-Hub-Working-Grant':grant}).status_code==200
            assert upstream.await_count==1
            forbidden=json.loads(body);forbidden['messages'][0]['content']='secret=fixture-credential'
            raw=json.dumps(forbidden).encode()
            assert client.post('/api/v1/chat/completions',content=raw,headers={**headers,'X-Hub-Working-Grant':sign(secret,'signal:course','course',raw)}).status_code==422
            synthetic=json.loads(body);synthetic['max_tokens']=48
            assert client.post('/api/v1/chat/completions',json=synthetic,headers=headers).status_code==422
            assert upstream.await_count==1


def check_us_relay_accepts_only_two_fixed_capacity_profiles():
    import importlib.util
    spec=importlib.util.spec_from_file_location('working_us_relay',Path(__file__).parents[2]/'deploy/openrouter_us_gateway.py')
    relay=importlib.util.module_from_spec(spec);spec.loader.exec_module(relay)
    body=wire(SimpleNamespace(model='nvidia/nemotron-3.5-lightning:free',output_tokens=256),[{'role':'user','content':'a'*2000}])
    assert relay.validate_request(body)
    for tokens in [True,128,512,10000]:assert not relay.validate_request({**body,'max_tokens':tokens})
    assert not relay.validate_request({**body,'max_tokens':48})
    assert not relay.validate_request({**body,'model':'paid:model'})

class WorkingEgressTests(unittest.TestCase):
    def test_production_egress_is_scoped(self):
        with tempfile.TemporaryDirectory() as root:check_real_data_requires_body_bound_grant_for_authorized_project(Path(root))
    def test_relay_profiles_remain_fixed(self):check_us_relay_accepts_only_two_fixed_capacity_profiles()
