from copy import deepcopy
import unittest

from anchorlease.anchors.service import edition
from anchorlease.probes.contracts import Grid
from anchorlease.probes.scenario import encoder
from anchorlease.segments.service import (comparison_class, comparison_findings, coverage_delta, evidence,
                                          incomplete, redistribution, shard_pairs)
from support import editions


class TestSegments(unittest.TestCase):
    def test_empty_candidate_partition_stays_visible(self):
        settings = Grid.checked(2, 8, 41)
        current = encoder('next', settings)
        current['anchors'] = [row for row in current['anchors'] if row['shard'] == 's-0']
        previous = edition(encoder('old', settings))
        rows = [evidence(s, 2, 2, True) for s in shard_pairs(previous, edition(current))]
        detail = rows[1]
        self.assertEqual(detail['coverage']['ratio'], 0)
        self.assertEqual(detail['coverage']['shared'], 0)
        self.assertEqual(incomplete(rows)['empty_candidate'], ['s-1'])
        self.assertEqual(incomplete(rows)['shared_anchors'], 8)

    def test_shards_scope_nearest_neighbors_and_traffic(self):
        settings = Grid.checked(2, 8, 41)
        a, b = [edition(encoder(version, settings)) for version in ('old', 'next')]
        for segment in shard_pairs(a, b):
            doc = evidence(segment, 2, 3, True)
            self.assertEqual(doc['coverage']['shared'], 8)
            expected = {row.key for row in segment.target}
            for page in doc['neighborhood']['rows']:
                self.assertLessEqual(set(page['new']), expected)
                self.assertNotIn(page['anchor'], page['new'])

    def test_reclassified_anchor_is_not_paired_for_motion(self):
        previous, expected = editions()
        target = deepcopy(expected.public())
        target['anchors'][0]['cohort'] = 'rare'
        row = evidence(shard_pairs(previous, edition(target))[0], 2, 2, True)
        self.assertEqual(row['coverage']['changed_cohort'], ['a-0-0'])
        self.assertEqual(row['motion']['samples'], 7)
        self.assertFalse(row['cohorts']['rare']['covered'])
        self.assertEqual(row['traffic']['paired_priority'], 65)

    def test_relocation_reports_both_endpoints(self):
        first, second = editions()
        changed = second.public()
        changed['anchors'][0]['shard'] = 's-2'
        candidate = edition(changed)
        self.assertEqual(redistribution(first, candidate), [{'from': 's-0', 'to': 's-2',
                                                            'ids': ['a-0-0'], 'priority': 20}])
        pairs = shard_pairs(first, candidate)
        self.assertEqual(pairs[0].coverage.missing, ('a-0-0',))
        self.assertEqual(pairs[1].coverage.added, ('a-0-0',))

    def test_span_change_does_not_mutate_coverage(self):
        old, new = editions('reframe')
        baseline = evidence(shard_pairs(old, new)[0], 2, 2, True)
        target = new.public()
        target['anchors'].pop(0)
        revised = evidence(shard_pairs(old, edition(target))[0], 2, 2, True)
        change = coverage_delta({'s-0': baseline}, {'s-0': revised})
        self.assertEqual(change['s-0'], {'before': 8, 'after': 7, 'difference': -1})
        self.assertEqual(baseline['coverage']['shared'], 8)

    def test_changed_width_has_null_native_motion(self):
        left, right = editions()
        raw = right.public()
        raw['width'] = 3
        for anchor in raw['anchors']:
            anchor['vector'].append(3)
        result = evidence(shard_pairs(left, edition(raw))[0], 2, 2, False)
        self.assertIsNone(result['motion'])
        self.assertFalse(result['encoder_width_equal'])
        self.assertEqual(result['neighborhood']['changed'], [])

    def test_reframe_is_reusable_even_with_large_native_motion(self):
        left, right = editions('reframe')
        detail = evidence(shard_pairs(left, right)[0], 2, 2, True)
        self.assertEqual(comparison_class(detail), 'reusable')
        findings = comparison_findings(detail)
        self.assertEqual(findings['class'], 'reusable')
        self.assertEqual(findings['affected_anchors'], [])
        self.assertEqual(findings['changed_pages'], [])
        self.assertGreater(detail['motion']['rms'], 100)

    def test_scramble_is_classified_as_ranking_change_with_pages(self):
        left, right = editions('scramble')
        detail = evidence(shard_pairs(left, right)[0], 2, 2, True)
        self.assertEqual(comparison_class(detail), 'ranking_changed')
        findings = comparison_findings(detail)
        self.assertEqual(findings['affected_anchors'], detail['neighborhood']['changed'])
        self.assertEqual([page['anchor'] for page in findings['changed_pages']],
                         detail['neighborhood']['changed'])
        page = findings['changed_pages'][0]
        self.assertTrue(page['lost'] or page['gained'] or page['displaced'])

    def test_collapse_is_geometry_incomparable_not_reusable(self):
        left, right = editions('collapse')
        detail = evidence(shard_pairs(left, right)[0], 2, 2, True)
        self.assertEqual(detail['layout_comparison'], 'dispersion_changed')
        self.assertEqual(comparison_class(detail), 'geometry_incomparable')
        findings = comparison_findings(detail)
        self.assertTrue(findings['incomparable_anchors'])
        self.assertEqual(findings['affected_anchors'], findings['incomparable_anchors'])
        self.assertEqual(findings['class'], 'geometry_incomparable')

    def test_coverage_gap_is_distinct_from_ranking_change(self):
        left, right = editions()
        raw = right.public()
        raw['anchors'][0]['cohort'] = 'rare'
        detail = evidence(shard_pairs(left, edition(raw))[0], 2, 2, True)
        self.assertEqual(comparison_class(detail), 'coverage_gap')
        findings = comparison_findings(detail)
        self.assertEqual(findings['undercovered_cohorts'], ['rare'])
        self.assertEqual(findings['class'], 'coverage_gap')

    def test_membership_gap_lists_missing_and_new_anchors(self):
        left, right = editions()
        raw = right.public()
        moved = raw['anchors'].pop(0)
        detail = evidence(shard_pairs(left, edition(raw))[0], 2, 2, True)
        self.assertEqual(comparison_class(detail), 'membership_gap')
        findings = comparison_findings(detail)
        self.assertEqual(findings['membership']['new'], [])
        self.assertEqual(findings['membership']['missing'], [moved['id']])
        self.assertEqual(findings['affected_anchors'], [moved['id']])
