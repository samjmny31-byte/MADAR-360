"""R47 pilot: R10 records, server-side route checks, synthetic subjects only."""
import hashlib, hmac, json, math, re, unicodedata
from datetime import datetime, timezone, date
from scoped_tasks_r46 import Tasks, ASSIGNMENTS, MAIN, ROOT, NotFound, Forbidden, Conflict
from madar_local import dump, validate_store
POLICY=json.loads((ROOT/'FORM_POLICY_R47.json').read_text(encoding='utf-8'))
FORMS={f['code']:f for f in json.loads((ROOT/'SOURCE_DATA_R10.json').read_text(encoding='utf-8'))['forms']}
assert len(FORMS)==361 and set(FORMS)==set(POLICY['routes'])
SUBJECTS={'SIM-PERSON-001':'شخص اصطناعي 01','DEMO-STUDENT':'طالب تجريبي','DEMO-STAFF':'موظف تجريبي','DEMO-LECTURER':'محاضر تجريبي'}
ARCHIVE='BYC-A-011'
ACTIVE={'draft','review','returned'}
STATES=ACTIVE|{'approved','rejected','archived'}
def norm(s):return ' '.join(re.sub('[\u064b-\u065f\u0670\u0640]','',unicodedata.normalize('NFKC',s)).translate(str.maketrans('أإآ','ااا')).lower().split())
def token(r):return hashlib.sha256(dump(r).encode()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
def text(v,n):
    if not isinstance(v,str) or not 0<len(v.strip())<=n:raise ValueError('Invalid text')
    return v.strip()
def valid_date(s):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s):raise ValueError('Invalid date')
    date.fromisoformat(s)
def allowed_route(code,a,b):
    rt=POLICY['routes'].get(code)
    if not rt or a not in rt['authors'] or b not in rt['reviewers']:return False
    ids=[a,b]+([rt['extra']] if rt['extra'] else [])
    return all(x in ASSIGNMENTS and Tasks.writable(x) and ASSIGNMENTS[x].get('person') for x in ids) and len({ASSIGNMENTS[x]['person'] for x in ids})==len(ids)
def values(code,v):
    if not isinstance(v,dict) or code not in FORMS:raise ValueError('Invalid form')
    fields=POLICY['schemas'][FORMS[code]['group']]; keys={'subject','title','details','due'}|{f[0] for f in fields}
    if set(v)!=keys or v['subject'] not in SUBJECTS:raise ValueError('Synthetic subjects only; invalid fields')
    out={k:text(v[k],200 if k=='title' else 4000) for k in keys};valid_date(out['due'])
    for k,_,*kind in fields:
        if kind==['date']:valid_date(out[k])
        if kind==['number']:
            if not re.fullmatch(r'\d+(?:\.\d+)?',out[k]) or not math.isfinite(float(out[k])):raise ValueError('Invalid number')
    return out
class Forms(Tasks):
    @staticmethod
    def load_forms(c):
        s=json.loads(c.execute('SELECT value FROM stores WHERE key=?',(MAIN,)).fetchone()[0]); block=s.setdefault('r10',{'forms':[],'seq':{},'registration':{}})
        rows=block['forms'];seq=block['seq'];
        if not isinstance(rows,list) or not isinstance(seq,dict):raise ValueError('Invalid store')
        return s,rows,seq
    @staticmethod
    def valid(r):
        try:
            if not isinstance(r,dict) or not isinstance(r['id'],str) or r['status'] not in STATES or not allowed_route(r['code'],r['author'],r['initialReviewer']):return False
            events=r['events']
            if not isinstance(events,list) or not events:return False
            if any(not isinstance(e,dict) or e.get('action') not in ('create','edit','submit','approve','return','reject','archive') or e.get('actor') not in ASSIGNMENTS or not isinstance(e.get('time'),str) or not isinstance(e.get('reason',''),str) or len(e.get('reason',''))>2000 for e in events):return False
            values(r['code'],r['values']);rt=POLICY['routes'][r['code']]
            if type(r['stage']) is not int or not ((r['stage']==0 and r['reviewer']==r['initialReviewer']) or (r['stage']==1 and rt['extra'] and r['reviewer']==rt['extra'])):return False
            # Only the current submission cycle is authoritative; historic events never grant read access.
            last=events[-1];status=r['status'];stage=r['stage'];author=r['author'];reviewer=r['reviewer'];initial=r['initialReviewer']
            if status=='draft':return stage==0 and last['action'] in ('create','edit') and last['actor']==author
            tail=[('submit',author)]
            if stage==1:tail.append(('approve',initial))
            if status in ('approved','archived'):
                if rt['extra'] and stage!=1:return False
                tail.append(('approve',reviewer))
                if status=='archived':tail.append(('archive',ARCHIVE))
            elif status in ('returned','rejected'):tail.append(('return' if status=='returned' else 'reject',reviewer))
            return len(events)>=len(tail) and all(e['action']==action and e['actor']==actor and (action not in ('approve','return','reject') or bool(e.get('reason','').strip())) for e,(action,actor) in zip(events[-len(tail):],tail))
        except (ValueError,TypeError,KeyError,OverflowError):return False
    @classmethod
    def safe_rows(cls,rows):
        counts={}
        for r in rows:
            if isinstance(r,dict) and isinstance(r.get('id'),str):counts[r['id']]=counts.get(r['id'],0)+1
        return [r for r in rows if cls.valid(r) and counts[r['id']]==1]
    @staticmethod
    def archive_ok(a,r):return a==ARCHIVE and ASSIGNMENTS[a]['person']!=ASSIGNMENTS[r['author']]['person'] and r['status']=='approved'
    @classmethod
    def visible(cls,a,r):return a==r['author'] or r['status']=='review' and a==r['reviewer'] or cls.archive_ok(a,r)
    @classmethod
    def actions(cls,a,r):
        if not Tasks.writable(a):return []
        if a==r['author'] and r['status'] in ('draft','returned'):return ['edit','submit']
        if a==r['reviewer'] and r['status']=='review':return ['approve','return','reject']
        if cls.archive_ok(a,r):return ['archive']
        return []
    @classmethod
    def project(cls,a,r):
        return {k:r[k] for k in ('id','code','author','reviewer','initialReviewer','stage','status','values')}|{'name':FORMS[r['code']]['name'],'fields':POLICY['schemas'][FORMS[r['code']]['group']],'etag':token(r),'actions':cls.actions(a,r),'events':[{k:e.get(k,'') for k in ('action','actor','time','reason')} for e in r['events'] if isinstance(e,dict)]}
    def catalog(self,a):
        self._scope(a);return [{'code':code,'name':f['name'],'group':f['group'],'fields':POLICY['schemas'][f['group']],'reviewers':[{'id':b,'title':ASSIGNMENTS[b]['title']} for b in POLICY['routes'][code]['reviewers'] if allowed_route(code,a,b)]} for code,f in FORMS.items() if any(allowed_route(code,a,b) for b in POLICY['routes'][code]['reviewers'])]
    def list_forms(self,a):
        self._scope(a)
        with self.store.connect() as c:
            c.execute('BEGIN');_,rows,_=self.load_forms(c);return {'assignment':a,'title':ASSIGNMENTS[a]['title'],'subjects':SUBJECTS,'forms':[self.project(a,r) for r in self.safe_rows(rows) if self.visible(a,r)],'catalog':self.catalog(a)}
    def get_form(self,a,id):
        self._scope(a)
        with self.store.connect() as c:
            c.execute('BEGIN');_,rows,_=self.load_forms(c);return self.project(a,self.find(a,rows,id))
    @classmethod
    def find(cls,a,rows,id):
        r=next((r for r in cls.safe_rows(rows) if r['id']==id and cls.visible(a,r)),None)
        if r is None:raise NotFound()
        return r
    @staticmethod
    def duplicate(rows,r):
        return any(isinstance(x,dict) and x.get('id')!=r['id'] and x.get('status') in ACTIVE and x.get('code')==r['code'] and x.get('author')==r['author'] and isinstance(x.get('values'),dict) and x['values'].get('subject')==r['values']['subject'] and isinstance(x['values'].get('title'),str) and norm(x['values']['title'])==norm(r['values']['title']) for x in rows)
    def mutate(self,a,body):
        self._scope(a)
        if not self.writable(a):raise Forbidden()
        if not isinstance(body,dict):raise ValueError('Invalid body')
        action=body.get('action');create=action=='create';edit=action=='edit'
        keys={'action','code','reviewer','values'} if create else {'action','id','etag','reviewer','values'} if edit else {'action','id','etag','reason'}
        if set(body)!=keys or action not in ('create','edit','submit','approve','return','reject','archive'):raise ValueError('Invalid action')
        with self.store.connect() as c:
            c.execute('BEGIN IMMEDIATE');s,rows,seq=self.load_forms(c)
            if create:
                code=body['code'];reviewer=body['reviewer']
                if not isinstance(code,str) or not isinstance(reviewer,str) or not allowed_route(code,a,reviewer):raise Forbidden()
                v=values(code,body['values']);key=FORMS[code]['group']+'-'+str(datetime.now(timezone.utc).year);n=seq.get(key,0)
                if type(n) is not int or n<0:raise ValueError('Invalid sequence')
                n+=1;id=f'BYC-FRM-{key}-{n:04d}'
                if any(isinstance(x,dict) and x.get('id')==id for x in rows):raise Conflict()
                r={'id':id,'code':code,'author':a,'reviewer':reviewer,'initialReviewer':reviewer,'stage':0,'status':'draft','values':v,'events':[]}
                seq[key]=n;rows.append(r);reason=''
            else:
                id=text(body['id'],256);r=self.find(a,rows,id)
                if not isinstance(body['etag'],str) or not hmac.compare_digest(token(r),body['etag']):raise Conflict()
                if action not in self.actions(a,r):raise Forbidden()
                reason='' if edit else text(body['reason'],2000) if action in ('approve','return','reject') else body['reason']
                if not isinstance(reason,str) or len(reason)>2000:raise ValueError('Invalid reason')
                if edit:
                    reviewer=body['reviewer']
                    if not isinstance(reviewer,str) or not allowed_route(r['code'],a,reviewer):raise Forbidden()
                    r.update(values=values(r['code'],body['values']),reviewer=reviewer,initialReviewer=reviewer,stage=0,status='draft')
                elif action=='submit':r.update(status='review',reviewer=r['initialReviewer'],stage=0)
                elif action=='approve' and r['stage']==0 and POLICY['routes'][r['code']]['extra']:r.update(stage=1,reviewer=POLICY['routes'][r['code']]['extra'])
                else:r['status']={'approve':'approved','return':'returned','reject':'rejected','archive':'archived'}[action]
            if action in ('create','edit','submit') and self.duplicate(rows,r):raise Conflict()
            stamp=now();r['events'].append({'action':action,'actor':a,'time':stamp,'reason':reason})
            if not self.valid(r):raise ValueError('Invalid workflow state')
            event={'id':r['id'],'k':'R47','action':'form.'+action,'actor':a,'time':stamp};s.setdefault('audit',[]).insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return {'id':r['id'],'status':r['status'],'stage':r['stage']}
