"""Single-writer synthetic trial; restore only authenticated snapshots."""
import os, json, base64, http.client, re
from protection_r54 import backup,restore,private_write,tls_create

class State:
    def __init__(self,root):
        self.root=root
        self.key=root/'keys'/'state'
        self.path=root/'transfer'/'snapshot'
        self.host=os.environ['STATE_HOST']
        if not re.fullmatch('[a-z]{20}\\.supabase\\.co', self.host):raise ValueError('Invalid storage host')
        self.token=os.environ.pop('STATE_TOKEN')
        self.api=os.environ['STATE_PUBLIC']
        private_write(self.key,bytes.fromhex(os.environ.pop('STATE_KEY')))
        self.ready=True

    def rpc(self,**fields):
        c=http.client.HTTPSConnection(self.host,timeout=12)
        try:
            c.request('POST','/rest/v1/rpc/madar_state',json.dumps(dict(fields,token=self.token)),
                      {'apikey':self.api,'Content-Type':'application/json'})
            r=c.getresponse()
            if r.status!=200:raise RuntimeError('State service HTTP '+str(r.status))
            payload=r.read(33554433)
            if len(payload)>33554432:raise RuntimeError("Snapshot response exceeds 32 MiB")
            return json.loads(payload)
        finally:c.close()

    @staticmethod
    def revision(row):
        if not isinstance(row,dict) or type(row.get('version')) is not int or row['version']<0:
            raise RuntimeError('Invalid storage revision')
        return row['version']

    def load(self):
        self.ready=False
        row=self.rpc()
        self.version=self.revision(row)
        if self.version==0:
            if os.environ.get('STATE_BOOTSTRAP')!='yes':raise RuntimeError('Empty storage requires explicit bootstrap')
            if row.get('data') not in (None,''):
                raise RuntimeError('Unexpected data in empty store')
            self.ready=True
            return False
        private_write(self.path,base64.b64decode(row['data'],validate=True))
        restore(self.path,self.key,self.root/'data')
        self.path.unlink()
        tls_create(self.root/'tls/local-ca')
        self.ready=True
        print('Restored verified state',self.version,flush=True)
        return True

    def save(self):
        if not self.ready:raise RuntimeError('Writes suspended until verified reload')
        self.ready=False
        backup(self.root/'data',self.path,self.key)
        sealed=base64.b64encode(self.path.read_bytes()).decode('ascii')
        self.path.unlink()
        if len(sealed)>33554432-65536:raise RuntimeError("Snapshot exceeds restore budget")
        expected=self.version+1
        try:
            row=self.rpc(expected=self.version,sealed=sealed)
        except (TimeoutError, ConnectionError, http.client.IncompleteRead, json.JSONDecodeError):
            # Never repeat a business action or assume an ambiguous write succeeded.
            row=self.rpc()
            if self.revision(row)!=expected or row.get('data')!=sealed:
                raise RuntimeError('Snapshot not confirmed') from None
            print('Verified persisted snapshot after interrupted response',flush=True)
        if self.revision(row)!=expected:raise RuntimeError('State conflict')
        self.version=expected
        self.ready=True

