import uuid
from concurrent.futures import ThreadPoolExecutor
import test_transfer_r56x as base

class Recurrence(base.Tests):
    def batch(self,**kw):
        return dict(dict(op='repeat',id=str(uuid.uuid4()),assignee='BYC-A-011',unit='M007',
          title='Series',details='Example',priority='normal',due='2026-12-01',end='2026-12-28',every='weekly'),**kw)
    def post(self,b):
        return self.lead.post(self.url+'/api/workflow55h/action',json=b,headers={'Origin':self.url,'X-Madar-Token':self.read(self.lead)['csrf']},timeout=8)
    def test_series(self):
        b=self.batch()
        self.assertEqual(self.post(b).status_code,200)
        self.assertEqual(self.post(b).status_code,200)
        self.assertEqual(self.post(dict(b,title='Different')).status_code,409)
        self.assertEqual([r['due'] for r in self.tasks_for(self.old) if r['title']=='Series'],['2026-12-01','2026-12-08','2026-12-15','2026-12-22'])
    def test_limits(self):
        for patch in [dict(end='2027-04-01'),dict(end='2026-12-31',every='daily'),dict(end='2026-11-30')]:
            self.assertEqual(self.post(self.batch(**patch)).status_code,400)
    def test_forbidden(self):
        self.assertEqual(self.post(self.batch(assignee='BYC-A-005')).status_code,403)
    def test_duplicate(self):
        b=self.batch(title='Concurrent',every='daily',end='2026-12-02')
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual([r.status_code for r in pool.map(self.post,[b,b])],[200,200])
        self.assertEqual(sum(r['title']=='Concurrent' for r in self.tasks_for(self.old)),2)
    def test_inactive(self):
        with self.auth.connect() as c:c.execute("UPDATE accounts SET active=0 WHERE name='new-test'")
        try:self.assertEqual(self.post(self.batch(assignee='BYC-A-012')).status_code,403)
        finally:
            with self.auth.connect() as c:c.execute("UPDATE accounts SET active=1 WHERE name='new-test'")

def load_tests(loader,tests,pattern):
    import unittest
    return unittest.TestSuite(Recurrence(n) for n in Recurrence.__dict__ if n.startswith('test_'))
