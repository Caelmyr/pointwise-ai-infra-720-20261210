from collections import Counter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from anchorlease.registry.service import call
from anchorlease.retrieval.service import compare_queries, query_outcomes

from .contracts import Grid, timings
from .scenario import INDEX, flow, probe_requests


def run(location, spec, transform='same', scramble=False):
    replies = {}
    for action, document in flow(spec, transform, scramble):
        replies[action] = call(location, action, document)
    return replies


def query_workload(path, grid, at):
    reads, elapsed = [], []
    for query in probe_requests(grid, at):
        start = perf_counter()
        reads.append(call(path, 'lookup', query))
        elapsed.append(perf_counter() - start)
    sources = Counter(row['source'] for row in reads)
    return {'queries': reads, 'sources': dict(sources), 'shards': query_outcomes(reads), **timings(elapsed)}


def demo():
    spec = Grid.checked(2, 8, 41)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        cases = {}
        for mode in ('same', 'reframe', 'scramble'):
            location = root / (mode + '.db')
            answers = run(location, spec, mode)
            review = call(location, 'review', {'index': INDEX, 'key': 'morning'})
            anchors = (row['anchor'] for row in answers['evaluate']['shards'].values()
                       for row in row['neighborhood']['rows'])
            entries = ({'index': INDEX, 'anchor': id_, 'count': 2, 'at': 40} for id_ in anchors)
            cases[mode] = {'audit': audit_run(location, 'morning', entries), 'disposition': review['summary'], 'versions': answers['publish'],
                           'serving': query_workload(location, spec, 40),
                           'expired': query_workload(location, spec, 60)}
    return {'anchors': spec.sample_count(), 'scenarios': cases}


def bench(sites, count, seed):
    spec = Grid.checked(sites, count, seed)
    with TemporaryDirectory() as tmp:
        path = Path(tmp, 'volume.db')
        start = perf_counter()
        tracemalloc.start()
        try:
            result = run(path, spec, 'reframe')
            queries = query_workload(path, spec, 30)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        elapsed = perf_counter() - start
    assessment = result['evaluate']
    return {'anchors': spec.sample_count(), 'shards': sites, 'seconds': elapsed, 'peak_bytes': peak,
            'neighbors_p95_ms': queries['p95_ms'], 'anchors_per_second': spec.sample_count() / elapsed,
            'sources': queries['sources'], 'digest': assessment['digest'], 'rollup': assessment['rollup']}


def fuzz(trials, seed):
    if type(trials) is not int or not 1 <= trials <= 20:
        raise ValueError('invalid replay trial count')
    rng = Random(seed)
    results = []
    with TemporaryDirectory() as tmp:
        for index in range(trials):
            grid = Grid.checked(1, rng.randrange(4, 12), rng.randrange(2**32))
            mode = rng.choice(['same', 'reframe', 'scramble', 'collapse'])
            a, b = (Path(tmp, f'{index}-{name}.db') for name in ('ordered', 'shuffled'))
            first = run(a, grid, mode)['evaluate']
            second = run(b, grid, mode, scramble=True)['evaluate']
            qa, qb = (query_workload(db, grid, 30)['queries'] for db in (a, b))
            if first != second or qa != qb:
                raise AssertionError('anchor arrival order altered assessment or neighbor page')
            results.append({'digest': first['digest'], 'mode': mode, 'sources': sorted(row['source'] for row in qa)})
    return {'trials': trials, 'seed': seed, 'checks': results}


def invariance_rows(report):
    packed = []
    for name, detail in report['shards'].items():
        packed.append({'shard': name, 'pages_changed': len(detail['neighborhood']['changed']),
                       'measured_motion': (detail['motion'] or {}).get('rms'), 'lease': detail['decision']})
    return packed


def shadow(path, settings, asof):
    valid = query_workload(path, settings, asof)
    expired = query_workload(path, settings, asof + 604800)
    comparisons = [compare_queries(a, b) for a, b in zip(valid['queries'], expired['queries'], strict=True)]
    affected = [row['anchor'] for row in comparisons if not row['same_page']]
    return {'valid': valid['sources'], 'expired': expired['sources'], 'checks': comparisons,
            'changed_anchors': affected, 'max_rebuild_p95_ms': expired['p95_ms']}


def audit_run(path, plan, probes):
    payload = {'index': INDEX, 'key': plan}
    original = call(path, 'review', payload)
    audited = call(path, 'audit_pages', payload)
    mismatches = []
    reads = []
    for request in probes:
        evidence = call(path, 'shadow', request)
        query = evidence['comparison']
        reads.append(query)
        if not query['same_page']:
            mismatches.append(query['anchor'])
    unchanged = original['summary']['digest'] == call(path, 'review', payload)['summary']['digest']
    return {'cache': audited, 'checked': len(reads), 'mismatch': mismatches,
            'assessment_unchanged': unchanged, 'reads': reads}
