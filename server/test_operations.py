"""Real local HTTPS, a disposable SQLite DB and synthetic sessions for the tracing routes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import re
import secrets
import sqlite3
import unittest

import test_student_hub as fixture
import operations as ops


class TraceRoutes(unittest.TestCase):
    # Reuse the offline gateway and credentials without collecting the hub tests twice.
    setUpClass=classmethod(fixture.Services.setUpClass.__func__)
    setUp=fixture.Services.setUp
    def post(self,n,status=303,path=ops.STAFF,**data):
        if path=='/staff':
            return fixture.Services.post(self,n,status,path,**data)
        uid=f'byc{n}'
        data.setdefault('csrf',self.csrf[uid])
        return self.req(path,self.cookies[uid],data,status)

    portal=fixture.Services.portal

    def staff(self,n,path='',status=200):
        return self.req(ops.STAFF+path,self.cookies[f'byc{n}'],expected=status).text

    def door(self,code,event,proof='',status=303,ticket=None):
        return self.post(13,status,'/staff',action='gate',ticket=ticket or secrets.token_hex(16),
                         code=code,event=event,pair=proof)

    def issue(self,n,code):
        page=self.post(n,200,ops.STAFF,op='issue',code=code).text
        return re.search(r'class="pairCode">([A-F0-9]{12})',page)[1]

    def campus_token(self,cookie):
        body=self.req(ops.CAMPUS,cookie).text
        csrf=re.search('name="csrf" value="([^"]+)"',body)[1]
        res=self.req(ops.CAMPUS,cookie,{'csrf':csrf,'op':'issue'})
        return re.search(r'class="pairCode">([A-F0-9]{12})',res.text)[1]

    def test_examples(self):
        for k in ('ST','LE','EM','AD','VI'):
            page=self.req(ops.PUBLIC+'?view=personal&example='+k,self.cookies['byc13']).text
            self.assertIn('تسلسل اليوم',page)
            self.assertIn('2026-12-30',page)
            self.assertNotRegex(page,'<form[^>]+method="post"')
            self.assertNotIn('ST-101',page)
        self.assertIn('IT-001',self.req(ops.PUBLIC+'?view=stock').text)
        self.assertIn('VI-905',self.req(ops.PUBLIC+'?view=gate&code=VI-905').text)
        self.req(ops.PUBLIC+'?view=unknown',expected=404)
        self.req(ops.PUBLIC+'?view=personal&view=stock',expected=400)
        self.req(ops.PUBLIC,data={'op':'issue'},expected=405)
        self.assertIn('متابعة العمليات',self.req(ops.PUBLIC+'/?utm_source=chatgpt.com').text)
        with closing(sqlite3.connect(self.state.path)) as db:
            self.assertEqual(db.execute('select count(*) from gate_events').fetchone()[0],0)

    def test_route_entitlements(self):
        self.assertEqual(self.req(ops.STAFF,expected=303).location,'/login')
        self.assertEqual(self.req(ops.CAMPUS,expected=303).location,'/login')
        for n in range(1,52):
            menu=self.staff(n)
            self.assertEqual('href="/staff/trace?view=stock"' in menu,n in (9,11))
            self.assertEqual('href="/staff/trace?view=gate"' in menu,n==13)
            self.staff(n,'?view=gate&code=EM-123',200 if n==13 else 403)
            self.staff(n,'?view=stock',200 if n in (9,11) else 403)
        self.staff(3,'?uid=byc4',400)
        self.staff(3,'?code=EM-001',400)
        self.post(3,403,ops.STAFF,op='issue',code='EM-001',csrf='expired')
        self.post(13,403,ops.STAFF,op='issue',code='EM-002')
        self.post(3,400,ops.STAFF,op='issue',code='VI-123')
        self.req(ops.STAFF,self.cookies['byc3'],dict(op='issue'),403,origin='https://unrelated.invalid')
        with closing(sqlite3.connect(self.state.path)) as db,db:
            db.execute("update staff_login set temporary=1 where uid='byc3'")
        self.staff(3,status=403)

    def test_staff_visit_and_tasks(self):
        code='EM-306'
        token=self.issue(3,code)
        ticket=secrets.token_hex(16)
        self.door('EM-307','in:work',token,400)
        self.door(code,'in:work',token,ticket=ticket)
        self.door(code,'in:work',token,ticket=ticket)
        self.door(code,'log:work',token,400)
        self.post(3,400,ops.STAFF,op='issue',code=code)
        self.door(code,'log:work')
        task=secrets.token_hex(16)
        for op in ('add','add','finish','finish','reopen'):
            self.post(3,303,'/staff',ticket=task,action=op,title='Private <test>')
        self.door(code,'out:end')
        self.door(code,'in:work',token,400)
        own=self.staff(3)
        self.assertIn(code,own)
        self.assertIn('Private &lt;test&gt;',own)
        self.assertIn('إنجاز مهمة',own)
        self.assertNotIn(code,self.staff(4))
        self.assertNotIn('Private',self.staff(4))
        gate=self.staff(13,'?view=gate&code='+code)
        self.assertIn(code,gate)
        self.assertNotIn('Private',gate)
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertEqual(db.execute('select count(*) from trace_visit').fetchone(),(1,))
            self.assertEqual(db.execute('select count(*) from gate_events').fetchone(),(3,))
            self.assertEqual(db.execute('select action from trace_task order by id').fetchall(),
                             [('add',),('finish',),('reopen',)])
            self.assertNotIn(token,' '.join(db.iterdump()))

    def test_no_backfill(self):
        event=secrets.token_hex(16)
        self.door('AD-200','in:work',ticket=event)
        self.door('AD-200','out:end')
        token=self.issue(2,'AD-200')
        self.door('AD-200','in:work',token,status=400,ticket=event)
        self.assertNotIn('AD-200',self.staff(2))
        self.door('AD-200','in:work',token)
        with closing(sqlite3.connect(self.state.copy)) as db:
            rows=db.execute('select visit from trace_visit where account=?',('byc2',)).fetchall()
            self.assertEqual(len(rows),1)
            self.assertNotEqual(rows[0][0],event)

    def test_cancel_expire_logout(self):
        code='AD-211'
        old=self.issue(2,code)
        fresh=self.issue(2,code)
        self.door(code,'in:work',old,400)
        self.post(2,303,ops.STAFF,op='cancel')
        self.door(code,'in:work',fresh,400)
        expired=self.issue(2,code)
        self.app.trace_pending[expired]=replace(self.app.trace_pending[expired],expires=0)
        self.door(code,'in:work',expired,400)
        last=self.issue(2,code)
        self.post(2,303,'/staff',logout=1)
        self.door(code,'in:work',last,400)
        with closing(sqlite3.connect(self.state.path)) as db:
            self.assertEqual(db.execute('select count(*) from gate_events').fetchone()[0],0)

    def test_campus_isolation(self):
        cookie=self.portal('ST-101')
        self.req(ops.CAMPUS+'?view=stock',cookie,expected=403)
        self.req(ops.CAMPUS+'?user=ST-102-2024',cookie,expected=400)
        self.assertIn('href="/campus/trace"',self.req(cookie=cookie).text)
        token=self.campus_token(cookie)
        self.door('ST-102','in:study',token,400)
        self.door('ST-101','in:study',token)
        self.door('ST-101','log:lesson')
        self.door('ST-101','out:end')
        own=self.req(ops.CAMPUS,cookie).text
        self.assertIn('سجل البوابة',own)
        self.assertIn('ST-101',own)
        self.assertNotIn('ST-101',self.req(ops.CAMPUS,self.portal('ST-102')).text)
        self.assertNotIn('ST-102',self.req(ops.CAMPUS+'?day=2024-09-01',cookie).text)
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertEqual(db.execute('select count(*) from study_mark').fetchone(),(0,))
            self.assertEqual(db.execute('select account from trace_visit').fetchall(),[('ST-101-2024',)])
        professor=self.portal('LE-111')
        token=self.campus_token(professor)
        with closing(sqlite3.connect(self.state.path)) as db,db:
            db.execute("update campus_login set phase='off' where code='LE-111'")
        self.door('LE-111','in:teach',token,400)
        self.req(ops.CAMPUS,professor,expected=303)

    def test_concurrent_redeem(self):
        token=self.issue(4,'EM-204')
        def call(i):
            data=dict(action='gate',event='in:work',ticket=secrets.token_hex(16),csrf=self.csrf['byc13'],
                      code='EM-204',pair=token)
            return self.req('/staff',self.cookies['byc13'],data,expected=None).status
        with ThreadPoolExecutor(max_workers=4) as executor:
            self.assertEqual(sorted(executor.map(call,range(4))),[303,400,400,400])
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertEqual(db.execute('select count(*) from trace_visit').fetchone(),(1,))
            self.assertEqual(db.execute('select count(*) from gate_events').fetchone(),(1,))

    def test_order_invoice_and_custody_on_tls(self):
        self.app.roles['byc3'][2]='byc2'
        ref=secrets.token_hex(16)
        line=dict(sku='QC-512',vendor='SAMPLE-1',qty=10,price=80)
        self.post(3,303,'/staff',action='orders',op='pending',ticket=ref,item='Test item',**line)
        self.post(3,400,'/staff',action='orders',op='approved',ticket=ref)
        self.post(2,303,'/staff',action='orders',op='approved',ticket=ref)
        for _ in range(2):
            self.post(11,303,'/staff',action='orders',op='received',ticket=ref,invoice='DOC-10/1')
        query='?view=stock&sku=QC-512'
        self.assertNotIn('DOC-10/1',self.staff(9,query))
        self.post(12,303,'/staff',action='match',ref=ref,invoice='DOC-10/1',**line)
        self.assertIn('DOC-10/1',self.staff(9,query))
        with closing(sqlite3.connect(self.state.path)) as db:
            day=db.execute('select day from stock_moves where ticket=?',(ref,)).fetchone()[0]
        for op,qty,expected in [('issue',11,400),('issue',6,303),('use',2,303),('return',1,303)]:
            self.post(11,expected,'/staff',action='stock',op=op,day=day,sku='QC-512',party='D-31',qty=qty)
        report=self.staff(11,'?view=stock&ref=DOC-10%2F1')
        self.assertIn('5 + 3 + 2 = 10',report)
        self.assertIn('تطابقت أرصدة السجل',report)
        self.assertNotIn('QC-512',self.req(ops.PUBLIC+'?view=stock').text)
        self.staff(3,query,403)
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertEqual(db.execute('select count(*) from stock_moves').fetchone(),(4,))
            self.assertEqual(db.execute('pragma integrity_check').fetchone(),('ok',))

    def test_fail_closed_on_snapshot_error(self):
        token=self.issue(4,'EM-904')
        self.state.fail=True
        self.door('EM-904','in:study',token,503)
        self.assertTrue(self.app.failed)
        self.assertEqual(self.req(ops.STAFF,self.cookies['byc4'],expected=303).location,'/login')
        with closing(sqlite3.connect(self.state.copy)) as db:
            self.assertEqual(db.execute('select count(*) from trace_visit').fetchone(),(0,))
            self.assertEqual(db.execute('select count(*) from gate_events').fetchone(),(0,))

if __name__=='__main__':
    unittest.main()
