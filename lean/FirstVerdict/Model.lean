import Mathlib.Data.Rat.Floor
import Mathlib.Algebra.Order.BigOperators.Group.List
import Mathlib.Algebra.Order.BigOperators.Group.Finset
import Mathlib.Data.List.Perm.Basic

/-!
# FirstVerdict, part 1: the model

See `FirstVerdict.lean` for the statements in words. This file holds the definitions:
rows, steps, the per-task run `runS` (recursive form, used in the proofs), the line-by-line
transcription `pyEval` of `fvlib.evaluate` / `core.evaluate`, and the proof `pyEval_eq` that both
give the same points on every task.
-/

namespace FirstVerdict

/-- A pre-run verdict. `none` (no definite answer) is never accepted. -/
inductive Verdict
  | tt
  | ff
  | none
  deriving DecidableEq, Repr

/-- One pre-run row of a tool on a task in one time model: verdict, time `1 + slack * cpu`
(the code's `inf` is encoded by any time above every cap and above `B`), and score. -/
structure Row where
  verdict : Verdict
  time : ℚ
  score : ℚ
  deriving DecidableEq, Repr

/-- A set of accepted verdicts. -/
structure Acc where
  tt : Bool
  ff : Bool
  deriving DecidableEq, Repr

def Acc.accepts (a : Acc) : Verdict → Bool
  | .tt => a.tt
  | .ff => a.ff
  | .none => false

/-- Inclusion of accepted sets. -/
def Acc.Sub (a b : Acc) : Prop := ∀ v, a.accepts v = true → b.accepts v = true

/-- A step of a schedule: tool, CPU cap, accepted verdicts. -/
structure Step (Tool : Type) where
  tool : Tool
  cap : ℚ
  acc : Acc
  deriving DecidableEq, Repr

/-- What a step does on one task: `ok` (an accepted verdict within the cap), the time it takes
(`min time cap`), and the score it delivers if it decides. -/
structure Act where
  ok : Bool
  cost : ℚ
  score : ℚ
  deriving DecidableEq, Repr

def act (r : Row) (cap : ℚ) (a : Acc) : Act :=
  ⟨a.accepts r.verdict && decide (r.time ≤ cap), min r.time cap, r.score⟩

/-- State of a task after some steps: still running with elapsed time `el`, decided with a score,
or out (budget used up, or an accepted answer that came after the budget). -/
inductive Out
  | run (el : ℚ)
  | dec (s : ℚ)
  | out
  deriving DecidableEq, Repr

/-- The run on one task under budget `B`, from elapsed time `el`. -/
def runS (B : ℚ) : ℚ → List Act → Out
  | el, [] => if el < B then .run el else .out
  | el, x :: xs =>
    if el < B then
      if x.ok = true ∧ el + x.cost ≤ B then .dec x.score else runS B (el + x.cost) xs
    else .out

/-- Points of a state (0 unless decided), or a default. -/
def Out.ptsD (d : ℚ) : Out → ℚ
  | .dec s => s
  | _ => d

def Out.pts (o : Out) : ℚ := o.ptsD 0

/-- Points on one task from elapsed time `el`. -/
def score (B el : ℚ) (xs : List Act) : ℚ := (runS B el xs).pts

/-- A time model: the row of every tool on every task. -/
abbrev Model (Tool Task : Type) := Tool → Task → Row

variable {Tool Task : Type}

def acts (M : Model Tool Task) (k : Task) (σ : List (Step Tool)) : List Act :=
  σ.map fun s => act (M s.tool k) s.cap s.acc

/-- The value of a schedule in one model: the sum over the tasks. -/
def value (B : ℚ) (tasks : List Task) (M : Model Tool Task) (σ : List (Step Tool)) : ℚ :=
  (tasks.map fun k => score B 0 (acts M k σ)).sum

/-- The robust objective: the minimum over the models `Ms 0, …, Ms n`. -/
def rvalue {n : ℕ} (B : ℚ) (tasks : List Task) (Ms : Fin (n + 1) → Model Tool Task)
    (σ : List (Step Tool)) : ℚ :=
  Finset.univ.inf' Finset.univ_nonempty fun m => value B tasks (Ms m) σ

/-! ## The code's arithmetic, transcribed

`fvlib.evaluate` (and `core.evaluate`) on one task, without the terms of the additive time model:
```
act = ~dec & (el < B)
ok  = act & isin(A[i], acc) & (e <= cap) & (el + e <= B)
pts[ok] = score; dec |= ok
el  = el + where(act & ~ok, minimum(e, cap), 0)
```
-/

structure PySt where
  el : ℚ
  dec : Bool
  pts : ℚ

def pyStep (B : ℚ) (r : Row) (s : Step Tool) (st : PySt) : PySt :=
  let a := !st.dec && decide (st.el < B)
  let ok := a && s.acc.accepts r.verdict && decide (r.time ≤ s.cap) && decide (st.el + r.time ≤ B)
  { el := st.el + (if (a && !ok) = true then min r.time s.cap else 0),
    dec := st.dec || ok,
    pts := if ok = true then r.score else st.pts }

def pyRun (B : ℚ) (M : Model Tool Task) (k : Task) : PySt → List (Step Tool) → PySt
  | st, [] => st
  | st, s :: σ => pyRun B M k (pyStep B (M s.tool k) s st) σ

def pyEval (B : ℚ) (M : Model Tool Task) (k : Task) (σ : List (Step Tool)) : ℚ :=
  (pyRun B M k ⟨0, false, 0⟩ σ).pts

def pyValue (B : ℚ) (tasks : List Task) (M : Model Tool Task) (σ : List (Step Tool)) : ℚ :=
  (tasks.map fun k => pyEval B M k σ).sum

/-! ## Basic facts -/

theorem runS_of_ge {B el : ℚ} (h : B ≤ el) (xs : List Act) : runS B el xs = .out := by
  cases xs <;> simp [runS, not_lt.mpr h]

theorem act_ok_iff (r : Row) (c : ℚ) (a : Acc) :
    (act r c a).ok = true ↔ a.accepts r.verdict = true ∧ r.time ≤ c := by
  simp [act]

theorem act_cost_of_ok {r : Row} {c : ℚ} {a : Acc} (h : (act r c a).ok = true) :
    (act r c a).cost = r.time := by
  rw [act_ok_iff] at h
  simp [act, min_eq_left h.2]

theorem pyRun_pts (B : ℚ) (M : Model Tool Task) (k : Task) :
    ∀ (σ : List (Step Tool)) (st : PySt),
      (pyRun B M k st σ).pts =
        if st.dec = false ∧ st.el < B then (runS B st.el (acts M k σ)).ptsD st.pts else st.pts
  | [], st => by
    by_cases h : st.dec = false ∧ st.el < B
    · simp [pyRun, acts, runS, h.2, Out.ptsD, h]
    · simp [pyRun, h]
  | s :: σ, st => by
    simp only [pyRun]
    rw [pyRun_pts B M k σ]
    by_cases hd : st.dec = true
    · simp [pyStep, hd]
    have hd' : st.dec = false := by simpa using hd
    by_cases hel : st.el < B
    · by_cases hok : (s.acc.accepts (M s.tool k).verdict = true ∧ (M s.tool k).time ≤ s.cap) ∧
          st.el + (M s.tool k).time ≤ B
      · have h1 : (act (M s.tool k) s.cap s.acc).ok = true := (act_ok_iff _ _ _).2 hok.1
        have h2 : st.el + (act (M s.tool k) s.cap s.acc).cost ≤ B := by
          rw [act_cost_of_ok h1]; exact hok.2
        simp [pyStep, hd', hel, hok.1.1, hok.1.2, hok.2, acts, runS, h1, h2, Out.ptsD, act]
      · have hnot : ¬ ((act (M s.tool k) s.cap s.acc).ok = true ∧
            st.el + (act (M s.tool k) s.cap s.acc).cost ≤ B) := by
          rintro ⟨h1, h2⟩
          exact hok ⟨(act_ok_iff _ _ _).1 h1, by rwa [act_cost_of_ok h1] at h2⟩
        have hok' : (s.acc.accepts (M s.tool k).verdict && decide ((M s.tool k).time ≤ s.cap) &&
            decide (st.el + (M s.tool k).time ≤ B)) = false := by
          simp only [Bool.and_eq_false_iff, decide_eq_false_iff_not, Bool.not_eq_true]
          by_contra hc
          push Not at hc
          apply hok
          obtain ⟨⟨h1, h2⟩, h3⟩ := hc
          refine ⟨⟨?_, ?_⟩, ?_⟩
          · cases h : s.acc.accepts (M s.tool k).verdict <;> simp_all
          · by_contra h; simp_all
          · by_contra h; simp_all
        have hrun : runS B st.el (acts M k (s :: σ)) =
            runS B (st.el + min (M s.tool k).time s.cap) (acts M k σ) := by
          simp only [acts, List.map_cons, runS, hel, ite_true]
          rw [if_neg hnot]; rfl
        rw [hrun]
        have hst : pyStep B (M s.tool k) s st =
            ⟨st.el + min (M s.tool k).time s.cap, false, st.pts⟩ := by
          simp only [pyStep, hd', hel, decide_true, Bool.not_false, Bool.true_and, hok']
          simp
        rw [hst]
        by_cases hel2 : st.el + min (M s.tool k).time s.cap < B
        · simp [hel2, hd', hel]
        · simp [hel2, runS_of_ge (not_lt.mp hel2), Out.ptsD, hel]
    · simp [pyStep, hel]

/-- The transcription of the code's evaluator gives the points of `runS` on every task. -/
theorem pyEval_eq (B : ℚ) (M : Model Tool Task) (k : Task) (σ : List (Step Tool)) :
    pyEval B M k σ = score B 0 (acts M k σ) := by
  unfold pyEval score
  rw [pyRun_pts]
  by_cases hB : (0 : ℚ) < B
  · simp [hB, Out.pts]
  · simp [hB, runS_of_ge (not_lt.mp hB), Out.pts, Out.ptsD]

theorem pyValue_eq (B : ℚ) (tasks : List Task) (M : Model Tool Task) (σ : List (Step Tool)) :
    pyValue B tasks M σ = value B tasks M σ := by
  simp [pyValue, value, pyEval_eq]

end FirstVerdict
