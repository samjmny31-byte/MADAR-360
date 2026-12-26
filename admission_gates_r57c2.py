"""Proposed precondition evaluator for existing R8/R52 admission commands.
Pure, read-only. Not an authorization mechanism or persistence adapter.
Only trusted server code may construct scope, policy and reviewed evidence.
"""
from datetime import datetime, timezone

class GateError(ValueError):
    pass

KINDS = ('documents', 'interview', 'exam')

def _need(condition, message='INVALID_GATE_INPUT'):
    if not condition:
        raise GateError(message)

def _id(x):
    return type(x) is str and bool(x.strip()) and x == x.strip() and len(x) <= 200

def _instant(x):
    _need(type(x) is str)
    try:
        t = datetime.fromisoformat(x.replace('Z', '+00:00'))
        _need(t.utcoffset() is not None)
        return t.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise GateError('INVALID_TIMESTAMP') from None

def evaluate(workspace, *, application_id, authorized_ids, policy, evidence, now):
    """Caller supplies fresh server-authorized IDs and authenticated evidence.
    Policy describes one program and explicitly declares required checks.
    Result is a gate recommendation, NOT an admission or document approval.
    Run inside existing mutation transaction, recheck grants/versions there.
    """
    _need(_id(application_id))
    _need(isinstance(authorized_ids, (set, frozenset, list, tuple)) and all(_id(x) for x in authorized_ids))
    _need(application_id in authorized_ids, 'NOT_AVAILABLE')
    _need(isinstance(workspace, dict) and isinstance(workspace.get('records'), dict))
    rows = workspace['records'].get('M001')
    _need(isinstance(rows, list))
    matches = [r for r in rows if isinstance(r, dict) and r.get('id') == application_id]
    _need(len(matches) == 1 and matches[0].get('r8') is True, 'NOT_AVAILABLE')
    row = matches[0]
    _need(isinstance(row.get('fields'), dict))
    program = row['fields'].get('program')
    _need(_id(program))
    _need(isinstance(policy, dict) and _id(policy.get('version')) and policy.get('program') == program and policy.get('approved') is True, 'POLICY_UNAVAILABLE')
    required = policy.get('required')
    _need(isinstance(required, dict) and set(required) == set(KINDS) and all(type(v) is bool for v in required.values()) and required['documents'], 'POLICY_UNAVAILABLE')
    threshold = policy.get('exam_min')
    if required['exam']:
        _need(type(threshold) is int and 0 <= threshold <= 100, 'POLICY_UNAVAILABLE')
    current = _instant(now)
    _need(isinstance(evidence, list))
    by_kind = {}
    # The adapter must return only the latest authoritative evidence for each
    # kind. Foreign rows are ignored; duplicate current entries fail closed.
    for e in evidence:
        if not isinstance(e, dict) or e.get('application_id') != application_id:
            continue
        k = e.get('kind')
        _need(type(k) is str and k in KINDS and k not in by_kind, 'INVALID_EVIDENCE_SET')
        by_kind[k] = e
    checks = {}
    for k in KINDS:
        if not required[k]:
            checks[k] = 'NOT_REQUIRED'
            continue
        e = by_kind.get(k)
        if e is None:
            checks[k] = 'MISSING'
            continue
        if e.get('policy_version') != policy['version'] or e.get('program') != program:
            checks[k] = 'STALE'
            continue
        if e.get('state') != 'approved':
            checks[k] = 'NOT_APPROVED'
            continue
        _need(all(_id(e.get(f)) for f in ('reference','submitted_by_person','reviewed_by_person')), 'INVALID_EVIDENCE')
        if e['submitted_by_person'] == e['reviewed_by_person']:
            checks[k] = 'SELF_APPROVAL'
            continue
        submitted, reviewed = _instant(e.get('submitted_at')), _instant(e.get('reviewed_at'))
        if not submitted <= reviewed <= current:
            checks[k] = 'INVALID_CHRONOLOGY'
            continue
        # Require a trusted adapter to confirm current artifact/record version,
        # active reviewer authority and non-revoked review, not client flags.
        if e.get('current_verified') is not True:
            checks[k] = 'UNVERIFIED'
            continue
        if k == 'exam':
            score = e.get('score')
            _need(type(score) is int and 0 <= score <= 100, 'INVALID_EXAM_SCORE')
            checks[k] = 'PASS' if score >= threshold else 'NOT_PASSED'
        elif k == 'interview':
            checks[k] = 'PASS' if e.get('outcome') == 'pass' else 'NOT_PASSED'
        else:
            checks[k] = 'PASS' if e.get('outcome') == 'complete' else 'INCOMPLETE'
    ready = all(s in ('PASS','NOT_REQUIRED') for s in checks.values())
    # Preserve canonical R8 state machine and do not replace its other gates.
    status = row.get('status')
    return {'checks': checks,
            'docs_precondition': status == 'بدأ التسجيل' and checks['documents'] == 'PASS',
            'admit_precondition': status == 'ملف مكتمل' and row.get('r8Docs') is True and ready,
            'register_precondition': status == 'مقبول' and row.get('r8Docs') is True and ready}
