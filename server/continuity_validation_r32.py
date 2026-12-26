def validate_continuity(s):
    d=s.get('r32Continuity')
    if d is None:return
    def need(ok):
        if not ok:raise ValueError('Invalid R32 continuity relation')
    need(isinstance(d,dict) and isinstance(d.get('links'),list) and isinstance(d.get('checks'),list))
    w=s.get('r16Work',{}); docs={x['id']:x for x in w.get('docs',[])}; handoffs={x['id']:x for x in w.get('handoffs',[])}
    ids=set(); active=set(); statuses={'pending','accepted','returned'}
    for x in d['links']:
        need(isinstance(x,dict) and all(isinstance(x.get(k),str) and x[k] for k in ('id','owner','reference','doc','note','created')))
        doc=docs.get(x['doc']); n=x.get('version'); need(doc is not None and type(n) is int and 0<n<=len(doc.get('versions',[])) and x.get('status') in statuses and x['id'] not in ids);ids.add(x['id'])
        key=(x['owner'],x['reference'],x['doc']);need(x['status']=='returned' or key not in active)
        if x['status']!='returned':active.add(key)
        if x['status']!='pending':need(isinstance(x.get('review'),dict) and x['review'].get('actor') and x['review']['actor']!=x['owner'])
    active.clear()
    for c in d['checks']:
        need(isinstance(c,dict) and all(isinstance(c.get(k),str) and c[k] for k in ('id','owner','handoff','actor','at','note')))
        h=handoffs.get(c['handoff']);need(h is not None and h.get('successor') and h.get('status')=='accepted' and h.get('receiptMode')=='HR_SIMULATION' and h.get('from')==c['owner'] and c['actor']=='BYC-A-044' and c['id'] not in ids and c.get('status') in statuses);ids.add(c['id'])
        need(isinstance(c.get('items'),list));seen=set()
        for r in c['items']:
            need(isinstance(r,list) and len(r)==2 and r[0] in ('task','document','custody','plan','knowledge') and isinstance(r[1],str) and r[1] and tuple(r) not in seen);seen.add(tuple(r))
        need(c['status']=='returned' or c['handoff'] not in active)
        if c['status']!='returned':active.add(c['handoff'])
        if c['status']!='pending':need(isinstance(c.get('review'),dict) and c['review'].get('actor') and c['review']['actor'] not in (c['owner'],c['actor']))
