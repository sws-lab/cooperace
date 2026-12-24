# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

"""cli.run and strategy.execute end to end with stub components: shell scripts
run through the real run_component, execution.execute_run and
component_status in BenchExec's container (the fixture `container`), and the
stop on a signal in a separate process.

A "sequential" conf here runs its stubs one_after_another, a "parallel" one
side_by_side (support.py). A stub whose verdict needs a witness writes one
with write_witness."""
import os
import shlex
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest
from support import (
    PASSING_WITNESS,
    data_race_conf,
    make_script,
    one_after_another,
    register_stub,
    side_by_side,
    write_witness,
)

from src.cooperace import cli
from src.cooperace.components import ComponentRunner
from src.cooperace.processes import ComponentGroup
from src.cooperace.witnesses import subproperty_of, witness_format

ROOT = Path(__file__).resolve().parents[2]
SUPPORT_DIR = Path(__file__).resolve().parent
OLD = 946684800  # 2000-01-01, seconds since the epoch


@pytest.fixture
def run_dir(tmp_path, monkeypatch, container):
    """The working directory of the run, where witnesses are delivered."""
    directory = tmp_path / "cwd"
    directory.mkdir()
    monkeypatch.chdir(directory)
    return directory


class Run:
    """A ComponentRunner `runner` and a conf `conf` for it, run by execute with
    cli.run in the ComponentGroup `group`."""

    def __init__(self, runner, conf):
        self.runner = runner
        self.conf = conf
        self.group = ComponentGroup()

    def execute(self):
        return cli.run(self.conf, self.runner, self.group)


def stubbed_run(make_runner, tmp_path, run_type, **stubs):
    """A Run whose conf runs the stub components in `stubs` (name to
    script body, in the order given, each trusted for both verdicts),
    registered with register_stub, one_after_another for `run_type`
    "sequential" and side_by_side for "parallel". Returns it with the
    directory of each stub's script."""
    names = {key.replace("_", " "): body for key, body in stubs.items()}
    strategy = (one_after_another if run_type == "sequential" else side_by_side)(*names)
    run = Run(make_runner(), data_race_conf(strategy))
    directories = {}
    for name, body in names.items():
        directories[name] = tmp_path / "stubs" / name.replace(" ", "_")
        register_stub(run.runner, name, make_script(directories[name], body))
    return run, directories


def lines_of(captured):
    """The lines of the captured standard output without the lines "Tool
    name: X Measured: ...", whose values depend on the machine;
    test_the_block_of_a_started_run_ends_with_its_measurements checks them."""
    return [line for line in captured.out.splitlines()
            if not (line.startswith("Tool name: ") and " Measured: " in line)]


def test_the_block_of_a_started_run_ends_with_its_measurements(make_runner, tmp_path, run_dir, capsys):
    run, _ = stubbed_run(make_runner, tmp_path, "sequential", Stub_A='echo "STUB-STATUS: true"\n')

    run.execute()
    lines = capsys.readouterr().out.splitlines()

    result = lines.index("Tool name: Stub A Result: true")
    assert lines[result + 1].startswith("Tool name: Stub A Measured: cputime=")
    assert lines[result + 1].endswith(" terminationreason=none")


def test_a_violation_of_another_property_is_printed_as_the_status_and_is_no_verdict(
        make_runner, tmp_path, run_dir, capsys):
    run, _ = stubbed_run(
        make_runner, tmp_path, "sequential",
        Stub_A='echo "STUB-STATUS: false(unreach-call)"\n',
        Stub_B=write_witness("no-data-race", "false") + 'echo "STUB-STATUS: false(no-data-race)"\n',
    )

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "false(no-data-race)"
    assert "Tool name: Stub A Status: false(unreach-call) Exit code: 0" in lines
    assert "Tool name: Stub A Result: unknown" in lines
    assert "CoOpeRace result from: Stub B" in lines


def test_sequence_prints_the_protocol_lines_and_returns_the_first_verdict(
        make_runner, tmp_path, run_dir, capsys):
    run, _ = stubbed_run(
        make_runner, tmp_path, "sequential",
        Stub_A='echo "log of A"\necho "STUB-STATUS: unknown"\n',
        Stub_B='echo "log of B"\necho "STUB-STATUS: true"\n',
        Stub_C='echo "never runs"\necho "STUB-STATUS: true"\n',
    )

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "true"
    start = lines.index("---Stub A logs---")
    assert lines[start - 1] == "Task limit of Stub A: 1024 tasks"
    assert lines[start:start + 11] == [
        "---Stub A logs---",
        "log of A",
        "STUB-STATUS: unknown",
        "---end of Stub A logs---",
        "Tool name: Stub A Status: unknown Exit code: 0",
        "Tool name: Stub A Result: unknown",
        "Task limit of Stub B: 1024 tasks",
        "---Stub B logs---",
        "log of B",
        "STUB-STATUS: true",
        "---end of Stub B logs---",
    ]
    assert lines[start + 11:] == [
        "Tool name: Stub B Status: true Exit code: 0",
        "Tool name: Stub B Result: true",
        "CoOpeRace answer: Stub B true, bracket 2",
        "CoOpeRace result from: Stub B",
    ]
    assert not any("Stub C" in line for line in lines)


def test_exit_code_and_signal_appear_in_status_lines(make_runner, tmp_path, run_dir, capsys):
    run, _ = stubbed_run(
        make_runner, tmp_path, "sequential",
        Stub_A='echo "STUB-STATUS: ERROR"\nexit 3\n',
        Stub_B='kill -TERM $$\nsleep 5\n',
        Stub_C=write_witness("no-data-race", "false") + 'echo "STUB-STATUS: false"\n',
    )

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "false(no-data-race)"
    assert "Tool name: Stub A Status: ERROR (3) Exit code: 3" in lines
    assert "Tool name: Stub A Result: unknown" in lines
    assert "Tool name: Stub B Status: KILLED Exit code: signal 15" in lines
    assert "Tool name: Stub B Result: unknown" in lines
    assert "Tool name: Stub C Status: false Exit code: 0" in lines
    assert "Tool name: Stub C Result: false" in lines


def test_a_verdict_without_an_entry_is_printed_and_ignored(make_runner, tmp_path, run_dir, capsys):
    run, _ = stubbed_run(make_runner, tmp_path, "sequential",
                           Stub_A=write_witness("no-data-race", "false") + 'echo "STUB-STATUS: false"\n')
    run.conf["properties"]["no-data-race"]["answers"] = [["Stub A:true"]]

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "unknown"
    assert "Tool name: Stub A Status: false Exit code: 0" in lines
    assert "Tool name: Stub A Result: false" in lines
    assert "CoOpeRace answer: Stub A false, which has no entry in answers: ignored" in lines
    assert sorted(path.name for path in run_dir.iterdir()) == []


def test_the_witness_of_the_returned_component_is_delivered_to_the_working_directory(
        make_runner, tmp_path, run_dir):
    run, directories = stubbed_run(
        make_runner, tmp_path, "sequential",
        Stub_A=f'cp {shlex.quote(str(PASSING_WITNESS))} witness.yml\necho "STUB-STATUS: unknown"\n',
        Stub_B='echo "<graphml new/>" > run-witness.graphml\necho "- entry" > other-witness.yml\n'
               f'cp {shlex.quote(str(PASSING_WITNESS))} run-witness.yml\necho "STUB-STATUS: false"\n',
    )
    # A file of an earlier run in the component's directory.
    old = directories["Stub B"] / "old-witness.graphml"
    old.write_text("old")
    os.utime(old, (OLD, OLD))
    # A witness of an earlier CoOpeRace run in the working directory.
    (run_dir / "witness.yml").write_text("from an earlier run")

    verdict = run.execute()

    assert verdict == "false(no-data-race)"
    # Only the file that passes the check is delivered, as witness.yml.
    assert sorted(path.name for path in run_dir.iterdir()) == ["witness.yml"]
    assert (run_dir / "witness.yml").read_text() == PASSING_WITNESS.read_text()
    assert old.read_text() == "old"
    # The files were written into the overlay, not the component's directory.
    assert not (directories["Stub B"] / "run-witness.graphml").exists()
    assert not (directories["Stub B"] / "run-witness.yml").exists()
    # Stub A's witness, written during the run but not returned, is not delivered.
    assert not (directories["Stub A"] / "witness.yml").exists()


def test_a_stale_witness_in_the_working_directory_is_removed_when_there_is_no_verdict(
        make_runner, tmp_path, run_dir):
    run, _ = stubbed_run(make_runner, tmp_path, "sequential",
                           Stub_A='echo "STUB-STATUS: unknown"\n')
    (run_dir / "witness.graphml").write_text("from an earlier run")

    assert run.execute() == "unknown"
    assert not (run_dir / "witness.graphml").exists()


def test_parallel_winner_is_returned_and_the_loser_is_reported_as_stopped(
        make_runner, tmp_path, run_dir, capsys):
    run, _ = stubbed_run(
        make_runner, tmp_path, "parallel",
        Stub_Fast='sleep 0.5\necho "STUB-STATUS: true"\n',
        Stub_Slow='echo "slow started"\nexec sleep 60\n',
    )

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "true"
    assert "Tool name: Stub Fast Result: true" in lines
    assert "Tool name: Stub Slow Status: stopped by CoOpeRace Exit code: signal 9" in lines
    assert not any(line.startswith("Tool name: Stub Slow Result:") for line in lines)


def test_the_work_directory_is_removed_and_no_component_is_left(
        make_runner, tmp_path, run_dir):
    run, _ = stubbed_run(make_runner, tmp_path, "sequential",
                           Stub_A='echo "STUB-STATUS: true"\n')

    run.execute()

    assert not os.path.exists(run.runner.work_dir)
    assert run.group.processes == set()


def test_a_conf_in_the_tree_format_is_refused_before_anything_runs(make_runner, capsys):
    run = Run(make_runner(), {"runType": "interleaved", "tools": []})

    with pytest.raises(cli.SetupError, match="the conf has 'runType', a key of the conf format of SV-COMP 2026"):
        run.execute()

    assert capsys.readouterr().out == ""
    assert run.runner.work_dir is None


def test_an_exception_while_the_strategy_runs_stops_the_components_and_propagates(
        make_runner, tmp_path, run_dir, capsys):
    """The contract for a failure of CoOpeRace's own, here a witness that
    cannot be delivered: execute stops every component, removes the work
    directory and propagates the exception, so that the command line ends
    without a verdict line, which BenchExec reads as ERROR (no result).
    docs/running.md, "Known limits", states it for a failed delivery, a work
    directory that cannot be made and a failed container check."""
    run, _ = stubbed_run(make_runner, tmp_path, "sequential",
                         Stub_A='echo "STUB-STATUS: true"\n')

    def deliver(witness_files):
        raise RuntimeError("cannot deliver")

    run.runner.deliver = deliver

    with pytest.raises(RuntimeError, match="cannot deliver"):
        run.execute()

    out = capsys.readouterr().out
    assert "Error, something went wrong" not in out
    assert "CoOpeRace result from" not in out
    assert not os.path.exists(run.runner.work_dir)
    assert run.group.processes == set()


def test_execute_restores_the_signal_handlers(make_runner, tmp_path, run_dir):
    run, _ = stubbed_run(make_runner, tmp_path, "sequential",
                           Stub_A='echo "STUB-STATUS: true"\n')
    before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}

    run.execute()

    assert {s: signal.getsignal(s) for s in before} == before


# --- the result per property ---------------------------------------------------

@pytest.mark.parametrize("property_name, statuses, expected", [
    ("no-data-race", ["false(no-data-race)"], "false(no-data-race)"),
    ("no-data-race", ["false"], "false(no-data-race)"),
    ("no-data-race", ["true"], "true"),
    ("no-data-race", ["false(unreach-call)", "false(valid-deref)"], "unknown"),
    ("unreach-call", ["false(unreach-call)"], "false(unreach-call)"),
    ("unreach-call", ["false"], "false(unreach-call)"),
    ("unreach-call", ["false(no-data-race)", "true"], "true"),
    ("no-overflow", ["false(no-overflow)"], "false(no-overflow)"),
    ("no-overflow", ["false"], "false(no-overflow)"),
    ("no-overflow", ["false(unreach-call)", "unknown"], "unknown"),
    ("valid-memsafety", ["false(valid-deref)"], "false(valid-deref)"),
    ("valid-memsafety", ["false(valid-free)"], "false(valid-free)"),
    ("valid-memsafety", ["false(valid-memtrack)"], "false(valid-memtrack)"),
    ("valid-memsafety", ["false", "false(valid-memcleanup)", "false(valid-free)"], "false(valid-free)"),
    ("valid-memsafety", ["true"], "true"),
], ids=lambda value: ",".join(value) if isinstance(value, list) else value)
def test_run_returns_the_result_of_the_accepted_status_for_the_property(
        tmp_path, run_dir, capsys, property_name, statuses, expected):
    # The last stub gives the verdict, with the witness it needs or can deliver
    runner = ComponentRunner("/dev/null", "/dev/null", "ILP32", property_name=property_name)
    names = [f"Stub {index}" for index in range(len(statuses))]
    for name, status in zip(names, statuses, strict=True):
        body = f'echo "STUB-STATUS: {status}"\n'
        verdict = expected.partition("(")[0]
        if name == names[-1] and witness_format(property_name, verdict) is not None:
            body = write_witness(property_name, verdict, subproperty_of(expected)) + body
        register_stub(runner, name, make_script(tmp_path / "stubs" / name.replace(" ", "_"), body))
    result = cli.run({"properties": {property_name: one_after_another(*names)}}, runner)
    lines = lines_of(capsys.readouterr())

    assert result == expected
    #A component's own Result line keeps the verdict, without the property
    results = [line.split(" Result: ")[1] for line in lines if line.startswith("Tool name: ") and " Result: " in line]
    assert len(results) == len(statuses)
    assert set(results) <= {"true", "false", "unknown"}
    if expected == "unknown":
        assert not any(line.startswith("CoOpeRace result from:") for line in lines)
    else:
        assert lines[-1] == f"CoOpeRace result from: {names[-1]}"


@pytest.mark.parametrize("property_name, status", [("no-data-race", "false"), ("unreach-call", "true"),
                                                    ("unreach-call", "false(unreach-call)")])
def test_a_verdict_without_the_witness_it_needs_is_unknown(tmp_path, run_dir, capsys, property_name, status):
    runner = ComponentRunner("/dev/null", "/dev/null", "ILP32", property_name=property_name)
    register_stub(runner, "Stub A", make_script(tmp_path / "stubs" / "A", f'echo "STUB-STATUS: {status}"\n'))

    result = cli.run({"properties": {property_name: one_after_another("Stub A")}}, runner)
    lines = lines_of(capsys.readouterr())

    assert result == "unknown"
    verdict = status.partition("(")[0]
    assert (f"CoOpeRace: the verdict {verdict} of bracket 1 needs a witness, and no component with an entry for "
            f"{verdict} wrote one that passes the check: the result is unknown") in lines
    assert sorted(path.name for path in run_dir.iterdir()) == []


# --- per-component limits ----------------------------------------------------

# A stub that runs until a signal ends it.
BUSY_STUB = f"exec {shlex.quote(sys.executable)} -c 'while True: pass'\n"
# A stub that allocates 1 GiB.
ALLOCATING_STUB = f"exec {shlex.quote(sys.executable)} -c 'bytearray(2**30)'\n"


def limited_run(make_runner, tmp_path, property_name, limits):
    """A Run of the stubs "Stub A" (BUSY_STUB or ALLOCATING_STUB, by the key of
    `limits`) and "Stub B" (answers true, with a correctness witness where
    one counts) in sequence, with the limits
    `limits` (a conf's "cpuTimeLimits" or "memoryLimits" for Stub A), for a
    runner of the property `property_name`, in a conf whose only strategy is
    for `property_name`."""
    runner = ComponentRunner("/dev/null", "/dev/null", "ILP32", property_name=property_name)
    body = BUSY_STUB if "cpuTimeLimits" in limits else ALLOCATING_STUB
    register_stub(runner, "Stub A", make_script(tmp_path / "stubs" / "A", body))
    body = 'echo "STUB-STATUS: true"\n'
    if witness_format(property_name, "true") is not None:
        body = write_witness(property_name, "true") + body
    register_stub(runner, "Stub B", make_script(tmp_path / "stubs" / "B", body))
    return Run(runner, {"properties": {property_name: one_after_another("Stub A", "Stub B", **limits)}})


@pytest.mark.parametrize("property_name", ["no-data-race", "valid-memsafety"])
def test_a_component_stopped_at_its_cpu_time_limit_leaves_cooperace_to_run_the_next(
        make_runner, tmp_path, run_dir, capsys, property_name):
    run = limited_run(make_runner, tmp_path, property_name, {"cpuTimeLimits": {"Stub A": 1}})

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "true"
    assert "CPU-time limit of Stub A: 1 s" in lines
    assert "Tool name: Stub A Status: TIMEOUT Exit code: signal 9" in lines
    assert "Tool name: Stub A Result: unknown" in lines
    assert not any(line.startswith("CPU-time limit of Stub B") for line in lines)
    assert lines[-1] == "CoOpeRace result from: Stub B"


def test_a_component_stopped_at_its_memory_limit_leaves_cooperace_to_run_the_next(
        make_runner, tmp_path, run_dir, capsys):
    limit = 256 * 2**20
    run = limited_run(make_runner, tmp_path, "unreach-call", {"memoryLimits": {"Stub A": limit}})

    verdict = run.execute()
    lines = lines_of(capsys.readouterr())

    assert verdict == "true"
    assert f"Memory limit of Stub A: {limit} bytes" in lines
    assert "Tool name: Stub A Status: OUT OF MEMORY Exit code: signal 9" in lines
    assert lines[-1] == "CoOpeRace result from: Stub B"


# --- a signal while components run ------------------------------------------

DRIVER = textwrap.dedent('''
    """Runs CoOpeRace on two stub components in parallel, as execute() does
    under BenchExec, and prints the verdict if it gets to return one."""
    import os
    import sys
    from pathlib import Path

    root, support_dir, stub_dir, run_dir = sys.argv[1:5]
    sys.path[:0] = [root, support_dir]
    from src.cooperace import cli
    from src.cooperace.components import ComponentRunner
    from support import register_stub

    os.chdir(run_dir)
    conf = {"properties": {"no-data-race": {"phases": [["Stub A", "Stub B"]], "answers": [["Stub A"], ["Stub B"]],
                                            "witnesses": []}}}
    run = ComponentRunner("/dev/null", "/dev/null", "ILP32")
    for letter in "AB":
        register_stub(run, f"Stub {letter}", Path(stub_dir) / letter / "stub.sh")
    print("verdict:", cli.run(conf, run), flush=True)
''')

# Starts a child that would write the file `escaped` beside the script after
# 3 s, writes `started` there, then replaces the shell by sleep.
SLEEPING_STUB = ('dir="$(dirname "$0")"\n(sleep 3; touch "$dir/escaped") &\n'
                 'touch "$dir/started"\necho "stub started"\nexec sleep 60\n')


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_stop_signal_ends_cooperace_and_every_component(tmp_path, container, signum):
    stub_dir, run_dir = tmp_path / "stubs", tmp_path / "cwd"
    run_dir.mkdir()
    for letter in "AB":
        make_script(stub_dir / letter, SLEEPING_STUB)
    driver_file = tmp_path / "driver.py"
    driver_file.write_text(DRIVER)

    driver = subprocess.Popen(
        [sys.executable, str(driver_file), str(ROOT), str(SUPPORT_DIR),
         str(stub_dir), str(run_dir)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True)
    try:
        # A stub's files reach its directory only through the overlay, so
        # nothing outside shows that it started: the stubs get 2 s.
        time.sleep(2)
        os.kill(driver.pid, signum)
        output, _ = driver.communicate(timeout=30)
    finally:
        if driver.poll() is None:
            os.killpg(driver.pid, signal.SIGKILL)
            driver.wait()

    lines = output.splitlines()
    assert driver.returncode == -signum, output
    assert f"CoOpeRace stopped by signal {signum}" in lines
    for letter in "AB":
        assert (f"Tool name: Stub {letter} Status: stopped by CoOpeRace "
                "Exit code: signal 9") in lines
        assert f"Tool name: Stub {letter} Result: unknown" not in lines
    assert not any(line.startswith("verdict:") for line in lines)
    # The children of the stubs were ended with them
    time.sleep(3.5)
    assert not any((stub_dir / letter / "escaped").exists() for letter in "AB")
