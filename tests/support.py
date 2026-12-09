from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from anchorlease.anchors.service import edition
from anchorlease.leases.contracts import Plan
from anchorlease.leases.service import assess
from anchorlease.probes.contracts import Grid
from anchorlease.probes.scenario import INDEX, encoder, policy
from anchorlease.probes.service import run
from anchorlease.registry.service import call

GRID = Grid.checked(1, 8, 41)
BASE = {'index': INDEX, 'key': 'morning'}


def editions(transform='same'):
    return edition(encoder('old', GRID)), edition(encoder('next', GRID, transform))


def trial(transform='same', **changes):
    old, new = editions(transform)
    return assess(old, new, Plan.parse({**policy(), **changes}))


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.location = Path(tmp.name, 'catalog.db')

    def call(self, operation, body):
        return call(self.location, operation, body)

    def publish(self, mode='same'):
        return run(self.location, GRID, mode)

    def query(self, at=40, count=2, user='a-0-0'):
        return self.call('lookup', {'index': INDEX, 'at': at, 'count': count, 'anchor': user})
