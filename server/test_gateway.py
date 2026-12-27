import os,threading,http.client,secrets,unittest,urllib.parse
from unittest.mock import patch
import hosted,vault_state

class TestGateway(unittest.TestCase):
 def test_restart(self):
    state={'version':0}
    def rpc(self,**fields):
        if fields:
            assert fields['expected']==state['version']
            state.update(version=state['version']+1,data=fields['sealed'])
        return state
    host='madar-test.onrender.com'
    env=dict(STATE_HOST='a'*20+'.supabase.co',STATE_BOOTSTRAP='yes',STATE_TOKEN='t',STATE_PUBLIC='p',STATE_KEY=secrets.token_hex(32),PORT='0',RENDER_EXTERNAL_HOSTNAME=host)
    for n in hosted.ROLES+['admin']:env['TRIAL_'+n.upper()]=secrets.token_urlsafe(24)
    def check(srv):
        t=threading.Thread(target=real,args=(srv,),daemon=True);t.start()
        def call(path,data=None,cookie=''):
            c=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=12)
            c.request('POST' if data else 'GET',path,data,{'Host':host,'Origin':'https://'+host,'X-Forwarded-Proto':'https','Content-Type':'application/x-www-form-urlencoded','Cookie':cookie})
            r=c.getresponse();body=r.read();return r,body
        try:
            self.assertIn(b'href="/preview"',call('/login')[1])
            # Even a slow private write must not stall the public preview.
            gate=next(x.cell_contents for x in srv.RequestHandlerClass.process.__closure__
                      if isinstance(x.cell_contents,type(threading.Lock())))
            with gate:
                self.assertEqual(call('/preview')[0].status,200)
            vault=next(x.cell_contents for x in srv.RequestHandlerClass.forward.__closure__
                       if isinstance(x.cell_contents,vault_state.State))
            vault.ready=False
            try:
                r,b=call('/healthz')
                self.assertEqual((r.status,b),(503,b'madar-storage-unavailable'))
                self.assertEqual(call('/login')[0].status,503)
                self.assertEqual(call('/preview/check')[0].status,200)
            finally:
                vault.ready=True
            r,page=call('/preview')
            self.assertEqual(r.status,200)
            self.assertIn(b'const modules=',page)
            self.assertIsNone(r.getheader('Set-Cookie'))
            self.assertIn('sandbox ',r.getheader('Content-Security-Policy'))
            self.assertNotIn('allow-same-origin',r.getheader('Content-Security-Policy'))
            r,offline=call('/preview/download')
            self.assertEqual(page,offline)
            self.assertIn('attachment',r.getheader('Content-Disposition'))
            check=call('/preview/check')[1]
            self.assertIn(b'function exercise',check)
            self.assertNotIn(b'await fetch(',check)
            self.assertEqual(call('/preview','denied')[0].status,405)
            self.assertNotEqual(call('/preview/hosted.py')[0].status,200)
            self.assertEqual(call('/api/accounts56f')[0].status,401)
            r,b=call('/login',urllib.parse.urlencode(dict(user='madar-admin',password=env['TRIAL_ADMIN'])))
            self.assertEqual(r.status,303)
            cookie=r.getheader('Set-Cookie').split(';')[0]
            r,b=call('/dashboard',cookie=cookie)
            self.assertEqual(r.status,200);self.assertIn(b'/accounts56f',b)
            self.assertEqual(call('/api/accounts56f',cookie=cookie)[0].status,200)
        finally:srv.shutdown();t.join()
    from http.server import ThreadingHTTPServer
    class Outer(ThreadingHTTPServer):pass
    real=Outer.serve_forever
    with patch.object(hosted,'ThreadingHTTPServer',Outer),patch.object(Outer,'serve_forever',check),patch.object(vault_state.State,'rpc',rpc):
        for _ in range(2):
            with patch.dict(os.environ,env):hosted.start()
            env['STATE_BOOTSTRAP']='no'
    self.assertEqual(state['version'],3)
