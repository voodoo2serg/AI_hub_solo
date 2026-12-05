import asyncio,hashlib,json,time
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import select,insert,update,func
from hub.db import conversations,messages,jobs,events,slot,uid
from hub.policy import clean,context

PENDING={'CREATED','RUNNING'}
class Runtime:
    def __init__(self,store,settings,provider):
        self.store=store;self.settings=settings;self.provider=provider
        from hub.control import Control
        from hub.knowledge_gateway import KnowledgeGateway
        from hub.context_engine import ContextEngine
        self.control=Control(store,settings);self.gateway=KnowledgeGateway(self.control);self.context_engine=ContextEngine(self.control,self.gateway)
    def owned(self,db,cid,p):
        row=db.execute(select(conversations).where(conversations.c.id==cid,conversations.c.workspace==p.workspace,conversations.c.actor==p.actor,conversations.c.scope.in_(p.grants or (p.scope,)))).mappings().first()
        if not row:raise HTTPException(404,'conversation_not_found')
        return row
    def create(self,p):
        cid=uid()
        with self.store.engine.begin() as db:
            db.execute(insert(conversations).values(id=cid,workspace=p.workspace,actor=p.actor,scope=p.scope,version=0,created=time.time()))
            self.control.emit(db,p,'conversation.created',cid)
        return {'id':cid,'version':0}
    def listing(self,p):
        with self.store.engine.connect() as db:
            return [dict(x) for x in db.execute(select(conversations.c.id,conversations.c.version,conversations.c.created).where(conversations.c.workspace==p.workspace,conversations.c.actor==p.actor,conversations.c.scope.in_(p.grants or (p.scope,))).order_by(conversations.c.created.desc()).limit(100)).mappings()]
    def history(self,cid,p,after=0):
        with self.store.engine.begin() as db:
            c=self.owned(db,cid,p)
            # Recheck elevated draft-test rights before renewing the native generation grant.
            if "hub.manage" not in p.caps:
                from hub.control import table
                drafts=select(table("run_requests").c.job_id).where(table("run_requests").c.purpose=="agent_test")
                for jid in db.scalars(select(jobs.c.id).where(jobs.c.conversation_id==cid,jobs.c.id.in_(drafts),jobs.c.state.in_(PENDING))):
                    db.execute(update(jobs).where(jobs.c.id==jid).values(state='CANCELLED',error='capability_revoked'))
                    db.execute(insert(events).values(id=uid(),job_id=jid,state='CANCELLED',created=time.time()))
                    self.control.emit(db,p,'generation.cancelled',jid)
            # A freshly reauthorized native BFF read renews the short generation grant.
            db.execute(update(jobs).where(jobs.c.conversation_id==cid,jobs.c.state.in_(PENDING)).values(grant_until=time.time()+self.settings.lease_seconds))
            query=select(messages.c.id,messages.c.seq,messages.c.role,messages.c.content).where(messages.c.conversation_id==cid,messages.c.seq>after)
            query=query.order_by(messages.c.seq if after else messages.c.seq.desc()).limit(200)
            rows=[dict(x) for x in db.execute(query).mappings()]
            if not after:rows.reverse()
            work=[dict(x) for x in db.execute(select(jobs.c.id,jobs.c.state,jobs.c.error,jobs.c.created).where(jobs.c.conversation_id==cid,jobs.c.kind=='chat').order_by(jobs.c.created.desc()).limit(10)).mappings()]
            return {'id':cid,'version':c['version'],'messages':rows,'jobs':work,'next_after':rows[-1]['seq'] if rows else after,'has_more':len(rows)==200}
    def enqueue(self,cid,p,text,key,version,options=None):
        clean(text,self.settings.production(p));digest=hashlib.sha256(text.encode()).hexdigest()
        with self.store.engine.begin() as db:
            db.execute(update(slot).where(slot.c.id==1).values(until=slot.c.until))
            c=db.execute(select(conversations).where(conversations.c.id==cid,conversations.c.workspace==p.workspace,conversations.c.actor==p.actor,conversations.c.scope.in_(p.grants or (p.scope,))).with_for_update()).mappings().first()
            if not c:raise HTTPException(404,'conversation_not_found')
            prior=db.execute(select(jobs).where(jobs.c.conversation_id==cid,jobs.c.request_key==key)).mappings().first()
            if prior:
                if prior['request_hash']!=digest:raise HTTPException(409,'idempotency_conflict')
                return {'job_id':prior['id'],'version':c['version'],'duplicate':True}
            if c['version']!=version:raise HTTPException(409,'version_conflict')
            if db.scalar(select(jobs.c.id).where(jobs.c.conversation_id==cid,jobs.c.kind=='chat',jobs.c.state.in_(PENDING)).limit(1)):raise HTTPException(409,'conversation_busy')
            recent=db.scalar(select(func.count()).select_from(jobs.join(conversations)).where(conversations.c.actor==p.actor,conversations.c.workspace==p.workspace,jobs.c.created>time.time()-60))
            pending=db.scalar(select(func.count()).select_from(jobs).where(jobs.c.kind=='chat',jobs.c.state.in_(PENDING)))
            if recent>=10 or pending>=5:raise HTTPException(429,'capacity_limit')
            # Reject an oversized mandatory current turn before writing any message.
            route=self.control.route(db,p,options)
            if (options or {}).get('expected_model') not in {None,route.model}:raise HTTPException(409,'model_selection_changed')
            if route.external and ((options or {}).get('expected_model')!=route.model or (not self.settings.production(p) and (options or {}).get('external_confirmed') is not True)):raise HTTPException(422,'external_confirmation_required')
            context([{'role':'user','content':text}],route)
            changed=db.execute(update(conversations).where(conversations.c.id==cid,conversations.c.version==version).values(version=version+2))
            if changed.rowcount!=1:raise HTTPException(409,'version_conflict')
            jid=uid();now=time.time()
            db.execute(insert(messages).values(id=uid(),conversation_id=cid,seq=version+1,role='user',content=text,created=now))
            profile=('g3-free-production-1' if route.external else 'g3-local-production-1') if self.settings.production(p) else ('g2-free-synthetic-1' if route.external else 'g2-local-synthetic-1')
            db.execute(insert(jobs).values(id=jid,conversation_id=cid,request_key=key,request_hash=digest,state='CREATED',user_seq=version+1,model=route.model,model_digest=route.model_digest,profile=profile,grant_until=now+self.settings.lease_seconds,lease_until=0,reserved_minor=0,spent_minor=0,created=now))
            self.control.on_enqueue(db,p,jid,options)
            db.execute(insert(events).values(id=uid(),job_id=jid,state='CREATED',created=now));self.control.emit(db,p,'generation.queued',jid)
            return {'job_id':jid,'version':version+2,'duplicate':False}
    def cancel(self,cid,jid,p):
        with self.store.engine.begin() as db:
            self.owned(db,cid,p)
            row=db.execute(select(jobs).where(jobs.c.id==jid,jobs.c.conversation_id==cid,jobs.c.kind=='chat')).mappings().first()
            if not row:raise HTTPException(404,'job_not_found')
            changed=db.execute(update(jobs).where(jobs.c.id==jid,jobs.c.state.in_(PENDING)).values(state='CANCELLED',error='cancelled_by_user'))
            if changed.rowcount:
                db.execute(insert(events).values(id=uid(),job_id=jid,state='CANCELLED',created=time.time()));self.control.emit(db,p,'generation.cancelled',jid)
            return {'state':'CANCELLED' if changed.rowcount else row['state']}
    async def once(self):
        if not self.settings.enabled():return False
        worker=uid();now=time.time()
        with self.store.engine.begin() as db:
            db.execute(update(slot).where(slot.c.id==1).values(until=slot.c.until))
            expired=list(db.execute(select(jobs.c.id).where(jobs.c.state=='RUNNING',jobs.c.kind=='chat',jobs.c.lease_until<now)).scalars())
            for jid in expired:
                changed=db.execute(update(jobs).where(jobs.c.id==jid,jobs.c.state=='RUNNING',jobs.c.lease_until<now).values(state='FAILED',error='interrupted_unknown_no_retry'))
                if changed.rowcount:
                    db.execute(insert(events).values(id=uid(),job_id=jid,state='FAILED',created=now))
                    from hub.accounting import Ledger
                    Ledger(self.store).settle(db,jid,unknown=True)
            # One local inference slot across workers; upstream parallelism is also one.
            current=db.execute(select(slot).where(slot.c.id==1).with_for_update()).mappings().first()
            if current['until']>now:return False
            job=db.execute(select(jobs).where(jobs.c.state=='CREATED',jobs.c.kind=='chat').order_by(jobs.c.created).with_for_update(skip_locked=True).limit(1)).mappings().first()
            if not job:return False
            try:route=self.settings.for_model(job['model']).for_principal(self.context_engine.principal(db,job))
            except (OSError,ValueError,TypeError):route=None
            if route is None or job['model_digest']!=route.model_digest or job['profile'] not in {'g1-local-synthetic-1','g2-local-synthetic-1','g2-free-synthetic-1','g3-local-production-1','g3-free-production-1'}:
                db.execute(update(jobs).where(jobs.c.id==job['id'],jobs.c.state=='CREATED').values(state='FAILED',error='profile_changed'))
                db.execute(insert(events).values(id=uid(),job_id=job['id'],state='FAILED',created=now));return True
            if route.external and db.scalar(select(jobs.c.id).where(jobs.c.error=='provider_cost_unverified').limit(1)):
                db.execute(update(jobs).where(jobs.c.id==job['id']).values(state='FAILED',error='external_cost_check_required'))
                db.execute(insert(events).values(id=uid(),job_id=job['id'],state='FAILED',created=now));return True
            if job['grant_until']<now:
                db.execute(update(jobs).where(jobs.c.id==job['id'],jobs.c.state=='CREATED').values(state='FAILED',error='authorization_expired'))
                db.execute(insert(events).values(id=uid(),job_id=job['id'],state='FAILED',created=now));return True
            taken=db.execute(update(slot).where(slot.c.id==1,slot.c.until<=now).values(owner=worker,until=now+90))
            if taken.rowcount!=1:return False
            changed=db.execute(update(jobs).where(jobs.c.id==job['id'],jobs.c.state=='CREATED').values(state='RUNNING',worker=worker,lease_until=now+90))
            if changed.rowcount!=1:
                db.execute(update(slot).where(slot.c.owner==worker).values(until=0,owner=None));return False
            db.execute(insert(events).values(id=uid(),job_id=job['id'],state='RUNNING',created=now))
            history=[dict(x) for x in db.execute(select(messages.c.seq,messages.c.role,messages.c.content).where(messages.c.conversation_id==job['conversation_id'],messages.c.seq<=job['user_seq']).order_by(messages.c.seq.desc()).limit(41)).mappings()][::-1]
        task=None;state='FAILED';error='provider_unavailable';answer=None;usage={};manifest={}
        try:
            rows,manifest=await self.context_engine.build(job,history)
            from hub.provider import Ollama
            provider=Ollama(route) if isinstance(self.provider,Ollama) else self.provider
            task=asyncio.create_task(provider.chat(rows));started=time.monotonic()
            while not task.done():
                await asyncio.sleep(.2)
                with self.store.engine.connect() as db:check=db.execute(select(jobs).where(jobs.c.id==job['id'])).mappings().one()
                if check['state']!='RUNNING' or check['worker']!=worker or not self.settings.enabled() or check['grant_until']<time.time() or not self.context_engine.valid(job,manifest):
                    state='CANCELLED';error='authorization_or_feature_disabled';task.cancel();break
                if time.monotonic()-started>60:task.cancel();error='generation_timeout';break
            if task.done() and not task.cancelled():
                answer,usage=await task;clean(answer,bool(route.production_scope));state='COMPLETED';error=None
                usage={**usage,**manifest,'model_digest':job['model_digest'],'cost_minor':0}
        except asyncio.CancelledError:
            if task:task.cancel()
            # Do not publish a result when the worker is shutting down.
            error='worker_interrupted';state='FAILED'
        except HTTPException as failure:error='output_filtered' if failure.detail=='synthetic_text_only' else str(failure.detail)[:80]
        except Exception as failure:
            from hub.openrouter import CostUnverified
            if isinstance(failure,CostUnverified):
                error='provider_cost_unverified';usage={'provider':'openrouter','cost_state':'UNKNOWN','provider_reported_cost_usd':failure.cost}
            else:error='provider_unavailable'
        finally:
            if task and not task.done():
                task.cancel()
                try:await task
                except (asyncio.CancelledError,Exception):pass
            with self.store.engine.begin() as db:
                db.execute(update(slot).where(slot.c.id==1).values(until=slot.c.until))
                final=db.execute(select(jobs).where(jobs.c.id==job['id']).with_for_update()).mappings().one()
                if final['state']=='RUNNING' and final['worker']==worker:
                    if not self.settings.enabled() or final['grant_until']<time.time() or (manifest and not self.context_engine.valid(job,manifest)):state='CANCELLED';error='authorization_or_feature_disabled'
                    db.execute(update(jobs).where(jobs.c.id==job['id'],jobs.c.worker==worker,jobs.c.state=='RUNNING').values(state=state,error=error,usage=json.dumps(usage),lease_until=0))
                    if state=='COMPLETED':db.execute(insert(messages).values(id=uid(),conversation_id=job['conversation_id'],seq=job['user_seq']+1,role='assistant',content=answer,created=time.time()))
                    db.execute(insert(events).values(id=uid(),job_id=job['id'],state=state,created=time.time()));self.control.emit(db,SimpleNamespace(**db.execute(select(conversations.c.actor,conversations.c.workspace).where(conversations.c.id==job['conversation_id'])).mappings().one()),'generation.'+state.lower(),job['id'])
                from hub.accounting import Ledger
                Ledger(self.store).settle(db,job['id'],spent=0,unknown=error=='provider_cost_unverified')
                db.execute(update(slot).where(slot.c.id==1,slot.c.owner==worker).values(owner=None,until=0))
        return True
