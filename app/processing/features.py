from __future__ import annotations

import numpy as np
from scipy import signal

EPSILON = 1e-12

FRONTAL_CENTRAL_CHANNELS = {"Fp1", "Fp2", "F3", "F4", "Fz", "C3", "C4", "Cz"}
POSTERIOR_CHANNELS = {"P3", "P4", "Pz", "O1", "O2", "Oz"}


def calculate_basic_features(samples: np.ndarray) -> dict[str, float]:
    array = np.asarray(samples, dtype=float)
    if array.size == 0:
        return {"mean": 0.0, "std": 0.0}
    return {"mean": float(np.mean(array)), "std": float(np.std(array))}


def extract_features(data: np.ndarray, fs: float, channel_names: list[str]) -> dict[str, object]:
    array = _as_2d_array(data)
    if array.size == 0:
        return _empty_features(channel_names)
    if fs <= 0:
        raise ValueError("fs must be positive")

    used_channels = _used_channel_groups(channel_names, array.shape[1])
    all_indices = used_channels["all"]["indices"]
    selected = array[:, all_indices] if all_indices else array

    theta = _band_power(selected, fs, 4.0, 7.0)
    alpha = _band_power(selected, fs, 8.0, 12.0)
    beta = _band_power(selected, fs, 13.0, 30.0)

    result = {
        "theta": _finite(theta),
        "alpha": _finite(alpha),
        "beta": _finite(beta),
        "alpha_beta": _finite(alpha / max(beta, EPSILON)),
        "theta_alpha": _finite(theta / max(alpha, EPSILON)),
        "used_channels": {
            group: values["names"] for group, values in used_channels.items()
        },
    }
    return result


def _band_power(data: np.ndarray, fs: float, low: float, high: float) -> float:
    nperseg = min(len(data), max(8, int(round(fs * 2.0))))
    frequencies, psd = signal.welch(data, fs=fs, nperseg=nperseg, axis=0)
    mask = (frequencies >= low) & (frequencies <= high)
    if not np.any(mask):
        return 0.0
    if hasattr(np, "trapezoid"):
        power = np.trapezoid(psd[mask], frequencies[mask], axis=0)
    else:
        power = np.trapz(psd[mask], frequencies[mask], axis=0)
    return float(np.mean(power))


def _used_channel_groups(channel_names: list[str], channel_count: int) -> dict[str, dict[str, object]]:
    names = _normalize_channel_names(channel_names, channel_count)
    all_indices = list(range(channel_count))
    frontal_indices = [index for index, name in enumerate(names) if name in FRONTAL_CENTRAL_CHANNELS]
    posterior_indices = [index for index, name in enumerate(names) if name in POSTERIOR_CHANNELS]

    if not frontal_indices:
        frontal_indices = all_indices
    if not posterior_indices:
        posterior_indices = all_indices

    return {
        "frontal_central": {
            "indices": frontal_indices,
            "names": [names[index] for index in frontal_indices],
        },
        "posterior": {
            "indices": posterior_indices,
            "names": [names[index] for index in posterior_indices],
        },
        "all": {
            "indices": all_indices,
            "names": names,
        },
    }


def _normalize_channel_names(channel_names: list[str], channel_count: int) -> list[str]:
    names = list(channel_names[:channel_count])
    if len(names) < channel_count:
        names.extend(f"Ch{index + 1}" for index in range(len(names), channel_count))
    return names


def _as_2d_array(data: np.ndarray) -> np.ndarray:
    array = np.asarray(data, dtype=float)
    if array.ndim != 2:
        raise ValueError("data must have shape (samples, channels)")
    return array


def _empty_features(channel_names: list[str]) -> dict[str, object]:
    return {
        "theta": 0.0,
        "alpha": 0.0,
        "beta": 0.0,
        "alpha_beta": 0.0,
        "theta_alpha": 0.0,
        "used_channels": {
            "frontal_central": list(channel_names),
            "posterior": list(channel_names),
            "all": list(channel_names),
        },
    }


def _finite(value: float) -> float:
    if not np.isfinite(value):
        return 0.0
    return float(value)
