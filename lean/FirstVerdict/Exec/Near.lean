import FirstVerdict.Exec.Basic

/-!
# The change limit (`--near REF --max-changes K`)

`changesN ref σ` is `core.changes` of the Python optimizer: tools inserted, tools removed, cap and
verdict changes of the common tools, and the moves `|common| − LCS` of the common tools' orders.
`solveNear` is the branch and bound of `solveBB` restricted to the schedules within `K` changes
(`ExecProof/Near.lean`: `solveNear_correct`): a leaf becomes the incumbent only if it is within the
limit, a child is cut when the changes its prefix already fixes exceed `K` (`changesLB`), and the
devices that compare schedules of different order or cap — the transposition table and cap
dominance — are off. Before a schedule within the limit is found the incumbent is `lowV`, below
every value (`lowV_lt`).
-/

namespace FirstVerdict.Exec

/-- One row of the LCS table: `prev` is the row above (from column `j`), `left` the cell to the left. -/
def lcsRow (a : Nat) : List Nat → List Nat → Nat → List Nat
  | b :: ys, p0 :: p1 :: ps, left =>
    let v := if a = b then p0 + 1 else max p1 left
    v :: lcsRow a ys (p1 :: ps) v
  | _, _, _ => []

/-- Length of a longest common subsequence (dynamic programming by rows, as `core._lcs`). -/
def lcsN (x y : List Nat) : Nat :=
  ((x.foldl (fun row a => 0 :: lcsRow a y row 0) (List.replicate (y.length + 1) 0)).getLast?).getD 0

/-- The step of `ref` with tool `t`, if any. -/
def refStep (ref : List EStep) (t : Nat) : Option EStep := ref.find? (·.tool == t)

/-- Tools of `σ` that `ref` does not have. -/
def insN (ref σ : List EStep) : Nat := (σ.filter fun s => !(ref.map (·.tool)).contains s.tool).length

/-- Cap and verdict changes of the tools `σ` shares with `ref`. -/
def difN (ref σ : List EStep) : Nat :=
  (σ.map fun s => match refStep ref s.tool with
    | some r => (if r.cap = s.cap then 0 else 1) + (if r.acc = s.acc then 0 else 1)
    | none => 0).sum

/-- `core.changes(ref, σ)`. -/
def changesN (ref σ : List EStep) : Nat :=
  let rt := ref.map (·.tool)
  let st := σ.map (·.tool)
  let so := st.filter rt.contains
  let ro := rt.filter st.contains
  insN ref σ + (ref.filter fun r => !st.contains r.tool).length + difN ref σ + (so.length - lcsN ro so)

/-- A lower bound on `changesN ref (σ ++ τ)` for every `τ` (`changesLB_le`). -/
def changesLB (ref σ : List EStep) : Nat := insN ref σ + difN ref σ

/-- Below every value (`lowV_lt`): the incumbent before a schedule within the limit is found. -/
def lowV (I : Inst) : Int := -(penalty I)

/-- Leaves: the best child value within the limit becomes the incumbent. -/
def leafStepF (feas : List EStep → Bool) (σ : List EStep) (inc : Inc) (e : Kid) : Inc :=
  if inc.v < e.2.1 && feas (σ ++ [e.1]) then { inc with v := e.2.1, sched := σ ++ [e.1] } else inc

/-- The candidates of a node: every child whose child bound beats `max v L` (no dominance), best
bound first. -/
def candsF (L v : Int) (kids : List (Kid × List Int)) : List (Kid × List Int) :=
  (kids.filter fun p => decide (max v L < p.1.2.2.1)).mergeSort (fun a b => decide (b.1.2.2.1 ≤ a.1.2.2.1))

/-- One candidate: cut by its child bound or by `prune` of its prefix, else by the node bound of the
child state, else searched with `rec`. -/
def kidStepF (I : Inst) (L : Int) (prune : List EStep → Bool)
    (rec : List Nat → List EStep → St → Int → Inc → Inc)
    (rest : List Nat) (σ : List EStep) (st : St) (inc : Inc) (p : Kid × List Int) : Inc :=
  if max inc.v L < p.1.2.2.1 && !prune (σ ++ [p.1.1]) then
    let rest' := rest.erase p.1.1.tool
    if aboveT I p.1.1 rest' (max inc.v L) st p.2 then
      rec rest' (σ ++ [p.1.1]) (childStT I p.1.1 st p.2) p.1.2.2.1 inc else inc
  else inc

/-- `dfs` with a feasibility test on leaves (`feas`) and a cut of prefixes (`prune`), without the
transposition table and without cap dominance. -/
def dfsF (I : Inst) (L : Int) (maxNodes : Nat) (stop : Nat → Bool) (feas prune : List EStep → Bool) :
    Nat → List Nat → List EStep → St → Int → Inc → Inc
  | 0, _, _, _, _, inc => inc
  | fuel + 1, rest, σ, st, bnd, inc =>
    if maxNodes ≤ inc.nodes || stop inc.nodes then
      { inc with complete := false, openB := max inc.openB bnd } else
    let st := cmpT I rest st
    let kids := evalKidsB I st rest
    let inc2 := kids.foldl (fun i p => leafStepF feas σ i p.1) { inc with nodes := inc.nodes + 1 }
    (candsF L inc2.v kids).foldl (kidStepF I L prune (dfsF I L maxNodes stop feas prune fuel) rest σ st) inc2

/-- The search over the schedules within `K` changes of `ref`, from the seeds within the limit. -/
def solveNearCore (I : Inst) (ref : List EStep) (K : Nat) (seeds : List (List EStep)) (L : Option Int)
    (maxNodes : Nat) (stop : Nat → Bool := fun _ => false) : Inc :=
  let feas := fun σ => decide (changesN ref σ ≤ K)
  let prune := fun σ => decide (K < changesLB ref σ)
  let v0 := if feas [] then fN I [] else lowV I
  let inc0 : Inc := ⟨v0, [], 0, true, {}, v0⟩
  let inc := seeds.foldl (fun inc s =>
    if validB I I.usable s && feas s && decide (inc.v < fN I s) then { inc with v := fN I s, sched := s }
    else inc) inc0
  let L' := L.getD inc.v
  dfsF I L' maxNodes stop feas prune I.usable.length I.usable [] (stOf I []) (exactBT I (stOf I []) I.usable) inc

/-- The verified change-limited optimizer: `solveNearCore` on the instance with its tables. -/
def solveNear (I : Inst) (ref : List EStep) (K : Nat) (seeds : List (List EStep)) (L : Option Int)
    (maxNodes : Nat) (stop : Nat → Bool := fun _ => false) : Inc :=
  solveNearCore (withTab I) ref K seeds L maxNodes stop

end FirstVerdict.Exec
