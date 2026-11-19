# Posture Monitor (Raspberry Pi + YOLOv8n-pose ONNX)

Giám sát tư thế ngồi theo thời gian thực: Pi Camera (OV5647/CSI) → YOLOv8n-pose (ONNX Runtime) →
tính góc Tai-Vai-Hông → overlay, LED xanh/đỏ, loa MAX98357A (phát MP3), LCD 1602 I2C, MQTT và web stream MJPEG.

## 1. Phần cứng

| Linh kiện | Nối với |
|---|---|
| LED xanh (anode, qua điện trở 220–330 Ω) | GPIO17 (chân vật lý 11) |
| LED đỏ (anode, qua điện trở 220–330 Ω) | GPIO27 (chân vật lý 13) |
| Loa MAX98357A (I2S) | BCLK→GPIO18 (chân 12), LRC→GPIO19 (chân 35), DIN→GPIO21 (chân 40), VIN→5V, GND |
| LCD 1602 I2C (SDA/SCL) | GPIO2 (chân vật lý 3) / GPIO3 (chân vật lý 5) |
| LCD 1602 I2C (nguồn) | 5V và GND; dùng bộ chuyển mức I2C nếu module kéo SDA/SCL lên 5V |
| Catode cả hai LED | GND (chân vật lý 9 hoặc 14) |
| Camera OV5647 | Cổng CSI (cáp ribbon, mặt đồng tiếp xúc đúng chiều, tắt nguồn khi cắm) |

Đổi chân trong `config.py` (`LED_GREEN_PIN`, `LED_RED_PIN`, đánh số BCM).
Địa chỉ LCD mặc định là `0x27`; nếu module dùng `0x3F`, đổi `LCD_I2C_ADDRESS`.
Âm thanh phát bằng `mpg123` (`sudo apt install mpg123`) qua MAX98357A; cần bật overlay I2S (`dtoverlay=hifiberry-dac` trong `/boot/firmware/config.txt`). Ba file `slouch.mp3`, `lean.mp3`, `head_down.mp3` nằm ở thư mục gốc dự án.

**Đặt camera:** nhìn ngang từ bên cạnh (~90°) ở độ cao vai/đầu, thấy rõ một bên tai–vai–hông.
Nhìn chính diện chỉ đo được độ nghiêng vai, không đo được gù/cúi.

## 2. Cài đặt môi trường (Raspberry Pi OS Bookworm 64-bit)

```bash
sudo apt update
sudo apt install -y python3-picamera2 python3-venv python3-pip
rpicam-hello -t 3000          # kiểm tra camera hoạt động

cd posture-monitor
python3 -m venv --system-site-packages .venv   # bắt buộc để thấy picamera2 từ apt
source .venv/bin/activate
pip install -r requirements.txt
```

`RPLCD` được cài cùng requirements để điều khiển LCD 1602 I2C.

## 3. Chuẩn bị model ONNX

Export trên PC (không nên trên Pi):

```bash
pip install ultralytics
yolo export model=yolov8n-pose.pt format=onnx imgsz=640 simplify=True opset=12
cp yolov8n-pose.onnx posture-monitor/models/
```

Cần tốc độ cao hơn: export `imgsz=320` (hoặc `imgsz=416`). `detector.py` tự đọc kích thước đầu vào từ model.

## 4. Chạy

```bash
python app.py
```

Mở `http://<ip-của-pi>:5000`. Dừng bằng `Ctrl+C`.

| Endpoint | Mô tả |
|---|---|
| `/` | Giao diện web |
| `/video_feed` | Luồng MJPEG |
| `/api/status` | JSON: trạng thái, các góc, FPS, LED |
| `/audio/<filename>` | File MP3 lời nhắc tư thế |
| `/healthz` | Kiểm tra sống |

### Lời nhắc bằng loa máy tính

Ba file `slouch.mp3`, `lean.mp3`, `head_down.mp3` được phục vụ trực tiếp từ thư mục
`sitting_posture_detector` qua endpoint `/audio/`; không cần chép vào `static/audio/`.
Mở trang web trên máy tính đang có loa, bấm **Bật âm thanh cảnh báo** (cần thao tác
này để trình duyệt cho phép phát âm thanh).
Mỗi trạng thái sai phải liên tục 5 giây mới phát lời nhắc tương ứng; nếu còn sai, nhắc lại sau mỗi 10 giây.
Khi tư thế trở lại bình thường hoặc chuyển sang lỗi khác, bộ đếm được đặt lại.

Luồng MJPEG được lấy từ frame camera mới nhất và chạy độc lập với nhận diện tư thế; vì vậy
độ mượt của hình không còn bị giới hạn bởi tốc độ ONNX. Overlay được cập nhật theo lần nhận
diện mới nhất. Chất lượng JPEG mặc định là 70 trong `config.py` để giảm dung lượng truyền.

## 5. Logic phân loại

| Trạng thái | Điều kiện (mặc định, `config.py`) |
|---|---|
| Gù (SLOUCH) | Góc Tai-Vai-Hông < 145° |
| Cúi đầu (HEAD_DOWN) | Góc vai→tai lệch phương thẳng đứng > 30° |
| Nghiêng (LEAN) | Góc hông→vai lệch phương thẳng > 15°, hoặc vai lệch ngang > 10° (nhìn chính diện) |

LED xanh sáng khi tư thế đúng; LED đỏ sáng ngay khi gù, cúi đầu hoặc nghiêng. LCD hiển thị
trạng thái; loa phát một lần file MP3 tương ứng (`slouch`/`lean`/`head_down`) mỗi khi chuyển sang tư thế sai. Trang web
có thể phát lời nhắc qua loa máy tính khi mở trang và đã bật âm thanh.
Không thấy người hoặc không đủ keypoint: hai LED tắt, loa dừng.
**Các ngưỡng là điểm khởi đầu** — hãy ngồi tư thế chuẩn, xem số góc trên web rồi chỉnh theo bạn.

## 6. Chạy tự động khi khởi động (systemd)

`/etc/systemd/system/posture.service`:

```ini
[Unit]
Description=Posture Monitor
After=network.target

[Service]
User=pi
WorkingDirectory=/home/pi/posture-monitor
ExecStart=/home/pi/posture-monitor/.venv/bin/python app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now posture.service
```

## 7. Xử lý sự cố

- **`No module named picamera2`**: venv thiếu `--system-site-packages`.
- **Màu bị đảo xanh/đỏ**: Picamera2 `RGB888` đã là thứ tự BGR của OpenCV; đừng `cvtColor` thêm.
- **FPS thấp**: export model `imgsz=320`, giảm `CAMERA_RESOLUTION`, hạ `INFERENCE_MAX_FPS`.
- **`Camera frontend has timed out` sau khi camera bị rung/di chuyển**: tắt nguồn Pi, kiểm tra và cắm lại cáp ribbon CSI ở cả camera lẫn Pi, đúng chiều và khóa giữ cáp; thử cáp khác nếu vẫn timeout. Đây thường là lỗi tiếp xúc phần cứng, không thể khắc phục chỉ bằng cấu hình web.
- **LED không sáng**: kiểm tra chiều LED, điện trở, chân BCM; log sẽ báo "chế độ giả lập" nếu GPIO lỗi.
- **Ảnh ngược**: đặt `CAMERA_HFLIP` / `CAMERA_VFLIP` trong `config.py`.
- **Pi 5**: nếu gpiozero lỗi, `sudo apt install python3-lgpio`.
