"""Atomic hierarchical reserves. This release's runtime admits only zero-cost local inference."""
import time
from fastapi import HTTPException
from sqlalchemy import select, insert, update
from hub.control import table, lock
from hub.db import uid

class Ledger:
    def __init__(self,store):self.store=store
    def reserve(self,db,workspace,agent,job,run,amount,tariff):
        if type(amount) is not int or amount<0 or tariff.get("currency")!="RUB" or not tariff.get("version") or tariff.get("expires",0)<time.time():raise HTTPException(409,"unknown_tariff")
        lock(db);r=table("reservations")
        old=db.execute(select(r).where(r.c.job_id==job)).mappings().first()
        if old:
            if old["reserved"]!=amount or old["tariff"]!=tariff:raise HTTPException(409,"reservation_conflict")
            return old["id"]
        scopes=sorted(["workspace:"+workspace,"agent:"+workspace+":"+agent,"job:"+job,"run:"+run])
        budgets=table("budgets")
        for scope in scopes:
            row=db.execute(select(budgets).where(budgets.c.scope==scope).with_for_update()).mappings().first()
            if not row:
                if amount:raise HTTPException(409,"budget_not_configured")
                db.execute(insert(budgets).values(scope=scope,workspace=workspace,limit_minor=0,reserved=0,spent=0,currency="RUB"))
                row={"limit_minor":0,"reserved":0,"spent":0,"currency":"RUB"}
            if row["currency"]!="RUB" or row["spent"]+row["reserved"]+amount>row["limit_minor"]:raise HTTPException(429,"budget_exhausted")
        for scope in scopes:db.execute(update(budgets).where(budgets.c.scope==scope).values(reserved=budgets.c.reserved+amount))
        rid=uid();db.execute(insert(r).values(id=rid,job_id=job,workspace=workspace,scopes=scopes,reserved=amount,state="RESERVED",tariff=tariff,created=time.time()))
        return rid
    def settle(self,db,job,spent=None,unknown=False):
        lock(db);r=table("reservations");row=db.execute(select(r).where(r.c.job_id==job).with_for_update()).mappings().first()
        if not row or row["state"]!="RESERVED":return
        if unknown:
            db.execute(update(r).where(r.c.id==row["id"]).values(state="UNKNOWN"))
            return
        if type(spent) is not int or spent<0 or spent>row["reserved"]:raise HTTPException(409,"usage_outside_reserve")
        for scope in row["scopes"]:
            b=table("budgets");db.execute(update(b).where(b.c.scope==scope).values(reserved=b.c.reserved-row["reserved"],spent=b.c.spent+spent))
        db.execute(update(r).where(r.c.id==row["id"]).values(state="SETTLED",spent=spent))
