// The owner's review of one step's work, scene by scene (the owner, 2026-12-09: "tập trung vào những gì người xem duyệt:
// giọng, ảnh, clip, tiếng động - từng cảnh, với lời của cảnh"). #/review/<video>?step=voice|images|clips|sound|final
// (also /review/<video>?step=...). The list comes from GET /api/videos/<id>/scenes?step=... (app/scenereview.py).
// One scene large at a time, the list of scenes beside it (below it on a phone) with small pictures only (/thumb);
// the full picture loads when the owner opens it. Marks ("làm lại") go to POST .../scenes/mark, approval to
// POST .../scenes/approve. Keys: ← → scene, space play / pause, Z zoom, M mark, Esc close.
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = async (url, body) => {
    const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  };
  const say = (m, bad) => (window.toast ? window.toast(m, 5000, bad) : alert(m));
  const mmss = (s) => { s = Math.max(0, Math.round(s || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const left = (t) => { const s = Math.max(0, Math.round(t - Date.now() / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const TABS = [["voice", "🎙 Giọng"], ["images", "🖼 Ảnh"], ["clips", "🎞 Clip"], ["sound", "🔊 Tiếng động"], ["final", "🎬 Bản cuối"]];
  const FILTERS = [["all", "Tất cả"], ["clip", "Có clip"], ["marked", "Đã đánh dấu"], ["ai", "AI loại / giữ lỗi"], ["stale", "Cần xem lại"], ["over", "Vượt số lần vẽ"], ["missing", "Chưa có"]];
  const W = (u, w) => u && u.replace(/([?&])w=\d+/, `$1w=${w}`);
  const srcset = (u) => `${W(u, 320)} 320w, ${W(u, 480)} 480w`;
  let S = null;   // {vid, step, data, cur, filter, timer, el, audio: [...]}

  // ------------------------------------------------------------------ what each scene has for this step
  const has = (r, step = S.step) => step === "voice" ? !!r.voice : step === "images" ? !!r.picture : step === "clips" ? !!r.clip : step === "sound" ? !!r.sound : !!(r.picture || r.clip);
  const wanted = (r, step = S.step) => step === "clips" ? !!r.clip_planned : step === "sound" ? !!r.sound_wanted : true;
  function aiText(c) {
    if (!c) return "";
    const p = [];
    if (c.kept != null) p.push(`ảnh bị AI loại ${c.pic_rejects} lần, đang giữ bản tốt nhất (${c.kept}/10): nên xem kỹ`);
    else if (c.pic_rejects) p.push(`ảnh bị AI loại ${c.pic_rejects} lần rồi mới đạt`);
    if (c.fault) p.push("AI ghi lỗi ở ảnh này");
    if (c.clip_still) p.push(`clip bị AI loại ${c.clip_rejects} lần, cảnh dùng ảnh tĩnh`);
    else if (c.clip_rejects) p.push(`clip bị AI loại ${c.clip_rejects} lần rồi mới đạt`);
    return p.join(" · ");
  }
  function budgetText(b) {
    const n = Math.max(b.pictures, b.clips);
    return `${b.kind[0].toUpperCase() + b.kind.slice(1)}: đã vẽ ${b.pictures} ảnh, ${b.clips} clip · hạn mức ${b.cap} lần`
      + (b.over ? ` — đã quá ${n - b.cap} lần: vẽ thêm khó ra đúng, nên đổi cách (sửa mô tả, đổi khung hình, bớt người trong cảnh).` : "");
  }
  const aiBad = (r) => !!(r.check && (r.check.kept != null || r.check.fault || r.check.clip_still || r.check.pic_rejects || r.check.clip_rejects));
  function shown() {
    const f = S.filter, rows = S.data.scenes;
    return rows.filter((r) => f === "all" ? true : f === "clip" ? !!(r.clip || r.clip_planned) : f === "marked" ? !!r.redo
      : f === "ai" ? aiBad(r) : f === "stale" ? !!r.stale : f === "over" ? !!r.budget?.over : f === "missing" ? wanted(r) && !has(r) : true);
  }

  // ------------------------------------------------------------------ the page
  function render(el, vid, step) {
    clearInterval(S?.timer);
    S = { vid, step: TABS.some(([k]) => k === step) ? step : "final", data: null, cur: -1, filter: localStorage.getItem("vf-sc-filter") || "all", el, timer: null, sig: "" };
    el.innerHTML = `<section class="sc" aria-label="Duyệt từng cảnh"><div class="sc-top card"><div class="sc-title"><h2 id="sc-h">Duyệt từng cảnh</h2><span class="row"><a class="btn small" href="#/duyet/${vid}" title="Từng ảnh, từng clip một: vuốt trái duyệt, vuốt phải báo lỗi">Duyệt nhanh</a><a class="btn small" href="#/home" id="sc-video">Trang video</a></span></div>
      <nav class="sc-tabs" aria-label="Bước">${TABS.map(([k, t]) => `<a href="#/review/${vid}?step=${k}" ${k === S.step ? 'aria-current="page"' : ""}>${t}</a>`).join("")}</nav>
      <div id="sc-gate"></div>
      <div class="sc-filters seg" role="group" aria-label="Lọc cảnh">${FILTERS.map(([k, t]) => `<button type="button" data-f="${k}" aria-pressed="${S.filter === k}">${t} <span class="sc-n" data-n="${k}"></span></button>`).join("")}</div></div>
      <div class="sc-body"><div class="sc-stage card" id="sc-stage"><p class="muted">Đang tải…</p></div>
      <ol class="sc-list" id="sc-list" aria-label="Các cảnh"></ol></div>
      <div class="sc-bar" id="sc-bar"></div></section>`;
    el.querySelectorAll("[data-f]").forEach((b) => { b.onclick = () => { S.filter = b.dataset.f; localStorage.setItem("vf-sc-filter", S.filter); el.querySelectorAll("[data-f]").forEach((x) => x.setAttribute("aria-pressed", x === b)); drawList(); const s = shown(); if (s.length && !s.some((r) => r.i === S.cur)) open(s[0].i); }; });
    $list().onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) open(+b.dataset.i, true); };
    load(true);
    S.timer = setInterval(() => { if (!document.hidden && document.querySelector("#sc-stage")) load(false); else if (!document.querySelector("#sc-stage")) stop(); }, 10000);
    document.removeEventListener("keydown", key);
    document.addEventListener("keydown", key);
  }
  const $list = () => document.querySelector("#sc-list");
  function stop() { clearInterval(S?.timer); document.removeEventListener("keydown", key); quiet(); }

  async function load(first) {
    let d;
    try { d = await api(`/api/videos/${S.vid}/scenes?step=${S.step}`); }
    catch (e) { if (first) document.querySelector("#sc-stage").innerHTML = `<p class="muted">${esc(e.message)}</p>`; return; }
    if (!document.querySelector("#sc-stage")) return;
    const sig = JSON.stringify([d.gate, d.approved, d.status, d.scenes.map((r) => [r.picture?.at, r.clip?.at, r.voice?.at, r.sound?.at, r.redo?.at, r.check, r.clip_remaking, r.stale, r.budget])]);
    if (!first && sig === S.sig) return;
    const was = S.data;
    S.sig = sig; S.data = d;
    document.querySelector("#sc-h").textContent = `Duyệt ${d.step_title.toLowerCase()} · ${d.title}`;
    const vl = document.querySelector("#sc-video"); vl.href = "#/home"; vl.onclick = (e) => { e.preventDefault(); if (window.openDetail) window.openDetail(S.vid); else location.hash = `#/v/${S.vid}`; };
    drawGate(); drawList(); drawBar();
    if (first || S.cur < 0) {
      const want = +(new URLSearchParams(location.hash.split("?")[1] || "").get("i") || -1);
      const s = shown();
      // first: a scene marked, then one the AI had trouble with that has this step's work, then the first with it
      const pick = s.find((r) => r.redo) || s.find((r) => aiBad(r) && has(r)) || s.find((r) => has(r)) || s[0] || d.scenes[0] || { i: -1 };
      open(want >= 0 && want < d.scenes.length ? want : pick.i);
    } else {
      // the scene on screen is drawn again only when its files changed and the owner is not typing
      const a = was?.scenes[S.cur], b = d.scenes[S.cur];
      if (b && JSON.stringify([a?.picture?.at, a?.clip?.at, a?.voice?.at, a?.sound?.at]) !== JSON.stringify([b.picture?.at, b.clip?.at, b.voice?.at, b.sound?.at])
        && !document.activeElement?.closest?.(".sc-mark")) open(S.cur);
    }
  }

  function drawGate() {
    const g = S.data.gate, box = document.querySelector("#sc-gate");
    const st = { review: "Chờ bạn duyệt", gate: "Dừng chờ bạn duyệt", running: "Đang làm", queued: "Đang chờ", error: "Đã dừng vì lỗi", published: "Đã đăng", scheduled: "Đã hẹn giờ" }[S.data.status] || "";
    box.innerHTML = g?.answered ? `<p class="sc-gate" role="status">Bạn đã duyệt <b>${esc(g.title)}</b>: app đang làm tiếp.</p>`
      : g ? `<p class="sc-gate ${g.stopped ? "" : "on"}" role="status">${g.stopped ?`Video dừng ở bước duyệt <b>${esc(g.title)}</b>: duyệt xong là app chạy tiếp.`
      : `Đến lượt bạn duyệt: <b>${esc(g.title)}</b> · máy đang chờ, tự dừng sau <b data-sc-left="${g.deadline}">${left(g.deadline)}</b>`}</p>`
      : `<p class="muted">${esc(st)}${S.data.now ? ` · ${esc(S.data.now)}` : ""}${S.data.approved ? ` · bạn đã duyệt bước này lúc ${new Date(S.data.approved * 1000).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" })}` : ""}</p>`;
  }
  setInterval(() => document.querySelectorAll("[data-sc-left]").forEach((e) => { e.textContent = left(+e.dataset.scLeft); }), 1000);

  function drawList() {
    const rows = shown(), all = S.data.scenes;
    const n = { all: all.length, clip: all.filter((r) => r.clip || r.clip_planned).length, marked: all.filter((r) => r.redo).length, ai: all.filter(aiBad).length, stale: all.filter((r) => r.stale).length, over: all.filter((r) => r.budget?.over).length, missing: all.filter((r) => wanted(r) && !has(r)).length };
    document.querySelectorAll("[data-n]").forEach((e) => { e.textContent = n[e.dataset.n] ? `(${n[e.dataset.n]})` : ""; });
    $list().innerHTML = rows.map((r) => {
      const pic = r.picture?.thumb;
      const tags = [r.clip ? '<span class="sc-tag">🎞</span>' : "", r.sound ? '<span class="sc-tag">🔊</span>' : "", r.redo ? '<span class="sc-tag bad">⚑ làm lại</span>' : "",
        aiBad(r) ? `<span class="sc-tag ${r.check.kept != null || r.check.clip_still ? "bad" : "warn"}" title="${esc(aiText(r.check))}">AI</span>` : "",
        r.clip_remaking ? '<span class="sc-tag warn">đang làm lại</span>' : "", wanted(r) && !has(r) ? '<span class="sc-tag">chưa có</span>' : "",
        r.stale ? `<span class="sc-tag warn" title="${esc(r.stale.join(" · "))}">cần xem lại</span>` : "",
        r.budget?.over ? `<span class="sc-tag bad" title="${esc(budgetText(r.budget))}">vượt ${r.budget.cap} lần</span>` : ""].join("");
      return `<li><button type="button" class="sc-item${r.i === S.cur ? " on" : ""}" data-i="${r.i}" aria-current="${r.i === S.cur}">
        ${pic ? `<img loading="lazy" decoding="async" alt="" width="160" height="90" src="${W(pic, 320)}" srcset="${srcset(pic)}" sizes="(max-width: 700px) 34vw, 160px">` : '<span class="sc-ph" aria-hidden="true"></span>'}
        <span class="sc-it"><b>Cảnh ${r.i + 1}</b>${r.who?.length ? ` · ${esc(r.who.join(", "))}` : ""}<span class="sc-txt">${esc(r.text)}</span><span class="sc-tags">${tags}</span></span></button></li>`;
    }).join("") || '<li class="muted sc-none">Không có cảnh nào ở bộ lọc này.</li>';
  }

  function drawBar() {
    const d = S.data, marks = d.scenes.filter((r) => r.redo).length, g = d.gate?.answered ? null : d.gate;
    const label = d.gate?.answered ? "" : S.step === "final" ? (marks ? `Làm lại ${marks} cảnh đã đánh dấu` : "")
      : g ? (marks ? `Duyệt, làm lại ${marks} cảnh rồi đi tiếp` : "Duyệt và đi tiếp") : (marks ? `Duyệt (giữ ${marks} cảnh cần làm lại)` : "Duyệt bước này");
    document.querySelector("#sc-bar").innerHTML = `<span class="sc-sum">${marks ? `<b>⚑ ${marks}</b> cảnh đánh dấu làm lại` : "Chưa đánh dấu cảnh nào"}</span>
      ${label ? `<button type="button" class="btn primary" id="sc-ok">${label}</button>` : ""}
      ${S.step === "final" ? `<button type="button" class="btn" id="sc-pub">Mở trang video để đăng</button>` : ""}`;
    const ok = document.querySelector("#sc-ok");
    if (ok) ok.onclick = approve;
    const pub = document.querySelector("#sc-pub");
    if (pub) pub.onclick = () => { if (window.openDetail) window.openDetail(S.vid); };
  }

  async function approve() {
    const d = S.data, marks = d.scenes.filter((r) => r.redo).length, b = document.querySelector("#sc-ok");
    if (S.step === "final" && !confirm(`Làm lại ${marks} cảnh đã đánh dấu rồi dựng lại video?${d.status === "published" ? "\n\nVideo đã đăng: bản mới được đăng thành video mới, bản cũ bị xoá khi bản mới lên xong." : ""}`)) return;
    b.disabled = true;
    try {
      const r = await api(`/api/videos/${S.vid}/scenes/approve`, { step: S.step, replace: true });
      say(S.step === "final" ? `Đã đưa ${r.fixed} cảnh vào hàng đợi làm lại.` : r.gate ? (r.notes ? `Đã duyệt: app làm lại ${r.notes} mục rồi tự đi tiếp.` : "Đã duyệt: app đi tiếp.") : r.left ? `Đã duyệt. ${r.left} cảnh đánh dấu sẽ được làm lại ở bước này.` : "Đã duyệt bước này.");
      S.sig = ""; load(false);
    } catch (e) { say("Chưa duyệt được: " + e.message, true); b.disabled = false; }
  }

  // ------------------------------------------------------------------ one scene large
  let players = [];
  function quiet() { players.forEach((p) => { try { p.pause(); } catch {} }); players = []; clearTimeout(S?.sfxT); }
  function open(i, fromList) {
    const r = S.data?.scenes[i];
    if (!r) return;
    quiet();
    S.cur = i;
    $list().querySelectorAll(".sc-item").forEach((b) => { const on = +b.dataset.i === i; b.classList.toggle("on", on); b.setAttribute("aria-current", on); });
    const item = $list().querySelector(`.sc-item[data-i="${i}"]`);
    if (item && !fromList) item.scrollIntoView({ block: "nearest", inline: "nearest" });
    const box = document.querySelector("#sc-stage");
    box.innerHTML = `<div class="sc-media" id="sc-media">${media(r)}</div>
      <div class="sc-nav"><button type="button" class="btn" data-go="-1" aria-label="Cảnh trước (←)">←</button><b>Cảnh ${i + 1}<small class="muted"> / ${S.data.scenes.length}</small></b>${r.at != null ? `<span class="muted">${mmss(r.at)}</span>` : ""}<button type="button" class="btn" data-go="1" aria-label="Cảnh sau (→)">→</button></div>
      <p class="sc-said">${r.who?.length ? `<b>${esc(r.who.join(", "))}:</b> ` : '<i class="muted">Lời dẫn:</i> '}${esc(r.text)}</p>
      ${controls(r)}
      ${r.check ? `<p class="sc-ai">⚠ ${esc(aiText(r.check))}</p>` : ""}
      ${r.stale ? `<p class="sc-ai">↻ Cần xem lại: ${esc(r.stale.join(" · "))}. App không tự làm lại — bạn đánh dấu nếu muốn.</p>` : ""}
      ${r.budget ? `<p class="${r.budget.over ? "sc-ai" : "muted"}">${esc(budgetText(r.budget))}</p>` : ""}
      ${r.owner_note ? `<p class="sc-owner">💬 ${esc(r.owner_note)}</p>` : ""}
      ${markBox(r)}
      ${r.tech ? `<details class="sc-tech"><summary>Chi tiết kỹ thuật</summary>${r.tech.pic_why ? `<p><b>Lần cuối AI loại ảnh vì:</b> ${esc(r.tech.pic_why)}</p>` : ""}${r.tech.clip_why ? `<p><b>Lần cuối AI loại clip vì:</b> ${esc(r.tech.clip_why)}</p>` : ""}${r.tech.sound_words ? `<p><b>Tiếng động đạo diễn đặt:</b> ${esc(r.tech.sound_words)}</p>` : ""}</details>` : ""}`;
    box.querySelectorAll("[data-go]").forEach((b) => { b.onclick = () => step(+b.dataset.go); });
    bindMedia(r); bindMark(r);
    preload(i);
    if (fromList && innerWidth <= 900) box.scrollIntoView({ block: "start", behavior: "smooth" });   // (on a phone the list is under the scene)
  }
  function step(d) {
    const s = shown(), k = s.findIndex((r) => r.i === S.cur);
    const n = k < 0 ? s[0] : s[k + d];
    if (n) open(n.i);
  }
  function preload(i) {   // the next and the previous scene's stage picture, nothing more
    const s = shown(), k = s.findIndex((r) => r.i === i);
    [s[k + 1], s[k - 1]].forEach((r) => { if (r?.picture?.thumb) { const im = new Image(); im.decoding = "async"; im.src = W(r.picture.thumb, stageW()); } });
  }
  const stageW = () => (innerWidth * (devicePixelRatio || 1) > 1400 ? 1280 : 960);

  function picture(r, which = "picture") {
    const p = r[which];
    if (!p) return '<div class="sc-empty">Chưa có ảnh</div>';
    return `<button type="button" class="sc-pic" data-zoom="${which}" aria-label="Phóng to ảnh (Z)"><img decoding="async" alt="Ảnh cảnh ${r.i + 1}" src="${W(p.thumb, stageW())}"></button>`;
  }
  function media(r) {
    const st = S.step;
    if (st === "final" && S.data.final && r.at != null) return `<video id="sc-v" preload="none" playsinline controls poster="${r.picture ? W(r.picture.thumb, stageW()) : ""}" src="${S.data.final.url}#t=${r.at},${r.at + r.dur}"></video>`;
    if ((st === "clips" || st === "sound" || st === "final") && r.clip) return `<video id="sc-v" preload="none" playsinline controls loop ${st === "clips" ? "muted" : ""} poster="${W(r.clip.poster, stageW())}" src="${r.clip.url}"></video>`;
    if (st === "clips" && r.clip_planned) return `${picture(r)}<p class="sc-wait">${r.clip_remaking ? "Clip đang được làm lại…" : "Clip chưa làm xong."}</p>`;
    return picture(r);
  }
  function controls(r) {
    const b = [];
    if (r.voice) b.push('<button type="button" class="btn" data-play="voice">▶ Giọng (space)</button>');
    if (r.voice_before && (S.step === "voice" || S.step === "final")) b.push('<button type="button" class="btn" data-play="voice_before">▶ Giọng bản trước</button>');
    if (r.sound) b.push('<button type="button" class="btn" data-play="mix">▶ Giọng + tiếng động</button><button type="button" class="btn" data-play="sound">▶ Chỉ tiếng động</button>');
    if (r.sound_before && (S.step === "sound" || S.step === "final")) b.push('<button type="button" class="btn" data-play="sound_before">▶ Tiếng động trước khi lọc</button>');
    if (S.step === "sound" && r.sound_wanted && !r.sound) b.push('<span class="muted">Đạo diễn muốn có tiếng động ở cảnh này nhưng chưa tìm được tiếng nào đủ đúng.</span>');
    if (r.picture_before && S.step !== "voice") b.push(`<button type="button" class="btn" data-cmp>⇆ So với ảnh trước${r.versions > 1 ? ` (${r.versions} bản cũ)` : ""}</button>`);
    if (r.clip_before && (S.step === "clips" || S.step === "final")) b.push('<button type="button" class="btn" data-play="clip_before">▶ Clip bản trước</button>');
    if (r.second) b.push('<button type="button" class="btn" data-zoom="second">Góc máy thứ hai</button>');
    if (r.picture && S.step !== "images") b.push('<button type="button" class="btn" data-zoom="picture">🔍 Ảnh lớn</button>');
    if (r.picture) b.push(`<a class="btn" href="#/review/${S.vid}" title="Khoanh vùng, viết lên ảnh, chọn lại phiên bản cũ">✎ Khoanh vùng</a>`);
    return b.length ? `<div class="sc-ctl">${b.join("")}</div>` : "";
  }
  function bindMedia(r) {
    const box = document.querySelector("#sc-stage");
    box.querySelectorAll("[data-zoom]").forEach((b) => { b.onclick = () => zoom(r, b.dataset.zoom); });
    const cmp = box.querySelector("[data-cmp]");
    if (cmp) cmp.onclick = () => zoom(r, "picture", true);
    box.querySelectorAll("[data-play]").forEach((b) => { b.onclick = () => play(r, b.dataset.play); });
    const v = box.querySelector("#sc-v");
    if (v && S.step === "final" && r.at != null) {   // the scene's stretch of the finished video, stopped at its end
      v.ontimeupdate = () => { if (v.currentTime >= r.at + r.dur - 0.05) v.pause(); };
      v.onplay = () => { if (v.currentTime < r.at - 0.3 || v.currentTime >= r.at + r.dur - 0.1) v.currentTime = r.at; };
      players.push(v);
    } else if (v) players.push(v);
  }
  function audio(url) { const a = new Audio(url); a.preload = "auto"; players.push(a); return a; }
  function play(r, what) {
    quiet();
    const v = document.querySelector("#sc-v");
    if (what === "clip_before") { const box = document.querySelector("#sc-media"); box.innerHTML = `<video id="sc-v" playsinline controls autoplay loop src="${r.clip_before.url}"></video><p class="sc-wait">Clip bản trước · <button type="button" class="btn small" id="sc-back">Về clip hiện tại</button></p>`; document.querySelector("#sc-back").onclick = () => open(r.i); players.push(document.querySelector("#sc-v")); return; }
    if (what === "voice" || what === "voice_before" || what === "sound" || what === "sound_before") { audio(r[what].url).play().catch(() => {}); return; }
    if (what === "mix") {   // the voice, the sound where the director put it (0 = before the line, 1 = after it), the clip muted
      const a = audio(r.voice ? r.voice.url : r.sound.url), s = r.voice ? audio(r.sound.url) : null;
      if (v) { v.muted = true; v.currentTime = 0; v.play().catch(() => {}); }
      if (!s) { a.play().catch(() => {}); return; }
      const go = () => {
        const pos = r.sound.pos || 0, dur = a.duration || 3;
        if (pos <= 0.1) { s.play().catch(() => {}); S.sfxT = setTimeout(() => a.play().catch(() => {}), 600); }
        else { a.play().catch(() => {}); S.sfxT = setTimeout(() => s.play().catch(() => {}), Math.max(0, pos * dur * 1000)); }
      };
      if (a.readyState >= 1) go(); else a.addEventListener("loadedmetadata", go, { once: true });
    }
  }
  function toggle() {   // space: the scene's main thing to hear or watch
    const live = players.find((p) => !p.paused);
    if (live) { quiet(); return; }
    const r = S.data.scenes[S.cur], v = document.querySelector("#sc-v");
    if (S.step === "voice" && r.voice) return play(r, "voice");
    if (S.step === "sound" && r.sound) return play(r, "mix");
    if (v) { players.push(v); v.play().catch(() => {}); return; }
    if (r.voice) play(r, "voice");
  }

  // ------------------------------------------------------------------ the owner's mark
  function markBox(r) {
    const what = S.data.what, mk = r.redo || { what: [], note: "" }, kinds = Object.keys(what);
    return `<div class="sc-mark${r.redo ? " on" : ""}"><b>${r.redo ? "⚑ Đã đánh dấu làm lại" : "Cảnh này có lỗi?"}</b>
      <div class="sc-what" role="group" aria-label="Làm lại gì">${kinds.map((k) => `<label><input type="checkbox" data-what="${k}" ${mk.what.includes(k) || (!r.redo && kinds.length === 1) ? "checked" : ""}> ${esc(what[k])}</label>`).join("")}</div>
      <textarea id="sc-note" rows="2" maxlength="500" placeholder="Sai gì, muốn sửa thế nào? (vd: có người lạ đi qua; Thảo phải cầm bát cháo; giọng đọc nhanh quá)">${esc(mk.note || "")}</textarea>
      <div class="sc-mark-act"><button type="button" class="btn danger" id="sc-flag">${r.redo ? "Lưu đánh dấu" : "⚑ Đánh dấu làm lại (M)"}</button>${r.redo ? '<button type="button" class="btn" id="sc-unflag">Bỏ đánh dấu</button>' : ""}</div></div>`;
  }
  function bindMark(r) {
    const send = async (off) => {
      const what = [...document.querySelectorAll("[data-what]:checked")].map((x) => x.dataset.what), note = document.querySelector("#sc-note").value.trim();
      if (!off && !what.length) return say("Chọn làm lại gì trước đã.", true);
      try {
        const got = await api(`/api/videos/${S.vid}/scenes/mark`, { step: S.step, i: r.i, what, note, off });
        const mk = got.marks[String(r.i)];
        if (mk) r.redo = mk; else delete r.redo;
        say(off ? `Cảnh ${r.i + 1}: đã bỏ đánh dấu.` : got.now ? `Cảnh ${r.i + 1}: clip được làm lại ngay trên máy đang chạy.` : `Cảnh ${r.i + 1}: đã đánh dấu làm lại.`);
        drawList(); drawBar(); open(r.i, true);
        if (!off) step(1);
      } catch (e) { say("Chưa lưu được: " + e.message, true); }
    };
    document.querySelector("#sc-flag").onclick = () => send(false);
    const un = document.querySelector("#sc-unflag");
    if (un) un.onclick = () => send(true);
  }

  // ------------------------------------------------------------------ the picture large: zoom, move, compare
  function zoom(r, which = "picture", compare = false) {
    document.querySelector(".sc-zoom")?.remove();
    const p = r[which], b = r.picture_before;
    if (!p) return;
    const z = document.createElement("div");
    z.className = "sc-zoom"; z.setAttribute("role", "dialog"); z.setAttribute("aria-modal", "true"); z.setAttribute("aria-label", `Ảnh cảnh ${r.i + 1}`);
    const pane = (x, label) => `<figure class="sc-zpane"><div class="sc-zin"><img alt="${esc(label)}" src="${x.url}" draggable="false"></div><figcaption>${esc(label)}</figcaption></figure>`;
    z.innerHTML = `<div class="sc-zbar"><b>Cảnh ${r.i + 1}</b>${b && which === "picture" ? `<button type="button" class="btn small" data-z="cmp" aria-pressed="${compare}">⇆ So với bản trước</button>` : ""}
      <button type="button" class="btn small" data-z="out" aria-label="Thu nhỏ">−</button><button type="button" class="btn small" data-z="fit">Vừa màn hình</button><button type="button" class="btn small" data-z="in" aria-label="Phóng to">+</button>
      <button type="button" class="btn small" data-z="x" aria-label="Đóng (Esc)">✕</button></div>
      <div class="sc-zbody${compare ? " two" : ""}">${pane(p, which === "second" ? "Góc máy thứ hai" : "Bản đang dùng")}${compare && b ? pane(b, "Bản trước") : ""}</div>`;
    document.body.append(z);
    let k = 1, x = 0, y = 0, drag = null;
    const imgs = () => z.querySelectorAll(".sc-zin img");
    const put = () => imgs().forEach((im) => { im.style.transform = `translate(${x}px, ${y}px) scale(${k})`; });
    const by = (f) => { k = Math.min(8, Math.max(1, k * f)); if (k === 1) { x = 0; y = 0; } put(); };
    const close = () => { z.remove(); document.removeEventListener("keydown", zk, true); };
    function zk(e) { if (e.key === "Escape") { e.stopPropagation(); close(); } else if (e.key === "+" || e.key === "=") by(1.3); else if (e.key === "-") by(1 / 1.3); }
    document.addEventListener("keydown", zk, true);
    z.onclick = (e) => {
      const a = e.target.closest("[data-z]")?.dataset.z;
      if (a === "x") close(); else if (a === "in") by(1.3); else if (a === "out") by(1 / 1.3); else if (a === "fit") { k = 1; x = 0; y = 0; put(); }
      else if (a === "cmp") { close(); zoom(r, which, !compare); }
    };
    const body = z.querySelector(".sc-zbody");
    body.addEventListener("wheel", (e) => { e.preventDefault(); by(e.deltaY < 0 ? 1.15 : 1 / 1.15); }, { passive: false });
    body.addEventListener("dblclick", () => by(k > 1 ? 1 / k : 2.5));
    const pts = new Map();
    let pinch = null;
    body.addEventListener("pointerdown", (e) => { body.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); if (pts.size === 2) { const [a, c] = [...pts.values()]; pinch = { d: Math.hypot(a[0] - c[0], a[1] - c[1]), k }; } else drag = { x: e.clientX - x, y: e.clientY - y }; });
    body.addEventListener("pointermove", (e) => {
      if (!pts.has(e.pointerId)) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pinch && pts.size === 2) { const [a, c] = [...pts.values()]; k = Math.min(8, Math.max(1, pinch.k * Math.hypot(a[0] - c[0], a[1] - c[1]) / pinch.d)); put(); return; }
      if (drag && k > 1) { x = e.clientX - drag.x; y = e.clientY - drag.y; put(); }
    });
    const up = (e) => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; drag = null; };
    body.addEventListener("pointerup", up); body.addEventListener("pointercancel", up);
    z.querySelector("[data-z='x']").focus();
  }

  function key(e) {
    if (!document.querySelector("#sc-stage")) { stop(); return; }
    if (document.querySelector(".sc-zoom, dialog:modal, .rvw-view") || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target.tagName;
    if (t === "TEXTAREA" || t === "INPUT" || t === "SELECT") return;
    if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
    else if (e.key === " ") { if (t === "BUTTON" || t === "A" || t === "VIDEO") return; e.preventDefault(); toggle(); }
    else if (e.key === "z" || e.key === "Z") { const r = S.data?.scenes[S.cur]; if (r) zoom(r); }
    else if (e.key === "m" || e.key === "M") { e.preventDefault(); document.querySelector("#sc-note")?.focus(); }
  }

  window.VFScenes = { render, stop };
})();
