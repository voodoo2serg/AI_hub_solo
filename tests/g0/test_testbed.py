import json,pathlib,unittest
from scripts.plan_graph import gate_edges
from unittest.mock import patch
from testbed.sandbox import Sandbox,SandboxConfig
from testbed.metrics import summarize
ROOT=pathlib.Path(__file__).resolve().parents[2]

class OfflineTransportTests(unittest.TestCase):
    def test_config_cannot_enable_any_real_transport(self):
        for endpoint in ['smtp://mail.example.test','https://api.telegram.org','https://api.yookassa.ru','https://lms.example.test']:
            with self.subTest(endpoint=endpoint),self.assertRaises(ValueError):Sandbox(SandboxConfig(endpoint=endpoint))
        with self.assertRaises(ValueError):Sandbox(SandboxConfig(credentials=('not-allowed',)))
        with self.assertRaises(ValueError):Sandbox(SandboxConfig(database='production-postgres'))

    def test_all_channels_are_fixture_only_and_cannot_call_socket(self):
        targets={'email':'recipient@example.test','telegram':'fixture-chat-001','payment':'fixture-shop-001','lms':'fixture-course-001'}
        with patch('socket.socket',side_effect=AssertionError('No socket may be used')),Sandbox() as s:
            for channel,target in targets.items():
                result=s.record(channel,channel,target,{'synthetic':True})
                self.assertTrue(result['fixture']);self.assertFalse(result['delivered'])

    def test_payload_change_under_same_key_is_not_a_retry(self):
        with Sandbox() as s:
            r=s.record('event-1','email','recipient@example.test',{'version':1})
            self.assertFalse(r['duplicate'])
            self.assertTrue(s.record('event-1','email','recipient@example.test',{'version':1})['duplicate'])
            with self.assertRaises(ValueError):s.record('event-1','email','recipient@example.test',{'version':2})
            with self.assertRaises(ValueError):s.record('event-2','email','unapproved@example.test',{})

    def test_databases_are_separate_and_removed(self):
        with Sandbox() as a,Sandbox() as b:
            path=a.path;self.assertNotEqual(a.path,b.path)
            a.record('x','payment','fixture-shop-001',{})
            self.assertEqual(b.db.execute('SELECT count(*) FROM receipts').fetchone()[0],0)
        self.assertFalse(path.exists())

class CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.corpus=json.loads((ROOT/'testbed/scenarios.json').read_text(encoding='utf-8'))

    def test_one_hundred_fixed_cases_cover_every_ac(self):
        cases=self.corpus['scenarios'];self.assertEqual(len(cases),100)
        self.assertEqual(len({s['id'] for s in cases}),100)
        for n in range(1,21):self.assertEqual(sum(s['ac']==f'AC-{n:02}' for s in cases),5)
        for case in cases:
            self.assertEqual(case['status'],'NOT_RUN')
            self.assertTrue(case['input'] and case['expected'] and case['evidence_required'] and case['owner'])

    def test_empty_or_blocked_run_cannot_pass(self):
        cases=self.corpus['scenarios']
        for results in ({},{c['id']:{'status':'BLOCKED'} for c in cases}):
            r=summarize(cases,results);self.assertFalse(r['metrics_passed'])
            self.assertTrue(all(m['percent'] is None for m in r['metrics'].values()))

    def test_frozen_denominators_and_critical_failure(self):
        cases=self.corpus['scenarios'];results={c['id']:{'status':'PASS','metrics':{m:'PASS' for m in c['metrics']}} for c in cases}
        self.assertTrue(summarize(cases,results)['metrics_passed'])
        self.assertFalse(summarize(cases,results)['release_authorized'])
        results[cases[-1]['id']]['critical_violations']=1
        self.assertFalse(summarize(cases,results)['metrics_passed'])
        results[cases[-1]['id']]['critical_violations']=0
        workflow=next(c for c in cases if 'workflow' in c['metrics'])
        results[workflow['id']]['status']='FAIL'
        results[workflow['id']]['metrics']['workflow']='FAIL'
        separated=summarize(cases,results)
        self.assertEqual(separated['metrics']['schema']['status'],'PASS')
        self.assertEqual(separated['metrics']['workflow']['passed'],29)
        self.assertTrue(separated['metrics_passed'])
        missing={c['id']:{'status':'PASS'} for c in cases}
        self.assertFalse(summarize(cases,missing)['metrics_passed'])
        results.pop(cases[0]['id'])
        self.assertFalse(summarize(cases,results)['complete'])

    def test_unknown_duplicate_and_negative_results_rejected(self):
        cases=self.corpus['scenarios']
        for rows,results in [(cases+cases[:1],{}),(cases,{'unknown':{'status':'PASS'}}),(cases,{cases[0]['id']:{'status':'PASS','critical_violations':-1}})]:
            with self.assertRaises(ValueError):summarize(rows,results)

    def test_workspace_bindings_do_not_interchange_service_ids(self):
        scopes=json.loads((ROOT/'testbed/workspaces.json').read_text(encoding='utf-8'))['workspaces']
        self.assertEqual(len(scopes),2)
        projects=[];brands=[]
        for ws in scopes:
            self.assertGreaterEqual(len(ws['crm_projects']),2);self.assertGreaterEqual(len(ws['signal_brands']),2)
            self.assertTrue(set(ws['crm_projects']).isdisjoint(ws['signal_brands']))
            projects+=ws['crm_projects'];brands+=ws['signal_brands']
        self.assertEqual(len(set(projects)),len(projects));self.assertEqual(len(set(brands)),len(brands))

    def test_approved_retention_has_no_automatic_expiry(self):
        cfg=json.loads((ROOT/'config/g0-policy.json').read_text(encoding='utf-8'))
        for rule in cfg['retention'].values():self.assertEqual(rule,{'mode':'until_deletion_request','ttl_days':None})
        self.assertEqual(cfg['providers']['allowed'],['local'])
        self.assertFalse(cfg['public_help_enabled']);self.assertEqual(cfg['providers']['paid_budget_minor'],0)

    def test_gate_diagram_preserves_parallel_g2_and_g3(self):
        gates=json.loads((ROOT/'docs/backlog/tickets.json').read_text(encoding='utf-8'))['release_gates']
        edges=set(gate_edges(gates))
        self.assertNotIn(('G2','G3'),edges)
        self.assertIn(('G1','G3'),edges)
        self.assertIn(('G2','G4'),edges)
        self.assertIn(('G3','G4'),edges)
        by={g['id']:g for g in gates}
        for a,b in edges:self.assertTrue(set(by[a]['control_tickets'])<=set(by[b]['closure']))

if __name__=='__main__':unittest.main()
