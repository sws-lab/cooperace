# Data and scripts of the SV-COMP 2027 competition paper

This directory holds what the numbers, the table and the figure of the paper on CoOpeRace in SV-COMP 2027 are computed
from: the results tables, the scripts, and [details.md](details.md) with what did not fit the four pages (the formulas
of the Shapley value and of the interaction index with an example, all pairs of components, and the benchmark families
held out in the cross-validation).

| path | what |
|---|---|
| `data/` | the final results of all tools in C.Concurrency and the other inputs; `data/paper-numbers/` holds the tables measured from them. [data/README.md](data/README.md) describes every file and defines the quantities |
| `measure/` | simulates and optimizes schedules with the optimizer of `../optimizer` and writes the tables of `data/paper-numbers/` |
| `tables/` | writes the paper's Table 1 (`components.tex`), its numbers (`numbers.tex`, one LaTeX macro each, with file, row and column in the comment above it) and the generated parts of `details.md`; checks that the tables agree with each other |
| `figures/schedule.py` | draws Fig. 1, the submitted schedule replayed on the final results |

## Recomputing

From the repository's root. The first group reads the measured tables and needs only Python 3.10 or later:

```bash
python3 paper/tables/make_tables.py      # Table 1 and the numbers
python3 paper/tables/make_details.py     # the generated parts of details.md
python3 paper/tables/check.py            # checks that the tables agree with each other and the three files are current
uv run paper/figures/schedule.py         # Fig. 1; needs LaTeX with the cm-super fonts
```

The second group measures the tables again. It needs numpy, pandas and pyarrow (`python -m pip install --group
optimizer`); the times are rough, for the four worker processes that the scripts start.

```bash
python3 paper/measure/replay.py --out out           # sigma0-*, rq1-cells, search-space: 10 s
python3 paper/measure/contributions.py --out out    # rq3-*: 1 minute
python3 paper/measure/overfitting.py --out out      # rq2-*: 10 to 30 minutes; with --without-ties 5
python3 paper/measure/compare.py out                # compares them with data/paper-numbers
```

Seconds differ between machines; `compare.py` leaves them out. In `rq2-ties.tsv` two searches for the worst of the tied
schedules stop at their time limit of 300 s, so the values with `worst` in their names depend on the machine.

**The pre-run.** The submitted schedule was fitted on the results of the competition's pre-run of November 2026.
Tool by tool and task by task they are not in this directory; what the paper takes from them is in five tables of sums
over CoOpeRace's own schedules, `rq1-prediction.tsv`, `rq1-reasons.tsv`, `rq1-links.tsv` and `rq2-hindsight-split*.tsv`.
`measure/prediction.py --prerun tables-1205-noesbmc --out out` computes them from the pre-run results attached to the
release [svcomp27](https://github.com/sws-lab/cooperace/releases/tag/svcomp27) (`svcomp27-inputs.tar.gz`).

## Where each number is

Files are in `data/paper-numbers/`; scores are of the category unless a property is named.

| in the paper | number | file: row, column | written by |
|---|---:|---|---|
| CoOpeRace's score | 4101.7 | `rq1-prediction.tsv`: category, `final`; equals the sum over `../final-concurrency.tsv.gz` | `prediction.py`, `make_tables.py` |
| the oracle, $o_F(N)$ | 4156.8 | `rq3-summary.tsv`: category, `oracle_N` | `contributions.py` |
| CoOpeRace below the oracle | 55.1 | the difference of the two | `make_tables.py` |
| $o_F(N) - v_F(N)$ | 5.2 | `rq3-summary.tsv`: category, `oracle_minus_V` | `contributions.py` |
| best single verifier (iekke), VeriPick | 3428.7, 3446.6 | sums over `../final-concurrency.tsv.gz` | `make_tables.py` |
| counted tasks, tasks of the pre-run | 2833, 3099 | `rq1-prediction.tsv`: category, `cells_now` and `cells_19nov` | `prediction.py` |
| prefixes expanded, schedules, time of the search | 4065, 38 trillion, under 2 s | `search-space.tsv`: all | `replay.py` |
| simulated score of the submitted schedule | 4105.9 | `rq2-hindsight.tsv`: valF_sigma0 | `overfitting.py` |
| best schedule for the final results above it | 45.8 | `rq2-hindsight.tsv`: hindsight_gap | `overfitting.py` |
| predicted more than scored | 77.2 | `rq1-prediction.tsv`: category, `final_minus_predicted` | `prediction.py` |
| Goblint verdicts lost to the witness version | 25, 50.5 points | `rq1-reasons.tsv`: category, witness version | `prediction.py` |
| Table 1: own score, removal cost, Shapley value | | `rq3-components.tsv`: category | `contributions.py` |
| removing one of the four best costs at most | 26.4 | `rq3-components.tsv`: category, dartagnan, `removal_reopt` | `contributions.py` |
| removing Goblint costs | 207.5 | `rq3-components.tsv`: category, goblint, `removal_reopt` | `contributions.py` |
| memory-safety tasks only Goblint proves | 45, 33 in `goblint-regression` | `rq3-goblint-unique.tsv` | `contributions.py` |
| interaction of the pairs; GemCutter and Deagle | | `rq3-interactions.tsv`, `rq3-wrong-verdicts.tsv` | `contributions.py` |
| held-out families below the best schedule | 170.9 | `rq2-heldout.tsv`: provenance folds (5), `gap_category` | `overfitting.py` |
| the same with random parts | 116.0 | `rq2-heldout.tsv`: random folds, mean, `gap_category` | `overfitting.py` |
| the best of the tied schedules above the fitted one | 160.7 | `rq2-ties.tsv`: provenance folds (5), category, `loss_tiebreak_norm` | `overfitting.py` |
| the wrong verdict on `dangling-local` | | `rq2-heldout-wrong.tsv` | `overfitting.py` |
| Fig. 1 | | `sigma0-steps.tsv`, `sigma0-verdicts.tsv` | `replay.py`, `figures/schedule.py` |

The start cost of 10 s and the step cost of 1 s are constants of the cost model (`measure/common.py`). The size of
CoOpeRace, about 4,400 lines, is that of `src/cooperace/*.py` at the tag `svcomp27`.

The scripts and these texts were written with Claude (Anthropic), as the paper's AI-use statement says.
