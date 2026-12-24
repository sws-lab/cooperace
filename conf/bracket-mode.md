# The bracket mode

In the bracket mode, the verdicts of the components are ranked by trust, and a verdict waits as long as another
component could still change what CoOpeRace prints. The mode suits strategies in which several components run at the
same time. The default conf does not use it; the confs of the [integration suite](../tests/integration/README.md) do.

A strategy without `"firstVerdict": true` is in this mode. [`README.md`](README.md) describes the keys and limits that
it shares with the first-verdict mode. As an example, this is the strategy for no-data-race in the suite's
[`bracket.json`](../tests/integration/conf/bracket.json):

```json
{
    "properties": {
        "no-data-race": {
            "phases":        [{"tools": ["Goblint", "IKOS-ConC"], "wallTimeLimit": 120}, ["Dartagnan"]],
            "cpuTimeLimits": {"Goblint": 30, "IKOS-ConC": 60},
            "memoryLimits":  {"Goblint": "35%", "IKOS-ConC": "30%", "Dartagnan": "80%"},
            "runCpuTimeBudget": 870,
            "answers":       [["Goblint:true", "IKOS-ConC:true"], ["IKOS-ConC:false"], ["Dartagnan"]],
            "witnesses":     ["IKOS-ConC", "Dartagnan"],
            "ignoreIfCalls": {"Dartagnan": ["pthread_barrier_init", "pthread_barrier_wait", "pthread_barrier_destroy"],
                              "Dartagnan:true": ["pthread_mutexattr_settype"]}
        }
    }
}
```

Goblint and IKOS-ConC run at the same time. Dartagnan runs after them if its answer can still matter, until the run's
budget is used up. A `true` of Goblint or IKOS-ConC is trusted most, then a `false` of IKOS-ConC, and least the verdicts
of Dartagnan. The witness of a `false` is taken from IKOS-ConC, or else from Dartagnan.

## `answers`: whose verdict wins

`answers` is a list of **brackets**, the most trusted first. A bracket is a list of entries `"Name:true"`,
`"Name:false"` or `"Name"`, in no particular order. The two verdicts of a component can be in different brackets. A
verdict without an entry is logged and ignored.

- **The highest bracket with a verdict decides.** Verdicts of lower brackets that disagree are only logged.
- **Within a bracket one verdict is enough**, and `true` beside `false` is a contradiction. In other words, a bracket
  has the meet of its verdicts, with `unknown` at the top and the contradiction at the bottom. A component that has not
  answered, gave up or reached a limit counts as `unknown`. In valid-memsafety, `false(valid-deref)` and
  `false(valid-free)` agree.
- **A contradiction is an error**, unless a higher bracket overrules it. Once no component with an entry in a higher
  bracket is running or still to start, the run ends with a line that names the disagreeing entries:
  `CoOpeRace verdict: ERROR (contradiction: Goblint true, Dartagnan false)`.
- **A verdict counts even if the component wrote no witness that passes.** The component then cannot supply the witness
  that is delivered.
- **A verdict also counts if a limit of its own ended the component after it had printed the verdict**, unlike in the
  first-verdict mode. It does not count if CoOpeRace stopped the component, for example at the end of a phase.

## `witnesses`: whose witness is delivered

Where the [witness table](README.md#the-witness-table-confwitnessesjson) has a format for the verdict, CoOpeRace takes
the witness of the first component that gave this verdict and wrote a witness that passes the
[internal check](README.md#what-a-witness-must-look-like). It asks

1. the components in `witnesses`, in that order, if they have an entry for the verdict in any bracket;
2. then the other components with an entry for the verdict in the deciding bracket, by name.

If there is no such witness, the verdict is delivered without one. Where a witness is required, the result is `unknown`
instead, after a line that names the verdict. `witnesses` can be empty: then only the deciding bracket is asked.

In valid-memsafety a `false` names the violated sub-property. It is the one named by the component whose witness is
delivered or, without a witness, by the first component in the same order that gave the verdict.

## When a component is stopped

CoOpeRace stops a component, or does not start it when its phase comes, once no answer it could give would change what
CoOpeRace prints: the verdict or the contradiction, the witness, and the sub-property. The result is therefore the one
that running every component to its end would give, except that a contradiction names only the entries that answered
before the run ended.

Until a bracket decides, every component runs as `phases` says. After that, let *b* be the deciding bracket and *v* its
verdict. The candidates for the result are *v* in *b*, and every entry in a bracket above *b* of a component that is
running or still to start. A component keeps running, or is started when its phase comes, if one of these rules holds
for one of the candidates, a verdict *u* in a bracket *c*:

1. **It could overrule *u***: it has an entry in a bracket above *c*.
2. **It could contradict *u***: it has an entry for the other verdict in *c* and has not answered.
3. **It could supply the witness of *u***, where the witness table has a format for *u*, required or not: it has an
   entry for *u* and would be asked before the component whose witness would be delivered now, or would be asked at all
   if there is none. For a candidate other than *v* in *b* there is none.

Every other component is stopped, and the run ends when no component is running or still to start.

For example, in the strategy above, let IKOS-ConC answer `false` while Goblint still runs. Goblint keeps running,
because its `true` is in a higher bracket (rule 1). Dartagnan, in the next phase and in a lower bracket, is started only
if IKOS-ConC wrote no witness that passes, to supply one (rule 3).

To keep a component from running on for a witness only, leave it out of `witnesses`; the components of the deciding
bracket are asked in any case.

The run's CPU-time budget is the exception. When it is reached, CoOpeRace stops every component and prints the result of
the answers it has, as if the others had given up. Without a budget, a run can reach SV-COMP's limit of 900 s and score
nothing although a bracket has decided: for example, if Deagle answers `false` in no-overflow and ULTIMATE GemCutter,
which could contradict it, runs on.

## Optional: a veto window

`vetoWindows` maps an entry of `answers` to the components that can veto it. In valid-memsafety of `bracket.json`, for
example, it is `{"Deagle:true": ["ULTIMATE GemCutter"]}`. Each of these components needs an entry for the other verdict
in a higher bracket, so by the rules above the named verdict waits for it and gives way to its veto. Each also needs a
CPU-time limit, which bounds the wait. CoOpeRace refuses a window without them.

The key adds one rule, for the run's budget: if the budget stops a vetoing component while it runs, the verdict that
waits for it is not delivered. A decision that rests only on such verdicts becomes `unknown`, with a line that says so.
A vetoing component that ends in any other way without a veto does not hold the verdict: by itself, at one of its
limits, at the wall-time limit of its phase, after a hang, or because CoOpeRace no longer needed it. Neither does one
that the budget kept from starting. CoOpeRace concludes nothing from the silence of a vetoing component; the verdict it
delivers is the one that the named component gave.

If `ignoreIfCalls` drops the named entry, its window is dropped. A vetoing component whose entry for the other verdict
is dropped leaves the window.
