# Third-party components under the GPL or LGPL: licenses and source

CoOpeRace's own files are under the MIT license (`LICENSE`). The archive of CoOpeRace that is
submitted to SV-COMP also conveys, that is, distributes, other programs: under `tools/<name>/`,
the components that `tools.txt` names and the checker WitnessLint, each exactly as its Zenodo
archive holds it.

This file names, for each of them, the parts that are under the GNU GPL or LGPL. It says where
their license text is in the archive, and where their Corresponding Source is, the source code that
these licenses require to be available (GPLv3 §6(d), GPLv2 §3, LGPL). The texts of the GPL version 2
and version 3 are also in `LICENSES/GPL-2.0-only.txt` and `LICENSES/GPL-3.0-or-later.txt`.

The source locations are offered for as long as this version of the archive is distributed. If one
becomes unavailable, write to the maintainers of CoOpeRace (https://github.com/sws-lab/cooperace)
for a copy.

## IKOS-ConC (`tools/ikos-conc/`, Zenodo 10.5281/zenodo.24225248)

IKOS-ConC itself is under the NASA Open Source Agreement 1.3 (`tools/ikos-conc/LICENSE.txt`):
Copyright © 2011 United States Government as represented by the Administrator of the National
Aeronautics and Space Administration. All Rights Reserved. Its source:
https://github.com/2393591260/ikos-conc, commit 24358baa4b88209f105a1c17b0b8894dd8589de5
(`tools/ikos-conc/BUILD-INFO.json`) with the patch in `tools/ikos-conc/source-patches/`, and the
Zenodo record above.

- **Parma Polyhedra Library (PPL) 1.2**, Ubuntu package `libppl14` 1:1.2-8.1build5, GPL-3.0-or-later.
  Conveyed as the shared object `tools/ikos-conc/lib/libppl.so.14`, which `lib/libap_ppl.so`
  loads. License: `tools/ikos-conc/licenses/GPL-3` and `licenses/libppl14-copyright`. Corresponding
  Source, in the archive: `tools/ikos-conc/licenses/ppl-source/` (`ppl_1.2.orig.tar.xz`,
  `ppl_1.2-8.1build5.debian.tar.xz`, `.dsc`); the same files at
  https://launchpad.net/ubuntu/+source/ppl/1:1.2-8.1build5.
- **APRON**, LGPL-2.1 with a linking exception, except its PPL domain (`lib/libap_ppl.so`) and its
  product domain (`lib/libap_pkgrid.so`), which are GPL-2.0. Conveyed as the shared objects
  `tools/ikos-conc/lib/libapron.so`, `libap_ppl.so`, `libap_pkgrid.so`, `libboxMPQ.so`,
  `liboctMPQ.so`, `libpolkaMPQ.so`. Licenses: `tools/ikos-conc/licenses/APRON-COPYING`,
  `APRON-PPL-COPYING`, `APRON-products-COPYING`. Source: https://github.com/antoinemine/apron. The
  archive does not record which APRON revision was built.
- Not under the GPL or LGPL: the Python 3.12.3 runtime in `tools/ikos-conc/libexec/` (PSF license,
  `licenses/python3.12-copyright`; its `readline` and `_gdbm` modules use the system's libraries,
  which the archive does not hold), LLVM 14.0.6, Z3, Boost, oneTBB, ICU and libxml2, each with its
  notice in `tools/ikos-conc/licenses/`.

## WitnessLint (`tools/witnesslint/`, Zenodo 10.5281/zenodo.24089806)

A checker, not a component (`tools-checkers.txt`): WitnessLint 2.4 of
https://github.com/sosy-lab/sv-witnesses, the archive SV-COMP 2027 lints witnesses with. It has
no part under the GPL or LGPL: its code is under the Apache License 2.0
(`tools/witnesslint/LICENSE`, `tools/witnesslint/LICENSES/Apache-2.0.txt`), some files under
BSD-2-Clause and CC0-1.0 (`tools/witnesslint/LICENSES/`).

## Goblint (`tools/goblint/`, Zenodo 10.5281/zenodo.24288102)

Goblint is under the MIT license. Source: https://github.com/goblint/analyzer, commit 69e8eb70b.

- **APRON**, LGPL-2.1 with a linking exception: the shared objects `tools/goblint/lib/libapron.so`,
  `libboxD.so`, `liboctD.so`, `libpolkaMPQ.so`. License: `tools/goblint/lib/LICENSE.APRON`.
  Source: https://github.com/antoinemine/apron.
- The OCaml libraries linked statically into `tools/goblint/goblint` that are under the LGPL carry
  the OCaml static-linking exception.

## ULTIMATE GemCutter (`tools/ugemcutter/`, Zenodo 10.5281/zenodo.24339861)

- **Ultimate**, LGPL-3.0 (`tools/ugemcutter/LICENSE`, `LICENSE.GPL.LESSER`, `LICENSE.GPL`).
  Source: https://github.com/ultimate-pa/ultimate, commit c425bfe605 (version
  0.3.2-dev-c425bfe605).
- **LTL2BA** 1.x, GPL-2.0-or-later: `tools/ugemcutter/ltl2ba`. License: `ltl2ba-LICENSE` and
  `LICENSE.GPL` (version 3, which "or later" permits). Source: http://www.lsv.fr/~gastin/ltl2ba/.
- **GNU MP**, **GNU MPFR** and **libpoly**, LGPL-3.0, linked statically into
  `tools/ugemcutter/cvc5`, and GNU MP also into `golem` and `mathsat`. License: `cvc5-LICENSE`,
  which names them, and `LICENSE.GPL.LESSER`. Source: https://gmplib.org, https://www.mpfr.org,
  https://github.com/SRI-CSL/libpoly.
- The GTK+ binding of **SWT**, LGPL-2.1, in the plugin
  `tools/ugemcutter/plugins/org.eclipse.swt.gtk.linux.x86_64_3.135.0.v20260819-1952.jar`. License:
  `about.html` and `about_files/lgpl-v21.txt` in that file. Source:
  https://github.com/eclipse-platform/eclipse.platform.swt.
- Not under the GPL: cvc5 1.4.2 (BSD-3-Clause; built without its optional GPL libraries, per
  `cvc5 --show-config`), Z3 4.15.4 (MIT), Bitwuzla 0.9.1, Golem 0.9.1 (MIT), and MathSAT5, whose
  license (`mathsat-LICENSE`) allows research and evaluation use only.

## Dartagnan (`tools/dartagnan/`, Zenodo 10.5281/zenodo.24326544)

Dartagnan is under the MIT license. Source: https://github.com/hernanponcedeleon/Dat3M, commit
76eef24c7 (version 4.5.0-alpha).

- Its executables `dartagnan/target/dartagnan` and `svcomp/target/svcomp` are native images built
  with Oracle GraalVM 25.0.4+7.1. They contain the Java class library of JDK 25.0.4, GPL-2.0 with
  the Classpath Exception (`tools/dartagnan/LICENSES/GPL-2.0-only.txt`). Source:
  https://github.com/openjdk/jdk25u/releases/tag/jdk-25.0.4%2B7. The licenses of the other
  dependencies in the images are in `tools/dartagnan/LICENSES/`.
- **SMTInterpol**, LGPL-3.0, is one of these dependencies of `dartagnan/target/dartagnan`. License:
  `tools/dartagnan/LICENSES/LGPL-3.0-or-later.txt`. Source:
  https://github.com/ultimate-pa/smtinterpol. The image does not name the version.
- **Yices 2** 2.6.2 with JavaSMT's JNI bindings, GPL-3.0, statically linking GNU MP (LGPL-3.0 or
  GPL-2.0-or-later): `tools/dartagnan/dartagnan/target/libs/libyices2j.so`. License:
  `tools/dartagnan/LICENSES/GPL-3.0-only.txt`. Source: https://github.com/SRI-CSL/yices2, commit
  194350c13137d440d09c94af973222aa3348b5d2, and
  https://github.com/sosy-lab/java-smt/tree/master/lib/native/source/yices2.

## Deagle (`tools/deagle/`, Zenodo 10.5281/zenodo.24356707)

Deagle's `LICENSE` is BSD-4-Clause, with the terms of CBMC and MiniSat. Its archive also holds the
GPL-3.0 text (`tools/deagle/COPYING`). Source: https://github.com/thufv/deagle (version 4.2.0;
`BUILD-INFO.txt` gives the SHA-256 of the wrapper and of `deagle_exe`).

## sv-sanitizers (`tools/sv-sanitizers/`, Zenodo 10.5281/zenodo.24117367), in the archives of confs that run it

The default conf does not run it, so `tools.txt` does not name it; the archive submitted to SV-COMP 2027
(10.5281/zenodo.24375068) holds it, unused. MIT; no bundled third-party code.

## Theta (`tools/theta/`, Zenodo 10.5281/zenodo.24339979)

Theta svcomp27 (version 8.12.1) is under the Apache License 2.0 (`tools/theta/LICENSE`). Source:
https://github.com/ftsrg/theta, release 8.12.1. `tools/theta/LIB_LICENSES.md` holds the license
texts of its libraries and solvers. The parts under the GPL or LGPL are:

- **Yices 2** 2.7.0 with SRI's Java bindings, GPL-3.0, statically linking GNU MP (LGPL-3.0 or
  GPL-2.0-or-later): `tools/theta/lib/libyices2java.so`, and for Windows `yices2java.dll`. License:
  `tools/theta/LIB_LICENSES.md`, whose text on Yices names version 2.6.4 and JavaSMT's bindings.
  Source: https://github.com/SRI-CSL/yices2, commit dc5687ca5964ff44ded1628923b5a878f7a78d59, and
  https://github.com/SRI-CSL/yices2_java_bindings.
- **GNU MPFR**, LGPL-3.0-or-later, in `tools/theta/lib/mpfr_java-1.4-linux64.jar`
  (`libmpfr_java.so`, with MPFR-Java under the University of Illinois/NCSA license; the same file is
  in `theta.jar` and `theta-smtlib.jar`) and in `libbitwuzlaj.so`. The builds for Windows and macOS
  are in `mpfr_java-1.0-windows64.jar`, `mpfr64.dll`, `libbitwuzlaj.dll` and
  `mpfr_java-1.4-osx64.jar`. License: `tools/theta/LIB_LICENSES.md`. Source: https://www.mpfr.org
  and https://github.com/runtimeverification/mpfr-java.
- **libpoly**, LGPL-3.0, and GMP/MPIR, LGPL, as libraries of the cvc5 and CVC4 builds in
  `tools/theta/lib/` and `tools/theta/solvers/cvc5/`. GMP is also part of `libbitwuzlaj.so`,
  `libmathsat5j.so` and `libopensmtj.so` in `tools/theta/lib/` and of
  `tools/theta/solvers/mathsat/5.6.19/bin/mathsat`; `gmp.dll` and `mpir64.dll` are GMP and MPIR for
  Windows. License: `tools/theta/LIB_LICENSES.md`, `tools/theta/solvers/cvc5/1.3.4/COPYING`. Source:
  https://github.com/SRI-CSL/libpoly, https://gmplib.org, https://github.com/cvc5/cvc5 (1.3.4).
- **SMTInterpol** 2.5-1242-g5c50fb6d, LGPL-3.0, in `tools/theta/theta.jar`. License: `COPYING` and
  `COPYING.LESSER` in that file. Source: https://github.com/ultimate-pa/smtinterpol, commit 5c50fb6d.
- **jhoafparser** 1.1.1, LGPL-2.1-or-later: `tools/theta/lib/jhoafparser-1.1.1.jar`, which also holds
  its source, and in `theta.jar`. License: `LICENSE` and `README` in these files.
- Not under the GPL: Z3 (MIT), Bitwuzla 0.9.1 (MIT), cvc5 (BSD-3-Clause, built without GPL
  libraries per its `COPYING`), JavaSMT (Apache-2.0), and MathSAT5 5.6.19, whose license
  (`tools/theta/solvers/mathsat/5.6.19/LICENSE.txt`) allows research and evaluation use only.

## SAF (`tools/saf/`, Zenodo 10.5281/zenodo.24267653)

SAF svcomp27 (version 0.1.0) is under the MIT License (`tools/saf/LICENSE`, "Copyright (c) 2025
SAF Contributors"; the record's license is MIT too). Source:
https://github.com/Static-Analyzer-Factory/static-analyzer-factory. Nothing in it is under the GPL
or LGPL: `bin/saf` links LLVM 21 (Apache-2.0 WITH LLVM-exception) and Z3 (through the Rust crates
`z3` 0.19.7 and `z3-sys`, MIT) statically, and Rust crates under MIT or Apache-2.0; the archive
carries no notice files for them. At run time it calls the image's clang-21 and opt-21.

## iekke (`tools/iekke/`, Zenodo 10.5281/zenodo.24279954)

No part of iekke 2.0 is under the GPL or LGPL. Its
`tools/iekke/License.txt` names Deagle's copyright (Fei He, Zhihang Sun and Hongyu Fan, Tsinghua
University) and that of the iekke authors (University of Molise, GSSI, Stellenbosch University,
University of Salerno, Diffblue), says "Except where otherwise noted, Deagle is distributed under
the BSD 4-Clause License", and reproduces the BSD-4-Clause terms of Deagle and of CBMC (Daniel
Kroening, Edmund Clarke) and the MIT terms of MiniSat; `iekke_exe` also contains Glucose (glucose-syrup),
whose terms the file does not reproduce. Source: https://github.com/pac-lab00/Iekke (branch
`narrow-spec`). As with Deagle, the BSD-4-Clause terms ask advertising materials that mention
features or use of this software to display: "This product includes software developed by Fei He,
Zhihang Sun, and Hongyu Fan, School of Software, Tsinghua University." and "This product includes
software developed by Daniel Kroening, Edmund Clarke, Computer Science Department, University of
Oxford, Computer Science Department, Carnegie Mellon University."
