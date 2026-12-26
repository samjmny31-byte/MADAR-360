import unittest, tempfile
from pathlib import Path
from programs import extend_catalog
from scoped_academic_r53b_base import dump,MAIN
from campus_r57b import Campus
from seed_r53b_demo import seed_demo
class Catalog(unittest.TestCase):
 def test_extension(self):
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'review.sqlite3'
        seed_demo(db)
        s=Campus(db)
        with s.store.connect() as c:
            state,_,_=s._load(c)
            for bucket,k in [(state['r8'],'courses'),(state['r8'],'sections'),(state['records'],'M003')]:
                bucket[k]=bucket[k][:2]
            c.execute('update stores set value=? where key=?',(dump(state),MAIN))
        self.assertTrue(extend_catalog(s))
        self.assertFalse(extend_catalog(s))
        self.assertEqual(len(s.academic('BYC-A-010')['sections']),12)
        with s.store.connect() as c:
            state,_,_=s._load(c)
            state['r8']['courses'][0]['name']='unknown'
            c.execute('update stores set value=? where key=?',(dump(state),MAIN))
        with self.assertRaises(ValueError):extend_catalog(s)
