"""Benchmark side-view posture classifiers vs original ONNX angle rules."""
from __future__ import annotations

from pathlib import Path
import warnings

import cv2
import numpy as np
from sklearn.ensemble import (
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
    VotingClassifier,
)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

import config
from detector import L_EAR, L_HIP, L_SHOULDER, NOSE, PoseDetector, R_EAR, R_HIP, R_SHOULDER
from train_posture_classifier import (
    TRAIN_YAW_ANGLES_DEG,
    extract_sideview_features,
    load_sideview_dataset,
)

warnings.filterwarnings("ignore")

CSV_PATH = Path(__file__).resolve().parent / "data" / "multiposture.csv"
EVAL_DIR = Path(__file__).resolve().parent / "data" / "sideview_eval"


def onnx_rule_predict(features: np.ndarray) -> np.ndarray:
    """Original ONNX geometric rule baseline mapped to GOOD / SLOUCH / LEAN."""
    preds = []
    for row in features:
        esh = row[2]
        abs_trunk = row[3]
        abs_neck = row[4]
        if esh < config.SLOUCH_ESH_MIN_DEG or abs_neck > config.NECK_FORWARD_MAX_DEG:
            preds.append("SLOUCH")
        elif abs_trunk > config.TRUNK_LEAN_MAX_DEG:
            preds.append("LEAN")
        else:
            preds.append("GOOD")
    return np.asarray(preds, dtype=object)


def load_real_eval() -> tuple[np.ndarray, np.ndarray, list[str]]:
    if not EVAL_DIR.exists():
        return np.empty((0, 11)), np.empty(0, dtype=object), []
    det = PoseDetector()
    det.posture_classifier = None
    X_real, y_real, names = [], [], []
    for img_path in sorted(EVAL_DIR.glob("*.jpg")):
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        people = det.detect(img)
        if not people:
            continue
        k = people[0].keypoints
        l_c = min(k[L_EAR, 2], k[L_SHOULDER, 2], k[L_HIP, 2])
        r_c = min(k[R_EAR, 2], k[R_SHOULDER, 2], k[R_HIP, 2])
        if l_c >= r_c:
            ear, sho, hip = k[L_EAR, :2], k[L_SHOULDER, :2], k[L_HIP, :2]
        else:
            ear, sho, hip = k[R_EAR, :2], k[R_SHOULDER, :2], k[R_HIP, :2]
        X_real.append(extract_sideview_features(k[NOSE, :2], ear, sho, hip))
        if img_path.name.startswith("straight"):
            y_real.append("GOOD")
        elif img_path.name.startswith("recline"):
            y_real.append("LEAN")
        else:
            y_real.append("SLOUCH")
        names.append(img_path.name)
    return np.asarray(X_real, dtype=float), np.asarray(y_real, dtype=object), names


def main() -> None:
    views, labels, groups, _ = load_sideview_dataset(
        CSV_PATH, yaw_angles=TRAIN_YAW_ANGLES_DEG
    )
    clean_idx = TRAIN_YAW_ANGLES_DEG.index(0.0)
    X_clean = views[clean_idx]
    X_real, y_real, _ = load_real_eval()

    rule_preds = onnx_rule_predict(X_clean)
    rule_line = (
        f"{'onnx_rules_baseline':24s} | LOSO acc={accuracy_score(labels, rule_preds):.4f} "
        f"macro_f1={f1_score(labels, rule_preds, average='macro'):.4f}"
    )
    if len(y_real):
        rule_real = onnx_rule_predict(X_real)
        rule_line += f" | real_sideview={int((y_real == rule_real).sum())}/{len(y_real)} ({accuracy_score(y_real, rule_real):.4f})"
    print(rule_line)

    models = {
        "logistic_regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(C=1.0, max_iter=2000, class_weight="balanced", random_state=42),
        ),
        "svc_rbf": make_pipeline(
            StandardScaler(),
            SVC(C=2.0, gamma="scale", probability=True, class_weight="balanced", random_state=42),
        ),
        "mlp_32_16": make_pipeline(
            StandardScaler(),
            MLPClassifier(hidden_layer_sizes=(32, 16), alpha=1e-2, max_iter=500, random_state=42),
        ),
        "random_forest_150": RandomForestClassifier(
            n_estimators=150, max_depth=10, min_samples_leaf=4, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "extra_trees_150": ExtraTreesClassifier(
            n_estimators=150, max_depth=12, min_samples_leaf=4, class_weight="balanced", random_state=42, n_jobs=-1
        ),
        "hist_gb": HistGradientBoostingClassifier(
            learning_rate=0.05, max_iter=180, max_leaf_nodes=15, min_samples_leaf=20, l2_regularization=2.0, class_weight="balanced", random_state=42
        ),
        "soft_voting_lr_svc_hgb": VotingClassifier(
            estimators=[
                ("lr", make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000, class_weight="balanced", random_state=42))),
                ("svc", make_pipeline(StandardScaler(), SVC(C=2.0, gamma="scale", probability=True, class_weight="balanced", random_state=42))),
                ("hgb", HistGradientBoostingClassifier(learning_rate=0.05, max_iter=180, max_leaf_nodes=15, min_samples_leaf=20, l2_regularization=2.0, class_weight="balanced", random_state=42)),
            ],
            voting="soft",
        ),
    }

    logo = LeaveOneGroupOut()
    for name, model in models.items():
        predictions = np.empty(len(labels), dtype=object)
        for train_index, test_index in logo.split(X_clean, labels, groups):
            X_tr = np.vstack([v[train_index] for v in views])
            y_tr = np.concatenate([labels[train_index] for _ in views])
            model.fit(X_tr, y_tr)
            predictions[test_index] = model.predict(X_clean[test_index])
        line = (
            f"{name:24s} | LOSO acc={accuracy_score(labels, predictions):.4f} "
            f"macro_f1={f1_score(labels, predictions, average='macro'):.4f}"
        )
        if len(y_real):
            model.fit(np.vstack(views), np.concatenate([labels for _ in views]))
            real_preds = model.predict(X_real)
            line += f" | real_sideview={int((y_real == real_preds).sum())}/{len(y_real)} ({accuracy_score(y_real, real_preds):.4f})"
        print(line)


if __name__ == "__main__":
    main()
