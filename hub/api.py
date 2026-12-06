import json,uuid
from fastapi import FastAPI,Depends,HTTPException,Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse,StreamingResponse
from pydantic import BaseModel,ConfigDict,Field,StrictBool,ValidationError
from fastapi import UploadFile,File,Form
from fastapi.responses import Response
from hub.workspace import Workspace
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from hub.auth import authenticate
from hub.config import Settings
from hub.db import Store,events
from hub.provider import Ollama
from hub.runtime import Runtime

class Turn(BaseModel):
    model_config=ConfigDict(extra='forbid')
    text:str=Field(min_length=1,max_length=2000)
    request_key:str=Field(min_length=8,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
    version:int=Field(ge=0,strict=True)
    expected_model:str|None=Field(default=None,max_length=100)
    external_confirmed:StrictBool=False
    synthetic_confirmed:StrictBool=False
    agent_id:uuid.UUID|None=None
    page:dict=Field(default_factory=dict)

def create_app(settings=None,provider=None):
    s=settings or Settings.environment();s.validate();store=Store(s.database_url)
    app=FastAPI(title='Соло-PR AI Hub',version='0.1.0',docs_url=None,redoc_url=None)
    from hub.platform_access import router as platform_access_router
    app.include_router(platform_access_router)
    app.state.settings=s;app.state.store=store;app.state.runtime=Runtime(store,s,provider or Ollama(s));app.state.workspace=Workspace(app.state.runtime)
    def failure(status,code,correlation):return JSONResponse(status_code=status,content={'code':code,'message':'Запрос не выполнен. Проверьте ввод или попробуйте позже.','correlation_id':correlation,'retryable':status in {429,503}})
    @app.middleware('http')
    async def bounded(request,call_next):
        request.state.correlation=str(uuid.uuid4());body=bytearray()
        async for part in request.stream():
            body.extend(part)
            if len(body)>(32768 if request.url.path=='/internal/platform-access' else 2*1024*1024+16384 if request.url.path=='/v1/files' else 18000 if request.url.path=='/v1/workspace' else 8192):return failure(413,'request_too_large',request.state.correlation)
        request._body=bytes(body)
        if request.url.path.startswith('/v1') and not s.enabled():return failure(503,'hub_disabled',request.state.correlation)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store';response.headers['X-Content-Type-Options']='nosniff'
        return response
    @app.exception_handler(HTTPException)
    async def expected(request,error):return failure(error.status_code,str(error.detail),request.state.correlation)
    @app.exception_handler(RequestValidationError)
    async def invalid(request,error):return failure(422,'invalid_request',request.state.correlation)
    @app.exception_handler(ValidationError)
    async def invalid_contract(request,error):return failure(422,'invalid_request',request.state.correlation)
    @app.exception_handler(IntegrityError)
    async def conflict(request,error):return failure(409,'concurrent_change',request.state.correlation)
    @app.exception_handler(Exception)
    async def unexpected(request,error):return failure(503,'service_unavailable',getattr(request.state,'correlation','unknown'))
    @app.get('/health/live')
    def alive():return {'status':'ok'}
    @app.get('/health/ready')
    def ready():
        try:store.ready()
        except Exception:raise HTTPException(503,'migration_or_database_unavailable') from None
        return {'status':'ready','profile':'g1-local-synthetic','enabled':s.enabled()}
    @app.get('/v1/conversations')
    def listing(p=Depends(authenticate)):return {'items':app.state.runtime.listing(p)}
    @app.post('/v1/conversations')
    def create(p=Depends(authenticate)):return app.state.runtime.create(p)
    @app.get('/v1/conversations/{cid}')
    def history(cid:uuid.UUID,after:int=0,p=Depends(authenticate)):
        if after<0:raise HTTPException(422,'invalid_cursor')
        return app.state.runtime.history(str(cid),p,after)
    @app.post('/v1/conversations/{cid}/messages')
    def message(cid:uuid.UUID,body:Turn,p=Depends(authenticate)):
        if not s.production(p):
            if not body.synthetic_confirmed:raise HTTPException(422,'synthetic_confirmation_required')
            if len(body.text)>500:raise HTTPException(422,'synthetic_text_limit')
        return app.state.runtime.enqueue(str(cid),p,body.text,body.request_key,body.version,{'agent_id':str(body.agent_id) if body.agent_id else None,'page':body.page,'expected_model':body.expected_model,'external_confirmed':body.external_confirmed})
    @app.post('/v1/conversations/{cid}/jobs/{jid}/cancel')
    def cancel(cid:uuid.UUID,jid:uuid.UUID,p=Depends(authenticate)):return app.state.runtime.cancel(str(cid),str(jid),p)
    @app.get('/v1/conversations/{cid}/events')
    def event_stream(cid:uuid.UUID,request:Request,p=Depends(authenticate)):
        with store.engine.connect() as db:
            app.state.runtime.owned(db,str(cid),p)
            from hub.db import jobs
            rows=list(db.execute(select(events.c.id,events.c.state).join(jobs).where(jobs.c.conversation_id==str(cid)).order_by(events.c.created,events.c.id)).mappings())
        last=request.headers.get('last-event-id');start=0
        if last:
            found=next((i for i,r in enumerate(rows) if r['id']==last),None)
            if found is None:raise HTTPException(409,'event_cursor_expired')
            start=found+1
        def frames():
            for row in rows[start:]:yield 'id: '+row['id']+'\nevent: status\ndata: '+json.dumps({'state':row['state']})+'\n\n'
        return StreamingResponse(frames(),media_type='text/event-stream')
    @app.post('/v1/workspace')
    async def workspace(request:Request,p=Depends(authenticate)):
        try:body=json.loads(await request.body())
        except ValueError:raise HTTPException(422,'invalid_request') from None
        return await app.state.workspace.execute(p,body)
    @app.post('/v1/files')
    async def upload(request:Request,p=Depends(authenticate)):
        # Authenticate exact bytes BEFORE multipart parsing consumes the request stream.
        from starlette.datastructures import UploadFile as FormUploadFile
        try:form=await request.form(max_files=1,max_fields=1)
        except Exception:raise HTTPException(422,'invalid_upload') from None
        try:
            if len(form.multi_items())!=2 or set(form)!={'file','synthetic_confirmed'} or not isinstance(form.get('file'),FormUploadFile) or form.get('synthetic_confirmed') not in {'true','false'}:
                raise HTTPException(422,'invalid_upload')
            file=form['file']
            return await app.state.workspace.files.upload(p,await file.read(2*1024*1024+1),file.filename,form['synthetic_confirmed']=='true')
        finally:await form.close()
    @app.get('/v1/files/{fid}')
    async def download(fid:uuid.UUID,p=Depends(authenticate)):
        data,name=await app.state.workspace.files.read(p,str(fid))
        from urllib.parse import quote
        return Response(data,media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(name),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    return app
