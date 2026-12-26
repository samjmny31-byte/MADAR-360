from html import escape
from unified_workspace_r53 import LOGO

def e(x):return escape(str(x),quote=True)
def shell(title,body,csrf,revision,mode):
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | مدار</title><link rel="stylesheet" href="/portal.css"><script src="/portal.js" defer></script></head><body data-csrf="{e(csrf)}" data-revision="{revision}" data-mode="{mode}"><header>{LOGO}<div><strong>مدار · كلية بلقيس اليمن</strong><small>بيئة مراجعة اصطناعية · ليست إنتاجية</small></div><form action="/logout" method="post"><input type="hidden" name="csrf" value="{e(csrf)}"><button class="secondary">خروج</button></form></header><main>{body}<p id="message" role="status" aria-live="polite"></p></main></body></html>'''.encode()
def section(title,content,id=''):return f'<section id="{id}"><h2>{title}</h2>{content or "<p class=empty>لا توجد سجلات متاحة.</p>"}</section>'
def portal_page(v,csrf):
    st=v['student'];open_term=bool(v['term'] and v['term']['status']=='open');cards=''
    for x in v['activities']:
        q=x['submission'];status='مقيّم' if q and q['status']=='reviewed' else 'تم التسليم' if q else 'متاح';content=f'<article><span class="tag">{status}</span><h3>{e(x["title"])}</h3><p class="pre">{e(x["body"])}</p>'
        if q:content+=f'<p class="pre">تسليمي: {e(q["body"])}</p>'+ (f'<p>التقييم: <b>{q["score"]}/100</b></p><p class="pre">{e(q["feedback"])}</p>' if q['status']=='reviewed' else '')
        elif open_term:content+=f'<form data-action="submit"><input type="hidden" name="activity" value="{e(x["id"])}"><label>الإجابة أو إثبات الإتمام<textarea name="body" maxlength="4000" required></textarea></label><button>إرسال التسليم</button></form>'
        cards+=content+'</article>'
    services='';opts=''.join(f'<option value="{e(x["kind"])}">{e(x["title"])}</option>' for x in v['services'])
    if opts:services=f'<form data-action="request"><label>نوع الخدمة<select name="kind">{opts}</select></label><label>التفاصيل<textarea name="detail" required maxlength="2000"></textarea></label><button>تقديم الطلب</button></form>'
    for r in v['requests']:
        statuses={'submitted':'مقدم','working':'قيد المعالجة','returned':'معاد للاستكمال','answered':'تم الرد','rejected':'مرفوض','closed':'مغلق','cancelled':'ملغى'};services+=f'<article><h3>{e(r["title"])}</h3><span class="tag">{e(statuses.get(r["status"],r["status"]))}</span><p class="pre">{e(r["detail"])}</p>'+''.join(f'<p class="pre"><b>{e(x["action"])}</b> · {e(x["text"])}</p>' for x in r['events'])
        for op in r['actions']:
            services+=f'<form data-action="{op}"><input type="hidden" name="id" value="{e(r["id"])}"><input type="hidden" name="etag" value="{e(r["etag"])}"><label>ملاحظة<textarea name="note" required maxlength="2000"></textarea></label><button>{ {"complete":"استكمال الطلب","cancel":"إلغاء الطلب","close":"إغلاق الطلب"}[op]}</button></form>'
        services+='</article>'
    courses=''.join(f'<article><h3>{e(c["name"])}</h3><p>النتيجة المنشورة: {e(c["grade"] if c["grade"] is not None else "غير منشورة")}</p></article>' for c in v['courses']);att=''.join(f'<article>{e(x["date"])} · {e(x["section"])} · {e(x["mark"])}</article>' for x in v['attendance']);seats=''.join(f'<article>{e(x["exam"])} · {e(x["seat"])} · {e(x["room"])}</article>' for x in v['seats'])
    updates=''.join(f'<article><span class="tag">{ {"returned":"استكمال مطلوب","answered":"رد جديد","rejected":"مرفوض","reviewed":"تم تقييم النشاط"}[x["status"]]}</span><h3>{e(x["title"])}</h3><p>{e(x["time"][:10])} · <a href="#{"learning" if x["kind"]=="learning" else "services"}">عرض المصدر</a></p></article>' for x in v['updates'])
    hero=f'<div class="hero"><small>مساحة الطالب الرقمية</small><h1>{e(st["name"])}</h1><p>{e(st["program"])} · <bdi>{e(st["id"])}</bdi></p><div class="metrics">'+''.join(f'<div><b>{n}</b><span>{label}</span></div>' for n,label in [(len(v['courses']),'مقررات'),(len(v['activities']),'أنشطة'),(len(v['requests']),'طلبات')])+'</div></div>'
    return shell('بوابة الطالب',hero+'<nav><a href="#learning">تعلمي</a><a href="#courses">مقرراتي</a><a href="#services">خدماتي</a><a href="#exams">اختباراتي</a><a href="#updates">المستجدات</a></nav><div class="grid">'+section('التعلم الإلكتروني',cards,'learning')+section('الخدمات الإلكترونية',services,'services')+section('المقررات والنتائج المنشورة',courses,'courses')+section('التحضير وأرقام الجلوس',att+seats,'exams')+section('آخر المستجدات',updates,'updates')+'</div>',csrf,v['revision'],'student')
def evaluations_page(v,csrf):
    out=''
    for r in v['records']:
        out+=f'<article><h3>{e(r["title"])}</h3><p><bdi>{e(r["learner"])}</bdi></p><p class="pre">{e(r["body"])}</p>'
        if r['status']=='submitted':out+=f'<form data-action="evaluate"><input type="hidden" name="id" value="{e(r["id"])}"><label>الدرجة من 100<input type="number" name="score" min="0" max="100" required></label><label>الملاحظات<textarea name="feedback" required maxlength="2000"></textarea></label><button>حفظ التقييم</button></form>'
        else:out+=f'<p>التقييم: {r["score"]}/100</p><p class="pre">{e(r["feedback"])}</p>'
        out+='</article>'
    return shell('مراجعة التعلم','<div class="hero"><h1>مراجعة تسليمات التعلم</h1><p>التقييم التعليمي مستقل عن درجات الكنترول.</p><a href="/learning">العودة إلى التعلم والاختبارات</a></div>'+section('التسليمات ضمن الاختصاص',out),csrf,v['revision'],'staff')
