"""Tests of the pieces of the first-verdict model that are easy to get wrong.
Run: python -m pytest -q -p no:cacheprovider optimizer/tests/test_fvlib.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import fvlib as L  # noqa: E402
from data import FALSE, NONE, TRUE, Prop  # noqa: E402

T, F, N = TRUE, FALSE, NONE


def prop(ans, end, ok, conf, score, name="unreach-call", oom=None, reject=None):
    """two tools a, b; one row per task."""
    ans, end = np.array(ans, np.int8), np.array(end, float)
    d = Prop(name, ["a", "b"], [f"t{j}" for j in range(ans.shape[1])], np.full(ans.shape[1], T, np.int8),
             np.ones_like(ans, bool), ans, np.array(ok), np.array(conf), np.ones_like(ans, bool), end, np.array(score, float),
             np.array(["dir"] * ans.shape[1]))
    d.oom = np.zeros_like(ans, bool) if oom is None else np.array(oom)
    d.lint_reject = np.zeros_like(ans, bool) if reject is None else np.array(reject)
    return d


def run(d, sched, **kw):
    A, E = L.times(d, 1.0, **kw)
    return L.evaluate(d, sched, A, E, detail=True)


BOTH = frozenset([T, F])


def test_first_accepted_verdict_wins_even_if_a_later_tool_is_better():
    # a answers wrong false at 5 s, b would answer right true; a runs first: a's verdict is delivered
    d = prop([[F], [T]], [[5], [5]], [[False], [True]], [[False], [True]], [[-16], [2]])
    v, det = run(d, [("a", 100, BOTH), ("b", 100, BOTH)])
    assert v == -16 and det["who"][0] == 0


def test_an_unaccepted_verdict_is_ignored_and_the_schedule_goes_on():
    d = prop([[F], [T]], [[5], [5]], [[False], [True]], [[False], [True]], [[-16], [2]])
    v, det = run(d, [("a", 100, frozenset([T])), ("b", 100, BOTH)])
    assert v == 2 and det["who"][0] == 1


def test_own_witness_scoring_unconfirmed_witness_scores_zero_and_blocks():
    # a is right but its witness is unconfirmed (score 0); b's would be confirmed; a still decides
    d = prop([[T], [T]], [[5], [5]], [[True], [True]], [[False], [True]], [[0], [2]])
    v, det = run(d, [("a", 100, BOTH), ("b", 100, BOTH)])
    assert v == 0 and det["who"][0] == 0


def test_a_cap_gives_nothing_and_charges_the_cap():
    # a answers at 50 s beyond its 20 s cap: no verdict, 20 s used; b then answers
    d = prop([[T], [T]], [[49], [5]], [[True], [True]], [[True], [True]], [[2], [2]])
    v, det = run(d, [("a", 20, BOTH), ("b", 100, BOTH)])
    assert v == 2 and det["who"][0] == 1 and np.isclose(det["el"][0], 20)


def test_the_budget_gives_nothing():
    d = prop([[N], [T]], [[900], [100]], [[False], [True]], [[False], [True]], [[0], [2]])
    v, det = run(d, [("a", 870, BOTH), ("b", 870, BOTH)])
    assert v == 0 and det["who"][0] == -1


def test_lint_gate_skips_a_rejected_required_verdict_but_not_an_optional_one():
    kw = dict(ok=[[False], [True]], conf=[[False], [True]], score=[[-16], [2]], reject=[[True], [False]])
    d = prop([[F], [T]], [[5], [5]], name="unreach-call", **kw)       # witness required: gate applies
    v, _ = run(d, [("a", 100, BOTH), ("b", 100, BOTH)], gate={("unreach-call", F)})
    assert v == 2
    d = prop([[F], [T]], [[5], [5]], name="valid-memsafety", **kw)    # optional: the verdict goes out
    v, _ = run(d, [("a", 100, BOTH), ("b", 100, BOTH)], gate={("unreach-call", F)})
    assert v == -16


def test_pessimistic_memory_turns_an_oom_row_into_a_run_to_the_cap():
    d = prop([[N], [T]], [[3], [5]], [[False], [True]], [[False], [True]], [[0], [2]], oom=[[True], [False]])
    _, det = run(d, [("a", 300, BOTH), ("b", 870, BOTH)], pess=True)
    assert np.isclose(det["el"][0], 300)
    _, det = run(d, [("a", 300, BOTH), ("b", 870, BOTH)])
    assert det["el"][0] < 10


def test_old_format_is_one_bracket_per_tool_in_run_order_without_witness_suppliers():
    c = {"properties": {"unreach-call": {"firstVerdict": True, "witnessLint": True,
                                         "phases": [["B"], ["A"]], "cpuTimeLimits": {},
                                         "memoryLimits": {}, "runCpuTimeBudget": 870, "answers": [["A:true", "B"]]}}}
    o = L.old_format(c)["properties"]["unreach-call"]
    assert o["answers"] == [["B"], ["A:true"]] and o["witnesses"] == []
    assert "firstVerdict" not in o and "witnessLint" not in o


def test_a_conf_fitted_with_the_lint_gate_asks_for_witnesslint():
    data = object.__new__(build.Data)
    data.P, data.names, data.guards = {"unreach-call": None}, {"a": "A", "b": "B"}, None
    for gate, asked in ((None, None), ({("unreach-call", T)}, True)):
        data.gate = gate
        st = data.emit("unreach-call", [("a", 100, BOTH), ("b", 870, BOTH)])
        assert st["firstVerdict"] is True and st.get("witnessLint") is asked
