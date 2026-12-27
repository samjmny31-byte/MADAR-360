"""Private, loopback-only MADAR pilot. No cloud configuration or certificate installation."""
from contextlib import ExitStack
from http.client import HTTPSConnection
from http.cookies import SimpleCookie
from pathlib import Path
import json
import os
import secrets
import ssl
import tempfile
import threading
from urllib.parse import urlencode

import secure_scoped_r56x as server
from init_r55b_demo import initialize
from institutional import provision
from protection_r54 import lease, tls_context, tls_create, NAMES
from protection_r54b import check_data_directory
from programs import extend_catalog

HOME = Path(__file__).resolve().parent
USERS = ('dean-demo','department-demo','madar-admin')

def create(root,passwords):
    if set(passwords)!=set(USERS) or len(set(passwords.values()))!=3 or not all(
            14<=len(p)<=256 and p.strip()==p for p in passwords.values()):
        raise ValueError('Use three different passwords of 14-256 characters')
    root=Path(root)
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    # Provision atomically in a staging area. A failed setup never becomes a workspace.
    with tempfile.TemporaryDirectory(dir=root) as folder:
        temp=Path(folder)
        accounts={r+'-demo':secrets.token_urlsafe(32) for r in ('lecturer','student','guardian','audit','control')}
        accounts.update({r:passwords[r] for r in USERS[:2]})
        initialize(temp,accounts)
        auth=server.PortalAuth(temp/'data'/'auth.sqlite3')
        provision(auth,passwords[USERS[2]])
        if not auth.verify()[0]:raise RuntimeError('Audit failure')
        (temp/'data').rename(root/'data')

def grants(name):
    return json.loads((HOME/(name+'_DEMO.json')).read_text(encoding='utf8'))

class ResponseError(Exception):
    def __init__(self,status):
        self.status=status
        super().__init__('MADAR status '+str(status))

class Local:
    def __init__(self,root):
        self.root=Path(root)
        self.stack=ExitStack()
        self.cookie=''
        self.user=None
        self.port=None

    def __enter__(self):
        if self.port is not None:raise RuntimeError('Already running')
        try:
            self.start()
        except BaseException:
            self.close()
            raise
        return self

    def start(self):
        data=self.root/'data'
        for p in (self.root,data):
            if p.is_symlink() or p.is_junction() or not p.is_dir():raise ValueError('Invalid workspace')
        if (data/'RESTORE_IN_PROGRESS').exists() or not all((data/n).is_file() for n in NAMES):
            raise ValueError('Incomplete workspace')
        check_data_directory(data)
        self.stack.enter_context(lease(data))
        auth=server.PortalAuth(data/'auth.sqlite3')
        if not auth.verify()[0]:raise RuntimeError('Invalid audit chain')
        campus=server.Academic(data/'review.sqlite3',grants('PILOT_GRANTS_R53B'),
            connected_grants=grants('CONNECTED_GRANTS_R53C'),attendance_grants=grants('ATTENDANCE_GRANTS_R55'),
            grade_grants=grants('GRADE_GRANTS_R55B'))
        extend_catalog(campus)
        tls=Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir=self.root)))/'session'
        tls_create(tls)
        self.context=ssl.create_default_context(cafile=str(tls/'ca.pem'))
        srv=self.stack.enter_context(server.make_secure_server(campus,auth,layout_admins=[USERS[2]],
            account_admins=[USERS[2]],ssl_context=tls_context(tls/'cert.pem',tls/'key.pem')))
        self.host,self.port=srv.server_address
        if self.host!='127.0.0.1':raise RuntimeError('Not local')
        worker=threading.Thread(target=srv.serve_forever,args=(.1,),daemon=True)
        worker.start()
        self.stack.callback(worker.join)
        self.stack.callback(srv.shutdown)

    def close(self):
        self.cookie=''
        self.user=None
        self.port=None
        self.stack.close()

    def __exit__(self,*args):
        self.close()

    def _request(self,path,data=None,csrf=None):
        if not self.port:raise RuntimeError('Offline')
        conn=HTTPSConnection(self.host,self.port,context=self.context,timeout=15)
        headers={'Origin':f'https://{self.host}:{self.port}'}
        if self.cookie:headers['Cookie']=self.cookie
        if csrf:headers['X-Madar-Token']=csrf
        if isinstance(data,dict):
            headers['Content-Type']='application/json'
            data=json.dumps(data).encode()
        elif data is not None:headers['Content-Type']='application/x-www-form-urlencoded'
        try:
            conn.request('GET' if data is None else 'POST',path,data,headers)
            reply=conn.getresponse()
            raw=reply.read()
            if path=='/login':
                if reply.status!=303 or reply.getheader('Location')!='/dashboard':raise ResponseError(reply.status)
                cookie=SimpleCookie(reply.getheader('Set-Cookie',''))[server.SCOPED_COOKIE]
                if not cookie['secure']:raise ValueError('Invalid cookie')
                self.cookie=cookie.OutputString(attrs=[])
                return
            if reply.status!=200:raise ResponseError(reply.status)
            return json.loads(raw)
        finally:
            conn.close()

    def login(self,user,password):
        if user not in USERS or self.user is not None:raise ValueError('Invalid login')
        self._request('/login',urlencode(dict(user=user,password=password)))
        self.user=user

    def reports(self,period='all',anchor=None):
        q={'period':period}
        if anchor:q['anchor']=anchor
        return self._request('/api/reports56y?'+urlencode(q))

    def accounts(self):return self._request('/api/accounts56f')
    def academic(self):return self._request('/api/academic57')
    def action(self,view,**fields):
        return self._request('/api/academic57/action',dict(fields,revision=view['revision']),view['csrf'])
