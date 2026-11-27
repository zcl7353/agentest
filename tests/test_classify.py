from __future__ import annotations

from pathlib import Path

from agentest.agent.classify import (
    ASSERTION_MISMATCH,
    COLLECTION_ERROR,
    EXPECTED_FAILURE,
    PRODUCT_BUG,
    TEST_BUG,
    classify_case,
)
from agentest.sandbox.runner import CaseResult


def _case(message: str, outcome: str = "failed") -> CaseResult:
    return CaseResult(name="test_x", outcome=outcome, message=message, duration_s=0.0)


def test_assertion_mismatch(mini_project: Path) -> None:
    test_file = mini_project / "tests" / "test_calc.py"
    verdict = classify_case(
        _case(
            "tests/test_calc.py:5: in test_add\n"
            "    assert add(1, 2) == 4\n"
            "E   assert 3 == 4"
        ),
        test_file=test_file,
        product_dir=mini_project / "src" / "mini",
        project=mini_project,
    )

    assert verdict.category == ASSERTION_MISMATCH
    assert verdict.repair is True
    assert verdict.is_defect_signal is True


def test_import_error_is_test_bug(mini_project: Path) -> None:
    verdict = classify_case(
        _case("E   ModuleNotFoundError: No module named 'mini.missing'"),
        test_file=mini_project / "tests" / "test_calc.py",
        product_dir=mini_project / "src" / "mini",
        project=mini_project,
    )

    assert verdict.category == TEST_BUG
    assert verdict.repair is True


def test_exception_inside_product_code(mini_project: Path) -> None:
    verdict = classify_case(
        _case(
            "src/mini/calc.py:7: in div\n"
            "    return a / b\n"
            "E   ZeroDivisionError: division by zero"
        ),
        test_file=mini_project / "tests" / "test_calc.py",
        product_dir=mini_project / "src" / "mini",
        project=mini_project,
    )

    assert verdict.category == PRODUCT_BUG
    assert verdict.repair is False
    assert verdict.is_defect_signal is True


def test_xfail_is_recorded(mini_project: Path) -> None:
    verdict = classify_case(
        _case(
            "[pytest.xfail] 疑似缺陷: 未转义 HTML",
            outcome="skipped",
        ),
        test_file=mini_project / "tests" / "test_calc.py",
        product_dir=mini_project / "src" / "mini",
        project=mini_project,
    )

    assert verdict.category == EXPECTED_FAILURE
    assert "未转义 HTML" in verdict.reason


def test_no_tests_collected(mini_project: Path) -> None:
    verdict = classify_case(
        _case("未收集到任何测试", outcome="error"),
        test_file=mini_project / "tests" / "test_calc.py",
        product_dir=mini_project / "src" / "mini",
        project=mini_project,
    )

    assert verdict.category == COLLECTION_ERROR
