// P2 ex 5: HLS player with visible quality switching (hls.js, https://github.com/video-dev/hls.js,
// Apache-2.0). Shows every rendition of the master playlist, which one is playing now, and a
// log of each switch, so the adaptive streaming can be seen (and recorded as a GIF).
/* global Hls */
"use strict";

function mountPlayer(root, src, opts = {}) {
  root.innerHTML = `
    <div class="player">
      <div class="screen">
        <video controls playsinline muted></video>
        <div class="badge" title="rendition on screen now">-</div>
      </div>
      <div class="levels"><button data-level="-1" class="on">Auto (ABR)</button></div>
      <div class="stats"></div>
      <ol class="switchlog"></ol>
    </div>`;
  const videoEl = root.querySelector("video");
  const badge = root.querySelector(".badge");
  const levelsEl = root.querySelector(".levels");
  const stats = root.querySelector(".stats");
  const log = root.querySelector(".switchlog");
  const t0 = performance.now();
  const note = (txt) => {
    const li = document.createElement("li");
    li.textContent = `${((performance.now() - t0) / 1000).toFixed(1)} s  ${txt}`;
    log.prepend(li);
  };

  if (window.Hls && Hls.isSupported()) {
    // opts.buffer: seconds buffered ahead (hls.js default 30). A short buffer makes the ABR
    // react within one segment: useful to SEE the switching on a 20 s clip (ex 5 GIF).
    const hls = new Hls({ capLevelToPlayerSize: false, startLevel: 0,
      ...(opts.buffer ? { maxBufferLength: opts.buffer, maxMaxBufferLength: opts.buffer } : {}) });
    hls.loadSource(src);
    hls.attachMedia(videoEl);
    hls.on(Hls.Events.MANIFEST_PARSED, (_, data) => {
      data.levels.forEach((l, i) => {
        const b = document.createElement("button");
        b.dataset.level = i;
        b.textContent = `${l.height}p · ${Math.round(l.bitrate / 1000)} kbps`;
        levelsEl.appendChild(b);
      });
      note(`manifest: ${data.levels.length} renditions`);
      videoEl.play().catch(() => {});
    });
    levelsEl.addEventListener("click", (e) => {
      const lv = e.target.dataset.level;
      if (lv === undefined) return;
      // currentLevel switches at once (flushes the buffer); -1 gives control back to ABR
      hls.currentLevel = Number(lv);
      levelsEl.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === e.target));
      note(lv === "-1" ? "user: back to Auto" : `user: force ${e.target.textContent}`);
    });
    hls.on(Hls.Events.LEVEL_SWITCHED, (_, d) => {
      const l = hls.levels[d.level];
      badge.textContent = `${l.height}p`;
      badge.classList.remove("flash"); void badge.offsetWidth; badge.classList.add("flash");
      note(`switched to ${l.height}p (${Math.round(l.bitrate / 1000)} kbps)`);
    });
    setInterval(() => {
      const bw = hls.bandwidthEstimate ? (hls.bandwidthEstimate / 1e6).toFixed(1) : "-";
      const buf = videoEl.buffered.length
        ? (videoEl.buffered.end(videoEl.buffered.length - 1) - videoEl.currentTime).toFixed(1) : 0;
      stats.textContent = `estimated bandwidth ${bw} Mbps · buffer ${buf} s · ` +
        `${videoEl.videoWidth}x${videoEl.videoHeight} · mode ${hls.autoLevelEnabled ? "auto" : "manual"}`;
    }, 500);
    hls.on(Hls.Events.ERROR, (_, d) => { if (d.fatal) note(`fatal error: ${d.details}`); });
  } else if (videoEl.canPlayType("application/vnd.apple.mpegurl")) {
    videoEl.src = src;  // Safari plays HLS natively (no level control from JS)
    note("native HLS (Safari): switching is automatic and not visible here");
  } else {
    note("this browser cannot play HLS");
  }
}
