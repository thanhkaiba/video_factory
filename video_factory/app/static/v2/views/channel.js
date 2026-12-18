/* Unified 5-Zone Channel Workspace: Overview & Opportunity | Production & Smart Create | Cast & Flow | Multi-Platform | Searchable Settings */
import { $, $$, S, STATUS_META, api, runAction, loadAll, refreshLive, esc, fmtNum, ago, langName, myChannels, channelById, videosOf, toast, pushToFlowExtension } from "../api.js";
import { renderChannelSettings } from "./settings.js";

const CH_TABS = [
  ["overview", "Tổng quan & Cơ hội"],
  ["videos", "Sản xuất & Video"],
  ["cast", "Nhân vật & Flow"],
  ["platforms", "Đa nền tảng & Lịch"],
  ["settings", "Thông số kênh"],
];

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

  root.innerHTML = `
    <div class="between" style="margin-bottom:12px">
      <div class="row" style="gap:12px">
        ${opp ? `<span class="tier tier-${opp.tier}" style="width:40px;height:40px;font-size:17px">${opp.tier}</span>` : ""}
        <div>
          <div class="row" style="gap:8px">
            <h1>${esc(ch.name)}</h1>
            <span class="badge">${esc(langName(ch.config?.language))}</span>
            ${ch.config?.explainer_graphics ? '<span class="badge primary">Bản đồ & Dữ liệu</span>' : ""}
            ${opp ? `<span class="badge ok">Cơ hội ${opp.score}/100</span>` : ""}
          </div>
          <div class="row" style="margin-top:5px;gap:6px">
            ${plats.length ? plats.map((p) => `<span class="plat-dot ${p.connected ? "on" : ""}"><i style="background:${p.color}"></i>${esc(p.name)}</span>`).join("") : '<span class="tiny">Chưa liên kết nền tảng phát hành</span>'}
          </div>
        </div>
      </div>
      <div class="row">
        ${ch.config?.flow_url ? `<a class="btn small" href="${esc(ch.config.flow_url)}" target="_blank" rel="noopener">Mở Google Flow ↗</a>` : ""}
        <button class="btn primary" id="ch-quick-new">+ Tạo video mới</button>
      </div>
    </div>

    <nav class="tabs" role="tablist">
      ${CH_TABS.map(([k, lbl]) => `<button class="tab-btn ${k === activeTab ? "active" : ""}" data-tab="${k}">${esc(lbl)}</button>`).join("")}
    </nav>

    <div id="ch-pane"></div>
  `;

  $$("[data-tab]", root).forEach((b) => { b.onclick = () => nav(`#/c/${ch.id}/${b.dataset.tab}`); });
  $("#ch-quick-new", root).onclick = () => nav(`#/c/${ch.id}/videos`);

  const pane = $("#ch-pane", root);
  if (activeTab === "overview") renderOverview(pane, ch, opp, nav);
  else if (activeTab === "videos") renderProduction(pane, ch, nav);
  else if (activeTab === "cast") renderCastFlow(pane, ch);
  else if (activeTab === "platforms") renderMultiPlatform(pane, ch, () => renderChannelView(root, cid, "platforms", nav));
  else if (activeTab === "settings") renderChannelSettings(pane, ch, () => renderChannelView(root, cid, "settings", nav));
}

function renderOverview(pane, ch, opp, nav) {
  const vids = videosOf(ch.id);
  const parts = opp?.parts || { rpm: 0, momentum: 0, strategy: 0, health: 0 };
  pane.innerHTML = `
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
        <div class="row" style="gap:6px">${(opp?.reasons || []).map((r) => `<span class="badge info">${esc(r)}</span>`).join("")}</div>
        <div class="muted" style="margin-top:10px">Gợi ý bước tiếp theo: <b style="color:var(--text)">${esc(opp?.next_action || "Tạo video mới")}</b></div>
      </section>

      <section class="card">
        <div class="card-head"><h2>Tóm tắt Kênh</h2><button class="btn small" id="ov-go-set">Sửa thông số</button></div>
        <div class="kpis" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">
          <div class="kpi"><div class="kpi-val">${fmtNum(opp?.views || 0)}</div><div class="kpi-lbl">Tổng view</div></div>
          <div class="kpi"><div class="kpi-val">${vids.length}</div><div class="kpi-lbl">Video đã tạo</div></div>
          <div class="kpi"><div class="kpi-val" style="color:${opp?.waiting ? "var(--warn)" : "inherit"}">${opp?.waiting || 0}</div><div class="kpi-lbl">Chờ duyệt</div></div>
        </div>
        <div class="stack" style="gap:6px">
          <div class="tiny">Ngách: <span style="color:var(--text)">${esc(ch.config?.niche || "Chưa đặt")}</span></div>
          <div class="tiny">Giọng đọc: <span style="color:var(--text)">${esc(ch.config?.tts_engine || "Mặc định")}</span> · Thời lượng: <span style="color:var(--text)">${ch.config?.format === "short" ? (ch.config?.duration_sec || 50) + "s" : (ch.config?.duration_min || 8) + " phút"}</span></div>
        </div>
        <div class="row" style="margin-top:14px">
          <button class="btn primary small" id="ov-go-vid">Vào sản xuất video</button>
          <button class="btn small" id="ov-go-plat">Cấu hình đa nền tảng</button>
        </div>
      </section>
    </div>
  `;
  $("#ov-go-set", pane).onclick = () => nav(`#/c/${ch.id}/settings`);
  $("#ov-go-vid", pane).onclick = () => nav(`#/c/${ch.id}/videos`);
  $("#ov-go-plat", pane).onclick = () => nav(`#/c/${ch.id}/platforms`);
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
      return `<div class="between" style="padding:11px 12px;border-radius:8px;background:var(--surface-2);border:1px solid var(--border)">
        <div style="min-width:0;flex:1">
          <div class="row" style="gap:8px">
            <a href="#/v/${v.id}" style="font-weight:650;color:var(--text)">#${v.id} · ${esc(v.title || v.topic || "Chưa đặt tiêu đề")}</a>
            <span class="badge ${stCls}">${esc(stLbl)}</span>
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

/* Fix #2: Multi-platform Destination Manager (YouTube, Facebook, TikTok, Spotify, Apple Music/Podcasts, Instagram, X) */
function renderMultiPlatform(pane, ch, onReload) {
  const plats = ch.platforms || [];
  const cfg = ch.config || {};
  pane.innerHTML = `
    <section class="card" style="margin-bottom:14px">
      <div class="card-head">
        <div>
          <h2>Liên kết Đa Nền Tảng cho kênh</h2>
          <div class="muted">Mỗi kênh có thể phát hành song song lên YouTube, Facebook, TikTok, Spotify, Apple Podcasts/Music, Instagram Reels & X.</div>
        </div>
        <button class="btn primary" id="mp-save">Lưu cấu hình đa nền tảng</button>
      </div>
      <div class="grid-2" id="mp-grid">
        ${plats.map((p) => `
          <div class="card" style="background:var(--surface-2);margin:0" data-pid="${p.id}">
            <div class="between" style="margin-bottom:8px">
              <div class="row" style="gap:8px">
                <span style="width:10px;height:10px;border-radius:50%;background:${p.color};display:inline-block"></span>
                <strong>${esc(p.name)}</strong>
                <span class="badge ${p.connected ? "ok" : p.enabled ? "info" : ""}">${p.connected ? "Đã kết nối" : p.enabled ? "Đã bật" : "Chưa bật"}</span>
              </div>
              <label class="row tiny" style="gap:5px;cursor:pointer">
                <input type="checkbox" style="width:16px;height:16px" data-mp="enabled" ${p.enabled ? "checked" : ""}> Bật
              </label>
            </div>
            <div class="tiny" style="margin-bottom:10px">${esc(p.desc)}</div>
            <div class="grid-2" style="gap:8px">
              <div><label class="lbl">Tên kênh / Handle</label><input data-mp="handle" value="${esc(p.handle)}" placeholder="@handle hoặc tên trang"></div>
              <div><label class="lbl">Định dạng xuất</label><select data-mp="mode">${(p.modes || []).map((m) => `<option value="${esc(m)}" ${p.mode === m ? "selected" : ""}>${esc(m)}</option>`).join("")}</select></div>
              <div style="grid-column:1/-1"><label class="lbl">Link kênh / RSS Feed</label><input data-mp="url" value="${esc(p.url)}" placeholder="https://..."></div>
            </div>
            ${p.id === "youtube" ? `<div class="row" style="margin-top:10px"><button class="btn small ${p.connected ? "" : "primary"}" id="mp-yt-connect">${p.connected ? "Kết nối lại YouTube OAuth" : "Đăng nhập YouTube OAuth"}</button></div>` : ""}
          </div>`).join("")}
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

  if ($("#mp-yt-connect", pane)) {
    $("#mp-yt-connect", pane).onclick = () => runAction(async () => {
      const r = await api(`/api/youtube/connect/${ch.id}`);
      window.open(r.url, "_blank");
      toast("Đã mở tab đăng nhập Google. Xong quay lại tải lại trang.", "info", 6000);
    });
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
