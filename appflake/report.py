import math

from .stats import runs_needed


def _pct(x):
    return "n/a" if math.isnan(x) else f"{x * 100:.0f}%"


def markdown(analysis, title="Flakiness report"):
    a = analysis
    flaky = [t for t in a.tests if t.verdict == "flaky"]
    always = [t for t in a.tests if t.verdict == "always_fails"]
    lines = [f"# {title}", "",
             f"{a.total_runs} runs; {a.infra_failures} produced no usable results "
             f"(infrastructure problems, not counted against any test).",
             f"{len(a.tests)} tests: {len(flaky)} flaky, {len(always)} always failing, "
             f"{sum(t.verdict == 'stable' for t in a.tests)} stable.", "",
             "| Test | Verdict | Runs | Fail rate | 95% interval | Duration CV |",
             "|---|---|---|---|---|---|"]
    for t in a.tests:
        lo, hi = t.fail_ci
        lines.append(f"| {t.name} | {t.verdict} | {t.executed} | {_pct(t.fail_rate)} | "
                     f"{_pct(lo)} to {_pct(hi)} | {_pct(t.duration_cv)} |")
    shown = [t for t in a.tests if t.causes]
    if shown:
        lines += ["", "## Failure causes", ""]
        for t in shown:
            lines.append(f"**{t.name}**")
            for cause, count in t.causes.most_common():
                lines.append(f"- {count}x `{cause}`")
            lines.append("")
    if a.shuffled and flaky:
        lines += ["## Order dependence (shuffled runs)", ""]
        for t in flaky:
            hint = t.order_hint
            seeds = ", ".join(str(x) for x in sorted(t.fail_seeds)[:10])
            line = f"- **{t.name}** failed with seeds {seeds}" + (" ..." if len(t.fail_seeds) > 10 else "")
            if hint:
                line += (f". It failed right after `{hint[0]}` in {hint[1]} of {hint[2]} failing runs "
                         "and never passed after it: likely shared state with that test.")
            lines.append(line)
        lines.append("")
    lines += ["## How to read this", "",
              "- A test is flaky if it both passed and failed across identical runs.",
              "- A stable verdict only means no failure was seen. A test failing 5% of the time "
              f"needs about {runs_needed(0.05)} runs to be caught with 95% confidence "
              f"({runs_needed(0.10)} runs for 10%, {runs_needed(0.01)} for 1%).",
              "- Duration CV is the standard deviation divided by the mean; large values mean "
              "unstable timing, a common cause of flakiness.",
              "- With --shuffle the test order differs per run; re-run a failing seed to reproduce it.",
              "- Runs are repeated on the same machine and build; this finds flakiness, "
              "not its root cause."]
    return "\n".join(lines) + "\n"
