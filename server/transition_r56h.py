"""Pilot transition locks. A custody ledger change never grants a new identity."""
from contextlib import closing
from html import escape
from datetime import datetime, timezone
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict
import handover_r55i as handover
import accounts_r56f as accounts
import layout_r55g as layout


def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS transition_r56h (assignment TEXT PRIMARY KEY, plan TEXT NOT NULL UNIQUE, sender TEXT NOT NULL, receiver TEXT NOT NULL, actor TEXT NOT NULL, frozen_at TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS transition_meta_r56h (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL)')
        c.execute('INSERT OR IGNORE INTO transition_meta_r56h VALUES(1,0)')


def blocked(c,a):
    if a not in ASSIGNMENTS:return True
    _,h=handover._load(c)
    return h['holders'].get(a)!=ASSIGNMENTS[a]['person'] or bool(c.execute('SELECT 1 FROM transition_r56h WHERE assignment=?',(a,)).fetchone())


def can_access(auth,a):
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');return not blocked(c,a)


def projection(c,protected):
    ar=accounts._data(c,protected);hr,h=handover._load(c)
    by={x['assignment']:x for x in ar['accounts'] if x['assignment']}
    names={p['id']:p['name'] for p in h['people']}
    locks={r[0]:dict(zip(('assignment','plan','sender','receiver','actor','frozen_at'),r)) for r in c.execute('SELECT * FROM transition_r56h')}
    rows=[]
    for a,x in ASSIGNMENTS.items():
        account=by.get(a);holder=h['holders'].get(a);lk=locks.get(a);draft=next((p for p in h['plans'] if p['position']==a and p['status']=='draft'),None)
        locked_plan=next((p for p in h['plans'] if lk and p['id']==lk['plan']),None)
        prot=a==accounts.PROTECTED_POSITION or bool(account and account['protected']);mismatch=holder!=x['person']
        rows.append({'id':a,'title':x['title'],'unit':x['unit'],'original':names.get(x['person'],x['person']),'holder':names.get(holder,holder),'mismatch':mismatch,'account':account['name'] if account else None,'active':bool(account and account['active']),'protected':prot,'lock':lk,'draft':draft['id'] if draft else None,'receiver':names.get(draft['receiver'],draft['receiver']) if draft else None,'checked':sum(bool(i['checked']) for i in draft['items']) if draft else 0,'items':len(draft['items']) if draft else 0,'plan_status':locked_plan['status'] if locked_plan else None,'can_freeze':bool(draft and not prot and not mismatch and not lk and draft['sender']==holder),'can_release':bool(lk and locked_plan and locked_plan['status']=='cancelled' and not draft and not mismatch and not prot)})
    return {'revision':c.execute('SELECT revision FROM transition_meta_r56h WHERE id=1').fetchone()[0],'account_revision':ar['revision'],'handover_revision':hr,'positions':rows,'activation_enabled':False,'mode':'isolated-pilot'}


def read(auth,s,grants,protected):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');return projection(c,protected)


def change(auth,s,grants,protected,b):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    if not isinstance(b,dict) or set(b)!={'op','assignment','plan','revision','account_revision','handover_revision'} or b['op'] not in ('freeze','release') or not isinstance(b['assignment'],str) or not isinstance(b['plan'],str) or any(type(b[k]) is not int for k in ('revision','account_revision','handover_revision')):raise ValueError('Invalid transition')
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE');d=projection(c,protected)
        if any(d[k]!=b[k] for k in ('revision','account_revision','handover_revision')):raise Conflict()
        x=next((x for x in d['positions'] if x['id']==b['assignment']),None)
        if not x or x['protected'] or x['account']==s['user']:raise Forbidden()
        a=x['id'];_,h=handover._load(c)
        if b['op']=='freeze':
            if not x['can_freeze'] or x['draft']!=b['plan']:raise Conflict()
            p=next(p for p in h['plans'] if p['id']==b['plan'])
            c.execute('INSERT INTO transition_r56h VALUES(?,?,?,?,?,?)',(a,p['id'],p['sender'],p['receiver'],s['user'],datetime.now(timezone.utc).isoformat()))
            if x['active']:
                if c.execute("UPDATE accounts SET active=0 WHERE name=? AND role='operator' AND active=1",(x['account'],)).rowcount!=1:raise Conflict()
                c.execute('UPDATE account_admin_r56f SET revision=revision+1 WHERE id=1')
                auth.event(c,s['user'],'transition.suspend.account','ok',x['account'])
        else:
            if not x['can_release'] or x['lock']['plan']!=b['plan']:raise Conflict()
            c.execute('DELETE FROM transition_r56h WHERE assignment=?',(a,))
        c.execute('UPDATE transition_meta_r56h SET revision=revision+1 WHERE id=1')
        auth.event(c,s['user'],'transition.'+b['op'],'ok',a+' '+b['plan'])
        return projection(c,protected),x['account']


def check_account_change(auth,b):
    # Called under the server mutation lock, before legacy account administration.
    if not isinstance(b,dict):raise ValueError('Invalid request')
    if b.get('op') not in ('create','enable','rotate'):return
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN')
        if b['op']=='create':a=b.get('assignment')
        else:
            if not isinstance(b.get('name'),str):raise ValueError('Invalid account name')
            row=c.execute('SELECT assignment FROM assignment_bindings WHERE name=?',(b['name'],)).fetchone();a=row[0] if row else None
        if a is not None and blocked(c,a):raise Conflict()


def check_confirm(auth,b):
    if not isinstance(b,dict):raise ValueError('Invalid request')
    if b.get('op')!='confirm':return
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');_,h=handover._load(c)
        p=next((p for p in h['plans'] if p['id']==b.get('plan')),None)
        if not p:raise Conflict()
        a=p['position'];lk=c.execute('SELECT plan,sender,receiver FROM transition_r56h WHERE assignment=?',(a,)).fetchone()
        if a==accounts.PROTECTED_POSITION or not lk or tuple(lk)!=(p['id'],p['sender'],p['receiver']):raise Conflict()
        if c.execute('SELECT 1 FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE b.assignment=? AND a.active=1',(a,)).fetchone():raise Conflict()


def page(csrf):
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | انتقال التكليف</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/transition56h.css"><script defer src="/transition56h.js"></script></head><body data-csrf="{escape(csrf,quote=True)}"><main><header><div><small>مدار 360 · مركز المطور</small><h1>مركز انتقال التكليف الوظيفي</h1><p>إيقاف الوصول، مراجعة الجرد، وحفظ مسؤولية التكليف دون نقل الهوية الشخصية.</p></div><a href="/lifecycle56g">دورة حياة الموظف</a></header><div id="transition"></div></main></body></html>'''.encode()
