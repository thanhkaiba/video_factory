/* Unified 5-Zone Channel Workspace: Overview & Opportunity | Production & Smart Create | Cast & Flow | Multi-Platform | Searchable Settings */
import { $, $$, S, STATUS_META, api, runAction, loadAll, refreshLive, esc, fmtNum, ago, langName, myChannels, channelById, videosOf, toast, pushToFlowExtension, chanName, countryLabel } from "../api.js";
import { renderChannelSettings } from "./settings.js";
import { platIcon, platBannerBg } from "../icons.js";
import { getActiveLeases } from "../machines.js";

const CH_TABS = [
  ["overview", "Tổng quan & Số liệu"],
  ["videos", "Sản xuất & Video"],
  ["comments", "💬 Bình luận"],
  ["cast", "Nhân vật & Flow"],
  ["platforms", "Đa nền tảng & Lịch"],
  ["settings", "Thông số kênh"],
];

const fmtFull = (n) => (n == null || Number.isNaN(Number(n))) ? "—" : Number(n).toLocaleString("vi-VN");
const _chartsCache = {};

export function renderChannelView(root, cid, tab, nav) {
  const ch = channelById(cid);
  if (!ch) {
    root.innerHTML = '<div class="empty card">Không tìm thấy kênh này. <button class="btn primary" id="back-home">Về trang chủ</button></div>';
    $("#back-home", root).onclick = () => nav("#/");
    return;
  }
  const activeTab = CH_TABS.some(([k]) => k === tab) ? tab : "overview";
  const opp = (S.opportunities || []).find((o) => o.channel_id === ch.id);
  const plats = (ch.platforms || []).filter((p) => p.connected || p.enabled);
  const mainAvatar = (ch.platforms || []).find((p) => p.avatar_url)?.avatar_url || "";
  const mainCover = (ch.platforms || []).find((p) => p.cover_url)?.cover_url || "";
  const ytPlat = (ch.platforms || []).find((p) => p.id === "youtube");
  const fbPlat = (ch.platforms || []).find((p) => p.id === "facebook");
  const reloadThisTab = () => renderChannelView(root, cid, activeTab, nav);

  root.innerHTML = `
    <div class="ch-hero-card" style="${mainCover ? `background-image:linear-gradient(180deg, rgba(9,11,16,0.58) 0%, rgba(17,21,32,0.96) 100%), url('${esc(mainCover)}')` : ""}">
      <div class="between" style="gap:14px;flex-wrap:wrap">
        <div class="row" style="gap:14px;min-width:0">
          ${mainAvatar
            ? `<img src="${esc(mainAvatar)}" alt="" style="width:56px;height:56px;border-radius:50%;object-fit:cover;border:2px solid var(--border-2);box-shadow:0 4px 14px rgba(0,0,0,.4)" onerror="this.style.display='none'">`
            : `<div class="opp-ava opp-ava-ph" style="width:56px;height:56px;font-size:20px">${esc((ch.name || "K").charAt(0).toUpperCase())}</div>`}
          ${opp ? `<span class="tier tier-${opp.tier}" style="width:38px;height:38px;font-size:16px">${opp.tier}</span>` : ""}
          <div style="min-width:0">
            <div class="row" style="gap:8px;flex-wrap:wrap">
              <h1 style="font-size:21px;margin:0">${chanName(ch)}</h1>
              ${countryLabel(ch, 14)}
              <span class="badge">${esc(langName(ch.config?.language))}</span>
              ${ch.config?.explainer_graphics ? '<span class="badge primary">Bản đồ & Dữ liệu</span>' : ""}
              ${opp ? `<span class="badge ok">Cơ hội ${opp.score}/100</span>` : ""}
            </div>
            <div class="row" style="margin-top:6px;gap:10px;flex-wrap:wrap">
              ${opp?.subs != null ? `<span class="ch-stat-pill">👥 <b>${fmtNum(opp.subs)}</b> Sub${opp.subs_today > 0 ? ` <em style="color:var(--ok);font-style:normal">+${fmtNum(opp.subs_today)}</em>` : ""}</span>` : ""}
              <span class="ch-stat-pill">👁️ <b>${fmtNum(opp?.views ?? ch.yt?.views ?? 0)}</b> View${opp?.today_views > 0 ? ` <em style="color:var(--ok);font-style:normal">+${fmtNum(opp.today_views)} hôm nay</em>` : ""}</span>
              <span class="ch-stat-pill">👍 <b>${fmtNum(opp?.likes ?? ch.yt?.likes ?? 0)}</b> Thích</span>
              <span class="ch-stat-pill">💬 <b>${fmtNum(opp?.comments ?? ch.yt?.comments ?? 0)}</b> Bình luận</span>
              ${plats.map((p) => `<span class="plat-dot ${p.connected ? "on" : ""}">${platIcon(p.id, 14)}${esc(p.name)}</span>`).join("")}
            </div>
          </div>
        </div>
        <div class="row" style="gap:6px;flex-wrap:wrap">
          ${ytPlat?.url ? `<a class="btn small" href="${esc(ytPlat.url)}" target="_blank" rel="noopener">${platIcon("youtube", 14)} Kênh YT ↗</a>` : ""}
          ${fbPlat?.url ? `<a class="btn small" href="${esc(fbPlat.url)}" target="_blank" rel="noopener">${platIcon("facebook", 14)} Trang FB ↗</a>` : ""}
          ${ch.config?.flow_url ? `<a class="btn small" href="${esc(ch.config.flow_url)}" target="_blank" rel="noopener">Google Flow ↗</a>` : ""}
          <button class="btn small" id="ch-refresh-stats" title="Lấy số liệu View, Sub, Like, Comment mới nhất từ YouTube & Facebook">🔄 Cập nhật số liệu</button>
          <button class="btn primary" id="ch-quick-new">+ Tạo video mới</button>
        </div>
      </div>
    </div>

    <nav class="tabs" role="tablist">
      ${CH_TABS.map(([k, lbl]) => `<button class="tab-btn ${k === activeTab ? "active" : ""}" data-tab="${k}">${esc(lbl)}</button>`).join("")}
    </nav>

    <div id="ch-pane"></div>
  `;

  $$("[data-tab]", root).forEach((b) => { b.onclick = () => nav(`#/c/${ch.id}/${b.dataset.tab}`); });
  $("#ch-quick-new", root).onclick = () => nav(`#/c/${ch.id}/videos`);
  $("#ch-refresh-stats", root).onclick = async () => {
    const btn = $("#ch-refresh-stats", root);
    btn.disabled = true;
    btn.textContent = "⏳ Đang cập nhật…";
    await runAction(async () => {
      const tasks = [];
      if (ch.yt_connected || ch.yt_channel_id || ch.config?.yt_public_id || ytPlat?.url) {
        tasks.push(api(`/api/channels/${ch.id}/yt/refresh`, "POST").catch(() => null));
      }
      if (ch.yt_connected) {
        tasks.push(api(`/api/channels/${ch.id}/youtube/stats`, "POST").catch(() => null));
      }
      if (ch.fb?.connected) {
        tasks.push(api(`/api/channels/${ch.id}/facebook/stats`, "POST").catch(() => null));
      }
      delete _chartsCache[ch.id];
      await Promise.all(tasks);
      await loadAll();
      reloadThisTab();
    }, "Đã làm mới số liệu YouTube & Facebook!");
    if (document.body.contains(btn)) {
      btn.disabled = false;
      btn.textContent = "🔄 Cập nhật số liệu";
    }
  };

  const pane = $("#ch-pane", root);
  if (activeTab === "overview") renderOverview(pane, ch, opp, nav, reloadThisTab);
  else if (activeTab === "videos") renderProduction(pane, ch, nav);
  else if (activeTab === "comments") renderChannelComments(pane, ch, nav);
  else if (activeTab === "cast") renderCastFlow(pane, ch);
  else if (activeTab === "platforms") renderMultiPlatform(pane, ch, () => renderChannelView(root, cid, "platforms", nav));
  else if (activeTab === "settings") renderChannelSettings(pane, ch, () => renderChannelView(root, cid, "settings", nav));
}

/* ---- Tab 1: Rich YouTube + Facebook Analytics, Monetization, 28-Day Charts & Published Videos ---- */
const YT_CHART_METRICS = [
  ["views", "Lượt xem", (v) => fmtFull(Math.round(v))],
  ["min", "Giờ xem", (v) => `${fmtFull(Math.round(v / 6) / 10)} giờ`],
  ["avd", "Xem TB / lượt", (v) => `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`],
  ["subs", "Sub mới", (v) => fmtFull(Math.round(v))],
];

const YT_TRAFFIC_SOURCES = {
  YT_SEARCH: "Tìm kiếm YouTube",
  RELATED_VIDEO: "Video đề xuất",
  SUBSCRIBER: "Trang chủ / Kênh đăng ký",
  YT_CHANNEL: "Trang kênh",
  SHORTS: "Bảng tin Shorts",
  EXT_URL: "Ngoài YouTube",
  NO_LINK_OTHER: "Trực tiếp / Không rõ",
  PLAYLIST: "Danh sách phát",
  YT_OTHER_PAGE: "Trang khác của YouTube",
  NOTIFICATION: "Thông báo",
  END_SCREEN: "Màn hình kết thúc",
  HASHTAGS: "Hashtag",
};

function renderYppSection(y) {
  if (!y || y.subs == null) return "";
  const d90 = new Date(Date.now() - 90 * 864e5).toISOString();
  const isPub = (i) => (i.privacy || "public") === "public";
  const shortViews = (y.all_shorts || y.shorts || []).filter((i) => isPub(i) && (i.at || "") >= d90).reduce((a, i) => a + Number(i.views || 0), 0);
  const ups90 = [...(y.all_shorts || []), ...(y.all_longs || [])].filter((i) => isPub(i) && (i.at || "") >= d90).length;
  const wh = Number(y.watch_h365 || 0);
  const subs = Number(y.subs || 0);
  const fullOk = subs >= 1000 && (wh >= 4000 || shortViews >= 1e7);
  const fanOk = subs >= 500 && ups90 >= 3 && (wh >= 3000 || shortViews >= 3e6);

  const bar = (lbl, val, goal, fmt, subNote = "") => {
    const pct = Math.min(100, Math.round((val / goal) * 100));
    const ok = val >= goal;
    return `<div>
      <div class="between tiny" style="margin-bottom:4px">
        <span>${esc(lbl)}</span>
        <b style="color:${ok ? "var(--ok)" : "var(--text)"}">${fmt(val)} / ${fmt(goal)}${ok ? " ✓" : ""}</b>
      </div>
      <div class="prog"><i style="width:${pct}%;background:${ok ? "var(--ok)" : "linear-gradient(90deg, var(--primary), #38bdf8)"}"></i></div>
      ${subNote ? `<div class="tiny" style="margin-top:3px">${esc(subNote)}</div>` : ""}
    </div>`;
  };

  return `
    <section class="card" style="margin-bottom:14px">
      <div class="card-head">
        <h2>💡 Tiến độ Bật kiếm tiền YouTube (YPP)</h2>
        <span class="badge ${fullOk ? "ok" : fanOk ? "info" : "warn"}">${fullOk ? "✓ Đủ điều kiện kiếm tiền quảng cáo" : fanOk ? "Đủ mức Fan Funding (500 Sub)" : "Đang tích luỹ điều kiện"}</span>
      </div>
      <div class="grid-3">
        ${bar("Người đăng ký (mốc 1.000 Sub)", subs, 1000, fmtFull)}
        ${bar("Giờ xem công khai · 12 tháng", Math.round(wh * 10) / 10, 4000, fmtFull, "Tính trên video dài công khai")}
        ${bar("Hoặc Lượt xem Shorts · 90 ngày", shortViews, 10_000_000, fmtFull, `Đã đăng ${ups90} video công khai trong 90 ngày`)}
      </div>
    </section>
  `;
}

async function renderChartsBox(host, ch, metric = "views", preloaded = null) {
  if (!host) return;
  let data = preloaded;
  if (!data) {
    const cached = _chartsCache[ch.id];
    if (cached && Date.now() - cached.at < 300_000) {
      if (cached.err) {
        data = { __error: cached.err };
      } else {
        data = cached.data;
      }
    } else {
      try {
        data = await api(`/api/channels/${ch.id}/charts`);
        _chartsCache[ch.id] = { at: Date.now(), data };
      } catch (e) {
        _chartsCache[ch.id] = { at: Date.now(), err: e.message || String(e) };
        data = { __error: e.message || String(e) };
      }
    }
  }
  if (!document.body.contains(host)) return;
  if (data.__error) {
    const needScope = /Analytics/i.test(data.__error);
    host.innerHTML = `<div class="between" style="flex-wrap:wrap;gap:10px;padding:8px 0">
      <div class="muted">${needScope ? "Lần đăng nhập YouTube trước chưa cấp quyền xem YouTube Analytics 28 ngày. Bấm Kết nối lại để cấp quyền." : esc(data.__error)}</div>
      ${needScope ? `<button class="btn small primary" id="ch-an-reconn">Kết nối lại YouTube Analytics</button>` : ""}
    </div>`;
    if ($("#ch-an-reconn", host)) {
      $("#ch-an-reconn", host).onclick = () => runAction(async () => {
        const r = await api(`/api/youtube/connect/${ch.id}`);
        window.open(r.url, "_blank");
      });
    }
    return;
  }

  const [mk, , fmt] = YT_CHART_METRICS.find(([k]) => k === metric) || YT_CHART_METRICS[0];
  const days = data.days || [];
  const maxVal = Math.max(1, ...days.map((d) => Number(d[mk] || 0)));
  const had = days.filter((d) => d.views);
  const sum = mk === "avd"
    ? had.reduce((a, d) => a + (d.avd || 0) * (d.views || 0), 0) / Math.max(1, had.reduce((a, d) => a + (d.views || 0), 0))
    : days.reduce((a, d) => a + Number(d[mk] || 0), 0);
  const dm = (s) => `${Number(s.slice(8))}/${Number(s.slice(5, 7))}`;
  const split = mk === "views" && data.split;

  const W = 960, H = 220, L = 54, B = 24;
  const bw = (W - L) / Math.max(1, days.length);
  const nice = (v) => {
    const e = 10 ** Math.floor(Math.log10(Math.max(1, v)));
    const f = v / e;
    return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * e;
  };
  const top = mk === "avd" ? Math.max(1, maxVal) : nice(maxVal / 4) * 4;
  const yOf = (v) => H - B - ((H - B - 10) * v) / Math.max(1, top);

  const gridSvg = [0, 0.25, 0.5, 0.75, 1].map((f) => {
    const yy = yOf(top * f);
    return `<line x1="${L}" x2="${W}" y1="${yy}" y2="${yy}" stroke="var(--border)" stroke-dasharray="${f ? "3 3" : ""}"/>
      <text x="${L - 8}" y="${yy + 4}" text-anchor="end" fill="var(--text-3)" font-size="11">${esc(fmt(top * f))}</text>`;
  }).join("");

  const barsSvg = days.map((d, i) => {
    const v = Number(d[mk] || 0);
    const x = L + i * bw + bw * 0.16;
    const w = Math.max(3, bw * 0.68);
    const sh = split && d.views ? Number(d.shorts || 0) : 0;
    const lo = Math.max(0, v - sh);
    const rect = (v0, v1, fill) => (v1 > v0
      ? `<rect x="${x}" y="${yOf(v1)}" width="${w}" height="${Math.max(2, yOf(v0) - yOf(v1))}" rx="3" fill="${fill}"/>`
      : "");
    return `<g class="yt-bar-col" data-di="${i}" style="cursor:pointer">
      <rect x="${L + i * bw}" y="0" width="${bw}" height="${H - B}" fill="transparent"/>
      ${rect(0, lo, "#6366f1")}
      ${rect(lo, v, "#f43f5e")}
    </g>`;
  }).join("");

  const xTicks = [0, Math.floor(days.length / 2), days.length - 1]
    .filter((v, idx, arr) => days[v] && arr.indexOf(v) === idx)
    .map((i) => `<text x="${L + i * bw + bw / 2}" y="${H - 5}" text-anchor="middle" fill="var(--text-3)" font-size="11">${dm(days[i].d)}</text>`)
    .join("");

  let regionNames = null;
  const countryLabel = (code) => {
    try {
      regionNames ||= new Intl.DisplayNames(["vi"], { type: "region" });
      return regionNames.of(code) || code;
    } catch {
      return code;
    }
  };
  const sources = (data.sources || []).filter((x) => x.views > 0).slice(0, 6);
  const countries = (data.countries || []).filter((x) => x.views > 0).slice(0, 6);
  const rankBars = (arr, labelFn) => {
    const tot = arr.reduce((a, x) => a + x.views, 0) || 1;
    const mx = Math.max(1, ...arr.map((x) => x.views));
    return `<div class="stack" style="gap:7px">${arr.map((x) => `
      <div>
        <div class="between tiny" style="margin-bottom:2px">
          <span>${esc(labelFn(x))}</span>
          <span><b>${fmtFull(x.views)}</b> (${Math.round((x.views / tot) * 100)}%)</span>
        </div>
        <div class="prog" style="height:4px"><i style="width:${Math.max(2, Math.round((x.views / mx) * 100))}%"></i></div>
      </div>`).join("")}</div>`;
  };

  host.innerHTML = `
    <div class="between" style="flex-wrap:wrap;gap:8px;margin-bottom:10px">
      <div class="row" style="gap:6px">
        ${YT_CHART_METRICS.map(([k, lbl]) => `<button type="button" class="btn small ${k === mk ? "primary" : ""}" data-ym="${k}">${esc(lbl)}</button>`).join("")}
      </div>
      <div class="row" style="gap:12px" id="yt-chart-readout">
        <span style="font-size:15px;font-weight:750">${esc(fmt(sum))}</span>
        <span class="tiny">${mk === "avd" ? "trung bình 28 ngày qua" : "tổng trong 28 ngày qua"}</span>
        ${split ? `<span class="tiny"><i style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#6366f1;margin-right:4px"></i>Video dài <b>${fmtFull(days.reduce((a, d) => a + (d.long || 0), 0))}</b> · <i style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#f43f5e;margin:0 4px 0 6px"></i>Shorts <b>${fmtFull(days.reduce((a, d) => a + (d.shorts || 0), 0))}</b></span>` : ""}
      </div>
    </div>
    ${days.length ? `<div style="width:100%;overflow-x:auto"><svg viewBox="0 0 ${W} ${H}" style="width:100%;height:210px;display:block">${gridSvg}${barsSvg}${xTicks}</svg></div>` : '<div class="muted">YouTube Analytics chưa có dữ liệu 28 ngày qua.</div>'}
    ${(sources.length || countries.length) ? `
      <div class="grid-2" style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border)">
        <div>
          <div class="lbl" style="margin-bottom:8px">Nguồn lượt xem (28 ngày)</div>
          ${sources.length ? rankBars(sources, (x) => YT_TRAFFIC_SOURCES[x.s] || x.s) : '<div class="tiny">Chưa có dữ liệu.</div>'}
        </div>
        <div>
          <div class="lbl" style="margin-bottom:8px">Quốc gia xem nhiều nhất (90 ngày)</div>
          ${countries.length ? rankBars(countries, (x) => countryLabel(x.c)) : '<div class="tiny">Chưa có dữ liệu.</div>'}
        </div>
      </div>
    ` : ""}
  `;

  $$("[data-ym]", host).forEach((b) => {
    b.onclick = () => renderChartsBox(host, ch, b.dataset.ym, data);
  });
  const readout = $("#yt-chart-readout", host);
  $$(".yt-bar-col", host).forEach((g) => {
    const showDay = () => {
      const d = days[Number(g.dataset.di)];
      if (!d || !readout) return;
      readout.innerHTML = `<span style="font-size:15px;font-weight:750">${esc(fmt(d[mk] || 0))}</span>
        <span class="badge info">Ngày ${dm(d.d)}</span>
        ${split && d.shorts != null ? `<span class="tiny">Video dài: <b>${fmtFull(d.long || 0)}</b> · Shorts: <b>${fmtFull(d.shorts || 0)}</b></span>` : ""}`;
    };
    g.onmouseenter = showDay;
    g.onclick = showDay;
  });
}

function openFacebookTokenModal(ch, onDone) {
  $("#fb-tok-modal")?.remove();
  const modal = document.createElement("div");
  modal.id = "fb-tok-modal";
  modal.className = "cmd-backdrop";
  modal.innerHTML = `
    <div class="cmd-box" style="max-width:520px;padding:18px">
      <div class="between" style="margin-bottom:10px">
        <div class="row" style="gap:8px">${platIcon("facebook", 22)}<strong>Kết nối Trang Facebook bằng Token</strong></div>
        <button type="button" class="btn small ghost" id="fbt-close">✕</button>
      </div>
      <div class="tiny" style="margin-bottom:10px">Dán Page Access Token hoặc User Access Token (từ Meta Graph API Explorer). Nếu tài khoản quản lý nhiều Trang, hệ thống sẽ cho bạn chọn Trang.</div>
      <textarea id="fbt-val" rows="3" placeholder="EAAB..."></textarea>
      <div id="fbt-pages" style="margin-top:10px"></div>
      <div class="between" style="margin-top:14px">
        <button type="button" class="btn" id="fbt-cancel">Huỷ</button>
        <button type="button" class="btn primary" id="fbt-go">Kết nối Trang</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  const close = () => modal.remove();
  modal.onclick = (e) => { if (e.target === modal) close(); };
  $("#fbt-close", modal).onclick = close;
  $("#fbt-cancel", modal).onclick = close;
  $("#fbt-go", modal).onclick = () => runAction(async () => {
    const token = $("#fbt-val", modal).value.trim();
    if (!token) throw new Error("Hãy dán Access Token trước.");
    const picked = modal.querySelector('input[name="fb-pick-page"]:checked')?.value || "";
    const r = await api(`/api/channels/${ch.id}/facebook/token`, "POST", { token, page_id: picked });
    if (r.choose) {
      $("#fbt-pages", modal).innerHTML = `<div class="lbl" style="margin-bottom:6px">Chọn Trang muốn gắn với kênh ${esc(ch.name)}:</div>`
        + r.choose.map((p, idx) => `<label class="row" style="padding:6px 8px;cursor:pointer"><input type="radio" name="fb-pick-page" value="${esc(p.id)}" ${idx === 0 ? "checked" : ""} style="width:16px;height:16px"> <b>${esc(p.name)}</b> <span class="tiny">(${esc(p.id)})</span></label>`).join("");
      toast("Hãy chọn 1 Trang rồi bấm Kết nối Trang lần nữa.", "info");
      return;
    }
    await loadAll();
    close();
    toast(`Đã kết nối Trang Facebook: ${r.connected}!`, "ok");
    if (onDone) onDone();
  });
}

function openYoutubeVideoQuickEdit(ch, item, nav, onSaved) {
  $("#yt-qe-modal")?.remove();
  const localVid = (S.videos || []).find((v) => v.youtube_id === item.id);
  const modal = document.createElement("div");
  modal.id = "yt-qe-modal";
  modal.className = "cmd-backdrop";
  modal.innerHTML = `
    <div class="cmd-box" style="max-width:540px;padding:18px">
      <div class="between" style="margin-bottom:10px">
        <strong>✏️ Quản lý Video trên YouTube</strong>
        <button type="button" class="btn small ghost" id="yqe-close">✕</button>
      </div>
      <div class="row" style="gap:10px;margin-bottom:12px">
        <img src="${esc(item.thumb || `https://i.ytimg.com/vi/${item.id}/hqdefault.jpg`)}" alt="" style="width:120px;height:68px;object-fit:cover;border-radius:6px;border:1px solid var(--border)">
        <div style="min-width:0;flex:1">
          <div class="tiny">ID: <span class="mono">${esc(item.id)}</span> · ${item.short ? "YouTube Short" : "Video dài"}</div>
          <div class="row" style="gap:10px;margin-top:4px;font-size:12.5px">
            <span>👁️ <b>${fmtFull(item.views || 0)}</b></span>
            <span>👍 <b>${fmtFull(item.likes || 0)}</b></span>
            <span>💬 <b>${fmtFull(item.comments || 0)}</b></span>
          </div>
          <div class="row" style="gap:6px;margin-top:6px">
            <a class="btn small" href="https://www.youtube.com/${item.short ? "shorts/" : "watch?v="}${encodeURIComponent(item.id)}" target="_blank" rel="noopener">Mở trên YouTube ↗</a>
            ${localVid ? `<button type="button" class="btn small primary" id="yqe-local">Mở dự án #${localVid.id}</button>` : ""}
          </div>
        </div>
      </div>
      <div class="stack" style="gap:10px">
        <div>
          <label class="lbl">Tiêu đề trên YouTube</label>
          <input id="yqe-title" maxlength="100" value="${esc(item.title || "")}" ${ch.yt_connected ? "" : "disabled"}>
        </div>
        <div>
          <label class="lbl">Chế độ hiển thị</label>
          <select id="yqe-priv" ${ch.yt_connected ? "" : "disabled"}>
            <option value="public" ${(item.privacy || "public") === "public" ? "selected" : ""}>Công khai (Public)</option>
            <option value="unlisted" ${item.privacy === "unlisted" ? "selected" : ""}>Không công khai (Unlisted)</option>
            <option value="private" ${item.privacy === "private" ? "selected" : ""}>Riêng tư (Private)</option>
          </select>
        </div>
      </div>
      <div class="between" style="margin-top:16px">
        <button type="button" class="btn danger small" id="yqe-del" ${ch.yt_connected ? "" : "disabled"}>🗑️ Xoá khỏi YouTube</button>
        <div class="row" style="gap:8px">
          <button type="button" class="btn" id="yqe-cancel">Đóng</button>
          <button type="button" class="btn primary" id="yqe-save" ${ch.yt_connected ? "" : "disabled"}>Lưu lên YouTube</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  const close = () => modal.remove();
  modal.onclick = (e) => { if (e.target === modal) close(); };
  $("#yqe-close", modal).onclick = close;
  $("#yqe-cancel", modal).onclick = close;
  if ($("#yqe-local", modal)) {
    $("#yqe-local", modal).onclick = () => { close(); nav(`#/v/${localVid.id}`); };
  }
  $("#yqe-save", modal).onclick = () => runAction(async () => {
    const newTitle = $("#yqe-title", modal).value.trim();
    const newPriv = $("#yqe-priv", modal).value;
    const base = `/api/channels/${ch.id}/yt/${encodeURIComponent(item.id)}`;
    if (newTitle && newTitle !== item.title) {
      await api(`${base}/title`, "POST", { title: newTitle });
    }
    if (newPriv !== (item.privacy || "public")) {
      await api(`${base}/privacy`, "POST", { privacy: newPriv });
    }
    await loadAll();
    close();
    if (onSaved) onSaved();
  }, "Đã cập nhật thông tin video trên YouTube!");

  $("#yqe-del", modal).onclick = async () => {
    if (!confirm(`Xoá vĩnh viễn video "${item.title}" khỏi kênh YouTube? Lượt xem & bình luận sẽ mất vĩnh viễn.`)) return;
    await runAction(async () => {
      await api(`/api/channels/${ch.id}/yt/${encodeURIComponent(item.id)}/delete`, "POST", {});
      await loadAll();
      close();
      if (onSaved) onSaved();
    }, "Đã xoá video khỏi YouTube.");
  };
}

async function renderOverview(pane, ch, opp, nav, reloadChannel) {
  const vids = videosOf(ch.id);
  const parts = opp?.parts || { rpm: 0, momentum: 0, strategy: 0, health: 0 };
  const onFb = vids.filter((v) => v.meta?.fb);
  const monthPrefix = new Date().toISOString().slice(0, 7);
  const fbViews = onFb.reduce((a, v) => a + Number(v.meta.fb.stats?.views ?? v.meta.fb.views ?? 0), 0);
  const fbLikes = onFb.reduce((a, v) => a + Number(v.meta.fb.stats?.likes || 0), 0);
  const fbComments = onFb.reduce((a, v) => a + Number(v.meta.fb.stats?.comments || 0), 0);
  const fbMonthCount = onFb.filter((v) => {
    const iso = v.meta.fb.at ? new Date(v.meta.fb.at * 1000).toISOString() : (v.publish_at || "");
    return iso.slice(0, 7) === monthPrefix;
  }).length;

  const ytTodo = (ch.config?.yt_owner_todo || []).filter((t) => t && t.what);
  pane.innerHTML = `
    ${ytTodo.length ? `<section class="card" id="ov-yt-todo" style="margin-bottom:14px;border:1px solid #e0b100">
      <div class="card-head"><div class="row" style="gap:8px">${platIcon("youtube", 22)}<div><h2>Việc anh cần đổi tay trên YouTube Studio</h2>
        <div class="tiny">YouTube không cho app đổi mấy thứ này. Làm xong thì bấm "Đã đổi".</div></div></div></div>
      ${ytTodo.map((t, i) => `<div class="row" style="gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--line,#333)">
        ${t.file ? `<a href="${esc(t.file)}" target="_blank" rel="noopener"><img src="${esc(t.file)}" alt="" style="width:64px;height:64px;object-fit:cover;border-radius:50%"></a>` : ""}
        <div style="flex:1;min-width:0"><b>${esc(t.what)}</b>${t.value ? `<div style="white-space:pre-wrap;word-break:break-word">${esc(t.value)}</div>` : ""}</div>
        ${t.value ? `<button type="button" class="btn small" data-todo-copy="${i}">Copy</button>` : ""}
        ${t.file ? `<a class="btn small" href="${esc(t.file)}&dl=1">Tải ảnh</a>` : ""}
        <button type="button" class="btn small ghost" data-todo-done="${i}">Đã đổi</button>
      </div>`).join("")}
    </section>` : ""}
    <div class="grid-2" style="margin-bottom:14px">
      <section class="card" id="ov-yt-card">
        <div class="card-head">
          <div class="row" style="gap:8px">
            ${platIcon("youtube", 22)}
            <div>
              <h2>Số liệu YouTube</h2>
              <div class="tiny" id="ov-yt-updated">${ch.yt_connected ? "Đã kết nối OAuth" : "Chưa kết nối OAuth (đọc trang công khai nếu có ID)"}</div>
            </div>
          </div>
          <div class="row" style="gap:6px">
            <button type="button" class="btn small" id="ov-yt-refresh">🔄 Làm mới</button>
            ${ch.yt_connected
              ? `<button type="button" class="btn small ghost" id="ov-yt-disc">Ngắt</button>`
              : `<button type="button" class="btn small primary" id="ov-yt-conn">Kết nối YouTube</button>`}
          </div>
        </div>
        <div id="ov-yt-metrics"><div class="muted">Đang tải số liệu YouTube…</div></div>
      </section>

      <section class="card" id="ov-fb-card">
        <div class="card-head">
          <div class="row" style="gap:8px">
            ${platIcon("facebook", 22)}
            <div>
              <h2>Số liệu Facebook Page</h2>
              <div class="tiny">${ch.fb?.connected ? `Trang: <b>${esc(ch.fb.page_name)}</b>${ch.config?.fb_publish !== false ? " · Tự đăng bật" : " · Tắt tự đăng"}` : "Chưa kết nối Trang Facebook"}</div>
            </div>
          </div>
          <div class="row" style="gap:6px">
            ${ch.fb?.connected ? `
              <button type="button" class="btn small" id="ov-fb-refresh">🔄 Cập nhật</button>
              <button type="button" class="btn small ghost" id="ov-fb-disc">Ngắt</button>
            ` : `
              <button type="button" class="btn small primary" id="ov-fb-conn">Đăng nhập FB</button>
              <button type="button" class="btn small" id="ov-fb-tok">🔑 Dán Token</button>
            `}
          </div>
        </div>
        <div class="social-stat-grid">
          <div class="sstat"><span class="sstat-lbl">👁️ Lượt xem Video FB</span><b class="sstat-val">${fmtFull(fbViews)}</b></div>
          <div class="sstat"><span class="sstat-lbl">👍 Lượt thích FB</span><b class="sstat-val">${fmtFull(fbLikes)}</b></div>
          <div class="sstat"><span class="sstat-lbl">💬 Bình luận FB</span><b class="sstat-val">${fmtFull(fbComments)}</b></div>
          <div class="sstat"><span class="sstat-lbl">🎬 Video trên Trang</span><b class="sstat-val">${fmtFull(onFb.length)}</b><small class="tiny">${fbMonthCount} đăng tháng này</small></div>
          <div class="sstat"><span class="sstat-lbl">📢 Quyền Quảng cáo (Ads)</span><b class="sstat-val" style="font-size:13.5px;color:${ch.fb?.ads_ready ? "var(--ok)" : "var(--text-2)"}">${ch.fb?.ads_ready ? `Sẵn sàng (${ch.fb.ads_days_left} ngày)` : "Chưa cấp"}</b></div>
          <div class="sstat"><span class="sstat-lbl">💰 Đã Boost tháng này</span><b class="sstat-val">${fmtFull(ch.boost_month || 0)}</b><small class="tiny">Trần: ${fmtFull(ch.config?.boost_monthly_cap || 0)}</small></div>
        </div>
      </section>
    </div>

    <div id="ov-ypp-slot"></div>

    ${ch.yt_connected ? `
      <section class="card" style="margin-bottom:14px">
        <div class="card-head">
          <div>
            <h2>📊 Biểu đồ Tăng trưởng 28 ngày (YouTube Analytics)</h2>
            <div class="tiny">Rê chuột hoặc bấm vào từng cột ngày để xem chi tiết Video dài & Shorts.</div>
          </div>
        </div>
        <div id="ov-charts-box"><div class="muted">Đang tải biểu đồ YouTube Analytics…</div></div>
      </section>
    ` : ""}

    <section class="card" style="margin-bottom:14px" id="ov-published-card">
      <div class="card-head">
        <div>
          <h2>🎬 Video & Shorts đã phát hành (View · Like · Comment)</h2>
          <div class="tiny">Theo dõi hiệu suất từng video/Short trên YouTube & Trang Facebook của kênh.</div>
        </div>
        <div class="row" style="gap:6px" id="ov-pub-tabs">
          <button type="button" class="btn small primary" data-pubtab="yt_long">${platIcon("youtube", 14)} Video dài (<span id="cnt-yt-long">0</span>)</button>
          <button type="button" class="btn small" data-pubtab="yt_short">⚡ Shorts (<span id="cnt-yt-short">0</span>)</button>
          <button type="button" class="btn small" data-pubtab="fb">${platIcon("facebook", 14)} Facebook (<span id="cnt-fb-vids">${onFb.length}</span>)</button>
        </div>
      </div>
      <div id="ov-pub-body"><div class="muted">Đang đọc danh sách video trên kênh…</div></div>
    </section>

    <div class="grid-2">
      <section class="card">
        <div class="card-head"><h2>Phân tích Điểm Cơ hội</h2><span class="badge ok">${opp ? `${opp.score}/100 · Hạng ${opp.tier}` : "—"}</span></div>
        <div class="stack" style="gap:10px">
          ${[
            ["Tiềm năng RPM thị trường", parts.rpm, 30, "#6366f1"],
            ["Đà tăng trưởng & tương tác", parts.momentum, 30, "#22c55e"],
            ["Độ rõ chiến lược & nội dung", parts.strategy, 20, "#38bdf8"],
            ["Sức khoẻ phân phối & vận hành", parts.health, 20, "#f59e0b"],
          ].map(([lbl, v, max, col]) => `
            <div>
              <div class="between tiny" style="margin-bottom:4px"><span>${lbl}</span><b>${v}/${max}</b></div>
              <div class="prog"><i style="width:${Math.round(v / max * 100)}%;background:${col}"></i></div>
            </div>`).join("")}
        </div>
        <div class="divider"></div>
        <div class="row" style="gap:6px;flex-wrap:wrap">${(opp?.reasons || []).map((r) => `<span class="badge info">${esc(r)}</span>`).join("")}</div>
        <div class="muted" style="margin-top:10px">Gợi ý bước tiếp theo: <b style="color:var(--text)">${esc(opp?.next_action || "Tạo video mới")}</b></div>
      </section>

      <section class="card">
        <div class="card-head"><h2>Cấu hình & Vận hành Kênh</h2><button class="btn small" id="ov-go-set">Sửa thông số</button></div>
        <div class="kpis" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">
          <div class="kpi"><div class="kpi-val">${vids.length}</div><div class="kpi-lbl">Dự án tại xưởng</div></div>
          <div class="kpi"><div class="kpi-val" style="color:${opp?.waiting ? "var(--warn)" : "inherit"}">${opp?.waiting || 0}</div><div class="kpi-lbl">Chờ bạn duyệt</div></div>
          <div class="kpi"><div class="kpi-val" style="color:var(--info)">${opp?.running || 0}</div><div class="kpi-lbl">Đang sản xuất</div></div>
        </div>
        <div class="stack" style="gap:6px">
          <div class="tiny">Ngách: <span style="color:var(--text)">${esc(ch.config?.niche || "Chưa đặt")}</span></div>
          <div class="tiny">Giọng đọc: <span style="color:var(--text)">${esc(ch.config?.tts_engine || "Mặc định")}</span> · Thời lượng: <span style="color:var(--text)">${ch.config?.format === "short" ? (ch.config?.duration_sec || 50) + "s" : (ch.config?.duration_min || 8) + " phút"}</span></div>
          <div class="tiny">Lịch đăng: <span style="color:var(--text)">${esc(ch.config?.publish_days || "Thủ công")} ${ch.config?.publish_time ? `lúc ${esc(ch.config.publish_time)}` : ""}</span></div>
        </div>
        <div class="row" style="margin-top:14px;gap:8px;flex-wrap:wrap">
          <button class="btn primary small" id="ov-go-vid">🎬 Vào sản xuất video</button>
          <button class="btn small" id="ov-go-cmt">💬 Quản lý bình luận</button>
          <button class="btn small" id="ov-go-plat">🌐 Cấu hình đa nền tảng</button>
        </div>
      </section>
    </div>
  `;

  $("#ov-go-set", pane).onclick = () => nav(`#/c/${ch.id}/settings`);
  $("#ov-go-vid", pane).onclick = () => nav(`#/c/${ch.id}/videos`);
  $("#ov-go-cmt", pane).onclick = () => nav(`#/c/${ch.id}/comments`);
  $("#ov-go-plat", pane).onclick = () => nav(`#/c/${ch.id}/platforms`);

  // YouTube & Facebook connection actions
  if ($("#ov-yt-conn", pane)) {
    $("#ov-yt-conn", pane).onclick = () => runAction(async () => {
      const r = await api(`/api/youtube/connect/${ch.id}`);
      window.open(r.url, "_blank");
      toast("Đã mở tab đăng nhập Google YouTube.", "info", 5000);
    });
  }
  if ($("#ov-yt-disc", pane)) {
    $("#ov-yt-disc", pane).onclick = async () => {
      if (!confirm(`Ngắt kết nối tài khoản YouTube khỏi kênh "${ch.name}"?`)) return;
      await runAction(async () => {
        await api(`/api/channels/${ch.id}/youtube/disconnect`, "POST");
        await loadAll();
        reloadChannel();
      }, "Đã ngắt kết nối YouTube.");
    };
  }
  pane.querySelectorAll("[data-todo-copy]").forEach((b) => { b.onclick = async () => {
    try { await navigator.clipboard.writeText(ytTodo[+b.dataset.todoCopy].value || ""); toast("Đã copy", "ok", 1500); } catch {}
  }; });
  pane.querySelectorAll("[data-todo-done]").forEach((b) => { b.onclick = () => runAction(async () => {
    const r = await api(`/api/channels/${ch.id}/yt_owner_todo`, "POST", { drop: +b.dataset.todoDone });
    ch.config.yt_owner_todo = r.todo; renderOverview(pane, ch, opp, nav, reloadChannel);
  }); });
  $("#ov-yt-refresh", pane).onclick = () => runAction(async () => {
    await api(`/api/channels/${ch.id}/yt/refresh`, "POST");
    if (ch.yt_connected) await api(`/api/channels/${ch.id}/youtube/stats`, "POST").catch(() => {});
    delete _chartsCache[ch.id];
    await loadAll();
    reloadChannel();
  }, "Đã làm mới số liệu YouTube!");

  if ($("#ov-fb-conn", pane)) {
    $("#ov-fb-conn", pane).onclick = () => runAction(async () => {
      const r = await api(`/api/facebook/connect/${ch.id}`);
      window.open(r.url, "_blank");
      toast("Đã mở cửa sổ đăng nhập Facebook.", "info", 5000);
    });
  }
  if ($("#ov-fb-tok", pane)) {
    $("#ov-fb-tok", pane).onclick = () => openFacebookTokenModal(ch, reloadChannel);
  }
  if ($("#ov-fb-refresh", pane)) {
    $("#ov-fb-refresh", pane).onclick = () => runAction(async () => {
      await api(`/api/channels/${ch.id}/facebook/stats`, "POST");
      await loadAll();
      reloadChannel();
    }, "Đã cập nhật số liệu Trang Facebook!");
  }
  if ($("#ov-fb-disc", pane)) {
    $("#ov-fb-disc", pane).onclick = async () => {
      if (!confirm(`Ngắt kết nối Trang Facebook khỏi kênh "${ch.name}"?`)) return;
      await runAction(async () => {
        await api(`/api/channels/${ch.id}/facebook/disconnect`, "POST");
        await loadAll();
        reloadChannel();
      }, "Đã ngắt kết nối Trang Facebook.");
    };
  }

  if (ch.yt_connected) {
    renderChartsBox($("#ov-charts-box", pane), ch);
  }

  // Fetch detailed YouTube channel overview (/api/channels/{cid}/overview)
  let ytOverview = {};
  try {
    const ovData = await api(`/api/channels/${ch.id}/overview`);
    ytOverview = ovData.yt || {};
  } catch {}
  if (!document.body.contains(pane)) return;

  const y = ytOverview;
  if (y.at && $("#ov-yt-updated", pane)) {
    $("#ov-yt-updated", pane).textContent = `${ch.yt_connected ? "Đã kết nối OAuth · " : ""}Cập nhật ${ago(y.at)}${y.handle ? ` · ${y.handle}` : ""}`;
  }
  const mu = y.month_uploads || { long: 0, short: 0 };
  const ytMetricsEl = $("#ov-yt-metrics", pane);
  if (ytMetricsEl) {
    if (!y.channel_id && !ch.yt_connected && !opp?.yt_views) {
      ytMetricsEl.innerHTML = '<div class="empty" style="padding:20px">Chưa có dữ liệu kênh YouTube. Hãy kết nối YouTube OAuth hoặc dán link kênh UC... ở tab Đa nền tảng rồi bấm Làm mới.</div>';
    } else {
      ytMetricsEl.innerHTML = `
        <div class="social-stat-grid">
          <div class="sstat">
            <span class="sstat-lbl">👥 Người đăng ký</span>
            <b class="sstat-val">${y.subs != null ? fmtFull(y.subs) : (y.subs_text ? esc(y.subs_text) : "Ẩn / —")}</b>
            ${y.subs_today ? `<small class="tiny" style="color:${y.subs_today > 0 ? "var(--ok)" : "var(--text-3)"}">${y.subs_today > 0 ? "+" : ""}${fmtFull(y.subs_today)} hôm nay</small>` : ""}
          </div>
          <div class="sstat">
            <span class="sstat-lbl">👁️ Tổng lượt xem</span>
            <b class="sstat-val">${fmtFull(y.views ?? opp?.yt_views ?? 0)}</b>
          </div>
          <div class="sstat">
            <span class="sstat-lbl">📈 Xem hôm nay</span>
            <b class="sstat-val" style="color:${(y.today || 0) > 0 ? "var(--ok)" : "inherit"}">${y.today != null ? (y.today > 0 ? "+" : "") + fmtFull(y.today) : "—"}</b>
          </div>
          <div class="sstat">
            <span class="sstat-lbl">🗓️ Xem tháng này</span>
            <b class="sstat-val" style="color:${(y.month || 0) > 0 ? "var(--ok)" : "inherit"}">${y.month != null ? (y.month > 0 ? "+" : "") + fmtFull(y.month) : "—"}</b>
          </div>
          <div class="sstat">
            <span class="sstat-lbl">👍 Tổng lượt thích</span>
            <b class="sstat-val">${fmtFull(y.likes ?? opp?.yt_likes ?? 0)}</b>
          </div>
          <div class="sstat">
            <span class="sstat-lbl">💬 Tổng bình luận</span>
            <b class="sstat-val">${fmtFull(y.comments ?? opp?.yt_comments ?? 0)}</b>
          </div>
        </div>
        <div class="between tiny" style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border)">
          <span>Đăng tháng này: <b>${mu.long || 0} Video dài</b> · <b>${mu.short || 0} Shorts</b></span>
          <span class="badge ${y.long_uploads === "allowed" ? "ok" : ""}">${y.long_uploads === "allowed" ? "✓ Đã xác minh SĐT (>15p & thumb)" : "SĐT: Chưa xác minh / Chưa rõ"}</span>
        </div>
      `;
    }
  }

  if ($("#ov-ypp-slot", pane)) {
    $("#ov-ypp-slot", pane).innerHTML = renderYppSection(y);
  }

  // Published YouTube Longs, Shorts & Facebook Videos Switcher
  const longs = y.all_longs || y.longs || [];
  const shorts = y.all_shorts || y.shorts || [];
  $("#cnt-yt-long", pane).textContent = String(longs.length);
  $("#cnt-yt-short", pane).textContent = String(shorts.length);
  const topStarId = [y.top_long, y.top_short].filter(Boolean).sort((a, b) => Number(b.views || 0) - Number(a.views || 0))[0]?.id;

  let curPubTab = longs.length ? "yt_long" : shorts.length ? "yt_short" : onFb.length ? "fb" : "yt_long";
  const drawPublishedTab = () => {
    $$("[data-pubtab]", pane).forEach((b) => b.classList.toggle("primary", b.dataset.pubtab === curPubTab));
    const host = $("#ov-pub-body", pane);
    if (!host) return;
    if (curPubTab === "yt_long" || curPubTab === "yt_short") {
      const arr = curPubTab === "yt_short" ? shorts : longs;
      if (!arr.length) {
        host.innerHTML = `<div class="empty" style="padding:24px">Chưa có ${curPubTab === "yt_short" ? "Short" : "Video dài"} nào được đọc từ kênh YouTube.</div>`;
        return;
      }
      host.innerHTML = `<div class="${curPubTab === "yt_short" ? "pub-shorts-grid" : "pub-videos-grid"}">
        ${arr.slice(0, 24).map((it) => {
          const privLbl = it.privacy === "private" ? "Riêng tư" : it.privacy === "unlisted" ? "Không công khai" : "";
          return `<article class="pub-media-card ${it.short ? "is-short" : ""}">
            <div class="pub-thumb-wrap">
              <a href="https://www.youtube.com/${it.short ? "shorts/" : "watch?v="}${encodeURIComponent(it.id)}" target="_blank" rel="noopener">
                <img src="${esc(it.thumb || `https://i.ytimg.com/vi/${it.id}/hqdefault.jpg`)}" alt="" loading="lazy">
              </a>
              ${it.id === topStarId ? '<span class="pub-top-star">★ Tiêu biểu</span>' : ""}
              ${privLbl ? `<span class="pub-priv-tag">${esc(privLbl)}</span>` : ""}
              <div class="pub-stats-bar">
                <span>👁️ ${fmtNum(it.views || 0)}</span>
                ${it.likes != null ? `<span>👍 ${fmtNum(it.likes)}</span>` : ""}
                ${it.comments != null ? `<span>💬 ${fmtNum(it.comments)}</span>` : ""}
              </div>
            </div>
            <div class="pub-meta">
              <a class="pub-title" href="https://www.youtube.com/${it.short ? "shorts/" : "watch?v="}${encodeURIComponent(it.id)}" target="_blank" rel="noopener" title="${esc(it.title)}">${esc(it.title || "(Không tiêu đề)")}</a>
              <div class="between tiny" style="margin-top:4px">
                <span>${it.at ? new Date(it.at).toLocaleDateString("vi-VN") : ""}</span>
                ${privLbl ? `<button type="button" class="btn small primary" style="padding:2px 6px;font-size:11.5px" data-yt-pub="${esc(it.id)}">Công khai ngay</button>` : ""}
                <button type="button" class="btn small ghost" style="padding:2px 6px;font-size:11.5px" data-yt-edit="${esc(it.id)}">✏️ Sửa</button>
              </div>
            </div>
          </article>`;
        }).join("")}
      </div>`;
      $$("[data-yt-pub]", host).forEach((b) => {
        b.onclick = async () => {
          const item = arr.find((x) => x.id === b.dataset.ytPub);
          if (!confirm(`Công khai ngay video "${item?.title || b.dataset.ytPub}" trên YouTube? Mọi người sẽ xem được.`)) return;
          b.disabled = true;
          try {
            await api(`/api/channels/${ch.id}/yt/${encodeURIComponent(b.dataset.ytPub)}/privacy`, "POST", { privacy: "public" });
            reloadChannel();
          } catch (e) { b.disabled = false; alert(e.message || String(e)); }
        };
      });
      $$("[data-yt-edit]", host).forEach((b) => {
        b.onclick = () => {
          const item = arr.find((x) => x.id === b.dataset.ytEdit);
          if (item) openYoutubeVideoQuickEdit(ch, item, nav, reloadChannel);
        };
      });
      return;
    }

    // Facebook tab
    if (!onFb.length) {
      host.innerHTML = '<div class="empty" style="padding:24px">Chưa có video nào đăng lên Trang Facebook từ máy này.</div>';
      return;
    }
    host.innerHTML = `<div class="pub-videos-grid">
      ${onFb.map((v) => {
        const fbs = v.meta?.fb?.stats || {};
        const fbUrl = v.meta?.fb?.url || v.meta?.fb?.permalink || "#";
        return `<article class="pub-media-card">
          <div class="pub-thumb-wrap">
            <a href="${esc(fbUrl)}" target="_blank" rel="noopener">
              ${v.has_thumb
                ? `<img src="/thumb/${v.id}/thumbnail.jpg?w=480" alt="" loading="lazy">`
                : '<div style="width:100%;height:100%;display:grid;place-items:center;color:var(--text-3)">Facebook Video</div>'}
            </a>
            <div class="pub-stats-bar">
              <span>👁️ ${fmtNum(fbs.views ?? v.meta?.fb?.views ?? 0)}</span>
              <span>👍 ${fmtNum(fbs.likes || 0)}</span>
              <span>💬 ${fmtNum(fbs.comments || 0)}</span>
            </div>
          </div>
          <div class="pub-meta">
            <a class="pub-title" href="${esc(fbUrl)}" target="_blank" rel="noopener">${esc(v.title || v.topic || `Video #${v.id}`)}</a>
            <div class="between tiny" style="margin-top:4px">
              <span>${v.publish_at ? new Date(v.publish_at).toLocaleDateString("vi-VN") : ago(v.updated_at)}</span>
              <button type="button" class="btn small ghost" style="padding:2px 6px;font-size:11.5px" data-open-local="${v.id}">Chi tiết #${v.id}</button>
            </div>
          </div>
        </article>`;
      }).join("")}
    </div>`;
    $$("[data-open-local]", host).forEach((b) => { b.onclick = () => nav(`#/v/${b.dataset.openLocal}`); });
  };

  $$("[data-pubtab]", pane).forEach((b) => {
    b.onclick = () => { curPubTab = b.dataset.pubtab; drawPublishedTab(); };
  });
  drawPublishedTab();
}

/* ---- Tab 3: Channel Comments Inbox (YouTube + Facebook) with AI Draft & Direct Reply ---- */
async function renderChannelComments(pane, ch, nav) {
  let filter = "all";
  pane.innerHTML = `
    <section class="card">
      <div class="card-head">
        <div>
          <h2>💬 Bình luận Khán giả & Trả lời AI (YouTube · Facebook)</h2>
          <div class="muted">Đọc bình luận mới dưới các video của kênh, duyệt câu trả lời AI viết sẵn hoặc gõ phản hồi gửi thẳng lên kênh.</div>
        </div>
        <div class="row" style="gap:8px">
          <button type="button" class="btn primary" id="cm-scan-btn" ${ch.yt_connected ? "" : "disabled"}>🔄 Quét bình luận mới</button>
        </div>
      </div>
      ${!ch.yt_connected ? '<div class="card" style="background:var(--warn-soft);border-color:rgba(245,158,11,.45);margin-bottom:12px;padding:10px 12px;font-size:13px">⚠️ Kênh chưa đăng nhập YouTube OAuth nên chưa quét được bình luận mới từ YouTube. Hãy kết nối ở tab Tổng quan.</div>' : ""}
      <div class="row" id="cm-filters" style="gap:6px;margin-bottom:12px"></div>
      <div id="cm-list"><div class="muted">Đang tải danh sách bình luận…</div></div>
    </section>
  `;

  let data = { items: [], connected: ch.yt_connected };
  const loadData = async () => {
    try {
      data = await api(`/api/channels/${ch.id}/comments`);
    } catch (e) {
      $("#cm-list", pane).innerHTML = `<div class="empty">Lỗi tải bình luận: ${esc(e.message)}</div>`;
      return;
    }
    draw();
  };

  const tsOf = (c) => (typeof c.at === "number" ? c.at : (Date.parse(c.at) / 1000 || 0));
  const isWaiting = (c) => ["new", "draft"].includes(c.status) && !c.own;

  const draw = () => {
    const items = data.items || [];
    const byId = {};
    const threads = [];
    for (const c of items) {
      if (!c.parent) {
        const t = { ...c, kids: (c.replies || []).map((r) => ({ ...r })) };
        byId[c.id] = t;
        threads.push(t);
      }
    }
    for (const c of items) {
      if (c.parent) {
        const t = byId[c.parent];
        if (!t) { threads.push({ ...c, kids: [] }); continue; }
        const k = t.kids.find((r) => r.id === c.id);
        if (k) Object.assign(k, c);
        else t.kids.push({ ...c });
      }
    }
    threads.forEach((t) => t.kids.sort((a, b) => tsOf(a) - tsOf(b)));

    const FILTERS = {
      all: ["Tất cả", () => true],
      todo: ["⏳ Chờ trả lời / Duyệt AI", (t) => isWaiting(t) || t.kids.some(isWaiting)],
      viewers: ["👥 Khán giả", (t) => !t.own],
      own: ["✓ Đã trả lời", (t) => t.own || ["sent", "answered"].includes(t.status) || t.kids.some((k) => k.own)],
    };

    $("#cm-filters", pane).innerHTML = Object.entries(FILTERS).map(([k, [lbl, fn]]) =>
      `<button type="button" class="btn small ${filter === k ? "primary" : ""}" data-cmf="${k}">${esc(lbl)} <span class="badge" style="margin-left:4px">${threads.filter(fn).length}</span></button>`
    ).join("");
    $$("[data-cmf]", pane).forEach((b) => { b.onclick = () => { filter = b.dataset.cmf; draw(); }; });

    const shown = threads.filter(FILTERS[filter][1]);
    const listHost = $("#cm-list", pane);
    if (!shown.length) {
      listHost.innerHTML = `<div class="empty">${threads.length ? "Không có bình luận nào trong bộ lọc này." : "Chưa có bình luận nào được lưu. Bấm 'Quét bình luận mới' ở góc phải."}</div>`;
      return;
    }

    const ST_BADGE = {
      new: ["Chưa trả lời", "warn"],
      draft: ["AI soạn sẵn · Chờ gửi", "info"],
      sent: ["Đã trả lời", "ok"],
      answered: ["Đã trả lời", "ok"],
      skipped: ["Đã bỏ qua", ""],
    };

    listHost.innerHTML = `<div class="stack" style="gap:10px">${shown.slice(0, 120).map((t) => {
      const [stTxt, stCls] = ST_BADGE[t.status] || [t.status || "", ""];
      const canReply = Boolean(t.video) && !t.own && ["new", "draft", "skipped"].includes(t.status || "new");
      const whenStr = tsOf(t) ? new Date(tsOf(t) * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";
      return `<article class="card" style="background:var(--surface-2);margin:0;padding:12px 14px" data-cm-vid="${t.video || ""}" data-cm-id="${esc(t.id)}">
        <div class="between" style="gap:8px;flex-wrap:wrap;margin-bottom:6px">
          <div class="row" style="gap:8px">
            ${platIcon(t.platform === "facebook" ? "facebook" : "youtube", 15)}
            <strong>${esc(t.own ? `${ch.name} (Chủ kênh)` : (t.author || "Khán giả"))}</strong>
            ${t.likes ? `<span class="badge">👍 ${fmtFull(t.likes)}</span>` : ""}
            ${!t.own && stTxt ? `<span class="badge ${stCls}">${esc(stTxt)}</span>` : ""}
            <span class="tiny">${esc(whenStr)}</span>
          </div>
          <div class="row" style="gap:6px">
            ${t.video_title ? `<span class="tiny" style="max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">🎬 ${esc(t.video_title)}</span>` : ""}
            ${t.youtube_id ? `<a class="btn small ghost" style="padding:2px 6px" href="https://www.youtube.com/${t.short ? "shorts/" : "watch?v="}${encodeURIComponent(t.youtube_id)}" target="_blank" rel="noopener">YouTube ↗</a>` : ""}
            ${t.video ? `<button type="button" class="btn small ghost" style="padding:2px 6px" data-go-vid="${t.video}">#${t.video}</button>` : ""}
          </div>
        </div>
        <div style="font-size:13.5px;white-space:pre-wrap;margin-bottom:8px">${esc(t.text || "")}</div>
        ${t.kids.length ? `<div class="stack" style="gap:6px;padding-left:14px;border-left:2px solid var(--border);margin-bottom:8px">
          ${t.kids.map((k) => `<div class="tiny"><b style="color:var(--text)">${esc(k.own ? `${ch.name} (Kênh)` : (k.author || "Khán giả"))}:</b> ${esc(k.text || "")}</div>`).join("")}
        </div>` : ""}
        ${canReply ? `
          <div style="margin-top:6px;padding-top:8px;border-top:1px dashed var(--border)">
            ${t.why ? `<div class="tiny" style="color:var(--info);margin-bottom:4px">🤖 Gợi ý AI: ${esc(t.why)}</div>` : ""}
            <div class="row" style="gap:8px;align-items:flex-start">
              <textarea class="cm-reply-inp" rows="2" style="flex:1" placeholder="Nhập câu trả lời gửi lên ${t.platform === "facebook" ? "Facebook" : "YouTube"}…">${esc(t.reply || "")}</textarea>
              <div class="stack" style="gap:5px">
                <button type="button" class="btn small primary" data-cm-send="1">🚀 Gửi trả lời</button>
                ${t.status !== "skipped" ? '<button type="button" class="btn small" data-cm-skip="1">Bỏ qua</button>' : ""}
              </div>
            </div>
          </div>
        ` : (t.reply && t.status === "sent" && !t.kids.some((k) => k.own) ? `<div class="tiny" style="color:var(--ok);margin-top:4px">✓ Đã trả lời: ${esc(t.reply)}</div>` : "")}
      </article>`;
    }).join("")}</div>`;

    $$("[data-go-vid]", listHost).forEach((b) => { b.onclick = () => nav(`#/v/${b.dataset.goVid}`); });
    $$("[data-cm-send]", listHost).forEach((b) => {
      b.onclick = () => runAction(async () => {
        const card = b.closest("[data-cm-id]");
        const vid = Number(card.dataset.cmVid);
        const cidStr = encodeURIComponent(card.dataset.cmId);
        const txt = card.querySelector(".cm-reply-inp").value.trim();
        if (!txt) throw new Error("Hãy nhập nội dung trả lời trước khi gửi.");
        await api(`/api/videos/${vid}/comments/${cidStr}/send`, "POST", { text: txt });
        await loadData();
      }, "Đã đăng câu trả lời lên kênh!");
    });
    $$("[data-cm-skip]", listHost).forEach((b) => {
      b.onclick = () => runAction(async () => {
        const card = b.closest("[data-cm-id]");
        const vid = Number(card.dataset.cmVid);
        const cidStr = encodeURIComponent(card.dataset.cmId);
        await api(`/api/videos/${vid}/comments/${cidStr}/skip`, "POST", {});
        await loadData();
      }, "Đã đánh dấu bỏ qua.");
    });
  };

  $("#cm-scan-btn", pane).onclick = async () => {
    const btn = $("#cm-scan-btn", pane);
    btn.disabled = true;
    btn.textContent = "⏳ Đang quét bình luận…";
    const r = await runAction(() => api(`/api/channels/${ch.id}/comments/scan`, "POST"));
    btn.disabled = false;
    btn.textContent = "🔄 Quét bình luận mới";
    if (r) {
      data = r;
      draw();
      toast(r.errors?.length ? `Đã quét (${r.errors[0]})` : "Đã đọc bình luận mới nhất từ kênh!", r.errors?.length ? "info" : "ok");
    }
  };

  loadData();
}

function renderProduction(pane, ch, nav) {
  const ctype = ch.config?.content_type || "facts";
  const isSourceBased = ctype === "vietsub" || ctype === "audiostory";
  const otherChannels = myChannels().filter((x) => x.id !== ch.id && x.config?.language !== ch.config?.language);

  pane.innerHTML = `
    <section class="card" id="create-box" style="margin-bottom:14px"></section>
    <section class="card">
      <div class="card-head">
        <h2>Danh sách Video của kênh</h2>
        <div class="row">
          <input id="cv-q" style="width:220px" placeholder="Tìm video…">
          <select id="cv-st" style="width:auto">
            <option value="">Tất cả trạng thái</option>
            <option value="wait">Cần duyệt / Lỗi</option>
            <option value="run">Đang chạy / Chờ lượt</option>
            <option value="published">Đã đăng</option>
          </select>
        </div>
      </div>
      <div id="cv-list" class="stack"></div>
    </section>
  `;

  if (isSourceBased) renderSmartSourceCreator($("#create-box", pane), ch, () => renderProduction(pane, ch, nav));
  else renderAiTopicCreator($("#create-box", pane), ch, () => renderProduction(pane, ch, nav));

  const drawVideos = () => {
    const q = ($("#cv-q", pane)?.value || "").trim().toLowerCase();
    const st = $("#cv-st", pane)?.value || "";
    let list = videosOf(ch.id);
    if (st === "wait") list = list.filter((v) => ["review", "script_review", "refs", "music", "gate", "error"].includes(v.status));
    else if (st === "run") list = list.filter((v) => ["running", "uploading", "queued"].includes(v.status));
    else if (st === "published") list = list.filter((v) => v.status === "published");
    if (q) list = list.filter((v) => (`#${v.id} ${v.title || ""} ${v.topic || ""}`).toLowerCase().includes(q));

    const host = $("#cv-list", pane);
    if (!list.length) {
      host.innerHTML = '<div class="empty">Chưa có video nào trong danh sách này.</div>';
      return;
    }
    host.innerHTML = list.map((v) => {
      const [stLbl, stCls] = STATUS_META[v.status] || [v.status, ""];
      const yts = v.meta?.stats;
      const fbs = v.meta?.fb?.stats;
      return `<div class="between" style="padding:11px 12px;border-radius:8px;background:var(--surface-2);border:1px solid var(--border);gap:10px;flex-wrap:wrap">
        <div style="min-width:0;flex:1">
          <div class="row" style="gap:8px;flex-wrap:wrap">
            <a href="#/v/${v.id}" style="font-weight:650;color:var(--text)">#${v.id} · ${esc(v.title || v.topic || "Chưa đặt tiêu đề")}</a>
            <span class="badge ${stCls}">${esc(stLbl)}</span>
            ${yts ? `<span class="badge" title="Số liệu YouTube">${platIcon("youtube", 12)} 👁️ ${fmtNum(yts.viewCount || 0)} · 👍 ${fmtNum(yts.likeCount || 0)} · 💬 ${fmtNum(yts.commentCount || 0)}</span>` : ""}
            ${v.meta?.fb ? `<span class="badge" title="Số liệu Facebook Page">${platIcon("facebook", 12)} 👁️ ${fmtNum(fbs?.views ?? v.meta.fb.views ?? 0)} · 👍 ${fmtNum(fbs?.likes || 0)} · 💬 ${fmtNum(fbs?.comments || 0)}</span>` : ""}
          </div>
          <div class="tiny" style="margin-top:3px">${ago(v.updated_at)}${v.step ? ` · ${esc(v.step)}` : ""}${v.youtube_id ? ` · YouTube: ${esc(v.youtube_id)}` : ""}</div>
        </div>
        <div class="row" style="gap:6px">
          ${otherChannels.length && ctype === "facts" ? `<select class="clone-sel" data-cv="${v.id}" style="width:auto;padding:4px 8px;font-size:12px"><option value="">Nhân bản sang…</option>${otherChannels.map((oc) => `<option value="${oc.id}">${esc(oc.name)} (${esc(oc.config.language)})</option>`).join("")}</select>` : ""}
          <button class="btn small primary" data-vopen="${v.id}">Mở xử lý</button>
        </div>
      </div>`;
    }).join("");

    $$("[data-vopen]", host).forEach((b) => { b.onclick = () => nav(`#/v/${b.dataset.vopen}`); });
    $$(".clone-sel", host).forEach((sel) => {
      sel.onchange = () => {
        const targetId = Number(sel.value);
        if (!targetId) return;
        const srcVid = Number(sel.dataset.cv);
        sel.value = "";
        runAction(async () => {
          const r = await api(`/api/videos/${srcVid}/clone`, "POST", { channel_id: targetId, enqueue: true });
          await refreshLive();
          toast(`Đã nhân bản thành Video #${r.video_id} ở kênh đích!`, "ok", 5000);
        });
      };
    });
  };
  drawVideos();
  $("#cv-q", pane).oninput = drawVideos;
  $("#cv-st", pane).onchange = drawVideos;
}

/* Fix #5: Smart Douyin / Source Picker instead of dumping a chaotic raw link list */
async function renderSmartSourceCreator(box, ch, onCreated) {
  const c = ch.config || {};
  const isAudio = c.content_type === "audiostory";
  box.innerHTML = `
    <div class="card-head">
      <div>
        <h2>Tạo video mới thông minh (${isAudio ? "Truyện Audio" : "Vietsub / Douyin"})</h2>
        <div class="muted">Tự động xếp hạng nguồn/bộ có hiệu suất view cao nhất & còn tập mới — không phải dò tay từng link Douyin.</div>
      </div>
      <div class="row">
        <label class="tiny" for="smart-n">Số video:</label>
        <input id="smart-n" type="number" min="1" max="20" value="${c.crawl_count || 1}" style="width:72px">
        <button class="btn primary" id="smart-go">Lấy từ nguồn đang chọn</button>
      </div>
    </div>
    <div id="smart-rec"><div class="muted">Đang chấm điểm & xếp hạng các nguồn tốt nhất…</div></div>
    <details class="fold" style="margin-top:12px">
      <summary>Hoặc dán link video cụ thể / xem danh sách link nguồn gốc</summary>
      <div class="stack" style="margin-top:10px">
        <textarea id="manual-links" rows="2" placeholder="Dán 1 hoặc nhiều link Douyin / Bilibili (mỗi dòng 1 link)…"></textarea>
        <div class="row">
          <button class="btn small primary" id="manual-add">Đưa link đã dán vào hàng đợi</button>
          <span class="tiny" id="raw-count"></span>
        </div>
        <div id="raw-links-list" class="tiny mono" style="max-height:130px;overflow:auto;padding:8px;background:var(--surface);border-radius:6px"></div>
      </div>
    </details>
  `;

  let picked = "";
  try {
    const rec = await api(`/api/studio/channels/${ch.id}/sources/recommend`);
    const groups = rec.groups || [];
    const top = rec.recommended || [];
    if (top.length) picked = top[0].pick;

    $("#raw-count", box).textContent = `Tổng ${rec.total_links} link trong cài đặt nguồn · còn ${rec.remaining_links} chưa làm`;
    $("#raw-links-list", box).innerHTML = groups.map((g) => `<div><b># ${esc(g.name)}</b> (${g.remaining}/${g.total} chưa làm)</div>${(g.links || []).slice(0, 6).map((u) => `<div>· ${esc(u)}</div>`).join("")}`).join("") || "Chưa có link nào. Thêm ở tab Thông số kênh.";

    const host = $("#smart-rec", box);
    if (!groups.length) {
      host.innerHTML = '<div class="empty">Chưa có nguồn nào. Vào tab <b>Thông số kênh</b> → tìm <b>Nguồn</b> để dán link Douyin / Bilibili.</div>';
    } else {
      const renderCards = (arr) => arr.map((g) => `
        <article class="src-card ${g.recommended ? "top" : ""} ${g.pick === picked ? "picked" : ""}" data-pick="${esc(g.pick)}">
          ${g.thumb ? `<img class="src-thumb" src="${esc(g.thumb)}" alt="">` : ""}
          <div class="between">
            <strong style="font-size:13.5px">${esc(g.name)}</strong>
            ${g.recommended ? `<span class="badge warn">★ Đề xuất #${g.rank}</span>` : `<span class="badge">${g.score}đ</span>`}
          </div>
          <div class="tiny" style="color:${g.recommended ? "var(--text)" : "var(--text-2)"}">${esc(g.reason)}</div>
          <div class="row" style="gap:6px">
            <span class="badge ${g.remaining ? "ok" : ""}">Còn ${g.remaining}/${g.total}</span>
            ${g.views ? `<span class="badge info">${fmtNum(g.views)} view</span>` : ""}
            ${g.series ? '<span class="badge primary">Series</span>' : ""}
          </div>
        </article>`).join("");

      const others = groups.filter((g) => !g.recommended);
      host.innerHTML = `
        <div class="tiny" style="margin-bottom:8px">Bấm chọn 1 thẻ đề xuất bên dưới rồi bấm <b>Lấy từ nguồn đang chọn</b>:</div>
        <div class="src-grid" id="src-top-grid">${renderCards(top.length ? top : groups.slice(0, 3))}</div>
        ${others.length ? `<details class="fold" style="margin-top:10px"><summary>Xem thêm ${others.length} nguồn khác (điểm thấp hơn hoặc đã làm hết)</summary><div class="src-grid" style="margin-top:10px">${renderCards(others)}</div></details>` : ""}
      `;
      $$(".src-card", host).forEach((card) => {
        card.onclick = () => {
          picked = card.dataset.pick;
          $$(".src-card", host).forEach((x) => x.classList.toggle("picked", x === card));
        };
      });
    }
  } catch (e) {
    $("#smart-rec", box).innerHTML = `<div class="muted">Chưa tải được bảng xếp hạng nguồn: ${esc(e.message)}</div>`;
  }

  $("#smart-go", box).onclick = () => runAction(async () => {
    const limit = Math.max(1, Number($("#smart-n", box).value) || 1);
    const r = await api(`/api/channels/${ch.id}/crawl`, "POST", { limit, pick: picked });
    await refreshLive();
    onCreated();
    toast(r.added?.length ? `Đã lấy ${r.added.length} video mới vào hàng đợi!` : "Không có video mới ở nguồn này.", r.added?.length ? "ok" : "info");
  });

  $("#manual-add", box).onclick = () => runAction(async () => {
    const urls = $("#manual-links", box).value.split("\n").map((x) => x.trim()).filter((x) => /^https?:\/\//.test(x));
    if (!urls.length) throw new Error("Hãy dán ít nhất 1 đường link hợp lệ (http/https).");
    if (isAudio) {
      for (const u of urls) {
        const fd = new FormData();
        fd.append("url", u);
        fd.append("caption", "");
        await api(`/api/channels/${ch.id}/audiostory`, "POST", fd);
      }
    } else {
      await api("/api/videos", "POST", { channel_id: ch.id, topics: urls, notes: "", auto: 0 });
    }
    $("#manual-links", box).value = "";
    await refreshLive();
    onCreated();
  }, "Đã đưa link vào hàng đợi!");
}

function renderAiTopicCreator(box, ch, onCreated) {
  const pillars = (ch.config?.topics || "").split("\n").map((x) => x.trim()).filter(Boolean);
  box.innerHTML = `
    <div class="card-head">
      <div>
        <h2>Tạo video mới · ${esc(ch.name)}</h2>
        <div class="muted">Nhập chủ đề (mỗi dòng 1 video) hoặc để trống để AI tự chọn theo các tuyến nội dung của kênh.</div>
      </div>
      <button class="btn small" id="ai-suggest">✨ AI Đạo diễn đề xuất chủ đề</button>
    </div>
    ${pillars.length ? `<div class="row" style="margin-bottom:10px;gap:6px">${pillars.slice(0, 6).map((p) => `<button type="button" class="badge primary" style="border:none;cursor:pointer" data-pil="${esc(p)}">+ ${esc(p.split("（")[0].slice(0, 42))}</button>`).join("")}</div>` : ""}
    <div id="dir-proposals" style="margin-bottom:10px"></div>
    <div class="grid-2">
      <div>
        <label class="lbl">Chủ đề video (mỗi dòng 1 video · để trống = AI tự chọn)</label>
        <textarea id="nv-topics" rows="3" placeholder="Vd: なぜ世界最先端の半導体は日本の化学メーカー数社なしでは作れないのか？"></textarea>
      </div>
      <div>
        <label class="lbl">Ghi chú định hướng (không bắt buộc)</label>
        <textarea id="nv-notes" rows="3" placeholder="Ghi chú góc khai thác, nguồn dữ liệu, nhân vật trọng tâm…"></textarea>
      </div>
    </div>
    <div class="between" style="margin-top:10px">
      <div class="row">
        <label class="tiny" for="nv-count">Số video tự động (khi để trống chủ đề):</label>
        <input id="nv-count" type="number" min="1" max="10" value="1" style="width:72px">
        <label class="toggle" style="padding:5px 10px"><input type="checkbox" id="nv-auto-steps" checked><span class="tiny">Chạy tự động qua các bước</span></label>
      </div>
      <button class="btn primary" id="nv-submit">+ Đưa vào hàng đợi</button>
    </div>
  `;

  $$("[data-pil]", box).forEach((b) => {
    b.onclick = () => {
      const ta = $("#nv-topics", box);
      ta.value = (ta.value.trim() ? ta.value.trim() + "\n" : "") + b.dataset.pil;
    };
  });
  $("#ai-suggest", box).onclick = () => runAction(async () => {
    const pbox = $("#dir-proposals", box);
    pbox.innerHTML = '<div class="muted">AI Đạo diễn đang phân tích các video trước để đề xuất…</div>';
    const d = await api(`/api/channels/${ch.id}/director`);
    pbox.innerHTML = `<div class="src-grid">${(d.proposals || []).map((p) => `
      <div class="src-card" style="cursor:pointer" data-prop="${esc(p.topic)}">
        <strong style="font-size:13px">${esc(p.title || p.topic)}</strong>
        <div class="tiny">${esc(p.why || "")}</div>
      </div>`).join("")}</div>`;
    $$("[data-prop]", pbox).forEach((c) => {
      c.onclick = () => {
        const ta = $("#nv-topics", box);
        ta.value = (ta.value.trim() ? ta.value.trim() + "\n" : "") + c.dataset.prop;
        toast("Đã thêm đề xuất vào ô chủ đề.", "ok", 2000);
      };
    });
  });

  $("#nv-submit", box).onclick = () => runAction(async () => {
    const topics = $("#nv-topics", box).value.split("\n").map((x) => x.trim()).filter(Boolean);
    const auto = topics.length ? 0 : Math.max(1, Number($("#nv-count", box).value) || 1);
    await api("/api/videos", "POST", {
      channel_id: ch.id,
      topics,
      notes: $("#nv-notes", box).value.trim(),
      auto,
      step_auto: $("#nv-auto-steps", box).checked,
    });
    $("#nv-topics", box).value = "";
    $("#nv-notes", box).value = "";
    await refreshLive();
    onCreated();
  }, "Đã đưa video vào hàng đợi!");
}

async function renderCastFlow(pane, ch) {
  pane.innerHTML = `
    <div class="card" style="border-color:rgba(99,102,241,.4);margin-bottom:14px">
      <div class="between">
        <div>
          <h2>Dàn nhân vật & Duyệt bằng Chrome Extension</h2>
          <div class="muted">Mở Google Flow trên Chrome cùng <b>Video Factory Companion Side Panel</b> để duyệt từng prompt nhân vật, nạp ảnh mẫu và lưu thẳng vào đây.</div>
        </div>
        ${ch.config?.flow_url ? `<a class="btn primary small" href="${esc(ch.config.flow_url)}" target="_blank" rel="noopener">Mở dự án Flow ↗</a>` : ""}
      </div>
    </div>
    <div id="cast-grid" class="scene-grid"><div class="muted">Đang tải danh sách nhân vật…</div></div>
  `;
  try {
    const r = await api(`/api/ext/channels/${ch.id}/cast`);
    const list = r.cast || [];
    const grid = $("#cast-grid", pane);
    if (!list.length) {
      grid.innerHTML = '<div class="empty card" style="grid-column:1/-1">Kênh chưa có nhân vật nào trong cast.json.</div>';
      return;
    }
    grid.innerHTML = list.map((c) => {
      const front = c.views?.front;
      const portrait = c.views?.portrait;
      const preview = front?.exists ? `${front.url}?t=${front.mtime}` : portrait?.exists ? `${portrait.url}?t=${portrait.mtime}` : "";
      return `<article class="scene-card">
        ${preview ? `<img class="scene-media" src="${preview}" alt="">` : '<div class="scene-media" style="display:grid;place-items:center;color:var(--text-3)">Chưa có ảnh sheet</div>'}
        <div class="scene-body">
          <div class="between"><strong>${esc(c.name)}</strong><span class="badge ${front?.exists ? "ok" : "warn"}">${front?.exists ? "Đã có front" : "Chưa có"}</span></div>
          <div class="tiny">${esc(c.look || "Chưa có mô tả ngoại hình")}</div>
          <div style="margin-top:auto;padding-top:6px"><button class="btn small primary" data-push-cast="${esc(c.slug)}">⚡ Đẩy sang Flow</button></div>
        </div>
      </article>`;
    }).join("");
    $$("[data-push-cast]", grid).forEach((b) => {
      b.onclick = () => pushToFlowExtension({
        cid: ch.id,
        tab: "cast",
        slug: b.dataset.pushCast,
        auto_inject: true,
        flowUrl: ch.config?.flow_url || "",
      });
    });
  } catch (e) {
    $("#cast-grid", pane).innerHTML = `<div class="muted">Lỗi tải nhân vật: ${esc(e.message)}</div>`;
  }
}

/* Fix #2: Multi-platform Destination & Branding Manager (YouTube, Facebook, TikTok, Spotify, Apple Music/Podcasts, Instagram, X) */
const openSuggestPids = new Set();

function renderSuggestBox(p) {
  const sug = p.suggest;
  if (!sug) return "";
  const isOpen = openSuggestPids.has(p.id);
  return `
    <details class="mp-suggest-box" data-sug-fold="${esc(p.id)}" ${isOpen ? "open" : ""}>
      <summary class="between">
        <span>✨ <b>AI Suggest · Gợi ý thương hiệu ${esc(p.name)}</b></span>
        <span class="tiny">Bấm để đóng/mở</span>
      </summary>
      <div class="mp-sug-body">
        <div class="between" style="gap:8px;flex-wrap:wrap">
          <div class="tiny">Handle gợi ý: <b style="color:var(--text)">${esc(sug.suggested_handle || "")}</b></div>
          <div class="row" style="gap:5px">
            <button type="button" class="btn small" data-apply-handle="${esc(sug.suggested_handle || "")}">Áp dụng tên</button>
            <button type="button" class="btn small" data-brand-suggest="${esc(p.id)}" data-force="1">↻ Gợi ý mới</button>
          </div>
        </div>
        ${sug.tagline ? `<div class="tiny">Tagline bìa: <span style="color:var(--warn);font-weight:600">"${esc(sug.tagline)}"</span></div>` : ""}
        ${sug.bio ? `<div class="mp-sug-bio">
          <div class="tiny" style="flex:1"><b>Bio:</b> ${esc(sug.bio)}</div>
          <button type="button" class="btn small ghost" data-copy-txt="${esc(sug.bio)}" title="Copy Bio">📋</button>
        </div>` : ""}
        ${sug.strategy_tip ? `<div class="tiny" style="color:var(--info)">💡 ${esc(sug.strategy_tip)}</div>` : ""}
        <div class="row" style="gap:6px;margin-top:4px">
          <button type="button" class="btn small primary" data-sug-draw="cover" data-pid="${esc(p.id)}">🖼️ Vẽ Ảnh bìa theo gợi ý</button>
          <button type="button" class="btn small primary" data-sug-draw="avatar" data-pid="${esc(p.id)}">👤 Vẽ Avatar theo gợi ý</button>
        </div>
      </div>
    </details>
  `;
}

function renderMultiPlatform(pane, ch, onReload) {
  const plats = ch.platforms || [];
  const cfg = ch.config || {};
  const initial = (ch.name || "K").trim().charAt(0).toUpperCase();

  pane.innerHTML = `
    <section class="card" style="margin-bottom:14px">
      <div class="card-head">
        <div>
          <h2>Liên kết & Nhận diện Đa Nền Tảng</h2>
          <div class="muted">Quản lý Icon, Ảnh bìa (Cover), Avatar, AI Suggest thương hiệu và cấu hình xuất bản cho từng kênh mạng xã hội.</div>
        </div>
        <button class="btn primary" id="mp-save">💾 Lưu cấu hình đa nền tảng</button>
      </div>
      <div class="grid-2" id="mp-grid">
        ${plats.map((p) => {
          const canSync = (p.id === "youtube" || p.id === "facebook") && (p.connected || p.url);
          return `
          <article class="mp-card" data-pid="${esc(p.id)}">
            <div class="mp-banner" style="background:${platBannerBg(p.id)}">
              ${p.cover_url
                ? `<img class="mp-cover-img" src="${esc(p.cover_url)}" alt="${esc(p.name)} cover" data-zoom-img="${esc(p.cover_url)}" data-zoom-lbl="Ảnh bìa ${esc(p.name)} · ${esc(ch.name)}">`
                : `<div class="mp-cover-placeholder" data-brand-gen="cover" data-pid="${esc(p.id)}">
                    <div class="mp-watermark">${platIcon(p.id, 46)}</div>
                    <span>Chưa có ảnh bìa · Bấm <b>Gen Ảnh bìa</b> (${esc(p.cover_hint || "16:9")})</span>
                  </div>`}
              <div class="mp-banner-top">
                <div class="mp-plat-pill">
                  ${platIcon(p.id, 18)}
                  <strong>${esc(p.name)}</strong>
                  <span class="badge ${p.connected ? "ok" : p.enabled ? "info" : ""}">${p.connected ? "Đã kết nối" : p.enabled ? "Đã bật" : "Chưa bật"}</span>
                  ${p.cover_url && !p.own_cover ? '<span class="badge" style="font-size:10px;opacity:.9">Bìa chung</span>' : ""}
                </div>
                <div class="row" style="gap:6px">
                  ${p.cover_url ? `<a class="mp-icon-pill" href="${esc(p.cover_url.split("?")[0])}?dl=1" download title="Tải ảnh bìa về">⬇️</a>` : ""}
                  <label class="mp-enable-pill">
                    <input type="checkbox" style="width:15px;height:15px" data-mp="enabled" ${p.enabled ? "checked" : ""}> Bật
                  </label>
                </div>
              </div>
            </div>

            <div class="mp-body">
              <div class="mp-profile-bar">
                <div class="mp-avatar-wrap" title="${p.avatar_url ? "Bấm để xem Avatar" : "Bấm để tạo Avatar"}">
                  ${p.avatar_url
                    ? `<img class="mp-avatar" src="${esc(p.avatar_url)}" alt="${esc(p.name)} avatar" data-zoom-img="${esc(p.avatar_url)}" data-zoom-lbl="Avatar ${esc(p.name)} · ${esc(ch.name)}">`
                    : `<div class="mp-avatar mp-avatar-empty" style="border-color:${esc(p.color)}" data-brand-gen="avatar" data-pid="${esc(p.id)}">${esc(initial)}</div>`}
                  <span class="mp-avatar-badge">${platIcon(p.id, 15)}</span>
                </div>
                <div class="mp-title-meta">
                  <div class="between" style="gap:6px">
                    <strong style="font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(p.handle || ch.name)}</strong>
                    <span class="tiny" style="white-space:nowrap">${esc(p.cover_hint || "")}</span>
                  </div>
                  <div class="tiny" style="margin-top:2px">${esc(p.desc)}</div>
                </div>
              </div>

              <div class="mp-brand-actions">
                <button type="button" class="btn small primary" data-brand-gen="cover" data-pid="${esc(p.id)}">🖼️ Gen Ảnh bìa</button>
                <button type="button" class="btn small primary" data-brand-gen="avatar" data-pid="${esc(p.id)}">👤 Gen Avatar</button>
                <button type="button" class="btn small mp-ai-btn" data-brand-suggest="${esc(p.id)}">✨ AI Suggest</button>
                <label class="btn small" style="cursor:pointer" title="Tải ảnh bìa từ máy lên">
                  📤 Up Bìa<input type="file" accept="image/*" hidden data-up-kind="cover" data-pid="${esc(p.id)}">
                </label>
                <label class="btn small" style="cursor:pointer" title="Tải Avatar từ máy lên">
                  📤 Up Avatar<input type="file" accept="image/*" hidden data-up-kind="avatar" data-pid="${esc(p.id)}">
                </label>
                ${canSync ? `<button type="button" class="btn small ghost" data-brand-sync="${esc(p.id)}" title="Lấy ảnh đại diện / ảnh bìa thực tế từ kênh đã nối">🔄 Đồng bộ</button>` : ""}
              </div>

              <div class="mp-sug-slot">${renderSuggestBox(p)}</div>

              <div class="grid-2" style="gap:8px;margin-top:10px">
                <div><label class="lbl">Tên kênh / Handle</label><input data-mp="handle" value="${esc(p.handle)}" placeholder="@handle hoặc tên trang"></div>
                <div><label class="lbl">Định dạng xuất</label><select data-mp="mode">${(p.modes || []).map((m) => `<option value="${esc(m)}" ${p.mode === m ? "selected" : ""}>${esc(m)}</option>`).join("")}</select></div>
                <div style="grid-column:1/-1"><label class="lbl">Link kênh / RSS Feed</label><input data-mp="url" value="${esc(p.url)}" placeholder="https://..."></div>
              </div>
              ${p.id === "youtube" ? `<div class="row" style="margin-top:10px"><button class="btn small ${p.connected ? "" : "primary"}" id="mp-yt-connect">${p.connected ? "Kết nối lại YouTube OAuth" : "Đăng nhập YouTube OAuth"}</button></div>` : ""}
              ${p.id === "facebook" ? `<div class="row" style="margin-top:10px;gap:6px">
                <button type="button" class="btn small ${p.connected ? "" : "primary"}" id="mp-fb-connect">${p.connected ? "Kết nối lại Facebook OAuth" : "Đăng nhập Facebook OAuth"}</button>
                <button type="button" class="btn small" id="mp-fb-token">🔑 Dán Page Token</button>
              </div>` : ""}
            </div>
          </article>`;
        }).join("")}
      </div>
    </section>

    <section class="card">
      <div class="card-head"><h2>Lịch đăng tự động</h2></div>
      <div class="grid-3">
        <div><label class="lbl">Các thứ trong tuần (vd: 3,5,7 hoặc CN)</label><input id="sch-days" value="${esc(cfg.publish_days || "")}"></div>
        <div><label class="lbl">Giờ đăng (HH:MM)</label><input id="sch-time" value="${esc(cfg.publish_time || "")}" placeholder="19:30"></div>
        <div><label class="lbl">Luôn làm sẵn trước (số video)</label><input id="sch-keep" type="number" min="0" max="20" value="${cfg.keep_ready || 0}"></div>
      </div>
      <div style="margin-top:12px"><button class="btn primary small" id="sch-save">Lưu lịch đăng</button></div>
    </section>
  `;

  // Bind broken remote image fallback cleanly so broken external links never show ugly broken icon
  $$(".mp-cover-img, .mp-avatar", pane).forEach((img) => {
    img.onerror = () => { img.style.display = "none"; };
  });

  // Image zoom lightbox
  $$("[data-zoom-img]", pane).forEach((el) => {
    el.onclick = () => openQuickImagePreview(el.dataset.zoomImg, el.dataset.zoomLbl || ch.name);
  });

  // Gen Cover / Gen Avatar modal
  $$("[data-brand-gen]", pane).forEach((btn) => {
    btn.onclick = () => {
      const plat = plats.find((x) => x.id === btn.dataset.pid);
      if (plat) openPlatformArtModal(ch, plat, btn.dataset.brandGen, onReload);
    };
  });

  // Quick upload cover / avatar from disk
  $$("[data-up-kind]", pane).forEach((inp) => {
    inp.onchange = () => {
      const f = inp.files?.[0];
      if (!f) return;
      const pid = inp.dataset.pid;
      const kind = inp.dataset.upKind;
      runAction(async () => {
        const fd = new FormData();
        fd.append("kind", kind);
        fd.append("file", f);
        await api(`/api/studio/channels/${ch.id}/platforms/${pid}/art/upload`, "POST", fd);
        await loadAll();
        onReload();
      }, `Đã cập nhật ${kind === "cover" ? "Ảnh bìa" : "Avatar"} cho ${pid}!`);
    };
  });

  // Sync live YouTube / Facebook art
  $$("[data-brand-sync]", pane).forEach((btn) => {
    btn.onclick = () => {
      const pid = btn.dataset.brandSync;
      const card = btn.closest("[data-pid]");
      const urlVal = card?.querySelector('[data-mp="url"]')?.value?.trim() || "";
      btn.disabled = true;
      btn.textContent = "⏳ Đang đồng bộ…";
      runAction(async () => {
        await api(`/api/studio/channels/${ch.id}/platforms/${pid}/art/sync`, "POST", { url: urlVal });
        await loadAll();
        onReload();
      }, "Đã đồng bộ ảnh thực tế từ kênh!").finally(() => {
        btn.disabled = false;
        btn.textContent = "🔄 Đồng bộ";
      });
    };
  });

  // AI Suggest handler + bindings inside suggest drawer
  const bindSuggestEvents = (scope) => {
    $$("[data-sug-fold]", scope).forEach((det) => {
      det.ontoggle = () => {
        if (det.open) openSuggestPids.add(det.dataset.sugFold);
        else openSuggestPids.delete(det.dataset.sugFold);
      };
    });
    $$("[data-apply-handle]", scope).forEach((b) => {
      b.onclick = () => {
        const card = b.closest("[data-pid]");
        const inp = card?.querySelector('[data-mp="handle"]');
        if (inp && b.dataset.applyHandle) {
          inp.value = b.dataset.applyHandle;
          toast("Đã điền tên/handle gợi ý! Bấm 'Lưu cấu hình đa nền tảng' để giữ lại.", "ok", 2800);
        }
      };
    });
    $$("[data-copy-txt]", scope).forEach((b) => {
      b.onclick = async () => {
        try { await navigator.clipboard.writeText(b.dataset.copyTxt); toast("Đã copy Bio vào clipboard!", "ok", 2000); } catch {}
      };
    });
    $$("[data-sug-draw]", scope).forEach((b) => {
      b.onclick = () => {
        const plat = (channelById(ch.id)?.platforms || plats).find((x) => x.id === b.dataset.pid);
        if (plat) openPlatformArtModal(ch, plat, b.dataset.sugDraw, onReload, true);
      };
    });
    $$("[data-brand-suggest]", scope).forEach((b) => {
      b.onclick = async () => {
        const pid = b.dataset.brandSuggest;
        const card = pane.querySelector(`[data-pid="${pid}"]`);
        const curPlat = (channelById(ch.id)?.platforms || plats).find((x) => x.id === pid);
        if (curPlat?.suggest && !b.dataset.force && !openSuggestPids.has(pid)) {
          openSuggestPids.add(pid);
          const det = card?.querySelector("details.mp-suggest-box");
          if (det) det.open = true;
          return;
        }
        const origTxt = b.textContent;
        b.disabled = true;
        b.textContent = "⏳ AI đang phân tích…";
        const r = await runAction(() => api(`/api/studio/channels/${ch.id}/platforms/${pid}/suggest`, "POST"));
        b.disabled = false;
        b.textContent = origTxt;
        if (r?.suggest) {
          openSuggestPids.add(pid);
          await loadAll();
          const updatedPlat = (channelById(ch.id)?.platforms || []).find((x) => x.id === pid);
          const slot = card?.querySelector(".mp-sug-slot");
          if (slot && updatedPlat) {
            slot.innerHTML = renderSuggestBox(updatedPlat);
            bindSuggestEvents(slot);
          }
          toast(`✨ Đã tạo gợi ý AI cho ${curPlat?.name || pid}!`, "ok", 2800);
        }
      };
    });
  };
  bindSuggestEvents(pane);

  if ($("#mp-yt-connect", pane)) {
    $("#mp-yt-connect", pane).onclick = () => runAction(async () => {
      const r = await api(`/api/youtube/connect/${ch.id}`);
      window.open(r.url, "_blank");
      toast("Đã mở tab đăng nhập Google. Xong quay lại tải lại trang.", "info", 6000);
    });
  }
  if ($("#mp-fb-connect", pane)) {
    $("#mp-fb-connect", pane).onclick = () => runAction(async () => {
      const r = await api(`/api/facebook/connect/${ch.id}`);
      window.open(r.url, "_blank");
      toast("Đã mở cửa sổ đăng nhập Facebook.", "info", 6000);
    });
  }
  if ($("#mp-fb-token", pane)) {
    $("#mp-fb-token", pane).onclick = () => openFacebookTokenModal(ch, onReload);
  }
  $("#mp-save", pane).onclick = () => runAction(async () => {
    const payload = {};
    $$("[data-pid]", pane).forEach((card) => {
      const pid = card.dataset.pid;
      payload[pid] = {
        enabled: card.querySelector('[data-mp="enabled"]').checked,
        handle: card.querySelector('[data-mp="handle"]').value.trim(),
        mode: card.querySelector('[data-mp="mode"]').value,
        url: card.querySelector('[data-mp="url"]').value.trim(),
      };
    });
    await api(`/api/studio/channels/${ch.id}/platforms`, "POST", { platforms: payload });
    await loadAll();
    onReload();
  }, "Đã lưu cấu hình đa nền tảng!");

  $("#sch-save", pane).onclick = () => runAction(async () => {
    await api("/api/channels", "POST", {
      id: ch.id, name: ch.name,
      config: { ...cfg, publish_days: $("#sch-days", pane).value.trim(), publish_time: $("#sch-time", pane).value.trim(), keep_ready: Number($("#sch-keep", pane).value || 0) },
    });
    await loadAll();
  }, "Đã lưu lịch đăng.");

  // Refresh automatically if user applies an image from the bottom Peer Prompt Studio dock
  window.__onVfBrandUpdated = async (ev) => {
    if (ev?.detail?.cid === ch.id && document.body.contains(pane)) {
      await loadAll();
      onReload();
    }
  };
  window.removeEventListener("vf:brand-updated", window.__prevVfBrandUpdated);
  window.__prevVfBrandUpdated = window.__onVfBrandUpdated;
  window.addEventListener("vf:brand-updated", window.__onVfBrandUpdated);
}

function openQuickImagePreview(src, title) {
  $("#mp-img-lb")?.remove();
  const lb = document.createElement("div");
  lb.id = "mp-img-lb";
  lb.className = "cmd-backdrop";
  lb.style.paddingTop = "7vh";
  const cleanDl = src.includes("/api/channels/") ? `${src.split("?")[0]}?dl=1` : src;
  lb.innerHTML = `
    <div class="cmd-box" style="width:min(820px,92vw);padding:16px">
      <div class="between" style="margin-bottom:10px">
        <strong>${esc(title)}</strong>
        <div class="row" style="gap:6px">
          <a class="btn small primary" href="${esc(cleanDl)}" download target="_blank" rel="noopener">⬇️ Tải ảnh</a>
          <button type="button" class="btn small ghost" id="mplb-close">✕</button>
        </div>
      </div>
      <div style="background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:10px;display:grid;place-items:center">
        <img src="${esc(src)}" alt="" style="max-width:100%;max-height:68vh;object-fit:contain;border-radius:6px">
      </div>
    </div>
  `;
  document.body.appendChild(lb);
  lb.onclick = (e) => { if (e.target === lb) lb.remove(); };
  $("#mplb-close", lb).onclick = () => lb.remove();
}

async function openPlatformArtModal(ch, plat, kind, onReload) {
  $("#brand-art-modal")?.remove();
  const isCover = kind === "cover";
  const cfg = ch.config || {};
  const niche = cfg.niche || (cfg.topics || "").split("\n")[0] || "nội dung sáng tạo";
  const styleHint = cfg.style_prompt || "vivid cinematic lighting, studio quality, high contrast";
  const defaultPrompt = isCover
    ? (plat.suggest?.cover_prompt || `Wide panoramic channel cover banner for '${ch.name}' about ${niche}, ${styleHint}, main focal subject composed inside the central horizontal safe band, calm atmospheric outer edges`)
    : (plat.suggest?.avatar_prompt || `Iconic square channel avatar emblem for '${ch.name}' about ${niche}, ${styleHint}, one bold centered subject on contrasting background, readable at tiny avatar size`);

  const activeLeases = getActiveLeases();
  const apiImgProviders = Array.isArray(S.api_providers?.image) ? S.api_providers.image : [];

  const sourceOpts = [
    ...activeLeases.map((l) => [`peer:${l.url}`, `🟢 Máy đang mượn: ${l.name} (${l.gpu || "GPU"} · còn ${l.remaining_text})`]),
    ["local", "💻 ComfyUI (GPU máy này)"],
    ...apiImgProviders.map((p) => [`api:${p.id}`, `🌐 API: ${p.label}`]),
    ["rent", "☁️ GPU thuê (Vast.ai / RunPod)"],
  ];

  const backdrop = document.createElement("div");
  backdrop.id = "brand-art-modal";
  backdrop.className = "cmd-backdrop";
  backdrop.style.paddingTop = "6vh";
  backdrop.innerHTML = `
    <div class="cmd-box" style="width:min(680px,94vw);max-height:88vh;overflow-y:auto;padding:18px">
      <div class="between" style="margin-bottom:12px">
        <div class="row" style="gap:10px">
          ${platIcon(plat.id, 24)}
          <div>
            <h2 style="font-size:16px;margin:0">${isCover ? "🖼️ Tạo Ảnh bìa (Cover / Banner)" : "👤 Tạo Ảnh đại diện (Avatar)"} · ${esc(plat.name)}</h2>
            <div class="tiny">Kênh: <b>${esc(ch.name)}</b> · Kích thước chuẩn: <b>${esc(isCover ? plat.cover_hint : plat.avatar_hint)}</b></div>
          </div>
        </div>
        <button type="button" class="btn small ghost" id="bam-close">✕</button>
      </div>

      <div class="grid-2" style="gap:10px;margin-bottom:10px">
        <div>
          <label class="lbl">Nguồn GPU / AI vẽ ảnh</label>
          <select id="bam-source">
            ${sourceOpts.map(([v, lbl]) => `<option value="${esc(v)}">${esc(lbl)}</option>`).join("")}
          </select>
        </div>
        <div id="bam-wf-wrap">
          <label class="lbl">Model ComfyUI</label>
          <select id="bam-wf"><option value="">Đang kiểm tra model…</option></select>
        </div>
      </div>

      <div style="margin-bottom:10px">
        <div class="between" style="margin-bottom:4px">
          <label class="lbl" style="margin:0">Prompt mô tả ${isCover ? "Ảnh bìa" : "Avatar"}</label>
          <button type="button" class="btn small" id="bam-ai-prompt">✨ AI Gợi ý Prompt mới</button>
        </div>
        <textarea id="bam-prompt" rows="3">${esc(defaultPrompt)}</textarea>
      </div>

      ${isCover ? `
        <div class="card" style="background:var(--surface-2);padding:10px 12px;margin-bottom:10px">
          <label class="row" style="gap:8px;cursor:pointer">
            <input type="checkbox" id="bam-overlay" style="width:16px;height:16px">
            <span style="font-size:13px;font-weight:600">Chèn tên kênh & Tagline sắc nét vào vùng an toàn giữa ảnh bìa</span>
          </label>
          <div class="grid-2" id="bam-overlay-fields" style="gap:8px;margin-top:8px" hidden>
            <div><label class="lbl">Tên hiển thị trên bìa</label><input id="bam-ov-title" value="${esc(plat.handle || ch.name)}"></div>
            <div><label class="lbl">Tagline phụ bên dưới</label><input id="bam-ov-tag" value="${esc(plat.suggest?.tagline || cfg.niche || "")}" placeholder="Vd: Khám phá bản đồ & kinh tế thế giới"></div>
          </div>
        </div>
      ` : ""}

      <div class="stack" style="gap:6px;margin-bottom:12px">
        <label class="row tiny" style="gap:8px;cursor:pointer;color:var(--text)">
          <input type="checkbox" id="bam-all" style="width:15px;height:15px">
          Áp dụng đồng bộ ${isCover ? "Ảnh bìa" : "Avatar"} này cho tất cả 7 nền tảng của kênh (tự căn chuẩn kích thước từng nền tảng)
        </label>
        ${isCover && plat.id === "youtube" && plat.connected ? `
          <label class="row tiny" style="gap:8px;cursor:pointer;color:var(--ok)">
            <input type="checkbox" id="bam-yt-push" style="width:15px;height:15px" checked>
            📺 Cập nhật trực tiếp ảnh bìa này lên kênh YouTube đã kết nối OAuth
          </label>
        ` : ""}
      </div>

      <div id="bam-preview-box" style="margin-bottom:12px" hidden></div>

      <div class="between" style="gap:8px;flex-wrap:wrap">
        <label class="btn small" style="cursor:pointer">
          📤 Hoặc chọn ảnh có sẵn từ máy…
          <input type="file" id="bam-upload" accept="image/*" hidden>
        </label>
        <div class="row" style="gap:8px">
          <button type="button" class="btn" id="bam-cancel">Đóng</button>
          <button type="button" class="btn primary" id="bam-go">🎨 Bắt đầu vẽ ${isCover ? "Ảnh bìa" : "Avatar"}</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const close = () => backdrop.remove();
  backdrop.onclick = (e) => { if (e.target === backdrop) close(); };
  $("#bam-close", backdrop).onclick = close;
  $("#bam-cancel", backdrop).onclick = close;

  if ($("#bam-overlay", backdrop)) {
    $("#bam-overlay", backdrop).onchange = (e) => {
      $("#bam-overlay-fields", backdrop).hidden = !e.target.checked;
    };
  }

  const refreshModelsForSource = async () => {
    const src = $("#bam-source", backdrop).value;
    const wfWrap = $("#bam-wf-wrap", backdrop);
    const wfSel = $("#bam-wf", backdrop);
    if (src.startsWith("api:")) {
      wfWrap.style.opacity = "0.45";
      wfSel.disabled = true;
      wfSel.innerHTML = "<option>Theo API đã chọn</option>";
      return;
    }
    wfWrap.style.opacity = "1";
    wfSel.disabled = false;
    const peerUrl = src.startsWith("peer:") ? src.slice(5) : "";
    try {
      const m = await api(`/api/studio/peers/models${peerUrl ? `?url=${encodeURIComponent(peerUrl)}` : ""}`);
      const list = m.models || [];
      wfSel.innerHTML = list.map((x) => `<option value="${esc(x.id)}" ${x.id === m.recommended ? "selected" : ""}>${x.ready ? "✓ " : ""}${esc(x.label)}</option>`).join("")
        || '<option value="z_image_turbo_fp8.json">Z-Image Turbo FP8</option>';
    } catch {
      wfSel.innerHTML = '<option value="z_image_turbo_fp8.json">Z-Image Turbo FP8</option>';
    }
  };
  $("#bam-source", backdrop).onchange = refreshModelsForSource;
  refreshModelsForSource();

  $("#bam-ai-prompt", backdrop).onclick = async () => {
    const btn = $("#bam-ai-prompt", backdrop);
    btn.disabled = true;
    btn.textContent = "⏳ AI đang gợi ý…";
    const r = await runAction(() => api(`/api/studio/channels/${ch.id}/platforms/${plat.id}/suggest`, "POST"));
    btn.disabled = false;
    btn.textContent = "✨ AI Gợi ý Prompt mới";
    if (r?.suggest) {
      $("#bam-prompt", backdrop).value = isCover ? r.suggest.cover_prompt : r.suggest.avatar_prompt;
      if ($("#bam-ov-tag", backdrop) && r.suggest.tagline) {
        $("#bam-ov-tag", backdrop).value = r.suggest.tagline;
      }
      toast("Đã nạp Prompt thương hiệu mới từ AI Suggest!", "ok", 2300);
    }
  };

  $("#bam-upload", backdrop).onchange = () => {
    const f = $("#bam-upload", backdrop).files?.[0];
    if (!f) return;
    runAction(async () => {
      const fd = new FormData();
      fd.append("kind", kind);
      fd.append("file", f);
      fd.append("apply_all", $("#bam-all", backdrop).checked ? "1" : "0");
      fd.append("push_youtube", $("#bam-yt-push", backdrop)?.checked ? "1" : "0");
      await api(`/api/studio/channels/${ch.id}/platforms/${plat.id}/art/upload`, "POST", fd);
      await loadAll();
      close();
      onReload();
    }, `Đã tải lên ${isCover ? "Ảnh bìa" : "Avatar"} thành công!`);
  };

  $("#bam-go", backdrop).onclick = async () => {
    const btn = $("#bam-go", backdrop);
    // a rented GPU is paid by the hour from the moment it starts: said before it is rented for one picture
    if ($("#bam-source", backdrop).value === "rent" &&
        !window.confirm("Vẽ bằng GPU thuê sẽ THUÊ một máy GPU (tính tiền theo giờ từ lúc máy chạy) chỉ để vẽ ảnh này. Tiếp tục?")) {
      return;
    }
    const pbox = $("#bam-preview-box", backdrop);
    btn.disabled = true;
    btn.textContent = "⏳ Đang gửi lệnh vẽ…";
    pbox.hidden = false;
    pbox.innerHTML = `<div class="card" style="background:var(--surface-2);text-align:center;padding:16px">⏳ Đang vẽ ${isCover ? "Ảnh bìa" : "Avatar"} cho <b>${esc(plat.name)}</b>…</div>`;

    const started = await runAction(() => api(`/api/studio/channels/${ch.id}/platforms/${plat.id}/art/generate`, "POST", {
      kind,
      source: $("#bam-source", backdrop).value,
      workflow: $("#bam-wf", backdrop).value,
      prompt: $("#bam-prompt", backdrop).value.trim(),
      overlay_text: Boolean($("#bam-overlay", backdrop)?.checked),
      overlay_title: $("#bam-ov-title", backdrop)?.value?.trim() || "",
      overlay_tagline: $("#bam-ov-tag", backdrop)?.value?.trim() || "",
      apply_all: $("#bam-all", backdrop).checked,
      push_youtube: Boolean($("#bam-yt-push", backdrop)?.checked),
    }));

    if (!started?.task_id) {
      btn.disabled = false;
      btn.textContent = `🎨 Bắt đầu vẽ ${isCover ? "Ảnh bìa" : "Avatar"}`;
      pbox.hidden = true;
      return;
    }

    const tid = started.task_id;
    while (document.body.contains(backdrop)) {
      await new Promise((res) => setTimeout(res, 1800));
      let st;
      try {
        st = await api(`/api/studio/platforms/art/tasks/${tid}`);
      } catch {
        continue;
      }
      if (st.status === "running") {
        pbox.innerHTML = `<div class="card" style="background:var(--surface-2);text-align:center;padding:16px">⏳ Đang vẽ ${isCover ? "Ảnh bìa" : "Avatar"}… <b>${Math.round(st.elapsed || 0)}s</b></div>`;
        continue;
      }
      if (st.status === "error") {
        pbox.innerHTML = `<div class="card" style="background:var(--danger-soft);border-color:var(--danger);padding:12px;color:var(--text)">⚠️ ${esc(st.error || "Lỗi khi vẽ ảnh")}</div>`;
        btn.disabled = false;
        btn.textContent = "🎨 Thử vẽ lại";
        return;
      }
      if (st.status === "done") {
        await loadAll();
        onReload();
        pbox.innerHTML = `
          <div class="card" style="background:var(--surface-2);padding:12px;text-align:center">
            <div class="tiny" style="color:var(--ok);margin-bottom:8px;font-weight:650">✓ Đã vẽ & áp dụng ${isCover ? "Ảnh bìa" : "Avatar"} mới (${Math.round(st.elapsed || 0)}s)!${st.youtube_note ? ` · ${esc(st.youtube_note)}` : ""}</div>
            <img src="${esc(st.url)}" alt="" style="${isCover ? "width:100%;max-height:190px;object-fit:cover;border-radius:8px" : "width:128px;height:128px;object-fit:cover;border-radius:50%"};border:2px solid var(--ok)">
          </div>
        `;
        btn.disabled = false;
        btn.textContent = "🎨 Vẽ mẫu khác";
        toast(`Đã tạo xong ${isCover ? "Ảnh bìa" : "Avatar"} cho ${plat.name}!`, "ok");
        return;
      }
    }
  };
}

export function renderNewChannel(root, nav) {
  const langs = Object.entries(S.languages || {});
  root.innerHTML = `
    <div class="between" style="margin-bottom:14px">
      <div><h1>Tạo kênh mới</h1><div class="muted">Chỉ cần điền 4 mục chính — các thông số khác tự tối ưu theo ngôn ngữ & loại kênh.</div></div>
      <button class="btn" id="nc-back">← Quay lại</button>
    </div>
    <section class="card" style="max-width:760px">
      <div class="grid-2">
        <div class="wide"><label class="lbl">Tên kênh</label><input id="nc-name" placeholder="Vd: Weltwirtschaft Karte / Làng Rơm TV"></div>
        <div><label class="lbl">Ngôn ngữ / Thị trường</label><select id="nc-lang">${langs.map(([k, l]) => `<option value="${esc(k)}">${esc(l.label || k)} (${esc(k)})</option>`).join("")}</select></div>
        <div><label class="lbl">Loại kênh</label><select id="nc-type">
          <option value="facts">Kiến thức / Bản đồ & Dữ liệu Explainer</option>
          <option value="story">Phim truyện AI nhiều tập</option>
          <option value="vietsub">Vietsub / Douyin</option>
          <option value="audiostory">Truyện Audio</option>
          <option value="news">Tin tức</option>
        </select></div>
        <div><label class="lbl">Khung hình</label><select id="nc-fmt"><option value="long">Video dài 16:9</option><option value="short">Short dọc 9:16</option></select></div>
        <div><label class="lbl">Thời lượng mục tiêu (phút)</label><input id="nc-min" type="number" min="1" max="60" value="12"></div>
        <div class="wide"><label class="lbl">Chủ đề chính / Ngách</label><input id="nc-niche" placeholder="Vd: Giải thích kinh tế, bản đồ chuỗi cung ứng & hạ tầng toàn cầu"></div>
        <div class="wide"><label class="toggle"><input type="checkbox" id="nc-exp" checked><div><b>Bật Đồ hoạ Bản đồ & Dữ liệu toàn màn hình (Explainer)</b><div class="tiny">Tự dựng cảnh bản đồ tuyến đường, biểu đồ cột, chuỗi cung ứng 0 credit Flow.</div></div></label></div>
      </div>
      <div class="row" style="margin-top:16px">
        <button class="btn primary" id="nc-go">Tạo kênh & Mở không gian kênh</button>
      </div>
    </section>
  `;
  $("#nc-back", root).onclick = () => nav("#/");
  $("#nc-go", root).onclick = () => runAction(async () => {
    const name = $("#nc-name", root).value.trim();
    if (!name) throw new Error("Hãy nhập tên kênh.");
    const ctype = $("#nc-type", root).value;
    const exp = $("#nc-exp", root).checked && ctype === "facts";
    const cfg = {
      ...(S.channel_defaults || {}),
      language: $("#nc-lang", root).value,
      content_type: ctype,
      format: $("#nc-fmt", root).value,
      duration_min: Number($("#nc-min", root).value || 12),
      niche: $("#nc-niche", root).value.trim(),
      research: ctype !== "story",
      motion_graphics: exp,
      explainer_graphics: exp,
    };
    const r = await api("/api/channels", "POST", { id: null, name, config: cfg });
    await loadAll();
    nav(`#/c/${r.id}/overview`);
  }, "Đã tạo kênh mới!");
}
