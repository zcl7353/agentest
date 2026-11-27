"""测试用的最小项目。

刻意做成 src 布局，覆盖真实项目的常见结构。
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def mini_project(tmp_path: Path) -> Path:
    project = tmp_path / "mini"
    package = project / "src" / "mini"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "calc.py").write_text(
        '''"""示例模块。"""


def add(a: int, b: int) -> int:
    """返回两数之和。"""
    return a + b


def mul(a: int, b: int) -> int:
    """返回两数之积。"""
    return a * b
''',
        encoding="utf-8",
    )

    tests = project / "tests"
    tests.mkdir()
    (tests / "test_calc.py").write_text(
        "from mini.calc import add\n\n\ndef test_add() -> None:\n    assert add(1, 2) == 3\n",
        encoding="utf-8",
    )
    return project
