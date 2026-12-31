"""
WasteSort — AI-Based Smart Waste Segregation System (Backend)
-------------------------------------------------------------
FastAPI server preserving the existing image, video, and live WebSocket
webcam pipelines while integrating modular waste classification, object
tracking, bin determination, servo simulation, and CSV logging.

Run with:  uvicorn app:app --reload --host 0.0.0.0 --port 8000
"""

import base64
import io
import json
import tempfile
import uuid
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

import config
from bin_controller import BinController
from csv_logger import CSVLogger
from detector import WasteDetector
from tracker import ObjectTracker
from waste_classifier import WasteCounter, classify_waste, determine_bin

# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

detector = WasteDetector(
    model_path=config.MODEL_PATH,
    default_conf=config.CONFIDENCE_THRESHOLD,
)
waste_counter = WasteCounter()
bin_controller = BinController(
    cooldown_seconds=config.SERVO_COOLDOWN_SECONDS,
    simulation_mode=config.SIMULATION_MODE,
)
csv_logger = CSVLogger(
    log_dir=config.CSV_LOG_DIR,
    enabled=config.CSV_LOG_ENABLED,
)
webcam_tracker = ObjectTracker(
    max_disappeared=config.TRACKER_MAX_DISAPPEARED,
    max_distance=config.TRACKER_MAX_DISTANCE,
)

# Active runtime confidence threshold (adjustable via /api/config or slider)
current_confidence = config.CONFIDENCE_THRESHOLD

app = FastAPI(title="WasteSort — Smart Waste Segregation API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class NoCacheStaticMiddleware(BaseHTTPMiddleware):
    """Prevent browsers from serving stale JS/CSS/HTML during development."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith("/api") and not request.url.path.startswith("/ws"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


app.add_middleware(NoCacheStaticMiddleware)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class ConfigUpdate(BaseModel):
    confidence_threshold: float = Field(..., ge=0.1, le=0.95)


def enrich_detections(detections: list[dict]) -> list[dict]:
    """Attach waste_category and bin_name to each raw detection dict."""
    for det in detections:
        category = classify_waste(det["label"])
        det["waste_category"] = category
        det["bin_name"] = determine_bin(category)
    return detections


def bgr_to_base64_jpg(frame: np.ndarray, quality: int = 85) -> str:
    """Encode a BGR OpenCV frame into a JPEG data URL."""
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("Failed to encode frame")
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode("utf-8")


# ---------------------------------------------------------------------------
# API: Health, Config, Stats, Logs
# ---------------------------------------------------------------------------


@app.get("/api/health")
async def health_check():
    """Health check endpoint for frontend status and deployment verification."""
    return {
        "status": "ok",
        "model": detector.model_path,
        "waste_classes": config.WASTE_CLASSES,
        "confidence_threshold": current_confidence,
        "simulation_mode": bin_controller.simulation_mode,
    }


@app.get("/api/config")
async def get_config():
    """Return current runtime configuration for the dashboard."""
    return {
        "model": detector.model_path,
        "confidence_threshold": current_confidence,
        "servo_cooldown": bin_controller.cooldown_seconds,
        "simulation_mode": bin_controller.simulation_mode,
        "waste_classes": config.WASTE_CLASSES,
        "bin_colors": config.BIN_COLORS_HEX,
        "waste_colors": config.WASTE_COLORS_HEX,
    }


@app.post("/api/config")
async def update_config(payload: ConfigUpdate):
    """Update the active confidence threshold at runtime."""
    global current_confidence
    current_confidence = round(float(payload.confidence_threshold), 2)
    detector.default_conf = current_confidence
    return {"status": "ok", "confidence_threshold": current_confidence}


@app.get("/api/stats")
async def get_stats():
    """Return live session waste counters, tracker count, and servo summary."""
    return {
        "class_counts": waste_counter.get_counts(),
        "total_count": waste_counter.get_total(),
        "total_including_unknown": waste_counter.get_total_including_unknown(),
        "servo_actions_count": len(bin_controller.get_action_log()),
        "last_servo_action": bin_controller.get_last_action(),
        "tracked_objects": webcam_tracker.get_tracked_count(),
        "fps": detector.get_fps(),
        "csv_stats": csv_logger.get_stats(),
    }


@app.get("/api/servo-log")
async def get_servo_log(limit: int = 50):
    """Return simulated servo action log (newest first)."""
    safe_limit = max(1, min(200, limit))
    return {"actions": bin_controller.get_action_log(limit=safe_limit)}


@app.post("/api/reset-stats")
async def reset_stats():
    """Reset counters, object tracker state, and servo action history."""
    waste_counter.reset()
    webcam_tracker.reset()
    bin_controller.reset()
    return {"status": "reset"}


@app.get("/api/export-csv")
async def export_csv():
    """Download the current session's detection CSV log."""
    path = csv_logger.get_filepath()
    if path is None or not path.exists():
        raise HTTPException(status_code=404, detail="CSV logging is disabled or no log file exists")
    return FileResponse(path, media_type="text/csv", filename=path.name)


# ---------------------------------------------------------------------------
# API: Image detection
# ---------------------------------------------------------------------------


@app.post("/api/detect/image")
async def detect_image(
    file: UploadFile = File(...),
    conf: float | None = Form(default=None),
):
    """Detect and classify waste items in a single uploaded image."""
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded image is empty")

    try:
        pil_img = Image.open(io.BytesIO(contents)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid image") from exc

    frame = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    threshold = current_confidence if conf is None else max(0.1, min(0.95, float(conf)))

    detections = detector.detect(frame, conf=threshold)
    enrich_detections(detections)

    image_counts: dict[str, int] = {}
    servo_actions: list[dict] = []

    for idx, det in enumerate(detections, start=1):
        det["object_id"] = idx
        category = det["waste_category"]
        bin_name = det["bin_name"]

        image_counts[category] = image_counts.get(category, 0) + 1
        waste_counter.increment(category)
        csv_logger.log(idx, category, det["confidence"], bin_name)

        action = bin_controller.control_servo(bin_name)
        if action is not None:
            servo_actions.append(action)

    annotated = detector.annotate_frame(frame, detections)

    return JSONResponse(
        {
            "image": bgr_to_base64_jpg(annotated),
            "detections": detections,
            "count": len(detections),
            "class_counts": image_counts,
            "servo_actions": servo_actions,
            "fps": detector.get_fps(),
            "confidence_threshold": threshold,
        }
    )


# ---------------------------------------------------------------------------
# API: Video detection
# ---------------------------------------------------------------------------


@app.post("/api/detect/video")
async def detect_video(
    file: UploadFile = File(...),
    conf: float | None = Form(default=None),
):
    """Detect, track, and classify waste items across an uploaded video."""
    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_in:
        tmp_in.write(await file.read())
        input_path = tmp_in.name

    threshold = current_confidence if conf is None else max(0.1, min(0.95, float(conf)))
    video_tracker = ObjectTracker(
        max_disappeared=config.TRACKER_MAX_DISAPPEARED,
        max_distance=config.TRACKER_MAX_DISTANCE,
    )
    video_counter = WasteCounter()
    video_servo_count = 0

    cap = cv2.VideoCapture(input_path)
    writer = None
    try:
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Could not open video file")

        fps = cap.get(cv2.CAP_PROP_FPS) or 24
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if width <= 0 or height <= 0:
            raise HTTPException(status_code=400, detail="Video has invalid dimensions")

        output_id = f"{uuid.uuid4().hex}.mp4"
        output_path = config.OUTPUT_DIR / output_id
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))
        if not writer.isOpened():
            raise HTTPException(status_code=500, detail="Could not create output video")

        total_detections = 0
        frame_count = 0

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame_count += 1

            detections = detector.detect(frame, conf=threshold)
            enrich_detections(detections)
            detections = video_tracker.update(detections)
            total_detections += len(detections)

            for det in detections:
                if det.get("is_new"):
                    category = det["waste_category"]
                    bin_name = det["bin_name"]
                    video_counter.increment(category)
                    waste_counter.increment(category)
                    csv_logger.log(det["object_id"], category, det["confidence"], bin_name)
                    if bin_controller.control_servo(bin_name) is not None:
                        video_servo_count += 1

            annotated = detector.annotate_frame(
                frame,
                detections,
                show_overlay=True,
                class_counts=video_counter.get_counts(),
            )
            writer.write(annotated)
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        Path(input_path).unlink(missing_ok=True)

    return JSONResponse(
        {
            "video_url": f"/api/video/{output_id}",
            "frames_processed": frame_count,
            "total_detections": total_detections,
            "unique_items": video_counter.get_total_including_unknown(),
            "label_counts": video_counter.get_counts(),
            "servo_actions_count": video_servo_count,
        }
    )


@app.get("/api/video/{video_id}")
async def get_video(video_id: str):
    """Serve a processed annotated video from the outputs directory."""
    if Path(video_id).name != video_id or not video_id.endswith(".mp4"):
        raise HTTPException(status_code=404, detail="Not found")
    path = config.OUTPUT_DIR / video_id
    if not path.exists():
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(path, media_type="video/mp4", filename="wastesort_" + video_id)


# ---------------------------------------------------------------------------
# API: Live webcam detection (WebSocket)
# ---------------------------------------------------------------------------


@app.websocket("/ws/webcam")
async def webcam_socket(websocket: WebSocket):
    """
    Receive base64 JPEG frames (either raw data URL or JSON ``{frame, conf}``),
    run YOLOv8s detection + tracking + waste classification + servo simulation,
    and return annotated frames and dashboard metrics.
    """
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            threshold = current_confidence

            # Support optional JSON envelope so the slider can tune confidence per frame.
            if raw.startswith("{"):
                try:
                    msg = json.loads(raw)
                    frame_data = msg.get("frame", "")
                    if "conf" in msg:
                        threshold = max(0.1, min(0.95, float(msg["conf"])))
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue
            else:
                frame_data = raw

            if "," in frame_data:
                frame_data = frame_data.split(",", 1)[1]

            if not frame_data:
                continue

            try:
                img_bytes = base64.b64decode(frame_data)
                np_arr = np.frombuffer(img_bytes, dtype=np.uint8)
                frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            except Exception:
                continue

            if frame is None:
                continue

            detections = detector.detect(frame, conf=threshold)
            enrich_detections(detections)
            detections = webcam_tracker.update(detections)

            servo_action = None
            for det in detections:
                category = det["waste_category"]
                bin_name = det["bin_name"]
                if det.get("is_new"):
                    waste_counter.increment(category)
                    csv_logger.log(det["object_id"], category, det["confidence"], bin_name)

                # Trigger servo simulation only for classified waste (respects cooldown).
                if servo_action is None and category != "Unknown":
                    triggered = bin_controller.control_servo(bin_name)
                    if triggered is not None:
                        servo_action = triggered

            # Fallback: if only unknown object is present, still respect cooldown.
            if servo_action is None and detections:
                top_det = max(detections, key=lambda d: d["confidence"])
                if top_det.get("is_new"):
                    servo_action = bin_controller.control_servo(top_det["bin_name"])

            annotated = detector.annotate_frame(
                frame,
                detections,
                show_overlay=True,
                class_counts=waste_counter.get_counts(),
            )

            await websocket.send_json(
                {
                    "image": bgr_to_base64_jpg(annotated, quality=72),
                    "detections": detections,
                    "fps": detector.get_fps(),
                    "class_counts": waste_counter.get_counts(),
                    "total_count": waste_counter.get_total(),
                    "tracked_objects": webcam_tracker.get_tracked_count(),
                    "servo_action": servo_action,
                }
            )
    except WebSocketDisconnect:
        pass


# ---------------------------------------------------------------------------
# Serve frontend
# ---------------------------------------------------------------------------

app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")
