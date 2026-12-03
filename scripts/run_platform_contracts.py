"""Reproduce selected contracts against separately supplied, trusted pinned sources.

No credentials are read from the caller. Install the selected platform's test
requirements in a disposable venv before using --python. This script never
downloads private sources and never uses a production DB or provider endpoint.
"""
import argparse,json,os,pathlib,subprocess,tempfile,xml.etree.ElementTree as ET
GROUPS={'voronka':['tests/test_service_catalog.py','tests/test_m2m_communications.py','tests/test_prisma5_diagnostics.py'],'signal':['tests/test_provision_contract.py','tests/test_vr406_publish_contract.py','tests/test_communication_engine.py'],'lms_end':['tests/test_learning.py','tests/test_access_admin_security.py']}
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--service',choices=GROUPS,required=True);parser.add_argument('--source',type=pathlib.Path,required=True);parser.add_argument('--python',required=True);args=parser.parse_args()
 root=pathlib.Path(__file__).resolve().parents[1];source=args.source.resolve()
 inventory=json.loads((root/'docs/g0/inventory.json').read_text(encoding='utf-8'))
 expected=next(s for s in inventory['services'] if s['repository']==args.service)
 if (source/'.git').exists():
  head=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
  dirty=subprocess.check_output(['git','-C',str(source),'status','--porcelain','--untracked-files=no'],text=True)
  if head!=expected['main_sha'] or dirty:raise SystemExit('Expected pinned, clean source tree')
 elif not (source/'.source-pin').is_file() or (source/'.source-pin').read_text().strip()!=expected['main_sha']:
  raise SystemExit('Provide a trusted archive with .source-pin or a pinned clean checkout')
 for name in GROUPS[args.service]:
  if not (source/name).is_file():raise SystemExit('Missing pinned test: '+name)
 with tempfile.TemporaryDirectory(prefix='solo-g0-contracts-') as tmp:
  temp=pathlib.Path(tmp);guard=temp/'guard';guard.mkdir();junit=temp/'result.xml'
  (guard/'sitecustomize.py').write_text('''import socket,threading
_connect=socket.socket.connect
_connect_ex=socket.socket.connect_ex
_pair=socket.socketpair
_local=threading.local()
def pair(*args,**kwargs):
 _local.ipc=True
 try:return _pair(*args,**kwargs)
 finally:_local.ipc=False
def connect(self,address):
 if self.family in (socket.AF_INET,socket.AF_INET6) and not (getattr(_local,'ipc',False) and address[0] in ('127.0.0.1','::1')):raise RuntimeError('G0 TCP blocked')
 return _connect(self,address)
def connect_ex(self,address):
 if self.family in (socket.AF_INET,socket.AF_INET6):return connect(self,address)
 return _connect_ex(self,address)
socket.socketpair=pair
socket.socket.connect=connect
socket.socket.connect_ex=connect_ex
''',encoding='utf-8')
  env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','COMSPEC','PATHEXT','LOCALAPPDATA'}}
  env.update(PYTHONUTF8='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONDONTWRITEBYTECODE='1',DATABASE_URL='sqlite://',TEST_DATABASE_URL='sqlite://',REDIS_URL='redis://127.0.0.1:1/15',MEDIA_ROOT=str(temp/'media'),CRM_PAYMENT_SECRETS_PATH=str(temp/'fixture-payment.env'),CRM_CONNECTION_SECRETS_PATH=str(temp/'fixture-connection.env'))
  env['PYTHONPATH']=os.pathsep.join(map(str,[guard,source,source/'tests',source/'apps/api']))
  result=subprocess.run([args.python,'-m','pytest','-q','--disable-warnings','--maxfail=1','--junitxml='+str(junit),*GROUPS[args.service]],cwd=source,env=env,capture_output=True,timeout=240)
  summary={'service':args.service,'pin':expected['main_sha'],'exit':result.returncode,'scope':'fixture-only; no live-delivery acceptance'}
  if junit.exists():
   xml=ET.parse(junit).getroot();suites=[xml] if xml.tag=='testsuite' else list(xml)
   summary.update({k:sum(int(s.attrib.get(k,0)) for s in suites) for k in ['tests','failures','errors','skipped']})
  print(json.dumps(summary))
  if result.returncode:raise SystemExit(result.returncode)
if __name__=='__main__':main()
