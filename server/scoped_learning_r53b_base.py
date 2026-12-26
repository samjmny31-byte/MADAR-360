"""Scoped R52B extensions. Existing R52 model, atomic writes and revision checks."""
from scoped_academic_r53b_base import *
import learning_exam_policy_r53b as E
from datetime import date

class Learning(Academic):
    def _learning_scope(self,a):
        self._academic_scope(a)
        if a not in (DEAN,CONTROL,*DEPTS):raise Forbidden()
    def _learning_view(self,a,m,rev):
        s,ac,r11,q,grades,students,courses,sections,es,ps,gs,by_grade=m
        exams,plans,att,lms=E.validate(m)
        secs=[x for x in sections.values() if scoped(a,courses[x['course']]['program'])];ids={x['id'] for x in secs};exids={x['id'] for x in exams.values() if x['fields']['section'] in ids}
        return {'assignment':a,'title':ASSIGNMENTS[a]['title'],'revision':rev,'term':r11['terms'][0] if r11['terms'] else None,'sections':[x|{'name':courses[x['course']]['name'],'program':courses[x['course']]['program'],'roster':[{'id':e['id'],'student':e['student'],'name':students[e['student']]['name']} for e in E.roster(es,x['id'])]} for x in secs], 'attendance':[x for x in ac['attendance'] if x['section'] in ids], 'exams':[x for x in exams.values() if x['id'] in exids], 'plans':[x for x in plans.values() if x['exam'] in exids], 'examAttendance':[x for x in att['exams'] if x['section'] in ids], 'activities':[x for x in lms['activities'] if x['target'] in ids], 'proctors':sorted(E.PROCTORS) if a==CONTROL else [], 'pilot':True}
    def learning(self,a):
        self._learning_scope(a)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');m=self._academic(c);return self._learning_view(a,m,c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0])
    def learning_action(self,a,b):
        self._learning_scope(a)
        rules={'attendance':({'section','rows'},DEPTS),'examPlan':({'section','capacity','proctor'},(CONTROL,)),'submitPlan':({'id'},(CONTROL,)),'approvePlan':({'id'},(DEAN,)),'publishPlan':({'id'},(CONTROL,)),'examAttendance':({'section','rows'},(CONTROL,)),'activity':({'section','title','body','type'},DEPTS)}
        if not isinstance(b,dict) or not isinstance(b.get('action'),str) or b['action'] not in rules or set(b)!=rules[b['action']][0]|{'action','revision'} or type(b['revision']) is not int:raise ValueError('Invalid action')
        op=b['action']
        if a not in rules[op][1]:raise Forbidden()
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');rev=c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0]
            if rev!=b['revision']:raise Conflict()
            m=self._academic(c);s,ac,r11,q,grades,students,courses,sections,es,ps,gs,by_grade=m
            require(r11['terms'] and r11['terms'][0]['status']=='open');stamp=now()
            exams,plans,att,lms=E.validate(m)
            att=s.setdefault('r19Academic',copy.deepcopy(E.A19));lms=s.setdefault('r36Learning',copy.deepcopy(E.L36))
            if 'section' in b:
                sec=sections.get(b['section']);require(sec)
                if not scoped(a,courses[sec['course']]['program']):raise Forbidden()
                rs=E.roster(es,sec['id'])
            if op in ('attendance','examAttendance'):
                require(rs);ex=E.exam_for(sec);kind='meeting' if op=='attendance' else 'exam';session=sec['id'] if kind=='meeting' else ex['id'];day=sec['date'] if kind=='meeting' else ex['fields']['date'];require(day<=date.today().isoformat())
                rows=ac['attendance'] if kind=='meeting' else att['exams']
                if kind=='exam':require(any(p['exam']==session and p['status']=='published' for p in plans.values()))
                require(not any(r.get(kind)==session for r in rows))
                raw=b['rows']
                if not isinstance(raw,list) or len(raw)!=len(rs) or any(not isinstance(x,dict) or set(x)!={'enrollment','mark'} or x['mark'] not in E.MARKS or not isinstance(x['enrollment'],str) for x in raw):raise ValueError('Invalid attendance roster')
                marks={x['enrollment']:x['mark'] for x in raw};require(set(marks)=={e['id'] for e in rs})
                for e in rs:rows.append({'id':uid('PLT-ATT-'),'enrollment':e['id'],'student':e['student'],'section':sec['id'],'date':day,'mark':marks[e['id']],'actor':a,'created':stamp,'r52bPilot':True,kind:session})
                rid=session;att['events'].append({'ref':rid,'actor':a,'op':op,'at':stamp,'msg':'Pilot attendance recorded'})
            elif op=='examPlan':
                ex=E.exam_for(sec);require(rs and ex['id'] not in exams);capacity=integer(b['capacity'],len(rs),sec['capacity']);require(isinstance(b['proctor'],str) and b['proctor'] in E.PROCTORS)
                rid=uid('PLT-PLAN-');s['r9']['items'].append(ex);q['plans'].append({'id':rid,'exam':ex['id'],'actor':a,'status':'draft','rooms':[{'id':uid('PLT-ROOM-'),'room':ex['fields']['room'],'capacity':capacity,'proctor':b['proctor']}],'seats':[],'r52bPilot':True})
            elif op in ('submitPlan','approvePlan','publishPlan'):
                p=plans.get(b['id']);require(p and p['status']=={'submitPlan':'draft','approvePlan':'pending','publishPlan':'approved'}[op]);rid=p['id']
                if op=='approvePlan':require(independent(a,p['actor']));p.update(status='approved',reviewer=a,seats=E.seats(p,E.roster(es,exams[p['exam']]['fields']['section'])))
                else:p['status']='pending' if op=='submitPlan' else 'published'
            else:
                require(b['type'] in ('lesson','assignment'));rid=uid('PLT-LMS-');lms['activities'].append({'id':rid,'kind':'academic','target':sec['id'],'title':text(b['title'],160),'body':text(b['body'],4000),'type':b['type'],'author':a,'created':stamp,'r52bPilot':True})
            q['events'].append({'id':rid,'op':op,'actor':a,'at':stamp});s['audit'].insert(0,{'id':rid,'k':'R52B','action':op,'time':stamp,'actor':a})
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return self._learning_view(a,self._academic(c),rev+1)
