"""Server-owned project opt-in and short-lived, body-bound private egress grant."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import time

def allowed(scope,workspace):
    try:
        value=json.loads(Path(os.environ['HUB_WORKING_SCOPES_FILE']).read_text())
        if not isinstance(value,dict) or set(value)!={'version','workspaces'} or type(value['version']) is not int or value['version']!=1 or not isinstance(value['workspaces'],dict):return False
        for name,scopes in value['workspaces'].items():
            if not isinstance(name,str) or not isinstance(scopes,list) or not scopes or any(not isinstance(s,str) or ':' not in s for s in scopes) or len(scopes)!=len(set(scopes)):return False
        return scope in value['workspaces'].get(workspace,[])
    except (OSError,ValueError,TypeError,KeyError):return False

def sign(secret,scope,workspace,body):
    value={'v':1,'scope':scope,'workspace':workspace,'time':int(time.time()),'body':hashlib.sha256(body).hexdigest()}
    raw=json.dumps(value,sort_keys=True,separators=(',',':')).encode()
    packed=base64.urlsafe_b64encode(raw).decode().rstrip('=')
    return packed+'.'+hmac.new(secret.encode(),b'hub-working-v1\0'+raw,hashlib.sha256).hexdigest()

def verify(secret,token,body):
    try:
        if not isinstance(token,str) or len(token)>1200:return False
        packed,signature=token.split('.')
        raw=base64.urlsafe_b64decode(packed+'='*(-len(packed)%4));value=json.loads(raw)
        if not hmac.compare_digest(signature,hmac.new(secret.encode(),b'hub-working-v1\0'+raw,hashlib.sha256).hexdigest()):return False
        return (set(value)=={'v','scope','workspace','time','body'} and type(value['v']) is int and value['v']==1
                and type(value['time']) is int and abs(time.time()-value['time'])<=15
                and value['body']==hashlib.sha256(body).hexdigest()
                and isinstance(value['scope'],str) and isinstance(value['workspace'],str)
                and allowed(value['scope'],value['workspace']))
    except (ValueError,TypeError,KeyError):return False
