/* ==========================================================================
   VFLegacyPlus — Studio v2 Feature Pack & Multi-Source Image Studio for Legacy UI
   Integrates:
   1. Peer GPU Borrowing by the hour (1h-24h) + Topbar & Machine Board controls
   2. Docked Multi-Source Prompt Studio (Borrowed Peer, Manual Google Flow + Ctrl+V,
      Hugging Face Token [FLUX 3 Klein ZeroGPU / schnell / dev], Rented GPU, Local, APIs)
   3. 7-Network Multi-Platform Branding (Cover, Avatar, AI Suggest, Upload, Sync)
      inside Channel Tổng quan & Xưởng (no extra sidebar tabs)
   4. Country SVG Flags, Vietnamese Channel Name (name_vi), Opportunity Score (S/A/B/C)
   5. Queue Kanban 4-Column View + Batch Image Runner (Picbatch)
   6. Smart Douyin/Bilibili Source Recommender
   7. Multilingual Video Clone + Google Flow Chrome Extension Bridge & Flow Wait Resume
   ========================================================================== */
"use strict";

(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const callApi = (path, method = "GET", body) => window.api(path, method, body);
  const notify = (msg, ms = 4000, err = false) => (window.toast ? window.toast(msg, ms, err) : alert(msg));

  // ------------------------------------------------------------------ 1. Brand Icons & Country Flags
  const PLAT_SVGS = {
    youtube: '<svg viewBox="0 0 24 24" fill="#FF0033"><path d="M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.5 12 3.5 12 3.5s-7.5 0-9.4.6A3 3 0 0 0 .5 6.2 31.4 31.4 0 0 0 0 12a31.4 31.4 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.6 9.4.6 9.4.6s7.5 0 9.4-.6a3 3 0 0 0 2.1-2.1A31.4 31.4 0 0 0 24 12a31.4 31.4 0 0 0-.5-5.8ZM9.6 15.6V8.4l6.3 3.6-6.3 3.6Z"/></svg>',
    facebook: '<svg viewBox="0 0 24 24" fill="#1877F2"><path d="M24 12a12 12 0 1 0-13.9 11.9v-8.4H7.1V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.3l-.5 3.5h-2.8v8.4A12 12 0 0 0 24 12Z"/></svg>',
    tiktok: '<svg viewBox="0 0 24 24" fill="#25F4EE"><path d="M19.6 6.7a4.8 4.8 0 0 1-3-1.9 4.8 4.8 0 0 1-.8-2.8h-3.2v13.2a2.7 2.7 0 1 1-1.9-2.6V9.3a6 6 0 1 0 5.1 5.9V8.8a8 8 0 0 0 4.6 1.5V7.1c-.3 0-.6-.2-.8-.4Z"/></svg>',
    spotify: '<svg viewBox="0 0 24 24" fill="#1ED760"><path d="M12 0a12 12 0 1 0 0 24 12 12 0 0 0 0-24Zm5.5 17.3a.7.7 0 0 1-1 .2c-2.8-1.7-6.3-2.1-10.4-1.1a.7.7 0 1 1-.3-1.5c4.5-1 8.4-.6 11.5 1.3.3.2.4.7.2 1.1Zm1.5-3.3a.9.9 0 0 1-1.3.3c-3.2-2-8.1-2.5-11.9-1.4a.9.9 0 0 1-.5-1.7c4.3-1.3 9.7-.7 13.4 1.6.4.2.5.8.3 1.2Zm.1-3.4C15.3 8.3 8.9 8.1 5.3 9.2a1.1 1.1 0 1 1-.6-2.1c4.2-1.3 11.3-1 15.7 1.6a1.1 1.1 0 0 1-1.3 1.9Z"/></svg>',
    apple_music: '<svg viewBox="0 0 24 24" fill="#FA2D48"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm4.3 13.8a1.9 1.9 0 0 1-2 1.8 1.7 1.7 0 0 1-1.8-1.6c0-1 .8-1.6 2-1.8l1-.2v-3.8L10.7 11v4.9a1.9 1.9 0 0 1-2 1.9 1.7 1.7 0 0 1-1.8-1.6c0-1 .8-1.6 2-1.8l.9-.2V8.9c0-.5.3-.9.8-1l5-1c.5-.1.7.2.7.7v8.2Z"/></svg>',
    instagram: '<svg viewBox="0 0 24 24" fill="#E1306C"><path d="M12 2.2c3.2 0 3.6 0 4.9.1 1.2.1 1.8.2 2.2.4.6.2 1 .5 1.4.9.4.4.7.8.9 1.4.2.4.4 1.1.4 2.2.1 1.3.1 1.6.1 4.8s0 3.6-.1 4.9c-.1 1.2-.2 1.8-.4 2.2-.2.6-.5 1-.9 1.4-.4.4-.8.7-1.4.9-.4.2-1.1.4-2.2.4-1.3.1-1.6.1-4.9.1s-3.6 0-4.9-.1c-1.2-.1-1.8-.2-2.2-.4a3.9 3.9 0 0 1-2.3-2.3c-.2-.4-.4-1.1-.4-2.2-.1-1.3-.1-1.6-.1-4.9s0-3.6.1-4.9c.1-1.2.2-1.8.4-2.2.2-.6.5-1 .9-1.4.4-.4.8-.7 1.4-.9.4-.2 1.1-.4 2.2-.4 1.3-.1 1.6-.1 4.9-.1ZM12 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12Zm0 9.9a3.9 3.9 0 1 1 0-7.8 3.9 3.9 0 0 1 0 7.8Zm6.4-10.2a1.4 1.4 0 1 0 0 2.8 1.4 1.4 0 0 0 0-2.8Z"/></svg>',
    x: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M18.2 2.25h3.3l-7.2 8.26 8.5 11.24h-6.6l-5.2-6.82-6 6.82H1.7l7.7-8.84L1.25 2.25H8l4.7 6.23 5.5-6.23Zm-1.1 17.52h1.8L7.1 4.13H5.1l12 15.64Z"/></svg>',
  };

  const PLAT_COVERS = {
    youtube: "linear-gradient(135deg, #3b0a14 0%, #991b1b 55%, #ef4444 100%)",
    facebook: "linear-gradient(135deg, #0c1f4a 0%, #1d4ed8 60%, #3b82f6 100%)",
    tiktok: "linear-gradient(135deg, #090d16 0%, #134e4a 52%, #be123c 100%)",
    spotify: "linear-gradient(135deg, #052e16 0%, #15803d 60%, #22c55e 100%)",
    apple_music: "linear-gradient(135deg, #3b0722 0%, #be123c 60%, #fb7185 100%)",
    instagram: "linear-gradient(135deg, #4a044e 0%, #be185d 52%, #f59e0b 100%)",
    x: "linear-gradient(135deg, #0f172a 0%, #1e293b 60%, #475569 100%)",
  };

  const LANG_TO_COUNTRY = {
    vi: "vn", en: "us", de: "de", ja: "jp", ko: "kr", fr: "fr",
    it: "it", es: "es", pt: "br", pl: "pl", ro: "ro", zh: "cn", th: "th", id: "id",
  };

  const COUNTRIES = [
    ["", "Tự theo ngôn ngữ kênh"],
    ["vn", "Việt Nam (VN)"],
    ["us", "Mỹ / Quốc tế (US)"],
    ["de", "Đức / DACH (DE)"],
    ["jp", "Nhật Bản (JP)"],
    ["kr", "Hàn Quốc (KR)"],
    ["fr", "Pháp / EU (FR)"],
    ["gb", "Anh (GB)"],
    ["it", "Ý (IT)"],
    ["es", "Tây Ban Nha (ES)"],
    ["br", "Brazil (BR)"],
    ["pl", "Ba Lan (PL)"],
    ["ro", "Romania (RO)"],
    ["cn", "Trung Quốc / Hoa ngữ (CN)"],
    ["th", "Thái Lan (TH)"],
    ["id", "Indonesia (ID)"],
  ];

  const FLAG_SVGS = {
    vn: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#da251d"/><polygon points="12,3.2 13.3,7.2 17.5,7.2 14.1,9.7 15.4,13.7 12,11.2 8.6,13.7 9.9,9.7 6.5,7.2 10.7,7.2" fill="#ffff00"/></svg>',
    us: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#b22234"/><path stroke="#fff" stroke-width="1.25" d="M0 2.5h24M0 5h24M0 7.5h24M0 10h24M0 12.5h24M0 15h24"/><rect width="10.5" height="8.8" fill="#3c3b6e"/></svg>',
    gb: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#012169"/><path stroke="#fff" stroke-width="2.6" d="M0 0l24 16M24 0L0 16"/><path stroke="#C8102E" stroke-width="1.4" d="M0 0l24 16M24 0L0 16"/><path stroke="#fff" stroke-width="4.4" d="M12 0v16M0 8h24"/><path stroke="#C8102E" stroke-width="2.6" d="M12 0v16M0 8h24"/></svg>',
    de: '<svg viewBox="0 0 24 16"><rect width="24" height="5.33" fill="#111"/><rect y="5.33" width="24" height="5.33" fill="#dd0000"/><rect y="10.66" width="24" height="5.34" fill="#ffce00"/></svg>',
    jp: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#fff"/><circle cx="12" cy="8" r="4.6" fill="#bc002d"/></svg>',
    kr: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#fff"/><circle cx="12" cy="8" r="4" fill="#cd2e3a"/><path d="M8 8a4 4 0 0 0 8 0 2 2 0 0 0-4 0 2 2 0 0 1-4 0Z" fill="#0047a0"/></svg>',
    fr: '<svg viewBox="0 0 24 16"><rect width="8" height="16" fill="#002395"/><rect x="8" width="8" height="16" fill="#fff"/><rect x="16" width="8" height="16" fill="#ed2939"/></svg>',
    it: '<svg viewBox="0 0 24 16"><rect width="8" height="16" fill="#009246"/><rect x="8" width="8" height="16" fill="#fff"/><rect x="16" width="8" height="16" fill="#ce2b37"/></svg>',
    es: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#aa151b"/><rect y="4" width="24" height="8" fill="#f1bf00"/></svg>',
    br: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#009c3b"/><polygon points="12,2 21.5,8 12,14 2.5,8" fill="#ffdf00"/><circle cx="12" cy="8" r="3.2" fill="#002776"/></svg>',
    pl: '<svg viewBox="0 0 24 16"><rect width="24" height="8" fill="#fff"/><rect y="8" width="24" height="8" fill="#dc143c"/></svg>',
    ro: '<svg viewBox="0 0 24 16"><rect width="8" height="16" fill="#002b7f"/><rect x="8" width="8" height="16" fill="#fcd116"/><rect x="16" width="8" height="16" fill="#ce1126"/></svg>',
    cn: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#de2910"/><polygon points="5,2.5 5.9,5.2 8.7,5.2 6.4,6.8 7.3,9.5 5,7.9 2.7,9.5 3.6,6.8 1.3,5.2 4.1,5.2" fill="#ffde00"/></svg>',
    th: '<svg viewBox="0 0 24 16"><rect width="24" height="16" fill="#a51931"/><rect y="2.6" width="24" height="10.8" fill="#f4f5f8"/><rect y="5.2" width="24" height="5.6" fill="#2d2a4a"/></svg>',
    id: '<svg viewBox="0 0 24 16"><rect width="24" height="8" fill="#ce1126"/><rect y="8" width="24" height="8" fill="#fff"/></svg>',
  };

  function countryCodeOf(ch) {
    const cfg = ch?.config || {};
    const c = String(cfg.country || "").trim().toLowerCase();
    return FLAG_SVGS[c] ? c : (LANG_TO_COUNTRY[cfg.language] || "vn");
  }

  function flagHtml(ch) {
    const code = countryCodeOf(ch);
    const svg = FLAG_SVGS[code];
    return svg ? `<span class="vf-flag" title="Thị trường ${code.toUpperCase()}" aria-hidden="true">${svg}</span>` : "";
  }

  function chanTitleHtml(ch, withFlag = true) {
    if (!ch) return "";
    const vi = String(ch.config?.name_vi || "").trim();
    const sub = vi && vi.toLowerCase() !== String(ch.name || "").trim().toLowerCase()
      ? ` <span class="ch-vi-sub">(${esc(vi)})</span>`
      : "";
    return `${withFlag ? flagHtml(ch) : ""}${esc(ch.name)}${sub}`;
  }

  // ------------------------------------------------------------------ 2. Opportunity Score Cache
  let oppCache = { at: 0, byId: {}, items: [], loading: null };

  async function ensureOpportunities(force = false) {
    if (!force && oppCache.at && Date.now() - oppCache.at < 45000) return oppCache;
    if (oppCache.loading) return oppCache.loading;
    oppCache.loading = callApi("/api/studio/opportunities")
      .then((r) => {
        const items = r?.opportunities || [];
        const byId = {};
        items.forEach((it) => { byId[it.channel_id] = it; });
        oppCache = { at: Date.now(), byId, items, loading: null };
        return oppCache;
      })
      .catch(() => {
        oppCache.loading = null;
        return oppCache;
      });
    return oppCache.loading;
  }

  function oppBadgeHtml(cid) {
    const op = oppCache.byId[cid];
    if (!op) return '<span class="muted">…</span>';
    const tip = [...(op.reasons || []), op.next_action ? `Gợi ý: ${op.next_action}` : ""].filter(Boolean).join(" · ");
    return `<span class="tier-badge tier-${esc(op.tier)}" title="${esc(tip)}">Hạng ${esc(op.tier)} · ${op.score}</span>`;
  }

  // ------------------------------------------------------------------ 3. Google Flow Chrome Extension Push Helper
  async function pushToFlowExtension(payload, openTab = true) {
    try {
      await callApi("/api/ext/active", "POST", payload);
      try {
        await navigator.clipboard.writeText(payload.prompt || "");
      } catch {}
      if (openTab) {
        const flowUrl = payload.flow_url || "https://labs.google/fx/vi/tools/flow";
        window.open(flowUrl, "_blank", "noopener");
      }
      notify("Đã chép Prompt & đẩy sang Chrome Extension Google Flow!", 4500);
    } catch (e) {
      notify("Lỗi đẩy sang Flow Extension: " + e.message, 6000, true);
    }
  }

  // ------------------------------------------------------------------ 4. Peer GPU Borrowing & Docked Multi-Source Prompt Studio
  const studio = {
    catalog: null,
    leases: [],
    draws: [],
    modelsCache: {},
    dockOpen: false,
    dockMin: false,
    source: "",         // "peer:<url>" | "flow_manual" | "api:hf_flux_klein" | "api:hf_flux_schnell" | "api:hf_flux_dev" | "rent" | "local" | "api:<id>"
    workflow: "",
    style: "cinematic",
    aspect: "16:9",
    count: 1,
    prompt: "",
    negative: "",
    steps: 0,
    seed: 0,
    refDataUrl: "",
    refName: "",
    advOpen: false,
    hfBoxOpen: false,
    target: null,       // null | { target: "scene"|"thumbnail"|"portrait"|"brand", label, vid?, idx?, cid?, slug?, pid?, kind? }
    pollTimer: null,
  };

  function fmtLeaseLeft(sec) {
    const s = Math.max(0, Math.round(sec || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${m}p` : `${m} phút`;
  }

  async function refreshLeasesAndCatalog(forceCatalog = false) {
    try {
      if (!studio.catalog || forceCatalog) {
        const c = await callApi("/api/studio/peers/catalog");
        studio.catalog = c;
        studio.leases = c.leases || [];
      } else {
        const r = await callApi("/api/studio/peers/leases");
        studio.leases = r.leases || [];
      }
    } catch {
      return;
    }
    syncTopbarDockBtn();
    if (studio.leases.length && !studio.dockOpen && !sessionStorage.getItem("vf-psd-closed")) {
      studio.dockOpen = true;
      if (!studio.source || (studio.source.startsWith("peer:") && !studio.leases.some((l) => `peer:${l.url}` === studio.source))) {
        studio.source = `peer:${studio.leases[0].url}`;
      }
      renderPromptDock();
    } else if (studio.dockOpen) {
      updateDockLeaseHeader();
    }
  }

  function syncTopbarDockBtn() {
    const btn = document.getElementById("prompt-dock-btn");
    if (!btn) return;
    const n = studio.leases.length;
    btn.innerHTML = (window.icon ? window.icon("palette") : "🎨") + (n ? `<span class="count" aria-hidden="true">${n}</span>` : "");
    btn.title = n
      ? `Khung Prompt vẽ ảnh (${n} máy đang mượn · Flow · HF Token · GPU thuê)`
      : "Khung Prompt vẽ ảnh đa nguồn (Flow · HF Token · Máy mượn · GPU thuê)";
    if (!btn.dataset.bound) {
      btn.dataset.bound = "1";
      btn.onclick = () => togglePromptDock(!studio.dockOpen);
    }
  }

  function availableDrawSources() {
    const S = window.S || { settings: {}, api_providers: {} };
    const list = [];
    for (const l of studio.leases) {
      list.push({
        id: `peer:${l.url}`,
        group: "Máy đang mượn",
        title: `⚡ Máy mượn: ${l.name}`,
        sub: `${l.gpu ? l.gpu + " · " : ""}còn ${fmtLeaseLeft(l.remaining_sec)}`,
      });
    }
    list.push({
      id: "flow_manual",
      group: "Miễn phí 0 credit",
      title: "🌐 Google Flow (Prompt thủ công / Extension)",
      sub: "0 credit · Copy / đẩy sang Chrome Extension & dán ảnh Ctrl+V về ngay",
    });
    const hfSet = !!(S.settings?.hf_token_set || S.settings?.hf_trial_tokens_set || S.settings?.provider_keys_set?.hf_token);
    list.push({
      id: "api:hf_flux_klein",
      group: "Hugging Face (HF Token)",
      title: "🔑 HF Token · FLUX 3 Klein (ZeroGPU)",
      sub: hfSet ? "Đã có HF Token · miễn phí theo quota, giữ mặt & xoay vòng token" : "Cần nhập HF Token (hf_...) · miễn phí theo quota ngày",
    });
    list.push({
      id: "api:hf_flux_schnell",
      group: "Hugging Face (HF Token)",
      title: "🔑 HF Token · FLUX.1 schnell",
      sub: hfSet ? "Đã có HF Token · vẽ nhanh qua HF Inference" : "Cần nhập HF Token (hf_...)",
    });
    list.push({
      id: "api:hf_flux_dev",
      group: "Hugging Face (HF Token)",
      title: "🔑 HF Token · FLUX.1 dev",
      sub: hfSet ? "Đã có HF Token · chất lượng cao qua HF Inference" : "Cần nhập HF Token (hf_...)",
    });
    const rentReady = !!(S.settings?.gpu_vast_key_set || S.settings?.gpu_runpod_key_set || S.settings?.gpu_rent);
    list.push({
      id: "rent",
      group: "GPU thuê & Máy này",
      title: "☁️ GPU thuê theo giờ (Vast.ai / RunPod)",
      sub: rentReady ? "Đã cấu hình khoá thuê GPU" : "Cần nhập API key Vast.ai / RunPod ở Cài đặt",
    });
    list.push({
      id: "local",
      group: "GPU thuê & Máy này",
      title: "💻 ComfyUI trên máy này (Local GPU)",
      sub: S.comfy_installed ? "Chạy trực tiếp trên card máy này" : "Cần bật/cài ComfyUI trên máy này",
    });
    for (const p of S.api_providers?.image || []) {
      if (String(p.id).startsWith("hf_")) continue;
      const hasKey = !p.key || !!S.settings?.provider_keys_set?.[p.key];
      list.push({
        id: `api:${p.id}`,
        group: "API đám mây khác",
        title: `🔌 ${p.label}`,
        sub: `${hasKey ? "Đã có API key" : `Chưa nhập key ${p.key}`}${p.price != null ? ` · $${p.price}/${p.unit || "ảnh"}` : ""}`,
      });
    }
    return list;
  }

  function pickDefaultSource() {
    const srcs = availableDrawSources();
    if (studio.source && srcs.some((s) => s.id === studio.source)) return studio.source;
    if (studio.leases.length) return `peer:${studio.leases[0].url}`;
    const S = window.S || { settings: {} };
    if (S.settings?.hf_token_set || S.settings?.hf_trial_tokens_set) return "api:hf_flux_klein";
    if (S.comfy_installed && S.settings?.machine_mode !== "rent") return "local";
    if (S.settings?.gpu_vast_key_set || S.settings?.gpu_runpod_key_set) return "rent";
    return "flow_manual";
  }

  async function ensureModelsForSource(src) {
    if (!src || (!src.startsWith("peer:") && src !== "local")) return null;
    const url = src.startsWith("peer:") ? src.slice(5) : "";
    const key = url || "_local";
    if (studio.modelsCache[key] && Date.now() - studio.modelsCache[key].at < 30000) {
      return studio.modelsCache[key].data;
    }
    try {
      const data = await callApi(`/api/studio/peers/models${url ? `?url=${encodeURIComponent(url)}` : ""}`);
      studio.modelsCache[key] = { at: Date.now(), data };
      if (!studio.workflow || !(data.models || []).some((m) => m.id === studio.workflow)) {
        studio.workflow = data.recommended || data.models?.[0]?.id || "z_image_turbo_fp8.json";
      }
      return data;
    } catch {
      return null;
    }
  }

  // Open Borrow Peer Modal (1h - 24h)
  function openBorrowModal(machine) {
    const existing = studio.leases.find((l) => l.url === machine.url || l.name === machine.name);
    let hours = 2;
    const d = document.createElement("dialog");
    d.className = "vf-dlg";
    d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(460px,calc(100vw - 24px));max-width:none";
    const gpuInfo = machine.stats?.gpus?.[0];
    const renderModal = () => {
      d.innerHTML = `<div class="card" style="margin:0">
        <div class="head" style="margin-bottom:6px">
          <h2 style="margin:0">⚡ ${existing ? "Gia hạn mượn máy" : "Mượn GPU máy này"} · ${esc(machine.name)}</h2>
          <button type="button" class="btn icon-only small" data-close>×</button>
        </div>
        <div class="muted">
          ${gpuInfo ? `<b>${esc(gpuInfo.name.replace(/^NVIDIA (GeForce )?/, ""))}</b> · ${gpuInfo.temp ?? "–"}°C · VRAM ${gpuInfo.mem_used_gb ?? "–"}/${gpuInfo.mem_total_gb ?? "–"} GB` : `Địa chỉ: ${esc(machine.url || machine.host || "")}`}
          ${existing ? `<br><span class="badge ok">Đang mượn · còn ${fmtLeaseLeft(existing.remaining_sec)}</span>` : ""}
        </div>
        <label style="margin-top:12px;display:block;font-weight:600">Chọn thời gian muốn mượn (giờ)</label>
        <div class="lease-hours">
          ${[1, 2, 4, 8, 12, 24].map((h) => `<button type="button" class="lease-hour-btn${hours === h ? " active" : ""}" data-h="${h}">${h} giờ</button>`).join("")}
        </div>
        <div class="row" style="align-items:center;gap:8px">
          <label for=" custom-lease-h" class="muted" style="margin:0;white-space:nowrap">Hoặc nhập số giờ (0.5 – 24):</label>
          <input id="custom-lease-h" type="number" min="0.5" max="24" step="0.5" value="${hours}" style="width:96px">
        </div>
        <div class="muted" style="margin-top:8px;font-size:12.5px">
          Trong thời gian mượn, máy <b>${esc(machine.name)}</b> giữ slot ComfyUI cho bạn và hiện khung <b>Prompt Studio</b> ở đáy màn hình để chọn model &amp; gửi vẽ ảnh trực tiếp. Bạn có thể trả máy sớm bất cứ lúc nào.
        </div>
        <div class="row" style="justify-content:flex-end;gap:8px;margin-top:14px">
          ${existing ? `<button type="button" class="btn danger" id="bm-release">Trả máy ngay</button>` : ""}
          <button type="button" class="btn" data-close>Đóng</button>
          <button type="button" class="btn primary" id="bm-confirm">⚡ ${existing ? "Cập nhật giờ mượn" : "Xác nhận mượn máy"}</button>
        </div>
      </div>`;
      d.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => d.close(); });
      d.querySelectorAll("[data-h]").forEach((b) => {
        b.onclick = () => { hours = +b.dataset.h; renderModal(); };
      });
      const inp = d.querySelector("#custom-lease-h");
      if (inp) inp.oninput = () => { const v = parseFloat(inp.value); if (v > 0) hours = Math.min(24, Math.max(0.25, v)); };
      const rel = d.querySelector("#bm-release");
      if (rel) {
        rel.onclick = async () => {
          rel.disabled = true;
          try {
            await callApi("/api/studio/peers/release", "POST", { url: machine.url || machine.name });
            await refreshLeasesAndCatalog();
            if (window.loadPeers) window.loadPeers(true);
            if (window.loadBoard) window.loadBoard();
            notify(`Đã trả máy ${machine.name}.`);
            d.close();
            renderPromptDock();
          } catch (e) {
            notify("Lỗi trả máy: " + e.message, 5000, true);
            rel.disabled = false;
          }
        };
      }
      d.querySelector("#bm-confirm").onclick = async (ev) => {
        const btn = ev.currentTarget;
        btn.disabled = true;
        btn.textContent = "Đang xin mượn máy…";
        try {
          const res = await callApi("/api/studio/peers/borrow", "POST", { url: machine.url || machine.name, hours });
          studio.leases = res.leases || [];
          studio.source = `peer:${res.lease.url}`;
          studio.dockOpen = true;
          studio.dockMin = false;
          sessionStorage.removeItem("vf-psd-closed");
          d.close();
          syncTopbarDockBtn();
          await ensureModelsForSource(studio.source);
          await loadPromptDraws();
          renderPromptDock();
          if (window.loadPeers) window.loadPeers(true);
          if (window.loadBoard) window.loadBoard();
          notify(`Đã mượn máy ${res.lease.name} trong ${hours} giờ! Khung Prompt vẽ ảnh đã mở ở bên dưới.`);
        } catch (e) {
          notify("Không mượn được máy: " + e.message, 6000, true);
          btn.disabled = false;
          btn.textContent = "⚡ Xác nhận mượn máy";
        }
      };
    };
    d.addEventListener("close", () => d.remove());
    document.body.appendChild(d);
    renderModal();
    d.showModal();
  }

  // Enhanced Topbar #peers-panel renderer
  function renderPeersPanel(peersSeen) {
    const panel = document.getElementById("peers-panel");
    if (!panel) return;
    const leaseByUrl = Object.fromEntries(studio.leases.map((l) => [String(l.url || "").rstrip ? l.url : String(l.url || "").replace(/\/$/, ""), l]));
    const findLease = (m) => leaseByUrl[String(m.url || "").replace(/\/$/, "")] || studio.leases.find((l) => l.name === m.name);

    const stateText = (m, ls) => {
      if (ls) return `Đang mượn · còn ${fmtLeaseLeft(ls.remaining_sec)}`;
      if (m.working) return "Đang làm video";
      if (m.lent_to) return `Đang cho ${m.lent_to} mượn`;
      if (m.lend === false) return "Không bật cho mượn";
      return "Rảnh · có thể mượn";
    };

    const meCard = peersSeen?.me
      ? `<div class="pm-card">
          <div class="pm-top">
            <span><b>${esc(peersSeen.me.name)}</b> <span class="badge">Máy này</span></span>
            <span class="muted" style="font-size:12px">bản ${esc(peersSeen.me.version || "")}</span>
          </div>
          <div class="pm-actions">
            <button type="button" class="btn small primary" data-open-dock>🎨 Mở khung Prompt vẽ ảnh</button>
          </div>
        </div>`
      : "";

    const peerCards = (peersSeen?.machines || [])
      .map((m, idx) => {
        const ls = findLease(m);
        const busyOther = m.working || (m.lent_to && !ls);
        const g = m.stats?.gpus?.[0];
        return `<div class="pm-card${ls ? " is-leased" : ""}">
          <div class="pm-top">
            <div style="display:flex;align-items:center;gap:7px;min-width:0">
              <span class="dot${busyOther ? " busy" : ""}"></span>
              <b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(m.name)}</b>
            </div>
            <a class="btn small" href="${esc(m.url)}" target="_blank" rel="noopener">Mở ↗</a>
          </div>
          <div class="muted" style="font-size:12px">
            ${esc(stateText(m, ls))}${m.version ? ` · bản ${esc(m.version)}` : ""}${m.host ? ` · ${esc(m.host)}` : ""}
            ${g ? `<br>${esc(g.name.replace(/^NVIDIA (GeForce )?/, ""))} · ${g.temp ?? "–"}°C · chạy ${g.util ?? 0}% · ${g.mem_used_gb ?? "–"}/${g.mem_total_gb ?? "–"} GB` : ""}
          </div>
          <div class="pm-actions">
            ${ls
              ? `<button type="button" class="btn small primary" data-use-peer="${idx}">🎨 Vẽ trên máy này</button>
                 <button type="button" class="btn small" data-borrow-peer="${idx}">⏱️ Gia hạn</button>
                 <button type="button" class="btn small danger" data-release-peer="${idx}">Trả máy</button>`
              : `<button type="button" class="btn small primary" data-borrow-peer="${idx}" ${m.lend === false || busyOther ? "disabled" : ""}>⚡ Mượn máy theo giờ</button>`}
          </div>
        </div>`;
      })
      .join("");

    panel.innerHTML = `<div class="head" style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
        <b>Máy đang online &amp; Mượn GPU</b>
        <div style="display:flex;gap:6px">
          <button class="btn small" id="peers-open-studio" type="button">🎨 Prompt Studio</button>
          <button class="btn small" id="peers-again" type="button">Tìm lại</button>
        </div>
      </div>
      ${peersSeen
        ? meCard + (peersSeen.note ? `<p class="muted" style="margin-top:8px">${esc(peersSeen.note)}</p>` : peerCards || '<p class="muted" style="margin-top:8px">Chưa thấy máy nào khác đang bật trong Tailscale.</p>')
        : '<p class="muted">Đang đọc danh sách máy…</p>'}`;

    const again = panel.querySelector("#peers-again");
    if (again) again.onclick = (e) => { e.stopPropagation(); refreshLeasesAndCatalog(); window.loadPeers?.(true); };
    panel.querySelectorAll("[data-open-dock], #peers-open-studio").forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        panel.hidden = true;
        togglePromptDock(true);
      };
    });
    panel.querySelectorAll("[data-borrow-peer]").forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        const m = peersSeen.machines[+b.dataset.borrowPeer];
        if (m) { panel.hidden = true; openBorrowModal(m); }
      };
    });
    panel.querySelectorAll("[data-use-peer]").forEach((b) => {
      b.onclick = async (e) => {
        e.stopPropagation();
        const m = peersSeen.machines[+b.dataset.usePeer];
        if (!m) return;
        panel.hidden = true;
        studio.source = `peer:${m.url}`;
        await togglePromptDock(true);
      };
    });
    panel.querySelectorAll("[data-release-peer]").forEach((b) => {
      b.onclick = async (e) => {
        e.stopPropagation();
        const m = peersSeen.machines[+b.dataset.releasePeer];
        if (!m) return;
        b.disabled = true;
        try {
          await callApi("/api/studio/peers/release", "POST", { url: m.url || m.name });
          await refreshLeasesAndCatalog();
          window.loadPeers?.(true);
          window.loadBoard?.();
          renderPromptDock();
          notify(`Đã trả máy ${m.name}.`);
        } catch (err) {
          notify(err.message, 5000, true);
          b.disabled = false;
        }
      };
    });
  }

  // Docked Multi-Source Prompt Studio (#peer-studio-dock)
  async function loadPromptDraws() {
    try {
      const r = await callApi("/api/studio/peers/draws?limit=24");
      studio.draws = r.draws || [];
    } catch {}
    scheduleDrawPoll();
  }

  function scheduleDrawPoll() {
    clearTimeout(studio.pollTimer);
    const hasRunning = studio.draws.some((d) => d.status === "running");
    if (!hasRunning || !studio.dockOpen) return;
    studio.pollTimer = setTimeout(async () => {
      if (document.hidden) { scheduleDrawPoll(); return; }
      await loadPromptDraws();
      renderDockStripOnly();
    }, 2500);
  }

  function updateDockLeaseHeader() {
    const el = document.getElementById("psd-lease-pills");
    if (!el) return;
    el.innerHTML = studio.leases
      .map(
        (l) =>
          `<span class="badge ok" title="${esc(l.gpu || "")}">⚡ ${esc(l.name)} · còn ${fmtLeaseLeft(l.remaining_sec)}</span>`
      )
      .join(" ");
  }

  async function togglePromptDock(open, targetCtx = null) {
    studio.dockOpen = open;
    if (targetCtx !== null) {
      studio.target = targetCtx;
      if (targetCtx.prompt) studio.prompt = targetCtx.prompt;
      if (targetCtx.aspect) studio.aspect = targetCtx.aspect;
    }
    if (!open) {
      sessionStorage.setItem("vf-psd-closed", "1");
      const dock = document.getElementById("peer-studio-dock");
      if (dock) dock.hidden = true;
      document.body.classList.remove("has-peer-dock", "peer-dock-min");
      return;
    }
    sessionStorage.removeItem("vf-psd-closed");
    studio.dockMin = false;
    await refreshLeasesAndCatalog(!studio.catalog);
    studio.source = pickDefaultSource();
    await ensureModelsForSource(studio.source);
    await loadPromptDraws();
    renderPromptDock();
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(String(r.result || ""));
      r.onerror = () => reject(new Error("Không đọc được file ảnh."));
      r.readAsDataURL(file);
    });
  }

  async function handlePastedOrUploadedFlowImage(file) {
    if (!file) return;
    try {
      const dataUrl = await readFileAsDataUrl(file);
      if (studio.target) {
        const res = await callApi("/api/studio/draws/apply", "POST", {
          ...studio.target,
          data_url: dataUrl,
          prompt: studio.prompt,
          source_label: "Google Flow (Thủ công)",
          save_to_gallery: true,
        });
        await loadPromptDraws();
        renderDockStripOnly();
        notify(`Đã áp ảnh từ Flow vào ${studio.target.label}!`);
        onTargetApplied(studio.target, res);
      } else {
        await callApi("/api/studio/draws/apply", "POST", {
          target: "save_only",
          data_url: dataUrl,
          prompt: studio.prompt,
          source_label: "Google Flow (Thủ công)",
        });
        await loadPromptDraws();
        renderDockStripOnly();
        notify("Đã lưu ảnh dán từ Google Flow vào khay kết quả bên dưới!");
      }
    } catch (e) {
      notify("Lỗi lưu ảnh: " + e.message, 6000, true);
    }
  }

  function onTargetApplied(t, res) {
    if (!t) return;
    if (t.target === "scene" || t.target === "thumbnail") {
      if (window.openVideo === t.vid && window.drawDetail) window.drawDetail();
      if (window.pollVideos) window.pollVideos();
    } else if (t.target === "portrait") {
      const ch = (window.S?.channels || []).find((c) => c.id === t.cid);
      if (ch && window.route?.page === "channel" && window.route?.sub === "characters") {
        window.render?.();
      }
    } else if (t.target === "brand") {
      if (t.cid) loadAndRenderMultiPlatform(t.cid, true);
      const ch = (window.S?.channels || []).find((c) => c.id === t.cid);
      if (ch && window.drawOverview && document.getElementById("ov-hero")) window.drawOverview(ch);
    }
  }

  function renderDockStripOnly() {
    const strip = document.getElementById("psd-strip");
    if (!strip) return;
    if (!studio.draws.length) {
      strip.innerHTML = '<span class="muted" style="font-size:12.5px">Chưa có ảnh nào trong khay. Chọn nguồn vẽ, nhập Prompt rồi bấm Gửi vẽ (hoặc dán ảnh Ctrl+V từ Flow).</span>';
      return;
    }
    strip.innerHTML = studio.draws
      .map((d) => {
        if (d.status === "running") {
          return `<div class="psd-thumb" title="Đang vẽ trên ${esc(d.peer_name)}…">
            <div style="height:100%;display:grid;place-items:center;padding:6px;text-align:center;font-size:11.5px" class="muted">⏳ Đang vẽ…<br>${Math.round(d.elapsed || 0)}s</div>
            <span class="psd-tag">${esc(d.peer_name)}</span>
          </div>`;
        }
        if (d.status === "error") {
          return `<div class="psd-thumb" data-draw-id="${esc(d.id)}" title="${esc(d.error)}">
            <div style="height:100%;display:grid;place-items:center;padding:6px;text-align:center;font-size:11px;color:var(--bad)">⚠️ Lỗi<br>${esc((d.error || "").slice(0, 34))}</div>
            <span class="psd-tag">${esc(d.peer_name)}</span>
          </div>`;
        }
        return `<div class="psd-thumb" data-draw-id="${esc(d.id)}" title="${esc(d.prompt)} (${esc(d.peer_name)} · ${esc(d.model_label)})">
          <img src="${esc(d.image_url)}" alt="" loading="lazy">
          <span class="psd-tag">${esc(d.peer_name)}</span>
        </div>`;
      })
      .join("");
    strip.querySelectorAll("[data-draw-id]").forEach((el) => {
      el.onclick = () => {
        const item = studio.draws.find((x) => x.id === el.dataset.drawId);
        if (item) openDrawLightbox(item);
      };
    });
  }

  function openDrawLightbox(item) {
    const d = document.createElement("dialog");
    d.className = "vf-dlg";
    d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(760px,calc(100vw - 20px));max-width:none";
    const curCh = window.curChannel?.() || (window.S?.channels || [])[0] || null;
    d.innerHTML = `<div class="card" style="margin:0">
      <div class="head" style="margin-bottom:8px">
        <div>
          <b>${esc(item.peer_name || "Prompt Studio")}</b>
          <span class="muted" style="font-size:12.5px"> · ${esc(item.model_label || "")} · ${item.width || ""}×${item.height || ""}</span>
        </div>
        <button type="button" class="btn icon-only small" data-close>×</button>
      </div>
      ${item.status === "error"
        ? `<div class="note warn"><div><b>Không vẽ được:</b> ${esc(item.error)}</div></div>`
        : `<div style="background:var(--bg);border-radius:10px;overflow:hidden;max-height:58vh;display:grid;place-items:center">
            <img src="${esc(item.image_url)}" alt="" style="max-width:100%;max-height:58vh;object-fit:contain;display:block">
           </div>`}
      <div class="muted" style="margin-top:8px;font-size:12.5px;word-break:break-word"><b>Prompt:</b> ${esc(item.final_prompt || item.prompt || "")}</div>
      <div class="row" style="margin-top:12px;gap:7px;flex-wrap:wrap;justify-content:space-between">
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          ${item.status === "done" && studio.target
            ? `<button type="button" class="btn primary small" id="lb-apply-target">✓ Áp vào ${esc(studio.target.label)}</button>`
            : ""}
          ${item.status === "done" && curCh
            ? `<button type="button" class="btn small" id="lb-set-cover">Đặt làm Ảnh bìa ${esc(curCh.name)}</button>
               <button type="button" class="btn small" id="lb-set-avatar">Đặt làm Avatar ${esc(curCh.name)}</button>`
            : ""}
          <button type="button" class="btn small" id="lb-reuse">Dùng lại Prompt</button>
        </div>
        <div style="display:flex;gap:6px">
          ${item.status === "done" ? `<a class="btn small" href="${esc(item.image_url)}?dl=1" download="vf_${esc(item.id)}.png">Tải ảnh gốc</a>` : ""}
          <button type="button" class="btn small danger" id="lb-del">Xoá</button>
        </div>
      </div>
    </div>`;
    d.querySelector("[data-close]").onclick = () => d.close();
    d.querySelector("#lb-reuse").onclick = () => {
      studio.prompt = item.prompt || item.final_prompt || "";
      d.close();
      renderPromptDock();
    };
    const appBtn = d.querySelector("#lb-apply-target");
    if (appBtn) {
      appBtn.onclick = async () => {
        appBtn.disabled = true;
        try {
          const res = await callApi("/api/studio/draws/apply", "POST", { ...studio.target, draw_id: item.id });
          notify(`Đã áp ảnh vào ${studio.target.label}!`);
          onTargetApplied(studio.target, res);
          d.close();
        } catch (e) {
          notify(e.message, 5000, true);
          appBtn.disabled = false;
        }
      };
    }
    const setBrand = (kind) => async (ev) => {
      const b = ev.currentTarget;
      b.disabled = true;
      try {
        const res = await callApi("/api/studio/draws/apply", "POST", {
          target: "brand",
          cid: curCh.id,
          pid: "youtube",
          kind,
          apply_all: true,
          draw_id: item.id,
        });
        notify(`Đã đặt làm ${kind === "cover" ? "Ảnh bìa" : "Avatar"} cho kênh ${curCh.name}!`);
        onTargetApplied({ target: "brand", cid: curCh.id }, res);
        d.close();
      } catch (e) {
        notify(e.message, 5000, true);
        b.disabled = false;
      }
    };
    if (d.querySelector("#lb-set-cover")) d.querySelector("#lb-set-cover").onclick = setBrand("cover");
    if (d.querySelector("#lb-set-avatar")) d.querySelector("#lb-set-avatar").onclick = setBrand("avatar");
    d.querySelector("#lb-del").onclick = async () => {
      await callApi(`/api/studio/peers/draws/${item.id}`, "DELETE");
      await loadPromptDraws();
      renderDockStripOnly();
      d.close();
    };
    d.addEventListener("close", () => d.remove());
    document.body.appendChild(d);
    d.showModal();
  }

  function renderPromptDock() {
    const dock = document.getElementById("peer-studio-dock");
    if (!dock) return;
    if (!studio.dockOpen) {
      dock.hidden = true;
      document.body.classList.remove("has-peer-dock", "peer-dock-min");
      return;
    }
    dock.hidden = false;
    document.body.classList.add("has-peer-dock");
    document.body.classList.toggle("peer-dock-min", !!studio.dockMin);

    const S = window.S || { settings: {}, channels: [] };
    const srcs = availableDrawSources();
    if (!srcs.some((s) => s.id === studio.source)) studio.source = pickDefaultSource();

    const isComfy = studio.source.startsWith("peer:") || studio.source === "local";
    const isFlowManual = studio.source === "flow_manual";
    const isHf = studio.source.startsWith("api:hf_");
    const hfSet = !!(S.settings?.hf_token_set || S.settings?.hf_trial_tokens_set || S.settings?.provider_keys_set?.hf_token);

    const modelKey = studio.source.startsWith("peer:") ? studio.source.slice(5) : "_local";
    const modelData = studio.modelsCache[modelKey]?.data;
    const workflows = modelData?.models || studio.catalog?.workflows || [{ id: "z_image_turbo_fp8.json", label: "Z-Image Turbo FP8", ready: true }];
    const styles = studio.catalog?.styles || [
      { id: "cinematic", label: "Điện ảnh chân thực" },
      { id: "channel", label: "Theo phong cách kênh" },
      { id: "raw", label: "Giữ nguyên Prompt gốc" },
    ];
    const aspects = studio.catalog?.aspects || [
      { id: "16:9", label: "Ngang 16:9 (1344×768)" },
      { id: "9:16", label: "Dọc 9:16 (768×1344)" },
      { id: "1:1", label: "Vuông 1:1 (1024×1024)" },
      { id: "banner", label: "Ảnh bìa kênh (1536×864)" },
    ];
    const curCh = window.curChannel?.() || null;

    dock.innerHTML = `<div class="psd-bar">
        <div class="psd-bar-left">
          <b>🎨 Prompt Studio · Vẽ ảnh đa nguồn</b>
          <span id="psd-lease-pills"></span>
          ${studio.target
            ? `<span class="badge run">Đích áp ảnh: ${esc(studio.target.label)} <button type="button" id="psd-clear-target" style="background:none;border:0;color:inherit;cursor:pointer;padding:0 0 0 4px">×</button></span>`
            : ""}
        </div>
        <div class="psd-bar-right">
          <button type="button" class="btn small" id="psd-borrow-open">⚡ Mượn máy GPU…</button>
          ${isHf ? `<button type="button" class="btn small" id="psd-hf-btn">🔑 ${hfSet ? "Đổi HF Token" : "Nhập HF Token"}</button>` : ""}
          <button type="button" class="btn small" id="psd-adv-btn" aria-pressed="${studio.advOpen}">⚙ Nâng cao</button>
          <button type="button" class="btn small" id="psd-min-btn">${studio.dockMin ? "▲ Mở rộng" : "▼ Thu gọn"}</button>
          <button type="button" class="btn icon-only small" id="psd-close-btn" title="Ẩn khung Prompt">×</button>
        </div>
      </div>
      ${studio.dockMin
        ? ""
        : `<div class="psd-body">
            <div class="psd-controls">
              <div>
                <label for="psd-source">Nguồn vẽ ảnh</label>
                <select id="psd-source">
                  ${srcs.map((s) => `<option value="${esc(s.id)}" ${s.id === studio.source ? "selected" : ""}>${esc(s.title)}</option>`).join("")}
                </select>
              </div>
              <div>
                <label for="psd-model">${isComfy ? `Model trên máy${modelData?.vram_gb ? ` (${modelData.vram_gb} GB VRAM)` : ""}` : "Chế độ / Model"}</label>
                ${isComfy
                  ? `<select id="psd-model">${workflows.map((m) => `<option value="${esc(m.id)}" ${m.id === studio.workflow ? "selected" : ""}>${m.ready === false ? "⚠ " : "✓ "}${esc(m.label)}</option>`).join("")}</select>`
                  : `<input value="${esc(srcs.find((s) => s.id === studio.source)?.sub || "")}" readonly disabled>`}
              </div>
              <div>
                <label for="psd-style">Kiểu Prompt</label>
                <select id="psd-style">${styles.map((st) => `<option value="${esc(st.id)}" ${st.id === studio.style ? "selected" : ""}>${esc(st.label)}</option>`).join("")}</select>
              </div>
              <div>
                <label for="psd-aspect">Tỉ lệ khung</label>
                <select id="psd-aspect">${aspects.map((a) => `<option value="${esc(a.id)}" ${a.id === studio.aspect ? "selected" : ""}>${esc(a.label)}</option>`).join("")}</select>
              </div>
              <div>
                <label for="psd-count">Số ảnh</label>
                <select id="psd-count">${[1, 2, 3, 4].map((n) => `<option value="${n}" ${n === +studio.count ? "selected" : ""}>${n} ảnh</option>`).join("")}</select>
              </div>
            </div>

            ${isHf && (!hfSet || studio.hfBoxOpen)
              ? `<div class="hf-inline-box">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
                    <b>🔑 Cấu hình Hugging Face Token (miễn phí theo quota ngày · hỗ trợ xoay vòng nhiều token)</b>
                    <a href="https://huggingface.co/settings/tokens" target="_blank" rel="noopener" style="font-size:12.5px">Lấy token hf_... trên Hugging Face ↗</a>
                  </div>
                  <div class="row" style="gap:8px;flex-wrap:wrap">
                    <input id="psd-hf-tok" type="password" placeholder="${hfSet ? "HF Token chính đã lưu (nhập để đổi)" : "Dán token chính hf_..."}" style="flex:1;min-width:200px">
                    <input id="psd-hf-multi" placeholder="Token phụ xoay vòng (cách nhau dấu phẩy, tuỳ chọn)" style="flex:1.2;min-width:220px">
                    <button type="button" class="btn primary small" id="psd-hf-save">Lưu HF Token</button>
                  </div>
                </div>`
              : ""}

            <div class="psd-prompt-row">
              <textarea id="psd-prompt" rows="2" placeholder="Nhập ý tưởng tiếng Việt hoặc Prompt tiếng Anh… (Vd: Bà cụ ngồi bên bếp rơm chiều quê Bắc Bộ, ánh nắng vàng ấm)">${esc(studio.prompt)}</textarea>
              <div class="psd-prompt-btns">
                <button type="button" class="btn small" id="psd-enhance" title="Nhờ AI dịch & mở rộng ý tưởng thành Prompt tiếng Anh chi tiết">✨ AI tối ưu</button>
                ${isFlowManual
                  ? `<button type="button" class="btn primary small" id="psd-flow-push">⚡ Đẩy sang Google Flow</button>`
                  : `<button type="button" class="btn primary small" id="psd-send">🚀 Gửi vẽ ngay</button>`}
              </div>
            </div>

            ${isFlowManual
              ? `<div class="flow-manual-box">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
                    <span><b>🌐 Vẽ thủ công bằng Google Flow (0 credit):</b> Copy prompt hoặc đẩy qua Chrome Extension → vẽ trên Flow → dán <b>Ctrl+V</b> (hoặc chọn file) vào ô dưới!</span>
                    <div style="display:flex;gap:6px">
                      <button type="button" class="btn small" id="psd-flow-copy">📋 Copy Prompt</button>
                      ${curCh?.config?.flow_url ? `<button type="button" class="btn small" id="psd-flow-auto">🤖 Chạy Flow tự động</button>` : ""}
                    </div>
                  </div>
                  <div class="flow-paste-zone" id="psd-paste-zone" tabindex="0">
                    📥 <b>Bấm vào đây rồi nhấn Ctrl+V</b> để dán ảnh vừa copy từ Google Flow, kéo-thả ảnh vào đây, hoặc <label style="text-decoration:underline;cursor:pointer;display:inline;margin:0">chọn file ảnh<input type="file" id="psd-flow-file" accept="image/*" hidden></label>
                    ${studio.target ? `<div class="muted" style="font-size:12px;margin-top:3px">Ảnh dán vào sẽ tự động áp cho: <b>${esc(studio.target.label)}</b></div>` : ""}
                  </div>
                </div>`
              : ""}

            ${studio.advOpen
              ? `<div class="psd-adv">
                  <div><label for="psd-neg">Negative Prompt (không muốn xuất hiện)</label><input id="psd-neg" value="${esc(studio.negative)}" placeholder="text, watermark, blurry, deformed hands"></div>
                  <div><label for="psd-steps">Steps (0 = mặc định)</label><input id="psd-steps" type="number" min="0" max="60" value="${studio.steps || 0}"></div>
                  <div><label for="psd-seed">Seed (0 = ngẫu nhiên)</label><input id="psd-seed" type="number" min="0" value="${studio.seed || 0}"></div>
                  <div>
                    <label>Ảnh tham chiếu / Giữ mặt</label>
                    <div style="display:flex;gap:6px;align-items:center">
                      <label class="btn small" style="margin:0;cursor:pointer">📎 ${esc(studio.refName || "Chọn ảnh")}<input type="file" id="psd-ref" accept="image/*" hidden></label>
                      ${studio.refDataUrl ? `<button type="button" class="btn small" id="psd-ref-x">×</button>` : ""}
                    </div>
                  </div>
                </div>`
              : ""}

            <div class="psd-strip" id="psd-strip"></div>
          </div>`}`;

    updateDockLeaseHeader();
    renderDockStripOnly();

    // Event bindings
    const q = (sel) => dock.querySelector(sel);
    if (q("#psd-min-btn")) q("#psd-min-btn").onclick = () => { studio.dockMin = !studio.dockMin; renderPromptDock(); };
    if (q("#psd-close-btn")) q("#psd-close-btn").onclick = () => togglePromptDock(false);
    if (q("#psd-clear-target")) q("#psd-clear-target").onclick = () => { studio.target = null; renderPromptDock(); };
    if (q("#psd-adv-btn")) q("#psd-adv-btn").onclick = () => { studio.advOpen = !studio.advOpen; renderPromptDock(); };
    if (q("#psd-hf-btn")) q("#psd-hf-btn").onclick = () => { studio.hfBoxOpen = !studio.hfBoxOpen; renderPromptDock(); };
    if (q("#psd-borrow-open")) {
      q("#psd-borrow-open").onclick = (e) => {
        e.stopPropagation();
        const pb = document.getElementById("peers-btn");
        if (pb) pb.click();
      };
    }

    if (q("#psd-source")) {
      q("#psd-source").onchange = async (e) => {
        studio.source = e.target.value;
        await ensureModelsForSource(studio.source);
        renderPromptDock();
      };
    }
    if (q("#psd-model")) q("#psd-model").onchange = (e) => { studio.workflow = e.target.value; };
    if (q("#psd-style")) q("#psd-style").onchange = (e) => { studio.style = e.target.value; };
    if (q("#psd-aspect")) q("#psd-aspect").onchange = (e) => { studio.aspect = e.target.value; };
    if (q("#psd-count")) q("#psd-count").onchange = (e) => { studio.count = +e.target.value || 1; };
    if (q("#psd-prompt")) q("#psd-prompt").oninput = (e) => { studio.prompt = e.target.value; };
    if (q("#psd-neg")) q("#psd-neg").oninput = (e) => { studio.negative = e.target.value; };
    if (q("#psd-steps")) q("#psd-steps").oninput = (e) => { studio.steps = +e.target.value || 0; };
    if (q("#psd-seed")) q("#psd-seed").oninput = (e) => { studio.seed = +e.target.value || 0; };

    if (q("#psd-ref")) {
      q("#psd-ref").onchange = async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        studio.refDataUrl = await readFileAsDataUrl(f);
        studio.refName = f.name.slice(0, 18);
        renderPromptDock();
      };
    }
    if (q("#psd-ref-x")) {
      q("#psd-ref-x").onclick = () => { studio.refDataUrl = ""; studio.refName = ""; renderPromptDock(); };
    }

    if (q("#psd-hf-save")) {
      q("#psd-hf-save").onclick = async (ev) => {
        const tok = q("#psd-hf-tok")?.value.trim() || "";
        const multi = q("#psd-hf-multi")?.value.trim().replace(/,/g, "\n") || "";
        if (!tok && !multi) return notify("Hãy dán ít nhất một HF Token (hf_...).", 4000, true);
        const btn = ev.currentTarget;
        btn.disabled = true;
        try {
          const patch = {};
          if (tok) patch.hf_token = tok;
          if (multi) patch.hf_trial_tokens = multi;
          await callApi("/api/settings", "POST", patch);
          if (window.loadState) await window.loadState();
          studio.hfBoxOpen = false;
          renderPromptDock();
          notify("Đã lưu Hugging Face Token! Có thể gửi vẽ ngay.");
        } catch (e) {
          notify(e.message, 5000, true);
          btn.disabled = false;
        }
      };
    }

    if (q("#psd-enhance")) {
      q("#psd-enhance").onclick = async (ev) => {
        if (!studio.prompt.trim()) return notify("Nhập ý tưởng ngắn trước khi bấm AI tối ưu.", 4000, true);
        const btn = ev.currentTarget;
        btn.disabled = true;
        btn.textContent = "⏳ Đang viết…";
        try {
          const r = await callApi("/api/studio/peers/enhance-prompt", "POST", {
            prompt: studio.prompt,
            style: studio.style,
            cid: curCh?.id || studio.target?.cid || 0,
          });
          studio.prompt = r.prompt || studio.prompt;
          if (q("#psd-prompt")) q("#psd-prompt").value = studio.prompt;
          notify("Đã tối ưu thành Prompt tiếng Anh chi tiết!");
        } catch (e) {
          notify(e.message, 5000, true);
        } finally {
          btn.disabled = false;
          btn.textContent = "✨ AI tối ưu";
        }
      };
    }

    if (q("#psd-send")) {
      q("#psd-send").onclick = async (ev) => {
        if (!studio.prompt.trim()) return notify("Hãy nhập nội dung Prompt muốn vẽ.", 4000, true);
        const btn = ev.currentTarget;
        btn.disabled = true;
        try {
          const r = await callApi("/api/studio/peers/draw", "POST", {
            source: studio.source,
            workflow: studio.workflow,
            style: studio.style,
            aspect: studio.aspect,
            count: studio.count,
            prompt: studio.prompt,
            negative_prompt: studio.negative,
            steps: studio.steps,
            seed: studio.seed,
            ref_data_url: studio.refDataUrl,
            cid: curCh?.id || studio.target?.cid || 0,
          });
          studio.draws = r.draws || studio.draws;
          renderDockStripOnly();
          scheduleDrawPoll();
          notify("Đã gửi lệnh vẽ ảnh! Kết quả sẽ hiện ngay ở khay bên dưới.");
        } catch (e) {
          notify(e.message, 6000, true);
        } finally {
          btn.disabled = false;
        }
      };
    }

    if (q("#psd-flow-copy")) {
      q("#psd-flow-copy").onclick = async () => {
        if (!studio.prompt.trim()) return notify("Nhập hoặc tối ưu Prompt trước khi copy.", 4000, true);
        try { await navigator.clipboard.writeText(studio.prompt); notify("Đã copy Prompt vào clipboard!"); } catch {}
      };
    }
    if (q("#psd-flow-push")) {
      q("#psd-flow-push").onclick = () => {
        if (!studio.prompt.trim()) return notify("Nhập hoặc tối ưu Prompt trước khi đẩy sang Flow.", 4000, true);
        const t = studio.target || {};
        pushToFlowExtension({
          kind: t.target === "scene" ? "scene" : t.target === "portrait" ? "cast" : "thumbnail",
          vid: t.vid || 0,
          cid: t.cid || curCh?.id || 0,
          scene_index: t.idx ?? -1,
          slug: t.slug || "",
          label: t.label || curCh?.name || "Prompt Studio",
          prompt: studio.prompt,
          flow_url: curCh?.config?.flow_url || "",
        });
      };
    }
    if (q("#psd-flow-auto")) {
      q("#psd-flow-auto").onclick = async (ev) => {
        if (!studio.prompt.trim()) return notify("Nhập Prompt trước khi chạy Flow tự động.", 4000, true);
        const btn = ev.currentTarget;
        btn.disabled = true;
        try {
          const r = await callApi("/api/studio/peers/draw", "POST", {
            source: "flow_auto",
            style: studio.style,
            aspect: studio.aspect,
            count: 1,
            prompt: studio.prompt,
            cid: curCh?.id || studio.target?.cid || 0,
          });
          studio.draws = r.draws || studio.draws;
          renderDockStripOnly();
          scheduleDrawPoll();
          notify("Đang chạy Google Flow tự động trên máy…");
        } catch (e) {
          notify(e.message, 6000, true);
        } finally {
          btn.disabled = false;
        }
      };
    }
    const pz = q("#psd-paste-zone");
    if (pz) {
      pz.addEventListener("paste", (e) => {
        const items = [...(e.clipboardData?.items || [])];
        const imgItem = items.find((it) => it.type.startsWith("image/"));
        if (imgItem) {
          e.preventDefault();
          handlePastedOrUploadedFlowImage(imgItem.getAsFile());
        }
      });
      pz.addEventListener("dragover", (e) => { e.preventDefault(); pz.classList.add("dragover"); });
      pz.addEventListener("dragleave", () => pz.classList.remove("dragover"));
      pz.addEventListener("drop", (e) => {
        e.preventDefault();
        pz.classList.remove("dragover");
        const f = e.dataTransfer?.files?.[0];
        if (f && f.type.startsWith("image/")) handlePastedOrUploadedFlowImage(f);
      });
    }
    if (q("#psd-flow-file")) {
      q("#psd-flow-file").onchange = (e) => {
        const f = e.target.files?.[0];
        if (f) handlePastedOrUploadedFlowImage(f);
      };
    }
  }

  // Global paste listener while Prompt Studio is open in Flow Manual mode (and user isn't typing inside a text field)
  document.addEventListener("paste", (e) => {
    if (!studio.dockOpen || studio.dockMin || studio.source !== "flow_manual") return;
    if (/^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName || "")) return;
    const imgItem = [...(e.clipboardData?.items || [])].find((it) => it.type.startsWith("image/"));
    if (imgItem) {
      e.preventDefault();
      handlePastedOrUploadedFlowImage(imgItem.getAsFile());
    }
  });

  // ------------------------------------------------------------------ 5. Multi-Platform 7-Network Branding Section (inside Tổng quan & Xưởng)
  const platState = {}; // cid -> { platforms, suggestions: { pid: sug } }

  async function loadAndRenderMultiPlatform(cid, force = false) {
    const box = document.getElementById("ov-mp-section");
    if (!box) return;
    if (!force && platState[cid]?.platforms?.length) {
      drawMultiPlatformBox(box, cid);
      return;
    }
    try {
      const r = await callApi(`/api/studio/channels/${cid}/platforms`);
      platState[cid] = { platforms: r.platforms || [], suggestions: platState[cid]?.suggestions || {} };
      if (document.getElementById("ov-mp-section") === box) drawMultiPlatformBox(box, cid);
    } catch (e) {
      box.innerHTML = `<div class="muted">Không tải được danh sách đa nền tảng: ${esc(e.message)}</div>`;
    }
  }

  function drawMultiPlatformBox(box, cid) {
    const ch = (window.S?.channels || []).find((c) => c.id === cid);
    if (!ch) return;
    const plats = platState[cid]?.platforms || [];
    const sugs = platState[cid]?.suggestions || {};
    const activeCount = plats.filter((p) => p.enabled || p.connected).length;

    box.innerHTML = `<div class="head" style="margin-bottom:4px">
        <div>
          <h2 style="margin:0">🌐 Hệ sinh thái Đa nền tảng &amp; Nhận diện Kênh</h2>
          <div class="muted" style="font-size:12.5px">Quản lý YouTube, Facebook, TikTok, Spotify, Apple Podcasts, Instagram, X — Gen Ảnh bìa, Gen Avatar &amp; AI Suggest đồng bộ cho từng kênh.</div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          <span class="badge ok">${activeCount}/${plats.length} đang bật</span>
          <button type="button" class="btn primary small" id="mp-save-all">Lưu liên kết đa nền tảng</button>
        </div>
      </div>
      <div class="mp-grid">
        ${plats
          .map((p) => {
            const sug = sugs[p.id];
            const coverStyle = p.cover_url
              ? `background-image:linear-gradient(180deg,rgba(12,16,23,.55),rgba(12,16,23,.18)),url('${esc(p.cover_url)}')`
              : `background:${PLAT_COVERS[p.id] || PLAT_COVERS.x}`;
            const statusCls = p.connected ? "ok" : p.enabled ? "run" : "";
            const statusTxt = p.connected ? "Đã kết nối" : p.enabled ? "Đang bật" : "Chưa bật";
            return `<article class="mp-card${p.enabled || p.connected ? " is-on" : ""}" data-pid="${esc(p.id)}">
              <div class="mp-cover" style="${coverStyle}">
                <span class="mp-brand-pill">${PLAT_SVGS[p.id] || ""}<span>${esc(p.name)}</span></span>
                <label class="mp-toggle-pill"><input type="checkbox" data-mp-en="${esc(p.id)}" ${p.enabled ? "checked" : ""} style="margin:0;width:auto"> Bật</label>
              </div>
              <div class="mp-body">
                <div class="mp-ident">
                  <span class="mp-av">
                    ${p.avatar_url ? `<img src="${esc(p.avatar_url)}" alt="" style="width:100%;height:100%;object-fit:cover">` : (PLAT_SVGS[p.id] || esc(p.name.slice(0, 1)))}
                  </span>
                  <div class="mp-ident-meta">
                    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                      <span class="badge ${statusCls}">${statusTxt}</span>
                      ${p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener" style="font-size:12px">Mở kênh ↗</a>` : ""}
                    </div>
                  </div>
                </div>

                <div class="mp-actions">
                  <button type="button" class="btn small primary" data-mp-gen="cover" data-pid="${esc(p.id)}">🖼️ Gen Ảnh bìa</button>
                  <button type="button" class="btn small" data-mp-gen="avatar" data-pid="${esc(p.id)}">👤 Gen Avatar</button>
                  <button type="button" class="btn small" data-mp-sug="${esc(p.id)}">✨ AI Suggest</button>
                  <label class="btn small" style="margin:0;cursor:pointer" title="Tải ảnh bìa từ máy">📤 Bìa<input type="file" accept="image/*" data-mp-up="cover" data-pid="${esc(p.id)}" hidden></label>
                  <label class="btn small" style="margin:0;cursor:pointer" title="Tải Avatar từ máy">📤 Avatar<input type="file" accept="image/*" data-mp-up="avatar" data-pid="${esc(p.id)}" hidden></label>
                  ${p.id === "youtube" || p.id === "facebook"
                    ? `<button type="button" class="btn small" data-mp-sync="${esc(p.id)}" title="Lấy ảnh đại diện & bìa thật từ ${esc(p.name)}">🔄 Đồng bộ</button>`
                    : ""}
                </div>

                ${sug
                  ? `<div class="mp-sug-box">
                      <div style="display:flex;justify-content:space-between;align-items:center">
                        <b>✨ Gợi ý AI cho ${esc(p.name)}</b>
                        <button type="button" class="btn small" data-sug-apply="${esc(p.id)}">Áp Handle</button>
                      </div>
                      <div><b>Handle:</b> <code>${esc(sug.handle || "")}</code> · <b>Slogan:</b> ${esc(sug.tagline || "")}</div>
                      <div class="muted">${esc(sug.bio || "")}</div>
                      ${sug.strategy_tip ? `<div style="color:var(--accent-2)">💡 ${esc(sug.strategy_tip)}</div>` : ""}
                      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:2px">
                        <button type="button" class="btn small" data-sug-draw="cover" data-pid="${esc(p.id)}">🖼️ Vẽ Bìa theo gợi ý</button>
                        <button type="button" class="btn small" data-sug-draw="avatar" data-pid="${esc(p.id)}">👤 Vẽ Avatar theo gợi ý</button>
                      </div>
                    </div>`
                  : ""}

                <div class="mp-fields">
                  <div>
                    <label>Tên kênh / @Handle</label>
                    <input data-mp-handle="${esc(p.id)}" value="${esc(p.handle || "")}" placeholder="@handle hoặc tên trang">
                  </div>
                  <div>
                    <label>Định dạng xuất</label>
                    <select data-mp-fmt="${esc(p.id)}">
                      ${[["long", "Video dài 16:9"], ["short", "Short 9:16"], ["reels", "Reels dọc"], ["podcast", "Audio Podcast"], ["clip", "Clip trích đoạn"]].map(([v, t]) => `<option value="${v}" ${v === (p.auto_format || p.kind) ? "selected" : ""}>${t}</option>`).join("")}
                    </select>
                  </div>
                  <div class="full">
                    <label>Link kênh / RSS Feed</label>
                    <input data-mp-url="${esc(p.id)}" value="${esc(p.url || "")}" placeholder="https://...">
                  </div>
                </div>
              </div>
            </article>`;
          })
          .join("")}
      </div>`;

    box.querySelector("#mp-save-all").onclick = async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const patch = {};
        plats.forEach((p) => {
          patch[p.id] = {
            enabled: !!box.querySelector(`[data-mp-en="${p.id}"]`)?.checked,
            handle: box.querySelector(`[data-mp-handle="${p.id}"]`)?.value.trim() || "",
            auto_format: box.querySelector(`[data-mp-fmt="${p.id}"]`)?.value || p.kind,
            url: box.querySelector(`[data-mp-url="${p.id}"]`)?.value.trim() || "",
          };
        });
        const r = await callApi(`/api/studio/channels/${cid}/platforms`, "POST", { platforms: patch });
        platState[cid].platforms = r.platforms || [];
        if (window.loadState) await window.loadState();
        drawMultiPlatformBox(box, cid);
        notify("Đã lưu cấu hình đa nền tảng!");
      } catch (e) {
        notify(e.message, 5000, true);
        btn.disabled = false;
      }
    };

    box.querySelectorAll("[data-mp-sug]").forEach((b) => {
      b.onclick = async () => {
        const pid = b.dataset.mpSug;
        b.disabled = true;
        b.textContent = "⏳ AI đang nghĩ…";
        try {
          const r = await callApi(`/api/studio/channels/${cid}/platforms/${pid}/suggest`, "POST", {});
          platState[cid].suggestions[pid] = r.suggest;
          drawMultiPlatformBox(box, cid);
          notify("Đã có gợi ý thương hiệu từ AI!");
        } catch (e) {
          notify(e.message, 5000, true);
          b.disabled = false;
          b.textContent = "✨ AI Suggest";
        }
      };
    });

    box.querySelectorAll("[data-sug-apply]").forEach((b) => {
      b.onclick = () => {
        const pid = b.dataset.sugApply;
        const sug = platState[cid]?.suggestions?.[pid];
        const inp = box.querySelector(`[data-mp-handle="${pid}"]`);
        if (sug?.handle && inp) {
          inp.value = sug.handle;
          const en = box.querySelector(`[data-mp-en="${pid}"]`);
          if (en) en.checked = true;
          notify("Đã điền Handle gợi ý. Bấm 'Lưu liên kết đa nền tảng' để lưu lại.");
        }
      };
    });

    box.querySelectorAll("[data-mp-gen], [data-sug-draw]").forEach((b) => {
      b.onclick = () => {
        const pid = b.dataset.pid;
        const kind = b.dataset.mpGen || b.dataset.sugDraw;
        const sug = platState[cid]?.suggestions?.[pid];
        const initPrompt = kind === "avatar" ? (sug?.avatar_prompt || "") : (sug?.cover_prompt || "");
        const initTag = sug?.tagline || "";
        openBrandArtModal(ch, pid, kind, initPrompt, initTag);
      };
    });

    box.querySelectorAll("[data-mp-up]").forEach((inp) => {
      inp.onchange = async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        const pid = inp.dataset.pid;
        const kind = inp.dataset.mpUp;
        const fd = new FormData();
        fd.append("kind", kind);
        fd.append("file", f);
        try {
          notify("Đang tải ảnh lên…");
          const r = await callApi(`/api/studio/channels/${cid}/platforms/${pid}/art/upload`, "POST", fd);
          platState[cid].platforms = r.platforms || platState[cid].platforms;
          drawMultiPlatformBox(box, cid);
          if (pid === "youtube" && window.drawOverview && document.getElementById("ov-hero")) window.drawOverview(ch);
          notify(`Đã cập nhật ${kind === "cover" ? "ảnh bìa" : "Avatar"} cho ${pid}!`);
        } catch (err) {
          notify(err.message, 5000, true);
        }
      };
    });

    box.querySelectorAll("[data-mp-sync]").forEach((b) => {
      b.onclick = async () => {
        const pid = b.dataset.mpSync;
        const url = box.querySelector(`[data-mp-url="${pid}"]`)?.value.trim() || "";
        b.disabled = true;
        try {
          const r = await callApi(`/api/studio/channels/${cid}/platforms/${pid}/art/sync`, "POST", { url });
          platState[cid].platforms = r.platforms || platState[cid].platforms;
          drawMultiPlatformBox(box, cid);
          if (pid === "youtube" && window.drawOverview && document.getElementById("ov-hero")) window.drawOverview(ch);
          notify(`Đã đồng bộ ảnh từ ${pid}!`);
        } catch (e) {
          notify(e.message, 5000, true);
        } finally {
          b.disabled = false;
        }
      };
    });
  }

  // Multi-Source Brand Art Generator Modal (Cover & Avatar for any of the 7 platforms)
  async function openBrandArtModal(ch, pid, kind, initialPrompt = "", initialTagline = "") {
    await refreshLeasesAndCatalog(!studio.catalog);
    const plat = (platState[ch.id]?.platforms || []).find((p) => p.id === pid) || { id: pid, name: pid };
    let pickedSource = pickDefaultSource();
    await ensureModelsForSource(pickedSource);

    const d = document.createElement("dialog");
    d.className = "vf-dlg";
    d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(660px,calc(100vw - 18px));max-width:none";

    const drawModal = () => {
      const srcs = availableDrawSources();
      if (!srcs.some((s) => s.id === pickedSource)) pickedSource = srcs[0]?.id || "flow_manual";
      const isComfy = pickedSource.startsWith("peer:") || pickedSource === "local";
      const isFlow = pickedSource === "flow_manual";
      const isHf = pickedSource.startsWith("api:hf_");
      const S = window.S || { settings: {} };
      const hfSet = !!(S.settings?.hf_token_set || S.settings?.hf_trial_tokens_set || S.settings?.provider_keys_set?.hf_token);
      const mKey = pickedSource.startsWith("peer:") ? pickedSource.slice(5) : "_local";
      const wfs = studio.modelsCache[mKey]?.data?.models || studio.catalog?.workflows || [{ id: "z_image_turbo_fp8.json", label: "Z-Image Turbo FP8", ready: true }];

      d.innerHTML = `<div class="card" style="margin:0;max-height:calc(100dvh - 24px);overflow-y:auto">
        <div class="head" style="margin-bottom:8px">
          <h2 style="margin:0">${kind === "cover" ? "🖼️ Gen Ảnh bìa" : "👤 Gen Avatar"} · ${esc(plat.name)} (${esc(ch.name)})</h2>
          <button type="button" class="btn icon-only small" data-close>×</button>
        </div>

        <label style="font-weight:600">1. Chọn nguồn vẽ ảnh</label>
        <div class="draw-src-grid">
          ${srcs
            .map(
              (s) => `<label class="draw-src-card${s.id === pickedSource ? " active" : ""}">
                <input type="radio" name="ba-src" value="${esc(s.id)}" ${s.id === pickedSource ? "checked" : ""}>
                <div><b>${esc(s.title)}</b><small>${esc(s.sub)}</small></div>
              </label>`
            )
            .join("")}
        </div>

        ${isComfy
          ? `<div style="margin-bottom:10px">
              <label for="ba-wf">Model ComfyUI</label>
              <select id="ba-wf">${wfs.map((m) => `<option value="${esc(m.id)}" ${m.id === studio.workflow ? "selected" : ""}>${m.ready === false ? "⚠ " : "✓ "}${esc(m.label)}</option>`).join("")}</select>
            </div>`
          : ""}

        ${isHf && !hfSet
          ? `<div class="hf-inline-box">
              <b>🔑 Nhập Hugging Face Token để vẽ miễn phí qua HF</b>
              <div class="row" style="gap:6px">
                <input id="ba-hf-tok" type="password" placeholder="Dán token hf_..." style="flex:1">
                <button type="button" class="btn primary small" id="ba-hf-save">Lưu Token</button>
              </div>
            </div>`
          : ""}

        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px">
          <label for="ba-prompt" style="font-weight:600;margin:0">2. Ý tưởng / Prompt vẽ ${kind === "cover" ? "ảnh bìa" : "avatar"}</label>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn small" id="ba-ai-sug">✨ AI nghĩ Prompt</button>
          </div>
        </div>
        <textarea id="ba-prompt" rows="3" style="margin-top:5px" placeholder="Để trống = tự động vẽ theo chủ đề & phong cách của kênh ${esc(ch.name)}…">${esc(initialPrompt)}</textarea>

        ${kind === "cover"
          ? `<div style="margin-top:8px;padding:9px 11px;border:1px solid var(--border);border-radius:9px;background:var(--surface-2)">
              <label class="check" style="margin:0"><input type="checkbox" id="ba-overlay"> Chèn Tên kênh &amp; Slogan sắc nét vào vùng an toàn giữa ảnh bìa</label>
              <div id="ba-overlay-fields" class="grid" style="margin-top:8px;display:none">
                <div><label>Tên kênh trên bìa</label><input id="ba-title" value="${esc(ch.name)}"></div>
                <div><label>Slogan dưới tên kênh</label><input id="ba-tag" value="${esc(initialTagline)}" placeholder="Vd: Kể chuyện làng quê Việt"></div>
              </div>
            </div>`
          : ""}

        <div style="display:grid;gap:5px;margin-top:10px">
          <label class="check"><input type="checkbox" id="ba-all"> Áp dụng đồng bộ cho cả 7 nền tảng của kênh (tự căn chuẩn kích thước từng mạng)</label>
          ${kind === "cover" && ch.yt_connected
            ? `<label class="check"><input type="checkbox" id="ba-yt" checked> Cập nhật trực tiếp ảnh bìa này lên kênh YouTube đã kết nối</label>`
            : ""}
        </div>

        ${isFlow
          ? `<div class="flow-manual-box" style="margin-top:10px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
                <b>🌐 Vẽ thủ công trên Google Flow (0 credit):</b>
                <div style="display:flex;gap:6px">
                  <button type="button" class="btn small" id="ba-flow-copy">📋 Copy Prompt</button>
                  <button type="button" class="btn primary small" id="ba-flow-ext">⚡ Đẩy sang Google Flow</button>
                </div>
              </div>
              <div class="flow-paste-zone" id="ba-paste-zone" tabindex="0">
                📥 <b>Bấm vào đây rồi nhấn Ctrl+V</b> để dán ảnh vừa copy từ Google Flow, hoặc <label style="text-decoration:underline;cursor:pointer;display:inline;margin:0">chọn file vừa tải về<input type="file" id="ba-flow-file" accept="image/*" hidden></label>
              </div>
            </div>`
          : ""}

        <div id="ba-out" style="margin-top:10px"></div>

        <div class="row" style="justify-content:flex-end;gap:8px;margin-top:12px">
          <button type="button" class="btn" data-close>Đóng</button>
          ${isFlow && !ch.config?.flow_url
            ? ""
            : `<button type="button" class="btn primary" id="ba-go">${isFlow ? "🤖 Chạy Flow tự động" : `🚀 Bắt đầu vẽ ${kind === "cover" ? "Ảnh bìa" : "Avatar"}`}</button>`}
        </div>
      </div>`;

      d.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => d.close(); });
      d.querySelectorAll('input[name="ba-src"]').forEach((r) => {
        r.onchange = async () => {
          initialPrompt = d.querySelector("#ba-prompt")?.value || initialPrompt;
          pickedSource = r.value;
          await ensureModelsForSource(pickedSource);
          drawModal();
        };
      });
      const ovChk = d.querySelector("#ba-overlay");
      if (ovChk) {
        ovChk.onchange = () => {
          const f = d.querySelector("#ba-overlay-fields");
          if (f) f.style.display = ovChk.checked ? "" : "none";
        };
      }
      const hfSave = d.querySelector("#ba-hf-save");
      if (hfSave) {
        hfSave.onclick = async () => {
          const v = d.querySelector("#ba-hf-tok")?.value.trim();
          if (!v) return notify("Dán token hf_... trước.", 4000, true);
          hfSave.disabled = true;
          try {
            await callApi("/api/settings", "POST", { hf_token: v });
            if (window.loadState) await window.loadState();
            notify("Đã lưu HF Token!");
            drawModal();
          } catch (e) {
            notify(e.message, 5000, true);
            hfSave.disabled = false;
          }
        };
      }
      const aiSug = d.querySelector("#ba-ai-sug");
      if (aiSug) {
        aiSug.onclick = async () => {
          aiSug.disabled = true;
          aiSug.textContent = "⏳ Đang viết…";
          try {
            const curText = d.querySelector("#ba-prompt")?.value.trim();
            if (curText) {
              const r = await callApi("/api/studio/peers/enhance-prompt", "POST", { prompt: curText, style: "channel", cid: ch.id });
              d.querySelector("#ba-prompt").value = r.prompt || curText;
            } else {
              const r = await callApi(`/api/studio/channels/${ch.id}/platforms/${pid}/suggest`, "POST", {});
              const s = r.suggest || {};
              (platState[ch.id] ||= { platforms: [], suggestions: {} }).suggestions[pid] = s;
              d.querySelector("#ba-prompt").value = (kind === "avatar" ? s.avatar_prompt : s.cover_prompt) || "";
              if (d.querySelector("#ba-tag") && s.tagline) d.querySelector("#ba-tag").value = s.tagline;
            }
          } catch (e) {
            notify(e.message, 5000, true);
          } finally {
            aiSug.disabled = false;
            aiSug.textContent = "✨ AI nghĩ Prompt";
          }
        };
      }

      const defaultFlowPrompt = () => {
        const raw = d.querySelector("#ba-prompt")?.value.trim();
        if (raw) return raw;
        const niche = ch.config?.niche || ch.name;
        const st = ch.config?.style_prompt || "vivid studio illustration";
        return kind === "avatar"
          ? `Square 1:1 iconic channel avatar emblem for "${ch.name}" (${niche}), ${st}, centered focal character or symbol, high contrast, no text`
          : `Wide 16:9 panoramic channel cover banner for "${ch.name}" (${niche}), ${st}, main focal subject inside the central horizontal safe band, calm atmospheric outer edges, no watermark`;
      };

      if (d.querySelector("#ba-flow-copy")) {
        d.querySelector("#ba-flow-copy").onclick = async () => {
          const ptxt = defaultFlowPrompt();
          d.querySelector("#ba-prompt").value = ptxt;
          try { await navigator.clipboard.writeText(ptxt); notify("Đã copy Prompt vào clipboard!"); } catch {}
        };
      }
      if (d.querySelector("#ba-flow-ext")) {
        d.querySelector("#ba-flow-ext").onclick = () => {
          const ptxt = defaultFlowPrompt();
          d.querySelector("#ba-prompt").value = ptxt;
          pushToFlowExtension({
            kind: "thumbnail",
            cid: ch.id,
            label: `${kind === "cover" ? "Ảnh bìa" : "Avatar"} ${plat.name} · ${ch.name}`,
            prompt: ptxt,
            flow_url: ch.config?.flow_url || "",
          });
        };
      }

      const applyPastedBrandFile = async (file) => {
        if (!file) return;
        const out = d.querySelector("#ba-out");
        if (out) out.innerHTML = '<div class="muted">⏳ Đang xử lý &amp; lưu ảnh…</div>';
        try {
          const dataUrl = await readFileAsDataUrl(file);
          const res = await callApi("/api/studio/draws/apply", "POST", {
            target: "brand",
            cid: ch.id,
            pid,
            kind,
            data_url: dataUrl,
            apply_all: !!d.querySelector("#ba-all")?.checked,
            push_youtube: !!d.querySelector("#ba-yt")?.checked,
            overlay_text: !!d.querySelector("#ba-overlay")?.checked,
            overlay_title: d.querySelector("#ba-title")?.value.trim() || ch.name,
            overlay_tagline: d.querySelector("#ba-tag")?.value.trim() || "",
          });
          if (res.platforms) (platState[ch.id] ||= { platforms: [], suggestions: {} }).platforms = res.platforms;
          await loadAndRenderMultiPlatform(ch.id, true);
          if (window.drawOverview && document.getElementById("ov-hero")) window.drawOverview(ch);
          notify(res.youtube_note || `Đã lưu ${kind === "cover" ? "ảnh bìa" : "Avatar"} từ Flow!`);
          d.close();
        } catch (e) {
          if (out) out.innerHTML = `<div class="note warn"><div>${esc(e.message)}</div></div>`;
        }
      };

      const bpz = d.querySelector("#ba-paste-zone");
      if (bpz) {
        bpz.addEventListener("paste", (e) => {
          const it = [...(e.clipboardData?.items || [])].find((x) => x.type.startsWith("image/"));
          if (it) { e.preventDefault(); applyPastedBrandFile(it.getAsFile()); }
        });
      }
      const bff = d.querySelector("#ba-flow-file");
      if (bff) bff.onchange = (e) => applyPastedBrandFile(e.target.files?.[0]);

      const goBtn = d.querySelector("#ba-go");
      if (goBtn) {
        goBtn.onclick = async () => {
          goBtn.disabled = true;
          const out = d.querySelector("#ba-out");
          out.innerHTML = '<div class="muted">⏳ Đang gửi vẽ…</div>';
          try {
            const wf = d.querySelector("#ba-wf")?.value || studio.workflow;
            const r = await callApi(`/api/studio/channels/${ch.id}/platforms/${pid}/art/generate`, "POST", {
              kind,
              source: isFlow ? "flow_auto" : pickedSource,
              workflow: wf,
              prompt: d.querySelector("#ba-prompt")?.value.trim() || "",
              apply_all: !!d.querySelector("#ba-all")?.checked,
              push_youtube: !!d.querySelector("#ba-yt")?.checked,
              overlay_text: !!d.querySelector("#ba-overlay")?.checked,
              overlay_title: d.querySelector("#ba-title")?.value.trim() || ch.name,
              overlay_tagline: d.querySelector("#ba-tag")?.value.trim() || "",
            });
            const tid = r.task_id;
            while (d.open) {
              await new Promise((ok) => setTimeout(ok, 2200));
              const st = await callApi(`/api/studio/platforms/art/tasks/${tid}`);
              if (st.status === "running") {
                out.innerHTML = `<div class="muted">⏳ Đang vẽ (${Math.round(st.elapsed || 0)}s)…</div>`;
                continue;
              }
              goBtn.disabled = false;
              if (st.status !== "done") {
                out.innerHTML = `<div class="note warn"><div><b>Lỗi:</b> ${esc(st.error || "Không vẽ được.")}</div></div>`;
                return;
              }
              out.innerHTML = `<div style="margin-top:6px"><img src="${esc(st.url)}" alt="" style="max-width:100%;max-height:220px;border-radius:10px;border:1px solid var(--border)"></div>
                <div class="muted" style="margin-top:4px">✓ Đã lưu thành công! ${esc(st.youtube_note || "")}</div>`;
              await loadAndRenderMultiPlatform(ch.id, true);
              if (window.drawOverview && document.getElementById("ov-hero")) window.drawOverview(ch);
              notify(st.youtube_note || `Đã tạo xong ${kind === "cover" ? "Ảnh bìa" : "Avatar"}!`);
              return;
            }
          } catch (e) {
            goBtn.disabled = false;
            out.innerHTML = `<div class="note warn"><div>${esc(e.message)}</div></div>`;
          }
        };
      }
    };

    d.addEventListener("close", () => d.remove());
    document.body.appendChild(d);
    drawModal();
    d.showModal();
  }

  // ------------------------------------------------------------------ 6. Queue Page Enhancements: Picbatch + Kanban 4-Column View
  let queueMode = localStorage.getItem("vf-q-mode") || "list"; // "list" | "kanban"
  let picbatchState = null;

  async function enhanceQueuePage(el) {
    const card = el?.querySelector(".card");
    if (!card) return;
    const head = card.querySelector(".head");
    if (head && !head.querySelector(".q-view-seg")) {
      const seg = document.createElement("div");
      seg.className = "row q-view-seg";
      seg.style.cssText = "gap:6px;flex:0 0 auto";
      seg.innerHTML = `<button type="button" class="btn small${queueMode === "list" ? " primary" : ""}" data-qm="list">☰ Danh sách</button>
        <button type="button" class="btn small${queueMode === "kanban" ? " primary" : ""}" data-qm="kanban">▦ Kanban 4 cột</button>`;
      head.appendChild(seg);
      seg.onclick = (e) => {
        const b = e.target.closest("[data-qm]");
        if (!b) return;
        queueMode = b.dataset.qm;
        try { localStorage.setItem("vf-q-mode", queueMode); } catch {}
        seg.querySelectorAll("[data-qm]").forEach((x) => x.classList.toggle("primary", x === b));
        applyQueueMode();
      };
    }

    if (!card.querySelector("#vf-picbatch-bar")) {
      const pb = document.createElement("div");
      pb.id = "vf-picbatch-bar";
      card.insertBefore(pb, card.querySelector("#vfilter"));
      refreshPicbatchBar();
    }
    applyQueueMode();
  }

  async function refreshPicbatchBar() {
    const pb = document.getElementById("vf-picbatch-bar");
    if (!pb) return;
    try {
      picbatchState = await callApi("/api/picbatch");
    } catch {
      return;
    }
    if (!document.getElementById("vf-picbatch-bar")) return;
    const d = picbatchState || {};
    const waiting = (d.videos || []).length;
    const running = !!d.running;
    if (!waiting && !running) {
      pb.innerHTML = "";
      return;
    }
    pb.innerHTML = `<div class="vf-picbatch">
      <div>
        <b>🖼 Chạy ảnh theo lô (Picbatch)</b>
        <span class="muted"> · ${running ? `Đang chạy lô (${esc(d.step || "vẽ ảnh")})` : `${waiting} video sẵn sàng gom vẽ ảnh 1 lượt trên GPU`}</span>
      </div>
      <div style="display:flex;gap:6px">
        ${running
          ? `<button type="button" class="btn small danger" id="pb-stop">Dừng lô</button>`
          : `<button type="button" class="btn small primary" id="pb-run">⚡ Gom chạy lô ${waiting} video</button>`}
      </div>
    </div>`;
    if (pb.querySelector("#pb-run")) {
      pb.querySelector("#pb-run").onclick = async (ev) => {
        ev.currentTarget.disabled = true;
        try {
          await callApi("/api/picbatch/run", "POST", {});
          notify("Đã bắt đầu chạy lô ảnh!");
          refreshPicbatchBar();
        } catch (e) {
          notify(e.message, 5000, true);
          ev.currentTarget.disabled = false;
        }
      };
    }
    if (pb.querySelector("#pb-stop")) {
      pb.querySelector("#pb-stop").onclick = async (ev) => {
        ev.currentTarget.disabled = true;
        try {
          await callApi("/api/picbatch/stop", "POST", {});
          notify("Đã gửi lệnh dừng lô.");
          refreshPicbatchBar();
        } catch (e) {
          notify(e.message, 5000, true);
        }
      };
    }
  }

  function applyQueueMode() {
    const vlist = document.getElementById("vlist");
    const vfilter = document.getElementById("vfilter");
    if (!vlist || window.route?.page !== "queue") return;
    let kb = document.getElementById("vf-kanban-board");
    if (queueMode !== "kanban") {
      if (kb) kb.remove();
      if (vfilter) vfilter.hidden = false;
      vlist.hidden = false;
      return;
    }
    if (vfilter) vfilter.hidden = true;
    vlist.hidden = true;
    if (!kb) {
      kb = document.createElement("div");
      kb.id = "vf-kanban-board";
      kb.className = "vf-kanban";
      vlist.after(kb);
    }
    renderKanbanBoard(kb);
  }

  function renderKanbanBoard(kb) {
    if (!kb) return;
    const vids = window.S?.videos || [];
    const cols = [
      ["queued", "📝 Hàng chờ", vids.filter((v) => v.status === "queued")],
      ["running", "⚙️ Đang sản xuất", vids.filter((v) => ["running", "uploading"].includes(v.status))],
      ["review", "👀 Chờ bạn duyệt", vids.filter((v) => ["script_review", "refs", "music", "gate", "review"].includes(v.status))],
      ["rest", "📅 Hẹn giờ & Lỗi", vids.filter((v) => ["scheduled", "error"].includes(v.status))],
    ];
    const chById = Object.fromEntries((window.S?.channels || []).map((c) => [c.id, c]));
    kb.innerHTML = cols
      .map(
        ([, title, items]) => `<div class="vf-kcol">
          <div class="vf-kcol-head"><span>${title}</span><span class="badge">${items.length}</span></div>
          ${items.length
            ? items
                .slice(0, 40)
                .map((v) => {
                  const ch = chById[v.channel_id];
                  const st = window.STATUS?.[v.status] || [v.status, ""];
                  return `<div class="vf-kcard" data-kvid="${v.id}">
                    <div style="font-weight:600;font-size:13px;line-height:1.35"><span class="muted">#${v.id}</span> ${esc(v.title || v.topic || "(Đang chọn chủ đề)")}</div>
                    <div class="muted" style="font-size:11.5px">${ch ? chanTitleHtml(ch) : ""}</div>
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
                      <span class="badge ${st[1]}">${esc(st[0])}</span>
                      ${v.status === "running" ? `<small class="muted">${Math.round((v.progress || 0) * 100)}%</small>` : ""}
                    </div>
                  </div>`;
                })
                .join("")
            : '<div class="muted" style="font-size:12px">Trống</div>'}
        </div>`
      )
      .join("");
    kb.onclick = (e) => {
      const card = e.target.closest("[data-kvid]");
      if (card && window.openDetail) window.openDetail(+card.dataset.kvid);
    };
  }

  // ------------------------------------------------------------------ 7. Smart Douyin/Bilibili Source Recommender
  async function injectSourceRecommender(el, ch) {
    if (!el || !ch || !["vietsub", "audiostory"].includes(ch.config?.content_type)) return;
    const firstCard = el.querySelector(".card");
    if (!firstCard || el.querySelector("#vf-src-rec")) return;
    const box = document.createElement("div");
    box.id = "vf-src-rec";
    box.className = "card";
    box.innerHTML = `<div class="head"><h2 style="margin:0">🔥 Đề xuất nguồn hiệu suất cao</h2><span class="muted">Xếp hạng theo lượt xem &amp; tương tác các tập đã đăng</span></div><div class="muted">Đang phân tích hiệu suất các nguồn…</div>`;
    firstCard.after(box);
    try {
      const r = await callApi(`/api/studio/channels/${ch.id}/sources/recommend`);
      const recs = r.recommendations || [];
      if (!recs.length) {
        box.remove();
        return;
      }
      box.innerHTML = `<div class="head"><h2 style="margin:0">🔥 Đề xuất nguồn nên quét tiếp</h2><span class="badge ok">${recs.length} nguồn</span></div>
        <div class="vf-src-grid">
          ${recs
            .slice(0, 6)
            .map(
              (g) => `<div class="vf-src-card">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px">
                  <b>${esc(g.name || `Nguồn #${(g.index ?? 0) + 1}`)}</b>
                  <span class="badge ${g.remaining > 0 ? "ok" : ""}">${g.remaining != null ? `còn ${g.remaining} tập` : "sẵn sàng"}</span>
                </div>
                <div class="muted" style="font-size:12px">${esc(g.reason || "")}</div>
                <div style="display:flex;justify-content:space-between;align-items:center;margin-top:2px">
                  <small class="muted">TB ${Number(g.avg_views || 0).toLocaleString("vi-VN")} xem/tập</small>
                  ${g.index != null && g.remaining !== 0
                    ? `<button type="button" class="btn small primary" data-pick-rec="${g.index}">Chọn quét nguồn này</button>`
                    : ""}
                </div>
              </div>`
            )
            .join("")}
        </div>`;
      box.querySelectorAll("[data-pick-rec]").forEach((b) => {
        b.onclick = () => {
          const pick = document.getElementById("vs-pick");
          if (pick) pick.value = String(b.dataset.pickRec);
          const cardBtn = document.querySelector(`.vs-card[data-v="${b.dataset.pickRec}"]`);
          if (cardBtn) cardBtn.click();
          notify("Đã chọn nguồn đề xuất! Bấm nút Quét ở thẻ trên để lấy tập tiếp theo.");
        };
      });
    } catch {
      box.remove();
    }
  }

  // ------------------------------------------------------------------ 8. Video Detail Enhancements (Flow Wait, Multilingual Clone, Multi-Source Draw)
  function openCloneVideoModal(v) {
    const others = (window.S?.channels || []).filter((c) => c.id !== v.channel_id);
    if (!others.length) return notify("Cần có ít nhất 2 kênh để nhân bản video sang kênh ngôn ngữ khác.", 5000, true);
    const d = document.createElement("dialog");
    d.className = "vf-dlg";
    d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(460px,calc(100vw - 24px));max-width:none";
    d.innerHTML = `<div class="card" style="margin:0">
      <div class="head" style="margin-bottom:8px">
        <h2 style="margin:0">🌐 Nhân bản sang kênh ngôn ngữ khác</h2>
        <button type="button" class="btn icon-only small" data-close>×</button>
      </div>
      <div class="muted" style="font-size:13px">AI tự dịch &amp; chuyển ngữ kịch bản của <b>${esc(v.title || v.topic || "#" + v.id)}</b> sang ngôn ngữ và giọng đọc của kênh đích.</div>
      <label for="cl-target-cid" style="margin-top:12px;display:block;font-weight:600">Chọn kênh đích</label>
      <select id="cl-target-cid" style="margin-top:4px">
        ${others.map((c) => `<option value="${c.id}">${esc(c.name)}${c.config?.name_vi ? ` (${esc(c.config.name_vi)})` : ""} — ${esc(window.S?.languages?.[c.config?.language]?.label || c.config?.language)}</option>`).join("")}
      </select>
      <label class="check" style="margin-top:10px"><input type="checkbox" id="cl-keep-vis" checked> Tái sử dụng bố cục cảnh / ảnh gốc nếu phù hợp (tiết kiệm GPU)</label>
      <div class="row" style="justify-content:flex-end;gap:8px;margin-top:14px">
        <button type="button" class="btn" data-close>Huỷ</button>
        <button type="button" class="btn primary" id="cl-go">🌐 Nhân bản &amp; Đưa vào hàng đợi</button>
      </div>
    </div>`;
    d.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => d.close(); });
    d.querySelector("#cl-go").onclick = async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const targetCid = +d.querySelector("#cl-target-cid").value;
        const r = await callApi(`/api/videos/${v.id}/clone`, "POST", {
          channel_id: targetCid,
          reuse_images: !!d.querySelector("#cl-keep-vis")?.checked,
        });
        d.close();
        if (window.pollVideos) await window.pollVideos();
        notify(`Đã nhân bản thành video #${r.id || "mới"}!`, 5000);
      } catch (e) {
        notify("Không nhân bản được: " + e.message, 6000, true);
        btn.disabled = false;
      }
    };
    d.addEventListener("close", () => d.remove());
    document.body.appendChild(d);
    d.showModal();
  }

  function enhanceVideoDetail(v, ch, sb) {
    const box = document.getElementById("modal-box");
    if (!box || !v) return;

    // 1. Top action buttons next to "Duyệt nhanh": Clone, Flow Extension Push, Multi-Source Thumbnail Draw
    const head = box.querySelector(".d-head");
    if (head && !head.querySelector("[data-vf-clone]")) {
      const wrap = document.createElement("span");
      wrap.className = "fit";
      wrap.style.cssText = "display:inline-flex;gap:6px;flex-wrap:wrap";
      wrap.innerHTML = `${sb ? `<button type="button" class="btn small" data-vf-clone title="Dịch & nhân bản tập này sang kênh ngôn ngữ khác">🌐 Nhân bản đa ngôn ngữ</button>` : ""}
        <button type="button" class="btn small" data-vf-thumb-studio title="Vẽ ảnh bìa video bằng Máy mượn, Flow, HF Token, GPU thuê…">🎨 Vẽ Thumbnail đa nguồn</button>
        <button type="button" class="btn small" data-vf-flow-ext title="Đẩy prompt sang Chrome Extension Google Flow (0 credit)">⚡ Google Flow</button>`;
      head.appendChild(wrap);

      if (wrap.querySelector("[data-vf-clone]")) {
        wrap.querySelector("[data-vf-clone]").onclick = () => openCloneVideoModal(v);
      }
      wrap.querySelector("[data-vf-thumb-studio]").onclick = () => {
        const p = sb?.thumbnail_prompt || v.title || v.topic || "";
        togglePromptDock(true, {
          target: "thumbnail",
          vid: v.id,
          cid: v.channel_id,
          aspect: ch?.config?.format === "short" ? "9:16" : "16:9",
          prompt: p,
          label: `Thumbnail video #${v.id}`,
        });
      };
      wrap.querySelector("[data-vf-flow-ext]").onclick = () => {
        const p = sb?.thumbnail_prompt || sb?.scenes?.[0]?.image_prompt || v.title || v.topic || "";
        pushToFlowExtension({
          kind: "thumbnail",
          vid: v.id,
          cid: v.channel_id,
          label: `Video #${v.id}: ${v.title || v.topic || ""}`,
          prompt: p,
          flow_url: ch?.config?.flow_url || "",
        });
      };
    }

    // 2. Flow Wait Banner (when video is waiting on manual Google Flow images/clips)
    const fw = v.meta?.flow_wait;
    if ((fw || /flow/i.test(v.step || "")) && ["gate", "refs", "review", "running", "queued"].includes(v.status) && !box.querySelector(".vf-flow-banner")) {
      const b = document.createElement("div");
      b.className = "vf-flow-banner";
      b.innerHTML = `<div>
          <b>🌐 Video đang kết hợp với Google Flow (0 credit)</b>
          <div class="muted" style="font-size:12.5px">${esc(fw?.note || v.step || "Đẩy từng cảnh hoặc tải đủ ảnh/clip từ Chrome Extension Google Flow rồi bấm Dựng tiếp.")}</div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <a class="btn small" href="${esc(ch?.config?.flow_url || "https://labs.google/fx/vi/tools/flow")}" target="_blank" rel="noopener">Mở Google Flow ↗</a>
          ${fw ? `<button type="button" class="btn primary small" id="vf-flow-cont">✓ Đủ ảnh/clip — Dựng tiếp</button>` : ""}
        </div>`;
      head?.after(b);
      const cont = b.querySelector("#vf-flow-cont");
      if (cont) {
        cont.onclick = async () => {
          cont.disabled = true;
          try {
            await callApi(`/api/ext/videos/${v.id}/continue`, "POST", {});
            notify("Đã xác nhận đủ tài nguyên từ Flow — video đang dựng tiếp!");
            if (window.pollVideos) await window.pollVideos();
            if (window.drawDetail) await window.drawDetail();
          } catch (e) {
            notify(e.message, 5000, true);
            cont.disabled = false;
          }
        };
      }
    }

    // 3. Per-scene "🎨 Vẽ đa nguồn / Flow" button inside #modal-box .scene rows
    const editable = ["review", "error", "cancelled", "script_review", "refs", "gate"].includes(v.status);
    if (editable && sb?.scenes?.length) {
      box.querySelectorAll(".scene[data-i]").forEach((row) => {
        if (row.querySelector("[data-studio-scene]")) return;
        const i = +row.dataset.i;
        const actRow = row.querySelector(".row");
        if (!actRow) return;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn small fit";
        btn.dataset.studioScene = String(i);
        btn.textContent = "🎨 Vẽ đa nguồn / Flow";
        btn.title = "Vẽ cảnh này bằng Máy mượn, Prompt thủ công Flow (+Ctrl+V), HF Token, GPU thuê…";
        btn.onclick = () => {
          const sc = sb.scenes[i] || {};
          const p = row.querySelector(".s-prompt")?.value || sc.image_prompt || sc.narration || "";
          togglePromptDock(true, {
            target: "scene",
            vid: v.id,
            idx: i,
            cid: v.channel_id,
            aspect: ch?.config?.format === "short" ? "9:16" : "16:9",
            prompt: p,
            label: `Cảnh ${i + 1} · Video #${v.id}`,
          });
        };
        const spacer = actRow.querySelector("span:last-child");
        spacer ? actRow.insertBefore(btn, spacer) : actRow.appendChild(btn);
      });
    }
  }

  // Enhance Cast page characters with Multi-Source / Flow portrait button
  function enhanceCastCard(ch) {
    const card = document.getElementById("cast-card");
    if (!card || !ch) return;
    card.querySelectorAll(".cast-char").forEach((sec) => {
      const makeBtn = sec.querySelector("[data-cast-make]");
      const acts = sec.querySelector(".cast-acts");
      if (!makeBtn || !acts || acts.querySelector("[data-studio-cast]")) return;
      const slug = makeBtn.dataset.castMake;
      const name = sec.querySelector("h3")?.textContent || slug;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn small";
      btn.dataset.studioCast = slug;
      btn.textContent = "🎨 Vẽ đa nguồn / Flow";
      btn.onclick = (e) => {
        e.stopPropagation();
        const look = sec.querySelector("[data-look]")?.value || "";
        const st = ch.config?.style_prompt || "";
        togglePromptDock(true, {
          target: "portrait",
          cid: ch.id,
          slug,
          aspect: "1:1",
          prompt: [look, st, "character portrait, centered head and shoulders, clean lighting"].filter(Boolean).join(", "),
          label: `Chân dung ${name} (${ch.name})`,
        });
      };
      acts.insertBefore(btn, makeBtn.nextSibling);
    });
  }

  // Inject Google Flow Chrome Extension install card on System page
  function enhanceSystemPage(el) {
    if (!el || el.querySelector("#vf-ext-guide")) return;
    const card = document.createElement("div");
    card.id = "vf-ext-guide";
    card.className = "card";
    card.innerHTML = `<div class="head">
        <h2 style="margin:0">🧩 Google Flow Chrome Extension (Vẽ ảnh &amp; clip 0 credit)</h2>
        <span class="badge ok">extensions/vf_flow_companion</span>
      </div>
      <div class="muted">
        Tiện ích đi kèm giúp đẩy Prompt + ảnh tham chiếu nhân vật sang <b>Google Flow (Nano Banana / Veo)</b> và tự tải ảnh/clip 0 credit về đúng cảnh của video mà không cần auto-click rủi ro.
      </div>
      <ol class="muted" style="margin:8px 0 0 18px;padding:0;line-height:1.65;font-size:13px">
        <li>Mở trình duyệt Chrome/Edge tại địa chỉ <code>chrome://extensions</code> và bật <b>Developer mode (Chế độ nhà phát triển)</b> ở góc phải.</li>
        <li>Bấm <b>Load unpacked (Tải tiện ích đã giải nén)</b> → trỏ tới thư mục <code>extensions/vf_flow_companion</code> trong thư mục cài đặt Video Factory.</li>
        <li>Khi tạo video hoặc bấm <b>⚡ Đẩy sang Google Flow</b>, mở tab Flow và bấm nút trên Extension để điền Prompt &amp; gửi ảnh về tự động.</li>
      </ol>`;
    el.prepend(card);
  }

  // Periodic background lease countdown refresh (every 30s when visible)
  setInterval(() => {
    if (!document.hidden) refreshLeasesAndCatalog(false);
  }, 30000);

  // Boot after DOM & initial state
  window.addEventListener("DOMContentLoaded", () => {
    syncTopbarDockBtn();
    setTimeout(() => refreshLeasesAndCatalog(true), 700);
  });

  window.VFLegacyPlus = {
    COUNTRIES,
    countryCodeOf,
    flagHtml,
    chanTitleHtml,
    ensureOpportunities,
    oppBadgeHtml,
    getOpp: (cid) => oppCache.byId[cid] || null,
    getOppList: () => oppCache.items || [],
    openBorrowModal,
    renderPeersPanel,
    togglePromptDock,
    refreshLeasesAndCatalog,
    loadAndRenderMultiPlatform,
    openBrandArtModal,
    enhanceQueuePage,
    refreshPicbatchBar,
    applyQueueMode,
    injectSourceRecommender,
    enhanceVideoDetail,
    enhanceCastCard,
    enhanceSystemPage,
    pushToFlowExtension,
  };
})();
