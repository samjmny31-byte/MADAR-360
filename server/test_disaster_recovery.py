"""Offline restart drills. Only storage transport is simulated. No external RPC."""
import hashlib
import json
import os
import secrets
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidTag

import academic_r57 as academic
import secure_scoped_r56x as server
from init_r55b_demo import initialize
from institutional import provision
from protection_r54 import NAMES, readonly
from vault_state import State


class Rehearsal(State):
    """In-memory compare-and-set with failures either side of the commit."""
    def __init__(self, root, remote):
        self.remote = remote
        self.failure = None
        super().__init__(root)

    def rpc(self, **fields):
        if fields:
            if fields['expected'] != self.remote['version']:
                raise RuntimeError('stale writer')
            if self.failure == 'before':
                raise TimeoutError('before write')
            self.remote.update(version=fields['expected'] + 1, data=fields['sealed'])
            if self.failure == 'after':
                raise TimeoutError('acknowledgement lost')
        return dict(self.remote)


def fingerprint(root):
    """Compare logical rows, including audit history, independently of SQLite pages."""
    result = {}
    for name in NAMES:
        with closing(readonly(root / 'data' / name)) as db:
            if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise AssertionError('SQLite integrity check failed')
            result[name] = hashlib.sha256('\n'.join(db.iterdump()).encode()).hexdigest()
    return result


def portals(root):
    def grants(name):
        return json.loads(Path(__file__).with_name(name + '_DEMO.json').read_text(encoding='utf8'))
    return (server.PortalAuth(root / 'data' / 'auth.sqlite3'),
            server.Academic(root / 'data' / 'review.sqlite3', grants('PILOT_GRANTS_R53B'),
                            connected_grants=grants('CONNECTED_GRANTS_R53C'),
                            attendance_grants=grants('ATTENDANCE_GRANTS_R55'),
                            grade_grants=grants('GRADE_GRANTS_R55B')))


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old_mask = os.umask(0o077)
        cls.addClassCleanup(os.umask, old_mask)
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.env = dict(STATE_KEY=secrets.token_hex(32), STATE_BOOTSTRAP='no',
                       STATE_HOST='a'*20 + '.supabase.co', STATE_TOKEN='test', STATE_PUBLIC='test')
        cls.seed = {'version': 0}
        with patch.dict(os.environ, cls.env | {'STATE_BOOTSTRAP': 'yes'}):
            vault = Rehearsal(cls.root / 'seed', cls.seed)
            if vault.load():
                raise AssertionError('Expected empty storage')
        initialize(vault.root, {r + '-demo': secrets.token_urlsafe(24)
                               for r in 'dean department student guardian control audit lecturer'.split()})
        auth, campus = portals(vault.root)
        provision(auth, secrets.token_urlsafe(24))
        # Run the usual schema initializers, without serving any clients.
        with server.make_secure_server(campus, auth):
            cls.baseline = fingerprint(vault.root)
        vault.save()

    def setUp(self):
        self.remote = dict(self.seed)

    def new(self, name, **overrides):
        with patch.dict(os.environ, self.env | overrides):
            return Rehearsal(self.root / self._testMethodName / name, self.remote)

    def restart(self, name):
        vault = self.new(name)
        with patch.dict(os.environ, self.env):
            self.assertTrue(vault.load())
        self.assertTrue((vault.root / 'data' / 'RESTORE_COMPLETE.json').exists())
        self.assertFalse((vault.root / 'data' / 'RESTORE_IN_PROGRESS').exists())
        self.assertFalse(vault.path.exists())
        return vault

    def propose(self, vault):
        auth, campus = portals(vault.root)
        user = dict(user='department-demo', assignment='BYC-A-031', role='operator', csrf='test')
        revision = academic.read(auth, campus, user)['revision']
        proposal = academic.change(auth, campus, user, dict(
            op='propose', section='PLT-SEC-1', date='2025-02-12', start='09:00',
            end='10:00', reason='synthetic recovery drill', revision=revision))
        auth.log(user['user'], 'makeup.propose', 'ok', proposal['id'])
        changed = fingerprint(vault.root)
        for name in NAMES:
            self.assertNotEqual(self.baseline[name], changed[name])
        return changed, proposal

    def test_lost_acknowledgement_keeps_one_committed_proposal(self):
        writer = self.restart('writer')
        changed, proposal = self.propose(writer)
        writer.failure = 'after'
        writer.save()
        self.assertTrue(writer.ready)
        self.assertEqual(writer.version, 2)
        restored = self.restart('recovered')
        self.assertEqual(restored.version, 2)
        self.assertEqual(fingerprint(restored.root), changed)
        auth, campus = portals(restored.root)
        self.assertTrue(auth.verify()[0])
        self.assertEqual(auth.binding('department-demo'), 'BYC-A-031')
        view = academic.read(auth, campus, dict(user='dean-demo', assignment='BYC-A-010',
                                                role='operator', csrf='test'))
        self.assertEqual(view['revision'], proposal['revision'])
        self.assertEqual([row['id'] for row in view['makeups']], [proposal['id']])

    def test_precommit_timeout_recovers_last_saved_pair(self):
        writer = self.restart('writer')
        self.propose(writer)
        writer.failure = 'before'
        with self.assertRaisesRegex(RuntimeError, 'Snapshot not confirmed'):
            writer.save()
        self.assertFalse(writer.ready)
        recovered = self.restart('recovered')
        self.assertEqual(recovered.version, 1)
        self.assertEqual(fingerprint(recovered.root), self.baseline)

    def test_stale_writer_cannot_replace_a_newer_snapshot(self):
        writer = self.restart('writer')
        stale = self.restart('stale')
        changed, _ = self.propose(writer)
        writer.save()
        with self.assertRaisesRegex(RuntimeError, 'stale writer'):
            stale.save()
        self.assertFalse(stale.ready)
        self.assertEqual(fingerprint(self.restart('recovered').root), changed)

    def test_empty_remote_denies_implicit_initialization(self):
        self.remote = {'version': 0}
        vault = self.new('empty')
        with patch.dict(os.environ, self.env), self.assertRaisesRegex(RuntimeError, 'bootstrap'):
            vault.load()
        self.assertFalse((vault.root / 'data').exists())

    def test_restart_never_overwrites_local_changes(self):
        vault = self.restart('existing')
        changed, _ = self.propose(vault)
        with self.assertRaises(FileExistsError):
            vault.load()
        self.assertEqual(fingerprint(vault.root), changed)

    def test_wrong_key_does_not_publish_partial_data(self):
        vault = self.new('wrong-key', STATE_KEY=secrets.token_hex(32))
        with self.assertRaises(InvalidTag):
            vault.load()
        self.assertFalse((vault.root / 'data').exists())

    def test_interrupted_restore_removes_incomplete_pair(self):
        import protection_r54
        original = protection_r54.private_write

        def interrupted(path, data):
            if Path(path).name == 'review.sqlite3':
                raise OSError('simulated out of space')
            original(path, data)

        vault = self.new('interrupted')
        with patch.object(protection_r54, 'private_write', interrupted), self.assertRaisesRegex(OSError, 'simulated out of space'):
            vault.load()
        self.assertFalse((vault.root / 'data').exists())
        self.assertEqual(fingerprint(self.restart('recovered').root), self.baseline)
