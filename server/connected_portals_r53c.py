"""Explicit synthetic portal grants; no implied relationship or staff impersonation."""
import re
from contextlib import closing
from types import MappingProxyType
from scoped_portal_r53b import Campus, E, PUBLISHED, Forbidden
from portal_auth_r53b import PortalAuth
from secure_review_r45_next import NAME,digest,secrets,hmac

PATTERNS={'guardian':r'PLT-GU-[A-Za-z0-9-]{1,80}', 'lecturer':r'PLT-LEC-[A-Za-z0-9-]{1,80}'}

def kind(subject):
    if isinstance(subject,str):
        if re.fullmatch(r'PLT-ST-[A-Za-z0-9-]{1,100}',subject):return 'student'
        for role,pattern in PATTERNS.items():
            if re.fullmatch(pattern,subject):return role
    return None

class ConnectedAuth(PortalAuth):
    def create_connected(self,name,pw,subject):
        if not isinstance(name,str) or not NAME.fullmatch(name) or not isinstance(pw,str) or not 14<=len(pw)<=256 or len(pw.encode())>1024 or kind(subject) not in PATTERNS:raise ValueError('Invalid connected account')
        salt=secrets.token_bytes(16);verifier=digest(salt,pw)
        with closing(self.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM accounts WHERE name=?',(name,)).fetchone():raise ValueError('Account name already exists')
            c.execute('INSERT INTO portal_accounts VALUES(?,?,?,?,1)',(name,subject,salt,verifier));self.event(c,name,'portal.bind','ok',subject)
    def role(self,name):
        r=self._portal(name)
        return (kind(r[0]) if r[3] else None) if r else super().role(name)
    def authenticate(self,name,password):
        if not isinstance(name,str) or not NAME.fullmatch(name) or not isinstance(password,str) or len(password)>256 or len(password.encode())>1024:return None
        r=self._portal(name)
        if r:return kind(r[0]) if hmac.compare_digest(digest(r[1],password),r[2]) and r[3] else None
        return super().authenticate(name,password)

def parse_grants(raw):
    if raw is None:raw={}
    if not isinstance(raw,dict) or set(raw)-set(PATTERNS):raise ValueError('Invalid connected grants')
    result={}
    for role in PATTERNS:
        group=raw.get(role,{})
        if not isinstance(group,dict) or len(group)>100:raise ValueError('Invalid grant group')
        for subject,targets in group.items():
            pattern=r'PLT-ST-DEMO-00[12]' if role=='guardian' else r'PLT-SEC-[12]'
            if kind(subject)!=role or not isinstance(targets,list) or not 1<=len(targets)<=2 or any(not isinstance(t,str) or not re.fullmatch(pattern,t) for t in targets) or len(set(targets))!=len(targets):raise ValueError('Invalid grant subject or targets')
            result[subject]=tuple(targets)
    return MappingProxyType(result)

class ConnectedCampus(Campus):
    def __init__(self,database,grants=None,delegations=None,connected_grants=None):
        self.connected_grants=parse_grants(connected_grants)
        super().__init__(database,grants,delegations)
    def connected(self,subject,role):
        if role not in PATTERNS or kind(subject)!=role or subject not in self.connected_grants:raise Forbidden()
        targets=self.connected_grants[subject]
        with closing(self.store.connect()) as c:
            c.execute('BEGIN');m=self._academic(c)
            s,ac,r11,q,grades,students,courses,sections,es,ps,gs,by_grade=m
            exams,plans,att,lms=E.validate(m)
            if role=='guardian':
                if any(t not in students for t in targets):raise Forbidden()
                records=[]
                for t in targets:
                    own=[x for x in es.values() if x['student']==t]
                    records.append({'student':{'name':students[t]['name'],'program':students[t]['program']},'courses':[{'name':courses[sections[x['section']]['course']]['name'],'grade':by_grade[x['id']]['fields']['score'] if x['id'] in by_grade and by_grade[x['id']]['status']==PUBLISHED else None} for x in own], 'attendance':[{'date':x['date'],'mark':x['mark'],'course':courses[sections[x['section']]['course']]['name']} for x in ac['attendance'] if x['student']==t]})
                return {'role':role,'records':records,'pilot':True,'readOnly':True}
            if any(t not in sections for t in targets):raise Forbidden()
            records=[]
            for t in targets:
                sec=sections[t];own=[x for x in es.values() if x['section']==t];acts=[x for x in lms['activities'] if x['target']==t]
                records.append({'section':t,'course':courses[sec['course']]['name'],'roster':[{'name':students[x['student']]['name'],'id':x['student']} for x in own], 'activities':[{'title':x['title'],'type':x['type'],'submitted':sum(y['activity']==x['id'] for y in lms['submissions']),'reviewed':sum(y['activity']==x['id'] and y['status']=='reviewed' for y in lms['submissions'])} for x in acts]})
            return {'role':role,'records':records,'pilot':True,'readOnly':True}
