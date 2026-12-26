"""R48 pilot: canonical form-owned attachments and minimum own identity projection."""
import base64, binascii, hashlib, hmac, re, secrets
from scoped_forms_r47 import Forms, ASSIGNMENTS, MAIN, NotFound, Forbidden, Conflict, token, now, text
from scoped_tasks_r46 import ORG
from madar_local import dump, validate_store
PEOPLE={p['id']:p for p in ORG['people']}
UNITS={u['id']:u for u in ORG['units']}
MAX_BYTES=1024*1024
MAX_FILES=5
MAX_TOTAL=20*1024*1024
SIGNS={'application/pdf':b'%PDF-','image/png':b'\x89PNG\r\n\x1a\n','image/jpeg':b'\xff\xd8\xff'}
KEY=re.compile(r'R48-FRM-[a-f0-9]{32}\Z')
HEX=re.compile(r'[a-f0-9]{64}\Z')

def file_name(v):
    v=text(v,120)
    if any(ord(ch)<32 or ord(ch)==127 or ch in '/\\' or 0x202a<=ord(ch)<=0x202e or 0x2066<=ord(ch)<=0x2069 for ch in v):raise ValueError('Invalid filename')
    if v in ('.','..'):raise ValueError('Invalid filename')
    return v

def valid_meta(m,r):
    try:
        return (isinstance(m,dict) and set(m)=={'id','name','mime','size','sha256','author','subject','created'} and bool(KEY.fullmatch(m['id'])) and file_name(m['name'])==m['name'] and m['mime'] in SIGNS and type(m['size']) is int and 0<m['size']<=MAX_BYTES and bool(HEX.fullmatch(m['sha256'])) and m['author']==r['author'] and m['subject']==r['values']['subject'] and isinstance(m['created'],str))
    except (KeyError,TypeError,ValueError):return False

class Documents(Forms):
    def profile(self,a):
        x=self._scope(a);p=PEOPLE.get(x['person']);u=UNITS.get(x['unit'])
        if not p or not u:raise Forbidden()
        return {'person_id':p['id'],'name':p['name'],'assignment':a,'title':x['title'],'unit':u['name'],'read_only':not self.writable(a),'source':'ORGANIZATION_R5','pilot':True}
    @classmethod
    def valid(cls,r):
        if not super().valid(r):return False
        m=r.get('attachments_r48',[])
        return isinstance(m,list) and len(m)<=MAX_FILES and all(valid_meta(x,r) for x in m) and len({x['id'] for x in m})==len(m)
    @classmethod
    def project(cls,a,r):
        return super().project(a,r)|{'attachments':[{k:m[k] for k in ('id','name','mime','size','sha256','created')} for m in r.get('attachments_r48',[])],'can_attach':a==r['author'] and cls.writable(a) and r['status'] in ('draft','returned') and len(r.get('attachments_r48',[]))<MAX_FILES}
    def mutate(self,a,body):
        # R47 mutate validates final state using self.valid within its transaction.
        # Attached subjects cannot be changed: old metadata would no longer validate.
        return super().mutate(a,body)
    @staticmethod
    def unique_ref(rows,key):
        count=0
        for r in rows:
            if not isinstance(r,dict):continue
            ms=r.get('attachments_r48',[])
            if isinstance(ms,list):count+=sum(isinstance(m,dict) and m.get('id')==key for m in ms)
        return count==1
    def attach(self,a,body):
        self._scope(a)
        if not self.writable(a):raise Forbidden()
        if not isinstance(body,dict) or set(body)!={'form','etag','name','mime','data'}:raise ValueError('Invalid fields')
        id=text(body['form'],256);name=file_name(body['name']);mime=body['mime'];data=body['data']
        if not isinstance(mime,str) or mime not in SIGNS or not isinstance(data,str) or len(data)>((MAX_BYTES+2)//3)*4:raise ValueError('Invalid file')
        try:raw=base64.b64decode(data,validate=True)
        except (ValueError,binascii.Error):raise ValueError('Invalid base64') from None
        if not 0<len(raw)<=MAX_BYTES or not raw.startswith(SIGNS[mime]):raise ValueError('Invalid file signature/size')
        with self.store.connect() as c:
            c.execute('BEGIN IMMEDIATE');s,rows,_=self.load_forms(c);r=self.find(a,rows,id)
            if not isinstance(body['etag'],str) or not hmac.compare_digest(token(r),body['etag']):raise Conflict()
            if not self.project(a,r)['can_attach']:raise Forbidden()
            ms=r.setdefault('attachments_r48',[]);sha=hashlib.sha256(raw).hexdigest()
            if any(x['sha256']==sha for x in ms):raise Conflict()
            if c.execute("SELECT COALESCE(SUM(length(data)),0) FROM files WHERE key LIKE 'R48-FRM-%'").fetchone()[0]+len(raw)>MAX_TOTAL:raise ValueError('Pilot quota exceeded')
            key='R48-FRM-'+secrets.token_hex(16);stamp=now();m={'id':key,'name':name,'mime':mime,'size':len(raw),'sha256':sha,'author':a,'subject':r['values']['subject'],'created':stamp};ms.append(m)
            if not self.valid(r) or not self.unique_ref(rows,key):raise ValueError('Invalid attachment relation')
            c.execute('INSERT INTO files VALUES(?,?,?)',(key,mime,raw))
            event={'id':id,'k':'R48','action':'form.attach','actor':a,'time':stamp,'attachment':key};s.setdefault('audit',[]).insert(0,event);s.setdefault('r8',{}).setdefault('events',[]).insert(0,event)
            validate_store(MAIN,s);c.execute('UPDATE stores SET value=? WHERE key=?',(dump(s),MAIN));c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
            return {'id':key,'form':id,'etag':token(r),'size':len(raw)}
    def download(self,a,form,key):
        self._scope(a)
        if not KEY.fullmatch(key):raise NotFound()
        with self.store.connect() as c:
            c.execute('BEGIN');_,rows,_=self.load_forms(c);r=self.find(a,rows,form)
            m=next((m for m in r.get('attachments_r48',[]) if m['id']==key),None)
            if not m or not self.unique_ref(rows,key):raise NotFound()
            x=c.execute('SELECT mime,data FROM files WHERE key=?',(key,)).fetchone()
            if not x or x[0]!=m['mime'] or len(x[1])!=m['size'] or not x[1].startswith(SIGNS[m['mime']]) or not hmac.compare_digest(hashlib.sha256(x[1]).hexdigest(),m['sha256']):raise NotFound()
            return m['name'],x[1]
