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
# Time formatter
# ------------------------------------------------

def format_time(t):
    t = int(t)
    h = t // 3600
    m = (t % 3600) // 60
    s = t % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


# ------------------------------------------------
# Paths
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

prev_frame     = None
frames_data    = []

goal_events      = []
prev_score       = None
last_goal_time   = -100
confirmed_scores = set()   # replay guard — each score fires exactly once
GOAL_COOLDOWN    = 90

# 3-of-5 frame confirmation state
# When score changes, check next 5 OCR frames sequentially (no seeking).
# If 3+ show the new score → confirmed goal.
pending_goal = None   # {new_score, prev_score, change_time, checks, confirms}

# OCR vanish tracking — for ending clip detection
last_ocr_success_time = 0.0
ocr_vanish_time       = None


# ------------------------------------------------
# Green ratio helper
# ------------------------------------------------

def green_ratio(frame):
    """Fraction of pixels that are grass-green."""
    hsv  = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([35, 40, 40]), np.array([85, 255, 255]))
    return float(np.sum(mask > 0) / mask.size)


def is_wide_gameplay_frame(frame):
    return green_ratio(frame) > 0.30


# ------------------------------------------------
# Goalpost Detection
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
    return sum(1 for l in lines if abs(l[0][0] - l[0][2]) < 5) >= 2


# ------------------------------------------------
# Find wide gameplay start
# ------------------------------------------------

def find_wide_start(event_time):
    # Search backwards up to 10s
    search_start = max(0, event_time - 10)
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(search_start * fps))
    for i in range(int(10 * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break
        if is_wide_gameplay_frame(frame):
            return search_start + i / fps

    # Fallback: search forward from event_time
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(event_time * fps))
    for i in range(int(5 * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break
        if is_wide_gameplay_frame(frame):
            return event_time + i / fps

    return max(0, event_time - 6)


# ------------------------------------------------
# Detect next broadcast cut (used for goal clips + intro)
# ------------------------------------------------

def detect_next_cut(start_time, max_seconds=15):
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))
    prev = None
    for i in range(int(max_seconds * fps)):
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
# Find clean clip end for NON-GOAL highlights
# Stops at: broadcast cut OR audience frame OR 15s max
# Minimum: 5 seconds
# ------------------------------------------------

def find_clean_clip_end(start_time):
    """
    Scans forward from start_time frame by frame.
    Stops when:
      1. Broadcast cut detected (frame diff > 35) — camera changed angle
      2. Audience/crowd frame (green_ratio < 0.08) — no pitch visible at all
      3. 15 seconds reached (hard cap)
    Returns end time, minimum 5 seconds after start_time.
    """
    MIN_CLIP = 5.0
    MAX_CLIP = 15.0

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))
    prev       = None
    elapsed    = 0.0
    cut_time   = None   # first cut found (may be deferred past MIN_CLIP)

    for i in range(int(MAX_CLIP * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break

        elapsed = i / fps

        # Check for audience frame — no green at all (crowd/player closeup)
        gr = green_ratio(frame)
        if gr < 0.08:
            # Only stop if we already have minimum length
            if elapsed >= MIN_CLIP:
                return start_time + elapsed
            # Otherwise keep scanning — might recover if brief cutaway

        if prev is not None:
            diff = loader.compute_frame_difference(prev, frame)
            if diff > 35:
                # Broadcast cut detected
                if elapsed >= MIN_CLIP:
                    return start_time + elapsed
                else:
                    # Store it — use it once we pass MIN_CLIP
                    cut_time = start_time + elapsed

        prev = frame

    # If a cut was found past MIN_CLIP, use it; else use elapsed
    if cut_time and cut_time >= start_time + MIN_CLIP:
        return cut_time

    # Fallback: use however far we got, minimum 5s
    return start_time + max(MIN_CLIP, elapsed)


# ------------------------------------------------
# Merge OCR and ensemble events
# ------------------------------------------------

def merge_events(ocr_events, ensemble_events, min_gap=20):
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

    elapsed   = time.time() - scan_start_time
    remaining = (elapsed / (progress / 100) - elapsed) if progress > 0 else 0

    print(f"PROGRESS: {int(progress)}", end="\r", flush=True)
    print(f"ETA: {format_time(remaining)}", end="\r", flush=True)
    print(f"STATUS: Analyzing frames ({frame_id}/{total_frames})", end="\r", flush=True)
    print(
        f"\r  {progress:5.1f}%  |  Frame {frame_id}/{total_frames}  |  "
        f"{format_time(time_sec)} / {format_time(duration)}  |  "
        f"Elapsed {format_time(elapsed)}  |  ETA {format_time(remaining)}   ",
        end="", flush=True
    )

    if prev_frame is not None:
        visual_score = loader.compute_frame_difference(prev_frame, frame)
        audio_score  = audio.get_audio_score(
            max(0, time_sec - 1),
            min(duration, time_sec + 1)
        )
        gr = green_ratio(frame)

        frames_data.append({
            "frame_id":    frame_id,
            "time":        time_sec,
            "visual":      visual_score,
            "audio":       audio_score,
            "frame":       frame,
            "green_ratio": gr
        })

    prev_frame = frame

    # ------------------------------------
    # OCR Goal Detection + vanish tracking
    # ------------------------------------

    score, conf = ocr.extract_score(frame)

    if score is not None and conf >= 0.85:
        last_ocr_success_time = time_sec

    if score is None or conf < 0.85:
        # Ending clip: board gone 25+ seconds in last 180s of video
        if (ocr_vanish_time is None
                and time_sec > duration - 180
                and last_ocr_success_time > 0
                and time_sec - last_ocr_success_time >= 25):
            ocr_vanish_time = last_ocr_success_time
            print(f"\n[END] Scoreboard vanished at {format_time(ocr_vanish_time)}\n")
        continue

    if prev_score is None:
        prev_score = score
        continue

    # ── Step 1: If a goal is pending, check this OCR frame ──
    if pending_goal is not None:
        pg = pending_goal
        pg["checks"] += 1

        if score == pg["new_score"]:
            pg["confirms"] += 1

        # After 5 OCR frames, make the decision
        if pg["checks"] >= 5:
            if pg["confirms"] >= 2:
                # 3 of 5 frames confirmed the new score → GOAL
                change_time = pg["change_time"]

                if pg["new_score"] not in confirmed_scores and \
                   change_time - last_goal_time >= GOAL_COOLDOWN:

                    confirmed_scores.add(pg["new_score"])
                    last_goal_time = change_time

                    goal_start = max(0, change_time - 20)
                    goal_end   = min(duration, change_time + 5)

                    goal_events.append({
                        "center":     change_time,
                        "start":      goal_start,
                        "end":        goal_end,
                        "goal":       True,
                        "priority":   100,
                        "event":      "goal",
                        "source":     "ocr",
                        "confidence": 1.0,
                        "clip_type":  "normal"
                    })

                    print(f"\n[OCR] GOAL CONFIRMED at {format_time(change_time)} "
                          f"| {pg['prev_score']} -> {pg['new_score']} "
                          f"({pg['confirms']}/5 frames confirmed)\n")
            else:
                print(f"\n[OCR] False positive discarded: {pg['new_score']} "
                      f"only {pg['confirms']}/5 frames confirmed\n")

            pending_goal = None  # clear after decision

    # ── Step 2: Detect a new score change ──
    if score != prev_score:
        prev_a, prev_b = map(int, prev_score.split("-"))
        curr_a, curr_b = map(int, score.split("-"))

        if (curr_a + curr_b) - (prev_a + prev_b) == 1:
            if score not in confirmed_scores and \
               time_sec - last_goal_time >= GOAL_COOLDOWN:
                pending_goal = {
                    "new_score":   score,
                    "prev_score":  prev_score,
                    "change_time": time_sec,
                    "checks":      0,
                    "confirms":    0
                }
                print(f"\n[OCR] Score change detected: {prev_score} -> {score} "
                      f"at {format_time(time_sec)} — checking next 5 frames...\n")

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
# Build time-indexed lookup for post-spike scanning
# ------------------------------------------------

# Map time_sec → index in frames_data for fast forward scanning
time_to_idx = {f["time"]: i for i, f in enumerate(frames_data)}
frame_times  = [f["time"] for f in frames_data]


def avg_green_after(spike_time, scan_seconds=8):
    """
    Returns average green_ratio of frames from spike_time+1 to spike_time+scan_seconds.
    Used to detect replay starts: if avg < 0.28, frames after spike are closeups.
    """
    import bisect
    lo = bisect.bisect_left(frame_times, spike_time + 1.0)
    hi = bisect.bisect_right(frame_times, spike_time + scan_seconds)
    slice_ = frames_data[lo:hi]
    if not slice_:
        return 1.0   # unknown — don't reject
    return float(np.mean([f["green_ratio"] for f in slice_]))


# ------------------------------------------------
# Event Detection — with replay filtering
# ------------------------------------------------

events          = []
min_gap_seconds = 15
last_event_time = -min_gap_seconds

for f in frames_data:

    # FILTER 1: spike frame itself must show meaningful pitch (not full closeup)
    if f.get("green_ratio", 1.0) < 0.18:
        continue

    visual_norm    = (f["visual"] - visual_mean) / (visual_std + 1e-6)
    audio_norm     = (f["audio"]  - audio_mean)  / (audio_std  + 1e-6)
    ensemble_score = 0.55 * visual_norm + 0.45 * audio_norm

    if ensemble_score > 1.5:

        time_sec = f["time"]

        if time_sec - last_event_time < min_gap_seconds:
            continue

        # FILTER 2: scan frames AFTER the spike.
        # A replay/closeup start has low green in the next 8 seconds.
        # A real attack has pitch visible throughout.
        post_green = avg_green_after(time_sec, scan_seconds=8)
        if post_green < 0.28:
            # Frames after this spike are mostly closeups → replay cut → skip
            continue

        frame    = f["frame"]
        goalpost = detect_goalpost(frame)

        # Start from wide field frame
        start_time = find_wide_start(time_sec - 5)
        # End: scan forward, stop at cut OR audience frame, 5-15s window
        end_time   = find_clean_clip_end(start_time)

        events.append({
            "center":     time_sec,
            "start":      start_time,
            "end":        end_time,
            "priority":   70 if goalpost else 40,
            "goal":       False,
            "event":      "shot" if goalpost else "unknown",
            "source":     "ensemble",
            "confidence": round(min(ensemble_score / 5.0, 1.0), 3),
            "clip_type":  "normal"
        })

        last_event_time = time_sec


# ------------------------------------------------
# Merge + rank
# ------------------------------------------------

events        = merge_events(goal_events, events)
events_ranked = sorted(events, key=lambda x: x["priority"], reverse=True)

print("\nAll detected events:\n")
for e in events_ranked:
    tag = "[OCR]" if e.get("source") == "ocr" else "[ENS]"
    print(f"  {tag}  {format_time(e['center'])}  conf={e.get('confidence',0):.2f}  {e.get('event','?')}")


# ------------------------------------------------
# Build export list with intro + ending
# ------------------------------------------------

goals        = [e for e in events if e.get("goal")]
shots        = [e for e in events if not e.get("goal")]
shots_sorted = sorted(shots, key=lambda x: x["confidence"], reverse=True)
combined     = sorted(goals + shots_sorted[:12], key=lambda x: x["center"])

# Final dedup: within 30s keep higher priority
export_events      = []
last_exported_time = -999
for e in combined:
    if e["center"] - last_exported_time >= 30:
        export_events.append(e)
        last_exported_time = e["center"]
    else:
        if e.get("priority", 0) > export_events[-1].get("priority", 0):
            export_events[-1] = e

# Intro clip: second 4 → first broadcast cut, capped at second 14
intro_cut   = detect_next_cut(4, max_seconds=10)
intro_end   = min(intro_cut, 14)
intro_event = {
    "center": 4, "start": 4, "end": intro_end,
    "goal": False, "priority": 0, "event": "intro",
    "source": "intro", "confidence": 1.0, "clip_type": "intro"
}

# Ending clip: OCR board vanishes in last 180s for 25+ seconds
ending_event = None
if ocr_vanish_time is not None:
    ending_start = max(0, ocr_vanish_time - 5)
    ending_end   = min(ending_start + 10, duration)
    ending_event = {
        "center": ocr_vanish_time, "start": ending_start, "end": ending_end,
        "goal": False, "priority": 0, "event": "ending",
        "source": "ocr_vanish", "confidence": 1.0, "clip_type": "ending"
    }
    print(f"\n[END] Ending clip: {format_time(ending_start)} -> {format_time(ending_end)}")
else:
    print("\n[END] No ending clip — scoreboard did not vanish cleanly in last 180s")

# Final export order: intro → events → ending
final_export = [intro_event] + export_events
if ending_event:
    final_export.append(ending_event)

print(f"\nExporting {len(final_export)} clips:")
for e in final_export:
    print(f"  [{e.get('clip_type','?').upper():7s}] {format_time(e['center'])}  {e.get('event','?')}")


# ------------------------------------------------
# Save events to JSON (for Phase 3 auto_generate.py)
# ------------------------------------------------

import json

video_name  = os.path.splitext(os.path.basename(VIDEO_PATH))[0]
events_dir  = "data/events"
os.makedirs(events_dir, exist_ok=True)
events_json = os.path.join(events_dir, f"{video_name}_events.json")

# Save export_events only (goals + top shots) — not intro/ending
json_payload = []
for e in export_events:
    json_payload.append({
        "center":     e["center"],
        "start":      e["start"],
        "end":        e["end"],
        "event":      e.get("event", "unknown"),
        "source":     e.get("source", "ensemble"),
        "confidence": e.get("confidence", 0.0),
        "goal":       e.get("goal", False),
    })

with open(events_json, "w") as f:
    json.dump(json_payload, f, indent=2)

print(f"\n[JSON] Events saved: {events_json}  ({len(json_payload)} events)")


# ------------------------------------------------
# Export
# ------------------------------------------------

generate_highlights(VIDEO_PATH, final_export)
combine_highlights(video_name)