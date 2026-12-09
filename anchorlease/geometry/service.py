from math import fsum, sqrt

from anchorlease.anchors.service import digest

from .contracts import Neighborhood
from .distances import euclidean, nearest_gap, neighbors, shape


def page(encoder, anchor, count):
    return neighbors(anchor, encoder.shard(anchor.shard), count)


def neighborhood(before, after):
    old = set(before.ids)
    new = set(after.ids)
    lost = tuple(sorted(old - new))
    gained = tuple(sorted(new - old))
    displaced = sum(a != b for a, b in zip(before.ids, after.ids)) + abs(len(before.ids) - len(after.ids))
    return Neighborhood(len(old & new), lost, gained, displaced, before.ids == after.ids)


def native_motion(old, new):
    if not old:
        return {'samples': 0, 'rms': None, 'max': None, 'p50': None}
    estimate = sorted(euclidean(a.vector, b.vector) for a, b in zip(old, new, strict=True))
    count = len(estimate)
    mid = count // 2
    median = estimate[mid] if count % 2 else (estimate[mid] + estimate[mid - 1]) / 2
    return {'samples': count, 'rms': sqrt(fsum(estimate) / count), 'max': sqrt(estimate[-1]),
            'p50': sqrt(median)}


def partition_signature(items):
    measurement = shape(items)
    state = 'indistinguishable' if measurement.degenerate else 'spread'
    return {'shape': measurement.public(), 'state': state, 'ids_digest': digest([row.key for row in items])}


def topology(left, right, width):
    current = {item.key: item for item in right}
    rows = []
    for item in left:
        paired = current.get(item.key)
        if paired is None:
            continue
        old, new = neighbors(item, left, width), neighbors(paired, right, width)
        delta = neighborhood(old, new).document()
        rows.append({'anchor': item.key, 'cohort': item.cohort, 'priority': item.priority,
                     'old': list(old.ids), 'new': list(new.ids), 'old_margin': nearest_gap(old),
                     'new_margin': nearest_gap(new), **delta})
    changed = [row['anchor'] for row in rows if not row['exact']]
    return {'rows': rows, 'changed': changed, 'digest': digest(rows)}


def page_quality(source, members, width):
    query = neighbors(source, members, width)
    boundary = min(len(members) - 1, width)
    choices = neighbors(source, members, boundary + 1)
    margin = None
    if len(choices.distances) > boundary and boundary:
        margin = choices.distances[boundary] - choices.distances[boundary - 1]
    return {**query.public(), 'ties_inside_page': sum(a == b for a, b in zip(query.distances, query.distances[1:])),
            'boundary_gap': margin, 'zero_distance': sum(distance == 0 for distance in query.distances)}


def publication_risk(orders):
    total = stable = moved = boundary = 0
    affected = []
    for row in orders:
        candidate = row['priority']
        total += candidate
        if row['exact']:
            stable += candidate
        else:
            moved += candidate
            affected.append((candidate, row['anchor']))
        if row['old_margin'] == 0 or row['new_margin'] == 0:
            boundary += candidate
    leaders = [key for _, key in sorted(affected, key=lambda value: (-value[0], value[1]))[:10]]
    return {'traffic': total, 'stable_share': stable / total if total else None, 'moved_traffic': moved,
            'tied_traffic': boundary, 'priority_anchors': leaders}


def compare_edges(first, second):
    before = {item['anchor']: item for item in first}
    after = {item['anchor']: item for item in second}
    edits = []
    for key in sorted(before.keys() & after.keys()):
        old, new = set(before[key]['new']), set(after[key]['new'])
        if old == new:
            continue
        edits.append({'anchor': key, 'dropped': sorted(old - new), 'promoted': sorted(new - old)})
    edge_counts = {'added': sum(len(row['promoted']) for row in edits),
                   'removed': sum(len(row['dropped']) for row in edits)}
    return {'edits': edits, 'counts': edge_counts, 'removed': sorted(before.keys() - after.keys()),
            'inserted': sorted(after.keys() - before.keys()), 'digest': digest(edits)}



def comparison_health(first, second):
    if first['state'] == second['state'] == 'indistinguishable':
        return 'both_degenerate'
    if first['state'] != second['state']:
        return 'dispersion_changed'
    return 'comparable'
