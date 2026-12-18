/* Home View: Action Triage Inbox + Multi-Channel Opportunity Leaderboard */
import { $, $$, S, WAITING_STATUSES, ACTIVE_STATUSES, STATUS_META, esc, fmtNum, langName, myChannels, channelById, videosOf } from "../api.js";

const filters = { q: "", lang: "", type: "", platform: "", sort: "opportunity" };

const CONTENT_TYPES = {
  facts: "Kiến thức / Explainer",
  story: "Phim truyện AI",
  book: "Chuyển thể sách",
  news: "Tin tức",
  vietsub: "Vietsub / Douyin",
  audiostory: "Truyện Audio",
};

function platformBadges(plats) {
  const active = (plats || []).filter((p) => p.connected || p.enabled);
  if (!active.length) return '<span class="plat-dot">Chưa liên kết</span>';
  return active.map((p) =>
    `<span class="plat-dot ${p.connected ? "on" : ""}" title="${esc(p.name)}${p.handle ? " · " + esc(p.handle) : ""}"><i style="background:${p.color}"></i>${esc(p.name)}</span>`
  ).join("");
}

export function renderHome(root, nav) {
  const chans = myChannels();
  const oppMap = new Map((S.opportunities || []).map((o) => [o.channel_id, o]));
  const allVids = S.videos || [];
  const waiting = allVids.filter((v) => WAITING_STATUSES.has(v.status));
  const active = allVids.filter((v) => ACTIVE_STATUSES.has(v.status) || v.status === "queued");
  const sched = allVids.filter((v) => v.status === "scheduled");
  const totalViews = chans.reduce((sum, c) => sum + Number(oppMap.get(c.id)?.views ?? c.yt?.views ?? 0), 0);

  const langs = [...new Set(chans.map((c) => c.config?.language).filter(Boolean))];
  const types = [...new Set(chans.map((c) => c.config?.content_type || "facts"))];

  root.innerHTML = `
    <div class="between" style="margin-bottom:16px">
      <div>
        <h1>Trung tâm điều hành Kênh</h1>
        <div class="muted">Xếp hạng kênh theo điểm cơ hội (RPM · tăng trưởng · độ sẵn sàng) và quản lý đa nền tảng.</div>
      </div>
      <div class="row">
        <button class="btn" id="btn-go-ext" title="Hướng dẫn cài Chrome Extension cho Google Flow">🧩 Flow Extension</button>
        <button class="btn primary" id="btn-new-ch">+ Tạo kênh mới</button>
      </div>
    </div>

    <div class="kpis">
      <div class="kpi"><div class="kpi-val">${chans.length}</div><div class="kpi-lbl">Tổng số kênh</div></div>
      <div class="kpi"><div class="kpi-val" style="color:${waiting.length ? "var(--warn)" : "inherit"}">${waiting.length}</div><div class="kpi-lbl">Video cần bạn duyệt</div></div>
      <div class="kpi"><div class="kpi-val" style="color:var(--info)">${active.length}</div><div class="kpi-lbl">Đang sản xuất / chờ lượt</div></div>
      <div class="kpi"><div class="kpi-val">${sched.length}</div><div class="kpi-lbl">Đã hẹn giờ đăng</div></div>
      <div class="kpi"><div class="kpi-val">${fmtNum(totalViews)}</div><div class="kpi-lbl">Tổng lượt xem</div></div>
    </div>

    ${waiting.length ? `
    <section class="card" style="border-color:rgba(245,158,11,.45);margin-bottom:16px">
      <div class="card-head">
        <div class="row"><h2>Cần bạn quyết định ngay</h2><span class="badge warn">${waiting.length} việc</span></div>
        <button class="btn small" id="btn-open-queue">Mở bảng Hàng đợi →</button>
      </div>
      <div class="stack" style="gap:8px">
        ${waiting.slice(0, 5).map((v) => {
          const [stLbl, stCls] = STATUS_META[v.status] || [v.status, ""];
          const ch = channelById(v.channel_id);
          return `<div class="between" style="padding:8px 10px;border-radius:8px;background:var(--surface-2);border:1px solid var(--border)">
            <div style="min-width:0">
              <div style="font-weight:650;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">#${v.id} · ${esc(v.title || v.topic || "Video chưa đặt tên")}</div>
              <div class="tiny">${esc(ch?.name || "")} · <span class="badge ${stCls}">${esc(stLbl)}</span>${v.error ? ` · <span style="color:var(--danger)">${esc(String(v.error).slice(0, 90))}</span>` : ""}</div>
            </div>
            <button class="btn small primary" data-open-vid="${v.id}">Xử lý ngay</button>
          </div>`;
        }).join("")}
      </div>
    </section>` : ""}

    <section class="card">
      <div class="card-head">
        <div>
          <h2>Xếp hạng Cơ hội Kênh</h2>
          <div class="tiny">Ưu tiên làm video cho các kênh hạng S / A có RPM cao và đà tăng tốt.</div>
        </div>
        <div class="row">
          <button class="btn small ${filters.sort === "opportunity" ? "primary" : ""}" data-sort="opportunity">★ Cơ hội cao nhất</button>
          <button class="btn small ${filters.sort === "waiting" ? "primary" : ""}" data-sort="waiting">Cần duyệt</button>
          <button class="btn small ${filters.sort === "views" ? "primary" : ""}" data-sort="views">Nhiều view</button>
        </div>
      </div>

      <div class="toolbar">
        <input class="grow" id="home-q" value="${esc(filters.q)}" placeholder="Tìm nhanh tên kênh, chủ đề ngách…">
        <select id="home-lang">
          <option value="">Mọi ngôn ngữ</option>
          ${langs.map((l) => `<option value="${esc(l)}" ${filters.lang === l ? "selected" : ""}>${esc(langName(l))}</option>`).join("")}
        </select>
        <select id="home-type">
          <option value="">Mọi loại kênh</option>
          ${types.map((t) => `<option value="${esc(t)}" ${filters.type === t ? "selected" : ""}>${esc(CONTENT_TYPES[t] || t)}</option>`).join("")}
        </select>
        <select id="home-plat">
          <option value="">Mọi nền tảng</option>
          ${(S.platform_catalog || []).map((p) => `<option value="${esc(p.id)}" ${filters.platform === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
        </select>
      </div>

      <div id="opp-list" class="opp-list"></div>
    </section>
  `;

  const drawList = () => {
    const q = filters.q.trim().toLowerCase();
    let rows = chans.map((c) => {
      const opp = oppMap.get(c.id) || {
        score: 40, tier: "C", parts: { rpm: 10, momentum: 10, strategy: 10, health: 10 },
        views: c.yt?.views || 0, today_views: 0, waiting: 0, running: 0, errors: 0, reasons: [], next_action: "Mở kênh",
      };
      return { ch: c, opp, plats: c.platforms || [] };
    });
    if (q) rows = rows.filter(({ ch }) => (`${ch.name} ${ch.config?.niche || ""} ${ch.config?.topics || ""}`).toLowerCase().includes(q));
    if (filters.lang) rows = rows.filter(({ ch }) => ch.config?.language === filters.lang);
    if (filters.type) rows = rows.filter(({ ch }) => (ch.config?.content_type || "facts") === filters.type);
    if (filters.platform) rows = rows.filter(({ plats }) => plats.some((p) => p.id === filters.platform && (p.connected || p.enabled)));

    if (filters.sort === "waiting") rows.sort((a, b) => b.opp.waiting - a.opp.waiting || b.opp.score - a.opp.score);
    else if (filters.sort === "views") rows.sort((a, b) => b.opp.views - a.opp.views || b.opp.score - a.opp.score);
    else rows.sort((a, b) => b.opp.score - a.opp.score || b.opp.waiting - a.opp.waiting || b.opp.views - a.opp.views);

    const host = $("#opp-list", root);
    if (!rows.length) {
      host.innerHTML = '<div class="empty">Không có kênh nào khớp bộ lọc.</div>';
      return;
    }
    host.innerHTML = rows.map(({ ch, opp, plats }, idx) => {
      const m = videosOf(ch.id);
      const ctype = CONTENT_TYPES[ch.config?.content_type || "facts"] || ch.config?.content_type;
      return `<article class="opp-card" data-cid="${ch.id}">
        <div class="opp-score-col" title="RPM ${opp.parts.rpm}/30 · Đà tăng ${opp.parts.momentum}/30 · Chiến lược ${opp.parts.strategy}/20 · Sức khoẻ ${opp.parts.health}/20">
          <span class="tier tier-${opp.tier}">${opp.tier}</span>
          <div>
            <div class="opp-score-num">${opp.score}<span class="tiny">/100</span></div>
            <div class="tiny">#${idx + 1}</div>
          </div>
        </div>
        <div style="min-width:0">
          <div class="row" style="gap:8px">
            <strong style="font-size:15px">${esc(ch.name)}</strong>
            <span class="badge">${esc(langName(ch.config?.language))}</span>
            <span class="badge">${esc(ctype)}</span>
            ${ch.config?.explainer_graphics ? '<span class="badge primary">Bản đồ & Dữ liệu</span>' : ""}
          </div>
          <div class="tiny" style="margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(ch.config?.niche || "Chưa đặt mô tả ngách")}</div>
          <div class="opp-meta">${platformBadges(plats)}${(opp.reasons || []).slice(0, 2).map((r) => `<span class="badge info">${esc(r)}</span>`).join("")}</div>
        </div>
        <div class="opp-stats">
          <div class="stat-mini"><b>${fmtNum(opp.views)}</b><span>Lượt xem</span></div>
          <div class="stat-mini"><b>${m.length}</b><span>Video</span></div>
          <div class="stat-mini"><b style="color:${opp.waiting ? "var(--warn)" : "inherit"}">${opp.waiting}</b><span>Chờ duyệt</span></div>
        </div>
        <div class="row" style="justify-content:flex-end">
          <button class="btn small ${opp.waiting ? "warn" : "primary"}" data-go-ch="${ch.id}" data-tab="${opp.waiting ? "videos" : "overview"}">${esc(opp.next_action)}</button>
        </div>
      </article>`;
    }).join("");

    $$(".opp-card", host).forEach((card) => {
      card.onclick = (e) => {
        const btn = e.target.closest("[data-go-ch]");
        if (btn) return nav(`#/c/${btn.dataset.goCh}/${btn.dataset.tab || "overview"}`);
        nav(`#/c/${card.dataset.cid}/overview`);
      };
    });
  };

  drawList();
  $("#home-q", root).oninput = (e) => { filters.q = e.target.value; drawList(); };
  $("#home-lang", root).onchange = (e) => { filters.lang = e.target.value; drawList(); };
  $("#home-type", root).onchange = (e) => { filters.type = e.target.value; drawList(); };
  $("#home-plat", root).onchange = (e) => { filters.platform = e.target.value; drawList(); };
  $$("[data-sort]", root).forEach((b) => {
    b.onclick = () => {
      filters.sort = b.dataset.sort;
      $$("[data-sort]", root).forEach((x) => x.classList.toggle("primary", x === b));
      drawList();
    };
  });
  $("#btn-new-ch", root).onclick = () => nav("#/new-channel");
  $("#btn-go-ext", root).onclick = () => nav("#/system");
  if ($("#btn-open-queue", root)) $("#btn-open-queue", root).onclick = () => nav("#/queue");
  $$("[data-open-vid]", root).forEach((b) => { b.onclick = () => nav(`#/v/${b.dataset.openVid}`); });
}
