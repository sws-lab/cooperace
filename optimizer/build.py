"""Makes the search problems, one core.Instance per property, from a table, a task list, the decisions and the time
models (class Data; the matrices and the times come from fvlib.py). Also reads what a table records about itself
(table_info), checks that table, task list and time models go together, and makes the provenance record of an output."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]               # the repository
DERIVE = ROOT / "derivations/svcomp27"                   # the decisions files and the task lists
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fvlib as L  # noqa: E402  (also puts simulator/ on the path)
from data import FALSE, NONE, TRUE, VNAME  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402



def private_path(var, name):
    """An input outside the repository, named by the environment variable `var`; unset, a path that names the
    variable (unset-VAR/name), so that reading it fails with the variable in the message."""
    v = os.environ.get(var)
    return Path(v) if v else Path(f"unset-{var}") / name


# The task lists of the pre-run: the whole freeze (3,152 cells), and the freeze without the 53 cells of the tasks that
# the sv-benchmarks merge requests !1847, !1855 and !1865 changed. The second is the default for a pre-run table.
FREEZE_FULL = Path(os.environ.get("COOPERACE_FREEZE_FULL") or DERIVE / "freeze-tasks.tsv")
FREEZE_REDUCED = Path(os.environ.get("COOPERACE_FREEZE_REDUCED") or DERIVE / "freeze-minus-open-mrs.tsv")
FREEZE = FREEZE_REDUCED
PRERUN_LISTS = (FREEZE_FULL, FREEZE_REDUCED)
# The program that exports the result tables, which is not part of this repository, records in their Parquet metadata
# what a table is, under keys with this prefix: its manifest, or its phase, limits and root, and in "exclusion" whether
# the excluded cells were left out (README.md, "Tables").
KEY_PREFIX = b"minisv_ledger_"
EXCLUSION_KEY = KEY_PREFIX + b"exclusion"
SVB = private_path("COOPERACE_SVB", "sv-benchmarks")
PROV = private_path("COOPERACE_PROVENANCE", "directories.tsv")
DECISIONS = DERIVE / "decisions-2026-11-16.json"
TOOLS = ["goblint", "sv-sanitizers", "ikos-conc", "ugemcutter", "dartagnan", "deagle", "theta"]

from impl import (COOPERACE, IMPL_CACHE, IMPL_REPO, IMPL_REV, cooperace_dir, impl_ident, impl_tree,  # noqa: E402,F401
                  sha256_file)

# The final model (fvlib.Additive, measured on the SV-COMP 2027 final run): own CPU time (factor 1), CoOpeRace's
# 10 s at the run start, the measured overrun at a cap stop. parse_models("final") selects it.
ADD_FINAL = L.Additive(c0=10.0, overrun=L.OVERRUN_FINAL, label="final: cpu + 10 s + overrun")


# ------------------------------------------------------------------ what a table is
@dataclass
class TableInfo:
    path: str
    kind: str                     # where the phase is recorded: "manifest", "metadata" (Parquet keys) or "columns" (of
                                  # the rows); "old": nowhere, the table is read as a pre-run table
    phase: str                    # "final", "pre-run", ...
    limits: str
    exclusion_mode: str           # "left out", "counted" or "unknown"
    exclusion_path: str | None
    exclusion_sha256: str | None
    cells: int                    # distinct (property, task) of the four C.*.Concurrency properties in allconc
    manifest_sha256: str | None
    manifest: dict | None = None
    mixed: list = field(default_factory=list)   # [{tool, table, manifest_sha256, phase}] rows replaced (--replace-rows)

    def line(self):
        if self.kind == "old":
            return (f"table {self.path}: no manifest and no phase metadata: treated as a pre-run table of the old kind "
                    f"(exclusion {self.exclusion_mode}, {self.cells} cells)")
        return (f"table {self.path}: phase {self.phase}, limits {self.limits}, exclusion {self.exclusion_mode}, "
                f"{self.cells} cells, manifest {self.manifest_sha256 or 'none (phase from Parquet metadata)'}")

    def record(self):
        r = {k: v for k, v in self.__dict__.items() if k != "manifest"}
        r["manifest_sha256"] = self.manifest_sha256 or "no manifest"
        return r


def table_info(table) -> TableInfo:
    import pyarrow.parquet as pq
    table = Path(table)
    meta = pq.read_schema(table / "allconc.parquet").metadata or {}
    g = lambda name: meta.get(KEY_PREFIX + name, b"").decode()  # noqa: E731
    man, msha = None, None
    if (table / "manifest.json").exists():
        msha = sha256_file(table / "manifest.json")
        man = json.loads((table / "manifest.json").read_text())
    elif g(b"manifest"):
        man = json.loads(g(b"manifest"))
        msha = g(b"manifest_sha256") or hashlib.sha256(meta[KEY_PREFIX + b"manifest"]).hexdigest()
    names = pq.read_schema(table / "allconc.parquet").names
    cols = [c for c in LIMIT_COLUMNS if c in names]       # the run limits, if the table has them per row
    df = pd.read_parquet(table / "allconc.parquet", columns=["subcat", "task"] + cols)
    df = df[df.subcat.isin(L.PROPS.values())]
    cells = int(df[["subcat", "task"]].drop_duplicates().shape[0])
    exl = g(b"exclusion")
    info = _table_info_meta(table, g, meta, man, msha, cells, exl)
    if len(cols) == len(LIMIT_COLUMNS):                   # the rows' own limits win over manifest and metadata
        lim = df[cols].drop_duplicates().sort_values(cols)
        info.phase = ",".join(sorted(set(lim.phase.astype(str))))
        info.limits = "; ".join(f"{r.phase}: {r.time_limit_s:g} s CPU, {r.mem_limit_b / 1e9:g} GB, {r.cores} cores"
                                for r in lim.itertuples()) + " (row columns)"
        if info.kind == "old":
            info.kind = "columns"
    return info


LIMIT_COLUMNS = ("phase", "time_limit_s", "mem_limit_b", "cores")


def _table_info_meta(table, g, meta, man, msha, cells, exl) -> TableInfo:
    if man is not None:
        lim = man.get("limits") or []
        phases = man.get("phases") or sorted({x.get("phase") for x in lim})
        ex = man.get("exclusion") or {}
        mode = "counted" if man.get("count_also_excluded_tasks") else ex.get("mode", "unknown")
        limits = "; ".join(f"{x.get('phase')}: {x.get('time_limit_s'):g} s CPU, {x.get('mem_limit_b', 0) / 1e9:g} GB, "
                           f"{x.get('cores')} cores" for x in lim)
        return TableInfo(str(table), "manifest", ",".join(phases), limits, mode, ex.get("path"), ex.get("sha256"),
                         cells, msha, man)
    mode = "left out" if "left out" in exl else ("counted" if exl else "unknown")
    if g(b"phase"):
        root = g(b"root")
        rootp = Path(root) if Path(root).is_absolute() else private_path("COOPERACE_LEDGER_BASE", "") / root
        ex = rootp / "excluded-tasks.tsv"
        return TableInfo(str(table), "metadata", g(b"phase"), g(b"limits"), mode,
                         str(ex) if ex.exists() else None, sha256_file(ex) if ex.exists() else None, cells, None)
    return TableInfo(str(table), "old", "pre-run", "pre-run (3 GB, 1 core; assumed)", mode, None, None, cells, None)


def is_final(info: TableInfo) -> bool:
    return "final" in info.phase.split(",")


def excluded_of(info: TableInfo) -> set | None:
    """(property, task) cells of the table's exclusion file (manifest path, or excluded-tasks.tsv of the root)."""
    if not info.exclusion_path or not Path(info.exclusion_path).exists():
        return None
    if info.exclusion_sha256 and sha256_file(info.exclusion_path) != info.exclusion_sha256:
        raise SystemExit(f"{info.exclusion_path} changed since {info.path} was exported (sha256 differs from the "
                         "manifest)")
    x = pd.read_csv(info.exclusion_path, sep="\t", dtype=str)
    return set(zip(x.property, x.task))


def manifest_task_list(info: TableInfo) -> Path:
    """The task list a manifest implies: the union of its universes minus its exclusion file (mode 'left out'),
    written once as a TSV under IMPL_CACHE/tasklists/<manifest sha256>.tsv."""
    out = IMPL_CACHE / "tasklists" / f"{info.manifest_sha256}.tsv"
    if out.exists():
        return out
    root = Path(info.manifest["root"])
    us = []
    for u in info.manifest.get("universes", []):
        f = root / u["path"]
        if sha256_file(f) != u["sha256"]:
            raise SystemExit(f"universe {f} changed since {info.path} was exported; give --freeze")
        us.append(pd.read_parquet(f))
    if not us:
        raise SystemExit(f"{info.path}: the manifest names no universe; give --freeze")
    u = pd.concat(us).drop_duplicates(["property", "task"])
    u = u[u.subcategory.isin(L.PROPS.values())]
    ex = excluded_of(info) or set()
    if info.exclusion_mode != "counted":
        u = u[[(p, t) not in ex for p, t in zip(u.property, u.task)]]
    tsv = pd.DataFrame(dict(property=u.property, task=u.task, expected_verdict=u.expected.astype(str).str.lower(),
                            subcategory=u.subcategory)).sort_values(["property", "task"])
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(f".tmp{os.getpid()}")
    tsv.to_csv(tmp, sep="\t", index=False)
    tmp.rename(out)
    return out


def resolve_freeze(table, freeze=None, info: TableInfo | None = None) -> str:
    """The task list: the given one; else, for a table with a manifest, the list its manifest implies; a final
    table without a manifest needs --freeze; any other table the reduced pre-run list (FREEZE)."""
    if freeze:
        return str(freeze)
    info = info or table_info(table)
    if info.manifest is not None:
        return str(manifest_task_list(info))
    if is_final(info):
        raise SystemExit(f"{table} is a final table without a manifest: give its task list with --freeze (e.g. "
                         "the final run's list of counted cells); the pre-run lists do not apply")
    return str(FREEZE)


# ------------------------------------------------------------------ task list and table
def default_freeze(count_also_excluded_tasks=False):
    return FREEZE_FULL if count_also_excluded_tasks else None


def add_freeze_args(ap):
    """--freeze TSV and --count-also-excluded-tasks (named as the export's option); read back with freeze_arg."""
    ap.add_argument("--freeze", help=f"task list (default: from the table's manifest; for a pre-run table without "
                                     f"one {FREEZE_REDUCED.name}, the freeze without the 53 cells of tasks of three "
                                     "sv-benchmarks MRs merged after the freeze; a final table without a manifest "
                                     "needs it)")
    ap.add_argument("--count-also-excluded-tasks", action="store_true",
                    help=f"default task list: the whole freeze ({FREEZE_FULL.name}); needs a pre-run table exported "
                         "with the same option (or without the metadata key that says so)")
    ap.add_argument("--allow-excluded-cells", action="store_true",
                    help="accept a task list with cells of the table's exclusion file (a final table exported with "
                         "--count-also-excluded-tasks still has them)")


def freeze_arg(ap, a):
    """The task list given (None: resolve_freeze decides from the table)."""
    if a.freeze and a.count_also_excluded_tasks:
        ap.error("--freeze and --count-also-excluded-tasks: give one")
    f = a.freeze or default_freeze(a.count_also_excluded_tasks)
    return str(f) if f else None


def table_leaves_out_excluded(table):
    """True if the export left out the excluded cells (the metadata key EXCLUSION_KEY says 'left out'); an export
    without the key or made with --count-also-excluded-tasks is full."""
    import pyarrow.parquet as pq
    meta = pq.read_schema(Path(table) / "allconc.parquet").metadata or {}
    return b"left out" in meta.get(EXCLUSION_KEY, b"")


def excluded_cells():
    """(property, task) cells of the whole freeze that the reduced list leaves out (53)."""
    full, red = L.freeze_universe(FREEZE_FULL), L.freeze_universe(FREEZE_REDUCED)
    return {(p, t) for p, ts in full.items() for t in ts if t not in red.get(p, ())}


def _same_file(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve() or sha256_file(a) == sha256_file(b)
    except OSError:
        return False


def check_pairing(table, U, freeze, info: TableInfo | None = None, allow_excluded_cells=False):
    """Task list and table must go together.
    - A table without the excluded cells read with a list that has them would score those cells as unanswered by
      every tool (silently under --allow-partial): refuse. A full pre-run table with the reduced list is consistent.
    - A final table is refused with the pre-run lists (freeze-tasks.tsv, freeze-minus-open-mrs.tsv).
    - A table with a phase (manifest or metadata) that still has its excluded cells: refuse a list with any of
      them unless allow_excluded_cells."""
    info = info or table_info(table)
    if is_final(info) and any(_same_file(freeze, f) for f in PRERUN_LISTS):
        raise SystemExit(f"{table} is a final table ({info.limits}), but the task list {freeze} is a pre-run list. "
                         "Give the final list with --freeze (e.g. the final run's list of counted cells)"
                         + (" or leave it out to take the manifest's" if info.manifest is not None else "") + ".")
    if info.kind != "old" and info.exclusion_mode != "left out":
        ex = excluded_of(info)
        if ex is None:
            raise SystemExit(f"{table}: phase {info.phase}, exclusion {info.exclusion_mode}, but its exclusion file is "
                             "not found; cannot check the task list against it")
        hit = sorted((p, t) for p, t in ex if t in U.get(p, ()))
        if hit and not allow_excluded_cells:
            raise SystemExit(f"{table} still has the cells of its exclusion file {info.exclusion_path}, and the task "
                             f"list {freeze} has {len(hit)} of them (e.g. {hit[0][1]} {hit[0][0]}). Restrict it with "
                             "--freeze (a list without them) or give --allow-excluded-cells to count them.")
    if not table_leaves_out_excluded(table):
        return
    ex = excluded_of(info) if info.kind != "old" else None
    hit = sorted((p, t) for p, t in (ex if ex is not None else excluded_cells()) if t in U.get(p, ()))
    if hit:
        raise SystemExit(f"{table} was exported without its excluded cells (Parquet metadata "
                         f"{EXCLUSION_KEY.decode()}), but the task list {freeze} has {len(hit)} of them (e.g. "
                         f"{hit[0][1]} {hit[0][0]}). Use the default list "
                         f"({'the manifest' if info.manifest is not None else FREEZE_REDUCED.name}) or a table "
                         "exported with --count-also-excluded-tasks.")


# ------------------------------------------------------------------ time model and phase
def check_models(info: TableInfo, models, allow=False):
    """A final table (900 s, 15 GB, 4 cores) under the pre-run conversion (slack above 1.0, pessimistic memory, or
    the robust minimum over several models), or a pre-run table under the additive final model: refused unless
    allow (--allow-model-mismatch)."""
    labels = ", ".join(m.label() for m in models)
    if is_final(info):
        bad = len(models) > 1 or any(m.add is None and (m.slack > 1.0 or m.pess) for m in models)
        what = "the pre-run conversion models (slack above 1.0, pessimistic memory, robust minimum)"
    else:
        bad = any(m.add is not None for m in models)
        what = "the additive final model"
    if bad and not allow:
        raise SystemExit(f"{info.path} is a {info.phase} table, but the models {labels} include {what}. Use "
                         f"{'--robust final (or slack 1.0)' if is_final(info) else 'a slack model'}, or give "
                         "--allow-model-mismatch if the mismatch is intended.")
    if bad:
        print(f"warning (--allow-model-mismatch): {info.phase} table under {labels}", file=sys.stderr)


def time_model_of(models):
    return [m.label() for m in models]


# ------------------------------------------------------------------ mixed sources
def mixed_table(base, replace: dict) -> Path:
    """A table directory with the base table's rows, except that the rows of each tool in replace come from the
    table replace[tool] (allconc, table/validated-concurrency.parquet, table/verified.parquet). Cached under
    IMPL_CACHE/mixed/<hash of the inputs>."""
    files = (("allconc.parquet", "tool"), ("table/validated-concurrency.parquet", "verifier"),
             ("table/verified.parquet", "tool"))
    key = hashlib.sha256(json.dumps([sha256_file(Path(base) / "allconc.parquet"),
                                     sorted((t, sha256_file(Path(x) / "allconc.parquet")) for t, x in replace.items())]
                                    ).encode()).hexdigest()[:20]
    d = IMPL_CACHE / "mixed" / key
    if (d / "done").exists():
        return d
    (d / "table").mkdir(parents=True, exist_ok=True)
    for f, col in files:
        if not (Path(base) / f).exists():
            continue
        out = pd.read_parquet(Path(base) / f)
        for t, x in replace.items():
            b = pd.read_parquet(Path(x) / f)
            out = pd.concat([out[out[col] != t], b[b[col] == t]], ignore_index=True)
        out.to_parquet(d / f, index=False)
    (d / "done").write_text(json.dumps(dict(base=str(base), replace={t: str(x) for t, x in replace.items()})) + "\n")
    return d


def parse_replace(specs) -> dict:
    """--replace-rows TOOL=TABLE (repeatable) -> {tool: table}."""
    out = {}
    for s in specs or []:
        t, _, x = s.partition("=")
        if not x or not (Path(x) / "allconc.parquet").exists():
            raise SystemExit(f"--replace-rows {s}: expected TOOL=TABLE with TABLE/allconc.parquet")
        out[t] = x
    return out


def add_data_args(ap):
    """Options of the table layer shared by the commands."""
    ap.add_argument("--allow-model-mismatch", action="store_true",
                    help="fit a final table under pre-run conversion models, or a pre-run table under --robust final")
    ap.add_argument("--replace-rows", action="append", default=[], metavar="TOOL=TABLE",
                    help="mixed sources: this tool's rows come from TABLE (recorded in the output)")


# ------------------------------------------------------------------ provenance of an output
def optimizer_revision():
    """Head of the repository and whether the tree is dirty (git log -1, git status)."""
    try:
        head = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h %s"], capture_output=True, text=True, timeout=60).stdout.strip()
        st = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True, text=True, timeout=60).stdout
        return dict(head=head, dirty=bool(st.strip()), status_lines=len(st.strip().splitlines()))
    except (OSError, subprocess.SubprocessError) as e:
        return dict(head=None, error=str(e))


def provenance(D, models=None, argv=None):
    """The identity record of an output: table and manifest, task list and its SHA-256, phase and time model,
    implementation commit, optimizer revision, command line, date."""
    rec = D.info.record()
    rec["path"] = str(Path(rec["path"]).resolve())
    return dict(table=rec, task_list=dict(path=str(Path(D.freeze).resolve()), sha256=sha256_file(D.freeze)),
                phase=D.info.phase, time_model=time_model_of(models) if models else None,
                implementation=D.impl, optimizer=optimizer_revision(),
                argv=list(sys.argv if argv is None else argv), date=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))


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
    """'1.3', '1.0,1.3,1.3p' (p: pessimistic memory) or 'final' (ADD_FINAL, for final tables)."""
    out = []
    for x in spec.split(","):
        x = x.strip()
        if x == "final":
            out.append(Model(1.0, add=ADD_FINAL))
        else:
            out.append(Model(float(x.rstrip("p")), x.endswith("p")))
    return out


class Data:
    """Matrices of a table (fvlib.matrices) with the decisions applied, and what the table is (self.info)."""

    def __init__(self, table, tools=TOOLS, decisions=DECISIONS, guards=True, lint_gate=False, cooperace=COOPERACE,
                 names_extra=None, freeze=None, svb=SVB, allow_partial=False, allow_model_mismatch=False,
                 replace=None, allow_excluded_cells=False, quiet=False):
        self.tools = list(tools)
        self.info = table_info(table)
        self.replace = dict(replace or {})
        for t, x in self.replace.items():
            xi = table_info(x)
            self.info.mixed.append(dict(tool=t, table=str(x), manifest_sha256=xi.manifest_sha256 or "no manifest",
                                        phase=xi.phase, kind=xi.kind))
        if not quiet:
            print(self.info.line(), file=sys.stderr)
            for m in self.info.mixed:
                print(f"mixed sources (--replace-rows): {m['tool']} rows from {m['table']} ({m['phase']}, "
                      f"{m['manifest_sha256']})", file=sys.stderr)
        self.allow_model_mismatch = allow_model_mismatch
        self.cooperace = cooperace_dir(cooperace)
        self.impl = impl_ident(self.cooperace)
        self.names = L.registry_names(self.cooperace, {"theta": "Theta", **(names_extra or {})})
        missing = [t for t in self.tools if t not in self.names]
        if missing:
            raise SystemExit(f"no display name for {missing}; give --name id=Display")
        dec = json.loads(Path(decisions).read_text())
        self.guards = dec["guards"] if guards else None
        self.exclude = {(p, t, L.V[v]) for p, t, v in dec.get("exclude", [])}
        self.gate = L.witness_required(self.cooperace) if lint_gate else None
        freeze = resolve_freeze(table, freeze, self.info)
        self.freeze = freeze
        U = L.freeze_universe(freeze)
        check_pairing(table, U, freeze, self.info, allow_excluded_cells)
        self.NT = {p: len(U[p]) for p in L.PROPS}
        src = mixed_table(table, self.replace) if self.replace else Path(table)
        self.src = src
        L.check_rows(Path(src) / "allconc.parquet", self.tools, U, allow_partial)
        self.P = L.matrices(src, self.tools, freeze, svb, self.guards, self.names)
        self.absent = {p: sorted(set(self.tools) - set(d.tools)) for p, d in self.P.items() if d.tools != self.tools}

    def check_models(self, models):
        check_models(self.info, models, self.allow_model_mismatch)

    def provenance(self, models=None, argv=None):
        r = provenance(self, models, argv)
        r["absent"] = self.absent
        return r

    def times(self, p, model: Model):
        return L.times(self.P[p], model.slack, model.pess, self.gate, model.nosan, additive=model.add)

    def options(self, p, trust):
        d = self.P[p]
        return {t: L.options(trust, d, t, self.exclude) for t in d.tools}

    def instance(self, p, models, trust="S", mask=None, extra_caps=None, min_cap=15.0):
        self.check_models(models)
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
        """The 5 provenance folds: {prop: group per task}, [set of groups] x 5."""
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
        st = L.emit(self.P[p], sched, self.names, self.guards)
        if self.gate is not None:                       # the fit counts on WitnessLint: the conf has to ask for it
            st["witnessLint"] = True
        return st
