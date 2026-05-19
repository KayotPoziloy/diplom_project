from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from app.config import AppConfig
from app.processing.artifacts import ArtifactDetector
from app.processing.baseline import AdaptiveBaseline
from app.processing.controller import NeurofeedbackController
from app.processing.features import extract_features
from app.processing.filters import preprocess_window
from app.session.logger import SessionLogger


class SessionState(str, Enum):
    IDLE = "IDLE"
    CONNECTED = "CONNECTED"
    CALIBRATION = "CALIBRATION"
    RUNNING = "RUNNING"
    FINISHED = "FINISHED"
    ERROR = "ERROR"


@dataclass
class SessionSnapshot:
    state: SessionState
    elapsed_sec: float = 0.0
    artifact_status: str = "-"
    baseline_ready: bool = False
    control_signal: float = 0.0
    sound_volume: float = 0.0
    theta: float = 0.0
    alpha: float = 0.0
    beta: float = 0.0
    alpha_beta: float = 0.0
    theta_alpha: float = 0.0
    message: str = ""
    log_path: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "state": self.state.value,
            "elapsed_sec": self.elapsed_sec,
            "artifact_status": self.artifact_status,
            "baseline_ready": self.baseline_ready,
            "control_signal": self.control_signal,
            "sound_volume": self.sound_volume,
            "theta": self.theta,
            "alpha": self.alpha,
            "beta": self.beta,
            "alpha_beta": self.alpha_beta,
            "theta_alpha": self.theta_alpha,
            "message": self.message,
            "log_path": self.log_path,
        }


class SessionManager:
    def __init__(
        self,
        receiver=None,
        audio_beacon=None,
        logger: SessionLogger | None = None,
        config: AppConfig | None = None,
        debug_mode: bool | None = None,
        calibration_duration_sec: float | None = None,
        session_duration_sec: float | None = None,
        window_sec: float | None = None,
        step_sec: float | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self.receiver = receiver
        self.audio_beacon = audio_beacon
        self.logger = logger
        self._owns_logger = logger is None
        self._last_log_path = str(logger.path) if logger is not None else ""

        self.debug_mode = self.config.debug_mode if debug_mode is None else debug_mode
        self.calibration_duration_sec = calibration_duration_sec or (
            self.config.debug_calibration_duration_sec
            if self.debug_mode
            else self.config.calibration_duration_sec
        )
        self.session_duration_sec = session_duration_sec or (
            self.config.debug_session_duration_sec
            if self.debug_mode
            else self.config.session_duration_sec
        )
        self.window_sec = window_sec or self.config.default_window_seconds
        self.step_sec = step_sec or self.config.default_step_seconds

        min_clean_windows = max(1, int(round(self.calibration_duration_sec / self.step_sec)))
        self.artifact_detector = ArtifactDetector()
        self.baseline = AdaptiveBaseline(min_clean_windows=min_clean_windows)
        self.controller = NeurofeedbackController()

        self.state = SessionState.CONNECTED if receiver is not None else SessionState.IDLE
        self.last_snapshot = SessionSnapshot(self.state)
        self.error_message = ""
        self._started_at: float | None = None
        self._running_started_at: float | None = None
        self._last_step_at = 0.0

    @property
    def running(self) -> bool:
        return self.state in {SessionState.CALIBRATION, SessionState.RUNNING}

    def set_receiver(self, receiver) -> None:
        self.receiver = receiver
        self.state = SessionState.CONNECTED
        self.last_snapshot = SessionSnapshot(self.state, message="LSL stream connected")

    def start(self) -> None:
        if self.receiver is None:
            self._set_error("No EEG receiver connected")
            return
        if self.audio_beacon is not None and not self.audio_beacon.is_running():
            self.audio_beacon.start()
        if self.logger is None or (self._owns_logger and self.state in {SessionState.FINISHED, SessionState.ERROR}):
            self.logger = SessionLogger()
            self._owns_logger = True
        self._last_log_path = str(self.logger.path)

        self.baseline = AdaptiveBaseline(
            min_clean_windows=max(1, int(round(self.calibration_duration_sec / self.step_sec)))
        )
        self.controller = NeurofeedbackController()
        self.state = SessionState.CALIBRATION
        self.error_message = ""
        self._started_at = time.monotonic()
        self._running_started_at = None
        self._last_step_at = 0.0
        self.last_snapshot = SessionSnapshot(
            self.state,
            message="Calibration started",
            baseline_ready=False,
            log_path=self.log_path,
        )

    def stop(self) -> None:
        log_path = self.log_path
        if self.audio_beacon is not None:
            self.audio_beacon.stop()
        if self.logger is not None:
            self.logger.close()
        if self._owns_logger:
            self.logger = None
        self.state = SessionState.FINISHED
        message = f"Session stopped. CSV saved: {log_path}" if log_path else "Session stopped"
        self.last_snapshot = SessionSnapshot(
            self.state,
            message=message,
            baseline_ready=self.baseline.is_ready(),
            log_path=log_path,
        )

    def update(self, force: bool = False) -> dict[str, object]:
        if self.state not in {SessionState.CALIBRATION, SessionState.RUNNING}:
            return self.last_snapshot.as_dict()

        now = time.monotonic()
        if not force and now - self._last_step_at < self.step_sec:
            return self.last_snapshot.as_dict()
        self._last_step_at = now

        try:
            snapshot = self._process_window(now)
        except Exception as exc:
            self._set_error(str(exc))
            return self.last_snapshot.as_dict()

        self.last_snapshot = snapshot
        return snapshot.as_dict()

    def get_status(self) -> dict[str, object]:
        return self.last_snapshot.as_dict()

    def _process_window(self, now: float) -> SessionSnapshot:
        fs = self.receiver.get_sample_rate()
        channel_names = self.receiver.get_channel_names()
        raw_window = self.receiver.get_latest_window(self.window_sec)
        required_samples = max(1, int(round(fs * self.window_sec)))
        if raw_window.shape[0] < required_samples:
            return SessionSnapshot(
                self.state,
                elapsed_sec=self._elapsed(now),
                artifact_status="waiting_for_data",
                baseline_ready=self.baseline.is_ready(),
                message="Waiting for enough samples",
                log_path=self.log_path,
            )

        filtered = preprocess_window(raw_window, fs)
        artifact = self.artifact_detector.check_window(filtered)
        is_artifact = bool(artifact["is_artifact"])
        features = extract_features(filtered, fs, channel_names)

        if self.state == SessionState.CALIBRATION:
            return self._handle_calibration(now, features, artifact, is_artifact)
        return self._handle_running(now, features, artifact, is_artifact)

    def _handle_calibration(
        self,
        now: float,
        features: dict,
        artifact: dict,
        is_artifact: bool,
    ) -> SessionSnapshot:
        if not is_artifact:
            self.baseline.add_calibration_features(features)
        if self.baseline.is_ready():
            self.state = SessionState.RUNNING
            self._running_started_at = now

        sound_volume = 0.0
        if self.audio_beacon is not None:
            self.audio_beacon.set_volume(sound_volume)

        snapshot = SessionSnapshot(
            self.state,
            elapsed_sec=self._elapsed(now),
            artifact_status=_artifact_status(artifact),
            baseline_ready=self.baseline.is_ready(),
            control_signal=0.0,
            sound_volume=sound_volume,
            theta=float(features.get("theta", 0.0)),
            alpha=float(features.get("alpha", 0.0)),
            beta=float(features.get("beta", 0.0)),
            alpha_beta=float(features.get("alpha_beta", 0.0)),
            theta_alpha=float(features.get("theta_alpha", 0.0)),
            message="Baseline ready" if self.state == SessionState.RUNNING else "Calibrating baseline",
            log_path=self.log_path,
        )
        self._write_log_row(now, features, artifact, raw_score=0.0, control_signal=0.0, sound_volume=sound_volume)
        return snapshot

    def _handle_running(
        self,
        now: float,
        features: dict,
        artifact: dict,
        is_artifact: bool,
    ) -> SessionSnapshot:
        comparison = self.baseline.compare(features)
        control = self.controller.compute_control(features, comparison, is_artifact)
        self.baseline.update(features, is_artifact)

        sound_volume = float(control["sound_volume"])
        if self.audio_beacon is not None:
            self.audio_beacon.set_volume(sound_volume)

        snapshot = SessionSnapshot(
            self.state,
            elapsed_sec=self._elapsed(now),
            artifact_status=_artifact_status(artifact),
            baseline_ready=self.baseline.is_ready(),
            control_signal=float(control["control_signal"]),
            sound_volume=sound_volume,
            theta=float(features.get("theta", 0.0)),
            alpha=float(features.get("alpha", 0.0)),
            beta=float(features.get("beta", 0.0)),
            alpha_beta=float(features.get("alpha_beta", 0.0)),
            theta_alpha=float(features.get("theta_alpha", 0.0)),
            message="Running",
            log_path=self.log_path,
        )
        self._write_log_row(
            now,
            features,
            artifact,
            raw_score=float(control["raw_score"]),
            control_signal=snapshot.control_signal,
            sound_volume=sound_volume,
        )

        if self._running_started_at is not None and now - self._running_started_at >= self.session_duration_sec:
            self.stop()
            return self.last_snapshot

        return snapshot

    def _write_log_row(
        self,
        now: float,
        features: dict,
        artifact: dict,
        raw_score: float,
        control_signal: float,
        sound_volume: float,
    ) -> None:
        if self.logger is None:
            return
        baseline_values = self.baseline.get_baseline()
        wall_time = datetime.now()
        row = {
            "timestamp_unix": wall_time.timestamp(),
            "timestamp_formatted": wall_time.isoformat(timespec="milliseconds"),
            "stage": self.state.value,
            "sample_rate": self._sample_rate(),
            "channel_count": self._channel_count(),
            "is_artifact": artifact.get("is_artifact", ""),
            "artifact_reasons": ";".join(artifact.get("reasons", [])),
            "max_amplitude": artifact.get("max_amplitude", ""),
            "max_jump": artifact.get("max_jump", ""),
            "std": artifact.get("std", ""),
            "theta": features.get("theta", 0.0),
            "alpha": features.get("alpha", 0.0),
            "beta": features.get("beta", 0.0),
            "alpha_beta": features.get("alpha_beta", 0.0),
            "theta_alpha": features.get("theta_alpha", 0.0),
            "baseline_theta": baseline_values.get("theta", ""),
            "baseline_alpha": baseline_values.get("alpha", ""),
            "baseline_beta": baseline_values.get("beta", ""),
            "baseline_alpha_beta": baseline_values.get("alpha_beta", ""),
            "baseline_theta_alpha": baseline_values.get("theta_alpha", ""),
            "raw_score": raw_score,
            "control_signal": control_signal,
            "sound_volume": sound_volume,
        }
        self.logger.write_row(row)

    @property
    def log_path(self) -> str:
        return str(self.logger.path) if self.logger is not None else self._last_log_path

    def _sample_rate(self) -> float | str:
        if self.receiver is None:
            return ""
        return self.receiver.get_sample_rate()

    def _channel_count(self) -> int | str:
        if self.receiver is None:
            return ""
        return len(self.receiver.get_channel_names())

    def _elapsed(self, now: float) -> float:
        if self._started_at is None:
            return 0.0
        return max(0.0, now - self._started_at)

    def _set_error(self, message: str) -> None:
        self.error_message = message
        self.state = SessionState.ERROR
        if self.audio_beacon is not None:
            self.audio_beacon.set_volume(0.0)
        self.last_snapshot = SessionSnapshot(
            self.state,
            message=message,
            baseline_ready=self.baseline.is_ready(),
            log_path=self.log_path,
        )


def _artifact_status(artifact: dict) -> str:
    reasons = artifact.get("reasons", [])
    return "clean" if not reasons else "+".join(reasons)
