"""The results tables, the cost model and the exact search of the measurements (../data/README.md).

A run of a schedule costs C0 seconds at its start and D seconds per step on top of the component's own CPU time; the
run's budget is 870 s. The optimizer's search (../../optimizer) takes this as it is, with every time shifted by D and
the budget lowered by C0. Caps lie on a grid of 5 s, the least cap is 15 s. An answer counts only if the schedule
accepts it, WitnessLint accepts its witness where one is required, and CoOpeRace does not skip the component on the
program (the guards).
"""
from __future__ import annotations

import csv
import io
import math
import sys
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

PAPER = Path(__file__).resolve().parents[1]
REPO = PAPER.parent                                                        # the repository, for its optimizer
DATA = PAPER / "data"
sys.path.insert(0, str(REPO / "optimizer"))
import core  # noqa: E402
import fastcore  # noqa: E402
import fvlib as L  # noqa: E402
import optimize as O  # noqa: E402
from data import FALSE, NONE, PROPS, TRUE, VNAME, apply_guards, load  # noqa: E402

RUN, C0, D, GRID, LEAST = 870.0, 10.0, 1.0, 5, 15.0
BUDGET = RUN - C0
CATEGORY = "category"
ACCEPTED = {"true": frozenset([TRUE]), "true,false": frozenset([TRUE, FALSE])}


def tsv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


POOL = [c["key"] for c in tsv(DATA / "components.tsv")]


# ------------------------------------------------------------------ the tables
class Table:
    """The components' rows as one matrix per property (P), guards and the witness check applied."""

    def __init__(self, rows, cells, rejected, without_wrong=False):
        """rows: DataFrame tool, property, task, expected, category, status, cputime, score. cells: DataFrame
        property, task, expected_verdict. rejected: {(tool, property, task)} whose required witness WitnessLint
        rejects. without_wrong: every wrong verdict becomes no verdict at the same CPU time."""
        answer = rows.status.str.replace(r"^unconfirmed \((.*)\)$", r"\1", regex=True)
        parquet = io.BytesIO()
        pd.DataFrame(dict(tool=rows.tool, subcat=rows.property.map(PROPS), task=rows.task, status=answer,
                          cat=rows.category, expected=rows.expected, cpu=pd.to_numeric(rows.cputime),
                          score=pd.to_numeric(rows.score))).to_parquet(parquet, index=False)
        self.P = load(POOL, allconc=parquet, freeze=io.StringIO(cells.to_csv(sep="\t", index=False)))
        calls = {r["task"]: set(r["calls"].split(",")) for r in tsv(DATA / "guarded-calls.tsv")}
        guards = tsv(DATA / "guards.tsv")
        for p, d in self.P.items():
            skip = {(g["component"], TRUE if g["verdicts"] == "true" else None): g["functions"].split(",")
                    for g in guards if g["property"] == p}
            d = self.P[p] = apply_guards(d, skip, calls)
            d.accepted = np.where([[(t, p, x) in rejected for x in d.tasks] for t in d.tools], NONE, d.ans)
            if without_wrong:
                hit = (d.score < 0) & (d.ans != NONE)
                d.ans, d.accepted = np.where(hit, NONE, d.ans), np.where(hit, NONE, d.accepted)
                d.score = np.where(hit, 0.0, d.score)
        self.cells = {p: d.n for p, d in self.P.items()}
        mean = sum(self.cells.values()) / len(self.cells)
        self.weight = {p: mean / n for p, n in self.cells.items()}           # normalized points per raw point
        self.whole = {p: self.instance(p) for p in self.P}

    def times(self, p, run=RUN):
        """(accepted answers, times); with a run budget below 870 s an answer after it is cut off."""
        d = self.P[p]
        late = d.end > run
        return np.where(late, NONE, d.accepted), np.where(late, run, d.end) + D

    def instance(self, p, players=None, run=RUN, train=None):
        """The search problem of property p for some components, a run budget and a selection of the cells."""
        d = self.P[p]
        cols = slice(None) if train is None else train
        A, E = self.times(p, run)
        options = {t: L.options("S", d, t, set()) for t in d.tools if players is None or t in players}
        return core.Instance(list(d.tools), [A[:, cols]], [E[:, cols]], d.score[:, cols], d.ok[:, cols], options,
                             B=run - C0, min_cap=LEAST + D)

    def replay(self, p, schedule):
        """Per cell of p: points, index of the deciding component (-1: none), time used before it."""
        return core.evaluate(self.whole[p], schedule, detail=True)[1]

    def points(self, p, schedule, cells=None):
        x = self.replay(p, schedule)["pts"]
        return float(x.sum() if cells is None else x[cells].sum())

    def wrong(self, p, schedule, cells=None):
        """The wrong verdicts the schedule delivers."""
        d, who = self.P[p], self.replay(p, schedule)["who"]
        return [dict(prop=p, task=d.tasks[j], tool=d.tools[w], answer=VNAME[int(d.accepted[w, j])],
                     points=float(d.score[w, j]))
                for j, w in enumerate(who) if w >= 0 and not d.ok[w, j] and (cells is None or cells[j])]

    def normalized(self, raw):
        """{property: normalized points} and the category's sum."""
        out = {p: raw.get(p, 0.0) * w for p, w in self.weight.items()}
        out[CATEGORY] = sum(out.values())
        return out


def final_rows():
    """The components' final results; Goblint's rows are those of the archive that CoOpeRace bundles."""
    a = pd.read_csv(DATA / "final-concurrency.tsv.gz", sep="\t", dtype=str, keep_default_na=False)
    g = pd.read_csv(DATA / "goblint-bundled.tsv", sep="\t", dtype=str, keep_default_na=False)
    return pd.concat([a[a.tool.isin(POOL) & (a.tool != "goblint")], g], ignore_index=True)


def final_table(without_wrong=False):
    rows = final_rows()
    cells = rows[["property", "task"]].assign(expected_verdict=rows.expected.str.split("(").str[0]).drop_duplicates()
    rejected = {(r["tool"], r["property"], r["task"]) for r in tsv(DATA / "lint-rejected.tsv")}
    return Table(rows, cells, rejected, without_wrong)


# ------------------------------------------------------------------ schedules
def _grid_cap(t, B=core.B, min_cap=LEAST):
    """The least cap on the grid that admits an answer at time t (in the search's ticks), or the budget, which stands
    for no cap."""
    c = max(min_cap, -(-int(t) // core.TICKS))
    c = math.ceil((c - D) / GRID) * GRID + D
    return B if c >= B - 1 else float(c)


core._cap_of_ticks = _grid_cap


def fit(table, p, players=None, run=RUN, train=None, engine="fastcore", tie="low"):
    """(the best schedule, the search's result). Of the schedules that decide every cell alike, it is the one with the
    lowest caps, or with tie="high" the highest."""
    inst = table.instance(p, players, run, train)
    r = {"fastcore": fastcore, "core": core}[engine].solve(inst, time_limit=600.0)
    assert r.exhaustive, f"{p}: the search did not finish"
    schedule = O.canonical(inst, r.sched, tie)
    assert abs(core.value(inst, schedule) - r.value) < 1e-6
    return schedule, r


def submitted():
    """The submitted schedule per property, in the search's seconds."""
    return {p: [(s["component"], float(s["cap"]) + D, ACCEPTED[s["accepted"]])
                for s in tsv(DATA / "submitted-schedule.tsv") if s["property"] == p] for p in PROPS}


def caps(schedule, budget=BUDGET):
    """[(component, cap in the conf or None, accepted verdicts)]"""
    return [(t, int(math.ceil(c) - D) if c < budget - 1 else None, a) for t, c, a in schedule]


def text(schedule, budget=BUDGET):
    return ", ".join(f"{t} {'uncapped' if c is None else c}" + ("" if len(a) == 2 else f" {VNAME[next(iter(a))]}")
                     for t, c, a in caps(schedule, budget))


# ------------------------------------------------------------------ jobs and files
def run_jobs(f, jobs, workers):
    """[f(job)] in the order of the jobs, computed by forked processes, which share the caller's tables."""
    with get_context("fork").Pool(workers) as pool:
        return pool.map(f, jobs, chunksize=1)


def write(rows, out, name, columns=None):
    Path(out).mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(Path(out) / name, sep="\t", index=False)
    print(f"wrote {Path(out) / name}", file=sys.stderr)


def rounded(points):
    return {k: round(v, 2) for k, v in points.items()}
