# Simulator

`simulate.py` simulates a CoOpeRace conf on the per-task results of an SV-COMP pre-run. Its docstring states the
model.

    python simulate.py CONF.json TABLE [--svb SV_BENCHMARKS] [--out per-task.tsv]

TABLE is a Parquet file with one row per tool and task and the columns of `COLS` in `simulate.py`, or a directory with
that file as `table/verified.parquet`. The inputs of [`../derivations/svcomp27/`](../derivations/svcomp27/README.md)
do not include such a file, so this command needs a table of your own; the derivation needs only the functions below.

The optimizer imports it as the flat module `simulate` (`../optimizer/fvlib.py` puts this directory on `sys.path`):
the first-verdict model takes the property list, the task universe and the guard check (`ignoreIfCalls`) from here.

Python 3.10 or later with pandas and pyarrow (PyYAML for the guards).
