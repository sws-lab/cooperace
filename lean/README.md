# Lean engine

The Lean 4 development behind CoOpeRace's schedule optimizer, as a Lake project of
its own.

| library | what it is |
|---|---|
| `FirstVerdict` | the first-verdict schedule model the Python optimizer evaluates, the facts its exact search relies on, and `fvopt`, an optimizer written in Lean with a proof that its branch and bound is correct |

The root file `FirstVerdict.lean` states its results in words, with the names of the
theorems. `../optimizer/PROOFS.md` lists the theorems and what in the Python code each one
justifies; `../optimizer/FORMAT.md` is the input format of `fvopt`.

## FirstVerdict

- **Model** (`Model.lean`). A schedule is a list of steps (tool, cap, accepted
  verdicts). On each task the steps run in order until one gives an accepted
  verdict within its cap and the budget; that verdict's score counts. `value` sums
  over the tasks; `rvalue` is the minimum of `value` over a list of timing models,
  the objective of the optimizer. `pyValue_eq`: a line-by-line transcription of the
  Python evaluator gives the same points.
- **Facts the Python search uses** (`Order.lean`, `Weaken.lean`, `Examples.lean`):
  admissible node bounds, the transposition-table cut, task compaction, cap
  dominance, restriction to fewer tools, the cap theorem (the optimum over the
  candidate caps is within the burn bound `W` of the optimum over all caps), and
  counterexamples to the variants that do not hold.
- **The executable optimizer** (`Exec/`, Lean core and `Std` only) and its proofs
  (`ExecProof/`, with mathlib).

The main theorem is `FirstVerdict.Exec.solveBB_correct` (`ExecProof/Search.lean`):

```lean
theorem solveBB_correct {u : ℕ} (hu : 0 < u) {n : ℕ} (hM : I.nM = n + 1)
    (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ) (useTT : Bool) (stop : ℕ → Bool) :
    let r := solveBB I seeds L maxNodes useTT stop
    let Ms := fun m : Fin (n + 1) => modelQ I u m
    rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (r.sched.map (stepQ u)) = r.v ∧
      Valid I.usable (optsQ I) (r.sched.map (stepQ u)) ∧
      (∀ s ∈ r.sched.map (stepQ u), s.cap ∈ capsQ I u s.tool) ∧
      (∀ σ, Valid I.usable (optsQ I) σ → (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ max (max (r.v : ℚ) (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ, Valid I.usable (optsQ I) σ → (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ max (r.v : ℚ) (L.getD r.v))
```

In words: for an instance `I` with at least one timing model and `u > 0` time
units per second, the schedule that `solveBB` returns uses each usable tool at most
once, with one of its options and one of its candidate caps, and its value `rvalue`
in the rational model is the returned value `r.v`. No schedule of that kind is
better than `r.v`, the early-stop level `L` and the open bound `r.openB`; if the
search reports `complete`, none is better than `r.v` and `L`, so without `L` the
result is the optimum. This holds for every seed list, node limit and `stop`
function, so the time limit does not affect it. The scope is the schedules over the
instance's candidate caps; caps outside them are covered by the cap theorem, not
by this one.

Companions: `refOpt_correct` (the exhaustive reference optimizer returns the
optimum), `solveNW_correct` (the never-wrong objective), `solveNear_correct` (the
search limited to `K` changes from a reference schedule).

**Not proved.** The reading of the JSON instance and the computation of the
candidate caps (`Exec/Json.lean`, `parseInst` in `Exec/Main.lean`), the command
line, input and output, and the clock: `nowMs` is an `opaque` constant
`@[implemented_by]` the `unsafe` function `nowMsImpl`, which reads the monotonic
clock inside the search. The theorems hold for every `stop` function, so the
clock's logical definition does not matter. The Python export of an instance is
outside this project. The optimizer's default engines are the Python ones
(`../optimizer/core.py` and `fastcore.py`; the derivation of the submitted conf uses
`fastcore`): they rest on the facts above and on tests, while the proof of the
search covers only `fvopt`.

## Axioms

There is no `sorry` and no `axiom` declaration. `#print axioms` (in the root file
and at the end of `ExecProof/Search.lean`, `ExecProof/Near.lean` and
`ExecProof/NoWrong.lean`, printed by `lake build`) gives `propext`,
`Classical.choice` and `Quot.sound` for `solveBB_correct`, `refOpt_correct`,
`solveNW_correct` and `solveNear_correct`;
four lemmas use only `propext` and `Quot.sound`. Concrete instances are checked with
`decide +kernel`, without `native_decide`.

## Build

Lean and mathlib are pinned to v4.35.0 (`lean-toolchain`, `lake-manifest.json`).
With [elan](https://github.com/leanprover/elan) installed:

```sh
cd lean
lake exe cache get   # mathlib's prebuilt files, instead of compiling mathlib
lake build           # the library and the executable fvopt
```

`lake build fvopt` builds only the executable (it does not need mathlib), at
`.lake/build/bin/fvopt`.

## fvopt

```
fvopt eval INSTANCE.json SCHED.json
fvopt solve INSTANCE.json [--ref] [--no-tt] [--nowrong] [--max-nodes N] [--time-limit-ms T] [--target U]
            [--tt-max K] [--seed SCHED.json]... [--near REF.json --max-changes K]
fvopt serve INSTANCE.json
```

`eval` prints a schedule's value per timing model, the objective and whether the
schedule is valid for the instance. `solve` runs `solveBB` (with `--ref` the
reference optimizer, with `--near` the change-limited search) and prints one JSON
object with `value`, `sched`, `complete`, `bound`, `nodes` and timings. `serve`
reads the instance once and answers one JSON request per input line (`tools`,
`seeds`, `target`, `timeMs`, `maxNodes`, `tt`, `nowrong`) with one line as `solve`
prints it.

An instance is a JSON object with `unitsPerSecond`, `budget` and `minCap` (seconds),
`tools`, `nTasks`, and per timing model, tool and task the `verdict` codes
(0 none, 1 true, 2 false) and `time` in units (`-1`: no answer time), per tool and
task the `score`, per tool its `options` (lists of accepted verdict codes; empty: the
tool is not used), and optionally `extraCaps` (caps to add, in units), `ok` (whether
a row is right, for `--nowrong`) and `capGrid` (candidate caps rounded up to a
multiple of that many seconds). The candidate caps of a usable tool are the budget
and, for each accepted-capable answer time `e` within the budget and each extra cap,
`max(minCap, ⌈e⌉)` seconds, or the budget when that is at least the budget minus 1. A schedule is `[[tool index, [accepted verdict codes], cap in units], ...]`.
