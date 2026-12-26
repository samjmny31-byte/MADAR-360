"""R52B pure policy for synthetic attendance, examination and content records.
No official calendar, curriculum, proctor allocation or grading rule is asserted.
"""
from scoped_tasks_r46 import Conflict, ASSIGNMENTS
from scoped_forms_r47 import text
DEAN='BYC-A-010'; CONTROL='BYC-A-018'
DEPTS={'BYC-A-031':'التمريض','BYC-A-022':'الأمن السيبراني'}
MARKS=('حاضر','غائب','بعذر')
A19={'exams':[],'corrections':[],'events':[]}
L36={'activities':[],'submissions':[]}
# These are candidate proctor identities for the synthetic exercise, not assignments of real duties.
PROCTORS={ASSIGNMENTS[a]['person'] for a in DEPTS}

def require(ok):
    if not ok:raise Conflict()

def keyed(rows):
    require(isinstance(rows,list) and len(rows)<=2000)
    out={}
    for x in rows:
        require(isinstance(x,dict) and isinstance(x.get('id'),str) and x['id'].startswith('PLT-') and x['id'] not in out)
        out[x['id']]=x
    return out

def roster(es,section):return sorted((e for e in es.values() if e['section']==section),key=lambda e:e['student'])
def exam_for(sec):
    n=sec['id'].rsplit('-',1)[1]
    return {'id':'PLT-EXAM-'+n,'type':'exam','module':'M004','title':'اختبار اصطناعي '+n,'fields':{'course':sec['course'],'section':sec['id'],'date':'2025-03-01','start':'09:00','end':'10:00','room':'PLT-EXAM-ROOM-'+n},'actor':CONTROL,'parent':'','status':'معتمد تجريبيًا','created':'2025-01-01T00:00:00.000Z','r52bPilot':True}

def seats(plan,rs):
    out=[];i=0
    for r in plan['rooms']:
        for pos in range(1,r['capacity']+1):
            if i==len(rs):return out
            e=rs[i];i+=1
            out.append({'student':e['student'],'enrollment':e['id'],'room':r['room'],'committee':r['id'],'seat':f"{plan['id']}-{i:04d}",'position':pos})
    require(i==len(rs));return out

def validate(model):
    s,ac,r11,q,grades,students,courses,sections,es,ps,gs,by_grade=model
    a19=s.get('r19Academic',A19);lms=s.get('r36Learning',L36)
    require(isinstance(a19,dict) and set(a19)==set(A19) and all(isinstance(v,list) for v in a19.values()) and not a19['corrections'])
    require(isinstance(lms,dict) and set(lms)==set(L36) and all(isinstance(v,list) for v in lms.values()))
    exams=keyed([x for x in s.get('r9',{}).get('items',[]) if x.get('type')=='exam'])
    for ex in exams.values():
        sec=sections.get(ex.get('fields',{}).get('section'));require(sec and ex==exam_for(sec))
    plans=keyed(q['plans']);by_exam={};occupied=set();room_ids=set()
    for p in plans.values():
        require(p.get('exam') in exams and p['exam'] not in by_exam and p.get('actor')==CONTROL and p.get('r52bPilot') is True and p.get('status') in ('draft','pending','approved','published'))
        require(set(p)==({'id','exam','actor','status','rooms','seats','r52bPilot'}|({'reviewer'} if p['status'] in ('approved','published') else set())))
        ex=exams[p['exam']];sec=sections[ex['fields']['section']];rs=roster(es,sec['id']);require(rs)
        rooms=keyed(p['rooms']);require(1<=len(rooms)<=len(PROCTORS));local=set();capacity=0
        for r in rooms.values():
            require(set(r)=={'id','room','capacity','proctor'} and r['room']==ex['fields']['room'] and r['proctor'] in PROCTORS and type(r['capacity']) is int and 1<=r['capacity']<=sec['capacity'] and r['id'] not in room_ids)
            key=(ex['fields']['date'],ex['fields']['start'],r['proctor']);require(key not in occupied and r['room'] not in local);occupied.add(key);local.add(r['room']);room_ids.add(r['id']);capacity+=r['capacity']
        require(capacity>=len(rs))
        if p['status'] in ('approved','published'):
            require(p['reviewer']==DEAN and ASSIGNMENTS[DEAN]['person']!=ASSIGNMENTS[CONTROL]['person'] and p['seats']==seats(p,rs))
        else:require(p['seats']==[])
        by_exam[p['exam']]=p
    require(set(exams)==set(by_exam))
    for kind,rows in [('lecture',ac['attendance']),('exam',a19['exams'])]:
        groups={}
        for r in keyed(rows).values():
            e=es.get(r.get('enrollment'));sec=sections.get(r.get('section'));require(e and sec and e['section']==sec['id'] and e['student']==r.get('student') and r.get('mark') in MARKS and r.get('r52bPilot') is True)
            field='meeting' if kind=='lecture' else 'exam';require(set(r)=={'id','enrollment','student','section','date','mark','actor','created','r52bPilot',field})
            if kind=='lecture':require(r[field]==sec['id'] and r['date']==sec['date'] and DEPTS.get(r['actor'])==courses[sec['course']]['program'])
            else:
                ex=exams.get(r[field]);require(ex and ex['fields']['section']==sec['id'] and r['date']==ex['fields']['date'] and by_exam[ex['id']]['status']=='published' and r['actor']==CONTROL)
            k=(sec['id'],r[field]);group=groups.setdefault(k,set());require(e['id'] not in group);group.add(e['id'])
        for (section,_),ids in groups.items():require(ids=={e['id'] for e in roster(es,section)})
    for x in keyed(lms['activities']).values():
        sec=sections.get(x.get('target'));require(sec and set(x)=={'id','kind','target','title','body','type','author','created','r52bPilot'} and x['kind']=='academic' and x['type'] in ('lesson','assignment') and x['r52bPilot'] is True and DEPTS.get(x['author'])==courses[sec['course']]['program'])
        require(text(x['title'],160)==x['title'] and text(x['body'],4000)==x['body'])
    activities=keyed(lms['activities']); pairs=set()
    for sub in keyed(lms['submissions']).values():
        x=activities.get(sub.get('activity'));require(x and sub.get('learner') in students and any(e['student']==sub['learner'] and e['section']==x['target'] for e in es.values()))
        key=(sub['activity'],sub['learner']);require(key not in pairs);pairs.add(key)
        status=sub.get('status');require(status in ('submitted','reviewed') and sub.get('r53bPilot') is True)
        require(set(sub)==({'id','activity','learner','body','status','created','r53bPilot'}|({'score','feedback','reviewer','reviewed'} if status=='reviewed' else set())))
        require(text(sub['body'],4000)==sub['body'] and text(sub['created'],100)==sub['created'])
        if status=='reviewed':
            require(sub['reviewer']==x['author'] and type(sub['score']) is int and 0<=sub['score']<=100 and text(sub['feedback'],2000)==sub['feedback'] and text(sub['reviewed'],100)==sub['reviewed'])
    if r11['terms'] and r11['terms'][0]['status']=='closed':
        require(all(sub['status']=='reviewed' for sub in lms['submissions']))
        require(all(p['status']=='published' and {x['enrollment'] for x in a19['exams'] if x['exam']==p['exam']}=={e['id'] for e in roster(es,exams[p['exam']]['fields']['section'])} for p in plans.values()))
    return exams,plans,a19,lms
