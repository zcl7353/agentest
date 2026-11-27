"""bad_epoch_ratio 函数的单元测试。"""

from __future__ import annotations

import mne
import numpy as np

from eegqc.qc import bad_epoch_ratio


def make_epochs_from_ptp_uv(ptp_uv: np.ndarray, n_times: int = 5) -> mne.Epochs:
    """创建 Epochs，使每个通道的峰峰值等于给定的微伏值。

    ptp_uv 形状为 (n_epochs, n_channels)。
    """
    n_epochs, n_channels = ptp_uv.shape
    t = np.linspace(0.0, 1.0, n_times)
    data = (ptp_uv[:, :, None] * t[None, None, :]) / 1e6

    ch_names = [f"Ch{i}" for i in range(n_channels)]
    info = mne.create_info(ch_names, sfreq=100.0, ch_types="eeg")
    return mne.EpochsArray(data, info, verbose="ERROR")


def test_bad_epoch_ratio_no_epochs_exceed_threshold() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array([[50.0, 10.0, 20.0], [80.0, 70.0, 60.0]])
    )

    assert bad_epoch_ratio(epochs, 150.0) == 0.0


def test_bad_epoch_ratio_all_epochs_exceed_threshold() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array([[160.0, 20.0, 30.0], [151.0, 0.0, 0.0]])
    )

    assert bad_epoch_ratio(epochs, 150.0) == 1.0


def test_bad_epoch_ratio_mixed_epochs_returns_ratio() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array(
            [
                [200.0, 10.0, 20.0],
                [50.0, 60.0, 70.0],
                [160.0, 10.0, 20.0],
                [10.0, 20.0, 30.0],
            ]
        )
    )

    assert bad_epoch_ratio(epochs, 150.0) == 0.5


def test_bad_epoch_ratio_single_channel_above_threshold_marks_epoch() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array([[151.0, 20.0, 30.0], [10.0, 20.0, 30.0]])
    )

    assert bad_epoch_ratio(epochs, 150.0) == 0.5


def test_bad_epoch_ratio_multiple_channels_above_count_epoch_once() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array([[200.0, 180.0, 20.0], [10.0, 20.0, 30.0]])
    )

    assert bad_epoch_ratio(epochs, 150.0) == 0.5


def test_bad_epoch_ratio_zero_threshold_does_not_flag_zero_ptp() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array([[0.0, 0.0], [0.0, 0.0]])
    )

    assert bad_epoch_ratio(epochs, 0.0) == 0.0


def test_bad_epoch_ratio_negative_threshold_flags_all_epochs() -> None:
    epochs = make_epochs_from_ptp_uv(
        np.array([[0.0, 0.0], [5.0, 0.0]])
    )

    assert bad_epoch_ratio(epochs, -1.0) == 1.0


def test_bad_epoch_ratio_converts_volts_to_microvolts() -> None:
    data = np.array(
        [[[0.0, 200e-6], [0.0, 0.0], [0.0, 0.0]]]
    )
    info = mne.create_info(["Fz", "Cz", "Pz"], sfreq=100.0, ch_types="eeg")
    epochs = mne.EpochsArray(data, info, verbose="ERROR")

    assert bad_epoch_ratio(epochs, 150.0) == 1.0


# TODO: 可考虑补充 0 个 epoch 的边界行为测试。
# 当前不写该测试，因为 mne.EpochsArray 对空数据的行为未在项目中明确约定。
