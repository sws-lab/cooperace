"""fastcore against core: the same optimum, per-model values of a schedule of that optimum, certificate and valid
bounds, on synthetic instances (generators of test_core.py).
Run: python -m pytest -q -p no:cacheprovider
optimizer/tests/test_fastcore.py (about 8 minutes)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import fastcore as fc  # noqa: E402
from test_core import brute, random_instance  # noqa: E402


def per_model(inst, s):
    return [core.evaluate(inst, s, m) for m in range(inst.M)]


def same(inst, a, b, **kw):
    """a: core.Result, b: fastcore result of the same call."""
    assert a.exhaustive == b.exhaustive
    if a.exhaustive:
        assert np.isclose(a.value, b.value) and np.isclose(a.bound, b.bound)
    assert np.isclose(core.value(inst, b.sched), b.value)            # the schedule has the reported value
    assert b.value <= b.bound + 1e-9
    if kw.get("nowrong"):
        assert core.wrong_count(inst, b.sched) == 0
    if kw.get("max_changes") is not None:
        assert core.changes(kw["ref"], b.sched) <= kw["max_changes"]


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(40))
def test_equals_core_synthetic(seed):
    rng = np.random.default_rng(1000 + seed)
    trust = "P" if seed % 3 == 0 else "S"
    inst = random_instance(rng, 3 + seed % 4, 10 + seed % 25, M=1 + seed % 3, trust=trust, wrong=0.1 + 0.1 * (seed % 3))
    for nowrong in (False, True):
        a = core.solve(inst, nowrong=nowrong); b = fc.solve(inst, nowrong=nowrong)
        same(inst, a, b, nowrong=nowrong)
        c = fc.solve(inst, nowrong=nowrong, dominance=False)
        assert np.isclose(c.value, a.value) and c.exhaustive


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(10))
def test_equals_brute_force_and_change_limit(seed):
    rng = np.random.default_rng(2000 + seed)
    trust = "P" if seed % 2 else "S"
    inst = random_instance(rng, 3, 6 if trust == "P" else 7, M=1 + seed % 2, trust=trust, wrong=0.25)
    assert np.isclose(fc.solve(inst).value, brute(inst)[0])
    assert np.isclose(fc.solve(inst, nowrong=True).value, brute(inst, nowrong=True)[0])
    _, ref = brute(inst)
    ref = ref[::-1][:2]
    for kmax in (0, 1, 2):
        a = core.solve(inst, ref=ref, max_changes=kmax); b = fc.solve(inst, ref=ref, max_changes=kmax)
        same(inst, a, b, ref=ref, max_changes=kmax)


@pytest.mark.parametrize("seed", range(15))
def test_children_equal_core(seed):
    """gains and bounds of every child equal core._children after a random prefix (compacted node)."""
    rng = np.random.default_rng(3000 + seed)
    inst = random_instance(rng, 5, 60, M=1 + seed % 3, trust="P" if seed % 2 else "S", wrong=0.2)
    pre = fc._pre(inst)
    node = core._Node((), frozenset(), [np.zeros(inst.n)] * inst.M, [np.ones(inst.n, bool)] * inst.M, np.zeros(inst.M))
    fnode = fc._FNode((), frozenset(), pre.root_idx, np.zeros((inst.M, len(pre.root_idx))),
                      np.ones((inst.M, len(pre.root_idx)), bool), np.zeros(inst.M))
    for depth in range(3):
        rem = [i for i in inst.usable if i not in node.used]
        if not rem:
            break
        for nowrong in (False, True):
            for i, o, gains, ubs, feas in fc._expand(inst, pre, [fnode], rem, nowrong, True, 0.0, raw=True)[0]:
                _, g, u, f = core._children(inst, node, i, o, nowrong)
                assert np.allclose(gains, g) and np.allclose(ubs, u)
                if nowrong:
                    assert (feas == f).all()
        i = int(rng.choice(rem)); o = int(rng.integers(len(inst.optl[i]))); c = float(rng.choice(inst.caps[i]))
        node = core._child_state(inst, node, i, o, c)
        fnode = fc._child(inst, pre, fnode, i, o, c)
        assert np.allclose(fnode.g, node.g)


def test_time_limit_target_and_lower():
    rng = np.random.default_rng(7)
    inst = random_instance(rng, 5, 40, M=2)
    full = core.solve(inst)
    r = fc.solve(inst, max_nodes=1)
    assert r.value <= full.value + 1e-9 <= r.bound + 1e-9 and not r.exhaustive
    r2 = fc.solve(inst, seeds=[("opt", full.sched)], max_nodes=1)
    assert np.isclose(r2.value, full.value) and r2.incumbent_from == "opt"
    # early stop: U above the optimum is proven; U below it gives the optimum
    for U in (full.value + 1, full.value, full.value - 3):
        r = fc.solve(inst, target=U)
        assert r.exhaustive and r.bound >= full.value - 1e-9
        if r.value > U:
            assert np.isclose(r.value, full.value)
        else:
            assert full.value <= U + 1e-9 and np.isclose(r.bound, U)
    # warm start by value
    r = fc.solve(inst, lower=full.value)
    assert np.isclose(r.value, full.value) and r.incumbent_from == "lower" and r.sched == []
    r = fc.solve(inst, lower=full.value - 2)
    assert np.isclose(r.value, full.value) and np.isclose(core.value(inst, r.sched), full.value)


def test_prepared_instance_equals_built_instance():
    rng = np.random.default_rng(11)
    pool = random_instance(rng, 6, 50, M=2, trust="P")
    Pp = fc.Prepared(pool)
    for tools in (["t0"], ["t1", "t3"], ["t0", "t2", "t4", "t5"]):
        sub = Pp.instance(tools)
        idx = [pool.tools.index(t) for t in tools]
        ref = core.Instance(tools, [a[idx] for a in pool.A], [e[idx] for e in pool.E], pool.S[idx], pool.OK[idx],
                            {t: pool.opts[t] for t in tools}, B=pool.B, min_cap=pool.min_cap)
        assert sub.usable == ref.usable and sub.optl == ref.optl
        assert all(np.array_equal(sub.caps[i], ref.caps[i]) for i in ref.usable)
        assert all(np.array_equal(sub.acc[k], ref.acc[k]) for k in ref.acc) and set(sub.acc) == set(ref.acc)
        assert all(np.array_equal(sub.P[m][i], ref.P[m][i]) for m in range(ref.M) for i in ref.usable)
        a = core.solve(ref); b = Pp.optimum(tools)
        assert np.isclose(a.value, b.value) and b.exhaustive


@pytest.mark.slow
@pytest.mark.parametrize("seed", range(4))
def test_change_limit_without_a_schedule_within_it(seed):
    """References that no schedule is near before the search ends (a tool the instance lacks, K small): the search
    expands nodes without remaining tools while it has no incumbent; values as brute force (-inf if none)."""
    rng = np.random.default_rng(900 + seed)
    for _ in range(6):
        inst = random_instance(rng, 3, int(rng.integers(4, 10)), M=1 + seed % 2)
        _, best = brute(inst)
        ref = list(best or []) + [("absent-tool", 30.0, frozenset([1]))]
        for kmax in (0, 1, 2):
            b, _ = brute(inst, ref=ref, max_changes=kmax)
            assert fc.solve(inst, ref=ref, max_changes=kmax).value == b
            assert core.solve(inst, ref=ref, max_changes=kmax).value == b
