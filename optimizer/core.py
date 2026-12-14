"""Exact first-verdict schedule search for one property: model, evaluator, candidate caps, branch and bound.

Model (that of fvlib.evaluate): a schedule is a sequence of (tool, cap, accepted
verdicts), each tool at most once. On a task, tools run in order while the task is undecided and its elapsed CPU
time is below the budget B. A tool whose accepted verdict comes at time e <= cap with elapsed + e <= B decides the
task and scores its own pre-run row; otherwise it adds min(e, cap) to the elapsed time. Times are per model
(slack, memory model, gate), see fvlib.times; e = inf (no row, or out of memory in the pessimistic model) runs to
the cap. Objective: min over the models of the summed score (one model: plain score), optionally never wrong.

Time arithmetic is exact: an Instance converts its times once to integer ticks of 10 ns (TICKS per second, held in
float64, exact below 2**53), and the budget and every cap to the same unit; the search compares and adds integers
only. 1 s + slack x cpu is a whole number of ticks for cpu times in microseconds (the pre-run tables) and a slack
with at most two decimals; other times are rounded to the nearest tick. Caps stay whole seconds (or B) in schedules.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

B = 870.0
NONE = 0
TICKS = 10 ** 8                     # time unit: 10 ns


def ticks(x):
    """Seconds to integer ticks (float64 holding integers; inf stays inf)."""
    x = np.asarray(x, float)
    return np.where(np.isfinite(x), np.round(x * TICKS), x)


def tick(c):
    """One time (a cap) in seconds to ticks."""
    return float(round(c * TICKS)) if math.isfinite(c) else c


def _cap_of_ticks(t, B=B, min_cap=15.0):
    c = max(min_cap, -(-int(t) // TICKS))          # exact ceiling to whole seconds of a time in ticks
    return B if c >= B - 1 else float(c)


def caps_expressible(c, B=B, min_cap=15.0):
    """The cap a conf can express for a wish c: an integer in [min_cap, B-2], or uncapped (B); the least such cap
    that admits an answer at time c (taken to the tick). fvlib.emit writes ceil(cap) when cap < B-1 and leaves the
    tool uncapped otherwise."""
    return _cap_of_ticks(tick(c), B, min_cap)


@dataclass
class Instance:
    """One property under one or more models. Arrays are [model][tool, task] or [tool, task]."""
    tools: list
    A: list                      # per model: int8 [k, n] answers (NONE / verdict codes)
    E: list                      # per model: float [k, n] time of the row (inf: runs to the cap)
    S: np.ndarray                # float [k, n] score of the row
    OK: np.ndarray               # bool [k, n] the answer is right (wrong = answer given and not OK)
    opts: dict                   # tool -> list of frozenset(accepted verdicts); empty or missing: tool not usable
    B: float = B
    min_cap: float = 15.0
    extra_caps: dict = field(default_factory=dict)   # tool -> caps to add (e.g. the seed's)
    # Additive time model (fvlib.Additive), per model; defaults leave the model above unchanged. el0: elapsed time
    # at the run's start (s); start_cost: tool -> time paid when the tool starts on a live task; overrun: tool -> time
    # added to the cap when the tool is stopped there (it then takes cap + overrun). Caps compare with E only.
    el0: list = None
    start_cost: list = None
    overrun: list = None

    def __post_init__(self):
        self.k, self.n, self.M = len(self.tools), self.S.shape[1], len(self.A)
        self.Et = [ticks(e) for e in self.E]          # times in ticks: all comparisons and sums use these
        self.Bt = tick(self.B)
        z = [0.0] * self.M
        self.el0t = [tick(x) for x in (self.el0 or z)]
        self.stt = [ticks([(d or {}).get(t, 0.0) for t in self.tools]) for d in (self.start_cost or [None] * self.M)]
        self.ovt = [ticks([(d or {}).get(t, 0.0) for t in self.tools]) for d in (self.overrun or [None] * self.M)]
        self.additive = any(self.el0t) or any(x.any() for x in self.stt) or any(x.any() for x in self.ovt)
        self.usable = [i for i, t in enumerate(self.tools) if self.opts.get(t)]
        self.optl = {i: list(self.opts[self.tools[i]]) for i in self.usable}
        self.acc = {(m, i, o): np.isin(self.A[m][i], list(acc)) for m in range(self.M) for i in self.usable
                    for o, acc in enumerate(self.optl[i])}
        self.caps = {}
        for i in self.usable:
            c = {self.B}
            for m in range(self.M):
                anyacc = np.isin(self.A[m][i], list(set().union(*self.optl[i])))
                e = self.Et[m][i][anyacc & (self.Et[m][i] <= self.Bt)]
                c |= {_cap_of_ticks(x, self.B, self.min_cap) for x in np.unique(e)}
            c |= {caps_expressible(x, self.B, self.min_cap) for x in self.extra_caps.get(self.tools[i], [])}
            self.caps[i] = np.array(sorted(c))
        self.capsT = {i: ticks(c) for i, c in self.caps.items()}
        # positive score an accepted-capable answer can bring (for the bound), per model
        self.P = [{i: np.where(np.isin(self.A[m][i], list(set().union(*self.optl[i]))) & (self.S[i] > 0) &
                               (self.Et[m][i] <= self.Bt), self.S[i], 0.0) for i in self.usable} for m in range(self.M)]
        self.wrong_row = (self.A[0] != NONE) & ~self.OK

    def option_index(self, i, acc):
        return self.optl[i].index(frozenset(acc))


def evaluate(inst: Instance, sched, m=0, detail=False):
    """sched: [(tool, cap, frozenset(accepted))]. Same arithmetic as fvlib.evaluate."""
    n = inst.n; Bb = inst.Bt
    el = np.full(n, inst.el0t[m]); dec = np.zeros(n, bool); who = np.full(n, -1); pts = np.zeros(n)
    for t, cap, acc in sched:
        i = inst.tools.index(t)
        cap = tick(cap)
        act = ~dec & (el < Bb)
        e = inst.Et[m][i]
        el = el + np.where(act, inst.stt[m][i], 0.0)
        ok = act & np.isin(inst.A[m][i], list(acc)) & (e <= cap) & (el + e <= Bb)
        pts[ok] = inst.S[i][ok]; who[ok] = i; dec |= ok
        el = el + np.where(act & ~ok, np.where(e > cap, cap + inst.ovt[m][i], e), 0.0)
    if detail:
        return float(pts.sum()), dict(pts=pts, who=who, el=np.minimum(el, Bb) / TICKS)
    return float(pts.sum())


def burn_bound(inst):
    """What caps between answer times can add to the optimum over the candidate caps (score objective).
    Lowering every cap to the largest candidate below it keeps every decided task's deciding tool and lowers every
    elapsed time; it can only let a task that ran out of budget be decided now, at worst by a wrong answer. So the
    optimum over all expressible caps exceeds the candidate optimum by at most the summed worst penalty of tasks
    with an accepted-capable wrong answer that fits in the budget (max over the models)."""
    w = 0.0
    for m in range(inst.M):
        worst = np.zeros(inst.n)
        for i in inst.usable:
            cap_ok = np.isin(inst.A[m][i], list(set().union(*inst.optl[i]))) & (inst.Et[m][i] <= inst.Bt)
            worst = np.minimum(worst, np.where(cap_ok, inst.S[i], 0.0))
        w = max(w, float(-worst.sum()))
    return w


def value(inst, sched):
    return min(evaluate(inst, sched, m) for m in range(inst.M))


def wrong_count(inst, sched):
    w = 0
    for m in range(inst.M):
        _, det = evaluate(inst, sched, m, detail=True)
        j = np.where(det["who"] >= 0)[0]
        w = max(w, int((~inst.OK[det["who"][j], j]).sum()))
    return w


# ------------------------------------------------------------------ change distance (local-search moves)
def changes(ref, sched):
    """Minimum number of local-search moves (insert with cap and verdicts, remove, move, change cap, change
    verdicts) that turn ref into sched; both [(tool, cap, acc)]."""
    r = {t: (c, a) for t, c, a in ref}; s = {t: (c, a) for t, c, a in sched}
    n = sum(1 for t in s if t not in r) + sum(1 for t in r if t not in s)
    n += sum((r[t][0] != s[t][0]) + (r[t][1] != s[t][1]) for t in s if t in r)
    ro = [t for t, _, _ in ref if t in s]; so = [t for t, _, _ in sched if t in r]
    return n + len(so) - _lcs(ro, so)


def _lcs(x, y):
    L = [[0] * (len(y) + 1) for _ in range(len(x) + 1)]
    for i in range(len(x)):
        for j in range(len(y)):
            L[i + 1][j + 1] = L[i][j] + 1 if x[i] == y[j] else max(L[i][j + 1], L[i + 1][j])
    return L[-1][-1]


def _changes_lb(ref, prefix):
    """Lower bound on changes(ref, any schedule that starts with prefix)."""
    r = {t: (c, a) for t, c, a in ref}
    n = sum(1 for t, _, _ in prefix if t not in r)
    n += sum((r[t][0] != c) + (r[t][1] != a) for t, c, a in prefix if t in r)
    so = [t for t, _, _ in prefix if t in r]; ro = [t for t, _, _ in ref if t in {x for x, _, _ in prefix}]
    return n + len(so) - _lcs(ro, so)


def _tt_key(prefix, refidx):
    """Transposition-table key of a prefix [(tool index, option, cap)]. Without a change limit (refidx None): its set,
    since what a completion adds depends only on the set. Under the limit also the order of the prefix's tools that
    are in ref: two prefixes with the same set and this order have the same changes to ref for every completion (the
    move count depends only on the order of ref's tools), while a set alone would let a reordering that is further
    from ref cut the only prefix whose completions stay within the limit (test_tt_key_under_change_limit)."""
    s = frozenset(prefix)
    return s if refidx is None else (s, tuple(i for i, _, _ in prefix if i in refidx))


def _ref_indices(inst, ref, max_changes):
    return None if max_changes is None else frozenset(inst.tools.index(t) for t, _, _ in ref if t in inst.tools)


# ------------------------------------------------------------------ branch and bound
@dataclass
class Result:
    sched: list
    value: float
    bound: float          # proven upper bound on the optimum over the candidate caps
    exhaustive: bool
    nodes: int
    seconds: float
    incumbent_from: str


class _Node:
    __slots__ = ("prefix", "used", "el", "alive", "g")

    def __init__(self, prefix, used, el, alive, g):
        self.prefix, self.used, self.el, self.alive, self.g = prefix, used, el, alive, g


def _ub(inst, m, rest, el, alive):
    """Oracle of the remaining tools on the alive tasks: per task the best positive score whose answer still fits
    in the budget. el/alive are [n] or [K, n], el in ticks."""
    best = np.zeros(el.shape)
    for b in rest:
        best = np.maximum(best, np.where(inst.Et[m][b] + el <= inst.Bt, inst.P[m][b], 0.0))
    return (best * alive).sum(-1)


def _children(inst, node, i, o, nowrong):
    """All caps of tool i with option o appended to node: (caps, gain[M,K], bound[M,K], feasible[K]).
    Event sweep over the caps: per alive task, the oracle of the remaining tools is a step function of the time
    the new tool takes from it, min(e, c); it changes where a remaining tool's answer stops fitting in the budget
    and, once c >= e, becomes a constant (the new tool decides or has ended)."""
    Cv, CvT = inst.caps[i], inst.capsT[i]; K = len(Cv)
    rest = [b for b in inst.usable if b not in node.used and b != i]
    gains = np.zeros((inst.M, K)); ubs = np.zeros((inst.M, K)); feas = np.ones(K, bool)
    Bt = inst.Bt
    for m in range(inst.M):
        al = np.where(node.alive[m])[0]
        if not len(al):
            continue
        e = inst.Et[m][i][al]; el = node.el[m][al] + inst.stt[m][i]; s = inst.S[i][al]
        ans = inst.acc[(m, i, o)][al] & (el + e <= Bt)
        ie = np.searchsorted(CvT, e, "left")                # first cap index with c >= e (K: never)
        sw = ie < K
        gains[m] = np.cumsum(np.bincount(ie[ans & sw], weights=s[ans & sw], minlength=K + 1))[:K]
        if nowrong:
            w = ans & sw & ~inst.OK[i][al]
            if w.any():
                feas &= np.arange(K) < ie[w].min()
        ev = np.zeros(K + 1)
        if rest:
            Pm = np.stack([inst.P[m][b][al] for b in rest]); Em = np.stack([inst.Et[m][b][al] for b in rest])
            th = Bt - el[None, :] - Em - inst.ovt[m][i]      # remaining tool b still fits iff c + overrun <= th
            order = np.argsort(th, axis=0)
            th = np.take_along_axis(th, order, 0); Ps = np.take_along_axis(Pm, order, 0)
            sm = np.maximum.accumulate(Ps[::-1], axis=0)[::-1]           # suffix max: h(c) for th_j >= c
            sm_next = np.vstack([sm[1:], np.zeros((1, len(al)))])
            q = np.searchsorted(CvT, th.ravel(), "right").reshape(th.shape)  # first cap with c > th
            h0 = sm[0]                                         # h below every threshold
            valid = (q < ie[None, :]) & (q < K)                # drops before the switch
            ev += np.bincount(q[valid], weights=(sm_next - sm)[valid], minlength=K + 1)
            # value of h at the switch index
            hsw = h0 + np.where(valid, sm_next - sm, 0.0).sum(0)
        else:
            h0 = np.zeros(len(al)); hsw = h0
            th = None
        # after the switch: 0 if the tool decides, else h(el + e), the time it took being e
        if rest:
            after = np.where(Em + (el + e)[None, :] <= Bt, Pm, 0.0).max(0)
        else:
            after = np.zeros(len(al))
        after = np.where(ans, 0.0, after)
        ev += np.bincount(ie[sw], weights=(after - hsw)[sw], minlength=K + 1)
        ubs[m] = h0.sum() + np.cumsum(ev)[:K]
    return Cv, gains, ubs, feas


def _children_dense(inst, node, i, o, nowrong):
    """Reference implementation of _children (caps x tasks matrices); used in the tests."""
    Cv, CvT = inst.caps[i], inst.capsT[i]; K = len(Cv)
    rest = [b for b in inst.usable if b not in node.used and b != i]
    gains = np.zeros((inst.M, K)); ubs = np.zeros((inst.M, K)); feas = np.ones(K, bool)
    for m in range(inst.M):
        e = inst.Et[m][i]; al = node.alive[m]; el = node.el[m] + np.where(al, inst.stt[m][i], 0.0)
        ans = al & inst.acc[(m, i, o)] & (el + e <= inst.Bt)
        dec = ans[None, :] & (e[None, :] <= CvT[:, None])
        gains[m] = (dec * inst.S[i][None, :]).sum(1)
        if nowrong:
            feas &= ~(dec & ~inst.OK[i][None, :]).any(1)
        took = np.where(e[None, :] > CvT[:, None], CvT[:, None] + inst.ovt[m][i], e[None, :])
        el2 = el[None, :] + np.where(al[None, :] & ~dec, took, 0.0)
        al2 = al[None, :] & ~dec & (el2 < inst.Bt)
        ubs[m] = _ub(inst, m, rest, el2, al2)
    return Cv, gains, ubs, feas


def _child_state(inst, node, i, o, c):
    """node (el in ticks) followed by tool i, option o, cap c (seconds)."""
    els, als, g = [], [], []
    ct = tick(c)
    for m in range(inst.M):
        e = inst.Et[m][i]; al = node.alive[m]; el = node.el[m] + np.where(al, inst.stt[m][i], 0.0)
        dec = al & inst.acc[(m, i, o)] & (e <= ct) & (el + e <= inst.Bt)
        el2 = el + np.where(al & ~dec, np.where(e > ct, ct + inst.ovt[m][i], e), 0.0)
        els.append(el2); als.append(al & ~dec & (el2 < inst.Bt)); g.append(node.g[m] + float(inst.S[i][dec].sum()))
    return _Node(node.prefix + ((i, o, float(c)),), node.used | {i}, els, als, np.array(g))


def to_sched(inst, prefix):
    return [(inst.tools[i], c, inst.optl[i][o]) for i, o, c in prefix]


def solve(inst: Instance, seeds=(), time_limit=600.0, nowrong=False, ref=None, max_changes=None, eps=1e-6,
          log=None, max_nodes=None):
    """Branch and bound over sequences (tool, option, cap from inst.caps). seeds: schedules whose (expressible)
    caps are in the candidate sets, used as incumbents. Returns Result; bound is exact when exhaustive."""
    t0 = time.time()
    n = inst.n
    root = _Node((), frozenset(), [np.full(n, inst.el0t[m]) for m in range(inst.M)], [np.ones(n, bool) for _ in range(inst.M)],
                 np.zeros(inst.M))
    best_v, best_p, src = 0.0, (), "empty"
    if max_changes is not None and len(ref) > max_changes:
        best_v = -np.inf                       # the empty schedule is too far from ref
    for name, s in seeds:
        try:
            pre = tuple((inst.tools.index(t), inst.option_index(inst.tools.index(t), a), float(c)) for t, c, a in s)
        except ValueError:
            continue
        if any(c not in set(inst.caps[i]) for i, _, c in pre):
            continue
        v = value(inst, s)
        okc = max_changes is None or changes(ref, s) <= max_changes
        okw = not nowrong or wrong_count(inst, s) == 0
        if okc and okw and v > best_v + eps:
            best_v, best_p, src = v, pre, name
    root_ub = min(_ub(inst, m, inst.usable, root.el[m], root.alive[m]) for m in range(inst.M))
    stack = [(root_ub, root)]
    seen = {}
    refidx = _ref_indices(inst, ref, max_changes)
    nodes = 0
    open_bound = -np.inf
    while stack:
        bd, node = stack.pop()
        if bd <= best_v + eps:
            continue
        if time.time() - t0 > time_limit or (max_nodes and nodes >= max_nodes):
            open_bound = max(open_bound, bd, *(b for b, _ in stack))
            break
        nodes += 1
        if log and nodes % 20000 == 0:
            log(f"  nodes {nodes} incumbent {best_v:.1f} stack {len(stack)} {time.time() - t0:.0f}s")
        kids = []
        for i in inst.usable:
            if i in node.used:
                continue
            for o in range(len(inst.optl[i])):
                Cv, gains, ubs, feas = _children(inst, node, i, o, nowrong)
                vals = (node.g[:, None] + gains).min(0)
                bnds = (node.g[:, None] + gains + ubs).min(0)
                for j in np.where(feas & (bnds > best_v + eps))[0]:
                    kids.append((float(bnds[j]), float(vals[j]), i, o, float(Cv[j])))
                # leaves: the best feasible child value updates the incumbent
                for j in np.argsort(-vals):
                    if not feas[j] or vals[j] <= best_v + eps:
                        break
                    pre = node.prefix + ((i, o, float(Cv[j])),)
                    if max_changes is not None and changes(ref, to_sched(inst, pre)) > max_changes:
                        continue
                    best_v, best_p, src = float(vals[j]), pre, "search"
                    break
        kids.sort()
        for bnd, _, i, o, c in kids:
            if bnd <= best_v + eps:
                continue
            ch = _child_state(inst, node, i, o, c)
            if max_changes is not None and _changes_lb(ref, to_sched(inst, ch.prefix)) > max_changes:
                continue
            key = _tt_key(ch.prefix, refidx)
            prev = seen.setdefault(key, [])
            if any((p >= ch.g - eps).all() for p in prev):
                continue                       # the same state was reached with at least this score
            prev[:] = [p for p in prev if not (ch.g >= p - eps).all()] + [ch.g]
            stack.append((bnd, ch))
        # keep the stack popping the best-bounded child first (kids pushed in ascending order)
    exhaustive = open_bound == -np.inf
    if exhaustive:
        open_bound = best_v
    return Result(to_sched(inst, best_p), best_v, max(best_v, open_bound), exhaustive, nodes,
                  time.time() - t0, src)
