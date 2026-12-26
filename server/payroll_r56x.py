"""Synthetic preparation and pending accrual requests. No disbursement."""
from contextlib import closing
from datetime import date
import re,uuid
from scoped_tasks_r46 import ASSIGNMENTS, MAIN, Forbidden, Conflict, NotFound
from scoped_finance_r51c import MAKER as ACCOUNTING, REVIEWER, amount, day, independent
from madar_local import dump,validate_store
from transfer_r56v import eligible
from workflow_r55h import now,string
MAKER='BYC-A-045'
RECIPIENTS=('BYC-A-007','BYC-A-008')
ROLES={MAKER,REVIEWER,ACCOUNTING}
KEY='r56xPayrollPreparation'
LIMIT=500

def permitted(s):return s.get('role')=='operator' and s.get('assignment') in ROLES

def period_ok(d,p,month,require_open=True):
    if not isinstance(month,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month):raise ValueError('Invalid month')
    from calendar import monthrange
    y,m=map(int,month.split('-'));start=date(y,m,1).isoformat();end=date(y,m,monthrange(y,m)[1]).isoformat()
    q=next((q for q in d['periods'] if q['id']==p),None)
    if not q or not q['start']<=start<=end<=q['end']:raise Conflict()
    if require_open and (q['status']!='open' or any(r['status']=='closed' and start<=r['end'] for r in d['periods'])):raise Conflict()
    return q

def calc(base,add,ded):
    amount(base)
    if any(type(x) is not int or not 0<=x<=10**12 for x in (add,ded)):raise ValueError('Invalid amounts')
    gross=amount(base+add)
    if ded>gross:raise ValueError('Deductions exceed gross')
    return gross,gross-ded

def records(st,d):
    rows=st.get(KEY,[])
    if not isinstance(rows,list) or len(rows)>LIMIT:raise Conflict()
    ids=set();active=set()
    for r in rows:
        if set(r)!={'id','assignment','person','period','month','base','add','ded','gross','net','reference','revision','status','events'}:raise Conflict()
        if r['id'] in ids or not re.fullmatch(r'PLT-PAY-[a-f0-9]{32}',r['id']):raise Conflict()
        ids.add(r['id']);a=r['assignment'];p=r['person'];period_ok(d,r['period'],r['month'],False)
        if a not in RECIPIENTS or p!=ASSIGNMENTS[a]['person'] or (r['gross'],r['net'])!=calc(r['base'],r['add'],r['ded']):raise Conflict()
        if not re.fullmatch(r'PLT-[A-Z0-9-]{1,48}',r['reference']):raise Conflict()
        ev=r['events'];seq={'pending':['submit'],'approved':['submit','approve'],'rejected':['submit','reject'],'cancelled':['submit','cancel']}.get(r['status'])
        if not isinstance(ev,list) or seq is None or [e['op'] for e in ev]!=seq or type(r['revision']) is not int or r['revision']!=len(ev):raise Conflict()
        for e in ev:
            actor=MAKER if e['op'] in ('submit','cancel') else REVIEWER
            if set(e)!={'op','actor','person','account','at','note'} or e['actor']!=actor or e['person']!=ASSIGNMENTS[actor]['person']:raise Conflict()
            string(e['note'],500);string(e['account'],100);string(e['at'],100)
        if r['status'] in ('pending','approved'):
            key=(p,r['month']);ref=('ref',r['reference'])
            if key in active or ref in active:raise Conflict()
            active.update((key,ref))
    return rows

def read(auth,service,s):
    if not permitted(s):raise Forbidden()
    a=s['assignment']
    with closing(auth.connect()) as c,closing(service.store.connect()) as db:
        c.execute('BEGIN');db.execute('BEGIN')
        if not eligible(c,a):raise Forbidden()
        st,d,_=service._finance(db);rows=records(st,d)
        visible=[r for r in rows if a!=ACCOUNTING or r['status']=='approved']
        by_source={j['payroll']:j for j in d['journals'] if 'payroll' in j}
        visible=[r|{'retry':by_source[r['id']]['id'] if by_source.get(r['id'],{}).get('status')=='rejected' else None,'accrual':by_source[r['id']]['status'] if r['id'] in by_source else None} for r in visible]
        return {'assignment':a,'csrf':s['csrf'],'rows':visible,'periods':[{'id':p['id'],'name':p['name'],'start':p['start'],'end':p['end']} for p in d['periods'] if p['status']=='open'] if a==MAKER else [],'recipients':[{'id':t,'title':ASSIGNMENTS[t]['title']} for t in RECIPIENTS if eligible(c,t)] if a==MAKER else [],'titles':{t:ASSIGNMENTS[t]['title'] for t in RECIPIENTS},'mode':'synthetic-net-accrual','separatePreparers':independent(ACCOUNTING,MAKER)}

def change(auth,service,s,b):
    if not permitted(s):raise Forbidden()
    a=s['assignment'];op=b.get('op') if isinstance(b,dict) else None
    fields={'accrue':{'op','id','revision'},'submit':{'op','assignment','period','month','base','add','ded','reference','note'},'approve':{'op','id','revision','note'},'reject':{'op','id','revision','note'},'cancel':{'op','id','revision','note'}}
    if op=='accrue' and 'retry' in b:fields[op].add('retry')
    if op not in fields or set(b)!=fields[op]:raise ValueError('Invalid fields')
    if op=='accrue':
        if a!=ACCOUNTING:raise Forbidden()
        from payroll_accrual import request
        with closing(auth.connect()) as c,closing(service.store.connect()) as db,db:
            c.execute('BEGIN')
            if not eligible(c,a) or auth.binding(s['user'])!=a:raise Forbidden()
            db.execute('BEGIN IMMEDIATE')
            state,finance,_=service._finance(db)
            result=request(service,c,state,finance,b)
            validate_store(MAIN,state)
            db.execute('UPDATE stores SET value=? WHERE key=?',(dump(state),MAIN))
            service._finance(db)
            db.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return result
    if a!=(MAKER if op in ('submit','cancel') else REVIEWER):raise Forbidden()
    note=string(b['note'],500)
    with closing(auth.connect()) as c,closing(service.store.connect()) as db,db:
        c.execute('BEGIN')
        if not eligible(c,a) or auth.binding(s['user'])!=a:raise Forbidden()
        db.execute('BEGIN IMMEDIATE');st,d,_=service._finance(db);rows=records(st,d)
        if op=='submit':
            t=b['assignment'];p=b['period'];month=b['month'];ref=b['reference']
            if t not in RECIPIENTS or not eligible(c,t) or not independent(MAKER,t) or not independent(REVIEWER,t):raise Forbidden()
            if not eligible(c,REVIEWER):raise Forbidden()
            period_ok(d,p,month);gross,net=calc(b['base'],b['add'],b['ded'])
            if not isinstance(ref,str) or not re.fullmatch(r'PLT-[A-Z0-9-]{1,48}',ref):raise ValueError('Synthetic reference required')
            person=ASSIGNMENTS[t]['person']
            if len(rows)>=LIMIT or any(r['status'] in ('pending','approved') and ((r['person'],r['month'])==(person,month) or r['reference']==ref) for r in rows):raise Conflict()
            r={'id':'PLT-PAY-'+uuid.uuid4().hex,'assignment':t,'person':person,'period':p,'month':month,'base':b['base'],'add':b['add'],'ded':b['ded'],'gross':gross,'net':net,'reference':ref,'revision':0,'status':'pending','events':[]};rows.append(r)
        else:
            if not isinstance(b['id'],str) or type(b['revision']) is not int:raise ValueError('Invalid revision')
            r=next((r for r in rows if r['id']==b['id']),None)
            if r is None:raise NotFound()
            if r['status']!='pending' or r['revision']!=b['revision']:raise Conflict()
            if op=='approve':
                if not independent(MAKER,REVIEWER) or not eligible(c,MAKER) or not eligible(c,r['assignment']):raise Forbidden()
                period_ok(d,r['period'],r['month'])
            r['status']={'approve':'approved','reject':'rejected','cancel':'cancelled'}[op]
        r['events'].append({'op':op,'actor':a,'person':ASSIGNMENTS[a]['person'],'account':s['user'],'at':now(),'note':note});r['revision']+=1;st[KEY]=rows
        records(st,d);validate_store(MAIN,st)
        db.execute('UPDATE stores SET value=? WHERE key=?',(dump(st),MAIN));db.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
        return {'id':r['id'],'status':r['status'],'revision':r['revision']}

def page():
    return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | المستحقات والرواتب</title><link rel="stylesheet" href="/payroll56x.css"><script defer src="/payroll56x.js"></script></head><body><main><header><div><small>MADAR 360 · R56X · PAYROLL</small><h1>إعداد المستحقات والرواتب</h1><p>استحقاقات تجريبية للمراجعة دون صرف نقدي.</p></div><a href="/dashboard">مساحة العمل</a></header><div id="payroll"></div></main></body></html>'''.encode()
