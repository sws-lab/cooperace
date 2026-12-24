import FirstVerdict.Examples

/-!
# FirstVerdict: the first-verdict schedule model and the claims its optimizers rely on

Formalizes how a schedule of CoOpeRace's components (here: tools) runs and what it scores, as
`evaluate` in `optimizer/fvlib.py` and `optimizer/core.py` computes it, and proves the facts that the
Python searches use: the exact optimizer `core.py`, its faster twin `fastcore.py` and the portfolio
search `portfolio.py`. The optimizer written in Lean is in `Exec/`, its proofs are in `ExecProof/`
(see `README.md`). Namespace `FirstVerdict`; no `sorry`; the axioms are `propext`,
`Classical.choice`, `Quot.sound` (see the `#print axioms` lines below). Concrete instances are
checked with `decide +kernel`.

## Model (`Model.lean`)

Per task and time model, a tool's row is `(verdict ∈ {tt, ff, none}, time, score)`; `time` is
the code's `1 + slack · cpu` (its `inf` is any time above every cap and above `B`). A step is
`(tool, cap, accepted verdicts)`; `none` is never accepted. On one task a step is `ok` when its
verdict is accepted and `time ≤ cap`, and takes `min time cap`. `runS B el` runs the steps from
elapsed time `el`: while `el < B`, an `ok` step with `el + time ≤ B` decides (its row's score);
any other step adds its time. `value` sums the points over the tasks; `rvalue` is the minimum
over a nonempty family of models (the robust objective).
Choices made by the code and kept here: an accepted answer exactly at the budget (`el + e = B`)
counts; a task is alive only while `el < B` (strict); an accepted answer within its cap that does
not fit the budget ends the task with 0 (it adds `e`, so `el > B`); a tie between equal values is
no part of the model. Times and caps are rationals here; `core.py` and `fastcore.py` compute with
whole ticks of 10 ns, so their sums and comparisons are exact, and `fvlib.py` uses floats.

* `pyEval_eq`, `pyValue_eq`: a line-by-line transcription of `fvlib.evaluate` (vector state
  `el, dec, pts`; without the additive time model) gives exactly `runS`'s points on every task.

## Order independence (`Order.lean`; hypothesis: times and caps ≥ 0)

* `runS_run_iff`: after steps `xs` a task is running with elapsed `e` iff no step of `xs` was `ok`,
  `el + Σ cost < B` and `e = el + Σ cost`. `runS_run_perm`: hence this state depends only on the
  multiset of steps. What depends on the order: which step decides, hence the value
  (`value_order_dependent`), and how a task that is not running ended.
* `score_snoc`, `gain_perm`, `value_snoc`, `value_snoc_gain_perm`: appending a step adds a gain
  that is a function of the *set* of earlier steps and the step — a longest path over step sets.
* `value_append`, `futureV_perm`: what a completion adds after a prefix depends only on the
  prefix's set.
* `tt_cut`: if `σ'` is a permutation of `σ` and `value_m σ' ≤ value_m σ + ε` in every model `m`,
  then `rvalue (σ' ++ τ) ≤ rvalue (σ ++ τ) + ε` for every `τ` (the transposition-table cut of
  `core.solve`/`fastcore.solve`, with their `eps`).

## Bounds (`Order.lean`, `Weaken.lean`)

* `bound_admissible`, `bound_admissible_robust`: for a prefix `σ` and every completion `τ` whose
  tools are in `rest` with verdicts within the tool's options `U`,
  `value (σ ++ τ) ≤ value σ + nodeUB σ`, `nodeUB` = per running task the best positive score of a
  `rest` tool whose `U`-accepted answer fits from the task's elapsed time (`core._ub`); for the
  robust objective, `rvalue (σ ++ τ) ≤ min_m (value_m σ + nodeUB_m σ)`.
* `score_eq_zero_of_irrelevant`: a task on which no `rest` tool has a fitting accepted answer with
  a nonzero score contributes 0 to every completion (`fastcore`'s task compaction).
* `oracle_bound`: one model, `value σ ≤ Σ_k max_{t ∈ S} pos t k 0` for every schedule over `S`.
* `oracle_bound_robust`: the oracle that counts an answer only if it fits in *every* model bounds
  `rvalue` if some model is slowest (an answer accepted and within `B` there is so in every model)
  and scores agree across models. `oracle_all_needs_slowest`: false without a slowest model
  (`portfolio.py` checks that there is one).

## Weakening, caps, restriction, dominance (`Weaken.lean`, `Examples.lean`)

* `weak_score`: if `ys` is `xs` with steps weakened pointwise (no more time, no new `ok`, same
  score when both `ok`, a lost `ok` had score ≤ 0) or dropped (`ok` only with score ≤ 0), and `ys`
  starts no later, then `score xs + worstFit ys ≤ score ys`, `worstFit` = min of 0 and the scores
  of the `ok` steps of `ys` that fit from its start. `score_earlier`: the same steps started earlier.
* `value_weak`, `value_weak_burn`, `rvalue_weak_burn`: on schedules, the loss is at most
  `W = -Σ_k burnTask k` (the code's `burn_bound`).
* `cap_theorem`: lowering every cap to a value that keeps the accepted answers within it, or
  dropping a step with none, gives `rvalue σ ≤ rvalue σ' + W`; `candCap_cover`: for an
  expressible cap `c` (integer in `[minCap, B-2]`, or `B`) and an answer at `e ≤ c`, `e ≤ max(minCap,
  ⌈e⌉) ≤ c` (or `B`). Together, though not stated as one theorem: the optimum over all expressible
  caps exceeds the optimum over the candidate caps by at most `W`. `cap_counterexample`: without `W`
  false (3 against 1, `W = 32`). `candCapPy_not_cover`: rounding with a tolerance, `⌈e - 10⁻⁹⌉`,
  can give a cap below the answer time (100 for `e = 100 + 5·10⁻¹⁰`).
* `value_remove_tool` (restriction, true form): dropping the steps of a tool `t` with no accepted
  positive answer does not lower the value if no other tool of `S` has an accepted-capable answer
  with a negative score within `B` (otherwise the loss is ≤ `W` of the others).
  `buggy_restriction`: dropping a tool only because it has no positive accepted answer lowers the
  optimum from ≥ 1 to ≤ 0 (over all caps). `valid_restrict_iff`: dropping tools with no option is
  exact. `Valid.mono`: schedules over `S` are schedules over `T ⊇ S` (monotonicity).
* `decomposition`: with weights ≥ 0, per-property optimal schedules form an optimal joint choice.
* `cap_dominance` (`keep` in `fastcore._expand`): `(t, c₁, a)` is at least as good as `(t, c₂, a)`,
  `c₁ ≤ c₂`, for every completion over `rest`, if on every running task the answers of `t` in
  `(c₁, c₂]` that would decide score ≤ 0 and, where `t` runs past `c₁` with `el + c₁ < B`, no `rest`
  tool has a negative accepted-capable answer fitting from `el + c₁`.
* `mem_allScheds`, `value_le_optC`: the enumeration `allScheds` contains every valid schedule with
  caps from the given lists, so `optC` bounds them all.
-/

namespace FirstVerdict

#print axioms pyValue_eq
#print axioms runS_run_perm
#print axioms value_snoc
#print axioms value_snoc_gain_perm
#print axioms futureV_perm
#print axioms tt_cut
#print axioms bound_admissible_robust
#print axioms score_eq_zero_of_irrelevant
#print axioms oracle_bound
#print axioms oracle_bound_robust
#print axioms weak_score
#print axioms rvalue_weak_burn
#print axioms cap_theorem
#print axioms candCap_cover
#print axioms candCapPy_not_cover
#print axioms value_remove_tool
#print axioms valid_restrict_iff
#print axioms Valid.mono
#print axioms decomposition
#print axioms cap_dominance
#print axioms value_le_optC
#print axioms buggy_restriction
#print axioms cap_counterexample_all
#print axioms oracle_all_needs_slowest
#print axioms value_order_dependent

end FirstVerdict
