# Optimizer

The exact optimizer of CoOpeRace's first-verdict configurations. Given a table of the pre-run results, it finds per
property the schedule (tool order, CPU caps, accepted verdicts) with the highest score under the time model, by branch
and bound.

- `core.py`, `fastcore.py`: the model's evaluator and the two search engines; `leanengine.py` binds the engine
  written in Lean (`../lean/`, binary `fvopt`).
- `fvlib.py`: the first-verdict model (data layer, time model, conf output); `data.py`: the table loader.
- `build.py`: the inputs (tables, decisions, time models) as `core.Instance` objects; `fvout.py`: output.
- `impl.py`: CoOpeRace's files the model reads, from this checkout or from a named commit.
- `optimize.py`: fits on a table (`--folds` for held-out scores).
- `portfolio.py`: the optimal n-tool portfolios of a pool; `pool.py` writes the pool; `portfolio_check.py` recomputes
  them independently; `portfolio_report.py` reports on given tool sets (leave-one-out, swaps, folds).
- `PROOFS.md`: the theorems of `../lean/` behind the search, and an audit of the code against them; `FORMAT.md`: the
  input format of `fvopt`.

`../derivations/svcomp27` computes the submitted conf with it.

Python 3.10 or later with numpy, pandas and pyarrow (PyYAML for the guards). Modules import each other by their flat
names; the scripts put this directory and `../simulator` on `sys.path` themselves.

## Inputs

Data other than the task lists is outside the repository and named by environment variables:

| Variable | What |
|---|---|
| `COOPERACE_FREEZE_FULL` | the whole freeze task list (default: `../derivations/svcomp27/freeze-tasks.tsv`, 3,152 cells) |
| `COOPERACE_FREEZE_REDUCED` | the reduced list (default: `../derivations/svcomp27/freeze-minus-open-mrs.tsv`, 3,099 cells) |
| `COOPERACE_SVB` | an sv-benchmarks checkout (the guards read the task sources) |
| `COOPERACE_PROVENANCE` | `directories.tsv`, provenance groups for the folds |
| `COOPERACE_SRC` | CoOpeRace's `src/` and `conf/` the model reads (default: this repository); `--cooperace REV` reads them from a commit instead, such as the tag `svcomp27` |
| `COOPERACE_IMPL_CACHE` | where the files of a commit are extracted (default: a directory in the system's temporary directory) |
| `COOPERACE_FMTOOLS` | fm-tools `data/` (`pool.py`, `portfolio_check.py`) |
| `COOPERACE_LEDGER_BASE` | the directory that the root in a table's metadata (`minisv_ledger_root`) is relative to, if it is a relative path |

An unset variable without a default gives a path `unset-VARIABLE/...`, so a read fails with the variable's name in
the message.

The program that exports the tables is not part of this repository. It records what a table is in a `manifest.json`
in the table's directory or in the Parquet metadata, under keys that begin with `minisv_ledger_`. A table with neither a
manifest nor a phase, such as the one the submitted conf was computed from, is read as a pre-run table.

Every command prints what the table is (`build.table_info`: phase, limits, exclusion, cells, manifest) and refuses a
task list or time model that does not go with it: a final table with the pre-run task lists or under the pre-run
slack models, a pre-run table under `--robust final` (the additive model of the final run), a task list with the
table's excluded cells, and rows with status `invalid task`. `--allow-model-mismatch`, `--allow-excluded-cells` and
`--allow-partial` override these; `--replace-rows TOOL=TABLE` takes one tool's rows from another table. Outputs record
their `provenance`: table and manifest, task list and its SHA-256, time model, CoOpeRace files, the repository's head,
the command line and the date.

## Tests

    python -m pip install --group optimizer   # numpy, pandas, pyarrow and pytest (pyproject.toml)
    python -m pytest -q -p no:cacheprovider optimizer/tests

From the repository's root. They take about 16 minutes on one core, most of it in the brute-force comparisons over
many seeds, which are marked `slow`; the CI (`.github/workflows/ci.yml`, job `optimizer-tests`) runs the others,
`-m "not slow"`. The tests of real tables (`test_tables.py`) read them from
`COOPERACE_TEST_PRERUN_TABLE`, `COOPERACE_TEST_FINAL_TABLE`, `COOPERACE_TEST_COUNTED_TABLE` and
`COOPERACE_TEST_COUNTED_CELLS` and are skipped without them.

Tests that need the binary `fvopt` (`cd lean && lake build fvopt`) are skipped when it is missing; the differential
test against the Lean model runs only with `LEAN_DIFF=1`.
