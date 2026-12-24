# The components

CoOpeRace is a meta-verifier: it runs other verifiers, its components, and delivers the verdict of one of them. This
document lists the components, says how their archives are chosen and installed, and gives their licenses.

## The components of the default conf

The default conf, CoOpeRace's configuration file [`conf/svcomp27.json`](../conf/README.md), runs eight components:

| Component | Version | Technique | Properties | Zenodo record |
|---|---|---|---|---|
| [Dartagnan](https://github.com/hernanponcedeleon/Dat3M) | 4.5.0-alpha | bounded model checking for weak memory | all four | [24326544](https://doi.org/10.5281/zenodo.24326544) |
| [Deagle](https://github.com/thufv/Deagle) | 4.2.0 | bounded model checking with partial orders | all four | [24356707](https://doi.org/10.5281/zenodo.24356707) |
| [Goblint](https://goblint.in.tum.de/) | svcomp27 | abstract interpretation, portfolio | all four, only `true` | [24288102](https://doi.org/10.5281/zenodo.24288102) |
| [iekke](https://github.com/pac-lab00/Iekke) | 2.0 | bounded model checking with an encoding like that of CSeq | all four | [24279954](https://doi.org/10.5281/zenodo.24279954) |
| [IKOS-ConC](https://github.com/2393591260/ikos-conc) | 1.0 | abstract interpretation, SMT check | no-data-race | [24225248](https://doi.org/10.5281/zenodo.24225248) |
| [SAF](https://github.com/Static-Analyzer-Factory/static-analyzer-factory) | 0.1.0 | abstract interpretation, bug finding | no-overflow; valid-memsafety, only `true` | [24267653](https://doi.org/10.5281/zenodo.24267653) |
| [Theta](https://github.com/ftsrg/theta) | 8.12.1 | counterexample-guided abstraction refinement (CEGAR), bounded model checking | all four | [24339979](https://doi.org/10.5281/zenodo.24339979) |
| [ULTIMATE GemCutter](https://ultimate-pa.org) | 0.3.2-dev-c425bfe605 | commutativity, CEGAR | all four | [24339861](https://doi.org/10.5281/zenodo.24339861) |

The four properties are no-data-race, unreach-call, no-overflow and valid-memsafety. "Only `true`" means that CoOpeRace
accepts no other verdict of the component on that property. The order of the components and their time limits are in
[`conf/README.md`](../conf/README.md#the-default-conf-confsvcomp27json).

The schedules were computed from the results of the pre-runs, the organizers' runs before the competition. For Goblint,
iekke, IKOS-ConC and SAF, the table gives the archive that ran in their last pre-run. For Dartagnan, Deagle, Theta and
ULTIMATE GemCutter, it gives a newer archive, for which there were no pre-run results.

CoOpeRace also bundles WitnessLint 2.4 ([sv-witnesses](https://github.com/sosy-lab/sv-witnesses)), the competition's
check of witness files. It runs WitnessLint on the witness of each verdict that needs one.

CoOpeRace can run six more verifiers, which the default conf does not use: sv-sanitizers, ULTIMATE Automizer, ULTIMATE
Taipan, nacpa, CPAchecker and RacerF. The entry of a component in `REGISTRY` in
[`src/cooperace/components.py`](../src/cooperace/components.py) says how it is run and where it writes its witness.

## The lock files

A lock file names the exact archive of each component. It has one line `<name>: <DOI>` per component. The name is that
of the component's entry in [fm-tools](https://gitlab.com/sosy-lab/benchmarking/fm-tools), the registry from which
SV-COMP takes the archives, options and required Ubuntu packages of the verifiers. The DOI is that of its archive at
Zenodo.

| Lock file | Contents |
|---|---|
| [`tools.txt`](../tools.txt) | the components of the default conf, which the SV-COMP archive contains |
| [`tools-checkers.txt`](../tools-checkers.txt) | WitnessLint, which the SV-COMP archive contains too |
| [`tools-pool.txt`](../tools-pool.txt) | the further verifiers that CoOpeRace can run; `make svcomp` packs one only if the conf of the archive runs it |

`scripts/download-tools.py` installs these archives. It needs the packages `fm-tools` and `PyYAML`, which the
[README's commands](../README.md#running-cooperace-by-hand) install into `.venv`:

```bash
.venv/bin/python scripts/download-tools.py          # the archives of tools.txt and tools-checkers.txt, into tools/
.venv/bin/python scripts/download-tools.py --pool   # also those of tools-pool.txt
.venv/bin/python scripts/download-tools.py --check  # says whether tools/ and tools-options.json match the lock files
```

The script unpacks an archive into `tools/<name>/` and records its DOI in `tools/<name>/.doi`. It also writes
[`tools-options.json`](../tools-options.json), with the options that fm-tools gives for this version of the component
(`benchexec_toolinfo_options`). CoOpeRace runs each component with the options in this file, and it refuses to run one
whose `.doi` is not the DOI recorded there.

When a newer archive of a verifier is registered, fm-tools replaces the DOI of its version. The script therefore reads
fm-tools at one fixed commit, `FM_TOOLS_REVISION` in `scripts/download-tools.py`. That commit lists every archive of the
three lock files except two of the pool. For these two, [`tools-unlisted.txt`](../tools-unlisted.txt) names another
commit that lists them, and the script reports them on lines that begin with `EXCEPTION`.

To take another archive of a component, put its DOI into the lock file and set `FM_TOOLS_REVISION` to a commit of
fm-tools that lists it and the other archives, or give a checkout of fm-tools with `--fm-tools-dir`. With
`--options-only`, the script writes `tools-options.json` and downloads no archive. The
[smoke test of a component](component-smoke-test.md) shows within minutes whether CoOpeRace runs the new archive.

## Bundled components and their licenses

CoOpeRace's own files are under the MIT license (`LICENSE`). The SV-COMP archive also holds, under
`tools/<name>/`, the components of `tools.txt`, each exactly as its Zenodo archive holds it, with its
own license files and third-party notices, which apply to it alone; CoOpeRace runs each as a separate
program. One of them needs a notice here:

- **IKOS-ConC** (`tools/ikos-conc/`, Zenodo 10.5281/zenodo.24225248, by Ronghui Ruan) is a
  Modification of NASA's IKOS (`tools/ikos-conc/MODIFICATIONS.txt`) and is distributed under the NASA
  Open Source Agreement 1.3 (`tools/ikos-conc/LICENSE.txt`):
  Copyright © 2011 United States Government as represented by the Administrator of the National
  Aeronautics and Space Administration. All Rights Reserved.
  Its source code is at <https://github.com/2393591260/ikos-conc>, revision
  24358baa4b88209f105a1c17b0b8894dd8589de5 (`tools/ikos-conc/BUILD-INFO.json`), with the patch in
  `tools/ikos-conc/source-patches/`; the notices of the libraries it bundles are in
  `tools/ikos-conc/licenses/`, with the corresponding source of the Parma Polyhedra Library (GPL-3.0)
  in `tools/ikos-conc/licenses/ppl-source/`. Neither NASA nor the authors of IKOS-ConC endorse
  CoOpeRace.

[`THIRD-PARTY-SOURCES.md`](../THIRD-PARTY-SOURCES.md) names the parts of the bundled programs that are under the GPL or
LGPL, and says where the license text of each is in the archive and where its Corresponding Source is. Such parts are in
Dartagnan, Goblint, IKOS-ConC, Theta and ULTIMATE GemCutter. The archive also holds the texts
`LICENSES/GPL-2.0-only.txt` and `LICENSES/GPL-3.0-or-later.txt`.
