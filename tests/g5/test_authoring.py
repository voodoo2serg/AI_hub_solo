import asyncio
import importlib.util
import unittest
import uuid
from pathlib import Path
from sqlalchemy import select, func
from hub.control import table
from hub.db import conversations, messages

spec=importlib.util.spec_from_file_location('g5_core_fixture',Path(__file__).parents[1]/'g2/test_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)


class AuthoringTests(unittest.TestCase):
    req=core.CoreTests.req
    op=core.CoreTests.op
    setUp=core.CoreTests.setUp
    tearDown=core.CoreTests.tearDown

    def request(self,**changes):
        return {'operation':'rewrite','tone':'neutral','text':'Учебное приветствие',
                'document_revision':'1','request_key':str(uuid.uuid4()),
                'synthetic_confirmed':True,**changes}

    def finish(self,data):
        r=self.op('writer.create',data)
        self.assertEqual(r.status_code,200,r.text)
        row=r.json();asyncio.run(self.app.state.runtime.once())
        result=self.op('writer.get',id=row['job_id'])
        self.assertEqual(result.status_code,200,result.text)
        return result.json()

    def test_writer_uses_same_runtime_and_canonical_history(self):
        row=self.finish(self.request())
        self.assertEqual(row['state'],'COMPLETED')
        self.assertEqual(row['text'],'Учебный ответ')
        self.assertFalse(row['sending']);self.assertFalse(row['publication'])
        self.assertEqual(len(self.provider.calls),1)
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(messages)),2)
            self.assertEqual(db.scalar(select(func.count()).select_from(table('run_contexts'))),1)

    def test_request_retry_is_atomic_and_document_revision_is_bound(self):
        data=self.request();a=self.op('writer.create',data);b=self.op('writer.create',data)
        self.assertEqual(a.status_code,200,a.text);self.assertEqual(b.status_code,200,b.text)
        self.assertEqual(a.json()['job_id'],b.json()['job_id'])
        self.assertEqual(self.op('writer.create',{**data,'document_revision':'2'}).status_code,409)
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(conversations)),1)

    def test_invalid_or_too_large_request_does_not_leave_orphan(self):
        for data in [self.request(operation=[]),self.request(text='Учебный текст '*100),
                     self.request(synthetic_confirmed=False),self.request(tone='aggressive')]:
            self.assertEqual(self.op('writer.create',data).status_code,422)
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(conversations)),0)

    def test_other_actor_cannot_read_writer_preview(self):
        row=self.finish(self.request())
        self.assertEqual(self.op('writer.get',id=row['job_id'],p={**self.p,'actor':'other'}).status_code,404)

    def test_variables_cannot_silently_disappear(self):
        self.provider.answer='Учебный ответ'
        row=self.finish(self.request(text='Привет, {{name}}'))
        self.assertEqual(row['state'],'FAILED');self.assertEqual(row['error'],'writer_variables_changed')
        self.assertIsNone(row['text'])

    def test_variables_are_preserved_exactly(self):
        self.provider.answer='Добрый день, {{name}}'
        row=self.finish(self.request(text='Привет, {{name}}'))
        self.assertEqual(row['state'],'COMPLETED')

    def test_unverified_price_is_rejected(self):
        self.provider.answer='Стоимость 100 рублей'
        row=self.finish(self.request())
        self.assertEqual(row['state'],'FAILED');self.assertEqual(row['error'],'writer_unverified_price')

    def test_links_and_html_are_rejected_before_assistant_message(self):
        for answer in ['Откройте https://evil.test','<script>run()</script>']:
            self.provider.answer=answer
            row=self.finish(self.request())
            self.assertEqual(row['state'],'FAILED')
            with self.app.state.store.engine.connect() as db:
                self.assertEqual(db.scalar(select(func.count()).select_from(messages).where(messages.c.role=='assistant')),0)

    def test_help_navigation_is_capability_filtered_and_does_not_guess(self):
        ordinary={**self.p,'caps':['chat']}
        r=self.op('help.ask',{},p=ordinary)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual([x['key'] for x in r.json()['items']],['writer'])
        self.assertFalse(self.op('help.ask',{'query':'совершенно неизвестное'},p=ordinary).json()['found'])

    def test_agent_export_import_cannot_smuggle_secrets_or_privileges(self):
        pub=self.op('agents.list').json()['published'][0]
        bundle=self.op('agents.export',id=pub['id']).json()
        self.assertEqual(set(bundle),{'schema','profile','spec','spec_hash'})
        draft=self.op('agents.import',bundle)
        self.assertEqual(draft.status_code,200,draft.text)
        self.assertEqual(self.op('agents.publish',id=draft.json()['id'],rev=1).status_code,409)
        self.assertEqual(self.op('agents.import',{**bundle,'secrets':{'x':'credential'}}).status_code,422)
        self.assertEqual(self.op('agents.import',{**bundle,'spec':{**bundle['spec'],'autonomy':5}}).status_code,422)

    def test_restore_and_clone_create_drafts_without_overwriting_history(self):
        pub=self.op('agents.list').json()['published'][0]
        for op in ['agents.clone','agents.restore']:
            r=self.op(op,id=pub['id']);self.assertEqual(r.status_code,200,r.text)
            self.assertTrue(r.json()['test_required']);self.assertFalse(r.json()['published'])
        self.assertEqual(len(self.op('agents.list').json()['published']),1)

    def test_restore_requires_test_then_publishes_new_version(self):
        pub=self.op('agents.list').json()['published'][0]
        draft=self.op('agents.restore',id=pub['id']).json()
        test=self.op('agents.test',{'text':'Привет'},id=draft['id'])
        self.assertEqual(test.status_code,200,test.text)
        asyncio.run(self.app.state.runtime.once())
        published=self.op('agents.publish',id=draft['id'],rev=1)
        self.assertEqual(published.status_code,200,published.text)
        self.assertEqual(published.json()['revision'],2)
        rows=self.op('agents.list').json()['published']
        self.assertEqual(len(rows),2);self.assertTrue(any(x['id']==pub['id'] for x in rows))
