from portal_ui_r53b import shell,e
from scoped_academic_r53b_base import CONTROL

def grades_page(v,csrf):
    role=v['role'];p=v['principal'];titles={'student':'تظلمات النتائج','lecturer':'اقتراح الدرجات والتصحيح','operator':'مراجعة الدرجات والتظلمات'};title=titles[role];out=''
    def form(op,key,val,label,extra=''):
        return f'<form data-grade-action="{op}"><input type="hidden" name="{key}" value="{e(val)}">{extra}<label>السبب<textarea name="reason" required maxlength="2000"></textarea></label><button>{label}</button></form>'
    labels={'pending':'قيد المراجعة','endorsed':'موصى به من القسم','approved':'معتمد','rejected':'مرفوض'}
    for x in v['items']:
        out+=f'<section><h2>{e(x["course"])}</h2><p>{e(x["name"])} · <bdi>{e(x["section"])}</bdi></p><article><h3>الدرجة الحالية</h3><p>{e(x["gradeStatus"])} · {sum(x["grade"]) if x["grade"] is not None else "—"}</p></article>'
        if x['canAppeal']:out+=form('appeal','enrollment',x['id'],'تقديم تظلم')
        if x['canPropose']:
            a=next((r['id'] for r in x['requests'] if r['type']=='appeal' and r['status']=='pending'),'');fields=f'<input type="hidden" name="appeal" value="{e(a)}">'+''.join(f'<label>{e(z["name"])} / {z["max"]}<input data-score type="number" min="0" max="{z["max"]}" required value="{x["grade"][i] if x["grade"] is not None else ""}"></label>' for i,z in enumerate(x['parts']));out+=form('propose','enrollment',x['id'],'إرسال اقتراح للقسم',fields)
        for r in reversed(x['requests']):
            out+=f'<article><span class="tag">{labels[r["status"]]}</span><h3>{"تظلم طالب" if r["type"]=="appeal" else "اقتراح محاضر"}</h3><p class="pre">{e(r["reason"])}</p>'
            if r['type']=='proposal':out+=f'<p>السابق: {e(r["previous"])} · المقترح: {e(r["scores"])}</p>'
            if 'endorsement' in r:out+=f'<p>توصية القسم: {e(r["endorsement"])}</p>'
            if 'decision' in r:out+=f'<p>القرار: {e(r["decision"])}</p>'
            if role=='operator' and r['status'] in ('pending','endorsed'):
                if v['open'] and p!=CONTROL and r['type']=='proposal' and r['status']=='pending':out+=form('endorse','id',r['id'],'التوصية بالاعتماد')
                if v['open'] and p==CONTROL and r['type']=='proposal' and r['status']=='endorsed':out+=form('approve','id',r['id'],'اعتماد الكنترول')
                if p==CONTROL or (r['type']=='proposal' and r['status']=='pending'):out+=form('reject','id',r['id'],'رفض الطلب')
            out+='</article>'
        out+='</section>'
    if v['analysis']:
        rows=''.join(f'<tr><td>{e(x["course"])}</td><td>{x["enrolled"]}</td><td>{x["published"]}</td><td>{x["unpublished"]}</td><td>{e(x["mean"] if x["mean"] is not None else "—")}</td><td>{e(x["minimum"] if x["minimum"] is not None else "—")}</td><td>{e(x["maximum"] if x["maximum"] is not None else "—")}</td></tr>' for x in v['analysis']);out='<section><h2>تحليل النتائج المنشورة</h2><p>المتوسط الحسابي للدرجات المنشورة فقط؛ لا يمثل المعدل الأكاديمي أو حكم النجاح.</p><div style="overflow:auto"><table style="width:100%;text-align:right"><thead><tr><th>المقرر</th><th>المسجلون</th><th>المنشور</th><th>غير المنشور</th><th>المتوسط</th><th>الأدنى</th><th>الأعلى</th></tr></thead><tbody>'+rows+'</tbody></table></div></section>'+out
    nav='/portal' if role=='student' else '/connected' if role=='lecturer' else '/academic'
    body=f'<div class="hero"><small>MADAR NEXT · R55B</small><h1>{title}</h1><p>مسار تجريبي مستقل: المحاضر ← القسم ← الكنترول. لا تعديل للفصل المغلق.</p><div class="metrics"><div><b>{len(v["items"])}</b><span>السجلات المصرح بها</span></div><div><b>{sum(r["status"] in ("pending","endorsed") for x in v["items"] for r in x["requests"])}</b><span>الطلبات المعلقة</span></div></div></div><nav><a href="{nav}">العودة إلى مساحة العمل</a></nav><div class="grid">{out or "<section>لا توجد سجلات</section>"}</div>'
    return shell(title,body,csrf,v['revision'],'grades').replace(b'/portal.js',b'/grades55b.js')
