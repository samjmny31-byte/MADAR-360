"""Per-session proof and optional staff device requirement. Local pilot only."""
import json, re, secrets, time
from contextlib import closing
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from scoped_tasks_r46 import Forbidden, Conflict
from devices_r56l import eligible
from layout_r55g import admin_allowed
import transition_r56h as transition
TTL=120
TAG='BYC-MADAR-SESSION-R56M'

def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS device_policy_r56m (account TEXT PRIMARY KEY, required INTEGER NOT NULL CHECK(required IN (0,1)), revision INTEGER NOT NULL)')

def policy(c,account):
    return c.execute('SELECT required,revision FROM device_policy_r56m WHERE account=?',(account,)).fetchone() or (0,0)

def valid_device(c,s,did):
    if s['role']!='operator' or not eligible(c,s['user'],s['assignment']) or transition.blocked(c,s['assignment']):return None
    return c.execute("SELECT public_key,label FROM device_registry_r56l WHERE id=? AND account=? AND assignment=? AND status='verified'",(did,s['user'],s['assignment'])).fetchone()

def state(auth,s):
    with closing(auth.connect()) as c,c:
        return bool(policy(c,s['user'])[0]), bool(valid_device(c,s,s['device'])) if s.get('device') else True

def available(auth,s):
    with closing(auth.connect()) as c,c:
        return [{'id':d,'label':l} for d,l in c.execute("SELECT id,label FROM device_registry_r56l WHERE account=? AND assignment=? AND status='verified' ORDER BY label,id",(s['user'],s['assignment'])) if valid_device(c,s,d)]

def challenge(auth,s,did,origin):
    if s.get('device') or not isinstance(did,str) or not re.fullmatch('[0-9a-f]{32}',did):raise Conflict()
    with closing(auth.connect()) as c,c:
        if not valid_device(c,s,did):raise Forbidden()
    return json.dumps([TAG,did,s['user'],s['assignment'],secrets.token_hex(32),int(time.time())+TTL,origin],ensure_ascii=True,separators=(',',':'))

def verify(auth,s,payload,sig):
    if not payload or s.get('device'):raise Conflict()
    d=json.loads(payload)
    if d[5]<int(time.time()):raise Conflict()
    if not isinstance(sig,str) or not re.fullmatch('[0-9a-f]{128}',sig):raise ValueError('Invalid signature')
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        r=valid_device(c,s,d[1])
        if not r:raise Forbidden()
        try:Ed25519PublicKey.from_public_bytes(bytes.fromhex(r[0])).verify(bytes.fromhex(sig),payload.encode('ascii'))
        except InvalidSignature:raise Forbidden() from None
        auth.event(c,s['user'],'device.session.bind','ok',d[1])
    return d[1]

def admin_read(auth,s,grants,sessions):
    if not admin_allowed(s,grants):raise Forbidden()
    with closing(auth.connect()) as c,c:
        accounts=[]
        for n,a in c.execute("SELECT a.name,b.assignment FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE a.active=1 AND a.role='operator' ORDER BY a.name"):
            req,rev=policy(c,n);count=c.execute("SELECT count(*) FROM device_registry_r56l WHERE account=? AND assignment=? AND status='verified'",(n,a)).fetchone()[0]
            accounts.append({'account':n,'assignment':a,'required':bool(req),'revision':rev,'verified':count,'protected':a=='BYC-A-037','eligible':eligible(c,n,a) and not transition.blocked(c,a)})
        return {'accounts':accounts,'bound_sessions':sum(bool(x.get('device')) for x in sessions.values()),'required_accounts':sum(x['required'] for x in accounts),'lan':False,'production':False}

def change_policy(auth,s,grants,b):
    if not admin_allowed(s,grants):raise Forbidden()
    if not isinstance(b,dict) or set(b)!={'account','required','revision'} or not isinstance(b['account'],str) or type(b['required']) is not bool or type(b['revision']) is not int:raise ValueError('Invalid policy')
    n=b['account'];req=b['required']
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT assignment FROM assignment_bindings WHERE name=?',(n,)).fetchone()
        if not row or row[0]=='BYC-A-037' or not eligible(c,n,row[0]):raise Forbidden()
        old,rev=policy(c,n)
        if rev!=b['revision'] or bool(old)==req:raise Conflict()
        if req and (transition.blocked(c,row[0]) or not c.execute("SELECT 1 FROM device_registry_r56l WHERE account=? AND assignment=? AND status='verified'",(n,row[0])).fetchone()):raise Conflict()
        c.execute('INSERT INTO device_policy_r56m VALUES(?,?,?) ON CONFLICT(account) DO UPDATE SET required=excluded.required,revision=excluded.revision',(n,int(req),rev+1))
        auth.event(c,s['user'],'device.policy.change','ok',json.dumps({'account':n,'required':req,'revision':rev+1},separators=(',',':')))
    return n

def page(csrf,admin=False):
    import html
    title='سياسات الأجهزة والجلسات' if admin else 'إثبات الجهاز لهذه الجلسة'
    return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | {title}</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/devices56l.css"><script defer src="/sessions56m.js"></script></head><body data-csrf="{html.escape(csrf,quote=True)}" data-mode="{'admin' if admin else 'user'}"><main><header><div><small>مدار 360 · R56M · اتصال محلي</small><h1>{title}</h1><p>كلمة المرور أولًا · إثبات مفتاح الجهاز · إبطال الجلسة عند إلغاء التسجيل</p></div><a href="{'/devices56l' if admin else '/dashboard'}">{'سجل الأجهزة' if admin else 'مساحة العمل'}</a></header><div id="session-center"></div></main></body></html>'''.encode()
