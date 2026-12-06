"""Narrow approved-assignment bridge, independent of model and public API keys."""
import hashlib,hmac,json,os,re,time,uuid
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool


async def verified_platform_command(request,service,lookup):
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>32768:raise HTTPException(413,'too_large')
    secret=os.getenv('ACCESS_ADMIN_SECRET','');issuer=os.getenv('ACCESS_ADMIN_ISSUER','').rstrip('/');owner=os.getenv('ACCESS_SUPERADMIN_SUB','')
    stamp=request.headers.get('x-access-timestamp','');nonce=request.headers.get('x-access-nonce','');given=request.headers.get('x-access-signature','')
    if len(secret)<32 or not issuer or not owner or not stamp.isdigit() or abs(time.time()-int(stamp))>60:
        raise HTTPException(401,'invalid_signature')
    try:uuid.UUID(nonce)
    except (ValueError,TypeError):raise HTTPException(401,'invalid_signature') from None
    expected=hmac.new(secret.encode(),b'access-admin-v1\n'+stamp.encode()+b'\n'+nonce.encode()+b'\n'+bytes(raw),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,given):raise HTTPException(401,'invalid_signature')
    try:
        c=json.loads(raw)
        if not isinstance(c,dict) or set(c)-{'version','operation','service','actor','target','role','enabled','projects','assignmentRevision','requestId'}:raise ValueError()
        target=c['target']
        if (c['version']!=1 or c['operation']!='apply_policy' or c['service']!=service or c['actor']!={'issuer':issuer,'subject':owner}
            or not isinstance(target,dict) or set(target)-{'issuer','subject','email','name'} or target['issuer']!=issuer or target['subject']==owner
            or not isinstance(target['email'],str) or len(target['email'])>254 or not re.fullmatch(r'[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+',target['email'])
            or type(c['assignmentRevision']) is not int or c['assignmentRevision']<1 or type(c['enabled']) is not bool):raise ValueError()
        uuid.UUID(target['subject']);uuid.UUID(c['requestId'])
        if target.get('name') is not None and (not isinstance(target['name'],str) or len(target['name'])>200):raise ValueError()
    except (KeyError,ValueError,TypeError,AttributeError):raise HTTPException(422,'invalid_assignment') from None
    policy=await run_in_threadpool(lookup,issuer,target['subject'],service,allow_denied=True)
    if not policy or policy['revision']!=c['assignmentRevision'] or policy['role']!=c['role'] or policy.get('desiredAllowed') is not c['enabled'] or policy['projects']!=c['projects']:
        raise HTTPException(409,'assignment_superseded')
    return c,policy
