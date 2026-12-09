from collections import defaultdict

from .contracts import Coverage, Segment


def divide(encoder):
    result = defaultdict(list)
    for item in encoder.entries:
        result[item.shard].append(item)
    return {key: tuple(group) for key, group in result.items()}


def align(shard, old, new):
    candidate = {item.key: item for item in new}
    history = {item.key: item for item in old}
    common = sorted(candidate.keys() & history.keys())
    upgraded = tuple(key for key in common if history[key].cohort != candidate[key].cohort)
    shared = [key for key in common if key not in upgraded]
    result = Coverage(shard, len(old), len(new), len(shared), tuple(sorted(history.keys() - candidate.keys())),
                      tuple(sorted(candidate.keys() - history.keys())), upgraded)
    return Segment(shard, old, new, tuple(history[key] for key in shared), tuple(candidate[key] for key in shared), result)


def support(old, new, minimum):
    cohorts = {}
    for side, entries in (('previous', old), ('candidate', new)):
        for item in entries:
            cell = cohorts.setdefault(item.cohort, {'previous': 0, 'candidate': 0})
            cell[side] += 1
    return {key: {**value, 'paired_support': min(value.values()),
                  'covered': min(value.values()) >= minimum} for key, value in sorted(cohorts.items())}


def fill_inventory(segment):
    targets = {item.key: item for item in segment.target}
    previous = {item.key: item for item in segment.previous}
    result = {'candidate_only_priority': 0, 'previous_only_priority': 0, 'paired_priority': 0}
    for key in segment.coverage.added:
        result['candidate_only_priority'] += targets[key].priority
    for key in segment.coverage.missing:
        result['previous_only_priority'] += previous[key].priority
    for item in segment.aligned_new:
        result['paired_priority'] += item.priority
    return result
