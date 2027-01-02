"""One entry point, existing independent account scopes. Synthetic local HTTPS."""
from contextlib import closing
import re
import secrets
import sqlite3
import time
import unittest

import signin
import test_student_hub as fixture


class UnifiedLogin(unittest.TestCase):
    setUpClass = classmethod(fixture.Services.setUpClass.__func__)
    setUp = fixture.Services.setUp

    def login(self, user, cookie='', expected=303, password=None, **extra):
        return self.req('/login', cookie, dict(user=user, password=password or self.passwd, **extra), expected)

    def one_form(self, res):
        self.assertEqual(res.headers['Cache-Control'], 'no-store')
        self.assertEqual(res.text.count('<form '), 1)
        self.assertIn('method="post" action="/login"', res.text)
        self.assertEqual(re.findall('<input [^>]*?name="(.*?)"', res.text), ['user', 'password'])
        self.assertNotRegex(res.text, r'<(?:a |summary|select|details|script)|/preview')
        self.assertEqual(res.text.count('<button '), 1)
        self.assertRegex(res.text, r'تسجيل الدخول</button></form>\s*</main></body></html>$')

    def test_one_entry(self):
        for path in ['/login', '/login/', '/login?utm_source=chatgpt.com']:
            self.one_form(self.req(path))
        for path in ['/campus', '/campus/trace', '/staff', '/login/activate']:
            self.assertEqual(self.req(path, expected=303).location, '/login')
        deep = self.req('/campus?lesson=1', expected=303)
        self.assertEqual(deep.location, '/login?lesson=1')
        self.assertIn('name="focus" value="1"', self.req(deep.location).text)

    def test_direct_management_and_staff(self):
        with closing(sqlite3.connect(self.state.path)) as db, db:
            db.execute("update staff_login set proof=? where uid in ('byc1','byc3')", (self.proof,))
        for uid, label in [('byc1', 'Management'), ('byc3', 'Employee')]:
            self.app.roles[uid] = [label, 'admin', None]
            res = self.login(' '+uid.upper()+' ', focus=1)
            self.assertEqual(res.location, '/staff')
            home = self.req(res.location, res.cookie).text
            self.assertIn(label+' · <bdi>'+uid+'</bdi>', home)
            self.assertIn('id=home', home)
            self.assertEqual(self.req('/campus', res.cookie, expected=303).location, '/login')

    def test_academic_roles_and_deep_link(self):
        res = self.login(' st-101-2024 ')
        self.assertEqual(res.location, '/campus')
        home = self.req(res.location, res.cookie).text
        self.assertIn('Test &amp; Study', home)
        self.assertNotIn('mark_ST-101', home)
        self.assertNotIn('ST-102', home)
        self.assertEqual(self.req('/staff', res.cookie, expected=303).location, '/login')
        other = self.login('LE-111-2024', res.cookie, focus=1)
        self.assertEqual(other.location, '/campus?lesson=1#l1')
        self.assertIn('mark_ST-101', self.req('/campus?lesson=1', other.cookie).text)
        self.assertNotIn('Other teacher', self.req('/campus', other.cookie).text)
        self.assertEqual(self.req('/campus', res.cookie, expected=303).location, '/login')

    def test_switch_after_success_only(self):
        staff = self.login('byc34')
        failed = self.login('ST-101-2024', staff.cookie, 401, secrets.token_hex(14))
        self.one_form(failed)
        self.req('/staff', staff.cookie)
        student = self.login('ST-101-2024', staff.cookie)
        self.assertIn(signin.STAFF+'=;', student.headers.get_all('Set-Cookie')[1])
        self.assertEqual(self.req('/staff', staff.cookie, expected=303).location, '/login')
        new = self.login('byc34', student.cookie)
        self.assertIn(signin.CAMPUS+'=;', new.headers.get_all('Set-Cookie')[1])
        self.assertEqual(self.req('/campus', student.cookie, expected=303).location, '/login')
        self.req('/staff', new.cookie)

    def test_invalid_and_expired(self):
        for uid in ['byc34', 'ST-101-2024', 'LE-111-2024', 'ST-101-2025']:
            failed = self.login(uid, expected=401, password=secrets.token_hex(14))
            self.one_form(failed)
            self.assertFalse(failed.cookie)
            self.assertIn(signin.INVALID, failed.text)
        for uid in ['ST-101-2024', 'byc34']:
            self.one_form(self.login(uid, expected=400, role='admin'))
            self.one_form(self.login(uid, expected=400, focus='//elsewhere'))
        self.req('/login', data=[('user','byc34'), ('user','byc1'), ('password',self.passwd)], expected=400)
        self.req('/login', data=dict(user='byc34', password=self.passwd), expected=403, origin='https://other.invalid')
        student = self.login('ST-101-2024')
        key = student.cookie.split('=', 1)[1]
        args = self.app.campus_tokens[key]
        self.app.campus_tokens[key] = (args[0], time.monotonic()-1, *args[2:])
        self.assertEqual(self.req('/campus', student.cookie, expected=303).location, '/login')

    def invitation(self):
        with closing(sqlite3.connect(self.state.path)) as db, db:
            db.execute("update campus_login set phase='invite',expires=?,rev=rev+1 where code='ST-101'",
                       (int(time.time())+1800,))
        challenge = self.login('ST-101-2024', expected=200, focus=1)
        self.assertTrue(challenge.cookie.startswith(signin.PENDING+'='))
        self.assertIn('action="/login/activate"', challenge.text)
        self.assertNotIn(self.passwd, challenge.text)
        self.assertNotIn(self.passwd, repr(self.app.setup_tokens))
        self.assertEqual(self.req('/campus', challenge.cookie, expected=303).location, '/login')
        csrf = re.search('name="csrf" value="([a-f0-9]+)"', challenge.text)[1]
        password = secrets.token_urlsafe(22)
        return challenge.cookie, dict(csrf=csrf, new=password, confirm=password)

    def test_first_use_no_second_login(self):
        cookie, form = self.invitation()
        self.req(signin.SETUP, cookie, dict(form, csrf='x'), 403)
        self.req(signin.SETUP, cookie, dict(form, new=self.passwd, confirm=self.passwd), 400)
        self.req(signin.SETUP, cookie, dict(form, confirm='different'), 400)
        done = self.req(signin.SETUP, cookie, form, 303)
        self.assertEqual(done.location, '/campus?lesson=1#l1')
        self.assertIn(signin.PENDING+'=;', done.headers.get_all('Set-Cookie')[1])
        self.assertIn('Test &amp; Study', self.req('/campus', done.cookie).text)
        self.req(signin.SETUP, cookie, form, 401)
        self.login('ST-101-2024', expected=401)
        self.login('ST-101-2024', password=form['new'])

    def test_activation_expires_or_is_replaced(self):
        cookie, form = self.invitation()
        key = cookie.split('=', 1)[1]
        args = self.app.setup_tokens[key]
        self.app.setup_tokens[key] = (args[0], time.monotonic()-1, *args[2:])
        self.req(signin.SETUP, cookie, form, 401)
        cookie, form = self.invitation()
        with closing(sqlite3.connect(self.state.path)) as db, db:
            db.execute("update campus_login set rev=rev+1 where code='ST-101'")
        self.req(signin.SETUP, cookie, form, 401)
        self.assertFalse(self.app.campus_tokens)

    def test_activation_storage_failure_does_not_sign_in(self):
        cookie, form = self.invitation()
        self.state.fail = True
        fail = self.req(signin.SETUP, cookie, form, 503)
        self.assertFalse(fail.cookie)
        self.assertFalse(self.app.campus_tokens)

    def test_employee_retry_then_direct_entry(self):
        with closing(sqlite3.connect(self.state.path)) as db, db:
            db.execute("update staff_login set temporary=1 where uid='byc34'")
        login = self.login('byc34')
        first = self.req('/staff', login.cookie)
        csrf = re.search('name=csrf value="([^"]+)"', first.text)[1]
        nonce = re.search('<script nonce="([^"]+)"', first.text)[1]
        self.assertIn("'nonce-"+nonce+"'", first.headers['Content-Security-Policy'])
        new = secrets.token_hex(7)
        for value, confirm, message in [('short','short','قصيرة'), (new,'other','غير مطابق'),
                                         (self.passwd,self.passwd,'أعدت استخدام'), ('x'*129,'x'*129,'طويلة')]:
            fail = self.req('/staff', login.cookie, dict(csrf=csrf,new=value,confirm=confirm),400)
            self.assertIn(message, fail.text)
            self.assertIn('name=confirm', fail.text)
            self.assertNotIn(value, fail.text)
            self.assertFalse(fail.cookie)
        ok = self.req('/staff',login.cookie,dict(csrf=csrf,new=new,confirm=new),303)
        self.assertEqual(ok.location,'/staff')
        self.assertNotEqual(ok.cookie,login.cookie)
        self.assertIn('id=home',self.req(ok.location,ok.cookie).text)
        self.assertEqual(self.req('/staff',login.cookie,expected=303).location,'/login')
        self.login('byc34',expected=401)
        self.login('byc34',password=new)

    def test_scoped_glass(self):
        import student_hub
        with closing(sqlite3.connect(self.state.path)) as db, db:
            db.execute("insert into staff_tasks values('byc3','abc','<test-task>','2025-01-02',0)")
            db.execute("insert into staff_tasks values('byc4','def','other-unit','2025-01-03',0)")
        for uid,cookie in self.cookies.items():
            page = self.req('/staff',cookie).text
            self.assertIn('MADAR NEXT / GLASS WORKSPACE', page)
            self.assertIn('id=calendar>',page)
            self.assertIn('href="#account"',page)
            self.assertNotIn('href="/dashboard"',page)
            self.assertNotIn('href="/preview"',page)
            self.assertEqual('href="/staff/services"' in page,uid in student_hub.SCOPES)
            self.assertEqual('href="#stock"' in page,uid in ('byc9','byc11'))
            self.assertNotIn('<test-task>', page)
            self.assertEqual('&lt;test-task&gt;' in page,uid=='byc3')
            self.assertEqual('other-unit' in page,uid=='byc4')
            for path in re.findall('href="#([a-z-]+)"',page):
                self.assertRegex(page, 'id="?'+re.escape(path)+'"?(?: |>)')
