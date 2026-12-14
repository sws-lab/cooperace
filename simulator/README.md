# Simulator

`simulate.py` simulates a CoOpeRace conf on the per-task results of an SV-COMP pre-run. Its docstring states the
model.

    python simulate.py CONF.json PRERUN_DIR [--svb SV_BENCHMARKS] [--out per-task.tsv]

The optimizer imports it as the flat module `simulate` (`../optimizer/fvlib.py` puts this directory on `sys.path`):
the first-verdict model takes the property list, the task universe and the guard check (`ignoreIfCalls`) from here.

Python 3.10 or later with pandas and pyarrow (PyYAML for the guards).
