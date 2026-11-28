"""种子 bug 检出评估。

对每个 bug 构造一个 buggy 项目，让 agent 为它生成测试，然后把同一份测试
分别在正确项目和 buggy 项目上跑，用差分结果判定：

- detected：某个用例在正确项目上通过、在 buggy 项目上失败（测试抓到了缺陷）
- missed：测试在两个项目上都通过（没碰到缺陷路径）
- encoded：测试在 buggy 上通过、在正确上失败（把缺陷行为写成了预期）
- invalid：测试在两个项目上都有失败（测试本身写错了）

这个差分测试判定不依赖 agent 自己的分类器，以正确版本作为独立 oracle。
四个结果标签是项目自己的操作定义，不是行业标准术语。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from agentest.agent.loop import RunConfig, build_context, generate_module
from agentest.eval.corpus import BugSpec, materialize_project
from agentest.sandbox.runner import RunResult, run_tests

OUTCOMES = ("detected", "missed", "encoded", "invalid")


@dataclass
class DetectionResult:
    bug_id: str
    category: str
    outcome: str
    caught_cases: list[str] = field(default_factory=list)
    rounds: int = 0
    tokens: int = 0
    details: str = ""

    @property
    def is_detected(self) -> bool:
        return self.outcome == "detected"


def _classify(buggy: RunResult, correct: RunResult) -> tuple[str, list[str]]:
    correct_by_name = {c.name: c.outcome for c in correct.cases}
    caught = [
        c.name
        for c in buggy.cases
        if c.outcome in {"failed", "error"}
        and correct_by_name.get(c.name) == "passed"
    ]
    if caught:
        return "detected", caught
    if buggy.ok and correct.ok:
        return "missed", []
    if buggy.ok and not correct.ok:
        return "encoded", []
    return "invalid", []


def generate_for_project(
    client,
    config: RunConfig,
    project: Path,
    module_name: str,
    *,
    run_id: str,
):
    """对已构造的项目运行 agent，返回 (报告, 测试文件路径)。"""
    context = build_context(project, module_name, {})
    report = generate_module(client, context, config, run_id=run_id)
    return report, Path(report.test_file)


def _run_against(project: Path, test_file: Path, config: RunConfig) -> RunResult:
    return run_tests(
        config.python,
        test_file,
        project,
        timeout_s=config.timeout_s,
        extra_env={"PYTHONPATH": str(project / "src")},
        runxfail=True,
    )


def run_detection(
    bug: BugSpec,
    client,
    config: RunConfig,
    work_dir: Path,
    *,
    run_id: str = "eval",
) -> DetectionResult:
    buggy_project = materialize_project(work_dir / f"buggy_{bug.id}", bug)
    correct_project = materialize_project(work_dir / f"correct_{bug.id}", None)

    bug_config = RunConfig(
        python=config.python,
        project=buggy_project,
        out_dir=work_dir,
        max_repair_rounds=config.max_repair_rounds,
        timeout_s=config.timeout_s,
        max_tokens=config.max_tokens,
    )
    report, test_file = generate_for_project(
        client, bug_config, buggy_project, f"corpuslib.{bug.module}",
        run_id=f"{run_id}_{bug.id}",
    )

    if not test_file.is_file():
        return DetectionResult(
            bug_id=bug.id,
            category=bug.category,
            outcome="invalid",
            rounds=report.rounds,
            tokens=report.total_input_tokens + report.total_output_tokens,
            details="没有生成可执行的测试文件",
        )

    # 两侧都用 --runxfail，忽略 xfail 标记看断言真值：
    # agent 标记为 xfail 的缺陷也会在 buggy 侧表现为真实失败。
    buggy_result = _run_against(buggy_project, test_file, config)
    correct_result = _run_against(correct_project, test_file, config)
    outcome, caught = _classify(buggy_result, correct_result)
    return DetectionResult(
        bug_id=bug.id,
        category=bug.category,
        outcome=outcome,
        caught_cases=caught,
        rounds=report.rounds,
        tokens=report.total_input_tokens + report.total_output_tokens,
        details=(
            f"buggy: 通过 {buggy_result.passed} 失败 {buggy_result.failed} "
            f"错误 {buggy_result.errors}；correct: 通过 {correct_result.passed} "
            f"失败 {correct_result.failed} 错误 {correct_result.errors}"
        ),
    )


def run_clean(
    module: str,
    client,
    config: RunConfig,
    work_dir: Path,
    *,
    run_id: str = "eval",
):
    """对无 bug 的正确模块运行 agent，返回报告，用于误报率评估。"""
    project = materialize_project(work_dir / f"clean_{module}", None)
    clean_config = RunConfig(
        python=config.python,
        project=project,
        out_dir=work_dir,
        max_repair_rounds=config.max_repair_rounds,
        timeout_s=config.timeout_s,
        max_tokens=config.max_tokens,
    )
    return generate_for_project(
        client, clean_config, project, f"corpuslib.{module}",
        run_id=f"{run_id}_clean_{module}",
    )
