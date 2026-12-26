"""Synthetic net accrual only. No disbursements, cash movements or deduction policies."""
from calendar import monthrange
from scoped_tasks_r46 import Conflict, Forbidden, NotFound
from scoped_forms_r47 import now

PAIR = ('مصروف الرواتب', 'مستحقات الموظفين')

def month_end(month):
    y,m = map(int,month.split('-'))
    return f'{month}-{monthrange(y,m)[1]:02d}'

def validate(state, finance):
    entries = [j for j in finance['journals'] if 'payroll' in j]
    if not entries:
        return
    import payroll_r56x as pay
    sources = {r['id']:r for r in pay.records(state,finance)}
    taken = set()
    for j in entries:
        r = sources.get(j['payroll'])
        if (not r or r['status']!='approved' or 'linked' in j or
                j['period']!=r['period'] or j['amount']!=r['net'] or
                j['date']!=month_end(r['month']) or (j['debit'],j['credit'])!=PAIR):
            raise Conflict()
        if j['status'] != 'rejected':
            if r['id'] in taken:
                raise Conflict()
            taken.add(r['id'])

def request(service, authdb, state, finance, body):
    import payroll_r56x as pay
    from scoped_finance_r51c import identifier, independent
    if not service.writable(pay.ACCOUNTING):
        raise Forbidden()
    source = next((r for r in pay.records(state,finance) if r['id']==body['id']
                   and r['status']=='approved'),None)
    if source is None:
        raise NotFound()
    if (type(body['revision']) is not int or body['revision']!=source['revision']
            or source['net']<=0 or len(finance['journals'])>=1000):
        raise Conflict()
    for role in (pay.MAKER,pay.REVIEWER,source['assignment']):
        if not pay.eligible(authdb,role) or not independent(pay.ACCOUNTING,role):
            raise Forbidden()
    pay.period_ok(finance,source['period'],source['month'])
    attempts=[j for j in finance['journals'] if j.get('payroll')==source['id']]
    if attempts and body.get('retry')!=attempts[-1]['id']:
        raise Conflict()
    if not attempts and 'retry' in body:
        raise Conflict()
    if any(j['status']!='rejected' for j in attempts):
        raise Conflict()
    jid=identifier('R13-JRN51')
    finance['journals'].append(dict(id=jid,period=source['period'],date=month_end(source['month']),
        ref='PLT-FIN-PAY-'+jid.split('-')[-1].upper(),
        description='استحقاق صافي تجريبي · '+source['month']+' · '+source['reference'],
        debit=PAIR[0],credit=PAIR[1],amount=source['net'],center='',asset='',actor=pay.ACCOUNTING,
        status='pending',r51=True,payroll=source['id']))
    stamp=now()
    finance['events'].insert(0,dict(op='R51-journal',id=jid,actor=pay.ACCOUNTING,time=stamp))
    event=dict(id=jid,k='R13',action='R51-journal',time=stamp,actor=pay.ACCOUNTING)
    state['audit'].insert(0,event)
    state.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
    validate(state,finance)
    return dict(id=jid,status='pending',source=source['id'])
