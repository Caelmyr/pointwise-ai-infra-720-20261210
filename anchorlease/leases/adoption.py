from collections import Counter

from anchorlease.segments.service import comparison_class

from .contracts import Disposition

REBUILD_REASONS = {
    'shard_removed': 'shard_removed',
    'fresh_shard': 'fresh_shard',
    'width_changed': 'width_changed',
    'coverage_gap': 'coverage',
    'membership_gap': 'membership',
    'geometry_incomparable': 'geometry_incomparable',
    'ranking_changed': 'neighbor_page_changed',
}


def award(observed, policy):
    verdict = comparison_class(observed)
    if verdict == 'reusable':
        return Disposition('reuse', 'neighborhood_unchanged', policy.at + policy.shelf)
    if verdict == 'shard_removed':
        return Disposition('retire', REBUILD_REASONS[verdict], None)
    return Disposition('rebuild', REBUILD_REASONS[verdict], None)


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
