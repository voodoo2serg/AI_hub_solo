"""Optional internal egress service: two fixed OpenRouter routes, no public port."""
import json,os,re
from pathlib import Path
from types import SimpleNamespace
import httpx
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from hub.openrouter import bounded,wire
from hub.policy import clean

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
                if len(raw)>8192:return JSONResponse({'error':'request_too_large'},status_code=413)
            try:
                data=json.loads(raw);messages=data['messages']
                if not isinstance(messages,list) or not 1<=len(messages)<=40:raise ValueError()
                for m in messages:
                    if set(m)!={'role','content'} or m['role'] not in {'user','assistant','system'} or not isinstance(m['content'],str) or len(m['content'])>1000:raise ValueError()
                    clean(m['content'])
                if data!=wire(SimpleNamespace(output_tokens=48),messages):raise ValueError()
            except Exception:return JSONResponse({'error':'invalid_request'},status_code=422)
            headers={'Authorization':auth,'Content-Type':'application/json'};kwargs={'content':bytes(raw),'headers':headers}
        target='/models' if request.method=='GET' else '/chat/completions'
        try:
            async with httpx.AsyncClient(base_url='https://openrouter.ai/api/v1',trust_env=False,follow_redirects=False,timeout=httpx.Timeout(45,connect=3,pool=3,write=5)) as client:
                data=await bounded(client,request.method,target,**kwargs)
            return JSONResponse(data,headers={'Cache-Control':'no-store'})
        except httpx.HTTPStatusError as e:
            status=e.response.status_code
            return JSONResponse({'error':'provider_rejected'},status_code=status if status in {400,401,402,403,404,413,422,429} else 503)
        except Exception:return JSONResponse({'error':'provider_unavailable'},status_code=503)
    app.add_api_route('/api/v1/models',proxy,methods=['GET'])
    app.add_api_route('/api/v1/chat/completions',proxy,methods=['POST'])
    return app
