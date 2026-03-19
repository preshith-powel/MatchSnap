import cv2
import numpy as np
import time
import sys
import os

from src.modules.video_loader import VideoLoader
from src.modules.audio_module import AudioAnalyzer
from src.modules.ocr_module import ScoreboardOCR
from highlight_exporter import generate_highlights
from combine_highlights import combine_highlights


# ------------------------------------------------
# Time formatter  (ONE definition only)
# ------------------------------------------------

def format_time(t):
    t = int(t)
    h = t // 3600
    m = (t % 3600) // 60
    s = t % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


# ------------------------------------------------
# Paths  (from command line or defaults)
# ------------------------------------------------

if len(sys.argv) > 2:
    VIDEO_PATH = sys.argv[1]
    AUDIO_PATH = sys.argv[2]
elif len(sys.argv) > 1:
    VIDEO_PATH = sys.argv[1]
    AUDIO_PATH = os.path.splitext(VIDEO_PATH)[0] + ".wav"
else:
    VIDEO_PATH = "data/raw_videos/sample1.mp4"
    AUDIO_PATH = "data/raw_videos/audio.wav"


# ------------------------------------------------
# Initialise modules
# ------------------------------------------------

loader = VideoLoader(VIDEO_PATH)
audio  = AudioAnalyzer(AUDIO_PATH)
ocr    = ScoreboardOCR()

fps, total_frames, duration = loader.info()

print(f"Scanning video: {VIDEO_PATH}\n")

scan_start_time = time.time()

prev_frame = None
frames_data = []

goal_events    = []
prev_score     = None
last_goal_time = -100

GOAL_COOLDOWN = 90
confirmed_scores = set()   # every confirmed score string — replay guard


# ------------------------------------------------
# Wide Gameplay Detection
# ------------------------------------------------

def is_wide_gameplay_frame(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    lower = np.array([35, 40, 40])
    upper = np.array([85, 255, 255])
    mask = cv2.inRange(hsv, lower, upper)
    green_ratio = np.sum(mask > 0) / mask.size
    return green_ratio > 0.30


# ------------------------------------------------
# Goalpost Detection (shot heuristic)
# ------------------------------------------------

def detect_goalpost(frame):
    gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 80, 150)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180,
        threshold=120, minLineLength=80, maxLineGap=10
    )
    if lines is None:
        return False
    vertical = sum(1 for line in lines if abs(line[0][0] - line[0][2]) < 5)
    return vertical >= 2


# ------------------------------------------------
# Find gameplay start before event
# ------------------------------------------------

def find_wide_start(event_time):
    search_start = max(0, event_time - 10)
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(search_start * fps))
    for i in range(int(10 * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break
        if is_wide_gameplay_frame(frame):
            return search_start + i / fps
    return max(0, event_time - 6)


# ------------------------------------------------
# Detect next broadcast cut
# ------------------------------------------------

def detect_next_cut(start_time):
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))
    prev = None
    for i in range(int(15 * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break
        if prev is None:
            prev = frame
            continue
        diff = loader.compute_frame_difference(prev, frame)
        if diff > 35:
            return start_time + i / fps
        prev = frame
    return start_time + 6


# ------------------------------------------------
# Merge OCR and ensemble events (dedup)
# ------------------------------------------------

def merge_events(ocr_events, ensemble_events, min_gap=20):
    """
    OCR events always win.
    Drop any ensemble event within min_gap seconds of an OCR goal.
    Returns list sorted by timestamp.
    """
    merged = list(ocr_events)
    for ev in ensemble_events:
        too_close = any(
            abs(ev["center"] - ocr["center"]) < min_gap
            for ocr in ocr_events
        )
        if not too_close:
            merged.append(ev)
    return sorted(merged, key=lambda x: x["center"])


# ------------------------------------------------
# Frame Scan
# ------------------------------------------------

for frame_id, frame in loader.frame_generator(step=10):

    time_sec = frame_id / fps
    progress = min(100, (frame_id / total_frames) * 100)

    elapsed = time.time() - scan_start_time
    if progress > 0:
        estimated_total = elapsed / (progress / 100)
        remaining = estimated_total - elapsed
    else:
        remaining = 0

    # Streamlit reads these lines — kept on single \r so terminal stays clean
    print(f"PROGRESS: {int(progress)}", end="\r", flush=True)
    print(f"ETA: {format_time(remaining)}", end="\r", flush=True)
    print(f"STATUS: Analyzing frames ({frame_id}/{total_frames})", end="\r", flush=True)

    # Single updating terminal line — \r rewrites the same line every frame
    print(
        f"\r  {progress:5.1f}%  |  "
        f"Frame {frame_id}/{total_frames}  |  "
        f"{format_time(time_sec)} / {format_time(duration)}  |  "
        f"Elapsed {format_time(elapsed)}  |  "
        f"ETA {format_time(remaining)}   ",
        end="", flush=True
    )

    if prev_frame is not None:
        visual_score = loader.compute_frame_difference(prev_frame, frame)
        audio_score  = audio.get_audio_score(
            max(0, time_sec - 1),
            min(duration, time_sec + 1)
        )
        frames_data.append({
            "frame_id": frame_id,
            "time":     time_sec,
            "visual":   visual_score,
            "audio":    audio_score,
            "frame":    frame
        })

    prev_frame = frame

    # ------------------------------------
    # OCR Goal Detection
    # ------------------------------------

    score, conf = ocr.extract_score(frame)

    if score is None or conf < 0.85:
        continue

    if prev_score is None:
        prev_score = score
        continue

    if score != prev_score:
        prev_a, prev_b = map(int, prev_score.split("-"))
        curr_a, curr_b = map(int, score.split("-"))

        if (curr_a + curr_b) - (prev_a + prev_b) == 1:

            # Replay guard: if this exact score was confirmed before, skip.
            # Replays re-show the scoreboard transition (e.g. 0-0->1-0 again).
            # confirmed_scores ensures each score string fires exactly once.
            if score in confirmed_scores:
                prev_score = score
                continue

            if time_sec - last_goal_time < GOAL_COOLDOWN:
                continue

            confirmed_scores.add(score)
            last_goal_time = time_sec

            start_time = find_wide_start(time_sec - 6)
            end_cut1   = detect_next_cut(time_sec)
            end_cut2   = detect_next_cut(end_cut1)

            goal_events.append({
                "center":       time_sec,
                "start":        start_time,
                "end":          end_cut2,
                "goal":         True,
                "priority":     100,
                "event":        "goal",
                "source":       "ocr",
                "confidence":   1.0
            })

            print(f"\n[OCR] GOAL detected at {format_time(time_sec)} "
                  f"| {prev_score} -> {score}\n")

        prev_score = score


print("\n\nFrame scan completed.")


# ------------------------------------------------
# Thresholds
# ------------------------------------------------

visual_scores = [f["visual"] for f in frames_data]
audio_scores  = [f["audio"]  for f in frames_data]

visual_mean = np.mean(visual_scores)
visual_std  = np.std(visual_scores)
audio_mean  = np.mean(audio_scores)
audio_std   = np.std(audio_scores)


# ------------------------------------------------
# Event Detection  (weighted ensemble)
# ------------------------------------------------

events          = []
min_gap_seconds = 15
last_event_time = -min_gap_seconds

for f in frames_data:

    # Normalise both scores to sigma units
    visual_norm = (f["visual"] - visual_mean) / (visual_std + 1e-6)
    audio_norm  = (f["audio"]  - audio_mean)  / (audio_std  + 1e-6)

    # Weighted ensemble: visual 55%, audio 45%
    ensemble_score = 0.55 * visual_norm + 0.45 * audio_norm

    if ensemble_score > 1.5:   # lowered to catch more shots

        time_sec = f["time"]

        if time_sec - last_event_time < min_gap_seconds:
            continue

        frame    = f["frame"]
        goalpost = detect_goalpost(frame)

        start_time = find_wide_start(time_sec - 5)
        end_time   = detect_next_cut(time_sec)

        events.append({
            "center":     time_sec,
            "start":      start_time,
            "end":        end_time,
            "priority":   70 if goalpost else 40,
            "goal":       False,
            "event":      "shot" if goalpost else "unknown",
            "source":     "ensemble",
            "confidence": round(min(ensemble_score / 5.0, 1.0), 3)
        })

        last_event_time = time_sec


# ------------------------------------------------
# Merge + rank  (OCR overrides ensemble)
# ------------------------------------------------

events = merge_events(goal_events, events)

# Sort by priority for display only
events_ranked = sorted(events, key=lambda x: x["priority"], reverse=True)

print("\nAll detected events (priority order):\n")
for e in events_ranked:
    tag = "[OCR]" if e.get("source") == "ocr" else "[ENS]"
    print(
        f"  {tag}  {format_time(e['center'])}  "
        f"conf={e.get('confidence', 0):.2f}  "
        f"event={e.get('event','?')}  "
        f"{'GOAL' if e.get('goal') else 'EVENT'}"
    )

# Export: ALL goals + top shots by confidence, capped at 20, in timeline order
goals  = [e for e in events if e.get("goal")]
shots  = [e for e in events if not e.get("goal")]
shots_sorted = sorted(shots, key=lambda x: x["confidence"], reverse=True)

# Take all goals + top 12 shots (adjust as needed)
combined = sorted(goals + shots_sorted[:12], key=lambda x: x["center"])

# Final dedup: if two events are within 30s of each other, keep the higher priority one.
# This removes near-duplicate clips (e.g. OCR goal + ensemble event at same moment).
export_events = []
last_exported_time = -999
for e in combined:
    gap = e["center"] - last_exported_time
    if gap >= 30:
        export_events.append(e)
        last_exported_time = e["center"]
    else:
        # Replace last event if this one has higher priority (e.g. OCR > ensemble)
        if e.get("priority", 0) > export_events[-1].get("priority", 0):
            export_events[-1] = e

print(f"\nExporting {len(export_events)} clips in timeline order:")
for e in export_events:
    tag = "[OCR]" if e.get("source") == "ocr" else "[ENS]"
    print(f"  {tag}  {format_time(e['center'])}  {e.get('event','?')}")


# ------------------------------------------------
# Export Highlights
# ------------------------------------------------

generate_highlights(VIDEO_PATH, export_events)

video_name = os.path.splitext(os.path.basename(VIDEO_PATH))[0]
combine_highlights(video_name)