"""PostgreSQL role/migration acceptance; only disposable CI databases are allowed."""
import os
import unittest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from hub.db import Store


@unittest.skipUnless(os.getenv("G4_PG_TEST") == "1", "isolated PostgreSQL CI only")
class PostgresTests(unittest.TestCase):
    def test_additive_schema_and_runtime_cannot_rewrite_evidence(self):
        admin_url = os.environ["G4_PG_ADMIN_URL"]
        runtime_url = os.environ["G4_PG_RUNTIME_URL"]
        if not admin_url.endswith("/hub_g4_ci") or not runtime_url.endswith("/hub_g4_ci"):
            self.fail("disposable database required")
        admin = create_engine(admin_url)
        try:
            with admin.begin() as db:
                db.execute(text("CREATE ROLE hub_runtime LOGIN PASSWORD 'synthetic-ci-only'"))
            store = Store(admin_url)
            store.migrate()
            with admin.begin() as db:
                db.execute(text("UPDATE hub_schema_versions SET version='g3_0003'"))
                db.execute(text("INSERT INTO hub_conversations(id,workspace,actor,scope,version,created) VALUES('fixture','test','owner','signal:brand',0,1)"))
            store.migrate()
            store.ready()
            runtime = create_engine(runtime_url)
            try:
                with runtime.begin() as db:
                    self.assertTrue(db.scalar(text("SELECT has_table_privilege(current_user,'hub_authoring_requests','INSERT')")))
                    self.assertFalse(db.scalar(text("SELECT has_table_privilege(current_user,'hub_authoring_requests','UPDATE')")))
                    self.assertFalse(db.scalar(text("SELECT has_table_privilege(current_user,'hub_authoring_requests','DELETE')")))
                    self.assertTrue(db.scalar(text("SELECT has_table_privilege(current_user,'hub_worker_health','UPDATE')")))
                    db.execute(text("INSERT INTO hub_pilot_reports(id,workspace,actor,scope,created,report,hash) VALUES('report','test','owner','signal:brand',1,'{}','fixture')"))
                    db.execute(text("INSERT INTO hub_pilot_slots(workspace,actor,scope,next_allowed) VALUES('test','owner','signal:brand',60)"))
                    db.execute(text("UPDATE hub_pilot_slots SET next_allowed=0"))
                for sql in ("UPDATE hub_pilot_reports SET hash='forged'",
                            "DELETE FROM hub_pilot_reports",
                            "DROP TABLE hub_pilot_reports"):
                    with self.subTest(sql=sql):
                        with self.assertRaises(DBAPIError):
                            with runtime.begin() as db:
                                db.execute(text(sql))
                with admin.connect() as db:
                    self.assertEqual(db.scalar(text("SELECT count(*) FROM hub_conversations WHERE id='fixture'")), 1)
                    self.assertEqual(db.scalar(text("SELECT hash FROM hub_pilot_reports WHERE id='report'")), "fixture")
            finally:
                runtime.dispose()
                store.engine.dispose()
        finally:
            admin.dispose()
