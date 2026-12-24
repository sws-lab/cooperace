# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

"""The script cooperace-run, with a stand-in for runexec."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "cooperace-run"

# Writes the run's output and report as runexec does, and $WITNESS, if it is not empty, as the run's witness.
RUNEXEC = """#!/usr/bin/env bash
while [ "$1" != -- ]; do
  case "$1" in
    --output) output="$2" ;;
    --output-directory) files="$2" ;;
  esac
  shift
done
printf 'cooperace\\n\\n\\n---\\n\\n\\nCoOpeRace verdict: unknown\\n' > "${output}"
if [ -n "${WITNESS}" ]; then mkdir "${files}" && printf '%s' "${WITNESS}" > "${files}/witness.yml"; fi
echo returnvalue=0
"""


@pytest.mark.skipif(sys.platform == "darwin", reason="cooperace-run is for Linux")
@pytest.mark.parametrize("witness", ["of this run", ""])
def test_the_witness_of_an_earlier_run_is_removed(tmp_path, witness):
    runexec = tmp_path / "runexec"
    runexec.write_text(RUNEXEC)
    runexec.chmod(0o755)
    script = tmp_path / "cooperace-run"
    script.write_text(SCRIPT.read_text().replace("/usr/bin/runexec", str(runexec)))
    work = tmp_path / "work"
    work.mkdir()
    for name in ("witness.yml", "witness.graphml", "witness-notes.txt"):
        (work / name).write_text("of an earlier run")

    run = subprocess.run(["bash", str(script), "--prop", "no-data-race.prp", "task.i"], cwd=work,
                         env={**os.environ, "WITNESS": witness}, capture_output=True, text=True)

    assert (run.returncode, run.stdout) == (0, "CoOpeRace verdict: unknown\n"), run.stderr
    files = {path.name: path.read_text() for path in work.iterdir()}
    assert files == {"witness-notes.txt": "of an earlier run", **({"witness.yml": witness} if witness else {})}
