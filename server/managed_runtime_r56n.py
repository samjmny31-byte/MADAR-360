"""Local synthetic pilot lifecycle. No network control, PID termination or production release."""
import argparse, json, os, re, sys, tempfile, threading, time, uuid
from pathlib import Path
from runtime_r56j import online, offline
from pilot_preflight_r56d import safe_file
from protection_r54b import check_data_directory

ROOT=Path(__file__).resolve().parent
FRESH=15

def unsafe(p):
    return p.is_symlink() or getattr(p,'is_junction',lambda:False)()

def control(root, create=False):
    root=Path(root).absolute(); data=root/'data'; d=data/'.r56k-runtime'
    for p in (root,data,root/'tls',root/'tls'/'local-ca',d):
        if unsafe(p):raise ValueError('Unsafe runtime path')
    marker=json.loads(safe_file(root/'R55B_READY.json').read_text(encoding='utf-8'))
    if marker.get('version')!='R55B' or marker.get('data')!='synthetic' or not data.is_dir():raise ValueError('Existing synthetic pilot required')
    check_data_directory(data)
    if create:d.mkdir(mode=0o700,exist_ok=True)
    if d.exists():
        if not d.is_dir():raise ValueError('Invalid runtime directory')
        if os.name!='nt' and (d.stat().st_uid!=os.getuid() or d.stat().st_mode&0o077):raise ValueError('Private runtime directory required')
    return d

def atomic(p,obj):
    if unsafe(p):raise ValueError('Unsafe runtime record')
    fd,name=tempfile.mkstemp(prefix='.write-',dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(obj,f);f.flush();os.fsync(f.fileno())
        # Windows readers can briefly hold a sharing lock; do not silently drop state.
        for i in range(6):
            try:os.replace(name,p);break
            except PermissionError:
                if i==5:raise
                time.sleep(.05)
    finally:
        if os.path.exists(name):os.unlink(name)

def read(p):
    if unsafe(p):raise ValueError('Unsafe runtime record')
    if not p.exists():return None
    if not p.is_file() or p.stat().st_size>4096:raise ValueError('Invalid runtime record')
    return json.loads(p.read_text(encoding='utf-8'))

def state(d):
    x=read(d/'state.json')
    if x is None:return None
    if not isinstance(x,dict) or x.get('release')!='R56K' or not re.fullmatch(r'[0-9a-f]{32}',str(x.get('run_id',''))) or x.get('phase') not in ('RUNNING','STOPPING','STOPPED','FAILED') or type(x.get('heartbeat')) not in (int,float) or type(x.get('port')) is not int or not 1<=x['port']<=65535:raise ValueError('Invalid runtime state')
    return x

def fresh(x):return x is not None and -2<=time.time()-x['heartbeat']<=FRESH

def request_stop(root):
    d=control(root);x=state(d)
    if not fresh(x) or x['phase'] not in ('RUNNING','STOPPING'):raise RuntimeError('No fresh managed runtime; no process terminated')
    atomic(d/('stop-'+x['run_id']+'.json'),{'run_id':x['run_id']})
    return x['run_id']

def status(root,port=None):
    d=control(root);x=state(d);p=port if port is not None else x['port'] if x else 8780
    try:probe=online(root,p);reachable=True
    except Exception:probe={'tls':'NOT_VERIFIED','platform_contract':'NOT_VERIFIED','login_page_get':'NOT_VERIFIED'};reachable=False
    phase=x['phase'] if x else 'NO_RECORD'
    if phase in ('RUNNING','STOPPING') and not fresh(x):phase='STALE'
    if phase=='RUNNING' and not reachable:phase='UNCONFIRMED'
    return {'release':'R56K','record_phase':phase,'heartbeat_fresh':fresh(x),'https_reachable':reachable,'port':p,'probe':probe,'production':'BLOCKED','ownership':'Runtime record is local evidence; HTTPS alone does not identify a process'}

def serve(srv,root):
    """Called only inside inherited exclusive data lease, after preflight and bind."""
    try:d=control(root,True)
    except BaseException:srv.server_close();raise
    rid=uuid.uuid4().hex;stop=d/('stop-'+rid+'.json');done=threading.Event();failure=[]
    info={'release':'R56K','run_id':rid,'port':srv.server_port,'phase':'RUNNING','heartbeat':time.time()}
    def update(phase):
        info.update(phase=phase,heartbeat=time.time());atomic(d/'state.json',info.copy())
        srv.managed_phase=phase
    try:update('RUNNING')
    except BaseException:srv.server_close();raise
    def watch():
        while not done.wait(.5):
            try:
                req=read(stop)
                if req=={'run_id':rid}:
                    update('STOPPING');srv.shutdown();return
                update('RUNNING')
            except Exception as e:
                failure.append(type(e).__name__);srv.managed_phase='FAILED';srv.shutdown();return
    worker=threading.Thread(target=watch,daemon=True,name='madar-runtime-control');worker.start()
    try:srv.serve_forever(poll_interval=.25)
    except KeyboardInterrupt:pass
    except BaseException:failure.append('ServeFailure');raise
    finally:
        done.set();worker.join(timeout=3)
        try:
            update('STOPPING');srv.server_close()
        except BaseException:
            failure.append('CloseFailure');srv.server_close();raise
        finally:
            update('FAILED' if failure else 'STOPPED')
            if stop.exists() and not unsafe(stop):stop.unlink()
    if failure:raise RuntimeError('Managed runtime failed: '+failure[0])

def start(root,port,developer,layout_admins=(),account_admins=(),delegations=None,supervision=None):
    control(root);root=Path(root).absolute();data=root/'data';tls=root/'tls'/'local-ca'
    if not 1<=port<=65535:raise ValueError('Invalid port')
    if any(not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}',n) for n in [*layout_admins,*account_admins,*([developer] if developer else [])]):raise ValueError('Invalid developer account')
    import secure_scoped_r56n as server
    sys.argv=[str(ROOT/'secure_scoped_r56n.py'),'--auth',str(data/'auth.sqlite3'),'--database',str(data/'review.sqlite3'),'--port',str(port),'--pilot-grants',str(ROOT/'PILOT_GRANTS_R53B_DEMO.json'),'--connected-grants',str(ROOT/'CONNECTED_GRANTS_R53C_DEMO.json'),'--attendance-grants',str(ROOT/'ATTENDANCE_GRANTS_R55_DEMO.json'),'--grade-grants',str(ROOT/'GRADE_GRANTS_R55B_DEMO.json'),'--cert',str(tls/'cert.pem'),'--tls-key',str(tls/'key.pem'),'--no-browser']
    for name in dict.fromkeys([*layout_admins,*([developer] if developer else [])]):sys.argv+=['--layout-admin',name]
    for name in dict.fromkeys([*account_admins,*([developer] if developer else [])]):sys.argv+=['--account-admin',name]
    if delegations:sys.argv+=['--pilot-delegations',str(safe_file(delegations).resolve())]
    if supervision:sys.argv+=['--supervision-grants',str(safe_file(supervision).resolve())]
    server.main()

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','stop','status','preflight']);p.add_argument('--root',type=Path,required=True);p.add_argument('--port',type=int);p.add_argument('--developer');p.add_argument('--layout-admin',action='append',default=[]);p.add_argument('--account-admin',action='append',default=[]);p.add_argument('--pilot-delegations',type=Path);p.add_argument('--supervision-grants',type=Path);a=p.parse_args()
    try:
        if a.action=='start':start(a.root,a.port if a.port is not None else 8780,a.developer,a.layout_admin,a.account_admin,a.pilot_delegations,a.supervision_grants)
        elif a.action=='stop':request_stop(a.root);print('STOP REQUESTED. Check status; no process was forcibly terminated.')
        else:print(json.dumps(status(a.root,a.port) if a.action=='status' else offline(a.root),indent=2))
        return 0
    except Exception as e:print('R56K FAILED:',type(e).__name__,str(e),file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
