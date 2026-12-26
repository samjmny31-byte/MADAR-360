"""Scoped campus calendar and separate makeup attendance. Synthetic pilot only."""
from contextlib import closing
from datetime import date
import re
from academic_r57 import Campus as Base, rows_for, actor, permitted as staff_permitted
from scoped_academic_r53b_base import E, DEPTS, DEAN, CONTROL, MAIN, PUBLISHED, require, uid, now, text, dump, validate_store
from scoped_tasks_r46 import Forbidden, Conflict
KEY='r57bMakeupAttendance'

def permitted(s):
    return s.get('role') in ('student','guardian','lecturer') or staff_permitted(s)

def journal(m):
    rows=m[0].get(KEY,[]);require(isinstance(rows,list) and len(rows)<=2000)
    approved={x['id']:x for x in rows_for(m) if x['status']=='approved'};seen=set();active=set()
    for r in rows:
        require(isinstance(r,dict) and r.get('status') in ('pending','approved','rejected'))
        keys={'id','meeting','section','lecturer','account','marks','reason','created','status'}
        if r['status']!='pending':keys|={'decision','decided','reviewer','review_account'}
        require(set(r)==keys and isinstance(r['id'],str) and re.fullmatch(r'PLT-MATT-[0-9a-f]{32}',r['id']) and r['id'] not in seen);seen.add(r['id'])
        v=approved.get(r['meeting']);require(v and r['section']==v['section']);require(re.fullmatch(r'PLT-LEC-[A-Za-z0-9-]{1,80}',r['lecturer']))
        require(Base._marks(r['marks'],E.roster(m[8],v['section']))==r['marks'])
        for k,n in [('account',80),('reason',500),('created',100)]:require(text(r[k],n)==r[k])
        if r['status']!='rejected':require(r['meeting'] not in active);active.add(r['meeting'])
        if r['status']=='pending':require(m[2]['terms'][0]['status']=='open')
        else:
            require(r['reviewer']==v['department'])
            for k,n in [('decision',500),('decided',100),('review_account',80)]:require(text(r[k],n)==r[k])
    return rows

class Campus(Base):
    def _academic(self,c):
        m=super()._academic(c);journal(m);return m

def scope(auth,c,service,s,m):
    role=s['role']; subject=s.get('subject');people=set();sections=set()
    if role=='operator':
        a=actor(auth,c,s);service._academic_scope(a)
        sections={k for k,v in m[7].items() if a in (DEAN,CONTROL) or m[6][v['course']]['program']==DEPTS[a]}
        people={e['student'] for e in m[8].values() if e['section'] in sections}
    elif role in ('student','guardian','lecturer'):
        if auth.role(s['user'])!=role or auth.subject(s['user'])!=subject:raise Forbidden()
        if role=='lecturer':
            targets=service.connected_grants.get(subject,());sections=set(targets)
            if not sections or not sections<=set(m[7]):raise Forbidden()
        else:
            people={subject} if role=='student' else set(service.connected_grants.get(subject,()))
            if not people or not people<=set(m[5]):raise Forbidden()
            sections={e['section'] for e in m[8].values() if e['student'] in people}
    else:raise Forbidden()
    return sections,people

def view(auth,c,service,s,m,rev):
    sections,people=scope(auth,c,service,s,m);role=s['role'];a=s.get('assignment');subject=s.get('subject');records=journal(m);events=[];review=[];risks=[]
    def entry(kind,ident,section,v):
        return {'id':ident,'kind':kind,'section':section,'course':m[6][m[7][section]['course']]['name'],**{k:v[k] for k in ('date','start','end','room')}}
    for sid in sections:events.append(entry('lecture',sid,sid,m[7][sid]))
    for v in rows_for(m):
        if v['status']!='approved' or v['section'] not in sections:continue
        sid=v['section'];ev=entry('makeup',v['id'],sid,v);rs=[r for r in records if r['meeting']==v['id']];latest=next((r for r in rs if r['status'] in ('pending','approved')),None)
        if role in ('student','guardian'):
            # Only approved attendance and own/linked enrollment; no notes or other marks.
            if latest and latest['status']=='approved':
                ev['attendance']=[{'name':m[5][m[8][x['enrollment']]['student']]['name'],'mark':x['mark']} for x in latest['marks'] if m[8][x['enrollment']]['student'] in people]
        elif role=='lecturer':
            allowed=sid in service.attendance_grants.get(subject,())
            ev['canSubmit']=bool(allowed and not latest and m[2]['terms'][0]['status']=='open' and v['date']<=date.today().isoformat())
            if allowed:
                ev['roster']=[{'enrollment':e['id'],'name':m[5][e['student']]['name']} for e in E.roster(m[8],sid)]
                ev['requests']=[{'id':r['id'],'status':r['status'],'marks':r['marks'],'reason':r['reason'],**({'decision':r['decision']} if r['status']!='pending' else {})} for r in rs if r['lecturer']==subject]
        elif a in DEPTS:
            ev['requests']=[{'id':r['id'],'status':r['status'],'reason':r['reason'],'marks':[{'name':m[5][m[8][x['enrollment']]['student']]['name'],'mark':x['mark']} for x in r['marks']],**({'decision':r['decision']} if r['status']!='pending' else {})} for r in rs]
        else:ev['attendanceStatus']=latest['status'] if latest else 'none'
        events.append(ev)
    exams,plans,_,_=E.validate(m)
    for p in plans.values():
        ex=exams[p['exam']];sid=ex['fields']['section']
        if sid not in sections or p['status']!='published':continue
        ev=entry('exam',ex['id'],sid,ex['fields'])
        if role in ('student','guardian'):
            ev['seats']=[{'name':m[5][x['student']]['name'],'seat':x['seat'],'room':x['room']} for x in p['seats'] if x['student'] in people]
            if not ev['seats']:continue
        events.append(ev)
    if role in ('student','guardian','operator'):
        for e in m[8].values():
            if e['student'] not in people or e['section'] not in sections:continue
            g=m[11].get(e['id']);cr=m[6][m[7][e['section']]['course']]
            if g and g['status']==PUBLISHED and int(g['fields']['score'])<cr['pass']:
                risks.append({'name':m[5][e['student']]['name'],'course':cr['name'],'score':int(g['fields']['score']),'threshold':cr['pass']})
    return {'role':role,'assignment':a,'term':m[2]['terms'][0] if m[2]['terms'] else None,'events':sorted(events,key=lambda v:(v['date'],v['start'],v['id'])),'risk':risks,'revision':rev,'csrf':s['csrf'],'pilot':True}

def read(auth,service,s):
    with closing(auth.connect()) as c,closing(service.store.connect()) as d:
        c.execute('BEGIN');d.execute('BEGIN');m=service._academic(d);return view(auth,c,service,s,m,d.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0])

def change(auth,service,s,b):
    if not isinstance(b,dict) or type(b.get('revision')) is not int:raise ValueError('Invalid payload')
    op=b.get('op');rules={'submit':{'meeting','marks','reason'},'approve':{'id','reason'},'reject':{'id','reason'}}
    if not isinstance(op,str) or op not in rules or set(b)!=rules[op]|{'op','revision'}:raise ValueError('Invalid fields')
    reason=text(b['reason'],500)
    with closing(auth.connect()) as c,closing(service.store.connect()) as d,d:
        c.execute('BEGIN');d.execute('BEGIN IMMEDIATE');m=service._academic(d);sections,_=scope(auth,c,service,s,m);rev=d.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0];require(rev==b['revision'] and m[2]['terms'] and m[2]['terms'][0]['status']=='open');rows=m[0].setdefault(KEY,[]);meetings={x['id']:x for x in rows_for(m) if x['status']=='approved'}
        if op=='submit':
            if s['role']!='lecturer':raise Forbidden()
            v=meetings.get(b['meeting']);subject=s['subject']
            if not v or v['section'] not in sections or v['section'] not in service.attendance_grants.get(subject,()):raise Forbidden()
            require(v['date']<=date.today().isoformat() and len(rows)<2000 and not any(r['meeting']==v['id'] and r['status']!='rejected' for r in rows));marks=Base._marks(b['marks'],E.roster(m[8],v['section']));r={'id':uid('PLT-MATT-'),'meeting':v['id'],'section':v['section'],'lecturer':subject,'account':s['user'],'marks':marks,'reason':reason,'created':now(),'status':'pending'};rows.append(r)
        else:
            if s['role']!='operator' or s['assignment'] not in DEPTS:raise Forbidden()
            r=next((x for x in rows if x['id']==b['id'] and x['section'] in sections),None)
            if not r:raise Forbidden()
            require(r['status']=='pending')
            if op=='approve' and (r['section'] not in service.attendance_grants.get(r['lecturer'],()) or auth.role(r['account'])!='lecturer' or auth.subject(r['account'])!=r['lecturer']):raise Forbidden()
            r.update(status='approved' if op=='approve' else 'rejected',decision=reason,decided=now(),reviewer=s['assignment'],review_account=s['user'])
        event={'id':r['id'],'k':'R57B','action':'makeup.attendance.'+op,'time':now(),'actor':s.get('assignment') or s['subject']};m[0].setdefault('audit',[]).insert(0,event);m[0].setdefault('r8',{}).setdefault('events',[]).insert(0,event)
        journal(m);validate_store(MAIN,m[0]);d.execute('UPDATE stores SET value=? WHERE key=?',(dump(m[0]),MAIN));d.execute('UPDATE meta SET revision=revision+1 WHERE id=1');return {'id':r['id'],'status':r['status'],'revision':rev+1}
