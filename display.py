"""Vẽ overlay lên frame (giao diện web nằm ở templates/ và static/)."""
from __future__ import annotations

from typing import List

import cv2
import numpy as np

import config
from alert import AlertState
from detector import SKELETON, Person, PostureResult

# cv2.putText không hỗ trợ tiếng Việt có dấu -> overlay dùng nhãn tiếng Anh
OVERLAY_LABELS = {
    config.STATUS_GOOD: "GOOD POSTURE",
    config.STATUS_SLOUCH: "SLOUCHING!",
    config.STATUS_LEAN: "LEANING!",
    config.STATUS_HEAD_DOWN: "HEAD DOWN!",
    config.STATUS_NO_PERSON: "NO PERSON",
    config.STATUS_UNKNOWN: "KEYPOINTS NOT VISIBLE",
}
FONT = cv2.FONT_HERSHEY_SIMPLEX


def _pt(p) -> tuple:
    return int(p[0]), int(p[1])


def draw_overlay(frame: np.ndarray, persons: List[Person], posture: PostureResult,
                 alert: AlertState, fps: float) -> np.ndarray:
    """Vẽ trực tiếp lên `frame` (được sở hữu bởi inference thread) và trả về."""
    h, w = frame.shape[:2]
    color = alert.color

    if persons:
        person = persons[0]
        kp = person.keypoints
        x1, y1, x2, y2 = person.box
        cv2.rectangle(frame, _pt((x1, y1)), _pt((x2, y2)), color, 1)
        for a, b in SKELETON:
            if kp[a, 2] >= config.KPT_CONF_THRESHOLD and kp[b, 2] >= config.KPT_CONF_THRESHOLD:
                cv2.line(frame, _pt(kp[a]), _pt(kp[b]), color, 2, cv2.LINE_AA)
        for i in range(17):
            if kp[i, 2] >= config.KPT_CONF_THRESHOLD:
                cv2.circle(frame, _pt(kp[i]), 4, (0, 255, 255), -1, cv2.LINE_AA)

        lm = posture.landmarks
        if lm:
            ear, sho, hip = lm["ear"], lm["shoulder"], lm["hip"]
            cv2.line(frame, _pt(ear), _pt(sho), (255, 200, 0), 3, cv2.LINE_AA)
            cv2.line(frame, _pt(sho), _pt(hip), (255, 200, 0), 3, cv2.LINE_AA)
            tx, ty = int(sho[0]) + 10, int(sho[1])
            for text in (f"E-S-H {posture.esh_angle:.0f} deg",
                         f"Neck {posture.neck_angle:.0f} deg",
                         f"Trunk {posture.trunk_angle:.0f} deg"):
                cv2.putText(frame, text, (min(tx, w - 170), max(ty, 15)), FONT, 0.5,
                            (255, 255, 255), 1, cv2.LINE_AA)
                ty += 18

    # Banner trạng thái
    label = OVERLAY_LABELS.get(posture.status, posture.status)
    if alert.is_alert:
        label += f" ({alert.bad_seconds:.0f}s)"
    cv2.rectangle(frame, (0, 0), (w, 36), color, -1)
    cv2.putText(frame, label, (10, 26), FONT, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(frame, f"FPS {fps:.1f}", (10, h - 10), FONT, 0.55, (255, 255, 255), 1, cv2.LINE_AA)

    if alert.is_alert:  # viền đỏ cảnh báo
        cv2.rectangle(frame, (0, 0), (w - 1, h - 1), color, 6)
    return frame
