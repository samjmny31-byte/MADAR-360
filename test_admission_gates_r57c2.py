import copy, unittest
from admission_gates_r57c2 import evaluate, GateError

class Gates(unittest.TestCase):
    def setUp(self):
        self.w={'records':{'M001':[{'id':'A1','r8':True,'r8Docs':True,'status':'ملف مكتمل','fields':{'program':'P1','name':'PRIVATE'}}]}}
        self.p={'version':'PILOT-1','program':'P1','approved':True,'required':{'documents':True,'interview':True,'exam':True},'exam_min':60}
        self.e=[dict(application_id='A1',kind=k,program='P1',policy_version='PILOT-1',state='approved',reference='ref-'+k,submitted_by_person='person1',reviewed_by_person='person2',submitted_at='2026-12-01T09:00:00Z',reviewed_at='2026-12-02T09:00:00Z',current_verified=True,outcome='complete' if k=='documents' else 'pass',score=60) for k in ('documents','interview','exam')]
    def run_gate(self,**kw):
        args=dict(application_id='A1',authorized_ids=['A1'],policy=self.p,evidence=self.e,now='2026-12-03T09:00:00Z');args.update(kw);return evaluate(self.w,**args)
    def test_01_ready(self): self.assertTrue(self.run_gate()['admit_precondition'])
    def test_02_foreign(self):
        with self.assertRaisesRegex(GateError,'NOT_AVAILABLE'):self.run_gate(authorized_ids=['A2'])
    def test_03_empty_scope(self):
        with self.assertRaises(GateError):self.run_gate(authorized_ids=[])
    def test_04_missing(self):self.assertEqual(self.run_gate(evidence=self.e[:2])['checks']['exam'],'MISSING')
    def test_05_duplicate(self):
        with self.assertRaisesRegex(GateError,'INVALID_EVIDENCE_SET'): self.run_gate(evidence=self.e+[self.e[0]])
    def test_06_stale(self):self.e[0]['policy_version']='OLD';self.assertFalse(self.run_gate()['admit_precondition'])
    def test_07_program(self):self.e[0]['program']='P2';self.assertEqual(self.run_gate()['checks']['documents'],'STALE')
    def test_08_self(self):self.e[0]['reviewed_by_person']='person1';self.assertEqual(self.run_gate()['checks']['documents'],'SELF_APPROVAL')
    def test_09_pending(self):self.e[0]['state']='pending';self.assertFalse(self.run_gate()['admit_precondition'])
    def test_10_future(self):self.e[1]['reviewed_at']='2026-12-04T09:00:00Z';self.assertEqual(self.run_gate()['checks']['interview'],'INVALID_CHRONOLOGY')
    def test_11_revoked(self):self.e[1]['current_verified']=False;self.assertEqual(self.run_gate()['checks']['interview'],'UNVERIFIED')
    def test_12_fail_exam(self):self.e[2]['score']=59;self.assertFalse(self.run_gate()['admit_precondition'])
    def test_13_bool_score(self):
        self.e[2]['score']=True
        with self.assertRaises(GateError):self.run_gate()
    def test_14_policy_approval(self):
        self.p['approved']=False
        with self.assertRaisesRegex(GateError,'POLICY_UNAVAILABLE'):self.run_gate()
    def test_15_explicit_optional(self):self.p['required']['exam']=False;self.assertTrue(self.run_gate(evidence=self.e[:2])['admit_precondition'])
    def test_16_docs_mandatory(self):
        self.p['required']['documents']=False
        with self.assertRaises(GateError):self.run_gate()
    def test_17_docs_state(self):self.w['records']['M001'][0]['status']='بدأ التسجيل';r=self.run_gate();self.assertTrue(r['docs_precondition']);self.assertFalse(r['admit_precondition'])
    def test_18_register_state(self):self.w['records']['M001'][0]['status']='مقبول';self.assertTrue(self.run_gate()['register_precondition'])
    def test_19_legacy_docs_flag(self):self.w['records']['M001'][0]['r8Docs']=False;self.assertFalse(self.run_gate()['admit_precondition'])
    def test_20_no_mutation(self):
        before=copy.deepcopy((self.w,self.p,self.e));r=self.run_gate();self.assertEqual(before,(self.w,self.p,self.e));self.assertNotIn('PRIVATE',str(r));self.assertNotIn('person1',str(r))
    def test_21_foreign_evidence(self):self.e[0]['application_id']='A2';self.assertEqual(self.run_gate()['checks']['documents'],'MISSING')
    def test_22_duplicate_application(self):
        self.w['records']['M001']*=2
        with self.assertRaises(GateError):self.run_gate()
    def test_23_bad_timestamp(self):
        self.e[0]['reviewed_at']='2026-12-02T09:00:00'
        with self.assertRaises(GateError):self.run_gate()
    def test_24_interview_fail(self):self.e[1]['outcome']='fail';self.assertFalse(self.run_gate()['admit_precondition'])
    def test_25_incomplete_docs(self):self.e[0]['outcome']='incomplete';self.assertEqual(self.run_gate()['checks']['documents'],'INCOMPLETE')
    def test_26_wrong_policy_program(self):
        self.p['program']='P2'
        with self.assertRaises(GateError):self.run_gate()
if __name__=='__main__':unittest.main()
