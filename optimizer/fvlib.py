"""The first-verdict model of the optimizer: the matrices of a table with the guards applied, the time models, an
evaluator, and the conversion between schedules and confs. build.py makes the search problems from it.

Model: a schedule of a property is a sequence of tools, each with a CPU cap (one tool per phase) and the set of its
verdicts that are accepted. The first accepted verdict ends the run and is delivered with the deciding tool's own
witness. A verdict that is not accepted ends that tool, and the schedule goes on. A tool stopped by its cap or by the
budget (870 s) gives no verdict. The score of a delivered verdict is that of the deciding tool's own row in the table:
points only if the validators confirmed its witness or none is needed, the penalty if the verdict is wrong. With the
lint gate, a verdict that needs a witness (conf/witnesses.json) is not accepted if WitnessLint rejected the witness
(validated-concurrency.parquet).

Time of a row: 1 s + slack x its CPU time, or the additive model (`Additive`). A row without data (--allow-partial) and,
with pessimistic memory, an out-of-memory row run to the cap without an answer.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parent                                       # the repository; data.py is in this directory
sys.path[:0] = [str(HERE), str(REPO / "simulator")]
from data import FALSE, NONE, TRUE, VNAME, apply_guards, load  # noqa: E402
import simulate as S  # noqa: E402

PROPS = S.PROPS
B = 870.0
MIN_CAP = 15.0
OVERHEAD = 1.0
V = {"true": TRUE, "false": FALSE}


# ------------------------------------------------------------------ inputs
def registry_names(cooperace: Path, extra: dict) -> dict:
    """fm-tools id -> display name, from src/cooperace/components.py in `cooperace`, plus --name id=Display."""
    src = (Path(cooperace) / "src/cooperace/components.py").read_text()
    names = {i: n for n, i in re.findall(r'ComponentSpec\(\s*"([^"]+)",\s*"[^"]+",\s*"([^"]+)"', src)}
    names.update(extra)
    return names


def witness_required(cooperace: Path) -> set:
    """{(prop, verdict code)} where conf/witnesses.json requires a witness."""
    w = json.loads((Path(cooperace) / "conf/witnesses.json").read_text())["properties"]
    return {(p, V[v]) for p, d in w.items() for v, x in d.items() if x and x.get("required")}


def freeze_universe(freeze) -> dict:
    return S.load_universe(freeze)


def check_rows(allconc, tools, U, allow_partial) -> dict:
    """Missing rows per tool and property; raises unless allow_partial."""
    df = pd.read_parquet(allconc, columns=["tool", "subcat", "task", "status"])
    miss, absent, invalid = {}, [], {}
    for t in tools:
        x = df[df.tool == t]
        for p, sub in PROPS.items():
            y = x[x.subcat == sub]
            have = set(y.task)
            n = sum(1 for k in U[p] if k not in have)
            if 0 < n < len(U[p]):                         # no row at all: the tool does not enter that property
                miss[(t, p)] = n
            elif n == len(U[p]):
                absent.append(f"{t} {p}")
            k = int((y.task.isin(list(U[p])) & y.status.astype(str).str.contains("invalid task")).sum())
            if k:
                invalid[(t, p)] = k
    if absent:
        print(f"tools with no row in a whole property, not available there: {', '.join(absent)}", file=sys.stderr)
    if invalid:
        msg = "; ".join(f"{t} {p}: {n}" for (t, p), n in sorted(invalid.items()))
        if not allow_partial:
            raise SystemExit(f"rows with status 'invalid task' on cells of the task list (cells the organizers did "
                             f"not score; restrict the list with --freeze): {msg}\n(--allow-partial reads them as "
                             "unanswered)")
        print(f"warning (--allow-partial): rows 'invalid task' on the task list: {msg}", file=sys.stderr)
    if miss:
        msg = "; ".join(f"{t} {p}: {n} of {len(U[p])} tasks without a row" for (t, p), n in sorted(miss.items()))
        if not allow_partial:
            raise SystemExit(f"tools without rows for part of the frozen set: {msg}\n"
                             "(--allow-partial runs them to their cap without an answer on those tasks)")
        print(f"warning (--allow-partial): {msg}", file=sys.stderr)
    return miss


def calls(svb, tasks, funcs) -> dict:
    """{task: the functions of `funcs` that its program calls}, empty for a program that cannot be read."""
    found = {t: S.called_functions(Path(svb), t, set(funcs)) for t in tasks}
    unread = sum(c is None for c in found.values())
    if unread:
        print(f"warning: {unread} of {len(found)} programs cannot be read below {svb} (COOPERACE_SVB; needs PyYAML): "
              "no guard is applied to them", file=sys.stderr)
    return {t: c or set() for t, c in found.items()}


def matrices(table: Path, tools, freeze, svb, guards: dict | None, names: dict) -> dict:
    """{prop: Prop} for the tools, with guards, OOM mask and lint outcome.
    guards: {prop: {"Display" or "Display:verdict": [functions]}} or None."""
    allconc = Path(table) / "allconc.parquet"
    P = load(list(tools), allconc=allconc, freeze=freeze)
    for p, d in P.items():                               # a tool with no row in a property does not enter it
        if d.tools != list(tools):
            print(f"note: {p}: no rows, not used there: {sorted(set(tools) - set(d.tools))}", file=sys.stderr)
    if guards:
        inv = {n: i for i, n in names.items()}
        allf = {f for g in guards.values() for fs in g.values() for f in fs}
        C = calls(svb, sorted({t for d in P.values() for t in d.tasks}), allf)
        for p, d in P.items():
            g = {}
            for k, fs in guards.get(p, {}).items():
                n, _, v = k.partition(":")
                g[(inv.get(n, n), V[v] if v else None)] = fs
            P[p] = apply_guards(d, g, C)
    df = pd.read_parquet(allconc, columns=["tool", "subcat", "task", "status"])
    oom = df[df.status.astype(str).str.contains("OUT OF MEMORY|out of memory", regex=True)]
    vf = Path(table) / "table/validated-concurrency.parquet"
    lint = {}
    if vf.exists():
        w = pd.read_parquet(vf, columns=["validator", "verifier", "subcategory", "task", "status"])
        w = w[w.validator == "witnesslint"]
        if w.duplicated(["verifier", "subcategory", "task"]).any():   # the map is keyed without the witness kind
            raise SystemExit(f"{vf}: more than one WitnessLint row per (verifier, subcategory, task); key it by kind")
        lint = {(r.verifier, r.subcategory, r.task): r.status == "done" for r in w.itertuples()}
    for p, d in P.items():
        s = set(zip(oom[oom.subcat == PROPS[p]].tool, oom[oom.subcat == PROPS[p]].task))
        d.oom = np.array([[(t, k) in s for k in d.tasks] for t in d.tools])
        d.lint_reject = np.array([[lint.get((t, PROPS[p], k)) is False for k in d.tasks] for t in d.tools])
        d.has_lint = np.array([any((t, PROPS[p], k) in lint for k in d.tasks) for t in d.tools])
    return P


# ------------------------------------------------------------------ model
class Additive:
    """Optional additive time model (measured on the SV-COMP 2027 final run), in place of 1 s + slack x cpu.
    A component's time is the CPU time of its row as it is. The run pays c0 at its start (CoOpeRace's own CPU time), and
    a component stopped at its cap costs cap + overrun[tool]. CoOpeRace also asks ULTIMATE GemCutter for its version
    (components.ComponentRunner.probe_versions). This costs `probe`, at the start of the run (probe_at="start", as in
    the submitted version; `probe` stays 0 if c0 contains it) or when `probe_tool` starts (probe_at="gemcutter").
    Caps are compared with the component's own CPU time; c0, overruns and the probe count only against the budget B."""

    def __init__(self, c0=10.0, overrun=None, probe=0.0, probe_at="start", probe_tool="ugemcutter",
                 overrun_default=0.6, label=None):
        assert probe_at in ("start", "gemcutter")
        self.c0, self.overrun, self.probe, self.probe_at = float(c0), dict(overrun or {}), float(probe), probe_at
        self.probe_tool, self.overrun_default, self._label = probe_tool, float(overrun_default), label

    def start(self):
        """Run time before the first component."""
        return self.c0 + (self.probe if self.probe_at == "start" else 0.0)

    def ov(self, tool):
        return self.overrun.get(tool, self.overrun_default)

    def at_start_of(self, tool):
        """Cost paid when `tool` starts (the version probe, with probe_at="gemcutter")."""
        return self.probe if (self.probe_at == "gemcutter" and tool == self.probe_tool) else 0.0

    def label(self):
        return self._label or f"add c0={self.c0:g} probe={self.probe:g}@{self.probe_at}"

    def __repr__(self):
        return f"Additive({self.label()})"


# medians of cpu - cap at a cap stop in the SV-COMP 2027 final run
OVERRUN_FINAL = {"goblint": 0.63, "iekke": 0.58, "deagle": 0.60, "dartagnan": 0.31, "ugemcutter": 0.89,
                 "saf": 0.77, "theta": 1.14}


def times(d, slack, pess=False, gate: set | None = None, nosan_tool: str | None = None, additive=None):
    """(answers, end times) under the slack model; pess: OOM rows run to the cap without an answer;
    gate: required (prop, verdict) set, lint-rejected verdicts there are not accepted; nosan_tool: its answers removed.
    additive (Additive): times are the own CPU, slack and OVERHEAD unused; pass the same object to evaluate."""
    if additive is not None:
        e = d.end.astype(float).copy()
    else:
        e = np.where(np.isfinite(d.end) & (d.end > 0), OVERHEAD + slack * d.end, d.end)
    a = d.ans.copy()
    if pess:
        e = np.where(d.oom, np.inf, e); a = np.where(d.oom, NONE, a)
    if gate:
        req = np.zeros_like(a, bool)
        for v in (TRUE, FALSE):
            if (d.name, v) in gate:
                req |= a == v
        a = np.where(req & d.lint_reject, NONE, a)
    if nosan_tool and nosan_tool in d.tools:
        a[d.tools.index(nosan_tool)] = NONE
    return a, e


def evaluate(d, sched, A, E, mask=None, detail=False, additive=None):
    """sched: [(tool, cap, frozenset(verdicts))] in run order. additive (Additive): the run starts at additive.start(),
    a started tool first pays additive.at_start_of(tool), a tool stopped at its cap costs cap + additive.ov(tool)."""
    n = d.n
    el = np.zeros(n); dec = np.zeros(n, bool); who = np.full(n, -1); pts = np.zeros(n)
    if additive is not None:
        el = el + additive.start()
    for t, cap, acc in sched:
        i = d.ti(t)
        act = ~dec & (el < B)
        e = E[i]
        if additive is not None:
            el = el + np.where(act, additive.at_start_of(t), 0.0)
        ok = act & np.isin(A[i], list(acc)) & (e <= cap) & (el + e <= B)
        pts[ok] = d.score[i][ok]; who[ok] = i; dec |= ok
        took = np.minimum(e, cap)
        if additive is not None:
            took = np.where(e > cap, cap + additive.ov(t), e)
        el = el + np.where(act & ~ok, took, 0.0)
    m = np.ones(n, bool) if mask is None else mask
    if detail:
        return float(pts[m].sum()), dict(pts=pts, who=who, el=np.minimum(el, B))
    return float(pts[m].sum())


def options(trust, d, t, exclude):
    i = d.ti(t)
    has = {v for v in (TRUE, FALSE) if (d.ans[i] == v).any()}
    if trust == "S" and any((d.name, t, v) in exclude for v in has):
        return []
    has = {v for v in has if (d.name, t, v) not in exclude}
    if not has:
        return []
    full = frozenset(has)
    return [full] if trust == "S" else [frozenset([v]) for v in has] + ([full] if len(has) == 2 else [])


def grid(d, t, A, E):
    i = d.ti(t)
    ts = E[i][(A[i] != NONE) & np.isfinite(E[i]) & (E[i] <= B)]
    g = {B}
    if len(ts):
        for q in np.linspace(0.1, 1, 10):
            g.add(float(min(B, max(MIN_CAP, np.ceil(np.quantile(ts, q) + 0.5)))))
        g.add(float(max(MIN_CAP, np.ceil(ts.max() + 0.5))) if ts.max() + 0.5 <= B else B)
    return sorted(g)


def optimize(d, tools, trust, exclude, A, E, mask=None, rounds=60):
    """Local search: insert / change cap / change entries / remove / move, best improvement first."""
    tools = [t for t in tools if t in d.tools and options(trust, d, t, exclude)]
    G = {t: grid(d, t, A, E) for t in tools}
    f = lambda s: evaluate(d, s, A, E, mask=mask)  # noqa: E731
    cur, best = [], 0.0
    for _ in range(rounds):
        cands = []
        used = {t for t, _, _ in cur}
        for t in tools:
            if t in used:
                continue
            for pos in range(len(cur) + 1):
                for cap in G[t]:
                    for acc in options(trust, d, t, exclude):
                        cands.append(cur[:pos] + [(t, cap, acc)] + cur[pos:])
        for j, (t, cap, acc) in enumerate(cur):
            for c2 in G[t]:
                if c2 != cap:
                    cands.append(cur[:j] + [(t, c2, acc)] + cur[j + 1:])
            for a2 in options(trust, d, t, exclude):
                if a2 != acc:
                    cands.append(cur[:j] + [(t, cap, a2)] + cur[j + 1:])
            cands.append(cur[:j] + cur[j + 1:])
            rest = cur[:j] + cur[j + 1:]
            for pos in range(len(rest) + 1):
                if pos != j:
                    cands.append(rest[:pos] + [cur[j]] + rest[pos:])
        vals = [f(c) for c in cands]
        k = int(np.argmax(vals)) if vals else -1
        if k < 0 or vals[k] <= best + 1e-9:
            break
        cur, best = cands[k], vals[k]
    return cur, best


def norm(raw: dict, ntask: dict) -> float:
    avg = sum(ntask.values()) / len(ntask)
    return sum(raw[p] / ntask[p] for p in raw) * avg


# ------------------------------------------------------------------ output
def emit(d, sched, names, guards):
    phases, caps = [], {}
    for t, cap, _ in sched:
        n = names[t]
        if cap < B - 1:
            caps[n] = int(np.ceil(cap))
            phases.append({"tools": [n], "wallTimeLimit": int(np.ceil(cap) * 1.5 + 15)})
        else:
            phases.append([n])
    ents = [names[t] if acc == frozenset([TRUE, FALSE]) else f"{names[t]}:{VNAME[next(iter(acc))]}" for t, _, acc in sched]
    st = {"firstVerdict": True, "phases": phases, "cpuTimeLimits": caps,
          "memoryLimits": {e.split(":")[0]: "90%" for e in ents}, "runCpuTimeBudget": int(B), "answers": [ents]}
    if guards:
        acc = {names[t]: a for t, _, a in sched}
        g = {k: fs for k, fs in guards.get(d.name, {}).items()
             if k.split(":")[0] in acc and (":" not in k or V[k.split(":")[1]] in acc[k.split(":")[0]])}
        if g:
            st["ignoreIfCalls"] = g
    return st


def parse(conf, names):
    inv = {n: i for i, n in names.items()}
    out = {}
    for p, st in conf["properties"].items():
        acc = {}
        for e in st["answers"][0]:
            n, _, v = e.partition(":")
            acc[inv.get(n, n)] = frozenset([TRUE, FALSE]) if not v else frozenset([V[v]])
        out[p] = [(inv.get(n, n), float(st["cpuTimeLimits"].get(n, B)), acc[inv.get(n, n)])
                  for n in ((ph["tools"] if isinstance(ph, dict) else ph)[0] for ph in st["phases"])]
    return out


def set_cap(conf, prop, name, cap):
    c = json.loads(json.dumps(conf)); st = c["properties"][prop]
    if cap >= B:
        st["cpuTimeLimits"].pop(name, None)
        st["phases"] = [[name] if isinstance(ph, dict) and ph["tools"] == [name] else ph for ph in st["phases"]]
    else:
        st["cpuTimeLimits"][name] = int(cap)
        st["phases"] = [{"tools": [name], "wallTimeLimit": int(int(cap) * 1.5 + 15)}
                        if (ph == [name] or (isinstance(ph, dict) and ph["tools"] == [name])) else ph for ph in st["phases"]]
    return c


def old_format(conf):
    """The first-verdict conf in the bracket mode, for simulate.py: one bracket per tool in run order, no witness from
    another tool. simulate.py has no lint gate and takes the CPU times as they are, without the 1 s and the slack."""
    c = json.loads(json.dumps(conf))
    for st in c["properties"].values():
        ents = st["answers"][0]; st.pop("firstVerdict"); st.pop("witnessLint", None)
        order = [(ph["tools"] if isinstance(ph, dict) else ph)[0] for ph in st["phases"]]
        st["answers"] = [[e for e in ents if e.split(":")[0] == t] for t in order]
        st["witnesses"] = []
    return c
