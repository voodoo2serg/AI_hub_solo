"""Private immutable S3 objects; envelope encryption prevents plaintext object-store exposure."""
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit, urlencode
import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException

MAX_FILE=2*1024*1024

class Keyring:
    def __init__(self):
        try:
            path=Path(os.environ["HUB_KEYRING_FILE"])
            if os.name=="posix" and path.stat().st_mode & 0o077:raise ValueError()
            value=json.loads(path.read_text())
            self.current=value["current"]
            self.keys={k:base64.b64decode(v,validate=True) for k,v in value["keys"].items()}
            if self.current not in self.keys or any(len(x)!=32 for x in self.keys.values()):raise ValueError()
        except (OSError,ValueError,KeyError,TypeError):
            raise HTTPException(503,"encryption_not_configured") from None
    def seal(self,data,aad):
        nonce=os.urandom(12)
        return self.current,nonce+AESGCM(self.keys[self.current]).encrypt(nonce,data,aad.encode())
    def open(self,key_id,data,aad):
        try:return AESGCM(self.keys[key_id]).decrypt(data[:12],data[12:],aad.encode())
        except Exception as exc:raise HTTPException(503,"object_integrity_failed") from exc

class PrivateS3:
    def __init__(self,credentials=None):
        try:
            value=credentials or json.loads(Path(os.environ["HUB_STORAGE_CREDENTIALS_FILE"]).read_text())
            value={**value,'bucket':value.get('bucket',os.getenv('HUB_MINIO_BUCKET','solo-ai-hub'))}
            self.access=value["access_key"];self.secret=value["secret_key"];self.bucket=value["bucket"]
            self.url=os.environ.get("HUB_MINIO_URL","http://minio:9000").rstrip("/")
            u=urlsplit(self.url)
            if u.scheme!="http" or u.hostname not in {"minio","raga-minio","media-minio","signal-media-minio-1","127.0.0.1","localhost"} or u.port!=9000 or u.username or u.password or u.path or u.query or u.fragment:raise ValueError()
            if not self.access or len(self.secret)<16 or not self.bucket or any(x not in "abcdefghijklmnopqrstuvwxyz0123456789-." for x in self.bucket):raise ValueError()
        except (OSError,ValueError,KeyError,TypeError):raise HTTPException(503,"storage_not_configured") from None
    def headers(self,method,path,body,query=''):
        now=datetime.now(timezone.utc);date=now.strftime("%Y%m%d");stamp=now.strftime("%Y%m%dT%H%M%SZ")
        host=urlsplit(self.url).netloc;sha=hashlib.sha256(body).hexdigest()
        names="host;x-amz-content-sha256;x-amz-date"
        canonical=method+"\n"+path+"\n"+query+"\n"+f"host:{host}\nx-amz-content-sha256:{sha}\nx-amz-date:{stamp}\n"+"\n"+names+"\n"+sha
        scope=date+"/us-east-1/s3/aws4_request"
        text="AWS4-HMAC-SHA256\n"+stamp+"\n"+scope+"\n"+hashlib.sha256(canonical.encode()).hexdigest()
        key=("AWS4"+self.secret).encode()
        for part in [date,"us-east-1","s3","aws4_request"]:key=hmac.new(key,part.encode(),hashlib.sha256).digest()
        sig=hmac.new(key,text.encode(),hashlib.sha256).hexdigest()
        return {"host":host,"x-amz-date":stamp,"x-amz-content-sha256":sha,"authorization":f"AWS4-HMAC-SHA256 Credential={self.access}/{scope}, SignedHeaders={names}, Signature={sig}"}
    async def request(self,method,key,body=b""):
        if not key.startswith("hub/") or ".." in key or len(key)>250:raise HTTPException(422,"invalid_object_key")
        path="/"+quote(self.bucket,safe="")+"/"+quote(key,safe="/")
        try:
            async with httpx.AsyncClient(trust_env=False,follow_redirects=False,timeout=15) as client:
                async with client.stream(method,self.url+path,content=body,headers=self.headers(method,path,body)) as response:
                    response.raise_for_status();out=bytearray()
                    async for part in response.aiter_bytes():
                        out.extend(part)
                        if len(out)>MAX_FILE+64:raise HTTPException(503,"object_limit")
                    return bytes(out)
        except httpx.HTTPError:raise HTTPException(503,"storage_unavailable") from None
    async def put(self,key,data):await self.request("PUT",key,data)
    async def get(self,key):return await self.request("GET",key)

    async def probe(self,workspace):
        prefix="hub/"+hashlib.sha256(workspace.encode()).hexdigest()+"/"
        query=urlencode(sorted({"list-type":"2","max-keys":"0","prefix":prefix}.items()),quote_via=quote)
        path="/"+quote(self.bucket,safe="")
        try:
            async with httpx.AsyncClient(trust_env=False,follow_redirects=False,timeout=5) as client:
                async with client.stream("GET",self.url+path+"?"+query,headers=self.headers("GET",path,b"",query)) as response:
                    response.raise_for_status();body=bytearray()
                    async for part in response.aiter_bytes():
                        body.extend(part)
                        if len(body)>8192:raise HTTPException(503,"storage_probe_failed")
                    if b"ListBucketResult" not in body:raise HTTPException(503,"storage_probe_failed")
        except httpx.HTTPError:raise HTTPException(503,"storage_probe_failed") from None
        return True
