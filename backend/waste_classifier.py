"""
Smart Waste Segregation System — Waste Classifier & Counter
-----------------------------------------------------------
Maps raw model class names to target waste categories, determines the
appropriate destination bin, and maintains per-class and total counts.
"""

from threading import Lock

import config


def classify_waste(detected_class: str) -> str:
    """
    Map a detected class label (from COCO or a custom waste model) to one
    of the target waste categories. Returns "Unknown" for invalid or
    unmapped class names.
    """
    if not detected_class or not isinstance(detected_class, str):
        return "Unknown"

    normalized = detected_class.strip().lower()

    # Support custom-trained waste models directly (e.g., "paper", "organic waste").
    direct_aliases = {
        "paper": "Paper",
        "plastic": "Plastic",
        "metal": "Metal",
        "glass": "Glass",
        "cardboard": "Cardboard",
        "organic": "Organic",
        "organic waste": "Organic",
    }
    if normalized in direct_aliases:
        return direct_aliases[normalized]

    # Fall back to COCO → waste mapping.
    return config.COCO_TO_WASTE_MAP.get(normalized, "Unknown")


def determine_bin(detected_class_or_category: str) -> str:
    """
    Determine the appropriate waste bin for either a target waste category
    (e.g., "Plastic") or a raw detected class name (e.g., "bottle").
    """
    if not detected_class_or_category or not isinstance(detected_class_or_category, str):
        return config.WASTE_TO_BIN_MAP["Unknown"]

    value = detected_class_or_category.strip()
    if value in config.WASTE_TO_BIN_MAP:
        return config.WASTE_TO_BIN_MAP[value]

    category = classify_waste(value)
    return config.WASTE_TO_BIN_MAP.get(category, config.WASTE_TO_BIN_MAP["Unknown"])


class WasteCounter:
    """Thread-safe counter for detected waste items across all target classes."""

    def __init__(self, classes: list[str] | None = None):
        self._classes = list(classes or config.WASTE_CLASSES)
        self._lock = Lock()
        self._counts: dict[str, int] = {cls: 0 for cls in self._classes}
        self._unknown_count: int = 0

    def increment(self, waste_class: str, count: int = 1) -> None:
        """Increment the counter for a waste class (unknown items tracked separately)."""
        if count <= 0:
            return
        with self._lock:
            if waste_class in self._counts:
                self._counts[waste_class] += count
            else:
                self._unknown_count += count

    def get_counts(self) -> dict[str, int]:
        """Return a snapshot dict of counts for each target waste class."""
        with self._lock:
            return dict(self._counts)

    def get_total(self) -> int:
        """Return total count of classified waste objects (excluding unknown)."""
        with self._lock:
            return sum(self._counts.values())

    def get_total_including_unknown(self) -> int:
        """Return total count including unmapped/general waste objects."""
        with self._lock:
            return sum(self._counts.values()) + self._unknown_count

    def reset(self) -> None:
        """Reset all counters to zero."""
        with self._lock:
            self._counts = {cls: 0 for cls in self._classes}
            self._unknown_count = 0
