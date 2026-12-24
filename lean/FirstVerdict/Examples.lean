import FirstVerdict.Weaken

/-!
# FirstVerdict, part 4: candidate caps, enumeration, and the counterexamples

All concrete instances are checked by kernel evaluation (`decide +kernel`, no extra axiom).
See `FirstVerdict.lean` for the statements in words.
-/

namespace FirstVerdict

set_option linter.unusedSimpArgs false

variable {Tool Task : Type}

/-! ## Candidate caps -/

/-- The candidate cap of an answer at time `e` with exact rounding: `max(min_cap, ⌈e⌉)`, or
uncapped (`B`) when that is at least `B - 1` (`core.caps_expressible`). -/
def candCap (B minCap : ℤ) (e : ℚ) : ℚ :=
  if B - 1 ≤ max minCap ⌈e⌉ then (B : ℚ) else ((max minCap ⌈e⌉ : ℤ) : ℚ)

/-- A variant that rounds with a tolerance, `max(min_cap, ⌈e - 10⁻⁹⌉)`, uncapped from `B - 1`. It
does not cover the answers (`candCapPy_not_cover`). -/
def candCapPy (B minCap : ℤ) (e : ℚ) : ℚ :=
  if B - 1 ≤ max minCap ⌈e - 1 / 10 ^ 9⌉ then (B : ℚ) else ((max minCap ⌈e - 1 / 10 ^ 9⌉ : ℤ) : ℚ)

/-- **Candidate caps cover** every expressible cap (an integer in `[minCap, B-2]`, or `B`): an answer
at `e ≤ c` (and `e ≤ B`) has its candidate cap between `e` and `c`. -/
theorem candCap_cover {B minCap c : ℤ} {e : ℚ} (he : e ≤ c) (hmin : minCap ≤ c)
    (hc : c ≤ B - 2 ∨ c = B) (heB : e ≤ B) :
    e ≤ candCap B minCap e ∧ candCap B minCap e ≤ c := by
  have hce : ⌈e⌉ ≤ c := Int.ceil_le.mpr he
  have hm : max minCap ⌈e⌉ ≤ c := max_le hmin hce
  unfold candCap
  split_ifs with h
  · have : c = B := by rcases hc with hc | hc; · omega
                       · exact hc
    subst this
    exact ⟨heB, le_refl _⟩
  · refine ⟨le_trans (Int.le_ceil e) (by exact_mod_cast le_max_right minCap ⌈e⌉), by exact_mod_cast hm⟩

/-- The tolerance breaks the first half of `candCap_cover`: an answer at `100 + 1/(2·10⁹)` gets the
candidate cap 100, below its own time. The Python code therefore rounds whole ticks up exactly
(`core._cap_of_ticks`). -/
theorem candCapPy_not_cover : candCapPy 870 15 (100 + 1 / (2 * 10 ^ 9)) < 100 + 1 / (2 * 10 ^ 9) := by
  decide +kernel

/-! ## The cap theorem -/

/-- Lowering each step's cap by a map `low` (`none`: drop the step) that keeps every accepted
answer within the old cap, in every model, is a weakening in every model. -/
theorem schedWeak_low {n : ℕ} {Ms : Fin (n + 1) → Model Tool Task} {tasks : List Task}
    (low : Step Tool → Option ℚ) :
    ∀ (σ : List (Step Tool)), (∀ s ∈ σ, 0 ≤ s.cap) →
      (∀ s ∈ σ, ∀ c', low s = some c' → 0 ≤ c' ∧ c' ≤ s.cap ∧ ∀ m, ∀ k ∈ tasks,
        s.acc.accepts (Ms m s.tool k).verdict = true → (Ms m s.tool k).time ≤ s.cap →
        (Ms m s.tool k).time ≤ c') →
      (∀ s ∈ σ, low s = none → ∀ m, ∀ k ∈ tasks,
        ¬ (s.acc.accepts (Ms m s.tool k).verdict = true ∧ (Ms m s.tool k).time ≤ s.cap)) →
      ∀ m, SchedWeak (Ms m) tasks σ (σ.filterMap fun s => (low s).map fun c' => ⟨s.tool, c', s.acc⟩)
  | [], _, _, _, m => .nil
  | s :: σ, hC, hsome, hnone, m => by
    have ih := schedWeak_low low σ (fun s' h => hC s' (by simp [h]))
      (fun s' h => hsome s' (by simp [h])) (fun s' h => hnone s' (by simp [h])) m
    cases hl : low s with
    | none =>
      rw [List.filterMap_cons_none (by simp [hl])]
      refine .drop (hC s (by simp)) (fun k hk h1 => ?_) ih
      exact absurd ((act_ok_iff _ _ _).1 h1) (hnone s (by simp) hl m k hk)
    | some c' =>
      rw [List.filterMap_cons_some (b := ⟨s.tool, c', s.acc⟩) (by simp [hl])]
      obtain ⟨h0, hle, hcov⟩ := hsome s (by simp) c' hl
      exact .lower rfl rfl h0 hle (fun k hk h1 h2 => hcov m k hk h1 h2) ih

/-- **Cap theorem (true form), robust objective.** For every schedule `σ` and every lowering map
as above, the lowered schedule `σ'` (same tools and verdicts, caps lowered or the step dropped)
satisfies `rvalue σ ≤ rvalue σ' + W`, `W` any bound on the code's `burn_bound` terms. With
`low s` = the largest candidate cap `candCap (time)` over the accepted answers within `s.cap`
(`candCap_cover` shows each lies between the answer time and an expressible cap), `σ'` uses only
candidate caps: the optimum over all expressible caps exceeds the optimum over the candidate caps
by at most `W`. -/
theorem cap_theorem {B : ℚ} {n : ℕ} {Ms : Fin (n + 1) → Model Tool Task} {tasks : List Task}
    {U : Tool → Acc} {S : List Tool} (σ : List (Step Tool)) (hW : Within U S σ)
    (hT : ∀ m t k, 0 ≤ (Ms m t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap) (low : Step Tool → Option ℚ)
    (hsome : ∀ s ∈ σ, ∀ c', low s = some c' → 0 ≤ c' ∧ c' ≤ s.cap ∧ ∀ m, ∀ k ∈ tasks,
        s.acc.accepts (Ms m s.tool k).verdict = true → (Ms m s.tool k).time ≤ s.cap →
        (Ms m s.tool k).time ≤ c')
    (hnone : ∀ s ∈ σ, low s = none → ∀ m, ∀ k ∈ tasks,
        ¬ (s.acc.accepts (Ms m s.tool k).verdict = true ∧ (Ms m s.tool k).time ≤ s.cap))
    {W : ℚ} (hWm : ∀ m, -(tasks.map fun k => burnTask B (Ms m) U S k).sum ≤ W) :
    rvalue B tasks Ms σ ≤
      rvalue B tasks Ms (σ.filterMap fun s => (low s).map fun c' => ⟨s.tool, c', s.acc⟩) + W := by
  refine rvalue_weak_burn (schedWeak_low low σ hC hsome hnone) ?_ hT hWm
  intro s' hs'
  simp only [List.mem_filterMap, Option.map_eq_some_iff] at hs'
  obtain ⟨s, hs, c', _, rfl⟩ := hs'
  exact hW s hs

/-! ## Enumeration of schedules over finite cap sets -/

/-- All schedules with tools from `avail` (each at most once), options `opts`, caps `caps`, of
length at most the fuel. -/
def allScheds [DecidableEq Tool] (opts : Tool → List Acc) (caps : Tool → List ℚ) :
    ℕ → List Tool → List (List (Step Tool))
  | 0, _ => [[]]
  | n + 1, avail => [] :: avail.flatMap fun t => (opts t).flatMap fun a => (caps t).flatMap fun c =>
      (allScheds opts caps n (avail.erase t)).map (⟨t, c, a⟩ :: ·)

theorem mem_allScheds [DecidableEq Tool] (opts : Tool → List Acc) (caps : Tool → List ℚ) :
    ∀ (n : ℕ) (avail : List Tool) (σ : List (Step Tool)),
      (∀ s ∈ σ, s.tool ∈ avail ∧ s.acc ∈ opts s.tool ∧ s.cap ∈ caps s.tool) →
      (σ.map Step.tool).Nodup → σ.length ≤ n → σ ∈ allScheds opts caps n avail
  | 0, _, [], _, _, _ => by simp [allScheds]
  | _ + 1, _, [], _, _, _ => by simp [allScheds]
  | 0, _, _ :: _, _, _, hl => by simp at hl
  | n + 1, avail, s :: σ, h, hnd, hl => by
    simp only [allScheds, List.mem_cons, List.mem_flatMap, List.mem_map]
    right
    refine ⟨s.tool, (h s (by simp)).1, s.acc, (h s (by simp)).2.1, s.cap, (h s (by simp)).2.2, σ, ?_, rfl⟩
    simp only [List.map_cons, List.nodup_cons] at hnd
    refine mem_allScheds opts caps n _ σ (fun s' hs' => ⟨?_, (h s' (by simp [hs'])).2⟩) hnd.2
      (by simpa using hl)
    refine (List.mem_erase_of_ne ?_).2 (h s' (by simp [hs'])).1
    intro he; apply hnd.1; rw [← he]; exact List.mem_map_of_mem hs'

theorem le_foldr_max {l : List ℚ} {x : ℚ} (h : x ∈ l) : x ≤ l.foldr max 0 := by
  induction l with
  | nil => simp at h
  | cons y l ih =>
    simp only [List.foldr_cons]
    rcases List.mem_cons.1 h with rfl | h
    · exact le_max_left _ _
    · exact le_max_of_le_right (ih h)

/-- The optimum over the candidate caps, by enumeration. -/
def optC [DecidableEq Tool] (B : ℚ) (tasks : List Task) (M : Model Tool Task)
    (opts : Tool → List Acc) (caps : Tool → List ℚ) (S : List Tool) : ℚ :=
  ((allScheds opts caps S.length S).map (value B tasks M)).foldr max 0

theorem value_le_optC [DecidableEq Tool] {B : ℚ} {tasks : List Task} {M : Model Tool Task}
    {opts : Tool → List Acc} {caps : Tool → List ℚ} {S : List Tool} {σ : List (Step Tool)}
    (hV : Valid S opts σ) (hc : ∀ s ∈ σ, s.cap ∈ caps s.tool) :
    value B tasks M σ ≤ optC B tasks M opts caps S := by
  apply le_foldr_max
  apply List.mem_map_of_mem
  apply mem_allScheds
  · exact fun s hs => ⟨(hV.1 s hs).1, (hV.1 s hs).2.1, hc s hs⟩
  · exact hV.2
  · have := List.Nodup.length_le_of_subset hV.2 (l₂ := S) (fun t ht => by
      simp only [List.mem_map] at ht; obtain ⟨s, hs, rfl⟩ := ht; exact (hV.1 s hs).1)
    simpa using this

/-! ## Counterexamples -/

/-- Accept only `false`. -/
def FF : Acc := ⟨false, true⟩

inductive T2
  | a
  | z
  deriving DecidableEq, Repr

/-- An instance on which leaving out a tool without a positive accepted answer costs points
(`buggy_restriction`). Tool `a`: task 0 correct (+1) at 10 s, task 1 wrong (−16) at 1 s,
both `false`. Tool `z`: no answer on task 0, an unconfirmed correct `false` (0 points) at 1 s on
task 1. `z` has no positive accepted answer. -/
def bugM : Model T2 ℕ
  | .a, 0 => ⟨.ff, 10, 1⟩
  | .a, _ => ⟨.ff, 1, -16⟩
  | .z, 0 => ⟨.none, 1000, 0⟩
  | .z, _ => ⟨.ff, 1, 0⟩

def bugOpts : T2 → List Acc := fun _ => [FF]

/-- The unsound restriction: keep a tool only if it has a positive accepted-capable answer. -/
def buggyKeep (B : ℚ) (tasks : List ℕ) (M : Model T2 ℕ) (U : T2 → Acc) (t : T2) : Bool :=
  tasks.any fun k => (U t).accepts (M t k).verdict && decide ((M t k).time ≤ B) && decide (0 < (M t k).score)

theorem buggy_restrict_drops_z :
    [T2.a, T2.z].filter (buggyKeep 870 [0, 1] bugM fun _ => FF) = [T2.a] := by decide +kernel

theorem bug_with_z : value 870 [0, 1] bugM [⟨.z, 1, FF⟩, ⟨.a, 10, FF⟩] = 1 := by decide +kernel

theorem bug_without_z (σ : List (Step T2)) (hV : Valid [T2.a] bugOpts σ) :
    value 870 [0, 1] bugM σ ≤ 0 := by
  obtain ⟨hs, hnd⟩ := hV
  match σ, hs, hnd with
  | [], _, _ => decide +kernel
  | [⟨t, c, acc⟩], hs, _ =>
    have ht : t = .a := by simpa using (hs ⟨t, c, acc⟩ (by simp)).1
    have ha : acc = FF := by simpa [bugOpts] using (hs ⟨t, c, acc⟩ (by simp)).2.1
    subst ht ha
    simp only [value, acts, List.map_cons, List.map_nil, act, bugM, FF, Acc.accepts, score, runS,
      Out.pts, Out.ptsD, List.sum_cons, List.sum_nil]
    by_cases h10 : (10 : ℚ) ≤ c <;> by_cases h1 : (1 : ℚ) ≤ c <;> simp [h10, h1] <;> norm_num
    · exact absurd (le_trans (by norm_num) h10) h1
  | s₁ :: s₂ :: _, hs, hnd =>
    have h1 : s₁.tool = .a := by simpa using (hs s₁ (by simp)).1
    have h2 : s₂.tool = .a := by simpa using (hs s₂ (by simp)).1
    simp [h1, h2] at hnd

/-- **The buggy restriction is wrong**: dropping `z` (no positive accepted answer) lowers the optimum
from at least 1 to at most 0, over all caps. -/
theorem buggy_restriction :
    (∃ σ, Valid [T2.a, T2.z] bugOpts σ ∧ value 870 [0, 1] bugM σ = 1) ∧
    ∀ σ, Valid ([T2.a, T2.z].filter (buggyKeep 870 [0, 1] bugM fun _ => FF)) bugOpts σ →
      value 870 [0, 1] bugM σ ≤ 0 := by
  refine ⟨⟨[⟨.z, 1, FF⟩, ⟨.a, 10, FF⟩], ⟨?_, by decide⟩, bug_with_z⟩, ?_⟩
  · intro s hs; simp at hs; rcases hs with rfl | rfl <;> simp [bugOpts]
  · rw [buggy_restrict_drops_z]; exact bug_without_z

/-- Four tasks, two tools, both accepting only `false`. Tool `a`: a wrong `false` (−16) at 100 s on
task 0, a correct one (+2) at 100 s on task 1. Tool `z`: nothing on task 0, a `true` (not accepted)
at 5 s on task 1, a correct `false` (+1) at 20 s on task 2, a wrong `false` (−16) at 800 s on
task 3. -/
def capM : Model T2 ℕ
  | .z, 0 => ⟨.none, 1000, 0⟩
  | .a, 0 => ⟨.ff, 100, -16⟩
  | .z, 1 => ⟨.tt, 5, 1⟩
  | .a, 1 => ⟨.ff, 100, 2⟩
  | .z, 2 => ⟨.ff, 20, 1⟩
  | .a, 2 => ⟨.none, 1000, 0⟩
  | .z, _ => ⟨.ff, 800, -16⟩
  | .a, _ => ⟨.none, 1000, 0⟩

/-- Candidate caps as `core.Instance.caps` builds them: the accepted-capable answer times and the
budget: 20, 800, 870 for `z` and 100, 870 for `a`. -/
def capCands : T2 → List ℚ
  | .z => [20, 800, 870]
  | .a => [100, 870]

theorem cx1 : value 870 [0, 1, 2, 3] capM [⟨.z, 780, FF⟩, ⟨.a, 870, FF⟩] = 3 := by decide +kernel
theorem cx2 : optC 870 [0, 1, 2, 3] capM bugOpts capCands [T2.z, T2.a] = 1 := by decide +kernel
theorem cx3 :
    -(([0, 1, 2, 3] : List ℕ).map fun k => burnTask 870 capM (fun _ => FF) [T2.z, T2.a] k).sum = 32 := by
  decide +kernel

/-- **The unqualified cap claim is false**: with `z` capped at 780 s (between its answer times 20 and
800) the schedule `z, a` is worth 3: on task 0 `z` uses up 780 s, so `a`'s wrong answer comes after
the budget, and task 3's wrong answer of `z` is not reached; every schedule over the candidate caps
is worth at most 1. The gap 2 is within the bound `-Σ_k burnTask = 32` of `value_weak_burn`. -/
theorem cap_counterexample :
    value 870 [0, 1, 2, 3] capM [⟨.z, 780, FF⟩, ⟨.a, 870, FF⟩] = 3 ∧
    optC 870 [0, 1, 2, 3] capM bugOpts capCands [T2.z, T2.a] = 1 ∧
    -(([0, 1, 2, 3] : List ℕ).map fun k => burnTask 870 capM (fun _ => FF) [T2.z, T2.a] k).sum = 32 :=
  ⟨cx1, cx2, cx3⟩

theorem cap_counterexample_all (σ : List (Step T2)) (hV : Valid [T2.z, T2.a] bugOpts σ)
    (hc : ∀ s ∈ σ, s.cap ∈ capCands s.tool) : value 870 [0, 1, 2, 3] capM σ ≤ 1 :=
  cap_counterexample.2.1 ▸ value_le_optC hV hc

/-- **The oracle of the outer search needs a slowest model.** Two models with swapped times: the
schedule `[a]` scores 1 in both, but no answer fits the budget in *every* model, so the oracle
(`oracleAll`) is 0. -/
def orM : Fin 2 → Model T2 ℕ
  | 0, _, 0 => ⟨.ff, 1, 1⟩
  | 0, _, _ => ⟨.ff, 100, 1⟩
  | 1, _, 0 => ⟨.ff, 100, 1⟩
  | 1, _, _ => ⟨.ff, 1, 1⟩

theorem oracle_all_needs_slowest :
    rvalue 10 [0, 1] orM [⟨.a, 10, FF⟩] = 1 ∧ oracleAll 10 orM (fun _ => FF) [T2.a] [0, 1] = 0 := by
  decide +kernel

/-- **The value depends on the order** (only the state of a running task does not): two answers
on one task, the first one decides. -/
def ordM : Model T2 ℕ
  | .a, _ => ⟨.ff, 1, 1⟩
  | .z, _ => ⟨.ff, 1, 2⟩

theorem value_order_dependent :
    value 870 [0] ordM [⟨.a, 870, FF⟩, ⟨.z, 870, FF⟩] = 1 ∧
    value 870 [0] ordM [⟨.z, 870, FF⟩, ⟨.a, 870, FF⟩] = 2 := by decide +kernel

end FirstVerdict
