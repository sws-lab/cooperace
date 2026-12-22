import FirstVerdict.ExecProof.Sweep

/-!
# The fast layer computes the specification

The search (`dfs`) runs `cmpT`, `evalKidsB` and `kidStepT`, which read bound thresholds from the
instance's tables and compute the per-cap sums by a bucket sweep. Under `Prep I` (the tables are
`mkTab I`, as `solveCore`'s callers `solveOrd` and `solveBB` ensure):

* `cmpT_eq`: `cmpT` is `cmp`;
* `evalKidsB_eq`: `evalKidsB` is `evalKids`, each child paired with its values per model
  (`childG`), from `perB_eq` (the bucket sweep is the sum over the running tasks; `bucket_eq`,
  `lowIdx_spec`);
* `kidStepT_eq`: `kidStepT` on a child paired with `childG` is `kidStep`;
* `mem_candsAtT`: the candidates are the children that pass the cut, in some order.
-/

namespace FirstVerdict.Exec

variable (I : Inst)

/-- The search's precondition: the tables are those of the instance. -/
def Prep : Prop := I.tab = mkTab I

theorem withTab_prep : Prep (withTab I) := rfl

/-! ## Tables -/

theorem blk_dec {m t : ℕ} (hm : m < I.nM) (ht : t < I.nT) :
    m * I.nT + t < I.nM * I.nT ∧ (m * I.nT + t) / I.nT = m ∧ (m * I.nT + t) % I.nT = t := by
  have hT : 0 < I.nT := by omega
  refine ⟨?_, ?_, ?_⟩
  · have : (m + 1) * I.nT ≤ I.nM * I.nT := Nat.mul_le_mul_right _ hm
    rw [Nat.add_mul, Nat.one_mul] at this; omega
  · rw [Nat.add_comm, Nat.add_mul_div_right _ _ hT, Nat.div_eq_of_lt ht, Nat.zero_add]
  · rw [Nat.add_comm, Nat.add_mul_mod_self_right, Nat.mod_eq_of_lt ht]

theorem getD_ofFn' {α : Type} {n : ℕ} (f : Fin n → α) {i : ℕ} (h : i < n) (d : α) :
    (Array.ofFn f).getD i d = f ⟨i, h⟩ := by
  simp [Array.getD, h]

theorem uA_getD {t : ℕ} (ht : t < I.nT) :
    (Array.ofFn (n := I.nT) fun t => I.U t.1).getD t (false, false) = I.U t := by
  simp [Array.getD, ht]

theorem rowOf_blk {m t : ℕ} (hm : m < I.nM) (ht : t < I.nT) (f : AccB → ℕ → ℕ → Array ℕ) :
    rowOf (blk I (Array.ofFn (n := I.nT) fun t => I.U t.1) f) (m * I.nT + t) =
      if (I.U t).1 || (I.U t).2 then f (I.U t) m t else #[] := by
  obtain ⟨h1, h2, h3⟩ := blk_dec I hm ht
  unfold rowOf blk
  rw [getD_ofFn' _ h1]
  simp only [h2, h3, uA_getD I ht]

theorem U_none {t : ℕ} (hu : ¬ ((I.U t).1 || (I.U t).2) = true) : I.U t = (false, false) := by
  simp only [Bool.or_eq_true, not_or, Bool.not_eq_true] at hu
  exact Prod.ext hu.1 hu.2

section
variable {I}
variable (hP : Prep I) {m t : ℕ} (hm : m < I.nM) (ht : t < I.nT)
include hP hm ht

theorem tab_pth {k : ℕ} (hk : k < I.nK) : (rowOf I.tab.pth (m * I.nT + t)).getD k 0 = pthU I (I.U t) m t k := by
  rw [hP]; simp only [mkTab]; rw [rowOf_blk I hm ht]
  split_ifs with hu
  · rw [getD_ofFn' _ hk]
  · rw [U_none I hu]; simp [pthU, accepts]

theorem tab_rth {k : ℕ} (hk : k < I.nK) : (rowOf I.tab.rth (m * I.nT + t)).getD k 0 = rthU I (I.U t) m t k := by
  rw [hP]; simp only [mkTab]; rw [rowOf_blk I hm ht]
  split_ifs with hu
  · rw [getD_ofFn' _ hk]
  · rw [U_none I hu]; simp [rthU, accepts]

theorem tab_nth {k : ℕ} (hk : k < I.nK) : (rowOf I.tab.nth (m * I.nT + t)).getD k 0 = nthU I (I.U t) m t k := by
  rw [hP]; simp only [mkTab]; rw [rowOf_blk I hm ht]
  split_ifs with hu
  · rw [getD_ofFn' _ hk]
  · rw [U_none I hu]; simp [nthU, accepts]

theorem tab_ie (k j : ℕ) (h : (rowOf I.tab.ie (m * I.nT + t))[k]? = some j) :
    j = lowIdx (sortCapsT (I.capsOf t)).toArray (I.time m t k) 0 (sortCapsT (I.capsOf t)).toArray.size := by
  rw [hP] at h; simp only [mkTab] at h; rw [rowOf_blk I hm ht] at h
  split_ifs at h with hu
  · simp only [Array.getElem?_ofFn] at h
    split_ifs at h with hk
    · simp only [Option.some.injEq] at h; exact h.symm
  · simp at h

end

/-! ## The primitives -/

section
variable {I}
variable (hP : Prep I)
include hP

theorem posT_eq (m t k el : ℕ) : posT I m (rowsOf I m t) k el = posN I m t k el := by
  unfold posT rowsOf
  dsimp only
  by_cases h : inR I m t k = true
  · rw [if_pos h]
    simp only [inR, Bool.and_eq_true, decide_eq_true_eq] at h
    obtain ⟨⟨hm, ht⟩, hk⟩ := h
    rw [tab_pth hP hm ht hk]
    show _ = _
    have hs : I.scoreA.getD (t * I.nK + k) 0 = I.score t k := rfl
    rw [hs]
    unfold pthU posN
    by_cases h1 : accepts (I.U t) (I.verd m t k) = true <;>
      by_cases h2 : I.time m t k ≤ I.B <;> by_cases h3 : 0 < I.score t k <;>
      by_cases h4 : el + I.time m t k ≤ I.B <;> simp [h1, h2, h3, h4] <;> omega
  · rw [if_neg h]

theorem nthT_eq (m t k : ℕ) : nthT I m (rowsOf I m t) k = nthr I m t k := by
  unfold nthT rowsOf
  dsimp only
  split_ifs with h
  · simp only [inR, Bool.and_eq_true, decide_eq_true_eq] at h
    obtain ⟨⟨hm, ht⟩, hk⟩ := h
    rw [tab_nth hP hm ht hk]; rfl
  · rfl

theorem ubT_eq (m : ℕ) (rest : List ℕ) (k el : ℕ) : ubT I m (bases I m rest) k el = ubTaskF I m rest k el := by
  induction rest with
  | nil => rfl
  | cons b r ih => rw [bases, ubT, ih, posT_eq hP, ubTaskF]

theorem negTT_eq (m : ℕ) (rest : List ℕ) (k : ℕ) : negTT I m (bases I m rest) k = negT I m rest k := by
  induction rest with
  | nil => rfl
  | cons b r ih =>
    rw [bases, negTT, ih, nthT_eq hP, negT, nthr]
    split_ifs <;> simp

theorem relT_eq (m : ℕ) (rest : List ℕ) (k el : ℕ) : relT I m (bases I m rest) k el = relB I m rest k el := by
  induction rest with
  | nil => rfl
  | cons b r ih =>
    rw [bases, relT, ih]
    simp only [relB, List.any_cons]
    dsimp only [rowsOf]
    congr 1
    by_cases h : inR I m b k = true
    · simp only [h, ↓reduceIte]
      simp only [inR, Bool.and_eq_true, decide_eq_true_eq] at h
      obtain ⟨⟨hm, ht⟩, hk⟩ := h
      show decide (el < (rowOf I.tab.rth (m * I.nT + b)).getD k 0) = _
      rw [tab_rth hP hm ht hk]
      unfold rthU
      by_cases h1 : accepts (I.U b) (I.verd m b k) = true <;>
        by_cases h2 : I.time m b k ≤ I.B <;> by_cases h3 : I.score b k = 0 <;>
        by_cases h4 : el + I.time m b k ≤ I.B <;> simp [h1, h2, h3, h4] <;> omega
    · simp only [h, Bool.false_eq_true, ↓reduceIte]
      rfl

theorem relRun_eq (m : ℕ) (rest : List ℕ) : ∀ run : List (ℕ × ℕ),
    relRun I m (bases I m rest) run = run.filter fun p => relB I m rest p.1 p.2
  | [] => rfl
  | p :: ps => by
    rw [relRun, List.filter_cons, relT_eq hP, relRun_eq m rest ps]

theorem cmpT_eq (rest : List ℕ) : ∀ st : St, cmpT I rest st = cmp I rest st
  | [] => rfl
  | x :: xs => by
    rw [cmpT, cmpT_eq rest xs, relRun_eq hP]
    simp [cmp]

theorem ustarT_eq (st : St) (t : ℕ) (rest' : List ℕ) : ustarT I st t rest' = ustar I st t rest' := by
  unfold ustarT ustar
  simp only [negTT_eq hP]

end

/-! ## Lists by plain recursion -/

theorem mapS_eq {α β : Type} (f : α → β) : ∀ l : List α, mapS f l = l.map f
  | [] => rfl
  | a :: l => by rw [mapS, mapS_eq f l, List.map_cons]

theorem zipWithS_eq {α β γ : Type} (f : α → β → γ) : ∀ (l : List α) (l' : List β),
    zipWithS f l l' = List.zipWith f l l'
  | [], _ => by cases ‹List β› <;> rfl
  | _ :: _, [] => rfl
  | a :: l, b :: l' => by rw [zipWithS, zipWithS_eq f l l', List.zipWith_cons_cons]

theorem zipS_eq {α β : Type} (l : List α) (l' : List β) : zipWithS Prod.mk l l' = l.zip l' := by
  rw [zipWithS_eq]; rfl

theorem colZipS_eq : ∀ L : List (List ℤ), colZipS L = colZip L
  | [] => rfl
  | [l] => by rw [colZipS, colZip, mapS_eq]
  | l :: l' :: ls => by rw [colZipS, colZip, colZipS_eq (l' :: ls), zipWithS_eq]

theorem minZipS_eq : ∀ L : List (List ℤ), minZipS L = minZip L
  | [] => rfl
  | [l] => rfl
  | l :: l' :: ls => by rw [minZipS, minZip, minZipS_eq (l' :: ls), zipWithS_eq]

theorem exactBT_eq (hP : Prep I) (st : St) (rest : List ℕ) : exactBT I st rest = exactB I st rest := by
  unfold exactBT exactB
  simp only [ubT_eq hP]

theorem sortedB_pairwise : ∀ {l : List ℕ}, sortedB l = true → l.Pairwise (· ≤ ·)
  | [], _ => List.Pairwise.nil
  | [_], _ => List.pairwise_singleton _ _
  | a :: b :: l, h => by
    simp only [sortedB, Bool.and_eq_true, decide_eq_true_eq] at h
    have ih := sortedB_pairwise h.2
    refine List.Pairwise.cons ?_ ih
    intro c hc
    rcases List.mem_cons.1 hc with rfl | hc
    · exact h.1
    · exact le_trans h.1 (List.rel_of_pairwise_cons ih hc)

theorem sortCapsT_eq (l : List ℕ) : sortCapsT l = sortCaps l := by
  unfold sortCapsT
  split_ifs with h
  · unfold sortCaps
    rw [List.mergeSort_of_pairwise]
    exact (sortedB_pairwise h).imp (by simp)
  · rfl

/-! ## The bucket sweep -/

theorem sorted_le {a : Array ℕ} (ha : a.toList.Pairwise (· ≤ ·)) {i j : ℕ} (hij : i ≤ j)
    (hj : j < a.size) : a[i]'(by omega) ≤ a[j] := by
  rcases Nat.lt_or_eq_of_le hij with h | rfl
  · have := List.pairwise_iff_getElem.1 ha i j (by simp; omega) (by simpa using hj) h
    simpa using this
  · exact le_refl _

theorem lowIdx_spec {a : Array ℕ} (ha : a.toList.Pairwise (· ≤ ·)) (x : ℕ) :
    ∀ n lo hi, hi - lo = n → hi ≤ a.size → lo ≤ hi → (∀ i (h : i < a.size), i < lo → a[i] < x) →
      (∀ i (h : i < a.size), hi ≤ i → x ≤ a[i]) →
      lowIdx a x lo hi ≤ hi ∧ ∀ i (h : i < a.size), (x ≤ a[i] ↔ lowIdx a x lo hi ≤ i) := by
  intro n
  induction n using Nat.strong_induction_on with
  | _ n ih =>
    intro lo hi hn hs hlh hlo hhi
    rw [lowIdx]
    by_cases h : lo < hi
    · rw [dif_pos h]
      have hmid : (lo + hi) / 2 < a.size := by omega
      have hg : a.getD ((lo + hi) / 2) 0 = a[(lo + hi) / 2] := by simp [Array.getD, hmid]
      rw [hg]
      by_cases hx : a[(lo + hi) / 2] < x
      · rw [if_pos hx]
        obtain ⟨r1, r2⟩ := ih (hi - ((lo + hi) / 2 + 1)) (by omega) _ _ rfl hs (by omega)
          (fun i hi' hil => by
            by_cases hil' : i < lo
            · exact hlo i hi' hil'
            · exact lt_of_le_of_lt (sorted_le ha (by omega) hmid) hx) hhi
        exact ⟨r1, r2⟩
      · rw [if_neg hx]
        obtain ⟨r1, r2⟩ := ih ((lo + hi) / 2 - lo) (by omega) _ _ rfl (by omega) (by omega) hlo
          (fun i hi' hil => by
            by_cases hil' : hi ≤ i
            · exact hhi i hi' hil'
            · exact le_trans (not_lt.1 hx) (sorted_le ha hil hi'))
        exact ⟨by omega, r2⟩
    · rw [dif_neg h]
      refine ⟨by omega, fun i hi' => ?_⟩
      constructor
      · intro hxi
        by_contra hli
        exact absurd (hlo i hi' (by omega)) (not_lt.2 hxi)
      · intro hli
        exact hhi i hi' (by omega)

theorem lowIdx_iff {a : Array ℕ} (ha : a.toList.Pairwise (· ≤ ·)) (x : ℕ) :
    lowIdx a x 0 a.size ≤ a.size ∧ ∀ i (h : i < a.size), (x ≤ a[i] ↔ lowIdx a x 0 a.size ≤ i) :=
  lowIdx_spec ha x _ 0 a.size rfl le_rfl (Nat.zero_le _) (fun _ _ h => absurd h (Nat.not_lt_zero _))
    (fun _ h h' => absurd h (not_lt.2 h'))

theorem size_addB (A : Array ℤ) (j : ℕ) (w : ℤ) : (addB A j w).size = A.size := Array.size_modify

theorem getD_addB (A : Array ℤ) (j : ℕ) (w : ℤ) {i : ℕ} (hi : i < A.size) :
    (addB A j w).getD i 0 = A.getD i 0 + if j = i then w else 0 := by
  simp only [addB, Array.getD_eq_getD_getElem?, Array.getElem?_modify, Array.getElem?_eq_getElem hi]
  split_ifs <;> simp

theorem ite_step (X i : ℕ) (w : ℤ) :
    ((if X < i then w else 0) + if X = i then w else 0) = if X < i + 1 then w else 0 := by
  by_cases h1 : X < i
  · simp [h1, show X ≠ i by omega, show X < i + 1 by omega]
  · by_cases h2 : X = i
    · subst h2; simp
    · simp [h1, h2, show ¬ X < i + 1 by omega]

/-- The buckets of the items `evs` added to `A`. -/
def foldE (csA : Array ℕ) (A : Array ℤ) (evs : List (ℕ × ℤ)) : Array ℤ :=
  evs.foldl (fun A d => addB A (lowIdx csA d.1 0 csA.size) d.2) A

theorem foldE_spec (csA : Array ℕ) : ∀ (evs : List (ℕ × ℤ)) (A : Array ℤ),
    (foldE csA A evs).size = A.size ∧ ∀ i, i < A.size → (foldE csA A evs).getD i 0 =
      A.getD i 0 + (evs.map fun d => if lowIdx csA d.1 0 csA.size = i then d.2 else 0).sum
  | [], A => ⟨rfl, fun i _ => by simp [foldE]⟩
  | d :: evs, A => by
    obtain ⟨h1, h2⟩ := foldE_spec csA evs (addB A (lowIdx csA d.1 0 csA.size) d.2)
    refine ⟨by rw [foldE, List.foldl_cons, ← foldE, h1, size_addB], fun i hi => ?_⟩
    rw [foldE, List.foldl_cons, ← foldE, h2 i (by rw [size_addB]; exact hi), getD_addB _ _ _ hi]
    simp only [List.map_cons, List.sum_cons]
    ring

theorem foldE_append (csA : Array ℕ) (A : Array ℤ) (l l' : List (ℕ × ℤ)) :
    foldE csA A (l ++ l') = foldE csA (foldE csA A l) l' := by
  simp [foldE, List.foldl_append]

/-- **The bucket sweep**: the prefix sums of the buckets are the per-cap sums of the items with key
`≤` the cap. -/
theorem bucket_eq (cs : List ℕ) (hc : cs.Pairwise (· ≤ ·)) (evs : List (ℕ × ℤ)) (acc : ℤ) :
    prefixL (foldE cs.toArray (Array.replicate (cs.length + 1) 0) evs) cs.length 0 acc =
      cs.map fun c => acc + (evs.map fun d => if d.1 ≤ c then d.2 else 0).sum := by
  have ha : cs.toArray.toList.Pairwise (· ≤ ·) := by simpa using hc
  have hiff := fun x => (lowIdx_iff ha x).2
  simp only [List.size_toArray] at hiff
  set A := foldE cs.toArray (Array.replicate (cs.length + 1) 0) evs with hA
  obtain ⟨hAs, hAg⟩ := foldE_spec cs.toArray evs (Array.replicate (cs.length + 1) 0)
  simp only [Array.size_replicate] at hAs hAg
  have key : ∀ r i, i + r = cs.length →
      prefixL A r i (acc + (evs.map fun d => if lowIdx cs.toArray d.1 0 cs.length < i then d.2 else 0).sum) =
        (cs.drop i).map fun c => acc + (evs.map fun d => if d.1 ≤ c then d.2 else 0).sum := by
    intro r
    induction r with
    | zero => intro i hi; simp [prefixL, show i = cs.length by omega]
    | succ r ih =>
      intro i hi
      have hic : i < cs.length := by omega
      rw [prefixL, List.drop_eq_getElem_cons hic, List.map_cons]
      have hstep : acc + (evs.map fun d => if lowIdx cs.toArray d.1 0 cs.length < i then d.2 else 0).sum +
          A.getD i 0 = acc + (evs.map fun d => if lowIdx cs.toArray d.1 0 cs.length < i + 1 then d.2 else 0).sum := by
        rw [hA, hAg i (by omega)]
        have h0 : (Array.replicate (cs.length + 1) (0 : ℤ)).getD i 0 = 0 := by
          simp [Array.getD]
        rw [h0, zero_add, add_assoc, ← List.sum_map_add]
        refine congrArg (acc + ·) (congrArg List.sum (List.map_congr_left fun d _ => ?_))
        simp only [List.size_toArray]
        exact ite_step _ _ _
      rw [hstep, ih (i + 1) (by omega)]
      refine congrArg (· :: _) (congrArg (acc + ·) (congrArg List.sum (List.map_congr_left fun d _ => ?_)))
      have := hiff d.1 i hic
      simp only [List.getElem_toArray] at this
      by_cases h1 : d.1 ≤ cs[i]
      · have h2 : lowIdx cs.toArray d.1 0 cs.length < i + 1 := by have := this.1 h1; omega
        simp [h1, h2]
      · have h2 : ¬ lowIdx cs.toArray d.1 0 cs.length < i + 1 := fun h => h1 (this.2 (by omega))
        simp [h1, h2]
  have := key cs.length 0 (by omega)
  simpa using this

/-! ## One model's sums by the bucket sweep -/

/-- The gain item of a running task (`passB`'s `G`). -/
def gEvB (I : Inst) (base t : ℕ) (a : AccB) (p : ℕ × ℕ) : List (ℕ × ℤ) :=
  if accepts a (I.verdA.getD (base + p.1) 0) && decide (p.2 + I.timeA.getD (base + p.1) 0 ≤ I.B)
  then [(I.timeA.getD (base + p.1) 0, I.score t p.1)] else []

/-- The positive-count item (`N`). -/
def nEvB (I : Inst) (base t : ℕ) (a : AccB) (p : ℕ × ℕ) : List (ℕ × ℤ) :=
  if accepts a (I.verdA.getD (base + p.1) 0) && decide (p.2 + I.timeA.getD (base + p.1) 0 ≤ I.B) &&
    decide (0 < I.score t p.1) then [(I.timeA.getD (base + p.1) 0, 1)] else []

/-- The child-bound events (`C`). -/
def cEvB (I : Inst) (m base t : ℕ) (a : AccB) (rb' : List TRow) (p : ℕ × ℕ) : List (ℕ × ℤ) :=
  let e := I.timeA.getD (base + p.1) 0
  let F : ℤ := if accepts a (I.verdA.getD (base + p.1) 0) && decide (p.2 + e ≤ I.B) then I.score t p.1
    else if p.2 + e < I.B then ubT I m rb' p.1 (p.2 + e) else 0
  if I.B - p.2 < e then [(I.B - p.2, -ubT I m rb' p.1 p.2), (e, F)] else [(e, F - ubT I m rb' p.1 p.2)]

theorem passB_eq (m t base : ℕ) (a : AccB) (rb' : List TRow) (csA : Array ℕ) (ier : Array ℕ)
    (hier : ∀ k j, ier[k]? = some j → j = lowIdx csA (I.timeA.getD (base + k) 0) 0 csA.size) :
    ∀ (run : List (ℕ × ℕ)) (G C N : Array ℤ) (b : ℤ),
      passB I m t base a rb' csA ier run G C N b =
        (foldE csA G (run.flatMap (gEvB I base t a)), foldE csA C (run.flatMap (cEvB I m base t a rb')),
          foldE csA N (run.flatMap (nEvB I base t a)), b + (run.map fun p => ubT I m rb' p.1 p.2).sum)
  | [], G, C, N, b => by simp [passB, foldE]
  | p :: ps, G, C, N, b => by
    have ih := passB_eq m t base a rb' csA ier hier ps
    simp only [List.flatMap_cons, foldE_append, List.map_cons, List.sum_cons]
    have hje : ieOf ier csA (I.timeA.getD (base + p.1) 0) p.1 =
        lowIdx csA (I.timeA.getD (base + p.1) 0) 0 csA.size := by
      unfold ieOf
      split
      · next j hj => exact hier _ _ hj
      · rfl
    rw [passB]
    simp only [hje]
    have hC : foldE csA C (cEvB I m base t a rb' p) =
        (if I.B - p.2 < I.timeA.getD (base + p.1) 0 then
          addB (addB C (lowIdx csA (I.B - p.2) 0 csA.size) (-ubT I m rb' p.1 p.2))
            (lowIdx csA (I.timeA.getD (base + p.1) 0) 0 csA.size)
            (if accepts a (I.verdA.getD (base + p.1) 0) && decide (p.2 + I.timeA.getD (base + p.1) 0 ≤ I.B)
             then I.score t p.1 else if p.2 + I.timeA.getD (base + p.1) 0 < I.B
               then ubT I m rb' p.1 (p.2 + I.timeA.getD (base + p.1) 0) else 0)
        else addB C (lowIdx csA (I.timeA.getD (base + p.1) 0) 0 csA.size)
          ((if accepts a (I.verdA.getD (base + p.1) 0) && decide (p.2 + I.timeA.getD (base + p.1) 0 ≤ I.B)
             then I.score t p.1 else if p.2 + I.timeA.getD (base + p.1) 0 < I.B
               then ubT I m rb' p.1 (p.2 + I.timeA.getD (base + p.1) 0) else 0) - ubT I m rb' p.1 p.2)) := by
      unfold cEvB; dsimp only; split_ifs <;> rfl
    rw [hC]
    by_cases hd : (accepts a (I.verdA.getD (base + p.1) 0) &&
        decide (p.2 + I.timeA.getD (base + p.1) 0 ≤ I.B)) = true
    · have hg : foldE csA G (gEvB I base t a p) =
          addB G (lowIdx csA (I.timeA.getD (base + p.1) 0) 0 csA.size) (I.score t p.1) := by
        unfold gEvB; rw [if_pos hd]; rfl
      have hn : foldE csA N (nEvB I base t a p) = (if 0 < I.score t p.1 then
          addB N (lowIdx csA (I.timeA.getD (base + p.1) 0) 0 csA.size) 1 else N) := by
        unfold nEvB
        by_cases hs : 0 < I.score t p.1
        · rw [if_pos (by rw [hd]; simpa using hs), if_pos hs]; rfl
        · rw [if_neg (by rw [hd]; simpa using hs), if_neg hs]; rfl
      rw [if_pos hd, ih, hg, hn, add_assoc]
    · have hg : foldE csA G (gEvB I base t a p) = G := by unfold gEvB; rw [if_neg hd]; rfl
      have hn : foldE csA N (nEvB I base t a p) = N := by
        unfold nEvB
        rw [if_neg (by intro h; apply hd; simp only [Bool.and_eq_true] at h ⊢; exact h.1)]; rfl
      rw [if_neg hd, ih, hg, hn, add_assoc]

/-- **One model's sums by the bucket sweep** are those of the specification. -/
theorem perB_eq (hP : Prep I) (rest' : List ℕ) (t : ℕ) (a : AccB) (x : MSt) :
    perB I rest' t a (sortCaps (I.capsOf t)).toArray x =
      ((sortCaps (I.capsOf t)).map fun c => x.g + gainAux I x.m ⟨t, a, c⟩ (mkAux I x.m rest' x.run),
       (sortCaps (I.capsOf t)).map fun c => x.g + cbAux I x.m rest' ⟨t, a, c⟩ (mkAux I x.m rest' x.run),
       (sortCaps (I.capsOf t)).map fun c => posCntAux I x.m ⟨t, a, c⟩ (mkAux I x.m rest' x.run)) := by
  have hc := sortCaps_pairwise (I.capsOf t)
  unfold perB
  simp only [List.size_toArray]
  rw [passB_eq]
  · dsimp only
    rw [bucket_eq _ hc, bucket_eq _ hc, bucket_eq _ hc]
    refine Prod.ext (List.map_congr_left fun c _ => ?_) (Prod.ext (List.map_congr_left fun c _ => ?_)
      (List.map_congr_left fun c _ => ?_))
    · simp only [sum_flatMap_ite, gainAux, mkAux, List.map_map]
      congr 2
      apply List.map_congr_left
      intro p _
      simp only [Function.comp, gEvB, decides, Inst.verd, Inst.time]
      by_cases h1 : accepts a (I.verdA.getD ((x.m * I.nT + t) * I.nK + p.1) 0) = true <;>
        by_cases h2 : p.2 + I.timeA.getD ((x.m * I.nT + t) * I.nK + p.1) 0 ≤ I.B <;>
        by_cases h3 : I.timeA.getD ((x.m * I.nT + t) * I.nK + p.1) 0 ≤ c <;>
        simp [h1, h2, h3, -Array.getD_eq_getD_getElem?]
    · simp only [sum_flatMap_ite, cbAux, mkAux, List.map_map, Function.comp_def, hval_events, ubT_eq hP,
        List.sum_map_add, zero_add, add_assoc]
      congr 2
      congr 1
      apply List.map_congr_left
      intro p _
      simp only [cEvB, cbEvents, ubT_eq hP, Inst.verd, Inst.time]
      rfl
    · simp only [sum_flatMap_ite, posCntAux, mkAux, List.map_map, zero_add]
      congr 1
      apply List.map_congr_left
      intro p _
      simp only [Function.comp, nEvB, decides, Inst.verd, Inst.time]
      by_cases h1 : accepts a (I.verdA.getD ((x.m * I.nT + t) * I.nK + p.1) 0) = true <;>
        by_cases h2 : p.2 + I.timeA.getD ((x.m * I.nT + t) * I.nK + p.1) 0 ≤ I.B <;>
        by_cases h3 : I.timeA.getD ((x.m * I.nT + t) * I.nK + p.1) 0 ≤ c <;>
        by_cases h4 : 0 < I.score t p.1 <;>
        simp [h1, h2, h3, h4, -Array.getD_eq_getD_getElem?]
  · intro k j hj
    split_ifs at hj with hmt
    · simp only [Bool.and_eq_true, decide_eq_true_eq] at hmt
      rw [tab_ie hP hmt.1 hmt.2 k j hj, sortCapsT_eq]
      rfl
    · simp at hj

/-! ## The children -/

theorem childG_aux (st : St) (s : EStep) (rest' : List ℕ) :
    childG I st s = st.map fun x => x.g + gainAux I x.m s (mkAux I x.m rest' x.run) := by
  simp [childG, gainAux, mkAux, sumBy_eq', List.map_map, Function.comp_def]

/-- **The search's children are the specification's**: on a nonempty state, `evalKidsB` is
`evalKids`, each child paired with its values per model. -/
theorem evalKidsB_eq (hP : Prep I) {st : St} (hst : st ≠ []) (rest : List ℕ) :
    evalKidsB I st rest = (evalKids I st rest).map fun e => (e, childG I st e.1) := by
  unfold evalKidsB evalKids
  simp only [mapS_eq, zipS_eq, colZipS_eq, minZipS_eq]
  rw [List.map_flatMap]
  apply List.flatMap_congr
  intro t _
  rw [List.map_flatMap]
  apply List.flatMap_congr
  intro a _
  simp only [sortCapsT_eq, ustarT_eq hP]
  have hc := sortCaps_pairwise (I.capsOf t)
  have hper : st.map (perB I (rest.erase t) t a (sortCaps (I.capsOf t)).toArray) =
      st.map fun x =>
        ((sortCaps (I.capsOf t)).map fun c => x.g + gainAux I x.m ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run),
         (sortCaps (I.capsOf t)).map fun c => x.g + cbAux I x.m (rest.erase t) ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run),
         (sortCaps (I.capsOf t)).map fun c => posCntAux I x.m ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run)) :=
    List.map_congr_left (fun x _ => perB_eq I hP _ t a x)
  rw [hper]
  simp only [List.map_map, Function.comp_def]
  rw [colZip_map (fun (x : MSt) c => x.g + gainAux I x.m ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run)) _ st hst,
    minZip_map (fun (x : MSt) c =>
      x.g + cbAux I x.m (rest.erase t) ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run)) _ st hst,
    colZip_map (fun (x : MSt) c => posCntAux I x.m ⟨t, a, c⟩ (mkAux I x.m (rest.erase t) x.run)) _ st hst,
    List.zip_map', zip_map_self, zip_map_self, List.zip_map_left, List.map_map]
  simp only [kidDoms, kidCnt]
  apply List.map_congr_left
  intro p _
  simp only [Function.comp, Prod.map, id, kidVal, kidCb, childG_aux I st _ (rest.erase t)]

/-! ## The child step -/

theorem ubSumT_eq (hP : Prep I) (m : ℕ) (s : EStep) (rest' : List ℕ) : ∀ (run : List (ℕ × ℕ)) (acc : ℤ),
    ubSumT I m ((m * I.nT + s.tool) * I.nK) s (bases I m rest') run acc =
      acc + sumBy run (fun p => if decides I m s p.1 p.2 then 0
        else if p.2 + min (I.time m s.tool p.1) s.cap < I.B
          then ubTaskF I m rest' p.1 (p.2 + min (I.time m s.tool p.1) s.cap) else 0)
  | [], acc => by simp [ubSumT, sumBy]
  | p :: ps, acc => by
    have hstep : ubSumT I m ((m * I.nT + s.tool) * I.nK) s (bases I m rest') (p :: ps) acc =
        if decides I m s p.1 p.2 then ubSumT I m ((m * I.nT + s.tool) * I.nK) s (bases I m rest') ps acc
        else if p.2 + min (I.time m s.tool p.1) s.cap < I.B then
          ubSumT I m ((m * I.nT + s.tool) * I.nK) s (bases I m rest') ps
            (acc + ubT I m (bases I m rest') p.1 (p.2 + min (I.time m s.tool p.1) s.cap))
        else ubSumT I m ((m * I.nT + s.tool) * I.nK) s (bases I m rest') ps acc := rfl
    rw [hstep, sumBy_eq', List.map_cons, List.sum_cons]
    have ih := ubSumT_eq hP m s rest' ps
    simp only [sumBy_eq'] at ih
    split_ifs with h1 h2 <;> rw [ih] <;> (try simp only [ubT_eq hP]) <;> ring

theorem aboveT_eq (hP : Prep I) (s : EStep) (rest' : List ℕ) (thr : ℤ) :
    ∀ st : St, aboveT I s rest' thr st (childG I st s) = exactAboveP I st s rest' thr
  | [] => rfl
  | x :: xs => by
    simp only [childG, List.map_cons] at *
    rw [aboveT, ubSumT_eq I hP]
    have ih := aboveT_eq hP s rest' thr xs
    simp only [childG] at ih
    rw [ih, exactAboveP, exactAboveP, List.all_cons]

theorem stepRunT_eq (m : ℕ) (s : EStep) : ∀ run : List (ℕ × ℕ),
    stepRunT I ((m * I.nT + s.tool) * I.nK) s run = stepRun I m s run
  | [] => rfl
  | p :: ps => by
    have ih := stepRunT_eq m s ps
    have hstep : stepRunT I ((m * I.nT + s.tool) * I.nK) s (p :: ps) =
        if decides I m s p.1 p.2 then stepRunT I ((m * I.nT + s.tool) * I.nK) s ps
        else if p.2 + min (I.time m s.tool p.1) s.cap < I.B then
          (p.1, p.2 + min (I.time m s.tool p.1) s.cap) :: stepRunT I ((m * I.nT + s.tool) * I.nK) s ps
        else stepRunT I ((m * I.nT + s.tool) * I.nK) s ps := rfl
    rw [hstep, ih, stepRun, stepRun, List.filterMap_cons]
    split_ifs <;> rfl

theorem childStT_eq (s : EStep) : ∀ st : St, childStT I s st (childG I st s) = childSt I st s
  | [] => rfl
  | x :: xs => by
    have ih := childStT_eq s xs
    simp only [childG, List.map_cons] at ih ⊢
    rw [childStT, ih, stepRunT_eq]
    rfl

/-- **The search's child step is the specification's** on a child paired with its values. -/
theorem kidStepT_eq (hP : Prep I) (L : ℤ) (useTT : Bool) (rec : List ℕ → List EStep → St → ℤ → Inc → Inc)
    (rest : List ℕ) (σ : List EStep) (st : St) (inc : Inc) (e : Kid) :
    kidStepT I L useTT rec rest σ st inc (e, childG I st e.1) = kidStep I L useTT rec rest σ st inc e := by
  unfold kidStepT kidStep
  dsimp only
  rw [aboveT_eq I hP, childStT_eq]

theorem mem_candsAtT {L v : ℤ} {kids : List (Kid × List ℤ)} {st : St} {rest : List ℕ}
    {σ : List EStep} {p : Kid × List ℤ} :
    p ∈ candsAtT I L v kids st rest σ ↔
      p ∈ kids.filter fun p => p.1.2.2.2.isNone && decide (max v L < p.1.2.2.1) := by
  have hc : ∀ x, x ∈ candsOfT L v kids ↔
      x ∈ kids.filter fun p => p.1.2.2.2.isNone && decide (max v L < p.1.2.2.1) :=
    fun x => List.mem_mergeSort
  unfold candsAtT
  dsimp only
  split_ifs
  · rw [List.append_eq, List.mem_append, ← hc]
    simp only [List.mem_map, List.mem_mergeSort]
    constructor
    · rintro (⟨x, ⟨y, hy, rfl⟩, rfl⟩ | h)
      · exact List.mem_of_mem_take hy
      · exact List.mem_of_mem_drop h
    · intro h
      rw [← List.take_append_drop 16 (candsOfT L v kids), List.mem_append] at h
      rcases h with h | h
      · exact Or.inl ⟨_, ⟨p, h, rfl⟩, rfl⟩
      · exact Or.inr h
  · exact hc p

end FirstVerdict.Exec
