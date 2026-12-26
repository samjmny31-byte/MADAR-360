"""R51: narrow synthetic general journal pilot, canonical R13/M005 stores.
Fail closed on historical finance data; no production financial policy or bulk RPC.
"""
import re, uuid, hmac
import payroll_accrual as accrual
import linked_finance_r51c as L
from datetime import date
from contextlib import closing
from scoped_people_r50 import People
from scoped_tasks_r46 import ASSIGNMENTS, MAIN, Forbidden, Conflict, NotFound
from scoped_forms_r47 import token, now, text
from madar_local import dump, validate_store
MAKER='BYC-A-005'; REVIEWER='BYC-A-004'; OBSERVER='BYC-A-042'
ROLES={MAKER,REVIEWER,OBSERVER}
# Verified base R13 accounts. Narrow pilot pairs; linked student, inventory, assets and payroll are excluded.
PAIRS={('البنك','الصندوق'),('الصندوق','البنك'),('البنك','رأس المال'),('الصندوق','رأس المال')}
PAIRS|={(expense,cash) for expense in ('مصروف الخدمات','مصروف التدريب') for cash in ('الصندوق','البنك')}
ACCOUNTS=sorted({a for pair in PAIRS for a in pair})
LIMIT=10**12

def day(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Invalid date')
    return date.fromisoformat(v).isoformat()
def ref(v):
    if not isinstance(v,str) or not re.fullmatch(r'PLT-FIN-[A-Z0-9-]{1,60}',v):raise ValueError('Pilot reference required')
    return v
def identifier(prefix):return prefix+'-'+uuid.uuid4().hex
def amount(v):
    if type(v) is not int or not 0<v<=LIMIT:raise ValueError('Amount must be integer minor units')
    return v
def signed_amount(v):
    if type(v) is not int or abs(v)>LIMIT:raise ValueError("Invalid signed amount")
    return v
def money(v):return f'{v//100}.{v%100:02d}'
def independent(a,b):return ASSIGNMENTS[a]['person']!=ASSIGNMENTS[b]['person']

def ledger(j):
    row= {'id':j['ledger'],'r8':True,'fields':{'name':j['ref'],'description':j['description'],'amount':money(j['amount']),'debit':j['debit'],'credit':j['credit'],'date':j['date']},'status':'مرحل تجريبيًا','created':j['posted_at'],'r13Actor':j['actor'],'r13Period':j['period'],'r14Center':'','r14Asset':'','r51':True}
    if j.get('linked',{}).get('student'):row['studentId']=j['linked']['student']
    if 'linked' in j:row['r51bGroup']=j['linked']['group']
    if j.get('linked',{}).get('kind') in ('capitalize','depreciate'):row['r14Asset']=j['linked']['source']
    return row

CASH=('الصندوق','البنك')
BASE=[('1101','الصندوق','asset'),('1102','البنك','asset'),('1201','ذمم الطلاب','asset'),('1301','المخزون','asset'),('1401','الأصول الثابتة','asset'),('2101','ذمم الموردين','liability'),('2201','مستحقات الموظفين','liability'),('3101','رأس المال','equity'),('4101','الإيرادات','income'),('5101','مصروف الرواتب','expense'),('5102','مصروف الخدمات','expense'),('5103','مصروف الصيانة','expense'),('5104','مصروف التدريب','expense')]
def cash_state(d,account,end):
    rows=sorted((j for j in d['journals'] if j['status']=='posted' and j['date']<=end and account in (j['debit'],j['credit'])),key=lambda j:(j['date'],j['ledger']))
    return sum(j['amount'] if j['debit']==account else -j['amount'] for j in rows),dump([[j['ledger'],j['date'],j['debit'],j['credit'],j['amount']] for j in rows])
def close_snapshot(d,p):
    def totals(start):
        extra=[('140207',L.ACCUM,'asset'),('520407',L.DEP,'expense')] if any(j['status']=='posted' and j['date']<=p['end'] and j.get('linked',{}).get('kind')=='depreciate' for j in d['journals']) else []
        result=[{'code':code,'name':name,'type':kind,'group':'حسابات سابقة عامة','debit':0,'credit':0} for code,name,kind in BASE+extra];by={x['name']:x for x in result}
        for j in d['journals']:
            if j['status']=='posted' and start<=j['date']<=p['end']:
                by[j['debit']]['debit']+=j['amount'];by[j['credit']]['credit']+=j['amount']
        for x in result:x['net']=x['debit']-x['credit']
        return result
    all_=totals('0000-01-01');period=totals(p['start']);s=lambda arr,k:sum(x['net'] for x in arr if x['type']==k)
    assets=s(all_,'asset');liab=-s(all_,'liability');equity=-s(all_,'equity');income=-s(period,'income');expenses=s(period,'expense');retained=-s(all_,'income')-s(all_,'expense')
    return {'totals':period,'statements':{'assets':assets,'liab':liab,'equity':equity,'income':income,'expenses':expenses,'profit':income-expenses,'retained':retained,'difference':assets-liab-equity-retained}}

class Finance(People):
    def _finance_scope(self,a):
        self._scope(a)
        if a not in ROLES:raise Forbidden()
    def _finance(self,c):
        s=self._state(c);d=s.setdefault('r13',{'accounts':[],'periods':[],'journals':[],'budgets':[],'reconciliations':[],'events':[]}); rows=s['records'].setdefault('M005',[])
        if not isinstance(d,dict) or any(not isinstance(d.get(k),list) for k in ('accounts','periods','journals','budgets','reconciliations','events')) or not isinstance(rows,list):raise ValueError('Invalid finance store')
        # Historical or linked finance data must be migrated/validated before this pilot can run.
        if any(d[k] for k in ('accounts','budgets')) or len(d['periods'])>120 or len(d['journals'])>1000 or len(d['reconciliations'])>1000:raise Conflict()
        pmap={}; ids=set(); refs=set(); posted={}
        for p in d['periods']:
            if p.get('r51') is not True or p.get('actor')!=MAKER or p['id'] in pmap or p['status'] not in ('open','closed') or day(p['start'])>day(p['end']):raise Conflict()
            if any(p['start']<=q['end'] and p['end']>=q['start'] or p['name']==q['name'] for q in pmap.values()):raise Conflict()
            if set(p)!=({'id','name','start','end','status','actor','r51'}|({'closedBy','closedAt','closeNote','snapshot'} if p['status']=='closed' else set())) or not text(p['name'],100).startswith('PLT-'):raise Conflict()
            if p['status']=='closed' and p.get('closedBy')!=REVIEWER:raise Conflict()
            pmap[p['id']]=p
        for j in d['journals']:
            p=pmap.get(j.get('period'))
            if j.get('r51') is not True or j.get('actor')!=MAKER or j['id'] in ids or ref(j['ref']) in refs or not p or not p['start']<=day(j['date'])<=p['end'] or (j['debit'],j['credit']) not in ({accrual.PAIR} if 'payroll' in j else L.LINK_PAIRS if 'linked' in j else PAIRS) or j.get('center')!='' or j.get('asset')!='' or j['status'] not in ('pending','posted','rejected'):raise Conflict()
            if set(j)!=({'id','period','date','ref','description','debit','credit','amount','center','asset','actor','status','r51'}|({'reviewer','reviewNote'} if j['status']!='pending' else set())|({'ledger','posted_at'} if j['status']=='posted' else set())|({'linked'} if 'linked' in j else set())|({'payroll'} if 'payroll' in j else set())):raise Conflict()
            amount(j['amount']);text(j['description'],500);ids.add(j['id']);refs.add(j['ref'])
            if j['status']=='pending':
                if p['status']!='open' or any(k in j for k in ('ledger','reviewer','posted_at')):raise Conflict()
            else:
                if j.get('reviewer')!=REVIEWER or not independent(j['actor'],j['reviewer']):raise Conflict()
                text(j['reviewNote'],500)
                if j['status']=='posted':
                    if j['ledger'] in posted:raise Conflict()
                    posted[j['ledger']]=ledger(j)
                elif 'ledger' in j or 'posted_at' in j:raise Conflict()
        accrual.validate(s,d)
        L.validate_groups(s,d)
        L.plans(s,d)
        if len(rows)!=len(posted):raise Conflict()
        for r in rows:
            if posted.pop(r.get('id'),None)!=r:raise Conflict()
        if posted:raise Conflict()
        seen=set();pending=set()
        for r in d['reconciliations']:
            p=pmap.get(r.get('period'))
            if r.get('r51') is not True or r.get('actor')!=MAKER or r['id'] in seen or r.get('account') not in CASH or not p or r.get('status') not in ('pending','approved','rejected'):raise Conflict()
            if set(r)!=({'id','period','account','statement','book','reference','fingerprint','actor','status','r51'}|({'reviewer','reviewNote'} if r['status']!='pending' else set())):raise Conflict()
            signed_amount(r['statement']);text(r['reference'],200)
            if type(r['book']) is not int or not isinstance(r['fingerprint'],str) or len(r['fingerprint'])>1000000:raise Conflict()
            seen.add(r['id']);pair=(r['period'],r['account'])
            if r['status']=='pending':
                if pair in pending or p['status']!='open':raise Conflict()
                pending.add(pair)
            elif r.get('reviewer')!=REVIEWER or not independent(r['actor'],r['reviewer']):raise Conflict()
            if r['status']=='approved' and r['book']!=r['statement']:raise Conflict()
        for p in pmap.values():
            if p['status']=='closed':
                if p['snapshot']!=close_snapshot(d,p):raise Conflict()
                for a in CASH:
                    balance,fp=cash_state(d,a,p['end'])
                    if fp!='[]' and not any(r['period']==p['id'] and r['account']==a and r['status']=='approved' and r['fingerprint']==fp and r['book']==r['statement']==balance for r in d['reconciliations']):raise Conflict()
        return s,d,rows
    def _view(self,a,d,rows):
        totals={k:0 for k in sorted(set(ACCOUNTS)|set(accrual.PAIR)|{x for p in L.LINK_PAIRS for x in p})}
        total=0
        for j in d['journals']:
            if j['status']=='posted':
                totals[j['debit']]+=j['amount'];totals[j['credit']]-=j['amount'];total+=j['amount']
        return {'pilot':True,'assignment':a,'role':{'BYC-A-005':'maker','BYC-A-004':'reviewer','BYC-A-042':'observer'}[a], 'periods':[p|{'etag':token(p)} for p in d['periods']], 'journals':[j|{'etag':token(j)} for j in d['journals']], 'reconciliations':[r|{'etag':token(r),'live':cash_state(d,r['account'],next(p['end'] for p in d['periods'] if p['id']==r['period']))[0],'stale':r['fingerprint']!=cash_state(d,r['account'],next(p['end'] for p in d['periods'] if p['id']==r['period']))[1]} for r in d['reconciliations']], 'pairs':[list(x) for x in sorted(PAIRS)],'balances':totals,'debit_total':total,'credit_total':total,'posted_count':len(rows)}
    def _linked_view(self,a,s,d,rows):
        return self._view(a,d,rows)|{'linked_sources':L.sources(s,d),'discounts':L.RULES['discounts'],'registration_minor':L.RULES['registration_minor'],'installments':L.plans(s,d),'asset_readiness':L.asset_readiness(s,date.today().isoformat()),'operations':L.operations_view(s,d)}
    def finance(self,a):
        self._finance_scope(a)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');s,d,rows=self._finance(c);return self._linked_view(a,s,d,rows)
    def finance_action(self,a,b):
        self._finance_scope(a)
        if not self.writable(a) or a==OBSERVER:raise Forbidden()
        if not isinstance(b,dict):raise ValueError('Invalid payload')
        op=b.get('action')
        if op in ('vendorPay','capitalize','depreciate','operationsApprove','operationsReject'):return self.operations_action(a,b)
        if op in ('registerLinked','payLinked','receiptLinked','linkedApprove','linkedReject'):return self.linked_action(a,b)
        if op in ('planLinked','planApprove','planReject'):return self.plan_action(a,b)
        fields={'period':{'name','start','end'},'journal':{'period','date','ref','description','debit','credit','amount'},'approve':{'id','etag','reason'},'reject':{'id','etag','reason'},'close':{'id','etag','reason'},'reconcile':{'period','account','statement','reference'},'recApprove':{'id','etag','reason'},'recReject':{'id','etag','reason'}}
        if not isinstance(op,str) or op not in fields or set(b)!=fields[op]|{'action'}:raise ValueError('Invalid fields')
        if (a==MAKER)!=(op in ('period','journal','reconcile')):raise Forbidden()
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');s,d,rows=self._finance(c);stamp=now()
            if op=='period':
                if len(d['periods'])>=120:raise Conflict()
                name=text(b['name'],100);start,end=day(b['start']),day(b['end'])
                if not name.startswith('PLT-') or start>end:raise ValueError('Invalid pilot period')
                if any(p['status']=='closed' and start<=p['end'] for p in d['periods']):raise Conflict()
                if any(start<=p['end'] and end>=p['start'] or name==p['name'] for p in d['periods']):raise Conflict()
                id=identifier('R13-PER51');d['periods'].append({'id':id,'name':name,'start':start,'end':end,'status':'open','actor':a,'r51':True})
            elif op=='journal':
                if len(d['journals'])>=1000:raise Conflict()
                p=next((p for p in d['periods'] if p['id']==b['period']),None)
                if not p:raise NotFound()
                if p['status']!='open':raise Forbidden()
                dt=day(b['date']);rf=ref(b['ref']);desc=text(b['description'],500);n=amount(b['amount']);pair=(b['debit'],b['credit'])
                if any(q['status']=='closed' and dt<=q['end'] for q in d['periods']):raise Conflict()
                if not p['start']<=dt<=p['end'] or pair not in PAIRS:raise ValueError('Invalid journal pair or date')
                if any(j['ref']==rf for j in d['journals']):raise Conflict()
                id=identifier('R13-JRN51');d['journals'].append({'id':id,'period':p['id'],'date':dt,'ref':rf,'description':desc,'debit':pair[0],'credit':pair[1],'amount':n,'center':'','asset':'','actor':a,'status':'pending','r51':True})
            elif op=='reconcile':
                if len(d['reconciliations'])>=1000:raise Conflict()
                p=next((p for p in d['periods'] if p['id']==b['period']),None)
                if not p:raise NotFound()
                if p['status']!='open':raise Forbidden()
                account=b['account'];statement=signed_amount(b['statement']);reference=text(b['reference'],200)
                if account not in CASH:raise ValueError('Invalid cash account')
                if any(r['period']==p['id'] and r['account']==account and r['status']=='pending' for r in d['reconciliations']):raise Conflict()
                book,fp=cash_state(d,account,p['end']);id=identifier('R13-REC51');d['reconciliations'].append({'id':id,'period':p['id'],'account':account,'statement':statement,'book':book,'reference':reference,'fingerprint':fp,'actor':a,'status':'pending','r51':True})
            else:
                source=d['periods'] if op=='close' else d['reconciliations'] if op in ('recApprove','recReject') else d['journals'];r=next((r for r in source if r['id']==b['id']),None)
                if not r:raise NotFound()
                if 'linked' in r:raise Forbidden()
                id=r['id'];reason=text(b['reason'],500)
                if not isinstance(b['etag'],str) or not hmac.compare_digest(token(r),b['etag']):raise Conflict()
                if not independent(a,r['actor']):raise Forbidden()
                if op=='close':
                    if r['status']!='open' or r['end']>=date.today().isoformat() or any(j['period']==id and j['status']=='pending' for j in d['journals']+d['reconciliations']) or any(q['start']<r['start'] and q['status']=='open' for q in d['periods']):raise Conflict()
                    for account in CASH:
                        book,fp=cash_state(d,account,r['end'])
                        if fp!='[]' and not any(q['period']==id and q['account']==account and q['status']=='approved' and q['book']==q['statement']==book and q['fingerprint']==fp for q in d['reconciliations']):raise Conflict()
                    r.update(status='closed',closedBy=a,closedAt=stamp,closeNote=reason,snapshot=close_snapshot(d,r))
                elif op in ('recApprove','recReject'):
                    p=next(p for p in d['periods'] if p['id']==r['period'])
                    if p['status']!='open' or r['status']!='pending':raise Conflict()
                    book,fp=cash_state(d,r['account'],p['end'])
                    if op=='recApprove' and (r['book']!=r['statement'] or r['book']!=book or r['fingerprint']!=fp):raise Conflict()
                    r.update(status='approved' if op=='recApprove' else 'rejected',reviewer=a,reviewNote=reason)
                else:
                    p=next(p for p in d['periods'] if p['id']==r['period'])
                    if p['status']!='open' or r['status']!='pending':raise Conflict()
                    r.update(status='posted' if op=='approve' else 'rejected',reviewer=a,reviewNote=reason)
                    if op=='approve':
                        if any(q['status']=='closed' and r['date']<=q['end'] for q in d['periods']):raise Conflict()
                        r.update(ledger=identifier('M005'),posted_at=stamp);rows.append(ledger(r))
            d['events'].insert(0,{'op':'R51-'+op,'id':id,'actor':a,'time':stamp});event={'id':id,'k':'R13','action':'R51-'+op,'time':stamp,'actor':a};s['audit'].insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return self._linked_view(a,s,d,rows)
    def linked_action(self,a,b):
        self._finance_scope(a)
        op=b.get('action');fields={'registerLinked':{'source','period','date','reference','discount','payment'},'payLinked':{'source','period','date','reference','payment'},'receiptLinked':{'source','period','date','reference'},'linkedApprove':{'id','etag','reason'},'linkedReject':{'id','etag','reason'}}
        if op not in fields or set(b)!=fields[op]|{'action'}:raise ValueError('Invalid fields')
        create=op in ('registerLinked','payLinked','receiptLinked')
        if not self.writable(a) or a!=(MAKER if create else REVIEWER):raise Forbidden()
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');s,d,rows=self._finance(c);stamp=now();gs=L.groups(d)
            if create:
                p=next((p for p in d['periods'] if p['id']==b['period']),None)
                if not p:raise NotFound()
                dt=day(b['date'])
                if p['status']!='open' or not p['start']<=dt<=p['end'] or any(q['status']=='closed' and dt<=q['end'] for q in d['periods']):raise Conflict()
                rf=b['reference']
                if not isinstance(rf,str) or not re.fullmatch(r'PLT-[A-Z0-9-]{1,48}',rf):raise ValueError('Pilot reference required')
                active=[js[0]['linked'] for js in gs.values() if js[0]['status']!='rejected']
                if any(m['reference']==rf for m in active):raise Conflict()
                gid='L-'+uuid.uuid4().hex[:20].upper();src=b['source'];kind={'registerLinked':'register','payLinked':'pay','receiptLinked':'receipt'}[op]
                m={'group':gid,'kind':kind,'source':src,'student':'','program':'','discount':None,'payment':None,'fingerprint':'','reference':rf}
                if kind=='receipt':
                    r,po,item,n=L.receipt(s,src)
                    if r['fields']['ref']!=rf:raise Conflict()
                    if any(x['kind']==kind and x['source']==src for x in active):raise Conflict()
                    m.update(payment=n,fingerprint=L.receipt_signature(r,po,item))
                else:
                    r=L.admission(s,src,kind=='pay');student='PLT-ST-'+src.removeprefix('PLT-ADM-');m.update(student=student,payment=amount(b['payment']),fingerprint=token(r))
                    if kind=='register':
                        if any(x['kind']==kind and x['source']==src for x in active) or any(x.get('academicId')==student for x in s['records'].get('M001',[])):raise Conflict()
                        if type(b['discount']) is not int or b['discount'] not in L.RULES['discounts']:raise ValueError('Invalid discount')
                        m.update(program=r['fields']['program'],discount=b['discount'])
                    else:
                        reg=gs.get(r.get('r51bRegistration'),[])
                        if not reg or reg[0]['status']!='posted' or r.get('r8State')!='نشط' or dt<reg[0]['date']:raise Conflict()
                        reserved=sum(x['amount'] for x in d['journals'] if x['status']=='pending' and x.get('linked',{}).get('kind')=='pay' and x['linked']['student']==student)
                        if m['payment']>L.balance(d,student)-reserved:raise Conflict()
                ent=L.entries(m)
                if len(d['journals'])+len(ent)>1000:raise Conflict()
                for rf,desc,deb,cred,n in ent:
                    amount(n);ref(rf);d['journals'].append({'id':identifier('R13-JRN51B'),'period':p['id'],'date':dt,'ref':rf,'description':desc,'debit':deb,'credit':cred,'amount':n,'center':'','asset':'','actor':a,'status':'pending','r51':True,'linked':m.copy()})
                id=gid
            else:
                id=b['id'];j=next((j for j in d['journals'] if j['id']==id and 'linked' in j),None)
                if not j:raise NotFound()
                if not isinstance(b['etag'],str) or not hmac.compare_digest(token(j),b['etag']):raise Conflict()
                m=j['linked'];
                if m['kind'] in L.NEW:raise Forbidden()
                js=gs[m['group']];p=next(p for p in d['periods'] if p['id']==j['period']);reason=text(b['reason'],500)
                if j['status']!='pending' or p['status']!='open' or not independent(a,j['actor']):raise Conflict()
                if op=='linkedApprove':
                    if any(q['status']=='closed' and j['date']<=q['end'] for q in d['periods']):raise Conflict()
                    if m['kind']=='receipt':
                        r,po,item,n=L.receipt(s,m['source'])
                        if L.receipt_signature(r,po,item)!=m['fingerprint'] or n!=m['payment']:raise Conflict()
                    else:
                        r=L.admission(s,m['source'],m['kind']=='pay')
                        if token(r)!=m['fingerprint']:raise Conflict()
                        if m['kind']=='pay' and (r.get('r8State')!='نشط' or m['payment']>L.balance(d,m['student'])):raise Conflict()
                        if m['kind']=='register' and any(x.get('academicId')==m['student'] for x in s['records'].get('M001',[])):raise Conflict()
                    for x in js:
                        x.update(status='posted',reviewer=a,reviewNote=reason,ledger=identifier('M005'),posted_at=stamp);rows.append(ledger(x))
                    if m['kind']=='register':r.update(academicId=m['student'],status=L.REGLABEL,r8State='نشط',r8Discount=m['discount'],r51bRegistration=m['group'])
                    elif m['kind']=='receipt':r.update(status=L.APPROVED,reviewer=a,updated=stamp,item=item['id'],qty=int(po['fields']['qty']),ledgerId=js[0]['ledger'],r51bPosted=m['group'])
                else:
                    for x in js:x.update(status='rejected',reviewer=a,reviewNote=reason)
                id=m['group']
            event={'id':id,'k':'R13','action':'R51B-'+op,'time':stamp,'actor':a};d['events'].insert(0,{'op':'R51B-'+op,'id':id,'actor':a,'time':stamp});s['audit'].insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            L.validate_groups(s,d);validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            self._finance(c) # revalidate persisted ledger before commit
            return self._linked_view(a,s,d,rows)
    def plan_action(self,a,b):
        self._finance_scope(a);op=b['action'];create=op=='planLinked'
        if not self.writable(a) or a!=(MAKER if create else REVIEWER):raise Forbidden()
        if set(b)!=({'action','source','count','start'} if create else {'action','id','etag','reason'}):raise ValueError('Invalid fields')
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');s,d,rows=self._finance(c);items=s.setdefault('r9',{}).setdefault('items',[]);stamp=now()
            if create:
                r=L.admission(s,b['source'],True);st=r['academicId'];n=b['count'];start=day(b['start']);base=L.balance(d,st);posted=L.student_posted(d,st)
                if r.get('r8State')!='نشط' or any(x.get('type')=='installment' and x.get('fields',{}).get('student')==st and x.get('status')!='مرفوض تجريبيًا' for x in items):raise Conflict()
                L.schedule(base,n,start)
                if start<max(j['date'] for j in posted.values()):raise Conflict()
                id='PLT-PLAN-'+uuid.uuid4().hex[:20].upper();items.append({'id':id,'type':'installment','module':'M005','title':'خطة تقسيط الرصيد التجريبية','fields':{'student':st,'count':str(n),'date':start},'actor':a,'parent':'','status':L.PENDING,'created':stamp,'source':r['id'],'r51bPlan':True,'balanceMinor':base,'ledgerIds':sorted(posted)})
            else:
                id=b['id'];r=next((r for r in items if r.get('r51bPlan') is True and r['id']==id),None)
                if not r:raise NotFound()
                if r['status']!=L.PENDING or not isinstance(b['etag'],str) or not hmac.compare_digest(token(r),b['etag']) or not independent(a,r['actor']):raise Conflict()
                reason=text(b['reason'],500);st=r['fields']['student'];posted=L.student_posted(d,st)
                if op=='planApprove':
                    if L.admission(s,r['source'],True).get('r8State')!='نشط' or set(posted)!=set(r['ledgerIds']) or L.balance(d,st)!=r['balanceMinor']:raise Conflict()
                    r['schedule']=L.schedule(r['balanceMinor'],int(r['fields']['count']),r['fields']['date']);r['status']=L.APPROVED
                else:r['status']='مرفوض تجريبيًا'
                r.update(reviewer=a,reviewNote=reason,updated=stamp)
            event={'id':id,'k':'M005','action':'R51B-'+op,'actor':a,'time':stamp};d['events'].insert(0,{'op':'R51B-'+op,'id':id,'actor':a,'time':stamp});s['audit'].insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            L.plans(s,d);validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');self._finance(c)
            return self._linked_view(a,s,d,rows)
    def operations_action(self,a,b):
        self._finance_scope(a);op=b['action'];create=op in L.NEW
        if not self.writable(a) or a!=(MAKER if create else REVIEWER):raise Forbidden()
        fields={'source','period','date','reference'}|({'cash','payment'} if op=='vendorPay' else set()) if create else {'id','etag','reason'}
        if set(b)!=fields|{'action'}:raise ValueError('Invalid fields')
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');s,d,rows=self._finance(c);stamp=now()
            if create:
                p=next((p for p in d['periods'] if p['id']==b['period']),None)
                if not p:raise NotFound()
                dt=day(b['date']);rf=b['reference'];src=b['source']
                if p['status']!='open' or not p['start']<=dt<=p['end'] or any(q['status']=='closed' and dt<=q['end'] for q in d['periods']):raise Conflict()
                if op=='depreciate' and dt!=p['end']:raise Conflict()
                if not isinstance(rf,str) or not re.fullmatch(r'PLT-[A-Z0-9-]{1,48}',rf):raise ValueError('Pilot reference required')
                if any(js[0]['linked']['reference']==rf for js in L.groups(d).values() if js[0]['status']!='rejected'):raise Conflict()
                n,fp=L.proposal(s,d,op,src,dt,b.get('cash',''),b.get('payment'))
                gid='L-'+uuid.uuid4().hex[:20].upper();m={'group':gid,'kind':op,'source':src,'student':'','program':b.get('cash',''),'discount':None,'payment':n,'fingerprint':fp,'reference':rf}
                if len(d['journals'])>=1000:raise Conflict()
                rf,desc,deb,cred,n=L.entries(m)[0];amount(n);ref(rf)
                j={'id':identifier('R13-JRN51C'),'period':p['id'],'date':dt,'ref':rf,'description':desc,'debit':deb,'credit':cred,'amount':n,'center':'','asset':'','actor':a,'status':'pending','r51':True,'linked':m};d['journals'].append(j)
            else:
                j=next((x for x in d['journals'] if x['id']==b['id'] and x.get('linked',{}).get('kind') in L.NEW),None)
                if not j:raise NotFound()
                m=j['linked'];p=next(p for p in d['periods'] if p['id']==j['period']);reason=text(b['reason'],500)
                if not isinstance(b['etag'],str) or not hmac.compare_digest(token(j),b['etag']) or j['status']!='pending' or p['status']!='open' or not independent(a,j['actor']):raise Conflict()
                if op=='operationsApprove':
                    if any(q['status']=='closed' and j['date']<=q['end'] for q in d['periods']):raise Conflict()
                    n,fp=L.proposal(s,d,m['kind'],m['source'],j['date'],m['program'],m['payment'],j['id'])
                    if n!=m['payment'] or fp!=m['fingerprint']:raise Conflict()
                    j.update(status='posted',reviewer=a,reviewNote=reason,ledger=identifier('M005'),posted_at=stamp);rows.append(ledger(j))
                    if m['kind']=='capitalize':s['r9']['items'].append(L.capital_issue(s,d,j))
                elif op=='operationsReject':j.update(status='rejected',reviewer=a,reviewNote=reason)
                else:raise ValueError('Invalid action')
            event={'id':j['id'],'k':'R13','action':'R51C-'+op,'time':stamp,'actor':a};d['events'].insert(0,{'op':'R51C-'+op,'id':j['id'],'actor':a,'time':stamp});s['audit'].insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            L.validate_groups(s,d);validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');self._finance(c)
            return self._linked_view(a,s,d,rows)
