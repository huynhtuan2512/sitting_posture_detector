# Hướng dẫn kết nối và chạy trên Raspberry Pi 4

Làm lần lượt từ trên xuống. Mỗi bước có phần **Kiểm tra**: đạt rồi mới sang bước sau.
Lệnh trong khung `bash` gõ trên Pi (qua SSH), trừ khi ghi "trên PC".

---

## 0. Chuẩn bị

| Thứ cần có | Ghi chú |
|---|---|
| Raspberry Pi 4 + nguồn USB‑C 5V 3A | Nguồn yếu gây treo/reset khi chạy AI |
| Thẻ microSD ≥ 16 GB | |
| Camera OV5647 (cổng CSI) + cáp ribbon | |
| LED xanh, LED đỏ, 2 điện trở 220–330 Ω, loa MAX98357A, LCD 1602 I2C | Xem bảng đấu dây ở bước 2 |
| PC cùng mạng Wi‑Fi với Pi | Để SSH, copy code, mở web |

**Lưu ý quan trọng về code:** các commit của TV1 trên nhánh `feat/code` **chưa được push** lên GitHub.
Vì vậy `git clone` trên Pi sẽ **không** có web UI mới và phần ThingsBoard. Dùng cách copy ở bước 4.

---

## 1. Cài hệ điều hành

1. Trên PC, mở **Raspberry Pi Imager** → chọn *Raspberry Pi 4* → *Raspberry Pi OS (64-bit)* (Bookworm).
2. Bấm **Edit settings** trước khi ghi thẻ:
   - Hostname: `posture-pi`
   - Username / password: tự đặt (ví dụ user `pi`)
   - Wi‑Fi: tên mạng, mật khẩu, quốc gia `VN`
   - Tab *Services*: bật **SSH**
3. Ghi thẻ, cắm vào Pi, cắm nguồn, chờ khoảng 2 phút.

**Kiểm tra (trên PC):**

```bash
ssh pi@posture-pi.local
```

Không vào được bằng `posture-pi.local` thì xem IP của Pi trong trang quản lý router, rồi dùng `ssh pi@<IP>`.

---

## 2. Lắp phần cứng (TẮT NGUỒN Pi trước khi cắm)

| Linh kiện | Chân Pi (BCM / chân vật lý) |
|---|---|
| LED xanh (anode, qua điện trở) | GPIO17 / chân 11 |
| LED đỏ (anode, qua điện trở) | GPIO27 / chân 13 |
| MAX98357A: BCLK / LRC / DIN | GPIO18 / chân 12 – GPIO19 / chân 35 – GPIO21 / chân 40 |
| MAX98357A: VIN / GND | 5V / chân 4 – GND / chân 39 |
| Cathode hai LED | GND / chân 9 hoặc 14 |
| LCD 1602 I2C: SDA / SCL | GPIO2 / chân 3 – GPIO3 / chân 5 |
| LCD 1602 I2C: VCC / GND | 5V / chân 2 – GND / chân 6 |
| Camera OV5647 | Cổng CSI, mặt tiếp xúc kim loại đúng chiều, khóa cáp chặt |

Đổi chân khác thì sửa `LED_GREEN_PIN`, `LED_RED_PIN` trong `config.py`. Cài thêm `sudo apt install mpg123` và bật `dtoverlay=hifiberry-dac` trong `/boot/firmware/config.txt` (rồi reboot) để loa hoạt động.

**Đặt camera:** nhìn ngang từ bên cạnh người ngồi (khoảng 90°), ngang tầm vai/đầu, thấy rõ một bên **tai – vai – hông**.
Nhìn chính diện thì không đo được gù/cúi đầu.

---

## 3. Cài gói hệ thống, bật I2C, thử camera

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y python3-picamera2 python3-opencv python3-venv python3-pip i2c-tools
sudo raspi-config nonint do_i2c 0
sudo reboot
```

`python3-opencv` cài từ apt vì `requirements.txt` không có OpenCV, mà `main.py`, `display.py`, `detector.py` đều cần `cv2`.

Sau khi Pi khởi động lại, SSH vào lại rồi:

```bash
rpicam-hello --list-cameras
```

```bash
rpicam-still -o test.jpg && ls -lh test.jpg
```

```bash
i2cdetect -y 1
```

**Kiểm tra:**
- Lệnh camera liệt kê `ov5647`, và tạo được `test.jpg` (vài trăm KB).
- `i2cdetect` hiện `27` (hoặc `3f`). Nếu là `3f` thì đổi `LCD_I2C_ADDRESS = 0x3F` trong `config.py`.

---

## 4. Đưa code từ PC sang Pi

Trên **PC** (PowerShell), copy nguyên thư mục, gồm cả file `.env` chứa token ThingsBoard:

```bash
scp -r "D:\STUDY STUFF\Học Kỳ 9\IOT\sitting_posture_detector" pi@posture-pi.local:~/
```

Khi nhóm đã đồng ý push lên GitHub thì có thể dùng `git clone` + `git checkout feat/code`.
Lúc đó phải tự tạo `.env` trên Pi (xem bước 6), vì `.env` không nằm trong git.

**Kiểm tra (trên Pi):**

```bash
cd ~/sitting_posture_detector && ls && ls -lh models/
```

Phải thấy `app.py`, `templates/`, `static/`, `.env` (dùng `ls -a`), và `models/yolov8n-pose.onnx`.

---

## 5. Tạo môi trường Python

```bash
cd ~/sitting_posture_detector
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`--system-site-packages` là **bắt buộc**: thiếu nó thì venv không thấy `picamera2`, `cv2`, `gpiozero` đã cài bằng apt.

**Kiểm tra:**

```bash
python -c "import cv2, picamera2, onnxruntime, flask, RPLCD, gpiozero, numpy, paho.mqtt; print('OK', numpy.__version__)"
```

Lỗi kiểu `numpy.core.multiarray failed to import` nghĩa là pip đã cài một numpy khác đè lên bản của hệ thống.
Gỡ bản đó trong venv bằng `pip uninstall -y numpy` rồi chạy lại lệnh kiểm tra.

---

## 6. Kiểm tra file `.env`

```bash
cat .env
```

| Biến | Giá trị |
|---|---|
| `TB_HOST` | `eu.thingsboard.cloud` (tài khoản nhóm ở server EU) |
| `TB_ACCESS_TOKEN` | Access token của Device "Raspberry Pi 4" |
| `TB_DASHBOARD_URL` | Link dashboard "Sitting Posture Monitor" (cho nút ThingsBoard trên web) |
| `TB_CAMERA_URL` | Tùy chọn, xem lưu ý bên dưới |

Không bao giờ commit `.env`.

**MQTT (tùy chọn):** app tự publish lên broker mặc định `127.0.0.1:1883`, topic `sitting/raspi_01/...`.
Muốn chạy thử ngay trên Pi: `sudo apt install mosquitto mosquitto-clients`, rồi xem tin bằng
`mosquitto_sub -t 'sitting/#' -v`. Đổi broker bằng biến môi trường `MQTT_BROKER_HOST`, `MQTT_BROKER_PORT`,
`MQTT_USERNAME`, `MQTT_PASSWORD`, `MQTT_DEVICE_ID` (khai báo trong file systemd hoặc `export` trước khi chạy).
Không có broker thì app chỉ ghi log cảnh báo và vẫn chạy bình thường.

`TB_CAMERA_URL` hầu như **không dùng được** trên dashboard ThingsBoard. ThingsBoard chạy `https://`, còn video của Pi là `http://` trong mạng nội bộ, nên trình duyệt chặn. Xem video trên web của Pi.

---

## 7. Chạy thử

**Trước khi chạy:** tắt `tb_simulate.py` trên PC nếu đang chạy, để dữ liệu giả không trộn với dữ liệu thật trên ThingsBoard.

```bash
cd ~/sitting_posture_detector && source .venv/bin/activate && python app.py
```

**Kiểm tra log** có các dòng (thứ tự có thể khác):
- `Picamera2 started: (640, 480) @ 30 fps`
- `ThingsBoard bật -> eu.thingsboard.cloud mỗi 5s`
- `Web stream: http://0.0.0.0:5000`
- **Không** có các cảnh báo `LED ... chạy chế độ giả lập`, `Chưa cài mpg123!`, `LCD 1602 I2C không khả dụng`.
  Nếu có thì xem lại dây, chân GPIO và I2C (bước 2–3).

Trên PC, mở trình duyệt tại `http://posture-pi.local:5000` (hoặc `http://<IP-của-Pi>:5000`).

| Kiểm tra trên web | Đạt khi |
|---|---|
| Ô trạng thái kết nối | "Trực tiếp", chấm xanh |
| Camera | Có hình, có khung xương khi ngồi trong khung |
| Ngồi thẳng / gù / cúi đầu / nghiêng | Trạng thái và nhãn đổi trong khoảng 1 giây; bộ đếm chạy khi sai tư thế |
| Góc đo, biểu đồ | Số thay đổi theo tư thế, đường biểu đồ chạy |
| Thiết bị | Đèn xanh/đỏ khớp với LED thật; "Cập nhật lần cuối" nhảy liên tục |
| Lời nhắc giọng nói | Bật công tắc, sai tư thế 5 giây thì máy đang mở web phát tiếng |
| Nút ThingsBoard | Mở đúng dashboard |

| Kiểm tra phần cứng | Đạt khi |
|---|---|
| LED | Xanh khi đúng tư thế, đỏ khi sai, tắt cả hai khi không có người |
| Loa MAX98357A | Phát đúng file MP3 (slouch/lean/head_down) một lần khi chuyển sang tư thế sai |
| LCD | Hiện trạng thái tiếng Việt không dấu |

| Kiểm tra ThingsBoard | Đạt khi |
|---|---|
| Device "Raspberry Pi 4" → Latest telemetry | `posture_state`, `neck_angle`… có giờ cập nhật mới |
| Dashboard "Sitting Posture Monitor" | Current Posture, Posture Index, Slouch Incidents đổi theo |

Dừng chương trình bằng `Ctrl+C`.

---

## 8. Hiệu chỉnh ngưỡng

1. Ngồi đúng tư thế 1 phút, ghi lại 3 góc trên web.
2. Thử gù, cúi đầu, nghiêng; ghi lại góc ở mỗi tư thế.
3. Sửa trong `config.py`, mỗi lần chỉnh một ngưỡng rồi chạy lại để thử:

| Ngưỡng | Mặc định | Ý nghĩa |
|---|---|---|
| `SLOUCH_ESH_MIN_DEG` | 145 | Góc tai‑vai‑hông nhỏ hơn → gù |
| `NECK_FORWARD_MAX_DEG` | 30 | Góc cổ lớn hơn → cúi đầu |
| `TRUNK_LEAN_MAX_DEG` | 15 | Góc thân lớn hơn → nghiêng |

Chạy chậm (FPS dưới 5): export model `imgsz=320`, giảm `CAMERA_RESOLUTION`, hoặc hạ `INFERENCE_MAX_FPS`.

---

## 9. Tự chạy khi bật Pi (systemd)

Tạo file dịch vụ (thay `pi` bằng username của bạn ở cả 3 chỗ):

```bash
sudo tee /etc/systemd/system/posture.service > /dev/null <<'EOF'
[Unit]
Description=Posture Monitor
After=network-online.target
Wants=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/sitting_posture_detector
ExecStart=/home/pi/sitting_posture_detector/.venv/bin/python app.py
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now posture.service
```

**Kiểm tra:**

```bash
systemctl status posture.service
```

```bash
journalctl -u posture.service -f
```

Sau đó rút điện, cắm lại; khoảng 1 phút sau web phải mở được mà không cần SSH.

---

## 10. Sự cố thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `No module named picamera2` / `cv2` | venv tạo thiếu `--system-site-packages` → xóa `.venv`, tạo lại (bước 5) |
| `Camera frontend has timed out` | Tắt nguồn, cắm lại cáp CSI ở cả hai đầu, đúng chiều; thử cáp khác |
| Web báo "Dữ liệu cũ" | Luồng nhận diện bị kẹt: xem log (`journalctl -u posture.service`) |
| Web báo "Mất kết nối" | Pi tắt hoặc khác mạng, hoặc sai địa chỉ; thử `ping posture-pi.local` |
| ThingsBoard không cập nhật | Log có `Gửi ThingsBoard ... lỗi`: kiểm tra token, `TB_HOST`, Pi có internet |
| Dashboard hiện số cũ khi không có người | Bình thường: khi không thấy người, Pi không gửi góc mới |
| Màu ảnh bị đảo xanh/đỏ | Đừng thêm `cvtColor`; định dạng RGB888 của Picamera2 đã là BGR |
| LCD không hiện | Kiểm tra địa chỉ bằng `i2cdetect -y 1`; vặn biến trở độ tương phản sau LCD |
| Ảnh bị ngược | Đặt `CAMERA_HFLIP` / `CAMERA_VFLIP` trong `config.py` |
