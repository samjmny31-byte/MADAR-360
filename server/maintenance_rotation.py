"""One-time offline rotation for the hosted synthetic review service only."""
import os, json, hashlib, re, hmac
from contextlib import closing

EXPECTED = 'ff3a6d9f349b68b10accde416e359de5822381fe3e9e3dbcb8df117412bcf300'

def apply(auth, state):
    raw = os.environ.pop('MADAR_REVIEW_ROTATION', '')
    if not raw:
        return
    if not hmac.compare_digest(hashlib.sha256(raw.encode()).hexdigest(), EXPECTED):
        print('Rotation skipped invalid request',flush=True)
        return
    job = json.loads(raw)
    staff = {'byc'+str(i) for i in range(1,52)}
    pilots = {r+'-demo' for r in ('department','audit','control','dean')}
    portals = {r+'-demo' for r in ('student','lecturer','guardian')}
    with closing(auth.connect()) as db, db:
        db.execute('begin immediate')
        def names(sql):
            return {row[0] for row in db.execute(sql)}
        a = names('select uid from staff_login')
        b = names('select name from accounts where active=1')
        c = names('select name from portal_accounts where active=1')
        counts = dict(db.execute('select phase,count(*) from campus_login group by phase'))
        print('Rotation inventory',len(a),len(b),len(c),counts, 'version',state.version,flush=True)
        if (a!=staff or b!=pilots|{'madar-admin'} or c!=portals or
            counts.get('active') or counts.get('invite') or
            names("select name from assignment_bindings where assignment='BYC-A-037'")!={'madar-admin'}):
            print('Rotation skipped inventory',flush=True)
            return
        if state.version!=job['version']:
            print('Rotation skipped different snapshot',flush=True)
            return
        proofs = job['proofs']
        if (set(proofs)!=staff|pilots|portals or len(set(proofs.values()))!=len(proofs)
            or not all(re.fullmatch('[0-9a-f]{96}',v) for v in proofs.values())):
            raise ValueError('Invalid rotation set')
        for uid,hexproof in proofs.items():
            proof=bytes.fromhex(hexproof)
            if uid in staff:
                cur=db.execute('update staff_login set proof=?,temporary=1 where uid=? and proof!=?',(proof,uid,proof))
                actual=db.execute('select proof from staff_login where uid=? and temporary=1',(uid,)).fetchone()[0]
            else:
                table='accounts' if uid in pilots else 'portal_accounts'
                cur=db.execute(f'update {table} set salt=?,verifier=? where name=? and active=1 and verifier!=?',(proof[:16],proof[16:],uid,proof[16:]))
                actual=b''.join(db.execute(f'select salt,verifier from {table} where name=? and active=1',(uid,)).fetchone())
            if cur.rowcount!=1 or not hmac.compare_digest(actual,proof):
                raise RuntimeError('Rotation validation failed')
        db.execute('update account_admin_r56f set revision=revision+1 where id=1')
        auth.event(db,'local-pilot-maintenance','account.rotate','ok','Review staff and seven pilot credentials')
    if not auth.verify()[0]:
        raise RuntimeError('Invalid audit chain')
    state.save()
    print('Rotation verified staff=51 pilot=7 snapshot',state.version,flush=True)
