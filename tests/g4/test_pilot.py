"""G4 preflight checks real control flow, never invents live delivery evidence."""
import asyncio
import copy
import importlib.util
import json
import unittest
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, insert, select, update
from hub.auth import Principal
from hub.control import digest, table
from hub.db import conversations, jobs, messages, versions

spec = importlib.util.spec_from_file_location(
    "g3_fixture", Path(__file__).parents[1] / "g3" / "test_builder.py")
g3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g3)


class PilotTests(unittest.TestCase):
    req = g3.BuilderTests.req
    op = g3.BuilderTests.op
    build = g3.BuilderTests.build
    ready = g3.BuilderTests.ready

    def setUp(self):
        g3.BuilderTests.setUp(self)
        self.pilot = self.app.state.workspace.pilot
        self.probes = []
        self.native_calls = []
        original = self.native.call
        async def native(*args):
            self.native_calls.append(args[2])
            return await original(*args)
        self.native.call = native
        async def probe(settings):
            self.probes.append(settings.model_digest)
            return True
        self.pilot.model_probe = probe

    def tearDown(self):
        g3.BuilderTests.tearDown(self)

    def report(self, data=None):
        response = self.op("pilot.run", data)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def counts(self):
        with self.app.state.store.engine.connect() as db:
            return {t.name: db.scalar(select(func.count()).select_from(t))
                for t in (conversations, messages, jobs, table("builder_versions"),
                          table("builder_effects"), table("builder_decisions"))}

    def allow_again(self):
        with self.app.state.store.engine.begin() as db:
            db.execute(update(table("pilot_slots")).values(next_allowed=0))

    def test_scoped_report_is_immutable_retrievable_and_hashed(self):
        result = self.report()
        self.assertEqual(result["hash"], digest(result["report"]))
        fetched = self.op("pilot.get", id=result["id"])
        self.assertEqual(fetched.status_code, 200, fetched.text)
        self.assertEqual(fetched.json(), result)
        self.assertEqual(self.op("pilot.list").json()["items"][0]["id"], result["id"])
        self.allow_again()
        second = self.report()
        self.assertNotEqual(second["id"], result["id"])
        self.assertEqual(self.op("pilot.get", id=result["id"]).json(), result)

    def test_successful_capabilities_do_not_claim_live_gate_or_generation(self):
        report = self.report()["report"]
        self.assertEqual(report["release_gate"], "NOT_RUN")
        self.assertFalse(report["release_authorized"])
        self.assertFalse(report["limits"]["model_generation_tested"])
        deferred = [c for c in report["checks"] if c["status"] == "DEFERRED"]
        self.assertEqual(len(deferred), 7)
        self.assertTrue(all(c["evidence"]["tested"] is False for c in deferred))
        self.assertEqual(report["preflight"], "BLOCKED")  # no selected chain
        self.assertEqual(self.native_calls, ["capabilities", "capabilities"])
        self.assertEqual(len(self.provider.calls), 0)

    def test_preflight_has_no_model_or_business_mutations(self):
        before = self.counts()
        self.report()
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.native.creates, [])
        self.assertEqual(self.provider.calls, [])

    def test_all_operations_require_both_staff_capabilities(self):
        for caps in (["chat"], ["chat", "inspect"], ["chat", "hub.manage"]):
            principal = {**self.p, "caps": caps}
            for op in ("pilot.run", "pilot.list", "pilot.get"):
                with self.subTest(op=op, caps=caps):
                    self.assertEqual(self.op(op, id="missing", p=principal).status_code, 403)
        self.assertEqual(self.native_calls, [])

    def test_other_actor_cannot_get_or_page_through_report(self):
        report = self.report()
        other = {**self.p, "actor": "another"}
        self.assertEqual(self.op("pilot.get", id=report["id"], p=other).status_code, 404)
        self.assertEqual(self.op("pilot.list", p=other).json()["items"], [])
        self.assertEqual(self.op("pilot.list", {"before": report["id"]}, p=other).status_code, 404)

    def test_other_scope_and_workspace_cannot_read_report(self):
        report = self.report()
        binding = json.loads((self.root / "bindings").read_text())
        binding["signal"].update({"other": "workspace", "foreign": "another"})
        (self.root / "bindings").write_text(json.dumps(binding))
        for principal in ({**self.p, "scope": "other"},
                          {**self.p, "scope": "foreign", "workspace": "another"}):
            self.assertEqual(self.op("pilot.get", id=report["id"], p=principal).status_code, 404)
            self.assertEqual(self.op("pilot.list", p=principal).json()["items"], [])

    def test_foreign_builder_denied_before_any_probe(self):
        value = self.build(1)
        self.assertEqual(self.op("pilot.run", {"builder_id": value["id"]},
                                p={**self.p, "actor": "another"}).status_code, 404)
        self.assertEqual(self.probes, [])
        self.assertEqual(self.native_calls, [])

    def test_arbitrary_routes_credentials_and_false_live_evidence_rejected(self):
        for data in ({"url": "http://169.254.169.254"},
                     {"recipient": "somebody@example.test"},
                     {"smtp_password": "DO_NOT_STORE"},
                     {"live_pass": True}, {"builder_id": "../../secret"},
                     {"shell": "whoami"}, {"builder_id": True}):
            with self.subTest(data=data):
                self.assertEqual(self.op("pilot.run", data).status_code, 422)
        self.assertEqual(self.probes, [])
        with self.app.state.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(table("pilot_reports"))), 0)

    def test_missing_native_binding_does_not_hide_independent_checks(self):
        def missing(p):
            raise HTTPException(503, "builder_connections_required")
        self.native.binding = missing
        report = self.report()["report"]
        checks = {x["key"]: x for x in report["checks"]}
        self.assertEqual(checks["model"]["status"], "PASS")
        self.assertEqual(checks["database"]["status"], "PASS")
        self.assertEqual(checks["signal"]["status"], "BLOCKED")
        self.assertEqual(checks["voronka"]["status"], "BLOCKED")

    def test_model_outage_is_not_database_failure_and_secret_is_not_logged(self):
        async def fail(settings):
            raise ValueError("SECRET model diagnostic must never be copied")
        self.pilot.model_probe = fail
        response = self.report()
        checks = {x["key"]: x for x in response["report"]["checks"]}
        self.assertEqual(checks["model"]["status"], "BLOCKED")
        self.assertEqual(checks["database"]["status"], "PASS")
        self.assertNotIn("SECRET", json.dumps(response))

    def test_model_digest_mismatch_and_native_capability_mismatch_are_not_pass(self):
        async def mismatch(settings):
            return False
        self.pilot.model_probe = mismatch
        async def native(*args):
            return {"contract": "g3-inactive-email-1", "activate": True, "send": False,
                    "secret": "DO_NOT_COPY"}
        self.native.call = native
        result = self.report()
        checks = {x["key"]: x for x in result["report"]["checks"]}
        self.assertEqual(checks["model"]["status"], "FAIL")
        self.assertEqual(checks["signal"]["status"], "FAIL")
        self.assertNotIn("DO_NOT_COPY", json.dumps(result))

    def test_native_rights_revocation_is_blocked_without_writes(self):
        self.native.denied = True
        report = self.report()["report"]
        checks = {x["key"]: x for x in report["checks"]}
        self.assertEqual(checks["signal"]["status"], "BLOCKED")
        self.assertEqual(self.native.creates, [])

    def test_saved_chain_rechecks_native_receipts_without_execution(self):
        value = self.ready()
        self.op("builder.execute", id=value["id"], rev=value["revision"])
        before = self.counts()
        self.native_calls.clear()
        report = self.report({"builder_id": value["id"]})["report"]
        self.assertEqual(report["preflight"], "PASS")
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.native_calls, ["capabilities", "capabilities", "lookup", "lookup"])
        self.assertEqual(len(self.native.creates), 2)

    def test_foreign_native_edit_is_diagnostic_and_never_auto_repaired(self):
        value = self.ready()
        self.op("builder.execute", id=value["id"], rev=value["revision"])
        self.native.modified = True
        before = copy.deepcopy(self.native.receipts)
        report = self.report({"builder_id": value["id"]})["report"]
        self.assertEqual(report["preflight"], "BLOCKED")
        self.assertEqual(self.native.receipts, before)
        self.assertTrue(any(x["evidence"].get("category") == "foreign_edit_or_access"
                            for x in report["checks"]))

    def test_policy_change_while_probing_prevents_stale_snapshot(self):
        async def change(settings):
            config = self.op("settings.get").json()
            response = self.op("settings.save", config["spec"], rev=config["revision"])
            self.assertEqual(response.status_code, 200, response.text)
            return True
        self.pilot.model_probe = change
        self.assertEqual(self.op("pilot.run").status_code, 409)
        self.assertEqual(self.op("pilot.list").json()["items"], [])

    def test_cooldown_and_concurrent_checks_share_durable_lease(self):
        principal = Principal("owner", "workspace", "signal:brand", "signal",
                              tuple(self.p["caps"]), ("signal:brand",))
        async def probe(settings):
            await asyncio.sleep(.05)
            return True
        self.pilot.model_probe = probe
        async def concurrent():
            return await asyncio.gather(self.pilot.run(principal, {}),
                                        self.pilot.run(principal, {}), return_exceptions=True)
        results = asyncio.run(concurrent())
        self.assertEqual(sum(isinstance(x, dict) for x in results), 1)
        self.assertEqual([x.status_code for x in results if isinstance(x, HTTPException)], [429])
        self.assertEqual(self.op("pilot.run").status_code, 429)

    def test_tampered_snapshot_is_not_exported(self):
        row = self.report()
        with self.app.state.store.engine.begin() as db:
            db.execute(update(table("pilot_reports")).where(
                table("pilot_reports").c.id == row["id"]).values(hash="0" * 64))
        self.assertEqual(self.op("pilot.get", id=row["id"]).status_code, 503)

    def test_additive_g3_upgrade_keeps_history_and_reports(self):
        cid = self.req("POST", "/v1/conversations", {}).json()["id"]
        row = self.report()
        with self.app.state.store.engine.begin() as db:
            db.execute(update(versions).values(version="g3_0003"))
        self.app.state.store.migrate()
        self.assertEqual(self.req("GET", "/v1/conversations/" + cid).status_code, 200)
        self.assertEqual(self.op("pilot.get", id=row["id"]).status_code, 200)

    def test_report_pagination_has_stable_owner_scoped_cursor(self):
        first = self.report()
        with self.app.state.store.engine.begin() as db:
            for i in range(25):
                value = copy.deepcopy(first["report"])
                db.execute(insert(table("pilot_reports")).values(
                    id=str(__import__("uuid").uuid4()), workspace="workspace",
                    scope="signal:brand", actor="owner", created=first["created"] + i + 1,
                    report=value, hash=digest(value)))
        page = self.op("pilot.list").json()
        self.assertEqual(len(page["items"]), 20)
        self.assertTrue(page["has_more"])
        next_page = self.op("pilot.list", {"before": page["before"]}).json()
        self.assertEqual(len(next_page["items"]), 6)
        self.assertFalse(next_page["has_more"])
        self.assertFalse({x["id"] for x in page["items"]} & {x["id"] for x in next_page["items"]})


if __name__ == "__main__":
    unittest.main()
