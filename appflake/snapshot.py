"""A saved, comparable summary of one analysis: per-test counts only. Used by --json, the history
database and the compare command."""
import datetime
import json
import math

from .stats import wilson


def to_snapshot(analysis, label=""):
    return {
        "version": 1,
        "label": label,
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "total_runs": analysis.total_runs,
        "infra_failures": analysis.infra_failures,
        "tests": {t.name: {"executed": t.executed, "passes": t.passes, "fails": t.fails, "skips": t.skips}
                  for t in analysis.tests},
    }


def save_json(snapshot, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(snapshot, fh, indent=2)


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        snap = json.load(fh)
    if not isinstance(snap, dict) or "tests" not in snap:
        raise ValueError(f"{path} is not an appflake snapshot (write one with --json)")
    return snap


def verdict(entry):
    if entry["executed"] == 0:
        return "skipped"
    if entry["fails"] == 0:
        return "stable"
    if entry["passes"] == 0:
        return "always_fails"
    return "flaky"


def _fail_ci(entry):
    lo, hi = wilson(entry["passes"], entry["executed"])
    return (1 - hi, 1 - lo)


def _rate(entry):
    return entry["fails"] / entry["executed"] if entry["executed"] else math.nan


def compare(before, after):
    """One row per test in either snapshot. A change counts as improved or worse only when the
    95% failure-rate intervals do not overlap; otherwise it is within what chance can explain."""
    rows = []
    for name in sorted(set(before["tests"]) | set(after["tests"])):
        b, a = before["tests"].get(name), after["tests"].get(name)
        if b is None or not a or not a["executed"]:
            change = "new" if b is None else "not run after"
        elif not b["executed"]:
            change = "new"
        else:
            (b_lo, b_hi), (a_lo, a_hi) = _fail_ci(b), _fail_ci(a)
            change = "improved" if a_hi < b_lo else "worse" if a_lo > b_hi else (
                "no significant change")
        rows.append({"name": name, "before": b, "after": a, "change": change})
    order = {"worse": 0, "improved": 1, "new": 2, "not run after": 3, "no significant change": 4}
    rows.sort(key=lambda r: (order[r["change"]], r["name"]))
    return rows


def _cell(entry):
    if not entry or not entry["executed"]:
        return "-"
    lo, hi = _fail_ci(entry)
    return (f"{verdict(entry)} {entry['fails']}/{entry['executed']} "
            f"({lo * 100:.0f}% to {hi * 100:.0f}%)")


def compare_markdown(before, after, before_name="before", after_name="after"):
    rows = compare(before, after)
    count = lambda c: sum(r["change"] == c for r in rows)  # noqa: E731
    lines = ["# Comparison", "",
             f"{before_name}: {before['total_runs']} runs. {after_name}: {after['total_runs']} runs.",
             f"{count('improved')} improved, {count('worse')} worse, {count('new')} new, "
             f"{count('no significant change')} without a significant change.", "",
             f"| Test | {before_name} (failures/runs, 95% interval) | {after_name} | Change |",
             "|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['name']} | {_cell(r['before'])} | {_cell(r['after'])} | {r['change']} |")
    lines += ["", "- improved/worse: the 95% failure-rate intervals of the two reports do not overlap.",
              "- A test that shows no failures after the change is only proven fixed if enough runs "
              "were made: see the runs-needed note in the flake report."]
    return "\n".join(lines) + "\n"
