"""评估语料：正确的迷你库，以及把 bug 注入正确源码、构造被测项目的能力。

正确代码只依赖标准库，保证语料能在任意 Python 环境运行，不要求装 mne 等依赖。
bug 定义在 benchmarks/bugs.py，用 load_bugs 动态加载，避免与包结构耦合。
"""

from __future__ import annotations

import ast
import importlib.util
from dataclasses import dataclass
from pathlib import Path

CORPUS_MODULES = ("arithmetic", "search", "units")

_DEFAULT_CORPUS = Path(__file__).resolve().parents[3] / "benchmarks" / "corpus"


@dataclass(frozen=True)
class BugSpec:
    id: str
    module: str
    function: str
    category: str
    description: str
    buggy_source: str


def _package_dir(corpus_dir: str | Path) -> Path:
    return Path(corpus_dir) / "corpuslib"


def read_module_source(module: str, corpus_dir: str | Path | None = None) -> str:
    path = _package_dir(corpus_dir or _DEFAULT_CORPUS) / f"{module}.py"
    return path.read_text(encoding="utf-8")


def inject_bug(module_source: str, function_name: str, buggy_source: str) -> str:
    """把模块源码里的某个函数替换为 buggy 版本。"""
    tree = ast.parse(module_source)
    bug_node = ast.parse(buggy_source).body[0]
    for i, node in enumerate(tree.body):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            tree.body[i] = bug_node
            break
    else:
        raise ValueError(f"模块中没有函数 {function_name}")
    return ast.unparse(tree)


def materialize_project(
    dest: str | Path,
    bug: BugSpec | None = None,
    corpus_dir: str | Path | None = None,
) -> Path:
    """在 dest 下构造一个 src 布局的项目，包名为 corpuslib。

    bug 非空时，把 bug 注入对应模块；否则是正确版本。
    """
    dest = Path(dest)
    pkg = dest / "src" / "corpuslib"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text('"""评估语料库。"""\n', encoding="utf-8")

    for module in CORPUS_MODULES:
        source = read_module_source(module, corpus_dir)
        if bug is not None and bug.module == module:
            source = inject_bug(source, bug.function, bug.buggy_source)
        (pkg / f"{module}.py").write_text(source, encoding="utf-8")
    return dest


def load_bugs(path: str | Path | None = None) -> list[BugSpec]:
    """从 benchmarks/bugs.py 加载 bug 定义。"""
    path = Path(path or _DEFAULT_CORPUS.parent / "bugs.py")
    spec = importlib.util.spec_from_file_location("agentest_benchmark_bugs", path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(f"无法加载 bug 定义：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.BUGS)
