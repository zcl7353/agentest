"""config 模块 load_config 的单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from eegqc.config import load_config


def _write_yaml(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    return path


def test_load_config_empty_file_returns_defaults(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "")
    cfg = load_config(path)

    assert cfg.preprocess.l_freq == 0.5
    assert cfg.preprocess.h_freq == 30.0
    assert cfg.preprocess.resample is None
    assert cfg.preprocess.reference == "average"
    assert cfg.qc.peak_to_peak_uv == 150.0
    assert cfg.qc.flat_std_uv == 0.5


def test_load_config_partial_preprocess_overrides_only_given_field(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "preprocess:\n  l_freq: 1.0\n")
    cfg = load_config(path)

    assert cfg.preprocess.l_freq == 1.0
    assert cfg.preprocess.h_freq == 30.0
    assert cfg.preprocess.resample is None
    assert cfg.preprocess.reference == "average"
    assert cfg.qc.peak_to_peak_uv == 150.0


def test_load_config_partial_qc_overrides_only_given_field(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "qc:\n  flat_std_uv: 2.0\n")
    cfg = load_config(path)

    assert cfg.qc.flat_std_uv == 2.0
    assert cfg.qc.peak_to_peak_uv == 150.0
    assert cfg.preprocess.l_freq == 0.5


def test_load_config_full_custom_values(tmp_path: Path) -> None:
    path = _write_yaml(
        tmp_path,
        """
preprocess:
  l_freq: 1.5
  h_freq: 40.0
  resample: 250.0
  reference: "REST"
qc:
  peak_to_peak_uv: 200.0
  flat_std_uv: 1.0
""",
    )
    cfg = load_config(path)

    assert cfg.preprocess.l_freq == 1.5
    assert cfg.preprocess.h_freq == 40.0
    assert cfg.preprocess.resample == 250.0
    assert cfg.preprocess.reference == "REST"
    assert cfg.qc.peak_to_peak_uv == 200.0
    assert cfg.qc.flat_std_uv == 1.0


def test_load_config_accepts_string_path(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "qc:\n  peak_to_peak_uv: 300.0\n")
    cfg = load_config(str(path))

    assert cfg.qc.peak_to_peak_uv == 300.0


def test_load_config_unknown_top_level_field_raises_value_error(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "unknown_section:\n  key: value\n")

    with pytest.raises(ValueError, match="unknown_section"):
        load_config(path)


def test_load_config_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    missing = tmp_path / "missing.yaml"

    with pytest.raises(FileNotFoundError):
        load_config(missing)


def test_load_config_invalid_yaml_raises_yaml_error(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "preprocess: [")

    with pytest.raises(yaml.YAMLError):
        load_config(path)


def test_load_config_preprocess_unknown_field_raises_type_error(tmp_path: Path) -> None:
    path = _write_yaml(tmp_path, "preprocess:\n  unexpected_field: 1.0\n")

    with pytest.raises(TypeError, match="unexpected_field"):
        load_config(path)
