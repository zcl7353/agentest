from __future__ import annotations

import sys
from pathlib import Path

from agentest.sandbox.runner import run_tests


def test_passing_test(tmp_path: Path) -> None:
    test_file = tmp_path / "test_ok.py"
    test_file.write_text("def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8")

    result = run_tests(sys.executable, test_file, tmp_path, timeout_s=60)

    assert result.ok
    assert result.passed == 1
    assert result.failed == 0


def test_failing_test(tmp_path: Path) -> None:
    test_file = tmp_path / "test_bad.py"
    test_file.write_text("def test_bad():\n    assert 1 == 2\n", encoding="utf-8")

    result = run_tests(sys.executable, test_file, tmp_path, timeout_s=60)

    assert not result.ok
    assert result.failed == 1
    assert result.failures()


def test_collection_error_is_reported(tmp_path: Path) -> None:
    test_file = tmp_path / "test_broken.py"
    test_file.write_text("from missing_module import thing\n", encoding="utf-8")

    result = run_tests(sys.executable, test_file, tmp_path, timeout_s=60)

    assert not result.ok
    assert result.errors >= 1
    assert "missing_module" in result.output
