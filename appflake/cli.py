import argparse
import sys

from .analysis import analyse
from .report import markdown
from .results import parse_file
from .runner import Run, collect


def _outputs(parser):
    parser.add_argument("--json", default=None, help="save the per-test counts here (for the compare command)")
    parser.add_argument("--history", default=None, metavar="DB", help="also store this analysis in a SQLite file")
    parser.add_argument("--label", default="", help="a name for this analysis in the history (e.g. a commit)")
    parser.add_argument("--quarantine", default=None, metavar="FILE", help="write the flaky tests here")
    parser.add_argument("--quarantine-format", choices=["list", "robot", "pytest"], default="list",
                        help="list: names; robot: a --prerunmodifier file; pytest: a conftest.py")
    parser.add_argument("--quarantine-include-failing", action="store_true",
                        help="also quarantine tests that always fail")


def _save_outputs(args, analysis):
    from . import history, quarantine, snapshot
    snap = snapshot.to_snapshot(analysis, args.label)
    if args.json:
        snapshot.save_json(snap, args.json)
    if args.history:
        print(f"stored in {args.history} as session {history.add(args.history, snap)}", file=sys.stderr)
    if args.quarantine:
        names = quarantine.flaky_names(analysis, args.quarantine_include_failing)
        with open(args.quarantine, "w", encoding="utf-8") as fh:
            fh.write(quarantine.render(names, args.quarantine_format))
        print(f"{len(names)} test(s) written to {args.quarantine}", file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="appflake", description="Find flaky tests by repeating a test run.")
    sub = ap.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run a test command N times and analyse the results")
    r.add_argument("--cmd", required=True,
                   help='test command; use {out} for the result file path, e.g. "pytest --junitxml={out}"')
    r.add_argument("-n", type=int, default=20, help="number of runs (default 20)")
    r.add_argument("--format", choices=["auto", "junit", "robot"], default="auto")
    r.add_argument("--timeout", type=int, default=600, help="seconds per run")
    r.add_argument("--cwd", default=None)
    r.add_argument("--report", default=None, help="write the markdown report here")
    r.add_argument("--shuffle", action="store_true",
                   help="give every run a different seed: put {seed} in --cmd where your tool takes one "
                        '(robot --randomize all:{seed}, pytest --random-order-seed={seed})')
    r.add_argument("--seed", type=int, default=0, help="run i uses seed SEED+i with --shuffle (default 0)")
    _outputs(r)

    a = sub.add_parser("analyze", help="analyse existing result files (one file per run)")
    a.add_argument("files", nargs="+")
    a.add_argument("--format", choices=["auto", "junit", "robot"], default="auto")
    a.add_argument("--report", default=None)
    _outputs(a)

    cmp_ = sub.add_parser("compare", help="compare two saved reports (before and after a fix)")
    cmp_.add_argument("before", help="a --json file, or a session id with --db")
    cmp_.add_argument("after", help="a --json file, or a session id with --db")
    cmp_.add_argument("--db", default=None, help="history database the ids refer to")
    cmp_.add_argument("--report", default=None)

    hist = sub.add_parser("history", help="show stored sessions, or one test's failure rate over time")
    hist.add_argument("db", help="history database written with --history")
    hist.add_argument("--test", default=None, help="show only this test (name as in the report)")
    hist.add_argument("--last", type=int, default=None, help="only the last N rows")

    loc = sub.add_parser("locators", help="reload a page and report which locators stay stable")
    loc.add_argument("url")
    loc.add_argument("-n", type=int, default=10, help="number of page loads (default 10)")
    loc.add_argument("--settle", type=float, default=1.0, help="seconds to wait after load")
    loc.add_argument("--ready-js", default=None, help='JavaScript ("return <condition>") that must be truthy before a snapshot')
    loc.add_argument("--report", default=None)

    h = sub.add_parser("har", help="reverse engineer an API from a HAR file: inventory, OpenAPI, generated tests")
    h.add_argument("file", help="HAR file exported from browser dev tools (it may hold secrets: do not share it)")
    h.add_argument("--host", default=None, help="only this host (required when the HAR has several API hosts)")
    h.add_argument("--report", default=None, help="write the endpoint inventory (markdown) here")
    h.add_argument("--openapi", default=None, help="write an OpenAPI 3 JSON document here")
    h.add_argument("--tests", default=None, help="write a generated GET-only test file here")

    args = ap.parse_args(argv)
    if args.command == "history":
        from . import history
        print(history.markdown(args.db, args.last, args.test))
        return 0
    if args.command == "compare":
        from . import history, snapshot
        try:
            if args.db:
                before, after = (history.get_snapshot(args.db, int(x)) for x in (args.before, args.after))
            else:
                before, after = snapshot.load_json(args.before), snapshot.load_json(args.after)
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        text = snapshot.compare_markdown(before, after, args.before, args.after)
        if args.report:
            with open(args.report, "w", encoding="utf-8") as fh:
                fh.write(text)
        print(text)
        return 0
    if args.command == "har":
        import json
        from .endpoints import group, inventory_markdown, openapi
        from .har import load_calls
        from .testgen import generate
        with open(args.file, encoding="utf-8") as fh:
            calls = load_calls(json.load(fh), hosts=[args.host] if args.host else None)
        if not calls:
            ap.error("no JSON API calls found (check --host, and that the HAR includes response bodies)")
        endpoints = group(calls)
        hosts = sorted({e.host for e in endpoints})
        if (args.openapi or args.tests) and len(hosts) > 1:
            ap.error("several hosts found (%s): pick one with --host" % ", ".join(hosts))
        text = inventory_markdown(endpoints)
        if args.report:
            with open(args.report, "w", encoding="utf-8") as fh:
                fh.write(text)
        if args.openapi:
            with open(args.openapi, "w", encoding="utf-8") as fh:
                json.dump(openapi(endpoints, hosts[0]), fh, indent=2)
        if args.tests:
            with open(args.tests, "w", encoding="utf-8") as fh:
                fh.write(generate(endpoints, hosts[0]))
        print(text)
        return 0
    if args.command == "locators":
        from . import locators
        from .browser import take_snapshots
        if args.n < 2:
            ap.error("-n must be at least 2")
        text = locators.markdown(locators.analyse_snapshots(
            take_snapshots(args.url, args.n, args.settle, args.ready_js)), url=args.url)
        if args.report:
            with open(args.report, "w", encoding="utf-8") as fh:
                fh.write(text)
        print(text)
        return 0
    if args.command == "run":
        if args.n < 1:
            ap.error("-n must be at least 1")
        if args.shuffle and "{seed}" not in args.cmd:
            ap.error("--shuffle needs {seed} in --cmd, e.g. robot --randomize all:{seed} ...")
        runs = collect(args.cmd, args.n, args.format, args.timeout, args.cwd,
                       shuffle_seed=args.seed if args.shuffle else None,
                       on_run=lambda run: print(f"run {run.index}/{args.n}: "
                                                f"{run.problem or 'ok'} ({run.seconds:.1f}s)", file=sys.stderr))
    else:
        runs = []
        for i, path in enumerate(args.files, 1):
            try:
                runs.append(Run(i, None, 0.0, parse_file(path, args.format)))
            except Exception as exc:  # noqa: BLE001
                runs.append(Run(i, None, 0.0, [], f"could not read {path}: {type(exc).__name__}"))
    analysis = analyse(runs)
    text = markdown(analysis)
    _save_outputs(args, analysis)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
