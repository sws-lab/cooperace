# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

"""CoOpeRace runs several verifiers, its components, on a C program and
reports one verdict, with its witness where SV-COMP takes one. The conf
(conf/*.json, described in conf/README.md) gives a strategy for each property:
which components run, in which order and with which limits, and whose answers
decide.

The modules, in a good order to read them, which is about the order in which
a run goes through them:

cli          the command line: checks its input, runs, prints the verdict
config       loads and checks the conf: one Strategy per property
strategy     runs the phases of a Strategy, each component in a thread
verdicts     decides which answer counts, and which components keep running
components   REGISTRY, the components CoOpeRace can run, and ComponentRunner,
             which runs one and reads its verdict and its witness
execution    runs a command under BenchExec's RunExecutor, in a container
witnesses    decides which witness file counts for a verdict, by the witness
             table conf/witnesses.json
witnesslint  runs WitnessLint on a witness, as SV-COMP does
properties   the four properties, recognized by the formulas in a property file
processes    stops components that run together; reads the memory limit and
             the CPU time of the whole run
toolinfo     tool-info modules that the bundled BenchExec lacks, or has in an
             older version

Only components, execution, witnesslint and toolinfo import BenchExec.

TOOL_DIR, the directory of the launcher `cooperace`, holds everything that
CoOpeRace needs: the bundled BenchExec in lib/, the default conf and the
witness table in conf/, and the components in tools/. It follows from the
location of this package, so CoOpeRace runs from any working directory. The
paths that the user gives (the task, the property file and `--conf`) are
relative to the working directory, and the witness is delivered into it.

Importing the package puts the one wheel lib/benchexec-*.whl first on
sys.path, so that this BenchExec is used and no other that may be installed.
If lib/ holds no such wheel, or more than one, the import prints the problem
on stderr and ends the process with status 1.
"""
import glob
import os
import sys

# The directory of the launcher: src/cooperace/__init__.py is two levels below it
TOOL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def find_wheel(tool_dir: str) -> str:
    """The path of the one BenchExec wheel, `tool_dir`/lib/benchexec-*.whl.

    Raises FileNotFoundError, with a message naming lib/, if there is no such
    wheel, and ValueError, naming the wheels, if there are several."""
    wheels = sorted(glob.glob(os.path.join(glob.escape(tool_dir), "lib", "benchexec-*.whl")))
    lib_dir = os.path.join(tool_dir, "lib")
    if not wheels:
        raise FileNotFoundError(f"no BenchExec wheel {os.path.join(lib_dir, 'benchexec-*.whl')}")
    if len(wheels) > 1:
        raise ValueError(f"more than one BenchExec wheel in {lib_dir}: "
                         + ", ".join(os.path.basename(wheel) for wheel in wheels))
    return wheels[0]


try:
    sys.path.insert(0, find_wheel(TOOL_DIR))
except (FileNotFoundError, ValueError) as error:
    print(f"CoOpeRace: error: {error}", file=sys.stderr)
    sys.exit(1)
