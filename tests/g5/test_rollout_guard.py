import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('rollout_bridge',Path(__file__).parents[2]/'packages/host-bridge/bridge.py')
bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)


class RolloutTests(unittest.TestCase):
    def test_explicit_scope_ownership_does_not_depend_on_live_flag_or_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'bindings';path.write_text(json.dumps({'owned':'workspace'}))
            with patch.dict('os.environ',{'AI_HUB_ENABLED':'0','AI_HUB_BINDINGS_FILE':str(path)}):
                self.assertTrue(bridge.hub_manages_scope('owned'))
                self.assertFalse(bridge.hub_manages_scope('other'))
                path.write_text('broken')
                self.assertTrue(bridge.hub_manages_scope('owned'))
    def test_unconfigured_and_disabled_native_service_keeps_legacy_scope(self):
        with patch.dict('os.environ',{'AI_HUB_ENABLED':'0','AI_HUB_BINDINGS_FILE':''}):
            self.assertFalse(bridge.hub_manages_scope('other'))
