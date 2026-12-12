// The swipe review, "Duyệt nhanh" (the owner, 2026-12-12: "như Tinder"): every picture and clip of a video that waits for
// the owner, one card at a time, on a phone or a PC. #/duyet/<video>. Cards come from GET /api/videos/<id>/deck
// (app/deck.py): the app's open stop, the H3 redos and the Flow clips of the episode's Flow folder.
// Swipe LEFT, ← or the green button = duyệt; swipe RIGHT, → or the red button = có lỗi, then the mark tools open.
// Swipe safety: one finger, at least 30% of the width, not from the screen's edge, not in the first 0.6 s of a card, never
// while marking, pinching or zoomed in. A clip is approved only once watched to its end (or after a long press).
// Undo (↶, Ctrl+Z) takes back the last decision. A picture or clip made again comes back as a new card, beside the
// version decided before.
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = async (url, body) => {
    const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) { const e = new Error((await r.json().catch(() => ({}))).detail || r.statusText); e.status = r.status; throw e; }
    return r.json();
  };
  const say = (m, bad) => (window.toast ? window.toast(m, 5000, bad) : alert(m));
  const left = (t) => { const s = Math.max(0, Math.round(t - Date.now() / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const PEOPLE = ["Sai người", "Sai tuổi", "Sai tóc / áo", "Mặt hỏng", "Thừa người", "Thiếu người", "Sai chỗ / sai phía", "Sai cầm nắm / tư thế"];
  const THINGS = ["Đồ vật thừa", "Dây / đồ vật vô lý"];
  const LIGHT = ["Sai ánh sáng / giờ"];
  const CLIP = ["Ánh sáng đổi giữa clip", "Nói linh tinh / mở miệng", "Có chữ / phụ đề", "Người biến thành người khác", "Sai động tác", "Cắt cảnh / nhảy hình", "Sai tiếng / hai giọng dẫn"];
  const VERDICT = { ok: ["ỔN", "ok"], bad: ["KHÔNG ỔN", "bad"], check: ["CÒN CHỖ CẦN BẠN XEM", "check"] };
  const DWELL = 600, EDGE = 24, PRESS = 800;
  let S = null;   // {vid, el, d, cur (key), review (show decided too), marks, shownAt, watched:Set, timer}

  function render(el, vid) {
    stop();
    S = { vid, el, d: null, cur: null, review: false, marks: null, shownAt: 0, watched: new Set(), timer: null };
    el.innerHTML = `<section class="dk" aria-label="Duyệt nhanh">
      <div class="dk-top"><div class="dk-title"><h2 id="dk-h">Duyệt nhanh</h2><span class="dk-count muted" id="dk-count" aria-live="polite"></span></div>
        <div class="dk-acts"><button type="button" class="btn small" id="dk-undo" title="Hoàn tác quyết định vừa rồi (Ctrl+Z)">↶ Hoàn tác</button>
        <a class="btn small" href="#/review/${vid}?step=final">Trang duyệt từng cảnh</a></div></div>
      <div id="dk-gate"></div>
      <p class="dk-help muted">Vuốt <b>trái</b> = duyệt · vuốt <b>phải</b> = có lỗi rồi chọn lỗi. Máy tính: phím ← / →, Ctrl+Z hoàn tác. Clip phải xem hết (hoặc giữ nút Duyệt 1 giây) mới duyệt được.</p>
      <div id="dk-stage"><p class="muted">Đang tải…</p></div>
      <div id="dk-flow"></div>
      <div class="dk-bar" id="dk-bar" hidden><button type="button" class="btn dk-ok" id="dk-ok">← Duyệt</button><button type="button" class="btn dk-bad" id="dk-bad">Có lỗi →</button></div>
      <div class="dk-pop" id="dk-pop" hidden role="dialog" aria-modal="true"></div></section>`;
    el.querySelector("#dk-undo").onclick = undo;
    const ok = el.querySelector("#dk-ok");
    ok.onclick = () => { if (!ok.dataset.pressed) approve(false); delete ok.dataset.pressed; };
    pressHold(ok, () => { ok.dataset.pressed = "1"; approve(true); });
    el.querySelector("#dk-bad").onclick = flag;
    el.querySelector("#dk-pop").onclick = (e) => { if (e.target.id === "dk-pop" || e.target.closest("[data-close]")) closePop(); };
    document.addEventListener("keydown", key);
    load(true);
    S.timer = setInterval(() => { if (!document.querySelector(".dk")) return stop(); if (!document.hidden && !S.marks) load(false); }, 20000);
  }
  function stop() { if (S) { clearInterval(S.timer); quiet(); } document.removeEventListener("keydown", key); }
  const $ = (q) => S.el.querySelector(q);
  function quiet() { S?.el?.querySelectorAll("video").forEach((v) => { v.pause(); v.removeAttribute("src"); v.load(); }); }

  async function load(first) {
    let d;
    try { d = await api(`/api/videos/${S.vid}/deck`); }
    catch (e) { if (first) $("#dk-stage").innerHTML = `<p class="muted">${esc(e.message)}</p>`; return; }
    if (!document.querySelector(".dk")) return;
    const sig = JSON.stringify([d.cards.map((c) => [c.key, c.decided?.d, c.decided?.at]), d.gate, d.send, d.flow_dir]);
    if (!first && sig === S.sig) return;
    S.sig = sig; S.d = d;
    $("#dk-h").textContent = `Duyệt nhanh · ${d.title}`;
    drawGate(); drawFlow();
    // a new card arriving never replaces the one under the owner's thumb (it is shown after it)
    if (first || !S.cur || !d.cards.some((c) => c.key === S.cur)) show();
    else count();
  }
  const queue = () => S.d.cards.filter((c) => S.review || !c.decided);
  const card = () => S.d?.cards.find((c) => c.key === S.cur);
  function count() {
    const n = S.d.cards.length, done = S.d.cards.filter((c) => c.decided).length;
    $("#dk-count").textContent = n ? `${done}/${n} đã xem${S.review ? " · đang xem lại" : ""}` : "";
  }
  function drawGate() {
    const g = S.d.gate;
    if (!g) { $("#dk-gate").innerHTML = ""; return; }
    $("#dk-gate").innerHTML = `<div class="dk-gate ${g.stopped ? "" : "on"}">${g.answered ? `Đã gửi bước <b>${esc(g.title)}</b>: app đang làm tiếp.`
      : g.stopped ? `Video dừng ở bước <b>${esc(g.title)}</b> (máy GPU đã trả). Duyệt xong và bấm Gửi thì app chạy lại từ đây.`
      : `Bước <b>${esc(g.title)}</b> đang chờ bạn · máy GPU tự trả sau <span data-dk-left="${g.deadline}">${left(g.deadline)}</span>`}</div>`;
    clearInterval(S.gateT);
    S.gateT = setInterval(() => { const x = document.querySelector("[data-dk-left]"); if (!x) return clearInterval(S.gateT); x.textContent = left(+x.dataset.dkLeft); }, 1000);
  }
  function drawFlow() {
    const fd = S.d.flow_dir;
    $("#dk-flow").innerHTML = `<details class="dk-flowdir"${fd ? "" : " open"}><summary>${fd ? `Thư mục Flow của tập: ${esc(fd)}` : "Tập này làm bằng Flow? Chọn thư mục Flow của tập để duyệt các clip và ảnh H3"}</summary>
      <div class="row"><input id="dk-fd" value="${esc(fd)}" placeholder="vd: D:\\VideoFactory\\flow_tap5" aria-label="Thư mục Flow"><button type="button" class="btn small" id="dk-fd-save">Lưu</button></div></details>`;
    $("#dk-fd-save").onclick = async () => {
      try { await api(`/api/videos/${S.vid}/deck/flow`, { dir: $("#dk-fd").value }); say("Đã lưu thư mục Flow."); S.cur = null; load(true); }
      catch (e) { say(e.message, true); }
    };
  }

  // ------------------------------------------------------------------ one card
  const VERB = { ok: "Duyệt", loi: "Có lỗi" };
  function media(m, big, id, near) {   // big: the card's own (loaded first); near: beside it (no lazy loading)
    if (!m) return "";
    return m.kind === "clip" ? `<video ${id ? `id="${id}"` : ""} src="${esc(m.url)}" ${m.poster ? `poster="${esc(m.poster)}"` : ""} controls playsinline preload="${big ? "auto" : near ? "metadata" : "none"}"></video>`
      : `<img ${id ? `id="${id}"` : ""} src="${esc(m.url)}" alt="${esc(m.label || "")}" ${big || near ? "" : 'loading="lazy"'} decoding="async">`;
  }
  function fig(m) { return m ? `<figure>${media(m, false)}<figcaption>${esc(m.label)}</figcaption></figure>` : ""; }
  function show(key) {
    quiet();
    closeMarks();
    const q = queue();
    let c = key ? S.d.cards.find((x) => x.key === key) : null;
    const send = S.d.send;
    // the app's stop fully decided: "Gửi" comes before the other cards (a rented GPU may be waiting for it)
    const sendNow = send && !send.left && !S.later && !key && !S.review;
    if (!c && !sendNow) c = q.find((x) => x.key === S.cur) || q[0];
    count();
    if (!c) {
      S.cur = null;
      $("#dk-bar").hidden = true;
      if (sendNow || (send && !send.left)) {
        $("#dk-stage").innerHTML = `<div class="dk-card dk-end"><h3>Đã xem hết ${send.total} mục của bước ${esc(S.d.gate?.title || "này")}</h3>
          <p>${send.flagged ? `${send.flagged} mục có lỗi: app làm lại các mục đó rồi hỏi lại bạn.` : "Tất cả đều ổn."} Gửi để video đi tiếp.</p>
          <div class="dk-mact" style="justify-content:center"><button type="button" class="btn primary" id="dk-send">Gửi bước này</button>
          ${q.length ? '<button type="button" class="btn" id="dk-later">Để sau, xem tiếp</button>' : ""}</div></div>`;
        $("#dk-send").onclick = sendStep;
        const l = $("#dk-later"); if (l) l.onclick = () => { S.later = true; show(); };
      } else {
        $("#dk-stage").innerHTML = `<div class="dk-card dk-end"><h3>Hết rồi</h3><p>${S.d.cards.length ? "Bạn đã xem hết những gì đang chờ. Claude đọc kết quả ngay từ trang này." : "Không có gì đang chờ bạn duyệt."}</p>
          ${S.d.cards.length ? '<button type="button" class="btn" id="dk-again">Xem lại những mục đã quyết định</button>' : ""}</div>`;
        const a = $("#dk-again"); if (a) a.onclick = () => { S.review = true; S.cur = null; show(S.d.cards[0].key); };
      }
      return;
    }
    S.cur = c.key; S.shownAt = Date.now();
    const P = S.d.people;
    const sc = c.scenes?.length ? `Cảnh ${c.scenes[0]}${c.scenes[1] !== c.scenes[0] ? `–${c.scenes[1]}` : ""}` : "";
    const v = VERDICT[c.verdict];
    const ppl = (c.people || []).map((s) => s[0] === "?" ? `<span class="dk-person off" title="Chưa có bộ ảnh">${esc(s.slice(1))}</span>` : `<button type="button" class="dk-person" data-p="${esc(s)}">${esc(P[s]?.name || s)} 👁</button>`).join("");
    const cont = [fig(c.prev), fig(c.orig), fig(c.next), fig(c.plate)].join("");
    $("#dk-stage").innerHTML = `<article class="dk-card" id="dk-card">
      <div class="dk-pair${c.before ? " two" : ""}">
        <div class="dk-media" id="dk-med">${media(c.media, true, "dk-main")}<div class="dk-stamp l" id="dk-sl">DUYỆT</div><div class="dk-stamp r" id="dk-sr">CÓ LỖI</div>
          ${c.kind === "image" ? '<button type="button" class="dk-zoom" id="dk-zoom" aria-label="Xem ảnh lớn">⤢</button>' : ""}${c.before ? '<span class="dk-new">Bản mới</span>' : ""}</div>
        ${c.before ? `<figure class="dk-before">${media(c.before, false, "", true)}<figcaption>${esc(c.before.label)}${c.before.said ? `: ${esc(c.before.said)}` : ""}</figcaption></figure>` : ""}
      </div>
      <div class="dk-body">
        <h3>${esc(c.title)} <span class="muted">· ${esc(c.sub || "")}</span></h3>
        <div class="dk-meta muted">${[sc, c.time].filter(Boolean).map(esc).join(" · ")}</div>
        ${c.decided ? `<div class="dk-note">Đã chọn: <b>${VERB[c.decided.d] || ""}</b>${c.decided.summary ? ` (${esc(c.decided.summary)})` : ""}${c.decided.from === "scenes" ? " · trên trang duyệt từng cảnh" : ""}</div>` : ""}
        <div class="dk-note dk-v-${v ? v[1] : "none"}"><b>Claude: ${v ? v[0] : "chưa có nhận xét"}</b>${c.why ? ` · ${esc(c.why)}` : ""}</div>
        ${c.owner_note ? `<div class="dk-note dk-owner">Bạn ghi trước đây: ${esc(c.owner_note)}</div>` : ""}
        ${c.lines?.length ? `<h4>Thoại</h4><ul>${c.lines.map((l) => `<li><b>${esc(l.who)}:</b> ${esc(l.text)}</li>`).join("")}</ul>` : ""}
        ${c.narr?.length ? `<h4>Lời dẫn</h4><ul>${c.narr.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
        ${c.tests?.length ? `<h4>Đạo diễn yêu cầu</h4><ul>${c.tests.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
        <h4>Nhân vật phải có <span class="muted">(bấm tên để xem các góc)</span></h4><div class="dk-people">${ppl || '<span class="muted">Không có người</span>'}</div>
        ${cont ? `<h4>Liền mạch</h4><div class="dk-row">${cont}</div>` : ""}
      </div>
      <div class="dk-marks" id="dk-marks" hidden></div></article>`;
    $("#dk-bar").hidden = false;
    const vid = $("#dk-main");
    if (vid && vid.tagName === "VIDEO") {
      const seen = () => S.watched.add(c.key);
      vid.addEventListener("ended", seen);
      vid.addEventListener("timeupdate", () => { if (vid.duration && vid.currentTime >= vid.duration - 0.25) seen(); });
    }
    const z = $("#dk-zoom"); if (z) z.onclick = (e) => { e.stopPropagation(); openPop(`<div class="dk-pop-in"><button type="button" class="btn" data-close>Đóng ✕</button><img class="dk-full" src="${esc(c.media.url)}" alt=""></div>`); };
    $("#dk-card").addEventListener("click", (e) => { const b = e.target.closest("[data-p]"); if (b) person(b.dataset.p); });
    swipe($("#dk-med"));
    if (c.kind === "clip") pressHold($("#dk-med"), () => { S.watched.add(c.key); say("Cho duyệt clip này không cần xem hết."); });
  }

  // ------------------------------------------------------------------ deciding
  const busy = () => S.sending || !$("#dk-pop").hidden;
  function fly(dir) { const k = $("#dk-card"); if (k) { k.style.transform = `translateX(${dir * 120}%) rotate(${dir * 10}deg)`; k.style.opacity = 0; } }
  function snap() { const k = $("#dk-card"); if (k) { k.style.transition = ""; k.style.transform = ""; } ["#dk-sl", "#dk-sr"].forEach((q) => { const x = $(q); if (x) x.style.opacity = 0; }); }
  async function approve(anyway) {
    const c = card();
    if (!c || S.marks || busy()) return;
    if (c.kind === "clip" && !S.watched.has(c.key) && !anyway) {
      snap();
      say("Chưa xem hết clip này. Xem đến hết, hoặc giữ nút “← Duyệt” 1 giây để duyệt luôn.", true);
      return;
    }
    fly(-1);
    await decide(c, { d: "ok" });
  }
  async function decide(c, body) {
    S.sending = true;
    try {
      const r = await api(`/api/videos/${S.vid}/deck/decide`, { key: c.key, ...body });
      c.decided = { d: r.rec.d, summary: r.rec.summary, at: r.rec.at };
      const q = queue(), i = q.findIndex((x) => x.key === c.key);
      const next = S.review ? q[i + 1] : q.find((x) => x.key !== c.key && !x.decided);
      S.cur = next ? next.key : null;
      if (!next) S.review = false;
      if (c.src === "app" && !S.review && !S.d.cards.some((x) => x.src === "app" && !x.decided)) {
        // the stop's last card: its "Gửi" card next, with the counts as the app has them now
        S.sig = ""; S.later = false;
        await load(false);
        setTimeout(() => show(), 200);
      } else setTimeout(() => show(S.cur), 200);
    } catch (e) {
      snap();
      say(e.message, true);
      if (e.status === 409) { S.cur = null; load(true); }
    } finally { S.sending = false; }
  }
  async function undo() {
    if (busy()) return;
    try {
      const r = await api(`/api/videos/${S.vid}/deck/undo`, {});
      if (!r.key) return say("Chưa có quyết định nào để hoàn tác.");
      S.sig = ""; S.cur = r.key;
      await load(false);
      show(r.key);
      say("Đã hoàn tác: quyết định lại mục này.");
    } catch (e) { say(e.message, true); }
  }
  async function sendStep() {
    try {
      const r = await api(`/api/videos/${S.vid}/deck/send`, {});
      say(r.notes ? `Đã gửi ${r.notes} mục có lỗi: app làm lại rồi hỏi lại bạn.` : "Đã gửi: app đi tiếp.");
      S.cur = null; load(true);
    } catch (e) { say(e.message, true); }
  }

  // ------------------------------------------------------------------ the mark tools
  function flag() {
    const c = card();
    if (!c || S.marks || busy()) return;
    snap();
    S.marks = { chips: [], who: [], pins: [], t: null, t2: null };
    const P = S.d.people;
    const chips = (list) => list.map((t) => `<button type="button" data-chip="${esc(t)}" aria-pressed="false">${esc(t)}</button>`).join("");
    const who = (c.people || []).map((s) => s[0] === "?" ? s.slice(1) : P[s]?.name || s);
    const m = $("#dk-marks");
    m.innerHTML = `<h4>Lỗi gì?</h4>
      ${c.kind === "clip" ? `<div class="dk-grp">Clip</div><div class="dk-chips">${chips(CLIP)}</div>` : ""}
      <div class="dk-grp">Người</div><div class="dk-chips">${chips(PEOPLE)}</div>
      <div class="dk-grp">Đồ vật · ánh sáng</div><div class="dk-chips">${chips([...THINGS, ...LIGHT])}</div>
      ${who.length ? `<div class="dk-grp">Lỗi ở người nào?</div><div class="dk-chips">${who.map((n) => `<button type="button" data-who="${esc(n)}" aria-pressed="false">${esc(n)}</button>`).join("")}</div>` : ""}
      ${c.kind === "image" ? '<p class="muted">Chạm vào ảnh để ghim chỗ sai (chạm lại vào ghim để bỏ).</p>'
        : '<div class="dk-time"><button type="button" class="btn small" id="dk-t">Ghi giây đang xem</button><span id="dk-tv" class="muted">Dừng clip ở chỗ sai rồi bấm (bấm lần hai: đến giây nào).</span></div>'}
      <textarea id="dk-txt" rows="3" maxlength="500" placeholder="Ghi thêm: sai thế nào, phải như thế nào…"></textarea>
      <label class="dk-learn"><input type="checkbox" id="dk-learn"><span><b>Học thành luật chung</b> <span class="muted">(mọi ảnh, clip sau của kênh sẽ tránh lỗi này; để trống nếu chỉ sai ở cảnh này)</span></span></label>
      <div class="dk-mact"><button type="button" class="btn dk-bad" id="dk-send-flag">Gửi lỗi</button><button type="button" class="btn" id="dk-cancel">Thôi</button></div>`;
    m.hidden = false;
    $("#dk-bar").hidden = true;
    m.onclick = (e) => {
      const b = e.target.closest("[data-chip],[data-who]");
      if (!b) return;
      const on = b.getAttribute("aria-pressed") !== "true";
      b.setAttribute("aria-pressed", on);
      const [list, v] = b.dataset.chip ? [S.marks.chips, b.dataset.chip] : [S.marks.who, b.dataset.who];
      if (on) list.push(v); else list.splice(list.indexOf(v), 1);
    };
    const t = $("#dk-t");
    if (t) t.onclick = () => {
      const vd = $("#dk-main"); if (!vd) return;
      vd.pause();
      const now = +vd.currentTime.toFixed(2);
      if (S.marks.t == null || S.marks.t2 != null) { S.marks.t = now; S.marks.t2 = null; } else if (now > S.marks.t) S.marks.t2 = now; else { S.marks.t2 = S.marks.t; S.marks.t = now; }
      $("#dk-tv").textContent = `Từ giây ${S.marks.t.toFixed(1)}${S.marks.t2 != null ? ` đến ${S.marks.t2.toFixed(1)}` : ""}`;
    };
    $("#dk-cancel").onclick = () => { closeMarks(); $("#dk-bar").hidden = false; };
    $("#dk-send-flag").onclick = () => {
      const mk = S.marks, note = $("#dk-txt").value.trim();
      if (!mk.chips.length && !mk.who.length && !mk.pins.length && !note && mk.t == null) { $("#dk-txt").placeholder = "Chọn ít nhất một lỗi, ghim một chỗ hoặc ghi vài chữ"; $("#dk-txt").focus(); return; }
      const body = { d: "loi", chips: mk.chips, who: mk.who, pins: mk.pins, note, learn: $("#dk-learn").checked, ...(mk.t != null ? { t: mk.t } : {}), ...(mk.t2 != null ? { t2: mk.t2 } : {}) };
      S.marks = null;
      fly(1);
      decide(c, body);
    };
    m.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function closeMarks() { S.marks = null; const m = S.el.querySelector("#dk-marks"); if (m) { m.hidden = true; m.innerHTML = ""; } S.el.querySelectorAll(".dk-pin").forEach((p) => p.remove()); }
  function pin(e) {   // a tap on the picture while marking: a pin there (or the pin there taken away)
    const m = $("#dk-med"), c = card();
    if (!S.marks || !m || c?.kind !== "image" || e.target.closest("button")) return;
    const r = $("#dk-main").getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    const hit = S.marks.pins.findIndex((p) => Math.hypot(p.x - x, p.y - y) < 0.04);
    if (hit >= 0) S.marks.pins.splice(hit, 1); else S.marks.pins.push({ x: +x.toFixed(3), y: +y.toFixed(3) });
    drawPins();
  }
  function drawPins() {
    const m = $("#dk-med"), img = $("#dk-main");
    m.querySelectorAll(".dk-pin").forEach((p) => p.remove());
    const r = img.getBoundingClientRect(), o = m.getBoundingClientRect();
    S.marks.pins.forEach((p) => { const d = document.createElement("div"); d.className = "dk-pin"; d.style.left = `${r.left - o.left + p.x * r.width}px`; d.style.top = `${r.top - o.top + p.y * r.height}px`; m.appendChild(d); });
  }

  // ------------------------------------------------------------------ a person's picture set
  function person(slug) {
    const p = S.d.people[slug]; if (!p) return;
    openPop(`<div class="dk-pop-in"><div class="dk-pop-h"><h3>${esc(p.name)}</h3><button type="button" class="btn" data-close>Đóng ✕</button></div>
      <div class="dk-sheets">${p.pics.map((m) => `<figure><img src="${esc(m.url)}" alt="${esc(`${p.name}, ${m.label}`)}" loading="lazy"><figcaption>${esc(m.label)}</figcaption></figure>`).join("")}</div></div>`);
  }
  function openPop(html) { const p = $("#dk-pop"); p.innerHTML = html; p.hidden = false; p.querySelector("[data-close]")?.focus(); }
  function closePop() { const p = $("#dk-pop"); p.hidden = true; p.innerHTML = ""; }

  // ------------------------------------------------------------------ swipe and keys
  function pressHold(el, fn) {   // a long press (PRESS ms, the finger not moved)
    let t = null, x = 0, y = 0;
    el.addEventListener("pointerdown", (e) => { x = e.clientX; y = e.clientY; clearTimeout(t); t = setTimeout(() => { t = null; fn(); }, PRESS); });
    el.addEventListener("pointermove", (e) => { if (t && Math.hypot(e.clientX - x, e.clientY - y) > 10) { clearTimeout(t); t = null; } });
    ["pointerup", "pointercancel", "pointerleave"].forEach((ev) => el.addEventListener(ev, () => { clearTimeout(t); t = null; }));
    el.addEventListener("contextmenu", (e) => e.preventDefault());
  }
  function swipe(m) {
    let sx = 0, sy = 0, dx = 0, live = false;
    const zoomed = () => (window.visualViewport?.scale || 1) > 1.01;
    m.addEventListener("click", pin);
    m.addEventListener("touchstart", (e) => {
      live = false;
      if (S.marks || busy() || e.touches.length > 1 || zoomed() || e.target.closest("button")) return;
      const t = e.touches[0];
      if (t.clientX < EDGE || t.clientX > innerWidth - EDGE) return;   // the screen's edge: the phone's own "back"
      if (e.target.tagName === "VIDEO" && t.clientY > e.target.getBoundingClientRect().bottom - 48) return;   // the clip's controls
      sx = t.clientX; sy = t.clientY; dx = 0; live = true;
    }, { passive: true });
    m.addEventListener("touchmove", (e) => {
      if (!live) return;
      if (e.touches.length > 1 || zoomed()) { live = false; snap(); return; }   // a second finger: a pinch, not a swipe
      const t = e.touches[0];
      dx = t.clientX - sx;
      if (Math.abs(t.clientY - sy) > Math.abs(dx)) return;
      const k = $("#dk-card"); k.style.transition = "none"; k.style.transform = `translateX(${dx}px) rotate(${dx / 40}deg)`;
      const f = Math.min(1, Math.abs(dx) / (innerWidth * 0.3));
      $("#dk-sl").style.opacity = dx < 0 ? f : 0; $("#dk-sr").style.opacity = dx > 0 ? f : 0;
    }, { passive: true });
    m.addEventListener("touchend", (e) => {
      if (!live) return;
      live = false;
      if (e.touches.length) { snap(); return; }
      const far = Math.abs(dx) >= innerWidth * 0.3, settled = Date.now() - S.shownAt >= DWELL;
      if (!far || !settled) { snap(); return; }
      if (dx < 0) approve(false); else { snap(); flag(); }
    });
    m.addEventListener("touchcancel", () => { live = false; snap(); });
  }
  function key(e) {
    if (!document.querySelector(".dk")) { stop(); return; }
    if (e.key === "Escape") { if (!$("#dk-pop").hidden) { closePop(); e.preventDefault(); return; } if (S.marks) { closeMarks(); $("#dk-bar").hidden = false; return; } }
    if (["TEXTAREA", "INPUT", "VIDEO", "SELECT"].includes(e.target.tagName) || !$("#dk-pop").hidden) return;   // (a clip's own keys seek)
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (S.marks) { S.marks.pins.pop(); drawPins(); } else undo();   // while marking: the last pin, not the last card
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || S.marks) return;
    if (e.key === "ArrowLeft") { e.preventDefault(); approve(false); }
    else if (e.key === "ArrowRight") { e.preventDefault(); flag(); }
  }

  window.VFDeck = { render };
})();
