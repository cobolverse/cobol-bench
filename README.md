# COBOL Bench

[![bench](https://github.com/cobolverse/cobol-bench/actions/workflows/bench.yml/badge.svg)](https://github.com/cobolverse/cobol-bench/actions/workflows/bench.yml)

**How fast is the program your COBOL compiler made?**
🌐 **[cobolverse.github.io/cobol-bench](https://cobolverse.github.io/cobol-bench/)**: the race, the results, the traces.

Eight COBOL programs, built by six compilers, run, checked against the expected
output and timed. This measures the *programs the compilers produce*, not the
compilers. Every run is an OpenTelemetry trace, and the COBOL programs report
their own phases as spans.

| Compiler | What it is | Built with |
|---|---|---|
| [GnuCOBOL](https://gnucobol.sourceforge.io/) 3.2 | COBOL → C → gcc, the reference | `cobc -x -O2` |
| [gcobol](https://gcc.gnu.org/onlinedocs/gcobol/) 16.2 | GCC's COBOL front end | `gcobol -O2` |
| [cobol2rust](https://github.com/cobolverse/cobol2rust) 0.3.0 | COBOL → Rust → rustc | `rustc -C opt-level=3` |
| [ferrobol](https://github.com/cobolverse/ferrobol) | COBOL compiler in Rust: bytecode VM, and native code with Cranelift | `ferrobol prog.cbl`, `ferrobol prog.cbl --native` |
| [ourobol](https://github.com/cobolverse/ourobol) | COBOL compiler written in COBOL, self-hosting; COBOL → C → cc | `cc -O2` |
| [cobasm](https://github.com/cobolverse/cobasm) | COBOL → x86-64 assembly, static, no C library | `cobasm.py prog.cbl` |

ferrobol is measured twice, once with each of its back ends.

## Results

5 timed runs after 1 warm-up, median wall time, in the Docker image below on a
4-core Xeon @ 2.30 GHz (`results/latest.json`, measured 2026-12-29):

| program | GnuCOBOL | gcobol | cobol2rust | ferrobol VM | ourobol | ferrobol native | cobasm |
|---|---:|---:|---:|---:|---:|---:|---:|
| ARITH | 1.065 s | 6.128 s | 0.080 s | 0.964 s | 0.039 s | 0.067 s | 0.023 s |
| MATRIX | 0.441 s | 1.753 s | 0.020 s | 0.393 s | 0.006 s | 0.011 s | 0.004 s |
| MONEY | 0.310 s | 1.059 s | 0.058 s | 0.136 s ✗ | 0.091 s | 0.012 s ✗ | 0.002 s |
| PACKED | 0.670 s | 1.525 s | 0.081 s | 0.964 s | 0.038 s | 0.064 s | 0.023 s |
| SIEVE | 0.526 s | 3.407 s | 0.040 s | 1.905 s | 0.008 s | 0.035 s | 0.008 s |
| SORT | 0.286 s | 2.410 s | 0.057 s | 0.602 s | 0.003 s | 0.030 s | 0.003 s |
| STRINGS | 0.415 s | 2.074 s | 0.361 s | 1.228 s | 0.077 s | 0.253 s | 0.032 s |
| TXN | 2.529 s | 12.500 s | 0.306 s | 2.580 s | 0.154 s | 0.232 s | 0.062 s |
| **geomean vs GnuCOBOL** | 1.0× | 0.21× | 7.3× | 0.63× (7 correct) | 22× | 11× (7 correct) | 54× |

✗ = wrong output (not a result, see below).

What stands out:

* **cobasm's programs are the fastest here**: 54× GnuCOBOL's speed on the
  geomean, correct on all eight, and first on every program but SIEVE, where it
  is level with ourobol. It also keeps numbers as machine integers until
  something looks at their digits, and it starts no runtime: its programs are
  static binaries without a C library, and it writes the assembly itself.
* **ourobol, a compiler written in COBOL, is second**: 22×
  GnuCOBOL's speed on the geomean, and correct on all eight. On 2026-12-19 it
  was at 0.81×. It now keeps numbers whose digits nothing looks at as C
  integers ([ourobol#20](https://github.com/cobolverse/ourobol/pull/20)).
* **ferrobol's native back end is 11× GnuCOBOL** over the seven programs it gets
  right, with the same idea ([ferrobol#33](https://github.com/cobolverse/ferrobol/pull/33)).
  MONEY's cents are still wrong on both of its back ends.
* **cobol2rust is 5–22× faster than GnuCOBOL** except on STRINGS, where they
  are level. MONEY went from slower than GnuCOBOL to 5.4× faster
  ([cobol2rust#45](https://github.com/cobolverse/cobol2rust/pull/45)).
* **ferrobol's VM fell back**, most on SIEVE and STRINGS: 3.6× and 3.0× slower than
  GnuCOBOL, from 1.7× and 1.8× on 2026-12-19.
* **gcobol 16.2's programs are 2.3–8.4× slower than GnuCOBOL's** at `-O2`
  (4.7× on the geomean). gcobol 15.2 was 2.3× slower: built side by side in the
  same image, gcobol 16.2's ARITH, TXN and SORT took 2–3× as long.

The dates ran on different machines, so compare the ratios to GnuCOBOL,
not the seconds. Times of a few milliseconds are partly program start-up.

## The programs

All fixed-format COBOL, in the subset every compiler under test accepts today
(see "Portability" below). Each prints a few result lines, checked exactly.

| Program | Measures |
|---|---|
| `arith` | integer arithmetic on zoned decimal (`USAGE DISPLAY`) |
| `packed` | the same algorithm on `COMP-3`: the cost of the representation |
| `money` | fixed-point `V99` interest accrual with rounding, checked against Python's `decimal` |
| `sieve` | Sieve of Eratosthenes over a 2-million-entry `OCCURS` table |
| `sort` | insertion sort of 4,000 entries: compare, `MOVE`, subscripts |
| `matrix` | 120×120 signed matrix multiply in flat `OCCURS` tables |
| `strings` | `STRING`, `UNSTRING`, `INSPECT TALLYING/REPLACING` on CSV records |
| `txn` | a transaction processor: `EVALUATE`, out-of-line `PERFORM`, table updates |

## Telemetry from COBOL

COBOL has no OpenTelemetry SDK, and two of the six compilers have no `CALL`
to C, so the programs speak a three-word line protocol that every compiler
can produce with `DISPLAY`:

```cobol
           DISPLAY "OTEL ATTR bench.limit " LIMIT-N
           DISPLAY "OTEL SPAN-BEGIN sieve.mark"
      *>   ... the work ...
           DISPLAY "OTEL SPAN-END sieve.mark"
```

The runner (`cobench/`) reads stdout through a pseudo-terminal, so every
runtime flushes each line as it is written, stamps each line as it arrives,
and turns a BEGIN/END pair into a span. The trace looks like this:

```
cobench.suite
└─ cobench.compiler            cobol.compiler=gnucobol
   └─ cobench.benchmark        cobol.program=sieve
      ├─ cobench.build
      └─ cobench.run  ×6       process.exit_code, cpu, max RSS, cobench.verdict
         ├─ sieve.init         ← reported by the COBOL program
         ├─ sieve.mark
         └─ sieve.count
```

Metrics: `cobench.run.duration`, `cobench.run.cpu_time`,
`cobench.phase.duration`, `cobench.build.duration` (histograms) and
`cobench.run.max_rss` (gauge), with `cobol.compiler` / `cobol.program` /
`cobol.phase` attributes.

Both are always written as OTLP/JSON to `results/otel/{traces,metrics}.json`,
and sent over OTLP/HTTP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set
(`OTEL_EXPORTER_OTLP_HEADERS`, `OTEL_SERVICE_NAME` and
`OTEL_RESOURCE_ATTRIBUTES` are honoured). The exporter is ~250 lines of
standard-library Python, so the benchmark image needs no SDK. To look at a run
in Grafana:

```sh
docker compose -f docker/compose.yaml up -d      # grafana/otel-lgtm, UI on :3000
docker run --rm --network host -v "$PWD":/bench -w /bench \
  -e OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 \
  cobol-bench-tools python3 -m cobench run
```

## Running it

```sh
docker build -t cobol-bench-tools docker        # Ubuntu 26.10: GnuCOBOL 3.2, gcobol 16.2, Rust
docker run --rm -v "$PWD":/bench -w /bench cobol-bench-tools \
  sh -c 'python3 -m cobench fetch && python3 -m cobench run'
python3 -m cobench report                         # the table again
python3 tools/build_site.py && python3 -m http.server -d site-build
```

* `fetch` clones cobol2rust, ferrobol, ourobol and cobasm at the commits pinned in
  `compilers.json`, builds ferrobol, and bootstraps ourobol with gcobol. `COBENCH_SRC_FERROBOL=/path` (and
  `_COBOL2RUST`) use a local checkout instead.
* `run --reps N --warmup N --programs a,b --compilers x,y`.
* `expect` rewrites `programs/*.expected` from GnuCOBOL. Review the diff before
  committing it: the reference can be wrong too.
* Behind a TLS-intercepting proxy, build the image with
  `--secret id=ca,src=/path/to/ca.crt`.

Adding a compiler is one entry in `compilers.json`: a version command, build
steps and a run command, with `{src}`, `{exe}`, `{work}`, `{program}` and
`{root}` placeholders. A second back end of a compiler that is already there
`"shares"` its checkout.

## Compiler performance laboratory

The original batch table is still the default. The laboratory adds three
explicit tools; it does not overwrite the published result snapshot.

### Hardware counters and repeatable comparisons

```sh
python3 -m cobench fetch --compilers cobasm,cobgl,cobolpp
python3 -m cobench run --compilers cobasm,cobgl,cobolpp --perf --out build/lab
python3 -m cobench compare --compiler cobasm \
  --baseline 5575d879d9de3ef287c79263164e76335c2aabd6 \
  --candidate 8f9ebaa644c97d4f59e12084edb18f2afe736d16 \
  --programs arith,txn --reps 7 --seed 2026 --out build/paired.json
```

The batch runner checks **every** warmup and measured run. `--perf` runs a
separate, correctness-checked pass using Linux perf stat: cycles, instructions,
branches, branch misses, cache references/misses, context switches and CPU
migrations. Unavailable or unsupported counters are absent/null, never zero;
these profiled times are not the clean measurements. Install a kernel-matched
perf tool on a dedicated Linux host. Never elevate a shared runner's privileges
just to obtain counters. Very short tests are dominated by process startup
and stdout phase markers; use longer workloads for reliable speed comparisons.

The compare command fetches two full immutable git revisions into separate
temporary trees, builds both from the same source, randomizes the order within
each warmup and measured pair, and reports raw samples plus the median paired
baseline/candidate wall-time ratio. No incorrect sample contributes speed.
`--max-regression 5` optionally fails on a median wall-time increase over 5%;
only use a speed gate on quiet dedicated hardware. CI remains correctness-only.
For the optional guards below, use reviewed local tool checkouts and executable
paths. The JSON says which guards ran; absent guards are **not** passes.

```sh
python3 -m cobench compare --compiler cobasm \
  --baseline 5575d879d9de3ef287c79263164e76335c2aabd6 \
  --candidate 8f9ebaa644c97d4f59e12084edb18f2afe736d16 \
  --conformance ../cobol-conformance \
  --crustsmith ../crustsmith/target/release/crustsmith --fuzz-seeds 20
```

Conformance rejects lost passing probes; the existing conformance ferrobol
adapter tests its VM, not native code. Crustsmith uses its compiler-specific
compat generator, builds each seed through GnuCOBOL and both revisions, and
rejects newly wrong outputs or an entirely unverified set. Known baseline
misses stay visible. These guards support cobasm, cobol2rust, ferrobol and
ourobol; cobgl/cobolpp lack corresponding upstream profiles today and a
requested unsupported guard fails explicitly rather than pretending to pass.
Cobgl's contest-pinned C target rejects DISPLAY numeric storage in several
batch probes; record unsupported builds rather than rewriting their source.

### Common HTTP workload

```sh
# Fetch the selected compilers first; run on an isolated Linux network namespace
# with port 8080 free. No public port forwarding.
python3 -m cobench http --compilers cobasm,cobgl --validate-only
python3 -m cobench http --compilers cobasm,cobgl --connections 256 \
  --threads 1 --server-cores 1 --duration 5 --reps 5 --out build/http.json
```

This checks out the pinned HttpArena commit
`04cf9b090f6e607ea2223d8c4aa1720701488d67` and compiles the same
`frameworks/pot-cobol2rust/pot.cbl` unchanged for each backend, using its
pinned HTCPCP validator and templates. Each server has a new process group
and a disjoint set of CPUs from the load generator. The validator runs before
each load trial. Counts only correctly mixed 2xx/4xx results with no 5xx,
other statuses or load errors; records raw gcannon JSON, RPS and p99. Install
gcannon v0.17 or compatible (with JSON output) separately; `--validate-only`
does not need it. A compiler not able to build the shared source is reported
as such. The machine backend of cobol2rust requires a compatible cobfront
on PATH or COBOL2RUST_COBFRONT; install it separately as documented by that
compiler. Local measurements are **not** the official contest results.

### Telemetry integration

The full local `latest.json` and OTLP trace/metrics files remain authoritative.
To use the current trace-only [Cobcollect](https://github.com/cobolverse/cobcollect)
receiver linked to [Cobserve](https://github.com/cobolverse/cobserve), configure
its private queue, bearer token and static allowlist for service `cobench`,
scope `cobench` and the suite/program phase names; then use:

```sh
export COBENCH_OTEL_MODE=cobcollect
export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://127.0.0.1:4318/v1/traces
# set OTEL_EXPORTER_OTLP_HEADERS securely with the receiver's Bearer token
python3 -m cobench run --out build/lab
```

Set the environment variables in your shell before running. This explicit
mode splits traces into at most 128 spans per request, keeps the original
trace and parent IDs, and sends only the receiver's supported trace projection.
It retains **all** attributes and metrics in the local files, not the
collector's filtered store, and records per-batch outcomes including
partial acceptance. Normal OTLP mode remains unchanged. A 1,128-span trace
needs nine batches; use the store's paginated API for the full trace rather
than its 1,000-span UI limit. Adding a reviewed typed performance-attribute
allowlist and a metrics receiver to Cobcollect/Cobserve is a separate
contract change; no arbitrary trace attributes or proprietary data are
sent to their existing trace-only interface.

```sh
python3 -m unittest discover -s tests -v
```

## Correctness first

A fast wrong answer is not a result. Each program's output is compared with
`programs/NAME.expected`: **exact**, **equivalent** (same values, different
DISPLAY formatting, counted as correct), or **wrong** (left out of the
geomean). CI fails if a pair that was correct in `results/latest.json` stops
being correct (`tools/check_regressions.py`); speed changes never fail it.

The expected outputs are GnuCOBOL's, and gcobol agrees with every one of them.
MONEY is also recomputed independently (`tools/check_money.py`).

### What the suite found

Minimal reproductions are in `findings/`.

| Compiler | Finding | Repro |
|---|---|---|
| ferrobol | A quotient stored into an integer `PIC 9` field keeps its fraction: `COMPUTE Q = 7 / 2` displays 3 but holds 3.5, so `A - Q * 2` is 0 | `findings/ferrobol-int-quotient.cbl` |
| ferrobol | An intermediate quotient is cut to 2 decimals: `COMPUTE D = A / 3 + 0.005` gives 0.66, not 0.67 (MONEY's wrong cents) | `findings/ferrobol-intermediate-scale.cbl` |
| ferrobol, cobol2rust | Stacked `WHEN 1 WHEN 2 <statements>` runs the statements only for the last value | `findings/stacked-when.cbl` |
| ferrobol, cobol2rust | `COMPUTE X ROUNDED = ...` (the standard place) is a syntax error; both accept `ROUNDED` after the expression, which GnuCOBOL and gcobol reject | `findings/compute-rounded.cbl` |
| cobol2rust | `STRING` of a numeric DISPLAY item drops its leading zeros (`021208` → `21208`). Fixed: STRINGS is exact since cobol2rust `5cc4ca3` | `findings/string-numeric.cbl` |
| ferrobol | DISPLAY of a positive signed field omits the `+`, and DISPLAY trims trailing spaces. Fixed: every ferrobol output is exact since `ddfa03a` except MONEY | (formatting only: "equivalent") |
| gcobol 16.2 | Programs run 2–3× slower than the same programs built by gcobol 15.2 at `-O2` | any program, e.g. `programs/arith.cbl` |

### Portability

Writing one program for four compilers meant leaving out: `PERFORM VARYING`,
`DIVIDE ... REMAINDER`, `END-STRING`, `IF x NOT = y`, `WHEN a THRU b` and
subscripted operands of `ADD` (ferrobol); group-level and nested `OCCURS` and
`UNSTRING ... TALLYING IN` (cobol2rust); and file I/O, which has no common form
(ferrobol declares `FD` in WORKING-STORAGE, cobol2rust needs
`VALUE OF FILE-ID`). `HOLD` is a reserved word in gcobol. Modulo is done by
repeated subtraction, which also keeps every compiler's division off the stand
except where a program is about division.

## Layout

| Path | What |
|---|---|
| `programs/` | the benchmark programs and their expected output |
| `cobench/` | the runner: builds, runs, checks, times, exports OTLP |
| `compilers.json` | how to build and run with each compiler |
| `docker/` | the toolchain image, and a Grafana LGTM stack for the telemetry |
| `results/` | the committed results the site shows, with their OTLP files |
| `site/` | the GitHub Pages site (static; `tools/build_site.py` adds the data) |
| `findings/` | minimal reproductions of the bugs the suite found |
| `tools/` | site build, MONEY oracle, regression check |

Part of the [Awesome COBOL](https://github.com/iladin/Awesome-COBOL) family.
MIT licence.
