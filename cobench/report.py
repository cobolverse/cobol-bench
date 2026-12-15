"""Results as a table: one row per program, one column per compiler."""

MARK = {"exact": "", "equivalent": "~", "wrong": " WRONG",
        "build-failed": "", "run-failed": "", "timeout": "", "unavailable": ""}
SHORT = {"build-failed": "no build", "run-failed": "crashed",
         "timeout": "timeout", "unavailable": "n/a", "unchecked": "?"}


def cell(res):
    if res is None:
        return "-"
    v = res.get("verdict", "?")
    w = res.get("wall")
    if w is None:
        return SHORT.get(v, v)
    return f"{w['median']:.3f}s{MARK.get(v, '?')}"


def table(rep, markdown=False):
    comps = list(rep["compilers"])
    progs = list(rep["programs"])
    by = {(r["program"], r["compiler"]): r for r in rep["results"]}
    head = ["program"] + comps
    rows = [[p] + [cell(by.get((p, c))) for c in comps] for p in progs]
    if markdown:
        out = ["| " + " | ".join(head) + " |",
               "|" + "|".join(["---"] + ["---:"] * len(comps)) + "|"]
        out += ["| " + " | ".join(r) + " |" for r in rows]
    else:
        widths = [max(len(str(x)) for x in col) for col in zip(head, *rows)]
        fmt = "  ".join("{:<%d}" % widths[0:1][0] if i == 0 else "{:>%d}" % w
                        for i, w in enumerate(widths))
        out = [fmt.format(*head)] + [fmt.format(*r) for r in rows]
    out.append("")
    out.append("median wall time of %d runs; ~ = same values, different "
               "DISPLAY format; WRONG = output differs" % rep.get("reps", 0))
    return "\n".join(out)
