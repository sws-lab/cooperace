# SPDX-FileCopyrightText: 2024-2026 University of Tartu
#
# SPDX-License-Identifier: MIT

"""The build's guard on the conf an archive runs (scripts/sv-comp/submission-conf.py,
scripts/svcomp-dist.sh): the default conf is one, and only a conf in the
first-verdict mode in every property is packed without ALLOW_BRACKET_CONF=1."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from support import BRACKET_CONF

from src.cooperace import config
from src.cooperace.components import REGISTRY
from src.cooperace.properties import FORMULAS

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "sv-comp" / "submission-conf.py"
DEFAULT_CONF = ROOT / "conf" / "svcomp27.json"


def submission_conf():
    spec = importlib.util.spec_from_file_location("submission_conf", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def problems_of(path):
    strategies = config.load_strategies(json.loads(path.read_text()), REGISTRY)
    return submission_conf().problems(strategies, FORMULAS)


def test_the_default_conf_is_a_submission_conf():
    assert problems_of(DEFAULT_CONF) == []


def test_the_bracket_conf_is_no_submission_conf():
    found = problems_of(BRACKET_CONF)

    assert {f"the strategy for {name} is not in the first-verdict mode (\"firstVerdict\": true)"
            for name in FORMULAS} <= set(found)
    assert "the strategy for valid-memsafety has vetoWindows" in found


def test_a_conf_without_a_strategy_for_a_property_is_no_submission_conf():
    conf = json.loads(DEFAULT_CONF.read_text())
    del conf["properties"]["valid-memsafety"]

    assert submission_conf().problems(config.load_strategies(conf, REGISTRY), FORMULAS) == [
        "no strategy for valid-memsafety"]


@pytest.mark.parametrize("phases", [
    [{"tools": ["Deagle"], "wallTimeLimit": 37}, ["Goblint"]],
    [{"tools": ["Deagle", "Goblint"], "wallTimeLimit": 37}, ["Goblint"]],   # Goblint's last phase has no limit
])
def test_a_component_without_a_limit_of_its_own_is_no_submission_conf(phases):
    conf = json.loads(DEFAULT_CONF.read_text())
    conf["properties"]["no-data-race"] = {"firstVerdict": True, "phases": phases, "answers": [["Deagle", "Goblint"]],
                                          "cpuTimeLimits": {"Deagle": 15}, "runCpuTimeBudget": 870}

    assert submission_conf().problems(config.load_strategies(conf, REGISTRY), FORMULAS) == [
        "in the strategy for no-data-race, Goblint has neither a CPU-time limit nor a wallTimeLimit of the last "
        "phase it is in"]


@pytest.mark.parametrize("arguments, status", [([str(BRACKET_CONF)], 1), ([], 0)], ids=["bracket", "default"])
def test_the_script_exits_1_for_a_bracket_conf_and_0_for_the_default_conf(arguments, status):
    done = subprocess.run([sys.executable, str(SCRIPT), str(ROOT), *arguments],
                          capture_output=True, text=True, timeout=60, check=False)

    assert done.returncode == status, done.stderr
    assert (done.stderr == "") == (status == 0)
