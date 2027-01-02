"""Local HTTPS and SQLite checks. No staff roster is required."""
from contextlib import closing
import re
import secrets
import sqlite3
import unittest

import assignment_view
import test_student_hub as fixture


class AssignmentView(unittest.TestCase):
    setUpClass = classmethod(fixture.Services.setUpClass.__func__)
    setUp = fixture.Services.setUp

    def page(self, n):
        return self.req('/staff', self.cookies[f'byc{n}']).text

    def card(self, n):
        html = self.page(n)
        self.assertIn('href="#assignment"', html)
        self.assertEqual(html.count('id=assignment>'), 1)
        self.assertIn('id=orders>', html)
        self.assertIn('id=work>', html)
        return html.split('id=assignment>', 1)[1].split('</section>', 1)[0]

    def send(self, n, action, ticket, status=303, **args):
        return fixture.Services.post(self, n, status, '/staff', action=action, ticket=ticket, **args)

    def test_scoped_cards(self):
        for user in self.app.roles:
            self.app.roles[user][0] = 'UNIT-' + user[3:] + '-END'
        for n in range(1, 52):
            card = self.card(n)
            self.assertEqual(re.findall(r'UNIT-([0-9]+)-END', card), [str(n)])
            self.assertNotIn('<form', card)
            self.assertIn('لا يوجد مراجع مستقل', card)
        self.assertEqual(self.req('/staff', expected=303).location, '/login')
        self.assertNotIn('id=assignment>', self.req('/operations').text)
        with closing(sqlite3.connect(self.state.path)) as db, db:
            db.execute("UPDATE staff_login SET temporary=1 WHERE uid='byc5'")
        self.assertNotIn('id=assignment>', self.page(5))

    def test_separate_accounts_and_reviewer_change(self):
        self.app.roles['byc3'] = ['<unit>', 'admin', 'byc2']
        self.app.roles['byc4'] = ['<unit>', 'admin', None]
        self.app.roles['byc2'][0] = '<reviewer>'
        msg, order = secrets.token_hex(16), secrets.token_hex(16)
        self.send(3, 'draft', msg, title='Only the owner', amount='2')
        self.assertIn('مسوداتي<b>1', self.card(3))
        self.assertIn('مسوداتي<b>0', self.card(4))
        self.send(3, 'submit', msg)
        self.send(3, 'orders', order, op='pending', sku='QA', item='item', qty='1', price='2', vendor='v')
        owner = self.card(3)
        self.assertIn('&lt;reviewer&gt;', owner)
        self.assertIn('&lt;unit&gt;', owner)
        self.assertNotIn('<reviewer>', owner)
        self.assertIn('طلباتي قيد المراجعة<b>1', owner)
        for count in ('معاملات واردة', 'طلبات شراء واردة'):
            self.assertIn(count + '<b>1', self.card(2))
            self.assertIn(count + '<b>0', self.card(4))
        self.app.roles['byc3'][2] = None
        self.assertIn('إحالات سابقة', self.card(3))
        self.assertIn('معاملات واردة<b>0', self.card(2))
        self.assertIn('طلبات شراء واردة<b>0', self.card(2))
        self.send(2, 'reviewed', msg, 403)
        self.app.roles['byc3'][2] = 'byc2'
        self.send(2, 'returned', msg)
        self.assertIn('معادة للتصحيح<b>1', self.card(3))
        self.assertIn('معادة للتصحيح<b>0', self.card(4))

    def test_no_self_review(self):
        msg = secrets.token_hex(16)
        self.app.roles['byc4'][2] = 'byc4'
        self.send(4, 'draft', msg, title='Example', amount='1')
        self.assertNotIn('value=submit', self.page(4))
        self.assertIn('لا يوجد مراجع مستقل', self.card(4))
        self.send(4, 'submit', msg, 403)

    def test_read_only(self):
        self.assertEqual(assignment_view.render(None, {}, 'unknown', {}), '')
        with closing(sqlite3.connect(self.state.path)) as db:
            db.execute('PRAGMA query_only=ON')
            content = assignment_view.render(db, self.app.roles, 'byc4', {'admin': ['مراسلات']})
            self.assertIn('مراسلات', content)
            self.assertEqual(db.total_changes, 0)


if __name__ == '__main__':
    unittest.main()
