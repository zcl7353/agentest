"""提示词模板。

约束写得具体：只输出代码、不改被测代码、不联网、断言要有依据。
这些约束直接决定生成结果能否被沙箱直接执行。
"""

from __future__ import annotations

from agentest.agent.classify import Verdict
from agentest.parse.extract import FunctionInfo, ModuleInfo
from agentest.sandbox.runner import RunResult

MAX_SOURCE_CHARS = 30_000
MAX_TESTS_CHARS = 6_000
MAX_FAILURE_CHARS = 5_000

SYSTEM = """你是一名资深 Python 测试工程师，负责为真实项目补充 pytest 单元测试。

硬性要求：
1. 只输出一个完整的 Python 代码块，不要输出解释、前言或后续建议。
2. 测试必须能直接用 `python -m pytest <文件>` 运行，不访问网络、不读取项目外的文件。
3. 只调用被测模块公开的函数，不修改被测模块的代码。
4. 构造数据时使用项目已有依赖（如 numpy、mne），确保 API 调用正确。
5. 每个测试只验证一个行为，断言要具体，不要只断言"不报错"。
6. 预期行为以 docstring 和函数的语义约定为准，不要照抄当前实现的输出。发现 docstring 与实现矛盾时，按 docstring 写断言，不要迁就实现。
7. 必须覆盖边界情况：空输入、0、负数、恰好等于阈值、不存在的元素、最后一个元素。这些边界最能暴露 off-by-one、条件取反、初始值错误等缺陷。
8. 不确定预期行为时不要编造断言；跳过该函数，或在注释中写明 TODO。
9. 不使用 pytest 插件，不写 `if __name__ == "__main__"`。
"""


def _function_block(function: FunctionInfo) -> str:
    lines = [f"- {function.signature}" + (f" -> {function.returns}" if function.returns else "")]
    if function.docstring:
        doc = function.docstring.replace("\n", "\n  ")
        lines.append(f"  docstring:\n  {doc}")
    return "\n".join(lines)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...（已截断）"


def build_generate_prompt(
    module: ModuleInfo,
    targets: list[FunctionInfo],
    existing_tests: str,
) -> str:
    target_lines = "\n".join(_function_block(f) for f in targets)
    existing = (
        f"\n项目现有测试（只作为风格参考，不要重复已覆盖的断言）：\n```python\n"
        f"{_clip(existing_tests, MAX_TESTS_CHARS)}\n```\n"
        if existing_tests
        else "\n项目目前没有测试文件。\n"
    )
    return f"""请为模块 `{module.module_name}` 编写 pytest 测试。

需要覆盖的函数：
{target_lines}

被测模块源码（文件：{module.path.name}）：
```python
{_clip(module.source, MAX_SOURCE_CHARS)}
```
{existing}
要求：
- 从 `{module.module_name}` 导入被测函数。
- 测试函数名以 `test_` 开头，每个测试只覆盖一个行为。
- 最多写 10 个测试，优先覆盖边界条件和异常路径。
- 先读每个函数的 docstring 确定契约，再据此写断言；不要用"代码当前返回什么"反推预期值。
- 对数值函数覆盖：0、负数、空列表、恰好等于阈值、最小值/最大值。
- 对查找/判断函数覆盖：目标不存在、目标在首/末位置、空输入。
- 只输出一个 ```python 代码块，里面是完整的测试文件。
"""


def build_repair_prompt(
    module: ModuleInfo,
    test_code: str,
    result: RunResult,
    verdicts: dict[str, Verdict],
) -> str:
    verdict_lines = "\n".join(
        f"- {name}: {verdict.category}，{verdict.reason}"
        for name, verdict in verdicts.items()
    ) or "- 未识别出具体分类，请根据失败输出自行判断。"
    return f"""上一轮生成的测试文件运行失败，请修复。

失败分类：
{verdict_lines}

失败输出（已截断）：
```
{_clip(result.output, MAX_FAILURE_CHARS)}
```

当前测试文件：
```python
{test_code}
```

被测模块源码：
```python
{_clip(module.source, MAX_SOURCE_CHARS)}
```

修复规则：
1. 只修改测试代码，不修改被测模块。
2. 分类为 `test_bug` 或 `collection_error` 时，修复导入、参数、数据构造等错误。
3. 分类为 `assertion_mismatch` 时，不要为了让测试通过而放宽或删除断言。如果确认被测代码有缺陷，保留断言并把测试标记为 `@pytest.mark.xfail(reason="疑似缺陷: ...")`；否则修正预期值，并在注释里写明依据。
4. 分类为 `product_bug` 时保留测试，用 `@pytest.mark.xfail` 标记，不要掩盖缺陷。
5. 输出完整的测试文件，只放在一个 ```python 代码块中。
"""
