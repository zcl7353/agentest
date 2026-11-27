# 评估结果

两次真实运行（deepseek-v4-pro，经 Anthropic 兼容代理），展示评估 harness 如何驱动提示词优化。

| 报告 | 提示词 | 检出率 | 说明 |
| --- | --- | --- | --- |
| [report_baseline_prompt.md](report_baseline_prompt.md) | 初版 | 0%（0/6） | 模型照抄实现，未覆盖边界 |
| [report_tuned_prompt.md](report_tuned_prompt.md) | 优化后 | 100%（6/6） | 以 docstring 契约为准 + 边界覆盖 |

## 基线的问题

初版提示词只要求「每个测试验证一个行为」，没有说明预期行为的来源。结果：

- `safe_divide`：模型写 TODO 点出 docstring 与实现矛盾，仍按实现镜像写 `pytest.raises(ZeroDivisionError)`，判为 encoded。
- `clamp`、`find_max`：没测严格越界值 / 全负数，判为 missed。

## 两个修复

1. **提示词**：明确「预期行为以 docstring 和语义约定为准，不要照抄实现；发现矛盾按 docstring 写断言」，并要求覆盖空输入、0、负数、恰好等于阈值、不存在元素、末尾元素。
2. **oracle**：两侧都用 `--runxfail` 跑，忽略 xfail 标记看断言真值。agent 把缺陷标记为 xfail 时（例如 clamp 写「疑似缺陷: 下界外返回错误」），此前被误判成 missed，现在正确计为 detected。

## 最终指标

- 种子 bug 检出率 100%（6/6），误报 0（干净模块上 agent 没有声称任何疑似缺陷）
- 变异测试分数 79%（arithmetic 82%，search 78%）

## 扩充语料（units 模块）

在 6 个初始 bug 的基础上，项目作者本人新增了 5 个 `units` 模块的 bug，覆盖缺少偏移、公式错误、系数用反、边界错误四类。报告见 [report_units_expansion.md](report_units_expansion.md)。

- 5 个新 bug 全部检出（5/5），误报 0
- `units` 模块变异测试分数 100%（16 个变异体全部杀死）
- 报告里的变异表包含 arithmetic / search / units 三个模块，合计 86%；这是因为当时 CLI 的 `--module` 参数有一个默认值追加问题，已修复并补了回归测试

这次扩充也验证了差分 oracle 对 xfail 的处理：模型在 `classify_temperature` 上写了 `@pytest.mark.xfail(reason="疑似缺陷: docstring 约定 0 为 'mild'，实现用 <=0 将 0 归为 'cold'")`，评估时用 `--runxfail` 看到了底层断言，正确计为 detected。

## 单 bug 验证（deepseek-chat）

项目作者使用自己申请的 DeepSeek API key，通过 `--provider openai` 跑了一次单 bug 评估：`units.classify_temperature` 检出 1/1，误报 0。报告见 [report_single_bug_deepseek_chat.md](report_single_bug_deepseek_chat.md)。这次运行同时验证了工具不依赖 Claude Code 的代理，换用普通 OpenAI 兼容接口也能工作。

## 局限

- 语料现在是 11 个 bug，仍属小样本，数字用于演示 harness 工作方式，不代表泛化到任意项目。
- 检出率对模型和提示词都敏感；这套 harness 的价值在于把这种敏感变成可测量、可回归的指标，而不是给出一个绝对分数。
- 修复循环消融（`--ablate`）在当前语料上区分度有限，因为优化后的提示词多数一轮通过；消融更有意义的场景是首轮测试有导入/收集错误的情况。
