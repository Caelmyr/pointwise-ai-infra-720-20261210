from collections import Counter

from .contracts import Anchor, integer, keys, scalar, token


def vector(raw, width):
    if not isinstance(raw, list) or len(raw) != width:
        raise ValueError('embedding width differs from encoder width')
    return tuple(scalar(value, 'embedding coordinate') for value in raw)


def anchor(document, width):
    keys(document, ('id', 'shard', 'cohort', 'vector', 'priority'))
    return Anchor(token(document['id'], 'anchor'), token(document['shard'], 'shard'),
                  token(document['cohort'], 'cohort'), vector(document['vector'], width),
                  integer(document['priority'], 'anchor priority', 1, 100))


def validate_inventory(entries):
    entries = tuple(entries)
    seen = set()
    for row in entries:
        if row.key in seen:
            raise ValueError('duplicate anchor id')
        seen.add(row.key)
    masses = Counter(item.shard for item in entries)
    if max(masses.values()) > 768:
        raise ValueError('anchor shard exceeds supported capacity')
    return tuple(sorted(entries, key=lambda item: item.key))


def labels(entries):
    shards = {}
    for row in entries:
        partition = shards.setdefault(row.shard, {'anchors': 0, 'priority': 0, 'cohorts': {}})
        partition['anchors'] += 1
        partition['priority'] += row.priority
        cohort = partition['cohorts']
        cohort[row.cohort] = cohort.get(row.cohort, 0) + 1
    return shards
