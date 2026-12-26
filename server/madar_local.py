"""Local-only R18 review service. No production authentication or migration."""
import argparse, base64, hmac, json, os, secrets, sqlite3, threading, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from curriculum_validation_r29 import validate_curriculum
from text_validation_r31 import validate_text
from continuity_validation_r32 import validate_continuity

ROOT=Path(__file__).resolve().parent
KEYS=['byc-design-r2','BYC-MADAR-R2-PRO-PILOT','BYC-MADAR-R2-PROFILES','BYC-MADAR-R2-MASTER-PILOT','BYC-MADAR-R2-SANDBOX','byc-madar-r6-workspaces-v1','BYC-MADAR-R7-PEOPLE']
MAX_BODY=100*1024*1024
MAX_FILE=20*1024*1024
DEFAULTS={KEYS[0]:{'style':'glass'},KEYS[1]:{'requests':[],'apps':[]},KEYS[2]:{},KEYS[3]:{'records':{},'audit':[]},KEYS[4]:{'forms':[],'plans':{},'seen':[],'lms':[],'audit':[]},KEYS[5]:{'records':[],'events':[]},KEYS[6]:[]}
def dump(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def validate_inline_attachments(v):
    block=v.get('r28Files')
    if block is None:return
    if not isinstance(block,dict) or not isinstance(block.get('files'),list):raise ValueError('Invalid R28 attachments')
    total=0; ids=set(); refs=set()
    for f in block['files']:
        if not isinstance(f,dict):raise ValueError('Invalid R28 attachment')
        mime=f.get('type'); signs={'application/pdf':b'%PDF-','image/png':b'\x89PNG\r\n\x1a\n','image/jpeg':b'\xff\xd8\xff'}
        if mime not in signs or not isinstance(f.get('data'),str) or len(f['data'])>2796204:raise ValueError('Invalid R28 attachment type/size')
        raw=base64.b64decode(f['data'],validate=True)
        if not raw.startswith(signs[mime]) or not 0<len(raw)<=2*1024*1024 or f.get('size')!=len(raw):raise ValueError('Invalid R28 attachment bytes')
        total+=len(raw)
        if total>12*1024*1024:raise ValueError('R28 attachment limit exceeded')
        if not isinstance(f.get('id'),str) or not f['id'] or f['id'] in ids:raise ValueError('Duplicate attachment ID')
        ids.add(f['id'])
        kind=f.get('kind'); key=f.get('ref')
        if kind=='portal': records=v.get('r24Portal',{}).get('requests',[]); statuses=('submitted',)
        elif kind=='archive': records=v.get('r27Office',{}).get('register',[]); statuses=('pending','accepted','returned')
        else:raise ValueError('Invalid attachment relation')
        if not isinstance(key,str) or not any(isinstance(r,dict) and r.get('id')==key for r in records) or f.get('status') not in statuses:raise ValueError('Broken attachment relation')
        if not isinstance(f.get('name'),str) or not f['name'] or len(f['name'])>160:raise ValueError('Invalid filename')

def validate_store(k,v):
    if k not in KEYS: raise ValueError('Unknown store')
    if k==KEYS[6]:
        if not isinstance(v,list): raise ValueError('Invalid people store')
    elif not isinstance(v,dict): raise ValueError('Invalid store object')
    if k==KEYS[1] and any(not isinstance(v.get(x),list) for x in ('requests','apps')): raise ValueError('Invalid admission store')
    if k==KEYS[3] and (not isinstance(v.get('records'),dict) or not all(isinstance(x,list) for x in v['records'].values()) or not isinstance(v.get('audit'),list)): raise ValueError('Invalid main store')
    if k==KEYS[4] and (not isinstance(v.get('plans'),dict) or any(not isinstance(v.get(x),list) for x in ('forms','seen','lms','audit'))): raise ValueError('Invalid workflow store')
    if k==KEYS[5] and any(not isinstance(v.get(x),list) for x in ('records','events')): raise ValueError('Invalid workspace store')
    if k==KEYS[2]:
        for p in v.values():
            if not isinstance(p,dict) or not isinstance(p.get('docs',[]),list) or any(not isinstance(d,dict) for d in p.get('docs',[])): raise ValueError('Invalid profile store')
    if k==KEYS[3]:
        validate_inline_attachments(v)
        validate_curriculum(v)
        validate_text(v)
        validate_continuity(v)
    dump(v)
def validate_file(k,f):
    if not isinstance(k,str) or not k or len(k)>512 or not isinstance(f,dict) or not isinstance(f.get('type'),str) or len(f['type'])>150: raise ValueError('Invalid attachment')
    if not isinstance(f.get('data'),str) or len(f['data'])>((MAX_FILE+2)//3)*4: raise ValueError('Attachment too large')
    data=base64.b64decode(f['data'],validate=True)
    if len(data)>MAX_FILE: raise ValueError('Attachment too large')
    return f['type'],data

def validate_snapshot(s):
    if not isinstance(s,dict) or s.get('format')!='BYC-MADAR-PORTABLE-18' or s.get('version')!=18 or not isinstance(s.get('stores'),dict) or set(s['stores'])!=set(KEYS) or not isinstance(s.get('files'),dict): raise ValueError('Invalid R18 snapshot')
    for k,v in s['stores'].items(): validate_store(k,v)
    for k,f in s['files'].items(): validate_file(k,f)
    for p in s['stores'][KEYS[2]].values():
        refs=[p.get('photo')]+[d.get('key') or d.get('id') for d in p.get('docs',[])]
        if any(k and k not in s['files'] for k in refs): raise ValueError('Missing referenced attachment')
    return s

class Store:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.executescript('CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL); INSERT OR IGNORE INTO meta VALUES(1,0); CREATE TABLE IF NOT EXISTS stores (key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE IF NOT EXISTS files (key TEXT PRIMARY KEY,mime TEXT NOT NULL,data BLOB NOT NULL);')
            c.executemany('INSERT OR IGNORE INTO stores VALUES(?,?)',[(k,dump(v)) for k,v in DEFAULTS.items()])
        if os.name!='nt': os.chmod(self.path,0o600)
    def connect(self):
        c=sqlite3.connect(self.path,timeout=10);c.execute('PRAGMA synchronous=FULL');return c
    def bootstrap(self):
        with self.connect() as c:
            c.execute('BEGIN'); rev=c.execute('SELECT revision FROM meta').fetchone()[0];s={k:json.loads(v) for k,v in c.execute('SELECT key,value FROM stores')};return rev,s
    def rpc(self,r):
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE'); rev=c.execute('SELECT revision FROM meta').fetchone()[0]
            if type(r.get('revision')) is not int or r['revision']!=rev: raise RuntimeError('Revision conflict; reload before editing')
            op=r.get('op');k=r.get('key')
            if op=='store':
                validate_store(k,r.get('value'));c.execute('UPDATE stores SET value=? WHERE key=?',(dump(r['value']),k))
            elif op=='putFile':
                t,d=validate_file(k,r.get('file'));c.execute('INSERT OR REPLACE INTO files VALUES(?,?,?)',(k,t,d))
            elif op=='status':return {'ok':True,'revision':rev}
            elif op=='getFile':
                row=c.execute('SELECT mime,data FROM files WHERE key=?',(k,)).fetchone();return {'ok':True,'revision':rev,'file':{'type':row[0],'data':base64.b64encode(row[1]).decode()} if row else None}
            else: raise ValueError('Unknown operation')
            rev+=1;c.execute('UPDATE meta SET revision=?',(rev,));return {'ok':True,'revision':rev}
    def restore(self,s):
        validate_snapshot(s)
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT revision FROM meta').fetchone()[0]!=0: raise RuntimeError('Restore requires a new empty database')
            for k,v in s['stores'].items(): c.execute('UPDATE stores SET value=? WHERE key=?',(dump(v),k))
            for k,f in s['files'].items():
                t,d=validate_file(k,f);c.execute('INSERT INTO files VALUES(?,?,?)',(k,t,d))
            c.execute('UPDATE meta SET revision=1')

