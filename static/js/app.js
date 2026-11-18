const LABELS = { GOOD:"Tư thế tốt", SLOUCH:"Ngồi gù!", LEAN:"Đang nghiêng!", HEAD_DOWN:"Cúi đầu!",
                 NO_PERSON:"Không thấy người", UNKNOWN:"Không thấy rõ tai/vai/hông" };
const BAD_AUDIO = {
  SLOUCH: "/audio/slouch.mp3",
  LEAN: "/audio/lean.mp3",
  HEAD_DOWN: "/audio/head_down.mp3"
};
const f = (v, u="°") => (v === null || v === undefined) ? "–" : v.toFixed(0) + u;
const audio = new Audio();
audio.preload = "auto";
let audioEnabled = false;
let currentBadStatus = null;
let badSince = null;
let lastReminderAt = null;
let audioPending = false;
let audioRequest = 0;
const audioButton = document.getElementById("audio-enable");
const audioStatus = document.getElementById("audio-status");

audioButton.addEventListener("click", () => {
  audioEnabled = !audioEnabled;
  if (audioEnabled) {
    audioButton.textContent = "Tắt âm thanh cảnh báo";
    audioStatus.textContent = "Đã bật âm thanh. Nhắc sau 5 giây sai tư thế liên tục.";
  } else {
    audioRequest++;
    audioPending = false;
    audio.pause();
    if (audio.src) audio.currentTime = 0;
    if (currentBadStatus !== null) {
      badSince = performance.now();
      lastReminderAt = null;
    }
    audioButton.textContent = "Bật âm thanh cảnh báo";
    audioStatus.textContent = "Âm thanh cảnh báo đang tắt.";
  }
});

function resetReminder() {
  audioRequest++;
  audioPending = false;
  currentBadStatus = null;
  badSince = null;
  lastReminderAt = null;
  audio.pause();
  if (audio.src) audio.currentTime = 0;
}

function updateReminder(status, now) {
  if (!Object.prototype.hasOwnProperty.call(BAD_AUDIO, status)) {
    if (currentBadStatus !== null || audioPending || !audio.paused) resetReminder();
    return;
  }
  if (status !== currentBadStatus) {
    resetReminder();
    currentBadStatus = status;
    badSince = now;
    audio.src = BAD_AUDIO[status];
    audio.load();
  }
  if (!audioEnabled || now - badSince < 5000 ||
      (lastReminderAt !== null && now - lastReminderAt < 10000) ||
      audioPending || !audio.paused) return;

  audio.currentTime = 0;
  audioPending = true;
  const request = ++audioRequest;
  audio.play().then(() => {
    if (request !== audioRequest) return;
    audioPending = false;
    lastReminderAt = performance.now();
    audioStatus.textContent = "Đang phát lời nhắc tư thế.";
  }).catch((error) => {
    if (request !== audioRequest) return;
    audioPending = false;
    lastReminderAt = performance.now();
    if (error.name === "NotAllowedError") {
      audioEnabled = false;
      audioButton.textContent = "Bật âm thanh cảnh báo";
      audioStatus.textContent = "Trình duyệt chặn phát âm thanh. Hãy bấm nút bật âm thanh.";
    } else {
      audioStatus.textContent = "Không phát được âm thanh. Kiểm tra các file MP3 trong ứng dụng.";
    }
  });
}

audio.addEventListener("error", () => {
  audioStatus.textContent = "Không tải được file âm thanh. Kiểm tra các file MP3 trong ứng dụng.";
});

async function tick() {
  try {
    const s = await (await fetch("/api/status", {cache:"no-store"})).json();
    updateReminder(s.status, performance.now());
    const b = document.getElementById("badge");
    b.textContent = LABELS[s.status] || s.status;
    b.className = s.alert ? "bad" : (s.status === "GOOD" ? "good" : "");
    document.getElementById("esh").textContent = f(s.esh_angle);
    document.getElementById("neck").textContent = f(s.neck_angle);
    document.getElementById("trunk").textContent = f(s.trunk_angle);
    document.getElementById("bad").textContent = f(s.bad_seconds, " s");
    document.getElementById("fps").textContent = s.fps.toFixed(1) + " / " + s.inference_ms.toFixed(0) + " ms";
    document.getElementById("lg").className = "led g" + (s.led.green ? " on" : "");
    document.getElementById("lr").className = "led r" + (s.led.red ? " on" : "");
  } catch (e) {
    resetReminder();
    document.getElementById("badge").textContent = "Mất kết nối";
  }
}
setInterval(tick, 500); tick();
