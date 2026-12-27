"""MADAR local training workspace. Deliberately separate from public Render."""
from pathlib import Path
from datetime import date
import csv
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog, font
import uuid
import webbrowser

from desktop_runtime import Local, USERS, HOME, create, ResponseError
import desktop_backup

CREAM,WHITE,INK,GOLD,DARK,LIGHT='#f4efe5','#fffcf6','#382f25','#805124','#513112','#efc77c'
ROLES=['العمادة','رئاسة القسم','إدارة الحسابات']
STATUS={'pending':'بانتظار المراجعة','approved':'معتمد','rejected':'مرفوض','cancelled':'ملغى'}
PERIODS={'كل الفترات':'all','يوم':'today','أسبوع':'week','شهر':'month','نصف سنة':'half','سنة':'year'}
EVENTS=dict(task_due='استحقاق مهمة',plan_due='موعد شخصي',workflow_due='استحقاق تكليف',
    workflow_create='إسناد تكليف',workflow_approve='اعتماد إنجاز',form_create='إنشاء معاملة',
    form_submit='تقديم',form_approve='اعتماد',form_return='إرجاع',form_reject='رفض',form_archive='أرشفة')

def button(box,text,fn,side='right',primary=False):
    b=tk.Button(box,text=text,command=fn,bg=GOLD if primary else WHITE,fg='white' if primary else DARK,
        activebackground=LIGHT,activeforeground=DARK,relief='flat',padx=13,pady=8,cursor='hand2')
    b.pack(side=side,padx=4,pady=4)
    return b

def label(box,text,big=False):
    w=tk.Label(box,text=text,bg=box['bg'],fg=INK,anchor='e',justify='right',
        font=('Tajawal' if 'Tajawal' in font.families() else 'Tahoma',15 if big else 11,'bold' if big else 'normal'))
    w.pack(fill='x',pady=4)
    return w

def bar(box,bg=CREAM):
    row=tk.Frame(box,bg=bg)
    row.pack(fill='x',pady=4)
    return row

def path_user():
    return Path(os.environ.get('LOCALAPPDATA',Path.home()))/'MADAR360-Trial'/'Workspaces'

class App:
    def __init__(self,win,root):
        self.win=win
        self.root=Path(root)
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.client=None
        self.current=None
        self.timer=None
        self.period=tk.StringVar(value='كل الفترات')
        self.anchor=tk.StringVar(value=date.today().isoformat())
        win.title('مدار 360   |   بيئة التدريب المحلية')
        win.geometry('1040x720')
        win.minsize(840,600)
        win.configure(bg=CREAM)
        win.option_add('*Font','{Tahoma} 11')
        win.protocol('WM_DELETE_WINDOW',self.quit)
        win.report_callback_exception=self.error
        for evt in ('<KeyPress>','<ButtonPress>'):win.bind_all(evt,self.touch,add='+')
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('Treeview',font=('Tahoma',11),rowheight=35,background=WHITE,fieldbackground=WHITE,foreground=INK)
        style.configure('Treeview.Heading',background=DARK,foreground='white',padding=8,font=('Tahoma',11,'bold'))
        style.map('Treeview',background=[('selected',LIGHT)],foreground=[('selected',INK)])
        head=tk.Frame(win,bg=DARK,padx=24,pady=12);head.pack(fill='x')
        tk.Label(head,text='مدار 360',fg=LIGHT,bg=DARK,font=('Tahoma',21,'bold')).pack(side='right')
        self.badge=tk.Label(head,text='',fg='white',bg=DARK);self.badge.pack(side='left')
        tk.Label(win,text='بيانات تدريبية فقط   •   تُحفظ على هذا الجهاز ولا تتزامن مع الخادم العام',
                 bg='#f0dfc1',fg=DARK,pady=8).pack(side='bottom',fill='x')
        self.body=tk.Frame(win,bg=CREAM,padx=20,pady=10);self.body.pack(fill='both',expand=True)
        self.home()

    def error(self,kind,exc,tb):
        if os.environ.get('MADAR_UI_TEST')=='1':raise exc
        status=getattr(exc,'status',0)
        if status==401:self.home()
        msg={401:'انتهت الجلسة، أعد تسجيل الدخول.',403:'تحقق من الحساب وكلمة المرور وصلاحيتك لهذه العملية.',
            409:'يوجد تعارض في الموعد أو تغيّر السجل. حدّث البيانات قبل الإرسال.',
            429:'محاولات كثيرة. انتظر ثم أعد المحاولة.'}.get(status,
            'تعذر إكمال العملية. تحقق من البيانات وكلمة المرور ومن عدم فتح المساحة في نافذة أخرى.')
        messagebox.showerror('مدار',msg,parent=self.win)

    def touch(self,event=None):
        if self.timer:self.win.after_cancel(self.timer)
        self.timer=self.win.after(10*60*1000,self.home) if self.client else None

    def clear(self):
        for w in self.body.winfo_children():w.destroy()
        self.win.update_idletasks()

    def stop(self):
        if self.client:self.client.close()
        self.client=None
        self.touch()

    def quit(self):
        self.stop()
        self.win.destroy()

    def home(self):
        self.stop()
        self.clear()
        self.badge.config(text='نسخة Windows المحلية   •   التدريب')
        box=tk.Frame(self.body,bg=WHITE,padx=26,pady=16)
        box.pack(expand=True)
        choices=sorted(p.name for p in self.root.iterdir() if (p/'data'/'auth.sqlite3').is_file() and (p/'data'/'review.sqlite3').is_file())
        if choices:
            label(box,'الدخول إلى مساحة التدريب',True)
            space=ttk.Combobox(box,values=choices,state='readonly',width=45,justify='right')
            space.set(self.current.name if self.current and self.current.name in choices else choices[0]);space.pack(fill='x',pady=5)
            role=ttk.Combobox(box,values=ROLES,state='readonly',justify='right')
            role.current(0);role.pack(fill='x',pady=5)
            label(box,'كلمة مرور الحساب المحلي')
            pw=ttk.Entry(box,show='●');pw.pack(fill='x',pady=5)
            def login():
                value=pw.get();pw.delete(0,'end')
                self.signin(self.root/space.get(),USERS[role.current()],value)
            pw.bind('<Return>',lambda e:login());pw.focus_set()
            button(bar(box,WHITE),'تسجيل الدخول',login,primary=True)
        else:
            label(box,'ابدأ تدريبك في مدار',True)
            label(box,'أنشئ مساحة منفصلة ثم استخدم حساب القسم والعمادة لتجربة دورة الاعتماد.')
        row=bar(box,WHITE)
        button(row,'مساحة تدريب جديدة',self.setup,primary=not choices)
        button(row,'استعادة نسخة',self.restore)
        button(row,'معاينة ٩ وحدات',lambda:webbrowser.open((HOME/'preview'/'index.html').as_uri()))

    def setup(self):
        self.clear()
        box=tk.Frame(self.body,bg=WHITE,padx=24,pady=16);box.pack(expand=True)
        label(box,'إنشاء مساحة تدريب معزولة',True)
        label(box,'اختر ثلاث كلمات مختلفة، 14 حرفًا على الأقل لكل حساب. احتفظ بها في مكان آمن.')
        fields={}
        for user,name in zip(USERS,ROLES):
            label(box,name+'    '+user)
            e=ttk.Entry(box,show='●',width=46);e.pack(fill='x',pady=4);fields[user]=e
        self.setup_fields=fields
        def submit():
            secrets={u:f.get() for u,f in fields.items()}
            if len(set(secrets.values()))!=3 or not all(14<=len(s)<=256 and s==s.strip() for s in secrets.values()):
                return messagebox.showerror('مدار','الكلمات يجب أن تكون مختلفة ومن 14 إلى 256 حرفًا دون مسافات طرفية.')
            dest=self.root/('Trial-'+uuid.uuid4().hex[:8])
            create(dest,secrets)
            self.current=dest
            self.home()
        row=bar(box,WHITE)
        self.create_button=button(row,'إنشاء المساحة',submit,primary=True)
        button(row,'رجوع',self.home)

    def restore(self):
        bundle=filedialog.askdirectory(title='اختر مجلد النسخة الذي يحتوي على snapshot.madar')
        if not bundle:return
        pw=simpledialog.askstring('استعادة','كلمة مرور النسخة الاحتياطية',show='●')
        if not pw:return
        self.current=desktop_backup.restore(Path(bundle),self.root/('Restored-'+uuid.uuid4().hex[:8]),pw)
        self.home()
        messagebox.showinfo('مدار','تمت الاستعادة في مساحة جديدة، مع بقاء الأصل.')

    def backup(self):
        if not self.client or self.client.user!=USERS[2]:return
        folder=filedialog.askdirectory(title='اختر مجلدًا محليًا خاصًا للنسخ الاحتياطي')
        if not folder:return
        pw=simpledialog.askstring('نسخة مشفرة','اختر كلمة مرور مستقلة من 16 إلى 256 حرفًا',show='●')
        if not pw:return
        if not 16<=len(pw)<=256 or pw!=simpledialog.askstring('نسخة مشفرة','أعد كلمة المرور',show='●'):
            return messagebox.showerror('مدار','تحقق من طول كلمة المرور وتطابقها.')
        if not self.client or self.client.user!=USERS[2]:return
        self.client.accounts()
        self.home()
        result=desktop_backup.create(self.current,Path(folder),pw)
        messagebox.showinfo('مدار','تم حفظ النسخة والتحقق منها. احتفظ بالمجلد كاملًا.\n'+str(result))

    def signin(self,path,user,pw):
        session=Local(path).__enter__()
        try:
            session.login(user,pw)
        except Exception:
            session.close()
            raise
        self.current=path;self.client=session
        self.touch()
        self.badge.config(text=ROLES[USERS.index(user)]+'    |    '+path.name)
        self.clear()
        row=bar(self.body)
        for title,fn in [('التقارير',self.reports)]+([('الحسابات',self.accounts),('نسخة احتياطية',self.backup)] if user==USERS[2] else [
            ('الشعب',self.sections),('التعويضات',self.makeups),('النتائج',self.results)]):
            button(row,title,fn)
        button(row,'خروج',self.home,'left',True)
        self.area=tk.Frame(self.body,bg=CREAM);self.area.pack(fill='both',expand=True)
        self.reports()

    def pane(self,title):
        for w in self.area.winfo_children():w.destroy()
        label(self.area,title,True)

    def table(self,headers,rows):
        self.headers=headers;self.rows=rows
        row=bar(self.area)
        search=ttk.Entry(row,justify='right',width=26);search.pack(side='right',padx=5)
        label_search=tk.Label(row,text='بحث',bg=CREAM,fg=INK);label_search.pack(side='right')
        count=tk.Label(row,bg=CREAM,fg=GOLD);count.pack(side='left',padx=6)
        container=tk.Frame(self.area);container.pack(fill='both',expand=True)
        columns=list(range(len(headers)))
        grid=ttk.Treeview(container,columns=columns,show='headings',selectmode='browse')
        self.grid=grid
        for i,h in enumerate(headers):
            grid.heading(i,text=h,anchor='e')
            grid.column(i,anchor='e',minwidth=110,width=130)
        grid.configure(displaycolumns=columns[::-1])
        sy=ttk.Scrollbar(container,orient='vertical',command=grid.yview)
        sx=ttk.Scrollbar(container,orient='horizontal',command=grid.xview)
        grid.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        sy.pack(side='right',fill='y');sx.pack(side='bottom',fill='x')
        grid.pack(fill='both',expand=True)
        grid.tag_configure('odd',background='#fbf1e3')
        def draw(event=None):
            grid.delete(*grid.get_children())
            q=search.get().strip().lower()
            for i,record in enumerate(rows):
                if q in ' '.join(map(str,record)).lower():
                    grid.insert('',tk.END,iid=str(i),values=tuple(record),tags=('odd',) if i%2 else ())
            count.configure(text=str(len(grid.get_children()))+' سجل')
        search.bind('<KeyRelease>',draw)
        draw()
        button(row,'تصدير النتائج CSV',self.export,'left')

    def export(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')])
        if not path or not self.client:return
        def safe(value):
            text=str(value)
            return "'"+text if text.lstrip().startswith(('=','+','-','@')) else text
        with open(path,'x',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(self.headers)
            writer.writerows([safe(x) for x in self.rows[int(i)]] for i in self.grid.get_children())

    def reports(self):
        d=self.client.reports(PERIODS[self.period.get()],self.anchor.get())
        self.pane('التقارير المؤسسية')
        controls=bar(self.area)
        ttk.Combobox(controls,textvariable=self.period,values=list(PERIODS),state='readonly',justify='right',width=14).pack(side='right',padx=4)
        ttk.Entry(controls,textvariable=self.anchor,width=14).pack(side='right',padx=4)
        button(controls,'عرض',self.reports,primary=True)
        label(self.area,'المقارنة للحركات المؤرخة فقط. الأعداد الأكاديمية حسب نطاق الحساب الحالي.')
        prev=d['comparison']
        rows=[('أكاديمي',k,v,'—','—') for k,v in (d.get('academic') or {}).items()]
        rows.extend(('حالي',k,v,'—','—') for k,v in d['current'].items())
        for k in sorted(set(d['counts'])|set(prev['counts'] if prev else {})):
            rows.append(('حركة',EVENTS.get(k,k),d['counts'].get(k,0),prev['counts'].get(k,0) if prev else '—',prev['delta'][k] if prev else '—'))
        self.table(('النطاق','المؤشر','الحالي','السابق','الفرق'),rows)

    def accounts(self):
        data=self.client.accounts()
        titles={v['id']:v['title'] for v in data['positions']}
        self.pane('حسابات التدريب والتكليفات')
        self.table(('الحساب','التكليف','المسمى','الحالة'),[(r['name'],r['assignment'] or '—',titles.get(r['assignment'],'—'),'نشط' if r['active'] else 'موقوف') for r in data['accounts']])

    def sections(self):
        d=self.client.academic()
        self.pane('الشعب والقاعات')
        self.table(('التخصص','المقرر','القاعة','المجموعة','التاريخ','الوقت'),[(r['program'],r['courseName'],r['room'],r['group'],r['date'],r['start']+' – '+r['end']) for r in d['sections']])

    def results(self):
        d=self.client.academic()
        self.pane('المتوسط الموزون للدرجات المنشورة فقط')
        self.table(('رقم الطالب','الطالب','الساعات المنشورة','ساعات المقررات','قيد النشر','المتوسط التجريبي'),[
             (r['student'],r['name'],r['publishedCredits'],r['credits'],r['pending'],r['percentage'] or '—') for r in d['summaries']])

    def makeups(self):
        d=self.client.academic()
        self.pane('طلبات التعويض الدراسي')
        sections={r['id']:r['courseName'] for r in d['sections']}
        controls=bar(self.area)
        def act(op):
            payload={}
            if op=='propose':
                if len(sections)!=1:return messagebox.showwarning('مدار','يلزم اختيار شعبة واحدة.')
                payload.update(section=next(iter(sections)),date=day.get(),start=start.get(),end=end.get())
            else:
                selected=self.grid.selection()
                if not selected:return messagebox.showwarning('مدار','اختر طلبًا من الجدول.')
                r=d['makeups'][int(selected[0])]
                if r['status']!='pending':return messagebox.showwarning('مدار','سبق البت في الطلب.')
                payload['id']=r['id']
            reason=simpledialog.askstring('مدار','سبب الطلب أو القرار',parent=self.win)
            if not reason or not reason.strip() or not self.client:return
            self.client.action(d,op=op,reason=reason.strip(),**payload)
            self.makeups()
        if self.client.user==USERS[1]:
            term=d['term']
            label(self.area,'فصل التدريب  '+term['start']+'  —  '+term['end']+'     |     التاريخ ثم وقت البدء والانتهاء')
            day,start,end=[ttk.Entry(controls,width=12) for _ in range(3)]
            for e,v in zip((day,start,end),(term['start'],'09:00','10:00')):
                e.insert(0,v);e.pack(side='right',padx=4)
            button(controls,'طلب تعويض',lambda:act('propose'),primary=True)
            button(controls,'إلغاء الطلب',lambda:act('cancel'))
        else:
            button(controls,'اعتماد المحدد',lambda:act('approve'),primary=True)
            button(controls,'رفض المحدد',lambda:act('reject'))
        button(controls,'تحديث',self.makeups,'left')
        self.table(('المقرر','التاريخ','الوقت','القاعة','السبب','الحالة'),[(sections.get(r['section'],'—'),r['date'],r['start']+' – '+r['end'],r['room'],r['reason'],STATUS[r['status']]) for r in d['makeups']])

if __name__=='__main__':
    if os.name!='nt':os.umask(0o077)
    window=tk.Tk()
    App(window,path_user())
    window.mainloop()
