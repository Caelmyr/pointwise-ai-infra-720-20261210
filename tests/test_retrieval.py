from copy import deepcopy
import unittest

from anchorlease.leases.service import activate
from anchorlease.probes.scenario import INDEX
from anchorlease.retrieval.contracts import Inquiry, SavedPage
from anchorlease.retrieval.service import compare_queries, page_inventory, query_outcomes, retrieve, verify_cache, warm
from support import editions, trial


class TestRetrieval(unittest.TestCase):
    def setUp(self):
        self.previous, self.target = editions()
        self.plan = trial()
        self.pages = warm(self.previous, self.plan)
        self.active, _ = activate(None, None, self.plan, 25)

    def lookup(self, at, count=2, cached=True):
        request = Inquiry.parse({'index': INDEX, 'anchor': 'a-0-0', 'count': count, 'at': at})
        return retrieve(self.target, self.active, self.plan, request, self.pages[0] if cached else None)

    def test_page_provenance_changes_at_exact_expiry(self):
        cached = self.lookup(59)
        rebuilt = self.lookup(60)
        self.assertEqual(cached['page_version'], 'old')
        self.assertEqual(rebuilt['page_version'], 'next')
        self.assertEqual(rebuilt['reason'], 'lease_expired')
        self.assertEqual(cached['page_digest'], rebuilt['page_digest'])
        self.assertTrue(compare_queries(cached, rebuilt)['same_page'])

    def test_page_contract_handles_larger_requests(self):
        cached = self.lookup(50, 1)
        large = self.lookup(50, 5)
        self.assertEqual(cached['source'], 'cached')
        self.assertEqual(large['reason'], 'outside_cached_contract')
        self.assertEqual(len(large['neighbors']), 5)
        self.assertEqual(large['neighbors'][:1], cached['neighbors'])

    def test_missing_and_future_pages_have_distinct_outcomes(self):
        self.assertEqual(self.lookup(30, cached=False)['reason'], 'missing_page')
        with self.assertRaisesRegex(ValueError, 'precedes publication'):
            self.lookup(24)
        future = deepcopy(self.pages[0])
        future['built'] = 50
        request = Inquiry.parse({'index': INDEX, 'anchor': 'a-0-0', 'count': 1, 'at': 45})
        result = retrieve(self.target, self.active, self.plan, request, future)
        self.assertEqual(result['reason'], 'outside_cached_contract')

    def test_bad_cache_metadata_is_exposed(self):
        first = self.pages[0]
        corrupt = {**first, 'source': 'later'}
        verdict = verify_cache([first, corrupt], self.plan)
        self.assertFalse(verdict['sound'])
        self.assertEqual(verdict['pages'], 1)
        self.assertEqual([row['problem'] for row in verdict['issues']], ['repeated_page', 'source_changed'])
        with self.assertRaisesRegex(ValueError, 'repeats'):
            SavedPage.load({**first, 'neighbors': [first['anchor']]})

    def test_cache_inventory_counts_expired_separately(self):
        at_first = page_inventory(self.pages, 25, self.plan)
        at_last = page_inventory(self.pages, 60, self.plan)
        self.assertEqual(at_first['count'], 8)
        self.assertEqual(at_first['inventory']['s-0']['live'], 8)
        self.assertEqual(at_last['inventory']['s-0']['expired'], 8)
        self.assertEqual(at_last['inventory']['s-0']['live'], 0)

    def test_query_outcomes_include_stable_fallback_reasons(self):
        result = query_outcomes([self.lookup(55), self.lookup(65), self.lookup(25, cached=False)])
        bucket = result['s-0']
        self.assertEqual(bucket['cached'], 1)
        self.assertEqual(bucket['rebuilt'], 2)
        self.assertEqual(bucket['reasons'], {'lease_expired': 1, 'missing_page': 1})
