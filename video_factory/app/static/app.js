"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let S = { settings: {}, channels: [], engines: {}, workflows: [], videos: [] };
let tab = "videos", openVideo = null, lastLog = 0, editChannel = null;

async function api(path, method = "GET", body) {
  const opt = { method, headers: {} };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, opt);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
}
function toast(msg, ms = 3500) { const t = $("#toast"); t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), ms); }
async function act(fn, okMsg) { try { await fn(); if (okMsg) toast(okMsg); } catch (e) { toast("Lỗi: " + e.message, 7000); } }

const STATUS = {
  queued: ["Đang chờ", ""], script_review: ["Chờ duyệt kịch bản", "warn"], running: ["Đang làm", "run"], review: ["Chờ duyệt", "warn"], uploading: ["Đang upload", "run"],
  scheduled: ["Đã hẹn giờ", "ok"], published: ["Đã đăng", "ok"], error: ["Lỗi", "bad"], cancelled: ["Đã huỷ", ""],
};
const STAGE = { script: "viết kịch bản", voice: "đọc giọng", images: "sinh ảnh", thumbnail: "làm thumbnail", render: "dựng video" };
const MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"];
const langLabel = (code) => S.languages[code]?.label || code;
const chName = (id) => S.channels.find((c) => c.id === id)?.name || "(kênh đã xoá)";

// ---------------------------------------------------------------- navigation
$("#nav").onclick = (e) => { if (e.target.dataset.tab) show(e.target.dataset.tab); };
function show(t) {
  tab = t;
  document.querySelectorAll("#nav button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
  document.querySelectorAll("main > section").forEach((s) => (s.hidden = s.id !== "tab-" + t));
  ({ videos: renderVideos, channels: renderChannels, system: renderSystem, settings: renderSettings }[t])();
}
async function loadState() {
  const st = await api("/api/state");
  Object.assign(S, st);
  const notes = [];
  if (!S.has_claude) notes.push('Chưa có Claude API key: kịch bản đang là bản mẫu. Nhập key ở tab <b>Cài đặt</b>.');
  if (S.settings.image_backend === "placeholder") notes.push('Ảnh đang ở chế độ <b>giả lập</b> (không cần GPU). Đổi sang ComfyUI ở tab <b>Cài đặt</b> khi đã cài xong.');
  if (!S.channels.length) notes.push('Chưa có kênh nào. Tạo kênh đầu tiên ở tab <b>Kênh</b>.');
  $("#banner").innerHTML = notes.map((n) => `<div class="note warn">${n}</div>`).join("");
}

// -------------------------------------------------------------------- videos
function renderVideos() {
  const opts = S.channels.map((c) => `<option value="${c.id}">${esc(c.name)} (${esc(langLabel(c.config.language))}, ${c.config.format === "short" ? "Short" : c.config.duration_min + " phút"})</option>`).join("");
  $("#tab-videos").innerHTML = `
    <div class="card">
      <h2>Tạo video mới</h2>
      <div class="row">
        <div class="fit" style="min-width:260px"><label>Kênh</label><select id="nv-ch">${opts}</select></div>
        <div><label>Ghi chú cho Claude (tuỳ chọn)</label><input id="nv-notes" placeholder="Góc nhìn, nguồn, điều cần tránh..."></div>
      </div>
      <div style="margin-top:10px"><label>Chủ đề (mỗi dòng một video)</label><textarea id="nv-topics" rows="3" placeholder="Ví dụ: Vì sao người Nhật sống thọ nhất thế giới?"></textarea></div>
      <div class="row" style="margin-top:10px">
        <button class="btn primary fit" id="nv-go">Tạo video</button>
        <button class="btn fit" id="nv-suggest">Nhờ Claude gợi ý chủ đề</button>
        <span class="muted">Video chạy lần lượt qua: kịch bản, giọng đọc, ảnh, thumbnail, dựng. Xong sẽ chờ bạn duyệt.</span>
      </div>
      <div id="nv-sugg" class="chips"></div>
    </div>
    <div class="card"><h2>Danh sách video</h2><div id="vlist"></div></div>`;
  $("#nv-go").onclick = () => act(async () => {
    const topics = $("#nv-topics").value.split("\n").map((t) => t.trim()).filter(Boolean);
    if (!$("#nv-ch").value) throw new Error("Hãy tạo kênh trước.");
    if (!topics.length) throw new Error("Nhập ít nhất một chủ đề.");
    await api("/api/videos", "POST", { channel_id: +$("#nv-ch").value, topics, notes: $("#nv-notes").value });
    $("#nv-topics").value = "";
    await pollVideos();
  }, "Đã đưa vào hàng đợi.");
  $("#nv-suggest").onclick = () => act(async () => {
    if (!$("#nv-ch").value) throw new Error("Hãy tạo kênh trước.");
    $("#nv-sugg").innerHTML = '<span class="muted">Claude đang nghĩ...</span>';
    const r = await api(`/api/channels/${$("#nv-ch").value}/topics`, "POST", { count: 8 });
    $("#nv-sugg").innerHTML = r.topics.map((t, i) => `<div class="chip"><button class="btn small" data-i="${i}">+ Thêm</button><div><b>${esc(t.topic)}</b><div class="muted">${esc(t.angle)}</div></div></div>`).join("");
    $("#nv-sugg").onclick = (e) => { const i = e.target.dataset.i; if (i !== undefined) { const ta = $("#nv-topics"); ta.value += (ta.value.trim() ? "\n" : "") + r.topics[i].topic; e.target.disabled = true; } };
  });
  drawVideoList();
}
function drawVideoList() {
  const el = $("#vlist");
  if (!el) return;
  if (!S.videos.length) { el.innerHTML = '<div class="muted">Chưa có video nào.</div>'; return; }
  el.innerHTML = S.videos.map((v) => {
    const [label, cls] = STATUS[v.status] || [v.status, ""];
    const busy = v.status === "running" || v.status === "uploading";
    const stage = v.status === "running" && v.stage ? ` · ${STAGE[v.stage] || v.stage}` : "";
    const thumb = v.has_thumb ? `<img src="/files/${v.id}/thumbnail.jpg?${v.stamp}">` : '<div class="ph"></div>';
    const yt = v.youtube_id ? ` · <a href="https://youtu.be/${v.youtube_id}" target="_blank">YouTube</a>${v.meta.stats ? ` · ${v.meta.stats.viewCount || 0} lượt xem` : ""}` : "";
    return `<div class="video">${thumb}
      <div class="info"><div class="title">${esc(v.title || v.topic)}</div>
        <div class="muted">${esc(chName(v.channel_id))} · <span class="badge ${cls}">${label}${stage}</span>${v.meta.duration ? ` · ${Math.round(v.meta.duration)}s` : ""}${yt}</div>
        ${busy ? `<div class="bar"><i style="width:${Math.round(v.progress * 100)}%"></i></div>` : ""}
        ${v.error ? `<div class="err">${esc(v.error.slice(0, 300))}</div>` : ""}</div>
      <div class="acts">
        <button class="btn small ${v.status === "script_review" ? "primary" : ""}" data-open="${v.id}">${v.status === "review" ? "Xem & duyệt" : v.status === "script_review" ? "Duyệt kịch bản" : "Chi tiết"}</button>
        ${["error", "cancelled"].includes(v.status) ? `<button class="btn small" data-do="retry" data-id="${v.id}">Thử lại</button>` : ""}
        ${["queued", "running"].includes(v.status) ? `<button class="btn small" data-do="cancel" data-id="${v.id}">Huỷ</button>` : ""}
        <button class="btn small danger" data-del="${v.id}">Xoá</button>
      </div></div>`;
  }).join("");
  el.onclick = (e) => {
    const d = e.target.dataset;
    if (d.open) openDetail(+d.open);
    if (d.do) act(async () => { await api(`/api/videos/${d.id}/${d.do}`, "POST"); await pollVideos(); });
    if (d.del && confirm("Xoá video này và toàn bộ file của nó?")) act(async () => { await api(`/api/videos/${d.del}`, "DELETE"); await pollVideos(); });
  };
}
async function pollVideos() {
  try {
    const sig = JSON.stringify(S.videos.map((v) => [v.id, v.status, v.stage, v.progress, v.stamp]));
    S.videos = (await api("/api/videos")).videos;
    if (tab === "videos" && sig !== JSON.stringify(S.videos.map((v) => [v.id, v.status, v.stage, v.progress, v.stamp]))) drawVideoList();
    if (openVideo) refreshDetail();
  } catch {}
}

// -------------------------------------------------------------- video detail
function closeModal() { $("#modal").hidden = true; openVideo = null; }
$("#modal").onclick = (e) => { if (e.target.id === "modal") closeModal(); };
async function openDetail(id) {
  openVideo = id; lastLog = 0;
  $("#modal").hidden = false;
  $("#modal-box").innerHTML = "Đang tải...";
  await drawDetail();
}
function localToIso(v) { return v ? new Date(v).toISOString().replace(/\.\d+Z$/, "Z") : null; }
function isoToLocal(v) { if (!v) return ""; const d = new Date(v); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); }
async function drawDetail() {
  const v = await api(`/api/videos/${openVideo}`);
  const ch = S.channels.find((c) => c.id === v.channel_id);
  const sb = v.storyboard;
  const [label, cls] = STATUS[v.status] || [v.status, ""];
  const editable = ["review", "error", "cancelled", "script_review"].includes(v.status);
  const scriptStage = v.status === "script_review";
  lastLog = v.logs.length ? v.logs[v.logs.length - 1].id : 0;
  const scenes = sb ? sb.scenes.map((s, i) => `
    <div class="scene" data-i="${i}">
      <div>${s.has_image ? `<img loading="lazy" src="/files/${v.id}/images/${String(i).padStart(3, "0")}.png?${v.stamp}">` : '<div class="ph"></div>'}
        ${s.has_audio ? `<audio controls preload="none" style="width:200px;margin-top:6px" src="/files/${v.id}/audio/${String(i).padStart(3, "0")}.wav?${v.stamp}"></audio>` : ""}</div>
      <div><label>Cảnh ${i + 1}${s.chapter ? " · " + esc(s.chapter) : ""}: lời hiện trên phụ đề</label><textarea class="s-narr" rows="2">${esc(s.narration)}</textarea>
        <label>Lời đưa cho giọng đọc (số viết thành chữ, từ khó viết theo cách đọc)</label><textarea class="s-spoken" rows="2">${esc(s.spoken)}</textarea>
        <label>Mô tả ảnh (tiếng Anh)</label><textarea class="s-prompt" rows="2">${esc(s.image_prompt)}</textarea>
        <label>Chuyển động AI cho cảnh này (tiếng Anh; để trống = zoom/pan trên ảnh tĩnh)${s.has_clip ? ' <span class="badge ok">đã có clip</span>' : ""}</label><input class="s-video" value="${esc(s.video_prompt || "")}">
        <div class="row" style="margin-top:6px"><select class="s-motion fit">${MOTIONS.map((m) => `<option ${m === s.motion ? "selected" : ""}>${m}</option>`).join("")}</select>
          <button class="btn small fit" data-save="${i}" ${editable ? "" : "disabled"}>Lưu cảnh</button>
          ${scriptStage ? `<button class="btn small fit danger" data-drop="${i}">Xoá cảnh</button>` : `<button class="btn small fit" data-regen="${i}" ${editable ? "" : "disabled"}>Sinh lại ảnh</button>`}<span></span></div></div>
    </div>`).join("") : '<div class="muted">Chưa có kịch bản.</div>';
  $("#modal-box").innerHTML = `
    <div class="row" style="margin-bottom:12px"><h2 style="margin:0">${esc(v.title || v.topic)}</h2>
      <span class="fit"><span class="badge ${cls}" id="d-status">${label}</span></span><button class="btn fit" id="d-close">Đóng</button></div>
    ${v.error ? `<div class="note warn err">${esc(v.error)}</div>` : ""}
    ${scriptStage ? `<div class="note"><b>Kịch bản đang chờ duyệt.</b> Đọc và sửa các cảnh bên dưới (nhớ bấm "Lưu cảnh"), rồi cho chạy tiếp. Chưa có giọng đọc hay ảnh nào được tạo.
      <div class="row" style="margin-top:8px"><button class="btn primary fit" id="d-approve">Duyệt kịch bản & chạy tiếp</button><button class="btn fit danger" id="d-rewrite2">Viết lại kịch bản khác</button><span></span></div></div>` : ""}
    <div class="two">
      <div class="card">${v.has_video ? `<video controls src="/files/${v.id}/final.mp4?${v.stamp}"></video>` : '<div class="muted">Video chưa dựng xong.</div>'}
        <div class="row" style="margin-top:10px">
          <button class="btn primary fit" id="d-publish" ${v.status === "review" && v.has_video ? "" : "disabled"}>Duyệt & đăng YouTube</button>
          <button class="btn fit" id="d-rerender" ${editable && !scriptStage ? "" : "disabled"}>Dựng lại (áp dụng chỉnh sửa)</button>
          <button class="btn fit" id="d-music" ${editable && !scriptStage ? "" : "disabled"}>Đổi nhạc nền</button>
          <button class="btn fit danger" id="d-rewrite" ${editable ? "" : "disabled"}>Viết lại từ đầu</button><span></span></div>
        <div class="muted" style="margin-top:8px">${ch?.yt_connected ? `Đăng lên: <b>${esc(ch.yt_title || "")}</b> · chế độ ${esc(ch.config.privacy)}` : "Kênh chưa kết nối YouTube (tab Kênh). Bạn vẫn có thể tải file final.mp4 về."}
          ${v.has_video ? ` · <a href="/files/${v.id}/final.mp4" download="video_${v.id}.mp4">Tải video</a> · <a href="/files/${v.id}/subs.srt" download>Tải phụ đề</a>` : ""}</div>
      </div>
      <div class="card">
        <label>Tiêu đề</label><input id="d-title" value="${esc(v.title)}" maxlength="100">
        ${sb?.title_options?.length ? `<div class="chips" id="d-titles">${[sb.title, ...sb.title_options].filter((t, i, a) => t && a.indexOf(t) === i).map((t) => `<div class="chip"><button class="btn small" data-title="${esc(t)}">Dùng</button><span>${esc(t)}</span></div>`).join("")}</div>` : ""}
        <label style="margin-top:8px">Mô tả</label><textarea id="d-desc" rows="5">${esc(v.meta.description || "")}</textarea>
        ${v.meta.chapters ? `<label style="margin-top:8px">Mốc chương (tự nối vào cuối mô tả khi đăng)</label><pre class="log" style="max-height:120px">${esc(v.meta.chapters)}</pre>` : ""}
        <label style="margin-top:8px">Từ khoá / tags (cách nhau bằng dấu phẩy)</label><textarea id="d-tags" rows="2">${esc((v.meta.tags || []).join(", "))}</textarea>
        <label style="margin-top:8px">Hẹn giờ công khai (để trống = theo cấu hình kênh)</label><input id="d-when" type="datetime-local" value="${isoToLocal(v.publish_at)}">
        <button class="btn" id="d-save" style="margin-top:10px">Lưu thông tin</button>
      </div>
    </div>
    <div class="card"><h2>Thumbnail</h2><div class="two">
      <div>${v.has_thumb ? `<img class="thumb" style="background:none" src="/files/${v.id}/thumbnail.jpg?${v.stamp}">` : '<div class="muted">Chưa có.</div>'}</div>
      <div><label>Chữ trên thumbnail (mỗi dòng một dòng chữ, tối đa 3)</label><textarea id="t-lines" rows="3">${esc((sb?.thumbnail_lines || []).join("\n"))}</textarea>
        <label style="margin-top:8px">Cụm từ tô màu nổi bật</label><input id="t-hl" value="${esc(sb?.thumbnail_highlight || "")}">
        <label style="margin-top:8px">Mô tả ảnh nền (tiếng Anh)</label><textarea id="t-prompt" rows="2">${esc(sb?.thumbnail_prompt || "")}</textarea>
        <div class="row" style="margin-top:8px"><button class="btn fit" id="t-text" ${sb ? "" : "disabled"}>Cập nhật chữ</button><button class="btn fit" id="t-bg" ${sb ? "" : "disabled"}>Sinh lại ảnh nền</button><span></span></div></div>
    </div></div>
    <div class="card"><h2>Kịch bản & cảnh ${sb ? `(${sb.scenes.length})` : ""}</h2><div class="muted">Sửa cảnh rồi bấm "Dựng lại": chỉ phần thay đổi được làm lại.</div><div id="d-scenes">${scenes}</div></div>
    <div class="card"><h2>Nhật ký</h2><pre class="log" id="d-log">${esc(v.logs.map((l) => l.msg).join("\n"))}</pre></div>`;
  const id = v.id;
  $("#d-close").onclick = closeModal;
  const saveMeta = () => api(`/api/videos/${id}`, "PUT", { title: $("#d-title").value, description: $("#d-desc").value, tags: $("#d-tags").value.split(","), publish_at: localToIso($("#d-when").value) });
  $("#d-save").onclick = () => act(saveMeta, "Đã lưu.");
  if ($("#d-titles")) $("#d-titles").onclick = (e) => { if (e.target.dataset.title) $("#d-title").value = e.target.dataset.title; };
  $("#d-publish").onclick = () => act(async () => {
    if (!confirm("Bạn đã xem video và muốn đăng lên YouTube?")) return;
    await saveMeta(); await api(`/api/videos/${id}/publish`, "POST"); await pollVideos(); await drawDetail();
  });
  $("#d-rerender").onclick = () => act(async () => { await api(`/api/videos/${id}/retry`, "POST"); await pollVideos(); await drawDetail(); }, "Đã đưa vào hàng đợi.");
  $("#d-music").onclick = () => act(async () => { await api(`/api/videos/${id}/new_music`, "POST"); await pollVideos(); await drawDetail(); }, "Sẽ sinh nhạc mới và dựng lại.");
  const rewrite = () => { if (confirm("Xoá kịch bản, giọng, ảnh hiện tại và làm lại từ đầu?")) act(async () => { await api(`/api/videos/${id}/rewrite`, "POST"); await pollVideos(); await drawDetail(); }); };
  $("#d-rewrite").onclick = rewrite;
  if (scriptStage) {
    $("#d-rewrite2").onclick = rewrite;
    $("#d-approve").onclick = () => act(async () => { await saveMeta(); await api(`/api/videos/${id}/approve_script`, "POST"); await pollVideos(); await drawDetail(); }, "Đã duyệt, đang chạy tiếp.");
  }
  const thumb = (extra) => act(async () => {
    toast("Đang làm thumbnail...");
    await api(`/api/videos/${id}/thumbnail`, "POST", { lines: $("#t-lines").value.split("\n"), highlight: $("#t-hl").value, prompt: $("#t-prompt").value, ...extra });
    await pollVideos(); await drawDetail();
  });
  $("#t-text").onclick = () => thumb({});
  $("#t-bg").onclick = () => thumb({ regen_bg: true });
  $("#d-scenes").onclick = (e) => {
    const d = e.target.dataset;
    if (d.drop !== undefined) { if (confirm(`Xoá cảnh ${+d.drop + 1}?`)) act(async () => { await api(`/api/videos/${id}/scenes/${d.drop}`, "DELETE"); await drawDetail(); }); return; }
    const i = d.save ?? d.regen;
    if (i === undefined) return;
    const box = e.target.closest(".scene");
    act(async () => {
      await api(`/api/videos/${id}/scenes/${i}`, "PUT", { narration: $(".s-narr", box).value, spoken: $(".s-spoken", box).value, image_prompt: $(".s-prompt", box).value, video_prompt: $(".s-video", box).value, motion: $(".s-motion", box).value, regen_image: d.regen !== undefined });
    }, scriptStage ? "Đã lưu cảnh." : d.regen !== undefined ? 'Ảnh sẽ được sinh lại khi bấm "Dựng lại".' : 'Đã lưu. Bấm "Dựng lại" để áp dụng.');
  };
}
async function refreshDetail() {
  const v = S.videos.find((x) => x.id === openVideo);
  if (!v) return closeModal();
  const badge = $("#d-status");
  const [label] = STATUS[v.status] || [v.status];
  if (badge && badge.textContent !== label) return drawDetail();
  if (["running", "uploading", "queued"].includes(v.status)) {
    const r = await api(`/api/videos/${openVideo}?after=${lastLog}`);
    if (r.logs.length && $("#d-log")) { lastLog = r.logs[r.logs.length - 1].id; const el = $("#d-log"); el.textContent += "\n" + r.logs.map((l) => l.msg).join("\n"); el.scrollTop = el.scrollHeight; }
  }
}

// ------------------------------------------------------------------ channels
const F = (key, label, type = "text", extra = "") => ({ key, label, type, extra });
const CH_FIELDS = [
  ["Nội dung", [F("script_review", "Dừng lại cho tôi duyệt kịch bản trước khi đọc giọng và sinh ảnh (bỏ chọn = tự chạy tiếp)", "check"), F("niche", "Ngách / chủ đề kênh"), F("audience", "Khán giả mục tiêu"), F("tone", "Giọng văn (vd: gần gũi, hài hước, nghiêm túc)"),
    F("script_rules", "Quy tắc riêng cho kịch bản", "area"), F("characters", "Nhân vật lặp lại (mô tả ngoại hình bằng tiếng Anh để ảnh nhất quán)", "area")]],
  ["Hiệu ứng", [F("transition", "Chuyển cảnh", "select", "mix:Pha trộn (mờ, trượt, zoom, tròn)|fade:Chỉ mờ dần|slide:Trượt ngang|zoom:Zoom vào|cut:Cắt thẳng"),
    F("look", "Tông màu toàn video", "select", "none:Giữ nguyên|cinematic:Điện ảnh (tương phản, tối góc, hạt phim)|warm:Ấm|cool:Lạnh|vintage:Hoài cổ|bw:Đen trắng"),
    F("motion_strength", "Độ mạnh zoom/pan trên ảnh", "select", "subtle:Nhẹ|normal:Vừa|strong:Mạnh"),
    F("subtitle_style", "Kiểu phụ đề", "select", "page:Từng dòng|karaoke:Chạy màu theo lời đọc|word:Vài chữ một, cỡ lớn"),
    F("subtitle_highlight", "Màu chạy chữ (kiểu karaoke)", "color"),
    F("ai_clips", "Số cảnh nhấn dùng clip video AI mỗi video (0 = tắt, cần model Wan 2.2)", "number")]],
  ["Hình ảnh", [F("style_prompt", "Phong cách ảnh (tiếng Anh, tự nối vào mọi prompt)", "area"), F("negative_prompt", "Không muốn thấy trong ảnh"), F("thumb_color", "Màu chữ nhấn trên thumbnail", "color")]],
  ["Phụ đề & nhạc", [F("subtitle_enabled", "Chèn phụ đề vào video", "check"), F("subtitle_font", "Font phụ đề (để trống = tự chọn theo ngôn ngữ)"), F("subtitle_size", "Cỡ chữ (0 = tự động)", "number"),
    F("subtitle_color", "Màu chữ phụ đề", "color"), F("music_mood", "Thư mục nhạc trong data/music (để trống = Claude chọn mood)")]],
  ["YouTube", [F("privacy", "Chế độ khi đăng", "select", "private:Riêng tư|unlisted:Không công khai|public:Công khai"), F("publish_time", "Giờ công khai mỗi ngày (HH:MM, để trống = đăng ngay)"),
    F("category_id", "Mã danh mục (27 = Giáo dục, 24 = Giải trí, 22 = Con người & Blog)"), F("auto_publish", "Tự đăng không cần duyệt (không khuyến nghị)", "check"), F("made_for_kids", "Nội dung dành cho trẻ em", "check")]],
];
function field(f, val) {
  const id = "c-" + f.key;
  if (f.type === "check") return `<label class="check"><input type="checkbox" id="${id}" ${val ? "checked" : ""}> ${f.label}</label>`;
  if (f.type === "area") return `<div class="wide"><label>${f.label}</label><textarea id="${id}" rows="2">${esc(val)}</textarea></div>`;
  if (f.type === "select") return `<div><label>${f.label}</label><select id="${id}">${f.extra.split("|").map((o) => { const [v, t] = o.split(":"); return `<option value="${v}" ${v === String(val) ? "selected" : ""}>${t}</option>`; }).join("")}</select></div>`;
  return `<div><label>${f.label}</label><input id="${id}" type="${f.type}" value="${esc(val)}"></div>`;
}
function renderChannels() {
  const el = $("#tab-channels");
  if (editChannel) return renderChannelForm(el);
  el.innerHTML = `<div class="card"><div class="row"><h2 style="margin:0">Kênh</h2><button class="btn primary fit" id="ch-new">+ Thêm kênh</button></div>
    <div class="muted">Mỗi kênh có ngôn ngữ, giọng đọc, phong cách ảnh và tài khoản YouTube riêng. Nên cho mỗi kênh một định dạng khác nhau thay vì nhân bản cùng một khuôn.</div>
    <table style="margin-top:10px">${S.channels.map((c) => `<tr><td><b>${esc(c.name)}</b><div class="muted">${esc(langLabel(c.config.language))} · ${c.config.format === "short" ? "Short dọc" : "Video dài " + c.config.duration_min + " phút"} · ${c.config.script_review ? "duyệt kịch bản" : "kịch bản tự chạy"} · giọng: ${esc(S.engines[c.config.tts_engine || S.languages[c.config.language]?.default_engine]?.label || "")}</div></td>
      <td>${c.yt_connected ? `<span class="badge ok">YouTube: ${esc(c.yt_title || "")}</span>` : '<span class="badge">Chưa kết nối YouTube</span>'}</td>
      <td class="act"><button class="btn small" data-edit="${c.id}">Sửa</button> ${c.yt_connected ? `<button class="btn small" data-stats="${c.id}">Cập nhật lượt xem</button> <button class="btn small" data-disc="${c.id}">Ngắt YouTube</button>` : `<button class="btn small" data-conn="${c.id}">Kết nối YouTube</button>`} <button class="btn small danger" data-del="${c.id}">Xoá</button></td></tr>`).join("") || '<tr><td class="muted">Chưa có kênh.</td></tr>'}</table></div>`;
  $("#ch-new").onclick = () => { editChannel = { id: null, name: "", config: { ...S.channel_defaults } }; renderChannels(); };
  el.querySelector("table").onclick = (e) => {
    const d = e.target.dataset;
    if (d.edit) { editChannel = structuredClone(S.channels.find((c) => c.id === +d.edit)); renderChannels(); }
    if (d.conn) act(async () => { const r = await api(`/api/youtube/connect/${d.conn}`); window.open(r.url, "_blank"); toast("Đăng nhập Google ở tab mới, xong quay lại đây.", 8000); const t = setInterval(async () => { await loadState(); if (S.channels.find((c) => c.id === +d.conn)?.yt_connected) { clearInterval(t); if (tab === "channels") renderChannels(); } }, 3000); setTimeout(() => clearInterval(t), 300000); });
    if (d.disc && confirm("Ngắt kết nối YouTube của kênh này?")) act(async () => { await api(`/api/channels/${d.disc}/youtube/disconnect`, "POST"); await loadState(); renderChannels(); });
    if (d.stats) act(async () => { await api(`/api/channels/${d.stats}/youtube/stats`, "POST"); await pollVideos(); }, "Đã cập nhật lượt xem.");
    if (d.del && confirm("Xoá kênh này? Video đã tạo vẫn giữ file.")) act(async () => { await api(`/api/channels/${d.del}`, "DELETE"); await loadState(); renderChannels(); });
  };
}
function renderChannelForm(el) {
  const c = editChannel, cfg = c.config;
  el.innerHTML = `<div class="card"><h2>${c.id ? "Sửa kênh" : "Kênh mới"}</h2>
    <div class="grid">
      <div><label>Tên kênh</label><input id="c-name" value="${esc(c.name)}"></div>
      <div><label>Ngôn ngữ</label><select id="c-language">${Object.entries(S.languages).map(([k, l]) => `<option value="${k}" ${cfg.language === k ? "selected" : ""}>${esc(l.label)}</option>`).join("")}</select></div>
      <div><label>Định dạng</label><select id="c-format"><option value="long" ${cfg.format === "long" ? "selected" : ""}>Video dài 16:9</option><option value="short" ${cfg.format === "short" ? "selected" : ""}>Short dọc 9:16</option></select></div>
      <div><label>Thời lượng video dài (phút)</label><input id="c-duration_min" type="number" min="1" max="30" value="${cfg.duration_min}"></div>
      <div><label>Thời lượng Short (giây)</label><input id="c-duration_sec" type="number" min="15" max="180" value="${cfg.duration_sec}"></div>
    </div>
    <h3>Giọng đọc</h3>
    <div class="grid">
      <div><label>Engine</label><select id="c-tts_engine"></select></div>
      <div><label>Giọng</label><select id="c-tts_voice"></select><div class="muted" id="c-voice-note"></div></div>
      <div><label>Tốc độ đọc (AivisSpeech/VOICEVOX/F5)</label><input id="c-tts_speed" type="number" step="0.05" min="0.5" max="2" value="${cfg.tts_speed}"></div>
      <div class="wide" id="c-clone">
        <label>Giọng mẫu để nhân bản (5-10 giây, sạch, một người nói). VieNeu: tuỳ chọn, thay cho giọng có sẵn. F5-TTS: bắt buộc.</label>
        <div class="row"><input id="c-ref-file" type="file" accept="audio/*"><span class="muted fit" id="c-ref-name">${esc(cfg.tts_ref_audio || "chưa chọn")}</span><button class="btn small fit" id="c-ref-clear">Bỏ giọng mẫu</button></div>
        <label style="margin-top:6px">Lời thoại chính xác của đoạn giọng mẫu (F5-TTS cần)</label><input id="c-tts_ref_text" value="${esc(cfg.tts_ref_text)}">
        <div class="muted">Chỉ dùng giọng của chính bạn hoặc giọng bạn được phép dùng.</div>
      </div>
      <div class="wide"><label>Cách đọc riêng (mỗi dòng: từ=cách đọc). Claude sẽ dùng khi viết lời cho giọng đọc.</label><textarea id="c-pronunciations" rows="2" placeholder="YouTube=diu túp">${esc(cfg.pronunciations)}</textarea></div>
      <div class="wide row"><input id="c-preview-text" placeholder="Câu đọc thử (để trống = câu mặc định)"><button class="btn fit" id="c-preview">Nghe thử giọng</button><audio id="c-audio" controls class="fit" style="height:34px"></audio></div>
    </div>
    ${CH_FIELDS.map(([title, fs]) => `<h3>${title}</h3><div class="grid">${fs.map((f) => field(f, cfg[f.key])).join("")}</div>`).join("")}
    <div class="row" style="margin-top:16px"><button class="btn primary fit" id="c-save">Lưu kênh</button><button class="btn fit" id="c-cancel">Huỷ</button><span></span></div></div>`;
  const read = () => {
    const out = { ...cfg };
    for (const k of ["language", "format", "tts_engine", "tts_voice", "tts_ref_text", "pronunciations"]) out[k] = $("#c-" + k).value;
    for (const k of ["duration_min", "duration_sec", "tts_speed"]) out[k] = +$("#c-" + k).value;
    for (const [, fs] of CH_FIELDS) for (const f of fs) { const e = $("#c-" + f.key); out[f.key] = f.type === "check" ? e.checked : f.type === "number" ? +e.value : e.value; }
    return out;
  };
  const fillEngines = () => {
    const lang = $("#c-language").value;
    const cur = cfg.tts_engine || S.languages[lang].default_engine;
    $("#c-tts_engine").innerHTML = S.languages[lang].engines.filter((k) => S.engines[k]).map((k) => [k, S.engines[k]]).map(([k, e]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${esc(e.label)}</option>`).join("");
    fillVoices();
  };
  const fillVoices = async () => {
    const eng = $("#c-tts_engine").value, sel = $("#c-tts_voice"), note = $("#c-voice-note");
    sel.innerHTML = `<option value="${esc(cfg.tts_voice)}">${esc(cfg.tts_voice || "(mặc định)")}</option>`;
    note.textContent = "";
    $("#c-clone").style.display = ["vieneu", "f5vi"].includes(eng) ? "" : "none";
    if (["f5vi", "dummy"].includes(eng)) return;
    const r = await api("/api/voices?engine=" + eng);
    if ($("#c-tts_engine").value !== eng) return;
    if (r.voices.length) sel.innerHTML = '<option value="">(mặc định)</option>' + r.voices.map((v) => `<option value="${esc(v.id)}" ${v.id === cfg.tts_voice ? "selected" : ""}>${esc(v.name)}</option>`).join("");
    else note.textContent = r.error ? "Chưa lấy được danh sách giọng: engine chưa chạy hoặc chưa cài (xem tab Hệ thống)." : "";
  };
  $("#c-language").onchange = () => { cfg.tts_engine = ""; cfg.tts_voice = ""; fillEngines(); };
  $("#c-tts_engine").onchange = () => { cfg.tts_voice = ""; fillVoices(); };
  $("#c-ref-file").onchange = (e) => act(async () => { const fd = new FormData(); fd.append("file", e.target.files[0]); const r = await api("/api/voices/upload", "POST", fd); cfg.tts_ref_audio = r.name; $("#c-ref-name").textContent = r.name; }, "Đã tải giọng mẫu.");
  $("#c-ref-clear").onclick = () => { cfg.tts_ref_audio = ""; $("#c-ref-name").textContent = "chưa chọn"; $("#c-ref-file").value = ""; };
  $("#c-preview").onclick = () => act(async () => { toast("Đang đọc thử...", 20000); const r = await api("/api/voices/preview", "POST", { config: read(), text: $("#c-preview-text").value }); const a = $("#c-audio"); a.src = URL.createObjectURL(await r.blob()); a.play(); toast("Xong."); });
  $("#c-cancel").onclick = () => { editChannel = null; renderChannels(); };
  $("#c-save").onclick = () => act(async () => { await api("/api/channels", "POST", { id: c.id, name: $("#c-name").value, config: read() }); editChannel = null; await loadState(); renderChannels(); if (tab === "videos") renderVideos(); }, "Đã lưu kênh.");
  fillEngines();
}

// -------------------------------------------------------------------- system
let sysTimer = null;
async function renderSystem() {
  const el = $("#tab-system");
  if (!el.innerHTML) el.innerHTML = '<div class="card">Đang kiểm tra...</div>';
  const r = await api("/api/system");
  const groups = {};
  r.rows.forEach((x) => (groups[x.group] ||= []).push(x));
  const running = new Set(r.tasks.filter((t) => t.status === "running").map((t) => t.key));
  el.innerHTML = `<div class="note">Trang này kiểm tra những gì máy còn thiếu và cài giúp bạn. Mọi thứ được tải vào thư mục <b>tools/</b> và <b>data/</b> cạnh chương trình. Model ảnh nặng khoảng 21 GB, hãy chắc ổ đĩa còn trống.</div>` +
    Object.entries(groups).map(([g, rows]) => `<div class="card"><h2>${g}</h2><table>${rows.map((x) => `<tr>
      <td class="st">${x.ok === true ? "✅" : x.ok === false && !x.optional ? "❌" : "➖"}</td>
      <td><b>${esc(x.title)}</b><div class="muted">${esc(x.detail)}${x.hint ? " · " + esc(x.hint) : ""}</div>${x.guide && x.ok !== true ? `<div class="note" style="margin:6px 0 0">${esc(x.guide)}</div>` : ""}</td>
      <td class="act">${x.install && x.ok !== true ? `<button class="btn small primary" data-inst="${x.key}" ${running.has(x.key) ? "disabled" : ""}>${running.has(x.key) ? "Đang cài..." : "Cài / tải"}</button>` : ""}
        ${x.link ? `<a class="btn small" href="${x.link}" target="_blank">${x.link_text || "Trang tải"}</a>` : ""}${x.settings ? '<button class="btn small" data-goto="settings">Mở Cài đặt</button>' : ""}
        ${x.key === "comfyui" && x.ok ? '<button class="btn small" data-comfy="start">Bật</button> <button class="btn small" data-comfy="stop">Tắt</button>' : ""}</td></tr>`).join("")}</table></div>`).join("") +
    `<div class="card"><div class="row"><h2 style="margin:0">Tiến trình cài đặt</h2><button class="btn small fit" id="sys-refresh">Kiểm tra lại</button></div><div id="sys-tasks"></div></div>`;
  drawTasks(r.tasks);
  $("#sys-refresh").onclick = renderSystem;
  el.onclick = (e) => {
    const d = e.target.dataset;
    if (d.inst) act(async () => { await api("/api/system/install/" + d.inst, "POST"); renderSystem(); });
    if (d.goto) show(d.goto);
    if (d.comfy) act(async () => { await api("/api/system/comfy/" + d.comfy, "POST"); setTimeout(renderSystem, 4000); }, d.comfy === "start" ? "Đang bật ComfyUI (mất khoảng một phút)..." : "Đã tắt ComfyUI.");
  };
  clearInterval(sysTimer);
  sysTimer = setInterval(async () => {
    if (tab !== "system") return clearInterval(sysTimer);
    const t = (await api("/api/system/tasks")).tasks;
    const before = running.size;
    drawTasks(t);
    if (before && !t.some((x) => x.status === "running")) renderSystem();
  }, 2000);
}
function drawTasks(tasks) {
  const el = $("#sys-tasks");
  if (!el) return;
  el.innerHTML = tasks.length ? tasks.map((t) => `<div style="margin-top:10px"><b>${esc(t.title)}</b> <span class="badge ${t.status === "done" ? "ok" : t.status === "error" ? "bad" : "run"}">${t.status === "done" ? "xong" : t.status === "error" ? "lỗi" : "đang chạy"}</span><pre class="log" style="max-height:150px">${esc(t.log.slice(-12).join("\n"))}</pre></div>`).join("") : '<div class="muted">Chưa có tiến trình nào.</div>';
}

// ------------------------------------------------------------------ settings
function renderSettings() {
  const s = S.settings;
  const secret = (k, label, ph = "") => `<div><label>${label} ${s[k + "_set"] ? '<span class="badge ok">đã lưu</span>' : ""}</label><input id="s-${k}" type="password" placeholder="${s[k + "_set"] ? "(để trống = giữ nguyên)" : ph}" autocomplete="off"></div>`;
  const txt = (k, label, type = "text") => `<div><label>${label}</label><input id="s-${k}" type="${type}" value="${esc(s[k])}"></div>`;
  const chk = (k, label) => `<label class="check"><input type="checkbox" id="s-${k}" ${s[k] ? "checked" : ""}> ${label}</label>`;
  $("#tab-settings").innerHTML = `<div class="card">
    <h3 style="margin-top:0">Claude (kịch bản, prompt ảnh, kiểm ảnh)</h3><div class="grid">
      ${secret("anthropic_api_key", "Anthropic API key", "sk-ant-...")}
      <div><label>Model</label><select id="s-claude_model">${["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"].map((m) => `<option ${m === s.claude_model ? "selected" : ""}>${m}</option>`).join("")}</select></div>
      <div><label>Mức suy nghĩ (effort)</label><select id="s-claude_effort">${["low", "medium", "high"].map((m) => `<option ${m === s.claude_effort ? "selected" : ""}>${m}</option>`).join("")}</select></div>
      ${chk("image_qa", "Cho Claude xem từng ảnh và yêu cầu sinh lại ảnh hỏng (tốn thêm phí API)")}${txt("image_qa_retries", "Số lần sinh lại tối đa mỗi ảnh", "number")}</div>
    <h3>Hình ảnh</h3><div class="grid">
      <div><label>Nguồn ảnh</label><select id="s-image_backend"><option value="comfyui" ${s.image_backend === "comfyui" ? "selected" : ""}>ComfyUI (model local)</option><option value="placeholder" ${s.image_backend === "placeholder" ? "selected" : ""}>Giả lập (chạy thử không cần GPU)</option></select></div>
      <div><label>Workflow (file trong thư mục workflows/)</label><select id="s-image_workflow">${S.workflows.map((w) => `<option ${w === s.image_workflow ? "selected" : ""}>${esc(w)}</option>`).join("")}</select></div>
      <div><label>Độ phân giải ảnh</label><select id="s-image_long_edge">${[[1344, "1344 x 768 (nhanh)"], [1920, "1920 x 1088 (nét hơn, chậm hơn khoảng 2 lần)"]].map(([v, t]) => `<option value="${v}" ${v === +s.image_long_edge ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      ${txt("comfy_url", "Địa chỉ ComfyUI")}${txt("comfy_dir", "Thư mục ComfyUI có sẵn (trống = tools/ComfyUI)")}${txt("comfy_extra_args", "Tham số thêm khi bật ComfyUI (vd --lowvram)")}
      ${chk("comfy_autostart", "Tự bật ComfyUI khi cần")}${txt("torch_index", "Bản PyTorch CUDA khi cài (cu128, cu126...)")}${secret("hf_token", "Hugging Face token (cho model cần đăng nhập)", "hf_...")}</div>
    <div class="muted" style="margin-top:6px">Workflow có sẵn: <b>qwen_image_2_1</b> (25 bước), <b>qwen_image_2_1_turbo</b> (8 bước), <b>qwen_image_2_1_bf16</b> (đủ độ chính xác, cần 24 GB), <b>flux3_klein</b> (16 bước) và <b>flux3_klein_base</b> (50 bước), <b>z_image_turbo</b> (card 12-16 GB). Tải model tương ứng ở tab Hệ thống. Muốn dùng model khác: dựng workflow trong ComfyUI, đặt <code>%PROMPT%</code> vào ô prompt, chọn Export (API) và lưu file .json vào thư mục <b>workflows/</b>.</div>
    <h3>Giọng đọc</h3><div class="grid">${txt("aivis_url", "AivisSpeech (tiếng Nhật)")}${txt("voicevox_url", "VOICEVOX (tiếng Nhật)")}${txt("openai_tts_url", "Server TTS OpenAI-compatible tuỳ chọn (vd http://127.0.0.1:8000/v1)")}${secret("openai_tts_key", "API key của server đó (nếu có)")}</div>
    <h3>Dựng video</h3><div class="grid">
      <div><label>Bộ mã hoá</label><select id="s-video_encoder">${[["auto", "Tự chọn (ưu tiên GPU)"], ["h264_nvenc", "GPU NVIDIA (NVENC)"], ["libx264", "CPU (x264)"]].map(([v, t]) => `<option value="${v}" ${v === s.video_encoder ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      ${txt("fps", "Khung hình/giây", "number")}${txt("crossfade", "Chuyển cảnh mờ (giây, 0 = cắt thẳng)", "number")}</div>
    <h3>Clip video AI cho cảnh nhấn</h3><div class="grid">
      <div><label>Workflow ảnh thành video</label><select id="s-video_workflow">${S.video_workflows.map((w) => `<option ${w === s.video_workflow ? "selected" : ""}>${esc(w)}</option>`).join("")}</select></div>
      <div><label>Độ phân giải clip</label><select id="s-clip_height">${[[480, "480p (nhanh)"], [720, "720p (nét hơn, chậm hơn nhiều)"]].map(([v, t]) => `<option value="${v}" ${v === +s.clip_height ? "selected" : ""}>${t}</option>`).join("")}</select></div></div>
    <div class="muted" style="margin-top:6px">Bật cho từng kênh ở mục Hiệu ứng (số cảnh nhấn mỗi video). Claude chọn cảnh và viết mô tả chuyển động.</div>
    <h3>Nhạc nền</h3><div class="grid">
      <div><label>Nguồn nhạc</label><select id="s-music_backend">${[["comfyui", "Sinh bằng AI (ACE-Step qua ComfyUI)"], ["library", "Lấy từ thư mục data/music"], ["none", "Không dùng nhạc"]].map(([v, t]) => `<option value="${v}" ${v === s.music_backend ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      <div><label>Workflow nhạc</label><select id="s-music_workflow">${S.music_workflows.map((w) => `<option ${w === s.music_workflow ? "selected" : ""}>${esc(w)}</option>`).join("")}</select></div>
      ${txt("music_volume", "Âm lượng nhạc nền (0-1)", "number")}</div>
    <h3>YouTube</h3>
    <div><label>Nội dung file client_secret.json (OAuth client loại "Desktop app" trong Google Cloud, bật YouTube Data API v3) ${s.youtube_client_secret_set ? '<span class="badge ok">đã lưu</span>' : ""}</label>
      <textarea id="s-youtube_client_secret" rows="3" placeholder='${s.youtube_client_secret_set ? "(để trống = giữ nguyên)" : '{"installed": {...}}'}'></textarea>
      <div class="muted">Dùng một project Google Cloud duy nhất cho mọi kênh; mỗi kênh đăng nhập riêng ở tab Kênh. Hạn mức mặc định khoảng 100 lượt upload mỗi ngày cho cả project.</div></div>
    <div class="row" style="margin-top:16px"><button class="btn primary fit" id="s-save">Lưu cài đặt</button><span></span></div></div>`;
  $("#s-save").onclick = () => act(async () => {
    const patch = {};
    document.querySelectorAll("#tab-settings [id^=s-]").forEach((e) => { const k = e.id.slice(2); if (k === "save") return; patch[k] = e.type === "checkbox" ? e.checked : e.type === "number" || ["image_long_edge", "clip_height"].includes(k) ? +e.value : e.value.trim(); });
    await api("/api/settings", "POST", patch);
    await loadState(); renderSettings();
  }, "Đã lưu.");
}

// ---------------------------------------------------------------------- boot
(async () => { await loadState(); await pollVideos(); show("videos"); setInterval(pollVideos, 3000); })();
