"""
ml/label_tool.py
────────────────
Manual labeling tool for MatchSnap Phase 3 training data.

Usage:
  python ml/label_tool.py           — label all pending clips
  python ml/label_tool.py --review  — review and change already-labeled clips

Keys during labeling:
  y  → highlight (label = 1)
  n  → noise     (label = 0)
  s  → skip      (leave as pending, come back later)
  q  → quit and save progress

Labels are saved to labels.csv after every keypress.
Progress is shown as e.g. "Clip 23/187 | Labeled: 145 | Pending: 42"
"""

import os
import sys
import csv
import subprocess
import platform
from pathlib import Path

LABELS_CSV     = "labels.csv"
CANDIDATES_DIR = "data/clips/candidates"


# ── Open video in default player ──────────────────────────────────

def play_clip(clip_path):
    """Open clip in default video player (VLC, Windows Media Player, etc.)"""
    try:
        if platform.system() == "Windows":
            os.startfile(os.path.abspath(clip_path))
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", clip_path])
        else:
            subprocess.Popen(["xdg-open", clip_path])
    except Exception as e:
        print(f"  [!] Could not open video: {e}")


# ── CSV helpers ───────────────────────────────────────────────────

def load_labels():
    """Returns dict: clip_path → {label, event_type}"""
    labels = {}
    if not os.path.exists(LABELS_CSV):
        return labels
    with open(LABELS_CSV, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            labels[row["clip_path"]] = {
                "label":      row["label"],
                "event_type": row.get("event_type", "unknown")
            }
    return labels


def save_labels(labels):
    """Writes all labels back to CSV."""
    with open(LABELS_CSV, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["clip_path", "label", "event_type"])
        for clip_path, data in labels.items():
            writer.writerow([clip_path, data["label"], data["event_type"]])


def get_key():
    """Read a single keypress from stdin."""
    import msvcrt
    while True:
        key = msvcrt.getwch().lower()
        if key in ("y", "n", "s", "q"):
            return key
        print(f"  Invalid key '{key}'. Use y/n/s/q")


# ── Main labeling loop ────────────────────────────────────────────

def label_pending(labels):
    """Label all clips with label == -1 (pending)."""

    pending = [
        path for path, data in labels.items()
        if data["label"] == "-1"
    ]

    if not pending:
        print("\nNo pending clips to label.")
        return labels

    total_clips  = len(labels)
    labeled_done = sum(1 for d in labels.values() if d["label"] != "-1")

    print(f"\n{'─'*55}")
    print(f"  LABELING MODE")
    print(f"  Total clips : {total_clips}")
    print(f"  Already done: {labeled_done}")
    print(f"  Pending     : {len(pending)}")
    print(f"{'─'*55}")
    print(f"  Keys:  y = highlight    n = noise    s = skip    q = quit")
    print(f"{'─'*55}\n")

    for i, clip_path in enumerate(pending):
        labeled_now  = sum(1 for d in labels.values() if d["label"] != "-1")
        pending_left = sum(1 for d in labels.values() if d["label"] == "-1")

        print(f"Clip {labeled_now + 1}/{total_clips}  |  "
              f"Labeled: {labeled_now}  |  "
              f"Pending: {pending_left}")
        print(f"  {os.path.basename(clip_path)}")

        if not os.path.exists(clip_path):
            print(f"  [!] File not found — skipping")
            continue

        play_clip(clip_path)
        print(f"  Playing... press key when ready: ", end="", flush=True)

        key = get_key()
        print(key)

        if key == "q":
            print("\nProgress saved. Run again to continue.")
            save_labels(labels)
            return labels

        if key == "s":
            print("  Skipped.")
            continue

        label = "1" if key == "y" else "0"
        event_type = labels[clip_path].get("event_type", "unknown")

        # Refine event_type based on label
        if label == "0":
            event_type = "noise"
        elif event_type == "unknown":
            event_type = "highlight"

        labels[clip_path]["label"]      = label
        labels[clip_path]["event_type"] = event_type
        save_labels(labels)
        print(f"  Saved: {'HIGHLIGHT' if label == '1' else 'NOISE'}")
        print()

    print("\nAll pending clips labeled!")
    return labels


# ── Review mode ───────────────────────────────────────────────────

def review_labels(labels):
    """Re-show already-labeled clips and allow changing the label."""

    labeled = [
        path for path, data in labels.items()
        if data["label"] != "-1"
        and data["event_type"] != "goal"   # don't review auto-labeled goals
    ]

    if not labeled:
        print("\nNo labeled clips to review.")
        return labels

    print(f"\n{'─'*55}")
    print(f"  REVIEW MODE — {len(labeled)} labeled clips")
    print(f"  Keys:  y = highlight    n = noise    s = keep current    q = quit")
    print(f"{'─'*55}\n")

    for i, clip_path in enumerate(labeled):
        current = labels[clip_path]["label"]
        current_str = "HIGHLIGHT" if current == "1" else "NOISE"

        print(f"Clip {i+1}/{len(labeled)}")
        print(f"  {os.path.basename(clip_path)}")
        print(f"  Current label: {current_str}")

        if not os.path.exists(clip_path):
            print(f"  [!] File not found — skipping")
            continue

        play_clip(clip_path)
        print(f"  New label (s = keep): ", end="", flush=True)

        key = get_key()
        print(key)

        if key == "q":
            save_labels(labels)
            print("\nReview saved.")
            return labels

        if key == "s":
            print(f"  Kept: {current_str}")
            continue

        label = "1" if key == "y" else "0"
        event_type = "noise" if label == "0" else "highlight"
        labels[clip_path]["label"]      = label
        labels[clip_path]["event_type"] = event_type
        save_labels(labels)
        new_str = "HIGHLIGHT" if label == "1" else "NOISE"
        changed = " (changed)" if label != current else " (unchanged)"
        print(f"  Saved: {new_str}{changed}")
        print()

    print("\nReview complete.")
    return labels


# ── Entry point ───────────────────────────────────────────────────

def main():
    review_mode = "--review" in sys.argv

    labels = load_labels()

    if not labels:
        print(f"\n[!] labels.csv not found or empty.")
        print(f"    Run: python ml/auto_generate.py first.")
        sys.exit(1)

    total   = len(labels)
    pending = sum(1 for d in labels.values() if d["label"] == "-1")
    done    = total - pending
    goals   = sum(1 for d in labels.values() if d["event_type"] == "goal")

    print(f"\nMatchSnap Label Tool")
    print(f"{'─'*40}")
    print(f"  Total clips : {total}")
    print(f"  Goals (auto): {goals}")
    print(f"  Labeled     : {done}")
    print(f"  Pending     : {pending}")
    print(f"{'─'*40}")

    if review_mode:
        labels = review_labels(labels)
    else:
        if pending == 0:
            print("\nAll clips already labeled.")
            print("Run with --review to relabel existing clips.")
        else:
            labels = label_pending(labels)

    # Final summary
    total_labeled = sum(1 for d in labels.values() if d["label"] != "-1")
    highlights    = sum(1 for d in labels.values() if d["label"] == "1")
    noise         = sum(1 for d in labels.values() if d["label"] == "0")
    still_pending = sum(1 for d in labels.values() if d["label"] == "-1")

    print(f"\n{'─'*40}")
    print(f"  Labeled     : {total_labeled}/{total}")
    print(f"  Highlights  : {highlights}")
    print(f"  Noise       : {noise}")
    print(f"  Still pending: {still_pending}")
    print(f"{'─'*40}")

    if total_labeled >= 700:
        print(f"\n  700+ labels reached! Ready to train.")
        print(f"  Next: python ml/extract_features.py")
    else:
        needed = 700 - total_labeled
        print(f"\n  Need {needed} more labels to reach 700.")


if __name__ == "__main__":
    main()