import asyncio
from hub.config import Settings
from hub.db import Store
from hub.provider import Ollama
from hub.runtime import Runtime
from hub.workspace import Workspace
from hub.worker_health import beat
async def main():
    settings=Settings.environment();settings.validate();store=Store(settings.database_url);store.ready()
    runtime=Runtime(store,settings,Ollama(settings));workspace=Workspace(runtime)
    while True:
        try:
            if not settings.enabled():
                beat(store,'disabled');await asyncio.sleep(1);continue
            beat(store,'ready')
            projected=await workspace.knowledge.flush_one()
            advanced=await workspace.jobs.once()
            worked=await runtime.once() or projected or advanced
        except Exception:
            worked=False
            try:beat(store,'degraded')
            except Exception:pass
        if not worked:await asyncio.sleep(1)
if __name__=='__main__':asyncio.run(main())
