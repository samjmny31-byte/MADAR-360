"""Read-only evidence views and opt-in visit linking for the existing MADAR trial."""
from contextlib import closing
from functools import lru_cache
from html import escape
from pathlib import Path
import secrets
import sqlite3

import student_hub as ui
import trace_link
import trace_people
import trace_stock

PUBLIC='/operations'
STAFF='/staff/trace'
CAMPUS='/campus/trace'
STOCK_USERS=('byc9','byc11')
EXAMPLES={'ST':'ST-901-2026','LE':'LE-902-2026','EM':'demo-em','AD':'demo-ad','VI':'demo-vi'}
VIEWS={
    'personal':('سجل اليوم','راجع حركة الدخول والخروج، ثم تحقّق من سجل الدراسة أو العمل لكل واقعة.','history'),
    'gate':('حركة البوابة','راجع أوقات الزيارات وحالة كل دخول وخروج في سجل الأمن.','id'),
    'stock':('تتبّع الأصناف','تابع طلب الشراء والاستلام وحركة الصنف بين المخزن والعهد والاستهلاك.','file')
}


@lru_cache(maxsize=1)
def _style():
    return Path(__file__).with_name('operations.css').read_text(encoding='utf-8')


def _scope(user,base):
    if base==PUBLIC:return list(VIEWS)
    views=['personal']
    if base==STAFF and user=='byc13':views.append('gate')
    if base==STAFF and user in STOCK_USERS:views.append('stock')
    return views


def _fail(h,base,message,status):
    return ui.answer(h,f'<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار 360</title><main><p>{escape(message)}</p><a href="{base}">عودة للسجل</a></main></html>',status)


def _page(h,db,ctx,panel='',status=200):
    mode,base,user=ctx['mode'],ctx['base'],ctx['user']
    views=_scope(user,base)
    if mode not in views:return _fail(h,base,'لا تتاح هذه الخدمة للحساب الحالي.',403)
    title,desc,icon=VIEWS[mode]
    demo=ctx['demo']
    tabs=''.join(f'<a href="{base}?view={k}"'+(' aria-current="page"' if k==mode else '')+
                 f'>{ui.icon(VIEWS[k][2])}{VIEWS[k][0]}</a>' for k in views)
    if demo:
        origin='<a href="/student-services">خدمات الطلبة</a>'
    elif base==STAFF:
        origin='<a href="/staff">مساحة الموظف</a>'
    else:
        origin='<a href="/campus">بوابتي الأكاديمية</a>'
    section=f'''<section class="trace">
        <nav class="crumb" aria-label="مسار التنقل">{origin}<span>‹</span> متابعة العمليات</nav>
        <div class="line title"><h1>{ui.icon(icon)}{title}</h1>
        <button class="btn" type="button" data-print hidden>{ui.icon('print')} طباعة</button></div>
        <p class="traceIntro">{desc}</p>'''
    if len(views)>1:section+=f'<nav class="traceTabs" aria-label="التقارير المتاحة">{tabs}</nav>'
    if demo:section+='<p class="sampleNote">البيانات المعروضة افتراضية. لا ترتبط هذه الصفحة بحسابات الكلية.</p>'
    section+=panel
    if status==200 and not ctx.get('show_token'):
        section+=trace_stock.render(db,ctx) if mode=='stock' else trace_people.render(db,ctx)
    if demo:
        section+='<div class="journey"><b>بوابات مدار</b><a href="/campus">الطالب والمحاضر</a><a href="/login">مساحة الموظف</a></div>'
    section+='</section>'
    nonce=secrets.token_urlsafe(18)
    page=ui.document(dict(ctx,period=None,trace=True,portal=(base==CAMPUS),extra_style=_style()),section,title,nonce)
    return ui.answer(h,page,status,nonce=nonce)


def public(h,body,schema,gate_types,gate_events):
    if body is not None:return _fail(h,PUBLIC,'الاستعراض للقراءة فقط.',405)
    try:params=ui.parse(h.path)
    except ValueError:return _fail(h,PUBLIC,'راجع معايير البحث.',400)
    mode=params.get('view','personal')
    if mode not in VIEWS:return _fail(h,PUBLIC,'لا يتوفر هذا التقرير.',404)
    example=params.get('example','ST')
    if example not in EXAMPLES:return _fail(h,PUBLIC,'اختر فئة متاحة.',400)
    user={'stock':'byc11','gate':'byc13'}.get(mode,EXAMPLES[example])
    # No private database, token, role map or account is consulted by this route.
    with closing(sqlite3.connect(':memory:')) as db:
        schema(db,demo=True)
        if mode=='stock':trace_stock.seed_demo(db)
        else:trace_people.seed_demo(db)
        db.commit()
        db.execute('PRAGMA query_only=ON')
        return _page(h,db,dict(mode=mode,user=user,params=params,base=PUBLIC,gate_types=gate_types,
                               gate_events=gate_events,hidden='',roles={},demo=True))


def private(app,h,db,account,csrf,key,f,base,gate_types,gate_events):
    campus=base==CAMPUS
    if not campus and (base!=STAFF or account not in app.roles):
        return _fail(h,STAFF,'لا يوجد تكليف ساري.',403)
    try:params=ui.parse(h.path)
    except ValueError:return _fail(h,base,'راجع معايير البحث.',400)
    mode=params.get('view','personal')
    if mode not in _scope(account,base):
        return _fail(h,base,'لا تتاح هذه الخدمة للحساب الحالي.',403)
    if set(params).intersection({'user','account','uid','example','actor','visit','pair','token'}) or ('code' in params and mode!='gate'):
        return _fail(h,base,'يتحدد النطاق من جلسة الدخول.',400)
    role=(('حساب الطالب' if account.startswith('ST-') else 'حساب المحاضر') if campus else app.roles[account][0])
    ctx=dict(base=base,user=account,role=role,mode=mode,params=params,demo=False,
             roles={} if campus else app.roles,gate_types=gate_types,gate_events=gate_events,
             hidden=f'<input type="hidden" name="csrf" value="{escape(csrf)}">')
    token=None
    if f is not None:
        if mode!='personal' or account=='byc13' or f.get('csrf')!=[csrf]:
            return _fail(h,base,'الطلب غير متاح لهذا الحساب أو الجلسة.',403)
        if f.get('op')==['cancel']:
            trace_link.cancel(app,account)
            return ui.answer(h,'',303,base)
        if f.get('op')!=['issue'] or set(f)-{'csrf','op','code'}:
            return _fail(h,base,'الإجراء غير متاح.',400)
        token,err=trace_link.issue(app,db,account,key,f.get('code',[''])[0])
        if err:return _fail(h,base,err,400)
        ctx['show_token']=True
    panel=trace_link.panel(app,db,account,key,base,csrf,token) if mode=='personal' else ''
    return _page(h,db,ctx,panel)
