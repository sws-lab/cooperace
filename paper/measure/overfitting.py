"""How much of the score is fitted to the tasks: the hindsight gap, held-out scores, the ties among the schedules that
are best on the training cells, and schedules fitted under a smaller budget. Writes the files rq2-*.tsv, except
rq2-hindsight-split*.tsv, which prediction.py writes (../data/README.md).

    python paper/measure/overfitting.py --out DIR [--workers 4] [--without-ties]
"""
from __future__ import annotations

import argparse
import math

import common as C
import core
import numpy as np
import pandas as pd
from common import CATEGORY, PROPS

SEEDS = 20
FOLDS, GROUPS = "provenance folds (5)", "one group out (19)"
RANDOM, RANDOM19 = "random folds (5 sizes)", "random parts (19 group sizes)"
S = {}                                                   # what the forked jobs read: the table and the hold-out units


# ------------------------------------------------------------------ hold-out units: {unit: {property: test cells}}
def benchmark_groups():
    """({directory: group}, [groups]); the random parts depend on the order of the groups in groups.tsv."""
    group = {r["directory"]: r["group"] for r in C.tsv(C.DATA / "groups.tsv")}
    return group, list(dict.fromkeys(group.values()))


def deal(tasks, group):
    """The groups dealt into five folds, largest first, each into the fold with the fewest cells so far."""
    count = {}
    for p in PROPS:
        for t in tasks[p]:
            g = group[t.split("/")[1]]
            count[g] = count.get(g, 0) + 1
    folds, load = [set() for _ in range(5)], [0] * 5
    for g, n in sorted(count.items(), key=lambda x: -x[1]):
        i = load.index(min(load))
        folds[i].add(g)
        load[i] += n
    return folds


def random_parts(units, seed, *key):
    """The cells of each property permuted at random and cut into parts of the units' sizes."""
    parts = {u: {} for u in units}
    for k, p in enumerate(PROPS):
        sizes = [int(test[p].sum()) for test in units.values()]
        order = np.random.default_rng([seed, k, *key]).permutation(sum(sizes))
        for u, cells in zip(units, np.split(order, np.cumsum(sizes)[:-1]), strict=True):
            parts[u][p] = np.isin(np.arange(len(order)), cells)
    return parts


def schemes(table):
    group, names = benchmark_groups()
    G = {p: np.array([group[t.split("/")[1]] for t in d.tasks]) for p, d in table.P.items()}
    folds = deal({p: d.tasks for p, d in table.P.items()}, group)
    units = {FOLDS: {k: {p: np.isin(G[p], list(f)) for p in PROPS} for k, f in enumerate(folds)},
             GROUPS: {g: {p: G[p] == g for p in PROPS} for g in names}}
    units[RANDOM] = {(s, k): t for s in range(SEEDS) for k, t in random_parts(units[FOLDS], s).items()}
    units[RANDOM19] = {(s, k): t for s in range(SEEDS)
                       for k, t in enumerate(random_parts(units[GROUPS], s, 19).values())}
    return units, folds


# ------------------------------------------------------------------ jobs
def training_fit(job):
    scheme, unit, p, kw = job
    return C.fit(S["table"], p, train=~S["units"][scheme][unit][p], **kw)[0]


def extreme_fit(job):
    """The best (sign 1) or worst (sign -1) held-out score among the schedules that are best on the training cells and
    use the training fit's candidate caps: (schedule, search finished, proven limit)."""
    scheme, unit, p, sign = job
    table, test = S["table"], S["units"][scheme][unit][p]
    on_training, inst = table.instance(p, train=~test), table.instance(p)
    K = 1.0 + 2.0 * 32.0 * float(test.sum())             # larger than any difference on the held-out cells
    inst = core.Instance(inst.tools, inst.A, inst.E, np.where(test, sign * inst.S, K * inst.S), inst.OK, inst.opts,
                         B=inst.B, min_cap=inst.min_cap)
    inst.caps, inst.capsT = on_training.caps, on_training.capsT
    r = core.solve(inst, time_limit=300.0)
    return r.sched, bool(r.exhaustive), sign * (r.bound - K * table.points(p, r.sched, ~test))


def smaller_budget_fit(job):
    p, run = job
    schedule, r = C.fit(S["table"], p, run=run)
    return schedule, r.value


# ------------------------------------------------------------------ the measurements
def hindsight(table, out):
    sigma0 = C.submitted()
    opt = {p: C.fit(table, p)[0] for p in PROPS}
    n0, n1 = (table.normalized({p: table.points(p, s[p]) for p in PROPS}) for s in (sigma0, opt))
    C.write([dict(quantity="valF_sigma0", **C.rounded(n0)), dict(quantity="valF_opt", **C.rounded(n1)),
             dict(quantity="hindsight_gap", **C.rounded({p: n1[p] - n0[p] for p in n1}))], out, "rq2-hindsight.tsv")
    C.write([dict(conf=c, property=p, schedule=C.text(s[p])) for c, s in (("sigma0", sigma0), ("opt_F", opt))
             for p in PROPS], out, "rq2-hindsight-schedules.tsv")
    return opt, n1


def held_out(table, units, folds, fits, opt, optimum, out):
    w, wrong, total, rows = table.weight, [], {}, {}
    for (scheme, unit, p), schedule in fits.items():
        test = units[scheme][unit][p]
        held, best = table.points(p, schedule, test), table.points(p, opt[p], test)
        bad = table.wrong(p, schedule, test)
        wrong += [(scheme, unit, C.text(schedule), x) for x in bad]
        key = (scheme, unit[0] if isinstance(unit, tuple) else "")
        total.setdefault(key, dict.fromkeys(PROPS, 0.0))[p] += held
        rows.setdefault(scheme, []).append(dict(unit=str(unit), property=p, cells=int(test.sum()), heldout_raw=held,
                                                opt_F_raw=best, loss_raw=best - held,
                                                loss_norm=round((best - held) * w[p], 2), wrong=len(bad)))
    C.write([dict(r, groups=",".join(sorted(folds[int(r["unit"])]))) for r in rows[FOLDS]], out,
            "rq2-heldout-provenance-folds.tsv")
    C.write(rows[GROUPS], out, "rq2-heldout-groups.tsv")
    short = {FOLDS: "prov", GROUPS: "group", RANDOM: "rand"}
    C.write([dict(protocol=short[scheme], unit=str(unit), schedule=schedule, **x)
             for scheme, unit, schedule, x in wrong if scheme in short], out, "rq2-heldout-wrong.tsv")
    C.write([dict(seed=unit[0], part=unit[1], **x) for scheme, unit, _, x in wrong if scheme == RANDOM19], out,
            "rq2-heldout-random19-wrong.tsv")

    def count(scheme, seed=None):
        return sum(1 for s, unit, _, _ in wrong if s == scheme and (seed is None or unit[0] == seed))

    summary = []
    for scheme in (FOLDS, GROUPS):
        n = table.normalized(total[scheme, ""])
        summary.append(dict(protocol=scheme, statistic="", **C.rounded(n),
                            gap_category=round(optimum[CATEGORY] - n[CATEGORY], 2), wrong=count(scheme)))
    for scheme, name in ((RANDOM, "rq2-heldout-random.tsv"), (RANDOM19, "rq2-heldout-random19.tsv")):
        seeds = pd.DataFrame([dict(seed=s, **C.rounded(table.normalized(total[scheme, s])), wrong=count(scheme, s))
                              for s in range(SEEDS)])
        C.write(seeds, out, name)
        stats = []
        for stat in ("mean", "min", "max"):
            x = getattr(seeds, stat)()
            stats.append(dict(statistic=stat, **{p: round(x[p], 2) for p in [*PROPS, CATEGORY]},
                              gap_category=round(optimum[CATEGORY] - x[CATEGORY], 2), wrong=round(x.wrong, 2)))
        if scheme == RANDOM:
            summary += [dict(protocol="random folds (5), 20 seeds", **r) for r in stats]
        else:
            C.write(stats, out, "rq2-heldout-random19-summary.tsv")
    C.write(summary, out, "rq2-heldout.tsv")


def scaling(table, optimum, out, workers):
    """Schedules fitted under the budget 870 s * k/16, their caps scaled up to 870 s and scored there."""
    runs = [C.RUN * k / 16 for k in range(2, 17)]
    fits = dict(zip([(run, p) for run in runs for p in PROPS],
                    C.run_jobs(smaller_budget_fit, [(p, run) for run in runs for p in PROPS], workers), strict=True))
    rows = []
    for run in runs:
        raw, bad = {}, 0
        for p in PROPS:
            scaled = []
            for t, c, a in C.caps(fits[run, p][0], run - C.C0):
                c = C.BUDGET if c is None else math.ceil(c * C.RUN / run - 1e-9) + C.D
                scaled.append((t, float(c if c < C.BUDGET - 1 else C.BUDGET), a))
            raw[p] = table.points(p, scaled)
            bad += len(table.wrong(p, scaled))
        fitted, at_full = table.normalized({p: fits[run, p][1] for p in PROPS}), table.normalized(raw)
        rows += [dict(B_prime=round(run, 2), fraction=round(run / C.RUN, 4), property=p,
                      fitted_at_B_prime=round(fitted[p], 2), scaled_at_B=round(at_full[p], 2),
                      opt_F_at_B=round(optimum[p], 2), scaling_gap=round(optimum[p] - at_full[p], 2),
                      wrong_at_B=bad if p == CATEGORY else None) for p in fitted]
    C.write(rows, out, "rq2-scaling.tsv")


def ties(table, units, fits, opt, out, workers):
    """The held-out loss of the fits that opt(F) equals on the training cells, and of those it does not; for the two
    schemes by origin also the range over all schedules that are best on the training cells."""
    origin = (FOLDS, GROUPS)
    keys = [k for k in fits if k[0] in origin]
    ends = dict(zip([(*k, sign) for k in keys for sign in (1, -1)],
                    C.run_jobs(extreme_fit, [(*k, sign) for k in keys for sign in (1, -1)], workers), strict=True))
    other = {}
    for name, kw in (("fast-high", dict(tie="high")), ("core-low", dict(engine="core"))):
        for k, s in zip(keys, C.run_jobs(training_fit, [(*k, kw) for k in keys], workers), strict=True):
            other[(*k, name)] = s
    rows = []
    for (scheme, unit, p), schedule in fits.items():
        test = units[scheme][unit][p]
        train, best = ~test, opt[p]
        reached = table.points(p, schedule, train)
        assert table.points(p, best, train) <= reached + 1e-6
        tied = abs(table.points(p, best, train) - reached) < 1e-6
        fit, opt_f = table.points(p, schedule, test), table.points(p, best, test)
        r = dict(scheme=scheme, property=p, tied=tied, loss_raw=opt_f - fit, wrong=len(table.wrong(p, schedule, test)))
        if scheme in origin:
            r.update(fit_heldout=fit, optF_heldout=opt_f, optF_if_tied_heldout=opt_f if tied else fit)
            for name, sign in (("best", 1), ("worst", -1)):
                s, closed, limit = ends[scheme, unit, p, sign]
                assert abs(table.points(p, s, train) - reached) < 1e-6
                r.update({f"{name}_heldout": table.points(p, s, test), f"{name}_open": not closed,
                          f"{name}_limit": limit, f"wrong_{name}": len(table.wrong(p, s, test))})
            for name in ("fast-high", "core-low"):
                s = other[scheme, unit, p, name]
                assert abs(table.points(p, s, train) - reached) < 1e-6
                r.update({f"{name}_heldout": table.points(p, s, test), f"wrong_{name}": len(table.wrong(p, s, test))})
            inst = table.instance(p, train=train)
            r["not_returnable"] = tied and not all(c in inst.caps[inst.tools.index(t)] for t, c, _ in best)
            r["loss_tiebreak_raw"] = min(r["best_heldout"], opt_f) - fit if tied else 0.0
            r["loss_caps_raw"] = max(0.0, opt_f - r["best_heldout"]) if tied else 0.0
        rows.append(r)
    T = pd.DataFrame(rows)
    out_rows = []
    for scheme in dict.fromkeys(T.scheme):
        for p in [*PROPS, CATEGORY]:
            X = T[(T.scheme == scheme) & ((T.property == p) | (p == CATEGORY))]
            n = 1 if scheme in origin else SEEDS

            def norm(col, rows):
                return float(sum(x * table.weight[q] for x, q in zip(rows[col], rows.property, strict=True)))

            r = dict(scheme=scheme, property=p, fits=len(X), tied=int(X.tied.sum()),
                     loss_raw_tied=float(X[X.tied].loss_raw.sum()) / n,
                     loss_raw_untied=float(X[~X.tied].loss_raw.sum()) / n,
                     loss_norm_tied=round(norm("loss_raw", X[X.tied]) / n, 2),
                     loss_norm_untied=round(norm("loss_raw", X[~X.tied]) / n, 2), wrong_heldout=int(X.wrong.sum()))
            if scheme in origin:
                r.update(bound_fits_open=int(X.best_open.sum() + X.worst_open.sum()),
                         wrong_best=int(X.wrong_best.sum()), wrong_worst=int(X.wrong_worst.sum()))
                r.update({f"norm_{c}": round(norm(c, X), 2) for c in (
                    "best_limit", "worst_limit", "fit_heldout", "best_heldout", "worst_heldout",
                    "optF_if_tied_heldout", "fast-high_heldout", "core-low_heldout", "optF_heldout")})
                for c in ("loss_tiebreak", "loss_caps"):
                    r[f"{c}_raw"] = float(X[f"{c}_raw"].sum())
                    r[f"{c}_norm"] = round(norm(f"{c}_raw", X), 2)
                r.update({"tied_fits_optF_not_returnable": int(X.not_returnable.sum()),
                          "wrong_fast-high": int(X["wrong_fast-high"].sum()),
                          "wrong_core-low": int(X["wrong_core-low"].sum())})
            out_rows.append(r)
    C.write(out_rows, out, "rq2-ties.tsv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--without-ties", action="store_true", help="leave out rq2-ties.tsv, most of the running time")
    a = ap.parse_args()
    table = C.final_table()
    units, folds = schemes(table)
    S.update(table=table, units=units)
    opt, optimum = hindsight(table, a.out)
    scaling(table, optimum, a.out, a.workers)
    keys = [(scheme, unit, p) for scheme, us in units.items() for unit, test in us.items() for p in PROPS
            if test[p].any()]
    fits = dict(zip(keys, C.run_jobs(training_fit, [(*k, {}) for k in keys], a.workers), strict=True))
    held_out(table, units, folds, fits, opt, optimum, a.out)
    if not a.without_ties:
        ties(table, units, fits, opt, a.out, a.workers)


if __name__ == "__main__":
    main()
