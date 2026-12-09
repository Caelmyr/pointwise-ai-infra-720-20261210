from dataclasses import dataclass

from anchorlease.anchors.contracts import integer, keys, scalar, token


@dataclass(frozen=True, slots=True)
class Plan:
    index: str
    key: str
    previous: str
    target: str
    at: int
    shelf: int
    neighbors: int
    minimum: int
    limit: float

    @classmethod
    def parse(cls, record):
        keys(record, ('index', 'key', 'previous', 'target', 'at', 'shelf', 'neighbors', 'minimum', 'limit'))
        index = token(record['index'], 'index')
        key = token(record['key'], 'assessment')
        left = token(record['previous'], 'previous version')
        right = token(record['target'], 'candidate version')
        if left == right:
            raise ValueError('assessment compares distinct encoder versions')
        at = integer(record['at'], 'assessment time')
        shelf = integer(record['shelf'], 'reuse period', 1, 604800)
        neighbors = integer(record['neighbors'], 'neighbor count', 1, 20)
        minimum = integer(record['minimum'], 'anchor support', 2, 100)
        limit = scalar(record['limit'], 'motion threshold')
        if limit <= 0:
            raise ValueError('motion threshold must be positive')
        return cls(index, key, left, right, at, shelf, neighbors, minimum, limit)

    def document(self):
        return {'index': self.index, 'key': self.key, 'previous': self.previous, 'target': self.target,
                'at': self.at, 'shelf': self.shelf, 'neighbors': self.neighbors, 'minimum': self.minimum,
                'limit': self.limit}


@dataclass(frozen=True, slots=True)
class Disposition:
    stage: str
    reason: str
    expires: int | None

    def public(self):
        return {'decision': self.stage, 'reason': self.reason, 'expires': self.expires}
