"""Quản lý chụp, lưu trữ xoay vòng và mã hóa ảnh khi phát hiện ngồi sai tư thế."""
from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

import config

log = logging.getLogger(__name__)


class SnapshotManager:
    """Chụp ảnh có kiểm soát tần suất (delay + cooldown) và lưu vòng tròn trên đĩa."""

    def __init__(
        self,
        snapshot_dir: Path = config.SNAPSHOT_DIR,
        max_keep: int = config.SNAPSHOT_MAX_KEEP,
        bad_delay_sec: float = config.SNAPSHOT_BAD_DELAY_SEC,
        cooldown_sec: float = config.SNAPSHOT_COOLDOWN_SEC,
    ) -> None:
        self.snapshot_dir = Path(snapshot_dir)
        self.index_path = self.snapshot_dir / "snapshots.json"
        self.max_keep = max(1, int(max_keep))
        self.bad_delay_sec = float(bad_delay_sec)
        self.cooldown_sec = float(cooldown_sec)

        self._lock = threading.Lock()
        self._last_status: Optional[str] = None
        self._last_capture_mono: Optional[float] = None
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self._records: List[Dict[str, Any]] = self._load_records()

    def _load_records(self) -> List[Dict[str, Any]]:
        if not self.index_path.exists():
            return []
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return []
            valid = [
                item for item in raw
                if isinstance(item, dict)
                and isinstance(item.get("filename"), str)
                and (self.snapshot_dir / item["filename"]).is_file()
            ]
            return valid[: self.max_keep]
        except Exception as exc:  # noqa: BLE001
            log.warning("Không đọc được snapshots.json: %s", exc)
            return []

    def _save_records_locked(self) -> None:
        tmp_path = self.index_path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(self._records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, self.index_path)

    def should_capture(
        self,
        status: str,
        bad_seconds: float,
        now: Optional[float] = None,
    ) -> bool:
        """Trả True nếu đủ điều kiện chụp ảnh mới (đúng ngưỡng trễ + hết cooldown)."""
        if status not in config.BAD_STATUSES:
            self._last_status = None
            return False

        if bad_seconds < self.bad_delay_sec:
            return False

        now = time.monotonic() if now is None else now
        if (
            self._last_status == status
            and self._last_capture_mono is not None
            and (now - self._last_capture_mono) < self.cooldown_sec
        ):
            return False

        self._last_status = status
        self._last_capture_mono = now
        return True

    @staticmethod
    def _encode_tb_data_url(frame_bgr: np.ndarray) -> Optional[str]:
        h, w = frame_bgr.shape[:2]
        target_w = config.SNAPSHOT_TB_WIDTH
        if w > target_w > 0:
            target_h = max(1, int(round(h * (target_w / w))))
            resized = cv2.resize(frame_bgr, (target_w, target_h), interpolation=cv2.INTER_AREA)
        else:
            resized = frame_bgr

        ok, buf = cv2.imencode(
            ".jpg",
            resized,
            [cv2.IMWRITE_JPEG_QUALITY, config.SNAPSHOT_TB_JPEG_QUALITY],
        )
        if not ok:
            return None
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"

    def save(
        self,
        frame_bgr: np.ndarray,
        posture: Any,
        bad_seconds: float = 0.0,
        captured_at: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        """Lưu ảnh JPEG ra đĩa, xoay vòng file cũ và trả về metadata + tb_image."""
        ts = time.time() if captured_at is None else captured_at
        dt = datetime.fromtimestamp(ts)
        ms = int((ts % 1) * 1000)
        status = str(getattr(posture, "status", "UNKNOWN"))
        safe_status = "".join(c for c in status if c.isalnum() or c == "_") or "BAD"
        filename = f"{dt.strftime('%Y%m%d_%H%M%S')}_{ms:03d}_{safe_status}.jpg"
        file_path = self.snapshot_dir / filename

        ok, buf = cv2.imencode(
            ".jpg",
            frame_bgr,
            [cv2.IMWRITE_JPEG_QUALITY, config.JPEG_QUALITY],
        )
        if not ok:
            log.warning("Không mã hóa được ảnh snapshot")
            return None

        file_path.write_bytes(buf.tobytes())
        tb_image = self._encode_tb_data_url(frame_bgr)

        def _round_opt(val: Optional[float]) -> Optional[float]:
            return round(float(val), 1) if val is not None else None

        record: Dict[str, Any] = {
            "filename": filename,
            "url": f"/snapshots/{filename}",
            "status": status,
            "captured_at": dt.strftime("%Y-%m-%d %H:%M:%S"),
            "timestamp": round(ts, 3),
            "bad_seconds": round(float(bad_seconds), 1),
            "esh_angle": _round_opt(getattr(posture, "esh_angle", None)),
            "neck_angle": _round_opt(getattr(posture, "neck_angle", None)),
            "trunk_angle": _round_opt(getattr(posture, "trunk_angle", None)),
        }

        with self._lock:
            self._records.insert(0, record)
            removed = self._records[self.max_keep :]
            self._records = self._records[: self.max_keep]
            self._save_records_locked()

        for old in removed:
            old_path = self.snapshot_dir / old.get("filename", "")
            try:
                if old_path.is_file():
                    old_path.unlink()
            except OSError:
                pass

        log.info("Đã lưu snapshot sai tư thế: %s", filename)
        result = dict(record)
        if tb_image is not None:
            result["tb_image"] = tb_image
        return result

    def list_snapshots(self) -> List[Dict[str, Any]]:
        with self._lock:
            self._records = [
                item for item in self._records
                if (self.snapshot_dir / item["filename"]).is_file()
            ]
            return [dict(item) for item in self._records]

    def get_file_path(self, filename: str) -> Optional[Path]:
        if not filename or Path(filename).name != filename or not filename.endswith(".jpg"):
            return None
        path = self.snapshot_dir / filename
        return path if path.is_file() else None

    def clear(self) -> int:
        with self._lock:
            count = 0
            for path in self.snapshot_dir.glob("*.jpg"):
                try:
                    path.unlink()
                    count += 1
                except OSError:
                    pass
            self._records = []
            self._save_records_locked()
            return count
