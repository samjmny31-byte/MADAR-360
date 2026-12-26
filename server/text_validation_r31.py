"""Local index relationship validation, not production authorization."""
def validate_text(v):
    d=v.get('r31Text')
    if d is None:return
    if not isinstance(d,dict) or not isinstance(d.get('entries'),list):raise ValueError('Invalid text index')
    files={f['id']:f for f in v.get('r28Files',{}).get('files',[])}; refs={r['id']:r for r in v.get('r27Office',{}).get('register',[])}; ids=set();active=set()
    for x in d['entries']:
        if not isinstance(x,dict):raise ValueError('Invalid text entry')
        f=files.get(x.get('attachment'));r=refs.get(x.get('ref'))
        if not f or not r or f.get('kind')!='archive' or f.get('status')!='accepted' or f.get('ref')!=x.get('ref') or f.get('owner')!=x.get('owner') or r.get('owner')!=x.get('owner'):raise ValueError('Broken text index relation')
        if not isinstance(x.get('id'),str) or not x['id'] or x['id'] in ids or not isinstance(x.get('text'),str) or not x['text'].strip() or len(x['text'])>30000 or x.get('method') not in ('ocr','pdf-text','mixed') or x.get('status') not in ('pending','accepted','returned','superseded'):raise ValueError('Invalid text entry')
        ids.add(x['id'])
        if x['status'] in ('pending','accepted'):
            k=(x['attachment'],x['status'])
            if k in active:raise ValueError('Duplicate active text index')
            active.add(k)
        if x['status']!='pending' and (not isinstance(x.get('review'),dict) or not isinstance(x['review'].get('actor'),str) or x['review']['actor']==x['owner']):raise ValueError('Missing independent review metadata')
