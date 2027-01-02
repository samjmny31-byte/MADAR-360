"""Personal routing card. No roster, credentials, new grants or write operations."""
from html import escape


def _inbox(db, roles, account):
    # Count only current assignments. An old reviewer column cannot establish access.
    messages = orders = 0
    for owner, kind, count in db.execute(
        """SELECT owner,kind,count(*) FROM staff_records
           WHERE reviewer=? AND owner<>? AND stage='sent' GROUP BY owner,kind""",
        (account, account),
    ):
        if owner in roles and roles[owner][1] == kind and roles[owner][2] == account:
            messages += count
    for owner, count in db.execute(
        """SELECT owner,count(*) FROM purchase_orders
           WHERE boss=? AND owner<>? AND state='pending' GROUP BY owner""",
        (account, account),
    ):
        if owner in roles and roles[owner][2] == account:
            orders += count
    return messages, orders


def render(db, roles, account, fields):
    if account not in roles:
        return ''
    title, kind, reviewer = roles[account]
    assigned = reviewer in roles and reviewer != account
    if assigned:
        route = (f'جهة المراجعة المباشرة <b>{escape(roles[reviewer][0])}</b>'
                 '<p>تُحال إليها معاملات هذا التكليف وطلبات الشراء الجديدة.</p>')
    else:
        route = ('<b>لا يوجد مراجع مستقل محدد لهذا التكليف.</b>'
                 '<p>يمكنك حفظ مسودة. يتطلب إرسالها أو إنشاء طلب شراء جديد تحديد مراجع مستقل. '
                 'تظل مراجعة الوارد مرتبطة بالتفويض الممنوح لهذا الحساب.</p>')
    messages, orders = _inbox(db, roles, account)
    owned = dict(db.execute(
        """SELECT stage,count(*) FROM staff_records
           WHERE owner=? AND kind=? GROUP BY stage""", (account, kind)))
    outgoing = db.execute(
        "SELECT count(*) FROM purchase_orders WHERE owner=? AND state='pending'",
        (account,),
    ).fetchone()[0]
    blocked = ''
    if not assigned and (owned.get('sent', 0) or outgoing):
        blocked = '<p>توجد إحالات سابقة معلّقة. راجع مسؤول التكليف قبل إعادة الإرسال.</p>'
    return f'''<section aria-labelledby="assignment-heading">
    <h2 id="assignment-heading">تكليفي ومسار المراجعة</h2>
    <p><b>{escape(title)}</b> · <bdi dir="ltr">{escape(account)}</bdi></p>
    <small>يعرض هذا الحساب تكليفًا واحدًا. افتح الحساب المخصص لأي تكليف آخر.</small>
    <article>{route}{blocked}</article>
    <h3>بانتظار مراجعتي</h3>
    <div class="metrics">
    <a href="#work">معاملات واردة<b>{messages}</b></a>
    <a href="#orders">طلبات شراء واردة<b>{orders}</b></a>
    </div>
    <h3>معاملاتي · {escape(fields[kind][0])}</h3>
    <div class="metrics">
    <a href="#work">مسوداتي<b>{owned.get('draft', 0)}</b></a>
    <a href="#work">معادة للتصحيح<b>{owned.get('returned', 0)}</b></a>
    <a href="#work">معاملاتي المرسلة قيد المراجعة<b>{owned.get('sent', 0)}</b></a>
    <a href="#orders">طلباتي قيد المراجعة<b>{outgoing}</b></a>
    </div>
    <small>تشمل الأعداد المعاملات وطلبات الشراء فقط. لا تمنح البطاقة صلاحية اعتماد أو صرف.</small>
    <div class="links"><a href="#work">فتح المعاملات</a>
    <a href="#orders">طلبات الشراء</a><a href="/staff/trace">سجلي اليومي</a></div></section>'''
