from anchorlease.geometry.service import page

from .contracts import SavedPage


def seed_pages(old, assessment):
    source = assessment['request']
    for key, entry in assessment['shards'].items():
        if entry['decision'] != 'reuse':
            continue
        for member in old.shard(key):
            predicted = page(old, member, source['neighbors'])
            yield SavedPage(old.version, source['key'], key, member.key, predicted.ids, source['at'])


def usable(stored, active, member, plan, now, count):
    if stored is None:
        return 'missing_page'
    index = plan['request']
    if stored.plan != active['plan'] or stored.source != index['previous']:
        return 'incompatible_page'
    if stored.shard != member.shard or stored.anchor != member.key:
        return 'anchor_changed'
    shard = plan['shards'][member.shard]
    if shard['decision'] != 'reuse':
        return shard['reason']
    if now >= shard['expires']:
        return 'lease_expired'
    if now < stored.built or count > index['neighbors']:
        return 'outside_cached_contract'
    return None


def miss(saved, shard, request, active, assessment, member):
    if request.at < active['at']:
        raise ValueError('query timestamp precedes publication')
    if shard['decision'] != 'reuse':
        return shard['reason']
    return usable(saved, active, member, assessment, request.at, request.count)
