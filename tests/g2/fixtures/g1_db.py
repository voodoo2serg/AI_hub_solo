# Frozen DB module from G1 PR75, source beb518ba4b3753cca985a6ed20fbbde1a192b32d. Test fixture only.
import time,uuid
from sqlalchemy import (create_engine,MetaData,Table,Column,String,Integer,Text,Float,ForeignKey,UniqueConstraint,select,insert)

SCHEMA_VERSION='g1_0001'
def uid():return str(uuid.uuid4())
meta=MetaData()
versions=Table('hub_schema_versions',meta,Column('version',String(40),primary_key=True))
conversations=Table('hub_conversations',meta,Column('id',String(36),primary_key=True),Column('workspace',String(100),nullable=False,index=True),Column('actor',String(150),nullable=False),Column('scope',String(150),nullable=False),Column('version',Integer,nullable=False,default=0),Column('created',Float,nullable=False))
messages=Table('hub_messages',meta,Column('id',String(36),primary_key=True),Column('conversation_id',ForeignKey('hub_conversations.id'),nullable=False),Column('seq',Integer,nullable=False),Column('role',String(20),nullable=False),Column('content',Text,nullable=False),Column('created',Float,nullable=False),UniqueConstraint('conversation_id','seq'))
jobs=Table('hub_jobs',meta,Column('id',String(36),primary_key=True),Column('kind',String(40),nullable=False,default='chat'),Column('conversation_id',ForeignKey('hub_conversations.id'),nullable=False,index=True),Column('request_key',String(100),nullable=False),Column('request_hash',String(64),nullable=False),Column('state',String(30),nullable=False,index=True),Column('user_seq',Integer,nullable=False),Column('model',String(100),nullable=False),Column('model_digest',String(100),nullable=False),Column('profile',String(40),nullable=False),Column('grant_until',Float,nullable=False),Column('lease_until',Float,nullable=False,default=0),Column('worker',String(36)),Column('error',String(80)),Column('usage',Text),Column('reserved_minor',Integer,nullable=False,default=0),Column('spent_minor',Integer,nullable=False,default=0),Column('created',Float,nullable=False),UniqueConstraint('conversation_id','request_key'))
events=Table('hub_job_events',meta,Column('id',String(36),primary_key=True),Column('job_id',ForeignKey('hub_jobs.id'),nullable=False,index=True),Column('state',String(30),nullable=False),Column('created',Float,nullable=False))
nonces=Table('hub_bridge_nonces',meta,Column('nonce',String(80),primary_key=True),Column('host',String(20),nullable=False),Column('created',Float,nullable=False))
audit=Table('hub_audit',meta,Column('id',String(36),primary_key=True),Column('workspace',String(100)),Column('actor',String(150)),Column('kind',String(80),nullable=False),Column('reference',String(100)),Column('created',Float,nullable=False))
slot=Table('hub_runtime_slot',meta,Column('id',Integer,primary_key=True),Column('owner',String(36)),Column('until',Float,nullable=False,default=0))

class Store:
    def __init__(self,url):
        self.engine=create_engine(url,**({'connect_args':{'check_same_thread':False,'timeout':10}} if url.startswith('sqlite:') else {'pool_pre_ping':True}))
        if url.startswith('sqlite:'):
            from sqlalchemy import event
            @event.listens_for(self.engine,'connect')
            def sqlite_fk(dbapi,record):dbapi.execute('PRAGMA foreign_keys=ON')
    def migrate(self):
        from sqlalchemy import inspect,text
        if inspect(self.engine).has_table(versions.name):self.ready()
        meta.create_all(self.engine)
        with self.engine.begin() as db:
            if not db.scalar(select(versions.c.version)):db.execute(insert(versions).values(version=SCHEMA_VERSION))
            if db.scalar(select(slot.c.id).where(slot.c.id==1)) is None:db.execute(insert(slot).values(id=1,until=0))
            if self.engine.dialect.name=='postgresql':
                db.execute(text('GRANT USAGE ON SCHEMA public TO hub_runtime'))
                db.execute(text('GRANT SELECT ON ALL TABLES IN SCHEMA public TO hub_runtime'))
                db.execute(text('GRANT INSERT, UPDATE ON hub_conversations, hub_jobs TO hub_runtime'))
                db.execute(text('GRANT INSERT ON hub_messages, hub_job_events, hub_audit, hub_bridge_nonces TO hub_runtime'))
                db.execute(text('GRANT UPDATE ON hub_runtime_slot TO hub_runtime'))
        self.ready()
    def ready(self):
        with self.engine.connect() as db:
            if set(db.scalars(select(versions.c.version)))!={SCHEMA_VERSION}:raise RuntimeError('Migration required')
    def log(self,db,kind,principal=None,reference=None):
        db.execute(insert(audit).values(id=uid(),workspace=principal.workspace if principal else None,actor=principal.actor if principal else None,kind=kind,reference=reference,created=time.time()))
