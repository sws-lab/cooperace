import FirstVerdict.ExecProof.Scale

/-!
# The sweep computes the children's sums

`evalKidsF` computes the children of a node by sorted sweeps: per tool option and model, the value
gains and child bounds of all caps in one pass over the decidable tasks sorted by time (`sweep`).
`evalKidsF_eq`: it returns exactly the list `evalKids`, which sums over the running tasks once per
child. The search runs the bucket sweep of `ExecProof/Fast.lean` instead, whose proof uses these
lemmas of this file: `hval_events`, `sum_flatMap_ite`, `sumBy_eq'`, `colZip_map`, `minZip_map`,
`zip_map_self`, `sortCaps_pairwise`.
-/

namespace FirstVerdict.Exec

theorem takeWhile_eq_filter {c : ℕ} : ∀ {ds : List (ℕ × ℤ)}, ds.Pairwise (fun a b => a.1 ≤ b.1) →
    ds.takeWhile (fun d => decide (d.1 ≤ c)) = ds.filter (fun d => decide (d.1 ≤ c))
  | [], _ => rfl
  | d :: ds, h => by
    rw [List.pairwise_cons] at h
    by_cases hd : d.1 ≤ c
    · simp [List.takeWhile_cons, List.filter_cons, hd, takeWhile_eq_filter h.2]
    · simp only [List.takeWhile_cons, List.filter_cons, hd, decide_false, Bool.false_eq_true,
        ite_false]
      symm; rw [List.filter_eq_nil_iff]
      intro a ha; have := h.1 a ha; simp only [decide_eq_true_eq]; omega

theorem sum_split {c c' : ℕ} (hcc : c ≤ c') {ds : List (ℕ × ℤ)}
    (hd : ds.Pairwise (fun a b => a.1 ≤ b.1)) :
    ((ds.filter fun d => decide (d.1 ≤ c')).map (·.2)).sum =
      ((ds.filter fun d => decide (d.1 ≤ c)).map (·.2)).sum +
      (((ds.dropWhile fun d => decide (d.1 ≤ c)).filter fun d => decide (d.1 ≤ c')).map (·.2)).sum := by
  have e := List.takeWhile_append_dropWhile (p := fun d : ℕ × ℤ => decide (d.1 ≤ c)) (l := ds)
  conv_lhs => rw [← e]
  rw [List.filter_append, List.map_append, List.sum_append]
  congr 2
  rw [List.filter_eq_self.2, takeWhile_eq_filter hd]
  intro a ha
  rw [takeWhile_eq_filter hd] at ha
  have := (List.mem_filter.1 ha).2
  simp only [decide_eq_true_eq] at this ⊢; omega

theorem takeSum_eq (c : ℕ) : ∀ (ds : List (ℕ × ℤ)) (acc : ℤ),
    takeSum c ds acc = (acc + ((ds.takeWhile fun d => decide (d.1 ≤ c)).map (·.2)).sum,
      ds.dropWhile fun d => decide (d.1 ≤ c))
  | [], acc => by simp [takeSum]
  | d :: ds, acc => by
    by_cases h : d.1 ≤ c
    · simp [takeSum, h, takeSum_eq c ds, add_assoc]
    · simp [takeSum, h]

theorem sweep_eq : ∀ (cs : List ℕ) (ds : List (ℕ × ℤ)) (acc : ℤ), cs.Pairwise (· ≤ ·) →
    ds.Pairwise (fun a b => a.1 ≤ b.1) →
    sweep cs ds acc = cs.map fun c => acc + ((ds.filter fun d => decide (d.1 ≤ c)).map (·.2)).sum
  | [], _, _, _, _ => rfl
  | c :: cs, ds, acc, hc, hd => by
    rw [List.pairwise_cons] at hc
    simp only [sweep, List.map_cons, takeSum_eq]
    rw [takeWhile_eq_filter hd]
    congr 1
    rw [sweep_eq cs _ _ hc.2 (hd.sublist (List.dropWhile_sublist _))]
    apply List.map_congr_left
    intro c' hc'
    rw [sum_split (hc.1 c' hc') hd, add_assoc]

theorem sum_filter_ite {α : Type} (l : List α) (p : α → Bool) (f : α → ℤ) :
    ((l.filter p).map f).sum = (l.map fun x => if p x = true then f x else 0).sum := by
  induction l with
  | nil => simp
  | cons a l ih => by_cases h : p a = true <;> simp [h, ih]

theorem sum_perm {α : Type} {l l' : List α} (h : l.Perm l') (f : α → ℤ) :
    (l.map f).sum = (l'.map f).sum := (h.map f).sum_eq

theorem sortKey_pairwise (l : List (ℕ × ℤ)) : (sortKey l).Pairwise (fun a b => a.1 ≤ b.1) := by
  have := List.pairwise_mergeSort (le := fun a b : ℕ × ℤ => decide (a.1 ≤ b.1))
    (fun a b c h1 h2 => by simp only [decide_eq_true_eq] at *; omega)
    (fun a b => by simp only [Bool.or_eq_true, decide_eq_true_eq]; omega) l
  exact this.imp (by simp)

theorem sortCaps_pairwise (l : List ℕ) : (sortCaps l).Pairwise (· ≤ ·) := by
  have := List.pairwise_mergeSort (le := fun a b : ℕ => decide (a ≤ b))
    (fun a b c h1 h2 => by simp only [decide_eq_true_eq] at *; omega)
    (fun a b => by simp only [Bool.or_eq_true, decide_eq_true_eq]; omega) l
  exact this.imp (by simp)

theorem sum_sortKey (l : List (ℕ × ℤ)) (c : ℕ) :
    (((sortKey l).filter fun d => decide (d.1 ≤ c)).map (·.2)).sum =
      (l.map fun d => if d.1 ≤ c then d.2 else 0).sum := by
  have hp : (sortKey l).Perm l := List.mergeSort_perm _ _
  rw [sum_perm (hp.filter _), sum_filter_ite]
  simp

variable (I : Inst)

theorem w_sweep (m t : ℕ) (a : AccB) (aux : Aux) (w : ℕ → ℤ) (cs : List ℕ)
    (hc : cs.Pairwise (· ≤ ·)) :
    sweep cs (sortKey (decItems I m t a aux w)) 0 =
      cs.map fun c => (aux.map fun q => if decides I m ⟨t, a, c⟩ q.1 q.2.1 = true then w q.1 else 0).sum := by
  rw [sweep_eq _ _ _ hc (sortKey_pairwise _)]
  apply List.map_congr_left
  intro c _
  rw [sum_sortKey, zero_add]
  simp only [decItems, List.map_map, Function.comp_def, ← sum_filter_ite]
  rw [sum_filter_ite, sum_filter_ite]
  congr 1
  apply List.map_congr_left
  intro q _
  simp only [decides]
  by_cases h1 : accepts a (I.verd m t q.1) = true <;>
    by_cases h2 : q.2.1 + I.time m t q.1 ≤ I.B <;> by_cases h3 : I.time m t q.1 ≤ c <;>
    simp [h1, h2, h3]

theorem gain_sweep (m t : ℕ) (a : AccB) (aux : Aux) (cs : List ℕ) (hc : cs.Pairwise (· ≤ ·)) :
    sweep cs (sortKey (decItems I m t a aux (I.score t))) 0 =
      cs.map fun c => gainAux I m ⟨t, a, c⟩ aux := by
  rw [w_sweep I m t a aux _ cs hc]; rfl

theorem cnt_sweep (m t : ℕ) (a : AccB) (aux : Aux) (cs : List ℕ) (hc : cs.Pairwise (· ≤ ·)) :
    sweep cs ((sortKey (decItems I m t a aux (I.score t))).map
      fun d => (d.1, if 0 < d.2 then 1 else 0)) 0 =
      cs.map fun c => posCntAux I m ⟨t, a, c⟩ aux := by
  have hp : (sortKey (decItems I m t a aux (I.score t))).Perm (decItems I m t a aux (I.score t)) :=
    List.mergeSort_perm _ _
  have hs : ((sortKey (decItems I m t a aux (I.score t))).map
      fun d => (d.1, if 0 < d.2 then (1 : ℤ) else 0)).Pairwise (fun a b => a.1 ≤ b.1) := by
    rw [List.pairwise_map]; exact sortKey_pairwise _
  rw [sweep_eq _ _ _ hc hs]
  apply List.map_congr_left
  intro c _
  rw [zero_add, sum_filter_ite, List.map_map, sum_perm hp]
  simp only [decItems, List.map_map, Function.comp_def, posCntAux]
  rw [sum_filter_ite]
  congr 1
  apply List.map_congr_left
  intro q _
  simp only [decides]
  by_cases h1 : accepts a (I.verd m t q.1) = true <;>
    by_cases h2 : q.2.1 + I.time m t q.1 ≤ I.B <;> by_cases h3 : I.time m t q.1 ≤ c <;>
    by_cases h4 : 0 < I.score t q.1 <;> simp [h1, h2, h3, h4]

theorem hval_events (m : ℕ) (rest : List ℕ) (t : ℕ) (a : AccB) (c : ℕ) (q : ℕ × ℕ × ℤ) :
    hval I m rest ⟨t, a, c⟩ q =
      q.2.2 + ((cbEvents I m rest t a q).map fun d => if d.1 ≤ c then d.2 else 0).sum := by
  unfold hval cbEvents
  dsimp only
  generalize (if (accepts a (I.verd m t q.1) && decide (q.2.1 + I.time m t q.1 ≤ I.B)) = true
    then I.score t q.1 else if q.2.1 + I.time m t q.1 < I.B
      then ubTaskF I m rest q.1 (q.2.1 + I.time m t q.1) else 0) = F
  by_cases h1 : I.B - q.2.1 < I.time m t q.1
  · rw [if_pos h1]
    by_cases h2 : I.time m t q.1 ≤ c
    · have h3 : I.B - q.2.1 ≤ c := by omega
      simp [h2, h3]
    · have h4 : (q.2.1 + c < I.B) ↔ ¬ (I.B - q.2.1 ≤ c) := by omega
      by_cases h3 : I.B - q.2.1 ≤ c
      · simp [h2, h3, h4]
      · simp [h2, h3, h4]
  · rw [if_neg h1]
    by_cases h2 : I.time m t q.1 ≤ c
    · simp [h2]
    · have h3 : q.2.1 + c < I.B := by omega
      simp [h2, h3]

theorem sum_flatMap_ite {α : Type} (l : List α) (E : α → List (ℕ × ℤ)) (c : ℕ) :
    ((l.flatMap E).map fun d => if d.1 ≤ c then d.2 else 0).sum =
      (l.map fun q => ((E q).map fun d => if d.1 ≤ c then d.2 else 0).sum).sum := by
  induction l with
  | nil => simp
  | cons q l ih => simp [List.flatMap_cons, ih]

theorem cb_sweep (m : ℕ) (rest : List ℕ) (t : ℕ) (a : AccB) (aux : Aux) (cs : List ℕ)
    (hc : cs.Pairwise (· ≤ ·)) :
    sweep cs (sortKey (aux.flatMap (cbEvents I m rest t a))) (aux.map (·.2.2)).sum =
      cs.map fun c => cbAux I m rest ⟨t, a, c⟩ aux := by
  rw [sweep_eq _ _ _ hc (sortKey_pairwise _)]
  apply List.map_congr_left
  intro c _
  rw [sum_sortKey, sum_flatMap_ite, ← List.sum_map_add]
  simp only [cbAux]
  congr 1
  apply List.map_congr_left
  intro q _
  rw [hval_events]

theorem skipMax_eq (t : ℕ) (f : ℕ → ℤ) : ∀ {rest : List ℕ}, rest.Nodup →
    skipMax t (rest.map fun b => (b, f b)) = ((rest.erase t).map f).foldr max 0
  | [], _ => by simp [skipMax]
  | b :: rest, hn => by
    rw [List.nodup_cons] at hn
    simp only [List.map_cons, skipMax]
    by_cases hb : b = t
    · subst hb
      rw [if_pos rfl, List.erase_cons_head, skipMax_eq _ f hn.2, List.erase_of_not_mem hn.1]
    · rw [if_neg hb, List.erase_cons_tail (by simpa using hb), skipMax_eq _ f hn.2]
      simp

theorem skipMaxN_eq (m t k : ℕ) : ∀ {rest : List ℕ}, rest.Nodup →
    skipMaxN t (rest.map fun b => (b, nthr I m b k)) = negT I m (rest.erase t) k
  | [], _ => by simp [skipMaxN, negT]
  | b :: rest, hn => by
    rw [List.nodup_cons] at hn
    simp only [List.map_cons, skipMaxN]
    by_cases hb : b = t
    · subst hb
      rw [if_pos rfl, List.erase_cons_head, skipMaxN_eq m _ k hn.2, List.erase_of_not_mem hn.1]
    · rw [if_neg hb, List.erase_cons_tail (by simpa using hb), skipMaxN_eq m _ k hn.2]
      simp only [negT, nthr]
      split_ifs <;> simp

theorem ustarC_eq (st : St) (t : ℕ) {rest : List ℕ} (hn : rest.Nodup) :
    ustarC I t (st.map fun x => (x, negCache I x.m rest x.run)) = ustar I st t (rest.erase t) := by
  unfold ustarC ustar
  rw [List.foldl_map]
  congr 1
  funext acc x
  simp only [negCache, List.foldl_map]
  congr 1
  funext acc p
  rw [skipMaxN_eq I _ _ _ hn]

theorem ubTaskF_foldr (m : ℕ) (rest : List ℕ) (k el : ℕ) :
    ubTaskF I m rest k el = rest.foldr (fun x y => max (posN I m x k el) y) 0 := by
  induction rest with
  | nil => rfl
  | cons t r ih => simp [ubTaskF, ih]

theorem auxOf_eq (m t : ℕ) {rest : List ℕ} (hn : rest.Nodup) (run : List (ℕ × ℕ)) :
    auxOf t (posCache I m rest run) = mkAux I m (rest.erase t) run := by
  simp only [auxOf, posCache, mkAux, List.map_map]
  apply List.map_congr_left
  intro p _
  simp only [Function.comp, skipMax_eq t _ hn, ubTaskF_foldr, List.foldr_map]

theorem minZip_map {α β : Type} (F : α → β → ℤ) (cs : List β) :
    ∀ (L : List α), L ≠ [] →
      minZip (L.map fun q => cs.map (F q)) = cs.map fun c => minL (L.map fun q => F q c)
  | [], h => absurd rfl h
  | [q], _ => by simp [minZip, minL]
  | q :: q' :: L, _ => by
    have ih := minZip_map F cs (q' :: L) (by simp)
    simp only [List.map_cons] at ih
    simp only [List.map_cons, minZip]
    rw [ih, List.zipWith_map, List.zipWith_self]
    simp [minL]

theorem zip_map_self {β γ : Type} (f : β → γ) : ∀ l : List β, l.zip (l.map f) = l.map fun a => (a, f a)
  | [] => rfl
  | a :: l => by simp [zip_map_self f l]

theorem colZip_map {α β : Type} (F : α → β → ℤ) (cs : List β) :
    ∀ (L : List α), L ≠ [] →
      colZip (L.map fun q => cs.map (F q)) = cs.map fun c => L.map fun q => F q c
  | [], h => absurd rfl h
  | [q], _ => by simp [colZip]
  | q :: q' :: L, _ => by
    have ih := colZip_map F cs (q' :: L) (by simp)
    simp only [List.map_cons] at ih
    simp only [List.map_cons, colZip]
    rw [ih, List.zipWith_map, List.zipWith_self]

/-- **The sweep is the specification**: on a nonempty state with distinct remaining tools,
`evalKidsS` is `evalKids` (values, child bounds, dominators). -/
theorem evalKidsS_eq {st : St} (hst : st ≠ []) {rest : List ℕ} (hn : rest.Nodup) :
    evalKidsS I st rest = evalKids I st rest := by
  unfold evalKidsS evalKids
  apply List.flatMap_congr
  intro t _
  apply List.flatMap_congr
  intro a _
  simp only []
  have hc := sortCaps_pairwise (I.capsOf t)
  simp only [List.map_map, Function.comp_def, auxOf_eq I _ t hn, gain_sweep I _ _ _ _ _ hc,
    ustarC_eq I st t hn,
    cb_sweep I _ _ _ _ _ _ hc, cnt_sweep I _ _ _ _ _ hc]
  rw [minZip_map (fun (x : MSt) c => x.g + gainAux I x.m ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run))
      _ st hst,
    minZip_map (fun (x : MSt) c =>
      x.g + cbAux I x.m (rest.erase t) ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run)) _ st hst,
    colZip_map (fun (x : MSt) c => posCntAux I x.m ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run))
      _ st hst,
    List.zip_map', zip_map_self, zip_map_self, List.zip_map_left, List.map_map]
  rfl

/-! ## The sweep with fixed time orders -/

theorem timeOrder_perm (m t : ℕ) : (timeOrder I m t).Perm (List.range I.nK) := List.mergeSort_perm _ _

theorem timeOrder_sorted (m t : ℕ) :
    (timeOrder I m t).Pairwise (fun a b => I.time m t a ≤ I.time m t b) := by
  have := List.pairwise_mergeSort (le := fun a b : ℕ => decide (I.time m t a ≤ I.time m t b))
    (fun a b c h1 h2 => by simp only [decide_eq_true_eq] at *; omega)
    (fun a b => by simp only [Bool.or_eq_true, decide_eq_true_eq]; omega) (List.range I.nK)
  exact this.imp (by simp)

theorem ordOf_eq (hA : I.ords = mkOrds I) (m t : ℕ) : ordOf I m t = timeOrder I m t := by
  unfold ordOf
  split
  · rename_i e he
    split_ifs with h
    · have hm : e ∈ I.ords := Array.mem_of_getElem? he
      rw [hA, mkOrds, Array.mem_ofFn] at hm
      obtain ⟨i, rfl⟩ := hm
      obtain ⟨h1, h2⟩ := h
      simp only at h1 h2 ⊢
      rw [h1, h2]
    · rfl
  · rfl

theorem lookOf_spec (n : ℕ) : ∀ (pc : PosCache) (a : Array (Option PCE)), a.size = n →
    (∀ q ∈ pc, q.1 < n) → pc.Pairwise (fun x y => x.1 ≠ y.1) → ∀ k (q : PCE),
      ((pc.foldl (fun a q => a.setIfInBounds q.1 (some q)) a)[k]?.join = some q ↔
        (q ∈ pc ∧ q.1 = k) ∨ (a[k]?.join = some q ∧ ∀ q' ∈ pc, q'.1 ≠ k))
  | [], a, _, _, _, k, q => by simp
  | p :: ps, a, ha, hlt, hpw, k, q => by
    rw [List.pairwise_cons] at hpw
    simp only [List.foldl_cons]
    rw [lookOf_spec n ps _ (by simp [ha]) (fun q hq => hlt q (by simp [hq])) hpw.2 k q,
      Array.getElem?_setIfInBounds]
    have hp : p.1 < a.size := by rw [ha]; exact hlt p (by simp)
    by_cases hk : p.1 = k
    · subst hk
      simp only [if_true, hp, Option.join_some, Option.some.injEq, List.mem_cons, forall_eq_or_imp,
        ne_eq, not_true_eq_false, false_and, and_false, or_false]
      constructor
      · rintro (⟨hq, hq1⟩ | ⟨rfl, _⟩)
        · exact absurd hq1 (hpw.1 q hq).symm
        · exact ⟨Or.inl rfl, rfl⟩
      · rintro ⟨rfl | hq, hq1⟩
        · exact Or.inr ⟨rfl, fun q' hq' => (hpw.1 q' hq').symm⟩
        · exact absurd hq1 (hpw.1 q hq).symm
    · simp only [hk, if_false, List.mem_cons, forall_eq_or_imp]
      constructor
      · rintro (⟨hq, hq1⟩ | ⟨h1, h2⟩)
        · exact Or.inl ⟨Or.inr hq, hq1⟩
        · exact Or.inr ⟨h1, hk, h2⟩
      · rintro (⟨rfl | hq, hq1⟩ | ⟨h1, _, h2⟩)
        · exact absurd hq1 hk
        · exact Or.inl ⟨hq, hq1⟩
        · exact Or.inr ⟨h1, h2⟩

theorem look_iff {pc : PosCache} (hlt : ∀ q ∈ pc, q.1 < I.nK) (hpw : pc.Pairwise (fun x y => x.1 ≠ y.1))
    (k : ℕ) (q : PCE) : ((lookOf I.nK pc)[k]?).join = some q ↔ q ∈ pc ∧ q.1 = k := by
  unfold lookOf
  rw [lookOf_spec I.nK pc _ (by simp) hlt hpw k q]
  simp only [Array.getElem?_replicate]
  constructor
  · rintro (h | ⟨h, _⟩)
    · exact h
    · split_ifs at h <;> simp at h
  · exact Or.inl

theorem byTime_perm (hA : I.ords = mkOrds I) (m t : ℕ) {pc : PosCache} (hlt : ∀ q ∈ pc, q.1 < I.nK)
    (hpw : pc.Pairwise (fun x y => x.1 < y.1)) :
    (byTime I m t (lookOf I.nK pc)).Perm pc ∧
      (byTime I m t (lookOf I.nK pc)).Pairwise (fun x y => I.time m t x.1 ≤ I.time m t y.1) := by
  have hne : pc.Pairwise (fun x y => x.1 ≠ y.1) := hpw.imp (fun h => Nat.ne_of_lt h)
  have hl := look_iff I hlt hne
  unfold byTime
  rw [ordOf_eq I hA]
  have hkey : ∀ k (q : PCE), ((lookOf I.nK pc)[k]?).join = some q → q.1 = k := fun k q h => ((hl k q).1 h).2
  refine ⟨?_, ?_⟩
  · rw [List.perm_ext_iff_of_nodup]
    · intro q
      rw [List.mem_filterMap]
      constructor
      · rintro ⟨k, _, hk⟩; exact ((hl k q).1 hk).1
      · intro hq
        refine ⟨q.1, ?_, (hl q.1 q).2 ⟨hq, rfl⟩⟩
        exact (timeOrder_perm I m t).mem_iff.2 (List.mem_range.2 (hlt q hq))
    · refine List.Nodup.filterMap ?_ ((timeOrder_perm I m t).nodup_iff.2 List.nodup_range)
      intro a a' b h1 h2
      rw [← hkey a b h1, ← hkey a' b h2]
    · exact hpw.imp (fun {a b} h e => by subst e; exact lt_irrefl _ h)
  · refine List.Pairwise.filterMap _ ?_ (timeOrder_sorted I m t)
    intro a a' h b hb b' hb'
    rw [hkey a b hb, hkey a' b' hb']; exact h

theorem sumBy_eq' {α : Type} (l : List α) (f : α → ℤ) : sumBy l f = (l.map f).sum := by
  have : ∀ a : ℤ, l.foldl (fun acc x => acc + f x) a = a + (l.map f).sum := by
    induction l with
    | nil => simp
    | cons x l ih => intro a; simp [ih, add_assoc]
  simp [sumBy, this]

theorem sweep_perm {cs : List ℕ} (hc : cs.Pairwise (· ≤ ·)) {l l' : List (ℕ × ℤ)} (hp : l.Perm l')
    (h1 : l.Pairwise (fun a b => a.1 ≤ b.1)) (h2 : l'.Pairwise (fun a b => a.1 ≤ b.1)) (acc : ℤ) :
    sweep cs l acc = sweep cs l' acc := by
  rw [sweep_eq _ _ _ hc h1, sweep_eq _ _ _ hc h2]
  apply List.map_congr_left
  intro c _
  rw [sum_perm (hp.filter _)]

theorem flatMap_split {α β : Type} (f : α → Option β) (g : α → β) : ∀ l : List α,
    (l.flatMap fun q => (f q).toList ++ [g q]).Perm (l.filterMap f ++ l.map g)
  | [] => by simp
  | q :: l => by
    have ih := flatMap_split f g l
    cases hf : f q with
    | none =>
      simp only [List.flatMap_cons, hf, Option.toList_none, List.nil_append, List.filterMap_cons,
        List.map_cons, List.singleton_append]
      exact (ih.cons _).trans List.perm_middle.symm
    | some x =>
      simp only [List.flatMap_cons, hf, Option.toList_some, List.filterMap_cons, List.map_cons,
        List.cons_append, List.singleton_append]
      exact ((ih.cons _).trans List.perm_middle.symm).cons _

theorem cbEvents_split (m : ℕ) (rest : List ℕ) (t : ℕ) (a : AccB) (q : ℕ × ℕ × ℤ) :
    cbEvents I m rest t a q = (k1ev I m t q).toList ++ [k2ev I m rest t a q] := by
  unfold cbEvents k1ev k2ev
  split_ifs <;> simp

/-- **The per-model sums without sorting** equal the sorted ones. -/
theorem perNew_eq (hA : I.ords = mkOrds I) (rest' : List ℕ) (t : ℕ) (a : AccB) {cs : List ℕ}
    (hc : cs.Pairwise (· ≤ ·)) (x : MSt) {pc : PosCache} (hlt : ∀ q ∈ pc, q.1 < I.nK)
    (hpw : pc.Pairwise (fun x y => x.1 < y.1)) :
    perNew I rest' t a cs (x, pc, lookOf I.nK pc, byEl pc) =
      ((sweep cs (sortKey (decItems I x.m t a (auxOf t pc) (I.score t))) 0).map (x.g + ·),
       (sweep cs (sortKey ((auxOf t pc).flatMap (cbEvents I x.m rest' t a)))
         ((auxOf t pc).map (·.2.2)).sum).map (x.g + ·),
       sweep cs ((sortKey (decItems I x.m t a (auxOf t pc) (I.score t))).map
         fun d => (d.1, if 0 < d.2 then 1 else 0)) 0) := by
  obtain ⟨hbp, hbs⟩ := byTime_perm I hA x.m t hlt hpw
  have hel : (byEl pc).Perm pc := List.mergeSort_perm _ _
  have hels : (byEl pc).Pairwise (fun a b => b.2.1 ≤ a.2.1) := by
    have := List.pairwise_mergeSort (le := fun a b : PCE => decide (b.2.1 ≤ a.2.1))
      (fun a b c h1 h2 => by simp only [decide_eq_true_eq] at *; omega)
      (fun a b => by simp only [Bool.or_eq_true, decide_eq_true_eq]; omega) pc
    exact this.imp (by simp)
  have haT := hbp.map (fun q : PCE => (q.1, q.2.1, skipMax t q.2.2))
  have haTs : (auxOf t (byTime I x.m t (lookOf I.nK pc))).Pairwise
      (fun x' y => I.time x.m t x'.1 ≤ I.time x.m t y.1) := by
    unfold auxOf; rw [List.pairwise_map]; exact hbs
  -- the gain items: sorted, and a permutation of the sorted ones
  have hgs : (decItems I x.m t a (auxOf t (byTime I x.m t (lookOf I.nK pc))) (I.score t)).Pairwise
      (fun a b => a.1 ≤ b.1) := by
    unfold decItems; rw [List.pairwise_map]; exact haTs.filter _
  have hgp : (decItems I x.m t a (auxOf t (byTime I x.m t (lookOf I.nK pc))) (I.score t)).Perm
      (sortKey (decItems I x.m t a (auxOf t pc) (I.score t))) := by
    refine List.Perm.trans ?_ (List.mergeSort_perm _ _).symm
    unfold decItems; exact (haT.filter _).map _
  have hk1s : ((auxOf t (byEl pc)).filterMap (k1ev I x.m t)).Pairwise (fun a b => a.1 ≤ b.1) := by
    refine List.Pairwise.filterMap (R := fun u v : ℕ × ℕ × ℤ => v.2.1 ≤ u.2.1) _ ?_
      (by unfold auxOf; rw [List.pairwise_map]; exact hels)
    intro u v huv b hb b' hb'
    unfold k1ev at hb hb'
    split_ifs at hb hb'
    simp only [Option.some.injEq] at hb hb'; subst hb; subst hb'; simp only; omega
  have hk2s : ((auxOf t (byTime I x.m t (lookOf I.nK pc))).map (k2ev I x.m rest' t a)).Pairwise
      (fun a b => a.1 ≤ b.1) := by
    rw [List.pairwise_map]; exact haTs.imp (fun h => by simpa [k2ev] using h)
  have hms := List.pairwise_merge (le := fun u v : ℕ × ℤ => decide (u.1 ≤ v.1))
    (fun a b c h1 h2 => by simp only [decide_eq_true_eq] at *; omega)
    (fun a b => by simp only [Bool.or_eq_true, decide_eq_true_eq]; omega) _ _
    (hk1s.imp (by simp)) (hk2s.imp (by simp))
  have hmp : (((auxOf t (byEl pc)).filterMap (k1ev I x.m t)).merge
      ((auxOf t (byTime I x.m t (lookOf I.nK pc))).map (k2ev I x.m rest' t a))
      fun u v => decide (u.1 ≤ v.1)).Perm (sortKey ((auxOf t pc).flatMap (cbEvents I x.m rest' t a))) := by
    refine (List.merge_perm_append _).trans ?_
    refine List.Perm.trans ?_ (List.mergeSort_perm _ _).symm
    have hsplit : (cbEvents I x.m rest' t a) =
        fun q => (k1ev I x.m t q).toList ++ [k2ev I x.m rest' t a q] := funext (cbEvents_split I x.m rest' t a)
    rw [hsplit]
    refine List.Perm.trans ?_ (flatMap_split _ _ _).symm
    exact List.Perm.append ((hel.map _).filterMap _) (haT.map _)
  have hk1 : (byEl pc).filterMap (fun e => if I.B - e.2.1 < I.time x.m t e.1 then
      some (I.B - e.2.1, -skipMax t e.2.2) else none) = (auxOf t (byEl pc)).filterMap (k1ev I x.m t) := by
    simp only [auxOf, List.filterMap_map, Function.comp_def, k1ev]
  have hbase : sumBy (auxOf t (byTime I x.m t (lookOf I.nK pc))) (·.2.2) = ((auxOf t pc).map (·.2.2)).sum := by
    rw [sumBy_eq']; exact sum_perm haT _
  unfold perNew
  dsimp only
  rw [hk1, hbase, sweep_perm hc hgp hgs (sortKey_pairwise _), sweep_perm hc hmp (hms.imp (by simp)) (sortKey_pairwise _),
    sweep_perm hc (hgp.map _) (by rw [List.pairwise_map]; exact hgs)
      (by rw [List.pairwise_map]; exact sortKey_pairwise _)]

/-- **The sweep with fixed time orders is the specification**: on a nonempty state with distinct
remaining tools and running lists ordered by task (as every reachable state), `evalKidsF` is
`evalKids`. -/
theorem evalKidsF_eq (hA : I.ords = mkOrds I) {st : St} (hst : st ≠ []) {rest : List ℕ}
    (hn : rest.Nodup) (hk : ∀ x ∈ st, (∀ p ∈ x.run, p.1 < I.nK) ∧ x.run.Pairwise (fun a b => a.1 < b.1)) :
    evalKidsF I st rest = evalKids I st rest := by
  rw [← evalKidsS_eq I hst hn]
  unfold evalKidsF evalKidsS
  apply List.flatMap_congr
  intro t _
  apply List.flatMap_congr
  intro a _
  dsimp only
  have hper : ((st.map fun x => (x, posCache I x.m rest x.run)).map
      (fun q => (q.1, q.2, lookOf I.nK q.2, byEl q.2))).map
        (perNew I (rest.erase t) t a (sortCaps (I.capsOf t))) =
      ((st.map fun x => (x, posCache I x.m rest x.run)).map fun q => (q.1, auxOf t q.2)).map fun q =>
        ((sweep (sortCaps (I.capsOf t)) (sortKey (decItems I q.1.m t a q.2 (I.score t))) 0).map (q.1.g + ·),
         (sweep (sortCaps (I.capsOf t)) (sortKey (q.2.flatMap (cbEvents I q.1.m (rest.erase t) t a)))
           (q.2.map (·.2.2)).sum).map (q.1.g + ·),
         sweep (sortCaps (I.capsOf t)) ((sortKey (decItems I q.1.m t a q.2 (I.score t))).map
           fun d => (d.1, if 0 < d.2 then 1 else 0)) 0) := by
    simp only [List.map_map]
    apply List.map_congr_left
    intro x hx
    simp only [Function.comp]
    apply perNew_eq I hA _ t a (sortCaps_pairwise _) x
    · intro q hq; simp only [posCache, List.mem_map] at hq; obtain ⟨p, hp, rfl⟩ := hq; exact (hk x hx).1 p hp
    · unfold posCache; rw [List.pairwise_map]; exact (hk x hx).2
  rw [hper]

end FirstVerdict.Exec
