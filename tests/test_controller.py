import pytest

from app.processing.controller import NeurofeedbackController, calculate_control_signal


def test_calculate_control_signal_is_clamped() -> None:
    assert calculate_control_signal(150.0, 100.0) == 0.5
    assert calculate_control_signal(500.0, 100.0) == 1.0
    assert calculate_control_signal(10.0, 0.0) == 0.0


def test_alpha_above_baseline_increases_control_signal() -> None:
    controller = NeurofeedbackController()
    result = controller.compute_control(
        features={"alpha": 15.0},
        baseline_comparison={"alpha": {"relative_percent": 50.0}},
        is_artifact=False,
    )

    assert result["control_signal"] > 0.5
    assert result["sound_volume"] < 0.5


def test_beta_above_baseline_decreases_control_signal() -> None:
    controller = NeurofeedbackController()
    result = controller.compute_control(
        features={"beta": 15.0},
        baseline_comparison={"beta": {"relative_percent": 80.0}},
        is_artifact=False,
    )

    assert result["control_signal"] < 0.5
    assert result["sound_volume"] > 0.5


def test_controller_uses_ewma_smoothing() -> None:
    controller = NeurofeedbackController(
        smoothing_beta=0.2,
        weights={"alpha": 1.0, "theta": 0.0, "beta": 0.0, "alpha_beta": 0.0},
    )
    neutral = controller.compute_control({}, {}, is_artifact=False)
    improved = controller.compute_control(
        {"alpha": 2.0},
        {"alpha": {"relative_percent": 100.0}},
        is_artifact=False,
    )

    assert neutral["control_signal"] == 0.5
    assert improved["control_signal"] == pytest.approx(0.6)


def test_artifact_window_returns_previous_signal() -> None:
    controller = NeurofeedbackController()
    previous = controller.compute_control(
        {"alpha": 2.0},
        {"alpha": {"relative_percent": 40.0}},
        is_artifact=False,
    )
    artifact = controller.compute_control(
        {"beta": 100.0},
        {"beta": {"relative_percent": 100.0}},
        is_artifact=True,
    )

    assert artifact["control_signal"] == previous["control_signal"]
    assert artifact["is_artifact"] is True


def test_controller_clips_large_deviations() -> None:
    controller = NeurofeedbackController(
        weights={"alpha": 2.0, "theta": 2.0, "beta": 0.0, "alpha_beta": 2.0}
    )
    result = controller.compute_control(
        {"alpha": 1000.0},
        {
            "alpha": {"relative_percent": 10000.0},
            "theta": {"relative_percent": 10000.0},
            "alpha_beta": {"relative_percent": 10000.0},
        },
        is_artifact=False,
    )

    assert 0.0 <= result["control_signal"] <= 1.0
    assert 0.0 <= result["sound_volume"] <= 1.0


@pytest.mark.parametrize(
    "baseline_comparison",
    [
        {},
        {"alpha": {"relative_percent": 10000.0}},
        {"beta": {"relative_percent": 10000.0}},
        {
            "alpha": {"relative_percent": -10000.0},
            "theta": {"relative_percent": 5000.0},
            "beta": {"relative_percent": -5000.0},
            "alpha_beta": {"relative_percent": 10000.0},
        },
    ],
)
def test_control_signal_is_always_in_0_1_range(baseline_comparison: dict) -> None:
    controller = NeurofeedbackController()

    result = controller.compute_control({}, baseline_comparison, is_artifact=False)

    assert 0.0 <= result["control_signal"] <= 1.0
    assert 0.0 <= result["sound_volume"] <= 1.0
