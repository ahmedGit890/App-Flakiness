import math
import os
import pathlib
import tempfile
import unittest

from appflake.locators import PREFERENCE, analyse_snapshots, keys_for, markdown


def el(tag="button", path="/button[1]", id="", text="", interactive=True, **attrs):
    return {"tag": tag, "path": path, "id": id, "attrs": attrs, "text": text, "interactive": interactive}


def page(*elements):
    return list(elements)


class KeysTests(unittest.TestCase):
    def test_all_strategies_are_collected(self):
        keys = keys_for(el(id="a", text="Save", **{"data-testid": "save", "aria-label": "Save it", "name": "n"}))
        self.assertEqual(keys, {"id": "a", "name": "n", "testid": "save", "aria_label": "Save it",
                                "text": "Save", "path": "/button[1]"})

    def test_text_is_only_used_for_links_and_buttons(self):
        self.assertNotIn("text", keys_for(el(tag="input", text="hello")))
        self.assertIn("text", keys_for(el(tag="a", text="Home")))

    def test_alternative_test_id_attributes(self):
        self.assertEqual(keys_for(el(**{"data-cy": "x"}))["testid"], "x")

    def test_missing_attributes_give_no_key(self):
        self.assertEqual(set(keys_for(el())), {"path"})


class StabilityTests(unittest.TestCase):
    def test_needs_two_snapshots(self):
        with self.assertRaises(ValueError):
            analyse_snapshots([page(el())])

    def test_identical_loads_are_fully_stable(self):
        snap = page(el(id="ok", text="Go"))
        r = analyse_snapshots([snap, snap, snap])
        self.assertEqual(r["strategies"]["id"]["survival"], 1.0)
        self.assertEqual(r["dynamic_ids"], [])
        self.assertEqual(r["ids_stable"], r["ids_total"])

    def test_generated_ids_do_not_survive(self):
        loads = [page(el(id="__clone%d" % n, path="/button[1]", text="Go")) for n in (11, 25, 7)]
        r = analyse_snapshots(loads)
        self.assertEqual(r["strategies"]["id"]["survived"], 0)
        self.assertEqual(r["strategies"]["text"]["survival"], 1.0)    # the text is unchanged
        self.assertEqual(r["best"], {"text": 1})                      # next best locator is named
        pattern, count, examples = r["dynamic_ids"][0]
        self.assertEqual(pattern, "__clone<n>")
        self.assertEqual(count, 3)                                    # three distinct values seen

    def test_element_missing_in_one_load_does_not_survive(self):
        full = page(el(id="a"))
        r = analyse_snapshots([full, full, page()])
        self.assertEqual(r["strategies"]["id"]["survived"], 0)

    def test_duplicate_locator_is_not_usable(self):
        both = page(el(id="dup", path="/button[1]"), el(id="dup", path="/button[2]"))
        r = analyse_snapshots([both, both])
        self.assertEqual(r["strategies"]["id"]["survived"], 0)       # two elements share the id
        self.assertEqual(r["strategies"]["path"]["survived"], 2)     # the paths are unique

    def test_same_value_on_a_different_tag_does_not_count(self):
        a = page(el(tag="button", id="x"))
        b = page(el(tag="div", id="x", interactive=False))
        self.assertEqual(analyse_snapshots([a, b])["strategies"]["id"]["survived"], 0)

    def test_non_interactive_elements_are_not_scored_but_ids_are_tracked(self):
        a = page(el(tag="div", id="box", interactive=False))
        r = analyse_snapshots([a, a])
        self.assertEqual(r["interactive"], 0)
        self.assertEqual(r["ids_total"], 1)
        self.assertTrue(math.isnan(r["strategies"]["id"]["coverage"]))

    def test_coverage_counts_elements_that_have_the_attribute(self):
        snap = page(el(id="a", path="/b[1]"), el(path="/b[2]"))
        r = analyse_snapshots([snap, snap])
        self.assertEqual(r["strategies"]["id"]["have"], 1)
        self.assertAlmostEqual(r["strategies"]["id"]["coverage"], 0.5)

    def test_best_locator_follows_the_preference_order(self):
        snap = page(el(id="a", text="Go", **{"data-testid": "go"}))
        r = analyse_snapshots([snap, snap])
        self.assertEqual(r["best"], {"testid": 1})
        self.assertEqual(PREFERENCE[0], "testid")

    def test_element_with_no_surviving_locator_is_reported_as_none(self):
        loads = [page(el(path="/button[%d]" % n)) for n in (1, 2, 3)]
        self.assertEqual(analyse_snapshots(loads)["best"], {"none": 1})


class ReportTests(unittest.TestCase):
    def test_report_contains_the_key_sections(self):
        loads = [page(el(id="__clone%d" % n, text="Go")) for n in (1, 2)]
        text = markdown(analyse_snapshots(loads), url="http://example.test")
        for needle in ("Locator stability report", "http://example.test", "| id |",
                       "Generated ids", "__clone<n>", "Best surviving locator"):
            self.assertIn(needle, text)


try:
    import selenium  # noqa: F401
    from appflake.browser import take_snapshots
    HAVE_SELENIUM = True
except ImportError:
    HAVE_SELENIUM = False

PAGE = """<html><body>
<button id="static-btn" data-testid="save">Save</button>
<input name="q" aria-label="Search">
<li tabindex="0" id="static-li">One</li>
<script>
for (let i = 0; i < 3; i++) {
  const b = document.createElement('button');
  b.id = '__clone' + Math.floor(Math.random() * 1e6);
  b.textContent = 'Item ' + i;
  document.body.appendChild(b);
}
const a = document.createElement('a');
a.href = '#x'; a.id = '__link' + Math.floor(Math.random() * 1e6); a.textContent = 'Home';
document.body.appendChild(a);
</script></body></html>"""


@unittest.skipUnless(HAVE_SELENIUM, "selenium is not installed")
class BrowserTests(unittest.TestCase):
    """End to end in real Chrome against a local page whose ids are random on every load."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        path = pathlib.Path(cls.dir.name) / "page.html"
        path.write_text(PAGE, encoding="utf-8")
        try:
            cls.report = analyse_snapshots(take_snapshots(path.as_uri(), n=4, settle=0.2))
        except Exception as exc:  # noqa: BLE001 - no usable Chrome on this machine
            raise unittest.SkipTest("could not start Chrome: %s" % type(exc).__name__)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_finds_all_seven_interactive_elements(self):
        self.assertEqual(self.report["interactive"], 7)   # includes the li that is only focusable via tabindex

    def test_only_the_hand_written_ids_survive(self):
        s = self.report["strategies"]["id"]
        self.assertEqual((s["have"], s["survived"]), (6, 2))

    def test_testid_name_aria_and_text_survive(self):
        for name in ("testid", "name", "aria_label"):
            self.assertEqual(self.report["strategies"][name]["survival"], 1.0, name)
        self.assertEqual(self.report["strategies"]["text"]["survival"], 1.0)

    def test_generated_id_patterns_are_found(self):
        patterns = {p for p, _, _ in self.report["dynamic_ids"]}
        self.assertEqual(patterns, {"__clone<n>", "__link<n>"})

    def test_every_element_has_a_surviving_locator(self):
        self.assertNotIn("none", self.report["best"])


if __name__ == "__main__":
    unittest.main()
