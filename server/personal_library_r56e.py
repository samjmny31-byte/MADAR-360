"""Account-specific virtual collections; original records and ACL are unchanged."""
import json,re
from contextlib import closing
from html import escape
from scoped_tasks_r46 import Forbidden,Conflict
import library_r55j as legacy

LIMIT=12
MAX_ITEMS=100

def initialize(auth):
    with closing(auth.connect()) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS personal_library_r56e (account TEXT NOT NULL, assignment TEXT NOT NULL, revision INTEGER NOT NULL, collections TEXT NOT NULL, PRIMARY KEY(account,assignment))')

def key(x):return x['kind']+':'+str(x['id'])
def allowed(data):
    keys=[key(x) for x in data['items']]; counts={}
    for k in keys:counts[k]=counts.get(k,0)+1
    return {k for k,n in counts.items() if n==1}

def identity(auth,s):
    if s['role']!='operator' or auth.role(s['user'])!='operator' or auth.binding(s['user'])!=s['assignment']:raise Forbidden()
    return s['user'],s['assignment']

def _read(c,who,valid):
    row=c.execute('SELECT revision,collections FROM personal_library_r56e WHERE account=? AND assignment=?',who).fetchone()
    if not row:return {'revision':0,'collections':[{'id':'favorites','name':'المفضلة','items':[]}]}
    return {'revision':row[0],'collections':[dict(x,items=[k for k in x['items'] if k in valid]) for x in json.loads(row[1])]}

def read(auth,tasks,s,data=None):
    who=identity(auth,s); data=legacy.library(tasks,who[1]) if data is None else data
    with closing(auth.connect()) as c:return _read(c,who,allowed(data))

def change(auth,tasks,s,b):
    who=identity(auth,s);valid=allowed(legacy.library(tasks,who[1]))
    if not isinstance(b,dict) or set(b)!={'revision','collections'} or type(b['revision']) is not int or not isinstance(b['collections'],list) or not 1<=len(b['collections'])<=LIMIT:raise ValueError('Invalid collections')
    ids=set();names=set();total=0; clean=[]
    for x in b['collections']:
        if not isinstance(x,dict) or set(x)!={'id','name','items'}:raise ValueError('Invalid collection')
        i,n,refs=x['id'],x['name'],x['items']
        if not isinstance(i,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',i) or i in ids:raise ValueError('Invalid collection id')
        if not isinstance(n,str) or not 1<=len(n.strip())<=60 or any(ord(ch)<32 for ch in n) or n.strip().casefold() in names:raise ValueError('Invalid collection name')
        if not isinstance(refs,list) or any(not isinstance(k,str) for k in refs) or len(set(refs))!=len(refs):raise ValueError('Invalid references')
        if not set(refs)<=valid:raise Forbidden()
        ids.add(i);names.add(n.strip().casefold());total+=len(refs);clean.append({'id':i,'name':n.strip(),'items':refs})
    if 'favorites' not in ids or total>MAX_ITEMS:raise ValueError('Invalid collection limits')
    with closing(auth.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE');old=_read(c,who,valid)
        if old['revision']!=b['revision']:raise Conflict()
        if old['collections']==clean:return old
        rev=old['revision']+1
        c.execute('INSERT INTO personal_library_r56e VALUES(?,?,?,?) ON CONFLICT(account,assignment) DO UPDATE SET revision=excluded.revision,collections=excluded.collections',(*who,rev,json.dumps(clean,ensure_ascii=False)))
        auth.event(c,who[0],'personal_library.change','ok',f'{who[1]} revision {rev}; {len(clean)} collections; {total} references')
        return {'revision':rev,'collections':clean}

def decorate(content,auth,tasks,s):
    state=read(auth,tasks,s); raw=content.decode()
    # Attach only to the actual library page, not unrelated dashboards.
    marker='<section id="j-library"'
    if marker not in raw:return content
    payload=escape(json.dumps(state,ensure_ascii=False),quote=True)
    return raw.replace(marker,marker+f' data-personal="{payload}" data-personal-csrf="{escape(s["csrf"],quote=True)}"',1).encode()
