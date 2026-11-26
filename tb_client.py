"""Gửi telemetry lên ThingsBoard Cloud qua HTTP (chỉ dùng thư viện chuẩn).

Token đọc từ biến môi trường / file .env (không commit). Xem .env.example.

Dashboard "Sitting Posture Monitor" dùng bộ key:
  posture_index, posture_state, sitting_duration, back_angle, neck_angle,
  distance_cm, slouch_count, daily_score  (telemetry) và camera_url (attribute).
PostureMetrics ánh xạ /api/status sang bộ key đó. distance_cm KHÔNG được gửi
(hệ thống không đo khoảng cách màn hình).
"""
import json
import logging
import os
import time
import urllib.request
from collections import deque
from pathlib import Path

log = logging.getLogger(__name__)

WINDOW_SEC = 300          # posture_index = % thời gian đúng tư thế trong 5 phút gần nhất
ABSENT_RESET_SEC = 60     # vắng mặt quá lâu thì tính lại thời gian ngồi liên tục
SLOUCH_MIN_SEC = 3.0      # gù liên tục >= n giây mới tính 1 lần slouch_count (lọc nhiễu nhận diện)


def dashboard_url() -> str:
    """URL dashboard ThingsBoard cho nút trên web UI (chỉ nhận https://, rỗng nếu chưa cấu hình)."""
    load_env()
    url = os.environ.get("TB_DASHBOARD_URL", "").strip()
    return url if url.startswith("https://") else ""


def load_env() -> None:
    f = Path(__file__).resolve().parent / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


class PostureMetrics:
    """Tính các chỉ số tích lũy từ chuỗi trạng thái (gọi observe() mỗi ~1 giây)."""

    def __init__(self) -> None:
        self._last_t = None
        self._last_status = None
        self._day = time.strftime("%Y-%m-%d")
        self._window = deque()                 # (t, dt, is_good) khi có người
        self._present_s = self._good_s = 0.0   # trong ngày
        self._sit_s = 0.0                      # ngồi liên tục
        self._absent_s = 0.0
        self.slouch_count = 0
        self._slouch_since = None
        self._slouch_counted = False

    def observe(self, s: dict, now: float = None) -> None:
        now = time.time() if now is None else now
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        if day != self._day:                   # sang ngày mới -> reset
            self._day, self.slouch_count = day, 0
            self._present_s = self._good_s = 0.0
        dt = 0.0 if self._last_t is None else min(now - self._last_t, 5.0)
        self._last_t = now

        status, present = s.get("status"), bool(s.get("person_detected"))
        if status == "SLOUCH":
            if self._slouch_since is None:
                self._slouch_since, self._slouch_counted = now, False
            if not self._slouch_counted and now - self._slouch_since >= SLOUCH_MIN_SEC:
                self.slouch_count += 1
                self._slouch_counted = True
        else:
            self._slouch_since = None
        self._last_status = status

        if present:
            self._absent_s = 0.0
            self._sit_s += dt
            if status != "UNKNOWN":            # thiếu keypoint -> không đánh giá được, không tính điểm
                self._present_s += dt
                good = status == "GOOD"
                self._good_s += dt if good else 0.0
                self._window.append((now, dt, good))
        else:
            self._absent_s += dt
            if self._absent_s >= ABSENT_RESET_SEC:
                self._sit_s = 0.0
        while self._window and now - self._window[0][0] > WINDOW_SEC:
            self._window.popleft()

    def telemetry(self, s: dict) -> dict:
        tot = sum(d for _, d, _ in self._window)
        good = sum(d for _, d, g in self._window if g)
        out = {
            "posture_state": s.get("status"),
            "posture_index": round(100 * good / tot) if tot > 0 else None,
            "sitting_duration": round(self._sit_s / 60, 1),
            "slouch_count": self.slouch_count,
            "daily_score": (round(100 * self._good_s / self._present_s)
                            if self._present_s > 0 else None),
            "neck_angle": s.get("neck_angle"),
            "back_angle": (90 + s["trunk_angle"]) if s.get("trunk_angle") is not None else None,
            # thêm cho dashboard/alarm của nhóm:
            "alert": s.get("alert"),
            "person_detected": s.get("person_detected"),
            "esh_angle": s.get("esh_angle"),
            "trunk_angle": s.get("trunk_angle"),
            "bad_seconds": s.get("bad_seconds"),
        }
        return {k: (round(v, 1) if isinstance(v, float) else v)
                for k, v in out.items() if v is not None}


class ThingsBoardClient:
    def __init__(self) -> None:
        load_env()
        self.host = os.environ.get("TB_HOST", "thingsboard.cloud")
        self.token = os.environ.get("TB_ACCESS_TOKEN", "")
        self.camera_url = os.environ.get("TB_CAMERA_URL", "")
        self.metrics = PostureMetrics()

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    def _post(self, path: str, payload: dict, timeout: float = 5.0) -> bool:
        req = urllib.request.Request(
            f"https://{self.host}/api/v1/{self.token}/{path}",
            data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status == 200
        except Exception as e:  # noqa: BLE001
            log.warning("Gửi ThingsBoard (%s) lỗi: %s", path, e)
            return False

    def observe(self, status: dict) -> None:
        """Gọi mỗi giây để cập nhật chỉ số tích lũy (không gửi mạng)."""
        self.metrics.observe(status)

    def send(self, status: dict) -> bool:
        """Gửi telemetry theo hợp đồng của dashboard. Trả True nếu thành công."""
        if not self.enabled:
            return False
        return self._post("telemetry", self.metrics.telemetry(status))

    def send_offline(self) -> bool:
        """Báo thiết bị ngoại tuyến (app dừng / camera treo) để dashboard không giữ trạng thái cũ."""
        if not self.enabled:
            return False
        return self._post("telemetry", {"posture_state": "OFFLINE", "person_detected": False})

    def send_attributes(self) -> bool:
        """Gửi camera_url (nếu đặt TB_CAMERA_URL trong .env)."""
        if not (self.enabled and self.camera_url):
            return False
        return self._post("attributes", {"camera_url": self.camera_url})

    def send_snapshot(self, snap: dict) -> bool:
        """Gửi ảnh chụp sai tư thế (Base64 Data URL) lên telemetry của ThingsBoard."""
        if not self.enabled or not snap.get("tb_image"):
            return False
        payload = {
            "snapshot_image": snap["tb_image"],
            "snapshot_status": snap.get("status"),
            "snapshot_time": snap.get("captured_at"),
            "snapshot_esh": snap.get("esh_angle"),
            "snapshot_neck": snap.get("neck_angle"),
            "snapshot_trunk": snap.get("trunk_angle"),
        }
        clean = {k: v for k, v in payload.items() if v is not None}
        return self._post("telemetry", clean, timeout=10.0)
