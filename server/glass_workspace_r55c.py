"""R55C warm glass home. Reads only existing scoped service projections."""
from html import escape
from unified_workspace_r53 import nav, modules, overview, icon
from office_ui_r53d import decorate_office
from scoped_tasks_r46 import Forbidden

def e(x): return escape(str(x),quote=True)
def workspace_data(service,a):
    d=overview(service,a); d['profile']=service.profile(a)
    links=[('/dashboard','الرئيسية','home','نظرة عامة')]+modules(service,a)
    try: service._office_scope(a); links.append(('/office','المكتب الإلكتروني','file','المكتب الرقمي'))
    except Forbidden: pass
    d['links']=links
    return d

def render_workspace(d, navigation, preview=False):
    p=d['profile']; metrics=d['metrics']; links=d['links']; total=d['inbox_total']; name=p['name']; title=p['title']; unit=p['unit']; lookup={x[0]:x for x in links}; maximum=max([1]+[m['value'] for m in metrics]);
    def href(path):return ('#'+path.lstrip('/').replace('/','-') if path!='/' else '#tasks') if preview else path
    def glyph(path):return icon(lookup.get(path,('','','home'))[2])
    cards=''.join(f'<article class="glass-panel glass-metric" data-module="{e(m["path"])}"><header><span>{e(m["label"])}</span><span class="glyph">{glyph(m["path"])}</span></header><strong>{m["value"]}</strong><small>{e(lookup.get(m["path"],("","السجلات"))[1])}</small></article>' for m in metrics)
    bars=''.join(f'<div class="glass-bar"><span>{e(m["label"])}</span><b>{m["value"]}</b><div class="glass-track"><i style="width:{m["value"]/maximum*100:.2f}%"></i></div></div>' for m in metrics)
    shortcuts=''.join(f'<a class="glass-link" data-label="{e(n)}" data-path="{e(path)}" href="{e(href(path))}">{icon(ico)}<span>{e(n)}</span><small>{e(group)}</small></a>' for path,n,ico,group in links if path!='/dashboard')
    rows=''.join(f'<tr><td>{e(r["title"])}<small>{e(r["ref"])}</small></td><td>{e(r["status"])}</td><td>{e(r["date"] or "—")}</td><td><a href="{e(href(r["path"]))}">عرض</a></td></tr>' for r in d['inbox'])
    inbox='<div class="r53-table"><table><thead><tr><th>الموضوع</th><th>الحالة</th><th>الاستحقاق</th><th>الإجراء</th></tr></thead><tbody>'+rows+'</tbody></table></div>' if rows else '<div class="glass-empty">لا توجد بنود متابعة في السجلات المتاحة لهذا النطاق.</div>'
    missing=' · '.join(e(lookup.get(x,('',x))[1]) for x in d.get('unavailable',[])); warnings=f'<div class="r53-warning">تعذر قراءة مؤشرات: {missing}</div>' if missing else ''
    profile_path=next((x[0] for x in links if x[0]=='/profile'),links[0][0]);
    return f'''<div class="shell">{navigation}<main class="workspace"><div class="glass-top"><label class="glass-search">{icon('check')}<input id="glass-search" type="search" placeholder="ابحث في مساحات العمل…" aria-label="بحث في مساحات العمل"><span style="font-size:10px">Ctrl K</span></label><div class="glass-user"><div class="avatar">{e(name.split()[0][:2])}</div><div><b>{e(name)}</b><small>{e(title)}</small></div></div></div><div class="glass-heading"><div class="glass-title"><div class="glass-eyebrow">MADAR NEXT / GLASS WORKSPACE</div><h1>مساحة عملك</h1><p>{e(title)} · {e(unit)}</p></div><a class="glass-action" href="{e(href(profile_path))}">{icon('user')} الملف الشخصي</a></div><div class="glass-main-grid"><section class="glass-panel glass-hero"><div><span class="glass-pill">{e(p['assignment'])} · {'قراءة فقط' if p['read_only'] else 'نطاق عمل تجريبي'}</span><h2>مرحبًا، {e(name)}</h2><p>مساحة موحدة للمتابعة والوصول إلى الوحدات المسموح بها لهذا التكليف.</p><a class="glass-action" href="#glass-inbox">صندوق المتابعة</a></div><div class="glass-orb"><div><strong>{total}</strong><small>بنود متابعة</small></div></div></section><section class="glass-panel glass-summary"><h2>نظرة على العمل</h2><p>مقارنة أعداد السجلات المتاحة، دون مؤشرات تاريخية مختلقة.</p><div class="glass-bars">{bars}</div></section></div><div class="glass-kpis">{cards}</div>{warnings}<div class="glass-bottom"><section id="glass-inbox" class="glass-panel"><div class="glass-panelhead"><h2>صندوق المتابعة</h2><span class="glass-pill">{total} بند</span></div><p>المهام والمعاملات والخدمات ضمن النطاق الحالي</p>{inbox}</section><section class="glass-panel"><div class="glass-panelhead"><h2>مساحات العمل</h2><span class="glass-pill">{len(links)-1} وحدة</span></div><p>الوحدات المتاحة حسب قواعد الخادم الحالية</p><div class="glass-list">{shortcuts}</div></section></div><div class="glass-mode">{'معاينة غير متصلة · اختيار النطاق لا يمنح صلاحية أو ينشئ حسابًا' if preview else 'خادم محلي · جلسة مصادق عليها · الإنتاج محجوب'} · الأعداد من قاعدة المراجعة الاصطناعية</div><footer>كلية بلقيس اليمن للعلوم الصحية والتكنولوجيا · MADAR NEXT R55C GLASS</footer></main></div>'''

def dashboard_glass(service,a,csrf):
    d=workspace_data(service,a); n=nav(service,a,'/dashboard',csrf)
    body=render_workspace(d,n)
    out=f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | مساحة العمل</title><link rel="stylesheet" href="/unified.css"><script src="/unified.js" defer></script></head><body class="r53-home">{body}</body></html>'
    return decorate_office(out.encode(),service,a,'/dashboard')
