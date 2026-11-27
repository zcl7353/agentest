"""AST 变异引擎：对一段模块源码应用单一变异，用于变异测试。

规则（每个变异体只改一处，符合经典变异测试的做法）：
- invert_direction   比较方向取反（> 与 <，>= 与 <=）
- flip_boundary      边界取反（> 与 >=，< 与 <=）
- flip_equality      相等取反（== 与 !=）
- replace_arithmetic 算术运算替换（+ 与 -，* 与 /）
- negate_condition   取反 if/while 条件
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

_DIRECTION = {ast.Gt: ast.Lt, ast.Lt: ast.Gt, ast.GtE: ast.LtE, ast.LtE: ast.GtE}
_BOUNDARY = {ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Lt: ast.LtE, ast.LtE: ast.Lt}
_EQUALITY = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
_ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}

RULES = (
    "invert_direction",
    "flip_boundary",
    "flip_equality",
    "replace_arithmetic",
    "negate_condition",
)


@dataclass(frozen=True)
class Mutation:
    id: str
    rule: str
    description: str
    source: str


def _sites(node: ast.AST) -> list[tuple[str, ast.AST]]:
    out: list[tuple[str, ast.AST]] = []
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op = type(node.ops[0])
        if op in _DIRECTION:
            out.append(("invert_direction", node))
        if op in _BOUNDARY:
            out.append(("flip_boundary", node))
        if op in _EQUALITY:
            out.append(("flip_equality", node))
    elif isinstance(node, ast.BinOp) and type(node.op) in _ARITH:
        out.append(("replace_arithmetic", node))
    elif isinstance(node, (ast.If, ast.While)):
        out.append(("negate_condition", node))
    return out


def _find_sites(tree: ast.AST) -> list[tuple[str, ast.AST]]:
    sites: list[tuple[str, ast.AST]] = []
    for node in ast.walk(tree):
        sites.extend(_sites(node))
    sites.sort(
        key=lambda s: (
            getattr(s[1], "lineno", 0),
            getattr(s[1], "col_offset", 0),
            RULES.index(s[0]),
        )
    )
    return sites


def _apply(rule: str, node: ast.AST) -> None:
    if rule == "invert_direction":
        node.ops[0] = _DIRECTION[type(node.ops[0])]()  # type: ignore[attr-defined]
    elif rule == "flip_boundary":
        node.ops[0] = _BOUNDARY[type(node.ops[0])]()  # type: ignore[attr-defined]
    elif rule == "flip_equality":
        node.ops[0] = _EQUALITY[type(node.ops[0])]()  # type: ignore[attr-defined]
    elif rule == "replace_arithmetic":
        node.op = _ARITH[type(node.op)]()  # type: ignore[attr-defined]
    elif rule == "negate_condition":
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)  # type: ignore[attr-defined]


def _describe(rule: str, node: ast.AST) -> str:
    expr = ast.unparse(node)
    if len(expr) > 60:
        expr = expr[:57] + "..."
    return f"{rule}: {expr}"


def _restricted_tree(tree: ast.AST, function: str | None) -> ast.AST | None:
    if function is None:
        return tree
    return next(
        (
            node
            for node in tree.body  # type: ignore[attr-defined]
            if isinstance(node, ast.FunctionDef) and node.name == function
        ),
        None,
    )


def mutations(source: str, function: str | None = None) -> list[Mutation]:
    """枚举 source 的所有单点变异。

    每个变异体重新解析并单独应用一处改动，保证变异体之间互不污染。
    function 非空时只考虑该函数体内的变异点。
    """
    base = _restricted_tree(ast.parse(source), function)
    if base is None:
        return []

    result: list[Mutation] = []
    sites = _find_sites(base)
    for idx, (rule, _node) in enumerate(sites):
        fresh = ast.parse(source)
        fresh_sites = _find_sites(_restricted_tree(fresh, function))
        rule, node = fresh_sites[idx]
        _apply(rule, node)
        result.append(
            Mutation(
                id=f"{rule}-{idx}",
                rule=rule,
                description=_describe(rule, node),
                source=ast.unparse(fresh),
            )
        )
    return result
