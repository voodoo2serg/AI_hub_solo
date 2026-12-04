"""Isolated Hub process for the native CRM browser test; production dependency lock is preserved."""
import asyncio
import json
import os
from pathlib import Path
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def main():
    if os.getenv("G2_HUB_BROWSER_FIXTURE")!="1":raise SystemExit("Explicit fixture opt-in required")
    root=Path(os.environ["G1_FIXTURE_DIR"])
    from hub.api import create_app
    from hub.config import Settings
    import uvicorn
    class Provider:
        async def chat(self,rows):
            await asyncio.sleep(.2)
            return "Добро пожаловать на учебный курс!",{"prompt_eval_count":35,"eval_count":12}
    settings=Settings("sqlite:///"+str(root/"hub.sqlite"),str(root/"keys"),str(root/"bindings"),str(root/"flags"),"sha256:"+"1"*64,model=os.getenv("G1_FIXTURE_MODEL","llama3.2:1b"))
    if os.getenv("G1_FIXTURE_CATALOG")=="1":
        catalog=root/"local-models.json"
        catalog.write_text(json.dumps({"llama3.2:1b":"sha256:"+"1"*64,"llama3.2:3b":"sha256:"+"2"*64}))
        os.environ["HUB_MODEL_CATALOG_FILE"]=str(catalog)
    if os.getenv("G1_FIXTURE_OPENROUTER")=="1":
        (root/"or-key").write_text("sk-or-v1-"+"fixture"*10)
        (root/"or-flags").write_text(json.dumps({"enabled":True}))
        os.environ["HUB_OPENROUTER_KEY_FILE"]=str(root/"or-key")
        os.environ["HUB_OPENROUTER_FLAGS_FILE"]=str(root/"or-flags")
    hub=create_app(settings,Provider());hub.state.store.migrate()
    async def work():
        while True:
            try:
                await hub.state.workspace.knowledge.flush_one()
                await hub.state.workspace.jobs.once()
                await hub.state.runtime.once()
            except Exception:
                pass
            await asyncio.sleep(.1)
    threading.Thread(target=lambda:asyncio.run(work()),daemon=True).start()
    uvicorn.run(hub,host="127.0.0.1",port=8090,log_level="error",access_log=False)
if __name__=="__main__":main()
