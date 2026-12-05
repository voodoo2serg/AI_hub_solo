import base64
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

path=Path(__file__).resolve().parents[2]/'packages/host-bridge/bridge.py'
spec=importlib.util.spec_from_file_location('working_bridge_fixture',path)
bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)

def check_native_mode_is_server_owned_and_scope_specific():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);(root/'key').write_text('fixture-bridge-key-'+'x'*40)
        (root/'bindings').write_text(json.dumps({'one':'workspace','two':'workspace'}))
        (root/'working').write_text(json.dumps({'one':'workspace'}))
        env={'AI_HUB_ENABLED':'1','AI_HUB_URL':'http://hub-api:8090','AI_HUB_BRIDGE_KEY_FILE':str(root/'key'),'AI_HUB_BINDINGS_FILE':str(root/'bindings'),'AI_HUB_WORKING_BINDINGS_FILE':str(root/'working')}
        with patch.dict(os.environ,env):
            meta=bridge.metadata('actor','fixture-session',[{'id':'one','name':'Working'},{'id':'two','name':'Test'},{'id':'foreign','name':'Hidden'}])
            assert [(s['id'],s['data_class']) for s in meta['scopes']]==[('one','production'),('two','synthetic')]
            def declared(scope):
                h=bridge.headers('fixture','signal','actor','workspace',scope,['chat'],'POST','/v1/conversations',b'{}')
                packed=h['x-hub-principal'];return json.loads(base64.urlsafe_b64decode(packed+'='*(-len(packed)%4)))['data_class']
            assert declared('one')=='production' and declared('two')=='synthetic'
            assert bridge.data_class('one','other-workspace')=='synthetic'
            (root/'working').write_text('{bad')
            assert declared('one')=='synthetic'

class WorkingBridgeTests(unittest.TestCase):
    def test_native_scope_policy(self):check_native_mode_is_server_owned_and_scope_specific()
