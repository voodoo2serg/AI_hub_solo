"""Operator release gate. Read-only; never deploys, enables flags or executes model commands."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

REPOS={'AI_hub_solo','signal','voronka','RAG_for_AI','solo_pr','lms_end','openolat-solo-pr'}
FEATURES={'chat','memory','knowledge','inactive_builder','writer_preview','operator_help','agent_drafts','diagnostics'}
POLICY={'staff_only':True,'synthetic_only':True,'local_only':True,'paid':False,
        'external_models':False,'public_help':False,'business_sends':False,'auto_deploy':False}


def validate(value,root):
    errors=[]
    if not isinstance(value,dict) or set(value)!={'schema','profile','sources','images','model_digest','policy','features','files'}:
        return ['invalid_manifest_fields']
    if type(value['schema']) is not int or value['schema']!=1 or value['profile']!='staff-local-synthetic':errors.append('unapproved_profile')
    if not isinstance(value['policy'],dict) or set(value['policy'])!=set(POLICY) or any(type(value['policy'][k]) is not bool or value['policy'][k]!=v for k,v in POLICY.items()):errors.append('policy_requires_separate_approval')
    sources=value['sources']
    if not isinstance(sources,dict) or set(sources)!=REPOS or any(not isinstance(s,str) or not re.fullmatch('[a-f0-9]{40}',s) for s in sources.values()):errors.append('pin_all_source_commits_after_merge')
    images=value['images']
    if not isinstance(images,dict) or set(images)!={'hub','signal','voronka','raga','ollama','postgres'} or any(not isinstance(s,str) or not re.fullmatch(r'(?:[a-zA-Z0-9./_-]+@)?sha256:[a-f0-9]{64}',s) for s in images.values()):errors.append('pin_all_image_digests_after_build')
    if not isinstance(value['model_digest'],str) or not re.fullmatch(r'sha256:[a-f0-9]{64}',value['model_digest']):errors.append('pin_admitted_model')
    if not isinstance(value['features'],list) or any(not isinstance(x,str) for x in value['features']) or len(value['features'])!=len(set(value['features'])) or not set(value['features'])<=FEATURES:errors.append('unsupported_features')
    files=value['files']
    if not isinstance(files,dict) or not files:errors.append('content_hashes_required')
    else:
        for name,expected in files.items():
            if (not isinstance(name,str) or '\\' in name or ':' in name or name.startswith('.')
                    or '..' in Path(name).parts or Path(name).is_absolute()):
                errors.append('unsafe_content_path');continue
            path=(root/name)
            if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink() or not path.is_file():errors.append('missing_content:'+name);continue
            if path.stat().st_size>2*1024*1024:errors.append('content_limit:'+name);continue
            if not isinstance(expected,str) or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:errors.append('content_changed:'+name)
    return errors


def live_checks(value):
    errors=[]
    memory={x.split(':',1)[0]:int(x.split()[1])*1024 for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')}
    if memory.get('MemAvailable',0)<5*1024**3:errors.append('less_than_5GiB_available_memory')
    if shutil.disk_usage('/').free<15*1024**3:errors.append('less_than_15GiB_free_disk')
    for kind,image in value['images'].items():
        result=subprocess.run(['docker','image','inspect',image],capture_output=True,text=True,timeout=10)
        if result.returncode:errors.append('image_not_installed:'+kind);continue
        data=json.loads(result.stdout)[0]
        if kind=='hub' and (data.get('Config',{}).get('Labels') or {}).get('org.opencontainers.image.revision')!=value['sources']['AI_hub_solo']:
            errors.append('hub_image_source_mismatch')
    return errors


def main():
    p=argparse.ArgumentParser();p.add_argument('manifest');p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));p.add_argument('--live',action='store_true');p.add_argument('--full-release',action='store_true');args=p.parse_args()
    root=Path(args.root).resolve();value=json.loads(Path(args.manifest).read_text());errors=validate(value,root)
    if args.full_release:
        plan=json.loads((root/'docs/backlog/tickets.json').read_text())
        open_tasks=[t['id'] for t in plan['tickets'] if t['id']!='AIH-056' and t['status']!='DONE']
        errors+=['open_required_task:'+x for x in open_tasks]
        errors+=['unpassed_acceptance:'+k for k,v in plan['acceptance_results'].items() if v['status']!='PASS']
        errors+=['owner_decision_pending:'+d['id'] for d in plan['owner_decisions'] if d['status'] not in {'APPROVED','APPROVED_LIMITED'}]
    if args.live and not errors:errors+=live_checks(value)
    print(json.dumps({'status':'BLOCKED' if errors else 'PASS','scope':'full_release' if args.full_release else 'closed_profile_package','errors':errors,'activation_performed':False,'deployment_performed':False},ensure_ascii=True))
    raise SystemExit(1 if errors else 0)


if __name__=='__main__':main()
