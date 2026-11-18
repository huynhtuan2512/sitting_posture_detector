/* Logic trang giám sát: đọc /api/status (web.py), hiển thị trạng thái, video MJPEG, biểu đồ, lời nhắc âm thanh.
   Không thêm trường mới vào API; chỉ dùng: status, alert, esh/neck/trunk_angle, bad_seconds, fps,
   inference_ms, led{green,red}, timestamp. */
(function () {
  "use strict";

  // ---- hằng số ----
  const POLL_MS = 500;              // nhịp đọc /api/status
  const FETCH_TIMEOUT_MS = 2000;    // quá thời gian -> coi như mất kết nối
  const STALE_MS = 3000;            // `timestamp` đứng yên quá lâu -> dữ liệu cũ (đo bằng đồng hồ trình duyệt)
  const HISTORY_MS = 5 * 60 * 1000; // độ dài biểu đồ
  const VIDEO_RETRY_MS = 3000;
  // Lời nhắc âm thanh (config.py không có hằng tương ứng nên đặt ở đây)
  const REMIND_AFTER_MS = 5000;     // sai tư thế liên tục bao lâu mới nhắc
  const REMIND_REPEAT_MS = 10000;   // nhắc lại sau mỗi khoảng này nếu vẫn sai
  const BAD_AUDIO = { SLOUCH: "/audio/slouch.mp3", LEAN: "/audio/lean.mp3", HEAD_DOWN: "/audio/head_down.mp3" };
  const TONE = { GOOD: "good", SLOUCH: "bad", LEAN: "bad", HEAD_DOWN: "bad" }; // còn lại: idle

  const SVG = p => '<svg viewBox="0 0 24 24">' + p + "</svg>";
  const ICONS = {
    GOOD: SVG('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    BAD: SVG('<path d="M12 4 2.8 20h18.4z"/><path d="M12 10v4.5M12 17.5v.01"/>'),
    NO_PERSON: SVG('<circle cx="12" cy="8" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/><path d="M3 3l18 18"/>'),
    UNKNOWN: SVG('<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.7M12 17v.01"/>'),
    STALE: SVG('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    OFFLINE: SVG('<path d="M2 8.5a15 15 0 0 1 20 0M5.5 12a10 10 0 0 1 13 0M9 15.5a5 5 0 0 1 6 0M12 19v.01"/><path d="M3 3l18 18"/>'),
    CONNECTING: SVG('<path d="M12 3a9 9 0 1 0 9 9"/>')
  };

  const $ = id => document.getElementById(id);
  const t = k => I18n.t(k);

  // ---- trạng thái ----
  let conn = "connecting";  // connecting | live | stale | offline
  let last = null;          // bản /api/status gần nhất
  let lastTs = null, lastTsChangeAt = 0, lastWall = null;
  const chart = new PostureChart($("chart"), HISTORY_MS);

  // ---- định dạng ----
  const fmtAngle = v => (v == null || isNaN(v)) ? "–" : Math.round(v) + "°";
  function fmtDuration(sec) {
    const s = Math.max(0, Math.floor(sec || 0));
    return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }
  function statusText(prefix, key) {
    const v = t(prefix + key);
    return v === prefix + key ? key : v;     // trạng thái lạ từ server: hiện nguyên tên
  }

  // ---- vẽ ----
  function render() {
    const live = conn === "live" && last;
    $("conn").className = "conn conn--" + conn;
    $("conn-text").textContent = t("conn." + conn);

    const key = live ? last.status : ({ connecting: "CONNECTING", stale: "STALE", offline: "OFFLINE" })[conn];
    const tone = live ? (TONE[key] || "idle") : "idle";
    const hero = $("hero");
    hero.dataset.tone = tone;
    $("hero-icon").innerHTML = ICONS[tone === "bad" ? "BAD" : key] || ICONS.UNKNOWN;
    $("hero-title").textContent = statusText("status.", key);
    $("hero-msg").textContent = statusText("msg.", key) === key ? "" : t("msg." + key);
    $("timer").textContent = live && tone === "bad" ? fmtDuration(last.bad_seconds) : t("timer.none");

    $("m-esh").textContent = live ? fmtAngle(last.esh_angle) : "–";
    $("m-neck").textContent = live ? fmtAngle(last.neck_angle) : "–";
    $("m-trunk").textContent = live ? fmtAngle(last.trunk_angle) : "–";
    $("metrics").classList.toggle("is-dim", !live);

    const fps = live && typeof last.fps === "number" ? last.fps.toFixed(1) : null;
    $("s-fps").textContent = fps ? fps + " " + t("units.fps") : "–";
    $("video-fps").textContent = fps ? fps + " fps" : "–";
    $("s-lat").textContent = live && typeof last.inference_ms === "number" ? Math.round(last.inference_ms) + " " + t("units.ms") : "–";
    const led = (live && last.led) || {};
    setLed("led-g", live ? !!led.green : null);
    setLed("led-r", live ? !!led.red : null);
    $("s-upd").textContent = lastWall ? new Date(lastWall).toLocaleTimeString(I18n.lang === "vi" ? "vi-VN" : "en-GB") : "–";
  }
  function setLed(id, on) {
    $(id).classList.toggle("is-on", on === true);
    $(id + "-t").textContent = on == null ? "–" : t(on ? "system.on" : "system.off");
  }

  // ---- đọc dữ liệu ----
  async function poll() {
    const prevConn = conn;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);
    try {
      const r = await fetch("/api/status", { cache: "no-store", signal: ctrl.signal });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const s = await r.json();
      const now = performance.now();
      // So sánh `timestamp` với chính nó (không so với đồng hồ máy khách: đồng hồ Pi và PC có thể lệch).
      if (s.timestamp !== lastTs) { lastTs = s.timestamp; lastTsChangeAt = now; lastWall = Date.now(); }
      conn = now - lastTsChangeAt > STALE_MS ? "stale" : "live";
      last = s;
      if (conn === "live") chart.push({ t: now, esh: s.esh_angle, neck: s.neck_angle, trunk: s.trunk_angle });
    } catch (e) {
      conn = "offline";
    } finally {
      clearTimeout(timer);
    }
    if (prevConn === "offline" && conn !== "offline") connectVideo(); // có mạng lại -> nối lại video
    if (conn === "offline") $("video-frame").classList.remove("is-live");
    reminder.update(conn === "live" && last ? last.status : null, performance.now());
    render();
    setTimeout(poll, POLL_MS);
  }

  // ---- video MJPEG ----
  const img = $("video");
  let videoRetry = 0;
  function connectVideo() {
    clearTimeout(videoRetry);
    img.src = "/video_feed?t=" + Date.now(); // tham số chống cache; web.py bỏ qua query
  }
  img.addEventListener("load", () => $("video-frame").classList.add("is-live"));
  img.addEventListener("error", () => {
    $("video-frame").classList.remove("is-live");
    videoRetry = setTimeout(connectVideo, VIDEO_RETRY_MS);
  });

  // ---- lời nhắc âm thanh (giữ hành vi cũ: 5 s mới nhắc, lặp lại mỗi 10 s) ----
  const reminder = (function () {
    const audio = new Audio();
    audio.preload = "auto";
    let enabled = false, cur = null, since = 0, lastAt = null, pending = false, req = 0, msgKey = "sound.off";
    const btn = $("sound-toggle");

    function say(k) { msgKey = k; $("sound-status").textContent = t(k); }
    function syncButton() {
      btn.setAttribute("aria-pressed", String(enabled));
      btn.textContent = t(enabled ? "sound.disable" : "sound.enable");
    }
    function stop() { req++; pending = false; audio.pause(); if (audio.src) audio.currentTime = 0; }
    function reset() { stop(); cur = null; since = 0; lastAt = null; }

    function update(status, now) {
      if (!status || !BAD_AUDIO[status]) {
        if (cur !== null || pending || !audio.paused) reset();
        return;
      }
      if (status !== cur) { reset(); cur = status; since = now; audio.src = BAD_AUDIO[status]; audio.load(); }
      if (!enabled || now - since < REMIND_AFTER_MS || (lastAt !== null && now - lastAt < REMIND_REPEAT_MS)
          || pending || !audio.paused) return;
      audio.currentTime = 0;
      pending = true;
      const my = ++req;
      audio.play().then(() => {
        if (my !== req) return;
        pending = false; lastAt = performance.now(); say("sound.playing");
      }).catch(err => {
        if (my !== req) return;
        pending = false; lastAt = performance.now();
        if (err && err.name === "NotAllowedError") { enabled = false; syncButton(); say("sound.blocked"); }
        else say("sound.fileError");
      });
    }

    btn.addEventListener("click", () => {
      enabled = !enabled;
      if (enabled) { say("sound.on"); }
      else {
        stop();
        if (cur !== null) { since = performance.now(); lastAt = null; } // bật lại thì đếm lại từ đầu
        say("sound.off");
      }
      syncButton();
    });
    audio.addEventListener("ended", () => { if (enabled) say("sound.on"); });
    audio.addEventListener("error", () => { if (audio.src) say("sound.fileError"); });

    return { update, refreshText() { syncButton(); say(msgKey); } };
  })();

  // ---- ngôn ngữ ----
  function syncLangButtons() {
    document.querySelectorAll("[data-lang]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === I18n.lang)));
  }
  document.querySelectorAll("[data-lang]").forEach(b => b.addEventListener("click", () => I18n.set(b.dataset.lang)));
  I18n.onChange(() => { syncLangButtons(); reminder.refreshText(); render(); chart.schedule(); });

  // ---- giao diện sáng/tối ----
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  $("theme-toggle").addEventListener("click", () => {
    const curTheme = document.documentElement.dataset.theme || (mq.matches ? "dark" : "light");
    const next = curTheme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("posture.theme", next); } catch (e) { /* bỏ qua */ }
    chart.schedule();
  });
  if (mq.addEventListener) mq.addEventListener("change", () => chart.schedule());

  // ---- khởi động ----
  I18n.apply();
  syncLangButtons();
  reminder.refreshText();
  render();
  chart.schedule();
  connectVideo();
  poll();
})();
