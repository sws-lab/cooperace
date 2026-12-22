"""Exact first-verdict conf for CoOpeRace from a table of pre-run results (see README.md).

    python -I optimize.py --table DIR --out DIR [--tools ...] [--slack 1.3] [--pessimistic-memory]
        [--robust 1.0,1.3,1.3p] [--trust S|P] [--guards on|off] [--lint-gate on|off] [--decisions FILE]
        [--objective score|never-wrong] [--seed CONF] [--near CONF --max-changes K] [--folds]
        [--time-limit 600] [--min-cap 15] [--tie-caps low|high] [--props p,...] [--name id=Display]
        [--cooperace WORKTREE] [--freeze TSV | --count-also-excluded-tasks] [--svb DIR] [--provenance TSV] [--allow-partial] [--engine core|fast|lean]

Writes conf.json, conf.oldformat.json (the same schedule in the bracket mode), per-task.tsv, justify.tsv and
summary.json, which has per property the certificate: optimum, proven upper bound, whether the search was exhaustive.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as Bd  # noqa: E402
import core  # noqa: E402
import fastcore  # noqa: E402
import leanengine  # noqa: E402
import fvout as R  # noqa: E402
from build import L  # noqa: E402


def canonical(inst, sched, tie="low"):
    """Among caps that leave every task's deciding tool unchanged in every model, take the lowest (or highest)."""
    whos = lambda s: [core.evaluate(inst, s, m, detail=True)[1]["who"] for m in range(inst.M)]  # noqa: E731
    ref = whos(sched)
    out = list(sched)
    for j, (t, c, a) in enumerate(sched):
        cands = inst.caps[inst.tools.index(t)]
        for c2 in (cands if tie == "low" else cands[::-1]):
            trial = out[:j] + [(t, float(c2), a)] + out[j + 1:]
            if all((x == y).all() for x, y in zip(whos(trial), ref)):
                out = trial
                break
    return out


def fit(D, models, trust="S", never_wrong=False, seed=None, near=None, max_changes=None, time_limit=600.0,
        mask=None, tie="low", props=None, min_cap=15.0, log=print, engine="core"):
    """{prop: (schedule, core.Result, Instance)} of the exact search, fitted on the tasks of mask (default all)."""
    out = {}
    if engine != "core" and any(m.add is not None for m in models):
        raise SystemExit(f"--engine {engine} has no additive time model (--robust final); use --engine core")
    for p in (props or list(D.P)):
        extra = {}
        for s in (seed, near):
            if s and p in s:
                for t, c, _ in s[p]:
                    extra.setdefault(t, []).append(c)
        inst = D.instance(p, models, trust, mask=None if mask is None else mask[p], extra_caps=extra, min_cap=min_cap)
        seeds = [("seed", seed[p])] if seed and p in seed else []
        if near and p in near:
            seeds.append(("near", near[p]))
        eng = {"fast": fastcore, "lean": leanengine}.get(engine, core)
        r = eng.solve(inst, seeds=seeds, time_limit=time_limit, nowrong=never_wrong,
                      ref=near[p] if near else None, max_changes=max_changes if near else None)
        s = canonical(inst, r.sched, tie)
        if near and max_changes is not None and core.changes(near[p], s) > max_changes:
            s = r.sched
        assert abs(core.value(inst, s) - r.value) < 1e-6
        out[p] = (s, r, inst)
        log(f"{p}: {r.value:.1f} (bound {r.bound:.1f}, {'exhaustive' if r.exhaustive else 'time limit'}), "
            f"{r.nodes} nodes, {r.seconds:.1f} s, incumbent from {r.incumbent_from}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--tools", default=",".join(Bd.TOOLS))
    ap.add_argument("--slack", type=float, default=1.3, help="fit slack (one model)")
    ap.add_argument("--pessimistic-memory", action="store_true", help="fit under the pessimistic memory model")
    ap.add_argument("--robust", default="", help="fit the minimum over models, e.g. 1.0,1.3,1.3p (p: pessimistic); "
                    "final: the additive model of the final run (build.ADD_FINAL), for final tables")
    ap.add_argument("--trust", default="S", choices=["S", "P"])
    ap.add_argument("--guards", default="on", choices=["on", "off"]); ap.add_argument("--lint-gate", default="off", choices=["on", "off"])
    ap.add_argument("--decisions", default=str(Bd.DECISIONS))
    ap.add_argument("--objective", default="score", choices=["score", "never-wrong"])
    ap.add_argument("--seed", help="conf in build format: incumbent (lower bound) and its caps added to the candidates")
    ap.add_argument("--near", help="conf in build format for --max-changes"); ap.add_argument("--max-changes", type=int)
    ap.add_argument("--folds", action="store_true", help="also held-out score on the 5 provenance folds")
    ap.add_argument("--time-limit", type=float, default=600.0, help="seconds per property and fit")
    ap.add_argument("--min-cap", type=float, default=15.0); ap.add_argument("--tie-caps", default="low", choices=["low", "high"])
    ap.add_argument("--props", default=""); ap.add_argument("--name", action="append", default=[])
    ap.add_argument("--cooperace", default=str(Bd.COOPERACE),
                    help="commit of this repository (e.g. the tag svcomp27, the submitted version) or a directory "
                         "with src/cooperace/components.py and conf/witnesses.json (default: this checkout)")
    Bd.add_freeze_args(ap); Bd.add_data_args(ap)
    ap.add_argument("--svb", default=str(Bd.SVB)); ap.add_argument("--provenance", default=str(Bd.PROV))
    ap.add_argument("--allow-partial", action="store_true")
    ap.add_argument("--engine", default="core", choices=["core", "fast", "lean"],
                    help="fast: fastcore.py, same results; lean: leanengine.py (compiled Lean, verified)")
    a = ap.parse_args(argv)
    if (a.near is None) != (a.max_changes is None):
        ap.error("--near and --max-changes go together")
    a.freeze = Bd.freeze_arg(ap, a)
    t0 = time.time()
    D = Bd.Data(a.table, a.tools.split(","), a.decisions, a.guards == "on", a.lint_gate == "on", a.cooperace,
                dict(x.split("=", 1) for x in a.name), a.freeze, a.svb, a.allow_partial,
                allow_model_mismatch=a.allow_model_mismatch, replace=Bd.parse_replace(a.replace_rows),
                allow_excluded_cells=a.allow_excluded_cells)
    models = Bd.parse_models(a.robust) if a.robust else [Bd.Model(a.slack, a.pessimistic_memory)]
    D.check_models(models)
    seed = D.parse(json.loads(Path(a.seed).read_text())) if a.seed else None
    near = D.parse(json.loads(Path(a.near).read_text())) if a.near else None
    props = a.props.split(",") if a.props else list(D.P)
    kw = dict(trust=a.trust, never_wrong=a.objective == "never-wrong", seed=seed, near=near, max_changes=a.max_changes,
              time_limit=a.time_limit, tie=a.tie_caps, props=props, min_cap=a.min_cap, engine=a.engine)
    log = lambda s: print(s, file=sys.stderr, flush=True)  # noqa: E731
    res = fit(D, models, log=log, **kw)
    sched = {p: res[p][0] for p in props}
    for p in D.P:                                   # properties not optimized keep the seed's schedule (or none)
        sched.setdefault(p, (seed or {}).get(p, []))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    conf = {"properties": {p: D.emit(p, sched[p]) for p in D.P}}
    (out / "conf.json").write_text(json.dumps(conf, indent=2) + "\n")
    (out / "conf.oldformat.json").write_text(json.dumps(L.old_format(conf), indent=2) + "\n")
    assert D.parse(conf) == {p: [(t, float(c), acc) for t, c, acc in sched[p]] for p in D.P}, "emitted conf differs"
    rows, J, hidden = R.tables(D, sched, a.lint_gate == "on")
    rows.to_csv(out / "per-task.tsv", sep="\t", index=False); J.to_csv(out / "justify.tsv", sep="\t", index=False)
    summ = dict(provenance=D.provenance(models, ["optimize.py"] + list(sys.argv[1:] if argv is None else argv)),
                tools=D.tools, trust=a.trust, guards=a.guards, lint_gate=a.lint_gate, objective=a.objective,
                fit_models=[m.label() for m in models], seed=a.seed, near=a.near, max_changes=a.max_changes,
                schedule={p: R.sched_str(D, s) for p, s in sched.items()})
    summ["certificate"] = {p: dict(fit_value=res[p][1].value, upper_bound=res[p][1].bound, exhaustive=res[p][1].exhaustive,
                                   nodes=res[p][1].nodes, seconds=round(res[p][1].seconds, 1),
                                   incumbent_from=res[p][1].incumbent_from,
                                   other_caps_could_add_at_most=core.burn_bound(res[p][2]),
                                   candidate_caps={t: len(res[p][2].caps[i]) for i, t in enumerate(res[p][2].tools)
                                                   if i in res[p][2].caps},
                                   seed_fit_value=core.value(res[p][2], seed[p]) if seed and p in seed else None)
                           for p in props}
    summ.update(R.scores(D, sched))
    summ["wrong"] = R.wrong(D, sched); summ["hidden_by_order"] = hidden
    if a.folds:
        G, F = D.folds(a.provenance)
        tot = {s: {p: 0.0 for p in D.P} for s in (1.0, 1.3)}
        for k, fg in enumerate(F):
            test = {p: np.isin(G[p], list(fg)) for p in D.P}
            r = fit(D, models, mask={p: ~test[p] for p in D.P}, log=lambda s: log(f"fold {k}: {s}"), **kw)
            sf = {p: r[p][0] if p in r else sched[p] for p in D.P}
            for s in (1.0, 1.3):
                x = R.score(D, sf, Bd.Model(s), mask=test)
                for p in D.P:
                    tot[s][p] += x[p]
        summ["heldout"] = {str(s): R.norm(D, tot[s]) for s in tot}
    summ["seconds"] = round(time.time() - t0, 1)
    (out / "summary.json").write_text(json.dumps(summ, indent=1, default=str) + "\n")
    print(json.dumps({k: v for k, v in summ.items() if k not in ("hidden_by_order",)}, indent=1, default=str))


if __name__ == "__main__":
    main()
