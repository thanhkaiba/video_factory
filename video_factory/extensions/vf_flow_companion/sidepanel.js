const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = {
  apiBase: "http://127.0.0.1:8765",
  channels: [],
  videos: [],
  cid: 0,
  vid: 0,
  tab: "scenes",
  filter: "all",
  videoInfo: null,
  summary: null,
  data: { cast: [], scenes: [], clips: [] },
  activeTarget: null,
  focusKey: "",       // e.g. "scene:3" | "clip:c01" | "cast:nam"
  lastPushNonce: 0,
  autoNext: true,
};

function toast(msg, ms = 3400) {
  const el = $("#toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.hidden = true; }, ms);
}

async function api(path, opts = {}) {
  const res = await fetch(state.apiBase.replace(/\/$/, "") + path, opts);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try { const j = await res.json(); detail = j.detail || detail; } catch {}
    throw new Error(detail);
  }
  return res.json();
}

async function sendToFlowTab(payload) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) throw new Error("Hãy mở tab Google Flow (labs.google) trước.");
  return chrome.tabs.sendMessage(tab.id, payload);
}

async function fetchAsDataUrlBg(url) {
  const full = url.startsWith("http") || url.startsWith("blob:") || url.startsWith("data:")
    ? url
    : state.apiBase.replace(/\/$/, "") + url;
  return new Promise((resolve) => {
    chrome.runtime.sendMessage({ type: "FETCH_AS_DATAURL", url: full }, (r) => resolve(r));
  });
}

function setActiveTabUI(tabName) {
  state.tab = tabName;
  document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x.dataset.tab === tabName));
}

async function connect() {
  const dot = $("#conn-dot"), lbl = $("#conn-label");
  try {
    try {
      await api("/api/ext/ping");
    } catch (firstErr) {
      const alt = state.apiBase.includes(":8765") ? "http://127.0.0.1:8000" : state.apiBase.includes(":8000") ? "http://127.0.0.1:8765" : "";
      if (!alt) throw firstErr;
      const old = state.apiBase;
      state.apiBase = alt;
      try {
        await api("/api/ext/ping");
        $("#api-base").value = alt;
      } catch {
        state.apiBase = old;
        throw firstErr;
      }
    }
    dot.className = "dot ok";
    lbl.textContent = "Đã nối Xưởng";
    const ws = await api("/api/ext/workspace");
    state.channels = ws.channels || [];
    state.videos = ws.videos || [];
    fillSelectors();

    // Check if Video Factory pushed a target or a deep-link arrived
    const stored = await chrome.storage.local.get(["pendingFocus"]);
    const activePush = await api("/api/ext/active").catch(() => null);
    const pending = stored.pendingFocus && (!activePush?.nonce || stored.pendingFocus.nonce >= activePush.nonce)
      ? stored.pendingFocus
      : activePush;
    if (pending && (pending.cid || pending.vid) && pending.nonce > state.lastPushNonce) {
      await chrome.storage.local.remove(["pendingFocus"]).catch(() => {});
      await applyIncomingPush(pending);
      return;
    }

    if (state.vid) await loadVideoItems(state.vid);
    else if (state.cid) await loadCastOnly(state.cid);
  } catch (e) {
    dot.className = "dot err";
    lbl.textContent = "Chưa nối được";
    $("#list").innerHTML = `<div class="empty">Không nối được tới <b>${esc(state.apiBase)}</b>.<br>Hãy bật app Video Factory rồi bấm ↻.<br><small>${esc(e.message)}</small></div>`;
  }
}

function fillSelectors() {
  const sc = $("#sel-channel");
  if (!state.cid && state.channels.length) state.cid = state.channels[0].id;
  sc.innerHTML = state.channels.map((c) => `<option value="${c.id}" ${c.id === state.cid ? "selected" : ""}>${esc(c.name)} (${esc(c.language)})</option>`).join("") || '<option value="0">Chưa có kênh</option>';
  const sv = $("#sel-video");
  const vids = state.videos.filter((v) => !state.cid || v.channel_id === state.cid);
  if (!vids.some((v) => v.id === state.vid)) state.vid = vids[0]?.id || 0;
  sv.innerHTML = vids.map((v) => `<option value="${v.id}" ${v.id === state.vid ? "selected" : ""}>#${v.id} · ${esc(v.title)}</option>`).join("") || '<option value="0">Chưa có video</option>';
}

async function loadCastOnly(cid) {
  const r = await api(`/api/ext/channels/${cid}/cast`);
  state.videoInfo = null;
  state.summary = null;
  state.data = { cast: r.cast || [], scenes: [], clips: [] };
  renderProgressBar();
  renderList();
}

async function loadVideoItems(vid) {
  if (!vid) return loadCastOnly(state.cid);
  const r = await api(`/api/ext/videos/${vid}/items`);
  state.videoInfo = r.video || null;
  state.summary = r.summary || null;
  state.data = { cast: r.cast || [], scenes: r.scenes || [], clips: r.clips || [], thumbnail: r.thumbnail || null };
  renderProgressBar();
  renderList();
}

function fullUrl(u) {
  return !u ? "" : u.startsWith("http") ? u : state.apiBase.replace(/\/$/, "") + u;
}

function renderProgressBar() {
  const bar = $("#flow-bar");
  const txt = $("#flow-prog-text");
  const fill = $("#flow-prog-fill");
  const btn = $("#btn-continue");
  if (!state.vid || !state.summary) {
    bar.hidden = true;
    return;
  }
  const s = state.summary;
  const fw = state.videoInfo?.flow_wait;
  const isClips = fw?.stage === "clips" || (state.tab === "clips" && s.clips_total > 0);
  const done = isClips ? s.clips_done : s.scenes_done;
  const total = isClips ? s.clips_total : s.scenes_total;
  if (!total) {
    bar.hidden = true;
    return;
  }
  const pct = Math.min(100, Math.round((done / total) * 100));
  bar.hidden = false;
  txt.textContent = `${isClips ? "Clip Video" : "Ảnh cảnh"}: ${done}/${total} đã lưu (${pct}%)`;
  fill.style.width = `${pct}%`;
  btn.textContent = done >= total
    ? `✓ Đủ ${isClips ? "clip" : "ảnh"} — Dựng tiếp`
    : `✓ Dựng tiếp (${done}/${total})`;
  btn.className = done >= total ? "btn primary small" : "btn ok small";
}

function cardKeyOf(kind, item) {
  if (kind === "cast") return `cast:${item.slug}`;
  if (kind === "scene") return `scene:${item.index}`;
  return `clip:${item.id}`;
}

function renderList() {
  $("#cnt-cast").textContent = state.data.cast.length;
  $("#cnt-scenes").textContent = state.data.scenes.length;
  $("#cnt-clips").textContent = state.data.clips.length;
  const el = $("#list");
  let items = state.data[state.tab] || [];
  if (state.filter === "missing") {
    items = items.filter((x) => state.tab === "cast" ? !x.views?.front?.exists : state.tab === "scenes" ? (!x.has_image && !x.has_graphic) : !x.has_clip);
  } else if (state.filter === "done") {
    items = items.filter((x) => state.tab === "cast" ? x.views?.front?.exists : state.tab === "scenes" ? (x.has_image || x.has_graphic) : x.has_clip);
  }
  if (!items.length && !(state.tab === "scenes" && state.data.thumbnail)) {
    el.innerHTML = '<div class="empty">Không có mục nào trong bộ lọc này.</div>';
    return;
  }

  if (state.tab === "cast") {
    el.innerHTML = items.map((c) => {
      const hasFront = !!c.views?.front?.exists;
      const focused = state.focusKey === `cast:${c.slug}`;
      return `<article class="card ${hasFront ? "done" : ""} ${focused ? "focused" : ""}" data-key="cast:${esc(c.slug)}" data-kind="cast" data-slug="${esc(c.slug)}">
        <div class="card-head">
          <div class="card-title">${esc(c.name)}</div>
          <div class="row" style="gap:4px">
            <select class="view-sel" title="Góc nhân vật cần lưu">
              <option value="front">Chính diện</option>
              <option value="left">Trái</option>
              <option value="right">Phải</option>
              <option value="back">Sau lưng</option>
              <option value="portrait">Chân dung</option>
            </select>
            <span class="badge ${hasFront ? "ok" : "warn"}">${hasFront ? "Đã có" : "Chưa có"}</span>
          </div>
        </div>
        ${hasFront ? `<img class="preview" src="${fullUrl(c.views.front.url)}?t=${c.views.front.mtime}" alt="">` : ""}
        <textarea class="prompt-box">${esc(c.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp vào Flow</button>
          <button class="btn" data-act="save-prompt">Lưu mô tả</button>
          <button class="btn ok" data-act="pick-flow">Duyệt & Lưu từ Flow</button>
        </div>
        <label class="drop">Hoặc bấm chọn / kéo thả ảnh kết quả đẩy về Xưởng<input type="file" accept="image/*" hidden></label>
      </article>`;
    }).join("");
  } else if (state.tab === "scenes") {
    const t = state.data.thumbnail;   // the thumbnail picture, drawn on Flow like a scene (owner, 2026-12-19)
    const showT = t && (state.filter === "missing" ? !t.has_bg : state.filter === "done" ? t.has_bg : true);
    const thumbCard = !showT ? "" : `<article class="card ${t.has_bg ? "done" : ""} ${state.focusKey === "thumbnail" ? "focused" : ""}" data-key="thumbnail" data-kind="thumbnail">
        <div class="card-head">
          <div class="card-title">Thumbnail (ảnh nền)${t.lines?.length ? ` · <span class="pill">${esc(t.lines.join(" / "))}</span>` : ""}</div>
          <span class="badge ${t.has_bg ? "ok" : "warn"}">${t.has_bg ? "Đã lưu" : "Chưa vẽ"}</span>
        </div>
        <div class="narr">Ảnh không chữ, khung 16:9. Xưởng tự đặt chữ lên sau.</div>
        ${t.has_bg ? `<img class="preview" src="${fullUrl(t.image_url)}&t=${Date.now()}" alt="">` : ""}
        ${t.refs?.length ? `<div class="refs">${t.refs.map((r) => `<span class="ref-chip"><img src="${fullUrl(r.url)}" alt="">${esc(r.label)}</span>`).join("")}</div>` : ""}
        <textarea class="prompt-box">${esc(t.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp prompt + ảnh mẫu</button>
          <button class="btn" data-act="save-prompt">Lưu prompt</button>
          <button class="btn ok" data-act="pick-flow">Duyệt & Lưu từ Flow</button>
        </div>
        <label class="drop">Hoặc chọn / kéo thả ảnh nền thumbnail<input type="file" accept="image/*" hidden></label>
      </article>`;
    el.innerHTML = thumbCard + items.map((s) => {
      const focused = state.focusKey === `scene:${s.index}`;
      return `<article class="card ${s.has_image || s.has_graphic ? "done" : ""} ${focused ? "focused" : ""}" data-key="scene:${s.index}" data-kind="scene" data-index="${s.index}">
        <div class="card-head">
          <div class="card-title">Cảnh ${s.scene_no}${s.chapter ? ` · <span class="pill">${esc(s.chapter)}</span>` : ""}</div>
          <span class="badge ${s.has_image || s.has_graphic ? "ok" : "warn"}">${s.has_graphic ? "Đồ hoạ 0 credit" : s.has_image ? "Đã lưu" : "Chưa vẽ"}</span>
        </div>
        <div class="narr">${esc(s.narration)}</div>
        ${s.has_image ? `<img class="preview" src="${fullUrl(s.image_url)}&t=${Date.now()}" alt="">` : ""}
        ${s.refs?.length ? `<div class="refs">${s.refs.map((r) => `<span class="ref-chip"><img src="${fullUrl(r.url)}" alt="">${esc(r.label)}</span>`).join("")}</div>` : ""}
        <textarea class="prompt-box">${esc(s.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp prompt + ảnh mẫu</button>
          <button class="btn" data-act="save-prompt">Lưu prompt</button>
          <button class="btn ok" data-act="pick-flow">Duyệt & Lưu từ Flow</button>
        </div>
        <label class="drop">Hoặc chọn / kéo thả ảnh kết quả cho Cảnh ${s.scene_no}<input type="file" accept="image/*" hidden></label>
      </article>`;
    }).join("");
  } else {
    el.innerHTML = items.map((cl) => {
      const focused = state.focusKey === `clip:${cl.id}`;
      return `<article class="card ${cl.has_clip ? "done" : ""} ${focused ? "focused" : ""}" data-key="clip:${esc(cl.id)}" data-kind="clip" data-clip="${esc(cl.id)}" data-sidx="${cl.scene_index ?? -1}">
        <div class="card-head">
          <div class="card-title">${esc(cl.id)} · <span class="pill">${cl.duration}s · cảnh ${esc(cl.scenes)}</span></div>
          <span class="badge ${cl.has_clip ? "ok" : "warn"}">${cl.has_clip ? "Đã lưu clip" : "Chưa tạo"}</span>
        </div>
        ${cl.refs?.length ? `<div class="refs">${cl.refs.map((r) => `<span class="ref-chip"><img src="${fullUrl(r.url)}" alt="">${esc(r.label)}</span>`).join("")}</div>` : ""}
        <textarea class="prompt-box">${esc(cl.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp vào Flow</button>
          <button class="btn" data-act="save-prompt">Lưu prompt</button>
          <button class="btn ok" data-act="pick-flow">Duyệt & Lưu clip từ Flow</button>
        </div>
        <label class="drop">Hoặc chọn / kéo thả file .mp4 lưu cho ${esc(cl.id)}<input type="file" accept="video/mp4,video/*" hidden></label>
      </article>`;
    }).join("");
  }
  bindCards();
  if (state.focusKey) {
    const fc = document.querySelector(`[data-key="${CSS.escape(state.focusKey)}"]`);
    if (fc) fc.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

function targetFromCard(card) {
  const kind = card.dataset.kind;
  const viewSel = card.querySelector(".view-sel");
  return {
    kind,
    cid: state.cid,
    vid: state.vid,
    slug: card.dataset.slug || "",
    view: viewSel ? viewSel.value : "front",
    scene_index: Number(card.dataset.index ?? card.dataset.sidx ?? -1),
    clip_id: card.dataset.clip || "",
    label: card.querySelector(".card-title")?.textContent?.trim() || kind,
  };
}

function refsForCard(card) {
  const kind = card.dataset.kind;
  if (kind === "cast") {
    const it = state.data.cast.find((x) => x.slug === card.dataset.slug);
    return (it?.ref_urls || []).map((u, k) => ({ name: `ref_${k + 1}.jpg`, url: u }));
  }
  if (kind === "thumbnail") return (state.data.thumbnail?.refs || []).map((r, k) => ({ name: `ref_${k + 1}.jpg`, url: r.url }));
  if (kind === "scene") {
    const it = state.data.scenes.find((x) => x.index === Number(card.dataset.index));
    return (it?.refs || []).map((r, k) => ({ name: `ref_${k + 1}.jpg`, url: r.url }));
  }
  const it = state.data.clips.find((x) => x.id === card.dataset.clip);
  return (it?.refs || []).map((r, k) => ({ name: `ref_${k + 1}.jpg`, url: r.url }));
}

async function injectCard(card) {
  const ta = card.querySelector(".prompt-box");
  state.focusKey = card.dataset.key || "";
  document.querySelectorAll("#list .card").forEach((c) => c.classList.toggle("focused", c === card));
  state.activeTarget = targetFromCard(card);
  try {
    const rawRefs = refsForCard(card);
    const refs = [];
    for (const r of rawRefs.slice(0, 3)) {
      const fetched = await fetchAsDataUrlBg(r.url);
      if (fetched?.ok) refs.push({ name: r.name, dataUrl: fetched.dataUrl });
    }
    const res = await sendToFlowTab({ type: "INJECT_PROMPT", prompt: ta.value.trim(), refs });
    if (res?.ok) {
      toast(`Đã nạp ${state.activeTarget.label}${res.attached ? ` + ${res.attached} ảnh mẫu` : ""} vào Flow! Kiểm tra rồi bấm Tạo.`);
    } else {
      toast(res?.error || "Đã copy prompt vào Clipboard — nhấn Ctrl+V trên Flow.");
    }
  } catch (e) {
    try { await navigator.clipboard.writeText(ta.value.trim()); } catch {}
    toast(`${e.message} (đã copy prompt vào Clipboard)`);
  }
}

function findNextMissingKey(afterTarget) {
  if (state.tab === "scenes") {
    const list = state.data.scenes || [];
    const cur = Number(afterTarget?.scene_index ?? -1);
    const nxt = list.find((s) => s.index > cur && !s.has_image && !s.has_graphic)
      || list.find((s) => !s.has_image && !s.has_graphic);
    return nxt ? `scene:${nxt.index}` : "";
  }
  if (state.tab === "clips") {
    const list = state.data.clips || [];
    const curIdx = list.findIndex((c) => c.id === afterTarget?.clip_id);
    const nxt = list.find((c, i) => i > curIdx && !c.has_clip) || list.find((c) => !c.has_clip);
    return nxt ? `clip:${nxt.id}` : "";
  }
  if (state.tab === "cast") {
    const list = state.data.cast || [];
    const nxt = list.find((c) => !c.views?.front?.exists);
    return nxt ? `cast:${nxt.slug}` : "";
  }
  return "";
}

async function uploadToFactory(target, fileOrDataUrl) {
  const fd = new FormData();
  fd.append("kind", target.kind);
  fd.append("cid", String(target.cid || 0));
  fd.append("vid", String(target.vid || 0));
  fd.append("slug", target.slug || "");
  fd.append("view", target.view || "front");
  fd.append("scene_index", String(target.scene_index ?? -1));
  fd.append("clip_id", target.clip_id || "");
  if (typeof fileOrDataUrl === "string") fd.append("data_url", fileOrDataUrl);
  else fd.append("file", fileOrDataUrl);
  await api("/api/ext/upload", { method: "POST", body: fd });
  if (state.vid) await loadVideoItems(state.vid);
  else await loadCastOnly(state.cid);

  if (state.autoNext) {
    const nextKey = findNextMissingKey(target);
    if (nextKey) {
      state.focusKey = nextKey;
      renderList();
      toast(`Đã đẩy ${target.label || "kết quả"} về Xưởng → tự chuyển sang mục thiếu tiếp theo!`);
      return;
    }
    toast(`Đã đẩy ${target.label || "kết quả"} về Xưởng! Tất cả mục trong tab này đã đủ — bấm 'Dựng tiếp' nhé.`, 4500);
    return;
  }
  toast("Đã đẩy kết quả về Video Factory!");
}

async function openFlowTray(target) {
  state.activeTarget = target;
  try {
    const res = await sendToFlowTab({ type: "SCAN_MEDIA" });
    const tray = $("#flow-tray"), grid = $("#tray-grid");
    const media = target?.kind === "clip" ? (res.videos || []) : (res.images || []);
    if (!media.length) {
      toast("Chưa thấy ảnh/video kết quả mới trên tab Flow. Tạo trên Flow xong rồi bấm lại.");
      return;
    }
    $("#tray-title").textContent = `Chọn output cho ${target.label || target.kind} để đẩy về Xưởng`;
    grid.innerHTML = media.map((m, i) => `
      <div class="tray-item" data-m="${i}">
        ${m.kind === "video" ? `<video src="${esc(m.src)}" muted></video><span>Clip ${m.duration || ""}s · Duyệt & Lưu</span>` : `<img src="${esc(m.src)}" alt=""><span>${m.w}×${m.h} · Duyệt & Lưu</span>`}
      </div>`).join("");
    tray.hidden = false;
    grid.querySelectorAll(".tray-item").forEach((el) => {
      el.onclick = async () => {
        const m = media[Number(el.dataset.m)];
        toast("Đang lấy output từ Flow đẩy về Video Factory…");
        let got = await sendToFlowTab({ type: "GRAB_MEDIA", src: m.src });
        if ((!got?.ok || !got.dataUrl) && !m.src.startsWith("blob:")) {
          got = await fetchAsDataUrlBg(m.src);
        }
        if (!got?.ok || !got.dataUrl) {
          toast("Không đọc trực tiếp được ảnh này (CORS/Blob) — hãy tải về máy rồi kéo thả vào ô dưới thẻ.");
          return;
        }
        await uploadToFactory(state.activeTarget, got.dataUrl);
        tray.hidden = true;
      };
    });
  } catch (e) {
    toast(e.message);
  }
}

function bindCards() {
  document.querySelectorAll("#list .card").forEach((card) => {
    const ta = card.querySelector(".prompt-box");
    card.querySelector('[data-act="inject"]').onclick = () => injectCard(card);
    card.querySelector('[data-act="save-prompt"]').onclick = async () => {
      const target = targetFromCard(card);
      try {
        if (target.kind === "cast") {
          await api(`/api/ext/channels/${state.cid}/cast/prompt`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ slug: target.slug, prompt: ta.value.trim() }),
          });
        } else {
          await api(`/api/ext/videos/${state.vid}/prompt`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              kind: target.kind,
              index: target.scene_index,
              scene_index: target.scene_index,
              clip_id: target.clip_id,
              prompt: ta.value.trim(),
            }),
          });
        }
        toast("Đã lưu prompt mới vào Xưởng.");
      } catch (e) {
        toast("Lỗi lưu prompt: " + e.message);
      }
    };
    card.querySelector('[data-act="pick-flow"]').onclick = () => openFlowTray(targetFromCard(card));

    const drop = card.querySelector(".drop");
    const inp = drop.querySelector("input");
    inp.onchange = async () => { if (inp.files[0]) await uploadToFactory(targetFromCard(card), inp.files[0]); };
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = async (e) => {
      e.preventDefault();
      drop.classList.remove("over");
      const f = e.dataTransfer.files?.[0];
      if (f) await uploadToFactory(targetFromCard(card), f);
    };
  });
}

async function applyIncomingPush(p) {
  if (!p || !p.nonce || p.nonce <= state.lastPushNonce) return;
  state.lastPushNonce = p.nonce;
  if (p.cid) state.cid = Number(p.cid);
  if (p.vid) state.vid = Number(p.vid);
  fillSelectors();
  const targetTab = p.tab && ["cast", "scenes", "clips"].includes(p.tab) ? p.tab : "scenes";
  setActiveTabUI(targetTab);
  if (p.slug && targetTab === "cast") state.focusKey = `cast:${p.slug}`;
  else if (p.clip_id && targetTab === "clips") state.focusKey = `clip:${p.clip_id}`;
  else if (p.scene_index >= 0 && targetTab === "scenes") state.focusKey = `scene:${p.scene_index}`;
  else state.focusKey = "";

  if (state.vid) await loadVideoItems(state.vid);
  else if (state.cid) await loadCastOnly(state.cid);

  if (p.auto_inject && state.focusKey) {
    const card = document.querySelector(`[data-key="${CSS.escape(state.focusKey)}"]`);
    if (card) await injectCard(card);
  }
}

// Listen to deep-link focus events from background.js
chrome.runtime.onMessage.addListener((msg) => {
  if (msg?.type === "VF_FOCUS" && msg.payload) {
    applyIncomingPush(msg.payload).catch(() => {});
  }
});

// Gentle 2s poll for live App -> Extension pushes (zero-click handoff when tab Flow is already open!)
setInterval(async () => {
  if (document.hidden) return;
  try {
    const active = await api("/api/ext/active");
    if (active?.nonce && active.nonce > state.lastPushNonce && (active.cid || active.vid)) {
      await applyIncomingPush(active);
    }
  } catch {}
}, 2000);

// Top-level controls
$("#btn-cfg").onclick = () => { $("#cfg-bar").hidden = !$("#cfg-bar").hidden; };
$("#btn-save-cfg").onclick = async () => {
  state.apiBase = $("#api-base").value.trim() || "http://127.0.0.1:8765";
  await chrome.storage.local.set({ apiBase: state.apiBase });
  $("#cfg-bar").hidden = true;
  connect();
};
$("#btn-reload").onclick = () => connect();
$("#sel-channel").onchange = async (e) => {
  state.cid = Number(e.target.value);
  fillSelectors();
  if (state.vid) await loadVideoItems(state.vid);
  else await loadCastOnly(state.cid);
};
$("#sel-video").onchange = async (e) => {
  state.vid = Number(e.target.value);
  state.focusKey = "";
  await loadVideoItems(state.vid);
};
document.querySelectorAll(".tab").forEach((b) => {
  b.onclick = () => {
    setActiveTabUI(b.dataset.tab);
    renderProgressBar();
    renderList();
  };
});
document.querySelectorAll("#filter-chips .chip").forEach((b) => {
  b.onclick = () => {
    state.filter = b.dataset.f;
    document.querySelectorAll("#filter-chips .chip").forEach((x) => x.classList.toggle("active", x === b));
    renderList();
  };
});
$("#chk-auto-next").onchange = (e) => { state.autoNext = e.target.checked; };
$("#btn-scan-flow").onclick = () => {
  const focusedCard = state.focusKey ? document.querySelector(`[data-key="${CSS.escape(state.focusKey)}"]`) : document.querySelector("#list .card");
  const target = focusedCard ? targetFromCard(focusedCard) : { kind: state.tab === "clips" ? "clip" : state.tab === "cast" ? "cast" : "scene", cid: state.cid, vid: state.vid, scene_index: 0 };
  openFlowTray(target);
};
$("#btn-close-tray").onclick = () => { $("#flow-tray").hidden = true; };
$("#btn-continue").onclick = async () => {
  if (!state.vid) return;
  const fw = state.videoInfo?.flow_wait;
  const stage = fw?.stage || (state.tab === "clips" ? "clips" : "images");
  const s = state.summary || {};
  const left = stage === "clips" ? Math.max(0, (s.clips_total || 0) - (s.clips_done || 0)) : Math.max(0, (s.scenes_total || 0) - (s.scenes_done || 0));
  let force = false;
  if (left > 0) {
    if (!confirm(`Còn ${left} mục chưa có file từ Flow. Bạn có muốn bỏ qua các mục thiếu để Xưởng dựng tiếp luôn không?`)) return;
    force = true;
  }
  try {
    await api(`/api/ext/videos/${state.vid}/continue`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stage, force }),
    });
    toast("✓ Đã báo Video Factory dựng tiếp video!", 4000);
    await loadVideoItems(state.vid);
  } catch (e) {
    toast(e.message, 4500);
  }
};

chrome.storage.local.get(["apiBase"]).then((r) => {
  if (r.apiBase) { state.apiBase = r.apiBase; $("#api-base").value = r.apiBase; }
  connect();
});
