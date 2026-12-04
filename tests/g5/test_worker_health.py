import importlib.util
import unittest
from pathlib import Path
from sqlalchemy import update
from hub.control import table
from hub.worker_health import beat,status
spec=importlib.util.spec_from_file_location('health_core',Path(__file__).parents[1]/'g2/test_core.py')
core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)


class WorkerHealthTests(unittest.TestCase):
    setUp=core.CoreTests.setUp
    tearDown=core.CoreTests.tearDown

    def test_api_readiness_does_not_mask_missing_worker(self):
        self.assertEqual(self.client.get('/health/ready').status_code,200)
        self.assertEqual(self.client.get('/health/worker').status_code,503)
        beat(self.app.state.store,'ready')
        self.assertEqual(self.client.get('/health/worker').status_code,200)

    def test_stale_or_degraded_worker_is_not_healthy(self):
        beat(self.app.state.store,'degraded')
        self.assertEqual(self.client.get('/health/worker').status_code,503)
        beat(self.app.state.store,'disabled')
        self.assertEqual(status(self.app.state.store),{'status':'disabled'})
        with self.app.state.store.engine.begin() as db:db.execute(update(table('worker_health')).values(seen=0))
        self.assertEqual(self.client.get('/health/worker').status_code,503)
