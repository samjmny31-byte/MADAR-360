"""Separate portal credentials, no assignment or staff privilege."""
from contextlib import closing
from scoped_tasks_r46 import ScopedAuth, ASSIGNMENTS
from secure_review_r45_next import NAME,digest,secrets,hmac
import re
class PortalAuth(ScopedAuth):
    def __init__(self,path):
        super().__init__(path)
        with closing(self.connect()) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS portal_accounts(name TEXT PRIMARY KEY, subject TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, verifier BLOB NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)))')
    def create_portal(self,name,pw,subject):
        if not isinstance(name,str) or not NAME.fullmatch(name) or not isinstance(pw,str) or not 14<=len(pw)<=256 or len(pw.encode())>1024 or not isinstance(subject,str) or not re.fullmatch(r'PLT-ST-[A-Za-z0-9-]{1,100}',subject):raise ValueError('Invalid portal account')
        salt=secrets.token_bytes(16);verifier=digest(salt,pw)
        with closing(self.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM accounts WHERE name=?',(name,)).fetchone():raise ValueError('Account name already exists')
            c.execute('INSERT INTO portal_accounts VALUES(?,?,?,?,1)',(name,subject,salt,verifier));self.event(c,name,'portal.bind','ok',subject)
    def _create_staff(self,name,pw,role,assignment=None):
        if not isinstance(name,str) or not NAME.fullmatch(name) or not isinstance(pw,str) or not 14<=len(pw)<=256 or len(pw.encode())>1024 or role not in ('operator','auditor') or (role=='operator' and assignment not in ASSIGNMENTS) or (role=='auditor' and assignment is not None):raise ValueError('Invalid staff account')
        salt=secrets.token_bytes(16);verifier=digest(salt,pw)
        with closing(self.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM portal_accounts WHERE name=?',(name,)).fetchone():raise ValueError('Reserved portal name')
            c.execute('INSERT INTO accounts VALUES(?,?,?,?,1)',(name,role,salt,verifier))
            if assignment:c.execute('INSERT INTO assignment_bindings VALUES(?,?)',(name,assignment))
            self.event(c,name,'account.bind' if assignment else 'account.create','ok',assignment or role)
    def create_bound(self,name,password,assignment):return self._create_staff(name,password,'operator',assignment)
    def create(self,name,password,role):return self._create_staff(name,password,role)
    def _portal(self,name):
        with closing(self.connect()) as c:return c.execute('SELECT subject,salt,verifier,active FROM portal_accounts WHERE name=?',(name,)).fetchone()
    def subject(self,name):
        r=self._portal(name);return r[0] if r and r[3] else None
    def role(self,name):
        r=self._portal(name)
        return ('student' if r[3] else None) if r else super().role(name)
    def authenticate(self,name,password):
        if not NAME.fullmatch(name) or len(password)>256 or len(password.encode())>1024:return None
        r=self._portal(name)
        if r:return 'student' if hmac.compare_digest(digest(r[1],password),r[2]) and r[3] else None
        return super().authenticate(name,password)
    def disable(self,name):
        if not self._portal(name):return super().disable(name)
        with closing(self.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE');r=c.execute('UPDATE portal_accounts SET active=0 WHERE name=? AND active=1',(name,))
            if r.rowcount!=1:raise ValueError('Active account not found')
            self.event(c,name,'portal.disable','ok')
