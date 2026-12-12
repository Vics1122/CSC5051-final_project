import json
import re

CATEGORIES = ['invalid', 'regressed', 'tied', 'accepted']
FIELDS = ['hypothesis', 'category', 'delta_conflicts', 'failure_detail', 'seconds']
H0 = {'mode': 'recent', 'priority': CATEGORIES, 'recent_slots': 3, 'deduplicate': False,
      'summary_fields': ['hypothesis', 'category', 'delta_conflicts', 'failure_detail']}


def validate(policy):
    if not isinstance(policy, dict) or set(policy) != set(H0):
        raise ValueError('Only allowlisted memory fields may change')
    if policy['mode'] not in ('recent', 'priority'):
        raise ValueError('Unknown selection mode')
    if not isinstance(policy['priority'], list) or sorted(policy['priority']) != sorted(CATEGORIES):
        raise ValueError('priority must permute the four categories')
    if type(policy['recent_slots']) is not int or not 0 <= policy['recent_slots'] <= 3:
        raise ValueError('recent_slots must be 0..3')
    if type(policy['deduplicate']) is not bool:
        raise ValueError('deduplicate must be boolean')
    fields = policy['summary_fields']
    if (not isinstance(fields, list) or any(not isinstance(x, str) for x in fields)
            or len(set(fields)) != len(fields) or not set(fields) <= set(FIELDS)
            or not {'hypothesis', 'category', 'delta_conflicts'} <= set(fields)):
        raise ValueError('Invalid summary fields')
    return json.loads(json.dumps(policy))


def select(history, policy, byte_limit=3500):
    policy = validate(policy)
    recent = sorted(history, key=lambda r: r['trial'], reverse=True)
    if policy['mode'] == 'priority':
        reserved = recent[:policy['recent_slots']]
        ids = {r['trial'] for r in reserved}
        rank = {v: i for i, v in enumerate(policy['priority'])}
        recent = reserved + sorted((r for r in recent if r['trial'] not in ids),
                                   key=lambda r: (rank[r['category']], -r['trial']))
    rows, seen = [], set()
    for item in recent:
        key = re.sub(r'\W+', ' ', item.get('hypothesis', '').lower()).strip()
        if policy['deduplicate'] and key in seen:
            continue
        seen.add(key)
        row = {'trial': item['trial']}
        for field in policy['summary_fields']:
            value = item.get(field)
            row[field] = value[:650] if isinstance(value, str) else value
        if len(json.dumps(rows + [row], ensure_ascii=False).encode('utf-8')) <= byte_limit:
            rows.append(row)
        if len(rows) == 3:
            break
    return rows
