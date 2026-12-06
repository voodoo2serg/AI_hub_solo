import asyncio,hashlib,hmac,importlib.util,json,time,uuid
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from starlette.requests import Request

path=Path(__file__).resolve().parents[2]/'hub/platform_admin.py'
spec=importlib.util.spec_from_file_location('platform_admin_fixture',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
ISSUER='https://auth.example.invalid/realms/solo-pr'
OWNER='11111111-1111-4111-8111-111111111111'
SUBJECT='22222222-2222-4222-8222-222222222222'
SECRET='fixture-only-platform-admin-secret-'+'x'*40
ENV={'ACCESS_ADMIN_SECRET':SECRET,'ACCESS_ADMIN_ISSUER':ISSUER,'ACCESS_SUPERADMIN_SUB':OWNER}

def command():
 return dict(version=1,operation='apply_policy',service='ai_hub',actor={'issuer':ISSUER,'subject':OWNER},target={'issuer':ISSUER,'subject':SUBJECT,'email':'synthetic@example.invalid'},role='admin',enabled=True,projects=None,assignmentRevision=2,requestId=str(uuid.uuid4()))

def run(c=None,*,policy=None,tamper=False,age=0,raw_override=None):
 c=c or command();raw=raw_override if raw_override is not None else json.dumps(c,separators=(',',':')).encode()
 stamp=str(int(time.time())-age);nonce=str(uuid.uuid4())
 signature=hmac.new(SECRET.encode(),b'access-admin-v1\n'+stamp.encode()+b'\n'+nonce.encode()+b'\n'+raw,hashlib.sha256).hexdigest()
 headers=[(k.encode(),v.encode()) for k,v in {'x-access-timestamp':stamp,'x-access-nonce':nonce,'x-access-signature':('0'*64 if tamper else signature)}.items()]
 async def receive():return {'type':'http.request','body':raw,'more_body':False}
 request=Request({'type':'http','method':'POST','path':'/internal/platform-access','headers':headers},receive)
 seen=[]
 def lookup(issuer,subject,service,**kw):
  seen.append((issuer,subject,service,kw));return policy if policy is not None else {'revision':2,'role':'admin','desiredAllowed':True,'allowed':False,'projects':None}
 with patch.dict(module.os.environ,ENV):result=asyncio.run(module.verified_platform_command(request,'ai_hub',lookup))
 return result,seen

def test_signed_pending_intent_is_only_for_provisioning():
 (c,p),seen=run()
 assert c['assignmentRevision']==2 and p['allowed'] is False
 assert seen==[(ISSUER,SUBJECT,'ai_hub',{'allow_denied':True})]

@pytest.mark.parametrize('age,tamper',[(0,True),(120,False),(-120,False)])
def test_bad_signature_or_timestamp_denied(age,tamper):
 with pytest.raises(HTTPException) as e:run(age=age,tamper=tamper)
 assert e.value.status_code==401

@pytest.mark.parametrize('key,value',[('service','wited'),('operation','set_role'),('assignmentRevision',True),('assignmentRevision',0),('assignmentRevision','2'),('enabled',1),('extra','unexpected')])
def test_untrusted_or_malformed_assignment_denied(key,value):
 c=command();c[key]=value
 with pytest.raises(HTTPException) as e:run(c)
 assert e.value.status_code==422

@pytest.mark.parametrize('patch_value',[{'revision':3},{'role':'system_user'},{'desiredAllowed':False},{'projects':['other']}])
def test_fresh_authority_must_match_exact_intent(patch_value):
 p={'revision':2,'role':'admin','desiredAllowed':True,'projects':None};p.update(patch_value)
 with pytest.raises(HTTPException) as e:run(policy=p)
 assert e.value.status_code==409

def test_oversized_body_denied_before_lookup():
 with pytest.raises(HTTPException) as e:run(raw_override=b'x'*32769)
 assert e.value.status_code==413

def test_primary_account_cannot_be_projected():
 c=command();c['target']['subject']=OWNER
 with pytest.raises(HTTPException) as e:run(c)
 assert e.value.status_code==422
