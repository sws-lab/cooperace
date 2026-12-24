# Data and scripts of the SV-COMP 2027 competition paper

This directory holds the data and the scripts behind the numbers, the table and the figure of the paper *CoOpeRace: A
Shamelessly Optimized Sequential Portfolio of Software Verifiers*
([PDF](https://sws-lab.github.io/cooperace-paper/competition-paper.pdf)), and explanations that did not fit its four
pages.

| path | content |
|---|---|
| [`details.md`](details.md) | the Shapley value and the interaction index with their formulas and an example, the indices of all pairs of components, and the benchmark families held out in the cross-validation |
| [`data/`](data/README.md) | the final results of all tools in C.Concurrency and the other inputs; the tables measured from them are in `data/paper-numbers/`. The README there describes every file and defines the quantities |
| `measure/` | the scripts that simulate and optimize schedules, with this repository's [optimizer](../optimizer/README.md), and write the tables of `data/paper-numbers/` |
| `tables/` | the scripts that write Table 1 (`components.tex`), the numbers in the text (`numbers.tex`) and the tables of `details.md`, and `check.py`, which checks them |
| `figures/` | the script that draws Fig. 1 |

The scripts and the texts were written with Claude (Anthropic). The paper's AI-use statement says where else the
project used it.

## Where each number is

The table follows the paper and lists a number where it first appears. A file named without a directory is in
`data/paper-numbers/`. Scores are normalized points of C.Concurrency.

| in the paper | number | file | row: column |
|---|---:|---|---|
| **Abstract and Section 1, Verification Approach** | | | |
| score of CoOpeRace | 4101.7 | `rq1-prediction.tsv` | `category`: `final` |
| score of the Oracle, $o_F(N)$ | 4156.8 | `rq3-summary.tsv` | `category`: `oracle_N` |
| submitted schedule σ0 | | `data/submitted-schedule.tsv` | all |
| dots and counts of Fig. 1 | | `sigma0-verdicts.tsv`, `sigma0-steps.tsv` | all |
| costs $c_0$ per run and $d$ per step | 10 s, 1 s | `measure/common.py` | constants `C0`, `D` |
| $o_F(N) - v_F(N)$ | 5.2 | `rq3-summary.tsv` | `category`: `oracle_minus_V` |
| search for $\mathrm{opt}(F)$: time | under 2 s | `search-space.tsv` | `all`: `seconds` |
| search for $\mathrm{opt}(F)$: prefixes, schedules | 4065, 38 trillion | `search-space.tsv` | `all`: `prefixes`, `schedules` |
| tasks of the pre-run table $D$ | 3099 | `rq1-prediction.tsv` | `category`: `cells_19nov` |
| counted tasks of the final table $F$ | 2833 | `rq1-prediction.tsv` | `category`: `cells_now` |
| **Section 2, How well did CoOpeRace do on the day of the competition?** | | | |
| CoOpeRace, below the Oracle | 55.1 | the difference of the two scores above | |
| best single verifier, iekke | 3428.7 | `rq3-components.tsv` | `category`, `iekke`: `own_score` |
| VeriPick | 3446.6 | `data/final-concurrency.tsv.gz` | `veripick`: normalized sum of `score` |
| optimal schedule for the final results, above σ0 | 45.8 | `rq2-hindsight.tsv` | `hindsight_gap`: `category` |
| simulated score of σ0 | 4105.9 | `rq2-hindsight.tsv` | `valF_sigma0`: `category` |
| predicted more than scored | 77.2 | `rq1-prediction.tsv` | `category`: `final_minus_predicted` |
| points lost to the witness version | 50.5 | `rq1-reasons.tsv` | `category`, `witness version`: `normalized` |
| Goblint verdicts with that version | 25 | `rq1-reasons.tsv` | `category`, `witness version`: `cells` |
| **Section 2, Who contributed most?** | | | |
| Table 1: Own, Removal, Shapley | | `rq3-components.tsv` | `category`: `own_score`, `removal_reopt`, `shapley` |
| Table 1: $v_F(N)$ | 4151.6 | `rq3-summary.tsv` | `category`: `V_N` |
| removing one of the four highest-scoring tools costs at most | 26.4 | `rq3-components.tsv` | `category`, `dartagnan`: `removal_reopt` |
| removing Goblint costs | 207.5 | `rq3-components.tsv` | `category`, `goblint`: `removal_reopt` |
| memory-safety proofs that only Goblint gives | 45 | `rq3-goblint-unique.tsv` | the rows of `valid-memsafety` |
| those from its own regression suite | 33 | `rq3-goblint-unique.tsv` | of these, the rows with `goblint-regression` in `directory` |
| **Section 2, How do the tools in CoOpeRace cooperate?** | | | |
| interaction of all pairs | | `rq3-interactions.tsv` | `scheduled`: `index` |
| GemCutter and Dartagnan shorten iekke's time slot | | `rq3-coalitions.tsv` | [explained in `details.md`](details.md#synergy-between-components) |
| GemCutter covers two wrong verdicts of Deagle | | `rq3-wrong-verdicts.tsv` | [explained in `details.md`](details.md#synergy-between-components) |
| **Section 2, How shameless is the overfitting?** | | | |
| the five held-out parts, below the best schedule | 170.9 | `rq2-heldout.tsv` | `provenance folds (5)`: `gap_category` |
| the same with random splits | 116.0 | `rq2-heldout.tsv` | `random folds (5), 20 seeds`, `mean`: `gap_category` |
| the best of the tied schedules, above the optimizer's pick | 160.7 | `rq2-ties.tsv` | `provenance folds (5)`, `category`: `loss_tiebreak_norm` |
| wrong verdict when `dangling-local` is left out | | `rq2-heldout-wrong.tsv` | all |
| **Section 3, Software Architecture, Tool Setup and Contributors** | | | |
| lines of Python | about 4400 | `src/cooperace/*.py` at the tag `svcomp27` | |
| programs on which Deagle and Dartagnan are skipped | | `data/guards.tsv`, `data/guarded-calls.tsv` | all |

`tables/make_tables.py` computes the 55.1 and VeriPick's score. In `tables/numbers.tex`, the comment above each number
names its source as well.

## Recomputing

All commands run from the repository's root. The table, the numbers and the tables of `details.md` follow from `data/`
in a few seconds. This needs only Python 3.10 or later:

```bash
python3 paper/tables/make_tables.py      # Table 1 and the numbers
python3 paper/tables/make_details.py     # the tables of details.md
python3 paper/tables/check.py            # checks the sums in the data, and that the files above are up to date
```

Fig. 1 needs [uv](https://docs.astral.sh/uv/), which installs the Python packages that the script names, and LaTeX
with the cm-super fonts. It is written to `paper/figures/schedule-sigma0.pdf`:

```bash
uv run paper/figures/schedule.py
```

The tables of `data/paper-numbers/` can be measured again. This needs numpy, pandas and pyarrow, which
`python3 -m pip install --group optimizer` installs with pip 25.1 or later. The times are rough, for the four worker
processes that the longer scripts start:

```bash
python3 paper/measure/replay.py --out out           # sigma0-*, rq1-cells, search-space: 10 s
python3 paper/measure/contributions.py --out out    # rq3-*: 1 minute
python3 paper/measure/overfitting.py --out out      # rq2-* except rq2-hindsight-split*: 30 minutes
python3 paper/measure/compare.py out                # compares the new tables with data/paper-numbers
```

With `--without-ties`, `overfitting.py` leaves out `rq2-ties.tsv` and takes about 6 minutes. Two kinds of values
depend on the machine: the running times, which `compare.py` leaves out, and in `rq2-ties.tsv` the columns with
`worst` in their names, because two of the searches behind them stop at their time limit of 300 s.

## The pre-run results

The submitted schedule was fitted on the results of the competition's pre-run of November 2026. These results are not
in this directory, apart from those of Goblint (`data/goblint-bundled.tsv`). Six tables in `data/paper-numbers/` are
computed from them, and they hold only CoOpeRace's own schedules and the sums of points that these schedules get:
`rq1-prediction.tsv`, `rq1-reasons.tsv`, `rq1-links.tsv` and the three `rq2-hindsight-split*.tsv`.

The pre-run results are attached to the release
[`svcomp27`](https://github.com/sws-lab/cooperace/releases/tag/svcomp27), as the directory `tables-1205-noesbmc` in
`svcomp27-inputs.tar.gz` ([description](../derivations/svcomp27/README.md#inputs)). With the unpacked directory, this
command computes the six tables again in about 15 seconds:

```bash
python3 paper/measure/prediction.py --prerun tables-1205-noesbmc --out out
```
