"""R52 scoped academic pilot, canonical R8/R11/R20/M004. No official curriculum or GPA.
Only opt-in synthetic fixtures; historical academic records fail closed.
"""
from contextlib import closing
import learning_exam_policy_r53b as E
import uuid, hmac, copy
from scoped_finance_r51c import Finance, independent
from scoped_tasks_r46 import MAIN, Forbidden, Conflict, NotFound, ASSIGNMENTS
from scoped_forms_r47 import token, now, text, norm
from madar_local import dump, validate_store
import linked_finance_r51c as L

DEAN='BYC-A-010'; STUDENTS='BYC-A-013'; ENROLL='BYC-A-014'; CONTROL='BYC-A-018'
DEPTS={'BYC-A-031':'التمريض','BYC-A-022':'الأمن السيبراني'}
ROLES={DEAN,STUDENTS,ENROLL,CONTROL,*DEPTS}
TERM={'id':'PLT-TERM-52','name':'فصل اختبار اصطناعي R52','start':'2025-01-01','end':'2025-06-30','status':'open','r52Pilot':True}
COURSES=[{'id':'PLT-CRS-'+str(i),'code':'PLT-R52-'+str(i),'name':'مقرر اصطناعي '+str(i),'program':program,'credits':3,'level':1,'term':TERM['id'],'pass':50,'prereq':'','r11':True,'r52Pilot':True} for i,program in enumerate(DEPTS.values(),1)]
SECTIONS=[{'id':'PLT-SEC-'+str(i),'course':c['id'],'term':TERM['id'],'group':'PLT-GROUP-'+str(i),'capacity':5,'date':'2025-02-01','start':'09:00','end':'10:00','room':'PLT-ROOM-'+str(i),'lecturer':'PLT-LECTURER-'+str(i),'r11':True,'r52Pilot':True} for i,c in enumerate(COURSES,1)]
R8={'courses':[],'sections':[],'enrollments':[],'attendance':[],'services':[],'events':[]}
R11={'terms':[],'placements':[],'meetings':[],'corrections':[],'plans':[],'events':[]}
R20={'plans':[],'schemes':[],'events':[]}
MISSING='مدخلة'; APPROVED='معتمدة تجريبيًا'; PUBLISHED='منشورة تجريبيًا'
def require(ok):
    if not ok:raise Conflict()
def integer(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ValueError('Invalid integer')
    return v
def uid(prefix):return prefix+uuid.uuid4().hex

def keyed(rows,key='id'):
    require(isinstance(rows,list) and len(rows)<=2000)
    result={}
    for row in rows:
        require(isinstance(row,dict) and isinstance(row.get(key),str) and row[key] not in result)
        result[row[key]]=row
    return result

def parts(raw):
    if not isinstance(raw,list) or not 2<=len(raw)<=8:raise ValueError('Invalid components')
    result=[]
    for p in raw:
        if not isinstance(p,dict) or set(p)!={'name','max'}:raise ValueError('Invalid component')
        result.append({'name':text(p['name'],80),'max':integer(p['max'],1,99)})
    if len({norm(p['name']) for p in result})!=len(result) or sum(p['max'] for p in result)!=100:raise ValueError('Invalid component totals')
    return result

def scoped(a,program):return a in (DEAN,CONTROL,STUDENTS,ENROLL) or DEPTS.get(a)==program

def student_records(s,d):
    result={}
    for j in L.active(d,'register',states=('posted',)):
        m=j['linked'];r=L.admission(s,m['source'],True)
        require(r['academicId']==m['student'] and r['fields']['program']==m['program'])
        if r.get('r8State')=='نشط' and m['program'] in DEPTS.values():
            require(r['academicId'] not in result)
            result[r['academicId']]={'id':r['academicId'],'name':text(r['fields']['name'],200),'program':m['program']}
    return result

class Academic(Finance):
    def _academic_scope(self,a):
        self._scope(a)
        if a not in ROLES or not self.writable(a):raise Forbidden()
    def _academic(self,c):
        # Reuse finance integrity validation in the same SQLite transaction. No financial payload is returned.
        s,d,_=self._finance(c);students=student_records(s,d)
        ac=s.setdefault('r8',copy.deepcopy(R8));r11=s.setdefault('r11',copy.deepcopy(R11));q=s.setdefault('r20Control',copy.deepcopy(R20));grades=s['records'].setdefault('M004',[])
        for x,template in [(ac,R8),(r11,R11),(q,R20)]:
            require(isinstance(x,dict) and set(x)==set(template) and all(isinstance(v,list) for v in x.values()))
        require(not (ac['services'] or r11['meetings'] or r11['corrections']))
        # Fixed test-only catalog: no claims of official plans; no import of historic data.
        configured=bool(r11['terms'])
        if configured:
            require(len(r11['terms'])==1 and r11['terms'][0]==(TERM|{'status':r11['terms'][0].get('status')}) and r11['terms'][0]['status'] in ('open','closed'))
            require(ac['courses']==COURSES and ac['sections']==SECTIONS)
            meetings=s['records'].get('M003',[])
            require(meetings==fixture_meetings())
        else:require(not (ac['courses'] or ac['sections'] or ac['enrollments'] or r11['placements'] or q['schemes'] or grades or s['records'].get('M003')))
        courses=keyed(ac['courses']);sections=keyed(ac['sections']);enrollments=keyed(ac['enrollments']);placements={};schemes={};by_grade={}
        for p in keyed(r11['placements']).values():
            require(set(p)=={'id','student','term','level','actor','r52Pilot'} and p['r52Pilot'] is True and p['actor']==STUDENTS and p['student'] in students and p['term']==TERM['id'] and type(p['level']) is int and p['level']==1 and p['student'] not in placements)
            placements[p['student']]=p
        seen=set();counts={}
        for e in enrollments.values():
            sec=sections.get(e.get('section'));st=students.get(e.get('student'));p=placements.get(e.get('student'))
            require(set(e)=={'id','student','section','r11','r52Pilot','actor'} and e['r11'] is True and e['r52Pilot'] is True and e['actor'] in (STUDENTS,ENROLL) and sec and st and p)
            cr=courses[sec['course']];key=(e['student'],cr['id']);require(st['program']==cr['program'] and p['level']==cr['level'] and key not in seen)
            seen.add(key);counts[sec['id']]=counts.get(sec['id'],0)+1;require(counts[sec['id']]<=sec['capacity'])
        for g in keyed(q['schemes']).values():
            cr=courses.get(g.get('course'));require(cr and g['course'] not in schemes and g.get('r52Pilot') is True and DEPTS.get(g.get('actor'))==cr['program'] and g.get('status') in ('pending','approved'))
            require(set(g)==({'id','course','parts','actor','status','r52Pilot'}|({'reviewer'} if g['status']=='approved' else set())) and parts(g['parts'])==g['parts'])
            if g['status']=='approved':require(g['reviewer']==DEAN and independent(g['actor'],g['reviewer']))
            schemes[g['course']]=g
        for g in keyed(grades).values():
            e=enrollments.get(g.get('enrollment'));require(e and g['enrollment'] not in by_grade and g.get('r8') is True and g.get('r52Pilot') is True and g.get('status') in (MISSING,APPROVED,PUBLISHED))
            require(set(g)=={'id','r8','r52Pilot','enrollment','r20','fields','status','created'})
            cr=courses[sections[e['section']]['course']];scheme=schemes.get(cr['id']);f=g['fields'];cp=g['r20'];require(scheme and scheme['status']=='approved' and set(cp)=={'scheme','parts'} and cp['scheme']==scheme['id'] and isinstance(cp['parts'],list) and len(cp['parts'])==len(scheme['parts']))
            for p,ref in zip(cp['parts'],scheme['parts']):require(set(p)=={'name','max','score'} and {k:p[k] for k in ('name','max')}==ref and type(p['score']) is int and 0<=p['score']<=ref['max'])
            require(set(f)=={'name','course','score','lecturer','reviewer'} and f['name']==e['student'] and f['course']==cr['name'] and f['score']==str(sum(p['score'] for p in cp['parts'])) and DEPTS.get(f['lecturer'])==cr['program'])
            require(f['reviewer']=='' if g['status']==MISSING else f['reviewer']==CONTROL and independent(f['lecturer'],CONTROL));by_grade[e['id']]=g
        if configured and r11['terms'][0]['status']=='closed':require(enrollments and all(e in by_grade and by_grade[e]['status']==PUBLISHED for e in enrollments) and all(g['status']=='approved' for g in schemes.values()))
        model=(s,ac,r11,q,grades,students,courses,sections,enrollments,placements,schemes,by_grade)
        E.validate(model)
        return model
    def _view_academic(self,a,model,rev):
        s,ac,r11,q,grades,students,courses,sections,enrollments,placements,schemes,by_grade=model
        permitted={k for k,v in courses.items() if scoped(a,v['program'])}
        visible_sections=[v for v in sections.values() if v['course'] in permitted];section_ids={v['id'] for v in visible_sections}
        es=[e for e in enrollments.values() if e['section'] in section_ids];student_ids={e['student'] for e in es}
        if a in (STUDENTS,ENROLL):student_ids=set(students)
        # Academic staff see only enrolled identities; student affairs see no draft/approved scores.
        rs=[]
        for e in es:
            g=by_grade.get(e['id']);cr=courses[sections[e['section']]['course']]
            can_score=a not in (STUDENTS,ENROLL) or g and g['status']==PUBLISHED
            rs.append({'id':e['id'],'student':e['student'],'name':students[e['student']]['name'],'course':cr['name'],'section':e['section'],'grade':({'id':g['id'],'score':g['fields']['score'],'status':g['status'],'parts':g['r20']['parts']} if g and can_score else None),'status':g['status'] if g and can_score else ('غير منشورة' if a in (STUDENTS,ENROLL) else 'لا توجد درجة')})
        return {'assignment':a,'title':ASSIGNMENTS[a]['title'],'revision':rev,'term':r11['terms'][0] if r11['terms'] else None,'students':[students[k]|{'placed':k in placements} for k in sorted(student_ids)],'courses':[v for k,v in courses.items() if k in permitted],'sections':visible_sections,'schemes':[v for k,v in schemes.items() if k in permitted],'enrollments':rs,'pilot':True}
    def academic(self,a):
        self._academic_scope(a)
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');model=self._academic(c);return self._view_academic(a,model,c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0])
    def academic_action(self,a,b):
        self._academic_scope(a)
        if not isinstance(b,dict):raise ValueError('Invalid body')
        op=b.get('action');rules={'placement':({'student'},(STUDENTS,)),'enroll':({'student','section'},(STUDENTS,ENROLL)),'scheme':({'course','parts'},DEPTS),'approveScheme':({'id'},(DEAN,)),'grade':({'enrollment','scores'},DEPTS),'approve':({'id'},(CONTROL,)),'publish':({'id'},(CONTROL,)),'closeTerm':(set(),(DEAN,))}
        if not isinstance(op,str) or op not in rules or set(b)!=rules[op][0]|{'action','revision'} or type(b['revision']) is not int:raise ValueError('Invalid action')
        if a not in rules[op][1]:raise Forbidden()
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');rev=c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0]
            if rev!=b['revision']:raise Conflict()
            s,ac,r11,q,grades,students,courses,sections,es,ps,gs,by_grade=self._academic(c)
            require(r11['terms'] and r11['terms'][0]['status']=='open');stamp=now();rid=''
            if op=='placement':
                st=b['student'];require(st in students and st not in ps);rid=uid('PLT-LEVEL-');r11['placements'].append({'id':rid,'student':st,'term':TERM['id'],'level':1,'actor':a,'r52Pilot':True})
            elif op=='enroll':
                st=b['student'];sec=sections.get(b['section']);require(st in students and st in ps and sec and students[st]['program']==courses[sec['course']]['program']);rid=uid('PLT-ENR-');ac['enrollments'].append({'id':rid,'student':st,'section':sec['id'],'actor':a,'r11':True,'r52Pilot':True})
            elif op=='scheme':
                cr=courses.get(b['course']);require(cr and cr['id'] not in gs)
                if DEPTS[a]!=cr['program']:raise Forbidden()
                rid=uid('PLT-SCHEME-');q['schemes'].append({'id':rid,'course':cr['id'],'parts':parts(b['parts']),'actor':a,'status':'pending','r52Pilot':True})
            elif op=='approveScheme':
                g=next((g for g in gs.values() if g['id']==b['id']),None);require(g and g['status']=='pending' and independent(a,g['actor']));rid=g['id'];g.update(status='approved',reviewer=a)
            elif op=='grade':
                e=es.get(b['enrollment']);require(e and e['id'] not in by_grade);cr=courses[sections[e['section']]['course']]
                if DEPTS[a]!=cr['program']:raise Forbidden()
                g=gs.get(cr['id']);require(g and g['status']=='approved');scores=b['scores']
                if not isinstance(scores,list) or len(scores)!=len(g['parts']):raise ValueError('Missing scores')
                cp=[p|{'score':integer(v,0,p['max'])} for p,v in zip(g['parts'],scores)];rid=uid('PLT-GRADE-');grades.append({'id':rid,'r8':True,'r52Pilot':True,'enrollment':e['id'],'r20':{'scheme':g['id'],'parts':cp},'fields':{'name':e['student'],'course':cr['name'],'score':str(sum(scores)),'lecturer':a,'reviewer':''},'status':MISSING,'created':stamp})
            elif op in ('approve','publish'):
                g=next((g for g in grades if g['id']==b['id']),None);require(g and independent(a,g['fields']['lecturer']) and g['status']==(MISSING if op=='approve' else APPROVED));rid=g['id'];g['fields']['reviewer']=a;g['status']=APPROVED if op=='approve' else PUBLISHED
            else:
                require(es and all(e in by_grade and by_grade[e]['status']==PUBLISHED for e in es) and all(g['status']=='approved' for g in gs.values()));r11['terms'][0]['status']='closed';rid=TERM['id']
            event={'id':rid,'op':op,'actor':a,'at':stamp};q['events'].append(event);s['audit'].insert(0,{'id':rid,'k':'R52','action':op,'time':stamp,'actor':a})
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            model=self._academic(c);return self._view_academic(a,model,rev+1)

def fixture_meetings():
    return [{'id':sec['id'],'r8':True,'r11':True,'r52Pilot':True,'fields':{'name':cr['name'],**{k:sec[k] for k in ('date','start','end','room','lecturer','group')},'section':sec['id']},'status':'منشور تجريبيًا','created':'2025-01-01T00:00:00.000Z'} for cr,sec in zip(COURSES,SECTIONS)]

    # End of original R52 academic service. R52B extensions use its validated model.
