"""PoseDetector: YOLOv8n-pose (ONNX) + tính toán góc tư thế Tai - Vai - Hông."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import onnxruntime as ort
import joblib

import config

log = logging.getLogger(__name__)

# Chỉ số keypoint COCO-17
NOSE, L_EAR, R_EAR = 0, 3, 4
L_SHOULDER, R_SHOULDER = 5, 6
L_HIP, R_HIP = 11, 12

SKELETON: List[Tuple[int, int]] = [
    (0, 1), (0, 2), (1, 3), (2, 4), (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
    (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
]


@dataclass
class Person:
    box: Tuple[float, float, float, float]  # x1, y1, x2, y2 (toạ độ ảnh gốc)
    score: float
    keypoints: np.ndarray                   # (17, 3): x, y, conf
    track_id: int = 1


@dataclass
class PostureResult:
    status: str = config.STATUS_NO_PERSON
    side: Optional[str] = None              # "left" | "right"
    neck_angle: Optional[float] = None      # vai->tai lệch phương thẳng đứng
    trunk_angle: Optional[float] = None     # hông->vai lệch phương thẳng đứng
    esh_angle: Optional[float] = None       # góc Tai-Vai-Hông tại vai
    shoulder_tilt: Optional[float] = None   # độ lệch đường vai so với ngang (nhìn chính diện)
    landmarks: Optional[Dict[str, Tuple[float, float]]] = None  # ear/shoulder/hip để vẽ
    track_id: int = 1


def _box_iou(a: Tuple[float, float, float, float],
             b: Tuple[float, float, float, float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(area_a + area_b - inter, 1e-6)


# ------------------------------ Hình học ------------------------------
def angle_from_vertical(p_low: np.ndarray, p_high: np.ndarray) -> float:
    """Góc (0..180°) giữa vector p_low->p_high và phương thẳng đứng hướng lên (ảnh: y xuống)."""
    vx, vy = p_high[0] - p_low[0], p_high[1] - p_low[1]
    return math.degrees(math.atan2(abs(vx), -vy))


def angle_at(vertex: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """Góc tại `vertex` giữa hai tia vertex->a và vertex->b (độ)."""
    va, vb = a - vertex, b - vertex
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom < 1e-6:
        return 180.0
    cos = float(np.clip(np.dot(va, vb) / denom, -1.0, 1.0))
    return math.degrees(math.acos(cos))


class PoseDetector:
    def __init__(self, model_path: Path = config.MODEL_PATH) -> None:
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Không tìm thấy model: {model_path}. Xem README để export yolov8n-pose.onnx."
            )
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = config.ORT_NUM_THREADS
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(model_path), sess_options=opts, providers=config.ORT_PROVIDERS
        )
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        h, w = inp.shape[2], inp.shape[3]
        self.input_h = h if isinstance(h, int) else config.MODEL_INPUT_SIZE
        self.input_w = w if isinstance(w, int) else config.MODEL_INPUT_SIZE
        self._ema: Dict[str, float] = {}
        self._ema_by_id: Dict[int, Dict[str, float]] = {}
        self._tracks: Dict[int, Tuple[Tuple[float, float, float, float], int]] = {}
        self._next_track_id = 1
        self._frame_idx = 0
        self.posture_classifier = None
        classifier_path = config.POSTURE_MODEL_PATH
        if classifier_path.exists():
            try:
                payload = joblib.load(classifier_path)
                self.posture_classifier = payload
                log.info("Loaded posture classifier: %s", classifier_path.name)
            except Exception as exc:
                log.warning("Could not load posture classifier %s: %s", classifier_path.name, exc)
        log.info("Loaded %s, input %dx%d", model_path.name, self.input_w, self.input_h)

    # ------------------------- Tiền xử lý -------------------------------
    def preprocess(self, frame_bgr: np.ndarray):
        """Letterbox giữ tỉ lệ -> blob NCHW RGB float32 [0,1]."""
        h, w = frame_bgr.shape[:2]
        r = min(self.input_h / h, self.input_w / w)
        new_w, new_h = int(round(w * r)), int(round(h * r))
        resized = cv2.resize(frame_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        dw, dh = (self.input_w - new_w) / 2, (self.input_h - new_h) / 2
        top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
        left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
        padded = cv2.copyMakeBorder(
            resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        blob = cv2.dnn.blobFromImage(
            padded, 1 / 255.0, (self.input_w, self.input_h), swapRB=True, crop=False
        )
        return blob, r, (left, top)

    # ------------------------- Hậu xử lý --------------------------------
    def postprocess(self, output: np.ndarray, ratio: float, pad: Tuple[int, int],
                    orig_shape: Tuple[int, int]) -> List[Person]:
        pred = output[0]
        if pred.shape[0] < pred.shape[1]:   # (56, N) -> (N, 56)
            pred = pred.T
        pred = pred[pred[:, 4] >= config.CONF_THRESHOLD]
        if pred.size == 0:
            return []

        cx, cy, bw, bh = pred[:, 0], pred[:, 1], pred[:, 2], pred[:, 3]
        boxes_xywh = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], axis=1)
        keep = cv2.dnn.NMSBoxes(
            boxes_xywh.tolist(), pred[:, 4].tolist(),
            config.CONF_THRESHOLD, config.NMS_IOU_THRESHOLD,
        )
        if len(keep) == 0:
            return []
        keep = np.array(keep).flatten()

        oh, ow = orig_shape
        left, top = pad
        people: List[Person] = []
        for i in keep:
            x1 = np.clip((boxes_xywh[i, 0] - left) / ratio, 0, ow - 1)
            y1 = np.clip((boxes_xywh[i, 1] - top) / ratio, 0, oh - 1)
            x2 = np.clip((boxes_xywh[i, 0] + boxes_xywh[i, 2] - left) / ratio, 0, ow - 1)
            y2 = np.clip((boxes_xywh[i, 1] + boxes_xywh[i, 3] - top) / ratio, 0, oh - 1)
            kpts = pred[i, 5:5 + 51].reshape(17, 3).copy()
            kpts[:, 0] = np.clip((kpts[:, 0] - left) / ratio, 0, ow - 1)
            kpts[:, 1] = np.clip((kpts[:, 1] - top) / ratio, 0, oh - 1)
            people.append(Person((x1, y1, x2, y2), float(pred[i, 4]), kpts))
        # Người có box lớn nhất (gần camera nhất) đứng đầu
        people.sort(key=lambda p: (p.box[2] - p.box[0]) * (p.box[3] - p.box[1]), reverse=True)
        if config.MAX_PERSONS > 0:
            people = people[:config.MAX_PERSONS]
        return people

    def detect(self, frame_bgr: np.ndarray) -> List[Person]:
        blob, ratio, pad = self.preprocess(frame_bgr)
        output = self.session.run(None, {self.input_name: blob})[0]
        return self.postprocess(output, ratio, pad, frame_bgr.shape[:2])

    # ------------------------- Tư thế -----------------------------------
    def _smooth(self, key: str, value: float, track_id: Optional[int] = None) -> float:
        store = self._ema if track_id is None else self._ema_by_id.setdefault(track_id, {})
        prev = store.get(key)
        a = config.ANGLE_EMA_ALPHA
        store[key] = value if prev is None else a * value + (1 - a) * prev
        return store[key]

    def _assign_tracks(self, persons: List[Person]) -> None:
        """Gán track_id ổn định theo IoU bounding box giữa các frame."""
        self._frame_idx += 1
        if not persons:
            # Xóa dần track cũ nếu không còn ai quá lâu
            stale = [tid for tid, (_, last) in self._tracks.items() if self._frame_idx - last > 30]
            for tid in stale:
                self._tracks.pop(tid, None)
                self._ema_by_id.pop(tid, None)
            return

        used_tracks = set()
        for person in persons:
            best_tid, best_iou = None, 0.25
            for tid, (prev_box, _) in self._tracks.items():
                if tid in used_tracks:
                    continue
                iou = _box_iou(person.box, prev_box)
                if iou > best_iou:
                    best_iou, best_tid = iou, tid
            if best_tid is None:
                best_tid = self._next_track_id
                self._next_track_id += 1
            person.track_id = best_tid
            used_tracks.add(best_tid)
            self._tracks[best_tid] = (person.box, self._frame_idx)

        # Dọn các track không còn xuất hiện sau 30 frame
        stale = [tid for tid, (_, last) in self._tracks.items() if self._frame_idx - last > 30]
        for tid in stale:
            self._tracks.pop(tid, None)
            self._ema_by_id.pop(tid, None)

    def _extract_sideview_features(
        self, kpts: np.ndarray, best_side: str
    ) -> np.ndarray:
        """Trích 11 đặc trưng góc nhìn ngang bất biến hướng từ 4 khớp thân trên."""
        ear_i, sho_i, hip_i = (
            (L_EAR, L_SHOULDER, L_HIP)
            if best_side == "left"
            else (R_EAR, R_SHOULDER, R_HIP)
        )
        ear = kpts[ear_i, :2].astype(float)
        sho = kpts[sho_i, :2].astype(float)
        hip = kpts[hip_i, :2].astype(float)
        if kpts[NOSE, 2] >= config.KPT_CONF_THRESHOLD:
            nose = kpts[NOSE, :2].astype(float)
        else:
            # Nếu thiếu mũi, ước lượng hướng mặt dựa theo vai/tai hoặc mặc định phải
            dx_hint = float(ear[0] - sho[0])
            nose = np.array([ear[0] + (1.0 if dx_hint >= 0.0 else -1.0), ear[1]], dtype=float)

        dx_face = float(nose[0] - ear[0])
        facing = 1.0 if dx_face >= 0.0 else -1.0

        s_trunk = math.degrees(
            math.atan2((sho[0] - hip[0]) * facing, -(sho[1] - hip[1]))
        )
        s_neck = math.degrees(
            math.atan2((ear[0] - sho[0]) * facing, -(ear[1] - sho[1]))
        )
        esh = angle_at(sho, ear, hip)

        head_len = max(float(np.linalg.norm(nose - ear)), 1e-6)
        nose_drop = float((nose[1] - ear[1]) / head_len)

        t_rad = math.radians(s_trunk)
        n_rad = math.radians(s_neck)

        return np.asarray([[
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
        ]], dtype=float)

    def _classify_posture(self, kpts: np.ndarray, best_side: str) -> Optional[str]:
        if self.posture_classifier is None:
            return None

        feature_mode = self.posture_classifier.get("feature_mode")
        if feature_mode == "sideview_angles_v2":
            features = self._extract_sideview_features(kpts, best_side)
        else:
            # Tương thích ngược với model cũ dùng tọa độ 15 khớp
            joint_indices = (
                NOSE,
                L_EAR, R_EAR,
                L_SHOULDER, R_SHOULDER,
                7, 8,
                9, 10,
                L_HIP, R_HIP,
                13, 14,
                15, 16,
            )
            left_hip = kpts[L_HIP, :2].astype(float)
            right_hip = kpts[R_HIP, :2].astype(float)
            left_shoulder = kpts[L_SHOULDER, :2].astype(float)
            right_shoulder = kpts[R_SHOULDER, :2].astype(float)
            hip = (left_hip + right_hip) / 2.0
            shoulder = (left_shoulder + right_shoulder) / 2.0
            scale = max(float(np.linalg.norm(shoulder - hip)), 1e-6)

            normalized = []
            for joint_index in joint_indices:
                point = kpts[joint_index, :2].astype(float)
                normalized.extend(((point - hip) / scale).tolist())
            features = np.asarray([normalized], dtype=float)

        try:
            model = self.posture_classifier["model"]
            probabilities = model.predict_proba(features)[0]
            index = int(np.argmax(probabilities))
            if float(probabilities[index]) < config.POSTURE_MODEL_CONF_THRESHOLD:
                return None
            classes = model.classes_
            predicted = str(classes[index])
            if predicted == "GOOD":
                return config.STATUS_GOOD
            if predicted == "SLOUCH":
                return config.STATUS_SLOUCH
            if predicted == "LEAN":
                return config.STATUS_LEAN
        except Exception as exc:
            log.warning("Posture classifier prediction failed: %s", exc)
        return None

    def analyze(self, kpts: Optional[np.ndarray], track_id: Optional[int] = None) -> PostureResult:
        """Tính góc và phân loại tư thế từ 17 keypoints của một người."""
        tid = 1 if track_id is None else track_id
        if kpts is None:
            if track_id is None:
                self._ema.clear()
            else:
                self._ema_by_id.pop(track_id, None)
            return PostureResult(status=config.STATUS_NO_PERSON, track_id=tid)

        thr = config.KPT_CONF_THRESHOLD
        sides = {"left": (L_EAR, L_SHOULDER, L_HIP), "right": (R_EAR, R_SHOULDER, R_HIP)}
        best_side, best_conf = None, 0.0
        for name, idx in sides.items():
            conf = float(min(kpts[i, 2] for i in idx))
            if conf > best_conf:
                best_side, best_conf = name, conf
        if best_side is None or best_conf < thr:
            if track_id is None:
                self._ema.clear()
            else:
                self._ema_by_id.pop(track_id, None)
            return PostureResult(status=config.STATUS_UNKNOWN, track_id=tid)

        ear_i, sho_i, hip_i = sides[best_side]
        ear, sho, hip = (kpts[i, :2].astype(float) for i in (ear_i, sho_i, hip_i))

        neck = self._smooth("neck", angle_from_vertical(sho, ear), track_id)
        trunk = self._smooth("trunk", angle_from_vertical(hip, sho), track_id)
        esh = self._smooth("esh", angle_at(sho, ear, hip), track_id)

        # Độ nghiêng vai: chỉ tin cậy khi nhìn tương đối chính diện
        tilt = None
        if kpts[L_SHOULDER, 2] >= thr and kpts[R_SHOULDER, 2] >= thr:
            d = kpts[R_SHOULDER, :2] - kpts[L_SHOULDER, :2]
            torso = float(np.linalg.norm(sho - hip))
            if torso > 1 and abs(d[0]) > 0.5 * torso:
                t = abs(math.degrees(math.atan2(d[1], d[0])))
                tilt = self._smooth("tilt", t if t <= 90 else 180 - t, track_id)

        classified = self._classify_posture(kpts, best_side)
        if neck > config.NECK_FORWARD_MAX_DEG and (
                classified != config.STATUS_SLOUCH or trunk < config.TRUNK_LEAN_MAX_DEG):
            status = config.STATUS_HEAD_DOWN
        elif classified is not None:
            status = classified
        elif esh < config.SLOUCH_ESH_MIN_DEG:
            status = config.STATUS_SLOUCH
        elif trunk > config.TRUNK_LEAN_MAX_DEG or (
                tilt is not None and tilt > config.SHOULDER_TILT_MAX_DEG):
            status = config.STATUS_LEAN
        else:
            status = config.STATUS_GOOD

        return PostureResult(
            status=status, side=best_side, neck_angle=neck, trunk_angle=trunk,
            esh_angle=esh, shoulder_tilt=tilt,
            landmarks={"ear": tuple(ear), "shoulder": tuple(sho), "hip": tuple(hip)},
            track_id=tid,
        )

    def analyze_all(self, persons: List[Person]) -> List[PostureResult]:
        """Gán track_id và phân tích tư thế cho tất cả mọi người trong khung hình."""
        self._assign_tracks(persons)
        if not persons:
            return []
        return [self.analyze(p.keypoints, track_id=p.track_id) for p in persons]
