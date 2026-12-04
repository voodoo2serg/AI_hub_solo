"""Durable read-only DAG. All model steps delegate to the SAME chat runtime."""
import hashlib
import time
from fastapi import HTTPException
from sqlalchemy import select, insert, update, func
from hub.db import conversations, jobs, events, messages, uid
from hub.control import table, need, lock, digest
from hub.auth import Principal

TRANSITIONS={
 "CREATED":{"PLANNING","CANCELLED"},"PLANNING":{"VALIDATING","FAILED","CANCELLED"},
 "VALIDATING":{"SIMULATING","BLOCKED","FAILED","CANCELLED"},"SIMULATING":{"APPROVAL","RUNNING","BLOCKED","FAILED","CANCELLED"},
 "APPROVAL":{"RUNNING","CANCELLED"},"RUNNING":{"VERIFYING","BLOCKED","PARTIAL","FAILED","CANCELLED"},
 "VERIFYING":{"COMPLETED","PARTIAL","FAILED","CANCELLED"},"BLOCKED":{"VALIDATING","CANCELLED"},
 "PARTIAL":{"ROLLING_BACK","CANCELLED"},"FAILED":{"ROLLING_BACK","CANCELLED"},
 "ROLLING_BACK":{"ROLLED_BACK","FAILED"},"ROLLED_BACK":set(),"COMPLETED":set(),"CANCELLED":set()
}
OPERATIONS={"agent.invoke","knowledge.search","human.review"}

class JobEngine:
    def __init__(self,runtime):self.runtime=runtime;self.control=runtime.control;self.store=runtime.store
    def owned(self,db,p,jid):
        row=db.execute(select(jobs,conversations.c.actor,conversations.c.workspace,conversations.c.scope).join(conversations).where(jobs.c.id==jid,jobs.c.kind=="workflow",conversations.c.workspace==p.workspace,conversations.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
        if not row or (row["actor"]!=p.actor and "hub.manage" not in p.caps):raise HTTPException(404,"job_not_found")
        return row
    def transition(self,db,p,row,state):
        if state not in TRANSITIONS.get(row["state"],set()):raise HTTPException(409,"invalid_job_transition")
        result=db.execute(update(jobs).where(jobs.c.id==row["id"],jobs.c.state==row["state"]).values(state=state,grant_until=time.time()+30))
        if result.rowcount!=1:raise HTTPException(409,"concurrent_change")
        db.execute(insert(events).values(id=uid(),job_id=row["id"],state=state,created=time.time()))
        self.control.emit(db,p,"job."+state.lower(),row["id"],{"previous":row["state"]})
        return {**row,"state":state}
    def validate(self,steps,production=False):
        if not isinstance(steps,list) or not 1<=len(steps)<=8:raise HTTPException(422,"invalid_job_spec")
        keys=set()
        for step in steps:
            if not isinstance(step,dict) or set(step)!={"key","operation","input","depends_on"} or step["operation"] not in OPERATIONS or not isinstance(step["key"],str) or not 1<=len(step["key"])<=40 or step["key"] in keys:raise HTTPException(422,"unknown_operation")
            if not isinstance(step["depends_on"],list) or not set(step["depends_on"])<=keys:raise HTTPException(422,"invalid_dag")
            if not isinstance(step["input"],dict) or set(step["input"])!={"text"} or not isinstance(step["input"]["text"],str) or not 1<=len(step["input"]["text"])<=200:raise HTTPException(422,"invalid_step_input")
            from hub.policy import clean
            clean(step["input"]["text"],production);keys.add(step["key"])
        return steps
    def create(self,p,data):
        need(p,"chat")
        if set(data)!={"conversation_id","operation_key","steps"}:raise HTTPException(422,"invalid_job_spec")
        steps=self.validate(data["steps"],self.runtime.settings.production(p));key=data["operation_key"]
        if not isinstance(key,str) or not 8<=len(key)<=100:raise HTTPException(422,"invalid_operation_key")
        sha=digest(data);now=time.time()
        with self.store.engine.begin() as db:
            lock(db);self.runtime.owned(db,data["conversation_id"],p);self.control.ensure(db,p)
            keys=table("operation_keys");old=db.execute(select(keys).where(keys.c.workspace==p.workspace,keys.c.key==key)).mappings().first()
            if old:
                if old["hash"]!=sha:raise HTTPException(409,"idempotency_conflict")
                self.owned(db,p,old["job_id"]);return {"id":old["job_id"],"duplicate":True}
            if db.scalar(select(func.count()).select_from(jobs.join(conversations)).where(conversations.c.workspace==p.workspace,jobs.c.kind=="workflow",jobs.c.state.in_(["CREATED","PLANNING","VALIDATING","SIMULATING","APPROVAL","RUNNING","BLOCKED"])))>=10:raise HTTPException(429,"capacity_limit")
            jid=uid();route=self.control.route(db,p)
            db.execute(insert(jobs).values(id=jid,kind="workflow",conversation_id=data["conversation_id"],request_key="workflow:"+key,request_hash=sha,state="CREATED",user_seq=0,model=route.model,model_digest=route.model_digest,profile="g3-readonly-production-1" if self.runtime.settings.production(p) else "g2-readonly-dag-1",grant_until=now+30,lease_until=0,reserved_minor=0,spent_minor=0,created=now))
            db.execute(insert(keys).values(workspace=p.workspace,key=key,job_id=jid,hash=sha))
            for step in steps:db.execute(insert(table("job_steps")).values(id=uid(),job_id=jid,step_key=step["key"],operation=step["operation"],input=step["input"],dependencies=step["depends_on"],state="PENDING",lease_until=0))
            db.execute(insert(events).values(id=uid(),job_id=jid,state="CREATED",created=now));self.control.emit(db,p,"job.created",jid)
        return {"id":jid,"duplicate":False}
    def listing(self,p):
        with self.store.engine.begin() as db:
            q=select(jobs).join(conversations).where(jobs.c.kind=="workflow",conversations.c.workspace==p.workspace,conversations.c.scope.in_(p.grants or (p.scope,)))
            if "hub.manage" not in p.caps:q=q.where(conversations.c.actor==p.actor)
            rows=[dict(x) for x in db.execute(q.order_by(jobs.c.created.desc()).limit(100)).mappings()]
            for row in rows:
                steps=list(db.execute(select(table("job_steps")).where(table("job_steps").c.job_id==row["id"])).mappings())
                row["title"]=next((s["input"]["text"] for s in steps if s["operation"]=="agent.invoke"),"Задание")
                row["outputs"]=[dict(r) for r in db.execute(select(table("step_results").c.output).join(table("job_steps"),table("job_steps").c.id==table("step_results").c.step_id).where(table("job_steps").c.job_id==row["id"])).mappings()]
            ids=[x["id"] for x in rows]
            db.execute(update(jobs).where(jobs.c.id.in_(ids),jobs.c.state.in_(["RUNNING","APPROVAL","BLOCKED"])).values(grant_until=time.time()+30))
            children=list(db.scalars(select(table("job_steps").c.child_job_id).where(table("job_steps").c.job_id.in_(ids),table("job_steps").c.child_job_id.is_not(None))))
            db.execute(update(jobs).where(jobs.c.id.in_(children),jobs.c.state.in_(["CREATED","RUNNING"])).values(grant_until=time.time()+30))
            return rows
    def advance(self,p,jid,expected):
        with self.store.engine.begin() as db:
            lock(db);row=self.owned(db,p,jid);state=row["state"]
            if expected!=state:raise HTTPException(409,"version_conflict")
            if state=="APPROVAL":
                need(p,"hub.manage")
                for step in db.execute(select(table("job_steps")).where(table("job_steps").c.job_id==jid,table("job_steps").c.operation=="human.review")).mappings():
                    self.complete(db,step,{"approved_by":p.actor})
                target="RUNNING"
            else:target={"CREATED":"PLANNING","PLANNING":"VALIDATING","VALIDATING":"SIMULATING","BLOCKED":"VALIDATING"}.get(state)
            if not target and state=="SIMULATING":
                human=db.scalar(select(table("job_steps").c.id).where(table("job_steps").c.job_id==jid,table("job_steps").c.operation=="human.review",table("job_steps").c.state!="COMPLETED"))
                target="APPROVAL" if human else "RUNNING"
            if not target:raise HTTPException(409,"job_cannot_advance")
            self.transition(db,p,row,target)
        return {"id":jid,"state":target}
    def cancel(self,p,jid):
        with self.store.engine.begin() as db:
            lock(db);row=self.owned(db,p,jid)
            if row["state"] not in {"COMPLETED","ROLLED_BACK","CANCELLED"}:
                self.transition(db,p,row,"CANCELLED")
                children=list(db.scalars(select(table("run_requests").c.job_id).where(table("run_requests").c.parent_job==jid)))
                db.execute(update(jobs).where(jobs.c.id.in_(children),jobs.c.state.in_(["CREATED","RUNNING"])).values(state="CANCELLED",error="parent_cancelled"))
                db.execute(update(table("job_steps")).where(table("job_steps").c.job_id==jid,table("job_steps").c.state!="COMPLETED").values(state="CANCELLED"))
        return {"state":"CANCELLED"}
    def complete(self,db,step,output):
        lock(db)
        state=db.scalar(select(jobs.c.state).where(jobs.c.id==step["job_id"]))
        if state not in {"RUNNING","APPROVAL"}:return False
        results=table("step_results")
        if not db.scalar(select(results.c.id).where(results.c.step_id==step["id"])):db.execute(insert(results).values(id=uid(),step_id=step["id"],output=output,hash=digest(output),created=time.time()))
        db.execute(update(table("job_steps")).where(table("job_steps").c.id==step["id"]).values(state="COMPLETED",lease_until=0))
    async def once(self):
        if not self.runtime.settings.enabled():return False
        with self.store.engine.begin() as db:
            lock(db)
            row=db.execute(select(jobs,conversations.c.actor,conversations.c.workspace,conversations.c.scope).join(conversations).where(jobs.c.kind=="workflow",jobs.c.state=="RUNNING").order_by(jobs.c.created).limit(1)).mappings().first()
            if not row:return False
            p=Principal(row["actor"],row["workspace"],row["scope"],row["scope"].split(":")[0],("chat",),self.runtime.settings.scope_grants(row["scope"],row["workspace"]),'production' if row['profile']=='g3-readonly-production-1' else 'synthetic')
            if row["grant_until"]<time.time():
                self.transition(db,p,row,"BLOCKED");return True
            config,_=self.control.config(db,p)
            if not config["spec"]["enabled"]:self.transition(db,p,row,"BLOCKED");return True
            try:route=self.control.route(db,p)
            except HTTPException:self.transition(db,p,row,"BLOCKED");return True
            if row["model"]!=route.model or row["model_digest"]!=route.model_digest:
                self.transition(db,p,row,"BLOCKED");return True
            steps=list(db.execute(select(table("job_steps")).where(table("job_steps").c.job_id==row["id"])).mappings())
            by={x["step_key"]:x for x in steps};chosen=None
            for step in steps:
                if step["state"]=="WAITING":
                    child=db.execute(select(jobs).where(jobs.c.id==step["child_job_id"])).mappings().first()
                    if child and child["state"]=="COMPLETED":
                        answer=db.scalar(select(messages.c.content).where(messages.c.conversation_id==child["conversation_id"],messages.c.seq==child["user_seq"]+1))
                        self.complete(db,step,{"text":answer,"child_job":child["id"]});return True
                    if child and child["state"] in {"FAILED","CANCELLED"}:db.execute(update(table("job_steps")).where(table("job_steps").c.id==step["id"]).values(state="FAILED"));return True
                if step["state"]=="RUNNING" and step["lease_until"]<time.time():
                    # Recover the immutable operation key; never blindly repeat a model step.
                    prior=db.scalar(select(jobs.c.id).where(jobs.c.conversation_id==row["conversation_id"],jobs.c.request_key=="workflow-step-"+step["id"]))
                    db.execute(update(table("job_steps")).where(table("job_steps").c.id==step["id"]).values(state="WAITING" if prior else "FAILED",child_job_id=prior))
                    return True
                if step["state"]!="PENDING":continue
                if any(by[x]["state"] in {"FAILED","BLOCKED","CANCELLED"} for x in step["dependencies"]):
                    db.execute(update(table("job_steps")).where(table("job_steps").c.id==step["id"]).values(state="BLOCKED"));return True
                if all(by[x]["state"]=="COMPLETED" for x in step["dependencies"]):chosen=step;break
            if not chosen:
                if all(x["state"] in {"COMPLETED","FAILED","BLOCKED","CANCELLED"} for x in steps):
                    row=self.transition(db,p,row,"VERIFYING")
                    self.transition(db,p,row,"COMPLETED" if all(x["state"]=="COMPLETED" for x in steps) else "PARTIAL")
                    return True
                return False
            worker=uid();db.execute(update(table("job_steps")).where(table("job_steps").c.id==chosen["id"],table("job_steps").c.state=="PENDING").values(state="RUNNING",lease_owner=worker,lease_until=time.time()+30))
        try:
            if chosen["operation"]=="agent.invoke":
                with self.store.engine.connect() as db:version=self.runtime.owned(db,row["conversation_id"],p)["version"]
                result=self.runtime.enqueue(row["conversation_id"],p,chosen["input"]["text"],"workflow-step-"+chosen["id"],version,{"parent_job":row["id"]})
                with self.store.engine.begin() as db:db.execute(update(table("job_steps")).where(table("job_steps").c.id==chosen["id"],table("job_steps").c.lease_owner==worker).values(state="WAITING",child_job_id=result["job_id"]))
            elif chosen["operation"]=="knowledge.search":
                result=await self.runtime.gateway.search(p,chosen["input"]["text"])
                with self.store.engine.begin() as db:self.complete(db,chosen,{"items":result})
            else:raise HTTPException(409,"human_approval_required")
        except HTTPException:
            with self.store.engine.begin() as db:db.execute(update(table("job_steps")).where(table("job_steps").c.id==chosen["id"],table("job_steps").c.lease_owner==worker).values(state="FAILED"))
        return True
