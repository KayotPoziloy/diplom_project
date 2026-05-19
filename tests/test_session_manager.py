import numpy as np

from app.session.logger import SessionLogger
from app.session.session_manager import SessionManager, SessionState


class FakeReceiver:
    def __init__(self) -> None:
        fs = 100.0
        time_axis = np.arange(200) / fs
        signal = 10.0 * np.sin(2.0 * np.pi * 10.0 * time_axis)
        self.data = np.column_stack([signal, signal])
        self.fs = fs

    def get_sample_rate(self) -> float:
        return self.fs

    def get_channel_names(self) -> list[str]:
        return ["O1", "O2"]

    def get_latest_window(self, window_seconds: float) -> np.ndarray:
        sample_count = int(round(window_seconds * self.fs))
        return self.data[-sample_count:]


class FakeAudioBeacon:
    def __init__(self) -> None:
        self.volume = 0.0
        self.started = False
        self.stopped = False

    def start(self) -> bool:
        self.started = True
        return True

    def stop(self) -> None:
        self.stopped = True
        self.started = False

    def set_volume(self, value: float) -> None:
        self.volume = value

    def is_running(self) -> bool:
        return self.started


def test_session_manager_calibrates_then_runs_and_logs(tmp_path) -> None:
    logger = SessionLogger(tmp_path / "session.csv")
    audio = FakeAudioBeacon()
    manager = SessionManager(
        receiver=FakeReceiver(),
        audio_beacon=audio,
        logger=logger,
        calibration_duration_sec=0.2,
        session_duration_sec=1.0,
        window_sec=0.5,
        step_sec=0.1,
        debug_mode=False,
    )

    manager.start()
    first = manager.update(force=True)
    second = manager.update(force=True)
    third = manager.update(force=True)

    assert first["state"] == SessionState.CALIBRATION.value
    assert second["state"] == SessionState.RUNNING.value
    assert third["state"] == SessionState.RUNNING.value
    assert "control_signal" in third
    logger.close()
    assert "CALIBRATION" in (tmp_path / "session.csv").read_text(encoding="utf-8")


def test_session_manager_stop_stops_audio_and_closes_log(tmp_path) -> None:
    logger = SessionLogger(tmp_path / "session.csv")
    audio = FakeAudioBeacon()
    manager = SessionManager(
        receiver=FakeReceiver(),
        audio_beacon=audio,
        logger=logger,
        calibration_duration_sec=0.1,
        window_sec=0.5,
        step_sec=0.1,
        debug_mode=False,
    )

    manager.start()
    manager.stop()

    assert manager.state == SessionState.FINISHED
    assert audio.stopped
