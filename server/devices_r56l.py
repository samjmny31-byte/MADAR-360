"""Local pilot device inventory and proof of key possession, not an authentication factor."""
import hashlib, json, re, secrets, time
from contextlib import closing
from html import escape
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict
from layout_r55g import admin_allowed
import transition_r56h as transition
MAX_DEVICES=500
TTL=300

def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('''CREATE TABLE IF NOT EXISTS device_registry_r56l (
          id TEXT PRIMARY KEY, label TEXT NOT NULL, platform TEXT NOT NULL,
          account TEXT NOT NULL, assignment TEXT NOT NULL, public_key TEXT UNIQUE NOT NULL,
          status TEXT NOT NULL CHECK(status IN ('pending','verified','revoked')),
          nonce TEXT, expires INTEGER, revision INTEGER NOT NULL,
          created INTEGER NOT NULL, verified INTEGER, revoked INTEGER)''')

def payload(row):
    return json.dumps(['BYC-MADAR-DEVICE-R56L',row['id'],row['account'],row['assignment'],row['nonce'],row['expires']],ensure_ascii=True,separators=(',',':')).encode('ascii')

def rows(c):
    names='id label platform account assignment public_key status nonce expires revision created verified revoked'.split()
    return [dict(zip(names,r)) for r in c.execute('SELECT '+','.join(names)+' FROM device_registry_r56l ORDER BY created DESC,id')]

def eligible(c,account,assignment):
    r=c.execute('SELECT a.active,a.role,b.assignment FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE a.name=?',(account,)).fetchone()
    return bool(r and r[0] and r[1]=='operator' and r[2]==assignment and assignment in ASSIGNMENTS)

def public(auth,c,r):
    x={k:v for k,v in r.items() if k not in ('nonce','public_key')}
    x['fingerprint']=hashlib.sha256(bytes.fromhex(r['public_key'])).hexdigest()
    x['eligible']=eligible(c,r['account'],r['assignment']) and not transition.blocked(c,r['assignment'])
    x['challenge']=payload(r).decode() if r['status']=='pending' and r['expires']>=int(time.time()) else None
    return x

def projection(auth,c):
    a=[{'account':n,'assignment':p,'title':ASSIGNMENTS[p]['title']} for n,p in c.execute("SELECT a.name,b.assignment FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE a.active=1 AND a.role='operator' ORDER BY a.name") if p in ASSIGNMENTS and not transition.blocked(c,p)]
    return {'release':'R56L','devices':[public(auth,c,r) for r in rows(c)],'accounts':a,'mode':'isolated-pilot','lan':False,'device_authentication':False,'production':False}

def read(auth,s,grants):
    if not admin_allowed(s,grants):raise Forbidden()
    with closing(auth.connect()) as c,c:
        return projection(auth,c)

def change(auth,s,grants,b):
    if not admin_allowed(s,grants):raise Forbidden()
    if not isinstance(b,dict):raise ValueError('Invalid request')
    op=b.get('op'); fields={'register':{'label','platform','account','assignment','public_key'},'renew':{'id','revision'},'verify':{'id','revision','signature'},'revoke':{'id','revision'}}
    if not isinstance(op,str) or op not in fields or set(b)!=fields[op]|{'op'}:raise ValueError('Invalid request')
    now=int(time.time())
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        if op=='register':
            label=b['label']; platform=b['platform']; account=b['account']; assignment=b['assignment']; key=b['public_key']
            if not isinstance(label,str) or not 1<=len(label.strip())<=80 or any(ord(ch)<32 or ord(ch)==127 for ch in label) or platform not in ('Windows','Web','Mobile','Other') or not isinstance(account,str) or not isinstance(assignment,str) or not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid device')
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key))
            if not eligible(c,account,assignment) or transition.blocked(c,assignment):raise Forbidden()
            if c.execute('SELECT COUNT(*) FROM device_registry_r56l').fetchone()[0]>=MAX_DEVICES or c.execute('SELECT 1 FROM device_registry_r56l WHERE public_key=?',(key,)).fetchone():raise Conflict()
            did=secrets.token_hex(16)
            c.execute('INSERT INTO device_registry_r56l VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(did,label.strip(),platform,account,assignment,key,'pending',secrets.token_hex(32),now+TTL,0,now,None,None))
        else:
            did=b['id']; rev=b['revision']
            if not isinstance(did,str) or not re.fullmatch('[0-9a-f]{32}',did) or type(rev) is not int:raise ValueError('Invalid device reference')
            r=next((r for r in rows(c) if r['id']==did),None)
            if not r or r['revision']!=rev or r['status']=='revoked':raise Conflict()
            if op=='revoke':
                c.execute("UPDATE device_registry_r56l SET status='revoked',nonce=NULL,expires=NULL,revoked=?,revision=revision+1 WHERE id=?",(now,did))
            else:
                if r['status']!='pending':raise Conflict()
                if not eligible(c,r['account'],r['assignment']) or transition.blocked(c,r['assignment']):raise Forbidden()
                if op=='renew':c.execute('UPDATE device_registry_r56l SET nonce=?,expires=?,revision=revision+1 WHERE id=?',(secrets.token_hex(32),now+TTL,did))
                else:
                    sig=b['signature']
                    if not isinstance(sig,str) or not re.fullmatch('[0-9a-f]{128}',sig):raise ValueError('Invalid signature')
                    if now>r['expires']:raise Conflict()
                    try:Ed25519PublicKey.from_public_bytes(bytes.fromhex(r['public_key'])).verify(bytes.fromhex(sig),payload(r))
                    except InvalidSignature:raise ValueError('Invalid proof') from None
                    c.execute("UPDATE device_registry_r56l SET status='verified',nonce=NULL,expires=NULL,verified=?,revision=revision+1 WHERE id=?",(now,did))
        auth.event(c,s['user'],'device.registry.'+op,'ok',did)
        return projection(auth,c)

def page(csrf):
    return ('''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | الأجهزة والاتصال</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/devices56l.css"><script defer src="/devices56l.js"></script></head><body data-csrf="'''+escape(csrf,quote=True)+'''"><main><header><div><small>مدار 360 · مركز المطور · R56L</small><h1>الأجهزة والاتصال المؤسسي</h1><p>سجل الأجهزة · إثبات امتلاك المفتاح · إلغاء التسجيل</p></div><a href="/host56k">إدارة التشغيل</a></header><div id="devices"></div></main></body></html>''').encode()
