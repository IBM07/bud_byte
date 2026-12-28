"""Every memory module must import cleanly as the FIRST import (no import cycle)."""

from __future__ import annotations

import subprocess
import sys

import pytest

MODULES = [
    "budbyte_api.memory.extract",
    "budbyte_api.memory.episodes",
    "budbyte_api.memory.service",
    "budbyte_api.memory.profile",
    "budbyte_api.memory.search",
    "budbyte_api.memory.store",
    "budbyte_api.graphs.memory",
    "budbyte_api.graphs.supervisor",
    "budbyte_api.commitments.capture",
    "budbyte_api.commitments.service",
    "budbyte_api.graphs.commitment_parser",
    "budbyte_api.graphs.commitments",
    "budbyte_api.telegram.todo_notes",
    "budbyte_api.nudges.fire",
    "budbyte_api.nudges.index",
    "budbyte_api.telegram.todo_buttons",
    "budbyte_api.telegram.commands",
]


@pytest.mark.parametrize("module", MODULES)
def test_module_imports_first_in_a_fresh_process(module: str) -> None:
    done = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-c", f"import {module}"], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-800:]
