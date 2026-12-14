"""Pool of candidate components for portfolio.py, as data: one row per tool of a table export.

    python -I pool.py --table DIR [--freeze TSV | --count-also-excluded-tasks] [--fm-tools DIR] [--stale-before 2026-11-01] --out POOL.tsv

Columns: tool, include (yes/no), reason, lineage, complete, run_date. Rule: a tool is excluded only as a
meta-verifier, i.e. when its fm-tools entry carries the label meta_tool in a competition participation, and CoOpeRace
itself. Incomplete runs (cells of the task list without a row) and runs older than --stale-before stay included and
are flagged: portfolio.py runs a missing row to its cap without an answer (so such a tool is never overvalued), and an
old run's validator confirmations come from older validator versions. Lineage (shared code base) is informative only.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import pandas as pd

FM = Path(os.environ.get("COOPERACE_FMTOOLS") or "unset-COOPERACE_FMTOOLS/fm-tools/data")
PROPS = {"no-data-race": "no-data-race", "unreach-call": "unreach-call", "no-overflow": "no-overflow",
         "valid-memsafety": "valid-memsafety"}

SELF = "cooperace"
LINEAGE = {"chyra": "Deagle", "iekke": "Deagle", "deagle": "CBMC", "thorn": "Theta", "symbolictheta": "Theta",
           "emergentheta": "Theta", "theta": "Theta", "uautomizer": "Ultimate", "ugemcutter": "Ultimate",
           "ukojak": "Ultimate", "utaipan": "Ultimate", "goblint-par": "Goblint", "goblint": "Goblint",
           "esbmc": "ESBMC", "esbmc-incr": "ESBMC", "esbmc-kind": "ESBMC", "ogchecker": "CPAchecker",
           "cpachecker": "CPAchecker", "nacpa": "CPAchecker", "moirae": "RacerF", "racerf": "Frama-C"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build as Bd
    ap.add_argument("--table", required=True); Bd.add_freeze_args(ap)
    ap.add_argument("--fm-tools", default=str(FM)); ap.add_argument("--stale-before", default="2026-11-01")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    a.freeze = Bd.resolve_freeze(a.table, Bd.freeze_arg(ap, a))
    print(Bd.table_info(a.table).line(), file=sys.stderr)
    Bd.check_pairing(a.table, Bd.L.freeze_universe(a.freeze), a.freeze, allow_excluded_cells=a.allow_excluded_cells)
    df = pd.read_parquet(Path(a.table) / "allconc.parquet", columns=["tool", "date", "subcat", "task"])
    df["prop"] = df.subcat.str.split(".").str[1]
    fz = pd.read_csv(a.freeze, sep="\t", dtype=str)
    U = {p: set(fz[fz.property == p].task) for p in PROPS}
    rows = []
    for t in sorted(df.tool.unique()):
        x = df[df.tool == t]
        miss = []
        for p in PROPS:
            have = set(x[x.prop == p].task) & U[p]
            if not have:
                miss.append(f"{p} absent")
            elif len(have) < len(U[p]):
                miss.append(f"{p} {len(U[p]) - len(have)} of {len(U[p])} missing")
        date = str(x.date.max())[:10]
        yml = Path(a.fm_tools) / f"{t}.yml"
        reason = []
        meta = t == SELF or (yml.exists() and re.search(r"^\s*-\s*meta_tool\s*$", yml.read_text(), re.M))
        if meta:
            reason.append("meta-verifier (fm-tools label meta_tool)" if t != SELF else "CoOpeRace itself")
        if not yml.exists():
            reason.append("no fm-tools entry")
        if date < a.stale_before:
            reason.append(f"stale run ({date})")
        if any("missing" in m for m in miss):
            reason.append("incomplete")
        elif miss:
            reason.append("enters only some properties")
        rows.append(dict(tool=t, include="no" if meta else "yes", reason="; ".join(reason) or "-",
                         lineage=LINEAGE.get(t, "-"), complete="yes" if not miss else "; ".join(miss),
                         run_date=date))
    pd.DataFrame(rows).to_csv(a.out, sep="\t", index=False)
    print(pd.DataFrame(rows).to_string(), file=sys.stderr)


if __name__ == "__main__":
    main()
