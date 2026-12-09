import sqlite3

from anchorlease.http import route
from anchorlease.probes.scenario import INDEX, encoder, policy
from support import BASE, GRID, StoreTest


class TestRegistry(StoreTest):
    def test_cold_publish_query_and_audit_agree(self):
        result = self.publish()
        report = self.call('review', BASE)
        reading = self.query()
        self.assertEqual(report['current'], result['publish']['active'])
        self.assertEqual(reading['decision'], report['assessment']['digest'])
        self.assertEqual(reading['page_version'], 'old')
        with sqlite3.connect(self.location) as opened:
            self.assertEqual(opened.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
            self.assertEqual(opened.execute('SELECT COUNT(*) FROM cache_pages').fetchone()[0], 8)

    def test_assessment_and_activation_retries_preserve_digests(self):
        first = self.publish()
        retry = self.call('evaluate', policy())
        self.assertEqual(first['evaluate'], retry)
        second = self.call('publish', {**BASE, 'at': 28, 'expected': None})
        self.assertTrue(second['replayed'])
        self.assertEqual(second['active']['at'], 25)
        with self.assertRaisesRegex(ValueError, 'different policy'):
            self.call('evaluate', {**policy(), 'limit': 10})

    def test_unpublished_cached_pages_do_not_route(self):
        first = self.publish()
        expected = first['publish']['active']
        later = encoder('third', GRID, 'collapse')
        later['created'] = 19
        self.call('register', later)
        recipe = policy(key='rollout-two', previous='next', target='third')
        self.call('evaluate', recipe)
        self.assertEqual(self.query()['page_version'], 'old')
        payload = {'index': INDEX, 'key': 'rollout-two', 'at': 30, 'expected': expected}
        second = self.call('publish', payload)
        self.assertEqual(second['active']['version'], 'third')
        self.assertEqual(self.query()['page_version'], 'third')
        history = self.call('history', {'index': INDEX})
        self.assertEqual([row['version'] for row in history['events']], ['next', 'third'])

    def test_indexes_cannot_access_each_others_cache(self):
        self.publish()
        original = encoder('next', GRID)
        original['index'] = 'isolated'
        self.call('register', original)
        query = {'index': 'isolated', 'anchor': 'a-0-0', 'count': 2, 'at': 40}
        with self.assertRaisesRegex(KeyError, 'no published encoder'):
            self.call('lookup', query)
        with self.assertRaisesRegex(KeyError, 'assessment missing'):
            self.call('review', {'index': 'isolated', 'key': 'morning'})

    def test_http_wire_routes_share_stock_and_response(self):
        self.publish()
        request = {'index': INDEX, 'anchor': 'a-0-0', 'count': 2, 'at': 45}
        status, document = route(self.location, 'POST', '/query', request)
        self.assertEqual(status, 200)
        self.assertEqual(document, self.query(at=45))
        self.assertIn('/review', route(self.location, 'GET', '/routes')[1]['POST'])
        self.assertEqual(route(self.location, 'POST', '/query', {**request, 'count': 0})[0], 422)
        self.assertEqual(route(self.location, 'POST', '/query', {**request, 'anchor': 'unknown'})[0], 404)

    def test_readbacks_do_not_amend_publication(self):
        first = self.publish()
        packet = self.call('cache', {**BASE, 'at': 60})
        self.assertTrue(packet['integrity']['sound'])
        self.assertEqual(packet['inventory']['s-0']['live'], 0)
        result = self.call('renewals', {**BASE, 'at': 60})
        self.assertEqual(result['expired'][0]['shard'], 's-0')
        history = self.call('history', {'index': INDEX})
        self.assertEqual(history['events'], [first['publish']['active']])
