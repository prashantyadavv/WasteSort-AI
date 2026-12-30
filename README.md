# WasteSort — AI-Based Smart Waste Segregation System

WasteSort transforms a FastAPI + YOLOv8 web app into a modular, real-time Smart Waste Segregation System capable of detecting, tracking, classifying, and routing waste items to the correct bin — complete with simulated servo/conveyor control, live dashboard metrics, and CSV export.

## Project Objective & Problem Statement

Manual waste sorting is slow, inconsistent, and error-prone, causing recyclable materials to be contaminated and sent to landfills. WasteSort automates visual waste identification using computer vision so waste items captured via image, video, or live webcam can be classified into target recycling streams and routed to the correct bin automatically.

## System Architecture

```text
WEBCAM / IMAGE / VIDEO
        ↓
     YOLOv8s (backend/detector.py)
        ↓
  Object Tracking (backend/tracker.py)
        ↓
Waste Classification (backend/waste_classifier.py)
        ↓
   Bin Decision — determine_bin()
        ↓
Servo/Conveyor Simulation (backend/bin_controller.py)
        ↓
CSV Logger (backend/csv_logger.py) + Live Web Dashboard (frontend/)
```

## Project Structure

```text
Yolo/
├── backend/
│   ├── app.py                # FastAPI server (Image, Video, WebSocket Webcam, Dashboard APIs)
│   ├── config.py             # Thresholds, class/bin mappings, colors, cooldown settings
│   ├── detector.py           # WasteDetector class wrapping YOLOv8s + FPS tracking + HUD overlay
│   ├── waste_classifier.py   # classify_waste(), determine_bin(), WasteCounter
│   ├── bin_controller.py     # BinController with control_servo() simulation & cooldown
│   ├── tracker.py            # Centroid-based ObjectTracker (prevents double counting)
│   ├── csv_logger.py         # Thread-safe CSV detection logger
│   ├── models/               # Drop custom-trained best.pt here
│   ├── outputs/              # Annotated videos and CSV logs
│   └── requirements.txt
├── frontend/
│   ├── index.html            # WasteSort web UI & live dashboard
│   ├── style.css             # Dark eco-themed dashboard styling
│   └── script.js             # Webcam loop, WebSocket client, live stats, CSV export
└── README.md
```

## How YOLOv8 Works

YOLOv8 ("You Only Look Once" version 8) is a single-stage object detector that divides an input image into a grid and predicts bounding boxes, objectness scores, and class probabilities in a single forward pass. This enables real-time performance on standard CPUs and GPUs.

By default, WasteSort uses `yolov8s.pt` (Small variant — a balance between speed and accuracy). When using pretrained COCO weights out-of-the-box, overlapping COCO classes are mapped into waste categories. For production accuracy on dedicated waste items, swap in a custom-trained `models/best.pt` via the `YOLO_MODEL` environment variable.

## Waste-to-Bin Mapping

| Waste Category | Destination Bin | Example COCO Classes (Default Model) |
| --- | --- | --- |
| **Paper** | Paper Bin | `book` |
| **Cardboard** | Paper/Cardboard Bin | `suitcase` |
| **Plastic** | Plastic Bin | `bottle`, `cup`, `toothbrush`, `remote`, `cell phone`, `mouse`, `keyboard` |
| **Metal** | Metal Bin | `fork`, `knife`, `spoon`, `scissors`, `clock` |
| **Glass** | Glass Bin | `wine glass`, `vase` |
| **Organic** | Organic Bin | `banana`, `apple`, `sandwich`, `orange`, `broccoli`, `carrot`, `hot dog`, `pizza`, `donut`, `cake` |
| **Unknown** | General Waste Bin | Any unmapped class |

## Installation & Running

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Then open **http://localhost:8000** in your browser.

To run with a specific model file (e.g., local `yolov8n.pt` offline or a custom-trained `models/best.pt`):

```powershell
$env:YOLO_MODEL="yolov8n.pt"
uvicorn app:app --host 0.0.0.0 --port 8000
```

## Dataset Preparation & Training a Custom Model

1. Download a labeled waste dataset such as **TrashNet** or **TACO** and convert annotations to YOLO format (`class_id x_center y_center width height`, normalized 0–1).
2. Organize into:
   ```text
   dataset/
   ├── images/train/
   ├── images/val/
   ├── labels/train/
   ├── labels/val/
   └── data.yaml
   ```
3. Example `data.yaml`:
   ```yaml
   path: ./dataset
   train: images/train
   val: images/val
   names:
     0: Paper
     1: Plastic
     2: Metal
     3: Glass
     4: Cardboard
     5: Organic
   ```
4. Train YOLOv8s:
   ```powershell
   yolo detect train model=yolov8s.pt data=dataset/data.yaml epochs=50 imgsz=640
   ```
5. Copy `runs/detect/train/weights/best.pt` to `backend/models/best.pt` and run with `YOLO_MODEL=models/best.pt`.

## Hardware Integration Concept

`backend/bin_controller.py` exposes `control_servo(bin_name)` with:
- **Simulation Mode (default):** Logs commands such as `[SERVO SIM] MOVE_TO_PLASTIC_BIN — 2026-08-16 23:30:00` and streams them to the web dashboard.
- **Cooldown Protection:** Suppresses duplicate triggers for the same bin within `SERVO_COOLDOWN_SECONDS` (default `3.0s`).
- **Physical Hardware Path:** Set `SIMULATION_MODE = False` and replace the log action in `control_servo()` with serial/GPIO commands to an Arduino, Raspberry Pi PWM servo driver, conveyor motor relay, or robotic arm controller.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Server health, active model, threshold |
| `GET` | `/api/config` | Current config, bin colors, waste classes |
| `POST` | `/api/config` | Update `confidence_threshold` at runtime |
| `GET` | `/api/stats` | Per-class counts, total count, FPS, CSV stats |
| `GET` | `/api/servo-log` | Recent simulated servo commands |
| `POST` | `/api/reset-stats` | Reset counters, tracker, and servo log |
| `GET` | `/api/export-csv` | Download session CSV log |
| `POST` | `/api/detect/image` | Analyze uploaded image |
| `POST` | `/api/detect/video` | Analyze & annotate uploaded video |
| `WS` | `/ws/webcam` | Real-time webcam detection stream |

## CSV Export Format

Columns logged to `backend/outputs/logs/waste_detections_<timestamp>.csv`:

```text
timestamp,object_id,waste_class,confidence,destination_bin
```

## Evaluation Metrics (Custom Model Training)

When training and validating a custom waste model with `yolo detect val model=backend/models/best.pt data=dataset/data.yaml`, record these metrics:

- **Precision:** Fraction of predicted waste detections that are correct.
- **Recall:** Fraction of actual waste items successfully detected.
- **F1-Score:** Harmonic mean of precision and recall (`2 * P * R / (P + R)`).
- **mAP@50:** Mean Average Precision at IoU threshold 0.50.
- **mAP@50:95:** Mean Average Precision averaged across IoU thresholds 0.50 to 0.95.
- **FPS / Inference Time:** Measured live by `WasteDetector.get_fps()` and displayed in the dashboard header.

*(Exact accuracy numbers depend on the custom dataset you train with; default COCO weights are provided only for out-of-the-box demonstration.)*

## Key Modifications from the Original Project

1. **Modular Backend:** Split detection logic out of `app.py` into `config.py`, `detector.py`, `waste_classifier.py`, `bin_controller.py`, `tracker.py`, and `csv_logger.py`.
2. **YOLOv8s Default:** Switched default model in `config.py` from `yolov8n.pt` to `yolov8s.pt` (configurable via `YOLO_MODEL`).
3. **Preserved Working Pipelines:** Kept FastAPI image, video, and WebSocket webcam routes along with the browser offscreen-video fix and `NoCacheStaticMiddleware`.
4. **Live Waste Dashboard:** Redesigned the frontend into **WasteSort** with 6 category counters, current detection card, FPS readout, confidence threshold slider, servo action log, and CSV export/reset controls.

## Future Improvements

- Train on a combined TrashNet + TACO dataset for true waste-material classification (e.g., distinguishing plastic vs. glass bottles).
- Upgrade centroid tracker to ByteTrack/DeepSORT for dense conveyor belts.
- Add multi-bin Arduino/ESP32 serial integration and conveyor speed synchronization.
- Add analytics charts (hourly waste trends, recycling rate percentage).
