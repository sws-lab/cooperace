# Derivation of the SV-COMP 2027 configuration

The scripts in this directory compute the conf, CoOpeRace's [configuration file](../../conf/README.md), that was
submitted to SV-COMP 2027. They compute it from the results of the pre-runs, in which the organizers run all verifiers
before the competition. The result is the file `conf/svcomp27.json`, byte for byte.

For each property, the conf has the schedule with the highest score on these results: the order of the components, the
limit on the CPU time of each, its cap, and the verdicts that are accepted from it. The
[optimizer](../../optimizer/README.md) finds the schedules, and its README explains the
[model](../../optimizer/README.md#the-model). For this conf,

- the components are Goblint, IKOS-ConC, ULTIMATE GemCutter, Dartagnan, Deagle, Theta, SAF and iekke;
- the score of a property is the lowest under three [time models](../../optimizer/README.md#time-models),
  `1.0,1.3,1.3p`;
- the caps are multiples of 5 s;
- a verdict that needs a witness counts only if WitnessLint did not reject the witness;
- verdicts of Dartagnan and Deagle are ignored in programs that call certain functions (`decisions-readmit.json`).

## Commands

The scripts need Python 3.10 or later with numpy, pandas, pyarrow and PyYAML. First install these and download the
[inputs](#inputs):

```bash
cd derivations/svcomp27
python3 -m venv .venv && .venv/bin/pip install numpy pandas pyarrow PyYAML
mkdir -p inputs OUT && cd inputs
curl -LO https://github.com/sws-lab/cooperace/releases/download/svcomp27/svcomp27-inputs.tar.gz
sha256sum svcomp27-inputs.tar.gz      # compare with the release notes
tar -xzf svcomp27-inputs.tar.gz
git clone --depth 1 --branch svcomp27-freeze --filter=blob:none --sparse \
    https://gitlab.com/sosy-lab/benchmarking/sv-benchmarks.git
tail -n +2 ../freeze-minus-open-mrs.tsv | cut -f2 | cut -d/ -f1,2 | sort -u | \
    git -C sv-benchmarks sparse-checkout set --stdin
cd ..
```

Then compute the schedules and write the conf, in `derivations/svcomp27`:

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GRID=5 \
       COOPERACE_SVB=$PWD/inputs/sv-benchmarks COOPERACE_PROVENANCE=$PWD/inputs/directories.tsv
TABLE=$PWD/inputs/tables-1205-noesbmc
.venv/bin/python -I gridopt.py optimum \
    --tools goblint,ikos-conc,ugemcutter,dartagnan,deagle,theta,saf,iekke \
    --decisions readmit --table $TABLE --out OUT/g5
.venv/bin/python -I score.py $TABLE OUT OUT/g5
sha256sum OUT/svcomp27-opt-g5.json
```

The computation takes about 1.5 minutes and less than 1 GB of memory. The result has been checked with Python 3.12,
numpy 2.5.5, pandas 3.1.2 and pyarrow 26.0.1.

## Expected result

The last command prints `aa17da3163ee21a3eca8d86c9a6dfd6f468e54f2e92a5f1e554d2bf709499d5c`, the sha256 of
`conf/svcomp27.json`. If it prints another one, look first for a warning that programs cannot be read: the scripts then
did not ignore the verdicts that they should, because `COOPERACE_SVB` is wrong or PyYAML is missing.

The tag `svcomp27` has the same file under the name `conf/svcomp27-opt-g5-o8saf-iekke-readmit.json`, but not these
scripts.

- `gridopt.py` writes `OUT/g5/fits.json`. It has the schedules computed on all tasks, and for cross-validation five more
  sets of schedules, each computed without one fifth of the tasks. For each schedule it has a certificate: the score, a
  proven upper bound, and whether the search was exhaustive. The file also records paths, date and command line, so two
  runs differ there; compare `sched` and `cert`. The file `OUT/g5/conf.json` beside it is the same conf as the submitted
  one, but with the keys in another order and other indentation, so its sha256 differs.
- `score.py` writes the schedules for all tasks as the conf `OUT/svcomp27-opt-g5.json`, which it names after the
  directory `g5`. It also prints scores: `robust` is the one that is maximized, `1.0`, `1.3`, `1.3p` and `1.5` are those
  under single time models, and `h1.0` and `h1.3` are those from cross-validation. `wrong` and `hwrong` count wrong
  verdicts, and `open` counts the searches that were not exhaustive.

## Files

A *cell* is a pair of a task and a property. The *freeze* is the state of sv-benchmarks that was fixed for the
competition, its tag `svcomp27-freeze`.

| File | Content |
|---|---|
| `gridopt.py` | runs `cands.py optimum` with caps that are multiples of `GRID` seconds |
| `cands.py` | the settings above, and `optimum`, which computes the schedules |
| `score.py` | scores the schedules and writes the conf |
| `freeze-tasks.tsv` | the tasks of the four properties at the freeze: 3,152 cells |
| `freeze-minus-open-mrs.tsv` | the task list that is used here: without the 53 cells of tasks that the sv-benchmarks merge requests !1847, !1855 and !1865 change; 3,099 cells |
| `decisions-readmit.json` | the decisions that are used here (`--decisions readmit`): the functions for which verdicts are ignored; no verdict is excluded |
| `decisions-2026-11-16.json` | the default of `optimize.py`, not used here: the same functions; in addition, Dartagnan in valid-memsafety and `true` of sv-sanitizers in no-overflow are excluded |

## Inputs

**Attached to the release [`svcomp27`](https://github.com/sws-lab/cooperace/releases/tag/svcomp27)**, whose notes give
the sha256 of every file, is `svcomp27-inputs.tar.gz` (13,616,893 bytes). It contains

- `tables-1205-noesbmc/`, the pre-run table: the organizers' results as of 19 November 2026, 12:05 UTC, with the newest
  pre-run of each verifier and without the 53 cells above. The validator esbmc:violation is not counted, so the category
  and the score of 290 cells differ from the organizers' results. The scripts read `allconc.parquet` (1,005,404 bytes)
  and `table/validated-concurrency.parquet` (13,455,490 bytes).
- `directories.tsv` (1,187 bytes), the origin of each sv-benchmarks directory, by which the tasks are divided for
  cross-validation. The conf does not depend on it.

**sv-benchmarks at its tag `svcomp27-freeze`** (<https://gitlab.com/sosy-lab/benchmarking/sv-benchmarks>): the scripts
look for function calls in the programs. The 40 directories of the task list are enough, about 100 MB.

**From this repository**, both scripts read the components' names (`src/cooperace/components.py`) and the table of
required witnesses (`conf/witnesses.json`). If these change after the submission, `export COOPERACE_SRC=svcomp27` makes
the scripts read them from the submitted version, in a clone that has this tag.
