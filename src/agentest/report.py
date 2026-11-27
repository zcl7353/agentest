"""运行报告：同时输出 JSON 和 Markdown。

JSON 给后续的评估脚本消费，Markdown 给人看，也方便截图放进简历或 README。
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from agentest.agent.loop import ModuleRunReport


def _summary_line(report: ModuleRunReport) -> str:
    result = report.final_result
    return (
        f"通过 {result.passed}，失败 {result.failed}，"
        f"错误 {result.errors}，跳过 {result.skipped}"
    )


def _coverage_line(report: ModuleRunReport) -> str:
    if report.covered_before is None:
        return "覆盖率数据不可用（项目缺少测试或 coverage 未安装）"
    covered = [name for name, value in report.covered_before.items() if value]
    uncovered = [name for name, value in report.covered_before.items() if not value]
    return f"已覆盖：{covered or '无'}；未覆盖：{uncovered or '无'}"


def _after_line(report: ModuleRunReport) -> str:
    if report.covered_after is None:
        return "未测量"
    before = report.covered_before or {}
    newly = [
        name
        for name, value in report.covered_after.items()
        if value and not before.get(name, False)
    ]
    total = sum(1 for value in report.covered_after.values() if value)
    return (
        f"新增覆盖 {', '.join(newly) or '无'}；"
        f"生成后共覆盖 {total}/{len(report.covered_after)} 个函数"
    )


def _attempt_table(report: ModuleRunReport) -> list[str]:
    lines = [
        "| 轮次 | 通过 | 失败 | 错误 | 跳过 | 分类 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for attempt in report.attempts:
        result = attempt.result
        categories = sorted({v.category for v in attempt.verdicts.values()})
        lines.append(
            f"| {attempt.round} | {result.passed} | {result.failed} | "
            f"{result.errors} | {result.skipped} | {', '.join(categories) or '-'} |"
        )
    return lines


def write_reports(
    reports: list[ModuleRunReport],
    out_dir: str | Path,
    meta: dict[str, Any],
) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "run_report.json"
    md_path = out_dir / "run_report.md"

    payload = {"meta": meta, "modules": [asdict(r) for r in reports]}
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# agentest 运行报告",
        "",
        f"- 项目：{meta.get('project', '-')}",
        f"- 模型：{meta.get('model', '-')}（{meta.get('provider', '-')}）",
        f"- 时间：{meta.get('generated_at', '-')}",
        "",
    ]
    for report in reports:
        lines.extend(
            [
                f"## {report.module}",
                "",
                f"- 目标函数：{', '.join(report.targets) or '无'}",
                f"- 基线覆盖：{_coverage_line(report)}",
                f"- 覆盖率变化：{_after_line(report)}",
                f"- 测试文件：{report.test_file}",
                f"- Token：输入 {report.total_input_tokens}，输出 {report.total_output_tokens}",
                f"- 总耗时：{report.duration_s:.1f} 秒",
                "",
                *_attempt_table(report),
                "",
                f"最终结果：{_summary_line(report)}",
                "",
            ]
        )
        if report.suspected_defects:
            lines.append("疑似缺陷：")
            lines.extend(f"- {item}" for item in report.suspected_defects)
            lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path
