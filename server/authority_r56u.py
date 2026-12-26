"""Consent-based, temporary directory-only delegation in the synthetic pilot."""
import hashlib,json,secrets,time
from contextlib import closing
from datetime import datetime,timezone
from scoped_tasks_r46 import ASSIGNMENTS,Forbidden,Conflict,NotFound
from scoped_archive_r49 import independent_super
from layout_r55g import admin_allowed
from transition_r56h import blocked

MAX_DAYS=7
MAX_RECORDS=500
COLUMNS=('id','owner','delegate','person','owner_account','delegate_account','owner_epoch','delegate_epoch','created','days','reason','state','expires','revision')

def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS authority_r56u (id TEXT PRIMARY KEY,owner TEXT NOT NULL,delegate TEXT NOT NULL,person TEXT NOT NULL,owner_account TEXT NOT NULL,delegate_account TEXT NOT NULL,owner_epoch TEXT NOT NULL,delegate_epoch TEXT NOT NULL,created INTEGER NOT NULL,days INTEGER NOT NULL,reason TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN (\'pending\',\'active\',\'revoked\')),expires INTEGER NOT NULL,revision INTEGER NOT NULL)')
        c.execute('CREATE TRIGGER IF NOT EXISTS authority_r56u_no_delete BEFORE DELETE ON authority_r56u BEGIN SELECT RAISE(ABORT,\'Historical delegation\'); END')

def binding(c,a):
    if blocked(c,a):return None
    r=c.execute("SELECT a.name,a.salt FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE b.assignment=? AND a.role='operator' AND a.active=1",(a,)).fetchone()
    return (r[0],hashlib.sha256(r[1]).hexdigest()) if r else None

def rows(c):return [dict(zip(COLUMNS,r)) for r in c.execute('SELECT '+','.join(COLUMNS)+' FROM authority_r56u ORDER BY created DESC,id')]

def valid(c,tasks,r,now):
    return (now<r['expires'] and r['person'] in tasks.grants.get(r['owner'],()) and independent_super(r['delegate'],r['owner']) and binding(c,r['owner'])==(r['owner_account'],r['owner_epoch']) and binding(c,r['delegate'])==(r['delegate_account'],r['delegate_epoch']))

def state(c,tasks,r,now):
    if r['state']=='revoked':return 'revoked'
    if now>=r['expires']:return 'expired'
    if not valid(c,tasks,r,now):return 'ineligible'
    return r['state']

def public(c,tasks,r,now):
    return {k:r[k] for k in ('id','owner','delegate','person','created','days','reason','expires','revision')}|{'state':state(c,tasks,r,now),'owner_title':ASSIGNMENTS[r['owner']]['title'],'delegate_title':ASSIGNMENTS[r['delegate']]['title']}

def read(auth,tasks,s,admins,now=None):
    if s['role']!='operator':raise Forbidden()
    now=int(time.time()) if now is None else now;admin=admin_allowed(s,admins)
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');rs=rows(c);options=[]
        if admin:
            with closing(tasks.store.connect()) as d:
                d.execute('BEGIN')
                for owner in tasks.grants:
                    if not binding(c,owner):continue
                    delegates=[{'id':a,'title':x['title']} for a,x in ASSIGNMENTS.items() if independent_super(a,owner) and binding(c,a)]
                    if delegates:options.append({'owner':owner,'title':ASSIGNMENTS[owner]['title'],'people':tasks._direct(d,owner),'delegates':delegates})
        visible=[]
        with closing(tasks.store.connect()) as d:
            d.execute('BEGIN')
            for r in rs:
                if admin or s['assignment']==r['owner'] or (s['assignment']==r['delegate'] and state(c,tasks,r,now)=='active' and any(p['id']==r['person'] for p in tasks._direct(d,r['owner']))):
                    visible.append(public(c,tasks,r,now))
        return {'admin':admin,'assignment':s['assignment'],'csrf':s['csrf'],'max_days':MAX_DAYS,'options':options,'records':visible}

def change(auth,tasks,s,admins,b,now=None):
    if s['role']!='operator':raise Forbidden()
    if not isinstance(b,dict):raise ValueError('Invalid request')
    now=int(time.time()) if now is None else now;op=b.get('op');admin=admin_allowed(s,admins)
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE');rs=rows(c)
        if op=='create':
            if not admin:raise Forbidden()
            if set(b)!={'op','owner','delegate','person','days','reason'} or any(not isinstance(b[k],str) for k in ('owner','delegate','person','reason')) or type(b['days']) is not int or not 1<=b['days']<=MAX_DAYS or not 1<=len(b['reason'].strip())<=200:raise ValueError('Invalid proposal')
            o,a,p=b['owner'],b['delegate'],b['person'];ob,db=binding(c,o),binding(c,a)
            if not ob or not db or not independent_super(a,o) or p not in tasks.grants.get(o,()):raise Forbidden()
            with closing(tasks.store.connect()) as d:
                d.execute('BEGIN')
                if not any(x['id']==p for x in tasks._direct(d,o)):raise Forbidden()
            if len(rs)>=MAX_RECORDS or any(r['delegate']==a and r['person']==p and state(c,tasks,r,now) in ('pending','active') for r in rs):raise Conflict()
            id=secrets.token_hex(16);c.execute('INSERT INTO authority_r56u VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(id,o,a,p,*[ob[0],db[0],ob[1],db[1]],now,b['days'],b['reason'].strip(),'pending',now+86400,1))
        elif op in ('approve','revoke'):
            if set(b)!={'op','id','revision'} or not isinstance(b['id'],str) or type(b['revision']) is not int:raise ValueError('Invalid action')
            id=b['id'];r=next((x for x in rs if x['id']==id),None)
            if not r:raise NotFound()
            if op=='approve' and (s['assignment']!=r['owner'] or s['user']!=r['owner_account']):raise Forbidden()
            if op=='revoke' and not (admin or s['assignment']==r['owner'] and s['user']==r['owner_account']):raise Forbidden()
            if r['revision']!=b['revision']:raise Conflict()
            if op=='approve':
                if state(c,tasks,r,now)!='pending':raise Conflict()
                c.execute("UPDATE authority_r56u SET state='active',expires=?,revision=revision+1 WHERE id=?",(now+r['days']*86400,id))
            else:
                if r['state']=='revoked':raise Conflict()
                c.execute("UPDATE authority_r56u SET state='revoked',revision=revision+1 WHERE id=?",(id,))
        else:raise ValueError('Unknown action')
        r=next(x for x in rows(c) if x['id']==id)
        auth.event(c,s['user'],'authority.'+op,'ok',json.dumps({k:r[k] for k in ('id','owner','delegate','person','state','expires','revision','reason')},ensure_ascii=False))
        return public(c,tasks,r,now)

def directory(auth,tasks,a,now=None):
    tasks._scope(a);now=int(time.time()) if now is None else now
    with closing(auth.connect()) as c,closing(tasks.store.connect()) as d:
        c.execute('BEGIN');d.execute('BEGIN');out={r['id']:r|{'access':'direct'} for r in tasks._direct(d,a)}
        for r in rows(c):
            if r['delegate']!=a or r['person'] in out or state(c,tasks,r,now)!='active':continue
            p=next((p for p in tasks._direct(d,r['owner']) if p['id']==r['person']),None)
            if p:out[p['id']]=p|{'access':'delegated','expires':datetime.fromtimestamp(r['expires'],timezone.utc).isoformat()}
        return {'records':list(out.values()),'pilot':True}

def detail(auth,tasks,a,id):
    r=next((x for x in directory(auth,tasks,a)['records'] if x['id']==id),None)
    if not r:raise NotFound()
    return r|{'documents_available':False}

def page():
    return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | التفويض المؤسسي</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/authority56u.css"><script defer src="/authority56u.js"></script></head><body><main><header><div><small>MADAR 360 · R56U · AUTHORITY</small><h1>التفويض المؤسسي المؤقت</h1><p>قراءة دليل الأشخاص فقط · موافقة صاحب النطاق · انتهاء وإلغاء آمن</p></div><a href="/dashboard">مساحة العمل</a></header><div id="authority"></div></main></body></html>'''.encode()
