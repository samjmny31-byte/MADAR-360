"""Opt-in synthetic fixture. Existing database never overwritten."""
from seed_r51c_demo import seed as base_seed,Store,KEYS,Path,argparse
from scoped_academic_r52 import TERM,COURSES,SECTIONS,R8,R11,R20,fixture_meetings,copy

def seed(store):
    base_seed(store);rev,stores=store.bootstrap();s=stores[KEYS[3]]
    s['r8']=copy.deepcopy(R8)|{'courses':copy.deepcopy(COURSES),'sections':copy.deepcopy(SECTIONS)}
    s['r11']=copy.deepcopy(R11)|{'terms':[copy.deepcopy(TERM)]};s['r20Control']=copy.deepcopy(R20);s['records']['M003']=fixture_meetings()
    store.rpc({'op':'store','key':KEYS[3],'value':s,'revision':rev})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--database',type=Path,required=True);a=p.parse_args()
    if a.database.exists():p.error('Refusing to seed existing database')
    seed(Store(a.database));print('Synthetic R52 fixtures created. Register students through approved finance workflow.')
