# CoOpeRace: Cooperative Data Race Freedom Verification

CoOpeRace is a cooperative verification tool. 
It is a meta-verifier that runs the components named in [`tools.txt`](tools.txt), one fm-tools entry
and Zenodo DOI per line. `tools.txt` is the lock file of the components of the SV-COMP archive:
`scripts/download-tools.py` installs exactly those archives into `tools/` and records each DOI in
`tools/<name>/.doi`, and `make svcomp` packs the components it names.
[`tools-pool.txt`](tools-pool.txt) is the lock file of the further components CoOpeRace can run, which
are not in the archive; `scripts/download-tools.py --pool` installs them too.
The options each component is run with are the `benchexec_toolinfo_options` of its version in fm-tools,
which `scripts/download-tools.py` writes into the tracked [`tools-options.json`](tools-options.json)
(`--options-only --fm-tools-dir DIR` writes it from a checkout of fm-tools without downloading anything).
CoOpeRace reads the options from that file and refuses to run a component whose `tools/<name>/.doi` is not
the DOI recorded there. `scripts/download-tools.py --check` says whether `tools/` and `tools-options.json`
match the lock files.
Each component is bundled in the newest archive that the organizers have run in a pre-run on the current
task set. Where fm-tools has since registered a newer archive, fm-tools main no longer lists the bundled
DOI, and the script refuses it unless [`tools-unlisted.txt`](tools-unlisted.txt) names it with the fm-tools
commit whose entry still lists it; the script then reads the version and options at that commit and says
so on a line beginning `EXCEPTION`.

The goal of the CoOpeRace project is to identify the ultimate state-of-the-art in race freedom verification,
attempt better ways of communicating intermediate results between tools, and 
provide a user interface for comparing output of different tools.

CoOpeRace needs Python 3.10 or later and PyYAML, which the bundled BenchExec wheel in `lib/` imports (the
competition image has it as `python3-yaml`). The helper scripts need more: [`pyproject.toml`](pyproject.toml)
lists their packages as the `scripts` extra, and the packages of the checks in `.github/workflows/ci.yml`
as the `dev` dependency group. The project is not installed as a package; the launcher runs from its checkout.

## What is in this repository

- The tool: the launcher `cooperace`, its code in `src/cooperace/` and the confs in `conf/`, a strategy per
  property ([`conf/README.md`](conf/README.md)). The SV-COMP archive holds these.
- [`optimizer/`](optimizer/README.md): the exact optimizer. From a table of pre-run results it finds per property
  the schedule (tool order, CPU caps, accepted verdicts) with the highest score under the model, by branch and bound.
- [`simulator/`](simulator/README.md): the model's execution of a conf on the per-task results of a pre-run. The
  optimizer takes the property list, the task universe and the guards from it.
- [`paper/`](paper/README.md): the data and scripts behind the numbers, the table and the figure of the SV-COMP 2027
  competition paper, and additional details to it.
- [`derivations/svcomp27/`](derivations/svcomp27/README.md): how the optimizer computes the submitted conf
  `conf/svcomp27-opt-g5-o8saf-iekke-readmit.json`, with the command that reproduces it byte for byte from the pre-run
  table.
- `scripts/` and `tests/`: downloading the components, building, smoke-testing and uploading the archive (the
  sections below), and the tool's tests; `.github/workflows/ci.yml` runs the checks that need no component.

The version submitted to SV-COMP 2027 is the tag `svcomp27`, archived on Zenodo as
[10.5281/zenodo.24375068](https://doi.org/10.5281/zenodo.24375068). Its release
(<https://github.com/sws-lab/cooperace/releases/tag/svcomp27>) carries the pre-run table the submitted conf was computed
from, the input of `derivations/svcomp27/`.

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

The archive of a conf variant whose conf runs Theta (`make svcomp CONF_VARIANT=<name>`; `conf/README.md`)
also holds **Theta** svcomp27 (`tools/theta/`, Zenodo 10.5281/zenodo.24339979, Apache-2.0,
`tools/theta/LICENSE`), with the licences of its libraries and solvers in `tools/theta/LIB_LICENSES.md`.

`THIRD-PARTY-SOURCES.md` lists every part of the bundled components that is under the GPL or LGPL
(PPL and APRON in IKOS-ConC, APRON in Goblint, Ultimate and LTL2BA in GemCutter, the JDK class
library in Dartagnan's native image, Yices 2, MPFR and libpoly in Theta), where its licence text is in the archive, and where its
Corresponding Source is; the archive also holds `LICENSES/GPL-2.0-only.txt` and
`LICENSES/GPL-3.0-or-later.txt`.

## Running CoOpeRace by hand

CoOpeRace runs each component in a BenchExec container, which needs user namespaces. In the competition,
`benchexec` runs `./cooperace` through BenchExec's tool-info module, and CoOpeRace makes the components'
containers inside its own. From a shell, run it under BenchExec's `runexec` with the competition's options
(`/` read-only, `/home` hidden, CoOpeRace's directory an overlay, `pids.max=5000`, 900 s of CPU time,
15 GB of memory), from CoOpeRace's directory:

```bash
TMPDIR=/tmp runexec --container --read-only-dir / --hidden-dir /home --overlay-dir . \
  --set-cgroup-value pids.max=5000 --timelimit 900s --memlimit 15GB \
  --output-directory out --result-files 'witness*' \
  -- ./cooperace --prop tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i
```

CoOpeRace's output is in `output.log`, whose last line is `CoOpeRace verdict: false(no-data-race)`, and the witness of the
component that answered is `out/witness.yml`, if it wrote one in the format its verdict needs
(`src/cooperace/witnesses.py`, by the witness table `conf/witnesses.json`); `runexec` prints its report (CPU time,
wall time, memory) and exits 0 whether or not CoOpeRace succeeded. A task under `/home` is hidden: add
`--read-only-dir` with its directory. As root in a container, as in fm-tools' CI, BenchExec can make the
components' containers without `runexec`, and `./cooperace` runs directly; `scripts/sv-comp/smoketest.sh` does
that.

The repository also has `./cooperace-run`, which is not in the SV-COMP archive. It runs the same `runexec`
command from any directory, with the task's directory readable, prints CoOpeRace's output on stdout and
`runexec`'s report on stderr, copies the witness files into the working directory, and exits with
CoOpeRace's exit status. `runexec` options go before a `--` and replace the competition's limits:

```bash
./cooperace-run --prop tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i
./cooperace-run --timelimit 60s --memlimit 4GB -- --prop task.prp task.i
```

The machine needs:

- Linux with cgroups v2, in which BenchExec can make a cgroup: from a shell under systemd that takes
  `pystemd` (Ubuntu's `python3-pystemd`). `python3 -m benchexec.check_cgroups` says whether it can.
- User namespaces for BenchExec's container. On Ubuntu 24.04, AppArmor allows them only to programs with a
  profile that permits them: install BenchExec's Debian package (with its recommended packages, among them
  `python3-pystemd` and `fuse-overlayfs`), whose `/usr/bin/runexec` has one and which `cooperace-run` uses
  when it exists, or set `sysctl kernel.apparmor_restrict_unprivileged_userns=0`. Without
  `/usr/bin/runexec`, `cooperace-run` runs the `runexec` of the bundled wheel in `lib/`.
- `fuse-overlayfs` where CoOpeRace's directory lies on an overlay file system (in a container) and is
  itself an overlay of `runexec`: the components' overlays are then a third level, which the kernel's
  overlayfs refuses.
- What the components need, the `required_ubuntu_packages` of their fm-tools entries (Java 21 for Dartagnan
  and ULTIMATE GemCutter; `gcc` for sv-sanitizers).

CoOpeRace can be started from any working directory: it finds its `lib/`, `conf/` and `tools/` from the location of the launcher. `--prop` is required. CoOpeRace recognizes the property from the formulas in the property file (unreach-call, no-overflow, valid-memsafety or no-data-race, as sv-benchmarks writes them) and runs the conf's strategy for that property; a conf can give each property its own strategy ([`conf/README.md`](conf/README.md)). A property the conf has no strategy for, and a property file of none of these four properties, are refused. The default conf, `conf/svcomp27.json`, has a strategy for each of the four. The last line of the output is `CoOpeRace verdict: true`, a `false` that names the property, or `unknown`: `false(no-data-race)` for no-data-race (BenchExec's tool-info module for CoOpeRace passes the line through, and SV-COMP's scoring counts a plain `false` of an active participant as correct-unconfirmed, 0 points, whatever the validators say); for the other properties too a `false` names the property, as BenchExec's result for the component the verdict is taken from does: `false(unreach-call)`, `false(no-overflow)`, or `false(valid-deref)`, `false(valid-free)` or `false(valid-memtrack)` for valid-memsafety. When two tools of the bracket that decides contradict each other, it is `CoOpeRace verdict: ERROR (contradiction: Goblint true, Dartagnan false)`, naming them, which BenchExec scores as an error. A component's status counts as a verdict only if it belongs to the task's property: `false(unreach-call)` is no verdict on a no-data-race task, and a plain `false` is none on a valid-memsafety task, whose expected `false` names the violated sub-property. A defect of the command line, the property, the conf or the installation ends CoOpeRace with status 1 (2 for a command line that argparse refuses), one line `CoOpeRace: error: ...` on stderr and no verdict line, which BenchExec records as ERROR. A component that runs and fails is not such a defect: its status is printed and it counts as a component that gave no verdict.

CoOpeRace runs every component through BenchExec's `RunExecutor` in its container (`src/cooperace/execution.py`), as CoVeriTeam runs its actors: the component's directory is an overlay, from which its witness files are collected, the conf's limits and the component's task limit are limits of the cgroup of the component's run ([`conf/README.md`](conf/README.md)), and stopping a component kills its container with every process in it. Each component's block ends with a line `Tool name: X Measured: ...` with the CPU time, wall time and memory BenchExec measured. The container needs user namespaces and the limits need cgroups v2, which CoOpeRace has inside the container of `runexec` or `benchexec`. Before any component starts, CoOpeRace checks that BenchExec can make the container; where it cannot, as from a plain shell on Ubuntu 24.04, it ends with status 1, a line `CoOpeRace: error: ...` that points to "Running CoOpeRace by hand" in this README, and no verdict line. It has no way of running a component without the container.

[How to download SV-COMP results logs](/src/tool_combinations)  
[How to get tool combinations and their theoretical scores](/src/tool_combinations)  
[How to create a tool configuration for CoOpeRace CLI](/conf)  

## Known limits

- **A failure of CoOpeRace's own ends the run without a verdict line.** A witness that cannot be delivered (the working directory is full or read-only), a work directory that cannot be made (`ComponentRunner.prepare`), and a failed check that BenchExec can make a component's container (`ComponentRunner.container_problems`, one attempt) end CoOpeRace with `CoOpeRace: error: ...` on stderr and no verdict line, which BenchExec's tool-info module reads as ERROR: the task gets no result (`tests/unit/test_execute.py`, `tests/unit/test_cli.py`).
- **The task limit ends nothing.** A component that reaches its task limit (`pids.max`) is not killed: its `fork` and `pthread_create` fail, and a verdict it prints afterwards is accepted like any other. CoOpeRace does not see that the limit was reached.
- **A component's log is read whole.** CoOpeRace gives `RunExecutor` no `maxLogfileSize` and reads a component's whole log into its own process, which takes about five times the log's size in memory; BenchExec shrinks the log of a tool run alone to 20 MB. The largest component logs seen are about 2 MB.
- **Tool-info code runs in CoOpeRace's own process.** The tool-info modules of Deagle (`executable`) and Theta (`cmdline`) run the tool with `--version` or `version` to learn its version, outside any container, limit and timeout, before the components start (Theta's is a JVM started with `-Xmx14210m`). Only the version probe of the ULTIMATE tools is bounded (`ComponentRunner.probe_versions`, 60 s).
- **The verdict line is printed without the print lock.** A component thread left behind after the run (`CoOpeRace: ... left behind`) could print its block after the verdict line while the interpreter shuts down, and BenchExec's module reads only the last line. This has not been seen.

## SV-COMP Smoketests in Docker

1. Check the archive in the two environments in which fm-tools' CI checks it before it can be
   registered (`ci/.gitlab-ci.yml` of fm-tools):
   ```bash
   make svcomp CONF_VARIANT=<name> FMTOOLS_ENTRY=<path or URL of fm-tools' data/cooperace.yml>
   ```
   `CONF_VARIANT` names the conf the archive runs, `conf/svcomp27-<name>.json` (`conf/README.md`). It
   must be a submission conf, in the first-verdict mode in every property
   ([`scripts/sv-comp/submission-conf.py`](scripts/sv-comp/submission-conf.py)); the build refuses
   it unset, `default` (`conf/svcomp27.json`, the bracket mode) and any conf of the bracket mode unless
   `ALLOW_BRACKET_CONF=1`, which builds an archive for comparison whose `VERSION` ends in
   `bracket-conf` and which must never be submitted.
   Without `FMTOOLS_ENTRY`, the file on fm-tools' branch `cooperace-2027` is read, which fm-tools no
   longer has, so give the entry.
   [`scripts/sv-comp/fmtools-entry.py`](scripts/sv-comp/fmtools-entry.py) reads from it the version
   that the SV-COMP 2027 participation names as `tool_version`, as the CI does, and that version's
   `required_ubuntu_packages`; it fails if the version has `full_container_images`, for which the CI
   checks no package. The archive is built with that version's name in its `VERSION`. Then two images
   are built from [`scripts/sv-comp/Dockerfile`](scripts/sv-comp/Dockerfile) and run as root with
   `docker run --privileged`, which the CI's cgroup setup needs:
   - **Check 1, `cooperace-smoketest`**, the CI job `smoke-test`: `ubuntu:26.04` by digest, the
     packages of the job's `before_script`, the version's `required_ubuntu_packages` installed with
     `apt install -y` as `fm-weck smoke-test --gitlab-ci-mode` installs them, and `./smoketest.sh` in the
     unpacked archive. `./smoketest.sh` runs `./cooperace` directly: as root, BenchExec makes each
     component's container without `runexec`.
   - **Check 2, `cooperace-smoketest-competition`**, the competition image `user:2027` by digest, in which
     nothing is installed: `dpkg --get-selections <package> | grep install` must succeed for each required
     package, as the CI job `check-installed-required-packages-2027` requires; then `./smoketest.sh`
     runs directly, and its task runs with `./cooperace` under `runexec` with the competition's options
     (`--read-only-dir / --hidden-dir /home --overlay-dir <archive> --set-cgroup-value pids.max=5000`,
     900 s, 15 GB), which must print the same verdict and a witness. That `runexec` is the bundled
     wheel's, at `/usr/bin/runexec`, the path to which BenchExec's AppArmor profile grants user
     namespaces on a host that restricts them.

   The CI's smoke test runs the archive of the version's DOI. Until that archive is uploaded, and
   whenever the DOI's archive was built from another commit, the local `dist/cooperace.zip` stands in
   for it; both checks print a line saying which archive they ran, with its `VERSION` and MD5 sum.
   The output is streamed to your terminal, and `make` returns non-zero if a check fails.
   `DOCKER_RUN_OPTIONS` passes further options to `docker run`, such as `--cpuset-cpus 8-11`.

   The archive is built from the commit `HEAD` (`scripts/svcomp-dist.sh`), which must have no uncommitted
   changes to tracked files; `ALLOW_DIRTY=1` builds a development archive from the working tree instead,
   and such an archive must never be submitted. The archive's file `VERSION` holds the version name and
   `git describe --always --dirty`, and `./cooperace --version` prints them.

2. To work in the CI image, start a shell in it and run the CI's steps by hand:
   ```bash
   docker run --rm -it --privileged --platform linux/amd64 cooperace-smoketest /bin/bash
   ci-smoke-test
   ```
   `ci-smoke-test` sets up the cgroups and runs `./smoketest.sh` in `/opt/cooperace`; afterwards
   `./cooperace` can be run there by hand. In the competition image, start the shell with
   `--tmpfs /opt/cooperace:exec` and run `competition-check`.

3. The entry's `required_ubuntu_packages` are computed by
   [`scripts/sv-comp/required-packages.py`](scripts/sv-comp/required-packages.py): the union of the
   `required_ubuntu_packages` of every component of `tools.txt`, taken from the version of its fm-tools
   entry whose DOI `tools.txt` names, and of
   [`scripts/sv-comp/own-packages.txt`](scripts/sv-comp/own-packages.txt), the packages the archive's
   own code needs, each with the reason. It warns about a component version whose
   `base_container_images` are not exactly `docker.io/ubuntu:26.04` or that has
   `full_container_images`, and fails, naming the component, when an entry lists no version with the
   DOI. `--fm-tools-dir` reads the entries from a checkout of fm-tools instead of its main branch:
   ```bash
   python3 scripts/sv-comp/required-packages.py --fm-tools-dir <fm-tools> --why   # each package and who declares it
   python3 scripts/sv-comp/required-packages.py --fm-tools-dir <fm-tools> --yaml  # the block for data/cooperace.yml
   python3 scripts/sv-comp/required-packages.py --fm-tools-dir <fm-tools> --check <path or URL of data/cooperace.yml>
   ```
   For an archive of a conf variant, whose `tools.txt` adds components of `tools-pool.txt`, pass that
   lock file with `--tools dist/cooperace/tools.txt`; the default `tools.txt` lacks them.
   `--check` compares the computed list with that of the version the SV-COMP 2027 participation names,
   prints the missing and the extra packages and exits 1 if they differ. `make svcomp` does not run it.

If you want to force a completely fresh run (no cached layers), clear BuildKit cache data before re-running:
`docker builder prune --all --force`.

## Checking a component archive (component smoke)

When a component publishes a new archive, what breaks usually shows only inside CoOpeRace: a renamed witness
file, an option the tool-info module must pass, an output line it no longer reads.
[`scripts/component-smoke.py`](scripts/component-smoke.py) answers within minutes whether CoOpeRace runs one
archive of one component:

```bash
scripts/component-smoke.py run goblint                          # the archive tools.txt names
scripts/component-smoke.py run goblint --archive registered     # the newest archive fm-tools registers
scripts/component-smoke.py run goblint --archive 24288102       # a Zenodo record, a zip or an unpacked directory
scripts/component-smoke.py all --tools-list tools.txt tools-pool.txt --archive registered
scripts/component-smoke.py report <run directory>               # evaluate a run again
```

It needs `--work` (archives and runs), `--lane` (a directory with `svb/`, an sv-benchmarks checkout, and
`latest/benchexec`, a BenchExec checkout), `--lane-wrapper` (a directory with a `container.sh` whose `IMG=`
line pins the competition image and a `benchexec-launcher` mounted as `/usr/bin/benchexec`) and, for
WitnessLint, `--witnesslint` (its unpacked archive); each also from the environment (`COMPONENT_SMOKE_WORK`,
`COOPERACE_LANE`, `COOPERACE_LANE_WRAPPER`, `WITNESSLINT_DIR`). `--fm-tools-dir` reads fm-tools from a
checkout with full history (for the commits of `tools-unlisted.txt`) instead of its main branch.

For each archive it:

1. fetches it as `scripts/download-tools.py` does (the single file of the Zenodo record, its MD5 checked against
   Zenodo's, unpacked with exactly one top-level directory and the file modes kept) into a new directory, records
   its size, SHA-1 and SHA-256, and runs [`scripts/archive-static-check.py`](scripts/archive-static-check.py);
2. runs the component on the tasks of [`scripts/component-smoke-tasks.tsv`](scripts/component-smoke-tasks.tsv)
   (per property it is used for: a correct `true`, a correct `false`, a quick non-answer, and a pair of ILP32 and
   LP64 twins where the pre-run has one) the way CoOpeRace runs it: a copy of CoOpeRace whose conf runs the
   component alone, with the limits, phase wall-time limit and `ignoreIfCalls` the default conf (or `--conf`)
   gives it, through BenchExec's `benchexec` and CoOpeRace's tool-info module in the competition image, at the
   pre-run limits (3 GB, 1 core, 15 min), one task at a time
   ([`scripts/component-smoke-inside.sh`](scripts/component-smoke-inside.sh)). The copy's launcher runs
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

## Uploading the SV-COMP archive to Zenodo

`scripts/sv-comp/upload-zenodo.py` uploads the archive as a new version of CoOpeRace's Zenodo record
and, when asked, publishes it. It requires the Python `requests` package (`pip install requests`, or
`uv run --no-project --with requests python scripts/sv-comp/upload-zenodo.py ...`). The upload takes
two runs: the first makes the draft and uploads the archive, the second publishes the draft once you
have checked it.

1. Build the archive (`make svcomp` produces `dist/cooperace.zip`). On Zenodo it is always the file
   `cooperace.zip`, whatever the local file is called (`--upload-name` changes that), and the record
   holds no other file: fm-tools accepts a record with exactly one.
2. Export a Zenodo API token with the scopes `deposit:write` and `deposit:actions` (the second
   creates new versions and publishes):
   ```bash
   export ZENODO_TOKEN="<your-token>"
   ```
3. Make the draft of the next version and upload the archive to it; `<record-id>` is a published
   version of the record:
   ```bash
   python scripts/sv-comp/upload-zenodo.py --record-id <record-id> --new-version --file dist/cooperace.zip
   ```
   `--new-version` creates the draft (Zenodo's "New version") if the record has none. A draft made in
   the Zenodo UI or by an earlier run is used instead, and a second one is never made. Zenodo copies
   the previous version's files into the new draft; the script deletes them, and if the draft holds
   any other file it lists it and stops before changing anything. An archive that the latest
   published version already holds is refused. The draft's metadata is replaced by
   `scripts/sv-comp/zenodo-metadata.json`, with its `version` set from the archive's
   `cooperace/VERSION` (`--metadata FILE` to use another file, `--no-metadata` to leave it,
   `--metadata-only` to set it and upload nothing). The archive is sent with one `PUT` to the
   draft's `links.bucket` URL, streamed from disk, and the bytes sent are printed so you can keep an
   eye on Zenodo's slow ingestion. Afterwards the MD5 Zenodo reports must be that of the local file
   and the draft must hold that one file; otherwise the script exits 1, and the file in the draft
   must be uploaded again before the record is published. The script prints the draft's record ID,
   the DOI reserved for it, its page on Zenodo and the command of the next step.
4. Check the draft on its page, then publish it with the command the first run printed, which names
   the draft:
   ```bash
   python scripts/sv-comp/upload-zenodo.py --record-id <draft-id> --publish --file dist/cooperace.zip
   ```
   This run finds the archive in the draft, sends nothing, leaves the draft's metadata as it is (so
   changes made while checking it are kept), publishes the draft, checks that the published record
   holds the one file and prints its DOI, `10.5281/zenodo.<draft-id>`. A published version cannot
   be withdrawn, so the script publishes only with `--publish`. If the publish request fails without
   a clear refusal from Zenodo, whether the draft was published is unknown: check its page before
   running again, which refuses the archive if it was published.

Pass `--sandbox` to do the same against `https://sandbox.zenodo.org`, with a token of the sandbox;
its DOIs start with `10.5072`.
