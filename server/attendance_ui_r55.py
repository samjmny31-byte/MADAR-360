from portal_ui_r53b import shell,e
from learning_exam_policy_r53b import MARKS

def attendance_page(v,csrf,preview=False):
    lecturer=v['role']=='lecturer';title='التحضير وتصحيح الحضور' if lecturer else 'اعتماد كشوف التحضير';sections=''
    labels={'pending':'بانتظار المراجعة','approved':'معتمد','rejected':'مرفوض'}
    for s in v['sections']:
        roster={r['id']:r['name'] for r in s['roster']}
        table=''.join(f'<tr><td>{e(r["name"])}</td><td>{e(r["mark"] or "غير مسجل")}</td></tr>' for r in s['roster'])
        body=f'<article><h3>السجل المعتمد</h3><table style="width:100%;text-align:right"><thead><tr><th>الطالب</th><th>الحالة</th></tr></thead><tbody>{table}</tbody></table></article>'
        if s['canSubmit'] and roster:
            fields=''.join(f'<label>{e(r["name"])}<select data-enrollment="{e(r["id"])}" required><option value="">اختر الحالة</option>'+''.join(f'<option{" selected" if r["mark"]==m else ""}>{e(m)}</option>' for m in MARKS)+'</select></label>' for r in s['roster'])
            body+=f'<article><h3>إرسال كشف أو طلب تصحيح</h3><form data-att-action="submit"><input type="hidden" name="section" value="{e(s["id"])}">{fields}<label>سبب التقديم / التصحيح<textarea name="reason" required maxlength="2000"></textarea></label><button>إرسال للمراجعة</button></form></article>'
        for r in reversed(s['requests']):
            old={x['enrollment']:x['mark'] for x in r['previous']};marks=''.join(f'<p>{e(roster.get(x["enrollment"],x["enrollment"]))} · {e(old.get(x["enrollment"],"غير مسجل"))} ← {e(x["mark"])}</p>' for x in r['marks'])
            body+=f'<article><span class="tag">{labels[r["status"]]}</span><h3>طلب تحضير</h3><small><bdi>{e(r["id"])}</bdi></small><p class="pre">{e(r["reason"])}</p>{marks}'
            if r['status']!='pending':body+=f'<p class="pre">قرار القسم: {e(r["decision"])}</p>'
            elif not lecturer:
                for op,label in [('approve','اعتماد الكشف'),('reject','رفض الطلب')]:body+=f'<form data-att-action="{op}"><input type="hidden" name="id" value="{e(r["id"])}"><label>سبب القرار<textarea name="reason" required maxlength="2000"></textarea></label><button>{label}</button></form>'
            body+='</article>'
        sections+=f'<section><h2>{e(s["title"])}</h2><p><bdi>{e(s["id"])}</bdi> · {e(s["date"])}</p>{body}</section>'
    pending=sum(r['status']=='pending' for s in v['sections'] for r in s['requests']);total=sum(len(s['roster']) for s in v['sections'])
    nav='<a href="/connected">بوابة المحاضر</a>' if lecturer else '<a href="/dashboard">الرئيسية</a> <a href="/learning">التعلم والتحضير</a>'
    hero=f'<div class="hero"><small>MADAR NEXT · R55</small><h1>{title}</h1><p>إرسال ومراجعة مستقلة، مع حفظ الحالة السابقة وسجل القرار. بيانات تجريبية فقط.</p><div class="metrics"><div><b>{len(v["sections"])}</b><span>الشعب</span></div><div><b>{total}</b><span>الطلاب</span></div><div><b>{pending}</b><span>طلبات معلقة</span></div></div></div>'
    result=shell(title,hero+f'<nav>{nav}</nav><div class="grid">{sections or "<section>لا توجد شعب مفوضة.</section>"}</div>',csrf,v['revision'],'attendance')
    return result.replace(b'/portal.js',b'/attendance55.js').replace(b'</head>',b'<style>body[data-mode=attendance] .grid{grid-template-columns:minmax(0,1fr)}body[data-mode=attendance] section{min-width:0}body[data-mode=attendance] article{overflow-wrap:anywhere}body[data-mode=attendance] section>article{margin-block:12px}body[data-mode=attendance] table td{padding:8px}</style></head>')
