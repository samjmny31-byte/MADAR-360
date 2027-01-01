"""سجل يومي للقراءة فقط. ربط الزيارة بالحساب صريح ومستقل عن رمز البوابة."""

from datetime import date, datetime, timedelta, timezone
from html import escape
import re
from urllib.parse import urlencode


_YEMEN = timezone(timedelta(hours=3))
_DAY = '2026-12-30'
_SAMPLES = {
    'ST': ('ST-901', 'ST-901-2026', 'study', 'lesson'),
    'LE': ('LE-902', 'LE-902-2026', 'teach', 'teach'),
    'EM': ('EM-903', 'demo-em', 'work', 'work'),
    'AD': ('AD-904', 'demo-ad', 'work', 'meeting'),
    'VI': ('VI-905', 'demo-vi', 'visit', 'visit'),
}
_CAMPUS = re.compile(r'((?:ST|LE)-[0-9]{3,8})-(20[0-9]{2})')
_STAFF = re.compile(r'byc(?:[1-9]|[1-4][0-9]|5[01])')
_GATE = re.compile(r'(?:ST|LE|EM|AD|VI)-[0-9]{3,8}')
_PAGE_SIZE = 25
_TASKS = {'add': 'إضافة مهمة', 'finish': 'إنجاز مهمة', 'reopen': 'إعادة فتح مهمة'}
_RECORDS = {'draft': 'حفظ مسودة', 'submit': 'إحالة للمراجعة',
            'reviewed': 'تأكيد المراجعة', 'returned': 'إعادة للتصحيح'}


def seed_demo(db):
    """Populate only the fresh, isolated example. No passwords, sessions or activation."""
    if db.execute('PRAGMA database_list').fetchone()[2]:
        raise ValueError('The example requires an in-memory database')
    for i, (code, account, reason, activity) in enumerate(_SAMPLES.values(), 1):
        visit = f'{900+i:04}' + '0' * 28
        for j, (op, clock) in enumerate(((f'in:{reason}', '07:35:00'),
                                         (f'log:{activity}', '08:05:00'), ('out:end', '12:20:00'))):
            db.execute('INSERT INTO gate_events(ticket,code,event,visit,stamp,actor) VALUES(?,?,?,?,?,?)',
                       (visit[:-1] + str(j), code, op, visit, _DAY + 'T' + clock + '+03:00', 'byc13'))
        db.execute('INSERT INTO trace_visit(visit,account,linked) VALUES(?,?,?)',
                   (visit, account, _DAY + ' 07:35:00'))

    db.execute("""INSERT INTO adm_trial(student,yr,program,level,track,stage)
                  VALUES('ST-901',2026,'BYC-SP-01',1,'first','approved')""")
    db.execute("""INSERT INTO study_course VALUES
                  (901,2026,'BYC-SP-01',1,1,'RT-101','مبادئ الرعاية التنفسية',3,'LE-902')""")
    db.execute("INSERT INTO study_roster VALUES(901,'ST-901')")
    db.execute("INSERT INTO study_class VALUES(901,901,?,480,570,'A-01')", (_DAY,))
    db.execute("INSERT INTO study_mark VALUES(901,'ST-901','حاضر')")
    db.execute("""INSERT INTO study_log(ticket,actor,op,course,student,lesson,stamp)
                  VALUES('sample-mark','LE-902-2026','mark',901,'ST-901',901,?)""",
               (_DAY + ' 08:12:00',))
    db.execute("""INSERT INTO hub_lecture VALUES(901,?,'LE-902-2026',?,'LE-902-2026',2)""",
               (_DAY + ' 08:02:00', _DAY + ' 09:28:00'))
    db.executemany("INSERT INTO hub_lecture_log VALUES(?,901,'LE-902-2026',?,?,?)", [
        ('sample-open', 'open', _DAY + ' 08:02:00', 1),
        ('sample-close', 'close', _DAY + ' 09:28:00', 2)])
    db.execute("""INSERT INTO sector_events(ticket,uid,sector,ref,event,note,stamp)
                  VALUES('SR-21','demo-em',10,'IT-21','صيانة','فحص جهاز العرض في القاعة',?)""",
               (_DAY + ' 09:40:00',))
    db.execute("""INSERT INTO staff_tasks(uid,ticket,title,due,done)
                  VALUES('demo-em','TASK-21','اختبار جهاز العرض بعد الصيانة',?,1)""", (_DAY,))
    db.executemany("""INSERT INTO trace_task(uid,ticket,action,stamp)
                      VALUES('demo-em','TASK-21',?,?)""",
                   [('add', _DAY + ' 09:45:00'), ('finish', _DAY + ' 10:10:00')])
    db.executemany("""INSERT INTO staff_history(ticket,actor,action,created)
                      VALUES('DOC-32','demo-ad',?,?)""",
                   [('draft', _DAY + ' 05:30:00'), ('submit', _DAY + ' 06:00:00')])


# Gate timestamps carry the Yemen offset. Preserve the local day at midnight.
# Only include the boundary events of a visit outside the selected day.
_GATE_SQL = """
WITH gates AS (
    SELECT g.rowid AS seq,g.code,g.visit,g.event,
           CASE WHEN length(g.stamp)=10 THEN date(g.stamp)
                WHEN substr(g.stamp,-6,1) IN ('+','-') OR substr(g.stamp,-1)='Z'
                     THEN datetime(g.stamp,'+3 hours')
                ELSE datetime(g.stamp) END AS stamp
    FROM gate_events g {scope}
), visits AS (
    SELECT code,visit,
           min(CASE WHEN event LIKE 'in:%' THEN substr(stamp,1,10) END) AS arrival,
           max(CASE WHEN event LIKE 'out:%' THEN substr(stamp,1,10) END) AS departure,
           max(event LIKE 'out:%') AS closed,max(substr(stamp,1,10)=:day) AS on_day
    FROM gates GROUP BY code,visit
), events(source,seq,stamp,action,code,detail,ref,lesson_day,start,finish) AS (
    SELECT 'gate',g.seq,g.stamp,g.event,g.code,v.closed,g.visit,NULL,NULL,NULL
    FROM gates g JOIN visits v USING(code,visit)
    WHERE substr(g.stamp,1,10)=:day
       OR ((g.event LIKE 'in:%' OR g.event LIKE 'out:%' OR g.stamp IS NULL)
           AND (v.on_day OR (v.arrival<=:day AND
                (v.departure>=:day OR (v.closed=0 AND :day<=:today)))))
"""

_STAFF_SQL = """
    UNION ALL
    SELECT 'sector',rowid,stamp,event,ref,note,ticket,NULL,NULL,NULL
    FROM sector_events WHERE uid=:user AND substr(stamp,1,10)=:day
    UNION ALL
    SELECT 'history',rowid,datetime(created,'+3 hours'),action,NULL,NULL,ticket,NULL,NULL,NULL
    FROM staff_history WHERE actor=:user AND length(created)>=16 AND date(created,'+3 hours')=:day
    UNION ALL
    SELECT 'task',e.id,e.stamp,e.action,NULL,t.title,e.ticket,NULL,NULL,NULL
    FROM trace_task e JOIN staff_tasks t ON t.uid=e.uid AND t.ticket=e.ticket
    WHERE e.uid=:user AND substr(e.stamp,1,10)=:day
"""

# Class day owns the attendance result, even when entered retrospectively.
# A scheduled time never supplies the recording time for a missing mark.
_STUDENT_SQL = """
    UNION ALL
    SELECT 'student',x.id,
           (SELECT max(l.stamp) FROM study_log l WHERE l.op='mark' AND l.course=c.id
            AND l.lesson=x.id AND l.student=m.student),
           m.status,c.code,c.title,x.id,x.day,x.start,x.finish
    FROM study_class x JOIN study_course c ON x.course=c.id
    JOIN study_roster r ON r.course=c.id AND r.student=:code
    JOIN adm_trial a ON a.student=r.student AND a.yr=c.yr AND a.program=c.program
                    AND a.level=c.lvl AND a.stage IN ('approved','card')
    LEFT JOIN study_mark m ON m.lesson=x.id AND m.student=r.student
    WHERE c.yr=:year AND x.day=:day AND NOT EXISTS(SELECT 1 FROM exam_trial WHERE lesson=x.id)
"""

_LECTURER_SQL = """
    UNION ALL
    SELECT 'lecture',l.rowid,l.stamp,l.op,c.code,c.title,x.id,x.day,x.start,x.finish
    FROM hub_lecture_log l JOIN study_class x ON x.id=l.lesson JOIN study_course c ON c.id=x.course
    WHERE l.actor=:user AND c.teacher=:code AND c.yr=:year AND l.op IN ('open','close')
      AND coalesce(nullif(substr(l.stamp,1,10),''),x.day)=:day
      AND NOT EXISTS(SELECT 1 FROM exam_trial WHERE lesson=x.id)
    UNION ALL
    SELECT 'register',min(l.rowid),l.stamp,count(*),c.code,c.title,x.id,x.day,x.start,x.finish
    FROM study_log l JOIN study_class x ON x.id=l.lesson AND x.course=l.course
    JOIN study_course c ON c.id=x.course
    WHERE l.actor=:user AND c.teacher=:code AND c.yr=:year AND l.op='mark'
      AND coalesce(nullif(substr(l.stamp,1,10),''),x.day)=:day
      AND NOT EXISTS(SELECT 1 FROM exam_trial WHERE lesson=x.id)
    GROUP BY x.id,l.stamp
"""

_TOTALS = """
SELECT count(*),count(DISTINCT CASE WHEN source='gate' THEN ref END),
       sum(source='gate' AND action LIKE 'in:%' AND substr(stamp,1,10)=:day),
       sum(source='gate' AND action LIKE 'log:%' AND substr(stamp,1,10)=:day),
       sum(source='gate' AND action LIKE 'out:%' AND substr(stamp,1,10)=:day),
       sum(source='student' AND action='حاضر'),sum(source='student' AND action IN ('حاضر','غائب','بعذر')),
       sum(source IN ('sector','task','history')),
       sum(source='lecture' AND action='open' AND substr(stamp,1,10)=:day),
       sum(CASE WHEN source='register' AND substr(stamp,1,10)=:day THEN action END)
FROM events
"""
_ROWS = """
SELECT * FROM events
ORDER BY CASE WHEN length(stamp)>=16 THEN replace(substr(stamp,1,19),'T',' ')
              ELSE :day||' 99:99' END,source,seq
LIMIT :limit OFFSET :offset
"""


def _bdi(value):
    return f'<bdi dir="ltr">{escape(str(value))}</bdi>'


def _time(stamp, day):
    if not stamp:
        return 'وقت التسجيل غير متاح'
    try:
        if len(stamp) < 16:
            raise ValueError
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return 'وقت التسجيل غير متاح'
    clock = parsed.strftime('%H:%M' if len(stamp) == 16 else '%H:%M:%S')
    return _bdi(clock if stamp[:10] == day else f'{stamp[:10]} {clock}')


def _meeting(day, start, finish):
    if not (isinstance(start, int) and isinstance(finish, int) and 0 <= start < finish <= 1440):
        return 'موعد المحاضرة غير متاح'
    def clock(minutes):
        return f'{minutes // 60:02d}:{minutes % 60:02d}'
    return 'الموعد المقرّر ' + _bdi(f'{day} · {clock(start)} – {clock(finish)}')


def _reference(value, label=''):
    if not value:
        return 'غير متاح'
    if len(str(value)) > 16:
        return (f'<details data-report><summary>{label}{_bdi(str(value)[:10] + "…")}</summary>'
                f'{_bdi(value)}</details>')
    return label + _bdi(value)


def _row(row, day, ctx):
    source, _, stamp, action, code, detail, ref, lesson_day, start, finish = row
    when = _time(stamp, day)
    reference = _reference(ref)
    if source == 'gate':
        kind, _, reason = action.partition(':')
        title, reasons = ctx['gate_events'].get(kind, ('حركة', {}))
        origin = 'سجل البوابة'
        text = escape(title) + ' · ' + escape(reasons.get(reason, 'السبب غير مسجّل'))
        if kind == 'in' and not detail:
            text += '<small>لم يُسجّل خروج لهذه الزيارة.</small>'
        if stamp and stamp[:10] != day:
            text += '<small>خارج يوم التقرير · لاستكمال الزيارة</small>'
        reference = _bdi(code) + ' ' + _reference(ref, 'الزيارة ')
    elif source == 'sector':
        origin = 'سجل القطاع'
        text = escape(action) + ' · ' + _bdi(code) + '<small>' + escape(detail) + '</small>'
    elif source == 'task':
        origin = 'المهام'
        text = _TASKS.get(action, 'تحديث مهمة') + '<small>' + escape(detail) + '</small>'
    elif source == 'history':
        origin = 'المعاملات'
        text = _RECORDS.get(action, 'تحديث معاملة')
    else:
        reference = _bdi(code) + '<small>المحاضرة ' + reference + '</small>'
        if source == 'student':
            origin = 'كشف الحضور' if action else 'الجدول'
            label = escape(action) if action else 'لم يُرصد الحضور'
            if not action:
                when = 'لا يوجد رصد'
        elif source == 'lecture':
            origin = 'سجل الجلسة'
            label = 'فتح الجلسة' if action == 'open' else 'إغلاق الجلسة'
        else:
            origin = 'رصد الحضور'
            label = 'عدد الحالات المرصودة ' + _bdi(action)
        text = (label + ' · ' + escape(detail or '') +
                '<small>' + _meeting(lesson_day, start, finish) + '</small>')
    cells = (when, f'<span class="pill">{origin}</span>', text, reference)
    return '<tr>' + ''.join(f'<td>{value}</td>' for value in cells) + '</tr>'


_HEADERS = ('وقت التسجيل', 'المصدر', 'الحركة أو الإجراء', 'المرجع')


def _summary(totals, role):
    _, visits, entries, logs, exits, present, marked, work, opened, marks = totals
    stats = [('دخول اليوم', entries), ('أنشطة البوابة', logs), ('خروج اليوم', exits)]
    if role == 'ST':
        stats.append(('حاضر من الحالات المرصودة', f'{present or 0} / {marked}' if marked else None))
    elif role == 'LE':
        stats.extend([('جلسات فتحتها', opened), ('حالات رصدتها', marks)])
    elif role in ('EM', 'AD'):
        stats.append(('إجراءات العمل', work))
    else:
        stats.append(('زيارات تشمل اليوم', visits))
    return '<div class="stats" dir="rtl">' + ''.join(
        f'<div><small>{label}</small><b>{_bdi(n) if n else "غير مسجّل"}</b></div>'
        for label, n in stats) + '</div>'


def _filters(ctx, day, example, code):
    gate = ctx['mode'] == 'gate'
    title = 'البحث عن زيارة' if gate else 'تحديد اليوم'
    out = [f'<section class="box" dir="rtl"><h2>{title}</h2>',
           f'<form class="filters" method="get" action="{escape(ctx["base"])}">',
           f'<input type="hidden" name="view" value="{ctx["mode"]}">']
    if gate:
        out.append('<label>رمز الشخص<input name="code" dir="ltr" required maxlength="11" '
                   f'placeholder="ST-001" value="{escape(code)}"></label>')
    elif ctx['demo']:
        out.append('<label>مثال تجريبي<select name="example">')
        for key in _SAMPLES:
            selected = ' selected' if key == example else ''
            label = 'إداري' if key == 'AD' else escape(ctx['gate_types'][key])
            out.append(f'<option value="{key}"{selected}>{label}</option>')
        out.append('</select></label>')
    out.append(f'<label>اليوم بتوقيت اليمن<input type="date" dir="ltr" name="day" required '
               f'value="{escape(day)}"></label><button type="submit">عرض السجل</button></form>')
    if ctx['demo']:
        out.append('<p class="muted">مثال ببيانات افتراضية ليوم ' + _bdi(_DAY) + '.</p>')
        if gate:
            out.append('<small>رموز التجربة ' + ' · '.join(_bdi(s[0]) for s in _SAMPLES.values()) + '</small>')
    return ''.join(out) + '</section>'


def _notice(text):
    return f'<p class="notice" role="status" dir="rtl">{text}</p>'


def render(db, ctx):
    """Identity comes from the authenticated route, never a query parameter."""
    user, mode, base = ctx.get('user'), ctx.get('mode'), ctx.get('base')
    demo, params = ctx.get('demo') is True, ctx.get('params', {})
    gate = mode == 'gate'
    campus = _CAMPUS.fullmatch(user or '')
    denied = _notice('لا تملك صلاحية عرض هذا السجل.')
    if mode not in ('personal', 'gate') or (gate and user != 'byc13'):
        return denied
    if demo:
        if base != '/operations':
            return denied
    elif base != ('/campus/trace' if campus else '/staff/trace') or not (campus or _STAFF.fullmatch(user or '')):
        return denied

    today = datetime.now(_YEMEN).date().isoformat()
    day = params.get('day', _DAY if demo else today)
    example = params.get('example', 'ST') if demo else ''
    code = params.get('code', _SAMPLES['ST'][0] if demo else '').strip().upper() if gate else ''
    try:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError:
        return _filters(ctx, '', example, '') + _notice('أدخل تاريخًا صحيحًا ثم اعرض السجل.')
    if gate and not _GATE.fullmatch(code):
        return _filters(ctx, day, '', '') + _notice('أدخل رمز الشخص مثل ' + _bdi('ST-001') + ' لعرض حركة البوابة.')
    if demo and not gate and example not in _SAMPLES:
        return _filters(ctx, day, 'ST', '') + _notice('اختر مثالًا من القائمة.')
    out = [_filters(ctx, day, example, code)]
    query = {'view': mode, 'day': day}
    if gate:
        role = 'gate'
        query['code'] = code
        scope = 'WHERE g.code=:code'
        identity = escape(ctx['gate_types'][code[:2]]) + ' · ' + _bdi(code)
        note = 'يعرض السجل حركات البوابة وأسبابها كما دوّنها الأمن فقط.'
    else:
        if demo:
            code, user, *_ = _SAMPLES[example]
            query['example'] = example
            campus = _CAMPUS.fullmatch(user)
        role = example if demo else (campus[1][:2] if campus else 'EM')
        scope = 'JOIN trace_visit v ON v.visit=g.visit AND v.account=:user'
        identity = _bdi(code if demo else user)
        note = 'تظهر الزيارات المرتبطة بهذا الحساب فقط. لا تثبت حركة البوابة حضور محاضرة أو إنجاز عمل.'
        if role == 'VI':
            note = 'يظهر للزائر في هذا المثال سجل البوابة وحده.'
        elif role == 'ST':
            note += ' يُعرض كشف يوم المحاضرة مع وقت الرصد إن توفّر. عدم الرصد لا يعني الغياب.'
        elif role == 'LE':
            note += ' يقتصر سجل التدريس على إجراءاتك، وموعد المحاضرة مأخوذ من الجدول.'
    sql = _GATE_SQL.format(scope=scope) + {
        'ST': _STUDENT_SQL, 'LE': _LECTURER_SQL, 'EM': _STAFF_SQL, 'AD': _STAFF_SQL
    }.get(role, '') + ') '
    args = dict(day=day, today=today, user=user, code=campus[1] if campus else code,
                year=int(campus[2]) if campus else None)
    totals = db.execute(sql + _TOTALS, args).fetchone()
    out += [_summary(totals, role), '<section class="box" dir="rtl">',
            f'<div class="line"><h3>تسلسل اليوم · {_bdi(day)}</h3><span>{identity}</span></div>',
            f'<p class="muted">{note}</p>']
    if not totals[0]:
        return ''.join(out) + _notice('لا توجد سجلات مطابقة لهذا اليوم.') + '</section>'
    pages = (totals[0] + _PAGE_SIZE - 1) // _PAGE_SIZE
    raw = params.get('page', '1')
    page = min(int(raw), pages) if re.fullmatch('[1-9][0-9]{0,7}', raw) else 1
    args.update(limit=_PAGE_SIZE, offset=(page - 1) * _PAGE_SIZE)
    out.append('<div class="table-wrap"><table><thead><tr>' +
               ''.join(f'<th scope="col">{key}</th>' for key in _HEADERS) + '</tr></thead><tbody>')
    out.extend(_row(row, day, ctx) for row in db.execute(sql + _ROWS, args))
    out.append('</tbody></table></div>')
    if pages > 1:
        out.append(f'<nav class="links" aria-label="صفحات السجل">صفحة {_bdi(page)} من {_bdi(pages)}')
        for index, label in ((page - 1, 'السابقة'), (page + 1, 'التالية')):
            if 1 <= index <= pages:
                url = escape(base + '?' + urlencode(dict(query, page=index)))
                out.append(f'<a class="btn" href="{url}">{label}</a>')
        out.append('</nav>')
    return ''.join(out) + '</section>'
