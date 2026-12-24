# CoOpeRace's configuration files (confs)

A conf is CoOpeRace's configuration file, in JSON. For each property, it holds a *strategy*: which components (the
verifiers that CoOpeRace runs) run, in which order and with which limits, and which of their verdicts are accepted.
`./cooperace` reads `conf/svcomp27.json` from its own directory, or the conf given with `--conf`, a path relative to the
working directory.

A strategy is in one of two modes, which differ in how the result is decided:

- In the **first-verdict mode**, the first accepted verdict is the result and ends the run. The default conf uses only
  this mode: its components run one after another, each up to a CPU-time limit of its own, its *cap*. The order and the
  caps together are the *schedule* of the property. The [optimizer](../optimizer/README.md) writes confs in this mode.
- In the **bracket mode**, the verdicts are ranked by trust, and a verdict waits for the components that could still
  overrule it. [`bracket-mode.md`](bracket-mode.md) describes this mode.

This document describes the default conf, the first-verdict mode, and the keys and limits that both modes share. It also
describes `witnesses.json`, the [witness table](#the-witness-table-confwitnessesjson), which says which verdicts need a
witness.

## The default conf: `conf/svcomp27.json`

This is the conf submitted to SV-COMP 2027. For each property, the components run one after another:

| Property | Components in the order they run, each with its CPU-time limit in seconds |
|---|---|
| no-data-race | IKOS-ConC 25, Deagle 105, Goblint 15 (`true` only), ULTIMATE GemCutter 15, Dartagnan 645, Theta 60, iekke 485 |
| unreach-call | iekke 105, Deagle 265, Theta 80, ULTIMATE GemCutter 315, Goblint 15 (`true` only), Dartagnan 210 |
| no-overflow | Theta 20, iekke 285, SAF 15, ULTIMATE GemCutter 330, Dartagnan 205, Goblint 15 (`true` only), Deagle 20 |
| valid-memsafety | Goblint 15 (`true` only), SAF 15 (`true` only), Theta 370, Deagle 30, ULTIMATE GemCutter 415, Dartagnan 105, iekke 490 |

- **Accepted verdicts.** Both verdicts of a component are accepted, except where the table says `true` only. Where
  SV-COMP requires a witness, a file with evidence for the verdict, the witness has to pass
  [WitnessLint](#witnesslint-the-check-of-the-competition), the competition's check of these files.
- **CPU time.** The run has a budget of 870 s; SV-COMP allows 900 s. The caps of a property add up to more than the
  budget. A component that ends before its cap leaves time for the later ones, and a component near the end gets only
  what is left.
- **Wall time.** A component that waits without using CPU time is ended after its cap plus 30 s, or after 1.5 times its
  cap plus 15 s if the cap is below 30 s.
- **Memory.** Each component can use up to 90% of the run's memory.
- **Library functions.** Deagle and Dartagnan mishandled some library functions in the pre-runs, the organizers' runs
  before the competition, so CoOpeRace skips them on programs that call these functions
  ([`ignoreIfCalls`](#optional-ignoring-an-answer-when-the-program-calls-a-function)). Deagle is skipped if the program
  calls a barrier function (`pthread_barrier_init`, `_wait` or `_destroy`), `pthread_once` or
  `pthread_mutexattr_settype`. Dartagnan is skipped in no-data-race and unreach-call if the program calls a barrier
  function. In no-data-race, its `true` is also ignored if the program calls `pthread_mutexattr_settype`.

The order, the caps and the accepted verdicts are computed: among the schedules with caps in multiples of 5 s, they have
the highest score that the optimizer's model predicts from the results of the pre-runs.
[`../derivations/svcomp27/`](../derivations/svcomp27/README.md) has the commands.

## The first-verdict mode

`"firstVerdict": true` puts a strategy in this mode. This example is a simplified form of the default conf, with three
components for one property:

```json
{
    "properties": {
        "no-data-race": {
            "firstVerdict":     true,
            "witnessLint":      true,
            "phases":           [{"tools": ["IKOS-ConC"], "wallTimeLimit": 52},
                                 {"tools": ["Deagle"], "wallTimeLimit": 172},
                                 ["Goblint"]],
            "answers":          [["IKOS-ConC", "Deagle", "Goblint:true"]],
            "cpuTimeLimits":    {"IKOS-ConC": 25, "Deagle": 105},
            "memoryLimits":     {"IKOS-ConC": "90%", "Deagle": "90%", "Goblint": "90%"},
            "runCpuTimeBudget": 870,
            "ignoreIfCalls":    {"Deagle": ["pthread_once"]}
        }
    }
}
```

IKOS-ConC runs first, for at most 25 s of CPU time, then Deagle for at most 105 s, then Goblint with what is left of
870 s. Both verdicts of IKOS-ConC and Deagle are accepted, and only the `true` of Goblint. Deagle is ignored if the
program calls `pthread_once`. [The format](#the-format) describes each key.

A verdict of a component is **accepted** if

1. `answers` has an *entry* for it: `"Name:true"`, `"Name:false"`, or `"Name"` for both verdicts;
2. the component ended by itself. A verdict that it printed before a limit ended it does not count, because its witness
   may be incomplete;
3. the component wrote a witness that passes [the check](#the-witness-table-confwitnessesjson), if SV-COMP requires one
   for this verdict.

The first accepted verdict ends the run. CoOpeRace stops the components that are still running, starts no other, and
delivers the verdict with the component's own witness. If no witness is required and the component wrote none that
passes the check, the verdict is delivered without one. CoOpeRace never takes the witness of another component.

Any other verdict is logged and ignored, and the run goes on: a later component can still answer. If the schedule or the
budget ends without an accepted verdict, the result is `unknown`.

The components of one [phase](#phases-when-each-component-runs) run at the same time; in the default conf, each phase
has one component. The first accepted verdict that reaches CoOpeRace decides. If several arrive together, CoOpeRace
takes them in the order in which `phases` lists the components.

## The format

A conf is a JSON object with one key, `properties`, which maps a property to its strategy. A strategy applies to its
property only and has these keys:

| Key | Value |
|---|---|
| [`phases`](#phases-when-each-component-runs) | required: which components run when |
| [`answers`](#the-first-verdict-mode) | required: the accepted verdicts, a list with one list of entries |
| [`firstVerdict`](#the-first-verdict-mode) | `true` for the first-verdict mode |
| [`witnessLint`](#witnesslint-the-check-of-the-competition) | `true` if WitnessLint checks the witnesses that SV-COMP requires |
| [`cpuTimeLimits`](#the-limits-of-a-component-and-of-the-run) | a component's CPU-time limit in seconds, its cap |
| [`memoryLimits`](#the-limits-of-a-component-and-of-the-run) | a component's memory limit, in bytes or as a percentage of the run's |
| [`runCpuTimeBudget`](#the-limits-of-a-component-and-of-the-run) | the CPU time in seconds after which CoOpeRace ends the run |
| [`ignoreIfCalls`](#optional-ignoring-an-answer-when-the-program-calls-a-function) | verdicts that are ignored if the program calls a function |

A strategy of the [bracket mode](bracket-mode.md) has neither `firstVerdict` nor `witnessLint`. Its `answers` can be
several lists, and it has two more keys, `witnesses` and `vetoWindows`.

**Components** are named as in `REGISTRY` in [`components.py`](../src/cooperace/components.py). The default conf runs
`Dartagnan`, `Deagle`, `Goblint`, `iekke`, `IKOS-ConC`, `SAF`, `Theta` and `ULTIMATE GemCutter`. A conf can also name
`CPAchecker`, `nacpa`, `RacerF`, `sv-sanitizers`, `ULTIMATE Automizer` and `ULTIMATE Taipan`, which
`scripts/download-tools.py --pool` installs.

**Properties** are named `no-data-race`, `unreach-call`, `no-overflow` and `valid-memsafety`, as in
[`../docs/running.md`](../docs/running.md#the-four-properties). A conf can leave out a property that it should not
answer. CoOpeRace then refuses a task of that property.

### `phases`: when each component runs

`phases` is a list of phases, which run one after another. A phase is a list of component names, or an object
`{"tools": [...], "wallTimeLimit": seconds}`. The components of a phase run at the same time.

- **The next phase starts** when every component of the phase has ended: it answered, gave up, reached a limit or was
  stopped.
- **`wallTimeLimit`** counts from the start of the phase. When it passes, CoOpeRace stops the components of the phase,
  and the next phase starts. It is for components that wait without using CPU time, which a CPU-time limit does not end.
- **A component in consecutive phases** keeps running from one to the next. The next phase does not wait for it, and
  only the `wallTimeLimit` of the last phase it is in stops it. A component cannot be in two phases that are not
  consecutive.

### The limits of a component and of the run

CoOpeRace runs each component in a container of [BenchExec](https://github.com/sosy-lab/benchexec), which applies the
limits of the component. CoOpeRace itself applies those of a phase and of the run.

| What is limited | By | At the limit |
|---|---|---|
| CPU time of a component | `cpuTimeLimits`, in seconds | the component is killed, status `TIMEOUT` |
| wall time of a component that has a CPU-time limit | fixed: the CPU-time limit plus 30 s | the component is killed, status `TIMEOUT` |
| memory of a component | `memoryLimits`, in bytes (`4000000000`) or as a percentage of the run's limit (`"70%"`) | the component is killed, status `OUT OF MEMORY` |
| processes and threads of a component | fixed: 1024, or 2048 for sv-sanitizers, SAF and iekke | the component cannot create another one |
| wall time of a phase | `wallTimeLimit` of the phase, in seconds | the components of the phase are stopped |
| CPU time of the run | `runCpuTimeBudget`, in seconds | every component is stopped, and the result follows from the verdicts so far |

A limit of a component counts all its processes together, from the start of the component to its end, whichever phases
it is in. When it is reached, the other components run on.

- **CPU time of a component.** BenchExec takes the limit in whole seconds; a fraction is cut off. It can end the
  component up to about a second late.
- **Wall time of a component.** Because of the fixed limit, a `wallTimeLimit` of more than the cap plus 30 s never ends
  a component. In the default conf it is 1.5 times the cap plus 15 s, rounded down, so it takes effect only for caps
  below 30 s. A component that gets less than one core can reach the fixed limit before its cap.
- **Memory.** The limit counts resident memory and the files in the temporary file system of the component's container.
  CoOpeRace reads the run's limit from its cgroup (`memory.max`, or `memory.limit_in_bytes` under cgroups v1). If there
  is none, a percentage is ignored, and a line in the output says so. Without a limit of its own, a component that
  reaches the run's limit ends the whole run.
- **Missing cgroups.** BenchExec refuses to start a component with a CPU-time or memory limit where it finds no `cpu` or
  `memory` cgroup. The status is then `ERROR (RunExecutorError: ...)`. [`../docs/running.md`](../docs/running.md) says
  what the machine needs.
- **Processes and threads.** The limit (`task_limit` in `REGISTRY`) is there because sv-sanitizers, SAF and iekke run
  the program itself, which may create threads without bound. It could use up those that the whole run may have, 5000
  under [`cooperace-run`](../docs/running.md), and CoOpeRace could no longer start a component. At the limit, `fork` and
  `pthread_create` fail with `EAGAIN`; nothing is killed. Where BenchExec cannot set the limit (no usable `pids`
  cgroup), the component runs without it, and a line in the output says so.
- **CPU time of the run.** A run that reaches SV-COMP's limit of 900 s scores nothing. The default conf's budget of
  870 s leaves 30 s to stop the components and to deliver the witness. The budget counts the CPU time of the run's
  cgroup, that is, of CoOpeRace and all components, and is not applied if that cannot be read. Without `runexec` or
  `benchexec`, the cgroup can also hold CPU time from before CoOpeRace started, which counts too.
- **Wall time of the run.** CoOpeRace has no limit for it. SV-COMP ends a run after 990 s of wall time, without a
  verdict. In the first-verdict mode no accepted verdict is lost this way, since the first one ends the run.
- **A component that plans its own time** is told the budget: iekke by the environment variable `DEAGLE_BUDGET`. It gets
  the whole budget if it is the first component of the run, and otherwise what is left when it starts, in whole seconds
  rounded up.

BenchExec can also hang while it sets up or takes down the container of a component. CoOpeRace then gives the component
up, and the run goes on as if the component had given no answer. Its status says why:

| Status | When |
|---|---|
| `ERROR (start timed out)` | the component's process has not started after 60 s |
| `ERROR (did not stop)` | the component still runs 30 s after CoOpeRace stopped it |
| `ERROR (did not return after its process ended)` | BenchExec has not returned 60 s after the process ended |

At the end of a run, CoOpeRace waits at most 45 s for components that are still being stopped.

### Optional: ignoring an answer when the program calls a function

`ignoreIfCalls` guards against known gaps of a component. It maps an entry of `answers` to a list of C functions. If the
program calls one of them, CoOpeRace drops the entry before the strategy runs and prints which. The key `"Name"` stands
for all entries of that component. A component without an entry left does not run, and a phase or bracket left empty is
dropped. If no entry is left at all, the result is `unknown`.

CoOpeRace searches the text of the program and does not parse it. The name of a function counts as a call if it is
followed by `(` and preceded by one of `;` `{` `}` `=` `(` `,` `!` `&` `|` `?` `:` `)`, with or without `return` in
between. A declaration such as `extern int pthread_once (...)` is therefore not a call. A call through a macro or a
function pointer is missed, and so is one directly after `else` or `do`.

## The witness table: `conf/witnesses.json`

For some verdicts, SV-COMP gives points only with a witness that its validators confirm; without one, a correct verdict
scores 0. This table records which verdicts these are, and which versions of the YAML witness format count:

| Property | `true` | `false` |
|---|---|---|
| no-data-race | no witness | required, 2.2 to 2.3 |
| unreach-call | required, 2.0 to 2.3 | required, 2.0 to 2.3 |
| no-overflow | required, 2.0 to 2.3 | required, 2.2 to 2.3 |
| valid-memsafety | no witness | optional, 2.2 to 2.3; for `valid-memtrack` 2.3 |

- **Required**: without a witness that passes the check, the verdict is not accepted in the first-verdict mode, and the
  result is `unknown` in the bracket mode.
- **Optional**: the verdict counts without a witness. One that passes the check is delivered. SV-COMP validates it in
  its demo mode, without an effect on the score.
- **No witness**: SV-COMP supports no witness for this verdict, and CoOpeRace delivers none.

With `"witnessLint": true`, as in the default conf, [WitnessLint](#witnesslint-the-check-of-the-competition) checks the
required witnesses. Without it, and for optional witnesses, CoOpeRace's own
[internal check](#what-a-witness-must-look-like) decides. CoOpeRace reads the table from its own directory, whatever
`--conf` says.

### What a witness must look like

A file passes the internal check ([`witnesses.py`](../src/cooperace/witnesses.py)) if it is a YAML list in which

1. the entries for the verdict are one `violation_sequence` for `false`, and one `invariant_set`, one
   `ghost_instrumentation` or one of each for `true`;
2. these entries have the same `metadata.format_version`, and the table accepts this version. With a
   `ghost_instrumentation`, it must also be at least 2.1, whatever the table says;
3. the `metadata.task.specification` of each names the property: by its formula, or by the LTL formula in it alone
   (`G ! data-race`). In valid-memsafety this is the formula of the violated sub-property, or all three formulas.

The check reads nothing else in the file and runs no validator. A GraphML witness never passes.

A file of more than 1 MiB, far larger than the components' witnesses, is checked in a process of its own, one file at a
time, so that the check does not hold up the run or use up its limits. The file does not pass if its check takes more
than 20 s or more time than the budget has left (less 5 s), or needs more than 1 GiB or a tenth of the run's memory
limit.

### WitnessLint: the check of the competition

SV-COMP runs WitnessLint on every required witness and scores a correct verdict 0 if the linter refuses it. With
`"witnessLint": true`, CoOpeRace does the same before it accepts a verdict. It runs the bundled WitnessLint 2.4
([`tools-checkers.txt`](../tools-checkers.txt)) on the file as it would deliver it, with the options of the competition:
`--expectViolationWitness` or `--expectCorrectnessWitness`, `--ignoreSelfLoops`, `--expectedWitnessVersion 2`, and
`--witness` with the file, followed by the program.

| Status of WitnessLint | Consequence |
|---|---|
| `done` | the witness counts |
| `ERROR (invalid witness syntax)`, `ERROR (witness does not exist)`, `ERROR (unexpected witness type)` or `ERROR (unexpected witness version)` | the witness does not count, so the verdict is not accepted |
| any other | the linter failed technically, and the internal check decides |

- **Versions.** WitnessLint 2.4 accepts the versions 2.0 to 2.4 of the format. The versions in the witness table
  therefore apply only where the internal check decides.
- **Limits.** A lint gets at most 30 s of CPU time and of wall time, and 2 GiB of memory. It also gets no more than the
  budget has left (less 5 s) and a fifth of the run's memory limit. Needing more is a technical failure. A lint of a
  component's witness usually takes less than a second.
- **Self-test.** Before the first lint of a run, the linter has to tell a valid from an invalid witness
  (`tests/witnesslint/`). If it cannot, the internal check decides for the whole run, so that a broken linter does not
  turn every result into `unknown`. `python3 -m src.cooperace.witnesslint` runs this test by hand, and `make svcomp`
  runs it in the competition image.

### The format of the table

```json
{
    "highestVersion": "2.3",
    "properties": {
        "no-data-race": {
            "true": null,
            "false": {"minimumVersion": "2.2", "required": true}
        },
        "unreach-call": {
            "true": {"minimumVersion": "2.0", "required": true},
            "false": {"minimumVersion": "2.0", "required": true}
        },
        "no-overflow": {
            "true": {"minimumVersion": "2.0", "required": true},
            "false": {"minimumVersion": "2.2", "required": true}
        },
        "valid-memsafety": {
            "true": null,
            "false": {"minimumVersion": "2.2", "required": false,
                      "subproperties": {"valid-memtrack": {"minimumVersion": "2.3"}}}
        }
    }
}
```

| Key | Value |
|---|---|
| `highestVersion` | the highest version that passes, for every property and verdict |
| `properties` | for each of the four properties an object with the keys `"true"` and `"false"`, whose value is `null` for no witness, or an object with the keys below |
| `minimumVersion` | the lowest version that passes |
| `required` | `true` if the witness is required, `false` if it is optional |
| `subproperties` | only for the `false` of valid-memsafety, and optional: maps `valid-free`, `valid-deref` or `valid-memtrack` to an object `{"minimumVersion": "x.y"}`, whose version replaces `minimumVersion` for a `false` that names this sub-property; `required` is the same for all three |

A version is a string `"major.minor"`, because the JSON numbers `2.10` and `2.1` are the same.

### The table and the rules of SV-COMP 2027

The table follows the rows for `Concurrency` under "Supported Witness Formats" on the
[benchmarks page of SV-COMP 2027](https://sv-comp.sosy-lab.org/2027/benchmarks.php), except that it accepts version 2.0
where the page requires at least 2.1 (`true` in unreach-call and no-overflow) or 2.2 (`false` in unreach-call). Goblint
writes version 2.0 wherever none of its invariants uses a ghost variable, and the pre-runs confirmed and scored such
witnesses. The final results apply the versions of the page: 25 correct `true` verdicts of CoOpeRace with a witness of
version 2.0 scored 0 ([`../paper/data/`](../paper/data/README.md)).

- **The strict table**, [`witness-modes/strict.json`](witness-modes/strict.json), has the versions of the page. With
  `witnessLint` it makes no difference as long as the linter works, because the linter accepts version 2.0 as well.
- **The highest version** is 2.3, because the page has version 2.4 for demo mode only.
- **`valid-memtrack`** has a minimum of its own because, according to the page, the versions below 2.3 support only
  `valid-deref` and `valid-free`.
- **The demonstration category `C.Huawei-Concurrency-Challenges`** requires no witness. CoOpeRace cannot tell whether a
  task belongs to it and applies the table to every task, so it can drop a verdict there that would have counted.

When the requirements of SV-COMP change, edit `conf/witnesses.json`. CoOpeRace, the integration suite and the optimizer
read this file; the simulator has a copy of which verdicts require a witness (`WITNESS` in
[`simulate.py`](../simulator/simulate.py)).

## What CoOpeRace refuses

Before any component starts, CoOpeRace checks the property file, the witness table, the installed components and every
strategy of the conf, not only the one for the task's property. If something is wrong, it ends with status 1 and a line
`CoOpeRace: error: ...` that says what and where. BenchExec records this as ERROR, and the task scores 0.

Besides a file that cannot be read and a value of the wrong type or out of range, it refuses

- an unknown key, an empty list of phases, components, entries or functions, and a component that is twice in a list;
- a component that is not in `REGISTRY`, that is not installed from the archive that `tools-options.json` records
  ([`../docs/components.md`](../docs/components.md#the-lock-files)), or that is in a phase but not in `answers`;
- a limit, an entry or a witness for a component that is in no phase, and two entries for one verdict of a component;
- a CPU-time limit below 1 s, and memory percentages that add up to more than 100 in one phase;
- in the first-verdict mode, a second list in `answers`, and the keys `witnesses` and `vetoWindows`; in the bracket
  mode, `"witnessLint": true`;
- a witness table that lacks a property or a verdict, or has a `minimumVersion` above `highestVersion`.

## Changing the default conf

After a change of the default conf, run `tests/unit/test_config.py` and `tests/unit/test_registry.py`. They check the
budget and the limits of each phase, that the table at the top of this document is up to date, and that `tools.txt`
names the components of the conf. [`../docs/archive.md`](../docs/archive.md#variants) says which confs the SV-COMP
archive can have and how to pack another one.
