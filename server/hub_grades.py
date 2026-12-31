"""Detailed grades for the existing academic registry. The caller authenticates
the session, verifies CSRF and supplies the working term from the database.
"""
import html
import re
import secrets
import sqlite3
import unicodedata
from collections import namedtuple
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

_BATCH = 10
_TITLES = {'current': 'رصد درجات الفصل الحالي', 'past': 'رصد درجات الفصول السابقة',
           'details': 'تفاصيل درجات الطلاب'}
_STAGES = {'draft': 'قيد الرصد', 'return': 'معاد للتصحيح', 'submit': 'محال إلى العمادة',
           'approve': 'معتمد', None: 'لم يُجدول الاختبار'}
_Course = namedtuple('_Course', 'id yr term code title program level stage rev lesson day start finish')
_COURSES = """SELECT c.id,c.yr,c.term,c.code,c.title,c.program,c.lvl,e.stage,e.rev,e.lesson,
                     x.day,x.start,x.finish
                FROM study_course c LEFT JOIN exam_trial e ON e.course=c.id
                LEFT JOIN study_class x ON x.id=e.lesson AND x.course=c.id"""
_ROSTER = """FROM study_roster r JOIN study_course c ON c.id=r.course
             LEFT JOIN adm_trial a ON a.student=r.student AND a.yr=c.yr AND a.program=c.program
                AND a.level=c.lvl AND a.stage IN ('approved','card')
             LEFT JOIN study_score s ON s.course=r.course AND s.student=r.student"""
_COMMON = {'csrf', 'ticket', 'action', 'view', 'op', 'course', 'rev'}
_STALE = 'تغيّر الكشف أو أُغلق. حدّث الصفحة ثم راجع البيانات.'
_BAD_PARTS = 'راجع بنود التوزيع. يجب أن يكون مجموع الدرجات العظمى 100.'
_NOT_OPEN = 'يلزم تحديد العام والفصل الحاليين قبل الرصد.'


def init(db):
    for ddl in (
        """hub_grade_plan(course INTEGER PRIMARY KEY REFERENCES study_course(id),
                           ticket TEXT NOT NULL UNIQUE REFERENCES study_log(ticket))""",
        """hub_grade_part(course INTEGER NOT NULL REFERENCES hub_grade_plan(course),
                           slot INTEGER NOT NULL CHECK(slot BETWEEN 1 AND 5),
                           label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 48),
                           cap INTEGER NOT NULL CHECK(cap BETWEEN 1 AND 100),
                           PRIMARY KEY(course,slot), UNIQUE(course,label))""",
        """hub_grade_value(course INTEGER NOT NULL,student TEXT NOT NULL,slot INTEGER NOT NULL,
                            points INTEGER NOT NULL CHECK(points BETWEEN 0 AND 100),
                            PRIMARY KEY(course,student,slot),
                            FOREIGN KEY(course,slot) REFERENCES hub_grade_part(course,slot),
                            FOREIGN KEY(course,student) REFERENCES study_score(course,student))""",
        """hub_grade_change(course INTEGER NOT NULL,student TEXT NOT NULL,slot INTEGER NOT NULL,
                             ticket TEXT NOT NULL REFERENCES study_log(ticket),
                             old_points INTEGER,new_points INTEGER NOT NULL,
                             PRIMARY KEY(course,student,slot,ticket),
                             FOREIGN KEY(course,student,slot) REFERENCES hub_grade_value(course,student,slot))"""
    ):
        db.execute('CREATE TABLE IF NOT EXISTS ' + ddl)


@contextmanager
def _atomic(db):
    # Composes with the staff handler's BEGIN IMMEDIATE. No commits of caller work.
    db.execute('SAVEPOINT hub_grades')
    try:
        yield
        db.execute('RELEASE hub_grades')
    except BaseException:
        if db.in_transaction:
            db.execute('ROLLBACK TO hub_grades')
            db.execute('RELEASE hub_grades')
        raise


class _Rejected(Exception):
    pass


def _period_ok(period):
    return (isinstance(period, (tuple, list)) and len(period) == 2 and
            all(type(i) is int for i in period) and 2000 <= period[0] <= 2099 and period[1] in (1, 2))


def _in_period(c, mode, period):
    if mode == 'details':
        return True
    if not _period_ok(period) or not _period_ok((c.yr, c.term)):
        return False
    return (c.yr, c.term) == tuple(period) if mode == 'current' else (c.yr, c.term) < tuple(period)


def _closed(c):
    if c.stage is None:
        return 'يلزم جدولة الاختبار أولًا.'
    if c.stage not in ('draft', 'return'):
        return 'الكشف مغلق أمام الرصد.'
    try:
        day = date.fromisoformat(c.day)
        if (day.isoformat() != c.day or day.year not in (c.yr, c.yr + 1)
                or type(c.start) is not int or type(c.finish) is not int
                or not 0 <= c.start < c.finish < 1440):
            raise ValueError
    except (ValueError, TypeError):
        return 'راجع موعد الاختبار وارتباطه بالمقرر.'
    now = datetime.now(timezone(timedelta(hours=3)))
    if (day, c.finish) > (now.date(), now.hour * 60 + now.minute):
        return 'يُفتح الرصد بعد انتهاء الاختبار.'
    return None


def _parts(db, cid):
    return db.execute('SELECT slot,label,cap FROM hub_grade_part WHERE course=? ORDER BY slot', (cid,)).fetchall()


def _valid(parts):
    return (1 <= len(parts) <= 5 and all(type(p[2]) is int and 1 <= p[2] <= 100 for p in parts)
            and sum(p[2] for p in parts) == 100)


def _consistent(parts, points, score):
    return (_valid(parts) and len(parts) == len(points) and type(score) is int
            and all(type(points.get(i)) is int and 0 <= points[i] <= cap for i, _, cap in parts)
            and sum(points.values()) == score)


def student_parts(db, course, student):
    """Components for the authenticated student's approved result, or []."""
    rows = db.execute("""SELECT p.slot,p.label,p.cap,v.points,s.score """ + _ROSTER + """
        JOIN exam_trial e ON e.course=c.id AND e.stage='approve'
        JOIN hub_grade_part p ON p.course=c.id
        LEFT JOIN hub_grade_value v ON v.course=c.id AND v.student=r.student AND v.slot=p.slot
        WHERE r.course=? AND r.student=? AND a.student IS NOT NULL ORDER BY p.slot""",
                      (course, student)).fetchall()
    if not rows or not _consistent([r[:3] for r in rows], {r[0]: r[3] for r in rows}, rows[0][4]):
        return []
    return [(r[1], r[3], r[2]) for r in rows]


def _number(raw, low, high):
    if not re.fullmatch(r'\d{1,3}', raw) or not low <= int(raw) <= high:
        raise _Rejected(f'أدخل درجة صحيحة من {low} إلى {high} لكل بند.')
    return int(raw)


def _new_plan(f):
    if set(f) - {f'{name}{i}' for i in range(1, 6) for name in ('label', 'max')}:
        raise _Rejected('حقول غير مطابقة لنموذج التوزيع.')
    parts, seen = [], set()
    for i in range(1, 6):
        label = ' '.join(f.get(f'label{i}', '').split())
        maximum = f.get(f'max{i}', '')
        if not label and not maximum:
            continue
        key = unicodedata.normalize('NFKC', label).casefold()
        if not 1 <= len(label) <= 48 or not label.isprintable() or key in seen:
            raise _Rejected('اكتب اسمًا مختلفًا لكل بند في حدود 48 حرفًا.')
        seen.add(key)
        parts.append((i, label, _number(maximum, 1, 100)))
    if not _valid(parts):
        raise _Rejected(_BAD_PARTS)
    return parts


def _batch(f, parts):
    caps, rows = {p[0]: p[2] for p in parts}, {}
    for key, raw in f.items():
        m = re.fullmatch(r'g_(ST-[0-9]{3,8})_([1-5])', key)
        if not m or int(m[2]) not in caps:
            raise _Rejected('بند أو طالب غير مطابق لكشف المقرر.')
        if raw:
            i = int(m[2])
            rows.setdefault(m[1], {})[i] = _number(raw, 0, caps[i])
    if not 1 <= len(rows) <= _BATCH:
        raise _Rejected(f'اختر من طالب واحد إلى {_BATCH} طلاب في الدفعة.')
    for student, points in rows.items():
        if points.keys() != caps.keys() or sum(points.values()) > 100:
            raise _Rejected(f'أكمل جميع بنود {student} دون تجاوز 100. لم تُحفظ الدفعة.')
    return rows


def _insert_plan(db, cid, ticket, parts):
    db.execute('INSERT INTO hub_grade_plan(course,ticket) VALUES(?,?)', (cid, ticket))
    db.executemany('INSERT INTO hub_grade_part(course,slot,label,cap) VALUES(?,?,?,?)',
                   [(cid, *p) for p in parts])


def _record(db, cid, ticket, student, points, previous=None):
    for i, value in points.items():
        old = previous[i] if previous else None
        if old == value:
            continue
        if old is None:
            db.execute('INSERT INTO hub_grade_value(course,student,slot,points) VALUES(?,?,?,?)',
                       (cid, student, i, value))
        elif db.execute("""UPDATE hub_grade_value SET points=?
                           WHERE course=? AND student=? AND slot=? AND points=?""",
                        (value, cid, student, i, old)).rowcount != 1:
            raise _Rejected(_STALE)
        db.execute("""INSERT INTO hub_grade_change(course,student,slot,ticket,old_points,new_points)
                      VALUES(?,?,?,?,?,?)""", (cid, student, i, ticket, old, value))


def _apply(db, actor, ticket, f, period):
    mode, op = f.get('view'), f.get('op')
    if mode not in ('current', 'past') or op not in ('plan', 'batch', 'correct'):
        raise _Rejected('الإجراء غير متاح في هذا العرض.')
    if not _period_ok(period):
        raise _Rejected(_NOT_OPEN)
    if not re.fullmatch('[1-9][0-9]{0,17}', f.get('course', '')) or not re.fullmatch('[1-9][0-9]{0,17}', f.get('rev', '')):
        raise _Rejected(_STALE)
    cid, rev = int(f['course']), int(f['rev'])
    # Reserve the exam revision before reading the roster or writing any marks.
    # Any rejected row also rolls back this reservation.
    if db.execute("""UPDATE exam_trial SET rev=rev+1 WHERE course=? AND rev=?
                     AND stage IN ('draft','return')""", (cid, rev)).rowcount != 1:
        raise _Rejected(_STALE)
    row = db.execute(_COURSES + ' WHERE c.id=?', (cid,)).fetchone()
    if not row or not _in_period(_Course(*row), mode, period):
        raise _Rejected('المقرر خارج الفترة المحددة.')
    c = _Course(*row)
    reason = _closed(c)
    if reason:
        raise _Rejected(reason)
    if db.execute("SELECT 1 FROM sqlite_temp_master WHERE type='table' AND name='hub_grade_demo'").fetchone():
        raise _Rejected('العينة للعرض فقط.')
    if db.execute('SELECT 1 FROM study_log WHERE ticket=? UNION ALL SELECT 1 FROM exam_review WHERE ticket=?',
                  (ticket, ticket)).fetchone():
        raise _Rejected('سبق حفظ هذا الطلب.')
    payload = {k: v for k, v in f.items() if k not in _COMMON}
    target = payload.pop('student', '') if op == 'correct' else None
    db.execute('INSERT INTO study_log(ticket,actor,op,course,student,lesson) VALUES(?,?,?,?,?,?)',
               (ticket, actor, 'grades_' + op, cid, target, c.lesson))
    has_plan = db.execute('SELECT 1 FROM hub_grade_plan WHERE course=?', (cid,)).fetchone()
    if op == 'plan':
        if has_plan or db.execute('SELECT 1 FROM study_score WHERE course=?', (cid,)).fetchone():
            raise _Rejected('سبق حفظ توزيع أو درجات للمقرر. لا يمكن استبدالها.')
        _insert_plan(db, cid, ticket, _new_plan(payload))
        return
    parts = _parts(db, cid)
    if not has_plan or not _valid(parts):
        raise _Rejected('يلزم توزيع سليم من 100 قبل الرصد.')
    if op == 'correct':
        if c.stage != 'return':
            raise _Rejected('يُتاح التصحيح بعد إعادة الكشف من العمادة فقط.')
        note = payload.pop('note', '')
        if not 1 <= len(note) <= 180 or not note.isprintable():
            raise _Rejected('اكتب سبب التصحيح في حدود 180 حرفًا.')
    rows = _batch(payload, parts)
    if op == 'correct' and set(rows) != {target}:
        raise _Rejected('اختر طالبًا واحدًا مطابقًا لسجل التصحيح.')
    for st, points in rows.items():
        registered = db.execute('SELECT s.score ' + _ROSTER + """
              WHERE r.course=? AND r.student=? AND a.student IS NOT NULL""", (cid, st)).fetchone()
        if not registered:
            raise _Rejected(f'لا يوجد تسجيل مستحق مطابق للطالب {st}. لم تُحفظ الدفعة.')
        total = sum(points.values())
        if op == 'batch':
            if registered[0] is not None:
                raise _Rejected(f'سبق رصد درجة {st}. لم تُحفظ الدفعة.')
            db.execute('INSERT INTO study_score(course,student,score) VALUES(?,?,?)', (cid, st, total))
            _record(db, cid, ticket, st, points)
        else:
            old = registered[0]
            previous = dict(db.execute('SELECT slot,points FROM hub_grade_value WHERE course=? AND student=?',
                                       (cid, st)))
            if not _consistent(parts, previous, old):
                raise _Rejected('تعذر مطابقة البنود مع الدرجة المحفوظة.')
            if previous == points:
                raise _Rejected('لم تتغيّر درجات البنود.')
            _record(db, cid, ticket, st, points, previous)
            if db.execute('UPDATE study_score SET score=? WHERE course=? AND student=? AND score=?',
                          (total, cid, st, old)).rowcount != 1:
                raise _Rejected(_STALE)
            db.execute("""INSERT INTO exam_review(ticket,course,actor,op,note,student,old_score,new_score)
                          VALUES(?,?,?,'correct',?,?,?,?)""", (ticket, cid, actor, note, st, old, total))


def save(db, u, ticket, f, period):
    if u != 'byc34':
        return 'هذا الحساب غير مكلّف برصد الدرجات.'
    if (not isinstance(ticket, str) or not re.fullmatch('[a-f0-9]{32}', ticket)
            or not isinstance(f, dict) or len(f) > 64 or any(
                not isinstance(k, str) or not isinstance(v, list) or len(v) != 1 or not isinstance(v[0], str)
                for k, v in f.items()) or f.get('action', ['grades']) != ['grades']
            or f.get('ticket', [ticket]) != [ticket]):
        return 'طلب الرصد غير صالح.'
    try:
        with _atomic(db):
            _apply(db, u, ticket, {k: v[0].strip() for k, v in f.items()}, period)
    except _Rejected as exc:
        return str(exc)
    except sqlite3.IntegrityError:
        return 'يوجد تعارض في السجل. لم تُحفظ أي تغييرات.'
    except sqlite3.OperationalError as exc:
        if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
            return 'يجري حاليًا حفظ طلب آخر. حدّث الصفحة ثم أعد المحاولة.'
        raise
    return None


def seed_demo(db):
    """Add illustrative components only to an isolated, in-memory sample."""
    if any(path for _, _, path in db.execute('PRAGMA database_list')):
        raise ValueError('العينة تتطلب قاعدة بيانات مؤقتة في الذاكرة.')
    init(db)
    with _atomic(db):
        db.execute('CREATE TEMP TABLE IF NOT EXISTS hub_grade_demo(marker INTEGER)')
        for cid, lesson in db.execute("""SELECT e.course,e.lesson FROM exam_trial e
            JOIN study_course c ON c.id=e.course
            WHERE EXISTS(SELECT 1 FROM study_score WHERE course=c.id)
              AND NOT EXISTS(SELECT 1 FROM hub_grade_plan WHERE course=c.id)""").fetchall():
            ticket = secrets.token_hex(16)
            db.execute("INSERT INTO study_log(ticket,actor,op,course,lesson) VALUES(?,'عرض','grades_demo',?,?)",
                       (ticket, cid, lesson))
            _insert_plan(db, cid, ticket, [(1, 'تكليفات', 20), (2, 'تطبيق عملي', 30), (3, 'اختبار نهائي', 50)])
            for student, total in db.execute('SELECT student,score FROM study_score WHERE course=?', (cid,)):
                if type(total) is int and 0 <= total <= 100:
                    _record(db, cid, ticket, student, {1: total // 5, 2: total // 2 - total // 5,
                                                       3: total - total // 2})


def has_plan(db, cid):
    return db.execute('SELECT 1 FROM hub_grade_plan WHERE course=?', (cid,)).fetchone() is not None


def complete(db, cid):
    """Require a matching registered student and a consistent total for every planned result."""
    if not has_plan(db, cid):
        return True
    parts = _parts(db, cid)
    rows = db.execute('SELECT r.student,a.student,s.score ' + _ROSTER + ' WHERE r.course=?', (cid,)).fetchall()
    points = _points(db, cid)
    return bool(rows) and all(a and _consistent(parts, points.get(st, {}), score)
                              for st, a, score in rows)


def _points(db, cid):
    values = {}
    for st, slot, points in db.execute(
            'SELECT student,slot,points FROM hub_grade_value WHERE course=?', (cid,)):
        values.setdefault(st, {})[slot] = points
    return values


def _esc(s):
    return html.escape(str(s), quote=True)


def _form(ctx, c, op):
    args = dict(ticket=secrets.token_hex(16), action='grades', view=ctx['mode'], op=op, course=c.id, rev=c.rev)
    fields = ''.join(f'<input type="hidden" name="{k}" value="{_esc(v)}">' for k, v in args.items())
    return f'<form action="/staff/services" method="post" autocomplete="off">{ctx["hidden"]}{fields}'


def _plan_form(ctx, c):
    lines = []
    for i in range(1, 6):
        required = ' required' if i == 1 else ''
        lines.append(f'<div class="pair"><label>بند {i}<input name="label{i}" maxlength="48"{required}></label>'
                     f'<label>الدرجة العظمى<input type="number" name="max{i}" min="1" max="100" step="1"{required}></label></div>')
    return ('<section class="box"><h2>توزيع درجات المقرر</h2>'
            '<p>حدّد من بند واحد إلى خمسة بنود بمجموع 100. راجعها قبل الحفظ، فالتوزيع ثابت لهذا المقرر بعد اعتماده.</p>'
            + _form(ctx, c, 'plan') + ''.join(lines)
            + '<button>حفظ التوزيع</button></form></section>')


def _inputs(st, parts, values=None):
    fields = []
    for slot, label, cap in parts:
        old = values[slot] if values is not None else ''
        req = ' required' if values is not None else ''
        fields.append(f'<td><input class="mark" aria-label="{_esc(st)} · {_esc(label)} من {cap}" '
                      f'type="number" name="g_{_esc(st)}_{slot}" min="0" max="{cap}" step="1" value="{old}"{req}></td>')
    return ''.join(fields)


def _head(parts):
    cols = ''.join(f'<th scope="col">{_esc(label)}<small>من {cap}</small></th>' for _, label, cap in parts)
    return f'<div class="table-wrap"><table><thead><tr><th scope="col">الطالب</th>{cols}<th scope="col">المجموع</th></tr></thead><tbody>'


def _new_rows(ctx, c, parts, pending):
    lines = [_form(ctx, c, 'batch'), _head(parts)]
    for st in pending[:_BATCH]:
        lines.append(f'<tr><th scope="row"><bdi>{_esc(st)}</bdi></th>{_inputs(st, parts)}<td><output>—</output></td></tr>')
    lines.append('</tbody></table></div><button>حفظ الدرجات المكتملة</button></form>')
    return (f'<section class="box"><h2>دفعة رصد جديدة</h2><p>تظهر أول {min(_BATCH,len(pending))} من {len(pending)} سجلات بانتظار الرصد. '
            'اترك صف الطالب كاملًا فارغًا لتأجيله. الصفر درجة مرصودة. لن تُحفظ الدفعة إذا كان أحد الصفوف المدخلة ناقصًا.</p>'
            + ''.join(lines) + '</section>')


def _changes(db, c):
    rows = db.execute("""SELECT t.stamp,t.actor,d.student,p.label,d.old_points,d.new_points,r.note
        FROM hub_grade_change d JOIN hub_grade_part p ON p.course=d.course AND p.slot=d.slot
        JOIN study_log t ON t.ticket=d.ticket JOIN exam_review r ON r.ticket=d.ticket AND r.course=d.course
        WHERE d.course=? AND d.old_points IS NOT NULL ORDER BY t.rowid DESC,p.slot LIMIT 100""", (c.id,)).fetchall()
    if not rows:
        return ''
    events = ''.join(f'<li><bdi>{_esc(st)}</bdi> · {_esc(name)} من {a} إلى {b} · {_esc(note)}'
                     f'<small><bdi>{_esc(stamp)} · {_esc(actor)}</bdi></small></li>'
                     for stamp, actor, st, name, a, b, note in rows)
    return f'<details class="box"><summary>آخر تعديلات البنود (حتى 100)</summary><ol>{events}</ol></details>'


def render(db, ctx):
    from urllib.parse import urlencode
    mode, user, base, q = ctx['mode'], ctx['user'], ctx['base'], ctx['params']
    dean = user == 'byc2'
    demo = bool(ctx.get('demo'))
    if (mode not in _TITLES or (user != 'byc34' and not (dean and mode == 'details'))
            or base not in ('/staff/services', '/student-services')):
        return '<p class="notice">هذا التقرير خارج نطاق الحساب.</p>'
    period = ctx.get('period')
    if mode != 'details' and not _period_ok(period):
        return '<p class="notice">تُحدّد الشؤون الأكاديمية الفصل النشط من خدمات الطلبة قبل بدء الرصد.</p>'
    def link(**values):
        return base + '?' + _esc(urlencode(dict(view=mode, **values)))
    courses = [_Course(*row) for row in db.execute(_COURSES + ' ORDER BY c.yr DESC,c.term DESC,c.code,c.id')]
    courses = [c for c in courses if _in_period(c, mode, period) and (not dean or c.stage in ('submit','approve'))]
    if not courses:
        return '<p class="notice">لا توجد مقررات متاحة لهذه الفترة ضمن صلاحيات حسابك.</p>'
    if mode != 'details':
        courses.sort(key=lambda c: (_closed(c) is not None, c.stage != 'return'))
    year = q.get('yr', '')
    program = q.get('program', '')
    term = q.get('term', '')
    level = q.get('level', '')
    cid = q.get('course', '')
    selected = [c for c in courses if all(not given or str(actual) == given for given, actual in (
        (year,c.yr), (term,c.term), (program,c.program), (level,c.level), (cid,c.id)))]
    c = selected[0] if selected else None
    def choose(k, label, options, chosen):
        return f'<label>{label}<select name="{k}"><option value="">الكل</option>' + ''.join(
            f'<option value="{_esc(v)}"'+ (' selected' if str(v)==chosen else '') +f'>{_esc(txt)}</option>'
            for v,txt in options)+'</select></label>'
    def name(course):
        return f'{course.code} · {course.title} · {course.yr} / الفصل {course.term} · {ctx["programs"].get(course.program,course.program)}'
    out = ['<section class="box"><h2>تحديد المقرر</h2>', f'<form class="filters" method="get" action="{base}">',
           f'<input type="hidden" name="view" value="{mode}">']
    if mode!='current':
        out.extend([choose('yr','السنة',[(i,i) for i in sorted({c.yr for c in courses},reverse=True)],year),
                    choose('term','الفصل',[(1,'الأول'),(2,'الثاني')],term)])
    out += [choose('program','التخصص',[(i,ctx['programs'].get(i,i)) for i in sorted({c.program for c in courses})],program),
            choose('level','المستوى',[(i,i) for i in sorted({c.level for c in courses})],level),
            choose('course','المقرر',[(x.id,name(x)) for x in courses],cid).replace('>الكل<','>أول مقرر مطابق<',1),
            f'<button>عرض الكشف</button><a class="btn" href="{link()}">إعادة الضبط</a></form></section>']
    if not c:
        return ''.join(out)+'<p class="notice">لا توجد مطابقة. اختر «أول مقرر مطابق» عند تغيير التخصص أو الفترة.</p>'
    # A single scoped roster drives the counts, the grid and the mark-entry rows.
    roster=db.execute('SELECT r.student,s.score '+_ROSTER+
        ' WHERE r.course=? AND a.student IS NOT NULL ORDER BY r.student',(c.id,)).fetchall()
    pending=[st for st,score in roster if score is None]
    completed=len(roster)-len(pending)
    parts=_parts(db,c.id)
    values=_points(db,c.id)
    status=_STAGES.get(c.stage,'غير محدد')
    out.append(f'<section class="box"><div class="line"><h2>{_esc(c.title)} · <bdi>{_esc(c.code)}</bdi></h2><span class="pill">{status}</span></div>'
               f'<p>{_esc(ctx["programs"].get(c.program,c.program))} · المستوى {c.level} · {c.yr} / {c.yr+1} · الفصل {c.term}</p>'
               f'<div class="stats"><div><small>المسجلون</small><b>{len(roster)}</b></div><div><small>تم الرصد</small><b>{completed}</b></div>'
               f'<div><small>المتبقي</small><b>{len(pending)}</b></div></div>')
    if parts:
        out.append('<div class="chips">'+''.join(f'<span class="pill">{_esc(label)} · {cap}</span>' for _,label,cap in parts)+'</div>')
    elif completed:
        out.append('<p class="notice">سُجّلت درجات إجمالية لهذا المقرر دون بنود. لا يُعاد توزيعها تلقائيًا.</p>')
    elif mode=='details':
        out.append('<p class="muted">لم يُحدّد توزيع لهذا المقرر بعد.</p>')
    if mode != 'details' and _closed(c):
        out.append(f'<small>{_closed(c)}</small>')
    if not demo:
        out.append('<div class="links"><a class="btn" href="/staff#exams">مراجعة الاختبارات والاعتماد</a>')
        if not dean:
            out.append('<a class="btn" href="/staff#study">الملف الأكاديمي</a>')
        out.append('</div>')
    out.append('</section>')
    eligible=not demo and user=='byc34' and mode!='details' and ctx.get('hidden') and not _closed(c)
    if eligible and not parts and not completed:
        out.append(_plan_form(ctx,c))
    if not roster:
        return ''.join(out)+'<p class="notice">لم يُسجّل طلاب مؤهلون في المقرر بعد.</p>'
    if eligible and _valid(parts) and pending:
        out.append(_new_rows(ctx,c,parts,pending))
    raw=q.get('page','')
    pages=(len(roster)+24)//25
    page=min(pages,int(raw)) if re.fullmatch('[1-9][0-9]{0,8}',raw) else 1
    out.append('<section class="box"><h2>سجل الدرجات</h2>'+_head(parts))
    for st,score in roster[(page-1)*25:page*25]:
        row=values.get(st,{})
        consistent=_consistent(parts,row,score)
        cells=''.join(f'<td>{row[i] if consistent else "—"}</td>' for i,_,_ in parts)
        total='لم تُرصد' if score is None else f'<bdi>{score} / 100</bdi>'
        if score is not None and parts and not consistent:
            total='تحتاج إلى مطابقة'
        out.append(f'<tr><th scope="row"><bdi>{_esc(st)}</bdi></th>{cells}<td>{total}</td></tr>')
        if eligible and c.stage=='return' and consistent:
            out.append(f'<tr><td colspan="{len(parts)+2}"><details><summary>تصحيح بنود {_esc(st)}</summary>'+_form(ctx,c,'correct')
                       +f'<input type="hidden" name="student" value="{_esc(st)}">'+_head(parts)
                       +f'<tr><th scope="row">{_esc(st)}</th>'+_inputs(st,parts,row)+f'<td><output>{score}</output></td></tr></tbody></table></div>'
                       +'<label>سبب التصحيح<input required name="note" maxlength="180"></label><button>حفظ التصحيح</button></form></details></td></tr>')
    out.append('</tbody></table></div>')
    if pages>1:
        out.append(f'<nav class="links" aria-label="صفحات الكشف"><b>صفحة {page} من {pages}</b>')
        for n,title in ((page-1,'السابقة'),(page+1,'التالية')):
            if 1<=n<=pages:out.append(f'<a class="btn" href="{link(course=c.id,page=n)}">{title}</a>')
        out.append('</nav>')
    out.append('</section>'+_changes(db,c))
    return ''.join(out)
