from unittest import TestCase
from reconcile import classify,program

class Matching(TestCase):
    def setUp(self):
        self.row=['المستوى التكميلي',5,'sample','التمريض','مسجل مؤكد',None]
        self.rec=dict(number='200000001',program=program('تمريض'),track='بكالوريوس تكميلي',state='مستمر',level='4')
    def check(self,items,dup=False,repeated=False):
        from collections import Counter
        return classify(self.row,items,dup,Counter(e['number'] for e in items),repeated)
    def test_wrong_track(self):
        self.assertEqual(self.check([self.rec|{'track':'دبلوم'}]),('track',[]))
    def test_duplicate_identity(self):
        self.assertEqual(self.check([self.rec,self.rec]),('duplicate',[]))
    def test_distinct_multiple(self):
        self.assertEqual(self.check([self.rec,self.rec|{'number':'200000002','track':'دبلوم'}]),('multi',[]))
    def test_flags(self):
        self.assertEqual(set(self.check([self.rec|{'state':'منسحب','level':'3'}],True,True)[1]),{'state','level','coord','name'})
    def test_no_match(self):
        self.assertEqual(self.check([]),('absent',[]))
    def test_major(self):
        self.assertEqual(self.check([self.rec|{'program':'other'}]),('major',[]))
