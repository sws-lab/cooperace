# Additional details to the paper

This document adds to the four pages of the paper on CoOpeRace in SV-COMP 2027
([PDF](https://sws-lab.github.io/cooperace-paper/competition-paper.pdf)):

- the formulas of the two games, the Shapley value and the interaction index, with an example and the values of all
  components and pairs,
- how two components can have synergy although they exchange no information,
- the benchmark families that the cross-validation holds out, and the result for each of them.

Scores are normalized points of C.Concurrency on the counted tasks of the final results.
[`data/README.md`](data/README.md) defines the terms and describes the files that are named here. The tables are
generated from these files by `tables/make_details.py`.

## The two games

CoOpeRace runs its components one after another. For each property, a *schedule* $(i_1,k_1), \dots, (i_m,k_m)$ runs
component $i_j$ with a cap of $k_j$ seconds of CPU time, and the first accepted answer ends the run. A results table
$T$ gives the points $s_T(i,x)$ of component $i$ on task $x$, which are negative if its answer is wrong, and its CPU
time $t_T(i,x)$. We say that $i$ *answers* $x$ if it gives an answer that CoOpeRace accepts. $\mathrm{val}_T(\sigma)$
is the score of the schedule $\sigma$ when it is replayed on $T$ under the paper's cost model: a run costs $c_0 = 10$
s at its start and $d = 1$ s per step on top of the components' CPU time, and its budget is $B = 870$ s.

The components $N$ are the players of two games. Each game gives a value to every coalition $S \subseteq N$:

- The **oracle game** takes the best answer on every task, chosen after seeing the results, as a virtual best solver
  does:

  $$o_T(S) = \sum_x \max\Big(\lbrace 0\rbrace \cup \lbrace s_T(i,x) : i \in S,\ i \text{ answers } x,\ t_T(i,x) + d \le B - c_0 \rbrace\Big).$$

- The **scheduled game** $v_T(S) = \max_\sigma \mathrm{val}_T(\sigma)$ takes the best fixed schedule that runs only
  components of $S$. A fixed schedule has three restrictions. The order of its steps is the same for all tasks of a
  property. The first accepted answer decides, even if it is wrong. The cap of a step is either a time at which the
  component answers some task of $T$, rounded up to a multiple of 5 s and at least 15 s, or the rest of the budget.

On every task, the answer that a schedule delivers is one of those that the oracle chooses from, so
$v_T(S) \le o_T(S)$.

Below, as in the paper, $v = v_F$ and $o = o_F$ are the games on the final results $F$. There is one game per
property, and the game of the category is the sum of these four. $v(N)$ is the score of the optimal schedule
$\mathrm{opt}(F)$.

## The Shapley value

Let the components join the portfolio one at a time, and credit each with what the best schedule gains when it joins,
$v(S \cup \lbrace i\rbrace) - v(S)$, where $S$ is the set of components that joined before it. A component that joins
first is credited with what it scores alone, $v(\lbrace i\rbrace)$. A component that joins last is credited with its
removal cost, $v(N) - v(N \setminus \lbrace i\rbrace)$, which is what the portfolio loses without it. The Shapley
value (L. S. Shapley: A value for n-person games, Contributions to the Theory of Games II, 1953) is the average of the
credit over all $n!$ orders in which the $n$ components can join:

$$\phi_i = \sum_{S \subseteq N \setminus \lbrace i\rbrace} \frac{|S|!\,(n-|S|-1)!}{n!}\,\bigl(v(S \cup \lbrace i\rbrace) - v(S)\bigr).$$

The weight of $S$ is the share of the orders in which exactly the components of $S$ join before $i$: there are $|S|!$
ways to order them and $(n-|S|-1)!$ ways to order the components after $i$. In every order the credits add up to
$v(N)$, so the Shapley values add up to $v(N)$ as well. They divide the points of the portfolio among its components.

**A small example.** With two components $a$ and $b$ there are two orders, and
$\phi_a = \frac{1}{2}\bigl(v(\lbrace a\rbrace) + v(\lbrace a,b\rbrace) - v(\lbrace b\rbrace)\bigr)$.

<!-- BEGIN generated: example -->
Take only Theta and iekke, the two leaders of the paper's Table 1, and only the property unreach-call.
The best schedule of Theta alone scores v({Theta}) = 733.2 normalized points, that of iekke alone
v({iekke}) = 719.2, and the best schedule of both v({Theta, iekke}) = 747.2. In raw points
these are 734, 720 and 748. There are two orders of joining:

| order of joining | credit of Theta | credit of iekke |
|:---|---:|---:|
| Theta first, then iekke | 733.2 | 14.0 |
| iekke first, then Theta | 28.0 | 719.2 |
| average (Shapley value) | 380.6 | 366.6 |

The two Shapley values add up to v({Theta, iekke}) = 747.2. Each component is credited with
about half of what both score together. This is much less than what it scores alone, because the two
solve mostly the same tasks.

The second difference of this pair, which the next section defines, is
v({Theta, iekke}) - v({Theta}) - v({iekke}) = -705.3, so the two are strongly redundant. In the full
game of unreach-call, with the other 6 components, the pair's interaction index is -192.2.
<!-- END generated: example -->

**The values of the paper.** The formula needs $v(S)$ for all $2^n$ coalitions of every property. With $n = 8$ the
optimizer can compute each of them exactly, by branch and bound over the schedules of $S$.

<!-- BEGIN generated: coalitions -->
`data/paper-numbers/rq3-coalitions.tsv` holds these values in 1017 rows. The empty coalition
and, outside no-data-race, IKOS-ConC alone have no row, because their value is 0. IKOS-ConC entered
only no-data-race, so in the other properties a coalition with it has the value of the coalition
without it. This leaves 636 different searches. All were exhaustive, and together they took 24.9 s.
<!-- END generated: coalitions -->

The table gives the Shapley values that follow for the category, with the credit for joining first and for joining
last:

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

The Shapley values add up to v(N) = 4151.6, the score of the best schedule of all 8 components.
<!-- END generated: shapley-sum -->

For every component, the credit for joining first is at least its Shapley value, and the Shapley value is at least the
credit for joining last. As a rule, a component is worth less the more others are already there.

<!-- BEGIN generated: own -->
For four components, v({i}) differs from the own score in the paper's Table 1. The own score sums
the points that the organizers gave the component's own run on the counted tasks. v({i}) is the score
of the best schedule that runs only this component, under CoOpeRace's rules:

- Theta loses 6.2 points, GemCutter 2.0 and Deagle 0.6 for answers that come too late for CoOpeRace's budget.
- GemCutter gains 32.0 points. Its one wrong `true`, in unreach-call after 756.9 s, is never accepted, because
  WitnessLint rejects its witness (`data/lint-rejected.tsv`).
- Dartagnan loses 44.3 and Deagle 92.0 points on programs that call library functions because of which
  CoOpeRace skips them (`data/guards.tsv`, `data/guarded-calls.tsv`).
<!-- END generated: own -->

## The interaction index

For a pair $i, j$ and a coalition $S$ of the other components, the *second difference*

$$\Delta_{ij}(S) = v(S \cup \lbrace i,j\rbrace) - v(S \cup \lbrace i\rbrace) - v(S \cup \lbrace j\rbrace) + v(S)$$

is how much more $j$ adds to $S$ when $i$ is already there than when it is not. Exchanging $i$ and $j$ gives the same
value. A positive second difference means that each of the two adds more if the other is there (synergy). A negative
one means that they overlap (redundancy). The Shapley interaction index of Grabisch and Roubens (M. Grabisch, M.
Roubens: An axiomatic approach to the concept of interaction among players in cooperative games, International Journal
of Game Theory 28(4), 1999) averages the second differences as the Shapley value averages the credit of one component:

$$I_{ij} = \sum_{S \subseteq N \setminus \lbrace i,j\rbrace} \frac{|S|!\,(n-|S|-2)!}{(n-1)!}\,\Delta_{ij}(S).$$

Here the pair joins as if it were one player, and the weight of $S$ is the share of the orders in which exactly the
components of $S$ join before the pair. If there are only two components, the index is their one second difference
$I_{ab} = \Delta_{ab}(\emptyset) = v(\lbrace a,b\rbrace) - v(\lbrace a\rbrace) - v(\lbrace b\rbrace)$, as in the
example above.

**No synergy in the oracle game.** The oracle game is computed task by task. The value $m$ of a coalition on a task is
the highest score among the answers of its members, or 0 if no answer scores more. Whether an answer counts does not
depend on the other members, since the components exchange no information. If $j$ joins and its answer scores $s_j$,
the value rises by $\max(0, s_j - m)$. With $i$ in the coalition, $m$ is at least as large, so the rise is at most as
large. Hence $\Delta_{ij}(S) \le 0$ on every task and for every $S$, and so also for the sum over the tasks.

In the scheduled game the components do affect each other, through the schedule: its order decides whose answer is
delivered, and all steps share one budget. There a second difference can be positive.

**The index in C.Concurrency.** The table gives the index of every pair in the scheduled game, per property and for
the category, which is the sum of the four. The values are computed exactly from those of the coalitions, and
`data/paper-numbers/rq3-interactions.tsv` has them for both games. An index is 0 if one of the two components never
scores in the property: IKOS-ConC entered only no-data-race, and none of SAF's answers in unreach-call scores points.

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

The signs of these indices, for the 112 combinations of 4 properties and 28 pairs:

|  | no-data-race | unreach-call | no-overflow | valid-memsafety | all |
|:---|---:|---:|---:|---:|---:|
| positive | 0 | 0 | 0 | 1 | 1 |
| zero | 0 | 13 | 7 | 7 | 27 |
| negative | 28 | 15 | 21 | 20 | 84 |

In the oracle game, the largest second difference over all properties and pairs is 0.0, as the
argument above predicts.
<!-- END generated: interactions -->

### Synergy between components

All indices but one are negative or zero. The components mostly solve the same tasks and stand in for each other.
Theta and iekke, the two leaders, are the most redundant pair of the category, so removing either of them costs
little.

Still, a second difference can be positive although the components exchange no information. The paper describes two
cases, both in valid-memsafety. Here they are in raw points, where a correct `true` counts 2 and a correct `false` 1:

| coalition $S$ | added | $v(S)$ | with the first | with the second | with both | second difference |
|:---|:---|---:|---:|---:|---:|---:|
| Goblint, iekke | GemCutter, Dartagnan | 390 | 400 | 403 | 420 | 7 |
| Goblint, SAF | GemCutter, Deagle | 148 | 203 | 301 | 387 | 31 |

In normalized points the second differences are 16.0 and 71.1. For both pairs, no other coalition gives a larger one
in valid-memsafety. `data/paper-numbers/rq3-coalitions.tsv` has the values and the best schedules of these coalitions.

**Shared time.** The first case is the innocent form of synergy in the paper. The best schedule of Goblint and iekke
gives iekke 760 s, because some of its answers come late. A component that is added takes time from iekke: with
GemCutter, iekke keeps 435 s, and with Dartagnan 15 s. With both, it also keeps 15 s, so its time is given up only
once. In points:

- GemCutter and Dartagnan each solve 8 tasks that are unsolved without them, worth 16 points. These gains add up.
- The points lost with iekke's late answers do not add up. They are 6 if only GemCutter is added and 3 if only
  Dartagnan is added, but 2 if both are: Dartagnan solves all three tasks that GemCutter costs iekke, and GemCutter
  one of the two that Dartagnan costs it.

The synergy is the difference, 6 + 3 - 2 = 7 points. It occurs only in coalitions with iekke. In all other coalitions
the second difference of GemCutter and Dartagnan is negative or zero, and so their index is negative, -28.5.

**A covered mistake.** The second case is the cover-up in the paper. Deagle's `true` is wrong on two tasks,
`c/pthread-join-result/dangling-local.yml` and `c/pthread/bigshot_s2.yml`, and each wrong `true` costs 32 points. When
only Deagle is added to Goblint and SAF, the portfolio delivers both wrong answers. When GemCutter is added as well,
it runs before Deagle and answers `false` on the two tasks, so the portfolio gets Deagle's correct answers without the
penalty. This gives GemCutter and Deagle the only positive index, 0.9 in valid-memsafety. If the components' wrong
verdicts are deleted from $F$, no index is positive (`data/paper-numbers/rq3-coalitions-nowrong.tsv`).

## The held-out families

Cross-validation divides the tasks into parts. For each part, a schedule is fitted on the other parts and scored on
this one, and the held-out score is the sum of these scores. Every task is thus scored by a schedule that was fitted
without it. Since tasks of one origin resemble each other, the paper holds out whole families. A family consists of
the benchmark directories of C.Concurrency that have the same origin. The families are dealt into five parts, largest
first, each to the part with the fewest counted tasks so far.

The table lists the families with their counted tasks and their part. The last two columns are from a second
cross-validation, in which each family is a part of its own (`data/paper-numbers/rq2-heldout-groups.tsv`): the points
that the schedule fitted on the other 18 families loses on this family against $\mathrm{opt}(F)$, and its wrong
verdicts there.

<!-- BEGIN generated: groups -->
| family | directories | no-data-race | unreach-call | no-overflow | valid-memsafety | all | part | loss if held out alone | wrong verdicts |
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

The 19 families cover all 40 directories and all 2833 counted tasks. The families with more than 3 directories
are:

- goblint-suite: `goblint-regression`, `pthread-barrier`, `pthread-locked-creation`, `pthread-once`, `pthread-race-challenges`
- purpose-written: `pthread-array-bounds`, `pthread-atomic-qualifier`, `pthread-barrier-phases`, `pthread-deep-loop`, `pthread-ilp32-twins`, `pthread-join-result`, `pthread-lp64`, `pthread-protocols`, `pthread-recursive-mutex`, `pthread-static-bound`, `pthread-thread-pool`
<!-- END generated: groups -->

The next table has the results of the five parts, numbered as in
`data/paper-numbers/rq2-heldout-provenance-folds.tsv`. The held-out score of a part is the score, on this part, of the
schedule fitted on the other four. The gap is what $\mathrm{opt}(F)$ scores more on the same tasks.

<!-- BEGIN generated: parts -->
| part | families | no-data-race | unreach-call | no-overflow | valid-memsafety | all | held-out score | opt(F) on the part | gap | wrong verdicts |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 283 | 283 | 283 | 58 | 907 | 1536.9 | 1536.9 | 0.0 | 0 |
| 1 | 1 | 314 | 130 | 96 | 82 | 622 | 867.2 | 877.2 | 10.0 | 0 |
| 2 | 4 | 144 | 128 | 99 | 65 | 436 | 548.2 | 577.0 | 28.7 | 0 |
| 3 | 6 | 204 | 59 | 118 | 54 | 435 | 476.0 | 600.4 | 124.4 | 1 |
| 4 | 7 | 193 | 109 | 81 | 50 | 433 | 552.5 | 560.2 | 7.7 | 0 |
| all | 19 | 1138 | 709 | 677 | 309 | 2833 | 3980.8 | 4151.6 | 170.9 |  |
<!-- END generated: parts -->

The only wrong verdict in these experiments is Dartagnan's `true` on `c/pthread-join-result/dangling-local.yml` in
valid-memsafety. Every schedule that is fitted without this task delivers it
(`data/paper-numbers/rq2-heldout-wrong.tsv`). It is Dartagnan's only wrong verdict in $F$, so nothing in the other
tasks shows the fit that another component should answer first.

The last table compares ways to hold out tasks (`data/paper-numbers/rq2-heldout.tsv`,
`rq2-heldout-random19-summary.tsv`). For the random parts, the tasks of each property are put in random order and cut
into parts of the same sizes as those made of families.

<!-- BEGIN generated: heldout-summary -->
| held out | held-out score | gap to opt(F) | wrong verdicts |
|:---|---:|---:|---:|
| five parts of whole families | 3980.8 | 170.9 | 1 |
| five random parts of the same sizes: mean of 20 seeds (smallest and largest gap) | 4035.7 | 116.0 (100.7 to 121.8) | 1 |
| each of the 19 families alone | 3993.0 | 158.7 | 1 |
| 19 random parts of the families' sizes: mean of 20 seeds (smallest and largest gap) | 4034.7 | 116.9 (105.4 to 126.2) | 1 |

The gap is what opt(F) scores more on all tasks, where it has v(N) = 4151.6 points. For the five parts of whole
families the gap is 54.9 points larger than the mean for random parts of the same sizes. These points are 32% of the
gap, the share that the paper attributes to unfamiliar families.
<!-- END generated: heldout-summary -->

Only the schedule is fitted anew for each part, that is, the order of the components and their caps, with candidate
caps from the tasks that it is fitted on. The components themselves, the cost model, the answers that CoOpeRace
accepts from each component, the WitnessLint check and the textual checks are the same in every fit. The held-out
scores do not show how well these choices carry over to other programs.
