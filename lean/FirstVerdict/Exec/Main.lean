import FirstVerdict.Exec.Basic
import FirstVerdict.Exec.Json
import FirstVerdict.Exec.Near

/-!
# `fvopt`: reader, candidate caps and command line

Format: the Python optimizer's `optimizer/FORMAT.md`.

    fvopt eval INSTANCE.json SCHED.json      values per model and the objective
    fvopt solve INSTANCE.json [--ref] [--no-tt] [--nowrong] [--max-nodes N] [--time-limit-ms T]
                [--target U] [--tt-max K] [--seed SCHED.json]... [--near REF.json --max-changes K]
    fvopt serve INSTANCE.json                one JSON request per line on stdin

With `--near`, `solve` runs `solveNear` (`Exec/Near.lean`) and prints `found` (the schedule is within
the limit; if not, none was found and `value` is `lowV`). The optimizer's theorems (`ExecProof/Search.lean`,
`ExecProof/NoWrong.lean`, `ExecProof/Near.lean`) are about `solveBB`, `solveNear` and `refOpt` on the `Inst`
built here; this file and `Json.lean` (JSON reading, the candidate caps, printing) are not verified.
-/

open FirstVerdict.Exec FirstVerdict.Exec.Js

namespace FirstVerdict.Exec.Cli

def ceilDiv (a b : Nat) : Nat := (a + b - 1) / b

/-- `candCap` in units: `max(minCap, ⌈e⌉)` seconds, or the budget from `B - 1` seconds on. With a cap grid
`g > 1` (seconds, the optional field `capGrid`), the cap is first rounded up to a multiple of `g` seconds
(as `derivations/svcomp27/gridopt.py` does for the Python engines). -/
def candN (u Bs minCap e : Nat) (g : Nat := 1) : Nat :=
  let c0 := max (minCap * u) (ceilDiv e u * u)
  let c := if g ≤ 1 then c0 else ceilDiv c0 (g * u) * (g * u)
  if (Bs - 1) * u ≤ c then Bs * u else c

def dedupSorted : List Nat → List Nat
  | x :: y :: l => if x = y then dedupSorted (y :: l) else x :: dedupSorted (y :: l)
  | l => l

def getE {α} [From α] (j : J) (k : String) : Except String α :=
  match j.get? k with
  | some v => match From.from? v with
    | some a => .ok a
    | none => .error s!"field {k}: wrong type"
  | none => .error s!"missing field {k}"

def parseInst (j : J) : Except String (Inst × Array String) := do
  let u : Nat ← getE j "unitsPerSecond"
  let Bs : Nat ← getE j "budget"
  let minCap : Nat ← getE j "minCap"
  let tools : Array String ← getE j "tools"
  let nK : Nat ← getE j "nTasks"
  let verd : Array (Array (Array Nat)) ← getE j "verdict"
  let time : Array (Array (Array Int)) ← getE j "time"
  let score : Array (Array Int) ← getE j "score"
  let options : Array (Array (Array Nat)) ← getE j "options"
  let extra : Array (Array Nat) := (field? j "extraCaps").getD #[]
  let grid : Nat := (field? j "capGrid").getD 1
  let nT := tools.size
  let nM := verd.size
  let B := Bs * u
  if nM = 0 then throw "no model"
  if time.size ≠ nM then throw "time: wrong number of models"
  let mut vA : Array Nat := Array.mkEmpty (nM * nT * nK)
  let mut tA : Array Nat := Array.mkEmpty (nM * nT * nK)
  for m in [0:nM] do
    for t in [0:nT] do
      let vr := verd[m]![t]!
      let tr := time[m]![t]!
      if vr.size ≠ nK ∨ tr.size ≠ nK then throw s!"model {m} tool {t}: wrong number of tasks"
      for k in [0:nK] do
        vA := vA.push vr[k]!
        let x := tr[k]!
        tA := tA.push (if x < 0 then B + 1 else x.toNat)
  let mut sA : Array Int := Array.mkEmpty (nT * nK)
  for t in [0:nT] do
    let sr := score[t]!
    if sr.size ≠ nK then throw s!"score tool {t}: wrong number of tasks"
    for k in [0:nK] do
      sA := sA.push sr[k]!
  let okJ : Array (Array Bool) := (field? j "ok").getD #[]
  let mut okA : Array Bool := Array.mkEmpty (nT * nK)
  for t in [0:nT] do
    for k in [0:nK] do
      okA := okA.push ((okJ.getD t #[]).getD k true)
  let opts : Array (List AccB) := (List.range nT).toArray.map fun t =>
    ((options.getD t #[]).toList.map fun o => (o.contains 1, o.contains 2)).filter
      fun a => a.1 || a.2
  let I0 : Inst := ⟨nM, nT, nK, B, vA, tA, sA, opts, #[], 300000, #[], okA, {}⟩
  let caps : Array (List Nat) := (List.range nT).toArray.map fun t => Id.run do
    if (I0.optsOf t).isEmpty then return []
    let Ut := I0.U t
    let mut cs : Array Nat := #[B]
    for m in [0:nM] do
      for k in [0:nK] do
        let e := I0.time m t k
        if accepts Ut (I0.verd m t k) && e ≤ B then cs := cs.push (candN u Bs minCap e grid)
    for e in extra.getD t #[] do
      cs := cs.push (candN u Bs minCap e grid)
    return dedupSorted (cs.toList.mergeSort (· ≤ ·))
  return ({ I0 with caps := caps }, tools)

def readJson (path : String) : IO J := do
  match Js.parse (← IO.FS.readFile path) with
  | .ok j => pure j
  | .error e => throw (IO.userError s!"{path}: {e}")

/-- A schedule: `[[tool index, [accepted verdict codes], cap in units], ...]`. -/
def parseSched (j : J) : Except String (List EStep) := do
  let some (a : Array J) := From.from? j | throw "a schedule is an array"
  a.toList.mapM fun x => do
    let some (r : Array J) := From.from? x | throw "a step is [tool, [verdicts], cap]"
    if r.size ≠ 3 then throw "a step is [tool, [verdicts], cap]"
    let some (t : Nat) := From.from? r[0]! | throw "bad tool"
    let some (v : Array Nat) := From.from? r[1]! | throw "bad verdicts"
    let some (c : Nat) := From.from? r[2]! | throw "bad cap"
    pure ⟨t, (v.contains 1, v.contains 2), c⟩

def nJ (n : Nat) : J := .num n

def schedJson (σ : List EStep) : J :=
  .arr (σ.toArray.map fun s =>
    .arr #[nJ s.tool,
      .arr (((if s.acc.1 then #[1] else #[]) ++ (if s.acc.2 then #[2] else #[]) : Array Nat).map nJ),
      nJ s.cap])

def ofExcept {α} (path : String) : Except String α → IO α
  | .ok a => pure a
  | .error e => throw (IO.userError s!"{path}: {e}")

def usage : String :=
  "usage: fvopt eval INSTANCE.json SCHED.json\n" ++
  "       fvopt solve INSTANCE.json [--ref] [--no-tt] [--nowrong] [--max-nodes N] [--time-limit-ms T] [--target U]\n" ++
  "             [--tt-max K] [--seed SCHED.json]... [--near REF.json --max-changes K]\n" ++
  "       fvopt serve INSTANCE.json        (one JSON request per line on stdin)"

structure Opts where
  ref : Bool := false
  maxNodes : Nat := 1000000000
  target : Option Int := none
  seeds : List String := []
  tt : Bool := true
  timeMs : Option Nat := none
  nowrong : Bool := false
  ttMax : Option Nat := none
  near : Option String := none
  maxChanges : Option Nat := none

def parseOpts : List String → Opts → Except String Opts
  | [], o => pure o
  | "--ref" :: r, o => parseOpts r { o with ref := true }
  | "--no-tt" :: r, o => parseOpts r { o with tt := false }
  | "--nowrong" :: r, o => parseOpts r { o with nowrong := true }
  | "--max-nodes" :: n :: r, o => do
    let n ← (n.toNat?).elim (throw s!"bad --max-nodes {n}") pure
    parseOpts r { o with maxNodes := n }
  | "--target" :: n :: r, o => do
    let n ← (n.toInt?).elim (throw s!"bad --target {n}") pure
    parseOpts r { o with target := some n }
  | "--seed" :: f :: r, o => parseOpts r { o with seeds := o.seeds ++ [f] }
  | "--near" :: f :: r, o => parseOpts r { o with near := some f }
  | "--max-changes" :: n :: r, o => do
    let n ← (n.toNat?).elim (throw s!"bad --max-changes {n}") pure
    parseOpts r { o with maxChanges := some n }
  | "--tt-max" :: n :: r, o => do
    let n ← (n.toNat?).elim (throw s!"bad --tt-max {n}") pure
    parseOpts r { o with ttMax := some n }
  | "--time-limit-ms" :: n :: r, o => do
    let n ← (n.toNat?).elim (throw s!"bad --time-limit-ms {n}") pure
    parseOpts r { o with timeMs := some n }
  | a :: _, _ => throw s!"unknown argument {a}"

/-- The monotonic clock in ms, read inside the pure search through `implemented_by` (the argument,
the node count, keeps the compiler from sharing calls). The theorems hold for every `stop`
function, so this function's logical definition (an opaque constant) does not matter. -/
unsafe def nowMsImpl (n : Nat) : Nat := unsafeBaseIO (do let t ← IO.monoMsNow; pure (t + n - n))

@[implemented_by nowMsImpl] opaque nowMs (n : Nat) : Nat

def jsonOpt {α} [From α] (j : J) (k : String) : Option α := field? j k

/-- `fvopt serve INSTANCE.json`: read the instance once, then answer one JSON request per input line
`{"tools": [i...], "seeds": [sched...], "target": U, "timeMs": T, "maxNodes": N, "tt": b,
"nowrong": b}` with one output line as `solve` prints it. -/
partial def serveLoop (I : Inst) (stdin stdout : IO.FS.Stream) : IO Unit := do
  let line ← stdin.getLine
  if line.isEmpty then return
  if line.toList.all Char.isWhitespace then serveLoop I stdin stdout else
  let out ← match Js.parse line with
    | .error e => pure (J.obj #[("error", .str e)])
    | .ok j => do
      let t1 ← IO.monoMsNow
      let ts : List Nat := (jsonOpt j "tools").getD (List.range I.nT)
      let nw : Bool := (jsonOpt j "nowrong").getD false
      let Ir := if nw then nwInst (restrictTo I ts) else restrictTo I ts
      let seedsJ : Array J := (jsonOpt j "seeds").getD #[]
      let seeds := seedsJ.toList.filterMap fun x => (parseSched x).toOption
      let target : Option Int := jsonOpt j "target"
      let maxNodes : Nat := (jsonOpt j "maxNodes").getD 1000000000
      let tt : Bool := (jsonOpt j "tt").getD true
      let stop : Nat → Bool := match (jsonOpt j "timeMs" : Option Nat) with
        | none => fun _ => false
        | some ms => fun n => decide (t1 + ms ≤ nowMs n)
      -- the same verified entry point as `solve` (`solveBB_correct`, `solveNW_correct`)
      let r ← IO.lazyPure fun _ => solveBB Ir seeds target maxNodes tt stop
      let L := target.getD r.v
      let bound := max (max r.v L) r.openB
      let t2 ← IO.monoMsNow
      pure (J.obj #[("bound", .num bound), ("complete", .bool r.complete), ("engine", .str "bb"),
        ("nodes", nJ r.nodes), ("readMs", nJ 0), ("sched", schedJson r.sched), ("solveMs", nJ (t2 - t1)),
        ("value", .num r.v)])
  stdout.putStrLn out.compress
  stdout.flush
  serveLoop I stdin stdout

def main (args : List String) : IO UInt32 := do
  match args with
  | ["eval", ip, sp] =>
    let (I, _) ← ofExcept ip (parseInst (← readJson ip))
    let σ ← ofExcept sp (parseSched (← readJson sp))
    let vals := (List.range I.nM).map fun m => valueN I m σ
    IO.println (J.obj #[("objective", .num (fN I σ)), ("valid", .bool (validB I I.usable σ)),
      ("values", .arr (vals.toArray.map J.num))]).compress
    return 0
  | "solve" :: ip :: rest =>
    let o ← ofExcept "arguments" (parseOpts rest {})
    let t0 ← IO.monoMsNow
    let (I, _) ← ofExcept ip (parseInst (← readJson ip))
    let I := { I with ttMax := o.ttMax.getD I.ttMax }
    let mut seeds := []
    for f in o.seeds do
      seeds := seeds ++ [← ofExcept f (parseSched (← readJson f))]
    let nearRef ← match o.near, o.maxChanges with
      | some f, some k => do
        if o.ref || o.nowrong then throw (IO.userError "--near: not with --ref or --nowrong")
        pure (some (← ofExcept f (parseSched (← readJson f)), k))
      | none, none => pure none
      | _, _ => throw (IO.userError "--near and --max-changes go together")
    let t1 ← IO.monoMsNow
    let out ← if let some (ref, k) := nearRef then do
        let stop : Nat → Bool := match o.timeMs with
          | none => fun _ => false
          | some ms => fun n => decide (t1 + ms ≤ nowMs n)
        -- the verified change-limited entry point (`solveNear_correct`)
        let r ← IO.lazyPure fun _ => solveNear I ref k seeds o.target o.maxNodes stop
        let L := o.target.getD r.v
        pure [("value", Js.J.num r.v), ("sched", schedJson r.sched), ("complete", Js.J.bool r.complete),
          ("bound", Js.J.num (max (max r.v L) r.openB)), ("nodes", nJ r.nodes), ("engine", Js.J.str "near"),
          ("found", Js.J.bool (decide (changesN ref r.sched ≤ k)))]
      else if o.ref then do
        let r := refOpt (if o.nowrong then nwInst I else I)
        pure [("value", J.num r.1), ("sched", schedJson r.2), ("complete", J.bool true),
          ("bound", J.num r.1), ("nodes", nJ 0), ("engine", J.str "ref")]
      else do
        let stop : Nat → Bool := match o.timeMs with
          | none => fun _ => false
          | some ms => fun n => decide (t1 + ms ≤ nowMs n)
        let J := if o.nowrong then nwInst I else I
        let r ← IO.lazyPure fun _ => solveBB J seeds o.target o.maxNodes o.tt stop
        let nodes := r.nodes
        let L := o.target.getD r.v
        let bound := max (max r.v L) r.openB
        pure [("value", Js.J.num r.v), ("sched", schedJson r.sched), ("complete", Js.J.bool r.complete),
          ("bound", Js.J.num bound), ("nodes", nJ nodes), ("engine", Js.J.str "bb")]
    let t2 ← IO.monoMsNow
    let caps := (List.range I.nT).map fun t => (I.capsOf t).length
    IO.println (J.obj (out ++ [("readMs", nJ (t1 - t0)),
      ("solveMs", nJ (t2 - t1)), ("nCaps", .arr (caps.toArray.map nJ))]).toArray).compress
    return 0
  | ["serve", ip] =>
    let (I, _) ← ofExcept ip (parseInst (← readJson ip))
    serveLoop I (← IO.getStdin) (← IO.getStdout)
    return 0
  | _ =>
    IO.eprintln usage
    return 2

end FirstVerdict.Exec.Cli

def main (args : List String) : IO UInt32 := FirstVerdict.Exec.Cli.main args
