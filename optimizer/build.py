"""Inputs of the optimizer: the data layer and the time model of fvlib.py (imported, not copied),
turned into core.Instance objects per property."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]               # the repository
DERIVE = ROOT / "derivations/svcomp27"                   # the decisions files
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fvlib as L  # noqa: E402  (also puts simulator/ on the path)
from data import FALSE, NONE, TRUE, VNAME  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))   # fvlib put simulator/ first; its modules must not shadow ours
import core  # noqa: E402



def private_path(var, name):
    """An input outside the repository, named by the environment variable `var`; unset, a path that names the
    variable (unset-VAR/name), so that reading it fails with the variable in the message."""
    v = os.environ.get(var)
    return Path(v) if v else Path(f"unset-{var}") / name


DATA = private_path("COOPERACE_DATA", "")                                            # tables and results, dated folders
FREEZE_FULL = private_path("COOPERACE_FREEZE_FULL", "freeze-tasks.tsv")                # the whole freeze, 3,152 cells
FREEZE_REDUCED = private_path("COOPERACE_FREEZE_REDUCED", "freeze-minus-open-mrs.tsv")  # without 53 excluded cells
FREEZE = FREEZE_REDUCED   # default, as the ledger's: the cells of tasks of open sv-benchmarks MRs count as excluded
EXCLUSION_KEY = b"minisv_ledger_exclusion"   # Parquet metadata of ledger exports since 18 November
SVB = private_path("COOPERACE_SVB", "sv-benchmarks")
PROV = private_path("COOPERACE_PROVENANCE", "directories.tsv")
DECISIONS = DERIVE / "decisions-2026-11-16.json"
TOOLS = ["goblint", "sv-sanitizers", "ikos-conc", "ugemcutter", "dartagnan", "deagle", "theta"]

from impl import (COOPERACE, IMPL_CACHE, IMPL_REPO, IMPL_REV, cooperace_dir, impl_ident, impl_tree,  # noqa: E402,F401
                  sha256_file)


def default_freeze(count_also_excluded_tasks=False):
    return FREEZE_FULL if count_also_excluded_tasks else FREEZE_REDUCED


def add_freeze_args(ap):
    """--freeze TSV and --count-also-excluded-tasks (the ledger's option name); read back with freeze_arg."""
    ap.add_argument("--freeze", help=f"task list (default: {FREEZE_REDUCED.name}, the freeze without the 53 cells "
                                     "of tasks of open sv-benchmarks MRs, which count as excluded)")
    ap.add_argument("--count-also-excluded-tasks", action="store_true",
                    help=f"default task list: the whole freeze ({FREEZE_FULL.name}); needs a table exported with "
                         "the same option (or before 18 November)")


def freeze_arg(ap, a):
    if a.freeze and a.count_also_excluded_tasks:
        ap.error("--freeze and --count-also-excluded-tasks: give one")
    return str(a.freeze or default_freeze(a.count_also_excluded_tasks))


def table_leaves_out_excluded(table):
    """True if the export left out the ledger's excluded cells (metadata minisv_ledger_exclusion says 'left out');
    an export without the key (before 18 November) or made with --count-also-excluded-tasks is full."""
    import pyarrow.parquet as pq
    meta = pq.read_schema(Path(table) / "allconc.parquet").metadata or {}
    return b"left out" in meta.get(EXCLUSION_KEY, b"")


def excluded_cells():
    """(property, task) cells of the whole freeze that the reduced list leaves out (53)."""
    full, red = L.freeze_universe(FREEZE_FULL), L.freeze_universe(FREEZE_REDUCED)
    return {(p, t) for p, ts in full.items() for t in ts if t not in red.get(p, ())}


def check_pairing(table, U, freeze):
    """A table without the excluded cells read with a list that has them would score those cells as unanswered by
    every tool (silently under --allow-partial): refuse. A full table with the reduced list is consistent."""
    if not table_leaves_out_excluded(table):
        return
    hit = sorted((p, t) for p, t in excluded_cells() if t in U.get(p, ()))
    if hit:
        raise SystemExit(f"{table} was exported without the ledger's excluded cells (Parquet metadata "
                         f"{EXCLUSION_KEY.decode()}), but the task list {freeze} has {len(hit)} of them (e.g. "
                         f"{hit[0][1]} {hit[0][0]}). Use the default list ({FREEZE_REDUCED.name}) or a table exported "
                         "with --count-also-excluded-tasks.")


@dataclass(frozen=True)
class Model:
    """One time model: fit slack, pessimistic memory, without a tool's answers (fvlib.times)."""
    slack: float = 1.3
    pess: bool = False
    nosan: str | None = None
    add: object = None          # fvlib.Additive: the additive model in place of 1 s + slack x cpu (slack unused)

    def label(self):
        base = self.add.label() if self.add is not None else f"{self.slack:g}"
        return base + (" pess" if self.pess else "") + (f" no {self.nosan}" if self.nosan else "")


def parse_models(spec: str):
    """'1.3' or '1.0,1.3,1.3p' (p: pessimistic memory)."""
    out = []
    for x in spec.split(","):
        x = x.strip()
        out.append(Model(float(x.rstrip("p")), x.endswith("p")))
    return out


class Data:
    """Matrices of a table (fvlib.matrices) with the decisions applied."""

    def __init__(self, table, tools=TOOLS, decisions=DECISIONS, guards=True, lint_gate=False, cooperace=COOPERACE,
                 names_extra=None, freeze=FREEZE, svb=SVB, allow_partial=False):
        self.tools = list(tools)
        self.cooperace = cooperace_dir(cooperace)
        self.names = L.registry_names(self.cooperace, {"theta": "Theta", **(names_extra or {})})
        missing = [t for t in self.tools if t not in self.names]
        if missing:
            raise SystemExit(f"no display name for {missing}; give --name id=Display")
        dec = json.loads(Path(decisions).read_text())
        self.guards = dec["guards"] if guards else None
        self.exclude = {(p, t, L.V[v]) for p, t, v in dec.get("exclude", [])}
        self.gate = L.witness_required(self.cooperace) if lint_gate else None
        U = L.freeze_universe(freeze)
        check_pairing(table, U, freeze)
        self.NT = {p: len(U[p]) for p in L.PROPS}
        L.check_rows(Path(table) / "allconc.parquet", self.tools, U, allow_partial)
        self.P = L.matrices(table, self.tools, freeze, svb, self.guards, self.names)

    def times(self, p, model: Model):
        return L.times(self.P[p], model.slack, model.pess, self.gate, model.nosan, additive=model.add)

    def options(self, p, trust):
        d = self.P[p]
        return {t: L.options(trust, d, t, self.exclude) for t in d.tools}

    def instance(self, p, models, trust="S", mask=None, extra_caps=None, min_cap=15.0):
        d = self.P[p]
        cols = slice(None) if mask is None else np.asarray(mask, bool)
        AE = [self.times(p, m) for m in models]
        kw = {}
        if any(m.add is not None for m in models):   # additive model: run start, per-tool start cost and overrun
            kw = dict(el0=[m.add.start() if m.add else 0.0 for m in models],
                      start_cost=[{t: m.add.at_start_of(t) for t in d.tools} if m.add else {} for m in models],
                      overrun=[{t: m.add.ov(t) for t in d.tools} if m.add else {} for m in models])
        return core.Instance(list(d.tools), [a[:, cols] for a, _ in AE], [e[:, cols] for _, e in AE],
                             d.score[:, cols], d.ok[:, cols], self.options(p, trust), min_cap=min_cap,
                             extra_caps=extra_caps or {}, **kw)

    def folds(self, provenance=PROV):
        """The 5 provenance folds of the earlier derivation script's --folds: {prop: group per task}, [set of groups] x 5."""
        pv = pd.read_csv(provenance, sep="\t", dtype=str); gmap = dict(zip(pv.directory, pv.provenance_group))
        G = {p: np.array([gmap.get(t.split("/")[1], "?") for t in d.tasks]) for p, d in self.P.items()}
        cnt = pd.Series(np.concatenate(list(G.values()))).value_counts()
        F = [set() for _ in range(5)]; load = [0] * 5
        for g, n in cnt.items():
            i = int(np.argmin(load)); F[i].add(g); load[i] += n
        return G, F

    def norm(self, raw):
        return L.norm(raw, self.NT)

    def parse(self, conf):
        return L.parse(conf, self.names)

    def emit(self, p, sched):
        return L.emit(self.P[p], sched, self.names, self.guards)
