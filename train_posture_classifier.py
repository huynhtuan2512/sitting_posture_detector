"""Train a lightweight side-view posture classifier aligned with YOLOv8n-pose."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Iterable, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, VotingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

CLASSES = ("GOOD", "SLOUCH", "LEAN")
FEATURE_MODE = "sideview_angles_v2"
FEATURE_NAMES = (
    "signed_trunk_deg",
    "signed_neck_deg",
    "esh_deg",
    "abs_trunk_deg",
    "abs_neck_deg",
    "trunk_sin",
    "trunk_cos",
    "neck_sin",
    "neck_cos",
    "neck_minus_trunk_deg",
    "nose_drop_ratio",
)
LABEL_MAP = {
    "TUP": "GOOD",
    "TLF": "SLOUCH",
    "TLB": "LEAN",
}
TRAIN_YAW_ANGLES_DEG = (-10.0, 0.0, 10.0)


def extract_sideview_features(
    nose: np.ndarray,
    ear: np.ndarray,
    shoulder: np.ndarray,
    hip: np.ndarray,
) -> np.ndarray:
    """Extract 11 facing-invariant, domain-invariant side-view features from 4 upper-body 2D points."""
    dx_face = float(nose[0] - ear[0])
    facing = 1.0 if dx_face >= 0.0 else -1.0

    # Signed angles from upward vertical (-y): + = leaning forward, - = leaning backward
    s_trunk = math.degrees(
        math.atan2((shoulder[0] - hip[0]) * facing, -(shoulder[1] - hip[1]))
    )
    s_neck = math.degrees(
        math.atan2((ear[0] - shoulder[0]) * facing, -(ear[1] - shoulder[1]))
    )

    va = ear - shoulder
    vb = hip - shoulder
    denom = max(float(np.linalg.norm(va) * np.linalg.norm(vb)), 1e-6)
    esh = math.degrees(math.acos(float(np.clip(np.dot(va, vb) / denom, -1.0, 1.0))))

    head_len = max(float(np.linalg.norm(nose - ear)), 1e-6)
    nose_drop = float((nose[1] - ear[1]) / head_len)

    t_rad = math.radians(s_trunk)
    n_rad = math.radians(s_neck)

    return np.asarray([
        s_trunk,
        s_neck,
        esh,
        abs(s_trunk),
        abs(s_neck),
        math.sin(t_rad),
        math.cos(t_rad),
        math.sin(n_rad),
        math.cos(n_rad),
        s_neck - s_trunk,
        nose_drop,
    ], dtype=float)


def compute_head_z_bias(frame: pd.DataFrame) -> float:
    """Estimate MediaPipe monocular head Z-offset using upright (TUP) frames."""
    tup = frame[frame["upperbody_label"] == "TUP"]
    ear_z = (tup["left_ear_z"] + tup["right_ear_z"]) / 2.0
    sho_z = (tup["left_shoulder_z"] + tup["right_shoulder_z"]) / 2.0
    # Leave ~6 deg natural forward neck offset in upright posture
    return float(np.median(ear_z - sho_z)) + 0.015


def project_multiposture_sideview(
    frame: pd.DataFrame,
    dz_bias: float,
    yaw_deg: float = 0.0,
) -> np.ndarray:
    """Project 3D MediaPipe world landmarks into a 2D side-view plane with optional yaw offset."""
    cy = math.cos(math.radians(yaw_deg))
    sy = math.sin(math.radians(yaw_deg))

    def to_2d(x: float, y: float, z: float) -> np.ndarray:
        return np.array([-z * cy + x * sy, y], dtype=float)

    rows = []
    for _, r in frame.iterrows():
        nose = to_2d(r["nose_x"], r["nose_y"], r["nose_z"] - dz_bias)
        ear = to_2d(
            (r["left_ear_x"] + r["right_ear_x"]) / 2.0,
            (r["left_ear_y"] + r["right_ear_y"]) / 2.0,
            (r["left_ear_z"] + r["right_ear_z"]) / 2.0 - dz_bias,
        )
        sho = to_2d(
            (r["left_shoulder_x"] + r["right_shoulder_x"]) / 2.0,
            (r["left_shoulder_y"] + r["right_shoulder_y"]) / 2.0,
            (r["left_shoulder_z"] + r["right_shoulder_z"]) / 2.0,
        )
        hip = to_2d(
            (r["left_hip_x"] + r["right_hip_x"]) / 2.0,
            (r["left_hip_y"] + r["right_hip_y"]) / 2.0,
            (r["left_hip_z"] + r["right_hip_z"]) / 2.0,
        )
        rows.append(extract_sideview_features(nose, ear, sho, hip))
    return np.asarray(rows, dtype=float)


def load_sideview_dataset(
    csv_path: Path,
    yaw_angles: Iterable[float] = (0.0,),
) -> Tuple[list[np.ndarray], np.ndarray, np.ndarray, float]:
    frame = pd.read_csv(csv_path)
    required = {"subject", "upperbody_label"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required CSV columns: {sorted(missing)}")

    # Keep sagittal postures visible from side-view (~90 deg)
    frame = frame[frame["upperbody_label"].isin(LABEL_MAP)].reset_index(drop=True)
    dz_bias = compute_head_z_bias(frame)

    views = [project_multiposture_sideview(frame, dz_bias, yaw_deg=yw) for yw in yaw_angles]
    labels = frame["upperbody_label"].map(LABEL_MAP).to_numpy()
    subjects = frame["subject"].to_numpy()
    return views, labels, subjects, dz_bias


def build_model() -> VotingClassifier:
    """Lightweight soft-voting ensemble (< 600 KB, fast on Raspberry Pi)."""
    return VotingClassifier(
        estimators=[
            (
                "lr",
                make_pipeline(
                    StandardScaler(),
                    LogisticRegression(
                        C=1.0,
                        max_iter=2000,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ),
            (
                "svc",
                make_pipeline(
                    StandardScaler(),
                    SVC(
                        C=2.0,
                        gamma="scale",
                        probability=True,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ),
            (
                "hgb",
                HistGradientBoostingClassifier(
                    learning_rate=0.05,
                    max_iter=180,
                    max_leaf_nodes=15,
                    min_samples_leaf=20,
                    l2_regularization=2.0,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ],
        voting="soft",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "csv",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parent / "data" / "multiposture.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent / "models" / "posture_classifier.joblib",
    )
    args = parser.parse_args()

    views, labels, subjects, dz_bias = load_sideview_dataset(
        args.csv, yaw_angles=TRAIN_YAW_ANGLES_DEG
    )
    # Index of 0.0-deg canonical side view for clean test evaluation
    clean_idx = TRAIN_YAW_ANGLES_DEG.index(0.0)
    features_clean = views[clean_idx]

    logo = LeaveOneGroupOut()
    predictions = np.empty(len(labels), dtype=object)
    fold_scores = []

    for train_index, test_index in logo.split(features_clean, labels, subjects):
        X_train = np.vstack([v[train_index] for v in views])
        y_train = np.concatenate([labels[train_index] for _ in views])

        model = build_model()
        model.fit(X_train, y_train)
        fold_predictions = model.predict(features_clean[test_index])
        predictions[test_index] = fold_predictions

        fold_scores.append(
            f1_score(labels[test_index], fold_predictions, labels=list(CLASSES), average="macro", zero_division=0)
        )

    print(f"Dataset: {args.csv.name} ({len(labels)} sagittal frames, {len(np.unique(subjects))} subjects)")
    print(f"MediaPipe head Z-bias calibrated: {dz_bias:.4f}")
    print(f"Leave-one-subject-out {len(np.unique(subjects))}-fold evaluation")
    print("Overall Accuracy:", round(float(accuracy_score(labels, predictions)), 4))
    print("Overall Macro F1:", round(float(f1_score(labels, predictions, average='macro')), 4))
    print("Mean Fold Macro F1:", round(float(np.mean(fold_scores)), 4))
    print(classification_report(labels, predictions, labels=list(CLASSES), zero_division=0))
    print("Confusion matrix (rows=true, columns=predicted)")
    print(confusion_matrix(labels, predictions, labels=list(CLASSES)))

    X_all = np.vstack(views)
    y_all = np.concatenate([labels for _ in views])
    final_model = build_model()
    final_model.fit(X_all, y_all)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": final_model,
            "feature_mode": FEATURE_MODE,
            "feature_names": FEATURE_NAMES,
            "classes": list(CLASSES),
        },
        args.output,
        compress=3,
    )
    size_kb = args.output.stat().st_size / 1024.0
    print(f"Saved classifier to {args.output} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
