"""Portable configuration contains no principals, secrets, memory, object IDs or grants."""
import time
from fastapi import HTTPException
from sqlalchemy import select, insert
from hub.control import table, need, lock, digest
from hub.contracts import AgentSpec
from hub.db import uid
from hub.policy import clean


class AgentIO:
    def __init__(self,control):
        self.control=control
        self.store=control.store

    def published(self,db,p,iid):
        row=db.execute(select(table('agent_versions')).where(
            table('agent_versions').c.id==iid,
            table('agent_versions').c.workspace==p.workspace)).mappings().first()
        if not row:raise HTTPException(404,'agent_not_found')
        return row

    def export(self,p,iid):
        need(p,'hub.manage')
        with self.store.engine.begin() as db:
            row=self.published(db,p,iid)
            self.control.emit(db,p,'agent.exported',iid)
            return {'schema':1,'profile':'local-synthetic','spec':row['spec'],'spec_hash':digest(row['spec'])}

    def import_spec(self,p,data):
        need(p,'hub.manage')
        if set(data)!={'schema','profile','spec','spec_hash'} or type(data['schema']) is not int or data['schema']!=1 or data['profile']!='local-synthetic':
            raise HTTPException(422,'invalid_agent_bundle')
        spec=AgentSpec.model_validate(data['spec']).model_dump()
        clean(spec['name']);clean(spec['instructions'])
        if digest(spec)!=data['spec_hash']:raise HTTPException(422,'invalid_agent_hash')
        return self.control.agent_save(p,spec,None,None)

    def copy(self,p,iid,restore=False):
        need(p,'hub.manage')
        with self.store.engine.begin() as db:
            lock(db)
            row=self.published(db,p,iid)
            spec=dict(row['spec'])
            if not restore:spec['name']=(spec['name'][:65]+' — копия')
            draft=uid()
            db.execute(insert(table('agent_drafts')).values(id=draft,workspace=p.workspace,
                actor=p.actor,agent_key=row['agent_key'] if restore else draft,
                revision=1,spec=spec,test_job=None,created=time.time()))
            self.control.emit(db,p,'agent.restored_draft' if restore else 'agent.cloned',draft)
        return {'id':draft,'revision':1,'state':'draft','test_required':True,'published':False}

    def markdown(self,p,data):
        need(p,'hub.manage')
        if set(data)!={'name','markdown','kind'} or not isinstance(data['markdown'],str):
            raise HTTPException(422,'invalid_agent_markdown')
        spec=AgentSpec(name=data['name'],kind=data['kind'],instructions=data['markdown']).model_dump()
        return self.control.agent_save(p,spec,None,None)
