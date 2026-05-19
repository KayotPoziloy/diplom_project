from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_NAME = "SyntheticEEG"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class SilentAudioBeacon:
    def __init__(self) -> None:
        self.volume = 0.0
        self.running = False

    def start(self) -> bool:
        self.running = True
        return True

    def stop(self) -> None:
        self.running = False
        self.volume = 0.0

    def set_volume(self, value: float) -> None:
        self.volume = float(value)

    def is_running(self) -> bool:
        return self.running


def main() -> int:
    process = subprocess.Popen(
        [sys.executable, str(PROJECT_ROOT / "tools" / "synthetic_lsl_stream.py")],
        cwd=PROJECT_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    receiver = None
    manager = None
    try:
        stream = _wait_for_synthetic_stream()
        print(f"OK: found {stream['name']} LSL stream")

        from app.lsl.eeg_receiver import EEGReceiver
        from app.session.session_manager import SessionManager

        receiver = EEGReceiver(stream)
        receiver.connect()
        receiver.start()
        _wait_for_buffer(receiver, window_seconds=0.5)
        print(
            f"OK: connected, fs={receiver.get_sample_rate():g} Hz, "
            f"channels={len(receiver.get_channel_names())}"
        )

        manager = SessionManager(
            receiver=receiver,
            audio_beacon=SilentAudioBeacon(),
            calibration_duration_sec=0.3,
            session_duration_sec=1.5,
            window_sec=0.5,
            step_sec=0.1,
            debug_mode=False,
        )
        manager.start()

        statuses = []
        for _ in range(18):
            time.sleep(0.12)
            statuses.append(manager.update(force=True))

        running_statuses = [item for item in statuses if item["state"] == "RUNNING"]
        if not any(item["state"] == "CALIBRATION" for item in statuses):
            raise RuntimeError("calibration stage was not observed")
        if not running_statuses:
            raise RuntimeError("baseline did not become ready")

        control_values = [float(item["control_signal"]) for item in running_statuses]
        volume_values = [float(item["sound_volume"]) for item in running_statuses]
        if len(set(round(value, 6) for value in control_values)) < 2:
            raise RuntimeError("control_signal did not change")
        if len(set(round(value, 6) for value in volume_values)) < 2:
            raise RuntimeError("sound_volume did not change")

        log_path = Path(str(statuses[-1]["log_path"]))
        manager.stop()
        if not log_path.exists():
            raise RuntimeError(f"CSV file was not created: {log_path}")
        text = log_path.read_text(encoding="utf-8")
        if "alpha" not in text or "RUNNING" not in text:
            raise RuntimeError("CSV does not contain expected feature/session rows")

        print("OK: calibration observed")
        print("OK: baseline ready")
        print("OK: features, control_signal, and sound_volume are changing")
        print(f"OK: CSV created at {log_path}")
        return 0
    finally:
        if manager is not None and manager.running:
            manager.stop()
        if receiver is not None:
            receiver.stop()
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()


def _wait_for_synthetic_stream(timeout_sec: float = 8.0) -> dict[str, object]:
    from app.lsl.stream_discovery import list_lsl_streams

    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        streams = list_lsl_streams(timeout=0.5)
        for stream in streams:
            if stream.get("name") == SYNTHETIC_NAME:
                return stream
        time.sleep(0.2)
    raise RuntimeError("SyntheticEEG LSL stream was not found")


def _wait_for_buffer(receiver, window_seconds: float, timeout_sec: float = 5.0) -> None:
    required = int(receiver.get_sample_rate() * window_seconds)
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if len(receiver.get_latest_window(window_seconds)) >= required:
            return
        time.sleep(0.1)
    raise RuntimeError("receiver did not collect enough samples")


if __name__ == "__main__":
    raise SystemExit(main())
