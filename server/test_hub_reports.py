"""Exercise the HTML reports against a fresh, synthetic SQLite roster per test."""

import re
import sqlite3
import unittest
from html import escape, unescape
from urllib.parse import parse_qs, urlsplit

from hub_reports import render


SCHEMA = """
create table adm_trial(
    student text, yr integer, program text, track text, level integer, docs text,
    photos integer, rev integer default 1, stage text default 'open', primary key(student,yr));
create table study_course(
    id integer primary key, yr integer, program text, lvl integer, term integer, code text,
    title text, credits integer, teacher text, unique(yr,program,lvl,term,code));
create table study_roster(course integer, student text, primary key(course,student));
create table study_score(course integer, student text, score integer check(score between 0 and 100),
    primary key(course,student));
create table exam_trial(course integer primary key, lesson integer unique not null,
    stage text default 'draft', rev integer default 1);
"""


def plain(fragment):
    return unescape(re.sub(r"<[^>]*>", "", fragment))


def rows(html):
    """Read cells alone, so filter options and totals cannot satisfy row assertions."""
    return [[plain(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
            for row in re.findall(r"<tr>(.*?)</tr>", html, re.S) if "<td>" in row]


def stats(html):
    return {label: plain(value) for label, value in
            re.findall(r"<small>(.*?)</small><b>(.*?)</b>", html, re.S)}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        self.programs = {"P1": "التخصص الأول", "P2": "التخصص الثاني"}

    def course(self, cid, *, year=2026, term=1, program="P1", level=1, credits=1,
               stage="approve", title="مقرر تجريبي"):
        self.db.execute("insert into study_course values(?,?,?,?,?,?,?,?,?)",
                        (cid, year, program, level, term, f"C-{cid:03}", title, credits, "LE-100"))
        if stage is not None:
            self.db.execute("insert into exam_trial(course,lesson,stage) values(?,?,?)",
                            (cid, cid, stage))

    def admit(self, student, *, year=2026, program="P1", level=1, track="first", stage="approved"):
        self.db.execute("insert into adm_trial(student,yr,program,level,track,stage) values(?,?,?,?,?,?)",
                        (student, year, program, level, track, stage))

    def enroll(self, cid, student, score=None):
        self.db.execute("insert into study_roster values(?,?)", (cid, student))
        if score is not None:
            self.db.execute("insert into study_score values(?,?,?)", (cid, student, score))

    def report(self, mode, role="byc34", *, base="/student-services", period=(2026, 1),
               is_demo=False, **params):
        context = dict(mode=mode, user=role, base=base, programs=self.programs,
                       period=period, demo=is_demo, params=params)
        self.db.execute("pragma query_only=on")
        try:
            return render(self.db, context)
        finally:
            self.db.execute("pragma query_only=off")

    def test_session_controls_access_before_any_query(self):
        for user, mode, base in [
            ("byc2", "missing", "/student-services"),
            ("byc22", "semester", "/staff/services"),
            ("byc1", "success", "/student-services"),
            (None, "semester", "/student-services"),
            ("byc34", "unknown", "/staff/services"),
            ("byc34", "semester", "/other"),
        ]:
            with self.subTest(user=user, mode=mode, base=base):
                html = render(None, dict(user=user, mode=mode, base=base, params={"user": "byc34"}))
                self.assertIn("لا تملك صلاحية", html)
                self.assertNotIn("<form", html)

    def test_roster_requires_matching_approved_admission(self):
        self.course(1)
        self.admit("ST-100")
        self.admit("ST-101", stage="card")
        self.admit("ST-102", stage="open")
        self.admit("ST-103", level=2, track="transfer")
        self.admit("ST-104", program="P2")
        self.admit("ST-105", year=2025)
        # ST-106 has no admission. ST-107 has a score but no enrollment.
        self.admit("ST-107")
        self.db.execute("insert into study_score values(1,'ST-107',100)")
        for i in range(100, 107):
            self.enroll(1, f"ST-{i}", 60 if i % 2 == 0 else None)
        self.assertEqual([r[0] for r in rows(self.report("semester"))], ["ST-100", "ST-101"])
        self.assertEqual([r[0] for r in rows(self.report("missing"))], ["ST-101"])
        self.assertEqual(stats(self.report("success"))["تغطية الرصد"], "1 / 2 (50.0%)")

    def test_period_program_level_track_course_and_exact_student(self):
        self.course(1)
        self.course(2, program="P2")
        self.course(3, level=4)
        self.course(4, year=2025)
        self.course(5, term=2)
        self.admit("ST-100")
        self.admit("ST-101", track="transfer")
        self.admit("ST-102", program="P2")
        self.admit("ST-103", level=4, track="bridge")
        self.admit("ST-100", year=2025, track="transfer")
        for cid, student, score in [(1, 100, 60), (1, 101, 70), (2, 102, 80),
                                    (3, 103, 90), (4, 100, 30), (5, 100, 10)]:
            self.enroll(cid, f"ST-{student}", score)
        for filters, expected in [
            (dict(program="P1", level="1"), [(100, 60), (101, 70)]),
            (dict(program="P2"), [(102, 80)]),
            (dict(level="4"), [(103, 90)]),
            (dict(track="bridge"), [(103, 90)]),
            (dict(track="transfer", course="1"), [(101, 70)]),
            (dict(student=" st-100 "), [(100, 60)]),
            (dict(yr="2025", track="transfer"), [(100, 30)]),
            (dict(term="2"), [(100, 10)]),
            (dict(period=None), [(100, 10)]),
            (dict(program="P2", course="1"), []),
            (dict(student="ST-10"), []),
        ]:
            with self.subTest(**filters):
                actual = [(r[0], r[6]) for r in rows(self.report("semester", **filters))]
                self.assertEqual(actual, [(f"ST-{st}", f"{score:.2f}") for st, score in expected])

    def test_invalid_filter_never_widens_results(self):
        self.course(1)
        self.admit("ST-100")
        self.enroll(1, "ST-100", 50)
        for field, value in dict(program="P3", level="5", course="2", track="unknown",
                                 yr="2024", term="3", student="x" * 33).items():
            with self.subTest(field=field):
                html = self.report("semester", **{field: value})
                self.assertEqual(rows(html), [])
                self.assertIn("راجع الفترة", html)

    def test_approval_scope_includes_filter_options_and_course_details(self):
        self.admit("ST-100")
        self.admit("ST-101")
        for cid, stage in enumerate(("approve", "draft", "submit", "return", None), 1):
            self.course(cid, stage=stage)
            self.enroll(cid, "ST-100", cid * 10)
        self.enroll(1, "ST-101")  # Incomplete legacy record in an approved course.
        for mode, role in [("semester", "byc2"), ("success", "byc2"), ("success", "byc34")]:
            with self.subTest(mode=mode, role=role):
                html = self.report(mode, role, base="/staff/services", user="byc34")
                self.assertEqual(len(rows(html)), 1)
                self.assertEqual(stats(html)["المتوسط الموزون"], "10.00")
                self.assertNotIn("ST-101", html)
                self.assertIn("C-001", html)
                for cid in range(2, 6):
                    self.assertNotIn(f"C-{cid:03}", html)
        html = self.report("semester", "byc34", student="ST-100")
        self.assertEqual(stats(html)["الدرجات المعتمدة"], "1")
        self.assertEqual(rows(html)[0][6:8], ["30.00", "غير معتمد بالكامل"])
        for label in ("مسودة", "بانتظار الاعتماد", "معاد للتصحيح", "لا يوجد اختبار مسجل"):
            self.assertIn(label, rows(html)[0][-1])

    def test_zero_is_recorded_and_only_marked_credits_contribute(self):
        self.course(1, credits=3)
        self.course(2, credits=1, stage="draft")
        self.course(3, credits=5, stage=None)
        for student in ("ST-100", "ST-101", "ST-102"):
            self.admit(student)
        self.enroll(1, "ST-100", 0)
        self.enroll(2, "ST-100", 80)
        self.enroll(3, "ST-100")
        self.enroll(1, "ST-101", 100)
        self.enroll(2, "ST-102")
        self.enroll(3, "ST-102")
        html = self.report("semester")
        self.assertEqual(stats(html)["المتوسط الموزون"], "54.29")  # (80 + 3*100) / 7
        self.assertEqual(rows(html)[0][4:8], ["2 / 3 (66.7%)", "4 / 9", "20.00", "رصد غير مكتمل"])
        self.assertIn("0 / 100", rows(html)[0][-1])
        self.assertEqual(rows(html)[2][6], "—")
        missing = self.report("missing")
        self.assertEqual(stats(missing), {"درجات غير مرصودة": "3", "الطلاب المعنيون": "2",
                                          "المقررات المعنية": "2", "تغطية الرصد": "3 / 6 (50.0%)"})
        self.assertEqual([(r[0], r[1].split()[0]) for r in rows(missing)],
                         [("ST-102", "C-002"), ("ST-100", "C-003"), ("ST-102", "C-003")])
        self.assertIn("اكتمل رصد", self.report("missing", course="1"))
        self.assertIn("لا توجد سجلات", self.report("missing", student="ST-999"))

    def test_success_threshold_counts_marks_and_includes_equal_scores(self):
        self.course(1, credits=3)
        self.course(2, credits=1)
        for i, score in enumerate((0, 50, 80, None), 100):
            self.admit(f"ST-{i}")
            self.enroll(1, f"ST-{i}", score)
        self.enroll(2, "ST-100", 100)
        for threshold, passed, failed, rate, overall in [
            ("0", "3", "0", "100.0%", "100.0%"),
            ("50", "2", "1", "66.7%", "75.0%"),
            ("٥٠٫٠١", "1", "2", "33.3%", "50.0%"),
            ("100", "0", "3", "0.0%", "25.0%"),
        ]:
            with self.subTest(threshold=threshold):
                html = self.report("success", threshold=threshold)
                self.assertEqual(rows(html)[0][4:], ["3 / 4 (75.0%)", "43.33", passed, failed, rate])
                self.assertEqual(stats(html)["نسبة النجاح"], overall)
                self.assertEqual(stats(html)["المتوسط الموزون"], "49.00")
        self.assertEqual(stats(self.report("success", is_demo=True))["نسبة النجاح"], "75.0%")
        for params in [dict(demo="1"), dict(is_demo=True, threshold=""), dict(threshold="-1"),
                       dict(threshold="100.01"), dict(threshold="50.001"), dict(threshold="NaN")]:
            with self.subTest(**params):
                html = self.report("success", **params)
                self.assertEqual(stats(html)["نسبة النجاح"], "—")
                self.assertEqual(rows(html)[0][-3:], ["—", "—", "—"])

    def test_pagination_counts_students_courses_and_missing_pairs_separately(self):
        self.course(27)
        self.course(28, stage="draft")
        self.course(29, stage=None)
        for cid in range(1, 27):
            student = f"ST-{100 + cid}"
            self.admit(student)
            self.course(cid)
            self.enroll(cid, student, 65)
            self.enroll(28, student)
            self.enroll(29, student)
        self.enroll(27, "ST-125", 55)
        self.enroll(1, "ST-126", 55)
        for mode, total, last in [("success", 27, 2), ("semester", 26, 2), ("missing", 52, 3)]:
            with self.subTest(mode=mode):
                pages = [self.report(mode, page=str(p), program="P1", track="first", threshold="60")
                         for p in range(1, last + 1)]
                self.assertIn(f"الصفحة 1 من {last} · {total} نتيجة", pages[0])
                self.assertEqual(len(rows(pages[0])), 25)
                records = [tuple(r[:2]) for page in pages for r in rows(page)]
                self.assertEqual(len(records), total)
                self.assertEqual(len(set(records)), total)
                self.assertEqual(rows(self.report(mode, page="999", threshold="60")), rows(pages[-1]))
                self.assertEqual(rows(self.report(mode, page="-3", threshold="60")), rows(pages[0]))
                link = re.search(r'<a [^>]*href="([^"]+)">2</a>', pages[0]).group(1)
                query = parse_qs(urlsplit(unescape(link)).query)
                self.assertEqual(query["track"], ["first"])
                self.assertEqual(query["program"], ["P1"])
                self.assertEqual(query["view"], [mode])
                if mode == "success":
                    self.assertEqual(query["threshold"], ["60"])
                elif mode == "semester":
                    self.assertIn("التفاصيل (4)", rows(pages[-1])[0][-1])

    def test_no_period_or_no_marks_never_produces_a_spurious_percentage(self):
        empty = self.report("success", period=None, threshold="50")
        self.assertIn("لا تتوفر فترات", empty)
        self.assertEqual(stats(empty), {})
        self.course(1)
        self.admit("ST-100")
        self.enroll(1, "ST-100")
        html = self.report("success", threshold="0")
        self.assertEqual(stats(html)["نسبة النجاح"], "—")
        self.assertEqual(stats(html)["المتوسط الموزون"], "—")
        self.assertEqual(rows(html)[0][4:], ["0 / 1 (0.0%)", "—", "—", "—", "—"])
        self.assertEqual(rows(self.report("semester", "byc2")), [])

    def test_html_escapes_input_and_stored_text(self):
        student = 'ST-"<&>\''
        title = 'مقرر <خاص> "أ" & ب'
        self.programs["P1"] = "تخصص <أ> & 'ب'"
        self.admit(student)
        self.course(1, title=title)
        self.enroll(1, student)
        for mode in ("semester", "missing", "success"):
            with self.subTest(mode=mode):
                html = self.report(mode, student=student)
                for value in (title, self.programs["P1"]):
                    self.assertIn(escape(value), html)
                    self.assertNotIn(value, html)
                if mode != "success":
                    self.assertIn(f'value="{escape(student)}"', html)
                    self.assertNotIn(student, html)
                    self.assertEqual(rows(html)[0][0], student)
                else:
                    self.assertIn("&amp;course=1", html)
                    self.assertNotIn("&course=1", html)


if __name__ == "__main__":
    unittest.main()
