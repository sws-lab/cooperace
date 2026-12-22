# fvopt input format (`fvopt-1`)

What `leanengine.export` writes and `../lean/.lake/build/bin/fvopt` reads (reader:
`../lean/FirstVerdict/Exec/Main.lean`). One JSON object per instance (one property):

| field | type | meaning |
|---|---|---|
| `format` | `"fvopt-1"` | |
| `unitsPerSecond` | int `u` | time unit: `core.TICKS` = 10⁸ (10 ns), so the times are `core.Instance.Et` exactly |
| `budget`, `minCap` | int, seconds | `B` and the minimum cap (whole seconds) |
| `tools` | `[name]` | tool order of every array below |
| `nTasks` | int `n` | |
| `verdict` | `[model][tool][task]` int | 0 none, 1 true, 2 false (`data.TRUE`, `data.FALSE`) |
| `time` | `[model][tool][task]` int | time in units; `-1`: no answer time (`inf`), read as `B·u + 1` (runs to the cap) |
| `score` | `[tool][task]` int | score of the row |
| `options` | `[tool][option][verdict]` | accepted-verdict choices per tool; empty: tool not usable |
| `extraCaps` | `[tool][int]` (optional) | caps to add (seeds), in units |
| `capGrid` | int, seconds (optional, default 1) | candidate caps rounded up to a multiple of it (`../derivations/svcomp27/gridopt.py`'s `grid_cap`) |
| `ok` | `[tool][task]` bool (optional, default true) | the row is right (`core.Instance.OK`); for `--nowrong` |

The objective is the minimum over the models listed (one model: that model). The program computes the
candidate caps itself: per usable tool `{B} ∪ {cand(e)}` over its accepted-capable answer times `e ≤ B` in any
model and the extra caps, with `cand(e) = max(minCap, ⌈e/u⌉)` seconds, or `B` when that is at least `B − 1`
(`core._cap_of_ticks`); with `capGrid` g > 1, `cand(e)` is rounded up to a multiple of g seconds before the
comparison with `B − 1`. Caps are never read as lists: a Python caller that replaces `core._cap_of_ticks` must
set `capGrid` (or the candidate sets differ).

A schedule (`--seed`, `eval`, and the `sched` of the output): `[[tool index, [accepted verdicts], cap in units],
...]`, uncapped = `B·u`. Output of `solve`: JSON with `value`, `sched`, `complete` (false: node limit reached),
`bound`, `nodes`, `readMs`, `solveMs`, `nCaps`.

`fvopt serve INSTANCE.json` reads the instance once and then one request per stdin line,
`{"tools": [indices], "seeds": [schedules], "target": U, "timeMs": T, "maxNodes": N, "tt": true, "nowrong": false}`
(all optional;
`tools` restricts the instance to those tools), answering each with one line as `solve` prints it. `solve` and
`serve` stop at `--time-limit-ms`/`timeMs` with the incumbent (`complete: false`; `bound`: the largest bound of an
unexplored subtree, or the incumbent). `--nowrong` (request field `nowrong`) solves the never-wrong objective.
`solve --near REF.json --max-changes K` (REF a schedule as above; a tool index `≥ nT` is a tool the instance lacks)
solves within K changes of REF and adds `found` (false: no schedule within the limit was found, `value` is
`-(1 + nK·Σ|score|)`); not with `--ref` or `--nowrong`.
