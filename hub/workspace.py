"""Small typed operation surface shared by both native BFFs. No arbitrary routes or model tools."""
import time
from fastapi import HTTPException
from sqlalchemy import select, insert, update, func
from hub.control import table, need, lock, digest
from hub.contracts import Command
from hub.db import conversations, messages, jobs, uid
from hub.files import Files
from hub.knowledge import Knowledge
from hub.job_engine import JobEngine
from hub.vault import Vault

class Workspace:
    def __init__(self,runtime):
        self.runtime=runtime;self.control=runtime.control;self.store=runtime.store
        self.files=Files(self.control);self.knowledge=Knowledge(runtime,self.files);self.jobs=JobEngine(runtime)
        from hub.builder import Builder
        self.builder=Builder(runtime)
        from hub.pilot import Pilot
        self.pilot=Pilot(runtime,self.builder)
        from hub.authoring import Authoring
        self.authoring=Authoring(runtime)
        from hub.agent_io import AgentIO
        self.agent_io=AgentIO(self.control)
    def sources_for_history(self,db,cid,through):
        contexts=table("run_contexts");refs=set()
        for row in db.execute(select(contexts.c.manifest).join(jobs,jobs.c.id==contexts.c.job_id).where(jobs.c.conversation_id==cid,jobs.c.user_seq<through)).mappings():
            for layer in ["C4","C6"]:refs.update(x["source"] for x in row["manifest"]["layers"][layer])
        return sorted(refs)
    async def execute(self,p,body):
        cmd=Command.model_validate(body);op=cmd.op;data=cmd.data
        need(p,"chat")
        with self.store.engine.begin() as db:self.control.ensure(db,p)
        if op=="help.ask":
            from hub.help import ask
            return ask(p,data)
        if op.startswith("agents.") and op in {"agents.export","agents.import","agents.clone","agents.restore","agents.markdown"}:
            if op in {"agents.export","agents.clone","agents.restore"}:
                if data:raise HTTPException(422,"invalid_request")
                if op=="agents.export":return self.agent_io.export(p,cmd.id)
                return self.agent_io.copy(p,cmd.id,op=="agents.restore")
            if op=="agents.import":return self.agent_io.import_spec(p,data)
            return self.agent_io.markdown(p,data)
        if op=="writer.create":return self.authoring.create(p,data)
        if op=="writer.get":
            if data:raise HTTPException(422,"invalid_request")
            return self.authoring.get(p,cmd.id)
        if op.startswith("pilot."):
            if cmd.expected_revision is not None:raise HTTPException(422,"invalid_request")
            if op=="pilot.run":return await self.pilot.run(p,data)
            if op=="pilot.list":return self.pilot.listing(p,data)
            if op=="pilot.get":return self.pilot.get(p,cmd.id,data)
        if op.startswith("builder."):
            b=self.builder
            if op=="builder.list":return b.listing(p)
            if op=="builder.analyze":need(p,"builder.write");return b.analyze(data)
            if op=="builder.create":return b.create(p,data)
            if op=="builder.get":return await b.get(p,cmd.id)
            if op=="builder.edit":return b.edit(p,cmd.id,cmd.expected_revision,data)
            if op=="builder.simulate":return b.simulation(p,cmd.id,cmd.expected_revision)
            if op=="builder.approve":return await b.approve(p,cmd.id,cmd.expected_revision)
            if op=="builder.execute":return await b.execute(p,cmd.id,cmd.expected_revision)
            if op=="builder.compensate":return await b.execute(p,cmd.id,cmd.expected_revision,True)
            if op=="builder.cancel":return b.cancel(p,cmd.id)
        if op=="status":
            return {"capabilities":list(p.caps),"profile":"g2-local-synthetic-1","external_enabled":False,"paid_enabled":False,"retention":"until_deletion_request"}
        if op=="settings.get":
            need(p,"hub.manage")
            with self.store.engine.begin() as db:row,epoch=self.control.config(db,p)
            return {"revision":row["revision"],"spec":row["spec"],"epoch":epoch}
        if op=="settings.save":return self.control.settings_save(p,data,cmd.expected_revision)
        if op=="models.list":
            need(p,"hub.manage");s=self.runtime.settings
            return {"items":[{"name":s.model,"digest":s.model_digest,"context":s.context_tokens,"output":s.output_tokens,"price_minor":0,"currency":"RUB","admission":"g0-cpu-short-profile","external":False,"enabled":True}],"sync":"operator_admission_manifest","unknown_prices_blocked":True}
        if op=="agents.list":
            with self.store.engine.connect() as db:
                published=[dict(x) for x in db.execute(select(table("agent_versions")).where(table("agent_versions").c.workspace==p.workspace).order_by(table("agent_versions").c.created.desc())).mappings()]
                drafts=[dict(x) for x in db.execute(select(table("agent_drafts")).where(table("agent_drafts").c.workspace==p.workspace,table("agent_drafts").c.actor==p.actor)).mappings()] if "hub.manage" in p.caps else []
            return {"published":published,"drafts":drafts}
        if op=="agents.save":return self.control.agent_save(p,data,cmd.id,cmd.expected_revision)
        if op=="agents.publish":return self.control.agent_publish(p,cmd.id,cmd.expected_revision)
        if op=="agents.test":
            need(p,"hub.manage")
            if set(data)-{"text"} or not isinstance(data.get("text",""),str):raise HTTPException(422,"invalid_test_prompt")
            prompt=data.get("text","Напиши краткое приветствие")
            if not 1<=len(prompt)<=200:raise HTTPException(422,"invalid_test_prompt")
            from hub.policy import clean
            clean(prompt)
            cid=self.runtime.create(p)["id"]
            result=self.runtime.enqueue(cid,p,prompt,"agent-test-"+uid(),0,{"draft_id":cmd.id})
            return {**result,"conversation_id":cid}
        if op=="memory.list":
            with self.store.engine.connect() as db:return {"items":self.control.memory_list(db,p)}
        if op=="memory.propose":return self.control.memory_propose(p,data)
        if op.startswith("memory."):return self.control.memory_transition(p,cmd.id,op.split(".")[1],cmd.expected_revision,data)
        if op=="knowledge.list":
            need(p,"knowledge.manage");items=table("knowledge_items");vers=table("knowledge_versions")
            with self.store.engine.connect() as db:
                rows=[dict(x) for x in db.execute(select(items,vers.c.title,vers.c.created,vers.c.hash).join(vers,vers.c.id==items.c.head_id).where(items.c.workspace==p.workspace,items.c.scope.in_(p.grants or (p.scope,)))).mappings()]
            return {"items":rows}
        if op=="knowledge.publish":return await self.knowledge.publish(p,data,cmd.id,cmd.expected_revision)
        if op=="knowledge.revoke":return self.knowledge.revoke(p,cmd.id,cmd.expected_revision)
        if op=="knowledge.search":
            if set(data)!={"query"}:raise HTTPException(422,"invalid_request")
            return {"items":await self.runtime.gateway.search(p,data["query"])}
        if op=="files.list":
            need(p,"knowledge.manage");t=table("files")
            with self.store.engine.connect() as db:
                return {"items":[dict(x) for x in db.execute(select(t.c.id,t.c.name,t.c.state,t.c.size,t.c.hash,t.c.reason,t.c.created).where(t.c.workspace==p.workspace,t.c.scope.in_(p.grants or (p.scope,)))).mappings()]}
        if op=="files.reconcile":return await self.files.reconcile(p,cmd.id)
        if op=="files.revoke":return self.files.revoke(p,cmd.id)
        if op=="connections.status":return Vault(self.control).status(p)
        if op=="connections.save":return Vault(self.control).save(p,data)
        if op=="connections.test":
            need(p,"hub.manage")
            if set(data)!={"kind"} or data["kind"] not in {"storage","raga"}:raise HTTPException(422,"invalid_connection")
            if data["kind"]=="storage":
                await self.files.objects(p).probe(p.workspace)
            else:
                result=await self.runtime.gateway.call(p.workspace,"search",{"workspace":p.workspace,"actor":p.actor,"query":"fixture","allowed_versions":[],"limit":1})
                if result.get("items")!=[]:raise HTTPException(503,"knowledge_probe_failed")
            with self.store.engine.begin() as db:self.control.emit(db,p,"connection.tested",data["kind"],{"status":"ready","business_effects":False})
            return {"kind":data["kind"],"status":"ready","business_effects":False}
        if op=="trace.get":
            need(p,"inspect")
            with self.store.engine.begin() as db:
                row=db.execute(select(jobs).join(conversations).where(jobs.c.id==cmd.id,conversations.c.workspace==p.workspace,conversations.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
                if not row:raise HTTPException(404,"trace_not_found")
                context=db.execute(select(table("run_contexts")).where(table("run_contexts").c.job_id==cmd.id).order_by(table("run_contexts").c.created.desc()).limit(1)).mappings().first()
                reserve=db.execute(select(table("reservations")).where(table("reservations").c.job_id==cmd.id)).mappings().first()
                self.control.emit(db,p,"trace.viewed",cmd.id,{"payload":data.get("include_payload") is True})
                result={"job":{"id":row["id"],"state":row["state"],"error":row["error"],"usage":row["usage"]},"context":{k:context[k] for k in ["id","hash","manifest","created"]} if context else None,"reservation":dict(reserve) if reserve else None}
                if data.get("include_payload") is True and context:result["payload"]=context["payload"]
                return result
        if op=="history.export":
            need(p,"history.export");cid=data.get("conversation_id");after=data.get("after",0)
            if type(after) is not int or after<0:raise HTTPException(422,"invalid_cursor")
            with self.store.engine.connect() as db:
                self.runtime.owned(db,cid,p)
                rows=[dict(x) for x in db.execute(select(messages).where(messages.c.conversation_id==cid,messages.c.seq>after).order_by(messages.c.seq).limit(200)).mappings()]
            return {"items":rows,"after":rows[-1]["seq"] if rows else after,"has_more":len(rows)==200}
        if op=="history.search":
            query=data.get("query","")
            if not isinstance(query,str) or not 1<=len(query)<=100:raise HTTPException(422,"invalid_query")
            with self.store.engine.connect() as db:
                q=select(messages.c.conversation_id,messages.c.seq,messages.c.role,messages.c.content).join(conversations).where(conversations.c.workspace==p.workspace,conversations.c.actor==p.actor,conversations.c.scope.in_(p.grants or (p.scope,)),messages.c.content.contains(query,autoescape=True)).limit(50)
                return {"items":[dict(x) for x in db.execute(q).mappings()]}
        if op=="summary.create":
            cid=data.get("conversation_id")
            with self.store.engine.begin() as db:
                self.runtime.owned(db,cid,p)
                rows=[dict(x) for x in db.execute(select(messages.c.seq,messages.c.role,messages.c.content).where(messages.c.conversation_id==cid).order_by(messages.c.seq)).mappings()]
                if not rows or len(rows)>5000:raise HTTPException(413,"summary_range_limit")
                through=rows[-1]["seq"];iid=uid()
                # Extractive excerpts do not turn statements into approved facts.
                text="\n".join(str(x["seq"])+": "+x["content"][:100] for x in rows)[-2000:]
                refs=self.sources_for_history(db,cid,through)
                db.execute(insert(table("summaries")).values(id=iid,conversation_id=cid,through_seq=through,source_hash=digest(rows),text=text,dependencies=refs,created=time.time()))
                self.control.emit(db,p,"summary.created",iid)
            return {"id":iid,"through_seq":through,"text":text,"extractive":True,"approved_facts":False}
        if op=="jobs.list":return {"items":self.jobs.listing(p)}
        if op=="jobs.create":return self.jobs.create(p,data)
        if op=="jobs.advance":return self.jobs.advance(p,cmd.id,data.get("expected_state"))
        if op=="jobs.cancel":return self.jobs.cancel(p,cmd.id)
        raise HTTPException(422,"unknown_operation")
