"""Builder regression tests. Model tasks use the same Runtime as the original chat."""

import asyncio
import copy
import importlib.util
import unittest
import uuid
from pathlib import Path

from fastapi import HTTPException
from hub.control import table
from hub.db import messages
from sqlalchemy import func, select

spec = importlib.util.spec_from_file_location(
    "core_fixture", Path(__file__).parents[1] / "g2" / "test_core.py"
)
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


class Native:
    def __init__(self):
        self.receipts = {}
        self.creates = []
        self.fail_after_commit = False
        self.modified = False
        self.denied = False

    def binding(self, p):
        return {
            "fixture": "dedicated synthetic binding",
            "signal": {"public_url": "https://signal.test"},
            "voronka": {"public_url": "https://crm.test"},
        }

    async def call(self, p, service, op, key, sha, payload):
        if self.denied:
            raise HTTPException(503, "native_actor_denied")
        if op == "capabilities":
            return {"contract": "g3-inactive-email-1", "activate": False, "send": False}
        if self.modified:
            raise HTTPException(409, "native_version_changed")
        if op == "lookup":
            return self.receipts.get(key)
        if op == "compensate":
            self.receipts[key]["state"] = "compensated"
            return self.receipts[key]
        self.creates.append((service, key, copy.deepcopy(payload)))
        self.receipts[key] = {
            "operation_key": key,
            "plan_hash": sha,
            "state": "draft",
            "path": "/objects/" + key,
            "objects": {
                "set_id": str(uuid.uuid4()),
                "documents": [str(uuid.uuid4()) for _ in payload["steps"]],
                "snapshots": [str(uuid.uuid4()) for _ in payload["steps"]],
                "title": payload["title"],
            }
            if service == "signal"
            else {"funnel_id": str(uuid.uuid4())},
        }
        if self.fail_after_commit:
            self.fail_after_commit = False
            raise HTTPException(503, "timeout_after_commit")
        return self.receipts[key]


class BuilderTests(unittest.TestCase):
    req = core.CoreTests.req
    op = core.CoreTests.op

    def setUp(self):
        core.CoreTests.setUp(self)
        self.p["caps"] = [*self.p["caps"], "builder.write"]
        self.b = self.app.state.workspace.builder
        self.native = Native()
        self.b.native = self.native

    def tearDown(self):
        core.CoreTests.tearDown(self)

    def build(self, count=2):
        r = self.op(
            "builder.create",
            {
                "request": "Учебная серия о коммуникациях",
                "count": count,
                "delay_seconds": 3600,
                "synthetic_confirmed": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        iid = r.json()["id"]
        for _ in range(20):
            value = self.op("builder.get", id=iid).json()
            if value["state"] != "GENERATING":
                break
            asyncio.run(self.app.state.runtime.once())
        self.assertEqual(value["state"], "DRAFT", value)
        return value

    def ready(self):
        value = self.build()
        r = self.op("builder.simulate", id=value["id"], rev=value["revision"])
        self.assertEqual(r.status_code, 200, r.text)
        r = self.op("builder.approve", id=value["id"], rev=value["revision"])
        self.assertEqual(r.status_code, 200, r.text)
        return value

    def test_request_ambiguity_and_forbidden_channels(self):
        r = self.op(
            "builder.create",
            {"request": "Сделай учебную серию писем", "synthetic_confirmed": True},
        ).json()
        self.assertTrue(r["needs_input"])
        self.assertEqual(len(r["questions"]), 2)
        r = self.op(
            "builder.create",
            {
                "request": "Отправь сейчас оплату в Telegram",
                "count": 1,
                "delay_seconds": 0,
                "synthetic_confirmed": True,
            },
        )
        self.assertEqual(r.status_code, 422)
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(
                db.scalar(select(func.count()).select_from(table("builder_items"))), 0
            )

    def test_shared_runtime_generation_simulation_approval_native_save(self):
        value = self.ready()
        self.assertEqual(len(self.provider.calls), 2)
        self.assertTrue(
            all(x["body"] == "Учебный ответ" for x in value["spec"]["steps"])
        )
        r = self.op("builder.execute", id=value["id"], rev=value["revision"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["state"], "SAVED")
        self.assertEqual(len(r.json()["results"]), 2)
        again = self.op("builder.execute", id=value["id"], rev=value["revision"])
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(len(self.native.creates), 2)
        with self.app.state.store.engine.connect() as db:
            cid = db.scalar(
                select(table("builder_items").c.conversation_id).where(
                    table("builder_items").c.id == value["id"]
                )
            )
            self.assertEqual(
                db.scalar(
                    select(func.count())
                    .select_from(messages)
                    .where(messages.c.conversation_id == cid)
                ),
                4,
            )

    def test_edit_invalidates_simulation_and_approval(self):
        value = self.ready()
        changed = copy.deepcopy(value["spec"])
        changed["steps"][0]["body"] = "Другая формулировка"
        r = self.op("builder.edit", changed, id=value["id"], rev=value["revision"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(
            self.op(
                "builder.execute", id=value["id"], rev=r.json()["revision"]
            ).status_code,
            409,
        )
        self.assertEqual(self.native.creates, [])

    def test_timeout_readback_does_not_duplicate_native_commit(self):
        value = self.ready()
        self.native.fail_after_commit = True
        self.assertEqual(
            self.op(
                "builder.execute", id=value["id"], rev=value["revision"]
            ).status_code,
            503,
        )
        self.assertEqual(
            self.op(
                "builder.execute", id=value["id"], rev=value["revision"]
            ).status_code,
            200,
        )
        self.assertEqual(len(self.native.creates), 2)

    def test_scope_role_and_policy_revocation(self):
        value = self.ready()
        other = {**self.p, "actor": "other"}
        self.assertEqual(
            self.op("builder.get", id=value["id"], p=other).status_code, 404
        )
        downgraded = {**self.p, "caps": ["chat", "builder.write"]}
        self.assertEqual(
            self.op(
                "builder.execute", id=value["id"], rev=value["revision"], p=downgraded
            ).status_code,
            403,
        )
        config = self.op("settings.get").json()
        self.op("settings.save", config["spec"], rev=config["revision"])
        self.assertEqual(
            self.op(
                "builder.execute", id=value["id"], rev=value["revision"]
            ).status_code,
            409,
        )
        self.assertEqual(self.native.creates, [])

    def test_cancel_blocks_effects_and_compensation_keeps_history(self):
        value = self.ready()
        self.op("builder.cancel", id=value["id"])
        self.assertEqual(
            self.op(
                "builder.execute", id=value["id"], rev=value["revision"]
            ).status_code,
            409,
        )
        second = self.ready()
        self.op("builder.execute", id=second["id"], rev=second["revision"])
        result = self.op("builder.compensate", id=second["id"], rev=second["revision"])
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["state"], "COMPENSATED")
        with self.app.state.store.engine.connect() as db:
            self.assertGreater(
                db.scalar(select(func.count()).select_from(table("builder_versions"))),
                0,
            )

    def test_native_foreign_edit_is_not_overwritten(self):
        value = self.ready()
        self.op("builder.execute", id=value["id"], rev=value["revision"])
        self.native.modified = True
        self.assertEqual(
            self.op(
                "builder.compensate", id=value["id"], rev=value["revision"]
            ).status_code,
            409,
        )

    def test_create_request_key_deduplicates_before_any_generation(self):
        data = {
            "request": "Учебные письма",
            "count": 1,
            "delay_seconds": 0,
            "synthetic_confirmed": True,
            "request_key": str(uuid.uuid4()),
        }
        a = self.op("builder.create", data)
        b = self.op("builder.create", data)
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(b.status_code, 200, b.text)
        self.assertEqual(a.json()["id"], b.json()["id"])
        self.assertTrue(b.json()["duplicate"])
        self.assertEqual(
            self.op("builder.create", {**data, "count": 2}).status_code, 409
        )
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(
                db.scalar(select(func.count()).select_from(table("builder_items"))), 1
            )



    def test_idle_builder_and_workflow_drafts_do_not_consume_model_queue(self):
        value=self.build(count=1)
        cid=self.req("POST","/v1/conversations",{}).json()["id"]
        for _ in range(4):
            response=self.op("jobs.create",{"conversation_id":cid,"operation_key":str(uuid.uuid4()),"steps":[{"key":"answer","operation":"agent.invoke","input":{"text":"Привет"},"depends_on":[]}]})
            self.assertEqual(response.status_code,200,response.text)
        response=self.req("POST","/v1/conversations/"+cid+"/messages",{"text":"Напиши приветствие","version":0,"request_key":"model-queue-isolation","synthetic_confirmed":True})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(value["state"],"DRAFT")



    def test_fake_simulation_executes_clock_and_registration_dedup(self):
        value=self.build(count=2)
        result=self.op("builder.simulate",id=value["id"],rev=value["revision"])
        self.assertEqual(result.status_code,200,result.text)
        report=result.json()
        self.assertEqual([x["at_seconds"] for x in report["cases"]["registration"]["events"]],[0,3600])
        self.assertEqual(report["cases"]["duplicate_registration"]["runs"],1)
        self.assertEqual(report["cases"]["duplicate_registration"]["duplicates"],1)
        self.assertEqual(report["cases"]["unsubscribe"]["events"],[])
        self.assertEqual(report["cases"]["payment"]["state"],"NOT_APPLICABLE")


if __name__ == "__main__":
    unittest.main()
