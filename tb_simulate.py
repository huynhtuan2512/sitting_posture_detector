"""Giả lập Pi: đẩy telemetry giả lên ThingsBoard Cloud để dựng dashboard khi chưa có phần cứng.

Chạy: python tb_simulate.py   (cần .env có TB_ACCESS_TOKEN)
"""
import time

import mock_server as m
from tb_client import ThingsBoardClient

tb = ThingsBoardClient()
if not tb.enabled:
    raise SystemExit("Chưa có TB_ACCESS_TOKEN. Sao chép .env.example -> .env và điền token.")
c = m.app.test_client()
last = None
while True:
    s = c.get("/api/status").get_json()
    tb.observe(s)
    key = (s["status"], s["alert"])
    if key != last or int(time.time()) % 5 == 0:  # đổi trạng thái hoặc nhịp ~5 s
        print(s["status"], "sent" if tb.send(s) else "FAILED", flush=True)
        last = key
    time.sleep(1)
