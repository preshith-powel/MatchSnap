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
confirmed_scores = set()   # each score string fires exactly once
GOAL_COOLDOWN    = 90

# VAR tracking
# When a +1 goal fires, store it as pending_var so we can detect a revert
# var_reverted_scores: scores that were reverted by VAR — real goal allowed through
pending_var_score  = None   # score string that fired but may be reverted
pending_var_time   = None   # when that +1 fired
var_reverted_scores = set() # scores confirmed as VAR reverts

# Halftime guard:
# If OCR disappears for 60+ seconds (halftime coverage),
# reset prev_score so second half goals are detected fresh
HALFTIME_RESET_GAP = 60.0
last_ocr_gap_reset = 0.0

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

def detect_next_cut(start_time, max_seconds=18, min_seconds=3):
    """
    Scans forward from start_time, returns time of first broadcast cut.
    min_seconds: guaranteed minimum clip length before a cut is allowed.
    max_seconds: hard cap — fallback if no cut found.
    """
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))
    prev = None
    for i in range(int(max_seconds * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break
        if prev is None:
            prev = frame
            continue
        elapsed = i / fps
        diff = loader.compute_frame_difference(prev, frame)
        if diff > 35 and elapsed >= min_seconds:
            return start_time + elapsed
        prev = frame
    return start_time + min(max_seconds, 6)


# ------------------------------------------------
# Find clean clip end for NON-GOAL highlights
# Stops at: broadcast cut OR audience frame OR 18s max
# Minimum: 5 seconds
# ------------------------------------------------

def find_clean_clip_end(start_time):
    """
    Scans forward from start_time frame by frame.
    Stops when:
      1. Broadcast cut detected (frame diff > 35) — camera changed angle
      2. Audience/crowd frame (green_ratio < 0.08) — no pitch visible at all
      3. 18 seconds reached (hard cap)
    Returns end time, minimum 5 seconds after start_time.
    """
    MIN_CLIP = 5.0
    MAX_CLIP = 18.0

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

    if score is not None and conf >= 0.75:
        last_ocr_success_time = time_sec

    if score is None or conf < 0.75:
        # Ending clip: board gone 25+ seconds in last 180s of video
        if (ocr_vanish_time is None
                and time_sec > duration - 180
                and last_ocr_success_time > 0
                and time_sec - last_ocr_success_time >= 25):
            ocr_vanish_time = last_ocr_success_time
            print(f"\n[END] Scoreboard vanished at {format_time(ocr_vanish_time)}\n")

        # Halftime guard: if scoreboard absent 60+ seconds, reset prev_score
        # so second half goals are detected fresh without stale state
        if (last_ocr_success_time > 0
                and time_sec - last_ocr_success_time >= HALFTIME_RESET_GAP
                and time_sec - last_ocr_gap_reset > HALFTIME_RESET_GAP):
            prev_score         = None
            last_ocr_gap_reset = time_sec
            print(f"\n[HT] Scoreboard absent {HALFTIME_RESET_GAP:.0f}s at "
                  f"{format_time(time_sec)} — resetting OCR state for second half\n")
        continue

    if prev_score is None:
        prev_score = score
        continue

    # ── OCR change detection ──
    if score != prev_score:
        prev_a, prev_b = map(int, prev_score.split("-"))
        curr_a, curr_b = map(int, score.split("-"))
        delta = (curr_a + curr_b) - (prev_a + prev_b)

        # ── +1 change: goal or VAR goal ──
        if delta == 1:
            # Allow if: never seen before OR was previously VAR-reverted
            was_var_reverted = score in var_reverted_scores
            not_confirmed    = score not in confirmed_scores
            cooldown_ok      = time_sec - last_goal_time >= GOAL_COOLDOWN

            if (not_confirmed or was_var_reverted) and cooldown_ok:

                confirmed_scores.add(score)
                last_goal_time    = time_sec
                pending_var_score = score       # watch for revert
                pending_var_time  = time_sec

                # Remove from var_reverted_scores if real goal after VAR
                if was_var_reverted:
                    var_reverted_scores.discard(score)

                goal_start = max(0, time_sec - 16)
                goal_end   = min(duration, time_sec + 8)

                event_type = "var_goal" if was_var_reverted else "goal"
                label      = "[OCR] REAL GOAL (after VAR)" if was_var_reverted else "[OCR] GOAL"

                goal_events.append({
                    "center":     time_sec,
                    "start":      goal_start,
                    "end":        goal_end,
                    "goal":       True,
                    "priority":   100,
                    "event":      event_type,
                    "source":     "ocr",
                    "confidence": 1.0,
                    "clip_type":  "normal"
                })

                print(f"\n{label} at {format_time(time_sec)} "
                      f"| {prev_score} -> {score} "
                      f"| clip {format_time(goal_start)} -> {format_time(goal_end)}\n")

        # ── -1 change: VAR revert ──
        elif delta == -1:
            print(f"\n[VAR] Score reverted: {prev_score} -> {score} "
                  f"at {format_time(time_sec)}")

            if pending_var_score is not None:
                # Mark the pending score as VAR-reverted
                var_reverted_scores.add(pending_var_score)
                # Remove from confirmed so real goal can re-fire
                confirmed_scores.discard(pending_var_score)
                print(f"[VAR] '{pending_var_score}' marked as VAR revert — "
                      f"real goal can still fire")
                pending_var_score = None
                pending_var_time  = None

            # Reset cooldown so real goal isn't blocked
            last_goal_time = -100
            print(f"[VAR] Cooldown reset — next goal will not be blocked\n")

        prev_score = score


print("\n\nFrame scan completed.")


# ------------------------------------------------
# Audio stats (for scoring segments)
# ------------------------------------------------

audio_scores = [f["audio"] for f in frames_data]
audio_mean   = np.mean(audio_scores)
audio_std    = np.std(audio_scores)


# ------------------------------------------------
# STAGE 1: Form continuous green pitch segments
# STAGE 2: One clip per segment, spike-centered, 10-18s
# ------------------------------------------------
# Rules:
#   - Frame green_ratio >= 0.50 → in segment
#   - First non-green frame → segment terminates immediately
#   - Segment < 10s → discard
#   - Segment 10-18s → one clip = full segment
#   - Segment > 18s → find peak audio spike, center 18s window,
#     shift window if needed to stay within segment boundaries
#   - One clip per segment, no splitting
#   - Exclude clip if window overlaps any goal clip window
#   - Rank all clips by peak audio, select top normal_slots
#   - If not enough → accept fewer (no padding)

GREEN_MIN        = 0.50   # frame must be 50%+ green
MIN_SEG_DURATION = 10.0   # discard segments shorter than 10s
CLIP_MAX         = 18.0   # maximum clip duration
CLIP_MIN         = 10.0   # minimum clip duration
TOTAL_HIGHLIGHTS = 10     # total clips excluding intro/ending

print("\nStage 1: Forming green pitch segments...")

segments   = []
seg_start  = None
seg_frames = []

for f in frames_data:
    is_green = f.get("green_ratio", 0.0) >= GREEN_MIN
    if is_green:
        if seg_start is None:
            seg_start  = f["time"]
            seg_frames = []
        seg_frames.append(f)
    else:
        if seg_start is not None and seg_frames:
            seg_end = seg_frames[-1]["time"]
            if seg_end - seg_start >= MIN_SEG_DURATION:
                segments.append({
                    "start":  seg_start,
                    "end":    seg_end,
                    "frames": seg_frames
                })
        seg_start  = None
        seg_frames = []

# Flush last segment
if seg_start is not None and seg_frames:
    seg_end = seg_frames[-1]["time"]
    if seg_end - seg_start >= MIN_SEG_DURATION:
        segments.append({
            "start":  seg_start,
            "end":    seg_end,
            "frames": seg_frames
        })

print(f"  Found {len(segments)} green segments (>= {MIN_SEG_DURATION}s)")

# Stage 2: one clip per segment, spike-centered 18s window
print("Stage 2: Building spike-centered clips (10-18s)...")

# Goal clip windows for overlap check
goal_windows = [(e["center"] - 16, e["center"] + 8) for e in goal_events]

def overlaps_goal(clip_start, clip_end):
    """Returns True if clip overlaps any goal clip window."""
    for gw_start, gw_end in goal_windows:
        if clip_start < gw_end and clip_end > gw_start:
            return True
    return False

clips = []
for seg in segments:
    seg_s    = seg["start"]
    seg_e    = seg["end"]
    seg_dur  = seg_e - seg_s

    # Find peak audio frame within segment
    best_frame = max(seg["frames"], key=lambda f: f["audio"])
    spike_time = best_frame["time"]
    peak_audio = best_frame["audio"]

    if seg_dur <= CLIP_MAX:
        # Short segment (10-18s) → full segment is the clip
        clip_start = seg_s
        clip_end   = seg_e
    else:
        # Long segment → center 18s window on spike
        half       = CLIP_MAX / 2.0
        clip_start = spike_time - half
        clip_end   = spike_time + half

        # Shift if window goes outside segment boundaries
        if clip_start < seg_s:
            clip_start = seg_s
            clip_end   = seg_s + CLIP_MAX
        if clip_end > seg_e:
            clip_end   = seg_e
            clip_start = seg_e - CLIP_MAX

        # Clamp to segment
        clip_start = max(clip_start, seg_s)
        clip_end   = min(clip_end,   seg_e)

    # Skip if clip overlaps a goal window
    if overlaps_goal(clip_start, clip_end):
        continue

    center = (clip_start + clip_end) / 2.0
    clips.append({
        "center":      center,
        "start":       clip_start,
        "end":         clip_end,
        "audio_score": peak_audio,
    })

# Rank by audio score
clips_ranked = sorted(clips, key=lambda c: c["audio_score"], reverse=True)

# Determine normal slots
n_goals      = len(goal_events)
normal_slots = max(0, TOTAL_HIGHLIGHTS - n_goals)

print(f"  {len(clips_ranked)} valid clips | {n_goals} goals | {normal_slots} normal slots")

# Select top clips — enforce gap of CLIP_MAX between selections
events         = []
selected_times = []

for clip in clips_ranked:
    if len(events) >= normal_slots:
        break
    too_close = any(abs(clip["center"] - t) < CLIP_MAX for t in selected_times)
    if too_close:
        continue
    events.append({
        "center":     clip["center"],
        "start":      clip["start"],
        "end":        clip["end"],
        "priority":   50,
        "goal":       False,
        "event":      "shot",
        "source":     "ensemble",
        "confidence": round(min(clip["audio_score"] / 0.1, 1.0), 3),
        "clip_type":  "normal"
    })
    selected_times.append(clip["center"])

print(f"  Selected {len(events)} normal highlight clips")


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
# Build export list — exactly 10 highlights
# Goals always included, normals fill remaining slots
# Final order: chronological (timeline order)
# ------------------------------------------------

goals_export  = sorted(goal_events, key=lambda x: x["center"])
normals_export = sorted(
    [e for e in events if not e.get("goal")],
    key=lambda x: x["center"]
)

# Combine and sort chronologically
export_events = sorted(goals_export + normals_export, key=lambda x: x["center"])

print(f"\nFinal export: {len(goals_export)} goals + {len(normals_export)} normal = {len(export_events)} clips")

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

# ── 1. Final events JSON (top 10 for highlight reel) ──────────────
events_json  = os.path.join(events_dir, f"{video_name}_events.json")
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

# ── 2. Candidates JSON (ALL events for ML training) ───────────────
# Uses looser green threshold (0.35) to capture more training candidates
# Clip duration: up to 18s centered on audio spike
CAND_GREEN_MIN = 0.35
CAND_MIN_SEG   = 5.0
CAND_CLIP_MAX  = 18.0

print("\nBuilding training candidates (green >= 0.35)...")

cand_segments = []
cseg_start    = None
cseg_frames   = []

for f in frames_data:
    is_green = f.get("green_ratio", 0.0) >= CAND_GREEN_MIN
    if is_green:
        if cseg_start is None:
            cseg_start  = f["time"]
            cseg_frames = []
        cseg_frames.append(f)
    else:
        if cseg_start is not None and cseg_frames:
            cseg_end = cseg_frames[-1]["time"]
            if cseg_end - cseg_start >= CAND_MIN_SEG:
                cand_segments.append({
                    "start":  cseg_start,
                    "end":    cseg_end,
                    "frames": cseg_frames
                })
        cseg_start  = None
        cseg_frames = []

if cseg_start is not None and cseg_frames:
    cseg_end = cseg_frames[-1]["time"]
    if cseg_end - cseg_start >= CAND_MIN_SEG:
        cand_segments.append({
            "start":  cseg_start,
            "end":    cseg_end,
            "frames": cseg_frames
        })

candidates = []

# Add all OCR goals (auto-labeled as highlight)
for e in goal_events:
    candidates.append({
        "center":     e["center"],
        "start":      e["start"],
        "end":        e["end"],
        "event":      e.get("event", "goal"),
        "source":     "ocr",
        "confidence": 1.0,
        "goal":       True,
    })

# Add one candidate per loose green segment (spike-centered, up to 18s)
for seg in cand_segments:
    seg_s   = seg["start"]
    seg_e   = seg["end"]
    seg_dur = seg_e - seg_s

    best_frame = max(seg["frames"], key=lambda f: f["audio"])
    spike_time = best_frame["time"]
    peak_audio = best_frame["audio"]

    if seg_dur <= CAND_CLIP_MAX:
        clip_start = seg_s
        clip_end   = seg_e
    else:
        half       = CAND_CLIP_MAX / 2.0
        clip_start = spike_time - half
        clip_end   = spike_time + half
        if clip_start < seg_s:
            clip_start = seg_s
            clip_end   = min(seg_s + CAND_CLIP_MAX, seg_e)
        if clip_end > seg_e:
            clip_end   = seg_e
            clip_start = max(seg_e - CAND_CLIP_MAX, seg_s)

    center = (clip_start + clip_end) / 2.0

    # Skip if overlaps a goal clip window
    overlaps = any(
        clip_start < (g["center"] + 8) and clip_end > (g["center"] - 16)
        for g in goal_events
    )
    if overlaps:
        continue

    candidates.append({
        "center":     center,
        "start":      clip_start,
        "end":        clip_end,
        "event":      "unknown",
        "source":     "ensemble",
        "confidence": round(min(peak_audio / 0.1, 1.0), 3),
        "goal":       False,
    })

candidates_json = os.path.join(events_dir, f"{video_name}_candidates.json")
with open(candidates_json, "w") as f:
    json.dump(candidates, f, indent=2)

print(f"[JSON] Candidates saved: {candidates_json}  ({len(candidates)} candidates)")
print(f"       {sum(1 for c in candidates if c['goal'])} goals (auto-labeled)")
print(f"       {sum(1 for c in candidates if not c['goal'])} normal (pending label)")


# ------------------------------------------------
# Export
# ------------------------------------------------

generate_highlights(VIDEO_PATH, final_export)
combine_highlights(video_name)