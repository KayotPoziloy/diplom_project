from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from numbers import Real

EPSILON = 1e-12


@dataclass
class AdaptiveBaseline:
    min_clean_windows: int = 20
    alpha: float = 0.02
    _calibration_values: list[dict[str, float]] = field(default_factory=list, init=False)
    _baseline: dict[str, float] = field(default_factory=dict, init=False)

    def add_calibration_features(self, features: dict) -> None:
        if self.is_ready():
            return
        numeric_features = _numeric_features(features)
        if not numeric_features:
            return

        self._calibration_values.append(numeric_features)
        if len(self._calibration_values) >= self.min_clean_windows:
            self._baseline = _mean_features(self._calibration_values)

    def is_ready(self) -> bool:
        return bool(self._baseline)

    def get_baseline(self) -> dict[str, float]:
        return dict(self._baseline)

    def compare(self, features: dict) -> dict[str, dict[str, float]]:
        numeric_features = _numeric_features(features)
        comparison: dict[str, dict[str, float]] = {}
        for name, baseline_value in self._baseline.items():
            current_value = numeric_features.get(name, 0.0)
            absolute = current_value - baseline_value
            relative_percent = absolute / max(abs(baseline_value), EPSILON) * 100.0
            comparison[name] = {
                "absolute": float(absolute),
                "relative_percent": float(relative_percent),
            }
        return comparison

    def update(self, features: dict, is_artifact: bool) -> None:
        if is_artifact:
            return
        if not self.is_ready():
            self.add_calibration_features(features)
            return

        numeric_features = _numeric_features(features)
        for name, current_value in numeric_features.items():
            if name in self._baseline:
                old_value = self._baseline[name]
                self._baseline[name] = (1.0 - self.alpha) * old_value + self.alpha * current_value


def _numeric_features(features: dict) -> dict[str, float]:
    return {
        key: float(value)
        for key, value in features.items()
        if isinstance(value, Real) and not isinstance(value, bool)
    }


def _mean_features(values: list[dict[str, float]]) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for item in values:
        for name, value in item.items():
            grouped[name].append(value)
    return {name: sum(items) / len(items) for name, items in grouped.items()}


class Baseline:
    def __init__(self) -> None:
        self.values: list[float] = []

    def add(self, value: float) -> None:
        self.values.append(float(value))

    @property
    def ready(self) -> bool:
        return bool(self.values)

    @property
    def mean(self) -> float:
        if not self.values:
            return 0.0
        return sum(self.values) / len(self.values)
