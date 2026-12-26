"""R56V: transfer open institutional work between explicitly granted assignments.
No identity reassignment, personal records, or expansion of business permissions."""
from contextlib import closing
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict, NotFound, MAIN
from madar_local import dump, validate_store
from workflow_r55h import KEY, targets, now, string
from transition_r56h import blocked
from handover_r55i import _load as holder_state

def eligible(c, a):
    if blocked(c,a):return False
    return bool(c.execute("SELECT 1 FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE b.assignment=? AND a.role='operator' AND a.active=1",(a,)).fetchone())

def options(c, a, grants, row):
    return [{'id':t,'title':ASSIGNMENTS[t]['title']} for t in targets(a,grants)
            if t!=row['assignee'] and ASSIGNMENTS[t]['person']!=ASSIGNMENTS[row['assignee']]['person'] and eligible(c,t)]

def read(auth, service, s, grants):
    if s['role']!='operator':raise Forbidden()
    a=s['assignment'];allowed=targets(a,grants)
    with closing(auth.connect()) as c, closing(service.store.connect()) as d:
        c.execute('BEGIN');d.execute('BEGIN')
        if not eligible(c,a):raise Forbidden()
        _,h=holder_state(c)
        store,_,_=service._load(d)
        rows=[]
        for r in store.get(KEY,[]):
            if r['issuer']!=a or r['assignee'] not in allowed:continue
            x={k:r[k] for k in ('id','title','assignee','status','revision','unit','due')}
            x['assignee_title']=ASSIGNMENTS[r['assignee']]['title']
            x['targets']=options(c,a,grants,r) if r['status']=='open' and h['holders'].get(r['assignee'])==ASSIGNMENTS[r['assignee']]['person'] else []
            x['transfers']=[e for e in r['history'] if e.get('op')=='transfer']
            rows.append(x)
        return {'assignment':a,'csrf':s['csrf'],'records':rows,'mode':'pilot'}

def transfer(auth,service,s,grants,b):
    if s['role']!='operator':raise Forbidden()
    if not isinstance(b,dict) or set(b)!={'id','revision','target','reason'} or type(b['revision']) is not int or not isinstance(b['id'],str) or not isinstance(b['target'],str):raise ValueError('Invalid transfer')
    reason=string(b['reason'],500);a=s['assignment'];allowed=targets(a,grants)
    # Server write gate serializes this with account/transition mutations.
    with closing(auth.connect()) as c, closing(service.store.connect()) as d,d:
        c.execute('BEGIN')
        if not eligible(c,a) or auth.binding(s['user'])!=a:raise Forbidden()
        _,h=holder_state(c)
        d.execute('BEGIN IMMEDIATE');store,_,_=service._load(d);rows=store.get(KEY,[])
        found=[r for r in rows if r['id']==b['id']]
        if len(found)!=1 or found[0]['issuer']!=a or found[0]['assignee'] not in allowed:raise NotFound()
        row=found[0];source=row['assignee'];target=b['target']
        if row['revision']!=b['revision'] or row['status']!='open' or len(row['history'])>=200:raise Conflict()
        if h['holders'].get(source)!=ASSIGNMENTS[source]['person']:raise Conflict()
        if target not in {x['id'] for x in options(c,a,grants,row)}:raise Forbidden()
        # Immutable historical attribution in the same transaction as reassignment.
        entry={'actor':a,'op':'transfer','at':now(),'note':reason,'account':s['user'],'from':source,'to':target,
               'actor_person':ASSIGNMENTS[a]['person'],'from_person':ASSIGNMENTS[source]['person'],'to_person':ASSIGNMENTS[target]['person']}
        row['assignee']=target;row['revision']+=1;row['history'].append(entry)
        validate_store(MAIN,store)
        d.execute('UPDATE stores SET value=? WHERE key=?',(dump(store),MAIN))
        d.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
        return row

def page():
    return """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | نقل المسؤوليات</title><link rel="stylesheet" href="/accounts56f.css"><script defer src="/transfer56v.js"></script></head><body><main><header><div><small>MADAR 360 · R56V · RESPONSIBILITY</small><h1>نقل المسؤوليات المؤسسية</h1><p>إعادة إسناد المهام المفتوحة ضمن نطاق إشرافك المعتمد، دون نقل الحسابات أو الملفات الشخصية.</p></div><a href="/workflow55h">المهام المؤسسية</a></header><div id="transfer"></div></main></body></html>""".encode()
