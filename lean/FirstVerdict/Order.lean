import FirstVerdict.Model

/-!
# FirstVerdict, part 2: order independence, the transposition table, the node bound

See `FirstVerdict.lean` for the statements in words.
-/

namespace FirstVerdict

set_option linter.unusedSimpArgs false

variable {Tool Task : Type}

/-- Every step takes a nonnegative time. -/
def NonnegCost (xs : List Act) : Prop := ∀ x ∈ xs, 0 ≤ x.cost

theorem acts_nonneg {M : Model Tool Task} {k : Task} {σ : List (Step Tool)}
    (hT : ∀ t, 0 ≤ (M t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap) : NonnegCost (acts M k σ) := by
  intro x hx
  simp only [acts, List.mem_map] at hx
  obtain ⟨s, hs, rfl⟩ := hx
  exact le_min (hT _) (hC s hs)

/-! ## Composition -/

theorem runS_append (B el : ℚ) (xs ys : List Act) :
    runS B el (xs ++ ys) =
      match runS B el xs with
      | .run e => runS B e ys
      | o => o := by
  induction xs generalizing el with
  | nil =>
    by_cases h : el < B
    · simp [runS, h]
    · simp [runS, h, runS_of_ge (not_lt.mp h)]
  | cons x xs ih =>
    by_cases h : el < B
    · by_cases hx : x.ok = true ∧ el + x.cost ≤ B
      · simp [runS, h, hx]
      · simp only [List.cons_append, runS, h, ite_true, hx, ite_false]
        exact ih _
    · simp [runS, h]

/-- The state "running with elapsed time `e`" is determined by the set of steps: no step was
`ok`, and the times add up to `e < B`. -/
theorem runS_run_iff {B el e : ℚ} {xs : List Act} (hc : NonnegCost xs) :
    runS B el xs = .run e ↔
      (∀ x ∈ xs, x.ok = false) ∧ el + (xs.map Act.cost).sum < B ∧ e = el + (xs.map Act.cost).sum := by
  induction xs generalizing el with
  | nil =>
    by_cases h : el < B
    · simp only [runS, h, ite_true, Out.run.injEq, List.map_nil, List.sum_nil, add_zero]
      constructor
      · rintro rfl; simp
      · rintro ⟨-, -, rfl⟩; rfl
    · simp [runS, h]
  | cons x xs ih =>
    have hx0 : 0 ≤ x.cost := hc x (by simp)
    have hcs : NonnegCost xs := fun y hy => hc y (by simp [hy])
    have hs0 : 0 ≤ (xs.map Act.cost).sum := List.sum_nonneg (by
      intro c hc'; simp only [List.mem_map] at hc'; obtain ⟨y, hy, rfl⟩ := hc'; exact hcs y hy)
    simp only [runS, List.mem_cons, forall_eq_or_imp, List.map_cons, List.sum_cons]
    by_cases h : el < B
    · simp only [h, ite_true]
      by_cases hx : x.ok = true ∧ el + x.cost ≤ B
      · simp only [hx, and_self, ite_true, reduceCtorEq, false_iff]
        rintro ⟨⟨h1, _⟩, _⟩
        exact h1.elim
      · simp only [hx, ite_false]
        rw [ih hcs]
        constructor
        · rintro ⟨h1, h2, h3⟩
          refine ⟨⟨?_, h1⟩, by linarith, by rw [h3]; ring⟩
          by_contra hok
          have : x.ok = true := by simpa using hok
          exact hx ⟨this, by linarith⟩
        · rintro ⟨⟨h0, h1⟩, h2, h3⟩
          exact ⟨h1, by linarith, by rw [h3]; ring⟩
    · simp only [h, ite_false, reduceCtorEq, false_iff]
      rintro ⟨_, h2, _⟩
      exact h (by linarith)

/-- **Order independence of the state.** If two step lists are permutations of each other, the
task is running with elapsed time `e` after one iff it is after the other. -/
theorem runS_run_perm {B el e : ℚ} {xs ys : List Act} (hp : xs.Perm ys) (hc : NonnegCost xs) :
    runS B el xs = .run e ↔ runS B el ys = .run e := by
  have hc' : NonnegCost ys := fun y hy => hc y (hp.symm.subset hy)
  rw [runS_run_iff hc, runS_run_iff hc', (hp.map Act.cost).sum_eq]
  constructor
  · rintro ⟨h1, h2⟩; exact ⟨fun x hx => h1 x (hp.symm.subset hx), h2⟩
  · rintro ⟨h1, h2⟩; exact ⟨fun x hx => h1 x (hp.subset hx), h2⟩

/-- What the rest `ys` adds after `xs` (from elapsed time 0). -/
def future (B : ℚ) (xs ys : List Act) : ℚ :=
  match runS B 0 xs with
  | .run e => score B e ys
  | _ => 0

theorem score_append (B : ℚ) (xs ys : List Act) :
    score B 0 (xs ++ ys) = score B 0 xs + future B xs ys := by
  unfold score future
  rw [runS_append]
  cases runS B 0 xs <;> simp [Out.pts, Out.ptsD, score]

theorem future_perm {B : ℚ} {xs xs' : List Act} (hp : xs.Perm xs') (hc : NonnegCost xs)
    (ys : List Act) : future B xs ys = future B xs' ys := by
  unfold future
  cases h : runS B 0 xs with
  | run e =>
    rw [(runS_run_perm hp hc).1 h]
  | dec s =>
    cases h' : runS B 0 xs' with
    | run e => rw [← runS_run_perm hp hc] at h'; simp [h] at h'
    | _ => rfl
  | out =>
    cases h' : runS B 0 xs' with
    | run e => rw [← runS_run_perm hp hc] at h'; simp [h] at h'
    | _ => rfl

/-- The gain of appending one step: a function of the *set* of earlier steps (`gain_perm`). -/
def gain (B : ℚ) (xs : List Act) (x : Act) : ℚ :=
  if (∀ y ∈ xs, y.ok = false) ∧ (xs.map Act.cost).sum < B ∧ x.ok = true ∧
      (xs.map Act.cost).sum + x.cost ≤ B then x.score else 0

theorem score_snoc {B : ℚ} {xs : List Act} (hc : NonnegCost xs) (x : Act) :
    score B 0 (xs ++ [x]) = score B 0 xs + gain B xs x := by
  rw [score_append]
  congr 1
  unfold future gain
  cases h : runS B 0 xs with
  | run e =>
    obtain ⟨h1, h2, h3⟩ := (runS_run_iff hc).1 h
    simp only [zero_add] at h2 h3
    subst h3
    by_cases hx : x.ok = true ∧ (xs.map Act.cost).sum + x.cost ≤ B
    · rw [if_pos ⟨h1, h2, hx.1, hx.2⟩]
      simp [score, runS, h2, hx, Out.pts, Out.ptsD]
    · have : ¬ ((∀ y ∈ xs, y.ok = false) ∧ (xs.map Act.cost).sum < B ∧ x.ok = true ∧
          (xs.map Act.cost).sum + x.cost ≤ B) := fun h' => hx ⟨h'.2.2.1, h'.2.2.2⟩
      rw [if_neg this]
      simp only [score, runS, h2, ite_true, hx, ite_false]
      by_cases h4 : (xs.map Act.cost).sum + x.cost < B
      · simp [runS, h4, Out.pts, Out.ptsD]
      · simp [runS, h4, Out.pts, Out.ptsD]
  | dec s =>
    have : ¬ ((∀ y ∈ xs, y.ok = false) ∧ (xs.map Act.cost).sum < B ∧ x.ok = true ∧
        (xs.map Act.cost).sum + x.cost ≤ B) := by
      rintro ⟨h1, h2, -⟩
      have := (runS_run_iff (el := 0) (B := B) (e := (xs.map Act.cost).sum) hc).2
        ⟨h1, by simpa using h2, by simp⟩
      rw [h] at this; exact Out.noConfusion this
    rw [if_neg this]
  | out =>
    have : ¬ ((∀ y ∈ xs, y.ok = false) ∧ (xs.map Act.cost).sum < B ∧ x.ok = true ∧
        (xs.map Act.cost).sum + x.cost ≤ B) := by
      rintro ⟨h1, h2, -⟩
      have := (runS_run_iff (el := 0) (B := B) (e := (xs.map Act.cost).sum) hc).2
        ⟨h1, by simpa using h2, by simp⟩
      rw [h] at this; exact Out.noConfusion this
    rw [if_neg this]

theorem gain_perm {B : ℚ} {xs ys : List Act} (hp : xs.Perm ys) (x : Act) :
    gain B xs x = gain B ys x := by
  unfold gain
  rw [(hp.map Act.cost).sum_eq]
  congr 1
  apply propext
  constructor
  · rintro ⟨h1, h2⟩; exact ⟨fun y hy => h1 y (hp.symm.subset hy), h2⟩
  · rintro ⟨h1, h2⟩; exact ⟨fun y hy => h1 y (hp.subset hy), h2⟩

/-! ## Schedule level -/

variable {B : ℚ} {tasks : List Task}

theorem acts_append (M : Model Tool Task) (k : Task) (σ τ : List (Step Tool)) :
    acts M k (σ ++ τ) = acts M k σ ++ acts M k τ := by simp [acts]

theorem acts_perm (M : Model Tool Task) (k : Task) {σ σ' : List (Step Tool)} (hp : σ.Perm σ') :
    (acts M k σ).Perm (acts M k σ') := hp.map _

/-- A schedule's value is the sum of the gains of its steps, each a function of the set of the
steps before it and of the step itself: the search is a longest path over step sets. -/
theorem value_snoc (M : Model Tool Task) (σ : List (Step Tool)) (s : Step Tool)
    (hT : ∀ t k, 0 ≤ (M t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap) :
    value B tasks M (σ ++ [s]) =
      value B tasks M σ + (tasks.map fun k => gain B (acts M k σ) (act (M s.tool k) s.cap s.acc)).sum := by
  unfold value
  rw [← List.sum_map_add]
  congr 1
  apply List.map_congr_left
  intro k _
  rw [acts_append]
  exact score_snoc (acts_nonneg (hT · k) hC) _

theorem value_snoc_gain_perm (M : Model Tool Task) {σ σ' : List (Step Tool)} (hp : σ.Perm σ')
    (s : Step Tool) :
    (tasks.map fun k => gain B (acts M k σ) (act (M s.tool k) s.cap s.acc)).sum =
      (tasks.map fun k => gain B (acts M k σ') (act (M s.tool k) s.cap s.acc)).sum := by
  congr 1
  apply List.map_congr_left
  intro k _
  exact gain_perm (acts_perm M k hp) _

/-- The future of a prefix: what `τ` adds after `σ`, task by task. -/
def futureV (B : ℚ) (tasks : List Task) (M : Model Tool Task) (σ τ : List (Step Tool)) : ℚ :=
  (tasks.map fun k => future B (acts M k σ) (acts M k τ)).sum

theorem value_append (M : Model Tool Task) (σ τ : List (Step Tool)) :
    value B tasks M (σ ++ τ) = value B tasks M σ + futureV B tasks M σ τ := by
  unfold value futureV
  rw [← List.sum_map_add]
  congr 1
  apply List.map_congr_left
  intro k _
  rw [acts_append, score_append]

theorem futureV_perm (M : Model Tool Task) {σ σ' : List (Step Tool)} (hp : σ.Perm σ')
    (hT : ∀ t k, 0 ≤ (M t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap) (τ : List (Step Tool)) :
    futureV B tasks M σ τ = futureV B tasks M σ' τ := by
  unfold futureV
  congr 1
  apply List.map_congr_left
  intro k _
  exact future_perm (acts_perm M k hp) (acts_nonneg (hT · k) hC) _

/-- **Transposition-table cut** (`core.solve`, `fastcore.solve`: the key is the set of the steps,
and under a change limit also the order of the reference's tools (`core._tt_key`); cut when an
earlier entry `p` has `p ≥ g - eps` in every model). If `σ'` is a permutation of `σ` and in every
model `value σ' ≤ value σ + ε`, then every completion of `σ'` is worth at most `ε` more than the
same completion of `σ`, for the robust objective. -/
theorem tt_cut {n : ℕ} (Ms : Fin (n + 1) → Model Tool Task) {σ σ' : List (Step Tool)}
    (hp : σ.Perm σ') (hT : ∀ m t k, 0 ≤ (Ms m t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap) {ε : ℚ}
    (hle : ∀ m, value B tasks (Ms m) σ' ≤ value B tasks (Ms m) σ + ε) (τ : List (Step Tool)) :
    rvalue B tasks Ms (σ' ++ τ) ≤ rvalue B tasks Ms (σ ++ τ) + ε := by
  unfold rvalue
  rw [← sub_le_iff_le_add, Finset.le_inf'_iff]
  intro m _
  rw [sub_le_iff_le_add]
  refine le_trans (Finset.inf'_le _ (Finset.mem_univ m)) ?_
  rw [value_append, value_append, ← futureV_perm (Ms m) hp (hT m) hC τ]
  linarith [hle m]

/-! ## The node bound -/

theorem runS_dec_mem {el s : ℚ} {xs : List Act} (hc : NonnegCost xs) (h : runS B el xs = .dec s) :
    ∃ x ∈ xs, x.ok = true ∧ el + x.cost ≤ B ∧ x.score = s := by
  induction xs generalizing el with
  | nil => by_cases h' : el < B <;> simp [runS, h'] at h
  | cons x xs ih =>
    have hx0 : 0 ≤ x.cost := hc x (by simp)
    by_cases h1 : el < B
    · by_cases hx : x.ok = true ∧ el + x.cost ≤ B
      · simp only [runS, h1, ite_true, hx, and_self, Out.dec.injEq] at h
        exact ⟨x, by simp, hx.1, hx.2, h⟩
      · simp only [runS, h1, ite_true, hx, ite_false] at h
        obtain ⟨y, hy, h2, h3, h4⟩ := ih (fun y hy => hc y (by simp [hy])) h
        exact ⟨y, by simp [hy], h2, by linarith, h4⟩
    · simp [runS, h1] at h

/-- Positive score of tool `t` on task `k` that can still be delivered from elapsed time `el`
(the code's `P[m][b]` with `E + el <= B`; `U t` = union of the tool's accepted-verdict options). -/
def pos (B : ℚ) (M : Model Tool Task) (U : Tool → Acc) (t : Tool) (k : Task) (el : ℚ) : ℚ :=
  if (U t).accepts (M t k).verdict = true ∧ el + (M t k).time ≤ B ∧ 0 < (M t k).score then
    (M t k).score else 0

/-- `core._ub` on one task: the best such score over the remaining tools, and 0. -/
def ubTask (B : ℚ) (M : Model Tool Task) (U : Tool → Acc) (rest : List Tool) (k : Task)
    (el : ℚ) : ℚ :=
  (rest.map fun t => pos B M U t k el).foldr max 0

theorem ubTask_nonneg (M : Model Tool Task) (U : Tool → Acc) (rest : List Tool) (k : Task)
    (el : ℚ) : 0 ≤ ubTask B M U rest k el := by
  unfold ubTask
  induction rest with
  | nil => simp
  | cons t r ih => simp only [List.map_cons, List.foldr_cons]; exact le_max_of_le_right ih

theorem le_ubTask (M : Model Tool Task) (U : Tool → Acc) {rest : List Tool} {t : Tool}
    (ht : t ∈ rest) (k : Task) (el : ℚ) : pos B M U t k el ≤ ubTask B M U rest k el := by
  unfold ubTask
  induction rest with
  | nil => simp at ht
  | cons t' r ih =>
    simp only [List.map_cons, List.foldr_cons]
    rcases List.mem_cons.1 ht with rfl | h
    · exact le_max_left _ _
    · exact le_max_of_le_right (ih h)

/-- Steps that use only tools of `rest`, with accepted verdicts within the tool's options. -/
def Within (U : Tool → Acc) (rest : List Tool) (τ : List (Step Tool)) : Prop :=
  ∀ s ∈ τ, s.tool ∈ rest ∧ s.acc.Sub (U s.tool)

theorem score_le_ubTask (M : Model Tool Task) (U : Tool → Acc) {rest : List Tool}
    {τ : List (Step Tool)} (hW : Within U rest τ) (k : Task) {el : ℚ}
    (hT : ∀ t, 0 ≤ (M t k).time) (hC : ∀ s ∈ τ, 0 ≤ s.cap) :
    score B el (acts M k τ) ≤ ubTask B M U rest k el := by
  unfold score
  cases h : runS B el (acts M k τ) with
  | run e => simp [Out.pts, Out.ptsD, ubTask_nonneg]
  | out => simp [Out.pts, Out.ptsD, ubTask_nonneg]
  | dec v =>
    simp only [Out.pts, Out.ptsD]
    obtain ⟨x, hx, h1, h2, h3⟩ := runS_dec_mem (acts_nonneg hT hC) h
    simp only [acts, List.mem_map] at hx
    obtain ⟨s, hs, rfl⟩ := hx
    have hok := (act_ok_iff _ _ _).1 h1
    rw [act_cost_of_ok h1] at h2
    by_cases hv : 0 < v
    · refine le_trans (le_of_eq ?_) (le_ubTask M U (hW s hs).1 k el)
      have hsc : (M s.tool k).score = v := h3
      have hU : (U s.tool).accepts (M s.tool k).verdict = true := (hW s hs).2 _ hok.1
      simp [pos, hU, h2, hsc, hv]
    · exact le_trans (not_lt.mp hv) (ubTask_nonneg M U rest k el)

/-- The bound of a node with prefix `σ` in one model (`core._ub` summed over the alive tasks). -/
def nodeUB (B : ℚ) (tasks : List Task) (M : Model Tool Task) (U : Tool → Acc) (rest : List Tool)
    (σ : List (Step Tool)) : ℚ :=
  (tasks.map fun k =>
    match runS B 0 (acts M k σ) with
    | .run e => ubTask B M U rest k e
    | _ => 0).sum

/-- **Admissibility of the inner bound**, one model: every completion `τ` of the prefix `σ` that
uses only tools of `rest` (with verdicts within their options) is worth at most
`value σ + nodeUB σ`. -/
theorem bound_admissible (M : Model Tool Task) (U : Tool → Acc) {rest : List Tool}
    (σ τ : List (Step Tool)) (hW : Within U rest τ) (hT : ∀ t k, 0 ≤ (M t k).time)
    (hC : ∀ s ∈ τ, 0 ≤ s.cap) :
    value B tasks M (σ ++ τ) ≤ value B tasks M σ + nodeUB B tasks M U rest σ := by
  rw [value_append]
  simp only [add_le_add_iff_left, futureV, nodeUB]
  apply List.sum_le_sum
  intro k _
  unfold future
  cases runS B 0 (acts M k σ) with
  | run e => exact score_le_ubTask M U hW k (hT · k) hC
  | dec s => exact le_refl _
  | out => exact le_refl _

/-- **Admissibility of the inner bound**, robust objective (`bnds = (g + gains + ubs).min(0)`). -/
theorem bound_admissible_robust {n : ℕ} (Ms : Fin (n + 1) → Model Tool Task) (U : Tool → Acc)
    {rest : List Tool} (σ τ : List (Step Tool)) (hW : Within U rest τ)
    (hT : ∀ m t k, 0 ≤ (Ms m t k).time) (hC : ∀ s ∈ τ, 0 ≤ s.cap) :
    rvalue B tasks Ms (σ ++ τ) ≤
      Finset.univ.inf' Finset.univ_nonempty
        (fun m => value B tasks (Ms m) σ + nodeUB B tasks (Ms m) U rest σ) := by
  unfold rvalue
  rw [Finset.le_inf'_iff]
  intro m _
  exact le_trans (Finset.inf'_le _ (Finset.mem_univ m)) (bound_admissible (Ms m) U σ τ hW (hT m) hC)

/-- **Relevance** (`fastcore`: a node keeps only tasks where a remaining tool can still decide
with a nonzero score): on such a task the future of the run is 0. -/
theorem score_eq_zero_of_irrelevant (M : Model Tool Task) (U : Tool → Acc) {rest : List Tool}
    {τ : List (Step Tool)} (hW : Within U rest τ) (k : Task) {el : ℚ}
    (hT : ∀ t, 0 ≤ (M t k).time) (hC : ∀ s ∈ τ, 0 ≤ s.cap)
    (hirr : ∀ t ∈ rest, (U t).accepts (M t k).verdict = true → el + (M t k).time ≤ B →
      (M t k).score = 0) :
    score B el (acts M k τ) = 0 := by
  unfold score
  cases h : runS B el (acts M k τ) with
  | run e => rfl
  | out => rfl
  | dec v =>
    simp only [Out.pts, Out.ptsD]
    obtain ⟨x, hx, h1, h2, h3⟩ := runS_dec_mem (acts_nonneg hT hC) h
    simp only [acts, List.mem_map] at hx
    obtain ⟨s, hs, rfl⟩ := hx
    have hok := (act_ok_iff _ _ _).1 h1
    rw [act_cost_of_ok h1] at h2
    rw [← h3]
    exact hirr s.tool (hW s hs).1 ((hW s hs).2 _ hok.1) h2

end FirstVerdict
