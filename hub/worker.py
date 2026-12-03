import asyncio
from hub.config import Settings
from hub.db import Store
from hub.provider import Ollama
from hub.runtime import Runtime
from hub.workspace import Workspace
async def main():
    settings=Settings.environment();settings.validate();store=Store(settings.database_url);store.ready()
    runtime=Runtime(store,settings,Ollama(settings));workspace=Workspace(runtime)
    while True:
        try:
            projected=await workspace.knowledge.flush_one()
            advanced=await workspace.jobs.once()
            worked=await runtime.once() or projected or advanced
        except Exception:worked=False
        if not worked:await asyncio.sleep(1)
if __name__=='__main__':asyncio.run(main())
