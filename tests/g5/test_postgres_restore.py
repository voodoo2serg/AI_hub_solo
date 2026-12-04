"""Actual pg_dump/pg_restore inside the disposable GitHub service container only."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from hub.backup_bundle import pack,unpack


@unittest.skipUnless(os.getenv('G5_PG_RESTORE_TEST')=='1','isolated CI PostgreSQL only')
class RestoreTests(unittest.TestCase):
    def test_encrypted_backup_restores_actual_database_and_originals(self):
        container=os.environ['G5_PG_CONTAINER']
        self.assertEqual(os.getenv('GITHUB_ACTIONS'),'true')
        self.assertRegex(container,r'^[a-f0-9]{12,64}$')
        def run(args,data=None):
            p=subprocess.run(['docker','exec','-i',container,*args],input=data,capture_output=True,timeout=30)
            self.assertEqual(p.returncode,0,p.stderr.decode(errors='replace')[-1000:])
            return p.stdout
        def sql(database,text):
            return run(['psql','-U','postgres','-d',database,'-v','ON_ERROR_STOP=1','-At'],text.encode()).decode().strip()
        self.assertEqual(sql('hub_g4_ci','SELECT version FROM hub_schema_versions;'),'g5_0005')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);private=root/'private';private.mkdir();objects=root/'objects';objects.mkdir()
            (private/'flags.json').write_text(json.dumps({'enabled':False}))
            (private/'keyring.json').write_text('synthetic-keyring')
            (objects/'encrypted-original').write_bytes(b'synthetic-encrypted-object')
            dump=root/'database.dump';dump.write_bytes(run(['pg_dump','-U','postgres','-d','hub_g4_ci','-Fc']))
            archive=root/'backup.hub';key=b'a'*32
            pack(archive,dump,private,objects,key,'a'*40)
            destination=root/'restored';destination.mkdir();unpack(archive,destination,key)
            sql('postgres','CREATE DATABASE hub_g5_restore;')
            run(['pg_restore','-U','postgres','-d','hub_g5_restore','--no-owner','--no-acl'],(destination/'database.dump').read_bytes())
            self.assertEqual(sql('hub_g5_restore',"SELECT count(*) FROM hub_conversations WHERE id='fixture';"),'1')
            self.assertEqual(sql('hub_g5_restore',"SELECT hash FROM hub_pilot_reports WHERE id='report';"),'fixture')
            self.assertEqual(sql('hub_g5_restore','SELECT version FROM hub_schema_versions;'),'g5_0005')
            self.assertEqual((destination/'objects/encrypted-original').read_bytes(),b'synthetic-encrypted-object')
            self.assertEqual(json.loads((destination/'private/flags.json').read_text()),{'enabled':False})
