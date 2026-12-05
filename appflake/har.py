"""Read a HAR file (exported from browser dev tools) into a list of API calls.

Privacy: a HAR holds cookies, tokens and personal data. Nothing here keeps request or response
headers or cookies; only whether the request carried credentials. Query parameters whose
names look like secrets are redacted."""
import base64
import json
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

SECRET_PARAM = re.compile(r"token|key|auth|secret|passw|sig|session|cookie|code", re.I)
CREDENTIAL_HEADERS = {"authorization", "cookie", "x-api-key"}
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


@dataclass
class Call:
    method: str
    scheme: str
    host: str
    path: str
    query: dict
    status: int
    request_json: object = None
    response_json: object = None
    ms: float = 0.0
    has_credentials: bool = False
    redacted: list = field(default_factory=list)   # names of query params whose values were removed


def _json_or_none(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _body(content):
    text = content.get("text")
    if text and content.get("encoding") == "base64":
        try:
            text = base64.b64decode(text).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
    return _json_or_none(text)


def load_calls(har, hosts=None):
    """har: parsed HAR dict. hosts: optional collection of hostnames to keep.
    Only calls that returned a JSON body are kept (pages, scripts and images are skipped)."""
    calls = []
    for entry in har.get("log", {}).get("entries", []):
        req, resp = entry.get("request", {}), entry.get("response", {})
        parts = urlsplit(req.get("url", ""))
        if not parts.hostname or (hosts and parts.hostname not in hosts):
            continue
        body = _body(resp.get("content", {}))
        if body is None:
            continue
        query, redacted = {}, []
        for name, values in parse_qs(parts.query, keep_blank_values=True).items():
            if SECRET_PARAM.search(name):
                redacted.append(name)
                values = ["<redacted>"]
            query[name] = values
        post = req.get("postData") or {}
        calls.append(Call(
            method=req.get("method", "GET").upper(), scheme=parts.scheme, host=parts.hostname,
            path=parts.path or "/", query=query, status=int(resp.get("status", 0)),
            request_json=_json_or_none(post.get("text")), response_json=body,
            ms=float(entry.get("time") or 0),
            has_credentials=any(h.get("name", "").lower() in CREDENTIAL_HEADERS for h in req.get("headers", [])),
            redacted=redacted))
    return calls


def looks_like_id(segment):
    if segment.isdigit() or _UUID.match(segment):
        return True
    if re.fullmatch(r"[0-9a-fA-F]{12,}", segment):
        return True
    return len(segment) >= 8 and any(c.isdigit() for c in segment) and any(c.isalpha() for c in segment)


def template(path):
    """/users/123/orders/9f1c... -> /users/{userId}/orders/{orderId}"""
    segments, out, seen = path.split("/"), [], {}
    for i, seg in enumerate(segments):
        if seg and looks_like_id(seg):
            prev = segments[i - 1] if i > 0 else ""
            if prev and not looks_like_id(prev):
                word = re.sub(r"[^0-9a-zA-Z]", "", prev[:-1] if prev.endswith("s") and len(prev) > 3 else prev)
                name = (word + "Id") if word else "id"
            else:
                name = "id"
            seen[name] = seen.get(name, 0) + 1
            out.append("{%s%s}" % (name, seen[name] if seen[name] > 1 else ""))
        else:
            out.append(seg)
    return "/".join(out)
