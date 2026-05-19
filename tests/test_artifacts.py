import numpy as np

from app.processing.artifacts import ArtifactDetector, has_amplitude_artifact


def test_clean_window_is_not_artifact() -> None:
    detector = ArtifactDetector()
    data = np.zeros((250, 4))

    result = detector.check_window(data)

    assert result["is_artifact"] is False
    assert result["reasons"] == []


def test_large_amplitude_window_is_artifact() -> None:
    detector = ArtifactDetector()
    data = np.zeros((250, 4))
    data[10, 2] = 120.0

    result = detector.check_window(data)

    assert result["is_artifact"] is True
    assert "amplitude" in result["reasons"]
    assert result["max_amplitude"] == 120.0


def test_large_jump_window_is_artifact() -> None:
    detector = ArtifactDetector(amplitude_threshold=1000.0)
    data = np.zeros((250, 4))
    data[100:, 1] = 70.0

    result = detector.check_window(data)

    assert result["is_artifact"] is True
    assert "jump" in result["reasons"]
    assert result["max_jump"] == 70.0


def test_large_std_window_is_artifact() -> None:
    detector = ArtifactDetector(amplitude_threshold=1000.0, jump_threshold=1000.0)
    data = np.column_stack(
        [
            np.linspace(-90.0, 90.0, 250),
            np.zeros(250),
        ]
    )

    result = detector.check_window(data)

    assert result["is_artifact"] is True
    assert "std" in result["reasons"]
    assert result["std"] > detector.std_threshold


def test_has_amplitude_artifact() -> None:
    assert has_amplitude_artifact([0.0, 130.0], threshold=120.0)
    assert not has_amplitude_artifact([0.0, 30.0], threshold=120.0)
