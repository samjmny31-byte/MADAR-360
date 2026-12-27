import os,tempfile,secrets,unittest
from pathlib import Path
from desktop_runtime import Local,USERS,ResponseError,create
import desktop_backup

class Desktop(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask,os.umask(0o077))
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder=Path(t.name)
        self.root=self.folder/'مدار 360'
        self.p={u:secrets.token_urlsafe(24) for u in USERS}

    def test_workflow(self):
        create(self.root,self.p)
        with self.assertRaises(FileExistsError):create(self.root,self.p)
        with Local(self.root) as client:
            with self.assertRaises(RuntimeError):
                with Local(self.root):pass
            with self.assertRaises(ResponseError):client.reports()
            with self.assertRaises(ResponseError):client.login(USERS[1],'incorrect')
            client.login(USERS[1],self.p[USERS[1]])
            with self.assertRaises(ResponseError):client.accounts()
            view=client.academic()
            self.assertEqual(len(view['sections']),1)
            request=client.action(view,op='propose',section=view['sections'][0]['id'],
                date='2025-02-12',start='09:00',end='10:00',reason='تدريب محلي')
            self.assertEqual(request['status'],'pending')
        with Local(self.root) as client:
            client.login(USERS[0],self.p[USERS[0]])
            self.assertEqual(client.reports('month','2025-02-01')['academic']['الشعب المتاحة'],12)
            view=client.academic()
            self.assertEqual(client.action(view,op='approve',id=request['id'],reason='تمت المراجعة')['status'],'approved')
        secret=secrets.token_urlsafe(22)
        bundle=desktop_backup.create(self.root,self.folder/'backups',secret)
        clone=desktop_backup.restore(bundle,self.folder/'clone',secret)
        with Local(clone) as client:
            client.login(USERS[0],self.p[USERS[0]])
            self.assertEqual([r['status'] for r in client.academic()['makeups'] if r['id']==request['id']],['approved'])
        with Local(clone) as client:
            client.login(USERS[2],self.p[USERS[2]])
            self.assertEqual(len(client.accounts()['positions']),45)
            with self.assertRaises(ResponseError):client.academic()

    def test_reject(self):
        with self.assertRaises(ValueError):create(self.root,dict.fromkeys(USERS,'a'*15))
        self.assertFalse(self.root.exists())
        with self.assertRaises(ValueError):
            with Local(self.root):pass
