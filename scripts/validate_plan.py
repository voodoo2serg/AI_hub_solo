"""Validate the plan, never mark application functionality as tested."""
import collections, hashlib, json, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
def validate():
 d=json.loads((ROOT/'docs/backlog/tickets.json').read_text(encoding='utf-8'))
 ts=d['tickets'];by={t['id']:t for t in ts}
 for field,hash_field in [('source','source_sha256'),('audit','audit_sha256')]:
  assert hashlib.sha256((ROOT/d['metadata'][field]).read_bytes()).hexdigest()==d['metadata'][hash_field],field+' checksum mismatch'
 assert len(ts)==len(by)==72
 assert set(by)=={f'AIH-{i:03}' for i in range(1,73)}
 pending=set(by);done=set();waves=[]
 while pending:
  ready=sorted(k for k in pending if set(by[k]['depends_on'])<=done)
  assert ready, 'Missing dependency or cycle: '+repr(pending)
  waves.append(ready);done.update(ready);pending.difference_update(ready)
 assert waves==d['dependency_waves'],'Regenerate dependency waves'
 for t in ts:
  assert len(t['acceptance'])>=3 and t['verification']
  assert t['implementation_packages'] and t['definition_of_done']
  assert t['evidence']['status'] in {'NOT_RUN','PASS','FAIL','BLOCKED','NOT_APPLICABLE'}
  assert (ROOT/t['evidence_path']).is_file()
  assert (ROOT/'docs/backlog/issues'/f"{t['id']}.md").read_text(encoding='utf-8').rstrip()==t['issue_body'].rstrip()
  if t['status']=='DONE':
   assert all(by[x]['status']=='DONE' for x in t['depends_on'])
   assert t['evidence']['status']=='PASS' and t['evidence']['manifest'] and t['evidence']['reports']
 for family,count in [('functional_requirements',8),('modules',24),('acceptance',20),('documents',16)]:
  assert len(d['coverage'][family])==count
  for req,refs in d['coverage'][family].items():
   assert refs and set(refs)<=set(by)
   if family!='documents':assert all(req in by[x]['requirements'] for x in refs)
 assert set(d['acceptance_results'])==set(d['coverage']['acceptance'])
 assert set(['AIH-024','AIH-026','AIH-027'])<=set(by['AIH-018']['depends_on'])
 assert 'AIH-065' in by['AIH-039']['depends_on']
 assert {'AIH-063','AIH-070','AIH-071'}<=set(by['AIH-062']['depends_on'])
 assert by['AIH-056']['optional'] and by['AIH-063']['priority']!='P2'
 def closure(roots):
  seen=set()
  def go(k):
   if k in seen:return
   seen.add(k)
   for v in by[k]['depends_on']:go(v)
  for k in roots:go(k)
  return sorted(seen)
 wave={k:n for n,w in enumerate(waves,1) for k in w}
 for g in d['release_gates']:
  cl=closure(g['control_tickets']);assert cl==g['closure'] and len(cl)==g['ticket_count']
  assert g['earliest_wave']==max(wave[x] for x in g['control_tickets'])
 assert set(d['release_gates'][-1]['closure'])==set(by)-{'AIH-056'}
 # Canonical plan must be portable and safe to publish: no workstation paths or credentials.
 text=json.dumps(d,ensure_ascii=False)
 assert not re.search(r'[A-Za-z]:[\\/](?:Users|Windows)',text)
 assert not re.search(r'(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----)',text)
 # Markdown navigation outside archived sources must resolve, including generated issue/evidence paths.
 broken=[]
 for f in ROOT.rglob('*.md'):
  if 'source' in f.parts:continue
  for target in re.findall(r'\[[^\]]*\]\(([^\s)]+)\)',f.read_text(encoding='utf-8')):
   if re.match(r'[a-z]+:',target) or target.startswith('#'):continue
   if not (f.parent/target.split('#')[0]).exists():broken.append(str(f.relative_to(ROOT))+': '+target)
 assert not broken,broken
 print(json.dumps({'status':'PASS','scope':'plan integrity only, NOT application acceptance','tickets':len(ts),'waves':len(waves),'priorities':dict(collections.Counter(t['priority'] for t in ts)),'acceptance_NOT_RUN':sum(x['status']=='NOT_RUN' for x in d['acceptance_results'].values())},ensure_ascii=False))
if __name__=='__main__':validate()
