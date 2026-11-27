# agentest 评估报告

- 模型：deepseek-v4-pro（anthropic）
- 修复轮数：2
- 时间：2026-11-25T09:57:42

## 种子 bug 检出

- 总计 6 个 bug
- 检出 0，漏检 4，编码了缺陷 2，测试无效 0
- 检出率 0%

| bug | 类别 | 结果 | 说明 |
| --- | --- | --- | --- |
| arithmetic.safe_divide | 缺少边界检查 | encoded | buggy: 通过 10 失败 0 错误 0；correct: 通过 9 失败 1 错误 0 |
| arithmetic.clamp | 边界返回值写反 | missed | buggy: 通过 8 失败 0 错误 0；correct: 通过 10 失败 0 错误 0 |
| search.find_max | 初始值错误 | missed | buggy: 通过 9 失败 0 错误 0；correct: 通过 10 失败 0 错误 0 |
| search.binary_search | 越界错误 | encoded | buggy: 通过 8 失败 0 错误 0；correct: 通过 8 失败 2 错误 0 |
| search.count_occurrences | 越界错误 | missed | buggy: 通过 9 失败 0 错误 0；correct: 通过 10 失败 0 错误 0 |
| search.is_sorted | 条件取反 | missed | buggy: 通过 9 失败 0 错误 0；correct: 通过 10 失败 0 错误 0 |

## 误报（干净模块）

agent 在无 bug 模块上声称的疑似缺陷总数：0

## 变异测试分数

| 模块 | 杀死 | 存活 | 分数 |
| --- | --- | --- | --- |
| arithmetic | 9 | 2 | 82% |
| search | 15 | 8 | 65% |
| 合计 | | | 71% |

存活变异体：
- arithmetic: flip_boundary: value <= lo
- arithmetic: flip_boundary: value >= hi
- search: flip_boundary: n >= best
- search: replace_arithmetic: len(arr) + 1
- search: flip_boundary: lo < hi
- search: negate_condition: if not arr[mid] < target:
    lo = mid + 1
else:
    hi =...
- search: invert_direction: arr[mid] > target
- search: flip_boundary: arr[mid] <= target
- search: replace_arithmetic: mid - 1
- search: replace_arithmetic: mid + 1
