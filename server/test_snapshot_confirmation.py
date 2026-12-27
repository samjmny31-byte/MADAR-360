import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from vault_state import State


class Confirmation(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.v=State.__new__(State)
        self.v.root=Path(temp.name)
        self.v.path=self.v.root/'trial'
        self.v.key=self.v.root/'test-key'
        self.v.version=4
        self.v.ready=True
        self.v.rpc=Mock()
        backup=patch('vault_state.backup',side_effect=lambda _,out,key:out.write_bytes(b'example'))
        backup.start()
        self.addCleanup(backup.stop)

    def test_confirm_after_lost_response(self):
        def echo(**fields):
            if fields:raise TimeoutError()
            return dict(version=5,data=self.v.rpc.call_args_list[0].kwargs['sealed'])
        self.v.rpc.side_effect=echo
        self.v.save()
        self.assertEqual(self.v.version,5)
        self.assertTrue(self.v.ready)
        self.assertEqual(self.v.rpc.call_count,2)
        self.assertEqual(self.v.rpc.call_args.kwargs,{})

    def test_same_version_different_snapshot(self):
        self.v.rpc.side_effect=[ConnectionResetError(),dict(version=5,data='other')]
        with self.assertRaises(RuntimeError):self.v.save()
        self.assertFalse(self.v.ready)
        with self.assertRaises(RuntimeError):self.v.save()
        self.assertEqual(self.v.rpc.call_count,2)
        self.assertEqual(self.v.version,4)

    def test_readback_failure_and_old_revision(self):
        for reply in (TimeoutError(),dict(version=4),dict(version=6)):
            self.v.ready=True
            self.v.rpc.side_effect=[json.JSONDecodeError('incomplete','',0),reply]
            with self.assertRaises((RuntimeError,TimeoutError)):self.v.save()
            self.assertFalse(self.v.ready)
            self.assertEqual(self.v.version,4)

    def test_no_version_coercion(self):
        for bad in (None,{},dict(version=-1),dict(version=True),dict(version='5')):
            with self.assertRaises(RuntimeError):State.revision(bad)

    def test_no_empty_restore_over_existing_data(self):
        with patch.dict(os.environ,STATE_BOOTSTRAP='yes'):
            self.v.rpc.return_value=dict(version=0,data='unexpected')
            with self.assertRaises(RuntimeError):self.v.load()
            self.assertFalse(self.v.ready)
