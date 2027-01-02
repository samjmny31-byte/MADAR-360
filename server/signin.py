"""The hosted sign-in page. Account type and area are never supplied by the browser."""
from functools import lru_cache
from html import escape
from http.cookies import SimpleCookie, CookieError
import re
import secrets
import time

STAFF = '__Host-staff'
CAMPUS = '__Host-campus'
PENDING = '__Host-madar-setup'
CORE = 'madar_scoped_r55b'
SETUP = '/login/activate'
INVALID = 'بيانات الدخول غير صحيحة. تحقّق من اسم المستخدم وكلمة المرور.'
LIMIT = 'تجاوزت عدد المحاولات المسموح به. أعد المحاولة بعد خمس دقائق.'
EXPIRED = 'انتهت مهلة التفعيل. أدخل اسم المستخدم ورمز التفعيل من جديد.'
NEW_PASSWORD = 'استخدم كلمة مرور من 14 إلى 128 حرفًا مختلفة عن رمز التفعيل، وأكّدها مرة أخرى.'
MAX_AGE = 300
CSS = """
@font-face{font-family:Tajawal;src:url(/assets/tajawal-400.woff2) format('woff2');font-display:swap}
@font-face{font-family:Tajawal;src:url(/assets/tajawal-700.woff2) format('woff2');font-weight:700;font-display:swap}
*{box-sizing:border-box}
body{margin:0;padding:clamp(14px,4vw,32px);display:grid;grid-template-columns:minmax(0,1fr);place-items:center;min-height:100vh;min-height:100svh;background:radial-gradient(ellipse at 90% 5%,#eed5a6,transparent 55%),radial-gradient(ellipse at 10% 95%,#ecdbbb,transparent 58%),#f6f2e9;font:16px/1.55 Tajawal,Tahoma,Arial,sans-serif;color:#382f25}
main.entry{width:min(100%,468px);padding:clamp(22px,5vw,38px);background:#fffcf6fa;border:1px solid #fdf8ee;border-top:5px solid #805124;border-radius:26px;box-shadow:0 20px 50px #59381516}
.entry .identity{display:flex;align-items:center;gap:16px;padding-bottom:20px;border-bottom:2px solid #dfcaa6}
.identity img{width:58px;height:74px;object-fit:contain}
.identity b{display:block;color:#774619;font-size:24px}.identity small{font-size:14px;color:#675039}
.entry h1{font-size:1.55rem;color:#6e421b;line-height:1.4;margin:22px 0 8px}
.entry p{font-size:.95rem;margin:0 0 14px;line-height:1.65}
.entry .notice{font-size:.9rem;color:#674811;padding:10px 13px;border-inline-start:4px solid #cb9b44;background:#fff2d1;border-radius:10px}
.entry [role=alert]{color:#792618;background:#ffebe3;padding:12px;border-radius:10px}
.entry label{display:block;margin:16px 0 6px;font-weight:700}
.entry input,.entry button{display:block;width:100%;min-height:48px;font:inherit;border-radius:12px}
.entry input{min-width:0;font-size:16px;line-height:1.3;border:1px solid #a68e6b;padding:11px 13px;color:#382f25;background:white}
.entry button{padding:12px;margin-top:22px;border:0;background:linear-gradient(115deg,#8c6237,#75471f);color:white;font-weight:700;cursor:pointer}
.entry button:hover{background:#513112}.entry :focus-visible{outline:3px solid #ab701d;outline-offset:3px}
@media(max-width:450px),(max-height:665px){.entry .identity{padding-bottom:14px}.identity img{width:46px;height:60px}.entry h1{margin:16px 0 7px}.entry label{margin-top:12px}.entry button{margin-top:18px}}
@media(max-height:600px){main.entry{padding-block:16px}.entry h1{margin-top:12px}.entry .notice{padding-block:8px}}
"""


@lru_cache(maxsize=1)
def _crest():
    # The very same on-disk college crest as the existing desktop sign-in.
    from secure_review_r45_next import page
    return re.search(r'<img class="ux-logo" src="(data:image/svg\+xml;base64,[A-Za-z0-9+/=]+)"',
                     page('', '').decode())[1]


def render(message='', focus=None, setup=None):
    title = 'تعيين كلمة المرور' if setup else 'تسجيل الدخول'
    if setup:
        fields = f'''<input type="hidden" name="csrf" value="{escape(setup)}">
        <label for="new">كلمة مرور جديدة من 14 إلى 128 حرفًا</label>
        <input id="new" name="new" type="password" minlength="14" maxlength="128" required autocomplete="new-password">
        <label for="confirm">تأكيد كلمة المرور</label>
        <input id="confirm" name="confirm" type="password" minlength="14" maxlength="128" required autocomplete="new-password">
        <button type="submit">حفظ ودخول</button>'''
        note = 'اختر كلمة مرور مختلفة عن رمز التفعيل خلال خمس دقائق.'
    else:
        hidden = f'<input type="hidden" name="focus" value="{int(focus)}">' if focus else ''
        fields = f'''{hidden}<label for="user">اسم المستخدم</label>
        <input id="user" name="user" required autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="64" dir="ltr">
        <label for="password">كلمة المرور</label>
        <input id="password" name="password" type="password" required autocomplete="current-password" maxlength="256">
        <button type="submit">تسجيل الدخول</button>'''
        note = 'بيئة مراجعة · بيانات اختبار فقط'
    alert = f'<p role="alert">{escape(message)}</p>' if message else ''
    return f'''<!doctype html><html lang="ar" dir="rtl"><head>
    <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="robots" content="noindex,nofollow"><title>{title} | مدار 360</title><style>{CSS}</style></head>
    <body><main class="entry"><div class="identity">
    <img src="{_crest()}" alt="شعار كلية بلقيس اليمن" width="58" height="74">
    <div><b>مدار 360</b><small>بوابة الدخول الموحدة</small></div></div>
    <h1>{title}</h1><p>كلية بلقيس اليمن للعلوم الصحية والتكنولوجيا</p>
    <p class="notice">{note}</p>{alert}
    <form method="post" action="{SETUP if setup else '/login'}">{fields}</form>
    </main></body></html>'''.encode()


def cookies(h):
    jar = SimpleCookie()
    try:
        jar.load(h.headers.get('Cookie', ''))
    except CookieError:
        return {}
    return {item.key:item.value for item in jar.values()}


def clear(h, name):
    h.send_header('Set-Cookie', name+'=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')


def send(h, message='', status=200, *, focus=None, location=None, setup=None, drop=None):
    data = b'' if location else render(message, focus, setup[1] if setup else None)
    h.send_response(303 if location else status)
    h.send_header('Content-Type', 'text/html; charset=utf-8')
    h.send_header('Content-Length', str(len(data)))
    h.send_header('Cache-Control', 'no-store')
    h.send_header('Content-Security-Policy', "default-src 'none'; font-src 'self'; style-src 'unsafe-inline'; img-src data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
    h.send_header('Strict-Transport-Security', 'max-age=86400')
    h.send_header('X-Frame-Options', 'DENY')
    h.send_header('X-Content-Type-Options', 'nosniff')
    h.send_header('Referrer-Policy', 'same-origin')
    if location:
        h.send_header('Location', location)
    if drop:
        clear(h, drop)
    if setup:
        h.send_header('Set-Cookie', f'{PENDING}={setup[0]}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age={MAX_AGE}')
    h.end_headers()
    h.wfile.write(data)
    return True


def prune(app, login=None):
    now = time.monotonic()
    for key, item in list(app.setup_tokens.items()):
        if item[0] == login or item[1] <= now:
            app.setup_tokens.pop(key, None)


def begin(app, h, login, rev, focus):
    # The verified invitation is never echoed, put in a URL, or kept in memory as plaintext.
    prune(app, login)
    app.setup_tokens.pop(cookies(h).get(PENDING), None)
    key, csrf = secrets.token_urlsafe(32), secrets.token_hex(24)
    app.setup_tokens[key] = (login, time.monotonic()+MAX_AGE, csrf, rev, focus)
    return send(h, setup=(key, csrf))


def switch(app, h, destination):
    """Drop the prior sessions of this browser only, after successful authentication."""
    jar = cookies(h)
    for name, bag, notices in ((STAFF, app.tokens, app.hub_notice),
                               (CAMPUS, app.campus_tokens, app.campus_notices),
                               (PENDING, app.setup_tokens, None)):
        if name not in jar:
            continue
        key = jar[name]
        bag.pop(key, None)
        if notices is not None:
            notices.pop(key, None)
        if name != destination:
            clear(h, name)
    if CORE in jar and destination != CORE:
        if app.end_core_session:
            app.end_core_session(jar[CORE])
        clear(h, CORE)
