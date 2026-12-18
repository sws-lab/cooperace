"""portfolio_report.py on a stub output directory with a stub Evaluator (no table, no solver)."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import portfolio_report as PR  # noqa: E402

POOL = ["a", "b", "c", "d", "e"]
W = dict(a=10.0, b=8.0, c=5.0, d=3.0, e=1.0)


class StubEvaluator:
    """V(S) = sum of weights, minus 4 if both a and b are in S (overlap); models 1 and 1.3 offset."""

    def __init__(self):
        self.batches = []

    def _v(self, s):
        return sum(W[t] for t in s) - (4.0 if {"a", "b"} <= set(s) else 0.0)

    def total_many(self, sets):
        self.batches.append(len(sets))
        return [dict(tools=sorted(s), value=self._v(s), models={"1": self._v(s) + 1, "1.3": self._v(s),
                                                                 "1.3 pess": self._v(s)},
                     exhaustive=True, wrong=0) for s in sets]

    def total(self, tools):
        return self.total_many([tools])[0]

    def close(self):
        pass


def stub_dir(d):
    d.mkdir()
    pd.DataFrame([dict(n=1, tools="a", value=10.0, v10=11.0, v13=10.0, wrong=0, status="optimal", gap=0.0,
                       heldout_1=9.0, **{"heldout_1.3": 8.5}),
                  dict(n=2, tools="a,c", value=15.0, v10=16.0, v13=15.0, wrong=0, status="optimal", gap=0.0,
                       heldout_1=12.0, **{"heldout_1.3": 11.0}),
                  dict(n=3, tools="b,c,d", value=16.0, v10=17.0, v13=16.0, wrong=0, status="gap", gap=2.0,
                       heldout_1=13.0, **{"heldout_1.3": 12.0})]).to_csv(d / "curve.tsv", sep="\t", index=False)
    pd.DataFrame([dict(n=3, tools="b,c,d", value=16.0, below_best=0.0, exhaustive=True),
                  dict(n=3, tools="a,c,d", value=18.0 - 0.0, below_best=-2.0, exhaustive=True),
                  dict(n=3, tools="a,b,c", value=19.0, below_best=-3.0, exhaustive=True)]
                 ).to_csv(d / "near.tsv", sep="\t", index=False)
    pd.DataFrame([dict(n=n, fold=k, tools="a" if n == 1 else "a,c" if k else "a,b", status="optimal", gap=0,
                       fitted_train=1.0, heldout_1=1.0) for n in (1, 2) for k in range(5)]
                 ).to_csv(d / "folds.tsv", sep="\t", index=False)
    pd.DataFrame([dict(n=2, tools="b,d", value=11.0, v10=12.0, v13=11.0, wrong=0, status="optimal", gap=0.0)]
                 ).to_csv(d / "fixed.tsv", sep="\t", index=False)
    (d / "summary.json").write_text(json.dumps(dict(argv=["--table", "T", "--pool", "P.tsv", "--n", "1-3"],
                                                    pool=POOL, near=10)))


def test_report(tmp_path):
    src = tmp_path / "search"; stub_dir(src); out = tmp_path / "rep"
    ev = StubEvaluator()
    PR.main(["--dir", str(src), "--out", str(out), "--track", "a", "--track", "d", "--near-n", "3", "--set-n", "3",
             "--set", "present=a,b", "--compare-set", "ab=a,b", "--compare-set", "ace=a,c,e"], evaluator=ev)
    md = (out / "report.md").read_text()
    assert "## Curve" in md and "## Nestedness" in md and "## Fitted against held out" in md
    C = pd.read_csv(out / "curve.tsv", sep="\t")
    assert list(C.gain.fillna(-1)) == [-1, 5.0, 1.0]
    N = pd.read_csv(out / "nested.tsv", sep="\t")
    assert list(N.nested) == [True, False]
    assert N.enters[1] == "b,d" and N.leaves[1] == "a"
    T = pd.read_csv(out / "track.tsv", sep="\t", dtype=str)
    assert T.optimal_at_n[0] == "1,2" and T.optimal_at_n[1] == "3"
    F = pd.read_csv(out / "near-freq-n3.tsv", sep="\t")
    assert dict(zip(F.tool, F.sets)) == dict(c=3, a=2, b=2, d=2)
    # optimal 3-set b,c,d: loo, standalone ranks, best swap; one batch per analysed set
    M = pd.read_csv(out / "set-optimal-n3.tsv", sep="\t").set_index("member")
    assert M.loc["b", "without"] == 8.0 and M.loc["b", "loss"] == 8.0
    assert M.loc["b", "pool_rank"] == 2 and M.loc["d", "standalone"] == 3.0
    assert M.loc["d", "best_swap"] == "a" and M.loc["d", "swap_gain"] == 3.0   # b,c,a = 23 - 4 = 19
    assert M.loc["b", "best_swap"] == "a" and M.loc["b", "after_swap"] == 18.0
    S = pd.read_csv(out / "swaps-optimal-n3.tsv", sep="\t")
    assert len(S) == 3 * 2 and S.value.max() == 19.0
    P = pd.read_csv(out / "set-present.tsv", sep="\t").set_index("member")
    assert P.loc["a", "loss"] == 6.0 and P.loc["b", "loss"] == 4.0          # overlap: a,b = 14
    assert ev.batches[:2] == [1 + 3 + 5 + 6, 1 + 2 + 5 + 6]
    Cm = pd.read_csv(out / "compare-sets.tsv", sep="\t")
    r = Cm.set_index("name")
    assert r.loc["ab", "robust"] == 14.0 and r.loc["ab", "below_optimal"] == 1.0
    assert r.loc["ace", "v10"] == 17.0 and r.loc["ace", "below_optimal"] == 0.0
    assert r.loc["fixed (search output)", "robust"] == 11.0
    Fo = pd.read_csv(out / "folds.tsv", sep="\t")
    assert list(Fo.folds_with_same_set) == ["5/5", "4/5", "0/0"]
    assert Fo["loss_1.3"][1] == 4.0


def test_report_no_eval(tmp_path):
    src = tmp_path / "search"; stub_dir(src); out = tmp_path / "rep"
    PR.main(["--dir", str(src), "--out", str(out), "--no-eval", "--set", "a,b"])
    assert (out / "report.md").exists() and not list(out.glob("set-*.tsv"))


def test_evaluator_args_from_summary():
    class A:
        table = None; freeze = "F"; robust = None; engine = None; cache = None; jobs = 2; time_limit_inner = None
    kw, pool = PR.evaluator_args(dict(argv=["--table", "T", "--cache", "C", "--jobs", "8", "--pool", "P",
                                            "--time-limit-inner", "30", "--n", "1-8"]), A)
    assert kw["table"] == "T" and kw["freeze"] == "F" and kw["cache"] == "C" and kw["jobs"] == 2
    assert kw["time_limit"] == 30.0 and pool == "P"
