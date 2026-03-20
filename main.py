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
confirmed_scores = set()   # replay guard — each score string fires exactly once
# NOTE: No GOAL_COOLDOWN needed — confirmed_scores already prevents replay re-detection.
# GOAL_COOLDOWN was blocking legitimate second goals within 90s. Removed.

# OCR vanish tracking — for ending clip detection
last_ocr_success_time = 0.0
ocr_vanish_time       = None
ocr_missing_since     = None   # timestamp when OCR board last disappeared


# ------------------------------------------------
# Green ratio helper
# ------------------------------------------------

def green_ratio(frame):
    """Fraction of pixels that are grass-green — full frame."""
    hsv  = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([35, 40, 40]), np.array([85, 255, 255]))
    return float(np.sum(mask > 0) / mask.size)


def center_green_ratio(frame):
    """
    Fraction of grass-green pixels in the CENTER 50% of the frame.
    This is the key closeup detector:
      Wide play shot  → center is mostly pitch → center_green > 0.30
      Face closeup    → center is face/jersey  → center_green ≈ 0.00
      Ground closeup  → center is body/legs    → center_green < 0.10
      Touchline shot  → center is players      → center_green < 0.12
      Crowd shot      → center is crowd        → center_green ≈ 0.00
    """
    h, w = frame.shape[:2]
    # Crop to center 50% height and 50% width
    y1, y2 = h // 4, 3 * h // 4
    x1, x2 = w // 4, 3 * w // 4
    center  = frame[y1:y2, x1:x2]
    hsv     = cv2.cvtColor(center, cv2.COLOR_BGR2HSV)
    mask    = cv2.inRange(hsv, np.array([35, 40, 40]), np.array([85, 255, 255]))
    return float(np.sum(mask > 0) / mask.size)


def is_closeup_frame(frame):
    """
    Returns True if the frame is a player/crowd closeup that must not
    appear in normal highlight clips.
    A frame is a closeup if center green < 0.15 (no pitch at center).
    This catches: face closeups, body closeups, ground-level shots,
    touchline player shots, crowd shots — all 7 problem frame types.
    Wide play frames have center_green > 0.30 and will NOT be rejected.
    """
    return center_green_ratio(frame) < 0.15


def is_wide_gameplay_frame(frame):
    """Full-frame green check — used for find_wide_start clip start detection."""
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

        # Stop if this is any closeup frame (face, body, ground, crowd, touchline)
        # Uses center green ratio — much more reliable than full-frame for
        # ground-level shots and touchline closeups
        if is_closeup_frame(frame):
            if elapsed >= MIN_CLIP:
                return start_time + elapsed
            # If under minimum, note it but keep scanning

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
        gr    = green_ratio(frame)
        cgr   = center_green_ratio(frame)

        frames_data.append({
            "frame_id":     frame_id,
            "time":         time_sec,
            "visual":       visual_score,
            "audio":        audio_score,
            "frame":        frame,
            "green_ratio":  gr,
            "center_green": cgr
        })

    prev_frame = frame

    # ------------------------------------
    # OCR Goal Detection + vanish tracking
    # ------------------------------------

    score, conf = ocr.extract_score(frame)

    if score is not None and conf >= 0.85:
        last_ocr_success_time = time_sec
        ocr_missing_since = None          # board is back — reset disappear tracker

    if score is None or conf < 0.85:
        # Board vanished or unreadable
        # Track how long it has been missing
        if ocr_missing_since is None:
            ocr_missing_since = time_sec
        elif time_sec - ocr_missing_since >= 2.0:
            # Missing for 2+ seconds — reset baseline so when it returns
            # we do NOT compare against stale prev_score.
            # Example: 0-1 -> [disappears 3s] -> 0-1  must NOT trigger goal.
            # Example: 0-1 -> [GOOOOL 7s]    -> 1-1  MUST trigger goal.
            # By clearing prev_score here, both cases work:
            #   - When board returns showing SAME score → prev_score = score, no goal
            #   - When board returns showing NEW score  → delta==1 → goal registered
            prev_score = None
        continue

    if prev_score is None:
        prev_score = score
        continue

    if score != prev_score:
        prev_a, prev_b = map(int, prev_score.split("-"))
        curr_a, curr_b = map(int, score.split("-"))
        delta = (curr_a + curr_b) - (prev_a + prev_b)

        # GUARD: only accept plausible score transitions.
        # Total goals must never decrease (delta < 0 = misread during replay).
        # Total goals must never jump by more than 1 (delta > 1 = misread).
        # If implausible, discard silently — do NOT update prev_score.
        if delta < 0 or delta > 1:
            # Corrupted OCR read — ignore completely, keep prev_score unchanged
            continue

        if delta == 1:
            # Valid goal transition
            if score in confirmed_scores:
                # Already registered — just sync
                prev_score = score
                continue

            # ── STABILITY CHECK ───────────────────────────────────────
            # Scan up to 15 seconds after first detection.
            # Why 15s: broadcasts show a GOOOOL! animation for up to 7 seconds
            # which completely hides the scoreboard region — OCR returns None
            # during this entire period. We must scan PAST the animation to
            # collect 3 genuine confirmations.
            #
            # Rules:
            #   - OCR returns None → animation/occlusion hiding score → SKIP
            #     (do not count as failure — the score is just hidden)
            #   - OCR returns a DIFFERENT score with high confidence → REJECT
            #     (genuine misread — abort immediately)
            #   - OCR returns the expected new score → count as confirmation
            #
            # confirmed_time = first frame that confirmed the new score
            # — used as the true goal center timestamp.
            stable_count   = 0
            confirmed_time = None
            rejected       = False

            for k in range(1, 16):   # scan up to 15 seconds
                check_frame_id = frame_id + int(k * fps)
                if check_frame_id >= total_frames:
                    break
                loader.cap.set(cv2.CAP_PROP_POS_FRAMES, check_frame_id)
                ret, check_frame = loader.cap.read()
                if not ret:
                    break
                chk_score, chk_conf = ocr.extract_score(check_frame)

                if chk_score is None or chk_conf < 0.85:
                    # Cannot read scoreboard — GOOOOL animation or occlusion.
                    # Skip this second entirely, keep scanning.
                    continue

                if chk_score == score:
                    # Confirmed — score is genuinely showing
                    stable_count += 1
                    if confirmed_time is None:
                        confirmed_time = frame_id / fps + k
                    if stable_count >= 3:
                        break   # enough confirmations — stop early
                else:
                    # Different score read with high confidence
                    chk_a, chk_b = map(int, chk_score.split("-"))
                    chk_delta = (chk_a + chk_b) - (prev_a + prev_b)
                    if chk_delta < 0 or chk_delta > 1:
                        # Implausible transition — OCR noise, keep scanning
                        continue
                    else:
                        # Plausible different score — genuine mismatch, reject
                        rejected = True
                        break

            if rejected or stable_count < 3:
                # Either explicitly rejected or never got 3 stable reads.
                # Do NOT update prev_score — next genuine change will still fire.
                continue

            # true_goal_time = first frame that confirmed the new score
            true_goal_time = confirmed_time if confirmed_time else time_sec

            confirmed_scores.add(score)

            goal_end   = min(duration, true_goal_time + 10)

            # Start from the first wide-field frame going backwards from goal.
            # Cap: never start more than 10s before goal.
            # Do NOT use min() — that picks the earlier (possibly closeup) time.
            # wide_start IS the correct start; just clamp it to the 10s window.
            wide_start = find_wide_start(true_goal_time - 8)
            earliest   = max(0, true_goal_time - 10)
            goal_start = max(wide_start, earliest)

            goal_events.append({
                "center":     true_goal_time,
                "start":      goal_start,
                "end":        goal_end,
                "goal":       True,
                "priority":   100,
                "event":      "goal",
                "source":     "ocr",
                "confidence": 1.0,
                "clip_type":  "normal"
            })

            print(f"\n[OCR] GOAL at {format_time(true_goal_time)} "
                  f"| {prev_score} -> {score} "
                  f"(stable={stable_count}/5, first_read={format_time(time_sec)})\n")

        # delta == 0 means score text changed but totals same (team names swapped
        # or minor OCR variation) — safe to update prev_score
        prev_score = score


print("\n\nFrame scan completed.")

# ------------------------------------------------
# Ending clip detection (post-scan — reliable)
# ------------------------------------------------
# Simply check: when was the LAST time OCR ever saw the scoreboard?
# If it was more than 30 seconds before the video ends, that IS the vanish point.
# This avoids the window-size problem entirely — works regardless of video length.
if last_ocr_success_time > 0 and duration - last_ocr_success_time >= 30:
    ocr_vanish_time = last_ocr_success_time
    print(f"[END] Scoreboard last seen at {format_time(ocr_vanish_time)} "
          f"({duration - ocr_vanish_time:.0f}s before video end) → ending clip set")
else:
    print("[END] No ending clip — scoreboard visible until near video end")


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
    # Use center_green — better signal for detecting post-spike closeup sequences
    vals = [f.get("center_green", f["green_ratio"]) for f in slice_]
    return float(np.mean(vals))


# ------------------------------------------------
# Event Detection — with replay filtering
# ------------------------------------------------

events          = []
min_gap_seconds = 15
last_event_time = -min_gap_seconds

for f in frames_data:

    # FILTER 1: spike frame must not be a closeup frame
    # Uses center green ratio — catches face/body/ground closeups that
    # full-frame green_ratio misses (e.g. player lying on grass scores 0.30
    # full-frame but near-zero at center because body fills center)
    if is_closeup_frame(f["frame"]):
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

events        = merge_events(goal_events, events, min_gap=60)
events_ranked = sorted(events, key=lambda x: x["priority"], reverse=True)

print("\nAll detected events:\n")
for e in events_ranked:
    tag = "[OCR]" if e.get("source") == "ocr" else "[ENS]"
    print(f"  {tag}  {format_time(e['center'])}  conf={e.get('confidence',0):.2f}  {e.get('event','?')}")


# ------------------------------------------------
# Chunk export — raw clips for ML training data
# Exports ALL detected events (goals + ensemble) before any filtering.
# Saved to data/chunks/{video_name}/
# Filename encodes: source, event type, timestamp, confidence.
# These clips are unfiltered and suitable for manual labeling / ML training.
# ------------------------------------------------

import shutil, csv

video_name_chunks = os.path.splitext(os.path.basename(VIDEO_PATH))[0]
chunks_folder     = os.path.join("data", "chunks", video_name_chunks)

if os.path.exists(chunks_folder):
    shutil.rmtree(chunks_folder)
os.makedirs(chunks_folder)

# Use ffmpeg directly — same path as highlight_exporter
try:
    from highlight_exporter import FFMPEG_PATH, sec_to_hms, _run_copy
    ffmpeg_ok = True
except ImportError:
    ffmpeg_ok = False

chunk_manifest = []   # for CSV label file

print(f"\nExporting {len(events)} raw chunks to {chunks_folder}/\n")

for i, e in enumerate(sorted(events, key=lambda x: x["center"])):
    c_start  = max(0, e["start"])
    c_end    = min(duration, e["end"])
    if c_start >= c_end:
        continue

    source   = e.get("source", "ens").upper()
    event    = e.get("event", "unknown")
    conf     = e.get("confidence", 0.0)
    center_t = e.get("center", 0)
    is_goal  = e.get("goal", False)

    # Filename: {name}_{SOURCE}_{event}_{mm:ss}_{conf}_{idx:03d}.mp4
    mm  = int(center_t) // 60
    ss  = int(center_t) % 60
    fname = f"{video_name_chunks}_{source}_{event}_{mm:03d}m{ss:02d}s_{conf:.2f}_{i:03d}.mp4"
    fpath = os.path.join(chunks_folder, fname)

    if ffmpeg_ok:
        _run_copy(VIDEO_PATH, c_start, c_end, fpath)
    else:
        import subprocess
        subprocess.run(
            ["ffmpeg", "-y", "-ss", sec_to_hms(c_start),
             "-to", sec_to_hms(c_end), "-i", VIDEO_PATH,
             "-c", "copy", fpath],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    chunk_manifest.append({
        "filename":   fname,
        "source":     source,
        "event":      event,
        "center_sec": round(center_t, 2),
        "start_sec":  round(c_start, 2),
        "end_sec":    round(c_end, 2),
        "confidence": round(conf, 3),
        "is_goal":    int(is_goal),
        "label":      ""   # blank — to be filled during manual labeling
    })

    print(f"  [{i:03d}] {source:8s} {event:8s}  {format_time(center_t)}"
          f"  conf={conf:.2f}  {os.path.basename(fpath)}")

# Write CSV manifest — ready for ML labeling
csv_path = os.path.join(chunks_folder, "_labels.csv")
with open(csv_path, "w", newline="") as csvf:
    fieldnames = ["filename","source","event","center_sec","start_sec",
                  "end_sec","confidence","is_goal","label"]
    writer = csv.DictWriter(csvf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(chunk_manifest)

print(f"\nChunk manifest saved: {csv_path}")
print(f"Total chunks: {len(chunk_manifest)}")
print(f"  Goals (OCR): {sum(1 for r in chunk_manifest if r['is_goal'])}")
print(f"  Shots/events: {sum(1 for r in chunk_manifest if not r['is_goal'])}")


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
    ending_start = max(0, ocr_vanish_time - 5)   # 5s before scoreboard vanishes
    ending_end   = min(ocr_vanish_time + 10, duration)  # 10s after vanish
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
# Export
# ------------------------------------------------

generate_highlights(VIDEO_PATH, final_export)
video_name = os.path.splitext(os.path.basename(VIDEO_PATH))[0]
combine_highlights(video_name)