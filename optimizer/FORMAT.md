# The input and output of `fvopt`

`fvopt` is the optimizer written in Lean ([`../lean/README.md`](../lean/README.md)). It reads and writes JSON. With
`--engine lean`, the [optimizer](README.md) calls it through `leanengine.py`, which writes the instance and reads the
result. This document is for those who call `fvopt` themselves.

An *instance* is the optimization problem for one property: the components, called tools here, with their results on
every task and the verdicts that may be accepted from them. The [model](README.md#the-model) says how a schedule is
scored.

- Times and caps are whole numbers of a time unit; a second has `unitsPerSecond` of them. `leanengine.py` uses 10⁸ (a
  unit of 10 ns), as `core.py` does.
- A verdict is a code: 0 for no verdict, 1 for true, 2 for false.
- All numbers are integers. A fraction or an exponent is an error.

## Instance

An object with these fields:

| Field | Type | Meaning |
|---|---|---|
| `format` | string | `"fvopt-1"`; not checked |
| `unitsPerSecond` | integer | time units per second |
| `budget` | integer, seconds | the CPU time for one task |
| `minCap` | integer, seconds | the least cap |
| `tools` | list of names | the tools; the index of a tool below is its position here |
| `nTasks` | integer | the number of tasks |
| `verdict` | `[model][tool][task]`, code | the verdict of the tool on the task |
| `time` | `[model][tool][task]`, units | the time of the tool on the task; if negative, the tool gives no answer and runs to its cap |
| `score` | `[tool][task]` | the score of the tool's verdict |
| `options` | `[tool]`, list of lists of codes | the sets of verdicts that may be accepted from the tool; a tool without an option is not used |
| `extraCaps` | `[tool]`, list of units; optional | more caps to consider |
| `capGrid` | integer, seconds; optional, default 1 | the candidate caps are multiples of it |
| `ok` | `[tool][task]`, Boolean; optional, default true | whether the tool's verdict is right; used for `--nowrong` only |

`verdict` and `time` have one entry per time model. The objective of a schedule is the lowest of its scores under the
models. Other fields are ignored, and an optional field of the wrong type counts as missing.

**Candidate caps.** `fvopt` computes the caps that it considers for a tool from the times within the budget at which the
tool gives a verdict that one of its options accepts, in any model. Each of these times and each extra cap is rounded up
to whole seconds, raised to `minCap` if it is lower, and rounded up to a multiple of `capGrid`. A result of at least
`budget` − 1 seconds becomes the budget. The budget itself, which means no cap, is always a candidate.

`leanengine.py` does not write `capGrid`. A Python program that replaces `core._cap_of_ticks` to use another grid, as
[`gridopt.py`](../derivations/svcomp27/gridopt.py) does, has to add the field; otherwise `fvopt` considers other caps
than the Python engines.

## Schedule

`[[tool, [verdict, ...], cap], ...]`: the steps in order, each with the index of the tool, the codes of the accepted
verdicts, and the cap in units. No cap is written as the budget in units.

## Commands

**`fvopt eval INSTANCE.json SCHEDULE.json`** prints an object with the score of the schedule under each model
(`values`), the lowest of them (`objective`), and whether the schedule is valid (`valid`): every tool occurs at most
once, with one of its options and a candidate cap.

**`fvopt solve INSTANCE.json [options]`** prints the best schedule that it finds, as an object with these fields:

| Field | Meaning |
|---|---|
| `sched`, `value` | the schedule and its objective |
| `complete` | whether the search was exhaustive; false if it stopped at the node or time limit |
| `bound` | an upper bound on the objective of all allowed schedules over the candidate caps: the maximum of `value`, the target, and the bounds of what was left unexplored |
| `nodes`, `readMs`, `solveMs` | the number of nodes of the search, and the milliseconds for reading and solving |
| `nCaps` | the number of candidate caps of each tool |
| `engine` | which search ran: `bb`, `near` (with `--near`) or `ref` (with `--ref`) |
| `found` | only with `--near`: whether a schedule within the limit was found; if not, `value` is lower than the score of every schedule |

| Option | Effect |
|---|---|
| `--seed SCHEDULE.json` | a schedule to start from; can be repeated. A schedule that is not valid as in `eval` is ignored; `extraCaps` can make its caps candidates. |
| `--target U` | look only for schedules with an objective above `U`. After an exhaustive search, a `value` above `U` is the optimum; otherwise the optimum is at most `bound`. |
| `--max-nodes N`, `--time-limit-ms T` | stop after `N` nodes (default 10⁹) or `T` milliseconds and return the best schedule so far |
| `--nowrong` | allow only schedules that decide no task wrongly under any model, according to `ok` |
| `--near REF.json --max-changes K` | allow only schedules within `K` changes of the schedule in `REF.json`, counted as by `core.changes`. A tool that the instance does not have gets an index of its own there, from the number of tools on. Not with `--nowrong` or `--ref`. |
| `--tt-max K`, `--no-tt` | keep at most `K` keys in the transposition table (default 300,000), or no table; the optimum does not depend on it |
| `--ref` | enumerate all schedules, for tests on small instances; seeds, target and limits then have no effect |

**`fvopt serve INSTANCE.json`** reads the instance once and then one request per line of the standard input. A request
is an object whose fields are all optional:

| Field | Meaning |
|---|---|
| `tools` | the indices of the tools that may be used (default: all) |
| `seeds` | a list of schedules to start from |
| `target`, `maxNodes`, `timeMs`, `nowrong` | as `--target`, `--max-nodes`, `--time-limit-ms` and `--nowrong` |
| `tt` | false for `--no-tt` |

The answer to a request is one line with the object that `solve` prints, without `nCaps`. If the line is not JSON, the
object has only the field `error`.

If `fvopt` cannot read an instance, a schedule or its arguments, it prints a message to the standard error and exits
with a status other than 0.
