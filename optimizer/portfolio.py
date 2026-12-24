"""Optimal n-tool portfolios for first-verdict confs: which n tools of a pool give the highest exact optimum.

    python -I portfolio.py --table DIR --pool POOL.tsv --n 1-8 --out DIR [--force-in a,b] [--force-out c]
        [--fixed-set a,b,c] [--robust 1.0,1.3,1.3p] [--engine core|fast|lean] [--jobs 8] [--cache DIR]
        [--time-limit-inner S] [--time-limit-outer S] [--near 10] [--folds] ...

The value of a tool set S is V(S), the weighted sum over the properties of V_p(S), the exact optimum for property p with
the tools of S only (robust objective: per property the minimum over the models). The properties share the tool set, but
not the schedules.
Method: the per-task oracle of S (the best positive score of an accepted answer of a member that fits the budget in the
slowest model) bounds V(S) from above. The sets are evaluated exactly in decreasing order of this bound, tightened by
the cached bounds of V_p, until it falls below the best value so far minus --near. With --cache, each V_p is kept on
disk under the members of S that can be used in p (those with a row and an accepted verdict there).

Module API: Evaluator(table, freeze=None, robust=..., engine=..., cache=..., jobs=...); ev.value(prop, tools),
ev.total(tools), ev.total_many(sets); search(ev, n, ...).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import itertools
import json
import multiprocessing as mp
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402

B = core.B


# ------------------------------------------------------------------ problem data
@dataclass
class PropData:
    """One property: arrays [tool, task] per model, as core.Instance takes them."""
    tools: list
    A: list
    E: list
    S: np.ndarray
    OK: np.ndarray
    opts: dict
    weight: float                 # normalization factor of a raw point
    groups: np.ndarray | None = None   # provenance group per task (folds)


@dataclass
class Problem:
    props: dict                   # name -> PropData
    models: list                  # labels of the fitted models, e.g. ["1", "1.3", "1.3 pess"]
    folds: list | None = None     # list of sets of groups
    ident: dict = field(default_factory=dict)
    min_cap: float = 15.0
    prov: dict = field(default_factory=dict)   # build.provenance: table, manifest, task list, implementation, ...
    prep: dict = field(default_factory=dict, repr=False)      # (property, fold) -> fastcore.Prepared, per process
    servers: dict = field(default_factory=dict, repr=False)   # (property, fold) -> leanengine.Server, per process

    def mask(self, p, fold, part="train"):
        d = self.props[p]
        n = d.S.shape[1]
        if fold is None:
            return np.ones(n, bool)
        test = np.isin(d.groups, list(self.folds[fold]))
        return ~test if part == "train" else test


def sha1_file(f):
    h = hashlib.sha1()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def problem_from_table(table, freeze, tools, robust="1.0,1.3,1.3p", trust="S", guards=True, decisions=None,
                       provenance=None, min_cap=15.0, allow_partial=False, replace=None, allow_model_mismatch=False,
                       allow_excluded_cells=False, cooperace=None):
    """allow_partial: a tool with rows on only part of a property's cells runs to its cap without an answer there
    (otherwise an error); replace: {tool: table} mixed sources (build.Data)."""
    import build as Bd
    decisions = decisions or Bd.DECISIONS
    provenance = provenance or Bd.PROV
    cdir = Bd.cooperace_dir(cooperace)
    reg = Bd.L.registry_names(cdir, {"theta": "Theta"})
    extra = {t: t for t in tools if t not in reg}            # display names only for tools CoOpeRace does not know
    D = Bd.Data(table, tools, decisions, guards, False, cdir, extra, freeze, Bd.SVB, allow_partial=allow_partial,
                allow_model_mismatch=allow_model_mismatch, replace=replace, allow_excluded_cells=allow_excluded_cells)
    freeze = D.freeze
    models = Bd.parse_models(robust)
    if any(m.add is not None for m in models):
        raise SystemExit("portfolio.py has no additive time model (--robust final); use the core engine through "
                         "optimize.py for it, or --robust 1.0 on a final table")
    D.check_models(models)
    G, F = D.folds(provenance)
    avg = sum(D.NT.values()) / len(D.NT)
    props = {}
    for p, d in D.P.items():
        AE = [D.times(p, m) for m in models]
        props[p] = PropData(list(d.tools), [a for a, _ in AE], [e for _, e in AE], d.score, d.ok,
                            D.options(p, trust), avg / D.NT[p], G[p])
    ident = dict(table=sha1_file(Path(table) / "allconc.parquet"), freeze=sha1_file(freeze),
                 decisions=sha1_file(decisions), provenance=sha1_file(provenance), robust=robust, trust=trust,
                 guards=guards, min_cap=min_cap)
    if D.replace:                                            # mixed sources change the data: part of the cache key
        ident["mixed"] = {t: sha1_file(Path(x) / "allconc.parquet") for t, x in sorted(D.replace.items())}
    return Problem(props, [m.label() for m in models], [sorted(f) for f in F], ident, min_cap,
                   D.provenance(models))


# ------------------------------------------------------------------ worker side
_P: Problem | None = None
_ENG = None


def _engine(name):
    """core, fastcore or leanengine (the verified Lean optimizer; its binary must be built)."""
    if name == "core":
        return core
    if name == "lean":
        m = importlib.import_module("leanengine")
        m._binary()                      # FileNotFoundError with the build command if the binary is missing
        return m
    return importlib.import_module("fastcore")


def _instance(eng, P, p, tools, cols):
    d = P.props[p]
    idx = [d.tools.index(t) for t in tools]
    Inst = getattr(eng, "Instance", core.Instance)
    return Inst(list(tools), [a[idx][:, cols] for a in d.A], [e[idx][:, cols] for e in d.E], d.S[idx][:, cols],
                d.OK[idx][:, cols], {t: d.opts[t] for t in tools}, min_cap=P.min_cap)


def _prepared(P, p, fold):
    """fastcore.Prepared over every usable tool of p (per process, property and fold)."""
    k = (p, fold)
    if k not in P.prep:
        import fastcore
        d = P.props[p]
        P.prep[k] = fastcore.Prepared(_instance(core, P, p, [t for t in d.tools if d.opts.get(t)], P.mask(p, fold)),
                                      cache=32)
    return P.prep[k]


def _server(P, p, fold):
    """leanengine.Server over every usable tool of p (per process, property and fold)."""
    k = (p, fold)
    if k not in P.servers:
        import leanengine
        d = P.props[p]
        P.servers[k] = leanengine.Server(_instance(core, P, p, [t for t in d.tools if d.opts.get(t)], P.mask(p, fold)))
    return P.servers[k]


def _close_servers(P):
    for s in P.servers.values():
        s.close()
    P.servers.clear()


def _solve(job, P=None, eng=None):
    """One V_p. job = (prop, tools, fold, seeds, time limit, target). Result fields: value (a feasible schedule's
    value: a lower bound), bound (proven upper bound), exhaustive (value is the optimum), closed (the search ended,
    perhaps cut at target), target."""
    P = P or _P; eng = eng or _ENG
    p, tools, fold, seeds, tl, target = job[:6]
    mn = job[6] if len(job) > 6 else None
    if not tools:
        return dict(value=0.0, bound=0.0, exhaustive=True, closed=True, target=target, models=[0.0] * len(P.models),
                    wrong=0, sched=[], seconds=0.0, nodes=0, time_limit=tl)
    seeds = [("cache", [(t, c, frozenset(a)) for t, c, a in s]) for s in seeds]
    if eng is core:
        inst = _instance(core, P, p, tools, P.mask(p, fold))
        r = core.solve(inst, seeds=seeds, time_limit=tl, max_nodes=mn)
        target = None
    elif getattr(eng, "Server", None) is not None:          # Lean engine: one server per property and fold
        S = _server(P, p, fold)
        inst = S.prep.instance(tools)
        r = S.solve(tools, seeds=seeds, time_limit=tl, target=target, max_nodes=mn)
    else:
        inst = _prepared(P, p, fold).instance(tools)
        r = eng.solve(inst, seeds=seeds, time_limit=tl, target=target, max_nodes=mn)
    exact = bool(r.exhaustive) and (target is None or r.value > target + 1e-9)
    return dict(value=float(r.value), bound=float(r.bound), exhaustive=exact, closed=bool(r.exhaustive),
                target=target, models=[float(core.evaluate(inst, r.sched, m)) for m in range(inst.M)],
                wrong=int(core.wrong_count(inst, r.sched)),
                sched=[[t, float(c), sorted(int(x) for x in a)] for t, c, a in r.sched],
                seconds=round(float(r.seconds), 2), nodes=int(r.nodes), time_limit=tl)


def _init_worker(engine):
    global _ENG
    _ENG = _engine(engine)
    import atexit
    atexit.register(_close_servers, _P)


def slowest_model(d, p="", models=()):
    """Index of a slowest model of a property: its times (in ticks) at least every other model's on every row and
    its answers a subset of theirs. The oracle bound of the outer search (an answer counts only if it fits in the
    slowest model) is valid for the robust objective only then (PROOFS.md, "What the code must keep", condition 3)."""
    M = len(d.A)
    Et = [core.ticks(np.asarray(e, float)) for e in d.E]
    for m in range(M):
        if all((Et[m] >= Et[j]).all() and ((d.A[m] == 0) | (d.A[m] == d.A[j])).all() for j in range(M)):
            return m
    raise ValueError(f"portfolio: no slowest model in {p} among {list(models)}: the oracle bound of the outer search "
                     "needs one model whose times are at least every other's on every row and whose answers are a "
                     "subset of theirs (e.g. 1.0,1.3,1.3p); refusing to search")


# ------------------------------------------------------------------ evaluator
class Evaluator:
    """Exact V_p(S) with an on-disk cache and a process pool. Either table (and freeze, tools, ...) or problem."""

    def __init__(self, table=None, freeze=None, robust="1.0,1.3,1.3p", engine="core", cache=None, jobs=8,
                 tools=None, trust="S", guards=True, decisions=None, time_limit=60.0, problem=None, log=None,
                 max_nodes=None, data_kw=None):
        global _P
        if problem is None:
            if tools is None:
                import pandas as pd
                tools = sorted(pd.read_parquet(Path(table) / "allconc.parquet", columns=["tool"]).tool.unique())
            problem = problem_from_table(table, freeze, list(tools), robust, trust, guards, decisions,
                                         **(data_kw or {}))
        self.P = problem
        self.engine, self.jobs, self.tl, self.max_nodes = engine, jobs, time_limit, max_nodes
        self.eng = _engine(engine)
        self.log = log or (lambda s: None)
        self.ident = hashlib.sha1(json.dumps(dict(problem.ident, engine=engine), sort_keys=True).encode()).hexdigest()[:16]
        self.mem = {}                              # key -> result
        self.byprop = {}                           # (p, fold) -> [(frozenset tools, key)]
        self.computed = 0
        self.cache_file = None
        if cache:
            Path(cache).mkdir(parents=True, exist_ok=True)
            self.cache_file = Path(cache) / "vp-cache.jsonl"
            if self.cache_file.exists():
                for line in self.cache_file.read_text().splitlines():
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:          # a line cut by an interruption
                        continue
                    if r.get("ident") == self.ident:
                        self._remember(r["key"], r)
        _P = problem
        self.pool = None
        self._orc = {}
        self.slowest = {p: slowest_model(d, p, problem.models) for p, d in problem.props.items()}
        self.not_closed = 0                        # computed V_p whose search hit the time limit

    # ---------------------------------------------------------- keys and restriction
    def _key(self, p, tools, fold):
        return f"{'all' if fold is None else f'fold{fold}'}|{p}|{','.join(tools)}"

    def _remember(self, key, r):
        old = self.mem.get(key)
        if old is not None and old["exhaustive"]:
            return
        self.mem[key] = r
        f, p, ts = key.split("|")
        self.byprop.setdefault((p, f), []).append((frozenset(ts.split(",")) if ts else frozenset(), key))

    def oracle_rows(self, p, fold=None):
        """[tool, task] positive score of an accepted answer that fits the budget in the slowest model (task columns
        of the fit: all, or the training part of the fold). An upper bound on what the task can bring under the
        robust objective, since a slowest model exists (checked at start, slowest_model); compared in ticks."""
        k = (p, fold)
        if k not in self._orc:
            d = self.P.props[p]
            cols = self.P.mask(p, fold)
            ms = self.slowest[p]
            Bt = core.tick(B)
            V = np.zeros((len(d.tools), int(cols.sum())))
            for i, t in enumerate(d.tools):
                if not d.opts.get(t):
                    continue
                acc = list(set().union(*d.opts[t]))
                fits = np.isin(d.A[ms][i], acc) & (core.ticks(d.E[ms][i]) <= Bt)
                V[i] = np.where(fits & (d.S[i] > 0), d.S[i], 0.0)[cols]
            self._orc[k] = V
        return self._orc[k]

    def restrict(self, p, tools, fold=None):
        """Members that core.solve can use in p: a pre-run row in p and at least one accepted verdict. Exact, since
        core.solve never schedules any other tool (no option). A tool without a positive answer is kept: it can end a
        task with 0 points, or use up its time, before a later tool's wrong answer."""
        d = self.P.props[p]
        return tuple(sorted(t for t in tools if t in d.tools and d.opts.get(t)))

    # ---------------------------------------------------------- values
    def _good(self, r, target=None):
        """Whether a cached result answers a request: exact; or it proves V_p <= the requested target; or (exact
        request) it is an exact attempt that timed out at a limit at least the current one."""
        if r is None:
            return False
        if r["exhaustive"]:
            return True
        if target is not None and r["bound"] <= target + 1e-9:
            return True
        return r.get("target") is None and r.get("time_limit", 0) >= self.tl

    def cached(self, p, tools, fold=None):
        r = self.mem.get(self._key(p, self.restrict(p, tools, fold), fold))
        return r if self._good(r) else None

    def _seeds(self, p, rt, fold):
        f = "all" if fold is None else f"fold{fold}"
        s = set(rt)
        c = [self.mem[k] for ts, k in self.byprop.get((p, f), []) if ts <= s and self.mem[k]["sched"]]
        c.sort(key=lambda r: -r["value"])
        return [r["sched"] for r in c[:3]]

    def values(self, jobs_in):
        """[(prop, tools, fold[, target])] -> [result dict]; uncached ones computed in parallel. With a target (fast
        engine), the search may stop once V_p <= target is proven."""
        keys, todo = [], {}
        for job in jobs_in:
            p, tools, fold = job[:3]
            target = job[3] if len(job) > 3 and self.engine != "core" else None
            rt = self.restrict(p, tools, fold)
            k = self._key(p, rt, fold)
            keys.append(k)
            if not self._good(self.mem.get(k), target):
                if k in todo:                                  # the same V_p twice: keep the weakest request
                    t0 = todo[k][5]
                    target = None if t0 is None or target is None else min(t0, target)
                todo[k] = (p, rt, fold, self._seeds(p, rt, fold), self.tl, target, self.max_nodes)
        if todo:
            items = sorted(todo.items(), key=lambda kv: -len(kv[1][1]))      # large sets first
            if self.jobs > 1 and len(items) > 1:
                global _P
                if self.pool is None or _P is not self.P:
                    self.close()
                    _P = self.P
                    self.pool = mp.get_context("fork").Pool(self.jobs, _init_worker, (self.engine,))
                res = self.pool.map(_solve, [j for _, j in items], chunksize=1)
            else:
                res = [_solve(j, self.P, self.eng) for _, j in items]
            out = open(self.cache_file, "a") if self.cache_file else None
            for (k, _), r in zip(items, res):
                r = dict(r, key=k, ident=self.ident)
                self._remember(k, r)
                self.computed += 1
                self.not_closed += not r["closed"]
                if out:
                    out.write(json.dumps(r) + "\n")
            if out:
                out.close()
        return [self.mem[k] for k in keys]

    def value(self, prop, tools, fold=None):
        return self.values([(prop, tools, fold)])[0]

    def norm(self, raw):
        return sum(self.P.props[p].weight * v for p, v in raw.items())

    def total_many(self, sets, fold=None, targets=None):
        """Per set: value (sum of feasible values), bound, exhaustive (every V_p exact), ... targets: per set
        {prop: raw target} for an early stop (fast engine), or None."""
        sets = [tuple(sorted(s)) for s in sets]
        props = list(self.P.props)
        R = self.values([(p, s, fold, None if targets is None else targets[i].get(p))
                         for i, s in enumerate(sets) for p in props])
        out = []
        for i, s in enumerate(sets):
            r = dict(zip(props, R[i * len(props):(i + 1) * len(props)]))
            out.append(dict(
                tools=list(s), value=self.norm({p: r[p]["value"] for p in props}),
                bound=self.norm({p: r[p]["bound"] for p in props}),
                models={m: self.norm({p: r[p]["models"][j] for p in props}) for j, m in enumerate(self.P.models)},
                per_prop={p: r[p]["value"] for p in props}, exhaustive=all(r[p]["exhaustive"] for p in props),
                upper=self.norm({p: r[p]["value"] if r[p]["exhaustive"] else r[p]["bound"] for p in props}),
                wrong=sum(r[p]["wrong"] for p in props), sched={p: r[p]["sched"] for p in props}))
        return out

    def total(self, tools, fold=None):
        return self.total_many([tools], fold)[0]

    def heldout(self, sched, fold):
        """Normalized raw points per model of per-property schedules on the test part of the fold."""
        tot = {m: 0.0 for m in self.P.models}
        for p, s in sched.items():
            if not s:
                continue
            tools = [t for t, _, _ in s]
            inst = _instance(self.eng, self.P, p, tools, self.P.mask(p, fold, "test"))
            ss = [(t, c, frozenset(a)) for t, c, a in s]
            for j, m in enumerate(self.P.models):
                tot[m] += self.P.props[p].weight * core.evaluate(inst, ss, j)
        return tot

    def close(self):
        if self.pool is not None:
            self.pool.close(); self.pool.join(); self.pool = None
        _close_servers(self.P)


# ------------------------------------------------------------------ outer search
def _best(done):
    """Highest value; ties by the sorted tool list (deterministic)."""
    return sorted(done.values(), key=lambda r: (-round(r["value"], 6), r["tools"]))[0]


def _bound_vectors(ev, pool, fold):
    """Per tool the concatenated weighted oracle vector over the properties, and the property slices."""
    rows, sl, off = {t: [] for t in pool}, {}, 0
    for p, d in ev.P.props.items():
        V = ev.oracle_rows(p, fold)
        w = d.weight
        for t in pool:
            rows[t].append(V[d.tools.index(t)] * w if t in d.tools else np.zeros(V.shape[1]))
        sl[p] = slice(off, off + V.shape[1]); off += V.shape[1]
    return {t: np.concatenate(r) for t, r in rows.items()}, sl


def search(ev, n, pool, force_in=(), force_out=(), fold=None, near=10.0, time_limit=None, seeds=(), batch=16,
           log=lambda s: None, extend=()):
    """Best n-set of pool (containing force_in, avoiding force_out). Returns dict with best, status, gap, the
    evaluated sets and statistics."""
    t0 = time.time()
    c0, nc0 = ev.computed, ev.not_closed
    force_in = tuple(sorted(force_in))
    rows, sl = _bound_vectors(ev, sorted(set(pool) | set(force_in)), fold)
    usable = {t for d in ev.P.props.values() for t in d.tools if d.opts.get(t)}
    free = sorted(t for t in pool if t not in force_in and t not in force_out and t in usable)
    k = n - len(force_in)
    if k < 0:
        raise ValueError("more forced tools than n")
    k = min(k, len(free))
    base = np.zeros(len(next(iter(rows.values())))) if rows else np.zeros(0)
    for t in force_in:
        base = np.maximum(base, rows[t])
    # incumbent: oracle-greedy completion of the forced tools and of `extend` (e.g. the previous optimum), and seeds
    def greedy(start):
        g = list(dict.fromkeys(list(force_in) + [t for t in start if t in free]))
        cur = base.copy()
        for t in g:
            cur = np.maximum(cur, rows[t])
        while len(g) < len(force_in) + k:
            t = max((x for x in free if x not in g), key=lambda x: (np.maximum(cur, rows[x]).sum(), x))
            g.append(t); cur = np.maximum(cur, rows[t])
        return tuple(sorted(g[:len(force_in) + k])) if len(g) <= len(force_in) + k else None
    seedsets = [greedy(())] + ([greedy(extend)] if extend and greedy(extend) else []) + [tuple(sorted(s)) for s in seeds
                                    if len(s) == len(force_in) + k and set(force_in) <= set(s)
                                    and not set(s) & set(force_out) and set(s) <= set(free) | set(force_in)]
    seedsets = list(dict.fromkeys(seedsets))
    done = {}
    for r in ev.total_many(seedsets, fold):
        done[tuple(r["tools"])] = r
    best = _best(done)
    inc = best["value"]
    # enumerate every candidate set with oracle bound above inc - near
    thr = inc - near
    R = np.array([rows[t] for t in free]) if free else np.zeros((0, len(base)))
    cands = []

    def rec(start, depth, vec, chosen):
        if depth == k:
            v = float(vec.sum())
            if v > thr + 1e-9:
                cands.append((v, tuple(sorted(force_in + tuple(free[i] for i in chosen)))))
            return
        for i in range(start, len(free) - (k - depth) + 1):
            rec(i + 1, depth + 1, np.maximum(vec, R[i]), chosen + (i,))
    rec(0, 0, base, ())
    ncand = len(cands)
    cands.sort(key=lambda x: (-x[0], x[1]))
    vecs = {}

    def oracle_p(s):
        v = vecs.get(s)
        if v is None:
            m = base.copy()
            for t in s:
                m = np.maximum(m, rows[t])
            v = vecs[s] = {p: float(m[sl[p]].sum()) for p in sl}
        return v

    def ubp(s):
        """Per property (weighted): the oracle, tightened by the cached bound of V_p of the same restricted set."""
        o = oracle_p(s); out = {}
        for p in sl:
            r = ev.mem.get(ev._key(p, ev.restrict(p, s, fold), fold))
            out[p] = min(o[p], ev.P.props[p].weight * r["bound"]) if r else o[p]
        return out

    def ub(s):
        return sum(ubp(s).values())

    def targets(s, thr):
        """Raw per-property targets: V_p <= target_p proves V(S) <= thr (the others at their bounds)."""
        u = ubp(s); tot = sum(u.values()); w = {p: ev.P.props[p].weight for p in sl}
        return {p: (thr - 1e-6 - (tot - u[p])) / w[p] for p in sl}

    i, pruned, timed_out, pruned_target = 0, 0, False, 0
    while i < len(cands):
        if cands[i][0] <= thr + 1e-9:
            break
        if time_limit and time.time() - t0 > time_limit:
            timed_out = True
            break
        bt = []
        while i < len(cands) and len(bt) < batch and cands[i][0] > thr + 1e-9:
            s = cands[i][1]; i += 1
            if s in done:
                continue
            if ub(s) <= thr + 1e-9:
                pruned += 1
                continue
            bt.append(s)
        if bt:
            early = ev.engine != "core"
            res = ev.total_many(bt, fold, [targets(s, thr) for s in bt] if early else None)
            again = []
            for s, r in zip(bt, res):
                if r["exhaustive"] or not early:
                    done[tuple(r["tools"])] = r
                elif r["upper"] <= thr - 1e-6 + 1e-9:          # proven not to beat thr: pruned by the early stop
                    pruned_target += 1
                else:
                    again.append(s)
            for r in (ev.total_many(again, fold) if again else []):      # exact attempt where the early stop did not settle it
                done[tuple(r["tools"])] = r
            b2 = _best(done)
            if b2["value"] > inc + 1e-9:
                best, inc = b2, b2["value"]
                thr = inc - near
            log(f"n={n}: {i}/{ncand} candidates, {len(done)} evaluated, best {inc:.1f} {','.join(best['tools'])}")
    # certificate: every set not evaluated has oracle bound <= thr (or was pruned by a cached bound), except when
    # timed out; an evaluated set that did not close may still exceed inc up to its bound
    open_ub = max([r["upper"] for r in done.values() if not r["exhaustive"]] + [inc])
    if timed_out and i < len(cands):
        open_ub = max(open_ub, cands[i][0])
    gap = round(max(0.0, open_ub - inc), 1)
    nearsets = sorted((r for r in done.values() if r["value"] >= inc - near - 1e-9), key=lambda r: -r["value"])
    return dict(n=n, best=best, status="optimal" if gap < 0.05 else "gap", gap=gap, evaluated=len(done),
                candidates=ncand, pruned_by_cache=pruned, pruned_by_target=pruned_target, vp_evals=ev.computed - c0,
                vp_not_closed=ev.not_closed - nc0,
                seconds=round(time.time() - t0, 1), near=nearsets, done=done, timed_out=timed_out,
                near_complete=not timed_out)


# ------------------------------------------------------------------ command
def read_pool(f):
    import pandas as pd
    df = pd.read_csv(f, sep="\t", dtype=str)
    return list(df[df.include == "yes"].tool), df


def parse_n(s):
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", required=True); ap.add_argument("--pool", required=True)
    import build as Bd
    Bd.add_freeze_args(ap)
    ap.add_argument("--n", default="1-8"); ap.add_argument("--force-in", default=""); ap.add_argument("--force-out", default="")
    ap.add_argument("--fixed-set", action="append", default=[], help="evaluate this set only (repeatable)")
    ap.add_argument("--robust", default="1.0,1.3,1.3p"); ap.add_argument("--trust", default="S", choices=["S", "P"])
    ap.add_argument("--engine", default="core", choices=["core", "fast", "lean"]); ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--cache"); ap.add_argument("--time-limit-inner", type=float, default=60.0)
    ap.add_argument("--max-nodes", type=int, default=0, help="node limit per V_p (memory guard; 0: none); a fit that "
                    "hits it keeps its incumbent and open bound, like one that hits the time limit")
    ap.add_argument("--time-limit-outer", type=float, default=0.0, help="seconds per n and fold (0: none)")
    ap.add_argument("--near", type=float, default=10.0); ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--folds", action="store_true", help="also select and fit on four folds, score the fifth")
    ap.add_argument("--allow-partial", action="store_true",
                    help="a tool with rows on only part of a property's cells runs to its cap without an answer there")
    ap.add_argument("--cooperace", default=str(Bd.COOPERACE), help="commit of this repository or directory")
    Bd.add_data_args(ap)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    a.freeze = Bd.freeze_arg(ap, a)
    log = lambda s: print(s, file=sys.stderr, flush=True)  # noqa: E731
    pool, pooldf = read_pool(a.pool)
    fin = [t for t in a.force_in.split(",") if t]; fout = [t for t in a.force_out.split(",") if t]
    fixed = [s.split(",") for s in a.fixed_set]
    tools = sorted(set(pool) | set(fin) | {t for s in fixed for t in s})
    t0 = time.time()
    ev = Evaluator(a.table, a.freeze, a.robust, a.engine, a.cache, a.jobs, tools, a.trust, True, None,
                   a.time_limit_inner, log=log, max_nodes=a.max_nodes or None,
                   data_kw=dict(allow_partial=a.allow_partial, replace=Bd.parse_replace(a.replace_rows),
                                allow_model_mismatch=a.allow_model_mismatch,
                                allow_excluded_cells=a.allow_excluded_cells, cooperace=a.cooperace))
    log(f"loaded in {time.time() - t0:.0f} s; {len(ev.mem)} cached V_p")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    m10 = next((m for m in ev.P.models if m == "1"), ev.P.models[0])
    m13 = next((m for m in ev.P.models if m == "1.3"), ev.P.models[-1])
    curve, setrows, nearrows, folds, fixrows = [], [], [], [], []
    props = list(ev.P.props)

    flagged = {r.tool: r.reason for r in pooldf.itertuples() if r.include == "yes" and r.reason != "-"}

    def flags(ts):
        """Members whose pool row carries a flag (incomplete or stale run, no fm-tools entry)."""
        return "; ".join(f"{t}: {flagged[t]}" for t in ts if t in flagged) or "-"

    def setrow(n, r):
        return dict(n=n, tools=",".join(r["tools"]), value=round(r["value"], 1),
                    **{p: r["per_prop"][p] for p in props}, wrong=r["wrong"], exhaustive=r["exhaustive"],
                    bound=round(r["bound"], 1))

    try:
        for s in fixed:
            r = ev.total(s)
            row = dict(n=len(s), tools=",".join(r["tools"]), value=round(r["value"], 1),
                       v10=round(r["models"][m10], 1), v13=round(r["models"][m13], 1), wrong=r["wrong"],
                       status="optimal" if r["exhaustive"] else "gap", gap=round(r["bound"] - r["value"], 1),
                       **{p: r["per_prop"][p] for p in props}, flags=flags(r["tools"]))
            if a.folds:
                ho = {m: 0.0 for m in ev.P.models}
                for k in range(len(ev.P.folds)):
                    rk = ev.total(s, k)
                    h = ev.heldout(rk["sched"], k)
                    for m in ho:
                        ho[m] += h[m]
                row.update({f"heldout_{m}": round(ho[m], 1) for m in ev.P.models})
            fixrows.append(row)
            (out / f"sched-fixed-{len(fixrows)}.json").write_text(json.dumps(r["sched"], indent=0))
        prev, best_prev = None, None
        for n in (parse_n(a.n) if a.n else []):
            res = search(ev, n, pool, fin, fout, None, a.near, a.time_limit_outer or None, (), a.batch, log,
                         extend=best_prev or ())
            b = res["best"]
            curve.append(dict(n=n, tools=",".join(b["tools"]), value=round(b["value"], 1),
                              v10=round(b["models"][m10], 1), v13=round(b["models"][m13], 1), wrong=b["wrong"],
                              status=res["status"], gap=res["gap"],
                              gain="" if prev is None else round(b["value"] - prev, 1),
                              sets_evaluated=res["evaluated"], vp_evals=res["vp_evals"], seconds=res["seconds"],
                              candidates=res["candidates"], pruned_by_cache=res["pruned_by_cache"],
                              pruned_by_target=res["pruned_by_target"], vp_not_closed=res["vp_not_closed"], nested="" if best_prev is None else
                              set(best_prev) <= set(b["tools"]), flags=flags(b["tools"])))
            for r in res["done"].values():
                setrows.append(setrow(n, r))
            for r in res["near"]:
                nearrows.append(dict(n=n, tools=",".join(r["tools"]), value=round(r["value"], 1),
                                     below_best=round(b["value"] - r["value"], 1), exhaustive=r["exhaustive"]))
            (out / f"sched-n{n}.json").write_text(json.dumps(b["sched"], indent=0))
            prev, best_prev = b["value"], list(b["tools"])
            log(f"n={n}: {b['value']:.1f} {res['status']} gap {res['gap']} {','.join(b['tools'])} ({res['seconds']} s)")
            if a.folds:
                ho = {m: 0.0 for m in ev.P.models}; fit = 0.0
                for k in range(len(ev.P.folds)):
                    rk = search(ev, n, pool, fin, fout, k, 0.0, a.time_limit_outer or None, [b["tools"]], a.batch,
                                lambda s: log(f"fold {k}: {s}"))
                    h = ev.heldout(rk["best"]["sched"], k)
                    for m in ho:
                        ho[m] += h[m]
                    fit += rk["best"]["value"]
                    folds.append(dict(n=n, fold=k, tools=",".join(rk["best"]["tools"]), status=rk["status"],
                                      gap=rk["gap"], fitted_train=round(rk["best"]["value"], 1),
                                      **{f"heldout_{m}": round(h[m], 1) for m in ev.P.models}))
                curve[-1].update({f"heldout_{m}": round(ho[m], 1) for m in ev.P.models})
            _write(out, curve, setrows, nearrows, folds, fixrows)
    finally:
        ev.close()
        _write(out, curve, setrows, nearrows, folds, fixrows)
        summ = dict(argv=sys.argv[1:], ident=ev.P.ident, cache_ident=ev.ident, models=ev.P.models, pool=pool,
                    force_in=fin, force_out=fout, fixed=fixed, engine=a.engine, jobs=a.jobs,
                    time_limit_inner=a.time_limit_inner, time_limit_outer=a.time_limit_outer, near=a.near,
                    vp_computed=ev.computed, vp_cached=len(ev.mem), seconds=round(time.time() - t0, 1),
                    excluded={r.tool: r.reason for r in pooldf.itertuples() if r.include != "yes"},
                    memory=_memory(), provenance=ev.P.prov)
        (out / "summary.json").write_text(json.dumps(summ, indent=1, default=str) + "\n")


def _memory():
    """Peak memory: of the largest process, and of the cgroup, which includes all workers, where it can be read."""
    import resource
    out = dict(max_process_mb=round(max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                                        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss) / 1024))
    try:
        cg = Path("/proc/self/cgroup").read_text().split("::")[-1].strip()
        out["cgroup_peak_mb"] = round(int(Path(f"/sys/fs/cgroup{cg}/memory.peak").read_text()) / 2**20)
    except (OSError, ValueError):
        pass
    return out


def _write(out, curve, setrows, nearrows, folds, fixrows):
    import pandas as pd
    for name, rows in (("curve", curve), ("sets", setrows), ("near", nearrows), ("folds", folds), ("fixed", fixrows)):
        if rows:
            df = pd.DataFrame(rows)
            if name == "sets":
                df = df.drop_duplicates(["n", "tools"])
            df.to_csv(out / f"{name}.tsv", sep="\t", index=False)


if __name__ == "__main__":
    main()
