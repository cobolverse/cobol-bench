"""Optional Linux hardware counters, deliberately collected in a separate run."""
import csv
import os
import math
import shutil
import tempfile

EVENTS = ("cycles", "instructions", "branches", "branch-misses",
          "cache-references", "cache-misses", "context-switches", "cpu-migrations")


def parse_stat(text):
    counters = {event: None for event in EVENTS}
    for row in csv.reader(text.splitlines(), delimiter=";"):
        if len(row) < 3 or row[2].strip() not in counters:
            continue
        try:
            value = float(row[0])
            if math.isfinite(value) and value >= 0:
                counters[row[2].strip()] = int(value) if value.is_integer() else value
        except (ValueError, OverflowError):
            pass
    return counters


def measure(cmd, cwd, env, timeout, run_once):
    """Never conflate perf-instrumented wall time with the clean benchmark."""
    perf = shutil.which("perf")
    if not perf:
        return {"status": "unavailable", "reason": "perf not installed"}
    with tempfile.TemporaryDirectory(prefix="cobench-perf-") as d:
        path = os.path.join(d, "stats")
        wrapped = [perf, "stat", "--no-big-num", "-x", ";", "-e",
                   ",".join(EVENTS), "-o", path, "--", *cmd]
        run = run_once(wrapped, cwd, dict(env, LC_ALL="C"), timeout)
        try:
            with open(path) as f:
                counters = parse_stat(f.read())
        except OSError:
            counters = dict.fromkeys(EVENTS)
        if run.get("error") or run.get("exit") != 0 or run.get("timeout"):
            return {"status": "unavailable", "reason":
                    (run.get("error") or run.get("stderr") or "perf failed")[-500:]}
        if not any(v is not None for v in counters.values()):
            return {"status": "unavailable", "reason": "no supported counters",
                    "counters": counters}
        return {"status": "ok", "counters": counters, "lines": run["lines"]}
