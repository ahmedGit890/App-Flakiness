"""Infer a JSON schema from example values and merge schemas from many examples."""
from functools import reduce

from .validator import type_name


def infer(value):
    kind = type_name(value)
    if kind == "object":
        return {"type": "object", "properties": {k: infer(v) for k, v in value.items()},
                "required": sorted(value)}
    if kind == "array":
        out = {"type": "array"}
        if value:
            out["items"] = reduce(merge, (infer(v) for v in value))
        return out
    return {"type": kind}


def _types(schema):
    t = schema.get("type", [])
    return [t] if isinstance(t, str) else list(t)


def merge(a, b):
    """Schema that accepts everything a or b accepts. A key is required only if both
    object schemas require it."""
    types = set(_types(a)) | set(_types(b))
    if "integer" in types and "number" in types:
        types.discard("integer")
    types = sorted(types)
    out = {"type": types[0] if len(types) == 1 else types}
    pa, pb = a.get("properties"), b.get("properties")
    if pa is not None or pb is not None:
        pa, pb = pa or {}, pb or {}
        out["properties"] = {k: merge(pa[k], pb[k]) if k in pa and k in pb else (pa[k] if k in pa else pb[k])
                             for k in sorted(set(pa) | set(pb))}
        required = [set(s["required"]) for s in (a, b) if "properties" in s]
        out["required"] = sorted(set.intersection(*required)) if required else []
    ia, ib = a.get("items"), b.get("items")
    if ia is not None or ib is not None:
        out["items"] = merge(ia, ib) if ia is not None and ib is not None else (ia or ib)
    return out
