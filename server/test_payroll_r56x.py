import os,sys,tempfile,unittest,threading,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import requests
import secure_scoped_r56x as server
import payroll_r56x as pay
from init_r55b_demo import initialize
from protection_r54 import tls_context
from scoped_grades_r55b import GradeCampus
from scoped_tasks_r46 import MAIN
class Fixture:
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name);os.umask(0o077);cls.pw={n+'-demo':'Synthetic-R56X-'+n+'-password' for n in ('lecturer','department','student','guardian','audit','control','dean')};initialize(cls.root,cls.pw)
  cls.auth=server.PortalAuth(cls.root/'data/auth.sqlite3');cls.p='Synthetic-Payroll-Test-Password'
  for n,a in [('pay-test',pay.MAKER),('review-test',pay.REVIEWER),('account-test',pay.ACCOUNTING),('support-test','BYC-A-007'),('facility-test','BYC-A-008')]:cls.auth.create_bound(n,cls.p,a)
  rd=lambda n:json.loads(Path(n).read_text());cls.tasks=GradeCampus(cls.root/'data/review.sqlite3',rd('PILOT_GRANTS_R53B_DEMO.json'),connected_grants=rd('CONNECTED_GRANTS_R53C_DEMO.json'),attendance_grants=rd('ATTENDANCE_GRANTS_R55_DEMO.json'),grade_grants=rd('GRADE_GRANTS_R55B_DEMO.json'))
  cls.period=cls.tasks.finance(pay.ACCOUNTING)['periods'][0]['id'];p=cls.root/'tls/local-ca';cls.ca=str(p/'ca.pem');cls.srv=server.make_secure_server(cls.tasks,cls.auth,ssl_context=tls_context(p/'cert.pem',p/'key.pem'));cls.th=threading.Thread(target=cls.srv.serve_forever);cls.th.start();cls.url=f'https://127.0.0.1:{cls.srv.server_port}';cls.clients=[]
  for x,n,pw in [('maker','pay-test',cls.p),('review','review-test',cls.p),('account','account-test',cls.p),('foreign','dean-demo',cls.pw['dean-demo'])]:setattr(cls,x,cls.login(n,pw))
 @classmethod
 def login(cls,n,p):
  c=requests.Session();c.trust_env=False;c.verify=cls.ca;cls.clients.append(c);r=c.post(cls.url+'/login',data={'user':n,'password':p},headers={'Origin':cls.url},allow_redirects=False,timeout=10);assert r.status_code==303,r.text;return c
 @classmethod
 def tearDownClass(cls):
  for c in cls.clients:c.close()
  cls.srv.shutdown();cls.srv.server_close();cls.th.join();cls.tmp.cleanup()
 def get(self,c):
  r=c.get(self.url+'/api/payroll56x',timeout=10);self.assertEqual(r.status_code,200,r.text);return r.json()
 def post(self,c,b,token=None,origin=None):
  return c.post(self.url+'/api/payroll56x/action',json=b,headers={'Origin':origin or self.url,'X-Madar-Token':self.get(c)['csrf'] if token is None else token},timeout=10)
 def payload(self,month='2025-01',ref='PLT-PAY-001',**kw):
  return dict({'op':'submit','assignment':'BYC-A-007','period':self.period,'month':month,'base':10000000,'add':500000,'ded':200000,'reference':ref,'note':'Synthetic payroll evidence'},**kw)
 def submit(self,**kw):
  r=self.post(self.maker,self.payload(**kw));self.assertEqual(r.status_code,200,r.text);return r.json()
 def decision(self,c,r,op='approve'):
  return self.post(c,{'op':op,'id':r['id'],'revision':r['revision'],'note':'Synthetic review'})
class Tests(Fixture, unittest.TestCase):
 def test_01_scope(self):
  self.assertEqual(self.foreign.get(self.url+'/api/payroll56x').status_code,403)
  self.assertEqual(self.foreign.get(self.url+'/payroll56x').status_code,403)
  self.assertEqual(self.post(self.account,self.payload()).status_code,403)
  self.assertEqual(self.post(self.review,self.payload()).status_code,403)
  self.assertEqual(self.post(self.maker,self.payload(),token='bad').status_code,403)
  self.assertEqual(self.post(self.maker,self.payload(),origin='https://wrong.invalid').status_code,403)
  self.assertIn('payroll56x',self.maker.get(self.url+'/dashboard').text)
  self.assertEqual(self.maker.get(self.url+'/payroll56x.css').status_code,200)
  self.assertEqual(self.maker.get(self.url+'/payroll56x.js').status_code,200)
  self.assertEqual(self.foreign.get(self.url+'/payroll56x.css').status_code,403)
 def test_02_approval(self):
  before=self.tasks.store.bootstrap()[1][MAIN];r=self.submit();self.assertEqual(self.get(self.account)['rows'],[])
  row=self.get(self.review)['rows'][0];self.assertEqual((row['gross'],row['net']),(10500000,10300000))
  self.assertEqual(self.decision(self.maker,r).status_code,403);self.assertEqual(self.decision(self.account,r).status_code,403)
  self.assertEqual(self.decision(self.review,r).status_code,200);self.assertEqual(self.decision(self.review,r).status_code,409)
  self.assertEqual(self.get(self.account)['rows'][0]['status'],'approved');after=self.tasks.store.bootstrap()[1][MAIN]
  self.assertEqual(before['r13'],after['r13']);self.assertEqual(before['records'],after['records']);self.assertTrue(self.auth.verify()[0])
 def test_03_invalid_duplicate(self):
  self.assertEqual(self.post(self.maker,self.payload(ref='PLT-PAY-NEW')).status_code,409)
  for b in [self.payload(month='2025-02',ded=999999999),self.payload(month='2025-02',base=True),self.payload(month='2025-02',reference='not-pilot'),self.payload(month='2025-13'),self.payload(month='2024-01')]:self.assertIn(self.post(self.maker,b).status_code,(400,409))
  self.assertEqual(self.post(self.maker,self.payload(month='2025-02',assignment=pay.MAKER)).status_code,403)
 def test_04_cancel_reject(self):
  r=self.submit(month='2025-02',ref='PLT-PAY-002');self.assertEqual(self.decision(self.maker,r,'cancel').status_code,200)
  r=self.submit(month='2025-02',ref='PLT-PAY-002');self.assertEqual(self.decision(self.review,r,'reject').status_code,200)
  self.assertEqual(len(self.get(self.account)['rows']),1)
 def test_05_concurrent(self):
  b=self.payload(month='2025-03',ref='PLT-PAY-003');token=self.get(self.maker)['csrf'];other=requests.Session();other.trust_env=False;other.verify=self.ca;other.cookies.update(self.maker.cookies);self.clients.append(other)
  with ThreadPoolExecutor(2) as pool:codes=list(pool.map(lambda c:self.post(c,b,token).status_code,[self.maker,other]))
  self.assertEqual(sorted(codes),[200,409])
 def test_06_inactive(self):
  r=self.submit(month='2025-04',ref='PLT-PAY-004');
  with self.auth.connect() as c:c.execute("UPDATE accounts SET active=0 WHERE name='support-test'")
  try:self.assertEqual(self.decision(self.review,r).status_code,403)
  finally:
   with self.auth.connect() as c:c.execute("UPDATE accounts SET active=1 WHERE name='support-test'")
  self.assertEqual(self.decision(self.review,r).status_code,200)
 def test_07_shared_person_denied(self):
  from unittest.mock import patch
  r=self.submit(month='2025-07',ref='PLT-PAY-007')
  self.assertEqual(self.decision(self.review,r).status_code,200)
  same=pay.ASSIGNMENTS[pay.MAKER]['person']
  with patch.dict(pay.ASSIGNMENTS[pay.ACCOUNTING],person=same):
   self.assertFalse(self.get(self.account)['separatePreparers'])
   self.assertEqual(self.post(self.account,dict(op='accrue',id=r['id'],revision=2)).status_code,403)
 def test_08_no_zero_journal(self):
  r=self.submit(month='2025-06',ref='PLT-PAY-006',ded=10500000)
  self.assertEqual(self.decision(self.review,r).status_code,200)
  self.assertEqual(self.post(self.account,dict(op='accrue',id=r['id'],revision=2)).status_code,409)
class Accrual(Fixture,unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from unittest.mock import patch
  scope=patch.dict(pay.ASSIGNMENTS[pay.ACCOUNTING],person=pay.ASSIGNMENTS['BYC-A-012']['person'])
  scope.start()
  cls.addClassCleanup(scope.stop)
  super().setUpClass()
 def test_accrual(self):
  r=self.submit(month='2025-05',ref='PLT-PAY-005')
  entry=dict(op='accrue',id=r['id'],revision=2)
  self.assertEqual(self.post(self.account,entry).status_code,404)
  self.assertEqual(self.decision(self.review,r).status_code,200)
  for c in [self.review,self.maker]:
   self.assertEqual(self.post(c,entry).status_code,403)
  self.assertEqual(self.post(self.account,entry|dict(revision=1)).status_code,409)
  self.assertEqual(self.post(self.account,entry|dict(amount=1)).status_code,400)
  def journal():
   data=self.review.get(self.url+'/api/finance').json()
   return next(j for j in data['journals'] if j.get('payroll')==r['id'] and j['status']!='rejected')
  def decide(c,j,op):
   return c.post(self.url+'/api/finance/action',json=dict(action=op,id=j['id'],etag=j['etag'],reason='trial'),
      headers={'Origin':self.url,'X-Madar-Token':self.get(c)['csrf']},timeout=10)
  result=self.post(self.account,entry)
  self.assertEqual(result.status_code,200,result.text[:150])
  j=journal()
  self.assertEqual((j['status'],j['amount'],j['date']),('pending',10300000,'2025-05-31'))
  self.assertEqual(self.post(self.account,entry).status_code,409)
  self.assertEqual(decide(self.account,j,'approve').status_code,403)
  self.assertEqual(decide(self.review,j,'reject').status_code,200)
  self.assertEqual(self.post(self.account,entry).status_code,409)
  entry['retry']=self.get(self.account)['rows'][0]['retry']
  self.assertEqual(entry['retry'],j['id'])
  self.assertEqual(self.post(self.account,entry).status_code,200)
  j=journal()
  self.assertEqual(decide(self.review,j,'approve').status_code,200)
  self.assertEqual(journal()['status'],'posted')
  self.assertEqual(self.post(self.account,entry).status_code,409)
  totals=self.tasks.finance(pay.ACCOUNTING)['balances']
  self.assertEqual(totals['مصروف الرواتب'],10300000)
  self.assertEqual(totals['مستحقات الموظفين'],-10300000)
  self.assertEqual(next(x for x in self.get(self.account)['rows'] if x['id']==r['id'])['accrual'],'posted')
if __name__=='__main__':unittest.main(verbosity=2)
