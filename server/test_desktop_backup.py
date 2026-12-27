"""Offline backup drills against disposable SQLite stores and random credentials."""
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import os
import secrets
import tempfile
import unittest

from cryptography.exceptions import InvalidTag

import desktop_backup
from init_r55b_demo import initialize
from protection_r54 import NAMES, audit_head, lease, readonly
from secure_scoped_r56x import PortalAuth


class DesktopBackup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(os.umask, os.umask(0o077))
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.source = cls.root / 'trial'
        cls.source.mkdir(mode=0o700)
        roles = 'lecturer department student guardian audit control dean'.split()
        initialize(cls.source, {r + '-demo': secrets.token_urlsafe(24) for r in roles})
        auth = PortalAuth(cls.source / 'data' / 'auth.sqlite3')
        auth.log('department-demo', 'backup.drill', 'ok')
        cls.password = secrets.token_urlsafe(32)
        cls.bundle = desktop_backup.create(cls.source, cls.root / 'copies', cls.password)

    def test_verified_pair(self):
        self.assertEqual({f.relative_to(self.bundle).as_posix() for f in self.bundle.rglob('*')
                          if f.is_file()}, {'vault/key.vault', 'snapshot.madar'})
        target = self.root / 'new'
        desktop_backup.restore(self.bundle, target, self.password)
        self.assertEqual(list(target.iterdir()), [target / 'data'])
        for name in NAMES:
            with closing(readonly(self.source / 'data' / name)) as before, \
                 closing(readonly(target / 'data' / name)) as after:
                self.assertEqual(after.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
                if name == 'auth.sqlite3':
                    self.assertEqual(audit_head(before), audit_head(after))
                else:
                    self.assertTrue(list(before.iterdump()) == list(after.iterdump()))
        auth = PortalAuth(target / 'data' / 'auth.sqlite3')
        self.assertTrue(auth.verify()[0])
        self.assertEqual(auth.binding('dean-demo'), 'BYC-A-010')

    def test_existing_target_is_untouched(self):
        for target in (self.source, self.root / 'empty'):
            target.mkdir(exist_ok=True)
            previous = set(target.iterdir())
            with self.assertRaises(FileExistsError):
                desktop_backup.restore(self.bundle, target, self.password)
            self.assertEqual(set(target.iterdir()), previous)

    def test_incorrect_password_leaves_no_target(self):
        target = self.root / 'denied'
        with self.assertRaises(InvalidTag):
            desktop_backup.restore(self.bundle, target, secrets.token_urlsafe(32))
        self.assertFalse(target.exists())

    def test_reject_nested_artifacts(self):
        with self.assertRaises(ValueError):
            desktop_backup.create(self.source, self.source / 'data' / 'nested', self.password)
        with self.assertRaises(ValueError):
            desktop_backup.restore(self.bundle, self.bundle / 'nested', self.password)

    def test_busy_trial_leaves_no_bundle(self):
        parent = self.root / 'blocked'
        with lease(self.source / 'data'), self.assertRaises(RuntimeError):
            desktop_backup.create(self.source, parent, self.password)
        self.assertFalse(list(parent.iterdir()))

    def test_verification_failure_cleans_only_new_bundle(self):
        parent = self.bundle.parent
        previous = set(parent.iterdir())
        with patch.object(desktop_backup.vault, 'verify', return_value='different'):
            with self.assertRaisesRegex(ValueError, 'verification failed'):
                desktop_backup.create(self.source, parent, self.password)
        self.assertEqual(set(parent.iterdir()), previous)
