"""Independent check of a portfolio search (portfolio.py), by plain enumeration with the exact inner optimizer.

    python -I portfolio_check.py --table DIR [--freeze TSV | --count-also-excluded-tasks] (--pool POOL.tsv | --tools a,b,...) --n 1-2
        [--robust 1.0,1.3,1.3p] [--trust S|P] [--guards on|off] [--decisions FILE] [--time-limit-inner 1800]
        [--jobs 4] [--cache FILE] [--compare curve.tsv] [--sample K [--sample-n 4-8] [--seed 0]] --out DIR
    python -I portfolio_check.py --make-pool POOL.tsv --table DIR [--freeze TSV | --count-also-excluded-tasks]

V(S) = normalized sum over the four properties of V_p(S), the exact optimum (core.solve) of the first-verdict
schedule of p using only the tools of S. Each fit is cached per (property, tools of S usable there) in --cache
(JSON lines, default OUT/cache.jsonl), so a run resumes and sets that share a property's tools share the fit.
Does not import portfolio.py.

Outputs in --out: best.tsv (best set per n, all ties), sets-n<N>.tsv (every set of size n), standalone.tsv (n = 1
against the table scores, with the difference split into its causes), compare.tsv and sample.tsv (with --compare /
--sample). Exit status 1 when the compared curve disagrees or a spot check finds a better set.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as Bd  # noqa: E402
import core  # noqa: E402
from build import L  # noqa: E402

FMTOOLS = Bd.private_path("COOPERACE_FMTOOLS", "fm-tools/data")
EPS = 1e-6            # raw points


# ------------------------------------------------------------------ pool
def make_pool(table, freeze, out):
    """Every tool of the table with a complete C.Concurrency pre-run (in each property it enters, a row for every
    frozen cell) whose fm-tools entry does not label its SV-COMP 2027 participation `meta_tool`."""
    import yaml
    df = pd.read_parquet(Path(table) / "allconc.parquet", columns=["tool", "subcat", "task", "date"])
    U = L.freeze_universe(freeze)
    Bd.check_pairing(table, U, freeze)
    rows = []
    for t, x in df.groupby("tool"):
        miss = []
        for p, sub in L.PROPS.items():
            have = set(x[x.subcat == sub].task)
            n = sum(1 for k in U[p] if k not in have)
            if 0 < n < len(U[p]):
                miss.append(f"{p} {n}/{len(U[p])} missing")
        f = FMTOOLS / f"{t}.yml"
        meta = False
        if f.exists():
            y = yaml.safe_load(f.read_text())
            for c in y.get("competition_participations") or []:
                if c.get("competition") == "SV-COMP 2027" and "meta_tool" in (c.get("label") or []):
                    meta = True
        reason = ("meta_tool label in fm-tools" if meta else "") + ("; " if meta and miss else "") + \
            ("incomplete: " + ", ".join(miss) if miss else "")
        rows.append(dict(tool=t, include="no" if meta or miss else "yes", reason=reason or "complete, not meta",
                         lineage="", complete="no" if miss else "yes", run_date=str(x.date.iloc[0])))
    pd.DataFrame(rows).to_csv(out, sep="\t", index=False)
    return rows


def read_pool(path):
    """(included tools, whether one of them is marked incomplete)."""
    p = pd.read_csv(path, sep="\t", dtype=str).fillna("")
    inc = p[p.include.str.lower().isin(["yes", "y", "true", "1"])]
    return sorted(inc.tool), bool((inc.get("complete", pd.Series(["yes"] * len(inc))).str.lower() != "yes").any())


# ------------------------------------------------------------------ worker side
class World:
    """The table loaded once: matrices of every pool tool, times per model, options."""

    def __init__(self, cfg):
        self.cfg = cfg
        tools = cfg["tools"]
        cdir = Bd.cooperace_dir(cfg["cooperace"])
        known = L.registry_names(cdir, {"theta": "Theta"})
        extra = {t: t for t in tools if t not in known}          # guards use the registry's display names
        self.D = Bd.Data(cfg["table"], tools, cfg["decisions"], cfg["guards"], False, cdir, extra,
                         cfg["freeze"], Bd.SVB, allow_partial=cfg["allow_partial"])
        self.models = Bd.parse_models(cfg["robust"])
        self.AE = {p: [self.D.times(p, m) for m in self.models] for p in self.D.P}
        self.AE1 = {p: {s: self.D.times(p, Bd.Model(s)) for s in (1.0, 1.3)} for p in self.D.P}
        self.opts = {p: self.D.options(p, cfg["trust"]) for p in self.D.P}

    def ptools(self, p, tools):
        d = self.D.P[p]
        return [t for t in d.tools if t in set(tools) and self.opts[p].get(t)]

    def inst(self, p, pt):
        d = self.D.P[p]
        idx = [d.tools.index(t) for t in pt]
        return core.Instance(list(pt), [a[idx] for a, _ in self.AE[p]], [e[idx] for _, e in self.AE[p]],
                             d.score[idx], d.ok[idx], {t: self.opts[p][t] for t in pt})

    def fit(self, p, pt, seeds=()):
        t0 = time.time()
        if not pt:
            return dict(value=0.0, bound=0.0, exh=True, sched=[], v10=0.0, v13=0.0, wrong=0, sec=0.0)
        inst = self.inst(p, pt)
        sd = [("seed", [(t, float(c), frozenset(a)) for t, c, a in s]) for s in seeds]
        r = core.solve(inst, seeds=sd, time_limit=self.cfg["time_limit"])
        d = self.D.P[p]
        v = {s: L.evaluate(d, r.sched, *self.AE1[p][s]) for s in (1.0, 1.3)}
        return dict(value=r.value, bound=r.bound, exh=bool(r.exhaustive), v10=v[1.0], v13=v[1.3],
                    sched=[(t, float(c), sorted(int(x) for x in a)) for t, c, a in r.sched],
                    wrong=core.wrong_count(inst, r.sched), sec=round(time.time() - t0, 2))


_W = None


def _init(cfg):
    global _W
    _W = World(cfg)


def _job(arg):
    p, pt, seeds = arg
    return p, pt, _W.fit(p, list(pt), seeds)


# ------------------------------------------------------------------ main side
class Checker:
    def __init__(self, cfg, cache_path, jobs, log):
        self.cfg, self.jobs, self.log = cfg, jobs, log
        U = L.freeze_universe(cfg["freeze"])
        self.NT = {p: len(U[p]) for p in L.PROPS}
        avg = sum(self.NT.values()) / len(self.NT)
        self.w = {p: avg / self.NT[p] for p in self.NT}            # normalized points per raw point
        self.world = World(cfg)                                    # main process copy: usable tools, standalone
        self.cache_path = Path(cache_path)
        self.sig = hashlib.sha1(json.dumps({k: v for k, v in cfg.items() if k not in ("tools", "allow_partial", "time_limit")},
                                           sort_keys=True).encode()).hexdigest()[:12]
        self.cache = {}
        if self.cache_path.exists():
            for ln in self.cache_path.read_text().splitlines():
                x = json.loads(ln)
                if x.get("sig") == self.sig:
                    self.cache[x["k"]] = x["r"]
        self.log(f"cache {self.cache_path}: {len(self.cache)} fits with this configuration ({self.sig})")
        self.pool = None

    @staticmethod
    def key(p, pt):
        return f"{p}|{','.join(pt)}"

    def keys_of(self, S):
        return {p: tuple(self.world.ptools(p, S)) for p in L.PROPS}

    def seeds(self, p, pt):
        out = []
        for k, r in self.cache.items():
            q, ts = k.split("|")
            if q == p and r["sched"] and set(ts.split(",")) < set(pt):
                out.append((r["value"], r["sched"]))
        out.sort(key=lambda x: -x[0])
        return [s for _, s in out[:3]]

    def ensure(self, sets):
        """Fit every (property, tools) the sets need, smaller tool sets first (their optima seed the larger)."""
        need = sorted({(p, pt) for S in sets for p, pt in self.keys_of(S).items()
                       if self.key(p, pt) not in self.cache}, key=lambda x: (len(x[1]), x))
        if not need:
            return
        t0 = time.time()
        f = self.cache_path.open("a")
        try:
            for size, grp in itertools.groupby(need, key=lambda x: len(x[1])):
                grp = list(grp)
                self.log(f"fitting {len(grp)} (property, tools) with {size} tools on {self.jobs} workers")
                args = [(p, pt, self.seeds(p, pt)) for p, pt in grp]
                if self.jobs <= 1:
                    it = (_job_local(self.world, a) for a in args)
                    self._collect(it, f, len(args), t0)
                else:
                    if self.pool is None:
                        self.pool = ProcessPoolExecutor(self.jobs, initializer=_init, initargs=(self.cfg,))
                    self._collect(self.pool.map(_job, args, chunksize=1), f, len(args), t0)
        finally:
            f.close()

    def _collect(self, it, f, n, t0):
        for j, (p, pt, r) in enumerate(it, 1):
            k = self.key(p, pt)
            self.cache[k] = r
            f.write(json.dumps(dict(sig=self.sig, k=k, r=r)) + "\n"); f.flush()
            if not r["exh"]:
                self.log(f"  not exhaustive: {k} value {r['value']} bound {r['bound']}")
            if j % 200 == 0:
                self.log(f"  {j}/{n} ({time.time() - t0:.0f} s)")

    def total(self, S):
        R = {p: self.cache[self.key(p, pt)] for p, pt in self.keys_of(S).items()}
        nz = lambda f: sum(self.w[p] * R[p][f] for p in R)  # noqa: E731
        return dict(tools=",".join(sorted(S)), n=len(S), robust=nz("value"), bound=nz("bound"), v10=nz("v10"),
                    v13=nz("v13"), wrong=sum(r["wrong"] for r in R.values()),
                    exhaustive=all(r["exh"] for r in R.values()),
                    **{f"raw_{p}": R[p]["value"] for p in R})

    def totals(self, sets):
        self.ensure(sets)
        return [self.total(S) for S in sets]

    def close(self):
        if self.pool is not None:
            self.pool.shutdown()
            self.pool = None


def _job_local(world, arg):
    p, pt, seeds = arg
    return p, pt, world.fit(p, list(pt), seeds)


def parse_range(s):
    out = []
    for part in s.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def fmt(x, nd=2):
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def standalone(C, tools):
    """n = 1: the one-tool schedule against the tool's standalone table score, the difference split per cause
    under the model that binds the robust minimum (per property): rows whose matrix score differs from the table
    (expected verdict changed or witness-error rows), answers dropped by the guards, verdicts not accepted (trust
    S drops a tool with an excluded entry; a property where the tool loses points is left empty), answers after
    the budget (or out of memory in the pessimistic model), answers after the chosen cap."""
    W = C.world
    df = pd.read_parquet(Path(C.cfg["table"]) / "allconc.parquet", columns=["tool", "subcat", "task", "score"])
    U = L.freeze_universe(C.cfg["freeze"])
    P0 = L.load(list(tools), allconc=Path(C.cfg["table"]) / "allconc.parquet", freeze=C.cfg["freeze"])
    rows = []
    for t in tools:
        T = C.total([t])
        r = dict(tool=t, schedule=T["robust"], schedule_v10=T["v10"], schedule_v13=T["v13"], table=0.0)
        parts = dict(relabel=0.0, guards=0.0, not_accepted=0.0, budget=0.0, cap=0.0)
        for p, sub in L.PROPS.items():
            x = df[(df.tool == t) & (df.subcat == sub) & df.task.isin(set(U[p]))]
            tab = float(x.score.sum())
            r["table"] += C.w[p] * tab
            d = W.D.P[p]
            if t not in d.tools:
                continue
            i = d.ti(t); i0 = P0[p].ti(t)
            pp = {"relabel": tab - float(P0[p].score[i0].sum())}
            dropped = (P0[p].ans[i0] != 0) & (d.ans[i] == 0)
            pp["guards"] = float(P0[p].score[i0][dropped].sum())
            fit = C.cache[C.key(p, tuple(W.ptools(p, [t])))]
            sched = [(a, c, frozenset(v)) for a, c, v in fit["sched"]]
            vals = [L.evaluate(d, sched, *ae) for ae in W.AE[p]]
            m = int(np.argmin(vals)); A, E = W.AE[p][m]
            acc = sched[0][2] if sched else frozenset()
            cap = sched[0][1] if sched else 0.0
            ansd = A[i] != 0
            isacc = np.isin(d.ans[i], list(acc)) if acc else np.zeros(d.n, bool)
            pp["not_accepted"] = float(d.score[i][(d.ans[i] != 0) & ~isacc].sum())
            # rows the model turns into no answer (pessimistic OOM) count as budget losses
            pp["budget"] = float(d.score[i][(d.ans[i] != 0) & isacc & (~ansd | (E[i] > L.B))].sum())
            pp["cap"] = float(d.score[i][ansd & isacc & (E[i] <= L.B) & (E[i] > cap)].sum())
            resid = tab - sum(pp.values()) - vals[m]
            assert abs(resid) < 1e-6, (t, p, resid, pp, vals[m])
            for k in parts:
                parts[k] += C.w[p] * pp[k]
        r.update(parts)
        r["difference"] = r["table"] - r["schedule"]
        rows.append(r)
    out = pd.DataFrame(rows).sort_values("schedule", ascending=False)
    out["rank_schedule"] = range(1, len(out) + 1)
    out["rank_table"] = out.table.rank(ascending=False, method="min").astype(int)
    return out


def read_curve(path):
    c = pd.read_csv(path, sep="\t", dtype=str)
    vcol = next(x for x in ("robust", "robust_value", "value") if x in c.columns)
    rows = []
    for _, r in c.iterrows():
        s = str(r[vcol]); nd = len(s.split(".")[1]) if "." in s else 0
        rows.append(dict(n=int(r["n"]), tools=sorted(x for x in str(r["tools"]).split(",") if x),
                         value=float(s), printed_tol=0.5 * 10 ** -nd if nd < 6 else 0.0,
                         status=str(r.get("status", "optimal")),
                         gap=float(r["gap"]) if "gap" in c.columns and str(r["gap"]) not in ("", "nan") else 0.0))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", required=True); Bd.add_freeze_args(ap)
    ap.add_argument("--pool"); ap.add_argument("--tools"); ap.add_argument("--make-pool")
    ap.add_argument("--n", default="1-2"); ap.add_argument("--robust", default="1.0,1.3,1.3p")
    ap.add_argument("--trust", default="S", choices=["S", "P"]); ap.add_argument("--guards", default="on", choices=["on", "off"])
    ap.add_argument("--decisions", default=str(Bd.DECISIONS)); ap.add_argument("--cooperace", default=str(Bd.COOPERACE))
    ap.add_argument("--time-limit-inner", type=float, default=1800.0)
    ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--cache")
    ap.add_argument("--compare"); ap.add_argument("--sample", type=int, default=0); ap.add_argument("--sample-n")
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--out")
    ap.add_argument("--allow-partial", action="store_true", help="tools without rows for part of the task list run "
                    "to their cap there (required when the pool marks an included tool incomplete)")
    a = ap.parse_args(argv)
    a.freeze = Bd.resolve_freeze(a.table, Bd.freeze_arg(ap, a))
    log = lambda s: print(s, file=sys.stderr, flush=True)  # noqa: E731
    if a.make_pool:
        rows = make_pool(a.table, a.freeze, a.make_pool)
        log(f"{sum(r['include'] == 'yes' for r in rows)} of {len(rows)} tools included -> {a.make_pool}")
        return 0
    if not a.out or not (a.pool or a.tools):
        ap.error("--out and one of --pool / --tools are required")
    tools, partial = read_pool(a.pool) if a.pool else (sorted(a.tools.split(",")), False)
    if partial and not a.allow_partial:
        raise SystemExit("the pool includes tools marked incomplete: give --allow-partial (a missing row then runs "
                         "to the cap without an answer)")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    cfg = dict(table=str(Path(a.table).resolve()), freeze=str(Path(a.freeze).resolve()), robust=a.robust,
               trust=a.trust, guards=a.guards == "on", decisions=str(Path(a.decisions).resolve()),
               cooperace=str(a.cooperace), time_limit=a.time_limit_inner, allow_partial=a.allow_partial, tools=tools)
    C = Checker(cfg, a.cache or out / "cache.jsonl", a.jobs, log)
    t0 = time.time()
    bad = 0
    try:
        best = {}
        for n in parse_range(a.n):
            sets = [list(S) for S in itertools.combinations(tools, n)]
            T = pd.DataFrame(C.totals(sets)).sort_values(["robust", "tools"], ascending=[False, True])
            T.to_csv(out / f"sets-n{n}.tsv", sep="\t", index=False, float_format="%.4f")
            top = T[T.robust >= T.robust.iloc[0] - EPS * max(C.w.values())]
            best[n] = top
            log(f"n={n}: {len(sets)} sets; best {T.robust.iloc[0]:.2f} by {list(top.tools)}"
                + ("" if T.exhaustive.all() else f"; {int((~T.exhaustive).sum())} sets not exhaustive"))
        B = pd.concat([b.assign(sets_evaluated=len(list(itertools.combinations(tools, n))))
                       for n, b in best.items()])
        B.to_csv(out / "best.tsv", sep="\t", index=False, float_format="%.4f")
        if 1 in best:
            S1 = standalone(C, tools)
            S1.to_csv(out / "standalone.tsv", sep="\t", index=False, float_format="%.2f")
        tol = EPS * max(C.w.values())
        if a.compare:
            curve = read_curve(a.compare)
            rows = []
            for c in curve:
                if c["n"] not in best:
                    continue
                b = best[c["n"]].iloc[0]
                vc = C.totals([c["tools"]])[0]
                same = ",".join(c["tools"]) in set(best[c["n"]].tools)
                ok_print = abs(vc["robust"] - c["value"]) <= c["printed_tol"] + tol
                if c["status"] == "optimal":
                    ok = ok_print and abs(vc["robust"] - b.robust) <= tol
                else:
                    ok = ok_print and vc["robust"] <= b.robust + tol and c["value"] + c["gap"] >= b.robust - tol
                bad += not ok
                rows.append(dict(n=c["n"], curve_tools=",".join(c["tools"]), curve_value=c["value"],
                                 curve_set_recomputed=vc["robust"], curve_status=c["status"],
                                 check_tools=b.tools, check_value=b.robust, same_set=same,
                                 note="" if same else "different set; values compared", ok=ok))
                log(f"compare n={c['n']}: curve {c['value']} ({','.join(c['tools'])}), recomputed "
                    f"{vc['robust']:.4f}; check {b.robust:.4f} ({b.tools}): {'OK' if ok else 'MISMATCH'}")
            pd.DataFrame(rows).to_csv(out / "compare.tsv", sep="\t", index=False, float_format="%.4f")
        if a.sample:
            if not a.compare:
                ap.error("--sample needs --compare")
            curve = {c["n"]: c for c in read_curve(a.compare)}
            ns = parse_range(a.sample_n) if a.sample_n else [n for n in sorted(curve) if n not in best]
            rng = random.Random(a.seed)
            rows = []
            for n in ns:
                if n not in curve:
                    continue
                c = curve[n]
                sets = []
                while len(sets) < a.sample:
                    S = sorted(rng.sample(tools, n))
                    if S not in sets:
                        sets.append(S)
                for T in C.totals(sets):
                    beats_inc = T["robust"] > c["value"] + c["printed_tol"] + tol
                    beats_bound = T["robust"] > c["value"] + c["gap"] + c["printed_tol"] + tol
                    counter = beats_bound if c["status"] != "optimal" else beats_inc
                    bad += counter
                    if counter or beats_inc:
                        log(f"COUNTEREXAMPLE n={n}: {T['tools']} {T['robust']:.4f} > curve {c['value']} "
                            f"({c['status']}, gap {c['gap']})" if counter else
                            f"n={n}: {T['tools']} {T['robust']:.4f} improves the incumbent within the stated gap")
                    rows.append(dict(n=n, tools=T["tools"], robust=T["robust"], curve_value=c["value"],
                                     curve_status=c["status"], counterexample=counter))
            pd.DataFrame(rows).to_csv(out / "sample.tsv", sep="\t", index=False, float_format="%.4f")
            log(f"spot check: {len(rows)} sets, {sum(r['counterexample'] for r in rows)} counterexamples")
    finally:
        C.close()
    log(f"done in {time.time() - t0:.0f} s; {'FAILED' if bad else 'ok'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
