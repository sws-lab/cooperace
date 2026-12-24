#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

# Builds dist/cooperace.zip, the SV-COMP archive, from the commit HEAD of the
# repository this script is in; it can be run from any directory.
#
#   FMTOOLS_VERSION=svcomp27 scripts/svcomp-dist.sh
#
# The archive holds:
#   - as committed: cooperace, src/, conf/, lib/, docs/, README.md, LICENSE,
#     THIRD-PARTY-SOURCES.md, tools.txt, tools-options.json and
#     tools-checkers.txt, and the texts of the GPL in LICENSES/;
#   - smoketest.sh with the property file and the task it runs on, and the files
#     of WitnessLint's self-test (tests/witnesslint/);
#   - the components that tools.txt names and the checkers that
#     tools-checkers.txt names (WitnessLint), copied from tools/<name>/, where
#     scripts/download-tools.py installs them, with their record .doi;
#   - VERSION: the fm-tools version name (FMTOOLS_VERSION, or the first
#     argument) and `git describe --always --dirty`, which `cooperace --version`
#     prints.
#
# conf/svcomp27.json, the conf ./cooperace runs by default, is the one submitted
# to SV-COMP 2027, and tools.txt names the components it runs. The environment
# variables WITNESS_MODE and CONF_VARIANT replace some of these files.
#
# The script refuses to run while tracked files have uncommitted changes.
# ALLOW_DIRTY=1 overrides that for development: the archive is then made from
# the tracked files as they are in the working tree, and its VERSION ends in
# "-dirty". Never submit such an archive.
#
# WITNESS_MODE selects the witness table that the archive has as
# conf/witnesses.json (conf/README.md, "The witness table"). "default" (or
# unset) keeps conf/witnesses.json, which accepts witnesses of format 2.0 for
# both verdicts in unreach-call and for `true` in no-overflow. "strict" packs
# conf/witness-modes/strict.json in its place, which requires the later formats
# there that the SV-COMP 2027 benchmarks page states, and ends VERSION with
# "witnesses-strict".
#
# CONF_VARIANT=NAME packs conf/svcomp27-NAME.json as conf/svcomp27.json. Each
# component of tools-pool.txt that this conf runs and tools.txt lacks is packed
# too and added to the archive's tools.txt; tools/ must hold it at the DOI of
# tools-pool.txt (scripts/download-tools.py --pool). VERSION ends with
# "conf-NAME". Unset or "default" keeps conf/svcomp27.json.
#
# The packed conf must be a submission conf (scripts/sv-comp/submission-conf.py:
# every property in the first-verdict mode without vetoWindows, every component
# with a limit of its own), so a variant in the bracket mode is refused.
# ALLOW_BRACKET_CONF=1 builds such an archive, for comparison; its VERSION ends
# in "bracket-conf". Never submit such an archive.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

FMTOOLS_VERSION="${1:-${FMTOOLS_VERSION:-fmtools-version-unset}}"
WITNESS_MODE="${WITNESS_MODE:-default}"
case "${WITNESS_MODE}" in
  default|strict) ;;
  *) echo "WITNESS_MODE must be default or strict, not ${WITNESS_MODE}" >&2; exit 1 ;;
esac
DIST="${ROOT}/dist/cooperace"
CONF_VARIANT="${CONF_VARIANT:-default}"
case "${CONF_VARIANT}" in
  default) ;;
  *[!a-z0-9-]*|'') echo "CONF_VARIANT must be default or the NAME of a conf/svcomp27-NAME.json, not ${CONF_VARIANT}" >&2; exit 1 ;;
esac

TREE=HEAD
if ! git diff --quiet HEAD --; then
  if [ "${ALLOW_DIRTY:-}" != 1 ]; then
    echo "Refusing to build: tracked files have uncommitted changes:" >&2
    git status --short --untracked-files=no >&2
    echo "Commit them, or set ALLOW_DIRTY=1 for a development archive." >&2
    exit 1
  fi
  echo "!!!!!!!! ALLOW_DIRTY=1: this archive holds uncommitted changes. DO NOT SUBMIT IT. !!!!!!!!" >&2
  TREE="$(git stash create)"
fi
DESCRIBE="$(git describe --always --dirty)"

rm -rf "${DIST}"
mkdir -p "${DIST}/tools"

git archive "${TREE}" cooperace src conf lib LICENSE LICENSES/GPL-2.0-only.txt \
  README.md docs THIRD-PARTY-SOURCES.md tools.txt tools-options.json tools-checkers.txt \
  tests/properties/no-data-race.prp tests/no-data-race/00-sanity_09-include.i \
  tests/witnesslint/program.c tests/witnesslint/valid.witness.yml tests/witnesslint/invalid.witness.yml \
  | tar -x -C "${DIST}"
# No file of the repository is under GPL-3.0, so REUSE does not allow its text in LICENSES/.
git show "${TREE}:scripts/sv-comp/LICENSES/GPL-3.0-or-later.txt" > "${DIST}/LICENSES/GPL-3.0-or-later.txt"
git show "${TREE}:scripts/sv-comp/smoketest.sh" > "${DIST}/smoketest.sh"
chmod +x "${DIST}/smoketest.sh"

if [ "${CONF_VARIANT}" != default ]; then
  VARIANT_CONF="${DIST}/conf/svcomp27-${CONF_VARIANT}.json"
  if [ ! -f "${VARIANT_CONF}" ]; then
    echo "CONF_VARIANT=${CONF_VARIANT}: conf/svcomp27-${CONF_VARIANT}.json is not in the commit." >&2
    exit 1
  fi
  cp "${VARIANT_CONF}" "${DIST}/conf/svcomp27.json"
  # The components of tools-pool.txt that the variant's conf runs and tools.txt
  # lacks, as "<name>: <doi>" lines, by the registry of the archive's own code.
  git show "${TREE}:tools-pool.txt" > "${DIST}/.tools-pool.txt"
  # -B: importing the archive's own code must not leave __pycache__ in it
  python3 -B - "${DIST}" "${DIST}/conf/svcomp27.json" "${DIST}/.tools-pool.txt" >> "${DIST}/tools.txt" <<'PY'
import json
import sys

sys.path.insert(0, sys.argv[1])
from src.cooperace import config
from src.cooperace.components import REGISTRY

def lock(path):
    entries = {}
    for line in open(path):
        line = line.split("#", 1)[0].strip()
        if line:
            name, _, doi = (part.strip() for part in line.partition(":"))
            entries[name] = doi
    return entries

archive, pool = lock(sys.argv[1] + "/tools.txt"), lock(sys.argv[3])
strategies = config.load_strategies(json.load(open(sys.argv[2])), REGISTRY)
needed = sorted({REGISTRY[name].directory for strategy in strategies.values() for name in strategy.tools})
for directory in needed:
    if directory in archive:
        continue
    if directory not in pool:
        sys.exit(f"the conf runs {directory}, which neither tools.txt nor tools-pool.txt names")
    print(f"{directory}: {pool[directory]}")
PY
  rm -f "${DIST}/.tools-pool.txt"
  echo "CONF_VARIANT=${CONF_VARIANT}: conf/svcomp27-${CONF_VARIANT}.json packed as conf/svcomp27.json; tools.txt:" >&2
  cat "${DIST}/tools.txt" >&2
fi

# The packed conf must be a submission conf, unless ALLOW_BRACKET_CONF=1.
BRACKET_CONF=0
CONF_CHECK=0
python3 -B scripts/sv-comp/submission-conf.py "${DIST}" || CONF_CHECK=$?
if [ "${CONF_CHECK}" != 0 ]; then
  if [ "${CONF_CHECK}" != 1 ]; then
    echo "Refusing to build: the packed conf/svcomp27.json cannot be checked (above)." >&2
    exit 1
  fi
  if [ "${ALLOW_BRACKET_CONF:-}" != 1 ]; then
    echo "Refusing to build: the packed conf/svcomp27.json is no submission conf (above)." >&2
    echo "ALLOW_BRACKET_CONF=1 builds it anyway, for an archive that is not submitted." >&2
    exit 1
  fi
  BRACKET_CONF=1
  echo "!!!!!!!! ALLOW_BRACKET_CONF=1: this archive runs a conf of the bracket mode. DO NOT SUBMIT IT. !!!!!!!!" >&2
fi

# tools.txt, the lock file of the components, has one "<name>: <doi>" line per
# component. tools/ must hold exactly those DOIs, as download-tools.py records,
# and tools-options.json the options of those DOIs.
python3 scripts/download-tools.py --check
while IFS=: read -r name doi; do
  name="${name//[[:space:]]/}"
  doi="${doi//[[:space:]]/}"
  case "${name}" in ''|'#'*) continue ;; esac
  if [ ! -d "tools/${name}" ]; then
    echo "tools.txt names ${name}, but tools/${name} does not exist. Run scripts/download-tools.py." >&2
    exit 1
  fi
  # download-tools.py --check covers tools.txt; a component a variant adds is checked here
  if [ "$(cat "tools/${name}/.doi" 2>/dev/null)" != "${doi}" ]; then
    echo "tools/${name} is not installed from ${doi}. Run scripts/download-tools.py --pool." >&2
    exit 1
  fi
  cp -a "tools/${name}" "${DIST}/tools/${name}"
done < "${DIST}/tools.txt"
# The checkers of tools-checkers.txt (WitnessLint), which download-tools.py --check has checked too.
while IFS=: read -r name _; do
  name="${name//[[:space:]]/}"
  case "${name}" in ''|'#'*) continue ;; esac
  if [ ! -d "tools/${name}" ]; then
    echo "tools-checkers.txt names ${name}, but tools/${name} does not exist. Run scripts/download-tools.py." >&2
    exit 1
  fi
  cp -a "tools/${name}" "${DIST}/tools/${name}"
done < "${DIST}/tools-checkers.txt"

VERSION_TEXT="${FMTOOLS_VERSION} ${DESCRIBE}"
if [ "${CONF_VARIANT}" != default ]; then
  VERSION_TEXT="${VERSION_TEXT} conf-${CONF_VARIANT}"
fi
if [ "${BRACKET_CONF}" = 1 ]; then
  VERSION_TEXT="${VERSION_TEXT} bracket-conf"
fi
if [ "${WITNESS_MODE}" = strict ]; then
  cp "${DIST}/conf/witness-modes/strict.json" "${DIST}/conf/witnesses.json"
  VERSION_TEXT="${VERSION_TEXT} witnesses-strict"
fi
echo "${VERSION_TEXT}" > "${DIST}/VERSION"
find "${DIST}" -name '.DS_Store' -delete
# CoOpeRace's own part of the archive holds the committed files only: no byte
# code that a Python run on the build machine left behind.
STRAY="$(find "${DIST}" -path "${DIST}/tools" -prune -o \( -name __pycache__ -o -name '*.pyc' \) -print)"
if [ -n "${STRAY}" ]; then
  echo "Refusing to build: ${DIST} holds byte code:" >&2
  echo "${STRAY}" >&2
  exit 1
fi

# The same commit gives the same zip: every file gets the commit's time, and
# the entries are sorted.
EPOCH="$(git log -1 --format=%ct "${TREE}")"
# `touch -d @EPOCH` is GNU-only, so the time is passed as `touch -t` local time,
# formatted with GNU `date -d @` or, on macOS, BSD `date -r`.
STAMP="$(date -d "@${EPOCH}" +%Y%m%d%H%M.%S 2>/dev/null || date -r "${EPOCH}" +%Y%m%d%H%M.%S)"
find "${DIST}" -exec touch -h -t "${STAMP}" {} +
(
  cd "${DIST}/.."
  rm -f cooperace.zip
  find cooperace -print | LC_ALL=C sort | TZ=UTC zip -X -q -@ cooperace.zip
)
echo "Built ${ROOT}/dist/cooperace.zip: $(cat "${DIST}/VERSION")"
