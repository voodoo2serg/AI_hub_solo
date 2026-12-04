"""Read-only, bounded diagnostics. A report never grants approval or enables delivery."""
import asyncio
import json
import time
import uuid
from collections import Counter

import httpx
from fastapi import HTTPException
from sqlalchemy import insert, select, update

from hub.control import digest, lock, need, table
from hub.db import conversations, jobs, uid

PROFILE = "g4-pilot-preflight-1"
CONTRACT = "g3-inactive-email-1"
DEFERRED = (
    ("email_delivery", "Доставка писем", "Signal / оператор"),
    ("telegram_delivery", "Доставка Telegram", "Signal / оператор"),
    ("test_payment", "Тестовая оплата", "CRM / оператор"),
    ("lms_access", "Выдача и отзыв доступа к курсу", "LMS / оператор"),
    ("sso_login", "Вход слушателя и приглашение", "SSO / оператор"),
    ("backup_restore", "Восстановление из резервной копии", "Администратор"),
    ("load", "Нагрузка и время ответа", "Администратор"),
)
CODES = {
    "builder_connections_required": ("not_configured", "Подключите тестовые проекты CRM и Signal."),
    "native_builder_denied": ("access_or_connection", "Проверьте права сотрудника и подключение сервиса."),
    "native_builder_unavailable": ("unavailable", "Проверьте доступность сервиса и повторите проверку."),
    "builder_receipt_limit": ("invalid_response", "Передайте ошибку разработчику."),
    "invalid_native_receipt": ("invalid_response", "Передайте ошибку разработчику."),
}


def check(key, title, status, evidence, action=None, owner="Администратор"):
    return {"key": key, "title": title, "status": status, "evidence": evidence,
            "action": action, "owner": owner}


async def local_model(settings):
    """Fixed admitted endpoint, no generation, no redirects or environment proxy."""
    settings.validate()
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                timeout=httpx.Timeout(4, connect=2)) as client:
        async with client.stream("GET", settings.ollama_url.rstrip("/") + "/api/tags") as response:
            response.raise_for_status()
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                raw.extend(chunk)
                if len(raw) > 32768:
                    raise ValueError("model_manifest_limit")
    value = json.loads(raw)
    if not isinstance(value, dict) or not isinstance(value.get("models"), list):
        raise ValueError("invalid_model_manifest")
    return any(x.get("name") == settings.model and
               str(x.get("digest", "")).removeprefix("sha256:") ==
               settings.model_digest.removeprefix("sha256:")
               for x in value.get("models", []) if isinstance(x, dict))


class Pilot:
    def __init__(self, runtime, builder):
        self.runtime = runtime
        self.store = runtime.store
        self.control = runtime.control
        self.builder = builder
        self.model_probe = local_model

    def authorize(self, p):
        need(p, "hub.manage")
        need(p, "inspect")

    def owned(self, db, p, rid):
        try:
            if str(uuid.UUID(rid)) != rid:
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(404, "pilot_report_not_found") from None
        t = table("pilot_reports")
        row = db.execute(select(t).where(
            t.c.id == rid, t.c.workspace == p.workspace, t.c.actor == p.actor,
            t.c.scope.in_(p.grants or (p.scope,)),
        )).mappings().first()
        if not row:
            raise HTTPException(404, "pilot_report_not_found")
        return row

    def listing(self, p, data):
        self.authorize(p)
        if set(data) - {"before"}:
            raise HTTPException(422, "invalid_request")
        t = table("pilot_reports")
        query = select(t.c.id, t.c.created, t.c.hash).where(
            t.c.workspace == p.workspace, t.c.actor == p.actor,
            t.c.scope.in_(p.grants or (p.scope,)))
        before = data.get("before")
        with self.store.engine.connect() as db:
            if before is not None:
                cursor = self.owned(db, p, before)
                query = query.where((t.c.created < cursor["created"]) |
                                    ((t.c.created == cursor["created"]) & (t.c.id < before)))
            rows = [dict(x) for x in db.execute(query.order_by(
                t.c.created.desc(), t.c.id.desc()).limit(21)).mappings()]
        return {"items": rows[:20], "has_more": len(rows) > 20,
                "before": rows[19]["id"] if len(rows) > 20 else None}

    def get(self, p, rid, data):
        self.authorize(p)
        if data:
            raise HTTPException(422, "invalid_request")
        with self.store.engine.begin() as db:
            row = self.owned(db, p, rid)
            if digest(row["report"]) != row["hash"]:
                raise HTTPException(503, "pilot_report_integrity")
            self.control.emit(db, p, "pilot.report_viewed", rid)
            return {"id": row["id"], "created": row["created"],
                    "hash": row["hash"], "report": row["report"]}

    async def probe_service(self, p, service, binding_hash):
        try:
            if digest(self.builder.native.binding(p)) != binding_hash:
                raise HTTPException(409, "plan_or_policy_changed")
            result = await asyncio.wait_for(self.builder.native.call(
                p, service, "capabilities", "preflight-" + uid(), "0" * 64, {}), timeout=4)
            valid = (isinstance(result, dict) and result.get("contract") == CONTRACT
                     and result.get("activate") is False and result.get("send") is False)
            return check(service, "Signal" if service == "signal" else "CRM",
                         "PASS" if valid else "FAIL",
                         {"contract_matches": valid, "observation": "authenticated_capabilities"},
                         None if valid else "Обновите подключённые сервисы до совместимых версий.")
        except HTTPException as error:
            category, action = CODES.get(str(error.detail),
                ("version_or_policy_changed", "Обновите подключения и повторите проверку."))
            return check(service, "Signal" if service == "signal" else "CRM", "BLOCKED",
                         {"category": category}, action)
        except (ValueError, TypeError, KeyError, OSError, asyncio.TimeoutError):
            return check(service, "Signal" if service == "signal" else "CRM", "BLOCKED",
                         {"category": "invalid_configuration"}, "Проверьте подключение сервиса.")

    async def run(self, p, data):
        self.authorize(p)
        if set(data) - {"builder_id"}:
            raise HTTPException(422, "invalid_request")
        iid = data.get("builder_id")
        if iid is not None:
            try:
                if str(uuid.UUID(iid)) != iid:
                    raise ValueError()
            except (ValueError, TypeError, AttributeError):
                raise HTTPException(422, "invalid_request") from None
        now = time.time()
        with self.store.engine.begin() as db:
            lock(db)
            config, epoch = self.control.config(db, p)
            # Owner/scope checks precede any network call. No title/text is copied.
            item = dict(self.builder.owned(db, p, iid)) if iid else None
            version = dict(self.builder.latest(db, iid)) if iid else None
            slots = table("pilot_slots")
            identity = (slots.c.workspace == p.workspace, slots.c.actor == p.actor,
                        slots.c.scope == p.scope)
            last = db.scalar(select(slots.c.next_allowed).where(*identity))
            if last is not None and now < last:
                raise HTTPException(429, "pilot_check_too_frequent")
            if last is None:
                db.execute(insert(slots).values(workspace=p.workspace, actor=p.actor,
                    scope=p.scope, next_allowed=now + 60))
            else:
                db.execute(update(slots).where(*identity).values(next_allowed=now + 60))
            # Scope and actor isolation applies even to numerical aggregates.
            rows = list(db.execute(select(jobs.c.state, jobs.c.kind, jobs.c.lease_until)
                .join(conversations).where(conversations.c.workspace == p.workspace,
                    conversations.c.actor == p.actor,
                    conversations.c.scope.in_(p.grants or (p.scope,)))
                .order_by(jobs.c.created.desc()).limit(201)).mappings())
        checks = []
        self.store.ready()
        checks.append(check("database", "База Hub", "PASS",
                            {"schema": "g4_0004", "observation": "schema_read"}))
        spec = config["spec"]
        from hub.openrouter import MODELS
        policy_ok = ((spec.get("local_only") is True and spec.get("external_enabled") is False or spec.get("fixed_model") in MODELS and spec.get("external_enabled") is True and spec.get("mode")=="free-only" and spec.get("local_only") is False) and spec.get("paid_enabled") is False
                     and spec.get("budget_minor") == 0)
        checks.append(check("policy", "Разрешённые модели без платных вызовов",
                            "PASS" if policy_ok else "FAIL",
                            {"local_only": spec.get("local_only") is True,"external_enabled":spec.get("external_enabled") is True,"zero_budget":spec.get("budget_minor")==0}, None if policy_ok else "Остановите пилот. Проверьте настройки."))
        checks.append(check("workspace", "Помощник включён для проекта",
                            "PASS" if spec.get("enabled") is True else "BLOCKED",
                            {"enabled": spec.get("enabled") is True},
                            None if spec.get("enabled") is True else "Включите помощника в настройках проекта."))
        try:
            route=self.runtime.settings.for_model(spec['fixed_model'])
            if route.external:
                from hub.openrouter import check as probe
            else:probe=self.model_probe
            admitted = await asyncio.wait_for(probe(route), timeout=5)
            checks.append(check("model", "Выбранная модель",
                                "PASS" if admitted is True else "FAIL",
                                {"digest_matches": admitted is True, "generation_tested": False},
                                None if admitted is True else "Проверьте установленную версию модели."))
        except (httpx.HTTPError, ValueError, TypeError, KeyError, OSError, asyncio.TimeoutError):
            checks.append(check("model", "Локальная модель", "BLOCKED",
                                {"category": "manifest_unavailable", "generation_tested": False},
                                "Проверьте локальный сервис модели. Повторите проверку."))
        try:
            need(p, "builder.write")
            binding_hash = digest(self.builder.native.binding(p))
        except HTTPException:
            binding_hash = None
        if binding_hash:
            # Sequential bounded requests avoid an unnecessary burst on native services.
            for service in ("signal", "voronka"):
                checks.append(await self.probe_service(p, service, binding_hash))
        else:
            for service, title in (("signal", "Signal"), ("voronka", "CRM")):
                checks.append(check(service, title, "BLOCKED", {"category": "connection_or_rights"},
                                    "Подключите тестовые проекты и проверьте права сотрудника."))
        sample = rows[:200]
        expired = sum(x["state"] == "RUNNING" and x["lease_until"] < now for x in sample)
        counts = dict(Counter(x["state"] for x in sample))
        checks.append(check("queue", "Задания в выбранном проекте",
                            "BLOCKED" if expired else "PASS",
                            {"sample_limit": 200, "truncated": len(rows) > 200,
                             "states": counts, "expired_running_leases": expired},
                            "Откройте задания и проверьте восстановление worker." if expired else None))
        if item:
            checks.append(check("builder", "Версия выбранной цепочки",
                "PASS" if item["state"] in {"SAVED", "COMPENSATED"} else "BLOCKED",
                {"state": item["state"], "revision": item["revision"],
                 "plan_hash": version["hash"]},
                None if item["state"] in {"SAVED", "COMPENSATED"} else
                "Завершите подготовку или восстановление цепочки в конструкторе."))
            with self.store.engine.connect() as db:
                effects = [dict(x) for x in db.execute(select(table("builder_effects")).where(
                    table("builder_effects").c.item_id == iid,
                    table("builder_effects").c.revision == item["revision"])).mappings()]
            for service in ("signal", "voronka"):
                effect = next((x for x in effects if x["service"] == service), None)
                valid = False
                category = "not_saved"
                if effect and binding_hash:
                    try:
                        receipt = await asyncio.wait_for(self.builder.native.call(p, service, "lookup",
                            effect["operation_key"], version["hash"], {}), timeout=4)
                        expected_state = "compensated" if item["state"] == "COMPENSATED" else "draft"
                        valid = (isinstance(receipt, dict) and
                                 receipt.get("operation_key") == effect["operation_key"] and
                                 receipt.get("plan_hash") == version["hash"] and
                                 receipt.get("state") == expected_state)
                        category = "native_readback" if valid else "receipt_mismatch"
                    except asyncio.TimeoutError:
                        category = "unavailable"
                    except HTTPException as error:
                        category = "foreign_edit_or_access" if error.status_code == 409 else "unavailable"
                checks.append(check("object_" + service, "Черновик в " + ("CRM" if service == "voronka" else "Signal"),
                    "PASS" if valid else "BLOCKED", {"category": category},
                    None if valid else "Откройте цепочку. Сверьте права и изменения в сервисе. Не создавайте копию вслепую."))
        else:
            checks.append(check("builder", "Проверка сохранённой цепочки", "NOT_RUN",
                {"selected": False}, "Выберите сохранённую цепочку в конструкторе и проверьте её."))
        for key, title, owner in DEFERRED:
            checks.append(check(key, title, "DEFERRED",
                {"reason": "owner_decision_after_g5_and_deployment", "tested": False},
                "Проверить при запуске полного тестирования.", owner))
        statuses = Counter(x["status"] for x in checks)
        report = {"schema": 1, "profile": PROFILE, "started": now,
                  "finished": time.time(), "config_revision": config["revision"], "epoch": epoch,
                  "builder_id": iid, "preflight": "PASS" if all(
                      x["status"] == "PASS" for x in checks if x["status"] != "DEFERRED") else "BLOCKED",
                  "release_gate": "NOT_RUN", "release_authorized": False,
                  "counts": dict(statuses), "checks": checks,
                  "limits": {"model_generation_tested": False, "business_sends": 0,
                             "external_models": spec.get("external_enabled") is True, "retention": "until_deletion_request",
                             "live_pilot": "deferred_after_g5_and_deployment"}}
        rid = uid()
        with self.store.engine.begin() as db:
            lock(db)
            current, current_epoch = self.control.config(db, p)
            if current_epoch != epoch or current["id"] != config["id"]:
                raise HTTPException(409, "plan_or_policy_changed")
            if binding_hash is not None and digest(self.builder.native.binding(p)) != binding_hash:
                raise HTTPException(409, "plan_or_policy_changed")
            if iid:
                current_item = self.builder.owned(db, p, iid)
                if current_item["revision"] != item["revision"] or current_item["state"] != item["state"]:
                    raise HTTPException(409, "plan_or_policy_changed")
            db.execute(insert(table("pilot_reports")).values(id=rid, workspace=p.workspace,
                actor=p.actor, scope=p.scope, created=report["finished"], report=report, hash=digest(report)))
            db.execute(update(slots).where(*identity).values(next_allowed=time.time() + 5))
            self.control.emit(db, p, "pilot.report_created", rid, {"preflight": report["preflight"]})
        return {"id": rid, "created": report["finished"], "hash": digest(report), "report": report}
