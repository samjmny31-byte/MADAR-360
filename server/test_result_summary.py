from unittest import TestCase
from result_summary import summarize

def row(score,credits=3,term='1',student='a'):
    return dict(student=student, name='Test',term=term,credits=credits,score=score,
                status='unpublished' if score is None else 'pass' if score>=50 else 'fail')

class Summary(TestCase):
    def test_weights(self):
        group=summarize([row(90),row(50,1),row(None,2)])[0]
        self.assertEqual((group['percentage'],group['pending'],group['credits'],group['publishedCredits']),('80.00',1,6,4))
    def test_no_scores(self):
        self.assertIsNone(summarize([row(None)])[0]['percentage'])
    def test_groups(self):
        result=summarize([row(0),row(99,term='2'),row(50,student='b')])
        self.assertEqual([r['percentage'] for r in result],['0.00','50.00','99.00'])
    def test_round(self):
        self.assertEqual(summarize([row(66,2),row(68,1)])[0]['percentage'],'66.67')
    def test_invalid(self):
        for r in [row(101),row(-1),row(60,0),row(True)]:
            with self.assertRaises(ValueError):summarize([r])
