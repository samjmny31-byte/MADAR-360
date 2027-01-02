"""Bridge the original glass renderer to the authenticated staff projections."""
import calendar
from datetime import date
from html import escape as e
from pathlib import Path
from glass_workspace_r55c import render_workspace
from unified_workspace_r53 import icon
from signin import _crest

ROOT=Path(__file__).parent
STYLE=(ROOT/'glass_r55c.css').read_text(encoding='utf8')+(ROOT/'staff_glass.css').read_text(encoding='utf8')
SCRIPT=(ROOT/'staff_glass.js').read_text(encoding='utf8')
ICONS=dict(home='home',account='user',assignment='user',tasks='check',files='archive',reports='book',
           stock='archive',campus='users',study='cap',exams='book',fees='wallet',vouchers='wallet',
           admission='cap',leads='users',calendar='book',orders='wallet',gate='users',sector='book')

def agenda(today, tasks):
    now=date.fromisoformat(today)
    due=sorted((day,title) for _,title,day,done in tasks if day and not done)
    days=[]
    for week in calendar.Calendar(5).monthdayscalendar(now.year,now.month):
        for n in week:
            if not n:
                days.append('<span></span>')
                continue
            key=now.replace(day=n).isoformat()
            count=sum(day==key for day,_ in due)
            current=' aria-current="date"' if key==today else ''
            badge=f'<small>{count} مهام</small>' if count else ''
            days.append(f'<span{current}>{n}{badge}</span>')
    rows=''.join(f'<article><time dir="ltr">{day}</time> · {e(title)}'+
                 (' · متأخرة' if day<today else '')+'</article>' for day,title in due)
    return (f'<h2>تقويم المهام · {now.month} / {now.year}</h2><div class="month">'+
            ''.join('<b>'+s+'</b>' for s in 'سبت أحد إثنين ثلاثاء أربعاء خميس جمعة'.split())+
            ''.join(days)+'</div><h3>جميع الاستحقاقات المفتوحة</h3>'+
            (rows or '<p>لا توجد مهام مفتوحة بموعد محدد.</p>')+'<a class="glass-action" href="#tasks">إدارة المهام</a>')

def render(uid,role,menu,external,tasks,records,docs,counts,today,highlights,logout,nonce,stages):
    links=[('#'+key,label,ICONS.get(key,'file'),'مساحة العمل') for key,label in menu]+external
    dock=''.join(f'<a href="{e(path)}">{icon(glyph)}{e(label)}</a>' for path,label,glyph,_ in links)
    nav=f'''<aside class="r53-nav dock"><div class="r53-brand"><img alt="كلية بلقيس اليمن" src="{_crest()}">
    <div><b>مدار 360</b><small>كلية بلقيس اليمن</small></div></div>
    <nav aria-label="وحدات التكليف" class="r53-links">{dock}</nav>{logout}</aside>'''
    pending=sorted(((day or '',title) for _,title,day,done in tasks if not done),
                   key=lambda pair:(not pair[0],pair[0],pair[1]))
    late=sum(bool(day and day<today) for day,_ in pending)
    inbox=[]
    for count,path,label in zip(counts,('#work','#orders'),('معاملات للمراجعة','طلبات شراء للمراجعة')):
        if count:
            inbox.append(dict(title=label,ref=role,status=str(count),date='',path=path))
    for day,title in pending:
        status='متأخرة' if day and day<today else 'اليوم' if day==today else 'مفتوحة'
        inbox.append(dict(title=title,ref='مهمة شخصية',status=status,date=day,path='#tasks'))
    for title,_,_,stage in records:
        if stage=='returned':
            inbox.append(dict(title=title,ref='معاملة',status=stages[stage],date='',path='#work'))
    metrics=[dict(label=label,value=value,path=path) for label,value,path in (
        ('مهام مفتوحة',len(pending),'#tasks'),('مهام متأخرة',late,'#calendar'),
        ('معاملاتي',len(records),'#work'),('ملفاتي',len(docs),'#files'))]
    data=dict(profile=dict(name=uid,title=role,unit=today,assignment=uid,read_only=False),
              links=links,metrics=metrics,inbox_total=sum(counts)+len(inbox)-sum(bool(n) for n in counts),inbox=inbox[:8])
    # Reuse the glass workspace; retain the staff shell around its home and sibling tabs.
    raw=render_workspace(data,'')
    start='<div class="shell"><main class="workspace">'
    end='</main></div>'
    if not raw.startswith(start) or not raw.endswith(end):
        raise ValueError('Unexpected workspace layout')
    home=raw[len(start):-len(end)]
    home=home.replace('href="#home">'+icon('user')+' الملف الشخصي','href="#account">'+icon('user')+' إعدادات الحساب',1)
    home=home.replace('مقارنة أعداد السجلات المتاحة، دون مؤشرات تاريخية مختلقة.','ملخص المهام والمعاملات والملفات لهذا التكليف.',1)
    home=home.replace('خادم محلي · جلسة مصادق عليها · الإنتاج محجوب','بيئة مراجعة · بيانات اختبار فقط')
    home=home.replace('المهام والمعاملات والخدمات ضمن النطاق الحالي','أول ثمانية بنود للمتابعة حسب التكليف')
    home=home.replace('>صندوق المتابعة</a>', '>صندوق المتابعة</a> <a class="glass-action" href="#tasks">مهامي</a> <a class="glass-action" href="#forms">إنشاء مستند</a>',1)
    home=home.replace('<div class="avatar">by</div>', '<div class="avatar">'+icon('user')+'</div>',1)
    home=home.replace('مساحة موحدة للمتابعة والوصول إلى الوحدات المسموح بها لهذا التكليف.',
                      f'لديك {len(pending)} مهام مفتوحة، منها {late} متأخرة. بانتظار مراجعتك {sum(counts)} من المعاملات وطلبات الشراء.' if pending or any(counts) else 'لا توجد مهام مفتوحة أو طلبات واردة للمراجعة. يمكنك بدء مهمة أو إعداد مستند.',1)
    recent=''.join(f'<article>{e(t)} · {e(stages[s])}</article>' for t,_,_,s in records[:4])
    extra='<section class="glass-panel">'+highlights+'</section>' if highlights else ''
    extra+='<section class="glass-panel"><h2>آخر المعاملات</h2>'+(recent or '<p>لا توجد معاملات محفوظة.</p>')+'</section>'
    home=home.replace('<div class="glass-mode">',extra+'<div class="glass-mode">')
    active=''.join(f'.shell:has(#{k}:target) nav a[href="#{k}"]'+'{background:#805124;color:white}' for k,_ in menu)
    return f'''<style>{STYLE}{active}</style><div class="r53-home"><div class=shell>{nav}
    <div class="surface workspace"><header><b>{e(role)} · <bdi>{uid}</bdi></b>
    <small>بيئة مراجعة · استخدم بيانات اختبار فقط</small></header>
    <div class=view id=home>{home}</div><div class=view id=calendar>{agenda(today,tasks)}</div>
    <script nonce="{nonce}">{SCRIPT}</script>'''
