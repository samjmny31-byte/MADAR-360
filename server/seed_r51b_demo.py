"""Opt-in synthetic source fixtures. Refuses to seed an existing database."""
from pathlib import Path
import argparse
from madar_local import Store,KEYS
from scoped_forms_r47 import now

def seed(store):
    rev,stores=store.bootstrap();s=stores[KEYS[3]]
    if s['records'] or s.get('r9') or s.get('r13'):raise ValueError('Expected empty synthetic database')
    stamp=now();s['records']['M001']=[{'id':'PLT-ADM-DEMO-001','r8':True,'r8Docs':True,'r51bPilot':True,'fields':{'name':'Synthetic student 001','phone':'000000001','program':'التمريض','grade':'80','capacity':'10','interview':''},'status':'مقبول','created':stamp},{'id':'PLT-ADM-DEMO-002','r8':True,'r8Docs':True,'r51bPilot':True,'fields':{'name':'Synthetic student 002','phone':'000000002','program':'الأمن السيبراني','grade':'80','capacity':'10','interview':''},'status':'مقبول','created':stamp}]
    base={'module':'M016','r51bPilot':True,'actor':'BYC-A-043','parent':'','created':stamp}
    s['r9']={'items':[base|{'id':'PLT-ITEM-DEMO-001','type':'item','title':'Synthetic item','fields':{'name':'Synthetic item','code':'PLT-ITEM-DEMO','unit':'unit'},'status':'مفتوح'},base|{'id':'PLT-PO-DEMO-001','type':'purchase','title':'Synthetic purchase','fields':{'item':'PLT-ITEM-DEMO-001','supplier':'Synthetic supplier','qty':'3','price':'2500.00'},'status':'معتمد تجريبيًا','reviewer':'BYC-A-042'},base|{'id':'PLT-REC-DEMO-001','type':'receipt','title':'Synthetic receipt','fields':{'purchase':'PLT-PO-DEMO-001','ref':'PLT-SUPPLY-001'},'status':'بانتظار المراجعة'}]}
    from scoped_tasks_r46 import ASSIGNMENTS
    center=ASSIGNMENTS['BYC-A-007']['unit'];asset='PLT-ASSET-DEMO-001'
    s['r9']['items'].append({'id':asset,'type':'asset','module':'M015','title':'Synthetic asset','fields':{'name':'Synthetic asset','code':'PLT-ASSET-DEMO','employee':ASSIGNMENTS['BYC-A-007']['person'],'location':'Synthetic location'},'actor':'BYC-A-007','parent':'','status':'مفتوح','created':stamp,'r51bPilot':True})
    s['r15Assets']={'profiles':{asset:{'asset':asset,'center':center,'responsible':'BYC-A-007','status':'ready','purchase':'2025-01-01','cost':12000000,'salvage':1200000,'life':36}},'custody':[],'orders':[],'plans':[],'audits':[],'reservations':[],'events':[]}
    store.rpc({'op':'store','key':KEYS[3],'value':s,'revision':rev})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--database',type=Path,required=True);a=p.parse_args()
    if a.database.exists():p.error('Refusing to seed existing database')
    seed(Store(a.database));print('Synthetic R51B source fixtures created. No production data.')
