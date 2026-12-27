"""Native Windows acceptance. Always use a disposable workspace."""
from pathlib import Path
import secrets
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

@unittest.skipUnless(sys.platform=='win32','Windows desktop only')
class WindowsUI(unittest.TestCase):
    def test_window(self):
        import tkinter as tk
        from desktop_app import App, USERS
        win=tk.Tk()
        win.withdraw()
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,MADAR_UI_TEST='1'):
            app=App(win,Path(t))
            try:
                app.setup()
                pw={k:secrets.token_urlsafe(24) for k in USERS}
                for user,value in pw.items():app.setup_fields[user].insert(0,value)
                app.create_button.invoke()
                self.assertTrue(app.current.is_dir())
                src=app.current
                app.signin(src,USERS[1],pw[USERS[1]])
                app.sections()
                self.assertEqual(len(app.rows),1)
                app.makeups()
                def click(root,text):
                    for w in root.winfo_children():
                        if isinstance(w,tk.Button) and w['text']==text:
                            w.invoke()
                            return True
                        if click(w,text):return True
                    return False
                import tkinter.ttk as ttk
                def children(root):
                    for w in root.winfo_children():
                        yield w
                        yield from children(w)
                day=next(w for w in children(app.area) if isinstance(w,ttk.Entry) and len(w.get())==10)
                day.delete(0,'end');day.insert(0,'2025-02-12')
                with patch('desktop_app.simpledialog.askstring',return_value='تدريب'):
                    self.assertTrue(click(app.area,'طلب تعويض'))
                    self.assertEqual(app.rows[0][-1],'بانتظار المراجعة')
                    app.home()
                    app.signin(src,USERS[0],pw[USERS[0]])
                    app.makeups()
                    app.grid.selection_set('0')
                    self.assertTrue(click(app.area,'اعتماد المحدد'))
                    self.assertEqual(app.rows[0][-1],'معتمد')
                app.results()
                app.sections()
                self.assertEqual(len(app.grid.get_children()),12)
                f=Path(t)/'test.csv'
                with patch('desktop_app.filedialog.asksaveasfilename',return_value=str(f)):
                    app.export()
                    self.assertEqual(len(f.read_text(encoding='utf-8-sig').splitlines()),13)
                app.home()
                app.signin(src,USERS[2],pw[USERS[2]])
                app.accounts()
                self.assertTrue(app.rows)
                import desktop_backup
                secret=secrets.token_urlsafe(24)
                with patch('desktop_app.simpledialog.askstring',return_value=secret),patch('desktop_app.messagebox.showinfo'),patch('desktop_app.filedialog.askdirectory',return_value=t):
                    app.backup()
                bundle=next(Path(t).glob('MADAR-*'))
                with patch('desktop_app.simpledialog.askstring',return_value=secret),patch('desktop_app.messagebox.showinfo'),patch('desktop_app.filedialog.askdirectory',return_value=str(bundle)):
                    app.restore()
                self.assertNotEqual(app.current,src)
                app.signin(app.current,USERS[0],pw[USERS[0]])
                app.makeups()
                self.assertEqual(app.rows[0][-1],'معتمد')
            finally:app.quit()
