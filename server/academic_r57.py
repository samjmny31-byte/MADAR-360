"""Reconstructed R57 academic routes for the synthetic campus."""
import re
from result_summary import summarize
from contextlib import closing
from datetime import date
from scoped_academic_r53b_base import DEAN,DEPTS,CONTROL,PUBLISHED,MAIN,require,text,now,uid,dump,validate_store,E
from scoped_grades_r55b import GradeCampus
from scoped_tasks_r46 import Forbidden,Conflict
from transfer_r56v import eligible

KEY='makeup_requests_v1'
def permitted(s):
    return bool(s and s['role']=='operator' and s['assignment'] in (DEAN,CONTROL,*DEPTS))

def actor(auth,c,s):
    if not permitted(s) or not eligible(c,s['assignment']) or auth.binding(s['user'])!=s['assignment']:raise Forbidden()
    return s['assignment']

def rows_for(m):return m[0].get(KEY,[])

def visible(m,a):
    return {k:v for k,v in m[7].items() if a in (DEAN,CONTROL) or m[6][v['course']]['program']==DEPTS[a]}

def check(m,r):
    sec=m[7][r['section']]
    term=m[2]['terms'][0]
    require(term['start']<=date.fromisoformat(r['date']).isoformat()<=term['end'] and len(r['date'])==10)
    require(all(re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',r[k]) for k in ('start','end')) and r['start']<r['end'])
    def members(sid):return {e['student'] for e in E.roster(m[8],sid)}
    ids=members(sec['id'])
    for sid,other in m[7].items():
        for ev in [other,E.exam_for(other)['fields']]+[v for v in rows_for(m) if v['section']==sid and v['status']=='approved' and v['id']!=r['id']]:
            if ev['date']==r['date'] and r['start']<ev['end'] and ev['start']<r['end']:
                require(ev['room']!=r['room'] and other['lecturer']!=sec['lecturer'] and other['group']!=sec['group'] and not ids.intersection(members(sid)))

class Campus(GradeCampus):
    def _academic(self,c):
        m=super()._academic(c)
        for r in rows_for(m):
            require(r['section'] in m[7] and r['status'] in ('approved','pending','rejected','cancelled'))
            sec=m[7][r['section']]
            require(all(sec[k]==r[k] for k in ('room','lecturer','group')) and DEPTS.get(r['department'])==m[6][sec['course']]['program'])
        return m

def read(auth,service,s):
    with closing(auth.connect()) as ac,closing(service.store.connect()) as c:
        a=actor(auth,ac,s)
        c.execute('BEGIN')
        m=service._academic(c)
        secs=visible(m,a)
        results=[]
        for k,e in m[8].items():
            if e['section'] not in secs:continue
            course=m[6][secs[e['section']]['course']]
            g=m[11].get(k)
            score=int(g['fields']['score']) if g and g['status']==PUBLISHED else None
            results.append(dict(credits=course['credits'],term=course['term'],student=e['student'],name=m[5][e['student']]['name'],course=course['name'],score=score,threshold=course['pass'],status='unpublished' if score is None else 'pass' if score>=course['pass'] else 'fail'))
        return dict(assignment=a,revision=c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0],
            term=next(iter(m[2]['terms']),None),csrf=s['csrf'],pilot=True,results=results,summaries=summarize(results),
            sections=[v|dict(courseName=m[6][v['course']]['name'],program=m[6][v['course']]['program']) for v in secs.values()],
            makeups=[{k:v for k,v in r.items() if k not in ('account','review_account')} for r in rows_for(m) if r['section'] in secs and (a!=CONTROL or r['status']=='approved')])

def change(auth,service,s,b):
    if not isinstance(b,dict) or type(b.get('revision'))!=int:raise ValueError()
    op=b['op']
    reason=text(b['reason'],500)
    with closing(auth.connect()) as ac,ac,closing(service.store.connect()) as c,c:
        ac.execute('BEGIN IMMEDIATE')
        a=actor(auth,ac,s)
        c.execute('BEGIN IMMEDIATE')
        rev=c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0]
        require(b['revision']==rev)
        m=service._academic(c)
        require(m[2]['terms'] and m[2]['terms'][0]['status']=='open')
        rows=m[0].setdefault(KEY,[])
        secs=visible(m,a)
        if op=='propose':
            if a not in DEPTS or b['section'] not in secs:raise Forbidden()
            require(set(b)=={'op','section','date','start','end','reason','revision'} and len(rows)<500)
            sec=secs[b['section']]
            row={k:b[k] for k in ('date','start','end','section')}|{k:sec[k] for k in ('lecturer','group','room')}
            row.update(id=uid('PLT-MAKEUP-'),department=a,status='pending',created=now(),reason=reason,account=s['user'])
            check(m,row)
            require(not any(v['status']=='pending' and all(v[k]==row[k] for k in ('section','date','start','end')) for v in rows))
            rows.append(row)
        else:
            require(set(b)=={'op','id','reason','revision'} and op in ('cancel','approve','reject'))
            row=next((v for v in rows if v['id']==b['id'] and v['section'] in secs),None)
            if not row:raise Forbidden()
            if op=='cancel':
                if a!=row['department'] or s['user']!=row['account']:raise Forbidden()
            elif a!=DEAN or s['user']==row['account']:raise Forbidden()
            require(row['status']=='pending')
            if op=='approve':
                require(eligible(ac,row['department']) and auth.role(row['account'])=='operator' and auth.binding(row['account'])==row['department'])
                check(m,row)
            row.update(status={'approve':'approved','reject':'rejected','cancel':'cancelled'}[op],reviewer=a,review_account=s['user'],decision=reason,decided=now())
        m[0].setdefault('audit',[]).insert(0,dict(id=row['id'],k='R57',action='makeup.'+op,time=now(),actor=a))
        validate_store(MAIN,m[0])
        c.execute('UPDATE stores SET value=? WHERE key=?',(dump(m[0]),MAIN))
        c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
        return dict(id=row['id'],status=row['status'],revision=rev+1)
