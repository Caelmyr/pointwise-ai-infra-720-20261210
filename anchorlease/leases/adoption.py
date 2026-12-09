from collections import Counter

from .contracts import Disposition


def award(observed, policy):
    coverage = observed['coverage']
    if not coverage['target']:
        return Disposition('retire', 'shard_removed', None)
    if not coverage['previous']:
        return Disposition('rebuild', 'fresh_shard', None)
    if not observed['encoder_width_equal']:
        return Disposition('rebuild', 'width_changed', None)
    if any(not cell['covered'] for cell in observed['cohorts'].values()):
        return Disposition('rebuild', 'coverage', None)
    if coverage['ratio'] != 1:
        return Disposition('rebuild', 'membership', None)
    if observed['current_layout']['state'] == 'indistinguishable':
        return Disposition('rebuild', 'collapsed_geometry', None)
    if observed['motion']['rms'] > policy.limit:
        return Disposition('rebuild', 'native_motion', None)
    return Disposition('reuse', 'within_motion_limit', policy.at + policy.shelf)


def allocation(dispositions):
    count = Counter()
    candidates = []
    for row in dispositions:
        action = row['decision']
        count[action] += 1
        if action == 'reuse':
            candidates.append(row['expires'])
    return {'actions': dict(sorted(count.items())), 'next_expiry': min(candidates) if candidates else None,
            'shards': len(dispositions)}


def ready_for_publication(current, expected, trial, at):
    if current != expected:
        raise ValueError('active encoder changed during rollout')
    if current is not None and current['version'] != trial['previous']:
        raise ValueError('assessment was based on a different active encoder')
    if current is not None and at < current['at']:
        raise ValueError('publication time regresses active encoder clock')
    if at < trial['at']:
        raise ValueError('assessment cannot be published before it was prepared')
