"""
Smart Traffic Controller — Python ↔ ESP32 via Serial
Supports: car, truck, ambulance, pedestrian (your dataset classes)
Arduino commands used:
  EMERGENCY_<LANE>          → clear ambulance path
  PED                       → all yellow + pedestrian phase
  IDLE                      → all red (startup / no traffic)
  <LANE>_BLOCKED_<L2>_<L3>  → green + yellow on blocked lanes
  <LANE>                    → normal green
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import serial
import serial.tools.list_ports
from ultralytics import YOLO

# ── Constants ─────────────────────────────────────────────────────────────────
LANES = ("NORTH", "SOUTH", "EAST", "WEST")
VEHICLE_CLASSES   = {"car", "truck"}
EMERGENCY_CLASSES = {"ambulance"}
PEDESTRIAN_CLASSES = {"pedestrian"}


# ── Serial helpers ────────────────────────────────────────────────────────────
def find_esp32_port() -> Optional[str]:
    """Auto-detect ESP32 USB-Serial port (CP210x / CH340 / FTDI)."""
    keywords = ["CP210", "CH340", "FTDI", "USB Serial", "Silicon Labs"]
    for port in serial.tools.list_ports.comports():
        if any(kw.lower() in (port.description or "").lower() for kw in keywords):
            return port.device
    return None


def open_serial(port: str, baud: int = 115200) -> serial.Serial:
    ser = serial.Serial(port, baud, timeout=1)
    time.sleep(2)          # let ESP32 boot after DTR reset
    return ser


def send_command(ser: Optional[serial.Serial], cmd: str, last_cmd: str) -> str:
    """Send cmd only if it changed. Returns the command actually sent."""
    if cmd == last_cmd:
        return last_cmd
    print(f"[SERIAL → ESP32] {cmd}")
    if ser:
        try:
            ser.write((cmd + "\n").encode())
        except serial.SerialException as exc:
            print(f"[WARN] Serial write failed: {exc}")
    return cmd


# ── Model / path helpers ──────────────────────────────────────────────────────
def resolve_model_path(project_root: Path) -> Path:
    candidates = [
        project_root / "runs" / "detect" / "train-2" / "weights" / "best.pt",
        project_root / "runs" / "detect" / "train-2" / "weights" / "last.pt",
        project_root / "runs" / "detect" / "train"   / "weights" / "best.pt",
        project_root / "runs" / "detect" / "train"   / "weights" / "last.pt",
    ]
    for c in candidates:
        if c.exists():
            return c
    return Path("yolov8n.pt")


# ── Detection helpers ─────────────────────────────────────────────────────────
def classify(label: str) -> str:
    l = label.strip().lower()
    if l in EMERGENCY_CLASSES:
        return "EMERGENCY"
    if l in PEDESTRIAN_CLASSES:
        return "PEDESTRIAN"
    if l in VEHICLE_CLASSES:
        return "VEHICLE"
    return "OTHER"


def read_scene(result, frame_w: int, frame_h: int) -> Dict[str, int]:
    counts = {f"{ln.lower()}_vehicle": 0   for ln in LANES}
    counts.update({f"{ln.lower()}_emergency": 0 for ln in LANES})
    counts["pedestrian"] = 0

    cx_frame = frame_w / 2.0
    cy_frame = frame_h / 2.0
    names: dict = result.names if isinstance(result.names, dict) else {}

    for box in result.boxes:
        cls_id = int(box.cls[0].item())
        label  = names.get(cls_id, str(cls_id))
        cat    = classify(label)

        x1, y1, x2, y2 = box.xyxy[0].tolist()
        bx = (x1 + x2) / 2.0
        by = (y1 + y2) / 2.0
        dx = bx - cx_frame
        dy = by - cy_frame

        if abs(dx) >= abs(dy):
            lane = "east" if dx > 0 else "west"
        else:
            lane = "south" if dy > 0 else "north"

        if cat == "VEHICLE":
            counts[f"{lane}_vehicle"] += 1
        elif cat == "EMERGENCY":
            counts[f"{lane}_emergency"] += 1
        elif cat == "PEDESTRIAN":
            counts["pedestrian"] += 1

    return counts


# ── Signal-logic helpers ──────────────────────────────────────────────────────
def phase_score(vehicles: int, wait: float) -> float:
    return vehicles * 10.0 + wait


def best_vehicle_lane(counts: Dict[str, int], waiting: Dict[str, float],
                      max_wait: float) -> str:
    # Force-green any lane that has waited too long
    overdue = [ln for ln in LANES if waiting[ln] >= max_wait]
    if overdue:
        return max(overdue, key=lambda ln: waiting[ln])

    scored = sorted(
        LANES,
        key=lambda ln: (
            phase_score(counts[f"{ln.lower()}_vehicle"], waiting[ln]),
            waiting[ln],
        ),
        reverse=True,
    )
    return scored[0]


def update_waiting(waiting: Dict[str, float], active_lane: str, dt: float) -> None:
    for ln in LANES:
        if ln == active_lane:
            waiting[ln] = 0.0
        else:
            waiting[ln] += dt


def blocked_lanes(current_green: str) -> List[str]:
    """Lanes that are NOT getting green (for _BLOCKED_ command)."""
    return [ln for ln in LANES if ln != current_green]


def build_command(phase: str, counts: Dict[str, int]) -> str:
    """Convert current phase to the exact Arduino command string."""
    if phase == "IDLE":
        return "IDLE"
    if phase == "PEDESTRIAN":
        return "PED"
    if phase.startswith("EMERGENCY_"):
        return phase          # already formatted

    # Normal vehicle lane
    others = blocked_lanes(phase)
    # Only add _BLOCKED_ suffix when other lanes actually have vehicles
    has_blocked = any(counts[f"{ln.lower()}_vehicle"] > 0 for ln in others)
    if has_blocked:
        suffix = "_".join(others)
        return f"{phase}_BLOCKED_{suffix}"
    return phase


# ── Overlay UI ────────────────────────────────────────────────────────────────
PHASE_COLORS = {
    "NORTH": (0, 200, 80), "SOUTH": (0, 200, 80),
    "EAST":  (0, 200, 80), "WEST":  (0, 200, 80),
    "PEDESTRIAN": (0, 200, 255), "IDLE": (80, 80, 80),
}


def draw_ui(frame, phase: str, elapsed: float,
            waiting: Dict[str, float], counts: Dict[str, int]) -> None:
    h, w = frame.shape[:2]
    # Cross-hair grid
    cv2.line(frame, (w // 2, 0), (w // 2, h), (80, 80, 80), 1)
    cv2.line(frame, (0, h // 2), (w, h // 2), (80, 80, 80), 1)

    # ── Status bar ────────────────────────────────────────────
    bar_h = 34
    cv2.rectangle(frame, (0, 0), (w, bar_h), (20, 20, 20), -1)
    status = (
        f"PHASE: {phase}  [{elapsed:.1f}s]   "
        f"PED:{counts['pedestrian']}   "
        f"N:{counts['north_vehicle']}(w:{waiting['NORTH']:.0f}s) "
        f"S:{counts['south_vehicle']}(w:{waiting['SOUTH']:.0f}s) "
        f"E:{counts['east_vehicle']}(w:{waiting['EAST']:.0f}s) "
        f"W:{counts['west_vehicle']}(w:{waiting['WEST']:.0f}s)"
    )
    cv2.putText(frame, status, (8, 23),
                cv2.FONT_HERSHEY_SIMPLEX, 0.48, (210, 255, 210), 1, cv2.LINE_AA)

    # ── Phase indicator tiles at bottom ───────────────────────
    labels = [("NORTH", "NORTH"), ("SOUTH", "SOUTH"),
              ("EAST",  "EAST"),  ("WEST",  "WEST"),  ("PED", "PEDESTRIAN")]
    tile_w = w // len(labels)
    y1, y2 = h - 44, h - 4
    for i, (text, key) in enumerate(labels):
        x1 = i * tile_w
        x2 = w - 1 if i == len(labels) - 1 else (i + 1) * tile_w - 2
        active = phase == key or phase.startswith(f"EMERGENCY_{key}")
        color  = PHASE_COLORS.get(key, (80, 80, 80)) if active else (45, 45, 45)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, -1)
        cv2.putText(frame, text, (x1 + 10, y1 + 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0) if active else (140, 140, 140),
                    2, cv2.LINE_AA)

    # ── Emergency warning banner ───────────────────────────────
    if phase.startswith("EMERGENCY_"):
        cv2.rectangle(frame, (0, bar_h + 2), (w, bar_h + 36), (0, 0, 200), -1)
        cv2.putText(frame, f"⚠  EMERGENCY — {phase[10:]} CLEARED",
                    (12, bar_h + 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)


# ── Arg parser ────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Smart Traffic Controller (ESP32 edition)")
    p.add_argument("--camera",    type=int,   default=1,
                   help="Camera index (Iriun is usually 1)")
    p.add_argument("--conf",      type=float, default=0.35,
                   help="YOLO confidence threshold")
    p.add_argument("--imgsz",     type=int,   default=640,
                   help="Inference image size")
    p.add_argument("--model",     type=str,   default="",
                   help="Custom model path (auto-detect if empty)")
    p.add_argument("--port",      type=str,   default="",
                   help="Serial port for ESP32 (auto-detect if empty)")
    p.add_argument("--baud",      type=int,   default=115200)
    p.add_argument("--min-green", type=float, default=5.0,
                   help="Minimum seconds any active phase holds")
    p.add_argument("--max-wait",  type=float, default=30.0,
                   help="Force-green a lane after this many seconds wait")
    p.add_argument("--ped-streak",type=int,   default=3,
                   help="Consecutive frames with pedestrian before PED phase")
    p.add_argument("--no-serial", action="store_true",
                   help="Dry-run: print commands but do not open serial port")
    return p.parse_args()


# ── Main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parent

    # ── Model ─────────────────────────────────────────────────
    model_path = Path(args.model) if args.model else resolve_model_path(project_root)
    print(f"[INFO] Model: {model_path}")
    try:
        model = YOLO(str(model_path))
    except Exception as exc:
        print(f"[ERROR] Cannot load model: {exc}")
        sys.exit(1)

    # ── Serial ────────────────────────────────────────────────
    ser: Optional[serial.Serial] = None
    if not args.no_serial:
        port = args.port or find_esp32_port()
        if port:
            print(f"[INFO] Opening serial on {port} @ {args.baud}")
            try:
                ser = open_serial(port, args.baud)
            except Exception as exc:
                print(f"[WARN] Serial open failed ({exc}). Running without ESP32.")
        else:
            print("[WARN] No ESP32 port found. Running in display-only mode.")
    else:
        print("[INFO] --no-serial flag set. Commands printed only.")

    # ── Camera ────────────────────────────────────────────────
    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"[ERROR] Cannot open camera {args.camera}. Try --camera 0/1/2.")
        sys.exit(1)
    print("[INFO] Detection started. Press 'q' to quit.")

    # ── State ─────────────────────────────────────────────────
    phase         = "IDLE"
    phase_start   = time.time()
    last_t        = time.time()
    waiting       = {ln: 0.0 for ln in LANES}
    ped_streak    = 0
    last_cmd      = ""

    # Send initial IDLE
    last_cmd = send_command(ser, "IDLE", last_cmd)

    while True:
        ok, frame = cap.read()
        if not ok:
            print("[WARN] Frame read failed.")
            break

        h, w = frame.shape[:2]
        results   = model.predict(frame, conf=args.conf, imgsz=args.imgsz, verbose=False)
        annotated = results[0].plot()
        counts    = read_scene(results[0], w, h)

        now     = time.time()
        dt      = now - last_t
        last_t  = now
        elapsed = now - phase_start

        # Pedestrian streak
        ped_streak = (ped_streak + 1) if counts["pedestrian"] > 0 else 0
        ped_waiting = ped_streak >= args.ped_streak

        # Emergency detection
        emg_counts = {ln: counts[f"{ln.lower()}_emergency"] for ln in LANES}
        max_emg    = max(emg_counts.values())
        emg_lane: Optional[str] = None
        if max_emg > 0:
            candidates = [ln for ln in LANES if emg_counts[ln] == max_emg]
            emg_lane   = max(candidates, key=lambda ln: waiting[ln])

        update_waiting(waiting, phase if phase in LANES else "", dt)
        can_switch = elapsed >= args.min_green

        # ── Phase transition logic ─────────────────────────────
        next_phase = phase

        if emg_lane and phase != f"EMERGENCY_{emg_lane}":
            # Ambulance detected — override immediately (no min_green wait)
            next_phase = f"EMERGENCY_{emg_lane}"

        elif can_switch:
            if phase.startswith("EMERGENCY_"):
                # Clear emergency phase once ambulance gone
                if max_emg == 0:
                    next_phase = (choose_next := best_vehicle_lane(counts, waiting, args.max_wait))

            elif phase == "PEDESTRIAN":
                if counts["pedestrian"] == 0:
                    next_phase = best_vehicle_lane(counts, waiting, args.max_wait)

            elif phase == "IDLE":
                total_v = sum(counts[f"{ln.lower()}_vehicle"] for ln in LANES)
                if total_v > 0 or ped_waiting:
                    next_phase = ("PEDESTRIAN" if ped_waiting
                                  else best_vehicle_lane(counts, waiting, args.max_wait))

            else:  # normal vehicle phase
                if ped_waiting and not emg_lane:
                    next_phase = "PEDESTRIAN"
                elif not ped_waiting:
                    next_phase = best_vehicle_lane(counts, waiting, args.max_wait)

        # Check if all clear → go IDLE
        if can_switch and not emg_lane and not ped_waiting:
            total_v = sum(counts[f"{ln.lower()}_vehicle"] for ln in LANES)
            if total_v == 0 and counts["pedestrian"] == 0:
                next_phase = "IDLE"

        if next_phase != phase:
            phase       = next_phase
            phase_start = now

        # ── Build + send command ───────────────────────────────
        cmd      = build_command(phase, counts)
        last_cmd = send_command(ser, cmd, last_cmd)

        # ── UI ─────────────────────────────────────────────────
        draw_ui(annotated, phase, now - phase_start, waiting, counts)
        cv2.imshow("Smart Traffic Controller", annotated)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    # Cleanup
    send_command(ser, "IDLE", "")
    if ser:
        ser.close()
    cap.release()
    cv2.destroyAllWindows()
    print("[INFO] Shutdown complete.")


if __name__ == "__main__":
    main()