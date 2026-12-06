import unittest
import asyncio, base64, hashlib, importlib.util, json, os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import create_engine
from starlette.requests import Request
from hub.auth import authenticate, sign_headers
from hub.db import audit, nonces
from hub.platform_scope import project_grants
ISSUER = 'https://auth.example.invalid/realms/solo-pr'
SUBJECT = '22222222-2222-4222-8222-222222222222'
KEY = 'fixture-host-key-' + 'x' * 48

def fixture_request(principal):
    engine = create_engine('sqlite://')
    audit.create(engine)
    nonces.create(engine)
    settings = SimpleNamespace(keys=lambda: {'signal': KEY}, mapping=lambda: {'signal': {'brand-one': 'workspace'}}, production_allowed=lambda *a: False, scope_grants=lambda *a: ('signal:brand-one', 'crm:project-two'))
    app = SimpleNamespace(state=SimpleNamespace(settings=settings, store=SimpleNamespace(engine=engine)))
    headers = sign_headers(KEY, 'signal', principal, 'POST', '/v1/conversations', b'{}')

    async def receive():
        return {'type': 'http.request', 'body': b'{}', 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/v1/conversations', 'query_string': b'', 'headers': [(k.encode(), v.encode()) for k, v in headers.items()], 'app': app}, receive)
    return (request, engine)

def principal():
    return {'actor': 'stable-actor', 'workspace': 'workspace', 'scope': 'brand-one', 'audience': 'solo-ai-hub', 'data_class': 'synthetic', 'caps': ['chat', 'hub.manage', 'memory.review', 'inspect'], 'identity': {'issuer': ISSUER, 'subject': SUBJECT}}

class PlatformTests(unittest.TestCase):

    def test_bridge_keeps_existing_actor_and_signs_only_verified_binding(self):
        path = Path(__file__).resolve().parents[2] / 'packages/host-bridge/bridge.py'
        spec = importlib.util.spec_from_file_location('identity_bridge_fixture', path)
        bridge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bridge)
        with patch.dict(os.environ, {'AI_HUB_IDENTITY_ISSUER': ISSUER}):
            actor = bridge.actor_id('signal', 'native-user', ISSUER, SUBJECT)
            assert str(actor) == hashlib.sha256(('oidc\x00' + ISSUER + '\x00' + SUBJECT).encode()).hexdigest()
            with patch.object(bridge, 'data_class', return_value='synthetic'):
                headers = bridge.headers(KEY, 'signal', actor, 'workspace', 'brand-one', ['chat'], 'POST', '/v1/conversations', b'{}')
                packed = headers['x-hub-principal']
                data = json.loads(base64.urlsafe_b64decode(packed + '=' * (-len(packed) % 4)))
                assert data['actor'] == str(actor) and data['identity'] == {'issuer': ISSUER, 'subject': SUBJECT}
            assert type(bridge.actor_id('signal', 'native-user', 'https://foreign.example', SUBJECT)) is str
            assert bridge.actor_id('signal', 'native-user') == hashlib.sha256(b'signal\x00native-user').hexdigest()

    def test_verified_identity_attenuates_caps_and_memory_aliases(self):
        request, engine = fixture_request(principal())
        try:
            with patch('hub.platform_policy.read_policy', return_value={'role': 'system_user', 'projects': ['p1']}), patch.dict(os.environ, {'PLATFORM_HUB_SCOPE_PROJECT_MAP_JSON': json.dumps({'signal:brand-one': 'p1', 'crm:project-two': 'p2'})}):
                p = asyncio.run(authenticate(request))
                assert p.actor == 'stable-actor' and p.oidc_subject == SUBJECT and (p.caps == ('chat',))
                assert p.grants == ('signal:brand-one',)
        finally:
            engine.dispose()

    def test_current_denial_cannot_be_replaced_by_a_signed_old_host_principal(self):
        request, engine = fixture_request(principal())
        try:
            with patch('hub.platform_policy.read_policy', side_effect=HTTPException(403, 'service_disabled')):
                with self.assertRaises(HTTPException) as e:
                    asyncio.run(authenticate(request))
                assert e.exception.status_code == 403
        finally:
            engine.dispose()

    def test_signed_identity_is_bound_to_bridge_signature(self):
        request, engine = fixture_request(principal())
        try:
            changed = principal()
            changed['identity']['subject'] = '33333333-3333-4333-8333-333333333333'
            encoded = base64.urlsafe_b64encode(json.dumps(changed).encode()).decode().rstrip('=')
            request.scope['headers'] = [(k, encoded.encode() if k == b'x-hub-principal' else v) for k, v in request.scope['headers']]
            with patch('hub.platform_policy.read_policy') as read:
                with self.assertRaises(HTTPException) as e:
                    asyncio.run(authenticate(request))
                assert e.exception.status_code == 401
                read.assert_not_called()
        finally:
            engine.dispose()

    def test_unmapped_foreign_memory_scope_is_denied(self):
        with patch.dict(os.environ, {'PLATFORM_HUB_SCOPE_PROJECT_MAP_JSON': '{}'}):
            with self.assertRaises(HTTPException) as e:
                project_grants({'projects': ['p1']}, 'signal:brand-one', ('signal:brand-one',))
            assert e.exception.status_code == 403
