"""Offline tests on synthetic tables: the branch and bound equals brute force over all orders, caps and accepted
sets; caps between answer times can gain only what the stated bound allows.
Run: python -m pytest -q -p no:cacheprovider optimizer/tests"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core  # noqa: E402

T, F, N = 1, 2, 0


def random_instance(rng, k, n, M=1, trust="S", B=60.0, min_cap=1.0, wrong=0.1):
    tools = [f"t{i}" for i in range(k)]
    exp = rng.choice([T, F], n)
    A, E = [], []
    ans = np.where(rng.random((k, n)) < 0.6, rng.choice([T, F], (k, n)), N)
    ok = (ans == exp[None, :]) | (rng.random((k, n)) > wrong)          # some wrong answers
    ans = np.where((ans != N) & ok, exp[None, :], ans)
    ans = np.where((ans != N) & ~ok, 3 - exp[None, :], ans)
    ok = ans == exp[None, :]
    conf = ok & (rng.random((k, n)) < 0.8)
    S = np.where(conf, np.where(exp[None, :] == T, 2.0, 1.0), 0.0)
    S = np.where((ans != N) & ~ok, np.where(ans == T, -32.0, -16.0), S)
    base = rng.integers(1, int(B * 0.8), (k, n)).astype(float)
    base[rng.random((k, n)) < 0.1] = np.inf                           # no row: runs to the cap
    base[rng.random((k, n)) < 0.05] = 0.0                             # guarded: does not run
    ans = np.where(base == 0, N, ans)
    for m in range(M):
        A.append(ans.astype(np.int8))
        E.append(np.where(np.isfinite(base) & (base > 0), np.ceil(base * (1 + 0.3 * m)), base))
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


def brute(inst, caps=None, nowrong=False, ref=None, max_changes=None):
    best, arg = -np.inf, None
    idx = inst.usable
    for r in range(len(idx) + 1):
        for perm in itertools.permutations(idx, r):
            choices = [[(c, a) for c in (caps or inst.caps)[i] for a in inst.optl[i]] for i in perm]
            for ch in itertools.product(*choices):
                s = [(inst.tools[i], float(c), a) for i, (c, a) in zip(perm, ch)]
                if nowrong and core.wrong_count(inst, s):
                    continue
                if max_changes is not None and core.changes(ref, s) > max_changes:
                    continue
                v = core.value(inst, s)
                if v > best + 1e-9:
                    best, arg = v, s
    return best, arg


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(8))
def test_exact_equals_brute_force_trust_S_4_tools(seed):
    rng = np.random.default_rng(seed)
    inst = random_instance(rng, 4, 7, M=1 + seed % 2)
    r = core.solve(inst)
    b, _ = brute(inst)
    assert r.exhaustive and np.isclose(r.value, b) and np.isclose(core.value(inst, r.sched), r.value)


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(8))
def test_exact_equals_brute_force_trust_P_3_tools(seed):
    rng = np.random.default_rng(100 + seed)
    inst = random_instance(rng, 3, 7, M=1 + seed % 3, trust="P")
    r = core.solve(inst)
    assert r.exhaustive and np.isclose(r.value, brute(inst)[0])


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(8))
def test_never_wrong_and_change_limit(seed):
    rng = np.random.default_rng(200 + seed)
    inst = random_instance(rng, 3, 10, M=1 + seed % 2, wrong=0.25)
    r = core.solve(inst, nowrong=True)
    assert r.exhaustive and np.isclose(r.value, brute(inst, nowrong=True)[0]) and core.wrong_count(inst, r.sched) == 0
    _, ref = brute(inst)
    ref = ref[::-1][:2]
    for kmax in (0, 1, 2):
        r = core.solve(inst, ref=ref, max_changes=kmax)
        b, _ = brute(inst, ref=ref, max_changes=kmax)
        assert np.isclose(r.value, b) and core.changes(ref, r.sched) <= kmax


@pytest.mark.parametrize("order", [("A", "B", "C"), ("B", "A", "C")])
def test_tt_key_under_change_limit(order):
    """A, B, C each decide one task (at 5, 5, 20 s; 2 points); ref [A, B, C with cap 10], one change allowed. The
    optimum (6) is A, B, C with cap 20 (one cap change); B, A, ... costs a move, so only C at cap 10 (not a candidate)
    or no C follows it. A table keyed by the set alone cut A, B after B, A had been reached with the same score."""
    import fastcore as fc
    base = {"A": [5, 0, 0], "B": [0, 5, 0], "C": [0, 0, 20]}
    E = np.array([base[t] for t in order], float)
    inst = core.Instance(list(order), [np.where(E > 0, T, N).astype(np.int8)], [E], np.where(E > 0, 2.0, 0.0),
                         np.ones(E.shape, bool), {t: [frozenset([T])] for t in order}, B=60.0, min_cap=1.0)
    ref = [("A", 60.0, frozenset([T])), ("B", 60.0, frozenset([T])), ("C", 10.0, frozenset([T]))]
    assert brute(inst, ref=ref, max_changes=1)[0] == 6.0
    for r in (core.solve(inst, ref=ref, max_changes=1), fc.solve(inst, ref=ref, max_changes=1)):
        assert r.exhaustive and r.value == 6.0 and core.changes(ref, r.sched) <= 1


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(10))
def test_caps_between_answer_times_gain_at_most_the_wrong_answer_bound(seed):
    """All expressible integer caps (1..B-2 and uncapped) against the candidate caps."""
    rng = np.random.default_rng(300 + seed)
    inst = random_instance(rng, 3, 8, B=24.0, wrong=0.2 if seed % 2 else 0.0)
    allc = {i: [float(c) for c in range(1, int(inst.B) - 1)] + [inst.B] for i in inst.usable}
    b_all, _ = brute(inst, caps=allc)
    r = core.solve(inst)
    assert r.value <= b_all + 1e-9
    assert b_all <= r.value + core.burn_bound(inst) + 1e-9
    if not core.burn_bound(inst):
        assert np.isclose(b_all, r.value)


def test_seed_is_a_lower_bound_and_time_limit_reports_open_bound():
    rng = np.random.default_rng(7)
    inst = random_instance(rng, 4, 30)
    full = core.solve(inst)
    r = core.solve(inst, max_nodes=1)
    assert r.value <= full.value + 1e-9 <= r.bound + 1e-9
    r2 = core.solve(inst, seeds=[("opt", full.sched)], max_nodes=1)
    assert np.isclose(r2.value, full.value) and r2.incumbent_from == "opt"


def test_changes_counts_local_search_moves():
    a, b = frozenset([T]), frozenset([T, F])
    ref = [("x", 15.0, b), ("y", 100.0, b), ("z", 870.0, a)]
    assert core.changes(ref, ref) == 0
    assert core.changes(ref, [("y", 100.0, b), ("x", 15.0, b), ("z", 870.0, a)]) == 1      # one move
    assert core.changes(ref, [("x", 20.0, a), ("y", 100.0, b)]) == 3                       # cap, verdicts, remove
    assert core.changes(ref, ref + [("w", 15.0, a)]) == 1                                  # insert


@pytest.mark.parametrize("seed", range(20))
def test_event_sweep_bound_equals_dense_matrices(seed):
    rng = np.random.default_rng(400 + seed)
    inst = random_instance(rng, 4, 40, M=2, trust="P", wrong=0.2)
    node = core._Node((), frozenset(), [np.zeros(inst.n)] * inst.M, [np.ones(inst.n, bool)] * inst.M, np.zeros(inst.M))
    for _ in range(2):                                  # a random prefix
        i = int(rng.choice([b for b in inst.usable if b not in node.used]))
        node = core._child_state(inst, node, i, 0, float(rng.choice(inst.caps[i])))
    for i in inst.usable:
        if i in node.used:
            continue
        for o in range(len(inst.optl[i])):
            a = core._children(inst, node, i, o, True); b = core._children_dense(inst, node, i, o, True)
            assert np.allclose(a[1], b[1]) and np.allclose(a[2], b[2]) and (a[3] == b[3]).all()


def _additive(inst, rng):
    """inst with random additive terms (run start, per-tool start cost, overrun at the cap), per model."""
    import dataclasses
    el0 = [float(rng.integers(0, 10)) for _ in range(inst.M)]
    st = [{t: float(rng.choice([0, 0, 3])) for t in inst.tools} for _ in range(inst.M)]
    ov = [{t: float(rng.choice([0, 1, 4])) for t in inst.tools} for _ in range(inst.M)]
    return dataclasses.replace(inst, el0=el0, start_cost=st, overrun=ov)


def _ref_eval(inst, s, m):
    """Per-task reference of the additive model, seconds."""
    tot = 0.0
    for j in range(inst.n):
        el = inst.el0[m]
        for t, cap, acc in s:
            if el >= inst.B:
                break
            i = inst.tools.index(t); e = inst.E[m][i][j]
            el += inst.start_cost[m][t]
            if inst.A[m][i][j] in acc and e <= cap and el + e <= inst.B:
                tot += inst.S[i][j]
                break
            el += cap + inst.overrun[m][t] if e > cap else e
    return tot


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(6))
def test_additive_terms(seed):
    """Additive model: evaluate equals a per-task reference, the sweep equals the dense children, and the
    branch and bound equals brute force."""
    rng = np.random.default_rng(100 + seed)
    inst = _additive(random_instance(rng, 3, 10, M=2, B=40.0), rng)
    assert inst.additive
    for _ in range(20):
        perm = rng.permutation(inst.usable)[:3]
        s = [(inst.tools[i], float(rng.choice(inst.caps[i])), inst.optl[i][0]) for i in perm]
        for m in range(inst.M):
            assert np.isclose(core.evaluate(inst, s, m), _ref_eval(inst, s, m))
    node = core._Node((), frozenset(), [np.full(inst.n, inst.el0t[m]) for m in range(inst.M)],
                      [np.ones(inst.n, bool)] * inst.M, np.zeros(inst.M))
    i0 = inst.usable[0]
    node = core._child_state(inst, node, i0, 0, float(inst.caps[i0][len(inst.caps[i0]) // 2]))
    for i in inst.usable:
        if i not in node.used:
            a = core._children(inst, node, i, 0, True); b = core._children_dense(inst, node, i, 0, True)
            assert np.allclose(a[1], b[1]) and np.allclose(a[2], b[2]) and (a[3] == b[3]).all()
    r = core.solve(inst)
    assert r.exhaustive and np.isclose(r.value, brute(inst)[0])
