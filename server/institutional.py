"""Read only, scoped projections and pilot assignment provisioning."""
from datetime import date,datetime,timedelta,timezone
from contextlib import closing
from urllib.parse import parse_qs
from report_period import compare
import secrets,html
import library_r55j as lib
import custody_r56w as custody
import payroll_r56x as payroll
from scoped_tasks_r46 import ASSIGNMENTS,Forbidden
from secure_review_r45_next import digest

def provision(auth,password):
    admin='madar-admin'
    auth.create_bound(admin,password,'BYC-A-037')
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        taken={r[0] for r in c.execute('select assignment from assignment_bindings')}
        for code in sorted(set(ASSIGNMENTS)-taken):
            name='position-'+code[-3:]
            c.execute('insert into accounts values(?,?,?,?,0)',(name,'operator',secrets.token_bytes(16),secrets.token_bytes(32)))
            c.execute('insert into assignment_bindings values(?,?)',(name,code))
        auth.event(c,admin,'trial.positions','ok','Unassigned positions disabled')

def report(auth,tasks,s,grants,query):
    if s['role']!='operator':raise Forbidden()
    a=s['assignment']
    q=parse_qs(query,max_num_fields=4)
    period=q.get('period',['all'])[0]
    anchor=date.fromisoformat(q['anchor'][0]) if 'anchor' in q else datetime.now(timezone(timedelta(hours=3))).date()
    base=lib.reports(tasks,a,grants)
    counts,comparison=compare(base['events'],anchor,period)
    academic_summary=None
    import academic_r57 as academic
    if academic.permitted(s):
        scoped=academic.read(auth,tasks,s)
        published=[r for r in scoped['results'] if r['status']!='unpublished']
        academic_summary={
            'الشعب المتاحة':len(scoped['sections']),
            'التخصصات الممثلة':len({r['program'] for r in scoped['sections']}),
            'التعويضات المعتمدة':sum(r['status']=='approved' for r in scoped['makeups']),
            'النتائج المنشورة':len(published),
            'اجتازت عتبة المقرر':sum(r['status']=='pass' for r in published),
            'دون عتبة المقرر':sum(r['status']=='fail' for r in published),
        }
    current={}
    for name,fn in (
        ('المهام',lambda:tasks.listing(a)['tasks']),
        ('التكليفات المؤسسية',lambda:lib.workflow.read(tasks,a,grants)['tasks']),
        ('المعاملات',lambda:tasks.list_forms(a)['forms']),
        ('خدمات المكتب',lambda:tasks.office(a)['records']),
        ('المخطط الشخصي',lambda:lib.read_plan(tasks,a)['tasks']),
        ('القيود المالية',lambda:tasks.finance(a)['journals']),
        ('الشعب الأكاديمية',lambda:tasks.academic(a)['sections']),
        ('سجلات الدرجات والتظلمات',lambda:tasks.grades55b(a,'operator')['items']),
        ('شعب التعلم والاختبارات',lambda:tasks.learning(a)['sections']),
        ('شعب التحضير',lambda:tasks.attendance55(a,'operator')['sections']),
        ('كشوف الرواتب',lambda:payroll.read(auth,tasks,s)['rows']),
        ('العهد',lambda:custody.read(auth,tasks,s)['records'])):
        try:current[name]=len(fn())
        except Forbidden:continue
    return dict(assignment=a,period=period,anchor=anchor.isoformat(),counts=counts,comparison=comparison,academic=academic_summary,current=current,undated=base['undated'])

def render(data):
    titles=dict(task_due='استحقاق مهمة',plan_due='موعد شخصي',workflow_due='استحقاق تكليف',workflow_create='إسناد تكليف',workflow_approve='اعتماد إنجاز',form_create='إنشاء معاملة',form_submit='تقديم',form_approve='اعتماد',form_return='إرجاع',form_reject='رفض',form_archive='أرشفة')
    def rows(d):
        return ''.join('<article>'+html.escape(titles.get(k,k))+'<strong>'+str(v)+'</strong></article>' for k,v in d.items()) or '<p>لا توجد حركات مؤرخة ضمن الفترة.</p>'
    options=''.join(f'<option value="{k}" {"selected" if data["period"]==k else ""}>{label}</option>' for k,label in [('all','الكل'),('today','يوم'),('week','أسبوع'),('month','شهر'),('half','نصف سنة'),('year','سنة')])
    academic=''
    if data.get('academic') is not None:
        academic=('<h2>المتابعة الأكاديمية الحالية</h2><p>ضمن نطاق تكليفك فقط. تُحسب النتائج المنشورة لكل مقرر، ولا تمثل معدل الطالب. الأعداد الحالية مستقلة عن الفترة.</p>'
                  '<section>'+rows(data['academic'])+'</section><a href="/academic57">عرض الشعب والتعويضات والنتائج</a>')
    comparison=''
    prev=data.get('comparison')
    if prev:
        cards=[]
        for key,change in prev['delta'].items():
            cards.append(f'<article>{html.escape(titles.get(key,key))}<strong>{data["counts"].get(key,0)}</strong>'
                         f'السابق {prev["counts"].get(key,0)} · الفرق <bdi dir="ltr">{change:+d}</bdi></article>')
        comparison=(f'<p>بداية الفترة <bdi>{prev["current_start"]}</bdi> · مقارنة بالفترة من <bdi>{prev["start"]}</bdi> إلى <bdi>{prev["end"]}</bdi></p>'
                    '<section>'+(''.join(cards) or '<p>لا توجد حركات في الفترتين.</p>')+'</section>'
                    '<p>المقارنة حسب تاريخ الحركة في السجلات المتاحة حاليًا. يبدأ الأسبوع يوم الاثنين.</p>')
    return f"""<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | التقارير</title>
    <style>body{{font:17px Tajawal,Tahoma,sans-serif;margin:4% auto;max-width:980px;padding:16px;color:#382f25;background:#f4efe5}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}}article,form{{background:white;padding:20px;border-radius:14px}}strong{{display:block;font-size:30px;color:#805124;margin-top:12px}}select,input,button{{padding:10px;border:1px solid #dfcaa6;border-radius:8px;margin:4px;font:inherit}}button{{color:white;background:#805124}}article{{border:1px solid #dfcaa6}}form{{display:flex;flex-wrap:wrap;gap:10px;align-items:end}}label{{display:grid;min-width:0}}input,select,button{{max-width:100%;box-sizing:border-box;min-height:44px}}a{{color:#805124}}@media print{{form,a,button{{display:none}}}}</style>
    <a href="/dashboard">مساحة العمل</a><h1>مركز التقارير المؤسسية</h1><p>نطاق التكليف {html.escape(data['assignment'])} • بيانات تجريبية</p>
    <form><label>الفترة<select name="period">{options}</select></label><label>التاريخ المرجعي<input type="date" name="anchor" value="{data['anchor']}" required></label><button>عرض</button></form>
    <h2>حركة المهام والمعاملات خلال الفترة</h2>{comparison or "<section>"+rows(data['counts'])+"</section>"}<p>الحركات المستبعدة لغياب التاريخ {data['undated']}</p>
    {academic}<h2>السجلات المتاحة حاليًا</h2><p>تعتمد الأعداد على صلاحيتك الحالية ولا تتغير بفلتر الفترة.</p><section>{rows(data['current'])}</section></html>""".encode()
