"""R55B: scoped synthetic grade proposals and appeals; canonical M004 writes.
No institutional approval, no closed-term amendments, no production data.
"""
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from types import MappingProxyType
from scoped_attendance_r55 import AttendanceCampus
from scoped_academic_r53b_base import (DEPTS, CONTROL, MAIN, MISSING, APPROVED, PUBLISHED, Forbidden, Conflict, NotFound, uid, now, text, token, validate_store, dump, require, integer)
from scoped_finance_r51c import independent
from connected_portals_r53c import kind
import re

class GradeCampus(AttendanceCampus):
    def __init__(self,*args,grade_grants=None,**kwargs):
        super().__init__(*args,**kwargs)
        raw={} if grade_grants is None else grade_grants
        if not isinstance(raw,dict) or len(raw)>100:raise ValueError('Invalid grade grants')
        grants={}
        for principal,sections in raw.items():
            if kind(principal)!='lecturer' or not isinstance(sections,list) or not sections or any(not isinstance(s,str) or s not in self.connected_grants.get(principal,()) for s in sections) or len(set(sections))!=len(sections):raise ValueError('Invalid grade grant')
            grants[principal]=tuple(sections)
        self.grade_grants=MappingProxyType(grants)
    def _academic(self,c):
        m=super()._academic(c);self._grade_journal(m);return m
    @staticmethod
    def _open(m):return bool(m[2]['terms'] and m[2]['terms'][0]['status']=='open')
    @staticmethod
    def _scores(m,e,scores):
        scheme=m[10].get(m[7][e['section']]['course']);require(scheme and scheme['status']=='approved')
        if not isinstance(scores,list) or len(scores)!=len(scheme['parts']):raise ValueError('Invalid component count')
        return [integer(v,0,p['max']) for v,p in zip(scores,scheme['parts'])]
    @staticmethod
    def _old(g):return [p['score'] for p in g['r20']['parts']] if g else None
    @classmethod
    def _grade_journal(cls,m):
        rows=m[0].get('r55bGrades',[]);require(isinstance(rows,list) and len(rows)<=2000)
        ids={};pending=set()
        for r in rows:
            require(isinstance(r,dict) and r.get('type') in ('appeal','proposal') and r.get('status') in ('pending','endorsed','approved','rejected'))
            base={'id','type','enrollment','actor','department','reason','created','status','baseline','previous'}
            extra={'scores','appeal'} if r['type']=='proposal' else set()
            if 'endorsement' in r:extra|={'endorsement','endorsed_at','endorser'}
            if r['status'] in ('approved','rejected'):extra|={'decision','decided','reviewer'}
            require(set(r)==base|extra and isinstance(r['id'],str) and re.fullmatch(r'PLT-G55B-[0-9a-f]{32}',r['id']) and r['id'] not in ids)
            e=m[8].get(r['enrollment']);require(e and r['department']==cls._dept(m,e['section']) and independent(r['department'],CONTROL))
            require(isinstance(r['baseline'],str) and re.fullmatch('[0-9a-f]{64}',r['baseline']) and text(r['reason'],2000)==r['reason'] and text(r['created'],100)==r['created'])
            if r['previous'] is not None:require(cls._scores(m,e,r['previous'])==r['previous'])
            if r['type']=='appeal':require(r['actor']==e['student'] and r['previous'] is not None and r['status']!='endorsed' and 'endorsement' not in r)
            else:
                require(kind(r['actor'])=='lecturer' and cls._scores(m,e,r['scores'])==r['scores'] and r['scores']!=r['previous'])
                if r['appeal']:
                    a=ids.get(r['appeal']);require(a and a['type']=='appeal' and a['enrollment']==r['enrollment'] and a['baseline']==r['baseline'])
                if r['status'] in ('endorsed','approved'):require('endorsement' in r)
            if 'endorsement' in r:require(r['type']=='proposal' and r['status']!='pending' and r['endorser']==r['department'] and text(r['endorsement'],2000)==r['endorsement'] and text(r['endorsed_at'],100)==r['endorsed_at'])
            if r['status'] in ('approved','rejected'):
                require(r['reviewer']==CONTROL or (r['type']=='proposal' and r['status']=='rejected' and r['reviewer']==r['department'] and 'endorsement' not in r));require(text(r['decision'],2000)==r['decision'] and text(r['decided'],100)==r['decided'])
            else:
                k=(r['type'],r['enrollment']);require(k not in pending);pending.add(k)
            ids[r['id']]=r
        if not cls._open(m):require(not pending)
        return rows
    def _grade_scope(self,p,role):
        if role=='student' and kind(p)=='student':return
        if role=='lecturer' and p in self.grade_grants:return
        if role=='operator' and p in (*DEPTS,CONTROL):self._academic_scope(p);return
        raise Forbidden()
    def _grade_allowed(self,p,role,e,m):
        if role=='student':return e['student']==p
        if role=='lecturer':return e['section'] in self.grade_grants.get(p,())
        return role=='operator' and (p==CONTROL or p==self._dept(m,e['section']))
    def _grade_view(self,c,m,p,role):
        if role=='student' and p not in m[5]:raise Forbidden()
        rows=self._grade_journal(m);items=[]
        for e in m[8].values():
            if not self._grade_allowed(p,role,e,m):continue
            cr=m[6][m[7][e['section']]['course']];scheme=m[10].get(cr['id']);g=m[11].get(e['id']);published=bool(g and g['status']==PUBLISHED)
            related=[r for r in rows if r['enrollment']==e['id']];active=[r for r in related if r['status'] in ('pending','endorsed')];appeals=[r for r in related if r['type']=='appeal'];proposals=[r for r in related if r['type']=='proposal']
            if role=='student':visible=[{k:r[k] for k in ('id','type','status','reason','created','decision','decided') if k in r} for r in appeals]
            elif role=='lecturer':visible=appeals+[r for r in proposals if r['actor']==p]
            else:visible=related
            items.append({'id':e['id'],'name':m[5][e['student']]['name'],'course':cr['name'],'section':e['section'],'parts':scheme['parts'] if scheme and scheme['status']=='approved' else [],'grade':self._old(g) if g and (role!='student' or published) else None,'gradeStatus':g['status'] if g and (role!='student' or published) else 'غير منشورة','requests':visible,'canAppeal':role=='student' and published and self._open(m) and not any(r['type']=='appeal' for r in active),'canPropose':role=='lecturer' and self._open(m) and bool(scheme and scheme['status']=='approved') and (not g or published) and not any(r['type']=='proposal' for r in active)})
        # Only published grades, no official pass/fail or GPA rule.
        analysis=[]
        if role=='operator':
            for course in sorted({x['course'] for x in items}):
                group=[x for x in items if x['course']==course];scores=[sum(x['grade']) for x in group if x['gradeStatus']==PUBLISHED]
                analysis.append({'course':course,'enrolled':len(group),'published':len(scores),'unpublished':len(group)-len(scores),'mean':str((Decimal(sum(scores))/len(scores)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)) if scores else None,'minimum':min(scores) if scores else None,'maximum':max(scores) if scores else None})
        return {'analysis':analysis,'role':role,'principal':p,'revision':c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0],'open':self._open(m),'items':items,'pilot':True}
    def grades55b(self,p,role):
        self._grade_scope(p,role)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');return self._grade_view(c,self._academic(c),p,role)
    def grades55b_action(self,p,role,b):
        self._grade_scope(p,role)
        rules={'appeal':{'enrollment','reason'},'propose':{'enrollment','scores','appeal','reason'},'endorse':{'id','reason'},'approve':{'id','reason'},'reject':{'id','reason'}}
        if not isinstance(b,dict) or not isinstance(b.get('action'),str) or b['action'] not in rules or set(b)!=rules[b['action']]|{'action','revision'} or type(b['revision']) is not int:raise ValueError('Invalid request')
        op=b['action'];reason=text(b['reason'],2000)
        if role!=({'appeal':'student','propose':'lecturer'}.get(op,'operator')):raise Forbidden()
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');m=self._academic(c);s=m[0];require(b['revision']==c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0]);rows=s.setdefault('r55bGrades',[]);stamp=now()
            if op in ('appeal','propose'):
                e=m[8].get(b['enrollment']);require(e is not None)
                if not self._grade_allowed(p,role,e,m):raise Forbidden()
                require(self._open(m) and len(rows)<2000);g=m[11].get(e['id']);prev=self._old(g);baseline=token(g);typ='appeal' if op=='appeal' else 'proposal';require(not any(r['enrollment']==e['id'] and r['type']==typ and r['status'] in ('pending','endorsed') for r in rows));rid=uid('PLT-G55B-');r={'id':rid,'type':typ,'enrollment':e['id'],'actor':p,'department':self._dept(m,e['section']),'reason':reason,'created':stamp,'status':'pending','baseline':baseline,'previous':prev}
                if op=='appeal':require(g and g['status']==PUBLISHED)
                else:
                    require(not g or g['status']==PUBLISHED);scores=self._scores(m,e,b['scores']);require(scores!=prev)
                    aid=b['appeal'];require(isinstance(aid,str));active=[x for x in rows if x['type']=='appeal' and x['enrollment']==e['id'] and x['status']=='pending'];require((not active and not aid) or (len(active)==1 and active[0]['id']==aid and active[0]['baseline']==baseline));r.update(scores=scores,appeal=aid)
                rows.append(r)
            else:
                r=next((x for x in rows if x['id']==b['id']),None)
                if not r:raise NotFound()
                e=m[8][r['enrollment']];rid=r['id'];g=m[11].get(e['id'])
                if not self._grade_allowed(p,role,e,m):raise NotFound()
                require(r['status'] in ('pending','endorsed'))
                if op=='endorse':
                    if p!=r['department'] or r['type']!='proposal':raise Forbidden()
                    require(r['status']=='pending' and self._open(m) and token(g)==r['baseline'] and e['section'] in self.grade_grants.get(r['actor'],()));r.update(status='endorsed',endorser=p,endorsement=reason,endorsed_at=stamp)
                elif op=='approve':
                    if p!=CONTROL or r['type']!='proposal':raise Forbidden()
                    require(r['status']=='endorsed' and self._open(m) and token(g)==r['baseline'] and e['section'] in self.grade_grants.get(r['actor'],()) and independent(r['department'],p));scores=self._scores(m,e,r['scores']);scheme=m[10][m[7][e['section']]['course']];parts=[x|{'score':v} for x,v in zip(scheme['parts'],scores)]
                    active=[x for x in rows if x['type']=='appeal' and x['enrollment']==e['id'] and x['status']=='pending'];require((not active and not r['appeal']) or (len(active)==1 and active[0]['id']==r['appeal'] and active[0]['baseline']==r['baseline']))
                    if g:
                        require(g['status']==PUBLISHED);g['r20']['parts']=parts;g['fields']['score']=str(sum(scores))
                    else:
                        cr=m[6][m[7][e['section']]['course']];m[4].append({'id':uid('PLT-GRADE-'),'r8':True,'r52Pilot':True,'enrollment':e['id'],'r20':{'scheme':scheme['id'],'parts':parts},'fields':{'name':e['student'],'course':cr['name'],'score':str(sum(scores)),'lecturer':r['department'],'reviewer':p},'status':APPROVED,'created':stamp})
                    r.update(status='approved',reviewer=p,decision=reason,decided=stamp)
                    if active:active[0].update(status='approved',reviewer=p,decision=reason,decided=stamp)
                else:
                    if not (p==CONTROL or (p==r['department'] and r['type']=='proposal' and r['status']=='pending')):raise Forbidden()
                    if r['type']=='appeal':require(not any(x['type']=='proposal' and x['appeal']==rid and x['status'] in ('pending','endorsed') for x in rows))
                    r.update(status='rejected',reviewer=p,decision=reason,decided=stamp)
            event={'id':rid,'k':'R55B','action':'grade.'+op,'time':stamp,'actor':p};s['audit'].insert(0,event);s['r8']['events'].insert(0,event);validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');return self._grade_view(c,self._academic(c),p,role)
