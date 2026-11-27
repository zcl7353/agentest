from __future__ import annotations

from pathlib import Path

from agentest.parse.extract import (
    extract_module,
    find_test_files,
    referenced_functions,
    resolve_module_file,
)


def test_extract_module_functions(mini_project: Path) -> None:
    path = resolve_module_file(mini_project, "mini.calc")
    module = extract_module(path, "mini.calc")

    assert [f.name for f in module.functions] == ["add", "mul"]
    add = module.functions[0]
    assert add.signature == "add(a: int, b: int)"
    assert add.returns == "int"
    assert add.docstring == "返回两数之和。"
    assert add.is_public


def test_referenced_functions(mini_project: Path) -> None:
    tests = find_test_files(mini_project)
    referenced = referenced_functions("mini.calc", tests)

    assert referenced == {"add"}


def test_private_functions_are_excluded(tmp_path: Path) -> None:
    source = tmp_path / "sample.py"
    source.write_text(
        "def public() -> None:\n    pass\n\n\ndef _private() -> None:\n    pass\n",
        encoding="utf-8",
    )
    module = extract_module(source, "sample")

    assert [f.name for f in module.public_functions()] == ["public"]
