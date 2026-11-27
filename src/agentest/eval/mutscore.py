"""变异测试分数：把生成测试逐一对变异体运行，统计杀死比例。

对正确模块的每个变异点生成一个变异体，把变异体写回项目里的模块文件，
跑一遍生成测试。测试失败即"杀死"该变异体；通过即"存活"。
存活变异体越多，说明测试对行为变化越不敏感，测试质量越低。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from agentest.eval.mutate import mutations
from agentest.sandbox.runner import run_tests


@dataclass
class MutationScore:
    module: str
    killed: int
    survived: int
    score: float
    survivors: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.killed + self.survived


def run_mutation_score(
    python: str,
    project: Path,
    module_name: str,
    test_file: Path,
    timeout_s: float,
) -> MutationScore:
    module_file = project / "src" / "corpuslib" / f"{module_name}.py"
    original = module_file.read_text(encoding="utf-8")

    killed = 0
    survivors: list[str] = []
    for mutation in mutations(original):
        module_file.write_text(mutation.source, encoding="utf-8")
        result = run_tests(
            python,
            test_file,
            project,
            timeout_s=timeout_s,
            extra_env={"PYTHONPATH": str(project / "src")},
        )
        if result.failed or result.errors:
            killed += 1
        else:
            survivors.append(mutation.description)

    module_file.write_text(original, encoding="utf-8")
    total = killed + len(survivors)
    return MutationScore(
        module=module_name,
        killed=killed,
        survived=len(survivors),
        score=(killed / total) if total else 0.0,
        survivors=survivors,
    )
