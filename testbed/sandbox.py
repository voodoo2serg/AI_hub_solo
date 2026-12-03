"""Deliberately offline transport and a separate temporary SQLite fixture DB.

No SMTP, HTTP, Telegram or payment SDK is implemented here. Real test-provider
delivery is a separate AIH-069 gate, never inferred from these fixture receipts.
"""
import json, pathlib, sqlite3, tempfile
from dataclasses import dataclass

CHANNELS={'email','telegram','payment','lms'}

@dataclass(frozen=True)
class SandboxConfig:
    endpoint: str='fixture://offline'
    provider_mode: str='fixture'
    database: str='temporary-sqlite'
    credentials: tuple=()

    def validate(self):
        if self.endpoint!='fixture://offline' or self.provider_mode!='fixture':
            raise ValueError('Live and external transports are forbidden in G0')
        if self.database!='temporary-sqlite' or self.credentials:
            raise ValueError('Only a fresh fixture database and no credentials are accepted')

class Sandbox:
    def __init__(self,config=None):
        self.config=config or SandboxConfig();self.config.validate()
        self._tmp=tempfile.TemporaryDirectory(prefix='solo-aihub-g0-')
        self.path=pathlib.Path(self._tmp.name)/'fixture.sqlite'
        self.db=sqlite3.connect(self.path)
        self.db.execute('CREATE TABLE receipts(event_id TEXT PRIMARY KEY,channel TEXT NOT NULL,payload TEXT NOT NULL)')

    def record(self,event_id,channel,target,payload):
        if not isinstance(event_id,str) or not event_id or len(event_id)>120:raise ValueError('Invalid event id')
        if channel not in CHANNELS:raise ValueError('Unregistered channel')
        allowed={'email':'recipient@example.test','telegram':'fixture-chat-001','payment':'fixture-shop-001','lms':'fixture-course-001'}
        if target!=allowed[channel]:raise ValueError('Recipient is outside the fixture allowlist')
        encoded=json.dumps({'target':target,'payload':payload},sort_keys=True,ensure_ascii=False)
        old=self.db.execute('SELECT channel,payload FROM receipts WHERE event_id=?',(event_id,)).fetchone()
        if old:
            if old!=(channel,encoded):raise ValueError('Idempotency key reused with changed request')
            return {'event_id':event_id,'fixture':True,'duplicate':True,'delivered':False}
        with self.db:self.db.execute('INSERT INTO receipts VALUES(?,?,?)',(event_id,channel,encoded))
        return {'event_id':event_id,'fixture':True,'duplicate':False,'delivered':False}

    def close(self):
        self.db.close();self._tmp.cleanup()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
