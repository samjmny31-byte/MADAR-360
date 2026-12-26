"""Institutional assignments: explicit direct-report grants, no business approvals."""
from datetime import datetime, timezone
from html import escape
from contextlib import closing
import re, uuid, json
from scoped_tasks_r46 import ASSIGNMENTS, Tasks, MAIN, Forbidden, Conflict, NotFound, ROOT
from madar_local import dump, validate_store
from daily_workspace_r55d import iso_day
KEY='r55hInstitutionalWorkflow'
UNITS={m.group(1):m.group(2).strip() for m in re.finditer(r'^\| `(M\d{3})` \| ([^|]+?) \(', (ROOT/'REQUIREMENTS_INDEX.md').read_text(encoding='utf-8'),re.M)}
assert len(UNITS)==24

def targets(a,grants):
    return [t for t in grants.get(a,()) if Tasks.writable(a) and Tasks.writable(t) and ASSIGNMENTS[t]['person']!=ASSIGNMENTS[a]['person']]
def now():return datetime.now(timezone.utc).isoformat()
def string(x,n):
    if not isinstance(x,str) or not 1<=len(x.strip())<=n:raise ValueError('Invalid text')
    return x.strip()
def read(service,a,grants):
    service._scope(a); allowed=targets(a,grants)
    with closing(service.store.connect()) as c,c:
        c.execute('BEGIN');s,_,_=service._load(c); allrows=s.get(KEY,[])
        rows=[r for r in allrows if r['assignee']==a or (r['issuer']==a and r['assignee'] in allowed)]
    return {'assignment':a,'read_only':not Tasks.writable(a),'targets':[{'id':t,'title':ASSIGNMENTS[t]['title']} for t in allowed], 'units':UNITS,'tasks':rows}
def change(service,a,grants,b):
    service._scope(a)
    if not Tasks.writable(a):raise Forbidden()
    if not isinstance(b,dict):raise ValueError('Invalid payload')
    op=b.get('op'); at=now(); allowed=targets(a,grants)
    with closing(service.store.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE');s,_,_=service._load(c);rows=s.setdefault(KEY,[])
        if op=='create':
            if set(b)!={'op','id','assignee','unit','title','details','due','priority'}:raise ValueError('Invalid fields')
            rid=b['id'];t=b['assignee'];unit=b['unit'];priority=b['priority']
            if not isinstance(rid,str) or str(uuid.UUID(rid))!=rid or not isinstance(t,str) or not isinstance(unit,str) or unit not in UNITS or priority not in ('normal','high','urgent'):raise ValueError('Invalid fields')
            if t not in allowed:raise Forbidden()
            fields={'id':rid,'issuer':a,'assignee':t,'unit':unit,'title':string(b['title'],180),'details':string(b['details'],2000),'due':iso_day(b['due']),'priority':priority}
            old=next((r for r in rows if r['id']==rid),None)
            if old:
                if all(old[k]==v for k,v in fields.items()):return old
                raise Conflict()
            if len(rows)>=10000:raise Conflict()
            row=fields|{'status':'open','revision':1,'created':at,'history':[{'actor':a,'op':'create','at':at,'note':''}]};rows.append(row)
        else:
            if set(b)!={'op','id','revision','note'} or type(b['revision']) is not int or not isinstance(b['id'],str):raise ValueError('Invalid fields')
            note=string(b['note'],2000);row=next((r for r in rows if r['id']==b['id'] and (r['assignee']==a or r['issuer']==a and r['assignee'] in allowed)),None)
            if row is None:raise NotFound()
            transitions={'start':(('open','returned'),'working','assignee'),'submit':(('working',),'review','assignee'),'return':(('review',),'returned','issuer'),'approve':(('review',),'done','issuer')}
            if op not in transitions:raise ValueError('Invalid action')
            prior,state,actor=transitions[op]
            if row[actor]!=a or actor=='issuer' and row['assignee'] not in allowed:raise Forbidden()
            if row['revision']!=b['revision'] or row['status'] not in prior:raise Conflict()
            if len(row['history'])>=200:raise Conflict()
            row['status']=state;row['revision']+=1;row['history'].append({'actor':a,'op':op,'at':at,'note':note})
        validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');return row

def page(csrf):
    return (ROOT/'workflow_r55h.html').read_text(encoding='utf-8').replace('__CSRF__',escape(csrf,quote=True)).encode()
def decorate(content):
    return content.replace(b'<div class="glass-bottom">', '<section class="glass-panel" style="margin:16px 0"><h2>مركز التكليف المؤسسي</h2><p>استلام الأعمال وتكليف الموظفين ومراجعة الإنجاز وفق التفويض الصريح.</p><a class="glass-action" href="/workflow55h">فتح مركز التكليف والمتابعة ←</a></section><div class="glass-bottom">'.encode(),1)

def recurring(service,auth,a,grants,b):
    """Schedule a bounded series in the existing work queue. Never infer grants."""
    from datetime import date,timedelta
    from transfer_r56v import eligible
    from hashlib import sha256
    if set(b)!={'op','id','assignee','unit','title','details','due','priority','every','end'}:
        raise ValueError()
    rid=b['id']
    if not isinstance(rid,str) or str(uuid.UUID(rid))!=rid or b['op']!='repeat':raise ValueError()
    t=b['assignee']
    if t not in targets(a,grants):raise Forbidden()
    if b['every'] not in ('daily','weekly') or b['unit'] not in UNITS or b['priority'] not in ('normal','high','urgent'):raise ValueError()
    start=date.fromisoformat(iso_day(b['due']))
    span=(date.fromisoformat(iso_day(b['end']))-start).days
    step=1 if b['every']=='daily' else 7
    if not 0<=span<=90 or span//step>=30:raise ValueError()
    fields=dict(issuer=a,assignee=t,unit=b['unit'],priority=b['priority'],
                title=string(b['title'],180),details=string(b['details'],2000))
    signature=sha256(json.dumps(b,sort_keys=True).encode()).hexdigest()
    with closing(auth.connect()) as ac,ac,closing(service.store.connect()) as c,c:
        ac.execute('BEGIN IMMEDIATE')
        if not eligible(ac,t) or not eligible(ac,a):raise Forbidden()
        c.execute('BEGIN IMMEDIATE')
        state,_,_=service._load(c)
        rows=state.setdefault(KEY,[])
        batches=state.setdefault('recurringBatchesV1',{})
        if rid in batches:
            if batches[rid]['issuer']!=a or batches[rid]['signature']!=signature:raise Conflict()
            return {'id':rid,'count':batches[rid]['count']}
        dates=[(start+timedelta(days=i)).isoformat() for i in range(0,span+1,step)]
        if len(batches)>=500 or len(rows)+len(dates)>10000:raise Conflict()
        at=now()
        for day in dates:
            rows.append(dict(fields,id=str(uuid.uuid4()),due=day,status='open',revision=1,created=at,
                        history=[dict(actor=a,op='create',at=at,note='')]))
        batches[rid]=dict(issuer=a,signature=signature,count=len(dates))
        validate_store(MAIN,state)
        c.execute('UPDATE stores SET value=? WHERE key=?',(dump(state),MAIN))
        c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
        return {'id':rid,'count':len(dates)}
