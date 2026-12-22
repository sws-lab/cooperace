# Derivation of the SV-COMP 2027 configuration

These scripts compute CoOpeRace's SV-COMP 2027 configuration `conf/svcomp27-opt-g5-o8saf-iekke-readmit.json` from
the pre-run results, with the optimizer in `../../optimizer`.

- `cands.py`: the model, objective and gate; `cands.py optimum` fits the exact optimum on the whole table, and again
  without each of its five provenance folds (`fits.json`, with certificates).
- `gridopt.py`: `cands.py optimum` with every candidate cap on a grid of `GRID` seconds (5 for the conf).
- `score.py`: scores optimum directories and writes their build confs (`svcomp27-opt-<name>.json`).
- `decisions-readmit.json`: the verdict decisions of the conf (`--decisions readmit`).
- `freeze-minus-open-mrs.tsv`: the task list of the fit, the freeze without the 53 cells of the tasks that the
  sv-benchmarks merge requests !1847, !1855 and !1865 change (3,099 cells).
- `freeze-tasks.tsv`: the task list of the whole freeze (3,152 cells).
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
read the task sources for the functions they call. The 40 directories of the task list suffice, about 100 MB.

## Command

The command needs Python 3.10 or later with numpy, pandas, pyarrow and PyYAML. The inputs, once:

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

Then, in `derivations/svcomp27`:

    export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 GRID=5 \
           COOPERACE_SVB=$PWD/inputs/sv-benchmarks COOPERACE_PROVENANCE=$PWD/inputs/directories.tsv
    TABLE=$PWD/inputs/tables-1205-noesbmc
    .venv/bin/python -I gridopt.py optimum g5 \
        --tools goblint,ikos-conc,ugemcutter,dartagnan,deagle,theta,saf,iekke \
        --decisions readmit --table $TABLE --out OUT/g5
    .venv/bin/python -I score.py $TABLE OUT OUT/g5
    sha256sum OUT/svcomp27-opt-g5.json

The output directory must be named `g5`: `score.py` names the conf after it. Expected:
`aa17da3163ee21a3eca8d86c9a6dfd6f468e54f2e92a5f1e554d2bf709499d5c`, the sha256 of
`conf/svcomp27-opt-g5-o8saf-iekke-readmit.json`. The fit takes about 1.5 minutes and under 1 GB of memory.
`OUT/g5/fits.json` records the run's provenance (paths, date, revisions, command line), so it is not byte-comparable
between runs; compare the `sched` and `cert` of its fits. The conf carries no provenance.
