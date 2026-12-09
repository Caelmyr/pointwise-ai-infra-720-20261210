from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

from anchorlease.http import route
from anchorlease.probes.contracts import Grid
from anchorlease.probes.scenario import INDEX, encoder, policy
from anchorlease.probes.service import audit_run
from support import BASE, GRID, StoreTest


class TestRollout(StoreTest):
    def req(self, anchor, at=40, count=2):
        return {'index': INDEX, 'anchor': anchor, 'count': count, 'at': at}

    def test_shadow_compares_actual_active_source_to_independent_reference(self):
        result = self.publish('same')
        before = self.call('review', BASE)
        status, response = route(self.location, 'POST', '/shadow', self.req('a-0-2'))
        self.assertEqual(status, 200)
        self.assertEqual(response['served']['source'], 'cached')
        self.assertEqual(response['served']['decision'], result['evaluate']['digest'])
        self.assertEqual(response['reference']['page_version'], 'next')
        self.assertEqual(response['reference']['neighbors'], response['served']['neighbors'])
        self.assertEqual(response['comparison']['shared'], 2)
        self.assertTrue(response['comparison']['same_page'])
        self.assertEqual(self.call('review', BASE), before)

    def test_audit_rederives_page_content(self):
        self.publish('same')
        initial = self.call('audit_pages', BASE)
        self.assertTrue(initial['consistent'])
        self.assertEqual(initial['validated'], 8)
        with sqlite3.connect(self.location) as saved:
            query = "SELECT doc FROM cache_pages WHERE anchor='a-0-1'"
            document = json.loads(saved.execute(query).fetchone()[0])
            reversed_page = {**document, 'neighbors': list(reversed(document['neighbors']))}
            saved.execute("UPDATE cache_pages SET doc=? WHERE anchor='a-0-1'", (json.dumps(reversed_page),))
            saved.execute("DELETE FROM cache_pages WHERE anchor='a-0-0'")
        verification = self.call('audit_pages', BASE)
        self.assertFalse(verification['consistent'])
        self.assertEqual(verification['missing'], ['a-0-0'])
        self.assertEqual(verification['changes'], [{'anchor': 'a-0-1', 'changed': ['neighbors']}])
        self.assertEqual(verification['validated'], 6)
        self.assertEqual(self.query()['reason'], 'missing_page')

    def test_two_preparations_do_not_write_two_live_pointers(self):
        before = self.call('register', encoder('old', GRID))
        next_ = self.call('register', encoder('next', GRID))
        candidate = self.call('register', encoder('third', GRID))
        self.assertEqual((before['version'], next_['version'], candidate['version']), ('old', 'next', 'third'))
        submissions = [{'index': INDEX, 'key': 'morning', 'at': 25, 'expected': None},
                       {'index': INDEX, 'key': 'night', 'at': 25, 'expected': None}]
        self.call('evaluate', policy())
        self.call('evaluate', policy(key='night', target='third'))

        def publish(body):
            try:
                return self.call('publish', body)
            except ValueError as error:
                return {'error': str(error)}

        with ThreadPoolExecutor(max_workers=2) as team:
            results = list(team.map(publish, submissions))
        winners = [entry['active'] for entry in results if 'active' in entry]
        failures = [entry['error'] for entry in results if 'error' in entry]
        self.assertEqual(len(winners), 1)
        self.assertEqual(failures, ['active encoder changed during rollout'])
        self.assertEqual(self.call('history', {'index': INDEX})['events'], winners)
        self.assertEqual(self.query()['version'], winners[0]['version'])

    def test_retired_shard_query_uses_candidate_membership(self):
        grid = Grid.checked(2, 8, 41)
        before = encoder('old', grid)
        after = encoder('next', grid)
        after['anchors'] = [row for row in after['anchors'] if row['shard'] == 's-0']
        self.call('register', before)
        self.call('register', after)
        prepared = self.call('evaluate', policy())
        self.assertEqual(prepared['shards']['s-1']['decision'], 'retire')
        self.call('publish', {**BASE, 'at': 25, 'expected': None})
        status, message = route(self.location, 'POST', '/query', self.req('a-1-0'))
        self.assertEqual(status, 404)
        self.assertIn('unknown anchor', message['error'])
        self.assertEqual(self.query()['source'], 'cached')

    def test_undersupported_cohort_is_visible_in_release_rebuild_queue(self):
        raw = encoder('next', GRID)
        raw['anchors'][0]['cohort'] = 'new-cohort'
        self.call('register', encoder('old', GRID))
        self.call('register', raw)
        evidence = self.call('evaluate', policy())
        shard = evidence['shards']['s-0']
        self.assertEqual(shard['decision'], 'rebuild')
        self.assertEqual(shard['reason'], 'coverage')
        self.assertFalse(shard['cohorts']['new-cohort']['covered'])
        self.assertEqual(evidence['rebuild_queue'][0]['cohorts'], ['new-cohort'])
        self.assertEqual(evidence['rollup']['undercovered'], ['s-0'])
        record = self.call('cache', {**BASE, 'at': 40})
        self.assertEqual(record['count'], 0)
        self.assertEqual(self.call('audit_pages', BASE)['validated'], 0)

    def test_audit_run_with_same_request_observes_stale_page(self):
        self.publish('scramble')
        flow = self.call('review', BASE)['assessment']
        changed = flow['shards']['s-0']['neighborhood']['changed']
        controls = [self.req(anchor) for anchor in changed]
        self.assertTrue(controls)
        outcome = audit_run(self.location, 'morning', controls)
        self.assertEqual(outcome['mismatch'], changed)
        self.assertTrue(outcome['assessment_unchanged'])
        self.assertTrue(outcome['cache']['consistent'])
        self.assertTrue(all(not row['same_page'] and row['moves'] for row in outcome['reads']))
        for anchor in changed:
            a = self.query(at=59, user=anchor)
            b = self.query(at=60, user=anchor)
            self.assertNotEqual(a['neighbors'], b['neighbors'])

    def test_two_plans_expose_consistent_renewal_previews(self):
        self.publish()
        second = self.call('evaluate', {**policy(key='next-attempt'), 'shelf': 101})
        result = self.call('compare', {**BASE, 'second': 'next-attempt'})
        self.assertEqual(result['new'], second['digest'])
        self.assertEqual(result['changes'][0]['changed'], ['expires'])
        at_now = self.call('renewals', {**BASE, 'at': 67})
        at_future = self.call('renewals', {'index': INDEX, 'key': 'next-attempt', 'at': 67})
        self.assertEqual(at_now['expired'][0]['seconds_past'], 7)
        self.assertEqual(at_future['current'][0]['seconds_left'], 54)
        self.assertEqual(self.query(at=67)['page_version'], 'next')

    def test_mixed_partitions_never_share_rebuild_disposition(self):
        grid = Grid.checked(2, 8, 41)
        first = encoder('old', grid)
        revised = encoder('next', grid)
        for anchor in revised['anchors']:
            if anchor['shard'] == 's-1':
                anchor['vector'] = [0, 0]
        self.call('register', first)
        self.call('register', revised)
        prepared = self.call('evaluate', policy())
        self.assertEqual(prepared['rollup']['actions'], {'rebuild': 1, 'reuse': 1})
        a, b = (prepared['shards'][key] for key in ('s-0', 's-1'))
        self.assertEqual(a['reason'], 'within_motion_limit')
        self.assertEqual(b['reason'], 'collapsed_geometry')
        self.call('publish', {**BASE, 'at': 25, 'expected': None})
        self.assertEqual(self.query(user='a-0-0')['page_version'], 'old')
        self.assertEqual(self.query(user='a-1-0')['page_version'], 'next')
        cache = self.call('cache', {**BASE, 'at': 40})
        self.assertEqual(set(cache['inventory']), {'s-0'})
        self.assertEqual(cache['count'], 8)

    def test_width_change_cannot_serve_previous_cached_results(self):
        first = encoder('old', GRID)
        revised = encoder('next', GRID)
        revised['width'] = 3
        for anchor in revised['anchors']:
            anchor['vector'].append(anchor['priority'] * 10)
        self.call('register', first)
        self.call('register', revised)
        page = self.call('evaluate', policy())['shards']['s-0']
        self.assertEqual(page['reason'], 'width_changed')
        self.assertIsNone(page['motion'])
        self.assertIsNone(page['expires'])
        self.assertEqual(self.call('audit_pages', BASE)['validated'], 0)
        self.call('publish', {**BASE, 'at': 25, 'expected': None})
        response = self.query(user='a-0-0')
        self.assertEqual(response['source'], 'rebuilt')
        self.assertEqual(response['page_version'], 'next')

    def test_catalog_checks_use_requested_version_after_publish(self):
        self.publish('reframe')
        original = self.call('inspect_shard', {'index': INDEX, 'key': 'old', 'shard': 's-0'})
        latest = self.call('inspect_shard', {'index': INDEX, 'key': 'next', 'shard': 's-0'})
        self.assertEqual(original['version'], 'old')
        self.assertEqual(latest['version'], 'next')
        self.assertNotEqual(original['dimensions'], latest['dimensions'])
        selected = self.call('check_anchors', {'index': INDEX, 'key': 'old', 'anchors': ['a-0-0', 'unknown']})
        self.assertEqual(selected['missing'], ['unknown'])
        self.assertEqual(selected['shard_weight'], {'s-0': 20})
        self.assertEqual(self.call('history', {'index': INDEX})['active']['version'], 'next')
