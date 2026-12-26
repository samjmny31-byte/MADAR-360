"""R51C source-linked synthetic supplier settlements and asset accounting.
No new payable on invoice match. All amounts are integer minor units.
"""
from linked_finance_r51b import *
import linked_finance_r51b as old
from datetime import date
import calendar

NEW={'vendorPay','capitalize','depreciate'}
DEP='إهلاك التجهيزات الأخرى'; ACCUM='مجمع إهلاك التجهيزات الأخرى'
LINK_PAIRS=old.LINK_PAIRS|{('ذمم الموردين','الصندوق'),('ذمم الموردين','البنك'),('الأصول الثابتة','المخزون'),(DEP,ACCUM)}

def active(d,kind,src=None,states=('posted','pending')):
    return [js[0] for js in groups(d).values() if js[0]['status'] in states and js[0]['linked']['kind']==kind and (src is None or js[0]['linked']['source']==src)]

def receipt_proof(s,d,src):
    r,p,item,n=old.receipt(s,src,True)
    j=one(active(d,'receipt',src,('posted',)), 'ledger',r['ledgerId'])
    return r,p,item,n,j

def invoice(s,d,src):
    r,p,item,n,j=receipt_proof(s,d,src)
    ev=p['fields'].get('r51cInvoice')
    if not isinstance(ev,dict) or set(ev)!={'id','amount','supplier'} or type(ev['amount']) is not int or ev['amount']!=n or ev['supplier']!=p['fields']['supplier'] or not bounded_text(ev['supplier'],200):raise Conflict()
    source_id(ev['id'],'PLT-INV-')
    # Duplicate invoice evidence is ambiguous even before any settlement.
    if sum(x.get('fields',{}).get('r51cInvoice',{}).get('id')==ev['id'] for x in s['r9']['items'] if x.get('type')=='purchase' and isinstance(x.get('fields',{}).get('r51cInvoice'),dict))!=1:raise Conflict()
    return n,j['date'],ev,token([r,p,item,j])

def capital_issue(s,d,j):
    src=j['linked']['source'];p=s['r15Assets']['profiles'][src];rec,po,item,n,rj=receipt_proof(s,d,p['r51cReceipt'])
    return {'id':'PLT-ISS-'+j['linked']['group'],'type':'issue','module':'M016','title':'صرف أصل للرسملة التجريبية','fields':{'item':item['id'],'qty':'1','employee':ASSIGNMENTS[p['responsible']]['person']},'actor':j['actor'],'reviewer':j['reviewer'],'parent':src,'status':APPROVED,'created':j['posted_at'],'updated':j['posted_at'],'r14Cost':n,'r14Center':p['center'],'ledgerId':j['ledger'],'r51cCapitalGroup':j['linked']['group'],'r51bPilot':True}

def asset_proof(s,d,src):
    source_id(src,'PLT-ASSET-')
    r=one(s.get('r9',{}).get('items',[]),'id',src);p=s.get('r15Assets',{}).get('profiles',{}).get(src)
    if not isinstance(p,dict) or r.get('type')!='asset' or r.get('module')!='M015' or r.get('r51bPilot') is not True or r.get('actor') not in ('BYC-A-007','BYC-A-008') or p.get('asset')!=src or p.get('status')!='ready' or p.get('center') not in ENABLED_CENTERS or ASSIGNMENTS[p['responsible']]['unit']!=p['center'] or p.get('r51cCategory')!='other_equipment':raise Conflict()
    evidence=p.get('r51cReceipt');rec,po,item,n,j=receipt_proof(s,d,evidence)
    issues=[capital_issue(s,d,j) for j in active(d,'capitalize',src,('posted',))]
    if any(x['id'] not in (rec['id'],po['id'],item['id'],r['id']) and x.get('fields',{}).get('item')==item['id'] and x not in issues for x in s['r9']['items']):raise Conflict()
    if any(sum(x==i for x in s['r9']['items'])!=1 for i in issues):raise Conflict()
    if rec['qty']!=1 or p['cost']!=n or p['purchase']<j['date'] or not 0<p['cost'] or p['salvage']>=p['cost']:raise Conflict()
    if sum(isinstance(x,dict) and x.get('r51cReceipt')==evidence for x in s['r15Assets']['profiles'].values())!=1:raise Conflict()
    old.asset_estimate(p,p['purchase'])
    return p,token([r,p,rec,po,item,j]),evidence

def entries(meta):
    k=meta['kind'];n=meta['payment'];prefix='PLT-FIN-'+meta['group']
    if k=='vendorPay':return [(prefix,'سداد مورد تجريبي','ذمم الموردين',meta['program'],n)]
    if k=='capitalize':return [(prefix,'رسملة أصل تجريبي','الأصول الثابتة','المخزون',n)]
    if k=='depreciate':return [(prefix,'إهلاك أصل تجريبي',DEP,ACCUM,n)]
    return old.entries(meta)

def dep_due(p,dt,previous):
    if dt!=date.fromisoformat(dt).isoformat() or date.fromisoformat(dt).day!=calendar.monthrange(date.fromisoformat(dt).year,date.fromisoformat(dt).month)[1]:raise Conflict()
    return old.asset_estimate(p,dt)['estimatedDepreciation']-previous

def validate_groups(s,d):
    old.validate_groups(s,d|{'journals':[j for j in d['journals'] if j.get('linked',{}).get('kind') not in NEW]})
    refs=set();caps={};deps={};vendors={}
    for gid,js in groups(d).items():
        j=js[0];m=j['linked'];k=m['kind'];src=m['source'];state=j['status'];dt=j['date']
        if state!='rejected':
            if m['reference'] in refs:raise Conflict()
            refs.add(m['reference'])
        if k not in NEW:continue
        source_id(gid,'L-')
        if len(js)!=1 or set(m)!={'group','kind','source','student','program','discount','payment','fingerprint','reference'} or m['student']!='' or m['discount'] is not None or type(m['payment']) is not int or not 0<m['payment']<=10**12 or not re.fullmatch(r'PLT-[A-Z0-9-]{1,48}',m['reference']) or not re.fullmatch(r'[a-f0-9]{64}',m['fingerprint']):raise Conflict()
        if (k=='vendorPay' and m['program'] not in ('الصندوق','البنك')) or (k!='vendorPay' and m['program']!=''):raise Conflict()
        if entries(m)!=[(j['ref'],j['description'],j['debit'],j['credit'],j['amount'])]:raise Conflict()
        if state!='posted':continue # pending stale evidence can be rejected; approval checks live sources
        if k=='vendorPay':
            n,start,ev,fp=invoice(s,d,src)
            if dt<start or fp!=m['fingerprint']:raise Conflict()
            vendors[src]=vendors.get(src,0)+m['payment']
            if vendors[src]>n:raise Conflict()
        elif k=='capitalize':
            p,fp,evidence=asset_proof(s,d,src)
            if src in caps or dt!=p['purchase'] or fp!=m['fingerprint'] or m['payment']!=p['cost']:raise Conflict()
            caps[src]=j
        else:deps.setdefault(src,[]).append(j)
    expected=[capital_issue(s,d,j) for j in caps.values()]
    actual=[r for r in s.get('r9',{}).get('items',[]) if 'r51cCapitalGroup' in r]
    if sorted(actual,key=lambda r:r['id'])!=sorted(expected,key=lambda r:r['id']):raise Conflict()
    for src,rows in deps.items():
        p,fp,evidence=asset_proof(s,d,src);cap=caps.get(src)
        if not cap:raise Conflict()
        prev=0;last=cap['date']
        for j in sorted(rows,key=lambda j:j['date']):
            if j['date']!=one(d['periods'],'id',j['period'])['end'] or j['date']<=last or j['linked']['fingerprint']!=token([fp,cap]) or dep_due(p,j['date'],prev)!=j['amount']:raise Conflict()
            prev+=j['amount'];last=j['date']
    for kind in ('capitalize','depreciate'):
        pending=active(d,kind,states=('pending',))
        if len({j['linked']['source'] for j in pending})!=len(pending):raise Conflict()

def proposal(s,d,k,src,dt,cash='',payment=None,exclude=None):
    if k=='vendorPay':
        n,start,ev,fp=invoice(s,d,src)
        if cash not in ('الصندوق','البنك') or type(payment) is not int or not 0<payment<=n or dt<start:raise Conflict()
        if payment>n-sum(j['amount'] for j in active(d,k,src) if j['id']!=exclude):raise Conflict()
        # Refuse backdating across posted cash movements. Reserve pending vendor outflows.
        if any(j['status']=='posted' and cash in (j['debit'],j['credit']) and j['date']>dt for j in d['journals']):raise Conflict()
        available=sum((j['amount'] if j['debit']==cash else -j['amount'] if j['credit']==cash else 0) for j in d['journals'] if j['status']=='posted' and j['date']<=dt)
        reserved=sum(j['amount'] for j in active(d,k,states=('pending',)) if j['id']!=exclude and j['credit']==cash)
        if payment>available-reserved:raise Conflict()
        return payment,fp
    p,fp,evidence=asset_proof(s,d,src)
    caps=active(d,'capitalize',src)
    if k=='capitalize':
        if any(j['id']!=exclude for j in caps) or dt!=p['purchase']:raise Conflict()
        return p['cost'],fp
    if k=='depreciate':
        cap=one(caps,'status','posted');dep=active(d,k,src)
        if any(j['status']=='pending' and j['id']!=exclude or j['status']=='posted' and j['date']>=dt for j in dep) or dt<=cap['date']:raise Conflict()
        n=dep_due(p,dt,sum(j['amount'] for j in dep if j['status']=='posted'))
        if n<=0:raise Conflict()
        return n,token([fp,cap])
    raise Conflict()

def operations_view(s,d):
    vendors=[];assets=[]
    for j in active(d,'receipt',states=('posted',)):
        src=j['linked']['source']
        try:
            n,start,ev,fp=invoice(s,d,src)
            paid=sum(x['amount'] for x in active(d,'vendorPay',src,('posted',)));pending=sum(x['amount'] for x in active(d,'vendorPay',src,('pending',)))
            vendors.append({'id':src,'invoice':ev['id'],'supplier':ev['supplier'],'amount':n,'paid':paid,'reserved':pending,'balance':n-paid,'date':start})
        except (Conflict,KeyError,TypeError,ValueError,AttributeError):continue
    for src in s.get('r15Assets',{}).get('profiles',{}):
        try:
            p,fp,evidence=asset_proof(s,d,src);caps=active(d,'capitalize',src);posted=any(j['status']=='posted' for j in caps);dep=sum(j['amount'] for j in active(d,'depreciate',src,('posted',)))
            assets.append({'id':src,'receipt':evidence,'date':p['purchase'],'cost':p['cost'],'salvage':p['salvage'],'life':p['life'],'state':'capitalized' if posted else 'pending' if caps else 'ready','depreciation':dep,'book':p['cost']-dep if posted else None,'pendingDep':bool(active(d,'depreciate',src,('pending',)))})
        except (Conflict,KeyError,TypeError,ValueError,AttributeError):continue
    return {'vendors':vendors,'assets':assets}
