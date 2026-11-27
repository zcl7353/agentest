from __future__ import annotations

from agentest.cli import build_parser


def test_eval_module_defaults_to_none() -> None:
    args = build_parser().parse_args(["eval"])

    # 默认值必须是 None，否则 argparse 的 append 会把它拼到用户输入前面。
    assert args.module is None


def test_eval_module_accepts_single_module() -> None:
    args = build_parser().parse_args(["eval", "--module", "units"])

    assert args.module == ["units"]


def test_eval_module_accepts_multiple_modules() -> None:
    args = build_parser().parse_args(["eval", "--module", "units", "--module", "search"])

    assert args.module == ["units", "search"]
