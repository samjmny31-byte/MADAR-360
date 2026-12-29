"""Run synthetic staff smoke tests with no access to hosted accounts."""
import json, re, secrets, ssl, subprocess, tempfile, threading, shutil
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
import sys,contextlib
if sys.argv[1:]!=["--tls-only"]:
    from playwright.sync_api import sync_playwright
else:sync_playwright=contextlib.nullcontext
from hosted import Staff, verifier

class FakeState:
    def save(self):
        pass

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def do_GET(self):
        if self.path=="/login":
            self.send_response(200)
            self.send_header("Content-Type","text/html")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(b'<meta name=viewport content="width=device-width"><form method=post><input name=user><input name=password type=password><button>Test</button></form>')
        elif not self.server.staff.handle(self,None):
            self.send_error(404)
    def do_POST(self):
        if not self.server.staff.handle(self,self.rfile.read(int(self.headers["Content-Length"]))):
            self.send_error(400)

def exercise(browser,url,user,initial,width,height):
    mobile=width<600
    ctx=browser.new_context(ignore_https_errors=True,is_mobile=mobile,has_touch=mobile,viewport=dict(width=width,height=height),service_workers="block")
    ctx.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url+"/") else r.abort())
    page=ctx.new_page()
    page.set_default_timeout(3500)
    def login(pw):
        page.goto(url+"/login")
        page.fill("input[name=user]",user)
        page.fill("input[name=password]",pw)
        page.click("button")
    def verify():
        assert page.url==url+"/staff",page.url
        assert user in page.inner_text("body")
        dims=page.evaluate("[document.documentElement.scrollWidth,window.innerWidth]")
        assert dims[0]<=dims[1],dims
    def logout():
        page.click("button[name=logout]")
        page.wait_for_url(url+"/login")
        page.goto(url+"/staff")
        assert page.url==url+"/login"
    pw=secrets.token_urlsafe(20)
    login(initial)
    verify()
    page.fill("[name=new]",pw)
    page.fill("[name=confirm]",pw)
    page.click("form:has([name=new]) button")
    verify()
    assert not page.is_visible("[name=new]")
    assert page.is_visible("h1")
    logout()
    login(initial)
    assert page.url==url+"/login" and not page.is_visible('h1')
    login(pw)
    verify()
    assert not page.is_visible("[name=new]")
    page.click('details:has([name=new]) summary')
    verify()
    assert page.is_visible('[name=current]')
    logout()
    ctx.close()
    print(f"{width}x{height} PASS initial, rotation, home, logout, revoked password, re-login, optional change, no page overflow")

def loopback(url,user,initial,cert):
    import urllib.request,urllib.error,http.cookiejar
    from urllib.parse import urlencode
    cj=http.cookiejar.CookieJar()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(cj),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(cert))))
    def req(path="/staff",code=200,**data):
        try:r=opener.open(url+path,urlencode(data).encode() if data else None,timeout=4)
        except urllib.error.HTTPError as e:r=e
        assert r.status==code,(r.status,code)
        return r.url,r.read().decode()
    def hidden(body,field):
        return re.search('name='+field+' value="([^"]+)"',body)[1]
    path,tmp=req('/login',user=user,password=initial)
    assert 'name=new' in tmp and '<h1>' not in tmp
    old=next(iter(cj)).value
    new=secrets.token_urlsafe(24)
    _,home=req(csrf=hidden(tmp,'csrf'),new=new,confirm=new)
    assert '<h1>' in home and next(iter(cj)).value!=old
    csrf=hidden(home,'csrf')
    ticket=hidden(home,'ticket')
    title='smoke-'+user
    _,task=req(csrf=csrf,ticket=ticket,action="add",title=title)
    assert task.count(title)==1
    _,task=req(csrf=csrf,ticket=ticket,action="add",title=title)
    assert task.count(title)==1
    _,task=req(csrf=csrf,ticket=ticket,action="finish")
    assert 'value="reopen"' in task
    path,_=req(csrf=csrf,logout=1)
    assert path.endswith('/login') and not list(cj)
    assert req()[0].endswith('/login')
    req('/login',401,user=user,password=initial)
    _,home=req('/login',user=user,password=new)
    assert '<h1>' in home and '<details>' in home and home.count('smoke-')==1 and title in home
    req(csrf=hidden(home,'csrf'),logout=1)
    print(user,'TLS PASS rotation, home, dedup, finish, logout, disabled password, re-login, task isolation')
def main():
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        db=Path(tmp)/"test.sqlite"
        key,crt=Path(tmp)/"k.pem",Path(tmp)/"c.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1","-keyout",str(key),"-out",str(crt)],check=True,stderr=subprocess.DEVNULL)
        initial=secrets.token_urlsafe(32)
        seed={"byc"+str(i):secrets.token_hex(48) for i in range(1,52)}
        for i in (1,2,3):
            seed["byc"+str(i)]=verifier(initial,secrets.token_bytes(16)).hex()
        with HTTPServer(("127.0.0.1",0),Handler) as server:
            server.staff=Staff(db,FakeState(),json.dumps(seed))
            tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(crt,key)
            server.socket=tls.wrap_socket(server.socket,server_side=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            if __import__('sys').argv[1:]==['--tls-only']:
                try:
                    for i in (1,2,3):
                        loopback("https://127.0.0.1:"+str(server.server_port),"byc"+str(i),initial,crt)
                finally:server.shutdown()
                return
            browser=pw.chromium.launch(executable_path=shutil.which("chromium"),args=["--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
            try:
                for i,(w,h) in enumerate([(1440,900),(390,844),(320,640)],1):
                    exercise(browser,"https://127.0.0.1:"+str(server.server_port),"byc"+str(i),initial,w,h)
            finally:
                browser.close()
                server.shutdown()
if __name__=="__main__":
    main()
