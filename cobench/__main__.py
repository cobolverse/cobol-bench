"""python3 -m cobench {fetch,run,expect,report}"""

import argparse
import json
import sys
from pathlib import Path

from . import runner, report


def _csv(s):
    return [x for x in s.split(",") if x] if s else None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cobench", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="clone and build the compilers that come from git")
    f.add_argument("--compilers", type=_csv)

    r = sub.add_parser("run", help="build, run, check and time every program")
    r.add_argument("--reps", type=int, default=5, help="timed runs per benchmark (default 5)")
    r.add_argument("--warmup", type=int, default=1, help="untimed runs first (default 1)")
    r.add_argument("--compilers", type=_csv, help="comma-separated subset")
    r.add_argument("--programs", type=_csv, help="comma-separated subset")
    r.add_argument("--timeout", type=float, default=600, help="seconds per build step or run")
    r.add_argument("--out", default=str(runner.ROOT / "results"))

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
    elif a.cmd == "expect":
        runner.write_expected(a)
    elif a.cmd == "report":
        rep = json.loads(Path(a.file).read_text())
        print(report.table(rep, markdown=a.markdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
