from __future__ import annotations

import logging
import math
import threading
import time

import numpy as np

from app.config import AppConfig

logger = logging.getLogger(__name__)


class AudioBeacon:
    def __init__(
        self,
        frequencies_hz: tuple[float, ...] | list[float] | None = None,
        frequency_hz: float | None = None,
        sample_rate: int | None = None,
        default_volume: float | None = None,
        gain: float | None = None,
        fade_seconds: float | None = None,
        max_amplitude: float | None = None,
        ramp_seconds: float | None = None,
    ) -> None:
        config = AppConfig()
        if frequencies_hz is None and frequency_hz is not None:
            frequencies_hz = (frequency_hz,)
        self.frequencies_hz = tuple(float(freq) for freq in (frequencies_hz or config.audio_drone_frequencies_hz))
        self.sample_rate = int(sample_rate or config.audio_sample_rate)
        self.default_volume = float(config.audio_default_volume if default_volume is None else default_volume)
        self._master_volume = float(np.clip(self.default_volume, 0.0, 1.0))
        if gain is None and max_amplitude is not None:
            gain = max_amplitude
        self.gain = float(config.audio_gain if gain is None else gain)
        if fade_seconds is None and ramp_seconds is not None:
            fade_seconds = ramp_seconds
        self.fade_seconds = float(config.audio_fade_seconds if fade_seconds is None else fade_seconds)

        self._control_volume = 0.0
        self._target_volume = 0.0
        self._current_volume = 0.0
        self._phases = np.zeros(len(self.frequencies_hz), dtype=np.float64)
        self._stream = None
        self._lock = threading.Lock()
        self.last_error: str | None = None

    def set_volume(self, volume: float) -> None:
        with self._lock:
            self._control_volume = float(np.clip(volume, 0.0, 1.0))
            self._target_volume = self._control_volume * self._master_volume

    def set_master_volume(self, volume: float) -> None:
        with self._lock:
            self._master_volume = float(np.clip(volume, 0.0, 1.0))
            self._target_volume = self._control_volume * self._master_volume

    def get_master_volume(self) -> float:
        with self._lock:
            return self._master_volume

    def start(self) -> bool:
        if self.is_running():
            return True
        self.last_error = None
        try:
            import sounddevice as sd

            self._stream = sd.OutputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                callback=self._audio_callback,
            )
            self._stream.start()
            return True
        except Exception as exc:
            self.last_error = str(exc)
            self._stream = None
            logger.exception("Audio beacon disabled: %s", exc)
            return False

    def stop(self) -> None:
        self.set_volume(0.0)
        stream = self._stream
        self._stream = None
        if stream is None:
            return
        if self.fade_seconds > 0:
            closer = threading.Thread(target=self._close_after_fade, args=(stream,), daemon=True)
            closer.start()
            return
        self._close_stream(stream)

    def _close_after_fade(self, stream) -> None:
        time.sleep(self.fade_seconds)
        self._close_stream(stream)

    def _close_stream(self, stream) -> None:
        try:
            stream.stop()
            stream.close()
        except Exception as exc:
            self.last_error = str(exc)
            logger.exception("Failed to stop audio beacon: %s", exc)

    def is_running(self) -> bool:
        return self._stream is not None

    def _audio_callback(self, outdata, frames, _time_info, _status) -> None:
        with self._lock:
            target_volume = self._target_volume
            current_volume = self._current_volume

        fade_samples = max(1, int(round(self.fade_seconds * self.sample_rate)))
        ramp_fraction = min(1.0, frames / fade_samples)
        end_volume = current_volume + (target_volume - current_volume) * ramp_fraction
        volume_curve = np.linspace(current_volume, end_volume, frames, dtype=np.float32)

        sample_indexes = np.arange(frames, dtype=np.float64)
        frequencies = np.asarray(self.frequencies_hz, dtype=np.float64)
        phase_steps = 2.0 * math.pi * frequencies / self.sample_rate
        phases = self._phases + sample_indexes[:, None] * phase_steps
        wave = np.mean(np.sin(phases), axis=1).astype(np.float32)
        outdata[:, 0] = wave * volume_curve * self.gain

        self._phases = (self._phases + phase_steps * frames) % (2.0 * math.pi)
        with self._lock:
            self._current_volume = float(end_volume)
