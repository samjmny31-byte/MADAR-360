"""Narrow synthetic source-linked registration, payments and receipt journals.
Never admits historical M005 rows; reference tariff is not a production policy.
"""
import json,re
from pathlib import Path
from scoped_tasks_r46 import Conflict, Forbidden, NotFound
from scoped_forms_r47 import token
from decimal import Decimal
from datetime import date
RULES=json.loads((Path(__file__).parent/'FEE_REFERENCE_R51B.json').read_text(encoding='utf-8'))
REGLABEL='مسجل تجريبيًا'; APPROVED='معتمد تجريبيًا'; PENDING='بانتظار المراجعة'
LINK_PAIRS={('ذمم الطلاب','الإيرادات'),('الصندوق','ذمم الطلاب'),('المخزون','ذمم الموردين')}

def source_id(v,prefix):
    if not isinstance(v,str) or not re.fullmatch(prefix+r'[A-Z0-9-]{1,24}',v):raise ValueError('Synthetic source required')
    return v

def one(rows,key,value):
    matches=[r for r in rows if isinstance(r,dict) and r.get(key)==value]
    if len(matches)!=1:raise Conflict()
    return matches[0]

def admission(s,id,registered=False):
    source_id(id,'PLT-ADM-');r=one(s['records'].get('M001',[]),'id',id);f=r.get('fields',{})
    if r.get('r51bPilot') is not True or r.get('r8') is not True or r.get('r8Docs') is not True or r.get('status')!=(REGLABEL if registered else 'مقبول') or f.get('program') not in RULES['programs']:raise Conflict()
    if not registered and (r.get('academicId') or r.get('r51bRegistration')):raise Conflict()
    if registered and (r.get('academicId')!='PLT-ST-'+id.removeprefix('PLT-ADM-') or sum(x.get('academicId')==r['academicId'] for x in s['records'].get('M001',[]))!=1):raise Conflict()
    return r

def receipt(s,id,posted=False):
    source_id(id,'PLT-REC-');rows=s.get('r9',{}).get('items',[]);r=one(rows,'id',id)
    if r.get('type')!='receipt' or r.get('module')!='M016' or r.get('r51bPilot') is not True or r.get('actor')!='BYC-A-043' or r.get('status')!=(APPROVED if posted else PENDING):raise Conflict()
    p=one(rows,'id',source_id(r['fields']['purchase'],'PLT-PO-'))
    if p.get('type')!='purchase' or p.get('module')!='M016' or p.get('r51bPilot') is not True or p.get('status')!=APPROVED or p.get('actor')!='BYC-A-043' or p.get('reviewer') not in ('BYC-A-042','BYC-A-004'):raise Conflict()
    item=one(rows,'id',source_id(p['fields']['item'],'PLT-ITEM-'))
    if item.get('type')!='item' or item.get('r51bPilot') is not True:raise Conflict()
    qty=p['fields']['qty'];price=p['fields']['price']
    if not isinstance(qty,str) or not re.fullmatch(r'[1-9]\d{0,5}',qty) or not isinstance(price,str) or not re.fullmatch(r'\d{1,10}(\.\d{1,2})?',price):raise Conflict()
    n=int(qty)*int(Decimal(price)*100)
    if not 0<n<=10**12:raise Conflict()
    if not posted and (r.get('ledgerId') or r.get('r51bPosted')):raise Conflict()
    if any(x is not r and x.get('type')=='receipt' and x.get('status')!='مرفوض تجريبيًا' and (x.get('fields',{}).get('purchase')==p['id'] or x.get('fields',{}).get('ref')==r['fields'].get('ref')) for x in rows):raise Conflict()
    return r,p,item,n

def receipt_signature(r,p,item):
    return token([{k:r.get(k) for k in ('id','type','module','actor','fields','r51bPilot')},p,item])

def balance(d,student):
    return sum(j['amount']*(1 if j['debit']=='ذمم الطلاب' else -1 if j['credit']=='ذمم الطلاب' else 0) for j in d['journals'] if j['status']=='posted' and j.get('linked',{}).get('student')==student)

def entries(meta):
    k=meta['kind'];src=meta['source'];student=meta['student'];prefix='PLT-FIN-'+meta['group']
    if k=='register':
        if meta['program'] not in RULES['programs'] or type(meta['discount']) is not int or meta['discount'] not in RULES['discounts']:raise Conflict()
        tuition=RULES['programs'][meta['program']]*(100-meta['discount']);reg=RULES['registration_minor'];pay=meta['payment']
        if type(pay) is not int or not reg<=pay<=reg+tuition:raise Conflict()
        return ([(prefix+'-T','الرسوم السنوية التجريبية','ذمم الطلاب','الإيرادات',tuition)] if tuition else [])+[(prefix+'-R','رسوم التسجيل التجريبية','ذمم الطلاب','الإيرادات',reg),(prefix+'-P','سداد التسجيل التجريبي','الصندوق','ذمم الطلاب',pay)]
    if k=='pay':return [(prefix,'سداد رسوم تجريبي','الصندوق','ذمم الطلاب',meta['payment'])]
    if k=='receipt':return [(prefix,'استلام مخزون تجريبي','المخزون','ذمم الموردين',meta['payment'])]
    raise Conflict()

def groups(d):
    out={}
    for j in d['journals']:
        if 'linked' in j:out.setdefault(j['linked']['group'],[]).append(j)
    return out

def validate_groups(s,d):
    seen_reg=set();seen_receipt=set();student_totals={};receipts=set()
    for gid,js in groups(d).items():
        m=js[0]['linked'];k=m.get('kind');src=m.get('source');st=m.get('student');source_id(gid,'L-')
        if set(m)!={'group','kind','source','student','program','discount','payment','fingerprint','reference'} or not isinstance(m['fingerprint'],str) or not re.fullmatch(r'[a-f0-9]{64}',m['fingerprint']) or not isinstance(m['reference'],str) or not re.fullmatch(r'PLT-[A-Z0-9-]{1,48}',m['reference']):raise Conflict()
        if k in ('register','pay'):
            source_id(src,'PLT-ADM-');source_id(st,'PLT-ST-')
            if st!='PLT-ST-'+src.removeprefix('PLT-ADM-'):raise Conflict()
        elif k=='receipt':
            source_id(src,'PLT-REC-')
            if st or m['program'] or m['discount'] is not None:raise Conflict()
        else:raise Conflict()
        if k=='pay' and (m['program'] or m['discount'] is not None):raise Conflict()
        if any(j['linked']!=m or j['status']!=js[0]['status'] or j['date']!=js[0]['date'] or j['period']!=js[0]['period'] for j in js):raise Conflict()
        expected=entries(m);actual=[(j['ref'],j['description'],j['debit'],j['credit'],j['amount']) for j in js]
        if sorted(actual)!=sorted(expected):raise Conflict()
        if js[0]['status']=='posted':
            if k=='register':
                r=admission(s,src,True)
                if src in seen_reg or r.get('r51bRegistration')!=gid or r.get('r8Discount')!=m['discount'] or r['fields']['program']!=m['program']:raise Conflict()
                seen_reg.add(src)
            if k=='pay':admission(s,src,True)
            if k=='receipt':
                r,p,item,n=receipt(s,src,True)
                if src in seen_receipt or r.get('r51bPosted')!=gid or r.get('ledgerId')!=js[0]['ledger'] or r.get('qty')!=int(p['fields']['qty']) or r.get('item')!=item['id'] or n!=m['payment'] or r['fields']['ref']!=m['reference'] or receipt_signature(r,p,item)!=m['fingerprint'] or r.get('reviewer')!='BYC-A-004':raise Conflict()
                seen_receipt.add(src)
            if st:student_totals[st]=balance(d,st)
        if js[0]['status']!='rejected':
            if m['reference'] in receipts:raise Conflict()
            receipts.add(m['reference'])
    if any(v<0 for v in student_totals.values()):raise Conflict()
    # No orphan registered marker or receipt marker from this subsystem.
    if any(r.get('r51bRegistration') and r['id'] not in seen_reg for r in s['records'].get('M001',[])):raise Conflict()
    if any(r.get('r51bPosted') and r['id'] not in seen_receipt for r in s.get('r9',{}).get('items',[])):raise Conflict()
    for j in d['journals']:
        m=j.get('linked',{})
        if m.get('kind')=='pay' and j['status']=='posted' and m['source'] not in seen_reg:raise Conflict()

def sources(s,d):
    active=[js[0]['linked'] for js in groups(d).values() if js[0]['status']!='rejected'];out={'admissions':[],'students':[],'receipts':[]}
    for r in s['records'].get('M001',[]):
        try:
            if r.get('r51bPilot') is not True:continue
            id=r['id'];registered=r['status']==REGLABEL;row=admission(s,id,registered);program=row['fields']['program'];st='PLT-ST-'+id.removeprefix('PLT-ADM-')
            if registered:
                if not row.get('r51bRegistration'):continue
                out['students'].append({'id':id,'student':st,'program':program,'balance':balance(d,st),'state':row.get('r8State',''),'discount':row['r8Discount']})
            elif not any(m['source']==id and m['kind']=='register' for m in active):out['admissions'].append({'id':id,'program':program,'base':RULES['programs'][program]*100})
        except (ValueError,Conflict,KeyError,TypeError,AttributeError):continue
    for r in s.get('r9',{}).get('items',[]):
        if r.get('type')!='receipt' or r.get('r51bPilot') is not True:continue
        try:
            id=r['id'];posted=r['status']==APPROVED;_,p,item,n=receipt(s,id,posted)
            if not posted and not any(m['source']==id and m['kind']=='receipt' for m in active):out['receipts'].append({'id':id,'purchase':p['id'],'item':item['id'],'qty':int(p['fields']['qty']),'amount':n,'reference':r['fields']['ref']})
        except (ValueError,Conflict,KeyError,TypeError,AttributeError):continue
    return out

# R9 installment contract: one active plan per student, equal minor-unit installments,
# original monthly clamping rule. The plan is not a new receivable or ledger.
import calendar

def schedule(total,count,start):
    if type(count) is not int or not 1<=count<=24 or type(total) is not int or total<count:raise Conflict()
    d=date.fromisoformat(start)
    if d.isoformat()!=start:raise ValueError('Invalid date')
    out=[]
    for i in range(count):
        y,m=divmod(d.year*12+d.month-1+i,12);m+=1
        out.append({'date':date(y,m,min(d.day,calendar.monthrange(y,m)[1])).isoformat(),'amountMinor':total//count+(i<total%count)})
    return out

def student_posted(d,st):return {j['ledger']:j for j in d['journals'] if j['status']=='posted' and j.get('linked',{}).get('student')==st}
def amount_balance(rows):return sum(j['amount']*(1 if j['debit']=='ذمم الطلاب' else -1 if j['credit']=='ذمم الطلاب' else 0) for j in rows)

def plans(s,d):
    out=[];seen=set();ids=set()
    for r in s.get('r9',{}).get('items',[]):
        if r.get('r51bPlan') is not True:continue
        f=r['fields'];src=r['source'];st=f['student'];source_id(r['id'],'PLT-PLAN-');student=admission(s,src,True)
        if r['id'] in ids or r.get('type')!='installment' or r.get('module')!='M005' or r.get('actor')!='BYC-A-005' or st!=student['academicId'] or r.get('status') not in (PENDING,APPROVED,'مرفوض تجريبيًا') or set(f)!={'student','count','date'}:raise Conflict()
        ids.add(r['id']);count=f['count'];base=r['balanceMinor'];keys=r['ledgerIds'];posted=student_posted(d,st)
        if not isinstance(count,str) or not re.fullmatch(r'[1-9]\d?',count) or not isinstance(keys,list) or len(keys)!=len(set(keys)) or not keys or any(k not in posted for k in keys) or base!=amount_balance(posted[k] for k in keys):raise Conflict()
        sched=schedule(base,int(count),f['date'])
        if r['status']!=PENDING:
            if r.get('reviewer')!='BYC-A-004' or not bounded_text(r.get('reviewNote'),500):raise Conflict()
        if r['status']==APPROVED and r.get('schedule')!=sched:raise Conflict()
        if r['status']!=APPROVED and 'schedule' in r:raise Conflict()
        if r['status']!='مرفوض تجريبيًا':
            if st in seen:raise Conflict()
            seen.add(st)
        if r['status']==APPROVED:
            remaining=base-balance(d,st)
            if not 0<=remaining<=base:raise Conflict()
            progress=[]
            for x in sched:
                paid=min(x['amountMinor'],remaining);remaining-=paid;progress.append(x|{'paidMinor':paid,'remainingMinor':x['amountMinor']-paid})
        else:progress=[]
        out.append({'id':r['id'],'source':src,'student':st,'status':r['status'],'count':int(count),'start':f['date'],'total':base,'stale':set(keys)!=set(posted),'schedule':progress,'etag':token(r)})
    return out

def bounded_text(v,n):return isinstance(v,str) and 0<len(v.strip())<=n

# Read-only R15 asset readiness. No acquisition, depreciation or expense posting.
import csv
from scoped_tasks_r46 import ASSIGNMENTS
with (Path(__file__).parent/'COST_CENTERS_R14.csv').open(encoding='utf-8-sig') as f:
    ENABLED_CENTERS={r['id'] for r in csv.DictReader(f) if r['enabled']=='True'}

def asset_estimate(p,asof):
    start=date.fromisoformat(p['purchase']);end=date.fromisoformat(asof);cost,salvage,life=p['cost'],p['salvage'],p['life']
    if any(type(x) is not int for x in (cost,salvage,life)) or not 0<=salvage<=cost<=10**12 or not 1<=life<=600 or start>end:raise ValueError('Invalid asset profile')
    months=min(life,max(0,(end.year-start.year)*12+end.month-start.month-(end.day<start.day)))
    dep=((cost-salvage)*months*2+life)//(2*life)
    return {'cost':cost,'salvage':salvage,'life':life,'months':months,'estimatedDepreciation':dep,'estimatedBook':cost-dep,'asof':asof}

def asset_readiness(s,asof):
    out=[];rows=s.get('r9',{}).get('items',[]);profiles=s.get('r15Assets',{}).get('profiles',{})
    for r in rows:
        if r.get('type')!='asset' or r.get('r51bPilot') is not True:continue
        try:
            id=source_id(r['id'],'PLT-ASSET-');one(rows,'id',id);p=profiles[id]
            if r.get('module')!='M015' or r.get('actor') not in ('BYC-A-007','BYC-A-008') or p.get('asset')!=id or p.get('status')!='ready' or p.get('center') not in ENABLED_CENTERS or ASSIGNMENTS[p['responsible']]['unit']!=p['center']:raise ValueError('Invalid asset relation')
            out.append({'id':id,'center':p['center'],'state':'blocked','reason':'capitalization_unverified'}|asset_estimate(p,asof))
        except (KeyError,ValueError,Conflict,TypeError,AttributeError):continue
    return out
