import hashlib,hmac,json,time
import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from hub import platform_policy as policy

SECRET='fixture-read-secret-'+'x'*48
URL='http://signal-api:8000/api/v1/internal/platform-policy'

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

class PlatformRelayTests(unittest.TestCase):
 def setUp(self):
  env=patch.dict(os.environ,{'PLATFORM_ACCESS_MODE':'enforce','PLATFORM_POLICY_URL':URL,'PLATFORM_POLICY_INTERNAL_RELAY':'signal','PLATFORM_POLICY_READ_SECRET':SECRET})
  env.start();self.addCleanup(env.stop)

 def test_internal_relay_requires_cms_proof_bound_to_this_request(self):
  with patch.object(policy,'open_policy',response_for):
   self.assertTrue(policy.read_policy('https://auth.example.invalid/realms/solo-pr','verified-subject','ai_hub')['allowed'])

 def test_unsigned_or_modified_internal_response_cannot_grant(self):
  with patch.object(policy,'open_policy',lambda req:response_for(req,valid=False)):
   with self.assertRaises(HTTPException) as error:policy.read_policy('issuer','subject','ai_hub')
  self.assertEqual(error.exception.status_code,503)

 def test_relay_exception_cannot_be_used_for_arbitrary_http(self):
  for url in ['http://other-host:8000/api/v1/internal/platform-policy','http://signal-api:8000/other','http://signal-api:8000/api/v1/internal/platform-policy?next=evil']:
   with self.subTest(url=url),patch.dict(os.environ,{'PLATFORM_POLICY_URL':url}),patch.object(policy,'open_policy',side_effect=AssertionError('Unapproved HTTP destination reached')) as outbound:
    with self.assertRaises(HTTPException) as error:policy.read_policy('issuer','subject','ai_hub')
    self.assertEqual(error.exception.status_code,503);outbound.assert_not_called()
