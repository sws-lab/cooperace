"""Offline tests of portfolio.py on synthetic pools: the search equals brute force over all sets; forced-in and fixed
sets; the cache gives identical output; --jobs 1 equals --jobs 4.
Run: python -m pytest -q -p no:cacheprovider optimizer/tests/test_portfolio.py"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import portfolio as PF  # noqa: E402

T, F, N = 1, 2, 0


def random_problem(seed, k=6, n=40, props=("p1", "p2"), M=2, B=870.0):
    rng = np.random.default_rng(seed)
    tools = [f"t{i}" for i in range(k)]
    out = {}
    for p in props:
        sub = [t for t in tools if rng.random() < 0.85] or tools[:1]
        kk = len(sub)
        exp = rng.choice([T, F], n)
        ans = np.where(rng.random((kk, n)) < 0.5, exp[None, :], N)
        flip = (ans != N) & (rng.random((kk, n)) < 0.05)
        ans = np.where(flip, 3 - exp[None, :], ans).astype(np.int8)
        ok = ans == exp[None, :]
        S = np.where(ok & (rng.random((kk, n)) < 0.85), np.where(exp[None, :] == T, 2.0, 1.0), 0.0)
        S = np.where((ans != N) & ~ok, -16.0, S)
        base = rng.choice([2.0, 10, 50, 200, 400, 700, 900], (kk, n))
        A = [ans.copy() for _ in range(M)]
        E = [1 + (1 + 0.3 * m) * base for m in range(M)]
        opts = {}
        for i, t in enumerate(sub):
            has = {v for v in (T, F) if (ans[i] == v).any()}
            opts[t] = [frozenset(has)] if has else []
        out[p] = PF.PropData(sub, A, E, S, ok, opts, weight=1.0 + 0.5 * props.index(p),
                             groups=rng.choice(list("abcde"), n))
    return PF.Problem(out, [f"m{m}" for m in range(M)], [{"a"}, {"b"}, {"c"}, {"d"}, {"e"}],
                      ident=dict(seed=seed), min_cap=15.0)


def brute(ev, pool, n, force_in=()):
    sets = [s for s in itertools.combinations(sorted(pool), n) if set(force_in) <= set(s)]
    R = ev.total_many(sets)
    return max(r["value"] for r in R), R


@pytest.mark.parametrize("seed", range(4))
def test_search_equals_brute_force(seed):
    P = random_problem(seed)
    ev = PF.Evaluator(problem=P, jobs=1, time_limit=600)
    pool = sorted({t for d in P.props.values() for t in d.tools})
    for n in (1, 2, 3, 4):
        res = PF.search(ev, n, pool, near=0.0)
        best, R = brute(ev, pool, n)
        assert res["status"] == "optimal"
        assert abs(res["best"]["value"] - best) < 1e-6
        near = PF.search(ev, n, pool, near=3.0)["near"]
        want = {tuple(r["tools"]) for r in R if r["value"] >= best - 3.0 - 1e-9}
        assert {tuple(r["tools"]) for r in near} == want


def test_forced_in_and_fixed():
    P = random_problem(7)
    ev = PF.Evaluator(problem=P, jobs=1, time_limit=600)
    pool = sorted({t for d in P.props.values() for t in d.tools})
    for n in (2, 3):
        res = PF.search(ev, n, pool, force_in=("t5",), near=0.0)
        best, _ = brute(ev, pool, n, ("t5",))
        assert "t5" in res["best"]["tools"] and abs(res["best"]["value"] - best) < 1e-6
    res = PF.search(ev, 3, pool, force_out=("t0",), near=0.0)
    assert "t0" not in res["best"]["tools"]
    r = ev.total(["t1", "t2", "t3"])
    assert abs(r["value"] - sum(P.props[p].weight * r["per_prop"][p] for p in P.props)) < 1e-9


def test_cache_and_jobs(tmp_path):
    P = random_problem(3, k=7)
    pool = sorted({t for d in P.props.values() for t in d.tools})
    outs = []
    for jobs, cache in ((1, None), (4, None), (1, tmp_path), (4, tmp_path)):
        ev = PF.Evaluator(problem=P, jobs=jobs, time_limit=600, cache=cache)
        r = [PF.search(ev, n, pool, near=2.0) for n in (2, 3)]
        r += [PF.search(ev, 3, pool, fold=1, near=0.0)]
        ev.close()
        outs.append([(x["best"]["tools"], round(x["best"]["value"], 9), x["best"]["sched"],
                      sorted(tuple(y["tools"]) for y in x["near"])) for x in r])
    assert all(o == outs[0] for o in outs[1:])
    ev = PF.Evaluator(problem=P, jobs=1, time_limit=600, cache=tmp_path)
    assert len(ev.mem) > 0
    c0 = ev.computed
    PF.search(ev, 3, pool, near=2.0)
    assert ev.computed == c0                      # everything came from the cache


def test_zero_point_tool_that_preempts_a_wrong_answer_is_kept():
    """Tool z only ends task 0 with an unconfirmed (0-point) answer at 5 s; tool w answers task 0 wrongly at 10 s
    and task 1 correctly. With z first, w's wrong answer never arrives: V({z, w}) > V({w})."""
    A = np.array([[T, N], [F, T]], np.int8)              # expected: task 0 true, task 1 true
    OK = np.array([[True, False], [False, True]])
    S = np.array([[0.0, 0.0], [-32.0, 2.0]])
    E = np.array([[5.0, np.inf], [10.0, 10.0]])
    d = PF.PropData(["z", "w"], [A], [E], S, OK, {"z": [frozenset([T])], "w": [frozenset([T, F])]}, 1.0,
                    np.array(["a", "b"]))
    P = PF.Problem({"p": d}, ["m0"], [{"a"}, {"b"}], ident=dict(t="zero"), min_cap=1.0)
    ev = PF.Evaluator(problem=P, jobs=1, time_limit=60)
    assert ev.restrict("p", ["z", "w"]) == ("w", "z")
    assert ev.value("p", ["w"])["value"] == 0.0          # w alone: its wrong answer comes with its correct one
    assert ev.value("p", ["z", "w"])["value"] == 2.0     # z ends task 0 at 0 points first
    res = PF.search(ev, 2, ["z", "w"], near=0.0)
    assert res["best"]["value"] == 2.0 and res["status"] == "optimal"
    assert PF.search(ev, 1, ["z", "w"], near=0.0)["best"]["value"] == 0.0


def _lean_available():
    try:
        PF._engine("lean")
        return True
    except (FileNotFoundError, ImportError):
        return False


@pytest.mark.parametrize("engines", [("core", "fast"), ("core", "lean")])
@pytest.mark.parametrize("seed", range(3))
def test_engines_same_curve(seed, engines):
    if "lean" in engines and not _lean_available():
        pytest.skip("Lean engine binary missing: cd lean && lake build fvopt")
    P = random_problem(seed, k=7)
    pool = sorted({t for d in P.props.values() for t in d.tools})
    out = {}
    for eng in engines:
        ev = PF.Evaluator(problem=P, jobs=1, time_limit=600, engine=eng)
        rs = [PF.search(ev, n, pool, near=2.0) for n in (1, 2, 3, 4)]
        rs.append(PF.search(ev, 3, pool, force_in=("t1",), near=0.0))
        rs.append(PF.search(ev, 3, pool, fold=2, near=0.0))
        out[eng] = [(x["best"]["tools"], round(x["best"]["value"], 9), x["status"],
                     sorted((tuple(y["tools"]), round(y["value"], 9)) for y in x["near"])) for x in rs]
        ev.close()
    assert out[engines[0]] == out[engines[1]]


def test_each_problem_has_its_own_prepared_data(monkeypatch):
    # Python can give a later problem the id of a freed one, so prepared data must not be looked up by id. Here every id
    # is the same.
    monkeypatch.setattr(PF, "id", lambda _: 0, raising=False)
    for seed in range(4):
        P = random_problem(seed, k=7)
        for p, d in P.props.items():
            job = (p, [t for t in d.tools if d.opts.get(t)], None, (), 60, None)
            assert PF._solve(job, P, PF._engine("fast"))["value"] == pytest.approx(PF._solve(job, P, PF.core)["value"])


@pytest.mark.parametrize("engine", ["fast", "lean"])
def test_engine_jobs(engine):
    if engine == "lean" and not _lean_available():
        pytest.skip("Lean engine binary missing")
    P = random_problem(5, k=7)
    pool = sorted({t for d in P.props.values() for t in d.tools})
    r = []
    for jobs in (1, 4):
        ev = PF.Evaluator(problem=P, jobs=jobs, time_limit=600, engine=engine)
        x = PF.search(ev, 3, pool, near=2.0)
        r.append((x["best"]["tools"], round(x["best"]["value"], 9), sorted(tuple(y["tools"]) for y in x["near"])))
        ev.close()
    assert r[0] == r[1]


def test_needs_a_slowest_model():
    P = random_problem(1)
    d = P.props["p1"]
    d.E[0] = d.E[0].copy(); d.E[1] = d.E[1].copy()
    d.E[0][0, 0], d.E[1][0, 0] = 50.0, 40.0              # model 0 slower on one row, model 1 on the others
    with pytest.raises(ValueError, match="slowest model"):
        PF.Evaluator(problem=P, jobs=1)
