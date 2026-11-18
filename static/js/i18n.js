/* Song ngữ Việt/Anh. Thêm chữ mới: thêm khóa vào cả hai bảng, dùng data-i18n="khóa" trong HTML
   (hoặc data-i18n-aria / data-i18n-title cho thuộc tính). Chọn ngôn ngữ được nhớ trong localStorage. */
(function () {
  const STRINGS = {
    vi: {
      "app.title": "Giám sát tư thế",
      "app.subtitle": "Theo dõi thời gian thực từ camera",
      "conn.connecting": "Đang kết nối…",
      "conn.live": "Trực tiếp",
      "conn.stale": "Dữ liệu cũ",
      "conn.offline": "Mất kết nối",
      "status.GOOD": "Tư thế tốt",
      "status.SLOUCH": "Ngồi gù",
      "status.LEAN": "Đang nghiêng người",
      "status.HEAD_DOWN": "Cúi đầu",
      "status.NO_PERSON": "Không thấy người",
      "status.UNKNOWN": "Chưa đủ dữ liệu",
      "status.STALE": "Dữ liệu không còn cập nhật",
      "status.OFFLINE": "Mất kết nối với thiết bị",
      "status.CONNECTING": "Đang kết nối…",
      "msg.GOOD": "Bạn đang ngồi đúng tư thế. Cứ giữ nhé!",
      "msg.SLOUCH": "Hãy ngồi thẳng lưng và kéo vai ra sau.",
      "msg.LEAN": "Hãy ngồi thẳng người, dồn trọng lượng đều hai bên.",
      "msg.HEAD_DOWN": "Hãy nâng đầu lên, mắt nhìn thẳng vào màn hình.",
      "msg.NO_PERSON": "Hãy ngồi vào khung hình của camera.",
      "msg.UNKNOWN": "Camera chưa thấy rõ tai, vai và hông. Hãy chỉnh lại vị trí camera.",
      "msg.STALE": "Thiết bị không gửi dữ liệu mới. Kiểm tra camera hoặc chương trình trên Raspberry Pi.",
      "msg.OFFLINE": "Không kết nối được tới Raspberry Pi. Kiểm tra mạng và địa chỉ truy cập.",
      "msg.CONNECTING": "Vui lòng chờ trong giây lát.",
      "timer.label": "Thời gian sai tư thế",
      "timer.none": "Không có",
      "video.title": "Camera",
      "video.waiting": "Đang chờ camera…",
      "video.alt": "Hình ảnh trực tiếp từ camera có vẽ khung xương",
      "metrics.title": "Góc đo",
      "metric.esh": "Tai – vai – hông",
      "metric.esh.hint": "Càng thẳng càng gần 180°",
      "metric.neck": "Cổ",
      "metric.neck.hint": "Lệch so với phương thẳng đứng",
      "metric.trunk": "Thân",
      "metric.trunk.hint": "Lệch so với phương thẳng đứng",
      "chart.title": "5 phút gần nhất",
      "chart.now": "Bây giờ",
      "chart.empty": "Đang chờ dữ liệu…",
      "chart.aria": "Biểu đồ đường ba góc đo trong 5 phút gần nhất",
      "system.title": "Thiết bị",
      "system.fps": "Tốc độ xử lý",
      "system.latency": "Độ trễ nhận diện",
      "system.ledGreen": "Đèn xanh",
      "system.ledRed": "Đèn đỏ",
      "system.on": "Sáng",
      "system.off": "Tắt",
      "system.updated": "Cập nhật lần cuối",
      "sound.title": "Lời nhắc giọng nói",
      "sound.label": "Phát lời nhắc trên máy này",
      "hero.caption": "Trạng thái hiện tại",
      "tag.good": "Ổn định",
      "tag.bad": "Cần chỉnh",
      "tag.idle": "Chờ",
      "tag.stale": "Gián đoạn",
      "tag.offline": "Ngoại tuyến",
      "chart.min": "ph",
      "sound.enable": "Bật âm thanh",
      "sound.disable": "Tắt âm thanh",
      "sound.hint": "Trình duyệt chỉ cho phát tiếng sau khi bạn bấm nút này. Lời nhắc phát khi sai tư thế liên tục 5 giây.",
      "sound.on": "Bật · nhắc sau 5 giây sai tư thế",
      "sound.off": "Tắt",
      "sound.playing": "Đang phát lời nhắc.",
      "sound.blocked": "Trình duyệt chặn âm thanh. Hãy bấm nút bật âm thanh.",
      "sound.fileError": "Không phát được file âm thanh.",
      "ctl.lang": "Ngôn ngữ",
      "ctl.theme": "Đổi giao diện sáng/tối",
      "ctl.tb": "Mở ThingsBoard",
      "units.deg": "°",
      "units.fps": "khung/giây",
      "units.ms": "ms",
      "footer.note": "Các ngưỡng góc được chỉnh trong config.py. Nhãn trên video luôn là tiếng Anh."
    },
    en: {
      "app.title": "Posture Monitor",
      "app.subtitle": "Real-time monitoring from the camera",
      "conn.connecting": "Connecting…",
      "conn.live": "Live",
      "conn.stale": "Stale data",
      "conn.offline": "Disconnected",
      "status.GOOD": "Good posture",
      "status.SLOUCH": "Slouching",
      "status.LEAN": "Leaning",
      "status.HEAD_DOWN": "Head down",
      "status.NO_PERSON": "No person detected",
      "status.UNKNOWN": "Not enough data",
      "status.STALE": "Data is no longer updating",
      "status.OFFLINE": "Device disconnected",
      "status.CONNECTING": "Connecting…",
      "msg.GOOD": "You're sitting well. Keep it up!",
      "msg.SLOUCH": "Straighten your back and pull your shoulders back.",
      "msg.LEAN": "Sit upright and balance your weight evenly.",
      "msg.HEAD_DOWN": "Lift your head and look straight at the screen.",
      "msg.NO_PERSON": "Sit within the camera view.",
      "msg.UNKNOWN": "The camera can't see your ear, shoulder and hip clearly. Adjust its position.",
      "msg.STALE": "The device is not sending new data. Check the camera or the program on the Raspberry Pi.",
      "msg.OFFLINE": "Can't reach the Raspberry Pi. Check the network and the address.",
      "msg.CONNECTING": "Please wait a moment.",
      "timer.label": "Time in bad posture",
      "timer.none": "None",
      "video.title": "Camera",
      "video.waiting": "Waiting for camera…",
      "video.alt": "Live camera image with skeleton overlay",
      "metrics.title": "Measured angles",
      "metric.esh": "Ear – shoulder – hip",
      "metric.esh.hint": "Closer to 180° is straighter",
      "metric.neck": "Neck",
      "metric.neck.hint": "Deviation from vertical",
      "metric.trunk": "Trunk",
      "metric.trunk.hint": "Deviation from vertical",
      "chart.title": "Last 5 minutes",
      "chart.now": "Now",
      "chart.empty": "Waiting for data…",
      "chart.aria": "Line chart of the three measured angles over the last 5 minutes",
      "system.title": "Device",
      "system.fps": "Processing rate",
      "system.latency": "Detection latency",
      "system.ledGreen": "Green LED",
      "system.ledRed": "Red LED",
      "system.on": "On",
      "system.off": "Off",
      "system.updated": "Last update",
      "sound.title": "Voice reminders",
      "sound.label": "Play reminders on this device",
      "hero.caption": "Current status",
      "tag.good": "OK",
      "tag.bad": "Fix posture",
      "tag.idle": "Waiting",
      "tag.stale": "Interrupted",
      "tag.offline": "Offline",
      "chart.min": "m",
      "sound.enable": "Turn sound on",
      "sound.disable": "Turn sound off",
      "sound.hint": "Browsers only allow sound after you press this button. A reminder plays after 5 seconds of continuous bad posture.",
      "sound.on": "On · reminds after 5 s of bad posture",
      "sound.off": "Off",
      "sound.playing": "Playing a reminder.",
      "sound.blocked": "The browser blocked sound. Press the button to turn it on.",
      "sound.fileError": "Could not play the audio file.",
      "ctl.lang": "Language",
      "ctl.theme": "Toggle light/dark theme",
      "ctl.tb": "Open ThingsBoard",
      "units.deg": "°",
      "units.fps": "fps",
      "units.ms": "ms",
      "footer.note": "Angle thresholds are set in config.py. Labels on the video are always in English."
    }
  };

  const KEY = "posture.lang";
  let lang = "vi";
  try {
    const saved = localStorage.getItem(KEY);
    lang = saved === "vi" || saved === "en" ? saved : (/^vi/i.test(navigator.language || "") ? "vi" : "en");
  } catch (e) { lang = /^vi/i.test(navigator.language || "") ? "vi" : "en"; }

  const listeners = [];
  const I18n = {
    get lang() { return lang; },
    t(key) { return (STRINGS[lang] && STRINGS[lang][key]) || (STRINGS.en[key]) || key; },
    apply(root) {
      (root || document).querySelectorAll("[data-i18n]").forEach(el => { el.textContent = I18n.t(el.dataset.i18n); });
      (root || document).querySelectorAll("[data-i18n-aria]").forEach(el => el.setAttribute("aria-label", I18n.t(el.dataset.i18nAria)));
      (root || document).querySelectorAll("[data-i18n-title]").forEach(el => el.setAttribute("title", I18n.t(el.dataset.i18nTitle)));
      (root || document).querySelectorAll("[data-i18n-alt]").forEach(el => el.setAttribute("alt", I18n.t(el.dataset.i18nAlt)));
      document.documentElement.lang = lang;
      document.title = I18n.t("app.title");
    },
    set(next) {
      if (next !== "vi" && next !== "en") return;
      lang = next;
      try { localStorage.setItem(KEY, lang); } catch (e) { /* bỏ qua */ }
      I18n.apply();
      listeners.forEach(fn => fn(lang));
    },
    onChange(fn) { listeners.push(fn); }
  };
  window.I18n = I18n;
})();
