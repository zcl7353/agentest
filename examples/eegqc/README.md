# eegqc 实测产物

这些文件由 agentest 在真实项目 eegqc 上生成，复制过来时未改动内容。被测项目 eegqc 不在本仓库内。

| 文件 | 目标函数 | 运行结果 |
| --- | --- | --- |
| `test_agentest_config.py` | `load_config` | 9 个测试，1 轮通过 |
| `test_agentest_qc.py` | `bad_epoch_ratio` | 8 个测试，1 轮通过 |
| `test_agentest_report.py` | `write_report` | 10 个测试，1 轮通过 |
| `test_agentest_report_xfail_autoescape.py` | `write_report` | 第 1 轮发现断言分歧，第 2 轮标记 xfail |
| `report_qc.md` | `bad_epoch_ratio` | 对应的运行报告 |
| `report_report.md` | `write_report` | 对应的运行报告（通过的那次） |

## autoescape 缺陷

`test_agentest_report_xfail_autoescape.py` 里有一个标了 `xfail` 的测试：

```python
@pytest.mark.xfail(reason="疑似缺陷: write_report 使用 jinja2.Template 默认未开启 autoescape")
def test_write_report_escapes_html_special_characters(tmp_path):
    ...
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
```

eegqc 的 `report.py` 用 `jinja2.Template(TEMPLATE)` 渲染 HTML，Jinja2 的 `autoescape` 默认是 `False`，所以 `{{ r.file }}` 会把文件名里的 `<b>` 原样写进页面。模块 docstring 声称不会漏掉转义，与实际行为不符。

agent 没有删掉或放宽这个断言，而是把它标成 xfail，并在报告里列为疑似缺陷，留给人工确认。用 eegqc 自己的环境可以直接复现：

```python
from jinja2 import Template
Template("{{ x }}").render(x="<b>bold</b>")
# 输出 '<b>bold</b>'，不是转义后的 &lt;b&gt;
```

## 覆盖率

把前三个测试文件与 eegqc 现有测试一起运行，11 个函数中已覆盖的数量从 4 个增加到 7 个，新增 `load_config`、`write_report`、`bad_epoch_ratio`。

## 注意

报告里的测试路径是原始运行目录。示例文件复制后统一加了 `test_agentest_` 前缀，文件内容与生成时一致。

生成结果有随机性。同一模块的不同次运行可能覆盖不同边界，`test_agentest_report.py` 和 `test_agentest_report_xfail_autoescape.py` 就是两次运行的不同产物。评估 harness 需要把这种波动量化，不能只看单次结果。
