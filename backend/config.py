"""
Smart Waste Segregation System — Configuration
----------------------------------------------
Central configuration for thresholds, class mappings, bin assignments,
color palettes, object tracking, CSV logging, and hardware simulation.
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)
CSV_LOG_DIR = OUTPUT_DIR / "logs"
CSV_LOG_DIR.mkdir(exist_ok=True)
MODELS_DIR = BASE_DIR / "models"
MODELS_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
# Defaults to yolov8s.pt (auto-downloaded by ultralytics if missing).
# Can be overridden with the YOLO_MODEL environment variable, or swapped
# to a custom-trained waste model such as "models/best.pt".
MODEL_PATH = os.environ.get("YOLO_MODEL", "yolov8s.pt")

# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------
CONFIDENCE_THRESHOLD = 0.50

# ---------------------------------------------------------------------------
# Target waste classes
# ---------------------------------------------------------------------------
WASTE_CLASSES = ["Paper", "Plastic", "Metal", "Glass", "Cardboard", "Organic"]

# ---------------------------------------------------------------------------
# COCO class → Waste category mapping
# YOLOv8s pretrained on COCO knows 80 classes. Relevant classes are mapped
# into the 6 target waste categories; unmapped classes map to "Unknown".
# Custom-trained models whose names already match WASTE_CLASSES are handled
# directly in waste_classifier.py.
# ---------------------------------------------------------------------------
COCO_TO_WASTE_MAP = {
    # Paper
    "book": "Paper",
    # Cardboard
    "suitcase": "Cardboard",
    # Plastic
    "bottle": "Plastic",
    "cup": "Plastic",
    "toothbrush": "Plastic",
    "remote": "Plastic",
    "cell phone": "Plastic",
    "mouse": "Plastic",
    "keyboard": "Plastic",
    # Metal
    "fork": "Metal",
    "knife": "Metal",
    "spoon": "Metal",
    "scissors": "Metal",
    "clock": "Metal",
    # Glass
    "wine glass": "Glass",
    "vase": "Glass",
    # Organic
    "banana": "Organic",
    "apple": "Organic",
    "sandwich": "Organic",
    "orange": "Organic",
    "broccoli": "Organic",
    "carrot": "Organic",
    "hot dog": "Organic",
    "pizza": "Organic",
    "donut": "Organic",
    "cake": "Organic",
}

# ---------------------------------------------------------------------------
# Waste category → Destination bin mapping
# ---------------------------------------------------------------------------
WASTE_TO_BIN_MAP = {
    "Paper": "Paper Bin",
    "Cardboard": "Paper/Cardboard Bin",
    "Plastic": "Plastic Bin",
    "Metal": "Metal Bin",
    "Glass": "Glass Bin",
    "Organic": "Organic Bin",
    "Unknown": "General Waste Bin",
}

# ---------------------------------------------------------------------------
# Colors — BGR for OpenCV drawing, Hex for the web dashboard
# ---------------------------------------------------------------------------
BIN_COLORS_BGR = {
    "Paper Bin": (250, 165, 96),           # blue
    "Paper/Cardboard Bin": (60, 146, 251), # orange
    "Plastic Bin": (21, 204, 250),         # yellow
    "Metal Bin": (170, 161, 161),          # silver
    "Glass Bin": (249, 232, 103),          # cyan
    "Organic Bin": (128, 222, 74),         # green
    "General Waste Bin": (175, 163, 156),  # gray
}

BIN_COLORS_HEX = {
    "Paper Bin": "#60a5fa",
    "Paper/Cardboard Bin": "#fb923c",
    "Plastic Bin": "#facc15",
    "Metal Bin": "#a1a1aa",
    "Glass Bin": "#67e8f9",
    "Organic Bin": "#4ade80",
    "General Waste Bin": "#9ca3af",
}

WASTE_COLORS_HEX = {
    "Paper": "#60a5fa",
    "Cardboard": "#fb923c",
    "Plastic": "#facc15",
    "Metal": "#a1a1aa",
    "Glass": "#67e8f9",
    "Organic": "#4ade80",
    "Unknown": "#9ca3af",
}

# ---------------------------------------------------------------------------
# Hardware simulation
# ---------------------------------------------------------------------------
SERVO_COOLDOWN_SECONDS = 3.0
SIMULATION_MODE = True  # Keep True when no physical servo/actuator is attached

# ---------------------------------------------------------------------------
# Object tracker
# ---------------------------------------------------------------------------
TRACKER_MAX_DISAPPEARED = 15  # frames before deregistering an object ID
TRACKER_MAX_DISTANCE = 80     # max pixel distance for centroid matching

# ---------------------------------------------------------------------------
# CSV logging
# ---------------------------------------------------------------------------
CSV_LOG_ENABLED = True
