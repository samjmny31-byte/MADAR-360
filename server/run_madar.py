"""Local synthetic trial. No production imports."""
import os,sys,secrets,json,threading,ssl,urllib.request,urllib.parse,urllib.error
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
os.umask(0o077)
from init_r55b_demo import initialize
import secure_scoped_r56x as server
from protection_r54 import tls_context,lease
root=Path.home()/'MADAR-Trial-R56X'
root.mkdir(mode=0o700,exist_ok=True)
if root.is_symlink(): raise ValueError("Unsafe path")
names=[n+'-demo' for n in 'lecturer department student guardian audit control dean'.split()]
fresh=not (root/'R55B_READY.json').exists()
if fresh:
    passwords={n:secrets.token_urlsafe(20) for n in names}
    initialize(root,passwords)
def read(n):return json.loads(Path(n+'_DEMO.json').read_text(encoding='utf8'))
with lease(root/'data'):
    auth=server.PortalAuth(root/'data/auth.sqlite3')
    tasks=server.Academic(root/'data/review.sqlite3',read('PILOT_GRANTS_R53B'),connected_grants=read('CONNECTED_GRANTS_R53C'),attendance_grants=read('ATTENDANCE_GRANTS_R55'),grade_grants=read('GRADE_GRANTS_R55B'))
    p=root/'tls/local-ca'
    with server.make_secure_server(tasks,auth,port=8780,ssl_context=tls_context(p/'cert.pem',p/'key.pem')) as srv:
        assert srv.server_address[0]=='127.0.0.1'
        url='https://127.0.0.1:8780'
        if fresh:
            print('Save these local trial passwords now. Shown once only.')
            for n,v in passwords.items():print(n,v)
        print(url,'Local certificate:',p/'ca.pem',flush=True)
        if '--test' in sys.argv and fresh:
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self,*a):return None
            op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(p/'ca.pem'))))
            for n,v in passwords.items():
                if n=='control-demo':__import__('time').sleep(server.LOGIN_WINDOW+1)
                try:op.open(urllib.request.Request(url+'/login',urllib.parse.urlencode(dict(user=n,password=v)).encode(),{'Origin':url}),timeout=6)
                except urllib.error.HTTPError as e:
                    assert e.code==303 and e.headers.get('Set-Cookie'),e.code
                    print('PASS',n)
                else:raise RuntimeError(n)
            srv.shutdown()
        else:srv.serve_forever()
