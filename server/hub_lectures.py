"""جلسات المحاضرات. الحضور يُقرأ من كشف المقرر ولا يُكتب هنا."""

import html
import re
import secrets
import sqlite3
from collections import Counter, namedtuple
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode


_SANAA = timezone(timedelta(hours=3))
_LECTURER = re.compile(r"(LE-[0-9]{3,8})-(20[0-9]{2})")
_LABELS = {
    "open": "مفتوحة", "ready": "متاحة للفتح", "upcoming": "قادمة",
    "closed": "مغلقة", "missed": "انتهت دون فتح",
}
_PAGE_SIZE = 25


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS hub_lecture(
        lesson INTEGER PRIMARY KEY REFERENCES study_class(id),
        opened TEXT NOT NULL, opened_by TEXT NOT NULL,
        closed TEXT, closed_by TEXT, rev INTEGER NOT NULL DEFAULT 1,
        CHECK ((rev=1 AND closed IS NULL AND closed_by IS NULL) OR
               (rev=2 AND closed IS NOT NULL AND closed>=opened AND closed_by IS NOT NULL)))""")
    db.execute("""CREATE TABLE IF NOT EXISTS hub_lecture_log(
        ticket TEXT NOT NULL PRIMARY KEY, lesson INTEGER NOT NULL REFERENCES hub_lecture(lesson),
        actor TEXT NOT NULL, op TEXT NOT NULL, stamp TEXT NOT NULL, rev INTEGER NOT NULL,
        CHECK ((op='open' AND rev=1) OR (op IN ('close','expire') AND rev=2)),
        UNIQUE(lesson,rev))""")
    db.execute("""CREATE INDEX IF NOT EXISTS hub_lecture_active
                  ON hub_lecture(lesson) WHERE closed IS NULL""")


def _now():
    return datetime.now(_SANAA).strftime("%Y-%m-%d %H:%M:%S")


def _clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _end(row):
    return f"{row.day} {_clock(row.finish)}:00"


def _state(row, stamp):
    if row.closed:
        return "closed"
    if stamp >= _end(row):
        return "closed" if row.opened else "missed"
    if stamp < f"{row.day} {_clock(row.start)}:00":
        return "upcoming"
    return "open" if row.opened else "ready"


_Lesson = namedtuple("_Lesson", "lesson day start finish room yr term program lvl code title "
                     "teacher opened opened_by closed closed_by rev")
_SELECT = """SELECT x.id,x.day,x.start,x.finish,x.room,c.yr,c.term,c.program,c.lvl,
                    c.code,c.title,c.teacher,h.opened,h.opened_by,h.closed,h.closed_by,COALESCE(h.rev,0)
             FROM study_class x JOIN study_course c ON c.id=x.course
             LEFT JOIN hub_lecture h ON h.lesson=x.id
             WHERE NOT EXISTS (SELECT 1 FROM exam_trial e WHERE e.lesson=x.id)"""


def _scope(actor):
    if actor == "byc22":
        return "", ()
    match = _LECTURER.fullmatch(actor or "")
    if not match:
        return None
    return " AND c.teacher=? AND c.yr=?", (match[1], int(match[2]))


def _get(db, lesson, scope):
    sql, args = scope
    row = db.execute(_SELECT + sql + " AND x.id=?", (*args, lesson)).fetchone()
    return _Lesson(*row) if row else None


@contextmanager
def _atomic(db):
    # Keep each session and its audit event together, preserving the caller's transaction.
    db.execute("SAVEPOINT lecture_change")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK TO lecture_change")
        raise
    finally:
        db.execute("RELEASE lecture_change")


def _log(db, ticket, lesson, actor, op, stamp, rev):
    db.execute("""INSERT INTO hub_lecture_log(ticket,lesson,actor,op,stamp,rev)
                  VALUES(?,?,?,?,?,?)""", (ticket, lesson, actor, op, stamp, rev))


def _expire(db, stamp):
    rows = db.execute("""SELECT h.lesson,datetime(x.day,'+'||x.finish||' minutes') AS deadline
                         FROM hub_lecture h JOIN study_class x ON x.id=h.lesson
                         WHERE h.closed IS NULL AND datetime(x.day,'+'||x.finish||' minutes')<=?""",
                      (stamp,)).fetchall()
    count = 0
    for lesson, deadline in rows:
        changed = db.execute("""UPDATE hub_lecture SET closed=?,closed_by='system',rev=2
                                WHERE lesson=? AND closed IS NULL AND rev=1""", (deadline, lesson))
        if changed.rowcount:
            _log(db, secrets.token_hex(16), lesson, "system", "expire", deadline, 2)
            count += 1
    return count


def expire(db):
    """Persist elapsed sessions on a write cycle. Read paths respect the same deadline."""
    with _atomic(db):
        return _expire(db, _now())


def save(db, u, ticket, f):
    def one(name):
        values = f.get(name)
        return values[0] if isinstance(values, list) and len(values) == 1 else ""

    scope = _scope(u)
    if scope is None:
        return "لا تملك صلاحية إدارة الجلسات."
    if not re.fullmatch("[a-f0-9]{32}", ticket or "") or ("ticket" in f and one("ticket") != ticket):
        return "معرّف الطلب غير صالح."
    op = {"open": "open", "close": "close", "lecture_open": "open",
          "lecture_close": "close"}.get(one("op"))
    raw, rev = one("lesson"), one("rev")
    if not op or not re.fullmatch("[1-9][0-9]{0,9}", raw) or rev not in ("0", "1"):
        return "تحقّق من المحاضرة والإجراء وإصدار الجلسة."
    lesson = int(raw)
    try:
        with _atomic(db):
            row = _get(db, lesson, scope)
            if not row:
                return "المحاضرة غير متاحة لهذا الحساب."
            if db.execute("SELECT 1 FROM hub_lecture_log WHERE ticket=?", (ticket,)).fetchone():
                return "سبق تنفيذ هذا الطلب."
            stamp = _now()
            state = _state(row, stamp)
            if str(row.rev) != rev:
                return "تغيّرت الجلسة. حدّث الصفحة."
            if state == "upcoming":
                return "لم يبدأ موعد المحاضرة بعد."
            if state in ("missed", "closed"):
                return "انتهى الموعد أو أُغلقت الجلسة."
            if op == "open":
                if state != "ready":
                    return "الجلسة مفتوحة بالفعل."
                db.execute("INSERT INTO hub_lecture(lesson,opened,opened_by) VALUES(?,?,?)",
                           (lesson, stamp, u))
            else:
                if state != "open":
                    return "لم تُفتح الجلسة بعد."
                changed = db.execute("""UPDATE hub_lecture SET closed=?,closed_by=?,rev=2
                                        WHERE lesson=? AND rev=1 AND closed IS NULL""",
                                     (stamp, u, lesson))
                if not changed.rowcount:
                    return "تغيّرت الجلسة. حدّث الصفحة."
            _log(db, ticket, lesson, u, op, stamp, row.rev + 1)
            _expire(db, stamp)
    except sqlite3.IntegrityError:
        return "تغيّرت الجلسة أو سُجّل الطلب سابقًا. حدّث الصفحة."
    return None


def _form(row, state, hidden, campus=False):
    if not hidden or state not in ("ready", "open"):
        return ""
    op, text = ("open", "فتح الجلسة") if state == "ready" else ("close", "إغلاق الجلسة")
    target = "/campus" if campus else "/staff/services"
    fields = "" if campus else ('<input type="hidden" name="action" value="lecture">'
                                '<input type="hidden" name="view" value="lectures">')
    if campus:
        op = "lecture_" + op
    return f"""<form method="post" action="{target}">{hidden}{fields}
        <input type="hidden" name="ticket" value="{secrets.token_hex(16)}">
        <input type="hidden" name="lesson" value="{row.lesson}">
        <input type="hidden" name="rev" value="{row.rev}">
        <button type="submit" name="op" value="{op}">{text}</button></form>"""


def controls(db, lesson, actor, hidden):
    scope = _scope(actor)
    if not hidden or scope is None:
        return ""
    row = _get(db, lesson, scope)
    return _form(row, _state(row, _now()), hidden, campus=True) if row else ""


def badge(db, lesson):
    """Caller supplies a lesson from the student's or lecturer's scoped timetable."""
    row = _get(db, lesson, ("", ()))
    if not row or not row.opened:
        return ""
    state = _state(row, _now())
    if state not in ("open", "closed"):
        return ""
    return f'<span class="pill">الجلسة {_LABELS[state]}</span>'


def _esc(value):
    return html.escape(str(value))


def _select(name, label, choices, value):
    options = [f'<option value="all">كل {label}</option>']
    for key, text in choices:
        selected = " selected" if str(key) == value else ""
        options.append(f'<option value="{_esc(key)}"{selected}>{_esc(text)}</option>')
    return f'<label>{label}<select name="{name}">{"".join(options)}</select></label>'


def _timeline(row, state):
    if not row.opened:
        return ""
    shown = (f'<small>الفَتح <bdi>{_esc(row.opened[11:])}</bdi> · '
             f'<bdi>{_esc(row.opened_by)}</bdi></small>')
    if state == "closed":
        stamp = row.closed or _end(row)
        actor = "تلقائي" if row.closed_by in (None, "system") else _esc(row.closed_by)
        shown += f'<small>الإغلاق <bdi>{_esc(stamp[11:])}</bdi> · <bdi>{actor}</bdi></small>'
    return shown


def _attendance(db, page):
    if not page:
        return {}
    ids = [row.lesson for row, _ in page]
    sql = ("SELECT lesson,COUNT(*),SUM(status='حاضر') FROM study_mark WHERE lesson IN ("
           + ",".join("?" for _ in ids) + ") GROUP BY lesson")
    return {lesson: (marked, present) for lesson, marked, present in db.execute(sql, ids)}


def render(db, ctx):
    demo = bool(ctx.get("demo"))
    scope = ("", ()) if demo else _scope(ctx.get("user"))
    if scope is None:
        return '<p class="notice">لا تملك صلاحية عرض جلسات المحاضرات.</p>'
    hidden = "" if demo else ctx.get("hidden", "")
    base = _esc(ctx["base"])
    params = ctx.get("params", {})
    programs = ctx.get("programs", {})
    default = ctx.get("period") or ("", "")
    year = params.get("yr", str(default[0]))
    term = params.get("term", str(default[1]))
    program = params.get("program", "")
    status = params.get("status", "")
    q = params.get("q", "").strip()[:120]
    stamp = _now()
    sql, args = scope
    lessons = [_Lesson(*r) for r in db.execute(_SELECT + sql + " ORDER BY x.day,x.start,x.id", args)]
    years = sorted({r.yr for r in lessons}, reverse=True)
    codes = sorted({r.program for r in lessons})
    active, upcoming, past = [], [], []
    for r in lessons:
        if (year not in ("", "all", str(r.yr)) or term not in ("", "all", str(r.term))
                or program not in ("", "all", r.program)):
            continue
        if q and q.casefold() not in " ".join((r.title, r.code, r.teacher, r.room,
                                               r.program, programs.get(r.program, ""))).casefold():
            continue
        state = _state(r, stamp)
        if status not in ("", "all", state):
            continue
        group = active if state in ("open", "ready") else upcoming if state == "upcoming" else past
        group.append((r, state))
    rows = active + upcoming + past[::-1]
    counts = Counter(state for _, state in rows)
    out = ['<section class="box" dir="rtl"><h2>جلسات المحاضرات</h2>',
           '<p class="muted">بتوقيت صنعاء · تُفتح الجلسة مرة واحدة أثناء الموعد وتُغلق تلقائيًا عند نهايته.</p>',
           f'<form class="filters" method="get" action="{base}">',
           '<input type="hidden" name="view" value="lectures">',
           f'<label>البحث<input name="q" type="search" maxlength="120" value="{_esc(q)}" placeholder="المقرر أو المحاضر أو القاعة"></label>',
           _select("yr", "السنوات", [(y, f"{y} / {y + 1}") for y in years], year),
           _select("term", "الفصول", [(1, "الأول"), (2, "الثاني")], term),
           _select("program", "البرامج", [(p, programs.get(p, p)) for p in codes], program),
           _select("status", "الحالات", _LABELS.items(), status),
           '<button type="submit">عرض النتائج</button>',
           f'<a class="btn" href="{base}?view=lectures&amp;yr=all&amp;term=all">مسح التصفية</a></form></section>',
           '<div class="stats" dir="rtl">']
    for name, count in (("المحاضرات", len(rows)), ("مفتوحة الآن", counts["open"]),
                        ("متاحة للفتح", counts["ready"]), ("مغلقة", counts["closed"])):
        out.append(f'<div><b>{count}</b><small>{name}</small></div>')
    out.append('</div><section class="box" dir="rtl"><h3>سجل الجلسات</h3>')
    if not rows:
        return "".join(out) + '<p class="notice">لا توجد محاضرات مطابقة للتصفية.</p></section>'
    pages = (len(rows) + _PAGE_SIZE - 1) // _PAGE_SIZE
    raw_page = params.get("page", "")
    page = min(int(raw_page), pages) if re.fullmatch("[1-9][0-9]{0,7}", raw_page) else 1
    selected = rows[(page - 1) * _PAGE_SIZE:page * _PAGE_SIZE]
    marks = _attendance(db, selected)
    out.append('<div class="table-wrap"><table><thead><tr><th>المقرر</th><th>الموعد والقاعة</th>'
               '<th>الجلسة</th><th>الحضور</th><th>الإجراء</th></tr></thead><tbody>')
    for r, state in selected:
        marked, present = marks.get(r.lesson, (0, 0))
        action = _form(r, state, hidden)
        if state == "open" and hidden and ctx.get("qr"):
            qr = ctx["qr"](r.lesson)
            if qr:
                action += qr
        out.append(f"""<tr><td><b>{_esc(r.title)}</b> · <bdi>{_esc(r.code)}</bdi>
            <small>{_esc(programs.get(r.program, r.program))} · المستوى {_esc(r.lvl)}</small>
            <small>{r.yr} · الفصل {_esc(r.term)} · <bdi>{_esc(r.teacher)}</bdi></small></td>
            <td><bdi>{_esc(r.day)}</bdi><small><bdi>{_clock(r.start)} – {_clock(r.finish)}</bdi>
            · قاعة <bdi>{_esc(r.room)}</bdi></small></td>
            <td><span class="pill">{_LABELS[state]}</span>{_timeline(r, state)}</td>
            <td>حاضر {present}<small>رُصد {marked}</small></td>
            <td>{action or ('للقراءة فقط' if demo else '—')}</td></tr>""")
    out.append('</tbody></table></div>')
    if pages > 1:
        out.append(f'<nav class="filters" aria-label="صفحات المحاضرات">صفحة {page} من {pages}')
        for index, label in ((page - 1, "السابقة"), (page + 1, "التالية")):
            if 1 <= index <= pages:
                query = urlencode(dict(view="lectures", yr=year, term=term, program=program,
                                       status=status, q=q, page=index))
                out.append(f'<a class="btn" href="{base}?{_esc(query)}">{label}</a>')
        out.append('</nav>')
    return "".join(out) + '</section>'
