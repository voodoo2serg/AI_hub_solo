"""First Builder: one shared model runtime, exact approval, native idempotent inactive drafts."""

import re
import time
import uuid

from fastapi import HTTPException
from sqlalchemy import insert, select, update

from hub.builder_spec import simulate, validate
from hub.control import digest, lock, need, table
from hub.db import conversations, jobs, messages, uid
from hub.native_builder import NativeBuilder
from hub.policy import clean

TERMINAL = {"SAVED", "CANCELLED", "COMPENSATED"}


class Builder:
    def __init__(self, runtime):
        self.runtime = runtime
        self.store = runtime.store
        self.control = runtime.control
        self.native = NativeBuilder()

    def owned(self, db, p, iid):
        row = (
            db.execute(
                select(table("builder_items")).where(
                    table("builder_items").c.id == iid,
                    table("builder_items").c.workspace == p.workspace,
                    table("builder_items").c.actor == p.actor,
                    table("builder_items").c.scope.in_(p.grants or (p.scope,)),
                )
            )
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(404, "builder_not_found")
        return row

    def latest(self, db, iid):
        return (
            db.execute(
                select(table("builder_versions"))
                .where(table("builder_versions").c.item_id == iid)
                .order_by(table("builder_versions").c.revision.desc())
                .limit(1)
            )
            .mappings()
            .one()
        )

    def event(self, db, p, item, version, action, evidence=None):
        db.execute(
            insert(table("builder_decisions")).values(
                id=uid(),
                item_id=item["id"],
                revision=version["revision"],
                plan_hash=version["hash"],
                action=action,
                actor=p.actor,
                evidence=evidence or {},
                created=time.time(),
            )
        )
        self.control.emit(
            db,
            p,
            "builder." + action,
            item["id"],
            {"revision": version["revision"], "plan_hash": version["hash"]},
        )

    def version(self, db, item, spec, generation, state):
        rev = item["revision"] + 1
        value = {
            "id": uid(),
            "item_id": item["id"],
            "revision": rev,
            "spec": spec,
            "hash": digest(
                {"spec": spec, "generation": generation, "epoch": item["epoch"]}
            ),
            "generation_jobs": generation,
            "created": time.time(),
        }
        db.execute(insert(table("builder_versions")).values(**value))
        db.execute(
            update(table("builder_items"))
            .where(table("builder_items").c.id == item["id"])
            .values(revision=rev, state=state)
        )
        return value

    def listing(self, p):
        need(p, "builder.write")
        with self.store.engine.connect() as db:
            rows = list(
                db.execute(
                    select(table("builder_items"))
                    .where(
                        table("builder_items").c.workspace == p.workspace,
                        table("builder_items").c.actor == p.actor,
                        table("builder_items").c.scope.in_(p.grants or (p.scope,)),
                    )
                    .order_by(table("builder_items").c.created.desc())
                    .limit(50)
                ).mappings()
            )
            return {
                "items": [
                    {
                        "id": r["id"],
                        "state": r["state"],
                        "title": self.latest(db, r["id"])["spec"]["title"],
                    }
                    for r in rows
                ]
            }

    def analyze(self, data):
        if set(data) - {
            "request",
            "count",
            "delay_seconds",
            "synthetic_confirmed",
            "request_key",
        }:
            raise HTTPException(422, "invalid_builder_request")
        text = data.get("request", "")
        if (
            not isinstance(text, str)
            or not 1 <= len(text) <= 200
            or data.get("synthetic_confirmed") is not True
        ):
            raise HTTPException(422, "synthetic_confirmation_required")
        clean(text)
        if re.search(
            r"https?://|@\w|(?:оплат|плат[её]ж|телеграм|telegram|sms|whatsapp|активир|отправь сейчас)",
            text,
            re.IGNORECASE,
        ):
            raise HTTPException(422, "only_inactive_email_draft_supported")
        count = data.get("count")
        if count is None:
            m = re.search(r"\b([123])\s*(?:письм|писем)", text, re.IGNORECASE)
            if m:
                count = int(m[1])
        delay = data.get("delay_seconds")
        if delay is None:
            m = re.search(r"\b(\d+)\s*(минут|час|день|дня|дней)", text, re.IGNORECASE)
            if m:
                delay = int(m[1]) * (
                    60
                    if m[2].startswith("мин")
                    else 3600
                    if m[2].startswith("час")
                    else 86400
                )
            elif count == 1:
                delay = 0
        if count is not None and (type(count) is not int or not 1 <= count <= 3):
            raise HTTPException(422, "one_to_three_letters")
        if delay is not None and (type(delay) is not int or not 0 <= delay <= 2592000):
            raise HTTPException(422, "invalid_delay")
        return {
            "request": text,
            "count": count,
            "delay_seconds": delay,
            "questions": [
                q
                for v, q in [
                    (count, "Сколько писем: от 1 до 3?"),
                    (delay, "Какой интервал между письмами?"),
                ]
                if v is None
            ],
        }

    def create(self, p, data):
        need(p, "builder.write")
        parsed = self.analyze(data)
        if parsed["questions"]:
            return {"needs_input": True, **parsed}
        request_key = data.get("request_key") or uid()
        try:
            request_key = str(uuid.UUID(request_key))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(422, "invalid_request_key") from None
        operation_key = "builder-request-" + request_key
        cid = uid()
        iid = uid()
        now = time.time()
        spec = {
            "schema_version": 1,
            "title": parsed["request"][:100],
            "channel": "email",
            "trigger": "synthetic.registration",
            "audience": "synthetic",
            "active": False,
            "steps": [
                {
                    "key": "mail" + str(i + 1),
                    "subject": "Учебное письмо " + str(i + 1),
                    "body": "",
                    "delay_seconds": 0 if i == 0 else parsed["delay_seconds"],
                }
                for i in range(parsed["count"])
            ],
        }
        with self.store.engine.begin() as db:
            lock(db)
            head = self.control.ensure(db, p)
            route = self.control.route(db, p)
            prior = (
                db.execute(
                    select(table("operation_keys")).where(
                        table("operation_keys").c.workspace == p.workspace,
                        table("operation_keys").c.key == operation_key,
                    )
                )
                .mappings()
                .first()
            )
            if prior:
                if prior["hash"] != digest(parsed):
                    raise HTTPException(409, "idempotency_conflict")
                original = self.owned(db, p, prior["job_id"])
                return {
                    "id": original["id"],
                    "revision": original["revision"],
                    "state": original["state"],
                    "duplicate": True,
                }
            if db.scalar(
                select(table("builder_items").c.id)
                .where(
                    table("builder_items").c.workspace == p.workspace,
                    table("builder_items").c.state.in_(["GENERATING", "EXECUTING"]),
                )
                .limit(1)
            ):
                raise HTTPException(409, "builder_busy")
            db.execute(
                insert(conversations).values(
                    id=cid,
                    workspace=p.workspace,
                    actor=p.actor,
                    scope=p.scope,
                    version=0,
                    created=now,
                )
            )
            self.control.emit(db, p, "conversation.created", cid)
            db.execute(
                insert(jobs).values(
                    id=iid,
                    kind="builder",
                    conversation_id=cid,
                    request_key="builder-" + iid,
                    request_hash=digest(spec),
                    state="RUNNING",
                    user_seq=0,
                    model=route.model,
                    model_digest=route.model_digest,
                    profile="g3-inactive-builder-1",
                    grant_until=now + 30,
                    lease_until=0,
                    reserved_minor=0,
                    spent_minor=0,
                    created=now,
                )
            )
            item = {
                "id": iid,
                "workspace": p.workspace,
                "scope": p.scope,
                "actor": p.actor,
                "conversation_id": cid,
                "revision": 0,
                "state": "GENERATING",
                "epoch": head["epoch"],
                "created": now,
            }
            db.execute(insert(table("builder_items")).values(**item))
            db.execute(
                insert(table("operation_keys")).values(
                    workspace=p.workspace,
                    key=operation_key,
                    job_id=iid,
                    hash=digest(parsed),
                )
            )
            v = self.version(db, item, spec, [], "GENERATING")
            self.event(db, p, item, v, "created")
        return {"id": iid, "revision": v["revision"], "state": "GENERATING"}

    async def get(self, p, iid):
        need(p, "builder.write")
        with self.store.engine.connect() as db:
            item = dict(self.owned(db, p, iid))
            v = dict(self.latest(db, iid))
        if item["state"] == "GENERATING":
            self.runtime.history(item["conversation_id"], p)
            generation = list(v["generation_jobs"])
            spec = {**v["spec"], "steps": [dict(x) for x in v["spec"]["steps"]]}
            filled = sum(bool(x["body"]) for x in spec["steps"])
            if len(generation) > filled:
                with self.store.engine.connect() as db:
                    job = (
                        db.execute(select(jobs).where(jobs.c.id == generation[-1]))
                        .mappings()
                        .one()
                    )
                if job["state"] in {"FAILED", "CANCELLED"}:
                    with self.store.engine.begin() as db:
                        lock(db)
                        current = self.owned(db, p, iid)
                        if current["revision"] == item["revision"]:
                            db.execute(
                                update(table("builder_items"))
                                .where(table("builder_items").c.id == iid)
                                .values(state="BLOCKED")
                            )
                elif job["state"] == "COMPLETED":
                    with self.store.engine.connect() as db:
                        answer = db.scalar(
                            select(messages.c.content).where(
                                messages.c.conversation_id == item["conversation_id"],
                                messages.c.seq == job["user_seq"] + 1,
                            )
                        )
                    spec["steps"][filled]["body"] = answer
                    filled += 1
                    with self.store.engine.begin() as db:
                        lock(db)
                        current = self.owned(db, p, iid)
                        if (
                            current["revision"] == item["revision"]
                            and current["state"] == "GENERATING"
                        ):
                            self.version(
                                db,
                                current,
                                spec,
                                generation,
                                "DRAFT"
                                if filled == len(spec["steps"])
                                else "GENERATING",
                            )
            elif filled < len(spec["steps"]):
                with self.store.engine.connect() as db:
                    version = self.runtime.owned(db, item["conversation_id"], p)[
                        "version"
                    ]
                result = self.runtime.enqueue(
                    item["conversation_id"],
                    p,
                    "Напиши короткий текст учебного письма "
                    + str(filled + 1)
                    + ". Тема: "
                    + spec["title"][:90],
                    "builder-" + iid + "-" + str(filled),
                    version,
                    {"parent_job": iid},
                )
                generation.append(result["job_id"])
                with self.store.engine.begin() as db:
                    lock(db)
                    current = self.owned(db, p, iid)
                    if (
                        current["revision"] == item["revision"]
                        and current["state"] == "GENERATING"
                    ):
                        self.version(db, current, spec, generation, "GENERATING")
        with self.store.engine.connect() as db:
            item = dict(self.owned(db, p, iid))
            v = dict(self.latest(db, iid))
            results = [
                dict(x)
                for x in db.execute(
                    select(table("builder_effects")).where(
                        table("builder_effects").c.item_id == iid
                    )
                ).mappings()
            ]
            decisions = [
                dict(x)
                for x in db.execute(
                    select(table("builder_decisions"))
                    .where(table("builder_decisions").c.item_id == iid)
                    .order_by(table("builder_decisions").c.created)
                ).mappings()
            ]
        visible = []
        for r in results:
            if r["receipt"]:
                try:
                    base = self.native.binding(p)[r["service"]]["public_url"]
                except HTTPException:
                    base = None
                visible.append(
                    {
                        "service": r["service"],
                        "state": r["state"],
                        "url": base + r["receipt"]["path"] if base else None,
                    }
                )
        return {
            "id": iid,
            "revision": v["revision"],
            "state": item["state"],
            "spec": v["spec"],
            "plan_hash": v["hash"],
            "results": visible,
            "simulation": next(
                (
                    d["evidence"]
                    for d in reversed(decisions)
                    if d["action"] == "simulated" and d["plan_hash"] == v["hash"]
                ),
                None,
            ),
        }

    def edit(self, p, iid, revision, data):
        need(p, "builder.write")
        with self.store.engine.begin() as db:
            lock(db)
            item = self.owned(db, p, iid)
            v = self.latest(db, iid)
            if item["revision"] != revision or item["state"] not in {
                "DRAFT",
                "SIMULATED",
                "APPROVED",
            }:
                raise HTTPException(409, "version_conflict")
            if db.scalar(
                select(table("builder_effects").c.id).where(
                    table("builder_effects").c.item_id == iid
                )
            ):
                raise HTTPException(409, "native_effects_exist")
            try:
                spec = validate(data)
            except (TypeError, ValueError):
                raise HTTPException(422, "invalid_builder_spec") from None
            for step in spec["steps"]:
                clean(step["body"])
                clean(step["subject"])
            clean(spec["title"])
            nv = self.version(db, item, spec, v["generation_jobs"], "DRAFT")
            self.event(db, p, item, nv, "edited")
        return {"revision": nv["revision"], "state": "DRAFT"}

    def simulation(self, p, iid, revision):
        need(p, "builder.write")
        with self.store.engine.begin() as db:
            lock(db)
            item = self.owned(db, p, iid)
            v = self.latest(db, iid)
            if item["revision"] != revision or item["state"] not in {
                "DRAFT",
                "SIMULATED",
            }:
                raise HTTPException(409, "version_conflict")
            try:
                result = simulate(v["spec"])
            except (ValueError, TypeError):
                raise HTTPException(422, "invalid_builder_spec") from None
            self.event(db, p, item, v, "simulated", result)
            db.execute(
                update(table("builder_items"))
                .where(table("builder_items").c.id == iid)
                .values(state="SIMULATED")
            )
        return result

    async def approve(self, p, iid, revision):
        need(p, "hub.manage")
        need(p, "builder.write")
        with self.store.engine.connect() as db:
            item = dict(self.owned(db, p, iid))
            v = dict(self.latest(db, iid))
            if item["revision"] != revision or item["state"] != "SIMULATED":
                raise HTTPException(409, "simulate_current_plan")
        binding_hash = digest(self.native.binding(p))
        for service in ["signal", "voronka"]:
            c = await self.native.call(
                p, service, "capabilities", "check-" + iid, v["hash"], {}
            )
            if (
                c.get("contract") != "g3-inactive-email-1"
                or c.get("send") is not False
                or c.get("activate") is not False
            ):
                raise HTTPException(409, "native_capability_mismatch")
        with self.store.engine.begin() as db:
            lock(db)
            item = self.owned(db, p, iid)
            current = self.latest(db, iid)
            head = self.control.ensure(db, p)
            if (
                item["revision"] != revision
                or item["state"] != "SIMULATED"
                or head["epoch"] != item["epoch"]
            ):
                raise HTTPException(409, "plan_or_policy_changed")
            self.event(
                db,
                p,
                item,
                current,
                "approved",
                {"binding_hash": binding_hash, "scopes": list(p.grants or (p.scope,))},
            )
            db.execute(
                update(table("builder_items"))
                .where(table("builder_items").c.id == iid)
                .values(state="APPROVED")
            )
        return {"state": "APPROVED"}

    async def execute(self, p, iid, revision, compensate=False):
        need(p, "hub.manage")
        need(p, "builder.write")
        for service in ["voronka", "signal"] if compensate else ["signal", "voronka"]:
            with self.store.engine.begin() as db:
                lock(db)
                item = self.owned(db, p, iid)
                v = self.latest(db, iid)
                head = self.control.ensure(db, p)
                decision = (
                    db.execute(
                        select(table("builder_decisions"))
                        .where(
                            table("builder_decisions").c.item_id == iid,
                            table("builder_decisions").c.action == "approved",
                            table("builder_decisions").c.plan_hash == v["hash"],
                        )
                        .order_by(table("builder_decisions").c.created.desc())
                        .limit(1)
                    )
                    .mappings()
                    .first()
                )
                if (
                    not compensate
                    and db.scalar(select(jobs.c.state).where(jobs.c.id == iid))
                    == "CANCELLED"
                ):
                    raise HTTPException(409, "builder_cancelled")
                if (
                    item["revision"] != revision
                    or item["state"]
                    not in (
                        {"PARTIAL", "BLOCKED", "SAVED", "CANCELLED"}
                        if compensate
                        else {"APPROVED", "PARTIAL", "BLOCKED", "SAVED"}
                    )
                    or not decision
                ):
                    raise HTTPException(409, "approval_required")
                if not compensate and (
                    item["epoch"] != head["epoch"]
                    or decision["evidence"]["binding_hash"]
                    != digest(self.native.binding(p))
                    or decision["evidence"]["scopes"] != list(p.grants or (p.scope,))
                ):
                    raise HTTPException(409, "approval_stale")
                effect = (
                    db.execute(
                        select(table("builder_effects")).where(
                            table("builder_effects").c.item_id == iid,
                            table("builder_effects").c.service == service,
                        )
                    )
                    .mappings()
                    .first()
                )
                if compensate and not effect:
                    continue
                if (
                    effect
                    and effect["state"] == "RUNNING"
                    and effect["lease_until"] > time.time()
                ):
                    raise HTTPException(409, "effect_busy")
                if effect and (
                    effect["state"] == "COMPENSATED"
                    or not compensate
                    and effect["state"] == "VERIFIED"
                ):
                    continue
                key = "builder-" + iid + "-" + str(revision) + "-" + service
                if not effect:
                    effect = {
                        "id": uid(),
                        "item_id": iid,
                        "revision": revision,
                        "service": service,
                        "operation_key": key,
                        "state": "RUNNING",
                        "lease_until": time.time() + 30,
                        "receipt": None,
                        "created": time.time(),
                    }
                    db.execute(insert(table("builder_effects")).values(**effect))
                else:
                    db.execute(
                        update(table("builder_effects"))
                        .where(table("builder_effects").c.id == effect["id"])
                        .values(state="RUNNING", lease_until=time.time() + 30)
                    )
            try:
                # Readback FIRST even after a timeout: native receipt and draft commit atomically.
                receipt = await self.native.call(
                    p, service, "lookup", key, v["hash"], {}
                )
                if not receipt and not compensate:
                    payload = v["spec"]
                    if service == "voronka":
                        with self.store.engine.connect() as db:
                            signal = db.scalar(
                                select(table("builder_effects").c.receipt).where(
                                    table("builder_effects").c.item_id == iid,
                                    table("builder_effects").c.service == "signal",
                                    table("builder_effects").c.state == "VERIFIED",
                                )
                            )
                        if not signal or not signal.get("objects"):
                            raise HTTPException(409, "signal_receipt_required")
                        payload = {"spec": v["spec"], "signal": signal["objects"]}
                    await self.native.call(
                        p, service, "create", key, v["hash"], payload
                    )
                    receipt = await self.native.call(
                        p, service, "lookup", key, v["hash"], {}
                    )
                    if not receipt:
                        raise HTTPException(503, "native_readback_pending")
                if compensate and receipt:
                    receipt = await self.native.call(
                        p, service, "compensate", key, v["hash"], {}
                    )
                if receipt and receipt.get("plan_hash") != v["hash"]:
                    raise HTTPException(409, "receipt_mismatch")
                with self.store.engine.begin() as db:
                    lock(db)
                    current = self.owned(db, p, iid)
                    db.execute(
                        update(table("builder_effects"))
                        .where(table("builder_effects").c.id == effect["id"])
                        .values(
                            state="COMPENSATED" if compensate else "VERIFIED",
                            receipt=receipt,
                            lease_until=0,
                        )
                    )
                    self.event(
                        db,
                        p,
                        current,
                        v,
                        "effect_verified",
                        {"service": service, "compensated": compensate},
                    )
            except HTTPException:
                with self.store.engine.begin() as db:
                    db.execute(
                        update(table("builder_effects"))
                        .where(table("builder_effects").c.id == effect["id"])
                        .values(state="UNKNOWN", lease_until=0)
                    )
                    db.execute(
                        update(table("builder_items"))
                        .where(
                            table("builder_items").c.id == iid,
                            table("builder_items").c.state != "CANCELLED",
                        )
                        .values(state="PARTIAL")
                    )
                raise
        with self.store.engine.begin() as db:
            lock(db)
            item = self.owned(db, p, iid)
            v = self.latest(db, iid)
            if item["state"] == "CANCELLED" and not compensate:
                raise HTTPException(409, "builder_cancelled")
            state = "COMPENSATED" if compensate else "SAVED"
            db.execute(
                update(table("builder_items"))
                .where(table("builder_items").c.id == iid)
                .values(state=state)
            )
            db.execute(update(jobs).where(jobs.c.id == iid).values(state="COMPLETED"))
            self.event(db, p, item, v, state.lower())
        return await self.get(p, iid)

    def cancel(self, p, iid):
        need(p, "builder.write")
        with self.store.engine.begin() as db:
            lock(db)
            item = self.owned(db, p, iid)
            v = self.latest(db, iid)
            db.execute(
                update(table("builder_items"))
                .where(table("builder_items").c.id == iid)
                .values(state="CANCELLED")
            )
            db.execute(update(jobs).where(jobs.c.id == iid).values(state="CANCELLED"))
            self.event(
                db,
                p,
                item,
                v,
                "cancelled",
                {
                    "sent_messages": 0,
                    "note": "Saved drafts are not deleted; compensate separately.",
                },
            )
        return {"state": "CANCELLED"}
