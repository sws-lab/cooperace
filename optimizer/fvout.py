"""Outputs in the format of the earlier derivation script: per-task.tsv, justify.tsv and the summary fields.
The row layouts are copied from that script, which could not be imported."""
from __future__ import annotations

import numpy as np
import pandas as pd

import build as Bd
from build import L, NONE, VNAME


def score(D, sched, model, mask=None):
    return {p: L.evaluate(d, sched[p], *D.times(p, model), mask=None if mask is None else mask[p], additive=model.add)
            for p, d in D.P.items() if p in sched}


def norm(D, raw):
    return round(D.norm({p: raw.get(p, 0.0) for p in D.NT}), 1)


def wrong(D, sched, model=Bd.Model(1.0)):
    out = []
    for p, d in D.P.items():
        A, E = D.times(p, model)
        _, det = L.evaluate(d, sched[p], A, E, detail=True, additive=model.add)
        out += [f"{p}:{d.tasks[j]} {VNAME[int(A[w, j])]} by {d.tools[w]} ({d.score[w, j]:+.0f})"
                for j, w in enumerate(det["who"]) if w >= 0 and not d.ok[w, j]]
    return out


def scores(D, sched):
    """Normalized scores of the summary, as the earlier derivation script wrote it."""
    s = {}
    for x in (1.0, 1.3, 1.5):
        r = score(D, sched, Bd.Model(x)); s[f"slack{x}"] = dict(norm=norm(D, r), raw=r)
    for x in (1.0, 1.3):
        s[f"pessimistic{x}"] = norm(D, score(D, sched, Bd.Model(x, True)))
        s[f"no_sv_sanitizers{x}"] = norm(D, score(D, sched, Bd.Model(x, False, "sv-sanitizers")))
    return s


def tables(D, sched, gate=False):
    """(per-task rows, justify rows, hidden-by-order list) as the earlier derivation script wrote them."""
    rows, J, hidden = [], [], []
    for p, d in D.P.items():
        A, E = D.times(p, Bd.Model(1.0))
        _, det = L.evaluate(d, sched[p], A, E, detail=True)
        caps = {t: c for t, c, _ in sched[p]}; acc = {t: x for t, _, x in sched[p]}
        for j, task in enumerate(d.tasks):
            w = det["who"][j]
            for t in acc:
                i = d.ti(t)
                if i != w and A[i, j] in acc[t] and not d.ok[i, j] and A[i, j] != NONE:
                    hidden.append(f"{p}:{task} {t} {VNAME[int(A[i, j])]} hidden by "
                                  + (f"{d.tools[w]} (margin {caps[d.tools[w]] - E[w, j]:.0f} s)" if w >= 0
                                     else "nothing: after its cap or the budget"))
            rows.append(dict(task=task, property=p, expected=VNAME[int(d.expected[j])],
                             predicted=VNAME[int(A[w, j])] if w >= 0 else "unknown", component=d.tools[w] if w >= 0 else "",
                             bracket=0 if w >= 0 else "", predicted_cpu_s=round(det["el"][j] + (E[w, j] if w >= 0 else 0), 2),
                             predicted_raw_points=det["pts"][j],
                             category=("correct" if det["pts"][j] > 0 else "correct-unconfirmed" if d.ok[w, j] else "wrong") if w >= 0 else "unknown",
                             veto_changes_outcome="", veto_nowindow_answer="", end="done" if w >= 0 else "no answer",
                             note="first verdict, own witness" + (", lint gate" if gate else "")))
        A13, E13 = D.times(p, Bd.Model(1.3))
        for pos, (t, cap, ac) in enumerate(sched[p]):
            i = d.ti(t)
            for v in sorted(ac):
                m = d.ans[i] == v
                J.append(dict(prop=p, position=pos, entry=f"{D.names[t]}:{VNAME[v]}", cap=cap, answers=int(m.sum()),
                              correct=int((m & d.ok[i]).sum()), own_witness_confirmed=int((m & d.conf[i]).sum()),
                              wrong=int((m & ~d.ok[i]).sum()), directories=len(set(d.family[m & d.ok[i]])),
                              lint_rejected=int((m & d.lint_reject[i]).sum()), oom_rows=int(d.oom[i].sum()),
                              within_cap_at_1_3=int((m & (E13[i] <= cap)).sum()),
                              delivered=int(((det["who"] == i) & (A[i] == v)).sum()),
                              delivered_points=float(det["pts"][(det["who"] == i) & (A[i] == v)].sum())))
    return pd.DataFrame(rows), pd.DataFrame(J), hidden


def sched_str(D, s):
    return [(D.names[t], round(c), sorted(VNAME[v] for v in acc)) for t, c, acc in s]
