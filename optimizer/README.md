# Optimizer

CoOpeRace runs its components one after another. For each property, a schedule says in which order they run, after how
much CPU time each of them is stopped (its cap), and which of its verdicts are accepted. The optimizer computes these
schedules: from a table with the result of every component on every task, it finds for each property a schedule with the
highest score. It writes them as a conf, CoOpeRace's [configuration file](../conf/README.md).

The search is an exact branch and bound. With each schedule it reports its score and a proven upper bound on the score
of all schedules over the caps considered. After an exhaustive search the two are equal, and the schedule is optimal.

## The model

The table has one row per component and task: the verdict that the component gave when it ran alone, the CPU time that
it took, and the score of the verdict after the validators had checked its witness. The pre-runs, in which the
organizers run all verifiers before the competition, give such a table. The score of any schedule follows from it
without running a component. On one task:

1. The components run in the order of the schedule, as long as the task is undecided and the run has used less than its
   budget of 870 s of CPU time.
2. A component decides the task if its verdict is accepted, its time is at most its cap, and the time used before it
   plus its own is at most the budget. The task then scores what the component's row scores: points if the verdict is
   right and the validators confirmed its witness (or none is required), a penalty if it is wrong, and else nothing.
3. Otherwise the time used grows by the component's time, or by its cap if that is less, and the next component runs.
4. A task that no component decides scores nothing.

As in SV-COMP's category C.Concurrency, the points of each property are divided by its number of tasks, added up, and
multiplied by the mean number of tasks. The properties do not affect each other, so each schedule is computed on its
own.

### Caps and verdicts

- **Caps.** A cap is a whole number of seconds, at least 15. A component without a cap runs until the budget is used up.
  For each component, the search tries as caps its answer times, rounded up to whole seconds (to multiples of 5 s for
  the submitted conf), and no cap at all. Another cap could score more only by using up the budget before a later
  component gives a wrong verdict. The output bounds this gain (`other_caps_could_add_at_most`).
- **Accepted verdicts.** A component is used in a property with all the verdicts that it gave there, or not at all. The
  submitted conf accepts only `true` from Goblint because Goblint gave no `false`. With `--trust P`, the optimizer can
  also accept only `true` or only `false` from a component that gave both.
- **Decisions.** Some verdicts are ruled out by hand, in a JSON file (`--decisions`; the default and another one are in
  [`../derivations/svcomp27/`](../derivations/svcomp27/README.md)). `exclude` lists verdicts that are never accepted; a
  component that gave one of them is not used in the property, except with `--trust P`. `guards` lists C functions that
  a component does not model correctly: if the program calls one of them, the component's verdict is ignored, as with
  `ignoreIfCalls` in a conf.
- **WitnessLint.** With `--lint-gate on`, a verdict is also ignored if the competition requires a witness for it and
  WitnessLint rejected the component's witness. The conf then makes CoOpeRace check the same (`"witnessLint": true`).

### Time models

A component takes longer in CoOpeRace than alone, and the final run of the competition gives it 15 GB of memory and four
cores, where the pre-runs gave it 3 GB and one core. How much time a component takes is therefore an assumption, the
time model:

| Option of `optimize.py` | Time of a row |
|---|---|
| `--slack 1.3` (default) | 1 s for starting the component plus 1.3 times its CPU time |
| `--pessimistic-memory` | the same, but a component that ran out of memory runs to its cap and gives no answer |
| `--robust 1.0,1.3,1.3p` | several models, given by their slack and `p` for pessimistic memory; the optimizer maximizes the lowest of the scores under them, for each property |
| `--robust final` | for a table of the final run: the CPU time as it is, 10 s at the start of the run, and a measured overrun if the component is stopped at its cap (`fvlib.Additive`); only with `--engine core` |

The submitted conf maximizes the lowest score under the three models `1.0,1.3,1.3p`. The paper describes a single model,
with 10 s per run and 1 s per component started. Its scripts use the same search, with the times and the budget shifted
by these constants ([`../paper/measure/common.py`](../paper/measure/common.py)).

## Running it

**On the published table.** [`../derivations/svcomp27/`](../derivations/svcomp27/README.md) has the downloads, settings
and commands that compute the submitted conf from the table attached to the release `svcomp27`.

**On another table** ([the format](#tables)), in this directory:

```bash
python -I optimize.py --table DIR --out OUT --tools goblint,deagle,dartagnan,iekke \
    --robust 1.0,1.3,1.3p --engine fast
```

`--tools` takes the components' names in the table, which are those of fm-tools. The guards need the variable
`COOPERACE_SVB` ([below](#inputs)). In three points, this command does not have the settings of the submitted conf:

- The default decisions exclude Dartagnan in valid-memsafety and `true` of sv-sanitizers in no-overflow. The submitted
  conf uses `--decisions ../derivations/svcomp27/decisions-readmit.json`.
- Verdicts whose witness WitnessLint rejected count, unless `--lint-gate on` is given.
- Caps are whole seconds. Multiples of 5 s need [`gridopt.py`](../derivations/svcomp27/gridopt.py).

The output directory `OUT` then has

- `conf.json`, the conf, and `conf.oldformat.json`, the same schedules in the bracket mode for the
  [simulator](../simulator/README.md),
- `summary.json`: per property the score, the upper bound and whether the search was exhaustive; the scores under
  several time models; the wrong verdicts; and the provenance of the result (table, task list, time model, revision of
  this repository, command line and date),
- `per-task.tsv`: which component decides which task, and `justify.tsv`: what each accepted verdict contributes.

The wrong verdicts and the two TSV files are those at slack 1.0.

Three options answer other questions; `--help` lists them all.

- `--objective never-wrong` finds the best schedule that gives no wrong verdict on the table.
- `--near CONF --max-changes K` finds the best schedule within `K` changes of the one in `CONF`. A change adds, removes
  or moves a component, or changes its cap or its accepted verdicts.
- `--folds` also cross-validates: the tasks are divided into five parts, and each part is scored with schedules fitted
  on the other four. Tasks of one origin resemble each other, so they stay in one part.

## Files

- The search: `core.py` has the evaluator and a plain branch and bound, `fastcore.py` a faster one that finds the same
  optimum. `leanengine.py` calls `fvopt`, an engine written in Lean and proved correct
  ([`../lean/`](../lean/README.md)). `--engine core|fast|lean` selects one of them (default `core`); the submitted conf
  was computed with `fast`.
- Input and output: `data.py` loads the table. `fvlib.py` has the guards, the time models and the conf writer.
  `build.py` makes the search problems and checks that table, task list and time model go together. `impl.py` finds the
  files of CoOpeRace that the model reads. `fvout.py` makes the TSV files.
- Commands: `optimize.py` computes a conf. `portfolio.py` finds the best set of `n` components from a pool; `pool.py`
  writes the pool, `portfolio_check.py` recomputes the result independently, and `portfolio_report.py` reports on given
  sets (leaving one component out, swapping one, cross-validation).
- [`PROOFS.md`](PROOFS.md) says which theorem justifies which part of the search, and what is only tested.
  [`FORMAT.md`](FORMAT.md) describes the input and output of `fvopt`.

The scripts need Python 3.10 or later with numpy, pandas and pyarrow, and PyYAML for the guards. They import each other
by their plain names and put this directory and `../simulator` on `sys.path` themselves.

## Inputs

Data outside this repository is named by environment variables. The published table needs two of them:

| Variable | What it names |
|---|---|
| `COOPERACE_SVB` | a checkout of sv-benchmarks, in whose programs the guards look for calls |
| `COOPERACE_PROVENANCE` | `directories.tsv`, the origin of each sv-benchmarks directory, for cross-validation; the derivation scripts and `portfolio.py` always read it, `optimize.py` only with `--folds` |

If programs cannot be read, because `COOPERACE_SVB` is not set or PyYAML is missing, the commands print a warning and
apply no guard to them. The schedules are then fitted to verdicts that CoOpeRace ignores.

The other variables are for special cases:

| Variable | What it names |
|---|---|
| `COOPERACE_FREEZE_FULL`, `COOPERACE_FREEZE_REDUCED` | the two task lists of the pre-run; default: `freeze-tasks.tsv` and `freeze-minus-open-mrs.tsv`, with 3,152 and 3,099 pairs of a task and a property, in [`../derivations/svcomp27/`](../derivations/svcomp27/README.md) |
| `COOPERACE_SRC` | the CoOpeRace whose component names (`src/cooperace/components.py`) and witness table (`conf/witnesses.json`) are read: a directory, or a commit of this repository such as the tag `svcomp27`; default: this checkout |
| `COOPERACE_IMPL_CACHE` | the directory for the files of such a commit and for task lists and tables that the scripts generate; default: `cooperace-impl-cache` in the system's temporary directory |
| `COOPERACE_FMTOOLS` | the `data/` directory of fm-tools, where `pool.py` and `portfolio_check.py --make-pool` read which tools are meta-verifiers; without it they recognize none, and only `pool.py` says so (`no fm-tools entry`) |

A variable that is not set and has no default stands for a path that begins with `unset-` and its name, so that an error
message about a missing file shows which variable to set.

### Tables

A table is a directory with

- `allconc.parquet`, one row per component and task with the columns `tool`, `subcat` (such as
  `C.no-data-race.Concurrency`), `task` (the path of the task in sv-benchmarks), `status`, `cat` (the result category),
  `expected` (the expected verdict), `score` and `cpu` (CPU seconds), and
- `table/validated-concurrency.parquet`, the validators' results, from which `--lint-gate on` takes those of
  WitnessLint. Without this file, no verdict is ignored for its witness.

The task list says which tasks count. It is a TSV file with the columns `property`, `task` and `expected_verdict`, given
with `--freeze`. The default is the list that the table records, if it records one, and else
`freeze-minus-open-mrs.tsv`; a table of the final run that records none needs `--freeze`.

A table can also record its phase (pre-run or final run), its task list and the tasks that the competition excluded, in
a `manifest.json` or in its Parquet metadata. The published table records that the excluded tasks are left out, but no
phase, and is read as a pre-run table. The commands print what is known about the table. They refuse a task list or a
time model that does not go with it, and a component without a row for every task; the message names the option that
allows it, if there is one. `--replace-rows TOOL=TABLE` takes the rows of one component from another table.

## Tests

From the repository's root:

```bash
python -m pip install --group optimizer   # numpy, pandas, pyarrow and pytest (pyproject.toml); pip 25.1 or later
python -m pytest -q -p no:cacheprovider optimizer/tests
```

The tests take about 15 minutes on one core. Most of this time goes into comparisons with brute force over many random
instances, which are marked `slow`; `-m "not slow"` leaves them out, as the CI does (`.github/workflows/ci.yml`, job
`optimizer-tests`). Tests that need `fvopt`, Lean or real tables are skipped without them; `-rs` prints what is missing.
