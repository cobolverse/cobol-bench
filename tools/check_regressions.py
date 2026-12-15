#!/usr/bin/env python3
"""Fail if a (program, compiler) pair that was correct in the committed
results is not correct in a new run. Speed changes are never a failure:
CI machines are too noisy for that. Correctness changes always are.

    python3 tools/check_regressions.py OLD.json NEW.json
"""

import json
import sys

OK = {"exact", "equivalent"}


def load(path):
    rep = json.load(open(path))
    return {(r["program"], r["compiler"]): r["verdict"] for r in rep["results"]}


def main(old_path, new_path):
    old, new = load(old_path), load(new_path)
    bad = 0
    for key, was in sorted(old.items()):
        now = new.get(key, "missing")
        if was in OK and now not in OK:
            print(f"REGRESSION {key[1]} {key[0]}: was {was}, now {now}")
            bad += 1
        elif was not in OK and now in OK:
            print(f"fixed      {key[1]} {key[0]}: was {was}, now {now}")
    print(f"{len(new)} results checked, {bad} regressions")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
