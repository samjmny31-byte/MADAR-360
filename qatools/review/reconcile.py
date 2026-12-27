"""Optional offline reconciliation. Uses openpyxl locally. Never writes to workbooks."""
from collections import Counter, defaultdict
import re

def key(x):
    return re.sub(r'[\sـً-ْ]', '', str(x or '').translate(str.maketrans('آإأ','ااا')))

ALIASES = {key(k):key(v) for k,v in [
    ('تمريض','التمريض'), ('امن سيبراني','الأمن السيبراني'),('صيدلة','الصيدلة'),
    ('رعاية تنفسية','الرعاية التنفسية'), ('قبالة وتوليد','القبالة والتوليد'),
    ('طاقة متجددة','هندسة الطاقة المتجددة'),('ميكاترونكس','هندسة الميكاترونكس'),
    ('هندسةالمركباتالكهرباييةوالهجينة','هندسة المركبات الكهربائية والهجينة'),
    ('تقنية معلومات','تقنية المعلومات'),('جرافكس وملتيميديا','الجرافيكس والملتيميديا'),
    ('نظم معلومات محاسبية','نظم المعلومات المحاسبية'),('ادارة اعمال دولية','إدارة الأعمال الدولية')]}
def program(x):
    return ALIASES.get(key(x),key(x))

def classify(student, entries, duplicate_number, ids, repeated_name):
    level,_,_,major,status=student[:5]
    flags=[]
    if duplicate_number:flags.append('coord')
    if repeated_name:flags.append('name')
    if student[5] and not re.fullmatch('20[0-9]{7}',str(student[5])):flags.append('source')
    if not entries:return 'absent',flags
    matches=[e for e in entries if e['program']==program(major)]
    if not matches:return 'major',flags
    track='بكالوريوس تكميلي' if level=='المستوى التكميلي' else 'بكالوريوس عام'
    aligned=[e for e in matches if e['track']==track]
    if not aligned:
        return 'track',flags
    if len(aligned)!=1 or ids[aligned[0]['number']]!=1:
        return 'duplicate',flags
    candidate=aligned[0]
    if student[5] and str(student[5])!=candidate['number'] and 'source' not in flags:
        flags.append('source')
    if status=='مسجل مؤكد' and candidate['state'] in (
        'منقطع','منسحب','موقف القيد','وقف حجز','موقف قيد','حجز مقعد','منقطعة','وقف قيد'):
        flags.append('state')
    allowed={'المستوى التكميلي':{'4','رابع','الرابع'},'المستوى الأول':{'أول','1','الأول','مستجد'}}
    if candidate['level'] and candidate['level'] not in allowed[level]:
        flags.append('level')
    return ('multi' if len(entries)>1 else 'single'),flags

def reconcile(staged, roster_file, inventory_file):
    import openpyxl
    roster=openpyxl.load_workbook(roster_file,read_only=True,data_only=True)
    inv=openpyxl.load_workbook(inventory_file,read_only=True,data_only=True)
    try:
        labels={r[0]:r for r in inv.worksheets[0].iter_rows(min_row=3,values_only=True) if r[0]}
        records=defaultdict(list)
        ids=Counter()
        for w in inv.worksheets[1:]:
            for r in w.iter_rows(min_row=7,values_only=True):
                if not r[0] or not re.fullmatch('20[0-9]{7}',str(r[1])):continue
                ids[str(r[1])]+=1
                tag=labels[w.title]
                records[key(r[0])].append(dict(number=str(r[1]),track=tag[1],
                    program=program(tag[2]),level=str(r[3] or '').strip(),state=str(r[4] or '').strip()))
        source={}
        for level in ['المستوى الأول','المستوى التكميلي']:
            w=roster[level]
            if 'التنسيق' not in str(w.cell(4,63).value):raise ValueError('Unexpected workbook format')
            for row,r in enumerate(w.iter_rows(min_row=5,values_only=True),5):
                if r[1]:source[level,row]=r
        if len(source)!=len(staged):raise ValueError('Roster size mismatch')
        counts=Counter(str(r[62]).strip() for r in source.values() if r[62])
        names=Counter(key(r[1]) for r in source.values())
        result={}
        for rid,s in staged:
            r=source.pop((s[0],s[1]))
            if (r[1],program(r[2]),r[4],r[0])!=(s[2],program(s[3]),s[4],s[5]):
                raise ValueError('Roster no longer corresponds to staging')
            group,flags=classify(s,records[key(s[2])],counts[str(r[62]).strip()]>1,ids,names[key(s[2])]>1)
            result[rid]=[group,flags]
        return result
    finally:
        roster.close()
        inv.close()
