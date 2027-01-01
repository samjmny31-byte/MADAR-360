"""Read-only stock evidence. Only seed_demo writes, to an empty in-memory demo."""

from collections import defaultdict, namedtuple
from datetime import datetime, timedelta, timezone
from html import escape
import re
from urllib.parse import urlencode


_SIZE = 25
_YEMEN = timezone(timedelta(hours=3))
_SKU = re.compile(r"[A-Za-z0-9._-]{1,32}")
_REF = re.compile(r"[A-Za-z0-9._/-]{1,48}")
_PO = re.compile(r"[a-f0-9]{32}")
_ACTION = {"buy": "شراء واستلام", "issue": "صرف إلى عهدة", "use": "استهلاك من العهدة",
           "return": "إرجاع إلى المخزن"}
_STAGE = {"pending": "بانتظار المراجعة", "approved": "بانتظار الاستلام",
          "rejected": "مرفوض", "received": "تم الاستلام"}
_VOUCHER = {"prepare": "بانتظار الاعتماد", "reject": "معاد للتصحيح",
            "approve": "معتمد تجريبيًا", "post": "قيد تجريبي مسجل"}
_Order = namedtuple("_Order", "ref sku item state bill full voucher receipt moved vendor qty blocked")


def _bdi(value, direction="ltr"):
    return f'<bdi dir="{direction}">{escape(str(value))}</bdi>'


def _num(n):
    return _bdi(f"{n:,}") if isinstance(n, int) else "غير موثّق"


def _time(stamp, utc=False):
    # stock_moves uses CURRENT_TIMESTAMP (UTC). The other logs store Yemen time.
    try:
        if not re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}", stamp):
            return "وقت غير موثّق"
        dt = datetime.fromisoformat(stamp)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc if utc else _YEMEN)
        return _bdi(dt.astimezone(_YEMEN).strftime("%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError, OverflowError):
        return "وقت غير موثّق"


def _link(base, query, label, style="btn"):
    url = urlencode({"view": "stock", **query})
    return f'<a class="{style}" href="{base}?{escape(url)}">{label}</a>'


def _table(headers, rows):
    headings = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return (f'<div class="table-wrap"><table><thead><tr>{headings}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def _page(base, q, key, total):
    last = max(1, (total + _SIZE - 1) // _SIZE)
    page = min(last, int(q.get(key, "1")))
    start = (page - 1) * _SIZE
    links = []
    if page > 1:
        links.append(_link(base, {**q, key: page - 1}, "السابق"))
    links.append(f"الصفحة {_num(page)} من {_num(last)} · {_num(total)} سجلًا")
    if page < last:
        links.append(_link(base, {**q, key: page + 1}, "التالي"))
    nav = f'<div class="links">{"".join(links)}</div>' if last > 1 else ""
    return slice(start, start + _SIZE), nav


def _filters(ctx):
    base, p = ctx["base"], ctx["params"]
    q = {}
    errors = []
    sku = p.get("sku", "")
    ref = p.get("ref", "")
    if ctx["demo"] and not sku and not ref and "page" not in p:
        sku = "IT-001"
    for key, value, pattern, label in (("sku", sku, _SKU, "رمز الصنف"),
                                       ("ref", ref, _REF, "مرجع الطلب أو بند الفاتورة")):
        if value != "":
            if isinstance(value, str) and pattern.fullmatch(value.strip()):
                q[key] = value.strip().upper()
            else:
                errors.append(f"راجع {label} واستخدم رمزًا كاملًا بالأحرف الإنجليزية والأرقام.")
    for key in ("page", "opage", "hpage"):
        if key in p:
            if isinstance(p[key], str) and re.fullmatch("[1-9][0-9]{0,8}", p[key]):
                q[key] = p[key]
            else:
                errors.append("اختر رقم صفحة صحيحًا.")
                break
    form = f"""<section class="box" dir="rtl"><h2>البحث بالرمز أو مرجع الشراء</h2>
    <form class="filters" method="get" action="{base}">
    <input type="hidden" name="view" value="stock">
    <label>رمز الصنف<input name="sku" dir="ltr" maxlength="32" value="{q.get('sku','')}"></label>
    <label>طلب الشراء أو بند الفاتورة<input name="ref" dir="ltr" maxlength="48" value="{q.get('ref','')}"></label>
    <button type="submit">عرض المسار</button>{_link(base, {"page": 1}, "كل الأصناف")}</form>
    <p class="muted">يكفي إدخال أحد الحقلين. عند الجمع بينهما يجب أن يتطابقا. الأوقات بتوقيت اليمن.</p>
    </section>"""
    if errors:
        return form + f'<p class="notice" role="alert">{" ".join(errors)}</p>', None
    return form, q


def _scope(ctx):
    """Mirror po_view. A stored boss alone does not establish a current assignment."""
    user = ctx["user"]
    reports = [owner for owner, role in ctx.get("roles", {}).items()
               if isinstance(role, (list, tuple)) and len(role) >= 3 and role[2] == user]
    condition = "(p.owner=? or (?='byc11' and p.state in ('approved','received'))"
    args = [user, user]
    if reports:
        condition += " or (p.boss=? and p.owner in (" + ",".join("?" for _ in reports) + "))"
        args += [user, *reports]
    return condition + ")", args


def _index(db, ctx, q):
    allowed, args = _scope(ctx)
    sql = f"""with codes as (
      select sku,item,day from stock_moves union all
      select p.sku,p.item,null from purchase_orders p where {allowed})
      select sku,min(item),max(day) from codes group by sku order by sku"""
    total = db.execute("select count(*) from (" + sql + ")", args).fetchone()[0]
    if not total:
        return '<p class="notice">لا توجد أصناف أو طلبات ضمن نطاق العرض.</p>'
    part, nav = _page(ctx["base"], q, "page", total)
    rows = []
    for sku, item, day in db.execute(sql + " limit ? offset ?", [*args, _SIZE, part.start]):
        link = _link(ctx["base"], {"sku": sku}, _bdi(sku), "courseLink") if _SKU.fullmatch(sku) else _bdi(sku)
        rows.append((link, _bdi(item, "auto"), _bdi(day) if day else "لا توجد حركة"))
    return ('<section class="box"><h2>اختر صنفًا لعرض سجله</h2>' +
            _table(("رمز الصنف", "الصنف", "آخر حركة"), rows) + nav + '</section>')


def _orders(db, ctx, sku="", ref=""):
    """Apply the same visibility to search, counts, and results.

    A stock movement gives byc9 its own SKU and the received PO's match status,
    not the PO log or invoice. A separate invoice entitlement requires the full
    V_SOURCE join from hosted.voucher_view. Never join on a displayed prefix.
    """
    allowed, args = _scope(ctx)
    sql = f"""with access as (
      select p.rowid seq,p.*,m.sku actual,m.item title,m.ticket is not null moved,
        {allowed} full_po,
        (?='byc9' and p.state='received' and m.op='buy') review,
        (p.state='received' and m.op='buy' and m.actor='byc11' and m.party=p.vendor
          and m.sku=p.sku and m.qty=p.qty and m.cost=p.price) consistent,
        (r.invoice=p.invoice and r.vendor=p.vendor and r.sku=p.sku and r.qty=p.qty
          and r.price=p.price) matched
      from purchase_orders p left join stock_moves m on m.ticket=p.ref
      left join invoice_reviews r on r.ref=p.ref and r.result='مطابق' and r.actor='byc12'),
    visible as (
      select seq,ref,case when full_po then sku else actual end code,
        case when full_po then item else title end name,state,
        case when full_po or (review and consistent and matched) then invoice end bill,
        full_po,(review and consistent and matched) voucher,
        (consistent and item=title) receipt,moved,
        case when full_po then vendor end supplier,case when full_po then qty end quantity,
        (owner in ('byc12','byc17','byc18','byc20') or boss in ('byc12','byc17','byc18','byc20')) blocked
      from access where full_po or review)
    select ref,code,name,state,bill,full_po,voucher,receipt,moved,supplier,quantity,blocked
    from visible where 1=1"""
    args.append(ctx["user"])
    if sku:
        sql += " and code=?"
        args.append(sku)
    if ref:
        value = ref.removeprefix("PO-").lower()
        if ref.startswith("PO-") and _PO.fullmatch(value):
            sql += " and ref=?"
            args.append(value)
        elif re.fullmatch("PO-[A-F0-9]{10}", ref):
            sql += " and (substr(ref,1,10)=? or bill=?)"
            args += [value, ref]
        elif _PO.fullmatch(value):
            sql += " and (ref=? or bill=?)"
            args += [value, ref]
        else:
            sql += " and bill=?"
            args.append(ref)
    return [_Order(*row) for row in db.execute(sql + " order by seq desc", args)]


def _order_link(base, po):
    label = _bdi("PO-" + po.ref[:10])
    if not (_PO.fullmatch(po.ref) and _SKU.fullmatch(po.sku)):
        return label
    return _link(base, {"sku": po.sku, "ref": "PO-" + po.ref}, label, "courseLink")


def _history(db, po, user):
    events = []
    if po.full:
        for stage, actor, stamp in db.execute(
                "select state,actor,stamp from purchase_log where ref=? order by rowid", (po.ref,)):
            label = {"pending": "تقديم الطلب", "approved": "الموافقة",
                     "received": "الاستلام", "rejected": "الرفض"}.get(stage, "مرحلة غير معروفة")
            events.append(f"<small>{label} · {_bdi(actor)} · {_time(stamp)}</small>")
        if not events:
            events.append("<small>سجل مراحل الطلب غير متوفر.</small>")
    if po.state == "received":
        # Warehouse can see the latest result and local timestamp via match_status.
        row = db.execute("""select result,actor,stamp from invoice_reviews
            where ref=? order by rowid desc limit 1""", (po.ref,)).fetchone()
        if row:
            status, actor, stamp = row
            who = f" · {_bdi(actor)}" if user == "byc9" else ""
            events.append(f"<small>آخر مطابقة · {escape(status)}{who} · {_time(stamp)}</small>")
        elif user == "byc9" and po.blocked:
            events.append("<small>بانتظار مراجع مستقل</small>")
        else:
            events.append("<small>بانتظار المطابقة</small>")
    if po.voucher:
        row = db.execute("""select op,actor,stamp from voucher_events
              where ref=? order by id desc limit 1""", (po.ref,)).fetchone()
        if row:
            stage, actor, stamp = row
            events.append(f"<small>سند الصرف · {_bdi('PV-' + po.ref[:10])} · "
                          f"{_VOUCHER.get(stage, 'غير معروف')} · {_bdi(actor)} · {_time(stamp)}</small>")
    return "".join(events)


def _order_table(db, ctx, q, orders):
    part, nav = _page(ctx["base"], q, "opage", len(orders))
    rows = []
    for po in orders[part]:
        source = _order_link(ctx["base"], po) + f"<small>{_bdi(po.sku)} · {_bdi(po.item, 'auto')}</small>"
        if po.full:
            source += f"<small>{_bdi(po.vendor, 'auto')} · {_num(po.qty)} قطعة</small>"
        bill = _bdi(po.bill) if po.bill else ("غير مسجّل" if po.full else "خارج نطاق العرض")
        state = _STAGE.get(po.state, "غير معروف")
        if po.state == "received":
            state += "<small>" + ("حركة استلام متطابقة" if po.receipt else "تحقّق من حركة الاستلام") + "</small>"
        elif po.moved:
            state += "<small>حركة دون استلام معتمد</small>"
        rows.append((source, bill, state, _history(db, po, ctx["user"])))
    return ('<section class="box"><h2>طلبات الشراء والاستلام</h2>' +
            _table(("الطلب والصنف", "بند الفاتورة", "الحالة", "الدليل والحساب ووقت التسجيل"), rows)
            + nav + "</section>")


def _audit(db, base, q, orders, sku):
    """Compare a chronological replay with a separate GROUP BY over the entire SKU."""
    # SQLite's INTEGER affinity and qty>0 alone can still admit nonnumeric text.
    bad = db.execute("""select item from stock_moves where sku=? and
        (typeof(qty)<>'integer' or qty<=0 or op not in ('buy','issue','use','return')) limit 1""",
        (sku,)).fetchone()
    if bad:
        return '<p class="notice">تعذّر حساب الرصيد. راجع نوع الحركة والكمية المسجّلة.</p>', (bad[0], "")
    grouped = db.execute("""select op,sum(qty),count(*) from stock_moves
                            where sku=? group by op""", (sku,)).fetchall()
    if not grouped:
        return "", None
    totals = {op: qty for op, qty, _ in grouped}
    bought, issued, used, returned = (totals.get(k, 0) for k in ("buy", "issue", "use", "return"))
    part, nav = _page(base, q, "page", sum(n for _, _, n in grouped))
    held = defaultdict(int)
    warehouse = custody = consumed = 0
    rows, warnings = [], set()
    order_map = {o.ref: o for o in orders}
    previous_day, first_item = "", None
    moves = db.execute("""select ticket,item,op,qty,party,day,actor,recorded
                          from stock_moves where sku=? order by rowid""", (sku,))
    for i, (ticket, item, op, qty, party, day, actor, stamp) in enumerate(moves):
        if first_item is None:
            first_item = item
        if first_item != item:
            warnings.add("ارتبط الرمز بأكثر من اسم صنف.")
        if day < previous_day:
            warnings.add("تراجع تاريخ الحركة في ترتيب التسجيل.")
        previous_day = day
        po = order_map.get(ticket) if op == "buy" else None
        if op == "buy":
            warehouse += qty
            if not po or not po.receipt:
                warnings.add("يوجد شراء بلا طلب استلام متطابق ضمن نطاق العرض.")
        elif op == "issue":
            warehouse -= qty
            custody += qty
            held[party] += qty
        elif op == "use":
            custody -= qty
            held[party] -= qty
            consumed += qty
        elif op == "return":
            warehouse += qty
            custody -= qty
            held[party] -= qty
        if warehouse < 0:
            warnings.add("ظهر رصيد سالب في المخزن أثناء التسلسل.")
        if op != "buy" and held[party] < 0:
            warnings.add("ظهرت عهدة سالبة لمستلم أثناء التسلسل.")
        if not part.start <= i < part.stop:
            continue
        source = _ACTION[op]
        if op == "buy":
            source += "<small>" + (_order_link(base, po) if po else "دون ربط موثّق") + "</small>"
        source += f'<details data-report><summary>معرّف الحركة</summary>{_bdi(ticket)}</details>'
        counterparty = _bdi(party, "auto")
        if op != "buy":
            counterparty += f"<small>عهدته بعد الحركة {_num(held[party])}</small>"
        rows.append((source, f"{_bdi(day)}<small>سُجّلت {_time(stamp, utc=True)}</small>",
                     _bdi(actor), counterparty, _num(qty), _num(warehouse), _num(custody), _num(consumed)))

    if (warehouse, custody, consumed) != (bought - issued + returned, issued - used - returned, used):
        warnings.add("أرصدة التسلسل تختلف عن مجاميع أنواع الحركة.")
    if sum(held.values()) != custody or warehouse + sum(held.values()) + consumed != bought:
        warnings.add("مجموع العهد وأرصدة الصنف لا يطابق المستلم.")
    if any((o.state == "received" and not o.receipt) or (o.state != "received" and o.moved)
           for o in orders):
        warnings.add("طلب بلا حركة استلام صحيحة أو بحركة في غير حالتها.")
    stats = "".join(f"<div><small>{name}</small><b>{_num(n)}</b></div>" for name, n in (
        ("المستلم بالشراء", bought), ("في المخزن", warehouse),
        ("في العهد", custody), ("المستهلك", consumed)))
    check = ("".join(f'<p class="notice">{w}</p>' for w in sorted(warnings)) if warnings else
             '<p class="pill">تطابقت أرصدة السجل</p>')
    summary = f"""<div class="stats">{stats}</div>
    <section class="box"><h2>مطابقة الكميات</h2>{check}
    <p>المخزن = المشتريات − الصرف + الإرجاع · {_bdi(f'{bought:,} − {issued:,} + {returned:,} = {warehouse:,}')}</p>
    <p>العهد = الصرف − الاستهلاك − الإرجاع · {_bdi(f'{issued:,} − {used:,} − {returned:,} = {custody:,}')}</p>
    <p>المخزن + عهد المستلمين + المستهلك · {_bdi(f'{warehouse:,} + {sum(held.values()):,} + {consumed:,} = {warehouse + sum(held.values()) + consumed:,}')} قطعة</p>
    <p class="muted">الحساب من أول حركة مسجّلة بافتراض رصيد افتتاحي صفري. الإرجاع يعيد القطع من العهدة دون زيادة المشتريات.</p>
    </section>"""
    timeline = ('<section class="box"><h2>سجل حركات الصنف</h2>'
                '<p>الأرصدة بعد كل حركة بترتيب التسجيل. يرتبط الاستلام بالطلب من خلال المعرّف الكامل. '
                'الصرف والاستهلاك والإرجاع تخصّ الصنف ولا تحدّد دفعة شراء بعينها.</p>' +
                _table(("الحركة والمصدر", "يوم الحركة ووقت التسجيل", "الحساب", "المورّد أو المستلم",
                        "الكمية", "المخزن", "العهد", "المستهلك"), rows) + nav + "</section>")
    if held:
        part, nav = _page(base, q, "hpage", len(held))
        holders = [(_bdi(party, "auto"), _num(held[party])) for party in sorted(held)[part]]
        timeline += ('<section class="box"><h2>العهد حسب المستلم</h2>' +
                     _table(("المستلم", "الرصيد المتبقي"), holders) + nav + "</section>")
    return summary, (first_item, timeline)


def render(db, ctx):
    """Return inner HTML only. Permission comes from the authenticated session."""
    user, base, demo = ctx.get("user"), ctx.get("base"), ctx.get("demo")
    if (user not in ("byc9", "byc11") or ctx.get("mode") != "stock"
            or not isinstance(demo, bool) or base != ("/operations" if demo else "/staff/trace")):
        return '<p class="notice">لا تملك صلاحية عرض سجل المخزون.</p>'
    form, q = _filters(ctx)
    if q is None:
        return form
    sku, ref = q.get("sku", ""), q.get("ref", "")
    if not sku and not ref:
        return form + _index(db, ctx, q)
    empty = '<p class="notice">لم يُعثر على سجل مطابق ضمن نطاق العرض. راجع الرمز أو المرجع.</p>'
    if ref:
        selected = _orders(db, ctx, sku, ref)
        if not selected:
            return form + empty
        if len(selected) > 1:
            return (form + '<p class="notice">يتكرر المرجع. اختر طلبًا محددًا قبل عرض الحركات.</p>'
                    + _order_table(db, ctx, q, selected))
        sku = selected[0].sku
        if not _SKU.fullmatch(sku):
            return form + empty
    orders = _orders(db, ctx, sku)
    summary, data = _audit(db, base, q, orders, sku)
    if not orders and data is None:
        return form + empty
    item, timeline = data if data else (orders[0].item, "")
    heading = (f'<div class="line"><h2>{_bdi(sku)} · {_bdi(item, "auto")}</h2>'
               + _link(base, {"sku": sku}, "كل طلبات الصنف") + "</div>")
    if not data:
        summary = '<p class="notice">لا توجد حركة مخزون لهذا الصنف. لا يمكن حساب الرصيد.</p>'
    if ref:
        heading += '<p class="muted">يقتصر مرشّح المرجع على الطلب. الأرصدة والحركات تشمل الصنف كاملًا.</p>'
    order_table = _order_table(db, ctx, q, selected if ref else orders) if orders else ""
    return form + heading + summary + order_table + timeline


def seed_demo(db):
    """Fill only an empty, isolated in-memory sample. The caller owns the transaction."""
    tables = ("stock_moves", "purchase_orders", "purchase_log", "invoice_reviews",
              "voucher_events", "trial_journal")
    if (any(name for _, _, name in db.execute("pragma database_list")) or
            any(db.execute("select 1 from " + t + " limit 1").fetchone() for t in tables)):
        raise ValueError("An empty in-memory stock demo is required")
    ref, sku, item, vendor, invoice = "a" * 32, "IT-001", "خرطوشة حبر", "SUP-01", "INV-101/1"
    db.execute("""insert into purchase_orders values (?,'byc3','byc2',?,?,10,100,?,'received',?)""",
               (ref, sku, item, vendor, invoice))
    db.executemany("insert into purchase_log values(?,?,?,?,?)", (
        (ref, "pending", "byc3", "", "2026-11-01 08:20:00"),
        (ref, "approved", "byc2", "", "2026-11-01 10:00:00"),
        (ref, "received", "byc11", invoice, "2026-11-02 09:30:00")))
    db.execute("""insert into invoice_reviews values(?,?,'byc12',?,?,?,10,100,'مطابق','2026-11-02 10:00:00')""",
               ("e" * 32, ref, invoice, vendor, sku))
    for i, (op, qty) in enumerate((("buy", 10), ("issue", 6), ("use", 2), ("return", 1))):
        day = f"2026-11-0{i + 2}"
        db.execute("""insert into stock_moves values(?,?,?,?,?,?,?,?, 'byc11',?)""",
                   ("abcd"[i] * 32, sku, item, op, qty, vendor if not i else "LAB-01",
                    100 if not i else 0, day, day + " 06:30:00"))
