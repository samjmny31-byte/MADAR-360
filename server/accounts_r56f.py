"""Explicit pilot account administration, no change to business scopes or ownership."""
from contextlib import closing
from html import escape
import sqlite3,secrets,hmac
from secure_review_r45_next import NAME,digest
from scoped_tasks_r46 import ASSIGNMENTS,Forbidden,Conflict
from connected_portals_r53c import kind
from pilot_accounts_r56d import valid_password
from layout_r55g import admin_allowed

PROTECTED_POSITION='BYC-A-037'
REASONS={'onboarding','credential-reset','departure','return','security'}
def initialize(auth):
 with closing(auth.connect()) as c,c:
  c.execute('CREATE TABLE IF NOT EXISTS account_admin_r56f (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL)')
  c.execute('INSERT OR IGNORE INTO account_admin_r56f VALUES(1,0)')
def validate_grants(grants,layouts):
 if not isinstance(grants,(list,tuple)) or any(not isinstance(g,str) for g in grants) or len(set(grants))!=len(grants) or not set(grants)<=set(layouts):raise ValueError('Account administrators require explicit layout administrator grant')
 return frozenset(grants)
def _data(c,protected):
 staff=[dict(name=n,role=r,assignment=a,active=bool(v),protected=(n in protected or a==PROTECTED_POSITION)) for n,r,a,v in c.execute('SELECT a.name,a.role,b.assignment,a.active FROM accounts a LEFT JOIN assignment_bindings b ON a.name=b.name ORDER BY a.name')]
 portals=[dict(name=n,role=kind(s) or 'unknown',assignment=None,active=bool(v),protected=(n in protected or kind(s) is None)) for n,s,v in c.execute('SELECT name,subject,active FROM portal_accounts ORDER BY name')]
 bound={x['assignment'] for x in staff}
 return {'revision':c.execute('SELECT revision FROM account_admin_r56f WHERE id=1').fetchone()[0],'accounts':staff+portals,'positions':[{'id':a,'title':x['title'],'available':a not in bound and a!=PROTECTED_POSITION} for a,x in ASSIGNMENTS.items()]}
def read(auth,s,grants,protected):
 if not admin_allowed(s,grants):raise Forbidden()
 with closing(auth.connect()) as c,c:
  c.execute('BEGIN');return _data(c,protected)
def change(auth,s,grants,protected,b):
 if not admin_allowed(s,grants):raise Forbidden()
 if not isinstance(b,dict):raise ValueError('Invalid request')
 op=b.get('op');fields={'create':{'assignment','password'},'rotate':{'password'},'disable':set(),'enable':{'password'}}
 if not isinstance(op,str) or op not in fields or set(b)!=({'op','revision','name','reason'}|fields[op]) or type(b['revision']) is not int or not isinstance(b['name'],str) or not NAME.fullmatch(b['name']) or not isinstance(b['reason'],str) or b['reason'] not in REASONS:raise ValueError('Invalid request')
 n=b['name'];pw=b.get('password');
 if op!='disable':valid_password(pw)
 if n in protected or n==s['user']:raise Forbidden()
 with closing(auth.connect()) as c,c:
  c.execute('BEGIN IMMEDIATE');d=_data(c,protected)
  if d['revision']!=b['revision']:raise Conflict()
  old=next((x for x in d['accounts'] if x['name']==n),None)
  if op=='create':
   a=b['assignment']
   if not isinstance(a,str) or not any(x['id']==a and x['available'] for x in d['positions']) or old:raise Conflict()
   salt=secrets.token_bytes(16);c.execute('INSERT INTO accounts VALUES(?,?,?,?,1)',(n,'operator',salt,digest(salt,pw)));c.execute('INSERT INTO assignment_bindings VALUES(?,?)',(n,a))
  else:
   if not old or old['protected']:raise Forbidden()
   if (op in ('disable','rotate') and not old['active']) or (op=='enable' and old['active']):raise Conflict()
   table='portal_accounts' if old['role'] in ('student','guardian','lecturer') else 'accounts'
   if op=='disable':c.execute(f'UPDATE {table} SET active=0 WHERE name=?',(n,))
   else:
    salt0,verifier=c.execute(f'SELECT salt,verifier FROM {table} WHERE name=?',(n,)).fetchone()
    if hmac.compare_digest(digest(salt0,pw),verifier):raise ValueError('Password must differ')
    salt=secrets.token_bytes(16);c.execute(f'UPDATE {table} SET salt=?,verifier=?,active=1 WHERE name=?',(salt,digest(salt,pw),n))
  c.execute('UPDATE account_admin_r56f SET revision=revision+1 WHERE id=1');auth.event(c,s['user'],'account.admin.'+op,'ok',n+' '+b['reason']);return _data(c,protected)
def page(csrf):
 return f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار | إدارة الحسابات</title><link rel="stylesheet" href="/accounts56f.css"><script defer src="/accounts56f.js"></script></head><body data-csrf="{escape(csrf,quote=True)}"><main><header><div><small>مدار 360 · مركز المطور</small><h1>إدارة الحسابات والتكليفات</h1><p>إدارة الدخول دون تغيير ملكية السجلات أو صلاحيات الأعمال.</p></div><a href="/layout55g">← مركز المطور</a></header><div id="account-manager"></div></main></body></html>'''.encode()
