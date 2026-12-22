import FirstVerdict.ExecProof.NoWrong
import FirstVerdict.Exec.Near

/-!
# The change limit: correctness of `solveNear`

`dfsF_spec` is `dfs_spec` for a search whose leaves count only if `feas` holds and which cuts a
prefix when `prune` says that no extension is feasible. Without the transposition table and cap
dominance, the coverage argument needs no relation between schedules of different order or cap,
so it holds for every `feas`. `solveNear_correct` instantiates `feas σ := changesN ref σ ≤ K` and
`prune σ := K < changesLB ref σ` (`changesLB_le`).
-/

namespace FirstVerdict.Exec

variable (I : Inst)

/-! ## The distance -/

theorem insN_append (ref σ τ : List EStep) : insN ref (σ ++ τ) = insN ref σ + insN ref τ := by
  simp [insN, List.filter_append]

theorem difN_append (ref σ τ : List EStep) : difN ref (σ ++ τ) = difN ref σ + difN ref τ := by
  simp [difN, List.map_append, List.sum_append]

/-- The changes a prefix fixes (tools inserted, caps and verdicts changed) stay in every extension. -/
theorem changesLB_le (ref σ τ : List EStep) : changesLB ref σ ≤ changesN ref (σ ++ τ) := by
  unfold changesLB changesN
  simp only [insN_append, difN_append]
  omega

/-! ## The low incumbent -/

theorem valueN_ge (m : ℕ) (σ : List EStep) :
    -((I.nK : ℤ) * (I.scoreA.toList.map fun x => (x.natAbs : ℤ)).sum) ≤ valueN I m σ := by
  set S := (I.scoreA.toList.map fun x => (x.natAbs : ℤ)).sum with hS
  have hS0 : 0 ≤ S := List.sum_nonneg (fun _ hy => by obtain ⟨z, _, rfl⟩ := List.mem_map.1 hy; positivity)
  rw [valueN_runDec]
  refine le_trans (le_of_eq ?_) (List.length_nsmul_le_sum _ (-S) ?_)
  · rw [List.length_map, List.length_range, nsmul_eq_mul]; ring
  · intro x hx
    obtain ⟨k, _, rfl⟩ := List.mem_map.1 hx
    cases runDec I.B 0 σ (actN I m k) with
    | none => simp only; linarith
    | some s =>
      simp only
      have h1 := abs_score_le I s.tool k
      have h2 : -((I.score s.tool k).natAbs : ℤ) ≤ I.score s.tool k := by
        rw [Int.natCast_natAbs]; exact neg_abs_le _
      linarith

/-- `lowV` is below the value of every schedule. -/
theorem lowV_lt (hM : 0 < I.nM) (σ : List EStep) : lowV I < fN I σ := by
  unfold fN
  have hne : (List.range I.nM).map (fun m => valueN I m σ) ≠ [] := by simp; omega
  obtain ⟨m, _, hy⟩ := List.mem_map.1 (minL_mem hne)
  rw [← hy]
  have := valueN_ge I m σ
  unfold lowV penalty
  linarith

/-! ## The search -/

/-- The incumbent is a feasible schedule over the usable tools with its value, or still the low
start. -/
def InvF (feas : List EStep → Bool) (inc : Inc) : Prop :=
  (fN I inc.sched = inc.v ∧ Comp I I.usable inc.sched ∧ feas inc.sched = true) ∨
    (inc.sched = [] ∧ inc.v = lowV I)

theorem leaf_foldF (hM : 0 < I.nM) {feas : List EStep → Bool} {σ : List EStep} {rest : List ℕ}
    {st : St} (hrep : Rep I rest σ st) (hp : PathOK I σ rest) (inc : Inc) (hi : InvF I feas inc) :
    let r := (evalKids I st rest).foldl (fun i e => leafStepF feas σ i e) inc
    InvF I feas r ∧ Mono inc r ∧ ∀ e ∈ evalKids I st rest, feas (σ ++ [e.1]) = true → e.2.1 ≤ r.v := by
  apply fold_inv (InvF I feas) (fun e i => feas (σ ++ [e.1]) = true → e.2.1 ≤ i.v)
    (fun i e => leafStepF feas σ i e) (fun _ _ _ h hm hf => le_trans (h hf) hm.1) _ inc _ hi
  intro e he i hi
  obtain ⟨ht, ha, hc, hv, _⟩ := mem_evalKids I hM hrep he
  unfold leafStepF
  split_ifs with h
  · simp only [Bool.and_eq_true, decide_eq_true_eq] at h
    have hm : Mono i { i with v := e.2.1, sched := σ ++ [e.1] } :=
      ⟨le_of_lt h.1, id, le_refl _, fun _ => rfl⟩
    refine ⟨Or.inl ⟨hv.symm, ?_, h.2⟩, hm, fun _ => le_refl _⟩
    exact (hp [e.1]).1 ⟨fun s hs => by simp at hs; subst hs; exact ⟨ht, ha, hc⟩, by simp⟩
  · refine ⟨hi, Mono.refl _, fun hf => ?_⟩
    simp only [Bool.and_eq_true, decide_eq_true_eq, not_and] at h
    by_contra hlt
    exact h (not_le.mp hlt) hf

theorem mem_candsF {L v : ℤ} {kids : List (Kid × List ℤ)} {p : Kid × List ℤ} :
    p ∈ candsF L v kids ↔ p ∈ kids.filter fun p => decide (max v L < p.1.2.2.1) :=
  List.mem_mergeSort

theorem dfsF_succ (L : ℤ) (maxNodes : ℕ) (stop : ℕ → Bool) (feas prune : List EStep → Bool) (fuel : ℕ)
    (rest : List ℕ) (σ : List EStep) (st : St) (bnd : ℤ) (inc : Inc) :
    dfsF I L maxNodes stop feas prune (fuel + 1) rest σ st bnd inc =
      if maxNodes ≤ inc.nodes || stop inc.nodes then
        { inc with complete := false, openB := max inc.openB bnd } else
      (candsF L ((evalKidsB I (cmpT I rest st) rest).foldl (fun i p => leafStepF feas σ i p.1)
            { inc with nodes := inc.nodes + 1 }).v (evalKidsB I (cmpT I rest st) rest)).foldl
          (kidStepF I L prune (dfsF I L maxNodes stop feas prune fuel) rest σ (cmpT I rest st))
        ((evalKidsB I (cmpT I rest st) rest).foldl (fun i p => leafStepF feas σ i p.1)
          { inc with nodes := inc.nodes + 1 }) :=
  rfl

/-- **The branch and bound with a feasibility test**: from a prefix `σ` represented by `st`, `dfsF`
keeps an incumbent that is a feasible schedule with its value (or the low start), only raises it,
and every feasible completion of `σ` over `rest` is at most `max (max incumbent L) openB`. -/
theorem dfsF_spec (hM : 0 < I.nM) (hP : Prep I) (L : ℤ) (maxNodes : ℕ) (stop : ℕ → Bool)
    (feas prune : List EStep → Bool) (hpr : ∀ σ, prune σ = true → ∀ τ, feas (σ ++ τ) = false) :
    ∀ (fuel : ℕ) (rest : List ℕ) (σ : List EStep) (st : St) (bnd : ℤ) (inc : Inc),
      rest.Nodup → rest.length ≤ fuel → PathOK I σ rest → Rep I rest σ st →
      (∀ τ, Comp I rest τ → fN I (σ ++ τ) ≤ bnd) → InvF I feas inc →
      (feas σ = true → fN I σ ≤ max inc.v L) →
      InvF I feas (dfsF I L maxNodes stop feas prune fuel rest σ st bnd inc) ∧
      Mono inc (dfsF I L maxNodes stop feas prune fuel rest σ st bnd inc) ∧
      ∀ τ, Comp I rest τ → feas (σ ++ τ) = true →
        fN I (σ ++ τ) ≤ max (max (dfsF I L maxNodes stop feas prune fuel rest σ st bnd inc).v L)
          (dfsF I L maxNodes stop feas prune fuel rest σ st bnd inc).openB
  | 0, rest, σ, st, _, inc, _, hl, _, _, _, hi, hσ => by
    have : rest = [] := List.eq_nil_of_length_eq_zero (by omega)
    subst this
    refine ⟨hi, Mono.refl _, fun τ hτ hf => ?_⟩
    rw [(Comp.nil_iff I).1 hτ, List.append_nil] at hf ⊢
    exact le_trans (hσ hf) (le_max_left _ _)
  | fuel + 1, rest, σ, st, bnd, inc, hn, hl, hp, hrep, hb, hi, hσ => by
    have hrep1 := hrep.cmp I
    rw [dfsF_succ, cmpT_eq hP, evalKidsB_eq I hP (hrep1.ne I hM)]
    by_cases hN : (maxNodes ≤ inc.nodes || stop inc.nodes) = true
    · rw [if_pos hN]
      have hm : Mono inc { inc with complete := false, openB := max inc.openB bnd } :=
        ⟨le_refl _, fun h => by simp at h, le_max_left _ _, fun h => by simp at h⟩
      exact ⟨hi, hm, fun τ hτ _ =>
        le_trans (hb τ hτ) (le_trans (le_max_right inc.openB bnd) (le_max_right _ _))⟩
    rw [if_neg hN]
    have hm1 : Mono inc { inc with nodes := inc.nodes + 1 } := Mono.refl _
    have hi1 : InvF I feas { inc with nodes := inc.nodes + 1 } := hi
    have hlf : ∀ X, ((evalKids I (cmp I rest st) rest).map fun e => (e, childG I (cmp I rest st) e.1)).foldl
        (fun i p => leafStepF feas σ i p.1) X =
          (evalKids I (cmp I rest st) rest).foldl (fun i e => leafStepF feas σ i e) X :=
      fun X => by rw [List.foldl_map]
    rw [hlf]
    obtain ⟨hi2, hm2, hleaf⟩ := leaf_foldF I hM hrep1 hp { inc with nodes := inc.nodes + 1 } hi1
    have hkids := fun {e} (he : e ∈ evalKids I (cmp I rest st) rest) => mem_evalKids I hM hrep1 he
    generalize hk : evalKids I (cmp I rest st) rest = kids at hi2 hm2 hleaf hkids ⊢
    generalize hinc2 : kids.foldl (fun i e => leafStepF feas σ i e) { inc with nodes := inc.nodes + 1 } = inc2
      at hi2 hm2 hleaf ⊢
    let J : Inc → Prop := fun i => InvF I feas i ∧ inc2.v ≤ i.v
    let F : Kid → Kid × List ℤ := fun e => (e, childG I (cmp I rest st) e.1)
    let P : Kid × List ℤ → Inc → Prop := fun p i =>
        ∀ τ, Comp I (rest.erase p.1.1.tool) τ → feas (σ ++ [p.1.1] ++ τ) = true →
          fN I (σ ++ [p.1.1] ++ τ) ≤ max (max i.v L) i.openB
    have hP' : ∀ p i j, P p i → Mono i j → P p j := by
      intro p i j h hm τ hτ hf
      exact le_trans (h τ hτ hf) (hm.thr L)
    have body := fold_inv (β := Kid × List ℤ) J P
      (kidStepF I L prune (dfsF I L maxNodes stop feas prune fuel) rest σ (cmp I rest st)) hP'
      (candsF L inc2.v (kids.map F)) inc2 ?_ ⟨hi2, le_refl _⟩
    · obtain ⟨⟨hir, _⟩, hmr, hcov⟩ := body
      refine ⟨hir, Mono.trans hm1 (Mono.trans hm2 hmr), ?_⟩
      intro τ hτ hf
      cases τ with
      | nil =>
        rw [List.append_nil] at hf ⊢
        exact le_trans (hσ hf) (le_trans (max_le_max (le_trans hm1.1 (le_trans hm2.1 hmr.1)) (le_refl _))
          (le_max_left _ _))
      | cons s τ' =>
        obtain ⟨ht, ha, hcp⟩ := hτ.1 s (by simp)
        have hτ' := Comp.tail I hn hτ
        obtain ⟨e, he, rfl⟩ := evalKids_cover I (st := cmp I rest st) ht ha hcp
        rw [hk] at he
        have hs : σ ++ e.1 :: τ' = σ ++ [e.1] ++ τ' := by simp
        rw [hs] at hf ⊢
        by_cases hcb : max inc2.v L < e.2.2.1
        · exact hcov (F e) ((mem_candsF).2 (List.mem_filter.2 ⟨List.mem_map_of_mem he,
            by simp [F, hcb]⟩)) τ' hτ' hf
        · exact le_trans ((hkids he).2.2.2.2.1 τ' (hτ'.within I))
            (le_trans (not_lt.1 hcb) (le_trans (max_le_max hmr.1 (le_refl _)) (le_max_left _ _)))
    · intro p hpm i ⟨hi, hvi⟩
      obtain ⟨e, he'', rfl⟩ := List.mem_map.1 (List.mem_filter.1 ((mem_candsF).1 hpm)).1
      obtain ⟨ht, ha, hcp, hv, hcb, _⟩ := hkids he''
      have hpc := PathOK.child I hn hp ht ha hcp
      have hrep2 : Rep I (rest.erase e.1.tool) (σ ++ [e.1]) (childSt I (cmp I rest st) e.1) :=
        hrep1.child I ht ha (fun b hb => List.mem_of_mem_erase hb)
      show J (kidStepF I L prune (dfsF I L maxNodes stop feas prune fuel) rest σ (cmp I rest st) i (F e)) ∧ _ ∧ _
      unfold kidStepF
      simp only [F]
      rw [aboveT_eq I hP, childStT_eq, exactAboveP_eq]
      by_cases h1 : (decide (max i.v L < e.2.2.1) && !prune (σ ++ [e.1])) = true
      · rw [if_pos h1]
        split_ifs with h2
        · obtain ⟨r1, r2, r3⟩ := dfsF_spec hM hP L maxNodes stop feas prune hpr fuel (rest.erase e.1.tool)
            (σ ++ [e.1]) _ _ i (hn.erase _) (by rw [List.length_erase_of_mem ht]; omega) hpc hrep2
            (fun τ hτ => hcb τ (hτ.within I)) hi
            (fun hf => by rw [← hv]; exact le_trans (hleaf e he'' hf) (le_trans hvi (le_max_left _ _)))
          exact ⟨⟨r1, le_trans hvi r2.1⟩, r2, fun τ hτ hf => r3 τ hτ hf⟩
        · refine ⟨⟨hi, hvi⟩, Mono.refl _, fun τ hτ _ => ?_⟩
          rw [exactAbove_iff I hM hrep2] at h2
          exact le_trans (exactB_adm I hM _ _ _ (hτ.within I)) (le_trans (not_lt.1 h2) (le_max_left _ _))
      · rw [if_neg h1]
        refine ⟨⟨hi, hvi⟩, Mono.refl _, fun τ hτ hf => ?_⟩
        simp only [Bool.and_eq_true, decide_eq_true_eq, Bool.not_eq_true', not_and,
          Bool.not_eq_false] at h1
        by_cases hlt : max i.v L < e.2.2.1
        · have hpru := h1 hlt
          have := hpr _ hpru τ
          rw [hf] at this; exact absurd this (by simp)
        · exact le_trans (hcb τ (hτ.within I)) (le_trans (not_lt.1 hlt) (le_max_left _ _))

/-- **The change-limited optimizer** (integer objective): the result is a schedule over the usable
tools within `K` changes of `ref` with its value, or, if none was found, the empty schedule with
value `lowV` (below every value); complete or not, no schedule within the limit beats
`max (max value L) openB`; if complete, `max value L` (without `L`: the result is the optimum within
the limit, and none exists if none was found). -/
theorem solveNearCore_spec (hM : 0 < I.nM) (hP : Prep I) (ref : List EStep) (K : ℕ)
    (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ) (stop : ℕ → Bool) :
    let r := solveNearCore I ref K seeds L maxNodes stop
    ((fN I r.sched = r.v ∧ Comp I I.usable r.sched ∧ changesN ref r.sched ≤ K) ∨
        (r.sched = [] ∧ r.v = lowV I)) ∧
      (∀ σ, Comp I I.usable σ → changesN ref σ ≤ K → fN I σ ≤ max (max r.v (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ, Comp I I.usable σ → changesN ref σ ≤ K → fN I σ ≤ max r.v (L.getD r.v)) := by
  intro r
  let feas : List EStep → Bool := fun σ => decide (changesN ref σ ≤ K)
  let prune : List EStep → Bool := fun σ => decide (K < changesLB ref σ)
  have hpr : ∀ σ, prune σ = true → ∀ τ, feas (σ ++ τ) = false := by
    intro σ h τ
    simp only [prune, feas, decide_eq_true_eq, decide_eq_false_iff_not, not_le] at h ⊢
    exact lt_of_lt_of_le h (changesLB_le ref σ τ)
  let v0 := if feas [] then fN I [] else lowV I
  have hs := fold_inv (fun i => InvF I feas i ∧ i.openB = v0 ∧ v0 ≤ i.v)
    (fun (_ : List EStep) (_ : Inc) => True)
    (fun inc s => if validB I I.usable s && feas s && decide (inc.v < fN I s) then
      { inc with v := fN I s, sched := s } else inc) (fun _ _ _ _ _ => trivial)
    seeds ⟨v0, [], 0, true, {}, v0⟩ ?_ ⟨?_, rfl, le_refl _⟩
  · obtain ⟨⟨hi1, hi2, hi3⟩, hm, _⟩ := hs
    generalize hinc : seeds.foldl _ _ = inc at hi1 hi2 hi3 hm
    have hd := dfsF_spec I hM hP (L.getD inc.v) maxNodes stop feas prune hpr I.usable.length I.usable []
      (stOf I []) (exactB I (stOf I []) I.usable) inc
      (usable_nodup I) (le_refl _) (fun τ => by simp) (Rep.stOf I _ _)
      (fun τ hτ => exactB_adm I hM _ _ _ (hτ.within I)) hi1
      (fun hf => by
        have : fN I [] ≤ v0 := by simp only [v0]; rw [if_pos hf]
        exact le_max_of_le_left (le_trans this hi3))
    have hr : r = dfsF I (L.getD inc.v) maxNodes stop feas prune I.usable.length I.usable [] (stOf I [])
        (exactB I (stOf I []) I.usable) inc := by
      simp only [r, solveNearCore]; rw [← hinc, exactBT_eq I hP]
    rw [hr]
    obtain ⟨h1, h3, h4⟩ := hd
    refine ⟨?_, fun σ hσ hK => ?_, fun hc σ hσ hK => ?_⟩
    · rcases h1 with ⟨a, b, c⟩ | h
      · exact Or.inl ⟨a, b, by simpa [feas] using c⟩
      · exact Or.inr h
    · have := h4 σ hσ (by simpa [feas] using hK)
      simp only [List.nil_append] at this
      cases L with
      | none =>
        simp only [Option.getD] at this h3 ⊢
        exact le_trans this (max_le_max (max_le_max (le_refl _) h3.1) (le_refl _))
      | some U => simpa using this
    · have := h4 σ hσ (by simpa [feas] using hK)
      simp only [List.nil_append] at this
      have ho : (dfsF I (L.getD inc.v) maxNodes stop feas prune I.usable.length I.usable [] (stOf I [])
          (exactB I (stOf I []) I.usable) inc).openB ≤ (dfsF I (L.getD inc.v) maxNodes stop feas prune
          I.usable.length I.usable [] (stOf I []) (exactB I (stOf I []) I.usable) inc).v := by
        rw [h3.2.2.2 hc, hi2]
        exact le_trans hi3 h3.1
      cases L with
      | none =>
        simp only [Option.getD] at this h3 ho ⊢
        exact le_trans this (max_le (max_le (le_max_left _ _) (le_trans h3.1 (le_max_left _ _)))
          (le_trans ho (le_max_left _ _)))
      | some U =>
        simp only [Option.getD] at this ho ⊢
        exact le_trans this (max_le (le_refl _) (le_trans ho (le_max_left _ _)))
  · intro s _ i hi
    split_ifs with h
    · simp only [Bool.and_eq_true, decide_eq_true_eq] at h
      exact ⟨⟨Or.inl ⟨rfl, validB_comp I _ _ (usable_nodup I) h.1.1, h.1.2⟩, hi.2.1,
          le_trans hi.2.2 (le_of_lt h.2)⟩,
        ⟨le_of_lt h.2, id, le_refl _, fun _ => rfl⟩, trivial⟩
    · exact ⟨hi, Mono.refl _, trivial⟩
  · by_cases h : feas [] = true
    · left; exact ⟨by simp [v0, h], fN_nil_comp I, h⟩
    · right; exact ⟨rfl, by simp [v0, h]⟩

theorem solveNear_spec (hM : 0 < I.nM) (ref : List EStep) (K : ℕ) (seeds : List (List EStep))
    (L : Option ℤ) (maxNodes : ℕ) (stop : ℕ → Bool) :
    let r := solveNear I ref K seeds L maxNodes stop
    ((fN I r.sched = r.v ∧ Comp I I.usable r.sched ∧ changesN ref r.sched ≤ K) ∨
        (r.sched = [] ∧ r.v = lowV I)) ∧
      (∀ σ, Comp I I.usable σ → changesN ref σ ≤ K → fN I σ ≤ max (max r.v (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ, Comp I I.usable σ → changesN ref σ ≤ K → fN I σ ≤ max r.v (L.getD r.v)) :=
  solveNearCore_spec (withTab I) hM (withTab_prep I) ref K seeds L maxNodes stop

/-- **The verified change-limited optimizer, rational model** (in the style of `solveBB_correct`):
either the result is a schedule with the listed options and candidate caps, within `K` changes of
`ref`, whose `rvalue` is the returned value, or none was found and the value is below every
schedule's; complete or not, no schedule within the limit beats `max (max value L) openB`; if
complete, `max value L`. -/
theorem solveNear_correct {u : ℕ} (hu : 0 < u) {n : ℕ} (hM : I.nM = n + 1) (ref : List EStep) (K : ℕ)
    (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ) (stop : ℕ → Bool) :
    let r := solveNear I ref K seeds L maxNodes stop
    let Ms := fun m : Fin (n + 1) => modelQ I u m
    ((rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (r.sched.map (stepQ u)) = r.v ∧
        Valid I.usable (optsQ I) (r.sched.map (stepQ u)) ∧
        (∀ s ∈ r.sched.map (stepQ u), s.cap ∈ capsQ I u s.tool) ∧ changesN ref r.sched ≤ K) ∨
      (r.sched = [] ∧ ∀ σ : List EStep, (r.v : ℚ) < rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (σ.map (stepQ u)))) ∧
    (∀ σ : List EStep, Comp I I.usable σ → changesN ref σ ≤ K →
      rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (σ.map (stepQ u)) ≤ max (max (r.v : ℚ) (L.getD r.v)) r.openB) ∧
    (r.complete = true → ∀ σ : List EStep, Comp I I.usable σ → changesN ref σ ≤ K →
      rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (σ.map (stepQ u)) ≤ max (r.v : ℚ) (L.getD r.v)) := by
  intro r Ms
  obtain ⟨h1, h3, h4⟩ := solveNear_spec I (by omega) ref K seeds L maxNodes stop
  refine ⟨?_, fun σ hσ hK => ?_, fun hc σ hσ hK => ?_⟩
  · rcases h1 with ⟨a, b, c⟩ | ⟨a, b⟩
    · exact Or.inl ⟨by rw [fN_eq I hu hM]; exact_mod_cast a, (comp_valid I u b).1, (comp_valid I u b).2, c⟩
    · refine Or.inr ⟨a, fun σ => ?_⟩
      rw [fN_eq I hu hM, b]
      exact_mod_cast lowV_lt I (by omega) σ
  · rw [fN_eq I hu hM]; exact_mod_cast h3 σ hσ hK
  · rw [fN_eq I hu hM]; exact_mod_cast h4 hc σ hσ hK

#print axioms changesLB_le
#print axioms lowV_lt
#print axioms dfsF_spec
#print axioms solveNear_correct

end FirstVerdict.Exec
