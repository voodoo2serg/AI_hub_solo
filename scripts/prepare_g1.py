"""Generate private G1 credentials, disabled flags, and empty explicit bindings."""
import json,os,pathlib,secrets
ROOT=pathlib.Path(__file__).resolve().parents[1]
def main(root=None):
    target=(pathlib.Path(root) if root is not None else ROOT)/'.private'
    target.mkdir(mode=0o700,exist_ok=True)
    if any(target.iterdir()):raise SystemExit('Refusing to overwrite an existing private configuration')
    def write(name,text):
        path=target/name;path.write_text(text+'\n',encoding='utf-8');path.chmod(0o400)
        if os.name=='posix' and os.geteuid()==0:
            owner=999 if name.endswith('-password') else 10001
            os.chown(path,owner,owner)
    for role in ['bootstrap','migrator','runtime']:
        password=secrets.token_urlsafe(36);write(role+'-password',password)
        if role!='bootstrap':write(role+'-url',f'postgresql+psycopg://hub_{role}:{password}@db:5432/ai_hub')
    write('bridge-keys.json',json.dumps({k:secrets.token_urlsafe(48) for k in ['signal','voronka']}))
    write('bindings.json',json.dumps({'signal':{},'voronka':{}}));write('flags.json',json.dumps({'enabled':False}))
    print('Private files created; keys are not printed. Bindings are empty and Hub remains disabled.')
if __name__=='__main__':main()
