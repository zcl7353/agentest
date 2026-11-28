# agentest

面向 Python 项目的测试生成与自愈 agent。

读取模块源码和基线覆盖率，让 LLM 生成 pytest 测试，在沙箱里执行；失败后先分类，再决定修复测试、记录疑似缺陷还是停止，最后输出结构化报告。

多数“LLM 写测试”的工具止步于生成。这个项目把执行反馈接进循环，并且明确区分“测试写错”和“产品有缺陷”，避免通过放宽断言让测试变绿。

## 当前状态

第 1 周 MVP，已跑通完整闭环：

- AST 提取模块级公开函数、签名、docstring；
- 用项目现有测试测量基线覆盖率，只挑未覆盖的函数；
- LLM 生成完整 pytest 文件；
- 子进程运行 pytest，junit xml 解析结果；
- 按失败类型分类：`test_bug` / `product_bug` / `assertion_mismatch` / `collection_error` / `timeout` / `expected_failure`；
- 只对可修复的失败进入下一轮，限制轮数、token 和无进展重复；
- 输出 JSON + Markdown 报告，记录每轮结果、分类、疑似缺陷和 token 用量。

## 在 eegqc 上的首批结果

真实运行（deepseek-v4-pro，经 Anthropic 兼容代理），产物在 [examples/eegqc/](examples/eegqc/)：

| 模块 | 目标函数 | 轮次 | 结果 | 报告 token |
| --- | --- | --- | --- | --- |
| eegqc.config | load_config | 1 | 9 个测试全部通过 | 7,417 |
| eegqc.report | write_report | 1 | 10 个测试全部通过 | 5,541 |
| eegqc.qc | bad_epoch_ratio | 1 | 8 个测试全部通过 | 10,053 |

把这三份测试和 eegqc 现有测试一起跑，函数覆盖率从 4/11 提升到 7/11，新增覆盖 `load_config`、`write_report`、`bad_epoch_ratio`。

另一轮 `write_report` 运行在第 1 轮出现断言失败：agent 判断为疑似缺陷，第 2 轮把测试标记为 `xfail` 并保留断言。这个缺陷是真实的：`write_report` 使用 `jinja2.Template`，Jinja2 的 `autoescape` 默认为 `False`，文件名中的 HTML 不会被转义，与模块 docstring 的说法不一致。生成的测试见 [examples/eegqc/test_agentest_report_xfail_autoescape.py](examples/eegqc/test_agentest_report_xfail_autoescape.py)。

生成结果有随机性，不同运行覆盖的边界不同。第 3 周的评估 harness 会量化这种波动。

## 工作流程

```
analyze ──> 基线覆盖率 ──> 未覆盖函数清单
                                  │
                                  v
                           LLM 生成测试 ──> pytest 沙箱
                                  ^               │
                                  │               v
                                  └── 修复 <── 失败分类
                                                 │
                                                 └── product_bug ──> 记录，不修复
```

状态机是确定性的，不依赖模型决定下一步。分类规则、修复轮数、token 上限都在代码里，便于评估和复现。

## 快速开始

安装：

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows
pip install -e ".[dev]"
```

先看哪些函数没有被测试覆盖：

```bash
agentest analyze E:/pyproject/eegqc \
  --python E:/pyproject/eegqc/.venv/Scripts/python.exe
```

生成并修复测试：

```bash
# Anthropic（读取 ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / ANTHROPIC_BASE_URL）
agentest run E:/pyproject/eegqc \
  --python E:/pyproject/eegqc/.venv/Scripts/python.exe \
  --module eegqc.qc --provider anthropic --model claude-opus-5-5

# OpenAI 兼容接口（DeepSeek、智谱、Moonshot 等）
set AGENTEST_API_KEY=...
set AGENTEST_BASE_URL=https://api.deepseek.com/v1
agentest run E:/pyproject/eegqc ^
  --python E:/pyproject/eegqc/.venv/Scripts/python.exe ^
  --module eegqc.config --provider openai --model deepseek-chat
```

`--python` 要指向被测项目自己的环境，生成的测试会在这个环境里执行。agentest 本身只依赖 `anthropic`，测试与覆盖率由被测环境提供。

## 输出

默认写入 `<项目>/.agentest/`：

```
.agentest/
  baseline/baseline_coverage.json
  runs/<时间>_<模块>/test_agentest_<模块>.py
  after/<时间>_<模块>/baseline_coverage.json
  run_report.json
  run_report.md
```

报告字段包括目标函数、基线覆盖、覆盖率增量、每轮通过/失败数量、失败分类、疑似缺陷、token 消耗和耗时。

`--out` 传相对路径时按被测项目根目录解析。

## 设计决策

**子进程 + junit xml。** 生成代码可能死循环或污染全局状态，子进程可以超时强杀；junit 是 pytest 自带的结构化输出，比解析控制台文本稳定。被测项目用自己的 Python 环境运行，agentest 环境不需要装 mne、pandas 等依赖。

**按函数体判断覆盖。** `def` 所在行在 import 时就会执行，只看这一行会把所有函数误判为已覆盖。覆盖率只统计函数体行；单行函数无法区分，保守地算作未覆盖。

**失败分类先于修复。** 断言失败不能直接当作“测试写错”：修复提示词要求保留断言，确认产品缺陷时用 `xfail` 标记。异常抛在被测代码里时分类为 `product_bug`，只记录、不修复。

**确定性状态机，不用 agent 框架。** 生成、执行、分类、修复四步的控制流是固定的，用框架反而掩盖了真正需要评估的部分。LLM 只负责写测试和改测试，边界清晰。

**成本控制。** 每轮记录 token；连续两轮测试代码和失败数量完全相同就停止；修复轮数默认 2；单次生成默认 16000 tokens，推理模型的思考内容也占这个额度，返回空代码时报告会说明原因，不会写空文件误判成收集错误。

## 目录结构

```
src/agentest/
  parse/        AST 提取、模块定位、测试引用分析
  llm/          LLM 接口、Anthropic / OpenAI 兼容适配器、脚本化测试替身
  sandbox/      子进程执行、junit 解析、覆盖率测量
  agent/        提示词、失败分类、生成-修复循环
  eval/         评估 harness：变异引擎、语料、检出、变异分数、编排
  report.py     JSON / Markdown 报告
  cli.py        analyze / run / eval 三个子命令
benchmarks/     种子 bug 语料与正确代码
tests/          单元测试与端到端测试（用脚本化 LLM，不访问网络）
```

## 评估 harness

`agentest eval` 用两套测量回答"生成的测试到底有没有用"，语料在 [benchmarks/](benchmarks/)，详情见 [benchmarks/README.md](benchmarks/README.md)。

```bash
agentest eval --provider anthropic --rounds 2

# 只测部分 bug；加 --ablate 输出"无修复 vs 有修复"对比
agentest eval --bugs arithmetic.safe_divide --skip-mutation
agentest eval --ablate
```

输出 `eval_report.json` 和 `eval_report.md`，包含：

- **种子 bug 检出率**：对语料里的已知缺陷函数生成测试，用差分测试判定 detected / missed / encoded / invalid（当前 11 个 bug）。
- **误报率**：在干净模块上跑 agent，统计它错误声称的疑似缺陷数。
- **变异测试分数**：5 条规则生成变异体，统计生成测试杀死的比例。
- **消融**：`--ablate` 时对比无修复基线，证明修复循环的价值。

`encoded` 是测试生成的特有失败模式：agent 读了 buggy 代码后把错误的实际行为写进断言。差分测试判定独立于 agent 自己的分类器，以正确版本作为外部 oracle。

### 实测结果（deepseek-v4-pro）

两次真实运行记录在 [examples/eval/](examples/eval/)：

| 提示词 | 检出率 | 误报 | 变异分数 |
| --- | --- | --- | --- |
| 初版 | 0%（0/6） | 0 | 71% |
| 优化后（以 docstring 契约为准 + 边界覆盖） | 100%（6/6） | 0 | 79% |

初版 0% 的根因：模型照抄实现、不覆盖边界。评估 harness 把这一短板量化出来，提示词优化后检出率到 100%。

后续把语料从 6 个扩到 11 个，新增的 5 个 `units` 模块 bug 由项目作者本人编写（缺少偏移、公式错误、系数用反、边界错误）。扩充后 5/5 检出，误报 0，`units` 变异测试分数 100%，报告见 [examples/eval/report_units_expansion.md](examples/eval/report_units_expansion.md)。语料仍属小样本，数字用于演示 harness 工作方式。

## 路线图

- 第 2 周：失败分类加入 LLM 复核；支持类方法与 fixture；批量模块执行与并发。
- 第 3 周：评估 harness（已完成核心：种子 bug 检出 + 变异测试 + 消融）。
- 第 4 周：在第二个真实项目上验证泛化；README 补评估数字和演示录屏；GitHub Actions 跑自测。

## 限制

- 只处理模块顶层函数，类方法暂不支持。
- 生成质量依赖模型能力，提示词只约束格式和禁止事项。
- 项目没有现成测试或未安装 coverage 时，退化为测试全部公开函数。
- 当前不修改被测项目仓库，生成的测试单独放在 `.agentest/runs/` 下，人工确认后再合并。

## 开发

```bash
pytest
```

端到端测试使用 `ScriptedClient` 模拟两轮 LLM 回复，真实执行 pytest 子进程，不产生 API 费用。
