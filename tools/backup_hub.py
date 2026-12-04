"""Offline operator-only tool; database/object export and actual restore stay explicit."""
import argparse
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hub.backup_bundle import pack,unpack


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['pack','unpack'])
    parser.add_argument('--key-file',required=True)
    parser.add_argument('--archive',required=True)
    parser.add_argument('--database')
    parser.add_argument('--private')
    parser.add_argument('--objects')
    parser.add_argument('--source')
    parser.add_argument('--destination')
    args=parser.parse_args()
    keypath=Path(args.key_file).resolve()
    if os.name=='posix' and keypath.stat().st_mode & 0o077:raise SystemExit('Protect backup key permissions first')
    key=keypath.read_bytes()
    if args.action=='pack':
        if not all([args.database,args.private,args.objects,args.source]):parser.error('pack requires database/private/objects/source')
        if any(keypath.is_relative_to(Path(p).resolve()) for p in [args.private,args.objects]):
            raise SystemExit('Keep the backup key outside the sources')
        result=pack(args.archive,args.database,args.private,args.objects,key,args.source)
    else:
        if not args.destination:parser.error('unpack requires empty destination')
        result=unpack(args.archive,args.destination,key)
        result={'verified':True,'files':len(result['files']),'source':result['source'],'database_restored':False,'flags_enabled':False}
    print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':main()
