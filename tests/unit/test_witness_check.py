# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

"""Which witness file counts for a verdict (witnesses.py), and that
ComponentRunner.run_component returns, and so delivers, only a file that
counts.

tests/unit/witnesses holds witnesses that components wrote on tasks of
sv-benchmarks. PASSING are violation witnesses of format 2.2 for no-data-race:
two of sv-sanitizers 0.3.0 and two of Dartagnan svcomp27, which the validators
of SV-COMP 2027 confirmed, and one of IKOS-ConC svcomp27. In the first four and
in Goblint's, the paths of the files are changed to those of the competition's
machines (/home/cwd). The failing witnesses below are made from them by
changing one field."""
import copy
import json
import os
import re
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest
from support import BRACKET_CONF, make_script, register_stub

import src.cooperace
from src.cooperace import components, witnesses
from src.cooperace.config import Step

FIXTURES = Path(__file__).resolve().parent / "witnesses"
PASSING = sorted(FIXTURES.glob("*/*.witness.yml"))
LAMPORT = (FIXTURES / "sv-sanitizers" / "lamport-b.witness.yml").read_text()


def changed(text, old, new):
    """`text` with its one occurrence of `old` replaced by `new`."""
    assert text.count(old) == 1
    return text.replace(old, new)


def violation(specification, version='"2.2"'):
    """A violation witness with the specification `specification` and the
    format_version `version`, as YAML text."""
    return changed(changed(LAMPORT, "CHECK( init(main()), LTL(G ! data-race) )", specification),
                   'format_version: "2.2"', f"format_version: {version}")


def correctness(version='"2.1"', specification="CHECK( init(main()), LTL(G ! call(reach_error())) )"):
    """A correctness witness (invariant_set) for unreach-call."""
    return f"""- entry_type: invariant_set
  metadata:
    format_version: {version}
    uuid: 00000000-0000-0000-0000-000000000000
    creation_time: 2026-10-19T00:00:00Z
    producer: {{name: Test, version: "1"}}
    task:
      input_files: [task.i]
      input_file_hashes: {{task.i: "0"}}
      specification: "{specification}"
      data_model: ILP32
      language: C
  content: []
"""


DEREF = "CHECK( init(main()), LTL(G valid-deref) )"
MEMTRACK = "CHECK( init(main()), LTL(G valid-memtrack) )"


# --- the check ---------------------------------------------------------------

def test_the_fixtures_are_there():
    assert [path.relative_to(FIXTURES).as_posix() for path in PASSING] == [
        "dartagnan/fib_safe-5-racy.witness.yml", "dartagnan/lamport-b.witness.yml",
        "ikos-conc/00-sanity_09-include.witness.yml",
        "sv-sanitizers/09-regions_18-nested_rc.witness.yml", "sv-sanitizers/lamport-b.witness.yml"]


def test_a_specification_of_the_ltl_formula_alone_passes():
    """IKOS-ConC svcomp27 names the specification "G ! data-race" (its
    fixture); the SV-COMP 2027 pre-run confirmed such witnesses."""
    ikos = (FIXTURES / "ikos-conc" / "00-sanity_09-include.witness.yml").read_text()
    assert '"specification": "G ! data-race"' in ikos
    assert witnesses.passes(changed(LAMPORT, "CHECK( init(main()), LTL(G ! data-race) )", "G!data-race"),
                            "no-data-race", "false")
    assert not witnesses.passes(changed(ikos, '"G ! data-race"', '"G ! overflow"'), "no-data-race", "false")
    assert not witnesses.passes(changed(ikos, '"G ! data-race"', '"LTL(G ! data-race)"'), "no-data-race", "false")


@pytest.mark.parametrize("path", PASSING, ids=lambda path: path.relative_to(FIXTURES).as_posix())
def test_the_svcomp27_witnesses_pass_for_a_false_of_no_data_race(path):
    assert witnesses.file_passes(str(path), "no-data-race", "false")
    assert witnesses.passes(path.read_text(), "no-data-race", "false", "no-data-race")


@pytest.mark.parametrize("path", PASSING, ids=lambda path: path.relative_to(FIXTURES).as_posix())
def test_the_svcomp27_witnesses_do_not_pass_for_another_verdict_or_property(path):
    text = path.read_text()
    assert not witnesses.passes(text, "no-data-race", "true")
    assert not witnesses.passes(text, "unreach-call", "false")
    assert not witnesses.passes(text, "valid-memsafety", "false", "valid-deref")


GRAPHML = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
 <key attr.name="specification" attr.type="string" for="graph" id="specification"/>
 <graph edgedefault="directed">
  <data key="witness-type">violation_witness</data>
  <data key="specification">CHECK( init(main()), LTL(G ! data-race) )</data>
  <node id="N0"><data key="entry">true</data></node>
 </graph>
</graphml>
"""


@pytest.mark.parametrize("text", [
    GRAPHML,
    violation("CHECK( init(main()), LTL(G ! data-race) )", '"2.1"'),
    changed(LAMPORT, "entry_type: violation_sequence", "entry_type: invariant_set"),
    violation("CHECK( init(main()), LTL(G ! overflow) )"),
    "- entry_type: violation_sequence\n  metadata: {format_version: \"2.2\"\n",
    "not a witness at all",
    "",
], ids=["graphml", "format-2.1", "invariant-set-for-false", "other-property", "broken-yaml", "a-string",
        "empty"])
def test_a_witness_of_another_format_kind_or_property_does_not_pass(text):
    assert not witnesses.passes(text, "no-data-race", "false")


@pytest.mark.parametrize("text", [
    violation("CHECK( init(main()), LTL(G ! data-race) )", '"2.4"'),
    violation("CHECK( init(main()), LTL(G ! data-race) )", '"3.0"'),
    violation("CHECK( init(main()), LTL(G ! data-race) )", '"two"'),
    violation("CHECK( init(main()), LTL(G ! data-race) ) CHECK( init(main()), LTL(G ! overflow) )"),
    changed(LAMPORT, "specification: CHECK( init(main()), LTL(G ! data-race) )", "specification: [x]"),
    changed(LAMPORT, "    task:\n", "    other:\n"),
    LAMPORT + LAMPORT,
    "\n".join(line[2:] for line in LAMPORT.splitlines()),
    "- 1\n" + LAMPORT,
], ids=["format-2.4", "format-3.0", "no-version", "two-properties", "specification-not-a-string",
        "no-task", "two-violation-entries", "not-a-list", "an-entry-not-a-mapping"])
def test_a_witness_out_of_bounds_or_malformed_does_not_pass(text):
    assert not witnesses.passes(text, "no-data-race", "false")


def test_the_versions_in_bounds_pass_and_an_unquoted_version_is_read_as_a_number():
    for version in ('"2.3"', "2.2", "2.3"):
        assert witnesses.passes(violation("CHECK( init(main()), LTL(G ! data-race) )", version),
                                "no-data-race", "false")
    assert witnesses.passes(violation("CHECK(init(main()),LTL(G!data-race))"), "no-data-race", "false")


def test_a_correctness_witness_of_2_0_to_2_3_passes_for_a_true_of_unreach_call():
    for version in ('"2.0"', '"2.1"', '"2.2"', '"2.3"'):
        assert witnesses.passes(correctness(version), "unreach-call", "true")
    for version in ('"1.0"', '"2.4"'):
        assert not witnesses.passes(correctness(version), "unreach-call", "true")
    assert not witnesses.passes(correctness(), "unreach-call", "false")
    assert not witnesses.passes(correctness(), "no-overflow", "true")
    assert witnesses.passes(correctness(specification="CHECK( init(main()), LTL(G ! overflow) )"),
                            "no-overflow", "true")


# Witnesses of Goblint (tags/svcomp27-0-gfabf66229) for a true. With
# witness.yaml.entry-types ["ghost_instrumentation"], it writes one ghost_instrumentation
# entry of format 2.1 (WitnessLint 2.3 accepts it); with its default options, the same
# entry beside an invariant_set entry of format 2.0 (WitnessLint 2.3 rejects the mixed
# versions). The bundled version of Goblint writes both entries in one format (REGISTRY).
GOBLINT = FIXTURES / "goblint"
GHOST = (GOBLINT / "18_read_write_lock.ghost.yml").read_text()


def ghost(text, version='"2.1"'):
    """The ghost-only witness `text` with the format_version `version`."""
    return changed(text, 'format_version: "2.1"', f"format_version: {version}")


def test_goblint_s_ghost_only_witness_passes_for_a_true_of_its_property():
    assert witnesses.passes(GHOST, "no-overflow", "true")
    assert witnesses.passes((GOBLINT / "13-privatized_57.ghost.yml").read_text(), "unreach-call", "true")
    assert not witnesses.passes(GHOST, "unreach-call", "true")
    assert not witnesses.passes(GHOST, "no-overflow", "false")


def test_goblint_s_default_witness_with_two_format_versions_does_not_pass():
    assert not witnesses.passes((GOBLINT / "18_read_write_lock.default.yml").read_text(), "no-overflow", "true")


def test_a_ghost_entry_beside_an_invariant_set_of_the_same_version_passes():
    invariants = correctness(specification="CHECK( init(main()), LTL(G ! overflow) )")
    assert witnesses.passes(GHOST + invariants, "no-overflow", "true")
    assert not witnesses.passes(ghost(GHOST, '"2.2"') + invariants, "no-overflow", "true")
    assert not witnesses.passes(GHOST + GHOST, "no-overflow", "true")
    assert not witnesses.passes(GHOST + invariants + invariants, "no-overflow", "true")


def test_a_ghost_entry_out_of_bounds_does_not_pass():
    assert not witnesses.passes(ghost(GHOST, '"2.0"'), "no-overflow", "true")
    assert not witnesses.passes(ghost(GHOST, '"2.4"'), "no-overflow", "true")
    assert witnesses.passes(ghost(GHOST, '"2.3"'), "no-overflow", "true")


def test_a_ghost_entry_is_no_part_of_a_violation_witness():
    assert not witnesses.passes(GHOST + LAMPORT, "no-data-race", "true")
    assert witnesses.passes(GHOST + LAMPORT, "no-data-race", "false")


def test_a_valid_memsafety_witness_names_the_sub_property_of_the_false():
    deref = violation(DEREF)
    assert witnesses.passes(deref, "valid-memsafety", "false", "valid-deref")
    assert not witnesses.passes(deref, "valid-memsafety", "false", "valid-free")
    assert not witnesses.passes(deref, "valid-memsafety", "false", None)
    assert not witnesses.passes(deref, "valid-memsafety", "true", "valid-deref")
    # The formulas of the whole property pass for each sub-property, as WitnessLint 2.4 accepts them
    whole = " ".join(witnesses.FORMULAS["valid-memsafety"])
    for subproperty in ("valid-deref", "valid-free"):
        assert witnesses.passes(violation(whole), "valid-memsafety", "false", subproperty)
    assert not witnesses.passes(violation(whole), "valid-memsafety", "false", None)
    assert not witnesses.passes(violation(whole), "unreach-call", "false")
    assert not witnesses.passes(violation(DEREF + " " + witnesses.FORMULAS["unreach-call"][0]),
                                "valid-memsafety", "false", "valid-deref")


def test_gemcutter_s_valid_memsafety_violation_witness_passes():
    """The violation witness of ULTIMATE GemCutter (10.5281/zenodo.24060016)
    on pthread-array-bounds/stack-name-copy (false(valid-deref), 14 November
    2026) names all three formulas of valid-memsafety. WitnessLint 2.4 accepts
    it, and the SV-COMP 2027 pre-run confirmed 22 of GemCutter's 26
    valid-memsafety false answers."""
    text = (FIXTURES / "ugemcutter" / "stack-name-copy.valid-memsafety.yml").read_text()

    assert witnesses.passes(text, "valid-memsafety", "false", "valid-deref")
    assert not witnesses.passes(text, "no-data-race", "false")


def test_a_valid_memtrack_witness_needs_format_2_3():
    assert not witnesses.passes(violation(MEMTRACK), "valid-memsafety", "false", "valid-memtrack")
    assert witnesses.passes(violation(MEMTRACK, '"2.3"'), "valid-memsafety", "false", "valid-memtrack")


@pytest.mark.parametrize("value", ["2026-13-45 10:40:38", "1" * 5000], ids=["timestamp-out-of-range",
                                                                         "integer-beyond-str-limit"])
def test_a_witness_that_yaml_cannot_construct_does_not_pass_in_process(tmp_path, value):
    text = changed(LAMPORT, "creation_time: 2026-10-19T09:55:44Z", f"creation_time: {value}")
    path = tmp_path / "witness.yml"
    path.write_text(text)

    assert path.stat().st_size <= witnesses.IN_PROCESS_BYTES
    assert not witnesses.passes(text, "no-data-race", "false")
    assert not witnesses.file_passes(str(path), "no-data-race", "false")
    assert witnesses.passing_witness([str(path)], "no-data-race", "false") is None


def test_which_verdicts_need_a_witness():
    needed = {(prop, verdict) for prop in witnesses.FORMULAS for verdict in ("true", "false")
              if witnesses.needs_witness(prop, verdict)}
    assert needed == {("no-data-race", "false"), ("unreach-call", "true"), ("unreach-call", "false"),
                      ("no-overflow", "true"), ("no-overflow", "false")}
    assert witnesses.witness_format("no-data-race", "true") is None
    assert witnesses.witness_format("valid-memsafety", "true") is None
    assert not witnesses.witness_format("valid-memsafety", "false", "valid-free").required
    assert witnesses.witness_format("valid-memsafety", "false", "valid-memtrack").lowest == (2, 3)
    assert witnesses.witness_format("no-data-race", "unknown") is None


def test_subproperty_of():
    assert witnesses.subproperty_of("false(valid-deref)") == "valid-deref"
    assert witnesses.subproperty_of("false(no-data-race)") == "no-data-race"
    assert witnesses.subproperty_of("false") is None
    assert witnesses.subproperty_of("true") is None


def test_file_passes_refuses_a_graphml_name_and_unreadable_files(tmp_path):
    named_graphml = tmp_path / "witness.graphml"
    named_graphml.write_text(LAMPORT)
    not_utf8 = tmp_path / "latin1-witness.yml"
    not_utf8.write_bytes(b"\xff\xfe" + LAMPORT.encode())

    assert not witnesses.file_passes(str(named_graphml), "no-data-race", "false")
    assert not witnesses.file_passes(str(not_utf8), "no-data-race", "false")
    assert not witnesses.file_passes(str(tmp_path / "missing.yml"), "no-data-race", "false")


def test_passing_witness_is_the_first_file_that_passes(tmp_path):
    files = {"a-witness.graphml": GRAPHML, "b-witness.yml": violation("CHECK( init(main()), LTL(G ! data-race) )",
                                                                       '"2.1"'),
             "c-witness.yml": LAMPORT, "d-witness.yml": LAMPORT}
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    paths = [str(tmp_path / name) for name in files]

    assert witnesses.passing_witness(paths, "no-data-race", "false") == paths[2]
    assert witnesses.passing_witness(paths[:2], "no-data-race", "false") is None
    assert witnesses.passing_witness(paths, "no-data-race", "true") is None
    assert witnesses.passing_witness([], "no-data-race", "false") is None


# --- a large witness, checked in a process of its own -------------------------

def padded(text, size):
    """`text` followed by a YAML comment that makes it `size` bytes long."""
    return text + "\n#" + "x" * (size - len(text.encode()) - 3) + "\n"


@pytest.fixture
def checks(monkeypatch):
    """Records the command of every process subprocess.run starts, as the
    checks of file_passes in a process of their own; the keyword arguments
    of each are in the attribute `kwargs` of the returned list."""
    commands = Recorded()
    run = subprocess.run

    def record(command, **kwargs):
        commands.append(command)
        commands.kwargs.append(kwargs)
        return run(command, **kwargs)

    monkeypatch.setattr(witnesses.subprocess, "run", record)
    return commands


class Recorded(list):
    """The commands the fixture `checks` records."""

    def __init__(self):
        super().__init__()
        self.kwargs = []


def large_witness(tmp_path, name="large-witness.yml"):
    """A passing witness of more than IN_PROCESS_BYTES, as a path."""
    path = tmp_path / name
    path.write_text(padded(LAMPORT, witnesses.IN_PROCESS_BYTES + 1))
    return str(path)


@pytest.mark.parametrize("run_limit, address_space", [
    (None, 1 << 30), (3_000_000_000, 300_000_000), (15_000_000_000, 1 << 30)])
def test_a_check_in_a_process_of_its_own_gets_a_tenth_of_the_runs_memory_at_most(
        tmp_path, checks, monkeypatch, run_limit, address_space):
    # At the pre-run's 3 GB, 1 GiB beside a tool of 80% would end the whole run by its memory limit.
    monkeypatch.setattr(witnesses, "run_memory_limit", lambda: run_limit)

    assert witnesses.file_passes(large_witness(tmp_path), "no-data-race", "false")
    assert checks[0][3] == str(address_space)


@pytest.mark.parametrize("used, budget, timeout", [
    (None, 870, 20.0), (100.0, 870, 20.0), (860.0, 870, 5.0), (100.0, None, 20.0)])
def test_a_check_in_a_process_of_its_own_takes_no_more_than_the_budget_leaves(
        tmp_path, checks, monkeypatch, used, budget, timeout):
    monkeypatch.setattr(witnesses, "run_cpu_seconds", lambda: used)

    assert witnesses.file_passes(large_witness(tmp_path), "no-data-race", "false", cpu_time_budget=budget)
    assert checks.kwargs[0]["timeout"] == timeout


def test_no_check_in_a_process_of_its_own_starts_once_the_budget_is_reached(tmp_path, checks, monkeypatch,
                                                                            capsys):
    monkeypatch.setattr(witnesses, "run_cpu_seconds", lambda: 866.0)

    assert not witnesses.file_passes(large_witness(tmp_path), "no-data-race", "false", cpu_time_budget=870)
    assert checks == []
    assert ("was not started: the run's CPU-time budget of 870 s leaves it no time: it does not pass"
            in capsys.readouterr().err)


def test_checks_in_processes_of_their_own_run_one_at_a_time(tmp_path, monkeypatch):
    # Two components that answer at once: their checks together must not take twice the time past the budget.
    log = tmp_path / "checks.log"
    monkeypatch.setattr(witnesses, "_CHECK", f"import time\nlog = open({str(log)!r}, 'a')\n"
                        "log.write(f'{time.time()} start\\n'); log.flush()\ntime.sleep(0.5)\n"
                        "log.write(f'{time.time()} end\\n'); log.flush()\nprint(1)\n")
    paths = [large_witness(tmp_path, f"{name}-witness.yml") for name in ("a", "b")]
    results = {}
    threads = [threading.Thread(target=lambda path=path: results.setdefault(path, witnesses.file_passes(
        path, "no-data-race", "false"))) for path in paths]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)

    assert results == dict.fromkeys(paths, True)
    events = [line.split()[1] for line in sorted(log.read_text().splitlines(), key=lambda line: float(line.split()[0]))]
    assert events == ["start", "end", "start", "end"]


def test_a_witness_above_in_process_bytes_is_checked_in_a_process_of_its_own(tmp_path, checks):
    large = tmp_path / "large-witness.yml"
    large.write_text(padded(LAMPORT, witnesses.IN_PROCESS_BYTES + 1))
    small = tmp_path / "small-witness.yml"
    small.write_text(LAMPORT)

    assert witnesses.file_passes(str(large), "no-data-race", "false")
    assert not witnesses.file_passes(str(large), "unreach-call", "false")
    assert not witnesses.file_passes(str(large), "valid-memsafety", "false", "valid-deref")
    assert [command[0] for command in checks] == [sys.executable] * 3
    assert witnesses.file_passes(str(small), "no-data-race", "false")
    assert len(checks) == 3


def test_a_check_in_a_process_of_its_own_leaves_the_other_threads_running(tmp_path, monkeypatch):
    # CoOpeRace's switch interval of 1000 s (execution.guard_clone) lets a check in the answering component's
    # thread hold the GIL for its whole parse; in a process of its own, a sleeping thread wakes on time.
    monkeypatch.setattr(witnesses, "IN_PROCESS_BYTES", 100_000)
    path = tmp_path / "large-witness.yml"
    path.write_text(LAMPORT + "- entry_type: padding\n  items:\n" + "  - {a: 1, b: two}\n" * 30_000)
    lateness = []
    checked = threading.Event()

    def sleep():
        while not checked.is_set():
            began = time.monotonic()
            time.sleep(0.05)
            lateness.append(time.monotonic() - began - 0.05)

    interval = sys.getswitchinterval()
    sys.setswitchinterval(1000)
    sleeper = threading.Thread(target=sleep, daemon=True)
    try:
        sleeper.start()
        began = time.monotonic()
        assert witnesses.file_passes(str(path), "no-data-race", "false")
        took = time.monotonic() - began
    finally:
        checked.set()
        sleeper.join(5)
        sys.setswitchinterval(interval)

    assert took > 0.3, "the check was too quick to tell"
    assert max(lateness) < 0.25, (took, max(lateness))


def apart(tmp_path, monkeypatch, check=None, seconds=None, memory=None):
    """file_passes of a passing witness of more than IN_PROCESS_BYTES, with
    the program, the time limit or the memory limit of its check replaced."""
    for name, value in (("_CHECK", check), ("CHECK_SECONDS", seconds), ("CHECK_MEMORY_BYTES", memory)):
        if value is not None:
            monkeypatch.setattr(witnesses, name, value)
    path = tmp_path / "large-witness.yml"
    path.write_text(padded(LAMPORT, witnesses.IN_PROCESS_BYTES + 1))
    return witnesses.file_passes(str(path), "no-data-race", "false")


def test_a_check_that_takes_too_long_does_not_pass_and_its_process_is_ended(tmp_path, monkeypatch, capsys):
    pid_file = tmp_path / "check.pid"
    sleep = f"import os, time\nopen({str(pid_file)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n"
    began = time.monotonic()

    assert not apart(tmp_path, monkeypatch, check=sleep, seconds=1)

    assert time.monotonic() - began < 10
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
    assert "large-witness.yml (1048577 bytes) took longer than 1 s: it does not pass\n" in capsys.readouterr().err


@pytest.mark.parametrize("check, message", [
    ("raise SystemExit(3)", "ended with exit code 3 (printed '')"),
    ("print('perhaps')", "ended with exit code 0 (printed 'perhaps')"),
    ("raise MemoryError", "ended with exit code 1 (MemoryError)"),
])
def test_a_check_that_fails_does_not_pass(tmp_path, monkeypatch, capsys, check, message):
    assert not apart(tmp_path, monkeypatch, check=check)
    assert f"{message}: it does not pass" in capsys.readouterr().err


def test_a_check_that_cannot_start_does_not_pass(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "no-python"))

    assert not apart(tmp_path, monkeypatch)
    assert "could not run (FileNotFoundError:" in capsys.readouterr().err


def test_the_check_in_a_process_of_its_own_gets_no_more_than_its_memory(tmp_path, monkeypatch):
    # The same witness passes with the default limit (above); with 1 MB of address space the check cannot run.
    assert not apart(tmp_path, monkeypatch, memory=1 << 20)


# --- the witness table ---------------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
SHIPPED_TABLE = json.loads((ROOT / "conf" / "witnesses.json").read_text())


def test_the_shipped_table_is_the_svcomp27_concurrency_table():
    """conf/witnesses.json gives exactly the C.*.Concurrency cells of SV-COMP
    2027 that conf/README.md, "The witness table", lists."""
    table = witnesses.read_table(str(ROOT / "conf" / "witnesses.json"))
    V, C = witnesses.VIOLATION, witnesses.CORRECTNESS
    highest = (2, 3)

    assert table == witnesses.table()
    assert table.highest == highest
    assert table.formats == {
        ("no-data-race", "false"): witnesses.WitnessFormat(V, (2, 2), highest, True),
        ("unreach-call", "true"): witnesses.WitnessFormat(C, (2, 0), highest, True),
        ("unreach-call", "false"): witnesses.WitnessFormat(V, (2, 0), highest, True),
        ("no-overflow", "true"): witnesses.WitnessFormat(C, (2, 0), highest, True),
        ("no-overflow", "false"): witnesses.WitnessFormat(V, (2, 2), highest, True),
        ("valid-memsafety", "false"): witnesses.WitnessFormat(V, (2, 2), highest, False),
    }
    assert table.subproperty_formats == {
        ("valid-memsafety", "false", "valid-memtrack"): witnesses.WitnessFormat(V, (2, 3), highest, False),
    }


def test_the_strict_table_differs_from_the_shipped_one_in_three_cells_only():
    """conf/witness-modes/strict.json, which WITNESS_MODE=strict packs as
    conf/witnesses.json, is the shipped table with 2.1, as the SV-COMP 2027
    benchmarks page states it, for a true in unreach-call and no-overflow, and
    2.2 for a false in unreach-call."""
    strict = json.loads((ROOT / "conf" / "witness-modes" / "strict.json").read_text())
    expected = copy.deepcopy(SHIPPED_TABLE)
    for prop in ("unreach-call", "no-overflow"):
        expected["properties"][prop]["true"]["minimumVersion"] = "2.1"
    expected["properties"]["unreach-call"]["false"]["minimumVersion"] = "2.2"

    assert strict == expected
    table = witnesses.read_table(str(ROOT / "conf" / "witness-modes" / "strict.json"))
    assert table.formats[("unreach-call", "true")].lowest == (2, 1)


def test_the_conf_readme_shows_the_shipped_table():
    text = (ROOT / "conf" / "README.md").read_text()
    block = re.search(r"## The witness table: `conf/witnesses.json`\n\n.*?```json\n(.*?)```", text, re.DOTALL)

    assert json.loads(block.group(1)) == SHIPPED_TABLE


def table_with(path, value):
    """A deep copy of the shipped table with the value at `path` (a tuple of
    keys) set to `value`, or deleted if `value` is DELETE."""
    data = copy.deepcopy(SHIPPED_TABLE)
    *parents, last = path
    node = data
    for key in parents:
        node = node[key]
    if value is DELETE:
        del node[last]
    else:
        node[last] = value
    return data


DELETE = object()
FALSE_OF = ("properties", "no-data-race", "false")


@pytest.mark.parametrize("path, value, message", [
    (("properties", "no-termination"), {"true": None, "false": None},
     "properties names 'no-termination', which is not one of"),
    (("properties", "no-overflow"), DELETE, "properties has no 'no-overflow'"),
    (("properties", "no-data-race", "true"), DELETE, "properties.no-data-race has no 'true'"),
    (("properties", "no-data-race", "unknown"), None, "properties.no-data-race has the key 'unknown'"),
    ((*FALSE_OF, "minimumVersion"), 2.2, 'properties.no-data-race.false.minimumVersion is 2.2, not a version'),
    ((*FALSE_OF, "minimumVersion"), "2", 'properties.no-data-race.false.minimumVersion is "2", not a version'),
    ((*FALSE_OF, "minimumVersion"), "2.2.1",
     'properties.no-data-race.false.minimumVersion is "2.2.1", not a version'),
    (("highestVersion",), "v2.3", 'highestVersion is "v2.3", not a version'),
    ((*FALSE_OF, "minimumVersion"), "2.4",
     "properties.no-data-race.false.minimumVersion 2.4 is above highestVersion 2.3"),
    ((*FALSE_OF, "minimumVersion"), DELETE, "properties.no-data-race.false has no 'minimumVersion'"),
    ((*FALSE_OF, "required"), DELETE, "properties.no-data-race.false has no 'required'"),
    ((*FALSE_OF, "required"), "yes", 'properties.no-data-race.false.required is "yes", not true or false'),
    ((*FALSE_OF, "maximumVersion"), "2.3", "properties.no-data-race.false has the key 'maximumVersion'"),
    (FALSE_OF, "2.2", "properties.no-data-race.false is not a JSON object"),
    ((*FALSE_OF, "subproperties"), {"valid-memtrack": {"minimumVersion": "2.3"}},
     "properties.no-data-race.false has subproperties, which only properties.valid-memsafety.false can have"),
    (("properties", "valid-memsafety", "false", "subproperties", "valid-memleak"), {"minimumVersion": "2.3"},
     "properties.valid-memsafety.false.subproperties names 'valid-memleak'"),
    (("properties", "valid-memsafety", "false", "subproperties", "valid-memtrack", "required"), False,
     "properties.valid-memsafety.false.subproperties.valid-memtrack has the key 'required'"),
    (("properties", "valid-memsafety", "false", "subproperties", "valid-memtrack", "minimumVersion"), "2.4",
     "properties.valid-memsafety.false.subproperties.valid-memtrack.minimumVersion 2.4 is above "
     "highestVersion 2.3"),
    (("graphml",), "1.0", "the witness table has the key 'graphml'"),
    (("highestVersion",), DELETE, "the witness table has no 'highestVersion'"),
])
def test_a_malformed_table_is_refused(path, value, message):
    with pytest.raises(witnesses.WitnessTableError) as error:
        witnesses.load_table(table_with(path, value))
    assert str(error.value).startswith(message), str(error.value)


def test_a_table_that_is_not_an_object_or_not_json_is_refused(tmp_path):
    with pytest.raises(witnesses.WitnessTableError, match="the witness table is not a JSON object"):
        witnesses.load_table([])
    path = tmp_path / "witnesses.json"
    path.write_text("{")
    with pytest.raises(witnesses.WitnessTableError, match=f"^the witness table {path}: "):
        witnesses.read_table(str(path))
    with pytest.raises(witnesses.WitnessTableError, match="^the witness table .*missing.json: "):
        witnesses.read_table(str(tmp_path / "missing.json"))


def test_a_raised_highest_version_and_another_required_cell_change_the_check(monkeypatch):
    """The check reads the table: with highestVersion 2.4 a 2.4 witness passes,
    and with no-data-race's false not required a witness-less false scores."""
    data = table_with(("highestVersion",), "2.4")
    data["properties"]["no-data-race"]["false"]["required"] = False
    monkeypatch.setattr(witnesses, "table", lambda: witnesses.load_table(data))

    assert witnesses.passes(violation("CHECK( init(main()), LTL(G ! data-race) )", '"2.4"'), "no-data-race", "false")
    assert not witnesses.needs_witness("no-data-race", "false")


# --- run_component returns only a file that passes ----------------------------

class FakeExecution(types.SimpleNamespace):
    """Stands in for execution.py, which needs Linux: execute_run writes
    `files` (name to text) into the run's directory, as a component run
    under RunExecutor leaves its witnesses there, and returns a finished run
    whose output is `output`."""

    def __init__(self, files, output):
        super().__init__(files=files, output=output)

    def container_dir_modes(self, *args):
        return {}

    def task_limit_supported(self):
        return True

    def execute_run(self, cmdline, cwd, environments, group, *, output_dir, **kwargs):
        for name, text in self.files.items():
            Path(output_dir, name).write_text(text)
        run = subprocess.CompletedProcess(cmdline, 0, self.output, "")
        run.termination_reason = run.cpu_time = run.wall_time = run.memory = None
        return run


@pytest.fixture
def fake_execution(monkeypatch):
    """Returns a function that makes run_component run with FakeExecution."""

    def install(files, output):
        fake = FakeExecution(files, output)
        monkeypatch.setitem(sys.modules, "src.cooperace.execution", fake)
        monkeypatch.setattr(src.cooperace, "execution", fake, raising=False)

    return install


def test_the_check_of_a_components_witness_keeps_to_the_runs_budget(make_runner, group, fake_execution, tmp_path,
                                                                    monkeypatch):
    budgets = []
    check = components.passing_witness

    def record(*args, **kwargs):
        budgets.append(kwargs.get("cpu_time_budget"))
        return check(*args, **kwargs)

    monkeypatch.setattr(components, "passing_witness", record)
    runner = make_runner()
    register_stub(runner, "Stub A", make_script(tmp_path / "stub", ""))
    fake_execution({"a-witness.yml": LAMPORT}, "STUB-STATUS: false\n")
    runner.prepare()
    try:
        outcome = runner.run_step(Step("Stub A", "all", run_cpu_time_budget=870), group)
    finally:
        runner.cleanup()

    assert outcome.verdict == "false"
    assert budgets == [870]


@pytest.mark.parametrize("files, status, delivered", [
    ({"a-witness.yml": GRAPHML, "b-witness.yml": LAMPORT, "c-witness.yml": LAMPORT}, "false", "b-witness.yml"),
    ({"witness.graphml": GRAPHML,
      "a-witness.yml": violation("CHECK( init(main()), LTL(G ! data-race) )", '"2.1"'),
      "b-witness.yml": changed(LAMPORT, "entry_type: violation_sequence", "entry_type: invariant_set"),
      "c-witness.yml": violation("CHECK( init(main()), LTL(G ! overflow) )"),
      "d-witness.yml": "not: [yaml"}, "false", None),
    ({"a-witness.yml": LAMPORT}, "true", None),
], ids=["one-passes", "none-passes", "true-of-no-data-race"])
def test_only_a_witness_that_passes_is_returned_and_delivered(
        make_runner, group, fake_execution, tmp_path, monkeypatch, files, status, delivered):
    runner = make_runner()
    register_stub(runner, "Stub A", make_script(tmp_path / "stub", ""))
    fake_execution(files, f"STUB-STATUS: {status}\n")
    runner.prepare()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    try:
        outcome = runner.run_step(Step("Stub A", "all"), group)
        runner.deliver(outcome.witness_files)
        assert outcome.verdict == status
        assert [Path(file).name for file in outcome.witness_files] == ([] if delivered is None else [delivered])
        assert sorted(path.name for path in cwd.iterdir()) == ([] if delivered is None else ["witness.yml"])
        if delivered is not None:
            assert (cwd / "witness.yml").read_text() == files[delivered]
    finally:
        runner.cleanup()


def test_deagle_s_shipped_smoke_test_witness_counts_for_no_verdict_deagle_delivers():
    """Deagle's archive 10.5281/zenodo.24278298 holds the witness.yml of its smoke test (smoketest-24278298.yml,
    an empty invariant_set of format 2.2 for unreach-call). Only what a run writes into the overlay of
    Deagle's directory is collected (test_execution), and the wrapper deletes the file before each run
    of deagle_exe. Should the file still be offered, it counts for no false, and the one verdict it
    passes for is a true of unreach-call. The bracket conf takes no witness of Deagle there; the default
    conf takes Deagle's own witness for it, so there the overlay and the wrapper keep the file out."""
    text = (FIXTURES / "deagle" / "smoketest-24278298.yml").read_text()
    for prop in ("no-data-race", "unreach-call", "no-overflow"):
        assert not witnesses.passes(text, prop, "false")
    for subproperty in ("valid-deref", "valid-free", "valid-memtrack"):
        assert not witnesses.passes(text, "valid-memsafety", "false", subproperty)
    assert [prop for prop in ("no-data-race", "no-overflow", "valid-memsafety")
            if witnesses.passes(text, prop, "true")] == []
    assert witnesses.passes(text, "unreach-call", "true")
    conf = json.loads(BRACKET_CONF.read_text())
    assert [prop for prop, strategy in conf["properties"].items()
            if "Deagle" in strategy["witnesses"] and witnesses.passes(text, prop, "true")] == []
