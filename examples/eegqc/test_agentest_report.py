"""write_report 函数的单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from eegqc.report import write_report


def test_write_report_creates_file(tmp_path: Path) -> None:
    report_path = tmp_path / "report.html"

    write_report([{"status": "ok"}], report_path)

    assert report_path.exists()
    assert report_path.is_file()


def test_write_report_counts_ok_and_failed(tmp_path: Path) -> None:
    results = [
        {"file": "a.edf", "status": "ok"},
        {"file": "b.edf", "status": "failed"},
        {"file": "c.edf", "status": "failed"},
    ]
    report_path = tmp_path / "report.html"

    write_report(results, report_path)

    text = report_path.read_text(encoding="utf-8")
    assert "共 3 个文件，成功 1 个，失败 2 个" in text


def test_write_report_missing_optional_fields_are_dashes(tmp_path: Path) -> None:
    results = [{"file": "sub-01.edf", "status": "ok"}]
    report_path = tmp_path / "report.html"

    write_report(results, report_path)

    text = report_path.read_text(encoding="utf-8")
    assert text.count("<td>-</td>") == 4


def test_write_report_failed_rows_get_failed_css_class(tmp_path: Path) -> None:
    results = [
        {"file": "bad.edf", "status": "failed"},
        {"file": "good.edf", "status": "ok"},
    ]
    report_path = tmp_path / "report.html"

    write_report(results, report_path)

    text = report_path.read_text(encoding="utf-8")
    assert '<td class="failed">failed</td>' in text
    assert '<td class="">ok</td>' in text


def test_write_report_empty_results_has_zero_summary(tmp_path: Path) -> None:
    report_path = tmp_path / "empty.html"

    write_report([], report_path)

    text = report_path.read_text(encoding="utf-8")
    assert "共 0 个文件，成功 0 个，失败 0 个" in text
    assert "<table>" in text


def test_write_report_accepts_string_path(tmp_path: Path) -> None:
    report_path = tmp_path / "str_report.html"

    write_report([{"status": "ok"}], str(report_path))

    assert report_path.exists()
    assert "EEG 质控报告" in report_path.read_text(encoding="utf-8")


def test_write_report_overwrites_existing_file(tmp_path: Path) -> None:
    report_path = tmp_path / "report.html"
    report_path.write_text("old content", encoding="utf-8")

    write_report([{"status": "ok"}], report_path)

    text = report_path.read_text(encoding="utf-8")
    assert "old content" not in text
    assert "EEG 批处理质控报告" in text


def test_write_report_directory_path_raises(tmp_path: Path) -> None:
    dir_path = tmp_path / "report_dir"
    dir_path.mkdir()

    with pytest.raises((IsADirectoryError, PermissionError)):
        write_report([{"status": "ok"}], dir_path)


def test_write_report_none_results_raises_type_error(tmp_path: Path) -> None:
    with pytest.raises(TypeError):
        write_report(None, tmp_path / "none.html")


def test_write_report_non_dict_row_raises_attribute_error(tmp_path: Path) -> None:
    with pytest.raises(AttributeError):
        write_report([None], tmp_path / "bad_row.html")
