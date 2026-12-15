#!/usr/bin/env python3
"""An independent oracle for programs/money.cbl, in Python's decimal module.

The expected output files come from GnuCOBOL, and a reference can be wrong.
This recomputes MONEY's loan book with COBOL's rules spelled out (a V99
receiver truncates; "+ 0.005" makes that round half up) and compares the
result with programs/money.expected. Exit status 0 means they agree.
"""

from decimal import Decimal as D, ROUND_DOWN, getcontext
from pathlib import Path

getcontext().prec = 40


def cents(x):
    """Store into PIC ...V99: drop digits past the cents, as COBOL does."""
    return x.quantize(D("0.01"), rounding=ROUND_DOWN)


def main():
    book = interest = fees = D(0)
    band = tier = 0
    for _loan in range(20000):
        band = 0 if band + 1 > 996 else band + 1
        tier = 0 if tier + 1 > 12 else tier + 1
        principal = cents(D("1000.00") + band * D("137.29"))
        bp = 300 + tier * 25
        for _day in range(30):
            daily = cents(principal * bp / D(3650000) + D("0.005"))
            principal += daily
            interest += daily
            if daily > D(5):
                fee = cents(daily * 15 / D(1000) + D("0.005"))
                principal -= fee
                fees += fee
        book += principal
    got = {"BOOK": book, "INTEREST": interest, "FEES": fees}
    expected = Path(__file__).resolve().parent.parent / "programs" / "money.expected"
    ok = True
    for line in expected.read_text().splitlines():
        key, value = line.split()
        if D(value) != got[key]:
            print(f"{key}: expected file says {value}, Python says {got[key]}")
            ok = False
    print("money.expected agrees with the decimal oracle" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
