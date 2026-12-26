import unittest
from datetime import date
from report_period import compare

class PeriodTests(unittest.TestCase):
    def test_boundaries(self):
        for period,anchor,first,last in [
            ('today','2024-03-01','2024-02-29','2024-02-29'),
            ('week','2026-01-01','2025-12-22','2025-12-28'),
            ('month','2024-03-15','2024-02-01','2024-02-29'),
            ('half','2026-01-15','2025-07-01','2025-12-31'),
            ('year','2025-01-01','2024-01-01','2024-12-31')]:
            with self.subTest(period=period):
                now,prev=compare([dict(kind='x',day=first),dict(kind='x',day=last),
                                  dict(kind='y',day=anchor),dict(kind='z',day='2032-01-01')],
                                 date.fromisoformat(anchor),period)
                self.assertEqual((prev['start'],prev['end']),(first,last))
                self.assertEqual(now,{'y':1})
                self.assertEqual(prev['delta'],{'x':-2,'y':1})
    def test_empty_all(self):
        self.assertEqual(compare([],date.today(),'all'),({},None))
    def test_reject_invalid(self):
        for period in ('today','unknown'):
            with self.assertRaises(ValueError):compare([],date.min,period)
