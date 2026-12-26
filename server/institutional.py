"""Read only, scoped projections and pilot assignment provisioning."""
from datetime import date,datetime,timedelta,timezone
from contextlib import closing
from urllib.parse import parse_qs
from collections import Counter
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
    def group(d):
        return {'today':d,'week':d.isocalendar()[:2],'month':(d.year,d.month),'half':(d.year,(d.month-1)//6),'year':d.year,'all':0}[period]
    target=group(anchor)
    base=lib.reports(tasks,a,grants)
    counts=Counter(e['kind'] for e in base['events'] if group(date.fromisoformat(e['day']))==target)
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
    return dict(assignment=a,period=period,anchor=anchor.isoformat(),counts=dict(counts),current=current,undated=base['undated'])

def render(data):
    titles=dict(task_due='استحقاق مهمة',plan_due='موعد شخصي',workflow_due='استحقاق تكليف',workflow_create='إسناد تكليف',workflow_approve='اعتماد إنجاز',form_create='إنشاء معاملة',form_submit='تقديم',form_approve='اعتماد',form_return='إرجاع',form_reject='رفض',form_archive='أرشفة')
    def rows(d):
        return ''.join('<article>'+html.escape(titles.get(k,k))+'<strong>'+str(v)+'</strong></article>' for k,v in d.items()) or '<p>لا توجد حركات مؤرخة ضمن الفترة.</p>'
    options=''.join(f'<option value="{k}" {"selected" if data["period"]==k else ""}>{label}</option>' for k,label in [('all','الكل'),('today','يوم'),('week','أسبوع'),('month','شهر'),('half','نصف سنة'),('year','سنة')])
    return f"""<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | التقارير</title>
    <style>body{{font:17px Tahoma,sans-serif;margin:4% auto;max-width:980px;padding:16px;color:#12365d;background:#f3f6fa}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}}article,form{{background:white;padding:20px;border-radius:14px}}strong{{display:block;font-size:30px;color:#1646c8;margin-top:12px}}select,input,button{{padding:10px;border:1px solid #aac0da;border-radius:8px;margin:4px;font:inherit}}button{{color:white;background:#1646c8}}@media print{{form,a,button{{display:none}}}}</style>
    <a href="/dashboard">مساحة العمل</a><h1>مركز التقارير المؤسسية</h1><p>نطاق التكليف {html.escape(data['assignment'])} • بيانات تجريبية</p>
    <form><label>الفترة<select name="period">{options}</select></label><label>التاريخ المرجعي<input type="date" name="anchor" value="{data['anchor']}" required></label><button>عرض</button></form>
    <h2>حركة المهام والمعاملات خلال الفترة</h2><section>{rows(data['counts'])}</section><p>الحركات المستبعدة لغياب التاريخ {data['undated']}</p>
    <h2>السجلات المتاحة حاليًا</h2><p>تعتمد الأعداد على صلاحيتك الحالية ولا تتغير بفلتر الفترة.</p><section>{rows(data['current'])}</section></html>""".encode()
