import types

import numpy as np

from app.audio.beacon import AudioBeacon


class FakeStream:
    def __init__(self, *args, **kwargs) -> None:
        self.started = False
        self.closed = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.started = False

    def close(self) -> None:
        self.closed = True


def test_audio_beacon_starts_and_stops_with_fake_sounddevice(monkeypatch) -> None:
    fake_sounddevice = types.SimpleNamespace(OutputStream=FakeStream)
    monkeypatch.setitem(__import__("sys").modules, "sounddevice", fake_sounddevice)

    beacon = AudioBeacon(fade_seconds=0.0)

    assert beacon.start()
    assert beacon.is_running()
    beacon.stop()
    assert not beacon.is_running()


def test_audio_beacon_fallback_does_not_raise(monkeypatch) -> None:
    class BrokenStream:
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError("audio device unavailable")

    fake_sounddevice = types.SimpleNamespace(OutputStream=BrokenStream)
    monkeypatch.setitem(__import__("sys").modules, "sounddevice", fake_sounddevice)

    beacon = AudioBeacon()

    assert not beacon.start()
    assert not beacon.is_running()
    assert "audio device unavailable" in beacon.last_error


def test_audio_beacon_clamps_volume() -> None:
    beacon = AudioBeacon(default_volume=1.0)
    beacon.set_volume(2.0)

    assert beacon._target_volume == 1.0

    beacon.set_volume(-2.0)

    assert beacon._target_volume == 0.0


def test_audio_beacon_master_volume_scales_control_volume() -> None:
    beacon = AudioBeacon(default_volume=0.5)
    beacon.set_volume(1.0)

    assert beacon._target_volume == 0.5

    beacon.set_master_volume(0.2)

    assert beacon._target_volume == 0.2
    assert beacon.get_master_volume() == 0.2


def test_audio_beacon_generates_mono_ambient_drone_without_nan() -> None:
    beacon = AudioBeacon(
        frequencies_hz=(110.0, 165.0, 220.0, 330.0),
        default_volume=0.5,
        gain=0.22,
        fade_seconds=2.0,
    )
    beacon._current_volume = 0.5
    beacon._target_volume = 0.5
    outdata = np.zeros((512, 1), dtype=np.float32)

    beacon._audio_callback(outdata, 512, None, None)

    assert outdata.shape == (512, 1)
    assert np.isfinite(outdata).all()
    assert np.max(np.abs(outdata)) <= 0.22 + 1e-6
