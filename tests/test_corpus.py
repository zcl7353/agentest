from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from agentest.eval.corpus import (
    inject_bug,
    load_bugs,
    materialize_project,
    read_module_source,
)


def test_materialize_project_is_importable(tmp_path: Path) -> None:
    project = materialize_project(tmp_path / "p", None)

    assert (project / "src" / "corpuslib" / "arithmetic.py").is_file()
    env = {**os.environ, "PYTHONPATH": str(project / "src")}
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from corpuslib.arithmetic import clamp; print(clamp(0, 1, 5))",
        ],
        cwd=project,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "1"


def test_inject_bug_swaps_function() -> None:
    source = read_module_source("arithmetic")
    buggy = inject_bug(source, "safe_divide", "def safe_divide(a, b):\n    return a / b\n")

    assert "ValueError" not in buggy
    assert "def clamp" in buggy  # 其他函数保留


def test_load_bugs_includes_expected_entries() -> None:
    bugs = load_bugs()

    assert len(bugs) >= 6
    ids = {b.id for b in bugs}
    assert "arithmetic.safe_divide" in ids
    assert "search.is_sorted" in ids
    assert "units.celsius_to_fahrenheit" in ids
    assert "units.classify_temperature" in ids
    assert all(b.category for b in bugs)
