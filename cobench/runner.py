"""Build every program with every compiler, run it, time it, check it.

The COBOL programs report their own phases on stdout with a three-word line
protocol (see README, "Telemetry from COBOL"):

    OTEL SPAN-BEGIN <name>
    OTEL SPAN-END <name>
    OTEL ATTR <key> <value>

The runner reads stdout through a pseudo-terminal, so every compiler's
runtime flushes each line as it is written, and stamps each line on arrival.
A BEGIN/END pair becomes a child span of the run that printed it. Every other
line is the program's real output, which is compared with the expected
output before any time is believed.
"""

from __future__ import annotations

import json
import os
import platform
import pty
import re
import select
import shutil
import signal
import statistics
import subprocess
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .otel import Telemetry, now_ns

ROOT = Path(__file__).resolve().parent.parent
PROGRAMS = ROOT / "programs"
CACHE = ROOT / ".cache"
BUILD = ROOT / "build"

MARKER = "OTEL "


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- compilers

def load_compilers(path=ROOT / "compilers.json"):
    data = json.loads(Path(path).read_text())
    return {k: v for k, v in data.items() if not k.startswith("_")}


def compiler_root(name, spec):
    """Where a fetched compiler lives. COBENCH_SRC_<NAME> overrides it.
    A second back end of the same compiler "shares" the first one's checkout."""
    name = spec.get("shares", name)
    override = os.environ.get(f"COBENCH_SRC_{name.upper()}")
    if override:
        return Path(override).resolve()
    return CACHE / name


def compiler_env(spec):
    env = dict(os.environ)
    env.update(spec.get("source", {}).get("env", {}))
    return env


def expand(cmd, **kw):
    return [str(part).format(**kw) for part in cmd]


def fetch(compilers, only=None):
    """Clone and build the compilers that come from git, at their pinned ref."""
    for name, spec in compilers.items():
        src = spec.get("source")
        if not src or (only and name not in only):
            continue
        root = compiler_root(name, spec)
        if not os.environ.get(f"COBENCH_SRC_{name.upper()}"):
            if not (root / ".git").exists():
                log(f"fetch: cloning {src['repo']}")
                subprocess.run(["git", "clone", "--quiet", src["repo"],
                                str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "fetch", "--quiet",
                            "origin", src["ref"]], check=False)
            subprocess.run(["git", "-C", str(root), "checkout", "--quiet",
                            src["ref"]], check=True)
        for step in src.get("setup", []):
            log(f"fetch: {name}: {' '.join(step)}")
            subprocess.run(expand(step, root=root), cwd=root, check=True,
                           env=compiler_env(spec))


def probe(name, spec):
    """Is the compiler here, and what version is it?"""
    root = compiler_root(name, spec)
    info = {"name": name, "label": spec.get("label", name),
            "kind": spec.get("kind", ""), "url": spec.get("url", ""),
            "note": spec.get("note", ""), "ref": spec.get("source", {}).get("ref")}
    try:
        out = subprocess.run(expand(spec["version"], root=root), cwd=root
                             if root.exists() else None, capture_output=True,
                             text=True, timeout=60, env=compiler_env(spec))
        first = (out.stdout or out.stderr).strip().splitlines()
        info["version"] = first[0] if first else ""
        info["available"] = out.returncode == 0
        if (root / ".git").exists():
            rev = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                 capture_output=True, text=True, timeout=15)
            if rev.returncode == 0:
                info["revision"] = rev.stdout.strip()
        if out.returncode:
            info["error"] = (out.stderr or out.stdout).strip()[-500:]
    except (OSError, subprocess.TimeoutExpired) as e:
        info["available"], info["version"], info["error"] = False, "", str(e)
    return info


# ---------------------------------------------------------------- programs

def load_programs(only=None):
    progs = {}
    for src in sorted(PROGRAMS.glob("*.cbl")):
        name = src.stem
        if only and name not in only:
            continue
        lines = src.read_text().splitlines()
        about = []
        for ln in lines:
            if ln[6:9] == "*> ":
                about.append(ln[9:].strip())
            elif ln[6:8] == "*>":
                about.append("")
            else:
                break
        title, _, rest = " ".join(about).partition(":")
        progs[name] = {
            "name": name,
            "path": src,
            "title": title.strip() or name.upper(),
            "about": rest.strip()[:1].upper() + rest.strip()[1:],
            "lines": len(lines),
            "phases": re.findall(r'"OTEL SPAN-BEGIN ([^"\s]+)"', src.read_text()),
            "expected": (PROGRAMS / f"{name}.expected"),
        }
    return progs


# ---------------------------------------------------------------- checking

_NUM = re.compile(r"^[+-]?\d+(\.\d+)?$")


def _norm_token(tok):
    if _NUM.match(tok):
        try:
            return str(Decimal(tok).normalize())
        except InvalidOperation:
            pass
    return tok


def normalize(lines):
    return [" ".join(_norm_token(t) for t in ln.split()) for ln in lines]


def verdict(actual, expected):
    """exact | equivalent (same values, different DISPLAY format) | wrong."""
    a = [ln.rstrip() for ln in actual]
    e = [ln.rstrip() for ln in expected]
    if [ln.rstrip("\r") for ln in actual] == expected:
        return "exact", []
    if normalize(a) == normalize(e):
        return "equivalent", _diff(a, e)
    return "wrong", _diff(a, e)


def _diff(a, e, limit=8):
    out = []
    for i in range(max(len(a), len(e))):
        x = a[i] if i < len(a) else "<missing>"
        y = e[i] if i < len(e) else "<missing>"
        if x != y:
            out.append({"line": i + 1, "got": x, "want": y})
            if len(out) >= limit:
                break
    return out


# ---------------------------------------------------------------- running

def run_once(cmd, cwd, env, timeout):
    """Run cmd with stdout on a pty. Returns a dict with timing, rusage,
    and stdout lines stamped with their arrival time (ns since epoch)."""
    master, slave = pty.openpty()
    t0_wall = now_ns()
    t0 = time.perf_counter_ns()
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                             stdout=slave, stderr=subprocess.PIPE,
                             close_fds=True, start_new_session=True)
    except OSError as e:
        os.close(master)
        os.close(slave)
        return {"error": str(e), "exit": None}
    os.close(slave)
    lines, buf, err = [], b"", b""
    deadline = time.monotonic() + timeout
    timed_out = False
    fds = [master, p.stderr.fileno()]
    while fds:
        left = deadline - time.monotonic()
        if left <= 0:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            timed_out = True
            break
        ready, _, _ = select.select(fds, [], [], min(left, 1.0))
        for fd in ready:
            try:
                chunk = os.read(fd, 65536)
            except OSError:  # EIO: the pty's other end closed
                chunk = b""
            if not chunk:
                fds.remove(fd)
                continue
            if fd == master:
                stamp = now_ns()
                buf += chunk
                while b"\n" in buf:
                    ln, buf = buf.split(b"\n", 1)
                    lines.append((stamp, ln.decode("latin-1").rstrip("\r")))
            else:
                err += chunk
    _, status, ru = os.wait4(p.pid, 0)
    t1 = time.perf_counter_ns()
    os.close(master)
    p.stderr.close()
    if buf:
        lines.append((now_ns(), buf.decode("latin-1").rstrip("\r")))
    return {
        "start": t0_wall,
        "end": t0_wall + (t1 - t0),
        "wall": (t1 - t0) / 1e9,
        "user": ru.ru_utime,
        "sys": ru.ru_stime,
        "maxrss_kb": ru.ru_maxrss,
        "exit": os.waitstatus_to_exitcode(status),
        "timeout": timed_out,
        "lines": lines,
        "stderr": err.decode("latin-1")[-2000:],
    }


def split_output(lines):
    """Separate OTEL marker lines from the program's real output."""
    output, phases, attrs, open_ = [], [], {}, {}
    for stamp, ln in lines:
        if not ln.startswith(MARKER):
            output.append(ln)
            continue
        parts = ln.split(None, 3)
        kind = parts[1] if len(parts) > 1 else ""
        if kind == "SPAN-BEGIN" and len(parts) > 2:
            open_[parts[2]] = stamp
        elif kind == "SPAN-END" and len(parts) > 2 and parts[2] in open_:
            phases.append((parts[2], open_.pop(parts[2]), stamp))
        elif kind == "ATTR" and len(parts) > 3:
            v = parts[3].strip()
            try:
                attrs[parts[2]] = int(Decimal(v)) if _NUM.match(v) and \
                    "." not in v else (float(v) if _NUM.match(v) else v)
            except InvalidOperation:
                attrs[parts[2]] = v
    return output, phases, attrs


def summarize(values):
    if not values:
        return None
    return {
        "min": min(values),
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
        "max": max(values),
    }


def host_info():
    cpu = ""
    try:
        for ln in Path("/proc/cpuinfo").read_text().splitlines():
            if ln.startswith("model name"):
                cpu = ln.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {"cpu": cpu or platform.processor(), "cores": os.cpu_count(),
            "os": platform.platform(), "kernel": platform.release(),
            "machine": platform.machine(),
            "runner": os.environ.get("COBENCH_RUNNER", "")}


def run_suite(args):
    compilers = load_compilers()
    if args.compilers:
        compilers = {k: v for k, v in compilers.items() if k in args.compilers}
    programs = load_programs(args.programs)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    tel = Telemetry({"cobench.reps": args.reps})
    suite = tel.span("cobench.suite", reps=args.reps,
                     **{"cobench.programs": list(programs),
                        "cobench.compilers": list(compilers)})
    h_wall = tel.histogram("cobench.run.duration", "s",
                           "Wall-clock time of one run of a benchmark program")
    h_cpu = tel.histogram("cobench.run.cpu_time", "s",
                          "User + system CPU time of one run")
    h_phase = tel.histogram("cobench.phase.duration", "s",
                            "Duration of a phase the COBOL program reported")
    h_build = tel.histogram("cobench.build.duration", "s",
                            "Time to compile one program")
    g_rss = tel.gauge("cobench.run.max_rss", "KiBy",
                      "Peak resident set size of one run")

    infos = {}
    for name, spec in compilers.items():
        infos[name] = probe(name, spec)
        log(f"compiler {name}: {infos[name].get('version') or 'NOT AVAILABLE'}")

    results = []
    for cname, spec in compilers.items():
        info = infos[cname]
        root = compiler_root(cname, spec)
        env = compiler_env(spec)
        cattrs = {"cobol.compiler": cname,
                  "cobol.compiler.version": info.get("version", "")}
        cspan = suite.child("cobench.compiler", **cattrs)
        for pname, prog in programs.items():
            res = {"program": pname, "compiler": cname}
            results.append(res)
            pattrs = dict(cattrs, **{"cobol.program": pname})
            bspan = cspan.child("cobench.benchmark", **pattrs)
            if not info.get("available"):
                res.update(verdict="unavailable", build={"ok": False,
                           "error": info.get("error", "")})
                bspan.fail("compiler not available")
                bspan.finish()
                continue

            # ---- build
            work = BUILD / cname / pname
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            src = work / prog["path"].name
            shutil.copy(prog["path"], src)
            exe = work / "prog"
            kw = dict(src=src, exe=exe, work=work, root=root,
                      program=pname)
            build = {"ok": True, "seconds": 0.0}
            with bspan.child("cobench.build", **pattrs) as sp:
                t0 = time.perf_counter()
                for step in spec.get("build", []):
                    cmd = expand(step, **kw)
                    try:
                        r = subprocess.run(cmd, cwd=work, env=env,
                                           capture_output=True, text=True,
                                           timeout=args.timeout)
                    except (OSError, subprocess.TimeoutExpired) as exc:
                        build.update(ok=False, step=" ".join(cmd), error=str(exc))
                        sp.fail("build could not complete")
                        break
                    if r.returncode:
                        build.update(ok=False, step=" ".join(cmd),
                                     error=_clean_err(r.stderr or r.stdout))
                        sp.fail(build["error"][:300])
                        break
                build["seconds"] = time.perf_counter() - t0
                sp.set(**{"cobench.build.ok": build["ok"]})
            res["build"] = build
            if build["ok"] and spec.get("build"):
                h_build.record(build["seconds"], **pattrs)
            if not build["ok"]:
                res["verdict"] = "build-failed"
                log(f"  {cname:<11} {pname:<8} BUILD FAILED: "
                    f"{build['error'].splitlines()[0] if build['error'] else ''}")
                bspan.fail("build failed")
                bspan.finish()
                continue

            # ---- run
            cmd = expand(spec["run"], **kw)
            expected = (prog["expected"].read_text().splitlines()
                        if prog["expected"].exists() else None)
            runs = []
            v, diff = "unchecked", []
            for rep in range(args.warmup + args.reps):
                warm = rep < args.warmup
                r = run_once(cmd, work, env, args.timeout)
                if "error" in r:
                    res.update(verdict="run-failed", error=r["error"])
                    break
                output, phases, pattrs_from_cobol = split_output(r["lines"])
                rspan = bspan.child("cobench.run", start=r["start"],
                                    **dict(pattrs, **{
                                        "cobench.rep": rep - args.warmup,
                                        "cobench.warmup": warm,
                                        "process.exit_code": r["exit"],
                                        "process.cpu.user": r["user"],
                                        "process.cpu.system": r["sys"],
                                        "process.max_rss_kb": r["maxrss_kb"],
                                    }), )
                rspan.set(**{f"cobol.{k}": val
                             for k, val in pattrs_from_cobol.items()})
                for ph, s, e in phases:
                    rspan.child(ph, start=s, **pattrs).finish(e)
                bad = None
                if r["timeout"]:
                    bad = "timeout"
                elif r["exit"] != 0:
                    bad = "run-failed"
                if bad:
                    rspan.fail(f"{bad}: {r['stderr'][-300:]}")
                    rspan.finish(r["end"])
                    res.update(verdict=bad, error=r["stderr"][-1000:],
                               exit=r["exit"])
                    break
                if expected is not None:
                    current, current_diff = verdict(output, expected)
                    if current == "wrong" or v == "unchecked" or (v == "exact" and current == "equivalent"):
                        v, diff = current, current_diff
                if v == "wrong":
                    res.update(verdict="wrong", diff=diff)
                rspan.set(**{"cobench.verdict": v})
                if v == "wrong":
                    rspan.fail("output differs from expected")
                rspan.finish(r["end"])
                if v == "wrong":
                    break
                if warm:
                    continue
                runs.append({"wall": r["wall"], "user": r["user"],
                             "sys": r["sys"], "maxrss_kb": r["maxrss_kb"],
                             "phases": {ph: (e - s) / 1e9
                                        for ph, s, e in phases}})
                h_wall.record(r["wall"], **pattrs)
                h_cpu.record(r["user"] + r["sys"], **pattrs)
                g_rss.record(r["maxrss_kb"], **pattrs)
                for ph, s, e in phases:
                    h_phase.record((e - s) / 1e9, **dict(pattrs, **{
                        "cobol.phase": ph}))
            if "verdict" not in res:
                res["verdict"] = v
                if diff:
                    res["diff"] = diff
            if runs:
                res["runs"] = len(runs)
                res["samples"] = runs
                res["wall"] = summarize([x["wall"] for x in runs])
                res["cpu"] = summarize([x["user"] + x["sys"] for x in runs])
                res["maxrss_kb"] = max(x["maxrss_kb"] for x in runs)
                names = runs[0]["phases"].keys()
                res["phases"] = {n: statistics.median(
                    x["phases"].get(n, 0.0) for x in runs) for n in names}
            if getattr(args, "perf", False) and res["verdict"] in ("exact", "equivalent"):
                from .perf import measure
                counters = measure(cmd, work, env, args.timeout, run_once)
                if counters["status"] == "ok":
                    perf_output, _, _ = split_output(counters.pop("lines"))
                    if verdict(perf_output, expected)[0] == "wrong":
                        counters = {"status": "invalid", "reason": "profiled output differs"}
                res["perf"] = counters
                if counters["status"] == "ok":
                    with bspan.child("cobench.perf", **pattrs) as ps:
                        ps.set(**{"cobench.perf." + key: value for key, value in counters["counters"].items() if value is not None})
            bspan.set(**{"cobench.verdict": res["verdict"]})
            if res["verdict"] not in ("exact", "equivalent", "unchecked"):
                bspan.fail(res["verdict"])
            bspan.finish()
            med = res.get("wall", {}).get("median")
            log(f"  {cname:<11} {pname:<8} {res['verdict']:<11} "
                + (f"{med:8.3f} s" if med is not None else ""))
        cspan.finish()
    suite.finish()

    report = {
        "suite": "cobench",
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "reps": args.reps,
        "warmup": args.warmup,
        "host": host_info(),
        "compilers": infos,
        "programs": {n: {k: v for k, v in p.items()
                         if k not in ("path", "expected")}
                     for n, p in programs.items()},
        "results": results,
        "otel": {"trace_id": tel.trace_id},
    }
    (out_dir / "latest.json").write_text(json.dumps(report, indent=1) + "\n")
    paths = tel.write_files(out_dir / "otel")
    log(f"wrote {out_dir / 'latest.json'}, {paths['traces']}, "
        f"{paths['metrics']} (trace {tel.trace_id})")
    outcomes = tel.export_http(log=log)
    report["otel"]["export"] = [{"signal": signal, "batch": batch, "outcome": outcome}
                                for signal, batch, outcome in outcomes]
    (out_dir / "latest.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def _clean_err(text):
    keep = [ln for ln in text.splitlines()
            if "_FORTIFY_SOURCE" not in ln and "previous definition" not in ln]
    return "\n".join(keep).strip()[-2000:]


def write_expected(args):
    """Record expected output from the reference compiler (GnuCOBOL).

    Review the result before committing it: the reference can be wrong too,
    and money.cbl's numbers were checked independently with Python's
    decimal module (tools/check_money.py)."""
    compilers = load_compilers()
    ref = args.reference
    spec = compilers[ref]
    root = compiler_root(ref, spec)
    for pname, prog in load_programs(args.programs).items():
        work = BUILD / "expected" / pname
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        src = work / prog["path"].name
        shutil.copy(prog["path"], src)
        kw = dict(src=src, exe=work / "prog", work=work, root=root,
                  program=pname)
        for step in spec.get("build", []):
            subprocess.run(expand(step, **kw), cwd=work, check=True,
                           capture_output=True)
        r = run_once(expand(spec["run"], **kw), work, compiler_env(spec),
                     args.timeout)
        if r.get("exit") != 0:
            raise SystemExit(f"cobench: {pname} failed under {ref}: "
                             f"{r.get('stderr') or r.get('error')}")
        output, _, _ = split_output(r["lines"])
        prog["expected"].write_text("\n".join(output) + "\n")
        log(f"expected: {prog['expected'].relative_to(ROOT)} "
            f"({len(output)} lines)")
