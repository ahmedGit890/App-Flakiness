import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest

from appflake.endpoints import group, inventory_markdown, openapi
from appflake.har import load_calls, looks_like_id, template
from appflake.schema import infer, merge
from appflake.testgen import generate
from appflake.validator import validate
from examples.record_har import record, stop, with_stub


class ValidatorTests(unittest.TestCase):
    def test_accepts_matching_value_and_extra_keys(self):
        schema = infer({"id": 1, "name": "a"})
        self.assertEqual(validate(schema, {"id": 5, "name": "b", "extra": True}), [])

    def test_reports_missing_required_key(self):
        self.assertEqual(validate(infer({"id": 1, "name": "a"}), {"id": 1}), ["$.name: missing"])

    def test_reports_wrong_type_with_path(self):
        schema = infer({"user": {"age": 3}})
        self.assertEqual(validate(schema, {"user": {"age": "3"}}), ["$.user.age: expected integer, got string"])

    def test_integer_is_accepted_where_number_is_expected(self):
        self.assertEqual(validate({"type": "number"}, 5), [])
        self.assertNotEqual(validate({"type": "integer"}, 5.5), [])

    def test_boolean_is_not_an_integer(self):
        self.assertNotEqual(validate({"type": "integer"}, True), [])

    def test_array_items_are_checked_with_index(self):
        schema = infer([{"a": 1}])
        self.assertEqual(validate(schema, [{"a": 1}, {"a": "x"}]), ["$[1].a: expected integer, got string"])

    def test_empty_array_schema_accepts_any_array(self):
        self.assertEqual(validate(infer([]), [1, "a"]), [])


class SchemaTests(unittest.TestCase):
    def test_infer_basic_types(self):
        self.assertEqual(infer(None), {"type": "null"})
        self.assertEqual(infer(True), {"type": "boolean"})
        self.assertEqual(infer(2.5), {"type": "number"})

    def test_key_missing_in_one_example_becomes_optional(self):
        merged = merge(infer({"a": 1, "b": 2}), infer({"a": 1}))
        self.assertEqual(merged["required"], ["a"])
        self.assertIn("b", merged["properties"])

    def test_differing_types_become_a_union(self):
        merged = merge(infer({"age": 3}), infer({"age": None}))
        self.assertEqual(merged["properties"]["age"]["type"], ["integer", "null"])

    def test_integer_and_number_merge_to_number(self):
        self.assertEqual(merge(infer(1), infer(2.5))["type"], "number")

    def test_array_item_schemas_are_merged(self):
        schema = infer([{"a": 1}, {"a": 1, "b": "x"}])
        self.assertEqual(schema["items"]["required"], ["a"])

    def test_merged_schema_accepts_every_example(self):
        examples = [{"id": 1, "tag": "x"}, {"id": 2, "tag": None}, {"id": 3}]
        schema = infer(examples[0])
        for e in examples[1:]:
            schema = merge(schema, infer(e))
        for e in examples:
            self.assertEqual(validate(schema, e), [])

    def test_object_merged_with_null_keeps_required_keys_for_objects(self):
        merged = merge(infer({"a": 1}), infer(None))
        self.assertEqual(sorted(merged["type"]), ["null", "object"])
        self.assertEqual(validate(merged, None), [])
        self.assertEqual(validate(merged, {}), ["$.a: missing"])


class TemplateTests(unittest.TestCase):
    def test_ids_are_recognised(self):
        for seg in ("123", "123e4567-e89b-12d3-a456-426614174000", "9f1c2a7b3d4e5f60", "ab12cd34ef"):
            self.assertTrue(looks_like_id(seg), seg)

    def test_words_are_not_ids(self):
        for seg in ("users", "orders", "v2", "search", "health-check"):
            self.assertFalse(looks_like_id(seg), seg)

    def test_parameter_named_after_the_previous_segment(self):
        self.assertEqual(template("/api/users/1001"), "/api/users/{userId}")
        self.assertEqual(template("/users/12/orders/34"), "/users/{userId}/orders/{orderId}")

    def test_two_ids_after_the_same_word_get_distinct_names(self):
        self.assertEqual(template("/items/1/2"), "/items/{itemId}/{id}")   # the second id follows a number, not a word
        self.assertEqual(template("/x/1/y/2/3"), "/x/{xId}/y/{yId}/{id}")
        self.assertEqual(template("/x/1/2/3"), "/x/{xId}/{id}/{id2}")

    def test_no_ids_means_no_change(self):
        self.assertEqual(template("/api/health"), "/api/health")
        self.assertEqual(template("/"), "/")


def entry(url, status=200, body=None, mime="application/json", method="GET", headers=(), post=None, encode=False):
    text = json.dumps(body) if body is not None else ""
    content = {"mimeType": mime, "text": text}
    if encode:
        content = {"mimeType": mime, "text": base64.b64encode(text.encode()).decode(), "encoding": "base64"}
    e = {"time": 12.0, "request": {"method": method, "url": url, "headers": [{"name": n, "value": v} for n, v in headers]},
         "response": {"status": status, "content": content}}
    if post is not None:
        e["request"]["postData"] = {"text": json.dumps(post)}
    return e


def har(*entries):
    return {"log": {"entries": list(entries)}}


class LoadTests(unittest.TestCase):
    def test_json_calls_are_kept_and_pages_are_skipped(self):
        calls = load_calls(har(entry("https://a.test/api/x", body={"k": 1}),
                               entry("https://a.test/", body=None, mime="text/html")))
        self.assertEqual([c.path for c in calls], ["/api/x"])

    def test_base64_bodies_are_decoded(self):
        calls = load_calls(har(entry("https://a.test/api/x", body={"k": 1}, encode=True)))
        self.assertEqual(calls[0].response_json, {"k": 1})

    def test_host_filter(self):
        calls = load_calls(har(entry("https://a.test/api/x", body={}), entry("https://b.test/api/y", body={})), hosts=["b.test"])
        self.assertEqual([c.host for c in calls], ["b.test"])

    def test_credentials_are_flagged_but_never_stored(self):
        calls = load_calls(har(entry("https://a.test/api/x", body={}, headers=[("Authorization", "Bearer SECRET-VALUE")])))
        self.assertTrue(calls[0].has_credentials)
        self.assertNotIn("SECRET-VALUE", repr(calls[0]))

    def test_secret_looking_query_parameters_are_redacted(self):
        calls = load_calls(har(entry("https://a.test/api/x?page=2&api_token=ABC&sessionid=Z", body={})))
        self.assertEqual(calls[0].query["page"], ["2"])
        self.assertEqual(calls[0].query["api_token"], ["<redacted>"])
        self.assertEqual(sorted(calls[0].redacted), ["api_token", "sessionid"])
        self.assertNotIn("ABC", repr(calls[0]))

    def test_request_body_and_status_are_read(self):
        c = load_calls(har(entry("https://a.test/api/x", status=201, body={"id": 1}, method="POST", post={"n": "a"})))[0]
        self.assertEqual((c.method, c.status, c.request_json), ("POST", 201, {"n": "a"}))

    def test_empty_har(self):
        self.assertEqual(load_calls({}), [])


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.calls = load_calls(har(
            entry("https://a.test/api/users/1", body={"id": 1, "name": "a"}),
            entry("https://a.test/api/users/2", body={"id": 2, "name": "b", "nick": "x"}),
            entry("https://a.test/api/users/3", status=404, body={"error": "no"}),
            entry("https://a.test/api/users", body=[{"id": 1}], headers=[("Cookie", "s=1")]),
            entry("https://a.test/api/users?active=true", body=[]),
            entry("https://a.test/api/users", status=201, body={"id": 9}, method="POST", post={"name": "n"}),
        ))
        self.endpoints = {(e.method, e.path): e for e in group(self.calls)}

    def test_calls_are_grouped_by_method_and_template(self):
        self.assertEqual(set(self.endpoints), {("GET", "/api/users/{userId}"), ("GET", "/api/users"), ("POST", "/api/users")})
        self.assertEqual(len(self.endpoints[("GET", "/api/users/{userId}")].calls), 3)

    def test_statuses_and_credentials(self):
        e = self.endpoints[("GET", "/api/users/{userId}")]
        self.assertEqual(dict(e.statuses), {200: 2, 404: 1})
        self.assertTrue(self.endpoints[("GET", "/api/users")].has_credentials)
        self.assertFalse(e.has_credentials)

    def test_response_schema_is_per_status_and_merged(self):
        e = self.endpoints[("GET", "/api/users/{userId}")]
        ok = e.response_schema(200)
        self.assertEqual(ok["required"], ["id", "name"])     # nick appeared once, so it is optional
        self.assertIn("nick", ok["properties"])
        self.assertEqual(e.response_schema(404)["required"], ["error"])
        self.assertIsNone(e.response_schema(500))

    def test_query_parameters_required_only_if_always_present(self):
        self.assertEqual(self.endpoints[("GET", "/api/users")].query_params, {"active": False})

    def test_request_schema_only_when_a_body_was_sent(self):
        self.assertIsNone(self.endpoints[("GET", "/api/users")].request_schema)
        self.assertEqual(self.endpoints[("POST", "/api/users")].request_schema["required"], ["name"])

    def test_inventory_lists_every_endpoint(self):
        text = inventory_markdown(group(self.calls))
        self.assertIn("| GET | /api/users/{userId} | 3 | 200 x2, 404 x1 |", text)
        self.assertIn("active?", text)
        self.assertIn("3 endpoints from 6 calls", text)

    def test_openapi_structure(self):
        doc = openapi(group(self.calls), "a.test")
        self.assertEqual(doc["openapi"], "3.0.3")
        get_user = doc["paths"]["/api/users/{userId}"]["get"]
        self.assertEqual(get_user["parameters"][0]["name"], "userId")
        self.assertEqual(sorted(get_user["responses"]), ["200", "404"])
        self.assertIn("requestBody", doc["paths"]["/api/users"]["post"])
        json.dumps(doc)    # must be serialisable

    def test_openapi_for_a_host_without_calls_has_no_paths(self):
        self.assertEqual(openapi(group(self.calls), "other.test")["paths"], {})


def run_generated(source, base_url=None, token=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "test_generated.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        env = {k: v for k, v in os.environ.items() if not k.startswith("APPFLAKE_")}
        if base_url:
            env["APPFLAKE_BASE_URL"] = base_url
        proc = subprocess.run([sys.executable, "-I", path], capture_output=True, text=True, env=env, cwd=tmp, timeout=120)
        return proc.returncode, proc.stderr


class GeneratedTestEndToEnd(unittest.TestCase):
    """Record a HAR from a stub API, generate tests from it, run them against the stub, then
    against a stub with a breaking change."""

    @classmethod
    def setUpClass(cls):
        server, url = with_stub()
        try:
            cls.har = record(url)
        finally:
            stop(server)
        cls.endpoints = group(load_calls(cls.har))
        cls.host = cls.endpoints[0].host
        cls.source = generate(cls.endpoints, cls.host)

    def serve(self, **kwargs):
        server, url = with_stub(**kwargs)
        self.addCleanup(stop, server)
        return url

    def test_generated_file_is_valid_python(self):
        compile(self.source, "generated", "exec")

    def test_only_get_endpoints_get_tests_and_post_is_listed_as_skipped(self):
        self.assertIn("Not generated (they change data): POST /api/users", self.source)
        self.assertNotIn("def test_post", self.source)
        self.assertIn("def test_get_api_users_userId", self.source)

    def test_no_credentials_or_secret_values_in_the_file(self):
        for secret in ("demo-bearer-token", "SECRET123", "Bearer"):
            self.assertNotIn(secret, self.source.replace('"Bearer " + TOKEN', ""))

    def test_redacted_query_parameter_is_noted_and_never_replayed(self):
        calls = load_calls(har(entry("https://a.test/api/x?page=2&api_token=ABC123", body={"k": 1})))
        source = generate(group(calls), "a.test")
        self.assertIn("query parameters removed as secrets: api_token", source)
        self.assertIn("/api/x?page=2", source)
        self.assertNotIn("ABC123", source)
        self.assertNotIn("api_token=", source)

    def test_skips_without_a_base_url(self):
        code, err = run_generated(self.source)
        self.assertEqual(code, 0, err)
        self.assertIn("skipped", err)

    def test_passes_against_the_healthy_api(self):
        code, err = run_generated(self.source, self.serve())
        self.assertEqual(code, 0, err)
        self.assertIn("OK", err)

    def test_passes_when_the_api_only_adds_fields(self):
        users = {1001: {"id": 1001, "name": "Asha", "email": "a@x", "active": True, "age": 31, "new_field": [1]},
                 1002: {"id": 1002, "name": "Ravi", "email": "r@x", "active": False, "age": None, "new_field": []}}
        code, err = run_generated(self.source, self.serve(users=users))
        self.assertEqual(code, 0, err)

    def test_fails_when_a_field_is_removed(self):
        code, err = run_generated(self.source, self.serve(drop_field="email"))
        self.assertNotEqual(code, 0)
        self.assertIn("$.email: missing", err)

    def test_fails_when_a_field_changes_type(self):
        users = {1001: {"id": "1001", "name": "Asha", "email": "a@x", "active": True, "age": 31},
                 1002: {"id": "1002", "name": "Ravi", "email": "r@x", "active": False, "age": None}}
        code, err = run_generated(self.source, self.serve(users=users))
        self.assertNotEqual(code, 0)
        self.assertIn("expected integer, got string", err)


if __name__ == "__main__":
    unittest.main()
