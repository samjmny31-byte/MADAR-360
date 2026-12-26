import os,sys,tempfile,unittest,threading,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import requests
import secure_scoped_r56x as server
from init_r55b_demo import initialize
from protection_r54 import tls_context
from scoped_grades_r55b import GradeCampus
from scoped_finance_r51c import MAKER,REVIEWER
from scoped_tasks_r46 import MAIN
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name);os.umask(0o077);cls.pw={n+'-demo':'Synthetic-R56W-'+n+'-password' for n in ('lecturer','department','student','guardian','audit','control','dean')};initialize(cls.root,cls.pw)
  cls.auth=server.PortalAuth(cls.root/'data/auth.sqlite3');cls.p='Synthetic-Custody-Test-Password'
  for n,a in [('maker-test',MAKER),('review-test',REVIEWER),('support-test','BYC-A-007'),('facility-test','BYC-A-008')]:cls.auth.create_bound(n,cls.p,a)
  rd=lambda n:json.loads(Path(n).read_text());cls.tasks=GradeCampus(cls.root/'data/review.sqlite3',rd('PILOT_GRANTS_R53B_DEMO.json'),connected_grants=rd('CONNECTED_GRANTS_R53C_DEMO.json'),attendance_grants=rd('ATTENDANCE_GRANTS_R55_DEMO.json'),grade_grants=rd('GRADE_GRANTS_R55B_DEMO.json'))
  cls.src='PLT-ASSET-DEMO-001';cls.period=cls.tasks.finance(MAKER)['periods'][0]['id']
  j=cls.tasks.finance_action(MAKER,{'action':'receiptLinked','source':'PLT-REC-ASSET-001','period':cls.period,'date':'2025-01-01','reference':'PLT-SUPPLY-ASSET-001'})['journals'][-1]
  cls.tasks.finance_action(REVIEWER,{'action':'linkedApprove','id':j['id'],'etag':j['etag'],'reason':'Synthetic receipt'})
  j=cls.tasks.finance_action(MAKER,{'action':'capitalize','source':cls.src,'period':cls.period,'date':'2025-01-01','reference':'PLT-CUSTODY-CAP'})['journals'][-1]
  cls.tasks.finance_action(REVIEWER,{'action':'operationsApprove','id':j['id'],'etag':j['etag'],'reason':'Synthetic capitalization'})
  p=cls.root/'tls/local-ca';cls.ca=str(p/'ca.pem');cls.srv=server.make_secure_server(cls.tasks,cls.auth,ssl_context=tls_context(p/'cert.pem',p/'key.pem'));cls.th=threading.Thread(target=cls.srv.serve_forever);cls.th.start();cls.url=f'https://127.0.0.1:{cls.srv.server_port}';cls.clients=[]
  for x,n,pw in [('maker','maker-test',cls.p),('review','review-test',cls.p),('old','support-test',cls.p),('new','facility-test',cls.p),('foreign','dean-demo',cls.pw['dean-demo'])]:setattr(cls,x,cls.login(n,pw))
 @classmethod
 def login(cls,n,p):
  c=requests.Session();c.trust_env=False;c.verify=cls.ca;cls.clients.append(c);r=c.post(cls.url+'/login',data={'user':n,'password':p},headers={'Origin':cls.url},allow_redirects=False,timeout=10);assert r.status_code==303,r.text;return c
 @classmethod
 def tearDownClass(cls):
  for c in cls.clients:c.close()
  cls.srv.shutdown();cls.srv.server_close();cls.th.join();cls.tmp.cleanup()
 def read(self,c):
  r=c.get(self.url+'/api/custody56w',timeout=10);self.assertEqual(r.status_code,200,r.text);return r.json()
 def rec(self,c):return self.read(c)['records'][0]
 def act(self,c,op,rev=None,token=None,origin=None):
  return c.post(self.url+'/api/custody56w/action',json={'id':self.src,'revision':self.rec(self.maker)['revision'] if rev is None else rev,'op':op,'note':'Synthetic handover'},headers={'Origin':origin or self.url,'X-Madar-Token':self.read(c)['csrf'] if token is None else token},timeout=10)
 def ok(self,c,op,rev=None):
  r=self.act(c,op,rev);self.assertEqual(r.status_code,200,r.text);return r.json()
 def test_01_scope(self):
  self.assertEqual(self.foreign.get(self.url+'/api/custody56w').status_code,403)
  self.assertEqual(self.foreign.get(self.url+'/custody56w').status_code,403)
  self.assertEqual(self.read(self.new)['records'],[])
  self.assertNotIn('cost',self.rec(self.old));self.assertIn('cost',self.rec(self.maker))
  self.assertEqual(self.act(self.review,'request').status_code,403)
  self.assertEqual(self.act(self.maker,'request',token='wrong').status_code,403)
  self.assertEqual(self.act(self.maker,'request',origin='https://other.invalid').status_code,403)
 def test_02_handover(self):
  before=self.tasks.store.bootstrap()[1][MAIN];original=before['r15Assets'];financial=before['r13'];book=self.tasks.finance(MAKER)['operations']['assets'][0]['book']
  req=self.ok(self.maker,'request');self.assertEqual(self.act(self.new,'accept').status_code,403);self.assertEqual(self.rec(self.old)['holder'],'BYC-A-007')
  self.ok(self.old,'release');self.assertEqual(self.act(self.old,'accept').status_code,403)
  self.ok(self.new,'accept');self.assertEqual(self.read(self.old)['records'],[]);self.assertEqual(self.rec(self.new)['holder'],'BYC-A-008')
  self.assertEqual(self.rec(self.maker)['transfers'],1)
  after=self.tasks.store.bootstrap()[1][MAIN];self.assertEqual(after['r15Assets'],original);self.assertEqual(after['r13'],financial);self.assertEqual(self.tasks.finance(MAKER)['operations']['assets'][0]['book'],book);self.assertTrue(self.auth.verify()[0])
  self.assertEqual(self.act(self.maker,'request',rev=req['revision']).status_code,409)
 def test_03_cancel(self):
  self.ok(self.maker,'request');self.ok(self.new,'release');self.ok(self.old,'cancel');self.assertEqual(self.rec(self.new)['holder'],'BYC-A-008');self.assertEqual(self.read(self.old)['records'],[])
 def test_04_inactive(self):
  self.ok(self.maker,'request');self.ok(self.new,'release')
  with self.auth.connect() as c:c.execute("UPDATE accounts SET active=0 WHERE name='support-test'")
  try:
   self.assertNotIn('accept',self.rec(self.maker)['ops']);self.assertEqual(self.act(self.old,'accept',token='unbound').status_code,401)
  finally:
   with self.auth.connect() as c:c.execute("UPDATE accounts SET active=1 WHERE name='support-test'")
  self.ok(self.maker,'cancel')
 def test_05_concurrent(self):
  rev=self.rec(self.maker)['revision'];token=self.read(self.maker)['csrf'];other=requests.Session();other.trust_env=False;other.verify=self.ca;other.cookies.update(self.maker.cookies);self.clients.append(other)
  with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda c:self.act(c,'request',rev,token).status_code,[self.maker,other]))
  self.assertEqual(sorted(results),[200,409]);self.ok(self.maker,'cancel')
 def test_06_depreciation(self):
  j=self.tasks.finance_action(MAKER,{'action':'depreciate','source':self.src,'period':self.period,'date':'2025-12-31','reference':'PLT-CUSTODY-DEP'})['journals'][-1]
  v=self.tasks.finance_action(REVIEWER,{'action':'operationsApprove','id':j['id'],'etag':j['etag'],'reason':'Synthetic depreciation'})
  self.assertEqual(v['operations']['assets'][0]['book'],8700000);self.assertEqual(self.rec(self.maker)['holder'],'BYC-A-008')
if __name__=='__main__':unittest.main(verbosity=2)
