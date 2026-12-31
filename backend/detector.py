"""
Smart Waste Segregation System — Object Detector
------------------------------------------------
Wraps YOLOv8s model loading, single-frame inference, FPS tracking, and
waste-aware bounding-box annotation using OpenCV.
"""

from collections import deque
from pathlib import Path
import time
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO

import config


class WasteDetector:
    """YOLOv8 object detector with rolling FPS calculation and error handling."""

    def __init__(self, model_path: str | None = None, default_conf: float | None = None):
        self.model_path = model_path or config.MODEL_PATH
        self.default_conf = (
            config.CONFIDENCE_THRESHOLD if default_conf is None else float(default_conf)
        )
        self._inference_times: deque[float] = deque(maxlen=30)
        self._last_fps: float = 0.0
        self.model = self._load_model(self.model_path)

    def _load_model(self, model_path: str) -> YOLO:
        """Load the YOLO model, validating custom local paths cleanly."""
        path_obj = Path(model_path)
        is_standard_weight = path_obj.name == model_path and model_path.startswith("yolov8")
        if not is_standard_weight and not path_obj.exists():
            raise FileNotFoundError(
                f"Model file not found: '{model_path}'. "
                "Place your trained weights at that path or set YOLO_MODEL to a valid model."
            )
        try:
            return YOLO(model_path)
        except Exception as exc:
            raise RuntimeError(f"Failed to load YOLO model '{model_path}': {exc}") from exc

    def get_model_names(self) -> dict[int, str]:
        """Return mapping of class IDs to class names from the loaded model."""
        return dict(self.model.names)

    def detect(self, frame: np.ndarray, conf: float | None = None) -> list[dict[str, Any]]:
        """
        Run YOLOv8 inference on a single BGR frame.

        Returns a list of detection dictionaries containing:
            label, confidence, box ([x1, y1, x2, y2]), center ([cx, cy])
        """
        if frame is None or frame.size == 0:
            return []

        threshold = self.default_conf if conf is None else max(0.05, min(0.99, float(conf)))

        start = time.perf_counter()
        results = self.model.predict(frame, conf=threshold, verbose=False)[0]
        elapsed = time.perf_counter() - start

        self._inference_times.append(elapsed)
        avg_time = sum(self._inference_times) / len(self._inference_times)
        self._last_fps = round(1.0 / avg_time, 1) if avg_time > 0 else 0.0

        detections: list[dict[str, Any]] = []
        boxes = results.boxes
        if boxes is None:
            return detections

        for box in boxes:
            confidence = float(box.conf[0])
            if confidence < threshold:
                continue

            cls_id = int(box.cls[0])
            label = self.model.names.get(cls_id, "unknown")
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
            cx = (x1 + x2) / 2.0
            cy = (y1 + y2) / 2.0

            detections.append(
                {
                    "label": str(label),
                    "confidence": round(confidence, 3),
                    "box": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                    "center": [round(cx, 1), round(cy, 1)],
                }
            )

        return detections

    def get_fps(self) -> float:
        """Return the rolling average FPS computed over the last 30 inferences."""
        return self._last_fps

    def annotate_frame(
        self,
        frame: np.ndarray,
        detections: list[dict[str, Any]],
        show_overlay: bool = False,
        class_counts: dict[str, int] | None = None,
    ) -> np.ndarray:
        """
        Draw color-coded bounding boxes with waste class, bin name, ID, and
        confidence score. Optionally draws a compact HUD overlay on the frame.
        """
        annotated = frame.copy()

        for det in detections:
            x1, y1, x2, y2 = [int(v) for v in det["box"]]
            waste_cat = det.get("waste_category", "Unknown")
            bin_name = det.get("bin_name", "General Waste Bin")
            conf_pct = int(round(det["confidence"] * 100))
            obj_id = det.get("object_id")

            color = config.BIN_COLORS_BGR.get(bin_name, (175, 163, 156))
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            prefix = f"#{obj_id} " if obj_id is not None else ""
            caption = f"{prefix}{waste_cat} ({det['label']}) {conf_pct}%"
            sub_caption = f"-> {bin_name}"

            font = cv2.FONT_HERSHEY_SIMPLEX
            (tw1, th1), _ = cv2.getTextSize(caption, font, 0.52, 1)
            (tw2, th2), _ = cv2.getTextSize(sub_caption, font, 0.44, 1)
            box_w = max(tw1, tw2) + 10
            box_h = th1 + th2 + 14

            label_y1 = max(0, y1 - box_h)
            label_y2 = label_y1 + box_h
            cv2.rectangle(annotated, (x1, label_y1), (x1 + box_w, label_y2), color, -1)

            cv2.putText(
                annotated,
                caption,
                (x1 + 5, label_y1 + th1 + 4),
                font,
                0.52,
                (15, 20, 25),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                annotated,
                sub_caption,
                (x1 + 5, label_y1 + th1 + th2 + 10),
                font,
                0.44,
                (15, 20, 25),
                1,
                cv2.LINE_AA,
            )

        if show_overlay:
            self._draw_overlay(annotated, detections, class_counts or {})

        return annotated

    def _draw_overlay(
        self,
        frame: np.ndarray,
        detections: list[dict[str, Any]],
        class_counts: dict[str, int],
    ) -> None:
        """Draw a translucent dashboard overlay in the top-left corner."""
        lines = [f"FPS: {self._last_fps:.1f}"]
        if detections:
            top = max(detections, key=lambda d: d["confidence"])
            lines.append(f"Current: {top.get('waste_category', 'Unknown')} ({int(top['confidence']*100)}%)")
            lines.append(f"Bin: {top.get('bin_name', 'General Waste Bin')}")
        for cls in config.WASTE_CLASSES:
            lines.append(f"{cls}: {class_counts.get(cls, 0)}")

        panel_w = 225
        panel_h = 16 + len(lines) * 18
        overlay = frame.copy()
        cv2.rectangle(overlay, (10, 10), (10 + panel_w, 10 + panel_h), (13, 17, 23), -1)
        cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

        y = 28
        for idx, text in enumerate(lines):
            color = (128, 222, 74) if idx == 0 else (230, 237, 243)
            cv2.putText(
                frame,
                text,
                (18, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.46,
                color,
                1,
                cv2.LINE_AA,
            )
            y += 18
