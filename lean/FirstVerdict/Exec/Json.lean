/-!
# A small JSON reader and printer for `fvopt` (not verified)

Only Lean core: importing `Lean.Data.Json` makes every `fvopt` process initialize the whole Lean
library (about 40 ms). Numbers are integers (the format has no others; a fraction or exponent is an
error); strings are UTF-8 with the JSON escapes.
-/

namespace FirstVerdict.Exec.Js

inductive J where
  | null
  | bool (b : Bool)
  | num (n : Int)
  | str (s : String)
  | arr (a : Array J)
  | obj (kv : Array (String × J))
  deriving Inhabited

@[inline] def isWs (c : UInt8) : Bool := c == 32 || c == 9 || c == 10 || c == 13

def skipWs (b : ByteArray) (i : Nat) : Nat :=
  if h : i < b.size then (if isWs b[i] then skipWs b (i + 1) else i) else i
termination_by b.size - i

def hexVal (c : UInt8) : Option Nat :=
  if 48 ≤ c && c ≤ 57 then some (c.toNat - 48)
  else if 97 ≤ c && c ≤ 102 then some (c.toNat - 87)
  else if 65 ≤ c && c ≤ 70 then some (c.toNat - 55)
  else none

/-- The string starting after the opening quote at `i`: its text and the index after the closing quote. -/
partial def parseStr (b : ByteArray) (i : Nat) (acc : ByteArray) : Except String (String × Nat) :=
  if i ≥ b.size then .error "unterminated string" else
  let c := b.get! i
  if c == 34 then
    match String.fromUTF8? acc with
    | some s => .ok (s, i + 1)
    | none => .error "invalid UTF-8 in string"
  else if c == 92 then
    if i + 1 ≥ b.size then .error "unterminated escape" else
    let d := b.get! (i + 1)
    let one (x : UInt8) := parseStr b (i + 2) (acc.push x)
    if d == 34 then one 34 else if d == 92 then one 92 else if d == 47 then one 47
    else if d == 98 then one 8 else if d == 102 then one 12 else if d == 110 then one 10
    else if d == 114 then one 13 else if d == 116 then one 9
    else if d == 117 then
      if i + 5 ≥ b.size then .error "short \\u escape" else
      match hexVal (b.get! (i + 2)), hexVal (b.get! (i + 3)), hexVal (b.get! (i + 4)), hexVal (b.get! (i + 5)) with
      | some a, some b', some c', some d' =>
        let code := ((a * 16 + b') * 16 + c') * 16 + d'
        parseStr b (i + 6) (acc ++ (String.singleton (Char.ofNat code)).toUTF8)
      | _, _, _, _ => .error "bad \\u escape"
    else .error "bad escape"
  else parseStr b (i + 1) (acc.push c)

/-- Digits from `i`: the value and the index after them. -/
partial def digits (b : ByteArray) (i : Nat) (acc : Nat) (n : Nat) : Nat × Nat × Nat :=
  if i < b.size && 48 ≤ b.get! i && b.get! i ≤ 57 then digits b (i + 1) (acc * 10 + (b.get! i - 48).toNat) (n + 1)
  else (acc, i, n)

def litAt (b : ByteArray) (i : Nat) (s : String) : Bool :=
  let t := s.toUTF8
  i + t.size ≤ b.size && (List.range t.size).all fun j => b.get! (i + j) == t.get! j

mutual
partial def parseVal (b : ByteArray) (i : Nat) : Except String (J × Nat) := do
  let i := skipWs b i
  if i ≥ b.size then throw "unexpected end of input"
  let c := b.get! i
  if c == 123 then parseObj b (i + 1) #[]
  else if c == 91 then parseArr b (i + 1) #[]
  else if c == 34 then let (s, j) ← parseStr b (i + 1) ByteArray.empty; pure (.str s, j)
  else if c == 116 && litAt b i "true" then pure (.bool true, i + 4)
  else if c == 102 && litAt b i "false" then pure (.bool false, i + 5)
  else if c == 110 && litAt b i "null" then pure (.null, i + 4)
  else if c == 45 || (48 ≤ c && c ≤ 57) then
    let neg := c == 45
    let (v, j, n) := digits b (if neg then i + 1 else i) 0 0
    if n = 0 then throw "bad number"
    if j < b.size && (b.get! j == 46 || b.get! j == 101 || b.get! j == 69) then throw "non-integer number"
    pure (.num (if neg then -(v : Int) else v), j)
  else throw s!"unexpected character at {i}"

partial def parseArr (b : ByteArray) (i : Nat) (acc : Array J) : Except String (J × Nat) := do
  let i := skipWs b i
  if i < b.size && b.get! i == 93 then return (.arr acc, i + 1)
  let (v, j) ← parseVal b i
  let j := skipWs b j
  if j < b.size && b.get! j == 44 then parseArr b (j + 1) (acc.push v)
  else if j < b.size && b.get! j == 93 then pure (.arr (acc.push v), j + 1)
  else throw "expected , or ] in array"

partial def parseObj (b : ByteArray) (i : Nat) (acc : Array (String × J)) : Except String (J × Nat) := do
  let i := skipWs b i
  if i < b.size && b.get! i == 125 then return (.obj acc, i + 1)
  if !(i < b.size && b.get! i == 34) then throw "expected a key"
  let (k, j) ← parseStr b (i + 1) ByteArray.empty
  let j := skipWs b j
  if !(j < b.size && b.get! j == 58) then throw "expected :"
  let (v, j) ← parseVal b (j + 1)
  let j := skipWs b j
  if j < b.size && b.get! j == 44 then parseObj b (j + 1) (acc.push (k, v))
  else if j < b.size && b.get! j == 125 then pure (.obj (acc.push (k, v)), j + 1)
  else throw "expected , or } in object"
end

/-- Parse a whole document. -/
def parse (s : String) : Except String J := do
  let b := s.toUTF8
  let (v, j) ← parseVal b 0
  if skipWs b j < b.size then throw "trailing characters"
  pure v

/-- The value of key `k` (the last one if repeated). -/
def J.get? (j : J) (k : String) : Option J :=
  match j with
  | .obj kv => (kv.findRev? (·.1 == k)).map (·.2)
  | _ => none

/-! ## Conversions -/

class From (α : Type) where
  from? : J → Option α

instance : From J := ⟨some⟩
instance : From Int := ⟨fun | .num n => some n | _ => none⟩
instance : From Nat := ⟨fun | .num n => if 0 ≤ n then some n.toNat else none | _ => none⟩
instance : From Bool := ⟨fun | .bool b => some b | _ => none⟩
instance : From String := ⟨fun | .str s => some s | _ => none⟩
instance {α : Type} [From α] : From (Array α) := ⟨fun | .arr a => a.mapM From.from? | _ => none⟩
instance {α : Type} [From α] : From (List α) := ⟨fun | .arr a => (a.mapM From.from?).map Array.toList | _ => none⟩

/-- Field `k` of `j` converted, if present and convertible. -/
def field? {α : Type} [From α] (j : J) (k : String) : Option α := (j.get? k).bind From.from?

/-! ## Printing -/

def escape (s : String) : String :=
  s.foldl (fun acc c =>
    if c == '"' then acc ++ "\\\"" else if c == '\\' then acc ++ "\\\\"
    else if c == '\n' then acc ++ "\\n" else if c == '\r' then acc ++ "\\r" else if c == '\t' then acc ++ "\\t"
    else if c.toNat < 32 then
      let h := Nat.toDigits 16 c.toNat
      acc ++ "\\u" ++ String.ofList (List.replicate (4 - h.length) '0' ++ h)
    else acc.push c) ""

partial def J.compress : J → String
  | .null => "null"
  | .bool b => if b then "true" else "false"
  | .num n => toString n
  | .str s => "\"" ++ escape s ++ "\""
  | .arr a => "[" ++ ",".intercalate (a.toList.map J.compress) ++ "]"
  | .obj kv => "{" ++ ",".intercalate (kv.toList.map fun p => "\"" ++ escape p.1 ++ "\":" ++ p.2.compress) ++ "}"

end FirstVerdict.Exec.Js
