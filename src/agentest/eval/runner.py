"""评估编排：跑检出、误报、变异测试，汇总成 JSON 和 Markdown。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from agentest.agent.loop import RunConfig
from agentest.eval.corpus import CORPUS_MODULES, BugSpec, materialize_project
from agentest.eval.detect import DetectionResult, run_clean, run_detection
from agentest.eval.mutscore import MutationScore, run_mutation_score


@dataclass
class EvalConfig:
    python: str
    work_dir: Path
    repair_rounds: int = 2
    timeout_s: float = 60.0
    max_tokens: int = 16000


@dataclass
class EvalResult:
    detections: list[DetectionResult] = field(default_factory=list)
    clean_reports: dict[str, Any] = field(default_factory=dict)
    mutation_scores: dict[str, MutationScore] = field(default_factory=dict)

    def detection_summary(self) -> dict[str, Any]:
        counts = {outcome: 0 for outcome in ("detected", "missed", "encoded", "invalid")}
        for result in self.detections:
            counts[result.outcome] = counts.get(result.outcome, 0) + 1
        total = len(self.detections)
        counts["total"] = total
        counts["detection_rate"] = (counts["detected"] / total) if total else 0.0
        return counts

    def false_positive_count(self) -> int:
        """干净模块上 agent 声称的疑似缺陷总数。"""
        return sum(
            len(report.suspected_defects) for report in self.clean_reports.values()
        )

    def overall_mutation_score(self) -> float | None:
        scores = [s for s in self.mutation_scores.values() if s.total > 0]
        if not scores:
            return None
        killed = sum(s.killed for s in scores)
        total = sum(s.total for s in scores)
        return killed / total


def run_eval(
    client,
    config: EvalConfig,
    bugs: list[BugSpec],
    *,
    modules: tuple[str, ...] = CORPUS_MODULES,
    corpus_dir: str | Path | None = None,
    skip_mutation: bool = False,
) -> EvalResult:
    result = EvalResult()

    for bug in bugs:
        result.detections.append(
            run_detection(bug, client, _run_config(config), config.work_dir)
        )

    for module in modules:
        report, _test_file = run_clean(
            module, client, _run_config(config), config.work_dir
        )
        result.clean_reports[module] = report

    if not skip_mutation:
        for module in modules:
            project = materialize_project(
                config.work_dir / f"mut_{module}", None, corpus_dir
            )
            test_file = Path(result.clean_reports[module].test_file)
            if test_file.is_file():
                result.mutation_scores[module] = run_mutation_score(
                    config.python, project, module, test_file, config.timeout_s
                )

    return result


def _run_config(config: EvalConfig) -> RunConfig:
    return RunConfig(
        python=config.python,
        project=config.work_dir,
        out_dir=config.work_dir,
        max_repair_rounds=config.repair_rounds,
        timeout_s=config.timeout_s,
        max_tokens=config.max_tokens,
    )


def write_eval_report(
    result: EvalResult,
    out_dir: str | Path,
    meta: dict[str, Any],
    *,
    ablate_against: EvalResult | None = None,
) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "eval_report.json"
    md_path = out_dir / "eval_report.md"

    payload = {
        "meta": meta,
        "detection": result.detection_summary(),
        "detections": [_asdict(d) for d in result.detections],
        "false_positive": result.false_positive_count(),
        "mutation": {
            name: _asdict(s) for name, s in result.mutation_scores.items()
        },
        "overall_mutation_score": result.overall_mutation_score(),
    }
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = _render_md(result, meta, ablate_against)
    md_path.write_text(md, encoding="utf-8")
    return json_path, md_path


def _render_md(result: EvalResult, meta: dict[str, Any], ablate: EvalResult | None) -> str:
    lines = [
        "# agentest 评估报告",
        "",
        f"- 模型：{meta.get('model', '-')}（{meta.get('provider', '-')}）",
        f"- 修复轮数：{meta.get('repair_rounds', '-')}",
        f"- 时间：{meta.get('generated_at', '-')}",
        "",
        "## 种子 bug 检出",
        "",
    ]
    summary = result.detection_summary()
    lines.extend(
        [
            f"- 总计 {summary['total']} 个 bug",
            f"- 检出 {summary['detected']}，漏检 {summary['missed']}，"
            f"编码了缺陷 {summary['encoded']}，测试无效 {summary['invalid']}",
            f"- 检出率 {summary['detection_rate']:.0%}",
            "",
            "| bug | 类别 | 结果 | 说明 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for d in result.detections:
        lines.append(
            f"| {d.bug_id} | {d.category} | {d.outcome} | {d.details} |"
        )
    lines.append("")

    if ablate is not None:
        lines.extend(
            [
                "## 修复循环消融",
                "",
                "| 配置 | 检出 | 漏检 | 编码 | 无效 |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for label, res in (("无修复", ablate), ("有修复", result)):
            s = res.detection_summary()
            lines.append(
                f"| {label} | {s['detected']} | {s['missed']} | "
                f"{s['encoded']} | {s['invalid']} |"
            )
        lines.append("")

    lines.extend(
        [
            "## 误报（干净模块）",
            "",
            f"agent 在无 bug 模块上声称的疑似缺陷总数：{result.false_positive_count()}",
            "",
            "## 变异测试分数",
            "",
            "| 模块 | 杀死 | 存活 | 分数 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for name, score in result.mutation_scores.items():
        lines.append(
            f"| {name} | {score.killed} | {score.survived} | {score.score:.0%} |"
        )
    overall = result.overall_mutation_score()
    if overall is not None:
        lines.append(f"| 合计 | | | {overall:.0%} |")
    lines.append("")

    # 展开存活变异体（可能较长，放列表末尾）
    survivor_lines = []
    for name, s in result.mutation_scores.items():
        for desc in s.survivors:
            survivor_lines.append(f"- {name}: {desc}")
    if survivor_lines:
        lines.append("存活变异体：")
        lines.extend(survivor_lines)
        lines.append("")

    return "\n".join(lines)


def _asdict(obj: Any) -> dict[str, Any]:
    from dataclasses import asdict, is_dataclass

    if is_dataclass(obj):
        return asdict(obj)
    return obj
