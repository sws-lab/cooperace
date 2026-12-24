# The smoke test of a component

This document is for the maintainers of CoOpeRace. When a component publishes a new archive, what breaks usually shows
only inside CoOpeRace: a renamed witness file, an option that the tool-info module must pass, an output line that it no
longer reads. [`scripts/component-smoke.py`](../scripts/component-smoke.py) says within minutes whether CoOpeRace runs
one archive of one [component](components.md). It needs PyYAML:

```bash
python3 scripts/component-smoke.py run goblint                          # the archive that the lock file names
python3 scripts/component-smoke.py run goblint --archive registered     # the newest archive in fm-tools
python3 scripts/component-smoke.py run goblint --archive 24288102       # a Zenodo record
python3 scripts/component-smoke.py all --tools-list tools.txt tools-pool.txt --archive registered
python3 scripts/component-smoke.py report <run directory>               # evaluates a run again
```

A component is given by its name in fm-tools. `--archive` takes the ID or the DOI of a Zenodo record, a zip file, an
unpacked directory, `registered`, or `bundled`, the default, which is the archive in `tools.txt` or `tools-pool.txt`.

## What it needs

The test runs in the competition's Docker image, on one core. `--cpus` names the core, by default core 15, which the
machine must have. The following options name the other inputs. Each can also be set in the environment:

| Option | Environment variable | Value |
|---|---|---|
| `--work` | `COMPONENT_SMOKE_WORK` | the directory for archives and runs |
| `--svb` | `COMPONENT_SMOKE_SVB` | a checkout of sv-benchmarks |
| `--benchexec` | `COMPONENT_SMOKE_BENCHEXEC` | a checkout of BenchExec |
| `--wrapper` | `COMPONENT_SMOKE_WRAPPER` | a directory with the two files described below |
| `--witnesslint` | `WITNESSLINT_DIR` | optional: the unpacked archive of WitnessLint, such as `tools/witnesslint` |

The directory of `--wrapper` must contain two files that are not in this repository and that you have to write:

- `container.sh`, of which only the line `IMG=<image>` is read. It names the competition image, which is
  `COMPETITION_IMAGE` in [`scripts/sv-comp/Dockerfile`](../scripts/sv-comp/Dockerfile).
- `benchexec-launcher`, a program that starts `benchexec` from the checkout of BenchExec. In the container, the checkout
  is `/home/cwd/benchexec-src`, and this program is `/usr/bin/benchexec`, the path to which BenchExec's AppArmor profile
  grants user namespaces.

The script stops if less than 15 GB would remain free on the disk of `--work`. `--static-only` makes only the static
checks of the archive and needs only `--work`.

With `--fm-tools-dir`, the script reads fm-tools from a checkout with full history instead of its main branch. An
archive that fm-tools no longer lists is looked up at the commit that `tools-unlisted.txt` names for it, or else at
`FM_TOOLS_REVISION`.

## What it does

1. **It fetches the archive** into a new directory, as `scripts/download-tools.py` does, and checks it against Zenodo's
   MD5 sum. It then runs [`scripts/archive-static-check.py`](../scripts/archive-static-check.py), which checks for some
   components that the files, options and output strings on which CoOpeRace relies are there.
2. **It runs the component on a few tasks**, those of
   [`scripts/component-smoke-tasks.tsv`](../scripts/component-smoke-tasks.tsv). For each property that the component is
   used for, these are a correct `true`, a correct `false`, a task on which it soon ends without an answer, and one
   program in an ILP32 and an LP64 version, as far as the pre-run has such tasks. The file has no tasks for Dartagnan in
   valid-memsafety and for ULTIMATE GemCutter in no-data-race.

   A copy of CoOpeRace runs them. Its conf runs this component alone, with the limits and the `ignoreIfCalls` of the
   default conf, or of the conf given with `--conf`. The copy also keeps the component's witness files and lists every
   file that the component wrote in its container. BenchExec's `benchexec` starts the copy through CoOpeRace's tool-info
   module, one task at a time, with the limits of the pre-run: 3 GB of memory, one core and 15 min
   ([`scripts/component-smoke-inside.sh`](../scripts/component-smoke-inside.sh)).
3. **It compares the results** with the expected verdicts and with the pre-run, and writes `results.tsv` and
   `summary.md` into the directory of the run. For each task, they give the status and the verdict, the witness files
   with the results of CoOpeRace's own check and of WitnessLint, the CPU time, the memory, and the highest number of
   processes and threads.

## What counts as a failure

For each failure, the script prints one line that begins with `FAIL <component>` and gives the task and the reason. It
then exits with status 1. The failures are:

- CoOpeRace ends without a verdict line, or prints no status of the component;
- the verdict is wrong, differs from that of the pre-run, or does not count for the property, such as
  `false(unreach-call)` on a no-data-race task;
- the pre-run has an answer and this run has none, although no limit ended it; the line then quotes the last output that
  looks like a verdict;
- a verdict that needs a witness has none, a witness file has a name that `REGISTRY` does not list, or WitnessLint
  rejects a witness;
- the component used more than half of the processes and threads that it may have;
- the version of the component could not be determined, or a static check failed;
- CoOpeRace's own entry in fm-tools lacks an Ubuntu package that the component requires.

## Other components and new tasks

A component of the pool, which the default conf does not run, is run without limits of its own on the tasks that the
task file has for it: tasks of all four properties for CPAchecker, and of unreach-call and valid-memsafety for
sv-sanitizers. For nacpa, RacerF, ULTIMATE Automizer and ULTIMATE Taipan the file has no tasks, so the script only
fetches the archive and compares its Ubuntu packages. For a component without an entry in `REGISTRY`, it says
`no registry entry` and lists what an entry would need, taken from the component's entry in fm-tools.

`select` prints a task file made from a table of pre-run results, `verified.parquet`, which this repository does not
contain. It needs pandas:

```bash
python3 scripts/component-smoke.py select --table verified.parquet --svb <sv-benchmarks> \
    --component goblint=<DOI> ... > tasks.tsv
```
