# Checklist ráp phần cứng (làm khi có Pi 4)

## Chuẩn bị TRƯỚC (không cần Pi)
- [ ] ThingsBoard Cloud: tạo Device, copy token vào `.env` (không commit).
- [ ] `python tb_simulate.py` → thấy telemetry trong Device → Latest telemetry.
- [ ] Dựng dashboard TB (giá trị, biểu đồ góc, alarm `alert`).
- [ ] UI chạy ổn với `python mock_server.py` ở các trạng thái `?mock=...`.
- [ ] Nhận file model `models/yolov8n-pose.onnx` từ TV4 (đã có trong repo).
- [ ] (Tuỳ chọn, test AI trên PC) đặt `ALLOW_WEBCAM_FALLBACK = True` trong `config.py`, `pip install -r requirements.txt opencv-python`, `python app.py` dùng webcam laptop. Nếu không có `gpiozero` thì LED/buzzer tự giả lập (README mục 7).

## Khi có Pi (Raspberry Pi OS Bookworm 64-bit)
1. Kết nối Wi-Fi/Ethernet, bật SSH, lấy IP.
2. Cắm camera CSI khi đã tắt nguồn → `rpicam-hello -t 3000`.
3. Lấy code: copy thư mục project lên Pi (scp/USB) hoặc `git clone` rồi `git checkout feat/code`.
4. Cài môi trường theo README mục 2 (`--system-site-packages` bắt buộc).
5. Tạo `.env` trên Pi (copy từ `.env.example`, điền token).
6. `python app.py` → mở `http://<ip-pi>:5000`; log phải có "ThingsBoard bật".
7. Kiểm tra: video mượt, số góc đổi khi đổi tư thế, telemetry lên TB Cloud.
8. Chỉnh ngưỡng góc trong `config.py` theo vị trí đặt camera (nhìn ngang ~90°).
9. (Tuỳ chọn) systemd tự chạy khi khởi động – README mục 6.

## Sự cố thường gặp
- Không thấy dữ liệu trên TB: kiểm tra token, Pi có internet, log `Gửi ThingsBoard lỗi`.
- Web không mở được: Pi và máy tính cùng mạng, port 5000 không bị chặn.
