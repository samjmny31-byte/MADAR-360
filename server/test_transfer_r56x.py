import os,sys,tempfile,unittest,threading,uuid,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import requests
import secure_scoped_r56x as server
from init_r55b_demo import initialize
from protection_r54 import tls_context
from scoped_grades_r55b import GradeCampus
import workflow_r55h as wf
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name);os.umask(0o077);cls.pw={n+'-demo':'Synthetic-R56V-'+n+'-password' for n in ('lecturer','department','student','guardian','audit','control','dean')};initialize(cls.root,cls.pw)
  cls.auth=server.PortalAuth(cls.root/'data/auth.sqlite3')
  cls.p='Synthetic-Transfer-Test-Password'
  for n,a in [('old-test','BYC-A-011'),('new-test','BYC-A-012'),('dev-test','BYC-A-037'),('foreign-test','BYC-A-005')]:cls.auth.create_bound(n,cls.p,a)
  rd=lambda n:json.loads(Path(n).read_text());cls.tasks=GradeCampus(cls.root/'data/review.sqlite3',rd('PILOT_GRANTS_R53B_DEMO.json'),connected_grants=rd('CONNECTED_GRANTS_R53C_DEMO.json'),attendance_grants=rd('ATTENDANCE_GRANTS_R55_DEMO.json'),grade_grants=rd('GRADE_GRANTS_R55B_DEMO.json'))
  cls.grants={'BYC-A-010':['BYC-A-011','BYC-A-012']}
  p=cls.root/'tls/local-ca';cls.ca=str(p/'ca.pem');cls.srv=server.make_secure_server(cls.tasks,cls.auth,ssl_context=tls_context(p/'cert.pem',p/'key.pem'),supervision_grants=cls.grants,layout_admins=['dev-test'],account_admins=['dev-test']);cls.th=threading.Thread(target=cls.srv.serve_forever);cls.th.start();cls.url=f'https://127.0.0.1:{cls.srv.server_port}';cls.clients=[]
  cls.lead=cls.login('dean-demo',cls.pw['dean-demo']);cls.old=cls.login('old-test',cls.p);cls.new=cls.login('new-test',cls.p);cls.dev=cls.login('dev-test',cls.p);cls.foreign=cls.login('foreign-test',cls.p)
 @classmethod
 def login(cls,n,p):
  c=requests.Session();c.trust_env=False;c.verify=cls.ca;cls.clients.append(c);r=c.post(cls.url+'/login',data={'user':n,'password':p},headers={'Origin':cls.url},allow_redirects=False,timeout=10);assert r.status_code==303,r.text;return c
 @classmethod
 def tearDownClass(cls):
  for c in cls.clients:c.close()
  cls.srv.shutdown();cls.srv.server_close();cls.th.join();cls.tmp.cleanup()
 def create(self):
  return wf.change(self.tasks,'BYC-A-010',self.grants,{'op':'create','id':str(uuid.uuid4()),'assignee':'BYC-A-011','unit':'M007','title':'Synthetic task','details':'Institutional work','due':'2026-12-10','priority':'normal'})
 def read(self,c):return c.get(self.url+'/api/transfer56v',timeout=8).json()
 def act(self,c,r,**kw):
  token=kw.pop('token',None);origin=kw.pop('origin',self.url)
  b={'id':r['id'],'revision':r['revision'],'target':'BYC-A-012','reason':'Synthetic reassignment',**kw}
  return c.post(self.url+'/api/transfer56v/action',json=b,headers={'Origin':origin,'X-Madar-Token':token if token is not None else self.read(c)['csrf']},timeout=8)
 def tasks_for(self,c):return c.get(self.url+'/api/workflow55h',timeout=8).json()['tasks']
 def test_01_transfer(self):
  r=self.create();self.assertIn(r['id'],[x['id'] for x in self.tasks_for(self.old)]);self.assertNotIn(r['id'],[x['id'] for x in self.tasks_for(self.new)])
  res=self.act(self.lead,r);self.assertEqual(res.status_code,200,res.text);v=res.json();self.assertEqual(v['assignee'],'BYC-A-012');self.assertEqual(v['revision'],2);self.assertEqual(v['history'][:-1],r['history']);self.assertEqual(v['history'][-1]['from'],'BYC-A-011');self.assertEqual(v['history'][-1]['actor_person'],'BYC-P-003');self.assertNotIn(r['id'],[x['id'] for x in self.tasks_for(self.old)]);self.assertIn(r['id'],[x['id'] for x in self.tasks_for(self.new)]);self.assertTrue(self.auth.verify()[0]);self.assertEqual(self.act(self.lead,r).status_code,409)
 def test_02_auth(self):
  r=self.create()
  for c in (self.old,self.new,self.dev,self.foreign):
   self.assertNotIn(r['id'],[x['id'] for x in self.read(c)['records']]);self.assertEqual(self.act(c,r).status_code,404)
  self.assertEqual(self.act(self.lead,r,target='BYC-A-005').status_code,403)
  self.assertEqual(self.act(self.lead,r,target='BYC-A-011').status_code,403)
  self.assertEqual(self.act(self.lead,r,token='bad').status_code,403)
  self.assertEqual(self.act(self.lead,r,origin='https://foreign.invalid').status_code,403)
 def test_03_working(self):
  r=self.create();v=wf.change(self.tasks,'BYC-A-011',self.grants,{'op':'start','id':r['id'],'revision':1,'note':'Started'});self.assertEqual(self.act(self.lead,v).status_code,409)
 def test_04_inactive_target(self):
  r=self.create()
  with self.auth.connect() as c:c.execute("UPDATE accounts SET active=0 WHERE name='new-test'")
  try:
   self.assertEqual(self.act(self.lead,r).status_code,403);self.assertEqual(next(x for x in self.read(self.lead)['records'] if x['id']==r['id'])['targets'],[])
  finally:
   with self.auth.connect() as c:c.execute("UPDATE accounts SET active=1 WHERE name='new-test'")
 def test_05_concurrent(self):
  from concurrent.futures import ThreadPoolExecutor
  r=self.create();c2=requests.Session();c2.trust_env=False;c2.verify=self.ca;c2.cookies.update(self.lead.cookies);self.clients.append(c2)
  with ThreadPoolExecutor(2) as pool:out=list(pool.map(lambda c:self.act(c,r).status_code,[self.lead,c2]))
  self.assertEqual(sorted(out),[200,409]);self.assertEqual(self.lead.get(self.url+'/transfer56v').status_code,200);self.assertIn('/transfer56v',self.lead.get(self.url+'/workflow55h').text)
 def test_06_execution_scope(self):
  r=self.create();self.assertEqual(self.act(self.lead,r).status_code,200)
  def start(c):
   csrf=self.read(c)['csrf'];return c.post(self.url+'/api/workflow55h/action',json={'op':'start','id':r['id'],'revision':2,'note':'Synthetic started'},headers={'Origin':self.url,'X-Madar-Token':csrf},timeout=8)
  self.assertEqual(start(self.old).status_code,404);self.assertEqual(start(self.new).status_code,200);self.assertTrue(self.auth.verify()[0])
if __name__=='__main__':unittest.main(verbosity=2)
