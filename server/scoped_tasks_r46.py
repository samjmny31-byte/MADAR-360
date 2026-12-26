"""Narrow record-level pilot for the existing R9/W16 task store. Fail closed.
No production ACL, no generic storage RPC, no unfiltered bootstrap.
"""
import json, hashlib, hmac, secrets, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from madar_local import Store, KEYS, dump, validate_store
from secure_review_r45_next import Auth, NAME, digest
ROOT=Path(__file__).resolve().parent
MAIN=KEYS[3]
ORG=json.loads((ROOT/'ORGANIZATION_R5.json').read_text(encoding='utf-8'))
ASSIGNMENTS={x['id']:x for x in ORG['assignments']}
assert len(ASSIGNMENTS)==45
class NotFound(Exception):pass
class Conflict(Exception):pass
class Forbidden(Exception):pass
class ScopedAuth(Auth):
    def __init__(self,path):
        super().__init__(path)
        with self.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS assignment_bindings (name TEXT PRIMARY KEY REFERENCES accounts(name), assignment TEXT NOT NULL UNIQUE)')
    def create_bound(self,name,password,assignment):
        if assignment not in ASSIGNMENTS or not NAME.fullmatch(name) or not 14<=len(password)<=256 or len(password.encode())>1024:
            raise ValueError('Invalid account or assignment')
        salt=secrets.token_bytes(16); verifier=digest(salt,password)
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('INSERT INTO accounts VALUES(?,?,?,?,1)',(name,'operator',salt,verifier))
            c.execute('INSERT INTO assignment_bindings VALUES(?,?)',(name,assignment))
            self.event(c,name,'account.bind','ok',assignment)
    def binding(self,name):
        with self.connect() as c:
            r=c.execute('SELECT b.assignment FROM assignment_bindings b JOIN accounts a ON a.name=b.name WHERE b.name=? AND a.active=1 AND a.role=\'operator\'',(name,)).fetchone()
        return r[0] if r and r[0] in ASSIGNMENTS else None
    def role(self,name):
        r=super().role(name)
        return r if r=='auditor' or r=='operator' and self.binding(name) else None
    def authenticate(self,name,password):
        r=super().authenticate(name,password)
        return r if r and self.role(name)==r else None

class Tasks:
    def __init__(self,path): self.store=Store(path)
    @staticmethod
    def _scope(a):
        if a not in ASSIGNMENTS:raise Forbidden()
        return ASSIGNMENTS[a]
    @staticmethod
    def writable(a):
        x=Tasks._scope(a);return x['unit']!='AUDIT' and x.get('mode')!='قراءة فقط'
    @staticmethod
    def _load(c):
        s=json.loads(c.execute('SELECT value FROM stores WHERE key=?',(MAIN,)).fetchone()[0])
        if not isinstance(s,dict): raise ValueError('Invalid store')
        rows=s.get('r9',{}).get('items',[]); progress=s.get('r16Work',{}).get('progress',{})
        if not isinstance(rows,list) or not isinstance(progress,dict):raise ValueError('Invalid task store')
        return s,rows,progress
    @staticmethod
    def _owned(rows,a):
        # Reject ambiguous IDs, including a collision in a foreign row.
        counts={}
        for r in rows:
            if isinstance(r,dict) and isinstance(r.get('id'),str):counts[r['id']]=counts.get(r['id'],0)+1
        return [r for r in rows if isinstance(r,dict) and r.get('type')=='task' and isinstance(r.get('id'),str) and counts[r['id']]==1 and isinstance(r.get('fields'),dict) and r['fields'].get('assignee')==a]
    @staticmethod
    def _meta(r,p):
        v=p.get(r['id'],{'status':'legacyClosed' if r.get('status')=='مغلق تجريبيًا' else 'open','percent':0,'updates':[]})
        if not isinstance(v,dict) or not isinstance(v.get('updates'),list) or type(v.get('percent')) is not int or not 0<=v['percent']<=100 or v.get('status') not in ('open','working','review','returned','done','legacyClosed'):raise ValueError('Invalid progress')
        return v
    @staticmethod
    def _project(r,p,a):
        v=Tasks._meta(r,p);f=r['fields'];token=hashlib.sha256(dump([r,v]).encode()).hexdigest()
        return {'id':r['id'],'title':str(r.get('title','')),'due':str(f.get('due','')),'priority':str(f.get('priority','')),'details':str(f.get('details','')),'status':v['status'],'percent':v['percent'],'etag':token,'editable':Tasks.writable(a) and r.get('status')=='مفتوح' and v['status'] in ('open','working','returned')}
    def listing(self,a):
        x=self._scope(a)
        with self.store.connect() as c:
            c.execute('BEGIN');_,rows,p=self._load(c)
            records=[self._project(r,p,a) for r in self._owned(rows,a)]
        records.sort(key=lambda r:(r['due'],r['id']))
        return {'assignment':a,'title':x['title'],'read_only':not self.writable(a),'tasks':records}
    def get(self,a,id):
        self._scope(a)
        with self.store.connect() as c:
            c.execute('BEGIN');_,rows,p=self._load(c)
            r=next((r for r in self._owned(rows,a) if r['id']==id),None)
            if r is None:raise NotFound()
            return self._project(r,p,a)
    def update(self,a,body):
        self._scope(a)
        if not self.writable(a):raise Forbidden()
        if not isinstance(body,dict) or set(body)!={'id','etag','percent','note'}:raise ValueError('Invalid fields')
        id,etag,n,note=(body[k] for k in ('id','etag','percent','note'))
        if not isinstance(id,str) or not 0<len(id)<=256 or not isinstance(etag,str) or len(etag)!=64 or type(n) is not int or not 0<=n<=99 or not isinstance(note,str) or not 0<len(note.strip())<=10000:raise ValueError('Invalid progress update')
        with self.store.connect() as c:
            c.execute('BEGIN IMMEDIATE');s,rows,p=self._load(c)
            r=next((r for r in self._owned(rows,a) if r['id']==id),None)
            if r is None:raise NotFound()
            old=self._project(r,p,a)
            if not hmac.compare_digest(old['etag'],etag):raise Conflict()
            if not old['editable']:raise Forbidden()
            now=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
            work=s.setdefault('r16Work',{'docs':[],'progress':{},'requests':[],'handoffs':[],'faculty':[],'notices':[],'events':[],'reviews':[],'duty':[]})
            p=work.setdefault('progress',{});v=p.setdefault(id,{'status':'open','percent':0,'updates':[]})
            v['status']='working';v['percent']=n;v['updates'].append({'actor':a,'at':now,'note':note.strip(),'percent':n})
            msg='R46: تحديث تقدم المهمة عبر الحساب المقيد'
            work.setdefault('events',[]).insert(0,{'actor':a,'op':'update','ref':id,'msg':msg,'at':now})
            s.setdefault('audit',[]).insert(0,{'id':id,'k':'R16','action':msg,'time':now})
            s.setdefault('r8',{}).setdefault('events',[]).insert(0,{'id':id,'k':'R16','action':msg,'time':now})
            validate_store(MAIN,s)
            c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return self._project(r,p,a)
