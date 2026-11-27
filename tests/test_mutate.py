from __future__ import annotations

import ast

from agentest.eval.mutate import mutations


def test_mutations_are_deterministic_and_valid() -> None:
    source = "def f(a, b):\n    if a > b:\n        return a\n    return b\n"
    first = mutations(source)
    second = mutations(source)

    assert [m.id for m in first] == [m.id for m in second]
    rules = [m.rule for m in first]
    assert rules.count("invert_direction") == 1
    assert rules.count("flip_boundary") == 1
    assert rules.count("negate_condition") == 1

    for m in first:
        ast.parse(m.source)  # 每个变异体都是合法 Python


def test_mutations_restricted_to_function() -> None:
    source = "def a():\n    return 1 > 2\n\n\ndef b():\n    return 3 > 4\n"
    only_a = mutations(source, function="a")

    assert len(only_a) == 2  # 1 > 2 产生两个规则
    for m in only_a:
        assert "3 > 4" in m.source  # b 没被改动


def test_flip_equality_and_negate_condition() -> None:
    source = "def f(x):\n    if x == 0:\n        return 1\n    return 0\n"
    found = mutations(source)

    assert {m.rule for m in found} >= {"flip_equality", "negate_condition"}


def test_replace_arithmetic() -> None:
    source = "def f(a, b):\n    return a + b\n"
    found = mutations(source)

    assert len(found) == 1
    assert found[0].rule == "replace_arithmetic"
    assert "a - b" in found[0].source
