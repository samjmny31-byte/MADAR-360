"""R49 read-only pilot: canonical archived revisions and explicitly granted synthetic identities.
No production person authorization, no implicit supervisory grants, no profile file access.
"""
import base64, hashlib, re, json
from scoped_documents_r48 import Documents, UNITS, SIGNS, file_name
from scoped_forms_r47 import norm, valid_date
from scoped_tasks_r46 import ASSIGNMENTS, MAIN, NotFound, Forbidden
from madar_local import KEYS, validate_inline_attachments

CATEGORIES={'administrative','academic','financial','contracts','correspondence','knowledge'}
PILOT_ID=re.compile(r'(?:PLT-ST-|SIM-P7-)[A-Za-z0-9-]{1,100}\Z')

def unique(rows,key,value):
    if not isinstance(rows,list):raise ValueError('Invalid store')
    found=[r for r in rows if isinstance(r,dict) and r.get(key)==value]
    return found[0] if len(found)==1 else None

def bounded(v,n):return isinstance(v,str) and bool(v.strip()) and len(v)<=n

def independent_super(a,b):
    if a not in ASSIGNMENTS or b not in ASSIGNMENTS or a==b:return False
    x,y=ASSIGNMENTS[a],ASSIGNMENTS[b]
    if not Documents.writable(a) or x['person']==y['person']:return False
    p=UNITS.get(y['unit'],{}).get('parent');seen=set()
    while p and p not in seen:
        if p==x['unit']:return True
        seen.add(p);p=UNITS.get(p,{}).get('parent')
    return False

class Archive(Documents):
    def __init__(self,path,grants=None):
        super().__init__(path)
        grants={} if grants is None else grants
        if not isinstance(grants,dict):raise ValueError('Invalid pilot grants')
        self.grants={}
        for a,ids in grants.items():
            if a not in ASSIGNMENTS or not self.writable(a) or not isinstance(ids,list) or len(ids)>500 or any(not isinstance(i,str) or not PILOT_ID.fullmatch(i) for i in ids) or len(set(ids))!=len(ids):raise ValueError('Invalid pilot grant')
            # Only two directly relevant units; explicit grants never authorize other stores.
            unit=ASSIGNMENTS[a]['unit']
            if any((i.startswith('PLT-ST-') and unit!='STU-AFFAIRS') or (i.startswith('SIM-P7-') and unit!='HR') for i in ids):raise ValueError('Grant outside pilot unit')
            self.grants[a]=frozenset(ids)
    @staticmethod
    def _state(c,key=MAIN):
        return json.loads(c.execute('SELECT value FROM stores WHERE key=?',(key,)).fetchone()[0])
    def _archives(self,s,a):
        rows=s.get('r27Office',{}).get('register',[]);docs=s.get('r16Work',{}).get('docs',[])
        if not isinstance(rows,list) or not isinstance(docs,list):raise ValueError('Invalid archive store')
        for r in rows:
            try:
                if r['owner']!=a or not bounded(r['id'],256) or unique(rows,'id',r['id']) is not r or r['status'] not in ('active','review') or r['level'] not in ('owner','department') or r['category'] not in CATEGORIES or r['direction'] not in ('internal','incoming','outgoing'):continue
                if not all(bounded(r[k],n) for k,n in [('title',180),('ref',100),('tags',200),('doc',256)]):continue
                valid_date(r['retention']);d=unique(docs,'id',r['doc'])
                if not d or d['owner']!=a or d['unit']!=ASSIGNMENTS[a]['unit'] or d['status']!='archived' or type(r['version']) is not int or not isinstance(d['versions'],list) or r['version']!=len(d['versions']) or r['version']<1:continue
                review=d['review'];v=d['versions'][r['version']-1]
                if type(review['version']) is not int or review['version']!=r['version'] or not independent_super(review['by'],a) or v['actor']!=a or v['title']!=r['title'] or d['title']!=r['title'] or not bounded(v['body'],30000):continue
                if sum(isinstance(x,dict) and x.get('doc')==r['doc'] and x.get('version')==r['version'] for x in rows)!=1:continue
                yield r,v
            except (KeyError,TypeError,ValueError,IndexError,AttributeError):continue
    def _files(self,s,r):
        # Historical blobs lack authenticated digests. Validate their structure, not provenance.
        validate_inline_attachments(s)
        for f in s.get('r28Files',{}).get('files',[]):
            if f['kind']=='archive' and f['ref']==r['id'] and f.get('owner')==r['owner'] and f['status']=='accepted':
                review=f.get('review',{})
                if isinstance(review,dict) and independent_super(review.get('actor'),r['owner']):
                    try: file_name(f['name'])
                    except ValueError:continue
                    yield f
    @staticmethod
    def _summary(r):return {k:r[k] for k in ('id','title','category','direction','ref','retention','status','version')}
    def archives(self,a,query=''):
        self._scope(a)
        if not isinstance(query,str) or len(query)>200:raise ValueError('Invalid search')
        q=norm(query)
        with self.store.connect() as c:
            c.execute('BEGIN');s=self._state(c)
            return {'records':[self._summary(r) for r,v in self._archives(s,a) if not q or q in norm(' '.join((r['title'],r['ref'],r['tags'],v['body'])))], 'scope':'owner-only','pilot':True}
    def archive_detail(self,a,id):
        self._scope(a)
        with self.store.connect() as c:
            c.execute('BEGIN');s=self._state(c);pair=next(((r,v) for r,v in self._archives(s,a) if r['id']==id),None)
            if not pair:raise NotFound()
            r,v=pair
            return self._summary(r)|{'body':v['body'],'attachments':[{k:f[k] for k in ('id','name','size')} for f in self._files(s,r)]}
    def archive_download(self,a,id,key):
        self._scope(a)
        with self.store.connect() as c:
            c.execute('BEGIN');s=self._state(c);pair=next(((r,v) for r,v in self._archives(s,a) if r['id']==id),None)
            if not pair:raise NotFound()
            f=next((f for f in self._files(s,pair[0]) if f['id']==key),None)
            if not f:raise NotFound()
            return file_name(f['name']),base64.b64decode(f['data'],validate=True)
    def people(self,a):
        self._scope(a);out=[]
        with self.store.connect() as c:
            c.execute('BEGIN');s=self._state(c);people=self._state(c,KEYS[6]);students=s.get('records',{}).get('M001',[])
            for id in sorted(self.grants.get(a,())):
                if id.startswith('PLT-ST-'):
                    r=unique(students,'academicId',id)
                    if not r or not r.get('r8') or r.get('status')!='مسجل تجريبيًا' or not isinstance(r.get('fields'),dict):continue
                    f=r['fields'];name=f.get('name');program=f.get('program')
                    if not bounded(name,180) or not bounded(program,180):continue
                    out.append({'id':id,'name':name,'kind':'student','context':program})
                else:
                    r=unique(people,'id',id)
                    if not r or r.get('kind') not in ('staff','doctor','lecturer') or not bounded(r.get('name'),100) or r.get('unit') not in UNITS:continue
                    out.append({'id':id,'name':r['name'],'kind':r['kind'],'context':UNITS[r['unit']]['name']})
        return {'records':out,'pilot':True,'scope':'explicit-grant'}
