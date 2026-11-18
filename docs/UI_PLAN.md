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
2. **Thiết kế (xong):** phong cách **Supabase** từ "Kho DESIGN.md" → `static/css/tokens.css` (sáng + tối).
   Xanh #3ecf8e dùng thưa, luôn chữ đen; nút bo 6px; tiêu đề weight 500. Màu trạng thái đã kiểm tương phản WCAG.
3. **Dựng UI trên PC (xong):** `templates/index.html`, `static/css/style.css`, `static/js/i18n.js` (vi/en),
   `static/js/posture-chart.js` (canvas tự vẽ, không CDN vì Pi có thể không có internet), `static/js/app.js`.
   Đã thử với `mock_server.py`: GOOD/SLOUCH/HEAD_DOWN, `?mock=STALE`, `?mock=OFFLINE`, sáng/tối, VI/EN,
   desktop 1280px và điện thoại 375px (không cuộn ngang), âm thanh nhắc sau 5 s.
   Nút "Mở ThingsBoard" trên thanh trên cùng: hiện khi `.env` có `TB_DASHBOARD_URL` (chỉ nhận https://).
   Không dùng iframe: dashboard cần đăng nhập ThingsBoard, và dashboard công khai thì ai có link cũng xem được.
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
