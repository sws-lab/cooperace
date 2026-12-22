#!/usr/bin/env python3
"""Check the sums in the data behind the table and the numbers, and that the generated files are up to date.

    python3 paper/tables/check.py

Python 3 standard library only. Exits with status 1 and lists every failed check if any check fails.

Tolerances. The data files store values rounded to two decimals (rq1-prediction.tsv: one decimal), so a sum of n stored
values may differ from a stored total by up to n half-units; the check allows one unit per term. The tables show one
decimal, so a sum of n shown values may differ from a shown total by up to n * 0.05; the check allows that much.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_details as md  # noqa: E402
import make_tables as mt  # noqa: E402

PROPS = mt.PROPS
failures: list[str] = []
passed = 0


def d(x: str) -> Decimal:
    return Decimal(x)


def shown(x: str | Decimal) -> Decimal:
    """The value as a table shows it (one decimal, rounded half up)."""
    return Decimal(mt.f1(x).replace("$-$", "-").replace("$+$", ""))


def close(what: str, parts: list, total, n: int | None = None) -> None:
    """Check that the parts add up to the total, both as stored and as shown."""
    global passed
    n = n or len(parts)
    s = sum((d(str(p)) for p in parts), Decimal())
    # Half a unit of the coarsest stored value per term (rq1-prediction.tsv stores one decimal, the others two).
    unit = max(Decimal(1).scaleb(d(str(x)).as_tuple().exponent) for x in [*parts, total])
    if abs(s - d(str(total))) > unit * n + Decimal("0.005"):
        failures.append(f"{what}: stored parts add to {s}, total is {total}")
    s1 = sum((shown(str(p)) for p in parts), Decimal())
    if abs(s1 - shown(str(total))) > Decimal("0.05") * n + Decimal("0.0001"):
        failures.append(f"{what}: shown parts add to {s1}, shown total is {shown(str(total))}")
    passed += 1


def equal(what: str, a, b, tol: str = "0.005") -> None:
    global passed
    if abs(d(str(a)) - d(str(b))) > Decimal(tol):
        failures.append(f"{what}: {a} != {b}")
    passed += 1


def by(rows, *keys):
    return mt.by(rows, *keys)


def main() -> int:
    read = mt.read
    # RQ1 prediction: the three parts add to the difference; final - predicted is the difference;
    # the properties add to the category in every column.
    pred = by(read("paper-numbers/rq1-prediction.tsv"), "property")
    for p in PROPS + ["category"]:
        r = pred[p]
        close(f"prediction {p}: parts = difference",
              [r["cost_model_part"], r["data_part"], r["model_part"]], r["final_minus_predicted"])
        close(f"prediction {p}: final - predicted = difference",
              [r["final"], "-" + r["predicted"]], r["final_minus_predicted"])
    for col in ["cells_now", "predicted", "final", "final_minus_predicted", "cost_model_part", "data_part",
                "model_part"]:
        close(f"prediction {col}: properties = category", [pred[p][col] for p in PROPS], pred["category"][col])
    links = by(read("paper-numbers/rq1-links.tsv"), "link")
    for link, col in (("link_cost_model", "cost_model_part"), ("link_data", "data_part"),
                      ("link_model", "model_part")):
        equal(f"rq1-links {link} = prediction {col}", links[link]["normalized"],
              pred["category"][col], "0.05")

    # RQ1 reasons: properties add to the category per reason; reasons add to "all differing cells".
    reasons = by(read("paper-numbers/rq1-reasons.tsv"), "property", "reason")
    order = [r for r in ["witness version", "validation changed", "answer the pre-run did not have or lost",
                         "CoOpeRace's own time or the budget edge", "other"] if ("category", r) in reasons]
    for reason in order + ["same outcome, other decider"]:
        for col in ["cells", "gained", "lost", "normalized"]:
            parts = [reasons[(p, reason)][col] for p in PROPS if (p, reason) in reasons]
            if parts:
                close(f"reasons '{reason}' {col}: properties = category", parts, reasons[("category", reason)][col])
    for col in ["cells", "gained", "lost", "normalized"]:
        close(f"reasons {col}: reasons = all differing cells",
              [reasons[("category", r)][col] for r in order], reasons[("category", "all differing cells")][col])
    equal("all differing cells normalized = final - predicted",
          reasons[("category", "all differing cells")]["normalized"], pred["category"]["final_minus_predicted"],
          "0.05")

    # RQ2 gaps: score + gap = opt(F) in every row; hindsight per property adds to the category.
    h = by(read("paper-numbers/rq2-hindsight.tsv"), "quantity")
    opt = h["valF_opt"]["category"]
    for col in PROPS + ["category"]:
        close(f"hindsight {col}: sigma0 + gap = opt", [h["valF_sigma0"][col], h["hindsight_gap"][col]],
              h["valF_opt"][col])
    for q in ["valF_sigma0", "valF_opt", "hindsight_gap"]:
        close(f"hindsight {q}: properties = category", [h[q][p] for p in PROPS], h[q]["category"])
    # Split of the hindsight gap (rq2-hindsight-split.tsv): opt(D) computed on D, scored on F.
    split = by(read("paper-numbers/rq2-hindsight-split.tsv"), "quantity")
    for col in PROPS + ["category"]:
        equal(f"split {col}: val_F(sigma0) = hindsight", split["val_F(sigma0)"][col], h["valF_sigma0"][col])
        equal(f"split {col}: val_F(opt(F)) = hindsight", split["val_F(opt(F))"][col], h["valF_opt"][col])
    for cells in ("3,099 cells", "the 2,833 counted cells"):
        on_d = split[f"val_F(opt(D)), D, {cells}"]
        gap = split[f"val_F(opt(F)) - val_F(opt(D)), D, {cells}"]
        rest = split[f"val_F(opt(D)) - val_F(sigma0), D, {cells}"]
        for col in PROPS + ["category"]:
            close(f"split {cells} {col}: opt(D) + gap = opt(F)", [on_d[col], gap[col]], h["valF_opt"][col])
            close(f"split {cells} {col}: two terms = hindsight gap", [gap[col], rest[col]], h["hindsight_gap"][col])
        for row in (on_d, gap, rest):
            close(f"split {row['quantity']}: properties = category", [row[p] for p in PROPS], row["category"])
    equal("split: wrong verdicts of opt(D) = listed wrong verdicts",
          len(read("paper-numbers/rq2-hindsight-split-wrong.tsv")),
          sum(int(split[f"val_F(opt(D)), D, {c}"]["wrong"]) for c in ("3,099 cells", "the 2,833 counted cells")))
    ho = read("paper-numbers/rq2-heldout.tsv")
    for r in ho:
        what = f"held out {r['protocol']} {r['statistic']}".strip()
        if r["statistic"] not in ("min", "max"):  # min and max are taken per column, so they do not add up
            close(f"{what}: properties = category", [r[p] for p in PROPS], r["category"])
        close(f"{what}: score + gap = opt", [r["category"], r["gap_category"]], opt)
    sc = read("paper-numbers/rq2-scaling.tsv")
    sc_by = defaultdict(dict)
    for r in sc:
        sc_by[r["fraction"]][r["property"]] = r
        close(f"scaling {r['fraction']} {r['property']}: scaled + gap = opt", [r["scaled_at_B"], r["scaling_gap"]],
              r["opt_F_at_B"])
    for frac, rs in sc_by.items():
        for col in ["scaled_at_B", "scaling_gap"]:
            close(f"scaling {frac} {col}: properties = category", [rs[p][col] for p in PROPS], rs["category"][col])
        equal(f"scaling {frac}: opt at B = hindsight optimum", rs["category"]["opt_F_at_B"], opt)
    equal("scaling gap at B' = B is 0", sc_by["1.0"]["category"]["scaling_gap"], "0")

    # Random folds: the mean row is the mean of the 20 seeds, min and max are their extremes.
    rnd = read("paper-numbers/rq2-heldout-random.tsv")
    cats = [d(r["category"]) for r in rnd]
    ho_k = {(r["protocol"], r["statistic"]): r for r in ho}
    equal("random mean", sum(cats) / len(cats), ho_k[("random folds (5), 20 seeds", "mean")]["category"], "0.01")
    for col in PROPS + ["category"]:
        vals = [d(r[col]) for r in rnd]
        equal(f"random min {col}", min(vals), ho_k[("random folds (5), 20 seeds", "min")][col])
        equal(f"random max {col}", max(vals), ho_k[("random folds (5), 20 seeds", "max")][col])

    # Matched random baseline for one group at a time: random parts with the 19 groups' sizes, 20 seeds.
    r19 = read("paper-numbers/rq2-heldout-random19.tsv")
    r19s = by(read("paper-numbers/rq2-heldout-random19-summary.tsv"), "statistic")
    for col in PROPS + ["category"]:
        vals = [d(r[col]) for r in r19]
        equal(f"random19 mean {col}", sum(vals) / len(vals), r19s["mean"][col], "0.01")
        equal(f"random19 min {col}", min(vals), r19s["min"][col])
        equal(f"random19 max {col}", max(vals), r19s["max"][col])
    for r in r19:
        close(f"random19 seed {r['seed']}: properties = category", [r[p] for p in PROPS], r["category"])
    for stat in ("mean", "min", "max"):
        close(f"random19 {stat}: score + gap = opt", [r19s[stat]["category"], r19s[stat]["gap_category"]], opt)
    equal("random19: wrong verdicts listed = sum over seeds", len(read("paper-numbers/rq2-heldout-random19-wrong.tsv")),
          sum(int(r["wrong"]) for r in r19))

    # Ties (rq2-ties.tsv): tied + untied loss = held-out gap; tie-break + caps = tied loss; properties add to the
    # category; best >= fit >= worst; the fits file sums to the summary.
    ties = read("paper-numbers/rq2-ties.tsv")
    tie_by = by(ties, "scheme", "property")
    for scheme, protocol in (("provenance folds (5)", "provenance folds (5)"),
                             ("one group out (19)", "one group out (19)"),
                             ("random folds (5 sizes)", None), ("random parts (19 group sizes)", None)):
        t = tie_by[(scheme, "category")]
        for col in ["fits", "tied", "loss_raw_tied", "loss_raw_untied", "loss_norm_tied", "loss_norm_untied"]:
            close(f"ties {scheme} {col}: properties = category", [tie_by[(scheme, p)][col] for p in PROPS], t[col])
        if protocol is None:
            close(f"ties {scheme}: tied + untied = random gap",
                  [t["loss_norm_tied"], t["loss_norm_untied"]],
                  ho_k[("random folds (5), 20 seeds", "mean")]["gap_category"] if "5" in scheme
                  else by(read("paper-numbers/rq2-heldout-random19-summary.tsv"), "statistic")["mean"]["gap_category"])
            continue
        close(f"ties {scheme}: tied + untied = gap", [t["loss_norm_tied"], t["loss_norm_untied"]],
              ho_k[(protocol, "")]["gap_category"])
        close(f"ties {scheme}: tie-break + caps = tied loss", [t["loss_tiebreak_norm"], t["loss_caps_norm"]],
              t["loss_norm_tied"])
        equal(f"ties {scheme}: recorded fit = held-out score", t["norm_fit_heldout"], ho_k[(protocol, "")]["category"])
        equal(f"ties {scheme}: opt(F) = hindsight optimum", t["norm_optF_heldout"], opt)
        for p in PROPS + ["category"]:
            r = tie_by[(scheme, p)]
            if not (d(r["norm_best_heldout"]) >= d(r["norm_fit_heldout"]) >= d(r["norm_worst_heldout"])
                    >= d(r["norm_worst_limit"])):
                failures.append(f"ties {scheme} {p}: best >= fit >= worst >= limit fails")
            close(f"ties {scheme} {p}: tie-break + caps = tied loss", [r["loss_tiebreak_norm"], r["loss_caps_norm"]],
                  r["loss_norm_tied"])
        for p in PROPS:
            equal(f"ties {scheme} {p} fits = held-out fits",
                  tie_by[(scheme, p)]["fits"],
                  sum(1 for r in read("paper-numbers/rq2-heldout-provenance-folds.tsv" if "folds" in scheme
                                      else "paper-numbers/rq2-heldout-groups.tsv") if r["property"] == p))

    # RQ2 held-out groups: group losses add to the gap of one group out; per unit, opt - held out = loss.
    for name, protocol in (("rq2-heldout-groups.tsv", "one group out (19)"),
                           ("rq2-heldout-provenance-folds.tsv", "provenance folds (5)")):
        rows = read("paper-numbers/" + name)
        close(f"{name}: losses = gap", [r["loss_norm"] for r in rows], ho_k[(protocol, "")]["gap_category"],
              n=len(rows))
        for r in rows:
            close(f"{name} {r['unit']} {r['property']}: held out + loss = opt raw",
                  [r["heldout_raw"], r["loss_raw"]], r["opt_F_raw"])
        cells = defaultdict(int)
        for r in rows:
            cells[r["property"]] += int(r["cells"])
        for p in PROPS:
            equal(f"{name}: cells of {p}", cells[p], pred[p]["cells_now"])
        wrong = sum(int(r["wrong"]) for r in rows)
        equal(f"{name}: wrong answers", wrong, ho_k[(protocol, "")]["wrong"])

    # tab:components and RQ3 per property: Shapley values add to V(N) per game; properties add to the
    # category for every column; V(N) = opt(F).
    comp = read("paper-numbers/rq3-components.tsv")
    summ = by(read("paper-numbers/rq3-summary.tsv"), "game")
    games = defaultdict(dict)
    for r in comp:
        games[r["game"]][r["component"]] = r
    for g, rs in games.items():
        close(f"Shapley {g}: sum = V(N)", [r["shapley"] for r in rs.values()], summ[g]["V_N"])
        close(f"oracle Shapley {g}: sum = o(N)", [r["oracle_shapley"] for r in rs.values()], summ[g]["oracle_N"])
        equal(f"rq3-summary {g}: sum_shapley = V_N", summ[g]["sum_shapley"], summ[g]["V_N"])
        equal(f"rq3-summary {g}: monotone", summ[g]["monotone_violations"], "0")
        if g != "category":
            equal(f"V(N) {g} = opt(F)", summ[g]["V_N"], h["valF_opt"][g])
            equal(f"val_F(sigma0) {g}", summ[g]["valF_sigma0"], h["valF_sigma0"][g])
    equal("V(N) category = opt(F)", summ["category"]["V_N"], opt)
    for c in games["category"]:
        for col in ["own_score", "V_alone", "removal_kept", "removal_reopt", "shapley"]:
            close(f"component {c} {col}: properties = category", [games[p][c][col] for p in PROPS],
                  games["category"][c][col])
    keys = {c["key"] for c in mt.components()}
    if set(games["category"]) != keys:
        failures.append(f"components with game rows {sorted(games['category'])} != components.tsv {sorted(keys)}")

    # Schedules: every component named in a schedule is in data/components.tsv, and every component of
    # data/components.tsv is in some property's schedule of sigma0.
    for r in read("paper-numbers/rq2-hindsight-schedules.tsv"):
        for step in r["schedule"].split(","):
            if step.split()[0] not in keys:
                failures.append(f"schedule {r['conf']} {r['property']}: unknown component {step!r}")
    in_sigma0 = {step.split()[0] for s in mt.sigma0_schedules().values() for step in s.split(",")}
    if in_sigma0 != keys:
        failures.append(f"components in sigma0 {sorted(in_sigma0)} != components.tsv {sorted(keys)}")

    # Final-run scores: CoOpeRace's score from final-concurrency.tsv.gz equals the final score of RQ1.
    scores, _ = mt.final_scores()
    equal("final-concurrency: CoOpeRace = rq1 final", scores["cooperace"], pred["category"]["final"], "0.05")

    # Oracle (b) over the eight components is the per-cell oracle o(N) (rq3-summary.tsv): o(N)'s budget and
    # witness check remove no best answer here.
    rows = mt.final_rows()
    n_b = defaultdict(int)
    for _, p in {(r["task"], r["property"]) for r in rows}:
        n_b[p] += 1
    eight = mt.component_rows(rows)
    n_all = sum(n_b.values())
    for p in PROPS:
        best = {}
        for r in eight:
            if r["property"] == p:
                best[r["task"]] = max(best.get(r["task"], -10**9), int(r["score"]))
        o_p = sum((Decimal(v) for v in best.values()), Decimal()) * n_all / (4 * n_b[p])
        equal(f"oracle (b) {p} = o(N)", o_p.quantize(Decimal("0.01")), summ[p]["oracle_N"])
    equal("oracle (b) = o(N)", mt.oracle(eight, n_b).quantize(Decimal("0.01")),
          summ["category"]["oracle_N"], "0.01")

    # Pair interactions: the coalition file holds every coalition except the empty one and, outside no-data-race,
    # IKOS-ConC alone; IKOS-ConC is a null player outside no-data-race; the Shapley values recomputed from the
    # coalitions equal rq3-components.tsv; the oracle game has no positive second difference (it is a coverage
    # function); rq3-interactions.tsv equals the recomputation.
    coal = read("paper-numbers/rq3-coalitions.tsv")
    masks = defaultdict(set)
    for r in coal:
        masks[r["property"]].add(int(r["mask"]))
    for p in PROPS:
        equal(f"coalitions {p}: missing masks", len(set(range(256)) - masks[p]), 1 if p == "no-data-race" else 2)
        if p != "no-data-race":
            equal(f"coalitions {p}: IKOS-ConC alone missing", int(2 in masks[p]), 0)
    keys_l, games_x = mt.coalition_games()
    for gname, gg in games_x.items():
        for p in PROPS[1:]:
            equal(f"{gname} {p}: IKOS-ConC is a null player",
                  sum(1 for m_ in range(256) if gg[p][m_] != gg[p][m_ & ~2]), 0)
        for p in PROPS + ["category"]:
            phi = mt.shapley_from_game(gg[p], len(keys_l))
            col = "shapley" if gname == "scheduled" else "oracle_shapley"
            for k, v in zip(keys_l, phi, strict=False):
                equal(f"Shapley from coalitions {gname} {p} {k}", round(float(v), 4), games[p][k][col], "0.01")
    inter = mt.interactions()
    equal("oracle game: no positive second difference",
          sum(r["positive_second_diffs"] for r in inter if r["game"] == "oracle"), 0)
    stored = read("paper-numbers/rq3-interactions.tsv")
    equal("rq3-interactions.tsv rows", len(stored), len(inter))
    for a, b in zip(inter, stored, strict=False):
        same = (a["game"], a["property"], a["i"], a["j"], a["max_coalition"], str(a["positive_second_diffs"])) == \
               (b["game"], b["property"], b["i"], b["j"], b["max_coalition"], b["positive_second_diffs"])
        equal(f"rq3-interactions {b['game']} {b['property']} {b['i']}-{b['j']}: keys", int(same), 1)
        equal(f"rq3-interactions {b['game']} {b['property']} {b['i']}-{b['j']}: index", round(float(a["index"]), 2),
              b["index"])
    # Interaction indices of a property add up over pairs in the category (the category game is the sum).
    by_pair = defaultdict(Fraction)
    for r in inter:
        if r["property"] in PROPS:
            by_pair[(r["game"], r["i"], r["j"])] += r["index"]
    for r in inter:
        if r["property"] == "category":
            equal(f"interaction {r['game']} {r['i']}-{r['j']}: properties = category",
                  float(by_pair[(r["game"], r["i"], r["j"])]), float(r["index"]), "0.000001")

    # Wrong verdicts of the eight components: the listed file equals the data; Goblint's oracle removal cost
    # recomputed per cell equals rq3-components.tsv; o(N) recomputed equals rq3-summary.tsv.
    wrong = mt.wrong_component_verdicts()
    listed = read("paper-numbers/rq3-wrong-verdicts.tsv")
    equal("rq3-wrong-verdicts.tsv: count", len(listed), len(wrong))
    for a, b in zip(wrong, listed, strict=False):
        equal(f"rq3-wrong-verdicts {b['task']} {b['component']}",
              int((a["tool"], a["property"], a["task"], a["cputime"], a["score"]) ==
                  (b["component"], b["property"], b["task"], b["cputime"], b["score"])), 1)
    gu = mt.goblint_unique()
    for p in PROPS + ["category"]:
        loss = sum((r["loss"] for r in gu if p in ("category", r["property"])), Fraction())
        equal(f"Goblint oracle removal {p} per cell", round(float(loss), 2), games[p]["goblint"]["oracle_removal"])
    stored_gu = read("paper-numbers/rq3-goblint-unique.tsv")
    equal("rq3-goblint-unique.tsv rows", len(stored_gu), len(gu))
    for a, b in zip(gu, stored_gu, strict=False):
        equal(f"rq3-goblint-unique {b['task']}", round(float(a["loss"]), 2), b["loss_norm"])
    gb = {(r["task"], r["property"]): r for r in read("goblint-bundled.tsv")}
    others = defaultdict(list)
    for r in eight:
        if r["tool"] != "goblint":
            others[(r["task"], r["property"])].append(r)
    for r in gu:
        if r["property"] == "valid-memsafety":
            only = gb[(r["task"], r["property"])]["status"] == "true" and not any(
                o["status"].startswith(("true", "false")) for o in others[(r["task"], r["property"])])
            equal(f"Goblint unique {r['task']}: Goblint true, no other verdict", int(only), 1)
    # Counterfactual game without wrong verdicts (rq3-coalitions-nowrong.tsv): same masks, every fit closed, changes
    # only in valid-memsafety, equal v(N) and removal costs, Shapley changes add to v'(N) - v(N), and no positive
    # interaction index.
    nwc = read("paper-numbers/rq3-coalitions-nowrong.tsv")
    equal("nowrong: same coalitions", int({(r["property"], r["mask"]) for r in nwc} ==
                                         {(r["property"], r["mask"]) for r in coal}), 1)
    equal("nowrong: all fits closed", sum(1 for r in nwc if r["closed"] == "True"), len(nwc))
    _, g_nw = mt.coalition_games("rq3-coalitions-nowrong.tsv")
    for p in PROPS + ["category"]:
        a_, b_ = games_x["scheduled"][p], g_nw["scheduled"][p]
        if p not in ("valid-memsafety", "category"):
            equal(f"nowrong {p}: no coalition changes", sum(1 for k in range(256) if a_[k] != b_[k]), 0)
        equal(f"nowrong {p}: v'(N) = v(N)", float(b_[255]), float(a_[255]), "0")
        for i, k in enumerate(keys_l):
            equal(f"nowrong {p} {k}: removal cost equal", float(b_[255] - b_[255 & ~(1 << i)]),
                  float(a_[255] - a_[255 & ~(1 << i)]), "0")
        dphi = sum(mt.shapley_from_game(b_, 8), Fraction()) - sum(mt.shapley_from_game(a_, 8), Fraction())
        equal(f"nowrong {p}: Shapley changes add to v'(N) - v(N)", float(dphi), float(b_[255] - a_[255]), "0.000001")
    equal("nowrong: no positive interaction index",
          sum(1 for r in mt.interactions("rq3-coalitions-nowrong.tsv")
              if r["game"] == "scheduled" and r["property"] in PROPS and r["index"] > 0), 0)
    # Theta's removal_kept in valid-memsafety is 66 raw points.
    equal("theta removal_kept valid-memsafety = 66 raw", games["valid-memsafety"]["theta"]["removal_kept"],
          round(float(66 * mt.norm_factor("valid-memsafety")), 2))
    # Shares of points on tasks expected true: every counted task has expected true or false(...).
    for p, v in mt.true_share().items():
        equal(f"true share {p} in (0, 1)", int(0 < v < 1), 1)

    coal_by = {(r["property"], int(r["mask"])): r for r in coal}
    for r in coal:
        if r["property"] != "no-data-race" and int(r["mask"]) & 2:
            twin = coal_by[(r["property"], int(r["mask"]) & ~2)]
            equal(f"coalition {r['property']} {r['mask']}: copy of the twin without ikos-conc",
                  int((r["V_raw"], r["oracle_raw"], r["fit_seconds"]) ==
                      (twin["V_raw"], twin["oracle_raw"], twin["fit_seconds"])), 1)
    gob = games["valid-memsafety"]["goblint"]
    equal("Goblint valid-memsafety: removal_reopt = oracle_removal", gob["removal_reopt"], gob["oracle_removal"], "0")
    fits = sum(1 for r in coal if r["closed"] == "True")
    equal("coalition fits: all closed", fits, len(coal))

    # The unsigned macros of the prediction shortfall and the witness-version loss are the negated signed ones,
    # and the shortfall is predicted minus final.
    nums = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{(.*?)\\xspace\}", (mt.OUT / "numbers.tex").read_text()))
    def val(name: str) -> str:
        return nums[name].replace(r"\ensuremath{-}", "-")
    equal("numPredictionShortfall = -numPredictionDiff", val("numPredictionShortfall"),
          -d(val("numPredictionDiff")), "0")
    equal("numPredictionShortfall = predicted - final", val("numPredictionShortfall"),
          d(pred["category"]["predicted"]) - d(pred["category"]["final"]), "0.05")
    equal("numWitnessVersionLoss = -numWitnessVersionPoints", val("numWitnessVersionLoss"),
          -d(val("numWitnessVersionPoints")), "0")
    equal("numWitnessVersionLoss = -reasons witness version normalized", val("numWitnessVersionLoss"),
          -d(reasons[("category", "witness version")]["normalized"]), "0.05")

    # The generated files are current.
    for name, text in mt.build().items():
        path = mt.OUT / name
        if not path.exists() or path.read_text() != text:
            failures.append(f"tables/{name} is missing or older than the data: run python3 paper/tables/make_tables.py")
    # details.md: its generated blocks are current, and its numbers agree with the macros of numbers.tex.
    if md.render(md.DETAILS.read_text()) != md.DETAILS.read_text():
        failures.append("details.md is older than the data: run python3 paper/tables/make_details.py")
    for name, mine, macro in md.agreements():
        equal(f"details.md {name} = numbers.tex", int(mine == macro), 1, "0")
    for name in mt.OUTPUTS:
        if name == "numbers.tex":
            continue
        if "??" in (mt.OUT / name).read_text():
            failures.append(f"tables/{name} has a cell marked as missing")

    if failures:
        print(f"FAILED: {len(failures)} of {passed} checks", file=sys.stderr)
        for f in failures:
            print("  " + f, file=sys.stderr)
        return 1
    print(f"all {passed} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
