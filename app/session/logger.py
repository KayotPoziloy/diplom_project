from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

DEFAULT_FIELDNAMES = [
    "timestamp_unix",
    "timestamp_formatted",
    "stage",
    "sample_rate",
    "channel_count",
    "is_artifact",
    "artifact_reasons",
    "max_amplitude",
    "max_jump",
    "std",
    "theta",
    "alpha",
    "beta",
    "alpha_beta",
    "theta_alpha",
    "baseline_theta",
    "baseline_alpha",
    "baseline_beta",
    "baseline_alpha_beta",
    "baseline_theta_alpha",
    "raw_score",
    "control_signal",
    "sound_volume",
]


class SessionLogger:
    def __init__(self, path: str | Path | None = None, fieldnames: list[str] | None = None) -> None:
        self.path = Path(path) if path is not None else create_session_log_path()
        self.fieldnames = fieldnames or DEFAULT_FIELDNAMES
        self._file = None
        self._writer = None

    def write_row(self, row: dict[str, object]) -> None:
        self._ensure_open()
        safe_row = {name: row.get(name, "") for name in self.fieldnames}
        self._writer.writerow(safe_row)
        self._file.flush()

    def write_rows(self, rows: list[dict[str, object]]) -> None:
        if not rows:
            return
        for row in rows:
            self.write_row(row)

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
        self._file = None
        self._writer = None

    def _ensure_open(self) -> None:
        if self._writer is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=self.fieldnames)
        self._writer.writeheader()


def create_session_log_path(sessions_dir: str | Path = "sessions") -> Path:
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return Path(sessions_dir) / f"{timestamp}_session.csv"
