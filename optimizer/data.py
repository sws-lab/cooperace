"""Per-property performance matrices of a pre-run table.

Source: allconc.parquet, the organizers' pre-run results (each tool's newest C.Concurrency rows: status, category and
score after witness validation, CPU time), restricted to a task list.

A cell (tool, task) holds what the tool did standalone in the organizers' pre-run
(900 s CPU, 3 GB, 1 core). `ans` is the verdict it printed: taken from the status when the
category is correct / correct-unconfirmed / wrong, and from "witness ... (verdict)" error
statuses (the verdict counts inside CoOpeRace, the witness does not). Statuses such as
"OUT OF MEMORY (false)" are no answer: inside CoOpeRace a killed component has none.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PROPS = {"no-data-race": "C.no-data-race.Concurrency", "unreach-call": "C.unreach-call.Concurrency",
         "no-overflow": "C.no-overflow.Concurrency", "valid-memsafety": "C.valid-memsafety.Concurrency"}
NONE, TRUE, FALSE = 0, 1, 2
VNAME = {TRUE: "true", FALSE: "false"}
RUN_LIMIT = 900.0

_ANS = re.compile(r"^(true|false)")
_WIT = re.compile(r"^witness[\w -]*\((true|false)")


def answer_of(status: str, cat: str):
    """(verdict or None, witness usable?) of a pre-run row."""
    if not isinstance(status, str):
        return None, False
    if cat in ("correct", "correct-unconfirmed", "wrong"):
        m = _ANS.match(status)
        return (m.group(1), True) if m else (None, False)
    m = _WIT.match(status)
    if m:
        return m.group(1), False
    return None, False


@dataclass
class Prop:
    """Matrices of one property. Arrays are [tool, task]."""
    name: str
    tools: list
    tasks: list
    expected: np.ndarray        # [task] TRUE/FALSE
    row: np.ndarray             # bool: the tool has a pre-run row for the task
    ans: np.ndarray             # NONE/TRUE/FALSE
    ok: np.ndarray              # bool: answer agrees with the expected verdict (incl. memsafety sub-property)
    conf: np.ndarray            # bool: correct and scored (witness confirmed, or no witness needed)
    wit: np.ndarray             # bool: wrote a witness that is not missing/invalid
    end: np.ndarray             # CPU seconds until the tool ended (inf: no row)
    score: np.ndarray           # SV-COMP points of the row after validation
    family: np.ndarray = field(default=None)  # [task] sv-benchmarks directory

    def ti(self, tool):
        return self.tools.index(tool)

    @property
    def n(self):
        return len(self.tasks)


def load(pool, allconc, freeze) -> dict:
    """{property: Prop} for the tools of `pool` (None: every tool with rows) on the task list `freeze` (TSV)."""
    df = pd.read_parquet(allconc)
    df = df[df.subcat.isin(PROPS.values())]
    fz = pd.read_csv(freeze, sep="\t", dtype=str)
    fz["expected_verdict"] = fz.expected_verdict.str.strip().str.lower()
    out = {}
    for prop, sub in PROPS.items():
        u = fz[fz.property == prop]
        tasks = sorted(u.task)
        tix = {t: i for i, t in enumerate(tasks)}
        fexp = dict(zip(u.task, u.expected_verdict))
        x = df[(df.subcat == sub) & df.task.isin(tix)]
        tools = [t for t in (pool or sorted(x.tool.unique())) if (x.tool == t).any()]
        aix = {a: i for i, a in enumerate(tools)}
        k, n = len(tools), len(tasks)
        row = np.zeros((k, n), bool); ans = np.zeros((k, n), np.int8); ok = np.zeros((k, n), bool)
        conf = np.zeros((k, n), bool); wit = np.zeros((k, n), bool)
        end = np.full((k, n), np.inf); score = np.zeros((k, n))
        expected = np.array([TRUE if fexp[t] == "true" else FALSE for t in tasks], np.int8)
        for r in x[x.tool.isin(aix)].itertuples(index=False):
            a, t = aix[r.tool], tix[r.task]
            row[a, t] = True
            end[a, t] = r.cpu if r.cpu == r.cpu else RUN_LIMIT
            v, w = answer_of(r.status, r.cat)
            if v is None:
                continue
            ans[a, t] = TRUE if v == "true" else FALSE
            same_exp = r.expected.split("(")[0] == fexp[r.task]
            if r.cat in ("correct", "correct-unconfirmed", "wrong") and same_exp:
                ok[a, t] = r.cat != "wrong"
                conf[a, t] = r.cat == "correct"
                score[a, t] = r.score
            else:  # witness error rows, or the expected verdict changed since the tool's pre-run
                ok[a, t] = v == fexp[r.task]
                conf[a, t] = False
                score[a, t] = 0.0 if ok[a, t] else (-32.0 if v == "true" else -16.0)
            wit[a, t] = w
        fam = np.array([t.split("/")[1] for t in tasks])
        out[prop] = Prop(prop, tools, tasks, expected, row, ans, ok, conf, wit, end, score, fam)
    return out


def apply_guards(d: Prop, guards: dict, calls: dict) -> Prop:
    """A copy of d with ignoreIfCalls applied: guards maps (tool, verdict or None) to function
    names; on a task that calls one, that answer of the tool is dropped. A tool left without any
    entry on the task does not run there (end = 0)."""
    import copy
    g = copy.copy(d)
    g.ans, g.end = d.ans.copy(), d.end.copy()
    for (tool, v), funcs in guards.items():
        if tool not in d.tools:
            continue
        a = d.ti(tool)
        hit = np.array([bool(calls.get(t, set()) & set(funcs)) for t in d.tasks])
        if v is None:
            g.ans[a, hit] = NONE
            g.end[a, hit] = 0.0
        else:
            g.ans[a, hit & (d.ans[a] == v)] = NONE
    return g
