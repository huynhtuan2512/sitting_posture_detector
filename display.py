"""Vẽ overlay nhiều người lên frame (giao diện web nằm ở templates/ và static/)."""
from __future__ import annotations

from typing import List, Union

import cv2
import numpy as np

import config
from alert import COLOR_BAD, COLOR_GOOD, COLOR_NEUTRAL, AlertState
from detector import SKELETON, Person, PostureResult

# cv2.putText không hỗ trợ tiếng Việt có dấu -> overlay dùng nhãn tiếng Anh
OVERLAY_LABELS = {
    config.STATUS_GOOD: "GOOD",
    config.STATUS_SLOUCH: "SLOUCH!",
    config.STATUS_LEAN: "LEAN!",
    config.STATUS_HEAD_DOWN: "HEAD DOWN!",
    config.STATUS_NO_PERSON: "NO PERSON",
    config.STATUS_UNKNOWN: "UNKNOWN",
}
BANNER_LABELS = {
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


def _status_color(status: str) -> tuple:
    if status in config.BAD_STATUSES:
        return COLOR_BAD
    if status == config.STATUS_GOOD:
        return COLOR_GOOD
    return COLOR_NEUTRAL


def draw_overlay(
    frame: np.ndarray,
    persons: List[Person],
    postures: Union[List[PostureResult], PostureResult],
    alert: AlertState,
    fps: float,
) -> np.ndarray:
    """Vẽ khung xương, nhãn và góc cho tất cả mọi người trong frame."""
    h, w = frame.shape[:2]
    if isinstance(postures, PostureResult):
        posture_list = [postures] if persons else []
    else:
        posture_list = list(postures)

    for person, posture in zip(persons, posture_list):
        p_color = _status_color(posture.status)
        kp = person.keypoints
        x1, y1, x2, y2 = person.box
        cv2.rectangle(frame, _pt((x1, y1)), _pt((x2, y2)), p_color, 2)

        for a, b in SKELETON:
            if kp[a, 2] >= config.KPT_CONF_THRESHOLD and kp[b, 2] >= config.KPT_CONF_THRESHOLD:
                cv2.line(frame, _pt(kp[a]), _pt(kp[b]), p_color, 2, cv2.LINE_AA)
        for i in range(17):
            if kp[i, 2] >= config.KPT_CONF_THRESHOLD:
                cv2.circle(frame, _pt(kp[i]), 4, (0, 255, 255), -1, cv2.LINE_AA)

        # Nhãn ID + trạng thái ngay phía trên bounding box của từng người
        tag = f"#{posture.track_id} {OVERLAY_LABELS.get(posture.status, posture.status)}"
        (tw, th), _ = cv2.getTextSize(tag, FONT, 0.55, 2)
        tag_x = max(0, min(int(x1), w - tw - 10))
        tag_y = max(th + 42, int(y1))
        cv2.rectangle(frame, (tag_x, tag_y - th - 8), (tag_x + tw + 10, tag_y), p_color, -1)
        cv2.putText(frame, tag, (tag_x + 5, tag_y - 4), FONT, 0.55, (255, 255, 255), 2, cv2.LINE_AA)

        lm = posture.landmarks
        if lm:
            ear, sho, hip = lm["ear"], lm["shoulder"], lm["hip"]
            cv2.line(frame, _pt(ear), _pt(sho), (255, 200, 0), 3, cv2.LINE_AA)
            cv2.line(frame, _pt(sho), _pt(hip), (255, 200, 0), 3, cv2.LINE_AA)
            tx, ty = int(sho[0]) + 10, int(sho[1])
            for text in (
                f"ESH {posture.esh_angle:.0f}d",
                f"Nck {posture.neck_angle:.0f}d",
                f"Trk {posture.trunk_angle:.0f}d",
            ):
                cv2.putText(
                    frame,
                    text,
                    (min(tx, w - 110), max(ty, 52)),
                    FONT,
                    0.45,
                    (255, 255, 255),
                    1,
                    cv2.LINE_AA,
                )
                ty += 16

    # Banner trạng thái tổng hợp phía trên
    n_people = len(persons)
    n_bad = sum(1 for p in posture_list if p.status in config.BAD_STATUSES)
    if n_people == 0:
        label = BANNER_LABELS[config.STATUS_NO_PERSON]
    elif n_people == 1:
        label = BANNER_LABELS.get(alert.status, alert.status)
    elif n_bad > 0:
        label = f"{n_people} PEOPLE | {n_bad} BAD ({OVERLAY_LABELS.get(alert.status, alert.status)})"
    else:
        label = f"{n_people} PEOPLE | ALL GOOD"

    if alert.is_alert:
        label += f" ({alert.bad_seconds:.0f}s)"

    cv2.rectangle(frame, (0, 0), (w, 36), alert.color, -1)
    cv2.putText(frame, label, (10, 26), FONT, 0.72, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(frame, f"FPS {fps:.1f}", (10, h - 10), FONT, 0.55, (255, 255, 255), 1, cv2.LINE_AA)

    if alert.is_alert:  # viền đỏ cảnh báo
        cv2.rectangle(frame, (0, 0), (w - 1, h - 1), alert.color, 6)
    return frame
