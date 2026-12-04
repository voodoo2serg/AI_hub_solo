"""Fresh, write-only encryption keyring. Never replaces existing data-encryption keys."""
import base64
import json
import os
from pathlib import Path
from prepare_g1 import main as prepare_base

def main(root=None):
    prepare_base(root)
    root=(Path(root) if root is not None else Path(__file__).resolve().parents[1])/".private"
    files={"keyring.json":{"current":"g2-1","keys":{"g2-1":base64.b64encode(os.urandom(32)).decode()}},"scope-aliases.json":[]}
    for name,value in files.items():
        path=root/name
        if path.exists():continue
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as file:json.dump(value,file)
        if os.name=="posix" and os.geteuid()==0:os.chown(path,10001,10001)

if __name__=="__main__":main()
