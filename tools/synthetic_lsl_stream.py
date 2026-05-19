from __future__ import annotations

import math
import random
import time

import numpy as np
from pylsl import StreamInfo, StreamOutlet

STREAM_NAME = "SyntheticEEG"
STREAM_TYPE = "EEG"
SAMPLE_RATE = 250
CHANNELS = [
    "Fp1",
    "Fp2",
    "F3",
    "F4",
    "Fz",
    "C3",
    "C4",
    "Cz",
    "P3",
    "P4",
    "Pz",
    "O1",
    "O2",
    "Oz",
    "T7",
    "T8",
]


def main() -> None:
    info = _create_stream_info()
    outlet = StreamOutlet(info)
    rng = np.random.default_rng()

    sample_index = 0
    next_artifact_at = random.randint(SAMPLE_RATE * 5, SAMPLE_RATE * 12)
    artifact_left = 0

    print(f"{STREAM_NAME} LSL stream started: {len(CHANNELS)} channels, {SAMPLE_RATE} Hz.")
    print("Press Ctrl+C to stop.")
    try:
        while True:
            loop_started = time.perf_counter()
            t = sample_index / SAMPLE_RATE
            if sample_index >= next_artifact_at:
                artifact_left = random.randint(2, 6)
                next_artifact_at = sample_index + random.randint(SAMPLE_RATE * 5, SAMPLE_RATE * 12)

            sample = _generate_sample(t, rng)
            if artifact_left > 0:
                sample += _generate_artifact(rng)
                artifact_left -= 1

            outlet.push_sample(sample.tolist())
            sample_index += 1

            elapsed = time.perf_counter() - loop_started
            time.sleep(max(0.0, (1.0 / SAMPLE_RATE) - elapsed))
    except KeyboardInterrupt:
        print("Synthetic EEG LSL stream stopped.")


def _create_stream_info() -> StreamInfo:
    info = StreamInfo(
        STREAM_NAME,
        STREAM_TYPE,
        len(CHANNELS),
        SAMPLE_RATE,
        "float32",
        "synthetic-eeg",
    )
    channels = info.desc().append_child("channels")
    for channel_name in CHANNELS:
        channel = channels.append_child("channel")
        channel.append_child_value("label", channel_name)
        channel.append_child_value("type", STREAM_TYPE)
        channel.append_child_value("unit", "microvolts")
    return info


def _generate_sample(t: float, rng: np.random.Generator) -> np.ndarray:
    values = []
    for index, _channel_name in enumerate(CHANNELS):
        phase = index * 0.17
        value = (
            10.0 * math.sin(2.0 * math.pi * 6.0 * t + phase)
            + 18.0 * math.sin(2.0 * math.pi * 10.0 * t + phase * 0.7)
            + 7.0 * math.sin(2.0 * math.pi * 20.0 * t + phase * 1.3)
            + float(rng.normal(0.0, 2.0))
        )
        values.append(value)
    return np.asarray(values, dtype=np.float32)


def _generate_artifact(rng: np.random.Generator) -> np.ndarray:
    artifact = np.zeros(len(CHANNELS), dtype=np.float32)
    affected_channels = rng.choice(len(CHANNELS), size=rng.integers(1, 5), replace=False)
    amplitude = rng.choice([-1.0, 1.0]) * rng.uniform(120.0, 250.0)
    artifact[affected_channels] = amplitude
    return artifact


if __name__ == "__main__":
    main()
