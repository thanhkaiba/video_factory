// The timeline page (/timeline/<video>): the owner's editor for one video (2026-12-13), laid out like the big editors
// (Premiere, DaVinci, CapCut): rows top to bottom Chồng 2, Chồng 1 (layers over the picture), Video, Ảnh, Hiệu ứng,
// Lời, Tiếng động, Nhạc; a higher row covers a lower one; each row can be locked and hidden. Items are selected,
// dragged, trimmed by their edges (snapping to cuts and the playhead), split (S), duplicated (Ctrl+D), deleted (Del),
// every step undoable (Ctrl+Z / Ctrl+Y). I / O mark a stretch for a real test export. Layers are moved and scaled on
// the player. The library adds pictures, clips, sounds and music from this machine, the web or made from words.
// One shot open on the right: verdicts, lines, prompts (copy for Flow), versions, picture fixes.
// Data: /api/timeline/<id> (app/timeline_api.py).
(() => {
  const VID = Number(location.pathname.split("/").filter(Boolean).pop());
  const API = `/api/timeline/${VID}`;
  const HEAD = 70;   // the rows' name column
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mmss = (s) => { s = Math.max(0, s || 0); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; };
  const mmssf = (s) => `${mmss(s)}.${String(Math.floor(((s || 0) % 1) * 10))}`;
  const say = (m, bad) => { const t = $("toast"); t.textContent = m; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false; clearTimeout(say.k); say.k = setTimeout(() => (t.hidden = true), bad ? 7000 : 3000); };
  async function api(path, body, form) {
    const r = await fetch(API + path, body === undefined && !form ? {} : form ? { method: "POST", body: form } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || r.statusText);
    return j;
  }
  const edit = async (op, args = {}) => { try { setDoc(await api("/edit", { op, ...args })); return true; } catch (e) { say(e.message, true); return false; } };

  let D = null;            // the timeline
  let sel = { type: "shot", id: null };   // the selected item: shot | audio | fx | ov
  let t = 0, playing = false, pxs = 12, tab = "shot";
  let mark = { a: null, b: null };        // I / O
  const V = $("v"), I = $("i");
  const asrc = new Audio(); asrc.preload = "auto";   // a part drawn to another clip's sound (H3 to Flow's voices)
  const pool = new Map();                            // url -> Audio (lines, sound items)
  const ROWS = [["ov2", "Chồng 2 (lớp trên cùng)", "layers", "2"], ["ov1", "Chồng 1", "layers", "1"], ["vid", "Video", "film", ""], ["pic", "Ảnh", "image", ""], ["fx", "Hiệu ứng", "sparkles", ""],
    ["voice", "Lời", "mic", ""], ["sfx", "Tiếng động", "wave", ""], ["music", "Nhạc", "music", ""]];
  const shotIx = () => Math.max(0, D.shots.findIndex((s) => s.id === sel.id));
  const curShot = () => D.shots[sel.type === "shot" ? shotIx() : shotAt(t)];

  // ------------------------------------------------------------------ loading
  async function load() {
    D = await api("");
    document.title = `Timeline · ${D.publish.title || "video " + VID}`;
    $("title").textContent = D.publish.title || `Video ${VID}`;
    $("back").href = `/#/v/${VID}`;
    if (!sel.id) sel = { type: "shot", id: D.shots[0]?.id };
    drawAll(); watchTasks();
  }
  function setDoc(d) {
    D = d;
    if (sel.type === "shot" && !D.shots.some((s) => s.id === sel.id)) sel = { type: "shot", id: D.shots[Math.min(D.shots.length - 1, shotAt(t))].id };
    if (sel.type === "audio" && !D.audio.some((x) => x.id === sel.id)) sel = { type: "shot", id: curShot().id };
    if (sel.type === "fx" && !D.fx.some((x) => x.id === sel.id)) sel = { type: "shot", id: curShot().id };
    if (sel.type === "ov" && !D.overlays.some((x) => x.id === sel.id)) sel = { type: "shot", id: curShot().id };
    t = Math.min(t, Math.max(0, D.total - 0.01));
    drawAll();
  }
  function drawAll() { drawRows(); drawChips(); drawInspector(); drawWatermark(); paint(true); $("b-undo").disabled = !D.can_undo; $("b-redo").disabled = !D.can_redo; }
  function drawChips() {
    const s = D.summary;
    const chip = (f, icon, n, tip, style = "") => `<span class="chip" data-filter="${f}" title="${tip}" style="${style}">${ic(icon)}<b>${n}</b></span>`;
    $("chips").innerHTML = chip("all", "shot", s.shots, `${s.shots} cảnh · ${mmss(D.total)}`) + `<span class="chip" title="Dài">${ic("clock")}<b>${mmss(D.total)}</b></span>` +
      chip("noclip", "film", s.with_clip, `${s.with_clip} cảnh có clip · bấm: lọc cảnh chưa có clip`) + chip("todo", "check", s.ok, `${s.ok} đã duyệt · bấm: lọc cảnh chưa duyệt`, "color:var(--ok)") +
      (s.bad ? chip("bad", "x", s.bad, `${s.bad} cảnh bị đánh lỗi`, "color:var(--bad)") : "") +
      (s.stale ? chip("stale", "stale", s.stale, `${s.stale} clip cũ (ảnh đã sửa sau khi quay)`, "color:var(--warn)") : "") +
      (D.shots.some((x) => x.long) ? chip("long", "long", D.shots.filter((x) => x.long).length, `Cảnh dài hơn ${D.finish.pace_max} s`, "color:#e07a2c") : "") +
      (D.voices_ready ? "" : `<span class="chip" title="Đang chuẩn hoá độ to từng câu như bản xuất; xong thì tiếng trên trang khớp bản xuất">${ic("spinner", "spin")}</span>`);
    $("chips").querySelectorAll("[data-filter]").forEach((c) => (c.onclick = () => { $("filter").value = c.dataset.filter; drawRows(); say("Lọc: " + $("filter").selectedOptions[0].text + ". ⏭ / N đi tới cảnh kế trong bộ lọc"); }));
  }

  // ------------------------------------------------------------------ the rows
  function status(s) {
    if (s.clip && s.clip.stale) return ["stale", "⟲"];
    const k = s.layers.includes("clip") ? "clip" : "picture";
    const v = (s.ok || {})[k];
    return v === "ok" ? ["ok", "✓"] : v === "bad" ? ["bad", "✗"] : ["todo", "•"];
  }
  function shown(s) {
    const f = $("filter").value;
    if (f === "all") return true;
    const [st] = status(s);
    return f === "todo" ? st === "todo" : f === "bad" ? st === "bad" : f === "stale" ? st === "stale" : f === "long" ? s.long : !s.has_clip;
  }
  const isSel = (type, id) => sel.type === type && sel.id === id;
  const box = (x, w) => `left:${x * pxs}px;width:${Math.max(3, w * pxs - 1)}px`;
  function itemsOf(row) {
    const tr = D.tracks[row] || {};
    if (row === "pic" || row === "vid") return D.shots.map((s) => {
      // a shot sits on the row of what it shows: a clip on Video, a picture on Ảnh, both rows when it shows both (⬆
      // marks the upper layer); what it has but does not show is a faint outline, clicked to choose it
      const wide = s.dur * pxs, kind = row === "vid" ? "clip" : "picture", has = row === "vid" ? s.has_clip : s.has_picture;
      if (!s.layers.includes(kind)) return has ? `<div class="ghost" data-ghost="${esc(s.id)}" style="${box(s.start, s.dur)}" title="${esc(s.id)}: có ${row === "vid" ? "clip" : "ảnh"} nhưng không dùng. Bấm để chọn cảnh, đổi lớp ở bảng bên phải">${wide > 24 ? ic(row === "vid" ? "film" : "image") : ""}</div>` : "";
      const [st, txt] = status(s);
      const sk = row === "pic" && !(s.picture?.versions?.length);
      const upper = s.layers.length > 1 && s.layers[1] === kind;
      return `<div class="item it-${row}${sk ? " sketch" : ""}${row === "vid" && s.clip?.stale ? " stale" : ""}${s.long ? " long" : ""}${isSel("shot", s.id) ? " sel" : ""}" data-type="shot" data-id="${esc(s.id)}" data-row="${row}"
        style="${box(s.start, s.dur)};background-image:url('${row === "vid" ? s.clip_thumb : s.pic_thumb}');${shown(s) ? "" : "opacity:.25"}" title="${esc(s.id)} · ${s.dur.toFixed(2)} s${s.long ? " · cảnh dài" : ""}${upper ? " · lớp trên" : ""}">
        ${wide > 30 ? `<span class="tag">${upper ? "⬆ " : ""}${esc(s.id)}</span>` : ""}${wide > 60 && kind === (s.layers.includes("clip") ? "clip" : "picture") ? `<span class="st ${st}">${txt}</span>` : ""}
        ${tr.lock ? "" : `<span class="h l"></span><span class="h r"></span>`}</div>`;
    }).join("");
    if (row === "ov1" || row === "ov2") return D.overlays.filter((o) => `ov${o.lane || 1}` === row).map((o) =>
      `<div class="item it-ov${isSel("ov", o.id) ? " sel" : ""}" data-type="ov" data-id="${o.id}" data-row="${row}" style="${box(o.at, o.dur)}">${ic(o.kind === "video" ? "film" : "image")} ${esc(o.name || o.id)}${tr.lock ? "" : `<span class="h l"></span><span class="h r"></span>`}</div>`).join("");
    if (row === "fx") return D.fx.map((e) =>
      `<div class="item it-fx${isSel("fx", e.id) ? " sel" : ""}" data-type="fx" data-id="${e.id}" data-row="fx" style="${box(e.at, e.dur)}">${esc(FXN[e.kind] || e.kind)}${e.text ? ": " + esc(e.text) : ""}${tr.lock ? "" : `<span class="h l"></span><span class="h r"></span>`}</div>`).join("");
    if (row === "voice") return D.voice.map((l) => `<div class="item it-voice${l.narr ? "" : " char"}" data-seek="${l.at}" style="${box(l.at, l.dur)};${waveBg(l.url, l.skip, l.full)}" title="${l.narr ? "lời dẫn" : "lời nhân vật"} · bấm để nghe từ đây"></div>`).join("");
    return D.audio.filter((e) => e.track === row).map((e) =>
      `<div class="item it-${row}${isSel("audio", e.id) ? " sel" : ""}" data-type="audio" data-id="${e.id}" data-row="${row}" style="${box(e.at, e.len)};${waveBg(e.url, e.cut_in || 0, e.full || 0)}">${ic(row === "music" ? "music" : "wave")} ${esc(e.name || e.id)} · ${Math.round(e.gain * 100)}%${tr.lock ? "" : `<span class="h l"></span><span class="h r"></span>`}</div>`).join("");
  }
  // a sound's waveform behind its block: the whole file's picture, shifted by the trim (full: the file's length)
  function waveBg(url, cut, full) {
    const p = (url.split("p=")[1] || "").split("&")[0];
    if (!p || !full) return "";
    return `background-image:url('${API}/wave?p=${p}');background-size:${full * pxs}px 100%;background-position:${-cut * pxs}px 0;background-repeat:no-repeat`;
  }
  const FXI = { fade_in: "sun", fade_out: "eyeoff", dip: "stale", flash: "sparkles", text: "type" };
  const FXN = { fade_in: "Hiện dần", fade_out: "Tối dần", dip: "Qua đen", flash: "Chớp trắng", text: "Chữ" };
  function drawRows() {
    const W = Math.ceil(D.total * pxs) + 300;
    $("ruler").style.width = W + "px";
    const step = pxs > 40 ? 2 : pxs > 20 ? 5 : pxs > 8 ? 15 : pxs > 4 ? 30 : 60;
    let r = `<div class="io" id="io"></div>`;
    for (let x = 0; x <= D.total; x += step) r += `<span style="left:${x * pxs}px">${mmss(x)}</span>`;
    $("ruler").innerHTML = r;
    $("rows").innerHTML = ROWS.map(([k, n, icon, sub]) => {
      const tr = D.tracks[k] || {};
      const eye = ["voice", "sfx", "music"].includes(k) ? ["vol", "mute"] : ["eye", "eyeoff"];
      const empty = (k === "ov1" || k === "ov2") && !D.overlays.some((o) => `ov${o.lane || 1}` === k);
      return `<div class="row2 r-${k}${empty ? " empty" : ""}${tr.lock ? " locked" : ""}${tr.hide ? " hidden" : ""}"><div class="head"><span title="${n}">${ic(icon)}${sub ? `<sub>${sub}</sub>` : ""}</span>
        <button data-tr="${k}" data-f="hide" class="${tr.hide ? "on" : ""}" title="${n}: ${tr.hide ? "đang ẩn / tắt tiếng, không xuất" : "ẩn / tắt tiếng"}">${ic(tr.hide ? eye[1] : eye[0])}</button>
        ${k === "voice" ? "" : `<button data-tr="${k}" data-f="lock" class="${tr.lock ? "on" : ""}" title="${n}: ${tr.lock ? "đang khoá" : "khoá"}">${ic(tr.lock ? "lock" : "unlock")}</button>`}</div>
        <div class="lane" data-row="${k}" style="width:${W}px">${itemsOf(k)}</div></div>`;
    }).join("");
    $("rows").querySelectorAll("[data-tr]").forEach((b) => (b.onclick = () => edit("track", { track: b.dataset.tr, [b.dataset.f]: !D.tracks[b.dataset.tr][b.dataset.f] })));
    $("playhead").style.height = $("ruler").offsetHeight + $("rows").scrollHeight + "px";
    $("playhead").style.bottom = "auto";
    drawIO();
  }
  function drawIO() {
    const el = $("io"); if (!el) return;
    if (mark.a == null && mark.b == null) { el.style.display = "none"; return; }
    const a = mark.a ?? 0, b = mark.b ?? D.total;
    el.style.display = "block"; el.style.left = a * pxs + "px"; el.style.width = Math.max(2, (b - a) * pxs) + "px";
  }

  // dragging: move an item, trim it by an edge; a shot's body dragged onto another place reorders the shots
  const edges = () => {
    const xs = [0, D.total, t];
    for (const s of D.shots) xs.push(s.start, s.start + s.dur);
    for (const e of D.audio) xs.push(e.at, e.at + e.len);
    for (const e of D.fx) xs.push(e.at, e.at + e.dur);
    for (const e of D.overlays) xs.push(e.at, e.at + e.dur);
    return xs;
  };
  const snap = (x, skip) => {
    if (!$("snap").checked) return x;
    let best = x, d = 8 / pxs;
    for (const e of edges()) if (Math.abs(e - x) < d && !(skip && Math.abs(e - skip) < 1e-6)) { best = e; d = Math.abs(e - x); }
    return best;
  };
  $("rows").addEventListener("pointerdown", (ev) => {
    const gh = ev.target.closest("[data-ghost]");
    if (gh) { const s = D.shots.find((x) => x.id === gh.dataset.ghost); select("shot", s.id); seek(s.start + 0.01); return; }
    const vs = ev.target.closest("[data-seek]");
    if (vs) { seek(+vs.dataset.seek); return; }
    const it = ev.target.closest(".item[data-type]");
    if (!it) { const lane = ev.target.closest(".lane"); if (lane) { const r = lane.getBoundingClientRect(); seek((ev.clientX - r.left) / pxs); } return; }
    const type = it.dataset.type, id = it.dataset.id, row = it.dataset.row;
    select(type, id);
    if (D.tracks[row]?.lock) return;
    const edge = ev.target.classList.contains("h") ? (ev.target.classList.contains("l") ? "l" : "r") : "";
    const obj = type === "shot" ? D.shots.find((s) => s.id === id) : type === "audio" ? D.audio.find((x) => x.id === id) : type === "fx" ? D.fx.find((x) => x.id === id) : D.overlays.find((x) => x.id === id);
    if (!obj) return;
    const x0 = ev.clientX, len0 = type === "audio" ? obj.len : obj.dur, at0 = type === "shot" ? obj.start : obj.at, cut0 = obj.cut_in || 0;
    let moved = false, res = null;
    it.setPointerCapture(ev.pointerId);
    it.onpointermove = (m) => {
      const dx = (m.clientX - x0) / pxs;
      if (Math.abs(m.clientX - x0) > 3) moved = true;
      if (!moved) return;
      if (type === "shot") {
        const max = obj.src_len;
        if (edge === "r") { let d = Math.max(0.2, snap(at0 + len0 + dx) - at0); if (max) d = Math.min(d, max - cut0); res = { op: "trim", sid: id, cut_in: cut0, dur: d }; it.style.width = d * pxs + "px"; }
        else if (edge === "l") { let c = Math.max(0, cut0 + dx); c = Math.min(c, cut0 + len0 - 0.2); res = { op: "trim", sid: id, cut_in: c, dur: len0 - (c - cut0) }; it.style.left = (at0 + (c - cut0)) * pxs + "px"; it.style.width = res.dur * pxs + "px"; }
        else { it.style.transform = `translateX(${dx * pxs}px)`; const mid = at0 + dx + len0 / 2; let to = D.shots.findIndex((s) => mid < s.start + s.dur / 2); if (to < 0) to = D.shots.length - 1; const from = D.shots.findIndex((s) => s.id === id); if (to > from) to -= 1; res = to === from ? null : { op: "move", sid: id, to }; }
      } else {
        const op = type === "audio" ? "audio_set" : type === "fx" ? "fx_set" : "ov_set";
        if (edge === "r") { const d = Math.max(0.1, snap(at0 + len0 + dx) - at0); res = { op, id, dur: d }; it.style.width = d * pxs + "px"; }
        else if (edge === "l") { let a = Math.min(snap(at0 + dx), at0 + len0 - 0.1); if (type !== "fx") a = Math.max(a, at0 - cut0); a = Math.max(0, a); res = { op, id, at: a, dur: len0 - (a - at0), ...(type !== "fx" ? { cut_in: cut0 + (a - at0) } : {}) }; it.style.left = a * pxs + "px"; it.style.width = res.dur * pxs + "px"; }
        else {
          const a = Math.max(0, snap(at0 + dx, at0)); res = { op, id, at: a }; it.style.left = a * pxs + "px";
          if (type === "ov") { const lane = document.elementFromPoint(m.clientX, m.clientY)?.closest(".lane"); if (lane && /^ov[12]$/.test(lane.dataset.row)) res.lane = +lane.dataset.row.slice(2); }
        }
      }
    };
    it.onpointerup = () => {
      it.onpointermove = it.onpointerup = null;
      if (!moved) { if (type === "shot") seek(obj.start + 0.01); else seek(obj.at); return; }
      if (res) { if (type === "audio" && res.dur != null) res.dur = +res.dur.toFixed(3); edit(res.op, res); } else drawRows();
    };
  });
  function select(type, id) {
    sel = { type, id };
    document.querySelectorAll(".item.sel").forEach((x) => x.classList.remove("sel"));
    document.querySelectorAll(`.item[data-type="${type}"][data-id="${CSS.escape(id)}"]`).forEach((x) => x.classList.add("sel"));
    drawInspector(); paint(true);
  }
  $("ruler").addEventListener("click", (e) => { const r = $("ruler").getBoundingClientRect(); seek((e.clientX - r.left) / pxs); });
  $("zoom").addEventListener("input", (e) => { const c = t; pxs = +e.target.value; drawRows(); paint(true); const tl = $("tl"); tl.scrollLeft = HEAD + c * pxs - tl.clientWidth / 2; });
  $("filter").addEventListener("change", drawRows);
  // a file dropped on a row goes there: a picture or clip onto a shot, a sound onto Tiếng động / Nhạc, anything onto Chồng
  $("rows").addEventListener("dragover", (e) => e.preventDefault());
  $("rows").addEventListener("drop", async (e) => {
    e.preventDefault();
    const f = e.dataTransfer.files[0], lane = e.target.closest(".lane"); if (!f || !lane) return;
    const r = lane.getBoundingClientRect(), at = Math.max(0, (e.clientX - r.left) / pxs), row = lane.dataset.row;
    const it = e.target.closest(".item[data-type=shot]");
    if ((row === "pic" || row === "vid") && it) return upload(it.dataset.id, f);
    if (row === "pic" || row === "vid") { const s = D.shots[shotAt(at)]; return upload(s.id, f); }
    put(f, row === "music" || row === "sfx" ? "audio" : "overlay", { track: row, at, lane: row === "ov2" ? 2 : 1 });
  });
  async function put(f, kind, o = {}) {
    const fd = new FormData(); fd.append("kind", kind); fd.append("file", f);
    for (const [k, v] of Object.entries(o)) fd.append(k, v);
    say("Đang thêm " + f.name + "...");
    try { setDoc(await api("/put", undefined, fd)); say("Đã thêm " + f.name); } catch (e) { say(e.message, true); }
  }

  // ------------------------------------------------------------------ playing
  const shotAt = (x) => {   // by the next shot's start: starts are whole frames, lengths are not
    for (let i = 0; i < D.shots.length - 1; i++) if (x < D.shots[i + 1].start) return i;
    return D.shots.length - 1;
  };
  function partAt(s, off) {
    let a = 0;
    for (const p of s.play) { if (off < a + p.dur || p === s.play[s.play.length - 1]) return [p, off - a]; a += p.dur; }
    return [null, 0];
  }
  const muted = (s, off) => (s.sound?.mute || []).some(([a, b]) => off >= a && off < b);
  function seek(x) { t = Math.max(0, Math.min(D.total - 0.01, x)); for (const a of pool.values()) a.pause(); paint(true); }
  function sync(el, want, hard) { if (hard || Math.abs(el.currentTime - want) > 0.3) { try { el.currentTime = want; } catch (e) { /* not loaded */ } } }
  // how much someone is speaking around x, eased over 0.4 s as the export's ducking is (0 silent .. 1 speaking)
  function duckAt(x) {
    let v = 0;
    for (const c of D.cues) { if (c[0] - 0.2 > x || c[1] + 0.2 < x) continue; v = Math.max(v, Math.min(1, (x - c[0] + 0.2) / 0.4, (c[1] + 0.2 - x) / 0.4)); }
    return Math.max(0, v);
  }
  const MOT = { push_in: [1, 1.08, .5, .5, .5, .5], push_out: [1.08, 1, .5, .5, .5, .5], pan_left: [1.08, 1.08, 1, 0, .5, .5], pan_right: [1.08, 1.08, 0, 1, .5, .5],
    tilt_up: [1.08, 1.08, .5, .5, 1, 0], tilt_down: [1.08, 1.08, .5, .5, 0, 1], still: [1, 1, .5, .5, .5, .5] };
  const MOTN = { push_in: "Đẩy vào", push_out: "Kéo ra", pan_left: "Lia sang trái", pan_right: "Lia sang phải", tilt_up: "Lia lên", tilt_down: "Lia xuống", still: "Đứng yên" };
  function motionCss(m, k) {   // the export's zoompan on the page: zoom from -> to, the window moving across
    const [z0, z1, x0, x1, y0, y1] = MOT[m] || MOT.push_in, z = z0 + (z1 - z0) * k, x = x0 + (x1 - x0) * k, y = y0 + (y1 - y0) * k;
    return `scale(${z}) translate(${((0.5 - x) * (z - 1) / z * 100).toFixed(3)}%, ${((0.5 - y) * (z - 1) / z * 100).toFixed(3)}%)`;
  }
  function sound(url, want, vol, on, hard) {   // one sound of the pool kept in step with the play position
    let a = pool.get(url);
    if (!on) { if (a && !a.paused) a.pause(); return; }
    if (!a) { a = new Audio(url); a.preload = "auto"; pool.set(url, a); }
    a.volume = Math.max(0, Math.min(1, vol));
    if (!playing) { if (!a.paused) a.pause(); return; }
    if (a.paused) { sync(a, want, true); a.play().catch(() => {}); } else sync(a, want, hard);
  }
  function paint(hard) {
    if (!D) return;
    const i = shotAt(t), s = D.shots[i], off = t - s.start, src = off + (s.cut_in || 0);
    if (playing && sel.type === "shot" && sel.id !== s.id) { sel = { type: "shot", id: s.id }; drawInspector(); document.querySelectorAll(".item.sel").forEach((x) => x.classList.remove("sel")); document.querySelectorAll(`.item[data-type=shot][data-id="${CSS.escape(s.id)}"]`).forEach((x) => x.classList.add("sel")); }
    const [p, poff] = s.play.length ? partAt(s, src) : [null, 0];
    const own = s.sound?.own !== false;
    if (p && !p.image) {
      if (V.src !== location.origin + p.src) { V.src = p.src; hard = true; }
      V.style.display = ""; I.style.display = "none"; $("nomedia").style.display = "none";
      sync(V, Math.min(poff, Math.max(0, (V.duration || 99) - 0.05)), hard);
      V.volume = own && !p.asrc && !muted(s, src) ? Math.min(1, p.gain ?? 1) : 0;
      if (playing && V.paused) V.play().catch(() => {}); if (!playing && !V.paused) V.pause();
    } else {
      if (!V.paused) V.pause();
      V.style.display = "none";
      if (p) { if (I.getAttribute("src") !== p.src) I.src = p.src; I.style.display = ""; $("nomedia").style.display = "none"; I.style.transform = motionCss(s.motion, Math.min(1, off / Math.max(0.1, s.dur))); }
      else { I.style.display = "none"; $("nomedia").style.display = ""; }
    }
    if (p && p.asrc && own) {
      if (asrc.src !== location.origin + p.asrc) { asrc.src = p.asrc; hard = true; }
      sync(asrc, p.ass + poff, hard); asrc.volume = muted(s, src) ? 0 : 1;
      if (playing && asrc.paused) asrc.play().catch(() => {});
    } else if (!asrc.paused) asrc.pause();
    if (!playing && !asrc.paused) asrc.pause();
    const talk = duckAt(t);
    for (const l of D.voice) sound(l.url, l.skip + t - l.at, 1, !D.tracks.voice.hide && t >= l.at && t < l.at + l.dur, hard);
    for (const e of D.audio) {
      const inside = t >= e.at && t < e.at + e.len, loc = t - e.at;
      let g = e.gain;
      if (e.fade_in) g *= Math.min(1, loc / e.fade_in);
      if (e.fade_out) g *= Math.min(1, (e.len - loc) / e.fade_out);
      if (e.duck < 1) g *= 1 - (1 - e.duck) * talk;
      sound(e.url, (e.cut_in || 0) + loc, g, !D.tracks[e.track].hide && inside, hard);
    }
    paintLayers(hard);
    paintTop(hard);
    paintFx();
    const sub = D.finish.subs;
    const cue = D.cues.find((c) => t >= c[0] && t < c[1]);
    const el = $("subs"), fit = fitRect();
    el.style.display = sub.on ? "" : "none"; el.textContent = cue ? cue[2] : ""; el.style.color = cue && !cue[3] ? sub.talk : "#fff";
    el.style.top = fit.y + fit.h * sub.y + "px"; el.style.fontSize = fit.h * sub.size + "px"; el.style.left = fit.x + fit.w * 0.05 + "px"; el.style.right = $("screen").clientWidth - fit.x - fit.w * 0.95 + "px";
    placeWatermark(fit);
    $("time").textContent = `${mmssf(t)} / ${mmss(D.total)}`;
    $("shotlabel").textContent = `${s.id} · ${{ clip: "clip", picture: "ảnh", sketch: "phác hoạ", none: "trống" }[s.media]}${s.clip?.stale ? " · clip cũ" : ""}`;
    $("playhead").style.left = HEAD + t * pxs + "px";
    if (playing) { const tl = $("tl"), x = HEAD + t * pxs; if (x < tl.scrollLeft + HEAD + 40 || x > tl.scrollLeft + tl.clientWidth - 80) tl.scrollLeft = x - HEAD - 200; }
    const c = D.finish.color, warm = c.warm || 0;
    for (const x of [V, I]) x.style.filter = `brightness(${1 + (c.bright || 0)}) contrast(${c.contrast ?? 1}) saturate(${c.sat ?? 1})${warm > 0 ? ` sepia(${warm * 0.25})` : warm < 0 ? ` hue-rotate(${warm * 12}deg)` : ""}`;
  }
  function fitRect() {   // where the 16:9 picture sits inside the screen
    const sc = $("screen"), [W, H] = D.size || [1280, 720], k = Math.min(sc.clientWidth / W, sc.clientHeight / H);
    return { x: (sc.clientWidth - W * k) / 2, y: (sc.clientHeight - H * k) / 2, w: W * k, h: H * k };
  }
  // the layers over the picture, as the export lays them: dragged to move, the corner to scale
  function paintLayers(hard) {
    const fit = fitRect(), host = $("layers");
    const on = D.overlays.filter((o) => !D.tracks[`ov${o.lane || 1}`].hide && t >= o.at && t < o.at + o.dur).sort((a, b) => (a.lane || 1) - (b.lane || 1));
    const keep = new Set(on.map((o) => o.id));
    host.querySelectorAll(".layer:not(.top)").forEach((el) => { if (!keep.has(el.dataset.id)) el.remove(); });
    for (const o of on) {
      let el = host.querySelector(`.layer[data-id="${o.id}"]`);
      if (!el) {
        el = document.createElement("div"); el.className = "layer"; el.dataset.id = o.id;
        el.innerHTML = (o.kind === "video" ? `<video src="${o.url}" muted playsinline preload="auto"></video>` : `<img src="${o.url}">`) + `<span class="grip"></span>`;
        host.appendChild(el); wireLayer(el);
      }
      el.classList.toggle("sel", isSel("ov", o.id));
      el.style.left = fit.x + fit.w * o.x + "px"; el.style.top = fit.y + fit.h * o.y + "px"; el.style.width = fit.w * o.scale + "px"; el.style.opacity = o.opacity;
      el.style.zIndex = o.lane || 1;
      const v = el.querySelector("video");
      if (v) { sync(v, (o.cut_in || 0) + t - o.at, hard); v.volume = Math.min(1, o.gain || 0); v.muted = !(o.gain > 0); if (playing && v.paused) v.play().catch(() => {}); if (!playing && !v.paused) v.pause(); }
    }
  }
  // the shot's upper layer (a picture over its clip, or a clip over its picture), placed and sized like a layer
  function paintTop(hard) {
    const host = $("layers"), s = D.shots[shotAt(t)];
    let el = host.querySelector(".layer.top");
    if (!s.top_play.length) { if (el) el.remove(); return; }
    const [p, poff] = partAt({ play: s.top_play }, t - s.start + (s.cut_in || 0));
    if (el && (el.dataset.sid !== s.id || el.dataset.src !== p.src)) { el.remove(); el = null; }
    if (!el) {
      el = document.createElement("div"); el.className = "layer top"; el.dataset.sid = s.id; el.dataset.src = p.src;
      el.innerHTML = (p.image ? `<img src="${p.src}">` : `<video src="${p.src}" playsinline preload="auto"></video>`) + `<span class="grip"></span>`;
      host.appendChild(el); wireTop(el); hard = true;
    }
    const fit = fitRect(), o = s.top;
    el.style.left = fit.x + fit.w * o.x + "px"; el.style.top = fit.y + fit.h * o.y + "px"; el.style.width = fit.w * o.scale + "px"; el.style.opacity = o.opacity; el.style.zIndex = 0;
    el.classList.toggle("sel", isSel("shot", s.id));
    const v = el.querySelector("video");
    if (v) {
      sync(v, poff, hard);
      v.volume = s.sound?.own !== false && !muted(s, t - s.start + (s.cut_in || 0)) ? Math.min(1, p.gain ?? 1) : 0;
      if (playing && v.paused) v.play().catch(() => {}); if (!playing && !v.paused) v.pause();
    }
  }
  function wireTop(el) {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault(); e.stopPropagation();
      const s = D.shots.find((x) => x.id === el.dataset.sid); if (!s) return;
      select("shot", s.id);
      if (D.tracks.pic.lock || D.tracks.vid.lock) return say("Dòng Ảnh hoặc Video đang khoá", true);
      const fit = fitRect(), x0 = e.clientX, y0 = e.clientY, a = { ...s.top }, scale = e.target.classList.contains("grip");
      el.setPointerCapture(e.pointerId);
      el.onpointermove = (m) => {
        if (scale) s.top.scale = Math.max(0.05, Math.min(2, a.scale + (m.clientX - x0) / fit.w));
        else { s.top.x = a.x + (m.clientX - x0) / fit.w; s.top.y = a.y + (m.clientY - y0) / fit.h; }
        paintTop(false);
      };
      el.onpointerup = () => { el.onpointermove = el.onpointerup = null; edit("layers", { sid: s.id, top: { x: +s.top.x.toFixed(4), y: +s.top.y.toFixed(4), scale: +s.top.scale.toFixed(4) } }); };
    });
  }
  function wireLayer(el) {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault(); e.stopPropagation();
      const o = D.overlays.find((x) => x.id === el.dataset.id); if (!o) return;
      select("ov", o.id);
      if (D.tracks[`ov${o.lane || 1}`].lock) return say("Dòng chồng đang khoá", true);
      const fit = fitRect(), x0 = e.clientX, y0 = e.clientY, a = { ...o }, scale = e.target.classList.contains("grip");
      el.setPointerCapture(e.pointerId);
      el.onpointermove = (m) => {
        if (scale) o.scale = Math.max(0.05, Math.min(2, a.scale + (m.clientX - x0) / fit.w));
        else { o.x = a.x + (m.clientX - x0) / fit.w; o.y = a.y + (m.clientY - y0) / fit.h; }
        paintLayers(false);
      };
      el.onpointerup = () => { el.onpointermove = el.onpointerup = null; edit("ov_set", { id: o.id, x: +o.x.toFixed(4), y: +o.y.toFixed(4), scale: +o.scale.toFixed(4) }); };
    });
  }
  function paintFx() {
    const lay = $("fxlayer"), txt = $("fxtext"), fit = fitRect();
    let op = 0, color = "#000", text = "";
    if (!D.tracks.fx.hide) for (const e of D.fx) {
      if (t < e.at || t >= e.at + e.dur) continue;
      const k = (t - e.at) / e.dur;
      if (e.kind === "text") { text = e.text; txt.style.top = fit.y + fit.h * (e.y ?? 0.4) + "px"; txt.style.fontSize = fit.h * (e.size || 0.08) + "px"; continue; }
      const v = e.kind === "fade_in" ? 1 - k : e.kind === "fade_out" ? k : 1 - Math.abs(k * 2 - 1);
      if (v > op) { op = v; color = e.kind === "flash" ? "#fff" : "#000"; }
    }
    lay.style.opacity = op; lay.style.background = color; txt.textContent = text;
  }
  let last = 0;
  function loop(now) {
    if (playing) {
      t += (now - last) / 1000;
      const end = mark.b != null && t >= mark.b && t - (now - last) / 1000 < mark.b ? mark.b : D.total;
      if (t >= end) { t = end - 0.01; play(false); }
      paint(false);
    }
    last = now; requestAnimationFrame(loop);
  }
  requestAnimationFrame((n) => { last = n; loop(n); });
  function play(on = !playing) {
    playing = on; $("b-play").innerHTML = ic(on ? "pause" : "play");
    if (!on) { V.pause(); asrc.pause(); for (const a of pool.values()) a.pause(); document.querySelectorAll(".layer video").forEach((v) => v.pause()); }
    paint(true);
  }
  $("b-play").onclick = () => play();
  $("b-prev").onclick = () => {
    const c = shotAt(t);
    if ($("filter").value === "all") return go(Math.max(0, c - (t - D.shots[c].start < 0.5 ? 1 : 0)));
    const i = nextShown(c, -1); if (i < 0) return say("Hết cảnh trong bộ lọc"); go(i);
  };
  function go(i) { select("shot", D.shots[i].id); seek(D.shots[i].start + 0.01); }
  function nextShown(from, dir = 1) {   // the next shot the filter shows (all shots when the filter is off)
    for (let i = from + dir; i >= 0 && i < D.shots.length; i += dir) if (shown(D.shots[i])) return i;
    return -1;
  }
  $("b-next").onclick = () => { const i = nextShown(shotAt(t)); if (i < 0) return say("Hết cảnh trong bộ lọc"); go(i); };
  window.addEventListener("resize", () => paint(false));

  // ------------------------------------------------------------------ the editing buttons and keys
  function doSplit() {
    const s = D.shots[shotAt(t)];
    edit("split", { sid: s.id, at: +(t - s.start).toFixed(3) });
  }
  function doDup() {
    if (sel.type === "shot") edit("dup", { sid: sel.id });
    else edit({ audio: "audio_dup", fx: "fx_dup", ov: "ov_dup" }[sel.type], { id: sel.id });
  }
  function doDel() {
    if (sel.type === "shot") { if (confirm(`Xoá cảnh ${sel.id} khỏi timeline? (Ctrl+Z để lấy lại)`)) edit("delete", { sid: sel.id }); }
    else edit({ audio: "audio_del", fx: "fx_del", ov: "ov_del" }[sel.type], { id: sel.id });
  }
  $("b-split").onclick = doSplit; $("b-dup").onclick = doDup; $("b-del").onclick = doDel;
  $("b-undo").onclick = () => edit("undo"); $("b-redo").onclick = () => edit("redo");
  $("b-in").onclick = () => { mark.a = t; if (mark.b != null && mark.b <= t) mark.b = null; drawIO(); say(`Điểm vào ${mmssf(t)}`); };
  $("b-out").onclick = () => { mark.b = t; if (mark.a != null && mark.a >= t) mark.a = null; drawIO(); say(`Điểm ra ${mmssf(t)}`); };
  $("b-fx").onclick = () => { drawer("fx"); };
  // A: approve what the shot shows (its clip, else its picture) and go to the next shot still waiting; R: mark it
  // faulty and write the note. Setting, not toggling: pressing A twice never takes an approval back.
  async function verdictKey(v) {
    const s = D.shots[shotAt(t)], kind = s.layers.includes("clip") ? "clip" : "picture";
    if (sel.type !== "shot" || sel.id !== s.id) select("shot", s.id);
    try { setDoc(await api(`/shot/${s.id}`, { ok: { [kind]: v } })); } catch (e) { return say(e.message, true); }
    if (v === "bad") { const it = document.querySelector(`.item[data-type=shot][data-id="${CSS.escape(s.id)}"][data-row="${kind === "clip" ? "vid" : "pic"}"]`); const r = (it || $("screen")).getBoundingClientRect(); return openCtx(s.id, kind, r.left + 20, r.top + 20, true); }
    const i = D.shots.findIndex((x, j) => j > shotAt(t) && status(x)[0] !== "ok");
    say(`${s.id}: đã duyệt`);
    if (i >= 0) go(i); else say("Đã duyệt tới cảnh cuối");
  }
  ["zoom", "filter", "snap"].forEach((id) => $(id).addEventListener("change", (e) => e.target.blur()));
  $("zoom").addEventListener("pointerup", (e) => e.target.blur());
  document.addEventListener("keydown", (e) => {
    if (e.target.id === "note" && e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.target.blur(); return; }
    if (e.target.closest("input, textarea, select")) return;
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
    if (e.code === "Space" || (k === "k" && !ctrl)) { e.preventDefault(); play(); }
    else if (k === "l" && !ctrl) play(true);
    else if (e.key === "ArrowLeft") { if (e.shiftKey) seek(t - 1); else $("b-prev").click(); }
    else if (e.key === "ArrowRight") { if (e.shiftKey) seek(t + 1); else $("b-next").click(); }
    else if (k === "s" && !ctrl) doSplit();
    else if (k === "d" && ctrl) { e.preventDefault(); doDup(); }
    else if (e.key === "Delete") doDel();
    else if (k === "a" && !ctrl) verdictKey("ok");
    else if (k === "r" && !ctrl) verdictKey("bad");
    else if (k === "n" && !ctrl) $("b-next").click();
    else if (k === "f" && !ctrl) $("screen").classList.toggle("big"), paint(true);
    else if (e.key === "Escape") $("screen").classList.remove("big"), paint(true);
    else if (k === "z" && ctrl && !e.shiftKey) { e.preventDefault(); edit("undo"); }
    else if ((k === "y" && ctrl) || (k === "z" && ctrl && e.shiftKey)) { e.preventDefault(); edit("redo"); }
    else if (k === "i" && !ctrl) $("b-in").click();
    else if (k === "o" && !ctrl) $("b-out").click();
    else if (k === "x" && !ctrl) { mark = { a: null, b: null }; drawIO(); }
  });

  // ------------------------------------------------------------------ the watermark, dragged where it goes
  function drawWatermark() { $("wm").src = D.finish.watermark.url || ""; }
  function placeWatermark(fit) {
    const w = D.finish.watermark, el = $("wm");
    if (!w.on || !w.url) { el.style.display = "none"; return; }
    el.style.display = "block"; el.style.left = fit.x + fit.w * w.x + "px"; el.style.top = fit.y + fit.h * w.y + "px";
    el.style.height = fit.h * w.h + "px"; el.style.opacity = w.opacity;
  }
  $("wm").addEventListener("pointerdown", (e) => {
    e.preventDefault(); const el = $("wm"); el.setPointerCapture(e.pointerId);
    const fit = fitRect(), w = D.finish.watermark, x0 = e.clientX, y0 = e.clientY, a = w.x, b = w.y;
    el.onpointermove = (m) => { w.x = Math.max(0, Math.min(0.95, a + (m.clientX - x0) / fit.w)); w.y = Math.max(0, Math.min(0.95, b + (m.clientY - y0) / fit.h)); placeWatermark(fit); };
    el.onpointerup = () => { el.onpointermove = null; saveFinish({ finish: { watermark: { x: +w.x.toFixed(4), y: +w.y.toFixed(4) } } }, true); };
  });

  // ------------------------------------------------------------------ the inspector: the selected item
  const tabs = [["shot", "Cảnh: duyệt, lớp, lời, phiên bản", "shot"], ["fix", "Sửa ảnh: xoá vật, đổi màu, sửa bằng lời, chỉnh màu", "wand"], ["prompt", "Prompt: copy cho Flow, tạo clip, vẽ ảnh", "prompt"]];
  function verStrip(s, kind) {
    const k = s[kind] || { versions: [] };
    if (!k.versions.length) return `<div class="meta">chưa có</div>`;
    return `<div class="versions">` + k.versions.map((v, j) => `<div class="ver${j === k.cur ? " cur" : ""}" data-kind="${kind}" data-j="${j}" title="${esc(v.from)} ${esc(v.note || "")}">` +
      (kind === "clip" ? (v.url ? `<video src="${v.url}#t=0.5" preload="metadata" muted></video>` : `<img src="${s.clip_thumb}">`) : `<img src="${v.url}" loading="lazy">`) + `<span>${j + 1}. ${esc({ flow: "Flow", upload: "tải lên", erase: "xoá vật", recolor: "đổi màu", tone: "chỉnh màu", flow_edit: "sửa Flow", h3: "H3", app: "app", pictures: "ảnh", library: "thư viện", made: "tạo mới" }[v.from] || v.from)}</span></div>`).join("") + "</div>";
  }
  function verdict(s, kind) {
    const v = (s.ok || {})[kind] || "";
    const n = kind === "clip" ? "clip" : "ảnh";
    return `<div class="row"><span class="meta" title="${n}">${ic(kind === "clip" ? "film" : "image")}</span><button class="ok ib${v === "ok" ? " on" : ""}" data-v="${kind}:ok" title="Duyệt ${n} (A)">${ic("check")}</button><button class="bad ib${v === "bad" ? " on" : ""}" data-v="${kind}:bad" title="Đánh lỗi ${n} (R)">${ic("x")}</button>` +
      (kind === "clip" && s.clip?.stale ? `<span class="warn" title="Ảnh đã sửa sau khi quay clip này">${ic("stale")} clip cũ</span>` : "") + "</div>";
  }
  // ------------------------------------------------------------------ verdicts by right click (owner, 2026-12-13): a
  // right click on a shot's picture or clip (or on the player) opens a small menu: approve, or mark a fault with words;
  // then the AI rewrites the prompts to fix it, or the Flow prompt is copied to paste by hand.
  const FAULTS = { picture: ["tay/chân thừa", "sai mặt", "sai trang phục", "sai tóc", "vật thừa", "thiếu vật", "người lạ", "sai chỗ đứng", "sai hướng nhìn", "chữ lạ", "sai bối cảnh"],
    clip: ["miệng không khớp lời", "người đổi bên", "cử động lạ", "tay/chân thừa", "người lạ", "vật biến mất", "sai mặt", "giật hình", "sai lời"] };
  function openCtx(sid, kind, x, y, fault = false) {
    const s = D.shots.find((q) => q.id === sid); if (!s) return;
    if (!(kind === "clip" ? s.has_clip : s.has_picture)) kind = kind === "clip" ? "picture" : "clip";
    select("shot", s.id);
    const v = (s.ok || {})[kind] || "", n = kind === "clip" ? "clip" : "ảnh", note = (s.notes || {})[kind] || (v === "bad" ? s.note || "" : "");
    const el = $("ctx");
    el.innerHTML = `<div class="ctx-h">${ic(kind === "clip" ? "film" : "image")} <b>${esc(s.id)}</b> <span class="meta">${n}</span>
        <span class="sp"></span><button class="ib" data-cx="close" title="Đóng (Esc)">${ic("x")}</button></div>
      <div class="row"><button class="ok ib${v === "ok" ? " on" : ""}" data-cx="ok" title="Duyệt ${n} (A)">${ic("check")}</button>
        <button class="bad ib${v === "bad" ? " on" : ""}" data-cx="bad" title="Đánh lỗi ${n} (R)">${ic("x")}</button>
        <button class="ib" data-cx="clear" title="Bỏ đánh giá">${ic("stale")}</button>
        <span class="sp"></span>
        <button class="ib" data-cx="copy" title="Copy prompt ${s.prompt?.flow ? "Flow" : "ảnh"} để tự dán">${ic("copy")}</button>
        ${kind === "picture" ? `<button class="ib" data-cx="fixtab" title="Mở công cụ sửa ảnh">${ic("wand")}</button>` : ""}</div>
      <div class="ctx-f" ${fault || v === "bad" ? "" : "hidden"}>
        <textarea id="cx-note" rows="3" placeholder="Lỗi gì? (ví dụ: bà Sửu thừa một bàn tay trên quầy)">${esc(note)}</textarea>
        <div class="chips2">${FAULTS[kind].map((f) => `<span data-fq="${esc(f)}">${esc(f)}</span>`).join("")}</div>
        <div class="row"><button data-cx="save" title="Lưu lỗi">${ic("save")} Lưu</button>
          <button class="primary" data-cx="ai" title="Lưu lỗi rồi để AI viết lại prompt sửa đúng lỗi này">${ic("sparkles")} AI viết lại</button></div></div>`;
    el.hidden = false;
    const place = () => { const w = el.offsetWidth, h = el.offsetHeight; el.style.left = Math.max(6, Math.min(innerWidth - w - 6, x)) + "px"; el.style.top = Math.max(6, Math.min(innerHeight - h - 6, y)) + "px"; };
    place();
    const area = $("cx-note"), shown = () => !el.querySelector(".ctx-f").hidden;
    if (fault) setTimeout(() => area.focus(), 0);
    el.querySelectorAll("[data-fq]").forEach((c) => (c.onclick = () => { area.value = (area.value.trim() ? area.value.trim() + ", " : "") + c.dataset.fq; area.focus(); }));
    el.querySelectorAll("[data-cx]").forEach((b) => (b.onclick = async () => {
      const a = b.dataset.cx;
      try {
        if (a === "close") return closeCtx();
        if (a === "ok") { setDoc(await api(`/shot/${s.id}`, { ok: { [kind]: "ok" } })); say(`${s.id}: đã duyệt ${n}`); return closeCtx(); }
        if (a === "clear") { setDoc(await api(`/shot/${s.id}`, { ok: { [kind]: "" } })); return closeCtx(); }
        if (a === "bad") { if (!shown()) { el.querySelector(".ctx-f").hidden = false; place(); area.focus(); } return; }
        if (a === "copy") { await navigator.clipboard.writeText(s.prompt?.flow || s.prompt?.picture || ""); return say("Đã copy prompt, dán vào Flow"); }
        if (a === "fixtab") { tab = "fix"; drawInspector(); return closeCtx(); }
        const txt = area.value.trim(); if (!txt) { area.focus(); return say("Viết lỗi gì trước", true); }
        if (a === "save") { setDoc(await api(`/shot/${s.id}`, { ok: { [kind]: "bad" }, notes: { [kind]: txt } })); say(`${s.id}: đã ghi lỗi`); return closeCtx(); }
        if (a === "ai") { await api(`/shot/${s.id}/rewrite`, { kind, note: txt }); say("AI đang viết lại prompt, xong sẽ hiện ở bảng bên phải"); closeCtx(); tab = "shot"; D = await api(""); drawAll(); watchTasks(); }
      } catch (e) { say(e.message, true); }
    }));
    area.onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) el.querySelector('[data-cx="ai"]').click(); if (e.key === "Escape") closeCtx(); };
  }
  function closeCtx() { $("ctx").hidden = true; }
  document.addEventListener("pointerdown", (e) => { if (!$("ctx").hidden && !e.target.closest("#ctx")) closeCtx(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeCtx(); });
  $("rows").addEventListener("contextmenu", (e) => {
    const it = e.target.closest(".item[data-type=shot]"), gh = e.target.closest("[data-ghost]");
    if (!it && !gh) return;
    e.preventDefault();
    const row = (it || gh).dataset.row || (gh.closest(".lane")?.dataset.row);
    openCtx((it || gh).dataset.id || gh.dataset.ghost, row === "vid" ? "clip" : "picture", e.clientX, e.clientY);
  });
  $("screen").addEventListener("contextmenu", (e) => {
    e.preventDefault();
    const s = D.shots[shotAt(t)];
    openCtx(s.id, s.layers.includes("clip") ? "clip" : "picture", e.clientX, e.clientY);
  });
  // the panel shows the verdicts and the owner's words; they are given by right click
  function judgedHtml(s) {
    const one = (kind) => {
      if (!(kind === "clip" ? s.has_clip : s.has_picture)) return "";
      const v = (s.ok || {})[kind] || "", note = (s.notes || {})[kind] || (v === "bad" ? s.note || "" : "");
      return `<div class="judged ${v || "todo"}" data-ctx="${kind}" title="Chuột phải (hoặc bấm) để duyệt / đánh lỗi">${ic(kind === "clip" ? "film" : "image")}
        ${v === "ok" ? ic("check") : v === "bad" ? ic("x") : `<span class="meta">chưa duyệt</span>`}${note ? `<span class="jn">${esc(note)}</span>` : ""}</div>`;
    };
    return `<div class="judgedrow">${one("picture")}${one("clip")}</div>` + (s.clip?.stale ? `<p class="warn">${ic("stale")} clip cũ: ảnh đã sửa sau khi quay</p>` : "");
  }
  function fixHtml(s) {
    const f = s.fix; if (!f) return "";
    const running = (D.tasks || []).some((x) => x.kind === "rewrite" && x.shot === s.id && x.state === "running");
    const blk = (k, n) => f[k] && f[k] !== f.old?.[k] ? `<div class="prompt"><button class="copy ib" data-copy="${esc(f[k])}" title="Copy">${ic("copy")}</button><b>${n}</b>\n${esc(f[k])}</div>` : "";
    return `<div class="fixbox"><div class="row">${ic("sparkles")}<b>AI sửa ${f.kind === "clip" ? "clip" : "ảnh"}</b>${f.applied ? `<span class="meta">${ic("check")} đã dùng</span>` : ""}</div>
      <p class="meta">“${esc(f.note)}”</p><p>${esc(f.why)}</p>
      ${blk("flow", "Prompt Flow")}${blk("picture", "Ảnh")}${blk("motion", "Chuyển động")}
      ${f.edit ? `<div class="prompt"><button class="copy ib" data-copy="${esc(f.edit)}" title="Copy">${ic("copy")}</button><b>Sửa ảnh</b>\n${esc(f.edit)}</div>` : ""}
      <div class="row">${f.applied ? "" : `<button class="primary" id="fx-apply" title="Dùng prompt mới cho cảnh này (bản cũ vẫn giữ)">${ic("check")} Dùng</button>`}
        ${f.edit && s.has_picture ? `<button id="fx-edit" title="Sửa ảnh hiện tại trên Flow theo câu này (0 credit, ~1 phút)">${ic("wand")} Flow sửa ảnh</button>` : ""}
        ${f.flow ? `<button id="fx-clip" title="Quay lại clip trên Flow bằng prompt mới (tốn credit, hỏi trước)">${ic("clapper")}</button>` : ""}
        <button id="fx-pic" class="ib" title="Vẽ ảnh mới bằng máy vẽ của app với prompt ảnh mới">${ic("brush")}</button>
        <button id="fx-redo" class="ib" title="AI viết lại lần nữa" ${running ? "disabled" : ""}>${ic("stale")}</button></div></div>`;
  }
  function wireFixBlock(s) {
    const bx = $("inspector");
    bx.querySelectorAll("[data-ctx]").forEach((d) => {
      const go = (e) => { e.preventDefault(); const r = d.getBoundingClientRect(); openCtx(s.id, d.dataset.ctx, r.left, r.bottom + 4); };
      d.oncontextmenu = go; d.onclick = go;
    });
    const f = s.fix; if (!f) return;
    if ($("fx-apply")) $("fx-apply").onclick = async () => { try { setDoc(await api(`/shot/${s.id}/rewrite/apply`, {})); say("Đã dùng prompt mới; prompt cũ vẫn giữ"); } catch (e) { say(e.message, true); } };
    if ($("fx-edit")) $("fx-edit").onclick = async () => {
      const fd = new FormData(); fd.append("words", f.edit);
      try { await api(`/shot/${s.id}/flow_edit`, undefined, fd); say("Đã gửi Flow sửa ảnh, khoảng 1 phút..."); watchTasks(); } catch (e) { say(e.message, true); }
    };
    if ($("fx-clip")) $("fx-clip").onclick = () => { if (!f.applied) return say("Bấm Dùng trước để clip quay bằng prompt mới", true); tab = "prompt"; drawInspector(); say("Đặt trần credit rồi bấm tạo clip"); };
    if ($("fx-pic")) $("fx-pic").onclick = () => make("image", f.picture, { sid: s.id });
    if ($("fx-redo")) $("fx-redo").onclick = async () => { try { await api(`/shot/${s.id}/rewrite`, { kind: f.kind, note: f.note }); say("AI đang viết lại..."); D = await api(""); drawAll(); watchTasks(); } catch (e) { say(e.message, true); } };
  }

  function drawInspector() {
    if (sel.type === "audio") return drawItem(D.audio.find((x) => x.id === sel.id), "audio");
    if (sel.type === "fx") return drawItem(D.fx.find((x) => x.id === sel.id), "fx");
    if (sel.type === "ov") return drawItem(D.overlays.find((x) => x.id === sel.id), "ov");
    const s = D.shots[shotIx()]; if (!s) return;
    const lines = (s.lines || []).map((l) => `<div class="line"><div class="who">${esc(l.narr ? "Lời dẫn" : l.who)} · ${(+l.at).toFixed(1)} s</div>${esc(l.text)}${l.url ? ` <a href="#" data-say="${esc(l.url)}">▶</a>` : ""}</div>`).join("") || `<div class="meta">không có lời</div>`;
    let body = "";
    if (tab === "shot") {
      const LAY = [[["clip"], "Chỉ video", s.has_clip, ic("film")], [["picture"], "Chỉ ảnh", s.has_picture, ic("image")],
        [["picture", "clip"], "Video trên ảnh", s.has_clip && s.has_picture, `${ic("film")}<small>/</small>${ic("image")}`], [["clip", "picture"], "Ảnh trên video", s.has_clip && s.has_picture, `${ic("image")}<small>/</small>${ic("film")}`]];
      const lay = `<div class="row" title="Cảnh hiện gì">${ic("layers", "dim")}${LAY.map(([L, n, ok, i]) => `<button data-lay="${L.join(",")}" ${ok ? "" : "disabled"} title="${n}" class="ib${s.layers.join(",") === L.join(",") ? " primary" : ""}">${i}</button>`).join("")}</div>` +
        (s.layers.length > 1 ? `<p class="meta">Lớp trên (${s.top_kind === "clip" ? "video" : "ảnh"}): kéo trên khung phát để đặt chỗ, kéo góc vàng để phóng to / thu nhỏ.</p>
          <div class="row"><span title="Cỡ lớp trên">${ic("zoom", "dim")}</span><input type="range" id="top-scale" min="0.05" max="1" step="0.01" value="${s.top.scale}"><span title="Độ rõ lớp trên">${ic("eye", "dim")}</span><input type="range" id="top-op" min="0" max="1" step="0.02" value="${s.top.opacity}"></div>
          <div class="row"><button class="ib" data-topq="full" title="Phủ kín khung">${ic("full")}</button><button class="ib" data-topq="tr" title="Góc phải trên">${ic("cornertr")}</button><button class="ib" data-topq="br" title="Góc phải dưới">${ic("cornerbr")}</button><button class="ib" data-topq="c" title="Giữa">${ic("center")}</button></div>` : "") +
        (s.layers.includes("picture") ? `<div class="row" title="Ảnh chuyển động">${ic("image", "dim")}<select id="motion">${Object.entries(MOTN).map(([k, n]) => `<option value="${k}" ${s.motion === k ? "selected" : ""}>${n}</option>`).join("")}</select></div>` : "") +
        (s.long ? `<p class="warn" title="Cân nhắc cắt đôi (S) hoặc rút ngắn">${ic("long")} ${s.dur.toFixed(1)} s > ${D.finish.pace_max} s</p>` : "");
      body = `${judgedHtml(s)}${fixHtml(s)}${lay}
        <div class="kv"><span>Dài</span><span><input type="number" id="s-dur" step="0.1" min="0.2" value="${s.dur.toFixed(2)}" style="width:80px"> s ${s.src_len ? `<span class="meta">(clip dài ${s.src_len.toFixed(1)} s, cắt từ ${(+s.cut_in || 0).toFixed(1)} s)</span>` : ""}</span>
          <span>Tiếng của clip</span><span><label><input type="checkbox" id="own" ${s.sound?.own !== false ? "checked" : ""}> dùng</label></span></div>
        <h3>Lời trong cảnh</h3>${lines}
        <h3>Ảnh (${s.picture?.versions?.length || 0} bản)</h3>${verStrip(s, "picture")}
        <h3>Clip (${s.clip?.versions?.length || 0} bản)</h3>${verStrip(s, "clip")}
        ${s.sketch_url ? `<h3>Phác hoạ</h3><img src="${s.sketch_url}" style="width:100%;border-radius:6px" loading="lazy">` : ""}
        <div class="drop" id="drop" title="Kéo thả ảnh hoặc clip vào đây, hoặc bấm để chọn file">${ic("upload")} ${ic("image")} ${ic("film")} <a href="#" id="fromlib" title="Mở thư viện">${ic("library")}</a></div>`;
    } else if (tab === "prompt") {
      const blk = (name, txt) => txt ? `<h3>${name}</h3><div class="prompt"><button class="copy ib" data-copy="${esc(txt)}" title="Copy">${ic("copy")}</button>${esc(txt)}</div>` : "";
      body = blk("Prompt Flow (cả clip)", s.prompt.flow) + blk("Ảnh", s.prompt.picture) + blk("Chuyển động", s.prompt.motion) +
        (s.clip?.versions?.[s.clip.cur]?.from === "flow" ? `<button id="b-verifyclip">Kiểm tra hình và lời bằng AI</button>` : "") +
        (s.prompt.flow ? `<h3>Tạo clip trên Flow</h3><div class="row"><span class="meta">Tốn credit. Trần:</span><input type="number" id="cap" value="${Math.ceil(s.dur * 3 * 1.2)}" style="width:70px"><button id="b-flowclip" title="Tạo clip trên Flow (tốn credit)">${ic("clapper")} Flow</button></div>` : "") +
        `<h3>Vẽ ảnh mới từ prompt</h3><textarea id="genp" rows="3">${esc(s.prompt.picture || "")}</textarea><button id="b-genpic" title="Vẽ ảnh mới cho cảnh này">${ic("brush")}</button> <span class="meta">bằng máy vẽ của app (máy này, máy mượn hoặc API theo Thiết lập)</span>
        <p class="meta">Tự vẽ trên Flow: copy prompt, dán vào Flow, tải ảnh/clip về rồi kéo thả vào cảnh này.</p>`;
    } else if (tab === "fix") body = fixPanel(s);
    $("inspector").innerHTML = `<h2>${esc(s.id)} <span class="meta">· cảnh ${s.scenes.join(", ")} · ${mmss(s.start)}–${mmss(s.start + s.dur)}</span></h2><div class="meta">${esc(s.place || "")} ${s.chapter ? "· " + esc(s.chapter) : ""}</div>` +
      `<div class="tabs">${tabs.map(([k, n, i]) => `<button data-tab="${k}" class="${tab === k ? "on" : ""}" title="${n}">${ic(i)}</button>`).join("")}</div>` + body + tasksHtml(s.id);
    wireShot(s);
  }
  function wireShot(s) {
    const bx = $("inspector");
    bx.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => { tab = b.dataset.tab; drawInspector(); }));
    wireFixBlock(s);
    bx.querySelectorAll("[data-v]").forEach((b) => (b.onclick = async () => {
      const [kind, v] = b.dataset.v.split(":"); const cur = (s.ok || {})[kind];
      setDoc(await api(`/shot/${s.id}`, { ok: { [kind]: cur === v ? "" : v }, note: $("note")?.value }));
    }));
    if ($("s-dur")) $("s-dur").onchange = () => edit("trim", { sid: s.id, cut_in: s.cut_in || 0, dur: +$("s-dur").value });
    bx.querySelectorAll(".ver").forEach((v) => (v.onclick = async () => setDoc(await api(`/shot/${s.id}`, { cur: { [v.dataset.kind]: +v.dataset.j } }))));
    bx.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => navigator.clipboard.writeText(b.dataset.copy).then(() => say("Đã copy"))));
    bx.querySelectorAll("[data-say]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); new Audio(a.dataset.say).play(); }));
    bx.querySelectorAll("[data-lay]").forEach((b) => (b.onclick = () => edit("layers", { sid: s.id, layers: b.dataset.lay.split(",") })));
    const Q = { full: { x: 0, y: 0, scale: 1 }, tr: { x: 0.57, y: 0.04, scale: 0.4 }, br: { x: 0.57, y: 0.53, scale: 0.4 }, c: { x: 0.25, y: 0.2, scale: 0.5 } };
    bx.querySelectorAll("[data-topq]").forEach((b) => (b.onclick = () => edit("layers", { sid: s.id, top: Q[b.dataset.topq] })));
    for (const [id, k] of [["top-scale", "scale"], ["top-op", "opacity"]]) if ($(id)) {
      $(id).oninput = () => { s.top[k] = +$(id).value; paintTop(false); };
      $(id).onchange = () => edit("layers", { sid: s.id, top: { [k]: +$(id).value } });
    }
    if ($("motion")) $("motion").onchange = () => edit("motion", { sid: s.id, motion: $("motion").value });
    if ($("own")) $("own").onchange = async () => setDoc(await api(`/shot/${s.id}`, { sound: { own: $("own").checked } }));
    const drop = $("drop");
    if (drop) {
      drop.onclick = (e) => { if (e.target.id === "fromlib") { e.preventDefault(); drawer("lib", { kind: "image", to: "shot" }); return; } pick("image/*,video/*", (f) => upload(s.id, f)); };
      drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
      drop.ondragleave = () => drop.classList.remove("over");
      drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); e.dataTransfer.files[0] && upload(s.id, e.dataTransfer.files[0]); };
    }
    if ($("b-verifyclip")) $("b-verifyclip").onclick = async () => {
      if (!confirm(`Kiểm tra clip gốc ${s.id} bằng AI thị giác và nhận dạng giọng nói? Có thể tốn lượt gọi AI. Clip không được tạo lại.`)) return;
      try { await api(`/shot/${s.id}/check_clip`, {}); say("Đang kiểm tra clip..."); watchTasks(); } catch (e) { say(e.message, true); }
    };
    if ($("b-flowclip")) $("b-flowclip").onclick = async () => {
      const cap = +$("cap").value;
      if (!confirm(`Tạo clip ${s.id} trên Flow, tối đa ${cap} credit?`)) return;
      try { await api(`/shot/${s.id}/flow_clip`, { confirm: true, max_credits: cap }); say("Đã gửi lên Flow"); watchTasks(); } catch (e) { say(e.message, true); }
    };
    if ($("b-genpic")) $("b-genpic").onclick = () => make("image", $("genp").value, { sid: s.id });
    if (tab === "fix") wireFix(s);
  }
  function drawItem(e, type) {
    if (!e) { sel = { type: "shot", id: curShot().id }; return drawInspector(); }
    const num = (k, n, st = 0.1, extra = "") => `<span>${n}</span><span><input type="number" data-k="${k}" step="${st}" value="${(+e[k] || 0).toFixed(st < 0.1 ? 2 : 1)}" style="width:90px"> ${extra}</span>`;
    const rng = (k, n, a, b, st, fmt) => `<span>${n}</span><span class="row" style="margin:0"><input type="range" data-k="${k}" min="${a}" max="${b}" step="${st}" value="${e[k] ?? 0}" style="flex:1"><em class="meta">${fmt(e[k] ?? 0)}</em></span>`;
    const pct = (x) => Math.round(x * 100) + "%";
    let h = "";
    if (type === "audio") {
      h = `<h2>${ic(e.track === "music" ? "music" : "wave")} <span class="meta">${esc(e.name || e.id)}</span></h2>
        <div class="row"><button id="it-play" class="ib" title="Nghe">${ic("headphones")}</button><select id="it-track"><option value="sfx" ${e.track === "sfx" ? "selected" : ""}>Dòng Tiếng động</option><option value="music" ${e.track === "music" ? "selected" : ""}>Dòng Nhạc</option></select></div>
        <div class="kv">${num("at", "Bắt đầu lúc", 0.1, "s")}${num("cut_in", "Cắt đầu file", 0.1, "s")}${num("dur", "Dài", 0.1, `s <span class="meta">(0 = hết file: ${e.len.toFixed(1)} s)</span>`)}
        ${rng("gain", "Âm lượng", 0, 2, 0.01, pct)}${rng("duck", "Khi có lời còn", 0, 1, 0.05, pct)}${num("fade_in", "Hiện dần", 0.1, "s")}${num("fade_out", "Tắt dần", 0.1, "s")}</div>`;
    } else if (type === "fx") {
      h = `<h2>${ic("sparkles")} ${FXN[e.kind] || ""}</h2><div class="kv"><span>Loại</span><span><select data-k="kind">${Object.entries(FXN).map(([k, n]) => `<option value="${k}" ${e.kind === k ? "selected" : ""}>${n}</option>`).join("")}</select></span>
        ${num("at", "Bắt đầu lúc", 0.1, "s")}${num("dur", "Dài", 0.1, "s")}
        ${e.kind === "text" ? `<span>Chữ</span><span><input type="text" data-k="text" value="${esc(e.text)}" style="width:100%"></span>${rng("y", "Vị trí dọc", 0, 0.9, 0.01, pct)}${rng("size", "Cỡ chữ", 0.03, 0.2, 0.005, pct)}` : ""}</div>`;
    } else {
      h = `<h2>${ic("layers")} ${ic(e.kind === "video" ? "film" : "image")} <span class="meta">${esc(e.name || e.id)}</span></h2>
        <p class="meta">Kéo trên khung phát để đặt chỗ, kéo góc vàng để phóng to / thu nhỏ.</p>
        <div class="kv"><span>Dòng</span><span><select data-k="lane"><option value="1" ${e.lane == 1 ? "selected" : ""}>Chồng 1</option><option value="2" ${e.lane == 2 ? "selected" : ""}>Chồng 2 (trên cùng)</option></select></span>
        ${num("at", "Bắt đầu lúc", 0.1, "s")}${num("dur", "Dài", 0.1, "s")}${e.kind === "video" ? num("cut_in", "Cắt đầu clip", 0.1, "s") : ""}
        ${rng("scale", "Cỡ", 0.05, 1.5, 0.01, pct)}${rng("x", "Ngang", -0.5, 1, 0.005, pct)}${rng("y", "Dọc", -0.5, 1, 0.005, pct)}${rng("opacity", "Độ rõ", 0, 1, 0.02, pct)}
        ${e.kind === "video" ? rng("gain", "Tiếng của clip", 0, 1.5, 0.01, pct) : ""}</div>
        <div class="row"><button id="it-full" class="ib" title="Phủ kín khung">${ic("full")}</button><button id="it-corner" class="ib" title="Góc phải trên">${ic("cornertr")}</button></div>`;
    }
    const locked = D.tracks[type === "audio" ? e.track : type === "fx" ? "fx" : `ov${e.lane || 1}`].lock;
    h += `<div class="row" style="margin-top:12px"><button id="it-dup" class="ib" title="Nhân bản (Ctrl+D)">${ic("copy")}</button><button id="it-del" class="bad ib" title="Xoá (Delete)">${ic("trash")}</button>${locked ? `<span class="warn">dòng đang khoá</span>` : ""}</div>`;
    $("inspector").innerHTML = h + tasksHtml("");
    const op = { audio: "audio_set", fx: "fx_set", ov: "ov_set" }[type];
    $("inspector").querySelectorAll("[data-k]").forEach((inp) => {
      if (inp.type === "range") inp.oninput = () => { inp.nextElementSibling.textContent = Math.round(+inp.value * 100) + "%"; e[inp.dataset.k] = +inp.value; paint(true); };
      inp.onchange = () => edit(op, { id: e.id, [inp.dataset.k]: inp.type === "text" || inp.tagName === "SELECT" && inp.dataset.k === "kind" ? inp.value : +inp.value });
    });
    if ($("it-track")) $("it-track").onchange = () => edit(op, { id: e.id, track: $("it-track").value });
    if ($("it-play")) $("it-play").onclick = () => { const a = new Audio(e.url); a.currentTime = e.cut_in || 0; a.volume = Math.min(1, e.gain * (e.track === "music" ? 2.5 : 1)); a.play(); setTimeout(() => a.pause(), Math.min(10, e.len) * 1000); };
    if ($("it-full")) $("it-full").onclick = () => edit(op, { id: e.id, x: 0, y: 0, scale: 1 });
    if ($("it-corner")) $("it-corner").onclick = () => edit(op, { id: e.id, x: 0.62, y: 0.05, scale: 0.34 });
    $("it-dup").onclick = doDup; $("it-del").onclick = doDel;
  }
  function pick(accept, fn) { const p = $("pick"); p.accept = accept; p.value = ""; p.onchange = () => p.files[0] && fn(p.files[0]); p.click(); }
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
    if (!p) return `<p class="meta">Cảnh này chưa có ảnh. Thêm ảnh ở thẻ Cảnh (kéo thả, thư viện) hoặc vẽ ở thẻ Prompt rồi sửa ở đây.</p>`;
    const TT = [["erase", "Xoá vật", "eraser"], ["recolor", "Đổi màu vùng (áo, tóc...)", "droplet"], ["flow", "Sửa bằng lời qua Flow (thêm vật, đổi trang phục...)", "wand"], ["tone", "Chỉnh màu cả ảnh", "sun"]];
    return `<div class="row">${TT.map(([k, n, i]) => `<button data-tool="${k}" title="${n}" class="ib${fixTool === k ? " primary" : ""}">${ic(i)}</button>`).join("")}<span class="meta">${TT.find((x) => x[0] === fixTool)[1]}</span></div>
      <div class="editor" id="ed"><img id="edimg" src="${p.url}"><canvas id="edcv"></canvas></div>
      ${fixTool === "tone" ? "" : `<div class="row"><span title="Cỡ cọ">${ic("brush", "dim")}</span><input type="range" id="brush" min="6" max="120" value="${brush}"><button id="b-clear" class="ib" title="Xoá nét đã tô">${ic("eraser")}</button></div>`}
      ${fixTool === "erase" ? `<p class="meta">Tô lên vật cần xoá (tay thừa, người lạ, chữ...). Chạy trên máy này, vài giây.</p><button class="primary" id="b-apply">${ic("check")} Xoá</button>` : ""}
      ${fixTool === "recolor" ? `<p class="meta">Tô vùng (áo, tóc...), chọn màu mới. Nếp gấp, bóng đổ giữ nguyên.</p>
        <div class="row"><label class="row">Màu mới <input type="color" id="to" value="#8a3b2e"></label><label class="row"><input type="checkbox" id="useTo" checked> dùng màu này</label></div>
        <div class="row"><span class="meta" style="width:70px">Xoay màu</span><input type="range" id="hue" min="-180" max="180" value="0"></div>
        <div class="row"><span class="meta" style="width:70px">Độ đậm</span><input type="range" id="rsat" min="0" max="2" step="0.05" value="1"></div>
        <div class="row"><span class="meta" style="width:70px">Sáng</span><input type="range" id="rlight" min="0.3" max="1.7" step="0.05" value="1"></div>
        <button class="primary" id="b-apply">${ic("check")} Đổi màu</button>` : ""}
      ${fixTool === "flow" ? `<p class="meta">Viết cần sửa gì (thêm vật, đổi trang phục, đổi tóc, hướng nhìn...). Có tô vùng thì chỉ giữ thay đổi trong vùng đó, phần còn lại giữ nguyên ảnh gốc. Flow Edit: 0 credit, khoảng 1 phút.</p>
        <textarea id="words" rows="3" placeholder="Ví dụ: change her shirt to a faded indigo cotton shirt"></textarea><button class="primary" id="b-apply">${ic("wand")} Gửi Flow</button>` : ""}
      ${fixTool === "tone" ? `<p class="meta">Chỉnh màu riêng ảnh này (màu cả phim ở Hoàn thiện).</p>
        ${[["bright", "Sáng", -0.5, 0.5, 0.02, 0], ["contrast", "Tương phản", 0.5, 1.5, 0.02, 1], ["sat", "Đậm màu", 0, 2, 0.05, 1], ["warm", "Ấm / lạnh", -1, 1, 0.05, 0]].map(([k, n, a, b, st, v]) =>
          `<div class="row"><span class="meta" style="width:80px">${n}</span><input type="range" id="t-${k}" min="${a}" max="${b}" step="${st}" value="${v}"></div>`).join("")}
        <button class="primary" id="b-apply">${ic("check")} Lưu</button>` : ""}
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

  // ------------------------------------------------------------------ background jobs
  let watching = null;
  const TASKN = { check_clip: "Kiểm tra hình và lời", export: "Xuất video", preview: "Xuất thử", flow_edit: "Flow sửa ảnh", flow_clip: "Flow tạo clip", publish_youtube: "Đăng YouTube", publish_facebook: "Đăng Facebook",
    short: "Xuất Short", voices: "Chuẩn bị tiếng", yt_thumbnail: "Đặt thumbnail", make_image: "Vẽ ảnh", make_sfx: "Tạo tiếng động", make_music: "Tạo nhạc", add_web: "Tải tiếng động" };
  function tasksHtml(sid) {
    const ts = (D.tasks || []).filter((x) => !sid || x.shot === sid || !x.shot);
    return ts.length ? `<h3>Việc đang chạy</h3>` + ts.map(taskHtml).join("") : "";
  }
  function taskHtml(x) {
    const res = x.result || {};
    return `<div class="task"><b>${TASKN[x.kind] || x.kind}</b>${x.shot ? " · " + esc(x.shot) : ""} · ${x.state === "running" ? "đang chạy" : x.state === "done" ? "xong" : "<span style='color:var(--bad)'>lỗi</span>"}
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
      if (done.length) { setDoc(fresh); for (const x of done) say(x.state === "done" ? `${TASKN[x.kind] || x.kind}: xong` : `${TASKN[x.kind] || x.kind}: ${x.error}`, x.state !== "done"); if (!$("drawer").hidden && ["publish", "short"].includes(drawerKind)) drawer(drawerKind); }
      else { D.tasks = fresh.tasks; if (D.tasks.length) { const scroll = $("inspector").scrollTop; drawInspector(); $("inspector").scrollTop = scroll; } }
      if (!fresh.tasks.some((x) => x.state === "running")) { clearInterval(watching); watching = null; }
    }, 2500);
  }

  // ------------------------------------------------------------------ drawers: library, effects, finishing, publishing
  let drawerKind = "", lib = { kind: "image", to: "overlay", q: "", gen: false };
  async function saveFinish(body, quiet) { try { setDoc(await api("/finish", body)); if (!quiet) say("Đã lưu"); } catch (e) { say(e.message, true); } }
  function rng(path, name, a, b, st, v, fmt = (x) => x) { return `<label><span>${name}</span><input type="range" data-f="${path}" min="${a}" max="${b}" step="${st}" value="${v}"><em class="meta">${fmt(v)}</em></label>`; }
  async function make(what, prompt, o = {}) {
    if (!prompt.trim()) return say("Viết mô tả trước", true);
    try { await api("/generate", { what, prompt, at: t, ...o }); say("Đã gửi yêu cầu tạo, xem tiến độ ở bảng bên phải"); watchTasks(); } catch (e) { say(e.message, true); }
  }
  async function drawer(kind, opt = {}) {
    drawerKind = kind;
    const el = $("drawer"); el.hidden = false; el.classList.toggle("wide", kind === "lib");
    const f = D.finish, p = D.publish, ex = D.exports;
    let h = `<button style="float:right" class="ib" id="dclose" title="Đóng">${ic("x")}</button>`;
    if (kind === "lib") {
      Object.assign(lib, opt);
      const to = lib.to === "shot" ? `ảnh / clip của cảnh ${esc(curShot().id)}` : lib.kind === "audio" ? `dòng ${lib.track === "music" ? "Nhạc" : "Tiếng động"} tại ${mmssf(t)}` : `dòng Chồng tại ${mmssf(t)}`;
      h += `<h2>Thư viện</h2><div class="tabs">${[["image", ic("image"), "Ảnh"], ["video", ic("film"), "Video"], ["audio", ic("wave") + ic("music"), "Tiếng động và nhạc"]].map(([k, n, tip]) => `<button title="${tip}" data-lk="${k}" class="${lib.kind === k ? "on" : ""}">${n}</button>`).join("")}</div>
        <div class="row"><span class="meta">Thêm vào:</span><select id="lib-to">
          ${lib.kind === "audio" ? `<option value="sfx" ${lib.track !== "music" ? "selected" : ""}>Dòng Tiếng động</option><option value="music" ${lib.track === "music" ? "selected" : ""}>Dòng Nhạc</option>`
            : `<option value="overlay" ${lib.to === "overlay" ? "selected" : ""}>Dòng Chồng (lớp trên hình)</option><option value="shot" ${lib.to === "shot" ? "selected" : ""}>${lib.kind === "video" ? "Clip" : "Ảnh"} của cảnh ${esc(curShot().id)}</option>`}
          </select><span class="meta">${to}</span></div>
        <div class="row"><input type="text" id="lib-q" placeholder="Tìm theo tên..." value="${esc(lib.q)}" style="flex:1"><button id="lib-file" class="ib" title="Từ máy tính">${ic("folder")}</button>${lib.kind === "audio" ? `<button id="lib-web" class="ib" title="Tìm tiếng động miễn phí trên mạng">${ic("globe")}</button>` : ""}</div>
        <details id="lib-gen" ${lib.gen ? "open" : ""}><summary><b>${ic("sparkles")} Tạo bằng prompt</b> <span class="meta">(máy này, máy mượn hoặc API theo Thiết lập)</span></summary>
          <div class="row"><select id="gen-what">${lib.kind === "audio" ? `<option value="sfx">Tiếng động</option><option value="music">Nhạc</option>` : lib.kind === "image" ? `<option value="image">Ảnh</option>` : ""}</select>
          ${lib.kind === "audio" ? `<input type="number" id="gen-sec" value="3" min="1" max="240" style="width:64px"> s` : ""}</div>
          ${lib.kind === "video" ? `<p class="meta">Clip tạo trên Flow (tốn credit) ở thẻ Prompt của từng cảnh.</p>` : `<textarea id="gen-p" rows="2" placeholder="${lib.kind === "audio" ? "Ví dụ: tiếng gà gáy xa buổi sáng ở làng quê" : "Ví dụ: a close view of an old rotary telephone on a wooden counter"}"></textarea><button class="primary" id="gen-go">${ic("sparkles")} Tạo</button>`}</details>
        <div id="lib-list" class="meta">Đang tải...</div>`;
    } else if (kind === "short") {
      const a = mark.a ?? t, b = mark.b ?? Math.min(D.total, a + 45);
      h += `<h2>${ic("phone")} Short 9:16</h2><p class="meta">Đoạn ${mmssf(a)} – ${mmssf(b)} (${(b - a).toFixed(1)} s). Đặt điểm I và O trên timeline để chọn đoạn; không đặt thì lấy 45 giây từ đầu phát. Short nên dưới 60 giây.</p>
        <label><span>Khung</span><select id="sh-mode"><option value="crop">Cắt dọc (người to, mất hai bên)</option><option value="fit">Giữ cả khung, nền mờ</option></select></label>
        <label><span>Lấy phần</span><input type="range" id="sh-x" min="0" max="1" step="0.01" value="0.5"><em class="meta">trái ↔ phải</em></label>
        <label><span>Câu mở (3 giây đầu)</span><input type="text" id="sh-hook" maxlength="80" placeholder="Nghe nhầm hai chữ, cả làng đồn ầm..." style="flex:1"></label>
        <p class="meta">Phụ đề to, câu ngắn, ở 1/3 dưới; logo ở giữa trên.</p>
        <button class="primary" id="sh-go">${ic("phone")} Xuất</button>${D.exports.short ? ` <a class="dl" href="${D.exports.short}&t=${Date.now()}" target="_blank">Xem Short đã xuất</a>` : ""}`;
    } else if (kind === "fx") {
      h += `<h2>Thêm hiệu ứng tại ${mmssf(t)}</h2><div class="row">${Object.entries(FXN).map(([k, n]) => `<button data-fxk="${k}" title="${n}">${ic(FXI[k])} ${n}</button>`).join("")}</div>
        <label><span>Dài</span><input type="number" id="fx-dur" value="1" step="0.1" min="0.1" style="width:80px"> s</label>
        <label><span>Chữ (cho "Chữ")</span><input type="text" id="fx-text" placeholder="Tiêu đề chương..." style="flex:1"></label>
        <p class="meta">Hiện dần / tối dần: từ đen hoặc vào đen. Qua đen: tối rồi sáng lại (đặt ở chỗ chuyển cảnh). Chớp trắng: loé sáng. Chữ: tiêu đề giữa khung.</p>`;
    } else if (kind === "finish") {
      h += `<h2>Hoàn thiện</h2><p class="meta">Xem ngay trên khung phát; xuất video dùng đúng các thông số này. Kéo logo trên khung phát để đặt chỗ. Âm lượng nhạc, tiếng động: chọn khối trên dòng của nó.</p>
        <h3>Logo kênh</h3><label><span>Hiện logo</span><input type="checkbox" data-c="finish.watermark.on" ${f.watermark.on ? "checked" : ""}></label>
        ${rng("finish.watermark.h", "Cỡ", 0.04, 0.3, 0.01, f.watermark.h)}${rng("finish.watermark.opacity", "Độ rõ", 0.2, 1, 0.02, f.watermark.opacity)}
        <label><span>Logo khác (png)</span><input type="file" id="wmfile" accept=".png,.webp"></label>
        <h3>Phụ đề</h3><label><span>Hiện phụ đề</span><input type="checkbox" data-c="finish.subs.on" ${f.subs.on ? "checked" : ""}></label>
        <label><span>In cứng vào video</span><input type="checkbox" data-c="finish.subs.burn" ${f.subs.burn ? "checked" : ""}><em class="meta">tắt: chỉ file .srt (YouTube bật/tắt được)</em></label>
        ${rng("finish.subs.size", "Cỡ chữ", 0.03, 0.09, 0.002, f.subs.size)}${rng("finish.subs.y", "Vị trí (dưới)", 0.6, 0.98, 0.005, f.subs.y)}
        ${rng("finish.subs.chars", "Dài tối đa (ký tự)", 24, 80, 1, f.subs.chars)}
        <label><span>Màu lời thoại</span><input type="color" id="talkc" value="${f.subs.talk}"><em class="meta">lời dẫn màu trắng</em></label>
        <h3>Nhịp</h3>${rng("finish.pace_max", "Cảnh dài quá (giây)", 3, 15, 0.5, f.pace_max)}
        <h3>Màu cả phim</h3>${rng("finish.color.bright", "Sáng", -0.3, 0.3, 0.01, f.color.bright)}${rng("finish.color.contrast", "Tương phản", 0.7, 1.4, 0.01, f.color.contrast)}
        ${rng("finish.color.sat", "Đậm màu", 0.5, 1.6, 0.02, f.color.sat)}${rng("finish.color.warm", "Ấm / lạnh", -1, 1, 0.05, f.color.warm)}
        <h3>Độ to</h3>${rng("finish.narr_lufs", "Lời (LUFS)", -24, -12, 0.5, f.narr_lufs)}${rng("finish.loud", "Cả phim (LUFS)", -20, -10, 0.5, f.loud)}
        <h3>Đăng bài</h3><label><span>Tiêu đề</span><input type="text" id="p-title" value="${esc(p.title)}" style="flex:1"></label>
        <label><span>Mô tả</span><textarea id="p-desc" rows="5">${esc(p.description)}</textarea></label>
        <label><span>Tag (phẩy)</span><input type="text" id="p-tags" value="${esc((p.tags || []).join(", "))}" style="flex:1"></label>
        <label><span>Chế độ</span><select id="p-priv">${[["private", "Riêng tư"], ["unlisted", "Không công khai"], ["public", "Công khai"]].map(([k, n]) => `<option value="${k}" ${p.privacy === k ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <button class="primary" id="p-save">${ic("save")} Lưu</button>`;
    } else if (kind === "publish") {
      for (const [label, issues] of [["Cần xử lý trước khi xuất", D.blockers], ["Cần xem và nghe lại", D.warnings]]) {
        if (issues?.length) h += `<details open class="warn"><summary>${label} (${issues.length})</summary><ul>${issues.map(x => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
      }
      h += `<h2>Xuất và đăng</h2>${ex.video ? `<div class="fresh ${D.export_fresh ? "yes" : "no"}">${D.export_fresh ? "Bản xuất khớp với timeline hiện tại." : "Timeline đã đổi sau lần xuất: bấm Xuất video lại trước khi đăng."}</div>` : ""}${ex.video ? `<p>Video đã xuất: <a class="dl" href="${ex.video}" download>video.mp4</a> · <a class="dl" href="${ex.srt}" download>phụ đề .srt</a> · <a class="dl" href="${ex.fcpxml}" download>timeline DaVinci/Premiere</a></p>` : `<p class="warn">Chưa xuất video: bấm "Xuất video" trước.</p>`}
        <h3>Thumbnail</h3>${p.thumbnail_url ? `<img src="${p.thumbnail_url}&t=${Date.now()}" style="width:100%;border-radius:6px">` : `<p class="meta">Chưa có. Đưa đầu phát tới khung hình đẹp rồi bấm "Lấy khung hình", hoặc tải ảnh lên.</p>`}
        <label><span>Chữ (mỗi dòng 1 dòng, tối đa 3)</span><textarea id="th-lines" rows="2" placeholder="NGHE NHẦM HAI CHỮ\ncả làng đồn ầm"></textarea></label>
        <label><span>Chữ tô màu</span><input type="text" id="th-hi" placeholder="một chữ trong các dòng trên" style="flex:1"></label>
        <label><span>Chữ nằm</span><select id="th-lay"><option value="">bên trái</option><option value="right">bên phải</option><option value="bottom">dưới</option></select></label>
        <div class="row"><button id="th-frame" title="Lấy khung hình tại đầu phát làm nền">${ic("image")} ${mmssf(t)}</button><button id="th-up" class="ib" title="Tải ảnh nền từ máy">${ic("folder")}</button>${p.youtube_id && p.thumbnail_url ? `<button id="th-yt" title="Đặt thumbnail này lên video đã đăng">${ic("youtube")} ${ic("upload")}</button>` : ""}</div>
        <h3>Chương</h3>${D.chapters.length ? `<pre class="meta">${D.chapters.map(([a, n]) => `${mmss(a)} ${esc(n)}`).join("\n")}</pre><button id="ch-put" title="Chèn chương vào mô tả">${ic("list")} ${ic("plus")}</button>` : `<p class="meta">Chưa đủ chương cho YouTube (cần từ 3 chương, mỗi chương từ 10 giây).</p>`}
        <h3>Tự đăng</h3><label><span>Hẹn giờ công khai</span><input type="datetime-local" id="pub-at"><em class="meta">để trống: đăng ngay theo chế độ</em></label>
        <div class="row"><select id="pub-priv">${[["private", "Riêng tư"], ["unlisted", "Không công khai"], ["public", "Công khai"]].map(([k, n]) => `<option value="${k}" ${p.privacy === k ? "selected" : ""}>${n}</option>`).join("")}</select>
        <button id="pub-yt" title="Đăng YouTube" ${ex.video ? "" : "disabled"}>${ic("youtube")} YouTube</button><button id="pub-fb" title="Đăng Facebook Page" ${ex.video ? "" : "disabled"}>${ic("facebook")} Facebook</button></div>
        ${p.youtube_id ? `<p class="meta">YouTube: <a class="dl" target="_blank" href="https://youtu.be/${esc(p.youtube_id)}">youtu.be/${esc(p.youtube_id)}</a></p>` : ""}
        <h3>Đăng thủ công</h3><p class="meta">Tải video và phụ đề ở trên, copy chữ dưới đây dán vào trang đăng.</p>
        <div class="prompt"><button class="copy" data-copy="${esc(p.title)}">Copy</button><b>Tiêu đề</b>\n${esc(p.title)}</div>
        <div class="prompt"><button class="copy" data-copy="${esc(p.description)}">Copy</button><b>Mô tả</b>\n${esc(p.description)}</div>
        <div class="prompt"><button class="copy" data-copy="${esc((p.tags || []).join(", "))}">Copy</button><b>Tag</b>\n${esc((p.tags || []).join(", "))}</div>`;
    }
    if (kind !== "lib") h += tasksHtml("");
    el.innerHTML = h;
    $("dclose").onclick = () => (el.hidden = true);
    el.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => navigator.clipboard.writeText(b.dataset.copy).then(() => say("Đã copy"))));
    if (kind === "lib") return wireLib();
    if (kind === "short") {
      $("sh-go").onclick = async () => {
        const a = mark.a ?? t, b = mark.b ?? Math.min(D.total, a + 45);
        try { await api("/short", { start: a, end: b, mode: $("sh-mode").value, x: +$("sh-x").value, hook: $("sh-hook").value }); say("Đang xuất Short..."); watchTasks(); } catch (e) { say(e.message, true); }
      };
    }
    if (kind === "fx") {
      el.querySelectorAll("[data-fxk]").forEach((b) => (b.onclick = async () => {
        const k = b.dataset.fxk, text = $("fx-text").value.trim();
        if (k === "text" && !text) return say("Viết chữ trước", true);
        if (await edit("fx_add", { kind: k, at: +t.toFixed(3), dur: +$("fx-dur").value || 1, text })) { sel = { type: "fx", id: D.fx[D.fx.length - 1].id }; drawAll(); el.hidden = true; }
      }));
      return;
    }
    const setPath = (path, v) => { const ks = path.split("."), o = {}; let c = o; ks.slice(0, -1).forEach((k) => (c = c[k] = {})); c[ks.at(-1)] = v; return o; };
    const local = (path, v) => { const ks = path.split("."); let c = D; ks.slice(0, -1).forEach((k) => (c = c[k])); c[ks.at(-1)] = v; paint(true); };
    el.querySelectorAll("[data-f]").forEach((r) => {
      r.oninput = () => { r.nextElementSibling.textContent = r.value; local(r.dataset.f, +r.value); };
      r.onchange = () => saveFinish(setPath(r.dataset.f, +r.value), true);
    });
    el.querySelectorAll("[data-c]").forEach((c) => (c.onchange = () => saveFinish(setPath(c.dataset.c, c.checked), true)));
    if ($("talkc")) $("talkc").onchange = () => saveFinish({ finish: { subs: { talk: $("talkc").value.toUpperCase() } } }, true);
    if ($("wmfile")) $("wmfile").onchange = async () => { const fd = new FormData(); fd.append("file", $("wmfile").files[0]); try { setDoc(await api("/watermark", undefined, fd)); say("Đã đổi logo"); } catch (e) { say(e.message, true); } };
    if ($("p-save")) $("p-save").onclick = () => saveFinish({ publish: { title: $("p-title").value, description: $("p-desc").value, tags: $("p-tags").value.split(",").map((x) => x.trim()).filter(Boolean), privacy: $("p-priv").value } });
    const pub = async (to) => {
      if (D.blockers?.length) return say(D.blockers[0], true);
      if (D.warnings?.length && !confirm("Bạn đã xem và nghe lại tất cả đoạn có cảnh báo, vẫn muốn đăng bản này?")) return;
      const priv = $("pub-priv").value;
      if (!confirm(to === "youtube" ? `Đăng video lên YouTube (${priv})?` : "Đăng video lên Facebook Page của kênh?")) return;
      const at = $("pub-at").value ? new Date($("pub-at").value) : null;
      if (at && at < new Date(Date.now() + 15 * 60000)) return say("Giờ hẹn phải sau bây giờ ít nhất 15 phút", true);
      const send = async (extra) => { await api("/publish", { to, reviewed: !!D.warnings?.length, privacy: priv, ...(at && to === "youtube" ? { publish_at: at.toISOString() } : {}), ...extra }); say(at ? `Đang đăng, hẹn công khai lúc ${at.toLocaleString("vi-VN")}` : "Đang đăng..."); watchTasks(); drawer("publish"); };
      try { await send({}); } catch (e) {
        if (/đã đăng/.test(e.message) && confirm(e.message + "\n\nĐăng thêm một video MỚI?")) { try { await send({ again: true }); } catch (x) { say(x.message, true); } }
        else say(e.message, true);
      }
    };
    if ($("pub-yt")) $("pub-yt").onclick = () => pub("youtube");
    const thumb = async (fd) => {
      fd.append("lines", JSON.stringify($("th-lines").value.split("\n").map((x) => x.trim()).filter(Boolean)));
      fd.append("highlight", $("th-hi").value.trim()); fd.append("layout", $("th-lay").value);
      say("Đang làm thumbnail..."); try { setDoc(await api("/thumbnail", undefined, fd)); drawer("publish"); say("Đã làm thumbnail"); } catch (e) { say(e.message, true); }
    };
    if ($("th-frame")) $("th-frame").onclick = () => { const fd = new FormData(); fd.append("at", t.toFixed(3)); thumb(fd); };
    if ($("th-up")) $("th-up").onclick = () => pick("image/*", (f) => { const fd = new FormData(); fd.append("file", f); thumb(fd); });
    if ($("th-yt")) $("th-yt").onclick = async () => { if (!confirm("Thay thumbnail của video trên YouTube bằng ảnh này?")) return; try { await api("/thumbnail/youtube", {}); say("Đang đặt thumbnail..."); watchTasks(); } catch (e) { say(e.message, true); } };
    if ($("ch-put")) $("ch-put").onclick = async () => { try { setDoc(await api("/chapters", {})); say("Đã chèn chương vào mô tả (xem ở Hoàn thiện)"); } catch (e) { say(e.message, true); } };
    if ($("pub-fb")) $("pub-fb").onclick = () => pub("facebook");
  }
  async function wireLib() {
    const el = $("drawer");
    el.querySelectorAll("[data-lk]").forEach((b) => (b.onclick = () => drawer("lib", { kind: b.dataset.lk, to: b.dataset.lk === "audio" ? "audio" : lib.to === "audio" ? "overlay" : lib.to })));
    $("lib-to").onchange = () => { const v = $("lib-to").value; if (lib.kind === "audio") lib.track = v; else lib.to = v; drawer("lib"); };
    $("lib-gen").ontoggle = () => (lib.gen = $("lib-gen").open);
    let tq;
    $("lib-q").oninput = () => { clearTimeout(tq); tq = setTimeout(() => { lib.q = $("lib-q").value; list(); }, 300); };
    $("lib-file").onclick = () => pick(lib.kind === "audio" ? "audio/*" : lib.kind === "video" ? "video/*" : "image/*", (f) => place({ file: f }));
    if ($("lib-web")) $("lib-web").onclick = web;
    if ($("gen-go")) $("gen-go").onclick = () => {
      const what = $("gen-what").value, o = lib.kind === "audio" ? { seconds: +$("gen-sec").value || 3 } : lib.to === "shot" ? { sid: curShot().id } : { lane: 1 };
      make(what, $("gen-p").value, o);
    };
    async function place(it) {   // a library item (or a file from the computer) to where "Thêm vào" says
      const where = lib.kind === "audio" ? { kind: "audio", track: lib.track || "sfx", at: t } : lib.to === "shot" ? { kind: lib.kind === "video" ? "clip" : "picture", sid: curShot().id } : { kind: "overlay", at: t, lane: 1 };
      if (it.file) {
        if (where.kind === "picture" || where.kind === "clip") return upload(where.sid, it.file);
        return put(it.file, where.kind, where);
      }
      try { setDoc(await api("/add", { path: it.path, ...where })); say("Đã thêm " + (it.title || "")); } catch (e) { say(e.message, true); }
    }
    async function list() {
      const box = $("lib-list"); if (!box) return;
      try {
        const r = await api(`/library?kind=${lib.kind}&q=${encodeURIComponent(lib.q)}`);
        if (!r.items.length) { box.innerHTML = `<p class="meta">Không có gì${lib.q ? " khớp" : ""}.</p>`; return; }
        const groups = [...new Set(r.items.map((x) => x.group))];
        box.className = "";
        box.innerHTML = groups.map((g) => `<h3>${esc(g)}</h3>` + (lib.kind === "audio"
          ? `<div class="liblist">${r.items.filter((x) => x.group === g).map((x, i) => `<div class="la"><button class="ib" data-play="${esc(x.url)}" title="Nghe">${ic("play")}</button><span title="${esc(x.path)}">${esc(x.title)}</span><small>${esc(x.tags || "").slice(0, 40)}</small><button class="ib" data-add="${esc(x.path)}" title="Thêm vào timeline">${ic("plus")}</button></div>`).join("")}</div>`
          : `<div class="libgrid">${r.items.filter((x) => x.group === g).map((x) => `<div class="li" data-add="${esc(x.path)}" title="${esc(x.path)}">${lib.kind === "image" ? `<img src="${x.thumb}" loading="lazy">` : `<video src="${x.url}#t=0.5" preload="metadata" muted></video>`}<div>${esc(x.title)}</div></div>`).join("")}</div>`)).join("");
        let au = null;
        box.querySelectorAll("[data-play]").forEach((b) => (b.onclick = () => { if (au) au.pause(); au = new Audio(b.dataset.play); au.play(); setTimeout(() => au && au.pause(), 8000); }));
        box.querySelectorAll("[data-add]").forEach((b) => (b.onclick = () => place({ path: b.dataset.add, title: b.textContent.trim().slice(0, 40) })));
        box.querySelectorAll(".li video").forEach((v) => (v.style.cssText = "width:100%;height:70px;object-fit:cover;display:block;background:#000"));
      } catch (e) { box.textContent = e.message; }
    }
    async function web() {
      const q = $("lib-q").value.trim(); if (!q) return say("Gõ từ khoá (tiếng Anh tìm được nhiều hơn)", true);
      const box = $("lib-list"); box.innerHTML = `<p class="meta">Đang tìm trên mạng (Freesound / Openverse / Commons, chỉ âm thanh tự do)...</p>`;
      try {
        const r = await api(`/library/web?q=${encodeURIComponent(q)}`);
        box.innerHTML = `<h3>Trên mạng</h3><div class="liblist">` + (r.items.map((x, i) => `<div class="la">${x.preview ? `<button class="ib" data-wp="${i}" title="Nghe">${ic("play")}</button>` : ""}<span>${esc(x.title)}</span><small>${esc(x.source)} · ${esc(x.license)} · ${(+x.seconds || 0).toFixed(1)} s</small><button class="ib" data-wa="${i}" title="Tải về và thêm">${ic("plus")}</button></div>`).join("") || `<p class="meta">Không thấy.</p>`) + "</div>";
        let au = null;
        box.querySelectorAll("[data-wp]").forEach((b) => (b.onclick = () => { if (au) au.pause(); au = new Audio(r.items[+b.dataset.wp].preview); au.play(); }));
        box.querySelectorAll("[data-wa]").forEach((b) => (b.onclick = async () => { try { await api("/add_web", { cand: r.items[+b.dataset.wa].cand, track: lib.track || "sfx", at: t }); say("Đang tải về..."); watchTasks(); } catch (e) { say(e.message, true); } }));
      } catch (e) { box.textContent = e.message; }
    }
    list();
  }
  $("b-lib").onclick = () => ($("drawer").hidden || drawerKind !== "lib" ? drawer("lib") : ($("drawer").hidden = true));
  $("b-finish").onclick = () => ($("drawer").hidden || drawerKind !== "finish" ? drawer("finish") : ($("drawer").hidden = true));
  $("b-short").onclick = () => ($("drawer").hidden || drawerKind !== "short" ? drawer("short") : ($("drawer").hidden = true));
  $("b-publish").onclick = () => ($("drawer").hidden || drawerKind !== "publish" ? drawer("publish") : ($("drawer").hidden = true));
  $("b-export").onclick = async () => {
    if (D.blockers?.length) { drawer("publish"); return say("Hãy xử lý lỗi hoặc dùng Xuất thử.", true); }
    const s = D.summary, todo = s.shots - s.ok;
    const msg = `Xuất cả video (${mmss(D.total)}, vài phút)?` + (todo || s.bad || s.stale ? `\n\nCòn ${todo} cảnh chưa duyệt, ${s.bad} cảnh lỗi, ${s.stale} clip cũ.` : "");
    if (!confirm(msg)) return;
    try { await api("/export", {}); say("Đang xuất video (vài phút)..."); watchTasks(); drawer("publish"); } catch (e) { say(e.message, true); } };
  $("b-preview").onclick = async () => {
    const a = mark.a ?? t, b = mark.b ?? Math.min(D.total, a + 10);
    try {
      const x = await api("/export", { start: a, end: b }); say(`Đang xuất thử ${mmssf(a)}–${mmssf(b)}...`); watchTasks();
      const iv = setInterval(async () => {
        const r = await api(`/task/${x.id}`).catch(() => null); if (!r || r.state === "running") return; clearInterval(iv);
        if (r.state !== "done") return say(r.error, true);
        window.open(`${API}/file?p=${encodeURIComponent(r.result.file)}&t=${Date.now()}`, "_blank");
      }, 2000);
    } catch (e) { say(e.message, true); }
  };

  load().catch((e) => { document.body.innerHTML = `<p style="padding:20px">Không mở được timeline: ${esc(e.message)}</p>`; });
})();
