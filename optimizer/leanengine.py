"""The Lean engine: core.solve's interface on the compiled Lean optimizer `fvopt`.

The instance is exported to JSON (FORMAT.md) with core's integer times (the instance's Et arrays, core.TICKS per
second), so both engines see the same integers. `fvopt solve` runs with a time limit, and its optimum, schedule and
completeness come back as a FastResult. fvopt computes the candidate caps itself, as core._cap_of_ticks does; a function
that replaces this one, as in derivations/svcomp27/gridopt.py, has no effect on it (FORMAT.md, "Instance"). It evaluates
in exact integer arithmetic. Its proofs are in lean/FirstVerdict/ExecProof/; PROOFS.md, "The Lean engine", lists them.

With a time limit, fvopt's search checks the clock at every node and stops with its best schedule so far (not
exhaustive; bound: the largest bound of a subtree left unexplored). A process that overruns the limit by 10 s is killed;
the result is then the best seed with the bound of the root.

A drop-in engine module for callers of core/fastcore (Instance, solve, evaluate, value, wrong_count re-exported).
nowrong=True solves the never-wrong objective (wrong rows penalized inside fvopt: `solveNW_correct`).
ref/max_changes run fvopt's change-limited search (`--near`, `solveNear_correct`), per process only and not with
nowrong (NotImplementedError). Build the binary with
    cd lean && lake build fvopt
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from core import (TICKS, Instance, _ub, burn_bound, caps_expressible, changes, evaluate, ticks, value,  # noqa: F401
                  wrong_count)
from fastcore import FastResult

LEAN = Path(__file__).resolve().parents[1] / "lean"
BIN = LEAN / ".lake/build/bin/fvopt"
SCRATCH = Path(tempfile.gettempdir()) / "cooperace-lean-engine"
UNIT = TICKS            # time units per second (core's ticks of 10 ns)


def _binary():
    if not BIN.exists():
        raise FileNotFoundError(f"{BIN} missing; build it: cd {LEAN} && "
                                f"lake build fvopt")
    return str(BIN)


def _int_times(inst, m, unit):
    """Times of model m in integer units, -1 for inf (no answer: runs to the cap). With unit == TICKS these are
    core's own ticks (inst.Et); otherwise seconds are rounded to the unit as core.ticks does."""
    e = np.asarray(inst.Et[m] if unit == TICKS and hasattr(inst, "Et") else np.asarray(inst.E[m], float) * unit, float)
    if np.isnan(e).any() or (e < 0).any():
        raise ValueError("times must be >= 0 and not NaN")
    fin = np.isfinite(e)
    return np.where(fin, np.round(np.where(fin, e, 0.0)), -1).astype(np.int64)


def _cap_units(c, unit):
    return int(round(float(c) * unit))


def export(inst: Instance, path, unit=UNIT):
    """Write inst as fvopt JSON (FORMAT.md)."""
    if float(inst.B) != int(inst.B) or float(inst.min_cap) != int(inst.min_cap):
        raise ValueError("budget and minimum cap must be whole seconds")
    S = np.asarray(inst.S, float)
    if (S != np.rint(S)).any():
        raise ValueError("scores must be integers")
    opts = []
    for t in inst.tools:
        opts.append([sorted(int(v) for v in acc) for acc in (inst.opts.get(t) or [])])
    d = {"format": "fvopt-1", "unitsPerSecond": unit, "budget": int(inst.B), "minCap": int(inst.min_cap),
         "tools": list(inst.tools), "nTasks": int(inst.n),
         "verdict": [np.asarray(a).astype(int).tolist() for a in inst.A],
         "time": [_int_times(inst, m, unit).tolist() for m in range(inst.M)],
         "score": np.rint(S).astype(int).tolist(), "options": opts,
         "ok": np.asarray(inst.OK, bool).tolist(),
         "extraCaps": [[_cap_units(c, unit) for c in inst.extra_caps.get(t, [])] for t in inst.tools]}
    Path(path).write_text(json.dumps(d, separators=(",", ":")))


def sched_json(inst, sched, unit=UNIT):
    return [[inst.tools.index(t), sorted(int(v) for v in acc), _cap_units(c, unit)] for t, c, acc in sched]


def ref_json(inst, ref, unit=UNIT):
    """The reference schedule of the change limit; a tool the instance does not have gets an index of its own (it
    can only count as removed)."""
    idx = {t: i for i, t in enumerate(inst.tools)}
    out = []
    for t, c, acc in ref:
        idx.setdefault(t, len(idx))
        out.append([idx[t], sorted(int(v) for v in acc), _cap_units(c, unit)])
    return out


def _from_json(inst, s, unit=UNIT):
    out = []
    for t, vs, c in s:
        acc = frozenset(vs)
        if acc not in inst.optl.get(t, []):          # the option as listed in Python (same set)
            acc = next(a for a in inst.opts[inst.tools[t]] if frozenset(a) == acc)
        c = c / unit
        out.append((inst.tools[t], float(int(c)) if c == int(c) else c, acc))
    return out


MEM_LIMIT = 6 << 30      # address-space limit of the fvopt process (bytes)


def _limit_memory():
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEM_LIMIT, MEM_LIMIT))


def run(args, time_limit=None, measure=False):
    """Run fvopt with args; returns the parsed JSON (or None on time limit) and the wall seconds. The process runs
    in its own process group, which is killed on the time limit; its address space is limited to MEM_LIMIT.
    measure: run it under /usr/bin/time and add its peak RSS (kB) to the JSON as maxRssKb."""
    import os
    import signal
    t0 = time.time()
    cmd = [_binary(), *args]
    if measure:
        cmd = ["/usr/bin/time", "-f", "FVOPT_MAXRSS_KB %M", *cmd]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                         preexec_fn=_limit_memory)
    try:
        out, err = p.communicate(timeout=time_limit)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return None, time.time() - t0
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    if p.returncode != 0:
        raise RuntimeError(f"fvopt {' '.join(args)}: exit {p.returncode}: {err.strip()[-500:]}")
    r = json.loads(out)
    if measure:
        r["maxRssKb"] = int(err.split("FVOPT_MAXRSS_KB")[-1].split()[0])
    return r, time.time() - t0


def evaluate_models(inst, sched, unit=UNIT, tmp=None):
    """Values per model of sched by the Lean evaluator."""
    with tempfile.TemporaryDirectory(dir=tmp or _tmpdir()) as d:
        export(inst, f"{d}/i.json", unit)
        Path(f"{d}/s.json").write_text(json.dumps(sched_json(inst, sched, unit)))
        r, _ = run(["eval", f"{d}/i.json", f"{d}/s.json"])
    return r


def _tmpdir():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    return str(SCRATCH)


def solve(inst: Instance, seeds=(), time_limit=600.0, nowrong=False, ref=None, max_changes=None, eps=1e-6,
          log=None, max_nodes=None, target=None, lower=None, dominance=None, engine="bb", unit=UNIT, tmp=None,
          stats=None):
    """core.solve / fastcore.solve on fvopt. engine: "bb" (verified branch and bound) or "ref" (enumeration).
    seeds: [(name, schedule)]; target, lower as in fastcore.solve. stats (dict): filled with wall, solve and read
    seconds of the Lean process. dominance is ignored: fvopt always uses cap dominance, except under a change limit."""
    if getattr(inst, "additive", False):
        raise NotImplementedError("additive time model (el0, start_cost, overrun) is implemented in core.py only")
    if max_changes is not None and (nowrong or engine != "bb"):
        raise NotImplementedError("the Lean engine's change limit: engine bb, not with nowrong")
    t0 = time.time()
    with tempfile.TemporaryDirectory(dir=tmp or _tmpdir()) as d:
        export(inst, f"{d}/i.json", unit)
        args = ["solve", f"{d}/i.json"]
        if engine == "ref":
            args.append("--ref")
        if nowrong:
            args.append("--nowrong")
        if max_nodes:
            args += ["--max-nodes", str(int(max_nodes))]
        L = [x for x in (target, lower) if x is not None]
        if L:
            args += ["--target", str(math.floor(max(L) + eps))]
        names = []
        for j, (name, s) in enumerate(seeds):
            try:
                js = sched_json(inst, s, unit)
            except (ValueError, KeyError):
                continue
            Path(f"{d}/seed{j}.json").write_text(json.dumps(js))
            args += ["--seed", f"{d}/seed{j}.json"]
            names.append((name, s))
        if max_changes is not None:
            Path(f"{d}/near.json").write_text(json.dumps(ref_json(inst, ref, unit)))
            args += ["--near", f"{d}/near.json", "--max-changes", str(int(max_changes))]
        if time_limit is not None:
            args += ["--time-limit-ms", str(int(max(0.5, time_limit - (time.time() - t0) - 0.5) * 1000))]
        r, wall = run(args, None if time_limit is None else time_limit + 10.0, measure=stats is not None)
    if stats is not None:
        stats.update(wall=time.time() - t0, proc=wall, solve=(r or {}).get("solveMs", math.nan) / 1000,
                     read=(r or {}).get("readMs", math.nan) / 1000, peak_mb=(r or {}).get("maxRssKb", math.nan) / 1024)
    near = max_changes is not None
    if r is None:       # time limit: the best seed (within the limit), the root bound
        best_v, best_s, src = (-math.inf if near and len(ref) > max_changes else 0.0), [], "empty"
        for name, s in names:
            v = value(inst, s)
            if near and changes(ref, s) > max_changes:
                continue
            if v > best_v + eps:
                best_v, best_s, src = v, s, name
        root = min(_ub(inst, m, inst.usable, np.zeros(inst.n), np.ones(inst.n, bool)) for m in range(inst.M))
        return FastResult(best_s, best_v, max(best_v, root), False, 0, time.time() - t0, src, target=target)
    sched = _from_json(inst, r["sched"], unit)
    v = float(r["value"])
    if near and not r["found"]:     # nothing within the limit found: value below every schedule's (lowV)
        v, sched = -math.inf, []
    src = "search"
    for name, s in names:
        if sched == list(s):
            src = name
    if lower is not None and v < lower - eps:
        v, sched, src = float(lower), [], "lower"
    bound = float(r["bound"])
    if near and not r["found"] and bound <= float(r["value"]):
        bound = -math.inf           # complete or not, nothing within the limit beats lowV: none exists
    return FastResult(sched, v, max(v, bound), bool(r["complete"]), int(r["nodes"]), time.time() - t0, src,
                      target=target)


class Server:
    """A long-lived `fvopt serve` process for one pool instance (one property, all tools of a pool), the analogue
    of fastcore.Prepared: the instance is exported and read once, and each call solves the restriction to a tool
    subset (the other tools get no option; candidate caps depend only on a tool's own rows).

        S = Server(pool_instance); r = S.solve(["goblint", "deagle"], seeds=..., target=..., time_limit=...)
        S.close()

    A call that overruns its time limit by 10 s kills the process group and restarts the server."""

    def __init__(self, pool: Instance, unit=UNIT, tmp=None):
        import fastcore
        self.pool, self.unit = pool, unit
        self.prep = fastcore.Prepared(pool)
        self._dir = tempfile.TemporaryDirectory(dir=tmp or _tmpdir())
        self._path = f"{self._dir.name}/i.json"
        export(pool, self._path, unit)
        self.p = None
        self._start()

    def _start(self):
        self.p = subprocess.Popen([_binary(), "serve", self._path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1, start_new_session=True,
                                  preexec_fn=_limit_memory)

    def _kill(self):
        import os
        import signal
        if self.p is not None and self.p.poll() is None:
            os.killpg(self.p.pid, signal.SIGKILL)
            self.p.wait()
        self.p = None

    def close(self):
        self._kill()
        self._dir.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def solve(self, tools, seeds=(), time_limit=600.0, nowrong=False, ref=None, max_changes=None, eps=1e-6,
              target=None, lower=None, max_nodes=None, **_):
        """solve() on the subset `tools` of the pool; same result as solve(Prepared.instance(tools), ...)."""
        import select
        if max_changes is not None:
            raise NotImplementedError("fvopt serve has no change limit (leanengine.solve has)")
        t0 = time.time()
        want = set(tools)
        idx = [i for i, t in enumerate(self.pool.tools) if t in want]
        req = {"tools": idx, "nowrong": bool(nowrong)}
        sd = []
        for name, s in seeds:
            try:
                req.setdefault("seeds", []).append(sched_json(self.pool, s, self.unit))
                sd.append((name, s))
            except (ValueError, KeyError):
                continue
        L = [x for x in (target, lower) if x is not None]
        if L:
            req["target"] = math.floor(max(L) + eps)
        if time_limit is not None:
            req["timeMs"] = int(max(0.5, time_limit - 0.2) * 1000)
        if max_nodes:
            req["maxNodes"] = int(max_nodes)
        if self.p is None or self.p.poll() is not None:
            self._start()
        self.p.stdin.write(json.dumps(req) + "\n")
        self.p.stdin.flush()
        ready, _, _ = select.select([self.p.stdout], [], [], None if time_limit is None else time_limit + 10.0)
        line = self.p.stdout.readline() if ready else ""
        if not line:
            self._kill()
            self._start()
            sub = self.prep.instance(tools)
            best_v, best_s, src = 0.0, [], "empty"
            for name, s in sd:
                v = value(sub, s)
                if v > best_v + eps:
                    best_v, best_s, src = v, s, name
            root = min(_ub(sub, m, sub.usable, np.zeros(sub.n), np.ones(sub.n, bool)) for m in range(sub.M))
            return FastResult(best_s, best_v, max(best_v, root), False, 0, time.time() - t0, src, target=target)
        r = json.loads(line)
        if "error" in r:
            raise RuntimeError(f"fvopt serve: {r['error']}")
        sched = _from_json(self.pool, r["sched"], self.unit)
        v = float(r["value"])
        src = "search"
        for name, s in sd:
            if sched == list(s):
                src = name
        if lower is not None and v < lower - eps:
            v, sched, src = float(lower), [], "lower"
        return FastResult(sched, v, max(v, float(r["bound"])), bool(r["complete"]), int(r["nodes"]),
                          time.time() - t0, src, target=target)
