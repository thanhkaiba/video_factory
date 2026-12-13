// The timeline page (/timeline/<video>): the owner's editor for one video (2026-12-13). The shots in order with what is
// seen (clip, else picture, else sketch) and heard (each shot's own sound, the recorded lines, music, effects), played
// together; one shot open on the right: its lines, prompts (copy for Flow), versions, the owner's ok / fault mark, an
// upload slot and the picture tools (erase, recolor, tone, Flow edit). Finishing (badge, subtitles, colour, music,
// title) is previewed over the player exactly where the export puts it. Data: /api/timeline/<id> (app/timeline_api.py).
(() => {
  const VID = Number(location.pathname.split("/").filter(Boolean).pop());
  const API = `/api/timeline/${VID}`;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mmss = (s) => { s = Math.max(0, s || 0); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; };
  const say = (m, bad) => { const t = $("toast"); t.textContent = m; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false; clearTimeout(say.k); say.k = setTimeout(() => (t.hidden = true), bad ? 7000 : 3500); };
  async function api(path, body, form) {
    const r = await fetch(API + path, body === undefined && !form ? {} : form ? { method: "POST", body: form } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || r.statusText);
    return j;
  }

  let D = null;          // the timeline
  let sel = 0;           // the open shot
  let t = 0;             // the play position, seconds
  let playing = false;
  let pxs = 12;          // pixels per second on the timeline
  let tab = "shot";
  const V = $("v"), I = $("i");
  const asrc = new Audio(); asrc.preload = "auto";     // a part drawn to another clip's sound (H3 to Flow's voices)
  const music = new Audio(); music.preload = "auto";
  const voices = new Map();                            // line url -> Audio

  // ------------------------------------------------------------------ loading
  async function load(keepT = true) {
    const d = await api("");
    D = d;
    document.title = `Timeline · ${D.publish.title || "video " + VID}`;
    $("title").textContent = D.publish.title || `Video ${VID}`;
    $("back").href = `/#/v/${VID}`;
    if (D.music.url && music.src !== location.origin + D.music.url) music.src = D.music.url;
    if (!keepT) t = 0;
    drawTimeline(); drawChips(); openShot(Math.min(sel, D.shots.length - 1), false); drawWatermark(); paint(true);
    watchTasks();
  }
  function setDoc(d) { D = d; drawTimeline(); drawChips(); openShot(sel, false); drawWatermark(); paint(true); }

  function drawChips() {
    const s = D.summary;
    $("chips").innerHTML = `<span class="chip"><b>${s.shots}</b> cảnh · ${mmss(D.total)}</span><span class="chip"><b>${s.with_clip}</b> có clip</span>` +
      `<span class="chip"><b>${s.ok}</b> đã duyệt</span>` + (s.bad ? `<span class="chip" style="color:var(--bad)"><b>${s.bad}</b> lỗi</span>` : "") +
      (s.stale ? `<span class="chip" style="color:var(--warn)"><b>${s.stale}</b> clip cũ</span>` : "");
  }

  // ------------------------------------------------------------------ the timeline strip
  function status(s) {
    if (s.clip && s.clip.stale) return ["stale", "clip cũ"];
    const k = s.media === "clip" ? "clip" : "picture";
    const v = (s.ok || {})[k];
    return v === "ok" ? ["ok", "✓"] : v === "bad" ? ["bad", "lỗi"] : ["todo", "chờ duyệt"];
  }
  function shown(s) {
    const f = $("filter").value;
    if (f === "all") return true;
    const [st] = status(s);
    return f === "todo" ? st === "todo" : f === "bad" ? st === "bad" : f === "stale" ? st === "stale" : s.media !== "clip";
  }
  function drawTimeline() {
    const W = Math.ceil(D.total * pxs) + 200;
    for (const id of ["lane-v", "lane-a", "lane-m"]) $(id).style.width = W + "px";
    $("ruler").style.width = W + "px";
    const step = pxs > 30 ? 5 : pxs > 10 ? 15 : pxs > 4 ? 30 : 60;
    let r = "";
    for (let x = 0; x <= D.total; x += step) r += `<span style="left:${x * pxs}px">${mmss(x)}</span>`;
    $("ruler").innerHTML = r;
    $("lane-v").innerHTML = D.shots.map((s, i) => {
      const [st, txt] = status(s);
      const kind = { clip: "🎞", picture: "🖼", sketch: "✏️", none: "∅" }[s.media];
      return `<div class="clipcard${i === sel ? " sel" : ""}${shown(s) ? "" : " dim"}" data-i="${i}" style="left:${s.start * pxs}px;width:${Math.max(3, s.dur * pxs - 2)}px;background-image:url('${s.media === "none" ? "" : s.thumb}')" title="${esc(s.id)} · ${s.dur.toFixed(1)} s">` +
        (s.dur * pxs > 34 ? `<span class="id">${esc(s.id)}</span><span class="kind">${kind}</span>` : "") + (s.dur * pxs > 60 ? `<span class="st ${st}">${txt}</span>` : "") + "</div>";
    }).join("");
    const narr = new Set(D.shots.flatMap((s) => (s.lines || []).filter((l) => l.narr).map((l) => l.url)));
    $("lane-a").innerHTML = D.voice.map((l) => `<div class="vblock${narr.has(l.url) ? "" : " char"}" style="left:${l.at * pxs}px;width:${Math.max(2, l.dur * pxs)}px" title="${narr.has(l.url) ? "lời dẫn" : "lời nhân vật"}"></div>`).join("");
    $("lane-m").innerHTML = (D.music.url ? `<div class="mblock" style="left:0;width:${D.total * pxs}px">♪ nhạc ${Math.round((D.music.level || 0) * 100)}%</div>` : "") +
      (D.sfx || []).map((e) => `<div class="mblock fx" style="left:${e.at * pxs}px;width:${Math.max(30, 60)}px">tiếng động</div>`).join("");
  }
  $("lane-v").addEventListener("click", (e) => { const c = e.target.closest(".clipcard"); if (c) { openShot(+c.dataset.i); seek(D.shots[+c.dataset.i].start + 0.01); } });
  $("ruler").addEventListener("click", (e) => { const r = $("ruler").getBoundingClientRect(); seek((e.clientX - r.left) / pxs); });
  $("zoom").addEventListener("input", (e) => { pxs = +e.target.value; drawTimeline(); paint(true); });
  $("filter").addEventListener("change", drawTimeline);
  // a picture or a clip dropped onto a shot goes up as its new version
  $("lane-v").addEventListener("dragover", (e) => { const c = e.target.closest(".clipcard"); if (c) { e.preventDefault(); document.querySelectorAll(".clipcard.over").forEach((x) => x.classList.remove("over")); c.classList.add("over"); } });
  $("lane-v").addEventListener("drop", (e) => { const c = e.target.closest(".clipcard"); if (!c) return; e.preventDefault(); c.classList.remove("over"); const f = e.dataTransfer.files[0]; if (f) upload(D.shots[+c.dataset.i].id, f); });

  // ------------------------------------------------------------------ playing
  const shotAt = (x) => { let i = D.shots.findIndex((s) => x < s.start + s.dur); return i < 0 ? D.shots.length - 1 : i; };
  function partAt(s, off) {
    let a = 0;
    for (const p of s.play) { if (off < a + p.dur || p === s.play[s.play.length - 1]) return [p, off - a]; a += p.dur; }
    return [null, 0];
  }
  const muted = (s, off) => (s.sound?.mute || []).some(([a, b]) => off >= a && off < b);
  function seek(x) { t = Math.max(0, Math.min(D.total - 0.01, x)); for (const a of voices.values()) a.pause(); paint(true); }
  function sync(el, want, hard) { if (hard || Math.abs(el.currentTime - want) > 0.3) { try { el.currentTime = want; } catch (e) { /* not loaded yet */ } } }
  function paint(hard) {
    if (!D) return;
    const i = shotAt(t), s = D.shots[i], off = t - s.start;
    if (i !== sel && playing) openShot(i, false);
    const [p, poff] = s.play.length ? partAt(s, off) : [null, 0];
    const own = s.sound?.own !== false;
    if (p && !p.image) {
      const src = location.origin + p.src;
      if (V.src !== src) { V.src = p.src; hard = true; }
      V.style.display = ""; I.style.display = "none"; $("nomedia").style.display = "none";
      sync(V, Math.min(poff, Math.max(0, (V.duration || 99) - 0.05)), hard);
      V.volume = own && !p.asrc && !muted(s, off) ? Math.min(1, p.gain ?? 1) : 0;
      if (playing && V.paused) V.play().catch(() => {}); if (!playing && !V.paused) V.pause();
    } else {
      if (!V.paused) V.pause();
      V.style.display = "none";
      if (p) { if (I.getAttribute("src") !== p.src) I.src = p.src; I.style.display = ""; $("nomedia").style.display = "none"; const z = 1 + 0.06 * Math.min(1, off / Math.max(0.1, s.dur)); I.style.transform = `scale(${z})`; }
      else { I.style.display = "none"; $("nomedia").style.display = ""; }
    }
    if (p && p.asrc && own) {   // the sound this part was drawn to
      const src = location.origin + p.asrc;
      if (asrc.src !== src) { asrc.src = p.asrc; hard = true; }
      sync(asrc, p.ass + poff, hard); asrc.volume = muted(s, off) ? 0 : 1;
      if (playing && asrc.paused) asrc.play().catch(() => {});
    } else if (!asrc.paused) asrc.pause();
    if (!playing && !asrc.paused) asrc.pause();
    // the recorded lines
    for (const l of D.voice) {
      const inside = t >= l.at && t < l.at + l.dur;
      let a = voices.get(l.url);
      if (inside && playing) {
        if (!a) { a = new Audio(l.url); voices.set(l.url, a); }
        if (a.paused) { sync(a, t - l.at, true); a.play().catch(() => {}); } else sync(a, t - l.at, hard);
      } else if (a && !a.paused) a.pause();
    }
    // music, lowered under speech
    if (D.music.url) {
      const talking = D.shots.some((x) => (x.lines || []).some((l) => t >= x.start + l.at && t < x.start + l.at + l.dur));
      music.volume = Math.min(1, (D.music.level || 0.16) * (talking ? D.music.duck || 0.45 : 1) * 2.5);
      if (playing) { if (music.paused) { sync(music, t, true); music.play().catch(() => {}); } else sync(music, t, hard); } else if (!music.paused) music.pause();
    }
    // subtitles, as the export shows them
    const sub = D.finish.subs;
    let line = "";
    for (const x of D.shots) for (const l of x.lines || []) if (t >= x.start + l.at && t < x.start + l.at + l.dur) line = l.text;
    const el = $("subs");
    el.style.display = sub.on ? "" : "none";
    el.textContent = line;
    const box = $("screen").getBoundingClientRect(), fit = fitRect(box);
    el.style.top = fit.y + fit.h * sub.y + "px"; el.style.fontSize = fit.h * sub.size + "px"; el.style.left = fit.x + fit.w * 0.05 + "px"; el.style.right = box.width - fit.x - fit.w * 0.95 + "px";
    placeWatermark(fit);
    $("time").textContent = `${mmss(t)} / ${mmss(D.total)}`;
    $("shotlabel").textContent = `${s.id} · ${{ clip: "clip", picture: "ảnh", sketch: "phác hoạ", none: "trống" }[s.media]}${s.clip?.stale ? " · clip cũ" : ""}`;
    $("playhead").style.left = 70 + t * pxs + "px";
    if (playing) { const tl = $("tl"), x = 70 + t * pxs; if (x < tl.scrollLeft + 80 || x > tl.scrollLeft + tl.clientWidth - 80) tl.scrollLeft = x - 200; }
    const c = D.finish.color, warm = c.warm || 0;
    $("screen").style.filter = `brightness(${1 + (c.bright || 0)}) contrast(${c.contrast ?? 1}) saturate(${c.sat ?? 1})${warm > 0 ? ` sepia(${warm * 0.25})` : warm < 0 ? ` hue-rotate(${warm * 12}deg)` : ""}`;
  }
  function fitRect(box) {   // where a 16:9 picture sits inside the screen
    const [W, H] = D.size || [1280, 720], k = Math.min(box.width / W, box.height / H);
    return { x: (box.width - W * k) / 2, y: (box.height - H * k) / 2, w: W * k, h: H * k };
  }
  let last = 0;
  function loop(now) {
    if (playing) { t += (now - last) / 1000; if (t >= D.total) { t = D.total - 0.01; play(false); } paint(false); }
    last = now; requestAnimationFrame(loop);
  }
  requestAnimationFrame((n) => { last = n; loop(n); });
  function play(on = !playing) {
    playing = on; $("b-play").textContent = on ? "⏸" : "▶";
    if (!on) { V.pause(); asrc.pause(); music.pause(); for (const a of voices.values()) a.pause(); }
    paint(true);
  }
  $("b-play").onclick = () => play();
  $("b-prev").onclick = () => { const i = Math.max(0, shotAt(t) - (t - D.shots[shotAt(t)].start < 0.5 ? 1 : 0)); openShot(i); seek(D.shots[i].start + 0.01); };
  $("b-next").onclick = () => { const i = Math.min(D.shots.length - 1, shotAt(t) + 1); openShot(i); seek(D.shots[i].start + 0.01); };
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.code === "Space") { e.preventDefault(); play(); }
    if (e.key === "ArrowLeft") $("b-prev").click();
    if (e.key === "ArrowRight") $("b-next").click();
  });
  window.addEventListener("resize", () => paint(false));

  // ------------------------------------------------------------------ the watermark, dragged where it goes
  function drawWatermark() { const w = D.finish.watermark; $("wm").src = w.url || ""; }
  function placeWatermark(fit) {
    const w = D.finish.watermark, el = $("wm");
    if (!w.on || !w.url) { el.style.display = "none"; return; }
    el.style.display = "block"; el.style.left = fit.x + fit.w * w.x + "px"; el.style.top = fit.y + fit.h * w.y + "px";
    el.style.height = fit.h * w.h + "px"; el.style.opacity = w.opacity;
  }
  $("wm").addEventListener("pointerdown", (e) => {
    e.preventDefault(); const el = $("wm"); el.setPointerCapture(e.pointerId);
    const fit = fitRect($("screen").getBoundingClientRect()), w = D.finish.watermark, x0 = e.clientX, y0 = e.clientY, a = w.x, b = w.y;
    el.onpointermove = (m) => { w.x = Math.max(0, Math.min(0.95, a + (m.clientX - x0) / fit.w)); w.y = Math.max(0, Math.min(0.95, b + (m.clientY - y0) / fit.h)); placeWatermark(fit); };
    el.onpointerup = () => { el.onpointermove = null; saveFinish({ finish: { watermark: { x: +w.x.toFixed(4), y: +w.y.toFixed(4) } } }, true); };
  });

  // ------------------------------------------------------------------ the open shot
  function openShot(i, scroll = true) {
    sel = Math.max(0, i);
    document.querySelectorAll(".clipcard.sel").forEach((c) => c.classList.remove("sel"));
    const card = document.querySelector(`.clipcard[data-i="${sel}"]`);
    if (card) { card.classList.add("sel"); if (scroll) { const tl = $("tl"); const x = card.offsetLeft; if (x < tl.scrollLeft || x > tl.scrollLeft + tl.clientWidth - 100) tl.scrollLeft = x - 150; } }
    drawInspector();
  }
  const tabs = [["shot", "Cảnh"], ["fix", "Sửa ảnh"], ["prompt", "Prompt"]];
  function verStrip(s, kind) {
    const k = s[kind] || { versions: [] };
    if (!k.versions.length) return `<div class="meta">chưa có</div>`;
    return `<div class="versions">` + k.versions.map((v, j) => `<div class="ver${j === k.cur ? " cur" : ""}" data-kind="${kind}" data-j="${j}" title="${esc(v.from)} ${esc(v.note || "")}">` +
      (kind === "clip" ? `<img src="${s.thumb}">` : `<img src="${v.url}" loading="lazy">`) + `<span>${j + 1}. ${esc({ flow: "Flow", upload: "tải lên", erase: "xoá vật", recolor: "đổi màu", tone: "chỉnh màu", flow_edit: "sửa Flow", h3: "H3", app: "app", pictures: "ảnh" }[v.from] || v.from)}</span></div>`).join("") + "</div>";
  }
  function verdict(s, kind) {
    const v = (s.ok || {})[kind] || "";
    return `<div class="row"><b style="width:44px">${kind === "clip" ? "Clip" : "Ảnh"}</b><button class="ok${v === "ok" ? " on" : ""}" data-v="${kind}:ok">✓ Duyệt</button><button class="bad${v === "bad" ? " on" : ""}" data-v="${kind}:bad">✗ Lỗi</button>` +
      (kind === "clip" && s.clip?.stale ? `<span class="warn">ảnh đã sửa sau khi quay clip này</span>` : "") + "</div>";
  }
  function drawInspector() {
    const s = D.shots[sel]; if (!s) return;
    const lines = (s.lines || []).map((l) => `<div class="line"><div class="who">${esc(l.narr ? "Lời dẫn" : l.who)} · ${(+l.at).toFixed(1)} s</div>${esc(l.text)}${l.url ? ` <a href="#" data-say="${esc(l.url)}">▶</a>` : ""}</div>`).join("") || `<div class="meta">không có lời</div>`;
    let body = "";
    if (tab === "shot") {
      body = `${verdict(s, "picture")}${s.clip?.versions?.length ? verdict(s, "clip") : ""}
        <textarea id="note" rows="2" placeholder="Ghi chú lỗi cho cảnh này (ví dụ: tay thừa, sai áo)">${esc(s.note || "")}</textarea>
        <h3>Lời trong cảnh</h3>${lines}
        <h3>Ảnh (${s.picture?.versions?.length || 0} bản)</h3>${verStrip(s, "picture")}
        <h3>Clip (${s.clip?.versions?.length || 0} bản)</h3>${verStrip(s, "clip")}
        ${s.sketch_url ? `<h3>Phác hoạ</h3><img src="${s.sketch_url}" style="width:100%;border-radius:6px" loading="lazy">` : ""}
        <h3>Thêm ảnh / clip</h3><div class="drop" id="drop">Kéo thả ảnh hoặc clip vào đây (hoặc vào cảnh trên timeline), hay bấm để chọn file<input type="file" id="file" accept="image/*,video/*" hidden></div>
        <div class="row meta">Dài ${s.dur.toFixed(2)} s · tiếng của clip: <label><input type="checkbox" id="own" ${s.sound?.own !== false ? "checked" : ""}> dùng</label></div>`;
    } else if (tab === "prompt") {
      const blk = (name, txt) => txt ? `<h3>${name}</h3><div class="prompt"><button class="copy" data-copy="${esc(txt)}">Copy</button>${esc(txt)}</div>` : "";
      body = blk("Prompt Flow (cả clip)", s.prompt.flow) + blk("Ảnh", s.prompt.picture) + blk("Chuyển động", s.prompt.motion) +
        (s.prompt.flow ? `<h3>Tạo clip trên Flow</h3><div class="row"><span class="meta">Tốn credit. Trần:</span><input type="number" id="cap" value="${Math.ceil(s.dur * 3 * 1.2)}" style="width:70px"><button id="b-flowclip">🎬 Tạo clip</button></div>` : "") +
        `<p class="meta">Tự vẽ trên Flow: copy prompt, dán vào Flow, tải ảnh/clip về rồi kéo thả vào cảnh này.</p>`;
    } else if (tab === "fix") body = fixPanel(s);
    $("inspector").innerHTML = `<h2>${esc(s.id)} <span class="meta">· cảnh ${s.scenes.join(", ")} · ${mmss(s.start)}–${mmss(s.start + s.dur)}</span></h2><div class="meta">${esc(s.place || "")} ${s.chapter ? "· " + esc(s.chapter) : ""}</div>` +
      `<div class="tabs">${tabs.map(([k, n]) => `<button data-tab="${k}" class="${tab === k ? "on" : ""}">${n}</button>`).join("")}</div>` + body + tasksHtml(s.id);
    wireInspector(s);
  }
  function wireInspector(s) {
    const box = $("inspector");
    box.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => { tab = b.dataset.tab; drawInspector(); }));
    box.querySelectorAll("[data-v]").forEach((b) => (b.onclick = async () => {
      const [kind, v] = b.dataset.v.split(":"); const cur = (s.ok || {})[kind];
      setDoc(await api(`/shot/${s.id}`, { ok: { [kind]: cur === v ? "" : v }, note: $("note")?.value }));
    }));
    if ($("note")) $("note").onchange = async () => setDoc(await api(`/shot/${s.id}`, { note: $("note").value }));
    box.querySelectorAll(".ver").forEach((v) => (v.onclick = async () => setDoc(await api(`/shot/${s.id}`, { cur: { [v.dataset.kind]: +v.dataset.j } }))));
    box.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => { navigator.clipboard.writeText(b.dataset.copy).then(() => say("Đã copy")); }));
    box.querySelectorAll("[data-say]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); new Audio(a.dataset.say).play(); }));
    if ($("own")) $("own").onchange = async () => setDoc(await api(`/shot/${s.id}`, { sound: { own: $("own").checked } }));
    const drop = $("drop");
    if (drop) {
      drop.onclick = () => $("file").click();
      $("file").onchange = () => $("file").files[0] && upload(s.id, $("file").files[0]);
      drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
      drop.ondragleave = () => drop.classList.remove("over");
      drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); e.dataTransfer.files[0] && upload(s.id, e.dataTransfer.files[0]); };
    }
    if ($("b-flowclip")) $("b-flowclip").onclick = async () => {
      const cap = +$("cap").value;
      if (!confirm(`Tạo clip ${s.id} trên Flow, tối đa ${cap} credit?`)) return;
      try { await api(`/shot/${s.id}/flow_clip`, { confirm: true, max_credits: cap }); say("Đã gửi lên Flow"); watchTasks(); } catch (e) { say(e.message, true); }
    };
    if (tab === "fix") wireFix(s);
  }
  async function upload(sid, f) {
    const kind = f.type.startsWith("video") ? "clip" : "picture";
    const fd = new FormData(); fd.append("kind", kind); fd.append("file", f);
    say(`Đang tải ${kind === "clip" ? "clip" : "ảnh"} lên ${sid}...`);
    try { setDoc(await api(`/shot/${sid}/upload`, undefined, fd)); say(`Đã thêm ${kind === "clip" ? "clip" : "ảnh"} cho ${sid}`); } catch (e) { say(e.message, true); }
  }

  // ------------------------------------------------------------------ picture tools
  let brush = 28, fixTool = "erase";
  function fixPanel(s) {
    const p = s.picture?.versions?.[s.picture.cur];
    if (!p) return `<p class="meta">Cảnh này chưa có ảnh. Thêm ảnh ở thẻ Cảnh (kéo thả) rồi sửa ở đây.</p>`;
    const T = [["erase", "🧽 Xoá vật"], ["recolor", "🎨 Đổi màu vùng"], ["flow", "✨ Sửa bằng lời (Flow)"], ["tone", "☀ Màu cả ảnh"]];
    return `<div class="row">${T.map(([k, n]) => `<button data-tool="${k}" class="${fixTool === k ? "primary" : ""}">${n}</button>`).join("")}</div>
      <div class="editor" id="ed"><img id="edimg" src="${p.url}"><canvas id="edcv"></canvas></div>
      ${fixTool === "tone" ? "" : `<div class="row"><span class="meta">Cọ</span><input type="range" id="brush" min="6" max="120" value="${brush}"><button id="b-clear">Xoá nét</button></div>`}
      ${fixTool === "erase" ? `<p class="meta">Tô lên vật cần xoá (tay thừa, người lạ, chữ...). Chạy trên máy này, vài giây.</p><button class="primary" id="b-apply">Xoá phần đã tô</button>` : ""}
      ${fixTool === "recolor" ? `<p class="meta">Tô vùng (áo, tóc...), chọn màu mới. Nếp gấp, bóng đổ giữ nguyên.</p>
        <div class="row"><label class="row">Màu mới <input type="color" id="to" value="#8a3b2e"></label><label class="row"><input type="checkbox" id="useTo" checked> dùng màu này</label></div>
        <div class="row"><span class="meta" style="width:70px">Xoay màu</span><input type="range" id="hue" min="-180" max="180" value="0"></div>
        <div class="row"><span class="meta" style="width:70px">Độ đậm</span><input type="range" id="rsat" min="0" max="2" step="0.05" value="1"></div>
        <div class="row"><span class="meta" style="width:70px">Sáng</span><input type="range" id="rlight" min="0.3" max="1.7" step="0.05" value="1"></div>
        <button class="primary" id="b-apply">Đổi màu vùng đã tô</button>` : ""}
      ${fixTool === "flow" ? `<p class="meta">Viết cần sửa gì (thêm vật, đổi trang phục, đổi tóc, hướng nhìn...). Có tô vùng thì chỉ giữ thay đổi trong vùng đó, phần còn lại giữ nguyên ảnh gốc. Flow Edit: 0 credit, khoảng 1 phút.</p>
        <textarea id="words" rows="3" placeholder="Ví dụ: change her shirt to a faded indigo cotton shirt"></textarea><button class="primary" id="b-apply">Gửi Flow sửa</button>` : ""}
      ${fixTool === "tone" ? `<p class="meta">Chỉnh màu riêng ảnh này (màu cả phim ở Hoàn thiện).</p>
        ${[["bright", "Sáng", -0.5, 0.5, 0.02, 0], ["contrast", "Tương phản", 0.5, 1.5, 0.02, 1], ["sat", "Đậm màu", 0, 2, 0.05, 1], ["warm", "Ấm / lạnh", -1, 1, 0.05, 0]].map(([k, n, a, b, st, v]) =>
          `<div class="row"><span class="meta" style="width:80px">${n}</span><input type="range" id="t-${k}" min="${a}" max="${b}" step="${st}" value="${v}"></div>`).join("")}
        <button class="primary" id="b-apply">Lưu bản chỉnh màu</button>` : ""}
      <p class="meta">Mỗi lần sửa thành một bản mới; bản cũ vẫn còn ở thẻ Cảnh.${s.clip?.versions?.length ? " <span class='warn'>Cảnh đã có clip: sửa ảnh xong clip thành \"cũ\", muốn đổi phải quay lại (tốn credit).</span>" : ""}</p>`;
  }
  function wireFix(s) {
    document.querySelectorAll("[data-tool]").forEach((b) => (b.onclick = () => { fixTool = b.dataset.tool; drawInspector(); }));
    const img = $("edimg"), cv = $("edcv"); if (!img) return;
    let drew = false;
    const ready = () => { cv.width = img.naturalWidth; cv.height = img.naturalHeight; };
    img.complete ? ready() : (img.onload = ready);
    const ctx = cv.getContext("2d");
    if (fixTool !== "tone") {
      let down = false;
      const at = (e) => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * cv.width / r.width, (e.clientY - r.top) * cv.height / r.height, cv.width / r.width]; };
      cv.onpointerdown = (e) => { down = true; cv.setPointerCapture(e.pointerId); dot(e); };
      cv.onpointermove = (e) => down && dot(e);
      cv.onpointerup = () => (down = false);
      function dot(e) { const [x, y, k] = at(e); ctx.fillStyle = "rgba(255,40,80,0.55)"; ctx.beginPath(); ctx.arc(x, y, brush * k / 2, 0, 7); ctx.fill(); drew = true; }
      if ($("brush")) $("brush").oninput = (e) => (brush = +e.target.value);
      if ($("b-clear")) $("b-clear").onclick = () => { ctx.clearRect(0, 0, cv.width, cv.height); drew = false; };
    } else {
      const live = () => { const v = (k) => +$("t-" + k).value; img.style.filter = `brightness(${1 + v("bright")}) contrast(${v("contrast")}) saturate(${v("sat")})${v("warm") > 0 ? ` sepia(${v("warm") * 0.3})` : ""}`; };
      document.querySelectorAll("[id^=t-]").forEach((r) => (r.oninput = live));
    }
    const mask = () => new Promise((ok) => {   // the strokes as a black-and-white PNG the picture's size
      const m = document.createElement("canvas"); m.width = cv.width; m.height = cv.height;
      const c = m.getContext("2d"); c.fillStyle = "#000"; c.fillRect(0, 0, m.width, m.height);
      const d = ctx.getImageData(0, 0, cv.width, cv.height), o = c.getImageData(0, 0, m.width, m.height);
      for (let i = 3; i < d.data.length; i += 4) if (d.data[i] > 10) { o.data[i - 3] = o.data[i - 2] = o.data[i - 1] = 255; }
      c.putImageData(o, 0, 0); m.toBlob(ok, "image/png");
    });
    const btn = $("b-apply"); if (!btn) return;
    btn.onclick = async () => {
      const fd = new FormData();
      try {
        btn.disabled = true;
        if (fixTool === "flow") {
          const w = $("words").value.trim(); if (!w) return say("Viết cần sửa gì", true);
          fd.append("words", w); if (drew) fd.append("mask", await mask(), "mask.png");
          await api(`/shot/${s.id}/flow_edit`, undefined, fd); say("Đã gửi Flow, khoảng 1 phút..."); watchTasks(); return;
        }
        if (fixTool !== "tone" && !drew) return say("Tô vùng cần sửa trước", true);
        fd.append("tool", fixTool);
        const pr = fixTool === "tone" ? { bright: +$("t-bright").value, contrast: +$("t-contrast").value, sat: +$("t-sat").value, warm: +$("t-warm").value }
          : fixTool === "recolor" ? { hue: +$("hue").value, sat: +$("rsat").value, light: +$("rlight").value, to: $("useTo").checked ? $("to").value : "" } : {};
        fd.append("params", JSON.stringify(pr));
        if (fixTool !== "tone") fd.append("mask", await mask(), "mask.png");
        say(fixTool === "erase" ? "Đang xoá..." : "Đang sửa...");
        setDoc(await api(`/shot/${s.id}/fix`, undefined, fd)); say("Xong: bản mới đã thành bản đang dùng");
      } catch (e) { say(e.message, true); } finally { btn.disabled = false; }
    };
  }

  // ------------------------------------------------------------------ background jobs (export, Flow, upload)
  let watching = null;
  function tasksHtml(sid) {
    const ts = (D.tasks || []).filter((x) => !sid || x.shot === sid || !x.shot);
    return ts.length ? `<h3>Việc đang chạy</h3>` + ts.map(taskHtml).join("") : "";
  }
  function taskHtml(x) {
    const name = { export: "Xuất video", preview: "Xem thử", flow_edit: "Flow sửa ảnh", flow_clip: "Flow tạo clip", publish_youtube: "Đăng YouTube", publish_facebook: "Đăng Facebook" }[x.kind] || x.kind;
    const res = x.result || {};
    return `<div class="task"><b>${name}</b>${x.shot ? " · " + esc(x.shot) : ""} · ${x.state === "running" ? "đang chạy" : x.state === "done" ? "xong" : "<span style='color:var(--bad)'>lỗi</span>"}
      <div class="bar"><i style="width:${Math.round(x.progress * 100)}%"></i></div>${x.error ? `<div style="color:var(--bad)">${esc(x.error)}</div>` : ""}
      ${res.url ? `<a class="dl" href="${esc(res.url)}" target="_blank">${esc(res.url)}</a>` : ""}<pre>${esc((x.log || []).slice(-4).join("\n"))}</pre></div>`;
  }
  async function watchTasks() {
    if (watching) return;
    watching = setInterval(async () => {
      const ids = (D.tasks || []).filter((x) => x.state === "running").map((x) => x.id);
      const fresh = await api("").catch(() => null);
      if (!fresh) return;
      const was = new Set(ids), done = (fresh.tasks || []).filter((x) => was.has(x.id) && x.state !== "running");
      D.tasks = fresh.tasks;
      if (done.length) { setDoc(fresh); for (const x of done) say(x.state === "done" ? `${x.kind}: xong` : `${x.kind}: ${x.error}`, x.state !== "done"); if (!$("drawer").hidden) drawer(drawerKind); }
      else { const box = $("inspector").querySelectorAll(".task"); if (box.length || D.tasks.length) drawInspector(); if (!$("drawer").hidden && drawerKind !== "finish") drawer(drawerKind); }
      if (!fresh.tasks.some((x) => x.state === "running")) { clearInterval(watching); watching = null; }
    }, 2500);
  }

  // ------------------------------------------------------------------ finishing, export, publishing
  let drawerKind = "";
  async function saveFinish(body, quiet) { try { setDoc(await api("/finish", body)); if (!quiet) say("Đã lưu"); } catch (e) { say(e.message, true); } }
  function rng(path, name, a, b, st, v, fmt = (x) => x) { return `<label><span>${name}</span><input type="range" data-f="${path}" min="${a}" max="${b}" step="${st}" value="${v}"><em class="meta">${fmt(v)}</em></label>`; }
  function drawer(kind) {
    drawerKind = kind;
    const el = $("drawer"); el.hidden = false;
    const f = D.finish, p = D.publish, ex = D.exports;
    let h = `<button style="float:right" id="dclose">✕</button>`;
    if (kind === "finish") {
      h += `<h2>Hoàn thiện</h2><p class="meta">Xem ngay trên khung phát; xuất video dùng đúng các thông số này. Kéo logo trên khung phát để đặt chỗ.</p>
        <h3>Logo kênh</h3><label><span>Hiện logo</span><input type="checkbox" data-c="finish.watermark.on" ${f.watermark.on ? "checked" : ""}></label>
        ${rng("finish.watermark.h", "Cỡ", 0.04, 0.3, 0.01, f.watermark.h)}${rng("finish.watermark.opacity", "Độ rõ", 0.2, 1, 0.02, f.watermark.opacity)}
        <label><span>Logo khác (png)</span><input type="file" id="wmfile" accept=".png,.webp"></label>
        <h3>Phụ đề</h3><label><span>Hiện phụ đề</span><input type="checkbox" data-c="finish.subs.on" ${f.subs.on ? "checked" : ""}></label>
        <label><span>In cứng vào video</span><input type="checkbox" data-c="finish.subs.burn" ${f.subs.burn ? "checked" : ""}><em class="meta">tắt: chỉ file .srt (YouTube bật/tắt được)</em></label>
        ${rng("finish.subs.size", "Cỡ chữ", 0.03, 0.09, 0.002, f.subs.size)}${rng("finish.subs.y", "Vị trí (dưới)", 0.6, 0.98, 0.005, f.subs.y)}
        <h3>Màu cả phim</h3>${rng("finish.color.bright", "Sáng", -0.3, 0.3, 0.01, f.color.bright)}${rng("finish.color.contrast", "Tương phản", 0.7, 1.4, 0.01, f.color.contrast)}
        ${rng("finish.color.sat", "Đậm màu", 0.5, 1.6, 0.02, f.color.sat)}${rng("finish.color.warm", "Ấm / lạnh", -1, 1, 0.05, f.color.warm)}
        <h3>Âm thanh</h3>${rng("music.level", "Nhạc nền", 0, 0.5, 0.01, D.music.level, (x) => Math.round(x * 100) + "%")}${rng("music.duck", "Nhạc khi có lời", 0.1, 1, 0.05, D.music.duck, (x) => Math.round(x * 100) + "%")}
        ${rng("finish.narr_lufs", "Độ to lời (LUFS)", -24, -12, 0.5, f.narr_lufs)}${rng("finish.loud", "Độ to cả phim", -20, -10, 0.5, f.loud)}
        <h3>Đăng bài</h3><label><span>Tiêu đề</span><input type="text" id="p-title" value="${esc(p.title)}" style="flex:1"></label>
        <label><span>Mô tả</span><textarea id="p-desc" rows="5">${esc(p.description)}</textarea></label>
        <label><span>Tag (phẩy)</span><input type="text" id="p-tags" value="${esc((p.tags || []).join(", "))}" style="flex:1"></label>
        <label><span>Chế độ</span><select id="p-priv">${[["private", "Riêng tư"], ["unlisted", "Không công khai"], ["public", "Công khai"]].map(([k, n]) => `<option value="${k}" ${p.privacy === k ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <button class="primary" id="p-save">Lưu chữ đăng bài</button>`;
    } else if (kind === "publish") {
      h += `<h2>Xuất và đăng</h2>${ex.video ? `<p>Video đã xuất: <a class="dl" href="${ex.video}" download>video.mp4</a> · <a class="dl" href="${ex.srt}" download>phụ đề .srt</a> · <a class="dl" href="${ex.fcpxml}" download>timeline DaVinci/Premiere</a></p>` : `<p class="warn">Chưa xuất video: bấm "Xuất video" trước.</p>`}
        <h3>Tự đăng</h3><div class="row"><select id="pub-priv">${[["private", "Riêng tư"], ["unlisted", "Không công khai"], ["public", "Công khai"]].map(([k, n]) => `<option value="${k}" ${p.privacy === k ? "selected" : ""}>${n}</option>`).join("")}</select>
        <button id="pub-yt" ${ex.video ? "" : "disabled"}>▶ Đăng YouTube</button><button id="pub-fb" ${ex.video ? "" : "disabled"}>f Đăng Facebook Page</button></div>
        ${p.youtube_id ? `<p class="meta">YouTube: <a class="dl" target="_blank" href="https://youtu.be/${esc(p.youtube_id)}">youtu.be/${esc(p.youtube_id)}</a></p>` : ""}
        <h3>Đăng thủ công</h3><p class="meta">Tải video và phụ đề ở trên, copy chữ dưới đây dán vào trang đăng.</p>
        <div class="prompt"><button class="copy" data-copy="${esc(p.title)}">Copy</button><b>Tiêu đề</b>\n${esc(p.title)}</div>
        <div class="prompt"><button class="copy" data-copy="${esc(p.description)}">Copy</button><b>Mô tả</b>\n${esc(p.description)}</div>
        <div class="prompt"><button class="copy" data-copy="${esc((p.tags || []).join(", "))}">Copy</button><b>Tag</b>\n${esc((p.tags || []).join(", "))}</div>`;
    }
    h += tasksHtml("");
    el.innerHTML = h;
    $("dclose").onclick = () => (el.hidden = true);
    el.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => navigator.clipboard.writeText(b.dataset.copy).then(() => say("Đã copy"))));
    const setPath = (path, v) => { const ks = path.split("."), o = {}; let c = o; ks.slice(0, -1).forEach((k) => (c = c[k] = {})); c[ks.at(-1)] = v; return o; };
    const local = (path, v) => { const ks = path.split("."); let c = D; ks.slice(0, -1).forEach((k) => (c = c[k])); c[ks.at(-1)] = v; paint(true); };
    el.querySelectorAll("[data-f]").forEach((r) => {
      r.oninput = () => { r.nextElementSibling.textContent = r.value; local(r.dataset.f, +r.value); };
      r.onchange = () => saveFinish(setPath(r.dataset.f, +r.value), true);
    });
    el.querySelectorAll("[data-c]").forEach((c) => (c.onchange = () => saveFinish(setPath(c.dataset.c, c.checked), true)));
    if ($("wmfile")) $("wmfile").onchange = async () => { const fd = new FormData(); fd.append("file", $("wmfile").files[0]); try { setDoc(await api("/watermark", undefined, fd)); say("Đã đổi logo"); } catch (e) { say(e.message, true); } };
    if ($("p-save")) $("p-save").onclick = () => saveFinish({ publish: { title: $("p-title").value, description: $("p-desc").value, tags: $("p-tags").value.split(",").map((x) => x.trim()).filter(Boolean), privacy: $("p-priv").value } });
    const pub = async (to) => {
      const priv = $("pub-priv").value;
      if (!confirm(to === "youtube" ? `Đăng video lên YouTube (${priv})?` : "Đăng video lên Facebook Page của kênh?")) return;
      try { await api("/publish", { to, privacy: priv }); say("Đang đăng..."); watchTasks(); drawer("publish"); } catch (e) { say(e.message, true); }
    };
    if ($("pub-yt")) $("pub-yt").onclick = () => pub("youtube");
    if ($("pub-fb")) $("pub-fb").onclick = () => pub("facebook");
  }
  $("b-finish").onclick = () => ($("drawer").hidden || drawerKind !== "finish" ? drawer("finish") : ($("drawer").hidden = true));
  $("b-publish").onclick = () => ($("drawer").hidden || drawerKind !== "publish" ? drawer("publish") : ($("drawer").hidden = true));
  $("b-export").onclick = async () => { try { await api("/export", {}); say("Đang xuất video (vài phút)..."); watchTasks(); drawer("publish"); } catch (e) { say(e.message, true); } };
  $("b-preview").onclick = async () => {
    try {
      const x = await api("/export", { start: t, end: t + 10 }); say("Đang xuất thử 10 giây...");
      const iv = setInterval(async () => {
        const r = await api(`/task/${x.id}`).catch(() => null); if (!r || r.state === "running") return; clearInterval(iv);
        if (r.state !== "done") return say(r.error, true);
        window.open(`${API}/file?p=${encodeURIComponent(r.result.file)}&t=${Date.now()}`, "_blank");
      }, 2000);
    } catch (e) { say(e.message, true); }
  };

  load(false).catch((e) => { document.body.innerHTML = `<p style="padding:20px">Không mở được timeline: ${esc(e.message)}</p>`; });
})();
