# Proofs behind the optimizer

Written by Claude Opus 5.5 (`claude-opus-5-5`) and revised by Claude Opus 5.6 (`claude-opus-5-6`).

After an exhaustive search, the optimizer claims that no schedule scores higher than the one it returns, in its
[model](README.md#the-model) and over the caps that it considers. This document says which facts behind this claim are
proved in Lean, which part of the Python code relies on which of them, and what is only tested.
[`../lean/README.md`](../lean/README.md) explains the Lean files and how to build them.

There are two kinds of proof:

- **Facts about the model.** The engines `core.py` and `fastcore.py` are Python programs without a proof of their own.
  Each step of their search, such as a bound or a cut, relies on a fact about schedules. These facts are proved, with
  the exceptions [below](#what-is-not-proved). That the code uses them correctly rests on reading and on tests.
- **A proof of a program.** `fvopt`, the engine written in Lean, is itself proved correct ([The Lean
  engine](#the-lean-engine)).

In the code and in the Lean files a component is called a tool.

## The model in detail

`core.evaluate` and `fvlib.evaluate` implement the [model](README.md#the-model). Four details matter for the theorems:

- An answer exactly at the budget counts.
- An accepted answer within its cap but after the budget ends the task with 0 points.
- The time of a row is `1 + slack * cpu`. It is 0 if its CPU time is 0 or a guard rules the tool out on the task. It is
  infinite if the row is missing or, with pessimistic memory, if the tool ran out of memory; the tool then runs to its
  cap.
- With several time models, the value of a schedule is the lowest of its values under them, the robust value.

The theorems assume that times and caps are not negative. The Python engines do not check this; the export to `fvopt`
does. Among schedules of equal value, an engine returns the first one that it finds. `optimize.canonical` then moves
each cap to the lowest candidate with which every task keeps its deciding tool in every time model, so the value stays
the same.

## Which theorem justifies which code

The comment in [`../lean/FirstVerdict.lean`](../lean/FirstVerdict.lean) states the theorems about the model with their
hypotheses. The conditions in the table are those of the [next section](#what-the-code-must-keep).

| Code | Fact that it relies on | Theorem |
|---|---|---|
| `core.evaluate` | Its result is the value of the schedule in the model (condition 2). | `pyValue_eq` |
| `core._cap_of_ticks`, `Instance.caps` | It is enough to try the answer times, rounded up, as caps, except for a gain of at most `core.burn_bound`. This is not one theorem; it follows from two of them by the argument in condition 1. The gain can be positive (`cap_counterexample_all`). | `cap_theorem`, `candCap_cover` |
| `core.burn_bound` | Lowering caps without losing an accepted answer costs at most the sum over the tasks of the worst penalty that an accepted answer can bring. | `rvalue_weak_burn` |
| `core._ub`, `core._children` and the cuts of `core.solve` against the best value so far | No completion of a prefix scores more than the prefix plus, for each running task, the best score that a remaining tool can still earn within the budget. | `bound_admissible_robust`; at the root `oracle_bound` |
| `core.solve`: children as new best schedules | The value of a child is the value of the prefix plus the gain of the new step. | `value_snoc` |
| `core._child_state` | A task is running after some steps if none of them decided it, and the time used is the sum of their times. | `runS_run_iff` |
| `core.solve`: the transposition table `seen` | What a completion adds depends only on the set of the steps before it. A prefix can be skipped if a prefix with the same steps scored at least as much in every time model (condition 2). | `tt_cut`, `runS_run_perm`, `futureV_perm` |
| `core._tt_key` under a change limit | The same, and the two prefixes have the same changes after every completion (condition 4). | not mechanized |
| `core._changes_lb` | The changes in a prefix remain in every completion. | `changesLB_le` (of [the Lean engine](#the-lean-engine)); for moves not mechanized |
| `core.solve`: `open_bound` after a time or node limit | The bounds of the open prefixes bound everything that was not explored. A skipped prefix is covered by the earlier prefix with the same steps. | `bound_admissible_robust`, `tt_cut` |
| `core.solve`: seeds; `portfolio.Evaluator._seeds` | A schedule for some of the tools is a schedule for all of them. | `Valid.mono` |
| `fastcore._expand`: tasks left out (`CANDNZ`) | A task adds nothing if no remaining tool has an accepted answer on it that fits and scores other than 0. | `score_eq_zero_of_irrelevant` |
| `fastcore._expand`: caps left out (`keep`, `_unsafe`) | Of two caps with the same positive decisions, the lower one is at least as good, unless a remaining tool can use the time saved for an answer with a negative score. | `cap_dominance` |
| `fastcore.solve`: `target` and `lower` | The bounds that justify the cut against the best value also justify a cut against a given value. | `bound_admissible_robust` |
| `portfolio.Evaluator.restrict` and `_key` | A tool from which no verdict is accepted appears in no schedule (condition 5). | `valid_restrict_iff` |
| `portfolio.Evaluator.oracle_rows`, `portfolio.search` | A schedule scores at most the sum over the tasks of the best score that one of its tools earns there (condition 3). | `oracle_bound_robust` |
| `portfolio.search`: only sets of exactly `n` usable tools | A larger set of tools is at least as good. | `Valid.mono` |
| `portfolio.Evaluator.total_many` | Optimal schedules of the single properties are optimal together. | `decomposition` |

## What the code must keep

The facts above hold for the code under five conditions. Each has an example that shows what goes wrong without it.

### 1. A candidate cap admits its answer

The candidate caps are enough, except for a gain of at most `core.burn_bound`, by this argument: take any schedule with
whole-second caps and lower each cap to the highest candidate that is not above it, or drop the step if there is none.
Each answer within the old cap is within the new one, because its own candidate lies between its time and the old cap
(`candCap_cover`). Such a change loses at most `core.burn_bound` (`cap_theorem`).

For this, the answer times have to be rounded up exactly (`test_candidate_cap_covers_its_answer`). With a tolerance, as
in `ceil(e - 1e-9)`, an answer at 100.0000000005 s would get the cap 100 s and be lost, and `core.burn_bound` would not
bound what other caps can add (`candCapPy_not_cover`, `test_candidate_caps_float_edge_burn_bound`).

### 2. Times are whole numbers

Times, caps and the budget are whole numbers of ticks of 10 ns (`core.TICKS`), so sums and comparisons are exact. In
seconds with floating-point numbers, 1.1 + 2.2 + 866.7 is 870, the budget, but 1.1 + 866.7 + 2.2 is more. Rounding would
decide whether the last answer counts, and the time used would depend on the order of the steps, while the transposition
table relies on equal sets of steps giving equal states.

The search rounds only when it converts the times of the table to ticks. This changes nothing if the CPU times are in
microseconds and the slack has at most two decimals. `fvlib.evaluate`, which computes the scores of the reports, uses
floating-point seconds.

### 3. With several time models, one is the slowest

`portfolio.py` compares sets of tools by the best answer for each task that fits the budget in the slowest time model.
This bounds the robust value only if one model is the slowest on every row: its times are at least those of every other
model, and every answer in it is also one in the others. Without such a model, even the bound that counts the answers
that fit in every model can be 0 where the robust value is 1 (`oracle_all_needs_slowest`,
`test_oracle_needs_a_slowest_model`). `portfolio.slowest_model` checks the condition at the start and refuses other
models. The models `1.0,1.3,1.3p` satisfy it: a higher slack only lengthens times, and pessimistic memory only lengthens
times and removes answers.

### 4. Under a change limit, the table key contains an order

With `--near REF --max-changes K`, the set of steps is not enough as the key of the transposition table, because the
number of moves from REF depends on their order. The key is therefore the set together with the order of those tools
that REF has.

In the example of `test_tt_key_under_change_limit`, the tools A, B and C decide one task each, after 5, 5 and 20 s, for
2 points. REF is A, B, C with a cap of 10 s for C, and `K` is 1. The best schedule within the limit is A, B, C with a
cap of 20 s for C and scores 6. With the set alone as the key, the prefix B, A would cut the prefix A, B if it came
first. But B, A already contains a move, so C with another cap cannot follow it within the limit, and the search would
return 4.

The key is sufficient. Which tools are added, removed or changed depends only on the set. The number of moves is the
number of common tools minus the length of the longest common subsequence of the two orders, and the prefix contributes
to it only the order of REF's tools. Cap dominance is switched off under a change limit, because the two caps that it
compares can differ in their changes.

### 5. Tools without a positive answer stay

`restrict` leaves out only tools from which no verdict is accepted. A tool that never scores can still be useful: it can
decide a task with 0 points before another tool answers wrongly (`buggy_restriction`,
`test_buggy_restriction_counterexample`). Leaving it out is right if no other tool has an accepted wrong answer within
the budget (`value_remove_tool`).

## What is not proved

| Claim about the Python code | What supports it |
|---|---|
| The sweeps in `core._children` and `fastcore._expand`, which compute the bounds for all caps of a tool at once, give the bound of the theorem. | tests against the direct computation, `core._children_dense` (`test_event_sweep_bound_equals_dense_matrices`, `test_children_equal_core`) |
| `fastcore._grid` and `_qright` find the right positions in the grid of caps. | `test_children_equal_core` |
| Under a change limit, the table key and the bound on the changes cut no schedule that is needed. | condition 4; tests against brute force (`test_never_wrong_and_change_limit`, `test_tt_key_under_change_limit`) |
| For the never-wrong objective, the tasks and caps that `fastcore.py` leaves out do not matter. For `fvopt` this is proved. | tests against `core.py` and brute force (`test_equals_core_synthetic`, `test_equals_brute_force_and_change_limit`) |
| The candidate caps are enough, except for a gain of at most `core.burn_bound`. | the argument in condition 1; tests against all whole-second caps (`test_cap_theorem_with_burn_bound`). On a grid of several seconds, as in [`gridopt.py`](../derivations/svcomp27/gridopt.py), the argument is the same, but `candCap_cover` is stated for whole seconds only. |
| The search is exact under the time model `--robust final`. The Lean model has no costs at the start and no overruns at the caps. | tests against brute force (`test_additive_terms`) |
| Comparisons with the tolerance `eps` (10⁻⁶) lose nothing. | The scores of SV-COMP are whole numbers. The Python engines do not check this; the export to `fvopt` does. |

`tests/test_lemmas.py` checks the theorems on the Python code: it compares the code with brute force on small random
instances that contain wrong, unconfirmed, missing and guarded rows. One test compares `core.evaluate` with the Lean
definition of `value`; it needs `LEAN_DIFF=1` and `lake build` in `../lean`. [README.md](README.md#tests) says how to
run the tests.

## The Lean engine

[`../lean/README.md`](../lean/README.md) states the [main theorem](../lean/README.md#the-main-theorem) about `fvopt`,
`solveBB_correct`, and [what is not proved](../lean/README.md#what-is-not-proved) about the program. This table lists
the theorems behind the parts of its search. The search is in `Exec/Basic.lean` and `Exec/Near.lean` of
`../lean/FirstVerdict/`. The proofs are in `ExecProof/`, where a comment at the top of each file summarizes it.

| Part of the search | What is proved | Theorems |
|---|---|---|
| whole numbers instead of seconds | With `u > 0` units per second, the run, the evaluator and the objective are those of the scaled model. | `runS_scale`, `valueN_eq`, `fN_eq` |
| the state of a node | It represents its prefix: per time model the value, and the running tasks without those that no remaining tool can change (`CANDNZ` in `fastcore.py`). | `Rep`, `Rep.child`, `cmpT_eq` |
| the bound of a node | No completion is above it. | `exactB_adm`, `exactAbove_iff` |
| the children of a node, for all caps in one pass over the tasks (the bucket sweep) | Their values and bounds are those of the specification `evalKids`, and the bounds hold for every completion. | `perB_eq`, `evalKidsB_eq`, `mem_evalKids`, `cb_model` |
| faster computation: thresholds from tables that are computed once per instance, and the bound test and the state of a child from its parent | It gives the same children as `evalKids`. | `cmpT_eq`, `childG_eq`, `exactAboveP_eq`, `kidStepT_eq` |
| cap dominance (`keep` in `fastcore._expand`) | A child that is left out has a sibling that is kept and at least as good for every completion. | `cap_dom_N`, `domWalk_spec`, `mem_evalKids` |
| the order of the children: by their bounds, at the root the best 16 by the bounds of their own states | Any order is correct. | `mem_candsAtT` |
| the transposition table, with at most `--tt-max` keys (off with `--no-tt`) | An entry covers every prefix with the same steps and no higher value in any time model. | `tt_cover`, `TTInv` |
| the whole search with seeds, early stop (`target`, `lower`), node limit and time limit | The main theorem. It holds for every function that the search asks whether to stop. | `dfs_spec`, `solveBB_correct` |
| the never-wrong objective (`--nowrong`) | The result is the best schedule without a wrong decision in any time model. Wrong rows get a large penalty, so cap dominance stays correct. | `solveNW_correct`, `refNW_correct` |
| the change limit (`--near`, `--max-changes`), a search without transposition table and cap dominance | The result is the best schedule within `K` changes, if there is one. The changes are counted by the formula of `core.changes`; that this is the least number of changes is not proved. | `changesLB_le`, `lowV_lt`, `dfsF_spec`, `solveNear_correct` |
| `serve` | The theorems about `solveBB` apply to the instance restricted to the tools of the request. | `serve_prep` |
| `--ref` | The enumeration returns an optimal schedule. | `refOpt_correct` |

Values are `Int` and times are `Nat`, which cannot overflow. Besides the compiler, the program relies on the compiled
code of Lean's library, in particular `Std.HashMap`, `Array.ofFn`, `Array.modify` and the replacements (`@[csimp]`) of
`List.mergeSort`, `filterMap` and `flatMap`. `leanengine.py` ends the process 10 s after the time limit if it has not
stopped by itself. `tests/test_leanengine.py` compares the whole path, including export and import, with `core.py`.
