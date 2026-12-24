import FirstVerdict.Order

/-!
# FirstVerdict, part 3: weakening — caps, removing tools, cap dominance

One lemma (`weak_score`) covers three uses: lowering a cap without losing an answer, dropping a
step, and starting the same steps earlier. Lowering elapsed time never changes a decided task's
deciding step; it can only let a task that ran out of budget be decided now, by any later
accepted answer that fits — and the loss is bounded by the worst such score (`worstFit`).
See `FirstVerdict.lean` for the statements in words.
-/

namespace FirstVerdict

set_option linter.unusedSimpArgs false

variable {Tool Task : Type}

/-- The worst score (or 0) among the `ok` steps of `ys` that would fit from elapsed time `el`. -/
def worstFit (B el : ℚ) : List Act → ℚ
  | [] => 0
  | y :: ys => min (if y.ok = true ∧ el + y.cost ≤ B then min 0 y.score else 0) (worstFit B el ys)

theorem worstFit_nonpos (B el : ℚ) : ∀ ys, worstFit B el ys ≤ 0
  | [] => le_refl _
  | _ :: ys => min_le_of_right_le (worstFit_nonpos B el ys)

theorem worstFit_cons_le (B el : ℚ) (y : Act) (ys : List Act) :
    worstFit B el (y :: ys) ≤ worstFit B el ys := min_le_right _ _

theorem worstFit_mono {B el el' : ℚ} (h : el ≤ el') :
    ∀ ys, worstFit B el ys ≤ worstFit B el' ys
  | [] => le_refl _
  | y :: ys => by
    refine min_le_min ?_ (worstFit_mono h ys)
    by_cases h' : y.ok = true ∧ el' + y.cost ≤ B
    · have : y.ok = true ∧ el + y.cost ≤ B := ⟨h'.1, by linarith [h'.2]⟩
      simp [this, h']
    · rw [if_neg h']
      split_ifs <;> simp

theorem worstFit_eq_zero {B el : ℚ} {ys : List Act}
    (h : ∀ y ∈ ys, y.ok = true → el + y.cost ≤ B → 0 ≤ y.score) : worstFit B el ys = 0 := by
  induction ys with
  | nil => rfl
  | cons y ys ih =>
    simp only [worstFit]
    rw [ih (fun z hz => h z (by simp [hz]))]
    split_ifs with hy
    · simp [h y (by simp) hy.1 hy.2]
    · simp

/-- The points of any run are at least `worstFit` at its start. -/
theorem worstFit_le_score {B : ℚ} : ∀ {el : ℚ} {ys : List Act}, NonnegCost ys →
    worstFit B el ys ≤ score B el ys
  | el, [], _ => by
    by_cases h : el < B <;> simp [worstFit, score, runS, h, Out.pts, Out.ptsD]
  | el, y :: ys, hc => by
    have hy0 : 0 ≤ y.cost := hc y (by simp)
    unfold score
    by_cases h : el < B
    · by_cases hy : y.ok = true ∧ el + y.cost ≤ B
      · simp only [runS, h, ite_true, hy, and_self, Out.pts, Out.ptsD, worstFit]
        exact min_le_of_left_le (min_le_right _ _)
      · simp only [runS, h, ite_true, hy, ite_false]
        have := worstFit_le_score (B := B) (el := el + y.cost) (show NonnegCost ys from fun z hz => hc z (by simp [hz]))
        unfold score at this
        refine le_trans ?_ this
        exact le_trans (worstFit_cons_le B el y ys) (worstFit_mono (by linarith) ys)
    · simp only [runS, h, ite_false, Out.pts, Out.ptsD]
      exact worstFit_nonpos B el _

theorem score_nil (B el : ℚ) : score B el [] = 0 := by
  by_cases h : el < B <;> simp [score, runS, h, Out.pts, Out.ptsD]

theorem runS_run_lt {B el e : ℚ} : ∀ {xs : List Act}, runS B el xs = .run e → e < B
  | [], h => by
    by_cases h' : el < B
    · simp only [runS, h', ite_true, Out.run.injEq] at h; rw [← h]; exact h'
    · simp [runS, h'] at h
  | x :: xs, h => by
    by_cases h' : el < B
    · by_cases hx : x.ok = true ∧ el + x.cost ≤ B
      · simp [runS, h', hx] at h
      · simp only [runS, h', ite_true, hx, ite_false] at h
        exact runS_run_lt h
    · simp [runS, h'] at h

theorem score_of_ge {B el : ℚ} (h : B ≤ el) (xs : List Act) : score B el xs = 0 := by
  simp [score, runS_of_ge h, Out.pts, Out.ptsD]

/-- Pointwise weakening of one step: no more time, no new `ok`, same score when both are `ok`, and
an `ok` that is lost had a score ≤ 0. -/
structure WeakAct (x y : Act) : Prop where
  cost_nonneg : 0 ≤ y.cost
  cost_le : y.cost ≤ x.cost
  ok_imp : y.ok = true → x.ok = true
  score_eq : x.ok = true → y.ok = true → y.score = x.score
  lost_nonpos : x.ok = true → y.ok = false → x.score ≤ 0

/-- `Weak xs ys`: `ys` is `xs` with steps weakened pointwise and some steps dropped; a dropped
step is `ok` only with a score ≤ 0. -/
inductive Weak : List Act → List Act → Prop
  | nil : Weak [] []
  | cons {x y xs ys} : WeakAct x y → Weak xs ys → Weak (x :: xs) (y :: ys)
  | drop {x xs ys} : 0 ≤ x.cost → (x.ok = true → x.score ≤ 0) → Weak xs ys → Weak (x :: xs) ys

theorem Weak.nonneg_right {xs ys : List Act} (h : Weak xs ys) : NonnegCost ys := by
  induction h with
  | nil => intro x hx; simp at hx
  | cons hw _ ih =>
    intro z hz
    rcases List.mem_cons.1 hz with rfl | hz
    · exact hw.cost_nonneg
    · exact ih z hz
  | drop _ _ _ ih => exact ih

/-- **Weakening lemma.** If `ys` weakens `xs` and starts no later (`el_y ≤ el_x`), then
`score xs + worstFit ys ≤ score ys`: the weakened run loses at most the worst fitting score of
its own `ok` steps. -/
theorem weak_score {B : ℚ} {xs ys : List Act} (hw : Weak xs ys) :
    ∀ {elx ely : ℚ}, ely ≤ elx → score B elx xs + worstFit B ely ys ≤ score B ely ys := by
  induction hw with
  | nil =>
    intro elx ely _
    simp [worstFit, score_nil]
  | @cons x y xs ys hxy hrest ih =>
    intro elx ely hle
    have hcy : NonnegCost (y :: ys) := by
      intro z hz
      rcases List.mem_cons.1 hz with rfl | hz
      · exact hxy.cost_nonneg
      · exact hrest.nonneg_right z hz
    have hA := worstFit_le_score (B := B) (el := ely) hcy
    by_cases hx : elx < B
    · have hy : ely < B := lt_of_le_of_lt hle hx
      by_cases dx : x.ok = true ∧ elx + x.cost ≤ B
      · have sx : score B elx (x :: xs) = x.score := by simp [score, runS, hx, dx, Out.pts, Out.ptsD]
        rw [sx]
        cases hyo : y.ok with
        | true =>
          have dy : y.ok = true ∧ ely + y.cost ≤ B := ⟨hyo, by linarith [hxy.cost_le, dx.2]⟩
          have sy : score B ely (y :: ys) = y.score := by simp [score, runS, hy, dy, Out.pts, Out.ptsD]
          rw [sy, hxy.score_eq dx.1 hyo]
          linarith [worstFit_nonpos B ely (y :: ys)]
        | false =>
          linarith [hxy.lost_nonpos dx.1 hyo]
      · have sx : score B elx (x :: xs) = score B (elx + x.cost) xs := by
          simp only [score, runS, hx, ite_true, dx, ite_false]
        rw [sx]
        by_cases dy : y.ok = true ∧ ely + y.cost ≤ B
        · -- y decides; then x was ok but did not fit, so x's side is out
          have hxok : x.ok = true := hxy.ok_imp dy.1
          have hgt : B < elx + x.cost := by
            by_contra hh; exact dx ⟨hxok, not_lt.mp hh⟩
          rw [score_of_ge hgt.le]
          have sy : score B ely (y :: ys) = y.score := by simp [score, runS, hy, dy, Out.pts, Out.ptsD]
          rw [sy]
          have : worstFit B ely (y :: ys) ≤ min 0 y.score := by
            simp only [worstFit, dy, and_self, ite_true]; exact min_le_left _ _
          linarith [min_le_right (0 : ℚ) y.score]
        · have sy : score B ely (y :: ys) = score B (ely + y.cost) ys := by
            simp only [score, runS, hy, ite_true, dy, ite_false]
          rw [sy]
          have h1 := ih (elx := elx + x.cost) (ely := ely + y.cost) (by linarith [hxy.cost_le])
          have h2 : worstFit B ely (y :: ys) ≤ worstFit B (ely + y.cost) ys :=
            le_trans (worstFit_cons_le B ely y ys) (worstFit_mono (by linarith [hxy.cost_nonneg]) ys)
          linarith
    · rw [score_of_ge (not_lt.mp hx)]
      linarith
  | @drop x xs ys hx0 hneg hrest ih =>
    intro elx ely hle
    have hA := worstFit_le_score (B := B) (el := ely) hrest.nonneg_right
    by_cases hx : elx < B
    · by_cases dx : x.ok = true ∧ elx + x.cost ≤ B
      · have sx : score B elx (x :: xs) = x.score := by simp [score, runS, hx, dx, Out.pts, Out.ptsD]
        rw [sx]; linarith [hneg dx.1]
      · have sx : score B elx (x :: xs) = score B (elx + x.cost) xs := by
          simp only [score, runS, hx, ite_true, dx, ite_false]
        rw [sx]
        exact ih (by linarith)
    · rw [score_of_ge (not_lt.mp hx)]
      linarith

theorem weak_refl : ∀ {xs : List Act}, NonnegCost xs → Weak xs xs
  | [], _ => .nil
  | x :: xs, h => .cons ⟨h x (by simp), le_refl _, id, fun _ _ => rfl,
      fun h1 h2 => by simp [h1] at h2⟩ (weak_refl (fun z hz => h z (by simp [hz])))

/-- Starting the same steps earlier loses at most `worstFit`. -/
theorem score_earlier {B : ℚ} {xs : List Act} (hc : NonnegCost xs) {el el' : ℚ} (h : el ≤ el') :
    score B el' xs + worstFit B el xs ≤ score B el xs := weak_score (weak_refl hc) h

/-! ## Schedule level -/

/-- `SchedWeak M tasks σ σ'`: `σ'` is `σ` with some caps lowered (same tool and verdicts, every
answer within the old cap still within the new one, on every task of `tasks`) and some steps
dropped (a dropped step is never `ok` with a positive score on a task of `tasks`). -/
inductive SchedWeak (M : Model Tool Task) (tasks : List Task) :
    List (Step Tool) → List (Step Tool) → Prop
  | nil : SchedWeak M tasks [] []
  | lower {s s' σ σ'} : s'.tool = s.tool → s'.acc = s.acc → 0 ≤ s'.cap → s'.cap ≤ s.cap →
      (∀ k ∈ tasks, s.acc.accepts (M s.tool k).verdict = true → (M s.tool k).time ≤ s.cap →
        (M s.tool k).time ≤ s'.cap) →
      SchedWeak M tasks σ σ' → SchedWeak M tasks (s :: σ) (s' :: σ')
  | drop {s σ σ'} : 0 ≤ s.cap →
      (∀ k ∈ tasks, (act (M s.tool k) s.cap s.acc).ok = true → (M s.tool k).score ≤ 0) →
      SchedWeak M tasks σ σ' → SchedWeak M tasks (s :: σ) σ'

theorem SchedWeak.weak {M : Model Tool Task} {tasks : List Task} {σ σ' : List (Step Tool)}
    (h : SchedWeak M tasks σ σ') (hT : ∀ t k, 0 ≤ (M t k).time) {k : Task} (hk : k ∈ tasks) :
    Weak (acts M k σ) (acts M k σ') := by
  induction h with
  | nil => exact .nil
  | @lower s s' σ σ' ht ha hc0 hcle hcov _ ih =>
    refine .cons ⟨le_min (hT _ _) hc0, ?_, ?_, ?_, ?_⟩ ih
    · simp only [act, ht]; exact min_le_min_left _ hcle
    · intro h1
      rw [act_ok_iff] at h1 ⊢
      rw [ht, ha] at h1
      exact ⟨h1.1, le_trans h1.2 hcle⟩
    · intro _ _; simp [act, ht]
    · intro h1 h2
      rw [act_ok_iff] at h1
      have : (act (M s'.tool k) s'.cap s'.acc).ok = true := by
        rw [act_ok_iff, ht, ha]; exact ⟨h1.1, hcov k hk h1.1 h1.2⟩
      simp [this] at h2
  | @drop s σ σ' hc0 hneg _ ih =>
    exact .drop (le_min (hT _ _) hc0) (fun h1 => hneg k hk h1) ih

/-- **Weakening a schedule** (one model): `value σ ≤ value σ' - Σ_k worstFit (acts σ' k)`. -/
theorem value_weak {B : ℚ} {M : Model Tool Task} {tasks : List Task} {σ σ' : List (Step Tool)}
    (h : SchedWeak M tasks σ σ') (hT : ∀ t k, 0 ≤ (M t k).time) :
    value B tasks M σ + (tasks.map fun k => worstFit B 0 (acts M k σ')).sum ≤ value B tasks M σ' := by
  unfold value
  rw [← List.sum_map_add]
  apply List.sum_le_sum
  intro k hk
  exact weak_score (h.weak hT hk) (le_refl 0)

/-- The code's `burn_bound` term for one task: the worst score (or 0) among the accepted-capable
answers within the budget of the tools of `S`. -/
def burnTask (B : ℚ) (M : Model Tool Task) (U : Tool → Acc) (S : List Tool) (k : Task) : ℚ :=
  (S.map fun t => if (U t).accepts (M t k).verdict = true ∧ (M t k).time ≤ B then
    min 0 (M t k).score else 0).foldr min 0

theorem burnTask_le {B : ℚ} {M : Model Tool Task} {U : Tool → Acc} {S : List Tool} {k : Task}
    {t : Tool} (ht : t ∈ S) (h : (U t).accepts (M t k).verdict = true) (hB : (M t k).time ≤ B) :
    burnTask B M U S k ≤ min 0 (M t k).score := by
  unfold burnTask
  induction S with
  | nil => simp at ht
  | cons t' S ih =>
    simp only [List.map_cons, List.foldr_cons]
    rcases List.mem_cons.1 ht with rfl | h'
    · simp [h, hB]
    · exact min_le_of_right_le (ih h')

theorem burnTask_le_worstFit {B : ℚ} {M : Model Tool Task} {U : Tool → Acc} {S : List Tool}
    {k : Task} {σ : List (Step Tool)} (hW : Within U S σ) :
    burnTask B M U S k ≤ worstFit B 0 (acts M k σ) := by
  induction σ with
  | nil =>
    simp only [acts, List.map_nil, worstFit]
    unfold burnTask
    clear hW
    induction S with
    | nil => simp
    | cons t S ih => simp only [List.map_cons, List.foldr_cons]; split_ifs <;> simp [ih]
  | cons s σ ih =>
    simp only [acts, List.map_cons, worstFit]
    refine le_min ?_ (ih (fun s' hs' => hW s' (by simp [hs'])))
    split_ifs with hy
    · have hok := (act_ok_iff _ _ _).1 hy.1
      have hfit := hy.2
      rw [act_cost_of_ok hy.1, zero_add] at hfit
      exact burnTask_le (hW s (by simp)).1 ((hW s (by simp)).2 _ hok.1) hfit
    · unfold burnTask
      clear ih hW
      induction S with
      | nil => simp
      | cons t S ih => simp only [List.map_cons, List.foldr_cons]; split_ifs <;> simp [ih]

/-- **Caps (and dropping non-scoring steps), one model, with the code's `burn_bound`.** If `σ'`
weakens `σ` and uses only tools of `S` with verdicts within their options, then
`value σ ≤ value σ' + W`, `W = -Σ_k burnTask S k` (the summed worst penalty of accepted-capable
answers within the budget). -/
theorem value_weak_burn {B : ℚ} {M : Model Tool Task} {tasks : List Task} {U : Tool → Acc}
    {S : List Tool} {σ σ' : List (Step Tool)} (h : SchedWeak M tasks σ σ') (hW : Within U S σ')
    (hT : ∀ t k, 0 ≤ (M t k).time) :
    value B tasks M σ ≤ value B tasks M σ' - (tasks.map fun k => burnTask B M U S k).sum := by
  have h1 := value_weak (B := B) h hT
  have h2 : (tasks.map fun k => burnTask B M U S k).sum ≤
      (tasks.map fun k => worstFit B 0 (acts M k σ')).sum :=
    List.sum_le_sum (fun k _ => burnTask_le_worstFit hW)
  linarith

/-- The same for the robust objective: `rvalue σ ≤ rvalue σ' + max_m W_m`. -/
theorem rvalue_weak_burn {B : ℚ} {n : ℕ} {Ms : Fin (n + 1) → Model Tool Task} {tasks : List Task}
    {U : Tool → Acc} {S : List Tool} {σ σ' : List (Step Tool)}
    (h : ∀ m, SchedWeak (Ms m) tasks σ σ') (hW : Within U S σ')
    (hT : ∀ m t k, 0 ≤ (Ms m t k).time) {W : ℚ}
    (hWm : ∀ m, -(tasks.map fun k => burnTask B (Ms m) U S k).sum ≤ W) :
    rvalue B tasks Ms σ ≤ rvalue B tasks Ms σ' + W := by
  unfold rvalue
  rw [← sub_le_iff_le_add, Finset.le_inf'_iff]
  intro m _
  have := value_weak_burn (B := B) (h m) hW (hT m)
  have h2 := Finset.inf'_le (fun m => value B tasks (Ms m) σ) (Finset.mem_univ m)
  linarith [hWm m]

/-! ## Removing a tool -/

theorem schedWeak_filter {M : Model Tool Task} {tasks : List Task} [DecidableEq Tool] (t : Tool)
    (σ : List (Step Tool)) (hC : ∀ s ∈ σ, 0 ≤ s.cap)
    (hnp : ∀ s ∈ σ, s.tool = t → ∀ k ∈ tasks, (act (M t k) s.cap s.acc).ok = true →
      (M t k).score ≤ 0) :
    SchedWeak M tasks σ (σ.filter fun s => s.tool ≠ t) := by
  induction σ with
  | nil => exact .nil
  | cons s σ ih =>
    have ih' := ih (fun s' hs' => hC s' (by simp [hs'])) (fun s' hs' => hnp s' (by simp [hs']))
    by_cases hs : s.tool = t
    · rw [List.filter_cons_of_neg (by simp [hs])]
      exact .drop (hC s (by simp)) (fun k hk h1 => by
        have := hnp s (by simp) hs k hk; rw [hs] at h1 ⊢; exact this h1) ih'
    · rw [List.filter_cons_of_pos (by simp [hs])]
      exact .lower rfl rfl (hC s (by simp)) (le_refl _) (fun _ _ _ h => h) ih'

/-- **Restriction lemma (true form).** Let tool `t` have no accepted answer with a positive score
within any cap used for it (`hnp`), and let no *other* tool of the schedule have an accepted-capable
answer with a negative score within the budget (`hnoneg`). Then removing `t`'s step does not lower
the value. Without `hnoneg` the loss is at most `-Σ_k burnTask` of the other tools
(`value_weak_burn`), and `Examples.buggy_restriction` shows it can be positive. -/
theorem value_remove_tool {B : ℚ} {M : Model Tool Task} {tasks : List Task} [DecidableEq Tool]
    {U : Tool → Acc} {S : List Tool} (t : Tool) {σ : List (Step Tool)} (hW : Within U S σ)
    (hT : ∀ t k, 0 ≤ (M t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap)
    (hnp : ∀ s ∈ σ, s.tool = t → ∀ k ∈ tasks, (act (M t k) s.cap s.acc).ok = true →
      (M t k).score ≤ 0)
    (hnoneg : ∀ t' ∈ S, t' ≠ t → ∀ k ∈ tasks, (U t').accepts (M t' k).verdict = true →
      (M t' k).time ≤ B → 0 ≤ (M t' k).score) :
    value B tasks M σ ≤ value B tasks M (σ.filter fun s => s.tool ≠ t) := by
  have h1 := value_weak (B := B) (schedWeak_filter t σ hC hnp) hT
  have h2 : (tasks.map fun k => worstFit B 0 (acts M k (σ.filter fun s => s.tool ≠ t))).sum = 0 := by
    apply List.sum_eq_zero
    intro x hx
    simp only [List.mem_map] at hx
    obtain ⟨k, hk, rfl⟩ := hx
    apply worstFit_eq_zero
    intro y hy h1 h2
    simp only [acts, List.mem_map, List.mem_filter] at hy
    obtain ⟨s, ⟨hs, hst⟩, rfl⟩ := hy
    have hok := (act_ok_iff _ _ _).1 h1
    rw [act_cost_of_ok h1, zero_add] at h2
    exact hnoneg s.tool (hW s hs).1 (by simpa using hst) k hk ((hW s hs).2 _ hok.1) h2
  linarith

/-! ## Schedule spaces: monotonicity and the exact restriction -/

/-- A schedule over the tool list `S`: tools of `S`, each at most once, verdict sets among the
tool's options, nonnegative caps. -/
def Valid (S : List Tool) (opts : Tool → List Acc) (σ : List (Step Tool)) : Prop :=
  (∀ s ∈ σ, s.tool ∈ S ∧ s.acc ∈ opts s.tool ∧ 0 ≤ s.cap) ∧ (σ.map Step.tool).Nodup

/-- **Monotonicity**: a schedule over `S` is a schedule over every `T ⊇ S`; hence the optimum (over
any cap sets that depend only on the tool) is monotone in the tool set. -/
theorem Valid.mono {S T : List Tool} {opts : Tool → List Acc} {σ : List (Step Tool)}
    (h : Valid S opts σ) (hST : ∀ t ∈ S, t ∈ T) : Valid T opts σ :=
  ⟨fun s hs => ⟨hST _ (h.1 s hs).1, (h.1 s hs).2⟩, h.2⟩

/-- **Exact restriction** (`portfolio.Evaluator.restrict`): a schedule over `S` uses only
tools with at least one option, so the schedules over `S` and over `S.filter (opts · ≠ [])` are the
same. -/
theorem valid_restrict_iff [DecidableEq Tool] {S : List Tool} {opts : Tool → List Acc}
    {σ : List (Step Tool)} :
    Valid S opts σ ↔ Valid (S.filter fun t => opts t ≠ []) opts σ := by
  constructor
  · intro h
    refine ⟨fun s hs => ⟨?_, (h.1 s hs).2⟩, h.2⟩
    rw [List.mem_filter]
    refine ⟨(h.1 s hs).1, ?_⟩
    have := (h.1 s hs).2.1
    simp only [ne_eq, decide_not, Bool.not_eq_eq_eq_not, Bool.not_true, decide_eq_false_iff_not]
    intro he; rw [he] at this; simp at this
  · intro h
    exact h.mono (fun t ht => (List.mem_filter.1 ht).1)

/-! ## The oracle bound of the outer search -/

/-- **Oracle bound**, one model: the value of every schedule over `S` is at most the per-task
oracle `Σ_k max_{t ∈ S} pos t k 0`. -/
theorem oracle_bound {B : ℚ} {M : Model Tool Task} {tasks : List Task} {U : Tool → Acc}
    {S : List Tool} {σ : List (Step Tool)} (hW : Within U S σ) (hT : ∀ t k, 0 ≤ (M t k).time)
    (hC : ∀ s ∈ σ, 0 ≤ s.cap) :
    value B tasks M σ ≤ (tasks.map fun k => ubTask B M U S k 0).sum := by
  have := bound_admissible (B := B) (tasks := tasks) M U [] σ hW hT hC
  simp only [List.nil_append] at this
  have hv : value B tasks M [] = 0 := by simp [value, acts, score_nil]
  have hn : nodeUB B tasks M U S [] ≤ (tasks.map fun k => ubTask B M U S k 0).sum := by
    unfold nodeUB; apply List.sum_le_sum; intro k _
    by_cases h : (0 : ℚ) < B
    · simp [acts, runS, h]
    · simp [acts, runS, h, ubTask_nonneg]
  linarith

/-- The positive score of an accepted answer that fits the budget in *every* model
(`portfolio.Evaluator.oracle_rows`, which looks at the slowest model). -/
def posAll {n : ℕ} (B : ℚ) (Ms : Fin (n + 1) → Model Tool Task) (U : Tool → Acc) (t : Tool)
    (k : Task) : ℚ :=
  if (∀ m, (U t).accepts (Ms m t k).verdict = true ∧ (Ms m t k).time ≤ B) ∧ 0 < (Ms 0 t k).score
  then (Ms 0 t k).score else 0

def oracleAll {n : ℕ} (B : ℚ) (Ms : Fin (n + 1) → Model Tool Task) (U : Tool → Acc)
    (S : List Tool) (tasks : List Task) : ℚ :=
  (tasks.map fun k => (S.map fun t => posAll B Ms U t k).foldr max 0).sum

/-- **Oracle bound, robust objective, as the code computes it.** It holds when one model `m₀` is
the slowest (an answer accepted and within the budget there is so in every model) and the scores
agree across models. `Examples.oracle_all_needs_slowest` shows it fails without the first. -/
theorem oracle_bound_robust {B : ℚ} {n : ℕ} {Ms : Fin (n + 1) → Model Tool Task}
    {tasks : List Task} {U : Tool → Acc} {S : List Tool} {σ : List (Step Tool)}
    (hW : Within U S σ) (hT : ∀ m t k, 0 ≤ (Ms m t k).time) (hC : ∀ s ∈ σ, 0 ≤ s.cap)
    (m₀ : Fin (n + 1))
    (hslow : ∀ t k, (U t).accepts (Ms m₀ t k).verdict = true → (Ms m₀ t k).time ≤ B →
      ∀ m, (U t).accepts (Ms m t k).verdict = true ∧ (Ms m t k).time ≤ B)
    (hS : ∀ m t k, (Ms m t k).score = (Ms 0 t k).score) :
    rvalue B tasks Ms σ ≤ oracleAll B Ms U S tasks := by
  refine le_trans (Finset.inf'_le _ (Finset.mem_univ m₀)) ?_
  refine le_trans (oracle_bound hW (hT m₀) hC) ?_
  apply List.sum_le_sum
  intro k _
  unfold ubTask
  clear hW
  induction S with
  | nil => simp
  | cons t S ih =>
    simp only [List.map_cons, List.foldr_cons]
    refine max_le_max ?_ ih
    unfold pos posAll
    by_cases h1 : (U t).accepts (Ms m₀ t k).verdict = true ∧ 0 + (Ms m₀ t k).time ≤ B ∧
        0 < (Ms m₀ t k).score
    · have h2 : (∀ m, (U t).accepts (Ms m t k).verdict = true ∧ (Ms m t k).time ≤ B) ∧
          0 < (Ms 0 t k).score :=
        ⟨hslow t k h1.1 (by linarith [h1.2.1]), by rw [← hS m₀]; exact h1.2.2⟩
      rw [if_pos h1, if_pos h2, hS]
    · rw [if_neg h1]
      split_ifs with h2
      · exact le_of_lt h2.2
      · rfl

/-! ## Decomposition by property -/

/-- **Decomposition.** With per-property values `v p σ` and weights `w p ≥ 0`, a choice of
per-property optimal schedules `best p` (each at least every schedule of its property) gives a
joint value at least that of every joint choice: the optimum of a tool set is the weighted sum of
the per-property optima. -/
theorem decomposition {P Sch : Type} (props : List P) (w : P → ℚ) (hw : ∀ p ∈ props, 0 ≤ w p)
    (v : P → Sch → ℚ) (ok : P → Sch → Prop) (best : P → Sch)
    (hbest : ∀ p ∈ props, ∀ σ, ok p σ → v p σ ≤ v p (best p)) (σs : P → Sch)
    (hσ : ∀ p ∈ props, ok p (σs p)) :
    (props.map fun p => w p * v p (σs p)).sum ≤ (props.map fun p => w p * v p (best p)).sum := by
  apply List.sum_le_sum
  intro p hp
  exact mul_le_mul_of_nonneg_left (hbest p hp _ (hσ p hp)) (hw p hp)

/-! ## Cap dominance (`keep` in `fastcore._expand`) -/

/-- **Cap dominance**, one model. At a node with prefix `σ`, compare the child steps
`(t, c₁, a)` and `(t, c₂, a)` with `c₁ ≤ c₂`, followed by any completion `τ` over `rest`.
If on every task still running at elapsed `el` (i) every answer of `t` that the larger cap adds
and that would decide has score ≤ 0 (`hgrp`: same positive decisions), and (ii) where `t` runs past
`c₁` and `el + c₁ < B`, no tool of `rest` has an accepted-capable answer with a negative score that
fits from `el + c₁` (`hsafe`), then the lower cap is at least as good for every completion. -/
theorem cap_dominance {B : ℚ} {M : Model Tool Task} {tasks : List Task} {U : Tool → Acc}
    {rest : List Tool} (σ τ : List (Step Tool)) (t : Tool) (a : Acc) {c₁ c₂ : ℚ}
    (h12 : c₁ ≤ c₂) (hW : Within U rest τ) (hT : ∀ t k, 0 ≤ (M t k).time)
    (hC : ∀ s ∈ τ, 0 ≤ s.cap)
    (hgrp : ∀ k ∈ tasks, ∀ el, runS B 0 (acts M k σ) = .run el →
      a.accepts (M t k).verdict = true → c₁ < (M t k).time → (M t k).time ≤ c₂ →
      el + (M t k).time ≤ B → (M t k).score ≤ 0)
    (hsafe : ∀ k ∈ tasks, ∀ el, runS B 0 (acts M k σ) = .run el →
      c₁ < (M t k).time → el + c₁ < B →
      ∀ t' ∈ rest, (U t').accepts (M t' k).verdict = true → el + c₁ + (M t' k).time ≤ B →
        0 ≤ (M t' k).score) :
    value B tasks M (σ ++ ⟨t, c₂, a⟩ :: τ) ≤ value B tasks M (σ ++ ⟨t, c₁, a⟩ :: τ) := by
  rw [value_append, value_append, add_le_add_iff_left]
  apply List.sum_le_sum
  intro k hk
  unfold future
  cases hrun : runS B 0 (acts M k σ) with
  | dec _ => exact le_refl _
  | out => exact le_refl _
  | run el =>
    have hel : el < B := runS_run_lt hrun
    have hτ : NonnegCost (acts M k τ) := acts_nonneg (hT · k) hC
    have hsafe' : c₁ < (M t k).time → el + c₁ < B → worstFit B (el + c₁) (acts M k τ) = 0 := by
      intro h1 h2
      apply worstFit_eq_zero
      intro y hy hyok hyfit
      simp only [acts, List.mem_map] at hy
      obtain ⟨s, hs, rfl⟩ := hy
      have hok := (act_ok_iff _ _ _).1 hyok
      rw [act_cost_of_ok hyok] at hyfit
      exact hsafe k hk el hrun h1 h2 s.tool (hW s hs).1 ((hW s hs).2 _ hok.1) hyfit
    change score B el (act (M t k) c₂ a :: acts M k τ) ≤ score B el (act (M t k) c₁ a :: acts M k τ)
    by_cases hle : (M t k).time ≤ c₁
    · have : act (M t k) c₁ a = act (M t k) c₂ a := by
        simp [act, hle, le_trans hle h12, min_eq_left hle, min_eq_left (le_trans hle h12)]
      rw [this]
    have hlt : c₁ < (M t k).time := lt_of_not_ge hle
    have x1ok : (act (M t k) c₁ a).ok = false := by simp [act, hle]
    have x1c : (act (M t k) c₁ a).cost = c₁ := by simp [act, min_eq_right hlt.le]
    have s1 : score B el (act (M t k) c₁ a :: acts M k τ) = score B (el + c₁) (acts M k τ) := by
      simp [score, runS, hel, x1ok, x1c]
    rw [s1]
    by_cases d2 : (act (M t k) c₂ a).ok = true ∧ el + (act (M t k) c₂ a).cost ≤ B
    · have s2 : score B el (act (M t k) c₂ a :: acts M k τ) = (M t k).score := by
        simp only [score, runS, hel, ite_true, d2, and_self, Out.pts, Out.ptsD]; rfl
      rw [s2]
      have hok := (act_ok_iff _ _ _).1 d2.1
      have hfit := d2.2
      rw [act_cost_of_ok d2.1] at hfit
      have hneg := hgrp k hk el hrun hok.1 hlt hok.2 hfit
      by_cases hb : el + c₁ < B
      · have := worstFit_le_score (B := B) (el := el + c₁) hτ
        rw [hsafe' hlt hb] at this
        linarith
      · rw [score_of_ge (not_lt.mp hb)]; exact hneg
    · have s2 : score B el (act (M t k) c₂ a :: acts M k τ) =
          score B (el + (act (M t k) c₂ a).cost) (acts M k τ) := by
        simp only [score, runS, hel, ite_true, d2, ite_false]
      rw [s2]
      have hc2 : c₁ ≤ (act (M t k) c₂ a).cost := by
        simp only [act]; exact le_min hlt.le h12
      by_cases hb : el + c₁ < B
      · have := score_earlier (B := B) hτ (show el + c₁ ≤ el + (act (M t k) c₂ a).cost by linarith)
        rw [hsafe' hlt hb] at this
        linarith
      · rw [score_of_ge (not_lt.mp hb), score_of_ge (by linarith [not_lt.mp hb])]

end FirstVerdict
