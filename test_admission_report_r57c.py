import copy, json, unittest
from admission_report_r57c import build_report, ReportError, STATES, UNKNOWN

def row(id, program='P1', status=STATES[0], created='2026-12-01T10:00:00Z', **kw):
    return dict(id=id,r8=True,fields={'program':program,'name':'SECRET-NAME','phone':'SECRET-PHONE','grade':'SECRET-GRADE'},status=status,created=created,**kw)

class Tests(unittest.TestCase):
    def setUp(self):
        self.rows=[row('A'),row('B','P2',STATES[1]),row('C','P1',STATES[2]),row('D','P2',STATES[3]),row('FOREIGN','P2',STATES[3]),{'id':'INQUIRY','r8':False,'fields':{}}]
        self.w={'records':{'M001':self.rows}}
        self.ids={'A','B','C','D','INQUIRY'}
    def run_report(self, **kw):
        return build_report(self.w, **({'authorized_ids':self.ids,'program_catalog':{'P1','P2'}}|kw))
    def test_counts(self):
        r=self.run_report();self.assertEqual(r['total'],4);self.assertEqual(list(r['by_status'].values()),[1,1,1,1,0]);self.assertEqual(sum(x['count'] for x in r['by_program']),4)
    def test_scope(self):
        r=self.run_report(authorized_ids=['A']);self.assertEqual(r['total'],1);self.assertEqual(r['by_program'],[{'program':'P1','count':1}])
    def test_empty_scope(self):
        self.assertEqual(self.run_report(authorized_ids=[] )['total'],0)
    def test_no_scope_default(self):
        with self.assertRaises(TypeError): build_report(self.w, program_catalog=['P1'])
    def test_reject_wildcard_string_scope(self):
        with self.assertRaises(ReportError): self.run_report(authorized_ids='*')
    def test_program_filter(self):
        self.assertEqual(self.run_report(program='P2')['total'],2)
    def test_status_filter(self):
        self.assertEqual(self.run_report(status=STATES[2])['total'],1)
    def test_combined_filters(self):
        self.assertEqual(self.run_report(program='P2',status=STATES[2])['total'],0)
    def test_date_range(self):
        self.assertEqual(self.run_report(start='2026-12-01',end='2026-12-01')['total'],4);self.assertEqual(self.run_report(start='2026-12-02')['total'],0)
    def test_timezone(self):
        self.rows[0]['created']='2026-12-02T01:00:00+03:00';self.assertEqual(self.run_report(authorized_ids=['A'],end='2026-12-01')['total'],1)
    def test_invalid_filters(self):
        for kw in [{'program':'UNKNOWN'},{'status':'tampered'},{'start':'2026-02-30'},{'start':'2026-12-02','end':'2026-12-01'}]:
            with self.subTest(kw=kw),self.assertRaises(ReportError):self.run_report(**kw)
    def test_no_pii(self):
        out=json.dumps(self.run_report(),ensure_ascii=False);self.assertNotIn('SECRET',out);self.assertNotIn('FOREIGN',out);self.assertNotIn('INQUIRY',out)
    def test_read_only(self):
        old=copy.deepcopy(self.w);self.run_report();self.assertEqual(self.w,old)
    def test_duplicate_rejected(self):
        self.rows.append(copy.deepcopy(self.rows[0]));
        with self.assertRaises(ReportError):self.run_report()
    def test_foreign_malformed_ignored(self):
        self.rows[-2]['fields']=None;self.rows[-2]['created']='bad';self.assertEqual(self.run_report()['total'],4)
    def test_bad_scoped_program(self):
        self.rows[0]['fields']['program']='SECRET-NAME';
        with self.assertRaisesRegex(ReportError,'Unknown scoped program'):self.run_report()
    def test_bad_scoped_timestamp(self):
        self.rows[0]['created']='2026-12-01T00:00:00';
        with self.assertRaises(ReportError):self.run_report()
    def test_unknown_status_not_disclosed(self):
        self.rows[0]['status']='SECRET-PHONE';r=self.run_report();self.assertEqual(r['by_status'][UNKNOWN],1);self.assertNotIn('SECRET',json.dumps(r))
    def test_no_inquiries(self):
        self.assertEqual(self.run_report(authorized_ids=['INQUIRY'])['total'],0)
    def test_store_shape(self):
        with self.assertRaises(ReportError):build_report({'records':{'M001':{}}},authorized_ids=[],program_catalog=[])

if __name__=='__main__':unittest.main(verbosity=2)
