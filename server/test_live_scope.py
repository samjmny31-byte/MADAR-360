import unittest,os,secrets,tempfile,threading,json
from pathlib import Path
import requests
import secure_scoped_r56x as server
from protection_r54 import tls_context
from init_r55b_demo import initialize
import institutional

class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    os.umask(0o077)
    cls.tmp=tempfile.TemporaryDirectory()
    root=Path(cls.tmp.name)
    pw={x+'-demo':secrets.token_urlsafe(24) for x in 'lecturer department student guardian audit control dean'.split()}
    initialize(root,pw)
    cls.auth=server.PortalAuth(root/'data/auth.sqlite3')
    pw['madar-admin']=secrets.token_urlsafe(24)
    institutional.provision(cls.auth,pw['madar-admin'])
    rd=lambda n:json.loads(Path(n+'_DEMO.json').read_text())
    tasks=server.Academic(root/'data/review.sqlite3',rd('PILOT_GRANTS_R53B'),connected_grants=rd('CONNECTED_GRANTS_R53C'),attendance_grants=rd('ATTENDANCE_GRANTS_R55'),grade_grants=rd('GRADE_GRANTS_R55B'))
    cls.tasks=tasks
    p=root/'tls/local-ca'
    cls.srv=server.make_secure_server(tasks,cls.auth,layout_admins=['madar-admin'],account_admins=['madar-admin'],ssl_context=tls_context(p/'cert.pem',p/'key.pem'))
    cls.addClassCleanup(cls.srv.server_close)
    threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    cls.addClassCleanup(cls.srv.shutdown)
    cls.url='https://127.0.0.1:'+str(cls.srv.server_port)
    for role,n in zip(['dean','dept','student','teacher','admin'],['dean-demo','department-demo','student-demo','lecturer-demo','madar-admin']):
        c=requests.Session();c.trust_env=False;c.verify=str(p/'ca.pem');c.headers.update(Origin=cls.url)
        r=c.post(cls.url+'/login',data={'user':n,'password':pw[n]},timeout=8)
        assert r.status_code==200 and '/login' not in r.url,(r.status_code,r.url)
        setattr(cls,role,c)
        cls.addClassCleanup(c.close)
 def get(self,c,path='/api/academic57'):
    r=c.get(self.url+path,timeout=6)
    self.assertEqual(r.status_code,200,r.text[:150])
    return r.json()
 def post(self,c,b,code=200,base='/api/academic57'):
    v=self.get(c,base)
    r=c.post(self.url+base+'/action',json={'revision':v['revision'],**b},headers={'X-Madar-Token':v['csrf']},timeout=8)
    self.assertEqual(r.status_code,code,r.text[:100])
    return r.json()
 def test_rights(self):
    self.assertEqual(self.student.get(self.url+'/api/academic57').status_code,403)
    self.assertEqual(self.dean.get(self.url+'/api/accounts56f').status_code,403)
    data=self.get(self.admin,'/api/accounts56f')
    self.assertEqual(len(data['positions']),45)
    self.assertEqual(sum(not x['active'] for x in data['accounts']),41)
    self.assertEqual(len(self.get(self.dept)['sections']),1)
    self.assertEqual(len(self.get(self.dean)['sections']),12)
 def test_scoped_summaries(self):
    for c in [self.dean,self.dept]:
        data=self.get(c)
        self.assertEqual({r['student'] for r in data['summaries']},{r['student'] for r in data['results']})
        self.assertIn('id="averages"',c.get(self.url+'/academic57').text)
        self.assertNotIn('points',str(data['summaries']))
 def test_scoped_academic_totals(self):
    for c,n in [(self.dean,12),(self.dept,1)]:
        data=self.get(c,'/api/reports56y?period=month&anchor=2024-03-04')
        self.assertEqual(data['comparison']['end'],'2024-02-29')
        self.assertEqual(data['academic']['الشعب المتاحة'],n)
        self.assertTrue(all(type(v)==int for v in data['academic'].values()))
        page=c.get(self.url+'/reports56y?period=month&anchor=2024-03-04')
        self.assertIn('2024-02-29',page.text)
        self.assertIn('المتابعة الأكاديمية',page.text)
    self.assertIsNone(self.get(self.admin,'/api/reports56y')['academic'])
    self.assertEqual(self.dept.get(self.url+'/api/reports56y?period=unknown').status_code,409)
 def test_reports(self):
    for c in [self.dean,self.dept,self.admin]:
        self.assertIn('current',self.get(c,'/api/reports56y?period=month&anchor=2025-02-01'))
        self.assertEqual(c.get(self.url+'/reports56y').status_code,200)
    self.assertEqual(self.student.get(self.url+'/api/reports56y').status_code,403)
 def test_flow(self):
    b=dict(op='propose',section='PLT-SEC-1',date='2025-02-12',start='09:00',end='10:00',reason='Test')
    self.post(self.dept,b|{'date':'2025-03-01'},409)
    self.post(self.dept,b|{'section':'PLT-SEC-2'},403)
    self.post(self.dept,b|{'revision':-1},409)
    i=self.post(self.dept,b)['id']
    choice=dict(op='approve',id=i,reason='Reviewed')
    self.post(self.dept,choice,403)
    self.post(self.dean,choice)
    self.post(self.dept,b,409)
    route='/api/campus57b'
    events=self.get(self.teacher,route)['events']
    event=next(x for x in events if x['id']==i)
    self.assertTrue(event['canSubmit'])
    self.assertIn(i,[x['id'] for x in self.get(self.student,route)['events']])
    import learning_exam_policy_r53b as exam
    marks=[dict(enrollment=x['enrollment'],mark=next(iter(exam.MARKS))) for x in event['roster']]
    aid=self.post(self.teacher,dict(op='submit',meeting=i,reason='test',marks=marks),base=route)['id']
    self.post(self.dept,dict(op='approve',id=aid,reason='ok'),base=route)
    event=next(x for x in self.get(self.student,route)['events'] if x['id']==i)
    self.assertEqual(len(event['attendance']),1)
 def test_12_program_isolation(self):
    from programs import DEPTS
    for a,name in DEPTS.items():
        view=self.tasks.academic(a)
        self.assertEqual([c['program'] for c in view['courses']],[name])
        self.assertEqual(len(view['sections']),1)
        self.assertEqual([x['program'] for x in self.tasks.learning(a)['sections']],[name])
 def test_load(self):
    from concurrent.futures import ThreadPoolExecutor
    from time import perf_counter
    def read_once(i):
        start=perf_counter()
        data=self.tasks.academic('BYC-A-010')
        self.assertEqual(len(data['sections']),12)
        return 1000*(perf_counter()-start)
    with ThreadPoolExecutor(8) as pool:
        times=sorted(pool.map(read_once,range(100)))
    print('local academic 100 reads, 8 threads; median %.1f ms; p95 %.1f ms'%(times[49],times[94]))
