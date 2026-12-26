"""R50: explicit, expiring read-only supervision and scoped R24 service handling.
Synthetic pilot only; never grants portal login, historical personal documents or formal decisions.
"""
import json,hmac,re
from datetime import datetime,timezone,timedelta
from contextlib import closing
from scoped_archive_r49 import Archive, independent_super, unique, bounded
from scoped_tasks_r46 import ASSIGNMENTS, MAIN, NotFound, Forbidden, Conflict
from scoped_forms_r47 import token, now, norm, text
from madar_local import KEYS,dump,validate_store
# Verified subset of portals_r24.js; other services remain unavailable until policy is established.
CAT={(2,'academic'):('استفسار أكاديمي','BYC-A-014','M002',''),(2,'certificate'):('إفادة طلابية','BYC-A-014','M002','إفادة'),(2,'suspend'):('وقف قيد','BYC-A-014','M002','وقف قيد'),(2,'resume'):('إعادة قيد','BYC-A-014','M002','إعادة قيد'),(2,'withdraw'):('انسحاب','BYC-A-014','M002','انسحاب'),(3,'credentials'):('طلب تحديث الوثائق المهنية','BYC-A-044','M006','')}
STATES={'submitted','working','returned','answered','rejected','closed','cancelled'}
TRANS={('submitted','start'):('working','بدء المعالجة'),('submitted','return'):('returned','طلب استكمال'),('working','return'):('returned','طلب استكمال'),('submitted','answer'):('answered','رد الإدارة'),('working','answer'):('answered','رد الإدارة'),('submitted','reject'):('rejected','رفض'),('working','reject'):('rejected','رفض')}
def utc(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ',v):raise ValueError('Invalid UTC date')
    return datetime.fromisoformat(v[:-1]+'+00:00')
class People(Archive):
    def __init__(self,path,grants=None,delegations=None,clock=None):
        super().__init__(path,grants);self.clock=clock or (lambda:datetime.now(timezone.utc));self.delegations=[]
        if delegations is None:delegations=[]
        if not isinstance(delegations,list) or len(delegations)>500:raise ValueError('Invalid delegations')
        seen=set()
        for d in delegations:
            if not isinstance(d,dict) or set(d)!={'owner','delegate','person','starts','expires'}:raise ValueError('Invalid delegation')
            o,a,p=d['owner'],d['delegate'],d['person'];start,end=utc(d['starts']),utc(d['expires'])
            if not all(isinstance(x,str) for x in (o,a,p)) or p not in self.grants.get(o,()) or not independent_super(a,o) or not timedelta(0)<end-start<=timedelta(days=30) or (a,p) in seen:raise ValueError('Invalid delegation scope')
            seen.add((a,p));self.delegations.append((o,a,p,start,end))
    def _direct(self,c,a):
        # Same validation as R49, single consistent read transaction for people and service relationships.
        s=self._state(c);people=self._state(c,KEYS[6]);students=s.get('records',{}).get('M001',[]);out=[]
        for id in sorted(self.grants.get(a,())):
            if id.startswith('PLT-ST-'):
                r=unique(students,'academicId',id)
                if not r or not r.get('r8') or r.get('status')!='مسجل تجريبيًا' or not isinstance(r.get('fields'),dict):continue
                f=r['fields'];name=f.get('name');program=f.get('program')
                if bounded(name,180) and bounded(program,180):out.append({'id':id,'name':name,'kind':'student','context':program})
            else:
                from scoped_documents_r48 import UNITS
                r=unique(people,'id',id)
                if r and r.get('kind') in ('staff','doctor','lecturer') and bounded(r.get('name'),100) and r.get('unit') in UNITS:out.append({'id':id,'name':r['name'],'kind':r['kind'],'context':UNITS[r['unit']]['name']})
        return out
    def directory(self,a,query=''):
        self._scope(a)
        if not isinstance(query,str) or len(query)>200:raise ValueError('Invalid query')
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');out={r['id']:r|{'access':'direct'} for r in self._direct(c,a)};stamp=self.clock()
            for owner,delegate,p,start,end in self.delegations:
                if delegate!=a or not start<=stamp<end or p in out:continue
                row=next((r for r in self._direct(c,owner) if r['id']==p),None)
                if row:out[p]=row|{'access':'delegated','expires':end.isoformat()}
            q=norm(query);return {'records':[r for r in out.values() if not q or q in norm(' '.join(r[k] for k in ('id','name','context')))],'pilot':True}
    def person_detail(self,a,id):
        row=next((r for r in self.directory(a)['records'] if r['id']==id),None)
        if not row:raise NotFound()
        return row|{'documents_available':False}
    def _services(self,c,a):
        s=self._state(c);rows=s.get('r24Portal',{}).get('requests',[])
        if not isinstance(rows,list):raise ValueError('Invalid service store')
        people={r['id']:r for r in self._direct(c,a)};allowed=[]
        for r in rows:
            try:
                if r['assignee']!=a or not bounded(r['id'],256) or unique(rows,'id',r['id']) is not r or type(r['portal']) is not int or r['status'] not in STATES:continue
                p=people.get(r['subject']);cat=CAT.get((r['portal'],r['kind']))
                if not p or not cat or (r['title'],r['assignee'],r['module'],r['canonical'])!=cat or (r['portal']==2 and p['kind']!='student') or (r['portal']==3 and p['kind'] not in ('doctor','lecturer')):continue
                if r.get('service') or not bounded(r['detail'],2000) or not bounded(r['created'],100) or not bounded(r['updated'],100) or not isinstance(r['events'],list) or not 1<=len(r['events'])<=1000:continue
                owner=f"P{r['portal']}:{r['subject']}";state=None
                for e in r['events']:
                    if not isinstance(e,dict) or not isinstance(e.get('text'),str) or len(e['text'])>2000 or not bounded(e.get('time'),100):raise ValueError()
                    actor,op=e['actor'],e['action']
                    if state is None and actor==owner and op=='تقديم' and e['text']==r['detail']:state='submitted'
                    elif actor==a and any(k[0]==state and v[1]==op for k,v in TRANS.items()):
                        state=next(v[0] for k,v in TRANS.items() if k[0]==state and v[1]==op)
                        if state=='answered' and r['canonical']:raise ValueError()
                    elif actor==owner and op=='استكمال' and state=='returned':state='submitted'
                    elif actor==owner and op=='إلغاء' and state in ('submitted','returned'):state='cancelled'
                    elif actor==owner and op=='إغلاق' and state=='answered':state='closed'
                    elif actor==owner and op=='اطلاع' and state in ('returned','answered','rejected'):pass
                    else:raise ValueError()
                if state!=r['status']:continue
                allowed.append((r,p))
            except (KeyError,TypeError,ValueError,AttributeError):continue
        return s,allowed
    def _project_service(self,a,r,p,detail=False):
        out={k:r[k] for k in ('id','title','status','created','updated','canonical')};out['person']=p['name'];out['subject']=p['id']
        if detail:
            out['detail']=r['detail'];out['events']=[{k:e[k] for k in ('action','text','time')} for e in r['events']];out['etag']=token(r);out['actions']=[op for state,op in TRANS if state==r['status'] and (op!='answer' or not r['canonical']) and self.writable(a) and len(r['events'])<1000]
        return out
    def services(self,a):
        self._scope(a)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');_,rows=self._services(c,a);return {'records':[self._project_service(a,r,p) for r,p in rows],'pilot':True}
    def service_detail(self,a,id):
        self._scope(a)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');_,rows=self._services(c,a);pair=next(((r,p) for r,p in rows if r['id']==id),None)
            if not pair:raise NotFound()
            return self._project_service(a,*pair,True)
    def service_action(self,a,b):
        self._scope(a)
        if not self.writable(a):raise Forbidden()
        if not isinstance(b,dict) or set(b)!={'id','etag','action','note'}:raise ValueError('Invalid fields')
        id=text(b['id'],256);op=b['action'];etag=b['etag'];note=b['note']
        if not isinstance(op,str) or op not in ('start','return','answer','reject') or not isinstance(etag,str) or not re.fullmatch(r'[0-9a-f]{64}',etag):raise ValueError('Invalid action')
        note=text(note,2000) if op!='start' else ''
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');s,rows=self._services(c,a);pair=next(((r,p) for r,p in rows if r['id']==id),None)
            if not pair:raise NotFound()
            r,p=pair
            if not hmac.compare_digest(token(r),etag):raise Conflict()
            if op not in self._project_service(a,r,p,True)['actions']:raise Forbidden()
            state,action=TRANS[r['status'],op];stamp=now();r['status']=state;r['updated']=stamp
            if op!='start':r['readAt']=''
            r['events'].append({'action':action,'actor':a,'text':note,'time':stamp})
            event={'id':id,'k':r['module'],'action':'خدمة ذاتية · '+action,'time':stamp,'actor':a};s.setdefault('audit',[]).insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');return self._project_service(a,r,p,True)
