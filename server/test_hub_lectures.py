"""اختبارات جلسات المحاضرات ببيانات اصطناعية وساعة ثابتة دون تشغيل الخادم."""

import sqlite3
import unittest
from itertools import count
from unittest.mock import Mock, patch

import hub_lectures as lectures


TEACHER = "LE-001-2026"
STAFF = "byc22"
START = "2026-10-03 09:00:00"
END = "2026-10-03 10:00:00"
HIDDEN = '<input type="hidden" name="csrf" value="test">'

# Only the academic tables used by the session module.
FIXTURE = """
PRAGMA foreign_keys = ON;
CREATE TABLE study_course(
    id INTEGER PRIMARY KEY, yr INTEGER, program TEXT, lvl INTEGER, term INTEGER,
    code TEXT, title TEXT, credits INTEGER, teacher TEXT, UNIQUE(yr,program,lvl,term,code));
CREATE TABLE study_class(
    id INTEGER PRIMARY KEY, course INTEGER, day TEXT, start INTEGER, finish INTEGER, room TEXT);
CREATE TABLE study_mark(lesson INTEGER, student TEXT, status TEXT, PRIMARY KEY(lesson,student));
CREATE TABLE exam_trial(
    course INTEGER PRIMARY KEY, lesson INTEGER UNIQUE NOT NULL,
    stage TEXT DEFAULT 'draft', rev INTEGER DEFAULT 1);
INSERT INTO study_course VALUES
    (1,2026,'P1',1,1,'CS-101','برمجة <أ>',3,'LE-001'),
    (2,2026,'P2',1,1,'DB-101','قواعد البيانات',3,'LE-002'),
    (3,2025,'P1',1,2,'MA-102','رياضيات',3,'LE-001');
INSERT INTO study_class VALUES
    (11,1,'2026-10-03',540,600,'A1'),
    (12,1,'2026-10-03',600,660,'A2'),
    (13,1,'2027-01-10',540,600,'A3'),
    (14,1,'2027-01-10',660,720,'EXAM-ROOM'),
    (21,2,'2026-10-03',540,630,'B1'),
    (31,3,'2026-01-10',540,600,'C1');
INSERT INTO exam_trial(course,lesson) VALUES (1,14);
INSERT INTO study_mark VALUES (11,'ST-101','حاضر'),(11,'ST-102','غائب'),(21,'ST-103','بعذر');
"""


class LectureTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(FIXTURE)
        lectures.init(self.db)
        clock = patch.object(lectures, "_now", return_value=START)
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.tickets = count(1)

    def post(self, op="open", rev=0, *, lesson=11, actor=TEACHER, ticket=None):
        if ticket is None:
            ticket = f"{next(self.tickets):032x}"
        form = {"op": [op], "lesson": [str(lesson)], "rev": [str(rev)], "ticket": [ticket]}
        return lectures.save(self.db, actor, ticket, form)

    def session(self, lesson=11):
        return self.db.execute(
            "SELECT opened,opened_by,closed,closed_by,rev FROM hub_lecture WHERE lesson=?",
            (lesson,)).fetchone()

    def events(self, lesson=11):
        return self.db.execute(
            "SELECT op,actor,stamp,rev FROM hub_lecture_log WHERE lesson=? ORDER BY rev",
            (lesson,)).fetchall()

    def render(self, **options):
        ctx = {"base": "/staff/services", "user": STAFF, "hidden": HIDDEN}
        return lectures.render(self.db, {**ctx, **options})

    def test_open_at_start_close_manually_and_keep_attendance(self):
        marks = self.db.execute("SELECT * FROM study_mark ORDER BY lesson,student").fetchall()
        self.assertEqual(lectures.badge(self.db, 11), "")
        self.assertTrue(self.post("close", 0))
        self.assertIsNone(self.post("lecture_open"))
        self.assertEqual(self.session(), (START, TEACHER, None, None, 1))
        self.assertIn("مفتوحة", lectures.badge(self.db, 11))
        self.assertTrue(self.post("open", 1))
        self.now.return_value = "2026-10-03 09:25:00"
        self.assertIsNone(self.post("close", 1, actor=STAFF))
        self.assertTrue(self.post())
        self.assertIn("مغلقة", lectures.badge(self.db, 11))
        self.assertEqual(self.session(), (START, TEACHER, self.now.return_value, STAFF, 2))
        self.assertEqual(self.events(), [
            ("open", TEACHER, START, 1), ("close", STAFF, self.now.return_value, 2)])
        self.assertEqual(self.db.execute("SELECT * FROM study_mark ORDER BY lesson,student").fetchall(),
                         marks)

    def test_open_window_includes_last_second_but_excludes_finish(self):
        self.now.return_value = "2026-10-03 08:59:59"
        self.assertTrue(self.post())
        self.assertEqual(lectures.controls(self.db, 11, TEACHER, HIDDEN), "")
        self.now.return_value = "2026-10-03 09:59:59"
        self.assertIsNone(self.post())
        self.assertEqual(lectures.expire(self.db), 0)
        self.now.return_value = END
        self.assertTrue(self.post("lecture_close", 1))
        self.assertEqual(lectures.expire(self.db), 1)
        self.assertEqual(self.session()[2:], (END, "system", 2))

    def test_missed_lecture_never_creates_a_session(self):
        self.now.return_value = END
        self.assertTrue(self.post())
        self.assertEqual(lectures.expire(self.db), 0)
        self.assertIsNone(self.session())
        self.assertEqual(self.events(), [])
        self.assertIn("A1", self.render(params={"status": "missed"}))
        self.assertEqual(lectures.badge(self.db, 11), "")

    def test_read_paths_observe_deadline_before_late_expiry_is_persisted(self):
        self.assertIsNone(self.post())
        self.now.return_value = END
        self.db.execute("PRAGMA query_only = ON")
        page = self.render(params={"status": "closed"})
        self.assertIn("10:00:00", page)
        self.assertIn("تلقائي", page)
        self.assertNotIn('method="post"', page)
        self.assertIn("مغلقة", lectures.badge(self.db, 11))
        self.assertEqual(lectures.controls(self.db, 11, TEACHER, HIDDEN), "")
        self.assertIsNone(self.session()[2])
        self.db.execute("PRAGMA query_only = OFF")
        self.now.return_value = "2026-10-04 15:00:00"
        self.assertEqual(lectures.expire(self.db), 1)
        self.assertEqual(lectures.expire(self.db), 0)
        self.assertEqual(self.events(), [
            ("open", TEACHER, START, 1), ("expire", "system", END, 2)])

    def test_next_save_expires_elapsed_sessions_only(self):
        self.assertIsNone(self.post())
        self.assertIsNone(self.post(actor=STAFF, lesson=21))
        self.now.return_value = END
        self.assertIsNone(self.post(lesson=12))
        self.assertEqual(self.session()[2:], (END, "system", 2))
        self.assertIsNone(self.session(21)[2])
        self.assertEqual(self.session(12), (END, TEACHER, None, None, 1))

    def test_assignment_and_account_restrictions_apply_to_forms_and_saves(self):
        for actor, lesson in [(TEACHER, 21), ("LE-001-2025", 11), ("ST-101-2026", 11),
                              ("byc33", 11), ("byc34", 11), ("LE-001", 11), (STAFF, 999)]:
            with self.subTest(actor=actor, lesson=lesson):
                self.assertEqual(lectures.controls(self.db, lesson, actor, HIDDEN), "")
                self.assertTrue(self.post(actor=actor, lesson=lesson))
                self.assertIsNone(self.session(lesson))
        self.assertIsNone(self.post(actor=STAFF))
        self.assertTrue(self.post("close", 1, actor="LE-002-2026"))
        self.assertIsNone(self.session()[2])
        self.assertIsNone(self.post("lecture_close", 1))

    def test_academic_year_extends_into_next_calendar_year(self):
        self.now.return_value = "2027-01-10 09:00:00"
        self.assertTrue(self.post(lesson=13, actor="LE-001-2027"))
        self.assertIsNone(self.post(lesson=13))

    def test_exam_excluded_even_with_staff_authority_at_exam_time(self):
        self.now.return_value = "2027-01-10 11:00:00"
        for actor in (STAFF, TEACHER):
            with self.subTest(actor=actor):
                self.assertNotIn("EXAM-ROOM", self.render(user=actor))
                self.assertEqual(lectures.controls(self.db, 14, actor, HIDDEN), "")
                self.assertTrue(self.post(actor=actor, lesson=14))
        self.assertIsNone(self.session(14))
        self.assertEqual(self.events(14), [])

    def test_duplicate_ticket_and_stale_revision_do_not_change_session(self):
        ticket = "a" * 32
        self.assertIsNone(self.post(ticket=ticket))
        self.assertTrue(self.post(ticket=ticket))
        self.assertTrue(self.post("close", 1, ticket=ticket))
        self.assertTrue(self.post("close", 0))
        self.assertEqual(self.events(), [("open", TEACHER, START, 1)])
        self.assertEqual(self.session(), (START, TEACHER, None, None, 1))
        self.assertIsNone(self.post("close", 1, ticket="b" * 32))
        self.assertTrue(self.post("close", 1, ticket="b" * 32))
        self.assertEqual(len(self.events()), 2)

    def test_malformed_requests_do_not_write(self):
        self.assertTrue(self.post(ticket="bad"))
        valid = {"op": ["open"], "lesson": ["11"], "rev": ["0"], "ticket": ["a" * 32]}
        for name, value in (("ticket", ["b" * 32]), ("op", ["open", "close"]),
                            ("lesson", ["11", "21"]), ("rev", []), ("op", ["expire"])):
            with self.subTest(field=name, value=value):
                self.assertTrue(lectures.save(self.db, TEACHER, "a" * 32, {**valid, name: value}))
        self.assertIsNone(self.session())
        self.assertEqual(self.events(), [])

    def test_failed_audit_rolls_back_session_but_preserves_callers_transaction(self):
        self.db.execute("""CREATE TEMP TRIGGER deny_audit BEFORE INSERT ON hub_lecture_log
                           BEGIN SELECT RAISE(ABORT, 'audit failure'); END""")
        self.db.execute("INSERT INTO study_mark VALUES(11,'ST-104','بعذر')")
        self.assertTrue(self.post())
        self.assertIsNone(self.session())
        self.assertEqual(self.events(), [])
        self.assertTrue(self.db.in_transaction)
        self.assertEqual(self.db.execute("SELECT status FROM study_mark WHERE student='ST-104'").fetchone(),
                         ("بعذر",))
        self.db.execute("DROP TRIGGER deny_audit")
        self.assertIsNone(self.post())
        self.db.rollback()
        self.assertIsNone(self.session())
        self.assertEqual(self.events(), [])

    def test_failed_automatic_expiry_rolls_back_the_whole_save(self):
        self.assertIsNone(self.post())
        self.db.execute("""CREATE TEMP TRIGGER deny_expire BEFORE INSERT ON hub_lecture_log
                           WHEN NEW.op='expire' BEGIN SELECT RAISE(ABORT, 'expiry failure'); END""")
        self.now.return_value = END
        self.assertTrue(self.post(lesson=12))
        self.assertIsNone(self.session(12))
        self.assertEqual(self.events(12), [])
        self.assertEqual(self.session(), (START, TEACHER, None, None, 1))
        self.assertEqual(self.events(), [("open", TEACHER, START, 1)])

    def test_read_only_demo_hides_actions_and_qr_even_with_hidden_fields(self):
        self.assertIsNone(self.post())
        self.db.execute("PRAGMA query_only = ON")
        qr = Mock(return_value="QR-CONTENT")
        page = self.render(demo=True, qr=qr)
        self.assertIn("للقراءة فقط", page)
        self.assertIn("برمجة &lt;أ&gt;", page)
        self.assertIn("حاضر 1", page)
        self.assertIn("رُصد 2", page)
        self.assertNotIn(HIDDEN, page)
        self.assertNotIn('method="post"', page)
        self.assertNotIn('name="ticket"', page)
        self.assertNotIn('method="post"', self.render(hidden="", qr=qr))
        self.assertEqual(lectures.controls(self.db, 11, TEACHER, ""), "")
        qr.assert_not_called()

    def test_staff_and_campus_forms_follow_state_and_include_revision(self):
        campus = lectures.controls(self.db, 11, TEACHER, HIDDEN)
        for field in (HIDDEN, 'action="/campus"', 'value="lecture_open"',
                      'name="lesson" value="11"', 'name="rev" value="0"'):
            self.assertIn(field, campus)
        self.assertRegex(campus, r'name="ticket" value="[a-f0-9]{32}"')
        qr = Mock(return_value="QR-CONTENT")
        staff = self.render(qr=qr)
        self.assertIn('name="action" value="lecture"', staff)
        self.assertIn('name="op" value="open"', staff)
        qr.assert_not_called()
        self.assertIsNone(self.post())
        self.assertIn('value="lecture_close"', lectures.controls(self.db, 11, TEACHER, HIDDEN))
        staff = self.render(qr=qr)
        for field in ('name="op" value="close"', 'name="rev" value="1"', "QR-CONTENT"):
            self.assertIn(field, staff)
        qr.assert_called_once_with(11)

    def test_staff_filters_and_teacher_scope(self):
        own = self.render(user=TEACHER, params={"yr": "all", "term": "all"})
        self.assertIn("CS-101", own)
        self.assertNotIn("DB-101", own)
        self.assertNotIn("MA-102", own)
        self.assertNotIn("CS-101", self.render(user="byc33"))
        self.assertIn("MA-102", self.render(period=(2025, 2)))
        page = self.render(period=(2025, 2), params={
            "yr": "2026", "term": "1", "program": "P2", "status": "ready", "q": "db-101"})
        self.assertIn("DB-101", page)
        self.assertNotIn("CS-101", page)
        self.assertNotIn("MA-102", page)


if __name__ == "__main__":
    unittest.main()
