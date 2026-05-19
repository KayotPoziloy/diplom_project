import csv
import re

from app.session.logger import DEFAULT_FIELDNAMES, SessionLogger


def test_session_logger_creates_sessions_path_by_default(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)

    logger = SessionLogger()
    logger.write_row({"stage": "CALIBRATION", "theta": 1.0})
    logger.close()

    assert logger.path.parent.name == "sessions"
    assert re.match(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_session\.csv", logger.path.name)
    assert logger.path.exists()


def test_session_logger_writes_required_columns_and_missing_values(tmp_path) -> None:
    logger = SessionLogger(tmp_path / "session.csv")
    logger.write_row({"stage": "RUNNING", "control_signal": 0.7})
    logger.close()

    with logger.path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    assert rows[0].keys() == set(DEFAULT_FIELDNAMES)
    assert rows[0]["stage"] == "RUNNING"
    assert rows[0]["control_signal"] == "0.7"
    assert rows[0]["theta"] == ""
