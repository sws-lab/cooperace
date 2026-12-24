# Lean proofs and the optimizer `fvopt`

With its default configuration, CoOpeRace runs its components, existing verifiers, one after another and delivers the
first verdict that it accepts (its [first-verdict mode](../conf/README.md#the-first-verdict-mode)). The order of the
components and a limit on the CPU time of each, its *cap*, form a *schedule*. The [optimizer](../optimizer/README.md)
searches for the schedule with the highest score on a table of the components' earlier results. This directory is a
Lean 4 project with

- a model of how a schedule runs and what it scores,
- proofs of the facts about this model on which the optimizer's Python search relies, and
- `fvopt`, a second optimizer, written in Lean, with a proof that its search is correct.

[`../optimizer/PROOFS.md`](../optimizer/PROOFS.md) lists the theorems and says which Python code each one justifies.

## The model

`FirstVerdict/Model.lean` formalizes the [model of the optimizer](../optimizer/README.md#the-model). A tool in the Lean
code is a component of CoOpeRace.

- A *step* is a tool, its cap, and the set of verdicts (true, false) that are accepted from it. A *schedule* is a list
  of steps.
- A [*time model*](../optimizer/README.md#time-models) gives for every tool and task the tool's verdict (true, false or
  none), the time it takes, and the score that the verdict earns, which is negative for a wrong one.
- On a task, the steps run in order within a budget of CPU time. The first step whose verdict is accepted and comes
  within its cap and the rest of the budget decides the task, and its score counts. Any other step uses up its time, or
  its cap if that is less. A task that no step decides scores 0.

`value` is the sum of the scores over the tasks. `rvalue`, which the optimizer maximizes, is the minimum of `value` over
several time models.

`pyValue_eq` proves that a line-by-line transcription of the Python evaluator computes `value`. The transcription leaves
out the time model `--robust final`, which has costs at the start and overruns at the caps.

## What is proved about the model

The Python search builds schedules step by step and leaves many of them out. The theorems in `Order.lean`,
`Weaken.lean` and `Examples.lean` are the facts on which this relies:

- No completion of a partial schedule is worth more than its bound, the value so far plus, for each task still running,
  the best score that a remaining tool can still earn (`bound_admissible_robust`).
- What a completion adds does not depend on the order of the steps before it. The search can therefore skip a partial
  schedule if its *transposition table* has the same steps in another order, worth at least as much in every time model
  (`tt_cut`).
- Under certain conditions, tasks (`score_eq_zero_of_irrelevant`), higher caps (`cap_dominance`) and tools
  (`valid_restrict_iff`) can be left out.
- As caps of a tool, it is enough to try the times of its answers, rounded up to whole seconds and to the minimum cap,
  and the full budget. Other caps can raise the optimum by at most `W`, the worst penalty that an accepted answer can
  bring, summed over the tasks (`cap_theorem`, `candCap_cover`). The step from these two theorems to this statement is
  an argument in words.
- Counterexamples show that such conditions are needed. For example, the statement about caps is false without `W`
  (`cap_counterexample_all`).

The comment in [`FirstVerdict.lean`](FirstVerdict.lean) states all results in words, with their hypotheses.

## The optimizer `fvopt`

`fvopt` computes the schedule for one property; the optimizer runs it when called with `--engine lean`. Its input, an
*instance*, contains one or more time models and, for each tool, its *options*, the sets of verdicts that may be
accepted from it. It computes the *candidate caps* of each tool from the answer times. Then it searches the schedules
over these options and caps for one with the highest `rvalue`, by branch and bound as the Python engines do.

The program is in `FirstVerdict/Exec/` and imports only Lean's core library and `Std`. The proofs about it are in
`FirstVerdict/ExecProof/` and use mathlib.

### The main theorem

`FirstVerdict.Exec.solveBB_correct` in `FirstVerdict/ExecProof/Search.lean` is about the search `solveBB` on any
instance `I`:

```lean
theorem solveBB_correct {u : ℕ} (hu : 0 < u) {n : ℕ} (hM : I.nM = n + 1)
    (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ) (useTT : Bool) (stop : ℕ → Bool) :
    let r := solveBB I seeds L maxNodes useTT stop
    let Ms := fun m : Fin (n + 1) => modelQ I u m
    rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (r.sched.map (stepQ u)) = r.v ∧
      Valid I.usable (optsQ I) (r.sched.map (stepQ u)) ∧
      (∀ s ∈ r.sched.map (stepQ u), s.cap ∈ capsQ I u s.tool) ∧
      (∀ σ : List (Step ℕ), Valid I.usable (optsQ I) σ → (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ max (max (r.v : ℚ) (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ : List (Step ℕ), Valid I.usable (optsQ I) σ →
        (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ max (r.v : ℚ) (L.getD r.v))
```

`I.B` is the budget, `I.nM` the number of time models and `I.nK` the number of tasks. The program computes with
integers, `u` time units per second, and `EStep` is a step whose cap is in these units. `modelQ`, `stepQ`, `optsQ` and
`capsQ` translate time models, steps, options and candidate caps to the model above, with times in seconds as rational
numbers. `Valid` says that a schedule uses only tools with an option (`I.usable`), each at most once, with one of its
options and a cap that is not negative.

In words, for an instance with at least one time model and any `u > 0`:

1. The returned schedule `r.sched` is valid, its caps are candidate caps, and its value is the returned value `r.v`.
2. Every valid schedule over the candidate caps has a value of at most the maximum of `r.v`, `L` and `r.openB`, even if
   the search was cut short.
3. If the search was complete (`r.complete`), every such schedule has a value of at most the maximum of `r.v` and `L`.

`L` is an optional early-stop level: the search cuts every subtree whose bound does not exceed it. Without it,
`L.getD r.v` is `r.v`, so a complete search returns an optimal schedule. `r.openB` is the largest bound of a subtree
that the search left unexplored because of the node limit `maxNodes` or the function `stop`; `r.complete` is then false.

The theorem holds for every list `seeds` of schedules to start from, every node limit, with and without the
transposition table (`useTT`), and for every function `stop`, which the search asks at each node whether to stop. A time
limit can therefore make the result incomplete, but not wrong.

Three more theorems make the corresponding statements about the other modes of the program: `refOpt_correct` about the
enumeration of all schedules (`--ref`), `solveNW_correct` about the search for the best schedule that decides no task
wrongly in any time model (`--nowrong`), and `solveNear_correct` about the search for the best schedule within `K`
changes of a reference schedule (`--near`).

### What is not proved

- **Input and output**: reading the instance (`Exec/Json.lean`, `parseInst` in `Exec/Main.lean`), the command line, and
  printing the result. `parseInst` also computes the candidate caps, which the theorems take as given.
- **The clock**: for the time limit, `stop` reads it through `nowMs`, an `opaque` constant that is `implemented_by` the
  `unsafe` function `nowMsImpl`. Since the theorems hold for every `stop`, they do not depend on what the clock returns.
- **The compiler**: running the program relies on Lean's compiler and runtime.
- **The Python code**: the export of an instance ([`leanengine.py`](../optimizer/leanengine.py)) and the Python engines.
  The optimizer uses the Python engines by default, and the configuration submitted to SV-COMP 2027 was computed with
  one of them, `fastcore.py`. [PROOFS.md](../optimizer/PROOFS.md#which-theorem-justifies-which-code) describes what
  supports them.

The theorems take the table of results as given. They do not say that its verdicts are right, or that a component takes
the same time in another run.

## Axioms

The sources contain no `sorry`, no `axiom` declaration and no `native_decide`; the counterexamples are evaluated by the
kernel (`decide +kernel`). `lake build` prints the axioms on which the main results depend, with the `#print axioms`
commands at the end of `FirstVerdict.lean` and of `Search.lean`, `NoWrong.lean` and `Near.lean` in
`FirstVerdict/ExecProof/`. They are `propext`, `Classical.choice` and `Quot.sound`, the standard axioms of Lean.

## Build

Lean and mathlib are pinned to v4.35.0 (`lean-toolchain`, `lake-manifest.json`). With
[elan](https://github.com/leanprover/elan) installed:

```sh
cd lean
lake exe cache get   # mathlib's prebuilt files, instead of compiling mathlib
lake build           # the proofs and the program fvopt
```

`lake build fvopt` builds only the program, `.lake/build/bin/fvopt`. It imports nothing from mathlib and does not need
the cache.

## Running `fvopt`

[`../optimizer/FORMAT.md`](../optimizer/FORMAT.md) describes the commands `fvopt eval`, `solve` and `serve` and their
JSON format. In the terms of the main theorem, the options `--seed`, `--target`, `--max-nodes` and `--time-limit-ms` of
`solve` set `seeds`, `L`, `maxNodes` and `stop`, and `--no-tt` sets `useTT` to false.
