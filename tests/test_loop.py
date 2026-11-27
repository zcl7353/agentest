from __future__ import annotations

import sys
from pathlib import Path

from agentest.agent.classify import ASSERTION_MISMATCH, TEST_BUG
from agentest.agent.loop import RunConfig, build_context, generate_module
from agentest.llm.mock import ScriptedClient
from agentest.sandbox.coverage import FileCoverage


def _config(project: Path, tmp_path: Path) -> RunConfig:
    return RunConfig(
        python=sys.executable,
        project=project,
        out_dir=tmp_path / "out",
        max_repair_rounds=2,
        timeout_s=60,
    )


def _has_category(report, category: str) -> bool:
    return any(
        verdict.category == category
        for attempt in report.attempts
        for verdict in attempt.verdicts.values()
    )


def test_repair_loop_recovers(mini_project: Path, tmp_path: Path) -> None:
    broken = """```python
from mini.calc import missing

def test_mul():
    assert missing(2, 3) == 6
```"""
    fixed = """```python
from mini.calc import add, mul

def test_add():
    assert add(2, 3) == 5

def test_mul():
    assert mul(2, 3) == 6
```"""
    client = ScriptedClient([broken, fixed])
    context = build_context(mini_project, "mini.calc", {})
    report = generate_module(client, context, _config(mini_project, tmp_path))

    assert report.ok
    assert report.rounds == 2
    assert report.final_result.passed == 2
    assert _has_category(report, TEST_BUG)
    assert Path(report.test_file).is_file()
    assert report.total_input_tokens > 0
    assert report.covered_after is not None
    assert report.covered_after.get("mul") is True


def test_no_progress_stops_early(mini_project: Path, tmp_path: Path) -> None:
    same_bad_test = """```python
from mini.calc import add

def test_add():
    assert add(1, 2) == 4
```"""
    client = ScriptedClient(lambda _prompt: same_bad_test)
    context = build_context(mini_project, "mini.calc", {})
    config = _config(mini_project, tmp_path)
    config.max_repair_rounds = 5
    report = generate_module(client, context, config)

    assert report.rounds == 2
    assert not report.ok
    assert _has_category(report, ASSERTION_MISMATCH)
    assert report.suspected_defects


def test_empty_model_response_is_reported(
    mini_project: Path, tmp_path: Path
) -> None:
    client = ScriptedClient([""])
    context = build_context(mini_project, "mini.calc", {})
    report = generate_module(client, context, _config(mini_project, tmp_path))

    assert report.rounds == 1
    assert not report.ok
    assert "没有返回可用代码" in report.final_result.output


def test_all_covered_skips_generation(mini_project: Path, tmp_path: Path) -> None:
    module_path = (mini_project / "src" / "mini" / "calc.py").resolve()
    coverage = {
        module_path: FileCoverage(executed=set(range(1, 100)), missing=set())
    }
    context = build_context(mini_project, "mini.calc", coverage)

    assert context.targets == []
    report = generate_module(
        ScriptedClient([]),
        context,
        _config(mini_project, tmp_path),
    )
    assert report.rounds == 0
    assert "没有未覆盖" in report.final_result.output
