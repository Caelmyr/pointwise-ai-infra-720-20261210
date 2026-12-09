from dataclasses import dataclass

from anchorlease.anchors.contracts import keys, token


@dataclass(frozen=True, slots=True)
class Lookup:
    index: str
    key: str

    @classmethod
    def parse(cls, request, extras=()):
        keys(request, ('index', 'key', *extras))
        return cls(token(request['index'], 'index'), token(request['key'], 'lookup identifier'))

    def values(self):
        return self.index, self.key
