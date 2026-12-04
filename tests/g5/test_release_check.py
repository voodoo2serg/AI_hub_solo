import hashlib
import importlib.util
import tempfile
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('release_check',Path(__file__).parents[2]/'tools/release_check.py')
release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/'hub').mkdir();(self.root/'hub/source.py').write_bytes(b'source')
        self.value={'schema':1,'profile':'staff-local-synthetic','sources':{r:'a'*40 for r in release.REPOS},
            'images':{r:'sha256:'+'1'*64 for r in ['hub','signal','voronka','raga','ollama','postgres']},
            'model_digest':'sha256:'+'2'*64,'policy':dict(release.POLICY),'features':['chat'],
            'files':{'hub/source.py':hashlib.sha256(b'source').hexdigest()}}
    def tearDown(self):self.tmp.cleanup()
    def test_exact_pins_accept_only_closed_profile(self):self.assertEqual(release.validate(self.value,self.root),[])
    def test_paid_public_or_unpinned_release_is_blocked(self):
        self.value['policy']['paid']=True
        self.assertIn('policy_requires_separate_approval',release.validate(self.value,self.root))
        self.value['sources']['AI_hub_solo']='main'
        self.assertIn('pin_all_source_commits_after_merge',release.validate(self.value,self.root))
    def test_changed_files_and_path_escape_are_blocked(self):
        (self.root/'hub/source.py').write_bytes(b'changed')
        self.assertIn('content_changed:hub/source.py',release.validate(self.value,self.root))
        self.value['files']={'../secret':'0'*64}
        self.assertIn('unsafe_content_path',release.validate(self.value,self.root))
