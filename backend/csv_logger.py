"""
Smart Waste Segregation System — CSV Logger
-------------------------------------------
Thread-safe CSV logger that records detection events with timestamp,
object ID, waste class, confidence score, and destination bin.
"""

import csv
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Any

import config

CSV_FIELDS = ["timestamp", "object_id", "waste_class", "confidence", "destination_bin"]


class CSVLogger:
    """Writes waste detection records to a session CSV file."""

    def __init__(self, log_dir: Path | str | None = None, enabled: bool | None = None):
        self.log_dir = Path(log_dir) if log_dir is not None else config.CSV_LOG_DIR
        self.enabled = config.CSV_LOG_ENABLED if enabled is None else bool(enabled)
        self._lock = Lock()
        self._filepath: Path | None = None

        if self.enabled:
            self._init_file()

    def _init_file(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._filepath = self.log_dir / f"waste_detections_{stamp}.csv"
        with self._filepath.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
            writer.writeheader()

    def log(
        self,
        object_id: int | str,
        waste_class: str,
        confidence: float,
        destination_bin: str,
    ) -> None:
        """Append a single detection record to the CSV log file."""
        if not self.enabled:
            return

        row = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "object_id": object_id,
            "waste_class": waste_class,
            "confidence": round(float(confidence), 3),
            "destination_bin": destination_bin,
        }

        with self._lock:
            if self._filepath is None:
                self._init_file()
            with self._filepath.open("a", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
                writer.writerow(row)

    def get_filepath(self) -> Path | None:
        """Return the path to the active CSV log file."""
        with self._lock:
            return self._filepath

    def get_stats(self) -> dict[str, Any]:
        """Read the current CSV file and return summary statistics."""
        with self._lock:
            if self._filepath is None or not self._filepath.exists():
                return {"total_logged": 0, "per_class": {}}

            total = 0
            per_class: dict[str, int] = {}
            with self._filepath.open("r", newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    total += 1
                    cls = row.get("waste_class", "Unknown")
                    per_class[cls] = per_class.get(cls, 0) + 1

            return {"total_logged": total, "per_class": per_class}
