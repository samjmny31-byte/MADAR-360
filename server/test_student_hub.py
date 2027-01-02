"""End-to-end checks over local HTTPS only. All identities and records are synthetic."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from test_campus import Snapshot, isolated, run_local, seed_data
import student_hub as hub


class Services(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1',
                        '-keyout',str(cls.root/'key.pem'),'-out',str(cls.root/'cert.pem')],
                       check=True,capture_output=True)
        cls.seed={f'byc{i}':secrets.token_hex(48) for i in range(1,52)}
        cls.roles={k:['Test','admin',None] for k in cls.seed}
        cls.passwd=secrets.token_urlsafe(21)
        cls.proof=isolated['verifier'](cls.passwd,secrets.token_bytes(16))
        cls.seed['byc34']=cls.proof.hex()

    def setUp(self):
        self.state=Snapshot()
        self.state.path=self.root/(self._testMethodName+'.sqlite')
        self.state.copy=self.root/(self._testMethodName+'.copy')
        with patch.dict(os.environ,{'MADAR_SCOPES':json.dumps(self.roles)}):
            self.app=isolated['Staff'](self.state.path,self.state,json.dumps(self.seed))
        with closing(sqlite3.connect(self.state.path)) as db,db:
            db.execute('update staff_login set temporary=0')
            seed_data(db)
            db.execute('delete from study_score where course=1')
            db.execute("update exam_trial set stage='draft',rev=1 where course=1")
            for code in ('ST-101','ST-102','LE-111','LE-222'):
                db.execute("insert into campus_login values(?,2024,?,'active',0,2)",(code,self.proof))
        self.cookies={}
        self.csrf={}
        for user in self.roles:
            key=secrets.token_hex(24)
            self.csrf[user]=secrets.token_hex(24)
            self.app.tokens[key]=(user,time.monotonic()+900,self.csrf[user])
            self.cookies[user]='__Host-staff='+key
        server=run_local(self.root,self.state,self.app)
        self.req=server.__enter__()
        self.addCleanup(server.__exit__,None,None,None)

    def get(self,n,query='',expected=200):
        return self.req(hub.PRIVATE+query,self.cookies['byc'+str(n)],expected=expected).text

    def post(self,n,status=303,path=hub.PRIVATE,**data):
        u='byc'+str(n)
        data.setdefault('csrf',self.csrf[u])
        data.setdefault('ticket',secrets.token_hex(16))
        return self.req(path,self.cookies[u],data,status)

    def set_term(self,yr=2024,rev=0,**kw):
        return self.post(22,action='period',view='period',op='set',choice=f'{yr}-1',rev=rev,confirm=1,**kw)

    def plan(self,status=303,view='current'):
        return self.post(34,status,action='grades',view=view,course=1,op='plan',rev=1,
                         label1='عملي',max1=30,label2='نهائي',max2=70,label3='',max3='')

    def exam(self,n,op,rev,status=303,**kw):
        return self.post(n,status,'/staff',action='exams',op=op,course=1,rev=rev,**kw)

    def portal(self,code):
        res=self.req(data=dict(op='login',user=code+'-2024',password=self.passwd,focus=1),expected=303)
        self.assertEqual(res.location,'/campus?lesson=1#l1')
        return res.cookie

    def test_public(self):
        page=self.req(hub.PUBLIC+'/?utm_source=chatgpt.com').text
        self.assertEqual(page.count('class="service"'),8)
        self.assertIn('data:image/svg+xml;base64,',page)
        self.assertIn('/assets/tajawal-400.woff2',page)
        entry=self.req('/campus?lesson=1',expected=303)
        self.assertEqual(entry.location,'/login?lesson=1')
        self.assertIn('name="focus" value="1"',self.req(entry.location).text)
        self.assertEqual(self.req('/campus',expected=303).location,'/login')
        for view in hub.SAMPLE_MODES:
            html=self.req(hub.PUBLIC+'?view='+view,self.cookies['byc34']).text
            self.assertNotIn('ST-101',html)
            self.assertNotRegex(html,r'''(?i)<form\b[^>]*\bmethod\s*=\s*["']?post\b''')
            self.assertIn('data-print',html)
            self.assertIn(hub.SERVICES[view][1],html)
        self.assertIn('90.0%',self.req(hub.PUBLIC+'?view=success').text)
        threshold=self.req(hub.PUBLIC+'?view=success&threshold=80').text
        self.assertIn('حد النجاح لهذا العرض 80 من 100',threshold)
        self.assertIn('class="courseLink"',threshold)
        self.assertIn('60.0%',threshold)
        self.assertEqual(self.req(hub.PUBLIC+'?view=semester').text.count('<details data-report>'),6)
        self.assertIn('ST-908',self.req(hub.PUBLIC+'?view=missing').text)
        self.assertNotIn('ST-905',self.req(hub.PUBLIC+'?view=missing').text)
        html=self.req(hub.PUBLIC+'?'+urlencode(dict(q='الدرجات الناقصه'))).text
        self.assertEqual(html.count('class="service"'),1)
        self.assertIn('view=missing',html)
        self.assertNotIn('<script>0</script>',self.req(hub.PUBLIC+'?q=%3Cscript%3E0%3C/script%3E').text)
        self.req(hub.PUBLIC+'?view=success&view=details',expected=400)
        self.req(hub.PUBLIC+'?view=period',expected=403)
        self.req(hub.PUBLIC,data={'view':'lectures'},expected=405)

    def test_role_menu(self):
        self.assertEqual(self.req(hub.PRIVATE,expected=303).location,'/login')
        for n in range(1,52):
            u=f'byc{n}'
            if n not in (2,22,33,34):
                self.get(n,expected=403)
                continue
            menu=self.get(n)
            self.assertIn('href="/staff/services"',self.req('/staff',self.cookies[u]).text)
            for view in hub.SERVICES:
                allowed=view in hub.permitted(u,False)
                target='/staff#'+hub.REDIRECTS[view] if view in hub.REDIRECTS else hub.PRIVATE+'?view='+view
                self.assertEqual('href="'+target+'"' in menu,allowed)
                content=self.get(n,'?view='+view,(303 if view in hub.REDIRECTS else 200) if allowed else 403)
                if allowed and view=='access':self.assertIn('method="post" action="/staff"',content)
        self.assertNotIn('Test &amp; Study',self.get(2,'?view=details&course=1'))
        self.post(2,403,action='grades',op='plan',view='current')
        self.post(34,403,action='grades',op='plan',view='current',csrf='expired')
        self.post(22,403,action='grades',op='batch',view='lectures')
        with closing(sqlite3.connect(self.state.path)) as db,db:
            db.execute("update staff_login set temporary=1 where uid='byc34'")
        self.get(34,expected=403)
        self.req(hub.PRIVATE,self.cookies['byc33'],data=[('action','grades'),('action','period')],expected=400)

    def test_period_and_login(self):
        self.plan(400)
        self.set_term()
        self.set_term(2025,0,status=400)
        self.set_term(2025,1)
        self.set_term(2024,2,status=400)
        self.plan(400)
        self.plan(view='past')
        staff=self.req('/login',data={'user':'byc34','password':self.passwd},expected=303)
        self.assertIn('رصد الفصول السابقة',self.req(hub.PRIVATE,staff.cookie).text)
        self.assertIn('g_ST-101_1',self.req(hub.PRIVATE+'?view=past&course=1',staff.cookie).text)
        self.get(34,expected=303)

    def test_full_grade_cycle(self):
        student=self.portal('ST-101')
        self.set_term()
        self.assertIn('name="label1"',self.get(34,'?view=current&course=1'))
        self.plan()
        self.assertIn('g_ST-101_1',self.get(34,'?view=current&course=1'))
        self.post(34,400,'/staff',action='study',op='score',course=1,student='ST-101',score=70)
        batch=dict(action='grades',view='current',course=1,rev=2,op='batch',ticket=secrets.token_hex(16))
        marks={'g_ST-101_1':18,'g_ST-101_2':60,'g_ST-102_1':0,'g_ST-102_2':0}
        self.post(34,400,**batch,**dict(marks,**{'g_ST-102_2':''}))
        self.assertIn('ST-101',self.get(34,'?view=missing&course=1'))
        self.post(34,**batch,**marks)
        self.post(34,400,**batch,**marks)
        self.assertNotIn('ST-101',self.get(34,'?view=missing&course=1'))
        self.assertNotIn('78 / 100',self.req(cookie=student).text)
        self.exam(34,'submit',3)
        self.assertIn('78 / 100',self.get(2,'?view=details&course=1'))
        self.exam(2,'return',4,note='راجع العملي')
        self.exam(34,'correct',5,400,student='ST-101',score='82',note='اختبار')
        self.post(34,action='grades',op='correct',course=1,rev=5,student='ST-101',view='current',
                  note='مراجعة ورقة العملي',**{'g_ST-101_1':22,'g_ST-101_2':60})
        self.assertIn('مراجعة ورقة العملي',self.get(34,'?view=details&course=1'))
        self.exam(34,'submit',6)
        self.assertNotIn('82 / 100',self.req(cookie=student).text)
        def total(value):
            with closing(sqlite3.connect(self.state.path)) as db,db:
                db.execute("update study_score set score=? where course=1 and student='ST-101'",(value,))
        total(90)
        self.exam(2,'approve',7,400)
        total(82)
        self.exam(2,'approve',7)
        own=self.req('/campus?lesson=1',student).text
        for label in ('id="l1"','82 / 100','22 / 30','60 / 70'):self.assertIn(label,own)
        self.assertNotIn('ST-102',own)
        self.assertNotIn('22 / 30',self.req(cookie=self.portal('ST-102')).text)
        self.assertIn('50.0%',self.get(2,'?view=success&course=1&threshold=50'))
        self.assertNotIn('g_ST-101_1',self.get(34,'?view=current&course=1'))
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertTrue(hub.hub_grades.complete(db,1))
            self.assertEqual(hub.hub_grades.student_parts(db,1,'ST-101'),[('عملي',22,30),('نهائي',60,70)])

    def test_lecturer(self):
        teacher=self.portal('LE-111')
        student=self.portal('ST-101')
        def submit(cookie,lesson,status):
            content=self.req(cookie=cookie).text
            token=re.search('name="csrf" value="([^"]+)"',content)[1]
            return self.req(cookie=cookie,data=dict(csrf=token,op='lecture_open',lesson=lesson,
                rev=0,ticket=secrets.token_hex(16)),expected=status)
        with patch('hub_lectures._now',return_value='2024-09-01 09:20:00'),patch.dict(os.environ,{'RENDER_EXTERNAL_HOSTNAME':'sample.onrender.com'}):
            self.assertIn('lecture_open',self.req(cookie=teacher).text)
            submit(student,1,403)
            submit(self.portal('LE-222'),1,400)
            submit(teacher,1,303)
            submit(teacher,1,400)
            text=self.req('/campus?lesson=1',teacher).text
            self.assertIn('https://sample.onrender.com/campus?lesson=1#l1',text)
            self.assertIn('lecture_close',text)
            self.assertIn('الجلسة مفتوحة',self.req(cookie=student).text)
            self.assertIn('رمز رابط المحاضرة',self.get(22,'?view=lectures&yr=2024&term=1'))
            self.post(22,action='lecture',view='lectures',op='close',lesson=1,rev=1)
            self.assertNotIn('رمز رابط المحاضرة',self.req(cookie=teacher).text)
            self.assertIn('الجلسة مغلقة',self.req(cookie=student).text)
            with closing(sqlite3.connect(self.state.copy)) as db:
                self.assertEqual(db.execute('select count(*) from study_mark').fetchone()[0],0)
                self.assertEqual(db.execute('select count(*) from hub_lecture_log').fetchone()[0],2)

    def test_durability_failure(self):
        self.state.fail=True
        self.set_term(status=503)
        self.assertTrue(self.app.failed)
        self.assertEqual(self.req(hub.PRIVATE,self.cookies['byc34'],expected=303).location,'/login')
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertEqual(hub.current(db),(None,0))


if __name__=='__main__':
    unittest.main()
