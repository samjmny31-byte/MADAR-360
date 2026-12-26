"""Pilot personnel continuity and atomic multi-account suspension. No successor activation."""
from contextlib import closing
from html import escape
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict
import accounts_r56f as accounts
import handover_r55i as handover
import layout_r55g as layout

REASONS={'departure','temporary-leave','security'}

def projection(c,protected):
    ar=accounts._data(c,protected); hr,h=handover._load(c)
    staff={x['assignment']:x for x in ar['accounts'] if x['assignment'] is not None}
    people=[]
    for p in h['people']:
        pid=p['id']; positions=[]
        for a,x in ASSIGNMENTS.items():
            holder=h['holders'][a]
            if pid not in (x['person'],holder):continue
            record=staff.get(a); plans=[q for q in h['plans'] if q['position']==a]
            draft=next((q for q in reversed(plans) if q['status']=='draft'),None)
            recorded=next((q for q in reversed(plans) if q['status']=='recorded'),None)
            positions.append({'id':a,'title':x['title'],'unit':x['unit'],'original':x['person'],'holder':holder,'account':record['name'] if record else None,'active':bool(record and record['active']),'protected':a==accounts.PROTECTED_POSITION or bool(record and record['protected']),'draft':draft['id'] if draft else None,'recorded':recorded['id'] if recorded else None,'checked':sum(bool(i['checked']) for i in draft['items']) if draft else None,'items':len(draft['items']) if draft else None})
        # Account ownership is still original-person based. Do not infer a new identity from the custody ledger.
        mismatch=any(x['original']!=x['holder'] for x in positions)
        protection=any(x['protected'] for x in positions)
        active=sorted(x['account'] for x in positions if x['active'])
        blockers=[]
        if mismatch:blockers.append('identity-mismatch')
        if protection:blockers.append('protected-position')
        if not active:blockers.append('no-active-account')
        people.append({'id':pid,'name':p['name'],'source':p['source'],'positions':positions,'active_accounts':active,'blockers':blockers,'can_suspend':not blockers})
    return {'account_revision':ar['revision'],'handover_revision':hr,'people':people,'mode':'isolated-pilot','transfer_enabled':False}

def read(auth,s,grants,protected):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');return projection(c,protected)

def suspend(auth,s,grants,protected,b):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    if not isinstance(b,dict) or set(b)!={'person','account_revision','handover_revision','accounts','reason'} or not isinstance(b['person'],str) or type(b['account_revision']) is not int or type(b['handover_revision']) is not int or not isinstance(b['accounts'],list) or any(not isinstance(n,str) for n in b['accounts']) or len(set(b['accounts']))!=len(b['accounts']) or not isinstance(b['reason'],str) or b['reason'] not in REASONS:raise ValueError('Invalid departure request')
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE');d=projection(c,protected)
        if (d['account_revision'],d['handover_revision'])!=(b['account_revision'],b['handover_revision']):raise Conflict()
        p=next((x for x in d['people'] if x['id']==b['person']),None)
        if not p or not p['can_suspend'] or s['user'] in b['accounts']:raise Forbidden()
        if sorted(b['accounts'])!=p['active_accounts']:raise Conflict()
        for n in p['active_accounts']:
            if c.execute("UPDATE accounts SET active=0 WHERE name=? AND role='operator' AND active=1",(n,)).rowcount!=1:raise Conflict()
            auth.event(c,s['user'],'lifecycle.suspend.account','ok',n+' '+b['reason'])
        c.execute('UPDATE account_admin_r56f SET revision=revision+1 WHERE id=1')
        auth.event(c,s['user'],'lifecycle.suspend.person','ok',p['id']+' '+b['reason']+' '+str(len(p['active_accounts'])))
        return projection(c,protected)

def page(csrf):
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | دورة حياة الموظف</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/lifecycle56g.css"><script defer src="/lifecycle56g.js"></script></head><body data-csrf="{escape(csrf,quote=True)}"><main><header><div><small>مدار 360 · مركز المطور</small><h1>دورة حياة الموظف والتكليف</h1><p>جرد الحسابات والتكليفات ومحاضر التسليم. إيقاف جماعي موثق دون حذف أو نقل ملكية.</p></div><a href="/accounts56f">إدارة الحسابات</a></header><div id="lifecycle"></div></main></body></html>'''.encode()
