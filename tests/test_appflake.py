import math
import os
import sys
import tempfile
import unittest

from appflake.analysis import analyse, normalise
from appflake.report import markdown
from appflake.results import TestResult, parse_file
from appflake.runner import Run, collect, run_once
from appflake.stats import mean_stdev, runs_needed, wilson

JUNIT = """<testsuite name="s">
  <testcase classname="a.B" name="ok" time="0.5"/>
  <testcase classname="a.B" name="bad" time="1.0"><failure message="boom 42">trace</failure></testcase>
  <testcase classname="a.B" name="err" time="0.1"><error>crashed</error></testcase>
  <testcase classname="a.B" name="skip" time="0"><skipped/></testcase>
</testsuite>"""

ROBOT = """<robot><suite name="Top"><suite name="Login">
  <test name="Works"><status status="PASS" elapsed="1.5"/></test>
  <test name="Breaks"><status status="FAIL" elapsed="2.0">Element not found</status></test>
  <test name="Later"><status status="SKIP" elapsed="0"/></test>
</suite></suite></robot>"""


def write(text):
    handle, path = tempfile.mkstemp(suffix=".xml")
    with os.fdopen(handle, "w") as fh:
        fh.write(text)
    return path


def run_with(*results):
    return Run(1, 0, 0.0, list(results))


class ParseTests(unittest.TestCase):
    def test_junit_statuses_and_names(self):
        results = {r.name: r for r in parse_file(write(JUNIT))}
        self.assertEqual(results["a.B.ok"].status, "pass")
        self.assertEqual(results["a.B.bad"].status, "fail")
        self.assertEqual(results["a.B.bad"].message, "boom 42")
        self.assertEqual(results["a.B.err"].status, "fail")      # an error counts as a failure
        self.assertEqual(results["a.B.err"].message, "crashed")  # message falls back to the element text
        self.assertEqual(results["a.B.skip"].status, "skip")
        self.assertEqual(results["a.B.ok"].duration, 0.5)

    def test_robot_nested_suites(self):
        results = {r.name: r for r in parse_file(write(ROBOT))}
        self.assertEqual(set(results), {"Top.Login.Works", "Top.Login.Breaks", "Top.Login.Later"})
        self.assertEqual(results["Top.Login.Breaks"].message, "Element not found")
        self.assertEqual(results["Top.Login.Later"].status, "skip")
        self.assertEqual(results["Top.Login.Works"].duration, 1.5)

    def test_auto_detects_robot_and_junit(self):
        self.assertEqual(len(parse_file(write(ROBOT))), 3)
        self.assertEqual(len(parse_file(write(JUNIT))), 4)

    def test_unknown_format_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_file(write(JUNIT), fmt="nope")


class StatsTests(unittest.TestCase):
    def test_wilson_contains_the_observed_rate(self):
        lo, hi = wilson(7, 10)
        self.assertLess(lo, 0.7)
        self.assertGreater(hi, 0.7)

    def test_wilson_never_leaves_zero_to_one(self):
        for passes in (0, 5, 10):
            lo, hi = wilson(passes, 10)
            self.assertTrue(0.0 <= lo <= hi <= 1.0)

    def test_wilson_narrows_with_more_runs(self):
        a = wilson(5, 10)
        b = wilson(50, 100)
        self.assertLess(b[1] - b[0], a[1] - a[0])

    def test_wilson_no_runs_is_nan(self):
        self.assertTrue(math.isnan(wilson(0, 0)[0]))

    def test_runs_needed_known_values(self):
        self.assertEqual(runs_needed(0.05), 59)   # ln(0.05)/ln(0.95) = 58.4
        self.assertEqual(runs_needed(0.5), 5)

    def test_runs_needed_really_reaches_the_confidence(self):
        for p in (0.01, 0.05, 0.2):
            n = runs_needed(p)
            self.assertGreaterEqual(1 - (1 - p) ** n, 0.95)
            self.assertLess(1 - (1 - p) ** (n - 1), 0.95)   # and one run fewer would not

    def test_runs_needed_rejects_impossible_rates(self):
        for bad in (0, 1, -0.1, 1.5):
            with self.assertRaises(ValueError):
                runs_needed(bad)

    def test_mean_stdev(self):
        m, s = mean_stdev([2, 4, 4, 4, 5, 5, 7, 9])
        self.assertAlmostEqual(m, 5.0)
        self.assertAlmostEqual(s, 2.138, places=3)
        self.assertEqual(mean_stdev([3.0]), (3.0, 0.0))


class NormaliseTests(unittest.TestCase):
    def test_numbers_are_masked_so_causes_group(self):
        self.assertEqual(normalise("Timeout after 5.2s"), normalise("Timeout after 7.9s"))

    def test_hex_and_uuid_are_masked(self):
        self.assertEqual(normalise("element 0x1f3a gone"), normalise("element 0x99ff gone"))
        self.assertEqual(normalise("id 123e4567-e89b-12d3-a456-426614174000 missing"),
                         normalise("id 00000000-0000-0000-0000-000000000000 missing"))

    def test_only_first_line_is_used(self):
        self.assertEqual(normalise("first\nsecond"), "first")

    def test_different_causes_stay_different(self):
        self.assertNotEqual(normalise("Timeout"), normalise("Stale element"))

    def test_empty_message(self):
        self.assertEqual(normalise("   "), "(no message)")


class AnalysisTests(unittest.TestCase):
    def runs(self, pattern):
        """pattern: list of statuses for one test across runs."""
        return [run_with(TestResult("t", s, "Timeout after %d s" % i if s == "fail" else "", 1.0))
                for i, s in enumerate(pattern)]

    def only(self, pattern):
        return analyse(self.runs(pattern)).tests[0]

    def test_verdicts(self):
        self.assertEqual(self.only(["pass"] * 5).verdict, "stable")
        self.assertEqual(self.only(["fail"] * 5).verdict, "always_fails")
        self.assertEqual(self.only(["pass", "fail", "pass"]).verdict, "flaky")
        self.assertEqual(self.only(["skip", "skip"]).verdict, "skipped")

    def test_counts_and_rate(self):
        t = self.only(["pass", "fail", "pass", "fail", "fail"])
        self.assertEqual((t.executed, t.passes, t.fails), (5, 2, 3))
        self.assertAlmostEqual(t.fail_rate, 0.6)

    def test_failure_interval_contains_the_rate(self):
        t = self.only(["pass", "fail", "pass", "fail", "fail"])
        lo, hi = t.fail_ci
        self.assertLess(lo, t.fail_rate)
        self.assertGreater(hi, t.fail_rate)

    def test_skips_do_not_count_as_runs(self):
        t = self.only(["pass", "skip", "fail"])
        self.assertEqual(t.executed, 2)
        self.assertEqual(t.skips, 1)

    def test_similar_failures_group_into_one_cause(self):
        t = self.only(["fail", "fail", "pass", "fail"])
        self.assertEqual(len(t.causes), 1)
        self.assertEqual(sum(t.causes.values()), 3)

    def test_infrastructure_failures_are_not_blamed_on_tests(self):
        runs = self.runs(["pass", "pass"]) + [Run(3, 1, 0.0, [], "no result file")]
        a = analyse(runs)
        self.assertEqual(a.infra_failures, 1)
        self.assertEqual(a.tests[0].verdict, "stable")
        self.assertEqual(a.tests[0].executed, 2)

    def test_flaky_tests_sort_first(self):
        runs = [run_with(TestResult("a_stable", "pass"), TestResult("z_flaky", "pass")),
                run_with(TestResult("a_stable", "pass"), TestResult("z_flaky", "fail", "x"))]
        self.assertEqual([t.name for t in analyse(runs).tests], ["z_flaky", "a_stable"])

    def test_duration_cv_is_zero_for_constant_durations_and_nan_for_zero_mean(self):
        self.assertEqual(self.only(["pass", "pass"]).duration_cv, 0.0)
        zero = analyse([run_with(TestResult("t", "pass", "", 0.0))]).tests[0]
        self.assertTrue(math.isnan(zero.duration_cv))

    def test_empty_input(self):
        a = analyse([])
        self.assertEqual((a.total_runs, a.infra_failures, a.tests), (0, 0, []))


class RunnerTests(unittest.TestCase):
    demo = os.path.join(os.path.dirname(__file__), "..", "examples", "flaky_demo.py")

    def cmd(self):
        return '"%s" "%s" --out {out}' % (sys.executable, self.demo)

    def test_command_that_writes_no_file_is_an_infrastructure_problem(self):
        run = run_once('"%s" -c "pass"' % sys.executable, 1)
        self.assertIn("no result file", run.problem)
        self.assertEqual(run.results, [])

    def test_unparseable_file_is_an_infrastructure_problem(self):
        run = run_once('"%s" -c "open(r\'{out}\', \'w\').write(\'not xml\')"' % sys.executable, 1)
        self.assertIn("could not parse", run.problem)

    def test_timeout_is_reported(self):
        run = run_once('"%s" -c "import time; time.sleep(5)"' % sys.executable, 1, timeout=1)
        self.assertIn("timed out", run.problem)

    def test_demo_run_returns_four_tests(self):
        run = run_once(self.cmd(), 1)
        self.assertEqual(run.problem, "")
        self.assertEqual(len(run.results), 4)

    def test_run_index_changes_the_outcome_but_is_repeatable(self):
        def outcome(i):
            return [r.status for r in run_once(self.cmd(), i).results]
        self.assertEqual(outcome(3), outcome(3))
        self.assertTrue(any(outcome(i) != outcome(1) for i in range(2, 12)))

    def test_recovers_known_flake_rates(self):
        # The demo's tests fail with probability 0, 1, 0.30 and 0.08. With 40 runs the
        # estimates should land near them and the verdicts must match.
        a = analyse(collect(self.cmd(), 40))
        got = {t.name.split(".")[-1]: t for t in a.tests}
        self.assertEqual(got["test_login"].verdict, "stable")
        self.assertEqual(got["test_checkout_total"].verdict, "always_fails")
        self.assertEqual(got["test_search_results"].verdict, "flaky")
        self.assertAlmostEqual(got["test_search_results"].fail_rate, 0.30, delta=0.15)
        lo, hi = got["test_search_results"].fail_ci
        self.assertTrue(lo <= 0.30 <= hi)  # true rate inside the interval for this fixed seed
        self.assertEqual(a.infra_failures, 0)


class ReportTests(unittest.TestCase):
    def test_report_lists_every_test_and_cause(self):
        runs = [run_with(TestResult("t1", "fail", "Timeout 5"), TestResult("t2", "pass")),
                run_with(TestResult("t1", "pass"), TestResult("t2", "pass"))]
        text = markdown(analyse(runs))
        self.assertIn("| t1 | flaky |", text)
        self.assertIn("| t2 | stable |", text)
        self.assertIn("Timeout <n>", text)
        self.assertIn("59 runs", text)       # the detection-power note

    def test_report_handles_no_tests(self):
        self.assertIn("0 tests", markdown(analyse([])))


if __name__ == "__main__":
    unittest.main()
