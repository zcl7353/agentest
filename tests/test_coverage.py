from __future__ import annotations

import sys
from pathlib import Path

from agentest.parse.extract import extract_module, find_test_files
from agentest.sandbox.coverage import function_coverage, measure_coverage


def test_baseline_coverage_separates_covered_and_missing(
    mini_project: Path, tmp_path: Path
) -> None:
    module_path = (mini_project / "src" / "mini" / "calc.py").resolve()
    coverage = measure_coverage(
        sys.executable,
        mini_project,
        mini_project / "src",
        find_test_files(mini_project),
        tmp_path / "coverage",
        timeout_s=120,
    )

    assert module_path in coverage
    module = extract_module(module_path, "mini.calc")
    covered = function_coverage(module, coverage[module_path])

    assert covered == {"add": True, "mul": False}
