"""Loopback-only UI harness with real BFF signatures and a fake model, never a deployment service."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def main():
    if os.getenv('HUB_WORKING_BROWSER_FIXTURE')!='1':raise SystemExit('Explicit isolated test opt-in required')
    import httpx
    import uvicorn
    from fastapi import FastAPI,Request
    from fastapi.responses import HTMLResponse,Response
    from hub.api import create_app
    from hub.config import Settings
    spec=importlib.util.spec_from_file_location('working_native_bridge',ROOT/'packages/host-bridge/bridge.py')
    bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)
    private=Path(tempfile.mkdtemp(prefix='hub-working-ui-'));key=secrets.token_urlsafe(48)
    values={'keys':{'signal':key},'bindings':{'signal':{'working':'working-ws','training':'training-ws'}},'host-bindings':{'working':'working-ws','training':'training-ws'},'flags':{'enabled':True},'working':{'version':1,'workspaces':{'working-ws':['signal:working']}},'host-working':{'working':'working-ws'},'catalog':{'llama3.2:1b':'sha256:'+'1'*64,'llama3.2:3b':'sha256:'+'2'*64},'or-flags':{'enabled':True}}
    for name,value in values.items():(private/name).write_text(json.dumps(value))
    (private/'key').write_text(key);(private/'or-key').write_text('sk-or-v1-'+'fixture'*10)
    os.environ.update(AI_HUB_ENABLED='1',AI_HUB_URL='http://hub-api:8090',AI_HUB_BRIDGE_KEY_FILE=str(private/'key'),AI_HUB_BINDINGS_FILE=str(private/'host-bindings'),AI_HUB_WORKING_BINDINGS_FILE=str(private/'host-working'),AI_HUB_BROWSER_ORIGINS='http://127.0.0.1:18765',HUB_WORKING_SCOPES_FILE=str(private/'working'),HUB_MODEL_CATALOG_FILE=str(private/'catalog'),HUB_OPENROUTER_KEY_FILE=str(private/'or-key'),HUB_OPENROUTER_FLAGS_FILE=str(private/'or-flags'))
    class Model:
        async def chat(self,rows):
            await asyncio.sleep(.2)
            text='Ответ сохранён. Контакт: client@example.org.' if 'real work' in rows[0]['content'] else 'Учебный ответ.'
            return text,{'prompt_eval_count':30,'eval_count':15}
    settings=Settings('sqlite:///'+str(private/'hub.sqlite'),str(private/'keys'),str(private/'bindings'),str(private/'flags'),'sha256:'+'1'*64)
    hub=create_app(settings,Model());hub.state.store.migrate()
    async def forward(url,method,path,body,signed,content_type='application/json',limit=262144):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=hub),base_url='http://hub-api:8090') as client:
            return await client.request(method,path,content=body,headers={**signed,'content-type':content_type})
    bridge.forward=forward
    native=FastAPI();base='/api/v1/ai';scopes=[{'id':'working','name':'Учебный проект · рабочий режим'},{'id':'training','name':'Другой проект · тестовый режим'}]
    @native.get('/')
    def home():return HTMLResponse('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><h1>Проверка помощника</h1><a href="'+base+'/admin">Настройки помощника</a><script type="module" src="'+base+'/widget.js" data-solo-copilot data-base="'+base+'"></script>')
    @native.get(base+'/meta')
    def meta():return {**bridge.metadata('operator','fixture-session',scopes,bridge.ADMIN_CAPS),'management_url':base+'/admin'}
    @native.post(base+'/request')
    async def request(request:Request):return await bridge.proxy(request,await bridge.read_command(request),'signal','operator','fixture-session',scopes,bridge.ADMIN_CAPS)
    @native.get(base+'/admin')
    def admin():return HTMLResponse(bridge.admin_html(base,'/'))
    @native.get(base+'/widget.js')
    def widget():return Response((ROOT/'packages/copilot-ui/copilot.js').read_bytes(),media_type='text/javascript')
    @native.get(base+'/control.js')
    def control():return Response((ROOT/'packages/control-ui/control.js').read_bytes(),media_type='text/javascript')
    @native.on_event('startup')
    async def startup():
        async def worker():
            while True:
                await hub.state.runtime.once();await asyncio.sleep(.05)
        native.state.worker=asyncio.create_task(worker())
    uvicorn.run(native,host='127.0.0.1',port=18765,access_log=False,log_level='error')

if __name__=='__main__':main()
