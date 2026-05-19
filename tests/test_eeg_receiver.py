import numpy as np

from app.lsl.eeg_receiver import EEGReceiver


def test_receiver_ring_buffer_returns_latest_window() -> None:
    receiver = EEGReceiver(
        {"name": "test", "channel_count": 2, "nominal_srate": 10.0},
        buffer_seconds=1.0,
    )
    samples = np.column_stack((np.arange(15), np.arange(100, 115)))

    receiver._append_samples(samples)
    window = receiver.get_latest_window(0.5)

    assert window.shape == (5, 2)
    assert window[:, 0].tolist() == [10, 11, 12, 13, 14]
    assert receiver.get_sample_rate() == 10.0
