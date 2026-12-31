"""Exercise the grades service against an isolated academic registry."""

import sqlite3
import unittest
from datetime import datetime, timezone
from itertools import count
from unittest.mock import Mock, patch

import hub_grades as grades


# Only the registry tables used by hub_grades. No staff handler or deployment DB.
REGISTRY = """
PRAGMA foreign_keys = ON;
CREATE TABLE adm_trial(
    student TEXT,yr INTEGER,program TEXT,track TEXT,level INTEGER,docs TEXT,photos INTEGER,
    rev INTEGER DEFAULT 1,stage TEXT DEFAULT 'open',PRIMARY KEY(student,yr));
CREATE TABLE study_course(
    id INTEGER PRIMARY KEY,yr INTEGER,program TEXT,lvl INTEGER,term INTEGER,code TEXT,
    title TEXT,credits INTEGER,teacher TEXT,UNIQUE(yr,program,lvl,term,code));
CREATE TABLE study_roster(course INTEGER,student TEXT,PRIMARY KEY(course,student));
CREATE TABLE study_class(
    id INTEGER PRIMARY KEY,course INTEGER,day TEXT,start INTEGER,finish INTEGER,room TEXT);
CREATE TABLE study_score(
    course INTEGER,student TEXT,score INTEGER CHECK(score BETWEEN 0 AND 100),
    PRIMARY KEY(course,student));
CREATE TABLE study_log(
    ticket TEXT PRIMARY KEY,actor TEXT,op TEXT,course INTEGER,student TEXT,lesson INTEGER,
    stamp TEXT DEFAULT(datetime('now','+3 hours')));
CREATE TABLE exam_trial(
    course INTEGER PRIMARY KEY,lesson INTEGER UNIQUE NOT NULL,
    stage TEXT DEFAULT 'draft',rev INTEGER DEFAULT 1);
CREATE TABLE exam_review(
    ticket TEXT PRIMARY KEY,course INTEGER,actor TEXT,op TEXT,note TEXT,student TEXT,
    old_score INTEGER,new_score INTEGER,stamp TEXT DEFAULT(datetime('now','+3 hours')));
"""
PERIOD = (2026, 2)
PLAN = dict(label1='أعمال الفصل', max1='30', label2='النهائي', max2='70')
FIRST, SECOND = 'ST-001', 'ST-002'


def marks(student=FIRST, first=15, second=65):
    return {f'g_{student}_1': str(first), f'g_{student}_2': str(second)}


def correction(first=20, second=65, note='مراجعة ورقة الإجابة'):
    return dict(student=FIRST, note=note, **marks(FIRST, first, second))


class GradeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(REGISTRY)
        grades.init(self.db)
        # Noon at UTC+3, exactly the end of the current exam.
        clock = patch.object(grades, 'datetime', wraps=datetime)
        now = datetime(2026, 10, 7, 9, tzinfo=timezone.utc)
        clock.start().now.side_effect = lambda tz: now.astimezone(tz)
        self.addCleanup(clock.stop)
        self.tickets = count(1)
        for cid, yr, term in [(1, 2026, 2), (2, 2026, 1), (3, 2025, 2)]:
            self.db.execute("INSERT INTO study_course VALUES(?,?,'P',1,?,'C','Course',3,'LE-001')",
                            (cid, yr, term))
            self.db.execute("INSERT INTO study_class VALUES(?,?,?,660,720,'A')",
                            (cid + 10, cid, f'{yr}-10-07'))
            self.db.execute('INSERT INTO exam_trial(course,lesson) VALUES(?,?)', (cid, cid + 10))
            self.db.executemany('INSERT INTO study_roster VALUES(?,?)', [(cid, FIRST), (cid, SECOND)])
        self.db.executemany("""INSERT INTO adm_trial(student,yr,program,level,stage)
                               VALUES(?,?,'P',1,?)""",
                            [(st, yr, stage) for yr in (2025, 2026)
                             for st, stage in [(FIRST, 'approved'), (SECOND, 'card')]])
        self.db.commit()

    def rows(self, sql):
        return self.db.execute(sql).fetchall()

    def stage(self, stage, course=1):
        # Simulate external exam review transitions, outside the grades service.
        self.db.execute('UPDATE exam_trial SET stage=?,rev=rev+1 WHERE course=?', (stage, course))

    def post(self, op='plan', data=PLAN, *, actor='byc34', course=1, view='current',
             period=PERIOD, rev=None, ticket=None, raw=None, reject=False):
        if rev is None:
            row = self.db.execute('SELECT rev FROM exam_trial WHERE course=?', (course,)).fetchone()
            rev = row[0] if row else 1
        if ticket is None:
            ticket = f'{next(self.tickets):032x}'
        fields = dict(action='grades', op=op, view=view, ticket=ticket,
                      course=str(course), rev=str(rev), **data)
        form = {k: [v] for k, v in fields.items()}
        form.update(raw or {})
        if reject:
            before = list(self.db.iterdump())
        error = grades.save(self.db, actor, ticket, form, period)
        if reject:
            self.assertIsInstance(error, str)
            self.assertTrue(error.strip())
            # Includes the revision reservation, totals, per-part values and both logs.
            self.assertEqual(list(self.db.iterdump()), before)
        else:
            self.assertIsNone(error)
            self.assertEqual(self.rows('PRAGMA foreign_key_check'), [])
        return ticket

    def reject(self, *args, **kwargs):
        self.post(*args, **kwargs, reject=True)

    def test_writer_role_and_read_only_views(self):
        for op, data in [('plan', PLAN), ('batch', marks()), ('correct', correction())]:
            if op == 'correct':
                self.stage('return')
            for actor in ('byc22', 'byc33', 'byc2', 'LE-001', FIRST, None):
                with self.subTest(op=op, actor=actor):
                    self.reject(op, data, actor=actor)
            self.reject(op, data, view='details')
            self.post(op, data)
        for op in ('submit', 'approve', 'score'):
            self.reject(op, {})

    def test_current_past_future_and_missing_period(self):
        for period in (None, (), ('2026', 2), (2026, True), (2026, 3), (1999, 1)):
            with self.subTest(period=period):
                self.reject(period=period)
        self.reject(view='past')
        self.reject(course=2)
        for view in ('current', 'past'):
            self.reject(period=(2026, 1), view=view)
        self.post()
        self.post('batch', marks())
        for course in (2, 3):
            self.post(course=course, view='past')
            self.reject('batch', marks(), course=course)
            self.post('batch', marks(FIRST, 0, course), course=course, view='past')
        self.assertEqual(self.rows('SELECT course,score FROM study_score ORDER BY course'),
                         [(1, 80), (2, 2), (3, 3)])

    def test_exam_must_be_scheduled_linked_valid_and_finished(self):
        for day, start, finish in [('2026-10-07', 660, 721), ('2026-10-08', 660, 720),
                                   ('2026-02-30', 660, 720), ('2025-01-01', 660, 720),
                                   ('2026-10-07', 720, 720), ('2026-10-07', -1, 600)]:
            with self.subTest(day=day, start=start, finish=finish):
                self.db.execute('UPDATE study_class SET day=?,start=?,finish=? WHERE id=11',
                                (day, start, finish))
                self.reject()
        self.db.execute('UPDATE study_class SET course=2,start=500 WHERE id=11')
        self.reject()
        self.db.execute('DELETE FROM exam_trial WHERE course=1')
        self.reject()

    def test_form_shape_stale_version_and_ticket_replay(self):
        for raw in ({'action': ['score']}, {'ticket': ['a' * 32]}, {'course': ['1', '2']},
                    {'rev': ['01']}, {'label1': 'A'}, {'max1': [30]}, {'score': ['90']}):
            with self.subTest(raw=raw):
                self.reject(raw=raw)
        self.reject(ticket='invalid')
        ticket = self.post()
        self.reject(ticket=ticket, rev=1)
        self.reject('batch', marks(), rev=1)
        self.reject('batch', marks(), ticket=ticket)
        review_ticket = 'f' * 32
        self.db.execute("INSERT INTO exam_review(ticket,course,op) VALUES(?,2,'return')",
                        (review_ticket,))
        self.reject('batch', marks(), ticket=review_ticket)
        batch = self.post('batch', marks())
        self.reject('batch', marks(), rev=2, ticket=batch)
        self.reject('batch', marks(SECOND), ticket=batch)

    def test_distribution_is_validated_and_immutable(self):
        self.reject('batch', marks())
        for change in (dict(max1='29'), dict(max1='31'), dict(max1='0', max2='100'),
                       dict(label1='  '), dict(label1='A' * 49), dict(max1=''),
                       dict(label1='Ａ', label2='a'), dict(label3='جديد'), dict(max6='1')):
            with self.subTest(change=change):
                self.reject(data={**PLAN, **change})
        ticket = self.post(data=dict(label1='  أعمال   الفصل ', max1='٣٠',
                                     label5='النهائي', max5='70'))
        self.assertEqual(self.rows('SELECT course,ticket FROM hub_grade_plan'), [(1, ticket)])
        self.assertEqual(self.rows('SELECT slot,label,cap FROM hub_grade_part ORDER BY slot'),
                         [(1, 'أعمال الفصل', 30), (5, 'النهائي', 70)])
        self.reject()
        self.reject('batch', marks())
        self.post('batch', {'g_ST-001_1': '٢٥', 'g_ST-001_5': '٧٠'})
        self.assertEqual(self.rows('SELECT score FROM study_score'), [(95,)])

    def test_legacy_total_is_not_replaced_or_exposed_as_components(self):
        self.db.execute('INSERT INTO study_score VALUES(1,?,88)', (FIRST,))
        self.reject()
        self.reject('batch', marks())
        self.stage('approve')
        self.assertEqual(grades.student_parts(self.db, 1, FIRST), [])

    def test_complete_integer_marks_obey_each_cap(self):
        self.post()
        for data in ({}, marks(FIRST, '', ''), {'g_ST-001_1': '15'}, marks(FIRST, 0, ''),
                     marks(FIRST, -1, 35), marks(FIRST, 31, 35), marks(FIRST, 1, 71),
                     marks(FIRST, '3.5', 10), {**marks(), 'g_ST-001_3': '0'},
                     {**marks(), **marks(SECOND, '', 40)}):
            with self.subTest(data=data):
                self.reject('batch', data)
        self.post('batch', {**marks(FIRST, '٠', '0'), **marks(SECOND, '', '')})
        self.post('batch', marks(SECOND, 30, 70))
        self.assertEqual(self.rows('SELECT student,score FROM study_score ORDER BY student'),
                         [(FIRST, 0), (SECOND, 100)])

    def test_five_components_for_ten_students_and_batch_limit(self):
        plan = {}
        for slot in range(1, 6):
            plan[f'label{slot}'] = f'البند {slot}'
            plan[f'max{slot}'] = '20'
        self.post(data=plan)
        data = {}
        for i in range(3, 14):
            st = f'ST-{i:03}'
            self.db.execute("""INSERT INTO adm_trial(student,yr,program,level,stage)
                               VALUES(?,2026,'P',1,'card')""", (st,))
            self.db.execute('INSERT INTO study_roster VALUES(1,?)', (st,))
            for slot in range(1, 6):
                data[f'g_{st}_{slot}'] = '0'
        self.reject('batch', data)
        for slot in range(1, 6):
            del data[f'g_ST-013_{slot}']
        self.post('batch', data)
        self.assertEqual(self.rows('SELECT count(*),sum(score) FROM study_score'), [(10, 0)])
        self.assertEqual(self.rows('SELECT count(*) FROM hub_grade_value'), [(50,)])

    def test_ineligible_second_student_rolls_back_the_entire_batch(self):
        self.post()
        batch = {**marks(), **marks(SECOND)}
        for mismatch in ("program='Other'", 'level=2', "stage='open'", 'yr=2027'):
            with self.subTest(mismatch=mismatch):
                self.db.execute('SAVEPOINT admission')
                self.db.execute(f'UPDATE adm_trial SET {mismatch} WHERE student=? AND yr=2026',
                                (SECOND,))
                self.reject('batch', batch)
                self.db.execute('ROLLBACK TO admission')
                self.db.execute('RELEASE admission')
        self.reject('batch', {**marks(), **marks('ST-999')})
        self.post('batch', marks(SECOND))
        self.reject('batch', batch)
        self.assertEqual(self.rows('SELECT student,score FROM study_score'), [(SECOND, 80)])

    def test_database_failure_and_success_preserve_callers_transaction(self):
        self.post()
        self.db.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON hub_grade_change
                           WHEN NEW.student='ST-002' AND NEW.slot=2
                           BEGIN SELECT RAISE(ABORT,'fixture failure'); END""")
        self.db.execute('BEGIN IMMEDIATE')
        self.db.execute("UPDATE study_class SET room='B' WHERE id=11")
        self.reject('batch', {**marks(), **marks(SECOND)})
        self.assertTrue(self.db.in_transaction)
        self.post('batch', marks())
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(self.rows('SELECT score FROM study_score'), [])
        self.assertEqual(self.rows('SELECT rev FROM exam_trial WHERE course=1'), [(2,)])
        self.assertEqual(self.rows('SELECT room FROM study_class WHERE id=11'), [('A',)])

    def test_correction_requires_return_reason_and_one_matching_student(self):
        self.post()
        self.post('batch', marks())
        self.reject('correct', correction())
        self.stage('return')
        for note in ('', '  ', 'x' * 181, 'a\nb'):
            self.reject('correct', correction(note=note))
        self.reject('correct', correction(first=15))
        self.reject('correct', {**correction(), 'student': SECOND})
        self.reject('correct', {**correction(), **marks(SECOND)})
        self.reject('correct', dict(student=SECOND, note='تصحيح', **marks(SECOND)))
        self.reject('batch', marks(FIRST, 20, 65))
        self.post('correct', correction())

    def test_review_log_failure_reverts_the_correction_and_its_audit_entries(self):
        self.post()
        self.post('batch', marks())
        self.stage('return')
        self.db.execute("""CREATE TRIGGER fail_review BEFORE INSERT ON exam_review
                           BEGIN SELECT RAISE(ABORT,'fixture failure'); END""")
        self.reject('correct', correction())
        self.db.execute('DROP TRIGGER fail_review')
        self.post('correct', correction())

    def test_correction_links_logs_and_only_changed_parts_even_if_total_unchanged(self):
        plan = self.post()
        batch = self.post('batch', marks())
        self.stage('return')
        first = self.post('correct', correction(first=0, note='  تصحيح التكليف  '))
        second = self.post('correct', correction(first=5, second=60, note='نقل خمس درجات'))
        self.assertEqual(self.rows('SELECT stage,rev FROM exam_trial WHERE course=1'), [('return', 6)])
        self.assertEqual(self.rows('SELECT score FROM study_score'), [(65,)])
        self.assertEqual(self.rows('SELECT slot,points FROM hub_grade_value ORDER BY slot'),
                         [(1, 5), (2, 60)])
        self.assertEqual(self.rows("""SELECT ticket,op,student FROM study_log
                                      WHERE course=1 AND actor='byc34' AND lesson=11 ORDER BY rowid"""),
                         [(plan, 'grades_plan', None), (batch, 'grades_batch', None),
                          (first, 'grades_correct', FIRST), (second, 'grades_correct', FIRST)])
        self.assertEqual(self.rows("""SELECT ticket,slot,old_points,new_points FROM hub_grade_change
                                      WHERE course=1 AND student='ST-001' ORDER BY ticket,slot"""),
                         [(batch, 1, None, 15), (batch, 2, None, 65), (first, 1, 15, 0),
                          (second, 1, 0, 5), (second, 2, 65, 60)])
        self.assertEqual(self.rows("""SELECT ticket,note,old_score,new_score FROM exam_review
                                      WHERE actor='byc34' AND op='correct' AND course=1
                                        AND student='ST-001' ORDER BY rowid"""),
                         [(first, 'تصحيح التكليف', 80, 65), (second, 'نقل خمس درجات', 65, 65)])

    def test_submission_and_approval_lock_ungraded_rows_and_new_plans(self):
        self.post()
        for stage in ('submit', 'approve'):
            self.stage(stage)
            self.stage(stage, course=2)
            self.reject('batch', marks())
            self.reject(course=2, view='past')
        self.stage('return')
        self.stage('return', course=2)
        self.post('batch', marks())
        self.post(course=2, view='past')

    def test_approval_gates_visibility_by_student_and_registration(self):
        self.post()
        self.post('batch', {**marks(), **marks(SECOND, 0, 0)})
        for stage in ('draft', 'submit', 'return'):
            self.stage(stage)
            self.assertEqual(grades.student_parts(self.db, 1, FIRST), [])
        for stage in ('submit', 'approve'):
            self.stage(stage)
            self.reject('correct', correction())
        self.assertEqual(grades.student_parts(self.db, 1, FIRST),
                         [('أعمال الفصل', 15, 30), ('النهائي', 65, 70)])
        self.assertEqual(grades.student_parts(self.db, 1, SECOND),
                         [('أعمال الفصل', 0, 30), ('النهائي', 0, 70)])
        self.assertEqual(grades.student_parts(self.db, 2, FIRST), [])
        self.assertEqual(grades.student_parts(self.db, 1, 'ST-999'), [])
        self.db.execute("UPDATE adm_trial SET stage='open' WHERE student=?", (FIRST,))
        self.db.execute('DELETE FROM study_roster WHERE student=? AND course=1', (SECOND,))
        for st in (FIRST, SECOND):
            self.assertEqual(grades.student_parts(self.db, 1, st), [])

    def test_inconsistent_totals_or_components_are_neither_shown_nor_corrected(self):
        self.post()
        self.post('batch', marks())
        corruptions = [
            ('UPDATE study_score SET score=79',),
            ('UPDATE hub_grade_part SET cap=29 WHERE slot=1',),
            ('UPDATE hub_grade_part SET cap=CASE slot WHEN 1 THEN 10 ELSE 90 END',),
            ('DELETE FROM hub_grade_change WHERE slot=1',
             'DELETE FROM hub_grade_value WHERE slot=1'),
        ]
        for statements in corruptions:
            with self.subTest(statements=statements):
                self.db.execute('SAVEPOINT corrupt')
                for sql in statements:
                    self.db.execute(sql)
                self.stage('approve')
                self.assertEqual(grades.student_parts(self.db, 1, FIRST), [])
                self.stage('return')
                self.reject('correct', correction())
                self.db.execute('ROLLBACK TO corrupt')
                self.db.execute('RELEASE corrupt')

    def test_demo_preserves_existing_plans_is_read_only_and_repeatable(self):
        self.post(course=2, view='past')
        self.post('batch', marks(), course=2, view='past')
        self.db.executemany('INSERT INTO study_score VALUES(1,?,?)', [(FIRST, 0), (SECOND, 100)])
        self.stage('approve')
        grades.seed_demo(self.db)
        before = list(self.db.iterdump())
        grades.seed_demo(self.db)
        self.assertEqual(list(self.db.iterdump()), before)
        self.assertEqual(self.rows('SELECT course FROM hub_grade_plan ORDER BY course'), [(1,), (2,)])
        self.assertEqual(self.rows("SELECT course,lesson FROM study_log WHERE op='grades_demo'"),
                         [(1, 11)])
        self.assertEqual(grades.student_parts(self.db, 1, FIRST),
                         [('تكليفات', 0, 20), ('تطبيق عملي', 0, 30), ('اختبار نهائي', 0, 50)])
        self.assertEqual(grades.student_parts(self.db, 1, SECOND),
                         [('تكليفات', 20, 20), ('تطبيق عملي', 30, 30), ('اختبار نهائي', 50, 50)])
        self.reject(course=3, view='past')
        self.reject('batch', marks(SECOND), course=2, view='past')

    def test_demo_preserves_every_integer_total_and_each_cap(self):
        self.db.executemany('INSERT INTO study_score VALUES(1,?,?)',
                            [(f'ST-{n:03}', n) for n in range(101)])
        grades.seed_demo(self.db)
        self.assertEqual(self.rows("""SELECT score,sum(points),count(*),max(points>cap)
                                      FROM study_score JOIN hub_grade_value USING(course,student)
                                      JOIN hub_grade_part USING(course,slot)
                                      GROUP BY score ORDER BY score"""),
                         [(n, n, 3, 0) for n in range(101)])

    def test_demo_rejects_any_persistent_database_before_writing(self):
        # Simulate PRAGMA metadata only. Never create or open a file-backed database.
        db = Mock()
        db.execute.return_value = [(0, 'main', ''), (2, 'attached', '/fixture.sqlite')]
        with self.assertRaises(ValueError):
            grades.seed_demo(db)
        db.execute.assert_called_once_with('PRAGMA database_list')


if __name__ == '__main__':
    unittest.main()
