# Running CoOpeRace

This document describes how to run CoOpeRace on a program, what it prints, what the machine needs, and which limits are
known. The README's ["Running CoOpeRace by hand"](../README.md#running-cooperace-by-hand) gives the commands that
install it on Ubuntu 26.04.

## Running it on a program

CoOpeRace takes a preprocessed C program and a property file:

```bash
./cooperace-run --prop tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i
```

`cooperace-run` starts the launcher, `cooperace`, under `runexec`, the program of
[BenchExec](https://github.com/sosy-lab/benchexec) that runs a command in a container with resource limits. It sets the
competition's limits, 900 s of CPU time and 15 GB of memory, and allows 5000 processes and threads. It can be called
from any directory, and a program or property file under `/home` or `/tmp` can be read.

- CoOpeRace's output, with its error messages, goes to stdout. Its last line is the verdict, here
  `CoOpeRace verdict: false(no-data-race)`.
- The report of `runexec` (CPU time, wall time, memory) goes to stderr.
- The witness is written to the working directory as `witness.yml`. The one of an earlier run is removed first.
- The exit status is [that of CoOpeRace](#the-exit-status), 128+N if signal N ended it, and 1 if `runexec` could not
  run it.

For a program of your own:

- **Preprocess it without line markers**, for example with `gcc -E -P program.c > program.i`. With line markers,
  Dartagnan ends in an error.
- **Give its data model.** A program that was preprocessed on a 64-bit machine needs `--arch LP64`. The default is
  ILP32, for 32-bit programs.

Options for `runexec` go before a `--` and replace the limits above:

```bash
./cooperace-run --timelimit 300s --memlimit 4GB --cores 0-3 -- --prop task.prp task.i
```

The components' memory limits are shares of the run's limit and follow it. The schedule does not follow the time limit:
it is made for 900 s, so with less time `runexec` can end CoOpeRace before it prints a verdict.

The SV-COMP archive does not contain `cooperace-run`, and of the property files only `no-data-race.prp`. There, use
[`runexec` directly](#calling-runexec-directly).

## The command line

| Argument | Meaning |
|---|---|
| `FILE` | The C program. |
| `--prop FILE` | Required: the property file, which names one of the [four properties](#the-four-properties). |
| `--arch ILP32`, `--arch LP64` | The data model of the program, 32-bit or 64-bit. The default is ILP32, as for the tasks of SV-COMP that name none. |
| `--conf FILE` | The conf, CoOpeRace's configuration file, which says for each property which components run, in which order and with which limits ([`conf/README.md`](../conf/README.md)). The default is `conf/svcomp27.json` in CoOpeRace's directory. |
| `--version` | Prints the version and exits. |

The files are paths relative to the working directory. CoOpeRace finds its own files (`lib/`, `conf/` and `tools/`) next
to the launcher.

### The four properties

| File in `tests/properties/` | The program satisfies the property if |
|---|---|
| `no-data-race.prp` | no memory location has two concurrent accesses of which one is a write and one is not atomic |
| `unreach-call.prp` | the function `reach_error` is never called |
| `no-overflow.prp` | no operation on signed integers overflows |
| `valid-memsafety.prp` | every pointer that is dereferenced (`valid-deref`) or freed (`valid-free`) is valid, and no allocated memory is lost without being freed (`valid-memtrack`) |

CoOpeRace recognizes the property from the formulas in the file, not from the file's name. It refuses a file with other
formulas, and a property that the conf leaves out.

## The output

### The verdict

The last line of stdout is the verdict:

| Last line | Meaning |
|---|---|
| `CoOpeRace verdict: true` | The program satisfies the property. |
| `CoOpeRace verdict: false(no-data-race)` | The program violates the property in parentheses: `no-data-race`, `unreach-call`, `no-overflow` or, for valid-memsafety, the violated part, which is `valid-deref`, `valid-free` or `valid-memtrack`. |
| `CoOpeRace verdict: unknown` | No component gave a verdict that CoOpeRace accepts. |
| `CoOpeRace verdict: ERROR (contradiction: Goblint true, Dartagnan false)` | Two components that decide contradict each other. This occurs only with a conf of the [bracket mode](../conf/bracket-mode.md). |

A `false` names the property because SV-COMP gives a plain `false` on no-data-race no points. `benchexec` records this
form from version 3.36 on. Earlier versions, such as the one in `lib/`, record ERROR.

With the default conf, the witness is that of the component that gave the verdict. A `true` on no-data-race or
valid-memsafety has none, and a `false` on valid-memsafety can come without one
([the witness table](../conf/README.md#the-witness-table-confwitnessesjson)).

### The component runs

Above the verdict is a block for each component that ran, here shortened:

```
Memory limit of Deagle: ... bytes
CPU-time limit of Deagle: 105 s
Task limit of Deagle: 1024 tasks
---Deagle logs---
...
---end of Deagle logs---
Tool name: Deagle Status: false(no-data-race) Exit code: ...
Tool name: Deagle Result: false
Tool name: Deagle Measured: cputime=...s walltime=...s memory=...B terminationreason=none
```

- `Task limit` is the number of processes and threads that the component may have at once.
- `Status` is the result of the run as BenchExec's tool-info module for the component reads it from the output: a
  verdict, `unknown`, or how the run failed, such as `TIMEOUT`, `OUT OF MEMORY` or `ERROR (1)`.
- `Result` is the verdict that CoOpeRace takes from the status, or `unknown`. A status counts only if it belongs to the
  property of the task: `false(unreach-call)` is no verdict on a no-data-race task, and a plain `false` is none on a
  valid-memsafety task, where a `false` has to name the violated part. The line is missing for a component that
  CoOpeRace stopped.
- `Measured` gives the CPU time, the wall time and the memory that BenchExec measured, and the limit that ended the
  component, if one did.

### What became of a verdict

The lines that begin with `CoOpeRace` say what became of the components' verdicts and witnesses. With a conf of the
first-verdict mode, such as the default conf, they are the following; X is a component and V its verdict:

| Line | Meaning |
|---|---|
| `CoOpeRace: the task calls F: X:V is ignored` | the conf ignores this verdict of X on programs that call the function F |
| `CoOpeRace: WitnessLint on X's witness FILE: valid (done); the internal check passes` | the witness counts; with `invalid`, it does not. What the internal check says has no effect here |
| `CoOpeRace: WARNING: WitnessLint failed technically on ...` | the internal check decided on this witness |
| `CoOpeRace: WARNING: WitnessLint is not used (...)` | the linter failed its self-test, so the internal check decides in this run |
| `CoOpeRace: X V from a run that ended by terminationreason=cputime: no verdict in the first-verdict mode` | X printed V, but then a limit ended it |
| `CoOpeRace answer: X V, bracket 1, witness FILE (passes the check)` | X gave V with a witness that counts. Bracket 1 is the one list of accepted verdicts |
| `CoOpeRace answer: X V, bracket 1, no witness that passes the check, which the verdict needs: ignored in the first-verdict mode` | V is not accepted for lack of a witness; `no witness file` if X wrote none |
| `CoOpeRace answer: X V, which has no entry in answers: ignored` | the conf does not accept V from X |
| `CoOpeRace answer: X V, after CoOpeRace stopped it: ignored` | V came too late, for example after the verdict that ended the run |
| `CoOpeRace: the wall-time limit of phase N, S s, has passed: stopping X` | X reached the wall-time limit of its phase |
| `CoOpeRace: the run has used N s of CPU time, its budget is 870 s: stopping X` | the run's budget of CPU time is used up |
| `CoOpeRace first verdict: X V (mode first-verdict), cputime=... walltime=... memory=... terminationreason=none, witness FILE delivered (passes the check)` | the result, with BenchExec's measurements of X; `no witness delivered` if there is none |
| `CoOpeRace first verdict: none (mode first-verdict): ...` | no component gave an accepted verdict, so the result is `unknown` |
| `CoOpeRace: X did not end within 45 s: left behind` | X was still being stopped when the run ended |
| `CoOpeRace result from: X` | the component that gave the result, in both modes |

[`conf/README.md`](../conf/README.md) describes the rules behind them.

### The exit status

| Status | Meaning |
|---|---|
| 0 | CoOpeRace printed a verdict line, which can be `unknown`. |
| 1 | There is no verdict line: a file cannot be read, the property or the conf is refused, a component is not installed, BenchExec cannot make a container, or CoOpeRace itself failed, for example because it cannot write the witness. A line `CoOpeRace: error: ...` says which, on stderr of `./cooperace`. |
| 2 | The command line is wrong. |

A component that fails is not an error of CoOpeRace: its status is printed, and it counts as a component that gave no
verdict. After SIGTERM, SIGINT or SIGHUP, CoOpeRace stops its components and ends by that signal.

## What the machine needs

- **Linux on x86-64.** The archives of the components hold x86-64 programs.
- **Memory.** A run may use up to 15 GB. On a machine with less, give `runexec` a lower limit with `--memlimit`.
- **Python 3.10 or later and PyYAML** (`python3-yaml`). CoOpeRace is not installed as a package: the launcher runs from
  the checkout and uses the BenchExec wheel in `lib/`. The scripts in `scripts/` need more packages, which
  [`pyproject.toml`](../pyproject.toml) lists as the extra `scripts`.
- **Cgroups v2** for the limits. BenchExec has to be able to make a cgroup; from a shell under systemd it needs
  `python3-pystemd` for that. `python3 -m benchexec.check_cgroups` says whether it works.
- **User namespaces** for the containers. On Ubuntu 24.04 and later, AppArmor allows them only to programs whose profile
  permits it, so `./cooperace` alone cannot make its containers from a shell. BenchExec's Debian package installs such a
  profile for `/usr/bin/runexec`, which `cooperace-run` uses if it exists. Without the package, `cooperace-run` uses the
  `runexec` of the wheel in `lib/`, and the restriction has to be lifted for the whole machine with
  `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`.
- **`fuse-overlayfs`** for a run under `runexec` inside a Docker container, where CoOpeRace's directory already lies on
  an overlay file system. The overlays of the components are then a third level, which the kernel's overlayfs refuses.
- **The packages of the components**, among them Java 21 for ULTIMATE GemCutter and Theta, `clang` for Dartagnan,
  `clang-21` and `llvm-21` for SAF, and `gcc`. `scripts/sv-comp/required-packages.py` prints the list for Ubuntu 26.04
  from the components' entries in [fm-tools](https://gitlab.com/sosy-lab/benchmarking/fm-tools).

`apt` installs `python3-pystemd` and `fuse-overlayfs` together with BenchExec's Debian package, which recommends them.

## How the components are run

CoOpeRace runs each component in a BenchExec container of its own (`src/cooperace/execution.py`):

- The component's directory is an overlay. What the component writes there is discarded with the container, except for
  its witness.
- Its limits on CPU time, memory, and processes and threads are those of a cgroup, so they hold for all its processes
  together.
- To stop a component, CoOpeRace kills the container with every process in it.

CoOpeRace has no way to run a component without a container. Before the first component starts, it checks that BenchExec
can make one, and otherwise ends with status 1. BenchExec can make them in these settings:

- **Under `runexec`**, as `cooperace-run` starts it. The containers of the components are then inside that of `runexec`.
- **Under `benchexec`**, as in the competition, through BenchExec's tool-info module for CoOpeRace.
- **As root in a container**, where `./cooperace` runs directly. The continuous integration of fm-tools does this with
  the archive's `smoketest.sh` ([`scripts/sv-comp/smoketest.sh`](../scripts/sv-comp/smoketest.sh)).

### Calling `runexec` directly

This command, from CoOpeRace's directory, makes the same run as `cooperace-run`:

```bash
TMPDIR=/tmp runexec --container --read-only-dir / --hidden-dir /home --overlay-dir . \
  --set-cgroup-value pids.max=5000 --timelimit 900s --memlimit 15GB \
  --output-directory out --result-files 'witness*' \
  -- ./cooperace --prop tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i
```

- `/` is read-only, `/home` is hidden and CoOpeRace's directory is an overlay, as in the competition. For a program in
  another directory under `/home` or in `/tmp`, which is hidden too, add `--read-only-dir` with that directory.
- `pids.max` limits the run to 5000 processes and threads, so that a program that creates threads without end does not
  use up those of the machine.
- `TMPDIR=/tmp` keeps the temporary directories of `runexec` out of the directory that it overlays.
- CoOpeRace's output is in `output.log` and the witness in `out/witness.yml`.
- `runexec` prints its report and exits with status 0 whether or not CoOpeRace succeeded.

## Tests

The unit tests need no component, and those that make a BenchExec container are skipped where the machine does not allow
it. From the repository's root:

```bash
python3 -m venv .venv && .venv/bin/python -m pip install --group dev   # pip 25.1 or later
.venv/bin/python -m pytest -q -m "not slow" tests/unit
```

Without `-m "not slow"`, pytest also runs randomized cross-checks, which take about 50 minutes and can fail on a heavily
loaded machine. [`optimizer/README.md`](../optimizer/README.md#tests) describes the optimizer's tests, and
[`tests/integration/`](../tests/integration/README.md) the suite that runs the real components.

## Known limits

- **A component at its limit of processes and threads is not ended.** It cannot start another one, but CoOpeRace does
  not notice this, and accepts a verdict that the component prints afterwards like any other.
- **CoOpeRace keeps the whole output of a component in memory**, about five times its size, without a limit. The largest
  outputs seen are about 2 MB.
- **Three components are asked for their version outside a container.** CoOpeRace starts Deagle, Theta and ULTIMATE
  GemCutter with `--version` before their runs, without limits of their own. Only for ULTIMATE GemCutter does it stop
  waiting, after 60 s.
- **A component left behind can print after the verdict line.** CoOpeRace waits up to 45 s for its components to end. A
  thread that is stuck longer could still print its block after the verdict line, and BenchExec reads only the last
  line.

[`conf/README.md`](../conf/README.md#the-limits-of-a-component-and-of-the-run) describes how the limits of a component
and of the run work, and where they do not take effect.
