"""生成-执行-分类-修复循环。

状态机是确定性的，不依赖 LLM 决定下一步：
1. 生成测试；
2. 沙箱执行；
3. 按失败类型分类；
4. 只有可修复的失败才进入下一轮，轮数和 token 都有上限；
5. 连续两轮输出完全相同就提前停止，避免无效消耗。
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from agentest.agent import prompts
from agentest.agent.classify import Verdict, classify_run
from agentest.llm.base import LLMClient
from agentest.parse.extract import (
    FunctionInfo,
    ModuleInfo,
    extract_module,
    find_package_dir,
    find_test_files,
    referenced_functions,
    resolve_module_file,
)
from agentest.sandbox.coverage import (
    FileCoverage,
    function_coverage,
    measure_coverage,
)
from agentest.sandbox.runner import RunResult, run_tests

CODE_FENCE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)


@dataclass
class RunConfig:
    python: str
    project: Path
    out_dir: Path
    max_repair_rounds: int = 2
    timeout_s: float = 180.0
    max_tokens: int = 16000


@dataclass
class ModuleContext:
    module: ModuleInfo
    project: Path
    product_dir: Path
    targets: list[FunctionInfo]
    covered_before: dict[str, bool] | None
    existing_test_files: list[Path]


@dataclass
class Attempt:
    round: int
    code: str
    result: RunResult
    verdicts: dict[str, Verdict]
    input_tokens: int
    output_tokens: int


@dataclass
class ModuleRunReport:
    module: str
    module_path: str
    test_file: str
    targets: list[str]
    covered_before: dict[str, bool] | None
    covered_after: dict[str, bool] | None = None
    attempts: list[Attempt] = field(default_factory=list)
    final_result: RunResult = field(default_factory=lambda: RunResult(returncode=-1))
    suspected_defects: list[str] = field(default_factory=list)
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    duration_s: float = 0.0

    @property
    def rounds(self) -> int:
        return len(self.attempts)

    @property
    def ok(self) -> bool:
        return self.final_result.ok


def build_context(
    project: str | Path,
    module_name: str,
    coverage_map: dict[Path, FileCoverage],
    *,
    include_covered: bool = False,
) -> ModuleContext:
    project = Path(project).resolve()
    module_path = resolve_module_file(project, module_name).resolve()
    module = extract_module(module_path, module_name)
    package_dir = find_package_dir(project, module_name.split(".")[0]).resolve()
    coverage = coverage_map.get(module_path)

    covered = (
        function_coverage(module, coverage) if coverage is not None else None
    )
    targets = module.public_functions()
    if covered is not None and not include_covered:
        targets = [f for f in targets if not covered.get(f.name, False)]

    return ModuleContext(
        module=module,
        project=project,
        product_dir=package_dir,
        targets=targets,
        covered_before=covered,
        existing_test_files=find_test_files(project),
    )


def _existing_tests_text(files: list[Path]) -> str:
    chunks: list[str] = []
    for path in files[:10]:
        try:
            chunks.append(f"# {path.name}\n{path.read_text(encoding='utf-8')}")
        except (OSError, UnicodeDecodeError):
            continue
    return "\n\n".join(chunks)


def extract_code(text: str) -> str:
    """从模型回复中取出代码块；没有代码块时按全文处理。"""
    match = CODE_FENCE.search(text or "")
    code = match.group(1) if match else (text or "")
    return code.strip() + "\n"


def _pythonpath(project: Path, source_root: Path) -> str:
    parts = [str(source_root), str(project)]
    existing = os.getenv("PYTHONPATH")
    if existing:
        parts.append(existing)
    return os.pathsep.join(parts)


def _fingerprint(code: str, result: RunResult) -> str:
    """用"测试代码 + 失败数量"判断这一轮是否真的产生了新信息。

    不用 pytest 原始输出：输出里可能带运行期路径等噪声，
    同一份代码重跑时看起来像"有变化"，实际没有。
    """
    shape = f"{result.failed}:{result.errors}:{result.skipped}"
    return hashlib.sha256(f"{code}\n{shape}".encode("utf-8")).hexdigest()


def generate_module(
    client: LLMClient,
    context: ModuleContext,
    config: RunConfig,
    *,
    run_id: str = "run",
) -> ModuleRunReport:
    started = time.monotonic()
    short_name = context.module.module_name.split(".")[-1]
    run_dir = Path(config.out_dir) / "runs" / f"{run_id}_{short_name}"
    run_dir.mkdir(parents=True, exist_ok=True)
    # 文件名加前缀，避免和项目现有 tests/test_<模块>.py 同名，
    # 后面合并跑覆盖率时 pytest 会因重复模块名报 import file mismatch。
    test_file = run_dir / f"test_agentest_{short_name}.py"

    report = ModuleRunReport(
        module=context.module.module_name,
        module_path=str(context.module.path),
        test_file=str(test_file),
        targets=[f.name for f in context.targets],
        covered_before=context.covered_before,
    )

    if not context.targets:
        report.final_result = RunResult(
            returncode=0,
            output="没有未覆盖的公开函数，跳过生成。",
        )
        report.duration_s = time.monotonic() - started
        return report

    source_root = context.project / "src"
    if not source_root.is_dir():
        source_root = context.project
    extra_env = {"PYTHONPATH": _pythonpath(context.project, source_root)}
    existing_tests = _existing_tests_text(context.existing_test_files)

    prompt = prompts.build_generate_prompt(
        context.module,
        context.targets,
        existing_tests,
    )
    previous_code = ""
    previous_fingerprint = ""

    for round_no in range(1, config.max_repair_rounds + 2):
        if round_no == 1:
            response = client.complete(
                prompts.SYSTEM, prompt, max_tokens=config.max_tokens
            )
        else:
            response = client.complete(
                prompts.SYSTEM,
                prompts.build_repair_prompt(
                    context.module,
                    previous_code,
                    report.final_result,
                    report.attempts[-1].verdicts,
                ),
                max_tokens=config.max_tokens,
            )

        code = extract_code(response.text)
        if not code.strip():
            # 推理模型可能把 token 全花在思考上，返回空文本。
            # 这种情况写空文件再跑 pytest 只会得到误导性的收集错误。
            empty = RunResult(
                returncode=-1,
                errors=1,
                output=(
                    "模型没有返回可用代码"
                    f"（stop_reason={response.stop_reason or 'unknown'}，"
                    f"输出 {response.output_tokens} tokens）。"
                    "通常是思考内容占满 max_tokens，可提高 --max-tokens 后重试。"
                ),
            )
            report.attempts.append(
                Attempt(
                    round=round_no,
                    code="",
                    result=empty,
                    verdicts={},
                    input_tokens=response.input_tokens,
                    output_tokens=response.output_tokens,
                )
            )
            report.total_input_tokens += response.input_tokens
            report.total_output_tokens += response.output_tokens
            report.final_result = empty
            break

        test_file.write_text(code, encoding="utf-8")

        result = run_tests(
            config.python,
            test_file,
            context.project,
            timeout_s=config.timeout_s,
            extra_env=extra_env,
        )
        verdicts = classify_run(
            result,
            test_file=test_file,
            product_dir=context.product_dir,
            project=context.project,
        )

        report.attempts.append(
            Attempt(
                round=round_no,
                code=code,
                result=result,
                verdicts=verdicts,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
            )
        )
        report.total_input_tokens += response.input_tokens
        report.total_output_tokens += response.output_tokens
        report.final_result = result
        previous_code = code

        if result.ok:
            break

        repairable = [v for v in verdicts.values() if v.repair]
        if not repairable:
            break

        current_fingerprint = _fingerprint(code, result)
        if current_fingerprint == previous_fingerprint:
            # 同样的失败再来一次，修复轮次不会带来新信息。
            break
        previous_fingerprint = current_fingerprint

    # 生成后把现有测试和新测试放在一起再测一次覆盖率，
    # 量化这次生成到底多覆盖了哪些函数。
    if report.attempts and report.final_result.total > 0 and test_file.is_file():
        after_map = measure_coverage(
            config.python,
            context.project,
            source_root,
            [*context.existing_test_files, test_file],
            Path(config.out_dir) / "after" / f"{run_id}_{short_name}",
            timeout_s=max(config.timeout_s * 4, 300.0),
        )
        after_coverage = after_map.get(Path(context.module.path).resolve())
        if after_coverage is not None:
            report.covered_after = function_coverage(context.module, after_coverage)

    # 只看最后一轮：修复过程中被改正的错误断言不算缺陷，
    # 最终仍以 xfail/异常形式保留下来的才算信号。
    final_verdicts = report.attempts[-1].verdicts if report.attempts else {}
    report.suspected_defects = sorted(
        f"{name}: {verdict.reason}"
        for name, verdict in final_verdicts.items()
        if verdict.is_defect_signal
    )
    report.duration_s = time.monotonic() - started
    return report
