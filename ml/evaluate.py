"""
ml/evaluate.py
──────────────
Formally evaluates MatchSnap performance for viva presentation.

Measures:
  1. OCR Goal Detection — Precision, Recall, F1
  2. Highlight Coverage  — what % of labeled highlights made the final reel

Usage:
  python ml/evaluate.py

You must fill in GROUND_TRUTH with the real goal timestamps for each match.
Get these from YouTube video descriptions or by watching the match.
Format: match_name -> list of goal times in seconds
"""

import os
import json
import csv
import numpy as np

# ── GROUND TRUTH ──────────────────────────────────────────────────
# Fill in real goal timestamps (in seconds) for each match
# Example: a goal at 23:45 = 23*60 + 45 = 1425
# Leave empty list [] if you don't know the goals for that match

GROUND_TRUTH = {
    "sample1": [5686, 5922],
    "sample2":  [],
    "sample3": [1931, 3635, 3783, 4413, 4992, 5616],
    "sample4":  [],
    "sample5": [1349, 1707, 4495, 6386],
    "sample6": [281, 707, 1745, 6176],
    "sample7": [788, 942, 2767, 4170],
    "sample8": [956, 1413, 5990],
    "sample9": [2079, 2838, 4036],
    "sample10": [2316, 4028, 4863, 5976],
}

EVENTS_DIR   = "data/events"
FEATURES_CSV = "features.csv"
TOLERANCE    = 30   # seconds — detected goal within 30s of real goal = correct


# ── Matching logic ────────────────────────────────────────────────

def match_goals(detected, ground_truth, tolerance=TOLERANCE):
    """
    Match detected goals to ground truth goals within tolerance window.
    Returns: true_positives, false_positives, false_negatives
    """
    matched_gt  = set()
    matched_det = set()

    for i, det in enumerate(detected):
        for j, gt in enumerate(ground_truth):
            if j in matched_gt:
                continue
            if abs(det - gt) <= tolerance:
                matched_gt.add(j)
                matched_det.add(i)
                break

    tp = len(matched_gt)
    fp = len(detected) - len(matched_det)
    fn = len(ground_truth) - len(matched_gt)

    return tp, fp, fn


def evaluate_ocr():
    """Evaluate OCR goal detection across all matches."""

    print("=" * 55)
    print("  OCR GOAL DETECTION EVALUATION")
    print("=" * 55)

    total_tp = 0
    total_fp = 0
    total_fn = 0
    evaluated = 0

    for match, gt_goals in GROUND_TRUTH.items():
        if not gt_goals:
            continue

        events_file = os.path.join(EVENTS_DIR, f"{match}_events.json")
        if not os.path.exists(events_file):
            print(f"  [{match}] No events JSON found — skipping")
            continue

        with open(events_file, "r") as f:
            events = json.load(f)

        # Get detected goal timestamps
        detected = [
            e["center"] for e in events
            if e.get("source") == "ocr" and e.get("goal")
        ]

        tp, fp, fn = match_goals(detected, gt_goals)
        total_tp += tp
        total_fp += fp
        total_fn += fn
        evaluated += 1

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0
        rec  = tp / (tp + fn) if (tp + fn) > 0 else 0

        print(f"\n  [{match}]")
        print(f"    Real goals     : {len(gt_goals)}")
        print(f"    Detected goals : {len(detected)}")
        print(f"    True Positives : {tp}")
        print(f"    False Positives: {fp}")
        print(f"    False Negatives: {fn}")
        print(f"    Precision      : {prec:.3f}")
        print(f"    Recall         : {rec:.3f}")

    if evaluated == 0:
        print("\n  [!] No ground truth provided.")
        print("      Fill in GROUND_TRUTH dict with real goal timestamps.")
        print("      Example: 'sample1': [1425, 3720] means goals at 23:45 and 62:00")
        return

    # Overall metrics
    overall_prec = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0
    overall_rec  = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0
    overall_f1   = (2 * overall_prec * overall_rec / (overall_prec + overall_rec)
                    if (overall_prec + overall_rec) > 0 else 0)

    print(f"\n{'─'*55}")
    print(f"  OVERALL RESULTS ({evaluated} matches evaluated)")
    print(f"{'─'*55}")
    print(f"  True Positives  : {total_tp}")
    print(f"  False Positives : {total_fp}")
    print(f"  False Negatives : {total_fn}")
    print(f"  Precision       : {overall_prec:.3f}  ({overall_prec*100:.1f}%)")
    print(f"  Recall          : {overall_rec:.3f}  ({overall_rec*100:.1f}%)")
    print(f"  F1 Score        : {overall_f1:.3f}")
    print(f"{'─'*55}")

    print(f"\n  Comparison with related work:")
    print(f"  Stanford Shu & Yang 2024   : Precision = 0.200  (20.0%)")
    print(f"  Deltatre Della Santa 2025  : Accuracy  = 0.890  (89.0%)")
    print(f"  MatchSnap OCR (this work)  : Precision = {overall_prec:.3f}  ({overall_prec*100:.1f}%)")
    print(f"{'─'*55}")


def evaluate_highlight_coverage():
    """
    Check what % of labeled highlights made it into final event JSONs.
    Uses labels.csv and events JSONs.
    """
    print(f"\n{'='*55}")
    print(f"  HIGHLIGHT COVERAGE EVALUATION")
    print(f"{'='*55}")

    if not os.path.exists("labels.csv") or not os.path.exists("features.csv"):
        print("  [!] labels.csv or features.csv not found.")
        return

    # Load labeled highlights with their timestamps
    highlights = []
    with open("labels.csv", "r") as f:
        for row in csv.DictReader(f):
            if row["label"] == "1" and row["event_type"] != "goal":
                # Extract timestamp from filename
                # Format: sampleN_ensemble_unknown_MM_SS.mp4
                fname = os.path.basename(row["clip_path"])
                parts = fname.replace(".mp4", "").split("_")
                try:
                    minutes = int(parts[-2])
                    seconds = int(parts[-1])
                    center  = minutes * 60 + seconds
                    match   = parts[0]
                    highlights.append({"match": match, "center": center})
                except:
                    continue

    if not highlights:
        print("  No labeled highlights found.")
        return

    # Check how many made it into the events JSON
    found = 0
    total = len(highlights)

    for h in highlights:
        events_file = os.path.join(EVENTS_DIR, f"{h['match']}_events.json")
        if not os.path.exists(events_file):
            continue
        with open(events_file, "r") as f:
            events = json.load(f)
        # Check if any event is within 20s of this highlight
        matched = any(
            abs(e["center"] - h["center"]) <= 20
            for e in events
            if not e.get("goal")
        )
        if matched:
            found += 1

    coverage = found / total if total > 0 else 0
    print(f"\n  Labeled highlights (non-goal): {total}")
    print(f"  Found in final reel          : {found}")
    print(f"  Coverage                     : {coverage:.3f} ({coverage*100:.1f}%)")
    print(f"\n  Interpretation:")
    if coverage >= 0.5:
        print(f"  GOOD — pipeline captures majority of human-labeled highlights")
    elif coverage >= 0.3:
        print(f"  MODERATE — pipeline captures some highlights, misses others")
    else:
        print(f"  LOW — pipeline selection differs significantly from human judgment")


def print_ml_summary():
    """Print ML phase summary for viva — reads live from metrics JSON and features.csv."""
    print(f"\n{'='*55}")
    print(f"  PHASE 3 ML SUMMARY")
    print(f"{'='*55}")

    metrics_path = "refinement_model_metrics.json"

    # ── Read live metrics from JSON saved by train_refinement.py ──
    if os.path.exists(metrics_path):
        with open(metrics_path, "r") as f:
            m = json.load(f)

        n_total      = m.get("n_total",      "?")
        n_highlights = m.get("n_highlights", "?")
        n_noise      = m.get("n_noise",      "?")
        f1           = m.get("f1",           "?")
        n_estimators = m.get("n_estimators", "?")
        n_features   = m.get("n_features",   "?")
        feature_cols = m.get("feature_cols", [])

        h_pct = f"{n_highlights/n_total*100:.1f}%" if isinstance(n_total, int) and n_total > 0 else "?"
        n_pct = f"{n_noise/n_total*100:.1f}%"      if isinstance(n_total, int) and n_total > 0 else "?"

        features_str = ", ".join(feature_cols) if feature_cols else "motion, audio, goalpost"

        print(f"  Training clips   : {n_total}")
        print(f"  Highlights       : {n_highlights}  ({h_pct})")
        print(f"  Noise            : {n_noise} ({n_pct})")
        print(f"  Features         : {n_features} ({features_str})")
        print(f"  Algorithm        : RandomForest ({n_estimators} trees, balanced)")
        print(f"  F1 Score         : {f1}")

    # ── Fallback: count directly from features.csv ────────────────
    elif os.path.exists(FEATURES_CSV):
        print(f"  [!] metrics JSON not found — reading from {FEATURES_CSV}")
        total = highlights = noise = 0
        with open(FEATURES_CSV, "r") as f:
            for row in csv.DictReader(f):
                if row["label"] == "1":
                    highlights += 1
                    total += 1
                elif row["label"] == "0":
                    noise += 1
                    total += 1
        h_pct = f"{highlights/total*100:.1f}%" if total > 0 else "?"
        n_pct = f"{noise/total*100:.1f}%"      if total > 0 else "?"
        print(f"  Training clips   : {total}")
        print(f"  Highlights       : {highlights}  ({h_pct})")
        print(f"  Noise            : {noise} ({n_pct})")
        print(f"  Features         : 11 (motion, audio, goalpost)")
        print(f"  Algorithm        : RandomForest (200 trees, balanced)")
        print(f"  F1 Score         : run train_refinement.py to compute")

    else:
        print(f"  [!] No metrics JSON or features.csv found.")
        print(f"      Run train_refinement.py to generate metrics.")
        return

    print(f"  Key finding      : Low-level features show <20% mean")
    print(f"                     difference between highlight/noise")
    print(f"                     in La Liga broadcast footage.")
    print(f"  Conclusion       : Semantic features (shot detection,")
    print(f"                     player density) required for")
    print(f"                     meaningful ML-based refinement.")
    print(f"{'─'*55}")


if __name__ == "__main__":
    evaluate_ocr()
    evaluate_highlight_coverage()
    print_ml_summary()