"""
ml/train_refinement.py
──────────────────────
Trains a RandomForest binary classifier: highlight (1) vs noise (0).
Input:  features.csv
Output: refinement_model.pkl

Run:
  python ml/train_refinement.py
"""

import os
import csv
import pickle
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score,
    f1_score, classification_report, confusion_matrix
)

FEATURES_CSV    = "features.csv"
MODEL_PATH      = "refinement_model.pkl"

FEATURE_COLS = [
    "motion_mean", "motion_max", "motion_std",
    "spike_count", "rms", "mel_score",
    "audio_rise", "motion_peak_ratio", "high_motion_frac", "audio_variance",
    "goalpost_frame_ratio"
]


def load_features():
    X, y, paths = [], [], []
    with open(FEATURES_CSV, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["label"] not in ("0", "1"):
                continue
            try:
                feats = [float(row[c]) for c in FEATURE_COLS]
                X.append(feats)
                y.append(int(row["label"]))
                paths.append(row["clip_path"])
            except (ValueError, KeyError):
                continue
    return np.array(X), np.array(y), paths


def main():
    if not os.path.exists(FEATURES_CSV):
        print(f"[!] {FEATURES_CSV} not found. Run extract_features.py first.")
        return

    print("Loading features...")
    X, y, paths = load_features()

    print(f"  Total samples  : {len(X)}")
    print(f"  Highlights (1) : {int(np.sum(y == 1))}")
    print(f"  Noise      (0) : {int(np.sum(y == 0))}")

    if len(X) < 50:
        print("[!] Not enough samples. Label more clips first.")
        return

    # Train/test split — stratified to preserve class ratio
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    print(f"\n  Training samples  : {len(X_train)}")
    print(f"  Validation samples: {len(X_test)}")

    # Train RandomForest
    # class_weight='balanced' handles the highlight/noise imbalance
    print("\nTraining RandomForest...")
    clf = RandomForestClassifier(
        n_estimators=200,
        max_depth=None,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    )
    clf.fit(X_train, y_train)

    # Evaluate
    y_pred = clf.predict(X_test)

    acc  = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec  = recall_score(y_test, y_pred, zero_division=0)
    f1   = f1_score(y_test, y_pred, zero_division=0)

    print(f"\n{'─'*40}")
    print(f"  Validation results")
    print(f"{'─'*40}")
    print(f"  Accuracy  : {acc:.3f}")
    print(f"  Precision : {prec:.3f}")
    print(f"  Recall    : {rec:.3f}")
    print(f"  F1 score  : {f1:.3f}")
    print(f"{'─'*40}")

    print(f"\nConfusion matrix:")
    cm = confusion_matrix(y_test, y_pred)
    print(f"  TN={cm[0][0]}  FP={cm[0][1]}")
    print(f"  FN={cm[1][0]}  TP={cm[1][1]}")

    # Feature importances
    print(f"\nFeature importances:")
    importances = clf.feature_importances_
    for col, imp in sorted(zip(FEATURE_COLS, importances), key=lambda x: -x[1]):
        bar = "█" * int(imp * 40)
        print(f"  {col:15s} {imp:.3f}  {bar}")

    # Save model
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(clf, f)
    print(f"\nModel saved: {MODEL_PATH}")

    # Save metrics alongside model so evaluate.py can read them live
    import json
    metrics = {
        "n_training":   len(X_train),
        "n_total":      len(X),
        "n_highlights": int(np.sum(y == 1)),
        "n_noise":      int(np.sum(y == 0)),
        "accuracy":     round(acc,  3),
        "precision":    round(prec, 3),
        "recall":       round(rec,  3),
        "f1":           round(f1,   3),
        "n_estimators": clf.n_estimators,
        "n_features":   len(FEATURE_COLS),
        "feature_cols": FEATURE_COLS,
    }
    metrics_path = MODEL_PATH.replace(".pkl", "_metrics.json")
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"Metrics saved: {metrics_path}")

    # Viva-ready summary
    print(f"\n{'─'*40}")
    print(f"  Viva summary")
    print(f"{'─'*40}")
    print(f"  Algorithm    : RandomForest ({clf.n_estimators} trees)")
    print(f"  Training set : {len(X_train)} clips")
    print(f"  Features     : {len(FEATURE_COLS)} ({', '.join(FEATURE_COLS)})")
    print(f"  F1 score     : {f1:.3f}")
    print(f"  Class weight : balanced (handles {int(np.sum(y==0))}/{int(np.sum(y==1))} imbalance)")
    print(f"{'─'*40}")
    print(f"\nNext: python ml/train_classifier.py")


if __name__ == "__main__":
    main()