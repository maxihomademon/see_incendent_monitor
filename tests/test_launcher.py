import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import launcher
from viewer.connection import ConnectionForm, SettingsStore


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/'rabbitmq.enc'
        self.key=Fernet.generate_key().decode()
        self.other=Fernet.generate_key().decode()
        self.env=self.root/'.env'
        self.env.write_text(f"VIEWER_KEY='{self.key}'\nRUTOLL_ADMIN_USER='previous'\n")
        self.saved=SettingsStore(self.path,self.key)
        self.target=ConnectionForm(host='broker',port=5672,login='user',password='test',
                                   vhost='/',exchange='events')
        self.saved.save(self.target)
        mock=patch.object(launcher,'docker',side_effect=self.run_tool)
        mock.start()
        self.addCleanup(mock.stop)
        output=contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__,None,None,None)

    def run_tool(self,args,error,stdin):
        self.assertNotIn(self.key,' '.join(args))
        self.assertIn('none',args)
        self.assertIn('never',args)
        self.assertEqual(args[-1],launcher.VOLUME_TOOL)
        code=args[-1].replace('/data/rabbitmq.enc',str(self.path))
        result=subprocess.run([sys.executable,'-c',code],text=True,input=stdin,capture_output=True)
        if result.returncode:
            raise launcher.Failure(error)
        self.assertNotIn(self.key,result.stdout)
        if not result.stdout.startswith('rabbitmq.enc.backup-'):
            self.assertIn('readonly',args[args.index('--mount')+1])
        return result.stdout.strip()

    def test_check_blocks_missing_or_different_key(self):
        with patch.object(launcher,'prompt',side_effect=AssertionError):
            for key in ('',self.other):
                with self.assertRaisesRegex(launcher.Failure,'--repair'):
                    launcher.check_settings(launcher.IMAGE,key,self.key,False)
            self.assertEqual(launcher.check_settings(launcher.IMAGE,self.key,'',False),(self.key,''))
        self.assertEqual(self.saved.read(),self.target)

    def test_restore_verified_key_only(self):
        with patch.object(launcher,'prompt',return_value=str(self.env)):
            self.assertEqual(launcher.check_settings(launcher.IMAGE,self.other,'',True),(self.key,''))
            self.env.write_text('VIEWER_KEY='+self.other)
            with self.assertRaises(launcher.Failure):
                launcher.check_settings(launcher.IMAGE,'','',True)
        with patch.object(launcher,'prompt',side_effect=AssertionError):
            self.assertEqual(launcher.check_settings(launcher.IMAGE,'',self.key,True),(self.key,''))
        self.assertEqual(self.saved.read(),self.target)

    def test_archive_preserves_history_and_requires_confirmation(self):
        db=self.root/'messages.db'
        db.write_bytes(b'journal')
        with patch.object(launcher,'prompt',side_effect=['','']):
            with self.assertRaises(launcher.Failure):
                launcher.check_settings(launcher.IMAGE,self.other,'',True)
        encrypted=self.path.read_bytes()
        with patch.object(launcher,'prompt',side_effect=['','ДА']):
            key,digest=launcher.check_settings(launcher.IMAGE,self.other,'',True)
        self.assertEqual(key,self.other)
        self.saved.save(self.target)
        with self.assertRaises(launcher.Failure):
            launcher.volume_tool(launcher.IMAGE,archive=digest)
        self.path.write_bytes(encrypted)
        name=launcher.volume_tool(launcher.IMAGE,archive=digest)
        self.assertEqual((self.root/name).read_bytes(),encrypted)
        self.assertEqual(launcher.volume_tool(launcher.IMAGE,key),'empty')
        self.assertEqual(db.read_bytes(),b'journal')

    def test_foreign_volume_is_refused(self):
        with patch.object(launcher,'docker',side_effect=[launcher.VOLUME,'[{"Labels":null}]']):
            with self.assertRaises(launcher.Failure):
                launcher.has_volume()
