"""Private Tailscale-only OpenRouter relay; standard library, no open proxy."""
import hashlib
import hmac
import ipaddress
import json
import os
import pathlib
import re
import socket
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODELS=frozenset({'google/gemma-4-31b-it:free','nvidia/nemotron-3.5-lightning:free'})
LIMIT=32768
CONCURRENCY=threading.BoundedSemaphore(4)

def validate_request(data,allow_data_use=False):
    if not isinstance(data,dict) or data.get('model') not in MODELS:return False
    messages=data.get('messages')
    tokens=data.get('max_tokens')
    if type(tokens) is not int or tokens not in {48,256}:return False
    if not isinstance(messages,list) or not 1<=len(messages)<=40:return False
    for m in messages:
        if not isinstance(m,dict) or set(m)!={'role','content'} or m['role'] not in {'user','assistant','system'} or not isinstance(m['content'],str) or len(m['content'])>(4000 if tokens==256 else 1000):return False
    expected={'model':data['model'],'messages':messages,'stream':False,'max_tokens':tokens,'temperature':0,
              'reasoning':{'enabled':False,'exclude':True},
              'provider':{'allow_fallbacks':False,'require_parameters':True,
                          'data_collection':'allow' if allow_data_use else 'deny',
                          'max_price':{'prompt':0,'completion':0,'request':0}}}
    return json.dumps(data,sort_keys=True,separators=(',',':'))==json.dumps(expected,sort_keys=True,separators=(',',':'))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def setup(self):
        super().setup();self.connection.settimeout(8)
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)));self.send_header('Connection','close');self.end_headers()
        self.wfile.write(raw);self.close_connection=True
    def do_GET(self):self.handle_request()
    def do_POST(self):self.handle_request()
    def handle_request(self):
        if self.client_address[0]!=self.server.allowed_source:return self.reply(403,{'error':'peer_forbidden'})
        if self.command=='GET' and self.path=='/health/live':return self.reply(200,{'status':'ok'})
        if (self.command,self.path) not in {('GET','/api/v1/models'),('POST','/api/v1/chat/completions')}:
            return self.reply(404,{'error':'not_found'})
        if not CONCURRENCY.acquire(blocking=False):return self.reply(429,{'error':'relay_busy'})
        try:
            raw=None;headers={'Accept':'application/json'}
            if self.command=='POST':
                auth=self.headers.get('Authorization','')
                if not re.fullmatch(r'Bearer sk-or-v1-[a-zA-Z0-9_-]{40,160}',auth):return self.reply(401,{'error':'unauthorized'})
                digest=hashlib.sha256(auth[7:].encode()).hexdigest()
                if not hmac.compare_digest(digest,self.server.key_hash):return self.reply(401,{'error':'unauthorized'})
                lengths=self.headers.get_all('Content-Length',[])
                if self.headers.get('Transfer-Encoding') or len(lengths)!=1:return self.reply(411,{'error':'length_required'})
                try:length=int(lengths[0])
                except ValueError:return self.reply(400,{'error':'invalid_length'})
                if not 1<=length<=LIMIT:return self.reply(413,{'error':'request_too_large'})
                raw=self.rfile.read(length)
                if len(raw)!=length:return self.reply(400,{'error':'incomplete_request'})
                try:data=json.loads(raw)
                except ValueError:return self.reply(422,{'error':'invalid_request'})
                if not validate_request(data,self.server.allow_data_use):return self.reply(422,{'error':'unadmitted_request'})
                headers.update(Authorization=auth,**{'Content-Type':'application/json'})
            request=urllib.request.Request('https://openrouter.ai'+self.path,data=raw,headers=headers,method=self.command)
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
            try:
                with opener.open(request,timeout=45) as response:
                    limit=4*1024*1024 if self.command=='GET' else 32768
                    body=response.read(limit+1)
                    if len(body)>limit:return self.reply(502,{'error':'response_too_large'})
                    data=json.loads(body)
                return self.reply(200,data)
            except urllib.error.HTTPError as error:
                status=error.code if error.code in {400,401,402,403,404,413,422,429} else 503
                return self.reply(status,{'error':'provider_rejected'})
            except (OSError,ValueError):return self.reply(503,{'error':'provider_unavailable'})
        except (socket.timeout,OSError):
            self.close_connection=True
        finally:CONCURRENCY.release()

def main():
    host=os.environ['SOLO_RELAY_LISTEN_IP'];peer=os.environ['SOLO_RELAY_ALLOWED_PEER']
    network=ipaddress.ip_network('100.64.0.0/10')
    if ipaddress.ip_address(host) not in network or ipaddress.ip_address(peer) not in network:raise ValueError('Tailscale addresses required')
    credential=pathlib.Path(os.environ['CREDENTIALS_DIRECTORY'])/'openrouter_key_hash'
    key_hash=credential.read_text().strip()
    if not re.fullmatch('[a-f0-9]{64}',key_hash):raise ValueError('Invalid key fingerprint')
    server=ThreadingHTTPServer((host,18089),Handler)
    server.allowed_source=peer;server.key_hash=key_hash
    server.allow_data_use=os.getenv('SOLO_RELAY_ALLOW_PROVIDER_DATA_USE','0')=='1'
    server.serve_forever()

if __name__=='__main__':main()
