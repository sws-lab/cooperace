"""What a table is and what goes with it (build.table_info, check_pairing, check_models, fvlib.check_rows, mixed
sources), and the engines on subset instances of the additive model. The checks on real tables are skipped where
the tables are missing."""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build as Bd  # noqa: E402
import core  # noqa: E402
import fastcore  # noqa: E402
import portfolio as PF  # noqa: E402
from build import L  # noqa: E402

# The checks on real tables (SV-COMP 2027) take them from these variables and skip without them.
ENV = {}


def _env(var):
    p = Path(os.environ.get(var) or f"unset-{var}")
    ENV[var] = p
    return p


PRE = _env("COOPERACE_TEST_PRERUN_TABLE")        # the pre-run table of the derivation, without a manifest
FINAL = _env("COOPERACE_TEST_FINAL_TABLE")       # the final-run table, its excluded cells in its Parquet metadata
COUNTED_T = _env("COOPERACE_TEST_COUNTED_TABLE")  # the final-run table without them, with its manifest
COUNTED = _env("COOPERACE_TEST_COUNTED_CELLS")   # the final run's list of counted cells


def need(*ps):
    missing = [v for v, p in ENV.items() if any(p is q for q in ps)
               and not (p.is_file() or (p / "allconc.parquet").exists())]
    return pytest.mark.skipif(bool(missing), reason="needs real tables: set " + ", ".join(missing))


# ------------------------------------------------------------------ engines on the additive model
def _additive_instance(seed=0, k=5, n=60):
    rng = np.random.default_rng(seed)
    tools = [f"t{i}" for i in range(k)]
    A = rng.choice([Bd.NONE, Bd.TRUE, Bd.FALSE], size=(k, n)).astype(np.int8)
    E = np.where(rng.random((k, n)) < 0.2, np.inf, rng.uniform(1, 700, (k, n)).round(2))
    exp = rng.choice([Bd.TRUE, Bd.FALSE], size=n)
    OK = (A == exp) | (A == Bd.NONE)
    S = np.where(A == Bd.NONE, 0.0, np.where(OK, 2.0, -16.0))
    opts = {t: [frozenset([Bd.TRUE, Bd.FALSE]), frozenset([Bd.TRUE])] for t in tools}
    return core.Instance(tools, [A], [E], S, OK, opts, el0=[10.0], start_cost=[{}],
                         overrun=[{t: 0.5 + 0.1 * i for i, t in enumerate(tools)}])


def test_prepared_subset_keeps_the_additive_model():
    """fastcore.Prepared.instance carries el0/start cost/overrun: core.evaluate on it equals the core instance of
    the subset (the fast engine of portfolio.py called core.evaluate on it and failed)."""
    inst = _additive_instance()
    P = fastcore.Prepared(inst)
    rng = np.random.default_rng(1)
    for sub in (["t0", "t2"], ["t1", "t3", "t4"], inst.tools):
        s_inst = P.instance(sub)
        idx = [inst.tools.index(t) for t in sub]
        ref = core.Instance(sub, [inst.A[0][idx]], [inst.E[0][idx]], inst.S[idx], inst.OK[idx],
                            {t: inst.opts[t] for t in sub}, el0=[10.0], start_cost=[{}],
                            overrun=[{t: inst.overrun[0][t] for t in sub}])
        assert s_inst.additive and s_inst.el0t == ref.el0t
        for _ in range(30):
            sched = [(t, float(rng.choice([15, 100, 400, 870])), frozenset([Bd.TRUE, Bd.FALSE]))
                     for t in rng.permutation(sub)]
            assert core.evaluate(s_inst, sched) == core.evaluate(ref, sched)


@need(FINAL, COUNTED)
def test_portfolio_engines_agree_on_a_small_real_case():
    """portfolio.py's Evaluator with core and fast on the final table, three tools, n = 1 and 2."""
    tools = ["goblint", "iekke", "ugemcutter"]
    out = {}
    for eng in ("core", "fast"):
        ev = PF.Evaluator(FINAL, str(COUNTED), "1.0", eng, None, 1, tools, time_limit=120)
        out[eng] = [(r["best"]["tools"], round(r["best"]["value"], 6), r["status"])
                    for r in (PF.search(ev, n, tools, near=0.0) for n in (1, 2))]
        ev.close()
    assert out["core"] == out["fast"]


# ------------------------------------------------------------------ what a table is
@need(PRE, FINAL, COUNTED_T)
def test_table_info_kinds():
    a, b, c = Bd.table_info(PRE), Bd.table_info(FINAL), Bd.table_info(COUNTED_T)
    assert a.kind == "old" and a.phase == "pre-run" and "old kind" in a.line()
    assert b.kind == "metadata" and Bd.is_final(b) and b.exclusion_mode == "counted" and b.cells == 3152
    assert c.kind == "manifest" and Bd.is_final(c) and c.exclusion_mode == "left out" and c.cells == 2833
    assert c.manifest_sha256 == Bd.sha256_file(COUNTED_T / "manifest.json")


@need(FINAL, COUNTED_T, COUNTED)
def test_pairing_of_final_tables():
    full, red = L.freeze_universe(Bd.FREEZE_FULL), L.freeze_universe(Bd.FREEZE_REDUCED)
    for t in (FINAL, COUNTED_T):
        for f, U in ((Bd.FREEZE_FULL, full), (Bd.FREEZE_REDUCED, red)):
            with pytest.raises(SystemExit, match="pre-run list"):
                Bd.check_pairing(t, U, f)
    Uc = L.freeze_universe(COUNTED)
    Bd.check_pairing(FINAL, Uc, COUNTED)          # the counted list restricts the table
    Bd.check_pairing(COUNTED_T, Uc, COUNTED)
    # a list with excluded cells on the table that still has them
    ex = sorted(Bd.excluded_of(Bd.table_info(FINAL)))[0]
    U2 = {p: dict(v) for p, v in Uc.items()}
    U2[ex[0]][ex[1]] = "true"
    with pytest.raises(SystemExit, match="--allow-excluded-cells"):
        Bd.check_pairing(FINAL, U2, "x.tsv")
    Bd.check_pairing(FINAL, U2, "x.tsv", allow_excluded_cells=True)
    # no silent default for a final table: the manifest's list, or --freeze
    with pytest.raises(SystemExit, match="--freeze"):
        Bd.resolve_freeze(FINAL)
    m = L.freeze_universe(Bd.resolve_freeze(COUNTED_T))
    assert {(p, t) for p, ts in m.items() for t in ts} == {(p, t) for p, ts in Uc.items() for t in ts}


@need(PRE, COUNTED_T)
def test_time_model_must_match_the_phase():
    fin, pre = Bd.table_info(COUNTED_T), Bd.table_info(PRE)
    for ms in ("1.3", "1.0p", "1.0,1.3,1.3p"):
        with pytest.raises(SystemExit, match="--allow-model-mismatch"):
            Bd.check_models(fin, Bd.parse_models(ms))
        Bd.check_models(fin, Bd.parse_models(ms), allow=True)
    Bd.check_models(fin, Bd.parse_models("final")); Bd.check_models(fin, Bd.parse_models("1.0"))
    with pytest.raises(SystemExit, match="--allow-model-mismatch"):
        Bd.check_models(pre, Bd.parse_models("final"))
    Bd.check_models(pre, Bd.parse_models("1.0,1.3,1.3p"))


def test_check_rows_partial_absent_invalid(tmp_path, capsys):
    U = {p: {f"t{i}": "true" for i in range(3)} for p in L.PROPS}
    sub = L.PROPS["no-data-race"]
    rows = [("a", s, f"t{i}", "true") for s in L.PROPS.values() for i in range(3)]
    rows += [("b", sub, f"t{i}", "true") for i in range(3)]               # b only in no-data-race: absent elsewhere
    rows += [("c", sub, "t0", "true")]                                    # c partial in no-data-race
    f = tmp_path / "allconc.parquet"
    pd.DataFrame(rows, columns=["tool", "subcat", "task", "status"]).to_parquet(f)
    with pytest.raises(SystemExit, match="--allow-partial"):
        L.check_rows(f, ["a", "b", "c"], U, False)
    L.check_rows(f, ["a", "b"], U, False)
    assert "b unreach-call" in capsys.readouterr().err
    rows[0] = ("a", rows[0][1], "t0", "invalid task (missing category)")
    pd.DataFrame(rows, columns=["tool", "subcat", "task", "status"]).to_parquet(f)
    with pytest.raises(SystemExit, match="invalid task"):
        L.check_rows(f, ["a"], U, False)


@need(PRE, FINAL, COUNTED)
def test_mixed_sources_are_recorded():
    D = Bd.Data(FINAL, ["goblint", "iekke"], freeze=str(COUNTED), replace={"goblint": str(PRE)}, quiet=True)
    assert D.info.mixed[0]["tool"] == "goblint" and D.info.mixed[0]["phase"] == "pre-run"
    pv = D.provenance(Bd.parse_models("final"))
    assert pv["table"]["mixed"] and pv["task_list"]["sha256"] == Bd.sha256_file(COUNTED)
    assert pv["implementation"]["sha256"]["conf/witnesses.json"]   # default: this checkout, no commit
