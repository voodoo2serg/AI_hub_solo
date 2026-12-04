"""Fresh or additive preparation. Never rotates deployed credentials or enables flags."""
import json
import os
from pathlib import Path
from prepare_g3 import main as prepare_base

ROOT=Path(__file__).resolve().parents[1]
REQUIRED=('bootstrap-password','migrator-password','runtime-password','migrator-url',
          'runtime-url','bridge-keys.json','bindings.json','flags.json','keyring.json',
          'scope-aliases.json','builder-bindings.json')


def main(root=None):
    root=Path(root) if root is not None else ROOT
    private=root/'.private'
    if private.is_symlink():raise SystemExit('Protected configuration directory cannot be a symlink')
    if not private.exists() or not any(private.iterdir()):prepare_base(root)
    for name in REQUIRED:
        path=private/name
        if not path.is_file() or path.is_symlink():raise SystemExit('Incomplete protected configuration: '+name)
        if os.name=='posix' and path.stat().st_mode & 0o077:raise SystemExit('Unsafe configuration permissions: '+name)
    if json.loads((private/'flags.json').read_text())!={'enabled':False}:
        raise SystemExit('Disable Hub explicitly before release preparation')
    recovery=root/'.recovery'
    if recovery.is_symlink():raise SystemExit('Recovery directory cannot be a symlink')
    recovery.mkdir(mode=0o700,exist_ok=True)
    key=recovery/'backup.key'
    if key.exists():
        if key.is_symlink() or len(key.read_bytes())!=32 or (os.name=='posix' and key.stat().st_mode & 0o077):
            raise SystemExit('Invalid existing backup key; nothing was replaced')
    else:
        fd=os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o400)
        with os.fdopen(fd,'wb') as file:file.write(os.urandom(32))
    print('G5 protected files verified. Existing keys unchanged. Hub remains disabled. Backup key is separate from backup sources.')


if __name__=='__main__':main()
