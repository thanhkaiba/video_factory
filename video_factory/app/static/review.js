// The owner's review of a video's scene pictures (the owner, 2026-12-07: "vẽ xong cảnh nào thì cho tôi xem luôn ...
// phóng to ảnh, có các công cụ để viết, kẻ, khoanh vùng, bình luận"). #/review/<video id>: every scene, a picture as
// soon as it is drawn; a picture opens large, can be zoomed and moved, marked with a pen, lines, arrows, boxes,
// circles and words, and commented. The notes are kept per scene (app/review.py) for whoever mends it.
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pad = (i) => String(i).padStart(3, "0");
  const api = async (url, opt = {}) => {
    const r = await fetch(url, { ...opt, headers: { "Content-Type": "application/json", ...(opt.headers || {}) } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  };
  const TOOLS = [["hand", "✋", "Di chuyển / phóng to"], ["pen", "✏️", "Bút vẽ tay"], ["line", "／", "Kẻ đường thẳng"], ["arrow", "➚", "Mũi tên"],
    ["rect", "▭", "Khoanh vùng chữ nhật"], ["ellipse", "◯", "Khoanh tròn"], ["text", "T", "Viết chữ lên ảnh"]];
  const COLORS = ["#ff3b30", "#ffd60a", "#34c759", "#0a84ff", "#ffffff"];
  let state = { vid: 0, rows: [], opened: Date.now() / 1000, timer: null, filter: "all", hist: {}, logAfter: 0, words: {}, histAt: 0, rejs: [], passId: 0, scope: localStorage.getItem("vf-rvw-scope") || "pass" };

  // Each scene's road to its picture, read from the video's own log and storyboard (the owner, Tập 4: "show whether
  // a scene passed or not, how many times it was drawn again, how many times its words changed, and on top the total
  // and the share that had to be drawn again"): "Cảnh N: ảnh bị loại (why), sửa chỗ sai | sinh lại | giữ lần thử
  // tốt nhất (s/10)." Each rejection is one more drawing (a repair or a new one) with its own instruction.
  const REJ = /^Cảnh (\d+): ảnh bị loại \((.*)\), (sửa chỗ sai|sinh lại|giữ lần thử tốt nhất \((\d+)\/10\))/s;
  // This drawing pass: from the first "Chỉ vẽ ảnh: vẽ trên..." after the place pictures were last drawn (Tập 4 was
  // drawn before on a rented GPU and those pictures set aside: their rejections are not this pass's), else the whole log.
  function readLogs(logs) {
    for (const l of logs) {
      state.logAfter = Math.max(state.logAfter, l.id);
      const msg = l.msg || "";
      if (/^Vẽ ảnh bối cảnh chuẩn/.test(msg)) { state.placeId = l.id; state.passId = 0; }
      else if (/^Chỉ vẽ ảnh: vẽ trên/.test(msg) && !state.passId) state.passId = l.id;
      const m = REJ.exec(msg);
      if (m) state.rejs.push({ id: l.id, ts: l.ts, i: +m[1] - 1, why: m[2], score: m[4] != null ? +m[4] : null });
    }
    const from = state.scope === "all" ? 0 : state.passId || 0;
    state.hist = {};
    for (const r of state.rejs) {
      if (r.id < from) continue;
      const h = (state.hist[r.i] ||= { rej: 0, kept: 0, score: null, why: "" });
      h.rej++; h.why = r.why;
      if (r.score != null) { h.kept = r.ts; h.score = r.score; } else h.kept = 0;   // drawn again after a kept one
    }
  }
  async function loadHistory(force) {
    if (!force && Date.now() - state.histAt < 20000) return;
    state.histAt = Date.now();
    try {
      const v = await api(`/api/videos/${state.vid}?after=${state.logAfter}`);
      readLogs(v.logs || []);
      state.words = {};
      (v.storyboard?.scenes || []).forEach((s, i) => { if (s.words_before_review) state.words[i] = s.brief_review || "soát lại trước khi vẽ"; });
    } catch { /* the grid shows without it */ }
  }
  // passed (at the first try or later), kept with a fault (the best try, its score), being drawn again, not drawn
  function verdict(r) {
    const h = state.hist[r.i] || { rej: 0, kept: 0 };
    const kept = h.kept && !(r.drawn && r.drawn > h.kept + 5);   // a picture made after the kept one passed
    const st = !r.drawn ? (h.rej ? "redo" : "none") : kept ? "kept" : h.rej ? "later" : "first";
    return { st, rej: h.rej, score: h.score, why: h.why, words: (state.words[r.i] ? 1 : 0) + h.rej, mended: state.words[r.i] || "" };
  }
  // on each picture: one small icon pill (its full story on hover), the numbers only when there are some
  const ST = { first: ["✓", "rvw-ok", "Đạt ngay lần đầu"], later: ["✓", "rvw-ok", "Đạt sau khi vẽ lại"], kept: ["⚠", "rvw-bad", "Giữ bản lỗi (hết lượt thử)"],
    redo: ["⏳", "rvw-wip", "Đang vẽ lại"], none: ["", "", ""] };
  function badge(r) {
    const d = verdict(r);
    if (d.st === "none" && !d.mended) return "";
    const [icon, c, label] = ST[d.st];
    const tip = [label + (d.st === "kept" && d.score != null ? ` · ${d.score}/10` : ""), d.rej ? `Vẽ lại ${d.rej} lần. Lần cuối bị loại vì: ${d.why}` : "",
      d.mended ? `Lời tả được soát và sửa trước khi vẽ: ${d.mended}` : ""].filter(Boolean).join("\n\n");
    return `<span class="rvw-st ${c}" title="${esc(tip)}">${icon ? `<b>${icon}</b>` : ""}${d.st === "kept" && d.score != null ? `<i>${d.score}/10</i>` : ""}`
      + `${d.rej ? `<i>↻${d.rej}</i>` : ""}${d.words ? `<i>✎${d.words}</i>` : ""}</span>`;
  }
  function summary() {
    const ds = state.rows.map(verdict), n = (k) => ds.filter((d) => d.st === k).length;
    const total = state.rows.length, drawn = n("first") + n("later") + n("kept"), again = n("later") + n("kept"), rej = ds.reduce((a, d) => a + d.rej, 0);
    const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0);
    const tile = (icon, big, small, cls = "", tip = "") => `<div class="rvw-tile ${cls}" title="${esc(tip)}"><span class="rvw-ti">${icon}</span><b>${big}</b><small>${small}</small></div>`;
    return `<div class="rvw-prog" title="Đã vẽ ${drawn}/${total} cảnh"><span style="width:${pct(drawn, total)}%"></span></div><div class="rvw-tiles">`
      + tile("🖼", `${drawn}<em>/${total}</em>`, "đã vẽ")
      + tile("✓", n("first"), `đạt ngay · ${pct(n("first"), drawn)}%`, "ok", "Đạt ở lần vẽ đầu tiên")
      + tile("↻", n("later"), "đạt sau vẽ lại", "", "Bị loại rồi vẽ lại mới đạt")
      + tile("⚠", n("kept"), "giữ bản lỗi", n("kept") ? "bad" : "", "Hết lượt thử, giữ bản tốt nhất: cần vẽ lại sau")
      + tile("%", `${pct(again, drawn)}%`, "phải vẽ lại", "", `${rej} lần vẽ lại, trung bình ${drawn ? (rej / drawn).toFixed(1) : 0} lần mỗi cảnh`)
      + tile("✎", Object.keys(state.words).length, "lời tả đã soát", "", "Số cảnh có lời tả được soát và sửa trước khi vẽ")
      + `</div>`;
  }

  // the sketches (projects/<vid>/sketch, sets.sketches): each scene's plan from above and its frame, before drawing
  const sk = () => state.filter === "sketch" || state.filter === "board";
  const has = (r) => (sk() ? r.sketch : r.drawn);
  const src = (r) => (sk() ? `/files/${state.vid}/sketch/${pad(r.i)}.png?${Math.round(r.sketch)}` : `/files/${state.vid}/images/${pad(r.i)}.png?${Math.round(r.drawn)}`);
  // the grid shows small WebPs (thumbs.py); the viewer opens the full picture
  const small = (url, w = 480) => url.replace(/^\/files\//, "/thumb/").replace("?", `?w=${w}&t=`);
  // the picture opened to be looked at and marked: a 1280 WebP (~150 KB) instead of the 2 MB PNG, which over Tailscale
  // on a phone took seconds; the marks are kept as fractions of the picture, so they land the same (owner, 2026-12-09)
  const big = (url) => small(url, 1280);
  const smallSet = (url) => `src="${small(url, 320)}" srcset="${small(url, 320)} 320w, ${small(url, 480)} 480w" sizes="(max-width: 700px) 50vw, 240px" loading="lazy" decoding="async"`;
  function card(r) {
    const fresh = !sk() && r.drawn && r.drawn > state.opened;
    const note = sk() ? r.sketch_comment : r.comment || r.marks;
    return `<button type="button" class="rvw-card ${has(r) ? "" : "rvw-empty"}" data-i="${r.i}" aria-label="Cảnh ${r.i + 1}${has(r) ? "" : " (chưa có)"}">
      ${has(r) ? `<img alt="" ${smallSet(src(r))}>` : `<span class="rvw-wait">${sk() ? "Chưa phác thảo" : "Chưa vẽ"}</span>`}
      <span class="rvw-n">Cảnh ${r.i + 1}${r.shot ? ` · ${esc(r.shot)}` : ""}</span>
      ${sk() ? "" : badge(r)}${fresh ? '<span class="rvw-new">mới</span>' : ""}${!sk() && r.versions ? `<span class="rvw-ver" title="${r.versions} phiên bản cũ: mở cảnh để xem và chọn lại">🗂${r.versions}</span>` : ""}${note ? `<span class="rvw-note" title="${esc(sk() ? r.sketch_comment : r.comment)}">💬${!sk() && r.marks ? ` ✎${r.marks}` : ""}</span>` : ""}
    </button>`;
  }

  // ------------------------------------------------------------------ the storyboard board (review.board)
  // the owner, 2026-12-08: "màn review kịch bản như truyện tranh, vượt qua từng scene, có thoại, có sắp xếp nhân vật
  // tham gia, có cảnh đã dựng bằng blender, có các công cụ để comment khoanh vùng ... tôi duyệt thì mới tiếp đến bước gen ảnh"
  const FRAME = { wide: "Toàn cảnh", medium: "Trung cảnh", close: "Cận cảnh", over_shoulder: "Qua vai", insert: "Cận tay / đồ vật", hands: "Cận tay", object: "Cận đồ vật" };
  const FACE = { front: "nhìn ra", back: "quay lưng", left: "nghiêng trái", right: "nghiêng phải" };
  // how sure the director is that the scene needs no new picture or clip (app/confidence.py), as a small ring
  const sureBadge = (s) => s ? `<span class="bd-ring ${s.pct >= 80 ? "hi" : s.pct >= 60 ? "mid" : "lo"}" style="--p:${s.pct}" title="Đạo diễn tự tin ${s.pct}% cảnh này không phải vẽ lại">${s.pct}%</span>` : "";
  function panel(r) {
    const said = r.speakers.length ? `<p class="bd-line"><b>${r.speakers.map(esc).join(", ")}:</b> ${esc(r.narration)}</p>` : `<p class="bd-line bd-narr"><i>Lời dẫn:</i> ${esc(r.narration)}</p>`;
    const who = r.people.filter((p) => p.who !== "extra").map((p) => `<span class="bd-chip${r.speakers.includes(p.who) ? " bd-talk" : ""}">${esc(p.who)}<small> · ${esc(FACE[p.facing] || p.facing || "")}</small></span>`).join("");
    const extras = r.people.filter((p) => p.who === "extra").length;
    // the try-out with the characters' own pictures (after their sets are drawn), else the mannequins' frame
    const pic = r.previz ? `/files/${state.vid}/sketch/previz/${pad(r.i)}.png?${Math.round(r.previz)}` : r.img ? `/files/${state.vid}/sketch/frame/${pad(r.i)}.png?${Math.round(r.img)}` : r.sketch ? `/files/${state.vid}/sketch/${pad(r.i)}.png?${Math.round(r.sketch)}` : "";
    const note = r.comment || r.marks ? `<p class="bd-note">💬 ${esc(r.comment || "")}${r.marks ? ` <span class="muted">✎ ${r.marks} vùng khoanh</span>` : ""}</p>` : "";
    return `<article class="bd-panel${r.changed ? " bd-changed" : ""}${r.comment || r.marks ? " bd-noted" : ""}" data-i="${r.i}">
      <button type="button" class="bd-pic" data-open="${r.i}" aria-label="Mở cảnh ${r.i + 1} để góp ý, khoanh vùng">${pic ? `<img alt="" ${smallSet(pic)}>` : '<span class="rvw-wait">Chưa có phác thảo</span>'}
        ${r.top ? `<img class="bd-map" loading="lazy" decoding="async" alt="Sơ đồ từ trên xuống" src="${small(`/files/${state.vid}/sketch/_parts/${pad(r.i)}_top.png?${Math.round(r.top)}`, 320)}">` : ""}
        <span class="rvw-n">${r.i + 1}</span>${r.changed ? '<span class="rvw-new">đã dàn lại</span>' : ""}${sureBadge(r.sure)}</button>
      <div class="bd-text">
        <p class="bd-head"><b>${esc(FRAME[r.frame] || r.frame || "")}</b>${r.on ? ` vào ${esc(r.on)}` : ""}${r.over ? ` (qua vai ${esc(r.over)})` : ""} <span class="muted">· ${esc(r.place)}${r.time ? ` · ${esc(r.time)}` : ""}</span></p>
        ${said}
        <div class="bd-who">${who || '<span class="muted">Không có người trong khung</span>'}${extras ? `<span class="bd-chip bd-extra">+${extras} người qua đường</span>` : ""}</div>
        ${(r.refs || []).length ? `<div class="bd-refs" aria-label="Ảnh model sẽ nhận">${r.refs.map((x) => `<figure class="bd-ref${x.ok ? "" : " bad"}">${x.url ? `<img loading="lazy" decoding="async" alt="" src="${esc(small(x.url, 160))}">` : '<span class="bd-ref-miss">?</span>'}<figcaption>${esc(x.label)}${x.why ? `<b>${esc(x.why)}</b>` : ""}</figcaption></figure>`).join("")}</div>` : ""}
        ${(r.tests || []).length ? `<div class="bd-tests" aria-label="Bài kiểm tra của đạo diễn"><b>Bài kiểm tra của đạo diễn</b><ul>${r.tests.map((t) => `<li>${t.on === "clip" ? '<span class="bd-t-on">clip</span>' : ""}${esc(t.vi)}${t.must ? '<span class="bd-t-must" title="Trượt điều này thì vẽ lại">bắt buộc</span>' : ""}</li>`).join("")}</ul></div>` : ""}
        ${r.sure ? `<details class="bd-sure"><summary>Đạo diễn tự tin <b>${r.sure.pct}%</b> cảnh này không phải vẽ lại${r.sure.clip != null ? ` (ảnh ${r.sure.image}% · clip ${r.sure.clip}%)` : ""}</summary><ul>${r.sure.checks.map((x) => `<li class="${x.ok ? "ok" : "no"}">${x.ok ? "✓" : "⚠"} ${esc(x.what)}</li>`).join("")}</ul></details>` : r.risks.length ? `<ul class="bd-risk">${r.risks.map((x) => `<li>⚠ ${esc(x)}</li>`).join("")}</ul>` : ""}
        ${note}
        <button type="button" class="btn small" data-open="${r.i}">${r.comment || r.marks ? "Sửa góp ý" : "Góp ý / khoanh vùng"}</button>
      </div></article>`;
  }
  function drawBoard(box) {
    const rows = state.rows;
    const g = state.gate, noted = rows.filter((r) => r.comment || r.marks).length, risky = rows.filter((r) => r.risks.length).length;
    const bar = g ? `<div class="bd-bar card gate"><b>${g.stopped ? "Video đang chờ bạn duyệt kịch bản" : "Kịch bản"} · ${rows.length} cảnh · ⚠ ${risky} cảnh có chỗ dễ lỗi · 💬 ${noted} cảnh có góp ý</b>
        <p class="muted">Bấm vào ảnh của cảnh để khoanh vùng, viết góp ý. ${noted ? "Gửi góp ý: đạo diễn dàn lại những cảnh đó rồi mời bạn xem lại." : "Không có góp ý: duyệt là app bắt đầu vẽ ảnh."}</p>
        <div class="row"><button type="button" class="btn primary" id="bd-go">${noted ? `Gửi ${noted} góp ý, dàn lại` : "Duyệt kịch bản, bắt đầu vẽ"}</button>
        <button type="button" class="btn small" data-bf="${state.bf === "risk" ? "all" : "risk"}">${state.bf === "risk" ? "Hiện mọi cảnh" : "Chỉ cảnh có ⚠ / 💬 / đã dàn lại"}</button></div></div>`
      : `<p class="muted">Video không ở bước duyệt kịch bản: xem để tham khảo, góp ý lúc này chỉ được lưu lại.</p>`;
    const shown = state.bf === "risk" ? rows.filter((r) => r.risks.length || r.comment || r.marks || r.changed) : rows;
    box.className = "bd-board";
    box.innerHTML = bar + (shown.map(panel).join("") || '<p class="muted">Không có cảnh nào.</p>');
    box.querySelectorAll("[data-open]").forEach((b) => { b.onclick = () => openViewer(+b.dataset.open); });
    box.querySelectorAll("[data-bf]").forEach((b) => { b.onclick = () => { state.bf = b.dataset.bf; drawBoard(box); }; });
    const go = box.querySelector("#bd-go");
    if (go) go.onclick = async () => {
      go.disabled = true;
      try {
        const d = await api(`/api/videos/${state.vid}/board`, { method: "POST", body: JSON.stringify({ opened: g.opened }) });
        go.textContent = d.notes ? `Đã gửi ${d.notes} góp ý: đạo diễn đang dàn lại…` : "Đã duyệt: app bắt đầu vẽ.";
      } catch (e) { go.disabled = false; go.textContent = "Chưa gửi được: " + e.message; }
    };
    document.querySelector("#rvw-count").textContent = `${rows.length} cảnh`;
    return true;
  }

  function drawGrid() {
    const box = document.querySelector("#rvw-grid");
    if (!box) return false;
    if (state.filter === "board") return drawBoard(box);
    box.className = "rvw-grid";
    const rows = state.rows.filter((r) => ["all", "sketch"].includes(state.filter)
      || (state.filter === "drawn" ? r.drawn : state.filter === "kept" ? verdict(r).st === "kept" : state.filter === "again" ? verdict(r).rej > 0 : r.comment || r.marks));
    box.innerHTML = (sk() && state.site ? `<a class="rvw-card" href="/files/${state.vid}/sketch/site.png?${Math.round(state.site)}" target="_blank" rel="noopener"><img alt="" ${smallSet(`/files/${state.vid}/sketch/site.png?${Math.round(state.site)}`)}><span class="rvw-n">Sơ đồ khu nhà</span></a>` : "")
      + (rows.map(card).join("") || '<p class="muted">Không có cảnh nào.</p>');
    box.querySelectorAll("button.rvw-card").forEach((b) => { b.onclick = () => { const r = state.rows[+b.dataset.i]; if (has(r)) openViewer(r.i); }; });
    const drawn = state.rows.filter((r) => r.drawn).length, noted = state.rows.filter((r) => r.comment || r.marks).length;
    document.querySelector("#rvw-count").textContent = noted ? `💬 ${noted} cảnh có ghi chú` : `${drawn}/${state.rows.length}`;
    const sum = document.querySelector("#rvw-sum");
    if (sum) sum.innerHTML = summary();
    return true;
  }

  async function load() {
    if (!document.querySelector("#rvw-grid")) { clearInterval(state.timer); state.timer = null; return; }
    if (state.filter === "board") {
      try {
        const d = await api(`/api/videos/${state.vid}/board`);
        const k = JSON.stringify([d.gate, d.rows.map((r) => [r.img, r.comment, r.marks, r.changed, r.risks.length])]);
        if (k !== state.boardKey || !state.rows.length || state.rows[0].risks === undefined) {
          state.boardKey = k; state.rows = d.rows.map((r) => ({ ...r, sketch_comment: r.comment })); state.gate = d.gate; drawGrid();
        }
        document.querySelector("#rvw-step").textContent = d.gate ? "" : d.status || "";
      } catch (e) { document.querySelector("#rvw-grid").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
      return;
    }
    try {
      const key = () => JSON.stringify([state.site, state.rows.map((r) => [r.drawn, r.comment, r.marks, r.sketch, r.sketch_comment]), state.logAfter, Object.keys(state.words).length]);
      const before = key();
      const [d] = await Promise.all([api(`/api/videos/${state.vid}/review`), loadHistory(!state.rows.length)]);
      state.rows = d.scenes; state.site = d.site || 0;
      document.querySelector("#rvw-step").textContent = d.step || "";
      if (before !== key()) drawGrid();
    } catch (e) { document.querySelector("#rvw-grid").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
  }

  function render(el, vid, mode) {
    state = { ...state, vid, rows: [], opened: Date.now() / 1000, hist: {}, logAfter: 0, words: {}, histAt: 0, rejs: [], passId: 0, boardKey: "", gate: null, bf: state.bf || "all",
      filter: mode === "board" ? "board" : state.filter === "board" ? "all" : state.filter };
    el.innerHTML = `<section class="card rvw"><div class="head"><h2>Duyệt cảnh · video #${vid}</h2><span class="muted" id="rvw-count"></span></div>
      <p class="muted" id="rvw-step"></p>
      <div class="rvw-sum" id="rvw-sum"></div>
      <div class="rvw-bar2"><div class="rvw-filter" role="group" aria-label="Lọc cảnh">${[["all", "Tất cả"], ["drawn", "🖼 Đã vẽ"], ["again", "↻ Bị vẽ lại"], ["kept", "⚠ Giữ bản lỗi"], ["noted", "💬 Có ghi chú"], ["sketch", "✏️ Phác thảo"], ["board", "📖 Kịch bản"]].map(([k, t]) => `<button type="button" class="btn small ${state.filter === k ? "primary" : ""}" data-f="${k}">${t}</button>`).join("")}</div>
      <div class="seg rvw-scope" role="group" aria-label="Tính từ">${[["pass", "Lượt này"], ["all", "Mọi lượt"]].map(([k, t]) => `<button type="button" data-scope="${k}" aria-pressed="${state.scope === k}">${t}</button>`).join("")}</div></div>
      <div id="rvw-grid" class="rvw-grid"><p class="muted">Đang tải…</p></div></section>`;
    el.querySelectorAll("[data-scope]").forEach((b) => { b.onclick = () => { state.scope = b.dataset.scope; localStorage.setItem("vf-rvw-scope", state.scope); el.querySelectorAll("[data-scope]").forEach((x) => x.setAttribute("aria-pressed", x === b)); readLogs([]); drawGrid(); }; });
    el.querySelectorAll("[data-f]").forEach((b) => { b.onclick = () => { const was = state.filter; state.filter = b.dataset.f; el.querySelectorAll("[data-f]").forEach((x) => x.classList.toggle("primary", x === b)); if ((was === "board") !== (state.filter === "board")) { state.rows = []; state.boardKey = ""; load(); } else drawGrid(); }; });
    load();
    clearInterval(state.timer);
    state.timer = setInterval(() => { if (!document.hidden) load(); }, 8000);   // a scene shows as soon as it is drawn
  }

  // ------------------------------------------------------------------ the viewer: zoom, move, mark, comment
  function openViewer(i) {
    document.querySelector(".rvw-view")?.remove();
    const v = document.createElement("div");
    v.className = "rvw-view";
    v.setAttribute("role", "dialog");
    v.setAttribute("aria-label", `Cảnh ${i + 1}`);
    const r = state.rows[i], ofSketch = sk();
    v.innerHTML = `<div class="rvw-bar">
        <button type="button" class="btn" data-go="-1" aria-label="Cảnh trước">‹</button><b>Cảnh ${i + 1}${ofSketch ? " · phác thảo" : ""}</b><button type="button" class="btn" data-go="1" aria-label="Cảnh sau">›</button>
        <span class="rvw-tools" role="group" aria-label="Công cụ">${TOOLS.map(([k, ic, t]) => `<button type="button" class="btn" data-tool="${k}" title="${t}" aria-label="${t}">${ic}</button>`).join("")}</span>
        <span class="rvw-cols" role="group" aria-label="Màu">${COLORS.map((c) => `<button type="button" class="rvw-col" data-col="${c}" style="background:${c}" aria-label="Màu ${c}"></button>`).join("")}</span>
        <button type="button" class="btn" data-act="undo" title="Hoàn tác (Ctrl+Z)">↶</button><button type="button" class="btn" data-act="clear" title="Xoá hết nét vẽ">🗑</button>
        <button type="button" class="btn" data-act="out" aria-label="Thu nhỏ">−</button><button type="button" class="btn" data-act="fit" title="Vừa màn hình">⤢</button><button type="button" class="btn" data-act="in" aria-label="Phóng to">+</button>
        <button type="button" class="btn rvw-x" data-act="close" aria-label="Đóng">×</button></div>
      <div class="rvw-stage"><div class="rvw-layer"><img alt="Ảnh cảnh ${i + 1}" src="${big(src(r))}"><canvas></canvas></div></div>
      <div class="rvw-side"><p class="rvw-said">${esc(r.narration)}</p><p class="muted">${esc(r.place)}${r.cast.length ? ` · ${r.cast.map(esc).join(", ")}` : ""}</p>
        <label for="rvw-c">${ofSketch ? "Góp ý cho phác thảo (vị trí, hướng máy, ai ở đâu)" : "Bình luận cho cảnh này"}</label><textarea id="rvw-c" rows="4" placeholder="Sai gì, cần sửa thế nào…"></textarea>
        <div class="rvw-save"><button type="button" class="btn primary" data-act="save">Lưu ghi chú</button><span class="muted" id="rvw-saved"></span></div>
        ${ofSketch ? "" : '<div class="rvw-vers"><b>Phiên bản</b> <span class="muted" id="rvw-vnote"></span><div class="rvw-vlist" id="rvw-vlist"></div><div class="row" id="rvw-vact" hidden><button type="button" class="btn primary small" data-act="use">Dùng bản này</button><button type="button" class="btn small" data-act="back">Về bản đang dùng</button></div></div>'}</div>`;
    document.body.append(v);
    const stage = v.querySelector(".rvw-stage"), layer = v.querySelector(".rvw-layer"), img = layer.querySelector("img"), cv = layer.querySelector("canvas"), ctx = cv.getContext("2d");
    let tool = "pen", color = COLORS[0], shapes = [], cur = null, z = 1, px = 0, py = 0, dirty = false;
    const pointers = new Map();
    const setTool = (t) => { tool = t; v.querySelectorAll("[data-tool]").forEach((b) => b.classList.toggle("primary", b.dataset.tool === t)); stage.style.cursor = t === "hand" ? "grab" : "crosshair"; };
    const setCol = (c) => { color = c; v.querySelectorAll("[data-col]").forEach((b) => b.classList.toggle("on", b.dataset.col === c)); };
    setTool("pen"); setCol(color);
    const place = () => { layer.style.transform = `translate(${px}px, ${py}px) scale(${z})`; };
    const fit = () => {
      const s = stage.getBoundingClientRect();
      z = Math.min(s.width / img.naturalWidth, s.height / img.naturalHeight);
      px = (s.width - img.naturalWidth * z) / 2; py = (s.height - img.naturalHeight * z) / 2; place();
    };
    const zoomAt = (k, cx, cy) => {   // keep the point under the finger / cursor where it is
      const nz = Math.min(8, Math.max(0.1, z * k)); px = cx - (cx - px) * (nz / z); py = cy - (cy - py) * (nz / z); z = nz; place();
    };
    // one mark drawn on a canvas of size W x H (the screen layer, or the full-size picture when saving)
    function paint(g, s, W, H) {
      const P = s.pts.map(([x, y]) => [x * W, y * H]), lw = Math.max(2, W / 320);
      g.strokeStyle = g.fillStyle = s.color; g.lineWidth = lw; g.lineCap = g.lineJoin = "round";
      g.beginPath();
      if (s.tool === "pen") { P.forEach(([x, y], k) => (k ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke(); return; }
      if (s.tool === "text") {
        g.font = `bold ${Math.round(W / 40)}px system-ui, sans-serif`; g.lineWidth = lw * 1.6; g.strokeStyle = "rgba(0,0,0,.75)";
        g.strokeText(s.text, P[0][0], P[0][1]); g.fillText(s.text, P[0][0], P[0][1]); return;
      }
      const [a, b] = [P[0], P[P.length - 1]];
      if (s.tool === "line" || s.tool === "arrow") {
        g.moveTo(...a); g.lineTo(...b); g.stroke();
        if (s.tool === "arrow") { const t = Math.atan2(b[1] - a[1], b[0] - a[0]), h = lw * 6; g.beginPath(); g.moveTo(...b); g.lineTo(b[0] - h * Math.cos(t - 0.45), b[1] - h * Math.sin(t - 0.45)); g.lineTo(b[0] - h * Math.cos(t + 0.45), b[1] - h * Math.sin(t + 0.45)); g.closePath(); g.fill(); }
      } else if (s.tool === "rect") { g.strokeRect(a[0], a[1], b[0] - a[0], b[1] - a[1]); }
      else if (s.tool === "ellipse") { g.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.abs(b[0] - a[0]) / 2, Math.abs(b[1] - a[1]) / 2, 0, 0, Math.PI * 2); g.stroke(); }
    }
    const redraw = () => { ctx.clearRect(0, 0, cv.width, cv.height); [...shapes, ...(cur ? [cur] : [])].forEach((s) => paint(ctx, s, cv.width, cv.height)); };
    const at = (e) => { const b = cv.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - b.left) / b.width)), Math.min(1, Math.max(0, (e.clientY - b.top) / b.height))]; };
    let fitted = false;
    img.onload = () => {
      cv.width = img.naturalWidth; cv.height = img.naturalHeight; layer.style.width = img.naturalWidth + "px"; layer.style.height = img.naturalHeight + "px";
      if (fitted) { redraw(); return; }
      fitted = true;
      fit();
      api(`/api/videos/${state.vid}/scenes/${i}/review`).then((d) => { shapes = (ofSketch ? d.sketch_shapes : d.shapes) || []; v.querySelector("#rvw-c").value = (ofSketch ? d.sketch_comment : d.comment) || ""; redraw(); }).catch(() => {});
    };
    let vers = [], peek = null;   // the kept versions; the one shown on the stage instead of the picture in use
    const vlist = v.querySelector("#rvw-vlist");
    function drawVers() {
      if (!vlist) return;
      vlist.innerHTML = vers.map((x, k) => `<button type="button" class="rvw-vthumb ${(peek ? peek === x : x.current) ? "on" : ""}" data-v="${k}" title="${esc(x.label)} · ${new Date(x.at * 1000).toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}">
        <img loading="lazy" decoding="async" alt="" src="${small(x.url, 160)}"><small>${x.current ? "đang dùng" : esc(x.label)}</small></button>`).join("") || '<span class="muted">Chưa có bản cũ nào.</span>';
      v.querySelector("#rvw-vnote").textContent = vers.length > 1 ? `${vers.length - 1} bản cũ` : "";
      v.querySelector("#rvw-vact").hidden = !peek;
      vlist.querySelectorAll("[data-v]").forEach((b) => { b.onclick = () => { const x = vers[+b.dataset.v]; showVer(x.current ? null : x); }; });
    }
    function showVer(x) {
      peek = x; cv.style.visibility = x ? "hidden" : "";   // the marks belong to the picture in use
      img.src = x ? x.url : src(state.rows[i]); drawVers();
    }
    const loadVers = () => vlist && api(`/api/videos/${state.vid}/scenes/${i}/versions`).then((d) => { vers = d.versions; drawVers(); }).catch(() => {});
    loadVers();
    stage.addEventListener("wheel", (e) => { e.preventDefault(); const b = stage.getBoundingClientRect(); zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - b.left, e.clientY - b.top); }, { passive: false });
    let pinch = null, pan = null;
    stage.addEventListener("pointerdown", (e) => {
      stage.setPointerCapture(e.pointerId); pointers.set(e.pointerId, [e.clientX, e.clientY]);
      if (pointers.size === 2) {   // two fingers: zoom and move, whatever the tool
        cur = null; redraw(); const [p1, p2] = [...pointers.values()];
        pinch = { d: Math.hypot(p1[0] - p2[0], p1[1] - p2[1]), z, px, py, cx: (p1[0] + p2[0]) / 2, cy: (p1[1] + p2[1]) / 2 }; return;
      }
      if (tool === "hand") { pan = { x: e.clientX - px, y: e.clientY - py }; return; }
      if (tool === "text") {
        const t = prompt("Chữ viết lên ảnh:"); if (t) { shapes.push({ tool: "text", color, pts: [at(e)], text: t }); dirty = true; redraw(); }
        pointers.delete(e.pointerId); return;
      }
      cur = { tool, color, pts: [at(e)] };
    });
    stage.addEventListener("pointermove", (e) => {
      if (!pointers.has(e.pointerId)) return;
      pointers.set(e.pointerId, [e.clientX, e.clientY]);
      if (pinch && pointers.size === 2) {
        const [p1, p2] = [...pointers.values()], b = stage.getBoundingClientRect();
        const k = Math.hypot(p1[0] - p2[0], p1[1] - p2[1]) / pinch.d, cx = (p1[0] + p2[0]) / 2, cy = (p1[1] + p2[1]) / 2;
        z = pinch.z; px = pinch.px + (cx - pinch.cx); py = pinch.py + (cy - pinch.cy); zoomAt(k, cx - b.left, cy - b.top); return;
      }
      if (pan) { px = e.clientX - pan.x; py = e.clientY - pan.y; place(); return; }
      if (!cur) return;
      if (cur.tool === "pen") cur.pts.push(at(e)); else cur.pts = [cur.pts[0], at(e)];
      redraw();
    });
    const up = (e) => {
      pointers.delete(e.pointerId);
      if (pointers.size < 2) pinch = null;
      pan = null;
      if (cur && cur.pts.length > 1) { shapes.push(cur); dirty = true; }
      cur = null; redraw();
    };
    stage.addEventListener("pointerup", up); stage.addEventListener("pointercancel", up);
    async function save() {
      const out = document.createElement("canvas"); out.width = img.naturalWidth; out.height = img.naturalHeight;
      const g = out.getContext("2d"); g.drawImage(img, 0, 0); shapes.forEach((s) => paint(g, s, out.width, out.height));
      const comment = v.querySelector("#rvw-c").value;
      try {
        await api(`/api/videos/${state.vid}/scenes/${i}/review`, { method: "POST", body: JSON.stringify({ comment, shapes, of: ofSketch ? "sketch" : "picture", png: shapes.length ? out.toDataURL("image/png") : "" }) });
        dirty = false; v.querySelector("#rvw-saved").textContent = "Đã lưu " + new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
        Object.assign(state.rows[i], ofSketch ? { sketch_comment: comment } : { comment, marks: shapes.length });
        if (state.filter === "board") Object.assign(state.rows[i], { comment, marks: shapes.length });
        drawGrid();
      } catch (e) { v.querySelector("#rvw-saved").textContent = "Chưa lưu được: " + e.message; }
    }
    const said = () => (state.filter === "board" ? state.rows[i].comment : ofSketch ? state.rows[i].sketch_comment : state.rows[i].comment) || "";
    const close = async () => { if (dirty || v.querySelector("#rvw-c").value !== said()) await save(); v.remove(); document.removeEventListener("keydown", key); };
    const goTo = async (d) => {
      const drawn = state.rows.filter((x) => (ofSketch ? x.sketch : x.drawn)).map((x) => x.i), k = drawn.indexOf(i), n = drawn[k + d];
      if (n == null) return;
      await close(); openViewer(n);
    };
    v.querySelector("#rvw-c").addEventListener("input", () => { dirty = true; });
    v.querySelectorAll("[data-tool]").forEach((b) => { b.onclick = () => setTool(b.dataset.tool); });
    v.querySelectorAll("[data-col]").forEach((b) => { b.onclick = () => setCol(b.dataset.col); });
    v.querySelectorAll("[data-go]").forEach((b) => { b.onclick = () => goTo(+b.dataset.go); });
    const acts = { undo: () => { shapes.pop(); dirty = true; redraw(); }, clear: () => { shapes = []; dirty = true; redraw(); }, fit,
      in: () => { const b = stage.getBoundingClientRect(); zoomAt(1.3, b.width / 2, b.height / 2); }, out: () => { const b = stage.getBoundingClientRect(); zoomAt(1 / 1.3, b.width / 2, b.height / 2); },
      save, close, back: () => showVer(null),
      use: async () => {
        if (!peek) return;
        try {
          const d = await api(`/api/videos/${state.vid}/scenes/${i}/versions`, { method: "POST", body: JSON.stringify({ name: peek.name }) });
          vers = d.versions; state.rows[i].drawn = Date.now() / 1000; state.rows[i].versions = vers.length - 1;
          peek = null; cv.style.visibility = ""; img.src = big(src(state.rows[i]) + "&v=" + Date.now()); drawVers(); drawGrid();
          v.querySelector("#rvw-saved").textContent = "Đã đổi sang bản đã chọn (bản trước được giữ lại).";
        } catch (e) { v.querySelector("#rvw-saved").textContent = "Chưa đổi được: " + e.message; }
      } };
    v.querySelectorAll("[data-act]").forEach((b) => { b.onclick = () => acts[b.dataset.act](); });
    function key(e) {
      if (e.target.tagName === "TEXTAREA") return;
      if (e.key === "Escape") close(); else if (e.key === "ArrowLeft") goTo(-1); else if (e.key === "ArrowRight") goTo(1);
      else if ((e.ctrlKey || e.metaKey) && e.key === "z") acts.undo();
    }
    document.addEventListener("keydown", key);
    window.addEventListener("resize", fit, { once: true });
  }

  window.VFReview = { render };
})();
