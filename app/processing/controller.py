from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.config import DEFAULT_CONTROLLER_WEIGHTS


@dataclass
class NeurofeedbackController:
    smoothing_beta: float = 0.2
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CONTROLLER_WEIGHTS))
    _previous_signal: float | None = field(default=None, init=False)
    _previous_raw_score: float = field(default=0.0, init=False)

    def compute_control(
        self,
        features: dict,
        baseline_comparison: dict,
        is_artifact: bool,
    ) -> dict[str, float | bool]:
        if is_artifact:
            signal = self._previous_signal if self._previous_signal is not None else 0.5
            return {
                "raw_score": float(self._previous_raw_score),
                "control_signal": float(signal),
                "sound_volume": _sound_volume(signal),
                "is_artifact": True,
            }

        raw_score = self._compute_raw_score(baseline_comparison)
        current_signal = _normalize_score(raw_score)
        smooth_signal = self._smooth(current_signal)
        self._previous_raw_score = raw_score

        return {
            "raw_score": float(raw_score),
            "control_signal": float(smooth_signal),
            "sound_volume": _sound_volume(smooth_signal),
            "is_artifact": False,
        }

    def _compute_raw_score(self, baseline_comparison: dict) -> float:
        z_alpha = _z_score(baseline_comparison, "alpha")
        z_theta = np.clip(_z_score(baseline_comparison, "theta"), -0.5, 0.5)
        z_beta = _z_score(baseline_comparison, "beta")
        z_alpha_beta = _z_score(baseline_comparison, "alpha_beta")

        score = (
            self.weights.get("alpha", 0.0) * z_alpha
            + self.weights.get("theta", 0.0) * z_theta
            - self.weights.get("beta", 0.0) * z_beta
            + self.weights.get("alpha_beta", 0.0) * z_alpha_beta
        )
        return float(np.clip(score, -1.0, 1.0))

    def _smooth(self, current_signal: float) -> float:
        current_signal = float(np.clip(current_signal, 0.0, 1.0))
        if self._previous_signal is None:
            self._previous_signal = current_signal
        else:
            beta = float(np.clip(self.smoothing_beta, 0.0, 1.0))
            self._previous_signal = (1.0 - beta) * self._previous_signal + beta * current_signal
        return float(np.clip(self._previous_signal, 0.0, 1.0))


def calculate_control_signal(value: float, baseline: float) -> float:
    if baseline <= 0:
        return 0.0
    relative_error = abs(value - baseline) / baseline
    return max(0.0, min(1.0, relative_error))


def _z_score(baseline_comparison: dict, feature_name: str) -> float:
    item = baseline_comparison.get(feature_name, {})
    relative_percent = item.get("relative_percent", 0.0) if isinstance(item, dict) else 0.0
    return float(np.clip(float(relative_percent) / 100.0, -1.0, 1.0))


def _normalize_score(raw_score: float) -> float:
    return float(np.clip((raw_score + 1.0) / 2.0, 0.0, 1.0))


def _sound_volume(control_signal: float) -> float:
    return float(np.clip(1.0 - control_signal, 0.0, 1.0))
