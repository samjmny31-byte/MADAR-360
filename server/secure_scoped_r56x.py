"""R49 scoped archive and pilot people gateway: no unfiltered HTML bootstrap or bulk RPC."""
from secure_review_r45_next import argparse, getpass, hashlib, hmac, html, json, os, re, secrets, sqlite3, threading, time, webbrowser, SimpleCookie, BaseHTTPRequestHandler, ThreadingHTTPServer, Path, parse_qs, dump, IDLE, HARD, LOGIN_WINDOW, LOGIN_MAX, login_page, page
from urllib.parse import unquote, quote
import ssl
from pilot_preflight_r56d import validate_pilot
from protection_r54 import install, audit_guard, lease, tls_context
from protection_r54b import check_data_directory
install()
_legacy_page, _legacy_login = page, login_page
def _r54_brand(data):return data.replace(b"R45-NEXT",b"R56X + Workflow").replace(b"</style>",b"body{grid-template-columns:minmax(0,1fr)}.panel{min-width:0;max-width:100%;justify-self:center}.scroll{max-width:100%;overflow:auto}</style>",1)
def page(*args,**kwargs):return _r54_brand(_legacy_page(*args,**kwargs))
def login_page(*args,**kwargs):
    body=_r54_brand(_legacy_login(*args,**kwargs)).decode()
    body=body.replace('بوابة المراجعة المحلية المحمية','بوابة التجربة المحمية').replace('دخول آمن محليًا','تسجيل الدخول').replace('اسم الحساب المحلي','اسم الحساب')
    body=body.replace('class="panel ', 'class="md-login panel ').replace('مدار 360 — R56X + Workflow','مدار 360')
    if os.environ.get('RENDER_EXTERNAL_HOSTNAME'):
        return body.replace('</form>', '</form><a class="md-preview" href="/preview">استعراض ٩ وحدات دون تسجيل</a>'
                            '<a class="md-preview" href="/preview/download">تنزيل المعاينة للعمل دون إنترنت</a>').encode()
    return body.replace('</form>','</form><a class="md-preview" href="https://samjmny31-byte.github.io/MADAR-360/">استعراض ٩ وحدات دون تسجيل</a>').encode()
from scoped_finance_r51c import ROLES
from scoped_portal_r53b import DEPTS
from connected_portals_r53c import PATTERNS
from identity_r56i import IdentityAuth as PortalAuth
import identity_r56i as identity
import runtime_r56j as runtime
import managed_runtime_r56n as managed
import device_sessions_r56m as ds
import devices_r56l as devices
from campus_r57b import Campus as Academic
import campus_r57b as cal, academic_r57 as acad, institutional as ins
from grades_ui_r55b import grades_page
from scoped_academic_r53b_base import CONTROL
from attendance_ui_r55 import attendance_page
from office_ui_r53d import office_page, decorate_office
from daily_workspace_r55d import read_plan, change_plan, validate_supervision_grants
from workdesk_r55f import dashboard as dashboard_glass
import layout_r55g as layout
import studio_r56t as studio
import authority_r56u as authority
import transfer_r56v as transfer
import custody_r56w as custody
import payroll_r56x as payroll
import workflow_r55h as workflow
import handover_r55i as handover
import library_r55j as libraryj
import personal_library_r56e as personal
import accounts_r56f as accountadmin
import lifecycle_r56g as lifecycle
import transition_r56h as transition
from connected_ui_r53c import connected_page
from portal_ui_r53b import portal_page, evaluations_page
from unified_workspace_r53 import decorate, dashboard, overview
from scoped_tasks_r46 import ScopedAuth, Tasks, NotFound, Forbidden, Conflict, ASSIGNMENTS
ROOT=Path(__file__).resolve().parent
SCOPED_COOKIE='madar_scoped_r55b'
def make_secure_server(tasks,auth,port=0,clock=time.monotonic,ssl_context=None,max_workers=16,supervision_grants=None,layout_admins=(),account_admins=(),lan_policy=None):
    from lan_policy_r56p import LanPolicy
    if lan_policy is not None and (not isinstance(lan_policy,LanPolicy) or ssl_context is None):raise ValueError("Explicit LAN policy and TLS required")
    address=lan_policy.address if lan_policy else "127.0.0.1"
    mode="restricted-lan-pilot" if lan_policy else "isolated-pilot"
    if not isinstance(max_workers,int) or not 1<=max_workers<=64:raise ValueError("Invalid worker limit")
    if not isinstance(auth,PortalAuth):raise ValueError("R56I identity-aware auth required")
    if tasks.delegations:raise ValueError("Static delegations must be retired explicitly before R56U")
    audit_guard(auth)
    layout.initialize(auth)
    studio.initialize(auth)
    personal.initialize(auth)
    handover.initialize(auth)
    layout_admins=layout.validate_admin_grants(auth,layout_admins)
    account_admins=accountadmin.validate_grants(account_admins,layout_admins)
    accountadmin.initialize(auth)
    transition.initialize(auth)
    authority.initialize(auth)
    devices.initialize(auth)
    ds.initialize(auth)
    if not ssl_context:
        with auth.connect() as c:
            if c.execute("SELECT 1 FROM device_policy_r56m WHERE required=1").fetchone():raise ValueError("Device policy requires TLS")
    supervision_grants=validate_supervision_grants(supervision_grants if supervision_grants is not None else {})
    scheme="https" if ssl_context else "http"
    cookie_secure="; Secure" if ssl_context else ""
    source=(ROOT/'BYC_MADAR_R50_SCOPED_WORKSPACE.html').read_text(encoding='utf-8')
    forms_source=(ROOT/'BYC_MADAR_R50_FORMS.html').read_bytes()
    sessions={};attempts=[]; lock=threading.RLock(); telemetry=runtime.RuntimeMetrics()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def setup(self):super().setup();self.connection.settimeout(20)
        def send(self,status,body,kind='application/json; charset=utf-8',extra=()):
            if isinstance(body,dict):body=dump(body).encode()
            if status==200 and self.path in ('/dashboard','/portal','/connected') and kind.startswith('text/html'):
                user=self.session()
                links=[]
                if user and user['role']=='operator':links.append(('/reports56y','التقارير'))
                if acad.permitted(user):links.append(('/academic57','التعويضات والنتائج'))
                if user and cal.permitted(user):links.append(('/campus57b','التقويم والتحضير'))
                if user and layout.admin_allowed(user,account_admins):links.append(('/accounts56f','إدارة الحسابات'))
                nav='<nav class="md-nav" aria-label="اختصارات النظام">'+''.join(f'<a href="{url}">{title}</a>' for url,title in links)+'</nav>'
                body=re.sub(b'<body[^>]*>',lambda m:m.group()+nav.encode(),body,count=1)
            from byc_palette import palette, theme_html
            if kind.startswith('text/css') and isinstance(body,bytes):
                body=palette(body.decode()).encode()
            if kind.startswith('text/html') and isinstance(body,bytes):
                body=theme_html(body.decode()).encode()
                style=b'<style id="madar-glass">'+(ROOT/'madar-glass.css').read_bytes()+b'</style>'
                if b'</head>' in body:
                    body=body.replace(b'</head>',style+b'</head>',1)
                else:
                    body=body.replace(b'</style>',b'</style>'+style,1) if b'</style>' in body else body.replace(b'</title>',b'</title>'+style,1)
            self.send_response(status)
            for k,v in [('Content-Type',kind),('Content-Length',str(len(body))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','same-origin'),('Permissions-Policy','camera=(), microphone=(), geolocation=()'),('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'")]+list(extra):self.send_header(k,v)
            self.end_headers();self.wfile.write(body)
        def redirect(self,url,cookie=None):self.send(303,b'',extra=[('Location',url)]+([('Set-Cookie',cookie)] if cookie else []))
        def validhost(self):return (not lan_policy or (lan_policy.allows(self.client_address[0]) and not any(self.headers.get_all(h) for h in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Forwarded-Proto')))) and len(self.headers.get_all('Host',[]))==1 and self.headers.get('Host')==f'{address}:{self.server.server_port}'
        def origin(self):return len(self.headers.get_all('Origin',[]))==1 and self.headers.get('Origin')==f'{scheme}://{address}:{self.server.server_port}'
        def sid(self):
            try:
                if len(self.headers.get_all('Cookie',[]))!=1:return ''
                c=SimpleCookie(self.headers.get('Cookie',''));return c[SCOPED_COOKIE].value if SCOPED_COOKIE in c else ''
            except Exception:return ''
        def session(self,allow_unbound=False):
            sid=self.sid();now=clock()
            with lock:
                for key,x in list(sessions.items()):
                    if now-x['last']>=IDLE or now-x['created']>=HARD:sessions.pop(key,None)
                s=sessions.get(sid)
                if not s:return None
                if lan_policy and s.get('peer')!=self.client_address[0]:return None
                if auth.role(s['user'])!=s['role'] or (s['role']=='operator' and auth.binding(s['user'])!=s['assignment']):sessions.pop(sid,None);return None
                if s['role']=='operator' and not transition.can_access(auth,s['assignment']):sessions.pop(sid,None);return None
                if s['role'] in ('student',*PATTERNS) and auth.subject(s['user'])!=s['subject']:sessions.pop(sid,None);return None
                required,valid=ds.state(auth,s)
                if not valid:sessions.pop(sid,None);return None
                if required and not s.get('device') and not allow_unbound:return None
                s['last']=now;return s.copy()
        def read(self,limit):
            if self.headers.get_all('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:raise ValueError('Invalid request framing')
            length=self.headers.get('Content-Length','')
            if not re.fullmatch(r'[0-9]{1,8}',length):raise ValueError('Invalid content length')
            n=int(length)
            if not 0<n<=limit:raise ValueError('Invalid request size')
            raw=self.rfile.read(n)
            if len(raw)!=n:raise ValueError('Incomplete request')
            return raw
        def deny(self,status=403):self.send(status,{'ok':False,'error':'Forbidden' if status==403 else 'Authentication required'})
        def do_GET(self):
            if not self.validhost():return self.send(404,{'error':'Not found'})
            # Only benign tracking queries on two entry routes are canonicalized.
            # Never reflect the supplied value or normalize API/write routes.
            entry,sep,query=self.path.partition('?')
            if sep and entry in ('/','/login') and query=='utm_source=chatgpt.com':
                return self.redirect(entry)
            if self.path=='/api/v1/platform/health':
                if not ssl_context:return self.send(403,{'error':'TLS required'})
                return self.send(200,{'product':'BYC-MADAR-360','api_major':1,'release':'R56B','mode':mode,'status':'reachable','production':False})
            if self.path in ('/device-session56m','/device-policy56m','/api/device-session56m','/api/device-policy56m','/sessions56m.js'):
                if not ssl_context:return self.deny()
                with lock:
                    x=self.session(allow_unbound=True)
                    if not x:return self.deny(401)
                    if x['role']!='operator':return self.deny()
                    if self.path=='/sessions56m.js':return self.send(200,(ROOT/'sessions56m.js').read_bytes(),'application/javascript; charset=utf-8')
                    if self.path in ('/device-policy56m','/api/device-policy56m'):
                        if not self.session() or not layout.admin_allowed(x,account_admins):return self.deny()
                        if self.path=='/device-policy56m':return self.send(200,ds.page(x['csrf'],True),'text/html; charset=utf-8')
                        return self.send(200,ds.admin_read(auth,x,account_admins,sessions))
                    if self.path=='/device-session56m':return self.send(200,ds.page(x['csrf']),'text/html; charset=utf-8')
                    return self.send(200,{'required':ds.state(auth,x)[0],'bound':bool(x.get('device')),'devices':ds.available(auth,x)})
            # The pending device page needs only these two fixed, non-sensitive stylesheets.
            if self.path in ('/accounts56f.css','/devices56l.css') and ssl_context:
                x=self.session(allow_unbound=True)
                if x and x['role']=='operator':return self.send(200,(ROOT/self.path[1:]).read_bytes(),'text/css; charset=utf-8')
            s=self.session()
            if entry in ('/reports56y','/api/reports56y','/academic57','/academic57.js','/api/academic57','/campus57b','/campus57b.js','/campus57b.css','/api/campus57b'):
                if not s:return self.deny(401)
                if not ssl_context:return self.deny()
                try:
                    if entry.endswith('reports56y'):
                        data=ins.report(auth,tasks,s,supervision_grants,query)
                        auth.log(s['user'],'institution.reports','ok')
                        if entry.startswith('/api/'):return self.send(200,data)
                        return self.send(200,ins.render(data),'text/html; charset=utf-8')
                    module=acad if 'academic57' in entry else cal
                    if not module.permitted(s):return self.deny()
                    if entry.startswith('/api/'):
                        data=module.read(auth,tasks,s)
                        auth.log(s['user'],entry,'ok')
                        return self.send(200,data)
                    file=entry[1:]+('' if '.' in entry else '.html')
                    return self.send(200,(ROOT/file).read_bytes(),{'.html':'text/html','.js':'application/javascript','.css':'text/css'}[Path(file).suffix]+'; charset=utf-8')
                except Forbidden:return self.deny()
                except (ValueError,KeyError,TypeError,Conflict):return self.send(409,{'error':'Invalid scope or data'})
            if not s and self.path in ('/','/login','/dashboard','/desktop/session'):
                x=self.session(allow_unbound=True)
                if x and ds.state(auth,x)[0]:return self.redirect('/device-session56m')
            if self.path=='/' and (not s or s['role']!='operator'):return self.redirect('/login')
            if self.path in ('/desktop/session','/desktop/signed-out'):
                if not ssl_context:return self.send(403,{'error':'TLS required'})
                if self.path=='/desktop/signed-out':
                    if s:return self.redirect('/desktop/session')
                    return self.send(200,page('انتهت الجلسة','<h1>انتهت الجلسة</h1><p>لا توجد جلسة مصادق عليها لهذا الطلب.</p><a href="/login">تسجيل الدخول</a>'),'text/html; charset=utf-8')
                if not s:return self.redirect('/login')
                return self.send(200,page('إدارة الجلسة',f'<h1>إنهاء الجلسة الحالية</h1><p>احفظ عملك قبل تسجيل الخروج. سيُبطل الخادم الجلسة الحالية فقط.</p><form action="/desktop/logout" method="post"><input type="hidden" name="csrf" value="{s["csrf"]}"><button type="submit">تسجيل الخروج الآمن</button></form><p><a href="/login">العودة إلى مساحة العمل</a></p>'),'text/html; charset=utf-8')
            if self.path=='/login':
                if s:return self.redirect('/connected' if s['role'] in PATTERNS else '/portal' if s['role']=='student' else '/dashboard' if s['role']=='operator' else '/audit')
                return self.send(200,login_page(),'text/html; charset=utf-8')
            if self.path=='/api/personal-library56e':
                if not s:return self.deny(401)
                if s['role']!='operator':return self.deny()
                try:return self.send(200,personal.read(auth,tasks,s))
                except Forbidden:return self.deny()
                except (ValueError,TypeError,KeyError):return self.send(409,{'error':'Invalid stored collection'})
            if self.path in ('/library55j','/workdesk55j','/library55j.js','/library55j.css','/api/library55j','/api/reports55j'):
                if not s:return self.deny(401)
                if s['role']!='operator':return self.deny()
                try:
                    a=s['assignment']
                    if self.path in ('/library55j.js','/library55j.css'):return self.send(200,(ROOT/('library56e.js' if self.path.endswith('.js') else 'library56e.css')).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                    if self.path in ('/library55j','/workdesk55j'):
                        content=studio.decorate(libraryj.page(tasks,a,s['csrf'],self.path=='/workdesk55j'),auth,tasks,s,layout_admins)
                        if self.path=='/library55j':content=personal.decorate(content,auth,tasks,s)
                        return self.send(200,content,'text/html; charset=utf-8')
                    auth.log(s['user'],'library55j.read','ok');return self.send(200,libraryj.library(tasks,a) if self.path=='/api/library55j' else libraryj.reports(tasks,a,supervision_grants))
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError,AttributeError):return self.send(409,{'error':'Invalid stored record data'})
            if self.path in ('/handover55i','/api/handover55i','/handover55i.js'):
                if not s:return self.deny(401)
                if not layout.admin_allowed(s,layout_admins):return self.deny()
                if self.path=='/handover55i.js':return self.send(200,(ROOT/'handover_r55i.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/handover55i':return self.send(200,handover.page(s['csrf']),'text/html; charset=utf-8')
                return self.send(200,handover.read(auth))
            if self.path in ('/workflow55h','/api/workflow55h','/workflow55h.js'):
                if not s:return self.deny(401)
                if s['role']!='operator':return self.deny()
                if self.path=='/workflow55h.js':return self.send(200,(ROOT/'workflow_r55h.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/workflow55h':return self.send(200,workflow.page(s['csrf']).replace(b'</body>', '<p style="padding:16px"><a href="/transfer56v">نقل المسؤوليات المؤسسية</a></p></body>'.encode(),1),'text/html; charset=utf-8')
                auth.log(s['user'],'workflow55h.read','ok');return self.send(200,workflow.read(tasks,s['assignment'],supervision_grants))
            if self.path in ('/runtime56j','/api/runtime56j','/runtime56j.js','/runtime56j.css'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/runtime56j':return self.send(200,runtime.page().replace(b'<div id="runtime">','<p><a href="/host56k">إدارة دورة التشغيل</a></p><div id="runtime">'.encode(),1),'text/html; charset=utf-8')
                if self.path.endswith(('.js','.css')):return self.send(200,(ROOT/('runtime56p.js' if lan_policy and self.path.endswith('.js') else self.path[1:])).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                return self.send(200,telemetry.report(self.server)|{'mode':mode,'lan':bool(lan_policy)})
            if self.path in ('/devices56l','/devices56l.js','/devices56l.css','/api/devices56l'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/devices56l':return self.send(200,devices.page(s['csrf']).replace(b'<div id="devices">','<p><a href="/device-policy56m">سياسات الأجهزة والجلسات</a></p><div id="devices">'.encode(),1),'text/html; charset=utf-8')
                if self.path.endswith(('.js','.css')):return self.send(200,(ROOT/('devices56m.js' if self.path.endswith('.js') else self.path[1:])).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                try:return self.send(200,devices.read(auth,s,account_admins))
                except (ValueError,sqlite3.Error):return self.send(409,{'error':'Device registry unavailable'})
            if self.path=='/lan56p':
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                from lan_ui_r56p import page as lan_page
                return self.send(200,lan_page(address,self.server.server_port,lan_policy),'text/html; charset=utf-8')
            if self.path=='/recovery56n':
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                return self.send(200,(ROOT/'recovery56n.html').read_bytes(),'text/html; charset=utf-8')
            if self.path in ('/host56k','/host56k.js','/api/host56k'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/host56k':return self.send(200,(ROOT/'host56k.html').read_bytes().replace(b'<div id="host">','<p><a href="/devices56l">الأجهزة والاتصال المؤسسي</a> <a href="/recovery56n">التحديث والاستعادة</a> <a href="/lan56p">الاتصال المحلي المؤسسي</a></p><div id="host">'.encode(),1),'text/html; charset=utf-8')
                if self.path=='/host56k.js':return self.send(200,(ROOT/'host56p.js' if lan_policy else ROOT/'host56k.js').read_bytes(),'application/javascript; charset=utf-8')
                return self.send(200,{'release':'R56K','phase':getattr(self.server,'managed_phase','UNMANAGED'),'port':self.server.server_port,'mode':mode,'production':False,'lan':bool(lan_policy),'control':'local-cli-only'})
            if self.path in ('/identity56i','/api/identity56i','/identity56i.js','/identity56i.css'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/identity56i':return self.send(200,identity.page().replace(b'<div id="identity">','<p><a href="/runtime56j">مركز التشغيل المحلي</a></p><div id="identity">'.encode(),1),'text/html; charset=utf-8')
                if self.path.endswith(('.js','.css')):return self.send(200,(ROOT/self.path[1:]).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                try:return self.send(200,identity.report(auth,s,account_admins,layout_admins))
                except (ValueError,TypeError,KeyError,sqlite3.Error):return self.send(409,{'error':'Identity or audit integrity failure'})
            if self.path in ('/transition56h','/api/transition56h','/transition56h.js','/transition56h.css'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/transition56h':return self.send(200,transition.page(s['csrf']).replace(b'<div id="transition">','<p><a href="/identity56i">مركز الهوية الوظيفية والتدقيق</a></p><div id="transition">'.encode(),1),'text/html; charset=utf-8')
                if self.path.endswith(('.js','.css')):return self.send(200,(ROOT/self.path[1:]).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                return self.send(200,transition.read(auth,s,account_admins,layout_admins))
            if self.path in ('/lifecycle56g','/api/lifecycle56g','/lifecycle56g.js','/lifecycle56g.css'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/lifecycle56g':return self.send(200,lifecycle.page(s['csrf']).replace(b'<div id="lifecycle">','<p><a href="/transition56h">مركز انتقال التكليف</a></p><div id="lifecycle">'.encode(),1),'text/html; charset=utf-8')
                if self.path.endswith(('.js','.css')):return self.send(200,(ROOT/self.path[1:]).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                return self.send(200,lifecycle.read(auth,s,account_admins,layout_admins))
            if self.path in ('/accounts56f','/api/accounts56f','/accounts56f.css','/accounts56f.js'):
                if not s:return self.deny(401)
                if not ssl_context or not layout.admin_allowed(s,account_admins):return self.deny()
                if self.path=='/accounts56f':return self.send(200,accountadmin.page(s['csrf']).replace(b'<div id="account-manager">',b'<p><a href="/lifecycle56g">Employee lifecycle | &#1583;&#1608;&#1585;&#1577; &#1581;&#1610;&#1575;&#1577; &#1575;&#1604;&#1605;&#1608;&#1592;&#1601;</a></p><div id="account-manager">',1),'text/html; charset=utf-8')
                if self.path.endswith(('.css','.js')):return self.send(200,(ROOT/self.path[1:]).read_bytes(),'text/css; charset=utf-8' if self.path.endswith('.css') else 'application/javascript; charset=utf-8')
                return self.send(200,accountadmin.read(auth,s,account_admins,layout_admins))
            if self.path in ('/payroll56x','/api/payroll56x','/payroll56x.js','/payroll56x.css'):
                if not s:return self.deny(401)
                if not ssl_context or not payroll.permitted(s):return self.deny()
                try:
                    if self.path=='/payroll56x.js':return self.send(200,(ROOT/'payroll56x.js').read_bytes(),'application/javascript; charset=utf-8')
                    if self.path=='/payroll56x.css':return self.send(200,(ROOT/'payroll56x.css').read_bytes(),'text/css; charset=utf-8')
                    if self.path=='/payroll56x':return self.send(200,payroll.page(),'text/html; charset=utf-8')
                    return self.send(200,payroll.read(auth,tasks,s))
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError,sqlite3.Error):return self.send(409,{'error':'Invalid payroll state'})
            if self.path in ('/custody56w','/api/custody56w','/custody56w.js'):
                if not s:return self.deny(401)
                if not ssl_context or not custody.permitted(s):return self.deny()
                try:
                    if self.path=='/custody56w.js':return self.send(200,(ROOT/'custody56w.js').read_bytes(),'application/javascript; charset=utf-8')
                    if self.path=='/custody56w':return self.send(200,custody.page(),'text/html; charset=utf-8')
                    return self.send(200,custody.read(auth,tasks,s))
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError,sqlite3.Error):return self.send(409,{'error':'Invalid custody state'})
            if self.path in ('/transfer56v','/api/transfer56v','/transfer56v.js'):
                if not s:return self.deny(401)
                if not ssl_context or s['role']!='operator':return self.deny()
                try:
                    if self.path=='/transfer56v.js':return self.send(200,(ROOT/'transfer56v.js').read_bytes(),'application/javascript; charset=utf-8')
                    if self.path=='/transfer56v':return self.send(200,transfer.page(),'text/html; charset=utf-8')
                    return self.send(200,transfer.read(auth,tasks,s,supervision_grants))
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError):return self.send(409,{'error':'Invalid transfer state'})
            if self.path in ('/authority56u','/api/authority56u','/authority56u.js','/authority56u.css'):
                with lock:
                    s=self.session()
                    if not s:return self.deny(401)
                    if not ssl_context or s['role']!='operator':return self.deny()
                    if self.path.endswith(('.js','.css')):return self.send(200,(ROOT/self.path[1:]).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                    if self.path=='/authority56u':return self.send(200,authority.page(),'text/html; charset=utf-8')
                    return self.send(200,authority.read(auth,tasks,s,account_admins))
            if self.path in ('/studio56t','/api/studio56t','/api/commands56t','/studio56t.js','/studio56t.css'):
                if not s:return self.deny(401)
                if not ssl_context or s['role']!='operator':return self.deny()
                if self.path in ('/studio56t.js','/studio56t.css'):return self.send(200,(ROOT/self.path[1:]).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                if self.path=='/api/commands56t':return self.send(200,studio.projection(auth,tasks,s))
                if not layout.admin_allowed(s,layout_admins):return self.deny()
                if self.path=='/studio56t':return self.send(200,studio.page().replace(b'</header>',b'<a href="/authority56u">&#1575;&#1604;&#1578;&#1601;&#1608;&#1610;&#1590;</a></header>',1),'text/html; charset=utf-8')
                return self.send(200,studio.admin_data(auth,tasks,s,layout_admins))
            if self.path in ('/layout55g','/api/layout55g','/layout55g.css','/layout55g.js'):
                if not s:return self.deny(401)
                if self.path in ('/layout55g.css','/layout55g.js'):
                    return self.send(200,(ROOT/self.path[1:]).read_bytes(),'text/css; charset=utf-8' if self.path.endswith('.css') else 'application/javascript; charset=utf-8')
                if not layout.admin_allowed(s,layout_admins):return self.deny()
                if self.path=='/layout55g':
                    content=layout.admin_page(s['csrf']).replace(b'<div id="layout-editor">','<p><a href="/studio56t">محرر الوصول السريع</a></p><div id="layout-editor">'.encode(),1)
                    if layout.admin_allowed(s,account_admins):content=content.replace(b'<div id="layout-editor">',b'<p><a href="/accounts56f">Account Manager | &#1573;&#1583;&#1575;&#1585;&#1577; &#1575;&#1604;&#1581;&#1587;&#1575;&#1576;&#1575;&#1578;</a></p><div id="layout-editor">',1)
                    return self.send(200,content,'text/html; charset=utf-8')
                auth.log(s['user'],'layout.read','ok');return self.send(200,layout.admin_data(auth,tasks))
            if self.path not in ('/grades55b','/api/grades55b','/grades55b.js','/attendance55','/api/attendance55','/attendance55.js','/office','/office.js','/office.css','/api/office','/connected','/api/connected','/portal','/portal.js','/portal.css','/api/portal','/evaluations','/api/evaluations','/','/dashboard','/api/overview','/api/daily-planner','/unified.css','/unified.js','/audit','/api/audit','/workspace.js','/api/tasks','/forms','/forms.js','/api/forms','/profile','/profile.js','/api/profile','/archive','/archive.js','/api/archives','/api/people','/people','/people.js','/api/directory','/api/services','/finance','/finance.js','/api/finance','/academic','/academic.js','/api/academic','/learning','/learning.js','/api/learning') and not self.path.startswith(('/api/task/','/api/form/','/api/attachment/','/api/archive/','/api/archive-file/','/api/person/','/api/service/')):return self.send(404,{'error':'Not found'})
            if not s:return self.deny(401) if self.path.startswith('/api/') else self.redirect('/login')
            if self.path in ('/grades55b','/api/grades55b','/grades55b.js'):
                principal=s['subject'] if s['role'] in ('lecturer','student') else s['assignment']
                try:
                    v=tasks.grades55b(principal,s['role'])
                    if self.path=='/grades55b.js':return self.send(200,(ROOT/'grades_r55b.js').read_bytes(),'application/javascript; charset=utf-8')
                    auth.log(s['user'],'grades55b.read','ok')
                    return self.send(200,grades_page(v,s['csrf']) if self.path=='/grades55b' else v|{'csrf':s['csrf']},'text/html; charset=utf-8' if self.path=='/grades55b' else 'application/json; charset=utf-8')
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError,AttributeError):return self.send(409,{'error':'Invalid stored record data'})
            if self.path in ('/attendance55','/api/attendance55','/attendance55.js'):
                principal=s['subject'] if s['role']=='lecturer' else s['assignment']
                try:
                    v=tasks.attendance55(principal,s['role'])
                    if self.path=='/attendance55.js':return self.send(200,(ROOT/'attendance_r55.js').read_bytes(),'application/javascript; charset=utf-8')
                    auth.log(s['user'],'attendance55.read','ok')
                    return self.send(200,attendance_page(v,s['csrf']) if self.path=='/attendance55' else v|{'csrf':s['csrf']},'text/html; charset=utf-8' if self.path=='/attendance55' else 'application/json; charset=utf-8')
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError,AttributeError):return self.send(409,{'error':'Invalid stored record data'})
            if self.path in ('/portal.css','/portal.js'):
                if s['role'] not in ('student','operator',*PATTERNS):return self.deny()
                name='portal_r53b.css' if self.path.endswith('.css') else 'portal_r53b.js'
                return self.send(200,(ROOT/name).read_bytes(),'text/css; charset=utf-8' if name.endswith('.css') else 'application/javascript; charset=utf-8')
            if s['role'] in PATTERNS:
                if self.path not in ('/connected','/api/connected'):return self.deny()
                try:
                    data=tasks.connected(s['subject'],s['role']);auth.log(s['user'],'connected.read','ok',s['role'])
                    content=connected_page(data,s['csrf']) if self.path=='/connected' else data
                    if self.path=='/connected' and s['role']=='lecturer' and s['subject'] in tasks.attendance_grants:
                        content=content.replace(b'</nav>', '<a href="/attendance55">إرسال وتصحيح التحضير</a></nav>'.encode(),1)
                    if self.path=='/connected' and s['role']=='lecturer' and s['subject'] in tasks.grade_grants:
                        content=content.replace(b'</nav>', '<a href="/grades55b">اقتراح الدرجات والتصحيح</a></nav>'.encode(),1)
                    return self.send(200,content,'text/html; charset=utf-8' if self.path=='/connected' else 'application/json; charset=utf-8')
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError,AttributeError):return self.send(409,{'error':'Invalid stored record data'})
            if self.path in ('/connected','/api/connected'):return self.deny()
            if s['role']=='student':
                if self.path not in ('/portal','/api/portal'):return self.deny()
                try:
                    data=tasks.portal(s['subject']);auth.log(s['user'],'portal.read','ok')
                    return self.send(200,portal_page(data,s['csrf']).replace(b'</nav>', '<a href="/grades55b">تظلمات النتائج</a></nav>'.encode(),1) if self.path=='/portal' else data|{'csrf':s['csrf']},'text/html; charset=utf-8' if self.path=='/portal' else 'application/json; charset=utf-8')
                except Forbidden:return self.deny()
                except (Conflict,ValueError,TypeError,KeyError):return self.send(409,{'error':'Invalid stored record data'})
            if self.path in ('/audit','/api/audit'):
                if s['role']!='auditor':return self.deny()
                ok,count=auth.verify();rows=auth.recent() if ok else []
                with self.server.metrics_lock:
                    metrics={'limit':max_workers,'active':self.server.active_workers,'peak':self.server.peak_workers,'rejected':self.server.rejected_connections}
                if self.path=='/api/audit':return self.send(200,{'integrity':ok,'count':count,'events':rows,'connections':metrics})
                summary=f'<div class="security-metrics" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px;margin:16px 0">'+''.join(f'<div style="background:#fff;border:1px solid #e6d9c5;border-radius:15px;padding:14px;min-width:0"><div class="muted">{label}</div><strong style="font-size:26px;color:#000a78">{value}</strong></div>' for label,value in [('أحداث السجل',count),('الاتصالات النشطة',metrics['active']),('سقف الاتصالات',metrics['limit']),('اتصالات مرفوضة',metrics['rejected'])])+'</div>'
                summary+='<div style="background:#fff;border:1px solid #e6d9c5;border-radius:15px;padding:14px;margin-bottom:14px"><b>إدارة الحماية المحلية</b><p class="muted">خزنة المفتاح: AES-256-GCM مع اشتقاق Scrypt. مرساة التدقيق: HMAC-SHA256 مستقلة. يتم تشغيل الأداتين من الطرفية فقط، ولا يفترض أنهما مفعّلتان لمجرد ظهور هذه الصفحة.</p></div>' 
                cells=''.join('<tr>'+''.join('<td>'+html.escape(str(r[k]))+'</td>' for k in ('seq','time','actor','action','outcome','detail'))+'</tr>' for r in rows)
                return self.send(200,page('سجل التدقيق',f'<h1>مركز الحماية والتدقيق | R54B</h1><div class="warn">بيئة مراجعة محلية فقط · الإنتاج محجوب · قاعدة العمل غير مشفرة. النسخ المشفرة والاستعادة عبر أداة الإدارة المحلية R54B، ولا تتاح مفاتيحها من المتصفح.</div><p class="muted">النقل: {scheme.upper()} · حد الاتصالات المتزامنة: {max_workers} · تحقق من مرساة تدقيق مستقلة باستخدام أمر anchor-check؛ لا يعد هذا تحققًا آليًا من المرساة.</p><p>سلامة سلسلة الأحداث: {"متطابقة" if ok else "فشل التحقق"} — {count}</p>{summary}<p class="muted">آخر 100 حدث. لا يعرض محتوى السجلات المؤسسية.</p><div class="scroll"><table><thead><tr><th>رقم</th><th>وقت Unix</th><th>الحساب</th><th>العملية</th><th>الحالة</th><th>التفاصيل</th></tr></thead><tbody>{cells}</tbody></table></div><form method="post" action="/logout"><input type="hidden" name="csrf" value="{s["csrf"]}"><button>خروج</button></form>',True),'text/html; charset=utf-8')
            if s['role']!='operator' or self.path in ('/portal','/api/portal'):return self.deny()
            if self.path=='/workspace.js':return self.send(200,(ROOT/'workspace_tasks_r47.js').read_bytes(),'application/javascript; charset=utf-8')
            assignment=s['assignment']
            def finance_link(content):
                result=decorate_office(decorate(content,tasks,assignment,self.path,s['csrf']),tasks,assignment,self.path)
                if self.path=='/learning' and assignment in DEPTS:
                    result=result.replace(b'</main>', '<p><a href="/evaluations">مراجعة تسليمات التعلم</a> · <a href="/attendance55">اعتماد كشوف التحضير</a></p></main>'.encode(),1)
                if self.path=='/academic' and assignment in (*DEPTS,CONTROL):result=result.replace(b'</main>', '<p><a href="/grades55b">مراجعة الدرجات والتظلمات</a></p></main>'.encode(),1)
                return studio.decorate(libraryj.nav_add(result),auth,tasks,s,layout_admins).replace(b'</body>', '<p style="padding:16px"><a href="/custody56w">العهد والأصول — الحيازة الفعلية</a></p></body>'.encode(),1) if custody.permitted(s) else studio.decorate(libraryj.nav_add(result),auth,tasks,s,layout_admins)
            try:
                if self.path in ('/office','/office.js','/office.css','/api/office'):
                    tasks._office_scope(assignment)
                    if self.path=='/office':return self.send(200,studio.decorate(libraryj.nav_add(office_page(tasks,assignment,s['csrf'])),auth,tasks,s,layout_admins),'text/html; charset=utf-8')
                    if self.path in ('/office.js','/office.css'):return self.send(200,(ROOT/('office_r53d.js' if self.path.endswith('.js') else 'office_r53d.css')).read_bytes(),'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8')
                    result=tasks.office(assignment);auth.log(s['user'],'office.read','ok');return self.send(200,result|{'csrf':s['csrf']})
                if self.path in ('/evaluations','/api/evaluations'):
                    data=tasks.evaluations(assignment);return self.send(200,evaluations_page(data,s['csrf']) if self.path=='/evaluations' else data|{'csrf':s['csrf']},'text/html; charset=utf-8' if self.path=='/evaluations' else 'application/json; charset=utf-8')
                if self.path=='/api/daily-planner':return self.send(200,read_plan(tasks,assignment))
                if self.path=='/unified.css':return self.send(200,(ROOT/'unified_r53.css').read_bytes()+b'\n'+(ROOT/'glass_r55c.css').read_bytes()+b'\n'+(ROOT/'daily_r55d.css').read_bytes()+b'\n'+(ROOT/'workdesk_r55f.css').read_bytes(),'text/css; charset=utf-8')
                if self.path=='/unified.js':return self.send(200,(ROOT/'unified_r53.js').read_bytes()+b'\n'+(ROOT/'glass_extra_r55c.js').read_bytes()+b'\n'+(ROOT/'daily_r55g.js').read_bytes().replace(b'/dashboard#workdesk',b'/workdesk55j')+b'\n'+(ROOT/'workdesk_r55f.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/dashboard' and payroll.permitted(s):
                    result=studio.decorate(libraryj.dashboard(tasks,assignment,s['csrf'],supervision_grants,layout.admin_allowed(s,layout_admins)),auth,tasks,s,layout_admins)
                    return self.send(200,result.replace(b'</body>', ('<aside style="padding:16px"><a href="/payroll56x">إعداد المستحقات والرواتب</a> · <a href="/authority56u">التفويض المؤسسي</a> · <a href="/device-session56m">أمان الجلسة</a>'+ (' · <a href="/custody56w">العهد والأصول</a>' if custody.permitted(s) else '') + '</aside></body>').encode(),1),'text/html; charset=utf-8')
                if self.path=='/dashboard' and custody.permitted(s):return self.send(200,studio.decorate(libraryj.dashboard(tasks,assignment,s['csrf'],supervision_grants,layout.admin_allowed(s,layout_admins)),auth,tasks,s,layout_admins).replace(b'</body>', '<aside style="position:fixed;bottom:12px;left:12px;z-index:50"><a style="display:block;background:#fffaf0;padding:8px 14px;border-radius:12px;color:#56331d" href="/device-session56m">أمان الجلسة</a><a style="display:block;background:#fffaf0;padding:8px 14px;border-radius:12px;color:#56331d" href="/authority56u">التفويض المؤقت</a><a style="display:block;background:#fffaf0;padding:8px 14px;border-radius:12px;color:#56331d" href="/custody56w">العهد والأصول</a></aside></body>'.encode(),1),'text/html; charset=utf-8')
                if self.path=='/dashboard':return self.send(200,studio.decorate(libraryj.dashboard(tasks,assignment,s['csrf'],supervision_grants,layout.admin_allowed(s,layout_admins)),auth,tasks,s,layout_admins).replace(b'</body>', '<aside style="position:fixed;bottom:12px;left:12px;z-index:50"><a style="display:block;background:#fffaf0;padding:8px 14px;border-radius:12px;color:#56331d" href="/device-session56m">أمان الجلسة</a><a style="display:block;background:#fffaf0;padding:8px 14px;border-radius:12px;color:#56331d" href="/authority56u">التفويض المؤقت</a></aside></body>'.encode(),1),'text/html; charset=utf-8')
                if self.path=='/api/overview':return self.send(200,overview(tasks,assignment))
                if self.path in ('/learning','/learning.js','/api/learning'):
                    tasks._learning_scope(assignment)
                    if self.path=='/learning':return self.send(200,finance_link((ROOT/'BYC_MADAR_R52B_LEARNING.html').read_bytes()),'text/html; charset=utf-8')
                    if self.path=='/learning.js':return self.send(200,(ROOT/'workspace_learning_r52b.js').read_bytes(),'application/javascript; charset=utf-8')
                    result=tasks.learning(assignment);auth.log(s['user'],'learning.list','ok');return self.send(200,result|{'csrf':s['csrf']})
                if self.path=='/academic':
                    tasks._academic_scope(assignment);content=(ROOT/'BYC_MADAR_R52_ACADEMIC.html').read_bytes()
                    return self.send(200,finance_link(content),'text/html; charset=utf-8')
                if self.path=='/academic.js':
                    tasks._academic_scope(assignment);return self.send(200,(ROOT/'workspace_academic_r52.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/api/academic':
                    result=tasks.academic(assignment);auth.log(s['user'],'academic.list','ok');return self.send(200,result|{'csrf':s['csrf']})
                if self.path=='/finance':
                    tasks._finance_scope(assignment);return self.send(200,finance_link((ROOT/'BYC_MADAR_R51C_FINANCE.html').read_bytes()),'text/html; charset=utf-8')
                if self.path=='/finance.js':
                    tasks._finance_scope(assignment);return self.send(200,(ROOT/'workspace_finance_r51c.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/api/finance':
                    result=tasks.finance(assignment);auth.log(s['user'],'finance.list','ok');return self.send(200,result|{'csrf':s['csrf']})
                if self.path=='/people':return self.send(200,finance_link((ROOT/'BYC_MADAR_R50_PEOPLE.html').read_bytes()),'text/html; charset=utf-8')
                if self.path=='/people.js':return self.send(200,(ROOT/'workspace_people_r50.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/api/directory':
                    with lock:
                        s=self.session()
                        if not s:return self.deny(401)
                        if s['role']!='operator':return self.deny()
                        result=authority.directory(auth,tasks,s['assignment']);auth.log(s['user'],'directory.list','ok');return self.send(200,result|{'csrf':s['csrf']})
                if self.path=='/api/services':
                    result=tasks.services(assignment);auth.log(s['user'],'service.list','ok');return self.send(200,result)
                if self.path.startswith('/api/person/'):
                    with lock:
                        s=self.session()
                        if not s:return self.deny(401)
                        if s['role']!='operator':return self.deny()
                        result=authority.detail(auth,tasks,s['assignment'],unquote(self.path[len('/api/person/'): ]));auth.log(s['user'],'person.read','ok');return self.send(200,result)
                if self.path.startswith('/api/service/'):
                    result=tasks.service_detail(assignment,unquote(self.path[len('/api/service/'): ]));auth.log(s['user'],'service.read','ok');return self.send(200,result)
                if self.path=='/archive':return self.send(200,finance_link((ROOT/'BYC_MADAR_R50_ARCHIVE.html').read_bytes()),'text/html; charset=utf-8')
                if self.path=='/archive.js':return self.send(200,(ROOT/'workspace_archive_r49.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/api/archives':return self.send(200,tasks.archives(assignment)|{'csrf':s['csrf']})
                if self.path=='/api/people':
                    result=tasks.people(assignment);auth.log(s['user'],'people.list','ok');return self.send(200,result)
                if self.path.startswith('/api/archive/'):
                    id=unquote(self.path[len('/api/archive/'):]);result=tasks.archive_detail(assignment,id);auth.log(s['user'],'archive.read','ok');return self.send(200,result)
                if self.path.startswith('/api/archive-file/'):
                    parts=self.path[len('/api/archive-file/'):].split('/')
                    if len(parts)!=2:raise NotFound()
                    name,raw=tasks.archive_download(assignment,unquote(parts[0]),unquote(parts[1]));auth.log(s['user'],'archive.download','ok');return self.send(200,raw,'application/octet-stream',[('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name,safe=''))])
                if self.path=='/profile':return self.send(200,finance_link((ROOT/'BYC_MADAR_R50_PROFILE.html').read_bytes()),'text/html; charset=utf-8')
                if self.path=='/profile.js':return self.send(200,(ROOT/'workspace_profile_r48.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/api/profile':return self.send(200,tasks.profile(assignment)|{'csrf':s['csrf']})
                if self.path.startswith('/api/attachment/'):
                    parts=self.path[len('/api/attachment/'):].split('/')
                    if len(parts)!=2:raise NotFound()
                    name,raw=tasks.download(assignment,unquote(parts[0]),unquote(parts[1]));auth.log(s['user'],'attachment.read','ok')
                    return self.send(200,raw,'application/octet-stream', [('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name,safe=''))])
                if self.path=='/forms':return self.send(200,finance_link(forms_source),'text/html; charset=utf-8')
                if self.path=='/forms.js':return self.send(200,(ROOT/'workspace_forms_r55f.js').read_bytes(),'application/javascript; charset=utf-8')
                if self.path=='/api/forms':
                    result=tasks.list_forms(assignment);result['csrf']=s['csrf'];return self.send(200,result)
                if self.path.startswith('/api/form/'):return self.send(200,tasks.get_form(assignment,unquote(self.path[len('/api/form/'):])) )
                if self.path=='/api/tasks':
                    result=tasks.listing(assignment);result['csrf']=s['csrf'];return self.send(200,result)
                if self.path.startswith('/api/task/'):
                    id=unquote(self.path[len('/api/task/'):]);result=tasks.get(assignment,id)
                    return self.send(200,result)
                return self.send(200,finance_link(source.encode()),'text/html; charset=utf-8')
            except NotFound:
                auth.log(s['user'],'person.read' if self.path.startswith('/api/person/') else 'service.read' if self.path.startswith('/api/service/') else 'archive.download' if self.path.startswith('/api/archive-file/') else 'archive.read' if self.path.startswith('/api/archive/') else 'attachment.read' if self.path.startswith('/api/attachment/') else 'form.read' if self.path.startswith('/api/form/') else 'task.read','not_found');return self.send(404,{'error':'Not found'})
            except Forbidden:
                if self.path in ('/learning','/learning.js','/api/learning'):auth.log(s['user'],'learning.read','denied')
                return self.deny()
            except (Conflict,ValueError,TypeError,KeyError,AttributeError):return self.send(409,{'error':'Invalid stored record data'})
        def do_POST(self):
            # Serialize mutations with transition locks; session is checked inside the gate.
            started=telemetry.begin()
            with lock:
                entered=telemetry.enter(started)
                try:return self._post_serialized()
                finally:telemetry.finish(started,entered)
        def _post_serialized(self):
            if not self.validhost() or not self.origin():
                if self.path=='/login' and self.validhost():
                    # Do not record credentials, request bodies or raw headers.
                    state='missing' if not self.headers.get_all('Origin') else 'null' if self.headers.get('Origin')=='null' else 'other'
                    print('LOGIN_REJECTED ORIGIN_'+state.upper(),flush=True)
                    return self.send(403,login_page('تعذر التحقق من مصدر الطلب. افتح صفحة الدخول مباشرة من التطبيق أو العنوان المحلي ثم أعد المحاولة.'),'text/html; charset=utf-8')
                return self.deny()
            if self.path=='/login':
                if self.headers.get_content_type()!='application/x-www-form-urlencoded':return self.deny()
                try:
                    f=parse_qs(self.read(8192).decode(),strict_parsing=True,max_num_fields=2);name=f['user'][0];pw=f['password'][0]
                    if any(len(v)!=1 for v in f.values()):raise ValueError()
                except (ValueError,KeyError,UnicodeError):return self.send(400,{'error':'Invalid login form'})
                # Loopback-only global limit; serializes password verification.
                with lock:
                    now=clock();attempts[:]=[t for t in attempts if now-t<LOGIN_WINDOW]
                    if len(attempts)>=LOGIN_MAX:
                        auth.log('anonymous','login','limited');return self.send(429,login_page('تم تجاوز عدد المحاولات؛ أعد المحاولة لاحقًا.'),'text/html; charset=utf-8', [('Retry-After','60')])
                    attempts.append(now);role=auth.authenticate(name,pw)
                    if role=='operator' and not transition.can_access(auth,auth.binding(name)):role=None
                    if not role:
                        auth.log('anonymous','login','denied');return self.send(401,login_page('بيانات الدخول غير صحيحة.'),'text/html; charset=utf-8')
                    for key,x in list(sessions.items()):
                        if now-x['last']>=IDLE or now-x['created']>=HARD:sessions.pop(key,None)
                    sessions.pop(self.sid(),None);
                    if len(sessions)>=128:
                        auth.log(name,'login','limited','session capacity');return self.send(429,login_page('تم بلوغ الحد التجريبي للجلسات.'),'text/html; charset=utf-8')
                    sid=secrets.token_urlsafe(32);sessions[sid]={'user':name,'role':role,'csrf':secrets.token_urlsafe(32),'created':now,'last':now,'peer':self.client_address[0],'assignment':auth.binding(name) if role=='operator' else None,'subject':auth.subject(name) if role in ('student',*PATTERNS) else None};auth.log(name,'login','ok',role)
                return self.redirect('/device-session56m' if ds.state(auth,sessions[sid])[0] else '/connected' if role in PATTERNS else '/portal' if role=='student' else '/dashboard' if role=='operator' else '/audit',f'{SCOPED_COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict{cookie_secure}')
            if self.path in ('/api/device-session56m/action','/api/device-policy56m/action'):
                x=self.session(allow_unbound=self.path=='/api/device-session56m/action')
                if not x:return self.deny(401)
                if not ssl_context or x['role']!='operator' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),x['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192))
                    if self.path=='/api/device-policy56m/action':
                        name=ds.change_policy(auth,x,account_admins,b)
                        for k,y in list(sessions.items()):
                            if y['user']==name:sessions.pop(k,None)
                        return self.send(200,ds.admin_read(auth,x,account_admins,sessions))
                    current=sessions[self.sid()]
                    if not isinstance(b,dict):raise ValueError()
                    if b=={'op':'cancel'}:
                        sessions.pop(self.sid(),None);auth.log(x['user'],'logout','ok')
                        return self.send(200,{'cancelled':True},extra=[('Set-Cookie',f'{SCOPED_COOKIE}=; Path=/; HttpOnly; SameSite=Strict{cookie_secure}; Max-Age=0')])
                    if set(b)=={'op','id'} and b['op']=='challenge':
                        current.pop('device_challenge',None)
                        payload=ds.challenge(auth,x,b['id'],f'{scheme}://{address}:{self.server.server_port}')
                        current['device_challenge']=payload
                        return self.send(200,{'challenge':payload,'expires_in':ds.TTL})
                    if set(b)=={'op','signature'} and b['op']=='verify':
                        payload=current.pop('device_challenge',None)
                        did=ds.verify(auth,x,payload,b['signature'])
                        current['device']=did
                        # Rotate bearer cookie and CSRF after elevation; old cookie is unusable.
                        sid=secrets.token_urlsafe(32);current['csrf']=secrets.token_urlsafe(32);sessions[sid]=sessions.pop(self.sid())
                        return self.send(200,{'bound':True},extra=[('Set-Cookie',f'{SCOPED_COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict{cookie_secure}')])
                    raise ValueError()
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Device session conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid device session request'})
            s=self.session()
            if not s:return self.deny(401)
            if self.path in ('/api/academic57/action','/api/campus57b/action'):
                module=acad if 'academic57' in self.path else cal
                if not ssl_context or not module.permitted(s) or self.headers.get_content_type()!='application/json' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']):return self.deny()
                try:
                    result=module.change(auth,tasks,s,json.loads(self.read(65536)))
                    auth.log(s['user'],self.path,'ok',result['id'])
                    return self.send(200,result)
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Conflict'})
                except (ValueError,TypeError,KeyError):return self.send(400,{'error':'Invalid request'})
            if self.path=='/api/devices56l/action':
                if not ssl_context or not layout.admin_allowed(s,account_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192));result=devices.change(auth,s,account_admins,b)
                    if b['op']=='revoke':
                        for k,x in list(sessions.items()):
                            if x.get('device')==b['id']:sessions.pop(k,None)
                    return self.send(200,result)
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Device state conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid device change'})
            if self.path=='/api/transition56h/action':
                if not ssl_context or not layout.admin_allowed(s,account_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192))
                    with lock:
                        current=self.session()
                        if not current:return self.deny(401)
                        result,name=transition.change(auth,current,account_admins,layout_admins,b)
                        if name:
                            for key,x in list(sessions.items()):
                                if x['user']==name:sessions.pop(key,None)
                    return self.send(200,result)
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Transition conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid transition'})
            if self.path=='/api/lifecycle56g/suspend':
                if not ssl_context or not layout.admin_allowed(s,account_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192))
                    with lock:
                        current=self.session()
                        if not current:return self.deny(401)
                        result=lifecycle.suspend(auth,current,account_admins,layout_admins,b)
                        for key,x in list(sessions.items()):
                            if x['user'] in b['accounts']:sessions.pop(key,None)
                    return self.send(200,result)
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Lifecycle revision or account conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid lifecycle change'})
            if self.path=='/api/accounts56f/action':
                if not ssl_context or not layout.admin_allowed(s,account_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192))
                    with lock:
                        current=self.session()
                        if not current:return self.deny(401)
                        transition.check_account_change(auth,b)
                        result=accountadmin.change(auth,current,account_admins,layout_admins,b)
                        for key,x in list(sessions.items()):
                            if x['user']==b['name']:sessions.pop(key,None)
                    return self.send(200,result)
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Account conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid account change'})
            if self.path=='/api/personal-library56e/action':
                if s['role']!='operator' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:return self.send(200,personal.change(auth,tasks,s,json.loads(self.read(65536))))
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Revision conflict'})
                except (ValueError,TypeError,KeyError):return self.send(400,{'error':'Invalid collections'})
            if self.path=='/api/handover55i/action':
                if not layout.admin_allowed(s,layout_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(262144))
                    with lock:
                        current=self.session()
                        if not current:return self.deny(401)
                        transition.check_confirm(auth,b)
                        result=handover.change(auth,tasks,current,layout_admins,b)
                    return self.send(200,result)
                except Forbidden:return self.deny()
                except NotFound:return self.send(404,{'error':'Not found'})
                except Conflict:return self.send(409,{'error':'Revision or inventory conflict'})
                except (ValueError,TypeError,KeyError):return self.send(400,{'error':'Invalid handover'})
            if self.path=='/api/workflow55h/action':
                if s['role']!='operator' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(16384));auth.log(s['user'],'workflow55h.action','attempt');r=workflow.recurring(tasks,auth,s['assignment'],supervision_grants,b) if isinstance(b,dict) and b.get('op')=='repeat' else workflow.change(tasks,s['assignment'],supervision_grants,b);auth.log(s['user'],'workflow55h.action','ok',r['id']);return self.send(200,r)
                except Forbidden:return self.deny()
                except NotFound:return self.send(404,{'error':'Not found'})
                except Conflict:return self.send(409,{'error':'Revision conflict'})
                except (ValueError,TypeError,KeyError):return self.send(400,{'error':'Invalid workflow'})
            if self.path=='/api/payroll56x/action':
                if not ssl_context or not payroll.permitted(s) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192));auth.log(s['user'],'payroll56x.action','attempt')
                    r=payroll.change(auth,tasks,s,b)
                    auth.log(s['user'],'payroll56x.action','ok',r['id']);return self.send(200,r)
                except Forbidden:return self.deny()
                except NotFound:return self.send(404,{'error':'Not found'})
                except Conflict:return self.send(409,{'error':'Payroll conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid payroll action'})
            if self.path=='/api/custody56w/action':
                if not ssl_context or not custody.permitted(s) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192));auth.log(s['user'],'custody56w.action','attempt')
                    r=custody.change(auth,tasks,s,b)
                    auth.log(s['user'],'custody56w.action','ok',r['id']);return self.send(200,r)
                except Forbidden:return self.deny()
                except NotFound:return self.send(404,{'error':'Not found'})
                except Conflict:return self.send(409,{'error':'Custody conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid custody action'})
            if self.path=='/api/transfer56v/action':
                if not ssl_context or s['role']!='operator' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:
                    b=json.loads(self.read(8192));auth.log(s['user'],'transfer56v.action','attempt')
                    r=transfer.transfer(auth,tasks,s,supervision_grants,b)
                    auth.log(s['user'],'transfer56v.action','ok',r['id']);return self.send(200,r)
                except Forbidden:return self.deny()
                except NotFound:return self.send(404,{'error':'Not found'})
                except Conflict:return self.send(409,{'error':'Transfer conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid transfer'})
            if self.path=='/api/authority56u/action':
                if not ssl_context or s['role']!='operator' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:return self.send(200,authority.change(auth,tasks,s,account_admins,json.loads(self.read(8192))))
                except Forbidden:return self.deny()
                except NotFound:return self.send(404,{'error':'Not found'})
                except Conflict:return self.send(409,{'error':'Delegation conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid delegation'})
            if self.path=='/api/studio56t/action':
                if not ssl_context or not layout.admin_allowed(s,layout_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']) or self.headers.get_content_type()!='application/json':return self.deny()
                try:return self.send(200,studio.change(auth,tasks,s,layout_admins,json.loads(self.read(8192))))
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Studio revision conflict'})
                except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):return self.send(400,{'error':'Invalid studio change'})
            if self.path=='/api/layout55g/action':
                if not layout.admin_allowed(s,layout_admins) or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']):return self.deny()
                if self.headers.get_content_type()!='application/json':return self.deny()
                try:return self.send(200,layout.change(auth,tasks,s,layout_admins,json.loads(self.read(16384))))
                except Forbidden:return self.deny()
                except Conflict:return self.send(409,{'error':'Revision conflict'})
                except (ValueError,TypeError,KeyError):return self.send(400,{'error':'Invalid layout'})
            if self.path in ('/logout','/desktop/logout'):
                if self.path=='/desktop/logout' and not ssl_context:return self.deny()
                if self.headers.get_content_type()!='application/x-www-form-urlencoded':return self.deny()
                try:
                    f=parse_qs(self.read(8192).decode(),strict_parsing=True,max_num_fields=1)
                    if set(f)!={'csrf'} or len(f['csrf'])!=1:raise ValueError()
                    csrf=f['csrf'][0]
                except (ValueError,KeyError,UnicodeError):return self.deny()
                if not hmac.compare_digest(csrf,s['csrf']):return self.deny()
                with lock:sessions.pop(self.sid(),None)
                auth.log(s['user'],'logout','ok');return self.redirect('/desktop/signed-out' if self.path=='/desktop/logout' else '/login',f'{SCOPED_COOKIE}=; Path=/; HttpOnly; SameSite=Strict{cookie_secure}; Max-Age=0')
            if self.path=='/api/grades55b/action':
                if s['role'] not in ('lecturer','operator','student') or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']):return self.deny()
                if self.headers.get_content_type()!='application/json':return self.send(400,{'error':'Invalid content type'})
                principal=s['subject'] if s['role'] in ('lecturer','student') else s['assignment'];operation='grades55b.action'
                try:
                    body=json.loads(self.read(65536));auth.log(s['user'],operation,'attempt')
                    result=tasks.grades55b_action(principal,s['role'],body);auth.log(s['user'],operation,'ok');return self.send(200,result)
                except Forbidden:auth.log(s['user'],operation,'denied');return self.deny()
                except NotFound:auth.log(s['user'],operation,'not_found');return self.send(404,{'error':'Not found'})
                except Conflict:auth.log(s['user'],operation,'conflict');return self.send(409,{'error':'Record changed or duplicate'})
                except (ValueError,TypeError,KeyError,AttributeError):return self.send(400,{'error':'Invalid record update'})
                except Exception:return self.send(500,{'error':'Storage failure'})
            if self.path=='/api/attendance55/action':
                if s['role'] not in ('lecturer','operator') or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']):return self.deny()
                if self.headers.get_content_type()!='application/json':return self.send(400,{'error':'Invalid content type'})
                principal=s['subject'] if s['role']=='lecturer' else s['assignment'];operation='attendance55.action'
                try:
                    body=json.loads(self.read(65536));auth.log(s['user'],operation,'attempt')
                    result=tasks.attendance55_action(principal,s['role'],body);auth.log(s['user'],operation,'ok');return self.send(200,result)
                except Forbidden:auth.log(s['user'],operation,'denied');return self.deny()
                except NotFound:auth.log(s['user'],operation,'not_found');return self.send(404,{'error':'Not found'})
                except Conflict:auth.log(s['user'],operation,'conflict');return self.send(409,{'error':'Record changed or duplicate'})
                except (ValueError,TypeError,KeyError,AttributeError):return self.send(400,{'error':'Invalid record update'})
                except Exception:return self.send(500,{'error':'Storage failure'})
            if self.path in ('/api/portal/action','/api/evaluations/action'):
                portal=self.path=='/api/portal/action'
                if s['role']!=('student' if portal else 'operator') or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']):return self.deny()
                if self.headers.get_content_type()!='application/json':return self.send(400,{'error':'Invalid content type'})
                operation='portal.action' if portal else 'evaluation.action'
                try:
                    body=json.loads(self.read(65536));auth.log(s['user'],operation,'attempt')
                    result=tasks.portal_action(s['subject'],body) if portal else tasks.evaluate(s['assignment'],body)
                    auth.log(s['user'],operation,'ok');return self.send(200,result)
                except NotFound:auth.log(s['user'],operation,'not_found');return self.send(404,{'error':'Not found'})
                except Forbidden:auth.log(s['user'],operation,'denied');return self.deny()
                except Conflict:auth.log(s['user'],operation,'conflict');return self.send(409,{'error':'Record changed or duplicate; reload before editing'})
                except (ValueError,TypeError,KeyError,AttributeError):return self.send(400,{'error':'Invalid record update'})
                except Exception:return self.send(500,{'error':'Storage failure'})
            if self.path not in ('/api/daily-planner/action','/api/office/action','/api/tasks/update','/api/forms/action','/api/forms/attach','/api/archives/search','/api/services/action','/api/finance/action','/api/academic/action','/api/learning/action') or s['role']!='operator' or not hmac.compare_digest(self.headers.get('X-Madar-Token',''),s['csrf']):
                auth.log(s['user'],'learning.action' if self.path=='/api/learning/action' else 'attachment.write' if self.path=='/api/forms/attach' else 'form.write' if self.path=='/api/forms/action' else 'task.write','denied');return self.deny()
            operation={'/api/daily-planner/action':'planner.action','/api/office/action':'office.action','/api/forms/action':'form.action','/api/forms/attach':'form.attach','/api/tasks/update':'task.update','/api/archives/search':'archive.search','/api/services/action':'service.action','/api/finance/action':'finance.action','/api/academic/action':'academic.action','/api/learning/action':'learning.action'}[self.path]
            if self.headers.get_content_type()!='application/json':return self.send(400,{'error':'Invalid content type'})
            try:
                body=json.loads(self.read(1500000 if operation=='form.attach' else 65536));
                if operation=='archive.search' and (not isinstance(body,dict) or set(body)!={'query'}):raise ValueError('Invalid search')
                auth.log(s['user'],operation,'attempt')
                result=change_plan(tasks,s['assignment'],body) if operation=='planner.action' else tasks.office_action(s['assignment'],body) if operation=='office.action' else tasks.learning_action(s['assignment'],body) if operation=='learning.action' else tasks.academic_action(s['assignment'],body) if operation=='academic.action' else tasks.finance_action(s['assignment'],body) if operation=='finance.action' else tasks.service_action(s['assignment'],body) if operation=='service.action' else tasks.archives(s['assignment'],body['query']) if operation=='archive.search' and isinstance(body,dict) and set(body)=={'query'} else tasks.attach(s['assignment'],body) if operation=='form.attach' else tasks.mutate(s['assignment'],body) if operation=='form.action' else tasks.update(s['assignment'],body)
                auth.log(s['user'],operation,'ok');return self.send(200,result)
            except NotFound:auth.log(s['user'],operation,'not_found');return self.send(404,{'error':'Not found'})
            except Forbidden:auth.log(s['user'],operation,'denied');return self.deny()
            except Conflict:auth.log(s['user'],operation,'conflict');return self.send(409,{'error':'Record changed or duplicate; reload before editing'})
            except (ValueError,TypeError,KeyError,AttributeError):auth.log(s['user'],operation,'invalid');return self.send(400,{'error':'Invalid record update'})
            except Exception:return self.send(500,{'error':'Storage failure'})
    class LocalServer(ThreadingHTTPServer):
        request_queue_size=32
        daemon_threads=False
        def __init__(self,*args):
            self.plain_http_rejections=0
            self.worker_slots_limit=max_workers
            self.worker_slots=threading.BoundedSemaphore(max_workers)
            self.metrics_lock=threading.Lock();self.active_workers=0;self.rejected_connections=0;self.peak_workers=0
            super().__init__(*args)
        def process_request(self,request,address):
            if not self.worker_slots.acquire(blocking=False):
                with self.metrics_lock:self.rejected_connections+=1
                self.shutdown_request(request);return
            with self.metrics_lock:
                self.active_workers+=1;self.peak_workers=max(self.peak_workers,self.active_workers)
            try:super().process_request(request,address)
            except BaseException:
                self.release_worker();raise
        def release_worker(self):
            with self.metrics_lock:self.active_workers-=1
            self.worker_slots.release()
        def finish_request(self,request,client_address):
            # Reject local cleartext checks before constructing the HTTP handler.
            # The TLS handshake stays on a bounded worker, never on the accept loop.
            if ssl_context and self.server_address[0]=='127.0.0.1' and client_address[0]=='127.0.0.1':
                request.settimeout(20)
                try:
                    request.do_handshake()
                except ssl.SSLError as exc:
                    if exc.reason!='HTTP_REQUEST':
                        raise
                    with self.metrics_lock:
                        self.plain_http_rejections+=1
                        count=self.plain_http_rejections
                    if count==1 or count%3600==0:
                        print('Rejected plain HTTP on local TLS listener; count=%d' % count,flush=True)
                    return
            super().finish_request(request,client_address)
        def process_request_thread(self,request,address):
            try:super().process_request_thread(request,address)
            finally:self.release_worker()
        def get_request(self):
            sock,addr=super().get_request()
            if lan_policy and not lan_policy.allows(addr[0]):
                sock.close()
                with self.metrics_lock:self.rejected_connections+=1
                raise OSError('Peer not allowed')
            if ssl_context:
                try:sock=ssl_context.wrap_socket(sock,server_side=True,do_handshake_on_connect=False)
                except BaseException:sock.close();raise
            return sock,addr
    srv=LocalServer((address,port),Handler)
    return srv

def main():
    p=argparse.ArgumentParser();p.add_argument('--auth',type=Path,default=ROOT/'r55b_scoped_data'/'auth.sqlite3');p.add_argument('--database',type=Path,default=ROOT/'r55b_scoped_data'/'review.sqlite3');p.add_argument('--port',type=int,default=8780);p.add_argument('--pilot-grants',type=Path);p.add_argument('--pilot-delegations',type=Path);p.add_argument('--no-browser',action='store_true');p.add_argument('--create-account');p.add_argument('--assignment',choices=sorted(ASSIGNMENTS));p.add_argument('--student');p.add_argument('--guardian');p.add_argument('--lecturer');p.add_argument('--connected-grants',type=Path);p.add_argument('--attendance-grants',type=Path);p.add_argument('--grade-grants',type=Path);p.add_argument('--supervision-grants',type=Path);p.add_argument('--layout-admin',action='append',default=[]);p.add_argument('--account-admin',action='append',default=[]);p.add_argument('--role',choices=['operator','auditor'],default='operator');p.add_argument('--disable-account');p.add_argument('--verify-audit',action='store_true');p.add_argument('--cert',type=Path);p.add_argument('--tls-key',type=Path);a=p.parse_args()
    if a.auth.name!='auth.sqlite3' or a.database.name!='review.sqlite3' or a.auth.resolve().parent!=a.database.resolve().parent:p.error('Use auth.sqlite3 and review.sqlite3 in the same isolated directory')
    if a.auth.is_symlink() or a.database.is_symlink():p.error('Symlink database denied')
    if os.name!='nt':os.umask(0o077)
    check_data_directory(a.auth.parent)
    with lease(a.auth.resolve().parent):run(a,p)

def run(a,p):
    if not any((a.create_account,a.disable_account,a.verify_audit)):
        try: validate_pilot(a.auth.parent.parent,a.auth,a.database,a.cert,a.tls_key)
        except (ValueError,OSError,sqlite3.Error) as exc: p.error('Pilot preflight failed: '+str(exc))
        print('PILOT PREFLIGHT: PASS',flush=True)
    if a.auth.resolve()==a.database.resolve():p.error('Databases must be separate')
    if (a.auth.parent/'RESTORE_IN_PROGRESS').exists():p.error('Incomplete restore; use a different directory')
    auth=PortalAuth(a.auth)
    audit_guard(auth)
    if sum(bool(x) for x in (a.student,a.guardian,a.lecturer))>1:p.error('Choose one portal identity')
    if (a.guardian or a.lecturer) and not a.create_account:p.error('Connected identity requires --create-account')
    cg=json.loads(a.connected_grants.read_text(encoding='utf-8')) if a.connected_grants else None
    ag=json.loads(a.attendance_grants.read_text(encoding='utf-8')) if a.attendance_grants else None
    gg=json.loads(a.grade_grants.read_text(encoding='utf-8')) if a.grade_grants else None
    if a.create_account and (a.guardian or a.lecturer):
        if a.assignment or a.role!='operator' or not a.database.is_file():p.error('Connected account requires existing pilot database and no staff assignment')
        subject=a.guardian or a.lecturer;role='guardian' if a.guardian else 'lecturer'
        Academic(a.database,connected_grants=cg).connected(subject,role)
        pw=getpass.getpass('Password (14+ characters): ')
        if pw!=getpass.getpass('Confirm password: '):p.error('Passwords do not match')
        auth.create_connected(a.create_account,pw,subject);print('Synthetic connected account created');return
    if a.student and not a.create_account:p.error("--student requires --create-account")
    if a.create_account and a.student:
        if a.assignment or a.role!='operator':p.error("Student account cannot have staff role or assignment")
        if not a.database.is_file():p.error("Existing pilot database required")
        Academic(a.database).portal(a.student)
        pw=getpass.getpass("Password (14+ characters): ")
        if pw!=getpass.getpass("Confirm password: "):p.error("Passwords do not match")
        auth.create_portal(a.create_account,pw,a.student);print("Synthetic student account created");return
    if a.create_account:
        if (a.role=='operator') != bool(a.assignment):p.error('Operator requires --assignment; auditor must not have an assignment')
        pw=getpass.getpass('Password (14+ characters): ')
        if pw!=getpass.getpass('Confirm password: '):p.error('Passwords do not match')
        if a.assignment:
            handover.initialize(auth); transition.initialize(auth)
            if not transition.can_access(auth,a.assignment):p.error("Assignment transition locked or identity unresolved")
            auth.create_bound(a.create_account,pw,a.assignment)
        else:auth.create(a.create_account,pw,'auditor')
        print('Scoped pilot account created');return
    if a.disable_account:auth.disable(a.disable_account);print('Account disabled');return
    if a.verify_audit:
        ok,count=auth.verify();print(f'Audit integrity: {ok}; events: {count}');raise SystemExit(0 if ok else 1)
    with auth.connect() as c:
        if not c.execute("SELECT 1 FROM accounts a JOIN assignment_bindings b ON a.name=b.name WHERE a.active=1 AND a.role='operator'").fetchone():p.error('Create a bound pilot account first')
    if not a.cert or not a.tls_key:p.error('TLS certificate and key required; run protection_r54.py tls-init first')
    ctx=tls_context(a.cert,a.tls_key)
    grants=json.loads(a.pilot_grants.read_text(encoding='utf-8')) if a.pilot_grants else {};srv=make_secure_server(Academic(a.database,grants,json.loads(a.pilot_delegations.read_text(encoding='utf-8')) if a.pilot_delegations else None,connected_grants=cg,attendance_grants=ag,grade_grants=gg),auth,a.port,ssl_context=ctx,supervision_grants=json.loads(a.supervision_grants.read_text(encoding='utf-8')) if a.supervision_grants else None,layout_admins=a.layout_admin,account_admins=a.account_admin);url=f'https://127.0.0.1:{srv.server_port}/';print(f'R56P LOCAL RUNTIME / R56B CLIENT CONTRACT: {url}\nNo production data. No LAN access.',flush=True)
    if not a.no_browser:webbrowser.open(url)
    managed.serve(srv,a.auth.parent.parent)
if __name__=='__main__':main()
