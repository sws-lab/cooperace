"""Conf candidates for the final submission on a ledger table (see README.md).

    python -I cands.py optimum NAME --tools a,b,.. --decisions dec16|readmit --table T --out DIR   # exact optimum + folds
    python -I cands.py report --table T --out DIR [--optima DIR] [--variants DIR [--built-confs DIR]]   # all candidates

Model, objective and gate: those of the exact optimizer (optimizer/, imported, not copied):
fvlib's first-verdict model, trust S, guards on, lint gate on (the witness table conf/witnesses.json of the
CoOpeRace files build.COOPERACE: this checkout, or a commit with --cooperace), robust objective = per property the minimum over slack 1.0, 1.3 and 1.3 with
pessimistic memory. Scores are normalized C.Concurrency points.

Candidates:
- fixed confs (fv-theta, fv-noesbmc, fv-readmit): scored as they are; their held-out score at fixed positions is
  their fitted score.
- minimal edits of a base conf (a tool inserted at its best position, cap and verdicts with nothing else moved;
  optionally sv-sanitizers removed first, or afterwards where it does not score): chosen on the whole table for
  the fitted row, and per fold on the other four folds for the held-out row ("fixed positions": everything of the
  base conf stays where it is, only the edit is re-chosen).
- exact optima of a tool set (optimize.fit, engine fast): fitted on the whole table, and re-fitted per fold for
  the held-out row.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

OPT = Path(__file__).resolve().parents[2] / "optimizer"
sys.path.insert(0, str(OPT))
import optimize as O  # noqa: E402  (imports build, core, fastcore, fvout in the optimizer's order)
import build as Bd  # noqa: E402
import core  # noqa: E402
import fvout as R  # noqa: E402
from build import L, VNAME  # noqa: E402

HERE = Path(__file__).resolve().parent
W = Bd.DATA   # the data tree (dated folders): COOPERACE_DATA
ALL8 = ["goblint", "sv-sanitizers", "ikos-conc", "ugemcutter", "dartagnan", "deagle", "theta", "saf"]
SEVEN = ALL8[:7]
ALL = ALL8 + ["iekke"]
# Primary task list: the freeze without the tasks disputed by open sv-benchmarks MRs (3,099 cells), treated as
# excluded; FULL is the whole freeze (3,152 cells), reported only as "counting excluded tasks".
REDUCED = HERE / "freeze-minus-open-mrs.tsv"
FULL = Bd.FREEZE_FULL
FREEZE = REDUCED
DEC = {"dec16": HERE / "decisions-2026-11-16.json", "readmit": HERE / "decisions-readmit.json"}
MODELS = Bd.parse_models("1.0,1.3,1.3p")
NAMES = {"saf": "SAF"}
CONFS = {"fv-theta": W / "2026-11-16/conf/build/fv-theta.json",
         "fv-noesbmc": W / "2026-11-17/conf-noesbmc/fv-noesbmc.json",
         "fv-readmit": W / "2026-11-17/conf-waits/fv-readmit.json"}
TIME_LIMIT = 600.0


EXTRA_PROV = {}  # added to the provenance record by wrappers (gridopt.py: the cap grid)
DATA_KW = {}     # build.Data options from the command line (--allow-model-mismatch, --replace-rows, --cooperace, ...)


def data(table, tools=ALL, dec="readmit", freeze=None):
    """freeze None: FREEZE if set, else the table's (build.resolve_freeze: the manifest's, or the reduced pre-run
    list for a pre-run table)."""
    f = freeze or FREEZE
    return Bd.Data(table, tools, DEC[dec], True, True, DATA_KW.get("cooperace", Bd.COOPERACE), NAMES,
                   str(f) if f else None, **{k: v for k, v in DATA_KW.items() if k != "cooperace"})


def without_witness(D, tool):
    """A copy of D in which tool's verdicts that need a witness (conf/witnesses.json) are no answer: the model of a
    component whose registry entry names no witness files (CoOpeRace ignores such a verdict and goes on)."""
    import copy
    D2 = copy.copy(D); D2.P = {}
    req = L.witness_required(D.cooperace)
    for p, d in D.P.items():
        d2 = copy.copy(d); d2.ans = d.ans.copy()
        if tool in d.tools:
            i = d.tools.index(tool)
            for v in (L.V["true"], L.V["false"]):
                if (p, v) in req:
                    d2.ans[i] = np.where(d2.ans[i] == v, 0, d2.ans[i])
        D2.P[p] = d2
    return D2


def sched_json(s):
    return {p: [[t, c, sorted(VNAME[int(v)] for v in a)] for t, c, a in x] for p, x in s.items()}


def sched_unjson(j):
    return {p: [(t, float(c), frozenset(L.V[v] for v in a)) for t, c, a in x] for p, x in j.items()}


def sched_str(D, s):
    return {p: R.sched_str(D, x) for p, x in s.items()}


# ------------------------------------------------------------------ scoring
def evaluate(D, s):
    """Fitted scores on the whole table, wrong answers delivered in any of the three models."""
    raw = {m.label(): R.score(D, s, m) for m in MODELS + [Bd.Model(1.5)]}
    rob = {p: min(raw[m.label()][p] for m in MODELS) for p in D.P}
    wrong = sorted(set().union(*(R.wrong(D, s, m) for m in MODELS)))
    return dict(s10=R.norm(D, raw["1"]), s13=R.norm(D, raw["1.3"]), s13p=R.norm(D, raw["1.3 pess"]),
                s15=R.norm(D, raw["1.5"]), robust=R.norm(D, rob), raw10=raw["1"], wrong=wrong)


def heldout(D, scheds):
    """scheds: one schedule dict per fold (fitted without that fold). Score on the fold, summed."""
    G, F = D.folds()
    tot = {x: {p: 0.0 for p in D.P} for x in (1.0, 1.3)}
    wrong = []
    for k, fg in enumerate(F):
        test = {p: np.isin(G[p], list(fg)) for p in D.P}
        for x in (1.0, 1.3):
            r = R.score(D, scheds[k], Bd.Model(x), mask=test)
            for p in D.P:
                tot[x][p] += r[p]
        for p, d in D.P.items():
            A, E = D.times(p, Bd.Model(1.0))
            _, det = L.evaluate(d, scheds[k][p], A, E, detail=True)
            wrong += [f"fold {k} {p}:{d.tasks[j]} {VNAME[int(A[w, j])]} by {d.tools[w]}"
                      for j, w in enumerate(det["who"]) if w >= 0 and test[p][j] and not d.ok[w, j]]
    return dict(h10=R.norm(D, tot[1.0]), h13=R.norm(D, tot[1.3]), hwrong=wrong)


def masks(D):
    """[None] (whole table) + per fold the training mask {prop: bool}."""
    G, F = D.folds()
    return [None] + [{p: ~np.isin(G[p], list(fg)) for p in D.P} for fg in F]


# ------------------------------------------------------------------ minimal edits
def _inst(D, p, mask):
    return D.instance(p, MODELS, "S", mask=None if mask is None else mask[p])


STRESS = Bd.Model(2.0)   # tie-break only: a timing margin beyond the fitted models


def insert_best(D, p, base, tool, mask):
    """base with tool inserted at the position, cap and verdicts of highest robust value on the mask; base if no
    insertion gains. Ties: the higher score at slack 2.0 (more timing margin), then the earliest position, then the
    lowest cap."""
    if any(t == tool for t, _, _ in base):
        return base
    inst = _inst(D, p, mask)
    i = inst.tools.index(tool)
    if i not in inst.usable:
        return base
    stress = D.instance(p, [STRESS], "S", mask=None if mask is None else mask[p])
    v0 = core.value(inst, base)
    best, key = base, (v0 + 1e-9, float("inf"))
    for pos in range(len(base) + 1):
        for c in inst.caps[i]:
            for acc in inst.optl[i]:
                s = base[:pos] + [(tool, float(c), acc)] + base[pos:]
                v = core.value(inst, s)
                if v < key[0] - 1e-9 or (v <= v0 + 1e-9):
                    continue
                w = core.value(stress, s)
                if v > key[0] + 1e-9 or w > key[1] + 1e-9:
                    best, key = s, (v, w)
    return best


def drop_if_free(D, p, s, tool, mask):
    """s without tool if that does not lower the robust value on the mask."""
    if not any(t == tool for t, _, _ in s):
        return s
    inst = _inst(D, p, mask)
    s2 = [x for x in s if x[0] != tool]
    return s2 if core.value(inst, s2) >= core.value(inst, s) - 1e-9 else s


def without(s, tool):
    return {p: [x for x in v if x[0] != tool] for p, v in s.items()}


def edit(D, base, steps, mask):
    """steps: [(op, tool, props or None)], op in insert / drop / drop-if-free."""
    s = {p: list(v) for p, v in base.items()}
    for op, tool, props in steps:
        for p in (props or list(D.P)):
            if op == "insert":
                s[p] = insert_best(D, p, s[p], tool, mask)
            elif op == "drop":
                s[p] = [x for x in s[p] if x[0] != tool]
            elif op == "drop-if-free":
                s[p] = drop_if_free(D, p, s[p], tool, mask)
    return s


EDITS = {   # name: (base conf, steps)
    "readmit-edit": ("fv-noesbmc", [("insert", "dartagnan", ["valid-memsafety"]),
                                    ("insert", "sv-sanitizers", ["no-overflow"])]),
}
for b in ("fv-noesbmc", "fv-readmit"):
    EDITS[f"{b} +SAF -svs"] = (b, [("drop", "sv-sanitizers", None), ("insert", "saf", None)])
    EDITS[f"{b} +SAF"] = (b, [("insert", "saf", None)])
    EDITS[f"{b} +SAF, svs where it scores"] = (b, [("insert", "saf", None), ("drop-if-free", "sv-sanitizers", None)])
    EDITS[f"{b} +SAF in no-overflow"] = (b, [("insert", "saf", ["no-overflow"])])
    EDITS[f"{b} +iekke"] = (b, [("insert", "iekke", None)])
    EDITS[f"{b} +iekke -Deagle"] = (b, [("drop", "deagle", None), ("insert", "iekke", None)])
    EDITS[f"{b} +SAF +iekke -svs"] = (b, [("drop", "sv-sanitizers", None), ("insert", "saf", None),
                                          ("insert", "iekke", None)])
    EDITS[f"{b} +SAF in no-overflow +iekke"] = (b, [("insert", "saf", ["no-overflow"]), ("insert", "iekke", None)])

# The build variants (CoOpeRace conf/svcomp27-<name>.json, make svcomp CONF_VARIANT=<name>): name -> candidate.
# fv-final-nosaf is the fixed conf fv-noesbmc; the others are minimal edits, re-chosen on the table given.
VARIANTS = {"fv-final-nosaf": "fv-noesbmc",
            "fv-final-saf": "fv-noesbmc +SAF in no-overflow",
            "fv-final-saf-readmit": "fv-readmit +SAF in no-overflow",
            "fv-final-saf-iekke": "fv-noesbmc +SAF in no-overflow +iekke",
            "fv-final-saf-readmit-iekke": "fv-readmit +SAF in no-overflow +iekke"}


# ------------------------------------------------------------------ exact optima
def optimum(table, tools, dec, out):
    D = data(table, tools, dec)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    D.check_models(MODELS)
    res = {"provenance": {**D.provenance(MODELS), **EXTRA_PROV}, "tools": tools, "decisions": dec, "time_limit": TIME_LIMIT,
           "freeze": str(D.freeze), "fits": []}
    print(f"[{out.name}] task list {D.freeze}, models {', '.join(m.label() for m in MODELS)}, implementation "
          f"{D.impl['commit'] or D.impl['source']}", file=sys.stderr, flush=True)
    for k, m in enumerate(masks(D)):
        t0 = time.time()
        r = O.fit(D, MODELS, trust="S", time_limit=TIME_LIMIT, mask=m, min_cap=15.0, engine="fast",
                  log=lambda s, k=k: print(f"[{out.name} fit {k}] {s}", file=sys.stderr, flush=True))
        s = {p: r[p][0] for p in D.P}
        res["fits"].append(dict(fold=None if k == 0 else k - 1, sched=sched_json(s), seconds=round(time.time() - t0, 1),
                                cert={p: dict(value=r[p][1].value, bound=r[p][1].bound, exhaustive=r[p][1].exhaustive,
                                              other_caps_could_add_at_most=core.burn_bound(r[p][2]))
                                      for p in D.P}))
        if k == 0:
            (out / "conf.json").write_text(json.dumps({"properties": {p: D.emit(p, s[p]) for p in D.P}}, indent=2) + "\n")
        (out / "fits.json").write_text(json.dumps(res, indent=1) + "\n")
    (out / "done").write_text("ok\n")


# ------------------------------------------------------------------ report
def deciders(D, s):
    out = {}
    for p, d in D.P.items():
        A, E = D.times(p, Bd.Model(1.0))
        out[p] = L.evaluate(d, s[p], A, E, detail=True)[1]["who"]
    return out


DFULL = None     # set by report(): the same data on the whole freeze


def row(D, name, kind, fitted, folds, ref=None):
    e = evaluate(D, fitted)
    ef = evaluate(DFULL, fitted) if DFULL is not None else None
    uses_iekke = any(t == "iekke" for v in fitted.values() for t, _, _ in v)
    nw = evaluate(without_witness(D, "iekke"), fitted) if uses_iekke else None
    h = heldout(D, folds)
    moved = None
    if ref is not None:
        a, b = deciders(D, fitted), deciders(D, ref)
        moved = int(sum((a[p] != b[p]).sum() for p in D.P))
    return dict(candidate=name, kind=kind, **{k: v for k, v in e.items() if k not in ("raw10", "wrong")},
                wrong=len(e["wrong"]), h10=h["h10"], h13=h["h13"], hwrong=len(h["hwrong"]), moved=moved,
                iekke_no_witness_robust=nw["robust"] if nw else None,
                full_s10=ef["s10"] if ef else None, full_robust=ef["robust"] if ef else None,
                full_wrong=len(ef["wrong"]) if ef else None, full_wrong_list="; ".join(ef["wrong"]) if ef else "",
                raw10=" / ".join(f"{e['raw10'][p]:.0f}" for p in D.P), wrong_list="; ".join(e["wrong"]),
                hwrong_list="; ".join(h["hwrong"]))


def dependence(D, s):
    """Per tool: normalized points it decides at slack 1.0, and the loss if its answers vanished (it still runs
    to its caps), at 1.0 and robust."""
    out = []
    base = R.norm(D, R.score(D, s, Bd.Model(1.0)))
    rb = evaluate(D, s)["robust"]
    for t in sorted({x[0] for v in s.values() for x in v}):
        dec = {}
        for p, d in D.P.items():
            A, E = D.times(p, Bd.Model(1.0))
            _, det = L.evaluate(d, s[p], A, E, detail=True)
            dec[p] = float(det["pts"][det["who"] == d.ti(t)].sum()) if t in d.tools else 0.0
        lost10 = base - R.norm(D, R.score(D, s, Bd.Model(1.0, False, t)))
        rob = {p: min(L.evaluate(d, s[p], *L.times(d, m.slack, m.pess, D.gate, t)) for m in MODELS)
               for p, d in D.P.items()}
        out.append(dict(tool=t, decided10=R.norm(D, dec), loss10=round(lost10, 1), loss_robust=round(rb - R.norm(D, rob), 1)))
    return out


def exposure(D, s):
    """Per accepted entry: wrong answers of an accepted verdict on the table (whatever the timing) and those
    delivered in any fitted model, with their tasks."""
    out = []
    deliv = set().union(*(R.wrong(D, s, m) for m in MODELS))
    for p, d in D.P.items():
        A, _ = D.times(p, Bd.Model(1.0))
        for t, c, acc in s[p]:
            i = d.ti(t)
            j = np.where(np.isin(A[i], list(acc)) & ~d.ok[i] & (A[i] != 0))[0]
            dl = [x for x in deliv if x.startswith(f"{p}:") and f" by {t} " in x]
            out.append(dict(property=p, entry=f"{D.names[t]}" + ("" if len(acc) == 2 else f":{VNAME[next(iter(acc))]}"),
                            cap=c, accepted_wrong=len(j), delivered_wrong=len(dl),
                            tasks="; ".join(d.tasks[k] for k in j)))
    return out


def final(D, fdir, out, write_reference=False):
    """The recommended confs of fdir (fv-final-*.json): score, wrong answers, accepted wrong verdicts per entry,
    dependence per tool; compared with fdir/reference.json (the numbers of the day they were chosen)."""
    import pandas as pd
    fdir = Path(fdir)
    ref = json.loads((fdir / "reference.json").read_text()) if (fdir / "reference.json").exists() else {}
    now, ok = {}, True
    for f in sorted(fdir.glob("fv-final-*.json")):
        s = D.parse(json.loads(f.read_text()))
        e = evaluate(D, s)
        now[f.stem] = {k: e[k] for k in ("s10", "s13", "s13p", "robust", "wrong")}
        X = pd.DataFrame(exposure(D, s)); X.to_csv(Path(out) / f"{f.stem}.entries.tsv", sep="\t", index=False)
        P = pd.DataFrame(dependence(D, s)); P.to_csv(Path(out) / f"{f.stem}.dependence.tsv", sep="\t", index=False)
        r = ref.get(f.stem)
        print(f"\n== {f.stem}: robust {e['robust']} (1.0 {e['s10']}, 1.3 {e['s13']}, pess 1.3 {e['s13p']}), "
              f"wrong delivered {len(e['wrong'])}" + (f"; on the reference table robust {r['robust']}, wrong {len(r['wrong'])}"
                                                       if r else ""))
        for w in e["wrong"]:
            print(f"   WRONG delivered: {w}" + ("" if r and w in r["wrong"] else "   <- new"))
        print("   points per tool (decided at slack 1.0; lost if its answers vanished, at 1.0 and robust):")
        print("   " + P.to_string(index=False).replace("\n", "\n   "))
        x = X[X.accepted_wrong > 0]
        if len(x):
            print("   accepted entries with a wrong answer on the table (delivered or hidden by order or time):")
            print("   " + x[["property", "entry", "cap", "accepted_wrong", "delivered_wrong"]].to_string(index=False).replace("\n", "\n   "))
        if r and (e["wrong"] != r["wrong"] or e["robust"] < r["robust"] - 15):
            ok = False
    if write_reference:
        (fdir / "reference.json").write_text(json.dumps(now, indent=1) + "\n")
    print("\nVERDICT: " + ("the recommended confs stand (no new wrong answer, robust score within 15 of the reference)"
                          if ok else "CHANGED: see above"))
    return now


def report(table, out, optima, table_full=None):
    global DFULL
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    D = data(table)
    try:
        DFULL = data(table_full or table, freeze=FULL)
    except SystemExit as x:          # a table exported without the excluded tasks
        print(f"no full-list column: {x}", file=sys.stderr); DFULL = None
    fixed = {n: D.parse(json.loads(Path(f).read_text())) for n, f in CONFS.items()}
    rows, built = [], {}
    for n, s in fixed.items():
        rows.append(row(D, n, "fixed", s, [s] * 5, fixed["fv-noesbmc"])); built[n] = s
    ms = masks(D)
    for n, (b, steps) in EDITS.items():
        sc = [edit(D, fixed[b], steps, m) for m in ms]
        rows.append(row(D, n, f"edit of {b}", sc[0], sc[1:], fixed["fv-noesbmc"])); built[n] = sc[0]
    if optima:
        for d in sorted(Path(optima).iterdir()):
            f = d / "fits.json"
            if not f.exists():
                continue
            j = json.loads(f.read_text())
            if len(j["fits"]) < 6:
                print(f"{d.name}: incomplete ({len(j['fits'])} fits)", file=sys.stderr)
                continue
            sc = [sched_unjson(x["sched"]) for x in j["fits"]]
            open_ = [f"{x['fold']}:{p}" for x in j["fits"] for p, c in x["cert"].items() if not c["exhaustive"]]
            kind = f"optimum {','.join(j['tools'])} [{j['decisions']}]" + (f" OPEN {open_}" if open_ else "")
            rows.append(row(D, f"opt {d.name}", kind, sc[0], sc[1:], fixed["fv-noesbmc"])); built[f"opt {d.name}"] = sc[0]
            if "sv-sanitizers" in j["tools"] and "saf" in j["tools"] and "iekke" not in j["tools"]:
                pr = [edit(D, s, [("drop-if-free", "sv-sanitizers", None)], m) for s, m in zip(sc, ms)]
                rows.append(row(D, f"opt {d.name}, svs where it scores", kind + " pruned", pr[0], pr[1:],
                               fixed["fv-noesbmc"]))
                built[f"opt {d.name}, svs where it scores"] = pr[0]
    import pandas as pd
    T = pd.DataFrame(rows)
    T.to_csv(out / "candidates.tsv", sep="\t", index=False)
    (out / "schedules.json").write_text(json.dumps({n: dict(sched=sched_json(s), text=sched_str(D, s))
                                                     for n, s in built.items()}, indent=1) + "\n")
    for n, s in built.items():
        (out / "confs").mkdir(exist_ok=True)
        (out / "confs" / (n.replace(" ", "_").replace(",", "").replace("+", "plus-").replace("-svs", "minus-svs") + ".json")
         ).write_text(json.dumps({"properties": {p: D.emit(p, s[p]) for p in D.P}}, indent=2) + "\n")
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 60)
    print(T[["candidate", "s10", "s13", "s13p", "robust", "wrong", "h10", "h13", "hwrong", "moved", "iekke_no_witness_robust",
             "full_robust", "full_wrong"]].to_string(index=False))
    return D, built, T


def build_conf(D, s):
    """A schedule as a CoOpeRace build conf: the emitted conf with "witnessLint": true after "firstVerdict" in every
    property, as conf/svcomp27-fv-theta.json has it."""
    props = {}
    for p in D.P:
        e = D.emit(p, s[p])
        props[p] = {k: v for k, v in e.items() if k == "firstVerdict"}
        props[p]["witnessLint"] = True
        props[p].update({k: v for k, v in e.items() if k not in ("firstVerdict", "witnessLint")})
    return {"properties": props}


def variants(D, built, out, built_dir=None):
    """Writes the VARIANTS, re-derived on this table, as out/svcomp27-<name>.json (build format), with their score
    and wrong answers; compares each with built_dir/svcomp27-<name>.json (the committed variant), which it also
    scores as it is."""
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    print("\n== build variants (re-derived on this table; robust, 1.0, wrong delivered)")
    for name, cand in VARIANTS.items():
        s = built[cand]
        conf = build_conf(D, s)
        f = out / f"svcomp27-{name}.json"
        f.write_text(json.dumps(conf, indent=4) + "\n")
        e = evaluate(D, s)
        line = f"{name:28s} = {cand:40s} robust {e['robust']:.1f}, 1.0 {e['s10']:.1f}, wrong {len(e['wrong'])}"
        if built_dir:
            g = Path(built_dir) / f"svcomp27-{name}.json"
            if g.exists():
                old = json.loads(g.read_text())
                eo = evaluate(D, D.parse(old))
                line += ("; committed: identical" if old == conf else
                         f"; committed DIFFERS: robust {eo['robust']:.1f}, wrong {len(eo['wrong'])}")
            else:
                line += "; no committed file"
        print(line)
        for w in e["wrong"]:
            print(f"   WRONG delivered: {w}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["optimum", "report"]); ap.add_argument("name", nargs="?")
    ap.add_argument("--table", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--tools", default=",".join(ALL8)); ap.add_argument("--decisions", default="readmit")
    ap.add_argument("--optima"); ap.add_argument("--final", help="directory with fv-final-*.json to check")
    ap.add_argument("--write-reference", action="store_true")
    ap.add_argument("--freeze", help="primary task list (default: the table's manifest; for a pre-run table "
                    "without one the reduced list)")
    ap.add_argument("--robust", default="1.0,1.3,1.3p", help="fitted models (build.parse_models; final: the additive "
                    "model of the final run)")
    ap.add_argument("--cooperace", default=str(Bd.COOPERACE), help="commit of this repository or directory")
    ap.add_argument("--allow-excluded-cells", action="store_true")
    Bd.add_data_args(ap)
    ap.add_argument("--table-full", help="export counting excluded tasks, for the secondary column (default --table)")
    ap.add_argument("--variants", help="write the build variants (VARIANTS) re-derived on the table into this directory")
    ap.add_argument("--built-confs", help="CoOpeRace conf/ directory whose svcomp27-<variant>.json to compare and score")
    a = ap.parse_args(argv)
    global FREEZE, MODELS
    FREEZE = Path(a.freeze) if a.freeze else None
    MODELS = Bd.parse_models(a.robust)
    DATA_KW.update(cooperace=a.cooperace, allow_model_mismatch=a.allow_model_mismatch,
                   replace=Bd.parse_replace(a.replace_rows), allow_excluded_cells=a.allow_excluded_cells)
    if a.cmd == "optimum":
        optimum(a.table, a.tools.split(","), a.decisions, a.out)
    else:
        D, built, _ = report(a.table, a.out, a.optima, a.table_full)
        if a.variants:
            variants(D, built, a.variants, a.built_confs)
        if a.final:
            final(D, a.final, a.out, a.write_reference)


if __name__ == "__main__":
    main()
