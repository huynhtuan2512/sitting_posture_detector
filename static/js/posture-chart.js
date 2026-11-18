/* Biểu đồ đường 3 góc, vẽ bằng canvas, KHÔNG dùng thư viện/CDN (Pi thường chạy trong mạng LAN không có internet).
   Điểm có giá trị null tạo khoảng trống trên đường (không vẽ 0).
   Ba đường khác nhau cả màu lẫn kiểu nét (liền / đứt / chấm) để không chỉ dựa vào màu. */
(function () {
  const SERIES = [
    { key: "esh",   color: "--chart-1", dash: [] },
    { key: "neck",  color: "--chart-2", dash: [7, 4] },
    { key: "trunk", color: "--chart-3", dash: [2, 3] }
  ];
  const Y_MAX = 180, Y_STEP = 45;

  function PostureChart(canvas, windowMs) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.windowMs = windowMs;
    this.points = [];            // {t, esh, neck, trunk}
    this._raf = 0;
    const redraw = () => this.schedule();
    if (window.ResizeObserver) new ResizeObserver(redraw).observe(canvas);
    else window.addEventListener("resize", redraw);
  }

  PostureChart.prototype.push = function (p) {
    this.points.push(p);
    const cutoff = p.t - this.windowMs;
    while (this.points.length && this.points[0].t < cutoff) this.points.shift();
    this.schedule();
  };

  PostureChart.prototype.schedule = function () {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = 0; this.draw(); });
  };

  PostureChart.prototype.draw = function () {
    const c = this.canvas, ctx = this.ctx;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight;
    if (!w || !h) return;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const css = getComputedStyle(document.documentElement);
    const v = name => css.getPropertyValue(name).trim();
    const padL = 36, padR = 8, padT = 8, padB = 22;
    const pw = w - padL - padR, ph = h - padT - padB;
    const y = val => padT + ph * (1 - Math.min(Math.max(val, 0), Y_MAX) / Y_MAX);

    ctx.font = "11px " + v("--font");
    ctx.textBaseline = "middle";
    ctx.lineWidth = 1;
    // lưới ngang + nhãn trục Y
    for (let a = 0; a <= Y_MAX; a += Y_STEP) {
      ctx.strokeStyle = v("--chart-grid");
      ctx.beginPath(); ctx.moveTo(padL, Math.round(y(a)) + .5); ctx.lineTo(w - padR, Math.round(y(a)) + .5); ctx.stroke();
      ctx.fillStyle = v("--text-muted"); ctx.textAlign = "right";
      ctx.fillText(a + "°", padL - 6, y(a));
    }
    // nhãn trục X: mỗi phút một mốc, ô hẹp thì chỉ ghi hai đầu
    const now = this.points.length ? this.points[this.points.length - 1].t : performance.now();
    const mins = Math.round(this.windowMs / 60000);
    const unit = window.I18n ? I18n.t("chart.min") : "m";
    ctx.textBaseline = "alphabetic"; ctx.fillStyle = v("--text-muted");
    for (let m = mins; m >= 1; m--) {
      if (pw < 360 && m !== mins) continue;
      const tx = padL + pw * (1 - m / mins);
      ctx.textAlign = m === mins ? "left" : "center";
      ctx.fillText("-" + m + " " + unit, tx, h - 5);
    }
    ctx.textAlign = "right"; ctx.fillText(window.I18n ? I18n.t("chart.now") : "Now", w - padR, h - 5);

    if (!this.points.length) {
      ctx.fillStyle = v("--text-muted"); ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(window.I18n ? I18n.t("chart.empty") : "…", padL + pw / 2, padT + ph / 2);
      return;
    }
    const x = t => padL + pw * (1 - (now - t) / this.windowMs);
    const gapMs = 2500; // khoảng trống > 2.5 s (mất dữ liệu) thì ngắt đường

    ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.lineCap = "round";
    SERIES.forEach(s => {
      ctx.strokeStyle = v(s.color); ctx.setLineDash(s.dash);
      ctx.beginPath();
      let pen = false, prevT = 0;
      this.points.forEach(p => {
        const val = p[s.key];
        if (val == null || (pen && p.t - prevT > gapMs)) { pen = false; }
        if (val == null) return;
        if (!pen) { ctx.moveTo(x(p.t), y(val)); pen = true; } else { ctx.lineTo(x(p.t), y(val)); }
        prevT = p.t;
      });
      ctx.stroke();
    });
    ctx.setLineDash([]);
  };

  window.PostureChart = PostureChart;
})();
