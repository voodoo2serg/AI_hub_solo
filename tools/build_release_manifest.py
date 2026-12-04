"""Build a reviewable lock after manual merges and local image builds; never deploy."""
import argparse
import hashlib
import json
from pathlib import Path
from release_check import validate,POLICY,FEATURES


def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--images',required=True)
    p.add_argument('--model-digest',required=True);p.add_argument('--output',required=True)
    p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));args=p.parse_args()
    root=Path(args.root).resolve()
    paths=[root/'Dockerfile',root/'compose.yaml',root/'requirements.txt']
    for dirname in ['hub','packages','scripts']:
        paths += [x for x in (root/dirname).rglob('*') if x.is_file() and '__pycache__' not in x.parts and x.suffix in {'.py','.js','.json'}]
    files={x.relative_to(root).as_posix():hashlib.sha256(x.read_bytes()).hexdigest() for x in sorted(paths)}
    value={'schema':1,'profile':'staff-local-synthetic','sources':json.loads(Path(args.sources).read_text()),
           'images':json.loads(Path(args.images).read_text()),'model_digest':args.model_digest,
           'policy':dict(POLICY),'features':sorted(FEATURES),'files':files}
    errors=validate(value,root)
    if errors:raise SystemExit('Release lock not written: '+', '.join(errors))
    output=Path(args.output)
    with output.open('x',encoding='utf-8') as file:file.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'written':True,'content_pins':len(files),'activation_performed':False}))


if __name__=='__main__':main()
