"""Encrypted demo on Render. No database imports or public registration."""
import os, json, ssl, threading, tempfile, re, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from init_r55b_demo import initialize
import preview_routes
import secure_scoped_r56x as server
from protection_r54 import tls_context

ROLES = 'lecturer department student guardian audit control dean'.split()

import os,html,json,re
import student_hub as hub
import operations
import trace_link
import assignment_view
import signin
from pathlib import Path
TEMPLATES=[r['code']+' · '+r['name'] for r in json.loads(Path(__file__).with_name('SOURCE_DATA_R10.json').read_text(encoding='utf8'))['forms']]
from datetime import date,datetime,timezone,timedelta
import hashlib,hmac,secrets,time,sqlite3
from urllib.parse import parse_qs, urlencode
from http.cookies import SimpleCookie
from contextlib import closing

def verifier(password,salt):
    return salt+hashlib.scrypt(password.encode(),salt=salt,n=32768,r=8,p=1,dklen=32,maxmem=67108864)

FIELDS={'course':('مقترحات المقررات','اسم المقرر','الساعات المعتمدة',12),
        'finance':('طلبات مالية','غرض الطلب','المبلغ بالريال اليمني',999999999),
        'admin':('المراسلات الإدارية','موضوع المذكرة','مدة الإنجاز بالأيام',365)}
STAGES={'draft':'مسودة','sent':'بانتظار المراجعة','reviewed':'تمت المراجعة','returned':'معادة للتصحيح'}

def record_action(db,roles,u,ticket,action,f):
    if u not in roles:return 403
    _,kind,boss=roles[u]
    if action=='draft':
        title=f.get('title',[''])[0].strip()
        val=f.get('amount',[''])[0].strip()
        if not 1<=len(title)<=120 or not val.isdecimal() or len(val)>9 or not 1<=int(val)<=FIELDS[kind][3]:return 400
        if db.execute('select count(*) from staff_records where owner=?',(u,)).fetchone()[0]>=300:return 409
        cur=db.execute("insert into staff_records values(?,?,?,?,?,null,'draft') on conflict(ticket) do nothing",(ticket,u,kind,title,int(val)))
        if not cur.rowcount:return 409
    elif action=='submit' and boss in roles and boss!=u:
        cur=db.execute("update staff_records set reviewer=?,stage='sent' where ticket=? and owner=? and kind=? and stage='draft'",(boss,ticket,u,kind))
    elif action in ('reviewed','returned'):
        row=db.execute("select owner,kind from staff_records where ticket=? and reviewer=? and stage='sent'",(ticket,u)).fetchone()
        if not row or row[0]==u or row[0] not in roles or roles[row[0]][1:]!=[row[1],u]:return 403
        cur=db.execute("update staff_records set stage=? where ticket=? and stage='sent'",(action,ticket))
    else:return 403
    if not cur.rowcount:return 409
    db.execute('insert into staff_history(ticket,actor,action) values(?,?,?)',(ticket,u,action))
    return 0

def workspace(db,roles,u,hidden):
    if u not in roles:return ''
    title,kind,boss=roles[u]
    heading,caption,label,limit=FIELDS[kind]
    note='الإحالة إلى '+html.escape(roles[boss][0]) if boss in roles and boss!=u else 'حفظ مسودات فقط حتى تحديد مراجع مستقل'
    output=[f"""<section><h2>{html.escape(title)}</h2><small>بيئة مراجعة · بيانات اختبار فقط · المراجعة لا تنفذ صرفًا أو اعتمادًا رسميًا</small>
    <h3>{heading}</h3><small>{note}</small>
    <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
    <label>{caption}<input required name=title maxlength=120></label>
    <label>{label}<input required type=number name=amount min=1 max={limit}></label>
    <button name=action value=draft>حفظ مسودة</button></form>"""]
    for incoming in (True,False):
        sql="reviewer=? and stage='sent'" if incoming else "owner=?"
        group=[]
        for ticket,owner,k,subject,val,reviewer,status in db.execute('select * from staff_records where '+sql+' order by rowid desc',(u,)):
            if owner not in roles or roles[owner][1]!=k:continue
            if incoming and (owner==u or roles[owner][2]!=u):continue
            buttons=''
            if incoming:
                buttons='<button name=action value=reviewed>تأكيد المراجعة</button> <button name=action value=returned>إعادة للمرسل</button>'
            elif status=='draft' and boss in roles and boss!=u:
                buttons='<button name=action value=submit>إرسال للمراجعة</button>'
            group.append(f"""<article><b>{html.escape(subject)}</b><small>{html.escape(roles[owner][0])} · {FIELDS[k][2]} {val:,} · {STAGES[status]}</small>
            <form method=post>{hidden}<input type=hidden name=ticket value="{ticket}">{buttons}</form></article>""")
        if group:
            caption='الوارد للمراجعة' if incoming else 'معاملاتي'
            output.append(f'<h3>{caption} ({len(group)})</h3>'+''.join(group))
    return ''.join(output)+'</section>'

SECTORS=[
('مجلس الإدارة','قرار|تكليف|متابعة قرار|مراجعة مؤشر'),
('العمادة','توجيه|متابعة قسم|مراجعة توصية'),
('الشؤون الأكاديمية','خطة دراسية|مقرر|جدول|محاضرة منفذة|محاضرة مؤجلة|محاضرة تعويضية'),
('القبول والتسجيل','استفسار|طلب التحاق|استكمال ملف|قبول|قيد|تحويل|انسحاب|تخرج'),
('الكنترول','اختبار|رصد درجة|مراجعة نتيجة|مراجعة معدل'),
('الشؤون المالية','مطالبة رسوم|مراجعة تحصيل|مراجعة صرف|مراجعة قيد'),
('الموارد البشرية','مباشرة|عقد|دوام|إجازة|مراجعة راتب'),
('التسويق والعلاقات العامة','حملة|استفسار|اتصال|متابعة|إحالة للقبول'),
('الجودة','معيار|تقييم|إجراء تصحيحي|متابعة اعتماد'),
('المخازن والمشتريات','طلب شراء|فحص توريد|جرد|مطابقة عهدة'),
('نظم المعلومات','جهاز|صيانة|مراجعة حساب|طلب صلاحية|إغلاق بلاغ'),
('الأرشيف','استلام وثيقة|فهرسة|استرجاع|إعادة وثيقة'),
('إدارة العمليات','مهمة|تكليف|متابعة|إنجاز|إحالة')]
def sector_id(u):
    n=int(u[3:])
    if 22<=n<=31 or 38<=n<=51:return 2
    return {1:0,2:1,3:10,4:7,5:1,7:2,8:8,9:5,10:3,11:9,12:5,14:6,17:5,18:5,19:6,20:5,21:11,32:3,33:3,34:4,35:3,37:11}.get(n,12)

def sector_save(db,u,ticket,f):
    i=sector_id(u)
    ref=f.get('ref',[''])[0].strip()
    event=f.get('event',[''])[0]
    note=f.get('note',[''])[0].strip()
    if event not in SECTORS[i][1].split('|') or not re.fullmatch('[A-Za-z0-9_-]{1,32}',ref) or not 1<=len(note)<=300:
        return 'اختر نوعًا متاحًا واكتب رمزًا إنجليزيًا ووصفًا مختصرًا.'
    db.execute('insert into sector_events(ticket,uid,sector,ref,event,note) values(?,?,?,?,?,?) on conflict(ticket) do nothing',(ticket,u,i,ref.upper(),event,note))

def sector_view(db,u,hidden):
    i=sector_id(u)
    name,events=SECTORS[i]
    counts={}
    if u in ('byc1','byc2'):
        counts=dict(db.execute('select sector,count(*) from sector_events group by sector'))
    options=''.join('<option>'+x+'</option>' for x in events.split('|'))
    timeline=[]
    rows=db.execute('select ref,event,note,stamp from sector_events where uid=? order by rowid desc limit 100',(u,))
    for ref,event,note,stamp in rows:
        timeline.append(f'<article><b>{html.escape(ref)} · {html.escape(event)}</b><small>{stamp} بتوقيت اليمن</small>{html.escape(note)}</article>')
    directory=[]
    for j,(sector,types) in enumerate(SECTORS):
        count=f' · {counts.get(j,0)} حدث' if u in ('byc1','byc2') else ''
        directory.append(f'<article><b>{sector}{count}</b><small>{types.replace("|"," · ")}</small></article>')
    return f"""<h2>{name}</h2><p>سجل التكليف · استخدم رمزًا تجريبيًا ثابتًا للمتابعة دون أسماء. لا يغيّر هذا السجل الدرجات أو الأرصدة أو الصلاحيات.</p>
    <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
    <label>رمز المتابعة<input name=ref required maxlength=32 pattern="[a-zA-Z0-9_\\-]+" dir=ltr placeholder="REF-101"></label>
    <label>نوع النشاط<select name=event>{options}</select></label>
    <label>ما الذي تم؟<textarea required name=note rows=3 maxlength=300></textarea></label>
    <button name=action value=sector>تسجيل النشاط</button></form>
    <h3>آخر 100 نشاط لهذا التكليف</h3>{''.join(timeline) or 'لا توجد أنشطة مسجلة.'}
    <details><summary>دليل القطاعات الـ13</summary>{''.join(directory)}</details>"""

def overview(db,u):
    if u not in ('byc1','byc2'):return ''
    inside=db.execute("select count(distinct visit) from gate_events where event like 'in:%' and visit not in (select visit from gate_events where event like 'out:%')").fetchone()[0]
    bought,issued,used,back=[db.execute('select coalesce(sum(qty),0) from stock_moves where op=?',(op,)).fetchone()[0] for op in ('buy','issue','use','return')]
    return f"""<h2>حركة الكلية · بيانات اختبار</h2><div class=metrics><a href="#sector">داخل الكلية الآن<b>{inside}</b></a><a href="#sector">قطع في المخزن<b>{bought-issued+back:,}</b></a><a href="#sector">قطع في العهد<b>{issued-used-back:,}</b></a><a href="#sector">قطع مستهلكة<b>{used:,}</b></a></div>"""

_STOCK_LABELS={'buy':'شراء واستلام','issue':'صرف إلى عهدة','use':'استهلاك من العهدة','return':'إرجاع إلى المخزن'}

def stock_init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS stock_moves(
        ticket TEXT PRIMARY KEY, sku TEXT NOT NULL, item TEXT NOT NULL,
        op TEXT NOT NULL CHECK(op IN ('buy','issue','use','return')), qty INTEGER NOT NULL CHECK(qty>0),
        party TEXT NOT NULL, cost INTEGER NOT NULL CHECK(cost>=0), day TEXT NOT NULL,
        actor TEXT NOT NULL, recorded TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute('CREATE INDEX IF NOT EXISTS stock_by_sku ON stock_moves(sku,day)')

def stock_save(db,u,ticket,f):
    if u!='byc11':return 'صلاحية تسجيل الحركة للمخازن فقط'
    if not re.fullmatch('[a-f0-9]{32}',ticket):return 'معرف غير صالح'
    def field(k):
        values=f.get(k,[])
        return ' '.join(values[0].split()) if len(values)==1 else ''
    sku=field('sku').upper()
    item,op,party,day=map(field,('item','op','party','day'))
    if not re.fullmatch('[A-Z0-9._-]{1,32}',sku) or op not in _STOCK_LABELS or not 1<=len(party)<=80 or len(item)>80:
        return 'راجع رمز الصنف واسم الجهة ونوع الحركة'
    today=datetime.now(timezone(timedelta(hours=3))).date()
    try:
        if date.fromisoformat(day).isoformat()!=day or date.fromisoformat(day)>today:raise ValueError
    except ValueError:return 'أدخل تاريخًا صحيحًا لا يتجاوز اليوم'
    q,p=field('qty'),field('cost') or '0'
    if not re.fullmatch(r'\d{1,7}',q) or not int(q) or not re.fullmatch(r'\d{1,9}',p):
        return 'الكمية عدد صحيح موجب وسعر الوحدة بالريال'
    qty,cost=int(q),int(p)
    if (op=='buy')!=(cost>0):return 'سعر الوحدة موجب ومطلوب للشراء فقط'
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    prev=db.execute('SELECT item,max(day) FROM stock_moves WHERE sku=?',(sku,)).fetchone()
    if prev[0] and item and item!=prev[0]:return 'هذا الرمز مسجل لصنف آخر'
    item=item or prev[0]
    if not item:return 'أدخل اسم الصنف عند تسجيل أول شراء'
    args=(sku,item,op,qty,party,cost,day,u)
    old=db.execute('SELECT sku,item,op,qty,party,cost,day,actor FROM stock_moves WHERE ticket=?',(ticket,)).fetchone()
    if old:return None if old==args else 'استُخدم رقم الطلب لحركة أخرى. حدّث الصفحة'
    if prev[1] and day<prev[1]:return 'لا يمكن تأريخ الحركة قبل آخر حركة للصنف'
    available,held=db.execute("""SELECT
        coalesce(sum(CASE WHEN op IN ('buy','return') THEN qty WHEN op='issue' THEN -qty ELSE 0 END),0),
        coalesce(sum(CASE WHEN party=? AND op!='buy' THEN CASE WHEN op='issue' THEN qty ELSE -qty END ELSE 0 END),0)
        FROM stock_moves WHERE sku=?""",(party,sku)).fetchone()
    if op=='issue' and qty>available:return 'رصيد المخزن غير كافٍ'
    if op in ('use','return') and qty>held:return 'لا توجد كمية كافية بعهدة هذا المستلم'
    db.execute('INSERT INTO stock_moves(ticket,sku,item,op,qty,party,cost,day,actor) VALUES(?,?,?,?,?,?,?,?,?)',(ticket,*args))

def stock_view(db,u,hidden):
    if u not in ('byc9','byc11'):return ''
    esc=html.escape
    items={}
    for sku,item,op,qty,party,cost,day in db.execute('SELECT sku,item,op,qty,party,cost,day FROM stock_moves ORDER BY rowid'):
        a=items.setdefault(sku,dict(name=item,buy=0,issue=0,use=0,cost=0,held={},last=''))
        if op=='buy':
            a['buy']+=qty
            a['cost']+=cost*qty
            a['last']=day
        else:
            a['held'][party]=a['held'].get(party,0)+(qty if op=='issue' else -qty)
            if op=='use':a['use']+=qty
            else:a['issue']+=qty if op=='issue' else -qty
    parts=['<h2>المخازن والمشتريات</h2><small>سجل تجريبي للقطع والعهد · لا يُنشئ قيدًا ماليًا</small>']
    if u=='byc11':
        opts=''.join(f'<option value="{k}">{v}</option>' for k,v in _STOCK_LABELS.items() if k!="buy")
        codes=''.join(f'<option value="{k}">{esc(v["name"])}</option>' for k,v in items.items())
        today=datetime.now(timezone(timedelta(hours=3))).date().isoformat()
        parts.append(f"""<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
        <label>الحركة<select name=op>{opts}</select></label>
        <label>رمز الصنف بالإنجليزية أو الأرقام<input required name=sku list=skus maxlength=32 placeholder="IT-001"></label>
        <datalist id=skus>{codes}</datalist>
        <a href="#orders">استلام المشتريات من الطلبات المعتمدة</a>
        <label>تاريخ الحركة<input required type=date name=day value="{today}" max="{today}"></label>
        <label>الكمية بالقطعة<input required type=number name=qty min=1 max=9999999></label>
        
        <label>رمز المستلم<input required name=party maxlength=80></label>
        <button name=action value=stock>تسجيل الحركة</button></form>""")
    parts.append('<h3>الأرصدة حسب الصنف</h3>' if items else '<p>لم تُسجّل حركات بعد.</p>')
    for sku,a in items.items():
        held=''.join(f'<small>{esc(p)} · {q:,} قطعة</small>' for p,q in a['held'].items() if q)
        parts.append(f"""<article><b>{sku} · {esc(a['name'])}</b>
        <p>المشتريات {a['buy']:,} · صافي الصرف {a['issue']:,} · في المخزن {a['buy']-a['issue']:,} · في العهد {a['issue']-a['use']:,} · مستهلك {a['use']:,}</p>
        <small>إجمالي الشراء {a['cost']:,} ريال · آخر شراء {a['last']}</small>{held}</article>""")
    parts.append('<h3>آخر 100 حركة</h3>')
    for sku,op,qty,party,cost,day,actor,po in db.execute('SELECT sku,op,qty,party,cost,day,actor,(select ref from purchase_orders where ref=stock_moves.ticket) FROM stock_moves ORDER BY rowid DESC LIMIT 100'):
        order=" · PO-"+po[:10] if po else ""
        price=f' · {cost:,} ريال للقطعة · الإجمالي {cost*qty:,} ريال' if cost else ''
        parts.append(f'<article>{day} · {sku} · {_STOCK_LABELS[op]} · {qty:,} · {esc(party)}{price}{order}<small>سجلها {esc(actor)}</small></article>')
    return ''.join(parts)

GATE_TYPES={'ST':'طالب','LE':'محاضر','EM':'موظف','AD':'إدارة','VI':'زائر'}
GATE_EVENTS={
    'in':('دخول',{'study':'دراسة','work':'دوام','teach':'تدريس','visit':'زيارة','service':'معاملة'}),
    'log':('نشاط',{'lesson':'حضور محاضرة','teach':'إلقاء محاضرة','lab':'تدريب عملي','exam':'اختبار','meeting':'اجتماع','request':'تقديم طلب','done':'إنجاز معاملة','work':'مهمة وظيفية','visit':'زيارة قسم'}),
    'out':('خروج',{'end':'انتهاء الزيارة أو الدوام','permit':'استئذان','break':'استراحة'})}

def gate_init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS gate_events(
        ticket TEXT PRIMARY KEY,code TEXT NOT NULL,event TEXT NOT NULL,
        visit TEXT NOT NULL,stamp TEXT NOT NULL,actor TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS gate_code ON gate_events(code)")

def gate_save(db,u,ticket,f):
    if u!='byc13':return 'هذا الإجراء مخصص لأمن الكلية.'
    code=f.get('code',[''])[0].strip().upper()
    event=f.get('event',[''])[0]
    kind,_,reason=event.partition(':')
    if not re.fullmatch(r'(ST|LE|EM|AD|VI)-[0-9]{3,8}',code):return 'أدخل رمزًا تجريبيًا صالحًا مثل ST-001.'
    if kind not in GATE_EVENTS or reason not in GATE_EVENTS[kind][1]:return 'اختر الحركة وسببها.'
    if not re.fullmatch('[a-f0-9]{32}',ticket):return 'معرّف الطلب غير صالح.'
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    old=db.execute('SELECT code,event FROM gate_events WHERE ticket=?',(ticket,)).fetchone()
    if old:return None if tuple(old)==(code,event) else 'استُخدم معرّف الطلب لحركة أخرى. حدّث الصفحة.'
    last=db.execute('SELECT event,visit FROM gate_events WHERE code=? ORDER BY rowid DESC LIMIT 1',(code,)).fetchone()
    inside=last is not None and not last[0].startswith('out:')
    if inside and kind=='in':return 'الدخول مسجل مسبقًا. سجّل نشاطًا أو خروجًا.'
    if not inside and kind!='in':return 'يجب تسجيل الدخول قبل النشاط أو الخروج.'
    stamp=datetime.now(timezone(timedelta(hours=3))).isoformat(timespec='seconds')
    db.execute('INSERT INTO gate_events VALUES(?,?,?,?,?,?)',(ticket,code,event,ticket if kind=='in' else last[1],stamp,u))

def gate_view(db,u,hidden):
    if u!='byc13':return ''
    inside=db.execute("""SELECT code,substr(stamp,1,16) FROM gate_events
        WHERE rowid IN (SELECT max(rowid) FROM gate_events GROUP BY code)
        AND event NOT LIKE 'out:%' ORDER BY rowid DESC""").fetchall()
    types=' · '.join(f'{label} <bdi>{code}-001</bdi>' for code,label in GATE_TYPES.items())
    choices=''.join(f'<option value="{k}:{r}">{label} — {desc}</option>' for k,(label,m) in GATE_EVENTS.items() for r,desc in m.items())
    current=' '.join(f'<bdi>{html.escape(row[0])}</bdi>' for row in inside[:100])
    cards=[]
    for code,event,stamp,actor in db.execute('SELECT code,event,stamp,actor FROM gate_events ORDER BY rowid DESC LIMIT 100'):
        kind,reason=event.split(':')
        label,m=GATE_EVENTS[kind]
        cards.append(f'<article><bdi>{html.escape(code)}</bdi> · {GATE_TYPES[code[:2]]} · {label} — {m[reason]}<small><bdi>{stamp[:19].replace("T"," ")}</bdi> · تسجيل <bdi>{html.escape(actor)}</bdi></small></article>')
    return f"""<section><h2>حركة بوابة الكلية</h2>
    <p>تسجيل يدوي تجريبي بتوقيت اليمن. استخدم رموزًا افتراضية فقط، دون أسماء أو أرقام حقيقية.</p>
    <small>{types}</small>
    <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
    <label>رمز الشخص<input dir=ltr name=code maxlength=11 required placeholder="ST-001"></label>
    <label>الحركة والسبب<select name=event required><option value="">اختر الحركة</option>{choices}</select></label>
    <label>رمز ربط الزيارة عند الدخول فقط (اختياري)<input dir="ltr" type="text" name="pair" autocomplete="off" maxlength="12" pattern="[A-Fa-f0-9]{{12}}" placeholder="12 خانة"></label>
    <small>يعرض صاحب الحساب الرمز بنفسه من «سجل يومي». تحقّق من هوية حامل الرمز ومن مطابقة رمز الشخص قبل التسجيل. لا تطلب كلمة المرور.</small>
    <button name=action value=gate>تسجيل الحركة</button></form>
    <a href="/staff/trace?view=gate">استعلام عن زيارات شخص وتوقيتها</a>
    <h3>داخل الكلية الآن ({len(inside)})</h3><p>{current or 'لا توجد زيارات مفتوحة.'}</p>
    <h3>آخر 100 حركة</h3>{''.join(cards) or 'لا توجد حركات.'}</section>"""

PO_STATE={'pending':'بانتظار المراجعة','approved':'بانتظار الاستلام','rejected':'مرفوض','received':'تم الاستلام'}
def po_init(db):
    db.execute("""create table if not exists purchase_orders(
    ref text primary key,owner text not null,boss text not null,sku text not null,
    item text not null,qty integer not null,price integer not null,vendor text not null,
    state text not null,invoice text,check(owner<>boss),unique(vendor,invoice))""")
    db.execute("""create table if not exists purchase_log(
    ref text not null,state text not null,actor text not null,reason text not null,
    stamp text default(datetime('now','+3 hours')),primary key(ref,state))""")

def po_save(db,roles,u,t,f):
    def field(k):return ' '.join(f.get(k,[''])[0].split())
    op=field('op')
    row=db.execute('select * from purchase_orders where ref=?',(t,)).fetchone()
    reason=''
    if op=='pending':
        boss=roles[u][2]
        if boss not in roles or u==boss:return 'لا يوجد مراجع مستقل لهذا التكليف.'
        sku=field('sku').upper()
        item,vendor=field('item'),field('vendor')
        if not re.fullmatch('[A-Z0-9._-]{1,32}',sku) or not 1<=len(item)<=80 or not 1<=len(vendor)<=80:return 'راجع رمز الصنف واسمه والمورد.'
        if not re.fullmatch('[1-9][0-9]{0,6}',field('qty')) or not re.fullmatch('[1-9][0-9]{0,8}',field('price')):return 'أدخل كمية وسعرًا صحيحين أكبر من صفر.'
        args=(t,u,boss,sku,item,int(field('qty')),int(field('price')),vendor)
        if row:return None if row[:8]==args else 'تعارض في رقم الطلب.'
        if db.execute('select 1 from stock_moves where sku=? and item<>?',(sku,item)).fetchone():return 'الرمز مسجل لصنف آخر.'
        db.execute("insert into purchase_orders values(?,?,?,?,?,?,?,?,'pending',null)",args)
    elif not row:return 'الطلب غير متاح.'
    elif op in ('approved','rejected'):
        if u!=row[2] or roles.get(row[1],[None]*3)[2]!=u or row[1]==u:return 'المراجعة للرئيس المباشر فقط.'
        if row[8]==op:return None
        if row[8]!='pending':return 'تمت معالجة الطلب مسبقًا.'
        reason=field('reason')
        if len(reason)>180 or (op=='rejected' and not reason):return 'اذكر سبب الرفض في 180 حرفًا أو أقل.'
        db.execute('update purchase_orders set state=? where ref=?',(op,t))
    elif op=='received':
        if u!='byc11':return 'الاستلام للمخازن فقط.'
        invoice=field('invoice').upper()
        if not re.fullmatch('[A-Z0-9._/-]{1,48}',invoice):return 'راجع مرجع الفاتورة وبندها.'
        if row[8]=='received' and row[9]==invoice:return None
        if row[8]!='approved':return 'يلزم طلب موافق عليه ولم يُستلم سابقًا.'
        if db.execute('select 1 from purchase_orders where vendor=? and invoice=?',(row[7],invoice)).fetchone():return 'سبق تسجيل بند الفاتورة لهذا المورد.'
        movement=dict(op='buy',sku=row[3],item=row[4],qty=row[5],cost=row[6],party=row[7],day=datetime.now(timezone(timedelta(hours=3))).date().isoformat())
        error=stock_save(db,u,t,{k:[str(v)] for k,v in movement.items()})
        if error:return error
        db.execute("update purchase_orders set state='received',invoice=? where ref=?",(invoice,t))
        reason=invoice
    else:return 'إجراء غير متاح.'
    db.execute('insert into purchase_log(ref,state,actor,reason) values(?,?,?,?)',(t,op,u,reason))
    return None

def po_view(db,roles,u,hidden):
    boss=roles[u][2]
    esc=html.escape
    parts=['<h2>طلبات الشراء</h2><small>مراجعة تجريبية لبند واحد لكل طلب. لا إرسال للمورد ولا صرف مالي. استخدم بيانات اختبار فقط.</small>']
    if boss in roles and boss!=u:
        parts.append(f"""<details><summary>طلب جديد · المراجعة لدى {esc(roles[boss][0])}</summary>
        <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}"><input type=hidden name=action value=orders>
        <label>رمز الصنف<input name=sku dir=ltr placeholder="IT-001" maxlength=32 required></label>
        <label>اسم الصنف<input name=item maxlength=80 required></label>
        <label>المورد التجريبي<input name=vendor maxlength=80 required></label>
        <label>عدد القطع<input name=qty type=number min=1 max=9999999 required></label>
        <label>سعر الوحدة بالريال اليمني<input name=price type=number min=1 max=999999999 required></label>
        <button name=op value=pending>إرسال للمراجعة</button></form></details>""")
    else:parts.append('<p>إنشاء طلب جديد يتطلب تحديد مراجع مستقل لهذا التكليف.</p>')
    rows=db.execute("""select * from purchase_orders where owner=? or boss=? or
    (?='byc11' and state in ('approved','received')) order by state in ('received','rejected'),rowid desc""",(u,u,u))
    for ref,owner,reviewer,sku,item,qty,price,vendor,state,invoice in rows:
        if owner!=u and not (u=='byc11' and state in ('approved','received')) and roles.get(owner,[None]*3)[2]!=u:continue
        controls=''
        if u==reviewer and u!=owner and state=='pending':
            controls='<label>ملاحظة المراجعة (مطلوبة للرفض)<input name=reason maxlength=180></label><button name=op value=approved>موافقة</button> <button name=op value=rejected>رفض</button>'
        if u=='byc11' and state=='approved':
            controls='<label>رقم الفاتورة والبند<input name=invoice required dir=ltr placeholder="INV-101/1" maxlength=48></label><button name=op value=received>تأكيد استلام الكمية كاملة وإضافتها للمخزن</button>'
        log=''.join(f'<small>{stamp} · {actor} · {PO_STATE[stage]} {esc(msg)}</small>' for stage,actor,msg,stamp in db.execute('select state,actor,reason,stamp from purchase_log where ref=? order by rowid',(ref,)))
        if state=='received':log+=f'<small>المالية · {match_status(db,ref)}</small>'
        parts.append(f"""<article><b>PO-{ref[:10]} · {PO_STATE[state]}</b><p>{esc(item)} · {esc(sku)} · {esc(vendor)}</p>
        <p>{qty:,} × {price:,} = <b>{qty*price:,} ريال</b></p>{log}
        <form method=post>{hidden}<input type=hidden name=ticket value="{ref}"><input type=hidden name=action value=orders>{controls}</form></article>""")
    return ''.join(parts)

def match_init(db):
    db.execute("""create table if not exists invoice_reviews(
    ticket text primary key,ref text not null,actor text not null,invoice text not null,
    vendor text not null,sku text not null,qty integer not null,price integer not null,
    result text not null,stamp text default(datetime('now','+3 hours')))""")
    db.execute("create unique index if not exists invoice_once on invoice_reviews(ref) where result='مطابق'")

def match_save(db,u,ticket,f):
    if u!='byc12':return 'المطابقة لقسم الشؤون المالية فقط.'
    def field(k):return ' '.join(f.get(k,[''])[0].split())
    ref=field('ref')
    row=db.execute("select owner,boss,invoice,vendor,sku,qty,price from purchase_orders where ref=? and state='received'",(ref,)).fetchone()
    if not row:return 'لا يوجد استلام لهذا الطلب.'
    if set(row[:2]) & {'byc12','byc17','byc18','byc20'}:return 'تتطلب هذه المعاملة مراجعًا مستقلًا.'
    if not re.fullmatch('[1-9][0-9]{0,6}',field('qty')) or not re.fullmatch('[1-9][0-9]{0,8}',field('price')):return 'راجع الكمية والسعر.'
    values=(field('invoice').upper(),field('vendor'),field('sku').upper(),int(field('qty')),int(field('price')))
    if not all(0<len(v)<=n for v,n in zip(values,(48,80,32))):return 'راجع بيانات الفاتورة.'
    args=(ticket,ref,u,*values)
    old=db.execute('select * from invoice_reviews where ticket=?',(ticket,)).fetchone()
    if old:return None if old[:8]==args else 'تعارض في الطلب. حدّث الصفحة.'
    if db.execute("select 1 from invoice_reviews where ref=? and result='مطابق'",(ref,)).fetchone():return 'تمت المطابقة مسبقًا.'
    movement=db.execute("select party,sku,qty,cost from stock_moves where ticket=? and op='buy' and actor='byc11'",(ref,)).fetchone()
    diff=[label for label,a,b in zip(('مرجع البند','المورد','الصنف','الكمية','السعر'),row[2:],values) if a!=b]
    if movement!=row[3:]:diff.append('حركة المخزون')
    result='اختلاف في '+'، '.join(diff) if diff else 'مطابق'
    db.execute('insert into invoice_reviews(ticket,ref,actor,invoice,vendor,sku,qty,price,result) values(?,?,?,?,?,?,?,?,?)',(*args,result))

def match_status(db,ref):
    row=db.execute('select result,stamp from invoice_reviews where ref=? order by rowid desc limit 1',(ref,)).fetchone()
    return row[0]+' · '+row[1] if row else 'بانتظار المطابقة'

def match_view(db,u,hidden):
    if u not in ('byc9','byc12'):return ''
    cards=[];total=count=0
    for ref,owner,boss,item,qty,price in db.execute("select ref,owner,boss,item,qty,price from purchase_orders where state='received' order by rowid desc"):
        status=match_status(db,ref)
        if status.startswith('مطابق'):
            total+=qty*price
            count+=1
        elif set((owner,boss)) & {'byc12','byc17','byc18','byc20'}:status='بانتظار مراجع مستقل'
        elif u=='byc12':
            status+=f"""<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
            <input type=hidden name=ref value="{ref}">
            <label>رقم الفاتورة والبند<input name=invoice maxlength=48 required></label>
            <label>المورد<input name=vendor maxlength=80 required></label>
            <label>رمز الصنف<input name=sku maxlength=32 required></label>
            <label>الكمية<input type=number min=1 max=9999999 name=qty required></label>
            <label>سعر الوحدة بالريال<input type=number min=1 max=999999999 name=price required></label>
            <button name=action value=match>مطابقة البند</button></form>"""
        history=''.join(f'<small>{stamp} · {actor} · {result} · {q*p:,} ريال</small>' for stamp,actor,result,q,p in db.execute('select stamp,actor,result,qty,price from invoice_reviews where ref=? order by rowid desc',(ref,)))
        cards.append(f'<article><b>PO-{ref[:10]} · {html.escape(item)}</b><p>{status}</p><details><summary>سجل المطابقة</summary>{history}</details></article>')
    return f'<h2>مطابقة الفواتير</h2><p>بنود مطابقة {count} من {len(cards)} · إجمالي المطابق {total:,} ريال</p><small>أدخل بيانات بند الفاتورة التجريبية لمقارنتها بالطلب والاستلام. لا تُنفّذ هذه الخطوة صرفًا أو قيدًا محاسبيًا.</small>'+(''.join(cards) or '<p>لا توجد طلبات مستلمة بعد.</p>')

V_LABEL={'new':'متاح للإعداد','prepare':'بانتظار الاعتماد','reject':'معاد للتصحيح','approve':'معتمد تجريبيًا','post':'قيد تجريبي مسجل'}
V_ROLE={'prepare':'byc12','approve':'byc1','reject':'byc1','post':'byc12'}

def voucher_init(db):
    db.execute("""create table if not exists voucher_events(
        id integer primary key, ticket text unique not null, ref text not null,
        actor text not null, op text not null, amount integer not null check(amount>0),
        note text not null, stamp text default(datetime('now','+3 hours')))""")
    db.execute("create index if not exists voucher_ref on voucher_events(ref,id)")
    db.execute("""create table if not exists trial_journal(
        ref text primary key, debit_account text not null, credit_account text not null,
        amount integer not null check(amount>0), event_id integer unique not null references voucher_events(id),
        check(debit_account<>credit_account))""")

V_SOURCE="""select p.ref,p.owner,p.boss,p.vendor,p.invoice,p.qty*p.price from purchase_orders p
 join invoice_reviews r on r.ref=p.ref and r.result='مطابق' and r.actor='byc12'
 join stock_moves m on m.ticket=p.ref and m.op='buy' and m.actor='byc11'
 where p.state='received' and p.invoice=r.invoice and p.vendor=r.vendor and p.vendor=m.party
 and p.sku=r.sku and p.sku=m.sku and p.qty=r.qty and p.qty=m.qty and p.price=r.price and p.price=m.cost"""

def voucher_save(db,u,ticket,f):
    ref=f.get('ref',[''])[0]
    op=f.get('op',[''])[0]
    note=f.get('note',[''])[0].strip()
    if V_ROLE.get(op)!=u:return 'الإجراء غير متاح لهذا الحساب.'
    if len(note)>180 or (op=='reject' and not note):return 'أدخل سبب الإعادة في 180 حرفًا أو أقل.'
    src=db.execute(V_SOURCE+' and p.ref=?',(ref,)).fetchone()
    if not src:return 'لا توجد مطابقة سارية للطلب.'
    if set(src[1:3]) & {'byc1','byc12','byc17','byc18','byc20'}:return 'يلزم مراجع مستقل.'
    old=db.execute('select ref,actor,op,note from voucher_events where ticket=?',(ticket,)).fetchone()
    if old:return None if old==(ref,u,op,note) else 'تعارض رقم العملية.'
    prev=db.execute('select id,op,amount from voucher_events where ref=? order by id desc limit 1',(ref,)).fetchone() or (0,'new',src[-1])
    if f.get('revision')!=[str(prev[0])] or prev[2]!=src[-1]:return 'تغير السند. حدّث الصفحة.'
    if op not in {'new':['prepare'],'reject':['prepare'],'prepare':['approve','reject'],'approve':['post']}.get(prev[1],[]):return 'المرحلة لا تسمح بهذا الإجراء.'
    event=db.execute('insert into voucher_events(ticket,ref,actor,op,amount,note) values(?,?,?,?,?,?)',(ticket,ref,u,op,src[-1],note)).lastrowid
    if op=='post':
        db.execute('insert into trial_journal values(?,?,?,?,?)',(ref,'ذمم الموردين','الصندوق التجريبي',src[-1],event))

def voucher_view(db,u,hidden):
    cards=[];total=0
    for ref,owner,boss,vendor,invoice,amt in db.execute(V_SOURCE+' order by p.rowid desc'):
        history=db.execute('select id,op,actor,note,stamp from voucher_events where ref=? order by id',(ref,)).fetchall()
        rev,stage=history[-1][:2] if history else (0,'new')
        controls=''
        if 'byc1' in (owner,boss):controls='يلزم مراجع بديل مستقل.'
        else:
            actions={'new':[('prepare','إعداد سند')],'reject':[('prepare','إعادة تقديم')],'prepare':[('approve','اعتماد تجريبي'),('reject','إعادة للتصحيح')],'approve':[('post','تسجيل قيد تجريبي')]}.get(stage,[])
            buttons=' '.join(f'<button name=op value="{op}">{label}</button>' for op,label in actions if V_ROLE[op]==u)
            if buttons:
                controls=f"""<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
                <input type=hidden name=revision value="{rev}"><input type=hidden name=ref value="{ref}">
                <input type=hidden name=action value=vouchers><label>ملاحظة (مطلوبة عند الإعادة)<input name=note maxlength=180></label>{buttons}</form>"""
        journal=db.execute('select debit_account,credit_account,amount from trial_journal where ref=?',(ref,)).fetchone()
        if journal:
            total+=journal[2]
            controls=f'<p>مدين · {journal[0]} {journal[2]:,} ريال<br>دائن · {journal[1]} {journal[2]:,} ريال</p>'
        log=''.join(f'<small>{stamp} · {actor} · {V_LABEL[op]} · {html.escape(note)}</small>' for _,op,actor,note,stamp in history)
        cards.append(f'<article><b>PV-{ref[:10]} · {V_LABEL[stage]}</b><p>{html.escape(vendor)} · {html.escape(invoice)} · {amt:,} ريال</p><small>PO-{ref[:10]}</small>{log}{controls}</article>')
    return f'<h2>سندات الصرف</h2><p>محاكاة تسوية ذمة مورد قائمة. لا دفع فعلي ولا ترحيل إلى دفاتر الكلية.</p><b>مجموع القيود التجريبية {total:,} ريال لكل جانب</b>'+(''.join(cards) or '<p>لا توجد بنود مطابقة بعد.</p>')

def fees_init(db):
    db.execute("""create table if not exists tuition_demo(
        student text,yr integer,gross integer,grant_pct integer,net integer,parts integer,
        ticket text unique,actor text,stamp text default(datetime('now','+3 hours')),
        primary key(student,yr))""")
    db.execute("""create table if not exists receipts_demo(
        id integer primary key,ticket text unique,source text unique,student text,yr integer,
        amount integer check(amount>0),actor text,stamp text default(datetime('now','+3 hours')),
        foreign key(student,yr) references tuition_demo(student,yr))""")
    db.execute("create index if not exists receipt_student on receipts_demo(student,yr)")

def fees_save(db,u,t,f):
    if u!='byc12':return 'التسجيل للشؤون المالية فقط.'
    def field(k):return f.get(k,[''])[0].strip().upper()
    student,yr=field('student'),field('yr')
    if not re.fullmatch('ST-[0-9]{3,8}',student) or not re.fullmatch('20[0-9]{2}',yr):return 'أدخل رمزًا تجريبيًا وسنة صحيحة.'
    yr=int(yr)
    if field('op')=='PLAN':
        gross,pct,parts=field('gross'),field('pct'),field('parts')
        if not re.fullmatch('[1-9][0-9]{0,8}',gross) or not re.fullmatch('[0-9]{1,2}|100',pct) or parts not in ('1','6','8'):return 'راجع الرسوم والمنحة والأقساط.'
        gross,pct,parts=map(int,(gross,pct,parts))
        file=db.execute('select program from adm_trial where student=? and yr=?',(student,yr)).fetchone()
        if file and gross!=ADM_PROGRAMS[file[0]][1]:return 'الرسم لا يطابق التخصص.'
        net=(gross*(100-pct)+50)//100
        if pct<100 and net<parts:return 'الصافي أقل من عدد الأقساط.'
        args=(student,yr,gross,pct,net,parts,t,u)
        row=db.execute('select * from tuition_demo where ticket=? or (student=? and yr=?)',(t,student,yr)).fetchone()
        if row:return None if row[:8]==args else 'توجد خطة سابقة. لا يمكن استبدالها.'
        db.execute("insert into tuition_demo(student,yr,gross,grant_pct,net,parts,ticket,actor) values(?,?,?,?,?,?,?,?)",args)
    elif field('op')=='PAY':
        source,amount=field('source'),field('amount')
        if not re.fullmatch('[A-Z0-9/-]{1,36}',source) or not re.fullmatch('[1-9][0-9]{0,8}',amount):return 'راجع مرجع الدفعة والمبلغ.'
        if db.execute('select 1 from adm_registration where receipt=?',(source,)).fetchone():return 'مرجع مستخدم للتسجيل.'
        amount=int(amount)
        args=(t,source,student,yr,amount,u)
        old=db.execute('select ticket,source,student,yr,amount,actor from receipts_demo where ticket=? or source=?',(t,source)).fetchall()
        if old:return None if old==[args] else 'مرجع الدفعة مستخدم. راجع السند السابق.'
        plan=db.execute('select net from tuition_demo where student=? and yr=?',(student,yr)).fetchone()
        if not plan:return 'لم تُسجّل خطة لهذا العام.'
        paid=db.execute('select coalesce(sum(amount),0) from receipts_demo where student=? and yr=?',(student,yr)).fetchone()[0]
        if paid+amount>plan[0]:return 'المبلغ يتجاوز الرصيد المتبقي.'
        db.execute('insert into receipts_demo(ticket,source,student,yr,amount,actor) values(?,?,?,?,?,?)',args)
    else:return 'عملية غير صالحة.'

def fees_view(db,u,hidden):
    if u not in ('byc1','byc9','byc12'):return ''
    today=datetime.now(timezone(timedelta(hours=3))).date().isoformat()
    def fields(op):
        return f'<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}"><input type=hidden name=op value="{op}">'
    rows=db.execute("""select p.student,p.yr,p.gross,p.grant_pct,p.net,p.parts,coalesce(sum(r.amount),0)
        from tuition_demo p left join receipts_demo r on p.student=r.student and p.yr=r.yr
        group by p.student,p.yr order by p.yr desc,p.student""").fetchall()
    cards=[]
    for st,yr,gross,pct,net,n,paid in rows:
        if u=='byc1':continue
        q,extra=divmod(net,n)
        left=paid;lines=[]
        for i in range(n):
            due=q+int(i<extra)
            allocated=min(left,due);left-=allocated
            lines.append(f'<small>القسط {i+1} · المستحق {due:,} · المسدد {allocated:,} · الباقي {due-allocated:,}</small>')
        pay=''
        if paid<net and u=='byc12':
            pay=fields('pay')+f"""<input type=hidden name=student value="{st}"><input type=hidden name=yr value="{yr}">
            <label>مرجع دفعة فريد<input name=source required maxlength=36 dir=ltr placeholder="TEST-001"></label>
            <label>المبلغ بالريال<input type=number min=1 max={net-paid} name=amount required></label>
            <button name=action value=fees>إصدار سند قبض تجريبي</button></form>"""
        cards.append(f"""<article><b>{st} · {yr}/{yr+1}</b><p>الرسوم {gross:,} · المنحة {pct}% · الصافي {net:,}</p>
            <p>المسدد {paid:,} · المتبقي {net-paid:,}</p><details><summary>الأقساط والتحصيل</summary>{''.join(lines) if net else 'منحة كاملة'}{pay}</details></article>""")
    create=''
    if u=='byc12':
        create='<details><summary>خطة رسوم جديدة</summary>'+fields('plan')+"""<label>رمز طالب تجريبي<input name=student placeholder="ST-001" required dir=ltr></label>
        <label>سنة بداية العام الدراسي<input name=yr type=number min=2000 max=2099 required></label>
        <label>الرسوم الدراسية قبل المنحة بالريال<input name=gross type=number min=1 max=999999999 required></label>
        <label>نسبة المنحة %<input name=pct type=number min=0 max=100 required></label>
        <label>عدد الدفعات<select name=parts><option>6</option><option>8</option><option>1</option></select></label>
        <button name=action value=fees>حفظ خطة الرسوم</button></form></details>"""
    cash=db.execute("""select stamp,'RC-'||printf('%06d',id),amount,student||' · '||yr||' · '||source,actor from receipts_demo
        union all select stamp,'REG-'||receipt,amount,student||' · تسجيل',actor from adm_registration
        union all select e.stamp,'PV-'||substr(j.ref,1,10),-j.amount,'تسوية مورد',e.actor from trial_journal j join voucher_events e on j.event_id=e.id
        order by 1 desc,2 desc""").fetchall()
    opening=sum(v for stamp,ref,v,desc,actor in cash if stamp[:10]<today)
    incoming=sum(v for stamp,ref,v,desc,actor in cash if stamp[:10]==today and v>0)
    outgoing=-sum(v for stamp,ref,v,desc,actor in cash if stamp[:10]==today and v<0)
    balance=opening+incoming-outgoing
    history=''.join(f'<article><b>{ref} · {v:+,} ريال</b><small>{stamp} · {actor} · {html.escape(desc)}</small></article>' for stamp,ref,v,desc,actor in cash[:100]) if u!='byc1' else ''
    return f"""<h2>الرسوم والصندوق</h2><small>محاكاة بالريال اليمني · لا تستخدم أسماء أو أرقامًا حقيقية. لا تحصيل أو دفع فعلي.</small>
    <h3>حركة اليوم · {today} بتوقيت اليمن</h3><p>رصيد سابق {opening:,} · قبض {incoming:,} · صرف {outgoing:,}</p>
    <b>صافي الحركة التراكمي من رصيد ابتدائي صفر · {balance:,}</b>
    <p>الخطط {len(rows)} · المتبقي على الطلاب {sum(r[4]-r[6] for r in rows):,}</p>
    <small>تقريب الصافي لأقرب ريال، وتوزيع السداد على الأقساط بالترتيب.</small>{create}{''.join(cards)}
    {('<h3>آخر 100 حركة</h3>'+history) if history else ''}"""

ADM_PROGRAMS={'BYC-SP-01': ('الرعاية التنفسية', 627000), 'BYC-SP-02': ('الصيدلة', 577500), 'BYC-SP-03': ('التمريض', 577500), 'BYC-SP-04': ('القبالة والتوليد', 577500), 'BYC-SP-05': ('هندسة تكنولوجيا الطاقة المتجددة', 627000), 'BYC-SP-06': ('هندسة الميكاترونكس', 627000), 'BYC-SP-07': ('تقنية المعلومات', 627000), 'BYC-SP-08': ('الجرافيكس والملتيميديا', 627000), 'BYC-SP-09': ('الأمن السيبراني', 627000), 'BYC-SP-10': ('هندسة المركبات الكهربائية والهجينة', 627000), 'BYC-SP-11': ('نظم المعلومات المحاسبية', 462000), 'BYC-SP-12': ('إدارة الأعمال الدولية', 462000)}
ADM_ROLES=('byc33','byc10','byc32','byc12')
ADM_DOCS={'original':'أصل المؤهل','copy':'صورة المؤهل','identity':'الهوية','grant':'مستند المنحة وسببها','transfer':'وثيقة التحويل أو المعادلة'}
ADM_PATHS={'first':'مستجد','transfer':'تحويل','bridge':'تكميلي'}
def adm_init(db):
    db.execute("""create table if not exists adm_trial(
        student text,yr integer,program text,track text,level integer,docs text,photos integer,
        rev integer default 1,stage text default 'open',primary key(student,yr))""")
    db.execute("""create table if not exists adm_log(
        ticket text primary key,student text,yr integer,actor text,op text,stamp text default(datetime('now','+3 hours')))""")
    db.execute("""create table if not exists adm_registration(
        student text,yr integer,receipt text unique,amount integer,actor text,stamp text default(datetime('now','+3 hours')),
        primary key(student,yr))""")

def adm_status(db,row):
    st,y,p,track,level,docs,photos,rev,stage=row
    docs=docs or ''
    plan=db.execute('select gross,grant_pct,net from tuition_demo where student=? and yr=?',(st,y)).fetchone()
    missing=[label for k,label in ADM_DOCS.items() if (k not in ('grant','transfer') or (k=='grant' and plan and plan[1]) or (k=='transfer' and track!='first')) and k not in docs.split(',')]
    if photos<8:missing.append('الصور '+str(photos)+'/8')
    if not plan:missing.append('خطة الرسوم')
    elif plan[0]!=ADM_PROGRAMS[p][1]:missing.append('اختلاف الرسم السنوي')
    if not db.execute('select 1 from adm_registration where student=? and yr=?',(st,y)).fetchone():missing.append('رسوم التسجيل')
    return missing,plan

def adm_save(db,u,t,f,from_lead=False):
    def val(k):return f.get(k,[''])[0].strip()
    st,y,op=val('student').upper(),val('yr'),val('op')
    if u not in ADM_ROLES or not re.fullmatch('ST-[0-9]{3,8}',st) or not re.fullmatch('20[0-9]{2}',y):return 'راجع الرمز والسنة.'
    y=int(y)
    if db.execute('select 1 from adm_log where ticket=?',(t,)).fetchone():return 'سبق تنفيذ هذه العملية.'
    row=db.execute('select * from adm_trial where student=? and yr=?',(st,y)).fetchone()
    if op=='create' and u=='byc33':
        if row:return 'الملف موجود لهذا العام.'
        if not from_lead and db.execute("select 1 from lead_trial where student=? and yr=? and status in ('open','sent')",(st,y)).fetchone():return 'يوجد استفسار نشط. تابع الإحالة من شاشة الاستفسارات.' 
        p,track,l=val('program'),val('track'),val('level')
        if p not in ADM_PROGRAMS or track not in ADM_PATHS or l not in ('1','2','3','4') or (track=='first' and l!='1') or (track=='bridge' and l!='4'):return 'راجع التخصص والمسار والمستوى.'
        plan=db.execute('select gross from tuition_demo where student=? and yr=?',(st,y)).fetchone()
        if plan and plan[0]!=ADM_PROGRAMS[p][1]:return 'توجد خطة مالية مختلفة. يلزم التحقق قبل الربط.'
        db.execute("insert into adm_trial(student,yr,program,track,level,docs,photos) values(?,?,?,?,?,'',0)",(st,y,p,track,int(l)))
    elif not row or str(row[7])!=val('rev'):return 'حدّث الصفحة لمراجعة آخر تعديل.'
    elif op=='docs' and u=='byc33' and row[8]=='open':
        if not re.fullmatch('[0-9]{1,2}',val('photos')):return 'راجع عدد الصور.'
        docs=','.join(k for k in ADM_DOCS if val(k)=='1')
        db.execute('update adm_trial set docs=?,photos=?,rev=rev+1 where student=? and yr=?',(docs,int(val('photos')),st,y))
    elif op=='register' and u=='byc12' and row[8]=='open':
        receipt=val('receipt').upper()
        if not re.fullmatch('[A-Z0-9/-]{1,36}',receipt):return 'مرجع سند غير صالح.'
        if db.execute('select 1 from receipts_demo where source=?',(receipt,)).fetchone():return 'السند مستخدم للأقساط.'
        cur=db.execute('insert or ignore into adm_registration(student,yr,receipt,amount,actor) values(?,?,?,35000,?)',(st,y,receipt,u))
        if not cur.rowcount:return 'التسجيل مسدد أو المرجع مستخدم.'
        db.execute('update adm_trial set rev=rev+1 where student=? and yr=?',(st,y))
    elif op=='approve' and u=='byc10' and row[8]=='open':
        if adm_status(db,row)[0]:return 'لم تكتمل شروط المراجعة.'
        db.execute("update adm_trial set stage='approved',rev=rev+1 where student=? and yr=?",(st,y))
    elif op=='card' and u=='byc32' and row[8]=='approved':
        db.execute("update adm_trial set stage='card',rev=rev+1 where student=? and yr=?",(st,y))
    else:return 'الإجراء غير متاح لهذا التكليف أو المرحلة.'
    db.execute('insert into adm_log(ticket,student,yr,actor,op) values(?,?,?,?,?)',(t,st,y,u,op))

def adm_view(db,u,hidden):
    def start():
        return f'<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}"><input type=hidden name=action value=admission>'
    def choices(data):return ''.join(f'<option value="{k}">{html.escape(label)}</option>' for k,label in data.items())
    out=['<h2>القبول والتسجيل</h2><small>محاكاة برموز افتراضية فقط · لا تدخل بيانات أشخاص حقيقيين</small>']
    if u=='byc33':
        out.append(start()+f"""<label>رمز الطالب<input name=student placeholder="ST-101" required></label>
        <label>بداية العام الدراسي<input name=yr type=number min=2000 max=2099 required></label>
        <label>التخصص<select name=program>{choices({k:v[0] for k,v in ADM_PROGRAMS.items()})}</select></label>
        <label>المسار<select name=track>{choices(ADM_PATHS)}</select></label>
        <label>المستوى<input name=level type=number min=1 max=4 value=1 required></label>
        <button name=op value=create>فتح ملف</button></form>""")
    labels={'create':'فتح الملف','docs':'مراجعة الوثائق','approve':'اعتماد تجريبي','register':'سداد التسجيل','card':'تسليم البطاقة'}
    for row in db.execute('select * from adm_trial order by rowid desc'):
        st,y,p,tr,l,docs,photos,rev,state=row
        docs=docs or ''
        missing,plan=adm_status(db,row)
        status='تم تسليم البطاقة' if state=='card' else 'معتمد تجريبيًا' if state=='approved' else 'ينقص الملف · '+'، '.join(missing) if missing else 'جاهز للمراجعة'
        out.append(f'<article><b>{st} · {y}/{y+1} · {ADM_PROGRAMS[p][0]}</b><p>{ADM_PATHS[tr]} · مستوى {l} · {status}</p>')
        base=start()+f'<input type=hidden name=student value="{st}"><input type=hidden name=yr value="{y}"><input type=hidden name=rev value="{rev}">'
        if u=='byc33' and state in ('approved','card'):
            out.append(f'<a href="/staff?admit={st}-{y}" download>تنزيل بيانات الاستمارة للتعبئة المحلية</a>')
        if u=='byc33' and state=='open':
            checks=''.join(f'<label style="display:block"><input style="width:auto" type=checkbox name={k} value=1 {"checked" if k in docs.split(",") else ""}> {v}</label>' for k,v in ADM_DOCS.items())
            out.append(base+checks+f'<label>الصور المستلمة<input type=number name=photos value="{photos}" min=0 max=99 required></label><button name=op value=docs>حفظ الوثائق</button></form>')
        if u=='byc12':
            out.append(f'<p>الرسم السنوي المرجعي {ADM_PROGRAMS[p][1]:,} ريال</p>')
            if not plan:
                out.append(f"""<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}"><input type=hidden name=student value="{st}"><input type=hidden name=yr value="{y}"><input type=hidden name=gross value="{ADM_PROGRAMS[p][1]}"><input type=hidden name=op value=plan>
                <label>المنحة %<input type=number min=0 max=100 required name=pct></label><label>الدفعات<select name=parts><option>6</option><option>8</option><option>1</option></select></label><button name=action value=fees>إنشاء الخطة المالية</button></form>""")
            else:out.append(f'<p>المنحة {plan[1]}% · الصافي {plan[2]:,} ريال</p><a href="#fees">متابعة الأقساط</a>')
            if 'رسوم التسجيل' in missing:out.append(base+'<label>مرجع سند التسجيل التجريبي<input required name=receipt maxlength=36></label><button name=op value=register>تسجيل قبض 35,000 ريال</button></form>')
        if u=='byc10' and not missing and state=='open':out.append(base+'<button name=op value=approve>اعتماد تجريبي</button></form>')
        if u=='byc32' and state=='approved':out.append(base+'<button name=op value=card>تأكيد تسليم البطاقة التجريبية</button></form>')
        out.extend(f'<small>{stamp} · {actor} · {labels[op]}</small>' for stamp,actor,op in db.execute('select stamp,actor,op from adm_log where student=? and yr=? order by rowid',(st,y)))
        out.append('</article>')
    return ''.join(out)

LEAD_SOURCES=['إعلان', 'رسائل', 'اتصال', 'منحة', 'منحة عبر اتصال', 'عروض', 'أيام مفتوحة', 'كوبونات', 'مسابقة', 'صديق', 'زميل', 'دكتور', 'جهة متعاقدة', 'موظف', 'طالب', 'موقع / بحث', 'أخرى', 'اتصالات', 'SMS', 'جهة', 'صديق / قريب', 'فعالية', 'من نفسه']
CONTACT_METHODS=['اتصال هاتفي', 'رسائل SMS', 'واتساب', 'زيارة مباشرة', 'عبر الإنترنت', 'غير محدد']
LEAD_STATUS={'open':'قيد المتابعة','sent':'محال للقبول','won':'فُتح ملف القبول','closed':'مغلق'}
def lead_init(db):
    db.execute("""create table if not exists lead_trial(
        student text,yr integer,program text,track text,level integer,source text,
        due text,status text,rev integer,primary key(student,yr))""")
    db.execute("""create table if not exists lead_activity(
        ticket text primary key, student text,yr integer,actor text,op text,method text,
        stamp text default(datetime('now','+3 hours')))""")

def lead_save(db,u,t,f):
    def field(k):return f.get(k,[''])[0].strip()
    st,y,op=field('student').upper(),field('yr'),field('op')
    if u not in ('byc4','byc33') or not re.fullmatch('ST-[0-9]{3,8}',st) or not re.fullmatch('20[0-9]{2}',y):return 'راجع رمز الطالب والسنة.'
    y=int(y)
    if db.execute('select 1 from lead_activity where ticket=?',(t,)).fetchone():return 'سبق حفظ الإجراء.'
    row=db.execute('select * from lead_trial where student=? and yr=?',(st,y)).fetchone()
    due=field('due')
    method=field('method')
    if op in ('open','follow'):
        if method not in CONTACT_METHODS:return 'راجع وسيلة التواصل.'
        try:
            if date.fromisoformat(due).isoformat()!=due:return 'تاريخ غير صالح.'
        except ValueError:return 'اختر موعد المتابعة.'
    else:method=''
    if op=='open' and u=='byc4':
        if row or db.execute('select 1 from adm_trial where student=? and yr=?',(st,y)).fetchone():return 'يوجد استفسار أو ملف لهذا الرمز والسنة.'
        p,tr,l,src=map(field,('program','track','level','source'))
        if p not in ADM_PROGRAMS or src not in LEAD_SOURCES or tr not in ADM_PATHS or l not in ('1','2','3','4') or (tr=='first' and l!='1') or (tr=='bridge' and l!='4'):return 'راجع بيانات التخصص والمسار والمستوى.'
        db.execute("insert into lead_trial values(?,?,?,?,?,?,?,'open',1)",(st,y,p,tr,l,src,due))
    else:
        if not row or field('rev')!=str(row[8]):return 'حدّث الصفحة. تغير سجل المتابعة.'
        if u=='byc4' and row[7]=='open' and op in ('follow','sent','closed'):
            status='open' if op=='follow' else op
        elif u=='byc33' and row[7]=='sent' and op in ('return','won'):
            status='open' if op=='return' else 'won'
            if op=='won':
                fields=dict(student=st,yr=str(y),op='create',program=row[2],track=row[3],level=str(row[4]))
                err=adm_save(db,u,t,{k:[v] for k,v in fields.items()},True)
                if err:return err
        else:return 'هذه الخطوة غير متاحة لهذا الحساب أو الحالة.'
        db.execute('update lead_trial set status=?,due=?,rev=rev+1 where student=? and yr=?',(status,due if op=='follow' else row[6],st,y))
    db.execute('insert into lead_activity(ticket,student,yr,actor,op,method) values(?,?,?,?,?,?)',(t,st,y,u,op,method))

def lead_view(db,u,hidden):
    def form():return f'<form method=post>{hidden}<input type=hidden name=action value=leads><input type=hidden name=ticket value="{secrets.token_hex(16)}">'
    def opts(values):return ''.join(f'<option value="{html.escape(k)}">{html.escape(v)}</option>' for k,v in values.items())
    today=datetime.now(timezone(timedelta(hours=3))).date().isoformat()
    def follow(d):return f'<label>وسيلة التواصل<select name=method>{opts({i:i for i in CONTACT_METHODS})}</select></label><label>موعد المتابعة<input type=date name=due required value="{d}"></label>'
    rows=db.execute("select * from lead_trial where ?='byc4' or status in ('sent','won') order by status in ('closed','won'),due,student",(u,)).fetchall()
    counts=[sum(r[7]==k for r in rows) for k in ('open','sent','won')]
    stale=sum(r[7]=='open' and r[6]<today for r in rows)
    out=['<h2>الاستفسارات والإحالات</h2><small>للتجربة برمز افتراضي ثابت. لا تُدخل بيانات حقيقية. المتابعة داخل مدار فقط.</small>',
         f'<p>محال للقبول {counts[1]} · ملفات مفتوحة بالإحالة {counts[2]}</p>']
    if u=='byc4':
        out.append(f'<p>قيد المتابعة {counts[0]} · منها متأخرة {stale}</p><details><summary>استفسار جديد</summary>'+form()+f"""
        <label>رمز المتقدم<input required name=student placeholder="ST-101" dir=ltr maxlength=11></label>
        <label>بداية العام الدراسي<input name=yr required type=number min=2000 max=2099></label>
        <label>مصدر الاستفسار<select name=source>{opts({i:i for i in LEAD_SOURCES})}</select></label>
        <label>التخصص<select name=program>{opts({k:v[0] for k,v in ADM_PROGRAMS.items()})}</select></label>
        <label>المسار<select name=track>{opts(ADM_PATHS)}</select></label>
        <label>المستوى<input name=level type=number min=1 max=4 value=1 required></label>
        {follow(today)}<button name=op value=open>حفظ الاستفسار</button></form></details>""")
    labels=dict(LEAD_STATUS,follow='تواصل',**{'return':'إعادة للتسويق'})
    for st,y,p,tr,l,src,due,status,rev in rows:
        base=form()+f'<input type=hidden name=student value="{st}"><input type=hidden name=yr value={y}><input type=hidden name=rev value={rev}>'
        out.append(f'<article><b>{st} · {ADM_PROGRAMS[p][0]} · {LEAD_STATUS[status]}</b><small>{y}/{y+1} · {ADM_PATHS[tr]} · مستوى {l} · {html.escape(src)}</small>')
        if status=='open' and u=='byc4':
            tag='متأخر' if due<today else 'اليوم' if due==today else 'قادم'
            out.append(f'<p>موعد المتابعة {due} · {tag}</p><details><summary>تسجيل تواصل جديد</summary>'+base+follow(due)+'<button name=op value=follow>حفظ الموعد</button></form></details>'+base+'<button name=op value=sent>إحالة للقبول</button> <button name=op value=closed>إغلاق</button></form>')
        if u=='byc33' and status=='sent':
            out.append(base+'<button name=op value=won>فتح ملف بنفس البيانات</button> <button name=op value=return>إعادة للتسويق</button></form>')
        if u=='byc33' and status=='won':out.append('<a href="#admission">متابعة وثائق القبول</a>')
        out.append('<details><summary>سجل المتابعة</summary>')
        for actor,op,method,stamp in db.execute('select actor,op,method,stamp from lead_activity where student=? and yr=? order by rowid desc',(st,y)):
            out.append(f'<small>{stamp} · {actor} · {labels[op]} {html.escape(method)}</small>')
        out.append('</details></article>')
    return ''.join(out)

STUDY_ROLES={'byc22','byc34','byc33'}
def study_init(db):
    for ddl in [
        "study_course(id integer primary key,yr integer,program text,lvl integer,term integer,code text,title text,credits integer,teacher text,unique(yr,program,lvl,term,code))",
        "study_roster(course integer,student text,primary key(course,student))",
        "study_class(id integer primary key,course integer,day text,start integer,finish integer,room text)",
        "study_mark(lesson integer,student text,status text,primary key(lesson,student))",
        "study_score(course integer,student text,score integer check(score between 0 and 100),primary key(course,student))",
        "study_log(ticket text primary key,actor text,op text,course integer,student text,lesson integer,stamp text default(datetime('now','+3 hours')))"]:
        db.execute('create table if not exists '+ddl)

def study_save(db,u,t,f):
    def field(k):return f.get(k,[''])[0].strip()
    def num(k):
        v=field(k)
        return int(v) if re.fullmatch('[0-9]{1,10}',v) else -1
    op=field('op')
    if {'course':'byc22','class':'byc22','exam':'byc22','enroll':'byc33','mark':'byc22','score':'byc34'}.get(op)!=u:return 'الإجراء خارج نطاق حسابك.'
    if db.execute('select 1 from study_log where ticket=?',(t,)).fetchone():return 'تم حفظ الطلب مسبقًا.'
    cid=num('course')
    st=field('student').upper() if op in ('enroll','mark','score') else ''
    lesson=None
    if op!='course':
        course=db.execute('select yr,program,lvl,term,teacher from study_course where id=?',(cid,)).fetchone()
        if not course:return 'المقرر غير موجود.'
        yr,p,l,term,teacher=course
        test=db.execute("select e.stage,x.day,x.finish from exam_trial e join study_class x on x.id=e.lesson where e.course=?",(cid,)).fetchone()
        if op=='score' and hub.hub_grades.has_plan(db,cid):return 'أدخل درجات بنود هذا المقرر من نظام معلومات الطلبة.'
        if test and op=='exam':return 'سبق تحديد الاختبار.'
        if test and op in ('score','enroll') and test[0] in ('submit','approve'):return 'كشف النتائج مغلق.'
        if test and op=='score':
            now=datetime.now(timezone(timedelta(hours=3)))
            if test[1:]>(now.date().isoformat(),now.hour*60+now.minute):return 'انتظر انتهاء الاختبار.'
    try:
        if op=='course':
            yr,p,l,term,credits=num('yr'),field('program'),num('level'),num('term'),num('credits')
            teacher,code,title=field('teacher').upper(),field('code').upper(),field('title')
            if not (2000<=yr<=2099 and p in ADM_PROGRAMS and 1<=l<=4 and term in (1,2) and 1<=credits<=12 and re.fullmatch('LE-[0-9]{3,8}',teacher) and re.fullmatch('[A-Z0-9_-]{1,20}',code) and 1<=len(title)<=90):return 'راجع بيانات المقرر ورمز المحاضر.'
            cid=db.execute('insert into study_course(yr,program,lvl,term,code,title,credits,teacher) values(?,?,?,?,?,?,?,?)',(yr,p,l,term,code,title,credits,teacher)).lastrowid
        elif op=='enroll':
            if not db.execute("select 1 from adm_trial where student=? and yr=? and program=? and level=? and stage in ('approved','card')",(st,yr,p,l)).fetchone():return 'يلزم ملف معتمد مطابق للسنة والتخصص والمستوى.'
            db.execute('insert into study_roster values(?,?)',(cid,st))
        elif op in ('class','exam'):
            day,room=field('day'),field('room').upper()
            try:
                if date.fromisoformat(day).isoformat()!=day or int(day[:4]) not in (yr,yr+1):return 'التاريخ خارج العام الدراسي.'
            except ValueError:return 'تاريخ غير صالح.'
            def mins(k):
                s=field(k)
                return int(s[:2])*60+int(s[3:]) if re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',s) else -1
            a,b=mins('start'),mins('finish')
            if not 0<=a<b or not re.fullmatch('[A-Z0-9_-]{1,20}',room):return 'راجع الوقت ورمز القاعة.'
            if db.execute("""select 1 from study_class x join study_course c on c.id=x.course
                where day=? and start<? and finish>? and (room=? or teacher=? or (program=? and lvl=? and yr=?))""",(day,b,a,room,teacher,p,l,yr)).fetchone():return 'تعارض القاعة أو المحاضر أو دفعة الطلاب.'
            lesson=db.execute('insert into study_class(course,day,start,finish,room) values(?,?,?,?,?)',(cid,day,a,b,room)).lastrowid
            if op=='exam':db.execute('insert into exam_trial(course,lesson) values(?,?)',(cid,lesson))
        else:
            if not db.execute('select 1 from study_roster where course=? and student=?',(cid,st)).fetchone():return 'الطالب غير مسجل في المقرر.'
            if op=='mark':
                lesson=num('lesson')
                row=db.execute('select day,start from study_class where id=? and course=? and id not in (select lesson from exam_trial)',(lesson,cid)).fetchone()
                now=datetime.now(timezone(timedelta(hours=3)))
                if not row or row>(now.date().isoformat(),now.hour*60+now.minute):return 'المحاضرة غير موجودة أو لم تبدأ.'
                if field('status') not in ('حاضر','غائب','بعذر'):return 'حدد الحالة.'
                db.execute('insert into study_mark values(?,?,?)',(lesson,st,field('status')))
            else:
                if not 0<=num('score')<=100:return 'الدرجة من صفر إلى مئة.'
                db.execute('insert into study_score values(?,?,?)',(cid,st,num('score')))
        db.execute('insert into study_log(ticket,actor,op,course,student,lesson) values(?,?,?,?,?,?)',(t,u,op,cid,st,lesson))
    except sqlite3.IntegrityError:return 'يوجد سجل سابق. لم تُستبدل البيانات.'
    return None

def study_view(db,u,hidden):
    def form(op,cid=0):
        return f'<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}"><input type=hidden name=action value=study><input type=hidden name=op value={op}><input type=hidden name=course value={cid}>'
    def opts(items):return ''.join(f'<option value="{k}">{html.escape(v)}</option>' for k,v in items)
    def time_label(m):return f'{m//60:02d}:{m%60:02d}'
    out=['<h2>الملف الأكاديمي</h2><small>بيانات اختبار فقط · تسجيل الحضور مستقل عن دخول بوابة الكلية · تظهر للطالب النتائج المعتمدة فقط</small>']
    if u=='byc22':
        out.append('<details><summary>إضافة مقرر للخطة</summary>'+form('course')+f"""
        <label>بداية العام الدراسي<input required name=yr type=number min=2000 max=2099></label>
        <label>التخصص<select name=program>{opts((k,v[0]) for k,v in ADM_PROGRAMS.items())}</select></label>
        <label>المستوى<input name=level type=number min=1 max=4 required></label>
        <label>الفصل<select name=term><option>1</option><option>2</option></select></label>
        <label>رمز المقرر<input name=code required placeholder="IT-101"></label>
        <label>اسم المقرر<input name=title maxlength=90 required></label>
        <label>الساعات المعتمدة<input type=number name=credits min=1 max=12 required></label>
        <label>رمز المحاضر · استخدم رمزًا مستقلًا لكل تكليف منفصل<input name=teacher placeholder="LE-001" required></label>
        <button>حفظ المقرر</button></form></details>""")
    courses=db.execute('select * from study_course order by yr desc,program,lvl,term,code').fetchall()
    if not courses:out.append('<p>لا توجد مقررات. تبدأ الخطة من حساب الشؤون الأكاديمية.</p>')
    for cid,yr,p,l,term,code,title,credits,teacher in courses:
        students=[r[0] for r in db.execute('select student from study_roster where course=? order by student',(cid,))]
        out.append(f'<article><b>{code} · {html.escape(title)}</b><small>{ADM_PROGRAMS[p][0]} · {yr}/{yr+1} · المستوى {l} · الفصل {term} · {credits} ساعات · {teacher}</small><p>المسجلون {len(students)}</p>')
        if u=='byc33':
            eligible=db.execute("""select student,student from adm_trial where yr=? and program=? and level=? and stage in ('approved','card')
            and student not in (select student from study_roster where course=?) order by student""",(yr,p,l,cid)).fetchall()
            out.append(form('enroll',cid)+f'<label>الملفات المطابقة<select name=student>{opts(eligible)}</select></label><button>تسجيل الطالب</button></form>' if eligible else 'لا توجد ملفات إضافية مطابقة.')
            out.append('<p>'+ ' · '.join(students)+'</p>')
        if u=='byc22':
            out.append('<details><summary>جدولة محاضرة</summary>'+form('class',cid)+"""<label>اليوم<input name=day type=date required></label><label>من<input name=start type=time required></label><label>إلى<input name=finish type=time required></label><label>رمز القاعة<input name=room required placeholder="A-01"></label><button>حفظ الموعد</button></form></details>""")
            for lid,day,a,b,room in db.execute('select id,day,start,finish,room from study_class where course=? and id not in (select lesson from exam_trial) order by day,start',(cid,)):
                marked=dict(db.execute('select student,status from study_mark where lesson=?',(lid,)))
                pending=[s for s in students if s not in marked]
                out.append(f'<details><summary>{day} · {time_label(a)} – {time_label(b)} · {room} · رُصد {len(marked)}/{len(students)}</summary>')
                if pending:out.append(form('mark',cid)+f'<input type=hidden name=lesson value={lid}><label>الطالب<select name=student>{opts((s,s) for s in pending)}</select></label><label>الحالة<select name=status required><option value="">اختر</option><option>حاضر</option><option>غائب</option><option>بعذر</option></select></label><button>حفظ الحضور</button></form>')
                out.append(''.join(f'<small>{s} · {v}</small>' for s,v in marked.items())+'</details>')
        if u=='byc34':
            scores=dict(db.execute('select student,score from study_score where course=?',(cid,)))
            pending=[s for s in students if s not in scores]
            period=hub.current(db)[0]
            if period and (yr,term)<=period:
                mode='current' if (yr,term)==period else 'past'
                out.append(f'<a href="/staff/services?view={mode}&amp;course={cid}">توزيع الدرجات ورصد البنود</a>')
            if pending and not hub.hub_grades.has_plan(db,cid):out.append(form('score',cid)+f'<label>الطالب<select name=student>{opts((s,s) for s in pending)}</select></label><label>الدرجة التجريبية<input name=score type=number min=0 max=100 required></label><button>رصد الدرجة</button></form>')
            out.append(''.join(f'<small>{s} · {v}/100</small>' for s,v in scores.items()))
        out.append('</article>')
    if u=='byc34':
        out.append('<h3>المتوسط الفصلي الموزون بالساعات</h3>')
        for st,y,term,n,done,weighted,credits in db.execute("""select r.student,c.yr,c.term,count(*),count(g.score),sum(g.score*c.credits),sum(c.credits)
          from study_roster r join study_course c on c.id=r.course left join study_score g on g.course=c.id and g.student=r.student group by r.student,c.yr,c.term"""):
            value=f'{weighted/credits:.2f}%' if n==done else f'غير مكتمل · {done}/{n}'
            out.append(f'<article>{st} · {y} · الفصل {term} · {value}</article>')
    return ''.join(out)

EXAM_LABEL={'draft':'قيد الرصد','submit':'بانتظار العمادة','return':'معاد للتصحيح','correct':'تصحيح درجة','approve':'معتمد تجريبيًا'}
def exam_init(db):
    db.execute("create table if not exists exam_trial(course integer primary key,lesson integer unique not null,stage text default 'draft',rev integer default 1)")
    db.execute("""create table if not exists exam_review(ticket text primary key,course integer,actor text,op text,note text,student text,old_score integer,new_score integer,stamp text default(datetime('now','+3 hours')))""")

def exam_save(db,u,t,f):
    def field(k):return f.get(k,[''])[0].strip()
    op=field('op')
    if {'submit':'byc34','correct':'byc34','return':'byc2','approve':'byc2'}.get(op)!=u:return 'لا يسمح التكليف بهذا الإجراء.'
    cid=field('course')
    row=db.execute('select e.stage,e.rev,c.day,c.finish from exam_trial e join study_class c on c.id=e.lesson where e.course=?',(cid,)).fetchone()
    if not row or field('rev')!=str(row[1]) or db.execute('select 1 from exam_review where ticket=?',(t,)).fetchone():return 'تغيّر السجل. حدّث الصفحة.'
    status,rev,day,b=row
    now=datetime.now(timezone(timedelta(hours=3)))
    if (day,b)>(now.date().isoformat(),now.hour*60+now.minute):return 'الاختبار لم ينته بعد.'
    note=field('note')
    if len(note)>180 or (op in ('return','correct') and not note):return 'أدخل السبب في 180 حرفًا أو أقل.'
    if status not in {'submit':('draft','return'),'correct':('draft','return'),'approve':('submit',),'return':('submit',)}[op]:return 'المرحلة لا تسمح بهذا الإجراء.'
    st=old=new=None
    if op=='correct' and hub.hub_grades.has_plan(db,cid):return 'يُصحَّح هذا المقرر من بنود التقييم فقط.'
    if op in ('submit','approve'):
        if not hub.hub_grades.complete(db,cid):return 'تحقق من اكتمال البنود ومطابقة مجاميع الدرجات قبل الإحالة أو الاعتماد.'
        n,m=db.execute('select count(*),count(s.score) from study_roster r left join study_score s using(course,student) where r.course=?',(cid,)).fetchone()
        if not n or n!=m:return 'يجب اكتمال درجات جميع المسجلين قبل الإحالة.'
    if op=='correct':
        st=field('student')
        prev=db.execute('select score from study_score where course=? and student=?',(cid,st)).fetchone()
        if not prev or not re.fullmatch('[0-9]{1,2}|100',field('score')):return 'راجع الطالب والدرجة.'
        old,new=prev[0],int(field('score'))
        if old==new:return 'الدرجة لم تتغير.'
        db.execute('update study_score set score=? where course=? and student=?',(new,cid,st))
    db.execute('insert into exam_review(ticket,course,actor,op,note,student,old_score,new_score) values(?,?,?,?,?,?,?,?)',(t,cid,u,op,note,st,old,new))
    db.execute('update exam_trial set stage=?,rev=rev+1 where course=?',(status if op=='correct' else op,cid))

def exam_view(db,u,hidden):
    out=['<h2>الاختبارات والنتائج</h2><small>اختبار نهائي واحد لكل مقرر · تظهر النتيجة للطالب بعد اعتماد العمادة في بيئة المراجعة</small>']
    for cid,code,title,yr,term,p,l,day,start,end,room,status,rev in db.execute("""select c.id,c.code,c.title,c.yr,c.term,c.program,c.lvl,x.day,x.start,x.finish,x.room,e.stage,e.rev
        from study_course c left join exam_trial e on e.course=c.id left join study_class x on x.id=e.lesson order by c.yr desc,x.day,x.start"""):
        def form(action):
            return f'<form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}"><input type=hidden name=course value={cid}><input type=hidden name=rev value={rev}><input type=hidden name=action value={action}>'
        if u=='byc2' and status not in ('submit','return','approve'):continue
        out.append(f'<article><b>{code} · {html.escape(title)}</b><small>{ADM_PROGRAMS[p][0]} · مستوى {l} · {yr} · الفصل {term}</small>')
        if not status:
            out.append('<p>لم تتم الجدولة</p>')
            if u=='byc22':out.append(form('study')+'<label>اليوم<input name=day type=date required></label><label>من<input name=start type=time required></label><label>إلى<input name=finish type=time required></label><label>القاعة<input name=room required></label><button name=op value=exam>جدولة الاختبار</button></form>')
        else:
            out.append(f'<p>{day} · {start//60:02d}:{start%60:02d} – {end//60:02d}:{end%60:02d} · {room} · {EXAM_LABEL[status]}</p>')
            if u=='byc34' or (u=='byc2' and status in ('submit','approve')):
                scores=db.execute('select r.student,s.score from study_roster r left join study_score s using(course,student) where r.course=? order by r.student',(cid,)).fetchall()
                planned=hub.hub_grades.has_plan(db,cid)
                out.append(f'<a href="/staff/services?view=details&amp;course={cid}">تفاصيل درجات المقرر</a>')
                for student,score in scores:
                    out.append(f'<p>{student} · {score if score is not None else "لم ترصد"}</p>')
                    if u=='byc34' and not planned and status in ('draft','return') and score is not None:
                        out.append('<details><summary>تصحيح الدرجة</summary>'+form('exams')+f'<input type=hidden name=student value="{student}"><label>الدرجة الجديدة<input type=number name=score min=0 max=100 required></label><label>السبب<input name=note maxlength=180 required></label><button name=op value=correct>حفظ التصحيح</button></form></details>')
                if u=='byc34' and status in ('draft','return'):
                    mode='current' if hub.current(db)[0]==(yr,term) else 'past'
                    target=f'/staff/services?view={mode}&amp;course={cid}' if planned else '#study'
                    out.append(f'<a href="{target}">رصد الدرجات</a>'+form('exams')+'<button name=op value=submit>إحالة للعمادة</button></form>')
                if u=='byc2' and status=='submit':
                    out.append(form('exams')+'<label>ملاحظة مطلوبة عند الإعادة<input name=note maxlength=180></label><button name=op value=approve>اعتماد تجريبي</button> <button name=op value=return>إعادة</button></form>')
                for actor,op,note,st,old,new,stamp in db.execute('select actor,op,note,student,old_score,new_score,stamp from exam_review where course=? order by rowid',(cid,)):
                    diff=f' · {st} من {old} إلى {new}' if st else ''
                    out.append(f'<small>{stamp} · {actor} · {EXAM_LABEL[op]}{diff} · {html.escape(note)}</small>')
        out.append('</article>')
    return ''.join(out) if len(out)>1 else out[0]+'<p>لا توجد مقررات متاحة لهذه المرحلة.</p>'

# The campus portals share trial records, not staff authentication or legacy roles.
def campus_fonts():
    import base64
    asset=Path(__file__).with_name('tajawal.json')
    if not asset.is_file():return {}
    data=json.loads(asset.read_text(encoding='utf8'))
    return {f'/assets/tajawal-{w}.woff2':base64.b64decode(data[w],validate=True) for w in ('400','700')}

CAMPUS_FONTS=campus_fonts()

def campus_init(db):
    db.execute("""create table if not exists campus_login(
        code text not null,yr integer not null,proof blob,phase text not null
        check(phase in ('invite','active','off')),expires integer not null,
        rev integer not null,primary key(code,yr))""")
    db.execute("""create table if not exists campus_events(
        ticket text primary key,code text,yr integer,actor text,op text,
        stamp text default(datetime('now','+3 hours')))""")
    db.execute('create index if not exists campus_teacher on study_course(teacher,yr)')
    db.execute('create index if not exists campus_students on study_roster(student,course)')
    db.execute('create index if not exists campus_lessons on study_class(course,day,start)')

def campus_eligible(db,code,yr):
    if code.startswith('ST-'):
        return db.execute("select program,level from adm_trial where student=? and yr=? and stage in ('approved','card')",(code,yr)).fetchone()
    return db.execute('select 1 from study_course where teacher=? and yr=? limit 1',(code,yr)).fetchone()

def campus_page(inner):
    return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار 360 | البوابة الأكاديمية</title>
<style>
@font-face{font-family:Tajawal;font-weight:400;font-style:normal;font-display:swap;src:url("/assets/tajawal-400.woff2") format("woff2")}@font-face{font-family:Tajawal;font-weight:700;font-style:normal;font-display:swap;src:url("/assets/tajawal-700.woff2") format("woff2")}
*{box-sizing:border-box}
:root{--ink:#302315;--gold:#79511d;--line:#e6dac4;--paper:#fffdf8}
body{margin:0;font:17px/1.7 Tajawal,"Segoe UI",Tahoma,Arial,sans-serif;color:var(--ink);background:#f7f4ec;overflow-wrap:anywhere}
main,.brand{width:min(1032px,94%);margin:auto}
main{padding:22px 0 48px}
header{background:#302416;color:#f9e6c4;border-bottom:4px solid #bd9143}
.brand,nav,.pair,.item,.mast{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
.brand{padding:12px 0}.brand b{font-size:24px;color:#f9d591}.brand a{color:inherit}
h1,h2,h3,p{margin:0 0 8px}h1{font-size:clamp(24px,4vw,33px)}h2{font-size:22px}
a,summary{color:var(--gold);font-weight:bold;text-underline-offset:4px;cursor:pointer}
small,.hint{color:#715d42;font-size:15px;display:block}.brand small{color:#f6e8d1}
section,.tile,nav{border-radius:16px;border:1px solid var(--line);padding:clamp(14px,3vw,26px);background:white;margin:14px 0;scroll-margin-top:12px}
section:target,details:target{outline:2px solid #b98c41}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(160px,100%),1fr));gap:12px}
.tile{padding:14px 18px;margin:0;background:var(--paper)}.tile b{display:block;font-size:25px;color:#694513;font-variant-numeric:tabular-nums}
.item{padding:13px 0;border-bottom:1px solid var(--line)}.item:last-child{border:0}
nav{padding:12px 16px;justify-content:flex-start;gap:10px 22px}
nav a{text-decoration:none}.pill{background:#f7eed9;padding:4px 12px;border-radius:8px;font-weight:600;color:#644317}
.note{background:#ffefc9;border-inline-start:4px solid #b48433;padding:10px 16px;border-radius:10px;margin:10px 0}
.error{color:#882c22;background:#fce9df;padding:10px}
button,input,select{padding:11px 14px;font:inherit;min-height:44px;border-radius:10px;border:1px solid #a48351;max-width:100%}
button{color:white;background:#75501f;cursor:pointer;font-weight:bold;border-color:#75501f}
button:hover{background:#52330f}input{width:100%;background:var(--paper)}label{display:block;margin:10px 0}
:focus-visible{outline:3px solid #9a6517;outline-offset:3px}details{margin:12px 0;padding:10px 0}
.login{max-width:540px;margin:12px auto}.login button{width:100%;margin-top:10px}
bdi{font-variant-numeric:tabular-nums;unicode-bidi:isolate;direction:ltr}
@media(max-width:580px){body{font-size:16px}.tiles{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.tile{padding:10px}.tile b{font-size:21px}.brand b{font-size:21px}.brand small{font-size:13px}nav{gap:10px 16px}main{padding:12px 0}.item{gap:8px}select{padding:8px}}
@media print{body{font:12pt/1.5 Tajawal,Tahoma,sans-serif;background:white}header,.brand b,.brand small{background:white;color:#302315}nav,button,form,.brand a,summary{display:none}section,.tile{margin:6px 0;padding:10px}.item,.tiles,h2{break-inside:avoid}h2{break-after:avoid}main,.brand{width:100%}}
</style></head><body><header><div class="brand"><div><b>مدار 360</b><small>كلية بلقيس اليمن للعلوم الصحية والتكنولوجيا</small></div></div></header><main>'''+inner+'</main></body></html>'

def campus_tiles(items):
    return '<div class="tiles">'+''.join(f'<div class="tile"><small>{k}</small><b>{v}</b></div>' for k,v in items)+'</div>'

def campus_fees(db,code,yr):
    plan=db.execute('select gross,grant_pct,net,parts from tuition_demo where student=? and yr=?',(code,yr)).fetchone()
    registration=db.execute('select receipt,amount,stamp from adm_registration where student=? and yr=?',(code,yr)).fetchone()
    out=['<section id="statement"><h2>كشف الحساب</h2><p class="hint">جميع المبالغ بالريال اليمني · رسوم التسجيل مستقلة عن الأقساط الدراسية</p>']
    if plan:
        gross,pct,net,parts=plan
        payments=db.execute('select source,amount,stamp from receipts_demo where student=? and yr=? order by id desc',(code,yr)).fetchall()
        paid=sum(row[1] for row in payments)
        out.append(campus_tiles([('الرسم السنوي',f'{gross:,}'),('المنحة',f'{pct}%'),('الصافي',f'{net:,}'),('المسدد للدراسة',f'{paid:,}'),('المتبقي',f'{net-paid:,}')]))
        if net:
            out.append(f'<details><summary>توزيع الأقساط · {parts}</summary>')
            base,extra=divmod(net,parts)
            remaining=paid
            for i in range(parts):
                due=base+int(i<extra)
                applied=min(remaining,due)
                remaining-=applied
                out.append(f'<div class="item"><b>القسط {i+1} · {due:,}</b><span>المسدد {applied:,} · المتبقي {due-applied:,}</span></div>')
            out.append('</details>')
        else:out.append('<p>منحة كاملة</p>')
        out.append('<h3>سندات الدراسة</h3>')
        for ref,amount,stamp in payments:
            out.append(f'<div class="item"><div><bdi>{html.escape(ref)}</bdi><small>{html.escape(stamp)}</small></div><b>{amount:,}</b></div>')
        if not payments:out.append('<p>لم تسجّل دفعات دراسية.</p>')
    else:out.append('<p>لم تُحدّد الخطة المالية لهذا العام.</p>')
    if registration:
        ref,amount,stamp=registration
        out.append(f'<div class="item"><div>سند التسجيل · <bdi>{html.escape(ref)}</bdi><small>{html.escape(stamp)}</small></div><b>{amount:,}</b></div>')
    else:out.append('<small>لا يوجد سند تسجيل لهذا العام.</small>')
    return ''.join(out)+'</section>'

def campus_class_list(db,cid,lesson):
    return db.execute("""select r.student,m.status from study_roster r join study_course c on c.id=r.course
        join adm_trial a on a.student=r.student and a.yr=c.yr and a.program=c.program and a.level=c.lvl
        left join study_mark m on m.student=r.student and m.lesson=?
        where r.course=? and a.stage in ('approved','card') order by r.student""",(lesson,cid)).fetchall()

def campus_register(db,cid,lesson,hidden):
    rows=campus_class_list(db,cid,lesson)
    total=len(rows)
    if not total:return f'<small id="l{lesson}">لا يوجد طلاب مسجلون.</small>'
    marked=sum(v is not None for _,v in rows)
    count=lambda name:sum(v==name for _,v in rows)
    out=[f'<details open id="l{lesson}"><summary>كشف الحضور · رُصد {marked} من {total}</summary>',
         f'<p>حاضر {count("حاضر")} · غائب {count("غائب")} · بعذر {count("بعذر")} · لم يُرصد {total-marked}</p>']
    for i in range(0,total,80):
        group=rows[i:i+80]
        editing=bool(hidden) and any(v is None for _,v in group)
        if editing:
            out.append(f'<form method="post" action="/campus">{hidden}<input type="hidden" name="ticket" value="{secrets.token_hex(16)}"><input type="hidden" name="lesson" value="{lesson}">')
        for st,status in group:
            val=html.escape(status or 'لم يُرصد')
            if not status and editing:
                val=f'<select aria-label="حالة {st}" name="mark_{st}"><option value="">لم يُرصد</option><option>حاضر</option><option>غائب</option><option>بعذر</option></select>'
            out.append(f'<div class="item"><bdi>{st}</bdi>{val}</div>')
        if editing:out.append('<small>تُحفظ الحالات المحددة فقط. راجعها قبل الحفظ، لا يمكن استبدالها من هنا.</small><button name="op" value="mark">حفظ الحضور</button></form>')
    return ''.join(out)+'</details>'

def campus_view(db,code,yr,hidden,selected_lesson=None):
    student=code.startswith('ST-')
    info=campus_eligible(db,code,yr)
    if not info:return '<p>لا يوجد تكليف أو تسجيل ساري لهذا العام.</p>'
    if student:
        scope="""join study_roster r on r.course=c.id where r.student=? and c.yr=? and c.program=? and c.lvl=?"""
        args=(code,yr,*info)
        label='الطالب'
        sub=html.escape(ADM_PROGRAMS[info[0]][0])+f' · المستوى {info[1]}'
    else:
        scope='where c.teacher=? and c.yr=?'
        args=(code,yr)
        label='المحاضر'
        sub='المقررات المسندة إليك'
    courses=db.execute('select c.id,c.code,c.title,c.credits,c.term,c.program,c.lvl from study_course c '+scope+' order by c.term,c.code',args).fetchall()
    schedule=db.execute("""select x.id,x.course,x.day,x.start,x.finish,x.room,e.lesson
        from study_class x join study_course c on c.id=x.course left join exam_trial e on e.lesson=x.id """+scope+' order by x.day,x.start,x.id',args).fetchall()
    titles={i:html.escape(name)+' · <bdi>'+html.escape(k)+'</bdi>' for i,k,name,*_ in courses}
    now=datetime.now(timezone(timedelta(hours=3)))
    clock=(now.date().isoformat(),now.hour*60+now.minute)
    out=[f'<div class="mast"><div><h1>بوابة {label}</h1><bdi>{code}-{yr}</bdi> · {sub} · <bdi>{yr} / {yr+1}</bdi></div>']
    if hidden:
        out.append(f'<form method="post" action="/campus">{hidden}<button name="op" value="logout">تسجيل الخروج</button></form></div><p class="note">بيئة مراجعة · بيانات اختبار فقط</p>')
    else:
        out.append('</div><p class="note">عرض توضيحي للقراءة فقط · جميع السجلات افتراضية</p><nav><a href="/login">تسجيل الدخول</a><a href="/campus/student-sample">عرض الطالب</a><a href="/campus/lecturer-sample">عرض المحاضر</a></nav>')
    out.append('<nav>'+('<a href="/campus/trace">سجل يومي</a>' if hidden else '<a href="/operations">متابعة العمليات</a>')+'<a href="#timetable">الجدول والحضور</a><a href="#courses">المقررات'+(' والنتائج</a><a href="#statement">كشف الحساب' if student else '')+'</a></nav>')
    marks=dict(db.execute("""select m.lesson,m.status from study_mark m join study_class x on x.id=m.lesson
        join study_course c on c.id=x.course where m.student=? and c.yr=?""",(code,yr))) if student else {}
    lectures=[lid for lid,_,day,start,_,_,exam in schedule if not exam and (day,start)<=clock]
    metrics=[('المقررات',len(courses)),('المحاضرات التي بدأت',len(lectures))]
    if student:
        for status in ('حاضر','غائب','بعذر',None):
            metrics.append((status or 'لم يُرصد',sum(marks.get(lid)==status for lid in lectures)))
    else:metrics.extend([('المحاضرات القادمة',sum(not e and (d,s)>clock for _,_,d,s,_,_,e in schedule)),('الاختبارات',sum(bool(row[-1]) for row in schedule))])
    out.append(campus_tiles(metrics))
    out.append('<section id="timetable"><h2>الجدول والحضور</h2><small>بتوقيت صنعاء · الحضور الدراسي مستقل عن حركة بوابة الكلية</small>')
    if not schedule:out.append('<p>لم تُجدول محاضرات أو اختبارات حتى الآن.</p>')
    for upcoming,heading in [(True,'القادمة والجارية'),(False,'السابقة')]:
        selected=[s for s in schedule if ((s[2],s[4])>clock)==upcoming]
        if not selected:continue
        out.append('<h3>'+heading+'</h3>')
        for lid,cid,day,start,end,room,exam in (selected if upcoming else reversed(selected)):
            started=(day,start)<=clock
            tag='اختبار' if exam else 'محاضرة'
            if not exam and student:tag+=' · '+(html.escape(marks.get(lid,'لم يُرصد')) if started else 'لم تبدأ')
            out.append(f'<div class="item"><div><b>{titles[cid]}</b><small><bdi>{day} · {start//60:02d}:{start%60:02d} – {end//60:02d}:{end%60:02d}</bdi> · قاعة <bdi>{html.escape(room)}</bdi></small></div><span class="pill">{tag}</span></div>')
            if hidden and not exam:
                if student:out[-1]=out[-1].replace('<div class="item">',f'<div class="item" id="l{lid}">',1)
                badge=hub.hub_lectures.badge(db,lid)
                if badge:out.append(badge)
                if not student:
                    controls=hub.hub_lectures.controls(db,lid,f'{code}-{yr}',hidden)
                    if controls:out.append(controls)
                    if controls and badge:out.append(hub.qr_link(lid))
            if not exam and started and not student:
                if not hidden or selected_lesson==lid:
                    out.append(campus_register(db,cid,lid,hidden))
                else:
                    out.append(f'<a href="/campus?lesson={lid}#l{lid}">فتح كشف الحضور</a>')
    out.append('</section><section id="courses"><h2>'+('المقررات والنتائج المعتمدة' if student else 'مقرراتي')+'</h2>')
    if not courses:out.append('<p>لا توجد مقررات مسجلة لهذا العام.</p>')
    if student:
        grades=dict(db.execute("""select s.course,s.score from study_score s join exam_trial e on e.course=s.course and e.stage='approve'
            join study_course c on c.id=s.course where s.student=? and c.yr=?""",(code,yr)))
    weighted=units=approved=0
    for cid,k,title,credit,term,p,lvl in courses:
        breakdown=''
        if student:
            if cid in grades:
                score=grades[cid]
                approved+=1
                weighted+=credit*score
                units+=credit
                note=f'<bdi>{score} / 100</bdi>'
                if hidden:
                    parts=hub.hub_grades.student_parts(db,cid,code)
                    if parts:breakdown='<details><summary>تفاصيل الدرجة المعتمدة</summary>'+''.join(f'<p>{html.escape(label)} · <bdi>{points} / {cap}</bdi></p>' for label,points,cap in parts)+'</details>'
            else:note='بانتظار الاعتماد'
        else:note=f'{html.escape(ADM_PROGRAMS[p][0])} · المستوى {lvl}'
        out.append(f'<div class="item"><div><b>{titles[cid]}</b><small>الفصل {term} · الساعات {credit}</small></div><span class="pill">{note}</span></div>{breakdown}')
    if student and courses:
        if approved==len(courses) and units:out.append(f'<p>المتوسط الموزون بالساعات لهذا العام · <bdi>{weighted/units:.2f}%</bdi></p>')
        else:out.append('<small>يظهر المتوسط الموزون بعد اعتماد جميع نتائج العام.</small>')
    out.append('</section>')
    if student:out.append(campus_fees(db,code,yr))
    return ''.join(out)

def campus_admin_view(db,u,hidden):
    if u=='byc33':
        title='الطلاب'
        source="select student as code,yr from adm_trial where stage in ('approved','card')"
        empty='تظهر هنا ملفات الطلاب بعد اعتماد القبول.'
    elif u=='byc22':
        title='المحاضرين'
        source="select distinct teacher as code,yr from study_course"
        empty='أضف مقررًا برمز المحاضر أولًا.'
    else:return ''
    out=[f'<h2>حسابات {title}</h2><p>لكل رمز حساب مستقل لكل عام دراسي. تحقّق من هوية المستلم قبل تسليم الرمز. إعادة الإصدار توقف الجلسة وكلمة المرور السابقتين.</p><a href="/campus" target="_blank" rel="noopener">فتح البوابة الأكاديمية ↗</a>']
    rows=db.execute('select code,yr,phase,expires,rev from ('+source+') left join campus_login using(code,yr) order by yr desc,code').fetchall()
    if u=='byc22':out.append('<p>تجمع البوابة مقررات رمز المحاضر الواحد للسنة نفسها. استخدم رمزًا مستقلًا لكل تكليف منفصل.</p>')
    if not rows:out.append('<p>'+empty+'</p>')
    for code,yr,phase,expires,rev in rows:
        state={None:'غير مفعّل','off':'موقوف','active':'نشط','invite':'بانتظار التفعيل'}.get(phase,'')
        if phase=='invite' and expires<=time.time():state='انتهت صلاحية الرمز'
        login=f'{code}-{yr}'
        start=f'<form method="post">{hidden}<input type="hidden" name="action" value="campus"><input type="hidden" name="ticket" value="{secrets.token_hex(16)}"><input type="hidden" name="user" value="{login}"><input type="hidden" name="rev" value="{rev or 0}">'
        out.append(f'<article><bdi>{login}</bdi> · {state}')
        if phase in ('active','invite'):
            out.append(f'<details><summary>إدارة الوصول</summary>{start}<button name="op" value="issue">إعادة إصدار وإلغاء الدخول السابق</button> <button name="op" value="revoke">إيقاف الحساب</button></form></details>')
        else:out.append(start+'<button name="op" value="issue">إصدار رمز تفعيل</button></form>')
        out.append('</article>')
    return ''.join(out)

CAMPUS_ID=re.compile(r'(ST-[0-9]{3,8}|LE-[0-9]{3,8})-(20[0-9]{2})')
def campus_issue(db,u,ticket,f):
    login=f.get('user',[''])[0]
    match=CAMPUS_ID.fullmatch(login)
    op=f.get('op',[''])[0]
    if not match or op not in ('issue','revoke'):return 'تحقق من الإجراء والحساب.',None
    code,y=match.groups()
    yr=int(y)
    if u!=('byc33' if code.startswith('ST-') else 'byc22') or not campus_eligible(db,code,yr):
        return 'الحساب خارج تكليفك أو غير مؤهل.',None
    row=db.execute('select rev,phase from campus_login where code=? and yr=?',(code,yr)).fetchone()
    rev=row[0] if row else 0
    if f.get('rev')!=[str(rev)] or db.execute('select 1 from campus_events where ticket=?',(ticket,)).fetchone():
        return 'تم تنفيذ الطلب أو تغيرت حالة الحساب. حدّث الصفحة.',None
    if op=='revoke' and (not row or row[1]=='off'):return 'لا يوجد حساب نشط.',None
    secret=secrets.token_urlsafe(18) if op=='issue' else None
    proof=verifier(secret,secrets.token_bytes(16)) if secret else None
    db.execute("""insert into campus_login values(?,?,?,?,?,?) on conflict(code,yr) do update set
        proof=excluded.proof,phase=excluded.phase,expires=excluded.expires,rev=excluded.rev""",
        (code,yr,proof,'invite' if secret else 'off',int(time.time())+1800 if secret else 0,rev+1))
    db.execute('insert into campus_events(ticket,code,yr,actor,op) values(?,?,?,?,?)',(ticket,code,yr,u,op))
    return None,(login,secret)

def campus_mark(db,code,yr,f):
    ticket=f.get('ticket',[''])[0]
    raw=f.get('lesson',[''])[0]
    if not code.startswith('LE-') or not re.fullmatch('[0-9]{1,10}',raw) or not re.fullmatch('[a-f0-9]{32}',ticket):
        return 'تحقق من التكليف والمحاضرة.'
    lesson=int(raw)
    row=db.execute("""select c.id,x.day,x.start from study_class x join study_course c on c.id=x.course
        where x.id=? and c.teacher=? and c.yr=? and not exists(select 1 from exam_trial where lesson=x.id)""",(lesson,code,yr)).fetchone()
    now=datetime.now(timezone(timedelta(hours=3)))
    if not row or row[1:]>(now.date().isoformat(),now.hour*60+now.minute):return 'المحاضرة غير متاحة للرصد.'
    if db.execute('select 1 from campus_events where ticket=?',(ticket,)).fetchone():return 'تم الحفظ مسبقًا.'
    registered=dict(campus_class_list(db,row[0],lesson))
    marks=[(k[5:],v[0]) for k,v in f.items() if k.startswith('mark_')]
    if not 1<=len(marks)<=80:return 'حدّد حالة واحدة على الأقل وحتى 80 حالة.'
    for st,status in marks:
        if st not in registered or registered[st] is not None or status not in ('حاضر','غائب','بعذر'):
            return 'تغير الكشف أو توجد حالة غير متاحة. لم تحفظ أي تعديلات.'
    actor=f'{code}-{yr}'
    db.execute('insert into campus_events(ticket,code,yr,actor,op) values(?,?,?,?,?)',(ticket,code,yr,actor,'mark'))
    for st,status in marks:
        db.execute('insert into study_mark values(?,?,?)',(lesson,st,status))
        db.execute('insert into study_log(ticket,actor,op,course,student,lesson) values(?,?,?,?,?,?)',(secrets.token_hex(16),actor,'mark',row[0],st,lesson))
    return None

def campus_sample(lecturer):
    # Public, read-only demonstration. Never opens the deployment database.
    with closing(sqlite3.connect(':memory:')) as db:
        for init in (adm_init,fees_init,study_init,exam_init):init(db)
        for st in ('ST-955','ST-956','ST-957'):
            db.execute("insert into adm_trial(student,yr,program,level,stage) values(?,2026,'BYC-SP-01',1,'card')",(st,))
            db.executemany('insert into study_roster values(?,?)',[(1,st),(2,st)])
        db.executemany("insert into study_course values(?,2026,'BYC-SP-01',1,1,?,?,?,'LE-001')",[(1,'RT-101','مبادئ الرعاية التنفسية',3),(2,'RT-102','مهارات سريرية',2)])
        db.executemany('insert into study_class values(?,?,?,?,?,?)',[(1,1,'2026-10-03',480,570,'A1'),(2,2,'2026-10-04',540,660,'LAB-2'),(3,1,'2026-12-15',540,660,'A1'),(4,2,'2027-01-04',480,570,'LAB-2')])
        db.executemany('insert into study_mark values(?,?,?)',[(1,'ST-955','حاضر'),(1,'ST-956','غائب'),(1,'ST-957','بعذر'),(2,'ST-955','بعذر')])
        db.execute("insert into exam_trial values(1,3,'approve',3)")
        db.executemany("insert into study_score values(1,?,?)",[('ST-955',84),('ST-956',79),('ST-957',86)])
        db.execute("insert into tuition_demo(student,yr,gross,grant_pct,net,parts) values('ST-955',2026,627000,65,219450,6)")
        db.execute("insert into adm_registration(student,yr,receipt,amount,stamp) values('ST-955',2026,'REG-77',35000,'2026-08-20')")
        db.execute("insert into receipts_demo(source,student,yr,amount,stamp) values('PAY-81','ST-955',2026,50000,'2026-09-01')")
        return campus_view(db,'LE-001' if lecturer else 'ST-955',2026,'')

def campus_handle(app,h,body):
    def reply(inner='',status=200,token=None):
        data=campus_page(inner).encode('utf-8') if inner else b''
        h.send_response(status)
        h.send_header('Cache-Control','no-store')
        h.send_header('Content-Type','text/html; charset=utf-8')
        h.send_header('Content-Length',str(len(data)))
        h.send_header('Content-Security-Policy',"default-src 'none'; font-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        h.send_header('Strict-Transport-Security','max-age=86400')
        h.send_header('X-Content-Type-Options','nosniff')
        h.send_header('Referrer-Policy','same-origin')
        if token is not None:
            h.send_header('Set-Cookie','__Host-campus='+token+'; Secure; HttpOnly; Path=/; SameSite=Strict; Max-Age='+('900' if token else '0'))
        if status==303:
            if token:signin.switch(app,h,signin.CAMPUS)
            location='/login' if token=='' else '/campus'
            if token!='' and selected_lesson is not None:location+=f'?lesson={selected_lesson}#l{selected_lesson}'
            h.send_header('Location',location)
        h.end_headers()
        h.wfile.write(data)
        return True
    selected_lesson=None
    if h.path in ('/campus/tour','/campus/tour/download'):
        if body is not None:return reply('للعرض فقط',405)
        data=Path(__file__).with_name('campus-tour.html').read_bytes()
        download=h.path.endswith('/download')
        if not download:
            data=data.replace('عرض بلا إنترنت'.encode(),'جولة مدار'.encode(),1)
            data=data.replace(b'</header>','<nav class="wrap" style="padding-bottom:10px"><a href="/campus">البوابة الأكاديمية</a> · <a href="/campus/tour/download" download>تنزيل الجولة دون إنترنت</a></nav></header>'.encode(),1)
        h.send_response(200)
        h.send_header('Content-Type','text/html; charset=utf-8')
        h.send_header('Content-Length',str(len(data)))
        h.send_header('Cache-Control','no-store')
        h.send_header('Content-Security-Policy',"default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        h.send_header('X-Content-Type-Options','nosniff')
        h.send_header('Referrer-Policy','same-origin')
        if download:h.send_header('Content-Disposition','attachment; filename="MADAR-360-Tour.html"')
        h.end_headers()
        h.wfile.write(data)
        return True
    if h.path in ('/campus/student-sample','/campus/lecturer-sample'):
        if body is not None:return reply('للعرض فقط',405)
        return reply(campus_sample(h.path=='/campus/lecturer-sample'))
    focus=re.fullmatch(r'/campus[?]lesson=([1-9][0-9]{0,9})',h.path)
    trace=h.path.partition('?')[0]==operations.CAMPUS
    unified=h.path=='/login'
    completing=h.path==signin.SETUP
    if not (unified or completing) and h.path!='/campus' and not trace and not (focus and body is None):return reply('المسار غير متاح',404)
    selected_lesson=int(focus[1]) if focus else None
    def save():
        try:app.state.save()
        except Exception:
            app.failed=True
            return False
        return True
    if app.failed:return reply('توقفت الخدمة لحماية البيانات.',503)
    f={}
    if body is not None:
        if len(body)>16384 or h.headers.get_content_type()!='application/x-www-form-urlencoded':return reply('طلب غير صالح',400)
        try:f=parse_qs(body.decode(),max_num_fields=90,errors='strict')
        except ValueError:return reply('طلب غير صالح',400)
        if any(len(v)!=1 for v in f.values()):return reply('طلب متكرر الحقول',400)
    def field(k):return f.get(k,[''])[0]
    op='login' if unified else 'activate' if completing else field('op')
    now=time.monotonic()
    tokens=app.campus_tokens
    def forget(k):
        tokens.pop(k,None)
        app.campus_notices.pop(k,None)
    for expired in [k for k,v in tokens.items() if v[1]<=now]:forget(expired)
    cookies=SimpleCookie()
    try:cookies.load(h.headers.get('Cookie',''))
    except Exception:return reply('طلب غير صالح',400)
    key=cookies['__Host-campus'].value if '__Host-campus' in cookies else ''
    with closing(sqlite3.connect(app.path)) as db:
        if not trace and op in ('login','activate'):
            def reject(message=signin.INVALID,status=401):
                return signin.send(h,message,status,focus=selected_lesson)
            pending=None
            if completing:
                signin.prune(app)
                setup_key=signin.cookies(h).get(signin.PENDING)
                pending=app.setup_tokens.get(setup_key)
                if not pending:
                    return signin.send(h,signin.EXPIRED,401,drop=signin.PENDING)
                login,_,setup_csrf,setup_rev,selected_lesson=pending
                if not re.fullmatch('[0-9a-f]{48}',field('csrf')) or not hmac.compare_digest(field('csrf'),setup_csrf):
                    return reject('تعذّر التحقق من الطلب. سجّل الدخول مجددًا.',403)
            else:
                if re.fullmatch(r'[1-9][0-9]{0,9}',field('focus')):selected_lesson=int(field('focus'))
                login=field('user').strip().upper()
            match=CAMPUS_ID.fullmatch(login)
            if not match or (not completing and not 1<=len(field('password'))<=128):return reject()
            code,y=match.groups()
            yr=int(y)
            row=db.execute('select proof,phase,expires,rev from campus_login where code=? and yr=?',(code,yr)).fetchone()
            if not row or not row[0] or not campus_eligible(db,code,yr):return reject()
            proof,phase,expires,rev=row
            tries=app.campus_tries[login]=[t for t in app.campus_tries.get(login,[]) if now-t<300]
            if completing:
                if phase!='invite' or setup_rev!=rev or expires<=time.time():
                    app.setup_tokens.pop(setup_key,None)
                    return signin.send(h,signin.EXPIRED,401,focus=selected_lesson,drop=signin.PENDING)
            else:
                if len(tries)>=6:return reject(signin.LIMIT,429)
                tries.append(now)
                if not hmac.compare_digest(proof,verifier(field('password'),proof[:16])):return reject()
                if phase=='invite' and op=='login' and expires>time.time():
                    tries.clear()
                    return signin.begin(app,h,login,rev,selected_lesson)
            if op=='activate':
                if phase!='invite' or expires<=time.time():return reject()
                pw=field('new')
                if not 14<=len(pw)<=128 or pw!=field('confirm') or hmac.compare_digest(proof,verifier(pw,proof[:16])):
                    if completing:return signin.send(h,signin.NEW_PASSWORD,400,setup=(setup_key,setup_csrf))
                    return reject(signin.NEW_PASSWORD,400)
                with db:
                    db.execute('begin immediate')
                    updated=db.execute("update campus_login set proof=?,phase='active',expires=0,rev=rev+1 where code=? and yr=? and rev=? and phase='invite' and expires>?",(verifier(pw,secrets.token_bytes(16)),code,yr,rev,int(time.time())))
                    if not updated.rowcount:return reject()
                    db.execute("insert into campus_events(ticket,code,yr,actor,op) values(?,?,?,?,'activate')",(secrets.token_hex(16),code,yr,login))
                if not save():return reply('تعذر تأكيد الحفظ.',503)
                rev+=1
            elif phase!='active':return reject()
            signin.prune(app,login)
            tries.clear()
            for old in [k for k,v in tokens.items() if v[0]==login or k==key]:forget(old)
            fresh=secrets.token_urlsafe(32)
            tokens[fresh]=(login,now+900,secrets.token_hex(24),rev)
            return reply('',303,fresh)
        if key not in tokens:
            target='/login'+(f'?lesson={selected_lesson}' if selected_lesson else '')
            return signin.send(h,'انتهت الجلسة. سجّل الدخول مجددًا.' if body is not None else '',
                               401,location=target if body is None else None,drop=signin.CAMPUS if key else None)
        login,_,csrf,rev=tokens[key]
        code,y=login.rsplit('-',1)
        yr=int(y)
        if not db.execute("select 1 from campus_login where code=? and yr=? and rev=? and phase='active'",(code,yr,rev)).fetchone() or not campus_eligible(db,code,yr):
            forget(key)
            return reply('',303,'')
        if trace:
            return operations.private(app,h,db,login,csrf,key,f if body is not None else None,operations.CAMPUS,GATE_TYPES,GATE_EVENTS)
        if body is not None:
            if field('csrf')!=csrf:return reply('تغيّرت الجلسة. <a href="/campus">عودة</a>',403)
            if op=='logout':
                forget(key)
                return reply('',303,'')
            if op not in ('mark','lecture_open','lecture_close') or not code.startswith('LE-'):return reply('خارج نطاق الحساب. <a href="/campus">عودة</a>',403)
            with db:
                db.execute('begin immediate')
                error=campus_mark(db,code,yr,f) if op=='mark' else hub.hub_lectures.save(db,login,field('ticket'),f)
                if error:
                    db.rollback()
                    return reply(html.escape(error)+' <a href="/campus">عودة للكشف</a>',400)
            if not save():return reply('تعذر تأكيد الحفظ.',503)
            selected_lesson=int(field('lesson'))
            app.campus_notices[key]='حُفظ الحضور. راجع العدد في كشف المحاضرة.' if op=='mark' else 'حُدّثت حالة الجلسة.'
            return reply('',303)
        hidden=f'<input type="hidden" name="csrf" value="{csrf}">'
        notice=app.campus_notices.pop(key,'')
        return reply(('<p role="status" class="note">'+notice+'</p>' if notice else '')+campus_view(db,code,yr,hidden,selected_lesson))

def staff_schema(db,demo=False):
    db.execute('create table if not exists staff_login(uid text primary key, proof blob not null check(length(proof)=48), temporary integer not null)')
    db.execute("""CREATE TABLE IF NOT EXISTS staff_tasks(
        uid text not null references staff_login(uid), ticket text not null,
        title text not null, due text not null, done integer default 0 not null,
        primary key(uid,ticket))""")
    db.execute("create table if not exists staff_records(ticket text primary key,owner text not null,kind text not null,title text not null,amount integer not null,reviewer text,stage text not null,check(owner<>reviewer))")
    db.execute("create table if not exists staff_history(ticket text,actor text,action text,created text default current_timestamp)")
    db.execute("create table if not exists staff_docs(ticket text primary key,owner text not null,caption text not null,contents text not null,created text default current_timestamp)")
    stock_init(db)
    po_init(db)
    match_init(db)
    voucher_init(db)
    fees_init(db)
    adm_init(db)
    lead_init(db)
    study_init(db)
    exam_init(db)
    campus_init(db)
    hub.init(db)
    gate_init(db)
    db.execute("""create table if not exists sector_events(ticket text primary key, uid text not null, sector integer not null, ref text not null,event text not null,note text not null,stamp text default(datetime('now','+3 hours')))""")
    trace_link.init(db,demo=demo)


class Staff:
    # Calls serialized by Gateway.process. No staff cookie is an ERP role.
    def __init__(self,path,state,seed):
        self.path,self.state=path,state
        self.trace_pending={}
        self.setup_tokens={}
        self.end_core_session=None
        self.hub_notice={}
        self.tokens,self.tries={},{}
        self.campus_tokens,self.campus_tries,self.campus_notices={},{},{}
        self.failed=False
        self.roles=json.loads(os.environ.get('MADAR_SCOPES','{}'))
        if not seed:return
        rows=json.loads(seed)
        if set(rows)!={'byc'+str(i) for i in range(1,52)}:raise ValueError('Incomplete roster')
        with closing(sqlite3.connect(path)) as db,db:
            db.execute('begin immediate')
            staff_schema(db)
            db.executemany('insert into staff_login values(?,?,1) on conflict(uid) do nothing',[(u,bytes.fromhex(v)) for u,v in rows.items()])
            dirty=db.total_changes
        if dirty:state.save()
        print('Staff login ready: 51 independent identities',flush=True)

    def handle(self,h,body):
        route=h.path.partition('?')[0]
        if route=='/login' and body is None:
            if self.failed:return signin.send(h,'تعذر حفظ البيانات.',503)
            lesson=re.fullmatch(r'/login[?]lesson=([1-9][0-9]{0,9})',h.path)
            if lesson:return signin.send(h,focus=int(lesson[1]))
            if h.path!='/login':return signin.send(h,location='/login')
            if signin.CORE in signin.cookies(h):return False
            return signin.send(h)
        if route==signin.SETUP and body is None:return signin.send(h,location='/login')
        if route==hub.PUBLIC:return hub.public(h,body,(adm_init,study_init,exam_init),ADM_PROGRAMS)
        if route==operations.PUBLIC:return operations.public(h,body,staff_schema,GATE_TYPES,GATE_EVENTS)
        trace=route==operations.STAFF
        services=route==hub.PRIVATE
        if h.path=='/campus' or h.path.startswith(('/campus/','/campus?')):return campus_handle(self,h,body)
        issued=None
        dest=''
        nonce=secrets.token_urlsafe(24)
        def reply(msg='',status=200,token=None):
            h.send_response(status)
            h.send_header('Cache-Control','no-store')
            h.send_header('Content-Type','text/html; charset=utf-8')
            h.send_header('Content-Security-Policy',f"default-src 'none'; script-src 'nonce-{nonce}'; font-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            h.send_header('Strict-Transport-Security','max-age=86400')
            h.send_header('X-Content-Type-Options','nosniff')
            h.send_header('Referrer-Policy','same-origin')
            if token is not None:
                h.send_header('Set-Cookie','__Host-staff='+token+'; Secure; HttpOnly; Path=/; SameSite=Strict; Max-Age='+('900' if token else '0'))
                if token and h.path=='/login':signin.switch(self,h,signin.STAFF)
                h.send_header('Location','/staff'+dest if token else '/login')
            h.end_headers()
            h.wfile.write(('''<!doctype html><html lang=ar dir=rtl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>مدار 360 | حساب الموظف</title><style>@font-face{font-family:Tajawal;font-weight:400;font-style:normal;font-display:swap;src:url("/assets/tajawal-400.woff2") format("woff2")}@font-face{font-family:Tajawal;font-weight:700;font-style:normal;font-display:swap;src:url("/assets/tajawal-700.woff2") format("woff2")}body{background:#faf6eb;color:#513717;font:18px/1.7 Tajawal,Tahoma,sans-serif;margin:6vh auto;padding:18px;max-width:720px;overflow-wrap:anywhere}main{background:white;padding:24px;border-radius:18px;border-top:5px solid #b38840}section{background:#fffaf0;border:1px solid #dec699;border-radius:16px;padding:16px;margin-block:20px}input{min-width:0}summary{cursor:pointer}article{border-block-start:1px solid #ddcaa5;padding:12px 0}article button{width:auto;padding:6px 16px}button{cursor:pointer}small{display:block}button,input{box-sizing:border-box;width:100%;padding:12px;border:1px solid #987339;border-radius:10px;font:inherit;margin:6px 0}button{background:#755021;color:white;cursor:pointer}a{color:#70440e}*{box-sizing:border-box}
body:has(.shell){margin:0;max-width:none;padding:0;background:#f7f5ef;color:#342c20;font-size:16px}
main:has(.shell){background:none;border:0;padding:0}
main:has(.shell)>h2{display:none}
.shell{display:grid;grid-template-columns:248px minmax(0,1fr);min-height:100vh}
aside{background:#312617;color:#fff5de;padding:32px 18px}
aside strong{font-size:28px;color:#f2ce85}
nav{display:grid;gap:6px;margin:30px 0}
nav a{color:inherit;padding:11px 14px;border-radius:10px}
nav a:hover,nav a:focus-visible,nav a.current{background:#f3dba5;color:#372611}
.shell a{text-decoration:none}
.surface{padding:clamp(14px,3vw,48px);min-width:0;max-width:1350px;width:100%;margin:auto;margin-top:0}
header{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding-bottom:18px;margin-bottom:24px;border-bottom:1px solid #dfd5c3}
header b{color:#77521e}
.view{background:white;border:1px solid #e6ddce;border-radius:18px;padding:clamp(14px,2.5vw,34px);display:none}
.view:target,.surface:not(:has(.view:target)) #home{display:block}
.view:target{scroll-margin-top:115px}
h1,h2,h3{margin:0 0 12px}
.metrics,.links{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(145px,100%),1fr));gap:12px;margin:20px 0}
.metrics a,.links a{border:1px solid #e5d6b9;border-radius:14px;padding:16px;background:#fffbf2}
.metrics b{display:block;font-size:32px}
.links a{background:#76511f;color:white;text-align:center}
.shell small{color:#705d40}
aside small{color:#e9d8b7!important}
.shell button{width:auto;padding:9px 20px}
.shell button:hover{background:#50340f}
textarea,select{width:100%;max-width:100%;border:1px solid #987339;border-radius:10px;padding:10px;font:inherit}
input,textarea{background:#fffcf7}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
article a,summary{color:#774b0d;font-weight:bold}
@media(max-width:820px){.shell{display:block}aside{padding:12px 16px}aside strong{font-size:22px}nav{margin:10px 0 0;grid-template-columns:repeat(3,1fr);gap:3px}nav a{text-align:center;padding:7px 2px;font-size:14px}aside form{margin:0}aside button{font-size:13px!important;padding:4px 12px!important}.view:target{scroll-margin-top:260px}}
@media print{aside,header,button,.links,form{display:none!important}.shell{display:block}.view{border:none}}
</style><main><h2>مدار 360 · حساب الموظف</h2>'''+msg+'</main></html>').encode())
            return True
        if body is not None and route in ('/login',signin.SETUP):
            if self.failed:return signin.send(h,'تعذر حفظ البيانات.',503)
            if h.path!=route or len(body)>8192 or h.headers.get_content_type()!='application/x-www-form-urlencoded':
                return signin.send(h,'طلب غير صالح.',400)
            try:f=parse_qs(body.decode(),strict_parsing=True,max_num_fields=3,errors='strict',keep_blank_values=True)
            except ValueError:return signin.send(h,'طلب غير صالح.',400)
            if any(len(v)!=1 for v in f.values()):return signin.send(h,'طلب غير صالح.',400)
            if route==signin.SETUP:
                if set(f)!={'csrf','new','confirm'}:return signin.send(h,'طلب غير صالح.',400)
                return campus_handle(self,h,body)
            if set(f)-{'user','password','focus'} or ('focus' in f and not re.fullmatch('[1-9][0-9]{0,9}',f['focus'][0])):
                return signin.send(h,'طلب غير صالح.',400)
            login=f.get('user',[''])[0].strip()
            if not 1<=len(login)<=64 or not 1<=len(f.get('password',[''])[0])<=256:
                return signin.send(h,signin.INVALID,401)
            if CAMPUS_ID.fullmatch(login.upper()):return campus_handle(self,h,body)
        elif body is not None:
            if len(body)>32768:return reply('حجم النص كبير',413)
            if h.headers.get_content_type()!='application/x-www-form-urlencoded':return reply('طلب غير صالح',415) if services or trace else False
            try:f=parse_qs(body.decode(),max_num_fields=96 if services else 16,errors='strict',keep_blank_values=services)
            except ValueError:return reply('طلب غير صالح',400)
            if any(len(v)!=1 for v in f.values()):return reply('طلب غير صالح',400)
        now=time.monotonic()
        if h.path=='/login' and body is not None:
            u=f.get('user',[''])[0].strip().lower()
            if not re.fullmatch(r'byc(?:[1-9]|[1-4][0-9]|5[01])',u):return False
            if self.failed:return reply('تعذر حفظ البيانات',503)
            tries=self.tries[u]=[t for t in self.tries.get(u,[]) if now-t<300]
            if len(tries)>=6:return signin.send(h,signin.LIMIT,429)
            tries.append(now)
            with closing(sqlite3.connect(self.path)) as db:
                row=db.execute('select proof from staff_login where uid=?',(u,)).fetchone()
            if not row or not hmac.compare_digest(row[0],verifier(f.get('password',[''])[0],row[0][:16])):
                return signin.send(h,signin.INVALID,401)
            tries.clear()
            self.tokens={k:v for k,v in self.tokens.items() if v[0]!=u and v[1]>now}
            key=secrets.token_urlsafe(32)
            self.tokens[key]=(u,now+900,secrets.token_hex(24))
            return reply('',303,key)
        file=re.fullmatch(r'/staff[?]file=([a-f0-9]{32})',h.path)
        export=re.fullmatch(r'/staff[?]admit=(ST-[0-9]{3,8})-(20[0-9]{2})',h.path)
        if h.path!='/staff' and not services and not trace and not file and not export:return False
        cookies=SimpleCookie()
        try:cookies.load(h.headers.get('Cookie',''))
        except Exception:return reply('',400)
        key=cookies['__Host-staff'].value if '__Host-staff' in cookies else ''
        u,expiry,csrf=self.tokens.get(key,('',0,''))
        if expiry<=now or self.failed:return reply('',303,'')
        with closing(sqlite3.connect(self.path)) as db:
            proof,temp=db.execute('select proof,temporary from staff_login where uid=?',(u,)).fetchone()
            if trace:
                if temp:return reply('غيّر كلمة المرور المؤقتة أولًا. <a href="/staff">متابعة</a>',403)
                return operations.private(self,h,db,u,csrf,key,f if body is not None else None,operations.STAFF,GATE_TYPES,GATE_EVENTS)
            if services:
                if temp:return reply('غيّر كلمة المرور المؤقتة أولًا. <a href="/staff">متابعة</a>',403)
                return hub.private(self,h,db,u,csrf,key,f if body is not None else None,ADM_PROGRAMS,campus_admin_view)
            if export:
                if temp or body is not None or u!='byc33' or u not in self.roles:return reply('غير متاح',403)
                row=db.execute("select student,yr,program,track,level from adm_trial where student=? and yr=? and stage in ('approved','card')",export.groups()).fetchone()
                if not row:return reply('الملف غير معتمد',404)
                data=dict(zip(('student','yr','program','track','level'),row))
                data['program']=ADM_PROGRAMS[row[2]][0]
                h.send_response(200)
                h.send_header('Content-Type','application/json; charset=utf-8')
                h.send_header('Cache-Control','no-store')
                h.send_header('Content-Disposition',f'attachment; filename="MADAR-{row[0]}-{row[1]}.json"')
                h.end_headers()
                h.wfile.write(json.dumps(data,ensure_ascii=False).encode())
                return True
            if file:
                if temp or body is not None:return reply('غير متاح',403)
                row=db.execute('select caption,contents from staff_docs where ticket=? and owner=?',(file[1],u)).fetchone()
                if not row:return reply('المستند غير متاح',404)
                h.send_response(200)
                h.send_header('Content-Type','text/plain; charset=utf-8')
                h.send_header('Cache-Control','no-store')
                h.send_header('X-Content-Type-Options','nosniff')
                h.send_header('Content-Disposition','attachment; filename="MADAR-'+file[1]+'.txt"')
                h.end_headers()
                h.wfile.write(('\n\n'.join(row)).encode('utf-8-sig'))
                return True
            hidden=f'<input type=hidden name=csrf value="{csrf}">'
            logout=f'<form method=post>{hidden}<button name=logout value=1>تسجيل الخروج</button></form>'
            current='' if temp else '<label>كلمة المرور الحالية<input type=password name=current autocomplete=current-password required></label>'
            form=f'''<form method=post action="/staff" id="change-password">{hidden}{current}
            <input type=hidden autocomplete=username name=username value="{u}">
            <label>كلمة مرور جديدة (14–128 حرفًا)<input name=new type=password dir=ltr autocomplete=new-password minlength=14 maxlength=128 required></label>
            <label>تأكيد كلمة المرور<input name=confirm type=password dir=ltr autocomplete=new-password maxlength=128 required></label>
            <label hidden id="reveal"><input type=checkbox style="width:auto;min-height:0"> إظهار كلمتي المرور</label>
            <div role="status" style="color:#782b19"></div>
            <button type=submit>حفظ والدخول إلى النظام</button></form>
            <script nonce="{nonce}">''' + '''
            (() => {
              const f=document.getElementById('change-password'), a=f.elements.new,b=f.elements.confirm;
              const show=f.querySelector('#reveal'), info=f.querySelector('[role=status]');
              show.hidden=false;
              show.onchange=e=>{a.type=b.type=e.target.checked?'text':'password'};
              function check(){
                const n=Array.from(a.value).length;
                const length=n<14?'أضف '+(14-n)+' حرفًا للوصول إلى الحد الأدنى.':n>128?'الحد الأقصى 128 حرفًا.':'';
                const mismatch=b.value!==a.value?'تأكيد كلمة المرور غير مطابق.':'';
                a.setCustomValidity(length);
                b.setCustomValidity(mismatch);
                info.textContent=length || (b.value?mismatch || 'كلمتا المرور متطابقتان.':'أعد كتابة كلمة المرور للتأكيد.');
              }
              f.addEventListener('input',check);
              f.addEventListener('change',check);
              f.addEventListener('submit',e=>{check();if(!f.reportValidity())e.preventDefault()});
            })();
            </script>'''
            def password_page(error=''):
                alert=f'<p role="alert" style="color:#782b19;background:#fff0e7;padding:12px">{error}</p>' if error else ''
                hint='اختر كلمة مرور مختلفة عن المؤقتة. بعد الحفظ ستفتح الرئيسية مباشرة.' if temp else 'أدخل كلمة المرور الحالية ثم اختر كلمة مختلفة.'
                return reply(f'<b>{u}</b><p>{hint}</p>{alert}{form}{logout}',400 if error else 200)
            if body is not None:
                if f.get('csrf')!=[csrf]:return reply('تغيّرت الجلسة. <a href="/staff">تحديث الصفحة</a>',403)
                if 'logout' in f:
                    self.tokens.pop(key,None)
                    return reply('',303,'')
                if 'action' in f:
                    if temp:return reply('غيّر كلمة المرور أولًا',403)
                    action=f['action'][0]
                    ticket=f.get('ticket',[''])[0]
                    if not re.fullmatch('[a-f0-9]{32}',ticket):return reply('',400)
                    with db:
                        dest='#tasks' if action in ('add','finish','reopen') else '#work'
                        if action in ('sector','gate','stock','orders','match','vouchers','fees','admission','leads','study','exams','campus'):
                            if u not in self.roles or (action=='gate' and u!='byc13') or (action=='stock' and u!='byc11'):
                                return reply('هذا الإجراء خارج نطاق التكليف',403)
                            dest='#'+action
                            db.execute('begin immediate')
                            if action=='campus':
                                if u not in ('byc33','byc22'):return reply('خارج نطاق التكليف',403)
                                err,issued=campus_issue(db,u,ticket,f)
                            elif action=='gate':err=trace_link.registration(self,db,u,ticket,f,gate_save,campus_eligible)
                            elif action=='exams':err=exam_save(db,u,ticket,f)
                            elif action=='study':
                                if f.get('op')==['exam']:dest='#exams'
                                err=study_save(db,u,ticket,f)
                            elif action=='leads':err=lead_save(db,u,ticket,f)
                            elif action=='admission':err=adm_save(db,u,ticket,f)
                            elif action=='fees':err=fees_save(db,u,ticket,f)
                            elif action=='vouchers':err=voucher_save(db,u,ticket,f)
                            elif action=='match':err=match_save(db,u,ticket,f)
                            elif action=='orders':
                                err=po_save(db,self.roles,u,ticket,f)
                            elif action=='stock' and f.get('op')==['buy']:
                                err='سجّل الاستلام من طلب شراء موافق عليه.'
                            else:err={'sector':sector_save,'stock':stock_save}[action](db,u,ticket,f)
                            if err:
                                db.rollback()
                                return reply(html.escape(err)+' <a href="/staff'+dest+'">عودة</a>',400)
                        elif action=='document':
                            dest='#files'
                            title=f.get('title',[''])[0].strip()
                            content=f.get('contents',[''])[0].strip()
                            if not 1<=len(title)<=160 or not 1<=len(content)<=1800:return reply('راجع العنوان والنص',400)
                            if db.execute('select count(*) from staff_docs where owner=?',(u,)).fetchone()[0]>=50:return reply('بلغت حد المستندات',409)
                            db.execute('insert into staff_docs(ticket,owner,caption,contents) values(?,?,?,?) on conflict(ticket) do nothing',(ticket,u,title,content))
                        elif action=='add':
                            title=f.get('title',[''])[0].strip()
                            due=f.get('due',[''])[0]
                            try:valid=not due or date.fromisoformat(due).isoformat()==due
                            except ValueError:valid=False
                            if not 1<=len(title)<=160 or not valid:
                                return reply('تحقق من العنوان والتاريخ. <a href="/staff">عودة</a>',400)
                            if db.execute('select count(*) from staff_tasks where uid=?',(u,)).fetchone()[0]>=500:
                                return reply('بلغت الحد المتاح للمهام. <a href="/staff">عودة</a>',409)
                            db.execute('insert into staff_tasks(uid,ticket,title,due) values(?,?,?,?) on conflict(uid,ticket) do nothing',(u,ticket,title,due))
                        elif action in ('finish','reopen'):
                            cur=db.execute('update staff_tasks set done=? where uid=? and ticket=?',(int(action=='finish'),u,ticket))
                            if not cur.rowcount:return reply('المهمة غير متاحة',404)
                        else:
                            err=record_action(db,self.roles,u,ticket,action,f)
                            if err:return reply('تعذر تنفيذ الإجراء. راجع الحقول وحالة المعاملة. <a href="/staff">عودة</a>',err)
                    if db.total_changes:
                        try:self.state.save()
                        except Exception:
                            self.failed=True
                            return reply('تعذر تأكيد الحفظ. توقفت الكتابة لحماية البيانات.',503)
                    if issued:
                        login,secret=issued
                        for k in [k for k,v in self.campus_tokens.items() if v[0]==login]:
                            self.campus_tokens.pop(k,None)
                            self.campus_notices.pop(k,None)
                        self.campus_tries.pop(login,None)
                        signin.prune(self,login)
                        if secret:
                            return reply(f'''<h2>تفعيل البوابة الأكاديمية</h2><p>اسم المستخدم</p><bdi>{login}</bdi>
                            <p>الرمز صالح لمدة 30 دقيقة ويظهر الآن فقط. سلّمه لصاحب الحساب على انفراد. يجب أن يفتح البوابة على جهازه أو في نافذة خاصة مستقلة. لا تسلّمه جلسة الموظف.</p>
                            <p><code dir="ltr" style="overflow-wrap:anywhere">{secret}</code></p>
                            <p>يفتح صاحب الحساب <a href="/login" target="_blank" rel="noopener">بوابة الدخول الموحدة</a> ويضع الرمز في خانة كلمة المرور، ثم يعيّن كلمة مرور جديدة.</p>
                            <a href="/staff#campus">العودة للحسابات</a>''')
                    return reply('',303,key)
                if not temp and not hmac.compare_digest(proof,verifier(f.get('current',[''])[0],proof[:16])):
                    return password_page('كلمة المرور الحالية غير صحيحة. أعد إدخالها.')
                pw=f.get('new',[''])[0]
                if len(pw)<14:return password_page('كلمة المرور قصيرة. أدخل 14 حرفًا على الأقل.')
                if len(pw)>128:return password_page('كلمة المرور طويلة. أدخل 128 حرفًا كحد أقصى.')
                if f.get('confirm')!=[pw]:return password_page('تأكيد كلمة المرور غير مطابق. أعد إدخال الكلمتين بالتطابق التام.')
                if hmac.compare_digest(verifier(pw,proof[:16]),proof):
                    return password_page('أعدت استخدام كلمة المرور المؤقتة. اختر كلمة جديدة مختلفة عنها.' if temp else 'اختر كلمة مختلفة عن كلمة المرور الحالية.')
                with db:db.execute('update staff_login set proof=?,temporary=0 where uid=?',(verifier(pw,secrets.token_bytes(16)),u))
                self.tokens.pop(key,None)
                try:self.state.save()
                except Exception:
                    self.failed=True
                    return reply('تعذر تأكيد الحفظ. راجع الإدارة.',503)
                fresh=secrets.token_urlsafe(32)
                self.tokens[fresh]=(u,now+900,secrets.token_hex(24))
                return reply('',303,fresh)
            tasks=[] if temp else db.execute("select ticket,title,due,done from staff_tasks where uid=? order by done,due='',due,rowid desc",(u,)).fetchall()
        if temp:return password_page()
        with closing(sqlite3.connect(self.path)) as db:
            panel=workspace(db,self.roles,u,hidden)
            sections=[]
            highlights=overview(db,u)
            if u in self.roles:
                sections.append(('assignment','تكليفي',assignment_view.render(db,self.roles,u,FIELDS)))
                if u in ('byc33','byc22'):sections.append(('campus','حسابات البوابة',campus_admin_view(db,u,hidden)))
                if u in ('byc22','byc34','byc2'):sections.append(('exams','الاختبارات',exam_view(db,u,hidden)))
                if u in STUDY_ROLES:sections.append(('study','الملف الأكاديمي',study_view(db,u,hidden)))
                if u in ('byc4','byc33'):sections.append(('leads','الاستفسارات',lead_view(db,u,hidden)))
                if u in ADM_ROLES:sections.append(('admission','القبول والتسجيل',adm_view(db,u,hidden)))
                if u in ('byc1','byc9','byc12'):sections.append(('fees','الرسوم والصندوق',fees_view(db,u,hidden)))
                if u in ('byc1','byc9','byc12'):sections.append(('vouchers','سندات الصرف',voucher_view(db,u,hidden)))
                if u in ('byc9','byc12'):sections.append(('match','مطابقة الفواتير',match_view(db,u,hidden)))
                sections.append(('orders','طلبات الشراء',po_view(db,self.roles,u,hidden)))
                sections.append(('sector','سجل القطاع',sector_view(db,u,hidden)))
                if u=='byc13':sections.append(('gate','البوابة',gate_view(db,u,hidden)))
                if u in ('byc9','byc11'):sections.append(('stock','المخزون',stock_view(db,u,hidden)))
            pages=''.join(f'<div class=view id={k}>{content}</div>' for k,label,content in sections)
            shortcuts=''.join(f'<a href="#{k}">{label}</a>' for k,label,_ in sections)
        today=datetime.now(timezone(timedelta(hours=3))).date().isoformat()
        complete=sum(t[3] for t in tasks)
        late=sum(1 for _,_,due,done in tasks if not done and due and due<today)
        cards=[]
        for ticket,title,due,done in tasks:
            status='مكتملة' if done else 'متأخرة' if due and due<today else 'مفتوحة'
            action,label=('reopen','إعادة فتح') if done else ('finish','إتمام')
            cards.append(f'''<article><b>{html.escape(title)}</b><small>{status} · {due or 'بدون موعد'}</small>
            <form method=post>{hidden}<input type=hidden name=ticket value="{ticket}"><button name=action value="{action}">{label}</button></form></article>''')
        role=self.roles.get(u,['حساب موظف'])[0]
        with closing(sqlite3.connect(self.path)) as db:
            records=db.execute('select title,amount,kind,stage from staff_records where owner=? order by rowid desc',(u,)).fetchall()
            docs=db.execute('select ticket,caption,contents,created from staff_docs where owner=? order by rowid desc',(u,)).fetchall()
        summary=''.join(f'<article>{html.escape(t)} · {FIELDS[k][2]} {n:,} · {STAGES[state]}</article>' for t,n,k,state in records)
        library=''.join(f'<article><details><summary>{html.escape(t)}</summary><small>{stamp} UTC</small><pre>{html.escape(content)}</pre></details><a href="/staff?file={tid}" download>تنزيل النص ↓</a></article>' for tid,t,content,stamp in docs)
        options=''.join(f'<option value="{html.escape(t)}"></option>' for t in TEMPLATES)
        menu=[('home','الرئيسية'),('work','المعاملات'),('tasks','المهام'),('forms','النماذج'),('files','ملفاتي'),('reports','التقارير'),('account','حسابي')]
        menu[1:1]=[(k,label) for k,label,_ in sections]
        nav=''.join(f'<a href="#{k}">{v}</a>' for k,v in menu)
        hub_link='<a href="/staff/services">نظام معلومات الطلبة</a>' if u in self.roles and u in hub.SCOPES else '<a href="/student-services">عرض خدمات الطلبة</a>'
        if u in self.roles:
            hub_link+='<a href="/staff/trace">سجل يومي</a>'
            if u in operations.STOCK_USERS:hub_link+='<a href="/staff/trace?view=stock">تتبّع الأصناف</a>'
        nav+=hub_link
        shortcuts=hub_link+shortcuts
        active=''.join(f'.shell:has(#{k}:target) a[href="#{k}"]' + '{background:#f3dba5;color:#372611}' for k,v in menu)
        return reply(f'''<style>{active}</style><div class=shell><aside><strong>مدار 360</strong><small>كلية بلقيس اليمن</small>
        <nav>{nav}</nav>{logout}</aside><div class=surface>
        <header><b>{html.escape(role)} · <bdi>{u}</bdi></b><small>بيئة مراجعة · استخدم بيانات اختبار فقط</small></header>
        <div class=view id=home><h1>الرئيسية</h1><small>ملخص التكليف الحالي · {today}</small>
        <div class=metrics><a href="#tasks">مهام مفتوحة<b>{len(tasks)-complete}</b></a><a href="#tasks">متأخرة<b>{late}</b></a><a href="#work">معاملاتي<b>{len(records)}</b></a><a href="#files">ملفاتي<b>{len(docs)}</b></a></div>
        {highlights}<h2>آخر المعاملات</h2>{''.join(f'<article>{html.escape(t)} · {STAGES[state]}</article>' for t,n,k,state in records[:4]) or '<p>لا توجد معاملات محفوظة لهذا التكليف.</p>'}
        <div class=links>{shortcuts}<a href="#work">معاملة جديدة</a><a href="#forms">إنشاء مستند</a><a href="#tasks">متابعة المهام</a></div>
        <a href="/preview" target="_blank" rel="noopener">استعراض الوحدات التسع ببيانات تجريبية ↗</a> · <a href="/campus" target="_blank" rel="noopener">بوابة الطالب والمحاضر ↗</a></div>
        {pages}<div class=view id=work>{panel}</div>
        <div class=view id=tasks><h2>مهامي الشخصية</h2>
        <p>مفتوحة {len(tasks)-complete} · منها متأخرة {late} · مكتملة {complete}</p>
        <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
        <label>عنوان المهمة<input name=title required maxlength=160></label>
        <label>تاريخ الاستحقاق (اختياري)<input type=date name=due></label>
        <button name=action value=add>إضافة مهمة</button></form>
        {''.join(cards) or '<p>لا توجد مهام بعد.</p>'}</div>
        <div class=view id=forms><h2>مكتبة النماذج</h2><p>اختر عنوانًا من الفهرس أو اكتب عنوانك. يُحفظ المستند النصي في «ملفاتي» لهذا الحساب فقط.</p>
        <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
        <label>اسم النموذج<input name=title list=catalog required maxlength=160 placeholder="ابحث باسم النموذج"></label><datalist id=catalog>{options}</datalist>
        <label>نص المستند<textarea name=contents rows=8 maxlength=1800 required placeholder="الجهة المعنية، الموضوع، التفاصيل، المطلوب"></textarea></label>
        <button name=action value=document>حفظ في ملفاتي</button></form>
        <details><summary>الفهرس · {len(TEMPLATES)}</summary>{''.join('<article>'+html.escape(t)+'</article>' for t in TEMPLATES)}</details></div>
        <div class=view id=files><h2>ملفاتي</h2><a href="#forms">إنشاء مستند جديد</a>{library or '<p>لم تحفظ أي مستند هنا بعد.</p>'}</div>
        <div class=view id=reports><h2>تقرير التكليف</h2><p>المهام المكتملة {complete} من {len(tasks)} · المتأخرة {late}</p>
        <h3>سجل المعاملات</h3>{summary or 'لا توجد معاملات.'}</div>
        <div class=view id=account><h2>إعدادات الحساب</h2><details><summary>تغيير كلمة المرور</summary>{form}</details>{logout}</div>
        </div></div>''')

def start():
    os.chdir(Path(__file__).resolve().parent)
    os.umask(0o077)
    host = os.environ['RENDER_EXTERNAL_HOSTNAME']
    if not re.fullmatch(r'[a-z0-9-]+\.onrender\.com',host):
        raise RuntimeError('Use the managed Render hostname')
    passwords = {r+'-demo': os.environ.pop('TRIAL_'+r.upper()) for r in ROLES}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        from vault_state import State
        state=State(root)
        fresh=not state.load()
        if fresh:
            initialize(root,passwords)
        mutex=threading.Lock()
        passwords.clear()
        auth = server.PortalAuth(root/'data/auth.sqlite3')
        if fresh:
            from institutional import provision
            provision(auth,os.environ.pop('TRIAL_ADMIN'))
        if not auth.verify()[0]:raise RuntimeError('Invalid audit chain')
        def read(n):
            return json.loads(Path(n+'_DEMO.json').read_text(encoding='utf8'))
        tasks = server.Academic(root/'data/review.sqlite3',read('PILOT_GRANTS_R53B'),
           connected_grants=read('CONNECTED_GRANTS_R53C'),attendance_grants=read('ATTENDANCE_GRANTS_R55'),
           grade_grants=read('GRADE_GRANTS_R55B'))
        from programs import extend_catalog
        migrated=extend_catalog(tasks)
        p=root/'tls/local-ca'
        with server.make_secure_server(tasks,auth,layout_admins=['madar-admin'],account_admins=['madar-admin'],ssl_context=tls_context(p/'cert.pem',p/'key.pem')) as inner:
            if fresh or migrated:state.save()
            seed=os.environ.pop('STAFF_PROOFS','')
            staff=Staff(root/'data/auth.sqlite3',state,seed) if seed else None
            if staff:staff.end_core_session=inner.end_browser_session
            ctx=ssl.create_default_context(cafile=str(p/'ca.pem'))
            threading.Thread(target=inner.serve_forever,daemon=True).start()
            class Gateway(BaseHTTPRequestHandler):
                def log_message(self,*args): pass
                def setup(self):
                    super().setup()
                    self.connection.settimeout(15)
                def forward(self):
                    if self.path=='/healthz' and self.command=='GET':
                        self.send_response(200 if state.ready else 503)
                        self.end_headers()
                        self.wfile.write(b'madar-demo-ready' if state.ready else b'madar-storage-unavailable')
                        return
                    if self.headers.get_all('Host')!=[host] or self.headers.get('X-Forwarded-Proto')!='https':
                        return self.send_error(403)
                    if not self.path.startswith('/') or self.path.startswith('//') or self.headers.get('Transfer-Encoding'):
                        return self.send_error(400)
                    if self.command=='GET':
                        route,sep,query=self.path.partition('?')
                        if route.rstrip('/') in (operations.PUBLIC,operations.STAFF,operations.CAMPUS,hub.PUBLIC,hub.PRIVATE,'/login','/staff','/campus','/campus/tour','/campus/tour/download','/campus/student-sample','/campus/lecturer-sample') and (not sep or query=='utm_source=chatgpt.com'):
                            self.path=route.rstrip('/')
                        if self.path in CAMPUS_FONTS:
                            font=CAMPUS_FONTS[self.path]
                            self.send_response(200)
                            self.send_header('Content-Type','font/woff2')
                            self.send_header('Content-Length',str(len(font)))
                            self.send_header('Cache-Control','public, max-age=86400')
                            self.send_header('X-Content-Type-Options','nosniff')
                            self.end_headers()
                            self.wfile.write(font)
                            return
                    if self.path in preview_routes.ROUTES:
                        return preview_routes.serve(self)
                    if not state.ready:return self.send_error(503)
                    body=None
                    headers={'Cookie':self.headers.get('Cookie','')}
                    if self.command=='POST':
                        if self.headers.get_all('Origin')!=['https://'+host]:
                            return self.send_error(403)
                        lengths=self.headers.get_all('Content-Length',[])
                        if len(lengths)!=1 or not re.fullmatch('[0-9]{1,7}',lengths[0]) or int(lengths[0])>2000000:
                            return self.send_error(413)
                        body=self.rfile.read(int(lengths[0]))
                        if len(body)!=int(lengths[0]):return self.send_error(400)
                        headers['Origin']='https://127.0.0.1:'+str(inner.server_port)
                        headers['Content-Type']=self.headers.get('Content-Type','')
                        for k in self.headers:
                            if k.lower().startswith(('x-csrf','x-madar-')):headers[k]=self.headers[k]
                    if staff and (self.path.partition('?')[0] in ('/login',signin.SETUP,operations.STAFF,operations.PUBLIC,hub.PUBLIC,hub.PRIVATE) or self.path in ('/staff','/login','/campus') or self.path.startswith(('/campus/','/campus?','/staff?file=','/staff?admit='))) and staff.handle(self,body):return
                    if staff and self.path=='/login' and body is not None:
                        # The core authenticates its own accounts. Never send a lesson or role selector.
                        login_args=parse_qs(body.decode(),strict_parsing=True,errors='strict')
                        body=urlencode({'user':login_args['user'][0].strip(),'password':login_args['password'][0]}).encode()
                    c=http.client.HTTPSConnection('127.0.0.1',inner.server_port,context=ctx,timeout=20)
                    try:
                        c.request(self.command,self.path,body,headers)
                        r=c.getresponse()
                        data=r.read()
                        if self.command=="POST" and r.status<400:
                            try:state.save()
                            except Exception:
                                print('Durability failure; writes suspended',flush=True)
                                return self.send_error(503)
                        self.send_response(r.status)
                        for k,v in r.getheaders():
                            if k.lower() not in ('server','date','connection','transfer-encoding'):
                                self.send_header(k,str(len(data)) if k.lower()=='content-length' else v)
                        if staff and self.command=='POST' and self.path=='/login' and r.status==303 and r.getheader('Set-Cookie','').startswith(signin.CORE+'='):
                            signin.switch(staff,self,signin.CORE)
                        self.send_header('Strict-Transport-Security','max-age=86400')
                        self.end_headers()
                        self.wfile.write(data)
                    finally:c.close()
                def process(self):
                    # Public static pages cannot read session or database state.
                    if self.command=='GET' and self.path in preview_routes.ROUTES:
                        return self.forward()
                    with mutex:self.forward()
                do_GET=do_POST=process
            with ThreadingHTTPServer(('0.0.0.0',int(os.environ['PORT'])),Gateway) as service:
                print("MADAR trial ready",flush=True)
                service.serve_forever()

if __name__=='__main__':start()

