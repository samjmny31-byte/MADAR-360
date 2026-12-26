"""Student self-service using existing R24 and R36 stores. Synthetic pilot only."""
from scoped_learning_r53b_base import Learning,E,DEPTS,uid,now,text,require,PUBLISHED,MAIN,Forbidden,Conflict,NotFound,validate_store,dump,closing,token
from scoped_people_r50 import CAT
import copy,hmac
class Campus(Learning):
    def _student(self,c,subject):
        m=self._academic(c)
        if subject not in m[5]:raise Forbidden()
        return m
    def _portal_view(self,c,subject,m):
        s,ac,r11,q,grades,students,courses,sections,es,ps,gs,by_grade=m
        exams,plans,att,lms=E.validate(m);own=[e for e in es.values() if e['student']==subject];ids={e['section'] for e in own}
        requests=[];services=[]
        for (portal,kind),cat in CAT.items():
            if portal!=2:continue
            if subject not in {x['id'] for x in self._direct(c,cat[1])}:continue
            services.append({'kind':kind,'title':cat[0]})
        # Same validated request projection as employee side; explicit direct grants required.
        for a in sorted({cat[1] for (portal,_),cat in CAT.items() if portal==2}):
            if subject not in self.grants.get(a,()):continue
            _,pairs=self._services(c,a)
            for r,p in pairs:
                if r['subject']==subject and r['portal']==2:
                    item=self._project_service(a,r,p,True);item.pop('actions');item['actions']=['complete','cancel'] if r['status']=='returned' else ['cancel'] if r['status']=='submitted' else ['close'] if r['status']=='answered' else [];requests.append(item)
        requests.sort(key=lambda r:(r['updated'],r['id']),reverse=True)
        subs={x['activity']:x for x in lms['submissions'] if x['learner']==subject}
        updates=[{'title':r['title'],'kind':'service','status':r['status'],'time':r['updated']} for r in requests if r['status'] in ('returned','answered','rejected')]
        updates.extend({'title':x['title'],'kind':'learning','status':'reviewed','time':subs[x['id']]['reviewed']} for x in lms['activities'] if x['target'] in ids and x['id'] in subs and subs[x['id']]['status']=='reviewed')
        updates.sort(key=lambda r:r['time'],reverse=True)
        return {'student':students[subject],'revision':c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0],'term':r11['terms'][0] if r11['terms'] else None,'courses':[{'name':courses[sections[e['section']]['course']]['name'],'section':e['section'],'grade':by_grade[e['id']]['fields']['score'] if e['id'] in by_grade and by_grade[e['id']]['status']==PUBLISHED else None} for e in own],'attendance':[{'section':x['section'],'date':x['date'],'mark':x['mark']} for x in ac['attendance'] if x['student']==subject],'seats':[{'exam':p['exam'],'seat':x['seat'],'room':x['room']} for p in plans.values() if p['status']=='published' for x in p['seats'] if x['student']==subject],'activities':[{'id':x['id'],'title':x['title'],'body':x['body'],'type':x['type'],'section':x['target'],'submission':subs.get(x['id'])} for x in lms['activities'] if x['target'] in ids],'services':services,'requests':requests,'updates':updates[:20],'pilot':True}
    def portal(self,subject):
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');return self._portal_view(c,subject,self._student(c,subject))
    def _commit_portal(self,c,s,actor,id,op):
        event={'id':id,'k':'R53B','action':op,'time':now(),'actor':actor};s.setdefault('audit',[]).insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
        validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1');self._academic(c)
    def portal_action(self,subject,b):
        if not isinstance(b,dict) or not isinstance(b.get('action'),str):raise ValueError('Invalid action')
        op=b['action'];rules={'submit':{'activity','body'},'request':{'kind','detail'},'complete':{'id','etag','note'},'cancel':{'id','etag','note'},'close':{'id','etag','note'}}
        if op not in rules or set(b)!=rules[op]|{'action','revision'} or type(b['revision']) is not int:raise ValueError('Invalid fields')
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');m=self._student(c,subject);s=m[0];v=self._portal_view(c,subject,m);require(v['revision']==b['revision']);actor='P2:'+subject;stamp=now()
            if op=='submit':
                require(v['term'] and v['term']['status']=='open');x=next((x for x in v['activities'] if x['id']==b['activity']),None)
                if not x:raise NotFound()
                require(not x['submission']);id=uid('PLT-LMS-S-');s['r36Learning']['submissions'].append({'id':id,'activity':x['id'],'learner':subject,'body':text(b['body'],4000),'status':'submitted','created':stamp,'r53bPilot':True})
            elif op=='request':
                kind=b['kind'];cat=CAT.get((2,kind))
                if not cat or not any(x['kind']==kind for x in v['services']):raise Forbidden()
                rows=s.setdefault('r24Portal',{'requests':[]})['requests'];require(len(rows)<2000 and not any(r.get('subject')==subject and r.get('portal')==2 and r.get('kind')==kind and r.get('status') in ('submitted','working','returned') for r in rows));id=uid('PLT-SVC-');detail=text(b['detail'],2000);title,a,module,canonical=cat
                rows.append({'id':id,'portal':2,'subject':subject,'kind':kind,'title':title,'assignee':a,'module':module,'canonical':canonical,'detail':detail,'status':'submitted','created':stamp,'updated':stamp,'events':[{'actor':actor,'action':'تقديم','text':detail,'time':stamp}]})
            else:
                row=next((x for x in v['requests'] if x['id']==b['id']),None)
                if not row:raise NotFound()
                if op not in row['actions']:raise Forbidden()
                require(isinstance(b['etag'],str) and hmac.compare_digest(row['etag'],b['etag']));r=next(x for x in s['r24Portal']['requests'] if x['id']==row['id']);require(len(r['events'])<1000);id=r['id'];status,action={'complete':('submitted','استكمال'),'cancel':('cancelled','إلغاء'),'close':('closed','إغلاق')}[op];r['status']=status;r['updated']=stamp;r['events'].append({'actor':actor,'action':action,'text':text(b['note'],2000),'time':stamp})
            self._commit_portal(c,s,actor,id,op);return self._portal_view(c,subject,self._student(c,subject))
    def evaluations(self,a):
        self._learning_scope(a)
        if a not in DEPTS:raise Forbidden()
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');m=self._academic(c);return self._evaluations(c,a,m)
    def _evaluations(self,c,a,m):
        lms=E.validate(m)[3];activities={x['id']:x for x in lms['activities'] if x['author']==a}
        return {'revision':c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0],'records':[x|{'title':activities[x['activity']]['title']} for x in lms['submissions'] if x['activity'] in activities],'pilot':True}
    def evaluate(self,a,b):
        self._learning_scope(a)
        if a not in DEPTS:raise Forbidden()
        if not isinstance(b,dict) or set(b)!={'id','revision','score','feedback'} or type(b['revision']) is not int or type(b['score']) is not int or not 0<=b['score']<=100:raise ValueError('Invalid evaluation')
        with closing(self.store.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');m=self._academic(c);v=self._evaluations(c,a,m);require(v['revision']==b['revision'] and m[2]['terms'] and m[2]['terms'][0]['status']=='open');r=next((r for r in v['records'] if r['id']==b['id']),None)
            if not r:raise NotFound()
            require(r['status']=='submitted');s=m[0];sub=next(x for x in s['r36Learning']['submissions'] if x['id']==r['id']);sub.update(status='reviewed',score=b['score'],feedback=text(b['feedback'],2000),reviewer=a,reviewed=now());self._commit_portal(c,s,a,r['id'],'evaluate');return self._evaluations(c,a,self._academic(c))
