from dataclasses import dataclass
from math import ceil

from anchorlease.anchors.contracts import integer


@dataclass(frozen=True, slots=True)
class Grid:
    sites: int
    anchors: int
    seed: int

    @classmethod
    def checked(cls, sites, anchors, seed):
        return cls(integer(sites, 'shard count', 1, 32), integer(anchors, 'anchors per shard', 4, 128),
                   integer(seed, 'seed', 0, 2**32 - 1))

    def sample_count(self):
        return self.sites * self.anchors


def timings(samples):
    ordered = sorted(samples)
    if not ordered:
        return {'samples': 0, 'p95_ms': None, 'max_ms': None}
    point = max(0, ceil(len(ordered) * 0.95) - 1)
    return {'samples': len(ordered), 'p95_ms': ordered[point] * 1000, 'max_ms': ordered[-1] * 1000}
