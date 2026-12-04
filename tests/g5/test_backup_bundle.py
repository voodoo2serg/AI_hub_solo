import json
import tempfile
import unittest
from pathlib import Path
from cryptography.exceptions import InvalidTag
from hub.backup_bundle import pack,unpack,safe_name


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.private=self.root/'private';self.private.mkdir()
        self.objects=self.root/'objects';self.objects.mkdir()
        (self.private/'flags.json').write_text(json.dumps({'enabled':False}))
        (self.private/'keyring.json').write_bytes(b'synthetic-encryption-keyring')
        (self.objects/'original').write_bytes(b'ciphertext-original')
        self.db=self.root/'db.dump';self.db.write_bytes(b'synthetic-database-export')
        self.backup=self.root/'copy.hub';self.destination=self.root/'restore';self.destination.mkdir()
        self.key=b'a'*32

    def tearDown(self):self.tmp.cleanup()

    def create(self):return pack(self.backup,self.db,self.private,self.objects,self.key,'a'*40)

    def test_roundtrip_contains_database_keyring_and_originals_disabled(self):
        report=self.create();self.assertTrue(report['encrypted'])
        self.assertNotIn(b'synthetic-encryption-keyring',self.backup.read_bytes())
        result=unpack(self.backup,self.destination,self.key)
        self.assertEqual(len(result['files']),4)
        self.assertEqual((self.destination/'database.dump').read_bytes(),self.db.read_bytes())
        self.assertEqual((self.destination/'objects/original').read_bytes(),b'ciphertext-original')
        self.assertEqual(json.loads((self.destination/'private/flags.json').read_text()),{'enabled':False})

    def test_wrong_key_never_creates_any_restored_file(self):
        self.create()
        with self.assertRaises(InvalidTag):unpack(self.backup,self.destination,b'b'*32)
        self.assertEqual(list(self.destination.iterdir()),[])

    def test_ciphertext_tamper_never_creates_any_restored_file(self):
        self.create();raw=bytearray(self.backup.read_bytes());raw[30]^=1;self.backup.write_bytes(raw)
        with self.assertRaises(InvalidTag):unpack(self.backup,self.destination,self.key)
        self.assertEqual(list(self.destination.iterdir()),[])

    def test_no_overwrite_of_backup_or_existing_restore(self):
        self.create();before=self.backup.read_bytes()
        with self.assertRaises(FileExistsError):self.create()
        self.assertEqual(self.backup.read_bytes(),before)
        (self.destination/'existing').write_text('keep')
        with self.assertRaises(ValueError):unpack(self.backup,self.destination,self.key)
        self.assertEqual((self.destination/'existing').read_text(),'keep')

    def test_enabled_flag_and_archive_escape_paths_are_rejected(self):
        (self.private/'flags.json').write_text(json.dumps({'enabled':True}))
        with self.assertRaises(ValueError):self.create()
        for name in ['../file','/root/key','private/../../secret','private\\key','C:/key','other/file']:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):safe_name(name)
