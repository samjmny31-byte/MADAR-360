"""Opt-in synthetic evidence; refuses to overwrite existing databases."""
from seed_r51b_demo import seed as base_seed,Store,KEYS,Path,argparse

def seed(store):
    base_seed(store);rev,stores=store.bootstrap();s=stores[KEYS[3]];rows=s['r9']['items'];p=next(x for x in rows if x['type']=='purchase');p['fields']['r51cInvoice']={'id':'PLT-INV-DEMO-001','amount':750000,'supplier':p['fields']['supplier']}
    item=rows[0];rec=rows[2]
    rows.extend([item|{'id':'PLT-ITEM-ASSET-001','title':'Synthetic equipment','fields':{'name':'Synthetic equipment','code':'PLT-ITEM-ASSET','unit':'unit'}},p|{'id':'PLT-PO-ASSET-001','title':'Synthetic equipment purchase','fields':{'item':'PLT-ITEM-ASSET-001','supplier':'Synthetic equipment supplier','qty':'1','price':'120000.00','r51cInvoice':{'id':'PLT-INV-ASSET-001','amount':12000000,'supplier':'Synthetic equipment supplier'}}},rec|{'id':'PLT-REC-ASSET-001','title':'Synthetic equipment receipt','fields':{'purchase':'PLT-PO-ASSET-001','ref':'PLT-SUPPLY-ASSET-001'}}])
    s['r15Assets']['profiles']['PLT-ASSET-DEMO-001'].update(r51cReceipt='PLT-REC-ASSET-001',r51cCategory='other_equipment')
    store.rpc({'op':'store','key':KEYS[3],'value':s,'revision':rev})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--database',type=Path,required=True);a=p.parse_args()
    if a.database.exists():p.error('Refusing to seed existing database')
    seed(Store(a.database));print('Synthetic R51C fixtures created. No production data.')
