import json

from anchorlease.anchors.contracts import integer, keys, token
from anchorlease.anchors.service import catalog, digest, edition, intake_plan, json_wire, spans
from anchorlease.leases.contracts import Plan
from anchorlease.leases.service import activate, assess, manifest, policy_delta, renewal_schedule
from anchorlease.retrieval.contracts import Inquiry
from anchorlease.retrieval.service import cache_review, compare_live, page_inventory, retrieve, verify_cache, warm

from .contracts import Lookup
from .database import database, select


class Registry:
    def __init__(self, link):
        self.link = link

    def load(self, index, version):
        row = select(self.link, 'SELECT doc FROM encoders WHERE index_id=? AND version=?', (index, version))
        if row is None:
            raise KeyError('encoder edition is missing')
        return edition(row)

    def register(self, payload):
        item = edition(payload)
        document = item.public()
        key = (item.index, item.version)
        self.link.execute('INSERT OR IGNORE INTO encoders VALUES (?, ?, ?)', (*key, json_wire(document)))
        if self.load(*key).public() != document:
            raise ValueError('encoder version already exists with different anchors')
        return catalog(item)

    def inspect_encoder(self, payload):
        return catalog(self.load(*Lookup.parse(payload).values()))

    def inspect_shard(self, payload):
        scope = Lookup.parse(payload, ('shard',))
        return spans(self.load(*scope.values()), token(payload['shard'], 'shard'))

    def check_anchors(self, payload):
        scope = Lookup.parse(payload, ('anchors',))
        rows = payload['anchors']
        if not isinstance(rows, list) or len(rows) > 4096:
            raise ValueError('anchor lookup must be a bounded list')
        return intake_plan(self.load(*scope.values()), [token(key, 'anchor') for key in rows])

    def renewals(self, payload):
        scope = Lookup.parse(payload, ('at',))
        return renewal_schedule(self.stored(*scope.values()), integer(payload['at'], 'renewal time'))

    def compare(self, payload):
        first = Lookup.parse(payload, ('second',))
        second = token(payload['second'], 'comparison assessment')
        return policy_delta(self.stored(*first.values()), self.stored(first.index, second))

    def stored(self, index, key):
        saved = select(self.link, 'SELECT report FROM assessments WHERE index_id=? AND key=?', (index, key))
        if saved is None:
            raise KeyError('assessment missing')
        return saved

    def evaluate(self, payload):
        recipe = Plan.parse(payload)
        try:
            output = self.stored(recipe.index, recipe.key)
        except KeyError:
            left = self.load(recipe.index, recipe.previous)
            right = self.load(recipe.index, recipe.target)
            output = assess(left, right, recipe)
            self.link.execute('INSERT INTO assessments VALUES (?, ?, ?)', (recipe.index, recipe.key, json_wire(output)))
            pages = warm(left, output)
            if not verify_cache(pages, output)['sound']:
                raise ValueError('cache pages do not match the prepared rollout')
            self.link.executemany('INSERT INTO cache_pages VALUES (?, ?, ?, ?)',
                                  [(recipe.index, recipe.key, row['anchor'], json_wire(row)) for row in pages])
        if output['request'] != recipe.document():
            raise ValueError('assessment id reused with different policy')
        return output

    def current(self, index):
        return select(self.link, 'SELECT doc FROM live_index WHERE index_id=?', (index,))

    def publish(self, payload):
        scope = Lookup.parse(payload, ('at', 'expected'))
        at = integer(payload['at'], 'publication time')
        saved = self.stored(*scope.values())
        active, retry = activate(self.current(scope.index), payload['expected'], saved, at)
        if not retry:
            if select(self.link, 'SELECT doc FROM publications WHERE index_id=? AND plan=?', scope.values()):
                raise ValueError('retired assessment must be rerun before republication')
            self.link.execute('INSERT INTO publications VALUES (?, ?, ?)', (*scope.values(), json_wire(active)))
            self.link.execute('INSERT OR REPLACE INTO live_index VALUES (?, ?)', (scope.index, json_wire(active)))
        return {'active': active, 'replayed': retry}

    def read_context(self, query):
        active = self.current(query.index)
        if active is None:
            raise KeyError('index has no published encoder')
        trial = self.stored(query.index, active['plan'])
        encoder = self.load(query.index, active['version'])
        cache = select(self.link, 'SELECT doc FROM cache_pages WHERE index_id=? AND plan=? AND anchor=?',
                       (query.index, active['plan'], query.anchor))
        return encoder, active, trial, cache

    def lookup(self, payload):
        request = Inquiry.parse(payload)
        encoder, active, trial, cached = self.read_context(request)
        return retrieve(encoder, active, trial, request, cached)

    def shadow(self, payload):
        request = Inquiry.parse(payload)
        encoder, active, trial, cached = self.read_context(request)
        return compare_live(encoder, active, trial, request, cached)

    def review(self, payload):
        reference = Lookup.parse(payload)
        saved = self.stored(*reference.values())
        body = {key: value for key, value in saved.items() if key != 'digest'}
        if digest(body) != saved['digest']:
            raise ValueError('assessment digest differs from stored evidence')
        return {'assessment': saved, 'summary': manifest(saved), 'current': self.current(reference.index)}

    def stored_pages(self, scope):
        query = 'SELECT doc FROM cache_pages WHERE index_id=? AND plan=? ORDER BY anchor'
        return [json.loads(row[0]) for row in self.link.execute(query, scope.values())]

    def audit_pages(self, payload):
        scope = Lookup.parse(payload)
        trial = self.stored(*scope.values())
        previous = self.load(scope.index, trial['request']['previous'])
        pages = self.stored_pages(scope)
        audit = cache_review(pages, previous, trial)
        return {**audit, 'plan': scope.key, 'assessment_digest': trial['digest']}

    def cache(self, payload):
        scope = Lookup.parse(payload, ('at',))
        check = integer(payload['at'], 'cache inspection time')
        trial = self.stored(*scope.values())
        pages = self.stored_pages(scope)
        return {**page_inventory(pages, check, trial), 'integrity': verify_cache(pages, trial), 'plan': scope.key}

    def history(self, payload):
        keys(payload, ('index',))
        index = token(payload['index'], 'index')
        query = 'SELECT doc FROM publications WHERE index_id=?'
        events = [json.loads(row[0]) for row in self.link.execute(query, (index,))]
        events.sort(key=lambda row: (row['at'], row['plan']))
        return {'index': index, 'active': self.current(index), 'events': events}


def call(path, action, data):
    with database(path) as link:
        return getattr(Registry(link), action)(data)
