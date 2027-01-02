"""Offline trial integration checks. Run python server/test_campus.py with openssl available.
No production modules, connections, secrets or college records are needed.
"""
import concurrent.futures
from contextlib import closing, contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import ssl
import subprocess
import tempfile
import textwrap
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlencode
from unittest.mock import patch

# Isolate the actual Staff and Gateway definitions from deployment startup.
source_path=Path(__file__).with_name('hosted.py')
source=source_path.read_text(encoding='utf-8')
isolated={'__file__':str(source_path)}
exec(source[source.index('import os,html,json,re'):source.index('\ndef start():')],isolated)
host='local-test.invalid'

class Snapshot:
    ready=True
    fail=False
    def save(self):
        if self.fail:raise OSError('simulated snapshot failure')
        with closing(sqlite3.connect(self.path)) as src,closing(sqlite3.connect(self.copy)) as dest:
            src.backup(dest)
            assert dest.execute('pragma integrity_check').fetchone()==('ok',)

@contextmanager
def run_local(root,state,app):
    gateway=dict(isolated,inner=SimpleNamespace(server_port=0),host=host,staff=app,state=state,mutex=threading.Lock(),
        preview_routes=SimpleNamespace(ROUTES=()),BaseHTTPRequestHandler=BaseHTTPRequestHandler)
    exec(textwrap.dedent(source[source.index('            class Gateway('):source.index('            with ThreadingHTTPServer(')]),gateway)
    with ThreadingHTTPServer(('127.0.0.1',0),gateway['Gateway']) as server:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(root/'cert.pem',root/'key.pem')
        server.socket=ctx.wrap_socket(server.socket,server_side=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        def request(path='/campus',cookie='',data=None,expected=200,origin='https://'+host):
            headers={'Host':host,'X-Forwarded-Proto':'https','Cookie':cookie,'Origin':origin}
            if data is not None:headers['Content-Type']='application/x-www-form-urlencoded'
            with closing(http.client.HTTPSConnection('127.0.0.1',server.server_port,timeout=10,context=ssl.create_default_context(cafile=str(root/'cert.pem')))) as client:
                client.request('POST' if data is not None else 'GET',path,urlencode(data) if data is not None else None,headers)
                response=client.getresponse()
                raw=response.read()
                if expected:assert response.status==expected,(path,response.status,expected)
                if path.startswith('/campus') and response.status in (200,303):assert response.getheader('Cache-Control')=='no-store'
                cookie=(response.headers.get_all('Set-Cookie') or [''])[0]
                if cookie:assert 'Secure' in cookie and 'HttpOnly' in cookie and 'SameSite=Strict' in cookie
                return SimpleNamespace(status=response.status,headers=response.headers,text=raw.decode() if not path.endswith('.woff2') else '',raw=raw,cookie=cookie.split(';')[0],location=response.getheader('Location'))
        try:yield request
        finally:server.shutdown();thread.join()

def seed_data(db):
    for code,yr,stage in [('ST-101',2024,'approved'),('ST-102',2024,'card'),('ST-103',2024,'open'),('ST-101',2025,'approved')]:
        db.execute("insert into adm_trial(student,yr,program,level,stage,docs,photos,track) values(?,?,'BYC-SP-01',1,?,'original,copy,identity,grant',8,'first')",(code,yr,stage))
    db.executemany("insert into study_course values(?,?,'BYC-SP-01',1,1,?,?,?,?)",[
        (1,2024,'A-1','Test & Study',3,'LE-111'),(2,2024,'A-2','Other teacher',2,'LE-222'),
        (3,2025,'A-3','Other year',1,'LE-111')])
    db.executemany("insert into study_roster values(?,?)",[(1,'ST-101'),(1,'ST-102'),(2,'ST-101'),(3,'ST-101')])
    db.executemany("insert into study_class values(?,?,?,540,600,'R1')",[
        (1,1,'2024-09-01'),(2,2,'2024-09-02'),(3,3,'2025-10-01'),(4,1,'2099-10-01'),
        (5,1,'2024-12-01'),(6,2,'2024-12-02'),(7,1,'2024-09-03')])
    db.executemany('insert into exam_trial values(?,?,?,3)',[(1,5,'approve'),(2,6,'submit')])
    db.executemany('insert into study_score values(?,?,?)',[(1,'ST-101',84),(1,'ST-102',99),(2,'ST-101',0)])
    db.execute("insert into tuition_demo(student,yr,gross,grant_pct,net,parts) values('ST-101',2024,627000,65,219450,6)")
    db.execute("insert into adm_registration(student,yr,receipt,amount) values('ST-101',2024,'REG-10',35000)")
    db.executemany("insert into receipts_demo(source,student,yr,amount) values(?,?,?,?)",
        [('PAY-10','ST-101',2024,50000),('NOT-MINE','ST-102',2024,1700),('OTHER-YEAR','ST-101',2025,1350)])

def main(root):
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1','-keyout',str(root/'key.pem'),'-out',str(root/'cert.pem')],check=True,capture_output=True)
    state=Snapshot()
    state.path=root/'auth.sqlite3'
    state.copy=root/'saved.sqlite3'
    users={'byc'+str(i):['Test','admin',None] for i in range(1,52)}
    staffpass=secrets.token_urlsafe(20)
    seeds={k:secrets.token_hex(48) for k in users}
    for uid in ('byc22','byc33','byc3'):seeds[uid]=isolated['verifier'](staffpass,secrets.token_bytes(16)).hex()
    def startup():
        with patch.dict(os.environ,{'MADAR_SCOPES':json.dumps(users)}):return isolated['Staff'](state.path,state,json.dumps(seeds))
    app=startup()
    with closing(sqlite3.connect(state.path)) as db,db:
        db.execute('update staff_login set temporary=0')
        seed_data(db)
    with run_local(root,state,app) as req:
        assert req(expected=303).location=='/login'
        assert req('/assets/tajawal-400.woff2').raw.startswith(b'wOF2')
        assert req('/assets/tajawal-700.woff2').raw.startswith(b'wOF2')
        tour=req('/campus/tour?utm_source=chatgpt.com').text
        assert tour.count('class="screen"')==17 and '/campus/tour/download' in tour
        assert req('/campus/tour/download').raw==source_path.with_name('campus-tour.html').read_bytes()
        assert '169,450' in req('/campus/student-sample').text
        assert '169,450' in req('/campus/student-sample?utm_source=chatgpt.com').text
        assert req('/campus/',expected=303).location=='/login'
        assert 'ST-956' in req('/campus/lecturer-sample').text
        req('/campus/student-sample',data={},expected=405)
        req(data={},origin='https://different.invalid',expected=403)
        req(data=[('op','login'),('op','login')],expected=400)
        print('PASS public samples, origin, duplicate fields')
        def csrf(text):return re.search(r'name="?csrf"? value="([a-f0-9]+)"',text)[1]
        sessions={}
        for uid in ('byc33','byc22','byc3'):
            employee=req('/login',data=dict(user=uid,password=staffpass),expected=303)
            page=req('/staff',employee.cookie).text
            assert ('id=campus' in page)==(uid!='byc3')
            sessions[uid]=employee.cookie,csrf(page)
        personal='isolated task '+secrets.token_hex(16)
        task_id=secrets.token_hex(16)
        for _ in range(2):req('/staff',sessions['byc33'][0],dict(action='add',ticket=task_id,title=personal,csrf=sessions['byc33'][1]),303)
        assert req('/staff',sessions['byc33'][0]).text.count(personal)==1
        assert personal not in req('/staff',sessions['byc22'][0]).text
        req('/staff',sessions['byc22'][0],dict(action='finish',ticket=task_id,csrf=sessions['byc22'][1]),404)
        def issue(uid,user,rev=0,op='issue',expected=200):
            ck,token=sessions[uid]
            result=req('/staff',ck,dict(action='campus',csrf=token,op=op,user=user,ticket=secrets.token_hex(16),rev=rev),expected)
            if expected==200:return re.search(r'<code [^>]+>([^<]+)</code>',result.text)[1]
        stu='ST-101-2024'
        lect='LE-111-2024'
        issue('byc33',lect,expected=400)
        issue('byc22',stu,expected=400)
        issue('byc3',stu,expected=403)
        issue('byc33','ST-103-2024',expected=400)
        issue('byc22','LE-111-2021',expected=400)
        first=issue('byc33',stu)
        issue('byc33',stu,expected=400)
        initial=issue('byc22',lect)
        assert first not in req('/staff',sessions['byc33'][0]).text
        assert first.encode() not in state.copy.read_bytes()
        print('PASS separate invitation authority, eligible users, no repeated display')
        stpass,lepass=secrets.token_urlsafe(20),secrets.token_urlsafe(20)
        def activation(user,token,new):
            return dict(op='activate',user=user,password=token,new=new,confirm=new)
        prefill=req('/login',data=dict(user=stu,password=first))
        assert 'تعيين كلمة المرور' in prefill.text and first not in prefill.text
        assert req(cookie=prefill.cookie,expected=303).location=='/login'
        req(data=activation(stu,first,'short'),expected=400)
        student=req(data=activation(stu,first,stpass),expected=303)
        assert student.location=='/campus'
        req(data=activation(stu,first,stpass),expected=401)
        teacher=req(data=activation(lect,initial,lepass),expected=303)
        sp=req(cookie=student.cookie).text
        tp=req(cookie=teacher.cookie).text
        assert 'Test &amp; Study' in sp and '84 / 100' in sp and '0 / 100' not in sp and '99 / 100' not in sp
        assert all(v in sp for v in ('169,450','35,000','PAY-10','REG-10','بانتظار الاعتماد'))
        assert all(v not in sp for v in ('ST-102','NOT-MINE','OTHER-YEAR','Other year','50.40%'))
        assert all(v not in tp for v in ('PAY-10','REG-10','84 / 100','Other teacher','Other year'))
        assert 'mark_ST-101' in req('/campus?lesson=1',teacher.cookie).text
        assert 'mark_ST-101' not in req('/campus?lesson=2',teacher.cookie).text
        assert 'ST-102' not in req('/campus?lesson=1',student.cookie).text
        print('PASS activation, session continuity, student, lecturer, year, tuition and grade isolation')
        def batch(lesson,**marks):
            return dict(op='mark',lesson=lesson,csrf=csrf(tp),ticket=secrets.token_hex(16),**{'mark_'+k:v for k,v in marks.items()})
        one={'ST-101':'حاضر'}
        data=batch(1,**one)
        req(cookie=student.cookie,data=dict(data,csrf=csrf(sp)),expected=403)
        req(cookie=teacher.cookie,data=dict(data,csrf=''),expected=403)
        for lesson in (2,3,4,5):req(cookie=teacher.cookie,data=batch(lesson,**one),expected=400)
        req(cookie=teacher.cookie,data=batch(1,**one,**{'ST-103':'غائب'}),expected=400)
        with closing(sqlite3.connect(state.path)) as db:
            assert not db.execute('select count(*) from study_mark').fetchone()[0]
        valid=batch(1,**one,**{'ST-102':'بعذر'})
        with concurrent.futures.ThreadPoolExecutor(4) as workers:
            results=list(workers.map(lambda _:req(cookie=teacher.cookie,data=valid,expected=None),range(4)))
        assert sorted(r.status for r in results)==[303,400,400,400]
        assert [r.location for r in results if r.status==303]==['/campus?lesson=1#l1']
        req(cookie=teacher.cookie,data=batch(1,**one),expected=400)
        assert 'محاضرة · حاضر' in req(cookie=student.cookie).text
        assert 'رُصد 2 من 2' in req('/campus?lesson=1',teacher.cookie).text
        with closing(sqlite3.connect(state.path)) as db,db:
            assert db.execute('select count(*) from study_log where actor=?',(lect,)).fetchone()[0]==2
            db.execute("update exam_trial set stage='approve' where course=2")
        sp=req(cookie=student.cookie).text
        assert '50.40%' in sp and '0 / 100' in sp
        print('PASS atomic class register, overlapping submissions, invalid roles, dates, exams and weighted zero')
        new=issue('byc33',stu,rev=2)
        assert req(cookie=student.cookie,expected=303).location=='/login'
        req(data=dict(op='login',user=stu,password=stpass),expected=401)
        with closing(sqlite3.connect(state.path)) as db,db:db.execute("update campus_login set expires=0 where code='ST-101'")
        req(data=activation(stu,new,stpass),expected=401)
        issue('byc33',stu,rev=3,op='revoke',expected=303)
        req(data=activation(stu,new,stpass),expected=401)
        req(cookie=teacher.cookie,data=dict(op='logout',csrf=csrf(tp)),expected=303)
        assert req(cookie=teacher.cookie,expected=303).location=='/login'
        for _ in range(6):req(data=dict(op='login',user=lect,password=secrets.token_urlsafe(24)),expected=401)
        req(data=dict(op='login',user=lect,password=lepass),expected=429)
        print('PASS reissue, expiry, revocation, login throttling and logout')
    # Reopen the last confirmed copy in a separate file and require fresh authentication.
    state.path=root/'restored.sqlite3'
    with closing(sqlite3.connect(state.copy)) as src,closing(sqlite3.connect(state.path)) as dst:src.backup(dst)
    restored=startup()
    with run_local(root,state,restored) as req:
        assert req(cookie=teacher.cookie,expected=303).location=='/login'
        again=req(data=dict(op='login',user=lect,password=lepass),expected=303)
        page=req('/campus?lesson=1',again.cookie).text
        assert 'رُصد 2 من 2' in page
        assert req(cookie=sessions['byc22'][0],expected=303).location=='/login'
        state.fail=True
        req(cookie=again.cookie,data=dict(batch(7,**one),csrf=csrf(page)),expected=503)
        req(cookie=again.cookie,expected=503)
        with closing(sqlite3.connect(state.copy)) as db:
            assert db.execute('select count(*) from study_mark').fetchone()[0]==2
        print('PASS local snapshot, restart, session isolation and failure handling')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:main(Path(tmp))
