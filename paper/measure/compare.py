"""Compares measured tables with published ones (default: ../data/paper-numbers), value by value, without the columns
that hold running times. Exits with 1 if a value differs.

    python paper/measure/compare.py DIR [PUBLISHED]
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

TIMES = {"fit_seconds", "seconds"}


def main():
    measured = Path(sys.argv[1])
    published = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "data/paper-numbers"
    failed = False
    for f in sorted(measured.glob("*.tsv")):
        new, old = (pd.read_csv(d / f.name, sep="\t", dtype=str, keep_default_na=False) for d in (measured, published))
        if len(new) != len(old) or list(new.columns) != list(old.columns):
            failed = True
            print(f"{f.name}: {len(new)} rows with columns {', '.join(new.columns)}; published: {len(old)} rows with "
                  f"columns {', '.join(old.columns)}")
            continue
        differs = [(i, c) for c in old.columns if c not in TIMES for i in range(len(old)) if new[c][i] != old[c][i]]
        failed |= bool(differs)
        print(f"{f.name}: {len(old)} rows, {len(differs)} values differ")
        for i, c in differs[:5]:
            print(f"    row {i + 1}, {c}: {new[c][i]}, published {old[c][i]}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
