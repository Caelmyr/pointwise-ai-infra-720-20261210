import unittest

from anchorlease.leases.contracts import Plan
from anchorlease.leases.service import activate, manifest, policy_delta, renewal_schedule
from anchorlease.probes.scenario import policy
from support import trial


class TestLeases(unittest.TestCase):
    def test_unchanged_inventory_warms_until_deadline(self):
        assessment = trial()
        first = manifest(assessment)['routing'][0]
        self.assertEqual(first['decision'], 'reuse')
        self.assertEqual(first['shared'], 8)
        self.assertEqual(first['deadline'], 60)
        self.assertEqual(assessment['rollup']['actions'], {'reuse': 1})
        self.assertEqual(assessment['rollup']['next_expiry'], 60)

    def test_incomplete_geometry_records_rebuild(self):
        report = trial('collapse')
        shard = report['shards']['s-0']
        self.assertEqual(shard['decision'], 'rebuild')
        self.assertIsNone(shard['expires'])
        self.assertEqual(shard['reason'], 'geometry_incomparable')
        self.assertEqual(shard['findings']['class'], 'geometry_incomparable')
        self.assertTrue(shard['findings']['incomparable_anchors'])
        self.assertEqual(report['rebuild_queue'][0]['shard'], 's-0')
        self.assertEqual(report['rollup']['actions'], {'rebuild': 1})

    def test_reframe_reuses_despite_large_coordinate_motion(self):
        report = trial('reframe')
        shard = report['shards']['s-0']
        self.assertEqual(shard['decision'], 'reuse')
        self.assertEqual(shard['reason'], 'neighborhood_unchanged')
        self.assertEqual(shard['findings']['class'], 'reusable')
        self.assertEqual(shard['findings']['affected_anchors'], [])
        self.assertGreater(shard['motion']['rms'], 100)
        self.assertEqual(report['rollup']['actions'], {'reuse': 1})
        self.assertEqual(sorted(report['rollup']['comparison']), ['reusable'])

    def test_scramble_rebuilds_on_real_ranking_change(self):
        report = trial('scramble')
        shard = report['shards']['s-0']
        self.assertEqual(shard['decision'], 'rebuild')
        self.assertEqual(shard['reason'], 'neighbor_page_changed')
        self.assertEqual(shard['findings']['class'], 'ranking_changed')
        changed = shard['neighborhood']['changed']
        self.assertTrue(changed)
        self.assertEqual(shard['findings']['affected_anchors'], changed)
        pages = {page['anchor']: page for page in shard['findings']['changed_pages']}
        for anchor in changed:
            self.assertNotEqual(pages[anchor]['old'], pages[anchor]['new'])

    def test_two_phase_publication_checks_expected_pointer(self):
        result = trial()
        first, repeated = activate(None, None, result, 25)
        self.assertFalse(repeated)
        self.assertEqual(first['source'], result['digest'])
        self.assertEqual(first['version'], 'next')
        self.assertEqual(activate(first, None, result, 25), (first, True))
        with self.assertRaisesRegex(ValueError, 'changed during rollout'):
            activate(first, None, trial(key='other'), 26)
        with self.assertRaisesRegex(ValueError, 'different active encoder'):
            activate(first, first, trial(key='other'), 26)

    def test_preparation_and_publication_have_monotone_times(self):
        with self.assertRaisesRegex(ValueError, 'predates'):
            trial(at=14)
        with self.assertRaisesRegex(ValueError, 'before it was prepared'):
            activate(None, None, trial(), 19)
        with self.assertRaisesRegex(ValueError, 'distinct encoder'):
            Plan.parse(policy(previous='old', target='old'))
        with self.assertRaisesRegex(ValueError, 'positive'):
            Plan.parse(policy(limit=0))

    def test_renewal_boundary_distinguishes_expiry_from_rebuild(self):
        result = trial()
        self.assertEqual(renewal_schedule(result, 59)['current'][0]['seconds_left'], 1)
        self.assertEqual(renewal_schedule(result, 60)['expired'][0]['seconds_past'], 0)
        self.assertFalse(renewal_schedule(result, 60)['current'])
        self.assertEqual(renewal_schedule(trial('collapse'), 60)['rebuild'][0]['shard'], 's-0')

    def test_policy_comparison_explains_changed_deadline(self):
        older = trial()
        newer = trial(key='renew', shelf=100)
        explanation = policy_delta(older, newer)
        self.assertEqual(explanation['changes'], [{'shard': 's-0', 'changed': ['expires'],
                                                   'initial': 'reuse', 'revised': 'reuse'}])
        self.assertEqual(explanation['old'], older['digest'])
        self.assertEqual(explanation['new'], newer['digest'])
