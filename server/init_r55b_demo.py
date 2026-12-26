"""Initialize only an empty isolated pilot directory; never overwrite an existing database."""
import argparse, getpass, os, json
from pathlib import Path
from secure_scoped_r55b import PortalAuth, Academic
from protection_r54 import tls_create, audit_guard, lease, private_write
from protection_r54b import check_data_directory
from seed_r53b_demo import seed_demo
ROOT=Path(__file__).parent

def initialize(root, passwords):
    root=Path(root)
    if root.is_symlink():raise ValueError('Symlink root refused')
    data=root/'data';tls=root/'tls'/'local-ca'
    if (root/'R55B_READY.json').exists() or tls.exists():raise FileExistsError('Existing pilot refused')
    data=check_data_directory(data)
    if any(data.iterdir()):raise FileExistsError('Data directory is not empty')
    if set(passwords)!={'lecturer-demo','department-demo','student-demo','guardian-demo','audit-demo','control-demo','dean-demo'} or any(not isinstance(p,str) or not 14<=len(p)<=256 or len(p.encode())>1024 for p in passwords.values()) or len(set(passwords.values()))!=len(passwords):raise ValueError('Seven distinct passwords of 14-256 characters are required')
    with lease(data):
        seed_demo(data/'review.sqlite3');a=PortalAuth(data/'auth.sqlite3');audit_guard(a)
        a.create_connected('lecturer-demo',passwords['lecturer-demo'],'PLT-LEC-DEMO-001');a.create_bound('department-demo',passwords['department-demo'],'BYC-A-031');a.create_portal('student-demo',passwords['student-demo'],'PLT-ST-DEMO-001');a.create_connected('guardian-demo',passwords['guardian-demo'],'PLT-GU-DEMO-001');a.create('audit-demo',passwords['audit-demo'],'auditor')
        a.create_bound('control-demo',passwords['control-demo'],'BYC-A-018');a.create_bound('dean-demo',passwords['dean-demo'],'BYC-A-010')
        ca=tls_create(tls);assert a.verify()[0]
        private_write(root/'R55B_READY.json',json.dumps({'version':'R55B','data':'synthetic','ca_sha256':ca}).encode())
    return ca

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    if os.name!='nt':os.umask(0o077)
    if not a.root.is_dir():p.error('Prepare a new private pilot directory first')
    passwords={}
    for name in ('lecturer-demo','department-demo','student-demo','guardian-demo','audit-demo','control-demo','dean-demo'):
        pw=getpass.getpass(f'{name} password (14+ characters): ')
        if pw!=getpass.getpass('Confirm: '):p.error('Passwords do not match')
        passwords[name]=pw
    print('CA SHA256:',initialize(a.root,passwords));print('Pilot ready. Verify CA fingerprint and configure local certificate trust before opening browser.')
if __name__=='__main__':main()
