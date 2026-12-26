"""Create synthetic R53B data only in a new, explicitly selected database."""
from pathlib import Path
import argparse
from scoped_portal_r53b import Campus
from seed_r52_demo import seed
from scoped_finance_r51c import MAKER,REVIEWER
from scoped_academic_r53b_base import STUDENTS,ENROLL

def seed_demo(database):
    database=Path(database)
    if database.exists():raise FileExistsError('Refusing to overwrite existing database')
    f=Campus(database);seed(f.store)
    period=f.finance_action(MAKER,{'action':'period','name':'PLT-2025','start':'2025-01-01','end':'2025-12-31'})['periods'][0]['id']
    for n,a in [(1,'BYC-A-031'),(2,'BYC-A-022')]:
        subject=f'PLT-ST-DEMO-00{n}'
        j=f.finance_action(MAKER,{'action':'registerLinked','source':f'PLT-ADM-DEMO-00{n}','period':period,'date':'2025-01-01','reference':f'PLT-REG-00{n}','discount':65,'payment':3500000})['journals'][-1]
        f.finance_action(REVIEWER,{'action':'linkedApprove','id':j['id'],'etag':j['etag'],'reason':'Synthetic approval'})
        f.academic_action(STUDENTS,{'action':'placement','student':subject,'revision':f.store.bootstrap()[0]})
        f.academic_action(ENROLL,{'action':'enroll','student':subject,'section':f'PLT-SEC-{n}','revision':f.store.bootstrap()[0]})
        f.learning_action(a,{'action':'activity','section':f'PLT-SEC-{n}','type':'assignment','title':'واجب تجريبي — مهارات التعلم','body':'اكتب ملخصًا قصيرًا عن أهدافك التعليمية. هذا نشاط اصطناعي لا يمثل مقررًا رسميًا.','revision':f.store.bootstrap()[0]})
    return f
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--database',type=Path,required=True);a=p.parse_args();seed_demo(a.database);print('Synthetic R53B fixture created; no credentials generated.')
