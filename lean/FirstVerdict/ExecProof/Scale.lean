import FirstVerdict.Examples
import FirstVerdict.Exec.Basic

/-!
# The integer evaluator is the rational model under the time scaling

With `u > 0` time units per second, the executable instance `I` is the rational model `modelQ I u m`
(times `time / u`, budget `B / u`, caps `cap / u`). `runN` is `runS` scaled (`runS_scale`), so the
integer evaluator `valueN` is `value` (`valueN_eq`) and the integer objective `fN` is `rvalue`
(`fN_eq`); the integer node bound is `nodeUB` (`nodeUBN_eq`), so its admissibility
(`bound_admissible`) carries over (`valueN_append_le`).
-/

namespace FirstVerdict.Exec

open FirstVerdict

def verdQ (v : ℕ) : Verdict := if v = 1 then .tt else if v = 2 then .ff else .none

def accQ (a : AccB) : Acc := ⟨a.1, a.2⟩

theorem accepts_q (a : AccB) (v : ℕ) : (accQ a).accepts (verdQ v) = accepts a v := by
  unfold verdQ accepts accQ
  by_cases h1 : v = 1
  · subst h1; simp [Acc.accepts]
  · by_cases h2 : v = 2
    · subst h2; simp [Acc.accepts]
    · simp [h1, h2, Acc.accepts]

variable (I : Inst) (u : ℕ)

/-- Model `m` of the instance as a rational model: times divided by `u`. -/
def modelQ (m : ℕ) : Model ℕ ℕ := fun t k => ⟨verdQ (I.verd m t k), (I.time m t k : ℚ) / u, I.score t k⟩

def stepQ (s : EStep) : Step ℕ := ⟨s.tool, (s.cap : ℚ) / u, accQ s.acc⟩

def actQ (x : ActN) : Act := ⟨x.ok, (x.cost : ℚ) / u, x.score⟩

def outQ : OutN → Out
  | .run e => .run ((e : ℚ) / u)
  | .dec s => .dec s
  | .out => .out

variable {u}

theorem lt_q (hu : 0 < u) {a b : ℕ} : (a : ℚ) / u < (b : ℚ) / u ↔ a < b := by
  rw [div_lt_div_iff_of_pos_right (by exact_mod_cast hu)]; exact_mod_cast Iff.rfl

theorem le_q (hu : 0 < u) {a b : ℕ} : (a : ℚ) / u ≤ (b : ℚ) / u ↔ a ≤ b := by
  rw [div_le_div_iff_of_pos_right (by exact_mod_cast hu)]; exact_mod_cast Iff.rfl

theorem add_q {a b : ℕ} : (a : ℚ) / u + (b : ℚ) / u = ((a + b : ℕ) : ℚ) / u := by
  push_cast; ring

/-- **Scaling**: the rational run of the scaled steps is the scaled integer run. -/
theorem runS_scale (hu : 0 < u) (B : ℕ) :
    ∀ (el : ℕ) (xs : List ActN),
      runS ((B : ℚ) / u) ((el : ℚ) / u) (xs.map (actQ u)) = outQ u (runN B el xs)
  | el, [] => by
    by_cases h : el < B
    · simp [runS, runN, h, lt_q hu, outQ]
    · simp [runS, runN, h, lt_q hu, outQ]
  | el, x :: xs => by
    have ih := runS_scale hu B (el + x.cost) xs
    by_cases h : el < B
    · by_cases h2 : x.ok = true ∧ el + x.cost ≤ B
      · have h2' : (actQ u x).ok = true ∧ (el : ℚ) / u + (actQ u x).cost ≤ (B : ℚ) / u := by
          refine ⟨h2.1, ?_⟩; simp only [actQ]; rw [add_q, le_q hu]; exact h2.2
        simp only [List.map_cons, runS, runN, (lt_q hu).2 h, h, ite_true, h2, h2', and_self]
        rfl
      · have h2' : ¬ ((actQ u x).ok = true ∧ (el : ℚ) / u + (actQ u x).cost ≤ (B : ℚ) / u) := by
          simp only [actQ]; rw [add_q, le_q hu]; exact h2
        simp only [List.map_cons, runS, runN, (lt_q hu).2 h, h, ite_true, h2, h2', ite_false]
        rw [← ih]; simp only [actQ]; rw [add_q]
    · simp [runS, runN, h, lt_q hu, outQ]

theorem pts_q (o : OutN) : (outQ u o).pts = (o.pts : ℚ) := by
  cases o <;> simp [outQ, Out.pts, Out.ptsD, OutN.pts]

theorem act_q (hu : 0 < u) (m k : ℕ) (s : EStep) :
    act (modelQ I u m s.tool k) (stepQ u s).cap (stepQ u s).acc = actQ u (actN I m k s) := by
  simp only [act, modelQ, stepQ, actQ, actN, accepts_q]
  congr 1
  · simp only [le_q hu]
  · rw [min_div_div_right (by positivity)]; push_cast; rfl

theorem acts_q (hu : 0 < u) (m k : ℕ) (σ : List EStep) :
    acts (modelQ I u m) k (σ.map (stepQ u)) = (actsN I m k σ).map (actQ u) := by
  simp only [acts, actsN, List.map_map]
  apply List.map_congr_left
  intro s _
  exact act_q I hu m k s

theorem cast_sum_map {α : Type} (l : List α) (f : α → ℤ) :
    (((l.map f).sum : ℤ) : ℚ) = (l.map fun a => (f a : ℚ)).sum := by
  induction l with
  | nil => simp
  | cons a l ih => simp [ih]

theorem runS_acts_q (hu : 0 < u) (m k : ℕ) (σ : List EStep) :
    runS ((I.B : ℚ) / u) 0 (acts (modelQ I u m) k (σ.map (stepQ u))) =
      outQ u (runN I.B 0 (actsN I m k σ)) := by
  rw [acts_q I hu, ← runS_scale hu I.B 0]; simp

/-- **The integer evaluator is the rational model**: `value` of the scaled schedule in the scaled
model is `valueN`. -/
theorem valueN_eq (hu : 0 < u) (m : ℕ) (σ : List EStep) :
    value ((I.B : ℚ) / u) (List.range I.nK) (modelQ I u m) (σ.map (stepQ u)) = (valueN I m σ : ℚ) := by
  simp only [value, valueN, score, runS_acts_q I hu, pts_q, cast_sum_map]

/-! ## The objective -/

theorem minL_le : ∀ {l : List ℤ} {x : ℤ}, x ∈ l → minL l ≤ x
  | [], _, h => by simp at h
  | [_], _, h => by simp at h; subst h; simp [minL]
  | y :: z :: l, x, h => by
    simp only [minL]
    rcases List.mem_cons.1 h with rfl | h
    · exact min_le_left _ _
    · exact le_trans (min_le_right _ _) (minL_le h)

theorem minL_mem : ∀ {l : List ℤ}, l ≠ [] → minL l ∈ l
  | [], h => absurd rfl h
  | [y], _ => by simp [minL]
  | y :: z :: l, _ => by
    simp only [minL]
    rcases min_choice y (minL (z :: l)) with h | h <;> rw [h]
    · simp
    · exact List.mem_cons_of_mem _ (minL_mem (by simp))

theorem le_minL : ∀ {l : List ℤ} {x : ℤ}, l ≠ [] → (∀ y ∈ l, x ≤ y) → x ≤ minL l
  | _, _, hne, h => h _ (minL_mem hne)

theorem minL_map_mono {α : Type} {l : List α} {f g : α → ℤ} (hne : l ≠ [])
    (h : ∀ a ∈ l, f a ≤ g a) : minL (l.map f) ≤ minL (l.map g) := by
  have hm := minL_mem (l := l.map g) (by simpa using hne)
  obtain ⟨a, ha, he⟩ := List.mem_map.1 hm
  rw [← he]
  exact le_trans (minL_le (List.mem_map_of_mem ha)) (h a ha)

/-- **The integer objective is the robust objective** (`nM = n + 1` models). -/
theorem fN_eq (hu : 0 < u) {n : ℕ} (hM : I.nM = n + 1) (σ : List EStep) :
    rvalue ((I.B : ℚ) / u) (List.range I.nK) (fun m : Fin (n + 1) => modelQ I u m) (σ.map (stepQ u)) =
      (fN I σ : ℚ) := by
  have hne : (List.range I.nM).map (fun m => valueN I m σ) ≠ [] := by simp [hM]
  unfold rvalue
  apply le_antisymm
  · obtain ⟨m, hm, he⟩ := List.mem_map.1 (minL_mem hne)
    have hm' : m < n + 1 := by simpa [hM] using hm
    refine le_trans (Finset.inf'_le _ (Finset.mem_univ ⟨m, hm'⟩)) ?_
    simp only [valueN_eq I hu, fN, ← he]; exact le_refl _
  · rw [Finset.le_inf'_iff]
    intro m _
    rw [valueN_eq I hu]
    exact_mod_cast minL_le (List.mem_map.2 ⟨m.1, by simp [hM], rfl⟩)

/-! ## The node bound -/

/-- The union of the options as an `Acc`. -/
def UQ (t : ℕ) : Acc := accQ (I.U t)

theorem pos_q (hu : 0 < u) (m t k e : ℕ) :
    pos ((I.B : ℚ) / u) (modelQ I u m) (UQ I) t k ((e : ℚ) / u) = (posN I m t k e : ℚ) := by
  simp only [pos, posN, modelQ, UQ, accepts_q]
  rw [add_q]; simp only [le_q hu]
  by_cases h : accepts (I.U t) (I.verd m t k) = true ∧ e + I.time m t k ≤ I.B ∧ 0 < I.score t k
  · simp only [h, and_self, ite_true, Bool.and_eq_true, decide_eq_true_eq, Int.cast_pos]
  · have h' : ¬ (accepts (I.U t) (I.verd m t k) = true ∧ e + I.time m t k ≤ I.B ∧
        (0 : ℚ) < (I.score t k : ℚ)) := by rw [Int.cast_pos]; exact h
    simp only [h', ↓reduceIte]
    have h'' : ¬ ((accepts (I.U t) (I.verd m t k) && decide (e + I.time m t k ≤ I.B) &&
        decide (0 < I.score t k)) = true) := by simpa [and_assoc] using h
    simp only [h'', ↓reduceIte]; simp

theorem foldr_max_cast {α : Type} (l : List α) (f : α → ℤ) :
    ((l.map f).foldr max 0 : ℤ) = ((l.map fun a => (f a : ℚ)).foldr max 0 : ℚ) := by
  induction l with
  | nil => simp
  | cons a l ih => simp [ih]

theorem ubTask_q (hu : 0 < u) (m : ℕ) (rest : List ℕ) (k e : ℕ) :
    ubTask ((I.B : ℚ) / u) (modelQ I u m) (UQ I) rest k ((e : ℚ) / u) = (ubTaskN I m rest k e : ℚ) := by
  simp only [ubTask, ubTaskN, foldr_max_cast, pos_q I hu]

theorem sum_filterMap {α β : Type} (l : List α) (F : α → Option β) (h : β → ℤ) :
    ((l.filterMap F).map h).sum = (l.map fun a => (F a).elim 0 h).sum := by
  induction l with
  | nil => simp
  | cons a l ih =>
    cases hF : F a <;> simp [hF, ih]

theorem nodeUBN_eq (hu : 0 < u) (m : ℕ) (rest : List ℕ) (σ : List EStep) :
    nodeUB ((I.B : ℚ) / u) (List.range I.nK) (modelQ I u m) (UQ I) rest (σ.map (stepQ u)) =
      (nodeUBN I m rest (runList I m σ) : ℚ) := by
  simp only [nodeUB, nodeUBN, runList, sum_filterMap, runS_acts_q I hu, cast_sum_map]
  congr 1
  apply List.map_congr_left
  intro k _
  cases runN I.B 0 (actsN I m k σ) <;> simp [outQ, ubTask_q I hu]

/-- A completion within `rest`: tools of `rest` with listed options. -/
def Within' (rest : List ℕ) (τ : List EStep) : Prop :=
  ∀ s ∈ τ, s.tool ∈ rest ∧ s.acc ∈ I.optsOf s.tool

theorem within_q {rest : List ℕ} {τ : List EStep} (h : Within' I rest τ) :
    Within (UQ I) rest (τ.map (stepQ u)) := by
  intro s hs
  obtain ⟨s, hs', rfl⟩ := List.mem_map.1 hs
  refine ⟨(h s hs').1, ?_⟩
  intro v hv
  have ho := (h s hs').2
  cases v
  · have : s.acc.1 = true := by simpa [Acc.accepts, stepQ, accQ] using hv
    simp only [UQ, Inst.U, accQ, Acc.accepts, List.any_eq_true]; exact ⟨s.acc, ho, this⟩
  · have : s.acc.2 = true := by simpa [Acc.accepts, stepQ, accQ] using hv
    simp only [UQ, Inst.U, accQ, Acc.accepts, List.any_eq_true]; exact ⟨s.acc, ho, this⟩
  · simp [Acc.accepts] at hv

/-- **Admissibility of the integer node bound**, by `bound_admissible` through the scaling. -/
theorem valueN_append_le (m : ℕ) (rest : List ℕ) (σ τ : List EStep) (hτ : Within' I rest τ) :
    valueN I m (σ ++ τ) ≤ valueN I m σ + nodeUBN I m rest (runList I m σ) := by
  have hu : (0 : ℕ) < 1 := Nat.one_pos
  have h := bound_admissible (B := ((I.B : ℚ) / (1 : ℕ))) (tasks := List.range I.nK)
    (modelQ I 1 m) (UQ I) (σ.map (stepQ 1)) (τ.map (stepQ 1)) (within_q I hτ)
    (fun t k => by simp [modelQ]) (fun s hs => by
      obtain ⟨s, _, rfl⟩ := List.mem_map.1 hs; simp [stepQ])
  rw [← List.map_append, valueN_eq I hu, valueN_eq I hu, nodeUBN_eq I hu] at h
  exact_mod_cast h

end FirstVerdict.Exec
