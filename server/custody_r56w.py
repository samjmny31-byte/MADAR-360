"""R56W isolated pilot: physical custody of capitalized equipment.
Accounting origin, center and asset profile remain immutable."""
from contextlib import closing
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict, NotFound, MAIN
from scoped_finance_r51c import MAKER, ROLES
from linked_finance_r51c import asset_proof, active
from madar_local import dump, validate_store
from transfer_r56v import eligible
from workflow_r55h import now, string

HOLDERS={'BYC-A-007','BYC-A-008'}
ACCESS=ROLES|HOLDERS
KEY='r56wPhysicalCustody'
def permitted(s):
    return s.get('role')=='operator' and s.get('assignment') in ACCESS
def labels(a):return ASSIGNMENTS[a]['title']
def asset(s,d,src):
    p,fp,evidence=asset_proof(s,d,src)
    if p['responsible'] not in HOLDERS or len(active(d,'capitalize',src,('posted',)))!=1:raise Conflict()
    # Do not silently replace a legacy custody history.
    if s['r15Assets'].get('custody'):raise Conflict()
    return p,fp
def load_record(store,src,p,fp):
    r=store.get(KEY,{}).get(src)
    if r is None:return {'holder':p['responsible'],'revision':0,'pending':None,'history':[],'proof':fp}
    if r['proof']!=fp or r['holder'] not in HOLDERS or type(r['revision']) is not int or r['revision']!=len(r['history']) or not 1<=r['revision']<=200:raise Conflict()
    # Replay the authoritative event sequence; a malformed stored state fails closed.
    holder=p['responsible']; pending=None
    for e in r['history']:
        op=e['op'];a=e['assignment']
        if op=='request' and pending is None and a==MAKER and e['from']==holder and e['to'] in HOLDERS-{holder}:
            pending={'from':holder,'to':e['to'],'reason':e['note'],'released':False}
        elif op=='release' and pending and not pending['released'] and a==holder:
            pending['released']=True
        elif op=='accept' and pending and pending['released'] and a==pending['to']:
            holder=a;pending=None
        elif op=='cancel' and pending and a in {MAKER,holder,pending['to']}:
            pending=None
        else:raise Conflict()
        if e['person']!=ASSIGNMENTS[a]['person']:raise Conflict()
    if holder!=r['holder'] or pending!=r['pending']:raise Conflict()
    return r
def allowed(c,a,r):
    if not eligible(c,a):return []
    p=r['pending'];h=r['holder']
    if p is None:
        return ['request'] if a==MAKER and all(eligible(c,t) for t in HOLDERS) else []
    ops=['cancel'] if a in {MAKER,h,p['to']} else []
    if not all(eligible(c,t) for t in HOLDERS|{MAKER}):return ops
    if a==h and not p['released']:ops.append('release')
    if a==p['to'] and p['released']:ops.append('accept')
    return ops
def visible(a,r):
    return a in ROLES or a==r['holder'] or bool(r['pending'] and a==r['pending']['to'])
def read(auth,service,s):
    if not permitted(s):raise Forbidden()
    a=s['assignment']
    with closing(auth.connect()) as c, closing(service.store.connect()) as db:
        c.execute('BEGIN');db.execute('BEGIN')
        if not eligible(c,a):raise Forbidden()
        st,d,_=service._finance(db);rows=[]
        for src in st.get('r15Assets',{}).get('profiles',{}):
            if not active(d,'capitalize',src,('posted',)):continue
            p,fp=asset(st,d,src);r=load_record(st,src,p,fp)
            if not visible(a,r):continue
            x={'id':src,'holder':r['holder'],'holder_title':labels(r['holder']),'revision':r['revision'],'pending':r['pending'],'ops':allowed(c,a,r),'target':next(iter(HOLDERS-{r['holder']})),'transfers':sum(e['op']=='accept' for e in r['history'])}
            if a in ROLES:x.update(cost=p['cost'],original=p['responsible'],history=r['history'])
            rows.append(x)
        return {'assignment':a,'csrf':s['csrf'],'records':rows,'titles':{k:labels(k) for k in HOLDERS},'mode':'isolated-pilot'}
def change(auth,service,s,b):
    if not permitted(s):raise Forbidden()
    if not isinstance(b,dict) or set(b)!={'id','revision','op','note'} or not isinstance(b['id'],str) or type(b['revision']) is not int or b['op'] not in ('request','release','accept','cancel'):raise ValueError('Invalid custody action')
    a=s['assignment'];note=string(b['note'],500);src=b['id'];op=b['op']
    with closing(auth.connect()) as c, closing(service.store.connect()) as db,db:
        c.execute('BEGIN')
        if not eligible(c,a) or auth.binding(s['user'])!=a:raise Forbidden()
        db.execute('BEGIN IMMEDIATE');st,d,_=service._finance(db)
        if src not in st.get('r15Assets',{}).get('profiles',{}):raise NotFound()
        p,fp=asset(st,d,src);r=load_record(st,src,p,fp)
        if not visible(a,r):raise NotFound()
        if r['revision']!=b['revision'] or r['revision']>=200:raise Conflict()
        if op not in allowed(c,a,r):raise Forbidden()
        h=r['holder'];e={'op':op,'assignment':a,'account':s['user'],'person':ASSIGNMENTS[a]['person'],'at':now(),'note':note}
        if op=='request':
            target=next(iter(HOLDERS-{h}))
            e.update({'from':h,'to':target});r['pending']={'from':h,'to':target,'reason':note,'released':False}
        elif op=='release':r['pending']['released']=True
        elif op=='accept':r['holder']=a;r['pending']=None
        else:r['pending']=None
        r['history'].append(e);r['revision']+=1;st.setdefault(KEY,{})[src]=r
        validate_store(MAIN,st)
        db.execute('UPDATE stores SET value=? WHERE key=?',(dump(st),MAIN));db.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
        return {'id':src,'revision':r['revision'],'holder':r['holder'],'pending':r['pending']}
def page():
    return """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | العهد والأصول</title><link rel="stylesheet" href="/accounts56f.css"><script defer src="/custody56w.js"></script></head><body><main><header><div><small>MADAR 360 · R56W · CUSTODY</small><h1>إدارة العهد والأصول</h1><p>نقل الحيازة بعد موافقة المسلم والمستلم دون تغيير الرسملة أو الإهلاك.</p></div><a href="/dashboard">مساحة العمل</a></header><div id="custody"></div></main></body></html>""".encode()
