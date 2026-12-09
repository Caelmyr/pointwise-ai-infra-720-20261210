from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

from .anchors.service import json_wire
from .registry.service import call

ACTIONS = {'encoders': 'register', 'inventory': 'inspect_encoder', 'assess': 'evaluate',
           'publish': 'publish', 'query': 'lookup', 'review': 'review', 'cache': 'cache', 'history': 'history', 'shard': 'inspect_shard',
           'anchors': 'check_anchors', 'renewals': 'renewals', 'compare': 'compare', 'shadow': 'shadow', 'audit-pages': 'audit_pages'}
BODY_LIMIT = 4 * 1024 * 1024


def read_request(buffer):
    def pairs(items):
        output = dict(items)
        if len(output) != len(items):
            raise ValueError('duplicate JSON member')
        return output

    def bad(value):
        raise ValueError(f'unsupported JSON number {value}')

    return json.loads(buffer.decode('utf-8'), object_pairs_hook=pairs, parse_constant=bad)


def route(database, method, path, document=None):
    if method == 'GET' and path == '/healthz':
        return 200, {'service': 'anchorlease', 'ready': True}
    if method == 'GET' and path == '/routes':
        return 200, {'GET': ['/healthz', '/routes'], 'POST': ['/' + key for key in ACTIONS]}
    if method == 'POST' and path.startswith('/') and path[1:] in ACTIONS:
        try:
            return 200, call(database, ACTIONS[path[1:]], document)
        except ValueError as error:
            return 422, {'error': str(error)}
        except KeyError as error:
            return 404, {'error': str(error.args[0])}
    return 404, {'error': 'unknown route'}


class Handler(BaseHTTPRequestHandler):
    def send_payload(self, status, payload):
        content = json_wire(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self.send_payload(*route(self.server.database, 'GET', self.path))

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= BODY_LIMIT:
                raise ValueError('unsupported body length')
            payload = read_request(self.rfile.read(length))
        except (ValueError, RecursionError) as error:
            self.send_payload(400, {'error': str(error)})
        else:
            self.send_payload(*route(self.server.database, 'POST', self.path, payload))


class Server(ThreadingHTTPServer):
    def __init__(self, database, host, port):
        super().__init__((host, port), Handler)
        self.database = database
