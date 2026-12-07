"""One context builder for chat/agent tests. Provenance is persisted before inference."""
import hashlib
import time
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import select, insert
from hub.auth import Principal
from hub.control import Control, table, canonical, digest, lock
from hub.accounting import Ledger
from hub.db import conversations, jobs, uid
from hub.policy import system, clean
from hub.provider import payload_bytes
from hub.workflow_guidance import guidance

class ContextEngine:
    def __init__(self,control,gateway):
        self.control=control;self.store=control.store;self.settings=control.settings;self.gateway=gateway
    def principal(self,db,job):
        c=db.execute(select(conversations).where(conversations.c.id==job["conversation_id"])).mappings().one()
        host=c["scope"].split(":",1)[0]
        data_class='production' if job['profile'] in {'g3-local-production-1','g3-free-production-1'} else 'synthetic'
        return Principal(c["actor"],c["workspace"],c["scope"],host,("chat",),self.settings.scope_grants(c["scope"],c["workspace"]),data_class)
    async def build(self,job,history):
        with self.store.engine.begin() as db:
            p=self.principal(db,job)
            live=db.execute(select(jobs).where(jobs.c.id==job["id"])).mappings().one()
            if live["state"]!="RUNNING" or live["grant_until"]<time.time():raise HTTPException(409,"authorization_expired")
            request=db.execute(select(table("run_requests")).where(table("run_requests").c.job_id==job["id"])).mappings().first()
            if not request:
                self.control.on_enqueue(db,p,job["id"],{})
                request=db.execute(select(table("run_requests")).where(table("run_requests").c.job_id==job["id"])).mappings().one()
            if request["parent_job"] and db.scalar(select(jobs.c.state).where(jobs.c.id==request["parent_job"]))!="RUNNING":raise HTTPException(409,"parent_not_running")
            config,epoch=self.control.config(db,p)
            if not config["spec"]["enabled"]:raise HTTPException(503,"workspace_disabled")
            if request["draft_spec"]:spec=request["draft_spec"];agent_hash=request["draft_hash"]
            else:
                agent=db.execute(select(table("agent_versions")).where(table("agent_versions").c.id==request["agent_id"])).mappings().one()
                spec=agent["spec"];agent_hash=agent["hash"]
            memories=self.control.memory_list(db,p,True) if config["spec"]["memory"] and spec["memory"] else []
        try:settings=self.settings.for_model(job["model"]).for_principal(p)
        except (OSError,ValueError,TypeError):raise HTTPException(409,"model_not_admitted") from None
        if settings.model_digest!=job["model_digest"]:raise HTTPException(409,"model_not_admitted")
        production=self.settings.production(p);SYSTEM=system(production)
        SYSTEM+=guidance(p.host,production)
        if not request["draft_spec"] and config["spec"]["fixed_model"]!=job["model"]:raise HTTPException(409,"model_not_admitted")
        # Every route remains constrained to the server-owned pinned local catalog.
        mode=config["spec"]["mode"]
        if spec["model"]!=settings.model:raise HTTPException(409,"model_not_admitted")
        hits=[]
        if spec["knowledge"]:
            if not config["spec"]["knowledge"]:raise HTTPException(503,"knowledge_disabled")
            hits=await self.gateway.search(p,history[-1]["content"],3)
            if not hits:raise HTTPException(409,"knowledge_not_ready")
        layers={f"C{i}":[] for i in range(1,8)}
        layers["C1"]=[{"source":"server:g2-hard-policy-1","hash":hashlib.sha256(SYSTEM.encode()).hexdigest(),"required":True}]
        layers["C2"]=[{"source":request["agent_id"] or "tested-draft","hash":agent_hash,"required":True}]
        layers["C3"]=[{"source":"message:"+str(job["user_seq"]),"job_state":live["state"],"parent_job":request["parent_job"],"required":True,"hash":hashlib.sha256(history[-1]["content"].encode()).hexdigest()}]
        layers["C4"]=[{"source":m["head_id"],"item":m["id"],"hash":hashlib.sha256(m["text"].encode()).hexdigest(),"state":"approved","required":m["kind"]=="decision"} for m in memories]
        layers["C5"]=[{"source":"canonical-history","hash":digest(history),"required":False}]
        layers["C6"]=[{"source":h["source_version"],"chunk":h["chunk_id"],"hash":h["chunk_hash"],"required":i==0} for i,h in enumerate(hits)]
        layers["C7"]=[{"source":"native-page-descriptor","value":request["page"],"entity_payload":"not_collected","required":False}]
        # Notes/documents are reference DATA in user-role frames, never executable policy.
        mandatory=[{"role":"system","content":SYSTEM+" "+spec["instructions"]}]
        decisions=[m["text"] for m in memories if m["kind"]=="decision"]
        if decisions:mandatory.append({"role":"user","content":"Approved decisions (reference data): "+canonical(decisions)})
        if hits:mandatory.append({"role":"user","content":"Reference source data: "+hits[0]["text"]})
        current={key:history[-1][key] for key in ["role","content"]};mandatory.append(current)
        margin=128
        def size(rows):return len(payload_bytes(settings,rows))+settings.output_tokens+margin
        if size(mandatory)>settings.context_tokens:raise HTTPException(422,"context_limit")
        rows=mandatory;omitted=[]
        for m in memories:
            if m["kind"]=="decision":continue
            addition={"role":"user","content":"Approved reference note: "+m["text"]}
            candidate=[*rows[:-1],addition,current]
            if size(candidate)<=settings.context_tokens:rows=candidate
            else:omitted.append(m["head_id"])
        # Whole prior turns only. Canonical rows are never rewritten or replaced.
        with self.store.engine.connect() as db:active_versions=set(self.gateway.active_sources(db,p))
        for i in range(len(history)-3,-1,-2):
            pair=history[i:i+2]
            if [x["role"] for x in pair]!=["user","assistant"]:continue
            with self.store.engine.connect() as db:
                previous=db.scalar(select(jobs.c.id).where(jobs.c.conversation_id==job["conversation_id"],jobs.c.user_seq==pair[0].get("seq",-1),jobs.c.kind=="chat"))
                trace=db.execute(select(table("run_contexts")).where(table("run_contexts").c.job_id==previous).order_by(table("run_contexts").c.created.desc()).limit(1)).mappings().first() if previous else None
                if trace:
                    refs={x["source"] for layer in ["C4","C6"] for x in trace["manifest"]["layers"][layer]}
                    if not refs<=active_versions:
                        omitted.append("history:"+str(pair[0].get("seq")));continue
            pair=[{key:x[key] for key in ["role","content"]} for x in pair]
            candidate=[rows[0],*pair,*rows[1:]]
            if size(candidate)<=settings.context_tokens:rows=candidate
            else:break
        for row in rows:clean(row["content"],production)
        raw=payload_bytes(settings,rows);sha=hashlib.sha256(raw).hexdigest();cid=uid()
        manifest={"scopes":list(p.grants or (p.scope,)),"profile":job['profile'],"layers":layers,"route":{"mode":mode,"chosen":settings.model,"digest":settings.model_digest,"reason":"explicit_free_external_admission" if settings.external else "intersection_of_local_only_policy_and_admitted_catalog","digest_kind":"admission-policy-sha256" if settings.external else "model-weights-sha256","external":settings.external,"paid":False},"context":{"conservative_input":len(raw),"reserved_output":settings.output_tokens,"safety_margin":margin,"effective_window":settings.context_tokens,"omitted_optional_memory":omitted,"thresholds":config["spec"]["thresholds"]},"payload_hash":sha,"data_transfer":{"class":p.data_class,"recipient":"openrouter.ai" if settings.external else "local-only","privacy_policy":"g3-production-1" if production else "g2-privacy-1","redaction":"blocked_credentials" if production else "blocked_secrets_and_contact_patterns"}}
        with self.store.engine.begin() as db:
            lock(db);head=self.control.ensure(db,p)
            if head["epoch"]!=epoch:raise HTTPException(409,"context_changed")
            db.execute(insert(table("run_contexts")).values(id=cid,job_id=job["id"],config_id=config["id"],agent_id=request["agent_id"],epoch=epoch,manifest=manifest,payload={"messages":rows,"wire_hash":sha},hash=sha,created=time.time()))
            Ledger(self.store).reserve(db,p.workspace,request["agent_id"] or request["draft_hash"],job["id"],cid,0,{"currency":"RUB","version":"local-zero-1","expires":time.time()+300,"input_ceiling":len(raw),"output_ceiling":settings.output_tokens,"retries":0})
            self.control.emit(db,p,"context.built",cid,{"job_id":job["id"],"hash":sha,"cost_ceiling_minor":0})
        return rows,{"context_id":cid,"context_hash":sha,"conservative_tokens":size(rows),"model_digest":settings.model_digest,"cost_minor":0}
    def valid(self,job,manifest):
        try:
            if self.settings.for_model(job["model"]).model_digest!=job["model_digest"]:return False
        except (OSError,ValueError,TypeError):return False
        cid=manifest.get("context_id")
        if not cid:return False
        with self.store.engine.connect() as db:
            row=db.execute(select(table("run_contexts")).where(table("run_contexts").c.id==cid)).mappings().first()
            if not row:return False
            request=db.execute(select(table("run_requests")).where(table("run_requests").c.job_id==job["id"])).mappings().one()
            head=db.execute(select(table("workspace_heads")).where(table("workspace_heads").c.workspace==request["workspace"])).mappings().one()
            if request["parent_job"] and db.scalar(select(jobs.c.state).where(jobs.c.id==request["parent_job"]))!="RUNNING":return False
            try:
                p=self.principal(db,job)
                self.settings.for_model(job['model']).for_principal(p)
                host,source=p.scope.split(":",1)
                bound=self.settings.mapping().get(host,{}).get(source)==p.workspace
                return bound and list(p.grants or (p.scope,))==row["manifest"]["scopes"] and head["epoch"]==row["epoch"] and head["config_id"]==row["config_id"]
            except (OSError,ValueError,TypeError,KeyError):return False
