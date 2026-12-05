import json
import os
import subprocess
import sys
import tempfile
import unittest

from appflake import history, quarantine, snapshot
from appflake.analysis import analyse
from appflake.cli import main
from appflake.report import markdown
from appflake.results import TestResult
from appflake.runner import Run, collect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def runs_from(statuses, seeds=None):
    """statuses: per run, a list of (name, status) in execution order."""
    return [Run(i + 1, 0, 0.0, [TestResult(n, s) for n, s in run], "", seeds[i] if seeds else None)
            for i, run in enumerate(statuses)]


def snap(**tests):
    """snap(a=(passes, fails)) -> snapshot"""
    return {"total_runs": 0, "infra_failures": 0, "tests": {
        n: {"executed": p + f, "passes": p, "fails": f, "skips": 0} for n, (p, f) in tests.items()}}


class ShuffleTests(unittest.TestCase):
    def test_every_run_gets_its_own_seed_and_placeholder(self):
        cmd = f'"{sys.executable}" "{ROOT}/examples/order_demo.py" --out {{out}} --seed {{seed}}'
        runs = collect(cmd, 3, shuffle_seed=100)
        self.assertEqual([r.seed for r in runs], [101, 102, 103])
        self.assertTrue(all(not r.problem for r in runs))
        self.assertNotEqual([x.name for x in runs[0].results], [x.name for x in runs[1].results])

    def test_unshuffled_runs_have_no_seed(self):
        self.assertIsNone(collect(f'"{sys.executable}" -c "pass"', 1)[0].seed)

    def test_order_dependence_is_found(self):
        cmd = f'"{sys.executable}" "{ROOT}/examples/order_demo.py" --out {{out}} --seed {{seed}}'
        a = analyse(collect(cmd, 40, shuffle_seed=0))
        reader = next(t for t in a.tests if t.name == "order.test_reader")
        self.assertEqual(reader.verdict, "flaky")
        self.assertEqual(reader.order_hint[0], "order.test_polluter")
        self.assertIn("likely shared state", markdown(a))
        others = [t for t in a.tests if t.name != "order.test_reader"]
        self.assertTrue(all(t.verdict == "stable" and t.order_hint is None for t in others))

    def test_no_hint_when_failures_follow_different_tests(self):
        runs = runs_from([[("x", "pass"), ("t", "fail")], [("y", "pass"), ("t", "fail")],
                          [("z", "pass"), ("t", "pass")]], seeds=[1, 2, 3])
        t = next(t for t in analyse(runs).tests if t.name == "t")
        self.assertEqual(t.fail_seeds, [1, 2])
        self.assertIsNone(t.order_hint)

    def test_no_hint_when_it_also_passed_after_that_test(self):
        runs = runs_from([[("x", "pass"), ("t", "fail")], [("x", "pass"), ("t", "fail")],
                          [("x", "pass"), ("t", "pass")]], seeds=[1, 2, 3])
        self.assertIsNone(next(t for t in analyse(runs).tests if t.name == "t").order_hint)

    def test_unshuffled_report_has_no_order_section(self):
        runs = runs_from([[("t", "fail")], [("t", "pass")]])
        self.assertNotIn("Order dependence", markdown(analyse(runs)))

    def test_shuffle_requires_the_seed_placeholder(self):
        with self.assertRaises(SystemExit):
            main(["run", "--cmd", "echo {out}", "--shuffle"])


class CompareTests(unittest.TestCase):
    def test_fix_is_improved_when_intervals_do_not_overlap(self):
        rows = {r["name"]: r["change"] for r in snapshot.compare(
            snap(fixed=(60, 40), same=(50, 10), broke=(100, 0), only_before=(1, 1)),
            snap(fixed=(100, 0), same=(48, 12), broke=(70, 30), only_after=(5, 0)))}
        self.assertEqual(rows, {"fixed": "improved", "same": "no significant change", "broke": "worse",
                                "only_before": "not run after", "only_after": "new"})

    def test_few_runs_are_not_called_an_improvement(self):
        self.assertEqual(snapshot.compare(snap(t=(2, 3)), snap(t=(5, 0)))[0]["change"],
                         "no significant change")

    def test_worse_sorts_first_and_markdown_names_both_sides(self):
        text = snapshot.compare_markdown(snap(a=(100, 0), b=(60, 40)), snap(a=(70, 30), b=(100, 0)), "v1", "v2")
        self.assertLess(text.index("| a |"), text.index("| b |"))
        self.assertIn("v1 (failures/runs", text)

    def test_json_round_trip_and_bad_file(self):
        a = analyse(runs_from([[("t", "pass")], [("t", "fail")]]))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")
            snapshot.save_json(snapshot.to_snapshot(a, "x"), path)
            loaded = snapshot.load_json(path)
            self.assertEqual(loaded["tests"]["t"], {"executed": 2, "passes": 1, "fails": 1, "skips": 0})
            with open(path, "w") as fh:
                json.dump([1], fh)
            with self.assertRaises(ValueError):
                snapshot.load_json(path)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "h.sqlite")

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, label, *statuses):
        a = analyse(runs_from([[("t", s), ("u", "pass")] for s in statuses]))
        return history.add(self.db, snapshot.to_snapshot(a, label))

    def test_sessions_accumulate_with_counts(self):
        self.assertEqual(self.add("v1", "pass", "fail"), 1)
        self.assertEqual(self.add("v2", "pass", "pass"), 2)
        rows = history.sessions(self.db)
        self.assertEqual([(r["id"], r["label"], r["flaky"], r["tests"]) for r in rows],
                         [(1, "v1", 1, 2), (2, "v2", 0, 2)])
        self.assertEqual(len(history.sessions(self.db, last=1)), 1)

    def test_one_test_over_time(self):
        self.add("v1", "pass", "fail")
        self.add("v2", "pass", "pass")
        self.assertEqual([(r[0], r[3], r[4]) for r in history.test_history(self.db, "t")], [(1, 2, 1), (2, 2, 0)])
        self.assertIn("50%", history.markdown(self.db, test="t"))
        self.assertIn("No history", history.markdown(self.db, test="missing"))

    def test_empty_database(self):
        self.assertIn("No sessions", history.markdown(self.db))

    def test_compare_by_session_id(self):
        self.add("v1", "pass", "fail", "fail", "pass")
        self.add("v2", *["pass"] * 40)
        self.add("v0", *["fail"] * 40)
        self.assertEqual(snapshot.compare(history.get_snapshot(self.db, 3),
                                          history.get_snapshot(self.db, 2))[0]["change"], "improved")
        with self.assertRaises(ValueError):
            history.get_snapshot(self.db, 99)


class QuarantineTests(unittest.TestCase):
    def analysis(self):
        return analyse(runs_from([[("s.flaky_one", "pass"), ("s.broken", "fail"), ("s.ok", "pass")],
                                  [("s.flaky_one", "fail"), ("s.broken", "fail"), ("s.ok", "pass")]]))

    def test_only_flaky_by_default_and_failing_on_request(self):
        self.assertEqual(quarantine.flaky_names(self.analysis()), ["s.flaky_one"])
        self.assertEqual(quarantine.flaky_names(self.analysis(), True), ["s.broken", "s.flaky_one"])

    def test_list_format(self):
        self.assertEqual(quarantine.render(["a", "b"], "list"), "a\nb\n")

    def test_generated_files_are_valid_python(self):
        for fmt in ("robot", "pytest"):
            compile(quarantine.render(["s.flaky_one"], fmt), fmt, "exec")
        with self.assertRaises(ValueError):
            quarantine.render([], "nope")

    def test_pytest_name_mapping(self):
        namespace = {}
        exec(quarantine.render([], "pytest").split("def pytest_collection")[0].replace("import pytest", ""), namespace)
        self.assertEqual(namespace["_junit_name"]("tests/test_a.py::Cls::test_x[1]"), "tests.test_a.Cls.test_x[1]")
        self.assertEqual(namespace["_junit_name"]("tests/test_a.py::test_y"), "tests.test_a.test_y")

    @unittest.skipUnless(__import__("importlib").util.find_spec("robot"), "needs Robot Framework")
    def test_robot_modifier_really_removes_the_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            suite = os.path.join(tmp, "Demo.robot")
            with open(suite, "w") as fh:
                fh.write("*** Test Cases ***\nKeep\n    Log    a\nDrop\n    Log    b\n")
            mod = os.path.join(tmp, "quarantine.py")
            with open(mod, "w") as fh:
                fh.write(quarantine.render(["Demo.Drop"], "robot"))
            out = os.path.join(tmp, "out.xml")
            subprocess.run([sys.executable, "-m", "robot", "--prerunmodifier", mod, "--output", out,
                            "--log", "NONE", "--report", "NONE", suite], capture_output=True, cwd=tmp)
            from appflake.results import parse_file
            self.assertEqual([r.name for r in parse_file(out)], ["Demo.Keep"])


class CliTests(unittest.TestCase):
    def test_run_writes_json_history_and_quarantine_then_compare_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            j, db, q = (os.path.join(tmp, n) for n in ("a.json", "h.sqlite", "q.txt"))
            cmd = f'"{sys.executable}" "{ROOT}/examples/flaky_demo.py" --out {{out}}'
            self.assertEqual(main(["run", "--cmd", cmd, "-n", "12", "--json", j, "--history", db,
                                   "--label", "first", "--quarantine", q]), 0)
            self.assertIn("demo.test_search_results", open(q).read())
            self.assertEqual(history.sessions(db)[0]["label"], "first")
            self.assertEqual(main(["compare", j, j]), 0)
            self.assertEqual(main(["compare", "--db", db, "1", "1"]), 0)
            self.assertEqual(main(["history", db, "--last", "5"]), 0)
            with self.assertRaises(SystemExit):
                main(["compare", "--db", db, "1", "9"])


if __name__ == "__main__":
    unittest.main()
