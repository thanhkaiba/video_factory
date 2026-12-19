/* Máy online + Mượn máy nhiều giờ + Khung Prompt Studio cố định bên dưới cùng (gửi sang máy mượn vẽ & trả ảnh về) */
import { $, $$, S, api, runAction, esc, toast, myChannels } from "./api.js";

let seen = null;
let board = [];
let leases = [];
let catalog = { workflows: [], styles: [], aspects: [] };
let draws = [];
let pollTimer = null;

const dockState = {
  collapsed: localStorage.getItem("vf_peer_dock_collapsed") === "1",
  selectedPeerUrl: "",
  modelsByPeer: {}, // peerUrl -> { comfy_up, vram_gb, models, recommended }
  workflow: "",
  style: "cinematic",
  aspect: "16:9",
  count: 1,
  showAdv: false,
  negative: "",
  steps: 0,
  seed: 0,
  refDataUrl: "",
  refName: "",
  promptDraft: "",
  showGallery: true,
};

export function getActiveLeases() {
  return [...leases];
}

const peerStateText = (m, meName) => {
  if (m.working) return "đang làm video";
  if (m.lent_to) {
    return m.lent_to === meName ? "đang cho máy này mượn" : `đang cho ${m.lent_to} mượn`;
  }
  if (m.lend === false) return "không cho mượn";
  return "rảnh · sẵn sàng cho mượn";
};

function findLeaseOf(m) {
  if (!m) return null;
  const u = String(m.url || "").replace(/\/$/, "");
  return leases.find((l) => String(l.url || "").replace(/\/$/, "") === u || l.name === m.name) || null;
}

function gpuLine(name) {
  const b = board.find((x) => x.name === name);
  const g = b?.stats?.gpus?.[0];
  if (!g) return "";
  const card = String(g.name || "").replace(/^NVIDIA (GeForce )?/, "");
  const doing = (b.doing || []).map((d) => d.what + (d.pct != null ? ` ${d.pct}%` : "")).join(" · ");
  const st = b.stats || {};
  const sys = `CPU ${st.cpu ?? "–"}%${st.cpu_temp != null ? ` ${st.cpu_temp}°C` : ""} · RAM ${st.ram_used_gb ?? "–"}/${st.ram_total_gb ?? "–"} GB · ổ trống ${st.disk_free_gb ?? "–"} GB`;
  return `<small class="pm-gpu">${esc(card)} · ${g.temp != null ? Math.round(g.temp) + "°C" : "–"} · chạy ${g.util ?? "–"}% · ${g.mem_used_gb ?? "–"}/${g.mem_total_gb ?? "–"} GB${doing ? ` · ${esc(doing)}` : ""}</small>
    <small class="pm-gpu">${esc(sys)}${b.held ? ` · <b style="color:var(--danger)">tải cao (${esc(b.held)}): tạm chưa giao việc</b>` : ""}</small>`;
}

function row(m, me, meName) {
  const lease = !me ? findLeaseOf(m) : null;
  const borrowedByMe = !me && (Boolean(lease) || (m.lent_to && m.lent_to === meName));
  const dotCls = borrowedByMe ? "leased" : (m.working || m.lent_to ? "busy" : "");
  return `<div class="pm pm-card ${borrowedByMe ? "is-leased" : ""}" data-purl="${esc(m.url || "")}" data-pname="${esc(m.name || "")}">
    <span class="pm-dot ${dotCls}"></span>
    <div class="pm-body">
      <div class="between" style="gap:8px">
        <div class="row" style="gap:6px;min-width:0">
          <b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(m.name)}</b>
          ${me ? '<small class="muted">(máy này)</small>' : ""}
          ${borrowedByMe ? `<span class="badge ok" style="font-size:10.5px">Đang mượn${lease ? ` · còn ${esc(lease.remaining_text)}` : ""}</span>` : ""}
        </div>
        ${me ? "" : `<a class="pm-go" href="${esc(m.url)}" target="_blank" rel="noopener">Mở ↗</a>`}
      </div>
      <small>${esc(peerStateText(m, meName))} · bản ${esc(m.version || "")}${m.dns || m.ip ? ` · ${esc(m.ip || "")}` : ""}</small>
      ${gpuLine(m.name)}
      ${!me ? `
        <div class="pm-actions">
          ${borrowedByMe ? `
            <button type="button" class="btn small primary" data-pm-act="studio" data-url="${esc(m.url)}">🎨 Mở khung Prompt vẽ</button>
            <button type="button" class="btn small" data-pm-act="borrow" data-url="${esc(m.url)}">⏱️ Gia hạn</button>
            <button type="button" class="btn small danger" data-pm-act="release" data-url="${esc(m.url)}">Trả máy</button>
          ` : `
            <button type="button" class="btn small ${m.lend === false ? "" : "primary"}" data-pm-act="borrow" data-url="${esc(m.url)}">⚡ Mượn máy</button>
          `}
        </div>
      ` : ""}
    </div>
  </div>`;
}

function drawDropdown() {
  const p = $("#mach-panel");
  if (!p) return;
  const r = seen;
  const meName = r?.me?.name || "";
  p.innerHTML = `<div class="pm-head">
      <b>Máy đang online</b>
      <div class="row" style="gap:6px">
        ${leases.length ? `<button class="btn small ok" id="mach-open-dock" type="button">🎨 Khung vẽ (${leases.length})</button>` : ""}
        <button class="btn small" id="mach-again" type="button">Tìm lại</button>
      </div>
    </div>`
    + (r ? row(r.me, true, meName) + (r.note ? `<p class="muted pm-note">${esc(r.note)}</p>`
      : (r.machines || []).map((m) => row(m, false, meName)).join("") || '<p class="muted pm-note">Không thấy máy nào khác đang bật.</p>')
      : '<p class="muted pm-note">Đang tìm…</p>');

  $("#mach-again", p).onclick = (e) => { e.stopPropagation(); loadMachines(true); };
  if ($("#mach-open-dock", p)) {
    $("#mach-open-dock", p).onclick = (e) => {
      e.stopPropagation();
      p.hidden = true;
      openPeerStudioDock();
    };
  }
  $$("[data-pm-act]", p).forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const act = btn.dataset.pmAct;
      const url = btn.dataset.url;
      const mach = (r?.machines || []).find((x) => x.url === url);
      if (!mach) return;
      if (act === "borrow") {
        p.hidden = true;
        openBorrowDialog(mach);
      } else if (act === "studio") {
        p.hidden = true;
        openPeerStudioDock(mach.url);
      } else if (act === "release") {
        releaseMachine(mach.url, mach.name);
      }
    };
  });
}

/* ---- Modal chọn thời gian mượn máy (mấy tiếng) ---- */
export function openBorrowDialog(mach) {
  $("#borrow-backdrop")?.remove();
  const b = board.find((x) => x.name === mach.name);
  const g = b?.stats?.gpus?.[0];
  const gpuTxt = g ? `${String(g.name || "").replace(/^NVIDIA (GeForce )?/, "")} (${g.mem_total_gb || "?"} GB)` : (mach.gpu || "GPU máy phụ");
  const curLease = findLeaseOf(mach);
  const presetHours = [1, 2, 4, 6, 12, 24];
  let chosenHours = curLease ? Math.max(1, Math.round(curLease.hours || 2)) : 2;

  const backdrop = document.createElement("div");
  backdrop.id = "borrow-backdrop";
  backdrop.className = "cmd-backdrop";
  backdrop.innerHTML = `
    <div class="cmd-box" style="max-width:480px;padding:18px">
      <div class="between" style="margin-bottom:10px">
        <div>
          <h2 style="font-size:16.5px;margin:0">⚡ ${curLease ? "Gia hạn mượn máy" : "Mượn máy GPU"} · ${esc(mach.name)}</h2>
          <div class="tiny" style="margin-top:3px">${esc(gpuTxt)} · ${esc(mach.ip || mach.host || "")}</div>
        </div>
        <button type="button" class="btn small ghost" id="br-close">✕</button>
      </div>

      ${mach.lend === false ? `<div class="card" style="background:var(--warn-soft);border-color:rgba(245,158,11,.45);padding:9px 12px;margin-bottom:12px;font-size:12.5px">⚠️ Máy này đang tắt mục "Cho máy khác mượn card". Bạn vẫn có thể bấm thử nếu vừa mới bật lại trên máy kia.</div>` : ""}
      ${mach.working ? `<div class="card" style="background:var(--warn-soft);border-color:rgba(245,158,11,.45);padding:9px 12px;margin-bottom:12px;font-size:12.5px">⚠️ Máy kia đang chạy video riêng của nó nên có thể từ chối cho tới khi xong.</div>` : ""}

      <label class="lbl" style="margin-bottom:8px">Bạn muốn mượn máy trong mấy tiếng?</label>
      <div class="hour-grid" id="br-presets">
        ${presetHours.map((h) => `<button type="button" class="hour-pill ${h === chosenHours ? "active" : ""}" data-h="${h}">
          <b>${h} tiếng</b>
          <span>${h === 1 ? "Nhanh gọn" : h <= 4 ? "Phiên vẽ chuẩn" : h <= 12 ? "Làm cả buổi" : "Cả ngày"}</span>
        </button>`).join("")}
      </div>

      <div class="row" style="margin-top:12px;gap:10px">
        <label class="tiny" for="br-custom" style="white-space:nowrap">Hoặc nhập số tiếng:</label>
        <input id="br-custom" type="number" min="0.5" max="24" step="0.5" value="${chosenHours}" style="width:96px">
        <span class="tiny">tiếng (tối đa 24h, tự động giữ phiên & bật ComfyUI)</span>
      </div>

      <div class="card" style="background:var(--surface-2);padding:10px 12px;margin-top:14px;font-size:12px;color:var(--text-2)">
        ✨ Khi mượn thành công, màn hình <b>Prompt Studio</b> sẽ xuất hiện ngay ở cạnh dưới cùng để bạn chọn <b>Model</b>, <b>Kiểu Prompt</b>, <b>Tỷ lệ ảnh</b> rồi bấm gửi sang <b>${esc(mach.name)}</b> vẽ và nhận ảnh trả về trực tiếp.
      </div>

      <div class="between" style="margin-top:16px">
        <button type="button" class="btn" id="br-cancel">Huỷ</button>
        <button type="button" class="btn primary" id="br-confirm">🚀 Xác nhận mượn máy</button>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const close = () => backdrop.remove();
  backdrop.onclick = (e) => { if (e.target === backdrop) close(); };
  $("#br-close", backdrop).onclick = close;
  $("#br-cancel", backdrop).onclick = close;

  const inp = $("#br-custom", backdrop);
  $$("[data-h]", backdrop).forEach((b) => {
    b.onclick = () => {
      chosenHours = Number(b.dataset.h);
      inp.value = String(chosenHours);
      $$("[data-h]", backdrop).forEach((x) => x.classList.toggle("active", x === b));
    };
  });
  inp.oninput = () => {
    const v = Number(inp.value || 0);
    if (v > 0) chosenHours = v;
    $$("[data-h]", backdrop).forEach((x) => x.classList.toggle("active", Number(x.dataset.h) === v));
  };

  $("#br-confirm", backdrop).onclick = async () => {
    const hrs = Math.max(0.25, Math.min(24, Number(inp.value || chosenHours || 2)));
    const btn = $("#br-confirm", backdrop);
    btn.disabled = true;
    btn.textContent = "Đang xin mượn máy…";
    const r = await runAction(async () => {
      return api("/api/studio/peers/borrow", "POST", { url: mach.url, name: mach.name, hours: hrs });
    });
    if (!r) {
      btn.disabled = false;
      btn.textContent = "🚀 Xác nhận mượn máy";
      return;
    }
    leases = r.leases || [];
    close();
    toast(`Đã mượn ${mach.name} trong ${hrs} tiếng! Khung Prompt vẽ ảnh đã sẵn sàng bên dưới.`, "ok", 4500);
    updateTopButton();
    openPeerStudioDock(mach.url);
    loadMachines(false);
  };
}

async function releaseMachine(url, name = "") {
  await runAction(async () => {
    const r = await api("/api/studio/peers/release", "POST", { url, name });
    leases = r.leases || [];
    if (dockState.selectedPeerUrl === url) {
      dockState.selectedPeerUrl = leases[0]?.url || "";
    }
    updateTopButton();
    renderPeerDock();
    drawDropdown();
  }, `Đã trả máy ${name || "đang mượn"}.`);
}

/* ---- Bottom Borrowed-GPU Prompt Studio Dock (#peer-studio-dock) ---- */
export async function openPeerStudioDock(peerUrl = "") {
  if (peerUrl) dockState.selectedPeerUrl = peerUrl;
  dockState.collapsed = false;
  localStorage.setItem("vf_peer_dock_collapsed", "0");
  await ensureCatalogAndModels(dockState.selectedPeerUrl || leases[0]?.url || "");
  renderPeerDock();
  setTimeout(() => $("#ps-prompt")?.focus(), 60);
}

async function ensureCatalogAndModels(peerUrl = "") {
  if (!catalog.workflows.length) {
    try {
      const cat = await api("/api/studio/peers/catalog");
      catalog = {
        workflows: cat.workflows || [],
        styles: cat.styles || [],
        aspects: cat.aspects || [],
      };
      if (cat.leases) leases = cat.leases;
    } catch {}
  }
  const targetUrl = peerUrl || dockState.selectedPeerUrl || leases[0]?.url || "";
  if (targetUrl) {
    try {
      const m = await api(`/api/studio/peers/models?url=${encodeURIComponent(targetUrl)}`);
      dockState.modelsByPeer[targetUrl] = m;
      if (!dockState.workflow || !m.models?.some((x) => x.id === dockState.workflow)) {
        dockState.workflow = m.recommended || catalog.workflows[0]?.id || "";
      }
    } catch {}
  }
  try {
    const d = await api("/api/studio/peers/draws?limit=24");
    draws = d.draws || [];
  } catch {}
}

function activeChannelFromHash() {
  const m = (location.hash || "").match(/^#\/c\/(\d+)/);
  if (m) return Number(m[1]);
  return myChannels()[0]?.id || 0;
}

function captureDockInputs(dock) {
  if (!dock) return;
  const pr = $("#ps-prompt", dock);
  if (pr) dockState.promptDraft = pr.value;
  const ng = $("#ps-neg", dock);
  if (ng) dockState.negative = ng.value;
  const st = $("#ps-steps", dock);
  if (st) dockState.steps = Number(st.value || 0);
  const sd = $("#ps-seed", dock);
  if (sd) dockState.seed = Number(sd.value || 0);
}

function renderDrawsStrip(host) {
  if (!host) return;
  if (!draws.length) {
    host.innerHTML = '<div class="ps-empty-draws">Chưa có ảnh nào trong phiên này — chọn Model, kiểu Prompt rồi bấm <b>Gửi sang máy mượn vẽ</b> để nhận ảnh trả về tại đây.</div>';
    return;
  }
  host.innerHTML = draws.map((d) => {
    if (d.status === "running") {
      return `<div class="ps-draw-card running" data-did="${esc(d.id)}">
        <div class="ps-draw-spin">
          <div class="ps-pulse"></div>
          <b>Đang vẽ… ${Math.round(d.elapsed || 0)}s</b>
          <span class="tiny">${esc(d.peer_name)} · ${esc(d.model_label)}</span>
        </div>
        <div class="ps-draw-foot">
          <span class="ps-draw-p" title="${esc(d.prompt)}">${esc(d.prompt)}</span>
        </div>
      </div>`;
    }
    if (d.status === "error") {
      return `<div class="ps-draw-card err" data-did="${esc(d.id)}">
        <div class="ps-draw-err" title="${esc(d.error)}">
          <b>⚠️ Lỗi vẽ trên ${esc(d.peer_name)}</b>
          <span>${esc(String(d.error || "").slice(0, 110))}</span>
        </div>
        <div class="ps-draw-foot between">
          <button type="button" class="btn small" data-reuse="${esc(d.id)}">🔁 Thử lại</button>
          <button type="button" class="btn small ghost" data-del-draw="${esc(d.id)}">✕</button>
        </div>
      </div>`;
    }
    return `<div class="ps-draw-card done" data-did="${esc(d.id)}">
      <div class="ps-draw-thumb-wrap" data-preview="${esc(d.id)}" title="Bấm để phóng to / tải về / đặt cho kênh">
        <img src="${esc(d.image_url)}" alt="${esc(d.prompt)}" loading="lazy">
        <span class="ps-draw-tag">${d.width}×${d.height} · ${Math.round(d.elapsed || 0)}s</span>
      </div>
      <div class="ps-draw-foot between">
        <span class="ps-draw-p" title="${esc(d.prompt)}">${esc(d.prompt)}</span>
        <div class="row" style="gap:3px;flex:0 0 auto">
          <a class="btn small ghost" style="padding:2px 6px" href="${esc(d.image_url)}?dl=1" download title="Tải ảnh về">⬇️</a>
          <button type="button" class="btn small ghost" style="padding:2px 6px" data-reuse="${esc(d.id)}" title="Dùng lại prompt này">🔁</button>
          <button type="button" class="btn small ghost" style="padding:2px 6px" data-del-draw="${esc(d.id)}" title="Xoá">✕</button>
        </div>
      </div>
    </div>`;
  }).join("");

  $$("[data-preview]", host).forEach((el) => {
    el.onclick = () => {
      const item = draws.find((x) => x.id === el.dataset.preview);
      if (item) openDrawLightbox(item);
    };
  });
  $$("[data-reuse]", host).forEach((btn) => {
    btn.onclick = () => {
      const item = draws.find((x) => x.id === btn.dataset.reuse);
      if (!item) return;
      dockState.promptDraft = item.prompt || "";
      if (item.workflow) dockState.workflow = item.workflow;
      if (item.style) dockState.style = item.style;
      renderPeerDock();
      $("#ps-prompt")?.focus();
      toast("Đã nạp lại Prompt & Model vào ô nhập.", "info", 2200);
    };
  });
  $$("[data-del-draw]", host).forEach((btn) => {
    btn.onclick = async () => {
      await api(`/api/studio/peers/draws/${btn.dataset.delDraw}`, "DELETE").catch(() => {});
      draws = draws.filter((x) => x.id !== btn.dataset.delDraw);
      renderDrawsStrip(host);
    };
  });
}

function openDrawLightbox(d) {
  $("#draw-lb")?.remove();
  const chans = myChannels();
  const curCid = activeChannelFromHash();
  const lb = document.createElement("div");
  lb.id = "draw-lb";
  lb.className = "cmd-backdrop";
  lb.style.paddingTop = "5vh";
  lb.innerHTML = `
    <div class="cmd-box" style="width:min(880px,94vw);max-height:90vh;display:flex;flex-direction:column;padding:16px">
      <div class="between" style="margin-bottom:10px">
        <div>
          <strong>Ảnh vẽ từ máy mượn ${esc(d.peer_name)}</strong>
          <span class="badge ok" style="margin-left:6px">${esc(d.model_label)} · ${d.width}×${d.height} · Seed ${d.seed}</span>
        </div>
        <button type="button" class="btn small ghost" id="lb-close">✕ Đóng</button>
      </div>
      <div style="flex:1;min-height:0;overflow:auto;background:var(--bg);border-radius:8px;border:1px solid var(--border);display:grid;place-items:center;padding:8px">
        <img src="${esc(d.image_url)}" alt="" style="max-width:100%;max-height:56vh;object-fit:contain;border-radius:6px">
      </div>
      <div class="tiny" style="margin-top:8px;user-select:all"><b>Prompt:</b> ${esc(d.final_prompt || d.prompt)}</div>
      <div class="between" style="margin-top:12px;flex-wrap:wrap;gap:8px">
        <div class="row" style="gap:6px">
          <a class="btn primary small" href="${esc(d.image_url)}?dl=1" download>⬇️ Tải ảnh PNG gốc</a>
          <button type="button" class="btn small" id="lb-copy-p">📋 Copy Prompt</button>
        </div>
        ${chans.length ? `
          <div class="row" style="gap:6px">
            <select id="lb-cid" style="width:auto;padding:5px 8px;font-size:12px">
              ${chans.map((c) => `<option value="${c.id}" ${c.id === curCid ? "selected" : ""}>Kênh: ${esc(c.name)}</option>`).join("")}
            </select>
            <select id="lb-pid" style="width:auto;padding:5px 8px;font-size:12px">
              <option value="all">Mọi nền tảng</option>
              <option value="youtube">YouTube</option>
              <option value="facebook">Facebook Page</option>
              <option value="instagram">Instagram</option>
              <option value="tiktok">TikTok</option>
              <option value="spotify">Spotify</option>
              <option value="apple_music">Apple Podcasts</option>
              <option value="x">X (Twitter)</option>
            </select>
            <button type="button" class="btn small ok" data-apply-kind="cover">🖼️ Đặt làm Ảnh bìa</button>
            <button type="button" class="btn small ok" data-apply-kind="avatar">👤 Đặt làm Avatar</button>
          </div>
        ` : ""}
      </div>
    </div>
  `;
  document.body.appendChild(lb);
  const close = () => lb.remove();
  lb.onclick = (e) => { if (e.target === lb) close(); };
  $("#lb-close", lb).onclick = close;
  $("#lb-copy-p", lb).onclick = async () => {
    try { await navigator.clipboard.writeText(d.final_prompt || d.prompt); toast("Đã copy Prompt!", "ok", 1800); } catch {}
  };
  $$("[data-apply-kind]", lb).forEach((btn) => {
    btn.onclick = () => runAction(async () => {
      const cid = Number($("#lb-cid", lb).value);
      const rawPid = $("#lb-pid", lb).value;
      const pid = rawPid === "all" ? "youtube" : rawPid;
      const fd = new FormData();
      fd.append("kind", btn.dataset.applyKind);
      fd.append("draw_id", d.id);
      fd.append("apply_all", rawPid === "all" ? "1" : "0");
      await api(`/api/studio/channels/${cid}/platforms/${pid}/art/upload`, "POST", fd);
      toast(`Đã đặt làm ${btn.dataset.applyKind === "cover" ? "Ảnh bìa" : "Avatar"} cho kênh!`, "ok");
      window.dispatchEvent(new CustomEvent("vf:brand-updated", { detail: { cid } }));
    });
  });
}

export function renderPeerDock() {
  let dock = $("#peer-studio-dock");
  if (!leases.length) {
    dock?.remove();
    document.body.classList.remove("has-peer-dock", "has-peer-dock-mini");
    return;
  }
  if (!dock) {
    dock = document.createElement("section");
    dock.id = "peer-studio-dock";
    dock.className = "peer-dock";
    document.body.appendChild(dock);
  } else {
    captureDockInputs(dock);
  }

  if (!leases.some((l) => l.url === dockState.selectedPeerUrl)) {
    dockState.selectedPeerUrl = leases[0].url;
  }
  const activeLease = leases.find((l) => l.url === dockState.selectedPeerUrl) || leases[0];
  const runningCount = draws.filter((d) => d.status === "running").length;

  if (dockState.collapsed) {
    document.body.classList.remove("has-peer-dock");
    document.body.classList.add("has-peer-dock-mini");
    dock.className = "peer-dock mini";
    dock.innerHTML = `
      <div class="between" style="width:100%;gap:12px">
        <div class="row" style="gap:10px">
          <span class="pm-dot leased" style="margin:0"></span>
          <strong>Đang mượn ${esc(activeLease.name)}</strong>
          <span class="badge ok">${esc(activeLease.gpu || "GPU")} · còn ${esc(activeLease.remaining_text)}</span>
          ${runningCount ? `<span class="badge info">⏳ Đang vẽ ${runningCount} ảnh…</span>` : `<span class="tiny">Đã vẽ ${draws.filter((x) => x.status === "done").length} ảnh</span>`}
        </div>
        <div class="row" style="gap:6px">
          <button type="button" class="btn small primary" id="ps-expand">🎨 Mở màn Prompt vẽ ảnh ▲</button>
          <button type="button" class="btn small danger" id="ps-mini-rel">Trả máy</button>
        </div>
      </div>
    `;
    $("#ps-expand", dock).onclick = () => openPeerStudioDock(activeLease.url);
    $("#ps-mini-rel", dock).onclick = () => releaseMachine(activeLease.url, activeLease.name);
    return;
  }

  document.body.classList.add("has-peer-dock");
  document.body.classList.remove("has-peer-dock-mini");
  dock.className = "peer-dock";

  const peerModelInfo = dockState.modelsByPeer[activeLease.url];
  const modelList = peerModelInfo?.models?.length ? peerModelInfo.models : (catalog.workflows.length ? catalog.workflows : [
    { id: "z_image_turbo_fp8.json", label: "Z-Image Turbo FP8", ready: true, supports_refs: false },
    { id: "flux3_klein_int8.json", label: "FLUX 3 Klein INT8 (Giữ mặt)", ready: true, supports_refs: true },
    { id: "qwen_image_2_1_turbo.json", label: "Qwen-Image 2.1 Turbo", ready: true, supports_refs: true },
  ]);
  if (!dockState.workflow) dockState.workflow = peerModelInfo?.recommended || modelList[0]?.id || "";
  const styles = [
    ...(catalog.styles.length ? catalog.styles : [
      { id: "raw", label: "Tự do (Giữ nguyên prompt)" },
      { id: "cinematic", label: "Điện ảnh thực tế (Cinematic)" },
      { id: "3d_pixar", label: "Hoạt hình 3D ấm áp" },
      { id: "anime", label: "Anime / Ghibli sắc nét" },
      { id: "youtube_banner", label: "Ảnh bìa / Poster Kênh" },
      { id: "avatar_logo", label: "Avatar / Biểu tượng Kênh" },
    ]),
    { id: "channel", label: "📺 Theo phong cách Kênh đang mở" },
  ];
  const aspects = catalog.aspects.length ? catalog.aspects : [
    { id: "16:9", label: "16:9 Ngang · Video / Ảnh bìa (1344×768)" },
    { id: "9:16", label: "9:16 Dọc · Shorts / Reels (768×1344)" },
    { id: "1:1", label: "1:1 Vuông · Avatar / Post (1024×1024)" },
  ];
  const curModelObj = modelList.find((m) => m.id === dockState.workflow);

  dock.innerHTML = `
    <div class="ps-head">
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <span class="pm-dot leased" style="margin:0"></span>
        <strong style="font-size:13.5px">🎨 Prompt Studio · Máy mượn:</strong>
        <select id="ps-peer-sel" style="width:auto;padding:4px 10px;font-weight:650">
          ${leases.map((l) => `<option value="${esc(l.url)}" ${l.url === activeLease.url ? "selected" : ""}>${esc(l.name)} (${esc(l.gpu || "GPU")} · còn ${esc(l.remaining_text)})</option>`).join("")}
        </select>
        <span class="badge ${peerModelInfo?.comfy_up === false ? "warn" : "ok"}">
          ${peerModelInfo?.comfy_up === false ? "⏳ ComfyUI đang bật…" : `✓ ComfyUI sẵn sàng${activeLease.gpu_temp != null ? ` · ${Math.round(activeLease.gpu_temp)}°C` : ""}${activeLease.vram_total_gb ? ` · VRAM ${activeLease.vram_used_gb ?? 0}/${activeLease.vram_total_gb} GB` : ""}`}
        </span>
      </div>
      <div class="row" style="gap:6px">
        <button type="button" class="btn small" id="ps-extend" title="Mượn thêm giờ">⏱️ Gia hạn</button>
        <button type="button" class="btn small" id="ps-toggle-gal">${dockState.showGallery ? "Ẩn khay ảnh" : `Hiện ảnh (${draws.length})`}</button>
        <button type="button" class="btn small danger" id="ps-release">Trả máy</button>
        <button type="button" class="btn small ghost" id="ps-collapse" title="Thu gọn xuống thanh đáy">Thu gọn ▼</button>
      </div>
    </div>

    <div class="ps-controls">
      <div>
        <label class="lbl">Model vẽ trên máy mượn</label>
        <select id="ps-model">
          ${modelList.map((m) => `<option value="${esc(m.id)}" ${m.id === dockState.workflow ? "selected" : ""}>${m.ready ? "✓ " : (peerModelInfo?.comfy_up ? "○ " : "")}${esc(m.label)}${m.supports_refs ? " · hỗ trợ ảnh mẫu" : ""}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="lbl">Kiểu Prompt / Phong cách</label>
        <select id="ps-style">
          ${styles.map((s) => `<option value="${esc(s.id)}" ${s.id === dockState.style ? "selected" : ""}>${esc(s.label)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="lbl">Tỷ lệ / Khung hình</label>
        <select id="ps-aspect">
          ${aspects.map((a) => `<option value="${esc(a.id)}" ${a.id === dockState.aspect ? "selected" : ""}>${esc(a.label)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="lbl">Số ảnh</label>
        <select id="ps-count">
          ${[1, 2, 3, 4].map((n) => `<option value="${n}" ${n === dockState.count ? "selected" : ""}>${n} ảnh</option>`).join("")}
        </select>
      </div>
      <div style="display:flex;align-items:flex-end">
        <button type="button" class="btn ${dockState.showAdv ? "primary" : ""}" id="ps-adv-btn" style="width:100%">⚙️ Nâng cao${dockState.refDataUrl ? " (1 mẫu)" : ""}</button>
      </div>
    </div>

    ${dockState.showAdv ? `
      <div class="ps-adv-row">
        <div style="flex:2;min-width:200px">
          <label class="lbl">Negative Prompt (Tránh vẽ)</label>
          <input id="ps-neg" value="${esc(dockState.negative)}" placeholder="Vd: blurry, text, watermark, bad hands…">
        </div>
        <div style="width:110px">
          <label class="lbl">Steps (0=mặc định)</label>
          <input id="ps-steps" type="number" min="0" max="80" value="${dockState.steps}">
        </div>
        <div style="width:135px">
          <label class="lbl">Seed (0=ngẫu nhiên)</label>
          <input id="ps-seed" type="number" min="0" value="${dockState.seed}">
        </div>
        <div style="flex:1;min-width:190px">
          <label class="lbl">Ảnh mẫu tham chiếu ${curModelObj?.supports_refs === false ? '<span style="color:var(--warn)">(chọn FLUX/Qwen)</span>' : ""}</label>
          <div class="row" style="gap:6px">
            <label class="btn small" style="cursor:pointer;flex:1;justify-content:center">
              📎 ${esc(dockState.refName || "Chọn ảnh mẫu…")}
              <input type="file" id="ps-ref-file" accept="image/*" hidden>
            </label>
            ${dockState.refDataUrl ? '<button type="button" class="btn small ghost" id="ps-clear-ref">✕</button>' : ""}
          </div>
        </div>
      </div>
    ` : ""}

    <div class="ps-prompt-bar">
      <textarea id="ps-prompt" rows="2" placeholder="Nhập mô tả ảnh muốn vẽ (tiếng Việt hoặc tiếng Anh)… Nhấn Ctrl + Enter để gửi sang ${esc(activeLease.name)} vẽ ngay">${esc(dockState.promptDraft)}</textarea>
      <div class="ps-prompt-btns">
        <button type="button" class="btn small" id="ps-ai-opt" title="Dùng AI biến ý tưởng tiếng Việt ngắn thành Prompt tiếng Anh chi tiết">✨ AI tối ưu Prompt</button>
        <button type="button" class="btn primary" id="ps-send">🚀 Gửi sang máy mượn vẽ</button>
      </div>
    </div>

    ${dockState.showGallery ? `<div class="ps-draws" id="ps-draws"></div>` : ""}
  `;

  if (dockState.showGallery) renderDrawsStrip($("#ps-draws", dock));

  $("#ps-peer-sel", dock).onchange = async (e) => {
    captureDockInputs(dock);
    dockState.selectedPeerUrl = e.target.value;
    await ensureCatalogAndModels(dockState.selectedPeerUrl);
    renderPeerDock();
  };
  $("#ps-model", dock).onchange = (e) => { dockState.workflow = e.target.value; };
  $("#ps-style", dock).onchange = (e) => { dockState.style = e.target.value; };
  $("#ps-aspect", dock).onchange = (e) => { dockState.aspect = e.target.value; };
  $("#ps-count", dock).onchange = (e) => { dockState.count = Number(e.target.value || 1); };
  $("#ps-adv-btn", dock).onclick = () => {
    captureDockInputs(dock);
    dockState.showAdv = !dockState.showAdv;
    renderPeerDock();
  };
  $("#ps-toggle-gal", dock).onclick = () => {
    captureDockInputs(dock);
    dockState.showGallery = !dockState.showGallery;
    renderPeerDock();
  };
  $("#ps-collapse", dock).onclick = () => {
    captureDockInputs(dock);
    dockState.collapsed = true;
    localStorage.setItem("vf_peer_dock_collapsed", "1");
    renderPeerDock();
  };
  $("#ps-extend", dock).onclick = () => {
    const mach = (seen?.machines || []).find((m) => m.url === activeLease.url) || activeLease;
    openBorrowDialog(mach);
  };
  $("#ps-release", dock).onclick = () => releaseMachine(activeLease.url, activeLease.name);

  if ($("#ps-ref-file", dock)) {
    $("#ps-ref-file", dock).onchange = (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => {
        captureDockInputs(dock);
        dockState.refDataUrl = String(reader.result || "");
        dockState.refName = f.name.slice(0, 20);
        renderPeerDock();
      };
      reader.readAsDataURL(f);
    };
  }
  if ($("#ps-clear-ref", dock)) {
    $("#ps-clear-ref", dock).onclick = () => {
      captureDockInputs(dock);
      dockState.refDataUrl = "";
      dockState.refName = "";
      renderPeerDock();
    };
  }

  $("#ps-ai-opt", dock).onclick = async () => {
    const ta = $("#ps-prompt", dock);
    const val = ta.value.trim();
    if (!val) return toast("Hãy nhập vài từ mô tả ý tưởng trước khi bấm AI tối ưu.", "info");
    const btn = $("#ps-ai-opt", dock);
    btn.disabled = true;
    btn.textContent = "⏳ AI đang viết…";
    const r = await runAction(() => api("/api/studio/peers/enhance-prompt", "POST", {
      prompt: val,
      style: dockState.style,
      cid: activeChannelFromHash(),
    }));
    btn.disabled = false;
    btn.textContent = "✨ AI tối ưu Prompt";
    if (r?.prompt) {
      ta.value = r.prompt;
      dockState.promptDraft = r.prompt;
      toast("Đã tối ưu Prompt chi tiết!", "ok", 2200);
    }
  };

  const sendDraw = async () => {
    captureDockInputs(dock);
    const prompt = dockState.promptDraft.trim();
    if (!prompt) return toast("Hãy nhập nội dung Prompt trước khi gửi vẽ.", "err");
    const btn = $("#ps-send", dock);
    btn.disabled = true;
    btn.textContent = "Đang gửi sang máy mượn…";
    const r = await runAction(() => api("/api/studio/peers/draw", "POST", {
      peer_url: activeLease.url,
      workflow: dockState.workflow,
      style: dockState.style,
      aspect: dockState.aspect,
      count: dockState.count,
      prompt,
      negative_prompt: dockState.negative,
      steps: dockState.steps,
      seed: dockState.seed,
      ref_data_url: dockState.refDataUrl,
      cid: activeChannelFromHash(),
    }));
    btn.disabled = false;
    btn.textContent = "🚀 Gửi sang máy mượn vẽ";
    if (r?.draws) {
      draws = r.draws;
      dockState.showGallery = true;
      renderPeerDock();
      startFastDrawPoll();
      toast(`Đã gửi lệnh vẽ sang ${activeLease.name}! Ảnh sẽ hiện ngay bên dưới khi xong.`, "ok", 3200);
    }
  };

  $("#ps-send", dock).onclick = sendDraw;
  $("#ps-prompt", dock).onkeydown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      sendDraw();
    }
  };
}

function startFastDrawPoll() {
  if (pollTimer) return;
  pollTimer = setInterval(async () => {
    if (document.hidden || !leases.length) return;
    try {
      const [dRes, lRes] = await Promise.all([
        api("/api/studio/peers/draws?limit=24"),
        api("/api/studio/peers/leases"),
      ]);
      const hadRunning = draws.some((x) => x.status === "running");
      draws = dRes.draws || [];
      leases = lRes.leases || [];
      const stillRunning = draws.some((x) => x.status === "running");
      if ($("#ps-draws") && !dockState.collapsed) {
        renderDrawsStrip($("#ps-draws"));
      } else if (dockState.collapsed && $("#peer-studio-dock")) {
        renderPeerDock();
      }
      if (hadRunning && !stillRunning) {
        const latest = draws[0];
        if (latest?.status === "done") toast(`✨ Máy ${latest.peer_name} đã vẽ xong ảnh và trả về!`, "ok", 3800);
        else if (latest?.status === "error") toast(`Lỗi vẽ trên ${latest.peer_name}: ${latest.error}`, "err", 5000);
      }
      if (!stillRunning) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    } catch {}
  }, 2500);
}

function updateTopButton() {
  const n = seen ? (seen.machines || []).length + 1 : 0;
  const btn = $("#mach-btn");
  if (!btn) return;
  const leaseTag = leases.length ? ` <span class="badge ok" style="padding:1px 6px;font-size:10.5px">Mượn ${leases.length}</span>` : "";
  btn.innerHTML = `🖥️ <span class="mach-lbl">Máy online</span>${n ? ` <span class="kbd">${n}</span>` : ""}${leaseTag}`;
}

async function loadMachines(fresh) {
  if (fresh && seen) {
    seen = { ...seen, machines: [], note: "" };
    drawDropdown();
    const hd = $("#mach-panel .pm-head b");
    if (hd) hd.textContent = "Đang tìm lại…";
  }
  try {
    const [pRes, bRes, lRes] = await Promise.all([
      api("/api/peers" + (fresh ? "?fresh=1" : "")).catch(() => null),
      api("/api/peers/board").catch(() => ({ machines: [] })),
      api("/api/studio/peers/leases").catch(() => ({ leases: [] })),
    ]);
    if (pRes) seen = pRes;
    board = bRes?.machines || [];
    leases = lRes?.leases || [];
  } catch {}

  updateTopButton();
  const panel = $("#mach-panel");
  if (panel && !panel.hidden) drawDropdown();

  if (leases.length) {
    const activeUrl = dockState.selectedPeerUrl || leases[0].url;
    if (!dockState.modelsByPeer[activeUrl]) {
      await ensureCatalogAndModels(activeUrl);
    }
    if (!$("#peer-studio-dock")) {
      renderPeerDock();
    } else if (dockState.collapsed) {
      renderPeerDock();
    }
    if (draws.some((x) => x.status === "running")) startFastDrawPoll();
  } else if ($("#peer-studio-dock")) {
    renderPeerDock();
  }
}

export function initMachines() {
  const bar = $(".topbar");
  if (!bar || $("#mach-btn")) return;
  const wrap = document.createElement("div");
  wrap.className = "mach-wrap";
  wrap.innerHTML = '<button class="cmd-trigger" id="mach-btn" type="button" aria-haspopup="true" aria-expanded="false" title="Máy của bạn đang bật & Mượn GPU (Tailscale)">🖥️ <span class="mach-lbl">Máy online</span></button><div class="mach-panel" id="mach-panel" hidden></div>';
  bar.insertBefore(wrap, $("#cmd-trigger"));
  const panel = $("#mach-panel");
  $("#mach-btn").onclick = (e) => {
    e.stopPropagation();
    const open = panel.hidden;
    panel.hidden = !open;
    $("#mach-btn").setAttribute("aria-expanded", String(open));
    if (open) { drawDropdown(); loadMachines(false); }
  };
  panel.onclick = (e) => e.stopPropagation();
  document.addEventListener("click", () => {
    if (!panel.hidden) {
      panel.hidden = true;
      $("#mach-btn").setAttribute("aria-expanded", "false");
    }
  });
  loadMachines(false);
  setInterval(() => { if (!document.hidden) loadMachines(false); }, 30000);
}
