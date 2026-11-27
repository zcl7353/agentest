"""失败分类：区分测试写错、产品缺陷、断言分歧。

这是整个项目的核心判断。规则版先跑通闭环，后续可以加 LLM 复核：
- 导入/语法/收集错误 -> 测试问题，直接修；
- 断言失败 -> 预期分歧，修复时必须保留断言，避免"改测试迁就代码"；
- 非断言异常抛在被测代码里 -> 疑似产品缺陷，记录，不修改。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from agentest.sandbox.runner import CaseResult, RunResult

# 匹配 pytest 回溯里的文件帧，例如：
#   E:\pyproject\eegqc\src\eegqc\qc.py:47
#   tests/test_qc.py:31
_FRAME = re.compile(r"((?:[A-Za-z]:)?[^\s:()\[\]'\"]+\.py):(\d+)")
_EXCEPTION = re.compile(r"\b([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Interrupt|Exit))\b")

TEST_BUG = "test_bug"
PRODUCT_BUG = "product_bug"
ASSERTION_MISMATCH = "assertion_mismatch"
COLLECTION_ERROR = "collection_error"
TIMEOUT = "timeout"
EXPECTED_FAILURE = "expected_failure"
UNKNOWN = "unknown"

REPAIRABLE = {TEST_BUG, COLLECTION_ERROR, ASSERTION_MISMATCH, UNKNOWN}


@dataclass(frozen=True)
class Verdict:
    category: str
    reason: str
    repair: bool

    @property
    def is_defect_signal(self) -> bool:
        return self.category in {PRODUCT_BUG, ASSERTION_MISMATCH, EXPECTED_FAILURE}


def _frames(message: str) -> list[tuple[str, int]]:
    return [(m.group(1), int(m.group(2))) for m in _FRAME.finditer(message)]


def _same_file(frame: str, expected: Path) -> bool:
    normalized = frame.replace("\\", "/")
    expected_normalized = str(expected).replace("\\", "/").lower()
    return normalized.lower().endswith(expected.name.lower()) or expected_normalized.endswith(
        normalized.lower()
    )


def _under_directory(frame: str, directory: Path, project: Path | None) -> bool:
    target = directory.resolve()
    candidates: list[Path] = []
    raw = Path(frame)
    if raw.is_absolute():
        candidates.append(raw)
    if project is not None:
        project = project.resolve()
        candidates.append(project / frame)
        candidates.append(project / "src" / frame)
    for candidate in candidates:
        try:
            candidate.resolve().relative_to(target)
            return True
        except (ValueError, OSError):
            continue
    return False


def _exception_name(message: str) -> str:
    matches = _EXCEPTION.findall(message)
    return matches[-1].split(".")[-1] if matches else ""


def classify_case(
    case: CaseResult,
    *,
    test_file: Path,
    product_dir: Path,
    project: Path | None = None,
) -> Verdict:
    message = case.message or ""
    exception = _exception_name(message)

    if case.outcome == "skipped":
        lowered = message.lower()
        if "xfail" in lowered or "expected failure" in lowered:
            reason = message.partition("]")[2].strip() or message[:200]
            return Verdict(EXPECTED_FAILURE, f"测试被标记为 xfail：{reason}", False)
        return Verdict(UNKNOWN, f"测试被跳过：{message[:200]}", False)

    if "超时" in message or "timeout" in message.lower():
        return Verdict(TIMEOUT, "执行超时，可能是死循环或数据规模过大", False)

    if "未收集到任何测试" in message or "no tests ran" in message.lower():
        return Verdict(COLLECTION_ERROR, "pytest 没有收集到测试", True)

    if exception in {"SyntaxError", "IndentationError", "TabError"}:
        return Verdict(TEST_BUG, f"测试文件语法错误：{exception}", True)

    if exception in {"ModuleNotFoundError", "ImportError"}:
        return Verdict(TEST_BUG, f"导入失败：{exception}", True)

    if exception == "AssertionError" or "\nE   assert " in message:
        return Verdict(
            ASSERTION_MISMATCH,
            "断言结果与预期不一致，可能是测试预期错误，也可能是产品缺陷",
            True,
        )

    frames = _frames(message)
    if frames:
        last_file, _ = frames[-1]
        if _same_file(last_file, test_file):
            return Verdict(TEST_BUG, f"异常抛在测试代码中：{exception}", True)
        if _under_directory(last_file, product_dir, project):
            return Verdict(
                PRODUCT_BUG,
                f"异常抛在被测代码中：{exception} @ {last_file}",
                False,
            )

    if exception:
        return Verdict(UNKNOWN, f"未归类的异常：{exception}", True)
    return Verdict(UNKNOWN, "无法从失败输出中提取有效信息", True)


def classify_run(
    result: RunResult,
    *,
    test_file: Path,
    product_dir: Path,
    project: Path | None = None,
) -> dict[str, Verdict]:
    """对失败和跳过的用例逐一分类。"""
    verdicts: dict[str, Verdict] = {}
    for case in result.cases:
        if case.outcome in {"failed", "error", "skipped"}:
            verdicts[case.name] = classify_case(
                case,
                test_file=test_file,
                product_dir=product_dir,
                project=project,
            )
    return verdicts
