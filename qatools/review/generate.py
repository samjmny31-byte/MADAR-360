"""Build a local offline worksheet, containing no student or staff names."""
import json, sqlite3, hashlib, sys
from pathlib import Path
from contextlib import closing

def build(path, target, roster=None, inventory=None):
    staged=[]
    if bool(roster)!=bool(inventory):raise ValueError("Supply both workbooks")
    data=[]
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        for table in ['students','roles','courses']:
            for n,raw,active in db.execute(f'SELECT id,payload,active FROM {table} ORDER BY id'):
                if active!=0: raise ValueError('Not staging')
                r=json.loads(raw)
                if table=='students':
                    staged.append(('students-'+str(n),r))
                    desc=f'{r[0]} · صف {r[1]}'
                    extra=r[3]
                    reason=r[6]
                elif table=='roles':
                    desc=r[0]
                    extra=r[1]
                    reason=r[5]
                    if desc in ('BYC-A-005','BYC-A-045'):
                        reason+=' · تحقق من الفصل بين معدّ الكشف ومنشئ القيد'
                else:
                    desc=f'{r[0]} · {r[2]} / {r[3]}'
                    extra=f'{r[4]} {r[5]}'
                    reason=r[8]
                    if r[2:4]==[2,1] and 'التنفسية' in r[0]:
                        reason+=' · مجموع الساعات ٢١ مقابل ٢٠ في المرجع'
                data.append([table+'-'+str(n),table,desc,extra,reason])
    body=json.dumps(data,ensure_ascii=False,separators=(',',':'))
    stamp=hashlib.sha256(body.encode()).hexdigest()
    audit={}
    if roster:
        from reconcile import reconcile
        audit=reconcile(staged,roster,inventory)
    page=Path(__file__).with_name('template.html').read_text(encoding='utf8')
    with Path(target).open('x',encoding='utf8') as out:
        out.write(page.replace('@@STAMP@@',stamp).replace('@@AUDIT@@',json.dumps(audit)).replace('@@DATA@@',body.replace('<',r'\u003c')))
if __name__=='__main__':build(*sys.argv[1:])
