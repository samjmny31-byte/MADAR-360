from portal_ui_r53b import shell,section,e

def connected_page(v,csrf):
    guardian=v['role']=='guardian';title='بوابة ولي الأمر' if guardian else 'بوابة المحاضر';records=v['records'];out=''
    for r in records:
        if guardian:
            student=r['student'];courses=''.join(f'<article><h3>{e(x["name"])}</h3><p>النتيجة المنشورة: <bdi>{e(x["grade"] if x["grade"] is not None else "غير منشورة")}</bdi></p></article>' for x in r['courses'])
            att=''.join(f'<article>{e(x["course"])} · <bdi>{e(x["date"])}</bdi> · {e(x["mark"])}</article>' for x in r['attendance'])
            out+=f'<section><h2>{e(student["name"])}</h2><p>{e(student["program"])}</p><div class="record-columns"><div><h3>المقررات والنتائج</h3>{courses or "<p>لا توجد مقررات.</p>"}</div><div><h3>الحضور المسجل</h3>{att or "<p>لا توجد سجلات حضور.</p>"}</div></div></section>'
        else:
            roster=''.join(f'<article>{e(x["name"])} · <bdi>{e(x["id"])}</bdi></article>' for x in r['roster']);acts=''.join(f'<article><h3>{e(x["title"])}</h3><p>التسليمات: {x["submitted"]} · المقيّمة: {x["reviewed"]}</p></article>' for x in r['activities'])
            out+=f'<section><h2>{e(r["course"])}</h2><p><bdi>{e(r["section"])}</bdi></p><div class="record-columns"><div><h3>كشف الشعبة</h3>{roster or "<p>لا توجد تسجيلات.</p>"}</div><div><h3>أنشطة التعلم</h3>{acts or "<p>لا توجد أنشطة.</p>"}</div></div></section>'
    counts=[(len(records),'طلاب مرتبطون' if guardian else 'شعب مفوضة'),(sum(len(r['courses']) if guardian else len(r['roster']) for r in records),'مقررات مسجلة' if guardian else 'طلاب مسجلون'),(sum(sum(x['grade'] is not None for x in r['courses']) if guardian else len(r['activities']) for r in records),'نتائج منشورة' if guardian else 'أنشطة تعليمية')]
    metrics=''.join(f'<div><b>{n}</b><span>{label}</span></div>' for n,label in counts)
    hero=f'<div class="hero"><small>CONNECTED CAMPUS · R53C</small><h1>{title}</h1><p>مساحة قراءة مقيدة بالتفويض التجريبي الصريح، دون تعديل السجلات.</p><div class="metrics">{metrics}</div></div>'
    return shell(title,hero+'<nav><a href="#records">السجلات المصرح بها</a></nav><div class="grid" id="records">'+out+'</div>',csrf,0,'connected').replace(b'</head>', b'<style>body[data-mode=connected] #records{grid-template-columns:1fr}.record-columns{display:grid;grid-template-columns:1fr 1fr;gap:18px}.record-columns>div{min-width:0}.record-columns>div>h3{padding:10px 0;border-bottom:1px solid #e1e6f0}@media(max-width:720px){.record-columns{grid-template-columns:1fr;gap:8px}}</style></head>')
