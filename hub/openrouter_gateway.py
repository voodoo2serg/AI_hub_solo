"""Optional internal egress service: two fixed OpenRouter routes, no public port."""
import ipaddress,json,os,re
from pathlib import Path
from types import SimpleNamespace
import httpx
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from hub.openrouter import bounded,wire,key
from hub.policy import clean
from urllib.parse import urlsplit

def upstream():
    file=os.getenv('HUB_OPENROUTER_UPSTREAM_FILE')
    if not file:return 'https://openrouter.ai/api/v1'
    value=json.loads(Path(file).read_text())
    if not isinstance(value,dict) or set(value)!={'base_url','tailnet_peer'}:raise ValueError('invalid_private_upstream')
    u=urlsplit(value['base_url'])
    address=ipaddress.ip_address(value['tailnet_peer'])
    if address not in ipaddress.ip_network('100.64.0.0/10') or u.hostname!=str(address) or u.scheme!='http' or u.port!=18089 or u.path!='/api/v1' or u.username or u.password or u.query or u.fragment:
        raise ValueError('invalid_private_upstream')
    return value['base_url']

def create_app():
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    @app.get('/health/live')
    def health():return {'status':'ok'}
    async def proxy(request:Request):
        try:
            if json.loads(Path(os.environ['HUB_OPENROUTER_FLAGS_FILE']).read_text())!={'enabled':True}:raise ValueError()
        except (OSError,ValueError,TypeError,KeyError):return JSONResponse({'error':'provider_disabled'},status_code=503)
        if request.url.query:return JSONResponse({'error':'invalid_request'},status_code=422)
        headers={};kwargs={}
        if request.method=='POST':
            auth=request.headers.get('authorization','')
            if not re.fullmatch(r'Bearer sk-or-v1-[a-zA-Z0-9_-]{40,160}',auth):return JSONResponse({'error':'unauthorized'},status_code=401)
            raw=bytearray()
            async for part in request.stream():
                raw.extend(part)
                if len(raw)>32768:return JSONResponse({'error':'request_too_large'},status_code=413)
            try:
                data=json.loads(raw);messages=data['messages']
                production=data.get('max_tokens')==256
                if production:
                    from hub.working_mode import verify
                    if not verify(key(),request.headers.get('x-hub-working-grant',''),bytes(raw)):return JSONResponse({'error':'project_not_admitted'},status_code=403)
                elif len(raw)>8192:raise ValueError()
                if not isinstance(messages,list) or not 1<=len(messages)<=40:raise ValueError()
                for m in messages:
                    if set(m)!={'role','content'} or m['role'] not in {'user','assistant','system'} or not isinstance(m['content'],str) or len(m['content'])>(4000 if production else 1000):raise ValueError()
                    clean(m['content'],production)
                expected=wire(SimpleNamespace(model=data.get('model'),output_tokens=256 if production else 48),messages)
                if json.dumps(data,sort_keys=True,separators=(',',':'))!=json.dumps(expected,sort_keys=True,separators=(',',':')):raise ValueError()
            except Exception:return JSONResponse({'error':'invalid_request'},status_code=422)
            headers={'Authorization':auth,'Content-Type':'application/json'};kwargs={'content':bytes(raw),'headers':headers}
        target='/models' if request.method=='GET' else '/chat/completions'
        try:
            async with httpx.AsyncClient(base_url=upstream(),trust_env=False,follow_redirects=False,timeout=httpx.Timeout(45,connect=3,pool=3,write=5)) as client:
                data=await bounded(client,request.method,target,**kwargs)
            return JSONResponse(data,headers={'Cache-Control':'no-store'})
        except httpx.HTTPStatusError as e:
            status=e.response.status_code
            return JSONResponse({'error':'provider_rejected'},status_code=status if status in {400,401,402,403,404,413,422,429} else 503)
        except Exception:return JSONResponse({'error':'provider_unavailable'},status_code=503)
    app.add_api_route('/api/v1/models',proxy,methods=['GET'])
    app.add_api_route('/api/v1/chat/completions',proxy,methods=['POST'])
    return app
