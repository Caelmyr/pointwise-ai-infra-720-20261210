from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Coverage:
    shard: str
    prev: int
    target: int
    shared: int
    missing: tuple[str, ...]
    added: tuple[str, ...]
    reclassified: tuple[str, ...]

    @property
    def ratio(self):
        return self.shared / max(self.prev, self.target) if max(self.prev, self.target) else None

    def public(self):
        return {'shard': self.shard, 'previous': self.prev, 'target': self.target, 'shared': self.shared,
                'missing': list(self.missing), 'new': list(self.added), 'changed_cohort': list(self.reclassified),
                'ratio': self.ratio}


@dataclass(frozen=True, slots=True)
class Segment:
    key: str
    previous: tuple
    target: tuple
    aligned_old: tuple
    aligned_new: tuple
    coverage: Coverage
