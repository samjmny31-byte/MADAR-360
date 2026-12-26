"""Signed account-to-reference identity snapshots; no authority to transfer identity."""
import hashlib,hmac,json,time
from contextlib import closing
from html import escape
from connected_portals_r53c import ConnectedAuth,kind
from scoped_tasks_r46 import ASSIGNMENTS,Forbidden
from madar_local import dump
import layout_r55g as layout
import handover_r55i as handover
import transition_r56h as transition

# Actual call sites in inherited business modules; these still need explicit migration.
DEPENDENCIES=[('المالية','scoped_finance_r51c.py','استقلال طرفي العملية المالية'),('النماذج','scoped_forms_r47.py','استقلال الإنشاء والمراجعة والاعتماد'),('الأرشيف','scoped_archive_r49.py','استقلال الإيداع والتسليم'),('الملف الشخصي','scoped_documents_r48.py','ربط الشخص بالتكليف'),('دليل الأشخاص','scoped_people_r50.py','التفويضات الشخصية'),('التكليف المؤسسي','workflow_r55h.py','استقلال المسؤول والموظف')]

def snapshot(c,actor,action):
    # Legacy CLI events use the target as actor: do not claim authenticated identity.
    if action in ('account.bind','account.create','account.disable','portal.bind','portal.disable'):
        return {'kind':'account-target','assignment':None,'reference_person':None,'ledger_holder':None,'subject':None}
    r=c.execute('SELECT a.role,b.assignment FROM accounts a LEFT JOIN assignment_bindings b ON a.name=b.name WHERE a.name=?',(actor,)).fetchone()
    if r and r[0]=='operator' and r[1] in ASSIGNMENTS:
        a=r[1];person=ASSIGNMENTS[a]['person'];holder=None
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='handover_r55i'").fetchone():
            _,h=handover._load(c);holder=h['holders'].get(a)
        return {'kind':'staff-reference' if holder==person else 'staff-unresolved','assignment':a,'reference_person':person,'ledger_holder':holder,'subject':None}
    p=c.execute('SELECT subject FROM portal_accounts WHERE name=?',(actor,)).fetchone()
    return {'kind':kind(p[0]) or 'unknown' if p else 'auditor' if r and r[0]=='auditor' else 'unresolved','assignment':None,'reference_person':None,'ledger_holder':None,'subject':p[0] if p else None}

class IdentityAuth(ConnectedAuth):
    @staticmethod
    def event(c,actor,action,outcome,detail=''):
        key=c.execute('SELECT audit_key FROM settings WHERE id=1').fetchone()[0]
        last=c.execute('SELECT seq,mac FROM events ORDER BY seq DESC LIMIT 1').fetchone();seq=last[0]+1 if last else 1;prev=last[1] if last else '0'*64
        payload=dump({'seq':seq,'time':int(time.time()),'actor':actor,'action':action,'outcome':outcome,'detail':detail,'prev':prev,'identity_v1':snapshot(c,actor,action)})
        c.execute('INSERT INTO events VALUES(?,?,?)',(seq,payload,hmac.new(key,payload.encode(),hashlib.sha256).hexdigest()))

def report(auth,s,grants,protected):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    # Only trust the audit payload when its existing HMAC chain validates.
    from protection_r54 import audit_head
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');audit_head(c); d=transition.projection(c,protected)
        _,h=handover._load(c);rows=[]
        for x in d['positions']:
            a=x['id']; ref=ASSIGNMENTS[a]['person']; holder=h['holders'].get(a)
            rows.append({k:x[k] for k in ('id','title','unit','original','holder','mismatch','active','protected','plan_status')}|{'reference_person':ref,'holder_id':holder,'locked':bool(x['lock']),'bound':bool(x['account'])})
        events=[]
        for (raw,) in c.execute('SELECT payload FROM events ORDER BY seq DESC LIMIT 100'):
            e=json.loads(raw); events.append({k:e[k] for k in ('seq','time','actor','action','outcome')}|{'identity':e.get('identity_v1')})
        return {'positions':rows,'events':events,'dependencies':[{'name':n,'file':f,'reason':r} for n,f,r in DEPENDENCIES],'activation_enabled':False,'mode':'isolated-pilot'}

def page():
    return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | مركز الهوية الوظيفية</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/identity56i.css"><script defer src="/identity56i.js"></script></head><body><main><header><div><small>مدار 360 · مركز المطور · R56I</small><h1>مركز الهوية الوظيفية والتدقيق</h1><p>مرجع الشاغل، سجل التسليم، وحساب الدخول — ثلاثة مفاهيم منفصلة.</p></div><a href="/transition56h">انتقال التكليف</a></header><div id="identity"></div></main></body></html>'''.encode()
