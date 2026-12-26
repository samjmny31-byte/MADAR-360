"""Scoped daily planning extension; no new institutional delegation."""
from datetime import date,datetime,timezone
from html import escape
import uuid
from scoped_tasks_r46 import MAIN, ASSIGNMENTS, ORG, Tasks, Forbidden, NotFound, Conflict
from madar_local import dump,validate_store
from glass_workspace_r55c import dashboard_glass
from unified_workspace_r53 import overview
KEY='r55dPersonalPlanner'
def iso_day(x):
    if not isinstance(x,str) or len(x)!=10 or date.fromisoformat(x).isoformat()!=x:raise ValueError('Invalid day')
    return x

def read_plan(service,a):
    service._scope(a)
    with service.store.connect() as c:
        c.execute('BEGIN');s,task_rows,progress=service._load(c); rows=s.get(KEY,{}).get(a,[])
        if not isinstance(rows,list):raise ValueError('Invalid planner')
        institutional=[]
        for r in service._owned(task_rows,a):
            item=service._project(r,progress,a)
            try: day=iso_day(item['due'])
            except (ValueError,TypeError):continue
            institutional.append({'id':item['id'],'day':day,'title':item['title'],'status':item['status']})
        return {'tasks':rows,'institutional':institutional,'read_only':not Tasks.writable(a)}

def change_plan(service,a,body):
    service._scope(a)
    if not Tasks.writable(a):raise Forbidden()
    if not isinstance(body,dict):raise ValueError('Invalid planner action')
    op=body.get('op'); now=datetime.now(timezone.utc).isoformat()
    with service.store.connect() as c:
        c.execute('BEGIN IMMEDIATE');s,_,_=service._load(c);rows=s.setdefault(KEY,{}).setdefault(a,[])
        if op=='create':
            if set(body)!={'op','day','title','priority','request_id'}:raise ValueError('Invalid fields')
            day=iso_day(body['day']); title=body['title'];priority=body['priority'];rid=body['request_id']
            if not isinstance(title,str) or not 1<=len(title.strip())<=180 or priority not in ('normal','high') or not isinstance(rid,str) or str(uuid.UUID(rid))!=rid:raise ValueError('Invalid fields')
            prior=next((r for r in rows if r['id']==rid),None)
            if prior:
                if (prior['day'],prior['title'],prior['priority'])!=(day,title.strip(),priority):raise Conflict()
                return prior
            if len(rows)>=2000:raise Conflict()
            row={'id':rid,'day':day,'title':title.strip(),'priority':priority,'status':'open','revision':1,'created':now,'updated':now};rows.append(row)
        elif op=='status':
            if set(body)!={'op','id','revision','status'} or body['status'] not in ('open','done') or type(body['revision']) is not int:raise ValueError('Invalid fields')
            row=next((r for r in rows if r['id']==body['id']),None)
            if row is None:raise NotFound()
            if row['revision']!=body['revision']:raise Conflict()
            row['status']=body['status'];row['revision']+=1;row['updated']=now
        else:raise ValueError('Invalid action')
        validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');return row

def reporting_units(a):
    unit=ASSIGNMENTS[a]['unit']; return [x['name'] for x in ORG['units'] if x['parent']==unit]

def daily_dashboard(service,a,csrf,grants=None):
    raw=dashboard_glass(service,a,csrf).decode(); sub=reporting_units(a)
    if sub:
        # Organizational metadata only; no read delegation to subordinate records.
        extra='<section class="glass-panel daily-supervision"><h2>الإشراف والمتابعة</h2><p>ملخص مؤشرات التكليف الحالي أعلاه. الوحدات التابعة تنظيميًا:</p><div class="daily-units">'+''.join('<span>'+escape(n)+'</span>' for n in sub)+'</div>'+supervision_table(supervision_summary(service,a,grants))+'<small>بيانات الأقسام الأخرى لا تظهر دون تفويض صريح. الهيكل التنظيمي ليس تصريح وصول.</small></section>'
    else:extra=''
    return raw.replace('<main class="workspace">',f'<main class="workspace" data-daily="live" data-daily-csrf="{escape(csrf,quote=True)}">',1).replace('<div class="glass-bottom">',extra+'<div class="glass-bottom">',1).encode()

def validate_supervision_grants(grants):
    """Explicit pilot grants only, direct unit relationship, no audit/control delegation."""
    if not isinstance(grants,dict):raise ValueError('Invalid supervision grants')
    parents={u['id']:u['parent'] for u in ORG['units']}
    for lead,targets in grants.items():
        if lead not in ASSIGNMENTS or not Tasks.writable(lead) or not isinstance(targets,list) or any(not isinstance(t,str) for t in targets) or len(targets)!=len(set(targets)):raise ValueError('Invalid supervisor grant')
        for t in targets:
            if t not in ASSIGNMENTS or t==lead or ASSIGNMENTS[t]['unit'] in ('AUDIT','EXAMS') or parents.get(ASSIGNMENTS[t]['unit'])!=ASSIGNMENTS[lead]['unit']:raise ValueError('Invalid direct-report grant')
    return {k:tuple(v) for k,v in grants.items()}

def supervision_summary(service,a,grants=None):
    service._scope(a); result=[]
    for t in (grants or {}).get(a,()):
        rows=service.listing(t)['tasks'];result.append({'assignment':t,'title':ASSIGNMENTS[t]['title'],'open':sum(r['status'] in ('open','working','returned') for r in rows),'review':sum(r['status']=='review' for r in rows),'done':sum(r['status']=='done' for r in rows)})
    return result

def supervision_table(rows,preview=False):
    if not rows:return '<p class="daily-supernote">لا توجد تفويضات تجريبية لعرض مؤشرات المرؤوسين.</p>'
    caption='مؤشرات المهام الاصطناعية من نطاقات المعاينة، لا صلاحيات تشغيلية' if preview else 'مؤشرات عددية للمهام المؤسسية حسب التفويض التجريبي الصريح، دون محتوى المهام الشخصية أو بياناتها'
    return '<p class="daily-supernote">'+caption+'</p><div class="r53-table"><table><thead><tr><th>التكليف</th><th>مفتوحة</th><th>للمراجعة</th><th>معتمدة</th></tr></thead><tbody>'+''.join(f'<tr><td>{escape(x["title"])}</td><td>{x["open"]}</td><td>{x["review"]}</td><td>{x["done"]}</td></tr>' for x in rows)+'</tbody></table></div>'
