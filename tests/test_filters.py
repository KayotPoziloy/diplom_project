import numpy as np

from app.processing.filters import bandpass_filter, notch_filter, preprocess_window


def test_filters_keep_shape_and_do_not_create_nan() -> None:
    rng = np.random.default_rng(42)
    data = rng.normal(size=(500, 4))

    for filtered in (
        notch_filter(data, fs=250.0),
        bandpass_filter(data, fs=250.0),
        preprocess_window(data, fs=250.0),
    ):
        assert filtered.shape == data.shape
        assert not np.isnan(filtered).any()


def test_filters_handle_short_windows() -> None:
    data = np.array([[1.0, 2.0], [1.5, 1.7], [1.2, 1.9]])

    filtered = preprocess_window(data, fs=250.0)

    assert filtered.shape == data.shape
    assert not np.isnan(filtered).any()


def test_bandpass_lowers_high_frequency_near_nyquist() -> None:
    data = np.ones((20, 2))

    filtered = bandpass_filter(data, fs=80.0, high=40.0)

    assert filtered.shape == data.shape
    assert not np.isnan(filtered).any()
