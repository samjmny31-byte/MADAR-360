"""R54 local review protection. Never use against production databases."""
import argparse, base64, contextlib, datetime, hashlib, hmac, ipaddress, json, os, pathlib, secrets, sqlite3, ssl, tempfile, time, uuid
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
Path=pathlib.Path
NAMES=('auth.sqlite3','review.sqlite3')
MAGIC=b'MADAR-R54-AES256GCM\x00'
LIMIT=128*1024*1024
class ManagedConnection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()
def connect(self):
    c=sqlite3.connect(self.path,timeout=10,factory=ManagedConnection)
    try:c.execute('PRAGMA synchronous=FULL');c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA recursive_triggers=ON');return c
    except BaseException:c.close();raise

def install():
    from secure_review_r45_next import Auth
    from madar_local import Store
    Auth.connect=Store.connect=connect

def audit_guard(auth):
    with auth.connect() as c:
        for table in ('events','settings'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"CREATE TRIGGER IF NOT EXISTS r54_{table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT, 'Append-only audit'); END")
        # REPLACE can implicitly delete a row without firing delete triggers.
        c.execute("CREATE TRIGGER IF NOT EXISTS r54_events_insert BEFORE INSERT ON events WHEN NEW.seq != COALESCE((SELECT MAX(seq)+1 FROM events),1) BEGIN SELECT RAISE(ABORT,'Invalid audit sequence'); END")

def private_write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    except BaseException:
        path.unlink(missing_ok=True);raise

def key_read(path):
    p=Path(path)
    if p.is_symlink() or (os.name!='nt' and p.stat().st_mode&0o077):raise ValueError('Key file must be private')
    b=p.read_bytes()
    if len(b)!=32:raise ValueError('Invalid key length')
    return b

def separate(key,artifact,root=None):
    k=Path(key).resolve();a=Path(artifact).resolve()
    if k==a or k.parent==a.parent or (root and (k.is_relative_to(Path(root).resolve()) or a.is_relative_to(Path(root).resolve()))):raise ValueError('Use separate key, backup and data locations')

@contextlib.contextmanager
def lease(root):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    with open(root/'.r54.lock','a+b') as f:
        f.seek(0,2)
        if f.tell()==0:f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e:raise RuntimeError('R54 data directory is busy; stop server') from e
        else:
            import fcntl
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as e:raise RuntimeError('R54 data directory is busy; stop server') from e
        try:yield root
        finally:
            f.seek(0)
            if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f,fcntl.LOCK_UN)

def readonly(p):return sqlite3.connect(Path(p).resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
def integrity(c):
    if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('SQLite integrity failure')
def audit_head(c):
    key=c.execute('SELECT audit_key FROM settings WHERE id=1').fetchone()[0];prev='0'*64;count=0
    for seq,payload,mac in c.execute('SELECT seq,payload,mac FROM events ORDER BY seq'):
        count+=1;d=json.loads(payload)
        if seq!=count or d['seq']!=seq or d['prev']!=prev or not hmac.compare_digest(mac,hmac.new(key,payload.encode(),hashlib.sha256).hexdigest()):raise ValueError('Audit chain invalid')
        prev=mac
    return {'count':count,'mac':prev}
def snapshot(p,name):
    if not p.is_file() or p.is_symlink():raise ValueError('Missing or invalid review database')
    if p.stat().st_size>LIMIT:raise ValueError('Database exceeds pilot backup cap')
    with contextlib.closing(readonly(p)) as src,contextlib.closing(sqlite3.connect(':memory:')) as dst:
        deadline=time.monotonic()+15;page_size=src.execute('PRAGMA page_size').fetchone()[0]
        def progress(status,remaining,total):
            if time.monotonic()>deadline:raise TimeoutError('SQLite backup timeout')
            if total*page_size>LIMIT:raise ValueError('Backup page limit')
        src.backup(dst,pages=128,progress=progress,sleep=.05)
        # Normalize a WAL-mode snapshot to a self-contained rollback-journal image.
        dst.execute('VACUUM');integrity(dst)
        tables={x[0] for x in dst.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required={'accounts','settings','events','assignment_bindings','portal_accounts'} if name==NAMES[0] else {'meta','stores','files'}
        if not required<=tables:raise ValueError('Unexpected database schema')
        head=audit_head(dst) if name==NAMES[0] else {'revision':dst.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0]}
        raw=dst.serialize()
        if len(raw)>LIMIT:raise ValueError('Database exceeds pilot backup cap')
        return {'sha256':hashlib.sha256(raw).hexdigest(),'data':base64.b64encode(raw).decode(),'state':head}

def backup(root,output,key):
    root=Path(root);output=Path(output);separate(key,output,root);k=key_read(key)
    with lease(root):
        # Only R54-managed processes are covered by lease. SQLite backup also captures WAL.
        payload={'format':1,'id':str(uuid.uuid4()),'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':{n:snapshot(root/n,n) for n in NAMES}}
        raw=json.dumps(payload,separators=(',',':')).encode()
        if len(raw)>LIMIT:raise ValueError('Backup exceeds pilot cap')
        nonce=secrets.token_bytes(12);sealed=MAGIC+nonce+AESGCM(k).encrypt(nonce,raw,MAGIC)
        # Publish only fully written files; exclusive hard link prevents overwrite.
        output.parent.mkdir(parents=True,exist_ok=True)
        tmp=output.parent/('.r54-'+uuid.uuid4().hex+'.tmp')
        try:private_write(tmp,sealed);os.link(tmp,output)
        finally:tmp.unlink(missing_ok=True)
        return {'id':payload['id'],'utc':payload['utc'],'sha256':hashlib.sha256(sealed).hexdigest(),'files':{n:{k:v for k,v in x.items() if k!='data'} for n,x in payload['files'].items()}}

def decode(path,key):
    separate(key,path);p=Path(path)
    if p.stat().st_size>LIMIT+128:raise ValueError('Backup exceeds pilot cap')
    b=p.read_bytes()
    if not b.startswith(MAGIC):raise ValueError('Invalid backup format')
    i=len(MAGIC);raw=AESGCM(key_read(key)).decrypt(b[i:i+12],b[i+12:],MAGIC);d=json.loads(raw)
    if d['format']!=1 or set(d['files'])!=set(NAMES):raise ValueError('Unexpected backup contents')
    for n,x in d['files'].items():
        blob=base64.b64decode(x['data'],validate=True)
        if hashlib.sha256(blob).hexdigest()!=x['sha256']:raise ValueError('Backup hash mismatch')
        with contextlib.closing(sqlite3.connect(':memory:')) as c:
            c.deserialize(blob);integrity(c)
            state=audit_head(c) if n==NAMES[0] else {'revision':c.execute('SELECT revision FROM meta WHERE id=1').fetchone()[0]}
            if state!=x['state']:raise ValueError('State mismatch')
        x['data']=blob
    return d

def restore(path,key,target):
    target=Path(target).resolve();separate(key,path,target)
    d=decode(path,key)
    # No overwrite, including empty existing directory. Remove only our own new target on failure.
    target.mkdir(parents=False,exist_ok=False,mode=0o700)
    try:
        private_write(target/'RESTORE_IN_PROGRESS',b'1')
        for n,x in d['files'].items():private_write(target/n,x['data'])
        private_write(target/'RESTORE_COMPLETE.json',json.dumps({'id':d['id'],'utc':d['utc']}).encode())
        (target/'RESTORE_IN_PROGRESS').unlink()
    except BaseException:
        for n in (*NAMES,'RESTORE_COMPLETE.json','RESTORE_IN_PROGRESS'):(target/n).unlink(missing_ok=True)
        target.rmdir();raise
    return d['id']

def verify_anchor(root,path,key):
    d=decode(path,key);anchor=d['files'][NAMES[0]]['state']
    with lease(root),contextlib.closing(readonly(Path(root)/NAMES[0])) as c:
        head=audit_head(c);row=c.execute('SELECT mac FROM events WHERE seq=?',(anchor['count'],)).fetchone()
        return head['count']>=anchor['count'] and (anchor['count']==0 or bool(row and hmac.compare_digest(row[0],anchor['mac'])))

def tls_create(directory):
    d=Path(directory);d.mkdir(parents=True,exist_ok=False,mode=0o700)
    ca_key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    k=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    now=datetime.datetime.now(datetime.timezone.utc)
    ca_name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'MADAR R54 Local Pilot CA')])
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'127.0.0.1')])
    ca_ski=x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key())
    ca=x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(days=90)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).add_extension(ca_ski,critical=False).add_extension(x509.KeyUsage(False,False,False,False,False,True,True,False,False),critical=True).sign(ca_key,hashes.SHA256())
    cert=x509.CertificateBuilder().subject_name(name).issuer_name(ca_name).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(days=90)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()),critical=False).add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ca_ski),critical=False).add_extension(x509.KeyUsage(True,False,True,False,False,False,False,False,False),critical=True).add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(ca_key,hashes.SHA256())
    private_write(d/'key.pem',k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private_write(d/'cert.pem',cert.public_bytes(serialization.Encoding.PEM));private_write(d/'ca.pem',ca.public_bytes(serialization.Encoding.PEM))
    return ca.fingerprint(hashes.SHA256()).hex()

def tls_context(cert,key):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(cert,key);return ctx

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='op',required=True)
    for op,args in {'keygen':['key'],'tls-init':['directory'],'backup':['root','output','key'],'restore':['path','key','target'],'verify':['path','key'],'anchor':['root','path','key']}.items():
        q=s.add_parser(op)
        for arg in args:q.add_argument(arg,type=Path)
    a=p.parse_args()
    if a.op=='keygen':private_write(a.key,secrets.token_bytes(32));print('Key created; keep separately.');return
    if a.op=='tls-init':print('Certificate SHA256:',tls_create(a.directory));return
    if a.op=='backup':print(json.dumps(backup(a.root,a.output,a.key)));return
    if a.op=='restore':print('Restored:',restore(a.path,a.key,a.target));return
    if a.op=='verify':d=decode(a.path,a.key);print('Verified:',d['id']);return
    if a.op=='anchor':ok=verify_anchor(a.root,a.path,a.key);print('Audit anchor:',ok);raise SystemExit(0 if ok else 1)
if __name__=='__main__':main()
