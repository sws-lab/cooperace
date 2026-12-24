"""The submitted schedule replayed on the final results, step by step; the cells where the replay and CoOpeRace's final
run differ; and the size of the search for the best schedule. Writes sigma0-steps.tsv, sigma0-verdicts.tsv,
rq1-cells.tsv and search-space.tsv (../data/README.md).

    python paper/measure/replay.py --out DIR
"""
from __future__ import annotations

import argparse
import math

import common as C
import numpy as np
import pandas as pd
from common import PROPS, VNAME


def steps(table, sigma0, out):
    rows, verdicts = [], []
    for p in PROPS:
        d, (_, E), x = table.P[p], table.times(p), table.replay(p, sigma0[p])
        used = np.zeros(d.n)                             # without C0; correct where the cell is still undecided
        decided = np.zeros(d.n, bool)
        for k, ((t, cap, accepted), (_, conf_cap, _)) in enumerate(zip(sigma0[p], C.caps(sigma0[p]), strict=True), 1):
            i = d.ti(t)
            reached, here = ~decided & (used < C.BUDGET), x["who"] == i
            raw = float(d.score[i][here].sum())
            rows.append(dict(property=p, step=k, tool=t, cap=conf_cap,
                             accepted="true,false" if len(accepted) == 2 else VNAME[next(iter(accepted))],
                             reached=int(reached.sum()), decided=int(here.sum()), wrong=int((here & ~d.ok[i]).sum()),
                             raw=raw, normalized=round(raw * table.weight[p], 2)))
            verdicts += [dict(property=p, step=k, tool=t, task=d.tasks[j], answer=VNAME[int(d.ans[i, j])],
                              cpu=round(float(d.end[i, j]), 3), start=round(float(x["el"][j] + C.C0), 2),
                              score=float(d.score[i, j])) for j in np.flatnonzero(here)]
            decided |= here
            used += np.where(decided, 0.0, np.minimum(E[i], cap))
    C.write(rows, out, "sigma0-steps.tsv")
    C.write(verdicts, out, "sigma0-verdicts.tsv")


def run_against_replay(table, sigma0, out):
    """The cells whose points, answer or deciding component differ between the replay and the final run."""
    a = pd.read_csv(C.DATA / "final-concurrency.tsv.gz", sep="\t", dtype=str, keep_default_na=False)
    run = a[a.tool == "cooperace"].copy()
    run["answer"] = run.status.str.extract(r"^(?:(?:witness[\w -]*|unconfirmed) \()?(true|false)")[0].fillna("")
    run = {(r.property, r.task): r for r in run.itertuples()}
    decider = {(r["property"], r["task"]): r["component"] for r in C.tsv(C.DATA / "cooperace-deciders.tsv")}
    rows = []
    for p in PROPS:
        d, (_, E), x = table.P[p], table.times(p), table.replay(p, sigma0[p])
        for j, task in enumerate(d.tasks):
            i, r = x["who"][j], run[p, task]
            sim = (d.tools[i], VNAME[int(d.ans[i, j])]) if i >= 0 else ("", "")
            act = (decider.get((p, task), ""), r.answer)
            if sim != act or x["pts"][j] != float(r.score):
                rows.append(dict(property=p, task=task, expected=r.expected, replay_decider=sim[0],
                                 replay_answer=sim[1], replay_score=float(x["pts"][j]),
                                 replay_end=round(float(x["el"][j] + (E[i, j] if i >= 0 else 0.0)), 2),
                                 run_decider=act[0], run_answer=act[1], run_score=float(r.score), run_status=r.status,
                                 run_category=r.category, run_cpu=r.cputime,
                                 difference=round((float(r.score) - x["pts"][j]) * table.weight[p], 4)))
    C.write(rows, out, "rq1-cells.tsv")


def search_space(table, out):
    """How many schedules the optimizer chooses from (sequences of distinct components, each with one of its candidate
    caps) and how many prefixes of schedules its search expands."""
    rows = []
    for p in PROPS:
        inst, r = table.instance(p), C.fit(table, p)[1]
        choices = {inst.tools[i]: len(inst.optl[i]) * len(inst.caps[i]) for i in inst.usable}
        subsets = [1]                                    # subsets[k]: sum over the k-subsets of the product of choices
        for c in choices.values():
            subsets = [x + c * y for x, y in zip([*subsets, 0], [0, *subsets], strict=True)]
        rows.append(dict(property=p, candidate_caps=", ".join(f"{t} {c}" for t, c in choices.items()),
                         schedules=sum(math.factorial(k) * x for k, x in enumerate(subsets)), prefixes=r.nodes,
                         seconds=round(r.seconds, 2)))
    rows.append(dict(property="all", candidate_caps="", schedules=sum(r["schedules"] for r in rows),
                     prefixes=sum(r["prefixes"] for r in rows), seconds=round(sum(r["seconds"] for r in rows), 2)))
    C.write(rows, out, "search-space.tsv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    table, sigma0 = C.final_table(), C.submitted()
    steps(table, sigma0, a.out)
    run_against_replay(table, sigma0, a.out)
    search_space(table, a.out)


if __name__ == "__main__":
    main()
