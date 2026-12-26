import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from audit_stage import inspect, WIDTH

class Staging(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'trial.db'
        with closing(sqlite3.connect(self.path)) as db, db:
            for table,n in WIDTH.items():
                db.execute(f'CREATE TABLE {table}(id INTEGER PRIMARY KEY,payload TEXT,active INTEGER)')
                row=['PRIVATE']*n
                if table=='students':
                    row[6:8]=['مرشح للمراجعة','202600001']
                for i in (1,2):
                    db.execute(f'INSERT INTO {table} VALUES(?,?,0)',(i,json.dumps(row)))
    def test_private_readonly(self):
        before=self.path.read_bytes()
        report=inspect(self.path,True)
        self.assertFalse(report['release_allowed'])
        self.assertNotIn('PRIVATE',str(report))
        self.assertNotIn('202600001',str(report))
        for t in WIDTH:
            self.assertEqual(report['tables'][t]['local_row_ids']['duplicate_key'],[1,2])
        self.assertEqual(self.path.read_bytes(),before)
    def test_active_rejected(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('UPDATE roles SET active=1')
        with self.assertRaises(ValueError):inspect(self.path)
    def test_bad_shape(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE courses SET payload='[]'")
        with self.assertRaises(ValueError):inspect(self.path)
    def test_missing_not_created(self):
        path=self.path.with_name('absent.db')
        with self.assertRaises(sqlite3.Error):inspect(path)
        self.assertFalse(path.exists())
