"""A tiny JSON-schema checker. Standalone on purpose: generated API tests embed this file's
source, so they run on a machine that does not have appflake installed."""


def type_name(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def validate(schema, value, path="$"):
    """Return a list of problems (empty if the value fits). Extra keys are allowed, so
    additive API changes do not fail; missing required keys and wrong types do."""
    types = schema.get("type")
    types = [types] if isinstance(types, str) else list(types or [])
    actual = type_name(value)
    if types and actual not in types and not (actual == "integer" and "number" in types):
        return ["%s: expected %s, got %s" % (path, "/".join(types), actual)]
    errors = []
    if actual == "object":
        for key in schema.get("required", []):
            if key not in value:
                errors.append("%s.%s: missing" % (path, key))
        for key, sub in schema.get("properties", {}).items():
            if key in value:
                errors += validate(sub, value[key], "%s.%s" % (path, key))
    elif actual == "array" and "items" in schema:
        for i, item in enumerate(value[:50]):
            errors += validate(schema["items"], item, "%s[%d]" % (path, i))
    return errors
