"""MADAR student services. The public route creates a fresh SQLite example on each request."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html import escape
import os
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.parse import parse_qs, urlencode

import hub_grades
import hub_reports
import hub_lectures

ROOT=Path(__file__).resolve().parent
PUBLIC='/student-services'
PRIVATE='/staff/services'
GROUPS={'all':'الكل','accounts':'حسابات الطلبة','reports':'التقارير','setup':'التهيئة الأكاديمية','admission':'القبول والتسجيل'}
# Each entry names an actual capability. Sample routing never looks up a staff cookie.
SERVICES={
    'details':('admission','تفاصيل درجات المقرر','راجع درجات كل طالب موزّعة على بنود التقييم.','marks','byc34 byc2','علامات المواد التفصيلية'),
    'success':('admission','مؤشر النجاح','قارن نسب النجاح في النتائج المعتمدة حسب المقرر.','chart','byc34 byc2','نسبة احصائيات تقارير معدلات'),
    'current':('admission','رصد الفصل الحالي','أدخل درجات مجموعة من الطلاب واحفظها معًا.','edit','byc34','تقييم ادخال علامات درجات ترم اختبارات'),
    'semester':('reports','كشف الدرجات الفصلي','استعرض النتائج الجماعية وتفاصيل كل طالب.','table','byc34 byc2','علامات الطلاب الفصلية الجماعية كشف معدلات'),
    'lectures':('setup','جلسات المحاضرات','افتح محاضرة من الجدول وتابع وقتها وكشف الحضور.','lecture','byc22','فتح محاضرات قاعة حضور QR رمز الجلسة'),
    'missing':('reports','الدرجات الناقصة','حدّد الطلاب الذين لم تُرصد درجاتهم بعد.','alert','byc34','علامات رصد الطلاب لم تدخل نواقص'),
    'past':('admission','رصد الفصول السابقة','راجع بيانات فصل سابق وأكمل الدرجات المتاحة للرصد.','history','byc34','ادخال علامات درجات قديمة لفصل سابق'),
    'access':('accounts','حسابات البوابة','راجع آلية التفعيل وحدود الوصول إلى البوابة.','id','byc33 byc22','المحاضرين الطالب التفعيل حساب الطلاب'),
    'period':('setup','الفصل النشط','حدّد السنة والفصل المرجعيين لرصد الدرجات.','calendar','byc22','اعدادات الفصل الحالي تقويم العام'),
    'intake':('admission','متابعة القبول والتسجيل','راجع الملف والوثائق وأكمل تسجيل الطالب.','file','byc33','استمارة طلب القيد'),
    'review':('reports','مراجعة النتائج','انتقل إلى كشف الاختبارات للإحالة والاعتماد.','file','byc2 byc34','اعتماد عميد اختبارات كنترول'),
    'schedule':('setup','إعداد الجدول','أضف المقررات والمحاضرات وفق تكليفات التدريس.','calendar','byc22','جدولة محاضر قاعة مقرر')
}
REDIRECTS={'intake':'admission','schedule':'study','review':'exams'}
SCOPES={u for record in SERVICES.values() for u in record[4].split()}
SAMPLE_MODES=tuple(k for k in SERVICES if k not in REDIRECTS and k!='period')
TOOLS={'grades':('current','past'),'lecture':('lectures',),'period':('period',)}

def init(db):
    db.execute("""create table if not exists hub_period(
        rev integer primary key,yr integer not null,term integer not null check(term in (1,2)),
        actor text not null,ticket text not null unique,stamp text default(datetime('now','+3 hours')))""")
    hub_grades.init(db)
    hub_lectures.init(db)

def current(db):
    row=db.execute('select yr,term,rev from hub_period order by rev desc limit 1').fetchone()
    return (row[:2],row[2]) if row else (None,0)

def period_save(db,u,ticket,f):
    val=lambda k:f.get(k,[''])[0]
    if u!='byc22' or val('op')!='set':return 'تحديد الفترة من صلاحيات الشؤون الأكاديمية فقط.'
    pick=val('choice')
    if not re.fullmatch(r'20[0-9]{2}-[12]',pick):return 'اختر فصلًا من الخطة الدراسية.'
    pair=tuple(map(int,pick.split('-')))
    old,revision=current(db)
    if val('rev')!=str(revision) or db.execute('select 1 from hub_period where ticket=?',(ticket,)).fetchone():return 'تغيّر الفصل أو سبق حفظ الطلب. حدّث الصفحة.'
    if old==pair:return 'هذا الفصل نشط بالفعل.'
    if old and pair<old:return 'لا يمكن إعادة فتح فصل سابق بهذه الطريقة. استخدم مسار الفصول السابقة.'
    if not db.execute('select 1 from study_course where yr=? and term=? limit 1',pair).fetchone():return 'الفصل غير متاح في الجدول.'
    if val('confirm')!='1':return 'راجع الفترة وأكّد الاختيار أولًا.'
    db.execute('insert into hub_period(yr,term,actor,ticket) values(?,?,?,?)',(*pair,u,ticket))

def period_label(period):
    return f'<bdi>{period[0]} / {period[0]+1}</bdi> · الفصل '+('الأول' if period[1]==1 else 'الثاني') if period else 'لم يُحدَّد الفصل بعد'

def period_panel(db,ctx):
    old,rev=current(db)
    choices=db.execute('select distinct yr,term from study_course order by yr,term').fetchall()
    items=''.join(f'<option value="{y}-{t}">{y} / {y+1} · الفصل {t}</option>' for y,t in choices if not old or (y,t)>old)
    form=f'''<form method="post" action="{PRIVATE}" class="filters">{ctx["hidden"]}
        <input type="hidden" name="ticket" value="{secrets.token_hex(16)}">
        <input type="hidden" name="view" value="period"><input type="hidden" name="action" value="period">
        <input type="hidden" name="op" value="set"><input type="hidden" name="rev" value="{rev}">
        <label>فصل دراسي متاح<select name="choice" required><option value="">اختر الفترة</option>{items}</select></label>
        <label class="check"><input type="checkbox" name="confirm" value="1" required> راجعت الفصل وفهمت أثر الانتقال</label>
        <button>اعتماد الفترة للرصد</button></form>''' if items else '<p>أضف مقررًا لفترة جديدة في <a href="/staff#study">الملف الأكاديمي</a> أولًا.</p>'
    log=''.join(f'<div class="line"><b>{period_label((yr,term))}</b><bdi>{stamp} · {escape(actor)}</bdi></div>' for yr,term,stamp,actor in db.execute('select yr,term,stamp,actor from hub_period order by rev desc limit 20'))
    return '<section class="box"><h2>تحديد الفترة الدراسية</h2><p>يصبح الفصل المختار مرجعًا للكنترول. يظل رصد الفصول الأقدم منفصلًا وتبقى النتائج المعتمدة مغلقة. لا يمكن الرجوع إلى فصل أقدم من هنا.</p>'+form+'</section><section class="box"><h2>سجل تغيير الفترة</h2>'+(log or 'لا توجد تغييرات.')+'</section>'

def sample(db,setup):
    for fn in setup:fn(db)
    init(db)
    db.execute("insert into hub_period(yr,term,actor,ticket) values(2026,1,'sample','sample')")
    people=['ST-905','ST-906','ST-907','ST-908','ST-909','ST-910']
    for i,student in enumerate(people):
        program='BYC-SP-01' if i<4 else 'BYC-SP-02'
        for yr in (2026,2025):
            db.execute("insert into adm_trial(student,yr,program,track,level,docs,photos,stage) values(?,?,?,?,1,'original,copy,identity',8,'approved')",
                       (student,yr,program,'transfer' if i==3 else 'first'))
    specs=[
        (1,2026,1,'RT-101','مبادئ الرعاية التنفسية',3,'approve',[86,75,46,91]),
        (2,2026,1,'RT-102','المهارات السريرية',2,'approve',[92,84,70,78]),
        (3,2026,1,'RT-103','فسيولوجيا التنفس',2,'draft',[82,69,None,None]),
        (4,2025,2,'RT-099','أساسيات العلوم الصحية',2,'return',[88,74,None,71]),
        (5,2026,1,'PH-101','مدخل إلى الصيدلة',3,'approve',[90,84])]
    for cid,yr,term,code,title,credits,status,marks in specs:
        program,teacher,roster=('BYC-SP-02','LE-092',people[4:]) if cid==5 else ('BYC-SP-01','LE-091',people[:4])
        db.execute("insert into study_course values(?,?,?,1,?,?,?,?,?)",(cid,yr,program,term,code,title,credits,teacher))
        for student,score in zip(roster,marks):
            db.execute('insert into study_roster values(?,?)',(cid,student))
            if score is not None:db.execute('insert into study_score values(?,?,?)',(cid,student,score))
        db.execute('insert into study_class values(?,?,?,?,?,?)',(cid+20,cid,f'{yr}-12-{cid+10}',540,630,'EX-1'))
        db.execute('insert into exam_trial values(?,?,?,3)',(cid,cid+20,status))
    for lid,cid,day,room in [(1,1,'2026-10-04','A-01'),(2,2,'2026-10-05','LAB-2'),(3,3,'2026-12-03','A-02'),(4,5,'2026-11-21','LAB-1'),(5,4,'2025-10-01','A-02')]:
        db.execute('insert into study_class values(?,?,?,480,570,?)',(lid,cid,day,room))
        if lid==3:continue
        actor=('LE-092-' if cid==5 else 'LE-091-')+day[:4]
        db.execute('insert into hub_lecture(lesson,opened,opened_by,closed,closed_by,rev) values(?,?,?,?,?,2)',(lid,day+' 08:00:00',actor,day+' 09:28:00',actor))
        for i,(st,) in enumerate(db.execute('select student from study_roster where course=?',(cid,))):
            db.execute('insert into study_mark values(?,?,?)',(lid,st,'بعذر' if lid==2 and i==0 else 'غائب' if i==2 else 'حاضر'))
    hub_grades.seed_demo(db)

@lru_cache(maxsize=48)
def qr_link(lesson):
    """An identifier for navigation only. The viewer must still sign in to see their own schedule."""
    host=os.environ.get('RENDER_EXTERNAL_HOSTNAME','')
    if not re.fullmatch(r'[a-z0-9-]+[.]onrender[.]com',host) or not str(lesson).isdigit():return ''
    try:from reportlab.graphics.barcode.qrencoder import QRCode,QRErrorCorrectLevel
    except ImportError:return ''
    url=f'https://{host}/campus?lesson={int(lesson)}#l{int(lesson)}'
    qr=QRCode(None,QRErrorCorrectLevel.M)
    qr.addData(url)
    qr.make()
    size=qr.getModuleCount()
    path=''.join(f'M{col+4},{row+4}h1v1h-1z' for row in range(size) for col in range(size) if qr.isDark(row,col))
    return f'<a href="{url}" aria-label="فتح المحاضرة في البوابة"><svg role="img" aria-label="رمز رابط المحاضرة" width="164" height="164" style="max-width:100%;height:auto" viewBox="0 0 {size+8} {size+8}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/><path d="{path}" fill="#18140e"/></svg></a><small>لفتح جدولك بعد تسجيل الدخول. المسح وحده لا يثبت الحضور.</small>'

def permitted(user,demo):
    if demo:return list(SAMPLE_MODES)
    return [k for k,v in SERVICES.items() if user in v[4].split()]

def norm(s):
    return ' '.join(re.sub(r'[\u0640\u064b-\u065f\u0670]','',s.lower()).translate(str.maketrans('إأآةى','اااهي')).split())

def parse(path):
    if len(path)>2500:raise ValueError()
    parsed=parse_qs(path.partition('?')[2],max_num_fields=24,errors='strict',keep_blank_values=True)
    if any(len(v)!=1 or len(v[0])>120 or any(ord(c)<32 for c in v[0]) for v in parsed.values()):raise ValueError()
    return {k:v[0].strip() for k,v in parsed.items()}

def url(base,**params):
    query=urlencode({k:v for k,v in params.items() if v})
    return base+('?' + escape(query) if query else '')

def answer(h,content='',status=200,location=None,nonce=None):
    data=content.encode('utf-8')
    h.send_response(status)
    h.send_header('Content-Type','text/html; charset=utf-8')
    h.send_header('Content-Length',str(len(data)))
    h.send_header('Cache-Control','no-store')
    scripts="script-src 'nonce-"+nonce+"'; " if nonce else ""
    h.send_header('Content-Security-Policy',scripts+"default-src 'none'; style-src 'unsafe-inline'; font-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
    h.send_header('Referrer-Policy','same-origin')
    h.send_header('Strict-Transport-Security','max-age=86400')
    h.send_header('X-Content-Type-Options','nosniff')
    if location:h.send_header('Location',location)
    h.end_headers()
    h.wfile.write(data)
    return True

_PATHS={
    'marks':'M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM8 8l1.5 1.5L12 7m2 1h2M8 14h8M8 17h5',
    'chart':'M3 4v16h18M7 16v-3m5 3V9m5 7v-6M6 8l5-4 5 2 4-4m-3 0h3v3',
    'edit':'M13 4H6a3 3 0 0 0-3 3v11a3 3 0 0 0 3 3h11a3 3 0 0 0 3-3v-6M16 5l3 3M9 15l1-4 8-8a2.1 2.1 0 0 1 3 3l-8 8-4 1Z',
    'table':'M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM3 9h18M3 15h18M9 9v12m6-12v12',
    'lecture':'M5 14V4h16v12H11M9 8h8M9 11h4M12 21l-2-3H5a3 3 0 0 0-3 3M8.5 13a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM18 16v5',
    'alert':'M12 8v5m0 3.3v.2M10 4a2.3 2.3 0 0 1 4 0l8 14a2 2 0 0 1-2 3H4a2 2 0 0 1-2-3Z',
    'history':'M3 5v5h5M3 10a9 9 0 1 1 1 7m8-10v6l4 2',
    'id':'M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm10 5h5m-5 4h3m-6-3a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM5 16q4-5 8 0',
    'calendar':'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm2-3v6m10-6v6M3 11h18m-14 4h2m6 0h2',
    'file':'M5 3h6l3 3h6a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 3-2ZM2 10h20m-8 6h4',
    'search':'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2.3 5.2L21 21',
    'arrow':'M20 12H4m7-7-7 7 7 7',
    'print':'M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6Zm11-3h1',
}
def icon(key):
    return f'<svg class="icon" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{_PATHS[key]}"/></svg>'

@lru_cache(maxsize=1)
def brand():
    # Reuse the college artwork already embedded in the offline walkthrough.
    tour=(ROOT/'campus-tour.html').read_text(encoding='utf8')
    src=re.search(r'<img [^>]*src="(data:image/svg[+]xml;base64,[a-zA-Z0-9+/=]+)"',tour)
    return '<img width="118" height="42" alt="كلية بلقيس اليمن" src="'+src[1]+'">' if src else ''

@lru_cache(maxsize=1)
def css():
    return (ROOT/'student_hub.css').read_text(encoding='utf8')

ART='''<svg aria-hidden="true" class="art" viewBox="0 0 372 188" fill="none">
<defs><linearGradient id="silk" x2="0.8" y2="1"><stop stop-color="#ffeaad"/><stop offset="1" stop-color="#bc873e"/></linearGradient>
<linearGradient id="fold"><stop stop-color="#8b5a2d"/><stop offset=".5" stop-color="#d79942"/><stop offset="1" stop-color="#ffe6a1"/></linearGradient></defs>
<g stroke="#f1bd68" stroke-opacity=".3">
<ellipse cx="167" cy="95" rx="150" ry="60" transform="rotate(-17 167 95)"/>
<ellipse cx="167" cy="95" rx="142" ry="70" transform="rotate(19 167 95)"/>
<circle cx="165" cy="96" r="104"/><circle cx="165" cy="96" r="88" stroke-dasharray="3 7"/></g>
<g fill="#f5ce86"><circle cx="40" cy="145" r="3"/><circle cx="284" cy="61" r="3"/><path d="m270 134 2-7 2 7 7 2-7 2-2 7-2-7-7-2ZM67 43l2-8 2 8 8 2-8 2-2 8-2-8-8-2Z"/></g>
<path d="m111 81 108-1v29q-50 46-108 1Z" fill="url(#fold)"/>
<path d="m79 69 85-33 86 33-86 34Z" fill="url(#silk)"/>
<path d="m79 69 85 34 86-34v6l-86 34-85-34Z" fill="#86592e"/>
<path d="m164 69 64 9v35" stroke="#794721" stroke-width="3"/><circle cx="164" cy="69" r="5" fill="#794721"/>
<path d="m228 108-4 19h9Z" fill="#ffe8ae"/><circle cx="228" cy="106" r="4" fill="#ffedc1"/>
<path d="M84 127q39-9 79 16 32-24 80-16l5 19q-45-8-85 10-41-18-84-10Z" fill="#b38245"/>
<path d="M84 122q39-9 79 16 32-24 80-16l3 18q-44-7-83 12-41-20-82-12Z" fill="url(#silk)"/>
<path d="M163 138v14m-70-23q34-4 63 13m13 0q27-17 65-13" stroke="#a87037" stroke-width="1.5"/></svg>'''

# No user content is interpolated into the script.
SCRIPT="""document.addEventListener('click',e=>{
 if(e.target.closest('[data-print]'))window.print()
});
document.addEventListener('input',e=>{
 if(!e.target.matches('input.mark'))return;
 const tr=e.target.closest('tr'), fields=[...tr.querySelectorAll('.mark')];
 tr.querySelector('output').value=fields.every(x=>x.value!==''&&x.validity.valid)?fields.reduce((a,x)=>a+Number(x.value),0):'—'
});
// Leave native tables usable without JavaScript. Repeat the column names visually on small screens.
for(const box of document.querySelectorAll('.table-wrap')){
 box.tabIndex=0;
 const table=box.querySelector(':scope > table');
 if(!table||!table.tHead||!table.tBodies.length)continue;
 const labels=Array.from(table.tHead.rows[0].cells,head=>Array.from(head.childNodes,n=>n.textContent.trim()).join(' '));
 for(const row of table.tBodies[0].rows){
  if(row.cells.length!==labels.length)continue;
  for(const [i,cell] of Array.from(row.cells).entries()){
   const data=document.createElement('div'),label=document.createElement('span');
   data.className='cellData'; label.className='cellLabel';
   label.textContent=labels[i]; label.setAttribute('aria-hidden','true');
   while(cell.firstChild)data.append(cell.firstChild);
   cell.append(label,data);
  }
  row.classList.add('record');
 }
 box.classList.add('stackable');
}
const unfolded=new Set();
window.addEventListener('beforeprint',()=>{
 for(const d of document.querySelectorAll('details[data-report]:not([open])')){
  d.open=true;unfolded.add(d)
 }
});
window.addEventListener('afterprint',()=>{for(const d of unfolded)d.open=false;unfolded.clear()});
document.querySelectorAll('[data-print]').forEach(el=>{el.hidden=false});
for(const form of document.querySelectorAll('form.filters')){
 form.addEventListener('change',e=>{
  if(['program','level','yr','term'].includes(e.target.name)&&form.elements.namedItem('course'))form.elements.namedItem('course').value='';
  if(['yr','term'].includes(e.target.name)&&form.elements.namedItem('program')&&form.elements.namedItem('track'))form.elements.namedItem('program').value='';
 });
}
"""

def document(ctx,body,title,nonce):
    demo,base=ctx['demo'],ctx['base']
    account=('<a href="/campus">بوابة الطالب والمحاضر</a><a class="btn" href="/login">دخول الموظفين</a>' if demo else
             f'<a href="/staff">مساحة الموظف</a><form action="/staff" method="post">{ctx["hidden"]}<button class="btn" name="logout" value="1">خروج</button></form>')
    if ctx.get('portal'):
        account=f'<a href="/campus">بوابتي الأكاديمية</a><form action="/campus" method="post">{ctx["hidden"]}<button class="btn" name="op" value="logout">خروج</button></form>'
    term='بتوقيت صنعاء' if ctx.get('trace') else period_label(ctx['period'])
    role='عرض تفاعلي · بيانات افتراضية' if demo else escape(ctx['role'])+' · بيئة مراجعة'
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
    <title>{escape(title)} | مدار 360</title><style>{css()}{ctx.get('extra_style','')}</style></head><body>
    <a href="#main" class="skip">انتقل إلى المحتوى</a>
    <header><div class="wrap head"><a class="brand" href="{base}">{brand()}<b>مدار 360</b></a>
    <nav class="tools" aria-label="روابط النظام">{account}</nav></div></header>
    <main id="main" class="wrap"><div class="context"><span class="scope">{role}</span>
    <span class="term">{icon('calendar')} {term}</span></div>{body}</main>
    <footer class="wrap"><span>مدار 360 · كلية بلقيس اليمن للعلوم الصحية والتكنولوجيا</span>
    <span>{'هذه العينة منفصلة عن حسابات الكلية ولا تحفظ أي تغيير.' if demo else 'بيئة المراجعة · استخدم بيانات اختبار فقط.'}</span></footer>
    <script nonce="{nonce}">{SCRIPT}</script></body></html>'''

def home(ctx):
    base=ctx['base']
    public=ctx['demo']
    services=permitted(ctx['user'],public)
    groups=['all']+[g for g in GROUPS if g!='all' and any(SERVICES[k][0]==g for k in services)]
    group=ctx['params'].get('group','all')
    q=ctx['params'].get('q','')
    if group not in groups:group='all'
    query=norm(q).split()
    cards=[]
    for key in services:
        group_id,label,description,glyph,_,keywords=SERVICES[key]
        if group not in ('all',group_id):continue
        words=norm(' '.join((label,description,keywords,GROUPS[group_id])))
        if not all(word in words for word in query):continue
        href='/staff#'+REDIRECTS[key] if key in REDIRECTS else url(base,view=key)
        cards.append(f'''<a class="service" href="{href}"><div class="line"><span class="symbol">{icon(glyph)}</span>
           <span class="sub">{GROUPS[group_id]}</span></div><h3>{label}</h3><p>{description}</p>
           <span class="go">فتح الخدمة {icon('arrow')}</span></a>''')
    tabs=''.join(f'<a href="{url(base,group=g if g!="all" else "",q=q)}"'+
                 (' aria-current="page"' if g==group else '')+f'>{GROUPS[g]}</a>' for g in groups)
    reset=f'<a class="reset" href="{base}">مسح البحث</a>' if q else ''
    querymsg=' · نتائج «'+escape(q)+'»' if q else ''
    helptext=('اختر خدمة لاستعراض بيانات تجريبية دون تعديل سجلات الكلية.' if public else
              'تظهر الخدمات التي يتيحها تكليفك الحالي. اختر تصنيفًا أو ابحث باسم الخدمة.')
    body=f'''<section class="hero">{ART}<div class="heroText"><h1>نظام معلومات الطلبة</h1><p>{helptext}</p>
        <form class="search" action="{base}" method="get" role="search">{icon('search')}
        <input name="group" type="hidden" value="{group}">
        <input name="q" type="search" aria-label="البحث في الخدمات" placeholder="ابحث عن خدمة أو تقرير…" value="{escape(q)}" maxlength="90">
        <button>بحث</button></form></div></section>
        <nav class="categories" aria-label="تصنيف الخدمات">{tabs}</nav>
        <div class="line sectionLabel"><h2>الخدمات{querymsg} <span class="number">{len(cards)}</span></h2>{reset}</div>'''
    if cards:body+='<div class="serviceGrid">'+''.join(cards)+'</div>'
    else:body+=f'<section class="box"><p>لم نجد خدمة تطابق البحث ضمن هذا التصنيف.</p><a class="btn" href="{base}">كل الخدمات</a></section>'
    if not public and not ctx['period'] and ctx['user'] in ('byc22','byc34'):
        body+='<p class="notice">حدّدوا الفترة الأكاديمية من حساب الشؤون الأكاديمية لتفعيل الرصد حسب الفصل.</p>'
    if public:body+='<div class="journey"><b>من الاستفسار حتى النتيجة</b><a href="/operations">متابعة العمليات والأصناف</a><a href="/campus/tour">استعرض رحلة الطالب في تسعة أدوار ←</a></div>'
    return body

def access(db,ctx):
    if ctx['demo']:
        return '''<section class="box"><h2>حساب الطالب</h2><p>يظهر حساب الطالب للقبول والتسجيل بعد اعتماد الملف السنوي. يستطيع الطالب رؤية جدوله وحضوره ونتائجه المعتمدة وكشف حسابه.</p>
          <a href="/campus/student-sample" class="btn">استعراض بوابة الطالب</a></section>
          <section class="box"><h2>حساب المحاضر</h2><p>يُربط الحساب بمقررات التكليف والسنة الدراسية. عند تعدد التكليفات المستقلة، يخصص لكل تكليف رمز منفصل.</p>
          <a href="/campus/lecturer-sample" class="btn">استعراض بوابة المحاضر</a></section>
          <p class="notice">رمز التفعيل صالح لأول استخدام خلال 30 دقيقة. يصدره الموظف المختص بعد التحقق من هوية المستلم.</p>'''
    return '<section class="box">'+ctx['admin'](db,ctx['user'],ctx['hidden']).replace('<form method="post">','<form method="post" action="/staff">')+'</section>'

def view(db,ctx):
    mode=ctx['mode']
    if not mode:return home(ctx)
    if mode in ('success','semester','missing'):return hub_reports.render(db,ctx)
    if mode in ('details','current','past'):return hub_grades.render(db,ctx)
    if mode=='access':return access(db,ctx)
    if mode=='lectures':return hub_lectures.render(db,ctx)
    if mode=='period':return period_panel(db,ctx)
    raise ValueError('Unsupported hub view')

def render(h,db,ctx):
    mode=ctx['mode']
    base=ctx['base']
    if mode and mode not in permitted(ctx['user'],ctx['demo']):
        return answer(h,f'خدمة غير متاحة لهذا الحساب. <a href="{base}">عودة</a>',403)
    if mode in REDIRECTS:return answer(h,'',303,'/staff#'+REDIRECTS[mode])
    title=SERVICES[mode][1] if mode else 'نظام معلومات الطلبة'
    before=''
    if mode:
        before=f'''<nav class="crumb" aria-label="مسار التنقل"><a href="{base}">نظام معلومات الطلبة</a> <span>‹</span>
        <a href="{url(base,group=SERVICES[mode][0])}">{GROUPS[SERVICES[mode][0]]}</a></nav>
        <div class="line title"><h1>{icon(SERVICES[mode][3])}{title}</h1>
        <button class="btn" type="button" data-print hidden>{icon('print')} طباعة</button></div>'''
        if ctx['demo']:before+='<p class="example">مثال للقراءة والتصفية فقط. يتاح الحفظ داخل حساب الموظف المكلّف.</p>'
    if ctx.get('flash'):before+=f'<p class="notice" role="status">{escape(ctx["flash"])}</p>'
    nonce=secrets.token_urlsafe(18)
    return answer(h,document(ctx,before+view(db,ctx),title,nonce),nonce=nonce)

def public(h,body,setup,programs):
    if body is not None:return answer(h,'الاستعراض للقراءة فقط.',405)
    try:q=parse(h.path)
    except ValueError:return answer(h,'طلب غير صالح',400)
    with closing(sqlite3.connect(':memory:')) as db:
        sample(db,setup)
        db.commit()
        db.execute('PRAGMA query_only=ON')
        mode=q.get('view','')
        return render(h,db,dict(user='byc34',base=PUBLIC,period=current(db)[0],mode=mode,params=q,hidden='',
                     demo=True,programs={k:v[0] for k,v in programs.items()}))

def private(app,h,db,u,csrf,key,f,programs,admin):
    if u not in app.roles or u not in SCOPES:return answer(h,'هذا الحساب لا يملك صلاحية الخدمة. <a href="/staff">عودة</a>',403)
    if f is not None:
        if f.get('csrf')!=[csrf]:return answer(h,'انتهت صلاحية الطلب. <a href="/staff/services">عودة</a>',403)
        field=lambda k:f.get(k,[''])[0]
        mode,action,ticket=field('view'),field('action'),field('ticket')
        if mode not in permitted(u,False) or mode not in TOOLS.get(action,()):
            return answer(h,'الإجراء خارج نطاق الحساب.',403)
        if not re.fullmatch('[a-f0-9]{32}',ticket):return answer(h,'معرّف الطلب غير صالح.',400)
        dest={'view':mode}
        if action=='grades' and re.fullmatch('[1-9][0-9]{0,17}',field('course')):dest['course']=field('course')
        with db:
            db.execute('BEGIN IMMEDIATE')
            if action=='grades':error=hub_grades.save(db,u,ticket,f,current(db)[0])
            elif action=='lecture':error=hub_lectures.save(db,u,ticket,f)
            else:error=period_save(db,u,ticket,f)
            if error:
                db.rollback()
                back=url(PRIVATE,**dest)
                return answer(h,f'<title>تنبيه</title><main dir="rtl"><p>{escape(error)}</p><a href="{back}">عودة إلى الخدمة</a></main>',400)
        try:app.state.save()
        except Exception:
            app.failed=True
            return answer(h,'تعذر تأكيد الحفظ. توقفت الكتابة لحماية السجلات.',503)
        app.hub_notice={k:v for k,v in app.hub_notice.items() if k in app.tokens}
        app.hub_notice[key]=(mode,{'period':'حُفظت الفترة الدراسية.','grades':'حُفظت التغييرات في سجل المقرر.','lecture':'حُدّثت حالة الجلسة.'}[action])
        return answer(h,'',303,PRIVATE+'?'+urlencode(dest))
    try:q=parse(h.path)
    except ValueError:return answer(h,'طلب غير صالح',400)
    mode=q.get('view','')
    old,flash=app.hub_notice.pop(key,('', ''))
    return render(h,db,dict(user=u,role=app.roles[u][0],period=current(db)[0],base=PRIVATE,params=q,mode=mode,
                hidden=f'<input type="hidden" name="csrf" value="{csrf}">',demo=False,admin=admin,
                programs={k:v[0] for k,v in programs.items()},qr=qr_link,flash=flash if mode==old else ''))
