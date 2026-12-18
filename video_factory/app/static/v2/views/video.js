/* Video Detail Workspace: Review & Publish | Script | Scenes & Google Flow | Logs */
import { $, $$, S, STATUS_META, STAGE_LABELS, ACTIVE_STATUSES, api, runAction, loadAll, refreshLive, esc, ago, channelById, myChannels, langName, toast, pushToFlowExtension } from "../api.js";

const V_TABS = [
  ["review", "Duyệt & Đăng"],
  ["script", "Kịch bản"],
  ["scenes", "Cảnh & Flow Prompts"],
  ["logs", "Nhật ký"],
];

export async function renderVideoView(root, vid, tab, nav) {
  root.innerHTML = '<div class="empty card">Đang tải thông tin video…</div>';
  let v;
  try {
    v = await api(`/api/videos/${vid}`);
  } catch (e) {
    root.innerHTML = `<div class="empty card">Không tải được video #${vid}: ${esc(e.message)} <div style="margin-top:10px"><button class="btn primary" id="v-back">Về trang chủ</button></div></div>`;
    $("#v-back", root).onclick = () => nav("#/");
    return;
  }

  const ch = channelById(v.channel_id);
  const [stLbl, stCls] = STATUS_META[v.status] || [v.status, ""];
  const isRun = ACTIVE_STATUSES.has(v.status);
  const pct = Math.max(0, Math.min(100, Math.round((v.progress || 0) * 100)));
  const flowWait = v.meta?.flow_wait || null;
  const defaultTab = v.status === "script_review" ? "script" : flowWait ? "scenes" : "review";
  const activeTab = V_TABS.some(([k]) => k === tab) ? tab : defaultTab;
  const flowUrl = ch?.config?.flow_url || "https://labs.google/fx/tools/flow";

  const quickBtn = (() => {
    if (flowWait) return '<button class="btn primary" id="v-open-flow-ext">⚡ Vẽ trên Flow (Extension)</button>';
    if (v.status === "script_review") return '<button class="btn primary" data-act="approve_script">✓ Duyệt kịch bản & Chạy tiếp</button>';
    if (v.status === "refs") return '<button class="btn primary" data-act="refs_done">✓ Xác nhận ảnh mẫu</button>';
    if (v.status === "music") return '<button class="btn primary" data-act="music_ok">✓ Duyệt nhạc & Dựng tiếp</button>';
    if (v.status === "error" || v.status === "cancelled") return '<button class="btn warn" data-act="retry">↻ Chạy lại từ bước lỗi</button>';
    if (isRun || v.status === "queued") return '<button class="btn danger" data-act="cancel">⏹ Huỷ tác vụ</button>';
    return "";
  })();

  root.innerHTML = `
    <div class="between" style="margin-bottom:12px">
      <div style="min-width:0">
        <div class="row" style="gap:8px;margin-bottom:4px">
          <button class="btn small ghost" id="v-ch-back">← ${esc(ch?.name || "Kênh #" + v.channel_id)}</button>
          <span class="mono tiny">#${v.id}</span>
          <span class="badge ${stCls}">${esc(stLbl)}</span>
          ${v.youtube_id ? `<a class="badge ok" href="https://youtu.be/${esc(v.youtube_id)}" target="_blank" rel="noopener">YouTube ↗</a>` : ""}
        </div>
        <h1 style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:760px">${esc(v.title || v.topic || "Chưa đặt tiêu đề")}</h1>
      </div>
      <div class="row" style="gap:6px">
        ${quickBtn}
        ${!flowWait ? `<button class="btn small" id="v-open-flow-ext" title="Đẩy video này sang Google Flow + Chrome Extension">⚡ Đẩy sang Flow ↗</button>` : ""}
        <a class="btn small" href="/timeline/${v.id}" target="_blank" rel="noopener">🎞 Timeline ↗</a>
        <button class="btn small" id="v-clone-open">🌐 Nhân bản</button>
        ${!isRun ? '<button class="btn small danger" id="v-del" title="Xoá video">Xoá</button>' : ""}
      </div>
    </div>

    ${flowWait ? `<div class="card" style="margin-bottom:14px;border-color:rgba(99,102,241,.55);background:linear-gradient(90deg,rgba(99,102,241,.14),rgba(56,189,248,.06))">
      <div class="between">
        <div>
          <div style="font-weight:700;margin-bottom:4px">🎨 Đang chờ bạn vẽ thủ công trên Google Flow qua Chrome Extension</div>
          <div class="muted">Bước <b>${flowWait.stage === "clips" ? "Clip Video" : "Ảnh cảnh"}</b> · Đã xong <b>${flowWait.done ?? 0}/${flowWait.total ?? 0}</b> · Còn thiếu <b>${(flowWait.missing || []).length}</b> mục. Extension sẽ tự nạp prompt + ảnh mẫu vào Flow và lấy kết quả bạn duyệt đẩy ngược về đây.</div>
        </div>
        <div class="row" style="gap:8px">
          <button class="btn primary" id="v-flow-push-next">⚡ Mở Flow & Nạp mục tiếp theo</button>
          <button class="btn ok" id="v-flow-continue">✓ Đủ ${flowWait.stage === "clips" ? "clip" : "ảnh"} — Dựng tiếp</button>
        </div>
      </div>
    </div>` : ""}

    ${isRun ? `<div class="card" style="margin-bottom:14px;padding:12px 16px">
      <div class="between" style="margin-bottom:6px">
        <span style="font-size:13px;font-weight:600">${esc(v.step || STAGE_LABELS[v.stage] || "Đang xử lý…")}</span>
        <span class="mono tiny">${pct}%</span>
      </div>
      <div class="prog"><i style="width:${pct}%"></i></div>
    </div>` : ""}

    ${v.status === "error" && v.error ? `<div class="card" style="margin-bottom:14px;border-color:rgba(244,63,94,.45);background:rgba(244,63,94,.06)">
      <div style="font-weight:600;color:var(--danger);margin-bottom:4px">Lỗi gần nhất</div>
      <div class="mono tiny" style="white-space:pre-wrap;color:var(--text)">${esc(v.error)}</div>
    </div>` : ""}

    <div class="tabs" id="v-tabs">
      ${V_TABS.map(([k, l]) => `<button class="tab-btn ${k === activeTab ? "active" : ""}" data-tab="${k}">${esc(l)}</button>`).join("")}
    </div>
    <div id="v-body"></div>
  `;

  $("#v-ch-back", root).onclick = () => nav(`#/c/${v.channel_id}/videos`);
  const openFlowExt = () => pushToFlowExtension({
    cid: v.channel_id,
    vid: v.id,
    tab: flowWait?.stage === "clips" ? "clips" : "scenes",
    scene_index: Array.isArray(flowWait?.missing) && flowWait.missing.length ? flowWait.missing[0] : 0,
    auto_inject: true,
    flowUrl,
  });
  $("#v-open-flow-ext", root)?.addEventListener("click", openFlowExt);
  $("#v-flow-push-next", root)?.addEventListener("click", openFlowExt);
  $("#v-flow-continue", root)?.addEventListener("click", async () => {
    const stage = flowWait?.stage || "images";
    const left = (flowWait?.missing || []).length;
    let force = false;
    if (left > 0) {
      if (!confirm(`Vẫn còn ${left} mục chưa có file từ Flow. Bạn có chắc muốn bỏ qua các mục thiếu để dựng tiếp luôn không?`)) return;
      force = true;
    }
    const r = await runAction(() => api(`/api/ext/videos/${v.id}/continue`, "POST", { stage, force }), "Đã cho Xưởng dựng tiếp video!");
    if (r) { await refreshLive(); renderVideoView(root, v.id, "review", nav); }
  });
  $$("#v-tabs .tab-btn", root).forEach((b) => {
    b.onclick = () => nav(`#/v/${v.id}/${b.dataset.tab}`);
  });
  $$("[data-act]", root).forEach((b) => {
    b.onclick = async () => {
      const act = b.dataset.act;
      const r = await runAction(() => api(`/api/videos/${v.id}/${act}`, "POST", {}), "Đã cập nhật trạng thái video");
      if (r) { await refreshLive(); renderVideoView(root, v.id, activeTab, nav); }
    };
  });
  const delBtn = $("#v-del", root);
  if (delBtn) {
    delBtn.onclick = async () => {
      if (!confirm(`Xoá vĩnh viễn video #${v.id} (${v.title || v.topic})?`)) return;
      const r = await runAction(() => api(`/api/videos/${v.id}`, "DELETE"), "Đã xoá video");
      if (r) { await refreshLive(); nav(`#/c/${v.channel_id}/videos`); }
    };
  }
  $("#v-clone-open", root).onclick = () => showCloneModal(v, nav);

  const body = $("#v-body", root);
  if (activeTab === "review") renderReviewTab(body, v, ch, nav, () => renderVideoView(root, v.id, "review", nav));
  else if (activeTab === "script") renderScriptTab(body, v, () => renderVideoView(root, v.id, "script", nav));
  else if (activeTab === "scenes") renderScenesTab(body, v, ch, flowUrl);
  else if (activeTab === "logs") renderLogsTab(body, v, () => renderVideoView(root, v.id, "logs", nav));
}

function renderReviewTab(host, v, ch, nav, reload) {
  const stamp = v.stamp || Date.now();
  const meta = v.meta || {};
  const tags = Array.isArray(meta.tags) ? meta.tags.join(", ") : "";
  const ytOn = !!ch?.yt_connected;
  const fbOn = !!ch?.fb?.connected;
  const extraPlats = (ch?.platforms || []).filter((p) => !["youtube", "facebook"].includes(p.id) && (p.connected || p.enabled));
  const shorts = v.short_files || [];

  host.innerHTML = `
    <div class="grid-2" style="align-items:start">
      <div class="stack">
        <div class="card">
          <div class="between" style="margin-bottom:10px">
            <h3>Bản dựng cuối</h3>
            ${v.has_video ? `<a class="btn small" href="/files/${v.id}/final.mp4" download>⬇ Tải MP4</a>` : '<span class="badge">Chưa dựng xong</span>'}
          </div>
          ${v.has_video
            ? `<video controls preload="metadata" style="width:100%;border-radius:10px;background:#000;max-height:420px" src="/files/${v.id}/final.mp4?t=${stamp}"></video>`
            : `<div class="empty" style="padding:48px 16px">Chưa có file <code class="mono">final.mp4</code>. Video đang ở bước <b>${esc(v.step || v.status)}</b>.</div>`}
          ${shorts.length ? `<div class="row" style="margin-top:10px;gap:6px">
            <span class="tiny">Shorts cắt sẵn:</span>
            ${shorts.map((f) => `<a class="btn small" href="/files/${v.id}/${esc(f)}" download>⬇ ${esc(f)}</a>`).join("")}
          </div>` : ""}
        </div>

        <div class="card">
          <div class="between" style="margin-bottom:10px">
            <h3>Thumbnail</h3>
            <div class="row" style="gap:6px">
              <label class="btn small" style="cursor:pointer">⬆ Thay ảnh<input type="file" id="rv-thumb-file" accept="image/*" hidden></label>
              <button class="btn small" id="rv-thumb-redo">✨ Vẽ lại Thumbnail</button>
            </div>
          </div>
          ${v.has_thumb
            ? `<img src="/files/${v.id}/thumbnail.jpg?t=${stamp}" style="width:100%;border-radius:10px;border:1px solid var(--border);display:block">`
            : '<div class="empty" style="padding:28px">Chưa có thumbnail.</div>'}
        </div>

        <details class="card">
          <summary style="cursor:pointer;font-size:13px;font-weight:600;color:var(--muted)">⚙️ Thao tác dựng lại nâng cao (Giữ kịch bản / Đọc lại giọng / Trộn nhạc)</summary>
          <div class="row" style="margin-top:12px;gap:8px">
            <button class="btn small" data-adv="remix">Trộn lại nhạc & phụ đề</button>
            <button class="btn small" data-adv="revoice">Đọc lại giọng đọc</button>
            <button class="btn small" data-adv="redraw">Vẽ lại ảnh & clip</button>
            <button class="btn small" data-adv="rebuild">Dựng lại toàn bộ hình</button>
            <button class="btn small danger" data-adv="rewrite">Viết lại từ đầu</button>
          </div>
        </details>
      </div>

      <div class="stack">
        <div class="card">
          <div class="between" style="margin-bottom:10px">
            <h3>Tiêu đề, Mô tả & Lịch đăng</h3>
            <button class="btn small primary" id="rv-save-meta">Lưu thông tin</button>
          </div>
          <div class="stack" style="gap:10px">
            <div><label class="lbl">Tiêu đề video</label><input id="rv-title" value="${esc(v.title || v.topic || "")}"></div>
            <div><label class="lbl">Mô tả</label><textarea id="rv-desc" rows="5">${esc(meta.description || "")}</textarea></div>
            <div><label class="lbl">Thẻ (tags, cách nhau dấu phẩy)</label><input id="rv-tags" value="${esc(tags)}"></div>
            <div class="grid-2">
              <div><label class="lbl">Hẹn giờ đăng (tuỳ chọn)</label><input id="rv-at" type="datetime-local" value="${esc((v.publish_at || "").slice(0, 16))}"></div>
              <div style="display:flex;align-items:flex-end">
                <label class="toggle" style="width:100%"><input type="checkbox" id="rv-now" ${meta.publish_now ? "checked" : ""}><span>Công khai ngay khi tải lên</span></label>
              </div>
            </div>
          </div>
        </div>

        <div class="card" style="border-color:rgba(99,102,241,.4)">
          <h3 style="margin-bottom:10px">Đăng tải đa nền tảng</h3>
          <div class="stack" style="gap:8px;margin-bottom:12px">
            <label class="toggle"><input type="checkbox" id="pub-yt" ${ytOn ? "checked" : "disabled"}><span>YouTube ${ytOn ? '<span class="badge ok">Đã kết nối</span>' : '<span class="badge">Chưa kết nối</span>'}</span></label>
            <label class="toggle"><input type="checkbox" id="pub-fb" ${fbOn ? "checked" : "disabled"}><span>Facebook Page ${fbOn ? '<span class="badge ok">Đã kết nối</span>' : '<span class="badge">Chưa kết nối</span>'}</span></label>
            ${extraPlats.length ? `<div class="row" style="gap:6px;margin-top:2px">
              <span class="tiny">Nền tảng mở rộng đã bật:</span>
              ${extraPlats.map((p) => `<span class="plat-dot on"><i style="background:${p.color}"></i>${esc(p.name)}</span>`).join("")}
            </div>` : ""}
          </div>
          <div class="row" style="gap:8px">
            <select id="pub-privacy" style="width:auto;min-width:170px">
              <option value="">Theo mặc định kênh</option>
              <option value="public" ${meta.privacy === "public" ? "selected" : ""}>Công khai (Public)</option>
              <option value="unlisted" ${meta.privacy === "unlisted" ? "selected" : ""}>Không công khai (Unlisted)</option>
              <option value="private" ${meta.privacy === "private" ? "selected" : ""}>Riêng tư (Private)</option>
            </select>
            ${v.status === "review" && v.has_video
              ? '<button class="btn primary grow" id="rv-publish">🚀 Duyệt & Đăng lên kênh</button>'
              : v.has_video && (v.status === "published" || v.status === "scheduled")
                ? '<button class="btn grow" id="rv-republish">↻ Đăng lại bản mới</button>'
                : '<button class="btn grow" disabled>Chờ video dựng xong để đăng</button>'}
          </div>
        </div>
      </div>
    </div>
  `;

  $("#rv-save-meta", host).onclick = async () => {
    const r = await runAction(() => api(`/api/videos/${v.id}`, "PUT", {
      title: $("#rv-title", host).value.trim(),
      description: $("#rv-desc", host).value,
      tags: $("#rv-tags", host).value.split(",").map((x) => x.trim()).filter(Boolean),
      publish_at: $("#rv-at", host).value || null,
      publish_now: $("#rv-now", host).checked,
    }), "Đã lưu tiêu đề & mô tả");
    if (r) reload();
  };

  $("#rv-thumb-file", host).onchange = async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    const r = await runAction(() => api(`/api/videos/${v.id}/thumbnail`, "POST", fd), "Đã cập nhật thumbnail");
    if (r) reload();
  };

  $("#rv-thumb-redo", host).onclick = async () => {
    const r = await runAction(() => api(`/api/videos/${v.id}/thumbnail`, "POST", {}), "Đã tạo lại thumbnail");
    if (r) reload();
  };

  const pubBtn = $("#rv-publish", host);
  if (pubBtn) {
    pubBtn.onclick = async () => {
      const to = {};
      if (ytOn) to.youtube = $("#pub-yt", host).checked;
      if (fbOn) to.facebook = $("#pub-fb", host).checked;
      const r = await runAction(() => api(`/api/videos/${v.id}/publish`, "POST", {
        privacy: $("#pub-privacy", host).value || undefined,
        to,
      }), "Đang tải video lên kênh…");
      if (r) { await refreshLive(); reload(); }
    };
  }
  const repubBtn = $("#rv-republish", host);
  if (repubBtn) {
    repubBtn.onclick = async () => {
      if (!confirm("Đăng lại video này thành bản mới trên YouTube?")) return;
      const r = await runAction(() => api(`/api/videos/${v.id}/republish`, "POST", {}), "Đang đăng lại…");
      if (r) { await refreshLive(); reload(); }
    };
  }

  $$("[data-adv]", host).forEach((b) => {
    b.onclick = async () => {
      const act = b.dataset.adv;
      if (!confirm(`Thực hiện "${b.textContent}" cho video #${v.id}?`)) return;
      const r = await runAction(() => api(`/api/videos/${v.id}/${act}`, "POST", {}), "Đã đưa yêu cầu vào hàng đợi");
      if (r) { await refreshLive(); reload(); }
    };
  });
}

function renderScriptTab(host, v, reload) {
  const scenes = v.storyboard?.scenes || [];
  host.innerHTML = `
    ${v.status === "script_review" ? `<div class="card" style="margin-bottom:14px;border-color:rgba(245,158,11,.45);background:rgba(245,158,11,.06)">
      <div class="between">
        <div>
          <div style="font-weight:600;color:var(--warn)">Kịch bản đang chờ bạn duyệt</div>
          <div class="tiny">Sửa lời thoại từng cảnh bên dưới nếu cần, sau đó bấm Duyệt để Xưởng tạo giọng đọc và hình ảnh.</div>
        </div>
        <button class="btn primary" id="sc-approve">✓ Duyệt kịch bản & Chạy tiếp</button>
      </div>
    </div>` : ""}

    ${v.research ? `<details class="card" style="margin-bottom:14px">
      <summary style="cursor:pointer;font-weight:600;font-size:13px">📚 Ghi chú Research web (${v.research.length} ký tự)</summary>
      <textarea class="ta" id="sc-research" rows="6" style="margin-top:10px">${esc(v.research)}</textarea>
      <div style="margin-top:8px"><button class="btn small primary" id="sc-save-res">Lưu Research</button></div>
    </details>` : ""}

    <div class="stack">
      ${scenes.length ? scenes.map((sc, i) => `
        <div class="card" style="padding:14px">
          <div class="between" style="margin-bottom:8px">
            <div class="row" style="gap:6px">
              <span class="badge primary">Cảnh ${i + 1}</span>
              ${sc.section ? `<span class="badge">${esc(sc.section)}</span>` : ""}
              ${sc.graphic_mode ? `<span class="badge info">🗺️ ${esc(sc.graphic_mode)}</span>` : ""}
              ${sc.has_audio ? '<span class="badge ok">Có giọng</span>' : ""}
            </div>
            <button class="btn small" data-save-sc="${i}">Lưu lời cảnh ${i + 1}</button>
          </div>
          <textarea rows="2" data-sc-nar="${i}">${esc(sc.narration || "")}</textarea>
        </div>
      `).join("") : '<div class="empty card">Video này chưa có kịch bản storyboard.</div>'}
    </div>
  `;

  const appBtn = $("#sc-approve", host);
  if (appBtn) {
    appBtn.onclick = async () => {
      const r = await runAction(() => api(`/api/videos/${v.id}/approve_script`, "POST", {}), "Đã duyệt kịch bản!");
      if (r) { await refreshLive(); reload(); }
    };
  }
  const resBtn = $("#sc-save-res", host);
  if (resBtn) {
    resBtn.onclick = () => runAction(() => api(`/api/videos/${v.id}`, "PUT", { research: $("#sc-research", host).value }), "Đã lưu Research");
  }
  $$("[data-save-sc]", host).forEach((b) => {
    b.onclick = async () => {
      const idx = Number(b.dataset.saveSc);
      const narration = $(`[data-sc-nar="${idx}"]`, host).value;
      const r = await runAction(() => api(`/api/videos/${v.id}/scenes/${idx}`, "PUT", { narration }), `Đã lưu lời cảnh ${idx + 1}`);
      if (r) reload();
    };
  });
}

async function renderScenesTab(host, v, ch, flowUrl) {
  host.innerHTML = '<div class="empty card">Đang tải danh sách cảnh & prompt Google Flow…</div>';
  let data;
  try {
    data = await api(`/api/ext/videos/${v.id}/items`);
  } catch (e) {
    host.innerHTML = `<div class="empty card">Chưa có cảnh nào (${esc(e.message)}).</div>`;
    return;
  }
  const scenes = data.scenes || [];
  const clips = data.clips || [];
  const clipByIdx = new Map();
  clips.forEach((c) => {
    if (c.scene_index != null) clipByIdx.set(Number(c.scene_index), c);
  });
  let filter = "all";

  const draw = () => {
    const list = scenes.filter((it) => {
      const cl = clipByIdx.get(it.index);
      if (filter === "need_img") return !it.has_image && !it.has_graphic;
      if (filter === "need_clip") return cl && !cl.has_clip;
      if (filter === "graphic") return !!it.has_graphic;
      return true;
    });

    host.innerHTML = `
      <div class="card" style="margin-bottom:14px;border-color:rgba(99,102,241,.4);background:rgba(99,102,241,.06)">
        <div class="between">
          <div>
            <div style="font-weight:600;margin-bottom:3px">⚡ Quy trình duyệt & tạo ảnh/clip thủ công với Chrome Extension</div>
            <div class="tiny">Mở Google Flow → bấm biểu tượng <b>VF Flow Companion</b> trên Chrome → chọn video <b>#${v.id}</b> → duyệt/sửa từng prompt rồi bấm <b>Điền vào Flow</b>. Bạn cũng có thể sửa prompt hoặc tải ảnh/clip trực tiếp ở bên dưới.</div>
          </div>
          <a class="btn primary small" href="${esc(flowUrl)}" target="_blank" rel="noopener">Mở Google Flow ↗</a>
        </div>
      </div>

      <div class="toolbar">
        <div class="row" style="gap:6px">
          <button class="btn small ${filter === "all" ? "primary" : ""}" data-sf="all">Tất cả (${scenes.length})</button>
          <button class="btn small ${filter === "need_img" ? "primary" : ""}" data-sf="need_img">Cần ảnh (${scenes.filter((x) => !x.has_image && !x.has_graphic).length})</button>
          <button class="btn small ${filter === "need_clip" ? "primary" : ""}" data-sf="need_clip">Cần clip (${clips.filter((x) => !x.has_clip).length})</button>
          <button class="btn small ${filter === "graphic" ? "primary" : ""}" data-sf="graphic">Đồ hoạ 0 credit (${scenes.filter((x) => x.has_graphic).length})</button>
        </div>
      </div>

      <div class="scene-grid">
        ${list.map((it) => {
          const cl = clipByIdx.get(it.index);
          return `
          <article class="scene-card">
            ${it.has_image
              ? `<img class="scene-media" src="${esc(it.image_url)}&t=${Date.now()}">`
              : `<div class="empty" style="padding:28px 14px;border-bottom:1px solid var(--border)">${it.has_graphic ? "🗺️ Đồ hoạ bản đồ / dữ liệu (0 credit)" : "Chưa có ảnh cảnh"}</div>`}
            <div class="scene-body">
              <div class="between">
                <div class="row" style="gap:5px">
                  <span class="badge primary">Cảnh ${it.scene_no}</span>
                  ${it.has_graphic ? '<span class="badge info">🗺️ Đồ hoạ</span>' : ""}
                  ${it.has_image ? '<span class="badge ok">Ảnh</span>' : (!it.has_graphic ? '<span class="badge warn">Thiếu ảnh</span>' : "")}
                  ${cl?.has_clip ? '<span class="badge ok">Clip</span>' : (cl ? '<span class="badge">Chưa clip</span>' : "")}
                </div>
                <div class="row" style="gap:4px">
                  <label class="btn small" style="cursor:pointer" title="Tải ảnh thay thế">🖼<input type="file" accept="image/*" hidden data-up-kind="scene" data-up-idx="${it.index}"></label>
                  <label class="btn small" style="cursor:pointer" title="Tải clip MP4">🎬<input type="file" accept="video/mp4,video/webm" hidden data-up-kind="clip" data-up-idx="${it.index}" data-up-clip="${esc(cl?.id || "")}"></label>
                </div>
              </div>

              <div class="tiny" style="color:var(--text)">${esc(it.narration || "")}</div>

              <div>
                <div class="between" style="margin-bottom:4px">
                  <label class="lbl" style="margin:0">Image Prompt</label>
                  <button class="btn small ghost" data-copy-p="img-${it.index}">Copy</button>
                </div>
                <textarea class="mono" rows="3" style="font-size:11.5px" id="p-img-${it.index}">${esc(it.prompt || "")}</textarea>
              </div>

              ${cl ? `<div>
                <div class="between" style="margin-bottom:4px">
                  <label class="lbl" style="margin:0">Video / Clip Prompt</label>
                  <button class="btn small ghost" data-copy-p="vid-${it.index}">Copy</button>
                </div>
                <textarea class="mono" rows="2" style="font-size:11.5px" id="p-vid-${it.index}">${esc(cl.prompt || "")}</textarea>
              </div>` : ""}

              <div class="between">
                <span class="tiny">${it.cast?.length ? "Nhân vật: " + esc(it.cast.join(", ")) : ""}</span>
                <div class="row" style="gap:6px">
                  <button class="btn small" data-push-sc="${it.index}" title="Đẩy cảnh này sang Google Flow + Chrome Extension">⚡ Đẩy sang Flow</button>
                  <button class="btn small primary" data-save-p="${it.index}" data-clip-id="${esc(cl?.id || "")}">Lưu prompt</button>
                </div>
              </div>
            </div>
          </article>
        `;
        }).join("") || '<div class="empty card" style="grid-column:1/-1">Không có cảnh nào khớp bộ lọc.</div>'}
      </div>
    `;

    $$("[data-sf]", host).forEach((b) => { b.onclick = () => { filter = b.dataset.sf; draw(); }; });
    $$("[data-push-sc]", host).forEach((b) => {
      b.onclick = () => pushToFlowExtension({
        cid: v.channel_id,
        vid: v.id,
        tab: "scenes",
        scene_index: Number(b.dataset.pushSc),
        auto_inject: true,
        flowUrl,
      });
    });
    $$("[data-copy-p]", host).forEach((b) => {
      b.onclick = async () => {
        const el = $(`#p-${b.dataset.copyP}`, host);
        if (!el) return;
        try { await navigator.clipboard.writeText(el.value); toast("Đã copy prompt", "ok", 1800); }
        catch { toast("Không copy được", "err"); }
      };
    });
    $$("[data-save-p]", host).forEach((b) => {
      b.onclick = async () => {
        const idx = Number(b.dataset.saveP);
        const clipId = b.dataset.clipId || "";
        const imgP = ($(`#p-img-${idx}`, host)?.value ?? "").trim();
        const vidEl = $(`#p-vid-${idx}`, host);
        const vidP = vidEl ? vidEl.value.trim() : "";
        const ok = await runAction(async () => {
          if (imgP) await api(`/api/ext/videos/${v.id}/prompt`, "POST", { kind: "scene", index: idx, prompt: imgP });
          if (vidEl && vidP) await api(`/api/ext/videos/${v.id}/prompt`, "POST", { kind: "clip", scene_index: idx, clip_id: clipId, prompt: vidP });
          return true;
        }, `Đã lưu prompt cảnh ${idx + 1}`);
        if (ok) {
          const it = scenes.find((x) => x.index === idx);
          if (it && imgP) it.prompt = imgP;
          const cl = clipByIdx.get(idx);
          if (cl && vidP) cl.prompt = vidP;
        }
      };
    });
    $$("[data-up-idx]", host).forEach((inp) => {
      inp.onchange = async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        const fd = new FormData();
        fd.append("kind", inp.dataset.upKind);
        fd.append("vid", String(v.id));
        fd.append("scene_index", inp.dataset.upIdx);
        if (inp.dataset.upClip) fd.append("clip_id", inp.dataset.upClip);
        fd.append("file", f);
        const r = await runAction(() => api("/api/ext/upload", "POST", fd), "Đã tải file vào Xưởng!");
        if (r) renderScenesTab(host, v, ch, flowUrl);
      };
    });
  };
  draw();
}

function renderLogsTab(host, v, reload) {
  const logs = v.logs || [];
  host.innerHTML = `
    <div class="card">
      <div class="between" style="margin-bottom:10px">
        <h3>Nhật ký xử lý (${logs.length} dòng)</h3>
        <button class="btn small" id="lg-refresh">↻ Làm mới</button>
      </div>
      <div class="mono" style="background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:12px;max-height:520px;overflow:auto;font-size:12px;line-height:1.6">
        ${logs.length ? logs.map((l) => `<div><span style="color:var(--muted)">[${esc(l.at || "")}]</span> ${esc(l.msg || l.message || JSON.stringify(l))}</div>`).join("") : '<span class="muted">Chưa có dòng nhật ký nào.</span>'}
      </div>
    </div>
  `;
  $("#lg-refresh", host).onclick = reload;
}

function showCloneModal(v, nav) {
  const others = myChannels().filter((c) => c.id !== v.channel_id);
  if (!others.length) { toast("Chưa có kênh ngôn ngữ khác để nhân bản", "err"); return; }
  const backdrop = document.createElement("div");
  backdrop.className = "cmd-backdrop";
  backdrop.innerHTML = `
    <div class="cmd-box" style="padding:18px">
      <div class="between" style="margin-bottom:10px">
        <h3>🌐 Nhân bản video #${v.id} sang kênh ngôn ngữ khác</h3>
        <button class="btn small ghost" id="cl-x">×</button>
      </div>
      <div class="tiny" style="margin-bottom:12px">AI sẽ tự dịch & bản địa hoá kịch bản sang ngôn ngữ kênh đích, giữ nguyên bố cục đồ hoạ bản đồ/dữ liệu.</div>
      <label class="lbl">Chọn kênh đích</label>
      <select class="sel" id="cl-target" style="margin-bottom:14px">
        ${others.map((c) => `<option value="${c.id}">${esc(c.name)} (${esc(langName(c.config?.language))})</option>`).join("")}
      </select>
      <div class="between">
        <button class="btn" id="cl-cancel">Huỷ</button>
        <button class="btn primary" id="cl-go">Nhân bản & Đưa vào hàng đợi</button>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);
  const close = () => backdrop.remove();
  backdrop.onclick = (e) => { if (e.target === backdrop) close(); };
  $("#cl-x", backdrop).onclick = close;
  $("#cl-cancel", backdrop).onclick = close;
  $("#cl-go", backdrop).onclick = async () => {
    const target_channel_id = Number($("#cl-target", backdrop).value);
    const r = await runAction(() => api(`/api/videos/${v.id}/clone`, "POST", { target_channel_id }), "Đã nhân bản video sang kênh mới!");
    if (r) {
      close();
      await refreshLive();
      if (r.id) nav(`#/v/${r.id}`);
    }
  };
}
