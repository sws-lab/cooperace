import Std.Data.HashMap

/-!
# FirstVerdict, executable part: the model with integer times, the reference optimizer and the
branch and bound

Imports only Lean core and `Std` (no mathlib), so that the binary `fvopt` builds and links quickly. The proofs
are in `FirstVerdict/ExecProof/` (they import mathlib and this file); the theorems in
words are in the docstrings there and in the Python optimizer's `optimizer/PROOFS.md` ("The Lean engine").

Times are natural numbers in a fixed unit (`u` units per second; the rational model sees
`time / u`); scores are integers. A task's state after some steps is `runN`, the integer twin of
`runS`; a search node keeps, per model, the accumulated score `g` and the list of running tasks with
their elapsed time (stopped tasks are dropped: their future contributes nothing).
-/

namespace FirstVerdict.Exec

/-- Accepted verdicts: `(true accepted, false accepted)`. Verdict codes: 1 true, 2 false, else none. -/
abbrev AccB := Bool × Bool

@[inline] def accepts (a : AccB) (v : Nat) : Bool := (v == 1 && a.1) || (v == 2 && a.2)

/-- Tables of an instance for the search (`mkTab`; `solveCore` assumes `tab = mkTab I`, `Prep`).
Each is an array of rows, row `m * nT + t` with one entry per task, built only for the tools with
an option (otherwise empty). They only affect running time: each entry is a value the search would
otherwise recompute from the verdict, time, score and options. -/
structure Tab where
  /-- `B - time + 1` if the tool's union of options accepts the answer, it fits in the budget and
  the score is positive, else 0 (`posN`: positive score iff `el < pth`). -/
  pth : Array (Array Nat) := #[]
  /-- As `pth` for a nonzero score (`relB`). -/
  rth : Array (Array Nat) := #[]
  /-- `nthr` (cap dominance). -/
  nth : Array (Array Nat) := #[]
  /-- The number of the tool's candidate caps below the answer time (the bucket of the answer). -/
  ie : Array (Array Nat) := #[]

/-- An instance. Arrays are flat: `verdA`, `timeA` at `(m * nT + t) * nK + k`, `scoreA` at
`t * nK + k`. `opts t`: the accepted-verdict choices of tool `t` (empty: not usable); `caps t`:
its candidate caps, in time units. -/
structure Inst where
  nM : Nat
  nT : Nat
  nK : Nat
  B : Nat
  verdA : Array Nat
  timeA : Array Nat
  scoreA : Array Int
  opts : Array (List AccB)
  caps : Array (List Nat)
  /-- Most keys kept in the transposition table (bounds its memory). -/
  ttMax : Nat
  /-- Per model and tool, the tasks in order of answer time (`mkOrds`). Only the sorted sweep
  `evalKidsF` reads them, through `ordOf`, which sorts when an entry does not fit. The search does
  not run that sweep, and `fvopt` leaves this field empty. -/
  ords : Array (Nat × Nat × List Nat)
  /-- Per tool and task (`t * nK + k`, aligned with `scoreA`): the row's answer is right (or there is
  no answer). -/
  okA : Array Bool
  /-- Search tables (`mkTab`). -/
  tab : Tab := {}

namespace Inst
variable (I : Inst)
@[inline] def verd (m t k : Nat) : Nat := I.verdA.getD ((m * I.nT + t) * I.nK + k) 0
@[inline] def time (m t k : Nat) : Nat := I.timeA.getD ((m * I.nT + t) * I.nK + k) 0
@[inline] def score (t k : Nat) : Int := I.scoreA.getD (t * I.nK + k) 0
def optsOf (t : Nat) : List AccB := I.opts.getD t []
/-- The row is not wrong (rows outside `scoreA` score 0 and count as right). -/
def ok (t k : Nat) : Bool := if t * I.nK + k < I.scoreA.size then I.okA.getD (t * I.nK + k) true else true
def capsOf (t : Nat) : List Nat := I.caps.getD t []
/-- The union of the tool's options. -/
def U (t : Nat) : AccB := ((I.optsOf t).any (·.1), (I.optsOf t).any (·.2))
/-- Tools with at least one option. -/
def usable : List Nat := (List.range I.nT).filter fun t => !(I.optsOf t).isEmpty
end Inst

/-- A step: tool, accepted verdicts, cap (time units). -/
structure EStep where
  tool : Nat
  acc : AccB
  cap : Nat
  deriving Repr, DecidableEq, Hashable

structure ActN where
  ok : Bool
  cost : Nat
  score : Int

inductive OutN
  | run (el : Nat)
  | dec (s : Int)
  | out

/-- The run on one task (integer twin of `runS`). -/
def runN (B : Nat) : Nat → List ActN → OutN
  | el, [] => if el < B then .run el else .out
  | el, x :: xs =>
    if el < B then
      if x.ok = true ∧ el + x.cost ≤ B then .dec x.score else runN B (el + x.cost) xs
    else .out

def OutN.pts : OutN → Int
  | .dec s => s
  | _ => 0

def actN (I : Inst) (m k : Nat) (s : EStep) : ActN :=
  ⟨accepts s.acc (I.verd m s.tool k) && decide (I.time m s.tool k ≤ s.cap),
   min (I.time m s.tool k) s.cap, I.score s.tool k⟩

def actsN (I : Inst) (m k : Nat) (σ : List EStep) : List ActN := σ.map (actN I m k)

/-- The value of a schedule in model `m`: the evaluator. -/
def valueN (I : Inst) (m : Nat) (σ : List EStep) : Int :=
  ((List.range I.nK).map fun k => (runN I.B 0 (actsN I m k σ)).pts).sum

/-- Minimum of a nonempty list (0 for the empty list). -/
def minL : List Int → Int
  | [] => 0
  | [x] => x
  | x :: y :: xs => min x (minL (y :: xs))

/-- The objective: the minimum over the models. -/
def fN (I : Inst) (σ : List EStep) : Int := minL ((List.range I.nM).map fun m => valueN I m σ)

/-! ## Search state -/

/-- Per model: index, accumulated score, running tasks `(task, elapsed)`. -/
structure MSt where
  m : Nat
  g : Int
  run : List (Nat × Nat)

abbrev St := List MSt

def runList (I : Inst) (m : Nat) (σ : List EStep) : List (Nat × Nat) :=
  (List.range I.nK).filterMap fun k =>
    match runN I.B 0 (actsN I m k σ) with
    | .run e => some (k, e)
    | _ => none

/-- The state of a prefix (the search computes it incrementally; `childSt_stOf`). -/
def stOf (I : Inst) (σ : List EStep) : St :=
  (List.range I.nM).map fun m => ⟨m, valueN I m σ, runList I m σ⟩

/-- Step `s` decides a running task `k` at elapsed `el` in model `m`. -/
@[inline] def decides (I : Inst) (m : Nat) (s : EStep) (k el : Nat) : Bool :=
  accepts s.acc (I.verd m s.tool k) && decide (I.time m s.tool k ≤ s.cap) &&
    decide (el + I.time m s.tool k ≤ I.B)

def gainM (I : Inst) (m : Nat) (s : EStep) (run : List (Nat × Nat)) : Int :=
  (run.map fun p => if decides I m s p.1 p.2 then I.score s.tool p.1 else 0).sum

def stepRun (I : Inst) (m : Nat) (s : EStep) (run : List (Nat × Nat)) : List (Nat × Nat) :=
  run.filterMap fun p =>
    if decides I m s p.1 p.2 then none
    else if p.2 + min (I.time m s.tool p.1) s.cap < I.B then some (p.1, p.2 + min (I.time m s.tool p.1) s.cap)
    else none

/-- `Σ f` over a list by a left fold (no intermediate list). -/
@[inline] def sumBy {α : Type} (l : List α) (f : α → Int) : Int := l.foldl (fun acc x => acc + f x) 0

/-- Task `k` at elapsed `el` is relevant for the tools `rest`: one of them has an accepted-capable
answer with a nonzero score that fits. -/
def relB (I : Inst) (m : Nat) (rest : List Nat) (k el : Nat) : Bool :=
  rest.any fun b => accepts (I.U b) (I.verd m b k) && decide (el + I.time m b k ≤ I.B) &&
    decide (I.score b k ≠ 0)

/-- Relevance compaction: drop the running tasks no tool of `rest` can still change. -/
def cmp (I : Inst) (rest : List Nat) (st : St) : St :=
  st.map fun x => { x with run := x.run.filter fun p => relB I x.m rest p.1 p.2 }

def childSt (I : Inst) (st : St) (s : EStep) : St :=
  st.map fun x => ⟨x.m, x.g + sumBy x.run (fun p => if decides I x.m s p.1 p.2 then I.score s.tool p.1 else 0),
    stepRun I x.m s x.run⟩

/-! ## Bounds -/

/-- Positive score of tool `t` on task `k` that still fits from `el` (`pos`). -/
@[inline] def posN (I : Inst) (m t k el : Nat) : Int :=
  if accepts (I.U t) (I.verd m t k) && decide (el + I.time m t k ≤ I.B) && decide (0 < I.score t k)
  then I.score t k else 0

def ubTaskN (I : Inst) (m : Nat) (rest : List Nat) (k el : Nat) : Int :=
  (rest.map fun t => posN I m t k el).foldr max 0

def nodeUBN (I : Inst) (m : Nat) (rest : List Nat) (run : List (Nat × Nat)) : Int :=
  (run.map fun p => ubTaskN I m rest p.1 p.2).sum

/-- `ubTaskN` without the intermediate list (structural recursion: `List.foldr` would compile to
`foldrTR`, which copies the list into an array on every call). -/
def ubTaskF (I : Inst) (m : Nat) : List Nat → Nat → Nat → Int
  | [], _, _ => 0
  | t :: r, k, el => max (posN I m t k el) (ubTaskF I m r k el)

/-- The node bound (`nodeUB`, robust): `min_m (g_m + Σ ub)`. -/
def exactB (I : Inst) (st : St) (rest : List Nat) : Int :=
  minL (st.map fun x => x.g + sumBy x.run (fun p => ubTaskF I x.m rest p.1 p.2))

/-- `thr < exactB st rest`, model by model, stopping at the first model whose bound is `≤ thr`. -/
def exactAbove (I : Inst) (st : St) (rest : List Nat) (thr : Int) : Bool :=
  st.all fun x => decide (thr < x.g + sumBy x.run (fun p => ubTaskF I x.m rest p.1 p.2))

/-- Per running task of a model: task, elapsed, and the bound of the other remaining tools at the
parent's elapsed time. -/
abbrev Aux := List (Nat × Nat × Int)

def mkAux (I : Inst) (m : Nat) (rest : List Nat) (run : List (Nat × Nat)) : Aux :=
  run.map fun p => (p.1, p.2, ubTaskF I m rest p.1 p.2)

/-- Per running task: the positive score of each remaining tool at the elapsed time. -/
abbrev PosCache := List (Nat × Nat × List (Nat × Int))

def posCache (I : Inst) (m : Nat) (rest : List Nat) (run : List (Nat × Nat)) : PosCache :=
  run.map fun p => (p.1, p.2, rest.map fun b => (b, posN I m b p.1 p.2))

/-- The maximum (and 0) of the values of the tools other than `t`. -/
def skipMax (t : Nat) : List (Nat × Int) → Int
  | [] => 0
  | p :: l => if p.1 = t then skipMax t l else max p.2 (skipMax t l)

def auxOf (t : Nat) (pc : PosCache) : Aux := pc.map fun q => (q.1, q.2.1, skipMax t q.2.2)

def gainAux (I : Inst) (m : Nat) (s : EStep) (aux : Aux) : Int :=
  (aux.map fun q => if decides I m s q.1 q.2.1 then I.score s.tool q.1 else 0).sum

/-- What a running task contributes to the child bound of step `s` (`rest`: the other remaining
tools): if the tool's answer time is within the cap, exactly what it contributes to the child's
node bound (its score if it decides, else the other tools' bound after the time it took, if still
running); if not, 0 if the cap uses up the budget, else the other tools' bound at the parent's
elapsed time (the bound only falls with time). -/
def hval (I : Inst) (m : Nat) (rest : List Nat) (s : EStep) (q : Nat × Nat × Int) : Int :=
  if I.time m s.tool q.1 ≤ s.cap then
    (if accepts s.acc (I.verd m s.tool q.1) && decide (q.2.1 + I.time m s.tool q.1 ≤ I.B)
     then I.score s.tool q.1
     else if q.2.1 + I.time m s.tool q.1 < I.B then ubTaskF I m rest q.1 (q.2.1 + I.time m s.tool q.1)
     else 0)
  else if q.2.1 + s.cap < I.B then q.2.2 else 0

/-- The child bound of step `s` in model `m`, without the accumulated score. -/
def cbAux (I : Inst) (m : Nat) (rest : List Nat) (s : EStep) (aux : Aux) : Int :=
  (aux.map (hval I m rest s)).sum

/-! ### Cap dominance -/

/-- 1 for a positive decision of step `s` on a running task, else 0. -/
def posCntAux (I : Inst) (m : Nat) (s : EStep) (aux : Aux) : Int :=
  (aux.map fun q => if decides I m s q.1 q.2.1 && decide (0 < I.score s.tool q.1) then 1 else 0).sum

/-- `B - time + 1` maximised over the tools of `rest` with a negative accepted-capable answer on `k`
(0: none). -/
def negT (I : Inst) (m : Nat) : List Nat → Nat → Nat
  | [], _ => 0
  | b :: r, k => if accepts (I.U b) (I.verd m b k) && decide (I.score b k < 0)
    then max (I.B - I.time m b k + 1) (negT I m r k) else negT I m r k

/-- The caps of tool `t` below which a cap is unsafe as a dominating cap: on some running task the
tool runs past the cap, the task is still within the budget, and another remaining tool has a
negative answer that fits after the cap (fastcore `_unsafe`). -/
def ustar (I : Inst) (st : St) (t : Nat) (rest : List Nat) : Nat :=
  st.foldl (fun acc x => x.run.foldl (fun acc p =>
    max acc (min (min (I.time x.m t p.1) (I.B - p.2)) (negT I x.m rest p.1 - p.2))) acc) 0

/-- `B - time + 1` if tool `b` has a negative accepted-capable answer on task `k`, else 0. -/
@[inline] def nthr (I : Inst) (m b k : Nat) : Nat :=
  if accepts (I.U b) (I.verd m b k) && decide (I.score b k < 0) then I.B - I.time m b k + 1 else 0

/-- Per running task: `nthr` of each remaining tool, computed once per node. -/
def negCache (I : Inst) (m : Nat) (rest : List Nat) (run : List (Nat × Nat)) :
    List (Nat × Nat × List (Nat × Nat)) :=
  run.map fun p => (p.1, p.2, rest.map fun b => (b, nthr I m b p.1))

def skipMaxN (t : Nat) : List (Nat × Nat) → Nat
  | [] => 0
  | p :: l => if p.1 = t then skipMaxN t l else max p.2 (skipMaxN t l)

/-- `ustar` from the per-node cache (`ustarC_eq`). -/
def ustarC (I : Inst) (t : Nat) (ncs : List (MSt × List (Nat × Nat × List (Nat × Nat)))) : Nat :=
  ncs.foldl (fun acc q => q.2.foldl (fun acc p =>
    max acc (min (min (I.time q.1.m t p.1) (I.B - p.2.1)) (skipMaxN t p.2.2 - p.2.1))) acc) 0

/-- Dominators along ascending caps with their positive-decision counts per model: a cap whose
counts equal those of the current group leader, a safe cap (`≥ us`), is dominated by it; any other
cap starts a new group. -/
def domWalk (us : Nat) : List (Nat × List Int) → Option (Nat × List Int) → List (Option Nat)
  | [], _ => []
  | x :: l, some y => if us ≤ y.1 ∧ y.2 = x.2 then some y.1 :: domWalk us l (some y)
      else none :: domWalk us l (some x)
  | x :: l, none => none :: domWalk us l (some x)

/-- The columns of a family of equal-length lists. -/
def colZip : List (List Int) → List (List Int)
  | [] => []
  | [l] => l.map fun x => [x]
  | l :: l' :: ls => List.zipWith List.cons l (colZip (l' :: ls))

/-- Caps in ascending order. -/
def sortCaps (l : List Nat) : List Nat := l.mergeSort fun a b => decide (a ≤ b)

/-- The value of the child that step `s` adds to a node with remaining tools `rest`. This function,
`kidCb` (child bound), `kidCnt` (positive decisions per model) and `kidDoms` (dominating caps) are
the specification of the children, listed by `evalKids`: one sum over the running tasks per child.
The search computes the same children with `evalKidsB`. -/
def kidVal (I : Inst) (st : St) (rest : List Nat) (s : EStep) : Int :=
  minL (st.map fun x => x.g + gainAux I x.m s (mkAux I x.m (rest.erase s.tool) x.run))

def kidCb (I : Inst) (st : St) (rest : List Nat) (s : EStep) : Int :=
  minL (st.map fun x => x.g + cbAux I x.m (rest.erase s.tool) s (mkAux I x.m (rest.erase s.tool) x.run))

def kidCnt (I : Inst) (st : St) (rest : List Nat) (s : EStep) : List Int :=
  st.map fun x => posCntAux I x.m s (mkAux I x.m (rest.erase s.tool) x.run)

def kidDoms (I : Inst) (st : St) (rest : List Nat) (t : Nat) (a : AccB) : List (Option Nat) :=
  domWalk (ustar I st t (rest.erase t))
    ((sortCaps (I.capsOf t)).map fun c => (c, kidCnt I st rest ⟨t, a, c⟩)) none

def evalKids (I : Inst) (st : St) (rest : List Nat) : List (EStep × Int × Int × Option Nat) :=
  rest.flatMap fun t => (I.optsOf t).flatMap fun a =>
    ((sortCaps (I.capsOf t)).zip (kidDoms I st rest t a)).map fun p =>
      (⟨t, a, p.1⟩, kidVal I st rest ⟨t, a, p.1⟩, kidCb I st rest ⟨t, a, p.1⟩, p.2)

/-! ### The sorted sweep over the caps (`evalKidsF = evalKids`, `ExecProof/Sweep.lean`)

The search does not run it. It runs the bucket sweep `evalKidsB` below, whose proof uses `cbEvents`,
`minZip` and lemmas of `ExecProof/Sweep.lean`. -/

/-- `acc` plus the weights of the leading items with key `≤ c`, and the remaining items (no
intermediate list). -/
def takeSum (c : Nat) : List (Nat × Int) → Int → Int × List (Nat × Int)
  | [], acc => (acc, [])
  | d :: ds, acc => if d.1 ≤ c then takeSum c ds (acc + d.2) else (acc, d :: ds)

/-- For ascending caps `c`: `acc` plus the weights of the items with key `≤ c` (items sorted by
key), one pass. -/
def sweep : List Nat → List (Nat × Int) → Int → List Int
  | [], _, _ => []
  | c :: cs, ds, acc =>
    let r := takeSum c ds acc
    r.1 :: sweep cs r.2 r.1

def sortKey (l : List (Nat × Int)) : List (Nat × Int) := l.mergeSort fun a b => decide (a.1 ≤ b.1)

/-- The running tasks that tool `t` with verdicts `a` can decide (accepted, fits in the budget):
answer time and a weight. -/
def decItems (I : Inst) (m t : Nat) (a : AccB) (aux : Aux) (w : Nat → Int) : List (Nat × Int) :=
  (aux.filter fun q => accepts a (I.verd m t q.1) && decide (q.2.1 + I.time m t q.1 ≤ I.B)).map
    fun q => (I.time m t q.1, w q.1)

/-- `hval` as a function of the cap: its value at cap 0 is the bound at the parent's elapsed time,
and it changes at most at two caps (`B - el`: the cap uses up the budget; the answer time). -/
def cbEvents (I : Inst) (m : Nat) (rest : List Nat) (t : Nat) (a : AccB) (q : Nat × Nat × Int) :
    List (Nat × Int) :=
  let F : Int := if accepts a (I.verd m t q.1) && decide (q.2.1 + I.time m t q.1 ≤ I.B)
    then I.score t q.1
    else if q.2.1 + I.time m t q.1 < I.B then ubTaskF I m rest q.1 (q.2.1 + I.time m t q.1) else 0
  if I.B - q.2.1 < I.time m t q.1 then [(I.B - q.2.1, -q.2.2), (I.time m t q.1, F)]
  else [(I.time m t q.1, F - q.2.2)]

/-- Elementwise minimum of a nonempty family of lists. -/
def minZip : List (List Int) → List Int
  | [] => []
  | [l] => l
  | l :: l' :: ls => List.zipWith min l (minZip (l' :: ls))

/-- `evalKids` with the per-cap sums computed by one sweep per tool option and model, sorting the
items each time (the intermediate step of the proof of `evalKidsF_eq`). -/
def evalKidsS (I : Inst) (st : St) (rest : List Nat) : List (EStep × Int × Int × Option Nat) :=
  let pcs := st.map fun x => (x, posCache I x.m rest x.run)
  let ncs := st.map fun x => (x, negCache I x.m rest x.run)
  rest.flatMap fun t =>
    let rest' := rest.erase t
    let aux := pcs.map fun q => (q.1, auxOf t q.2)
    let cs := sortCaps (I.capsOf t)
    let us := ustarC I t ncs
    (I.optsOf t).flatMap fun a =>
      let per := aux.map fun q =>
        let gs := sortKey (decItems I q.1.m t a q.2 (I.score t))
        ((sweep cs gs 0).map (q.1.g + ·),
         (sweep cs (sortKey (q.2.flatMap (cbEvents I q.1.m rest' t a))) (q.2.map (·.2.2)).sum).map
           (q.1.g + ·),
         sweep cs (gs.map fun d => (d.1, if 0 < d.2 then 1 else 0)) 0)
      let ds := domWalk us (cs.zip (colZip (per.map (·.2.2)))) none
      ((cs.zip ((minZip (per.map (·.1))).zip (minZip (per.map (·.2.1))))).zip ds).map
        fun p => (⟨t, a, p.1.1⟩, p.1.2.1, p.1.2.2, p.2)

/-! ### The sorted sweep with fixed time orders and a lookup per node -/

/-- Tasks in the order of the answer time of tool `t` in model `m`. -/
def timeOrder (I : Inst) (m t : Nat) : List Nat :=
  (List.range I.nK).mergeSort fun a b => decide (I.time m t a ≤ I.time m t b)

/-- All time orders: entry `m * nT + t` is `(m, t, timeOrder m t)`. -/
def mkOrds (I : Inst) : Array (Nat × Nat × List Nat) :=
  Array.ofFn (n := I.nM * I.nT) fun i => (i.1 / I.nT, i.1 % I.nT, timeOrder I (i.1 / I.nT) (i.1 % I.nT))

def ordOf (I : Inst) (m t : Nat) : List Nat :=
  match I.ords[m * I.nT + t]? with
  | some e => if e.1 = m ∧ e.2.1 = t then e.2.2 else timeOrder I m t
  | none => timeOrder I m t

abbrev PCE := Nat × Nat × List (Nat × Int)

/-- Task → its cache entry (none: not running). -/
def lookOf (n : Nat) (pc : PosCache) : Array (Option PCE) :=
  pc.foldl (fun a q => a.setIfInBounds q.1 (some q)) (Array.replicate n none)

/-- The cache entries in the order of the answer time of tool `t`. -/
def byTime (I : Inst) (m t : Nat) (lk : Array (Option PCE)) : PosCache :=
  (ordOf I m t).filterMap fun k => (lk[k]?).join

/-- The cache entries by decreasing elapsed time. -/
def byEl (pc : PosCache) : PosCache := pc.mergeSort fun a b => decide (b.2.1 ≤ a.2.1)

/-- `cbEvents` split into the event at the answer time ... -/
def k2ev (I : Inst) (m : Nat) (rest : List Nat) (t : Nat) (a : AccB) (q : Nat × Nat × Int) : Nat × Int :=
  let F : Int := if accepts a (I.verd m t q.1) && decide (q.2.1 + I.time m t q.1 ≤ I.B)
    then I.score t q.1
    else if q.2.1 + I.time m t q.1 < I.B then ubTaskF I m rest q.1 (q.2.1 + I.time m t q.1) else 0
  (I.time m t q.1, if I.B - q.2.1 < I.time m t q.1 then F else F - q.2.2)

/-- ... and the event where the cap uses up the budget before the answer time. -/
def k1ev (I : Inst) (m t : Nat) (q : Nat × Nat × Int) : Option (Nat × Int) :=
  if I.B - q.2.1 < I.time m t q.1 then some (I.B - q.2.1, -q.2.2) else none

/-- One model's sums for tool `t` with verdicts `a`: gains, child bounds, positive counts. -/
def perNew (I : Inst) (rest' : List Nat) (t : Nat) (a : AccB) (cs : List Nat)
    (q : MSt × PosCache × Array (Option PCE) × PosCache) : List Int × List Int × List Int :=
  let auxT := auxOf t (byTime I q.1.m t q.2.2.1)
  let gs := decItems I q.1.m t a auxT (I.score t)
  let k1 := q.2.2.2.filterMap fun e =>
    if I.B - e.2.1 < I.time q.1.m t e.1 then some (I.B - e.2.1, -skipMax t e.2.2) else none
  let k2 := auxT.map (k2ev I q.1.m rest' t a)
  ((sweep cs gs 0).map (q.1.g + ·),
   (sweep cs (k1.merge k2 fun x y => decide (x.1 ≤ y.1)) (sumBy auxT (·.2.2))).map (q.1.g + ·),
   sweep cs (gs.map fun d => (d.1, if 0 < d.2 then 1 else 0)) 0)

/-- `evalKids` by sorted sweeps that sort the tasks only once per model and node, by elapsed time
(`evalKidsF_eq`). The search runs `evalKidsB` instead. -/
def evalKidsF (I : Inst) (st : St) (rest : List Nat) : List (EStep × Int × Int × Option Nat) :=
  let pcs := st.map fun x => (x, posCache I x.m rest x.run)
  let lks := pcs.map fun q => (q.1, q.2, lookOf I.nK q.2, byEl q.2)
  let ncs := st.map fun x => (x, negCache I x.m rest x.run)
  rest.flatMap fun t =>
    let rest' := rest.erase t
    let cs := sortCaps (I.capsOf t)
    let us := ustarC I t ncs
    (I.optsOf t).flatMap fun a =>
      let per := lks.map (perNew I rest' t a cs)
      let ds := domWalk us (cs.zip (colZip (per.map (·.2.2)))) none
      ((cs.zip ((minZip (per.map (·.1))).zip (minZip (per.map (·.2.1))))).zip ds).map
        fun p => (⟨t, a, p.1.1⟩, p.1.2.1, p.1.2.2, p.2)

/-! ## The fast layer: tables and the search's children (`ExecProof/Fast.lean`)

Each function here is a function above with the bound thresholds read from the rows of `I.tab`,
the flat index `(m * nT + t) * nK` computed once per loop (`base`), and lists built by plain
recursion. A table entry is read only for `m < nM`, `t < nT`, `k < nK` (`inR`); otherwise the
function falls back to the specification. Under `Prep I` (`tab = mkTab I`) each is equal to its
specification. -/

/-- `B - time + 1` if `u` accepts the answer, it fits and `0 < score`, else 0. -/
def pthU (I : Inst) (u : AccB) (m t k : Nat) : Nat :=
  if accepts u (I.verd m t k) && decide (I.time m t k ≤ I.B) && decide (0 < I.score t k)
  then I.B - I.time m t k + 1 else 0

/-- As `pthU` for a nonzero score. -/
def rthU (I : Inst) (u : AccB) (m t k : Nat) : Nat :=
  if accepts u (I.verd m t k) && decide (I.time m t k ≤ I.B) && decide (I.score t k ≠ 0)
  then I.B - I.time m t k + 1 else 0

/-- `nthr` with the union `u`. -/
def nthU (I : Inst) (u : AccB) (m b k : Nat) : Nat :=
  if accepts u (I.verd m b k) && decide (I.score b k < 0) then I.B - I.time m b k + 1 else 0

/-- Ascending order check. -/
def sortedB : List Nat → Bool
  | a :: b :: l => decide (a ≤ b) && sortedB (b :: l)
  | _ => true

/-- `sortCaps` without sorting an already sorted list (`sortCapsT_eq`). -/
def sortCapsT (l : List Nat) : List Nat := if sortedB l then l else sortCaps l

/-- The number of entries of the sorted array `a` below `x`, by binary search in `[lo, hi)`. -/
def lowIdx (a : Array Nat) (x : Nat) (lo hi : Nat) : Nat :=
  if h : lo < hi then
    if a.getD ((lo + hi) / 2) 0 < x then lowIdx a x ((lo + hi) / 2 + 1) hi else lowIdx a x lo ((lo + hi) / 2)
  else lo
termination_by hi - lo
decreasing_by all_goals omega

/-- Rows `m * nT + t` (`m < nM`, `t < nT`): `f u m t` for the tools whose union `u` of options is
not empty, else empty. -/
def blk (I : Inst) (uA : Array AccB) (f : AccB → Nat → Nat → Array Nat) : Array (Array Nat) :=
  Array.ofFn (n := I.nM * I.nT) fun j =>
    let u := uA.getD (j.1 % I.nT) (false, false)
    if u.1 || u.2 then f u (j.1 / I.nT) (j.1 % I.nT) else #[]

/-- The search tables of `I`. -/
def mkTab (I : Inst) : Tab :=
  let uA : Array AccB := Array.ofFn (n := I.nT) fun t => I.U t.1
  { pth := blk I uA fun u m t => Array.ofFn (n := I.nK) fun k => pthU I u m t k.1
    rth := blk I uA fun u m t => Array.ofFn (n := I.nK) fun k => rthU I u m t k.1
    nth := blk I uA fun u m t => Array.ofFn (n := I.nK) fun k => nthU I u m t k.1
    ie := blk I uA fun _ m t =>
      let csA := (sortCapsT (I.capsOf t)).toArray
      Array.ofFn (n := I.nK) fun k => lowIdx csA (I.time m t k.1) 0 csA.size }

/-- The instance with its tables. -/
def withTab (I : Inst) : Inst := { I with tab := mkTab I }

/-- Row `j` of a table (empty if absent). -/
@[inline] def rowOf (A : Array (Array Nat)) (j : Nat) : Array Nat := A.getD j #[]

/-- Indices in range: the tables are read only then. -/
@[inline] def inR (I : Inst) (m t k : Nat) : Bool := decide (m < I.nM) && decide (t < I.nT) && decide (k < I.nK)

/-- A remaining tool with its rows in one model and the base of its scores. -/
structure TRow where
  t : Nat
  p : Array Nat
  r : Array Nat
  n : Array Nat
  sb : Nat

/-- The rows of tool `t` in model `m`. -/
@[inline] def rowsOf (I : Inst) (m t : Nat) : TRow :=
  ⟨t, rowOf I.tab.pth (m * I.nT + t), rowOf I.tab.rth (m * I.nT + t), rowOf I.tab.nth (m * I.nT + t),
    t * I.nK⟩

/-- `posN` from the table. -/
@[inline] def posT (I : Inst) (m : Nat) (b : TRow) (k el : Nat) : Int :=
  if inR I m b.t k then (if el < b.p.getD k 0 then I.scoreA.getD (b.sb + k) 0 else 0)
  else posN I m b.t k el

/-- `nthr` from the table. -/
@[inline] def nthT (I : Inst) (m : Nat) (b : TRow) (k : Nat) : Nat :=
  if inR I m b.t k then b.n.getD k 0 else nthr I m b.t k

/-- The remaining tools with their rows in model `m`. -/
def bases (I : Inst) (m : Nat) : List Nat → List TRow
  | [] => []
  | b :: r => rowsOf I m b :: bases I m r

/-- `ubTaskF` from the table. -/
def ubT (I : Inst) (m : Nat) : List TRow → Nat → Nat → Int
  | [], _, _ => 0
  | b :: r, k, el => max (posT I m b k el) (ubT I m r k el)

/-- `relB` from the table. -/
def relT (I : Inst) (m : Nat) : List TRow → Nat → Nat → Bool
  | [], _, _ => false
  | b :: r, k, el =>
    (if inR I m b.t k then decide (el < b.r.getD k 0)
     else accepts (I.U b.t) (I.verd m b.t k) && decide (el + I.time m b.t k ≤ I.B) &&
       decide (I.score b.t k ≠ 0)) || relT I m r k el

/-- The running tasks that stay relevant (`filter` by plain recursion). -/
def relRun (I : Inst) (m : Nat) (rb : List TRow) : List (Nat × Nat) → List (Nat × Nat)
  | [] => []
  | p :: ps => if relT I m rb p.1 p.2 then p :: relRun I m rb ps else relRun I m rb ps

/-- `cmp` from the table. -/
def cmpT (I : Inst) (rest : List Nat) : St → St
  | [] => []
  | x :: xs => { x with run := relRun I x.m (bases I x.m rest) x.run } :: cmpT I rest xs

/-! ### Lists by plain recursion (no intermediate arrays; `ExecProof/Fast.lean`: equal to `List`'s) -/

@[specialize] def mapS {α β : Type} (f : α → β) : List α → List β
  | [] => []
  | a :: l => f a :: mapS f l

@[specialize] def zipWithS {α β γ : Type} (f : α → β → γ) : List α → List β → List γ
  | a :: l, b :: l' => f a b :: zipWithS f l l'
  | _, _ => []

def colZipS : List (List Int) → List (List Int)
  | [] => []
  | [l] => mapS (fun x => [x]) l
  | l :: l' :: ls => zipWithS List.cons l (colZipS (l' :: ls))

def minZipS : List (List Int) → List Int
  | [] => []
  | [l] => l
  | l :: l' :: ls => zipWithS min l (minZipS (l' :: ls))

/-! ### The bucket sweep: per-cap sums without sorting (`ExecProof/Fast.lean`)

An item with key `d` counts for the caps `c ≥ d`; with the caps sorted in an array, those are the
caps from position `lowIdx d` (the number of caps below `d`) on. So the per-cap sums are the prefix
sums of an array of buckets indexed by `lowIdx`, filled in one pass over the running tasks in any
order. -/

/-- Add `w` to bucket `j`. -/
@[inline] def addB (A : Array Int) (j : Nat) (w : Int) : Array Int := A.modify j (· + w)

/-- `negT` from the table. -/
def negTT (I : Inst) (m : Nat) : List TRow → Nat → Nat
  | [], _ => 0
  | b :: r, k => max (nthT I m b k) (negTT I m r k)

/-- `ustar` from the table (`rest'`: the remaining tools without `t`). -/
def ustarT (I : Inst) (st : St) (t : Nat) (rest' : List Nat) : Nat :=
  st.foldl (fun acc x => let rb' := bases I x.m rest'
    x.run.foldl (fun acc p =>
      max acc (min (min (I.time x.m t p.1) (I.B - p.2)) (negTT I x.m rb' p.1 - p.2))) acc) 0

/-- The bucket of answer time `e` of task `k`: from the row `ier` where present. -/
@[inline] def ieOf (ier csA : Array Nat) (e k : Nat) : Nat :=
  match ier[k]? with
  | some j => j
  | none => lowIdx csA e 0 csA.size

/-- One pass over a model's running tasks for tool `t` with verdicts `a`: the gain buckets `G`, the
child-bound buckets `C` (the events of `cbEvents`), the positive-count buckets `N`, and the sum of
the other tools' bounds `b`. `ier`: the buckets of the answer times, where present. -/
def passB (I : Inst) (m t base : Nat) (a : AccB) (rb' : List TRow) (csA : Array Nat) (ier : Array Nat) :
    List (Nat × Nat) → Array Int → Array Int → Array Int → Int → Array Int × Array Int × Array Int × Int
  | [], G, C, N, b => (G, C, N, b)
  | p :: ps, G, C, N, b =>
    let e := I.timeA.getD (base + p.1) 0
    let ub0 := ubT I m rb' p.1 p.2
    let je := ieOf ier csA e p.1
    let dec := accepts a (I.verdA.getD (base + p.1) 0) && decide (p.2 + e ≤ I.B)
    let sc := I.score t p.1
    let F : Int := if dec then sc else if p.2 + e < I.B then ubT I m rb' p.1 (p.2 + e) else 0
    let C := if I.B - p.2 < e then addB (addB C (lowIdx csA (I.B - p.2) 0 csA.size) (-ub0)) je F
      else addB C je (F - ub0)
    if dec then
      passB I m t base a rb' csA ier ps (addB G je sc) C (if 0 < sc then addB N je 1 else N) (b + ub0)
    else passB I m t base a rb' csA ier ps G C N (b + ub0)

/-- The prefix sums `acc + A[i] + … + A[i + r]` for `r < n`. -/
def prefixL (A : Array Int) : Nat → Nat → Int → List Int
  | 0, _, _ => []
  | n + 1, i, acc => (acc + A.getD i 0) :: prefixL A n (i + 1) (acc + A.getD i 0)

/-- One model's gains, child bounds and positive counts for tool `t` with verdicts `a`, per cap of
`csA` (`perB_eq`). -/
def perB (I : Inst) (rest' : List Nat) (t : Nat) (a : AccB) (csA : Array Nat) (x : MSt) :
    List Int × List Int × List Int :=
  let n := csA.size
  let ier := if decide (x.m < I.nM) && decide (t < I.nT) then rowOf I.tab.ie (x.m * I.nT + t) else #[]
  let r := passB I x.m t ((x.m * I.nT + t) * I.nK) a (bases I x.m rest') csA ier x.run
    (Array.replicate (n + 1) 0) (Array.replicate (n + 1) 0) (Array.replicate (n + 1) 0) 0
  (prefixL r.1 n 0 x.g, prefixL r.2.1 n 0 (x.g + r.2.2.2), prefixL r.2.2.1 n 0 0)

/-- A child: step, value, child bound, dominator. -/
abbrev Kid := EStep × Int × Int × Option Nat

/-- The children with their values per model, by the bucket sweep (`evalKidsB_eq`: `evalKids`
paired with `childG`). -/
def evalKidsB (I : Inst) (st : St) (rest : List Nat) : List (Kid × List Int) :=
  rest.flatMap fun t =>
    let rest' := rest.erase t
    let cs := sortCapsT (I.capsOf t)
    let csA := cs.toArray
    let us := ustarT I st t rest'
    (I.optsOf t).flatMap fun a =>
      let per := mapS (perB I rest' t a csA) st
      let ds := domWalk us (zipWithS Prod.mk cs (colZipS (mapS (·.2.2) per))) none
      mapS (fun p => ((⟨t, a, p.1.1⟩, minL p.1.2.1, p.1.2.2, p.2), p.1.2.1))
        (zipWithS Prod.mk (zipWithS Prod.mk cs (zipWithS Prod.mk (colZipS (mapS (·.1) per))
          (minZipS (mapS (·.2.1) per)))) ds)

/-! ## The branch and bound -/

/-- Incumbent: value, schedule, expanded nodes, whether nothing was skipped because of the stop
request or node limit, and the transposition table (key: a prefix sorted by tool; entries:
per-model values of explored prefixes with that set of steps). -/
structure Inc where
  v : Int
  sched : List EStep
  nodes : Nat
  complete : Bool
  tt : Std.HashMap (List EStep) (List (List Int))
  /-- The largest bound of a subtree left unexplored because of the stop request or node limit
  (`solveBB_correct`: no schedule beats `max value L openB`, complete or not). -/
  openB : Int

/-- The transposition key of a prefix: its steps sorted by tool (the tools are distinct). -/
def keyOf (σ : List EStep) : List EStep := σ.mergeSort fun a b => decide (a.tool ≤ b.tool)

/-- Pointwise `≤` of two lists of the same length. -/
def leAll : List Int → List Int → Bool
  | [], [] => true
  | a :: as, b :: bs => decide (a ≤ b) && leAll as bs
  | _, _ => false

/-- Leaves: the best child value becomes the incumbent. -/
def leafStep (σ : List EStep) (inc : Inc) (e : EStep × Int × Int × Option Nat) : Inc :=
  if inc.v < e.2.1 then { inc with v := e.2.1, sched := σ ++ [e.1] } else inc

/-- The candidates of a node: children whose child bound beats `max v L`, best bound first. -/
def candsOf (L v : Int) (kids : List (EStep × Int × Int × Option Nat)) :
    List (EStep × Int × Int × Option Nat) :=
  (kids.filter fun e => e.2.2.2.isNone && decide (max v L < e.2.2.1)).mergeSort
    (fun a b => decide (b.2.2.1 ≤ a.2.2.1))

/-- The candidates in exploration order: by the child bound computed at the parent; at the root,
the 16 best of them re-ordered by their exact child bound (better first incumbents at a bounded
cost). Any order is correct (`mem_candsAt`). -/
def candsAt (I : Inst) (L v : Int) (kids : List (EStep × Int × Int × Option Nat)) (st : St)
    (rest : List Nat) (σ : List EStep) : List (EStep × Int × Int × Option Nat) :=
  let cs := candsOf L v kids
  if σ.length = 0 then
    ((cs.take 16).map fun e => (exactB I (childSt I st e.1) (rest.erase e.1.tool), e)).mergeSort
        (fun a b => decide (b.1 ≤ a.1)) |>.map (·.2) |>.append (cs.drop 16)
  else cs

/-- The child's values per model, without building its task lists (`childG_eq`). -/
def childG (I : Inst) (st : St) (s : EStep) : List Int :=
  st.map fun x => x.g + sumBy x.run (fun p => if decides I x.m s p.1 p.2 then I.score s.tool p.1 else 0)

/-- `exactAbove` of the child, computed from the parent's lists (`exactAboveP_eq`). -/
def exactAboveP (I : Inst) (st : St) (s : EStep) (rest : List Nat) (thr : Int) : Bool :=
  st.all fun x => decide (thr < x.g +
    sumBy x.run (fun p => if decides I x.m s p.1 p.2 then I.score s.tool p.1 else 0) +
    sumBy x.run (fun p => if decides I x.m s p.1 p.2 then 0
      else if p.2 + min (I.time x.m s.tool p.1) s.cap < I.B
        then ubTaskF I x.m rest p.1 (p.2 + min (I.time x.m s.tool p.1) s.cap) else 0))

/-- One candidate: cut by its child bound; with the transposition table (`useTT`), cut if the
same set of steps was explored with at least these values in every model; else cut by the node
bound of the child state, else search it with `rec`; then record it in the table (while it has
fewer than `ttMax` keys). -/
def kidStep (I : Inst) (L : Int) (useTT : Bool) (rec : List Nat → List EStep → St → Int → Inc → Inc)
    (rest : List Nat) (σ : List EStep) (st : St) (inc : Inc) (e : EStep × Int × Int × Option Nat) : Inc :=
  if max inc.v L < e.2.2.1 then
    let g' := childG I st e.1
    let key := keyOf (σ ++ [e.1])
    if useTT && (inc.tt.getD key []).any (fun p => leAll g' p) then inc else
    let rest' := rest.erase e.1.tool
    let inc' := if exactAboveP I st e.1 rest' (max inc.v L) then
      rec rest' (σ ++ [e.1]) (childSt I st e.1) e.2.2.1 inc else inc
    if useTT && decide (inc'.tt.size < I.ttMax) then
      { inc' with tt := inc'.tt.insert key (g' :: inc'.tt.getD key []) } else inc'
  else inc

/-! ### The fast child step (`ExecProof/Fast.lean`: `kidStepT_eq`) -/

/-- `acc` plus the child's bound terms on one model's running tasks (`exactAboveP`'s second sum),
from the table (`base`: of the step's tool). -/
def ubSumT (I : Inst) (m base : Nat) (s : EStep) (rb' : List TRow) :
    List (Nat × Nat) → Int → Int
  | [], acc => acc
  | p :: ps, acc =>
    let e := I.timeA.getD (base + p.1) 0
    if accepts s.acc (I.verdA.getD (base + p.1) 0) && decide (e ≤ s.cap) && decide (p.2 + e ≤ I.B)
    then ubSumT I m base s rb' ps acc
    else if p.2 + min e s.cap < I.B then ubSumT I m base s rb' ps (acc + ubT I m rb' p.1 (p.2 + min e s.cap))
    else ubSumT I m base s rb' ps acc

/-- `exactAboveP` given the child's values per model `gs` (`childG`). -/
def aboveT (I : Inst) (s : EStep) (rest' : List Nat) (thr : Int) : St → List Int → Bool
  | x :: xs, g :: gs =>
    decide (thr < ubSumT I x.m ((x.m * I.nT + s.tool) * I.nK) s (bases I x.m rest') x.run g) &&
      aboveT I s rest' thr xs gs
  | _, _ => true

/-- `stepRun` with the base of the step's tool. -/
def stepRunT (I : Inst) (base : Nat) (s : EStep) : List (Nat × Nat) → List (Nat × Nat)
  | [] => []
  | p :: ps =>
    let e := I.timeA.getD (base + p.1) 0
    if accepts s.acc (I.verdA.getD (base + p.1) 0) && decide (e ≤ s.cap) && decide (p.2 + e ≤ I.B) then
      stepRunT I base s ps
    else if p.2 + min e s.cap < I.B then (p.1, p.2 + min e s.cap) :: stepRunT I base s ps
    else stepRunT I base s ps

/-- `childSt` given the child's values per model. -/
def childStT (I : Inst) (s : EStep) : St → List Int → St
  | x :: xs, g :: gs => ⟨x.m, g, stepRunT I ((x.m * I.nT + s.tool) * I.nK) s x.run⟩ :: childStT I s xs gs
  | _, _ => []

/-- `kidStep` on a child with its values per model. -/
def kidStepT (I : Inst) (L : Int) (useTT : Bool) (rec : List Nat → List EStep → St → Int → Inc → Inc)
    (rest : List Nat) (σ : List EStep) (st : St) (inc : Inc) (p : Kid × List Int) : Inc :=
  if max inc.v L < p.1.2.2.1 then
    let key := keyOf (σ ++ [p.1.1])
    if useTT && (inc.tt.getD key []).any (fun q => leAll p.2 q) then inc else
    let rest' := rest.erase p.1.1.tool
    let inc' := if aboveT I p.1.1 rest' (max inc.v L) st p.2 then
      rec rest' (σ ++ [p.1.1]) (childStT I p.1.1 st p.2) p.1.2.2.1 inc else inc
    if useTT && decide (inc'.tt.size < I.ttMax) then
      { inc' with tt := inc'.tt.insert key (p.2 :: inc'.tt.getD key []) } else inc'
  else inc

/-- `exactB` from the table. -/
def exactBT (I : Inst) (st : St) (rest : List Nat) : Int :=
  minL (st.map fun x => let rb := bases I x.m rest; x.g + sumBy x.run (fun p => ubT I x.m rb p.1 p.2))

/-- `candsOf` on children with their values. -/
def candsOfT (L v : Int) (kids : List (Kid × List Int)) : List (Kid × List Int) :=
  (kids.filter fun p => p.1.2.2.2.isNone && decide (max v L < p.1.2.2.1)).mergeSort
    (fun a b => decide (b.1.2.2.1 ≤ a.1.2.2.1))

/-- `candsAt` on children with their values. -/
def candsAtT (I : Inst) (L v : Int) (kids : List (Kid × List Int)) (st : St)
    (rest : List Nat) (σ : List EStep) : List (Kid × List Int) :=
  let cs := candsOfT L v kids
  if σ.length = 0 then
    ((cs.take 16).map fun p => (exactBT I (childStT I p.1.1 st p.2) (rest.erase p.1.1.tool), p)).mergeSort
        (fun a b => decide (b.1 ≤ a.1)) |>.map (·.2) |>.append (cs.drop 16)
  else cs

/-- Depth-first branch and bound. `L`: early-stop level (cut when bound ≤ max incumbent L);
`maxNodes`, `stop` (asked with the node count): node limit and stop request (either clears
`complete`). Children are explored in order of decreasing child bound. Runs the fast layer
(`cmpT`, `evalKidsB`, `kidStepT`; equal to `cmp`, `evalKids`, `kidStep` under `Prep`). -/
def dfs (I : Inst) (L : Int) (maxNodes : Nat) (stop : Nat → Bool) (useTT : Bool) :
    Nat → List Nat → List EStep → St → Int → Inc → Inc
  | 0, _, _, _, _, inc => inc
  | fuel + 1, rest, σ, st, bnd, inc =>
    if maxNodes ≤ inc.nodes || stop inc.nodes then
      { inc with complete := false, openB := max inc.openB bnd } else
    let st := cmpT I rest st
    let kids := evalKidsB I st rest
    let inc2 := kids.foldl (fun i p => leafStep σ i p.1) { inc with nodes := inc.nodes + 1 }
    (candsAtT I L inc2.v kids st rest σ).foldl (kidStepT I L useTT (dfs I L maxNodes stop useTT fuel) rest σ st) inc2

/-- Validity check of a seed schedule (tools usable and distinct, options and caps from the lists). -/
def validB (I : Inst) : List Nat → List EStep → Bool
  | _, [] => true
  | rest, s :: σ => rest.contains s.tool && (I.optsOf s.tool).contains s.acc &&
      (I.capsOf s.tool).contains s.cap && validB I (rest.erase s.tool) σ

/-- Warm start from the seeds that pass `validB`, then `dfs`. -/
def solveCore (I : Inst) (seeds : List (List EStep)) (L : Option Int) (maxNodes : Nat)
    (useTT : Bool := true) (stop : Nat → Bool := fun _ => false) : Inc :=
  let inc0 : Inc := ⟨fN I [], [], 0, true, {}, fN I []⟩
  let inc := seeds.foldl (fun inc s =>
    if validB I I.usable s && decide (inc.v < fN I s) then { inc with v := fN I s, sched := s }
    else inc) inc0
  let L' := L.getD inc.v
  dfs I L' maxNodes stop useTT I.usable.length I.usable [] (stOf I []) (exactBT I (stOf I []) I.usable) inc

/-- The verified optimizer: `solveCore` on the instance with its tables (`mkTab`) computed once. -/
def solveBB (I : Inst) (seeds : List (List EStep)) (L : Option Int) (maxNodes : Nat)
    (useTT : Bool := true) (stop : Nat → Bool := fun _ => false) : Inc :=
  solveCore (withTab I) seeds L maxNodes useTT stop

/-! ## The never-wrong objective -/

/-- Above every total of positive scores: `1 + nK · Σ |score|`. -/
def penalty (I : Inst) : Int := 1 + (I.nK : Int) * ((I.scoreA.toList.map fun x => (x.natAbs : Int)).sum)

/-- The instance whose wrong rows score `-penalty` (`ExecProof/NoWrong.lean`: its optimum is the
never-wrong optimum, attained by a schedule without wrong decisions). -/
def nwInst (I : Inst) : Inst :=
  { I with scoreA := (List.range I.scoreA.size).toArray.map fun i =>
      if I.okA.getD i true then I.scoreA.getD i 0 else -(penalty I) }

/-- The instance restricted to the tools `ts`: the other tools get no option (not usable). The
candidate caps of a tool depend only on its own rows, so they are those of the subset instance. -/
def restrictTo (I : Inst) (ts : List Nat) : Inst :=
  { I with opts := (List.range I.nT).toArray.map fun t => if ts.contains t then I.optsOf t else [] }

/-! ## The reference optimizer: plain enumeration -/

/-- All schedules over `avail` with options and caps from the lists, of length at most the fuel. -/
def allSchedsN (I : Inst) : Nat → List Nat → List (List EStep)
  | 0, _ => [[]]
  | n + 1, avail => [] :: avail.flatMap fun t => (I.optsOf t).flatMap fun a =>
      (I.capsOf t).flatMap fun c => (allSchedsN I n (avail.erase t)).map (⟨t, a, c⟩ :: ·)

def bestOf (I : Inst) : List (List EStep) → Int × List EStep
  | [] => (fN I [], [])
  | σ :: l => let r := bestOf I l; if r.1 < fN I σ then (fN I σ, σ) else r

/-- The reference optimizer: the best schedule of the enumeration (exponential; the oracle). -/
def refOpt (I : Inst) : Int × List EStep :=
  bestOf I (allSchedsN I I.usable.length I.usable)

end FirstVerdict.Exec
