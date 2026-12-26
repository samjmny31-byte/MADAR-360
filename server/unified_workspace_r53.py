"""Server-rendered unified pilot workspace. Only scoped projections; no generic RPC."""
from html import escape
from pathlib import Path
import re
from scoped_tasks_r46 import Forbidden, Conflict
ROOT=Path(__file__).resolve().parent
BASE=(ROOT/'BYC_MADAR_R50_SCOPED_WORKSPACE.html').read_text(encoding='utf-8')
LOGO=re.search(r'<img[^>]+src="data:image/[^>]+>',BASE).group(0)
# Navigation capabilities use exactly the service's existing authorization checks.
MODULES=[('/','المهام','check','العمل اليومي'),('/forms','المعاملات','file','العمل اليومي'),('/people','الأشخاص والخدمات','users','العمل اليومي'),('/archive','الأرشيف','archive','المعرفة'),('/finance','المالية','wallet','الوحدات المتخصصة'),('/academic','الأكاديميات','cap','الوحدات المتخصصة'),('/learning','التعلم والاختبارات','book','الوحدات المتخصصة'),('/profile','ملفي الوظيفي','user','الحساب')]
ICONS={'home':'M3 10l9-7 9 7v10H3z M9 20v-7h6v7','check':'M5 12l4 4L19 6 M4 4h16v16H4z','file':'M6 3h9l4 4v14H6z M14 3v5h5 M9 12h7 M9 16h7','users':'M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M17 5a3 3 0 0 1 0 6 M18 15a4 4 0 0 1 3 4v2','archive':'M3 4h18v5H3z M5 9v12h14V9 M9 13h6','wallet':'M3 6h17v14H3z M3 6l15-3v3 M15 11h6v5h-6z','cap':'M2 9l10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7','book':'M3 4h6q3 0 3 3 0-3 3-3h6v15h-6q-3 0-3 2-1-2-3-2H3z M12 7v13','user':'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2','exit':'M10 4H4v16h6 M9 12h12m-4-4 4 4-4 4'}
def icon(n):return f'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="{ICONS[n]}"/></svg>'
def modules(service,a):
    service._scope(a); out=[]
    for path,label,ico,group in MODULES:
        gate={'/finance':'_finance_scope','/academic':'_academic_scope','/learning':'_learning_scope'}.get(path)
        try:
            if gate:getattr(service,gate)(a)
        except Forbidden:continue
        out.append((path,label,ico,group))
    return out

def nav(service,a,current,csrf,original=''):
    # Retain old event-bound controls, not old links. Existing JS is untouched.
    buttons=''.join(re.findall(r'<button\b[^>]*\bid="(?:home|reload|logout)"[^>]*>.*?</button>',original,re.S))
    buttons=re.sub(r'(<button\b[^>]*\bid="reload"[^>]*>).*?</button>',r'\1تحديث الصفحة</button>',buttons,flags=re.S)
    links=[('/dashboard','الرئيسية','home','نظرة عامة')]+modules(service,a)
    groups=''
    for group in dict.fromkeys(x[3] for x in links):
        items=''.join(f'<a href="{p}"'+(' aria-current="page"' if p==current else '')+f'>{icon(i)}<span>{escape(n)}</span></a>' for p,n,i,g in links if g==group)
        groups+=f'<section class="r53-group"><small>{group}</small>{items}</section>'
    # On small screens native details exposes the same nav, no extra JS or duplicate routes.
    return f'<nav class="dock r53-nav" aria-label="التنقل المؤسسي"><div class="r53-brand">{LOGO}<div><b>مدار</b><small>مساحة العمل الموحدة</small></div></div><details class="r53-menu" open><summary>مساحات العمل</summary><div class="r53-links">{groups}</div></details><div class="r53-legacy">{buttons}</div><form method="post" action="/logout" class="r53-exit"><input type="hidden" name="csrf" value="{escape(csrf,quote=True)}"><button type="submit">{icon("exit")} تسجيل الخروج</button></form></nav>'
def decorate(content,service,a,current,csrf):
    s=content.decode() if isinstance(content,bytes) else content
    matches=list(re.finditer(r'<nav\b[^>]*>.*?</nav>',s,re.S))
    if len(matches)!=1:raise ValueError('Unexpected page navigation')
    m=matches[0];s=s[:m.start()]+nav(service,a,current,csrf,m.group())+s[m.end():]
    return s.replace('</head>','<link rel="stylesheet" href="/unified.css"><script src="/unified.js" defer></script></head>',1).encode()

def overview(service,a):
    profile=service.profile(a); allowed={x[0] for x in modules(service,a)}; metrics=[]; inbox=[]; failures=[]
    def read(path,fn):
        try:return fn(a)
        except (Forbidden,Conflict,ValueError,TypeError,KeyError,AttributeError):failures.append(path);return None
    def metric(label,value,path):metrics.append({'label':label,'value':value,'path':path})
    tasks=read('/',service.listing)
    if tasks is not None:
        rows=tasks['tasks'];active=[r for r in rows if r['status'] in ('open','working','returned')];metric('مهام مفتوحة',len(active),'/');metric('مهام معتمدة',sum(r['status']=='done' for r in rows),'/')
        inbox.extend({'title':r['title'],'ref':r['id'],'status':{'open':'لم تبدأ','working':'قيد التنفيذ','returned':'معادة'}[r['status']],'path':'/','date':r['due']} for r in active)
    forms=read('/forms',service.list_forms)
    if forms is not None:
        rows=[r for r in forms['forms'] if r['actions']];metric('معاملات تتطلب إجراءً',len(rows),'/forms')
        inbox.extend({'title':r['values'].get('title') or r['name'],'ref':r['id'],'status':{'draft':'مسودة','returned':'معادة','review':'قيد المراجعة','approved':'جاهزة للأرشفة'}.get(r['status'],'تتطلب إجراءً'),'path':'/forms','date':r['values'].get('due','')} for r in rows)
    services=read('/people',service.services)
    if services is not None:
        rows=[r for r in services['records'] if r['status'] in ('submitted','working','returned')];metric('طلبات خدمات مفتوحة',len(rows),'/people')
        inbox.extend({'title':r['title'],'ref':r['id'],'status':'طلب خدمة مفتوح','path':'/people','date':''} for r in rows)
    if '/finance' in allowed:
        f=read('/finance',service.finance)
        if f is not None:metric('قيود مرحلة',f['posted_count'],'/finance')
    if '/academic' in allowed:
        v=read('/academic',service.academic)
        if v is not None:metric('الشعب المتاحة',len(v['sections']),'/academic')
    if '/learning' in allowed:
        v=read('/learning',service.learning)
        if v is not None:metric('خطط الاختبارات',len(v['plans']),'/learning')
    # Each projection is separately read; no atomic cross-module snapshot claimed.
    return {'profile':{k:profile[k] for k in ('title','unit','assignment','read_only')},'metrics':metrics,'inbox':inbox[:50],'inbox_total':len(inbox),'unavailable':failures,'pilot':True}

def dashboard(service,a,csrf):
    d=overview(service,a);p=d['profile'];m=d['metrics'];rows=d['inbox'];labels={x[0]:x[1] for x in MODULES}
    cards=''.join(f'<article class="r53-stat"><span>{escape(x["label"])}</span><strong>{x["value"]}</strong><small>{escape(labels[x["path"]])}</small></article>' for x in m)
    items=''.join(f'<tr data-source="{r["path"]}"><td>{escape(r["title"])}<small>{escape(r["ref"])}</small></td><td>{escape(r["status"])}</td><td>{escape(r["date"] or "—")}</td><td><a href="{r["path"]}">فتح مساحة العمل</a></td></tr>' for r in rows)
    filters=''.join(f'<option value="{path}">{escape(labels[path])}</option>' for path in ('/','/forms','/people'))
    toolbar=f'<div class="r53-filters"><label for="r53-search">بحث في البنود المعروضة</label><input id="r53-search" type="search" placeholder="العنوان أو المرجع"><label for="r53-source">المصدر</label><select id="r53-source"><option value="">جميع المصادر</option>{filters}</select><output id="r53-result" aria-live="polite"></output></div>' if rows else ''
    errors=''.join(f'<li>{escape(labels[x])}: تعذر قراءة المؤشرات</li>' for x in d['unavailable'])
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار — الرئيسية R53</title><link rel="stylesheet" href="/unified.css"><script src="/unified.js" defer></script></head><body class="r53-home"><div class="shell">{nav(service,a,'/dashboard',csrf)}<main class="workspace"><header class="r53-head"><div><small>MADAR NEXT / R53</small><h1>مساحة العمل الموحدة</h1><p>{escape(p['title'])} · {escape(p['unit'])}</p></div><a class="r53-refresh" href="/dashboard">تحديث المؤشرات</a></header><section class="r53-hero"><div><span>بيئة مراجعة محلية مقيدة</span><h2>عملك اليوم، في مكان واحد</h2><p>ملخص من السجلات المسموح بها لهذا التكليف فقط. تُنفّذ الإجراءات في وحداتها الأصلية.</p></div><div class="r53-orb"><strong>{d['inbox_total']}</strong><small>بنود متابعة</small></div></section><section class="r53-stats" aria-label="مؤشرات التشغيل">{cards}</section>{f'<section class="r53-warning" role="alert"><ul>{errors}</ul></section>' if errors else ''}<section class="r53-panel"><div class="r53-panelhead"><div><h2>صندوق المتابعة الموحد</h2><p>المهام والمعاملات والخدمات المفتوحة · عرض أول 50 بندًا</p></div><span>{d['inbox_total']} بند</span></div>{toolbar}{'<div class="r53-table"><table><thead><tr><th>الموضوع</th><th>الحالة</th><th>الاستحقاق</th><th>الإجراء</th></tr></thead><tbody>'+items+'</tbody></table></div>' if items else '<div class="r53-empty">لا توجد بنود متابعة ضمن السجلات المتاحة حاليًا.</div>'}</section><footer>R53 · بيانات مراجعة اصطناعية فقط · الإنتاج محجوب · المؤشرات ليست لقطة ذرية مشتركة.</footer></main></div></body></html>'''.encode()
