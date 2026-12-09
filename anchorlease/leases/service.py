from anchorlease.anchors.service import compare_catalog, digest
from anchorlease.segments.service import (comparison_findings, comparison_rollup, evidence, incomplete,
                                          priority_damage, redistribution, reentry_queue, shard_pairs,
                                          unstable_inventory)

from .adoption import allocation, award, ready_for_publication


def assess(before, after, plan):
    if (before.index, before.version, after.index, after.version) != (plan.index, plan.previous, plan.index, plan.target):
        raise ValueError('assessment scope differs from loaded encoders')
    if max(before.created, after.created) > plan.at:
        raise ValueError('assessment predates encoder inventory')
    if before.created > after.created:
        raise ValueError('assessment targets an older inventory')
    report = {'request': plan.document(), 'inventory': compare_catalog(before, after), 'shards': {}}
    for segment in shard_pairs(before, after):
        detail = evidence(segment, plan.minimum, plan.neighbors, before.width == after.width)
        disposition = award(detail, plan)
        report['shards'][segment.key] = {**detail, **disposition.public(),
                                        'findings': comparison_findings(detail),
                                        'cohort_damage': priority_damage(detail['neighborhood']['rows']),
                                        'order_damage': unstable_inventory(detail)}
    report['relocated'] = redistribution(before, after)
    report['rebuild_queue'] = reentry_queue(report['shards'])
    rows = list(report['shards'].values())
    report['rollup'] = {**allocation(rows), **incomplete(rows), 'comparison': comparison_rollup(report['shards'])}
    return {**report, 'digest': digest(report)}


def activate(current, expected, assessment, at):
    recipe = assessment['request']
    if current and current['plan'] == recipe['key']:
        return current, True
    ready_for_publication(current, expected, recipe, at)
    publication = {'version': recipe['target'], 'plan': recipe['key'], 'at': at, 'source': assessment['digest']}
    return publication, False


def manifest(assessment):
    shortest = []
    for key, row in assessment['shards'].items():
        shortest.append({'shard': key, 'decision': row['decision'], 'reason': row['reason'],
                         'comparison': row['findings']['class'],
                         'affected_anchors': row['findings']['affected_anchors'],
                         'undercovered_cohorts': row['findings']['undercovered_cohorts'],
                         'deadline': row['expires'], 'shared': row['coverage']['shared'],
                         'changed_pages': len(row['neighborhood']['changed']),
                         'motion_rms': None if row['motion'] is None else row['motion']['rms']})
    return {'index': assessment['request']['index'], 'plan': assessment['request']['key'],
            'digest': assessment['digest'], 'routing': shortest,
            'comparison': assessment['rollup']['comparison']}


def renewal_schedule(assessment, asof):
    active, expired, rebuild = [], [], []
    for key, receipt in assessment['shards'].items():
        until = receipt['expires']
        row = {'shard': key, 'reason': receipt['reason'], 'expires': until}
        if receipt['decision'] == 'rebuild':
            rebuild.append(row)
            continue
        if until is None:
            continue
        if asof < until:
            active.append({**row, 'seconds_left': until - asof})
        else:
            expired.append({**row, 'seconds_past': asof - until})
    sorting = lambda row: (row['expires'], row['shard'])
    return {'at': asof, 'current': sorted(active, key=sorting), 'expired': sorted(expired, key=sorting),
            'rebuild': sorted(rebuild, key=lambda row: row['shard'])}


def policy_delta(initial, reviewed):
    after = reviewed['request']
    if initial['request']['index'] != after['index']:
        raise ValueError('cannot compare policies across indexes')
    removed = sorted(initial['shards'].keys() - reviewed['shards'].keys())
    introduced = sorted(reviewed['shards'].keys() - initial['shards'].keys())
    decisions = []
    for key in sorted(initial['shards'].keys() & reviewed['shards'].keys()):
        old, new = initial['shards'][key], reviewed['shards'][key]
        selected = ('decision', 'reason', 'expires')
        changed = [field for field in selected if old[field] != new[field]]
        if changed:
            decisions.append({'shard': key, 'changed': changed, 'initial': old['decision'], 'revised': new['decision']})
    return {'old': initial['digest'], 'new': reviewed['digest'], 'removed': removed, 'added': introduced, 'changes': decisions}
