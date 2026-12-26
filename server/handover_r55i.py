"""Pilot custody ledger. It never changes authentication, institutional records or authorization."""
import json,uuid
from datetime import datetime,timezone
from contextlib import closing
from html import escape
from scoped_tasks_r46 import ASSIGNMENTS,ORG,Forbidden,Conflict,NotFound,ROOT,Tasks
import layout_r55g as layout
import workflow_r55h as workflow
KINDS={'task':'مهمة','document':'ملف أو وثيقة','asset':'عهدة أو أصل','key':'مفتاح أو وسيلة وصول (دون أسرار)','other':'أخرى'}
def txt(v,n):
 if not isinstance(v,str) or not 1<=len(v.strip())<=n or any(ord(x)<32 for x in v.strip()):raise ValueError('Invalid text')
 return v.strip()
def uid():return str(uuid.uuid4())
def at():return datetime.now(timezone.utc).isoformat()
def initialize(auth):
 with closing(auth.connect()) as c,c:
  c.execute('CREATE TABLE IF NOT EXISTS handover_r55i (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, state TEXT NOT NULL)')
  c.execute('INSERT OR IGNORE INTO handover_r55i VALUES(1,0,?)',(json.dumps({'people':[{ 'id':p['id'],'name':p['name'],'source':'R5'} for p in ORG['people']], 'plans':[], 'holders':{a:r['person'] for a,r in ASSIGNMENTS.items()},'history':[]},ensure_ascii=False),))
def _load(c):
 rev,raw=c.execute('SELECT revision,state FROM handover_r55i WHERE id=1').fetchone();return rev,json.loads(raw)
def project(rev,s):return {'revision':rev,**s,'positions':[{'id':a,'title':r['title'],'unit':r['unit'],'original':r['person']} for a,r in ASSIGNMENTS.items()],'kinds':KINDS,'mode':'pilot-register-only'}
def read(auth):
 with closing(auth.connect()) as c:return project(*_load(c))
def snapshot(service,a):
 # Use existing record-level projections; do not expose content/attachments or other people's records.
 result=[]
 def add(kind,source,ref,title,version=''):result.append({'id':uid(),'kind':kind,'source':source,'ref':str(ref),'title':str(title)[:180],'version':str(version),'checked':False})
 for r in service.listing(a)['tasks']:
  if r['status'] not in ('done','legacyClosed'):add('task','legacy-task',r['id'],r['title'],r['etag'])
 for r in workflow.read(service,a,{})['tasks']:
  if r['assignee']==a and r['status']!='done':add('task','workflow',r['id'],r['title'],r['revision'])
 for r in service.archives(a)['records']:add('document','archive',r['id'],r['title'],r['version'])
 for r in service.list_forms(a)['forms']:
  if r['author']==a and r['status'] in ('draft','returned','review'):
   add('document','form',r['id'],r['name'],r['etag'])
 try:
  for r in service.office(a)['records']:
   if r['owner']==a and r['status']!='archived':add('document','office',r['id'],r['title'],r['etag'])
 except Forbidden:pass
 if len(result)>2000:raise Conflict()
 return result
def change(auth,service,session,grants,b):
 if not layout.admin_allowed(session,grants):raise Forbidden()
 if not isinstance(b,dict) or type(b.get('revision'))!=int:raise ValueError('Invalid payload')
 op=b.get('op'); expected={'hire':{'name','job'},'create':{'position','receiver','reason'},'add':{'plan','kind','title','ref'},'check':{'plan','item','checked'},'reorder':{'plan','order'},'confirm':{'plan','note'},'cancel':{'plan','note'},'refresh':{'plan'}}
 if op not in expected or set(b)!=expected[op]|{'op','revision'}:raise ValueError('Invalid fields')
 with closing(auth.connect()) as c,c:
  c.execute('BEGIN IMMEDIATE');rev,s=_load(c)
  if rev!=b['revision']:raise Conflict()
  people={p['id']:p for p in s['people']}; detail=''
  if op=='hire':
   name=txt(b['name'],180);job=txt(b['job'],180)
   if any(p['name'].casefold()==name.casefold() for p in people.values()):raise Conflict()
   detail='NEW-'+uid();s['people'].append({'id':detail,'name':name,'job':job,'source':'candidate'})
  elif op=='create':
   a=b['position'];receiver=b['receiver']
   if a not in ASSIGNMENTS or receiver not in people or receiver==s['holders'][a]:raise ValueError('Invalid assignment or receiver')
   if any(p['position']==a and p['status']=='draft' for p in s['plans']):raise Conflict()
   detail=uid();items=snapshot(service,a)
   prior=next((p for p in reversed(s['plans']) if p['position']==a and p['status']=='recorded'),None)
   if prior:items.extend({k:i[k] for k in ('kind','source','ref','title')}|{'id':uid(),'checked':False} for i in prior['items'] if i['source']=='manual')
   if len(items)>2000:raise Conflict()
   s['plans'].append({'id':detail,'position':a,'sender':s['holders'][a],'receiver':receiver,'reason':txt(b['reason'],500),'status':'draft','created':at(),'items':items})
  else:
   p=next((p for p in s['plans'] if p['id']==b['plan']),None)
   if p is None:raise NotFound()
   if p['status']!='draft':raise Conflict()
   detail=p['id'];items=p['items']
   if op=='add':
    if b['kind'] not in KINDS or len(items)>=2000:raise ValueError('Invalid item')
    ref=txt(b['ref'],180);title=txt(b['title'],180)
    if any(i['kind']==b['kind'] and i['ref']==ref for i in items):raise Conflict()
    items.append({'id':uid(),'kind':b['kind'],'source':'manual','ref':ref,'title':title,'checked':False})
   elif op=='check':
    if type(b['checked'])!=bool:raise ValueError('Invalid check')
    item=next((i for i in items if i['id']==b['item']),None)
    if item is None:raise NotFound()
    item['checked']=b['checked']
   elif op=='reorder':
    order=b['order'];lookup={i['id']:i for i in items}
    if not isinstance(order,list) or any(not isinstance(i,str) for i in order) or len(order)!=len(lookup) or set(order)!=set(lookup):raise ValueError('Invalid order')
    p['items']=[lookup[i] for i in order]
   elif op=='refresh':
    new=snapshot(service,p['position']);old={(i['source'],i['ref'],i.get('version','')):i for i in items if i['source']!='manual'}
    for i in new:
     key=(i['source'],i['ref'],i.get('version',''))
     if key in old and old[key]['title']==i['title']:i['id']=old[key]['id'];i['checked']=old[key]['checked']
    p['items']=new+[i for i in items if i['source']=='manual']
    if len(p['items'])>2000:raise Conflict()
   elif op=='confirm':
    if not items or not all(i['checked'] for i in items) or s['holders'][p['position']]!=p['sender']:raise Conflict()
    # Detect newly added open tasks/documents after initial snapshot.
    original={(i['source'],i['ref'],i['title'],i.get('version','')) for i in items if i['source']!='manual'}
    current={(i['source'],i['ref'],i['title'],i.get('version','')) for i in snapshot(service,p['position'])}
    if current!=original:raise Conflict()
    p['note']=txt(b['note'],500);p['status']='recorded';p['recorded']=at();s['holders'][p['position']]=p['receiver']
    for i in items:i['custodian']=p['receiver']
   elif op=='cancel':p['note']=txt(b['note'],500);p['status']='cancelled'
  if len(s['history'])>=10000 or len(s['people'])>500 or len(s['plans'])>1000:raise Conflict()
  s['history'].append({'revision':rev+1,'actor':session['user'],'op':op,'ref':detail,'at':at()})
  c.execute('UPDATE handover_r55i SET revision=?,state=? WHERE id=1',(rev+1,json.dumps(s,ensure_ascii=False)))
  auth.event(c,session['user'],'handover.'+op,'ok',detail)
  return project(rev+1,s)
def page(csrf):return (ROOT/'handover_r55i.html').read_text(encoding='utf-8').replace('__CSRF__',escape(csrf,quote=True)).encode()
def decorate(content):return content.replace(b'<div class="glass-bottom">','<section class="glass-panel" style="margin:16px 0"><h2>إدارة الموظفين والتسليم والاستلام</h2><p>سجل انتقال المسؤولية والجرد؛ لا يغير حسابات الدخول.</p><a class="glass-action" href="/handover55i">فتح مركز التسليم والاستلام ←</a></section><div class="glass-bottom">'.encode(),1)
