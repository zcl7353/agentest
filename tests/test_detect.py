from __future__ import annotations

import sys
from pathlib import Path

from agentest.agent.loop import RunConfig
from agentest.eval.corpus import load_bugs
from agentest.eval.detect import run_detection
from agentest.llm.mock import ScriptedClient

DETECT_SAFE_DIVIDE = """```python
from corpuslib.arithmetic import safe_divide
import pytest


def test_zero_divisor_raises():
    with pytest.raises(ValueError):
        safe_divide(1.0, 0.0)


def test_normal_division():
    assert safe_divide(6.0, 3.0) == 2.0
```"""

MISS_SAFE_DIVIDE = """```python
from corpuslib.arithmetic import safe_divide


def test_normal_division():
    assert safe_divide(6.0, 3.0) == 2.0
```"""

ENCODE_CLAMP = """```python
from corpuslib.arithmetic import clamp


def test_clamp_low():
    assert clamp(0.0, 1.0, 5.0) == 5.0
```"""


def _bug(bug_id: str):
    return next(b for b in load_bugs() if b.id == bug_id)


def _config(tmp_path: Path) -> RunConfig:
    return RunConfig(
        python=sys.executable,
        project=tmp_path,
        out_dir=tmp_path / "out",
        max_repair_rounds=2,
        timeout_s=60,
    )


def test_detection_catches_safe_divide(tmp_path: Path) -> None:
    bug = _bug("arithmetic.safe_divide")
    client = ScriptedClient(lambda _p: DETECT_SAFE_DIVIDE)
    result = run_detection(bug, client, _config(tmp_path), tmp_path)

    assert result.outcome == "detected"
    assert result.caught_cases


def test_detection_missed_when_bug_path_not_exercised(tmp_path: Path) -> None:
    bug = _bug("arithmetic.safe_divide")
    client = ScriptedClient(lambda _p: MISS_SAFE_DIVIDE)
    result = run_detection(bug, client, _config(tmp_path), tmp_path)

    assert result.outcome == "missed"


def test_detection_encoded_when_test_mirrors_bug(tmp_path: Path) -> None:
    bug = _bug("arithmetic.clamp")
    client = ScriptedClient(lambda _p: ENCODE_CLAMP)
    result = run_detection(bug, client, _config(tmp_path), tmp_path)

    assert result.outcome == "encoded"


XFAIL_CLAMP = """```python
import pytest
from corpuslib.arithmetic import clamp


@pytest.mark.xfail(reason="疑似缺陷: 下界外返回错误")
def test_below_lo():
    assert clamp(-2.0, -1.0, 1.0) == -1.0


def test_inside():
    assert clamp(0.0, -1.0, 1.0) == 0.0
```"""


def test_xfail_marked_detection_counts_as_detected(tmp_path: Path) -> None:
    """agent 把缺陷标记为 xfail 时，oracle 应计为 detected，而非 missed。"""
    bug = _bug("arithmetic.clamp")
    client = ScriptedClient(lambda _p: XFAIL_CLAMP)
    result = run_detection(bug, client, _config(tmp_path), tmp_path)

    assert result.outcome == "detected"
    assert result.caught_cases
