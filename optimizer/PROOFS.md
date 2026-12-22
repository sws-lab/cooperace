# Proofs of the optimizer's claims, and an audit of the code against them

Claude Opus 5.5 (`claude-opus-5-5`), 17 November 2026. Lean v4.35.0, mathlib v4.35.0.
Lean development: `../lean/FirstVerdict.lean` (statements in words) and `../lean/FirstVerdict/`
(`Model`, `Order`, `Weaken`, `Examples`). Tests: `tests/test_lemmas.py`.

## Answer

**Proved** (no `sorry`; axioms `propext`, `Classical.choice`, `Quot.sound` only; concrete instances by
`decide +kernel`): the code's evaluator equals the model; order independence of the running state and the
longest-path decomposition; the transposition cut with `eps` under the robust objective; admissibility of the node
bound (one model and robust); fastcore's task compaction; the cap theorem with the code's `burn_bound` and the
counterexample to the unqualified claim; the true restriction lemma, the exactness of the current
`Evaluator.restrict`, and a machine-checked counterexample to the old restriction; monotonicity; the oracle bound
under a slowest-model hypothesis and a counterexample without it; decomposition by property; fastcore's cap
dominance. Time and score are rationals (the code's floats embed exactly).

**Not mechanized**: the `nowrong` (never-wrong) variants of cap dominance and compaction; the equivalence of the
event sweeps (`core._children`, `fastcore._expand`) with the bound they compute (tested, not proved); the integer
grid arithmetic of `fastcore._grid`; float rounding (the proofs are in exact arithmetic).

**Findings beyond the known restriction bug** (which is fixed in `portfolio.py` and proved exact now):
1. *Fixed since the engines moved to integer ticks.* `core.caps_expressible` used `ceil(e - 1e-9)`, so an answer at
   `e` in `(k, k + 1e-9]` got the candidate cap `k < e` and `burn_bound` was not a bound (instance in
   `test_candidate_caps_float_edge_burn_bound`; Lean: `candCapPy_not_cover`). The candidate cap is now the exact
   ceiling of the tick time (`candCap_cover` holds; `test_candidate_cap_covers_its_answer`), and the instance's
   test passes instead of being an expected failure.
2. *Fixed since the engines moved to integer ticks.* The budget comparisons were float sums, which disagreed with
   the exact model on 88 of 100 tasks whose times sum exactly to the budget. Times, caps and the budget are now
   integer ticks of 10 ns held exactly, so sums and comparisons are exact and the transposition table's "same set,
   same state" holds exactly; the differential test agrees with the Lean `value` on all 300 instances.
3. The outer oracle (`oracle_rows`: an answer counts only if it fits in the slowest model) bounds the robust value
   only if one model is slowest. True for `1.0,1.3,1.3p` (times `1 + s·cpu` grow with `s`, the pessimistic model only
   removes answers, guards and gate are shared); `portfolio.Evaluator` now checks it at start (`slowest_model`, in
   ticks) and refuses otherwise, e.g. two models where neither is slower on every row (`oracle_all_needs_slowest`;
   Python `test_oracle_needs_a_slowest_model`).

## The model as the code implements it (fvlib.evaluate, core.evaluate)

On a task, per step `(tool, cap, accepted)`: active iff undecided and `el < B` (strict). It decides iff its verdict
is accepted, `e <= cap` and `el + e <= B` (an answer exactly at the budget counts), and scores its own row; else it
adds `min(e, cap)`. An accepted answer within its cap but past the budget adds `e` and so ends the task with 0.
`e = 1 + slack·cpu` if `cpu > 0`, else `cpu` (a guarded or 0-time row costs 0 without the 1 s); `inf` (no row, or
out of memory in the pessimistic model) runs to the cap. Robust objective: minimum over the models. The lemmas
assume times and caps ≥ 0 and not NaN, which the code does not check. Ties: `core.solve` keeps the first schedule
found with the value; `optimize.canonical` then moves caps only where every task's decider stays the same in every
model, which keeps the value (asserted there).

## Theorems (Lean names)

| name | statement (hypotheses) |
| --- | --- |
| `pyValue_eq` | the transcription of `evaluate` (state `el, dec, pts`) equals `value` |
| `runS_run_iff`, `runS_run_perm` | running with elapsed `e` after steps xs iff no step `ok` and `e = Σ cost < B`; hence a function of the multiset (costs ≥ 0) |
| `score_snoc`, `gain_perm`, `value_snoc`, `value_snoc_gain_perm` | value = sum of per-step gains, each a function of (set before, step) |
| `value_append`, `futureV_perm` | what a completion adds depends only on the prefix's set |
| `value_order_dependent` | the value itself depends on the order |
| `tt_cut` | σ' a permutation of σ, `value_m σ' ≤ value_m σ + ε` ∀m ⇒ `rvalue(σ'++τ) ≤ rvalue(σ++τ) + ε` ∀τ |
| `bound_admissible(_robust)` | ∀τ over `rest` with verdicts within options: `value(σ++τ) ≤ value σ + nodeUB σ`; robust: ≤ min_m of that |
| `score_eq_zero_of_irrelevant` | no fitting nonzero accepted answer left on a task ⇒ it adds 0 |
| `weak_score`, `score_earlier`, `value_weak` | lowering times / dropping non-positive steps loses at most `worstFit` of the result |
| `rvalue_weak_burn`, `cap_theorem` | caps lowered while keeping every accepted answer, or steps with none dropped: `rvalue σ ≤ rvalue σ' + W`, `W ≥ −Σ_k burnTask` (the code's `burn_bound`) |
| `candCap_cover` | expressible cap c (integer in [min_cap, B−2] or B), answer e ≤ c: `e ≤ max(min_cap, ⌈e⌉) ≤ c` (or B) |
| `cap_counterexample(_all)` | schedule worth 3 with a cap of 780 between answer times; every candidate-cap schedule ≤ 1; W = 32 |
| `value_remove_tool` | t without positive accepted answer, no other member with a negative accepted-capable answer within B ⇒ removing t does not lower the value |
| `buggy_restriction` | the old rule drops z; {a, z} has a schedule worth 1, every schedule over {a} (any caps) ≤ 0 |
| `valid_restrict_iff`, `Valid.mono` | tools without options never appear; schedules over S are schedules over T ⊇ S |
| `oracle_bound`, `oracle_bound_robust` | value ≤ Σ_k max_{t∈S} positive fitting answer; robust with the all-models oracle if a slowest model exists and scores agree |
| `oracle_all_needs_slowest` | robust value 1, all-models oracle 0 |
| `decomposition` | weights ≥ 0: per-property optima form an optimal joint choice |
| `cap_dominance` | c₁ ≤ c₂, no positive decision of t in (c₁, c₂], no negative fitting answer of `rest` from el + c₁ where t runs past c₁ ⇒ c₁ at least as good for every completion |
| `mem_allScheds`, `value_le_optC` | the enumeration contains every schedule over the given cap lists; `optC` bounds them |

## Audit (files read: core.py 13:21, fastcore.py 19:27, portfolio.py 18:48; re-read at the end: unchanged)

| place | lemma | hypotheses | verdict |
| --- | --- | --- | --- |
| core `evaluate` | `pyValue_eq` | times ≥ 0, exact arithmetic | justified (integer ticks; finding 2 fixed) |
| core `caps_expressible`, `Instance.caps` | `cap_theorem`, `candCap_cover` | candidate ≥ answer time | justified (exact ceiling of ticks; finding 1 fixed) |
| core `burn_bound` | `rvalue_weak_burn` | candidates cover | justified (finding 1 fixed) |
| core `Instance.P`, `_ub`, root bound | `bound_admissible`, `oracle_bound` | union of options, `E + el <= B` | justified |
| core `_children` event sweep, `th + 1e-7` | `bound_admissible` | sweep = `_children_dense` (tested) | justified (tolerance only raises the bound) |
| core `bd <= best_v + eps`, `bnds > best_v + eps` | `bound_admissible_robust` | scores on a grid coarser than eps (raw scores are integers) | justified under an assumption the code does not check |
| core leaf update `(g + gains).min(0)` | `value_snoc` | — | justified |
| core `seen[_tt_key(prefix)]`, `p >= ch.g - eps` | `tt_cut`, `runS_run_perm` | exact sums; loss ≤ eps per level | justified (integer ticks; finding 2 fixed) |
| core/fastcore `_tt_key` under `max_changes`: the set and the order of ref's tools in the prefix | `tt_cut`; `changes` depends on a prefix only through its set and that order | — | justified, not mechanized (finding 4) |
| core `_child_state` | `runS_run_iff` | — | justified |
| core seeds (caps in candidates, `value`) | `Valid.mono` | — | justified |
| core time-limit `open_bound` | `bound_admissible_robust`, `tt_cut` | a cut node's bound ≤ its dominator's | justified |
| fastcore `_expand` task compaction (`CANDNZ`) | `score_eq_zero_of_irrelevant` | joint over siblings with the same `rem` | justified (nowrong part by inspection) |
| fastcore `_expand` keep, `_unsafe` | `cap_dominance` | group = equal positive-decision counts per model; unsafe as the lemma | justified (nowrong variant by inspection) |
| fastcore `_grid`, `_qright` | — (`c ≥ e ⇔ c ≥ ⌈e⌉` for integer c) | integer grid | justified, not mechanized |
| fastcore `target`, `lower` cuts | `bound_admissible_robust` | — | justified (`lower` returns an empty schedule with value v, as documented) |
| fastcore TT, leaves, sibling leaves | `tt_cut`, `value_snoc` | as core | as core |
| portfolio `restrict` | `valid_restrict_iff` | — | justified (the earlier rule: `buggy_restriction`) |
| portfolio cache key `_key(p, restrict, fold)` | `valid_restrict_iff` | candidate caps depend only on the tool's rows | justified |
| portfolio `oracle_rows`, `_bound_vectors`, enumeration above `thr` | `oracle_bound_robust` | a slowest model, shared scores | justified (finding 3; the slowest model is checked at start) |
| portfolio `ub(s)` with cached `bound` | solver certificate | — | justified |
| portfolio `_seeds` from subsets | `Valid.mono` | — | justified |
| portfolio `total_many`, `norm` | `decomposition` | weights `avg/NT > 0` | justified |
| portfolio n-sets only, `free` ⊆ usable | `Valid.mono`, `valid_restrict_iff` | — | justified |

Counts (after findings 1, 2 and 4 were fixed): 24 justified, 1 justified under an unchecked assumption, 0 wrong.

4. *Fixed.* Under `--near REF --max-changes K` the table was keyed by the prefix's set alone. The
   value a completion adds depends only on the set (`futureV_perm`), but `changes(REF, σ ++ τ)` depends on the
   order of REF's tools in σ (the moves, `|common| − LCS`). So a reordering further from REF, reached first with
   the same score, cut the only prefix whose completions stay within K. Instance (3 tools, 3 tasks, one model,
   `test_core.test_tt_key_under_change_limit`): A, B, C each decide one task (5, 5, 20 s, 2 points), REF = [A, B,
   C cap 10], K = 1; the optimum 6 is [A, B, C cap 20] (one cap change), both engines returned 4 as exhaustive.
   The key is now the set and the order of REF's tools in the prefix: two prefixes with equal keys have equal
   changes to REF for every completion (inserted, removed and changed tools are set functions; the LCS of REF's
   order with `so_σ ++ so_τ` depends on σ only through `so_σ`), so the cut is exact. Cap dominance was already off
   under the limit (dominating and dominated caps differ in changes).

## Tests (`tests/test_lemmas.py`)

Brute force on random instances (3 to 5 tools, wrong, zero-score, no-row and guarded rows, 1 to 3 models) with an
independent evaluator (itself checked against `core.evaluate`): state and gain order independence; the transposition
cut on `core._child_state` nodes; the bounds of `core._children` and `fastcore._expand` at random nodes against
completions with candidate and other caps; the cap theorem over all integer caps; `fastcore._expand`'s dropped caps
against a kept lower cap for every completion; `fastcore.solve` against brute force; `portfolio.Evaluator`: restrict
exact, oracle bound, monotonicity; the true restriction lemma over all integer caps; the Lean counterexamples
(restriction, caps, oracle, order) transcribed. Differential (`LEAN_DIFF=1`, about 30 s): 300 instances exported as
Lean terms (the tick rationals) and evaluated with `value` by `lake env lean`; all 300 agree (the test asserts it).

## Rebuild

```
cd lean && lake build FirstVerdict
python -m pytest -q -p no:cacheprovider optimizer/tests/test_lemmas.py   # LEAN_DIFF=1 for the differential test
```
The differential test writes `Diff.lean` (0.6 MB) and `diff-result.json` to `LEAN_DIFF_OUT` (default `lean-diff/`).

## The Lean engine: the optimizer as a verified program

Claude Opus 5.5 (`claude-opus-5-5`), 17–18 November 2026. Lean v4.35.0, mathlib v4.35.0. Code:
`../lean/FirstVerdict/Exec/Basic.lean` (Lean core and `Std` only: model with integer times, search
state, bounds, cap dominance, compaction, the search's fast layer, `solveBB`, `refOpt`, the never-wrong transform
`nwInst`), `Exec/Main.lean` and `Exec/Json.lean` (JSON reader and printer, candidate caps, clock,
`solve`/`eval`/`serve`; not verified). Proofs: `ExecProof/Scale.lean`, `Sweep.lean`, `Fast.lean`, `Search.lean`,
`NoWrong.lean`, `Near.lean` (the change limit; code `Exec/Near.lean`). Binary `fvopt`; bridge `leanengine.py`. No `sorry`; every theorem
below depends on `propext`, `Classical.choice`, `Quot.sound` only (`childSt_stOf`: `propext`, `Quot.sound`);
no `native_decide`.

| name | statement |
| --- | --- |
| `runS_scale`, `valueN_eq`, `fN_eq` | with `u > 0` units per second, the integer run, evaluator and objective are `runS`, `value`, `rvalue` of the scaled model |
| `valueN_append_le`, `exactB_adm` | the integer node bound bounds every completion (`bound_admissible` through the scaling) |
| `Rep.child`, `Rep.cmp`, `exactB_rep`, `cb_rep`, `gain_rep` | a search state represents its prefix (per model its value and a sublist of its running tasks omitting only tasks no remaining tool can still change); child steps and compaction keep this, and all sums on it equal those on the full state |
| `cap_dom_N`, `mem_evalKids` | cap dominance in the integer, robust form; each child of the specification `evalKids` has its objective as value, its child bound bounds every completion, a dominated child has an undominated sibling at least as good |
| `evalKidsS_eq`, `perNew_eq`, `evalKidsF_eq` | the earlier sorted sweeps equal `evalKids` (still proved; no longer on the search's path) |
| `Prep`, `tab_pth`, `tab_rth`, `tab_nth`, `tab_ie`, `posT_eq`, `nthT_eq`, `ubT_eq`, `negTT_eq`, `relT_eq`, `cmpT_eq`, `ustarT_eq`, `exactBT_eq` | with the tables of `mkTab` (`Prep I`: `I.tab = mkTab I`), every bound threshold read from a table row equals the specification's (`posN`, `nthr`, `ubTaskF`, `negT`, `relB`, `cmp`, `ustar`, `exactB`); entries are read only for indices in range, otherwise the functions fall back to the specification |
| `lowIdx_iff`, `bucket_eq`, `passB_eq`, `perB_eq` | the bucket sweep: a binary search gives each item's bucket among the sorted caps, and the prefix sums of the buckets filled in one pass over the running tasks (any order) are, per cap, the sums of the items with key `≤` the cap; so one model's gains, child bounds and positive counts are `gainAux`, `cbAux`, `posCntAux` at every cap |
| `evalKidsB_eq` | the search's children (`evalKidsB`) are exactly `evalKids` (values, child bounds, dominators), each paired with its values per model (`childG`) |
| `ubSumT_eq`, `aboveT_eq`, `stepRunT_eq`, `childStT_eq`, `kidStepT_eq`, `mem_candsAtT` | a candidate's node-bound test and child state computed from the carried values equal `exactAboveP` and `childSt`, so the search's child step is `kidStep`; the candidates are the children that pass the cut, in some order |
| `mapS_eq`, `zipWithS_eq`, `colZipS_eq`, `minZipS_eq`, `sortCapsT_eq` | the plainly recursive list functions and the sort that skips sorted input are the library ones |
| `childG_eq`, `exactAboveP_eq` | a candidate's values and node-bound test computed from the parent equal those of the built child |
| `tt_cover` | a table entry with the same steps and at least the values in every model covers the prefix (`futureV_perm`) |
| `dfs_spec` | under `Prep I`, the search keeps an attained incumbent and a sound table; every completion is at most `max(incumbent, L, openB)`, where `openB` is the largest bound of a subtree left unexplored by the stop request or node limit |
| `solveBB_correct` | `solveBB` (which computes the tables, `withTab_prep`) returns a schedule with the listed options and candidate caps and `rvalue` equal to the value; complete or not, every such schedule has `rvalue ≤ max(value, L, openB)`; if complete, `≤ max(value, L)` (without `L`: the maximum) |
| `solveNW_correct`, `refNW_correct` | never-wrong: on `nwInst I` (wrong rows score `-(1 + nK·Σ|score|)`) the returned schedule decides nothing wrongly in any model, its value in `I` is the returned value, and no wrong-free schedule is better (with the same open-bound and early-stop forms) |
| `changesN`, `changesLB_le` | `changesN ref σ` is `core.changes` (the same formula: inserted + removed + cap and verdict changes + `|common| − LCS`, LCS by the same table; equal by the differential tests, not proved to be the least number of moves); `changesLB` (inserted + changed of a prefix) is at most `changesN` of every extension |
| `lowV_lt` | `-(1 + nK·Σ|score|)` is below every schedule's value |
| `dfsF_spec` | the search with leaves accepted only if `feas` holds and prefixes cut only where `prune` implies no feasible extension: the incumbent is a feasible schedule with its value or the low start, and every feasible completion is at most `max(incumbent, L, openB)` (any `feas`, `prune`) |
| `solveNear_correct` | `solveNear` returns either a schedule with the listed options and candidate caps, within `K` changes of `ref`, whose `rvalue` is the value, or none (value below every schedule's); complete or not, every such schedule within the limit has `rvalue ≤ max(value, L, openB)`; if complete, `≤ max(value, L)` |
| `serve_prep`, `refOpt_correct` | `serve` calls `solveBB` on the restricted (and, for never-wrong, transformed) instance, so `solveBB_correct` and `solveNW_correct` cover it; the enumeration returns the maximum and a schedule attaining it |

`dfs_spec` and `solveCore_spec` assume `Prep I` (the tables). `solveBB` computes them, and `serve` calls `solveBB`
(`serve_prep`).

Devices of the search (all in the default binary; none is unverified):

| device | status |
| --- | --- |
| node bound at a candidate, model by model, from the parent's lists and the carried values | verified (`exactB_adm`, `exactAbove_iff`, `exactAboveP_eq`, `aboveT_eq`) |
| child bound at the parent (two events per task), by the bucket sweep | verified (`cb_model`, `perB_eq`, `evalKidsB_eq`) |
| bound thresholds, relevance and cap-dominance thresholds from per-instance tables | verified (`Prep`, `posT_eq` … `ustarT_eq`) |
| cap dominance (fastcore `_keep`) | verified (`cap_dom_N`, `domWalk_spec`, `mem_evalKids`) |
| relevance compaction (fastcore `CANDNZ`, per model) | verified (`Rep`, `cmpT_eq`) |
| leaves raise the incumbent; candidates by child bound, at the root the 16 best re-ordered by exact bound | verified (any order: `mem_candsAtT`) |
| transposition table (at most `--tt-max` keys, default 300000) | verified (`tt_cover`, `TTInv`); `--no-tt` turns it off |
| warm start, early stop (`target`, `lower`), node limit, open bound | verified (`solveBB_correct`) |
| time limit `--time-limit-ms`: a stop function asked at every node | verified for every stop function; it reads the clock through `implemented_by` (`Main.lean`), the only unverified part; `leanengine` kills the process group 10 s after the limit |
| never-wrong objective (`--nowrong`, `serve` field `nowrong`) | verified (`solveNW_correct`); cap dominance stays sound because wrong rows have negative scores |
| change limit (`fvopt solve --near REF.json --max-changes K`, `leanengine.solve(ref=, max_changes=)`) | verified (`solveNear_correct`): a separate search `solveNear`, without the transposition table and cap dominance; not with `--nowrong`, not in `serve` |

The trusted base besides the kernel: the Lean compiler and runtime (including `Std.HashMap`, `Array.ofFn`,
`Array.modify`, and the `@[csimp]` replacements of `List.mergeSort`, `filterMap`, `flatMap`), `Main.lean` and
`Json.lean` (JSON reading and printing; the candidate caps, which the theorems take as given lists: `candCap_cover`
and `cap_theorem` relate them to all expressible caps; `serve`'s restriction to a tool subset, which empties the
other tools' options; the clock), and the bridge (export of `core.Instance.Et` ticks and `OK` flags, mapping back of
schedules). Values are `Int` and times `Nat` (arbitrary precision: small values are unboxed scalars in the
generated C, larger ones fall back to big numbers), so there is no machine-integer overflow to exclude.
`tests/test_leanengine.py` checks the whole path against `core`, including never-wrong.
