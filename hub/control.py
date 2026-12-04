"""Canonical versioned workspace state. RAGA projections never authorize memory."""
from dataclasses import replace
import hashlib
import json
import time
from fastapi import HTTPException
from sqlalchemy import select, insert, update, func
from hub.db import meta, slot, conversations, messages, jobs, uid
from hub.contracts import WorkspaceSpec, AgentSpec, MemoryProposal, DEFAULT_AGENT
from hub.policy import clean

def table(name): return meta.tables["hub_"+name]
def canonical(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def digest(value): return hashlib.sha256(canonical(value).encode()).hexdigest()
def need(p,cap):
    if cap not in getattr(p,"caps",("chat",)):raise HTTPException(403,"capability_required")
def lock(db):
    db.execute(update(slot).where(slot.c.id==1).values(until=slot.c.until))

class Control:
    def __init__(self,store,settings):
        self.store=store;self.settings=settings
    def emit(self,db,p,kind,subject,data=None):
        eid=uid();now=time.time()
        envelope={"event_id":eid,"type":kind,"version":1,"time":now,"source":"solo-ai-hub","actor":p.actor,"workspace":p.workspace,"subject":subject,"correlation_id":(data or {}).get("job_id",subject),"job_id":(data or {}).get("job_id",subject if kind.startswith(("generation.","job.")) else None),"data":data or {}}
        db.execute(insert(table("outbox")).values(id=eid,workspace=p.workspace,type=kind,subject=subject,envelope=envelope,created=now))
        self.store.log(db,kind,p,subject)
        return eid
    def ensure(self,db,p):
        row=db.execute(select(table("workspace_heads")).where(table("workspace_heads").c.workspace==p.workspace)).mappings().first()
        if row:return row
        lock(db)
        row=db.execute(select(table("workspace_heads")).where(table("workspace_heads").c.workspace==p.workspace)).mappings().first()
        if row:return row
        cid=uid()
        db.execute(insert(table("config_versions")).values(id=cid,workspace=p.workspace,revision=1,actor=p.actor,spec=WorkspaceSpec(fixed_model=self.settings.model).model_dump(),created=time.time()))
        db.execute(insert(table("workspace_heads")).values(workspace=p.workspace,config_id=cid,epoch=1))
        db.execute(insert(table("agent_versions")).values(id=uid(),workspace=p.workspace,agent_key="default",revision=1,spec={**DEFAULT_AGENT,"model":self.settings.model},hash=digest({**DEFAULT_AGENT,"model":self.settings.model}),actor=p.actor,created=time.time()))
        self.emit(db,p,"workspace.initialized",cid)
        return {"workspace":p.workspace,"config_id":cid,"epoch":1}
    def config(self,db,p):
        head=self.ensure(db,p)
        row=db.execute(select(table("config_versions")).where(table("config_versions").c.id==head["config_id"])).mappings().one()
        return dict(row),head["epoch"]
    def bump(self,db,p):
        self.ensure(db,p)
        db.execute(update(table("workspace_heads")).where(table("workspace_heads").c.workspace==p.workspace).values(epoch=table("workspace_heads").c.epoch+1))
    def settings_save(self,p,data,expected):
        need(p,"hub.manage");spec=WorkspaceSpec.model_validate(data).model_dump()
        with self.store.engine.begin() as db:
            lock(db);old,_=self.config(db,p)
            if spec.get("default_agent_id") and not db.scalar(select(table("agent_versions").c.id).where(table("agent_versions").c.id==spec["default_agent_id"],table("agent_versions").c.workspace==p.workspace)):raise HTTPException(404,"agent_not_found")
            if old["revision"]!=expected:raise HTTPException(409,"version_conflict")
            try:self.settings.for_model(spec["fixed_model"])
            except (OSError,ValueError,TypeError):raise HTTPException(409,"model_not_admitted") from None
            if old["spec"]["fixed_model"]!=spec["fixed_model"]:
                versions=table("agent_versions")
                # Model changes retain the selected assistant's published rules.
                source=select(versions).where(versions.c.workspace==p.workspace)
                if old['spec'].get('default_agent_id'):source=source.where(versions.c.id==old['spec']['default_agent_id'])
                else:source=source.where(versions.c.agent_key=='default').order_by(versions.c.revision.desc())
                previous=db.execute(source).mappings().first()
                rev=(db.scalar(select(func.max(versions.c.revision)).where(versions.c.workspace==p.workspace,versions.c.agent_key=="default")) or 0)+1
                agent_spec=AgentSpec.model_validate({**(previous['spec'] if previous else DEFAULT_AGENT),"model":spec["fixed_model"]}).model_dump();aid=uid()
                db.execute(insert(versions).values(id=aid,workspace=p.workspace,agent_key="default",revision=rev,spec=agent_spec,hash=digest(agent_spec),actor=p.actor,created=time.time()))
                spec["default_agent_id"]=aid
                self.emit(db,p,"model.selected",aid,{"model":spec["fixed_model"],"source_agent_id":previous['id'] if previous else None})
            vid=uid();db.execute(insert(table("config_versions")).values(id=vid,workspace=p.workspace,revision=expected+1,actor=p.actor,spec=spec,created=time.time()))
            db.execute(update(table("workspace_heads")).where(table("workspace_heads").c.workspace==p.workspace).values(config_id=vid,epoch=table("workspace_heads").c.epoch+1))
            self.emit(db,p,"settings.published",vid)
        return {"revision":expected+1}
    def source_valid(self,db,p,source):
        if source["kind"]=="manual":return
        if source["kind"]=="message":
            c=db.execute(select(conversations).where(conversations.c.id==source.get("conversation_id"),conversations.c.workspace==p.workspace,conversations.c.actor==p.actor,conversations.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
            if not c or not db.scalar(select(messages.c.id).where(messages.c.conversation_id==c["id"],messages.c.seq==source.get("seq"))):raise HTTPException(404,"source_not_found")
        elif source["kind"]=="knowledge":
            v=table("knowledge_versions");i=table("knowledge_items")
            if not db.scalar(select(v.c.id).join(i,i.c.head_id==v.c.id).where(v.c.id==source.get("version_id"),i.c.workspace==p.workspace,i.c.scope.in_(p.grants or (p.scope,)),i.c.state=="ACTIVE")):raise HTTPException(409,"source_revoked")
    def memory_list(self,db,p,approved_only=False):
        items=table("memory_items");vers=table("memory_versions")
        rows=db.execute(select(items,vers.c.kind,vers.c.state,vers.c.text,vers.c.source,vers.c.created).join(vers,vers.c.id==items.c.head_id).where(items.c.workspace==p.workspace,items.c.scope.in_(p.grants or (p.scope,)))).mappings()
        out=[]
        for r in rows:
            if r["visibility"]=="personal" and r["owner"]!=p.actor:continue
            if r["state"]!="approved" and r["owner"]!=p.actor and "memory.review" not in p.caps:continue
            if approved_only and r["state"]!="approved":continue
            try:self.source_valid(db,p if r["source"]["kind"]!="message" else replace(p,actor=r["owner"]),r["source"])
            except HTTPException:
                if approved_only:continue
            out.append(dict(r))
        return out
    def memory_propose(self,p,data):
        need(p,"memory.write");body=MemoryProposal.model_validate(data)
        if not self.settings.production(p) and not body.synthetic_confirmed:raise HTTPException(422,"synthetic_confirmation_required")
        clean(body.text,self.settings.production(p))
        with self.store.engine.begin() as db:
            lock(db);self.ensure(db,p);self.source_valid(db,p,body.source.model_dump())
            iid=uid();vid=uid()
            db.execute(insert(table("memory_items")).values(id=iid,workspace=p.workspace,scope=p.scope,owner=p.actor,visibility=body.visibility,head_id=None,revision=1))
            db.execute(insert(table("memory_versions")).values(id=vid,item_id=iid,revision=1,kind=body.kind,state="candidate",text=body.text,source=body.source.model_dump(),actor=p.actor,created=time.time()))
            db.execute(update(table("memory_items")).where(table("memory_items").c.id==iid).values(head_id=vid))
            self.emit(db,p,"memory.proposed",iid,{"version":vid})
        return {"id":iid,"revision":1,"state":"candidate"}
    def memory_transition(self,p,iid,action,expected,data):
        need(p,"memory.write")
        allowed={"review":{"candidate"},"approve":{"review"},"reject":{"candidate","review"},"supersede":{"approved"},"revoke":{"approved","review","candidate"}}
        target={"review":"review","approve":"approved","reject":"rejected","supersede":"review","revoke":"revoked"}[action]
        with self.store.engine.begin() as db:
            lock(db);items=table("memory_items");vers=table("memory_versions")
            item=db.execute(select(items).where(items.c.id==iid,items.c.workspace==p.workspace,items.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
            if not item or (item["visibility"]=="personal" and item["owner"]!=p.actor):raise HTTPException(404,"memory_not_found")
            if item["visibility"]=="workspace":need(p,"memory.review")
            if item["revision"]!=expected:raise HTTPException(409,"version_conflict")
            old=db.execute(select(vers).where(vers.c.id==item["head_id"])).mappings().one()
            if old["state"] not in allowed[action]:raise HTTPException(409,"invalid_transition")
            text=data.get("text",old["text"]);clean(text,self.settings.production(p))
            if len(text)>500:raise HTTPException(422,"memory_limit")
            if set(data)-{"text"}:raise HTTPException(422,"invalid_request")
            if action!="supersede" and text!=old["text"]:raise HTTPException(409,"use_supersede")
            if target=="approved":self.source_valid(db,replace(p,actor=item["owner"]),old["source"])
            vid=uid();rev=expected+1
            db.execute(insert(vers).values(id=vid,item_id=iid,revision=rev,kind=old["kind"],state=target,text=text,source=old["source"],actor=p.actor,created=time.time()))
            db.execute(update(items).where(items.c.id==iid).values(head_id=vid,revision=rev))
            self.bump(db,p);self.emit(db,p,"memory."+target,iid,{"version":vid,"previous":old["id"]})
        return {"id":iid,"revision":rev,"state":target,"executable_rule":False}
    def agent_save(self,p,data,iid,expected):
        need(p,"hub.manage");spec=AgentSpec.model_validate(data).model_dump();clean(spec["instructions"],self.settings.production(p));clean(spec["name"],self.settings.production(p))
        with self.store.engine.begin() as db:
            lock(db);self.ensure(db,p);drafts=table("agent_drafts")
            if iid:
                old=db.execute(select(drafts).where(drafts.c.id==iid,drafts.c.workspace==p.workspace,drafts.c.actor==p.actor)).mappings().first()
                if not old:raise HTTPException(404,"agent_not_found")
                if old["revision"]!=expected:raise HTTPException(409,"version_conflict")
                rev=expected+1
                db.execute(update(drafts).where(drafts.c.id==iid).values(revision=rev,spec=spec,test_job=None))
            else:
                iid=uid();rev=1
                db.execute(insert(drafts).values(id=iid,workspace=p.workspace,actor=p.actor,agent_key=iid,revision=rev,spec=spec,created=time.time()))
            self.emit(db,p,"agent.draft_saved",iid)
        return {"id":iid,"revision":rev}
    def agent_publish(self,p,iid,expected):
        need(p,"hub.manage")
        with self.store.engine.begin() as db:
            lock(db);d=table("agent_drafts")
            row=db.execute(select(d).where(d.c.id==iid,d.c.workspace==p.workspace,d.c.actor==p.actor)).mappings().first()
            if not row:raise HTTPException(404,"agent_not_found")
            if row["revision"]!=expected:raise HTTPException(409,"version_conflict")
            test=db.execute(select(table("run_requests")).join(jobs,jobs.c.id==table("run_requests").c.job_id).where(table("run_requests").c.job_id==row["test_job"],jobs.c.state=="COMPLETED")).mappings().first()
            if not test or test["draft_hash"]!=digest(row["spec"]):raise HTTPException(409,"agent_test_required")
            versions=table("agent_versions")
            prior=db.execute(select(versions).where(versions.c.workspace==p.workspace,versions.c.test_job==row["test_job"])).mappings().first()
            if prior:return {"id":prior["id"],"revision":prior["revision"],"duplicate":True}
            rev=(db.scalar(select(func.max(versions.c.revision)).where(versions.c.workspace==p.workspace,versions.c.agent_key==row["agent_key"])) or 0)+1;vid=uid()
            db.execute(insert(versions).values(id=vid,workspace=p.workspace,agent_key=row["agent_key"],revision=rev,spec=row["spec"],hash=digest(row["spec"]),actor=p.actor,test_job=row["test_job"],created=time.time()))
            self.bump(db,p);self.emit(db,p,"agent.published",vid)
        return {"id":vid,"revision":rev}
    def on_enqueue(self,db,p,jid,options):
        self.ensure(db,p);options=options or {};config,_=self.config(db,p);agent_id=options.get("agent_id") or config["spec"].get("default_agent_id");draft=options.get("draft_id")
        if draft:
            need(p,"hub.manage")
            row=db.execute(select(table("agent_drafts")).where(table("agent_drafts").c.id==draft,table("agent_drafts").c.workspace==p.workspace,table("agent_drafts").c.actor==p.actor)).mappings().first()
            if not row:raise HTTPException(404,"agent_not_found")
            spec=row["spec"];draft_hash=digest(spec)
            db.execute(update(table("agent_drafts")).where(table("agent_drafts").c.id==draft).values(test_job=jid))
        else:
            q=select(table("agent_versions")).where(table("agent_versions").c.workspace==p.workspace)
            if agent_id:q=q.where(table("agent_versions").c.id==agent_id)
            else:q=q.where(table("agent_versions").c.agent_key=="default").order_by(table("agent_versions").c.revision.desc())
            row=db.execute(q).mappings().first()
            if not row:raise HTTPException(404,"agent_not_found")
            agent_id=row["id"];spec=None;draft_hash=None
        parent=options.get("parent_job")
        if parent:
            owner=db.execute(select(jobs.c.state,conversations.c.workspace,conversations.c.actor).join(conversations).where(jobs.c.id==parent,jobs.c.kind.in_(["workflow","builder"]))).mappings().first()
            if not owner or owner["state"]!="RUNNING" or owner["workspace"]!=p.workspace or owner["actor"]!=p.actor:raise HTTPException(409,"parent_not_running")
        page=options.get("page") or {}
        if set(page)-{"service","page","locale","app_version"} or page.get("service",p.host)!=p.host or any(not isinstance(v,str) or len(v)>100 for v in page.values()):raise HTTPException(422,"invalid_page_context")
        db.execute(insert(table("run_requests")).values(job_id=jid,actor=p.actor,workspace=p.workspace,agent_id=agent_id,draft_spec=spec,draft_hash=draft_hash,purpose="agent_test" if draft else "chat",parent_job=parent,page=page))

    def route(self,db,p,options=None):
        config,_=self.config(db,p);name=config["spec"]["fixed_model"]
        draft=(options or {}).get("draft_id")
        if draft:
            need(p,"hub.manage")
            row=db.execute(select(table("agent_drafts")).where(table("agent_drafts").c.id==draft,table("agent_drafts").c.workspace==p.workspace,table("agent_drafts").c.actor==p.actor)).mappings().first()
            if not row:raise HTTPException(404,"agent_not_found")
            name=row["spec"]["model"]
        try:
            route=self.settings.for_model(name).for_principal(p)
            if route.external and db.scalar(select(jobs.c.id).where(jobs.c.error=="provider_cost_unverified").limit(1)):raise HTTPException(503,"external_cost_check_required")
            if route.external and (options or {}).get("expected_model") not in {None,route.model}:raise HTTPException(409,"model_selection_changed")
            if route.external and ((options or {}).get("expected_model")!=route.model or (not self.settings.production(p) and (options or {}).get("external_confirmed") is not True)):raise HTTPException(422,"external_confirmation_required")
            return route
        except (OSError,ValueError,TypeError):raise HTTPException(409,"model_not_admitted") from None
