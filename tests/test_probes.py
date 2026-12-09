from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from anchorlease.probes.contracts import Grid, timings
from anchorlease.probes.scenario import encoder, probe_requests
from anchorlease.probes.service import bench, demo, fuzz, invariance_rows, run, shadow
from support import GRID


class TestProbes(unittest.TestCase):
    def test_replay_changes_actual_neighbor_source(self):
        result = demo()
        self.assertEqual(result['anchors'], 16)
        equal = result['scenarios']['same']
        self.assertEqual(equal['serving']['sources'], {'cached': 2})
        self.assertEqual(equal['expired']['sources'], {'rebuilt': 2})
        self.assertEqual(equal['serving']['queries'][0]['neighbors'], equal['expired']['queries'][0]['neighbors'])

    def test_reframe_serves_old_cache_and_scramble_rebuilds_from_candidate(self):
        result = demo()['scenarios']
        reframe, scramble = result['reframe'], result['scramble']
        self.assertEqual({row['comparison'] for row in reframe['disposition']['routing']}, {'reusable'})
        self.assertEqual(reframe['serving']['sources'], {'cached': 2})
        self.assertEqual(reframe['expired']['sources'], {'rebuilt': 2})
        self.assertEqual(reframe['audit']['mismatch'], [])
        self.assertEqual({row['comparison'] for row in scramble['disposition']['routing']},
                         {'ranking_changed'})
        self.assertEqual(scramble['serving']['sources'], {'rebuilt': 2})
        self.assertEqual(scramble['expired']['sources'], {'rebuilt': 2})
        self.assertEqual(scramble['audit']['mismatch'], [])
        for row in scramble['disposition']['routing']:
            self.assertTrue(row['affected_anchors'])
        for mode in ('reframe', 'scramble'):
            for query in result[mode]['expired']['queries']:
                self.assertEqual(query['page_version'], 'next')
        for query in scramble['serving']['queries']:
            self.assertEqual(query['page_version'], 'next')
        for query in reframe['serving']['queries']:
            self.assertEqual(query['version'], 'next')
            self.assertEqual(query['page_version'], 'old')
            self.assertEqual(query['source'], 'cached')

    def test_shaped_fixture_produces_same_ids_at_all_coordinates(self):
        before = encoder('old', GRID)
        after = encoder('next', GRID, 'reframe')
        self.assertEqual([row['id'] for row in before['anchors']], [row['id'] for row in after['anchors']])
        for a, b in zip(before['anchors'], after['anchors']):
            x, y = a['vector']
            self.assertEqual(b['vector'], [400 - 3 * y, 800 + 3 * x])
            self.assertEqual(b['priority'], a['priority'])

    def test_one_query_per_shard(self):
        grid = Grid.checked(4, 12, 30)
        reads = list(probe_requests(grid, 55))
        self.assertEqual(grid.sample_count(), 48)
        self.assertEqual([row['anchor'] for row in reads], ['a-0-0', 'a-1-0', 'a-2-0', 'a-3-0'])
        self.assertTrue(all(row['at'] == 55 for row in reads))

    def test_bench_consumes_and_times_real_workload(self):
        output = bench(1, 8, 30)
        self.assertEqual(output['anchors'], 8)
        self.assertEqual(sum(output['sources'].values()), 1)
        self.assertEqual(output['sources'], {'cached': 1})
        self.assertEqual(output['rollup']['actions'], {'reuse': 1})
        self.assertEqual(len(output['digest']), 64)
        self.assertGreater(output['peak_bytes'], 0)
        self.assertGreater(output['neighbors_p95_ms'], 0)
        self.assertGreater(output['anchors_per_second'], 0)

    def test_fuzz_recomputes_identical_digest_after_shuffle(self):
        result = fuzz(4, 732)
        self.assertEqual(result['trials'], 4)
        for check in result['checks']:
            self.assertEqual(len(check['digest']), 64)
            self.assertIn(check['mode'], ('same', 'reframe', 'scramble', 'collapse'))
            self.assertEqual(len(check['sources']), 1)
            if check['mode'] in ('same', 'reframe'):
                self.assertEqual(check['sources'], ['cached'])
            else:
                self.assertEqual(check['sources'], ['rebuilt'])

    def test_shadow_fetch_pins_one_assessment_in_cold_storage(self):
        with TemporaryDirectory() as temp:
            database = Path(temp, 'shadow.db')
            flow = run(database, GRID)
            cross = shadow(database, GRID, 31)
        self.assertEqual(cross['changed_anchors'], [])
        self.assertEqual(cross['valid'], {'cached': 1})
        self.assertEqual(cross['expired'], {'rebuilt': 1})
        self.assertEqual(invariance_rows(flow['evaluate'])[0]['pages_changed'], 0)

    def test_timing_and_workload_bounds(self):
        observed = timings([0.001, 0.002, 0.03])
        self.assertEqual(observed['samples'], 3)
        self.assertEqual(observed['p95_ms'], 30)
        self.assertIsNone(timings([])['max_ms'])
        with self.assertRaisesRegex(ValueError, 'shard count'):
            Grid.checked(100, 8, 5)
