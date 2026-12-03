"""Explicit, isolated real-model acceptance on an operator-controlled Linux host.

Uses installed images and model files read-only. Source is fetched by immutable
public GitHub commit before inference starts in a loopback-only namespace.
"""
import argparse,io,json,os,pathlib,re,secrets,shutil,subprocess,tarfile,tempfile,time
if os.getenv('G1_REMOTE_SMOKE')!='1':raise SystemExit('Explicit G1_REMOTE_SMOKE=1 required')
parser=argparse.ArgumentParser();parser.add_argument('--source-commit',required=True)
SOURCE_COMMIT=parser.parse_args().source_commit
if not re.fullmatch('[0-9a-f]{40}',SOURCE_COMMIT):raise SystemExit('Immutable 40-character commit required')
def run(args,**kw):return subprocess.check_output(args,timeout=kw.pop('timeout',30),**kw)
def memory():return int(next(x.split()[1] for x in pathlib.Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
assert memory()>5*1024**3,'Insufficient headroom'
run(['docker','image','inspect','postgres:16'])
root=pathlib.Path(tempfile.mkdtemp(prefix='solo-hub-g1-'));root.chmod(0o755)
import urllib.request
with urllib.request.urlopen('https://api.github.com/repos/voodoo2serg/AI_hub_solo/tarball/'+SOURCE_COMMIT,timeout=30) as response:
 archive=response.read(8*1024*1024+1)
assert len(archive)<=8*1024*1024,'Source archive too large'
with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as t:
 for m in t.getmembers():
  parts=pathlib.PurePosixPath(m.name).parts[1:]
  assert '..' not in parts
  if not parts or parts[0] not in {'hub','tools'} or not m.isfile() or not m.name.endswith('.py'):continue
  path=root.joinpath(*parts)
  path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(t.extractfile(m).read());path.chmod(0o644)
containers=[];report={};minimum=memory();began=time.monotonic()
try:
 info=json.loads(run(['docker','inspect','raga-ollama']))[0]
 volume=next(x['Source'] for x in info['Mounts'] if x['Destination']=='/root/.ollama')+'/models'
 model=run(['docker','run','-d','--network','none','--read-only','--memory','2304m','--memory-swap','2304m','--cpus','1','--pids-limit','128','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--tmpfs','/root/.ollama:rw,noexec,nosuid,size=1m','-v',volume+':/models:ro','-e','OLLAMA_MODELS=/models','-e','OLLAMA_HOST=127.0.0.1:11434','-e','OLLAMA_NUM_PARALLEL=1',info['Image'],'serve']).decode().strip();containers.append(model)
 pw=secrets.token_urlsafe(36)
 pg=run(['docker','run','-d','--network','container:'+model,'--memory','256m','--memory-swap','256m','--cpus','.5','--pids-limit','128','--tmpfs','/var/lib/postgresql/data:rw,nosuid,size=192m','-e','POSTGRES_PASSWORD='+pw,'postgres:16','-c','shared_buffers=16MB','-c','max_connections=12']).decode().strip();containers.append(pg)
 for _ in range(80):
  p=subprocess.run(['docker','exec',pg,'pg_isready','-h','127.0.0.1','-U','postgres'],capture_output=True)
  if p.returncode==0:break
  time.sleep(.25)
 else:raise RuntimeError('Isolated PostgreSQL not ready')
 mp=secrets.token_urlsafe(36);rp=secrets.token_urlsafe(36)
 sql=f"CREATE ROLE hub_migrator LOGIN PASSWORD '{mp}'; CREATE ROLE hub_runtime LOGIN PASSWORD '{rp}'; CREATE DATABASE ai_hub OWNER hub_migrator;"
 subprocess.run(['docker','exec','-i',pg,'psql','-U','postgres','-v','ON_ERROR_STOP=1'],input=sql.encode(),capture_output=True,check=True)
 backend=json.loads(run(['docker','inspect','raga-backend']))[0]['Image']
 test=run(['docker','create','--network','container:'+model,'--read-only','--user','65534:65534','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','384m','--memory-swap','384m','--cpus','.5','--pids-limit','128','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','-v',str(root)+':/workspace:ro','-w','/workspace','-e','PYTHONPATH=/workspace','-e','PYTHONDONTWRITEBYTECODE=1','-e','G1_ISOLATED_ACCEPTANCE=1','-e',f'G1_MIGRATOR_URL=postgresql+psycopg://hub_migrator:{mp}@127.0.0.1:5432/ai_hub','-e',f'G1_RUNTIME_URL=postgresql+psycopg://hub_runtime:{rp}@127.0.0.1:5432/ai_hub','--entrypoint','python',backend,'tools/g1_live_smoke.py']).decode().strip();containers.append(test)
 run(['docker','start',test])
 while time.monotonic()-began<220:
  minimum=min(minimum,memory())
  if minimum<2800*1024**2:raise RuntimeError('Host memory guard')
  state=json.loads(run(['docker','inspect',test]))[0]['State']
  if not state['Running']:break
  time.sleep(1)
 else:raise RuntimeError('Acceptance time limit')
 logs=run(['docker','logs',test],stderr=subprocess.STDOUT).decode('utf-8','replace')
 # Logs remain private if the isolated test fails.
 if state['ExitCode']!=0:print(json.dumps({'status':'FAILED','private_log':logs[-4500:]}));raise SystemExit(1)
 report=json.loads(logs.strip().splitlines()[-1]);report['host_min_available_bytes']=minimum;report['model_image']=info['Image'];report['backend_image']=backend
finally:
 for cid in reversed(containers):subprocess.run(['docker','rm','-fv',cid],capture_output=True,timeout=20)
 assert str(root).startswith('/tmp/solo-hub-g1-');shutil.rmtree(root)
report.update(source_commit=SOURCE_COMMIT,temporary_containers_removed=True,elapsed_seconds=round(time.monotonic()-began,2))
print(json.dumps(report,ensure_ascii=False))
