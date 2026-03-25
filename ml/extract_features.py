"""
ml/extract_features.py
──────────────────────
Reads labels.csv, computes 6 features per clip, saves features.csv.

Features:
  motion_mean   — average frame difference across clip
  motion_max    — peak frame difference in clip
  motion_std    — variance of motion across clip
  spike_count   — number of frames above motion threshold
  rms           — peak audio RMS energy in clip
  mel_score     — Mel-spectrogram energy in 2-8kHz range

Run:
  python ml/extract_features.py
"""

import os
import csv
import cv2
import numpy as np
import librosa

LABELS_CSV   = "labels.csv"
FEATURES_CSV = "features.csv"

MOTION_THRESHOLD = 10.0   # frame diff above this = spike
SAMPLE_RATE      = 22050


# ── Audio helpers ─────────────────────────────────────────────────

def extract_audio_features(video_path):
    """Extract RMS, mel_score, audio_rise and audio_variance."""
    try:
        import subprocess, tempfile, os

        tmp_wav = tempfile.mktemp(suffix=".wav")
        cmd = [
            "ffmpeg", "-y", "-i", video_path,
            "-vn", "-acodec", "pcm_s16le",
            "-ar", str(SAMPLE_RATE), "-ac", "1",
            tmp_wav
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        if not os.path.exists(tmp_wav):
            return 0.0, 0.0, 0.0, 0.0

        y, sr = librosa.load(tmp_wav, sr=SAMPLE_RATE, mono=True)
        os.remove(tmp_wav)

        if len(y) == 0:
            return 0.0, 0.0, 0.0, 0.0

        # RMS peak
        rms      = librosa.feature.rms(y=y)[0]
        rms_peak = float(np.max(rms))

        # Mel score — upper bands (2-8kHz)
        mel       = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=128)
        mel_db    = librosa.power_to_db(mel, ref=np.max)
        upper     = mel_db[64:, :]
        mel_score = float(np.clip((np.mean(upper) + 80) / 80, 0.0, 1.0))

        # NEW: audio_rise — max increase in RMS between consecutive frames
        # Captures crowd eruption pattern (sudden audio spike)
        rms_diff  = np.diff(rms)
        audio_rise = float(np.max(rms_diff)) if len(rms_diff) > 0 else 0.0

        # NEW: audio_variance — how much RMS varies across clip
        # Highlights have more dynamic audio than steady background noise
        audio_variance = float(np.std(rms))

        return rms_peak, mel_score, audio_rise, audio_variance

    except Exception as e:
        return 0.0, 0.0, 0.0, 0.0


# ── Video helpers ─────────────────────────────────────────────────

def detect_goalpost_in_frame(frame):
    """
    Returns True if goalpost detected in frame.
    Two filters applied to avoid false positives:
    1. Region: only check left 25% and right 25% of frame — goalposts never in center
    2. Color: only count vertical lines that are predominantly white (>200 brightness)
    """
    try:
        h, w = frame.shape[:2]
        gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Check left region and right region separately
        regions = [
            gray[:, :w//4],           # left 25%
            gray[:, 3*w//4:]          # right 25%
        ]

        total_vertical = 0

        for region in regions:
            edges = cv2.Canny(region, 30, 80)
            lines = cv2.HoughLinesP(
                edges, 1, np.pi / 180,
                threshold=60, minLineLength=50, maxLineGap=15
            )
            if lines is None:
                continue

            for l in lines:
                x1, y1, x2, y2 = l[0]

                # Must be vertical
                if abs(x1 - x2) >= 8:
                    continue

                # Color check: pixels along the line must be predominantly white
                # Sample 10 points along the line and check brightness
                num_samples = 10
                white_count = 0
                for t in range(num_samples):
                    px = int(x1 + t * (x2 - x1) / num_samples)
                    py = int(y1 + t * (y2 - y1) / num_samples)
                    px = max(0, min(px, region.shape[1] - 1))
                    py = max(0, min(py, region.shape[0] - 1))
                    if region[py, px] > 130:   # goalpost is grey/off-white in broadcast
                        white_count += 1

                # Line is white if 60%+ of sampled pixels are bright
                if white_count >= 6:
                    total_vertical += 1

        return total_vertical >= 2

    except Exception:
        return False


def extract_motion_features(video_path):
    """Extract motion + goalpost + extra features from video frames."""
    try:
        cap  = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0

        diffs          = []
        prev_gray      = None
        total_frames   = 0
        goalpost_frames = 0

        # Sample every 5th frame for goalpost — faster
        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                diff = float(np.mean(cv2.absdiff(prev_gray, gray)))
                diffs.append(diff)
            prev_gray = gray

            # Check goalpost every 5th frame
            if frame_idx % 5 == 0:
                total_frames += 1
                if detect_goalpost_in_frame(frame):
                    goalpost_frames += 1

            frame_idx += 1

        cap.release()

        if not diffs:
            return 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0

        diffs_arr   = np.array(diffs)
        motion_mean = float(np.mean(diffs_arr))
        motion_max  = float(np.max(diffs_arr))
        motion_std  = float(np.std(diffs_arr))
        spike_count = int(np.sum(diffs_arr > MOTION_THRESHOLD))

        high_motion_frac  = float(np.sum(diffs_arr > 2 * motion_mean) / len(diffs_arr))
        motion_peak_ratio = float(motion_max / (motion_mean + 1e-6))

        # Fraction of sampled frames where goalpost was visible
        goalpost_frame_ratio = float(goalpost_frames / total_frames) if total_frames > 0 else 0.0

        return motion_mean, motion_max, motion_std, spike_count, high_motion_frac, motion_peak_ratio, goalpost_frame_ratio

    except Exception as e:
        return 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0


# ── Main ──────────────────────────────────────────────────────────

def main():
    if not os.path.exists(LABELS_CSV):
        print(f"[!] {LABELS_CSV} not found. Run label_tool.py first.")
        return

    # Load labels
    rows = []
    with open(LABELS_CSV, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["label"] != "-1":   # skip pending
                rows.append(row)

    print(f"Processing {len(rows)} labeled clips...")

    # Check for already-processed clips
    existing = set()
    if os.path.exists(FEATURES_CSV):
        with open(FEATURES_CSV, "r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing.add(row["clip_path"])
        print(f"  {len(existing)} already processed — skipping")

    # Write features
    write_header = not os.path.exists(FEATURES_CSV)
    fieldnames = [
        "clip_path", "motion_mean", "motion_max", "motion_std",
        "spike_count", "rms", "mel_score",
        "audio_rise", "motion_peak_ratio", "high_motion_frac", "audio_variance",
        "goalpost_frame_ratio",
        "label", "event_type"
    ]

    with open(FEATURES_CSV, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for i, row in enumerate(rows):
            clip_path  = row["clip_path"]
            label      = row["label"]
            event_type = row.get("event_type", "unknown")

            if clip_path in existing:
                continue

            if not os.path.exists(clip_path):
                print(f"  [{i+1}/{len(rows)}] MISSING: {os.path.basename(clip_path)}")
                continue

            print(f"  [{i+1}/{len(rows)}] {os.path.basename(clip_path)}", end=" ... ", flush=True)

            motion_mean, motion_max, motion_std, spike_count, high_motion_frac, motion_peak_ratio, goalpost_frame_ratio = extract_motion_features(clip_path)
            rms, mel_score, audio_rise, audio_variance = extract_audio_features(clip_path)

            writer.writerow({
                "clip_path":             clip_path,
                "motion_mean":           round(motion_mean,           4),
                "motion_max":            round(motion_max,            4),
                "motion_std":            round(motion_std,            4),
                "spike_count":           spike_count,
                "rms":                   round(rms,                   6),
                "mel_score":             round(mel_score,             4),
                "audio_rise":            round(audio_rise,            6),
                "motion_peak_ratio":     round(motion_peak_ratio,     4),
                "high_motion_frac":      round(high_motion_frac,      4),
                "audio_variance":        round(audio_variance,        6),
                "goalpost_frame_ratio":  round(goalpost_frame_ratio,  4),
                "label":                 label,
                "event_type":            event_type,
            })

            print(f"motion={motion_mean:.1f} rms={rms:.4f} goalpost={goalpost_frame_ratio:.2f}")

    # Summary
    total = 0
    highlights = 0
    noise = 0
    with open(FEATURES_CSV, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            if row["label"] == "1":
                highlights += 1
            elif row["label"] == "0":
                noise += 1

    print(f"\nDone. features.csv has {total} rows")
    print(f"  Highlights : {highlights}")
    print(f"  Noise      : {noise}")
    print(f"\nNext: python ml/train_refinement.py")


if __name__ == "__main__":
    main()