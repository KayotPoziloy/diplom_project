from app.processing.baseline import AdaptiveBaseline, Baseline


def test_baseline_mean() -> None:
    baseline = Baseline()
    baseline.add(2.0)
    baseline.add(4.0)
    assert baseline.ready
    assert baseline.mean == 3.0


def test_adaptive_baseline_not_ready_without_enough_windows() -> None:
    baseline = AdaptiveBaseline(min_clean_windows=3)
    baseline.add_calibration_features({"alpha": 1.0})
    baseline.add_calibration_features({"alpha": 2.0})

    assert not baseline.is_ready()
    assert baseline.get_baseline() == {}


def test_adaptive_baseline_ready_after_min_clean_windows() -> None:
    baseline = AdaptiveBaseline(min_clean_windows=3)
    baseline.add_calibration_features({"alpha": 1.0, "beta": 2.0})
    baseline.add_calibration_features({"alpha": 2.0, "beta": 4.0})
    baseline.add_calibration_features({"alpha": 3.0, "beta": 6.0})

    assert baseline.is_ready()
    assert baseline.get_baseline() == {"alpha": 2.0, "beta": 4.0}


def test_artifact_window_does_not_update_baseline() -> None:
    baseline = AdaptiveBaseline(min_clean_windows=1, alpha=0.5)
    baseline.add_calibration_features({"alpha": 10.0})

    baseline.update({"alpha": 100.0}, is_artifact=True)

    assert baseline.get_baseline()["alpha"] == 10.0


def test_ewma_updates_baseline_correctly() -> None:
    baseline = AdaptiveBaseline(min_clean_windows=1, alpha=0.25)
    baseline.add_calibration_features({"alpha": 10.0})

    baseline.update({"alpha": 18.0}, is_artifact=False)

    assert baseline.get_baseline()["alpha"] == 12.0


def test_compare_returns_absolute_and_relative_deviation() -> None:
    baseline = AdaptiveBaseline(min_clean_windows=1)
    baseline.add_calibration_features({"alpha": 10.0})

    comparison = baseline.compare({"alpha": 12.0})

    assert comparison["alpha"]["absolute"] == 2.0
    assert comparison["alpha"]["relative_percent"] == 20.0
