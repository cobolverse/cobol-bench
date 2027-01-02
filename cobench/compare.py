"""Paired, randomized baseline/candidate runs of exactly the same source."""
import json
import random
import statistics
import subprocess
import tempfile
from pathlib import Path
from . import lab, runner, guards


def compare_pair(program, commands, expected, reps, warmup, seed, timeout):
    rng = random.Random(seed)
    samples = []
    for i in range(warmup + reps):
        order = ["baseline", "candidate"]
        rng.shuffle(order)
        measured = {}
        for label in order:
            cmd, cwd, env = commands[label]
            run = runner.run_once(cmd, cwd, env, timeout)
            if run.get("error") or run.get("exit") != 0 or run.get("timeout"):
                return {"program": program, "verdict": "run-failed", "variant": label,
                        "error": run.get("error") or run.get("stderr", "")[-500:],
                        "samples": samples}
            output, _, _ = runner.split_output(run["lines"])
            verdict, diff = runner.verdict(output, expected)
            if verdict == "wrong":
                return {"program": program, "verdict": "wrong", "variant": label,
                        "diff": diff, "samples": samples}
            measured[label] = {"wall": run["wall"], "cpu": run["user"] + run["sys"],
                               "maxrss_kb": run["maxrss_kb"], "verdict": verdict}
        if i >= warmup:
            samples.append({"order": order, **measured})
    ratios = [s["baseline"]["wall"] / s["candidate"]["wall"] for s in samples]
    return {"program": program, "verdict": "correct", "samples": samples,
            "median_speedup": statistics.median(ratios),
            "baseline_wall": runner.summarize([s["baseline"]["wall"] for s in samples]),
            "candidate_wall": runner.summarize([s["candidate"]["wall"] for s in samples])}


def run(args):
    specs = runner.load_compilers()
    spec = specs[args.compiler]
    source = specs[spec.get("shares", args.compiler)].get("source")
    if not source:
        raise ValueError("compare requires a git-backed compiler")
    source_spec = dict(spec, source=source)
    if args.conformance and args.compiler not in guards.CONFORMANCE:
        raise ValueError("conformance backend unsupported for this compiler")
    if args.crustsmith and args.compiler not in guards.COMPAT:
        raise ValueError("crustsmith compat generation unsupported for this compiler")
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {"profile": "paired-batch", "compiler": args.compiler,
              "revisions": {"baseline": args.baseline, "candidate": args.candidate},
              "seed": args.seed, "reps": args.reps, "warmup": args.warmup,
              "host": runner.host_info(), "results": []}
    with tempfile.TemporaryDirectory(prefix="cobench-compare-") as tmp:
        tmp = Path(tmp)
        roots = {}
        for label, rev in report["revisions"].items():
            root = lab.pinned_checkout(source["repo"], rev, tmp / label, args.timeout)
            roots[label] = root
            for step in source.get("setup", []):
                subprocess.run(runner.expand(step, root=root), cwd=root,
                               env=runner.compiler_env(source_spec), check=True,
                               timeout=args.timeout)
        report["guards"] = {"conformance": {"status": "not-run"},
                            "crustsmith": {"status": "not-run"}}
        if args.conformance:
            try:
                report["guards"]["conformance"] = guards.conformance(
                    Path(args.conformance).resolve(), args.compiler, roots, tmp / "conformance",
                    args.conformance_probes or [], args.timeout)
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                report["guards"]["conformance"] = {"status": "failed", "reason": str(exc)}
        if args.crustsmith:
            try:
                report["guards"]["crustsmith"] = guards.fuzz(
                    Path(args.crustsmith).resolve(), args.compiler, source_spec, roots,
                    tmp / "fuzz", args.seed, args.fuzz_seeds, args.timeout)
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                report["guards"]["crustsmith"] = {"status": "failed", "reason": str(exc)}
        for name, p in runner.load_programs(args.programs).items():
            expected = p["expected"].read_text().splitlines()
            commands = {}
            try:
                for label, root in roots.items():
                    work = tmp / "work" / label / name
                    cmd, env, _ = lab.build(source_spec, root, p["path"], work, args.timeout)
                    commands[label] = cmd, work, env
                result = compare_pair(name, commands, expected, args.reps, args.warmup,
                                      args.seed, args.timeout)
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                result = {"program": name, "verdict": "build-failed", "error": str(exc)}
            result["source_sha256"] = lab.sha256(p["path"])
            report["results"].append(result)
    out.write_text(json.dumps(report, indent=2) + "\n")
    if not report["results"]:
        raise ValueError("no matching programs")
    print(json.dumps(report, indent=2))
    bad = any(r["verdict"] != "correct" for r in report["results"])
    regression = args.max_regression is not None and any(
        r.get("median_speedup", 1.0) < 1 / (1 + args.max_regression / 100)
        for r in report["results"])
    bad_guard = any(g["status"] == "failed" for g in report["guards"].values())
    return int(bad or regression or bad_guard)
