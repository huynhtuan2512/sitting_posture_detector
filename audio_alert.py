"""Phát MP3 nhắc nhở tư thế qua loa (MAX98357A/I2S, jack 3.5mm hoặc HDMI).

SLOUCH -> slouch.mp3, LEAN -> lean.mp3, HEAD_DOWN -> head_down.mp3.
Chỉ phát khi tư thế sai kéo dài >= AUDIO_BAD_DELAY_SEC, rồi nhắc lại mỗi AUDIO_REPEAT_SEC.
Tự chọn trình phát có sẵn: mpg123 -> ffplay -> mpv. Đổi thiết bị ALSA bằng AUDIO_DEVICE.
"""
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import List, Optional

import config

log = logging.getLogger(__name__)


class AudioAlertPlayer:
    STATUS_AUDIO = {
        "SLOUCH": "slouch.mp3",
        "LEAN": "lean.mp3",
        "HEAD_DOWN": "head_down.mp3",
    }

    def __init__(self) -> None:
        self.audio_dir = Path(__file__).resolve().parent
        self.device = os.environ.get("AUDIO_DEVICE", config.AUDIO_DEVICE)  # vd "plughw:2,0"
        self.process: Optional[subprocess.Popen] = None
        self.current_status: Optional[str] = None
        self._last_played = 0.0
        self._warned = False
        self._player = self._find_player()
        if self._player:
            log.info("Audio: dùng %s%s", self._player,
                     f" (thiết bị {self.device})" if self.device else " (thiết bị mặc định)")
        else:
            log.warning("Audio: chưa có trình phát (cài: sudo apt install mpg123) -> không có tiếng")

    def _find_player(self) -> Optional[str]:
        # Có chỉ định thiết bị ALSA: ffplay phát ổn trên MAX98357A, còn mpg123 -a im lặng với MP3 mono 24 kHz.
        order = ("ffplay", "mpg123", "mpv") if self.device else ("mpg123", "ffplay", "mpv")
        for name in order:
            if shutil.which(name):
                return name
        return None

    def _command(self, path: Path) -> List[str]:
        if self._player == "mpg123":
            cmd = ["mpg123", "-q", "-f", str(int(32768 * max(0.0, min(1.0, config.AUDIO_VOLUME))))]
            if self.device:
                cmd += ["-a", self.device]
            return cmd + [str(path)]
        if self._player == "ffplay":
            vol = int(100 * max(0.0, min(1.0, config.AUDIO_VOLUME)))
            return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(vol), str(path)]
        return ["mpv", "--no-video", "--really-quiet"] + (
            [f"--audio-device=alsa/{self.device}"] if self.device else []) + [str(path)]

    def _env(self) -> dict:
        env = dict(os.environ)
        if self._player == "ffplay" and self.device:
            env["SDL_AUDIODRIVER"] = "alsa"
            env["AUDIODEV"] = self.device
        return env

    def _is_playing(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None

    def update(self, status: str, bad_seconds: float = 0.0) -> None:
        """Gọi mỗi frame. Không chặn: chỉ khởi chạy tiến trình phát nền."""
        status = str(status).upper()
        filename = self.STATUS_AUDIO.get(status)

        if status != self.current_status:        # đổi trạng thái -> dừng tiếng cũ
            self.stop()
            self.current_status = status
            self._last_played = 0.0

        if filename is None or self._player is None:
            return
        if bad_seconds < config.AUDIO_BAD_DELAY_SEC or self._is_playing():
            return
        now = time.monotonic()
        if self._last_played and now - self._last_played < config.AUDIO_REPEAT_SEC:
            return

        path = self.audio_dir / filename
        if not path.exists():
            if not self._warned:
                log.warning("Audio: không thấy file %s", path)
                self._warned = True
            return
        try:
            self.process = subprocess.Popen(
                self._command(path), env=self._env(),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._last_played = now
            log.info("Audio: phát %s", filename)
        except Exception as exc:  # noqa: BLE001
            log.error("Audio: lỗi phát %s: %s", filename, exc)

    def close(self) -> None:
        self.stop()
        self.current_status = None
