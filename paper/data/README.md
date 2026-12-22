# The data

A cell is a pair of a task and a property. The properties are `no-data-race`, `unreach-call`, `no-overflow` and
`valid-memsafety`, the four base categories `C.<property>.Concurrency` of C.Concurrency. The organizers mark 319 of its
3,152 cells as `invalid task`; the other 2,833 count: 1,138, 709, 677 and 309. Every table is tab-separated with one
header line.

## Inputs

**`final-concurrency.tsv.gz`**: the final results of SV-COMP 2027 on the counted cells, one row per cell and tool, for
the 29 tools with results in C.Concurrency (74,948 rows), from the organizers' result files of 14 December 2026.
`tool` is the organizers' identifier, `task` the task definition relative to the root of sv-benchmarks, `expected` the
expected verdict, `category` and `status` the result after witness validation, `cputime` the CPU time of the run in
seconds, rounded to milliseconds, and `score` the raw points: 2 for a correct `true`, 1 for a correct `false`, -16 and
-32 for a wrong one, 0 otherwise.

**`goblint-bundled.tsv`**: the same columns for the version of Goblint that CoOpeRace bundles (10.5281/zenodo.24288102),
from its pre-run of 18 November 2026 (900 s of CPU time, 3 GB, one core). Goblint's final run used a newer archive,
which fails on 231 no-data-race cells where the bundled one answers. The final results require correctness witnesses of
version 2.1 or later; a correct `true` in unreach-call or no-overflow with an older witness (95 rows) has the status
`witness-version mismatch (true)` and score 0, as in the organizers' final results.

**`components.tsv`**: the eight components of the submitted schedule: identifier, names, technique, version, archive, and
the keys of the paper's references.

**`cooperace-deciders.tsv`**: which component gave CoOpeRace's answer in its final run, from CoOpeRace's log (2,608 cells).

**`lint-rejected.tsv`**: the 30 answers of the components whose witness is required and rejected by WitnessLint.
CoOpeRace does not accept them.

**`submitted-schedule.tsv`**: the submitted schedule σ0, one row per step in the order of the run: the component, its cap
in seconds of CPU time, and the answers that CoOpeRace accepts from it.

**`guards.tsv`**: the functions on which CoOpeRace skips Dartagnan or Deagle, per property. With `true,false` in `verdicts`
the component does not count on a program that calls one of them; with `true` only its `true` answers do not.
**`guarded-calls.tsv`**: the 74 tasks whose program calls such a function, with the functions.

**`groups.tsv`**: the 40 benchmark directories in 19 groups by the origin of the tasks. The seeded random parts of the
cross-validation depend on the order of its rows.

## Definitions

- **Normalized points.** Raw points of a property times 708.25 (2,833 / 4) divided by its number of counted cells; the
  score of the category is the sum over the four properties. A tool that entered *k* properties with *N* counted cells
  gets `score * N / (k * cells of the property)`. This is the competition's normalization.
- **Schedule.** Per property an order of components with a CPU-time cap each, written `component cap` in seconds; `true`
  after the cap means that only the component's `true` answers are accepted, `uncapped` that it may use the rest of the
  budget. σ0 is the submitted schedule.
- **Cost model.** A run costs 10 s at its start and 1 s per step on top of the components' own CPU time, and its budget is
  870 s. Fitted caps are multiples of 5 s, at least 15 s.
- **Tables F and D.** F holds the components' final results, with Goblint's rows from `goblint-bundled.tsv`. D holds their
  results in the pre-run, as of 19 November 2026 (3,099 cells); it is not in this directory.
- **val_X(σ)** is the score of σ replayed on the table X, **opt(X)** the schedule that maximizes it. Every search is
  exhaustive.
- **Games.** For a coalition S of components, V(S) is the score of the best schedule that uses only S (the paper's v_F)
  and o(S) the sum over the cells of the best score of an accepted answer of S within the budget, at least 0 (the
  oracle, the paper's o_F). N is all eight.

## Measured tables, `paper-numbers/`

The prefix names the paper's question: `rq1` how the prediction compares with the competition, `rq2` how much of the
schedule is fitted, `rq3` what the components contribute and how they interact.

**The day of the competition**

- `rq1-prediction.tsv`: per property and for the category. `predicted_19nov` is σ0's score on D's `cells_19nov` cells,
  `predicted` the same on the `cells_now` counted cells, `valD_sigma0` and `valF_sigma0` are σ0 replayed on D and F,
  `final` is CoOpeRace's score in the competition. `final_minus_predicted` has three parts: `cost_model_part` (the
  prediction counted 1 s per step and no start cost), `data_part` (the components' results changed between D and F) and
  `model_part` (what the replay on F does not reproduce of the run).
- `rq1-reasons.tsv`: the cells whose answer or points differ between prediction and final run, by the first reason that
  applies: the witness version; the same component gave the same answer but validation scored it differently; the
  replays on D and F differ; the time of CoOpeRace itself or the edge of the budget. `gained` and `lost` count cells.
- `rq1-links.tsv`: cells and points of the three parts.
- `rq1-cells.tsv`: the 22 cells where the replay of σ0 on F and the final run differ in the points, the answer or the
  deciding component, with both sides; `difference` is in normalized points.
- `sigma0-steps.tsv`, `sigma0-verdicts.tsv`: σ0 replayed on F, step by step: the cells that reach a step and the cells it
  decides; and for each decided cell the component's own CPU time (`cpu`) and the time used when the step starts
  (`start`).

**Overfitting**

- `rq2-hindsight.tsv`, `rq2-hindsight-schedules.tsv`: val_F(σ0), val_F(opt(F)), their difference, and both schedules.
- `rq2-hindsight-split.tsv`, `-schedules.tsv`, `-wrong.tsv`: the same with opt(D), fitted on D's 3,099 cells and on the
  counted cells only; its wrong verdicts on F (none).
- `rq2-heldout.tsv`: held-out scores. A schedule is fitted without a part of the cells and scored on that part;
  `category` sums over the parts, `gap_category` is val_F(opt(F)) minus it, `wrong` counts wrong verdicts. The parts are
  the 19 groups dealt, largest first, into five folds (*provenance folds*), the single groups (*one group out*), and
  random folds of the five folds' sizes (seeds 0 to 19).
- `rq2-heldout-provenance-folds.tsv`, `rq2-heldout-groups.tsv`, `rq2-heldout-random.tsv`: the same per part or seed;
  `rq2-heldout-random19*.tsv`: random parts of the 19 groups' sizes; `rq2-heldout-wrong.tsv`: every wrong verdict of a
  held-out schedule.
- `rq2-ties.tsv`: how much of the gap is the choice among schedules that are equally good on the training cells. A fit is
  `tied` if opt(F) is as good on them. `norm_best_heldout` and `norm_worst_heldout` are the best and worst held-out
  scores among all schedules that are best on the training cells and use the fit's candidate caps; `norm_worst_limit` is
  the proven limit where a search stopped at its time limit (`bound_fits_open`). The loss of the tied fits is
  `loss_tiebreak_*`, which such a schedule recovers, plus `loss_caps_*`, which needs a cap that the training cells do not
  offer. `fast-high` and `core-low` are two other ways to break ties, `optF_if_tied` takes opt(F) wherever it is tied.
- `rq2-scaling.tsv`: schedules fitted under a budget B' = 870 s · k/16, their caps multiplied by 870/B' and scored on F.

**Contributions**

- `rq3-coalitions.tsv`: V(S) and o(S) of every coalition per property, raw and normalized, the number of wrong verdicts and
  the best schedule. Bit k of `mask` is the k-th row of `components.tsv`. The empty coalition and, outside no-data-race,
  IKOS-ConC alone have no row; their value is 0.
- `rq3-components.tsv`: per property and for the category, `own_score` (the component's own run), `V_alone`,
  `removal_kept` (what σ0 loses without the component's steps), `removal_reopt` = V(N) - V(N without it), its Shapley
  value, and the same for the oracle. `rq3-summary.tsv`: V(N), o(N) and their difference.
- `rq3-interactions.tsv`: the Shapley interaction index of every pair in both games, and its largest second difference
  with the coalition where it occurs.
- `rq3-goblint-unique.tsv`: the cells where the oracle loses points without Goblint.
- `rq3-wrong-verdicts.tsv`: the four wrong verdicts of the components on the counted cells, whether CoOpeRace accepts them,
  and which step of σ0 and of opt(F) decides the task instead.
- `rq3-coalitions-nowrong.tsv`: the coalitions once more, each wrong verdict replaced by no verdict at the same CPU time.
- `search-space.tsv`: per property the number of candidate caps of each component, the number of schedules (sequences of
  distinct components, each with a candidate cap), the number of prefixes that the search for opt(F) expands, and the
  time it takes.
