"""Structural validation of R29 curriculum data for SQLite snapshots (not authentication)."""
import json,re
from pathlib import Path
PROGRAMS={'الرعاية التنفسية':'RESP','التمريض':'NURS','الصيدلة':'PHARM','القبالة والتوليد':'MID','هندسة تكنولوجيا الطاقة المتجددة':'RENEW','هندسة الميكاترونكس':'MECH','هندسة السيارات الكهربائية والهجينة':'EV','الأمن السيبراني':'CYBER','تقنية المعلومات':'IT-ACA','جرافيكس وملتيميديا':'GRAPHICS','إدارة الأعمال الدولية':'IBA','نظم المعلومات المحاسبية':'AIS'}
ORG=json.loads((Path(__file__).parent/'ORGANIZATION_R5.json').read_text(encoding='utf-8'))
ASSIGN={a['id']:a for a in ORG['assignments']}; PARENT={u['id']:u['parent'] for u in ORG['units']}; DEAN='BYC-A-010'
def require(v,msg):
    if not v:raise ValueError('R29: '+msg)
def txt(x,n):
    require(isinstance(x,str) and 0<len(x.strip())<=n,'invalid text');return x.strip()
def code(x):
    x=txt(x,40).upper();require(re.fullmatch(r'[A-Z0-9][A-Z0-9._-]*',x),'invalid code');return x
def integer(x,lo,hi):require(type(x) is int and lo<=x<=hi,'invalid number');return x
def rows(x,lo,hi):require(isinstance(x,list) and lo<=len(x)<=hi,'invalid array');return x
def outcomes(x):
    result={}
    for r in rows(x,1,100):
        require(isinstance(r,dict),'invalid outcome');c=code(r.get('code'));require(c not in result,'duplicate outcome');result[c]=txt(r.get('text'),1000)
    return result
def can_edit(a,p):
    if a not in ASSIGN or a in ('BYC-A-001',DEAN,'BYC-A-003') or p not in PROGRAMS:return False
    u=PROGRAMS[p];target=ASSIGN[a]['unit'];seen=set()
    while u and u not in seen:
        if u==target:return True
        seen.add(u);u=PARENT.get(u)
    return False
def spec(v):
    require(isinstance(v,dict) and v.get('program') in PROGRAMS,'invalid program');p=v['program'];q=txt(v.get('qualification'),100);year=txt(v.get('year'),30);txt(v.get('source'),500);txt(v.get('title'),200);po=outcomes(v.get('outcomes'));courses={}
    for c in rows(v.get('courses'),1,300):
        require(isinstance(c,dict),'invalid course');k=code(c.get('code'));require(k not in courses,'duplicate course');txt(c.get('name'),200);level=integer(c.get('level'),1,4);semester=integer(c.get('semester'),1,2);credits=integer(c.get('credits'),1,30);theory=integer(c.get('theory'),0,1000);practice=integer(c.get('practice'),0,1000);require(theory+practice>0,'missing hours');txt(c.get('description'),4000);co=outcomes(c.get('outcomes'));pre=[code(x) for x in rows(c.get('prerequisites'),0,30)];require(len(set(pre))==len(pre),'duplicate prerequisite');maps=[]
        for m in rows(c.get('mapping'),1,300):
            require(isinstance(m,dict),'invalid outcome mapping');pair=(code(m.get('course')),code(m.get('program')));require(pair[0] in co and pair[1] in po and pair not in maps,'invalid outcome mapping');maps.append(pair)
        require(all(any(m[0]==x for m in maps) for x in co),'unmapped outcome');courses[k]=(level,semester,credits,pre)
    for k,(l,s,_,pre) in courses.items():
        for x in pre:require(x in courses and (courses[x][0]-1)*2+courses[x][1]<(l-1)*2+s,'invalid prerequisite')
    return (p,q,year),courses
def validate_curriculum(v):
    d=v.get('r29Curriculum');
    if d is None:return
    require(isinstance(d,dict) and isinstance(d.get('plans'),list) and isinstance(d.get('links'),list),'invalid curriculum block');ids=set();versions=set();active=set();open_=set();plans={};records=set()
    for p in d['plans']:
        require(isinstance(p,dict),'invalid plan');pid=txt(p.get('id'),200);require(pid not in ids,'duplicate plan ID');ids.add(pid);k,courses=spec(p.get('spec'));require(p.get('key')==json.dumps(k,ensure_ascii=False,separators=(',',':')),'invalid plan key');version=integer(p.get('version'),1,2**53-1);require((k,version) not in versions,'duplicate version');versions.add((k,version));author=p.get('author');require(can_edit(author,k[0]) and isinstance(p.get('events'),list),'invalid author/events');status=p.get('status');require(status in ('draft','pending','returned','approved','superseded'),'invalid status')
        if status=='approved':require(k not in active,'multiple active versions');active.add(k)
        if status in ('draft','pending','returned'):require(k not in open_,'multiple open versions');open_.add(k)
        if status in ('approved','superseded'):require(isinstance(p.get('review'),dict) and p['review'].get('actor')==DEAN and ASSIGN[author]['person']!=ASSIGN[DEAN]['person'],'invalid reviewer')
        plans[pid]=(k,courses,status)
    for link in d['links']:
        require(isinstance(link,dict),'invalid link');lid=txt(link.get('id'),200);rid=txt(link.get('record'),200);require(lid not in ids and rid not in records and link.get('actor')==DEAN,'duplicate or invalid link');ids.add(lid);records.add(rid);p=plans.get(link.get('plan'));c=p[1].get(link.get('code')) if p else None;r=next((x for x in v.get('r8',{}).get('courses',[]) if x.get('id')==rid),None);require(p and p[2] in ('approved','superseded') and c and r and r.get('program')==p[0][0] and str(r.get('code','')).strip().upper()==link.get('code') and r.get('credits')==c[2] and r.get('level')==c[0],'broken course link')
