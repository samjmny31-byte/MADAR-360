"""Encrypted demo on Render. No database imports or public registration."""
import os, json, ssl, threading, tempfile, re, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from init_r55b_demo import initialize
import preview_routes
import secure_scoped_r56x as server
from protection_r54 import tls_context

ROLES = 'lecturer department student guardian audit control dean'.split()

import os,html,json,re
from datetime import date,datetime,timezone,timedelta
import hashlib,hmac,secrets,time,sqlite3
from urllib.parse import parse_qs
from http.cookies import SimpleCookie
from contextlib import closing

def verifier(password,salt):
    return salt+hashlib.scrypt(password.encode(),salt=salt,n=32768,r=8,p=1,dklen=32,maxmem=67108864)

FIELDS={'course':('مقترحات المقررات','اسم المقرر','الساعات المعتمدة',12),
        'finance':('طلبات مالية','غرض الطلب','المبلغ بالريال اليمني',999999999),
        'admin':('المراسلات الإدارية','موضوع المذكرة','مدة الإنجاز بالأيام',365)}
STAGES={'draft':'مسودة','sent':'بانتظار المراجعة','reviewed':'تمت المراجعة','returned':'معادة للتصحيح'}

def record_action(db,roles,u,ticket,action,f):
    if u not in roles:return 403
    _,kind,boss=roles[u]
    if action=='draft':
        title=f.get('title',[''])[0].strip()
        val=f.get('amount',[''])[0].strip()
        if not 1<=len(title)<=120 or not val.isdecimal() or len(val)>9 or not 1<=int(val)<=FIELDS[kind][3]:return 400
        if db.execute('select count(*) from staff_records where owner=?',(u,)).fetchone()[0]>=300:return 409
        cur=db.execute("insert into staff_records values(?,?,?,?,?,null,'draft') on conflict(ticket) do nothing",(ticket,u,kind,title,int(val)))
        if not cur.rowcount:return 409
    elif action=='submit' and boss in roles and boss!=u:
        cur=db.execute("update staff_records set reviewer=?,stage='sent' where ticket=? and owner=? and kind=? and stage='draft'",(boss,ticket,u,kind))
    elif action in ('reviewed','returned'):
        row=db.execute("select owner,kind from staff_records where ticket=? and reviewer=? and stage='sent'",(ticket,u)).fetchone()
        if not row or row[0]==u or row[0] not in roles or roles[row[0]][1:]!=[row[1],u]:return 403
        cur=db.execute("update staff_records set stage=? where ticket=? and stage='sent'",(action,ticket))
    else:return 403
    if not cur.rowcount:return 409
    db.execute('insert into staff_history(ticket,actor,action) values(?,?,?)',(ticket,u,action))
    return 0

def workspace(db,roles,u,hidden):
    if u not in roles:return ''
    title,kind,boss=roles[u]
    heading,caption,label,limit=FIELDS[kind]
    note='الإحالة إلى '+html.escape(roles[boss][0]) if boss in roles else 'حفظ مسودات فقط حتى تحديد مراجع مستقل'
    output=[f"""<section><h2>{html.escape(title)}</h2><small>بيئة مراجعة · بيانات اختبار فقط · المراجعة لا تنفذ صرفًا أو اعتمادًا رسميًا</small>
    <h3>{heading}</h3><small>{note}</small>
    <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
    <label>{caption}<input required name=title maxlength=120></label>
    <label>{label}<input required type=number name=amount min=1 max={limit}></label>
    <button name=action value=draft>حفظ مسودة</button></form>"""]
    for incoming in (True,False):
        sql="reviewer=? and stage='sent'" if incoming else "owner=?"
        group=[]
        for ticket,owner,k,subject,val,reviewer,status in db.execute('select * from staff_records where '+sql+' order by rowid desc',(u,)):
            if owner not in roles or roles[owner][1]!=k:continue
            if incoming and (owner==u or roles[owner][2]!=u):continue
            buttons=''
            if incoming:
                buttons='<button name=action value=reviewed>تأكيد المراجعة</button> <button name=action value=returned>إعادة للمرسل</button>'
            elif status=='draft' and boss in roles:
                buttons='<button name=action value=submit>إرسال للمراجعة</button>'
            group.append(f"""<article><b>{html.escape(subject)}</b><small>{html.escape(roles[owner][0])} · {FIELDS[k][2]} {val:,} · {STAGES[status]}</small>
            <form method=post>{hidden}<input type=hidden name=ticket value="{ticket}">{buttons}</form></article>""")
        if group:
            caption='الوارد للمراجعة' if incoming else 'معاملاتي'
            output.append(f'<h3>{caption} ({len(group)})</h3>'+''.join(group))
    return ''.join(output)+'</section>'

class Staff:
    # Calls serialized by Gateway.process. No staff cookie is an ERP role.
    def __init__(self,path,state,seed):
        self.path,self.state=path,state
        self.tokens,self.tries={},{}
        self.failed=False
        self.roles=json.loads(os.environ.get('MADAR_SCOPES','{}'))
        if not seed:return
        rows=json.loads(seed)
        if set(rows)!={'byc'+str(i) for i in range(1,52)}:raise ValueError('Incomplete roster')
        with closing(sqlite3.connect(path)) as db,db:
            db.execute('begin immediate')
            db.execute('create table if not exists staff_login(uid text primary key, proof blob not null check(length(proof)=48), temporary integer not null)')
            db.execute("""CREATE TABLE IF NOT EXISTS staff_tasks(
                uid text not null references staff_login(uid), ticket text not null,
                title text not null, due text not null, done integer default 0 not null,
                primary key(uid,ticket))""")
            db.execute("create table if not exists staff_records(ticket text primary key,owner text not null,kind text not null,title text not null,amount integer not null,reviewer text,stage text not null,check(owner<>reviewer))")
            db.execute("create table if not exists staff_history(ticket text,actor text,action text,created text default current_timestamp)")
            db.executemany('insert into staff_login values(?,?,1) on conflict(uid) do nothing',[(u,bytes.fromhex(v)) for u,v in rows.items()])
            dirty=db.total_changes
        if dirty:state.save()
        print('Staff login ready: 51 independent identities',flush=True)

    def handle(self,h,body):
        def reply(msg='',status=200,token=None):
            h.send_response(status)
            h.send_header('Cache-Control','no-store')
            h.send_header('Content-Type','text/html; charset=utf-8')
            h.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            h.send_header('Strict-Transport-Security','max-age=86400')
            h.send_header('X-Content-Type-Options','nosniff')
            h.send_header('Referrer-Policy','no-referrer')
            if token is not None:
                h.send_header('Set-Cookie','__Host-staff='+token+'; Secure; HttpOnly; Path=/; SameSite=Strict; Max-Age='+('900' if token else '0'))
                h.send_header('Location','/staff' if token else '/login')
            h.end_headers()
            h.wfile.write(('''<!doctype html><html lang=ar dir=rtl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>مدار 360 | حساب الموظف</title><style>body{background:#faf6eb;color:#513717;font:18px/1.7 Tajawal,Tahoma,sans-serif;margin:6vh auto;padding:18px;max-width:720px;overflow-wrap:anywhere}main{background:white;padding:24px;border-radius:18px;border-top:5px solid #b38840}section{background:#fffaf0;border:1px solid #dec699;border-radius:16px;padding:16px;margin-block:20px}input{min-width:0}summary{cursor:pointer}article{border-block-start:1px solid #ddcaa5;padding:12px 0}article button{width:auto;padding:6px 16px}button{cursor:pointer}small{display:block}button,input{box-sizing:border-box;width:100%;padding:12px;border:1px solid #987339;border-radius:10px;font:inherit;margin:6px 0}button{background:#755021;color:white;cursor:pointer}a{color:#70440e}</style><main><h2>مدار 360 · حساب الموظف</h2>'''+msg+'</main></html>').encode())
            return True
        if body is not None:
            if len(body)>8192 or h.headers.get_content_type()!='application/x-www-form-urlencoded':return False
            try:f=parse_qs(body.decode(),max_num_fields=5)
            except ValueError:return reply('طلب غير صالح',400)
            if any(len(v)!=1 for v in f.values()):return reply('طلب غير صالح',400)
        now=time.monotonic()
        if h.path=='/login' and body is not None:
            u=f.get('user',[''])[0].strip().lower()
            if not re.fullmatch(r'byc(?:[1-9]|[1-4][0-9]|5[01])',u):return False
            if self.failed:return reply('تعذر حفظ البيانات',503)
            tries=self.tries[u]=[t for t in self.tries.get(u,[]) if now-t<300]
            if len(tries)>=6:return reply('أعد المحاولة بعد خمس دقائق',429)
            tries.append(now)
            with closing(sqlite3.connect(self.path)) as db:
                row=db.execute('select proof from staff_login where uid=?',(u,)).fetchone()
            if not row or not hmac.compare_digest(row[0],verifier(f.get('password',[''])[0],row[0][:16])):
                return reply('تعذر الدخول. <a href="/login">حاول مجددًا</a>',401)
            tries.clear()
            self.tokens={k:v for k,v in self.tokens.items() if v[0]!=u and v[1]>now}
            key=secrets.token_urlsafe(32)
            self.tokens[key]=(u,now+900,secrets.token_hex(24))
            return reply('',303,key)
        if h.path!='/staff':return False
        cookies=SimpleCookie()
        try:cookies.load(h.headers.get('Cookie',''))
        except Exception:return reply('',400)
        key=cookies['__Host-staff'].value if '__Host-staff' in cookies else ''
        u,expiry,csrf=self.tokens.get(key,('',0,''))
        if expiry<=now or self.failed:return reply('',303,'')
        with closing(sqlite3.connect(self.path)) as db:
            proof,temp=db.execute('select proof,temporary from staff_login where uid=?',(u,)).fetchone()
            if body is not None:
                if f.get('csrf')!=[csrf]:return reply('',403)
                if 'logout' in f:
                    self.tokens.pop(key,None)
                    return reply('',303,'')
                if 'action' in f:
                    if temp:return reply('غيّر كلمة المرور أولًا',403)
                    action=f['action'][0]
                    ticket=f.get('ticket',[''])[0]
                    if not re.fullmatch('[a-f0-9]{32}',ticket):return reply('',400)
                    with db:
                        if action=='add':
                            title=f.get('title',[''])[0].strip()
                            due=f.get('due',[''])[0]
                            try:valid=not due or date.fromisoformat(due).isoformat()==due
                            except ValueError:valid=False
                            if not 1<=len(title)<=160 or not valid:
                                return reply('تحقق من العنوان والتاريخ. <a href="/staff">عودة</a>',400)
                            if db.execute('select count(*) from staff_tasks where uid=?',(u,)).fetchone()[0]>=500:
                                return reply('بلغت الحد المتاح للمهام. <a href="/staff">عودة</a>',409)
                            db.execute('insert into staff_tasks(uid,ticket,title,due) values(?,?,?,?) on conflict(uid,ticket) do nothing',(u,ticket,title,due))
                        elif action in ('finish','reopen'):
                            cur=db.execute('update staff_tasks set done=? where uid=? and ticket=?',(int(action=='finish'),u,ticket))
                            if not cur.rowcount:return reply('المهمة غير متاحة',404)
                        else:
                            err=record_action(db,self.roles,u,ticket,action,f)
                            if err:return reply('تعذر تنفيذ الإجراء. راجع الحقول وحالة المعاملة. <a href="/staff">عودة</a>',err)
                    if db.total_changes:
                        try:self.state.save()
                        except Exception:
                            self.failed=True
                            return reply('تعذر تأكيد الحفظ. توقفت الكتابة لحماية البيانات.',503)
                    return reply('',303,key)
                if not temp and not hmac.compare_digest(proof,verifier(f.get('current',[''])[0],proof[:16])):
                    return reply('تحقق من كلمة المرور الحالية. <a href="/staff">عودة</a>',400)
                pw=f.get('new',[''])[0]
                if not 14<=len(pw)<=128 or f.get('confirm')!=[pw] or verifier(pw,proof[:16])==proof:
                    return reply('اختر كلمة جديدة متطابقة من 14 إلى 128 حرفًا. <a href="/staff">عودة</a>',400)
                with db:db.execute('update staff_login set proof=?,temporary=0 where uid=?',(verifier(pw,secrets.token_bytes(16)),u))
                self.tokens.pop(key,None)
                try:self.state.save()
                except Exception:
                    self.failed=True
                    return reply('تعذر تأكيد الحفظ. راجع الإدارة.',503)
                fresh=secrets.token_urlsafe(32)
                self.tokens[fresh]=(u,now+900,secrets.token_hex(24))
                return reply('',303,fresh)
            tasks=[] if temp else db.execute("select ticket,title,due,done from staff_tasks where uid=? order by done,due='',due,rowid desc",(u,)).fetchall()
        hidden=f'<input type=hidden name=csrf value="{csrf}">'
        logout=f'<form method=post>{hidden}<button name=logout value=1>تسجيل الخروج</button></form>'
        current='' if temp else '<label>كلمة المرور الحالية<input type=password name=current autocomplete=current-password required></label>'
        form=f'''<form method=post>{hidden}{current}
        <label>كلمة مرور جديدة (14–128 حرفًا)<input name=new type=password autocomplete=new-password minlength=14 maxlength=128 required></label>
        <label>تأكيد كلمة المرور<input name=confirm type=password autocomplete=new-password required></label>
        <button>حفظ ومتابعة</button></form>'''
        if temp:
            return reply(f'<b>{u}</b><p>غيّر كلمة المرور المؤقتة مرة واحدة للمتابعة.</p>{form}{logout}')
        with closing(sqlite3.connect(self.path)) as db:
            panel=workspace(db,self.roles,u,hidden)
        today=datetime.now(timezone(timedelta(hours=3))).date().isoformat()
        complete=sum(t[3] for t in tasks)
        late=sum(1 for _,_,due,done in tasks if not done and due and due<today)
        cards=[]
        for ticket,title,due,done in tasks:
            status='مكتملة' if done else 'متأخرة' if due and due<today else 'مفتوحة'
            action,label=('reopen','إعادة فتح') if done else ('finish','إتمام')
            cards.append(f'''<article><b>{html.escape(title)}</b><small>{status} · {due or 'بدون موعد'}</small>
            <form method=post>{hidden}<input type=hidden name=ticket value="{ticket}"><button name=action value="{action}">{label}</button></form></article>''')
        return reply(f'''<h1>الرئيسية</h1><p>الحساب النشط · <b dir=ltr>{u}</b></p>
        {panel}<h2>مهامي الشخصية</h2>
        <small>بيئة مراجعة · استخدم بيانات غير حساسة فقط.</small>
        <p>مفتوحة {len(tasks)-complete} · منها متأخرة {late} · مكتملة {complete}</p>
        <form method=post>{hidden}<input type=hidden name=ticket value="{secrets.token_hex(16)}">
        <label>عنوان المهمة<input name=title required maxlength=160></label>
        <label>تاريخ الاستحقاق (اختياري)<input type=date name=due></label>
        <button name=action value=add>إضافة مهمة</button></form>
        {''.join(cards) or '<p>لا توجد مهام بعد.</p>'}
        <p><a href="/preview" target="_blank" rel="noopener">استعراض الوحدات ببيانات تجريبية ↗</a></p>
        <details><summary style="cursor:pointer">تغيير كلمة المرور</summary>{form}</details>{logout}''')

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
            seed=os.environ.pop('STAFF_PROOFS','')
            staff=Staff(root/'data/auth.sqlite3',state,seed) if seed else None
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
                    if staff and self.path in ('/staff','/login') and staff.handle(self,body):return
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

