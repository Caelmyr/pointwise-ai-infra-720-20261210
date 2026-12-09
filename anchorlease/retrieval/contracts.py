from dataclasses import dataclass

from anchorlease.anchors.contracts import integer, keys, token


@dataclass(frozen=True, slots=True)
class Inquiry:
    index: str
    anchor: str
    count: int
    at: int

    @classmethod
    def parse(cls, payload):
        keys(payload, ('index', 'anchor', 'count', 'at'))
        return cls(token(payload['index'], 'retrieval index'), token(payload['anchor'], 'anchor'),
                   integer(payload['count'], 'result count', 1, 20), integer(payload['at'], 'request time'))


@dataclass(frozen=True, slots=True)
class SavedPage:
    source: str
    plan: str
    shard: str
    anchor: str
    ids: tuple[str, ...]
    built: int

    def document(self):
        return {'source': self.source, 'plan': self.plan, 'shard': self.shard, 'anchor': self.anchor,
                'neighbors': list(self.ids), 'built': self.built}

    @classmethod
    def load(cls, data):
        keys(data, ('source', 'plan', 'shard', 'anchor', 'neighbors', 'built'))
        listed = data['neighbors']
        if not isinstance(listed, list) or len(listed) > 20:
            raise ValueError('invalid cached neighbor list')
        ids = tuple(token(value, 'neighbor') for value in listed)
        if len(set(ids)) != len(ids) or data['anchor'] in ids:
            raise ValueError('cached neighbor list repeats a participant')
        return cls(token(data['source'], 'source version'), token(data['plan'], 'assessment'),
                   token(data['shard'], 'shard'), token(data['anchor'], 'anchor'), ids,
                   integer(data['built'], 'cache page time'))
