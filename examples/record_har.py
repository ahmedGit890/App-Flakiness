"""Make a HAR file by calling the stub API, the way a browser's dev tools would record it.
Usage: python -m examples.record_har OUT.har   (starts the stub on a free port, then stops it)"""
import json
import sys
import threading
import time
import urllib.request
from http.server import HTTPServer

from examples.stub_api import make_handler

CALLS = [
    ("GET", "/api/users", None), ("GET", "/api/users/1001", None), ("GET", "/api/users/1002", None),
    ("GET", "/api/users/4040", None),                     # a 404
    ("GET", "/api/orders", None), ("GET", "/api/orders?status=open", None),
    ("GET", "/api/orders?status=paid&token=SECRET123", None),   # secret-looking query parameter
    ("POST", "/api/users", {"name": "Meera", "email": "meera@example.test"}),
]


def record(base_url, calls=CALLS, token="demo-bearer-token"):
    entries = []
    for method, path, body in calls:
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        req = urllib.request.Request(base_url + path, data=data, method=method, headers=headers)
        start = time.time()
        try:
            resp = urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError as err:
            resp = err
        text = resp.read().decode()
        entry = {"time": (time.time() - start) * 1000,
                 "request": {"method": method, "url": base_url + path,
                             "headers": [{"name": k, "value": v} for k, v in headers.items()]},
                 "response": {"status": resp.status if hasattr(resp, "status") else resp.code,
                              "content": {"mimeType": "application/json", "text": text}}}
        if data:
            entry["request"]["postData"] = {"mimeType": "application/json", "text": data.decode()}
        entries.append(entry)
    return {"log": {"version": "1.2", "entries": entries}}


def stop(server):
    server.shutdown()
    server.server_close()


def with_stub(**handler_kwargs):
    """Start the stub on a free port. Returns (server, base_url)."""
    server = HTTPServer(("127.0.0.1", 0), make_handler(**handler_kwargs))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:%d" % server.server_address[1]


if __name__ == "__main__":
    server, url = with_stub()
    try:
        json.dump(record(url), open(sys.argv[1], "w", encoding="utf-8"), indent=1)
    finally:
        stop(server)
