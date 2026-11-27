# agentest 评估报告

- 模型：deepseek-v4-pro（anthropic）
- 修复轮数：2
- 时间：2026-11-27T16:24:16

## 种子 bug 检出

- 总计 5 个 bug
- 检出 5，漏检 0，编码了缺陷 0，测试无效 0
- 检出率 100%

| bug | 类别 | 结果 | 说明 |
| --- | --- | --- | --- |
| units.celsius_to_fahrenheit | 缺少偏移 | detected | buggy: 通过 8 失败 2 错误 0；correct: 通过 10 失败 0 错误 0 |
| units.fahrenheit_to_celsius | 公式错误 | detected | buggy: 通过 9 失败 1 错误 0；correct: 通过 10 失败 0 错误 0 |
| units.km_to_miles | 系数错误 | detected | buggy: 通过 20 失败 2 错误 0；correct: 通过 22 失败 0 错误 0 |
| units.classify_temperature | 边界错误 | detected | buggy: 通过 9 失败 1 错误 0；correct: 通过 10 失败 0 错误 0 |
| units.is_freezing | 边界错误 | detected | buggy: 通过 9 失败 1 错误 0；correct: 通过 10 失败 0 错误 0 |

## 误报（干净模块）

agent 在无 bug 模块上声称的疑似缺陷总数：0

## 变异测试分数

| 模块 | 杀死 | 存活 | 分数 |
| --- | --- | --- | --- |
| arithmetic | 9 | 2 | 82% |
| search | 18 | 5 | 78% |
| units | 16 | 0 | 100% |
| 合计 | | | 86% |

存活变异体：
- arithmetic: flip_boundary: value <= lo
- arithmetic: flip_boundary: value >= hi
- search: flip_boundary: n >= best
- search: replace_arithmetic: lo - hi
- search: flip_boundary: arr[mid] <= target
- search: replace_arithmetic: mid - 1
- search: replace_arithmetic: mid + 1
