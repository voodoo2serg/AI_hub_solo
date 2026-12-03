"""Validate G0 deliverables without claiming functional Hub acceptance."""
import json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
def load(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def validate():
 inventory=load('docs/g0/inventory.json');services=inventory['services']
 assert len(services)==7
 for s in services:
  assert len(s['main_sha'])==40 and s['owns'] and s['ci']
  if s['deployed_head']:assert s['deployed_head']==s['main_sha'] and s['tracked_tree_clean']
  if s['source_entrypoint_verification']:assert s['source_entrypoint_verification']['container_matches_source']
 contracts=load('docs/g0/contract-results.json')
 assert contracts['total_passed']==95 and contracts['total_skipped']==1
 assert contracts['http_requests']==329
 assert contracts['live_authorized_writes']==contracts['live_sends']==contracts['live_payments']==0
 assert contracts['egress_attempts']==0
 ops=load('docs/g0/operations.json')['operations']
 assert ops and len({o['operation_id'] for o in ops})==len(ops)
 assert all(o['evidence']['live_openapi'] and not o['evidence']['live_authorized'] for o in ops)
 assert any(o['evidence']['fixture_authorized_http_statuses'] for o in ops)
 bench=load('docs/g0/capacity-measurements.json')
 assert bench['successful_short_profile']['status']=='PASS'
 assert bench['successful_short_profile']['host_oom_delta']==0
 assert bench['long_profile_observation']['status']=='BLOCKED'
 assert bench['successful_short_profile']['temporary_container_removed']
 policy=load('config/g0-policy.json')
 assert not policy['enabled'] and not policy['production_tools_enabled']
 assert policy['providers']['allowed']==['local'] and policy['providers']['paid_budget_minor']==0
 assert all(v=={'mode':'until_deletion_request','ttl_days':None} for v in policy['retention'].values())
 corpus=load('testbed/scenarios.json')['scenarios'];assert len(corpus)==100
 passport=load('docs/g0/acceptance-passport.json')
 for metric,n in passport['metric_denominators'].items():assert n==sum(metric in s['metrics'] for s in corpus)
 assert all(s['status']=='NOT_RUN' for s in corpus)
 events=load('testbed/event-contracts.json')['events']
 assert {e['event'] for e in events}=={'registration','payment','enrollment','delivery'}
 assert all(e['source_level']=='PINNED_SOURCE_SCHEMA' and not e['live_payload_capture'] and len(e['commit'])==40 for e in events)
 network=load('docs/g0/network-proof.json')
 assert network['status']=='PASS' and network['interfaces']==['lo']
 assert len(network['checks'])==4 and all(c['blocked'] for c in network['checks'])
 backlog=load('docs/backlog/tickets.json')
 assert all(t['status']=='DONE' and 'https://github.com/voodoo2serg/AI_hub_solo/pull/74' in t['evidence']['pull_requests'] for t in backlog['tickets'][:5])
 assert all(x['status']=='NOT_RUN' for x in backlog['acceptance_results'].values())
 print(json.dumps({'status':'PASS','scope':'G0 foundation only','source_pins':len(services),'observed_operations':len(ops),'existing_contract_tests_passed':95,'future_acceptance_scenarios_NOT_RUN':100}))
if __name__=='__main__':validate()
