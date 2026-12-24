# CoOpeRace: a meta-verifier for concurrent C programs

CoOpeRace verifies concurrent C programs with eight existing verifiers, its components: Dartagnan, Deagle, Goblint,
iekke, IKOS-ConC, SAF, Theta and ULTIMATE GemCutter. It runs them one after another and delivers the first verdict that
it accepts. It checks the four properties of the concurrency category of the software verification competition
[SV-COMP](https://sv-comp.sosy-lab.org/2027/): no data race, no reachable error call, no signed overflow and memory
safety.

## How it works

Each property has a schedule: the order in which the components run, and a limit on the CPU time of each, its cap. For
data races, IKOS-ConC runs for at most 25 s, then Deagle for 105 s, Goblint and ULTIMATE GemCutter for 15 s each,
Dartagnan for 645 s, Theta for 60 s and iekke for 485 s. Together the caps are more than the 900 s that the competition
allows for a task: a component that ends before its cap leaves time for the next ones.

Where the competition requires a witness, a file with evidence for the verdict, CoOpeRace accepts a verdict only if the
component's witness passes WitnessLint, the competition's check of witness files. The first accepted verdict ends the
run and is delivered with that component's witness.

The schedules are computed. Before the competition, the organizers run all verifiers on its tasks and publish the
results of these pre-runs. From them, the score of any schedule can be simulated without running a verifier, and an
exact optimizer finds the schedule with the highest score. The schedules and the other settings are in a configuration
file, here called a conf; the default, [`conf/svcomp27.json`](conf/README.md), is the one submitted to SV-COMP 2027.

## Result at SV-COMP 2027

CoOpeRace has the highest score in the concurrency category of the
[final results](https://sv-comp.sosy-lab.org/2027/results/results-verified/), and no wrong verdict:

| Category | Tasks | CoOpeRace | Best other score |
|---|---:|---:|---:|
| **C.Concurrency** (normalized, at most 4916) | 2833 | **4102** | 3447 (VeriPick) |
| C.no-data-race.Concurrency | 1138 | 1946 | 1869 (IKOS-ConC) |
| C.unreach-call.Concurrency | 709 | 812 | 743 (VeriPick) |
| C.no-overflow.Concurrency | 677 | 1085 | 939 (Dartagnan) |
| C.valid-memsafety.Concurrency | 309 | 412 | 298 (iekke) |

The first row gives the four properties the same weight, so it is not the sum of the other rows. The competition does
not rank meta-verifiers, which CoOpeRace and VeriPick are. The winner of C.Concurrency is iekke, one of the eight
components, with 3429 points.

## Running CoOpeRace by hand

CoOpeRace runs on Ubuntu 26.04 with [BenchExec](https://github.com/sosy-lab/benchexec)'s Debian package and the Ubuntu
packages that its components need. From a checkout of this repository:

```bash
sudo add-apt-repository ppa:sosy-lab/benchmarking && sudo apt install benchexec python3-venv
python3 -m venv .venv && .venv/bin/pip install fm-tools PyYAML
.venv/bin/python scripts/sv-comp/required-packages.py | xargs sudo apt install -y   # what the components need
.venv/bin/python scripts/download-tools.py              # the eight components, 840 MB from Zenodo, into tools/
./cooperace-run --prop tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i
```

The last line of the output is the verdict, here `CoOpeRace verdict: false(no-data-race)`, and the witness is written
to the working directory as `witness.yml`.

A program of your own has to be preprocessed first. On a 64-bit machine, the result is a 64-bit program, which needs
`--arch LP64`:

```bash
gcc -E -P program.c > program.i
./cooperace-run --arch LP64 --prop tests/properties/no-data-race.prp program.i
```

The files for the other three properties are `unreach-call.prp`, `no-overflow.prp` and `valid-memsafety.prp`, also in
`tests/properties/`. [`docs/running.md`](docs/running.md) says what they mean, how to read the output, what the machine
needs, and which limits are known.

## What is in this repository

**The tool**

- `cooperace` is the launcher, `src/cooperace/` its code, and `cooperace-run` starts it under the competition's limits.
- [`conf/`](conf/README.md): the submitted conf and a description of the format.
- [`docs/`](docs): [running CoOpeRace](docs/running.md), [its components and their licenses](docs/components.md), and
  [building and uploading the SV-COMP archive](docs/archive.md).

**The choice of the schedules**

- [`derivations/svcomp27/`](derivations/svcomp27/README.md): the commands that compute the submitted conf, byte for
  byte, in about 1.5 minutes, from the table of pre-run results attached to the release
  [`svcomp27`](https://github.com/sws-lab/cooperace/releases/tag/svcomp27).
- [`optimizer/`](optimizer/README.md): the exact optimizer that computed it, a branch-and-bound search in Python.
- [`simulator/`](simulator/README.md): what a conf would score on a table of results, without running a component.
- [`lean/`](lean/README.md): proofs in Lean 4 of the facts that the optimizer's search relies on, and `fvopt`, a second
  optimizer, written in Lean, whose search is proved correct.

**The paper**

- [`paper/`](paper/README.md): the data and scripts behind the numbers, the table and the figure of the paper on
  CoOpeRace at SV-COMP 2027, with additional explanations.

**Development**

- `scripts/` downloads the components and builds, checks and uploads the archive.
- `tests/` holds the unit tests, which need no component, and the [integration suite](tests/integration/README.md),
  which runs the real ones.

## How to cite

The version submitted to SV-COMP 2027 is the tag `svcomp27`, archived with its components on Zenodo as
[10.5281/zenodo.24375068](https://doi.org/10.5281/zenodo.24375068). In a checkout of the tag, the submitted conf is not
the default and has [another name](derivations/svcomp27/README.md#expected-result). The paper about it is

> Chris Granbak, Meelis Kull, Simmo Saan and Vesal Vojdani: *CoOpeRace: A Shamelessly Optimized Sequential Portfolio of
> Software Verifiers (Competition Contribution)*, 2026
> ([PDF](https://sws-lab.github.io/cooperace-paper/competition-paper.pdf)).

## License

CoOpeRace's own files are under the MIT license ([`LICENSE`](LICENSE)). The components are under licenses of their own:
[`docs/components.md`](docs/components.md#bundled-components-and-their-licenses) and
[`THIRD-PARTY-SOURCES.md`](THIRD-PARTY-SOURCES.md).
