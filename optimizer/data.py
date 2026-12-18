"""Per-property performance matrices for the CoOpeRace configuration study.

Source: allconc.parquet, a table export of the pre-run (every tool's latest
C.Concurrency pre-run rows as of 10 Nov 2026: status, category and score after witness
validation, CPU time) restricted to the final-run freeze (freeze-tasks.tsv).

A cell (tool, task) holds what the tool did standalone in the organizers' pre-run
(900 s CPU, 3 GB, 1 core). `ans` is the verdict it printed: taken from the status when the
category is correct / correct-unconfirmed / wrong, and from "witness ... (verdict)" error
statuses (the verdict counts inside CoOpeRace, the witness does not). Statuses such as
"OUT OF MEMORY (false)" are no answer: inside CoOpeRace a killed component has none.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("COOPERACE_DATA") or "unset-COOPERACE_DATA")   # the data tree (dated folders)
ALLCONC = ROOT / "2026-11-10/prerun-iekke/allconc.parquet"
FREEZE = ROOT / "2026-11-08/reports/freeze-tasks.tsv"
PROPS = {"no-data-race": "C.no-data-race.Concurrency", "unreach-call": "C.unreach-call.Concurrency",
         "no-overflow": "C.no-overflow.Concurrency", "valid-memsafety": "C.valid-memsafety.Concurrency"}
# does a witness count for (property, verdict)? None: no witness exists; True: required; False: demo (scores without)
WITNESS = {("no-data-race", "true"): None, ("no-data-race", "false"): True,
           ("unreach-call", "true"): True, ("unreach-call", "false"): True,
           ("no-overflow", "true"): True, ("no-overflow", "false"): True,
           ("valid-memsafety", "true"): None, ("valid-memsafety", "false"): False}
BUNDLED = ["goblint", "sv-sanitizers", "ikos-conc", "ugemcutter", "dartagnan", "deagle"]
REGISTRY = BUNDLED + ["iekke", "uautomizer", "utaipan", "cpachecker", "nacpa", "racerf"]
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


def load(pool=None, allconc=ALLCONC, freeze=FREEZE) -> dict:
    """{property: Prop} for the tools of `pool` (default: every tool with rows)."""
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


def norm_weights(props: dict) -> dict:
    """Normalized C.Concurrency points per raw point, per property (mean task count / task count)."""
    n = {p: d.n for p, d in props.items()}
    avg = sum(n.values()) / len(n)
    return {p: avg / n[p] for p in n}


def entry_stats(d: Prop) -> pd.DataFrame:
    """Per (tool, verdict): answers, correct, scored, wrong, rows, median CPU of scored answers."""
    rows = []
    for a, tool in enumerate(d.tools):
        for v in (TRUE, FALSE):
            m = d.ans[a] == v
            if not m.any():
                continue
            rows.append(dict(tool=tool, verdict=VNAME[v], rows=int(d.row[a].sum()), answers=int(m.sum()),
                             correct=int((m & d.ok[a]).sum()), scored=int((m & d.conf[a]).sum()),
                             wrong=int((m & ~d.ok[a]).sum()),
                             cpu_med=float(np.median(d.end[a][m & d.ok[a]])) if (m & d.ok[a]).any() else np.nan,
                             cpu_p90=float(np.quantile(d.end[a][m & d.ok[a]], .9)) if (m & d.ok[a]).any() else np.nan))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    P = load()
    pd.set_option("display.width", 200)
    for p, d in P.items():
        print(p, d.n, "tasks,", len(d.tools), "tools")
        print(entry_stats(d).sort_values("scored", ascending=False).head(12).to_string(index=False))


BARRIER = ["pthread_barrier_init", "pthread_barrier_wait", "pthread_barrier_destroy"]
CPROVER_GAPS = BARRIER + ["pthread_once", "pthread_mutexattr_settype"]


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


E8_TSV = ROOT / "2026-11-10/prerun-iekke/coop-vs-iekke.tsv"
E8_NAMES = {"Goblint": "goblint", "ULTIMATE GemCutter": "ugemcutter", "Deagle": "deagle", "Dartagnan": "dartagnan",
            "sv-sanitizers": "sv-sanitizers", "IKOS-ConC": "ikos-conc"}
E8_RESULT_FROM = {"Goblint": "goblint", "ULTIMATE GemCutter": "ugemcutter", "Deagle": "deagle",
                  "Dartagnan": "dartagnan", "SV-sanitizers": "sv-sanitizers", "ikos-conc": "ikos-conc"}
_E8_ANS = re.compile(r"^(.+?) (true|false)(?:,|$)")


def fill_from_e8(props: dict, tsv=E8_TSV) -> dict:
    """Fill cells without a standalone pre-run row with the answer the component gave inside
    CoOpeRace's own pre-run of 10 November (lines "CoOpeRace answer: ..." of its logs). Only tools
    that answered before the run ended are seen. The end time of a filled cell is the tool's
    median time for that verdict; it is scored where no witness is needed or that pre-run scored with it.
    Returns {property: bool [tool, task]} of the filled cells."""
    t = pd.read_csv(tsv, sep="\t", dtype=str, keep_default_na=False)
    filled = {}
    for prop, d in props.items():
        tix = {x: i for i, x in enumerate(d.tasks)}
        f = np.zeros_like(d.row)
        med = {}
        for r in t[t.prop == prop].itertuples(index=False):
            if r.task not in tix:
                continue
            j = tix[r.task]
            for part in r.answers.split(";"):
                m = _E8_ANS.match(part.strip())
                if not m or E8_NAMES.get(m.group(1)) not in d.tools:
                    continue
                a = d.ti(E8_NAMES[m.group(1)])
                if d.row[a, j]:
                    continue
                v = TRUE if m.group(2) == "true" else FALSE
                d.ans[a, j] = v
                decided = E8_RESULT_FROM.get(r.result_from) == d.tools[a] and r.status_cooperace.startswith(m.group(2))
                d.ok[a, j] = (r.cat_cooperace != "wrong") if decided else (v == d.expected[j])
                d.wit[a, j] = "witness /" in part or "witness " in part and "no witness" not in part
                need = WITNESS[(prop, VNAME[v])]
                d.conf[a, j] = d.ok[a, j] and ((decided and r.cat_cooperace == "correct") or need is None or need is False)
                pts = 2.0 if v == TRUE else 1.0
                d.score[a, j] = (pts if d.conf[a, j] else 0.0) if d.ok[a, j] else -16 * pts
                if (a, v) not in med:
                    mm = d.row[a] & (d.ans[a] == v)
                    med[(a, v)] = float(np.median(d.end[a][mm])) if mm.any() else 30.0
                d.end[a, j] = min(med[(a, v)], float(r.cpu_cooperace or 900))
                f[a, j] = True
        filled[prop] = f
    return filled
