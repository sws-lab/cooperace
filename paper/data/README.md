# The data behind the paper's numbers

The input tables hold the final results of SV-COMP 2027 in the category C.Concurrency, and what the paper's
computations need to know about CoOpeRace. The measured tables, in `paper-numbers/`, answer the paper's questions: how
the submitted schedule compares with its prediction and with the best possible schedule, what each component
contributes and how the components cooperate, and how much of the score survives on tasks that a schedule was not
fitted on.

[`../README.md`](../README.md#where-each-number-is) lists the file, row and column of each number in the paper. All
tables are tab-separated with one header line.

## Terms and symbols

- **Cell.** A pair of a task and a property; the paper calls it a task. The properties are `no-data-race`,
  `unreach-call`, `no-overflow` and `valid-memsafety`, the four base categories `C.<property>.Concurrency` of
  C.Concurrency. The organizers mark 319 of its 3,152 cells as `invalid task`. The other 2,833 are the *counted*
  cells: 1,138 for no-data-race, 709 for unreach-call, 677 for no-overflow and 309 for valid-memsafety.
- **Raw points.** The points of a single cell: 2 for a correct `true`, 1 for a correct `false`, -32 for a wrong
  `true`, -16 for a wrong `false`, and 0 otherwise.
- **Normalized points.** The competition's normalization, which gives every property the same weight: the raw points
  of a property are multiplied by 708.25 (2,833 / 4) and divided by the number of its counted cells. The score of the
  category is the sum over the four properties. For a tool that entered only *k* properties, with *N* counted cells,
  the competition takes *N* / *k* in place of 2,833 / 4. The tables here do not: IKOS-ConC, which entered only
  no-data-race, has the same factor as the other components.
- **Schedule.** For each property, a sequence of steps, each of which runs one component with a cap on its CPU time. A
  step is written `component cap`, with the cap in seconds; `true` after the cap means that only the component's
  `true` answers are accepted. σ0 (`sigma0`) is the submitted schedule.
- **Accepted answer.** The first accepted answer ends the run of a schedule. An answer is accepted if the schedule
  accepts this verdict from the component, if WitnessLint accepts its witness where the competition requires one, and
  if CoOpeRace does not skip the component on the program (`guards.tsv`).
- **F and D.** The results tables that schedules are evaluated on. F holds the final results of the eight components,
  with Goblint's rows from `goblint-bundled.tsv`. D holds their results in the pre-run as of 19 November 2026, on
  3,099 cells, which include all counted ones. The submitted schedule was fitted on D. D is [not in this
  directory](../README.md#the-pre-run-results).
- **val_F(σ), val_D(σ).** The score of the schedule σ when it is replayed on F or D, that is, simulated from the
  answers and CPU times in the table. A run costs 10 s at its start and 1 s per step on top of the components' own CPU
  time, and its budget is 870 s.
- **opt(F), opt(D).** The schedule with the highest score on the table, found by an exhaustive search. The search
  tries as caps of a component the times of its accepted answers in the table, rounded up to a multiple of 5 s and at
  least 15 s, and no cap at all.
- **V(S), o(S).** The paper's v_F(S) and o_F(S) for a coalition S of components: the score on F of the best schedule
  that uses only S, and that of the oracle, which takes the best answer on every task. N is the set of all eight.
  [`../details.md`](../details.md#the-two-games) defines both, and explains the Shapley value and the interaction index.

## Inputs

**`final-concurrency.tsv.gz`** (74,948 rows): the final results on the counted cells, one row per cell and tool, for
the 29 tools with results in C.Concurrency, from the organizers' result files of 14 December 2026. `tool` is the
organizers' identifier (`ugemcutter` is GemCutter), `task` the task definition relative to the root of sv-benchmarks,
`expected` the expected verdict, `category` and `status` the result after witness validation, `cputime` the CPU time
of the run in seconds, rounded to milliseconds, and `score` the raw points.

**`goblint-bundled.tsv`** (2,833 rows): the same columns for the version of Goblint that CoOpeRace bundles
(10.5281/zenodo.24288102). Goblint's final run used a newer archive, which fails on 231 no-data-race cells where the
bundled one answers. These rows are therefore from the bundled archive's pre-run of 18 November 2026 (900 s of CPU
time, 3 GB, one core). The final results require correctness witnesses of version 2.1 or later, and the rule is
applied here too: the 95 correct `true` answers in unreach-call and no-overflow with an older witness have the status
`witness-version mismatch (true)` and score 0.

**`components.tsv`**: the eight components, with their names, a short label of their technique, the version and DOI of
the bundled archive, and the keys of the paper's references. The other tables name a component by its `key`.

**`submitted-schedule.tsv`**: the submitted schedule σ0, one row per step in the order of the run, with the component,
its cap in seconds of CPU time and the answers that CoOpeRace accepts from it.

**`guards.tsv`**: the paper's textual checks, that is, the library functions because of which CoOpeRace skips
Dartagnan or Deagle, per property. If the program calls one of the `functions`, CoOpeRace skips the component
(`verdicts` is `true,false`) or ignores only its `true` answers (`verdicts` is `true`).

**`guarded-calls.tsv`**: the 74 tasks whose program calls such a function, with the functions. 71 of them have counted
cells.

**`lint-rejected.tsv`**: the 30 answers of the components that require a witness and whose witness WitnessLint
rejects. CoOpeRace does not accept them.

**`cooperace-deciders.tsv`** (2,608 rows): the component that gave CoOpeRace's answer in its final run, from
CoOpeRace's log, for every counted cell with an answer.

**`groups.tsv`**: the 40 benchmark directories of C.Concurrency in 19 groups by the origin of their tasks. These are
the families of the paper's cross-validation. The seeded random parts of the cross-validation depend on the order of
the rows.

## Measured tables, `paper-numbers/`

The prefix of a file name stands for a question of the paper: `rq1` for the day of the competition, `rq2` for the
overfitting, and `rq3` for the contributions of the components and their cooperation.

Points of a property or of the category are normalized, unless the column name says `raw`; points of a single cell are
raw. Column names abbreviate the symbols above, for example `valF_sigma0` for val_F(σ0), and `wrong` counts wrong
verdicts.

### `rq1`: the day of the competition

**`rq1-prediction.tsv`**: the steps from the score that was predicted before the competition to the score in it, per
property and for the category.

| column | meaning |
|---|---|
| `predicted_19nov` | the prediction of 19 November: the score of σ0 on the `cells_19nov` cells of D |
| `predicted` | the same prediction on the `cells_now` counted cells |
| `valD_sigma0` | val_D(σ0) on the counted cells. It differs from `predicted` in the cost model: the prediction counted no start cost, and compared a cap with the component's time including the 1 s of its step |
| `valF_sigma0` | val_F(σ0) |
| `final` | the score of CoOpeRace in the competition |
| `final_minus_predicted` | the difference, which the next three columns split into parts |
| `cost_model_part` | `valD_sigma0` - `predicted`: the cost model |
| `data_part` | `valF_sigma0` - `valD_sigma0`: the results of the components changed between D and F |
| `model_part` | `final` - `valF_sigma0`: what the replay on F does not reproduce of the run |

**`rq1-links.tsv`**: for each of these three parts, the cells whose points it changes, how many of them gain and lose
points, and the sum.

**`rq1-reasons.tsv`**: the cells whose answer or points differ between the prediction and the final run, by reason.
`gained` and `lost` count the cells with more and with fewer points than predicted. The reason is the first of these
that applies:

- `witness version`: the final results exclude the version of the witness.
- `validation changed`: the same component gave the same answer, but it scored differently after witness validation.
- `answer the pre-run did not have or lost`: the replays of σ0 on D and on F differ.
- `CoOpeRace's own time or the budget edge`: whether the answer fits the budget depends on CoOpeRace's own CPU time or
  on the cost model.

The row `same outcome, other decider` counts the cells where another component gave the predicted answer.

**`rq1-cells.tsv`** (22 rows): the cells where the replay of σ0 on F and the final run differ in the points, the
answer or the deciding component, with both sides. `replay_end` is the time at which the replay ends, without the 10 s
at the start; `difference` is what the run scored more than the replay, in normalized points.

### `rq2`: overfitting

**`rq2-hindsight.tsv`**: val_F(σ0), val_F(opt(F)) and their difference, the *hindsight gap*. The two schedules are in
**`rq2-hindsight-schedules.tsv`**.

**`rq2-hindsight-split.tsv`**: the hindsight gap split in two by opt(D), the best schedule on the pre-run results:
what opt(F) scores more than opt(D), and what opt(D) scores more than σ0, both on F. σ0 differs from opt(D) because it
was fitted under other cost models. opt(D) is fitted twice, on the 3,099 cells of D and on the counted cells only; the
schedules are in **`rq2-hindsight-split-schedules.tsv`**. **`rq2-hindsight-split-wrong.tsv`** lists their wrong
verdicts on F and is empty, since there are none.

**`rq2-heldout.tsv`**: the scores of the cross-validation. The cells are divided into parts. For each part, a schedule
is fitted on the other cells and scored on the part; the held-out score is the sum over the parts. `gap_category` is
val_F(opt(F)) minus this score. The `protocol` says what the parts are:

- `provenance folds (5)`: the 19 groups dealt into five parts, largest first, each to the part with the fewest cells
  so far.
- `one group out (19)`: each group is a part.
- `random folds (5), 20 seeds`: for each property, the cells in random order, cut into five parts of the same sizes as
  the provenance folds. The rows give the mean, the minimum and the maximum over the seeds 0 to 19, column by column.

**`rq2-heldout-provenance-folds.tsv`** and **`rq2-heldout-groups.tsv`**: for each part and property, the held-out
score, what opt(F) scores on the same cells, and the difference (`loss`). **`rq2-heldout-random.tsv`**: the held-out
scores for each seed.

**`rq2-heldout-random19.tsv`**: the same for 19 random parts of the sizes of the groups, to compare with
`one group out (19)`. **`rq2-heldout-random19-summary.tsv`** has the mean, minimum and maximum over the seeds, and
**`rq2-heldout-random19-wrong.tsv`** the wrong verdicts.

**`rq2-heldout-wrong.tsv`**: every wrong verdict of a schedule fitted for `rq2-heldout.tsv`, with the schedule.
`protocol` is `prov`, `group` or `rand` for the three protocols above, and `unit` is the part; for random folds, the
seed and the part.

**`rq2-ties.tsv`**: how much of the held-out gap is due to ties. Many schedules reach the highest score on the
training cells, and these cells do not tell which of them does best on the part held out. There is one row for each
way of dividing the cells (`scheme`) and each property, summed over the parts, and one for the category. The columns
after `wrong_heldout` are filled only for the parts made of groups.

| column | meaning |
|---|---|
| `tied` | how many of the `fits` are tied with opt(F), that is, opt(F) scores the same on their training cells |
| `loss_*_tied`, `loss_*_untied` | what the tied and the other fits score less than opt(F) on the held-out cells (for the random parts, the mean over the seeds). Together this is the gap |
| `loss_tiebreak_*` | the part of the tied loss that disappears if the schedule behind `norm_best_heldout` is taken instead of the optimizer's pick |
| `loss_caps_*` | the rest of the tied loss, which only a cap that the training cells do not offer can recover |
| `norm_fit_heldout`, `norm_best_heldout`, `norm_worst_heldout` | the held-out score of the fits, and the highest and lowest one among all schedules that are best on the training cells and take their caps from them |
| `norm_best_limit`, `norm_worst_limit` | proven limits of the highest and lowest score. They differ from the scores only where a search stopped at its time limit; `bound_fits_open` counts these searches |
| `norm_optF_heldout`, `norm_optF_if_tied_heldout` | the score of opt(F) on the held-out cells, and the held-out score if opt(F) replaces the fits that it is tied with |
| `norm_fast-high_heldout`, `norm_core-low_heldout` | the held-out score with two other ways to break ties: the highest instead of the lowest caps among the schedules that decide every cell alike, and the pick of the optimizer's other search engine, `core.py` |
| `tied_fits_optF_not_returnable` | the tied fits for which opt(F) uses a cap that the training cells do not offer |

**`rq2-scaling.tsv`**: how a schedule fitted under a smaller budget would do. A schedule is fitted on F under the
budget B' = 870 s · k/16, for k from 2 to 16; then its caps are multiplied by 870 s / B' and it is scored on F under
the full budget. `scaling_gap` is what it scores less than opt(F). The paper does not use this table.

### `rq3`: contributions and cooperation of the components

**`rq3-coalitions.tsv`** (1,017 rows): V(S) and o(S) of every coalition S for each property, with the best schedule
and the number of wrong verdicts it gives. Bit k of `mask` stands for row k of `components.tsv`, both counted from 0.
`closed` says that the search was exhaustive, and `bound` is the upper bound that it proved. The empty coalition and,
outside no-data-race, IKOS-ConC alone have no row; their value is 0.

**`rq3-coalitions-nowrong.tsv`**: the same after each wrong verdict in F is replaced by no verdict at the same CPU
time.

**`rq3-components.tsv`**: what each component contributes, for each property and for the category (`game`).

| column | meaning |
|---|---|
| `own_score` | the score of the component's own run |
| `V_alone` | V of the component alone |
| `removal_kept` | what σ0 loses if the component's steps are left out; negative if σ0 scores more without them |
| `removal_reopt` | the paper's removal cost: V(N) minus V of the other seven components, so the schedule is fitted again without the component |
| `shapley` | the Shapley value |
| `oracle_alone`, `oracle_removal`, `oracle_shapley` | the same in the oracle game, with o instead of V |

**`rq3-summary.tsv`**: V(N), o(N), their difference and val_F(σ0). `sum_shapley` is the sum of the Shapley values,
equal to V(N), and `monotone_violations` counts how often adding a component to a coalition lowers V, which never
happens.

**`rq3-interactions.tsv`** (280 rows): the [interaction index](../details.md#the-interaction-index) of every pair in
both games, `scheduled` for V and `oracle` for o. `max_second_diff` is the pair's largest second difference and
`max_coalition` the coalition where it occurs (`{}` is the empty one); `positive_second_diffs` counts the positive
ones among all 64.

**`rq3-goblint-unique.tsv`** (46 rows): the cells on which the oracle loses points without Goblint, 45 of them in
valid-memsafety.

**`rq3-wrong-verdicts.tsv`**: the four wrong verdicts of the components in F, whether CoOpeRace accepts them, and
which step of σ0 and of opt(F) decides the cell instead.

### The submitted schedule and the search

**`sigma0-steps.tsv`** (27 rows): σ0 replayed on F, step by step: the cells that are still undecided when the step
starts (`reached`), the cells that it decides, and their points.

**`sigma0-verdicts.tsv`** (2,603 rows): the cells that σ0 decides in this replay, with the deciding component, its own
CPU time (`cpu`) and the time used when its step starts (`start`), including the 10 s at the start of the run.

**`search-space.tsv`**: the size of the search for opt(F), per property and in total: the number of candidate caps of
each component, the number of schedules (sequences of distinct components, each with one of its candidate caps), the
number of prefixes of schedules that the search expands, and the time it takes.
