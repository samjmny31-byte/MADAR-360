"""Local pilot runtime telemetry and safe diagnostics; no production claim."""
import argparse, datetime, http.client, json, os, sqlite3, ssl, threading, time
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from pilot_preflight_r56d import validate_pilot, safe_file
from protection_r54 import lease
from protection_r54b import check_data_directory

class RuntimeMetrics:
    def __init__(self):
        self.started=time.monotonic(); self.lock=threading.Lock(); self.pending=0; self.completed=0; self.wait_total=0.; self.wait_max=0.; self.work_total=0.; self.work_max=0.
    def begin(self):
        with self.lock:self.pending+=1
        return time.monotonic()
    def enter(self,start):
        now=time.monotonic()
        with self.lock:self.pending-=1
        return now
    def finish(self,start,entered):
        w=max(0,entered-start);d=max(0,time.monotonic()-entered)
        with self.lock:
            self.completed+=1;self.wait_total+=w;self.wait_max=max(self.wait_max,w);self.work_total+=d;self.work_max=max(self.work_max,d)
    def report(self,server):
        with server.metrics_lock:
            connections=dict(limit=server.worker_slots_limit,active=server.active_workers,peak=server.peak_workers,rejected=server.rejected_connections)
        with self.lock:
            n=self.completed;post=dict(waiting=self.pending,completed=n,mean_wait_ms=round(self.wait_total*1000/n,1) if n else None,max_wait_ms=round(self.wait_max*1000,1) if n else None,mean_service_ms=round(self.work_total*1000/n,1) if n else None,max_service_ms=round(self.work_max*1000,1) if n else None)
        return dict(release='R56J',client_contract='R56B',mode='isolated-pilot',production=False,lan=False,uptime_seconds=int(time.monotonic()-self.started),connections=connections,post=post,scope='process-lifetime')

def paths(root):
    root=Path(root);data=root/'data';tls=root/'tls'/'local-ca'
    if any(p.is_symlink() for p in (root,data,root/'tls',tls)):raise ValueError('Unsafe pilot path')
    return root,data,tls

def online(root,port=8780):
    root,data,tls=paths(root)
    if not 1<=port<=65535:raise ValueError('Invalid port')
    marker=json.loads(safe_file(root/'R55B_READY.json').read_text(encoding='utf-8'))
    if marker.get('version')!='R55B' or marker.get('data')!='synthetic':raise ValueError('Synthetic pilot marker required')
    ca=safe_file(tls/'ca.pem');cert=x509.load_pem_x509_certificate(ca.read_bytes())
    if cert.fingerprint(hashes.SHA256()).hex()!=marker.get('ca_sha256'):raise ValueError('CA fingerprint mismatch')
    ctx=ssl.create_default_context(cafile=str(ca));ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    # Direct loopback; no proxy, redirects, user credentials or certificate bypass.
    conn=http.client.HTTPSConnection('127.0.0.1',port,timeout=5,context=ctx)
    try:
        conn.request('GET','/api/v1/platform/health');res=conn.getresponse();raw=res.read(8193)
        if res.status!=200 or len(raw)>8192:raise ValueError('Health response invalid')
        d=json.loads(raw)
        if any(d.get(k)!=v for k,v in {'product':'BYC-MADAR-360','api_major':1,'release':'R56B','mode':'isolated-pilot','status':'reachable','production':False}.items()):raise ValueError('Platform contract mismatch')
        conn.close();conn.request('GET','/login');res=conn.getresponse();raw=res.read(131073)
        if res.status!=200 or len(raw)>131072 or 'text/html' not in res.getheader('Content-Type','') or b'name="password"' not in raw and b"name='password'" not in raw:raise ValueError('Login page unavailable')
        return {'tls':'PASS','platform_contract':'PASS','login_page_get':'PASS','port':port,'authentication':'NOT_TESTED','production':'BLOCKED'}
    finally:conn.close()

def offline(root):
    root,data,tls=paths(root)
    if not data.is_dir():raise ValueError('Existing pilot data required')
    check_data_directory(data)
    with lease(data):
        validate_pilot(root,data/'auth.sqlite3',data/'review.sqlite3',tls/'cert.pem',tls/'key.pem')
        leaf=x509.load_pem_x509_certificate((tls/'cert.pem').read_bytes());remaining=int((leaf.not_valid_after_utc-datetime.datetime.now(datetime.timezone.utc)).total_seconds())
        return {'database_preflight':'PASS','audit_chain':'PASS','tls_files':'PASS','certificate_remaining_days':remaining//86400,'external_audit_anchor':'NOT_TESTED','disk_encryption':'NOT_TESTED','production':'BLOCKED'}

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['online','offline']);p.add_argument('--root',type=Path,required=True);p.add_argument('--port',type=int,default=8780);a=p.parse_args()
    try:print(json.dumps(online(a.root,a.port) if a.mode=='online' else offline(a.root),indent=2));return 0
    except (ValueError,OSError,RuntimeError,ssl.SSLError,http.client.HTTPException,sqlite3.Error) as e:print('DIAGNOSTICS FAILED:',type(e).__name__,str(e));return 1

def page():
    return '''<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>مدار | مركز التشغيل المحلي</title><link rel="stylesheet" href="/accounts56f.css"><link rel="stylesheet" href="/runtime56j.css"><script defer src="/runtime56j.js"></script></head><body><main><header><div><small>مدار 360 · إدارة النظام · R56J</small><h1>مركز التشغيل المحلي</h1><p>حالة الخادم · الاتصال · أداء العمليات · جاهزية التشغيل</p></div><a href="/identity56i">مركز الهوية</a></header><div id="runtime"></div></main></body></html>'''.encode()
if __name__=='__main__':raise SystemExit(main())
