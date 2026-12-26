"""R56T: ordered command palette; presentation only, never authorizes access."""
import json
from contextlib import closing
from html import escape
from scoped_tasks_r46 import ASSIGNMENTS, Forbidden, Conflict
import layout_r55g as layout

MAX=12

def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS studio_r56t (assignment TEXT PRIMARY KEY, revision INTEGER NOT NULL, commands TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS studio_history_r56t (assignment TEXT NOT NULL, revision INTEGER NOT NULL, actor TEXT NOT NULL, commands TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(assignment,revision))')
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS studio_history_r56t_{op.lower()} BEFORE {op} ON studio_history_r56t BEGIN SELECT RAISE(ABORT,'Append-only studio history'); END")

def available(service,a,hidden):
    # Scope is inherited from the real navigation catalog. No new routes/URLs.
    opts=layout.catalog(service,a)
    # Existing operator-only endpoints; keep the inherited layout key for the workdesk.
    opts=[dict(x,path='/workdesk55j') if x['key']=='/dashboard#workdesk' else x for x in opts]
    opts.extend({'key':p,'path':p,'label':n} for p,n in (('/dashboard','الرئيسية'),('/profile','ملفي الوظيفي'),('/library55j','مستكشف الملفات والنماذج'),('/workflow55h','التكليف المؤسسي')))
    return [x for x in opts if x['key'] not in hidden and x['key'].split('#')[0] not in hidden]

def read(c,a):
    r=c.execute('SELECT revision,commands FROM studio_r56t WHERE assignment=?',(a,)).fetchone()
    return {'revision':r[0],'commands':json.loads(r[1])} if r else {'revision':0,'commands':[]}

def admin_data(auth,service,s,grants):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN')
        rows=[]
        for a,x in ASSIGNMENTS.items():
            state=read(c,a); opts=available(service,a,layout._read(c,a)['hidden'])
            rows.append({'id':a,'title':x['title'],'person':next((p.get('name',p.get('fullName','')) for p in layout.PEOPLE if p['id']==x['person']),x['person']),'options':opts,'state':state,'history':[dict(zip(('revision','actor','at'),r)) for r in c.execute('SELECT revision,actor,at FROM studio_history_r56t WHERE assignment=? ORDER BY revision DESC LIMIT 10',(a,))]})
        return {'assignments':rows,'csrf':s['csrf'],'limit':MAX}

def change(auth,service,s,grants,b):
    if not layout.admin_allowed(s,grants):raise Forbidden()
    if not isinstance(b,dict) or set(b)!={'assignment','revision','commands'}:raise ValueError('Invalid request')
    a,rev,commands=b['assignment'],b['revision'],b['commands']
    if not isinstance(a,str) or a not in ASSIGNMENTS or type(rev)!=int or rev<0 or not isinstance(commands,list) or len(commands)>MAX or any(not isinstance(k,str) for k in commands) or len(set(commands))!=len(commands):raise ValueError('Invalid command selection')
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        old=read(c,a)
        if old['revision']!=rev:raise Conflict()
        if not set(commands)<={x['key'] for x in available(service,a,layout._read(c,a)['hidden'])}:raise Forbidden()
        if old['commands']==commands:return old
        raw=json.dumps(commands,ensure_ascii=False)
        c.execute('INSERT INTO studio_r56t VALUES(?,?,?) ON CONFLICT(assignment) DO UPDATE SET revision=excluded.revision,commands=excluded.commands',(a,rev+1,raw))
        c.execute('INSERT INTO studio_history_r56t(assignment,revision,actor,commands) VALUES(?,?,?,?)',(a,rev+1,s['user'],raw))
        auth.event(c,s['user'],'studio.commands','ok',json.dumps({'assignment':a,'revision':rev+1,'before':old['commands'],'after':commands},ensure_ascii=False))
        return {'revision':rev+1,'commands':commands}

def projection(auth,service,s):
    a=s['assignment']
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN');state=read(c,a);opts=available(service,a,layout._read(c,a)['hidden']);by={x['key']:x for x in opts}
        return {'commands':[by[k] for k in state['commands'] if k in by],'options':opts,'revision':state['revision']}

def decorate(content,auth,service,s,grants):
    content=layout.decorate(content,auth,service,s,grants)
    if s['role']!='operator':return content
    raw=content.decode();payload=escape(json.dumps(projection(auth,service,s),ensure_ascii=False),quote=True)
    raw=raw.replace('</head>','<link rel="stylesheet" href="/studio56t.css"><script defer src="/studio56t.js"></script></head>',1)
    return raw.replace('</body>',f'<div id="studio-palette" data-palette="{payload}"></div></body>',1).encode()

def page():
    return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | مركز المطور</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/studio56t.css"><script defer src="/studio56t.js"></script></head><body><main><header><div><small>MADAR 360 · DEVELOPER STUDIO · R56T</small><h1>محرر الوصول السريع</h1><p>رتب أوامر كل تكليف دون تغيير صلاحياته أو سجلاته.</p></div><a href="/layout55g">إدارة الواجهات</a></header><div id="studio-editor"></div></main></body></html>'''.encode()
