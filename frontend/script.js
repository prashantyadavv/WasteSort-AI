// ---------------------------------------------------------------------------
// WasteSort — Frontend Logic & Dashboard
// ---------------------------------------------------------------------------

const API_BASE = ""; // same origin as backend

const WASTE_CATEGORIES = ["Paper", "Plastic", "Metal", "Glass", "Cardboard", "Organic"];

const WASTE_COLORS = {
  Paper: "#60a5fa",
  Plastic: "#facc15",
  Metal: "#a1a1aa",
  Glass: "#67e8f9",
  Cardboard: "#fb923c",
  Organic: "#4ade80",
  Unknown: "#9ca3af",
};

// Dashboard state
let classCountsState = {
  Paper: 0,
  Plastic: 0,
  Metal: 0,
  Glass: 0,
  Cardboard: 0,
  Organic: 0,
};
let totalCountState = 0;
let currentConfidence = 0.50;
let servoLog = [];
let servoPulseTimer = null;

// ---------------------------------------------------------------------------
// Shared Helpers
// ---------------------------------------------------------------------------

function categoryClass(category) {
  const key = (category || "Unknown").toLowerCase();
  return WASTE_CATEGORIES.map((c) => c.toLowerCase()).includes(key)
    ? `cat-${key}`
    : "cat-unknown";
}

function renderWasteDetections(container, detections, extraSummary) {
  container.hidden = false;
  container.innerHTML = "";

  const summary = document.createElement("div");
  summary.className = "results-summary";
  summary.innerHTML =
    extraSummary ??
    `Detected <strong>${detections.length}</strong> waste item${detections.length === 1 ? "" : "s"}`;
  container.appendChild(summary);

  const list = document.createElement("div");
  list.className = "detection-list";

  if (!detections || detections.length === 0) {
    const none = document.createElement("span");
    none.className = "hint";
    none.textContent = "Nothing detected above the confidence threshold.";
    list.appendChild(none);
  } else {
    for (const d of detections) {
      const category = d.waste_category || "Unknown";
      const binName = d.bin_name || "General Waste Bin";
      const idTag = d.object_id != null ? `#${d.object_id} ` : "";
      const chip = document.createElement("div");
      chip.className = `detection-chip ${categoryClass(category)}`;
      chip.innerHTML = `
        <span>${idTag}<strong>${category}</strong> (${d.label})</span>
        <span class="chip-bin">→ ${binName}</span>
        <span class="conf">${(d.confidence * 100).toFixed(0)}%</span>
      `;
      list.appendChild(chip);
    }
  }

  container.appendChild(list);
  return list;
}

function setupDropZone(frameEl, inputEl, onFile) {
  frameEl.addEventListener("click", () => inputEl.click());
  inputEl.addEventListener("change", () => {
    if (inputEl.files[0]) onFile(inputEl.files[0]);
  });
  ["dragenter", "dragover"].forEach((evt) =>
    frameEl.addEventListener(evt, (e) => {
      e.preventDefault();
      frameEl.classList.add("drag-over");
    })
  );
  ["dragleave", "drop"].forEach((evt) =>
    frameEl.addEventListener(evt, (e) => {
      e.preventDefault();
      frameEl.classList.remove("drag-over");
    })
  );
  frameEl.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files[0];
    if (file) onFile(file);
  });
}

// ---------------------------------------------------------------------------
// Dashboard Rendering
// ---------------------------------------------------------------------------

const headerFps = document.getElementById("headerFps");
const totalWasteCount = document.getElementById("totalWasteCount");
const currentDetectionCard = document.getElementById("currentDetectionCard");
const servoIndicator = document.getElementById("servoIndicator");
const servoStatusLabel = document.getElementById("servoStatusLabel");
const cdObject = document.getElementById("cdObject");
const cdCategory = document.getElementById("cdCategory");
const cdConfidence = document.getElementById("cdConfidence");
const cdFps = document.getElementById("cdFps");
const cdBin = document.getElementById("cdBin");
const cdServoCommand = document.getElementById("cdServoCommand");
const servoLogEl = document.getElementById("servoLog");
const servoLogCount = document.getElementById("servoLogCount");
const confidenceSlider = document.getElementById("confidenceSlider");
const confidenceValue = document.getElementById("confidenceValue");
const exportCsvBtn = document.getElementById("exportCsvBtn");
const resetStatsBtn = document.getElementById("resetStatsBtn");
const dashboardHint = document.getElementById("dashboardHint");

function renderClassCounts(counts, total) {
  classCountsState = { ...classCountsState, ...(counts || {}) };
  for (const cat of WASTE_CATEGORIES) {
    const el = document.getElementById(`count-${cat}`);
    if (el) el.textContent = classCountsState[cat] ?? 0;
  }
  totalCountState =
    typeof total === "number"
      ? total
      : WASTE_CATEGORIES.reduce((sum, c) => sum + (classCountsState[c] || 0), 0);
  totalWasteCount.textContent = totalCountState;
}

function renderCurrentDetection(detection, fps) {
  if (typeof fps === "number" && fps > 0) {
    const fpsStr = fps.toFixed(1);
    headerFps.textContent = `FPS: ${fpsStr}`;
    cdFps.textContent = fpsStr;
  }

  if (!detection) {
    currentDetectionCard.classList.remove("active");
    cdObject.textContent = "—";
    cdCategory.textContent = "—";
    cdConfidence.textContent = "—";
    cdBin.textContent = "Waiting for object…";
    cdBin.style.borderLeftColor = WASTE_COLORS.Unknown;
    return;
  }

  const category = detection.waste_category || "Unknown";
  const binName = detection.bin_name || "General Waste Bin";
  const color = WASTE_COLORS[category] || WASTE_COLORS.Unknown;

  currentDetectionCard.classList.add("active");
  cdObject.textContent = detection.label;
  cdCategory.textContent = category;
  cdCategory.style.color = color;
  cdConfidence.textContent = `${(detection.confidence * 100).toFixed(0)}%`;
  cdBin.textContent = binName;
  cdBin.style.borderLeftColor = color;
}

function renderServoLog() {
  servoLogCount.textContent = `${servoLog.length} action${servoLog.length === 1 ? "" : "s"}`;
  servoLogEl.innerHTML = "";

  if (servoLog.length === 0) {
    const empty = document.createElement("div");
    empty.className = "servo-empty";
    empty.textContent = "No servo commands issued yet.";
    servoLogEl.appendChild(empty);
    return;
  }

  for (const item of servoLog) {
    const row = document.createElement("div");
    row.className = "servo-log-entry";
    row.innerHTML = `
      <span class="servo-time">${item.timestamp}</span>
      <span class="servo-action">${item.action}</span>
      <span class="servo-bin">${item.bin_name}</span>
    `;
    servoLogEl.appendChild(row);
  }
}

function addServoAction(action) {
  if (!action) return;
  servoLog.unshift(action);
  if (servoLog.length > 50) servoLog = servoLog.slice(0, 50);
  renderServoLog();

  cdServoCommand.textContent = `Servo: ${action.action}${action.simulated ? " (SIM)" : ""}`;
  servoIndicator.classList.add("active");
  servoStatusLabel.textContent = "ACTUATOR TRIGGERED";

  if (servoPulseTimer) clearTimeout(servoPulseTimer);
  servoPulseTimer = setTimeout(() => {
    servoIndicator.classList.remove("active");
    servoStatusLabel.textContent = "SIMULATION IDLE";
  }, 1500);
}

function updateDashboard(wsData) {
  renderClassCounts(wsData.class_counts, wsData.total_count);
  const top =
    wsData.detections && wsData.detections.length > 0
      ? wsData.detections.reduce((best, cur) =>
          cur.confidence > best.confidence ? cur : best
        )
      : null;
  renderCurrentDetection(top, wsData.fps);
  if (wsData.servo_action) addServoAction(wsData.servo_action);
}

async function syncStats() {
  try {
    const res = await fetch(`${API_BASE}/api/stats`);
    if (!res.ok) return;
    const stats = await res.json();
    renderClassCounts(stats.class_counts, stats.total_count);
    if (stats.fps > 0) {
      headerFps.textContent = `FPS: ${stats.fps.toFixed(1)}`;
      cdFps.textContent = stats.fps.toFixed(1);
    }
  } catch {
    // ignore transient errors
  }
}

async function syncServoLog() {
  try {
    const res = await fetch(`${API_BASE}/api/servo-log`);
    if (!res.ok) return;
    const data = await res.json();
    servoLog = data.actions || [];
    renderServoLog();
  } catch {
    // ignore transient errors
  }
}

confidenceSlider.addEventListener("input", () => {
  currentConfidence = parseFloat(confidenceSlider.value);
  confidenceValue.textContent = `${Math.round(currentConfidence * 100)}%`;
});

confidenceSlider.addEventListener("change", async () => {
  currentConfidence = parseFloat(confidenceSlider.value);
  try {
    await fetch(`${API_BASE}/api/config`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confidence_threshold: currentConfidence }),
    });
  } catch {
    // still sent per WebSocket frame
  }
});

exportCsvBtn.addEventListener("click", async () => {
  dashboardHint.textContent = "";
  dashboardHint.classList.remove("error");
  try {
    const res = await fetch(`${API_BASE}/api/export-csv`);
    if (!res.ok) throw new Error(`Server responded ${res.status}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "waste_detections.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    dashboardHint.textContent = "CSV exported.";
  } catch (err) {
    dashboardHint.textContent = `Export failed: ${err.message}`;
    dashboardHint.classList.add("error");
  }
});

resetStatsBtn.addEventListener("click", async () => {
  dashboardHint.textContent = "";
  dashboardHint.classList.remove("error");
  try {
    const res = await fetch(`${API_BASE}/api/reset-stats`, { method: "POST" });
    if (!res.ok) throw new Error(`Server responded ${res.status}`);
    renderClassCounts(
      { Paper: 0, Plastic: 0, Metal: 0, Glass: 0, Cardboard: 0, Organic: 0 },
      0
    );
    servoLog = [];
    renderServoLog();
    renderCurrentDetection(null, 0);
    cdServoCommand.textContent = "Servo: —";
    dashboardHint.textContent = "Stats reset.";
  } catch (err) {
    dashboardHint.textContent = `Reset failed: ${err.message}`;
    dashboardHint.classList.add("error");
  }
});

// ---------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------

const tabs = document.querySelectorAll(".tab");
const panels = document.querySelectorAll(".panel");

tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    tabs.forEach((t) => {
      t.classList.remove("active");
      t.setAttribute("aria-selected", "false");
    });
    panels.forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    tab.setAttribute("aria-selected", "true");
    document.getElementById(`panel-${tab.dataset.tab}`).classList.add("active");

    if (tab.dataset.tab !== "webcam") stopWebcam();
  });
});

// ---------------------------------------------------------------------------
// Backend Health & Initial Config Load
// ---------------------------------------------------------------------------

const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");

fetch(`${API_BASE}/api/health`)
  .then((r) => {
    if (!r.ok) throw new Error();
    return r.json();
  })
  .then((data) => {
    statusDot.classList.add("ok");
    statusText.textContent = `online · ${data.model}`;
    if (typeof data.confidence_threshold === "number") {
      currentConfidence = data.confidence_threshold;
      confidenceSlider.value = currentConfidence.toFixed(2);
      confidenceValue.textContent = `${Math.round(currentConfidence * 100)}%`;
    }
    syncStats();
    syncServoLog();
  })
  .catch(() => {
    statusDot.classList.add("bad");
    statusText.textContent = "backend unreachable";
  });

// ---------------------------------------------------------------------------
// IMAGE TAB
// ---------------------------------------------------------------------------

const imageDrop = document.getElementById("imageDrop");
const imageInput = document.getElementById("imageInput");
const imageEmptyState = document.getElementById("imageEmptyState");
const imagePreview = document.getElementById("imagePreview");
const imageDetectBtn = document.getElementById("imageDetectBtn");
const imageResetBtn = document.getElementById("imageResetBtn");
const imageHint = document.getElementById("imageHint");
const imageResults = document.getElementById("imageResults");

let selectedImageFile = null;

setupDropZone(imageDrop, imageInput, (file) => {
  selectedImageFile = file;
  imagePreview.src = URL.createObjectURL(file);
  imagePreview.hidden = false;
  imageEmptyState.hidden = true;
  imageDetectBtn.disabled = false;
  imageResetBtn.disabled = false;
  imageHint.textContent = file.name;
  imageResults.hidden = true;
});

imageResetBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  selectedImageFile = null;
  imageInput.value = "";
  imagePreview.hidden = true;
  imageEmptyState.hidden = false;
  imageDetectBtn.disabled = true;
  imageResetBtn.disabled = true;
  imageHint.textContent = "";
  imageResults.hidden = true;
});

imageDetectBtn.addEventListener("click", async (e) => {
  e.stopPropagation();
  if (!selectedImageFile) return;

  imageDetectBtn.disabled = true;
  imageDetectBtn.textContent = "Analyzing…";
  imageHint.textContent = "";
  imageHint.classList.remove("error");

  try {
    const formData = new FormData();
    formData.append("file", selectedImageFile);
    formData.append("conf", currentConfidence.toString());

    const res = await fetch(`${API_BASE}/api/detect/image`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) throw new Error(`Server responded ${res.status}`);
    const data = await res.json();

    imagePreview.src = data.image;
    const servoCount = (data.servo_actions || []).length;
    renderWasteDetections(
      imageResults,
      data.detections,
      `Found <strong>${data.count}</strong> item${data.count === 1 ? "" : "s"} · <strong>${servoCount}</strong> servo command${servoCount === 1 ? "" : "s"} simulated`
    );

    if (data.servo_actions) {
      for (const action of data.servo_actions) addServoAction(action);
    }
    syncStats();
  } catch (err) {
    imageHint.textContent = `Error: ${err.message}`;
    imageHint.classList.add("error");
  } finally {
    imageDetectBtn.disabled = false;
    imageDetectBtn.textContent = "Analyze waste";
  }
});

// ---------------------------------------------------------------------------
// VIDEO TAB
// ---------------------------------------------------------------------------

const videoDrop = document.getElementById("videoDrop");
const videoInput = document.getElementById("videoInput");
const videoEmptyState = document.getElementById("videoEmptyState");
const videoPreview = document.getElementById("videoPreview");
const videoDetectBtn = document.getElementById("videoDetectBtn");
const videoResetBtn = document.getElementById("videoResetBtn");
const videoHint = document.getElementById("videoHint");
const videoResults = document.getElementById("videoResults");

let selectedVideoFile = null;

setupDropZone(videoDrop, videoInput, (file) => {
  selectedVideoFile = file;
  videoPreview.src = URL.createObjectURL(file);
  videoPreview.hidden = false;
  videoEmptyState.hidden = true;
  videoDetectBtn.disabled = false;
  videoResetBtn.disabled = false;
  videoHint.textContent = file.name;
  videoResults.hidden = true;
});

videoResetBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  selectedVideoFile = null;
  videoInput.value = "";
  videoPreview.hidden = true;
  videoEmptyState.hidden = false;
  videoDetectBtn.disabled = true;
  videoResetBtn.disabled = true;
  videoHint.textContent = "";
  videoResults.hidden = true;
});

videoDetectBtn.addEventListener("click", async (e) => {
  e.stopPropagation();
  if (!selectedVideoFile) return;

  videoDetectBtn.disabled = true;
  videoDetectBtn.textContent = "Processing… this can take a while";
  videoHint.textContent = "";
  videoHint.classList.remove("error");

  try {
    const formData = new FormData();
    formData.append("file", selectedVideoFile);
    formData.append("conf", currentConfidence.toString());

    const res = await fetch(`${API_BASE}/api/detect/video`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) throw new Error(`Server responded ${res.status}`);
    const data = await res.json();

    videoPreview.src = data.video_url;

    videoResults.hidden = false;
    videoResults.innerHTML = "";

    const summary = document.createElement("div");
    summary.className = "results-summary";
    summary.innerHTML = `Processed <strong>${data.frames_processed}</strong> frames · <strong>${data.unique_items ?? data.total_detections}</strong> unique tracked items · <strong>${data.servo_actions_count ?? 0}</strong> servo actions`;
    videoResults.appendChild(summary);

    const list = document.createElement("div");
    list.className = "detection-list";
    const entries = Object.entries(data.label_counts || {}).filter(([, c]) => c > 0);
    if (entries.length === 0) {
      const none = document.createElement("span");
      none.className = "hint";
      none.textContent = "No classified waste items detected in this video.";
      list.appendChild(none);
    } else {
      for (const [category, count] of entries) {
        const chip = document.createElement("div");
        chip.className = `detection-chip ${categoryClass(category)}`;
        chip.innerHTML = `<span><strong>${category}</strong></span><span class="conf">${count}×</span>`;
        list.appendChild(chip);
      }
    }
    videoResults.appendChild(list);

    const link = document.createElement("a");
    link.href = data.video_url;
    link.className = "download-link";
    link.textContent = "Download annotated video ↓";
    link.download = "wastesort_detected.mp4";
    videoResults.appendChild(link);

    syncStats();
    syncServoLog();
  } catch (err) {
    videoHint.textContent = `Error: ${err.message}`;
    videoHint.classList.add("error");
  } finally {
    videoDetectBtn.disabled = false;
    videoDetectBtn.textContent = "Process video";
  }
});

// ---------------------------------------------------------------------------
// WEBCAM TAB
// ---------------------------------------------------------------------------

const webcamEmptyState = document.getElementById("webcamEmptyState");
const webcamVideo = document.getElementById("webcamVideo");
const webcamCanvas = document.getElementById("webcamCanvas");
const liveBadge = document.getElementById("liveBadge");
const webcamStartBtn = document.getElementById("webcamStartBtn");
const webcamStopBtn = document.getElementById("webcamStopBtn");
const webcamHint = document.getElementById("webcamHint");
const webcamResults = document.getElementById("webcamResults");

let webcamStream = null;
let webcamSocket = null;
let webcamSendLoop = null;
let webcamPreviewLoop = null;
let awaitingResponse = false;

function wsProtocol() {
  return window.location.protocol === "https:" ? "wss:" : "ws:";
}

/**
 * Wait until the <video> element is actually producing visible frames.
 * Resolves when the "playing" event fires, or after a timeout fallback.
 */
function waitForVideoReady(videoEl, timeoutMs = 3000) {
  return new Promise((resolve) => {
    if (videoEl.readyState >= 3 && !videoEl.paused) {
      resolve();
      return;
    }
    let resolved = false;
    const done = () => {
      if (!resolved) {
        resolved = true;
        resolve();
      }
    };
    videoEl.addEventListener("playing", done, { once: true });
    setTimeout(done, timeoutMs);
  });
}

async function startWebcam() {
  webcamStartBtn.disabled = true;
  webcamHint.textContent = "requesting camera…";
  webcamHint.classList.remove("error");

  // --- 1. Get the camera stream ---
  try {
    webcamStream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
      audio: false,
    });
  } catch (err) {
    webcamHint.textContent = `Could not access camera: ${err.message}`;
    webcamHint.classList.add("error");
    webcamStartBtn.disabled = false;
    return;
  }

  // --- 2. Attach stream to offscreen <video> element and wait for it ---
  webcamVideo.srcObject = webcamStream;
  webcamVideo.setAttribute("playsinline", "true");
  webcamVideo.muted = true;

  try {
    await webcamVideo.play();
  } catch (err) {
    webcamHint.textContent = `Camera play failed: ${err.message}`;
    webcamHint.classList.add("error");
    webcamStream.getTracks().forEach((t) => t.stop());
    webcamStream = null;
    webcamStartBtn.disabled = false;
    return;
  }

  webcamHint.textContent = "waiting for camera feed…";
  await waitForVideoReady(webcamVideo, 3000);

  const vw = webcamVideo.videoWidth || 640;
  const vh = webcamVideo.videoHeight || 480;

  // Keep <video> rendered offscreen so Chromium keeps decoding frames.
  webcamVideo.hidden = false;
  webcamVideo.classList.add("webcam-video-offscreen");
  webcamEmptyState.hidden = true;
  webcamCanvas.hidden = false;
  webcamCanvas.width = vw;
  webcamCanvas.height = vh;
  liveBadge.hidden = false;
  webcamStopBtn.disabled = false;

  const captureCanvas = document.createElement("canvas");
  captureCanvas.width = vw;
  captureCanvas.height = vh;
  const captureCtx = captureCanvas.getContext("2d");
  const displayCtx = webcamCanvas.getContext("2d");

  // --- 3. Local preview loop at ~30fps ---
  webcamPreviewLoop = setInterval(() => {
    if (webcamVideo.readyState >= 2) {
      displayCtx.drawImage(webcamVideo, 0, 0, vw, vh);
    }
  }, 33);

  // --- 4. Open WebSocket and send frames for detection ---
  webcamHint.textContent = "connecting…";
  const socketUrl = `${wsProtocol()}//${window.location.host}/ws/webcam`;
  webcamSocket = new WebSocket(socketUrl);

  webcamSocket.onopen = () => {
    webcamHint.textContent = "live";
    webcamSendLoop = setInterval(() => {
      if (awaitingResponse || webcamSocket.readyState !== WebSocket.OPEN) return;
      if (webcamVideo.readyState < 2) return;
      captureCtx.drawImage(webcamVideo, 0, 0, vw, vh);
      const frameData = captureCanvas.toDataURL("image/jpeg", 0.6);
      webcamSocket.send(
        JSON.stringify({
          frame: frameData,
          conf: currentConfidence,
        })
      );
      awaitingResponse = true;
    }, 250);
  };

  webcamSocket.onmessage = (event) => {
    awaitingResponse = false;
    const data = JSON.parse(event.data);

    const img = new Image();
    img.onload = () => displayCtx.drawImage(img, 0, 0, vw, vh);
    img.src = data.image;

    renderWasteDetections(
      webcamResults,
      data.detections,
      `Live — <strong>${data.detections.length}</strong> object${data.detections.length === 1 ? "" : "s"} · Tracked: <strong>${data.tracked_objects ?? 0}</strong>`
    );
    updateDashboard(data);
  };

  webcamSocket.onerror = () => {
    webcamHint.textContent = "connection error — is the backend running?";
    webcamHint.classList.add("error");
  };

  webcamSocket.onclose = () => {
    if (webcamHint.textContent === "live") webcamHint.textContent = "disconnected";
  };
}

function stopWebcam() {
  if (webcamSendLoop) clearInterval(webcamSendLoop);
  webcamSendLoop = null;

  if (webcamPreviewLoop) clearInterval(webcamPreviewLoop);
  webcamPreviewLoop = null;

  awaitingResponse = false;

  if (webcamSocket) {
    webcamSocket.close();
    webcamSocket = null;
  }
  if (webcamStream) {
    webcamStream.getTracks().forEach((t) => t.stop());
    webcamStream = null;
  }
  if (webcamVideo) {
    webcamVideo.srcObject = null;
    webcamVideo.classList.remove("webcam-video-offscreen");
    webcamVideo.hidden = true;
  }

  webcamCanvas.hidden = true;
  liveBadge.hidden = true;
  webcamEmptyState.hidden = false;
  webcamStartBtn.disabled = false;
  webcamStopBtn.disabled = true;
  webcamHint.textContent = "";
  webcamResults.hidden = true;
}

webcamStartBtn.addEventListener("click", startWebcam);
webcamStopBtn.addEventListener("click", stopWebcam);
