"""A small fake JSON API used to demo and test the HAR tooling. Run: python examples/stub_api.py [port]"""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

USERS = {
    1001: {"id": 1001, "name": "Asha", "email": "asha@example.test", "active": True, "age": 31},
    1002: {"id": 1002, "name": "Ravi", "email": "ravi@example.test", "active": False, "age": None},
}
ORDERS = [{"id": 1, "user": 1001, "status": "open", "total": 19.99}, {"id": 2, "user": 1002, "status": "paid", "total": 5}]


def make_handler(users=USERS, orders=ORDERS, drop_field=None):
    """drop_field: remove this key from user records, to simulate a breaking API change."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            m = re.fullmatch(r"/api/users/(\d+)", url.path)
            if url.path == "/api/users":
                return self.send_json(200, [self.user(u) for u in users.values()])
            if m:
                u = users.get(int(m.group(1)))
                return self.send_json(200, self.user(u)) if u else self.send_json(404, {"error": "not found"})
            if url.path == "/api/orders":
                status = query.get("status", [None])[0]
                return self.send_json(200, {"items": [o for o in orders if status in (None, o["status"])], "count": len(orders)})
            self.send_json(404, {"error": "no such route"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            self.send_json(201, {"id": 9999, "name": body.get("name", ""), "created": True})

        def user(self, u):
            u = dict(u)
            u.pop(drop_field, None)
            return u
    return Handler


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    HTTPServer(("127.0.0.1", port), make_handler()).serve_forever()
