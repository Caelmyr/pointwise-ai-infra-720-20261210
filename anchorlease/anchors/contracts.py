from dataclasses import dataclass
from math import isfinite
import re


def token(value, field):
    if not isinstance(value, str) or not re.fullmatch(r'[\w][\w.-]{0,79}', value, re.ASCII):
        raise ValueError(f'invalid {field}')
    return value


def keys(document, names, optional=()):
    if not isinstance(document, dict):
        raise ValueError('expected object')
    if not set(names) <= document.keys() or set(document) - set(names) - set(optional):
        raise ValueError(f'expected fields {sorted(names)}')


def integer(value, label, low=0, high=2**52):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'invalid {label}')
    return value


def scalar(value, label, bound=10**12):
    if type(value) not in (int, float) or abs(value) > bound or not isfinite(value):
        raise ValueError(f'invalid {label}')
    return float(value) or 0.0


@dataclass(frozen=True, slots=True)
class Anchor:
    key: str
    shard: str
    cohort: str
    vector: tuple[float, ...]
    priority: int

    def public(self):
        return {'id': self.key, 'shard': self.shard, 'cohort': self.cohort,
                'vector': list(self.vector), 'priority': self.priority}


@dataclass(frozen=True, slots=True)
class Edition:
    index: str
    version: str
    width: int
    created: int
    entries: tuple[Anchor, ...]

    def public(self):
        return {'index': self.index, 'version': self.version, 'width': self.width, 'created': self.created,
                'anchors': [entry.public() for entry in self.entries]}

    def shard(self, name):
        subset = tuple(anchor for anchor in self.entries if anchor.shard == name)
        if not subset:
            raise KeyError('unknown index shard')
        return subset

    def anchor(self, id_):
        for anchor in self.entries:
            if anchor.key == id_:
                return anchor
        raise KeyError('unknown anchor')
