"""What the pre-run of the competition predicted for the submitted schedule, why the final run differs, and the best
schedule on the pre-run results scored on the final ones. Needs the pre-run results of November 2026, which are not in
this directory (../README.md). Writes rq1-prediction.tsv, rq1-reasons.tsv, rq1-links.tsv and rq2-hindsight-split*.tsv,
which hold only CoOpeRace's own schedules and sums over them.

    python paper/measure/prediction.py --prerun tables-1205-noesbmc --out DIR
"""
from __future__ import annotations

import argparse
import dataclasses
import time
from pathlib import Path

import common as C
import core
import pandas as pd
from common import CATEGORY, POOL, PROPS, VNAME
from data import answer_of
from fvlib import witness_required

LINKS = ("link_cost_model", "link_data", "link_model")


# the 3,099 cells of the pre-run the schedule was fitted on, with the expected verdicts
CELLS = C.REPO / "derivations/svcomp27/freeze-minus-open-mrs.tsv"


def prerun_table(folder, cells):
    a = pd.read_parquet(Path(folder) / "allconc.parquet")
    a = a[a.tool.isin(POOL)].rename(columns=dict(cat="category", cpu="cputime"))
    prop = {sub: p for p, sub in PROPS.items()}
    v = pd.read_parquet(Path(folder) / "table/validated-concurrency.parquet",
                        columns=["validator", "verifier", "subcategory", "task", "status"])
    v = v[(v.validator == "witnesslint") & v.verifier.isin(POOL) & (v.status != "done")]
    failed = {(r.verifier, prop.get(r.subcategory), r.task) for r in v.itertuples()}
    a = a.assign(property=a.subcat.map(prop))
    required = {(p, VNAME[verdict]) for p, verdict in witness_required(C.REPO)}
    return C.Table(a, cells, {(r.tool, r.property, r.task) for r in a.itertuples()
                              if (r.property, answer_of(r.status, r.category)[0]) in required} & failed)


def outcomes(table, p, schedule, inst=None):
    """{task: (component, answer, points, end)} of a replay."""
    d, inst = table.P[p], inst or table.whole[p]
    x, out = core.evaluate(inst, schedule, detail=True)[1], {}
    for j, t in enumerate(d.tasks):
        i = x["who"][j]
        out[t] = ((d.tools[i], VNAME[int(d.accepted[i, j])]) if i >= 0 else ("", "")) + (
            float(x["pts"][j]), float(x["el"][j] + (inst.E[0][i, j] if i >= 0 else 0.0)))
    return out


def final_run():
    """{(property, task): (component, answer, points, status, category, CPU time)} of CoOpeRace's final run."""
    a = pd.read_csv(C.DATA / "final-concurrency.tsv.gz", sep="\t", dtype=str, keep_default_na=False)
    a = a[a.tool == "cooperace"]
    answer = a.status.str.extract(r"^(?:(?:witness[\w -]*|unconfirmed) \()?(true|false)")[0].fillna("")
    decider = {(r["property"], r["task"]): r["component"] for r in C.tsv(C.DATA / "cooperace-deciders.tsv")}
    return {(r.property, r.task): (decider.get((r.property, r.task), ""), x, float(r.score), r.status, r.category,
                                   float(r.cputime)) for r, x in zip(a.itertuples(), answer, strict=True)}


def reason(pred, on_prerun, on_final, run):
    """Why a cell's result differs from its prediction: the first that applies."""
    decider, answer, _, status, _, cpu = run
    if status.startswith("witness-version mismatch"):
        return "witness version"
    if pred[1] and pred[:2] == (decider, answer):
        return "validation changed"
    if on_prerun[:3] != on_final[:3]:
        return "answer the pre-run did not have or lost"
    stopped = on_final[1] and not answer and cpu >= C.BUDGET
    answered = answer and not on_final[1] and on_final[3] >= C.BUDGET - 1e-6
    if pred[:3] != on_prerun[:3] or stopped or answered:
        return "CoOpeRace's own time or the budget edge"
    return "other"


def prediction(prerun, final, out):
    sigma0, run, rows, whole = C.submitted(), final_run(), [], {}
    for p in PROPS:
        # the prediction's cost model: 1 s per component, no start cost, a cap compared with the time including the 1 s
        earlier = [(t, c - C.D if c < C.BUDGET else C.RUN, a) for t, c, a in sigma0[p]]
        pred = outcomes(prerun, p, earlier, dataclasses.replace(prerun.whole[p], B=C.RUN))
        whole[p] = sum(x[2] for x in pred.values())
        on_prerun, on_final = outcomes(prerun, p, sigma0[p]), outcomes(final, p, sigma0[p])
        d, w = final.P[p], final.weight[p]
        for t, e in zip(d.tasks, d.expected, strict=True):
            a, b, c, r = pred[t], on_prerun[t], on_final[t], run[p, t]
            differs = (a[1], a[2]) != (r[1], r[2])
            rows.append(dict(property=p, predicted=a[2], final=r[2], differs=differs,
                             other_decider=not differs and a[0] != r[0], link_cost_model=b[2] - a[2],
                             link_data=c[2] - b[2], link_model=r[2] - c[2], normalized=round((r[2] - a[2]) * w, 4),
                             wrong_predicted=a[1] not in ("", VNAME[int(e)]), wrong_final=r[4] == "wrong",
                             reason=reason(a, b, c, r) if differs else ""))
    T = pd.DataFrame(rows)

    def norm(col):
        return final.normalized({p: float(T[T.property == p][col].sum()) for p in PROPS})

    all_cells = prerun.normalized(whole)
    predicted, cost, data, model, last = (norm(c) for c in ("predicted", *LINKS, "final"))
    out_rows = []
    for g in [*PROPS, CATEGORY]:
        X = T if g == CATEGORY else T[T.property == g]
        out_rows.append(dict(
            property=g, cells_19nov=sum(prerun.cells.values()) if g == CATEGORY else prerun.cells[g],
            predicted_19nov=round(all_cells[g], 1), cells_now=len(X), predicted=round(predicted[g], 1),
            valD_sigma0=round(predicted[g] + cost[g], 1), valF_sigma0=round(last[g] - model[g], 1),
            final=round(last[g], 1), final_minus_predicted=round(last[g] - predicted[g], 1),
            cost_model_part=round(cost[g], 1), data_part=round(data[g], 1), model_part=round(model[g], 1),
            raw_predicted=None if g == CATEGORY else X.predicted.sum(),
            raw_final=None if g == CATEGORY else X.final.sum(),
            wrong_predicted=int(X.wrong_predicted.sum()), wrong_final=int(X.wrong_final.sum())))
    C.write(out_rows, out, "rq1-prediction.tsv")

    def count(property, reason, X):
        return dict(property=property, reason=reason, cells=len(X), gained=int((X.normalized > 0).sum()),
                    lost=int((X.normalized < 0).sum()), raw=float((X.final - X.predicted).sum()),
                    normalized=round(X.normalized.sum(), 2))

    X = T[T.differs]
    C.write([count(p, r, x) for (p, r), x in X.groupby(["property", "reason"])]
            + [count(CATEGORY, r, x) for r, x in X.groupby("reason")]
            + [count(CATEGORY, "all differing cells", X),
               dict(property=CATEGORY, reason="same outcome, other decider", cells=int(T.other_decider.sum()), gained=0,
                    lost=0, raw=0.0, normalized=0.0)], out, "rq1-reasons.tsv")
    C.write([dict(link=c, cells=int((T[c] != 0).sum()), gained=int((T[c] > 0).sum()), lost=int((T[c] < 0).sum()),
                  normalized=round(sum(final.weight[p] * x for p, x in zip(T.property, T[c], strict=True)), 2))
             for c in LINKS],
            out, "rq1-links.tsv")


def split(preruns, final, out):
    """The best schedule on the pre-run results, scored on the final ones."""
    def score(schedules):
        return final.normalized({p: final.points(p, schedules[p]) for p in PROPS})

    def row(quantity, points, wrong="", seconds=""):
        return dict(quantity=quantity, **C.rounded(points), wrong=wrong, seconds=seconds)

    sigma0, opt = C.submitted(), {p: C.fit(final, p)[0] for p in PROPS}
    n0, n1 = score(sigma0), score(opt)
    rows = [row("val_F(sigma0)", n0, 0), row("val_F(opt(F))", n1, sum(len(final.wrong(p, opt[p])) for p in PROPS))]
    schedules, wrong = [], []
    for name, prerun in preruns.items():
        start = time.time()
        fits = {p: C.fit(prerun, p) for p in PROPS}
        s = {p: f[0] for p, f in fits.items()}
        n, bad = score(s), [dict(fit=name, **x) for p in PROPS for x in final.wrong(p, s[p])]
        rows += [row(f"val_D(opt(D)) fitted, {name}", prerun.normalized({p: f[1].value for p, f in fits.items()}),
                     seconds=round(time.time() - start, 1)),
                 row(f"val_F(opt(D)), {name}", n, len(bad)),
                 row(f"val_F(opt(F)) - val_F(opt(D)), {name}", {p: n1[p] - n[p] for p in n}),
                 row(f"val_F(opt(D)) - val_F(sigma0), {name}", {p: n[p] - n0[p] for p in n})]
        schedules += [dict(fit=name, property=p, schedule=C.text(s[p])) for p in PROPS]
        wrong += bad
    C.write(rows, out, "rq2-hindsight-split.tsv")
    C.write(schedules, out, "rq2-hindsight-split-schedules.tsv")
    C.write(wrong, out, "rq2-hindsight-split-wrong.tsv", ["fit", "prop", "task", "tool", "answer", "points"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prerun", required=True, help="directory with allconc.parquet and "
                                                   "table/validated-concurrency.parquet")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    final = C.final_table()
    counted = pd.DataFrame([dict(property=p, task=t, expected_verdict=VNAME[int(e)]) for p, d in final.P.items()
                            for t, e in zip(d.tasks, d.expected, strict=True)])
    prerun = prerun_table(a.prerun, pd.read_csv(CELLS, sep="\t", dtype=str))
    prediction(prerun, final, a.out)
    split({"D, 3,099 cells": prerun, "D, the 2,833 counted cells": prerun_table(a.prerun, counted)}, final, a.out)


if __name__ == "__main__":
    main()
