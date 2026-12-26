"""Scoped synthetic office workflow on R16 and R27. No general historical writes."""
import re, secrets, hmac
from contextlib import closing
from datetime import date
from connected_portals_r53c import ConnectedCampus
from scoped_archive_r49 import independent_super, unique, CATEGORIES
from scoped_tasks_r46 import ASSIGNMENTS, MAIN, Forbidden, NotFound, Conflict
from scoped_forms_r47 import text, token, now, valid_date, norm
from madar_local import validate_store, dump

# Explicit pilot pair; no implicit rights across departments or supervisory tree.
OWNER='BYC-A-031'; REVIEWER='BYC-A-026'
assert independent_super(REVIEWER,OWNER)
KINDS={'report','letter','minutes','table','procedure','note','presentation'}
ID=re.compile(r'PLT-DOC53D-[0-9a-f]{32}\Z')
class OfficeCampus(ConnectedCampus):
    def _office_scope(self,a):
        self._scope(a)
        if a not in (OWNER,REVIEWER) or not self.writable(a):raise Forbidden()
    @staticmethod
    def _office(s):
        w=s.setdefault('r16Work',{'docs':[],'progress':{},'requests':[],'handoffs':[],'faculty':[],'notices':[],'events':[],'reviews':[],'duty':[]})
        docs=w.setdefault('docs',[]);seen=w.setdefault('r53dReadReceipts',{})
        if not isinstance(docs,list) or not isinstance(seen,dict):raise ValueError('Invalid office store')
        return w,docs,seen
    @staticmethod
    def _valid(d):
        try:
            if not ID.fullmatch(d['id']) or d['owner']!=OWNER or d['unit']!=ASSIGNMENTS[OWNER]['unit'] or d['reviewer53d']!=REVIEWER or d['status'] not in ('draft','review','returned','archived') or d['kind'] not in KINDS:return False
            vs=d['versions']
            if not isinstance(vs,list) or not 1<=len(vs)<=100:return False
            for v in vs:
                if v['actor']!=OWNER or v['kind'] not in KINDS or v['task']!='':return False
                OfficeCampus._content(v['kind'],v['title'],v['body'])
            if any(d[k]!=vs[-1][k] for k in ('title','kind','task')):return False
            if d['status'] in ('returned','archived'):
                r=d['review']
                if r['by']!=REVIEWER or type(r['version']) is not int or r['version']!=len(vs) or not r['note']:return False
            return True
        except (KeyError,TypeError,ValueError,AttributeError):return False
    @staticmethod
    def _content(kind,title,body):
        if kind not in KINDS:raise ValueError('Invalid kind')
        title=text(title,180)
        if not isinstance(body,str) or not body.strip() or len(body)>30000 or '\x00' in body:raise ValueError('Invalid content')
        if kind=='table':
            rows=[l.split('\t') for l in body.splitlines()]
            if not 1<=len(rows)<=200 or not 2<=len(rows[0])<=20 or any(len(r)!=len(rows[0]) for r in rows):raise ValueError('Invalid table')
        return title,body
    @classmethod
    def _visible(cls,docs,a):
        return [d for d in docs if isinstance(d,dict) and cls._valid(d) and unique(docs,'id',d['id']) is d and (a==OWNER or a==REVIEWER and d['status']=='review')]
    @staticmethod
    def _actions(a,d,registered):
        if a==OWNER:
            if d['status'] in ('draft','returned'):return ['edit','submit']
            if d['status']=='archived' and not registered:return ['index']
        if a==REVIEWER and d['status']=='review':return ['approve','return']
        return []
    @staticmethod
    def _register(s):
        r=s.setdefault('r27Office',{'register':[],'surveys':[],'responses':[],'events':[]}).setdefault('register',[])
        if not isinstance(r,list):raise ValueError('Invalid archive register')
        return r
    @classmethod
    def _projection(cls,s,a):
        w,docs,seen=cls._office(s);reg=cls._register(s);records=[];notices=[]
        for d in cls._visible(docs,a):
            linked=[r for r in reg if isinstance(r,dict) and r.get('doc')==d['id']]
            actions=cls._actions(a,d,bool(linked));etag=token(d)
            # Current events only; receipt is persisted without duplicating document content.
            if (a==REVIEWER and d['status']=='review') or (a==OWNER and d['status'] in ('returned','archived')):
                nid=token({'id':d['id'],'state':d['status'],'etag':etag})
                notices.append({'id':nid,'document':d['id'],'title':d['title'],'status':d['status'],'read':nid in seen.get(a,[])})
            records.append({k:d[k] for k in ('id','title','kind','status','versions','owner')}|{'review':d.get('review'),'etag':etag,'actions':actions,'indexed':bool(linked)})
        return {'records':records,'notices':notices,'unread':sum(not n['read'] for n in notices),'canCreate':a==OWNER,'pilot':True}
    def office(self,a):
        self._office_scope(a)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');return self._projection(self._state(c),a)
    def office_action(self,a,b):
        self._office_scope(a)
        if not isinstance(b,dict):raise ValueError('Invalid body')
        op=b.get('action');keys={'create':{'action','kind','title','body'},'edit':{'action','id','etag','kind','title','body'},'submit':{'action','id','etag'},'approve':{'action','id','etag','note'},'return':{'action','id','etag','note'},'index':{'action','id','etag','category','ref','tags','retention'},'read':{'action','id'}}
        if not isinstance(op,str) or op not in keys or set(b)!=keys[op]:raise ValueError('Invalid action')
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');s=self._state(c);w,docs,seen=self._office(s);reg=self._register(s);stamp=now()
            if op=='read':
                n=next((n for n in self._projection(s,a)['notices'] if n['id']==b['id']),None)
                if not n:raise NotFound()
                receipts=seen.setdefault(a,[])
                if not isinstance(receipts,list):raise ValueError('Invalid receipts')
                if n['id'] in receipts:return self._projection(s,a)
                if len(receipts)>=10000:raise Conflict()
                receipts.append(n['id']);ref=n['document']
            elif op=='create':
                if a!=OWNER:raise Forbidden()
                if sum(isinstance(d,dict) and str(d.get('id','')).startswith('PLT-DOC53D-') for d in docs)>=500:raise Conflict()
                title,body=self._content(b['kind'],b['title'],b['body']);ref='PLT-DOC53D-'+secrets.token_hex(16)
                v={'body':body,'at':stamp,'actor':a,'title':title,'kind':b['kind'],'task':''}
                d={'id':ref,'owner':a,'unit':ASSIGNMENTS[a]['unit'],'reviewer53d':REVIEWER,'title':title,'kind':b['kind'],'task':'','status':'draft','versions':[v],'created':stamp,'transition53d':0};docs.append(d)
            else:
                d=next((d for d in self._visible(docs,a) if d['id']==b['id']),None)
                if d is None:raise NotFound()
                if not isinstance(b['etag'],str) or not hmac.compare_digest(token(d),b['etag']):raise Conflict()
                ref=d['id'];linked=[r for r in reg if isinstance(r,dict) and r.get('doc')==ref]
                if op not in self._actions(a,d,bool(linked)):raise Forbidden()
                if op=='edit':
                    if len(d['versions'])>=100:raise Conflict()
                    title,body=self._content(b['kind'],b['title'],b['body']);d.update(title=title,kind=b['kind'],status='draft');d.pop('review',None);d['versions'].append({'body':body,'at':stamp,'actor':a,'title':title,'kind':b['kind'],'task':''})
                elif op=='submit':d['status']='review';d.pop('review',None)
                elif op in ('approve','return'):
                    d['status']='archived' if op=='approve' else 'returned';d['review']={'by':a,'at':stamp,'note':text(b['note'],2000),'version':len(d['versions'])}
                elif op=='index':
                    if b['category'] not in CATEGORIES:raise ValueError('Invalid category')
                    rref=text(b['ref'],100);tags=text(b['tags'],200);valid_date(b['retention'])
                    if b['retention']<date.today().isoformat():raise ValueError('Retention review in past')
                    if any(isinstance(r,dict) and isinstance(r.get('ref'),str) and norm(r['ref'])==norm(rref) for r in reg):raise Conflict()
                    reg.append({'id':'PLT-ARC53D-'+secrets.token_hex(16),'doc':ref,'version':len(d['versions']),'title':d['title'],'owner':a,'category':b['category'],'level':'owner','direction':'internal','ref':rref,'tags':tags,'retention':b['retention'],'status':'active','created':stamp,'history':[]})
                if op!='index':d['transition53d']=d.get('transition53d',0)+1
                if not self._valid(d):raise ValueError('Invalid document state')
            event={'id':ref,'k':'R53D','action':'office.'+op,'actor':a,'time':stamp};s.setdefault('audit',[]).insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event);w.setdefault('events',[]).insert(0,{'actor':a,'op':op,'ref':ref,'msg':'R53D office '+op,'at':stamp})
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return self._projection(s,a)
