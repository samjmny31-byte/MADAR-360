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
