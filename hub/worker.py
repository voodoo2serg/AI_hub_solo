import asyncio
from hub.config import Settings
from hub.db import Store
from hub.provider import Ollama
from hub.runtime import Runtime
async def main():
    settings=Settings.environment();settings.validate();store=Store(settings.database_url);store.ready()
    runtime=Runtime(store,settings,Ollama(settings))
    while True:
        try:worked=await runtime.once()
        except Exception:worked=False
        if not worked:await asyncio.sleep(1)
if __name__=='__main__':asyncio.run(main())
