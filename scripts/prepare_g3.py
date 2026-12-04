"""Prepare G3 files without replacing any deployed key, flag or binding."""
import json,os
from pathlib import Path
from prepare_g2 import main as prepare_base
def main(root=None):
    prepare_base(root)
    path=(Path(root) if root is not None else Path(__file__).resolve().parents[1])/".private"/"builder-bindings.json"
    if path.exists():return
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as file:json.dump({},file)
    if os.name=="posix" and os.geteuid()==0:os.chown(path,10001,10001)
if __name__=="__main__":main()
