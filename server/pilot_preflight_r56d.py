"""Fail-closed isolated-pilot startup checks, no secrets in the output."""
import json, sqlite3, datetime, ipaddress
from contextlib import closing
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from protection_r54 import tls_context, audit_head

def safe_file(path):
    p=Path(path)
    if not p.is_file() or p.is_symlink(): raise ValueError('Missing or unsafe pilot file: '+p.name)
    return p

def db_check(path, tables, audit=False):
    p=safe_file(path)
    with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
        c.execute('PRAGMA query_only=ON'); c.execute('PRAGMA trusted_schema=OFF')
        actual={r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        if not set(tables)<=actual: raise ValueError('Required schema missing: '+p.name)
        if c.execute('PRAGMA quick_check').fetchall()!=[('ok',)] or c.execute('PRAGMA foreign_key_check').fetchone() is not None: raise ValueError('Database integrity failure: '+p.name)
        if audit: audit_head(c)

def validate_pilot(root,auth,database,cert,key):
    root=Path(root)
    if root.is_symlink() or (root/'data').is_symlink() or (root/'tls').is_symlink() or (root/'tls'/'local-ca').is_symlink(): raise ValueError('Unsafe pilot path')
    if cert is None or key is None: raise ValueError('TLS files required')
    expected=(root/'data'/'auth.sqlite3',root/'data'/'review.sqlite3',root/'tls'/'local-ca'/'cert.pem',root/'tls'/'local-ca'/'key.pem')
    given=tuple(Path(x) for x in (auth,database,cert,key))
    if any(p.resolve()!=q.resolve() for p,q in zip(given,expected)): raise ValueError('Use the initialized isolated pilot layout')
    marker=json.loads(safe_file(root/'R55B_READY.json').read_text(encoding='utf-8'))
    if marker.get('version')!='R55B' or marker.get('data')!='synthetic': raise ValueError('Synthetic pilot marker required')
    ca=x509.load_pem_x509_certificate(safe_file(root/'tls'/'local-ca'/'ca.pem').read_bytes())
    leaf=x509.load_pem_x509_certificate(safe_file(cert).read_bytes())
    if ca.fingerprint(hashes.SHA256()).hex()!=marker.get('ca_sha256'): raise ValueError('CA fingerprint mismatch')
    now=datetime.datetime.now(datetime.timezone.utc)
    for x in (ca,leaf):
        if not x.not_valid_before_utc<=now<=x.not_valid_after_utc: raise ValueError('Expired or not-yet-valid certificate')
    try:
        ca.verify_directly_issued_by(ca);leaf.verify_directly_issued_by(ca)
        if not ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca or leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:raise ValueError('Invalid certificate roles')
        if leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)!=[ipaddress.ip_address('127.0.0.1')]:raise ValueError('Invalid pilot SAN')
        tls_context(cert,safe_file(key))
    except Exception: raise ValueError('TLS certificate chain, SAN or key mismatch') from None
    db_check(auth,{'accounts','settings','events','assignment_bindings','portal_accounts'},audit=True)
    db_check(database,{'meta','stores','files'})
    return True
