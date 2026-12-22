# The components

## The lock files

CoOpeRace is a cooperative verification tool. 
It is a meta-verifier that runs the components named in [`tools.txt`](../tools.txt), one fm-tools entry
and Zenodo DOI per line. `tools.txt` is the lock file of the components of the SV-COMP archive:
`scripts/download-tools.py` installs exactly those archives into `tools/` and records each DOI in
`tools/<name>/.doi`, and `make svcomp` packs the components it names.
[`tools-pool.txt`](../tools-pool.txt) is the lock file of the further components CoOpeRace can run, which
are not in the archive; `scripts/download-tools.py --pool` installs them too.
The options each component is run with are the `benchexec_toolinfo_options` of its version in fm-tools,
which `scripts/download-tools.py` writes into the tracked [`tools-options.json`](../tools-options.json)
(`--options-only --fm-tools-dir DIR` writes it from a checkout of fm-tools without downloading anything).
CoOpeRace reads the options from that file and refuses to run a component whose `tools/<name>/.doi` is not
the DOI recorded there. `scripts/download-tools.py --check` says whether `tools/` and `tools-options.json`
match the lock files.
Each component is bundled in the newest archive that the organizers have run in a pre-run on the current
task set. fm-tools lists a newer archive in its place once one is registered, so the script reads the entries
at one commit of fm-tools, which lists the archives of `tools.txt`. [`tools-unlisted.txt`](../tools-unlisted.txt)
names the archives of the pool that need another commit; the script says so on a line beginning `EXCEPTION`.

## Bundled components and their licenses

CoOpeRace's own files are under the MIT license (`LICENSE`). The SV-COMP archive also holds, under
`tools/<name>/`, the components of `tools.txt`, each exactly as its Zenodo archive holds it, with its
own license files and third-party notices, which apply to it alone; CoOpeRace runs each as a separate
program. One of them needs a notice here:

- **IKOS-ConC** (`tools/ikos-conc/`, Zenodo 10.5281/zenodo.24225248, by Ronghui Ruan) is a
  Modification of NASA's IKOS (`tools/ikos-conc/MODIFICATIONS.txt`) and is distributed under the NASA
  Open Source Agreement 1.3 (`tools/ikos-conc/LICENSE.txt`):
  Copyright © 2011 United States Government as represented by the Administrator of the National
  Aeronautics and Space Administration. All Rights Reserved.
  Its source code is at <https://github.com/2393591260/ikos-conc>, revision
  24358baa4b88209f105a1c17b0b8894dd8589de5 (`tools/ikos-conc/BUILD-INFO.json`), with the patch in
  `tools/ikos-conc/source-patches/`; the notices of the libraries it bundles are in
  `tools/ikos-conc/licenses/`, with the corresponding source of the Parma Polyhedra Library (GPL-3.0)
  in `tools/ikos-conc/licenses/ppl-source/`. Neither NASA nor the authors of IKOS-ConC endorse
  CoOpeRace.

`THIRD-PARTY-SOURCES.md` lists every part of the bundled components that is under the GPL or LGPL
(PPL and APRON in IKOS-ConC, APRON in Goblint, Ultimate and LTL2BA in GemCutter, the JDK class
library in Dartagnan's native image, Yices 2, MPFR and libpoly in Theta), where its licence text is in the archive, and where its
Corresponding Source is; the archive also holds `LICENSES/GPL-2.0-only.txt` and
`LICENSES/GPL-3.0-or-later.txt`.

## Checking a component archive (component smoke)

When a component publishes a new archive, what breaks usually shows only inside CoOpeRace: a renamed witness
file, an option the tool-info module must pass, an output line it no longer reads.
[`scripts/component-smoke.py`](../scripts/component-smoke.py) answers within minutes whether CoOpeRace runs one
archive of one component:

```bash
scripts/component-smoke.py run goblint                          # the archive tools.txt names
scripts/component-smoke.py run goblint --archive registered     # the newest archive fm-tools registers
scripts/component-smoke.py run goblint --archive 24288102       # a Zenodo record, a zip or an unpacked directory
scripts/component-smoke.py all --tools-list tools.txt tools-pool.txt --archive registered
scripts/component-smoke.py report <run directory>               # evaluate a run again
```

It needs `--work` (archives and runs), `--svb` (an sv-benchmarks checkout), `--benchexec` (a BenchExec
checkout), `--wrapper` (a directory with a `container.sh` whose `IMG=` line pins the competition image and a
`benchexec-launcher` mounted as `/usr/bin/benchexec`) and, for WitnessLint, `--witnesslint` (its unpacked
archive); each also from the environment (`COMPONENT_SMOKE_WORK`, `COMPONENT_SMOKE_SVB`,
`COMPONENT_SMOKE_BENCHEXEC`, `COMPONENT_SMOKE_WRAPPER`, `WITNESSLINT_DIR`). `--fm-tools-dir` reads fm-tools from a
checkout with full history instead of its main branch. An archive that fm-tools no longer lists is looked up at the
commit that `tools-unlisted.txt` names for it, else at the one `scripts/download-tools.py` reads.

For each archive it:

1. fetches it as `scripts/download-tools.py` does (the single file of the Zenodo record, its MD5 checked against
   Zenodo's, unpacked with exactly one top-level directory and the file modes kept) into a new directory, records
   its size, SHA-1 and SHA-256, and runs [`scripts/archive-static-check.py`](../scripts/archive-static-check.py);
2. runs the component on the tasks of [`scripts/component-smoke-tasks.tsv`](../scripts/component-smoke-tasks.tsv)
   (per property it is used for: a correct `true`, a correct `false`, a quick non-answer, and a pair of ILP32 and
   LP64 twins where the pre-run has one) the way CoOpeRace runs it: a copy of CoOpeRace whose conf runs the
   component alone, with the limits, phase wall-time limit and `ignoreIfCalls` the default conf (or `--conf`)
   gives it, through BenchExec's `benchexec` and CoOpeRace's tool-info module in the competition image, at the
   pre-run limits (3 GB, 1 core, 15 min), one task at a time
   ([`scripts/component-smoke-inside.sh`](../scripts/component-smoke-inside.sh)). The copy's launcher runs
   `cli.main` unchanged; it only keeps the work directory, with the component's witness files, and lists every
   file each component run wrote in its container;
3. reports per task the component's status and what `confirm_verdict` made of it, the expected verdict and the
   pre-run row, the witness files (name, entry type, format version), CoOpeRace's witness check and WitnessLint
   on them, CPU time and memory against the pre-run, the peak tasks of the component's cgroup, the files written
   outside its directory, and the witness files the archive ships. It writes `results.tsv` and `summary.md`
   into the run's directory and exits 1 with a line `FAIL <component> <task>: <reason>` per failure: a lost
   answer that no limit explains (an unread output line is quoted), a wrong or differing answer, a verdict that
   needs a witness without one, a witness file the registry does not name, a WitnessLint error, a failed version
   probe, a failed static check.

A component of the registry that the default conf does not run (a pool component) is run without limits of its
own on the properties the task file gives it. For a component without a registry entry the script says
`no registry entry` and lists what an entry would need, from its fm-tools entry. `select` writes the task file
from a pre-run table (`verified.parquet` of the organizers' results, with pandas):
`scripts/component-smoke.py select --table verified.parquet --svb <sv-benchmarks> --component goblint=<DOI> ...`.
