#!/usr/bin/env python3
"""Write the generated blocks of details.md (the additional details to the paper) from the files under data/.

    python3 paper/tables/make_details.py           # rewrite the generated blocks of details.md
    python3 paper/tables/make_details.py --check   # exit 1 if a block is out of date or disagrees with a macro

Python 3 standard library only. details.md is written by hand except for the blocks between
`<!-- BEGIN generated: NAME -->` and `<!-- END generated: NAME -->`, which this script replaces. Every number in
those blocks comes from a file under data/; data/README.md defines the quantities.
agreements() compares the numbers that details.md shares with tables/numbers.tex; tables/check.py runs it.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_tables as mt  # noqa: E402

ROOT = mt.ROOT
DETAILS = ROOT / "details.md"
PROPS = mt.PROPS
PROP_HEAD = ["no-data-race", "unreach-call", "no-overflow", "valid-memsafety"]

# The 19 groups of the hold-out by family: each benchmark directory of C.Concurrency (the path component after the
# leading c/) belongs to the group of its origin. b_groups() checks against data/final-concurrency.tsv.gz that the
# groups cover every counted task and have the cells of data/paper-numbers/rq2-heldout-groups.tsv.
GROUPS: dict[str, list[str]] = {}
for _r in mt.read("groups.tsv"):
    GROUPS.setdefault(_r["group"], []).append(_r["directory"])
LONG_LIST = 3  # a group with more directories than this shows their count in the table and the list below it


# ----------------------------------------------------------------------------------------------------------------
# Formatting


def f1(x) -> str:
    """One decimal, rounded half up; a plain minus sign."""
    if isinstance(x, Fraction):
        d = Decimal(x.numerator) / Decimal(x.denominator)
    else:
        d = Decimal(str(x))
    d = d.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if d == 0:
        d = Decimal("0.0")
    return f"{d:.1f}"


def table(head: list[str], rows: list[list[str]], right: int = 1) -> str:
    """A Markdown table; the columns from `right` on are right-aligned."""
    out = ["| " + " | ".join(head) + " |",
           "|" + "|".join(":---" if k < right else "---:" for k in range(len(head))) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def short() -> dict[str, str]:
    return {c["key"]: c["short"] for c in mt.components()}


# ----------------------------------------------------------------------------------------------------------------
# Data


def games():
    keys, gg = mt.coalition_games()
    return keys, gg


def interaction_rows() -> list[dict]:
    return mt.interactions()


def coalition_rows() -> list[dict[str, str]]:
    return mt.read("paper-numbers/rq3-coalitions.tsv")


def tasks_per_group() -> dict[tuple[str, str], int]:
    """Counted cells per group and property in F, from data/final-concurrency.tsv.gz."""
    of_dir = {d: g for g, ds in GROUPS.items() for d in ds}
    cells = set()
    for r in mt.final_rows():
        cells.add((r["task"], r["property"]))
    out: dict[tuple[str, str], int] = defaultdict(int)
    for task, prop in cells:
        parts = task.split("/")
        assert parts[0] == "c" and parts[1] in of_dir, task
        out[(of_dir[parts[1]], prop)] += 1
    return out


def heldout_units(name: str) -> dict[str, dict[str, dict[str, str]]]:
    rows = mt.read("paper-numbers/" + name)
    out: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for r in rows:
        out[r["unit"]][r["property"]] = r
    return out


def norm_sum(unit: dict[str, dict[str, str]], col: str) -> Fraction:
    return sum((Fraction(unit[p][col]) * mt.norm_factor(p) for p in unit), Fraction())


def deal(sizes: dict[str, int], parts: int) -> dict[str, int]:
    """Deal the groups, largest first, each to the part with the fewest cells so far (lowest index on ties); groups
    of equal size in the order given."""
    load = [0] * parts
    out = {}
    for g in sorted(sizes, key=lambda g: -sizes[g]):
        k = min(range(parts), key=lambda k: (load[k], k))
        out[g] = k
        load[k] += sizes[g]
    return out


# ----------------------------------------------------------------------------------------------------------------
# Blocks


def b_coalitions() -> str:
    coal = coalition_rows()
    keys = [c["key"] for c in mt.components()]
    ikos = 1 << keys.index("ikos-conc")
    distinct = [r for r in coal if r["property"] == "no-data-race" or not int(r["mask"]) & ikos]
    assert all(r["closed"] == "True" for r in coal)
    secs = sum(Decimal(r["fit_seconds"]) for r in distinct)
    return (f"`data/paper-numbers/rq3-coalitions.tsv` holds these values in {len(coal)} rows. The empty coalition\n"
            f"and, outside no-data-race, IKOS-ConC alone have no row, because their value is 0. IKOS-ConC entered\n"
            f"only no-data-race, so in the other properties a coalition with it has the value of the coalition\n"
            f"without it. This leaves {len(distinct)} different searches. All were exhaustive, and together they "
            f"took {f1(secs)} s.")


def b_example() -> str:
    keys, gg = games()
    sh = short()
    p, a, b = "unreach-call", "theta", "iekke"
    ia, ib = keys.index(a), keys.index(b)
    ma, mb = 1 << ia, 1 << ib
    raw = {int(r["mask"]): r["V_raw"] for r in coalition_rows() if r["property"] == p}
    g = gg["scheduled"][p]
    va, vb, vab = g[ma], g[mb], g[ma | mb]
    pa = (va + (vab - vb)) / 2
    pb = (vb + (vab - va)) / 2
    assert pa + pb == vab
    A, B = sh[a], sh[b]
    rows = [[f"{A} first, then {B}", f1(va), f1(vab - va)],
            [f"{B} first, then {A}", f1(vab - vb), f1(vb)],
            ["average (Shapley value)", f1(pa), f1(pb)]]
    t = table(["order of joining", f"credit of {A}", f"credit of {B}"], rows)
    d = vab - va - vb
    idx = next(r["index"] for r in interaction_rows()
               if r["game"] == "scheduled" and r["property"] == p and {r["i"], r["j"]} == {a, b})
    rr = [str(int(Decimal(raw[m]))) for m in (ma, mb, ma | mb)]
    return (f"Take only {A} and {B}, the two leaders of the paper's Table 1, and only the property {p}.\n"
            f"The best schedule of {A} alone scores v({{{A}}}) = {f1(va)} normalized points, that of {B} alone\n"
            f"v({{{B}}}) = {f1(vb)}, and the best schedule of both v({{{A}, {B}}}) = {f1(vab)}. In raw points\n"
            f"these are {rr[0]}, {rr[1]} and {rr[2]}. There are two orders of joining:\n\n{t}\n\n"
            f"The two Shapley values add up to v({{{A}, {B}}}) = {f1(vab)}. Each component is credited with\n"
            f"about half of what both score together. This is much less than what it scores alone, because the two\n"
            f"solve mostly the same tasks.\n\n"
            f"The second difference of this pair, which the next section defines, is\n"
            f"v({{{A}, {B}}}) - v({{{A}}}) - v({{{B}}}) = {f1(d)}, so the two are strongly redundant. In the full\n"
            f"game of {p}, with the other {len(keys) - 2} components, the pair's interaction index is {f1(idx)}.")


def b_shapley_sum() -> str:
    keys, gg = games()
    n = len(keys)
    g = gg["scheduled"]["category"]
    phi = mt.shapley_from_game(g, n)
    full = 2 ** n - 1
    assert sum(phi) == g[full]
    stored = mt.by(mt.read("paper-numbers/rq3-components.tsv"), "game", "component")
    sh = short()
    for k, key in enumerate(keys):
        assert abs(Fraction(stored[("category", key)]["shapley"]) - phi[k]) <= Fraction(5, 1000), key
    order = sorted(range(n), key=lambda k: -phi[k])
    # details.md states: joining first >= Shapley value >= joining last, for every component.
    assert all(g[1 << k] >= phi[k] >= g[full] - g[full & ~(1 << k)] for k in range(n))
    rows = [[sh[keys[k]], f1(g[1 << k]), f1(phi[k]), f1(g[full] - g[full & ~(1 << k)])] for k in order]
    rows.append(["sum", "", f1(sum(phi)), ""])
    return (table(["component", "joins first: v({i})", "Shapley value", "joins last: removal cost"], rows)
            + f"\n\nThe Shapley values add up to v(N) = {f1(g[full])}, the score of the best schedule of all {n} "
            f"components.")


# The cost model of data/README.md: an answer counts only if its CPU time plus d is within B - c0.
BUDGET, C0, D = Fraction(870), Fraction(10), Fraction(1)


def b_own() -> str:
    """Why v({i}) differs from the own score of the paper's Table 1 (own_score of rq3-components.tsv)."""
    sh = short()
    comp = mt.by(mt.read("paper-numbers/rq3-components.tsv"), "game", "component")
    guards = mt.read("guards.tsv")
    calls = {r["task"]: set(r["calls"].split(",")) for r in mt.read("guarded-calls.tsv")}
    rejected = {(r["tool"], r["property"], r["task"]) for r in mt.read("lint-rejected.tsv")}
    late, skipped, unpunished = defaultdict(Fraction), defaultdict(Fraction), defaultdict(Fraction)
    for r in mt.component_rows(mt.final_rows()):
        k, p, points = r["tool"], r["property"], int(r["score"]) * mt.norm_factor(r["property"])
        verdict, called = r["status"].split("(")[0], calls.get(r["task"], set())
        if points > 0 and Fraction(r["cputime"]) + D > BUDGET - C0:
            late[k] += points
        elif points and any((g["component"], g["property"]) == (k, p) and verdict in g["verdicts"]
                            and called & set(g["functions"].split(",")) for g in guards):
            skipped[k] += points
        elif points < 0 and (k, p, r["task"]) in rejected:
            unpunished[k] -= points
    assert {k for x in (late, skipped, unpunished) for k in x} == {"theta", "ugemcutter", "deagle", "dartagnan"}
    assert set(skipped) == {"dartagnan", "deagle"} and set(unpunished) == {"ugemcutter"}
    for c in mt.components():
        k, row = c["key"], comp[("category", c["key"])]
        difference = Fraction(row["V_alone"]) - Fraction(row["own_score"])
        assert abs(difference - (unpunished[k] - late[k] - skipped[k])) <= Fraction(2, 100), k   # two decimals stored
    wv, = (r for r in mt.wrong_component_verdicts() if r["tool"] == "ugemcutter")
    return (f"For four components, v({{i}}) differs from the own score in the paper's Table 1. The own score sums\n"
            f"the points that the organizers gave the component's own run on the counted tasks. v({{i}}) is the score\n"
            f"of the best schedule that runs only this component, under CoOpeRace's rules:\n\n"
            f"- {sh['theta']} loses {f1(late['theta'])} points, {sh['ugemcutter']} {f1(late['ugemcutter'])} and "
            f"{sh['deagle']} {f1(late['deagle'])} for answers that come too late for CoOpeRace's budget.\n"
            f"- {sh['ugemcutter']} gains {f1(unpunished['ugemcutter'])} points. Its one wrong `true`, in "
            f"{wv['property']} after {f1(wv['cputime'])} s, is never accepted, because\n  WitnessLint rejects its "
            f"witness (`data/lint-rejected.tsv`).\n"
            f"- {sh['dartagnan']} loses {f1(skipped['dartagnan'])} and {sh['deagle']} {f1(skipped['deagle'])} points "
            f"on programs that call library functions because of which\n  CoOpeRace skips them (`data/guards.tsv`, "
            f"`data/guarded-calls.tsv`).")


def sign_counts() -> dict[str, list[int]]:
    out = {}
    rows = [r for r in interaction_rows() if r["game"] == "scheduled" and r["property"] in PROPS]
    for p in PROPS + ["all"]:
        rs = [r for r in rows if p == "all" or r["property"] == p]
        out[p] = [sum(r["index"] > 0 for r in rs), sum(r["index"] == 0 for r in rs), sum(r["index"] < 0 for r in rs)]
    return out


def b_interactions() -> str:
    sh = short()
    keys = [c["key"] for c in mt.components()]
    rows = [r for r in interaction_rows() if r["game"] == "scheduled"]
    idx = {(r["property"], r["i"], r["j"]): r["index"] for r in rows}
    stored = {(r["property"], r["i"], r["j"]): r["index"]
              for r in mt.read("paper-numbers/rq3-interactions.tsv") if r["game"] == "scheduled"}
    for k, v in idx.items():
        assert abs(Fraction(stored[k]) - v) <= Fraction(5, 1000), k
    pairs = [(keys[i], keys[j]) for i in range(len(keys)) for j in range(i + 1, len(keys))]
    body = [[sh[i], sh[j]] + [f1(idx[(p, i, j)]) for p in PROPS + ["category"]] for i, j in pairs]
    t = table(["i", "j"] + PROP_HEAD + ["category"], body, right=2)
    c = sign_counts()
    ct = table(["", *PROP_HEAD, "all"],
               [[name] + [str(c[p][k]) for p in PROPS + ["all"]]
                for k, name in enumerate(["positive", "zero", "negative"])])
    total = sum(c["all"])
    oracle_max = max(r["max_second_diff"] for r in interaction_rows() if r["game"] == "oracle")
    return (f"{t}\n\nThe signs of these indices, for the {total} combinations of {len(PROPS)} properties and "
            f"{len(pairs)} pairs:\n\n{ct}\n\nIn the oracle game, the largest second difference over all "
            f"properties and pairs is {f1(oracle_max)}, as the\nargument above predicts.")


def b_groups() -> str:
    units = heldout_units("rq2-heldout-groups.tsv")
    folds = heldout_units("rq2-heldout-provenance-folds.tsv")
    counted = tasks_per_group()
    assert set(units) == set(GROUPS), set(units) ^ set(GROUPS)
    for g in GROUPS:
        for p in PROPS:
            have = int(units[g][p]["cells"]) if p in units[g] else 0
            assert have == counted.get((g, p), 0), (g, p, have, counted.get((g, p), 0))
    part_of = {}
    for k, u in folds.items():
        for g in next(iter(u.values()))["groups"].split(","):
            part_of[g] = k
    assert set(part_of) == set(GROUPS)
    sizes = {g: sum(counted.get((g, p), 0) for p in PROPS) for g in GROUPS}
    order = sorted(GROUPS, key=lambda g: (-sizes[g], g))
    rows, long_lists = [], []
    for g in order:
        ds = GROUPS[g]
        dirs = ", ".join(f"`{d}`" for d in ds) if len(ds) <= LONG_LIST else f"{len(ds)} directories"
        if len(ds) > LONG_LIST:
            long_lists.append(f"- {g}: " + ", ".join(f"`{d}`" for d in ds))
        u = units[g]
        rows.append([g, dirs] + [str(counted.get((g, p), 0)) for p in PROPS] + [str(sizes[g]), part_of[g],
                     f1(norm_sum(u, "loss_raw")), str(sum(int(u[p]["wrong"]) for p in u))])
    ndirs = sum(len(ds) for ds in GROUPS.values())
    t = table(["family", "directories"] + PROP_HEAD + ["all", "part", "loss if held out alone", "wrong verdicts"], rows,
              right=2)
    return (f"{t}\n\nThe {len(GROUPS)} families cover all {ndirs} directories and all {sum(sizes.values())} counted "
            f"tasks. The families with more than {LONG_LIST} directories\nare:\n\n" + "\n".join(long_lists))


def b_parts() -> str:
    folds = heldout_units("rq2-heldout-provenance-folds.tsv")
    counted = tasks_per_group()
    sizes = {g: sum(counted.get((g, p), 0) for p in PROPS) for g in GROUPS}
    dealt = deal(sizes, len(folds))
    rows = []
    tot_h = tot_o = tot_l = Fraction()
    for k in sorted(folds):
        u = folds[k]
        groups = next(iter(u.values()))["groups"].split(",")
        assert all(dealt[g] == int(k) for g in groups), (k, groups)
        h, o, gap = norm_sum(u, "heldout_raw"), norm_sum(u, "opt_F_raw"), norm_sum(u, "loss_raw")
        assert o - h == gap
        tot_h, tot_o, tot_l = tot_h + h, tot_o + o, tot_l + gap
        rows.append([k, str(len(groups))] + [u[p]["cells"] if p in u else "0" for p in PROPS]
                    + [str(sum(int(u[p]["cells"]) for p in u)), f1(h), f1(o), f1(gap),
                       str(sum(int(u[p]["wrong"]) for p in u))])
    rows.append(["all", str(len(GROUPS))] + [str(sum(int(folds[k][p]["cells"]) for k in folds)) for p in PROPS]
                + [str(sum(sizes.values())), f1(tot_h), f1(tot_o), f1(tot_l), ""])
    return table(["part", "families"] + PROP_HEAD
                 + ["all", "held-out score", "opt(F) on the part", "gap", "wrong verdicts"], rows, right=1)


def heldout_summary() -> dict[str, dict[str, str]]:
    h = mt.by(mt.read("paper-numbers/rq2-heldout.tsv"), "protocol", "statistic")
    r19 = mt.by(mt.read("paper-numbers/rq2-heldout-random19-summary.tsv"), "statistic")
    return {"folds": h[("provenance folds (5)", "")], "groups": h[("one group out (19)", "")],
            "rand": h[("random folds (5), 20 seeds", "mean")], "rand_min": h[("random folds (5), 20 seeds", "min")],
            "rand_max": h[("random folds (5), 20 seeds", "max")], "r19": r19["mean"], "r19_min": r19["min"],
            "r19_max": r19["max"]}


def b_summary() -> str:
    s = heldout_summary()
    opt = Decimal(mt.read("paper-numbers/rq3-summary.tsv")[-1]["V_N"])
    rows = [["five parts of whole families", f1(s["folds"]["category"]), f1(s["folds"]["gap_category"]),
             s["folds"]["wrong"].split(".")[0]],
            ["five random parts of the same sizes: mean of 20 seeds (smallest and largest gap)",
             f1(s["rand"]["category"]),
             f"{f1(s['rand']['gap_category'])} ({f1(s['rand_max']['gap_category'])} to "
             f"{f1(s['rand_min']['gap_category'])})", s["rand"]["wrong"].split(".")[0]],
            ["each of the 19 families alone", f1(s["groups"]["category"]), f1(s["groups"]["gap_category"]),
             s["groups"]["wrong"].split(".")[0]],
            ["19 random parts of the families' sizes: mean of 20 seeds (smallest and largest gap)",
             f1(s["r19"]["category"]),
             f"{f1(s['r19']['gap_category'])} ({f1(s['r19_max']['gap_category'])} to "
             f"{f1(s['r19_min']['gap_category'])})", s["r19"]["wrong"].split(".")[0]]]
    fam = Decimal(s["folds"]["gap_category"]) - Decimal(s["rand"]["gap_category"])
    share = fam / Decimal(s["folds"]["gap_category"]) * 100
    return (table(["held out", "held-out score", "gap to opt(F)", "wrong verdicts"], rows)
            + f"\n\nThe gap is what opt(F) scores more on all tasks, where it has v(N) = {f1(opt)} points. For the "
            f"five parts of whole\nfamilies the gap is {f1(fam)} points larger than the mean for random parts of the "
            f"same sizes. These points are {share.quantize(Decimal('1'), rounding=ROUND_HALF_UP)}% of the\ngap, the "
            f"share that the paper attributes to unfamiliar families.")


BLOCKS = {
    "coalitions": b_coalitions,
    "shapley-sum": b_shapley_sum,
    "own": b_own,
    "example": b_example,
    "interactions": b_interactions,
    "groups": b_groups,
    "parts": b_parts,
    "heldout-summary": b_summary,
}


# ----------------------------------------------------------------------------------------------------------------
# Agreement with tables/numbers.tex


def macros() -> dict[str, str]:
    text = (mt.OUT / "numbers.tex").read_text()
    out = {}
    for name, val in re.findall(r"\\newcommand\{\\(\w+)\}\{(.*)\}", text):
        out[name] = val.replace(r"\xspace", "").replace(r"\ensuremath{-}", "-")
    return out


def agreements() -> list[tuple[str, str, str]]:
    """(macro, value in details.md, value of the macro) for every number the two describe alike."""
    keys, gg = games()
    full = 2 ** len(keys) - 1
    m = macros()
    inter = [r for r in interaction_rows() if r["game"] == "scheduled"]
    cat = [r for r in inter if r["property"] == "category"]
    most_neg = min(cat, key=lambda r: r["index"])
    gd = next(r for r in inter if r["property"] == "valid-memsafety" and {r["i"], r["j"]} == {"ugemcutter", "deagle"})
    c = sign_counts()
    folds = heldout_units("rq2-heldout-provenance-folds.tsv")
    s = heldout_summary()
    coal = coalition_rows()
    distinct = [r for r in coal if r["property"] == "no-data-race" or not int(r["mask"]) & 2]
    oracle_max = max(r["max_second_diff"] for r in interaction_rows() if r["game"] == "oracle")
    mine = {
        "numVN": f1(gg["scheduled"]["category"][full]),
        "numInteractPairs": str(sum(c["all"])),
        "numInteractPositivePairs": str(c["all"][0]),
        "numInteractMostNegCategory": f1(most_neg["index"]),
        "numInteractIndexGemcutterDeagleM": f1(gd["index"]),
        "numInteractMaxSecondDiffOracle": f1(oracle_max),
        "numHeldoutFolds": f1(sum((norm_sum(u, "heldout_raw") for u in folds.values()), Fraction())),
        "numHeldoutFoldsGap": f1(sum((norm_sum(u, "loss_raw") for u in folds.values()), Fraction())),
        "numHeldoutRandomGap": f1(s["rand"]["gap_category"]),
        "numHeldoutGroups": f1(s["groups"]["category"]),
        "numHeldoutGroupsGap": f1(sum((norm_sum(u, "loss_raw")
                                       for u in heldout_units("rq2-heldout-groups.tsv").values()), Fraction())),
        "numHeldoutRandomGroupsGap": f1(s["r19"]["gap_category"]),
        "numCoalitionFits": str(len(coal)),
        "numCoalitionFitsDistinct": str(len(distinct)),
        "numCoalitionFitSecondsDistinct": f1(sum(Decimal(r["fit_seconds"]) for r in distinct)),
    }
    assert {most_neg["i"], most_neg["j"]} == {"theta", "iekke"}, most_neg
    assert len(GROUPS) == 19 and len(folds) == 5 and len(keys) == 8
    return [(k, v, m.get(k, "missing")) for k, v in mine.items()]


# ----------------------------------------------------------------------------------------------------------------
# Rewriting details.md


def render(text: str) -> str:
    for name, fn in BLOCKS.items():
        pat = re.compile(rf"(<!-- BEGIN generated: {re.escape(name)} -->\n)(?:.*?\n)?(<!-- END generated: "
                         rf"{re.escape(name)} -->)", re.S)
        block = pat.search(text)
        if not block:
            raise SystemExit(f"details.md has no block {name}")
        text = f"{text[:block.end(1)]}{fn()}\n{text[block.start(2):]}"
    return text


def main() -> int:
    text = DETAILS.read_text()
    new = render(text)
    bad = [a for a in agreements() if a[1] != a[2]]
    for name, mine, macro in bad:
        print(f"disagreement: {name}: details.md {mine}, numbers.tex {macro}", file=sys.stderr)
    if "--check" in sys.argv[1:]:
        if new != text:
            print("details.md is older than the data: run python3 paper/tables/make_details.py", file=sys.stderr)
            return 1
        return 1 if bad else 0
    if new != text:
        DETAILS.write_text(new)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
