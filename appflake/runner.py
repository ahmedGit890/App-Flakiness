"""Run any test command repeatedly. The command must write a result file to the path given
by {out}; appflake does not care which tool produced it."""
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass, field

from .results import parse_file


@dataclass
class Run:
    index: int
    returncode: object            # int, or None on timeout
    seconds: float
    results: list = field(default_factory=list)
    problem: str = ""             # non-empty when the run produced no usable results (infrastructure failure)
    seed: object = None           # shuffle seed given to this run ({seed} / APPFLAKE_SEED), None if not shuffled


def run_once(cmd, index, fmt="auto", timeout=600, cwd=None, seed=None):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "result.xml")
        full = cmd.replace("{out}", '"%s"' % out)
        env = dict(os.environ, APPFLAKE_RUN=str(index))
        if seed is not None:
            full = full.replace("{seed}", str(seed))
            env["APPFLAKE_SEED"] = str(seed)
        start = time.time()
        returncode, problem = None, ""
        try:
            proc = subprocess.run(full, shell=True, capture_output=True, text=True,
                                  timeout=timeout, cwd=cwd, env=env)
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            problem = f"timed out after {timeout}s"
        seconds = time.time() - start
        results = []
        if not problem:
            if not os.path.exists(out):
                problem = "no result file written to {out}"
            else:
                try:
                    results = parse_file(out, fmt)
                    if not results:
                        problem = "result file contained no test cases"
                except Exception as exc:  # noqa: BLE001 - a bad file is an infrastructure problem
                    problem = f"could not parse result file: {type(exc).__name__}"
        return Run(index, returncode, seconds, results, problem, seed)


def collect(cmd, n, fmt="auto", timeout=600, cwd=None, on_run=None, shuffle_seed=None):
    """shuffle_seed: None for normal runs; an int makes run i use seed shuffle_seed + i, so each run
    can shuffle the test order differently and a failing order can be reproduced from its seed."""
    runs = []
    for i in range(1, n + 1):
        seed = None if shuffle_seed is None else shuffle_seed + i
        run = run_once(cmd, i, fmt, timeout, cwd, seed)
        runs.append(run)
        if on_run:
            on_run(run)
    return runs
