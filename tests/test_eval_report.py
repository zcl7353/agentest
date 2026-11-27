from __future__ import annotations

from pathlib import Path

from agentest.eval.detect import DetectionResult
from agentest.eval.mutscore import MutationScore
from agentest.eval.runner import EvalResult, write_eval_report


def _detection(bug_id: str, outcome: str) -> DetectionResult:
    return DetectionResult(bug_id=bug_id, category="x", outcome=outcome)


def test_detection_summary_counts() -> None:
    result = EvalResult(
        detections=[
            _detection("a", "detected"),
            _detection("b", "detected"),
            _detection("c", "missed"),
            _detection("d", "encoded"),
            _detection("e", "invalid"),
        ]
    )

    summary = result.detection_summary()

    assert summary["total"] == 5
    assert summary["detected"] == 2
    assert summary["detection_rate"] == 0.4


def test_report_renders_ablation_and_mutation(tmp_path: Path) -> None:
    base = EvalResult(
        detections=[_detection("a", "missed"), _detection("b", "invalid")]
    )
    full = EvalResult(
        detections=[_detection("a", "detected"), _detection("b", "detected")],
        mutation_scores={
            "arithmetic": MutationScore(
                module="arithmetic", killed=4, survived=5, score=4 / 9
            )
        },
    )

    json_path, md_path = write_eval_report(
        full,
        tmp_path,
        {"model": "mock", "provider": "mock", "repair_rounds": 2, "generated_at": "x"},
        ablate_against=base,
    )

    text = md_path.read_text(encoding="utf-8")
    assert "检出率 100%" in text
    assert "修复循环消融" in text
    assert "无修复" in text and "有修复" in text
    assert "arithmetic" in text
    assert json_path.is_file()
