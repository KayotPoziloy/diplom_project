from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np


class EEGReceiver:
    def __init__(self, stream_info: Any, buffer_seconds: float = 30.0) -> None:
        self.stream_info = stream_info
        self.buffer_seconds = buffer_seconds
        self.last_error: str | None = None

        self._inlet = None
        self._resolved_info = None
        self._reader_thread: threading.Thread | None = None
        self._running = threading.Event()
        self._lock = threading.Lock()

        self._sample_rate = _dict_value(stream_info, "nominal_srate", 0.0)
        self._channel_count = int(_dict_value(stream_info, "channel_count", 0) or 0)
        self._channel_names: list[str] = []
        self._buffer = np.empty((0, self._channel_count), dtype=float)
        self._write_index = 0
        self._stored_samples = 0
        if self._sample_rate > 0 and self._channel_count > 0:
            self._reset_buffer()

    def connect(self) -> None:
        try:
            import pylsl
        except ImportError as exc:
            raise RuntimeError("pylsl is not installed") from exc

        self._resolved_info = self._resolve_stream_info(pylsl)
        self._sample_rate = float(self._resolved_info.nominal_srate())
        self._channel_count = int(self._resolved_info.channel_count())
        if self._sample_rate <= 0:
            raise RuntimeError("Selected stream has unknown sample rate")
        if self._channel_count <= 0:
            raise RuntimeError("Selected stream has no channels")

        self._channel_names = _read_channel_names(self._resolved_info, self._channel_count)
        self._reset_buffer()

        self._inlet = pylsl.StreamInlet(
            self._resolved_info,
            max_buflen=max(1, int(round(self.buffer_seconds))),
        )

    def start(self) -> None:
        if self._inlet is None:
            self.connect()
        if self._reader_thread is not None and self._reader_thread.is_alive():
            return

        self._running.set()
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=1.0)
        self._reader_thread = None

        if self._inlet is not None:
            try:
                self._inlet.close_stream()
            except Exception:
                pass
        self._inlet = None

    def get_latest_window(self, window_seconds: float) -> np.ndarray:
        if self._sample_rate <= 0 or self._channel_count <= 0:
            return np.empty((0, 0), dtype=float)

        requested_samples = max(1, int(round(window_seconds * self._sample_rate)))
        with self._lock:
            count = min(requested_samples, self._stored_samples)
            if count <= 0:
                return np.empty((0, self._channel_count), dtype=float)

            start = (self._write_index - count) % len(self._buffer)
            end = self._write_index
            if start < end:
                return self._buffer[start:end].copy()
            return np.vstack((self._buffer[start:], self._buffer[:end])).copy()

    def get_channel_names(self) -> list[str]:
        return list(self._channel_names)

    def get_sample_rate(self) -> float:
        return float(self._sample_rate)

    def _read_loop(self) -> None:
        max_samples = max(1, int(round(self._sample_rate * 0.25)))
        while self._running.is_set():
            try:
                samples, _timestamps = self._inlet.pull_chunk(timeout=0.05, max_samples=max_samples)
                if samples:
                    self._append_samples(np.asarray(samples, dtype=float))
            except Exception as exc:
                self.last_error = str(exc)
                time.sleep(0.1)

    def _append_samples(self, samples: np.ndarray) -> None:
        array = np.asarray(samples, dtype=float)
        if array.size == 0:
            return
        if array.ndim == 1:
            array = array.reshape(1, -1)
        if array.shape[1] != self._channel_count:
            self.last_error = f"Expected {self._channel_count} channels, got {array.shape[1]}"
            return

        with self._lock:
            capacity = len(self._buffer)
            if len(array) > capacity:
                array = array[-capacity:]
            sample_count = len(array)

            first_part = min(sample_count, capacity - self._write_index)
            self._buffer[self._write_index : self._write_index + first_part] = array[:first_part]
            remaining = sample_count - first_part
            if remaining:
                self._buffer[:remaining] = array[first_part:]

            self._write_index = (self._write_index + sample_count) % capacity
            self._stored_samples = min(capacity, self._stored_samples + sample_count)

    def _reset_buffer(self) -> None:
        capacity = max(1, int(round(self._sample_rate * self.buffer_seconds)))
        with self._lock:
            self._buffer = np.zeros((capacity, self._channel_count), dtype=float)
            self._write_index = 0
            self._stored_samples = 0

    def _resolve_stream_info(self, pylsl):
        if _looks_like_lsl_stream_info(self.stream_info):
            return self.stream_info

        streams = pylsl.resolve_streams(wait_time=2.0)
        for candidate in streams:
            if _matches_stream(candidate, self.stream_info):
                return candidate
        raise RuntimeError("Selected LSL stream was not found")


def _looks_like_lsl_stream_info(stream_info: Any) -> bool:
    return callable(getattr(stream_info, "name", None)) and callable(
        getattr(stream_info, "channel_count", None)
    )


def _matches_stream(candidate, selected: Any) -> bool:
    if not isinstance(selected, dict):
        return False

    selected_uid = str(selected.get("uid", ""))
    selected_source_id = str(selected.get("source_id", ""))
    selected_name = str(selected.get("name", ""))
    return (
        (selected_uid and selected_uid == _safe_call(candidate.uid, ""))
        or (selected_source_id and selected_source_id == _safe_call(candidate.source_id, ""))
        or (selected_name and selected_name == _safe_call(candidate.name, ""))
    )


def _read_channel_names(stream_info, channel_count: int) -> list[str]:
    names: list[str] = []
    try:
        channel = stream_info.desc().child("channels").child("channel")
        for index in range(channel_count):
            label = channel.child_value("label")
            names.append(label or f"Ch{index + 1}")
            channel = channel.next_sibling()
    except Exception:
        names = []
    if len(names) != channel_count:
        names = [f"Ch{index + 1}" for index in range(channel_count)]
    return names


def _dict_value(stream_info: Any, key: str, fallback: Any) -> Any:
    if isinstance(stream_info, dict):
        return stream_info.get(key, fallback)
    if _looks_like_lsl_stream_info(stream_info):
        method_name = "nominal_srate" if key == "nominal_srate" else key
        return _safe_call(getattr(stream_info, method_name), fallback)
    return fallback


def _safe_call(func, fallback):
    try:
        return func()
    except Exception:
        return fallback


EegReceiver = EEGReceiver
