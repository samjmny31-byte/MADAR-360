"""R55 pilot: explicit lecturer write grants, department decision, canonical attendance.
No actual institutional authorization is asserted. All writes in one SQLite transaction.
"""
import re
from contextlib import closing
from types import MappingProxyType
from datetime import date
from scoped_office_r53d import OfficeCampus
from connected_portals_r53c import kind
from scoped_academic_r53b_base import E, DEPTS, MAIN, Forbidden, Conflict, NotFound, uid, now, text, token, validate_store, dump, require

class AttendanceCampus(OfficeCampus):
    def __init__(self,database,grants=None,delegations=None,connected_grants=None,attendance_grants=None):
        super().__init__(database,grants,delegations,connected_grants)
        raw={} if attendance_grants is None else attendance_grants
        if not isinstance(raw,dict) or len(raw)>100:raise ValueError('Invalid write grants')
        parsed={}
        for subject,sections in raw.items():
            if kind(subject)!='lecturer' or not isinstance(sections,list) or not sections or any(not isinstance(x,str) or x not in self.connected_grants.get(subject,()) for x in sections) or len(set(sections))!=len(sections):raise ValueError('Invalid write grant')
            parsed[subject]=tuple(sections)
        self.attendance_grants=MappingProxyType(parsed)
    def _academic(self,c):
        m=super()._academic(c)
        self._journal(m)
        return m
    @staticmethod
    def _current(m,section):
        return sorted((r for r in m[1]['attendance'] if r['section']==section),key=lambda x:x['enrollment'])
    @staticmethod
    def _dept(m,section):
        sec=m[7].get(section)
        if not sec:raise NotFound()
        return next(a for a,p in DEPTS.items() if p==m[6][sec['course']]['program'])
    @staticmethod
    def _marks(raw,roster):
        if not isinstance(raw,list) or len(raw)!=len(roster) or not raw:raise ValueError('Incomplete roster')
        if any(not isinstance(x,dict) or set(x)!={'enrollment','mark'} or not isinstance(x['enrollment'],str) or x['mark'] not in E.MARKS for x in raw):raise ValueError('Invalid marks')
        if {x['enrollment'] for x in raw}!={x['id'] for x in roster}:raise ValueError('Invalid enrollment')
        return sorted(raw,key=lambda x:x['enrollment'])
    @classmethod
    def _journal(cls,m):
        rows=m[0].get('r55Attendance',[]);require(isinstance(rows,list) and len(rows)<=2000);ids=set();pending=set()
        for r in rows:
            require(isinstance(r,dict) and r.get('status') in ('pending','approved','rejected'))
            keys={'id','section','lecturer','department','reason','marks','baseline','previous','created','status'}
            if r['status']!='pending':keys|={'decision','decided','reviewer'}
            require(set(r)==keys and isinstance(r['id'],str) and re.fullmatch(r'PLT-ATT55-[0-9a-f]{32}',r['id']) and r['id'] not in ids and kind(r['lecturer'])=='lecturer' and r['department']==cls._dept(m,r['section']))
            ids.add(r['id']);roster=E.roster(m[8],r['section']);require(cls._marks(r['marks'],roster)==r['marks'])
            require(isinstance(r['previous'],list) and (not r['previous'] or cls._marks(r['previous'],roster)==r['previous']) and isinstance(r['baseline'],str) and re.fullmatch(r'[0-9a-f]{64}',r['baseline']))
            require(text(r['reason'],2000)==r['reason'] and text(r['created'],100)==r['created'])
            if r['status']=='pending':
                require(r['section'] not in pending and m[2]['terms'] and m[2]['terms'][0]['status']=='open');pending.add(r['section'])
            else:require(r['reviewer']==r['department'] and text(r['decision'],2000)==r['decision'] and text(r['decided'],100)==r['decided'])
        return rows
    def _allowed(self,principal,role,section,m):
        if role=='lecturer':return section in self.attendance_grants.get(principal,())
        return role=='operator' and principal in DEPTS and self.writable(principal) and self._dept(m,section)==principal
    def _scope55(self,principal,role):
        if role=='lecturer' and principal in self.attendance_grants:return
        if role=='operator' and principal in DEPTS and self.writable(principal):self._learning_scope(principal);return
        raise Forbidden()
    def _attendance_view(self,c,m,principal,role):
        journal=self._journal(m);sections=[]
        for sec in m[7].values():
            sid=sec['id']
            if not self._allowed(principal,role,sid,m):continue
            current=self._current(m,sid);marks={x['enrollment']:x['mark'] for x in current}
            records=[r for r in journal if r['section']==sid and (role=='operator' or r['lecturer']==principal)]
            sections.append({'id':sid,'title':m[6][sec['course']]['name'],'date':sec['date'],'roster':[{'id':x['id'],'name':m[5][x['student']]['name'],'mark':marks.get(x['id'])} for x in E.roster(m[8],sid)],'requests':records,'canSubmit':role=='lecturer' and bool(m[2]['terms'] and m[2]['terms'][0]['status']=='open') and sec['date']<=date.today().isoformat() and not any(r['section']==sid and r['status']=='pending' for r in journal)})
        return {'role':role,'revision':c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0],'sections':sections,'pilot':True}
    def attendance55(self,principal,role):
        self._scope55(principal,role)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');return self._attendance_view(c,self._academic(c),principal,role)
    def attendance55_action(self,principal,role,b):
        self._scope55(principal,role)
        if not isinstance(b,dict) or type(b.get('revision')) is not int:raise ValueError('Invalid payload')
        op=b.get('action');keys={'submit':{'section','marks','reason'},'approve':{'id','reason'},'reject':{'id','reason'}}
        if not isinstance(op,str) or op not in keys or set(b)!=keys[op]|{'revision','action'}:raise ValueError('Invalid action')
        if (op=='submit')!=(role=='lecturer'):raise Forbidden()
        reason=text(b['reason'],2000)
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');m=self._academic(c);s=m[0];rev=c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0];require(rev==b['revision'] and m[2]['terms'] and m[2]['terms'][0]['status']=='open');rows=s.setdefault('r55Attendance',[]);stamp=now()
            if op=='submit':
                sid=b['section']
                if not isinstance(sid,str) or not self._allowed(principal,role,sid,m):raise Forbidden()
                sec=m[7].get(sid);require(sec and sec['date']<=date.today().isoformat() and len(rows)<2000 and not any(r['section']==sid and r['status']=='pending' for r in rows))
                current=self._current(m,sid);previous=[{'enrollment':r['enrollment'],'mark':r['mark']} for r in current];marks=self._marks(b['marks'],E.roster(m[8],sid));require(marks!=previous)
                rid=uid('PLT-ATT55-');rows.append({'id':rid,'section':sid,'lecturer':principal,'department':self._dept(m,sid),'reason':reason,'marks':marks,'previous':previous,'baseline':token(current),'created':stamp,'status':'pending'})
            else:
                r=next((x for x in rows if x['id']==b['id'] and self._allowed(principal,role,x['section'],m)),None)
                if r is None:raise NotFound()
                require(r['status']=='pending');sid=r['section'];rid=r['id'];current=self._current(m,sid)
                if op=='approve':
                    require(sid in self.attendance_grants.get(r['lecturer'],()) and token(current)==r['baseline']);marks={x['enrollment']:x['mark'] for x in r['marks']};roster=E.roster(m[8],sid);self._marks(r['marks'],roster)
                    if current:
                        for a in current:a['mark']=marks[a['enrollment']]
                    else:
                        for e in roster:m[1]['attendance'].append({'id':uid('PLT-ATT-'),'enrollment':e['id'],'student':e['student'],'section':sid,'date':m[7][sid]['date'],'mark':marks[e['id']],'actor':principal,'created':stamp,'r52bPilot':True,'meeting':sid})
                r.update(status='approved' if op=='approve' else 'rejected',reviewer=principal,decision=reason,decided=stamp)
            event={'id':rid,'k':'R55','action':'attendance.'+op,'time':stamp,'actor':principal};s['audit'].insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');return self._attendance_view(c,self._academic(c),principal,role)
