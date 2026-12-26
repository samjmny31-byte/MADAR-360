"""Calendar comparisons of scoped, dated events. No historical snapshots."""
from datetime import date, timedelta
from collections import Counter

def start(day, period):
    if period == 'today':
        return day
    if period == 'week':
        return day - timedelta(days=day.weekday())
    if period == 'month':
        return day.replace(day=1)
    if period == 'half':
        return date(day.year, 1 if day.month <= 6 else 7, 1)
    if period == 'year':
        return date(day.year, 1, 1)
    raise ValueError('Unknown period')

def compare(events, anchor, period):
    if period == 'all':
        return dict(Counter(e['kind'] for e in events)), None
    current = start(anchor, period)
    if current == date.min:
        raise ValueError('No earlier period')
    end = current - timedelta(days=1)
    previous = start(end, period)
    before, now = Counter(), Counter()
    for event in events:
        day = date.fromisoformat(event['day'])
        if previous <= day < current:
            before[event['kind']] += 1
        elif day >= current and start(day, period) == current:
            now[event['kind']] += 1
    return dict(now), dict(start=previous.isoformat(),end=end.isoformat(),
                           current_start=current.isoformat(),counts=dict(before),
                           delta={k:now[k]-before[k] for k in sorted(set(now)|set(before))})
