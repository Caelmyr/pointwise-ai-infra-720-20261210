import argparse
from pathlib import Path
import sys

from .anchors.service import json_wire
from .http import ACTIONS, BODY_LIMIT, Server, read_request, route
from .probes.service import bench, demo, fuzz


def options():
    parser = argparse.ArgumentParser(prog='anchorlease')
    parser.add_argument('--db', default='anchorlease.sqlite')
    subs = parser.add_subparsers(dest='verb', required=True)
    subs.add_parser('demo')
    load = subs.add_parser('bench')
    load.add_argument('--shards', type=int, default=8)
    load.add_argument('--count', type=int, default=48)
    load.add_argument('--seed', type=int, default=77)
    probes = subs.add_parser('fuzz')
    probes.add_argument('--trials', type=int, default=4)
    probes.add_argument('--seed', type=int, default=183)
    send = subs.add_parser('apply')
    send.add_argument('action', choices=sorted(ACTIONS))
    send.add_argument('source', nargs='?', default='-')
    serve = subs.add_parser('serve')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8080)
    return parser.parse_args()


def data(path):
    if path == '-':
        raw = sys.stdin.buffer.read(BODY_LIMIT + 1)
    else:
        with Path(path).open('rb') as stream:
            raw = stream.read(BODY_LIMIT + 1)
    if len(raw) > BODY_LIMIT:
        raise ValueError('input exceeds byte budget')
    return read_request(raw)


def main():
    args = options()
    try:
        if args.verb == 'serve':
            with Server(args.db, args.host, args.port) as listener:
                listener.serve_forever()
            return 0
        if args.verb == 'apply':
            status, reply = route(args.db, 'POST', '/' + args.action, data(args.source))
            print(json_wire(reply))
            return 2 if status >= 400 else 0
        if args.verb == 'bench':
            reply = bench(args.shards, args.count, args.seed)
        elif args.verb == 'fuzz':
            reply = fuzz(args.trials, args.seed)
        else:
            reply = demo()
        print(json_wire(reply))
        return 0
    except (ValueError, OSError, RecursionError) as error:
        print(json_wire({'error': str(error)}))
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
