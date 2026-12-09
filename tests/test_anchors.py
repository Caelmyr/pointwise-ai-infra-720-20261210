from copy import deepcopy
import unittest

from anchorlease.anchors.service import catalog, compare_catalog, edition, intake_plan, spans
from anchorlease.probes.scenario import encoder
from support import GRID


class TestAnchors(unittest.TestCase):
    def setUp(self):
        self.raw = encoder('old', GRID)
        self.old = edition(self.raw)

    def test_anchor_order_does_not_change_fingerprint(self):
        before = catalog(self.old)
        after = catalog(edition({**self.raw, 'anchors': self.raw['anchors'][::-1]}))
        self.assertEqual(before['fingerprint'], after['fingerprint'])
        self.assertEqual(before['shards'], after['shards'])
        self.assertEqual(before['shards']['s-0']['cohorts'], {'niche': 4, 'frequent': 4})
        self.assertEqual(before['anchors'], 8)

    def test_duplicate_identity_is_rejected_even_when_row_matches(self):
        body = {**self.raw, 'anchors': self.raw['anchors'] + self.raw['anchors'][:1]}
        with self.assertRaisesRegex(ValueError, 'duplicate anchor'):
            edition(body)

    def test_width_and_values_are_validated(self):
        for vector in ([1], [True, 2], [2, float('inf')], [10**20, 3], '1,2'):
            altered = deepcopy(self.raw)
            altered['anchors'][0]['vector'] = vector
            with self.subTest(vector=vector):
                with self.assertRaises(ValueError):
                    edition(altered)
        with self.assertRaisesRegex(ValueError, 'encoder width'):
            edition({**self.raw, 'width': 0})

    def test_ranges_use_shard_only(self):
        book = spans(self.old, 's-0')
        self.assertEqual(book['anchors'], 8)
        self.assertEqual(book['dimensions'][0]['first'], 'a-0-0')
        self.assertEqual(book['dimensions'][0]['last'], 'a-0-7')
        self.assertGreater(book['dimensions'][0]['extent'], 40)
        with self.assertRaisesRegex(KeyError, 'shard'):
            spans(self.old, 'unregistered')

    def test_lookup_never_fabricates_missing_anchor(self):
        checked = intake_plan(self.old, ['absent', 'a-0-0', 'a-0-0', 'a-0-1'])
        self.assertEqual(checked['missing'], ['absent'])
        self.assertEqual(checked['duplicate_requests'], 1)
        self.assertEqual(checked['shard_weight'], {'s-0': 25})
        self.assertEqual([row['anchor'] for row in checked['found']], ['a-0-0', 'a-0-1'])

    def test_inventory_diff_keeps_metadata_reasons(self):
        after = encoder('next', GRID)
        after['anchors'][0]['cohort'] = 'retained'
        after['anchors'][0]['priority'] = 21
        after['anchors'][-1]['id'] = 'new_anchor'
        changed = compare_catalog(self.old, edition(after))
        self.assertEqual(changed['removed'], ['a-0-7'])
        self.assertEqual(changed['added'], ['new_anchor'])
        self.assertEqual(changed['changed_metadata'], [{'id': 'a-0-0', 'reasons': ['cohort', 'priority']}])
