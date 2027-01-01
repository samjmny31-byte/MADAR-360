"""Optional, short-lived visit pairing. The only durable relationship is one visit to one login."""
from dataclasses import dataclass
from html import escape
import re
import secrets
import time

LIFETIME = 180
_CAMPUS = re.compile(r'(ST-[0-9]{3,8}|LE-[0-9]{3,8})-(20[0-9]{2})')
_STAFF_CODE = re.compile(r'(?:EM|AD)-[0-9]{3,8}')


def init(db, demo=False):
    db.execute("""CREATE TABLE IF NOT EXISTS trace_visit(
        visit TEXT PRIMARY KEY REFERENCES gate_events(ticket),
        account TEXT NOT NULL, linked TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS trace_login ON trace_visit(account,visit)")
    db.execute("CREATE INDEX IF NOT EXISTS trace_door ON gate_events(visit,stamp)")
    db.execute("""CREATE TABLE IF NOT EXISTS trace_task(
        id INTEGER PRIMARY KEY, uid TEXT NOT NULL, ticket TEXT NOT NULL,
        action TEXT NOT NULL CHECK(action IN ('add','finish','reopen')),
        stamp TEXT NOT NULL DEFAULT(datetime('now','+3 hours')))""")
    db.execute("CREATE INDEX IF NOT EXISTS trace_task_actor ON trace_task(uid,stamp)")
    if demo:
        return
    # No backdating for existing tasks. Triggers share the task's transaction and rollback.
    db.execute("""CREATE TRIGGER IF NOT EXISTS trace_task_add AFTER INSERT ON staff_tasks
        BEGIN INSERT INTO trace_task(uid,ticket,action) VALUES(new.uid,new.ticket,'add'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS trace_task_state AFTER UPDATE OF done ON staff_tasks
        WHEN old.done<>new.done
        BEGIN INSERT INTO trace_task(uid,ticket,action)
        VALUES(new.uid,new.ticket,CASE WHEN new.done=1 THEN 'finish' ELSE 'reopen' END); END""")


@dataclass(frozen=True)
class Pair:
    account: str
    code: str
    session: str
    expires: float
    campus: bool


def _live(app, pair, now):
    sessions = app.campus_tokens if pair.campus else app.tokens
    login = sessions.get(pair.session)
    return bool(login and login[0] == pair.account and min(login[1],pair.expires)>now)


def _prune(app, account=None):
    now = time.monotonic()
    for key, pair in list(app.trace_pending.items()):
        if pair.account == account or not _live(app, pair, now):
            del app.trace_pending[key]


def _open(db, account):
    return db.execute("""SELECT 1 FROM trace_visit t
        WHERE t.account=? AND NOT EXISTS(SELECT 1 FROM gate_events g
        WHERE g.visit=t.visit AND g.event LIKE 'out:%') LIMIT 1""",(account,)).fetchone()


def issue(app,db,account,session,code):
    campus = _CAMPUS.fullmatch(account)
    if campus:
        code=campus[1]
    elif account not in app.roles or account=='byc13':
        return None,'لا يتاح ربط زيارة لحساب تسجيل الدخول في البوابة.'
    else:
        code=code.strip().upper()
        if not _STAFF_CODE.fullmatch(code):
            return None,'أدخل رمز موظف أو إداري مطابقًا للرمز لدى الأمن، مثل EM-001.'
    _prune(app,account)
    now=time.monotonic()
    pair=Pair(account,code,session,now+LIFETIME,bool(campus))
    if not _live(app,pair,now):
        return None,'انتهت الجلسة.'
    if _open(db,account):
        return None,'لديك زيارة مرتبطة ومفتوحة. سجّل الخروج من المبنى أولًا.'
    token=secrets.token_hex(6).upper()
    while token in app.trace_pending:
        token=secrets.token_hex(6).upper()
    app.trace_pending[token]=pair
    return token,None


def registration(app,db,u,ticket,fields,save,eligible):
    """Called within BEGIN IMMEDIATE by the authenticated gate writer."""
    if u!='byc13' or u not in app.roles:
        return 'تسجيل الحركة من اختصاص أمن الكلية.'
    proof=fields.get('pair',[''])[0].strip().upper()
    if not proof:
        return save(db,u,ticket,fields)
    code=fields.get('code',[''])[0].strip().upper()
    event=fields.get('event',[''])[0]
    if not event.startswith('in:') or code.startswith('VI-'):
        return 'يُستخدم رمز الربط لدخول صاحب حساب فقط. اتركه فارغًا في الحركات الأخرى.'
    prior=db.execute('select code,event from gate_events where ticket=?',(ticket,)).fetchone()
    if prior:
        # Idempotent retries can never attach an old entry to a different user.
        if prior==(code,event) and db.execute('select 1 from trace_visit where visit=?',(ticket,)).fetchone():
            return None
        return 'لا يمكن ربط حركة سابقة. حدّث الصفحة.'
    _prune(app)
    pair=app.trace_pending.get(proof)
    invalid='رمز الربط غير صالح لهذا الدخول أو انتهت مدته. لم تُحفظ الحركة.'
    if not pair or pair.code!=code or pair.account==u:
        return invalid
    if pair.campus:
        identity,year=pair.account.rsplit('-',1)
        session=app.campus_tokens[pair.session]
        if not db.execute("""SELECT 1 FROM campus_login WHERE code=? AND yr=?
            AND phase='active' AND rev=?""",(identity,int(year),session[3])).fetchone() or not eligible(db,identity,int(year)):
            return invalid
    elif pair.account not in app.roles or not db.execute(
            'SELECT 1 FROM staff_login WHERE uid=? AND temporary=0',(pair.account,)).fetchone():
        return invalid
    if _open(db,pair.account):
        return 'توجد زيارة مرتبطة مفتوحة. يلزم تسجيل الخروج أولًا.'
    error=save(db,u,ticket,fields)
    if error:
        return error
    db.execute("""INSERT INTO trace_visit(visit,account,linked)
                  VALUES(?,?,datetime('now','+3 hours'))""",(ticket,pair.account))
    del app.trace_pending[proof]
    return None


def panel(app,db,account,session,base,csrf,token=None):
    if account=='byc13':
        return ''
    if _open(db,account):
        return '<p class="notice">لديك زيارة مفتوحة مرتبطة بهذا الحساب. تُغلق عند تسجيل الخروج لدى الأمن.</p>'
    campus=_CAMPUS.fullmatch(account)
    text=('<p>رمزك لدى الأمن <bdi>'+escape(campus[1])+'</bdi></p>' if campus else
          '<label>رمزك التجريبي لدى الأمن<input name="code" dir="ltr" maxlength="11" placeholder="EM-001" required></label>')
    hidden=f'<input type="hidden" name="csrf" value="{escape(csrf)}">'
    _prune(app)
    available=any(v.account==account and v.session==session for v in app.trace_pending.values())
    cancel=(f'<form action="{base}" method="post">{hidden}<button class="btn" name="op" value="cancel">إلغاء الرمز</button></form>' if available else '')
    if token:
        return (f'<section class="box tracePair"><h2>رمز ربط هذه الزيارة</h2><p>أظهر هذا الرمز لموظف الأمن عند تسجيل دخول المبنى.</p>'
                f'<p><bdi dir="ltr" class="pairCode">{escape(token)}</bdi></p>'
                '<p>يُستخدم مرة واحدة خلال ثلاث دقائق ما دامت الجلسة نشطة. لن يظهر مجددًا. لا تشارك كلمة المرور.</p>'
                f'{cancel}<a href="{base}">العودة إلى سجلي</a></section>')
    return (f'<details class="box tracePair"><summary>ربط زيارتي عند دخول الكلية</summary>'
            '<p>الربط اختياري لهذه الزيارة فقط. أعطِ موظف الأمن الرمز المؤقت عند الدخول. لا يُحتسب الحضور الدراسي أو الوظيفي بمجرد دخول المبنى.</p>'
            f'<form class="filters" action="{base}" method="post">{hidden}{text}'
            '<button type="submit" name="op" value="issue">إصدار رمز لثلاث دقائق</button></form>'
            + ('<small>إصدار رمز جديد يُلغي الرمز السابق.</small>' if available else '')+cancel+'</details>')


def cancel(app,account):
    _prune(app,account)
