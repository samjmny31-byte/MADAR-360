"""Weighted percentages over already scoped course records, not official GPAs."""
from decimal import Decimal, ROUND_HALF_UP

def summarize(results):
    groups = {}
    for row in results:
        key = (row['student'], row['term'])
        g = groups.setdefault(key, dict(student=key[0], term=key[1], name=row['name'],
            credits=0, publishedCredits=0, points=0, pending=0, courses=0))
        credits = row['credits']
        if type(credits) is not int or credits <= 0:
            raise ValueError('Invalid course credits')
        g['credits'] += credits
        g['courses'] += 1
        if row['status'] == 'unpublished':
            g['pending'] += 1
            continue
        score = row['score']
        if row['status'] not in ('pass','fail') or type(score) is not int or not 0 <= score <= 100:
            raise ValueError('Invalid published score')
        g['points'] += credits * score
        g['publishedCredits'] += credits
    for g in groups.values():
        points = g.pop('points')
        g['percentage'] = (str((Decimal(points)/g['publishedCredits']).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP)) if g['publishedCredits'] else None)
    return sorted(groups.values(), key=lambda x:(x['term'], x['name'], x['student']))
