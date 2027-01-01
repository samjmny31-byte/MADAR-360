"""Day reports over synthetic rows only. Run python server/test_trace_people.py."""

from html import unescape
import re
import sqlite3
import unittest
from urllib.parse import parse_qs, urlsplit

from test_campus import isolated, seed_data
import trace_people


DAY = '2024-09-01'
STUDENT = 'ST-101-2024'
LECTURER = 'LE-111-2024'


def text(html):
    return unescape(re.sub('<[^>]+>', '', html))


def records(html):
    return [text(row) for row in re.findall('<tr>(.*?)</tr>', html, re.S) if '<td>' in row]


def stats(html):
    return {label: text(value) for label, value in
            re.findall('<div><small>(.*?)</small><b>(.*?)</b></div>', html, re.S)}


class TracePeopleTests(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        for name in ('adm_init', 'fees_init', 'study_init', 'exam_init', 'campus_init', 'gate_init'):
            isolated[name](db)
        isolated['hub'].init(db)
        db.executescript("""
            CREATE TABLE IF NOT EXISTS trace_visit(visit TEXT PRIMARY KEY, account TEXT NOT NULL,
                                                  linked TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS trace_task(id INTEGER PRIMARY KEY, uid TEXT, ticket TEXT,
                                                 action TEXT, stamp TEXT);
            CREATE TABLE IF NOT EXISTS staff_tasks(uid TEXT, ticket TEXT, title TEXT, due TEXT,
                                                  done INTEGER DEFAULT 0, PRIMARY KEY(uid,ticket));
            CREATE TABLE IF NOT EXISTS sector_events(ticket TEXT PRIMARY KEY, uid TEXT, sector INTEGER,
                                                    ref TEXT, event TEXT, note TEXT, stamp TEXT);
            CREATE TABLE IF NOT EXISTS staff_history(ticket TEXT, actor TEXT, action TEXT, created TEXT);
        """)

    def report(self, account, mode='personal', *, demo=False, base=None, **params):
        if base is None:
            base = '/operations' if demo else '/staff/trace' if account.startswith('byc') else '/campus/trace'
        if not demo:
            params.setdefault('day', DAY)
        ctx = dict(user=account, mode=mode, base=base, demo=demo, params=params,
                   gate_types=isolated['GATE_TYPES'], gate_events=isolated['GATE_EVENTS'])
        self.db.execute('PRAGMA query_only=ON')
        try:
            return trace_people.render(self.db, ctx)
        finally:
            self.db.execute('PRAGMA query_only=OFF')

    def visit(self, code, key, account, events):
        if account:
            self.db.execute("INSERT INTO trace_visit VALUES(?,?,?)", (key, account, DAY))
        for i, (op, stamp) in enumerate(events):
            self.db.execute("INSERT INTO gate_events VALUES(?,?,?,?,?,'byc13')",
                            (key + str(i), code, op, key, stamp))

    def test_demo_and_public_gate(self):
        trace_people.seed_demo(self.db)
        for role, evidence in [('ST', 'حاضر'), ('LE', 'فتح الجلسة'), ('EM', 'إنجاز مهمة'),
                               ('AD', 'حفظ مسودة'), ('VI', 'زيارة قسم')]:
            with self.subTest(role=role):
                html = self.report('', demo=True, example=role)
                rows = records(html)
                self.assertIn('دخول', rows[0])
                self.assertIn('خروج', rows[-1])
                self.assertIn(evidence, ''.join(rows))
                self.assertIn('name="view" value="personal"', html)
                self.assertIn('2026-12-30', html)
                self.assertNotIn('method="post"', html)
                if role == 'VI':
                    self.assertEqual(len(rows), 3)
        gate = self.report('byc13', 'gate', demo=True, code='EM-903')
        self.assertIn('EM-903', gate)
        self.assertEqual(len(records(gate)), 3)
        self.assertNotIn('demo-em', gate)
        self.assertNotIn('IT-21', gate)
        self.assertNotIn('إنجاز مهمة', gate)
        self.assertIn('name="view" value="gate"', gate)

    def test_unauthorized_routes_fail_before_read(self):
        for user, mode, base, demo in [
            ('byc2', 'gate', '/staff/trace', False), ('byc13', 'gate', '/campus/trace', False),
            ('VI-905', 'personal', '/campus/trace', False), ('', 'personal', '/staff/trace', False),
            ('byc13', 'personal', '/operations', False), ('byc13', 'gate', '/staff/trace', True),
            ('byc99', 'personal', '/staff/trace', False), (LECTURER, 'personal', '/staff/trace', False),
            ('byc1', 'gate', '/operations', True), (STUDENT, 'all', '/campus/trace', False)
        ]:
            with self.subTest(user=user, mode=mode, base=base):
                html = trace_people.render(None, dict(user=user, mode=mode, base=base, demo=demo,
                                                      params={'user': 'byc13', 'code': 'ST-101'}))
                self.assertIn('لا تملك صلاحية', html)
                self.assertNotIn('<form', html)

    def test_visit_is_linked_by_account_never_inferred_from_code(self):
        for key, account, code in [('mine', STUDENT, 'ST-333'), ('unlinked', None, 'ST-101'),
                                   ('other', 'ST-101-2025', 'ST-101'), ('staff', 'byc2', 'EM-321')]:
            self.visit(code, key, account, [('in:study', DAY + 'T00:11:00+03:00'),
                                            ('log:lesson', DAY + 'T01:30:00+03:00')])
        html = self.report(STUDENT, example='LE', code='ST-101', user='byc2')
        self.assertEqual(len(records(html)), 2)
        self.assertIn('ST-333', html)
        self.assertIn('mine', html)
        self.assertIn('لم يُسجّل خروج', html)
        for forbidden in ('unlinked', 'other', 'EM-321', 'byc2', 'كشف الحضور'):
            self.assertNotIn(forbidden, html)
        self.assertEqual(stats(html)['حاضر من الحالات المرصودة'], 'غير مسجّل')
        self.assertEqual(len(records(self.report('byc2'))), 2)
        self.assertNotIn('mine', self.report('byc2', example='ST', user=STUDENT))
        self.assertNotIn('ST-333', self.report('byc13'))

    def test_gate_scope_reads_only_gate_table(self):
        self.visit('VI-501', 'V0', None, [('in:visit', DAY + 'T03:00:00+03:00')])
        self.visit('ST-101', 'V1', STUDENT, [('in:study', DAY + 'T09:00:00+03:00')])
        self.visit('ST-102', 'V2', None, [('in:study', DAY + 'T11:00:00+03:00')])
        def gate_only(action, table, column, schema, source):
            if action == sqlite3.SQLITE_READ and table != 'gate_events':
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        self.db.set_authorizer(gate_only)
        gate = self.report('byc13', 'gate', code='st-101', user=STUDENT)
        self.assertIn('V1', gate)
        self.assertIn('ST-101', gate)
        for wrong in ('ST-102', 'VI-501', STUDENT, 'byc13', 'المهام', 'كشف الحضور'):
            self.assertNotIn(wrong, gate)
        self.assertIn('V0', self.report('byc13', 'gate', code='VI-501'))
        self.assertEqual(records(self.report('byc13', 'gate')), [])

    def test_overnight_boundaries_and_daily_totals(self):
        self.visit('EM-110', 'night', 'byc3', [
            ('in:work', '2024-08-31T23:59:00+03:00'),
            ('log:meeting', '2024-08-31T23:59:59+03:00'),
            ('out:end', '2024-09-02T00:05:00+03:00')])
        html = self.report('byc3')
        self.assertEqual(len(records(html)), 2)
        self.assertIn('2024-08-31 23:59:00', html)
        self.assertIn('2024-09-02 00:05:00', html)
        self.assertNotIn('اجتماع', html)
        self.assertEqual(stats(html)['دخول اليوم'], 'غير مسجّل')
        gate = self.report('byc13', 'gate', code='EM-110', day='2024-09-02')
        self.assertEqual(stats(gate)['خروج اليوم'], '1')
        self.assertEqual(stats(gate)['زيارات تشمل اليوم'], '1')
        self.assertEqual(records(self.report('byc3', day='2024-09-03')), [])
        self.db.execute("DELETE FROM gate_events WHERE event='out:end'")
        self.assertIn('لم يُسجّل خروج', self.report('byc3', day='2024-09-03'))

    def test_student_registered_same_year_only_uses_time_of_entry(self):
        seed_data(self.db)
        self.db.execute("UPDATE study_class SET day=? WHERE id IN (3,5)", (DAY,))
        self.db.execute("DELETE FROM study_roster WHERE course=2")
        self.db.execute("UPDATE study_class SET day=? WHERE id=2", (DAY,))
        self.db.executemany("INSERT INTO study_mark VALUES(?,?,?)", [
            (1, 'ST-101', 'بعذر'), (1, 'ST-102', 'غائب'), (2, 'ST-101', 'غائب'),
            (3, 'ST-101', 'غائب'), (5, 'ST-101', 'غائب')])
        self.db.executemany("INSERT INTO study_log VALUES(?,?,'mark',1,?,1,?)", [
            ('L1', LECTURER, 'ST-101', '2024-09-02 08:25:43'),
            ('L2', LECTURER, 'ST-102', '2024-09-02 11:22:15')])
        html = self.report(STUDENT)
        self.assertEqual(len(records(html)), 1)
        self.assertIn('بعذر', html)
        self.assertIn('Test &amp; Study', html)
        self.assertIn('2024-09-02 08:25:43', html)
        self.assertIn('09:00 – 10:00', html)
        self.assertEqual(stats(html)['حاضر من الحالات المرصودة'], '0 / 1')
        for wrong in ('11:22:15', 'Other year', 'Other teacher', 'غائب', 'ST-102', '84', LECTURER):
            self.assertNotIn(wrong, html)
        self.db.execute("UPDATE adm_trial SET level=2 WHERE student='ST-101' AND yr=2024")
        self.assertEqual(records(self.report(STUDENT)), [])

    def test_unrecorded_vs_missing_time(self):
        seed_data(self.db)
        html = self.report(STUDENT)
        self.assertIn('لم يُرصد الحضور', html)
        self.assertNotIn('غائب', html)
        self.db.execute("INSERT INTO study_mark VALUES(1,'ST-101','حاضر')")
        html = self.report(STUDENT)
        self.assertIn('وقت التسجيل غير متاح', html)
        self.assertIn('حاضر', html)
        self.assertNotIn('09:00:00', html)
        self.assertEqual(stats(html)['حاضر من الحالات المرصودة'], '1 / 1')

    def test_lecturer_actor_assignment_and_counts_without_student_identifiers(self):
        seed_data(self.db)
        for lid, actor in [(1, LECTURER), (2, LECTURER), (3, LECTURER), (4, 'byc22'), (5, LECTURER)]:
            self.db.execute("INSERT INTO hub_lecture(lesson,opened,opened_by) VALUES(?,?,?)",
                            (lid, DAY + ' 09:03:00', actor))
            self.db.execute("INSERT INTO hub_lecture_log VALUES(?,?,?,'open',?,1)",
                            ('L'+str(lid), lid, actor, DAY + f' 09:03:0{lid}'))
        for i, (actor, course, lesson, op) in enumerate([
                (LECTURER, 1, 1, 'mark'), (LECTURER, 1, 1, 'mark'), (LECTURER, 2, 2, 'mark'),
                ('byc22', 1, 1, 'mark'), (LECTURER, 3, 3, 'mark'), (LECTURER, 1, 1, 'score')]):
            self.db.execute("INSERT INTO study_log VALUES(?,?,?,?,?,?,?)",
                            (str(i), actor, op, course, 'ST-10'+str(i+1), lesson, DAY + ' 09:04:20'))
        html = self.report(LECTURER)
        self.assertEqual(len(records(html)), 2)
        self.assertIn('09:03:01', html)
        self.assertIn('09:04:20', html)
        self.assertIn('09:00 – 10:00', html)
        self.assertEqual(stats(html)['حالات رصدتها'], '2')
        for wrong in ('Other teacher', 'Other year', 'ST-', 'byc22', '09:03:04', '09:03:05'):
            self.assertNotIn(wrong, html)

    def test_staff_utc_midnight_owner_task_join_and_escaping(self):
        self.db.executemany('INSERT INTO staff_history VALUES(?,?,?,?)', [
            ('A1', 'byc3', 'draft', '2024-08-31 20:59:59'), ('A2', 'byc3', 'submit', '2024-08-31 21:00:00'),
            ('A3', 'byc3', 'reviewed', '2024-09-01 21:00:00'), ('A4', 'byc2', 'draft', '2024-08-31 22:00:00')])
        self.db.executemany("INSERT INTO sector_events VALUES(?,?,10,'T-1','صيانة',?,?)", [
            ('R1', 'byc3', '<script>unsafe()</script>', DAY + ' 01:15:00'),
            ('R2', 'byc4', 'not mine', DAY + ' 01:20:00')])
        self.db.executemany("INSERT INTO staff_tasks VALUES(?,?,?,'',0)", [
            ('byc2', 'T2', 'not mine'), ('byc3', 'T2', 'A & B'), ('byc3', 'T3', 'no event')])
        self.db.executemany("INSERT INTO trace_task(uid,ticket,action,stamp) VALUES(?,'T2',?,?)", [
            ('byc3', 'add', DAY + ' 08:00:00'), ('byc3', 'finish', DAY + ' 08:15:00'),
            ('byc3', 'reopen', DAY + ' 08:17:00'), ('byc2', 'finish', DAY + ' 08:18:00')])
        html = self.report('byc3')
        self.assertEqual(stats(html)['إجراءات العمل'], '5')
        self.assertIn('00:00:00', records(html)[0])
        self.assertIn('A2', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('إعادة فتح مهمة', records(html)[-1])
        self.assertEqual(html.count('A &amp; B'), 3)
        for wrong in ('A1', 'A3', 'A4', '<script>', 'not mine', 'no event', 'byc2'):
            self.assertNotIn(wrong, html)

    def test_pagination_keeps_scope_and_totals(self):
        self.visit('EM-300', 'V123', 'byc4', [('in:work', DAY + 'T08:00:00+03:00')] +
                   [('log:work', DAY + f'T09:{i:02}:00+03:00') for i in range(27)])
        html = self.report('byc13', 'gate', code='EM-300', user='byc4', page='9' * 500)
        self.assertEqual(len(records(html)), 25)
        self.assertEqual(stats(html)['أنشطة البوابة'], '27')
        url = urlsplit(unescape(re.search(r'href="([^"]+)"', html)[1]))
        self.assertEqual(url.path, '/staff/trace')
        self.assertEqual(parse_qs(url.query), {'view': ['gate'], 'code': ['EM-300'], 'day': [DAY], 'page': ['2']})
        last = self.report('byc13', 'gate', code='EM-300', page='2')
        self.assertEqual(len(records(last)), 3)
        self.assertEqual(stats(html), stats(last))
        self.assertFalse(set(records(html)) & set(records(last)))

    def test_invalid_filters_never_echo_untrusted_content(self):
        for params in ({'day': '2024-02-30'}, {'day': '20240901'}, {'code': 'ST-1'},
                       {'day': '"><script>x</script>'}, {'code': 'ST-101" onclick="x'}):
            html = self.report('byc13', 'gate', **dict({'code': 'ST-101'}, **params))
            self.assertIn('class="notice"', html)
            self.assertNotIn('<script>', html)
            self.assertNotIn('onclick=', html)
            self.assertNotIn('<table>', html)
        self.assertNotIn('<table>', self.report('', demo=True, example='unknown'))


if __name__ == '__main__':
    unittest.main()
