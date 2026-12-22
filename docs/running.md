# Running CoOpeRace

CoOpeRace needs Python 3.10 or later and PyYAML, which the bundled BenchExec wheel in `lib/` imports (the
competition image has it as `python3-yaml`). The helper scripts need more: [`pyproject.toml`](../pyproject.toml)
lists their packages as the `scripts` extra, and the packages of the checks in `.github/workflows/ci.yml`
as the `dev` dependency group. The project is not installed as a package; the launcher runs from its checkout.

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
- What the components need, the `required_ubuntu_packages` of their fm-tools entries for Ubuntu 26.04, which
  `scripts/sv-comp/required-packages.py` prints (among them Java 21 for ULTIMATE GemCutter and Theta, `clang` for
  Dartagnan, `clang-21` and `llvm-21` for SAF, and `gcc`).

CoOpeRace can be started from any working directory: it finds its `lib/`, `conf/` and `tools/` from the location of the launcher. `--prop` is required. CoOpeRace recognizes the property from the formulas in the property file (unreach-call, no-overflow, valid-memsafety or no-data-race, as sv-benchmarks writes them) and runs the conf's strategy for that property; a conf can give each property its own strategy ([`conf/README.md`](../conf/README.md)). A property the conf has no strategy for, and a property file of none of these four properties, are refused. The default conf, `conf/svcomp27.json`, has a strategy for each of the four. The last line of the output is `CoOpeRace verdict: true`, a `false` that names the property, or `unknown`: `false(no-data-race)` for no-data-race (BenchExec's tool-info module for CoOpeRace passes the line through, and SV-COMP's scoring counts a plain `false` of an active participant as correct-unconfirmed, 0 points, whatever the validators say); for the other properties too a `false` names the property, as BenchExec's result for the component the verdict is taken from does: `false(unreach-call)`, `false(no-overflow)`, or `false(valid-deref)`, `false(valid-free)` or `false(valid-memtrack)` for valid-memsafety. With a conf of the bracket mode, when two tools of the bracket that decides contradict each other, it is `CoOpeRace verdict: ERROR (contradiction: Goblint true, Dartagnan false)`, naming them, which BenchExec scores as an error. A component's status counts as a verdict only if it belongs to the task's property: `false(unreach-call)` is no verdict on a no-data-race task, and a plain `false` is none on a valid-memsafety task, whose expected `false` names the violated sub-property. A defect of the command line, the property, the conf or the installation ends CoOpeRace with status 1 (2 for a command line that argparse refuses), one line `CoOpeRace: error: ...` on stderr and no verdict line, which BenchExec records as ERROR. A component that runs and fails is not such a defect: its status is printed and it counts as a component that gave no verdict.

CoOpeRace runs every component through BenchExec's `RunExecutor` in its container (`src/cooperace/execution.py`), as CoVeriTeam runs its actors: the component's directory is an overlay, from which its witness files are collected, the conf's limits and the component's task limit are limits of the cgroup of the component's run ([`conf/README.md`](../conf/README.md)), and stopping a component kills its container with every process in it. Each component's block ends with a line `Tool name: X Measured: ...` with the CPU time, wall time and memory BenchExec measured. The container needs user namespaces and the limits need cgroups v2, which CoOpeRace has inside the container of `runexec` or `benchexec`. Before any component starts, CoOpeRace checks that BenchExec can make the container; where it cannot, as from a plain shell on Ubuntu 24.04, it ends with status 1, a line `CoOpeRace: error: ...` that points to "Running CoOpeRace by hand" in [`../README.md`](../README.md), and no verdict line. It has no way of running a component without the container.

## Tests

The unit tests need no component; those that make a BenchExec container are skipped where the machine does not allow
it. From the repository's root:

```bash
python3 -m venv .venv && .venv/bin/python -m pip install --group dev   # pip 25.1 or later
.venv/bin/python -m pytest -q -m "not slow" tests/unit
```

Without `-m "not slow"`, pytest also runs the randomized cross-checks. They wait in real time, take much longer, and
some check that an answer is out within half a second, which a heavily loaded machine can miss.
[`optimizer/README.md`](../optimizer/README.md#tests) describes the optimizer's tests, and
[`tests/integration/`](../tests/integration/README.md) the suite that runs the real components.

## Known limits

- **A failure of CoOpeRace's own ends the run without a verdict line.** A witness that cannot be delivered (the working directory is full or read-only), a work directory that cannot be made (`ComponentRunner.prepare`), and a failed check that BenchExec can make a component's container (`ComponentRunner.container_problems`, one attempt) end CoOpeRace with `CoOpeRace: error: ...` on stderr and no verdict line, which BenchExec's tool-info module reads as ERROR: the task gets no result (`tests/unit/test_execute.py`, `tests/unit/test_cli.py`).
- **The task limit ends nothing.** A component that reaches its task limit (`pids.max`) is not killed: its `fork` and `pthread_create` fail, and a verdict it prints afterwards is accepted like any other. CoOpeRace does not see that the limit was reached.
- **A component's log is read whole.** CoOpeRace gives `RunExecutor` no `maxLogfileSize` and reads a component's whole log into its own process, which takes about five times the log's size in memory; BenchExec shrinks the log of a tool run alone to 20 MB. The largest component logs seen are about 2 MB.
- **Tool-info code runs in CoOpeRace's own process.** The tool-info modules of Deagle (`executable`) and Theta (`cmdline`) run the tool with `--version` or `version` to learn its version, outside any container, limit and timeout, before the components start (Theta's is a JVM started with `-Xmx14210m`). Only the version probe of the ULTIMATE tools is bounded (`ComponentRunner.probe_versions`, 60 s).
- **The verdict line is printed without the print lock.** A component thread left behind after the run (`CoOpeRace: ... left behind`) could print its block after the verdict line while the interpreter shuts down, and BenchExec's module reads only the last line. This has not been seen.
