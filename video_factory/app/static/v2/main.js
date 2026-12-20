/* Video Factory Studio v2 — App Shell, Hash Router, Sidebar, Ctrl+K Command Palette & Live Polling */
import { $, $$, S, WAITING_STATUSES, ACTIVE_STATUSES, loadAll, refreshLive, esc, myChannels, channelById, videosOf, langName, chanNameText, channelCountry, flagSvg } from "./api.js";
import { renderHome } from "./views/home.js";
import { renderQueue } from "./views/queue.js";
import { renderChannelView, renderNewChannel } from "./views/channel.js";
import { renderVideoView } from "./views/video.js";
import { renderSystemPage, SETTING_GROUPS } from "./views/settings.js";
import { initMachines } from "./machines.js";

const appState = {
  route: "#/",
  sideFilter: "",
  activeCid: null,
  theme: localStorage.getItem("vf_theme") || "dark",
};

function applyTheme(t) {
  appState.theme = t;
  localStorage.setItem("vf_theme", t);
  if (t === "light") document.documentElement.setAttribute("data-theme", "light");
  else document.documentElement.removeAttribute("data-theme");
  const btn = $("#theme-btn");
  if (btn) btn.textContent = t === "light" ? "🌙 Tối" : "☀️ Sáng";
}

export function nav(hash) {
  const h = hash.startsWith("#") ? hash : `#${hash}`;
  document.body.classList.remove("menu-open");
  if (location.hash === h) renderRoute();
  else location.hash = h;
}

function parseRoute() {
  const raw = (location.hash || "#/").replace(/^#/, "");
  const [path] = raw.split("?");
  const parts = path.split("/").filter(Boolean);
  if (!parts.length) return { name: "home" };
  if (parts[0] === "queue") return { name: "queue" };
  if (parts[0] === "system") return { name: "system" };
  if (parts[0] === "new-channel") return { name: "new-channel" };
  if (parts[0] === "c" && parts[1]) return { name: "channel", cid: Number(parts[1]), tab: parts[2] || "overview" };
  if (parts[0] === "v" && parts[1]) return { name: "video", vid: Number(parts[1]), tab: parts[2] || "" };
  if (parts[0] === "review" && parts[1]) return { name: "video", vid: Number(parts[1]), tab: "scenes" };
  return { name: "home" };
}

function renderSidebar() {
  const r = parseRoute();
  const chans = myChannels();
  const oppMap = new Map((S.opportunities || []).map((o) => [o.channel_id, o]));
  const waitingTotal = (S.videos || []).filter((v) => WAITING_STATUSES.has(v.status)).length;
  const activeTotal = (S.videos || []).filter((v) => ACTIVE_STATUSES.has(v.status) || v.status === "queued").length;

  const q = appState.sideFilter.trim().toLowerCase();
  const sorted = [...chans]
    .sort((a, b) => (oppMap.get(b.id)?.score ?? 0) - (oppMap.get(a.id)?.score ?? 0))
    .filter((c) => !q || `${chanNameText(c)} ${channelCountry(c)} ${c.config?.language || ""} ${c.config?.niche || ""}`.toLowerCase().includes(q));

  const qBadge = $("#side-q-badge");
  if (qBadge) {
    const tot = waitingTotal + activeTotal;
    qBadge.textContent = tot;
    qBadge.className = `nav-badge ${waitingTotal ? "warn" : ""}`;
    qBadge.hidden = tot === 0;
  }

  $$("[data-nav]").forEach((el) => {
    const k = el.dataset.nav;
    const isAct = (k === "home" && r.name === "home")
      || (k === "queue" && r.name === "queue")
      || (k === "system" && r.name === "system");
    el.classList.toggle("active", isAct);
  });

  const list = $("#side-chans");
  if (!list) return;
  const countEl = $("#side-ch-count");
  if (countEl) countEl.textContent = String(chans.length);

  list.innerHTML = sorted.map((c) => {
    const o = oppMap.get(c.id);
    const w = videosOf(c.id).filter((v) => WAITING_STATUSES.has(v.status)).length;
    const active = r.name === "channel" && r.cid === c.id;
    const tierCol = o?.tier === "S" ? "#f59e0b" : o?.tier === "A" ? "#22c55e" : o?.tier === "B" ? "#38bdf8" : "#64718a";
    return `<a class="nav-item ${active ? "active" : ""}" href="#/c/${c.id}/overview" title="${esc(chanNameText(c))} · Cơ hội ${o?.score ?? 0}/100">
      <span style="width:8px;height:8px;border-radius:50%;background:${tierCol};flex:0 0 auto"></span>
      ${flagSvg(channelCountry(c), 11)}
      <span class="nav-lbl">${esc(chanNameText(c))}</span>
      ${w ? `<span class="nav-badge warn">${w}</span>` : (o ? `<span class="tiny num">${o.tier}</span>` : "")}
    </a>`;
  }).join("") || '<div class="tiny" style="padding:8px 10px">Không có kênh khớp.</div>';
}

function setCrumbs(html) {
  const el = $("#crumbs");
  if (el) el.innerHTML = html;
}

async function renderRoute() {
  const root = $("#view-root");
  if (!root) return;
  const r = parseRoute();
  appState.route = location.hash || "#/";
  renderSidebar();

  if (r.name === "home") {
    appState.activeCid = null;
    setCrumbs("Trung tâm Kênh & Cơ hội");
    renderHome(root, nav);
  } else if (r.name === "queue") {
    setCrumbs('<a href="#/">Xưởng</a> / Hàng đợi Kanban');
    renderQueue(root, nav);
  } else if (r.name === "system") {
    setCrumbs('<a href="#/">Xưởng</a> / Hệ thống & Chrome Extension');
    renderSystemPage(root);
  } else if (r.name === "new-channel") {
    setCrumbs('<a href="#/">Xưởng</a> / Tạo kênh mới');
    renderNewChannel(root, nav);
  } else if (r.name === "channel") {
    appState.activeCid = r.cid;
    const ch = channelById(r.cid);
    setCrumbs(`<a href="#/">Xưởng</a> / ${esc(ch?.name || "Kênh #" + r.cid)}`);
    renderChannelView(root, r.cid, r.tab, nav);
  } else if (r.name === "video") {
    const v = (S.videos || []).find((x) => x.id === r.vid);
    const ch = v ? channelById(v.channel_id) : null;
    if (ch) appState.activeCid = ch.id;
    setCrumbs(`<a href="#/">Xưởng</a> / ${ch ? `<a href="#/c/${ch.id}/videos">${esc(ch.name)}</a> / ` : ""}Video #${r.vid}`);
    await renderVideoView(root, r.vid, r.tab, nav);
  }
}

/* ---- Ctrl+K Global Command Palette ---- */
function openCommandPalette() {
  if ($("#cmd-backdrop")) return;
  const backdrop = document.createElement("div");
  backdrop.id = "cmd-backdrop";
  backdrop.className = "cmd-backdrop";
  backdrop.innerHTML = `
    <div class="cmd-box">
      <input class="cmd-input" id="cmd-inp" placeholder="Tìm kênh, video, thông số (vd: giọng, flow, lịch đăng, douyin) hoặc lệnh…">
      <div class="cmd-list" id="cmd-list"></div>
      <div class="between" style="padding:8px 14px;border-top:1px solid var(--border);font-size:11.5px;color:var(--text-3)">
        <span>↑↓ Di chuyển · Enter Mở · Esc Đóng</span>
        <span>Studio v2</span>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);
  const inp = $("#cmd-inp", backdrop);
  const listEl = $("#cmd-list", backdrop);
  let idx = 0;
  let items = [];

  const close = () => backdrop.remove();
  backdrop.onclick = (e) => { if (e.target === backdrop) close(); };

  const oppMap = new Map((S.opportunities || []).map((o) => [o.channel_id, o]));
  const defaultCid = () => appState.activeCid
    || (S.opportunities?.[0]?.channel_id)
    || (myChannels()[0]?.id);

  const buildItems = (qRaw) => {
    const q = qRaw.trim().toLowerCase();
    const out = [];

    const actions = [
      { title: "Trung tâm Kênh & Bảng xếp hạng Cơ hội", sub: "Trang chủ", kw: "home trang chu co hoi xep hang", go: () => nav("#/") },
      { title: "Hàng đợi sản xuất Kanban", sub: "Hàng đợi", kw: "queue hang doi kanban dang chay", go: () => nav("#/queue") },
      { title: "+ Tạo kênh mới", sub: "Thao tác", kw: "tao kenh moi new channel", go: () => nav("#/new-channel") },
      { title: "Hệ thống, API AI & Hướng dẫn Chrome Extension", sub: "Hệ thống", kw: "system he thong extension chrome flow key", go: () => nav("#/system") },
      { title: appState.theme === "light" ? "Chuyển sang giao diện Tối (Pro Studio Dark)" : "Chuyển sang giao diện Sáng (Light)", sub: "Giao diện", kw: "theme sang toi dark light", go: () => applyTheme(appState.theme === "light" ? "dark" : "light") },
      { title: "Mở giao diện cũ (/legacy)", sub: "Dự phòng", kw: "legacy cu backup", go: () => { location.href = "/legacy"; } },
    ];
    for (const a of actions) {
      if (!q || `${a.title} ${a.kw}`.toLowerCase().includes(q)) {
        out.push({ icon: "⚡", title: a.title, badge: a.sub, run: a.go });
      }
    }

    for (const c of myChannels()) {
      const o = oppMap.get(c.id);
      const hay = `${c.name} ${c.config?.language || ""} ${c.config?.niche || ""} ${c.config?.content_type || ""}`.toLowerCase();
      if (!q || hay.includes(q)) {
        out.push({
          icon: "📺",
          title: c.name,
          badge: `${langName(c.config?.language)} · ${o ? `Hạng ${o.tier} (${o.score})` : "Kênh"}`,
          run: () => nav(`#/c/${c.id}/overview`),
        });
      }
    }

    const vids = [...(S.videos || [])].sort((a, b) => Number(b.updated_at || 0) - Number(a.updated_at || 0));
    let vCount = 0;
    for (const v of vids) {
      if (vCount >= (q ? 10 : 5)) break;
      const ch = channelById(v.channel_id);
      const hay = `#${v.id} ${v.title || ""} ${v.topic || ""} ${ch?.name || ""} ${v.status}`.toLowerCase();
      if (!q || hay.includes(q)) {
        vCount++;
        out.push({
          icon: "🎬",
          title: `#${v.id} · ${v.title || v.topic || "Video"}`,
          badge: ch?.name || v.status,
          run: () => nav(`#/v/${v.id}`),
        });
      }
    }

    if (q) {
      const targetCid = defaultCid();
      for (const g of SETTING_GROUPS) {
        for (const f of g.fields) {
          if (`${f.label} ${f.key} ${f.kw || ""} ${g.title}`.toLowerCase().includes(q)) {
            out.push({
              icon: "⚙️",
              title: `Thông số: ${f.label}`,
              badge: g.title,
              run: () => {
                if (!targetCid) return nav("#/system");
                window.__settingSearch = f.label;
                nav(`#/c/${targetCid}/settings`);
              },
            });
          }
        }
      }
    }

    return out.slice(0, 24);
  };

  const render = () => {
    items = buildItems(inp.value);
    idx = Math.min(idx, Math.max(0, items.length - 1));
    listEl.innerHTML = items.length ? items.map((it, i) => `
      <div class="cmd-row ${i === idx ? "sel" : ""}" data-ci="${i}">
        <div class="row" style="gap:10px;min-width:0">
          <span>${it.icon}</span>
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:550">${esc(it.title)}</span>
        </div>
        <span class="badge">${esc(it.badge)}</span>
      </div>
    `).join("") : '<div class="empty" style="padding:22px">Không tìm thấy kết quả phù hợp.</div>';

    $$("[data-ci]", listEl).forEach((el) => {
      el.onclick = () => { const it = items[Number(el.dataset.ci)]; close(); it?.run(); };
    });
  };

  inp.oninput = () => { idx = 0; render(); };
  inp.onkeydown = (e) => {
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); idx = (idx + 1) % Math.max(1, items.length); render(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); idx = (idx - 1 + Math.max(1, items.length)) % Math.max(1, items.length); render(); }
    else if (e.key === "Enter" && items[idx]) { e.preventDefault(); const it = items[idx]; close(); it.run(); }
  };

  render();
  inp.focus();
}

async function boot() {
  applyTheme(appState.theme);

  $("#menu-btn")?.addEventListener("click", () => document.body.classList.toggle("menu-open"));
  $("#scrim")?.addEventListener("click", () => document.body.classList.remove("menu-open"));
  $("#cmd-trigger")?.addEventListener("click", openCommandPalette);
  initMachines();
  $("#theme-btn")?.addEventListener("click", () => applyTheme(appState.theme === "light" ? "dark" : "light"));
  $("#side-new-ch")?.addEventListener("click", () => nav("#/new-channel"));
  $("#side-filter")?.addEventListener("input", (e) => { appState.sideFilter = e.target.value; renderSidebar(); });

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openCommandPalette();
    }
  });
  window.addEventListener("hashchange", renderRoute);

  try {
    await loadAll();
  } catch (e) {
    $("#view-root").innerHTML = `<div class="empty card">Không kết nối được máy chủ Video Factory: ${esc(e.message)}</div>`;
    return;
  }
  await renderRoute();

  // Gentle live refresh every 6s for sidebar badges & Kanban queue (never wipes active form inputs)
  setInterval(async () => {
    if (document.hidden) return;
    await refreshLive();
    renderSidebar();
    const r = parseRoute();
    const focused = document.activeElement?.tagName;
    if (r.name === "queue" && focused !== "INPUT" && focused !== "TEXTAREA" && focused !== "SELECT") {
      renderQueue($("#view-root"), nav);
    }
  }, 6000);
}

boot();
