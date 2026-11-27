"""命令行入口。

两个子命令：
- analyze：扫描项目，测量基线覆盖率，列出未覆盖的公开函数；
- run：对指定模块生成测试，执行失败后自动修复，输出报告。
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from agentest.agent.loop import RunConfig, build_context, generate_module
from agentest.llm.factory import make_client
from agentest.parse.extract import (
    discover_modules,
    extract_module,
    find_package_dir,
    find_test_files,
    source_root,
)
from agentest.report import write_reports
from agentest.sandbox.coverage import function_coverage, measure_coverage
from agentest.eval.corpus import CORPUS_MODULES, load_bugs
from agentest.eval.runner import EvalConfig, run_eval, write_eval_report


def infer_package(project: Path) -> str:
    roots = [project / "src"] if (project / "src").is_dir() else [project]
    candidates = [
        path.name
        for path in roots[0].iterdir()
        if path.is_dir()
        and (path / "__init__.py").is_file()
        and not path.name.startswith((".", "_"))
    ]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise SystemExit(
            f"在 {roots[0]} 下找不到包含 __init__.py 的包，请用 --package 指定包名"
        )
    raise SystemExit(f"发现多个候选包 {candidates}，请用 --package 指定")


def _out_dir(project: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else project / path


def cmd_analyze(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    package = args.package or infer_package(project)
    package_dir = find_package_dir(project, package)
    out_dir = _out_dir(project, args.out)
    tests = find_test_files(project)

    print(f"项目：{project}")
    print(f"包：{package}，测试文件：{len(tests)} 个")
    print("正在测量基线覆盖率…")
    coverage = measure_coverage(
        args.python,
        project,
        source_root(project),
        tests,
        out_dir / "baseline",
        timeout_s=args.timeout,
    )
    if not coverage:
        print("未获取到覆盖率数据，下面按全部未覆盖处理。")

    header = f"{'模块':<38}{'函数':>4}{'已覆盖':>6}  未覆盖函数"
    print()
    print(header)
    print("-" * len(header))
    total_functions = covered_total = 0
    for module_name, path in discover_modules(package_dir, package):
        module = extract_module(path, module_name)
        if not module.functions:
            continue
        covered = function_coverage(module, coverage.get(path.resolve()))
        total_functions += len(covered)
        covered_total += sum(covered.values())
        uncovered = [name for name, value in covered.items() if not value]
        print(
            f"{module_name:<38}{len(covered):>4}{sum(covered.values()):>6}  "
            f"{', '.join(uncovered) or '-'}"
        )

    print()
    print(f"合计：{total_functions} 个函数，已覆盖 {covered_total} 个")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    out_dir = _out_dir(project, args.out)
    config = RunConfig(
        python=args.python,
        project=project,
        out_dir=out_dir,
        max_repair_rounds=args.max_rounds,
        timeout_s=args.timeout,
        max_tokens=args.max_tokens,
    )

    try:
        client = make_client(args.provider, args.model, args.base_url)
    except (RuntimeError, ValueError) as exc:
        print(f"无法初始化 LLM 客户端：{exc}", file=sys.stderr)
        return 2

    coverage: dict = {}
    if not args.no_baseline:
        print("正在测量基线覆盖率…")
        coverage = measure_coverage(
            args.python,
            project,
            source_root(project),
            find_test_files(project),
            out_dir / "baseline",
            timeout_s=max(args.timeout * 4, 300),
        )
        if not coverage:
            print("未获取到覆盖率数据，将测试所有公开函数。")

    run_id = time.strftime("%Y%m%d-%H%M%S")
    reports = []
    for module_name in args.module:
        try:
            context = build_context(
                project,
                module_name,
                coverage,
                include_covered=args.all,
            )
        except (FileNotFoundError, OSError) as exc:
            print(f"[{module_name}] 跳过：{exc}", file=sys.stderr)
            continue

        targets = [f.name for f in context.targets]
        print(f"[{module_name}] 目标函数：{', '.join(targets) or '无'}")

        try:
            report = generate_module(client, context, config, run_id=run_id)
        except Exception as exc:  # noqa: BLE001 - 单个模块失败不应中断整批
            print(f"[{module_name}] 生成失败：{exc}", file=sys.stderr)
            continue

        for attempt in report.attempts:
            result = attempt.result
            print(
                f"  第 {attempt.round} 轮：通过 {result.passed}，失败 {result.failed}，"
                f"错误 {result.errors}，跳过 {result.skipped}"
            )
        result = report.final_result
        if not report.attempts:
            conclusion = "没有需要覆盖的目标函数"
        elif report.ok:
            conclusion = "通过"
        else:
            conclusion = "需要人工复核"
        print(
            f"  结论：{conclusion}（通过 {result.passed}，失败 {result.failed}，"
            f"错误 {result.errors}，跳过 {result.skipped}；"
            f"{report.duration_s:.1f} 秒，"
            f"{report.total_input_tokens + report.total_output_tokens} tokens）"
        )
        reports.append(report)

    if not reports:
        return 1

    meta = {
        "project": str(project),
        "provider": args.provider or "auto",
        "model": getattr(client, "model", "unknown"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    json_path, md_path = write_reports(reports, out_dir, meta)
    print()
    print(f"JSON 报告：{json_path}")
    print(f"Markdown 报告：{md_path}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from datetime import datetime

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = Path.cwd() / out_dir

    try:
        client = make_client(args.provider, args.model, args.base_url)
    except (RuntimeError, ValueError) as exc:
        print(f"无法初始化 LLM 客户端：{exc}", file=sys.stderr)
        return 2

    bugs = load_bugs()
    if args.bugs:
        wanted = set(args.bugs.split(","))
        bugs = [b for b in bugs if b.id in wanted]
        if not bugs:
            print("--bugs 没有匹配到任何定义，可用：", file=sys.stderr)
            for b in load_bugs():
                print(f"  {b.id}", file=sys.stderr)
            return 2

    # argparse 的 append 会把用户传的值追加到默认列表后面，
    # 所以默认值必须留空，在这里回退到全部语料模块。
    modules = tuple(args.module) if args.module else CORPUS_MODULES

    meta_base = {
        "provider": args.provider or "auto",
        "model": getattr(client, "model", "unknown"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }

    def run_with(rounds: int, label: str):
        config = EvalConfig(
            python=args.python,
            work_dir=out_dir / f"rounds{rounds}",
            repair_rounds=rounds,
            timeout_s=args.timeout,
            max_tokens=args.max_tokens,
        )
        result = run_eval(
            client, config, bugs, modules=modules,
            skip_mutation=args.skip_mutation,
        )
        meta = {**meta_base, "repair_rounds": rounds, "label": label}
        return result, write_eval_report(result, out_dir / f"rounds{rounds}", meta)

    if args.ablate:
        # 先跑无修复基线，再跑有修复，输出对比。
        base_result, _ = run_with(0, "no-repair")
        full_result, _ = run_with(args.rounds, "repair")
        meta = {**meta_base, "repair_rounds": args.rounds, "label": "ablation"}
        json_path, md_path = write_eval_report(
            full_result, out_dir, meta, ablate_against=base_result
        )
    else:
        result, (json_path, md_path) = run_with(args.rounds, "repair")

    print(f"JSON 报告：{json_path}")
    print(f"Markdown 报告：{md_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentest",
        description="面向 Python 项目的测试生成与自愈 agent",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="列出未覆盖的公开函数")
    analyze.add_argument("project", help="被测项目根目录")
    analyze.add_argument("--python", default=sys.executable, help="被测项目的 Python")
    analyze.add_argument("--package", default=None, help="包名，默认自动推断")
    analyze.add_argument("--out", default=".agentest", help="工作目录")
    analyze.add_argument("--timeout", type=float, default=600.0, help="基线超时秒数")
    analyze.set_defaults(func=cmd_analyze)

    run = subparsers.add_parser("run", help="生成并修复测试")
    run.add_argument("project", help="被测项目根目录")
    run.add_argument(
        "--module",
        action="append",
        required=True,
        help="模块全名，可重复传入，如 --module eegqc.qc",
    )
    run.add_argument("--python", default=sys.executable, help="被测项目的 Python")
    run.add_argument("--out", default=".agentest", help="工作目录")
    run.add_argument("--provider", default=None, help="anthropic / openai")
    run.add_argument("--model", default=None, help="模型名")
    run.add_argument("--base-url", default=None, help="API base url")
    run.add_argument("--max-rounds", type=int, default=2, help="最大修复轮数")
    run.add_argument("--timeout", type=float, default=180.0, help="单次测试超时秒数")
    run.add_argument("--max-tokens", type=int, default=16000, help="单次生成 token 上限")
    run.add_argument("--all", action="store_true", help="包含已被覆盖的函数")
    run.add_argument("--no-baseline", action="store_true", help="跳过基线覆盖率测量")
    run.set_defaults(func=cmd_run)

    evaluate = subparsers.add_parser("eval", help="运行评估 harness")
    evaluate.add_argument("--python", default=sys.executable, help="执行测试的 Python")
    evaluate.add_argument("--out", default=".agentest/eval", help="输出目录")
    evaluate.add_argument("--provider", default=None, help="anthropic / openai")
    evaluate.add_argument("--model", default=None, help="模型名")
    evaluate.add_argument("--base-url", default=None, help="API base url")
    evaluate.add_argument("--rounds", type=int, default=2, help="最大修复轮数")
    evaluate.add_argument("--timeout", type=float, default=60.0, help="单次测试超时秒数")
    evaluate.add_argument("--max-tokens", type=int, default=16000, help="单次生成 token 上限")
    evaluate.add_argument("--bugs", default=None, help="逗号分隔的 bug id，默认全部")
    evaluate.add_argument(
        "--module", action="append", default=None,
        help="评估的语料模块，默认全部（arithmetic、search、units）",
    )
    evaluate.add_argument("--skip-mutation", action="store_true", help="跳过变异测试")
    evaluate.add_argument(
        "--ablate", action="store_true",
        help="跑无修复基线并输出与有修复的对比",
    )
    evaluate.set_defaults(func=cmd_eval)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认用 GBK，统一改成 UTF-8，避免中文报告乱码。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError, ValueError):
            pass

    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
