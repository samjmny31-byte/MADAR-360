"""Offline account maintenance for the initialized synthetic pilot only.
Requires stopped server; never prints passwords or grants permissions beyond existing binding.
"""
import argparse,getpass,os,secrets,hmac
from pathlib import Path
from protection_r54 import lease
from protection_r54b import check_data_directory
from pilot_preflight_r56d import validate_pilot
from secure_scoped_r56d import PortalAuth
from secure_review_r45_next import digest
from scoped_tasks_r46 import ASSIGNMENTS
DEMO={'dean-demo','control-demo','department-demo','lecturer-demo','student-demo','guardian-demo','audit-demo'}
def valid_password(p):
 if not isinstance(p,str) or not 14<=len(p)<=256 or len(p.encode())>1024:raise ValueError('Password must contain 14-256 characters')
def maintain(root,op,target,password):
 root=Path(root);data=root/'data';tls=root/'tls/local-ca';authpath=data/'auth.sqlite3';valid_password(password)
 if not data.is_dir() or data.is_symlink():raise ValueError('Initialized pilot required')
 check_data_directory(data)
 with lease(data):
  validate_pilot(root,authpath,data/'review.sqlite3',tls/'cert.pem',tls/'key.pem')
  auth=PortalAuth(authpath)
  if op=='create-assignment':
   if target not in ASSIGNMENTS:raise ValueError('Unknown assignment')
   name='pilot-'+target.lower()
   with auth.connect() as c:
    if c.execute('SELECT 1 FROM portal_accounts WHERE name=?',(name,)).fetchone() or c.execute('SELECT 1 FROM accounts WHERE name=?',(name,)).fetchone() or c.execute('SELECT 1 FROM assignment_bindings WHERE assignment=?',(target,)).fetchone():raise ValueError('Account or assignment already exists; no changes made')
   auth.create_bound(name,password,target);return name
  if op!='rotate-demo':raise ValueError('Unknown operation')
  if target not in DEMO and not (target.startswith('pilot-') and auth.binding(target) in ASSIGNMENTS and target=='pilot-'+auth.binding(target).lower()):raise ValueError('Only designated synthetic accounts can be rotated')
  if not auth.role(target):raise ValueError('Active account required')
  with auth.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   table='portal_accounts' if auth.role(target) in ('student','guardian','lecturer') else 'accounts'
   row=c.execute(f'SELECT salt,verifier FROM {table} WHERE name=? AND active=1',(target,)).fetchone()
   if not row or hmac.compare_digest(digest(row[0],password),row[1]):raise ValueError('New password must differ')
   salt=secrets.token_bytes(16);c.execute(f'UPDATE {table} SET salt=?,verifier=? WHERE name=? AND active=1',(salt,digest(salt,password),target));auth.event(c,'local-pilot-maintenance','account.rotate','ok',target)
  return target

def main():
 p=argparse.ArgumentParser();p.add_argument('operation',choices=['rotate-demo','create-assignment']);p.add_argument('target');p.add_argument('--root',type=Path,default=Path(os.environ.get('LOCALAPPDATA','.' ))/'BYC_MADAR_R55B_PILOT');a=p.parse_args()
 password=getpass.getpass('New password (14+ characters): ')
 if password!=getpass.getpass('Confirm: '):p.error('Passwords do not match')
 try:name=maintain(a.root,a.operation,a.target,password)
 except (ValueError,OSError,RuntimeError) as exc:p.error(str(exc))
 print('PILOT ACCOUNT UPDATED:',name)
 print('Production blocked. No password printed.')
if __name__=='__main__':main()
