from hashlib import sha256
import json

from .contracts import Edition, integer, keys, token
from .importer import anchor, labels, validate_inventory


def json_wire(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=False)


def digest(value):
    return sha256(json_wire(value).encode()).hexdigest()


def edition(document):
    keys(document, ('index', 'version', 'width', 'created', 'anchors'))
    rows = document['anchors']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 4096:
        raise ValueError('anchor inventory must contain 1 to 4096 rows')
    width = integer(document['width'], 'encoder width', 1, 192)
    parsed = validate_inventory(anchor(row, width) for row in rows)
    return Edition(token(document['index'], 'index'), token(document['version'], 'encoder version'), width,
                   integer(document['created'], 'creation time'), parsed)


def catalog(encoder):
    shards = labels(encoder.entries)
    return {'version': encoder.version, 'index': encoder.index, 'fingerprint': digest(encoder.public()),
            'width': encoder.width, 'created': encoder.created, 'anchors': len(encoder.entries), 'shards': shards}


def compare_catalog(old, new):
    if old.index != new.index:
        raise ValueError('encoder inventories belong to different indexes')
    prior = {row.key: row for row in old.entries}
    candidate = {row.key: row for row in new.entries}
    moved = []
    for key in sorted(prior.keys() & candidate.keys()):
        left, right = prior[key], candidate[key]
        reasons = [field for field in ('cohort', 'shard', 'priority') if getattr(left, field) != getattr(right, field)]
        if reasons:
            moved.append({'id': key, 'reasons': reasons})
    return {'prior': old.version, 'target': new.version, 'removed': sorted(prior.keys() - candidate.keys()),
            'added': sorted(candidate.keys() - prior.keys()), 'changed_metadata': moved}


def spans(encoder, shard):
    anchors = encoder.shard(shard)
    dimensions = []
    for axis in range(encoder.width):
        lowest = min(anchors, key=lambda item: (item.vector[axis], item.key))
        highest = min(anchors, key=lambda item: (-item.vector[axis], item.key))
        first, last = lowest.vector[axis], highest.vector[axis]
        dimensions.append({'axis': axis, 'first': lowest.key, 'last': highest.key,
                           'minimum': first, 'maximum': last, 'extent': last - first})
    cohorts = labels(anchors)[shard]['cohorts']
    return {'anchors': len(anchors), 'dimensions': dimensions, 'shard': shard,
            'cohorts': cohorts, 'version': encoder.version}


def intake_plan(encoder, selected):
    present = {row.key for row in encoder.entries}
    requested = set(selected)
    missing = sorted(requested - present)
    duplicates = len(selected) - len(requested)
    shards = {}
    decisions = []
    for row in encoder.entries:
        if row.key not in requested:
            continue
        shards[row.shard] = shards.get(row.shard, 0) + row.priority
        decisions.append({'anchor': row.key, 'class': row.cohort, 'shard': row.shard})
    return {'version': encoder.version, 'missing': missing, 'found': decisions, 'shard_weight': shards, 'duplicate_requests': duplicates}
