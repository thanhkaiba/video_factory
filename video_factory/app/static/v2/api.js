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

// ---- where a channel's viewers are: its flag and country, and its name in Vietnamese (owner, 2026-12-20)
// config.country (ISO code) when set, else from the channel's language; config.name_vi: the name's meaning
const LANG_COUNTRY = { vi: "VN", ja: "JP", de: "DE", ro: "RO", pl: "PL", ko: "KR", zh: "CN", fr: "FR", es: "ES", it: "IT",
  pt: "BR", ru: "RU", th: "TH", id: "ID", en: "US", hu: "HU", cs: "CZ", tr: "TR", nl: "NL" };
const COUNTRY_VI = { VN: "Việt Nam", JP: "Nhật Bản", DE: "Đức", RO: "Rumani", PL: "Ba Lan", KR: "Hàn Quốc", CN: "Trung Quốc",
  FR: "Pháp", ES: "Tây Ban Nha", IT: "Ý", BR: "Brazil", RU: "Nga", TH: "Thái Lan", ID: "Indonesia", US: "Mỹ", GB: "Anh",
  HU: "Hungary", CZ: "Séc", TR: "Thổ Nhĩ Kỳ", NL: "Hà Lan" };
// (Windows draws no emoji flags: small drawn ones, simple stripes; any other country shows its code)
const STRIPES = { DE: ["h", "#000", "#dd0000", "#ffce00"], RO: ["v", "#002b7f", "#fcd116", "#ce1126"], PL: ["h", "#fff", "#dc143c"],
  FR: ["v", "#0055a4", "#fff", "#ef4135"], IT: ["v", "#009246", "#fff", "#ce2b37"], RU: ["h", "#fff", "#0039a6", "#d52b1e"],
  NL: ["h", "#ae1c28", "#fff", "#21468b"], HU: ["h", "#ce2939", "#fff", "#477050"], ID: ["h", "#ce1126", "#fff"] };
export function channelCountry(ch) {
  const c = String(ch?.config?.country || "").toUpperCase();
  return c || LANG_COUNTRY[ch?.config?.language] || "";
}
export function flagSvg(code, h = 12) {
  const w = Math.round(h * 1.5);
  const box = (inner) => `<svg class="flag" width="${w}" height="${h}" viewBox="0 0 30 20" style="vertical-align:-1px;border-radius:2px;box-shadow:0 0 0 1px rgba(255,255,255,.18);flex:0 0 auto" aria-label="${code}">${inner}</svg>`;
  const s = STRIPES[code];
  if (s) {
    const [dir, ...cols] = s;
    const n = cols.length;
    return box(cols.map((c, i) => dir === "h" ? `<rect x="0" y="${(20 / n) * i}" width="30" height="${20 / n + 0.1}" fill="${c}"/>` : `<rect x="${(30 / n) * i}" y="0" width="${30 / n + 0.1}" height="20" fill="${c}"/>`).join(""));
  }
  if (code === "JP") return box('<rect width="30" height="20" fill="#fff"/><circle cx="15" cy="10" r="6" fill="#bc002d"/>');
  if (code === "VN") return box('<rect width="30" height="20" fill="#da251d"/><polygon fill="#ff0" points="15,4 16.4,8.3 21,8.3 17.3,11 18.7,15.4 15,12.7 11.3,15.4 12.7,11 9,8.3 13.6,8.3"/>');
  if (code === "CN") return box('<rect width="30" height="20" fill="#de2910"/><polygon fill="#ffde00" points="6,3 7,6 10,6 7.6,7.8 8.5,10.8 6,9 3.5,10.8 4.4,7.8 2,6 5,6"/>');
  if (code === "KR") return box('<rect width="30" height="20" fill="#fff"/><circle cx="15" cy="10" r="5" fill="#cd2e3a"/><path d="M10 10a5 5 0 0 0 10 0a2.5 2.5 0 0 0-5 0a2.5 2.5 0 0 1-5 0" fill="#0047a0"/>');
  return code ? `<span class="badge" style="font-size:10px;padding:0 4px">${code}</span>` : "";
}
export function countryLabel(ch, h = 12) {
  const c = channelCountry(ch);
  return c ? `<span class="ch-country" style="display:inline-flex;align-items:center;gap:5px;white-space:nowrap" title="Khán giả: ${esc(COUNTRY_VI[c] || c)}">${flagSvg(c, h)}<span>${esc(COUNTRY_VI[c] || c)}</span></span>` : "";
}
// the channel's name with its meaning in Vietnamese after it (not for a Vietnamese channel)
export function chanName(ch) {
  const vi = String(ch?.config?.name_vi || "").trim();
  return esc(ch?.name || "") + (vi && vi !== ch?.name ? ` <span class="ch-name-vi" style="color:var(--muted,#8a94a7);font-weight:400">(${esc(vi)})</span>` : "");
}
export function chanNameText(ch) {
  const vi = String(ch?.config?.name_vi || "").trim();
  return (ch?.name || "") + (vi && vi !== ch?.name ? ` (${vi})` : "");
}
