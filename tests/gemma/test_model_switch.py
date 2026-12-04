import asyncio,json,os,unittest,importlib.util
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import select
from hub.db import jobs
from hub.control import table
spec=importlib.util.spec_from_file_location('switch_core',Path(__file__).parents[1]/'g2/test_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)

class ModelSwitchTests(unittest.TestCase):
    req=core.CoreTests.req
    op=core.CoreTests.op
    create=core.CoreTests.create
    turn=core.CoreTests.turn
    history=core.CoreTests.history
    def setUp(self):
        core.CoreTests.setUp(self)
        self.catalog=self.root/'models.json'
        self.catalog.write_text(json.dumps({'llama3.2:1b':self.s.model_digest,'llama3.2:3b':'sha256:'+'2'*64}))
        self.model_env=patch.dict(os.environ,{'HUB_MODEL_CATALOG_FILE':str(self.catalog)});self.model_env.start()
    def tearDown(self):
        self.model_env.stop();core.CoreTests.tearDown(self)
    def switch(self,name):
        current=self.op('settings.get').json()
        return self.op('settings.save',{**current['spec'],'fixed_model':name},rev=current['revision'])
    def test_roundtrip_keeps_history_and_pins_each_job(self):
        cid=self.create();self.turn(cid);asyncio.run(self.app.state.runtime.once())
        old=self.history(cid)['messages']
        self.assertEqual(self.switch('llama3.2:3b').status_code,200)
        self.assertEqual(self.op('status').json()['model'],'llama3.2:3b')
        self.turn(cid,version=2,key='switch-second-turn');asyncio.run(self.app.state.runtime.once())
        self.assertEqual(self.history(cid)['jobs'][0]['state'],'COMPLETED')
        self.assertEqual(self.history(cid)['messages'][:2],old)
        self.assertEqual(self.switch('llama3.2:1b').status_code,200)
        self.turn(cid,version=4,key='switch-third-turn');asyncio.run(self.app.state.runtime.once())
        with self.app.state.store.engine.connect() as db:
            pins=list(db.execute(select(jobs.c.model,jobs.c.model_digest).order_by(jobs.c.created)))
        self.assertEqual([x.model for x in pins],['llama3.2:1b','llama3.2:3b','llama3.2:1b'])
        self.assertEqual(pins[1].model_digest,'sha256:'+'2'*64)
    def test_queue_is_not_silently_rerouted_after_switch(self):
        cid=self.create();self.turn(cid)
        self.switch('llama3.2:3b');asyncio.run(self.app.state.runtime.once())
        self.assertEqual(self.provider.calls,[])
        self.assertEqual(self.history(cid)['jobs'][0]['state'],'FAILED')
        self.assertEqual(len(self.history(cid)['messages']),1)
    def test_change_during_generation_discards_old_answer(self):
        cid=self.create();self.turn(cid);self.provider.delay=.8
        async def run():
            task=asyncio.create_task(self.app.state.runtime.once())
            await asyncio.sleep(.1)
            self.assertEqual(self.switch('llama3.2:3b').status_code,200)
            await task
        asyncio.run(run())
        self.assertEqual(self.history(cid)['jobs'][0]['state'],'CANCELLED')
        self.assertEqual(len(self.history(cid)['messages']),1)
    def test_regular_staff_cannot_switch_and_unknown_model_is_rejected(self):
        current=self.op('settings.get').json()
        r=self.op('settings.save',{**current['spec'],'fixed_model':'llama3.2:3b'},rev=current['revision'],p={**self.p,'caps':['chat']})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.switch('gemma4:e4b').status_code,409)
        self.assertEqual(self.switch('remote:any').status_code,422)
        self.assertEqual(self.op('status').json()['model'],'llama3.2:1b')
    def test_catalog_is_server_owned_and_bad_catalog_fails_closed(self):
        self.assertEqual({x['name'] for x in self.op('models.list').json()['items']},{'llama3.2:1b','llama3.2:3b'})
        self.catalog.write_text(json.dumps({'remote:any':'sha256:'+'3'*64}))
        with self.assertRaises(ValueError):self.s.for_model('remote:any')
    def test_stale_settings_do_not_create_model_versions(self):
        old=self.op('settings.get').json();self.switch('llama3.2:3b')
        with self.app.state.store.engine.connect() as db:before=list(db.execute(select(table('agent_versions'))))
        r=self.op('settings.save',{**old['spec'],'fixed_model':'llama3.2:1b'},rev=old['revision'])
        self.assertEqual(r.status_code,409)
        with self.app.state.store.engine.connect() as db:after=list(db.execute(select(table('agent_versions'))))
        self.assertEqual(len(before),len(after))

    def test_workflow_pins_selected_model_and_blocks_after_switch(self):
        self.switch('llama3.2:3b');cid=self.create()
        r=self.op('jobs.create',{'conversation_id':cid,'operation_key':'switch-workflow-key','steps':[{'key':'reply','operation':'agent.invoke','input':{'text':'Привет'},'depends_on':[]}]})
        self.assertEqual(r.status_code,200,r.text);jid=r.json()['id']
        with self.app.state.store.engine.connect() as db:
            row=db.execute(select(jobs).where(jobs.c.id==jid)).mappings().one()
            self.assertEqual(row['model'],'llama3.2:3b')
        for state in ['CREATED','PLANNING','VALIDATING','SIMULATING']:
            self.assertEqual(self.op('jobs.advance',{'expected_state':state},id=jid).status_code,200)
        self.switch('llama3.2:1b');asyncio.run(self.app.state.workspace.jobs.once())
        self.assertEqual(self.op('jobs.list').json()['items'][0]['state'],'BLOCKED')
        self.assertEqual(self.provider.calls,[])
    def test_preflight_probes_selected_workspace_model(self):
        self.switch('llama3.2:3b');seen=[]
        async def probe(settings):
            seen.append(settings.model);return True
        self.app.state.workspace.pilot.model_probe=probe
        r=self.op('pilot.run')
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(seen,['llama3.2:3b'])
