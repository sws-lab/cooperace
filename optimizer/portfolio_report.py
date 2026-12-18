"""Report on a portfolio.py output directory: Markdown and TSV tables.

    python -I portfolio_report.py --dir PORTFOLIO_OUT --out DIR [--track iekke] [--near-n 7] [--set-n 7]
        [--set [name=]a,b,c ...] [--compare-set name=a,b,c ...] [--pool POOL.tsv] [--no-eval] [--no-swaps]
        [--table DIR --freeze TSV --robust ... --cache DIR --jobs 4 --engine core --time-limit-inner S]

Sections: the curve n = 1..8 (set, robust value, values at slack 1.0 and 1.3, gain over n-1, status, gap);
nestedness (does the best n-set contain the best (n-1)-set, which tools enter and leave, at which n the --track tools
are optimal); the near-optimal sets at --near-n and each tool's frequency among them; for the optimal --set-n set and
every --set: leave-one-out, each member's standalone value and rank in the pool, and the best "replace X by Y" swap
(one Evaluator.total_many batch per set); comparison rows for --compare-set and the output's fixed sets; fitted
against held-out per n when the search ran with --folds.

The Evaluator (portfolio.Evaluator, with the output's cache) is built from the options in the output's
summary.json (argv), each overridable here; --no-eval skips the sections that need new evaluations.
Writes report.md and curve.tsv, nested.tsv, track.tsv, near-n<N>.tsv, near-freq-n<N>.tsv, set-<name>.tsv,
swaps-<name>.tsv, compare-sets.tsv, folds.tsv into --out.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


# ------------------------------------------------------------------ inputs
def tools_of(x):
    if isinstance(x, (list, tuple)):
        return sorted(x)
    return sorted(t for t in str(x).split(",") if t and t != "nan")


def key(s):
    return ",".join(sorted(s))


def read_tsv(d, name):
    f = Path(d) / name
    return pd.read_csv(f, sep="\t") if f.exists() else None


def model_value(r, which):
    """Value of an Evaluator.total result in a model: which in ('1.0', '1.3'); falls back to the robust value."""
    m = r.get("models") or {}
    for k in ((["1", "1.0"] if which == "1.0" else ["1.3"])):
        if k in m:
            return float(m[k])
    return float(r["value"])


def named(spec):
    name, eq, rest = spec.partition("=")
    return (name, tools_of(rest)) if eq else (None, tools_of(spec))


def fnum(x, nd=1):
    if x is None or (isinstance(x, float) and x != x) or x == "":
        return ""
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, (int, float)):
        return f"{x:.{nd}f}" if isinstance(x, float) else str(x)
    return str(x)


def md_table(df, nd=1):
    if df is None or not len(df):
        return "(none)\n"
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(fnum(r[c], nd).replace("|", "/").replace(",", ", ") for c in cols) + " |")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ sections
def curve_section(curve):
    c = curve.sort_values("n").copy()
    c["tools"] = [key(tools_of(t)) for t in c.tools]
    if "gain" not in c.columns or c.gain.isna().all():
        c["gain"] = c.value.diff()                     # else the search's own gain, from unrounded values
    cols = [x for x in ("n", "tools", "value", "v10", "v13", "gain", "wrong", "status", "gap") if x in c.columns]
    return c[cols].rename(columns={"value": "robust", "v10": "slack 1.0", "v13": "slack 1.3"})


def nested_section(curve, track):
    c = curve.sort_values("n")
    rows, prev = [], None
    for _, r in c.iterrows():
        s = set(tools_of(r.tools))
        if prev is not None:
            rows.append(dict(n=int(r.n), nested=prev <= s, enters=key(s - prev), leaves=key(prev - s)))
        prev = s
    T = []
    for t in track:
        ns = [int(r.n) for _, r in c.iterrows() if t in tools_of(r.tools)]
        T.append(dict(tool=t, optimal_at_n=",".join(map(str, ns)) or "never",
                      first_n=ns[0] if ns else "", always_after_first=bool(ns) and ns == [n for n in c.n if n >= ns[0]]))
    return pd.DataFrame(rows), pd.DataFrame(T)


def near_section(near, n):
    x = near[near.n == n].copy() if near is not None else pd.DataFrame()
    if not len(x):
        return x, pd.DataFrame()
    x["tools"] = [key(tools_of(t)) for t in x.tools]
    x = x.sort_values(["value", "tools"], ascending=[False, True])
    cnt = {}
    for t in x.tools:
        for a in tools_of(t):
            cnt[a] = cnt.get(a, 0) + 1
    f = pd.DataFrame([dict(tool=a, sets=k, share=k / len(x)) for a, k in cnt.items()])
    f = f.sort_values(["sets", "tool"], ascending=[False, True])
    cols = [c for c in ("tools", "value", "below_best", "exhaustive") if c in x.columns]
    return x[cols], f


def set_section(ev, S, pool, swaps=True):
    """Leave-one-out, standalone value and rank, best swap per member; one total_many batch."""
    S = sorted(S)
    loo = [[t for t in S if t != x] for x in S]
    singles = [[t] for t in pool]
    sw = [(x, y, sorted([t for t in S if t != x] + [y])) for x in S for y in pool if y not in S] if swaps else []
    batch = [S] + loo + singles + [s for _, _, s in sw]
    R = ev.total_many(batch)
    v = {key(tools_of(r["tools"])): r for r in R}
    base = v[key(S)]["value"]
    single = sorted(((v[t]["value"], t) for t in pool), reverse=True)
    rank = {t: i + 1 for i, (_, t) in enumerate(single)}
    rows, swrows = [], []
    for x in S:
        rest = [t for t in S if t != x]
        st = v[x]["value"] if x in v else ev.total([x])["value"]
        row = dict(member=x, without=v[key(rest)]["value"], loss=base - v[key(rest)]["value"], standalone=st,
                   pool_rank=rank.get(x, ""))
        cand = [(v[key(s)]["value"], y) for xx, y, s in sw if xx == x]
        if cand:
            bv, by = max(cand)
            row.update(best_swap=by, after_swap=bv, swap_gain=bv - base)
        rows.append(row)
    for x, y, s in sw:
        swrows.append(dict(out=x, into=y, value=v[key(s)]["value"], gain=v[key(s)]["value"] - base))
    sw_df = pd.DataFrame(swrows)
    if len(sw_df):
        sw_df = sw_df.sort_values(["value", "out", "into"], ascending=[False, True, True])
    return base, v[key(S)], pd.DataFrame(rows), sw_df


def folds_section(curve, folds):
    ho = [c for c in curve.columns if c.startswith("heldout_")]
    if not ho:
        return None
    c = curve.sort_values("n")
    out = c[["n", "tools", "value"] + ho].rename(columns={"value": "fitted"}).copy()
    for h in ho:
        out[f"loss_{h[8:]}"] = out.fitted - out[h]
    if folds is not None and len(folds):
        same = []
        for _, r in c.iterrows():
            f = folds[folds.n == r.n]
            same.append(f"{int(sum(key(tools_of(t)) == key(tools_of(r.tools)) for t in f.tools))}/{len(f)}")
        out["folds_with_same_set"] = same
    out["tools"] = [key(tools_of(t)) for t in out.tools]
    return out


# ------------------------------------------------------------------ evaluator
def evaluator_args(summary, a):
    """portfolio.py's options from summary.json argv, overridden by those given here."""
    p = argparse.ArgumentParser(add_help=False)
    for o in ("--table", "--freeze", "--robust", "--engine", "--cache", "--trust", "--pool"):
        p.add_argument(o)
    p.add_argument("--jobs", type=int); p.add_argument("--time-limit-inner", type=float)
    got, _ = p.parse_known_args(summary.get("argv", []))
    kw = dict(table=got.table, freeze=got.freeze, robust=got.robust or "1.0,1.3,1.3p", engine=got.engine or "core",
              cache=got.cache, jobs=got.jobs or 4, trust=got.trust or "S", time_limit=got.time_limit_inner or 60.0)
    for k, v in dict(table=a.table, freeze=a.freeze, robust=a.robust, engine=a.engine, cache=a.cache, jobs=a.jobs,
                     time_limit=a.time_limit_inner).items():
        if v is not None:
            kw[k] = v
    return kw, got.pool


def make_evaluator(kw, tools, log):
    sys.path.insert(0, str(HERE))
    from portfolio import Evaluator
    return Evaluator(kw["table"], kw["freeze"], kw["robust"], kw["engine"], kw["cache"], kw["jobs"], tools,
                     kw["trust"], True, None, kw["time_limit"], log=log)


# ------------------------------------------------------------------ main
def main(argv=None, evaluator=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--track", action="append", default=[]); ap.add_argument("--near-n", type=int, default=7)
    ap.add_argument("--set-n", type=int, default=7); ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--compare-set", action="append", default=[]); ap.add_argument("--pool")
    ap.add_argument("--no-eval", action="store_true"); ap.add_argument("--no-swaps", action="store_true")
    for o in ("--table", "--freeze", "--robust", "--engine", "--cache"):
        ap.add_argument(o)
    ap.add_argument("--jobs", type=int); ap.add_argument("--time-limit-inner", type=float)
    a = ap.parse_args(argv)
    log = lambda s: print(s, file=sys.stderr, flush=True)  # noqa: E731
    d, out = Path(a.dir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((d / "summary.json").read_text()) if (d / "summary.json").exists() else {}
    curve, near, folds, fixed = (read_tsv(d, f) for f in ("curve.tsv", "near.tsv", "folds.tsv", "fixed.tsv"))
    kw, pool_file = evaluator_args(summary, a)
    pool = summary.get("pool")
    if a.pool or (pool is None and pool_file):
        pf = pd.read_csv(a.pool or pool_file, sep="\t", dtype=str)
        pool = list(pf[pf.include == "yes"].tool)
    pool = sorted(pool or [])
    md = [f"# Portfolio report: `{d}`\n"]
    if summary.get("argv"):
        md.append("Search: `portfolio.py " + " ".join(summary["argv"]) + "`\n")
    best = {}
    if curve is not None and len(curve):
        C = curve_section(curve)
        C.to_csv(out / "curve.tsv", sep="\t", index=False, float_format="%.4f")
        best = {int(r.n): tools_of(r.tools) for _, r in curve.iterrows()}
        md += ["## Curve\n", "Robust value: per property the minimum over the fitted models, normalized points. "
               "Gain over n-1; status `gap`: the search did not close, the optimum is at most value + gap.\n",
               md_table(C)]
        N, T = nested_section(curve, a.track)
        N.to_csv(out / "nested.tsv", sep="\t", index=False, float_format="%.4f")
        md += ["## Nestedness\n", "Is the best n-set the best (n-1)-set plus one tool; which tools enter and leave.\n",
               md_table(N)]
        if a.track:
            T.to_csv(out / "track.tsv", sep="\t", index=False, float_format="%.4f")
            md += ["Tracked tools: the n at which each is in the optimal set.\n", md_table(T)]
    else:
        md.append("No curve.tsv.\n")
    X, F = near_section(near, a.near_n)
    if len(X):
        X.to_csv(out / f"near-n{a.near_n}.tsv", sep="\t", index=False, float_format="%.4f")
        F.to_csv(out / f"near-freq-n{a.near_n}.tsv", sep="\t", index=False, float_format="%.4f")
        thr = summary.get("near", "")
        md += [f"## Near-optimal sets at n = {a.near_n}\n",
               f"{len(X)} sets within {thr or '--near'} points of the best; tool frequency among "
               "them:\n", md_table(F, 2), "\n", md_table(X)]
    sets = []
    if a.set_n in best:
        sets.append((f"optimal-n{a.set_n}", best[a.set_n]))
    for i, s in enumerate(a.set):
        nm, t = named(s)
        sets.append((nm or f"set{i + 1}", t))
    cmp_sets = [named(s) for s in a.compare_set]
    ev = None
    if not a.no_eval and (sets or cmp_sets):
        ev = evaluator or make_evaluator(kw, sorted(set(pool) | {t for _, s in sets + cmp_sets for t in s}), log)
    try:
        if ev is not None and sets:
            md.append("## Set analysis\n")
            for nm, S in sets:
                base, r, M, SW = set_section(ev, S, pool, not a.no_swaps)
                M.to_csv(out / f"set-{nm}.tsv", sep="\t", index=False, float_format="%.4f")
                if len(SW):
                    SW.to_csv(out / f"swaps-{nm}.tsv", sep="\t", index=False, float_format="%.4f")
                md += [f"### {nm}: {', '.join(S)}\n",
                       f"Robust {base:.1f}, slack 1.0 {model_value(r, '1.0'):.1f}, slack 1.3 {model_value(r, '1.3'):.1f}, "
                       f"wrong {r.get('wrong', '')}{'' if r.get('exhaustive', True) else ', not exhaustive'}. "
                       "`without`: the value without the member; `loss`: what it contributes; `standalone`: the "
                       f"one-tool schedule and its rank among the {len(pool)} pool tools; `best_swap`: the pool tool "
                       "that best replaces it.\n", md_table(M)]
                if len(SW):
                    md += ["Best five swaps:\n", md_table(SW.head(5))]
        rows = []
        if ev is not None and cmp_sets:
            for (nm, S), r in zip(cmp_sets, ev.total_many([s for _, s in cmp_sets])):
                rows.append(dict(name=nm or key(S), n=len(S), tools=key(S), robust=r["value"],
                                 v10=model_value(r, "1.0"), v13=model_value(r, "1.3"), wrong=r.get("wrong", ""),
                                 exhaustive=r.get("exhaustive", "")))
        if fixed is not None:
            for _, r in fixed.iterrows():
                rows.append(dict(name="fixed (search output)", n=int(r.n), tools=key(tools_of(r.tools)),
                                 robust=r.value, v10=r.get("v10", ""), v13=r.get("v13", ""), wrong=r.get("wrong", ""),
                                 exhaustive=r.get("status", "") == "optimal"))
        if rows:
            Cm = pd.DataFrame(rows)
            bv = {int(r.n): float(r.value) for _, r in curve.iterrows()} if curve is not None else {}
            Cm["optimal_at_n"] = [bv.get(n, float("nan")) for n in Cm.n]
            Cm["below_optimal"] = Cm.optimal_at_n - Cm.robust
            Cm.to_csv(out / "compare-sets.tsv", sep="\t", index=False, float_format="%.4f")
            md += ["## Named sets\n", "Against the optimum of the same size.\n", md_table(Cm)]
    finally:
        if ev is not None and evaluator is None:
            ev.close()
    if curve is not None:
        Fo = folds_section(curve, folds)
        if Fo is not None:
            Fo.to_csv(out / "folds.tsv", sep="\t", index=False, float_format="%.4f")
            md += ["## Fitted against held out\n", "Fitted: the optimum on the whole table. Held out: set and "
                   "schedules chosen on four provenance folds, scored on the fifth, summed over the five folds, per "
                   "model.\n", md_table(Fo)]
    (out / "report.md").write_text("\n".join(md))
    log(f"wrote {out / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
