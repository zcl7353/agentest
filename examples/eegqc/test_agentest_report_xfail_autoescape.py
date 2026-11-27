"""eegqc.report 的单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from eegqc.report import write_report


def test_write_report_creates_file(tmp_path: Path) -> None:
    report = tmp_path / "report.html"
    write_report([], report)
    assert report.exists()
    assert report.stat().st_size > 0


def test_write_report_renders_html_structure(tmp_path: Path) -> None:
    report = tmp_path / "report.html"
    write_report([], report)
    html = report.read_text(encoding="utf-8")
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert "EEG 质控报告" in html
    assert "<table>" in html


def test_write_report_counts_ok_and_failed(tmp_path: Path) -> None:
    results = [
        {"file": "a.fif", "status": "ok"},
        {"file": "b.fif", "status": "failed"},
        {"file": "c.fif", "status": "unknown"},
    ]
    report = tmp_path / "report.html"
    write_report(results, report)
    html = report.read_text(encoding="utf-8")
    assert "共 3 个文件，成功 1 个，失败 2 个" in html


def test_write_report_renders_missing_fields_as_dash(tmp_path: Path) -> None:
    results = [{"file": "missing.fif", "status": "ok"}]
    report = tmp_path / "report.html"
    write_report(results, report)
    html = report.read_text(encoding="utf-8")
    assert html.count("<td>-</td>") == 4


@pytest.mark.xfail(
    reason="疑似缺陷: write_report 使用 jinja2.Template 默认未开启 autoescape，未转义 HTML 特殊字符"
)
def test_write_report_escapes_html_special_characters(tmp_path: Path) -> None:
    results = [{"file": "<b>bold</b>", "status": "ok"}]
    report = tmp_path / "report.html"
    write_report(results, report)
    html = report.read_text(encoding="utf-8")
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html


def test_write_report_applies_failed_class_for_failed_status(tmp_path: Path) -> None:
    results = [{"file": "bad.fif", "status": "failed"}]
    report = tmp_path / "report.html"
    write_report(results, report)
    html = report.read_text(encoding="utf-8")
    assert '<td class="failed">failed</td>' in html


def test_write_report_accepts_str_path(tmp_path: Path) -> None:
    path_str = str(tmp_path / "report.html")
    write_report([], path_str)
    assert Path(path_str).exists()


def test_write_report_empty_results(tmp_path: Path) -> None:
    report = tmp_path / "report.html"
    write_report([], report)
    html = report.read_text(encoding="utf-8")
    assert "共 0 个文件，成功 0 个，失败 0 个" in html
    assert html.count("<tr>") == 1


def test_write_report_overwrites_existing_file(tmp_path: Path) -> None:
    report = tmp_path / "report.html"
    report.write_text("old", encoding="utf-8")
    write_report([], report)
    html = report.read_text(encoding="utf-8")
    assert html != "old"
    assert "EEG 质控报告" in html


def test_write_report_missing_parent_directory_raises(tmp_path: Path) -> None:
    report = tmp_path / "nonexistent" / "report.html"
    with pytest.raises(FileNotFoundError):
        write_report([], report)
