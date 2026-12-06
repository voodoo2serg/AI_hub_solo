import hashlib,hmac,json,time
from contextlib import contextmanager
import pytest
from fastapi import HTTPException
from hub import platform_policy as policy

SECRET='fixture-read-secret-'+'x'*48
URL='http://signal-api:8000/api/v1/internal/platform-policy'

@pytest.fixture()
def configured(monkeypatch):
 for key,value in {'PLATFORM_ACCESS_MODE':'enforce','PLATFORM_POLICY_URL':URL,'PLATFORM_POLICY_INTERNAL_RELAY':'signal','PLATFORM_POLICY_READ_SECRET':SECRET}.items():monkeypatch.setenv(key,value)
 return monkeypatch

def response_for(request,*,valid=True):
 headers={k.lower():v for k,v in request.header_items()}
 raw=json.dumps({'allowed':True,'desiredAllowed':True,'role':'admin','projects':None,'revision':1,'expiresAt':int(time.time()*1000)+30000},separators=(',',':')).encode()
 proof=hmac.new(SECRET.encode(),b'platform-policy-response-v1\n'+headers['x-platform-timestamp'].encode()+b'\n'+headers['x-platform-nonce'].encode()+b'\n'+raw,hashlib.sha256).hexdigest()
 class Response:
  status=200
  def __init__(self):self.headers={'x-platform-response-signature':proof if valid else '0'*64}
  def read(self,n):return raw[:n]
  def __enter__(self):return self
  def __exit__(self,*args):pass
 return Response()

def test_internal_relay_requires_cms_proof_bound_to_this_request(configured):
 configured.setattr(policy,'open_policy',response_for)
 assert policy.read_policy('https://auth.example.invalid/realms/solo-pr','verified-subject','ai_hub')['allowed']

def test_unsigned_or_modified_internal_response_cannot_grant(configured):
 configured.setattr(policy,'open_policy',lambda req:response_for(req,valid=False))
 with pytest.raises(HTTPException) as error:policy.read_policy('issuer','subject','ai_hub')
 assert error.value.status_code==503

@pytest.mark.parametrize('url',['http://other-host:8000/api/v1/internal/platform-policy','http://signal-api:8000/other','http://signal-api:8000/api/v1/internal/platform-policy?next=evil'])
def test_relay_exception_cannot_be_used_for_arbitrary_http(configured,url):
 configured.setenv('PLATFORM_POLICY_URL',url)
 configured.setattr(policy,'open_policy',lambda req:pytest.fail('Unapproved HTTP destination reached'))
 with pytest.raises(HTTPException) as error:policy.read_policy('issuer','subject','ai_hub')
 assert error.value.status_code==503
