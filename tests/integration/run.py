#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

"""Integration suite for the components of CoOpeRace.

For every component that is installed under tools/ (Goblint, Dartagnan,
ULTIMATE Automizer, sv-sanitizers, Deagle, iekke, ULTIMATE GemCutter) the suite runs a handful of
small tasks, each of one property (`property` in manifest.json, no-data-race
where a task names none)

  * with the component alone, through the component's own BenchExec tool-info
    module and the options that tools-options.json of the checkout records
    for it (the `benchexec_toolinfo_options` of its fm-tools version; the
    reference), under the BenchExec of the wheel in the checkout's lib/, the
    version whose tool-info modules CoOpeRace itself imports;
  * inside CoOpeRace with a one-component configuration (conf/only-*.json);
  * inside CoOpeRace with each production configuration
    (conf/bracket.json, for which the tasks were picked, or the ones
    given with --config);
  * inside CoOpeRace with each configuration of the suite (`configurations`
    in manifest.json, conf/goblint-1s.json), on the tasks that name
    it,

validates the witness of every `false` verdict with a violation witness
validator of the chosen witness format (by default YAML 2.2, with the
validators proposed for SV-COMP 2027) and checks its format with the format's
linter, and prints one table of task x configuration and the result of these
checks (see README.md):

  1  no run gives a wrong verdict
  2  each component alone gives the expected verdict on its own tasks, and a
     validator confirms its witness (otherwise the task is a bad pick)
  3  inside CoOpeRace with one component, the component gives the verdict it
     gives alone
  4  every `false` of CoOpeRace delivers a witness file of the format, where
     the witness table requires one for the task's property, that the
     validator named in manifest.json confirms (where it names one) and the
     format's linter accepts, produced by the component that answered
  5  each production configuration and configuration of the suite gives the
     expected verdict on every task it runs
  6  every output of CoOpeRace follows the protocol: the verdict line last,
     `CoOpeRace result from: X` before a true or false, each component
     block closed, no `CoOpeRace: error:`; a `false` delivers the format's
     witness file where the witness table requires one, and no two files of
     one format, and a YAML witness has a version that conf/witnesses.json
     accepts for the task's property; a `true` delivers witness.yml with
     one accepted version where the table requires a witness for it
  7  each component limit of the configuration (memoryLimits, cpuTimeLimits)
     is printed with the configured value whenever that component started;
     a phase's wall-time limit is printed with its value when it passes,
     and a component only in that phase ends within it
  8  in goblint-1s, the 1 s CPU-time limit ends Goblint (status
     TIMEOUT) and a later phase gives the expected verdict
  9  the verdict is the one the components' answers decide, and no
     component that could still have changed it was stopped; no component
     runs twice

Every verifier, validator and ./cooperace run goes through `benchexec`.
`validate` and `check` take the runs, the tasks and the witness format
recorded in DIR/meta.json by `run`, and ignore the options that choose them.

    run.py [run] [--out DIR] [--cooperace-dir DIR] [--validators DIR]
                 [--config conf/x.json ...] [--components goblint,dartagnan,...]
                 [--tasks SUBSTRING ...] [-j 14 | -N 1] [--allowed-cores 14,15]
                 [--cores 2] [--memlimit "1 GB"] [--timelimit 90] [--walltimelimit 120]
                 [--no-validation] [--cross] [--witness-format yaml-2.2]
                 [--cooperace-option OPT ...] [--benchexec-args "ARGS"]
    run.py validate --out DIR         # validate and check the verification runs in DIR
    run.py check --out DIR            # redo the table and the checks from DIR

Exit status: 0 when every check passes, 1 when one fails, 2 when the suite
could not run.
"""
import argparse
import bz2
import glob
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TASKS = HERE / "c"
# The property files, <property>.prp, and the property of a task of
# manifest.json that names none.
PROPERTIES = TASKS / "properties"
DEFAULT_PROPERTY = "no-data-race"

# The components of CoOpeRace: the directory under tools/ (the key), the
# BenchExec tool-info module and the name in conf/*.json.  The options of a
# component run alone are those tools-options.json records for it
# (reference_options).
COMPONENTS = {
    "goblint": dict(module="benchexec.tools.goblint", name="Goblint"),
    "dartagnan": dict(module="benchexec.tools.dartagnan", name="Dartagnan"),
    "uautomizer": dict(module="benchexec.tools.ultimateautomizer", name="ULTIMATE Automizer"),
    "sv-sanitizers": dict(module="benchexec.tools.sv-sanitizers", name="sv-sanitizers"),
    "deagle": dict(module="benchexec.tools.deagle", name="Deagle"),
    "iekke": dict(module="benchexec.tools.iekke", name="iekke"),
    "ugemcutter": dict(module="benchexec.tools.ultimategemcutter", name="ULTIMATE GemCutter"),
}

# Tool directories under tools/ of the names that conf/*.json may use
# (the `directory` of each entry of REGISTRY in src/cooperace/components.py).
TOOL_DIRS = {
    "Goblint": "goblint", "Deagle": "deagle", "Dartagnan": "dartagnan",
    "ULTIMATE Automizer": "uautomizer", "ULTIMATE GemCutter": "ugemcutter",
    "ULTIMATE Taipan": "utaipan", "nacpa": "nacpa",
    "CPAchecker": "cpachecker", "sv-sanitizers": "sv-sanitizers",
    "RacerF": "racerf", "iekke": "iekke", "IKOS-ConC": "ikos-conc", "Theta": "theta",
    "SAF": "saf",
}

# Witness formats.  A format names the file a verifier writes (collected from
# the verification run's result files), the validators that read it, the
# linters that check its syntax, one per kind of witness (none if there is
# none), and how to read the producer out of it.  Per validator and linter:
# directory under the validators directory (as scripts/download-validators.py
# names it), BenchExec tool-info module, the options in front of the witness
# option, the name of the option that takes the witness, and the kind of
# witness it checks: "violation" (of a `false`; the validator confirms it by
# answering false) or "correctness" (of a `true`; confirmed by answering
# true).  The manifest names, per task, a validator of the chosen format, of
# the kind of the task's expected verdict.
#
# yaml-2.2 is what SV-COMP 2027 requires (a violation witness in YAML format
# 2.2, or a correctness witness in format 2.1 or higher, in witness.yml).  Its
# validators and linter are the versions of the tracks "Validation of
# Violation Witnesses v2" and "Validation of Correctness Witnesses v2" in
# fm-tools (ULTIMATE Automizer !1172, Theta !1196, ConcurrentWitness2Test
# !1198 and WitnessLint !1173, open on 2026-10-17; ULTIMATE GemCutter
# svcomp27-correctness), with the `benchexec_toolinfo_options` of those
# versions.  graphml-1.0 is what SV-COMP 2026 validated, with the options of
# the validators' bench-defs definitions `*-validate-violation-witnesses-v1.xml`
# at tag svcomp26.
def graphml_producer(witness):
    """The `producer` named in a graphml witness, or None."""
    try:
        root = ET.parse(witness).getroot()
    except (ET.ParseError, OSError):
        return None
    ns = "{http://graphml.graphdrawing.org/xmlns}"
    key = {k.get("id") for k in root.iter(ns + "key") if k.get("attr.name") == "producer"}
    for d in root.iter(ns + "data"):
        if d.get("key") in key:
            return (d.text or "").strip()
    return None


def yaml_producer(witness):
    """The `metadata.producer.name` of the first entry of a YAML witness, or
    None."""
    try:
        import yaml  # a BenchExec dependency
        entries = yaml.safe_load(Path(witness).read_text())
        return str(entries[0]["metadata"]["producer"]["name"]).strip()
    except Exception:
        return None


WITNESS_FORMATS = {
    "yaml-2.2": dict(
        file="witness.yml",
        producer=yaml_producer,
        validators={
            "uautomizer": dict(dir="uautomizer-svcomp27-violation", kind="violation",
                               module="benchexec.tools.ultimateautomizer",
                               options=["--full-output", "--witness-type", "violation_witness"],
                               witness_option="--validate"),
            "theta": dict(dir="theta-svcomp27-validator", kind="violation",
                          module="benchexec.tools.theta",
                          options=["--svcomp", "--portfolio", "STABLE", "--loglevel", "RESULT"],
                          witness_option="--witness"),
            "concurrentwitness2test": dict(dir="concurrentwitness2test-svcomp27", kind="violation",
                                           module="benchexec.tools.concurrentwitness2test",
                                           options=[], witness_option="--witness"),
            "uautomizer-correctness": dict(dir="uautomizer-svcomp27-correctness", kind="correctness",
                                           module="benchexec.tools.ultimateautomizer",
                                           options=["--full-output", "--witness-type", "correctness_witness"],
                                           witness_option="--validate"),
            "ugemcutter-correctness": dict(dir="ugemcutter-svcomp27-correctness", kind="correctness",
                                           module="benchexec.tools.ultimategemcutter",
                                           options=["--full-output", "--witness-type", "correctness_witness"],
                                           witness_option="--validate"),
        },
        linters={
            "violation": dict(name="witnesslint-violation", dir="witnesslint-2.3-violation-witnesses-v2",
                              module="benchexec.tools.witnesslint",
                              options=["--expectViolationWitness", "--ignoreSelfLoops",
                                       "--expectedWitnessVersion", "2"],
                              witness_option="--witness"),
            "correctness": dict(name="witnesslint-correctness", dir="witnesslint-2.3-correctness-witnesses-v2",
                                module="benchexec.tools.witnesslint",
                                options=["--expectCorrectnessWitness", "--ignoreSelfLoops",
                                         "--expectedWitnessVersion", "2"],
                                witness_option="--witness"),
        }),
    "graphml-1.0": dict(
        file="witness.graphml",
        producer=graphml_producer,
        linters={},
        validators={
            "dartagnan": dict(dir="dartagnan-svcomp26-validation", kind="violation",
                              module="benchexec.tools.dartagnan",
                              options=[], witness_option="-witness"),
            "uautomizer": dict(dir="uautomizer-svcomp26-violation", kind="violation",
                               module="benchexec.tools.ultimateautomizer",
                               options=["--full-output", "--witness-type", "violation_witness"],
                               witness_option="--validate"),
            "cpachecker": dict(dir="cpachecker-4.2.2-validation-violation", kind="violation",
                               module="benchexec.tools.cpachecker",
                               options=["--violation-witness-validation", "--heap", "5000m",
                                        "--benchmark",
                                        "--option", "witness.checkProgramHash=false",
                                        "--option", "cpa.predicate.memoryAllocationsAlwaysSucceed=true",
                                        "--option", "cpa.smg.memoryAllocationFunctions="
                                                    "malloc,__kmalloc,kmalloc,kzalloc,kzalloc_node,ldv_zalloc,ldv_malloc",
                                        "--option", "cpa.smg.arrayAllocationFunctions=calloc,kmalloc_array,kcalloc",
                                        "--option", "cpa.smg.zeroingMemoryAllocation="
                                                    "calloc,kzalloc,kcalloc,kzalloc_node,ldv_zalloc",
                                        "--option", "cpa.smg.deallocationFunctions=free,kfree,kfree_const"],
                               witness_option="--witness"),
        }),
}
VALIDATION_LIMITS = dict(timelimit="90 s", hardtimelimit="120 s", walltimelimit="120 s", cores="2")

# The data model of an SV-COMP task whose .yml names none.
DEFAULT_DATA_MODEL = "ILP32"


class CouldNotRun(Exception):
    """The suite could not run: bad input, a missing tool, a failed BenchExec
    call.  main prints the message on stderr and exits with status 2."""


# ------------------------------------------------------------------ tasks

def load_tasks(selectors):
    """The tasks of manifest.json whose name contains one of `selectors` (all
    if there are none), each with its `property` (DEFAULT_PROPERTY if the
    manifest names none), and the expected verdict for that property and the
    data model read from the task's own .yml; a .yml without `data_model`
    means DEFAULT_DATA_MODEL. Raises CouldNotRun for a missing .yml or
    property file, a .yml without an expected verdict for the task's
    property, or two tasks with the same file name."""
    manifest = json.loads((HERE / "manifest.json").read_text())
    tasks = []
    for entry in manifest["tasks"]:
        yml = TASKS / (entry["name"] + ".yml")
        try:
            text = yml.read_text()
        except OSError as e:
            raise CouldNotRun(f"missing task {yml}: {e.strerror}") from e
        prop = entry.get("property", DEFAULT_PROPERTY)
        if not property_file(prop).is_file():
            raise CouldNotRun(f"{entry['name']}: no property file {property_file(prop)}")
        expected = re.search(rf"{re.escape(prop)}\.prp\s+expected_verdict:\s*(true|false)\b", text)
        if not expected:
            raise CouldNotRun(f"{yml} has no expected verdict for {prop}.prp")
        data_model = re.search(r"^\s*data_model:\s*(\w+)", text, re.M)
        tasks.append(dict(entry, yml=yml, property=prop, expected=expected.group(1) == "true",
                          data_model=data_model.group(1) if data_model else DEFAULT_DATA_MODEL,
                          id=Path(entry["name"]).name))
    ids = [t["id"] for t in tasks]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        # BenchExec names a task's logs and result files by ${taskdef_name}.
        raise CouldNotRun("task file names must be unique: " + ", ".join(duplicates))
    if selectors:
        tasks = [t for t in tasks if any(s in t["name"] for s in selectors)]
    return manifest, tasks


def property_file(name):
    """The property file of the property `name` among the tasks."""
    return PROPERTIES / f"{name}.prp"


def verdict_of(status):
    """`true` / `false` from a BenchExec status, None for anything else."""
    if status == "true":
        return True
    if status.startswith("false"):
        return False
    return None


# ------------------------------------------------------------ BenchExec

def write_definition(path, tool, rundefs, limits, tasks_of, bench_options=(), required_files=None,
                     result_files="**/witness.*"):
    """Writes a BenchExec benchmark definition to `path`.  `rundefs` is {name:
    [(option, value)]}, `tasks_of[name]` the tasks of that run definition,
    `bench_options` the options of every run definition, and
    `required_files[name]` the patterns of that run definition's
    <requiredfiles>.  The tasks of a run definition are one <tasks> block per
    property, named after it, since BenchExec reads one property file per
    block.  `result_files` is the pattern of <resultfiles>."""
    lines = ['<?xml version="1.0"?>',
             '<!DOCTYPE benchmark PUBLIC "+//IDN sosy-lab.org//DTD BenchExec benchmark 2.3//EN"'
             ' "https://www.sosy-lab.org/benchexec/benchmark-2.3.dtd">',
             f'<benchmark tool={quoteattr(tool)} timelimit={quoteattr(limits["timelimit"])}'
             f' hardtimelimit={quoteattr(limits["hardtimelimit"])}'
             f' walltimelimit={quoteattr(limits["walltimelimit"])}'
             f' memlimit={quoteattr(limits["memlimit"])} cpuCores={quoteattr(limits["cores"])}>',
             f"  <resultfiles>{escape(result_files)}</resultfiles>"]
    lines += [option_xml(o, v, "  ") for o, v in bench_options]
    for name, options in rundefs.items():
        lines.append(f"  <rundefinition name={quoteattr(name)}>")
        lines += [f"    <requiredfiles>{escape(str(f))}</requiredfiles>"
                  for f in (required_files or {}).get(name, ())]
        lines += [option_xml(o, v, "    ") for o, v in options]
        for prop in sorted({t["property"] for t in tasks_of[name]}):
            lines.append(f"    <tasks name={quoteattr(prop)}>")
            for t in tasks_of[name]:
                if t["property"] == prop:
                    lines.append(f"      <include>{escape(str(t['yml']))}</include>")
            lines += [f"      <propertyfile>{escape(str(property_file(prop)))}</propertyfile>", "    </tasks>"]
        lines.append("  </rundefinition>")
    lines.append("</benchmark>")
    Path(path).write_text("\n".join(lines) + "\n")


def option_xml(name, value, indent):
    if value is None:
        return f"{indent}<option name={quoteattr(name)}/>"
    return f"{indent}<option name={quoteattr(name)}>{escape(value)}</option>"


def option_pairs(options):
    """["--conf", "x", "--full-output"] as (name, value) pairs; a flag has value None."""
    pairs, i = [], 0
    while i < len(options):
        if i + 1 < len(options) and not options[i + 1].startswith("-"):
            pairs.append((options[i], options[i + 1]))
            i += 2
        else:
            pairs.append((options[i], None))
            i += 1
    return pairs


SECRET_NAME = re.compile("TOKEN|SECRET|PASSWORD|KEY", re.IGNORECASE)


def bundled_benchexec(cdir):
    """The one BenchExec wheel `lib/benchexec-*.whl` of the checkout `cdir`,
    the BenchExec version whose tool-info modules CoOpeRace imports.  Raises
    CouldNotRun unless there is exactly one."""
    wheels = sorted((cdir / "lib").glob("benchexec-*.whl"))
    if len(wheels) != 1:
        raise CouldNotRun(f"expected one lib/benchexec-*.whl in {cdir}, found {len(wheels)}")
    return wheels[0]


def reference_options(cdir, component):
    """The options of `component` run alone: its `options` in
    tools-options.json of the checkout `cdir`, which scripts/download-tools.py
    writes from the `benchexec_toolinfo_options` of the component's fm-tools
    version, and which CoOpeRace passes to the component.  Raises CouldNotRun
    if the file cannot be read, has no entry for the component, or records
    another DOI than tools/<component>/.doi."""
    path = cdir / "tools-options.json"
    try:
        record = json.loads(path.read_text()).get(component)
    except (OSError, ValueError) as e:
        raise CouldNotRun(f"cannot read {path}: {e}") from e
    if record is None:
        raise CouldNotRun(f"{path} has no entry for {component}")
    doi_file = cdir / "tools" / component / ".doi"
    installed = doi_file.read_text().strip() if doi_file.exists() else None
    if installed != record["doi"]:
        raise CouldNotRun(f"tools/{component} is {installed or 'of no recorded DOI'}, "
                          f"but {path.name} records the options of {record['doi']}")
    return list(record["options"])


def benchexec_environment(wheel=None):
    """The environment `benchexec` is started with.  BenchExec writes the
    environment of its own process into every result XML, so variables whose
    name contains TOKEN, SECRET, PASSWORD or KEY are left out; TMPDIR is /tmp,
    since a TMPDIR that BenchExec overlays makes its container refuse to start.
    With `wheel`, the wheel is first on PYTHONPATH, so that the `benchexec`
    command imports the BenchExec package (the executor and the tool-info
    modules) from the wheel and not from the system's installation."""
    env = {k: v for k, v in os.environ.items() if not SECRET_NAME.search(k)}
    env["TMPDIR"] = "/tmp"
    if wheel is not None:
        env["PYTHONPATH"] = os.pathsep.join(
            [str(wheel)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    return env


def benchexec_command(definition, tool_directory, out_dir, name, args, parallel, allowed_cores):
    """The `benchexec` command line for `definition`, writing its results to
    `out_dir` under `name`, `parallel` runs at a time on `allowed_cores` (a
    comma-separated list, or None to let BenchExec choose)."""
    cmd = ["benchexec", "--tool-directory", str(tool_directory), "-N", str(parallel),
           "--no-compress-results", "--name", name, "-o", str(out_dir) + os.sep]
    if allowed_cores:
        cmd += ["--allowedCores", allowed_cores]
    return cmd + shlex.split(args.benchexec_args) + [str(definition)]


def run_benchexec(definition, workdir, tool_directory, out_dir, name, args, wheel=None):
    """Run `benchexec` on `definition` with `workdir` as the working directory,
    with `wheel` (see benchexec_environment) as its BenchExec if given, -N
    and --allowedCores as `args` give them."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = benchexec_command(definition, tool_directory, out_dir, name, args, args.parallel, args.allowed_cores)
    prefix = f"PYTHONPATH={shlex.quote(str(wheel))} " if wheel is not None else ""
    print("+ (cd", workdir, "&&", prefix + " ".join(shlex.quote(c) for c in cmd), ")", flush=True)
    with open(out_dir / f"{name}.stdout.txt", "w") as log:
        proc = subprocess.run(cmd, cwd=workdir, env=benchexec_environment(wheel),
                              stdout=log, stderr=subprocess.STDOUT)
    if proc.returncode != 0:
        raise CouldNotRun(f"benchexec exited with {proc.returncode}; see {out_dir}/{name}.stdout.txt")


def share_slots(runs, slots):
    """How many runs at a time each of several lanes of benchexec calls
    gets, with `runs` the number of runs of each lane and `slots` the runs
    the suite may have at a time: at least one each, the rest one by one to
    the lane with the most runs per slot, while it has runs left for it.
    Assumes len(runs) <= slots."""
    share = [1] * len(runs)
    for _ in range(slots - len(runs)):
        i = max(range(len(runs)), key=lambda k: runs[k] / share[k])
        if runs[i] <= share[i]:
            break
        share[i] += 1
    return share


def lanes_of(runs, count):
    """The calls, by index into `runs` (the number of runs of each call), in
    `count` lanes whose calls run one after the other: the calls with most
    runs first, each to the lane with the fewest runs so far."""
    lanes = [[] for _ in range(count)]
    for i in sorted(range(len(runs)), key=lambda k: -runs[k]):
        min(lanes, key=lambda lane: sum(runs[k] for k in lane)).append(i)
    return [lane for lane in lanes if lane]


class Stage:
    """The benchexec calls of one stage of the suite (verification,
    validation, linting), which do not depend on each other.  Without
    --jobs they run one after the other as run_benchexec runs them.  With
    --jobs CORES the suite may have S = CORES // --cores runs at a time, on
    the first CORES of the cores this process may use (or of
    --allowed-cores).  The calls are put in at most S // 2 lanes (lanes_of)
    that run at the same time, each on its own cores and with a share of the
    S runs at a time by its number of runs (share_slots); the calls of a lane
    run one after the other, and BenchExec places each run on its lane's
    cores."""

    def __init__(self, args):
        self.args, self.calls = args, []

    def add(self, definition, workdir, tool_directory, out_dir, name, runs, wheel=None):
        self.calls.append(dict(definition=definition, workdir=workdir, tool_directory=tool_directory,
                               out_dir=out_dir, name=name, runs=runs, wheel=wheel))

    def run(self):
        args, calls = self.args, self.calls
        self.calls = []
        if getattr(args, "jobs", None) is None:
            for c in calls:
                run_benchexec(c["definition"], c["workdir"], c["tool_directory"], c["out_dir"], c["name"],
                              args, wheel=c["wheel"])
            return
        if not calls:
            return
        pool = ([int(x) for x in args.allowed_cores.split(",")] if args.allowed_cores
                else sorted(os.sched_getaffinity(0)))[:args.jobs]
        slots = max(1, len(pool) // args.cores)
        runs = [c["runs"] for c in calls]
        lanes = lanes_of(runs, max(1, min(len(calls), slots // 2)))
        share = share_slots([sum(runs[k] for k in lane) for lane in lanes], slots)
        threads, failed, offset = [], [], 0
        for lane, n in zip(lanes, share, strict=True):
            cores = ",".join(map(str, pool[offset:offset + n * args.cores]))
            offset += n * args.cores
            threads.append(threading.Thread(target=self.run_lane, args=([calls[k] for k in lane], n, cores, failed)))
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if failed:
            raise CouldNotRun("; ".join(failed))

    def run_lane(self, calls, parallel, cores, failed):
        """Run `calls` one after the other, `parallel` runs at a time on
        `cores`; append a message to `failed` for each that fails."""
        for c in calls:
            c["out_dir"].mkdir(parents=True, exist_ok=True)
            cmd = benchexec_command(c["definition"], c["tool_directory"], c["out_dir"], c["name"], self.args,
                                    parallel, cores)
            prefix = f"PYTHONPATH={shlex.quote(str(c['wheel']))} " if c["wheel"] is not None else ""
            print("+ (cd", c["workdir"], "&&", prefix + " ".join(shlex.quote(x) for x in cmd), ")", flush=True)
            with open(c["out_dir"] / f"{c['name']}.stdout.txt", "w") as log:
                proc = subprocess.Popen(cmd, cwd=c["workdir"], env=benchexec_environment(c["wheel"]),
                                        stdout=log, stderr=subprocess.STDOUT)
                if proc.wait() != 0:
                    failed.append(f"benchexec exited with {proc.returncode}; see {c['out_dir']}/{c['name']}.stdout.txt")


def read_results(out_dir):
    """{(run definition, task id): dict} of every result XML in out_dir; the
    dict's `benchmark` is the name the XML was written under (run_benchexec's
    `name`)."""
    results = {}
    for xml in sorted(glob.glob(str(out_dir / "*.results.*.xml*"))):
        if xml.endswith(".txt"):
            continue
        root = ET.parse(bz2.open(xml) if xml.endswith(".bz2") else xml).getroot()
        rundef = root.get("name").rsplit(".", 1)[0]
        memlimit = root.get("memlimit")
        logs = Path(re.sub(r"\.results\..*", ".logfiles", xml))
        files = Path(re.sub(r"\.results\..*", ".files", xml))
        for run in root.iter("run"):
            cols = {c.get("title"): c.get("value") for c in run.findall("column")}
            task = Path(run.get("name")).stem
            status = cols.get("status", "")
            results[(rundef, task)] = dict(
                status=status, verdict=verdict_of(status),
                cpu=float((cols.get("cputime") or "0s").rstrip("s")),
                wall=float((cols.get("walltime") or "0s").rstrip("s")),
                memory=int((cols.get("memory") or "0B").rstrip("B")),
                reason=cols.get("terminationreason"),
                memlimit=int(memlimit.rstrip("B")) if memlimit else None,
                benchmark=Path(xml).name.split(".", 1)[0],
                log=logs / f"{rundef}.{task}.yml.log",
                files=files / rundef / f"{task}.yml")
    return results


# ------------------------------------------------------------- planning

def phase_tools(phase):
    """The component names of `phase`, an element of a strategy's `phases`:
    a list of names or an object with `tools`."""
    return phase["tools"] if isinstance(phase, dict) else phase


def conf_components(conf):
    """The component names a CoOpeRace configuration uses, in the phases of
    any of its strategies."""
    return list(dict.fromkeys(name for strategy in conf["properties"].values()
                              for phase in strategy["phases"] for name in phase_tools(phase)))


def can_answer(conf, t):
    """Whether the CoOpeRace configuration `conf` can give the expected
    verdict of the task `t` from one of the task's owners: its strategy for
    the task's property has an entry for that verdict of an owner (by the
    owner's name in the conf, COMPONENTS). A task without owners counts as
    answerable."""
    if not t["owners"]:
        return True
    brackets, _ = strategy_answers(conf, t["property"])
    verdict = str(t["expected"]).lower()
    names = {COMPONENTS[o]["name"] for o in t["owners"] if o in COMPONENTS}
    return any((name, verdict) in bracket for bracket in brackets for name in names)


def read_conf(path):
    """The CoOpeRace configuration in the file `path`."""
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise CouldNotRun(f"cannot read the configuration {path}: {e}") from e


def chosen_components(option, confs):
    """The components (keys of COMPONENTS) that `--components` chooses: the
    comma-separated list `option`, "all" for every component, or, if
    `option` is None, the components that the production configurations
    `confs` name, which are the components of the archive."""
    if option == "all":
        return list(COMPONENTS)
    if option is not None:
        return [c for c in option.split(",") if c]
    named = {TOOL_DIRS.get(n, n) for conf in confs for n in conf_components(conf)}
    return [c for c in COMPONENTS if c in named]


def plan(args):
    """The run definitions: alone-<c>, only-<c> for every component c, one per
    production configuration, and one per configuration of the suite
    (`configurations` in manifest.json); with the tasks each one runs.  A task
    that names `configurations` of its own is run by those only.  A
    production configuration runs only the tasks it can_answer: a task whose
    owners it gives no entry for the task's expected verdict (Dartagnan's
    `true` in a conf that accepts only its `false`) is listed among the
    skipped, with the reason, since check 5 would fail on it by design."""
    manifest, tasks = load_tasks(args.tasks)
    regular = [t for t in tasks if not t.get("configurations")]
    cdir = Path(args.cooperace_dir).resolve()
    configs = args.config or [HERE / "conf" / "bracket.json"]
    wanted = chosen_components(args.components, [read_conf(Path(p).resolve()) for p in configs])
    present = [c for c in COMPONENTS if (cdir / "tools" / c).is_dir() and c in wanted]
    runs, skipped = {}, {}
    for c in present:
        own = [t for t in regular if c in t["owners"]] if not args.cross else regular
        if own:
            runs[f"alone-{c}"] = dict(kind="alone", component=c, tasks=own,
                                      options=reference_options(cdir, c))
            conf = HERE / "conf" / f"only-{c}.json"
            runs[f"only-{c}"] = dict(kind="only", component=c, tasks=own,
                                     conf=conf, config=read_conf(conf))
    for c in wanted:
        if c not in present:
            skipped[c] = f"tools/{c} is not installed"
    production = [(Path(p).stem, Path(p), "production", regular) for p in configs]
    suite = [(name, HERE / entry["conf"], "suite", [t for t in tasks if name in t.get("configurations", ())])
             for name, entry in manifest.get("configurations", {}).items()]
    for name, path, kind, its_tasks in production + suite:
        if not its_tasks:
            continue
        path = path.resolve()
        conf = read_conf(path)
        missing = [n for n in conf_components(conf)
                   if not (cdir / "tools" / TOOL_DIRS.get(n, n)).is_dir()]
        if missing:
            skipped[name] = "not run: " + ", ".join(sorted(set(missing))) + " not installed under tools/"
            continue
        if kind == "production":
            unanswerable = [t for t in its_tasks if not can_answer(conf, t)]
            its_tasks = [t for t in its_tasks if can_answer(conf, t)]
            if unanswerable:
                skipped[f"{name} (tasks)"] = (
                    "not run on " + ", ".join(t["name"] for t in unanswerable)
                    + ": the conf has no entry for the expected verdict of any owner")
            if not its_tasks:
                continue
        runs[name] = dict(kind=kind, conf=path, config=conf, tasks=its_tasks)
    return manifest, tasks, runs, skipped, cdir


def plan_from_meta(meta):
    """The tasks and run definitions that `run` recorded in meta.json, for
    `validate` and `check`, in the form `plan` returns them."""
    manifest, all_tasks = load_tasks(None)
    by_id = {t["id"]: t for t in all_tasks}
    cdir = Path(meta["cooperace_dir"])
    runs = {}
    for name, r in meta["runs"].items():
        unknown = [i for i in r["tasks"] if i not in by_id]
        if unknown:
            print(f"run.py: ignoring the results of {name} on {', '.join(unknown)}, "
                  "which manifest.json no longer lists", file=sys.stderr)
        run = dict(kind=r["kind"], tasks=[by_id[i] for i in r["tasks"] if i in by_id])
        if r["kind"] in ("alone", "only"):
            # Run definitions alone-<component>, only-<component> (plan).
            run["component"] = r.get("component", name.split("-", 1)[1])
        if r["kind"] in ("only", "production", "suite"):
            default = (cdir / "conf" / f"{name}.json" if r["kind"] == "production"
                       else HERE / "conf" / f"{name}.json")
            run["conf"] = Path(r.get("conf", default))
            run["config"] = r["config"] if "config" in r else read_conf(run["conf"])
        runs[name] = run
    ids = {t["id"] for r in runs.values() for t in r["tasks"]}
    tasks = [t for t in all_tasks if t["id"] in ids]
    return tasks, runs, meta.get("skipped", {}), cdir


def git_describe(cdir):
    """`git describe --always --dirty` of the checkout `cdir`, or None."""
    git = subprocess.run(["git", "-C", str(cdir), "describe", "--always", "--dirty"],
                         capture_output=True, text=True)
    return git.stdout.strip() if git.returncode == 0 else None


def machine_description(cdir):
    cpu = ""
    for line in open("/proc/cpuinfo"):
        if line.startswith("model name"):
            cpu = line.split(":", 1)[1].strip()
            break
    mem = int(open("/proc/meminfo").readline().split()[1])
    git = subprocess.run(["git", "-C", str(cdir), "rev-parse", "--short", "HEAD"],
                         capture_output=True, text=True)
    tools = cdir / "tools.txt"
    return dict(hostname=platform.node(), kernel=platform.release(), cpu=cpu,
                cpus=os.cpu_count(), mem_kb=mem, python=platform.python_version(),
                benchexec=subprocess.run(["benchexec", "--version"], capture_output=True,
                                         text=True).stdout.strip(),
                benchexec_bundled=bundled_benchexec(cdir).name,
                cooperace_commit=git.stdout.strip() if git.returncode == 0 else None,
                cooperace_describe=git_describe(cdir),
                tools=tools.read_text().splitlines() if tools.exists() else [])


# ------------------------------------------------------------ verifiers

def verify(args, runs, cdir, out):
    """Run every verification run definition: the components alone (one
    BenchExec benchmark each, since each has its own tool-info module and
    working directory) and CoOpeRace's configurations (one benchmark, the
    configuration given as the option --conf).  A component alone runs under
    the BenchExec of `cdir`'s lib/ wheel, the one whose tool-info modules
    CoOpeRace uses; the other benchmarks use the installed BenchExec."""
    limits = dict(timelimit=f"{args.timelimit} s", hardtimelimit=f"{int(args.timelimit * 1.25)} s",
                  walltimelimit=f"{args.walltimelimit} s",
                  memlimit=args.memlimit, cores=str(args.cores))
    vdir = out / "verify"
    shutil.rmtree(vdir, ignore_errors=True)
    (out / "defs").mkdir(parents=True, exist_ok=True)
    stage = Stage(args)
    for c, comp in COMPONENTS.items():
        name = f"alone-{c}"
        if name not in runs:
            continue
        tool_dir = cdir / "tools" / c
        definition = out / "defs" / f"{name}.xml"
        # A component alone may name its witness otherwise (Deagle 4.1.0: error-witness.yml)
        write_definition(definition, comp["module"], {name: option_pairs(runs[name]["options"])},
                         limits, {name: runs[name]["tasks"]}, result_files="**/*witness.*")
        stage.add(definition, tool_dir, tool_dir, vdir, name, len(runs[name]["tasks"]),
                  wheel=bundled_benchexec(cdir))
    coop = {n: r for n, r in runs.items() if r["kind"] != "alone"}
    if coop:
        definition = out / "defs" / "cooperace.xml"
        write_definition(definition, "benchexec.tools.cooperace",
                         {n: [("--conf", str(r["conf"]))] + option_pairs(args.cooperace_option)
                          for n, r in coop.items()},
                         limits, {n: r["tasks"] for n, r in coop.items()})
        # ./cooperace looks for tools/ in its working directory.
        stage.add(definition, cdir, cdir, vdir, "cooperace", sum(len(r["tasks"]) for r in coop.values()))
    stage.run()


def collect_witnesses(results, runs, fmt, out, tasks):
    """Copy the witness file of the format (fmt["file"]) of every run with a
    `false` verdict, and of every run with a `true` verdict on a property for
    which the witness table has a cell for `true` (unreach-call,
    no-overflow; YAML only), from the verification run's result files to
    out/witnesses/<run definition>/<task>/, and record its kind as the run's
    `witness_kind` ("violation" or "correctness").  For CoOpeRace the file is
    the one at the top of the result files, where CoOpeRace delivers it; a
    component run alone may write it into a directory of its own
    (Dartagnan's output/) and under a name that ends in the format's
    (Deagle 4.1.0's error-witness.yml), so for such a run it is the first such file
    anywhere in the result files."""
    by_id = {t["id"]: t for t in tasks}
    for (rundef, task), r in results.items():
        r["witness"] = None
        t = by_id.get(task)
        if r["verdict"] is False:
            kind = "violation"
        elif (r["verdict"] is True and t is not None and fmt["file"] == "witness.yml"
              and accepted_versions(t["property"], "true") is not None):
            kind = "correctness"
        else:
            continue
        top = r["files"] / fmt["file"]
        if top.is_file():
            src = top
        elif runs.get(rundef, {}).get("kind") == "alone":
            src = next(iter(sorted(r["files"].rglob("*" + fmt["file"]))), None)
        else:
            src = None
        if src:
            # BenchExec's ${taskdef_name} is the task file's name, with .yml
            dst = out / "witnesses" / rundef / f"{task}.yml" / fmt["file"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, dst)
            r["witness"], r["witness_kind"] = dst, kind


# ----------------------------------------------------------- validators

def validation_of(r, kind):
    """The outcome of a validator's or linter's BenchExec run `r` on a witness
    of `kind` ("violation" or "correctness"), as stored in a verification
    run's results: a validator confirms a violation witness by answering
    false and a correctness witness by answering true."""
    confirming = False if kind == "violation" else True
    return dict(status=r["status"], cpu=r["cpu"], kind=kind,
                verdict="confirmed" if r["verdict"] is confirming else
                        "rejected" if r["verdict"] is (not confirming) else "unknown")


def validator_spec(fmt, name, kind, witness_format):
    """The validator `name` of the witness format `fmt`, which must check
    witnesses of `kind`; raises CouldNotRun if the format has no such
    validator or it checks the other kind."""
    spec = fmt["validators"].get(name)
    if spec is None:
        raise CouldNotRun(f"manifest.json names the validator {name}, which the witness format "
                          f"{witness_format} does not have")
    if spec["kind"] != kind:
        raise CouldNotRun(f"manifest.json names the validator {name}, which checks {spec['kind']} "
                          f"witnesses, for a task whose verdict needs a {kind} witness")
    return spec


def validate(args, results, tasks, out):
    """Run the validator named in the manifest on the witness of every run
    whose verdict is the task's expected one, one BenchExec benchmark per
    validator, reading the witness from the collected witnesses: a violation
    validator on a `false`, a correctness validator on a `true`; then run the
    format's linters on every collected witness (lint)."""
    by_id = {t["id"]: t for t in tasks}
    vdir = out / "validate"
    shutil.rmtree(vdir, ignore_errors=True)
    (out / "defs").mkdir(parents=True, exist_ok=True)
    todo = {}
    for (rundef, task), r in results.items():
        t = by_id.get(task)
        if t and r.get("witness") and r["verdict"] == t["expected"] and t["validator"]:
            validator_spec(args.fmt, t["validator"], r["witness_kind"], args.witness_format)
            todo.setdefault(t["validator"], {}).setdefault(rundef, []).append(t)
    limits = dict(VALIDATION_LIMITS, memlimit=args.memlimit)
    validators = Path(args.validators).resolve()
    stage = Stage(args)
    for v, per_rundef in todo.items():
        spec = args.fmt["validators"][v]
        tool_dir = validators / spec["dir"]
        if not tool_dir.is_dir():
            raise CouldNotRun(f"validator {v} not found in {validators}; run scripts/download-validators.py")
        definition = out / "defs" / f"validate-{v}.xml"
        witness = out / "witnesses" / "${rundefinition_name}" / "${taskdef_name}" / args.fmt["file"]
        # The witness is also a required file, as in the competition's definitions,
        # so that it is visible in the container wherever it lies.
        write_definition(
            definition, spec["module"],
            {rd: [(spec["witness_option"], str(witness))] for rd in per_rundef},
            limits, per_rundef, bench_options=option_pairs(spec["options"]),
            required_files={rd: [witness] for rd in per_rundef})
        stage.add(definition, tool_dir, tool_dir, vdir, f"validate-{v}", sum(len(ts) for ts in per_rundef.values()))
    stage.run()
    read_validation(results, tasks, args.fmt, out)
    lint(args, results, by_id, out)


def read_validation(results, tasks, fmt, out):
    """Record, as `validator` and `validation` of each run in `results`, the
    run of the task's validator on its witness in out/validate/."""
    if not (out / "validate").is_dir():
        return
    by_id = {t["id"]: t for t in tasks}
    for (rundef, task), r in read_results(out / "validate").items():
        own = results.get((rundef, task))
        t = by_id.get(task)
        if own is None or t is None or not t["validator"] or not own.get("witness"):
            continue
        # Each validator writes its own result XML, so `r` is the run of the
        # task's validator only if the XML's run definition belongs to it.
        if r["benchmark"] == f"validate-{t['validator']}":
            own["validator"] = t["validator"]
            own["validation"] = validation_of(r, fmt["validators"][t["validator"]]["kind"])


def lint(args, results, by_id, out):
    """Run the linter of the witness format for each kind of witness on the
    collected witnesses of that kind of every run whose task is in `by_id`,
    one BenchExec benchmark per kind in out/lint/, and record its status as
    the run's `lint`; nothing if the format has no linter."""
    ldir = out / "lint"
    shutil.rmtree(ldir, ignore_errors=True)
    stage = Stage(args)
    for kind, spec in args.fmt.get("linters", {}).items():
        tasks_of = {}
        for (rundef, task), r in sorted(results.items()):
            if r.get("witness") and r.get("witness_kind") == kind and task in by_id:
                tasks_of.setdefault(rundef, []).append(by_id[task])
        if not tasks_of:
            continue
        tool_dir = Path(args.validators).resolve() / spec["dir"]
        if not tool_dir.is_dir():
            raise CouldNotRun(f"linter {spec['name']} not found in {tool_dir.parent}; "
                              "run scripts/download-validators.py")
        definition = out / "defs" / f"lint-{spec['name']}.xml"
        witness = out / "witnesses" / "${rundefinition_name}" / "${taskdef_name}" / args.fmt["file"]
        write_definition(
            definition, spec["module"], {rd: [(spec["witness_option"], str(witness))] for rd in tasks_of},
            dict(VALIDATION_LIMITS, memlimit=args.memlimit), tasks_of,
            bench_options=option_pairs(spec["options"]), required_files={rd: [witness] for rd in tasks_of})
        stage.add(definition, tool_dir, tool_dir, ldir, f"lint-{spec['name']}",
                  sum(len(ts) for ts in tasks_of.values()))
    stage.run()
    read_lint(results, out)


def read_lint(results, out):
    """Record, as `lint` of each run in `results`, the status of the linter's
    run on its witness in out/lint/ (`done` when the linter accepts it)."""
    if (out / "lint").is_dir():
        for key, r in read_results(out / "lint").items():
            if key in results:
                results[key]["lint"] = r["status"]


def component_of_producer(producer):
    p = producer.lower()
    for name, c in (("dartagnan", "dartagnan"), ("goblint", "goblint"), ("gemcutter", "ugemcutter"),
                    ("automizer", "uautomizer"), ("ultimate", "uautomizer"),
                    ("sanitizers", "sv-sanitizers"), ("deagle", "deagle"), ("iekke", "iekke")):
        if name in p:
            return c
    return None


# ---------------------------------------------------- CoOpeRace's output

VERDICT_LINE = re.compile(r"CoOpeRace verdict: (true|false(?:\([a-z-]+\))?|unknown|ERROR \(contradiction: .+\))")
# The line strategy.run_strategy of src/cooperace/ prints for each verdict of a
# component with an entry: its name in the configuration, the verdict, the
# bracket counting from 1 and, where a witness can count, the witness file or
# "no witness that passes the check".
ANSWER_LINE = re.compile(r"CoOpeRace answer: (.+) (true|false), bracket (\d+)"
                         r"(?:, (witness .+|no witness that passes the check))?")
# The line it prints when a phase's wall-time limit stops components.
WALL_TIME_LINE = re.compile(r"CoOpeRace: the wall-time limit of phase \d+, .+ s, has passed: stopping (.+)")
RESULT_FROM_LINE = re.compile(r"CoOpeRace result from: (.+)")
BLOCK_START = re.compile(r"---(?!end of )(.+) logs---")
BLOCK_END = re.compile(r"---end of (.+) logs---")
STATUS_LINE = re.compile(r"Tool name: (.+?) Status: (.*) Exit code: (.*)")
RESULT_LINE = re.compile(r"Tool name: (.+?) Result: (\w+)")
MEASURED_LINE = re.compile(r"Tool name: (.+?) Measured: cputime=(\S+) walltime=(\S+) .*")
WALL_TIME_PHASE = re.compile(r"CoOpeRace: the wall-time limit of phase (\d+), (\S+) s, has passed: stopping .+")
# How long after a phase's wall-time limit a component of that phase may still
# end: CoOpeRace looks at the clock about once a second and stopping a
# component's RunExecutor run takes time.
WALL_TIME_SLACK = 5


def cooperace_output(r):
    """The lines that CoOpeRace printed in the run `r`, without the header
    BenchExec writes above them in the log (the command line, blank lines and
    a line of dashes), and without trailing blank lines; None if the log
    cannot be read."""
    try:
        lines = Path(r["log"]).read_text(errors="replace").splitlines()
    except OSError:
        return None
    for i, line in enumerate(lines[:10]):
        if re.fullmatch(r"-{40,}", line):
            lines = lines[i + 1:]
            break
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def read_verdict_lines(results, runs):
    """Gives each run of CoOpeRace in `results` whose BenchExec status is
    ERROR, but whose output ends in `CoOpeRace verdict: false(<property>)`,
    that result as its status, as BenchExec's tool-info module for CoOpeRace
    does with sosy-lab/benchexec#1337: the module of BenchExec 3.35 knows
    only `true`, `false` and `unknown`, and gives ERROR for the `false` of
    any property but no-data-race."""
    for (rundef, _task), r in results.items():
        if runs.get(rundef, {}).get("kind") in (None, "alone") or r["status"] != "ERROR":
            continue
        lines = cooperace_output(r)
        final = VERDICT_LINE.fullmatch(lines[-1]) if lines else None
        if final and final.group(1).startswith("false("):
            r["status"], r["verdict"] = final.group(1), False


def component_blocks(lines):
    """The component runs in CoOpeRace's output `lines`, as print_component_run
    of src/cooperace/components.py prints them: `---X logs---`, the component's output,
    `---end of X logs---`, `Tool name: X Status: S Exit code: E` and, unless
    CoOpeRace stopped the component, `Tool name: X Result: V`.  Returns the
    list of blocks in order, each a dict of name, output (list of lines),
    status, exit_code and result (None where the line is missing), and the
    list of the places where the output does not have this form."""
    blocks, problems = [], []
    i = 0
    while i < len(lines):
        start = BLOCK_START.fullmatch(lines[i])
        if not start:
            if BLOCK_END.fullmatch(lines[i]):
                problems.append(f"output line {i + 1}: {lines[i]!r} ends no block")
            i += 1
            continue
        name = start.group(1)
        j = i + 1
        while j < len(lines) and not BLOCK_START.fullmatch(lines[j]) and not BLOCK_END.fullmatch(lines[j]):
            j += 1
        if j == len(lines) or lines[j] != f"---end of {name} logs---":
            problems.append(f"output line {i + 1}: ---{name} logs--- has no ---end of {name} logs---")
            i = j
            continue
        block = dict(name=name, output=lines[i + 1:j], status=None, exit_code=None, result=None)
        k = j + 1
        status = STATUS_LINE.fullmatch(lines[k]) if k < len(lines) else None
        if status and status.group(1) == name:
            block.update(status=status.group(2), exit_code=status.group(3))
            k += 1
            result = RESULT_LINE.fullmatch(lines[k]) if k < len(lines) else None
            if result and result.group(1) == name:
                block["result"] = result.group(2)
                k += 1
        else:
            problems.append(f"output line {k + 1}: no `Tool name: {name} Status: ...` after its block")
        blocks.append(block)
        i = k
    return blocks, problems


def answering_name(lines):
    """The name, as CoOpeRace prints it, of the component whose verdict
    CoOpeRace returned: the `CoOpeRace result from: X` line of its output
    `lines`, or, in an output without it, the first `Tool name: X Result:
    true|false` line; None if there is neither."""
    for line in lines:
        m = RESULT_FROM_LINE.fullmatch(line)
        if m:
            return m.group(1)
    for line in lines:
        m = RESULT_LINE.fullmatch(line)
        if m and m.group(2) in ("true", "false"):
            return m.group(1)
    return None


def answered_by(r):
    """The component whose verdict CoOpeRace returned in the run `r`, as a key
    of COMPONENTS (or the name CoOpeRace printed, for a component not in
    COMPONENTS), from answering_name; None if there is none."""
    name = answering_name(cooperace_output(r) or [])
    for c, comp in COMPONENTS.items():
        # A block names the component as its tool-info module does (SV-sanitizers)
        if name is not None and comp["name"].lower() == name.lower():
            return c
    return name


def is_graphml(path):
    try:
        return ET.parse(path).getroot().tag == "{http://graphml.graphdrawing.org/xmlns}graphml"
    except (ET.ParseError, OSError):
        return False


def is_yaml_witness(path):
    try:
        import yaml  # a BenchExec dependency
        return isinstance(yaml.safe_load(Path(path).read_text()), list)
    except Exception:
        return False


# The names CoOpeRace delivers a witness under (witness_files_to_file_root of
# src/cooperace/components.py), with a test that the file has that name's format.
DELIVERED_WITNESSES = {"witness.graphml": is_graphml, "witness.yml": is_yaml_witness}

# CoOpeRace's witness table (conf/README.md, "The witness table"): the YAML
# format versions SV-COMP accepts for a witness of each property and verdict.
WITNESS_TABLE = REPO / "conf" / "witnesses.json"


def accepted_versions(property_name, verdict, table=WITNESS_TABLE):
    """The format versions of a witness of `verdict` ("true" or "false") on
    `property_name` that the witness table in the file `table` accepts, as
    (lowest, highest), each (major, minor): from the verdict's
    minimumVersion to the table's highestVersion. None where the table gives
    null, that is, where no witness counts."""
    data = json.loads(Path(table).read_text())
    cell = data["properties"][property_name][verdict]
    if cell is None:
        return None
    def version(text):
        major, minor = text.split(".")
        return int(major), int(minor)
    return version(cell["minimumVersion"]), version(data["highestVersion"])


def violation_version(path):
    """The metadata.format_version, as (major, minor), of the one entry of
    entry_type violation_sequence in the YAML witness `path`; None if the file
    has no such entry, more than one, or a format_version that is not
    "major.minor" (a string, or the number YAML reads an unquoted 2.2 as)."""
    try:
        import yaml  # a BenchExec dependency
        entries = yaml.safe_load(Path(path).read_text())
        (entry,) = [e for e in entries if isinstance(e, dict) and e.get("entry_type") == "violation_sequence"]
        value = entry["metadata"]["format_version"]
        if isinstance(value, bool) or not isinstance(value, (str, float)):
            return None
        match = re.fullmatch(r"(\d+)\.(\d+)", str(value).strip())
        return (int(match.group(1)), int(match.group(2))) if match else None
    except Exception:
        return None


def correctness_version(path):
    """The one metadata.format_version, as (major, minor), of the entries of
    entry_type invariant_set and ghost_instrumentation of the YAML witness
    `path`, which a correctness witness consists of; None if it has none,
    one of the two types twice, entries of different versions, or a version
    that is not "major.minor" (a string, or the number YAML reads an
    unquoted 2.1 as)."""
    try:
        import yaml  # a BenchExec dependency
        entries = yaml.safe_load(Path(path).read_text())
        found = [e for e in entries if isinstance(e, dict)
                 and e.get("entry_type") in ("invariant_set", "ghost_instrumentation")]
        types = [e["entry_type"] for e in found]
        values = [e["metadata"]["format_version"] for e in found]
        if not found or len(set(types)) != len(types) or any(
                isinstance(v, bool) or not isinstance(v, (str, float)) for v in values):
            return None
        versions = {str(v).strip() for v in values}
        match = re.fullmatch(r"(\d+)\.(\d+)", versions.pop()) if len(versions) == 1 else None
        return (int(match.group(1)), int(match.group(2))) if match else None
    except Exception:
        return None


def version_problem(name, path, table=WITNESS_TABLE, property_name=DEFAULT_PROPERTY):
    """What is wrong with the version of `path`, the file `name` that a
    `false` of CoOpeRace on `property_name` delivered as its YAML witness:
    None if its violation_sequence entry has a format_version that the
    witness table `table` accepts for a false on that property
    (accepted_versions)."""
    lowest, highest = accepted_versions(property_name, "false", table)
    version = violation_version(path)
    if version is not None and lowest <= version <= highest:
        return None
    found = "no single violation_sequence entry with a format_version" if version is None else \
        f"format_version {version[0]}.{version[1]}"
    return (f"{name} has {found}, but {Path(table).name} accepts {lowest[0]}.{lowest[1]} to "
            f"{highest[0]}.{highest[1]} for a {property_name} false")


def witness_needed(property_name, verdict, table=WITNESS_TABLE):
    """Whether the witness table `table` requires a witness for `verdict`
    ("true" or "false") on `property_name`: without one, CoOpeRace prints
    unknown for that verdict."""
    cell = json.loads(Path(table).read_text())["properties"][property_name][verdict]
    return bool(cell and cell.get("required"))


def strategy_limits(config, property_name=DEFAULT_PROPERTY):
    """The `memoryLimits` and `cpuTimeLimits` of the strategy for
    `property_name` of the configuration `config`, which conf/README.md
    places in the property's strategy, not at the top of the conf."""
    strategy = config.get("properties", {}).get(property_name, {})
    return {key: strategy[key] for key in ("memoryLimits", "cpuTimeLimits") if key in strategy}


def limit_problems(run, r, lines, property_name=DEFAULT_PROPERTY):
    """What is wrong with the lines in which CoOpeRace announces the limits of
    `memoryLimits` and `cpuTimeLimits` of the run's strategy for
    `property_name` (check 7): each component with a limit that started must
    have its line, every such line must give the configured limit, a
    percentage taken of the memory limit BenchExec records for the run,
    within 1 %."""
    config = strategy_limits(run.get("config") or {}, property_name)
    if lines is None or not (config.get("memoryLimits") or config.get("cpuTimeLimits")):
        return []
    blocks, _ = component_blocks(lines)
    started = {b["name"] for b in blocks if b["exit_code"] != "none, not started"}
    problems = []
    # The lines announce_limits of src/cooperace/components.py prints.
    for key, label, unit in (("memoryLimits", "Memory limit", "bytes"),
                             ("cpuTimeLimits", "CPU-time limit", "s")):
        for name, value in config.get(key, {}).items():
            if isinstance(value, str) and value.endswith("%"):
                if not r.get("memlimit"):
                    problems.append(f"{key} gives {name} {value}, but BenchExec records no memory limit")
                    continue
                expected = r["memlimit"] * float(value[:-1]) / 100
                wanted = f"{value} of the run's {r['memlimit']} bytes"
            else:
                expected, wanted = float(value), f"{value} {unit}"
            line_of = re.compile(rf"{label} of {re.escape(name)}: (\d+) {unit}\b")
            printed = [int(m.group(1)) for line in lines if (m := line_of.match(line))]
            if name in started and not printed:
                problems.append(f"{name} started without a line `{label} of {name}: N {unit}` "
                                f"({key}: {wanted})")
            for n in printed:
                if abs(n - expected) > 0.01 * expected:
                    problems.append(f"{name}'s limit is printed as {n} {unit}, but {key} gives {wanted}")
    return problems


def wall_time_problems(run, lines, property_name=DEFAULT_PROPERTY):
    """What departs from the `wallTimeLimit` of the phases of the run's
    strategy for `property_name` (check 7): a line `CoOpeRace: the
    wall-time limit of phase N, L s, has passed: ...` must give the limit
    of phase N, and each component that is only in a phase with a limit (in
    neither the phase before nor the one after) must have ended within the
    limit and WALL_TIME_SLACK, by the walltime of its `Tool name: X
    Measured:` line."""
    strategy = (run.get("config") or {}).get("properties", {}).get(property_name, {})
    phases = strategy.get("phases", [])
    limits = {i: p["wallTimeLimit"] for i, p in enumerate(phases)
              if isinstance(p, dict) and "wallTimeLimit" in p}
    if lines is None or not limits:
        return []
    problems = []
    for line in lines:
        m = WALL_TIME_PHASE.fullmatch(line)
        if m:
            index, printed = int(m.group(1)) - 1, float(m.group(2))
            if limits.get(index) != printed:
                problems.append(f"the wall-time limit of phase {index + 1} is printed as {m.group(2)} s, "
                                f"but the strategy gives {limits.get(index, 'none')}")
    wall = {}
    for line in lines:
        m = MEASURED_LINE.fullmatch(line)
        if m and m.group(3).endswith("s"):
            wall[m.group(1).lower()] = float(m.group(3)[:-1])
    for index, limit in limits.items():
        neighbours = {n for i in (index - 1, index + 1) if 0 <= i < len(phases) for n in phase_tools(phases[i])}
        for name in phase_tools(phases[index]):
            if name in neighbours or name.lower() not in wall:
                continue
            if wall[name.lower()] > limit + WALL_TIME_SLACK:
                problems.append(f"{name} ran {wall[name.lower()]:.1f} s of wall time, past the {limit} s "
                                f"of phase {index + 1}")
    return problems


def hand_over_problems(run, r, t, lines):
    """What departs, in the run `r` of task `t` with the configuration of the
    run definition `run`, from a hand-over to the phase in which the
    answering component starts (check 8; the last phase where it starts
    there, as in a strategy of two phases; phase 2 of svcomp27's
    valid-memsafety with its veto window, where Deagle and GemCutter start
    in phase 2 and Deagle runs on into phase 3): no component of an earlier
    phase gives an answer with an entry in `answers`; a component of the
    earlier phases that is not in a later one ends without a verdict, and at
    least one of them reaches a limit: its status is TIMEOUT, with a
    CPU-time limit in `cpuTimeLimits` that its `Measured:` line shows used,
    or the wall-time limit of an earlier phase stops it; the verdict comes
    from a component that starts in that phase or later (`CoOpeRace result
    from: X`) and is the expected one."""
    if lines is None:
        return [f"cannot read the log {r['log']}"]
    strategy = (run.get("config") or {}).get("properties", {}).get(t["property"], {})
    phases = [phase_tools(p) for p in strategy.get("phases", [])]
    if len(phases) < 2:
        return [f"the strategy for {t['property']} has {len(phases)} phase(s), no hand-over"]
    answered = answering_name(lines)
    starts = [index for index, phase in enumerate(phases)
              if (answered or "").lower() in {n.lower() for n in phase}]
    # The phase the hand-over goes to: where the answering component starts, else the last
    handed = starts[0] if starts and starts[0] > 0 else len(phases) - 1
    before = "phase 1" if handed == 1 else f"phases 1 to {handed}"
    earlier = list(dict.fromkeys(n for phase in phases[:handed] for n in phase))
    later = {n for phase in phases[handed:] for n in phase}
    early_only = {n.lower(): n for n in earlier if n not in later}
    last_only = {n.lower() for n in later if n not in earlier}
    limits = {n.lower(): float(v) for n, v in strategy.get("cpuTimeLimits", {}).items()}
    blocks = {b["name"].lower(): b for b in component_blocks(lines)[0]}
    cpu = {m.group(1).lower(): float(m.group(2).rstrip("s")) for line in lines
           if (m := MEASURED_LINE.fullmatch(line))}
    stopped = {name.lower() for line in lines if (m := WALL_TIME_LINE.fullmatch(line))
               and (k := re.match(r"CoOpeRace: the wall-time limit of phase (\d+),", line))
               and int(k.group(1)) <= handed
               for name in m.group(1).split(", ")}
    problems = []
    for line in lines:
        m = ANSWER_LINE.fullmatch(line)
        if m and m.group(1) in earlier:
            problems.append(f"{before} answered: {m.group(1)} {m.group(2)}")
    limited = []
    for key, name in early_only.items():
        b = blocks.get(key)
        if b is None:
            continue
        if b["result"] in ("true", "false"):
            problems.append(f"{name}, in {before} only, ended with {b['result']}")
        if key in stopped:
            limited.append(f"{name} stopped at a wall-time limit of {before}")
        elif b["status"] == "TIMEOUT" and key in limits and cpu.get(key, 0) >= 0.9 * limits[key]:
            limited.append(f"{name} TIMEOUT at {cpu[key]:.1f} s of its {limits[key]:g} s CPU-time limit")
    if not limited:
        problems.append(f"no component of {before} only reached its CPU-time limit or "
                        f"{'the phase' if handed == 1 else 'a phase'}'s wall-time limit: "
                        + ", ".join(f"{name} {blocks[k]['status'] if k in blocks else 'not started'}"
                                    for k, name in early_only.items()))
    if (answered or "").lower() not in last_only:
        problems.append(f"the verdict is not from a component of phase {handed + 1} only (answered by {answered})")
    if r["verdict"] != t["expected"]:
        problems.append(f"{r['status']}, expected {str(t['expected']).lower()}")
    return problems


def strategy_answers(config, property_name=DEFAULT_PROPERTY):
    """The strategy for `property_name` of the configuration `config`, as
    conf/README.md describes it: (the brackets of `answers`, each a set of
    (name, verdict) pairs, highest first; the names of `witnesses`)."""
    strategy = config.get("properties", {}).get(property_name, {})
    brackets = []
    for bracket in strategy.get("answers", []):
        pairs = set()
        for entry in bracket:
            name, colon, verdict = entry.rpartition(":")
            pairs |= {(name, verdict)} if colon else {(entry, "true"), (entry, "false")}
        brackets.append(pairs)
    return brackets, list(strategy.get("witnesses", []))


def decided(brackets, witnesses, answers, property_name=DEFAULT_PROPERTY, table=WITNESS_TABLE):
    """What CoOpeRace prints for `property_name` by the rules of
    conf/README.md, given `answers`, each component's (verdict, has a
    witness) from its `CoOpeRace answer:` line: (verdict, the component that
    supplies the witness or None, the index of the deciding bracket or None).
    The verdict is "true", "false", "unknown" or "ERROR". Where a witness can
    count for the verdict (the witness table `table` has a cell for it), it
    is taken from the first component of `witnesses` with an entry for the
    verdict, else of the deciding bracket by name, that answered the verdict
    with one; a verdict the table requires a witness for is unknown without
    one. A verdict without a supplier is taken from any agreeing component
    of the deciding bracket."""
    for index, bracket in enumerate(brackets):
        verdicts = {verdict for name, (verdict, _) in answers.items() if (name, verdict) in bracket}
        if len(verdicts) == 2:
            return "ERROR", None, index
        if verdicts:
            (verdict,) = verdicts
            break
    else:
        return "unknown", None, None
    if accepted_versions(property_name, verdict, table) is None:
        return verdict, None, index
    order = [name for name in witnesses if any((name, verdict) in b for b in brackets)]
    order += sorted(name for name, v in bracket if v == verdict and name not in order)
    supplier = next((name for name in order if answers.get(name) == (verdict, True)), None)
    if supplier is None and witness_needed(property_name, verdict, table):
        return "unknown", None, index
    return verdict, supplier, index


def stop_problems(run, lines, property_name=DEFAULT_PROPERTY):
    """What in CoOpeRace's output `lines` departs from the rules by which it
    decides the verdict and stops components (check 9), for its strategy
    for `property_name`: no component's block appears twice; the verdict
    line is the one `decided` gives from the `CoOpeRace answer:` lines, and a
    true or false comes from the witness supplier `decided` names, where it
    names one, else from any agreeing component of the deciding bracket; and no
    component that could still have changed the verdict was stopped, unless
    a phase's wall-time limit stopped it: none with an entry in a bracket
    above the deciding one, and, for a true or false, none with an entry for
    the other verdict in the deciding bracket. Components are compared by
    name without regard to case, since a block names a component as its
    tool-info module does (SV-sanitizers for sv-sanitizers)."""
    if lines is None:
        return []
    blocks, _ = component_blocks(lines)
    names = [b["name"].lower() for b in blocks]
    phases = [phase_tools(p) for p in (run.get("config") or {}).get("properties", {})
              .get(property_name, {}).get("phases", [])]
    # A component listed in consecutive phases keeps running across the
    # boundary and must not be started again in the later phase.
    shared = {n.lower(): (i + 1, n) for i in range(len(phases) - 1) for n in phases[i] if n in phases[i + 1]}
    problems = [f"{shared[n][1]}, in phases {shared[n][0]} and {shared[n][0] + 1}, was started {names.count(n)} times"
                if n in shared else f"{n} has {names.count(n)} blocks"
                for n in sorted(set(names)) if names.count(n) > 1]
    final = VERDICT_LINE.fullmatch(lines[-1]) if lines else None
    if final is None:
        return problems  # BenchExec ended the run; check 6 reports a missing verdict line
    brackets, witnesses = strategy_answers(run.get("config") or {}, property_name)
    answers = {}
    for line in lines:
        m = ANSWER_LINE.fullmatch(line)
        if m:
            answers[m.group(1)] = (m.group(2), bool(m.group(4)) and m.group(4).startswith("witness "))
    verdict, source, index = decided(brackets, witnesses, answers, property_name)
    printed = final.group(1)
    if re.split(r"[ (]", printed)[0] != verdict:
        problems.append(f"the verdict is {printed}, but the answers {answers or 'none'} decide {verdict}")
    elif verdict in ("true", "false"):
        answered = (answering_name(lines) or "").lower()
        candidates = ([source] if source else
                      [name for name, (v, _) in answers.items() if v == verdict and (name, verdict) in brackets[index]])
        if answered not in {name.lower() for name in candidates}:
            problems.append(f"the {verdict} is from {answered or 'no component'}, but the answers give it from "
                            + " or ".join(candidates))
    if index is None:
        return problems
    timed_out = {name.lower() for line in lines if (m := WALL_TIME_LINE.fullmatch(line))
                 for name in m.group(1).split(", ")}
    stopped = {b["name"].lower() for b in blocks if b["status"] == "stopped by CoOpeRace"} - timed_out
    for name in sorted({name for bracket in brackets for name, _ in bracket}):
        if name.lower() not in stopped:
            continue
        if any(name in {n for n, _ in bracket} for bracket in brackets[:index]):
            problems.append(f"{name} was stopped, but it has an entry above bracket {index + 1}, which decided")
        elif verdict in ("true", "false") and (name, "false" if verdict == "true" else "true") in brackets[index]:
            problems.append(f"{name} was stopped, but it could have contradicted the {verdict} of bracket {index + 1}")
    return problems


def protocol_problems(r, lines, fmt, property_name=DEFAULT_PROPERTY):
    """What in the run `r` of CoOpeRace on a task of `property_name`, whose
    output is `lines`, departs from the protocol that benchexec.tools.cooperace
    and this suite rely on (check 6); empty if nothing does.  For a `false`,
    the result files may hold one file per format of DELIVERED_WITNESSES,
    each in the format its name says, and must hold the file of the witness
    format `fmt` where the witness table requires a witness for a false on
    the property (witness_needed); where that format is YAML, each YAML file
    must have a version that the witness table accepts for a false on the
    property (version_problem)."""
    if lines is None:
        return [f"cannot read the log {r['log']}"]
    problems = []
    if r["reason"]:
        # BenchExec ended the run: there is no final line to check.
        pass
    elif not lines or not VERDICT_LINE.fullmatch(lines[-1]):
        problems.append(f"the last line is {lines[-1] if lines else ''!r}, "
                        "not `CoOpeRace verdict: true|false|unknown|ERROR (contradiction: ...)`")
    else:
        verdict = re.split(r"[ (]", VERDICT_LINE.fullmatch(lines[-1]).group(1))[0]
        from_lines = [line for line in lines if RESULT_FROM_LINE.fullmatch(line)]
        if verdict not in ("true", "false") and from_lines:
            problems.append(f"{from_lines[0]!r} with verdict {verdict}")
        elif verdict in ("true", "false") and (len(from_lines) != 1 or lines[-2] != from_lines[0]):
            problems.append("not exactly one `CoOpeRace result from: X`, right before the verdict line")
    blocks, structure = component_blocks(lines)
    problems += structure
    if any(line.startswith("CoOpeRace: error:") for line in lines):
        problems.append("`CoOpeRace: error:` in the output")
    if r["verdict"] is False:
        files = sorted(p for p in Path(r["files"]).rglob("*") if p.is_file()) if Path(r["files"]).is_dir() else []
        names = [p.relative_to(r["files"]).as_posix() for p in files]
        of_format = {}
        for path, name in zip(files, names, strict=True):
            if name in DELIVERED_WITNESSES and not DELIVERED_WITNESSES[name](path):
                problems.append(f"{name} does not have the format its name says")
                continue
            # The format by content, so that a further file of a format is
            # counted whatever it is called.
            kind = next((k for k, test in DELIVERED_WITNESSES.items() if test(path)), None)
            if kind is None:
                problems.append(f"{name} is in none of the formats {', '.join(DELIVERED_WITNESSES)}")
                continue
            of_format.setdefault(kind, []).append(name)
            if kind == "witness.yml" and fmt["file"] == "witness.yml" and (
                    problem := version_problem(name, path, property_name=property_name)):
                problems.append(problem)
        for kind, with_it in of_format.items():
            if len(with_it) > 1:
                problems.append(f"{len(with_it)} files in the format of {kind}: {', '.join(with_it)}")
        if fmt["file"] not in names and witness_needed(property_name, "false"):
            problems.append(f"no {fmt['file']} in the result files ({', '.join(names) or 'none'})")
    if r["verdict"] is True and fmt["file"] == "witness.yml" and witness_needed(property_name, "true"):
        path = Path(r["files"]) / "witness.yml"
        lowest, highest = accepted_versions(property_name, "true")
        version = correctness_version(path) if path.is_file() else None
        if not path.is_file():
            problems.append("no witness.yml in the result files, which a true needs for " + property_name)
        elif version is None or not lowest <= version <= highest:
            found = ("no single format_version of invariant_set and ghost_instrumentation entries"
                     if version is None else f"format_version {version[0]}.{version[1]}")
            problems.append(f"witness.yml has {found}, but {WITNESS_TABLE.name} accepts "
                            f"{lowest[0]}.{lowest[1]} to {highest[0]}.{highest[1]} for a {property_name} true")
    return problems


# --------------------------------------------------------------- checks

def check(results, runs, tasks, skipped, fmt):
    """The checks; a list of (check, run definition, task, ok, kind, detail)."""
    out = []
    def add(n, rundef, task, ok, kind, detail):
        out.append((n, rundef, task, ok, kind, detail))
    by_id = {t["id"]: t for t in tasks}
    for (rundef, task), r in sorted(results.items()):
        if rundef not in runs or task not in by_id:
            continue  # a result of an earlier run in the same directory
        t = by_id[task]
        run = runs[rundef]
        if r["verdict"] is not None and r["verdict"] != t["expected"]:
            add(1, rundef, task, False, "wrong verdict",
                f"{r['status']}, expected {str(t['expected']).lower()} ({t['data_model']})")
        else:
            add(1, rundef, task, True, "", "")
        if r["verdict"] is not None and r["verdict"] == t["expected"] and (
                r["verdict"] is False or witness_counts(t["property"], "true")):
            v = r.get("validation")
            who = t["validator"]
            kind = "violation" if r["verdict"] is False else "correctness"
            if run["kind"] == "alone":
                # A task without a validator is not validated.
                ok = who is None or (bool(v) and v["verdict"] == "confirmed")
                add(2, rundef, task, ok, "bad task pick",
                    "" if ok else f"the {kind} witness of {run['component']} alone is not confirmed by "
                                  f"{who}: {v['verdict'] + ' (' + v['status'] + ')' if v else 'not validated'}")
            else:
                problems = witness_problems(r, run, t, fmt)
                add(4, rundef, task, not problems, "witness", "; ".join(problems))
        elif (run["kind"] == "only" and component_result(r, run) is t["expected"]
              and (not t["expected"] or witness_counts(t["property"], "true"))):
            # The component answered the expected verdict inside CoOpeRace, but
            # CoOpeRace did not print it: its witness did not pass the check.
            add(4, rundef, task, False, "witness",
                f"{run['component']} answers {str(t['expected']).lower()}, but CoOpeRace prints "
                f"{r['status']}: no witness that passes the check")
    # Check 2, verdicts of the references on their own tasks.
    for rundef, run in runs.items():
        if run["kind"] != "alone":
            continue
        for t in run["tasks"]:
            r = results.get((rundef, t["id"]))
            if r and c_owns(run, t) and r["verdict"] != t["expected"]:
                add(2, rundef, t["id"], False, "bad task pick",
                    f"{run['component']} alone gives {r['status']}, expected {str(t['expected']).lower()}")
            elif r and c_owns(run, t):
                add(2, rundef, t["id"], True, "", "")
    # Check 3.
    for rundef, run in runs.items():
        if run["kind"] != "only":
            continue
        for t in run["tasks"]:
            a, o = results.get((f"alone-{run['component']}", t["id"])), results.get((rundef, t["id"]))
            if a and o and a["verdict"] is not None:
                inside = component_result(o, run)
                ok = inside == a["verdict"]
                add(3, rundef, t["id"], ok, "differs from the component alone",
                    "" if ok else f"{run['component']} alone: {a['status']}; in CoOpeRace: "
                                  f"{'no result' if inside is None else str(inside).lower()} "
                                  f"(CoOpeRace prints {o['status']})")
    # Check 6.
    for rundef, run in runs.items():
        if run["kind"] == "alone":
            continue
        for t in run["tasks"]:
            r = results.get((rundef, t["id"]))
            if r:
                problems = protocol_problems(r, cooperace_output(r), fmt, t["property"])
                add(6, rundef, t["id"], not problems, "protocol", "; ".join(problems))
    # Check 7.
    for rundef, run in runs.items():
        if run["kind"] == "alone":
            continue
        for t in run["tasks"]:
            config = strategy_limits(run.get("config") or {}, t["property"])
            phases = (run.get("config") or {}).get("properties", {}).get(t["property"], {}).get("phases", [])
            walls = any(isinstance(p, dict) and "wallTimeLimit" in p for p in phases)
            r = results.get((rundef, t["id"]))
            if r and (config.get("memoryLimits") or config.get("cpuTimeLimits") or walls):
                lines = cooperace_output(r)
                problems = limit_problems(run, r, lines, t["property"])
                problems += wall_time_problems(run, lines, t["property"])
                add(7, rundef, t["id"], not problems, "limit line", "; ".join(problems))
    # Check 8.
    for rundef, run in runs.items():
        if run["kind"] not in ("production", "suite"):
            continue
        for t in run["tasks"]:
            r = results.get((rundef, t["id"]))
            if r and t.get("hand_over"):
                problems = hand_over_problems(run, r, t, cooperace_output(r))
                add(8, rundef, t["id"], not problems, "hand-over", "; ".join(problems))
    # Check 9.
    for rundef, run in runs.items():
        if run["kind"] == "alone":
            continue
        for t in run["tasks"]:
            r = results.get((rundef, t["id"]))
            if r:
                lines = cooperace_output(r)
                problems = stop_problems(run, lines, t["property"])
                add(9, rundef, t["id"], not problems, "verdict and stops",
                    "; ".join(problems) or shared_across(run, lines, t["property"]))
    # Check 5.
    for rundef, run in runs.items():
        if run["kind"] not in ("production", "suite"):
            continue
        for t in run["tasks"]:
            r = results.get((rundef, t["id"]))
            if r:
                ok = r["verdict"] == t["expected"]
                add(5, rundef, t["id"], ok, "missing or wrong verdict",
                    "" if ok else f"{r['status']}, expected {str(t['expected']).lower()}")
    return out


def shared_across(run, lines, property_name):
    """A note for check 9 where the output `lines` shows a component of two
    consecutive phases of the strategy for `property_name` started once
    while the later phase started another component: "X ran once across
    phases N and N+1"; empty otherwise."""
    if lines is None:
        return ""
    phases = [phase_tools(p) for p in (run.get("config") or {}).get("properties", {})
              .get(property_name, {}).get("phases", [])]
    names = [b["name"].lower() for b in component_blocks(lines)[0]]
    notes = []
    for i in range(len(phases) - 1):
        later = [n for n in phases[i + 1] if n not in phases[i] and n.lower() in names]
        for n in phases[i]:
            if n in phases[i + 1] and names.count(n.lower()) == 1 and later:
                notes.append(f"{n} ran once across phases {i + 1} and {i + 2} ({', '.join(later)} started in "
                             f"phase {i + 2})")
    return "; ".join(notes)


def witness_counts(property_name, verdict):
    """Whether a witness can count for `verdict` ("true" or "false") on
    `property_name`: the witness table has a cell for it."""
    return accepted_versions(property_name, verdict) is not None


def witness_problems(r, run, t, fmt):
    """What is wrong with the witness that the run `r` of CoOpeRace, with the
    configuration of the run definition `run`, delivered with its verdict on
    task `t`, which is the expected one (check 4): it is missing where the
    witness table requires one; the task's validator does not confirm it;
    the format's linter for its kind does not accept it; or its producer is
    not the component that answered."""
    verdict = "false" if r["verdict"] is False else "true"
    if not r.get("witness"):
        return [f"no {fmt['file']} delivered"] if witness_needed(t["property"], verdict) else []
    problems = []
    v, who = r.get("validation"), t["validator"]
    if who is not None and (not v or v["verdict"] != "confirmed"):
        problems.append(f"{who} does not confirm it: " + (f"{v['verdict']} ({v['status']})" if v else "not validated"))
    linter = fmt.get("linters", {}).get(r.get("witness_kind"))
    if linter and r.get("lint") != "done":
        problems.append(f"{linter['name']} does not accept it: " + (r["lint"] if r.get("lint") else "not checked"))
    producer = fmt["producer"](r["witness"])
    answered = run["component"] if run["kind"] == "only" else answered_by(r)
    if producer and component_of_producer(producer) not in (None, answered):
        problems.append(f"witness producer {producer!r}, answered by {answered}")
    return problems


def component_result(r, run):
    """The verdict, True or False, that the one component of the `only-` run
    definition `run` gave inside CoOpeRace in the run `r`: its `Tool name: X
    Result: V` line, which is what CoOpeRace computed from the component's
    output before the strategy and the witness check decided what to print.
    None if it gave neither or its block cannot be read."""
    lines = cooperace_output(r)
    if lines is None:
        return None
    name = COMPONENTS[run["component"]]["name"].lower()
    blocks, _ = component_blocks(lines)
    results = [b["result"] for b in blocks if b["name"].lower() == name]
    return {"true": True, "false": False}.get(results[-1] if results else None)


def c_owns(run, t):
    return run["component"] in t["owners"]


# ---------------------------------------------------------------- report

def cell(r, t):
    if r is None:
        return "-"
    s = r["status"] if r["verdict"] is None else str(r["verdict"]).lower()
    if r["verdict"] is not None and r["verdict"] != t["expected"]:
        s += " WRONG"
    v = r.get("validation")
    if r["verdict"] is not None and r["verdict"] == t["expected"] and (
            r["verdict"] is False or witness_counts(t["property"], "true")):
        s += " [" + ("no witness" if not r.get("witness") else v["verdict"] if v else "not validated")
        if r.get("witness") and r.get("lint") not in (None, "done"):
            s += ", lint " + r["lint"]
        s += "]"
    return f"{s} {r['cpu']:.0f}s"


def table(results, runs, tasks, skipped):
    cols = list(runs)
    rows = [["task (expected)"] + cols]
    for t in tasks:
        label = f"{t['name']} ({t['property']} {str(t['expected']).lower()}, {t['data_model']})"
        rows.append([label] + [cell(results.get((c, t["id"])), t) for c in cols])
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in rows]
    lines.insert(1, "  ".join("-" * w for w in widths))
    for name, why in skipped.items():
        lines.append(f"{name}: {why}")
    return "\n".join(lines)


def peak_memory(results, out):
    """Lines giving, per verification run definition and per validator and
    linter, the largest `memory` (BenchExec's peak memory of a run) and the
    task it was reached on, from `results` and the result XMLs in
    out/validate/ and out/lint/."""
    peaks = {}
    def note(group, task, memory):
        if memory >= peaks.get(group, (-1, ""))[0]:
            peaks[group] = (memory, task)
    for (rundef, task), r in results.items():
        note(rundef, task, r["memory"])
    for sub in ("validate", "lint"):
        if (out / sub).is_dir():
            for (_rundef, task), r in read_results(out / sub).items():
                note(r["benchmark"], task, r["memory"])
    return [f"  {group}: {memory / 1e6:.0f} MB ({task})" for group, (memory, task) in sorted(peaks.items())]


def report(checks, results, runs, tasks, skipped, out, meta=None, timings=None):
    names = {1: "no wrong verdict", 2: "reference verdicts and witnesses on own tasks",
             3: "CoOpeRace with one component equals the component alone",
             4: "witness of every false and of a true where one counts is confirmed, "
                "produced by the answering component",
             5: "production and suite configurations give the expected verdict",
             6: "every CoOpeRace output follows the protocol",
             7: "CoOpeRace prints the configured component limits and keeps the phases' wall-time limits",
             8: "on a hand-over task, the phases before the last reach a limit without an answer and the "
                "last phase answers",
             9: "the verdict follows from the answers, no component is stopped early or started twice"}
    lines = [table(results, runs, tasks, skipped), "",
             "cells: verdict, [validation of the witness of a false, or of a true where one can count, "
             "and the linter's status where "
             "it does not accept the witness], CPU time; "
             "WRONG = verdict differs from the expected one", ""]
    failed = False
    for n in sorted(names):
        rel = [c for c in checks if c[0] == n]
        bad = [c for c in rel if not c[3]]
        failed |= bool(bad)
        lines.append(f"check {n} ({names[n]}): {'FAIL' if bad else 'pass'} "
                     f"({len(rel) - len(bad)} of {len(rel)} pass)")
        for _, rundef, task, _ok, kind, detail in bad:
            lines.append(f"    FAIL [{kind}] {rundef} / {task}: {detail}")
        for _, rundef, task, _ok, kind, detail in rel:
            if _ok and detail:
                lines.append(f"    ok   [{kind}] {rundef} / {task}: {detail}")
    lines += ["", "peak memory of a run (BenchExec's memory column), per run definition, validator and linter:"]
    lines += peak_memory(results, out)
    if timings:
        lines += ["", "wall time: " + ", ".join(f"{stage} {seconds:.0f} s" for stage, seconds in timings.items())]
    lines += ["", "result: " + ("FAIL" if failed else "pass")]
    text = "\n".join(lines) + "\n"
    (out / "table.txt").write_text(text)
    serial = {f"{rd}/{tk}": {k: (str(v) if isinstance(v, Path) else v) for k, v in r.items()}
              for (rd, tk), r in results.items()}
    (out / "results.json").write_text(json.dumps(
        dict(meta=meta, runs=serial,
             checks=[dict(check=n, run=rd, task=tk, ok=ok, kind=kd, detail=dt)
                     for n, rd, tk, ok, kd, dt in checks]), indent=1) + "\n")
    print(text)
    return 1 if failed else 0


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["run", "validate", "check"], default="run")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--cooperace-dir", default=os.environ.get("COOPERACE_DIR", str(REPO)),
                    help="the checkout to test; ./cooperace and tools/ are in it (default: this checkout)")
    ap.add_argument("--validators", default=os.environ.get("COOPERACE_VALIDATORS", str(REPO / "validators")),
                    help="directory made by scripts/download-validators.py (env COOPERACE_VALIDATORS)")
    ap.add_argument("--config", action="append", type=Path,
                    help="a production configuration (JSON), any number of times; "
                         "default: tests/integration/conf/bracket.json")
    ap.add_argument("--components", default=None,
                    help="components to run alone and with only-<component>: a comma-separated list "
                         "of " + ", ".join(COMPONENTS) + ", or all; default: those the production "
                         "configurations name")
    ap.add_argument("--tasks", action="append", help="only tasks whose name contains this")
    ap.add_argument("--cross", action="store_true",
                    help="run every component on every task, not only on its own")
    ap.add_argument("--no-validation", action="store_true")
    ap.add_argument("--allowed-cores", default=None, help="cores BenchExec may use, e.g. 14,15")
    ap.add_argument("-N", "--parallel", type=int, default=1, help="runs at a time in each benchexec call")
    ap.add_argument("-j", "--jobs", type=int, default=None, metavar="CORES",
                    help="cores the suite may use at a time: runs as many runs at a time as fit, "
                         "CORES // --cores (overrides -N); BenchExec chooses the cores")
    ap.add_argument("--cores", type=int, default=2, help="cores per run")
    ap.add_argument("--memlimit", default="1 GB", help="memory per run, verification and validation")
    ap.add_argument("--timelimit", type=int, default=90, help="CPU seconds per verification run")
    ap.add_argument("--walltimelimit", type=int, default=120, help="wall-time seconds per verification run")
    ap.add_argument("--witness-format", choices=list(WITNESS_FORMATS), default="yaml-2.2")
    ap.add_argument("--cooperace-option", action="append", default=[], metavar="OPT",
                    help="an option for every ./cooperace run, e.g. --cooperace-option=--arch "
                         "--cooperace-option=LP64")
    ap.add_argument("--benchexec-args", default="",
                    help="further arguments for every benchexec call, as one shell-quoted string, e.g. "
                         "the competition's container: \"--read-only-dir / --overlay-dir ./ --hidden-dir /home/\"")
    args = ap.parse_args()
    args.fmt = WITNESS_FORMATS[args.witness_format]
    if args.jobs is not None:
        args.parallel = max(1, args.jobs // args.cores)

    try:
        sys.exit(suite(args))
    except CouldNotRun as e:
        print(f"run.py: {e}", file=sys.stderr)
        sys.exit(2)


def suite(args):
    """Runs the command of `args`; returns the exit status of `report`."""
    out = Path(args.out).resolve()
    timings, started = {}, time.monotonic()
    if args.command == "run":
        out.mkdir(parents=True, exist_ok=True)
        manifest, tasks, runs, skipped, cdir = plan(args)
        if not runs:
            raise CouldNotRun("nothing to run: no component under tools/")
        meta = dict(machine=machine_description(cdir), cooperace_dir=str(cdir),
                    limits=dict(cores=args.cores, memlimit=args.memlimit,
                                cputime_s=args.timelimit, walltime_s=args.walltimelimit,
                                parallel=args.parallel,
                                allowed_cores=args.allowed_cores),
                    cooperace_options=args.cooperace_option, benchexec_args=args.benchexec_args,
                    sv_benchmarks=manifest["sv_benchmarks"],
                    witness_format=args.witness_format,
                    runs={n: dict({k: str(r[k]) for k in ("component", "conf") if k in r},
                                  **({"config": r["config"]} if "config" in r else {}),
                                  **({"options": r["options"]} if "options" in r else {}),
                                  kind=r["kind"], tasks=[t["id"] for t in r["tasks"]])
                          for n, r in runs.items()},
                    skipped=skipped)
        (out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
        verify(args, runs, cdir, out)
        timings["verification"] = time.monotonic() - started
    else:
        try:
            meta = json.loads((out / "meta.json").read_text())
        except OSError as e:
            raise CouldNotRun(f"cannot read {out / 'meta.json'}, which `run` writes: {e.strerror}") from e
        except ValueError as e:
            raise CouldNotRun(f"{out / 'meta.json'} is not JSON: {e}") from e
        tasks, runs, skipped, cdir = plan_from_meta(meta)
        # The witnesses in DIR are of the format `run` collected.
        args.witness_format = meta.get("witness_format", "graphml-1.0")
        args.fmt = WITNESS_FORMATS[args.witness_format]
    # Only the runs of this plan; out/verify may hold results of an earlier run.
    ids = {t["id"] for t in tasks}
    results = {(rundef, task): r for (rundef, task), r in read_results(out / "verify").items()
               if rundef in runs and task in ids}
    read_verdict_lines(results, runs)
    collect_witnesses(results, runs, args.fmt, out, tasks)
    if args.command in ("run", "validate") and not args.no_validation:
        validation_started = time.monotonic()
        validate(args, results, tasks, out)
        timings["validation"] = time.monotonic() - validation_started
    elif args.command == "check":
        read_validation(results, tasks, args.fmt, out)
        read_lint(results, out)
    checks = check(results, runs, tasks, skipped, args.fmt)
    if timings:
        timings["total"] = time.monotonic() - started
    return report(checks, results, runs, tasks, skipped, out, meta, timings)


if __name__ == "__main__":
    main()
