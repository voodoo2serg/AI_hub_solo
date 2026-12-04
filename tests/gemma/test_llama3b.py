import asyncio
import dataclasses
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import httpx
from hub.config import Settings
from hub.contracts import AgentSpec,WorkspaceSpec
from hub.provider import Ollama,payload_bytes

spec=importlib.util.spec_from_file_location('llama3b_core',Path(__file__).parents[1]/'g2/test_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)

class Llama3BTests(unittest.TestCase):
    req=core.CoreTests.req
    op=core.CoreTests.op
    setUp=core.CoreTests.setUp
    tearDown=core.CoreTests.tearDown

    def test_explicit_profile_and_contracts(self):
        value=dataclasses.replace(self.s,model='llama3.2:3b')
        value.validate()
        self.assertEqual(WorkspaceSpec(fixed_model=value.model).fixed_model,value.model)
        self.assertEqual(AgentSpec(name='Test',instructions='Reply briefly',model=value.model).model,value.model)
        with self.assertRaises(ValueError):dataclasses.replace(value,model='llama3.2:latest').validate()

    def test_bootstrap_and_job_use_active_model(self):
        from hub.api import create_app
        from hub.auth import Principal
        value=dataclasses.replace(self.s,model='llama3.2:3b',database_url='sqlite:///'+str(self.root/'llama3b.sqlite'))
        app=create_app(value,self.provider);app.state.store.migrate()
        try:
            p=Principal('owner','workspace','signal:brand','signal',tuple(self.p['caps']))
            with app.state.store.engine.begin() as db:
                config,_=app.state.runtime.control.config(db,p)
                self.assertEqual(config['spec']['fixed_model'],value.model)
            result=asyncio.run(app.state.workspace.execute(p,{'op':'agents.list','data':{}}))
            self.assertEqual(result['published'][0]['spec']['model'],value.model)
            cid=app.state.runtime.create(p)['id']
            app.state.runtime.enqueue(cid,p,'Привет','llama3b-profile-test',0)
            asyncio.run(app.state.runtime.once())
            self.assertEqual(app.state.runtime.history(cid,p)['jobs'][0]['state'],'COMPLETED')
        finally:app.state.store.engine.dispose()

    def test_small_capacity_and_unload_after_each_answer(self):
        value=dataclasses.replace(self.s,model='llama3.2:3b')
        body=json.loads(payload_bytes(value,[{'role':'user','content':'Привет'}]))
        self.assertEqual(body['keep_alive'],0)
        self.assertEqual(body['options']['num_ctx'],1024)
        self.assertEqual(body['options']['num_predict'],48)
        self.assertEqual(body['options']['num_thread'],1)
        self.assertEqual(body['options']['num_gpu'],0)
        self.assertNotIn('think',body)
        self.assertEqual(json.loads(payload_bytes(self.s,[]))['keep_alive'],'30s')

    def test_digest_mismatch_blocks_generation(self):
        value=dataclasses.replace(self.s,model='llama3.2:3b')
        calls=[]
        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(200,json={'models':[{'name':value.model,'digest':'sha256:'+'2'*64}]})
        original=httpx.AsyncClient
        with patch('hub.provider.httpx.AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw)):
            with self.assertRaises(ValueError):asyncio.run(Ollama(value).chat([{'role':'user','content':'Привет'}]))
        self.assertEqual(calls,['/api/tags'])
