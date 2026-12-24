#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

# The smoke test of the SV-COMP archive. fm-tools' CI runs it in the root of the
# unpacked archive, as the user root, for whom BenchExec can make each
# component's container without runexec.
#
# It runs CoOpeRace on a task with a data race and fails unless
#   - the last line of the output, which BenchExec's tool-info module reads, is
#     exactly "CoOpeRace verdict: false(no-data-race)", and
#   - a witness is written to the working directory: a well-formed
#     witness.graphml, or a witness.yml that parses as YAML.

set -euo pipefail

PROPERTY="tests/properties/no-data-race.prp"
TASK="tests/no-data-race/00-sanity_09-include.i"
EXPECTED="CoOpeRace verdict: false(no-data-race)"

echo "== CoOpeRace version =="
./cooperace --version

echo
echo "== Running smoke test scenario =="
rm -f witness.graphml witness.yml
STATUS=0
OUTPUT="$(./cooperace --prop "${PROPERTY}" "${TASK}")" || STATUS=$?
echo "${OUTPUT}"

if [ "${STATUS}" -ne 0 ]; then
  echo "Smoke test failed: cooperace exited with status ${STATUS}." >&2
  exit 1
fi

LAST_LINE="$(tail -n 1 <<< "${OUTPUT}")"
if [ "${LAST_LINE}" != "${EXPECTED}" ]; then
  echo "Smoke test failed: the last line of the output is '${LAST_LINE}', expected '${EXPECTED}'." >&2
  exit 1
fi

if [ -s witness.graphml ]; then
  if ! python3 -c 'import sys, xml.dom.minidom; xml.dom.minidom.parse(sys.argv[1])' witness.graphml; then
    echo "Smoke test failed: witness.graphml is not well-formed XML." >&2
    exit 1
  fi
elif [ -s witness.yml ]; then
  if ! python3 -c 'import sys, yaml; yaml.safe_load(open(sys.argv[1]))' witness.yml; then
    echo "Smoke test failed: witness.yml is not well-formed YAML." >&2
    exit 1
  fi
else
  echo "Smoke test failed: neither witness.graphml nor witness.yml was written." >&2
  exit 1
fi

echo "== SMOKETEST SUCCESSFUL! =="
