"""The exact optimum of a tool set on a pre-run table, with its held-out score (see README.md).

    python -I cands.py optimum NAME --tools a,b,.. --decisions readmit|dec16 --table T --out DIR

Model, objective and gate are those of the exact optimizer (optimizer/, imported, not copied): fvlib's first-verdict
model, trust S, guards on, lint gate on (the witness table conf/witnesses.json of this checkout, or of the commit or
directory given with --cooperace), robust objective = per property the minimum over slack 1.0, 1.3 and 1.3 with
pessimistic memory. Scores are normalized C.Concurrency points. The optimum is fitted on the whole table, and again
without each of the five provenance folds for the held-out score; score.py evaluates the result.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

OPT = Path(__file__).resolve().parents[2] / "optimizer"
sys.path.insert(0, str(OPT))
import optimize as O  # noqa: E402  (imports build, core, fastcore, fvout in the optimizer's order)
import build as Bd  # noqa: E402
import core  # noqa: E402
import fvout as R  # noqa: E402
from build import L, VNAME  # noqa: E402

HERE = Path(__file__).resolve().parent
ALL8 = ["goblint", "sv-sanitizers", "ikos-conc", "ugemcutter", "dartagnan", "deagle", "theta", "saf"]
ALL = ALL8 + ["iekke"]
# The task list: the freeze without the 53 cells of the tasks that three sv-benchmarks merge requests changed after it
FREEZE = HERE / "freeze-minus-open-mrs.tsv"
DEC = {"dec16": HERE / "decisions-2026-11-16.json", "readmit": HERE / "decisions-readmit.json"}
MODELS = Bd.parse_models("1.0,1.3,1.3p")
NAMES = {"saf": "SAF"}
TIME_LIMIT = 600.0


EXTRA_PROV = {}  # added to the provenance record by wrappers (gridopt.py: the cap grid)
DATA_KW = {}     # build.Data options from the command line (--allow-model-mismatch, --replace-rows, --cooperace, ...)


def data(table, tools=ALL, dec="readmit"):
    """The table with the decisions applied. FREEZE None: the table's own list (build.resolve_freeze: the manifest's,
    or the reduced list for a pre-run table)."""
    return Bd.Data(table, tools, DEC[dec], True, True, DATA_KW.get("cooperace", Bd.COOPERACE), NAMES,
                   str(FREEZE) if FREEZE else None, **{k: v for k, v in DATA_KW.items() if k != "cooperace"})


def sched_json(s):
    return {p: [[t, c, sorted(VNAME[int(v)] for v in a)] for t, c, a in x] for p, x in s.items()}


def sched_unjson(j):
    return {p: [(t, float(c), frozenset(L.V[v] for v in a)) for t, c, a in x] for p, x in j.items()}


# ------------------------------------------------------------------ scoring
def evaluate(D, s):
    """Fitted scores on the whole table, wrong answers delivered in any of the three models."""
    raw = {m.label(): R.score(D, s, m) for m in MODELS + [Bd.Model(1.5)]}
    rob = {p: min(raw[m.label()][p] for m in MODELS) for p in D.P}
    wrong = sorted(set().union(*(R.wrong(D, s, m) for m in MODELS)))
    return dict(s10=R.norm(D, raw["1"]), s13=R.norm(D, raw["1.3"]), s13p=R.norm(D, raw["1.3 pess"]),
                s15=R.norm(D, raw["1.5"]), robust=R.norm(D, rob), wrong=wrong)


def heldout(D, scheds):
    """scheds: one schedule dict per fold (fitted without that fold). Score on the fold, summed."""
    G, F = D.folds()
    tot = {x: {p: 0.0 for p in D.P} for x in (1.0, 1.3)}
    wrong = []
    for k, fg in enumerate(F):
        test = {p: np.isin(G[p], list(fg)) for p in D.P}
        for x in (1.0, 1.3):
            r = R.score(D, scheds[k], Bd.Model(x), mask=test)
            for p in D.P:
                tot[x][p] += r[p]
        for p, d in D.P.items():
            A, E = D.times(p, Bd.Model(1.0))
            _, det = L.evaluate(d, scheds[k][p], A, E, detail=True)
            wrong += [f"fold {k} {p}:{d.tasks[j]} {VNAME[int(A[w, j])]} by {d.tools[w]}"
                      for j, w in enumerate(det["who"]) if w >= 0 and test[p][j] and not d.ok[w, j]]
    return dict(h10=R.norm(D, tot[1.0]), h13=R.norm(D, tot[1.3]), hwrong=wrong)


def masks(D):
    """[None] (whole table) + per fold the training mask {prop: bool}."""
    G, F = D.folds()
    return [None] + [{p: ~np.isin(G[p], list(fg)) for p in D.P} for fg in F]


def build_conf(D, s):
    """A schedule as a CoOpeRace build conf: the emitted conf with "witnessLint": true after "firstVerdict" in every
    property, as conf/svcomp27-fv-theta.json has it."""
    props = {}
    for p in D.P:
        e = D.emit(p, s[p])
        props[p] = {k: v for k, v in e.items() if k == "firstVerdict"}
        props[p]["witnessLint"] = True
        props[p].update({k: v for k, v in e.items() if k not in ("firstVerdict", "witnessLint")})
    return {"properties": props}


# ------------------------------------------------------------------ exact optima
def optimum(table, tools, dec, out):
    D = data(table, tools, dec)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    D.check_models(MODELS)
    res = {"provenance": {**D.provenance(MODELS), **EXTRA_PROV}, "tools": tools, "decisions": dec, "time_limit": TIME_LIMIT,
           "freeze": str(D.freeze), "fits": []}
    print(f"[{out.name}] task list {D.freeze}, models {', '.join(m.label() for m in MODELS)}, implementation "
          f"{D.impl['commit'] or D.impl['source']}", file=sys.stderr, flush=True)
    for k, m in enumerate(masks(D)):
        t0 = time.time()
        r = O.fit(D, MODELS, trust="S", time_limit=TIME_LIMIT, mask=m, min_cap=15.0, engine="fast",
                  log=lambda s, k=k: print(f"[{out.name} fit {k}] {s}", file=sys.stderr, flush=True))
        s = {p: r[p][0] for p in D.P}
        res["fits"].append(dict(fold=None if k == 0 else k - 1, sched=sched_json(s), seconds=round(time.time() - t0, 1),
                                cert={p: dict(value=r[p][1].value, bound=r[p][1].bound, exhaustive=r[p][1].exhaustive,
                                              other_caps_could_add_at_most=core.burn_bound(r[p][2]))
                                      for p in D.P}))
        if k == 0:
            (out / "conf.json").write_text(json.dumps({"properties": {p: D.emit(p, s[p]) for p in D.P}}, indent=2) + "\n")
        (out / "fits.json").write_text(json.dumps(res, indent=1) + "\n")
    (out / "done").write_text("ok\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["optimum"]); ap.add_argument("name", nargs="?")
    ap.add_argument("--table", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--tools", default=",".join(ALL8)); ap.add_argument("--decisions", default="readmit", choices=list(DEC))
    ap.add_argument("--freeze", help="task list (default: the table's manifest; for a pre-run table "
                    "without one the reduced list)")
    ap.add_argument("--robust", default="1.0,1.3,1.3p", help="fitted models (build.parse_models; final: the additive "
                    "model of the final run)")
    ap.add_argument("--cooperace", default=str(Bd.COOPERACE), help="commit of this repository or directory")
    ap.add_argument("--allow-excluded-cells", action="store_true")
    Bd.add_data_args(ap)
    a = ap.parse_args(argv)
    global FREEZE, MODELS
    FREEZE = Path(a.freeze) if a.freeze else None
    MODELS = Bd.parse_models(a.robust)
    DATA_KW.update(cooperace=a.cooperace, allow_model_mismatch=a.allow_model_mismatch,
                   replace=Bd.parse_replace(a.replace_rows), allow_excluded_cells=a.allow_excluded_cells)
    optimum(a.table, a.tools.split(","), a.decisions, a.out)


if __name__ == "__main__":
    main()
