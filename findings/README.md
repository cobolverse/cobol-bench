# Findings

Minimal reproductions of bugs the suite found. Each is standard COBOL; the
expected output is what GnuCOBOL 3.2 and gcobol 15 both print.

| File | Expected | ferrobol | cobol2rust |
|---|---|---|---|
| `ferrobol-int-quotient.cbl` | `Q 000000003 R 000000001` | `R 000000000` | ok |
| `ferrobol-intermediate-scale.cbl` | `D 000.67` | `D 000.66` | ok |
| `stacked-when.cbl` | `HITS 1` | `HITS 0` | `HITS 0` |
| `compute-rounded.cbl` | `D 000.67` | parse error | parse error |
| `string-numeric.cbl` | `[ACCT021208          ]` | ok | `[ACCT21208           ]` |
