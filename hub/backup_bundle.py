"""Offline encrypted Hub backup container. No network, shell, restore SQL or automatic TTL."""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
import tempfile

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC=b'SOLOHUB5\n'
CHUNK=1024*1024
LIMIT=8*1024*1024*1024


def safe_name(name):
    p=PurePosixPath(name)
    if not name or '\\' in name or ':' in name or p.is_absolute() or '..' in p.parts or name!=p.as_posix():
        raise ValueError('unsafe_backup_path')
    if name not in {'database.dump','manifest.json'} and not name.startswith(('private/','objects/')):
        raise ValueError('unexpected_backup_member')
    return p


class EncryptWriter:
    def __init__(self,file,encryptor):self.file=file;self.encryptor=encryptor
    def write(self,data):self.file.write(self.encryptor.update(data));return len(data)
    def flush(self):self.file.flush()


class HashReader:
    def __init__(self,file):self.file=file;self.hash=hashlib.sha256()
    def read(self,n=-1):
        data=self.file.read(n);self.hash.update(data);return data


def pack(output,database,private,objects,key,source):
    if len(key)!=32:raise ValueError('backup_key_must_be_32_bytes')
    if not isinstance(source,str) or len(source)!=40 or any(c not in '0123456789abcdef' for c in source):
        raise ValueError('pinned_source_required')
    private,objects=Path(private).resolve(),Path(objects).resolve()
    flags=json.loads((private/'flags.json').read_text())
    if flags!={'enabled':False}:raise ValueError('disable_and_quiesce_hub_before_backup')
    sources=[('database.dump',Path(database))]
    for prefix,root in [('private',private),('objects',objects)]:
        if not root.is_dir():raise ValueError('backup_source_missing')
        for path in sorted(root.rglob('*')):
            if path.is_symlink():raise ValueError('backup_symlink_forbidden')
            if path.is_file():sources.append((prefix+'/'+path.relative_to(root).as_posix(),path))
    if len(sources)>10000:raise ValueError('backup_member_limit')
    total=sum(p.stat().st_size for _,p in sources)
    if total>LIMIT:raise ValueError('backup_size_limit')
    output=Path(output);nonce=os.urandom(12)
    manifest={'schema':1,'source':source,'hub_schema_expected':'g5_0005','retention':'until_deletion_request','files':{}}
    try:
        with output.open('xb') as raw:
            os.chmod(output,0o600);raw.write(MAGIC+nonce)
            enc=Cipher(algorithms.AES(key),modes.GCM(nonce)).encryptor();enc.authenticate_additional_data(MAGIC)
            with tarfile.open(fileobj=EncryptWriter(raw,enc),mode='w|') as archive:
                for name,path in sources:
                    safe_name(name)
                    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)
                    with os.fdopen(os.open(path,flags),'rb') as file:
                        size=os.fstat(file.fileno()).st_size
                        item=tarfile.TarInfo(name);item.size=size;item.mode=0o600
                        reader=HashReader(file);archive.addfile(item,reader)
                        manifest['files'][name]={'size':size,'sha256':reader.hash.hexdigest()}
                data=json.dumps(manifest,sort_keys=True).encode()
                item=tarfile.TarInfo('manifest.json');item.size=len(data);item.mode=0o600
                archive.addfile(item,io.BytesIO(data))
            raw.write(enc.finalize());raw.write(enc.tag)
    except Exception:
        # A partial encrypted file has no valid final tag and is never a successful backup.
        # Retain it for diagnosis; never delete or overwrite an existing backup.
        raise
    return {'encrypted':True,'files':len(sources),'plaintext_bytes':total,'source':source}


def unpack(backup,destination,key):
    if len(key)!=32:raise ValueError('backup_key_must_be_32_bytes')
    destination=Path(destination).resolve()
    if not destination.is_dir() or any(destination.iterdir()):raise ValueError('empty_restore_directory_required')
    # Authenticate the entire encrypted container before creating any restored files.
    with tempfile.TemporaryFile(dir=destination.parent) as plain:
        with Path(backup).open('rb') as file:
            header=file.read(len(MAGIC)+12)
            if header[:len(MAGIC)]!=MAGIC:raise ValueError('invalid_backup_header')
            file.seek(0,2);end=file.tell()-16
            if end<len(header) or end>LIMIT+64*1024*1024:raise ValueError('invalid_backup_size')
            file.seek(end);tag=file.read(16);file.seek(len(header))
            dec=Cipher(algorithms.AES(key),modes.GCM(header[len(MAGIC):],tag)).decryptor()
            dec.authenticate_additional_data(MAGIC)
            remaining=end-len(header)
            while remaining:
                data=file.read(min(CHUNK,remaining))
                if not data:raise ValueError('truncated_backup')
                remaining-=len(data);plain.write(dec.update(data))
            plain.write(dec.finalize());plain.seek(0)
        with tarfile.open(fileobj=plain,mode='r:') as archive:
            members=archive.getmembers()
            if len(members)>10001:raise ValueError('backup_member_limit')
            names=set();size=0
            for item in members:
                safe_name(item.name)
                if not item.isfile() or item.name in names:raise ValueError('unsafe_backup_member')
                names.add(item.name);size+=item.size
            if size>LIMIT+8*1024*1024 or not {'manifest.json','database.dump','private/flags.json'}<=names:
                raise ValueError('incomplete_backup')
            item=archive.getmember('manifest.json')
            if item.size>8*1024*1024:raise ValueError('manifest_limit')
            manifest=json.loads(archive.extractfile(item).read())
            if manifest.get('schema')!=1 or set(manifest.get('files',{}))!=names-{'manifest.json'}:
                raise ValueError('invalid_backup_manifest')
            # Validate every member first. Never call tar.extract/extractall.
            for item in members:
                if item.name=='manifest.json':continue
                h=hashlib.sha256()
                with archive.extractfile(item) as file:
                    for data in iter(lambda:file.read(CHUNK),b''):h.update(data)
                expected=manifest['files'][item.name]
                if expected!={'size':item.size,'sha256':h.hexdigest()}:raise ValueError('backup_integrity_failed')
            with archive.extractfile('private/flags.json') as file:
                if json.load(file)!={'enabled':False}:raise ValueError('restore_must_remain_disabled')
            for item in members:
                target=destination.joinpath(*safe_name(item.name).parts)
                if not target.resolve().is_relative_to(destination):raise ValueError('unsafe_backup_path')
                target.parent.mkdir(parents=True,exist_ok=True)
                with archive.extractfile(item) as file,target.open('xb') as output:
                    os.chmod(target,0o600)
                    for data in iter(lambda:file.read(CHUNK),b''):output.write(data)
    return manifest
