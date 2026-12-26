from html import escape
from unified_workspace_r53 import nav,dashboard
from scoped_tasks_r46 import Forbidden

def decorate_office(content,service,a,current):
    try:service._office_scope(a)
    except (Forbidden,AttributeError):return content
    s=content.decode() if isinstance(content,bytes) else content
    link='<section class="r53-group"><small>المكتب الرقمي</small><a href="/office"'+(' aria-current="page"' if current=='/office' else '')+'>▤ <span>المستندات والإشعارات</span></a></section>'
    s=s.replace('</div></details>',link+'</div></details>',1)
    return s.encode()

def dashboard_office(service,a,csrf):return decorate_office(dashboard(service,a,csrf),service,a,'/dashboard')

def office_page(service,a,csrf):
    service._office_scope(a)
    s=f'''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>مدار — المكتب الإلكتروني</title><link rel="stylesheet" href="/unified.css"><link rel="stylesheet" href="/office.css"><script src="/unified.js" defer></script><script src="/office.js" defer></script></head><body class="r53-home"><div class="shell">{nav(service,a,'/office',csrf)}<main class="workspace" data-csrf="{escape(csrf,quote=True)}"><header class="r53-head"><div><small>MADAR NEXT / R53D</small><h1>المكتب الإلكتروني</h1><p>المستندات والإصدارات والمراجعة</p></div><button id="refresh">تحديث</button></header><section class="r53-hero"><div><span>مساحة عمل محمية</span><h2>من الفكرة إلى الوثيقة المعتمدة</h2><p>تحرير نصي وجداول مبسطة ومراجعة مستقلة وفهرسة في الأرشيف الأصلي.</p></div><div class="r53-orb"><strong id="unread">—</strong><small>إشعارات غير مقروءة</small></div></section><div id="stats" class="r53-stats"></div><div class="office-grid"><section class="r53-panel"><div class="r53-panelhead"><h2>مستندات العمل</h2><button id="new" hidden>+ مستند جديد</button></div><label for="search">بحث في المستندات</label><input id="search" type="search" placeholder="العنوان أو النوع"><div id="records"></div></section><section class="r53-panel"><h2>المستجدات</h2><p>تتغير وفق حالة المستند الحالية. حالة القراءة محفوظة.</p><div id="notices"></div></section></div><section id="editor" class="r53-panel" hidden><h2 id="editor-title">المحرر</h2><div id="detail"></div><form id="edit-form" hidden><label>العنوان<input name="title" required maxlength="180"></label><label>النوع<select name="kind"><option value="report">تقرير</option><option value="letter">خطاب</option><option value="minutes">محضر</option><option value="table">جدول نصي</option><option value="procedure">إجراء</option><option value="note">مذكرة</option><option value="presentation">مخطط عرض</option></select></label><label>المحتوى<textarea name="body" required maxlength="30000" rows="9"></textarea></label><p>للجدول: افصل الأعمدة بعلامة تبويب، والصفوف بسطر جديد.</p><button>حفظ نسخة</button></form><div id="actions"></div><button id="close">إغلاق التفاصيل</button></section><output id="message" role="status" aria-live="polite"></output><footer>بيانات اختبار فقط · لا يمثل محرر Office كاملًا · الإنتاج محجوب</footer></main></div></body></html>'''
    return decorate_office(s,service,a,'/office')
