import base64,hashlib,hmac,json,time,uuid
from dataclasses import dataclass
from fastapi import HTTPException,Request
from sqlalchemy import insert,select
from sqlalchemy.exc import IntegrityError
from hub.db import nonces,audit

def packed(principal):return base64.urlsafe_b64encode(json.dumps(principal,sort_keys=True,separators=(',',':')).encode()).decode().rstrip('=')
def signature(key,method,path,body,host,timestamp,nonce,principal):
    text='\n'.join(['hub-bridge-v1',host,timestamp,nonce,method,path,hashlib.sha256(body).hexdigest(),principal])
    return hmac.new(key.encode(),text.encode(),hashlib.sha256).hexdigest()

def sign_headers(key,host,principal,method,path,body=b''):
    stamp=str(int(time.time()));nonce=str(uuid.uuid4());value=packed(principal)
    return {'x-hub-host':host,'x-hub-time':stamp,'x-hub-nonce':nonce,'x-hub-principal':value,'x-hub-signature':signature(key,method,path,body,host,stamp,nonce,value)}

@dataclass(frozen=True)
class Principal:
    actor:str
    workspace:str
    scope:str
    host:str
    caps:tuple[str,...]=('chat',)
    grants:tuple[str,...]=()
    data_class:str='synthetic'
    oidc_issuer:str|None=None
    oidc_subject:str|None=None

async def authenticate(request:Request):
    settings=request.app.state.settings;store=request.app.state.store
    try:
        host=request.headers['x-hub-host'];stamp=request.headers['x-hub-time'];nonce=request.headers['x-hub-nonce'];value=request.headers['x-hub-principal'];sig=request.headers['x-hub-signature']
        if len(value)>1500 or str(uuid.UUID(nonce))!=nonce or abs(time.time()-int(stamp))>15:raise ValueError()
        key=settings.keys()[host]
        path=request.url.path+('?' + request.url.query if request.url.query else '')
        expected=signature(key,request.method,path,await request.body(),host,stamp,nonce,value)
        if not hmac.compare_digest(expected,sig):raise ValueError()
        data=json.loads(base64.urlsafe_b64decode(value+'='*(-len(value)%4)))
        from hub.contracts import CAPS
        keys=set(data)-{'identity'}
        if keys not in ({'actor','workspace','scope','audience','data_class'},{'actor','workspace','scope','audience','data_class','caps'}) or data['audience']!='solo-ai-hub' or data['data_class'] not in {'synthetic','production'}:raise ValueError()
        identity=data.get('identity',{})
        if not isinstance(identity,dict) or (identity and (set(identity)!={'issuer','subject'} or any(not isinstance(identity[k],str) for k in identity))):raise ValueError()
        from hub.platform_policy import read_policy
        from starlette.concurrency import run_in_threadpool
        policy=await run_in_threadpool(read_policy,identity.get('issuer',''),identity.get('subject',''),'ai_hub')
        caps=data.get('caps',['chat'])
        if not isinstance(caps,list) or not caps or any(not isinstance(x,str) or x not in CAPS for x in caps) or len(caps)!=len(set(caps)) or 'chat' not in caps:raise ValueError()
        if any(not isinstance(data[k],str) or not 1<=len(data[k])<=100 for k in ['actor','workspace','scope']):raise ValueError()
        if settings.mapping().get(host,{}).get(data['scope'])!=data['workspace']:raise ValueError()
        scope=host+':'+data['scope']
        if data['data_class']!=('production' if settings.production_allowed(scope,data['workspace']) else 'synthetic'):raise ValueError()
        if policy and policy['role'] not in {'admin','superadmin'}:
            caps=[cap for cap in caps if cap not in {'hub.manage','memory.review','inspect'}]
        from hub.platform_scope import project_grants
        grants=project_grants(policy,scope,settings.scope_grants(scope,data['workspace']))
        p=Principal(data['actor'],data['workspace'],scope,host,tuple(sorted(caps)),grants,data['data_class'],identity.get('issuer'),identity.get('subject'))
        with store.engine.begin() as db:
            refs=['sha256:'+hashlib.sha256(s.encode()).hexdigest() for s in (p.grants or (p.scope,))]
            seen=db.scalar(select(audit.c.id).where(audit.c.workspace==p.workspace,audit.c.kind=='data.production.admitted',audit.c.reference.in_(refs)).limit(1))
            # Revocation must not relabel existing real conversations/notes as
            # synthetic and then send them through the old synthetic route.
            if p.data_class=='synthetic' and seen:raise ValueError()
            own='sha256:'+hashlib.sha256(p.scope.encode()).hexdigest()
            if p.data_class=='production' and not db.scalar(select(audit.c.id).where(audit.c.workspace==p.workspace,audit.c.kind=='data.production.admitted',audit.c.reference==own).limit(1)):
                store.log(db,'data.production.admitted',p,own)
            db.execute(insert(nonces).values(nonce=host+':'+nonce,host=host,created=time.time()))
        return p
    except (ValueError,KeyError,TypeError,IntegrityError,OSError):
        raise HTTPException(401,'bridge_auth_failed') from None
