"""R54 backup format with explicit in-memory key input; inherited snapshot and integrity checks."""
import base64, contextlib, datetime, hashlib, json, os, secrets, sqlite3, uuid
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from protection_r54 import separate, lease, NAMES, MAGIC, LIMIT, snapshot, private_write, integrity, audit_head

def _backup(root,output,key,k):
    root=Path(root);output=Path(output);separate(key,output,root)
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

def _decode(path,key,k):
    separate(key,path);p=Path(path)
    if p.stat().st_size>LIMIT+128:raise ValueError('Backup exceeds pilot cap')
    b=p.read_bytes()
    if not b.startswith(MAGIC):raise ValueError('Invalid backup format')
    i=len(MAGIC);raw=AESGCM(k).decrypt(b[i:i+12],b[i+12:],MAGIC);d=json.loads(raw)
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

def _restore(path,key,target,k):
    target=Path(target).resolve();separate(key,path,target)
    d=_decode(path,key,k)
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
