"""Locator stability analysis. Pure functions over page snapshots, so they are testable
without a browser. A snapshot is a list of element dicts:
    {"tag", "path", "id", "attrs": {...}, "text", "interactive"}
taken from the same page on separate loads."""
import math
from collections import Counter, defaultdict

from .analysis import normalise
from .stats import wilson

TESTID_ATTRS = ("data-testid", "data-test", "data-qa", "data-cy")
# Most preferred first: used to name the best surviving locator for each element.
PREFERENCE = ("testid", "id", "aria_label", "name", "text", "path")
TEXT_TAGS = ("a", "button")


def keys_for(el):
    """The candidate locator values for one element, by strategy."""
    attrs = el.get("attrs", {})
    keys = {}
    if el.get("id"):
        keys["id"] = el["id"]
    if attrs.get("name"):
        keys["name"] = attrs["name"]
    for a in TESTID_ATTRS:
        if attrs.get(a):
            keys["testid"] = attrs[a]
            break
    if attrs.get("aria-label"):
        keys["aria_label"] = attrs["aria-label"]
    if el.get("tag") in TEXT_TAGS and el.get("text"):
        keys["text"] = el["text"]
    if el.get("path"):
        keys["path"] = el["path"]
    return keys


def _index(snapshot):
    """(strategy, value, tag) -> how many elements in this snapshot have that locator."""
    counts = Counter()
    for el in snapshot:
        for strategy, value in keys_for(el).items():
            counts[(strategy, value, el["tag"])] += 1
    return counts


def analyse_snapshots(snapshots):
    """Compare later snapshots against the first. For each strategy, how many interactive
    elements can be found again, uniquely, in every other load."""
    if len(snapshots) < 2:
        raise ValueError("need at least two snapshots to compare")
    ref, others = snapshots[0], [_index(s) for s in snapshots[1:]]
    ref_index = _index(ref)
    interactive = [el for el in ref if el.get("interactive")]

    def survives(strategy, value, tag):
        if ref_index[(strategy, value, tag)] != 1:
            return False
        return all(idx[(strategy, value, tag)] == 1 for idx in others)

    strategies = {}
    best = Counter()
    for strategy in PREFERENCE:
        with_key = [el for el in interactive if strategy in keys_for(el)]
        survived = sum(survives(strategy, keys_for(el)[strategy], el["tag"]) for el in with_key)
        lo, hi = wilson(survived, len(with_key))
        strategies[strategy] = {"have": len(with_key), "survived": survived,
                                "coverage": len(with_key) / len(interactive) if interactive else math.nan,
                                "survival": survived / len(with_key) if with_key else math.nan,
                                "ci": (lo, hi)}
    for el in interactive:
        keys = keys_for(el)
        winner = next((s for s in PREFERENCE if s in keys and survives(s, keys[s], el["tag"])), "none")
        best[winner] += 1

    # ids that are not present in every load: group by shape to expose generated ids
    id_sets = [{e["id"] for e in s if e.get("id")} for s in snapshots]
    stable_ids = set.intersection(*id_sets)
    seen = set().union(*id_sets)
    patterns = defaultdict(set)
    for value in seen - stable_ids:
        patterns[normalise(value)].add(value)
    dynamic = sorted(((p, len(v), sorted(v)[:2]) for p, v in patterns.items()),
                     key=lambda x: (-x[1], x[0]))
    return {"snapshots": len(snapshots), "interactive": len(interactive), "strategies": strategies,
            "best": dict(best), "ids_total": len(seen), "ids_stable": len(stable_ids),
            "dynamic_ids": dynamic}


def _pct(x):
    return "n/a" if math.isnan(x) else f"{x * 100:.0f}%"


def markdown(report, title="Locator stability report", url=None):
    r = report
    lines = [f"# {title}", ""]
    if url:
        lines += [f"Page: {url}", ""]
    lines += [f"{r['snapshots']} loads compared with the first. {r['interactive']} interactive elements; "
              f"{r['ids_stable']} of {r['ids_total']} element ids appeared in every load.", "",
              "| Locator strategy | Elements that have it | Findable again in every load | 95% interval |",
              "|---|---|---|---|"]
    for name in PREFERENCE:
        s = r["strategies"][name]
        lo, hi = s["ci"]
        lines.append(f"| {name} | {s['have']} ({_pct(s['coverage'])}) | "
                     f"{s['survived']} ({_pct(s['survival'])}) | {_pct(lo)} to {_pct(hi)} |")
    total = max(r["interactive"], 1)
    lines += ["", "## Best surviving locator per element", ""]
    for name in PREFERENCE + ("none",):
        n = r["best"].get(name, 0)
        if n:
            lines.append(f"- {name}: {n} ({n * 100 // total}%)")
    if r["dynamic_ids"]:
        lines += ["", "## Generated ids (changed between loads)", "",
                  "| Pattern | Distinct values | Examples |", "|---|---|---|"]
        for pattern, count, examples in r["dynamic_ids"][:15]:
            lines.append(f"| `{pattern}` | {count} | {', '.join('`%s`' % e for e in examples)} |")
    lines += ["", "## How to read this", "",
              "- \"Findable again\" means the same strategy and value matched exactly one element "
              "of the same tag in every load. It does not prove it is the *same* element.",
              "- The path strategy only looks stable on pages whose structure does not change.",
              "- Only repeated loads of one page in one state are compared. Releases, user roles "
              "and data changes are not simulated."]
    return "\n".join(lines) + "\n"
