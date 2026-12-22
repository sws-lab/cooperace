# CoOpeRace: a meta-verifier for concurrent C programs

CoOpeRace verifies concurrent C programs with eight existing verifiers: Dartagnan, Deagle, Goblint, iekke, IKOS-ConC,
SAF, Theta and ULTIMATE GemCutter. It runs them one after another, each with a CPU-time limit of its own, and delivers
the first verdict that it accepts, with the witness of the verifier that gave it. It checks the four properties of
SV-COMP's concurrency category, each with a schedule of its own: no data race, no reachable error call, no signed
overflow and memory safety. An exact optimizer computes the schedules from the results of the competition's pre-runs.

## Result at SV-COMP 2027

CoOpeRace has the highest score in the concurrency category of the
[final results](https://sv-comp.sosy-lab.org/2027/results/results-verified/), and no wrong verdict:

| Category | Tasks | CoOpeRace | Best other score |
|---|---|---|---|
| **C.Concurrency** (normalized, at most 4916) | 2833 | **4102** | 3447 (VeriPick) |
| C.no-data-race.Concurrency | 1138 | 1946 | 1869 (IKOS-ConC) |
| C.unreach-call.Concurrency | 709 | 812 | 743 (VeriPick) |
| C.no-overflow.Concurrency | 677 | 1085 | 939 (Dartagnan) |
| C.valid-memsafety.Concurrency | 309 | 412 | 298 (iekke) |

The competition's ranking leaves out meta-verifiers: in C.Concurrency it names iekke first, one of the eight
components, with 3429 points.

## Running CoOpeRace by hand

CoOpeRace runs on Ubuntu 26.04 with [BenchExec](https://github.com/sosy-lab/benchexec)'s Debian package and the Ubuntu
packages of its components; [`docs/running.md`](docs/running.md) says what the machine needs, and what else can be set.
From a checkout of this repository:

```bash
sudo add-apt-repository ppa:sosy-lab/benchmarking && sudo apt install benchexec python3-venv
python3 -m venv .venv && .venv/bin/pip install fm-tools requests beautifulsoup4 PyYAML
.venv/bin/python scripts/sv-comp/required-packages.py | xargs sudo apt install -y   # what the components need
.venv/bin/python scripts/download-tools.py              # the eight components, 840 MB from Zenodo, into tools/
./cooperace-run --prop tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i
```

The last line of the output is the verdict, here `CoOpeRace verdict: false(no-data-race)`, and the witness is written
to the working directory. For a program of your own, give a preprocessed C file and one of the property files
`no-data-race.prp`, `unreach-call.prp`, `no-overflow.prp` and `valid-memsafety.prp` in `tests/properties/`, with
`--arch LP64` for a 64-bit program.

## Deriving the submitted configuration

[`derivations/svcomp27/`](derivations/svcomp27/README.md) computes the submitted configuration, `conf/svcomp27.json`,
byte for byte from the table of pre-run results, which is attached to the release
[`svcomp27`](https://github.com/sws-lab/cooperace/releases/tag/svcomp27). The computation takes about 1.5 minutes.

## What is in this repository

- The tool: the launcher `cooperace`, its code in `src/cooperace/` and the confs in `conf/`, a strategy per
  property ([`conf/README.md`](conf/README.md)). The SV-COMP archive holds these.
- [`optimizer/`](optimizer/README.md): the exact optimizer. From a table of pre-run results it finds per property
  the schedule (tool order, CPU caps, accepted verdicts) with the highest score under the model, by branch and bound.
- [`simulator/`](simulator/README.md): the model's execution of a conf on the per-task results of a pre-run. The
  optimizer takes the property list, the task universe and the guards from it.
- [`paper/`](paper/README.md): the data and scripts behind the numbers, the table and the figure of the SV-COMP 2027
  competition paper, and additional details to it.
- [`derivations/svcomp27/`](derivations/svcomp27/README.md): how the optimizer computes the submitted conf
  `conf/svcomp27.json`, with the command that reproduces it byte for byte from the pre-run table.
- [`lean/`](lean/README.md): the Lean 4 proofs of the facts that the optimizer's search relies on, and `fvopt`, an
  optimizer written in Lean with a proof that its branch and bound is correct.
- `scripts/` and `tests/`: downloading the components, building, smoke-testing and uploading the archive, and the
  tool's tests; `.github/workflows/ci.yml` runs the checks that need no component.
- `docs/`: [running CoOpeRace, its tests and its known limits](docs/running.md),
  [the components](docs/components.md), their lock files and licenses, and
  [building and uploading the SV-COMP archive](docs/archive.md).
- [`src/tool_combinations/`](src/tool_combinations/README.md): downloading the results of an earlier SV-COMP and
  scoring combinations of its tools; [`svcomp2025_results/`](svcomp2025_results/README.md) holds results of 2025.

## How to cite

The version submitted to SV-COMP 2027 is the tag `svcomp27`, archived with its components on Zenodo as
[10.5281/zenodo.24375068](https://doi.org/10.5281/zenodo.24375068). The paper about it is

> Chris Granbak, Meelis Kull, Simmo Saan and Vesal Vojdani: *CoOpeRace: A Shamelessly Optimized Sequential Portfolio of
> Software Verifiers (Competition Contribution)*, 2026
> ([PDF](https://sws-lab.github.io/cooperace-paper/competition-paper.pdf)).

## License

CoOpeRace's own files are under the MIT license ([`LICENSE`](LICENSE)). The components are under licenses of their own:
[`docs/components.md`](docs/components.md#bundled-components-and-their-licenses) and
[`THIRD-PARTY-SOURCES.md`](THIRD-PARTY-SOURCES.md).
