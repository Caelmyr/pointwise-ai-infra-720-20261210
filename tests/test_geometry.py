import unittest

from anchorlease.anchors.contracts import Anchor
from anchorlease.geometry.service import (compare_edges, comparison_health, native_motion, neighborhood,
                                         page, page_quality, partition_signature, publication_risk, topology)
from support import editions


class TestGeometry(unittest.TestCase):
    def test_rotated_translated_scaled_shape_keeps_page_order(self):
        a, b = editions('reframe')
        compare = topology(a.entries, b.entries, 3)
        self.assertEqual(compare['changed'], [])
        self.assertGreater(native_motion(a.entries, b.entries)['rms'], 100)
        self.assertEqual(publication_risk(compare['rows'])['stable_share'], 1)
        self.assertEqual(len(compare['rows']), 8)

    def test_collapsed_vectors_have_explicit_state(self):
        a, b = editions('collapse')
        previous = partition_signature(a.entries)
        current = partition_signature(b.entries)
        self.assertEqual(current['shape']['coincident_pairs'], 28)
        self.assertEqual(current['state'], 'indistinguishable')
        self.assertEqual(comparison_health(previous, current), 'dispersion_changed')
        self.assertEqual(comparison_health(current, current), 'both_degenerate')
        self.assertEqual(current['shape']['median_distance_squared'], 0)

    def test_ties_are_ordered_by_identity(self):
        first = Anchor('a', 's', 'n', (1, 0), 5)
        second = Anchor('b', 's', 'n', (-1, 0), 5)
        source = Anchor('q', 's', 'n', (0, 0), 5)
        observed = page_quality(source, (source, second, first), 1)
        self.assertEqual(observed['neighbors'], ['a'])
        self.assertEqual(observed['boundary_gap'], 0)
        self.assertEqual(observed['candidates'], 2)

    def test_moved_anchor_changes_real_topology(self):
        first, second = editions('scramble')
        pages = topology(first.entries, second.entries, 2)
        self.assertGreater(len(pages['changed']), 0)
        self.assertLess(native_motion(first.entries, second.entries)['rms'], 3.5)
        risks = publication_risk(pages['rows'])
        self.assertGreater(risks['moved_traffic'], 0)
        self.assertLess(risks['stable_share'], 1)

    def test_exact_page_compare_covers_reordered_shared_neighbors(self):
        left, right = editions('scramble')
        changed = topology(left.entries, right.entries, 2)['changed'][0]
        prev = page(left, left.anchor(changed), 2)
        nxt = page(right, right.anchor(changed), 2)
        measured = neighborhood(prev, nxt)
        self.assertFalse(measured.exact)
        self.assertGreater(measured.displaced, 0)
        self.assertEqual(measured.shared + len(measured.gained), len(nxt.ids))

    def test_edge_changes_distinguish_set_motion(self):
        a = [{'anchor': 'x', 'new': ['n', 'y']}, {'anchor': 'p', 'new': ['a']}]
        b = [{'anchor': 'x', 'new': ['n', 'z']}, {'anchor': 'q', 'new': ['b']}]
        result = compare_edges(a, b)
        self.assertEqual(result['removed'], ['p'])
        self.assertEqual(result['inserted'], ['q'])
        self.assertEqual(result['edits'], [{'anchor': 'x', 'dropped': ['y'], 'promoted': ['z']}])
        self.assertEqual(result['counts'], {'added': 1, 'removed': 1})
