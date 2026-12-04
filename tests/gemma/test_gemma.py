import asyncio
import dataclasses
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from hub.config import Settings
from hub.provider import Ollama,payload_bytes

spec=importlib.util.spec_from_file_location('gemma_core',Path(__file__).parents[1]/'g2/test_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)


class GemmaTests(unittest.TestCase):
    req=core.CoreTests.req
    op=core.CoreTests.op
    setUp=core.CoreTests.setUp
    tearDown=core.CoreTests.tearDown

    def test_explicit_local_gemma_profile_is_valid_and_unknown_models_are_denied(self):
        value=dataclasses.replace(self.s,model='gemma4:e4b',ollama_url='http://raga-ollama:11434')
        value.validate()
        with self.assertRaises(ValueError):dataclasses.replace(value,model='unapproved:latest').validate()
        with self.assertRaises(ValueError):dataclasses.replace(value,context_tokens=131072).validate()
        with self.assertRaises(ValueError):dataclasses.replace(value,ollama_url='https://cloud.example.test').validate()

    def test_bootstrap_pins_config_and_default_agent_to_active_server_model(self):
        from hub.api import create_app
        from hub.db import Store
        value=dataclasses.replace(self.s,model='gemma4:e4b',database_url='sqlite:///'+str(self.root/'gemma.sqlite'))
        app=create_app(value,self.provider);app.state.store.migrate()
        from hub.auth import Principal
        p=Principal('owner','workspace','signal:brand','signal',tuple(self.p['caps']))
        with app.state.store.engine.begin() as db:
            config,_=app.state.runtime.control.config(db,p)
            self.assertEqual(config['spec']['fixed_model'],'gemma4:e4b')
        result=asyncio.run(app.state.workspace.execute(p,{'op':'agents.list','data':{}}))
        self.assertEqual(result['published'][0]['spec']['model'],'gemma4:e4b')
        cid=app.state.runtime.create(p)['id']
        app.state.runtime.enqueue(cid,p,'Привет','gemma-profile-test',0)
        asyncio.run(app.state.runtime.once())
        self.assertEqual(app.state.runtime.history(cid,p)['jobs'][0]['state'],'COMPLETED')
        app.state.store.engine.dispose()

    def test_gemma_request_disables_thinking_and_unloads_after_response(self):
        value=dataclasses.replace(self.s,model='gemma4:e4b')
        body=json.loads(payload_bytes(value,[{'role':'user','content':'Привет'}]))
        self.assertIs(body['think'],False)
        self.assertEqual(body['keep_alive'],0)
        self.assertEqual(body['options']['num_ctx'],1024)
        llama=json.loads(payload_bytes(self.s,[{'role':'user','content':'Привет'}]))
        self.assertNotIn('think',llama)
        self.assertEqual(llama['keep_alive'],'30s')

    def test_pinned_digest_and_final_response_only(self):
        value=dataclasses.replace(self.s,model='gemma4:e4b')
        calls=[]
        def handler(request):
            calls.append(request.url.path)
            if request.url.path=='/api/tags':
                return httpx.Response(200,json={'models':[{'name':value.model,'digest':value.model_digest}]})
            return httpx.Response(200,json={'done':True,'message':{'content':'Готово','thinking':'must_not_be_returned'},'eval_count':3})
        original=httpx.AsyncClient
        with patch('hub.provider.httpx.AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            text,usage=asyncio.run(Ollama(value).chat([{'role':'user','content':'Привет'}]))
        self.assertEqual(text,'Готово');self.assertNotIn('thinking',usage)
        self.assertEqual(calls,['/api/tags','/api/chat'])

    def test_changed_digest_prevents_generation(self):
        value=dataclasses.replace(self.s,model='gemma4:e4b')
        calls=[]
        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(200,json={'models':[{'name':value.model,'digest':'sha256:'+'2'*64}]})
        original=httpx.AsyncClient
        with patch('hub.provider.httpx.AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            with self.assertRaises(ValueError):asyncio.run(Ollama(value).chat([{'role':'user','content':'Привет'}]))
        self.assertEqual(calls,['/api/tags'])

    def test_thought_markers_are_not_published_as_answer(self):
        value=dataclasses.replace(self.s,model='gemma4:e4b')
        def handler(request):
            if request.url.path=='/api/tags':return httpx.Response(200,json={'models':[{'name':value.model,'digest':value.model_digest}]})
            return httpx.Response(200,json={'done':True,'message':{'content':'<|channel>thought hidden'}})
        original=httpx.AsyncClient
        with patch('hub.provider.httpx.AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            with self.assertRaises(ValueError):asyncio.run(Ollama(value).chat([{'role':'user','content':'Привет'}]))
