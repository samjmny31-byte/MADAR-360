"""Check that the internal loopback server dispatches TLS only. Uses an isolated, temporary listener."""
from contextlib import closing, redirect_stderr, redirect_stdout
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from io import StringIO
from pathlib import Path
import ssl
import subprocess
import tempfile
import textwrap
import threading

def verify(root):
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1','-keyout',str(root/'key.pem'),'-out',str(root/'cert.pem')],check=True,capture_output=True)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(root/'cert.pem',root/'key.pem')
    client_tls=ssl.create_default_context(cafile=str(root/'cert.pem'))
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'OK')
        def log_message(self,*args):pass
    # Exercise the exact nested transport class without loading any application or real accounts.
    src=Path(__file__).with_name('secure_scoped_r56x.py').read_text(encoding='utf8')
    cls=src[src.index('    class LocalServer(ThreadingHTTPServer):'):src.index('    srv=LocalServer((address,port),Handler)')]
    namespace=dict(ThreadingHTTPServer=ThreadingHTTPServer,threading=threading,ssl=ssl,lan_policy=None,max_workers=4,ssl_context=ctx)
    exec(textwrap.dedent(cls),namespace)
    def exchange(server,secure,path):
        args=('127.0.0.1',server.server_port)
        conn=http.client.HTTPSConnection(*args,timeout=4,context=client_tls) if secure else http.client.HTTPConnection(*args,timeout=4)
        with closing(conn):
            try:
                conn.request('GET',path)
                response=conn.getresponse()
                assert secure and response.status==200 and response.read()==b'OK'
            except (http.client.RemoteDisconnected,ConnectionResetError):
                if secure:raise
    for secure in (True,False):
        namespace['ssl_context']=ctx if secure else None
        out,err=StringIO(),StringIO()
        with redirect_stdout(out),redirect_stderr(err),namespace['LocalServer'](('127.0.0.1',0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                if secure:
                    for _ in range(5):
                        exchange(server,False,'/plain')
                        exchange(server,True,'/inner')
                    assert calls==['/inner']*5 and server.plain_http_rejections==5
                else:
                    with closing(http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)) as conn:
                        conn.request('GET','/local')
                        assert conn.getresponse().read()==b'OK'
                    assert calls[-1]=='/local' and server.plain_http_rejections==0
            finally:
                server.shutdown()
                thread.join()
        assert server.active_workers==0 and not err.getvalue()
        if secure:assert out.getvalue().count('Rejected plain HTTP')==1
    print('PASS local TLS, plain HTTP rejected before dispatch, counters, worker release, local fixture compatibility')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:verify(Path(tmp))
