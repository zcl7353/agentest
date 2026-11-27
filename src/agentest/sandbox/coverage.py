"""覆盖率测量：运行给定的测试集，找出哪些函数被执行过。

用 coverage 的 json 输出，不依赖 pytest-cov 插件，被测项目只需要装 coverage。
同一个函数既用于生成前的基线测量，也用于生成后的覆盖率增量对比。
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from agentest.parse.extract import FunctionInfo, ModuleInfo


@dataclass(frozen=True)
class FileCoverage:
    executed: set[int]
    missing: set[int]


def _run(command: list[str], cwd: Path, env: dict[str, str], timeout_s: float) -> int:
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        env=env,
    )
    return completed.returncode


def measure_coverage(
    python: str,
    project: str | Path,
    source_root: str | Path,
    test_paths: list[Path],
    work_dir: str | Path,
    *,
    timeout_s: float = 600.0,
) -> dict[Path, FileCoverage]:
    """运行给定测试集并返回每个源文件的覆盖率。

    任何一步失败都返回空字典：没有基线数据时可以退化成"所有公开函数都测"，
    不能因为 coverage 装不上就阻塞整个流程。
    """
    project = Path(project)
    source_root = Path(source_root)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    json_path = work_dir / "baseline_coverage.json"
    if json_path.exists():
        json_path.unlink()

    if not test_paths:
        return {}

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["COVERAGE_FILE"] = str(work_dir / ".coverage")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(source_root), str(project), env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)

    try:
        # 现有测试可能本身就有失败，coverage 仍然会写出数据，所以不检查返回码。
        _run(
            [
                python,
                "-m",
                "coverage",
                "run",
                f"--source={source_root}",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                *[str(p) for p in test_paths],
            ],
            project,
            env,
            timeout_s,
        )
        _run(
            [python, "-m", "coverage", "json", "-o", str(json_path)],
            project,
            env,
            timeout_s,
        )
    except (subprocess.TimeoutExpired, OSError):
        return {}

    if not json_path.is_file():
        return {}

    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}

    result: dict[Path, FileCoverage] = {}
    for filename, info in (data.get("files") or {}).items():
        try:
            path = Path(filename)
            # coverage json 可能输出相对路径，按生成报告时的 cwd（被测项目根）还原。
            if not path.is_absolute():
                path = project / path
            path = path.resolve()
        except OSError:
            continue
        result[path] = FileCoverage(
            executed=set(info.get("executed_lines") or []),
            missing=set(info.get("missing_lines") or []),
        )
    return result


def function_coverage(
    module: ModuleInfo,
    coverage: FileCoverage | None,
) -> dict[str, bool]:
    """判断模块里的函数是否被执行过。

    只看函数体，不看 def 所在行：def 在 import 时就执行了，
    用它判断会被所有函数误判为已覆盖。单行函数无法区分，
    保守地算作未覆盖。
    """
    if coverage is None:
        return {f.name: False for f in module.functions}
    return {
        function.name: _executed_any(function, coverage.executed)
        for function in module.functions
    }


def _executed_any(function: FunctionInfo, executed: set[int]) -> bool:
    body_start = function.lineno + 1
    if body_start > function.end_lineno:
        return False
    return any(line in executed for line in range(body_start, function.end_lineno + 1))
