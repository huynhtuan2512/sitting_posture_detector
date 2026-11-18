"""Mock server để dev giao diện web trên PC, KHÔNG cần Raspberry Pi / camera / model.

Chạy:  pip install flask && python mock_server.py   ->  http://localhost:5000
Dùng chung templates/ + static/ với web.py nên UI thấy ở đây = UI chạy thật trên Pi.

Chọn trạng thái giả lập:  /?mock=GOOD | SLOUCH | LEAN | HEAD_DOWN | NO_PERSON | UNKNOWN
                          | STALE (timestamp đứng yên) | OFFLINE (/api/status trả 503)
hoặc mặc định tự xoay vòng mỗi 8 giây.
"""
import math
import os
import time

from flask import Flask, Response, jsonify, render_template, request, send_from_directory

import config
from tb_client import dashboard_url

CYCLE = ["GOOD", "GOOD", "SLOUCH", "GOOD", "LEAN", "HEAD_DOWN", "NO_PERSON", "UNKNOWN"]
BAD = {"SLOUCH", "LEAN", "HEAD_DOWN"}
ANGLES = {  # esh, neck, trunk
    "GOOD": (165, 12, 5), "SLOUCH": (128, 20, 8), "LEAN": (160, 10, 24),
    "HEAD_DOWN": (150, 42, 6),
}
AUDIO_FILES = {"slouch.mp3", "lean.mp3", "head_down.mp3"}

app = Flask(__name__)
_t0 = time.monotonic()
_forced = {"status": None}


def _current_status() -> str:
    if _forced["status"]:
        return _forced["status"]
    return CYCLE[int((time.monotonic() - _t0) // 8) % len(CYCLE)]


@app.get("/")
def index():
    forced = request.args.get("mock", "").upper()
    _forced["status"] = forced if forced in set(CYCLE) | {"STALE", "OFFLINE"} else None
    return render_template("index.html", tb_dashboard_url=dashboard_url())


_STALE_TS = time.time()


@app.get("/api/status")
def api_status():
    if _forced["status"] == "OFFLINE":           # giả lập mất kết nối
        return {"error": "offline (mock)"}, 503
    stale = _forced["status"] == "STALE"         # giả lập luồng nhận diện bị kẹt
    status = CYCLE[int((time.monotonic() - _t0) // 8) % len(CYCLE)] if stale else _current_status()
    elapsed = (time.monotonic() - _t0) % 8
    seen = status not in ("NO_PERSON",)
    esh, neck, trunk = ANGLES.get(status, (None, None, None))
    if esh is not None:  # rung nhẹ cho giống số liệu thật
        w = math.sin(time.monotonic() * 2)
        esh, neck, trunk = esh + w * 2, neck + w, trunk + w
    alert = status in BAD  # giống alert.py: sai tư thế là cảnh báo ngay
    resp = jsonify({
        "status": status, "alert": alert, "person_detected": seen,
        "neck_angle": neck, "trunk_angle": trunk, "esh_angle": esh,
        "shoulder_tilt": None, "side": "left" if seen else None,
        "bad_seconds": round(elapsed, 1) if status in BAD else 0.0,
        "fps": 14.2, "inference_ms": 61.0,
        "led": {"green": status == "GOOD", "red": status in BAD},
        "timestamp": _STALE_TS if stale else time.time(),
    })
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/video_feed")
def video_feed():
    """Ảnh giữ chỗ SVG thay cho luồng MJPEG (không cần OpenCV)."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480">'
        '<rect width="640" height="480" fill="#111827"/>'
        '<text x="320" y="235" fill="#94a3b8" font-family="sans-serif" font-size="28" '
        'text-anchor="middle">MOCK VIDEO</text>'
        '<text x="320" y="270" fill="#64748b" font-family="sans-serif" font-size="16" '
        'text-anchor="middle">Luong MJPEG that se hien o day tren Pi</text></svg>'
    )
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.get("/audio/<filename>")
def audio_file(filename: str):
    if filename not in AUDIO_FILES:
        return {"error": "Audio file not found"}, 404
    return send_from_directory(str(config.BASE_DIR), filename, mimetype="audio/mpeg", conditional=True)


@app.get("/healthz")
def healthz():
    return {"ok": True, "mock": True}


if __name__ == "__main__":
    # ASCII: console Windows (cp1258) không in được tiếng Việt có dấu khi chạy nền
    print("Mock UI: http://localhost:5000  (add ?mock=SLOUCH|STALE|OFFLINE to force a state)")
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=True)
