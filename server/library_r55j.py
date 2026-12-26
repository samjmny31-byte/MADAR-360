"""Read-only virtual folders and dated scoped reports. No filesystem traversal or new grants."""
from html import escape
from datetime import date,datetime,timezone,timedelta
from urllib.parse import quote
from scoped_tasks_r46 import Forbidden,ASSIGNMENTS,Tasks,ROOT
from workdesk_r55f import GROUPS,desk
from unified_workspace_r53 import nav,icon
from office_ui_r53d import decorate_office
from glass_workspace_r55c import dashboard_glass
from daily_workspace_r55d import daily_dashboard,read_plan
import workflow_r55h as workflow
import json,re
CATS={'administrative':'إدارية','academic':'أكاديمية','financial':'مالية','contracts':'عقود','correspondence':'مراسلات','knowledge':'معرفة'}
KINDS={'report':'تقارير','letter':'خطابات','minutes':'محاضر','table':'جداول','procedure':'إجراءات','note':'ملاحظات','presentation':'عروض'}

def topic(n):
    # Presentation taxonomy only; original code, group and routing are retained.
    if any(x in n for x in ('سلفة','سلف','راتب','رواتب','مستحقات','استقطاعات')):return 'الرواتب والسلف والمستحقات'
    if any(x in n for x in ('عهد','أصول','الأصول','مخزون','مستودع','مشتريات')):return 'العهد والأصول والمشتريات'
    if any(x in n for x in ('إجاز','غياب','حضور','انصراف','دوام')):return 'الحضور والإجازات'
    if any(x in n for x in ('تظلم','درجات','نتائج','اختبار','امتحان')):return 'الاختبارات والنتائج والتظلمات'
    if any(x in n for x in ('رسوم','سداد','صرف','قيد','قيود','تحصيل','مطابق','أقساط')):return 'الرسوم والصرف والتسويات'
    if any(x in n for x in ('تعيين','عقد','تكليف','تقييم','إخلاء','تسليم','استلام')):return 'التكليفات والعقود والتسليم'
    if any(x in n for x in ('شهادة','إفادة','بطاقة','سجل أكاديمي')):return 'الشهادات والإفادات والبطاقات'
    if any(x in n for x in ('تقرير','محضر','اجتماع','خطة')):return 'التقارير والمحاضر والخطط'
    return 'نماذج أخرى'

def library(service,a):
    service._scope(a); f=service.list_forms(a); out=[]; roots=['النماذج','المعاملات','الأرشيف']
    for x in f['catalog']:
        out.append({'id':x['code'],'title':x['name'],'folders':['النماذج',GROUPS[x['group']],topic(x['name'])],'kind':'form','href':'/forms#form-'+x['code'],'meta':x['code']})
    for x in f['forms']:
        out.append({'id':x['id'],'title':x['values'].get('title') or x['name'],'folders':['المعاملات',GROUPS[x['code'].split('-')[0]] if x['code'].split('-')[0] in GROUPS else 'معاملات',topic(x['name'])],'kind':'transaction','href':'/forms#records','meta':x['code']+' · '+x['status']})
    for x in service.archives(a)['records']:
        out.append({'id':x['id'],'title':x['title'],'folders':['الأرشيف',CATS.get(x['category'],x['category'])],'kind':'archive','href':'/archive#records','meta':x['ref']})
    try:
        office=service.office(a); roots.append('المكتب الإلكتروني')
        for x in office['records']:
            out.append({'id':x['id'],'title':x['title'],'folders':['المكتب الإلكتروني',KINDS.get(x['kind'],x['kind'])],'kind':'office','href':'/office#records','meta':x['status']})
    except Forbidden:pass
    return {'assignment':a,'items':out,'roots':roots,'pilot':True}

def localday(s):
    if not isinstance(s,str):return None
    try:
        if len(s)==10:return date.fromisoformat(s).isoformat()
        d=datetime.fromisoformat(s.replace('Z','+00:00'))
        if d.tzinfo is None:return None
        return d.astimezone(timezone(timedelta(hours=3))).date().isoformat()
    except ValueError:return None

def reports(service,a,grants=None):
    service._scope(a); events=[]; missing=0
    def add(kind,when,ref):
        nonlocal missing
        d=localday(when)
        if d:events.append({'kind':kind,'day':d,'ref':ref})
        else:missing+=1
    # Due dates are not creation dates or completion dates.
    for x in service.listing(a)['tasks']:add('task_due',x['due'],x['id'])
    for x in read_plan(service,a)['tasks']:add('plan_due',x['day'],x['id'])
    for x in service.list_forms(a)['forms']:
        for ev in x['events']:
            if ev['action'] in ('create','submit','approve','return','reject','archive'):
                add('form_'+ev['action'],ev['time'],x['id'])
    for x in workflow.read(service,a,grants or {})['tasks']:
        add('workflow_due',x['due'],x['id']);add('workflow_create',x['created'],x['id'])
        for ev in x['history']:
            if ev['op']=='approve':add('workflow_approve',ev['at'],x['id'])
    return {'assignment':a,'events':events,'undated':missing,'pilot':True}

def nav_add(content):
    raw=content.decode() if isinstance(content,bytes) else content
    if 'href="/library55j"' not in raw:
        raw=raw.replace('<div class="r53-links">','<div class="r53-links"><section class="r53-group"><small>مستكشف العمل</small><a href="/library55j">'+icon('archive')+'<span>الملفات والنماذج</span></a><a href="/workdesk55j">'+icon('file')+'<span>مركز خدمات التكليف</span></a></section>',1)
    return raw.encode()

def assets(raw):
    return raw.replace('</head>','<link rel="stylesheet" href="/library55j.css"><script defer src="/library55j.js"></script></head>',1)

def report_panel(data=None):
    return '<section id="j-report" class="glass-panel j-report"'+(' data-report="'+escape(json.dumps(data,ensure_ascii=False),quote=True)+'"' if data is not None else '')+'><div class="j-heading"><div><small>ANALYTICS / PERIOD</small><h2>تقارير الأداء والاستحقاقات</h2><p>حسب تاريخ الاستحقاق أو تاريخ الحدث المسجل، وليس رصيدًا تاريخيًا مفترضًا.</p></div></div><div class="j-report-tools"><label>الفترة<select class="j-period"><option value="day">يومية</option><option value="week">أسبوعية</option><option value="month" selected>شهرية</option><option value="half">نصف سنوية</option><option value="year">سنوية</option></select></label><label>تاريخ مرجعي<input class="j-date" type="date"></label><button type="button" class="j-button j-export">تصدير التقرير CSV</button></div><p class="j-range" aria-live="polite"></p><div class="j-metrics"></div><div class="j-chart"></div><p class="j-note"></p></section>'

def dashboard(service,a,csrf,grants,admin=False):
    raw=daily_dashboard(service,a,csrf,grants).decode()
    # Preserve home snapshot and supervision, remove the redundant module directory only.
    raw=re.sub(r'<section class="glass-panel"><div class="glass-panelhead"><h2>مساحات العمل</h2>.*?</section>', '',raw,count=1,flags=re.S)
    raw=raw.replace('<div class="glass-bottom">',report_panel(reports(service,a,grants))+'<div class="glass-bottom">',1)
    additions='<section class="r53-group"><small>إدارة الأعمال</small><a href="/workflow55h">'+icon('check')+'<span>التكليف المؤسسي</span></a>'
    if admin:additions+='<a href="/handover55i">'+icon('users')+'<span>التسليم والاستلام</span></a>'
    raw=raw.replace('<div class="r53-links">','<div class="r53-links">'+additions+'</section>',1)
    return nav_add(assets(raw).encode())

def page(service,a,csrf,workdesk=False):
    if workdesk:
        f=service.list_forms(a); content=desk(a,[{'code':x['code'],'name':x['name'],'group':x['group'],'reviewers':[r['title'] for r in x['reviewers']]} for x in f['catalog']],service.listing(a)['tasks'],[r for r in f['forms'] if r['actions']])
    else:content=library_panel(library(service,a))
    raw='<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | مستكشف العمل</title><link rel="stylesheet" href="/unified.css"><script defer src="/unified.js"></script></head><body class="r53-home"><div class="shell">'+nav(service,a,'/dashboard',csrf)+'<main class="workspace">'+content+'</main></div></body></html>'
    return nav_add(decorate_office(assets(raw).encode(),service,a,'/library55j'))

def library_panel(data):
    return '<section id="j-library" class="glass-panel j-library" data-library="'+escape(json.dumps(data,ensure_ascii=False),quote=True)+'"><div class="j-heading"><div><small>MADAR FILE EXPLORER</small><h1>مستكشف الملفات والنماذج</h1><p>مجلدات افتراضية حسب موضوع العمل، لا تغيّر ملكية المستند أو مسار اعتماده.</p></div><span class="glass-pill">'+escape(data['assignment'])+'</span></div><div class="j-toolbar"><button type="button" class="j-button j-back" aria-label="المجلد الأعلى">↶</button><div class="j-crumb"></div><input class="j-search" type="search" placeholder="بحث في جميع الملفات والنماذج" aria-label="بحث الملفات"><button type="button" class="j-button j-view" aria-label="تبديل طريقة العرض">▦ / ☰</button></div><div class="j-content"></div><p class="j-library-count" aria-live="polite"></p><div class="j-detail" hidden></div></section>'
