import numpy as np

from app.processing.features import calculate_basic_features, extract_features


def test_calculate_basic_features() -> None:
    features = calculate_basic_features([1.0, 2.0, 3.0])
    assert features["mean"] == 2.0
    assert features["std"] > 0.0


def test_extract_features_detects_alpha_on_10_hz_signal() -> None:
    fs = 250.0
    time_axis = np.arange(int(fs * 2.0)) / fs
    alpha_signal = np.sin(2.0 * np.pi * 10.0 * time_axis)
    data = np.column_stack([alpha_signal, alpha_signal])

    features = extract_features(data, fs, ["O1", "O2"])

    assert features["alpha"] > features["theta"]
    assert features["alpha"] > features["beta"]
    assert features["alpha_beta"] > 10.0
    assert not np.isnan(features["alpha"])


def test_extract_features_falls_back_when_group_channels_are_missing() -> None:
    fs = 250.0
    data = np.ones((250, 2))

    features = extract_features(data, fs, ["X1", "X2"])

    assert features["used_channels"]["frontal_central"] == ["X1", "X2"]
    assert features["used_channels"]["posterior"] == ["X1", "X2"]
    assert features["used_channels"]["all"] == ["X1", "X2"]
    assert not any(
        np.isnan(features[name])
        for name in ["theta", "alpha", "beta", "alpha_beta", "theta_alpha"]
    )
