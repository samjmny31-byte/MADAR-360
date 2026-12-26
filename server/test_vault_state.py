import os,secrets,tempfile,json,unittest,base64
from pathlib import Path
from unittest.mock import patch
from vault_state import State
import secure_scoped_r56x as server
from institutional import provision
from init_r55b_demo import initialize
from cryptography.exceptions import InvalidTag

class Persistence(unittest.TestCase):
 def test_recovery(self):
    os.umask(0o077)
    memory={'version':0}
    class Local(State):
        def rpc(self,**fields):
            if fields:
                if memory['version']!=fields['expected']:raise RuntimeError('Conflict')
                memory.update(version=memory['version']+1,data=fields['sealed'])
            return memory
    env=dict(STATE_BOOTSTRAP='yes',STATE_TOKEN='example',STATE_HOST='a'*20+'.supabase.co',STATE_PUBLIC='test',STATE_KEY=secrets.token_hex(32))
    with tempfile.TemporaryDirectory() as tmp:
        def load(i):
            with patch.dict(os.environ,env):
                r=Local(Path(tmp)/i);return r,r.load()
        v,ready=load('v1')
        self.assertFalse(ready)
        pw={x+'-demo':secrets.token_urlsafe(24) for x in 'dean department control lecturer guardian audit student'.split()}
        initialize(v.root,pw)
        auth=server.PortalAuth(v.root/'data/auth.sqlite3')
        provision(auth,secrets.token_urlsafe(24))
        v.save()
        v2,ready=load('v2')
        self.assertTrue(ready)
        auth=server.PortalAuth(v2.root/'data/auth.sqlite3')
        self.assertEqual(auth.binding('dean-demo'),'BYC-A-010')
        self.assertTrue(auth.verify()[0])
        v2.save()
        with self.assertRaises(RuntimeError):v.save()
        self.assertFalse(v.ready)
        damaged=bytearray(base64.b64decode(memory['data']))
        damaged[-1]^=1
        memory['data']=base64.b64encode(damaged).decode()
        with self.assertRaises(InvalidTag):load('v3')
