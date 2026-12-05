"""Keep every analysis in a small SQLite file so flakiness can be followed over time."""
import json
import sqlite3

from .snapshot import verdict

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, label TEXT,
  total_runs INTEGER, infra_failures INTEGER);
CREATE TABLE IF NOT EXISTS tests (
  session_id INTEGER REFERENCES sessions(id), name TEXT,
  executed INTEGER, passes INTEGER, fails INTEGER, skips INTEGER);
CREATE INDEX IF NOT EXISTS tests_name ON tests(name);
"""


def _connect(path):
    db = sqlite3.connect(path)
    db.executescript(_SCHEMA)
    return db


def add(path, snapshot):
    """Store a snapshot, return its session id."""
    db = _connect(path)
    try:
        with db:
            cur = db.execute("INSERT INTO sessions (created, label, total_runs, infra_failures) VALUES (?,?,?,?)",
                             (snapshot["created"], snapshot.get("label", ""), snapshot["total_runs"],
                              snapshot["infra_failures"]))
            sid = cur.lastrowid
            db.executemany("INSERT INTO tests VALUES (?,?,?,?,?,?)",
                           [(sid, n, e["executed"], e["passes"], e["fails"], e["skips"])
                            for n, e in snapshot["tests"].items()])
        return sid
    finally:
        db.close()


def sessions(path, last=None):
    """Sessions oldest first, with how many tests were flaky / always failing in each."""
    db = _connect(path)
    try:
        out = []
        for sid, created, label, runs, infra in db.execute(
                "SELECT id, created, label, total_runs, infra_failures FROM sessions ORDER BY id"):
            verdicts = [verdict({"executed": e, "passes": p, "fails": f, "skips": s}) for e, p, f, s in
                        db.execute("SELECT executed, passes, fails, skips FROM tests WHERE session_id=?", (sid,))]
            out.append({"id": sid, "created": created, "label": label, "runs": runs, "infra": infra,
                        "tests": len(verdicts), "flaky": verdicts.count("flaky"),
                        "always_fails": verdicts.count("always_fails")})
        return out[-last:] if last else out
    finally:
        db.close()


def test_history(path, name):
    """Rows (session id, created, label, executed, fails) for one test, oldest first."""
    db = _connect(path)
    try:
        return db.execute("SELECT s.id, s.created, s.label, t.executed, t.fails FROM tests t "
                          "JOIN sessions s ON s.id = t.session_id WHERE t.name = ? ORDER BY s.id",
                          (name,)).fetchall()
    finally:
        db.close()


def get_snapshot(path, session_id):
    db = _connect(path)
    try:
        row = db.execute("SELECT created, label, total_runs, infra_failures FROM sessions WHERE id=?",
                         (session_id,)).fetchone()
        if row is None:
            raise ValueError(f"no session {session_id} in {path}")
        tests = {n: {"executed": e, "passes": p, "fails": f, "skips": s} for n, e, p, f, s in db.execute(
            "SELECT name, executed, passes, fails, skips FROM tests WHERE session_id=?", (session_id,))}
        return {"version": 1, "created": row[0], "label": row[1], "total_runs": row[2],
                "infra_failures": row[3], "tests": tests}
    finally:
        db.close()


def markdown(path, last=None, test=None):
    if test:
        rows = test_history(path, test)
        if not rows:
            return f"No history for test `{test}` in {path}.\n"
        lines = [f"# History of `{test}`", "", "| Session | When | Label | Failures/runs | Fail rate |",
                 "|---|---|---|---|---|"]
        for sid, created, label, executed, fails in rows[-last:] if last else rows:
            rate = f"{fails / executed * 100:.0f}%" if executed else "n/a"
            lines.append(f"| {sid} | {created} | {label} | {fails}/{executed} | {rate} |")
        return "\n".join(lines) + "\n"
    rows = sessions(path, last)
    if not rows:
        return f"No sessions stored in {path} yet (add some with --history).\n"
    lines = ["# Flakiness history", "", "| Session | When | Label | Runs | Tests | Flaky | Always failing |",
             "|---|---|---|---|---|---|---|"]
    for s in rows:
        lines.append(f"| {s['id']} | {s['created']} | {s['label']} | {s['runs']} | {s['tests']} | "
                     f"{s['flaky']} | {s['always_fails']} |")
    return "\n".join(lines) + "\n"
