"""
Smart Waste Segregation System — Object Tracker
-----------------------------------------------
Lightweight, dependency-free centroid tracker that assigns stable integer
IDs across video frames so the same waste item is not double-counted or
logged repeatedly while passing under the camera.
"""

import math
from typing import Any

import config


class ObjectTracker:
    """Centroid-distance object tracker with disappearance timeout."""

    def __init__(
        self,
        max_disappeared: int | None = None,
        max_distance: float | None = None,
    ):
        self.max_disappeared = (
            config.TRACKER_MAX_DISAPPEARED
            if max_disappeared is None
            else int(max_disappeared)
        )
        self.max_distance = (
            config.TRACKER_MAX_DISTANCE if max_distance is None else float(max_distance)
        )
        self._next_id: int = 1
        self._objects: dict[int, tuple[float, float]] = {}
        self._disappeared: dict[int, int] = {}
        self._counted_ids: set[int] = set()
        self._object_info: dict[int, dict[str, Any]] = {}

    def _register(self, centroid: tuple[float, float], detection: dict[str, Any]) -> int:
        obj_id = self._next_id
        self._next_id += 1
        self._objects[obj_id] = centroid
        self._disappeared[obj_id] = 0
        self._object_info[obj_id] = {
            "label": detection.get("label", "unknown"),
            "waste_category": detection.get("waste_category", "Unknown"),
            "bin_name": detection.get("bin_name", "General Waste Bin"),
        }
        return obj_id

    def _deregister(self, obj_id: int) -> None:
        self._objects.pop(obj_id, None)
        self._disappeared.pop(obj_id, None)
        self._object_info.pop(obj_id, None)

    def update(self, detections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Update tracked objects with current frame detections.

        Mutates and returns each detection dict with:
            - ``object_id``: stable tracking ID
            - ``is_new``: True the first time this ID is seen (safe to count/log)
        """
        if not detections:
            for obj_id in list(self._disappeared.keys()):
                self._disappeared[obj_id] += 1
                if self._disappeared[obj_id] > self.max_disappeared:
                    self._deregister(obj_id)
            return detections

        input_centroids = [
            (float(d["center"][0]), float(d["center"][1])) for d in detections
        ]

        if not self._objects:
            for det, centroid in zip(detections, input_centroids):
                obj_id = self._register(centroid, det)
                det["object_id"] = obj_id
                det["is_new"] = True
                self._counted_ids.add(obj_id)
            return detections

        object_ids = list(self._objects.keys())
        object_centroids = list(self._objects.values())

        # Compute all pairwise (distance, obj_idx, det_idx) pairs and match greedily.
        pairs: list[tuple[float, int, int]] = []
        for obj_idx, obj_c in enumerate(object_centroids):
            for det_idx, det_c in enumerate(input_centroids):
                dist = math.hypot(obj_c[0] - det_c[0], obj_c[1] - det_c[1])
                if dist <= self.max_distance:
                    pairs.append((dist, obj_idx, det_idx))
        pairs.sort(key=lambda item: item[0])

        used_objs: set[int] = set()
        used_dets: set[int] = set()

        for _, obj_idx, det_idx in pairs:
            if obj_idx in used_objs or det_idx in used_dets:
                continue
            obj_id = object_ids[obj_idx]
            det = detections[det_idx]
            self._objects[obj_id] = input_centroids[det_idx]
            self._disappeared[obj_id] = 0
            self._object_info[obj_id] = {
                "label": det.get("label", "unknown"),
                "waste_category": det.get("waste_category", "Unknown"),
                "bin_name": det.get("bin_name", "General Waste Bin"),
            }
            det["object_id"] = obj_id
            det["is_new"] = obj_id not in self._counted_ids
            self._counted_ids.add(obj_id)
            used_objs.add(obj_idx)
            used_dets.add(det_idx)

        # Register unmatched detections as new objects.
        for det_idx, det in enumerate(detections):
            if det_idx not in used_dets:
                obj_id = self._register(input_centroids[det_idx], det)
                det["object_id"] = obj_id
                det["is_new"] = True
                self._counted_ids.add(obj_id)

        # Increment disappeared counter for unmatched existing objects.
        for obj_idx, obj_id in enumerate(object_ids):
            if obj_idx not in used_objs:
                self._disappeared[obj_id] += 1
                if self._disappeared[obj_id] > self.max_disappeared:
                    self._deregister(obj_id)

        return detections

    def get_tracked_count(self) -> int:
        """Return the number of currently active tracked objects."""
        return len(self._objects)

    def reset(self) -> None:
        """Clear all tracked objects and reset the next ID counter."""
        self._next_id = 1
        self._objects.clear()
        self._disappeared.clear()
        self._counted_ids.clear()
        self._object_info.clear()
