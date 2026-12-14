"""Simulate a CoOpeRace conf on the per-task results of the SV-COMP 2027 pre-run.

    python simulate.py CONF.json PRERUN_DIR [--svb SV_BENCHMARKS] [--out per-task.tsv] [--legacy]

CONF.json is a CoOpeRace conf in the format of conf/svcomp27.json (tool display names,
phases, cpuTimeLimits, memoryLimits, runCpuTimeBudget, answers, witnesses, ignoreIfCalls).
PRERUN_DIR holds table/verified.parquet (the pre-run table export); a parquet file also works.

Model (the approximations of an earlier pre-run prediction script, not part of this repository, kept):
* A component's answer, post-validation score, witness and CPU time are those of its own
  pre-run entry (same version, options, witness and validators as inside CoOpeRace).
* CPU time is the run's total over all processes; the k tools running in a phase consume it
  at equal rates (a tool's own CPU time advances by dt while the run's advances by k*dt).
  A tool answers iff its pre-run CPU time is within its cpuTimeLimits cap; else it ends at the cap.
* Phases, brackets and stop rules 1-2 of conf/README.md are modelled exactly: a bracket decides
  once no tool with an entry in a higher bracket (rule 1) and no tool with the other verdict in
  the same bracket (rule 2) can still answer. A contradiction scores 0.
* runCpuTimeBudget B (if below the run limit L = 900 s): at B every tool is stopped and the
  answers so far are printed. If the run reaches L first (no budget, or B >= L) it is a TIMEOUT.
* Witness (conf semantics, default): once decided with verdict v, the witness comes from the
  first tool of `witnesses` with an entry for v (any bracket) that answered v and wrote a
  witness (pre-run witness_status not missing/invalid), else the first such tool of the deciding
  bracket by display name. Rule 3 keeps a tool running (or starts it in its phase) while it could
  supply a witness that comes earlier. The predicted score is the supplier's pre-run score; where
  the witness table gives no witness (no-data-race and valid-memsafety `true`) the deciding tool's.
  A required witness that no tool supplies prints `unknown` (0).
  `--legacy` reproduces that earlier script: no rule 3, supplier only among the deciding bracket.
* ignoreIfCalls: applied only with --svb (sv-benchmarks checkout; the task's input file is
  grepped with CoOpeRace's own call regex). Without --svb the guards are not applied (noted).
* memoryLimits: not modelled unless --run-memory-gb X: then a tool whose pre-run peak memory
  exceeds its limit (percentage of X, or bytes) gives no answer (it is killed at its pre-run time).
Not modelled: phase wallTimeLimit (tools waiting without CPU), JVM start-up and memory contention,
version differences between the bundled and the pre-run components, Goblint's
exp.region-offsets=false inside CoOpeRace, witness format checks beyond missing/invalid.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import pandas as pd

PROPS = {"no-data-race": "C.no-data-race.Concurrency", "unreach-call": "C.unreach-call.Concurrency",
         "no-overflow": "C.no-overflow.Concurrency", "valid-memsafety": "C.valid-memsafety.Concurrency"}
# conf display name (src/cooperace/components.py) -> fm-tools id (pre-run `tool`)
DISPLAY2ID = {"Goblint": "goblint", "Deagle": "deagle", "Dartagnan": "dartagnan", "sv-sanitizers": "sv-sanitizers",
              "ULTIMATE Automizer": "uautomizer", "ULTIMATE GemCutter": "ugemcutter", "ULTIMATE Taipan": "utaipan",
              "nacpa": "nacpa", "CPAchecker": "cpachecker", "iekke": "iekke", "RacerF": "racerf", "IKOS-ConC": "ikos-conc",
              # not CoOpeRace components (yet); for what-if confs
              "Theta": "theta", "SymbolicTheta": "symbolictheta", "ESBMC-kind": "esbmc-kind", "ESBMC-incr": "esbmc-incr",
              "Bubaak": "bubaak", "Mopsa": "mopsa", "SAF": "saf", "Chyra": "chyra", "VeriPick": "veripick",
              "Symbiotic": "symbiotic", "Thorn": "thorn", "EmergenTheta": "emergentheta", "Moirae": "moirae"}
ID2DISPLAY = {v: k for k, v in DISPLAY2ID.items()}
BUNDLED = ["goblint", "sv-sanitizers", "ugemcutter", "dartagnan", "deagle", "ikos-conc"]
# conf/witnesses.json (default mode): does a witness count for (property, verdict), is it required
WITNESS = {("no-data-race", "true"): None, ("no-data-race", "false"): True,
           ("unreach-call", "true"): True, ("unreach-call", "false"): True,
           ("no-overflow", "true"): True, ("no-overflow", "false"): True,
           ("valid-memsafety", "true"): None, ("valid-memsafety", "false"): False}
RUN_LIMIT = 900.0
EPS = 1e-9


def tool_id(name: str) -> str:
    return DISPLAY2ID.get(name, name)


def display(tid: str) -> str:
    return ID2DISPLAY.get(tid, tid)


# ------------------------------------------------------------------ conf
def parse_strategy(s: dict) -> dict:
    """A conf strategy with fm-tools ids: phases [[ids]], caps, mem, budget, answers [[(id, v)]],
    witnesses [ids], ignore {(id, v): [funcs]}."""
    phases = [[tool_id(t) for t in (ph["tools"] if isinstance(ph, dict) else ph)] for ph in s["phases"]]
    answers = []
    for br in s["answers"]:
        b = []
        for e in br:
            name, _, v = e.rpartition(":") if e.endswith((":true", ":false")) else (e, "", "")
            b += [(tool_id(name), v)] if v else [(tool_id(name), "true"), (tool_id(name), "false")]
        answers.append(b)
    ignore = {}
    for k, funcs in s.get("ignoreIfCalls", {}).items():
        name, _, v = k.rpartition(":") if k.endswith((":true", ":false")) else (k, "", "")
        for e in ([(tool_id(name), v)] if v else [(tool_id(name), "true"), (tool_id(name), "false")]):
            ignore.setdefault(e, []).extend(funcs)
    return {"phases": phases,
            "caps": {tool_id(k): float(v) for k, v in s.get("cpuTimeLimits", {}).items()},
            "mem": {tool_id(k): v for k, v in s.get("memoryLimits", {}).items()},
            "budget": s.get("runCpuTimeBudget"),
            "answers": answers,
            "witnesses": [tool_id(t) for t in s.get("witnesses", [])],
            "ignore": ignore}


def load_conf(path) -> dict:
    conf = json.loads(Path(path).read_text())
    return {p: parse_strategy(s) for p, s in conf["properties"].items()}


def guarded(st: dict, called: set) -> tuple[dict | None, list]:
    """config.guarded: drop the entries whose ignoreIfCalls functions the task calls."""
    dropped = [e for e, fs in st["ignore"].items() if called & set(fs)]
    if not dropped:
        return st, []
    answers = [b for b in ([e for e in br if e not in dropped] for br in st["answers"]) if b]
    if not answers:
        return None, dropped
    keep = {t for br in answers for t, _ in br}
    return dict(st, answers=answers, phases=[p for p in ([t for t in ph if t in keep] for ph in st["phases"]) if p],
                witnesses=[t for t in st["witnesses"] if t in keep]), dropped


CALL_FUNCS_CACHE: dict = {}


def called_functions(svb: Path, task: str, names: set) -> set | None:
    """CoOpeRace's config.called_functions on the task's program file; None if not readable."""
    if task not in CALL_FUNCS_CACHE:
        try:
            import yaml
            y = yaml.safe_load(open(svb / task))
            f = y["input_files"]
            f = f if isinstance(f, str) else f[0]
            CALL_FUNCS_CACHE[task] = open(os.path.join(os.path.dirname(svb / task), f), errors="replace").read()
        except Exception:
            CALL_FUNCS_CACHE[task] = None
    text = CALL_FUNCS_CACHE[task]
    if text is None:
        return None
    return {n for n in names if re.search(r"(?:^|[;{}=(,!&|?:)])\s*(?:return\s+)?" + re.escape(n) + r"\s*\(", text)}


# ------------------------------------------------------------------ data
COLS = ["tool", "subcategory", "task", "expected_verdict", "answer_kind", "answer_correct", "score", "cputime_s",
        "memory_B", "result_category", "witness_status", "status"]


def load_table(path) -> pd.DataFrame:
    p = Path(path)
    f = p if p.suffix == ".parquet" else p / "table" / "verified.parquet"
    d = pd.read_parquet(f, columns=COLS)
    return d[d.subcategory.isin(PROPS.values())].copy()


VERDICT_RE = re.compile(r"(true|false(?:\([\w-]+\))?)")


def verdict_of(status) -> str | None:
    m = VERDICT_RE.search(status) if isinstance(status, str) else None
    return m.group(1) if m else None


def rescore(answer_full: str | None, kind: str | None, old_exp: str, new_exp: str, old_score: float) -> tuple[float, bool]:
    """A tool's score when the task's expected verdict changed since its pre-run: unchanged where its
    correctness is unchanged; the penalty where it became wrong; 0 (never validated) where it became right."""
    if new_exp == "false" and old_exp.startswith("false("):
        new_exp = old_exp  # the universe gives no sub-property: keep the pre-run's
    if kind is None or old_exp == new_exp:
        return old_score, False
    def ok(e):
        return (answer_full or kind) == e if kind == "false" and e.startswith("false(") else e.startswith(kind)
    if ok(old_exp) == ok(new_exp):
        return old_score, True
    return ((-32.0 if kind == "true" else -16.0) if not ok(new_exp) else 0.0), True


def per_task_records(d: pd.DataFrame, prop: str, universe: dict | None = None) -> tuple[list, dict, dict]:
    """tasks, expected verdict per task, and {task: {tool: (answer, score, cpu, wit_ok, mem)}}.
    With `universe` ({task: expected verdict}, e.g. the final-run freeze), the tasks are those of the
    universe and scores are corrected where the expected verdict changed (see rescore)."""
    x = d[d.subcategory == PROPS[prop]]
    pre_exp = x.groupby("task").expected_verdict.first().to_dict()
    if universe is None:
        tasks, exp = sorted(pre_exp), pre_exp
    else:
        tasks, exp = sorted(universe), universe
        x = x[x.task.isin(universe)]
    rec: dict = {t: {} for t in tasks}
    for r in x.itertuples(index=False):
        a = r.answer_kind if isinstance(r.answer_kind, str) else None
        wit = r.witness_status not in ("missing", "invalid")
        sc = float(r.score) if r.score == r.score else 0.0
        if universe is not None:
            sc, _ = rescore(verdict_of(r.status), a, r.expected_verdict, exp[r.task], sc)
        rec[r.task][r.tool] = (a, sc, float(r.cputime_s) if r.cputime_s == r.cputime_s else 0.0, wit,
                               float(r.memory_B) if r.memory_B == r.memory_B else 0.0)
    changed = {t for t in tasks if t in pre_exp and pre_exp[t].split("(")[0] != exp[t].split("(")[0]}
    exp = {t: (pre_exp[t] if t in pre_exp and exp[t] == "false" and pre_exp[t].startswith("false(") else exp[t]) for t in tasks}
    return tasks, exp, rec, changed


def load_universe(path) -> dict:
    """freeze-tasks.tsv (property, task, expected_verdict, subcategory) -> {prop: {task: expected}}."""
    u = pd.read_csv(path, sep="\t", dtype=str)
    u["expected_verdict"] = u.expected_verdict.str.strip().str.replace("True", "true").str.replace("False", "false")
    return {p: dict(zip(g.task, g.expected_verdict)) for p, g in u.groupby("property")}


# ------------------------------------------------------------------ one run
def mem_limit_bytes(v, run_mem_bytes):
    if isinstance(v, str) and v.endswith("%"):
        return float(v[:-1]) / 100 * run_mem_bytes
    return float(v)


def run_task(st: dict, prop: str, rec: dict, *, legacy=False, budget=None, run_limit=RUN_LIMIT, run_mem_gb=None):
    """Simulate one CoOpeRace run. rec: {tool: (answer, score, cpu, wit_ok, mem)}.
    Returns a dict: answer, bracket, deciders, supplier, score, cputime, end."""
    phases = st["phases"]
    tools = [t for ph in phases for t in dict.fromkeys(ph)]
    tools = list(dict.fromkeys(tools))
    entries = [(bi, t, v) for bi, br in enumerate(st["answers"]) for t, v in br]
    has_entry = {(t, v) for _, t, v in entries}
    budget = st["budget"] if budget is None else budget
    budget = float(budget) if budget else None
    limit = min(budget, run_limit) if budget and budget < run_limit else run_limit
    budget_fires = bool(budget and budget < run_limit)
    need = {}
    for t in tools:
        a, s, c, w, m = rec.get(t, (None, 0.0, 0.0, False, 0.0))
        cap = st["caps"].get(t, 1e18)
        if run_mem_gb and t in st["mem"] and m > mem_limit_bytes(st["mem"][t], run_mem_gb * 1e9):
            a = None
        need[t] = (c, a) if c <= cap else (cap, None)
    used = {t: 0.0 for t in tools}
    finished: dict = {}          # tool -> answer (None: unknown, limit, stopped)
    stopped: set = set()
    G = 0.0

    def decision(final=False):
        for bi in range(len(st["answers"])):
            got = [(t, finished[t]) for (b2, t, v) in entries
                   if b2 == bi and finished.get(t) is not None and finished[t] == v]
            if not got:
                continue
            verdicts = {a for _, a in got}
            if not final:
                if any(b2 < bi and t not in finished for (b2, t, v) in entries):
                    return None                                   # rule 1
                if any(b2 == bi and t not in finished and v not in verdicts for (b2, t, v) in entries):
                    return ("wait", bi, got)                       # rule 2
            if len(verdicts) > 1:
                return ("contradiction", bi, got)
            return (verdicts.pop(), bi, got)
        return None

    def order(dec):
        v, bi, got = dec
        bracket_tools = sorted({t for (b2, t, vv) in entries if b2 == bi and vv == v}, key=display)
        return [t for t in dict.fromkeys(st["witnesses"] + bracket_tools)]

    def supplier(dec):
        v, bi, got = dec
        if legacy:
            agreeing = [t for t, _ in got]
            for w in st["witnesses"]:
                if w in agreeing:
                    return w
            return sorted(agreeing)[0]
        for t in order(dec):
            if (t, v) in has_entry and finished.get(t) == v and rec.get(t, (None, 0, 0, False))[3]:
                return t
        return None

    def kept(dec):
        """rule 3: tools that could still supply a witness that comes before the current one."""
        if legacy or WITNESS[(prop, dec[0])] is None:
            return set()
        cur = supplier(dec)
        o = order(dec)
        lim = o.index(cur) if cur in o else len(o)
        return {t for t in o[:lim] if (t, dec[0]) in has_entry and t not in finished}

    result = None
    end = "done"
    pi = 0
    while pi < len(phases):
        ph = phases[pi]
        nxt = set(phases[pi + 1]) if pi + 1 < len(phases) else set()
        running = [t for t in ph if t not in finished]
        if not running or all(t in nxt for t in running):
            pi += 1
            continue
        rem = {t: need[t][0] - used[t] for t in running}
        step = max(0.0, min(rem.values()))
        k = len(running)
        if G + step * k > limit + EPS:
            G = limit
            end = "budget" if budget_fires else "timeout"
            break
        G += step * k
        for t in running:
            used[t] += step
            if need[t][0] - used[t] <= EPS:
                finished[t] = need[t][1]
        if result is None:
            dec = decision()
            if dec is not None and dec[0] != "wait":
                result = dec
        if result is not None:
            if result[0] == "contradiction":
                break
            keep = kept(result)
            for t in tools:
                if t not in finished and t not in keep:
                    finished[t] = None
                    stopped.add(t)
            if not keep:
                break
    if result is None:
        if end == "timeout":
            return dict(answer="TIMEOUT", bracket=None, deciders="", supplier="", score=0.0, cputime=G, end=end)
        result = decision(final=True)
    elif end == "timeout":
        return dict(answer="TIMEOUT", bracket=result[1], deciders=",".join(t for t, _ in result[2]), supplier="",
                    score=0.0, cputime=G, end=end)
    if result is None:
        return dict(answer="unknown", bracket=None, deciders="", supplier="", score=0.0, cputime=G, end=end)
    v, bi, got = result
    deciders = ",".join(t for t, _ in got)
    if v == "contradiction":
        return dict(answer="contradiction", bracket=bi, deciders=deciders, supplier="", score=0.0, cputime=G, end=end)
    w = WITNESS[(prop, v)]
    sup = supplier(result)
    if w is None:
        s = rec[sorted([t for t, _ in got], key=lambda t: (st["witnesses"].index(t) if t in st["witnesses"] else 99, t))[0]][1]
        sup_out = ""
    elif sup is None:
        if w:  # required, none written: CoOpeRace prints unknown
            return dict(answer="unknown(no witness)", bracket=bi, deciders=deciders, supplier="", score=0.0, cputime=G, end=end)
        s = rec.get(got[0][0], (None, 0.0))[1]
        sup_out = ""
    else:
        s = rec.get(sup, (None, 0.0))[1]
        sup_out = sup
    return dict(answer=v, bracket=bi, deciders=deciders, supplier=sup_out, score=s, cputime=G, end=end)


# ------------------------------------------------------------------ whole conf
def simulate(conf: dict, d: pd.DataFrame, *, legacy=False, svb=None, budget=None, run_limit=RUN_LIMIT,
             run_mem_gb=None, tasks=None, props=None, universe=None) -> pd.DataFrame:
    """Per-task predictions for every property of `conf` (dict prop -> parsed strategy).
    `universe` ({prop: {task: expected}}) restricts/extends the tasks to that set; column
    `coverage` is full/partial/none: how many of the strategy's tools have a pre-run row."""
    rows = []
    for prop in (props or PROPS):
        if prop not in conf or (universe is not None and prop not in universe):
            continue
        st0 = conf[prop]
        ts, exp, rec, changed = per_task_records(d, prop, None if universe is None else universe.get(prop, {}))
        stools = {t for ph in st0["phases"] for t in ph}
        guard_funcs = {f for fs in st0["ignore"].values() for f in fs}
        for task in ts:
            if tasks is not None and (prop, task) not in tasks:
                continue
            st, dropped, note = st0, [], ""
            if guard_funcs:
                if svb is None:
                    note = "guards not applied (no --svb)"
                else:
                    called = called_functions(Path(svb), task, guard_funcs)
                    if called is None:
                        note = "guards not applied (task file unreadable)"
                    else:
                        st, dropped = guarded(st0, called)
            if st is None:
                r = dict(answer="unknown", bracket=None, deciders="", supplier="", score=0.0, cputime=0.0, end="all-ignored")
            else:
                r = run_task(st, prop, rec[task], legacy=legacy, budget=budget, run_limit=run_limit, run_mem_gb=run_mem_gb)
            e = exp[task]
            if r["answer"] in ("true", "false"):
                ok = e.startswith(r["answer"])
                if ok and r["answer"] == "false" and prop == "valid-memsafety" and r["score"] < 0:
                    ok = False  # wrong sub-property
                cat = ("correct" if r["score"] > 0 else "correct-unconfirmed") if ok else "wrong"
            else:
                cat = "unknown" if r["answer"].startswith("unknown") else "error"
            have = len(stools & set(rec[task]))
            cov = "full" if have == len(stools) else "none" if have == 0 else "partial"
            rows.append(dict(prop=prop, task=task, expected=e, **r, category=cat, coverage=cov,
                             verdict_changed=task in changed,
                             ignored=",".join(f"{t}:{v}" for t, v in dropped), note=note))
    return pd.DataFrame(rows)


def task_counts(d: pd.DataFrame) -> dict:
    return {p: d[d.subcategory == s].task.nunique() for p, s in PROPS.items()}


def summarize(P: pd.DataFrame, N: dict) -> dict:
    """Raw score per property, normalized C.Concurrency score (Σ score_p/N_p × mean N_p), wrong count.
    With a coverage column: also the score on fully covered tasks, extrapolated to N_p
    (raw_full × N_p / n_full), and the counts of partially and not covered tasks."""
    props = [p for p in PROPS if (P.prop == p).any()]
    avg = sum(N.values()) / len(N)
    raw = {p: float(P[P.prop == p].score.sum()) for p in props}
    out = dict(raw=raw, raw_sum=sum(raw.values()), normalized=sum(raw[p] / N[p] for p in raw) * avg,
               wrong=int((P.category == "wrong").sum()),
               wrong_by_prop={p: int(((P.prop == p) & (P.category == "wrong")).sum()) for p in props},
               categories=P.category.value_counts().to_dict(), cputime_h=float(P.cputime.sum() / 3600), N=N)
    if "coverage" in P:
        full = P[P.coverage == "full"]
        nf = {p: int((full.prop == p).sum()) for p in props}
        rf = {p: float(full[full.prop == p].score.sum()) for p in props}
        ext = {p: (rf[p] * N[p] / nf[p] if nf[p] else 0.0) for p in props}
        out.update(n_full=nf, raw_full=rf, extrapolated=ext,
                   normalized_extrapolated=sum(ext[p] / N[p] for p in props) * avg,
                   n_partial={p: int(((P.prop == p) & (P.coverage == "partial")).sum()) for p in props},
                   n_none={p: int(((P.prop == p) & (P.coverage == "none")).sum()) for p in props},
                   n_verdict_changed=int(P.verdict_changed.sum()))
    return out


def exposure(conf: dict, d: pd.DataFrame, N: dict, universe=None) -> dict:
    """Per property: the trusted entries' wrong pre-run answers (whether or not a higher bracket
    shadows them in the simulation) and their normalized penalty (penalty × mean N / N_p)."""
    avg = sum(N.values()) / len(N)
    out = {}
    for prop, st in conf.items():
        x = d[d.subcategory == PROPS[prop]]
        if universe is not None:
            x = x[x.task.isin(universe.get(prop, {}))]
        ent = {(t, v) for br in st["answers"] for t, v in br}
        m = pd.Series([(t, a) in ent for t, a in zip(x.tool, x.answer_kind)], index=x.index)
        w = x[(x.answer_correct == False) & m]  # noqa: E712
        out[prop] = dict(wrong=len(w), tasks=w.task.nunique(), by={f"{t}:{a}": int(n) for (t, a), n in w.groupby(["tool", "answer_kind"]).size().items()},
                         penalty_norm=float(w.score.sum()) * avg / N[prop], point_value=avg / N[prop])
    return out


def fmt_summary(name: str, s: dict) -> str:
    r = s["raw"]
    line = (f"{name}: " + " ".join(f"{p} {r.get(p, 0):.0f}" for p in PROPS)
            + f" | raw {s['raw_sum']:.0f} | C.Concurrency {s['normalized']:.0f} | wrong {s['wrong']} {s['wrong_by_prop']}"
            + f" | {s['categories']} | CPU {s['cputime_h']:.0f} h")
    if "extrapolated" in s and any(s["n_partial"].values()) | any(s["n_none"].values()):
        line += ("\n    coverage (full/partial/none of N): " + " ".join(
            f"{p} {s['n_full'][p]}/{s['n_partial'][p]}/{s['n_none'][p]} of {s['N'][p]}" for p in s["n_full"])
            + "\n    extrapolated from full coverage: " + " ".join(f"{p} {v:.0f}" for p, v in s["extrapolated"].items())
            + f" | C.Concurrency {s['normalized_extrapolated']:.0f} (N mean {sum(s['N'].values())/len(s['N']):.0f});"
            + f" expected verdict changed on {s['n_verdict_changed']} tasks")
    return line


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("conf")
    ap.add_argument("prerun", help="pre-run table export dir (with table/verified.parquet) or a verified.parquet")
    ap.add_argument("--svb", help="sv-benchmarks checkout for ignoreIfCalls")
    ap.add_argument("--legacy", action="store_true", help="the earlier prediction script's semantics (no rule 3, deciding-bracket witness)")
    ap.add_argument("--budget", type=float, help="override runCpuTimeBudget (0: none)")
    ap.add_argument("--run-memory-gb", type=float, help="model memoryLimits against this run memory limit")
    ap.add_argument("--tasks", help="task universe, e.g. the final-run freeze (TSV: property, task, expected_verdict)")
    ap.add_argument("--out", help="write the per-task table (TSV)")
    a = ap.parse_args(argv)
    d = load_table(a.prerun)
    U = load_universe(a.tasks) if a.tasks else None
    P = simulate(load_conf(a.conf), d, legacy=a.legacy, svb=a.svb, budget=a.budget, run_mem_gb=a.run_memory_gb, universe=U)
    if a.out:
        P.to_csv(a.out, sep="\t", index=False)
    s = summarize(P, {p: len(U[p]) for p in PROPS} if U else task_counts(d))
    print(fmt_summary(Path(a.conf).name, s))
    dec = P[P.score > 0].assign(by=lambda x: x.supplier.where(x.supplier != "", x.deciders.str.split(",").str[0]))
    print("points by witness/deciding tool:", {p: dec[dec.prop == p].groupby("by").score.sum().to_dict() for p in PROPS})
    if (P.note != "").any():
        print("note:", P.note[P.note != ""].value_counts().to_dict())
    print("ends:", P.end.value_counts().to_dict())


if __name__ == "__main__":
    main()
