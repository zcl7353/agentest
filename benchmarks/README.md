# 评估语料

两套互补的测量，共同回答"生成的测试到底有没有用"：

1. **种子 bug 检出率**：在已知缺陷的代码上跑 agent，看测试能否抓到缺陷。
2. **变异测试分数**：在正确代码上做单点变异，看测试能否杀死行为变化。

## 种子 bug 语料

`corpuslib/` 是正确代码（纯标准库），`bugs.py` 里每个 bug 是某个正确函数的一个已知缺陷变体。

| bug id | 函数 | 类别 |
| --- | --- | --- |
| arithmetic.safe_divide | safe_divide | 缺少边界检查（除 0 没抛 ValueError） |
| arithmetic.clamp | clamp | 边界返回值写反 |
| search.find_max | find_max | 初始值错误（全负数返回 0） |
| search.binary_search | binary_search | 上界越界 |
| search.count_occurrences | count_occurrences | 循环范围少一个 |
| search.is_sorted | is_sorted | 比较方向写反 |
| units.celsius_to_fahrenheit | celsius_to_fahrenheit | 缺少偏移（忘记 +32） |
| units.fahrenheit_to_celsius | fahrenheit_to_celsius | 公式错误（5/9 写成 4/9） |
| units.km_to_miles | km_to_miles | 系数用反 |
| units.classify_temperature | classify_temperature | 边界错误（0°C 分错类） |
| units.is_freezing | is_freezing | 边界错误（`<` 代替 `<=`） |

每个 bug 的 `description` 标注了缺陷类别，`buggy_source` 是缺陷版本的函数源码。`units` 模块的 5 个 bug 由项目作者本人编写，用于练习缺陷分类与语料扩充。

新增 bug 时遵守两条规则：`buggy_source` 是完整函数，函数名和参数与正确版本一致；docstring 保持正确版本的原文，只改函数体。

## 差分测试判定（differential testing）

差分测试是常见的软件测试技术：把同一份输入交给两个实现，比较输出是否一致，常用于编译器、数据库、协议实现。这里把“输入”换成生成的测试，把两个实现换成正确版本和注入 bug 的版本。

对每个 bug，agent 为 buggy 版本生成测试，同一份测试分别在正确版本和 buggy 版本上运行，按结果分类：

| 结果 | buggy 上 | 正确上 | 含义 |
| --- | --- | --- | --- |
| detected | 失败 | 通过 | 测试抓到了缺陷 |
| missed | 通过 | 通过 | 测试没触及缺陷路径 |
| encoded | 通过 | 失败 | 测试把缺陷行为写成了预期 |
| invalid | 失败 | 失败 | 测试本身写错 |

`encoded` 是测试生成的特有失败模式：agent 读了 buggy 代码后，可能把错误的实际行为当作预期。差分测试判定独立于 agent 自己的分类器，以正确版本作为外部 oracle。

四个结果标签（detected / missed / encoded / invalid）是项目自己的操作定义，不是行业标准术语；面试时先讲“差分测试”，再解释这四类怎么分。

两侧都用 `--runxfail` 运行：agent 把缺陷标记为 `xfail` 时，断言真值仍会在 buggy 侧表现为失败，因此「agent 标记了缺陷」也会计为 detected，不会误判成 missed。

### 和变异测试的区别

两者都会改动代码、运行测试、看测试是否失败，机制上有重叠。区别在于：

- 变异测试自动生成大量小改动（`>` 变 `>=`、`+` 变 `-`），用杀死比例衡量测试套件对行为变化的敏感度。变异体不一定是真实缺陷，可能存在语义等价的变异。
- 种子 bug 是手工注入的、语义完整的真实缺陷，正确版本作为 oracle，判定测试能不能抓到这类具体缺陷。
- 种子 bug 数量少、贴近真实；变异测试覆盖广、粒度细。两者互补，项目两个都保留。

可以把种子 bug 看成手工编写、语义完整的变异体，但报告时不要把它和变异分数混为一谈。

## 变异测试

变异引擎在 [src/agentest/eval/mutate.py](../src/agentest/eval/mutate.py)，五个规则：比较方向取反、边界取反、相等取反、算术运算替换、条件取反。每个变异体只改一处；把变异体写回模块文件，跑生成测试，失败即"杀死"。存活变异体越多，测试对行为变化越不敏感。

## 已知局限

- 变异测试用有限算子，无法表达"删一行"这类结构性缺陷（如 safe_divide 的缺守卫），这类缺陷由种子 bug 语料覆盖。
- 变异体可能行为等价（存活但无害），当前只报告分数，不做等价性过滤。
- 检出率对模型敏感：docstring 与代码矛盾时，模型可能按实现镜像写测试（见 safe_divide 的 encoded 案例）。
