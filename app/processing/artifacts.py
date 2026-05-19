from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ArtifactDetector:
    amplitude_threshold: float = 100.0
    jump_threshold: float = 50.0
    std_threshold: float = 50.0

    def check_window(self, data: np.ndarray) -> dict[str, object]:
        array = _as_2d_array(data)
        if array.size == 0:
            return {
                "is_artifact": False,
                "reasons": [],
                "max_amplitude": 0.0,
                "max_jump": 0.0,
                "std": 0.0,
            }

        max_amplitude = float(np.max(np.abs(array)))
        max_jump = _max_jump(array)
        std = float(np.max(np.std(array, axis=0)))

        reasons: list[str] = []
        if max_amplitude > self.amplitude_threshold:
            reasons.append("amplitude")
        if max_jump > self.jump_threshold:
            reasons.append("jump")
        if std > self.std_threshold:
            reasons.append("std")

        return {
            "is_artifact": bool(reasons),
            "reasons": reasons,
            "max_amplitude": max_amplitude,
            "max_jump": max_jump,
            "std": std,
        }


def has_amplitude_artifact(samples: np.ndarray, threshold: float = 100.0) -> bool:
    detector = ArtifactDetector(amplitude_threshold=threshold)
    return bool(detector.check_window(samples)["max_amplitude"] > threshold)


def _as_2d_array(data: np.ndarray) -> np.ndarray:
    array = np.asarray(data, dtype=float)
    if array.ndim == 0:
        return array.reshape(1, 1)
    if array.ndim == 1:
        return array.reshape(-1, 1)
    if array.ndim != 2:
        raise ValueError("data must have shape (samples, channels)")
    return array


def _max_jump(data: np.ndarray) -> float:
    if len(data) < 2:
        return 0.0
    return float(np.max(np.abs(np.diff(data, axis=0))))
