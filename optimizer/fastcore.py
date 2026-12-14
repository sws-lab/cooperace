"""Fast exact engine for first-verdict schedules: a drop-in for core.solve with the same optimum and certificate.

The model, evaluator, candidate caps, objective and node bound are those of core.py; its public functions are
re-exported unchanged. Differences in how the branch and bound gets to the same result:

- cap dominance: of the caps of one child tool that make the same positive decisions in every model, only the
  lowest safe one is explored (a lower cap leaves the same tasks decided with less elapsed time; that can change a
  later outcome only by letting a later tool decide a task that would otherwise run out of budget, which is never
  worse unless a remaining tool has a negative-score answer there, or a wrong one with nowrong);
- the node keeps only the tasks that a remaining tool can still decide with a nonzero score (or wrongly) within
  the budget; the others can no longer change the score or the feasibility;
- the children of a node, all tools, options and models at once, and of its siblings after the same tool still
  waiting on the stack, are computed in one batch of array operations (the event sweep of core._children, on one
  grid of all candidate caps); the leaves of the batch can raise the incumbent early;
- Prepared: arrays of a pool of tools prepared once for many subsets; warm start (seeds, lower) and early stop
  (target).

Among schedules of equal value the one returned can differ from core.solve's (deterministic for given input).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from core import (B, NONE, TICKS, Instance, Result, _changes_lb, _child_state, _children, _children_dense,  # noqa: F401
                  _lcs, _Node, _ref_indices, _tt_key, _ub, burn_bound, caps_expressible, changes, evaluate, tick,
                  ticks, to_sched, value, wrong_count)


@dataclass
class FastResult(Result):
    """core.Result plus target (the early-stop value, or None) and dominated (children skipped by cap dominance)."""
    target: float | None = None
    dominated: int = 0


class _Pre:
    """Arrays of an instance for the search, built once and cached on the instance (inst._fastpre)."""

    def __init__(self, inst: Instance):
        M, k, n = inst.M, inst.k, inst.n
        E = np.stack([np.asarray(e, float) for e in inst.Et])                         # [M, k, n], ticks
        P = np.zeros((M, k, n))
        CAND = np.zeros((M, k, n), bool)                                               # accepted-capable within B
        for m in range(M):
            for i in inst.usable:
                P[m, i] = inst.P[m][i]
                CAND[m, i] = np.isin(inst.A[m][i], list(set().union(*inst.optl[i]))) & (E[m, i] <= inst.Bt)
        S = np.asarray(inst.S, float)
        W = ~np.asarray(inst.OK, bool)
        self.S, self.WRONG = S, W
        t = lambda x: np.ascontiguousarray(x.transpose(1, 0, 2))                       # noqa: E731  [k, M, n]
        self.E, self.P = t(E), t(P)
        self.CANDNZ = t(CAND & ((S != 0) | W)[None])        # can still change the score or the feasibility
        self.NEG = t(CAND & (S < 0)[None])                  # makes cap dominance unsafe (score objective)
        self.NEGW = t(CAND & ((S < 0) | W)[None])           # same with nowrong
        self.ACC = {(i, o): np.stack([inst.acc[(m, i, o)] for m in range(M)])
                    for i in inst.usable for o in range(len(inst.optl[i]))}
        caps = set()
        for i in inst.usable:
            caps |= set(inst.caps[i].tolist())
        self.G = np.array(sorted(caps)) if caps else np.array([inst.B])
        self.gi = {i: np.searchsorted(self.G, inst.caps[i]) for i in inst.usable}
        self.capset = {i: set(inst.caps[i].tolist()) for i in inst.usable}
        _grid(self)
        self.root_idx = np.flatnonzero(self.CANDNZ[inst.usable].any((0, 1))) if inst.usable else np.zeros(0, int)


def _grid(pre):
    """The grid G of all candidate caps (seconds; GT in ticks). pre.LT: when all grid caps are whole seconds,
    LT[x + 1] = number of grid caps <= x for integer x in [-1, top]. For a time t in ticks (an integer) and a whole
    cap c: c * TICKS <= t iff c <= t // TICKS, and c * TICKS >= t iff c > ceil(t / TICKS) - 1 (exact integer
    division), so the grid positions are table lookups. pre.IE: first grid cap >= each answer time."""
    G = pre.G
    pre.GT = ticks(G)
    if len(G) and np.all(G == np.floor(G)) and G[-1] < 1e6:
        top = int(G[-1])
        pre.LT = np.searchsorted(G, np.arange(-1, top + 1), "right")
        pre.top = top
        E = np.where(np.isfinite(pre.E), pre.E, (top + 2) * TICKS)
        f = -np.floor_divide(-E, TICKS) - 1                         # ceil(e / TICKS) - 1, exact
        pre.IE = pre.LT[np.clip(f, -1, top).astype(np.int64) + 1]
    else:
        pre.LT = None
        pre.IE = np.searchsorted(pre.GT, pre.E.ravel(), "left").reshape(pre.E.shape)


def _qright(pre, x):
    """searchsorted(pre.GT, x, 'right') for an array x of ticks: the first grid cap above x."""
    if pre.LT is None:
        return np.searchsorted(pre.GT, x.ravel(), "right").reshape(x.shape)
    f = np.floor_divide(np.clip(x, -TICKS, (pre.top + 1) * TICKS), TICKS)
    return pre.LT[np.clip(f, -1, pre.top).astype(np.int64) + 1]


def _pre(inst):
    p = getattr(inst, "_fastpre", None)
    if p is None:
        p = _Pre(inst)
        inst._fastpre = p
    return p


BATCH = 60000                                  # task rows x remaining tools per batched expansion


class _FNode:
    """A prefix and its state on the tasks still relevant (idx): elapsed el and alive al per model [M, len(idx)]."""
    __slots__ = ("prefix", "used", "idx", "el", "al", "g", "kids", "group", "bnd", "popped")

    def __init__(self, prefix, used, idx, el, al, g):
        self.prefix, self.used, self.idx, self.el, self.al, self.g = prefix, used, idx, el, al, g
        self.kids = None                      # its children, once computed (in a batch with its siblings)
        self.group = None                     # siblings after the same tool (share idx and remaining tools)
        self.bnd, self.popped = np.inf, False


def _expand(inst, pre, nodes, rem, nowrong, dom, thr, raw=False):
    """Children of several nodes that share rem and idx (siblings after the same tool), in one batch.

    First compacts the nodes to the tasks still relevant for rem (alive in some node and model, and decidable by a
    remaining tool with a nonzero score or wrongly within the budget). Then, per node, for every child type (tool i
    in rem, option o): (i, o, vals [K], bnds [K], feas [K] or None, keep [K] or None), where vals and bnds are the
    child values and bounds of core.solve (gains and ubs as core._children, min over the models), feas the nowrong
    feasibility and keep False for caps dominated by a lower safe cap of the same positive-decision group (computed
    where at least two feasible caps have a bound above thr). raw=True returns (i, o, gains, ubs, feas) instead."""
    M, Bb = inst.M, inst.Bt
    G = pre.G; KG = len(G); K1 = KG + 1
    N = len(nodes)
    r = len(rem); remarr = np.array(rem, dtype=np.intp)
    cts = [(i, o) for i in rem for o in range(len(inst.optl[i]))]
    C = len(cts)
    marr = np.arange(M)
    idx = nodes[0].idx
    if len(idx):
        ix = (remarr[:, None, None], marr[None, :, None], idx[None, None, :])
        Er = pre.E[ix]                                                                       # [r, M, na]
        fitok = pre.CANDNZ[ix] & (Er[None] + np.stack([nd.el for nd in nodes])[:, None] <= Bb)   # [N, r, M, na]
        keep_t = (np.stack([nd.al for nd in nodes]) & fitok.any(1)).any((0, 1))
        if not keep_t.all():
            idx = idx[keep_t]
            for nd in nodes:
                nd.idx, nd.el, nd.al = idx, nd.el[:, keep_t], nd.al[:, keep_t]
            Er = Er[:, :, keep_t]
    na = len(idx)
    if not na:
        out = []
        for nd in nodes:
            row = []
            for i, o in cts:
                K = len(inst.caps[i])
                if raw:
                    row.append((i, o, np.zeros((M, K)), np.zeros((M, K)), np.ones(K, bool)))
                else:
                    v = np.full(K, nd.g.min())
                    row.append((i, o, v, v, None, None))
            out.append(row)
        return out
    NB = N * M                                         # blocks: (node, model)
    zb = M * na                                        # z per node
    z = N * zb
    ix = (remarr[:, None, None], marr[None, :, None], idx[None, None, :])
    alz = np.stack([nd.al for nd in nodes]).reshape(z)
    elz = np.stack([nd.el for nd in nodes]).reshape(z)
    Er = np.tile(Er.reshape(r, zb), (1, N))                                                  # [r, z]
    Pr = np.where(alz[None], np.tile(pre.P[ix].reshape(r, zb), (1, N)), 0.0)
    th = Bb - elz[None] - Er                           # a remaining tool still fits iff the time taken is <= th
    ie = np.tile(pre.IE[ix].reshape(r, zb), (1, N))    # first grid cap c >= e (KG: none)
    tot = elz[None] + Er
    ar = np.arange(r)
    bz = np.repeat(np.arange(NB), na)                  # block of each z
    if r > 1:
        # thresholds in descending order: h(x) = max P over the prefix with th >= x; dropping position s when x
        # passes th[s] lowers h from pm[s] to pm[s-1] (event at the first grid cap above th[s])
        order = np.argsort(-th, axis=0)
        ths = np.take_along_axis(th, order, 0)
        Ps = np.take_along_axis(Pr, order, 0)
        q = _qright(pre, ths)
        Pex = np.where(order[:, None, :] == ar[None, :, None], 0.0, Ps[:, None, :])     # [s, a, z]: tool a left out
        pm = np.maximum.accumulate(Pex, axis=0)
        drop = np.empty_like(pm)
        drop[1:] = pm[:-1] - pm[1:]
        drop[0] = -pm[0]
        valid = (q[:, None, :] < ie[None, :, :]) & (q < KG)[:, None, :]
        flat = (bz[None, None, :] * r + ar[None, :, None]) * K1 + q[:, None, :]
        ev = np.bincount(flat[valid], weights=drop[valid], minlength=NB * r * K1).reshape(NB, r, K1)
        h0 = pm[-1]                                                      # [a, z]
        hsw = h0 + np.where(valid, drop, 0.0).sum(0)
        X = np.where(Er[:, None, :] + tot[None, :, :] <= Bb, Pr[:, None, :], 0.0)        # [b, a, z]
        X[ar, ar] = 0.0
        after_na = X.max(0)                                              # [a, z]
    else:
        ev = np.zeros((NB, r, K1)); h0 = np.zeros((r, z)); hsw = h0; after_na = h0
    h0s = h0.reshape(r, NB, na).sum(-1).T                                # [NB, a]
    a_ct = np.array([rem.index(i) for i, _ in cts])
    t_ct = np.array([i for i, _ in cts])
    ACC = np.tile(np.stack([pre.ACC[ct][:, idx].reshape(zb) for ct in cts]), (1, N))       # [C, z]
    iec, totc = ie[a_ct], tot[a_ct]
    ans = ACC & alz[None] & (totc <= Bb)
    sw = iec < KG
    aft = np.where(ans, 0.0, after_na[a_ct])
    flatc = (bz[None, :] * C + np.arange(C)[:, None]) * K1 + iec        # [C, z]
    ev2 = np.bincount(flatc[sw], weights=(aft - hsw[a_ct])[sw], minlength=NB * C * K1).reshape(NB, C, K1)
    ubg = (h0s[:, a_ct, None] + np.cumsum(ev[:, a_ct] + ev2, axis=2)[:, :, :KG]).reshape(N, M, C, KG)
    Sz = np.tile(pre.S[t_ct][:, idx], (1, NB))                           # [C, z]
    d = ans & sw
    gg = np.cumsum(np.bincount(flatc[d], weights=Sz[d], minlength=NB * C * K1).reshape(NB, C, K1),
                   axis=2)[:, :, :KG].reshape(N, M, C, KG)
    if nowrong:
        Wz = np.tile(pre.WRONG[t_ct][:, idx], (1, NB))
        firstw = np.where(d & Wz, iec, KG).reshape(C, N, zb).min(2)      # [C, N]
    out = []
    unsafe = {}
    pg = None
    for n_, nd in enumerate(nodes):
        row = []
        for c_, (i, o) in enumerate(cts):
            gi = pre.gi[i]
            gains = gg[n_, :, c_][:, gi]; ubs = ubg[n_, :, c_][:, gi]
            feas = gi < firstw[c_, n_] if nowrong else None
            if raw:
                row.append((i, o, gains, ubs, np.ones(len(gi), bool) if feas is None else feas))
                continue
            vals = (nd.g[:, None] + gains).min(0)
            bnds = (nd.g[:, None] + gains + ubs).min(0)
            keep = None
            K = len(gi)
            if dom and K > 1:
                push = bnds > thr
                if feas is not None:
                    push &= feas
                if push.sum() > 1:
                    a = a_ct[c_]
                    if (n_, a) not in unsafe:
                        sl = slice(n_ * zb, (n_ + 1) * zb)
                        unsafe[(n_, a)] = _unsafe(inst, pre, nowrong, ix, r, a, alz[sl], elz[sl], Er[:, sl],
                                                  inst.capsT[i])
                    if pg is None:
                        dp = d & (Sz > 0)
                        pg = np.cumsum(np.bincount(flatc[dp], minlength=NB * C * K1).reshape(NB, C, K1),
                                       axis=2)[:, :, :KG].reshape(N, M, C, KG)
                    pos = pg[n_, :, c_][:, gi]
                    newg = np.ones(K, bool)
                    newg[1:] = (pos[:, 1:] != pos[:, :-1]).any(0)
                    grp = np.cumsum(newg) - 1
                    first = np.full(grp[-1] + 1, K)
                    sidx = np.flatnonzero(~unsafe[(n_, a)])
                    np.minimum.at(first, grp[sidx], sidx)
                    keep = np.arange(K) <= first[grp]
            row.append((i, o, vals, bnds, feas, keep))
        out.append(row)
    return out


def _unsafe(inst, pre, nowrong, ix, r, a, alz, elz, Er, caps):
    """[K]: cap c of child tool a is unsafe as a dominating (lower) cap if a task where the tool runs longer than c
    is still alive at el + c and a remaining tool other than a has a negative (or, with nowrong, wrong) answer
    there that fits from el + c."""
    zb = len(alz)
    NEG = pre.NEGW if nowrong else pre.NEG
    negm = NEG[ix].reshape(r, zb) & alz[None]
    if r < 2:
        return np.zeros(len(caps), bool)
    others = np.arange(r) != a
    rk = np.flatnonzero(negm[others].any(0))
    if not len(rk):
        return np.zeros(len(caps), bool)
    nth = np.where(negm[:, rk], inst.Bt - Er[:, rk], -np.inf)
    nth[a] = -np.inf
    nth = nth.max(0)
    Cv = caps[:, None]
    elr = elz[rk]
    bad = (Er[a, rk][None, :] > Cv) & (elr[None, :] + Cv <= nth[None, :]) & (elr[None, :] + Cv < inst.Bt)
    return bad.any(1)


def _child(inst, pre, node, i, o, c):
    return _childs(inst, pre, node, i, o, [c])[0]


def _childs(inst, pre, node, i, o, caps):
    """The children of node that append tool i with option o and each cap of caps (states as core._child_state)."""
    c = ticks(np.asarray(caps, float))[:, None, None]
    E = pre.E[i][:, node.idx][None]                                      # [1, M, na]
    dec = node.al[None] & pre.ACC[(i, o)][:, node.idx][None] & (E <= c) & (node.el[None] + E <= inst.Bt)
    el2 = node.el[None] + np.where(node.al[None] & ~dec, np.minimum(E, c), 0.0)
    g = node.g[None] + (dec * pre.S[i][node.idx][None, None, :]).sum(2)
    al2 = node.al[None] & ~dec & (el2 < inst.Bt)
    return [_FNode(node.prefix + ((i, o, float(x)),), node.used | {i}, node.idx, el2[k], al2[k], g[k])
            for k, x in enumerate(caps)]


def solve(inst: Instance, seeds=(), time_limit=600.0, nowrong=False, ref=None, max_changes=None, eps=1e-6,
          log=None, max_nodes=None, target=None, lower=None, dominance=True):
    """core.solve with the same arguments and the same value, bound and exhaustive flag, faster. Additions:

    target=U   early stop: prove only that the optimum is at most U. Nodes whose bound is at most
               max(incumbent, U) are cut. A returned value above U is the optimum; otherwise the optimum is at most
               bound (= U when exhaustive).
    lower=v    warm start by value: a schedule of value v is known (e.g. the optimum of a subset of the tools).
               Nodes whose bound is at most v are cut; if nothing better exists the result has value v, bound v,
               an empty schedule and incumbent_from "lower". With the schedule at hand prefer
               seeds=[(name, schedule)] (a subset's optimum has candidate caps, so it is accepted as a seed).
    dominance  False switches cap dominance off (for tests)."""
    if getattr(inst, "additive", False):
        raise NotImplementedError("additive time model (el0, start_cost, overrun) is implemented in core.py only")
    t0 = time.time()
    pre = _pre(inst)
    n, M = inst.n, inst.M
    dom = dominance and max_changes is None
    ridx = pre.root_idx
    root = _FNode((), frozenset(), ridx, np.zeros((M, len(ridx))), np.ones((M, len(ridx)), bool), np.zeros(M))
    best_v, best_p, src = 0.0, (), "empty"
    if max_changes is not None and len(ref) > max_changes:
        best_v = -np.inf
    for name, s in seeds:
        try:
            pre_s = tuple((inst.tools.index(t), inst.option_index(inst.tools.index(t), a), float(c)) for t, c, a in s)
        except ValueError:
            continue
        if any(c not in pre.capset[i] for i, _, c in pre_s):
            continue
        v = value(inst, s)
        okc = max_changes is None or changes(ref, s) <= max_changes
        okw = not nowrong or wrong_count(inst, s) == 0
        if okc and okw and v > best_v + eps:
            best_v, best_p, src = v, pre_s, name
    if lower is not None and lower > best_v + eps:
        best_v, best_p, src = float(lower), None, "lower"
    floor = -np.inf if target is None else float(target)
    root_ub = min(_ub(inst, m, inst.usable, np.zeros(n), np.ones(n, bool)) for m in range(M))
    stack = [(root_ub, root)]
    seen = {}
    refidx = _ref_indices(inst, ref, max_changes)
    nodes = ndom = 0
    open_bound = -np.inf
    usable = inst.usable
    def leaf(prefix, i, o, vals, feas, best_v, best_p, src):
        """The best feasible value among the children (prefix + (i, o, cap)) as incumbent, as core.solve does."""
        Cv = inst.caps[i]
        for j in np.argsort(-vals, kind="stable"):
            if (feas is not None and not feas[j]) or vals[j] <= best_v + eps:
                break
            p = prefix + ((i, o, float(Cv[j])),)
            if max_changes is not None and changes(ref, to_sched(inst, p)) > max_changes:
                continue
            return float(vals[j]), p, "search"
        return best_v, best_p, src

    while stack:
        bd, node = stack.pop()
        if bd <= max(best_v, floor) + eps:
            continue
        if time.time() - t0 > time_limit or (max_nodes and nodes >= max_nodes):
            open_bound = max(open_bound, bd, *(b for b, _ in stack))
            break
        nodes += 1
        if log and nodes % 20000 == 0:
            log(f"  nodes {nodes} incumbent {best_v:.1f} stack {len(stack)} {time.time() - t0:.0f}s")
        node.popped = True
        if node.kids is None:
            # expand this node together with its siblings still waiting on the stack above the incumbent
            rem = [i for i in usable if i not in node.used]
            thr = max(best_v, floor) + eps
            part = [node]
            if node.group:
                rows = M * max(1, len(node.idx)) * max(1, len(rem))
                part += [x for x in node.group if x is not node and x.kids is None and not x.popped
                         and x.bnd > thr][:max(0, BATCH // rows - 1)]
            for ch, kd in zip(part, _expand(inst, pre, part, rem, nowrong, dom, thr)):
                ch.kids = kd
                if ch is not node:
                    for i2, o2, vals, _, feas, _ in kd:          # their leaves can raise the incumbent now
                        if vals.max() > best_v + eps:
                            best_v, best_p, src = leaf(ch.prefix, i2, o2, vals, feas, best_v, best_p, src)
        kids = []
        thr = max(best_v, floor) + eps
        for i, o, vals, bnds, feas, keep in node.kids:
            Cv = inst.caps[i]
            push = bnds > thr
            if feas is not None:
                push &= feas
            sel = np.flatnonzero(push)
            if keep is not None and len(sel) > 1:
                ndom += int((~keep[sel]).sum())
                sel = sel[keep[sel]]
            for j in sel:
                kids.append((float(bnds[j]), float(vals[j]), i, o, float(Cv[j])))
            # leaves: the best feasible child value updates the incumbent
            if vals.max() > best_v + eps:
                best_v, best_p, src = leaf(node.prefix, i, o, vals, feas, best_v, best_p, src)
                thr = max(best_v, floor) + eps
        node.kids = node.group = None          # free memory: a node is expanded once
        kids.sort()
        thr = max(best_v, floor) + eps
        kids = [k for k in kids if k[0] > thr]
        byio = {}
        for k in kids:
            byio.setdefault((k[2], k[3]), []).append(k[4])
        states = {}
        for (i, o), cs in byio.items():
            for c, st in zip(cs, _childs(inst, pre, node, i, o, cs)):
                states[(i, o, c)] = st
        push = []
        for bnd, _, i, o, c in kids:
            ch = states[(i, o, c)]
            if max_changes is not None and _changes_lb(ref, to_sched(inst, ch.prefix)) > max_changes:
                continue
            key = _tt_key(ch.prefix, refidx)
            prev = seen.setdefault(key, [])
            if any((p >= ch.g - eps).all() for p in prev):
                continue                       # the same state was reached with at least this score
            prev[:] = [p for p in prev if not (ch.g >= p - eps).all()] + [ch.g]
            push.append((bnd, ch))
        groups = {}
        for bnd, ch in push:
            ch.bnd = bnd
            groups.setdefault(ch.prefix[-1][0], []).append(ch)
        for chs in groups.values():
            for ch in chs:
                ch.group = chs
        stack.extend(push)
    exhaustive = open_bound == -np.inf
    bound = max(best_v, floor, open_bound)
    sched = [] if best_p is None else to_sched(inst, best_p)
    return FastResult(sched, best_v, bound, exhaustive, nodes, time.time() - t0, src, target=target, dominated=ndom)


class Prepared:
    """One property over a pool of tools, prepared once for many calls on subsets of the tools.

        P = Prepared(D.instance(p, models, trust))     # D: build.Data over the whole pool
        r = P.optimum(["goblint", "deagle", "theta"], seeds=..., lower=..., target=..., time_limit=...)

    P.instance(tools) is the core.Instance of the subset (the same as building it from the subset's rows, tools in
    pool order), sharing the pool's arrays; optimum(tools, **kw) is solve on it."""

    def __init__(self, inst: Instance, cache=256):
        self.pool = inst
        self.pre = _pre(inst)
        self._cache, self._cmax = {}, cache

    @classmethod
    def from_data(cls, D, prop, models, trust="S", mask=None, extra_caps=None, min_cap=15.0):
        return cls(D.instance(prop, models, trust, mask=mask, extra_caps=extra_caps, min_cap=min_cap))

    def instance(self, tools):
        P, pp = self.pool, self.pre
        want = set(tools)
        idx = [i for i, t in enumerate(P.tools) if t in want]
        key = tuple(idx)
        if key in self._cache:
            return self._cache[key]
        pos = {i: j for j, i in enumerate(idx)}
        sub = object.__new__(Instance)
        sub.tools = [P.tools[i] for i in idx]
        sub.A = [a[idx] for a in P.A]
        sub.E = [e[idx] for e in P.E]
        sub.Et = [e[idx] for e in P.Et]
        sub.S, sub.OK = P.S[idx], P.OK[idx]
        sub.opts = {t: P.opts[t] for t in sub.tools if t in P.opts}
        sub.B, sub.Bt, sub.min_cap = P.B, P.Bt, P.min_cap
        sub.extra_caps = {t: c for t, c in P.extra_caps.items() if t in want}
        sub.k, sub.n, sub.M = len(idx), P.n, P.M
        # additive time model (core.Instance.__post_init__): per model run start, per-tool start cost and overrun
        sub.el0, sub.el0t = P.el0, list(P.el0t)
        sub.start_cost = [{t: d[t] for t in sub.tools if t in d} for d in P.start_cost] if P.start_cost else P.start_cost
        sub.overrun = [{t: d[t] for t in sub.tools if t in d} for d in P.overrun] if P.overrun else P.overrun
        sub.stt = [x[idx] for x in P.stt]
        sub.ovt = [x[idx] for x in P.ovt]
        sub.additive = any(sub.el0t) or any(x.any() for x in sub.stt) or any(x.any() for x in sub.ovt)
        use = [i for i in P.usable if i in pos]
        sub.usable = [pos[i] for i in use]
        sub.optl = {pos[i]: P.optl[i] for i in use}
        sub.acc = {(m, pos[i], o): v for (m, i, o), v in P.acc.items() if i in pos}
        sub.caps = {pos[i]: P.caps[i] for i in use}
        sub.capsT = {pos[i]: P.capsT[i] for i in use}
        sub.P = [{pos[i]: Pm[i] for i in use} for Pm in P.P]
        sub.wrong_row = P.wrong_row[idx]
        q = object.__new__(_Pre)
        q.S, q.WRONG = pp.S[idx], pp.WRONG[idx]
        q.E, q.P, q.CANDNZ, q.NEG, q.NEGW = pp.E[idx], pp.P[idx], pp.CANDNZ[idx], pp.NEG[idx], pp.NEGW[idx]
        q.ACC = {(pos[i], o): v for (i, o), v in pp.ACC.items() if i in pos}
        caps = set()
        for i in use:
            caps |= pp.capset[i]
        q.G = np.array(sorted(caps)) if caps else np.array([P.B])
        q.gi = {pos[i]: np.searchsorted(q.G, P.caps[i]) for i in use}
        q.capset = {pos[i]: pp.capset[i] for i in use}
        _grid(q)
        q.root_idx = np.flatnonzero(q.CANDNZ[sub.usable].any((0, 1))) if use else np.zeros(0, int)
        sub._fastpre = q
        if len(self._cache) >= self._cmax:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = sub
        return sub

    def optimum(self, tools, **kw):
        return solve(self.instance(tools), **kw)
