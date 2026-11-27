from __future__ import annotations

import sys
from pathlib import Path

from agentest.eval.corpus import materialize_project
from agentest.eval.mutscore import run_mutation_score

CLAMP_TESTS = """from corpuslib.arithmetic import clamp


def test_clamp_low():
    assert clamp(0.0, 1.0, 5.0) == 1.0


def test_clamp_high():
    assert clamp(9.0, 1.0, 5.0) == 5.0


def test_clamp_inside():
    assert clamp(3.0, 1.0, 5.0) == 3.0


def test_clamp_boundaries():
    assert clamp(1.0, 1.0, 5.0) == 1.0
    assert clamp(5.0, 1.0, 5.0) == 5.0
"""


def test_mutation_score_kills_clamp_mutants(tmp_path: Path) -> None:
    project = materialize_project(tmp_path / "proj", None)
    test_file = tmp_path / "test_clamp.py"
    test_file.write_text(CLAMP_TESTS, encoding="utf-8")

    score = run_mutation_score(sys.executable, project, "arithmetic", test_file, 60)

    assert score.killed == 4  # clamp 的两个比较 × 两个规则
    assert score.survived >= 4  # safe_divide 和 average 的变异体未被该测试触及
    assert 0.0 < score.score < 1.0


def test_stronger_tests_kill_more_mutants(tmp_path: Path) -> None:
    """覆盖更多函数的测试应杀死更多变异体。"""
    project = materialize_project(tmp_path / "proj", None)
    test_file = tmp_path / "test_all.py"
    test_file.write_text(
        CLAMP_TESTS
        + """

import pytest
from corpuslib.arithmetic import safe_divide, average


def test_safe_divide_zero():
    with pytest.raises(ValueError):
        safe_divide(1.0, 0.0)


def test_safe_divide_ok():
    assert safe_divide(6.0, 2.0) == 3.0


def test_average():
    assert average([1.0, 2.0, 3.0]) == 2.0
    assert average([]) == 0.0
""",
        encoding="utf-8",
    )

    score = run_mutation_score(sys.executable, project, "arithmetic", test_file, 60)

    assert score.killed > 4
