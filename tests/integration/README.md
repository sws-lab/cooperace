# Integration suite

This suite runs the real components of CoOpeRace on 27 small verification tasks for the four properties of SV-COMP's
concurrency category: no-data-race, unreach-call, no-overflow and valid-memsafety. Each component runs on the same tasks
alone and inside CoOpeRace, and the suite checks that

- a component gives the same verdict inside CoOpeRace as alone,
- the witness that CoOpeRace delivers is in a format that SV-COMP 2027 accepts and is confirmed by a witness validator,
- CoOpeRace applies the limits in its configuration and derives its verdict correctly from the components' answers.

Run it after a change in how CoOpeRace starts a component, reads its output or delivers its witness, and after a
component is replaced by a newer version.

## Running the suite

Set up the machine and the checkout as in the main README's ["Running CoOpeRace by
hand"](../../README.md#running-cooperace-by-hand). The Ubuntu packages installed there are also enough for the
validators. Every run of the suite goes through `benchexec`, which has to be on the path (tested with version 3.35).
From the root of the checkout:

```bash
.venv/bin/python scripts/download-tools.py --pool   # once: adds sv-sanitizers and other components outside the archive
.venv/bin/python scripts/download-validators.py     # once: the witness validators and WitnessLint, into validators/
python3 tests/integration/run.py -j 15              # the suite, on at most 15 cores
```

With `-j 15` the suite takes about 4 minutes on a machine with 16 cores. Without `-j`, as `make integration` starts it,
one run follows the other, which takes about 15 minutes.

## Reading the result

The suite prints a table with a row for each task and a column for each [run definition](#what-is-run), and below it the
result of nine [checks](#the-checks). An excerpt, with three of the columns:

```
task (expected)                                      alone-dartagnan       only-dartagnan        bracket
---------------------------------------------------  --------------------  --------------------  ---------------------
pthread-divine/tls_basic (no-data-race true, ILP32)  true 0s               true 1s               true 2s
pthread/singleton (unreach-call false, ILP32)        false [confirmed] 0s  false [confirmed] 1s  false [confirmed] 18s
...
check 1 (no wrong verdict): pass (66 of 66 pass)
...
```

A cell gives the verdict and the CPU time of the run. For a correct verdict for which [a witness
counts](#how-witnesses-are-checked), it says in brackets what became of the witness.

| In a cell | Meaning |
| --- | --- |
| `[confirmed]` | The validator confirms the witness. |
| `[rejected]`, `[unknown]` | The validator contradicts the witness, or gives no answer. |
| `[not validated]` | No validator ran on the witness: the task names none, or `--no-validation` was given. |
| `[no witness]` | There is no witness. |
| `lint ERROR (...)` | WitnessLint does not accept the witness, for the reason in parentheses. |
| `WRONG` | The verdict is not the expected one. |
| `-` | The run definition does not run this task. |

The lines directly below the table name the components that are not installed and the tasks that were left out. The
checks cover only what ran, so a `pass` says nothing about these.

Each failure is listed below its check, with the run definition, the task and the reason. Two tasks can fail although
CoOpeRace works correctly; they are described under [Known limits](#known-limits).

The exit status is 0 if every check passes and 1 if one fails. It is 2 if the suite could not run, with the reason on
stderr: for example, a validator is missing, a call of `benchexec` failed, or `tools/` holds another archive of a
component than the one whose options `tools-options.json` records.

## What is run

A *conf* is CoOpeRace's configuration file. It says for each property which components run, when and with which limits,
and which of their verdicts count ([`conf/README.md`](../../conf/README.md)). The suite has confs of its own in
[`tests/integration/conf/`](conf). There are four kinds of run definition:

| Run definition | What runs | On which tasks |
| --- | --- | --- |
| `alone-<component>` | the component without CoOpeRace, with the options that `tools-options.json` records for it | the tasks that the component owns |
| `only-<component>` | CoOpeRace with `only-<component>.json`, in which this component is the only one | the same tasks |
| `bracket` | CoOpeRace with [`bracket.json`](conf/bracket.json), in which several components work together | every task that it can answer |
| `goblint-1s` | CoOpeRace with [`goblint-1s.json`](conf/goblint-1s.json): Goblint with a CPU-time limit of 1 s, then Dartagnan with 70% of the run's memory | one task of its own |

The *owners* of a task are the components that are expected to answer it alone. By default, the suite runs those owners
that `bracket.json` names: Goblint, Dartagnan, sv-sanitizers, Deagle and ULTIMATE GemCutter. `--components all` adds
ULTIMATE Automizer and iekke. The default makes 66 verification runs, 22 `alone-`, 22 `only-`, 21 with `bracket` and 1
with `goblint-1s`, followed by the runs that check the witnesses.

`bracket.json` is a conf of the [bracket mode](../../conf/bracket-mode.md): the components run in phases, several at a
time, and the most trusted answer decides. The tasks are chosen for this conf. Six of them do not run with it: the task
of `goblint-1s`, and five whose expected verdict it accepts from none of their owners. These are the four that only
ULTIMATE Automizer or iekke own, and `goblint-regression/04-mutex_21-sound_base`.

CoOpeRace's default conf runs instead of `bracket.json` with `--config conf/svcomp27.json`. It is made for the limits of
SV-COMP and lets a single component use up to 645 s, so raise the [limits of a run](#the-limits-of-a-run) for it. Check
8 can fail with it, because the tasks of this check are chosen for `bracket.json`.

Besides CoOpeRace itself, an `alone-` run differs from the `only-` run of the same component in three points:

- The `alone-` runs use the BenchExec version in `lib/`, whose tool-info modules CoOpeRace uses too, except for
  Dartagnan. All other runs use the installed BenchExec.
- CoOpeRace adds options that say where the component writes its witness, and for Goblint the option
  `--set exp.region-offsets false`.
- CoOpeRace tells Dartagnan the data model of the task. Alone, Dartagnan takes every task as LP64, because the tool-info
  module of BenchExec 3.35 does not pass the data model on.

## Options

| Option | Effect |
| --- | --- |
| `-j CORES` | Use the first CORES of the available cores, for CORES // `--cores` runs at a time: 7 with `-j 15` and 2 cores per run. |
| `--tasks TEXT` | Run only the tasks whose name contains TEXT. It can be given several times. |
| `--components LIST` | Run these components alone and with `only-<component>`: their directories in `tools/`, separated by commas, or `all`. |
| `--config FILE` | Run CoOpeRace with this conf instead of `bracket.json`. It can be given several times. |
| `--no-validation` | Do not check the witnesses. Checks 2 and 4 then fail, because no witness is confirmed. |
| `--timelimit`, `--walltimelimit`, `--memlimit`, `--cores` | Change the [limits of a run](#the-limits-of-a-run). |
| `--out DIR` | Write to DIR instead of `tests/integration/out`. |

`run.py --help` lists all options.

## How witnesses are checked

A witness counts for every `false`, and for a `true` of unreach-call and no-overflow: these are the verdicts for which
SV-COMP 2027 has a witness format ([the witness table](../../conf/README.md#the-witness-table-confwitnessesjson)). The
suite takes the witness from the result files of the run, as the competition does. WitnessLint checks its format, and
the validator that `manifest.json` names for the task has to confirm it. A validator confirms the witness of a `false`
by answering `false`, and that of a `true` by answering `true`.

| Name in `manifest.json` | Validator and its version in fm-tools | Witness of | Archive with which the tasks were chosen |
| --- | --- | --- | --- |
| `uautomizer` | ULTIMATE Automizer `svcomp27-violation` | `false` | 10.5281/zenodo.23295622 |
| `theta` | Theta `svcomp27-validator` | `false` | 10.5281/zenodo.23184251 |
| `concurrentwitness2test` | ConcurrentWitness2Test `svcomp27` | `false` of no-data-race | 10.5281/zenodo.21342108 |
| `uautomizer-correctness` | ULTIMATE Automizer `svcomp27-correctness` | `true` | 10.5281/zenodo.23295622 |
| `ugemcutter-correctness` | ULTIMATE GemCutter `svcomp27-correctness` | `true` | 10.5281/zenodo.23295738 |
| (every witness) | WitnessLint `2.3-violation-witnesses-v2` and `2.3-correctness-witnesses-v2` | both | 10.5281/zenodo.23270765 |

`download-validators.py` installs the archive that fm-tools lists for a version at the time. It can be newer than the
one in the table and give other answers. With `--fm-tools-dir` the script reads the entries of a checkout of fm-tools
instead, which can be an older one.

ConcurrentWitness2Test compiles the program with `gcc -fsanitize=thread` and executes it. It is used for no-data-race
only, because it ends in `ERROR (ineffective witness)` on witnesses of no-overflow and valid-memsafety.

## The checks

| # | What must hold | What a failure points to |
| --- | --- | --- |
| 1 | No run gives a wrong verdict. | A wrong verdict of CoOpeRace or of a component. |
| 2 | Each component alone gives the expected verdict on the tasks it owns, and the task's validator confirms its witness. | The component or the validator behaves differently than when the task was chosen. CoOpeRace is not involved. The task needs another validator or has to be replaced. |
| 3 | With `only-<component>`, the component gives the verdict that it gives alone. | CoOpeRace runs the component in another way, for example with other options, or misreads its output. |
| 4 | The witness that CoOpeRace delivers with an expected verdict comes from the component that answered, is accepted by WitnessLint and is confirmed by the task's validator. | The witness is missing or invalid, or belongs to another component. |
| 5 | `bracket` and `goblint-1s` give the expected verdict on every task that they run. | The run gives no verdict, for example because it reached a limit, or a wrong one. |
| 6 | CoOpeRace's output has the form that programs rely on, and the delivered files are those that the witness table asks for. | The output changed, or CoOpeRace ended with an error of its own. |
| 7 | CoOpeRace applies the limits of the conf: the CPU time and memory of each component and the wall time of each phase. | A limit was not applied, or with another value. |
| 8 | On a hand-over task, the first phase ends without an answer, at least one of its components at a limit, and a component of the next phase gives the verdict. | A limit did not end its component, or the next phase did not start. If a component of the first phase answers or gives up early, the task has to be replaced. |
| 9 | The verdict is the one that the components' answers decide. No component that could still have changed it was stopped, and none ran twice. | An error in how CoOpeRace decides, or in when it stops a component. |

Checks 3, 4 and 6 to 9 read [the lines that CoOpeRace prints](../../docs/running.md#the-output) from the log of the run.
If you change these lines in `src/cooperace/`, change the patterns in `run.py` and in `scripts/component-smoke.py` too.
In detail:

- **Check 3** compares the line `Tool name: X Result: V` that CoOpeRace prints for the component with the verdict of the
  `alone-` run, on every task on which the component alone gives a verdict. CoOpeRace itself can still end in `unknown`
  if the component wrote no witness that passes. Check 4 reports that.
- **Check 4** applies to every expected verdict for which a witness counts. A missing witness is a failure only if the
  witness table requires one. With `only-<component>`, the check also fails if the component gives the expected verdict
  and CoOpeRace does not print it.
- **Check 6** requires that
  - the last line is the verdict line, unless BenchExec ended the run,
  - `CoOpeRace result from: X` stands directly before the verdict line of a `true` or `false`, and nowhere else,
  - the block of every component is closed and followed by its `Status` line,
  - no line begins with `CoOpeRace: error:`,
  - `witness.yml` is there if the witness table requires a witness, and its entries and format version are those that
    the table accepts for the property and the verdict,
  - with a `false`, every delivered file has the format that its name says, and no two files have the same format.
- **Check 7** compares the limits that CoOpeRace prints with the conf. `Memory limit of X: N bytes` and
  `CPU-time limit of X: N s` have to be there for every component that has the limit and started. A percentage is taken
  of the memory limit that BenchExec records for the run, with a tolerance of 1%. A component that belongs to a single
  phase has to end at most 5 s after the wall-time limit of the phase.
- **Check 8** runs on the [hand-over tasks](#the-tasks). The hand-over is to the phase in which the answering component
  starts. No component of an earlier phase may give an answer that the conf accepts. At least one that belongs only to
  earlier phases has to end at a limit: with the status `TIMEOUT` after at least 90% of its CPU-time limit, or by the
  wall-time limit of its phase.
- **Check 9** applies the rules of [the bracket mode](../../conf/bracket-mode.md#when-a-component-is-stopped) to the
  lines `CoOpeRace answer: ...` and compares the result with the verdict and the component that CoOpeRace printed. A
  component that the wall-time limit of its phase stopped does not count as stopped too early.

## The limits of a run

| Run | Cores | Memory | CPU time | Wall time |
| --- | --- | --- | --- | --- |
| Verification | 2 | 1 GB | 90 s, hard limit 112 s | 120 s |
| Validator or WitnessLint | 2 | 1 GB | 90 s, hard limit 120 s | 120 s |

These limits are far below the 4 cores, 15 GB and 900 s that SV-COMP gives a verifier, so that the suite is fast and
many runs fit beside each other. The longest runs are those of `bracket` on tasks on which a component of the first
phase uses up its 30 s of CPU time. The report gives the largest memory use of each run definition.

`--memlimit` changes the memory of both kinds of run. `--cores`, `--timelimit` and `--walltimelimit` change the
verification runs only.

## The tasks

[`manifest.json`](manifest.json) lists the tasks and says for each why it is in the suite. The table gives the number of
tasks for each owner, property and expected verdict:

| Owner | no-data-race | unreach-call | no-overflow | valid-memsafety |
| --- | --- | --- | --- | --- |
| Goblint | 3 `true` | 1 `true` | 1 `true` | 1 `true` |
| Dartagnan | 3 `true`, 3 `false` | 2 `false` | | |
| sv-sanitizers | 1 `false` | | | 1 `false` |
| Deagle | | | 1 `false` | 1 `true`, 1 `false` |
| ULTIMATE GemCutter | | 1 `true` | 2 `true` | |
| ULTIMATE Automizer | 3 `true`, 3 `false` | | | |
| iekke | | | 1 `true` | |

Three tasks have two owners, and the task of `goblint-1s` has none.

Four tasks are *hand-over tasks*: the first phase of the conf ends without an answer, with a component at its CPU-time
limit, and a component of the next phase has to answer.

| Property | Task | Phase 1 | Phase 2 |
| --- | --- | --- | --- |
| no-data-race, with `goblint-1s` | `goblint-regression/04-mutex_19-call_by_ptr_rc` | Goblint reaches its 1 s | Dartagnan answers `false` |
| unreach-call | `goblint-regression/13-privatized_66-mine-W-init_true` | sv-sanitizers reaches its 30 s, Goblint ends in `unknown` | ULTIMATE GemCutter answers `true` |
| no-overflow | `goblint-regression/04-mutex_05-lockfuns` | Goblint reaches its 30 s | ULTIMATE GemCutter answers `true` |
| valid-memsafety | `pthread/bigshot_s` | sv-sanitizers reaches its 30 s, Goblint ends in `unknown` | Deagle answers `true`, which is delivered after ULTIMATE GemCutter has ended without a `false` (a [veto window](../../conf/bracket-mode.md#optional-a-veto-window)) |

### The fields of `manifest.json`

| Field | Meaning |
| --- | --- |
| `name` | the path of the task below `c/`, without the extension |
| `property` | the property; no-data-race if the field is missing |
| `owners` | the components that are expected to answer the task alone, by their directories in `tools/` |
| `validator` | the validator that has to confirm the witness, or `null` |
| `hand_over` | `true` for a hand-over task |
| `configurations` | the suite's own confs that run the task; no other run definition then runs it |
| `purpose` | why the task is in the suite, and what the components do on it |
| `origin`, `license` | the task in sv-benchmarks, and its license |
| `sv_comp_2026`, `sv_comp_2026_source` | what the components answered in SV-COMP 2026, with their CPU time, and where these results come from |

The expected verdict and the data model are in the task's `.yml`.

### Where the tasks come from

All but two are copies from [sv-benchmarks](https://gitlab.com/sosy-lab/benchmarking/sv-benchmarks) at the tag
`svcomp26`, with the `.yml` reduced to the property of the task. The license texts are in `LICENSES/` at the root of the
repository, and [`REUSE.toml`](../../REUSE.toml) gives the license of each file that has no header. So that the suite is
fast, the tasks are ones that their owners answered quickly in SV-COMP 2026: within 25 s of CPU time, or within 42 s for
ULTIMATE Automizer and iekke.

`lp64/race-only-on-lp64` and `lp64/race-only-on-ilp32` are written for this suite, to test that a component gets the
data model of the task. The first program has a data race only if `long` has 8 bytes, the second only if it has 4. Both
are LP64 tasks, so `false` and `true` are expected, and a component that assumes ILP32 answers the opposite.

The source of each is the `.c` beside the `.i`. The `.i` is the output of `cpp -P` on x86-64 (GCC 15.2, glibc 2.43 of
Ubuntu 26.04), for example `cpp -P race-only-on-lp64.c > race-only-on-lp64.i`. The option leaves out the line markers.
With them, Dartagnan ends in `ERROR`: they name the `.c`, and its witness has to name positions in the `.i`.

## The output directory

`tests/integration/out/`, which Git ignores, holds

- `table.txt`: the table and the checks as printed,
- `results.json`: every run with its status, CPU time, memory, witness and validation, and the result of every check,
- `meta.json`: the machine, the versions, the limits, and the run definitions with their confs and tasks,
- `verify/`, `validate/` and `lint/`: BenchExec's results, logs and result files for the verification runs, the
  validators and WitnessLint,
- `witnesses/<run definition>/<task>.yml/witness.yml`: the witnesses that were checked,
- `defs/`: the BenchExec definitions that `run.py` generates.

The output of a run of CoOpeRace is in `verify/`, in the file `<run definition>.<task>.yml.log` of a `.logfiles`
directory. BenchExec 3.35 lists every `false` of CoOpeRace as `ERROR` in its own results, because its tool-info module
does not know the form `false(<property>)`. The suite reads the verdict from the log instead.

Two commands use an existing output directory and run no verifier:

- `run.py validate --out DIR` runs the validators and WitnessLint again, and then the checks.
- `run.py check --out DIR` runs only the checks, for example after a change to one of them.

Both take the runs and the tasks from `DIR/meta.json` and not from the options.

BenchExec writes the environment variables of its process into every result file. `run.py` starts it without the
variables whose name contains `TOKEN`, `SECRET`, `PASSWORD` or `KEY`. All others are recorded, so look through the
results before you share them.

## Known limits

- **Two tasks can fail without a defect of CoOpeRace.** On `goblint-regression/09-regions_01-list_rc`, ULTIMATE
  Automizer's validator can reach its time limit on Dartagnan's witness (checks 2 and 4). On `pthread/bigshot_s`,
  sv-sanitizers uses up its 30 s of CPU time and ULTIMATE GemCutter its 60 s, so `bracket` reaches the suite's limit of
  90 s before it delivers Deagle's `true` (checks 5 and 8). `--timelimit 120` leaves time for the answer.
- **The result can differ from run to run.** The components compute their witnesses anew, and ConcurrentWitness2Test
  executes the program. A validator that confirms a witness in one run can reach its time limit in another.
- **The first-verdict mode is not tested by default.** All confs of the suite are in the bracket mode, while CoOpeRace's
  default conf is in the [first-verdict mode](../../conf/README.md#the-first-verdict-mode).
  `--config conf/svcomp27.json` tests it.
- **`bracket` can hide a defect in the integration of one component**, because on many tasks several of its components
  give the expected verdict. The `only-` runs show such a defect.
- **IKOS-ConC, Theta and SAF have no `alone-` and `only-` runs.** They run only as part of a conf: IKOS-ConC in
  `bracket.json`, and all three in `conf/svcomp27.json`.
- **`bracket` has no hand-over task for no-data-race.** On the tasks of the suite, Goblint and IKOS-ConC end before they
  reach their limits.
- **`libvsync/clhlock` has no validator.** On the witness of sv-sanitizers, ULTIMATE Automizer's validator runs out of
  memory even with 7 GB, and Theta's reaches its time limit.
- **iekke does not decide `pthread/queue`**, the only task it owns. Check 2 therefore fails with `--components all` and
  with `--config conf/svcomp27.json`, and with the latter check 5 too.
- **WitnessLint rejects ULTIMATE Automizer's witnesses of no-data-race**, because they end with a single `target`
  waypoint. Check 4 therefore fails with `--components all`.
