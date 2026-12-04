"""Text previews use the original Runtime, history, memory and budget ledger."""
import time
import uuid
import re
from fastapi import HTTPException
from sqlalchemy import insert, select
from hub.control import digest, table, need
from hub.db import jobs, messages
from hub.policy import clean, context

OPERATIONS = {'create': 'Напиши', 'rewrite': 'Перефразируй', 'shorten': 'Сократи',
              'expand': 'Дополни', 'tone': 'Измени тон'}
TONES = {'neutral': 'нейтрально', 'warm': 'доброжелательно', 'formal': 'официально'}


class Authoring:
    def __init__(self, runtime):
        self.runtime = runtime
        self.store = runtime.store

    def create(self, p, data):
        need(p, 'chat')
        if set(data) != {'operation','tone','text','document_revision','request_key','synthetic_confirmed'}:
            raise HTTPException(422, 'invalid_writer_request')
        operation, tone, text = data['operation'], data['tone'], data['text']
        if (not isinstance(operation,str) or not isinstance(tone,str)
                or operation not in OPERATIONS or tone not in TONES or not isinstance(text, str)
                or not 1 <= len(text) <= 1200 or data['synthetic_confirmed'] is not True
                or not isinstance(data['document_revision'], str)
                or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',data['document_revision'])):
            raise HTTPException(422, 'invalid_writer_request')
        clean(text)
        try:
            key = str(uuid.UUID(data['request_key']))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(422, 'invalid_request_key') from None
        spec = {k:v for k,v in data.items() if k != 'request_key'}
        sha = digest(spec)
        prompt = OPERATIONS[operation] + ' ' + TONES[tone] + '. Сохрани переменные. Без новых цен.\n' + text
        context([{'role':'user','content':prompt}], self.runtime.settings)
        cid = str(uuid.uuid5(uuid.NAMESPACE_URL, 'solo-hub-writer:' + digest(
            [p.workspace, p.actor, p.scope, key])))

        def record(db, jid):
            t = table('authoring_requests')
            old = db.execute(select(t).where(t.c.job_id == jid)).mappings().first()
            if old:
                if old['hash'] != sha:
                    raise HTTPException(409, 'idempotency_conflict')
                return
            db.execute(insert(t).values(job_id=jid, workspace=p.workspace, scope=p.scope,
                actor=p.actor, spec=spec, hash=sha, created=time.time()))
            self.runtime.control.emit(db,p,'writer.preview_requested',jid)
        result = self.runtime.enqueue(cid,p,prompt,'writer-'+key,0,new=True,record=record)
        return {**result, 'conversation_id':cid, 'document_revision':data['document_revision']}

    def get(self, p, jid):
        need(p, 'chat')
        with self.store.engine.connect() as db:
            t = table('authoring_requests')
            request = db.execute(select(t).where(t.c.job_id == jid,
                t.c.workspace == p.workspace, t.c.actor == p.actor,
                t.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
            if not request:
                raise HTTPException(404,'writer_not_found')
            job = db.execute(select(jobs).where(jobs.c.id == jid)).mappings().one()
            cid = job['conversation_id']
        # Fresh native authentication renews only the caller's generation grant.
        self.runtime.history(cid,p)
        with self.store.engine.connect() as db:
            job = db.execute(select(jobs).where(jobs.c.id == jid)).mappings().one()
            answer = db.scalar(select(messages.c.content).where(
                messages.c.conversation_id == cid, messages.c.seq == job['user_seq']+1,
                messages.c.role == 'assistant')) if job['state']=='COMPLETED' else None
        return {'job_id':jid,'conversation_id':cid,'state':job['state'],
                'error':job['error'],'text':answer,
                'document_revision':request['spec']['document_revision'],
                'publication':False,'sending':False}
