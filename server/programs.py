"""Authoritative assignment IDs, pilot curriculum only. No access grants."""
DEPTS={
 'BYC-A-031':'التمريض',
 'BYC-A-022':'الأمن السيبراني',
 'BYC-A-027':'الصيدلة',
 'BYC-A-029':'الرعاية التنفسية',
 'BYC-A-033':'القبالة والتوليد',
 'BYC-A-020':'هندسة الطاقة المتجددة',
 'BYC-A-021':'هندسة الميكاترونكس',
 'BYC-A-041':'هندسة المركبات الكهربائية والهجينة',
 'BYC-A-023':'تقنية المعلومات',
 'BYC-A-025':'الجرافيكس والملتيميديا',
 'BYC-A-035':'نظم المعلومات المحاسبية',
 'BYC-A-036':'إدارة الأعمال الدولية',
}

def extend_catalog(service):
    """Accept only the original two-section fixture or the known expanded model."""
    from scoped_academic_r53b_base import SECTIONS,COURSES,MAIN,validate_store,dump,fixture_meetings
    from contextlib import closing
    with closing(service.store.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        state,_,_=service._load(c)
        ac=state['r8']
        known=(ac['courses'],ac['sections'],state['records']['M003'])
        expected=(COURSES,SECTIONS,fixture_meetings())
        if known==expected:
            service._academic(c)
            return False
        if known!=tuple(x[:2] for x in expected):
            raise ValueError('Unexpected catalog; migration stopped')
        ac['courses'],ac['sections'],state['records']['M003']=expected
        validate_store(MAIN,state)
        c.execute('UPDATE stores SET value=? WHERE key=?',(dump(state),MAIN))
        c.execute('UPDATE meta SET revision=revision+1 WHERE id=1')
        service._academic(c)
        return True
