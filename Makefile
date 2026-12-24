# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

SVCOMP_DOCKERFILE := scripts/sv-comp/Dockerfile
DOCKER := DOCKER_BUILDKIT=1 DOCKER_DEFAULT_PLATFORM=linux/amd64 docker
SVCOMP_CI_IMAGE := cooperace-smoketest
SVCOMP_COMPETITION_IMAGE := cooperace-smoketest-competition
SVCOMP_YEAR := 2027
# CoOpeRace's fm-tools entry, a path or a URL. Without it,
# scripts/sv-comp/fmtools-entry.py reads the file on fm-tools' main branch.
FMTOOLS_ENTRY ?=
# The witness table packed as conf/witnesses.json: default or strict
# (scripts/svcomp-dist.sh, conf/README.md "The witness table").
WITNESS_MODE ?= default
export WITNESS_MODE
# NAME packs conf/svcomp27-NAME.json as conf/svcomp27.json, with the components
# of tools-pool.txt that it runs (scripts/svcomp-dist.sh). The fm-tools entry
# (FMTOOLS_ENTRY) must then list those components' required packages too.
CONF_VARIANT ?=
export CONF_VARIANT
# 1 accepts a conf of the bracket mode, for an archive that is not submitted.
# Without it, the packed conf must be a submission conf: every property in the
# first-verdict mode (scripts/sv-comp/submission-conf.py).
ALLOW_BRACKET_CONF ?=
export ALLOW_BRACKET_CONF
# Further options of `docker run`, for example --cpuset-cpus 0-3.
DOCKER_RUN_OPTIONS ?=

.PHONY: svcomp integration

# Builds dist/cooperace.zip and checks it in the two environments of fm-tools'
# CI (docs/archive.md, scripts/sv-comp/Dockerfile). Check 1 installs the
# required_ubuntu_packages of the fm-tools entry in the CI's Ubuntu image and
# runs the smoke test. Check 2 installs nothing in the competition image: the
# image must have these packages, the smoke test and WitnessLint's self-test
# must pass, and ./cooperace must solve the smoke test's task under runexec.
svcomp:
	python3 scripts/sv-comp/fmtools-entry.py --year $(SVCOMP_YEAR) $(if $(FMTOOLS_ENTRY),--entry '$(FMTOOLS_ENTRY)') dist/fmtools
	FMTOOLS_VERSION="$$(cat dist/fmtools/version)" ./scripts/svcomp-dist.sh
	{ doi="$$(cat dist/fmtools/doi)"; \
	  echo "== Archive checked: dist/cooperace.zip, VERSION $$(cat dist/cooperace/VERSION), md5 $$(md5sum < dist/cooperace.zip | cut -d' ' -f1) =="; \
	  echo "fm-tools' CI checks the archive of the version's DOI ($${doi:-none registered yet})."; \
	  echo "This check runs the locally built archive in its place, which is that archive only if it was built from the same commit."; \
	} > dist/fmtools/archive-note.txt
	cat dist/fmtools/archive-note.txt
	@echo "== Check 1 of 2: fm-tools CI job smoke-test, in the CI image =="
	$(DOCKER) build --progress=plain --target ci -t $(SVCOMP_CI_IMAGE) -f $(SVCOMP_DOCKERFILE) dist
	$(DOCKER) run --rm --privileged $(DOCKER_RUN_OPTIONS) $(SVCOMP_CI_IMAGE)
	@echo "== Check 2 of 2: the required packages and the smoke test in the competition image =="
	$(DOCKER) build --progress=plain --target competition -t $(SVCOMP_COMPETITION_IMAGE) -f $(SVCOMP_DOCKERFILE) dist
	$(DOCKER) run --rm --privileged --tmpfs /opt/cooperace:exec $(DOCKER_RUN_OPTIONS) $(SVCOMP_COMPETITION_IMAGE)
	@echo "== Both checks passed on dist/cooperace.zip =="

# Regression suite for the components inside CoOpeRace; see tests/integration/README.md.
integration:
	python3 tests/integration/run.py
