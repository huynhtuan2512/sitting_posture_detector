# Kế hoạch TV1 – Web UI & ThingsBoard

## Hiện trạng (nhánh `feat/code`)
- Flask (`web.py`) phục vụ `/`, `/video_feed` (MJPEG), `/api/status` (JSON), `/audio/<file>`.
- UI cũ nằm dạng chuỗi trong `display.py` → **đã tách** sang `templates/index.html`, `static/css/style.css`, `static/js/app.js`.
- `mock_server.py`: chạy UI trên PC không cần Pi (`python mock_server.py`, thêm `?mock=SLOUCH` để ép trạng thái).

## Hợp đồng dữ liệu `/api/status` (TV2 sở hữu, UI chỉ đọc)
`status` (GOOD/SLOUCH/LEAN/HEAD_DOWN/NO_PERSON/UNKNOWN), `alert`, `person_detected`, `esh_angle`, `neck_angle`,
`trunk_angle`, `shoulder_tilt`, `bad_seconds`, `fps`, `inference_ms`, `led{green,red}`, `timestamp`.
Muốn thêm trường → báo TV2; mock phải cập nhật theo.

## Giai đoạn
1. **Nền tảng (xong)**: tách template/static, mock server.
2. **Dev UI trên PC (làm tiếp, không cần Pi)**
   - Bố cục dashboard: video chính, thẻ trạng thái lớn, các chỉ số góc, bộ đếm thời gian sai tư thế.
   - Điều khiển: bật/tắt âm thanh (đã có), nút bật/tắt cảnh báo, chỉnh ngưỡng (cần endpoint mới từ TV2).
   - Lịch sử: biểu đồ góc/trạng thái theo thời gian (Chart.js, giữ vài phút trong bộ nhớ trình duyệt).
   - Trạng thái kết nối (mất server/camera), responsive mobile, dark/light.
3. **ThingsBoard Cloud (`thingsboard.cloud`; tài khoản của nhóm dùng server EU: `eu.thingsboard.cloud`) – làm được không cần Pi**
   - Tạo Device `posture-monitor-01` trên thingsboard.cloud, copy Access Token vào `.env` (xem `.env.example`; `.env` đã bị gitignore, tuyệt đối không commit token).
   - Telemetry gửi qua HTTP `POST https://thingsboard.cloud/api/v1/<TOKEN>/telemetry` bằng `tb_client.py`: `status, esh_angle, neck_angle, trunk_angle, bad_seconds, alert`.
   - Test không cần Pi: `python tb_simulate.py` đẩy dữ liệu giả từ mock lên Cloud (cần Flask, token).
   - Dashboard trên TB Cloud: widget giá trị, biểu đồ thời gian, alarm khi `alert=true`.
   - Hiển thị lại trong web UI: nhúng dashboard công khai (Public dashboard → iframe) HOẶC backend gọi REST (cần JWT/tài khoản; tránh để lộ trên trình duyệt). Chốt cách sau khi có dashboard.
   - Khi có Pi: TV2 gọi `ThingsBoardClient.send(state.get_status())` định kỳ (~2 s) trong một thread riêng, lỗi mạng không được làm chậm nhận diện.
4. **Tích hợp trên Pi (khi có phần cứng)**: chạy `app.py`, kiểm tra độ trễ MJPEG, độ khớp số liệu, chỉnh UI theo độ phân giải thật.

## Phối hợp
- TV2: giữ ổn định `/api/status`, `/video_feed`; thêm endpoint cấu hình nếu UI cần.
- TV3: topic MQTT/Broker – thống nhất tên topic và payload với phần telemetry ở bước 3.
- TV4: không ảnh hưởng UI trực tiếp.

## Quy ước làm việc
- Chỉ sửa `templates/`, `static/`, `mock_server.py`, `docs/` để tránh xung đột với `alert.py`, `detector.py`, `main.py`…
- Commit nhỏ, nhánh con từ `feat/code` nếu cần (vd `feat/ui`).
