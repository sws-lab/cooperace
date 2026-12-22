# Additional details

Additional details to the paper on CoOpeRace in SV-COMP 2027: the formulas of the Shapley value and of the
interaction index, which the paper defines in words, and the benchmark families held out in the cross-validation.
`tables/make_details.py` writes the blocks marked as generated from the files under `data/`;
[`data/README.md`](data/README.md) defines the quantities. All scores are normalized C.Concurrency points on the
tasks counted in the organizers' final results.

## The two games

CoOpeRace runs its components one after another. For each property a *schedule* $(i_1,k_1), \dots, (i_m,k_m)$ runs
component $i_j$ with CPU-time cap $k_j$, and the first accepted verdict ends the run. A results table $T$ gives, for
task $x$ and component $i$, the points $s_T(i,x)$ (negative if wrong) and the CPU time $t_T(i,x)$; $\mathrm{val}_T(\sigma)$
is the score of schedule $\sigma$ replayed on $T$ under the paper's cost model ($c_0$ per run, $d$ per step, budget
$B$). The components $N$ are the players, and a game gives a value to every coalition $S \subseteq N$:

- The **oracle game** takes the best component's answer on every task, chosen after seeing the results (the
  virtual best solver):

  $$o_T(S) = \sum_x \max\Big(\lbrace 0\rbrace \cup \lbrace s_T(i,x) : i \in S,\ i \text{ answers } x,\ t_T(i,x) + d \le B - c_0 \rbrace\Big).$$

- The **scheduled game** $v_T(S) = \max_\sigma \mathrm{val}_T(\sigma)$ over the schedules that use only components
  of $S$ (in a fixed order per property, the first verdict decides, each cap leads to a new verdict). It is what the
  best fixed schedule per property scores with $S$, and $v_T(S) \le o_T(S)$.

Below, as in the paper, $v = v_F$ and $o = o_F$ on the final results $F$, one game per property, and the category
game is the sum of the four property games. $v(N)$ is the score of the optimal schedule $\mathrm{opt}(F)$.

## The Shapley value

Let the components join the portfolio one at a time, and credit each with what the best schedule gains when it
joins, $v(S \cup \lbrace i\rbrace) - v(S)$, where $S$ is the set of components that joined before it. A component
that joins first is credited with what it scores alone, $v(\lbrace i\rbrace)$. One that joins last is credited with
its removal cost $v(N) - v(N \setminus \lbrace i\rbrace)$, what the portfolio loses without it. The Shapley value
(Shapley, 1953) does not pick an order. It averages the credit over all $n!$ orders of joining:

$$\phi_i = \sum_{S \subseteq N \setminus \lbrace i\rbrace} \frac{|S|!\,(n-|S|-1)!}{n!}\,\bigl(v(S \cup \lbrace i\rbrace) - v(S)\bigr).$$

The weight of $S$ is the share of the orders in which exactly the components of $S$ join before $i$: $|S|!$ ways to
order them, $(n-|S|-1)!$ ways to order those after $i$. In every order the credits add up to $v(N)$, so the
Shapley values do too: they split the portfolio's points among the components.

**A small example.** With two components $a$ and $b$ there are two orders, and
$\phi_a = \frac{1}{2}\bigl(v(\lbrace a\rbrace) + v(\lbrace a,b\rbrace) - v(\lbrace b\rbrace)\bigr)$.
<!-- BEGIN generated: example -->
Take only Theta and iekke, the two leaders of the paper's table, in unreach-call alone. The best schedule of Theta alone scores v({Theta}) = 733.2, that of iekke alone v({iekke}) = 719.2, and the best schedule of both v({Theta, iekke}) = 747.2 (normalized points; in raw points 734, 720 and 748). There are two orders of joining:

| order of joining | credit of Theta | credit of iekke |
|:---|---:|---:|
| Theta first, then iekke | 733.2 | 14.0 |
| iekke first, then Theta | 28.0 | 719.2 |
| average (Shapley value) | 380.6 | 366.6 |

The two values add up to v({Theta, iekke}) = 747.2. Each component is credited about half of what both score together, much less than what it scores alone, because the two solve mostly the same tasks. The second difference of this pair (next section) is v({Theta, iekke}) - v({Theta}) - v({iekke}) = -705.3: strongly redundant. In the full game of unreach-call, with the other 6 components, the pair's interaction index is -192.2.
<!-- END generated: example -->

**The values of the paper.** The formula needs $v(S)$ for every coalition, $2^n$ per property. With $n = 8$ the
optimizer computes each one exactly: $v(S)$ is the optimum over the schedules of $S$, found by branch and bound.
<!-- BEGIN generated: coalitions -->
`data/paper-numbers/rq3-coalitions.tsv` holds every coalition of every property, 1017 rows, each the value of a search that closed (its bound equals its value). Outside no-data-race a coalition with IKOS-ConC is a copy of the one without it, so 636 searches are distinct; together they took 24.9 s.
<!-- END generated: coalitions -->
The Shapley values are then the formula evaluated on these values. For the category game, ordered by Shapley value,
with the two ends of the joining orders:

<!-- BEGIN generated: shapley-sum -->
| component | joins first: v({i}) | Shapley value | joins last: removal cost |
|:---|---:|---:|---:|
| iekke | 3428.7 | 685.2 | 13.9 |
| Theta | 3300.7 | 666.0 | 19.1 |
| Dartagnan | 3163.6 | 636.5 | 26.4 |
| GemCutter | 2864.4 | 631.2 | 120.3 |
| Deagle | 3057.5 | 570.2 | 2.1 |
| Goblint | 1328.0 | 389.6 | 207.5 |
| SAF | 1676.1 | 338.4 | 75.3 |
| IKOS-ConC | 1163.2 | 234.6 | 46.1 |
| sum |  | 4151.6 |  |

Category game (sum of the four property games), 8 components. The Shapley values add up to v(N) = 4151.6, the score of the best schedule of all 8.
<!-- END generated: shapley-sum -->

For every component the credit for joining first is at least its Shapley value, and that is at least the credit for
joining last: as a rule a component is worth less the more others are already there.

<!-- BEGIN generated: own -->
The first column is not the own score of the paper's Table 1. The own score sums the component's own run on the counted tasks as the organizers scored it; v({i}) is the best schedule of the component alone under CoOpeRace's rules, and the two differ for four components. Theta loses 6.2 for answers too late for CoOpeRace's budget. GemCutter gains 32.0 because its one wrong `true` (in unreach-call, at 756.9 s) is never accepted, as WitnessLint rejects its witness (`data/lint-rejected.tsv`), and loses 2.0 for late answers. Deagle loses 0.6 for late answers. Dartagnan loses 44.3 and Deagle 92.0 on programs that call library functions on which CoOpeRace skips them (`data/guarded-calls.tsv`).
<!-- END generated: own -->

## The interaction index

For a pair $i, j$ and a coalition $S$ of the other components, the *second difference*

$$\Delta_{ij}(S) = v(S \cup \lbrace i,j\rbrace) - v(S \cup \lbrace i\rbrace) - v(S \cup \lbrace j\rbrace) + v(S)$$

is how much more $j$ adds to $S$ when $i$ is already there than when it is not (the same holds with $i$ and $j$
exchanged). It is positive when each adds more if the other is there (synergy) and negative when they overlap
(redundancy). The Shapley interaction index of Grabisch and Roubens (M. Grabisch, M. Roubens: An axiomatic approach
to the concept of interaction among players in cooperative games, International Journal of Game Theory 28(4),
1999) averages it as the Shapley value averages the credit of one component:

$$I_{ij} = \sum_{S \subseteq N \setminus \lbrace i,j\rbrace} \frac{|S|!\,(n-|S|-2)!}{(n-1)!}\,\Delta_{ij}(S).$$

The weights are the share of orders of the other components and the pair, taken as one player, in which exactly
$S$ joins before the pair. For two components alone the index is the one second difference,
$I_{ab} = \Delta_{ab}(\emptyset) = v(\lbrace a,b\rbrace) - v(\lbrace a\rbrace) - v(\lbrace b\rbrace)$, as in the example
above.

**No synergy in the oracle game.** The components exchange nothing, and the oracle game is computed task by task:
on each task it takes the largest of the accepted non-negative scores of the coalition's members, and whether a
member's answer counts does not depend on the others. Adding $j$ to a coalition raises the maximum on a task by
$\max(0, s_j - m)$, where $m$ is the coalition's maximum there; with $i$ present $m$ can only be larger, so the gain
can only be smaller. Hence $\Delta_{ij}(S) \le 0$ for every task and every $S$, and so for the sum over the tasks.
In the scheduled game the components affect each other through the schedule: its order decides whose verdict is
delivered, and all steps share one budget. There a second difference can be positive.

**The index in C.Concurrency.** Scheduled game, per property and for the category (the sum of the four), computed
exactly from `data/paper-numbers/rq3-coalitions.tsv` (stored in `data/paper-numbers/rq3-interactions.tsv`). An
index is zero where one of the two components scores nothing in the property: IKOS-ConC entered no-data-race only,
and SAF scores nothing alone in unreach-call.

<!-- BEGIN generated: interactions -->
| i | j | no-data-race | unreach-call | no-overflow | valid-memsafety | category |
|:---|:---|---:|---:|---:|---:|---:|
| Goblint | IKOS-ConC | -162.3 | 0.0 | 0.0 | 0.0 | -162.3 |
| Goblint | GemCutter | -114.6 | -19.7 | -19.9 | -18.8 | -173.0 |
| Goblint | Dartagnan | -100.8 | -12.4 | -7.4 | -26.1 | -146.6 |
| Goblint | Deagle | -136.5 | -10.4 | -7.0 | -22.2 | -176.1 |
| Goblint | Theta | -117.0 | -11.8 | -9.5 | -22.8 | -161.0 |
| Goblint | SAF | -95.8 | 0.0 | -19.9 | -0.8 | -116.5 |
| Goblint | iekke | -141.8 | -11.7 | -7.4 | -24.0 | -184.8 |
| IKOS-ConC | GemCutter | -174.9 | 0.0 | 0.0 | 0.0 | -174.9 |
| IKOS-ConC | Dartagnan | -133.9 | 0.0 | 0.0 | 0.0 | -133.9 |
| IKOS-ConC | Deagle | -163.2 | 0.0 | 0.0 | 0.0 | -163.2 |
| IKOS-ConC | Theta | -186.9 | 0.0 | 0.0 | 0.0 | -186.9 |
| IKOS-ConC | SAF | -116.8 | 0.0 | 0.0 | 0.0 | -116.8 |
| IKOS-ConC | iekke | -179.2 | 0.0 | 0.0 | 0.0 | -179.2 |
| GemCutter | Dartagnan | -119.2 | -156.4 | -185.3 | -28.5 | -489.4 |
| GemCutter | Deagle | -131.8 | -148.3 | -183.9 | 0.9 | -463.1 |
| GemCutter | Theta | -164.9 | -175.4 | -188.7 | -61.9 | -590.9 |
| GemCutter | SAF | -94.0 | 0.0 | -183.2 | -6.3 | -283.5 |
| GemCutter | iekke | -139.8 | -171.5 | -184.7 | -73.4 | -569.3 |
| Dartagnan | Deagle | -130.9 | -158.8 | -208.1 | -168.3 | -666.1 |
| Dartagnan | Theta | -139.2 | -181.1 | -204.3 | -173.1 | -697.6 |
| Dartagnan | SAF | -93.8 | 0.0 | -159.6 | -4.0 | -257.4 |
| Dartagnan | iekke | -146.0 | -174.7 | -213.5 | -212.1 | -746.3 |
| Deagle | Theta | -140.1 | -160.7 | -196.3 | -116.9 | -614.0 |
| Deagle | SAF | -111.1 | 0.0 | -156.8 | -4.0 | -271.9 |
| Deagle | iekke | -169.1 | -162.1 | -210.4 | -159.3 | -700.9 |
| Theta | SAF | -102.9 | 0.0 | -168.9 | -4.0 | -275.8 |
| Theta | iekke | -157.4 | -192.2 | -200.0 | -205.8 | -755.4 |
| SAF | iekke | -118.0 | 0.0 | -156.9 | -4.0 | -278.9 |

Counts by sign over the 4 properties times 28 pairs, 112 combinations, scheduled game:

|  | no-data-race | unreach-call | no-overflow | valid-memsafety | all |
|:---|---:|---:|---:|---:|---:|
| positive | 0 | 0 | 0 | 1 | 1 |
| zero | 0 | 13 | 7 | 7 | 27 |
| negative | 28 | 15 | 21 | 20 | 84 |

In the oracle game the largest second difference over all properties and pairs is 0.0.
<!-- END generated: interactions -->

The paper reads these numbers as follows. Every index but one is negative or zero, and the two leaders, Theta and iekke, are the most redundant pair in the category, so each costs
little to remove. Single second differences can still be positive without any wrong verdict, because the
components share the budget: GemCutter and Dartagnan each pay for their time with iekke's long step in
valid-memsafety, and together pay only once. That synergy is honest, but no index shows it.
The one positive index, GemCutter and Deagle in valid-memsafety, is a cover-up: in front of Deagle, GemCutter
answers `false` on the two tasks where Deagle's `true` is wrong. With the components' wrong verdicts deleted from
$F$ no index is positive (`data/paper-numbers/rq3-coalitions-nowrong.tsv`). Mostly the tools stand in for
each other. A little synergy is honest: two share one cost. A little is sneaky: on two tasks one answers first where
another is wrong.

## The held-out families

Cross-validation fits a schedule on all parts of the tasks but one, scores it on the part left out, and repeats
this for every part; the held-out score is the sum of these scores. Tasks of one origin resemble each other, so the
paper holds out whole families. Each benchmark directory of C.Concurrency belongs to one of 19 groups by origin.
The groups are dealt, largest first, into five parts: each group goes to the part with the fewest counted tasks so far
(`tables/make_details.py` checks that this rule gives the parts of the data). The groups, with their counted tasks
per property, their part, and the loss and wrong verdicts when the group alone is held out
(`data/paper-numbers/rq2-heldout-groups.tsv`):

<!-- BEGIN generated: groups -->
| group | directories | no-data-race | unreach-call | no-overflow | valid-memsafety | all | part | loss held out alone | wrong |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| cprover-wmm | `pthread-wmm` | 283 | 283 | 283 | 58 | 907 | 0 | 0.0 | 0 |
| goblint-suite | 5 directories | 314 | 130 | 96 | 82 | 622 | 1 | 10.0 | 0 |
| weaver | `weaver`, `weaver-mutants` | 114 | 121 | 92 | 54 | 381 | 2 | 28.7 | 0 |
| purpose-written | 11 directories | 123 | 23 | 13 | 13 | 172 | 3 | 75.6 | 1 |
| cprover-ext | `pthread-ext`, `pthread-ext-mutants` | 76 | 35 | 20 | 21 | 152 | 4 | 0.0 | 0 |
| pthread-original | `pthread` | 55 | 38 | 35 | 16 | 144 | 4 | 5.6 | 0 |
| overflow-twins | `pthread-overflow`, `pthread-race-patterns` | 14 | 0 | 68 | 0 | 82 | 3 | 8.4 | 0 |
| smack-drivers | `pthread-driver-races` | 22 | 18 | 23 | 18 | 81 | 3 | 0.0 | 0 |
| ldv | `ldv-linux-3.14-races`, `ldv-races` | 20 | 12 | 8 | 12 | 52 | 4 | 2.1 | 0 |
| libvsync | `libvsync` | 17 | 12 | 9 | 14 | 52 | 3 | 27.2 | 0 |
| theta | `pthread-theta` | 13 | 13 | 12 | 0 | 38 | 4 | 1.0 | 0 |
| deagle | `pthread-deagle`, `pthread-deagle-mutants` | 24 | 4 | 4 | 3 | 35 | 2 | 0.0 | 0 |
| threader | `pthread-atomic` | 19 | 8 | 3 | 0 | 30 | 4 | 0.0 | 0 |
| lit | `pthread-lit`, `pthread-lit-mutants`, `pthread-lp64-twins` | 12 | 4 | 3 | 7 | 26 | 3 | 0.0 | 0 |
| divine | `pthread-divine` | 16 | 2 | 2 | 2 | 22 | 3 | 0.0 | 0 |
| cseq-complex | `pthread-complex` | 6 | 3 | 3 | 3 | 15 | 2 | 0.0 | 0 |
| c-dac | `pthread-C-DAC` | 4 | 3 | 3 | 1 | 11 | 4 | 0.0 | 0 |
| aser-nondet | `pthread-nondet` | 6 | 0 | 0 | 0 | 6 | 4 | 0.0 | 0 |
| pthread-memsafety | `pthread-memsafety` | 0 | 0 | 0 | 5 | 5 | 2 | 0.0 | 0 |

The 19 groups cover 40 directories and all 2833 counted tasks. Groups with more than 3 directories:

- goblint-suite: `goblint-regression`, `pthread-barrier`, `pthread-locked-creation`, `pthread-once`, `pthread-race-challenges`
- purpose-written: `pthread-array-bounds`, `pthread-atomic-qualifier`, `pthread-barrier-phases`, `pthread-deep-loop`, `pthread-ilp32-twins`, `pthread-join-result`, `pthread-lp64`, `pthread-protocols`, `pthread-recursive-mutex`, `pthread-static-bound`, `pthread-thread-pool`
<!-- END generated: groups -->

The five parts (`data/paper-numbers/rq2-heldout-provenance-folds.tsv`, numbered as there). The held-out score of a
part is the score, on that part, of the schedule fitted on the other four; the gap is what $\mathrm{opt}(F)$ scores
more on the same tasks:

<!-- BEGIN generated: parts -->
| part | groups | no-data-race | unreach-call | no-overflow | valid-memsafety | all | held-out score | opt(F) on the part | gap | wrong |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 283 | 283 | 283 | 58 | 907 | 1536.9 | 1536.9 | 0.0 | 0 |
| 1 | 1 | 314 | 130 | 96 | 82 | 622 | 867.2 | 877.2 | 10.0 | 0 |
| 2 | 4 | 144 | 128 | 99 | 65 | 436 | 548.2 | 577.0 | 28.7 | 0 |
| 3 | 6 | 204 | 59 | 118 | 54 | 435 | 476.0 | 600.4 | 124.4 | 1 |
| 4 | 7 | 193 | 109 | 81 | 50 | 433 | 552.5 | 560.2 | 7.7 | 0 |
| all | 19 | 1138 | 709 | 677 | 309 | 2833 | 3980.8 | 4151.6 | 170.9 |  |
<!-- END generated: parts -->

Every wrong verdict of a held-out schedule is the same: Dartagnan's `true` on
`c/pthread-join-result/dangling-local.yml` in valid-memsafety (`data/paper-numbers/rq2-heldout-wrong.tsv`),
delivered whenever the fit has not seen that task. The summary over the hold-out schemes
(`data/paper-numbers/rq2-heldout.tsv`, `rq2-heldout-random19-summary.tsv`); random parts permute the tasks of each
property at random and cut them into parts of the same sizes:

<!-- BEGIN generated: heldout-summary -->
| hold-out scheme | held-out score | gap to opt(F) | wrong |
|:---|---:|---:|---:|
| five parts by family | 3980.8 | 170.9 | 1 |
| random parts of the same sizes, mean of 20 seeds (min and max of the gap) | 4035.7 | 116.0 (100.7 to 121.8) | 1 |
| one group out, 19 units | 3993.0 | 158.7 | 1 |
| random parts of the 19 groups' sizes, mean of 20 seeds (min and max of the gap) | 4034.7 | 116.9 (105.4 to 126.2) | 1 |

The gap is measured against v(N) = val_F(opt(F)) = 4151.6. Of the gap by family, 54.9 points (32 %) exceed the mean gap with random parts: the price of unseen families rather than unseen tasks.
<!-- END generated: heldout-summary -->

Only the schedule is fitted per part: the order of the components and their caps, with the candidate caps taken
from the CPU times of the verdicts on the training tasks. The cost model, the component trust (some components
contribute only their `true` answers), the WitnessLint check and the textual guards are the same in every fit.
