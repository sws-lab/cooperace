# Simulator

`simulate.py` computes what a conf, CoOpeRace's [configuration file](../conf/README.md), would score on a table of
results, without running a component. The table has one row per component and task, from a run of the component alone.

**In this repository, the [optimizer](../optimizer/README.md) imports it** and uses three of its parts: the names of the
properties (`PROPS`), the reader of a task list (`load_universe`), and the check whether a program calls a function
(`called_functions`), which the guards need (`ignoreIfCalls` in a conf).

**As a command, it simulates confs of the [bracket mode](../conf/bracket-mode.md)**, in which several components can run
at the same time and a verdict can wait for another component:

```bash
python simulate.py CONF.json TABLE --svb SV_BENCHMARKS --out per-task.tsv
```

- It prints the score of each property and of C.Concurrency, and the wrong verdicts. `--out` writes the result of each
  task.
- `TABLE` is a Parquet file with the columns that `COLS` in `simulate.py` lists, or a directory with such a file as
  `table/verified.parquet`. The [published table](../derivations/svcomp27/README.md) does not have this file, so the
  command needs a table of your own.
- `--svb` names a checkout of sv-benchmarks. Without it, the guards are not applied, and the output says so.
- The docstring of `simulate.py` states the model and what it leaves out. `--help` lists the other options.

The command does not know the [first-verdict mode](../conf/README.md#the-first-verdict-mode), which the submitted conf
`conf/svcomp27.json` uses. It simulates such a conf by the rules of the bracket mode and prints a warning. The
optimizer evaluates schedules of the first-verdict mode itself, and `optimize.py` also writes them as a conf of the
bracket mode (`conf.oldformat.json`) for this simulator. The scores can differ: the simulator does not check witnesses
with WitnessLint, and it takes the CPU times of the table as they are, while the optimizer's
[time models](../optimizer/README.md#time-models) add time for starting a component and for slower runs.

`simulate.py` needs Python 3.10 or later with pandas and pyarrow, and PyYAML for the guards.
