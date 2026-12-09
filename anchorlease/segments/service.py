from anchorlease.geometry.service import comparison_health, native_motion, partition_signature, publication_risk, topology

from .matching import align, divide, fill_inventory, support


def shard_pairs(old, new):
    if old.index != new.index:
        raise ValueError('cannot compare different retrieval indexes')
    left, right = divide(old), divide(new)
    return [align(key, left.get(key, ()), right.get(key, ())) for key in sorted(left.keys() | right.keys())]


def evidence(segment, minimum, width, compatible_width):
    coverage = segment.coverage
    motion = native_motion(segment.aligned_old, segment.aligned_new) if compatible_width else None
    orders = topology(segment.previous, segment.target, width)
    confidence = support(segment.previous, segment.target, minimum)
    previous = partition_signature(segment.previous)
    current = partition_signature(segment.target)
    health = comparison_health(previous, current)
    return {'shard': segment.key, 'coverage': coverage.public(), 'cohorts': confidence, 'motion': motion,
            'previous_layout': previous, 'current_layout': current, 'layout_comparison': health,
            'neighborhood': orders, 'page_risk': publication_risk(orders['rows']), 'traffic': fill_inventory(segment), 'encoder_width_equal': compatible_width}


def incomplete(shards):
    status = {'shared_anchors': 0, 'shard_count': len(shards), 'undercovered': [], 'empty_previous': [],
              'empty_candidate': []}
    for item in shards:
        coverage = item['coverage']
        key = item['shard']
        status['shared_anchors'] += coverage['shared']
        if any(not cell['covered'] for cell in item['cohorts'].values()):
            status['undercovered'].append(key)
        if not coverage['previous']:
            status['empty_previous'].append(key)
        if not coverage['target']:
            status['empty_candidate'].append(key)
    return status


def priority_damage(rows):
    cohorts = {}
    for row in rows:
        cell = cohorts.setdefault(row['cohort'], {'tested': 0, 'disrupted': 0, 'priority': 0})
        cell['tested'] += 1
        if not row['exact']:
            cell['disrupted'] += 1
            cell['priority'] += row['priority']
    return cohorts


def redistribution(old, new):
    first = divide(old)
    second = divide(new)
    origins = {item.key: item for members in first.values() for item in members}
    changes = {}
    for location, members in second.items():
        for member in members:
            previous = origins.get(member.key)
            if previous is None or location == previous.shard:
                continue
            edge = (previous.shard, location)
            state = changes.setdefault(edge, {'moved': [], 'total_priority': 0})
            state['moved'].append(member.key)
            state['total_priority'] += member.priority
    return [{'from': a, 'to': b, 'ids': sorted(row['moved']), 'priority': row['total_priority']}
            for (a, b), row in sorted(changes.items())]


def reentry_queue(dispositions):
    oldest = []
    for key, row in dispositions.items():
        if row['decision'] != 'rebuild':
            continue
        cohort_needs = sorted(name for name, entry in row['cohorts'].items() if not entry['covered'])
        impact = sum(value['priority'] for value in row['cohort_damage'].values())
        target = row['coverage']['target']
        oldest.append({'shard': key, 'due': impact, 'anchors': target, 'cohorts': cohort_needs,
                       'reason': row['reason']})
    oldest.sort(key=lambda row: (-row['due'], -row['anchors'], row['shard']))
    return oldest


def coverage_delta(first, second):
    keys = first.keys() | second.keys()
    result = {}
    for key in sorted(keys):
        old, new = first.get(key), second.get(key)
        left = old['coverage']['shared'] if old else 0
        right = new['coverage']['shared'] if new else 0
        if left == right and bool(old) == bool(new):
            continue
        result[key] = {'before': left, 'after': right, 'difference': right - left}
    return result


def comparison_class(detail):
    coverage = detail['coverage']
    if not coverage['target']:
        return 'shard_removed'
    if not coverage['previous']:
        return 'fresh_shard'
    if not detail['encoder_width_equal']:
        return 'width_changed'
    if any(not cell['covered'] for cell in detail['cohorts'].values()):
        return 'coverage_gap'
    if coverage['ratio'] != 1:
        return 'membership_gap'
    if detail['layout_comparison'] != 'comparable':
        return 'geometry_incomparable'
    if detail['neighborhood']['changed']:
        return 'ranking_changed'
    return 'reusable'


def comparison_findings(detail):
    kind = comparison_class(detail)
    rows = detail['neighborhood']['rows']
    coverage = detail['coverage']
    changed_pages = [{'anchor': row['anchor'], 'cohort': row['cohort'], 'priority': row['priority'],
                      'old': row['old'], 'new': row['new'], 'lost': row['lost'], 'gained': row['gained'],
                      'displaced': row['displaced']} for row in rows if not row['exact']]
    tied = [row['anchor'] for row in rows if row['old_margin'] == 0 or row['new_margin'] == 0]
    if kind == 'geometry_incomparable':
        incomparable = tied or [row['anchor'] for row in rows]
        incomparable_pages = [{'anchor': row['anchor'], 'old': row['old'], 'new': row['new']}
                              for row in rows if row['anchor'] in set(incomparable)]
    else:
        incomparable, incomparable_pages = [], []
    if kind == 'ranking_changed':
        affected = [page['anchor'] for page in changed_pages]
    elif kind == 'geometry_incomparable':
        affected = incomparable
    elif kind == 'membership_gap':
        affected = sorted(list(coverage['missing']) + list(coverage['new']))
    else:
        affected = []
    return {'class': kind, 'compared_anchors': len(rows),
            'undercovered_cohorts': sorted(name for name, cell in detail['cohorts'].items() if not cell['covered']),
            'membership': {'missing': list(coverage['missing']), 'new': list(coverage['new']),
                           'changed_cohort': list(coverage['changed_cohort'])},
            'incomparable_anchors': incomparable, 'incomparable_pages': incomparable_pages,
            'changed_pages': changed_pages, 'affected_anchors': affected}


def comparison_rollup(shards):
    grouped = {}
    for key in sorted(shards):
        findings = shards[key]['findings']
        grouped.setdefault(findings['class'], []).append(
            {'shard': key, 'affected_anchors': findings['affected_anchors'],
             'undercovered_cohorts': findings['undercovered_cohorts']})
    return grouped


def unstable_inventory(shard):
    groups = {}
    for row in shard['neighborhood']['rows']:
        cell = groups.setdefault(row['cohort'], {'pages': 0, 'ordered_only': 0, 'membership_changed': 0,
                                                 'largest_shift': 0, 'affected_weight': 0})
        cell['pages'] += 1
        if row['exact']:
            continue
        if row['gained'] or row['lost']:
            cell['membership_changed'] += 1
        else:
            cell['ordered_only'] += 1
        cell['largest_shift'] = max(cell['largest_shift'], row['displaced'])
        cell['affected_weight'] += row['priority']
    return groups
