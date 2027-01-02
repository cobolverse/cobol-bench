"""python3 -m cobench {fetch,run,compare,http,expect,report}"""

import argparse
import json
import sys
from pathlib import Path

from . import runner, report, compare, http_profile


def _csv(s):
    return [x for x in s.split(",") if x] if s else None


def _positive(s):
    value = int(s)
    if value < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def _nonnegative(s):
    value = int(s)
    if value < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cobench", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="clone and build the compilers that come from git")
    f.add_argument("--compilers", type=_csv)

    r = sub.add_parser("run", help="build, run, check and time every program")
    r.add_argument("--reps", type=_positive, default=5, help="timed runs per benchmark (default 5)")
    r.add_argument("--warmup", type=_nonnegative, default=1, help="untimed runs first (default 1)")
    r.add_argument("--compilers", type=_csv, help="comma-separated subset")
    r.add_argument("--programs", type=_csv, help="comma-separated subset")
    r.add_argument("--timeout", type=float, default=600, help="seconds per build step or run")
    r.add_argument("--out", default=str(runner.ROOT / "results"))
    r.add_argument("--perf", action="store_true", help="extra untimed hardware-counter pass")

    c = sub.add_parser("compare", help="interleaved comparison of two pinned compiler revisions")
    c.add_argument("--compiler", required=True, choices=runner.load_compilers())
    c.add_argument("--baseline", required=True)
    c.add_argument("--candidate", required=True)
    c.add_argument("--programs", type=_csv)
    c.add_argument("--max-regression", type=_nonnegative, help="optional wall-time regression gate in percent")
    c.add_argument("--out", default="build/compare.json")
    c.add_argument("--conformance", help="cobol-conformance checkout; reject lost passing probes")
    c.add_argument("--conformance-probes", type=_csv, help="optional subset of conformance probe IDs")
    c.add_argument("--crustsmith", help="path to built crustsmith binary; differential correctness gate")
    c.add_argument("--fuzz-seeds", type=_positive, default=20)

    h = sub.add_parser("http", help="same-source local HTCPCP server benchmark (gcannon required)")
    h.add_argument("--compilers", type=_csv)
    h.add_argument("--connections", type=_positive, default=256)
    h.add_argument("--threads", type=_positive, default=1)
    h.add_argument("--server-cores", type=_positive, default=1)
    h.add_argument("--duration", type=_positive, default=5)
    h.add_argument("--gcannon", default="gcannon")
    h.add_argument("--validate-only", action="store_true", help="validate each server without publishing throughput")
    h.add_argument("--out", default="build/http.json")
    for prof in (c, h):
        prof.add_argument("--seed", type=_nonnegative, default=2026)
        prof.add_argument("--reps", type=_positive, default=5)
        prof.add_argument("--warmup", type=_nonnegative, default=1)
        prof.add_argument("--timeout", type=_positive, default=600)

    e = sub.add_parser("expect", help="write programs/NAME.expected from the reference compiler")
    e.add_argument("--reference", default="gnucobol")
    e.add_argument("--programs", type=_csv)
    e.add_argument("--timeout", type=float, default=600)

    p = sub.add_parser("report", help="print a results file as a table")
    p.add_argument("file", nargs="?", default=str(runner.ROOT / "results" / "latest.json"))
    p.add_argument("--markdown", action="store_true")

    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        runner.fetch(runner.load_compilers(), a.compilers)
    elif a.cmd == "run":
        rep = runner.run_suite(a)
        print(report.table(rep))
    elif a.cmd == "compare":
        return compare.run(a)
    elif a.cmd == "http":
        return http_profile.run(a)
    elif a.cmd == "expect":
        runner.write_expected(a)
    elif a.cmd == "report":
        rep = json.loads(Path(a.file).read_text())
        print(report.table(rep, markdown=a.markdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
