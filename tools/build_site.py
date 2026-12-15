#!/usr/bin/env python3
"""Assemble the GitHub Pages site: site/ + the latest results -> site-build/.

    python3 tools/build_site.py [--results results] [--out site-build]
"""

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "results"))
    ap.add_argument("--out", default=str(ROOT / "site-build"))
    a = ap.parse_args()
    res, out = Path(a.results), Path(a.out)
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "site", out)
    data = out / "data"
    (data / "programs").mkdir(parents=True)
    report = json.loads((res / "latest.json").read_text())
    (data / "results.json").write_text(json.dumps(report, separators=(",", ":")))
    traces = res / "otel" / "traces.json"
    if traces.exists():
        # one export request per line; the site wants the first (and only) one
        first = traces.read_text().splitlines()[0]
        (data / "traces.json").write_text(first)
    for name in report["programs"]:
        shutil.copy(ROOT / "programs" / f"{name}.cbl", data / "programs")
    (out / ".nojekyll").write_text("")
    print(f"site: {out} ({sum(1 for _ in out.rglob('*') if _.is_file())} files)")


if __name__ == "__main__":
    main()
