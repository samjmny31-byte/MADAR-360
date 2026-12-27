"""Encrypted demo on Render. No database imports or public registration."""
import os, json, ssl, threading, tempfile, re, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from init_r55b_demo import initialize
import preview_routes
import secure_scoped_r56x as server
from protection_r54 import tls_context

ROLES = 'lecturer department student guardian audit control dean'.split()

def start():
    os.chdir(Path(__file__).resolve().parent)
    os.umask(0o077)
    host = os.environ['RENDER_EXTERNAL_HOSTNAME']
    if not re.fullmatch(r'[a-z0-9-]+\.onrender\.com',host):
        raise RuntimeError('Use the managed Render hostname')
    passwords = {r+'-demo': os.environ.pop('TRIAL_'+r.upper()) for r in ROLES}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        from vault_state import State
        state=State(root)
        fresh=not state.load()
        if fresh:
            initialize(root,passwords)
        mutex=threading.Lock()
        passwords.clear()
        auth = server.PortalAuth(root/'data/auth.sqlite3')
        if fresh:
            from institutional import provision
            provision(auth,os.environ.pop('TRIAL_ADMIN'))
        if not auth.verify()[0]:raise RuntimeError('Invalid audit chain')
        def read(n):
            return json.loads(Path(n+'_DEMO.json').read_text(encoding='utf8'))
        tasks = server.Academic(root/'data/review.sqlite3',read('PILOT_GRANTS_R53B'),
           connected_grants=read('CONNECTED_GRANTS_R53C'),attendance_grants=read('ATTENDANCE_GRANTS_R55'),
           grade_grants=read('GRADE_GRANTS_R55B'))
        from programs import extend_catalog
        migrated=extend_catalog(tasks)
        p=root/'tls/local-ca'
        with server.make_secure_server(tasks,auth,layout_admins=['madar-admin'],account_admins=['madar-admin'],ssl_context=tls_context(p/'cert.pem',p/'key.pem')) as inner:
            if fresh or migrated:state.save()
            ctx=ssl.create_default_context(cafile=str(p/'ca.pem'))
            threading.Thread(target=inner.serve_forever,daemon=True).start()
            class Gateway(BaseHTTPRequestHandler):
                def log_message(self,*args): pass
                def setup(self):
                    super().setup()
                    self.connection.settimeout(15)
                def forward(self):
                    if self.path=='/healthz' and self.command=='GET':
                        self.send_response(200 if state.ready else 503)
                        self.end_headers()
                        self.wfile.write(b'madar-demo-ready' if state.ready else b'madar-storage-unavailable')
                        return
                    if self.headers.get_all('Host')!=[host] or self.headers.get('X-Forwarded-Proto')!='https':
                        return self.send_error(403)
                    if not self.path.startswith('/') or self.path.startswith('//') or self.headers.get('Transfer-Encoding'):
                        return self.send_error(400)
                    if self.path in preview_routes.ROUTES:
                        return preview_routes.serve(self)
                    if not state.ready:return self.send_error(503)
                    body=None
                    headers={'Cookie':self.headers.get('Cookie','')}
                    if self.command=='POST':
                        if self.headers.get_all('Origin')!=['https://'+host]:
                            return self.send_error(403)
                        lengths=self.headers.get_all('Content-Length',[])
                        if len(lengths)!=1 or not re.fullmatch('[0-9]{1,7}',lengths[0]) or int(lengths[0])>2000000:
                            return self.send_error(413)
                        body=self.rfile.read(int(lengths[0]))
                        if len(body)!=int(lengths[0]):return self.send_error(400)
                        headers['Origin']='https://127.0.0.1:'+str(inner.server_port)
                        headers['Content-Type']=self.headers.get('Content-Type','')
                        for k in self.headers:
                            if k.lower().startswith(('x-csrf','x-madar-')):headers[k]=self.headers[k]
                    c=http.client.HTTPSConnection('127.0.0.1',inner.server_port,context=ctx,timeout=20)
                    try:
                        c.request(self.command,self.path,body,headers)
                        r=c.getresponse()
                        data=r.read()
                        if self.command=="POST" and r.status<400:
                            try:state.save()
                            except Exception:
                                print('Durability failure; writes suspended',flush=True)
                                return self.send_error(503)
                        self.send_response(r.status)
                        for k,v in r.getheaders():
                            if k.lower() not in ('server','date','connection','transfer-encoding'):
                                self.send_header(k,v)
                        self.send_header('Strict-Transport-Security','max-age=86400')
                        self.end_headers()
                        self.wfile.write(data)
                    finally:c.close()
                def process(self):
                    # Public static pages cannot read session or database state.
                    if self.command=='GET' and self.path in preview_routes.ROUTES:
                        return self.forward()
                    with mutex:self.forward()
                do_GET=do_POST=process
            with ThreadingHTTPServer(('0.0.0.0',int(os.environ['PORT'])),Gateway) as service:
                print("MADAR trial ready",flush=True)
                service.serve_forever()

if __name__=='__main__':start()
