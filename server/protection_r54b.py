"""R54B isolated pilot vault, authenticated external audit anchors, backup compatibility.
No production or database-at-rest encryption claim. Never store passwords in args/env.
"""
import argparse, contextlib, datetime, getpass, hashlib, hmac, json, os, secrets, stat, uuid
from pathlib import Path
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import protection_r54 as old
VAULT_MAGIC=b'MADAR-R54B-VAULT\x00'; ANCHOR_MAGIC=b'MADAR-R54B-ANCHOR\x00'

def check_private_file(p):
    p=Path(p); s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1:raise ValueError('Private regular file required')
    if os.name!='nt' and (s.st_uid!=os.getuid() or s.st_mode&0o077):raise ValueError('Private file ownership/mode required')
    return p

def check_data_directory(p):
    p=Path(p)
    if p.is_symlink():raise ValueError('Symlink data directory denied')
    p.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not p.is_dir():raise ValueError('Data directory required')
    if os.name!='nt':
        s=p.stat()
        if s.st_uid!=os.getuid() or s.st_mode&0o077:raise ValueError('Data directory must be owned by current user and mode 0700')
    for n in (*old.NAMES,*(n+s for n in old.NAMES for s in ('-wal','-shm','-journal')),'.r54.lock'):
        f=p/n
        if f.exists() or f.is_symlink():check_private_file(f)
    return p

def derive(password,salt):
    if not isinstance(password,str) or not 16<=len(password)<=256 or len(password.encode())>1024:raise ValueError('Passphrase must be 16–256 characters')
    return Scrypt(salt=salt,length=32,n=2**17,r=8,p=1).derive(password.encode())

def seal_vault(path,password,key=None):
    key=secrets.token_bytes(32) if key is None else key
    if len(key)!=32:raise ValueError('Invalid key size')
    salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12);header=VAULT_MAGIC+salt+nonce
    old.private_write(path,header+AESGCM(derive(password,salt)).encrypt(nonce,key,header))

def open_vault(path,password):
    p=check_private_file(path);i=len(VAULT_MAGIC)
    if p.stat().st_size!=i+16+12+48:raise ValueError('Invalid vault size')
    b=p.read_bytes()
    if not b.startswith(VAULT_MAGIC):raise ValueError('Invalid vault format')
    return AESGCM(derive(password,b[i:i+16])).decrypt(b[i+16:i+28],b[i+28:],b[:i+28])

def migrate_key(raw,vault,password):
    old.separate(raw,vault);seal_vault(vault,password,old.key_read(raw))

def rewrap(vault,new_vault,password,new_password):
    if Path(vault).resolve()==Path(new_vault).resolve():raise ValueError('New vault required')
    seal_vault(new_vault,new_password,open_vault(vault,password))

from backup_engine_r54b import _backup,_decode,_restore

def backup(root,output,vault,password):return _backup(root,output,vault,open_vault(vault,password))
def verify(path,vault,password):return _decode(path,vault,open_vault(vault,password))['id']
def restore(path,vault,target,password):return _restore(path,vault,target,open_vault(vault,password))

def canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()

def anchor_create(root,output,vault,password):
    old.separate(vault,output,root); key=open_vault(vault,password)
    with old.lease(root),contextlib.closing(old.readonly(Path(root)/old.NAMES[0])) as c:
        c.execute('BEGIN');head=old.audit_head(c)
        # Bind to audit database identity without exposing its key.
        dbkey=c.execute('SELECT audit_key FROM settings WHERE id=1').fetchone()[0]
        d={'format':1,'id':str(uuid.uuid4()),'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'db_id':hmac.new(key,b'identity\x00'+dbkey,hashlib.sha256).hexdigest(),'head':head}
    data=canonical(d);old.private_write(output,canonical({'anchor':d,'mac':hmac.new(key,ANCHOR_MAGIC+data,hashlib.sha256).hexdigest()}));return d

def anchor_check(root,path,vault,password):
    old.separate(vault,path,root);key=open_vault(vault,password);p=check_private_file(path)
    if p.stat().st_size>8192:raise ValueError('Anchor size limit')
    obj=json.loads(p.read_bytes());d=obj['anchor']
    if not hmac.compare_digest(obj['mac'],hmac.new(key,ANCHOR_MAGIC+canonical(d),hashlib.sha256).hexdigest()) or d['format']!=1:raise ValueError('Anchor authentication failed')
    with old.lease(root),contextlib.closing(old.readonly(Path(root)/old.NAMES[0])) as c:
        c.execute('BEGIN');head=old.audit_head(c);dbkey=c.execute('SELECT audit_key FROM settings WHERE id=1').fetchone()[0]
        if not hmac.compare_digest(d['db_id'],hmac.new(key,b'identity\x00'+dbkey,hashlib.sha256).hexdigest()):return False
        n=d['head']['count'];r=c.execute('SELECT mac FROM events WHERE seq=?',(n,)).fetchone()
        return head['count']>=n and (n==0 or bool(r and hmac.compare_digest(r[0],d['head']['mac'])))

def password(confirm=False):
    p=getpass.getpass('Vault passphrase: ')
    if confirm and p!=getpass.getpass('Confirm passphrase: '):raise ValueError('Passphrases differ')
    return p

def main():
    if os.name!='nt':os.umask(0o077)
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='op',required=True)
    for op,args in {'vault-init':['vault'],'vault-import':['raw','vault'],'vault-rewrap':['vault','new_vault'],'backup':['root','output','vault'],'verify':['path','vault'],'restore':['path','vault','target'],'anchor-create':['root','output','vault'],'anchor-check':['root','path','vault']}.items():
        q=s.add_parser(op)
        for a in args:q.add_argument(a,type=Path)
    a=p.parse_args();v=vars(a).copy();op=v.pop('op')
    try:
        if op=='vault-init':seal_vault(a.vault,password(True));print('Vault created');return
        if op=='vault-import':migrate_key(a.raw,a.vault,password(True));print('Vault imported; original key retained');return
        if op=='vault-rewrap':rewrap(a.vault,a.new_vault,password(),password(True));print('New vault created; original retained');return
        f={'backup':backup,'verify':verify,'restore':restore,'anchor-create':anchor_create,'anchor-check':anchor_check}[op]
        result=f(**v,password=password());print(json.dumps(result));raise SystemExit(1 if result is False else 0)
    except Exception as e:print('Operation failed:',type(e).__name__);raise SystemExit(1)
if __name__=='__main__':main()
