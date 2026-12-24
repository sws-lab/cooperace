"""The Lean engine (leanengine.py, binary lean/.lake/build/bin/fvopt) against core: values per model of the
evaluator, and the optimum, on random synthetic instances. Skipped when the binary is missing.
Run: python -m pytest -q -p no:cacheprovider optimizer/tests/test_leanengine.py
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import leanengine as LE  # noqa: E402
from test_core import random_instance  # noqa: E402

pytestmark = pytest.mark.skipif(not LE.BIN.exists(), reason="fvopt not built")


def _random_sched(rng, inst):
    tools = list(rng.permutation(inst.usable))[: rng.integers(0, len(inst.usable) + 1)]
    out = []
    for i in tools:
        c = float(rng.choice(np.r_[inst.caps[i], np.floor(rng.uniform(inst.min_cap, inst.B - 1))]))
        out.append((inst.tools[i], c, inst.optl[i][rng.integers(len(inst.optl[i]))]))
    return out


@pytest.mark.parametrize("seed", range(4))
def test_evaluator_equals_core_synthetic(seed):
    rng = np.random.default_rng(seed)
    for _ in range(10):
        inst = random_instance(rng, int(rng.integers(1, 5)), int(rng.integers(3, 15)), M=int(rng.integers(1, 4)))
        s = _random_sched(rng, inst)
        r = LE.evaluate_models(inst, s)
        assert r["values"] == [core.evaluate(inst, s, m) for m in range(inst.M)]
        assert r["objective"] == core.value(inst, s)


@pytest.mark.parametrize("seed", range(6))
def test_optimum_equals_core_and_reference_synthetic(seed):
    rng = np.random.default_rng(1000 + seed)
    for _ in range(8):
        k = int(rng.integers(1, 5)); M = int(rng.integers(1, 4))
        inst = random_instance(rng, k, int(rng.integers(3, 12)), M=M, trust="SP"[seed % 2])
        a = core.solve(inst)
        b = LE.solve(inst)
        assert a.exhaustive and b.exhaustive and b.value == a.value and b.bound == a.bound
        assert core.value(inst, b.sched) == b.value
        if k <= 3:
            c = LE.solve(inst, engine="ref")
            assert c.value == a.value and core.value(inst, c.sched) == c.value


def test_warm_start_and_early_stop_synthetic():
    rng = np.random.default_rng(7)
    for _ in range(10):
        inst = random_instance(rng, 4, 10, M=2)
        a = core.solve(inst)
        b = LE.solve(inst, seeds=[("seed", a.sched)])
        assert b.value == a.value and b.exhaustive
        t = LE.solve(inst, target=a.value - 1)                  # early stop: a value above the target is the optimum
        assert t.exhaustive and t.value == a.value
        u = LE.solve(inst, target=a.value + 5)                  # nothing above: the optimum is at most the target
        assert u.exhaustive and u.value <= a.value and u.bound == a.value + 5


def test_server_equals_solve_synthetic():
    """fvopt serve on tool subsets of one pool equals solve on the subset instance (and core)."""
    import fastcore
    rng = np.random.default_rng(21)
    for _ in range(4):
        pool = random_instance(rng, 5, 10, M=2)
        P = fastcore.Prepared(pool)
        with LE.Server(pool) as S:
            for _ in range(6):
                tools = list(rng.choice(pool.tools, int(rng.integers(1, 6)), replace=False))
                a = core.solve(P.instance(tools))
                b = S.solve(tools)
                assert b.exhaustive and b.value == a.value
                assert core.value(P.instance(tools), b.sched) == b.value


@pytest.mark.parametrize("seed", range(4))
def test_nowrong_equals_core_synthetic(seed):
    """The never-wrong objective: the Lean optimum equals core's, and its schedule decides nothing wrongly."""
    rng = np.random.default_rng(500 + seed)
    for _ in range(6):
        inst = random_instance(rng, int(rng.integers(2, 5)), int(rng.integers(4, 12)), M=int(rng.integers(1, 3)),
                               wrong=0.3)
        a = core.solve(inst, nowrong=True)
        b = LE.solve(inst, nowrong=True)
        assert a.exhaustive and b.exhaustive and b.value == a.value
        assert core.wrong_count(inst, b.sched) == 0 and core.value(inst, b.sched) == b.value
        if len(inst.usable) <= 3:
            c = LE.solve(inst, nowrong=True, engine="ref")
            assert c.value == a.value and core.wrong_count(inst, c.sched) == 0


@pytest.mark.parametrize("seed", range(6))
def test_change_limit_equals_fastcore_synthetic(seed):
    """--near/--max-changes: the Lean optimum within the limit equals fastcore's (and brute force on small
    instances); its schedule is within the limit. Includes references nothing is within K of (value -inf)."""
    import fastcore as fc
    from test_core import brute
    rng = np.random.default_rng(800 + seed)
    for _ in range(6):
        inst = random_instance(rng, int(rng.integers(2, 5)), int(rng.integers(4, 12)), M=int(rng.integers(1, 3)),
                               trust="SP"[seed % 2])
        ref = _random_sched(rng, inst)
        if rng.random() < 0.3:
            ref = ref + [("absent-tool", 30.0, frozenset([1]))]
        for kmax in (0, 1, 2, 3):
            a = fc.solve(inst, ref=ref, max_changes=kmax)
            b = LE.solve(inst, ref=ref, max_changes=kmax, seeds=[("ref", ref)])
            assert a.exhaustive and b.exhaustive and b.value == a.value and b.bound == a.bound
            if b.value > -np.inf:
                assert core.changes(ref, b.sched) <= kmax and core.value(inst, b.sched) == b.value
            if len(inst.usable) <= 3:
                assert brute(inst, ref=ref, max_changes=kmax)[0] == b.value


def test_change_limit_transposition_counterexample():
    """The instance on which a transposition table keyed by the set of steps alone would lose the optimum
    (test_core.test_tt_key_under_change_limit)."""
    from test_core import N, T
    for order in (("A", "B", "C"), ("B", "A", "C")):
        base = {"A": [5, 0, 0], "B": [0, 5, 0], "C": [0, 0, 20]}
        E = np.array([base[t] for t in order], float)
        inst = core.Instance(list(order), [np.where(E > 0, T, N).astype(np.int8)], [E], np.where(E > 0, 2.0, 0.0),
                             np.ones(E.shape, bool), {t: [frozenset([T])] for t in order}, B=60.0, min_cap=1.0)
        ref = [("A", 60.0, frozenset([T])), ("B", 60.0, frozenset([T])), ("C", 10.0, frozenset([T]))]
        assert LE.solve(inst, ref=ref, max_changes=1).value == 6.0
        assert LE.solve(inst, ref=ref, max_changes=0).value == -np.inf        # C at 10 s is not a candidate cap

