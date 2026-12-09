from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NeighborPage:
    anchor: str
    ids: tuple[str, ...]
    distances: tuple[float, ...]
    candidates: int

    def public(self):
        return {'anchor': self.anchor, 'neighbors': list(self.ids), 'squared_distances': list(self.distances),
                'candidates': self.candidates}


@dataclass(frozen=True, slots=True)
class Shape:
    count: int
    minimum: float
    median: float
    maximum: float
    coincident_pairs: int

    def public(self):
        return {'pairs': self.count, 'min_distance_squared': self.minimum, 'median_distance_squared': self.median,
                'max_distance_squared': self.maximum, 'coincident_pairs': self.coincident_pairs}

    @property
    def degenerate(self):
        return self.count == 0 or self.maximum == 0


@dataclass(frozen=True, slots=True)
class Neighborhood:
    shared: int
    lost: tuple[str, ...]
    gained: tuple[str, ...]
    displaced: int
    exact: bool

    def document(self):
        return {'shared': self.shared, 'lost': list(self.lost), 'gained': list(self.gained),
                'displaced': self.displaced, 'exact': self.exact}
