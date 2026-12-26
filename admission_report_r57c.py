"""M001-F013: read-only aggregate projection; R8 canonical admission shape.
No authentication, database or route. Caller MUST authenticate, authorize and
supply exact current record IDs and trusted program catalog on the server.
Never expose this helper directly as an HTTP endpoint.
"""
from collections import Counter
from datetime import date, datetime, timezone

STATES = ('بدأ التسجيل', 'ملف مكتمل', 'مقبول', 'مسجل تجريبيًا')
UNKNOWN = 'غير مصنف'

class ReportError(ValueError):
    pass

def _strings(values):
    if not isinstance(values, (list, tuple, set, frozenset)) or any(type(v) is not str or not v.strip() for v in values):
        raise ReportError('Invalid server scope or catalog')
    return frozenset(values)

def _day(value):
    if value is None:
        return None
    if type(value) is not str:
        raise ReportError('Invalid date filter')
    try:
        d = date.fromisoformat(value)
        if d.isoformat() != value:
            raise ValueError()
        return d
    except ValueError:
        raise ReportError('Invalid date filter') from None

def _created_day(value):
    try:
        if type(value) is not str:
            raise ValueError()
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).date()
    except (ValueError, OverflowError):
        raise ReportError('Invalid scoped record timestamp') from None

def build_report(workspace, *, authorized_ids, program_catalog, program=None, status=None, start=None, end=None):
    """Read M001 R8 rows, intersect exact IDs, return aggregate only.
    Filters are inclusive UTC creation dates. Unknown states are counted, not
    disclosed as arbitrary text. No names, phones, IDs or grades in output.
    All validation of the visible record happens after scope intersection.
    The caller must separately establish report permission, fresh scope and
    a consistent read transaction; no implicit admin/all-scope fallback.
    """
    allowed = _strings(authorized_ids)
    catalog = _strings(program_catalog)
    if program is not None and (type(program) is not str or program not in catalog):
        raise ReportError('Invalid program filter')
    if status is not None and (type(status) is not str or status not in (*STATES, UNKNOWN)):
        raise ReportError('Invalid status filter')
    lo, hi = _day(start), _day(end)
    if lo is not None and hi is not None and lo > hi:
        raise ReportError('Invalid date range')
    if not isinstance(workspace, dict) or not isinstance(workspace.get('records'), dict):
        raise ReportError('Invalid workspace')
    rows = workspace['records'].get('M001', [])
    if not isinstance(rows, list):
        raise ReportError('Invalid admission store')
    seen = set()
    by_status = Counter()
    by_program = Counter()
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = row.get('id')
        if type(key) is not str or key not in allowed:
            continue
        # R9 inquiries and unrelated records are intentionally not counted.
        if row.get('r8') is not True:
            continue
        if key in seen:
            raise ReportError('Duplicate scoped admission reference')
        seen.add(key)
        fields = row.get('fields')
        if not isinstance(fields, dict):
            raise ReportError('Invalid scoped admission record')
        p = fields.get('program')
        if type(p) is not str or p not in catalog:
            raise ReportError('Unknown scoped program')
        raw_status = row.get('status')
        state = raw_status if type(raw_status) is str and raw_status in STATES else UNKNOWN
        created = _created_day(row.get('created'))
        if (program is not None and p != program) or (status is not None and state != status):
            continue
        if (lo is not None and created < lo) or (hi is not None and created > hi):
            continue
        total += 1
        by_status[state] += 1
        by_program[p] += 1
    return {'total': total, 'by_status': {s: by_status[s] for s in (*STATES, UNKNOWN)},
            'by_program': [{'program': p, 'count': by_program[p]} for p in sorted(by_program)],
            'date_basis': 'created_utc'}
