/* Home View: Action Triage Inbox + Multi-Channel Opportunity & Social Performance Leaderboard (YouTube + Facebook) */
import { $, $$, S, WAITING_STATUSES, ACTIVE_STATUSES, STATUS_META, api, runAction, loadAll, esc, fmtNum, langName, myChannels, channelById, videosOf, toast, chanName, chanNameText, countryLabel } from "../api.js";
import { platIcon } from "../icons.js";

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
    `<span class="plat-dot ${p.connected ? "on" : ""}" title="${esc(p.name)}${p.handle ? " · " + esc(p.handle) : ""}">${platIcon(p.id, 14)}${esc(p.name)}</span>`
  ).join("");
}

function sumVideoStats(vids) {
  let ytV = 0, ytL = 0, ytC = 0, fbV = 0, fbL = 0, fbC = 0;
  for (const v of vids) {
    const st = v.meta?.stats || {};
    ytV += Number(st.viewCount || 0);
    ytL += Number(st.likeCount || 0);
    ytC += Number(st.commentCount || 0);
    const fb = v.meta?.fb?.stats || {};
    fbV += Number(fb.views ?? v.meta?.fb?.views ?? 0);
    fbL += Number(fb.likes || 0);
    fbC += Number(fb.comments || 0);
  }
  return { ytV, ytL, ytC, fbV, fbL, fbC };
}

// The owner's machines (this one and those on Tailscale): card temperature and load, CPU, memory, disk, what each is
// doing with its progress - the old home page's board (app.js drawBoard), refreshed while the home page is open.
let hmTimer = null;
const hmTemp = (t) => (t == null ? "" : t >= 83 ? "bad" : t >= 72 ? "warn" : "ok");
const hmGb = (a, b) => (a == null ? "–" : `${a}${b ? `/${b}` : ""} GB`);
function hmState(m) {
  if (m.held) return [`Tải cao (${m.held}): tạm chưa giao việc`, "bad"];
  if (m.working) return ["Đang làm video", "warn"];
  if (m.doing?.length && !m.lent_to) return ["Đang làm việc", "warn"];
  if (m.lent_to) return [`Đang cho ${m.lent_to} mượn`, "warn"];
  return [m.lend === false ? "Rảnh · không cho mượn" : "Rảnh", "ok"];
}
function hmDoing(list) {
  if (!list?.length) return "";
  const secs = (n) => (n == null ? "" : n < 60 ? `${n} giây` : `${Math.floor(n / 60)} phút`);
  return `<div class="stack" style="gap:3px;margin-top:6px">${list.slice(0, 4).map((d) => `<div class="tiny" style="display:flex;gap:6px;align-items:center">
      <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(d.what)}</span>
      ${d.pct != null
        ? `<span style="width:70px;height:6px;border-radius:3px;background:var(--surface-2);overflow:hidden"><i style="display:block;height:100%;width:${Math.max(2, Math.min(100, d.pct))}%;background:var(--info)"></i></span><b>${d.pct}%</b>`
        : `<span class="muted">${d.secs != null ? "đã " + secs(d.secs) : "đang chạy"}</span>`}</div>`).join("")}${list.length > 4 ? `<div class="tiny muted">và ${list.length - 4} việc khác</div>` : ""}</div>`;
}
function hmDraw(rows) {
  const box = document.getElementById("hm-grid");
  if (!box) return;
  box.innerHTML = rows.map((m) => {
    const st = m.stats || {}, g = (st.gpus || [])[0], [say, cls] = hmState(m);
    return `<div class="card" style="padding:10px 12px;background:var(--surface-2)">
      <div class="between" style="gap:6px"><b>${esc(m.name)}</b>${m.me ? '<small class="muted">máy này</small>' : ""}<span class="badge ${cls}">${esc(say)}</span></div>
      ${g ? `<div class="tiny">${esc(String(g.name || "").replace(/^NVIDIA (GeForce )?/, ""))}</div>
        <div class="row" style="gap:14px;margin-top:4px">
          <span><b class="${hmTemp(g.temp)}">${g.temp != null ? Math.round(g.temp) : "–"}°C</b> <small class="tiny">card</small></span>
          <span><b>${g.util ?? "–"}%</b> <small class="tiny">card chạy</small></span>
          <span><b>${g.mem_used_gb ?? "–"}/${g.mem_total_gb ?? "–"}</b> <small class="tiny">GB card</small></span>
        </div>`
        : `<div class="tiny muted">${m.stats ? "Không đọc được card đồ hoạ" : "Online, chưa đọc được thông số (máy chạy bản cũ)"}</div>`}
      ${m.stats ? `<div class="tiny" style="margin-top:4px">CPU ${st.cpu ?? "–"}%${st.cpu_temp != null ? ` · ${st.cpu_temp}°C` : ""} · RAM ${hmGb(st.ram_used_gb, st.ram_total_gb)} · ổ trống ${hmGb(st.disk_free_gb)}</div>` : ""}
      ${hmDoing(m.doing)}
    </div>`;
  }).join("") || '<div class="tiny">Chưa thấy máy nào.</div>';
}
async function hmLoad() {
  if (!document.getElementById("hm-grid")) { clearInterval(hmTimer); hmTimer = null; return; }
  try {
    const got = await api("/api/peers/board");
    hmDraw(got.machines || []);
    const at = document.getElementById("hm-at");
    if (at) at.textContent = "cập nhật " + new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch { /* the next round tries again */ }
}

export function renderHome(root, nav) {
  const chans = myChannels();
  const oppMap = new Map((S.opportunities || []).map((o) => [o.channel_id, o]));
  const allVids = S.videos || [];
  const waiting = allVids.filter((v) => WAITING_STATUSES.has(v.status));
  const active = allVids.filter((v) => ACTIVE_STATUSES.has(v.status) || v.status === "queued");

  let totalViews = 0, totalYtViews = 0, totalFbViews = 0;
  let todayViews = 0, monthViews = 0;
  let totalSubs = 0, todaySubs = 0;
  let totalLikes = 0, totalComments = 0;

  for (const c of chans) {
    const o = oppMap.get(c.id);
    const fbFallback = sumVideoStats(videosOf(c.id));
    const yv = Number(o?.yt_views ?? c.yt?.views ?? fbFallback.ytV ?? 0);
    const fv = Number(o?.fb_views ?? fbFallback.fbV ?? 0);
    totalYtViews += yv;
    totalFbViews += fv;
    totalViews += Number(o?.views ?? (yv + fv));
    todayViews += Number(o?.today_views ?? c.yt?.today ?? 0);
    monthViews += Number(o?.month_views ?? 0);
    totalSubs += Number(o?.subs ?? c.yt?.subs ?? 0);
    todaySubs += Number(o?.subs_today ?? 0);
    totalLikes += Number(o?.likes ?? ((c.yt?.likes ?? fbFallback.ytL) + fbFallback.fbL));
    totalComments += Number(o?.comments ?? ((c.yt?.comments ?? fbFallback.ytC) + fbFallback.fbC));
  }

  const langs = [...new Set(chans.map((c) => c.config?.language).filter(Boolean))];
  const types = [...new Set(chans.map((c) => c.config?.content_type || "facts"))];

  root.innerHTML = `
    <div class="between" style="margin-bottom:16px">
      <div>
        <h1>Trung tâm điều hành Kênh & Số liệu</h1>
        <div class="muted">Theo dõi trực tiếp Lượt xem, Người đăng ký, Thích, Bình luận trên YouTube & Facebook và xếp hạng cơ hội kênh.</div>
      </div>
      <div class="row">
        <button class="btn" id="btn-refresh-social" title="Quét lại số liệu View, Sub, Like, Comment mới nhất của các kênh đã nối">🔄 Cập nhật số liệu YT & FB</button>
        <button class="btn" id="btn-go-ext" title="Hướng dẫn cài Chrome Extension cho Google Flow">🧩 Flow Extension</button>
        <button class="btn primary" id="btn-new-ch">+ Tạo kênh mới</button>
      </div>
    </div>

    <div class="kpis kpis-6">
      <div class="kpi">
        <div class="kpi-val">${chans.length}</div>
        <div class="kpi-lbl">Tổng số kênh · <span style="color:var(--info)">${active.length} đang chạy</span></div>
      </div>
      <div class="kpi">
        <div class="kpi-val" style="color:${waiting.length ? "var(--warn)" : "inherit"}">${waiting.length}</div>
        <div class="kpi-lbl">Video chờ bạn duyệt</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">${fmtNum(totalSubs)}</div>
        <div class="kpi-lbl">Người đăng ký${todaySubs > 0 ? ` · <b style="color:var(--ok)">+${fmtNum(todaySubs)} hôm nay</b>` : ""}</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">${fmtNum(totalViews)}</div>
        <div class="kpi-lbl">Tổng View (YT ${fmtNum(totalYtViews)}${totalFbViews ? ` · FB ${fmtNum(totalFbViews)}` : ""})</div>
      </div>
      <div class="kpi">
        <div class="kpi-val" style="color:${todayViews > 0 ? "var(--ok)" : "inherit"}">${todayViews > 0 ? "+" : ""}${fmtNum(todayViews)}</div>
        <div class="kpi-lbl">View hôm nay${monthViews > 0 ? ` · +${fmtNum(monthViews)} tháng này` : ""}</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">${fmtNum(totalLikes)} <span class="tiny" style="font-weight:500">/</span> ${fmtNum(totalComments)}</div>
        <div class="kpi-lbl">👍 Lượt thích / 💬 Bình luận</div>
      </div>
    </div>

    <section class="card" id="home-machines" style="margin-bottom:16px">
      <div class="card-head">
        <div class="row"><h2>Máy của bạn</h2><small class="tiny" id="hm-at"></small></div>
      </div>
      <div class="hm-grid" id="hm-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px"><div class="tiny">Đang đọc thông số các máy…</div></div>
    </section>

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
          <h2>Bảng Hiệu suất & Cơ hội Kênh (YouTube · Facebook)</h2>
          <div class="tiny">Bấm vào từng kênh để xem chi tiết Biểu đồ 28 ngày, Video & Shorts, Bình luận và Quảng cáo Facebook.</div>
        </div>
        <div class="row" style="gap:5px">
          <button class="btn small ${filters.sort === "opportunity" ? "primary" : ""}" data-sort="opportunity">★ Cơ hội</button>
          <button class="btn small ${filters.sort === "views" ? "primary" : ""}" data-sort="views">👁️ Tổng View</button>
          <button class="btn small ${filters.sort === "today" ? "primary" : ""}" data-sort="today">📈 Hôm nay</button>
          <button class="btn small ${filters.sort === "subs" ? "primary" : ""}" data-sort="subs">👥 Sub</button>
          <button class="btn small ${filters.sort === "engagement" ? "primary" : ""}" data-sort="engagement">💬 Like & Cmt</button>
          <button class="btn small ${filters.sort === "waiting" ? "primary" : ""}" data-sort="waiting">⏳ Chờ duyệt</button>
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
      const vids = videosOf(c.id);
      const fbFallback = sumVideoStats(vids);
      const rawOpp = oppMap.get(c.id);
      const opp = rawOpp || {
        score: 40, tier: "C", parts: { rpm: 10, momentum: 10, strategy: 10, health: 10 },
        subs: c.yt?.subs ?? null, subs_today: 0,
        views: (c.yt?.views ?? fbFallback.ytV) + fbFallback.fbV,
        yt_views: c.yt?.views ?? fbFallback.ytV, fb_views: fbFallback.fbV,
        today_views: c.yt?.today || 0, month_views: 0,
        likes: (c.yt?.likes ?? fbFallback.ytL) + fbFallback.fbL,
        comments: (c.yt?.comments ?? fbFallback.ytC) + fbFallback.fbC,
        waiting: 0, running: 0, errors: 0, reasons: [], next_action: "Mở kênh",
      };
      return { ch: c, opp, plats: c.platforms || [], vids };
    });
    if (q) rows = rows.filter(({ ch }) => (`${chanNameText(ch)} ${ch.config?.country || ""} ${ch.config?.niche || ""} ${ch.config?.topics || ""}`).toLowerCase().includes(q));
    if (filters.lang) rows = rows.filter(({ ch }) => ch.config?.language === filters.lang);
    if (filters.type) rows = rows.filter(({ ch }) => (ch.config?.content_type || "facts") === filters.type);
    if (filters.platform) rows = rows.filter(({ plats }) => plats.some((p) => p.id === filters.platform && (p.connected || p.enabled)));

    if (filters.sort === "waiting") rows.sort((a, b) => b.opp.waiting - a.opp.waiting || b.opp.score - a.opp.score);
    else if (filters.sort === "views") rows.sort((a, b) => (b.opp.views || 0) - (a.opp.views || 0) || b.opp.score - a.opp.score);
    else if (filters.sort === "today") rows.sort((a, b) => (b.opp.today_views || 0) - (a.opp.today_views || 0) || (b.opp.views || 0) - (a.opp.views || 0));
    else if (filters.sort === "subs") rows.sort((a, b) => (b.opp.subs || 0) - (a.opp.subs || 0) || (b.opp.views || 0) - (a.opp.views || 0));
    else if (filters.sort === "engagement") rows.sort((a, b) => ((b.opp.likes || 0) + (b.opp.comments || 0) * 3) - ((a.opp.likes || 0) + (a.opp.comments || 0) * 3));
    else rows.sort((a, b) => b.opp.score - a.opp.score || b.opp.waiting - a.opp.waiting || (b.opp.views || 0) - (a.opp.views || 0));

    const host = $("#opp-list", root);
    if (!rows.length) {
      host.innerHTML = '<div class="empty">Không có kênh nào khớp bộ lọc.</div>';
      return;
    }
    host.innerHTML = rows.map(({ ch, opp, plats, vids }, idx) => {
      const ctype = CONTENT_TYPES[ch.config?.content_type || "facts"] || ch.config?.content_type;
      const ava = opp.avatar_url || plats.find((p) => p.avatar_url)?.avatar_url || "";
      const initial = (ch.name || "K").trim().charAt(0).toUpperCase();
      const hasBothViews = (opp.yt_views > 0 && opp.fb_views > 0);
      return `<article class="opp-card opp-card-rich" data-cid="${ch.id}">
        <div class="opp-score-col" title="RPM ${opp.parts.rpm}/30 · Đà tăng ${opp.parts.momentum}/30 · Chiến lược ${opp.parts.strategy}/20 · Sức khoẻ ${opp.parts.health}/20">
          <div style="position:relative">
            ${ava
              ? `<img src="${esc(ava)}" alt="" class="opp-ava" onerror="this.style.display='none'">`
              : `<div class="opp-ava opp-ava-ph">${esc(initial)}</div>`}
            <span class="tier tier-${opp.tier} opp-tier-pin">${opp.tier}</span>
          </div>
          <div>
            <div class="opp-score-num">${opp.score}<span class="tiny">/100</span></div>
            <div class="tiny">#${idx + 1}</div>
          </div>
        </div>
        <div style="min-width:0">
          <div class="row" style="gap:8px">
            <strong style="font-size:15px">${chanName(ch)}</strong>
            ${countryLabel(ch)}
            <span class="badge">${esc(langName(ch.config?.language))}</span>
            <span class="badge">${esc(ctype)}</span>
            ${ch.config?.explainer_graphics ? '<span class="badge primary">Bản đồ & Dữ liệu</span>' : ""}
          </div>
          <div class="tiny" style="margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(ch.config?.niche || "Chưa đặt mô tả ngách")}</div>
          <div class="opp-meta">${platformBadges(plats)}${(opp.reasons || []).slice(0, 2).map((r) => `<span class="badge info">${esc(r)}</span>`).join("")}</div>
        </div>
        <div class="opp-stats opp-stats-wide">
          <div class="stat-mini" title="Người đăng ký YouTube">
            <b>${opp.subs != null ? fmtNum(opp.subs) : (opp.subs_text ? esc(opp.subs_text) : "—")}</b>
            <span>Sub${opp.subs_today > 0 ? ` <em style="color:var(--ok);font-style:normal">+${fmtNum(opp.subs_today)}</em>` : ""}</span>
          </div>
          <div class="stat-mini" title="YouTube: ${fmtNum(opp.yt_views || 0)} · Facebook: ${fmtNum(opp.fb_views || 0)}">
            <b>${fmtNum(opp.views || 0)}</b>
            <span>${opp.today_views > 0 ? `<em style="color:var(--ok);font-style:normal">+${fmtNum(opp.today_views)} hôm nay</em>` : (hasBothViews ? `YT ${fmtNum(opp.yt_views)} · FB ${fmtNum(opp.fb_views)}` : "Lượt xem")}</span>
          </div>
          <div class="stat-mini" title="YouTube: ${fmtNum(opp.yt_likes || 0)} · Facebook: ${fmtNum(opp.fb_likes || 0)}">
            <b>${fmtNum(opp.likes || 0)}</b>
            <span>👍 Thích</span>
          </div>
          <div class="stat-mini" title="YouTube: ${fmtNum(opp.yt_comments || 0)} · Facebook: ${fmtNum(opp.fb_comments || 0)}">
            <b>${fmtNum(opp.comments || 0)}</b>
            <span>💬 Bình luận</span>
          </div>
          <div class="stat-mini">
            <b>${vids.length}${opp.waiting ? ` <em style="color:var(--warn);font-style:normal">(${opp.waiting})</em>` : ""}</b>
            <span>🎬 Video</span>
          </div>
        </div>
        <div class="row" style="justify-content:flex-end;gap:6px">
          ${(opp.comments || 0) > 0 ? `<button class="btn small ghost" data-go-ch="${ch.id}" data-tab="comments" title="Xem & trả lời bình luận">💬</button>` : ""}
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

  hmLoad();   // the machines board: now, then every 10 s while the home page is open
  if (!hmTimer) hmTimer = setInterval(hmLoad, 10000);

  $("#btn-refresh-social", root).onclick = async () => {
    const btn = $("#btn-refresh-social", root);
    btn.disabled = true;
    btn.textContent = "⏳ Đang quét YT & FB…";
    await runAction(async () => {
      const jobs = [];
      for (const c of chans) {
        if (c.yt_connected || c.yt_channel_id || c.config?.yt_public_id) {
          jobs.push(api(`/api/channels/${c.id}/yt/refresh`, "POST").catch(() => null));
        }
        if (c.fb?.connected) {
          jobs.push(api(`/api/channels/${c.id}/facebook/stats`, "POST").catch(() => null));
        }
      }
      await Promise.all(jobs);
      await loadAll();
      renderHome(root, nav);
    }, "Đã cập nhật số liệu YouTube & Facebook mới nhất!");
    if (document.body.contains(btn)) {
      btn.disabled = false;
      btn.textContent = "🔄 Cập nhật số liệu YT & FB";
    }
  };
}
