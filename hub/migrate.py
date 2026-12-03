"""Explicit additive migration and non-destructive G1 compatibility rollback."""
import argparse
import os
from pathlib import Path
from hub.db import Store

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",nargs="?",choices=["upgrade","rollback-g1"],default="upgrade")
    args=parser.parse_args()
    url=os.getenv("HUB_DATABASE_URL") or Path(os.environ["HUB_DATABASE_URL_FILE"]).read_text().strip()
    store=Store(url)
    try:
        if args.action=="upgrade":store.migrate()
        else:store.rollback_g1(os.environ["HUB_FLAGS_FILE"])
    finally:store.engine.dispose()

if __name__=="__main__":main()
