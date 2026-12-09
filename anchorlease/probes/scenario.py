from random import Random

INDEX = 'catalog'


def encoder(version, grid, transform='same'):
    source = Random(grid.seed)
    created = 10 if version == 'old' else 15
    output = {'index': INDEX, 'version': version, 'width': 2, 'created': created, 'anchors': []}
    for shard in range(grid.sites):
        for row in range(grid.anchors):
            first = row * 7 + source.randrange(0, 3)
            second = row % 5
            if transform == 'reframe':
                first, second = 400 - second * 3, 800 + first * 3
            elif transform == 'scramble' and row == 1:
                first += 5
            elif transform == 'collapse':
                first, second = 17, 24
            output['anchors'].append({'id': f'a-{shard}-{row}', 'shard': f's-{shard}',
                                      'cohort': 'frequent' if row % 2 else 'niche',
                                      'vector': [first, second], 'priority': 5 if row % 3 else 20})
    return output


def policy(key='morning', previous='old', target='next', limit=3.5, width=2):
    return {'index': INDEX, 'key': key, 'previous': previous, 'target': target, 'at': 20,
            'shelf': 40, 'neighbors': width, 'minimum': 2, 'limit': limit}


def flow(grid, transform, scramble=False):
    old, new = encoder('old', grid), encoder('next', grid, transform)
    if scramble:
        rng = Random(grid.seed + 1)
        rng.shuffle(old['anchors'])
        rng.shuffle(new['anchors'])
    yield 'register', old
    yield 'register', new
    recipe = policy()
    yield 'evaluate', recipe
    yield 'publish', {'index': INDEX, 'key': recipe['key'], 'at': 25, 'expected': None}


def probe_requests(grid, time):
    for shard in range(grid.sites):
        yield {'index': INDEX, 'anchor': f'a-{shard}-0', 'count': 2, 'at': time}
