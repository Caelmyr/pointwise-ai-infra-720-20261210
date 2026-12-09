from anchorlease.anchors.service import digest
from anchorlease.geometry.service import page

from .cache import miss, seed_pages
from .contracts import SavedPage


def warm(encoder, assessment):
    return [page_.document() for page_ in seed_pages(encoder, assessment)]


def retrieve(encoder, active, assessment, request, raw_cache):
    member = encoder.anchor(request.anchor)
    shard = assessment['shards'][member.shard]
    cached = SavedPage.load(raw_cache) if raw_cache is not None else None
    reason = miss(cached, shard, request, active, assessment, member)
    if reason is None:
        ids, version, origin = list(cached.ids[:request.count]), cached.source, 'cached'
    else:
        neighbors = page(encoder, member, request.count)
        ids, version, origin = list(neighbors.ids), encoder.version, 'rebuilt'
    return {'anchor': member.key, 'shard': member.shard, 'version': encoder.version,
            'page_version': version, 'source': origin, 'reason': reason, 'neighbors': ids,
            'decision': assessment['digest'], 'page_digest': digest(ids)}


def page_inventory(pages, at, assessment):
    rows = {}
    for raw in pages:
        page_ = SavedPage.load(raw)
        bucket = rows.setdefault(page_.shard, {'pages': 0, 'live': 0, 'expired': 0, 'source': page_.source})
        bucket['pages'] += 1
        slot = assessment['shards'][page_.shard]
        if slot['expires'] is not None and at < slot['expires']:
            bucket['live'] += 1
        else:
            bucket['expired'] += 1
    return {'asof': at, 'inventory': rows, 'count': sum(row['pages'] for row in rows.values())}


def verify_cache(documents, assessment):
    known = {key for key, row in assessment['shards'].items() if row['decision'] == 'reuse'}
    identity = set()
    reasons = []
    for raw in documents:
        item = SavedPage.load(raw)
        if item.shard not in known:
            reasons.append({'anchor': item.anchor, 'problem': 'unapproved_shard'})
        if item.anchor in identity:
            reasons.append({'anchor': item.anchor, 'problem': 'repeated_page'})
        if item.source != assessment['request']['previous']:
            reasons.append({'anchor': item.anchor, 'problem': 'source_changed'})
        identity.add(item.anchor)
    return {'sound': not reasons, 'pages': len(identity), 'issues': reasons}


def compare_queries(first, second):
    if first['anchor'] != second['anchor']:
        raise ValueError('query pages belong to different anchors')
    previous = {key: rank + 1 for rank, key in enumerate(first['neighbors'])}
    current = {key: rank + 1 for rank, key in enumerate(second['neighbors'])}
    rows = []
    shared = 0
    changed_ranks = 0
    for key in sorted(previous.keys() | current.keys()):
        old, new = previous.get(key), current.get(key)
        if old is not None and new is not None:
            shared += 1
            changed_ranks += old != new
        if old != new:
            rows.append({'neighbor': key, 'old_position': old, 'new_position': new})
    return {'anchor': first['anchor'], 'before': first['page_version'], 'after': second['page_version'],
            'same_page': not rows, 'moves': rows, 'shared': shared, 'changed_ranks': changed_ranks}


def query_outcomes(receipts):
    data = {}
    for row in receipts:
        slot = data.setdefault(row['shard'], {'cached': 0, 'rebuilt': 0, 'empty': 0, 'reasons': {}})
        slot[row['source']] += 1
        if not row['neighbors']:
            slot['empty'] += 1
        if row['reason']:
            issues = slot['reasons']
            issues[row['reason']] = issues.get(row['reason'], 0) + 1
    return data


def compare_live(encoder, active, assessment, request, cached):
    served = retrieve(encoder, active, assessment, request, cached)
    anchor = encoder.anchor(request.anchor)
    rebuilt = page(encoder, anchor, request.count)
    control = {'anchor': anchor.key, 'neighbors': list(rebuilt.ids), 'page_version': encoder.version}
    comparison = compare_queries(served, control)
    return {'served': served, 'reference': control, 'comparison': comparison,
            'requests': {'at': request.at, 'count': request.count}}


def cache_review(pages, previous, assessment):
    expected = {row['anchor']: row for row in warm(previous, assessment)}
    observed = {row['anchor']: row for row in pages}
    missing = sorted(expected.keys() - observed.keys())
    unexpected = sorted(observed.keys() - expected.keys())
    disagreements = []
    for key in sorted(expected.keys() & observed.keys()):
        old = expected[key]
        cached = observed[key]
        fields = [name for name in old if old[name] != cached[name]]
        if fields:
            disagreements.append({'anchor': key, 'changed': fields})
    good = len(expected) - len(disagreements) - len(missing)
    return {'validated': good, 'missing': missing, 'extra': unexpected, 'changes': disagreements,
            'consistent': not (missing or unexpected or disagreements)}
