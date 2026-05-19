from __future__ import annotations

from dataclasses import dataclass

DEFAULT_CONTROLLER_WEIGHTS = {
    "alpha": 0.35,
    "theta": 0.15,
    "beta": 0.25,
    "alpha_beta": 0.25,
}


@dataclass(frozen=True)
class AppConfig:
    app_name: str = "EEG Meditation Neurofeedback"
    window_width: int = 900
    window_height: int = 600
    default_window_seconds: float = 2.0
    default_step_seconds: float = 0.5
    debug_mode: bool = True
    calibration_duration_sec: float = 60.0
    debug_calibration_duration_sec: float = 20.0
    session_duration_sec: float = 300.0
    debug_session_duration_sec: float = 60.0
    audio_drone_frequencies_hz: tuple[float, ...] = (110.0, 165.0, 220.0, 330.0)
    audio_sample_rate: int = 44100
    audio_default_volume: float = 0.5
    audio_gain: float = 0.22
    audio_fade_seconds: float = 2.0
