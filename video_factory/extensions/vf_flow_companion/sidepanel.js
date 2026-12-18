const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = {
  apiBase: "http://127.0.0.1:8765",
  channels: [],
  videos: [],
  cid: 0,
  vid: 0,
  tab: "cast",
  filter: "all",
  data: { cast: [], scenes: [], clips: [] },
  activeTarget: null, // {kind, cid, vid, slug, view, scene_index, clip_id, label}
};

function toast(msg, ms = 3200) {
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

async function fetchRefDataUrl(relUrl) {
  const full = relUrl.startsWith("http") ? relUrl : state.apiBase.replace(/\/$/, "") + relUrl;
  return new Promise((resolve) => {
    chrome.runtime.sendMessage({ type: "FETCH_AS_DATAURL", url: full }, (r) => resolve(r));
  });
}

async function connect() {
  const dot = $("#conn-dot"), lbl = $("#conn-label");
  try {
    try {
      await api("/api/ext/ping");
    } catch (firstErr) {
      // Auto-fallback between Video Factory's default port 8765 and uvicorn port 8000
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
  state.data = { cast: r.cast || [], scenes: [], clips: [] };
  renderList();
}

async function loadVideoItems(vid) {
  if (!vid) return loadCastOnly(state.cid);
  const r = await api(`/api/ext/videos/${vid}/items`);
  state.data = { cast: r.cast || [], scenes: r.scenes || [], clips: r.clips || [] };
  renderList();
}

function fullUrl(u) {
  return !u ? "" : u.startsWith("http") ? u : state.apiBase.replace(/\/$/, "") + u;
}

function renderList() {
  $("#cnt-cast").textContent = state.data.cast.length;
  $("#cnt-scenes").textContent = state.data.scenes.length;
  $("#cnt-clips").textContent = state.data.clips.length;
  const el = $("#list");
  let items = state.data[state.tab] || [];
  if (state.filter === "missing") {
    items = items.filter((x) => state.tab === "cast" ? !x.views?.front?.exists : state.tab === "scenes" ? !x.has_image : !x.has_clip);
  } else if (state.filter === "done") {
    items = items.filter((x) => state.tab === "cast" ? x.views?.front?.exists : state.tab === "scenes" ? x.has_image : x.has_clip);
  }
  if (!items.length) {
    el.innerHTML = '<div class="empty">Không có mục nào trong bộ lọc này.</div>';
    return;
  }

  if (state.tab === "cast") {
    el.innerHTML = items.map((c) => {
      const hasFront = !!c.views?.front?.exists;
      return `<article class="card ${hasFront ? "done" : ""}" data-kind="cast" data-slug="${esc(c.slug)}">
        <div class="card-head">
          <div class="card-title">${esc(c.name)}</div>
          <span class="badge ${hasFront ? "ok" : "warn"}">${hasFront ? "Đã có sheet" : "Chưa có"}</span>
        </div>
        ${hasFront ? `<img class="preview" src="${fullUrl(c.views.front.url)}?t=${c.views.front.mtime}" alt="">` : ""}
        <textarea class="prompt-box">${esc(c.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp vào Flow</button>
          <button class="btn" data-act="save-prompt">Lưu mô tả</button>
          <button class="btn ok" data-act="pick-flow">Lưu từ Flow</button>
        </div>
        <label class="drop">Hoặc bấm chọn / kéo thả ảnh kết quả để lưu về Xưởng<input type="file" accept="image/*" hidden></label>
      </article>`;
    }).join("");
  } else if (state.tab === "scenes") {
    el.innerHTML = items.map((s) => `
      <article class="card ${s.has_image ? "done" : ""}" data-kind="scene" data-index="${s.index}">
        <div class="card-head">
          <div class="card-title">Cảnh ${s.scene_no}${s.chapter ? ` · <span class="pill">${esc(s.chapter)}</span>` : ""}</div>
          <span class="badge ${s.has_image ? "ok" : "warn"}">${s.has_graphic ? "Đồ hoạ code" : s.has_image ? "Đã có ảnh" : "Chưa vẽ"}</span>
        </div>
        <div class="narr">${esc(s.narration)}</div>
        ${s.has_image ? `<img class="preview" src="${fullUrl(s.image_url)}" alt="">` : ""}
        ${s.refs?.length ? `<div class="refs">${s.refs.map((r) => `<span class="ref-chip"><img src="${fullUrl(r.url)}" alt="">${esc(r.label)}</span>`).join("")}</div>` : ""}
        <textarea class="prompt-box">${esc(s.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp prompt + ảnh mẫu</button>
          <button class="btn" data-act="save-prompt">Lưu prompt</button>
          <button class="btn ok" data-act="pick-flow">Lưu từ Flow</button>
        </div>
        <label class="drop">Hoặc chọn / kéo thả file ảnh lưu cho Cảnh ${s.scene_no}<input type="file" accept="image/*" hidden></label>
      </article>`).join("");
  } else {
    el.innerHTML = items.map((cl) => `
      <article class="card ${cl.has_clip ? "done" : ""}" data-kind="clip" data-clip="${esc(cl.id)}" data-sidx="${cl.scene_index ?? -1}">
        <div class="card-head">
          <div class="card-title">${esc(cl.id)} · <span class="pill">${cl.duration}s · cảnh ${esc(cl.scenes)}</span></div>
          <span class="badge ${cl.has_clip ? "ok" : "warn"}">${cl.has_clip ? "Đã có clip" : "Chưa tạo"}</span>
        </div>
        ${cl.refs?.length ? `<div class="refs">${cl.refs.map((r) => `<span class="ref-chip"><img src="${fullUrl(r.url)}" alt="">${esc(r.label)}</span>`).join("")}</div>` : ""}
        <textarea class="prompt-box">${esc(cl.prompt)}</textarea>
        <div class="actions">
          <button class="btn primary" data-act="inject">Nạp vào Flow</button>
          <button class="btn" data-act="save-prompt">Lưu prompt</button>
          <button class="btn ok" data-act="pick-flow">Lưu clip từ Flow</button>
        </div>
        <label class="drop">Hoặc chọn / kéo thả file .mp4 lưu cho ${esc(cl.id)}<input type="file" accept="video/mp4,video/*" hidden></label>
      </article>`).join("");
  }
  bindCards();
}

function targetFromCard(card) {
  const kind = card.dataset.kind;
  return {
    kind,
    cid: state.cid,
    vid: state.vid,
    slug: card.dataset.slug || "",
    view: "front",
    scene_index: Number(card.dataset.index ?? card.dataset.sidx ?? -1),
    clip_id: card.dataset.clip || "",
  };
}

function refsForCard(card) {
  const kind = card.dataset.kind;
  if (kind === "cast") {
    const it = state.data.cast.find((x) => x.slug === card.dataset.slug);
    return (it?.ref_urls || []).map((u, k) => ({ name: `ref_${k + 1}.jpg`, url: u }));
  }
  if (kind === "scene") {
    const it = state.data.scenes.find((x) => x.index === Number(card.dataset.index));
    return (it?.refs || []).map((r, k) => ({ name: `ref_${k + 1}.jpg`, url: r.url }));
  }
  const it = state.data.clips.find((x) => x.id === card.dataset.clip);
  return (it?.refs || []).map((r, k) => ({ name: `ref_${k + 1}.jpg`, url: r.url }));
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
  toast("Đã lưu thành công về Video Factory!");
  if (state.vid) await loadVideoItems(state.vid);
  else await loadCastOnly(state.cid);
}

async function openFlowTray(target) {
  state.activeTarget = target;
  try {
    const res = await sendToFlowTab({ type: "SCAN_MEDIA" });
    const tray = $("#flow-tray"), grid = $("#tray-grid");
    const media = target?.kind === "clip" ? (res.videos || []) : (res.images || []);
    if (!media.length) {
      toast("Chưa thấy ảnh/video mới trên tab Flow. Hãy tạo trên Flow xong rồi bấm Quét lại.");
      return;
    }
    grid.innerHTML = media.map((m, i) => `
      <div class="tray-item" data-m="${i}">
        ${m.kind === "video" ? `<video src="${esc(m.src)}" muted></video><span>Clip ${m.duration || ""}s · Bấm để lưu</span>` : `<img src="${esc(m.src)}" alt=""><span>${m.w}×${m.h} · Bấm để lưu</span>`}
      </div>`).join("");
    tray.hidden = false;
    grid.querySelectorAll(".tray-item").forEach((el) => {
      el.onclick = async () => {
        const m = media[Number(el.dataset.m)];
        toast("Đang tải kết quả từ Flow về Xưởng…");
        const got = await sendToFlowTab({ type: "GRAB_MEDIA", src: m.src });
        if (!got?.ok || !got.dataUrl) throw new Error(got?.error || "Không đọc được file từ Flow.");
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
    const target = targetFromCard(card);
    const ta = card.querySelector(".prompt-box");
    card.querySelector('[data-act="inject"]').onclick = async () => {
      try {
        const rawRefs = refsForCard(card);
        const refs = [];
        for (const r of rawRefs.slice(0, 3)) {
          const fetched = await fetchRefDataUrl(r.url);
          if (fetched?.ok) refs.push({ name: r.name, dataUrl: fetched.dataUrl });
        }
        const res = await sendToFlowTab({ type: "INJECT_PROMPT", prompt: ta.value.trim(), refs });
        if (res?.ok) {
          toast(`Đã nạp prompt${res.attached ? ` + ${res.attached} ảnh mẫu` : ""} vào Flow! Kiểm tra rồi bấm Tạo.`);
        } else {
          toast(res?.error || "Đã copy prompt vào Clipboard — nhấn Ctrl+V trên Flow.");
        }
      } catch (e) {
        try { await navigator.clipboard.writeText(ta.value.trim()); } catch {}
        toast(`${e.message} (đã copy prompt vào Clipboard)`);
      }
    };
    card.querySelector('[data-act="save-prompt"]').onclick = async () => {
      try {
        await api(`/api/ext/videos/${state.vid || 0}/prompt`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...target, prompt: ta.value.trim() }),
        });
        toast("Đã lưu prompt mới vào Xưởng.");
      } catch (e) {
        toast("Lỗi lưu prompt: " + e.message);
      }
    };
    card.querySelector('[data-act="pick-flow"]').onclick = () => openFlowTray(target);

    const drop = card.querySelector(".drop");
    const inp = drop.querySelector("input");
    inp.onchange = async () => { if (inp.files[0]) await uploadToFactory(target, inp.files[0]); };
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = async (e) => {
      e.preventDefault();
      drop.classList.remove("over");
      const f = e.dataTransfer.files?.[0];
      if (f) await uploadToFactory(target, f);
    };
  });
}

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
  await loadVideoItems(state.vid);
};
document.querySelectorAll(".tab").forEach((b) => {
  b.onclick = () => {
    state.tab = b.dataset.tab;
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === b));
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
$("#btn-scan-flow").onclick = () => openFlowTray(state.activeTarget || { kind: state.tab === "clips" ? "clip" : state.tab === "cast" ? "cast" : "scene", cid: state.cid, vid: state.vid, scene_index: 0 });
$("#btn-close-tray").onclick = () => { $("#flow-tray").hidden = true; };

chrome.storage.local.get(["apiBase"]).then((r) => {
  if (r.apiBase) { state.apiBase = r.apiBase; $("#api-base").value = r.apiBase; }
  connect();
});
