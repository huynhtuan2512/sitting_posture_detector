"""Flask web: MJPEG /video_feed, /api/status, /api/snapshots, trang chủ."""
import logging
import threading
from typing import Optional

from flask import Flask, Response, jsonify, render_template, send_from_directory
from werkzeug.serving import make_server

import config
from snapshot_store import SnapshotManager
from state import GlobalState
from tb_client import dashboard_url

log = logging.getLogger(__name__)

AUDIO_FILES = {"slouch.mp3", "lean.mp3", "head_down.mp3"}


def create_app(state: GlobalState, snapshots: Optional[SnapshotManager] = None) -> Flask:
    app = Flask(__name__)
    snap_mgr = snapshots if snapshots is not None else SnapshotManager()

    def mjpeg():
        seq = 0
        while not state.stop_event.is_set():
            item = state.wait_jpeg(seq, timeout=1.0)
            if item is None:
                continue
            jpeg, seq = item
            yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                   + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")

    @app.get("/")
    def index():
        return render_template("index.html", tb_dashboard_url=dashboard_url())

    @app.get("/audio/<filename>")
    def audio_file(filename: str):
        if filename not in AUDIO_FILES:
            return {"error": "Audio file not found"}, 404
        return send_from_directory(
            str(config.BASE_DIR), filename, mimetype="audio/mpeg", conditional=True
        )

    @app.get("/video_feed")
    def video_feed():
        resp = Response(mjpeg(), mimetype="multipart/x-mixed-replace; boundary=frame")
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        resp.headers["X-Accel-Buffering"] = "no"
        return resp

    @app.get("/api/status")
    def api_status():
        resp = jsonify(state.get_status())
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/api/snapshots")
    def api_snapshots():
        resp = jsonify({"snapshots": snap_mgr.list_snapshots()})
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.delete("/api/snapshots")
    def api_snapshots_clear():
        deleted = snap_mgr.clear()
        state.bump_snapshot_seq()
        return {"deleted": deleted}

    @app.get("/snapshots/<filename>")
    def snapshot_file(filename: str):
        path = snap_mgr.get_file_path(filename)
        if path is None:
            return {"error": "Snapshot not found"}, 404
        return send_from_directory(
            str(snap_mgr.snapshot_dir), path.name, mimetype="image/jpeg", max_age=3600
        )

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    return app


class WebServer:
    """Chạy Flask trong một thread riêng, có thể dừng sạch."""

    def __init__(
        self,
        state: GlobalState,
        host: str = config.WEB_HOST,
        port: int = config.WEB_PORT,
        snapshots: Optional[SnapshotManager] = None,
    ):
        logging.getLogger("werkzeug").setLevel(logging.WARNING)
        self._server = make_server(host, port, create_app(state, snapshots=snapshots), threaded=True)
        self._thread = threading.Thread(target=self._server.serve_forever, name="web", daemon=True)
        self.host, self.port = host, port

    def start(self) -> None:
        self._thread.start()
        log.info("Web stream: http://%s:%d", self.host, self.port)

    def stop(self) -> None:
        if self._thread.is_alive():
            self._server.shutdown()
            self._thread.join(timeout=3)
