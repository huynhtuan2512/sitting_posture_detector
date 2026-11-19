"""Giả lập chuỗi tư thế để thử LED + loa + LCD mà không cần camera.

Chạy trên Pi (dừng app.py trước vì app đang giữ GPIO):  python simulate_alert.py
Mỗi bước giữ đủ lâu để vượt AUDIO_BAD_DELAY_SEC nên loa sẽ phát đúng file.
"""
import logging
import time

import config
from alert import AlertManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("sim")

HOLD_BAD = config.AUDIO_BAD_DELAY_SEC + 7.0   # đủ thời gian trễ + nghe hết câu nhắc
SEQUENCE = [
    (config.STATUS_GOOD, 3.0),
    (config.STATUS_SLOUCH, HOLD_BAD),
    (config.STATUS_GOOD, 2.0),
    (config.STATUS_LEAN, HOLD_BAD),
    (config.STATUS_GOOD, 2.0),
    (config.STATUS_HEAD_DOWN, HOLD_BAD),
    (config.STATUS_NO_PERSON, 3.0),
]

alert = AlertManager()
try:
    for status, hold in SEQUENCE:
        log.info(">>> %s (giữ %.0fs)", status, hold)
        end = time.monotonic() + hold
        while time.monotonic() < end:
            s = alert.update(status)
            time.sleep(0.2)
        log.info("    LED xanh=%s đỏ=%s, bad_seconds=%.1f", s.green_on, s.red_on, s.bad_seconds)
finally:
    alert.close()
    log.info("Xong giả lập.")
