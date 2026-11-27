"""静态分析：提取模块函数清单，识别现有测试引用了哪些函数。

只做确定性的 AST 分析，不调用外部工具。覆盖率数据由 sandbox.coverage 提供，
这里的结果用于两件事：
- 给 LLM 提供函数签名和 docstring；
- 在没有覆盖率数据时，作为保守的退路。
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class FunctionInfo:
    """一个模块级函数的静态信息。"""

    name: str
    lineno: int
    end_lineno: int
    signature: str
    returns: str
    is_async: bool
    docstring: str
    source: str

    @property
    def is_public(self) -> bool:
        return not self.name.startswith("_")


@dataclass
class ModuleInfo:
    module_name: str
    path: Path
    source: str
    functions: list[FunctionInfo] = field(default_factory=list)

    def public_functions(self) -> list[FunctionInfo]:
        return [f for f in self.functions if f.is_public]


def _function_info(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    source: str,
) -> FunctionInfo:
    args = ast.unparse(node.args)
    returns = ast.unparse(node.returns) if node.returns is not None else ""
    return FunctionInfo(
        name=node.name,
        lineno=node.lineno,
        end_lineno=node.end_lineno or node.lineno,
        signature=f"{node.name}({args})",
        returns=returns,
        is_async=isinstance(node, ast.AsyncFunctionDef),
        docstring=(ast.get_docstring(node) or "").strip(),
        source=ast.get_source_segment(source, node) or "",
    )


def extract_module(path: str | Path, module_name: str) -> ModuleInfo:
    """解析一个 .py 文件，返回模块级函数清单。

    只收集模块顶层的函数。类方法需要先实例化或构造 fixture，
    第一版暂不处理，避免生成大量不可运行的测试。
    """
    path = Path(path)
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    functions = [
        _function_info(node, source)
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    return ModuleInfo(
        module_name=module_name,
        path=path,
        source=source,
        functions=functions,
    )


def discover_modules(
    package_dir: str | Path,
    package_name: str,
) -> list[tuple[str, Path]]:
    """遍历包目录，返回 (模块全名, 文件路径) 列表。

    跳过下划线开头的文件，它们是内部模块和 __init__.py。
    """
    package_dir = Path(package_dir)
    modules: list[tuple[str, Path]] = []
    for path in sorted(package_dir.rglob("*.py")):
        if path.name.startswith("_"):
            continue
        relative = path.relative_to(package_dir).with_suffix("")
        module_name = ".".join([package_name, *relative.parts])
        modules.append((module_name, path))
    return modules


def find_package_dir(project: str | Path, package_name: str) -> Path:
    """定位包的源码目录，兼容 src 布局和扁平布局。"""
    project = Path(project)
    candidates = [
        project / "src" / package_name,
        project / package_name,
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError(
        f"在 {project} 下找不到包 {package_name}，"
        f"尝试过: {', '.join(str(c) for c in candidates)}"
    )


def resolve_module_file(project: str | Path, module_name: str) -> Path:
    """把模块全名映射到源文件，兼容 src 布局和扁平布局。"""
    project = Path(project)
    parts = module_name.split(".")
    candidates: list[Path] = []
    for base in (project / "src", project):
        candidates.append(base.joinpath(*parts).with_suffix(".py"))
        candidates.append(base.joinpath(*parts, "__init__.py"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"找不到模块 {module_name}，尝试过: {', '.join(str(c) for c in candidates)}"
    )


def source_root(project: str | Path) -> Path:
    """返回导入根目录：有 src 用 src，否则用项目根。"""
    project = Path(project)
    src = project / "src"
    return src if src.is_dir() else project


def find_test_files(project: str | Path) -> list[Path]:
    """收集项目里的测试文件。没有 tests 目录时扫描项目根。"""
    project = Path(project)
    roots = [project / "tests", project / "test"]
    files: list[Path] = []
    for root in roots:
        if root.is_dir():
            files.extend(sorted(root.rglob("test_*.py")))
    if not files:
        files.extend(sorted(project.glob("test_*.py")))
    return files


def referenced_functions(module_name: str, test_files: list[Path]) -> set[str]:
    """粗略统计测试文件直接引用的函数名。

    识别两种写法：
        from pkg.mod import func
        import pkg.mod as mod; mod.func(...)

    覆盖率数据是主要依据；这个函数用于没有 coverage 时的退路，
    以及在提示词里提醒模型哪些函数已经测过。
    """
    referenced: set[str] = set()
    module_aliases: set[str] = set()

    for test_file in test_files:
        try:
            tree = ast.parse(test_file.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == module_name:
                for alias in node.names:
                    referenced.add(alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == module_name:
                        module_aliases.add(alias.asname or alias.name.split(".")[-1])

        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in module_aliases
            ):
                referenced.add(node.attr)

    return referenced
