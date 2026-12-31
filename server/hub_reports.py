"""Read-only study reports. The caller provides the session and its isolated database."""

import re
from html import escape
from urllib.parse import urlencode


_TITLES = {
    "success": "مؤشرات النجاح",
    "semester": "كشف الدرجات الفصلية",
    "missing": "الطلاب الذين لم تُرصد درجاتهم",
}
_TRACKS = {"first": "مستجد", "bridge": "تكميلي", "transfer": "تحويل"}
_STAGES = {
    None: "لا يوجد اختبار مسجل", "draft": "مسودة", "submit": "بانتظار الاعتماد",
    "return": "معاد للتصحيح", "approve": "معتمد",
}
_TERMS = {"1": "الأول", "2": "الثاني"}
_LIMIT = 25
_COURSES = " from study_course c left join exam_trial e on e.course=c.id "


def _e(value):
    return escape(str(value), quote=True)


def _link(base, params, label, **changes):
    query = urlencode({**params, **changes})
    style = 'courseLink' if changes.get('view') == 'semester' else 'btn'
    return f'<a class="{style}" href="{base}?{_e(query)}">{_e(label)}</a>'


def _select(name, title, items, selected, empty=None):
    options = [f'<option value="">{empty}</option>'] if empty else []
    for key, label in items:
        selected_attr = " selected" if str(key) == selected else ""
        options.append(f'<option value="{_e(key)}"{selected_attr}>{_e(label)}</option>')
    return f'<label>{title}<select name="{name}">{"".join(options)}</select></label>'


def _filters(db, ctx, base, approved):
    """Choose one term before assembling its course list. Never widen an invalid filter."""
    mode, params, programs = ctx["mode"], ctx["params"], ctx["programs"]
    period = ctx.get("period")
    scope = " and e.stage='approve'" if approved else ""
    periods = [(str(y), str(t)) for y, t in db.execute(
        "select distinct c.yr,c.term" + _COURSES + "where 1=1" + scope +
        " order by c.yr desc,c.term desc")]
    default = tuple(map(str, period)) if period else (periods[0] if periods else ("", ""))
    yr = params.get("yr") or default[0]
    term = params.get("term") or (default[1] if yr == default[0] else
                                  next((t for y, t in periods if y == yr), "1"))
    years = {y for y, _ in periods}
    if default[0]:
        years.add(default[0])
    valid = yr in years and term in _TERMS
    courses = db.execute(
        "select c.id,c.program,c.lvl,c.code,c.title" + _COURSES +
        "where c.yr=? and c.term=?" + scope + " order by c.program,c.lvl,c.code,c.id",
        (yr, term)).fetchall() if valid else []
    available = {p: programs.get(p, p) for _, p, *_ in courses}
    course_options = [(k, f"{code} · {title} · {available[p]} · المستوى {lvl}")
                      for k, p, lvl, code, title in courses]
    q = {"view": mode, "yr": yr, "term": term}
    for field, values in (("program", available), ("level", ("1", "2", "3", "4")),
                          ("course", {str(k) for k, _ in course_options}), ("track", _TRACKS)):
        value = params.get(field, "")
        if value and value not in values:
            valid = False
        q[field] = value
    form = [
        f'<form class="filters" method="get" action="{base}">',
        f'<input type="hidden" name="view" value="{mode}">',
        _select("yr", "العام الدراسي", ((y, y) for y in sorted(years, reverse=True)), yr),
        _select("term", "الفصل", _TERMS.items(), term),
        _select("level", "المستوى", ((n, n) for n in range(1, 5)), q["level"], "كل المستويات"),
        _select("program", "التخصص", available.items(), q["program"], "كل التخصصات"),
        _select("course", "المقرر", course_options, q["course"], "كل المقررات"),
        _select("track", "المسار", _TRACKS.items(), q["track"], "كل المسارات"),
    ]
    notes, threshold = [], None
    if mode == "success":
        example = ctx.get("demo") is True and "threshold" not in params
        value = params.get("threshold", "50" if example else "").strip().replace("٫", ".")
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?", value) and float(value) <= 100:
            threshold = float(value)
        elif value:
            notes.append("حد النجاح يجب أن يكون بين 0 و100، بمنزلتين عشريتين على الأكثر.")
        else:
            notes.append("أدخل حدًا لعرض نسب النجاح.")
        q["threshold"] = "" if threshold is None else f"{threshold:g}"
        form.append('<label>حد النجاح للاستعراض<input type="number" name="threshold" '
                    f'min="0" max="100" step="0.01" value="{q["threshold"]}"></label>')
        if example:
            notes.append("استُخدم 50 من 100 مثالًا افتراضيًا للبيانات التجريبية.")
    else:
        student = params.get("student", "").strip()
        if len(student) > 32:
            valid = False
        q["student"] = student
        form.append('<label>رمز الطالب<input name="student" maxlength="32" '
                    f'placeholder="الرمز كاملًا" value="{_e(student[:32])}"></label>')
    form += ["<button type=\"submit\">تطبيق</button>",
             _link(base, {"view": mode}, "إعادة الضبط"), "</form>"]
    if not valid:
        notes.append("راجع الفترة والتخصص والمقرر المحدد." if years else "لا تتوفر فترات للعرض.")
    form.extend(f'<p class="notice">{note}</p>' for note in notes)
    return "".join(form), q if valid else None, threshold


def _roster(q, approved, dean):
    sql = """with marks as (
        select c.id as cid,c.program,c.lvl,c.code,c.title,c.credits,
               r.student,a.track,e.stage,s.score
        from study_course c
        join study_roster r on r.course=c.id
        join adm_trial a on a.student=r.student and a.yr=c.yr and a.program=c.program
                        and a.level=c.lvl and a.stage in ('approved','card')
        left join study_score s on s.course=c.id and s.student=r.student
        left join exam_trial e on e.course=c.id
        where c.yr=? and c.term=?"""
    args = [q["yr"], q["term"]]
    if approved:
        sql += " and e.stage='approve'"
    if dean and q["view"] == "semester":
        sql += " and s.score is not null"
    for name, column in (("level", "c.lvl"), ("program", "c.program"), ("course", "c.id"),
                         ("track", "a.track"), ("student", "r.student collate nocase")):
        if q.get(name):
            sql += f" and {column}=?"
            args.append(q[name])
    return sql + ") ", args


def _mean(value):
    return "—" if value is None else f"{value:.2f}"


def _percent(num, den):
    return f"{100 * num / den:.1f}%" if den and num is not None else "—"


def _coverage(n, total):
    return f'<bdi>{n} / {total}</bdi> ({_percent(n, total)})' if total else "—"


def _stats(pairs):
    return '<div class="stats">' + "".join(
        f"<div><small>{label}</small><b>{value}</b></div>" for label, value in pairs) + "</div>"


def _table(headers, rows):
    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _success(db, sql, args, names, limit, threshold, base, q):
    headers = ("المقرر", "التخصص", "المستوى", "الساعات", "الرصد", "المتوسط",
               "بلغوا الحد", "دون الحد", "نسبة النجاح")
    rows = []
    for cid, code, title, program, lvl, credits, total, n, avg, passed in db.execute(sql + """
        select cid,code,title,program,lvl,credits,count(*),count(score),avg(score),sum(score>=?)
        from marks group by cid order by program,lvl,code,cid limit ? offset ?""",
            [*args, threshold, *limit]):
        link = _link(base, {k: v for k, v in q.items() if k != "threshold"},
                     f"{code} · {title}", view="semester", course=cid)
        rows.append((link, _e(names.get(program, program)), _e(lvl), _e(credits),
                     _coverage(n, total), _mean(avg), "—" if passed is None else passed,
                     "—" if passed is None else n - passed, _percent(passed, n)))
    return _table(headers, rows)


def _semester(db, sql, args, names, limit):
    headers = ("رمز الطالب", "التخصص", "المستوى", "المسار", "الرصد", "ساعات الرصد",
               "المتوسط الموزون", "الحالة", "المقررات")
    # Page by student before loading details so a student's courses stay together.
    people = db.execute(sql + """
        select student,program,lvl,track,count(*),count(score),
               sum(case when score is not null then credits else 0 end),sum(credits),
               sum(score*1.0*credits)/nullif(sum(case when score is not null then credits end),0),
               count(case when stage='approve' then score end)
        from marks group by student order by program,lvl,student limit ? offset ?""",
        [*args, *limit]).fetchall()
    details = {row[0]: [] for row in people}
    if details:
        ids = ",".join("?" for _ in details)
        for student, code, title, credits, score, stage in db.execute(sql + f"""
                select student,code,title,credits,score,stage from marks
                where student in ({ids}) order by student,code,cid""", [*args, *details]):
            mark = "غير مرصودة" if score is None else f"<bdi>{_e(score)} / 100</bdi>"
            details[student].append(
                f'<li>{_e(code)} · {_e(title)} · {_e(credits)} س · {mark} '
                f'<span class="pill">{_STAGES.get(stage, "غير معتمد")}</span></li>')
    rows = []
    for st, p, lvl, track, total, n, hours, full, mean, approved in people:
        state = "معتمد" if approved == total else ("رصد غير مكتمل" if n < total else "غير معتمد بالكامل")
        courses = f'<details data-report><summary>التفاصيل ({total})</summary><ul>{"".join(details[st])}</ul></details>'
        rows.append((_e(st), _e(names.get(p, p)), _e(lvl), _TRACKS.get(track, "غير محدد"),
                     _coverage(n, total), f"<bdi>{_e(hours)} / {_e(full)}</bdi>", _mean(mean),
                     f'<span class="pill">{state}</span>', courses))
    return _table(headers, rows)


def _missing(db, sql, args, names, limit):
    headers = ("رمز الطالب", "المقرر", "التخصص", "المستوى", "المسار", "حالة الاختبار")
    rows = []
    for student, code, title, p, lvl, track, stage in db.execute(sql + """
        select student,code,title,program,lvl,track,stage from marks where score is null
        order by program,lvl,code,cid,student limit ? offset ?""", [*args, *limit]):
        rows.append((_e(student), f"{_e(code)} · {_e(title)}", _e(names.get(p, p)), _e(lvl),
                     _TRACKS.get(track, "غير محدد"), _STAGES.get(stage, "غير معتمد")))
    return _table(headers, rows)


def _pages(base, q, page, last, total):
    if last == 1:
        return ""
    links = []
    previous = 0
    for num in sorted({1, last, *range(max(1, page - 2), min(last, page + 2) + 1)}):
        if num > previous + 1:
            links.append("…")
        links.append(f'<b aria-current="page">{num}</b>' if num == page else
                     _link(base, q, num, page=num))
        previous = num
    return (f'<nav aria-label="صفحات التقرير">الصفحة {page} من {last} · '
            f'{total} نتيجة {" ".join(links)}</nav>')


def render(db, ctx):
    """Render one HTML fragment. Only trusted session context sets role and demo mode."""
    mode, user, base = ctx.get("mode"), ctx.get("user"), ctx.get("base")
    if (user not in ("byc2", "byc34") or mode not in _TITLES
            or (mode == "missing" and user != "byc34")
            or base not in ("/staff/services", "/student-services")):
        return '<p class="notice">لا تملك صلاحية عرض هذا التقرير.</p>'
    dean = user == "byc2"
    approved = dean or mode == "success"
    form, q, threshold = _filters(db, ctx, base, approved)
    out = [f'<section class="box" dir="rtl"><h2>{_TITLES[mode]}</h2>', form]
    if q is None:
        return "".join(out) + "</section>"
    sql, args = _roster(q, approved, dean)
    total, n, students, courses, missing_students, missing_courses, avg, passed, confirmed = db.execute(
        sql + """select count(*), count(score), count(distinct student), count(distinct cid),
            count(distinct case when score is null then student end),
            count(distinct case when score is null then cid end),
            sum(score*1.0*credits)/nullif(sum(case when score is not null then credits end),0),
            sum(score>=?),count(case when stage='approve' then score end) from marks""",
        [*args, threshold]).fetchone()
    out.append(f'<h3>العام الدراسي {_e(q["yr"])} · الفصل {_TERMS[q["term"]]}</h3>')
    coverage = ("تغطية الرصد", _coverage(n, total))
    average = ("المتوسط الموزون", _mean(avg))
    if mode == "success":
        size = courses
        stats = [("المقررات المعتمدة", courses), coverage, average,
                 ("نسبة النجاح", _percent(passed, n))]
        note = ((f"حد النجاح لهذا العرض {threshold:g} من 100. " if threshold is not None else "") +
                "تُحتسب النسبة من الدرجات المرصودة في المقررات المعتمدة فقط. "
                "تُعدّ الدرجة المساوية للحد أو الأعلى منه ناجحة لأغراض العرض. "
                "الحد لا يغيّر النتائج الرسمية. اختر المقرر لعرض تفاصيله.")
    elif mode == "semester":
        size = students
        stats = [("الطلاب", students), ("المقررات", courses) if dean else coverage,
                 average, ("الدرجات المعتمدة", confirmed)]
        note = ("يشمل الكشف الدرجات المعتمدة فقط." if dean else
                "يشمل الكشف الدرجات غير المعتمدة. تظهر حالة كل مقرر في التفاصيل.")
    else:
        size = total - n
        stats = [("درجات غير مرصودة", size), ("الطلاب المعنيون", missing_students),
                 ("المقررات المعنية", missing_courses), coverage]
        note = "يظهر صف لكل طالب ومقرر بلا درجة. الدرجة صفر تُعدّ مرصودة."
    if mode != "missing":
        note += " يُوزن المتوسط بساعات المقررات ذات الدرجات المرصودة ضمن التصفية."
    out += [_stats(stats), f'<p class="muted">{note}</p>']
    if size:
        raw = ctx["params"].get("page", "")
        last = (size + _LIMIT - 1) // _LIMIT
        page = max(1, min(last, int(raw))) if re.fullmatch(r"[0-9]{1,9}", raw) else 1
        data = (db, sql, args, ctx["programs"], (_LIMIT, (page - 1) * _LIMIT))
        if mode == "success":
            out.append(_success(*data, threshold, base, q))
        elif mode == "semester":
            out.append(_semester(*data))
        else:
            out.append(_missing(*data))
        if last > 1:
            out.append(f'<small>تشمل الطباعة سجلات الصفحة {page} من {last} فقط. المؤشرات تشمل كل النتائج المطابقة.</small>')
        out.append(_pages(base, q, page, last, size))
    elif total and mode == "missing":
        out.append('<p class="notice">اكتمل رصد درجات جميع المسجلين ضمن التصفية.</p>')
    else:
        out.append('<p class="notice">لا توجد سجلات مطابقة ضمن هذه الفترة والتصفية.</p>')
    return "".join(out) + "</section>"
