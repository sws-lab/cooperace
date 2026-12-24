"""What each component contributes: the best schedule of every coalition of the components (the scheduled game), the
oracle over it (the oracle game), removal costs, Shapley values and pair interactions; and the best schedules once
more with the components' wrong verdicts deleted. Writes the files rq3-*.tsv (../data/README.md).

    python paper/measure/contributions.py --out DIR [--workers 4]
"""
from __future__ import annotations

import argparse
import sys
from math import factorial
from pathlib import Path

import common as C
import numpy as np
from common import CATEGORY, POOL, PROPS

sys.path.insert(0, str(C.PAPER / "tables"))
import make_tables as mt  # noqa: E402

N = len(POOL)
ALL = 2 ** N - 1
S = {}                                                   # the table the forked jobs read


def members(mask):
    return [t for i, t in enumerate(POOL) if mask >> i & 1]


def coalition_fit(job):
    p, mask = job
    schedule, r = C.fit(S["table"], p, players=members(mask))
    return schedule, r


def oracle_scores(table, p):
    """Per component and cell the score of an accepted answer within the budget, 0 if there is none or it is wrong."""
    d, (A, E) = table.P[p], table.times(p)
    V = np.zeros((N, d.n))
    for t, o in table.whole[p].opts.items():
        if o:
            i = d.ti(t)
            V[POOL.index(t)] = np.where(np.isin(A[i], list(o[0])) & (E[i] <= C.BUDGET), np.maximum(d.score[i], 0), 0)
    return V


def coalitions(table, out, name, workers):
    """Every coalition's value in both games, per property: {property: [value by mask]} twice."""
    S["table"] = table
    present = {p: sum(1 << i for i, t in enumerate(POOL) if t in d.tools) for p, d in table.P.items()}
    jobs = sorted({(p, mask & present[p]) for p in PROPS for mask in range(1, ALL + 1) if mask & present[p]})
    fits = dict(zip(jobs, C.run_jobs(coalition_fit, jobs, workers), strict=True))
    v, o, rows = {p: np.zeros(ALL + 1) for p in PROPS}, {p: np.zeros(ALL + 1) for p in PROPS}, []
    for p in PROPS:
        scores = oracle_scores(table, p)
        for mask in range(1, ALL + 1):
            if not mask & present[p]:
                continue
            schedule, r = fits[p, mask & present[p]]
            v[p][mask] = r.value
            o[p][mask] = scores[[i for i in range(N) if mask >> i & 1]].max(axis=0).sum()
            rows.append(dict(property=p, mask=mask, components=",".join(members(mask)), size=len(members(mask)),
                             V_raw=v[p][mask], oracle_raw=o[p][mask], oracle_minus_V_raw=o[p][mask] - v[p][mask],
                             V_norm=round(v[p][mask] * table.weight[p], 3),
                             oracle_norm=round(o[p][mask] * table.weight[p], 3),
                             wrong=len(table.wrong(p, schedule)), closed=r.exhaustive, bound=r.bound,
                             fit_seconds=round(r.seconds, 2), schedule=C.text(schedule)))
    C.write(rows, out, name)
    return v, o


def shapley(v):
    weight = [factorial(s) * factorial(N - s - 1) / factorial(N) for s in range(N)]
    return np.array([sum(weight[bin(m).count("1")] * (v[m | 1 << i] - v[m]) for m in range(ALL + 1) if not m >> i & 1)
                     for i in range(N)])


def components(table, v, o, out):
    """Per property and for the category, all in normalized points."""
    w, sigma0 = table.weight, C.submitted()
    v, o = ({p: g[p] * w[p] for p in PROPS} for g in (v, o))
    own = {p: [d.score[d.ti(t)].sum() * w[p] if t in d.tools else 0.0 for t in POOL] for p, d in table.P.items()}
    whole = table.normalized({p: table.points(p, sigma0[p]) for p in PROPS})
    without = [table.normalized({p: table.points(p, [x for x in sigma0[p] if x[0] != t]) for p in PROPS}) for t in POOL]
    for g in (v, o, own):
        g[CATEGORY] = np.sum([g[p] for p in PROPS], axis=0)
    rows, summary = [], []
    for g in [*PROPS, CATEGORY]:
        phi, phi_o = shapley(v[g]), shapley(o[g])
        rows += [dict(game=g, component=t, **C.rounded(dict(
            own_score=own[g][i], V_alone=v[g][1 << i], removal_kept=whole[g] - without[i][g],
            removal_reopt=v[g][ALL] - v[g][ALL ^ 1 << i], shapley=phi[i], oracle_alone=o[g][1 << i],
            oracle_removal=o[g][ALL] - o[g][ALL ^ 1 << i], oracle_shapley=phi_o[i]))) for i, t in enumerate(POOL)]
        summary.append(dict(game=g, **C.rounded(dict(V_N=v[g][ALL], oracle_N=o[g][ALL],
                                                     oracle_minus_V=o[g][ALL] - v[g][ALL], valF_sigma0=whole[g],
                                                     sum_shapley=phi.sum())),
                            monotone_violations=sum(int(v[g][m | 1 << i] < v[g][m] - 1e-9) for m in range(ALL + 1)
                                                    for i in range(N))))
    C.write(rows, out, "rq3-components.tsv")
    C.write(summary, out, "rq3-summary.tsv")


def decider(table, p, task, schedule):
    """What the schedule does with a task: the step that decides it."""
    x, d = table.replay(p, schedule), table.P[p]
    j = d.tasks.index(task)
    if x["who"][j] < 0:
        return "no verdict"
    t = d.tools[x["who"][j]]
    step = [s[0] for s in schedule].index(t) + 1
    return f"{t} (step {step} of {len(schedule)}) answers {C.VNAME[int(d.accepted[x['who'][j], j])]}"


def derived(table, out):
    """The tables that tables/make_tables.py computes from the coalitions and the results tables."""
    read = mt.read
    mt.read = lambda name: C.tsv(Path(out) / Path(name).name) if name.startswith("paper-numbers/") else read(name)
    rows = []
    for r in mt.interactions():
        raw = "" if r["property"] == CATEGORY else int(r["max_second_diff"] / mt.norm_factor(r["property"]))
        rows.append(dict(game=r["game"], property=r["property"], i=r["i"], j=r["j"], index=f"{float(r['index']):.2f}",
                         max_second_diff=f"{float(r['max_second_diff']):.2f}", max_second_diff_raw=raw,
                         max_coalition=r["max_coalition"], positive_second_diffs=r["positive_second_diffs"],
                         second_diffs=r["second_diffs"]))
    C.write(rows, out, "rq3-interactions.tsv")
    C.write([dict(property=r["property"], task=r["task"], directory=r["directory"], goblint_raw=r["goblint_raw"],
                  others_raw=r["others_raw"], loss_norm=f"{float(r['loss']):.2f}") for r in mt.goblint_unique()], out,
            "rq3-goblint-unique.tsv")
    sigma0, rows = C.submitted(), []
    opt = {p: C.fit(table, p)[0] for p in PROPS}
    for r in mt.wrong_component_verdicts():
        p, task = r["property"], r["task"]
        d = table.P[p]
        rows.append(dict(component=r["tool"], property=p, task=task, verdict=r["status"], cputime=r["cputime"],
                         score=r["score"], accepted=bool(d.accepted[d.ti(r["tool"]), d.tasks.index(task)]),
                         sigma0=decider(table, p, task, sigma0[p]), opt_F=decider(table, p, task, opt[p])))
    C.write(rows, out, "rq3-wrong-verdicts.tsv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    table = C.final_table()
    v, o = coalitions(table, a.out, "rq3-coalitions.tsv", a.workers)
    components(table, v, o, a.out)
    coalitions(C.final_table(without_wrong=True), a.out, "rq3-coalitions-nowrong.tsv", a.workers)
    derived(table, a.out)


if __name__ == "__main__":
    main()
