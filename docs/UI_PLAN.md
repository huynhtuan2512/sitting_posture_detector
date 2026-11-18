# Kế hoạch TV1 – Web UI & ThingsBoard

## Mục tiêu UI
Giao diện trực quan, thân thiện, xem nhanh thông tin cần thiết, **song ngữ Việt/Anh** (nút chuyển, nhớ lựa chọn).
Chạy trên trình duyệt máy tính/điện thoại, phục vụ bởi Flask trên Pi (`web.py`); phát triển trên PC bằng `mock_server.py`.

## Hiện trạng (nhánh `feat/code`, đã kiểm tra khớp codebase)
- `web.py` phục vụ `/`, `/video_feed` (MJPEG), `/api/status`, `/audio/<file>`, `/healthz`; template/static nằm ở `templates/`, `static/`.
- Đã chạy thử `web.create_app` thật: mọi route 200, key của `mock_server` trùng hệ `/api/status` thật, JS chỉ dùng key có sẵn.
- Telemetry lên ThingsBoard Cloud (EU) đã nối vào `main.py` bằng thread nền; dashboard TB "Sitting Posture Monitor" đã chạy với dữ liệu giả.

## Hợp đồng dữ liệu `/api/status` (TV2 sở hữu, UI chỉ đọc)
`status` (GOOD/SLOUCH/LEAN/HEAD_DOWN/NO_PERSON/UNKNOWN), `alert`, `person_detected`, `esh_angle`, `neck_angle`,
`trunk_angle`, `shoulder_tilt`, `side`, `bad_seconds`, `fps`, `inference_ms`, `led{green,red}`, `timestamp`.
Góc có thể là `null` khi không thấy người/keypoint: UI phải hiện "–", không hiện 0.

## Các điểm logic cần xử lý trong UI (rút ra từ rà soát code)
1. **Dữ liệu cũ:** nếu `timestamp` không đổi > 3 s (luồng nhận diện kẹt) → hiện "Dữ liệu cũ/Stale", không hiện tư thế như còn sống.
2. **Mất kết nối:** `/api/status` lỗi → "Mất kết nối" + dừng nhắc âm thanh (đã có); `<img>` video lỗi → tự nối lại.
3. **Ngưỡng:** hiện chưa có API trả ngưỡng (`SLOUCH_ESH_MIN_DEG`…). Đề xuất TV2 thêm `GET /api/config` chỉ-đọc; tạm thời không hard-code ngưỡng trong JS (tránh lệch khi chỉnh `config.py`).
4. **Thời gian nhắc âm thanh:** 5 s/10 s đang hard-code trong JS, `config.py` trên `feat/code` không có hằng tương ứng → đưa lên hằng đầu file JS, ghi rõ.
5. **Nhãn trên video** (cv2.putText) chỉ tiếng Anh, không đổi theo ngôn ngữ UI – giữ nguyên, ghi chú trong UI nếu cần.
6. **Nhãn phần ThingsBoard:** web không biết TB có đang gửi được không (không có trong `/api/status`); chỉ đặt nút/liên kết mở dashboard TB, không hiện trạng thái đồng bộ.

## Nội dung giao diện
- **Trạng thái lớn:** Tư thế tốt / Ngồi gù / Nghiêng / Cúi đầu / Không thấy người, kèm màu + biểu tượng (không chỉ dựa vào màu).
- **Video** trực tiếp + chỉ báo FPS/độ trễ.
- **Chỉ số:** góc Tai-Vai-Hông, góc cổ, góc thân, thời gian sai tư thế (bộ đếm).
- **Biểu đồ vài phút gần nhất** (từ polling `/api/status`, lưu trong bộ nhớ trình duyệt).
- **Điều khiển:** bật/tắt âm thanh cảnh báo, chuyển ngôn ngữ VI/EN, sáng/tối, liên kết dashboard ThingsBoard.
- **Trạng thái hệ thống:** LED xanh/đỏ, kết nối, dữ liệu mới/cũ.
- Responsive điện thoại, đạt độ tương phản, điều khiển được bằng bàn phím.

## Giai đoạn
1. **Nền tảng (xong):** tách template/static, mock server, kiểm tra khớp codebase.
2. **Thiết kế (cần tài liệu "kho design.md"):** lấy màu, font, khoảng cách, kiểu thẻ từ tài liệu đó thành biến CSS (`static/css/tokens.css`).
3. **Dựng UI trên PC:** i18n (`static/js/i18n.js`, từ điển vi/en), tách `app.js` thành module nhỏ, thêm biểu đồ, trạng thái stale/mất kết nối. Kiểm tra với `mock_server.py` ở mọi trạng thái (`?mock=...`) và trình duyệt điện thoại.
4. **ThingsBoard:** dashboard đã dựng; còn chốt cách hiển thị trong web UI (liên kết hoặc iframe dashboard công khai).
5. **Tích hợp trên Pi:** kiểm tra độ trễ MJPEG, số liệu thật, đặt `TB_CAMERA_URL` (`http://<ip-pi>:5000/video_feed`), chỉnh UI theo độ phân giải thật.

## Phối hợp
- TV2: giữ ổn định `/api/status`, `/video_feed`; cân nhắc thêm `/api/config`.
- TV3: thống nhất topic/payload MQTT nếu dùng chung dữ liệu với ThingsBoard.
- TV4: không ảnh hưởng UI trực tiếp.

## Quy ước làm việc
- Chỉ sửa `templates/`, `static/`, `mock_server.py`, `docs/`, `tb_*.py` để tránh xung đột với `alert.py`, `detector.py`…
- Commit nhỏ trên `feat/code` hoặc nhánh con (vd `feat/ui`). **Không push** theo yêu cầu của TV1.
- Không commit `.env`/token.
