"""The theorems of lean/FirstVerdict checked on the Python code: by brute force on random small instances, with an
evaluator of its own, and on the counterexamples of the Lean files. The comment above each group of tests names the
theorem. The last test compares core.evaluate with the Lean definition (only with LEAN_DIFF=1, see PROOFS.md).
Run: python -m pytest -q -p no:cacheprovider optimizer/tests/test_lemmas.py"""
import itertools
import json
import os
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True
import core  # noqa: E402
import fastcore  # noqa: E402

T, F, N = 1, 2, 0
ROOT = Path(__file__).resolve().parents[2]   # the repository


# ------------------------------------------------------------------ instances and an independent evaluator
def rand_inst(rng, k, n, M=2, B=30.0, min_cap=1.0, wrong=0.25, zero=0.3, slow=True, trust="S"):
    """k tools, n tasks, M models. Rows: wrong answers (-16/-32), correct unconfirmed (0), confirmed (+1/+2),
    no row (inf), guarded (time 0). slow: model m is model 0 slowed down (a slowest model exists); else
    the models' times are drawn independently."""
    exp = rng.choice([T, F], n)
    ans = np.where(rng.random((k, n)) < 0.7, exp[None, :], N)
    bad = (ans != N) & (rng.random((k, n)) < wrong)
    ans = np.where(bad, 3 - exp[None, :], ans)
    ok = ans == exp[None, :]
    S = np.where(ok, np.where(rng.random((k, n)) < zero, 0.0, np.where(exp[None, :] == T, 2.0, 1.0)), 0.0)
    S = np.where(bad, np.where(ans == T, -32.0, -16.0), S)
    base = rng.integers(1, int(B), (k, n)).astype(float)
    base[rng.random((k, n)) < 0.1] = np.inf
    base[rng.random((k, n)) < 0.05] = 0.0
    ans = np.where(base == 0, N, ans)
    A, E = [], []
    for m in range(M):
        A.append(ans.astype(np.int8))
        if slow:
            E.append(np.where(np.isfinite(base) & (base > 0), np.ceil(base * (1 + 0.3 * m)), base))
        else:
            E.append(np.where(np.isfinite(base) & (base > 0), rng.integers(1, int(B) + 5, (k, n)).astype(float), base))
    tools = [f"t{i}" for i in range(k)]
    opts = {}
    for i, t in enumerate(tools):
        has = {v for v in (T, F) if (ans[i] == v).any()}
        if not has:
            opts[t] = []
        elif trust == "S":
            opts[t] = [frozenset(has)]
        else:
            opts[t] = [frozenset([v]) for v in sorted(has)] + ([frozenset(has)] if len(has) == 2 else [])
    return core.Instance(tools, A, E, S, ok | (ans == N), opts, B=B, min_cap=min_cap)


def run_task(B, steps):
    """The Lean runS on one task: steps [(ok, cost, score)] -> (state, el or score)."""
    el = 0.0
    for okk, cost, sc in steps:
        if not el < B:
            return "out", 0.0
        if okk and el + cost <= B:
            return "dec", sc
        el += cost
    return ("run", el) if el < B else ("out", 0.0)


def task_steps(inst, m, sched, j):
    out = []
    for t, cap, acc in sched:
        i = inst.tools.index(t)
        e = inst.E[m][i][j]
        out.append((bool(inst.A[m][i][j] in acc) and e <= cap, min(e, cap), float(inst.S[i][j])))
    return out


def ev(inst, sched, m):
    tot = 0.0
    for j in range(inst.n):
        st, x = run_task(inst.B, task_steps(inst, m, sched, j))
        tot += x if st == "dec" else 0.0
    return tot


def rv(inst, sched):
    return min(ev(inst, sched, m) for m in range(inst.M))


def scheds(inst, tools=None, caps=None):
    """All schedules over the tool indices `tools` (default: usable) with caps (default: candidates)."""
    tools = inst.usable if tools is None else tools
    caps = caps or inst.caps
    for r in range(len(tools) + 1):
        for perm in itertools.permutations(tools, r):
            for ch in itertools.product(*[[(float(c), a) for c in caps[i] for a in inst.optl[i]] for i in perm]):
                yield [(inst.tools[i], c, a) for i, (c, a) in zip(perm, ch)]


def rand_sched(rng, inst, caps=None):
    caps = caps or inst.caps
    k = int(rng.integers(0, len(inst.usable) + 1))
    tl = [int(x) for x in rng.permutation(inst.usable)[:k]]
    return [(inst.tools[i], float(rng.choice(caps[i])), inst.optl[i][int(rng.integers(len(inst.optl[i])))])
            for i in tl]


def few_caps(rng, inst, tools, n=3):
    return {b: sorted(set(rng.choice(inst.caps[b], min(n, len(inst.caps[b])), replace=False).tolist()) | {inst.B})
            for b in tools}


def opt(inst, tools=None, caps=None):
    return max(rv(inst, s) for s in scheds(inst, tools, caps))


def int_caps(inst):
    return {i: [float(c) for c in range(int(inst.min_cap), int(inst.B) - 1)] + [inst.B] for i in inst.usable}


# ------------------------------------------------------------------ pyValue_eq: the transcription is the code's
@pytest.mark.parametrize("seed", range(10))
def test_independent_evaluator_equals_core_evaluate(seed):
    rng = np.random.default_rng(seed)
    inst = rand_inst(rng, 4, 12, M=3)
    for s in (rand_sched(rng, inst) for _ in range(300)):
        for m in range(inst.M):
            assert ev(inst, s, m) == core.evaluate(inst, s, m)


# ------------------------------------------------------------------ order independence (runS_run_perm, value_snoc)
@pytest.mark.parametrize("seed", range(15))
def test_order_independence_of_state_and_gain(seed):
    rng = np.random.default_rng(100 + seed)
    inst = rand_inst(rng, 5, 15, M=2)
    all_s = [s for s in (rand_sched(rng, inst) for _ in range(200)) if len(s) >= 2]
    for s in all_s[:30]:
        q = list(s[:-1]); rng.shuffle(q)
        for m in range(inst.M):
            for j in range(inst.n):
                a = run_task(inst.B, task_steps(inst, m, s[:-1], j))
                b = run_task(inst.B, task_steps(inst, m, q, j))
                assert (a[0] == "run") == (b[0] == "run") and (a[0] != "run" or a[1] == b[1])
            # the gain of the last step depends on the set before it
            assert np.isclose(core.evaluate(inst, s, m) - core.evaluate(inst, s[:-1], m),
                              core.evaluate(inst, q + [s[-1]], m) - core.evaluate(inst, q, m))


def test_value_depends_on_order():                    # value_order_dependent
    A = [np.array([[F], [F]], np.int8)]; E = [np.array([[1.0], [1.0]])]
    inst = core.Instance(["a", "z"], A, E, np.array([[1.0], [2.0]]), np.ones((2, 1), bool),
                         {"a": [frozenset([F])], "z": [frozenset([F])]})
    a = frozenset([F])
    assert core.value(inst, [("a", 870.0, a), ("z", 870.0, a)]) == 1
    assert core.value(inst, [("z", 870.0, a), ("a", 870.0, a)]) == 2


# ------------------------------------------------------------------ tt_cut on the code's node states
@pytest.mark.parametrize("seed", range(10))
def test_transposition_cut(seed):
    rng = np.random.default_rng(200 + seed)
    inst = rand_inst(rng, 5, 12, M=3)
    for _ in range(10):
        k = int(rng.integers(2, 4))
        tl = [int(x) for x in rng.choice(inst.usable, min(k, len(inst.usable)), replace=False)]
        pre = [(inst.tools[i], float(rng.choice(inst.caps[i])), inst.optl[i][0]) for i in tl]
        per = list(pre); rng.shuffle(per)
        n1 = n2 = core._Node((), frozenset(), [np.zeros(inst.n)] * inst.M, [np.ones(inst.n, bool)] * inst.M,
                             np.zeros(inst.M))
        for t, c, a in pre:
            i = inst.tools.index(t); n1 = core._child_state(inst, n1, i, inst.option_index(i, a), c)
        for t, c, a in per:
            i = inst.tools.index(t); n2 = core._child_state(inst, n2, i, inst.option_index(i, a), c)
        assert frozenset(n1.prefix) == frozenset(n2.prefix)
        for m in range(inst.M):
            assert (n1.alive[m] == n2.alive[m]).all() and (n1.el[m][n1.alive[m]] == n2.el[m][n2.alive[m]]).all()
        rest = [i for i in inst.usable if i not in tl]
        for tau in (rand_sched(rng, inst) for _ in range(100)):
            tau = [x for x in tau if inst.tools.index(x[0]) in rest]
            for m in range(inst.M):
                assert np.isclose(ev(inst, pre + tau, m) - ev(inst, pre, m), ev(inst, per + tau, m) - ev(inst, per, m))


# ------------------------------------------------------------------ bound_admissible(_robust) on core and fastcore
def _random_node(rng, inst, depth):
    node = core._Node((), frozenset(), [np.zeros(inst.n)] * inst.M, [np.ones(inst.n, bool)] * inst.M, np.zeros(inst.M))
    for _ in range(depth):
        free = [b for b in inst.usable if b not in node.used]
        if not free:
            break
        i = int(rng.choice(free)); o = int(rng.integers(len(inst.optl[i])))
        node = core._child_state(inst, node, i, o, float(rng.choice(inst.caps[i])))
    return node


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(12))
def test_node_bound_is_admissible_core_and_fast(seed):
    rng = np.random.default_rng(300 + seed)
    inst = rand_inst(rng, 4, 8, M=2, trust="P" if seed % 2 else "S")
    pre = fastcore._pre(inst)
    for _ in range(4):
        node = _random_node(rng, inst, int(rng.integers(0, 2)))
        prefix = core.to_sched(inst, node.prefix)
        rem = [b for b in inst.usable if b not in node.used]
        fnode = fastcore._FNode(node.prefix, node.used, np.arange(inst.n), np.stack(node.el), np.stack(node.alive),
                                node.g.copy())
        row = fastcore._expand(inst, pre, [fnode], rem, False, False, -np.inf, raw=True)[0]
        for i, o, fg, fu, _ in row:
            Cv, gains, ubs, _ = core._children(inst, node, i, o, False)
            rest = [b for b in rem if b != i]
            extra = {b: sorted(set(few_caps(rng, inst, [b])[b]) | {float(x) for x in rng.integers(1, int(inst.B), 2)})
                     for b in rest}
            taus = list(scheds(inst, rest, extra))
            taus = [taus[int(x)] for x in rng.integers(0, len(taus), 60)]
            for j, c in enumerate(Cv):
                s = prefix + [(inst.tools[i], float(c), inst.optl[i][o])]
                for m in range(inst.M):
                    assert np.isclose(core.evaluate(inst, s, m), node.g[m] + gains[m, j])
                    assert np.isclose(fg[m, j], gains[m, j])
                bc = node.g + gains[:, j] + ubs[:, j]
                bf = node.g + fg[:, j] + fu[:, j]
                for tau in taus:
                    vals = [ev(inst, s + tau, m) for m in range(inst.M)]
                    assert all(v <= b + 1e-9 for v, b in zip(vals, bc))
                    assert all(v <= b + 1e-9 for v, b in zip(vals, bf))
                    assert min(vals) <= min(bc) + 1e-9 and min(vals) <= min(bf) + 1e-9


# ------------------------------------------------------------------ cap_theorem, cap_counterexample, candCap_cover
@pytest.mark.slow
@pytest.mark.parametrize("seed", range(8))
def test_cap_theorem_with_burn_bound(seed):
    rng = np.random.default_rng(400 + seed)
    inst = rand_inst(rng, 3, 6, M=2, B=18.0, wrong=0.3 if seed % 2 else 0.0)
    o_all, o_cand = opt(inst, caps=int_caps(inst)), opt(inst)
    assert o_cand <= o_all + 1e-9
    assert o_all <= o_cand + core.burn_bound(inst) + 1e-9
    r = core.solve(inst)
    assert np.isclose(r.value, o_cand) and np.isclose(fastcore.solve(inst).value, o_cand)


def _cap_counterexample():
    """Examples.capM: tools x (=z), y (=a); four tasks; both accept only false."""
    inf = np.inf
    A = np.array([[N, T, F, F], [F, F, N, N]], np.int8)
    E = np.array([[inf, 5, 20, 800], [100, 100, inf, inf]], float)
    S = np.array([[0, 1, 1, -16], [-16, 2, 0, 0]], float)
    OK = np.array([[True, False, True, False], [False, True, True, True]])
    ff = frozenset([F])
    return core.Instance(["x", "y"], [A], [E], S, OK, {"x": [ff], "y": [ff]}), ff


def test_cap_counterexample_transcribed():
    inst, ff = _cap_counterexample()
    assert [list(inst.caps[i]) for i in (0, 1)] == [[20.0, 800.0, 870.0], [100.0, 870.0]]
    assert core.value(inst, [("x", 780.0, ff), ("y", 870.0, ff)]) == 3
    assert core.solve(inst).value == 1 == opt(inst)
    assert core.burn_bound(inst) == 32


def test_candidate_cap_covers_its_answer():
    """candCap_cover: times are integer ticks (core.TICKS per second) and the candidate cap is the exact ceiling of
    the tick time; rounding with a tolerance, ceil(e - 1e-9), would break it (candCapPy_not_cover)."""
    for e in (100.0000000005, 100.00000001, 100.0, 99.99999999, 14.2, 868.00000001, 869.5):
        assert core.tick(core.caps_expressible(e)) >= core.tick(e)
        assert core.caps_expressible(e) in (15.0, core.B) or core.tick(core.caps_expressible(e) - 1) < core.tick(e)
    assert core.caps_expressible(100.00000001) == 101.0           # one tick above 100 s


def test_candidate_caps_float_edge_burn_bound():
    """Tool a: +1 at 100.0000000005 on task 0; tool b: 0 at 1 s on task 0 (same verdict), +1 at 769 on task 1. With
    the expressible cap 101 for a, (a, b) scores 2; over the candidate caps the optimum is 1; burn_bound is 0."""
    inf = np.inf
    A = np.array([[F, N], [F, F]], np.int8)
    E = np.array([[100.0000000005, inf], [1.0, 769.0]])
    S = np.array([[1.0, 0.0], [0.0, 1.0]])
    ff = frozenset([F])
    inst = core.Instance(["a", "b"], [A], [E], S, np.ones((2, 2), bool), {"a": [ff], "b": [ff]})
    assert core.value(inst, [("a", 101.0, ff), ("b", 870.0, ff)]) == 2
    assert core.burn_bound(inst) == 0
    assert core.solve(inst).value + core.burn_bound(inst) >= 2


# ------------------------------------------------------------------ cap_dominance against keep in fastcore._expand
@pytest.mark.parametrize("seed", range(12))
def test_fastcore_cap_dominance(seed):
    rng = np.random.default_rng(500 + seed)
    inst = rand_inst(rng, 3, 10, M=2, wrong=0.3)
    pre = fastcore._pre(inst)
    for _ in range(4):
        node = _random_node(rng, inst, int(rng.integers(0, 2)))
        prefix = core.to_sched(inst, node.prefix)
        rem = [b for b in inst.usable if b not in node.used]
        fnode = fastcore._FNode(node.prefix, node.used, np.arange(inst.n), np.stack(node.el), np.stack(node.alive),
                                node.g.copy())
        row = fastcore._expand(inst, pre, [fnode], rem, False, True, -np.inf)[0]
        for i, o, _, _, _, keep in row:
            if keep is None:
                continue
            Cv = inst.caps[i]
            taus = list(scheds(inst, [b for b in rem if b != i]))
            a = inst.optl[i][o]
            for j in np.flatnonzero(~keep):
                assert any(all(ev(inst, prefix + [(inst.tools[i], float(Cv[j2]), a)] + t, m) >=
                               ev(inst, prefix + [(inst.tools[i], float(Cv[j]), a)] + t, m) - 1e-9
                               for t in taus for m in range(inst.M)) for j2 in np.flatnonzero(keep[:j]))


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(8))
def test_fastcore_equals_brute_force(seed):
    rng = np.random.default_rng(600 + seed)
    inst = rand_inst(rng, 3, 10, M=1 + seed % 3, wrong=0.3, trust="P" if seed % 2 else "S")
    assert np.isclose(fastcore.solve(inst).value, opt(inst))


# ------------------------------------------------------------------ outer search: Valid.mono, oracle, restriction
def _problem(inst, name="p"):
    import portfolio
    d = portfolio.PropData(list(inst.tools), inst.A, inst.E, inst.S, inst.OK, dict(inst.opts), 1.0)
    return portfolio.Problem({name: d}, [str(m) for m in range(inst.M)], None, {}, inst.min_cap)


def _ev(inst):
    import portfolio
    return portfolio.Evaluator(problem=_problem(inst), engine="core", jobs=1, time_limit=600.0)


@pytest.mark.parametrize("seed", range(8))
def test_monotone_oracle_and_restriction_on_portfolio(seed):
    rng = np.random.default_rng(700 + seed)
    inst = rand_inst(rng, 3, 8, M=2, B=30.0)
    inst.E = [np.where(np.isfinite(e) & (e > 0), e * 29, e) for e in inst.E]      # spread over the real budget
    inst = core.Instance(inst.tools, inst.A, inst.E, inst.S, inst.OK, inst.opts)
    e = _ev(inst)
    V = {}
    for r in range(len(inst.tools) + 1):
        for S in itertools.combinations(inst.tools, r):
            res = e.value("p", list(S))
            idx = [inst.tools.index(t) for t in S if inst.opts.get(t)]
            assert np.isclose(res["value"], opt(inst, idx))                      # restrict is exact
            V[S] = res["value"]
            orc = e.oracle_rows("p")[[inst.tools.index(t) for t in S]].max(0).sum() if S else 0.0
            assert V[S] <= orc + 1e-9                                              # oracle_bound_robust
    for S, v in V.items():                                                         # Valid.mono
        for t in inst.tools:
            if t not in S:
                assert v <= V[tuple(sorted(S + (t,), key=inst.tools.index))] + 1e-9


def test_oracle_needs_a_slowest_model():
    """oracle_all_needs_slowest: two models with swapped times; the robust value 1 exceeds the all-models oracle 0.
    portfolio.py refuses such an instance (no slowest model); the counterexample is shown on the bound itself."""
    import portfolio
    ff = frozenset([F])
    A = np.array([[F, F]], np.int8)
    inst = core.Instance(["a"], [A, A], [np.array([[1.0, 1000.0]]), np.array([[1000.0, 1.0]])],
                         np.array([[1.0, 1.0]]), np.ones((1, 2), bool), {"a": [ff]})
    assert core.value(inst, [("a", 870.0, ff)]) == 1
    # the all-models oracle (an answer counts only if it fits in every model): 0 on both tasks
    fits = np.all([np.isin(a[0], [F]) & (core.ticks(e[0]) <= core.tick(core.B)) for a, e in zip(inst.A, inst.E)], axis=0)
    assert np.where(fits & (inst.S[0] > 0), inst.S[0], 0.0).sum() == 0
    with pytest.raises(ValueError, match="no slowest model"):
        _ev(inst)


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(10))
def test_true_restriction_lemma(seed):
    """value_remove_tool: t without a positive accepted answer, no other member with a negative accepted-capable
    answer within B: removing t does not lower the optimum (over all integer caps)."""
    rng = np.random.default_rng(800 + seed)
    inst = rand_inst(rng, 3, 6, M=2, B=18.0, wrong=0.0)
    t = int(rng.integers(3))
    S = inst.S.copy(); S[t] = np.minimum(S[t], 0.0)
    S[t][rng.random(inst.n) < 0.3] = -16.0                                        # t itself may be wrong
    inst = core.Instance(inst.tools, inst.A, inst.E, S, inst.OK, inst.opts, B=inst.B, min_cap=inst.min_cap)
    caps = int_caps(inst)
    others = [i for i in inst.usable if i != t]
    assert opt(inst, others, caps) >= opt(inst, None, caps) - 1e-9


def test_buggy_restriction_counterexample():
    """buggy_restriction: z has no positive accepted answer, yet {a, z} is worth 1 and {a} at most 0."""
    ff = frozenset([F])
    A = np.array([[F, F], [N, F]], np.int8)
    E = np.array([[10.0, 1.0], [1000.0, 1.0]])
    S = np.array([[1.0, -16.0], [0.0, 0.0]])
    OK = np.array([[True, False], [True, True]])
    inst = core.Instance(["a", "z"], [A], [E], S, OK, {"a": [ff], "z": [ff]})
    assert core.value(inst, [("z", 1.0, ff), ("a", 10.0, ff)]) == 1
    buggy = [t for i, t in enumerate(inst.tools) if ((A[i] == F) & (S[i] > 0) & (E[i] <= 870)).any()]
    assert buggy == ["a"]
    allc = {i: [float(c) for c in range(0, 871)] for i in (0, 1)}
    assert opt(inst, [0], allc) == 0 and opt(inst, [0, 1], allc) == 1
    e = _ev(inst)
    assert e.restrict("p", ["a", "z"]) == ("a", "z")                               # restrict keeps z
    assert e.value("p", ["a", "z"])["value"] == 1


# ------------------------------------------------------------------ differential: core.evaluate against the Lean value
def _q(x):
    if not np.isfinite(x):
        return "(1000000 : ℚ)"
    f = Fraction(float(x))
    return f"(({f.numerator} : ℚ) / {f.denominator})"


def _qt(t):
    if not np.isfinite(t):
        return "(1000000 : ℚ)"
    return f"(({int(t)} : ℚ) / {core.TICKS})"


def _lean_instance(name, inst, m, sched):
    V = {N: ".none", T: ".tt", F: ".ff"}
    # times as the code uses them: integer ticks (core.TICKS per second), exported as exact rationals
    rows = "[" + ", ".join("[" + ", ".join(f"⟨{V[int(inst.A[m][i][j])]}, {_qt(inst.Et[m][i][j])}, {_q(inst.S[i][j])}⟩"
                                           for j in range(inst.n)) + "]" for i in range(inst.k)) + "]"
    st = "[" + ", ".join(f"⟨{inst.tools.index(t)}, {_qt(core.tick(c))}, ⟨{str(T in a).lower()}, {str(F in a).lower()}⟩⟩"
                         for t, c, a in sched) + "]"
    return (f"def r{name} : List (List Row) := {rows}\n"
            f"#eval value {_qt(inst.Bt)} (List.range {inst.n}) (fun t k => (r{name}.getD t []).getD k ⟨.none, 0, 0⟩) {st}\n")


def _edge_instance(rng):
    """Two tools give an unaccepted verdict (false) and use up a and b; the third answers true at 870 - a - b in
    decimal arithmetic: whether it fits the budget is decided by rounding (floats against exact rationals)."""
    k, n = 3, 4
    A = np.array([[F] * n, [F] * n, [T] * n], np.int8)
    E = np.zeros((k, n))
    for j in range(n):
        a, b = rng.integers(1, 800) + rng.integers(1, 10) / 10, rng.integers(1, 60) + rng.integers(1, 10) / 10
        E[:, j] = [a, b, round(870 - a - b, 1)]
    S = np.array([[0.0] * n, [0.0] * n, [1.0] * n])
    opts = {f"t{i}": [frozenset([T])] for i in range(k)}
    return core.Instance([f"t{i}" for i in range(k)], [A], [E], S, np.ones((k, n), bool), opts)


@pytest.mark.skipif(os.environ.get("LEAN_DIFF") != "1", reason="needs Lean; set LEAN_DIFF=1")
def test_differential_against_lean():
    rng = np.random.default_rng(900)
    out = Path(os.environ.get("LEAN_DIFF_OUT") or "lean-diff").resolve()
    out.mkdir(parents=True, exist_ok=True)
    cases, src = [], ["import FirstVerdict\nopen FirstVerdict\n"]
    for c in range(300):
        if c % 3 == 2:
            inst = _edge_instance(rng); m = 0
            s = [(t, 870.0, inst.optl[i][0]) for i, t in enumerate(inst.tools)]
        else:
            inst = rand_inst(rng, 4, 8, M=2, B=870.0)
            inst = core.Instance(inst.tools, inst.A, [np.where(np.isfinite(e) & (e > 0), 1 + 1.3 * e * 27.3, e)
                                                      for e in inst.E], inst.S, inst.OK, inst.opts)
            m = int(rng.integers(inst.M))
            s = rand_sched(rng, inst)
        cases.append((inst, m, s))
        src.append(_lean_instance(c, inst, m, s))
    f = out / "Diff.lean"
    f.write_text("\n".join(src))
    r = subprocess.run(["lake", "env", "lean", str(f)], cwd=ROOT / "lean", capture_output=True, text=True,
                       timeout=1200)
    vals = [Fraction(x.strip()) for x in r.stdout.split("\n") if x.strip()]
    assert len(vals) == len(cases), r.stdout[-2000:] + r.stderr[-2000:]
    diff = [(c, float(v), core.evaluate(inst, s, m)) for c, ((inst, m, s), v) in enumerate(zip(cases, vals))
            if float(v) != core.evaluate(inst, s, m)]
    (out / "diff-result.json").write_text(json.dumps(dict(cases=len(cases), disagreements=diff)))
    # with integer ticks the evaluator equals the exact model, also where a sum of times equals the budget
    assert not diff, diff
