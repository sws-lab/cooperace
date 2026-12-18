# Derivation of the SV-COMP 2027 configuration

These scripts compute CoOpeRace's SV-COMP 2027 configuration `conf/svcomp27-opt-g5-o8saf-iekke-readmit.json` from
the pre-run results, with the optimizer in `../../optimizer`.

- `cands.py`: the model, objective and gate on a table; `cands.py optimum` fits the exact optimum on the whole table
  and on its five provenance folds (`fits.json`, with certificates).
- `gridopt.py`: `cands.py optimum` with every candidate cap on a grid of `GRID` seconds (5 for the conf).
- `score.py`: scores optimum directories and writes their build confs (`svcomp27-opt-<name>.json`).
- `decisions-readmit.json`: the verdict decisions of the conf (`--decisions readmit`).
- `freeze-minus-open-mrs.tsv`: the reduced task list, the freeze without the 53 cells of the tasks that the
  sv-benchmarks merge requests !1847, !1855 and !1865 change (3,099 cells); the primary task list of `cands.py`.
- `freeze-tasks.tsv`: the whole freeze task list of 8 November 2026 (3,152 cells).
- `decisions-2026-11-16.json`: another set of decisions, the optimizer's default (`build.DECISIONS`) and
  `--decisions dec16`; the conf does not use it.

## Inputs

In the repository: the two task lists and `decisions-readmit.json` here, and CoOpeRace's `src/cooperace/components.py`
(display names) and `conf/witnesses.json` (the lint gate). The command reads these two from the checkout or export
it runs in; in a clone, `--cooperace svcomp27` reads them from the submitted version instead, which the result depends
on once they change. fm-tools is not read.

Attached to the release of the tag `svcomp27` (<https://github.com/sws-lab/cooperace/releases/tag/svcomp27>), whose
notes give the sha256 of every file: `svcomp27-inputs.tar.gz` (13,616,893 bytes), which unpacks to

- `tables-1205-noesbmc/`, the pre-run table: the organizers' SV-COMP 2027 pre-run results as of 19 November 2026,
  each tool's newest pre-run, the validator esbmc:violation not counted, without the 53 cells that the reduced list
  leaves out.
  The scripts read `allconc.parquet` (1,005,404 bytes) and `table/validated-concurrency.parquet` (13,455,490 bytes).
  The result depends on this table.
- `directories.tsv` (1,187 bytes), the provenance group of each sv-benchmarks directory. It is read only for the five
  folds, whose held-out scores are in `fits.json`; the conf does not depend on it.

sv-benchmarks at its tag `svcomp27-freeze` (<https://gitlab.com/sosy-lab/benchmarking/sv-benchmarks>): the guards
read the task sources for the functions they call.

## Command

The command needs Python 3.10 or later with numpy, pandas, pyarrow and PyYAML. Put `svcomp27-inputs.tar.gz` into
`derivations/svcomp27/inputs/`, check its sha256 against the release notes, then:

    cd derivations/svcomp27
    (cd inputs && tar -xzf svcomp27-inputs.tar.gz)
    mkdir -p OUT
    export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GRID=5 \
           COOPERACE_FREEZE_FULL=$PWD/freeze-tasks.tsv COOPERACE_FREEZE_REDUCED=$PWD/freeze-minus-open-mrs.tsv \
           COOPERACE_SVB=/path/to/sv-benchmarks COOPERACE_PROVENANCE=$PWD/inputs/directories.tsv
    TABLE=$PWD/inputs/tables-1205-noesbmc
    python -I gridopt.py optimum g5 --tools goblint,ikos-conc,ugemcutter,dartagnan,deagle,theta,saf,iekke \
        --decisions readmit --table $TABLE --out OUT/g5
    python -I score.py $TABLE OUT OUT/g5
    sha256sum OUT/svcomp27-opt-g5.json

The output directory must be named `g5`: `score.py` names the conf after it. Expected:
`aa17da3163ee21a3eca8d86c9a6dfd6f468e54f2e92a5f1e554d2bf709499d5c`, the sha256 of
`conf/svcomp27-opt-g5-o8saf-iekke-readmit.json`. The fit takes about 1.5 minutes and under 1 GB of memory.
`OUT/g5/fits.json` records the run's provenance (paths, date, revisions, command line), so it is not byte-comparable
between runs; compare the `sched` and `cert` of its fits. The conf carries no provenance.
