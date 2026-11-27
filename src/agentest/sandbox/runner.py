"""用子进程运行 pytest，把结果解析成结构化数据。

为什么不直接调用 pytest.main()：
- 生成代码可能卡死、内存爆掉或改动全局状态，子进程隔离更安全；
- 子进程可以用被测项目自己的 Python 环境，不要求 agentest 环境装有项目依赖；
- 超时可以直接杀掉整个进程。

结果通过 junit xml 读取，避免解析 pytest 的文本输出。
"""

from __future__ import annotations

import os
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class CaseResult:
    name: str
    outcome: str  # passed / failed / error / skipped
    message: str
    duration_s: float


@dataclass
class RunResult:
    returncode: int
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    cases: list[CaseResult] = field(default_factory=list)
    output: str = ""
    duration_s: float = 0.0
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        """全部通过，且至少收集到一个测试。"""
        return (
            not self.timed_out
            and self.failed == 0
            and self.errors == 0
            and self.passed > 0
        )

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errors + self.skipped

    def failures(self) -> list[CaseResult]:
        return [c for c in self.cases if c.outcome in {"failed", "error"}]


def _parse_junit(path: Path) -> list[CaseResult]:
    if not path.is_file():
        return []

    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return []

    cases: list[CaseResult] = []
    for testcase in root.iter("testcase"):
        classname = testcase.get("classname") or ""
        name = testcase.get("name") or ""
        full_name = f"{classname}::{name}".strip(":") or name

        failure = testcase.find("failure")
        error = testcase.find("error")
        skipped = testcase.find("skipped")

        if failure is not None:
            outcome = "failed"
            body = (failure.get("message") or "") + "\n" + (failure.text or "")
        elif error is not None:
            outcome = "error"
            body = (error.get("message") or "") + "\n" + (error.text or "")
        elif skipped is not None:
            outcome = "skipped"
            # pytest 把 xfail 记为 skipped，type 属性里带 pytest.xfail，
            # 必须一起保留，否则分类器无法区分 xfail 和普通 skip。
            skip_type = skipped.get("type") or "skip"
            body = f"[{skip_type}] {skipped.get('message') or ''}"
        else:
            outcome = "passed"
            body = ""

        cases.append(
            CaseResult(
                name=full_name,
                outcome=outcome,
                message=body.strip()[:4000],
                duration_s=float(testcase.get("time") or 0.0),
            )
        )
    return cases


def _python_env(extra_env: dict[str, str] | None) -> dict[str, str]:
    env = os.environ.copy()
    # Windows 控制台默认编码会让中文错误输出乱码，强制 UTF-8。
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if extra_env:
        env.update(extra_env)
    return env


def run_tests(
    python: str,
    test_file: str | Path,
    cwd: str | Path,
    *,
    timeout_s: float = 180.0,
    extra_env: dict[str, str] | None = None,
    runxfail: bool = False,
) -> RunResult:
    """在 cwd 下用 python 运行一个测试文件。

    runxfail=True 时忽略 xfail 标记、暴露底层断言的真值，用于差分 oracle：
    这样 agent 标记为 xfail 的缺陷也会在 buggy 侧表现为真实失败。
    """
    test_file = Path(test_file)
    junit_path = test_file.with_suffix(".junit.xml")
    if junit_path.exists():
        junit_path.unlink()

    command = [
        str(python),
        "-m",
        "pytest",
        str(test_file),
        "-q",
        "--tb=short",
        f"--junitxml={junit_path}",
        "-p",
        "no:cacheprovider",
    ]
    if runxfail:
        command.insert(3, "--runxfail")

    started = time.monotonic()
    timed_out = False
    try:
        completed = subprocess.run(
            command,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=_python_env(extra_env),
        )
        returncode = completed.returncode
        output = (completed.stdout or "") + (completed.stderr or "")
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        returncode = -1
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        output = f"超时：超过 {timeout_s:.0f} 秒\n{stdout}{stderr}"
    duration = time.monotonic() - started

    cases = _parse_junit(junit_path)
    result = RunResult(
        returncode=returncode,
        cases=cases,
        output=output.strip()[:8000],
        duration_s=duration,
        timed_out=timed_out,
    )
    result.passed = sum(1 for c in cases if c.outcome == "passed")
    result.failed = sum(1 for c in cases if c.outcome == "failed")
    result.errors = sum(1 for c in cases if c.outcome == "error")
    result.skipped = sum(1 for c in cases if c.outcome == "skipped")

    # 收集阶段就失败时 junit 里没有 testcase，补一条记录，便于分类器处理。
    if not cases and not timed_out and returncode != 0:
        result.errors = 1
        reason = "未收集到任何测试" if returncode == 5 else "pytest 启动或收集失败"
        result.cases.append(
            CaseResult(
                name="collection",
                outcome="error",
                message=f"{reason}\n{result.output}",
                duration_s=duration,
            )
        )

    return result
