import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS=Path(__file__).parents[2]/'scripts'
sys.path.insert(0,str(SCRIPTS))
spec=importlib.util.spec_from_file_location('prepare_g5',SCRIPTS/'prepare_g5.py')
prepare=importlib.util.module_from_spec(spec);spec.loader.exec_module(prepare)


class PreparationTests(unittest.TestCase):
    def test_fresh_then_repeated_prepare_never_rotates_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);prepare.main(root)
            first={p.name:p.read_bytes() for p in (root/'.private').iterdir()}
            key=(root/'.recovery/backup.key').read_bytes()
            prepare.main(root)
            self.assertEqual({p.name:p.read_bytes() for p in (root/'.private').iterdir()},first)
            self.assertEqual((root/'.recovery/backup.key').read_bytes(),key)
            self.assertEqual(json.loads((root/'.private/flags.json').read_text()),{'enabled':False})

    def test_enabled_or_incomplete_deployment_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);prepare.main(root)
            flags=root/'.private/flags.json';flags.chmod(0o600);flags.write_text(json.dumps({'enabled':True}))
            with self.assertRaises(SystemExit):prepare.main(root)
            self.assertTrue(json.loads(flags.read_text())['enabled'])
