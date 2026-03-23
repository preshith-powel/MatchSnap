"""
phase3_ml/auto_generate.py
──────────────────────────
Step 1 of Phase 3 pipeline.

What it does:
  1. Finds all .mp4 videos in data/raw_videos/
  2. For each video, reads its events JSON from data/events/
  3. Cuts a short clip per event → data/clips/candidates/
  4. Writes starter rows to labels.csv
     - OCR goals are auto-labeled (label=1, event_type=goal)
     - Ensemble events are labeled as pending (label=-1) for manual review

Run:
  python phase3_ml/auto_generate.py

After running:
  - Check data/clips/candidates/ for .mp4 files
  - Run label_tool.py to label the pending clips
"""

import os
import sys
import json
import csv
import subprocess
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
RAW_VIDEO_DIR  = "data/raw_videos"
EVENTS_DIR     = "data/events"
CANDIDATES_DIR = "data/clips/candidates"
LABELS_CSV     = "labels.csv"

# ffmpeg — change to full path if needed on Windows
# e.g. "C:/ffmpeg/bin/ffmpeg.exe"
FFMPEG = "ffmpeg"

# Clip padding: how many seconds either side of event center to include
# This is separate from main.py's ±10s window —
# these are shorter clips for labeling (faster to watch)
CLIP_PAD_BEFORE = 9   # seconds before center (18s total max)
CLIP_PAD_AFTER  = 9   # seconds after center


# ── Helpers ────────────────────────────────────────────────────────────────

def sec_to_hms(sec):
    sec = int(sec)
    h   = sec // 3600
    m   = (sec % 3600) // 60
    s   = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def cut_clip(video_path, start, end, output_path):
    """Fast ffmpeg copy cut — no re-encode."""
    cmd = [
        FFMPEG, "-y",
        "-ss", sec_to_hms(max(0, start)),
        "-to", sec_to_hms(end),
        "-i", video_path,
        "-c", "copy",
        output_path
    ]
    result = subprocess.run(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    return result.returncode == 0


def load_existing_labels():
    """Returns set of clip_paths already in labels.csv."""
    existing = set()
    if not os.path.exists(LABELS_CSV):
        return existing
    with open(LABELS_CSV, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            existing.add(row["clip_path"])
    return existing


def append_label_row(clip_path, label, event_type):
    """Appends one row to labels.csv, creating header if needed."""
    write_header = not os.path.exists(LABELS_CSV)
    with open(LABELS_CSV, "a", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["clip_path", "label", "event_type"])
        writer.writerow([clip_path, label, event_type])


# ── Main ───────────────────────────────────────────────────────────────────

def process_video(video_path):
    video_name = Path(video_path).stem
    events_json = os.path.join(EVENTS_DIR, f"{video_name}_candidates.json")

    # Check events JSON exists
    if not os.path.exists(events_json):
        print(f"\n  [!] No events JSON found for {video_name}")
        print(f"      Expected: {events_json}")
        print(f"      Run: python main.py {video_path}")
        print(f"      Then re-run this script.")
        return 0, 0

    with open(events_json, "r") as f:
        events = json.load(f)

    if not events:
        print(f"  [!] Events JSON is empty for {video_name}")
        return 0, 0

    print(f"\n  Found {len(events)} events in {events_json}")

    existing_labels = load_existing_labels()
    seen_this_run   = set()   # dedup within current run
    new_clips   = 0
    skipped     = 0

    for i, e in enumerate(events):
        center     = e["center"]
        source     = e.get("source", "ensemble")
        event_type = e.get("event",  "unknown")
        is_goal    = e.get("goal",   False)

        # Build clip filename
        # Format: {video}_{source}_{event}_{MM_SS}.mp4
        minutes = int(center) // 60
        seconds = int(center) % 60
        clip_name = f"{video_name}_{source}_{event_type}_{minutes:02d}_{seconds:02d}.mp4"
        clip_path = os.path.join(CANDIDATES_DIR, clip_name)

        # Skip if already labeled or already cut in this run (duplicate)
        # Skip if already labeled AND file exists on disk
        if (clip_path in existing_labels or clip_path in seen_this_run) and os.path.exists(clip_path):
            skipped += 1
            continue

        # Use start/end from candidates JSON directly
        # These are already spike-centered and boundary-clamped (10-18s)
        # Fall back to pad-based calculation only if missing
        clip_start = max(0, e.get("start", center - CLIP_PAD_BEFORE))
        clip_end   = e.get("end", center + CLIP_PAD_AFTER)

        success = cut_clip(video_path, clip_start, clip_end, clip_path)

        if not success:
            print(f"    [FAILED] {clip_name}")
            continue

        # Auto-label OCR goals; mark ensemble events as pending (-1)
        if source == "ocr" and is_goal:
            label      = 1
            label_type = "goal"
            tag        = "AUTO-LABELED"
        else:
            label      = -1        # -1 = pending manual label
            label_type = event_type
            tag        = "pending"

        append_label_row(clip_path, label, label_type)
        seen_this_run.add(clip_path)
        new_clips += 1

        print(f"    [{tag:12s}] {clip_name}")

    return new_clips, skipped


def main():
    os.makedirs(CANDIDATES_DIR, exist_ok=True)

    # Find all mp4 videos
    videos = sorted([
        os.path.join(RAW_VIDEO_DIR, f)
        for f in os.listdir(RAW_VIDEO_DIR)
        if f.endswith(".mp4")
    ])

    if not videos:
        print(f"No .mp4 files found in {RAW_VIDEO_DIR}")
        sys.exit(1)

    print(f"Found {len(videos)} video(s) in {RAW_VIDEO_DIR}")

    total_new     = 0
    total_skipped = 0

    for video_path in videos:
        print(f"\nProcessing: {os.path.basename(video_path)}")
        new, skipped = process_video(video_path)
        total_new     += new
        total_skipped += skipped

    print(f"\n{'─'*50}")
    print(f"Done.")
    print(f"  New clips cut    : {total_new}")
    print(f"  Already labeled  : {total_skipped} (skipped)")
    print(f"  Candidates folder: {CANDIDATES_DIR}")
    print(f"  Labels CSV       : {LABELS_CSV}")

    # Summary of what needs labeling
    pending = 0
    if os.path.exists(LABELS_CSV):
        with open(LABELS_CSV, "r") as f:
            reader = csv.DictReader(f)
            pending = sum(1 for row in reader if row["label"] == "-1")

    if pending > 0:
        print(f"\n  {pending} clip(s) need manual labeling.")
        print(f"  Next step: python phase3_ml/label_tool.py")
    else:
        print(f"\n  All clips labeled. Next step: python phase3_ml/label_tool.py")


if __name__ == "__main__":
    main()  