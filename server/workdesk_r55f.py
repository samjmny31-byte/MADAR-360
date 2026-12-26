"""R55F: read-only workbench projections using existing scoped policies; no new ACL."""
from html import escape
import json
from collections import Counter
from scoped_tasks_r46 import ASSIGNMENTS, ORG, Tasks, ROOT
from scoped_forms_r47 import FORMS, POLICY, allowed_route
from daily_workspace_r55d import daily_dashboard

GROUPS={f["group"]: f["owner"] for f in FORMS.values()}

def e(v): return escape(str(v),quote=True)

def catalog(a):
    Tasks._scope(a)
    return [{'code':code,'name':f['name'],'group':f['group'], 'reviewers':[ASSIGNMENTS[b]['title'] for b in POLICY['routes'][code]['reviewers'] if allowed_route(code,a,b)]} for code,f in FORMS.items() if any(allowed_route(code,a,b) for b in POLICY['routes'][code]['reviewers'])]

def reference(a):
    # Historical self-report is person-level, not an assignment-specific work order.
    p=ASSIGNMENTS[a]['person']; ref=json.loads((ROOT/'TASK_REFERENCE_R17.json').read_text(encoding='utf-8'))
    rows=[x for x in ref['candidates'] if x['person']==p]
    count=sum(x['person']==p for x in ASSIGNMENTS.values())
    return (rows if count==1 else [],len(rows) if count!=1 else 0)

def desk(a, forms, tasks=None, pending=None, preview=False):
    Tasks._scope(a); readonly=not Tasks.writable(a)
    refs,ambiguous=reference(a) if preview else ([],0)
    rows=''.join(f'<article class="wd-item" data-wd-search="{e(f["code"]+" "+f["name"]+" "+f["group"]+" "+GROUPS[f["group"]])}" data-wd-group="{e(f["group"])}"><div><small>{e(f["code"])} · {e(GROUPS[f["group"]])}</small><b>{e(f["name"])}</b><small>المراجعون حسب المسار التجريبي: {e("، ".join(f["reviewers"]))}</small></div><a class="glass-action wd-formlink" href="{("#" if preview else "/forms#form-")+e(f["code"])}" data-code="{e(f["code"])}">{"تفاصيل" if preview else "فتح النموذج"}</a></article>' for f in forms)
    groups=''.join(f'<option value="{e(k)}">{e(GROUPS[k])}</option>' for k in sorted({f['group'] for f in forms}))
    hist=''.join(f'<article class="wd-item"><div><b>{e(r["title"])}</b><small>{e({"daily":"يومي","weekly":"أسبوعي","monthly":"شهري"}.get(r["frequency"],r["frequency"]))} · مرجع {e(r["id"])} · إفادة تاريخية تحتاج مراجعة</small></div></article>' for r in refs)
    if ambiguous:hist=f'<p>يوجد {ambiguous} وصفًا تاريخيًا على مستوى الشخص متعدد التكليفات؛ لم توزع على هذا التكليف دون اعتماد.</p>'
    if not hist:hist='<p>لا توجد أوصاف تاريخية مخصصة لهذا التكليف في هذه المعاينة.</p>'
    if not preview:hist='<p>الأوصاف التاريخية غير معتمدة؛ لا تعرض في الجلسة التشغيلية ولا تنشئ تكليفات تلقائيًا.</p>'
    taskrows=''.join(f'<article class="wd-item"><div><b>{e(r["title"])}</b><small>{e(r["id"])} · {e(r["due"] or "غير محدد")} · {e(r["status"])} · {r["percent"]}%</small></div><a class="glass-action" href="/#rows">متابعة</a></article>' for r in (tasks or []))
    if not taskrows:taskrows='<p>لا توجد سجلات مهام معروضة في هذا النطاق.</p>' if not preview else '<p>المؤشرات في الرئيسية من إسقاط المراجعة؛ التفاصيل التشغيلية تتطلب تسجيل الدخول.</p>'
    pend=''.join(f'<article class="wd-item"><div><b>{e(r["name"])}</b><small>{e(r["id"])} · {e(r["status"])}</small></div><a class="glass-action" href="/forms#records">فتح السجل</a></article>' for r in (pending or [])) or '<p>لا توجد معاملات تتطلب إجراءً في السجلات المعروضة.</p>'
    if preview:pend='<p>يُحمّل صندوق المعاملات المطلوب منك من الخادم بعد المصادقة.</p>'
    unit=ASSIGNMENTS[a]['unit']; units=[u['name'] for u in ORG['units'] if u['parent']==unit]
    lead=('<div class="wd-units"><b>الوحدات التابعة تنظيميًا</b><p>'+e('، '.join(units))+'</p><small>لا يمنح الهيكل صلاحية قراءة سجلات المرؤوسين.</small></div>') if units else ''
    return f'''<section id="workdesk" class="glass-panel wd-panel"><div class="glass-panelhead"><div><span class="glass-pill">{e(a)} · {'قراءة فقط' if readonly else 'نطاق تجريبي'}</span><h2>مركز خدمات التكليف</h2><p>{e(ASSIGNMENTS[a]['title'])} · النماذج والمهام والمعاملات في مساحة واحدة</p></div><span class="wd-number">{len(forms)}<small>نموذج متاح للإنشاء</small></span></div>{lead}<div class="wd-tabs" role="group" aria-label="أقسام مركز الخدمات"><button type="button" data-wd-tab="forms" aria-pressed="true">دليل النماذج</button><button type="button" data-wd-tab="tasks" aria-pressed="false">مهامي</button><button type="button" data-wd-tab="pending" aria-pressed="false">المعاملات المطلوبة</button><button type="button" data-wd-tab="history" aria-pressed="false">مرجع الأعمال</button></div><div data-wd-view="forms"><div class="wd-filter"><input type="search" class="wd-query" placeholder="ابحث باسم النموذج أو رمزه" aria-label="بحث النماذج"><select class="wd-group" aria-label="مجموعة النماذج"><option value="">كل المجموعات</option>{groups}</select><output class="wd-count" aria-live="polite">{len(forms)} نموذج</output></div><div class="wd-list">{rows or '<p>لا توجد نماذج إنشاء وفق مسارات هذا التكليف.</p>'}</div><div class="wd-detail" hidden role="status"></div></div><div data-wd-view="tasks" hidden>{taskrows}</div><div data-wd-view="pending" hidden>{pend}</div><div data-wd-view="history" hidden><p>مرجع R17 من استمارة حصر مهام الموظفين، وليس توصيفًا وظيفيًا معتمدًا.</p><div class="wd-list">{hist}</div></div><small>صلاحيات النماذج من قواعد الخادم القائمة. السجل المرجعي يشمل 361 نموذجًا؛ لا تُعرض كلها لكل مستخدم.</small></section>'''

def dashboard(service,a,csrf,grants=None):
    service._scope(a)
    raw=daily_dashboard(service,a,csrf,grants).decode()
    f=service.list_forms(a); tasks=service.listing(a)['tasks']
    forms=[{'code':x['code'],'name':x['name'],'group':x['group'],'reviewers':[r['title'] for r in x['reviewers']]} for x in f['catalog']]
    panel=desk(a,forms,tasks,[r for r in f['forms'] if r['actions']])
    return raw.replace('<div class="glass-mode">خادم محلي',panel+'<div class="glass-mode">خادم محلي',1).encode()
