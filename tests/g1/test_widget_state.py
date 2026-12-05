from pathlib import Path
import shutil
import subprocess
import unittest

class WidgetStateTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node is required for the widget transition regression')
    def test_async_transitions_preserve_draft_and_settings(self):
        result=subprocess.run(['node',str(Path(__file__).with_name('copilot_state.mjs'))],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
