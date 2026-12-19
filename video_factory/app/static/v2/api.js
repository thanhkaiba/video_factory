/* Core state, API wrapper, formatting, and toast utilities for Studio v2 */
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const S = {
  settings: {},
  channels: [],
  videos: [],
  opportunities: [],
  platform_catalog: [],
  languages: {},
  engines: {},
  channel_defaults: {},
  api_providers: {},
  thumb_fonts: {},
  vietsub: {},
  ai: {},
  connections: {},
  loaded: false,
};

export const STATUS_META = {
  queued: ["Chờ lượt", ""],
  running: ["Đang chạy", "info"],
  uploading: ["Đang tải lên", "info"],
  script_review: ["Duyệt kịch bản", "warn"],
  refs: ["Cần ảnh mẫu", "warn"],
  music: ["Chọn nhạc", "warn"],
  gate: ["Chờ xác nhận", "warn"],
  review: ["Chờ duyệt cuối", "warn"],
  scheduled: ["Đã hẹn giờ", "primary"],
  published: ["Đã đăng", "ok"],
  error: ["Lỗi", "danger"],
  cancelled: ["Đã huỷ", ""],
};

export const WAITING_STATUSES = new Set(["review", "script_review", "refs", "music", "gate", "error"]);
export const ACTIVE_STATUSES = new Set(["running", "uploading"]);

export const STAGE_LABELS = {
  download: "Tải video nguồn",
  transcribe: "Nhận dạng lời nói",
  translate: "Dịch phụ đề",
  research: "Research web & dàn ý",
  script: "Viết & duyệt kịch bản",
  voice: "Tạo giọng đọc",
  frame: "Dàn cảnh & đồ hoạ",
  images: "Vẽ ảnh cảnh",
  clips: "Tạo clip AI",
  thumbnail: "Làm thumbnail",
  sfx: "Tiếng động",
  sound: "Nhạc nền & trộn âm",
  render: "Dựng video 1080p",
  check: "Kiểm tra file cuối",
};

export function toast(msg, kind = "info", ms = 3600) {
  const host = $("#toasts");
  if (!host) return;
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  host.appendChild(el);
  setTimeout(() => el.remove(), ms);
}

export async function api(path, method = "GET", body) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) {
    opts.body = body;
  } else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const j = await res.json();
      detail = j.detail || j.error || detail;
    } catch {}
    throw new Error(detail);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}

export async function runAction(fn, okMsg = "") {
  try {
    const r = await fn();
    if (okMsg) toast(okMsg, "ok");
    return r;
  } catch (e) {
    toast(e.message || String(e), "err", 5200);
    return null;
  }
}

export async function loadAll() {
  const [st, vids, opp] = await Promise.all([
    api("/api/state"),
    api("/api/videos"),
    api("/api/studio/opportunities").catch(() => ({ items: [] })),
  ]);
  Object.assign(S, st, {
    videos: Array.isArray(vids) ? vids : (vids.videos || []),
    opportunities: opp.items || [],
    loaded: true,
  });
}

export async function refreshLive() {
  const [vids, opp] = await Promise.all([
    api("/api/videos").catch(() => null),
    api("/api/studio/opportunities").catch(() => null),
  ]);
  if (vids) S.videos = Array.isArray(vids) ? vids : (vids.videos || []);
  if (opp?.items) S.opportunities = opp.items;
}

export const myChannels = () => (S.channels || []).filter((c) => !c.config?.handed_over);
export const channelById = (id) => (S.channels || []).find((c) => c.id === Number(id));
export const videosOf = (cid) => (S.videos || []).filter((v) => v.channel_id === Number(cid));
export const langName = (code) => S.languages?.[code]?.label || code || "";
export const fmtNum = (n) => {
  const x = Number(n || 0);
  if (x >= 1e6) return (x / 1e6).toFixed(1) + "M";
  if (x >= 1e3) return (x / 1e3).toFixed(1) + "K";
  return x.toLocaleString("vi-VN");
};
export const ago = (ts) => {
  if (!ts) return "—";
  const s = Math.max(0, Math.floor(Date.now() / 1000 - Number(ts)));
  if (s < 60) return "vừa xong";
  if (s < 3600) return `${Math.floor(s / 60)} phút trước`;
  if (s < 86400) return `${Math.floor(s / 3600)} giờ trước`;
  return `${Math.floor(s / 86400)} ngày trước`;
};

/** Push a specific channel/video/character/scene/clip to the Chrome Extension and focus Google Flow tab. */
export async function pushToFlowExtension({ cid = 0, vid = 0, tab = "scenes", scene_index = -1, slug = "", clip_id = "", auto_inject = true, flowUrl = "" } = {}) {
  try {
    await api("/api/ext/active", "POST", { cid, vid, tab, scene_index, slug, clip_id, auto_inject });
  } catch (e) {
    toast("Không đẩy được sang Extension: " + e.message, "err");
  }
  const base = (flowUrl || channelById(cid)?.config?.flow_url || "https://labs.google/fx/tools/flow").split("#")[0];
  const qs = new URLSearchParams();
  if (cid) qs.set("vf_cid", String(cid));
  if (vid) qs.set("vf_vid", String(vid));
  if (tab) qs.set("vf_tab", tab);
  if (scene_index >= 0) qs.set("vf_idx", String(scene_index));
  if (slug) qs.set("vf_slug", slug);
  if (clip_id) qs.set("vf_clip", clip_id);
  qs.set("vf_t", String(Date.now()));
  window.open(`${base}#${qs.toString()}`, "vf_google_flow");
  toast("Đã đẩy sang Google Flow + Chrome Extension! Kiểm tra prompt rồi bấm Tạo.", "ok", 4200);
}
