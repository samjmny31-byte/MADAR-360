"""Presentation-only settings; no authorization changes. Audited in auth DB."""
import json
from html import escape
from contextlib import closing
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict, ROOT
from unified_workspace_r53 import modules

FINANCE=[('studentRows','حسابات الطلاب'),('planRows','الأقساط والاستحقاقات'),('planMaker','إعداد خطة الأقساط'),('linkedMaker','الرسوم والسداد واستلام المخزون'),('linkedRows','القيود المرتبطة'),('assetRows','الأصول والإهلاك التقديري'),('vendorRows','ذمم الموردين'),('capitalRows','الأصول المؤهلة للرسملة'),('opsMaker','سداد الموردين والرسملة والإهلاك'),('maker','الفترات ومسودة القيد والصرف'),('journals','القيود اليومية'),('balances','أرصدة الحسابات'),('recMaker','إعداد المطابقة النقدية'),('recs','سجل المطابقات'),('periodRows','الفترات والإقفال')]
BRANCHES={'/dashboard':[('/dashboard#glass-inbox','صندوق المتابعة'),('/dashboard#workdesk','مركز خدمات التكليف')],'/':[('/#rows','مهامي المؤسسية'),('/#query','البحث والتصفية'),('/dashboard#daily-planner','التقويم والمخطط اليومي')],'/forms':[('/forms#records','سجل المعاملات'),('/forms#catalog','دليل النماذج')],'/people':[('/people#people','دليل الأشخاص'),('/people#records','طلبات الخدمات')],'/archive':[('/archive#search','البحث في الأرشيف'),('/archive#records','سجل الوثائق')],'/academic':[('/academic#courses','المقررات'),('/academic#students','الطلاب'),('/academic#grades','الدرجات')],'/learning':[('/learning#attendance','التحضير'),('/learning#exams','الاختبارات'),('/learning#activities','الأنشطة')],'/office':[('/office#records','المستندات'),('/office#notices','المستجدات')]}
MAKER_ONLY={'linkedMaker','opsMaker','maker','recMaker','planMaker'}
REF=json.loads((ROOT/'TASK_REFERENCE_R17.json').read_text(encoding='utf-8'))['candidates']
PEOPLE=json.loads((ROOT/'ORGANIZATION_R5.json').read_text(encoding='utf-8'))['people']
def catalog(service,a):
    service._scope(a)
    links=[{'key':p,'label':n,'path':p} for p,n,*_ in modules(service,a)]
    try:service._office_scope(a);links.append({'key':'/office','label':'المكتب الإلكتروني','path':'/office'})
    except Forbidden:pass
    if any(x['key']=='/finance' for x in links):
        links.extend({'key':'/finance#'+i,'label':n,'path':'/finance#'+i} for i,n in FINANCE if a=='BYC-A-005' or i not in MAKER_ONLY)
    available={x['key'] for x in links}|{'/dashboard'}
    for p,items in BRANCHES.items():
        if p in available:links.extend({'key':k,'label':n,'path':k} for k,n in items)
    return [x for x in links if x['key']!='/profile']
def reference(a):
    p=ASSIGNMENTS[a]['person'];return [{'id':x['id'],'title':x['title'],'frequency':x['frequency']} for x in REF if x['person']==p]
def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS ui_layout_r55g (assignment TEXT PRIMARY KEY, revision INTEGER NOT NULL, hidden TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS ui_layout_history_r55g (assignment TEXT NOT NULL, revision INTEGER NOT NULL, actor TEXT NOT NULL, old_hidden TEXT NOT NULL, new_hidden TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(assignment,revision))')
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS r55g_history_{op.lower()} BEFORE {op} ON ui_layout_history_r55g BEGIN SELECT RAISE(ABORT,'Append-only layout history'); END")
def _read(c,a):
    row=c.execute('SELECT revision,hidden FROM ui_layout_r55g WHERE assignment=?',(a,)).fetchone()
    return {'revision':row[0],'hidden':json.loads(row[1])} if row else {'revision':0,'hidden':[]}
def read(auth,a):
    if a not in ASSIGNMENTS:raise Forbidden()
    with closing(auth.connect()) as c:return _read(c,a)
def admin_allowed(s,grants):return s['role']=='operator' and s['assignment']=='BYC-A-037' and s['user'] in grants
def validate_admin_grants(auth,grants):
    if not isinstance(grants,(list,tuple)) or any(not isinstance(x,str) for x in grants) or len(set(grants))!=len(grants):raise ValueError('Invalid layout administrators')
    if any(auth.role(x)!='operator' or auth.binding(x)!='BYC-A-037' for x in grants):raise ValueError('Layout administrator must be bound to BYC-A-037')
    return frozenset(grants)
def admin_data(auth,service):
    with closing(auth.connect()) as c:
        return {'assignments':[{'id':a,'title':x['title'],'person':next((p.get('name',p.get('fullName','')) for p in PEOPLE if p['id']==x['person']),x['person']),'options':catalog(service,a),'reference':reference(a),'layout':_read(c,a),'history':[dict(zip(('revision','actor','old','new','at'),r)) for r in c.execute('SELECT revision,actor,old_hidden,new_hidden,at FROM ui_layout_history_r55g WHERE assignment=? ORDER BY revision DESC LIMIT 20',(a,))]} for a,x in ASSIGNMENTS.items()]}
def change(auth,service,s,grants,b):
    if not admin_allowed(s,grants):raise Forbidden()
    if not isinstance(b,dict) or set(b)!= {'assignment','revision','hidden'}:raise ValueError('Invalid payload')
    a=b['assignment']; rev=b['revision']; hidden=b['hidden']
    if not isinstance(a,str) or a not in ASSIGNMENTS or type(rev)!=int or not isinstance(hidden,list) or any(not isinstance(k,str) for k in hidden) or len(hidden)!=len(set(hidden)):raise ValueError('Invalid layout')
    if not set(hidden)<={x['key'] for x in catalog(service,a)}:raise Forbidden()
    hidden=sorted(hidden)
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        old=_read(c,a)
        if old['revision']!=rev:raise Conflict()
        if old['hidden']==hidden:return old
        new=json.dumps(hidden,ensure_ascii=False); previous=json.dumps(old['hidden'],ensure_ascii=False)
        c.execute('INSERT INTO ui_layout_r55g VALUES(?,?,?) ON CONFLICT(assignment) DO UPDATE SET revision=excluded.revision,hidden=excluded.hidden',(a,rev+1,new))
        c.execute('INSERT INTO ui_layout_history_r55g(assignment,revision,actor,old_hidden,new_hidden) VALUES(?,?,?,?,?)',(a,rev+1,s['user'],previous,new))
        auth.event(c,s['user'],'layout.change','ok',f'{a} revision {rev+1} {previous} -> {new}')
        return {'revision':rev+1,'hidden':hidden}
def decorate(content,auth,service,s,grants):
    if s['role']!='operator':return content
    a=s['assignment']; layout=read(auth,a); options=catalog(service,a)
    payload=escape(json.dumps({'layout':layout,'options':options,'admin':admin_allowed(s,grants)},ensure_ascii=False),quote=True)
    raw=content.decode();raw=raw.replace('</head>','<link rel="stylesheet" href="/layout55g.css"><script defer src="/layout55g.js"></script></head>',1)
    return raw.replace('<body',f'<body data-layout55g="{payload}"',1).encode()
def admin_page(csrf):
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | إدارة الواجهات</title><link rel="stylesheet" href="/unified.css"><link rel="stylesheet" href="/layout55g.css"><script defer src="/layout55g.js"></script></head><body class="r53-home" data-layout-admin="{escape(csrf,quote=True)}"><main class="layout-admin"><a href="/dashboard" class="glass-action">العودة للرئيسية</a><section class="glass-panel"><h1>مركز إدارة تجربة المستخدم</h1><p>تخصيص العرض لكل تكليف مستقل. لا يمنح أو يلغي صلاحيات الخادم ولا يتيح الدخول باسم الموظف.</p><div id="layout-editor"></div></section></main></body></html>'''.encode()
