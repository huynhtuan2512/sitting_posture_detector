"""Điều phối: camera thread, inference thread, web thread, xử lý Ctrl+C."""
import logging
import signal
import threading
import time

import cv2

import config
from alert import AlertManager
from camera import Camera, capture_loop
from detector import PoseDetector, PostureResult
from display import draw_overlay
from snapshot_store import SnapshotManager
from state import GlobalState
from web import WebServer

log = logging.getLogger("main")


def inference_loop(
    state: GlobalState,
    detector: PoseDetector,
    alert: AlertManager,
    snapshots: SnapshotManager,
) -> None:
    min_interval = 1.0 / config.INFERENCE_MAX_FPS
    seq, fps, last_done = 0, 0.0, time.monotonic()
    try:
        while not state.stop_event.is_set():
            item = state.wait_raw_frame(seq, timeout=1.0)
            if item is None:
                continue
            frame, seq = item
            t0 = time.monotonic()

            persons = detector.detect(frame)
            postures = detector.analyze_all(persons)

            bad_postures = [p for p in postures if p.status in config.BAD_STATUSES]
            good_postures = [p for p in postures if p.status == config.STATUS_GOOD]
            if not postures:
                primary = PostureResult(status=config.STATUS_NO_PERSON)
            elif bad_postures:
                primary = bad_postures[0]
            elif good_postures:
                primary = good_postures[0]
            else:
                primary = postures[0]

            alert_state = alert.update(primary.status)

            infer_ms = (time.monotonic() - t0) * 1000
            now = time.monotonic()
            inst_fps = 1.0 / max(now - last_done, 1e-6)
            fps = inst_fps if fps == 0 else 0.9 * fps + 0.1 * inst_fps
            last_done = now

            state.set_overlay((persons, postures, alert_state, fps))

            if snapshots.should_capture(primary.status, alert_state.bad_seconds):
                snap_frame = draw_overlay(frame.copy(), persons, postures, alert_state, fps)
                snap = snapshots.save(snap_frame, primary, bad_seconds=alert_state.bad_seconds)
                if snap is not None:
                    state.bump_snapshot_seq()
                    state.enqueue_tb_snapshot(snap)

            people_payload = [
                {
                    "id": p.track_id,
                    "status": p.status,
                    "side": p.side,
                    "neck_angle": p.neck_angle,
                    "trunk_angle": p.trunk_angle,
                    "esh_angle": p.esh_angle,
                    "shoulder_tilt": p.shoulder_tilt,
                }
                for p in postures
            ]

            state.update_status(
                status=primary.status, alert=alert_state.is_alert,
                person_detected=bool(persons),
                person_count=len(persons),
                bad_count=len(bad_postures),
                people=people_payload,
                side=primary.side,
                neck_angle=primary.neck_angle, trunk_angle=primary.trunk_angle,
                esh_angle=primary.esh_angle, shoulder_tilt=primary.shoulder_tilt,
                bad_seconds=alert_state.bad_seconds, fps=fps, inference_ms=infer_ms,
                led={"green": alert_state.green_on, "red": alert_state.red_on},
            )

            spare = min_interval - (time.monotonic() - t0)
            if spare > 0:
                state.stop_event.wait(spare)
    except Exception:  # noqa: BLE001
        log.exception("Inference thread lỗi -> dừng ứng dụng")
        state.stop_event.set()


def stream_loop(state: GlobalState) -> None:
    """Mã hóa từng frame camera mới bằng kết quả nhận diện mới nhất."""
    enc_params = [cv2.IMWRITE_JPEG_QUALITY, config.JPEG_QUALITY]
    seq = 0
    try:
        while not state.stop_event.is_set():
            item = state.wait_raw_frame(seq, timeout=1.0)
            if item is None:
                continue
            frame, seq = item

            overlay = state.get_overlay()
            if overlay is not None:
                persons, postures, alert_state, fps = overlay
                frame = draw_overlay(frame.copy(), persons, postures, alert_state, fps)

            ok, buf = cv2.imencode(".jpg", frame, enc_params)
            if ok:
                state.set_jpeg(buf.tobytes())
    except Exception:  # noqa: BLE001
        log.exception("Video stream thread lỗi -> dừng ứng dụng")
        state.stop_event.set()


def thingsboard_loop(state: GlobalState) -> None:
    """Gửi telemetry lên ThingsBoard Cloud định kỳ; lỗi mạng không ảnh hưởng nhận diện."""
    from tb_client import ThingsBoardClient
    tb = ThingsBoardClient()
    if not tb.enabled:
        log.info("ThingsBoard tắt (chưa có TB_ACCESS_TOKEN trong .env).")
        return
    log.info("ThingsBoard bật -> %s mỗi %.0fs", tb.host, config.TB_SEND_INTERVAL_SEC)
    tb.send_attributes()
    last_key, last_sent, offline_sent = None, 0.0, False
    while not state.stop_event.wait(1.0):
        s = state.get_status()
        if time.time() - s["timestamp"] > config.STATUS_STALE_SEC:
            # camera/AI treo: báo OFFLINE một lần, không gửi dữ liệu cũ như thể còn mới
            if not offline_sent:
                offline_sent = tb.send_offline()
            continue
        offline_sent = False
        tb.observe(s)
        key = (s["status"], s["alert"])
        now = time.monotonic()
        if key != last_key or now - last_sent >= config.TB_SEND_INTERVAL_SEC:
            tb.send(s)
            last_key, last_sent = key, now
        for snap in state.pop_tb_snapshots():
            tb.send_snapshot(snap)
    tb.send_offline()  # app dừng sạch -> dashboard hiện OFFLINE thay vì trạng thái cuối


def mqtt_loop(state: GlobalState) -> None:
    """Publish telemetry/alert/heartbeat qua MQTT; lỗi broker không ảnh hưởng nhận diện."""
    try:
        from mqtt import mqtt_config as cfg
        from mqtt.mqtt_client import MQTTClient
    except Exception:  # noqa: BLE001
        log.warning("MQTT tắt (thiếu paho-mqtt? chạy: pip install paho-mqtt).")
        return
    client = MQTTClient()
    if not client.connect():
        log.warning("MQTT tắt: không khởi tạo được kết nối tới %s:%s", cfg.BROKER_HOST, cfg.BROKER_PORT)
        return
    log.info("MQTT bật -> %s:%s (topic %s)", cfg.BROKER_HOST, cfg.BROKER_PORT, cfg.BASE_TOPIC)
    messages = {"SLOUCH": "Phat hien ngoi gu", "LEAN": "Phat hien ngoi nghieng",
                "HEAD_DOWN": "Phat hien cui dau"}
    last_status, last_tel, last_hb = None, 0.0, 0.0
    try:
        while not state.stop_event.wait(0.5):
            client.process_commands()
            s = state.get_status()
            if time.time() - s["timestamp"] > config.STATUS_STALE_SEC:
                continue
            now = time.monotonic()
            if s["status"] != last_status or now - last_tel >= cfg.TELEMETRY_INTERVAL:
                client.publish_telemetry(
                    posture=s["status"],
                    angles={"esh": s["esh_angle"], "neck": s["neck_angle"],
                            "trunk": s["trunk_angle"], "shoulder_tilt": s["shoulder_tilt"]},
                    person_detected=s["person_detected"],
                )
                last_tel = now
            if s["status"] != last_status and s["status"] in messages:
                client.publish_alert(s["status"], "WARNING", messages[s["status"]])
            last_status = s["status"]
            if now - last_hb >= cfg.HEARTBEAT_INTERVAL:
                client.publish_heartbeat()
                last_hb = now
    finally:
        client.disconnect()


def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    state = GlobalState()
    detector = PoseDetector()
    alert = AlertManager()
    snapshots = SnapshotManager()
    camera = Camera()
    web = WebServer(state, snapshots=snapshots)

    def _handle_stop(signum, _frame):
        log.info("Nhận tín hiệu %s, đang dừng...", signal.Signals(signum).name)
        state.stop_event.set()

    signal.signal(signal.SIGTERM, _handle_stop)

    threads = []
    try:
        camera.start()
        threads = [
            threading.Thread(target=capture_loop, args=(camera, state), name="camera", daemon=True),
            threading.Thread(target=inference_loop, args=(state, detector, alert, snapshots),
                             name="inference", daemon=True),
            threading.Thread(target=stream_loop, args=(state,), name="stream", daemon=True),
            threading.Thread(target=thingsboard_loop, args=(state,), name="thingsboard", daemon=True),
            threading.Thread(target=mqtt_loop, args=(state,), name="mqtt", daemon=True),
        ]
        for t in threads:
            t.start()
        web.start()
        while not state.stop_event.wait(0.5):
            pass
    except KeyboardInterrupt:
        log.info("Nhận Ctrl+C, đang dừng chương trình...")
    finally:
        state.stop_event.set()
        for t in threads:
            t.join(timeout=3)
        web.stop()
        camera.stop()
        alert.close()
        log.info("Đã dừng.")


if __name__ == "__main__":
    main()
