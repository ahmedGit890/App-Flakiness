import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .stats import mean_stdev, wilson

_UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_HEX = re.compile(r"0x[0-9a-fA-F]+")
_NUM = re.compile(r"\d+(?:\.\d+)?")


def normalise(message):
    """Reduce an error message to a cause signature, so 'Timeout after 5.2s' and
    'Timeout after 7.9s' group together."""
    first = message.strip().splitlines()[0] if message.strip() else "(no message)"
    first = _UUID.sub("<uuid>", first)
    first = _HEX.sub("<hex>", first)
    first = _NUM.sub("<n>", first)
    return re.sub(r"\s+", " ", first)[:120]


@dataclass
class TestStats:
    name: str
    executed: int = 0
    passes: int = 0
    fails: int = 0
    skips: int = 0
    causes: Counter = field(default_factory=Counter)
    durations: list = field(default_factory=list)
    fail_seeds: list = field(default_factory=list)       # shuffle seeds of the runs where it failed
    prev_fail: Counter = field(default_factory=Counter)  # test that ran just before it, in failing runs
    prev_pass: Counter = field(default_factory=Counter)  # same, in passing runs (shuffled runs only)

    @property
    def order_hint(self):
        """(earlier_test, failing_runs_with_it_before, failing_runs) for a flaky test that failed
        only after the same earlier test in at least 2 shuffled runs and never passed after it;
        None otherwise. A hint of shared state, not proof."""
        if self.verdict != "flaky" or not self.fail_seeds:
            return None
        best = max(((n, p) for p, n in self.prev_fail.items() if n >= 2 and not self.prev_pass[p]),
                   default=None)
        return (best[1], best[0], len(self.fail_seeds)) if best else None

    @property
    def verdict(self):
        if self.executed == 0:
            return "skipped"
        if self.fails == 0:
            return "stable"
        if self.passes == 0:
            return "always_fails"
        return "flaky"

    @property
    def fail_rate(self):
        return self.fails / self.executed if self.executed else math.nan

    @property
    def fail_ci(self):
        lo, hi = wilson(self.passes, self.executed)
        return (1 - hi, 1 - lo)       # interval for the failure rate

    @property
    def duration_cv(self):
        """Coefficient of variation of the duration: stdev / mean (nan when the mean is 0)."""
        m, s = mean_stdev(self.durations)
        return s / m if m and not math.isnan(m) else math.nan


@dataclass
class Analysis:
    total_runs: int
    infra_failures: int
    tests: list
    shuffled: bool = False


_ORDER = {"flaky": 0, "always_fails": 1, "stable": 2, "skipped": 3}


def analyse(runs):
    """Per-test statistics over all runs. Runs with no usable results are counted as
    infrastructure failures and are not blamed on any test."""
    by_name = {}
    infra = 0
    shuffled = False
    for run in runs:
        if run.problem:
            infra += 1
            continue
        shuffled = shuffled or run.seed is not None
        for pos, r in enumerate(run.results):
            s = by_name.setdefault(r.name, TestStats(r.name))
            if r.status == "skip":
                s.skips += 1
                continue
            s.executed += 1
            s.durations.append(r.duration)
            prev = run.results[pos - 1].name if pos else "(first test)"
            if r.status == "pass":
                s.passes += 1
                if run.seed is not None:
                    s.prev_pass[prev] += 1
            else:
                s.fails += 1
                s.causes[normalise(r.message)] += 1
                if run.seed is not None:
                    s.fail_seeds.append(run.seed)
                    s.prev_fail[prev] += 1
    tests = sorted(by_name.values(),
                   key=lambda s: (_ORDER[s.verdict], -s.fail_rate if s.executed else 0, s.name))
    return Analysis(len(runs), infra, tests, shuffled)
