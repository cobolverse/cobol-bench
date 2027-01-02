"""Optional conformance and seeded differential guards for a paired comparison."""
import json
import os
import subprocess
import sys
from pathlib import Path
from . import lab, runner

CONFORMANCE = {
    "cobasm": ("cobasm", "COBASM", "cobasm.py"),
    "cobol2rust": ("cobol2rust", "COBOL2RUST", "cobol2rust.py"),
    "ferrobol": ("ferrobol", "FERROBOL", "target/release/ferrobol"),
    "ferrobol-native": ("ferrobol", "FERROBOL", "target/release/ferrobol"),
    "ourobol": ("ourobol", "OUROBOL", "."),
}
COMPAT = {"cobasm": "cobasm", "cobol2rust": "cobol2rust",
          "ferrobol": "ferrobol", "ferrobol-native": "ferrobol", "ourobol": "ourobol"}


def conformance(checkout, compiler, roots, work, probes, timeout):
    name, key, relative = CONFORMANCE[compiler]
    work.mkdir(parents=True)
    verdicts = {}
    for label, root in roots.items():
        out = work / (label + ".json")
        subprocess.run([sys.executable, str(checkout / "runner/features.py"),
                        "--compiler", name, "--strict", "--jobs", "1", "--json",
                        str(out), *probes], cwd=checkout, env=dict(os.environ, **{key: str(root / relative)}),
                       check=True, timeout=timeout)
        verdicts[label] = json.loads(out.read_text())["results"][name]
    base, candidate = verdicts["baseline"], verdicts["candidate"]
    if not base or base.keys() != candidate.keys():
        raise RuntimeError("conformance probes mismatch")
    regressions = [k for k, v in base.items() if
                   v["verdict"] == "pass" and candidate[k]["verdict"] != "pass"]
    if not any(v["verdict"] == "pass" for v in base.values()):
        raise RuntimeError("no passing baseline conformance probes")
    revision = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"],
                                       text=True).strip()
    return {"status": "failed" if regressions else "passed", "regressions": regressions,
            "revision": revision,
            "results": verdicts, "backend": name}


def output(spec, root, source, work, timeout):
    try:
        cmd, env, _ = lab.build(spec, root, source, work, timeout)
        result = runner.run_once(cmd, work, env, timeout)
        if result.get("exit") != 0 or result.get("timeout") or "error" in result:
            return None
        # Exact bytes/lines (except PTY line endings), not numeric normalization.
        return [line for _, line in result["lines"]]
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None


def fuzz(binary, compiler, spec, roots, work, seed, count, timeout):
    compat = COMPAT[compiler]
    work.mkdir(parents=True)
    ref = runner.load_compilers()["gnucobol"]
    results = []
    for n in range(seed, seed + count):
        case = work / str(n)
        case.mkdir()
        source = case / "test.cbl"
        data = subprocess.check_output([str(binary), "--seed", str(n), "--statements",
                                        "40", "--compat", compat, "--check"], timeout=timeout)
        source.write_bytes(data)
        reference = output(ref, case, source, case / "reference", timeout)
        if reference is None:
            results.append({"seed": n, "verdict": "reference-failed"})
            continue
        base = output(spec, roots["baseline"], source, case / "baseline", timeout)
        candidate = output(spec, roots["candidate"], source, case / "candidate", timeout)
        results.append({"seed": n, "source_sha256": lab.sha256(source),
                        "verdict": ("same" if base == reference and candidate == reference
                                    else "regression" if base == reference
                                    else "improvement" if candidate == reference
                                    else "known-baseline-miss")})
    good = any(r["verdict"] == "same" for r in results)
    bad = any(r["verdict"] == "regression" for r in results)
    return {"status": "passed" if good and not bad else "failed", "results": results,
            "generator_sha256": lab.sha256(binary)}
