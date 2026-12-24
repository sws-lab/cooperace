import FirstVerdict.ExecProof.Fast

/-!
# The optimizers are correct

* The search state: `childSt_stOf` (the incremental child state is the state of the extended
  prefix), from `runN_snoc`, `valueN_snoc`, `runList_snoc`.
* The bounds: `exactB_adm` (the node bound, from `bound_admissible` via `valueN_append_le`;
  `exactAbove_iff`: the per-model short-circuit test is `thr < exactB`) and `mem_evalKids` (each
  child's value is its objective; its child bound, computed at the parent, bounds every completion:
  `cb_model`, using that the other tools' bound only falls with the elapsed time).
* The transposition table: `tt_cover` (an entry with the same steps and at least the values in every
  model covers the prefix, from `futureV_perm`), kept sound by the invariant `TTInv`.
* The search runs the fast layer (`ExecProof/Fast.lean`: tables, bucket sweep, carried values per
  model); under `Prep` it is the specification (`cmpT_eq`, `evalKidsB_eq`, `kidStepT_eq`).
* `dfs_spec`: the branch and bound keeps an attained incumbent and a sound table, and every completion
  of the prefix is at most `max (max incumbent L) openB`. If it reports `complete`, `openB` is as
  before.
* `solveBB_spec`, `refOpt_spec` (integer objective) and `solveBB_correct`, `refOpt_correct` (the
  rational model's `rvalue` over the schedules with the instance's options and caps): the returned
  schedule attains the returned value, and (if `complete`, without early stop) no schedule is better.
-/

namespace FirstVerdict.Exec

open FirstVerdict

variable (I : Inst)

/-! ## The state -/

theorem sumBy_eq {α : Type} (l : List α) (f : α → ℤ) : sumBy l f = (l.map f).sum := by
  have : ∀ a : ℤ, l.foldl (fun acc x => acc + f x) a = a + (l.map f).sum := by
    induction l with
    | nil => simp
    | cons x l ih => intro a; simp [ih, add_assoc]
  simp [sumBy, this]

theorem ubTaskF_eq (m : ℕ) (rest : List ℕ) (k el : ℕ) : ubTaskF I m rest k el = ubTaskN I m rest k el := by
  induction rest with
  | nil => rfl
  | cons t r ih => simp [ubTaskF, ubTaskN, ih] at *

theorem childSt_eq (st : St) (s : EStep) :
    childSt I st s = st.map fun x => ⟨x.m, x.g + gainM I x.m s x.run, stepRun I x.m s x.run⟩ := by
  simp [childSt, gainM, sumBy_eq]

theorem exactB_eq (st : St) (rest : List ℕ) :
    exactB I st rest = minL (st.map fun x => x.g + nodeUBN I x.m rest x.run) := by
  simp [exactB, nodeUBN, sumBy_eq, ubTaskF_eq]


theorem runN_snoc (B : ℕ) (x : ActN) : ∀ (el : ℕ) (xs : List ActN),
    runN B el (xs ++ [x]) =
      match runN B el xs with
      | .run e => if x.ok = true ∧ e + x.cost ≤ B then .dec x.score
                  else if e + x.cost < B then .run (e + x.cost) else .out
      | o => o
  | el, [] => by by_cases h : el < B <;> simp [runN, h]
  | el, y :: xs => by
    by_cases h : el < B
    · by_cases h2 : y.ok = true ∧ el + y.cost ≤ B
      · simp only [List.cons_append, runN, h, h2, and_self, ite_true]
      · simp only [List.cons_append, runN, h, h2, ite_true, ite_false]
        exact runN_snoc B x (el + y.cost) xs
    · simp [runN, h]

theorem ok_iff (m k e : ℕ) (s : EStep) :
    ((actN I m k s).ok = true ∧ e + (actN I m k s).cost ≤ I.B) ↔ decides I m s k e = true := by
  simp only [actN, decides, Bool.and_eq_true, decide_eq_true_eq]
  constructor
  · rintro ⟨⟨h1, h2⟩, h3⟩; exact ⟨⟨h1, h2⟩, by rwa [min_eq_left h2] at h3⟩
  · rintro ⟨⟨h1, h2⟩, h3⟩; exact ⟨⟨h1, h2⟩, by rwa [min_eq_left h2]⟩

theorem valueN_snoc (m : ℕ) (σ : List EStep) (s : EStep) :
    valueN I m (σ ++ [s]) = valueN I m σ + gainM I m s (runList I m σ) := by
  simp only [valueN, gainM, runList, sum_filterMap, actsN, List.map_append, List.map_cons,
    List.map_nil, ← List.sum_map_add]
  congr 1
  apply List.map_congr_left
  intro k _
  rw [runN_snoc]
  cases h : runN I.B 0 (List.map (actN I m k) σ) with
  | run e =>
    simp only [Option.elim]
    by_cases hd : decides I m s k e = true
    · rw [if_pos ((ok_iff I m k e s).2 hd)]; simp [OutN.pts, hd, actN]
    · rw [if_neg (mt (ok_iff I m k e s).1 hd)]
      split_ifs <;> simp [OutN.pts, hd]
  | dec v => simp [OutN.pts]
  | out => simp [OutN.pts]

theorem runList_snoc (m : ℕ) (σ : List EStep) (s : EStep) :
    runList I m (σ ++ [s]) = stepRun I m s (runList I m σ) := by
  simp only [runList, stepRun, List.filterMap_filterMap]
  apply List.filterMap_congr
  intro k _
  simp only [actsN, List.map_append, List.map_cons, List.map_nil, runN_snoc]
  cases h : runN I.B 0 (List.map (actN I m k) σ) with
  | run e =>
    dsimp only
    by_cases hd : decides I m s k e = true
    · rw [if_pos ((ok_iff I m k e s).2 hd)]; simp [hd]
    · rw [if_neg (mt (ok_iff I m k e s).1 hd)]
      simp only [Option.bind_some, hd, Bool.false_eq_true, ite_false, actN]
      by_cases hf : e + min (I.time m s.tool k) s.cap < I.B <;> simp [hf]
  | dec v => rfl
  | out => rfl

/-- The incremental child state is the state of the extended prefix. -/
theorem childSt_stOf (σ : List EStep) (s : EStep) :
    childSt I (stOf I σ) s = stOf I (σ ++ [s]) := by
  simp only [childSt_eq, stOf, List.map_map]
  apply List.map_congr_left
  intro m _
  simp [valueN_snoc, runList_snoc]

/-! ## Bounds -/

theorem posN_nonneg (m t k el : ℕ) : 0 ≤ posN I m t k el := by
  unfold posN
  split_ifs with h
  · simp only [Bool.and_eq_true, decide_eq_true_eq] at h; exact le_of_lt h.2
  · exact le_refl _

theorem posN_anti {m t k el el' : ℕ} (h : el ≤ el') : posN I m t k el' ≤ posN I m t k el := by
  by_cases h1 : (accepts (I.U t) (I.verd m t k) && decide (el' + I.time m t k ≤ I.B) &&
      decide (0 < I.score t k)) = true
  · have h2 : (accepts (I.U t) (I.verd m t k) && decide (el + I.time m t k ≤ I.B) &&
        decide (0 < I.score t k)) = true := by
      simp only [Bool.and_eq_true, decide_eq_true_eq] at h1 ⊢
      exact ⟨⟨h1.1.1, by omega⟩, h1.2⟩
    simp only [posN, h1, h2, ite_true]; exact le_refl _
  · simp only [posN, h1]; exact posN_nonneg I m t k el

theorem ubTaskN_nonneg (m : ℕ) (rest : List ℕ) (k el : ℕ) : 0 ≤ ubTaskN I m rest k el := by
  unfold ubTaskN
  induction rest with
  | nil => simp
  | cons t r ih => simp only [List.map_cons, List.foldr_cons]; exact le_max_of_le_right ih

theorem ubTaskN_anti (m : ℕ) (rest : List ℕ) (k : ℕ) {el el' : ℕ} (h : el ≤ el') :
    ubTaskN I m rest k el' ≤ ubTaskN I m rest k el := by
  unfold ubTaskN
  induction rest with
  | nil => simp
  | cons t r ih =>
    simp only [List.map_cons, List.foldr_cons]
    exact max_le_max (posN_anti I h) ih

/-- Schedules over `rest`: tools of `rest`, each at most once, options and caps from the lists. -/
def Comp (rest : List ℕ) (τ : List EStep) : Prop :=
  (∀ s ∈ τ, s.tool ∈ rest ∧ s.acc ∈ I.optsOf s.tool ∧ s.cap ∈ I.capsOf s.tool) ∧
    (τ.map EStep.tool).Nodup

theorem Comp.within {rest : List ℕ} {τ : List EStep} (h : Comp I rest τ) : Within' I rest τ :=
  fun s hs => ⟨(h.1 s hs).1, (h.1 s hs).2.1⟩

theorem Comp.nil_iff {τ : List EStep} : Comp I [] τ ↔ τ = [] := by
  constructor
  · intro h; cases τ with
    | nil => rfl
    | cons s _ => exact absurd (h.1 s (by simp)).1 (by simp)
  · rintro rfl; simp [Comp]

theorem Comp.tail {rest : List ℕ} (hn : rest.Nodup) {s : EStep} {τ : List EStep}
    (h : Comp I rest (s :: τ)) : Comp I (rest.erase s.tool) τ := by
  refine ⟨fun s' hs' => ⟨?_, (h.1 s' (by simp [hs'])).2⟩, (List.nodup_cons.1 h.2).2⟩
  rw [hn.mem_erase_iff]
  refine ⟨?_, (h.1 s' (by simp [hs'])).1⟩
  intro he
  apply (List.nodup_cons.1 h.2).1
  rw [← he]; exact List.mem_map_of_mem hs'

theorem Comp.cons {rest : List ℕ} (hn : rest.Nodup) {s : EStep} {τ : List EStep}
    (ht : s.tool ∈ rest) (ha : s.acc ∈ I.optsOf s.tool) (hc : s.cap ∈ I.capsOf s.tool)
    (h : Comp I (rest.erase s.tool) τ) : Comp I rest (s :: τ) := by
  refine ⟨?_, ?_⟩
  · intro s' hs'
    rcases List.mem_cons.1 hs' with rfl | hs'
    · exact ⟨ht, ha, hc⟩
    · exact ⟨List.mem_of_mem_erase (h.1 s' hs').1, (h.1 s' hs').2⟩
  · refine List.nodup_cons.2 ⟨?_, h.2⟩
    intro hm
    obtain ⟨s', hs', he⟩ := List.mem_map.1 hm
    have := (h.1 s' hs').1
    rw [he] at this
    exact hn.not_mem_erase this

theorem minL_range_ne (hM : 0 < I.nM) {f : ℕ → ℤ} : (List.range I.nM).map f ≠ [] := by
  simp; omega

/-- **The node bound bounds every completion** (robust). -/
theorem exactB_adm (hM : 0 < I.nM) (rest : List ℕ) (σ τ : List EStep) (hτ : Within' I rest τ) :
    fN I (σ ++ τ) ≤ exactB I (stOf I σ) rest := by
  simp only [fN, exactB_eq, stOf, List.map_map]
  apply minL_map_mono (by simp; omega)
  intro m _
  exact valueN_append_le I m rest σ τ hτ

theorem gainAux_eq (m : ℕ) (s : EStep) (rest : List ℕ) (run : List (ℕ × ℕ)) :
    gainAux I m s (mkAux I m rest run) = gainM I m s run := by
  simp [gainAux, mkAux, gainM, List.map_map, Function.comp_def]

theorem cb_model (m : ℕ) (σ : List EStep) (s : EStep) (rest : List ℕ) (τ : List EStep)
    (hτ : Within' I rest τ) :
    valueN I m (σ ++ [s] ++ τ) ≤
      valueN I m σ + cbAux I m rest s (mkAux I m rest (runList I m σ)) := by
  have h1 := valueN_append_le I m rest (σ ++ [s]) τ hτ
  rw [valueN_snoc, runList_snoc] at h1
  refine le_trans h1 ?_
  rw [add_assoc]
  refine add_le_add (le_refl _) ?_
  simp only [gainM, nodeUBN, stepRun, cbAux, mkAux, sum_filterMap, List.map_map,
    ← List.sum_map_add]
  apply List.sum_le_sum
  intro p _
  simp only [Function.comp, hval, ubTaskF_eq]
  by_cases hd : decides I m s p.1 p.2 = true
  · have hd' := hd
    simp only [decides, Bool.and_eq_true, decide_eq_true_eq] at hd'
    simp [hd, hd'.1.2, hd'.1.1, hd'.2]
  · simp only [hd, Bool.false_eq_true, ite_false, zero_add]
    by_cases ht : I.time m s.tool p.1 ≤ s.cap
    · have hacc : ¬ ((accepts s.acc (I.verd m s.tool p.1) && decide (p.2 + I.time m s.tool p.1 ≤ I.B))
          = true) := by
        intro h; apply hd; simp only [decides, Bool.and_eq_true, decide_eq_true_eq] at h ⊢
        exact ⟨⟨h.1, ht⟩, h.2⟩
      rw [if_pos ht, if_neg hacc, min_eq_left ht]
      split_ifs <;> simp
    · have ht' : s.cap ≤ I.time m s.tool p.1 := by omega
      rw [if_neg ht, min_eq_right ht']
      split_ifs with h3
      · exact ubTaskN_anti I m rest p.1 (Nat.le_add_right _ _)
      · exact le_refl _

theorem lt_minL_iff {l : List ℤ} (hne : l ≠ []) {x : ℤ} : x < minL l ↔ ∀ y ∈ l, x < y :=
  ⟨fun h y hy => lt_of_lt_of_le h (minL_le hy), fun h => h _ (minL_mem hne)⟩

/-! ## Relevance compaction: states that omit irrelevant tasks -/

theorem runList_nodup (m : ℕ) (σ : List EStep) : (runList I m σ).Nodup := by
  unfold runList
  refine List.Nodup.filterMap ?_ List.nodup_range
  intro a a' b h1 h2
  revert h1 h2
  cases runN I.B 0 (actsN I m a σ) <;> cases runN I.B 0 (actsN I m a' σ) <;> simp <;>
    intro h1 h2 <;> subst h1 <;> simp_all

theorem sum_sub {f : ℕ × ℕ → ℤ} : ∀ {l' l : List (ℕ × ℕ)}, l'.Sublist l → l.Nodup →
    (∀ p ∈ l, p ∉ l' → f p = 0) → (l'.map f).sum = (l.map f).sum
  | _, _, .slnil, _, _ => rfl
  | l', _, .cons a h, hn, hz => by
    rw [List.nodup_cons] at hn
    have ha : a ∉ l' := fun h' => hn.1 (h.subset h')
    rw [List.map_cons, List.sum_cons, hz a (by simp) ha, zero_add]
    exact sum_sub h hn.2 (fun p hp hp' => hz p (by simp [hp]) hp')
  | _, _, .cons₂ a h, hn, hz => by
    rw [List.nodup_cons] at hn
    rw [List.map_cons, List.map_cons, List.sum_cons, List.sum_cons]
    congr 1
    exact sum_sub h hn.2 (fun p hp hp' => hz p (by simp [hp]) (by
      intro h'; rcases List.mem_cons.1 h' with rfl | h'
      · exact hn.1 hp
      · exact hp' h'))

theorem relB_false {m : ℕ} {rest : List ℕ} {k el : ℕ} (h : relB I m rest k el = false) :
    ∀ b ∈ rest, accepts (I.U b) (I.verd m b k) = true → el + I.time m b k ≤ I.B →
      I.score b k = 0 := by
  intro b hb hacc hfit
  by_contra hs
  have : relB I m rest k el = true := by
    simp only [relB, List.any_eq_true, Bool.and_eq_true, decide_eq_true_eq]
    exact ⟨b, hb, ⟨hacc, hfit⟩, hs⟩
  rw [h] at this; exact absurd this (by simp)

theorem relB_mono {m : ℕ} {rest rest' : List ℕ} {k el el' : ℕ} (h : relB I m rest k el = false)
    (hr : ∀ b ∈ rest', b ∈ rest) (he : el ≤ el') : relB I m rest' k el' = false := by
  cases hc : relB I m rest' k el' with
  | false => rfl
  | true =>
    simp only [relB, List.any_eq_true, Bool.and_eq_true, decide_eq_true_eq] at hc
    obtain ⟨b, hb, ⟨hacc, hfit⟩, hs⟩ := hc
    exact absurd (relB_false I h b (hr b hb) hacc (by omega)) hs

theorem accepts_U {t : ℕ} {a : AccB} (ha : a ∈ I.optsOf t) {v : ℕ} (h : accepts a v = true) :
    accepts (I.U t) v = true := by
  simp only [accepts, Inst.U, Bool.or_eq_true, Bool.and_eq_true, beq_iff_eq, List.any_eq_true] at h ⊢
  rcases h with ⟨h1, h2⟩ | ⟨h1, h2⟩
  · exact Or.inl ⟨h1, a, ha, h2⟩
  · exact Or.inr ⟨h1, a, ha, h2⟩

theorem irrel_ub {m : ℕ} {rest rest' : List ℕ} {k el el' : ℕ} (h : relB I m rest k el = false)
    (hr : ∀ b ∈ rest', b ∈ rest) (he : el ≤ el') : ubTaskN I m rest' k el' = 0 := by
  unfold ubTaskN
  have : ∀ b ∈ rest', posN I m b k el' = 0 := by
    intro b hb
    unfold posN
    split_ifs with hc
    · simp only [Bool.and_eq_true, decide_eq_true_eq] at hc
      have := relB_false I h b (hr b hb) hc.1.1 (by omega)
      omega
    · rfl
  induction rest' with
  | nil => rfl
  | cons b r ih =>
    simp only [List.map_cons, List.foldr_cons]
    rw [this b (by simp), ih (fun b hb => hr b (by simp [hb])) (fun b hb => this b (by simp [hb]))]
    rfl

/-- `st` represents the prefix `σ` for the remaining tools `rest`: per model the value of `σ` and a
sublist of its running tasks that omits only tasks irrelevant for `rest`. -/
def Rep (rest : List ℕ) (σ : List EStep) (st : St) : Prop :=
  ∃ R : ℕ → List (ℕ × ℕ), st = (List.range I.nM).map (fun m => ⟨m, valueN I m σ, R m⟩) ∧
    ∀ m, (R m).Sublist (runList I m σ) ∧
      ∀ p ∈ runList I m σ, p ∉ R m → relB I m rest p.1 p.2 = false

theorem Rep.stOf (rest : List ℕ) (σ : List EStep) : Rep I rest σ (stOf I σ) :=
  ⟨fun m => runList I m σ, rfl, fun _ => ⟨List.Sublist.refl _, fun _ h h' => absurd h h'⟩⟩

theorem Rep.ne (hM : 0 < I.nM) {rest : List ℕ} {σ : List EStep} {st : St} (h : Rep I rest σ st) :
    st ≠ [] := by
  obtain ⟨R, rfl, _⟩ := h; simp; omega

theorem Rep.g {rest : List ℕ} {σ : List EStep} {st : St} (h : Rep I rest σ st) :
    st.map (·.g) = (List.range I.nM).map fun m => valueN I m σ := by
  obtain ⟨R, rfl, _⟩ := h; simp [Function.comp_def]

theorem Rep.cmp {rest : List ℕ} {σ : List EStep} {st : St} (h : Rep I rest σ st) :
    Rep I rest σ (cmp I rest st) := by
  obtain ⟨R, rfl, hR⟩ := h
  refine ⟨fun m => (R m).filter fun p => relB I m rest p.1 p.2, by simp [Exec.cmp, Function.comp_def], ?_⟩
  intro m
  refine ⟨(List.filter_sublist).trans (hR m).1, fun p hp hp' => ?_⟩
  by_cases hin : p ∈ R m
  · by_contra hc
    exact hp' (List.mem_filter.2 ⟨hin, by simpa using hc⟩)
  · exact (hR m).2 p hp hin

theorem gain_rep {rest : List ℕ} {m : ℕ} {σ : List EStep} {R : List (ℕ × ℕ)}
    (hR : R.Sublist (runList I m σ) ∧ ∀ p ∈ runList I m σ, p ∉ R → relB I m rest p.1 p.2 = false)
    {s : EStep} (ht : s.tool ∈ rest) (ha : s.acc ∈ I.optsOf s.tool) :
    gainM I m s R = gainM I m s (runList I m σ) := by
  unfold gainM
  apply sum_sub hR.1 (runList_nodup I m σ)
  intro p hp hp'
  have hz := relB_false I (hR.2 p hp hp')
  split_ifs with hd
  · simp only [decides, Bool.and_eq_true, decide_eq_true_eq] at hd
    exact hz _ ht (accepts_U I ha hd.1.1) hd.2
  · rfl

theorem Rep.child {rest rest' : List ℕ} {σ : List EStep} {st : St} (h : Rep I rest σ st)
    {s : EStep} (ht : s.tool ∈ rest) (ha : s.acc ∈ I.optsOf s.tool) (hr : ∀ b ∈ rest', b ∈ rest) :
    Rep I rest' (σ ++ [s]) (childSt I st s) := by
  obtain ⟨R, rfl, hR⟩ := h
  refine ⟨fun m => stepRun I m s (R m), ?_, ?_⟩
  · simp only [childSt_eq, List.map_map]
    apply List.map_congr_left
    intro m _
    simp only [Function.comp, valueN_snoc, gain_rep I (hR m) ht ha]
  · intro m
    refine ⟨by rw [runList_snoc]; exact (hR m).1.filterMap _, ?_⟩
    intro p' hp' hp''
    rw [runList_snoc] at hp'
    obtain ⟨p, hp, hpe⟩ := List.mem_filterMap.1 hp'
    have hpR : p ∉ R m := fun h' => hp'' (List.mem_filterMap.2 ⟨p, h', hpe⟩)
    have hz := (hR m).2 p hp hpR
    by_cases hd : decides I m s p.1 p.2 = true
    · simp [hd] at hpe
    · simp only [hd, Bool.false_eq_true, ite_false] at hpe
      split_ifs at hpe with hf
      simp only [Option.some.injEq] at hpe; subst hpe
      exact relB_mono I hz hr (Nat.le_add_right _ _)

theorem nodeUB_rep {rest : List ℕ} {m : ℕ} {σ : List EStep} {R : List (ℕ × ℕ)}
    (hR : R.Sublist (runList I m σ) ∧ ∀ p ∈ runList I m σ, p ∉ R → relB I m rest p.1 p.2 = false) :
    nodeUBN I m rest R = nodeUBN I m rest (runList I m σ) := by
  unfold nodeUBN
  exact sum_sub hR.1 (runList_nodup I m σ) (fun p hp hp' =>
    irrel_ub I (hR.2 p hp hp') (fun b hb => hb) (le_refl _))

theorem exactB_rep {rest : List ℕ} {σ : List EStep} {st : St} (h : Rep I rest σ st) :
    exactB I st rest = exactB I (stOf I σ) rest := by
  obtain ⟨R, rfl, hR⟩ := h
  simp only [exactB_eq, stOf, List.map_map]
  congr 1
  apply List.map_congr_left
  intro m _
  simp [nodeUB_rep I (hR m)]

theorem exactAbove_iff (hM : 0 < I.nM) {σ : List EStep} {rest : List ℕ} {st : St}
    (h : Rep I rest σ st) (thr : ℤ) :
    exactAbove I st rest thr = true ↔ thr < exactB I (stOf I σ) rest := by
  rw [← exactB_rep I h, exactB, lt_minL_iff (by simpa using h.ne I hM)]
  simp [exactAbove, List.all_eq_true]

theorem cb_rep {rest : List ℕ} {m : ℕ} {σ : List EStep} {R : List (ℕ × ℕ)}
    (hR : R.Sublist (runList I m σ) ∧ ∀ p ∈ runList I m σ, p ∉ R → relB I m rest p.1 p.2 = false)
    {s : EStep} (ht : s.tool ∈ rest) (ha : s.acc ∈ I.optsOf s.tool) :
    cbAux I m (rest.erase s.tool) s (mkAux I m (rest.erase s.tool) R) =
      cbAux I m (rest.erase s.tool) s (mkAux I m (rest.erase s.tool) (runList I m σ)) := by
  simp only [cbAux, mkAux, List.map_map]
  apply sum_sub hR.1 (runList_nodup I m σ)
  intro p hp hp'
  have hz := hR.2 p hp hp'
  have hsub : ∀ b ∈ rest.erase s.tool, b ∈ rest := fun b hb => List.mem_of_mem_erase hb
  simp only [Function.comp, hval, ubTaskF_eq]
  split_ifs with h1 h2 h3 h4
  · simp only [Bool.and_eq_true, decide_eq_true_eq] at h2
    exact relB_false I hz _ ht (accepts_U I ha h2.1) h2.2
  · exact irrel_ub I hz hsub (Nat.le_add_right _ _)
  · rfl
  · exact irrel_ub I hz hsub (le_refl _)
  · rfl

/-! ## Cap dominance -/

/-- `cap_dominance` in the integer model. -/
theorem cap_dom_N (m : ℕ) (rest : List ℕ) (σ τ : List EStep) (t : ℕ) (a : AccB) {c₁ c₂ : ℕ}
    (h12 : c₁ ≤ c₂) (hW : Within' I rest τ)
    (hgrp : ∀ p ∈ runList I m σ, accepts a (I.verd m t p.1) = true → c₁ < I.time m t p.1 →
      I.time m t p.1 ≤ c₂ → p.2 + I.time m t p.1 ≤ I.B → I.score t p.1 ≤ 0)
    (hsafe : ∀ p ∈ runList I m σ, c₁ < I.time m t p.1 → p.2 + c₁ < I.B →
      ∀ b ∈ rest, accepts (I.U b) (I.verd m b p.1) = true → p.2 + c₁ + I.time m b p.1 ≤ I.B →
        0 ≤ I.score b p.1) :
    valueN I m (σ ++ ⟨t, a, c₂⟩ :: τ) ≤ valueN I m (σ ++ ⟨t, a, c₁⟩ :: τ) := by
  have hu : (0 : ℕ) < 1 := Nat.one_pos
  have hrun : ∀ k ∈ List.range I.nK, ∀ el : ℚ,
      runS ((I.B : ℚ) / (1 : ℕ)) 0 (acts (modelQ I 1 m) k (σ.map (stepQ 1))) = .run el →
      ∃ e : ℕ, el = (e : ℚ) / (1 : ℕ) ∧ (k, e) ∈ runList I m σ := by
    intro k hk el h
    rw [runS_acts_q I hu] at h
    cases hr : runN I.B 0 (actsN I m k σ) with
    | run e =>
      rw [hr] at h; simp only [outQ, Out.run.injEq] at h
      exact ⟨e, h.symm, List.mem_filterMap.2 ⟨k, hk, by simp [hr]⟩⟩
    | dec _ => rw [hr] at h; simp [outQ] at h
    | out => rw [hr] at h; simp [outQ] at h
  have h := cap_dominance (B := ((I.B : ℚ) / (1 : ℕ))) (tasks := List.range I.nK) (M := modelQ I 1 m)
    (U := UQ I) (rest := rest) (σ.map (stepQ 1)) (τ.map (stepQ 1)) t (accQ a)
    (c₁ := (c₁ : ℚ) / (1 : ℕ)) (c₂ := (c₂ : ℚ) / (1 : ℕ)) ((le_q hu).2 h12) (within_q I hW)
    (fun t k => by simp [modelQ]) (fun s hs => by obtain ⟨s, _, rfl⟩ := List.mem_map.1 hs; simp [stepQ])
    (by
      intro k hk el hr hacc h1 h2 h3
      obtain ⟨e, rfl, hp⟩ := hrun k hk el hr
      simp only [modelQ, accepts_q] at hacc h1 h2 h3 ⊢
      rw [lt_q hu] at h1; rw [le_q hu] at h2; rw [add_q, le_q hu] at h3
      exact_mod_cast hgrp (k, e) hp hacc h1 h2 h3)
    (by
      intro k hk el hr h1 h2 b hb hacc h3
      obtain ⟨e, rfl, hp⟩ := hrun k hk el hr
      simp only [modelQ, UQ, accepts_q] at hacc h1 h2 h3 ⊢
      rw [lt_q hu] at h1; rw [add_q, lt_q hu] at h2; rw [add_q, add_q, le_q hu] at h3
      exact_mod_cast hsafe (k, e) hp h1 h2 b hb hacc h3)
  have e1 : (σ ++ ⟨t, a, c₂⟩ :: τ).map (stepQ 1) =
      σ.map (stepQ 1) ++ ⟨t, (c₂ : ℚ) / (1 : ℕ), accQ a⟩ :: τ.map (stepQ 1) := by simp [stepQ]
  have e2 : (σ ++ ⟨t, a, c₁⟩ :: τ).map (stepQ 1) =
      σ.map (stepQ 1) ++ ⟨t, (c₁ : ℚ) / (1 : ℕ), accQ a⟩ :: τ.map (stepQ 1) := by simp [stepQ]
  rw [← e1, ← e2, valueN_eq I hu, valueN_eq I hu] at h
  exact_mod_cast h

theorem le_negT {m : ℕ} {rest : List ℕ} {k b : ℕ} (hb : b ∈ rest)
    (h : accepts (I.U b) (I.verd m b k) = true) (hs : I.score b k < 0) :
    I.B - I.time m b k + 1 ≤ negT I m rest k := by
  induction rest with
  | nil => simp at hb
  | cons b' r ih =>
    simp only [negT]
    rcases List.mem_cons.1 hb with rfl | hb
    · simp [h, hs]
    · split_ifs <;> [exact le_trans (ih hb) (le_max_right _ _); exact ih hb]

theorem le_foldl_max {α : Type} (f : α → ℕ) : ∀ (l : List α) (acc : ℕ),
    acc ≤ l.foldl (fun acc x => max acc (f x)) acc ∧ ∀ x ∈ l, f x ≤ l.foldl (fun acc x => max acc (f x)) acc
  | [], acc => ⟨le_refl _, by simp⟩
  | x :: l, acc => by
    obtain ⟨h1, h2⟩ := le_foldl_max f l (max acc (f x))
    refine ⟨le_trans (le_max_left _ _) h1, fun y hy => ?_⟩
    rcases List.mem_cons.1 hy with rfl | hy
    · exact le_trans (le_max_right _ _) h1
    · exact h2 y hy

theorem le_ustar {st : St} {t : ℕ} {rest : List ℕ} {x : MSt} (hx : x ∈ st) {p : ℕ × ℕ}
    (hp : p ∈ x.run) :
    min (min (I.time x.m t p.1) (I.B - p.2)) (negT I x.m rest p.1 - p.2) ≤ ustar I st t rest := by
  unfold ustar
  have key : ∀ (l : St) (acc : ℕ), acc ≤ l.foldl (fun acc x => x.run.foldl (fun acc p =>
      max acc (min (min (I.time x.m t p.1) (I.B - p.2)) (negT I x.m rest p.1 - p.2))) acc) acc := by
    intro l; induction l with
    | nil => simp
    | cons y l ih => intro acc; simp only [List.foldl_cons]
                     exact le_trans (le_foldl_max _ y.run acc).1 (ih _)
  have : ∀ (l : St) (acc : ℕ), x ∈ l →
      min (min (I.time x.m t p.1) (I.B - p.2)) (negT I x.m rest p.1 - p.2) ≤
        l.foldl (fun acc x => x.run.foldl (fun acc p =>
          max acc (min (min (I.time x.m t p.1) (I.B - p.2)) (negT I x.m rest p.1 - p.2))) acc) acc := by
    intro l; induction l with
    | nil => simp
    | cons y l ih =>
      intro acc hx
      simp only [List.foldl_cons]
      rcases List.mem_cons.1 hx with rfl | hx
      · exact le_trans ((le_foldl_max (fun p => min (min (I.time x.m t p.1) (I.B - p.2))
          (negT I x.m rest p.1 - p.2)) x.run acc).2 p hp) (key l _)
      · exact ih _ hx
  exact this st 0 hx

theorem domWalk_length (us : ℕ) : ∀ (L : List (ℕ × List ℤ)) (lead : Option (ℕ × List ℤ)),
    (domWalk us L lead).length = L.length
  | [], _ => rfl
  | x :: l, some y => by unfold domWalk; split_ifs <;> simp [domWalk_length us l]
  | x :: l, none => by simp [domWalk, domWalk_length us l]

theorem domWalk_spec (us : ℕ) : ∀ (L : List (ℕ × List ℤ)) (lead : Option (ℕ × List ℤ)),
    L.Pairwise (fun x y => x.1 ≤ y.1) → (∀ y, lead = some y → ∀ x ∈ L, y.1 ≤ x.1) →
    ∀ q ∈ L.zip (domWalk us L lead), ∀ d, q.2 = some d → us ≤ d ∧ d ≤ q.1.1 ∧
      ((∃ y, lead = some y ∧ y.1 = d ∧ y.2 = q.1.2) ∨
        ∃ x', (x', none) ∈ L.zip (domWalk us L lead) ∧ x'.1 = d ∧ x'.2 = q.1.2)
  | [], _, _, _, q, hq, _, _ => by simp at hq
  | x :: l, lead, hs, hl, q, hq, d, hd => by
    rw [List.pairwise_cons] at hs
    have new : ∀ q ∈ l.zip (domWalk us l (some x)), ∀ d, q.2 = some d → us ≤ d ∧ d ≤ q.1.1 ∧
        ∃ x', (x', none) ∈ (x :: l).zip (none :: domWalk us l (some x)) ∧ x'.1 = d ∧ x'.2 = q.1.2 := by
      intro q hq d hd
      obtain ⟨h1, h2, h3⟩ := domWalk_spec us l (some x) hs.2
        (fun y hy z hz => by simp at hy; subst hy; exact hs.1 z hz) q hq d hd
      refine ⟨h1, h2, ?_⟩
      rcases h3 with ⟨y, hy, hy1, hy2⟩ | ⟨x', hx', hx1, hx2⟩
      · simp at hy; subst hy; exact ⟨x, by simp, hy1, hy2⟩
      · exact ⟨x', List.mem_cons_of_mem _ hx', hx1, hx2⟩
    cases lead with
    | none =>
      simp only [domWalk, List.zip_cons_cons, List.mem_cons] at hq
      rcases hq with rfl | hq
      · simp at hd
      · obtain ⟨h1, h2, h3⟩ := new q hq d hd
        exact ⟨h1, h2, Or.inr (by simpa [domWalk] using h3)⟩
    | some y =>
      unfold domWalk at hq ⊢
      split_ifs at hq ⊢ with hc
      · simp only [List.zip_cons_cons, List.mem_cons] at hq
        rcases hq with rfl | hq
        · simp only [Option.some.injEq] at hd; subst hd
          exact ⟨hc.1, hl y rfl x (by simp), Or.inl ⟨y, rfl, rfl, hc.2⟩⟩
        · obtain ⟨h1, h2, h3⟩ := domWalk_spec us l (some y) hs.2
            (fun y' hy' z hz => hl y' hy' z (by simp [hz])) q hq d hd
          refine ⟨h1, h2, ?_⟩
          rcases h3 with h3 | ⟨x', hx', hx1, hx2⟩
          · exact Or.inl h3
          · exact Or.inr ⟨x', by simp [hx'], hx1, hx2⟩
      · simp only [List.zip_cons_cons, List.mem_cons] at hq
        rcases hq with rfl | hq
        · simp at hd
        · obtain ⟨h1, h2, h3⟩ := new q hq d hd
          exact ⟨h1, h2, Or.inr h3⟩

theorem sum_eq_pointwise {α : Type} {f g : α → ℤ} : ∀ {l : List α}, (∀ x ∈ l, f x ≤ g x) →
    (l.map f).sum = (l.map g).sum → ∀ x ∈ l, f x = g x
  | [], _, _, x, hx => by simp at hx
  | a :: l, hle, he, x, hx => by
    simp only [List.map_cons, List.sum_cons] at he
    have h1 := hle a (by simp)
    have h2 := List.sum_le_sum (l := l) (fun y hy => hle y (by simp [hy]))
    have ha : f a = g a := by linarith
    rcases List.mem_cons.1 hx with rfl | hx
    · exact ha
    · exact sum_eq_pointwise (fun y hy => hle y (by simp [hy])) (by linarith) x hx

theorem mem_zip_of_mem {α β : Type} : ∀ {l : List α} {l' : List β} {x : α}, x ∈ l →
    l.length = l'.length → ∃ y, (x, y) ∈ l.zip l'
  | [], _, _, h, _ => by simp at h
  | a :: l, b :: l', x, h, hl => by
    rcases List.mem_cons.1 h with rfl | h
    · exact ⟨b, by simp⟩
    · obtain ⟨y, hy⟩ := mem_zip_of_mem h (by simpa using hl)
      exact ⟨y, by simp [hy]⟩
  | _ :: _, [], _, _, hl => by simp at hl

/-- **The children** of a node whose state represents `σ`: each child's value is the objective of
the extended prefix; its child bound bounds every completion within the other remaining tools; and a
dominated child has a non-dominated sibling (same tool and verdicts, its dominating cap) that is at
least as good for every completion (`cap_dominance`). -/
theorem mem_evalKids (hM : 0 < I.nM) {σ : List EStep} {rest : List ℕ} {st : St}
    (hrep : Rep I rest σ st) {e : EStep × ℤ × ℤ × Option ℕ} (he : e ∈ evalKids I st rest) :
    e.1.tool ∈ rest ∧ e.1.acc ∈ I.optsOf e.1.tool ∧ e.1.cap ∈ I.capsOf e.1.tool ∧
      e.2.1 = fN I (σ ++ [e.1]) ∧
      (∀ τ, Within' I (rest.erase e.1.tool) τ → fN I (σ ++ [e.1] ++ τ) ≤ e.2.2.1) ∧
      ∀ d, e.2.2.2 = some d → ∃ e' ∈ evalKids I st rest, e'.1 = ⟨e.1.tool, e.1.acc, d⟩ ∧
        e'.2.2.2 = none ∧ ∀ τ, Within' I (rest.erase e.1.tool) τ →
          fN I (σ ++ [e.1] ++ τ) ≤ fN I (σ ++ [e'.1] ++ τ) := by
  obtain ⟨R, hst, hR⟩ := hrep
  simp only [evalKids, List.mem_flatMap, List.mem_map] at he
  obtain ⟨t, ht, a, ha, ⟨c, o⟩, hco, rfl⟩ := he
  have hc : c ∈ sortCaps (I.capsOf t) := (List.of_mem_zip hco).1
  have hcaps : c ∈ I.capsOf t := by unfold sortCaps at hc; exact List.mem_mergeSort.1 hc
  refine ⟨ht, ha, hcaps, ?_, ?_, ?_⟩
  · subst hst
    simp only [kidVal, fN, List.map_map]
    congr 1
    apply List.map_congr_left
    intro m _
    simp [Function.comp, gainAux_eq, valueN_snoc, gain_rep I (hR m) (s := ⟨t, a, c⟩) ht ha]
  · intro τ hτ
    subst hst
    simp only [kidCb, fN, List.map_map]
    apply minL_map_mono (by simp; omega)
    intro m _
    have := cb_model I m σ ⟨t, a, c⟩ (rest.erase t) τ hτ
    rw [← cb_rep I (hR m) (s := ⟨t, a, c⟩) ht ha] at this
    exact this
  · intro d hd
    simp only at hd
    subst hd
    have hsorted : ((sortCaps (I.capsOf t)).map fun c => (c, kidCnt I st rest ⟨t, a, c⟩)).Pairwise
        (fun x y => x.1 ≤ y.1) := by
      rw [List.pairwise_map]; exact sortCaps_pairwise _
    have hmem : ((c, kidCnt I st rest ⟨t, a, c⟩), some d) ∈
        ((sortCaps (I.capsOf t)).map fun c => (c, kidCnt I st rest ⟨t, a, c⟩)).zip (kidDoms I st rest t a) := by
      rw [List.zip_map_left]; exact List.mem_map.2 ⟨(c, some d), hco, rfl⟩
    obtain ⟨hus, hdc, hor⟩ := domWalk_spec _ _ none hsorted (by simp) _ hmem d rfl
    rcases hor with ⟨y, hy, _⟩ | ⟨x', hx', hx1, hx2⟩
    · simp at hy
    rw [List.zip_map_left, List.mem_map] at hx'
    obtain ⟨⟨c', o'⟩, hco', hxe⟩ := hx'
    simp only [Prod.map, Prod.mk.injEq, id] at hxe
    obtain ⟨hxe1, rfl⟩ := hxe
    subst hxe1
    simp only at hx1 hx2
    subst hx1
    refine ⟨_, List.mem_flatMap.2 ⟨t, ht, List.mem_flatMap.2 ⟨a, ha, List.mem_map.2 ⟨(c', none), hco', rfl⟩⟩⟩,
      rfl, rfl, ?_⟩
    intro τ hτ
    subst hst
    simp only [fN]
    apply minL_map_mono (by simp; omega)
    intro m hm
    rw [List.append_assoc, List.append_assoc, List.singleton_append, List.singleton_append]
    have hm' : m < I.nM := by simpa using hm
    -- equal counts in model m: no positive decision between the caps
    have hcm : posCntAux I m ⟨t, a, c'⟩ (mkAux I m (rest.erase t) (R m)) =
        posCntAux I m ⟨t, a, c⟩ (mkAux I m (rest.erase t) (R m)) := by
      simp only [kidCnt, List.map_map] at hx2
      exact (List.map_inj_left.1 hx2) m hm
    have hpt := sum_eq_pointwise (l := mkAux I m (rest.erase t) (R m))
      (f := fun q => if (decides I m ⟨t, a, c'⟩ q.1 q.2.1 && decide (0 < I.score t q.1)) = true then 1 else 0)
      (g := fun q => if (decides I m ⟨t, a, c⟩ q.1 q.2.1 && decide (0 < I.score t q.1)) = true then 1 else 0)
      (by
        intro q _
        by_cases h1 : (decides I m ⟨t, a, c'⟩ q.1 q.2.1 && decide (0 < I.score t q.1)) = true
        · have h2 : (decides I m ⟨t, a, c⟩ q.1 q.2.1 && decide (0 < I.score t q.1)) = true := by
            simp only [decides, Bool.and_eq_true, decide_eq_true_eq] at h1 ⊢
            exact ⟨⟨⟨h1.1.1.1, le_trans h1.1.1.2 hdc⟩, h1.1.2⟩, h1.2⟩
          simp [h1, h2]
        · simp only [h1, Bool.false_eq_true, ite_false]; split_ifs <;> simp)
      (by simpa [posCntAux] using hcm)
    apply cap_dom_N I m (rest.erase t) σ τ t a hdc hτ
    · intro p hp hacc h1 h2 h3
      by_cases hpR : p ∈ R m
      · have := hpt (p.1, p.2, ubTaskF I m (rest.erase t) p.1 p.2)
          (List.mem_map.2 ⟨p, hpR, rfl⟩)
        by_contra hpos
        push_neg at hpos
        have hd2 : (decides I m ⟨t, a, c⟩ p.1 p.2 && decide (0 < I.score t p.1)) = true := by
          simp only [decides, Bool.and_eq_true, decide_eq_true_eq]; exact ⟨⟨⟨hacc, h2⟩, h3⟩, hpos⟩
        have hd1 : ¬ (decides I m ⟨t, a, c'⟩ p.1 p.2 && decide (0 < I.score t p.1)) = true := by
          simp only [decides, Bool.and_eq_true, decide_eq_true_eq]; omega
        simp [hd2, hd1] at this
      · have := relB_false I ((hR m).2 p hp hpR) t ht (accepts_U I ha hacc) h3
        omega
    · intro p hp h1 h2 b hb hacc h3
      by_cases hpR : p ∈ R m
      · by_contra hneg
        push_neg at hneg
        have hlim := le_ustar I (st := (List.range I.nM).map fun m => (⟨m, valueN I m σ, R m⟩ : MSt))
          (t := t) (rest := rest.erase t) (x := ⟨m, valueN I m σ, R m⟩) (by simp [hm']) hpR
        have hn := le_negT I (m := m) (k := p.1) hb hacc hneg
        simp only at hlim
        omega
      · have := relB_false I ((hR m).2 p hp hpR) b (List.mem_of_mem_erase hb) hacc (by omega)
        omega

theorem evalKids_cover {st : St} {rest : List ℕ} {s : EStep} (ht : s.tool ∈ rest)
    (ha : s.acc ∈ I.optsOf s.tool) (hc : s.cap ∈ I.capsOf s.tool) :
    ∃ e ∈ evalKids I st rest, e.1 = s := by
  have hc' : s.cap ∈ sortCaps (I.capsOf s.tool) := by unfold sortCaps; exact List.mem_mergeSort.2 hc
  obtain ⟨o, ho⟩ := mem_zip_of_mem (l' := kidDoms I st rest s.tool s.acc) hc'
    (by simp [kidDoms, domWalk_length])
  exact ⟨_, List.mem_flatMap.2 ⟨s.tool, ht, List.mem_flatMap.2 ⟨s.acc, ha,
    List.mem_map.2 ⟨(s.cap, o), ho, rfl⟩⟩⟩, rfl⟩

/-! ## The branch and bound -/

/-- The transposition table: every entry `vec` under `key` comes from an explored prefix `σ₀` with
that key and these values in every model, all of whose completions are at most
`max (max v L) openB`. -/
def TTInv (L : ℤ) (inc : Inc) : Prop :=
  ∀ key vec, vec ∈ inc.tt.getD key [] → ∃ σ₀, keyOf σ₀ = key ∧ Comp I I.usable σ₀ ∧
    vec = (List.range I.nM).map (fun m => valueN I m σ₀) ∧
    (∀ τ, Comp I I.usable (σ₀ ++ τ) → fN I (σ₀ ++ τ) ≤ max (max inc.v L) inc.openB)

/-- The incumbent is attained by a schedule over the usable tools, and the table is sound. -/
def Inv (L : ℤ) (inc : Inc) : Prop :=
  fN I inc.sched = inc.v ∧ Comp I I.usable inc.sched ∧ TTInv I L inc

/-- The incumbent and the open bound only rise; `complete` only falls, and the open bound stays
while `complete`. -/
def Mono (i j : Inc) : Prop := i.v ≤ j.v ∧ (j.complete = true → i.complete = true) ∧
  i.openB ≤ j.openB ∧ (j.complete = true → j.openB = i.openB)

theorem Mono.refl (i : Inc) : Mono i i := ⟨le_refl _, id, le_refl _, fun _ => rfl⟩

theorem Mono.trans {i j k : Inc} (h1 : Mono i j) (h2 : Mono j k) : Mono i k :=
  ⟨le_trans h1.1 h2.1, fun h => h1.2.1 (h2.2.1 h), le_trans h1.2.2.1 h2.2.2.1,
    fun h => (h2.2.2.2 h).trans (h1.2.2.2 (h2.2.1 h))⟩

theorem Mono.thr {i j : Inc} (h : Mono i j) (L : ℤ) :
    max (max i.v L) i.openB ≤ max (max j.v L) j.openB :=
  max_le_max (max_le_max h.1 (le_refl _)) h.2.2.1

theorem TTInv.mono {L : ℤ} {i j : Inc} (h : TTInv I L i) (hm : Mono i j) (ht : j.tt = i.tt) :
    TTInv I L j := by
  intro key vec hv
  rw [ht] at hv
  obtain ⟨σ₀, h1, h2, h3, h4⟩ := h key vec hv
  exact ⟨σ₀, h1, h2, h3, fun τ hτ => le_trans (h4 τ hτ) (hm.thr L)⟩

theorem fold_inv {β : Type} (J : Inc → Prop) (P : β → Inc → Prop) (body : Inc → β → Inc)
    (hP : ∀ x i j, P x i → Mono i j → P x j) :
    ∀ (l : List β) (inc : Inc),
      (∀ x ∈ l, ∀ i, J i → J (body i x) ∧ Mono i (body i x) ∧ P x (body i x)) → J inc →
      J (l.foldl body inc) ∧ Mono inc (l.foldl body inc) ∧ ∀ x ∈ l, P x (l.foldl body inc)
  | [], inc, _, hJ => ⟨hJ, Mono.refl _, by simp⟩
  | x :: l, inc, hs, hJ => by
    obtain ⟨h1, h2, h3⟩ := hs x (by simp) inc hJ
    obtain ⟨g1, g2, g3⟩ := fold_inv J P body hP l (body inc x)
      (fun y hy => hs y (by simp [hy])) h1
    refine ⟨g1, Mono.trans h2 g2, ?_⟩
    intro y hy
    rcases List.mem_cons.1 hy with rfl | hy
    · exact hP _ _ _ h3 g2
    · exact g3 y hy

/-- A prefix `σ` with remaining tools `rest`: the completions over `rest` are exactly the
extensions of `σ` that are schedules. -/
def PathOK (σ : List EStep) (rest : List ℕ) : Prop :=
  ∀ τ, Comp I rest τ ↔ Comp I I.usable (σ ++ τ)

theorem PathOK.child {σ : List EStep} {rest : List ℕ} (hn : rest.Nodup) (hp : PathOK I σ rest)
    {s : EStep} (ht : s.tool ∈ rest) (ha : s.acc ∈ I.optsOf s.tool) (hc : s.cap ∈ I.capsOf s.tool) :
    PathOK I (σ ++ [s]) (rest.erase s.tool) := by
  intro τ
  constructor
  · intro hτ
    have := (hp (s :: τ)).1 (Comp.cons I hn ht ha hc hτ)
    simpa using this
  · intro hτ
    exact Comp.tail I hn ((hp (s :: τ)).2 (by simpa using hτ))

theorem Comp.perm {S : List ℕ} {σ σ' : List EStep} (h : Comp I S σ) (hp : σ.Perm σ') :
    Comp I S σ' :=
  ⟨fun s hs => h.1 s (hp.mem_iff.2 hs), (hp.map EStep.tool).nodup_iff.1 h.2⟩

theorem valueN_perm_append {σ σ' : List EStep} (hp : σ.Perm σ') (m : ℕ) (τ : List EStep) :
    valueN I m (σ' ++ τ) - valueN I m σ' = valueN I m (σ ++ τ) - valueN I m σ := by
  have hu : (0 : ℕ) < 1 := Nat.one_pos
  have h := futureV_perm (B := ((I.B : ℚ) / (1 : ℕ))) (tasks := List.range I.nK) (modelQ I 1 m)
    (hp.map (stepQ 1)) (fun t k => by simp [modelQ]) (fun s hs => by
      obtain ⟨s, _, rfl⟩ := List.mem_map.1 hs; simp [stepQ]) (τ.map (stepQ 1))
  have e1 := value_append (B := ((I.B : ℚ) / (1 : ℕ))) (tasks := List.range I.nK) (modelQ I 1 m)
    (σ.map (stepQ 1)) (τ.map (stepQ 1))
  have e2 := value_append (B := ((I.B : ℚ) / (1 : ℕ))) (tasks := List.range I.nK) (modelQ I 1 m)
    (σ'.map (stepQ 1)) (τ.map (stepQ 1))
  rw [← List.map_append, valueN_eq I hu, valueN_eq I hu] at e1 e2
  have : ((valueN I m (σ' ++ τ) - valueN I m σ' : ℤ) : ℚ) =
      ((valueN I m (σ ++ τ) - valueN I m σ : ℤ) : ℚ) := by push_cast; linarith
  exact_mod_cast this

theorem leAll_map {α : Type} {f g : α → ℤ} : ∀ {l : List α}, leAll (l.map f) (l.map g) = true →
    ∀ x ∈ l, f x ≤ g x
  | [], _, x, hx => by simp at hx
  | a :: l, h, x, hx => by
    simp only [List.map_cons, leAll, Bool.and_eq_true, decide_eq_true_eq] at h
    rcases List.mem_cons.1 hx with rfl | hx
    · exact h.1
    · exact leAll_map h.2 x hx

/-- **The transposition cut** (`tt_cut` on the integer model): an entry with the same steps and at
least the values in every model covers the prefix. -/
theorem tt_cover (hM : 0 < I.nM) {L : ℤ} {inc : Inc} (hT : TTInv I L inc) {σ' : List EStep}
    {vec : List ℤ} (hv : vec ∈ inc.tt.getD (keyOf σ') [])
    (hle : leAll ((List.range I.nM).map fun m => valueN I m σ') vec = true)
    (τ : List EStep) (hτ : Comp I I.usable (σ' ++ τ)) :
    fN I (σ' ++ τ) ≤ max (max inc.v L) inc.openB := by
  obtain ⟨σ₀, hk, _, rfl, hcov⟩ := hT _ vec hv
  have hp : σ₀.Perm σ' := by
    have h1 := List.mergeSort_perm σ₀ (fun a b => decide (a.tool ≤ b.tool))
    have h2 := List.mergeSort_perm σ' (fun a b => decide (a.tool ≤ b.tool))
    unfold keyOf at hk
    rw [hk] at h1
    exact h1.symm.trans h2
  refine le_trans ?_ (hcov τ (Comp.perm I hτ (hp.symm.append_right τ)))
  simp only [fN]
  apply minL_map_mono (by simp; omega)
  intro m hm
  have h1 := leAll_map hle m hm
  have h2 := valueN_perm_append I hp m τ
  linarith

theorem leaf_fold (hM : 0 < I.nM) {L : ℤ} {σ : List EStep} {rest : List ℕ} {st : St}
    (hrep : Rep I rest σ st) (hp : PathOK I σ rest) (inc : Inc) (hi : Inv I L inc) :
    let r := (evalKids I st rest).foldl (leafStep σ) inc
    Inv I L r ∧ Mono inc r ∧ ∀ e ∈ evalKids I st rest, e.2.1 ≤ r.v := by
  apply fold_inv (Inv I L) (fun e i => e.2.1 ≤ i.v) (leafStep σ)
    (fun _ _ _ h hm => le_trans h hm.1) _ inc _ hi
  intro e he i hi
  obtain ⟨ht, ha, hc, hv, _⟩ := mem_evalKids I hM hrep he
  unfold leafStep
  split_ifs with h
  · have hm : Mono i { i with v := e.2.1, sched := σ ++ [e.1] } := ⟨le_of_lt h, id, le_refl _, fun _ => rfl⟩
    refine ⟨⟨hv.symm, ?_, TTInv.mono I hi.2.2 hm rfl⟩, hm, le_refl _⟩
    exact (hp [e.1]).1 ⟨fun s hs => by simp at hs; subst hs; exact ⟨ht, ha, hc⟩, by simp⟩
  · exact ⟨hi, Mono.refl _, not_lt.1 h⟩

theorem mem_candsAt {L v : ℤ} {kids : List (EStep × ℤ × ℤ × Option ℕ)} {st : St} {rest : List ℕ}
    {σ : List EStep} {e : EStep × ℤ × ℤ × Option ℕ} :
    e ∈ candsAt I L v kids st rest σ ↔
      e ∈ kids.filter fun e => e.2.2.2.isNone && decide (max v L < e.2.2.1) := by
  have hc : ∀ x, x ∈ candsOf L v kids ↔
      x ∈ kids.filter fun e => e.2.2.2.isNone && decide (max v L < e.2.2.1) :=
    fun x => List.mem_mergeSort
  unfold candsAt
  dsimp only
  split_ifs
  · rw [List.append_eq, List.mem_append, ← hc]
    simp only [List.mem_map, List.mem_mergeSort]
    constructor
    · rintro (⟨x, ⟨y, hy, rfl⟩, rfl⟩ | h)
      · exact List.mem_of_mem_take hy
      · exact List.mem_of_mem_drop h
    · intro h
      rw [← List.take_append_drop 16 (candsOf L v kids), List.mem_append] at h
      rcases h with h | h
      · exact Or.inl ⟨_, ⟨e, h, rfl⟩, rfl⟩
      · exact Or.inr h
  · exact hc e

theorem runList_keys (m : ℕ) (σ : List EStep) :
    (∀ p ∈ runList I m σ, p.1 < I.nK) ∧ (runList I m σ).Pairwise (fun a b => a.1 < b.1) := by
  have hF : ∀ k p, (match runN I.B 0 (actsN I m k σ) with
      | .run e => some (k, e) | _ => none) = some p → p.1 = k := by
    intro k p h; revert h; cases runN I.B 0 (actsN I m k σ) <;> simp <;> intro h <;> subst h <;> rfl
  refine ⟨fun p hp => ?_, ?_⟩
  · obtain ⟨k, hk, he⟩ := List.mem_filterMap.1 hp
    rw [hF k p he]; exact List.mem_range.1 hk
  · refine List.Pairwise.filterMap _ ?_ List.pairwise_lt_range
    intro a a' h b hb b' hb'
    rw [hF a b hb, hF a' b' hb']; exact h

theorem Rep.keys {rest : List ℕ} {σ : List EStep} {st : St} (h : Rep I rest σ st) :
    ∀ x ∈ st, (∀ p ∈ x.run, p.1 < I.nK) ∧ x.run.Pairwise (fun a b => a.1 < b.1) := by
  obtain ⟨R, rfl, hR⟩ := h
  intro x hx
  obtain ⟨m, _, rfl⟩ := List.mem_map.1 hx
  exact ⟨fun p hp => (runList_keys I m σ).1 p ((hR m).1.subset hp), (runList_keys I m σ).2.sublist (hR m).1⟩

theorem childG_eq (st : St) (s : EStep) : childG I st s = (childSt I st s).map (·.g) := by
  simp [childG, childSt, Function.comp_def]

theorem exactAboveP_eq (st : St) (s : EStep) (rest : List ℕ) (thr : ℤ) :
    exactAboveP I st s rest thr = exactAbove I (childSt I st s) rest thr := by
  have hs : ∀ x : MSt, sumBy (stepRun I x.m s x.run) (fun p => ubTaskF I x.m rest p.1 p.2) =
      sumBy x.run (fun p => if decides I x.m s p.1 p.2 then 0
        else if p.2 + min (I.time x.m s.tool p.1) s.cap < I.B
          then ubTaskF I x.m rest p.1 (p.2 + min (I.time x.m s.tool p.1) s.cap) else 0) := by
    intro x
    simp only [sumBy_eq, stepRun, sum_filterMap]
    congr 1
    apply List.map_congr_left
    intro p _
    split_ifs <;> simp
  simp only [exactAboveP, exactAbove, childSt, List.all_map, Function.comp_def, hs]

theorem dfs_succ (L : ℤ) (maxNodes : ℕ) (stop : ℕ → Bool) (useTT : Bool) (fuel : ℕ) (rest : List ℕ)
    (σ : List EStep) (st : St) (bnd : ℤ) (inc : Inc) :
    dfs I L maxNodes stop useTT (fuel + 1) rest σ st bnd inc =
      if maxNodes ≤ inc.nodes || stop inc.nodes then
        { inc with complete := false, openB := max inc.openB bnd } else
      (candsAtT I L ((evalKidsB I (cmpT I rest st) rest).foldl (fun i p => leafStep σ i p.1)
            { inc with nodes := inc.nodes + 1 }).v
          (evalKidsB I (cmpT I rest st) rest) (cmpT I rest st) rest σ).foldl
          (kidStepT I L useTT (dfs I L maxNodes stop useTT fuel) rest σ (cmpT I rest st))
        ((evalKidsB I (cmpT I rest st) rest).foldl (fun i p => leafStep σ i p.1)
          { inc with nodes := inc.nodes + 1 }) :=
  rfl

/-- **The branch and bound**: from a prefix `σ` with a state representing it (`Rep`) and remaining
tools `rest`, `dfs` keeps an attained incumbent and a sound table and only raises the incumbent.
Every completion of `σ` over `rest` is at most `max (max incumbent L) openB`, and if the search
reports `complete`, `openB` is as before (`Mono`). -/
theorem dfs_spec (hM : 0 < I.nM) (hP : Prep I) (L : ℤ) (maxNodes : ℕ) (stop : ℕ → Bool)
    (useTT : Bool) :
    ∀ (fuel : ℕ) (rest : List ℕ) (σ : List EStep) (st : St) (bnd : ℤ) (inc : Inc),
      rest.Nodup → rest.length ≤ fuel → PathOK I σ rest → Rep I rest σ st →
      (∀ τ, Comp I rest τ → fN I (σ ++ τ) ≤ bnd) → Inv I L inc → fN I σ ≤ max inc.v L →
      Inv I L (dfs I L maxNodes stop useTT fuel rest σ st bnd inc) ∧
      Mono inc (dfs I L maxNodes stop useTT fuel rest σ st bnd inc) ∧
      ∀ τ, Comp I rest τ → fN I (σ ++ τ) ≤ max (max (dfs I L maxNodes stop useTT fuel rest σ st bnd inc).v L)
        (dfs I L maxNodes stop useTT fuel rest σ st bnd inc).openB
  | 0, rest, σ, st, _, inc, _, hl, _, _, _, hi, hσ => by
    have : rest = [] := List.eq_nil_of_length_eq_zero (by omega)
    subst this
    refine ⟨hi, Mono.refl _, fun τ hτ => ?_⟩
    rw [(Comp.nil_iff I).1 hτ, List.append_nil]; exact le_trans hσ (le_max_left _ _)
  | fuel + 1, rest, σ, st, bnd, inc, hn, hl, hp, hrep, hb, hi, hσ => by
    have hrep1 := hrep.cmp I
    rw [dfs_succ, cmpT_eq hP, evalKidsB_eq I hP (hrep1.ne I hM)]
    by_cases hN : (maxNodes ≤ inc.nodes || stop inc.nodes) = true
    · rw [if_pos hN]
      have hm : Mono inc { inc with complete := false, openB := max inc.openB bnd } :=
        ⟨le_refl _, fun h => by simp at h, le_max_left _ _, fun h => by simp at h⟩
      exact ⟨⟨hi.1, hi.2.1, TTInv.mono I hi.2.2 hm rfl⟩, hm,
        fun τ hτ => le_trans (hb τ hτ) (le_trans (le_max_right inc.openB bnd) (le_max_right _ _))⟩
    rw [if_neg hN]
    -- the node: count it, raise the incumbent with the leaves, then explore the candidates
    have hm1 : Mono inc { inc with nodes := inc.nodes + 1 } := Mono.refl _
    have hi1 : Inv I L { inc with nodes := inc.nodes + 1 } :=
      ⟨hi.1, hi.2.1, TTInv.mono I hi.2.2 hm1 rfl⟩
    have hlf : ∀ X, ((evalKids I (cmp I rest st) rest).map fun e => (e, childG I (cmp I rest st) e.1)).foldl
        (fun i p => leafStep σ i p.1) X = (evalKids I (cmp I rest st) rest).foldl (leafStep σ) X :=
      fun X => by rw [List.foldl_map]
    rw [hlf]
    obtain ⟨hi2, hm2, hleaf⟩ := leaf_fold I hM hrep1 hp { inc with nodes := inc.nodes + 1 } hi1
    have hkids := fun {e} (he : e ∈ evalKids I (cmp I rest st) rest) => mem_evalKids I hM hrep1 he
    generalize hk : evalKids I (cmp I rest st) rest = kids at hi2 hm2 hleaf hkids ⊢
    generalize hinc2 : kids.foldl (leafStep σ) { inc with nodes := inc.nodes + 1 } = inc2
      at hi2 hm2 hleaf ⊢
    let J : Inc → Prop := fun i => Inv I L i ∧ inc2.v ≤ i.v
    let F : Kid → Kid × List ℤ := fun e => (e, childG I (cmp I rest st) e.1)
    let P : Kid × List ℤ → Inc → Prop := fun p i =>
        ∀ τ, Comp I (rest.erase p.1.1.tool) τ → fN I (σ ++ [p.1.1] ++ τ) ≤ max (max i.v L) i.openB
    have hP' : ∀ p i j, P p i → Mono i j → P p j := by
      intro p i j h hm τ hτ
      exact le_trans (h τ hτ) (hm.thr L)
    have body := fold_inv (β := Kid × List ℤ) J P
      (kidStepT I L useTT (dfs I L maxNodes stop useTT fuel) rest σ (cmp I rest st)) hP'
      (candsAtT I L inc2.v (kids.map F) (cmp I rest st) rest σ) inc2 ?_ ⟨hi2, le_refl _⟩
    · obtain ⟨⟨hir, hvr⟩, hmr, hcov⟩ := body
      refine ⟨hir, Mono.trans hm1 (Mono.trans hm2 hmr), ?_⟩
      intro τ hτ
      -- every non-dominated child is covered
      have hkept : ∀ e ∈ kids, e.2.2.2 = none → ∀ τ', Comp I (rest.erase e.1.tool) τ' →
          fN I (σ ++ [e.1] ++ τ') ≤ max (max (List.foldl
            (kidStepT I L useTT (dfs I L maxNodes stop useTT fuel) rest σ (cmp I rest st)) inc2
            (candsAtT I L inc2.v (kids.map F) (cmp I rest st) rest σ)).v L) (List.foldl
            (kidStepT I L useTT (dfs I L maxNodes stop useTT fuel) rest σ (cmp I rest st)) inc2
            (candsAtT I L inc2.v (kids.map F) (cmp I rest st) rest σ)).openB := by
        intro e he hnone τ' hτ'
        by_cases hcb : max inc2.v L < e.2.2.1
        · exact hcov (F e) ((mem_candsAtT I).2 (List.mem_filter.2 ⟨List.mem_map_of_mem he,
            by simp [F, hnone, hcb]⟩)) τ' hτ'
        · exact le_trans ((hkids he).2.2.2.2.1 τ' (hτ'.within I))
            (le_trans (not_lt.1 hcb) (le_trans (max_le_max hmr.1 (le_refl _)) (le_max_left _ _)))
      cases τ with
      | nil =>
        rw [List.append_nil]
        exact le_trans hσ (le_trans (max_le_max (le_trans hm1.1 (le_trans hm2.1 hmr.1)) (le_refl _))
          (le_max_left _ _))
      | cons s τ' =>
        obtain ⟨ht, ha, hcp⟩ := hτ.1 s (by simp)
        have hτ' := Comp.tail I hn hτ
        obtain ⟨e, he, rfl⟩ := evalKids_cover I (st := cmp I rest st) ht ha hcp
        rw [hk] at he
        have hs : σ ++ e.1 :: τ' = σ ++ [e.1] ++ τ' := by simp
        rw [hs]
        cases hd : e.2.2.2 with
        | none => exact hkept e he hd τ' hτ'
        | some d =>
          obtain ⟨e', he', he'1, he'2, hdom⟩ := (hkids he).2.2.2.2.2 d hd
          refine le_trans (hdom τ' (hτ'.within I)) (hkept e' he' he'2 τ' ?_)
          rw [he'1]; exact hτ'
    · intro p hpm i ⟨hi, hvi⟩
      obtain ⟨e, he'', rfl⟩ := List.mem_map.1 (List.mem_filter.1 ((mem_candsAtT I).1 hpm)).1
      obtain ⟨ht, ha, hcp, hv, hcb, _⟩ := hkids he''
      have hpc := PathOK.child I hn hp ht ha hcp
      have hrep2 : Rep I (rest.erase e.1.tool) (σ ++ [e.1]) (childSt I (cmp I rest st) e.1) :=
        hrep1.child I ht ha (fun b hb => List.mem_of_mem_erase hb)
      -- the child after the node-bound cut or the search, before the table update
      have hinner : ∀ X : Inc, X = (if exactAbove I (childSt I (cmp I rest st) e.1) (rest.erase e.1.tool)
            (max i.v L)
          then dfs I L maxNodes stop useTT fuel (rest.erase e.1.tool) (σ ++ [e.1])
            (childSt I (cmp I rest st) e.1) e.2.2.1 i
          else i) → Inv I L X ∧ Mono i X ∧ P (F e) X := by
        intro X hX
        subst hX
        split_ifs with h2
        · obtain ⟨r1, r2, r3⟩ := dfs_spec hM hP L maxNodes stop useTT fuel (rest.erase e.1.tool) (σ ++ [e.1])
            _ _ i (hn.erase _) (by rw [List.length_erase_of_mem ht]; omega) hpc hrep2
            (fun τ hτ => hcb τ (hτ.within I))
            hi (by rw [← hv]; exact le_trans (hleaf e he'') (le_trans hvi (le_max_left _ _)))
          exact ⟨r1, r2, fun τ hτ => r3 τ hτ⟩
        · refine ⟨hi, Mono.refl _, fun τ hτ => ?_⟩
          rw [exactAbove_iff I hM hrep2] at h2
          exact le_trans (exactB_adm I hM _ _ _ (hτ.within I)) (le_trans (not_lt.1 h2) (le_max_left _ _))
      -- the table update keeps the invariant
      have hupd : ∀ X : Inc, Inv I L X ∧ Mono i X ∧ P (F e) X →
          ∀ Y : Inc, Y = (if (useTT && decide (X.tt.size < I.ttMax)) = true then
            { X with tt := (X.tt.insert (keyOf (σ ++ [e.1]))
              ((childSt I (cmp I rest st) e.1).map (·.g) :: X.tt.getD (keyOf (σ ++ [e.1])) [])) }
            else X) →
          J Y ∧ Mono i Y ∧ P (F e) Y := by
        intro X ⟨hX1, hX2, hX3⟩ Y hY
        subst hY
        split_ifs with hu
        · refine ⟨⟨⟨hX1.1, hX1.2.1, ?_⟩, le_trans hvi hX2.1⟩, hX2, hX3⟩
          intro key vec hvec
          simp only [Std.HashMap.getD_insert] at hvec
          split_ifs at hvec with hkey
          · rcases List.mem_cons.1 hvec with rfl | hvec
            · refine ⟨σ ++ [e.1], eq_of_beq hkey, by simpa using (hpc []).1 (by simp [Comp]),
                hrep2.g I, ?_⟩
              intro τ hτ
              exact hX3 τ ((hpc τ).2 hτ)
            · rw [eq_of_beq hkey] at hvec
              exact hX1.2.2 key vec hvec
          · exact hX1.2.2 key vec hvec
        · exact ⟨⟨hX1, le_trans hvi hX2.1⟩, hX2, hX3⟩
      show J (kidStepT I L useTT (dfs I L maxNodes stop useTT fuel) rest σ (cmp I rest st) i (F e)) ∧ _ ∧ _
      rw [kidStepT_eq I hP]
      dsimp only [kidStep]
      rw [childG_eq, exactAboveP_eq]
      by_cases h1 : max i.v L < e.2.2.1
      · rw [if_pos h1]
        by_cases hT : (useTT && ((i.tt.getD (keyOf (σ ++ [e.1])) []).any
            fun p => leAll ((childSt I (cmp I rest st) e.1).map (·.g)) p)) = true
        · rw [if_pos hT]
          refine ⟨⟨hi, hvi⟩, Mono.refl _, fun τ hτ => ?_⟩
          simp only [Bool.and_eq_true, List.any_eq_true] at hT
          obtain ⟨_, vec, hvec, hle⟩ := hT
          rw [hrep2.g I] at hle
          rw [List.append_assoc]
          refine le_trans (le_of_eq (by rw [List.append_assoc])) (tt_cover I hM hi.2.2 hvec hle τ ?_)
          exact (hpc τ).1 hτ
        · rw [if_neg hT]
          exact hupd _ (hinner _ rfl) _ rfl
      · rw [if_neg h1]
        refine ⟨⟨hi, hvi⟩, Mono.refl _, fun τ hτ => ?_⟩
        exact le_trans (hcb τ (hτ.within I)) (le_trans (not_lt.1 h1) (le_max_left _ _))

theorem validB_comp : ∀ (rest : List ℕ) (σ : List EStep), rest.Nodup → validB I rest σ = true →
    Comp I rest σ
  | _, [], _, _ => ⟨by simp, by simp⟩
  | rest, s :: σ, hn, h => by
    simp only [validB, Bool.and_eq_true, List.contains_iff_mem] at h
    exact Comp.cons I hn h.1.1.1 h.1.1.2 h.1.2 (validB_comp _ σ (hn.erase _) h.2)

theorem usable_nodup : I.usable.Nodup := List.Nodup.filter _ List.nodup_range

theorem fN_nil_comp : Comp I I.usable [] := ⟨by simp, by simp⟩

/-- **The verified optimizer** (integer objective): the returned schedule is a schedule over the
usable tools with value `r.v`; if `complete`, no schedule is better than `max r.v L` (`L = none`:
than `r.v`, the optimum). With or without the transposition table. -/
theorem solveCore_spec (hM : 0 < I.nM) (hP : Prep I) (seeds : List (List EStep))
    (L : Option ℤ) (maxNodes : ℕ) (useTT : Bool) (stop : ℕ → Bool) :
    let r := solveCore I seeds L maxNodes useTT stop
    fN I r.sched = r.v ∧ Comp I I.usable r.sched ∧ fN I [] ≤ r.v ∧
      (∀ σ, Comp I I.usable σ → fN I σ ≤ max (max r.v (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ, Comp I I.usable σ → fN I σ ≤ max r.v (L.getD r.v)) := by
  intro r
  have hs := fold_inv (fun i => fN I i.sched = i.v ∧ Comp I I.usable i.sched ∧ i.tt = {} ∧
      i.openB = fN I [])
    (fun (_ : List EStep) (_ : Inc) => True)
    (fun inc s => if validB I I.usable s && decide (inc.v < fN I s) then
      { inc with v := fN I s, sched := s } else inc) (fun _ _ _ _ _ => trivial)
    seeds ⟨fN I [], [], 0, true, {}, fN I []⟩ ?_ ⟨rfl, fN_nil_comp I, rfl, rfl⟩
  · obtain ⟨⟨hi1, hi2, hi3, hi4⟩, hm, _⟩ := hs
    generalize hinc : seeds.foldl _ _ = inc at hi1 hi2 hi3 hi4 hm
    have hT : TTInv I (L.getD inc.v) inc := by
      intro key vec hv; rw [hi3] at hv; simp at hv
    have hd := dfs_spec I hM hP (L.getD inc.v) maxNodes stop useTT I.usable.length I.usable []
      (stOf I []) (exactB I (stOf I []) I.usable) inc
      (usable_nodup I) (le_refl _) (fun τ => by simp) (Rep.stOf I _ _)
      (fun τ hτ => exactB_adm I hM _ _ _ (hτ.within I)) ⟨hi1, hi2, hT⟩
      (by simpa using le_max_of_le_left hm.1)
    have hr : r = dfs I (L.getD inc.v) maxNodes stop useTT I.usable.length I.usable [] (stOf I [])
        (exactB I (stOf I []) I.usable) inc := by
      simp only [r, solveCore]; rw [hinc, exactBT_eq I hP]
    rw [hr]
    obtain ⟨⟨h1, h2, _⟩, h3, h4⟩ := hd
    refine ⟨h1, h2, le_trans (by simpa using hm.1) h3.1, fun σ hσ => ?_, fun hc σ hσ => ?_⟩
    · have := h4 σ hσ
      simp only [List.nil_append] at this
      cases L with
      | none =>
        simp only [Option.getD] at this h3 ⊢
        exact le_trans this (max_le_max (max_le_max (le_refl _) h3.1) (le_refl _))
      | some U => simpa using this
    · have := h4 σ hσ
      simp only [List.nil_append] at this
      have ho : (dfs I (L.getD inc.v) maxNodes stop useTT I.usable.length I.usable [] (stOf I [])
          (exactB I (stOf I []) I.usable) inc).openB ≤ (dfs I (L.getD inc.v) maxNodes stop useTT
          I.usable.length I.usable [] (stOf I []) (exactB I (stOf I []) I.usable) inc).v := by
        rw [h3.2.2.2 hc, hi4]
        exact le_trans (by simpa using hm.1) h3.1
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
      exact ⟨⟨rfl, validB_comp I _ _ (usable_nodup I) h.1, hi.2.2.1, hi.2.2.2⟩,
        ⟨le_of_lt h.2, id, le_refl _, fun _ => rfl⟩, trivial⟩
    · exact ⟨hi, Mono.refl _, trivial⟩

/-- **The verified optimizer** (integer objective): the returned schedule is a schedule over the
usable tools with value `r.v`; if `complete`, no schedule is better than `max r.v L` (`L = none`:
than `r.v`, the optimum). With or without the transposition table, for any stop function. -/
theorem solveBB_spec (hM : 0 < I.nM) (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ)
    (useTT : Bool) (stop : ℕ → Bool) :
    let r := solveBB I seeds L maxNodes useTT stop
    fN I r.sched = r.v ∧ Comp I I.usable r.sched ∧ fN I [] ≤ r.v ∧
      (∀ σ, Comp I I.usable σ → fN I σ ≤ max (max r.v (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ, Comp I I.usable σ → fN I σ ≤ max r.v (L.getD r.v)) :=
  solveCore_spec (withTab I) hM (withTab_prep I) seeds L maxNodes useTT stop

/-! ## The reference optimizer -/

theorem mem_allSchedsN : ∀ (n : ℕ) (avail : List ℕ) (σ : List EStep),
    Comp I avail σ → σ.length ≤ n → σ ∈ allSchedsN I n avail
  | 0, _, [], _, _ => by simp [allSchedsN]
  | _ + 1, _, [], _, _ => by simp [allSchedsN]
  | 0, _, _ :: _, _, hl => by simp at hl
  | n + 1, avail, s :: σ, h, hl => by
    simp only [allSchedsN, List.mem_cons, List.mem_flatMap, List.mem_map]
    right
    obtain ⟨ht, ha, hc⟩ := h.1 s (by simp)
    refine ⟨s.tool, ht, s.acc, ha, s.cap, hc, σ, ?_, rfl⟩
    refine mem_allSchedsN n _ σ ⟨fun s' hs' => ⟨?_, (h.1 s' (by simp [hs'])).2⟩,
      (List.nodup_cons.1 h.2).2⟩ (by simpa using hl)
    refine (List.mem_erase_of_ne ?_).2 (h.1 s' (by simp [hs'])).1
    intro he; apply (List.nodup_cons.1 h.2).1; rw [← he]; exact List.mem_map_of_mem hs'

theorem allSchedsN_comp : ∀ (n : ℕ) (avail : List ℕ) (σ : List EStep), avail.Nodup →
    σ ∈ allSchedsN I n avail → Comp I avail σ
  | 0, _, σ, _, h => by simp [allSchedsN] at h; subst h; exact ⟨by simp, by simp⟩
  | n + 1, avail, σ, hn, h => by
    simp only [allSchedsN, List.mem_cons, List.mem_flatMap, List.mem_map] at h
    rcases h with rfl | ⟨t, ht, a, ha, c, hc, σ', hσ', rfl⟩
    · exact ⟨by simp, by simp⟩
    · exact Comp.cons I hn ht ha hc (allSchedsN_comp n _ σ' (hn.erase _) hσ')

theorem bestOf_spec : ∀ l : List (List EStep),
    fN I (bestOf I l).2 = (bestOf I l).1 ∧ ((bestOf I l).2 = [] ∨ (bestOf I l).2 ∈ l) ∧
      ∀ σ ∈ l, fN I σ ≤ (bestOf I l).1
  | [] => ⟨rfl, Or.inl rfl, by simp⟩
  | σ :: l => by
    obtain ⟨h1, h2, h3⟩ := bestOf_spec l
    simp only [bestOf]
    split_ifs with h
    · refine ⟨rfl, Or.inr (by simp), ?_⟩
      intro σ' hσ'
      rcases List.mem_cons.1 hσ' with rfl | hσ'
      · exact le_refl _
      · exact le_trans (h3 σ' hσ') (le_of_lt h)
    · refine ⟨h1, ?_, ?_⟩
      · rcases h2 with h2 | h2
        · exact Or.inl h2
        · exact Or.inr (List.mem_cons_of_mem _ h2)
      · intro σ' hσ'
        rcases List.mem_cons.1 hσ' with rfl | hσ'
        · exact not_lt.1 h
        · exact h3 σ' hσ'

theorem Comp.length_le {rest : List ℕ} {σ : List EStep} (h : Comp I rest σ) :
    σ.length ≤ rest.length := by
  have := List.Nodup.length_le_of_subset h.2 (l₂ := rest) (fun t ht => by
    simp only [List.mem_map] at ht; obtain ⟨s, hs, rfl⟩ := ht; exact (h.1 s hs).1)
  simpa using this

/-- **The reference optimizer** (integer objective): its schedule is a schedule with value its
result, and no schedule is better. -/
theorem refOpt_spec :
    fN I (refOpt I).2 = (refOpt I).1 ∧ Comp I I.usable (refOpt I).2 ∧
      ∀ σ, Comp I I.usable σ → fN I σ ≤ (refOpt I).1 := by
  obtain ⟨h1, h2, h3⟩ := bestOf_spec I (allSchedsN I I.usable.length I.usable)
  refine ⟨h1, ?_, fun σ hσ => h3 σ (mem_allSchedsN I _ _ σ hσ (hσ.length_le I))⟩
  rcases h2 with h2 | h2
  · simp only [refOpt]; rw [h2]; exact ⟨by simp, by simp⟩
  · exact allSchedsN_comp I _ _ _ (usable_nodup I) h2

/-! ## In the rational model -/

/-- The options and candidate caps of the instance as rational schedule data. -/
def optsQ (t : ℕ) : List Acc := (I.optsOf t).map accQ

def capsQ (u : ℕ) (t : ℕ) : List ℚ := (I.capsOf t).map fun c : ℕ => (c : ℚ) / u

theorem comp_valid (u : ℕ) {σ : List EStep} (h : Comp I I.usable σ) :
    Valid I.usable (optsQ I) (σ.map (stepQ u)) ∧ ∀ s ∈ σ.map (stepQ u), s.cap ∈ capsQ I u s.tool := by
  refine ⟨⟨?_, ?_⟩, ?_⟩
  · intro s hs
    obtain ⟨s, hs', rfl⟩ := List.mem_map.1 hs
    exact ⟨(h.1 s hs').1, List.mem_map_of_mem (h.1 s hs').2.1, by simp [stepQ]; positivity⟩
  · simpa [List.map_map, Function.comp_def, stepQ] using h.2
  · intro s hs
    obtain ⟨s, hs', rfl⟩ := List.mem_map.1 hs
    simp only [capsQ, stepQ]
    exact List.mem_map.2 ⟨s.cap, (h.1 s hs').2.2, rfl⟩

theorem valid_comp (u : ℕ) : ∀ (σ : List (Step ℕ)), Valid I.usable (optsQ I) σ →
    (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) → ∃ σN, Comp I I.usable σN ∧ σN.map (stepQ u) = σ
  | [], _, _ => ⟨[], ⟨by simp, by simp⟩, rfl⟩
  | s :: σ, hv, hc => by
    obtain ⟨ht, ha, _⟩ := hv.1 s (by simp)
    obtain ⟨a, ha', hae⟩ := List.mem_map.1 ha
    obtain ⟨c, hc', hce⟩ := List.mem_map.1 (hc s (by simp))
    obtain ⟨σN, hN, he⟩ := valid_comp u σ ⟨fun s' hs' => hv.1 s' (by simp [hs']),
      (List.nodup_cons.1 hv.2).2⟩ (fun s' hs' => hc s' (by simp [hs']))
    refine ⟨⟨s.tool, a, c⟩ :: σN, ⟨?_, ?_⟩, ?_⟩
    · intro s' hs'
      rcases List.mem_cons.1 hs' with rfl | hs'
      · exact ⟨ht, ha', hc'⟩
      · exact hN.1 s' hs'
    · have h1 : σN.map EStep.tool = σ.map Step.tool := by
        rw [← he]; simp [List.map_map, Function.comp_def, stepQ]
      simpa [h1] using hv.2
    · simp only [List.map_cons, he]
      cases s; simp_all [stepQ]

/-- **The verified optimizer, rational model**: with `u > 0` units per second and `n + 1` models,
the schedule returned by `solveBB` is a schedule over the usable tools with the listed options and
candidate caps whose robust value (`rvalue`, budget `B / u`) is `r.v`; if `complete`, every such
schedule has `rvalue ≤ max r.v (L.getD r.v)`, so without an early-stop level `r.v` is the maximum; complete
or not, every such schedule has `rvalue ≤ max (max r.v (L.getD r.v)) r.openB` (the open bound). -/
theorem solveBB_correct {u : ℕ} (hu : 0 < u) {n : ℕ} (hM : I.nM = n + 1)
    (seeds : List (List EStep)) (L : Option ℤ) (maxNodes : ℕ) (useTT : Bool) (stop : ℕ → Bool) :
    let r := solveBB I seeds L maxNodes useTT stop
    let Ms := fun m : Fin (n + 1) => modelQ I u m
    rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms (r.sched.map (stepQ u)) = r.v ∧
      Valid I.usable (optsQ I) (r.sched.map (stepQ u)) ∧
      (∀ s ∈ r.sched.map (stepQ u), s.cap ∈ capsQ I u s.tool) ∧
      (∀ σ : List (Step ℕ), Valid I.usable (optsQ I) σ → (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ max (max (r.v : ℚ) (L.getD r.v)) r.openB) ∧
      (r.complete = true → ∀ σ : List (Step ℕ), Valid I.usable (optsQ I) σ →
        (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ max (r.v : ℚ) (L.getD r.v)) := by
  intro r Ms
  obtain ⟨h1, h2, _, h3, h4⟩ := solveBB_spec I (by omega) seeds L maxNodes useTT stop
  refine ⟨by rw [fN_eq I hu hM]; exact_mod_cast h1, (comp_valid I u h2).1, (comp_valid I u h2).2, ?_, ?_⟩
  · intro σ hv hcap
    obtain ⟨σN, hN, rfl⟩ := valid_comp I u σ hv hcap
    rw [fN_eq I hu hM]
    have := h3 σN hN
    exact_mod_cast this
  · intro hc σ hv hcap
    obtain ⟨σN, hN, rfl⟩ := valid_comp I u σ hv hcap
    rw [fN_eq I hu hM]
    have := h4 hc σN hN
    exact_mod_cast this

/-- **The reference optimizer, rational model**: `refOpt` returns the maximum of `rvalue` over the
schedules with the listed options and candidate caps, and a schedule attaining it. -/
theorem refOpt_correct {u : ℕ} (hu : 0 < u) {n : ℕ} (hM : I.nM = n + 1) :
    let Ms := fun m : Fin (n + 1) => modelQ I u m
    rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms ((refOpt I).2.map (stepQ u)) = (refOpt I).1 ∧
      Valid I.usable (optsQ I) ((refOpt I).2.map (stepQ u)) ∧
      (∀ s ∈ (refOpt I).2.map (stepQ u), s.cap ∈ capsQ I u s.tool) ∧
      (∀ σ : List (Step ℕ), Valid I.usable (optsQ I) σ → (∀ s ∈ σ, s.cap ∈ capsQ I u s.tool) →
        rvalue ((I.B : ℚ) / u) (List.range I.nK) Ms σ ≤ (refOpt I).1) := by
  intro Ms
  obtain ⟨h1, h2, h3⟩ := refOpt_spec I
  refine ⟨by rw [fN_eq I hu hM]; exact_mod_cast h1, (comp_valid I u h2).1, (comp_valid I u h2).2, ?_⟩
  intro σ hv hcap
  obtain ⟨σN, hN, rfl⟩ := valid_comp I u σ hv hcap
  rw [fN_eq I hu hM]
  exact_mod_cast h3 σN hN

#print axioms valueN_eq
#print axioms fN_eq
#print axioms valueN_append_le
#print axioms childSt_stOf
#print axioms evalKidsF_eq
#print axioms evalKidsB_eq
#print axioms kidStepT_eq
#print axioms cmpT_eq
#print axioms cap_dom_N
#print axioms exactB_rep
#print axioms tt_cover
#print axioms mem_evalKids
#print axioms dfs_spec
#print axioms solveBB_correct
#print axioms refOpt_correct

end FirstVerdict.Exec
