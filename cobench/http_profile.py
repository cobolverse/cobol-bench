"""A separate same-source HTCPCP benchmark, never a contest result."""
import contextlib
import copy
import json
import os
import random
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from . import lab, runner

ARENA = "https://github.com/http-arena/HttpArena.git"
REV = "04cf9b090f6e607ea2223d8c4aa1720701488d67"
SOURCE = "frameworks/pot-cobol2rust/pot.cbl"
VALIDATOR = "scripts/hackathon/htcpcp.py"


def http_spec(name, spec):
    spec = copy.deepcopy(spec)
    if name == "gnucobol":
        spec["build"][0].insert(3, "-fstatic-call")
    if name == "cobol2rust":
        # The portable server uses static external calls and the machine backend.
        spec["build"][0][2:2] = ["--backend", "machine", "--static-call"]
    if name == "gcobol":
        spec["build"][0].insert(2, "-fno-strict-aliasing")
    return spec


def valid_load(data):
    status = data["status"]
    total = status["2xx"] + status["4xx"]
    return (total > 0 and all(status.get(k, 0) == 0 for k in ("3xx", "5xx", "other"))
            and abs(status["4xx"] / total - .25) <= .03
            and data["elapsed_sec"] > 0 and not any(data["errors"].values()))


def check_port_available(port=8080):
    """Permit closed connections in TIME_WAIT, never an existing listener.

    The benchmark server uses SO_REUSEADDR, so the preflight must use it
    too. Do not set SO_REUSEPORT: that could admit a second live listener.
    The benchmark must still run in an isolated network namespace.
    """
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", port))
        except OSError as exc:
            raise RuntimeError(f"port {port} is not available") from exc


@contextlib.contextmanager
def server(cmd, env, cwd, cpus):
    # Never accidentally benchmark a pre-existing listener. Server owns only its new process group.
    check_port_available()
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(["taskset", "-c", cpus, *cmd], cwd=cwd, env=env,
                             start_new_session=True, stdout=log, stderr=log)
        try:
            for _ in range(100):
                if p.poll() is not None:
                    raise RuntimeError("server exited before readiness")
                try:
                    with socket.create_connection(("127.0.0.1", 8080), timeout=.1):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("server did not become ready")
            yield
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()


def validate(oracle, args):
    validation = subprocess.run([sys.executable, str(oracle), "validate", "--seed",
                                 str(args.seed)], capture_output=True, text=True,
                                timeout=args.timeout)
    if validation.returncode:
        raise RuntimeError("HTCPCP validation failed: " + validation.stdout[-800:])
    return validation.stdout.strip().splitlines()[-1]


def measure(cmd, env, cwd, cpus, load_cpus, oracle, templates, args, warm):
    with server(cmd, env, cwd, cpus):
        validate(oracle, args)
        call = ["taskset", "-c", load_cpus, args.gcannon, "http://127.0.0.1:8080/",
                "--raw-dir", str(templates), "--seed", str(args.seed), "-c",
                str(args.connections), "-t", str(args.threads), "-p", "1", "-r", "25",
                "-d", str(args.duration) + "s", "--json"]
        load = subprocess.run(call, capture_output=True, text=True, check=True,
                              timeout=args.timeout)
        data = json.loads(load.stdout)
        if not valid_load(data):
            raise RuntimeError("invalid response mix or request errors")
        return {"rps": (data["status"]["2xx"] + data["status"]["4xx"]) / data["elapsed_sec"],
                "p99_us": data["latency_us"]["p99"], "warmup": warm, "load": data}


def run(args):
    cpus = sorted(os.sched_getaffinity(0))
    if args.server_cores > len(cpus) or (not args.validate_only and (args.server_cores >= len(cpus) or args.threads > len(cpus) - args.server_cores)):
        raise ValueError("need disjoint available server and load-generator CPUs")
    server_cpus = ",".join(map(str, cpus[:args.server_cores]))
    load_cpus = ",".join(map(str, cpus[args.server_cores:]))
    specs = runner.load_compilers()
    names = args.compilers or ["gnucobol", "cobasm", "cobgl", "cobolpp",
                              "cobol2rust", "ferrobol-native", "ourobol", "gcobol"]
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    report = {"profile": "htcpcp-local", "arena_revision": REV, "host": runner.host_info(),
              "seed": args.seed, "server_cpus": server_cpus, "load_cpus": load_cpus,
              "connections": args.connections, "threads": args.threads,
              "duration": args.duration, "reps": args.reps, "warmup": args.warmup,
              "validate_only": args.validate_only,
              "compilers": {}, "results": []}
    with tempfile.TemporaryDirectory(prefix="cobench-http-") as tmp:
        tmp = Path(tmp)
        arena = lab.pinned_checkout(ARENA, REV, tmp / "arena", args.timeout)
        source, oracle = arena / SOURCE, arena / VALIDATOR
        report["source_sha256"] = lab.sha256(source)
        templates = tmp / "templates"
        subprocess.run([sys.executable, str(oracle), "requests", str(templates),
                        "--seed", str(args.seed)], check=True, timeout=args.timeout)
        ready = {}
        results = {}
        for name in names:
            spec = http_spec(name, specs[name])
            root = runner.compiler_root(name, spec)
            info = runner.probe(name, spec)
            report["compilers"][name] = info
            result = {"compiler": name, "verdict": "unavailable", "samples": []}
            results[name] = result
            if info["available"]:
                try:
                    work = tmp / "build" / name
                    cmd, env, seconds = lab.build(spec, root, source, work, args.timeout)
                    ready[name] = cmd, env, work
                    result.update(verdict="correct", build_seconds=seconds)
                except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    result.update(verdict="build-failed", error=str(exc))
        if args.validate_only:
            for name, (cmd, env, work) in ready.items():
                try:
                    with server(cmd, env, work, server_cpus):
                        results[name]["validation"] = validate(oracle, args)
                except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    results[name].update(verdict="run-failed", error=str(exc))
        rng = random.Random(args.seed)
        for i in range(0 if args.validate_only else args.warmup + args.reps):
            order = list(ready)
            rng.shuffle(order)
            for name in order:
                if results[name]["verdict"] != "correct":
                    continue
                cmd, env, work = ready[name]
                try:
                    point = measure(cmd, env, work, server_cpus, load_cpus, oracle,
                                    templates, args, i < args.warmup)
                    if i >= args.warmup:
                        results[name]["samples"].append(point)
                except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
                    results[name].update(verdict="run-failed", error=str(exc))
        for r in results.values():
            if r["verdict"] == "correct" and not args.validate_only:
                r["rps"] = runner.summarize([s["rps"] for s in r["samples"]])
                r["p99_us"] = runner.summarize([s["p99_us"] for s in r["samples"]])
            report["results"].append(r)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return int(any(r["verdict"] != "correct" for r in report["results"]))
