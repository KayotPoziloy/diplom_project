from __future__ import annotations

import numpy as np
from scipy import signal


def pass_through_filter(samples: np.ndarray) -> np.ndarray:
    return np.asarray(samples, dtype=float)


def bandpass_filter(
    data: np.ndarray,
    fs: float,
    low: float = 1.0,
    high: float = 40.0,
    order: int = 4,
) -> np.ndarray:
    array = _as_2d_array(data)
    if array.size == 0:
        return array.copy()

    nyquist = _nyquist(fs)
    safe_low = max(float(low), 0.01)
    safe_high = min(float(high), nyquist - 1.0) if high >= nyquist else float(high)
    if safe_high <= safe_low:
        return array.copy()

    sos = signal.butter(
        order,
        [safe_low, safe_high],
        btype="bandpass",
        fs=fs,
        output="sos",
    )
    return _safe_sos_filter(sos, array)


def notch_filter(
    data: np.ndarray,
    fs: float,
    freq: float = 50.0,
    quality: float = 30.0,
) -> np.ndarray:
    array = _as_2d_array(data)
    if array.size == 0:
        return array.copy()

    nyquist = _nyquist(fs)
    if freq <= 0 or freq >= nyquist:
        return array.copy()

    b, a = signal.iirnotch(w0=float(freq), Q=float(quality), fs=fs)
    return _safe_ba_filter(b, a, array)


def preprocess_window(data: np.ndarray, fs: float) -> np.ndarray:
    notched = notch_filter(data, fs)
    return bandpass_filter(notched, fs)


def _as_2d_array(data: np.ndarray) -> np.ndarray:
    array = np.asarray(data, dtype=float)
    if array.ndim != 2:
        raise ValueError("data must have shape (samples, channels)")
    return array


def _nyquist(fs: float) -> float:
    if fs <= 0:
        raise ValueError("fs must be positive")
    return float(fs) / 2.0


def _safe_sos_filter(sos: np.ndarray, data: np.ndarray) -> np.ndarray:
    try:
        return signal.sosfiltfilt(sos, data, axis=0)
    except ValueError:
        return signal.sosfilt(sos, data, axis=0)


def _safe_ba_filter(b: np.ndarray, a: np.ndarray, data: np.ndarray) -> np.ndarray:
    try:
        return signal.filtfilt(b, a, data, axis=0)
    except ValueError:
        return signal.lfilter(b, a, data, axis=0)
