# COBOL Bench

[![bench](https://github.com/iladin/cobol-bench/actions/workflows/bench.yml/badge.svg)](https://github.com/iladin/cobol-bench/actions/workflows/bench.yml)

**How fast is the program your COBOL compiler made?**
🌐 **[iladin.github.io/cobol-bench](https://iladin.github.io/cobol-bench/)**: the race, the results, the traces.

Eight COBOL programs, built by four compilers, run, checked against the expected
output and timed. This measures the *programs the compilers produce*, not the
compilers. Every run is an OpenTelemetry trace, and the COBOL programs report
their own phases as spans.

| Compiler | What it is | Built with |
|---|---|---|
| [GnuCOBOL](https://gnucobol.sourceforge.io/) 3.2 | COBOL → C → gcc, the reference | `cobc -x -O2` |
| [gcobol](https://gcc.gnu.org/onlinedocs/gcobol/) 15.2 | GCC's COBOL front end | `gcobol -O2` |
| [cobol2rust](https://github.com/iladin/cobol2rust) 0.3.0 | COBOL → Rust → rustc | `rustc -C opt-level=3` |
| [ferrobol](https://github.com/iladin/ferrobol) | COBOL compiler in Rust, bytecode VM | `ferrobol prog.cbl` |

ferrobol runs on its bytecode VM here: its native back end (Cranelift) writes
Windows PE executables only, and the suite runs on Linux.

## Results

5 timed runs after 1 warm-up, median wall time, in the Docker image below on a
4-core Xeon @ 2.30 GHz (`results/latest.json`):

| program | GnuCOBOL | gcobol | cobol2rust | ferrobol |
|---|---:|---:|---:|---:|
| ARITH | 1.297 s | 3.178 s | 0.084 s | 0.742 s |
| MATRIX | 0.468 s | 1.118 s | 0.019 s | 0.278 s ≈ |
| MONEY | 0.335 s | 0.844 s | 0.636 s | 0.160 s ✗ |
| PACKED | 0.707 s | 2.005 s | 0.084 s | 0.892 s |
| SIEVE | 0.567 s | 1.371 s | 0.064 s | 1.127 s |
| SORT | 0.375 s | 0.827 s | 0.036 s | 0.464 s |
| STRINGS | 0.603 s | 0.898 s | 0.683 s ✗ | 1.017 s ≈ |
| TXN | 2.745 s | 6.686 s | 0.738 s | 1.931 s ≈ |
| **geomean vs GnuCOBOL** | 1.0× | 0.43× | 6.7× (7 correct) | 0.97× (7 correct) |

✗ = wrong output (not a result, see below); ≈ = same values, different DISPLAY format.

What stands out:

* **cobol2rust is 8–25× faster than GnuCOBOL** wherever its arithmetic is
  native integers (ARITH, MATRIX, PACKED, SIEVE, SORT), and slower where it does
  decimal fractions or strings (MONEY, STRINGS).
* **gcobol's programs are 1.5–2.8× slower than GnuCOBOL's** at `-O2`
  (2.3× on the geomean), on every program.
* **ferrobol's VM is roughly level with GnuCOBOL's native code**, and wins
  on ARITH, MATRIX and TXN.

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

COBOL has no OpenTelemetry SDK, and two of the four compilers have no `CALL`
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
docker build -t cobol-bench-tools docker        # Ubuntu 25.10: GnuCOBOL 3.2, gcobol 15, Rust
docker run --rm -v "$PWD":/bench -w /bench cobol-bench-tools \
  sh -c 'python3 -m cobench fetch && python3 -m cobench run'
python3 -m cobench report                         # the table again
python3 tools/build_site.py && python3 -m http.server -d site-build
```

* `fetch` clones cobol2rust and ferrobol at the commits pinned in
  `compilers.json` and builds ferrobol. `COBENCH_SRC_FERROBOL=/path` (and
  `_COBOL2RUST`) use a local checkout instead.
* `run --reps N --warmup N --programs a,b --compilers x,y`.
* `expect` rewrites `programs/*.expected` from GnuCOBOL. Review the diff before
  committing it: the reference can be wrong too.
* Behind a TLS-intercepting proxy, build the image with
  `--secret id=ca,src=/path/to/ca.crt`.

Adding a compiler is one entry in `compilers.json`: a version command, build
steps and a run command, with `{src}`, `{exe}`, `{work}` and `{root}`
placeholders.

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
| cobol2rust | `STRING` of a numeric DISPLAY item drops its leading zeros (`021208` → `21208`) | `findings/string-numeric.cbl` |
| ferrobol | DISPLAY of a positive signed field omits the `+`, and DISPLAY trims trailing spaces | (formatting only: "equivalent") |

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
