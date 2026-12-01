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

  const $ = id => document.getElementById(id);
  const t = k => I18n.t(k);
  // Chỉ ghi khi giá trị đổi: tránh trình đọc màn hình đọc lại vùng aria-live mỗi 500 ms.
  function setText(id, v) { const el = $(id); if (el.textContent !== v) el.textContent = v; }

  // ---- trạng thái ----
  let conn = "connecting";  // connecting | live | stale | offline
  let last = null;          // bản /api/status gần nhất
  let lastTs = null, lastTsChangeAt = 0, lastWall = null;
  let lastSnapSeq = null;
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
    setText("conn-text", t("conn." + conn));

    const key = live ? last.status : ({ connecting: "CONNECTING", stale: "STALE", offline: "OFFLINE" })[conn];
    const tone = live ? (TONE[key] || "idle") : "idle";
    $("hero").dataset.tone = tone;
    setText("hero-tag", t("tag." + (live ? tone : (conn === "connecting" ? "idle" : conn))));
    setText("hero-title", statusText("status.", key));
    setText("hero-msg", statusText("msg.", key) === key ? "" : t("msg." + key));
    setText("timer", live && tone === "bad" ? fmtDuration(last.bad_seconds) : "–");

    setText("m-esh", live ? fmtAngle(last.esh_angle) : "–");
    setText("m-neck", live ? fmtAngle(last.neck_angle) : "–");
    setText("m-trunk", live ? fmtAngle(last.trunk_angle) : "–");
    $("metrics").classList.toggle("is-dim", !live);

    renderPeople(live ? (last.people || []) : [], live ? (last.bad_count || 0) : 0);

    setText("s-fps", live && typeof last.fps === "number" ? last.fps.toFixed(1) + " " + t("units.fps") : "–");
    setText("s-lat", live && typeof last.inference_ms === "number" ? Math.round(last.inference_ms) + " " + t("units.ms") : "–");
    const led = (live && last.led) || {};
    setLed("led-g", live ? !!led.green : null);
    setLed("led-r", live ? !!led.red : null);
    setText("s-upd", lastWall ? new Date(lastWall).toLocaleTimeString(I18n.lang === "vi" ? "vi-VN" : "en-GB") : "–");
  }
  function setLed(id, on) {
    $(id).classList.toggle("is-on", on === true);
    setText(id + "-t", on == null ? "–" : t(on ? "system.on" : "system.off"));
  }
  function renderPeople(people, badCount) {
    const countEl = $("people-count");
    const listEl = $("people-list");
    if (!countEl || !listEl) return;
    const countText = people.length + (badCount > 0 ? " (" + badCount + " !)" : "");
    if (countEl.textContent !== countText) countEl.textContent = countText;
    if (!people.length) {
      listEl.innerHTML = '<div class="row"><dt class="muted small">' + t("people.empty") + '</dt><dd class="row__val">–</dd></div>';
      return;
    }
    listEl.innerHTML = people.map(p => {
      const tone = TONE[p.status] || "idle";
      const label = statusText("status.", p.status);
      const angles = "ESH " + fmtAngle(p.esh_angle) + " · " + fmtAngle(p.neck_angle) + " · " + fmtAngle(p.trunk_angle);
      return '<div class="row" data-tone="' + tone + '">'
        + '<dt><span><strong>' + t("people.item") + ' #' + p.id + '</strong><small class="mono">' + angles + '</small></span></dt>'
        + '<dd class="row__val"><span class="tag">' + label + '</span></dd></div>';
    }).join("");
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
      if (typeof s.snapshot_seq === "number" && s.snapshot_seq !== lastSnapSeq) {
        lastSnapSeq = s.snapshot_seq;
        loadSnapshots();
      }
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

    function say(k) { msgKey = k; setText("sound-status", t(k)); }
    function syncButton() { btn.setAttribute("aria-checked", String(enabled)); }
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

  // ---- ảnh chụp sai tư thế ----
  let snapshotsList = [];
  function formatSnapAngles(item) {
    return "ESH " + fmtAngle(item.esh_angle) + " · " + fmtAngle(item.neck_angle) + " · " + fmtAngle(item.trunk_angle);
  }
  function openSnapModal(item) {
    $("snap-modal-badge").textContent = statusText("status.", item.status);
    $("snap-modal-title").textContent = item.captured_at || "";
    $("snap-modal-img").src = item.url;
    $("snap-modal-img").alt = item.status + " " + (item.captured_at || "");
    $("snap-modal-meta").textContent = formatSnapAngles(item);
    $("snap-modal").hidden = false;
  }
  function closeSnapModal() { $("snap-modal").hidden = true; }
  function renderSnapshots() {
    const grid = $("snap-grid"), empty = $("snap-empty"), clearBtn = $("snap-clear");
    setText("snap-count", String(snapshotsList.length));
    empty.hidden = snapshotsList.length > 0;
    clearBtn.hidden = snapshotsList.length === 0;
    grid.textContent = "";
    snapshotsList.forEach(item => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "snap-card";
      btn.addEventListener("click", () => openSnapModal(item));

      const pic = document.createElement("img");
      pic.className = "snap-card__img";
      pic.src = item.url;
      pic.loading = "lazy";
      pic.alt = item.status + " " + (item.captured_at || "");

      const info = document.createElement("div");
      info.className = "snap-card__info";
      const top = document.createElement("div");
      top.className = "snap-card__top";
      const badge = document.createElement("span");
      badge.className = "snap-badge";
      badge.textContent = statusText("status.", item.status);
      const timeEl = document.createElement("span");
      timeEl.className = "mono small muted";
      timeEl.textContent = (item.captured_at || "").slice(11);
      top.append(badge, timeEl);

      const meta = document.createElement("div");
      meta.className = "mono small muted";
      meta.textContent = formatSnapAngles(item);

      info.append(top, meta);
      btn.append(pic, info);
      grid.appendChild(btn);
    });
  }
  async function loadSnapshots() {
    try {
      const r = await fetch("/api/snapshots", { cache: "no-store" });
      if (!r.ok) return;
      const data = await r.json();
      snapshotsList = Array.isArray(data.snapshots) ? data.snapshots : [];
      renderSnapshots();
    } catch (e) { /* bỏ qua khi offline */ }
  }
  $("snap-clear").addEventListener("click", async () => {
    try {
      await fetch("/api/snapshots", { method: "DELETE" });
      snapshotsList = [];
      renderSnapshots();
    } catch (e) { /* bỏ qua */ }
  });
  $("snap-modal-close").addEventListener("click", closeSnapModal);
  $("snap-modal-backdrop").addEventListener("click", closeSnapModal);
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("snap-modal").hidden) closeSnapModal(); });

  // ---- ngôn ngữ ----
  function syncLangButtons() {
    document.querySelectorAll("[data-lang]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === I18n.lang)));
  }
  document.querySelectorAll("[data-lang]").forEach(b => b.addEventListener("click", () => I18n.set(b.dataset.lang)));
  I18n.onChange(() => { syncLangButtons(); reminder.refreshText(); render(); renderSnapshots(); chart.schedule(); });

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
  $("host").textContent = location.host;  // vd 192.168.1.50:5000 – biết đang xem Pi nào
  I18n.apply();
  syncLangButtons();
  reminder.refreshText();
  render();
  chart.schedule();
  connectVideo();
  loadSnapshots();
  poll();
})();
