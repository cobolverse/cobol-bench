"""Shared build and reproducibility helpers for the opt-in laboratory profiles."""
import hashlib
import re
import shutil
import subprocess
import time
from pathlib import Path
from . import runner


def pinned_checkout(url, revision, path, timeout):
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
        raise ValueError("a full immutable git revision is required")
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--object-format=" +
                    ("sha256" if len(revision) == 64 else "sha1"), str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "fetch", "-q", "--depth=1",
                    url, revision], check=True, timeout=timeout)
    subprocess.run(["git", "-C", str(path), "checkout", "-q", "--detach",
                    "FETCH_HEAD"], check=True)
    actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"],
                                     text=True).strip()
    if actual != revision:
        raise RuntimeError("checkout revision mismatch")
    return path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(spec, root, src, work, timeout):
    """Build in an independent directory; never overwrite the input source."""
    work.mkdir(parents=True)
    src_copy = work / src.name
    shutil.copyfile(src, src_copy)
    kw = dict(src=src_copy, exe=work / "prog", work=work, root=root, program=src.stem)
    env = runner.compiler_env(spec)
    start = time.monotonic()
    for step in spec.get("build", []):
        result = subprocess.run(runner.expand(step, **kw), cwd=work, env=env,
                                capture_output=True, text=True, timeout=timeout)
        if result.returncode:
            raise RuntimeError(runner._clean_err(result.stderr or result.stdout))
    return runner.expand(spec["run"], **kw), env, time.monotonic() - start
