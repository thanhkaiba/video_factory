"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let S = { settings: {}, channels: [], engines: {}, workflows: [], videos: [] };
let tab = "home", openVideo = null, lastLog = 0, editChannel = null;
let route = { page: "home", cid: null, sub: "overview" }, listFilter = { cid: null, status: "" };

async function api(path, method = "GET", body) {
  if (window.VF_REMOTE) return window.VF_REMOTE.api(path, method, body);  // the cloud portal: the request goes to the worker through Firebase
  const opt = { method, headers: {} };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, opt);
  if (!r.ok) {
    let msg = r.statusText;
    try { const d = (await r.json()).detail; msg = typeof d === "string" ? d : d ? JSON.stringify(d).slice(0, 200) : msg; } catch {}
    if (r.status === 401 && path !== "/api/auth/me") loginScreen();
    const err = new Error(msg); err.status = r.status; throw err;
  }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
}
// One icon family (outline, 1.75 stroke). Icons next to visible text are decorative, so they are aria-hidden.
const ICONS = {
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  pencil: '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 6l3 3"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L11.5 6.8"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.5-1.5"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12.5h5"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 21V5M9 8h6M9 12h4"/>',
  news: '<rect x="3" y="4" width="15" height="16" rx="2"/><path d="M18 8h3v10a2 2 0 0 1-2 2M7 8h7M7 12h7M7 16h4"/>',
  bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z"/>',
  subs: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 12h4M13 12h4M7 15.5h8"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  heal: '<path d="M12 21s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.6-7 10-7 10z"/><path d="M12 10v5M9.5 12.5h5"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  back: '<path d="M19 12H5M12 19l-7-7 7-7"/>',
  chart: '<path d="M3 3v18h18"/><path d="M7 15l4-5 4 3 5-7"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  ok: '<circle cx="12" cy="12" r="9"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>',
  bad: '<circle cx="12" cy="12" r="9"/><path d="M15 9l-6 6M9 9l6 6"/>',
  off: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
  down: '<path d="M12 3v12M7 11l5 5 5-5M5 21h14"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  warn: '<path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/>',
  theme: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.7 1.6-1.5 0-.5-.2-.8-.4-1.1-.3-.3-.4-.6-.4-1 0-.8.7-1.4 1.5-1.4H16a5 5 0 0 0 5-5c0-4.4-4-8-9-8z"/><circle cx="7.5" cy="11" r="1.2"/><circle cx="10" cy="7" r="1.2"/><circle cx="14.5" cy="7" r="1.2"/><circle cx="17" cy="10.5" r="1.2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1z"/>',
  play: '<path d="M6 4l14 8-14 8z"/>',
  pause: '<path d="M7 4v16M17 4v16"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  like: '<path d="M7 11v9H4a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1z"/><path d="M7 11l4-8a2.5 2.5 0 0 1 2.5 2.5V9h5.2a2 2 0 0 1 2 2.4l-1.3 7a2 2 0 0 1-2 1.6H7"/>',
  comment: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.7A8 8 0 1 1 21 12z"/>',
  share: '<path d="M14 5l7 6-7 6v-4c-5 0-8 1.5-10 5 0-6 3-10 10-10z"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="M21 16l-5-5-8 8"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.5 4 5.6 4 9s-1.4 6.5-4 9c-2.6-2.5-4-5.6-4-9s1.4-6.5 4-9z"/>',
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
  pin: '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
  tower: '<path d="M12 12v9M8 21h8"/><circle cx="12" cy="10" r="2"/><path d="M7.8 14.2a6 6 0 0 1 0-8.4M16.2 5.8a6 6 0 0 1 0 8.4M5 17a10 10 0 0 1 0-14M19 3a10 10 0 0 1 0 14"/>',
  speed: '<path d="M4 18a9 9 0 1 1 16 0"/><path d="M12 14l4-6"/><circle cx="12" cy="14" r="1.5"/>',
  signal: '<path d="M4 20v-3M9 20v-7M14 20V9M19 20V4"/>',
  ram: '<rect x="2" y="7" width="20" height="9" rx="1.5"/><path d="M6 10v3M10 10v3M14 10v3M18 10v3M5 16v3M9 16v3M15 16v3M19 16v3"/>',
  disk: '<path d="M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3v12c0 1.7-3.6 3-8 3s-8-1.3-8-3z"/><path d="M4 6c0 1.7 3.6 3 8 3s8-1.3 8-3M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  gpu: '<rect x="2" y="6" width="20" height="11" rx="2"/><circle cx="8" cy="11.5" r="2.5"/><circle cx="16" cy="11.5" r="2.5"/><path d="M5 17v3M9 17v3"/>',
  zap: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
  bot: '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4M9 4h6M2 13v3M22 13v3"/><circle cx="9" cy="13.5" r="1.2"/><circle cx="15" cy="13.5" r="1.2"/><path d="M9.5 17h5"/>',
  plug: '<path d="M9 2v6M15 2v6M6 8h12v3a6 6 0 0 1-12 0zM12 17v5"/>',
  battery: '<rect x="2" y="7" width="17" height="10" rx="2"/><path d="M22 10.5v3M6 10.5v3M10 10.5v3"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
  key: '<circle cx="8" cy="15" r="4.5"/><path d="M11.2 11.8L20 3M16 7l3 3M13.5 9.5l2 2"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>',
  broom: '<path d="M19 3 12.5 9.5"/><path d="M9.6 9.2 14.8 14.4"/><path d="M14.8 14.4c-1 3.6-3.5 6.1-7.3 6.6-1.4.2-3.2.1-4.5-.3.3-1.3 1.2-2.6 2.4-3.4-1.4.1-2.3-.2-2.9-.6 2.3-1.3 3.6-3.8 3.6-6.1 1.8-1.4 4.6-1.5 6.5.4l2.2 3.4Z"/>',
  edit: '<path d="M4 20h4L19.5 8.5a2.1 2.1 0 0 0-3-3L5 17z"/><path d="M14.5 7.5l3 3"/>',
  flame: '<path d="M12 22a7 7 0 0 0 7-7c0-3-1.5-5-3-6.5-.3 2-1.5 3-2.5 3 .5-3-1-6.5-4.5-9.5.5 4-4 6.5-4 13a7 7 0 0 0 7 7z"/>',
  phone: '<rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18.5h2"/>',
  laptop: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 20h20"/>',
  box: '<path d="M3 8l9-5 9 5v8l-9 5-9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.7 1.6-1.5 0-.5-.2-.8-.4-1.1-.3-.3-.4-.6-.4-1 0-.8.7-1.4 1.5-1.4H16a5 5 0 0 0 5-5c0-4.4-4-8-9-8z"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="7.5" r="1"/><circle cx="16" cy="10" r="1"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.3-4.5L4 8.5M4 4v4.5h4.5M4 13a8 8 0 0 0 14.3 4.5l1.7-2M20 20v-4.5h-4.5"/>',
  sort: '<path d="M7 4v16M3.5 16.5L7 20l3.5-3.5M14 6h7M14 12h5M14 18h3"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.7a3.5 3.5 0 0 1 0 6.6M18 14.2a6 6 0 0 1 3.5 5.8"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  video: '<rect x="2.5" y="6" width="13" height="12" rx="2"/><path d="M15.5 10.5l6-3.5v10l-6-3.5z"/>',
  shorts: '<rect x="6.5" y="2.5" width="11" height="19" rx="3"/><path d="M10.5 9l4 3-4 3z"/>',
};
const icon = (name, cls = "") => `<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;
const note = (html, kind = "") => `<div class="note ${kind}">${icon(kind === "warn" ? "warn" : "info")}<div>${html}</div></div>`;
// An empty list. With the studio's characters loaded (waifu.js) the chosen one says it, her small portrait beside the
// line (kind: which line, e.g. "noChannels"); the plain sentence stays underneath, and is what a screen reader reads.
// the mascot pictures the 4090 and 5070 drew for the app (static/art/ui); a missing one just leaves no picture
const uiArt = (name, cls = "") => `<img class="ui-art ${cls}" src="/static/art/ui/${name}.webp" alt="" loading="lazy" decoding="async" onerror="this.remove()">`;
const emptyState = (text, action = "", kind = "", art = "") => {
  const v = window.VFVoice, line = (kind && v?.say?.(kind, {}, kind + text.length)) || "";
  return `<div class="empty${v && !art ? " gv-empty" : ""}">${art ? uiArt(art, "empty-art") : v?.face ? v.face() : icon("inbox")}${line ? `<p class="gv-line" aria-hidden="true">${esc(line)}</p>` : ""}<p>${text}</p>${action}</div>`;
};

// Toasts live in one polite live region. Success messages leave after a few seconds; errors stay until dismissed.
function toast(msg, ms = 4000, error = false) {
  const el = document.createElement("div");
  el.className = "toast" + (error ? " error" : "");
  el.innerHTML = `<span>${esc(msg)}</span>${error ? '<button aria-label="Đóng thông báo">×</button>' : ""}`;
  if (error) { el.setAttribute("role", "alert"); el.querySelector("button").onclick = () => el.remove(); } else setTimeout(() => el.remove(), ms);
  const box = $("#toasts");
  while (box.children.length > 3) box.firstChild.remove();
  box.appendChild(el);
}
// Runs an action started by a button: the button is disabled and shows a spinner until it finishes.
async function act(fn, okMsg) {
  const btn = lastBtn?.isConnected ? lastBtn : document.activeElement?.closest?.("button.btn");
  lastBtn = null;
  if (btn?.getAttribute("aria-busy") === "true") return;
  btn?.setAttribute("aria-busy", "true");
  if (btn) btn.disabled = true;
  try { await fn(); if (okMsg) toast(okMsg); } catch (e) { toast("Lỗi: " + e.message, 0, true); }
  finally { if (btn?.isConnected) { btn.removeAttribute("aria-busy"); btn.disabled = false; } }
}
let lastBtn = null;  // the button of the click being handled (Safari does not focus a clicked button)
document.addEventListener("click", (e) => { lastBtn = e.target.closest?.("button.btn") || null; }, true);
let dirty = false;  // a settings form has unsaved edits
// A question in the page itself, in place of the browser's own grey box (the portal's pages ask through the same one).
// vfDialog(html, okLabel, danger, withInput, value, noLabel) -> true / false, or with an input: the text / null.
// A real <dialog>: the keyboard stays inside it, Esc (or a click outside) means no, and the keyboard goes back to the
// button that asked. A question about deleting or cancelling starts on the safe answer and paints the other one red.
let dlgN = 0;
function vfDialog(html, okLabel, danger, withInput, value = "", noLabel = "", tri = false) {
  return new Promise((done) => {
    const opener = lastBtn?.isConnected ? lastBtn : document.activeElement, d = document.createElement("dialog"), id = "vf-dlg-" + ++dlgN;
    // "Huỷ" next to "Huỷ video" would be two buttons saying cancel: the way out is then named for what it keeps
    const no = noLabel || (/^Huỷ/i.test(okLabel || "") ? "Không, giữ lại" : "Huỷ");
    if (!d.showModal) return done(withInput ? window.prompt(html.replace(/<[^>]+>/g, ""), value) : window.confirm(html.replace(/<[^>]+>/g, "")));
    d.className = "vf-dlg"; d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(460px,calc(100vw - 32px));max-width:none";
    d.setAttribute("aria-labelledby", id);
    if (!withInput) d.setAttribute("role", "alertdialog");
    d.innerHTML = `<form method="dialog" class="card" style="margin:0">${withInput ? `<label for="dlg-in" id="${id}" style="font-size:15px;line-height:1.5;white-space:pre-line">${html}</label><input id="dlg-in" style="margin-top:10px" value="${esc(value)}" autocomplete="off">` : `<div id="${id}" style="font-size:15px;line-height:1.5;white-space:pre-line">${html}</div>`}
      <div class="vf-dlg-act" style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;margin-top:14px"><button type="button" class="btn" data-no>${esc(no)}</button><button class="btn ${danger ? "danger" : "primary"}" value="yes" data-yes>${esc(okLabel || "Đồng ý")}</button></div></form>`;
    document.body.appendChild(d);
    const input = d.querySelector("#dlg-in");
    let downOut = false;  // a click outside closes it only if it also began outside (text dragged out of the box does not)
    d.addEventListener("pointerdown", (ev) => { downOut = ev.target === d; });
    d.addEventListener("click", (ev) => { if (ev.target.closest("[data-no]")) d.close("no"); else if (ev.target === d && downOut) d.close(""); });
    d.addEventListener("keydown", (ev) => { if (ev.repeat && (ev.key === "Enter" || ev.key === " ")) ev.preventDefault(); });  // the key that opened the question, still held down
    d.addEventListener("close", () => {
      // tri: three answers. true = yes, false = the "no" button, null = left without answering (Esc, a click outside)
      const yes = d.returnValue === "yes", v = withInput ? (yes ? input.value : null) : tri && !yes && d.returnValue !== "no" ? null : yes;
      d.remove();
      if (opener?.isConnected) try { opener.focus({ preventScroll: true }); } catch {}
      lastBtn = opener?.closest?.("button.btn") || null;  // act() marks the button that asked as busy, not the dialog's own
      done(v);
    });
    d.showModal();
    (input || d.querySelector(danger ? "[data-no]" : "[data-yes]")).focus(); if (input) input.select();
  });
}
// sure(text) -> true / false. With no label given, the yes-button is named after what the question starts with.
const SURE_WORDS = [[/^Xoá/, "Xoá", true], [/^Ngắt/, "Ngắt kết nối", true], [/^Dừng/, "Dừng", true], [/^Tạm dừng/, "Tạm dừng", false], [/^Cập nhật|^Tải và cài/, "Cập nhật", false], [/^Tải|^Cài/, "Tải về", false]];
const sure = (text, okLabel, danger, noLabel = "", tri = false) => { const w = okLabel ? null : SURE_WORDS.find(([re]) => re.test(text)); return vfDialog(esc(text), okLabel || w?.[1], danger ?? !!w?.[2], false, "", noLabel, tri); };
const leaveOk = async () => !dirty || sure("Bạn có thay đổi chưa lưu. Rời trang và bỏ các thay đổi này?", "Rời trang", true, "Ở lại");
window.addEventListener("beforeunload", (e) => { if (dirty) e.preventDefault(); });

const STATUS = {
  queued: ["Đang chờ", ""], script_review: ["Chờ duyệt kịch bản", "warn"], refs: ["Chờ bạn: ảnh tham khảo", "warn"], music: ["Chờ duyệt nhạc", "warn"], gate: ["Dừng chờ bạn duyệt", "warn"], running: ["Đang làm", "run"], review: ["Chờ duyệt", "warn"], uploading: ["Đang upload", "run"],
  scheduled: ["Đã hẹn giờ", "ok"], published: ["Đã đăng", "ok"], error: ["Lỗi", "bad"], cancelled: ["Đã huỷ", ""],
};
const ORDER = ["research", "script", "frame", "images", "thumbnail", "voice", "clips", "sfx", "sound", "render"];
const VORDER = ["download", "transcribe", "translate", "thumbnail", "render"];  // stages of a Vietsub video
const orderOf = (v) => (VORDER.includes(v.stage) || v.meta?.source ? VORDER : ORDER);
const STAGE = { download: "tải video nguồn", transcribe: "nhận dạng lời nói", translate: "dịch phụ đề", research: "AI chọn chủ đề, tìm hiểu hoặc lên dàn ý", script: "viết và duyệt kịch bản", voice: "đọc giọng", frame: "dựng khung (dàn cảnh, kịch bản hình ảnh)", images: "sinh ảnh", sheets: "duyệt ảnh mẫu", clips: "tạo clip AI", thumbnail: "làm thumbnail", sfx: "làm tiếng động", sound: "làm nhạc nền và trộn âm", render: "dựng video", check: "kiểm tra file video" };
const MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"];
// the picture's camera move, shown as an icon (owner, 2026-12-09: the names meant nothing)
const MOTION_ICON = { zoom_in: "🔍＋", zoom_out: "🔍－", pan_left: "⬅️", pan_right: "➡️", pan_up: "⬆️", pan_down: "⬇️" };
const MOTION_TIP = { zoom_in: "Phóng to dần", zoom_out: "Thu nhỏ dần", pan_left: "Lia sang trái", pan_right: "Lia sang phải", pan_up: "Lia lên", pan_down: "Lia xuống" };
// how a line is read (script.DELIVERIES): the voice picks its recording of that feeling
const FEELS = [["", "😐", "Bình thường"], ["soft", "🙂", "Nhẹ nhàng"], ["tender", "🥰", "Âu yếm"], ["whispers", "🤫", "Thì thầm"],
  ["curious", "🤔", "Tò mò"], ["playful", "😜", "Tinh nghịch"], ["laughs", "😄", "Cười"], ["excited", "🤩", "Phấn khích"],
  ["tense", "😬", "Căng thẳng"], ["scared", "😱", "Sợ hãi"], ["sad", "😢", "Buồn"], ["sighs", "😮‍💨", "Thở dài"], ["crying", "😭", "Khóc"],
  ["loud", "📢", "To"], ["shouts", "🗣️", "Hét"], ["angry", "😠", "Giận"]];
const PACES = [["slow", "🐢", "Chậm"], ["normal", "🚶", "Vừa"], ["fast", "⚡", "Nhanh"]];
// the 5070's drawn icons (static/art/feel), the emoji while one is missing
const feelArt = (name, emoji) => `<img src="/static/art/feel/${name}.webp" alt="" width="40" height="40" onerror="this.outerHTML='<i>${emoji}</i>'">`;
const feelFace = (v) => { const [k, e, t] = FEELS.find((f) => f[0] === (v || "")) || FEELS[0]; return `${feelArt(k || "plain", e)}<span>${t}</span>`; };
const feelBox = (who, val, k) => `<span class="feel"><b>${who}</b><button type="button" class="feel-btn" aria-label="Cảm xúc của ${who}">${feelFace(val)}</button><input class="s-feel" data-k="${k}" value="${esc(val || "")}" hidden></span>`;
function feelRow(s) {
  const sp = Array.isArray(s.speech) ? s.speech : [];
  const boxes = sp.map((x, k) => feelBox(esc(x.who), x.delivery, k));
  if (!sp.length || s.delivery) boxes.unshift(feelBox("Người kể", s.delivery, -1));
  const pace = s.pace || "normal";
  // the director gives every scene its pace, feelings and who reads each quoted line; before that "Bình thường" is only a blank
  const notYet = !("pace" in s) && !("delivery" in s) && !sp.length;
  return `${notYet ? '<div class="muted feel-wait">Đạo diễn chưa chọn ai đọc và cảm xúc cho cảnh này (chọn ở bước "đạo diễn chọn hình ảnh"). Muốn tự chọn thì bấm vào ô dưới.</div>' : ""}<div class="feels">${boxes.join("")}<span class="feel"><b>Nhịp</b><span class="pace-seg" role="radiogroup" aria-label="Nhịp đọc">${PACES.map(([v, e, t]) => `<button type="button" data-pace="${v}" class="${v === pace ? "on" : ""}" aria-label="${t}" title="${t}">${feelArt("pace_" + v, e)}</button>`).join("")}</span><input class="s-pace" value="${pace}" hidden></span></div>`;
}
// a tap on a feeling opens the grid of all sixteen; a tap in the grid picks it; a pace button picks the pace
function feelClick(b) {
  const wrap = b.closest(".feel");
  if (b.classList.contains("feel-btn")) {
    const was = wrap.querySelector(".feel-pop");
    document.querySelectorAll(".feel-pop").forEach((x) => x.remove());
    if (was) return;
    const cur = wrap.querySelector(".s-feel").value;
    b.insertAdjacentHTML("afterend", `<div class="feel-pop">${FEELS.map(([v]) => `<button type="button" data-feel="${v}" class="${v === cur ? "on" : ""}">${feelFace(v)}</button>`).join("")}</div>`);
  } else if (b.dataset.feel !== undefined) {
    wrap.querySelector(".s-feel").value = b.dataset.feel;
    wrap.querySelector(".feel-btn").innerHTML = feelFace(b.dataset.feel);
    b.closest(".feel-pop").remove();
    modalDirty = true;
  } else if (b.dataset.pace) {
    wrap.querySelector(".s-pace").value = b.dataset.pace;
    wrap.querySelectorAll("[data-pace]").forEach((x) => x.classList.toggle("on", x === b));
    modalDirty = true;
  }
}
// the owner's review stops (gates.py): the open one with its countdown, or the next one's estimate
const mmssLeft = (t) => { const s = Math.max(0, Math.round(t - Date.now() / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
function gateLine(v) {
  const g = v.meta?.gate, nx = v.meta?.next_gate, sw = v.meta?.step_wait?.step;
  if (sw && v.status === "gate") return `<div class="vstep" role="status">Video đang đợi bạn cho chạy bước <b>${esc(STEP_TITLE[sw] || sw)}</b>: bấm <b>Chọn máy & chạy</b>, xem lại bước trước, chọn máy rồi bấm "Chạy bước này".</div>`;
  if (g && !g.stopped && ["running", "queued"].includes(v.status)) return `<div class="vstep gate-on" role="status">Đến lượt bạn duyệt: <b>${esc(g.title)}</b> · máy GPU đang chờ, tự dừng sau <span data-count-to="${g.deadline}">${mmssLeft(g.deadline)}</span></div>`;
  if (g && g.stopped && v.status === "gate" && ["board", "previz"].includes(g.step)) return `<div class="vstep" role="status">Chờ bạn duyệt <b>${g.step === "previz" ? "bản dựng thử với nhân vật" : "kịch bản hình ảnh"}</b>: <a href="#/review/${v.id}/board">mở kịch bản</a>.</div>`;
  if (g && g.stopped && v.status === "gate") return `<div class="vstep" role="status">Dừng ở bước duyệt <b>${esc(g.title)}</b> (${esc(g.why || "")}): mở video để duyệt, app chạy tiếp.</div>`;
  if (nx && ["running", "queued"].includes(v.status) && nx.at > Date.now() / 1000 - 600) return `<div class="vstep muted" role="status">Lượt duyệt tới: ${esc(nx.title)} · khoảng <span data-count-to="${nx.at}">${mmssLeft(nx.at)}</span> nữa (ước tính)</div>`;
  return "";
}
function gateCard(v) {
  const g = v.meta?.gate;
  if (!g || !["running", "queued", "gate"].includes(v.status)) return "";
  if (g.step === "previz")   // the same board, with the characters' own pictures in the 3D places
    return `<div class="card gate"><b>Đã dựng thử ${(g.items || []).length} cảnh với ảnh thật của nhân vật trong bối cảnh 3D: mời bạn xem trước khi vẽ.</b>
      <p class="muted">Mỗi cảnh có ảnh model sẽ nhận (đúng góc trước/sau/trái/phải, ảnh nền đúng giờ và trạng thái) và độ tự tin của đạo diễn. Góp ý cảnh nào thì đạo diễn dàn lại cảnh đó.</p>
      <div class="row"><a class="btn primary" href="#/review/${v.id}/board">Mở bản dựng thử</a></div></div>`;
  if (g.step === "board")   // the storyboard: read on its own page (review.js), panel by panel
    return `<div class="card gate"><b>Đạo diễn đã dàn xong ${(g.items || []).length} cảnh: mời bạn duyệt kịch bản hình ảnh.</b>
      <p class="muted">Video đứng chờ đến khi bạn duyệt, không giữ máy GPU. Góp ý hay khoanh vùng trên cảnh nào thì đạo diễn dàn lại cảnh đó rồi mời bạn xem lại.</p>
      <div class="row"><a class="btn primary" href="#/review/${v.id}/board">Mở kịch bản hình ảnh</a></div></div>`;
  const items = (g.items || []).map((it) => {
    const pics = (it.pics || []).map((p) => `<figure class="gpic"><a href="${p.url}" target="_blank"><img src="${/^\/files\//.test(p.url) ? p.url.replace(/^\/files\//, "/thumb/").replace(/\?t=/, "?w=480&t=").replace(/^([^?]*)$/, "$1?w=480") : p.url}" loading="lazy" decoding="async" alt="${esc(p.label || it.title)}"></a>${p.label ? `<figcaption>${esc(p.label)}</figcaption>` : ""}</figure>`).join("");
    const media = pics + (it.video ? `<video src="${it.video}" controls preload="none" class="gvid"></video>` : "") + (it.audio ? `<audio src="${it.audio}" controls preload="none"></audio>` : "");
    const boxes = (it.kinds || [""]).map((k) => `<input class="gnote" data-gk="${esc(k ? `${it.id}/${k}` : it.id)}" placeholder="${k === "voice" ? "Góp ý giọng (trống = ổn)" : k === "image" ? "Góp ý ảnh (trống = ổn)" : "Góp ý (trống = ổn)"}">`).join("");
    return `<div class="gitem"><b>${esc(it.title)}</b>${it.text ? `<div class="muted">${esc(it.text)}</div>` : ""}<div class="gmedia">${media}</div>${boxes}</div>`;
  }).join("");
  const head = g.stopped ? `Video dừng ở bước duyệt: ${esc(g.title)} (${esc(g.why || "")}). Máy GPU đã trả; duyệt bây giờ thì app thuê máy lại và chạy tiếp.`
    : `Đến lượt bạn duyệt: ${esc(g.title)} · máy GPU đang chờ, tự dừng sau <span data-count-to="${g.deadline}">${mmssLeft(g.deadline)}</span>`;
  // the stops of the scenes (pictures and voices, clips, and those added later per step) are best reviewed on the scene page
  const scenePage = { pictures: "images", clips: "clips", voice: "voice", sound: "sound", images: "images" }[g.step];
  return `<div class="card gate" data-step="${esc(g.step)}" data-opened="${g.opened}"><b>${head}</b>${scenePage ? `<div class="row gate-open"><a class="btn primary fit" href="#/review/${v.id}?step=${scenePage}">Mở trang duyệt từng cảnh</a>${["pictures", "clips"].includes(g.step) ? `<a class="btn fit" href="#/duyet/${v.id}">Duyệt nhanh (vuốt)</a>` : ""}<span class="muted">nghe giọng, xem ảnh lớn, so với bản trước, đánh dấu cảnh cần làm lại</span></div>` : ""}<p class="muted">${["pictures", "clips"].includes(g.step) ? `Ô nào có góp ý thì app sửa theo góp ý rồi tự đi tiếp${g.step === "pictures" ? "; ảnh vẽ lại sẽ hỏi lại bạn" : ""}. Góp ý chỉ dùng cho cảnh đó, không thành luật chung của kênh (muốn thành luật: dùng Duyệt nhanh, tích “Học thành luật chung”).` : "Ô nào có góp ý thì app sửa theo góp ý rồi tự đi tiếp, không hỏi lại. Góp ý cũng được ghi để lần sau tránh."}</p>
    <div class="gitems">${items}</div>
    <div class="row"><button class="btn primary" id="g-go">Duyệt và đi tiếp</button>${g.stopped ? "" : '<button class="btn danger" id="g-stop">Dừng (trả GPU)</button>'}</div></div>`;
}
async function gateSend(id, action) {
  const notes = {}, card = document.querySelector(".card.gate");
  document.querySelectorAll(".gnote").forEach((el) => { if (el.value.trim()) notes[el.dataset.gk] = el.value.trim(); });
  try {   // the stop the page showed: an answer to one that has since closed is refused (409), never given to the next one
    await api(`/api/videos/${id}/gate`, "POST", { action, notes, step: card?.dataset.step || "", opened: card ? +card.dataset.opened : null });
  } finally {
    modalDirty = false;   // the notes were typed in this card: they must not stop the page showing the next stop
    gateShown = "";
    if (openVideo === id) await drawDetail();
  }
  toast(action === "stop" ? "Đã dừng: video chờ ở bước này, máy GPU được trả." : Object.keys(notes).length ? `Đã gửi ${Object.keys(notes).length} góp ý: app sửa rồi tự đi tiếp.` : "Đã duyệt: app đi tiếp.");
}
let gateShown = "";
// The stops before each step (app/steps.py): "Bước tiếp theo" with what the last step made, the machine for the next
// one (online, engine installed, estimate) and the video's auto switch
const STEP_TITLE = { topic: "Chủ đề", script: "Kịch bản", voice: "Giọng", frame: "Dựng khung", images: "Ảnh", clips: "Clip", sfx: "Tiếng động", sound: "Nhạc nền", render: "Ghép video", thumb: "Thumbnail+Short", publish: "Đăng" };
const STEP_ART = { frame: "board", thumb: "short", sfx: "sound" };
const stepArt = (k) => `/static/art/steps/${STEP_ART[k] || k}.webp`;
const STEP_STATE = { done: ["xong", "ok"], running: ["đang chạy", "run"], queued: ["chờ lượt", ""], confirmed: ["đã cho chạy", ""], waiting: ["chờ bạn", "warn"], skip: ["không có", ""], todo: ["", ""] };
const stepWaitKey = (v) => (v.meta?.steps ? `${v.meta.step_wait?.step || ""}:${!!v.meta.steps_auto?.on}` : "");
let stepsShown = "";
const fmtH = (h) => (h == null ? "" : h < 0.1 ? "< 6 phút" : h < 1 ? `~${Math.round(h * 60)} phút` : `~${Math.round(h * 10) / 10} giờ`);
// a peer is named by its graphics card ("RTX 5070"), the way the owner calls it; its host name under it
const optName = (o) => (o.kind === "local" ? "Máy này" : o.kind === "rent" ? "GPU thuê" : o.gpu ? o.gpu.replace(/^RTX\s*/, "").replace(/\s*Laptop$/, "") : o.label);
// one short line under a machine: why it cannot, else free/busy, time, money
const optSub = (o) => {
  if (!o.ok) return o.why || "không dùng được";
  const bits = [];
  if (o.kind === "peer") bits.push(o.free ? "rảnh" : "bận");
  if (o.kind === "rent") bits.push(o.online ? "đang bật" : "phải thuê");
  if (o.hours != null) bits.push(fmtH(o.hours));
  if (o.usd != null) bits.push(o.usd ? estUsd(o.usd) : "miễn phí");
  return bits.join(" · ");
};
const RAIL_T = { frame: "Khung", sfx: "Tiếng động", sound: "Nhạc", render: "Ghép", thumb: "Short" };
const optLabel = (opts, id) => opts.find((o) => o.id === id)?.label || (id === "rent" ? "GPU thuê" : id === "local" ? "máy này" : String(id || "").replace(/^peer:/, ""));
// The video's steps (app/steps.py). At a stop the owner first reviews what the step before made, big and in the
// middle (the topic and why, the script's title, hook and chapters, pictures, the video...), approves it, and only then
// picks the machine for the next step (owner, 2026-12-09). Few words.
function reviewBody(sm, vid) {
  const k = sm.step;
  if (k === "topic") return `<div class="rv-topic">${esc(sm.topic || "")}</div>
    <div class="rv-why"><b>Vì sao chọn</b><p id="rv-why-text">${sm.why ? esc(sm.why) : '<span class="muted">Đạo diễn đang viết…</span>'}</p></div>
    ${sm.has_outline ? `<details class="rv-more"><summary>Dàn ý</summary><div class="rv-outline">${esc(sm.outline)}</div></details>` : '<div class="sp-warn">Bước này chưa có dàn ý.</div>'}`;
  if (k === "script") return `<div class="rv-topic">${esc(sm.title || "")}</div>
    ${sm.hook ? `<blockquote class="rv-hook">${esc(sm.hook)}</blockquote>` : ""}
    ${sm.about ? `<p class="rv-about">${esc(sm.about)}</p>` : ""}
    ${(sm.chapters || []).length ? `<ol class="rv-chapters">${sm.chapters.map((c) => `<li><span>${esc(c.title)}</span><small>${c.scenes} cảnh</small></li>`).join("")}</ol>` : ""}
    <div class="rv-facts">${sm.scenes || 0} cảnh${sm.minutes ? ` · ~${sm.minutes} phút` : ""}</div>`;
  if (k === "images" || k === "clips") return `${(sm.pics || []).length ? `<div class="rv-pics">${sm.pics.map((u) => `<img src="${u}" alt="" loading="lazy" decoding="async">`).join("")}</div>` : ""}
    <div class="rv-facts">${k === "clips" ? `${sm.clips || 0} clip` : `${sm.scenes || 0} cảnh`}</div>`;
  if (k === "voice" || k === "sfx" || k === "sound") return `<div class="rv-facts">${sm.scenes || 0} cảnh · nghe từng cảnh trước khi duyệt</div>`;
  if (k === "frame") return `<div class="rv-facts">${sm.scenes || 0} cảnh · ${sm.places || 0} bối cảnh</div>`;
  if (k === "render") return sm.video ? `<video class="rv-video" src="${sm.video}" controls preload="metadata" playsinline></video>` : "";
  if (k === "thumb") return `${sm.thumb ? `<img class="rv-thumb" src="${sm.thumb}" alt="Ảnh bìa">` : ""}${sm.short ? `<video class="rv-short" src="${sm.short}" controls preload="none" playsinline></video>` : ""}`;
  return "";
}
const dvOpen = new Set();   // the video page's folded cards the owner opened (Tiêu đề, Ảnh bìa, Nhật ký)
// the 3D way's parts of the step being made (owner, 2026-12-10: "Phần step này nên chi tiết hơn cho 3d"): each one
// done / now / not yet, with its count and how many were made again
function partsList(parts) {
  if (!(parts || []).length) return "";
  const n = (p) => p.total ? `${p.done}/${p.total}` : p.state === "done" ? "xong" : "";
  return `<ol class="sp-parts" aria-label="Các phần của bước này">${parts.map((p) => `<li class="${p.state}">
    <span class="spp-dot" aria-hidden="true">${p.state === "done" ? "✓" : ""}</span><span class="spp-t">${esc(p.title)}</span>
    <small class="spp-n">${[n(p), p.redo ? `làm lại ${p.redo}` : ""].filter(Boolean).join(" · ")}${p.state === "now" ? '<span class="sr-only"> (đang làm)</span>' : ""}</small></li>`).join("")}</ol>`;
}
// the scene-by-scene pages of what the steps made so far, always there (owner, 2026-12-10: "Làm sao để tìm đc các
// trang này ... nếu kb link" - the links only showed while a step waited for review, and an AI-reviewed video never did)
const SEE = { frame: ["Kịch bản hình ảnh", "/board"], voice: ["Giọng", "?step=voice"], images: ["Ảnh", "?step=images"],
  clips: ["Clip", "?step=clips"], sfx: ["Tiếng động", "?step=sound"], sound: ["Nhạc nền", "?step=sound"], render: ["Bản ghép", "?step=final"] };
function seeLinks(s, shown) {
  const on = shown.filter((x) => SEE[x.key] && ["done", "running"].includes(x.state));   // (a step confirmed ahead has made nothing yet)
  // the timeline (owner, 2026-12-13): every shot, picture, clip and sound of the video in one editor, from the script on
  const tl = `<a class="chip-link" href="/timeline/${s.video}" target="_blank" rel="noopener">🎞 Timeline</a>`;
  if (!on.length) return s.video ? `<nav class="sp-see" aria-label="Xem từng cảnh"><span>Xem:</span>${tl}</nav>` : "";
  return `<nav class="sp-see" aria-label="Xem từng cảnh"><span>Xem từng cảnh:</span>${tl}${on.map((x) => `<a class="chip-link" href="#/review/${s.video}${SEE[x.key][1]}">${SEE[x.key][0]}</a>`).join("")}</nav>`;
}
function stepsPanel(s, v) {
  const w = s.waiting, auto = !!s.auto?.on;
  const shown = s.steps.filter((x) => x.state !== "skip");
  const run = shown.find((x) => ["running", "queued", "confirmed"].includes(x.state));
  const prev = w?.prev || {};
  const reviewing = !!(w && prev.step && !prev.approved);
  const cur = reviewing ? prev.step : (w?.step || run?.key);
  const rail = shown.map((x) => {
    const st = reviewing && x.key === prev.step ? "wait" : x.key === w?.step && !reviewing ? "wait" : x.state === "done" ? "done" : x.key === run?.key ? "now" : "";
    return `<li class="${st}" title="${esc(x.title)}${x.machine_label ? " · " + esc(x.machine_label) : ""}"><span class="sr-dot">${st === "done" ? "✓" : ""}</span><span class="sr-t">${esc(RAIL_T[x.key] || x.title)}</span></li>`;
  }).join("");
  let hero, body = "";
  if (reviewing) {
    const rv = prev.review || {};
    hero = `<div class="sp-kicker">Duyệt</div><div class="sp-title">${esc(prev.title)}</div>`;
    body = `<div class="rv-box">${reviewBody(prev.summary || { step: prev.step }, v?.id)}</div>
      <div class="rv-acts"><button class="btn primary sp-go" id="st-ok" data-step="${esc(prev.step)}">Duyệt ${esc(prev.title)}</button>
      ${rv.href ? `<a class="btn sp-more" href="${rv.href}">${["voice", "sfx", "sound"].includes(prev.step) ? "Nghe" : "Xem"} từng cảnh ›</a>` : ""}</div>
      ${prev.marks ? `<div class="sp-warn">${prev.marks} cảnh bạn đánh dấu sẽ được làm lại trước.</div>` : ""}`;
  } else if (w) {
    hero = `<div class="sp-kicker">${prev.step ? `✓ Đã duyệt ${esc(prev.title)} · ` : ""}Bước tiếp</div><div class="sp-title">${esc(w.title)}</div>`;
    if (w.step === "publish") body = `<button class="btn primary sp-go" id="st-run" data-step="publish" data-m="local">Đăng video</button>`;
    else {
      const opts = w.options || [], ref = w.refused || {};
      // nothing is chosen for the owner: the Xưởng's machine is only marked "gợi ý" (owner, 2026-12-09: "tôi bấm chạy
      // giọng mà máy không hỏi là chạy ở đâu" - the voice ran on the 5070 the channel's Xưởng named, pre-checked)
      const hint = (opts.find((o) => o.id === w.default && o.ok) || {}).id;
      body = `${(ref.problems || []).length ? `<div class="sp-warn">${esc(optLabel(opts, ref.machine))} chưa chạy được: ${ref.problems.map(esc).join("; ")}</div>` : ""}
        <div class="sp-ask">Chạy ở máy nào?</div>
        <div class="sp-machines" role="radiogroup" aria-label="Chạy ở máy nào">${opts.map((o) => `<label class="sp-m${o.ok ? "" : " off"}"${o.problems?.length ? ` title="${esc(o.problems.join("\n"))}"` : ""}>
          <input type="radio" name="st-m" value="${esc(o.id)}" ${o.ok ? "" : "disabled"}>
          ${uiArt(o.id === "local" ? "m_local" : o.id === "rent" ? "m_rent" : "m_peer", "sp-m-art")}<b>${esc(optName(o))}${o.id === hint ? ' <span class="sp-hint">gợi ý</span>' : ""}</b><small>${esc(optSub(o))}</small></label>`).join("")}</div>
        <button class="btn primary sp-go" id="st-run" data-step="${esc(w.step)}" disabled>Chọn máy để chạy ${esc(w.title)}</button>`;
    }
  } else if (run) {
    hero = `<div class="sp-kicker"><span class="sp-pulse" aria-hidden="true"></span>Đang làm</div><div class="sp-title">${esc(run.title)}</div><div class="sp-sub">${esc(run.machine_label || "")}</div>`;
    body = partsList(run.parts);
  } else {
    const all = shown.every((x) => x.state === "done");
    hero = `<div class="sp-kicker">${all ? "Xong" : "Chưa chạy"}</div><div class="sp-title">${all ? "Đủ các bước" : esc(shown.find((x) => x.state !== "done")?.title || "")}</div>`;
  }
  return `<div class="card steps-card${reviewing ? " reviewing" : ""}">
    <ol class="sp-rail">${rail}</ol>
    ${seeLinks(s, shown)}
    <div class="sp-now">${cur ? `<img class="steps-art" src="${stepArt(cur)}" alt="" width="88" height="88" onerror="this.remove()">` : ""}<div class="sp-hero">${hero}</div></div>
    ${body}
    <label class="sp-auto"><span><b>Tự chạy</b><small>${auto ? "Đang bật: không dừng chờ bạn" : "Tắt: dừng trước mỗi bước"}</small></span>
      <input type="checkbox" role="switch" id="st-auto" ${auto ? "checked" : ""}><i aria-hidden="true"></i></label>
  </div>`;
}
// the episode's characters and their sheets: portrait and the four views, each one there or still to be drawn
const CAST_VIEWS = [["portrait", "Chân dung"], ["front", "Toàn thân"], ["left", "Trái"], ["right", "Phải"], ["back", "Sau"]];
async function loadCast(id) {
  const el = $("#d-cast");
  if (!el) return;
  let d; try { d = await api(`/api/videos/${id}/cast`); } catch { el.innerHTML = ""; return; }
  if (!el.isConnected) return;
  const full = d.cast.filter((c) => CAST_VIEWS.every(([k]) => c.have[k])).length;
  if ($("#d-cast-n")) $("#d-cast-n").textContent = `${full}/${d.cast.length} đủ ảnh`;
  const src = (c, k) => `/api/channels/${d.channel}/cast/${encodeURIComponent(c.slug)}${k === "portrait" ? "" : `/view/${k}`}.jpg?t=${c.at}`;
  el.innerHTML = d.cast.length ? `<ul class="ep-cast">${d.cast.map((c) => {
    const n = CAST_VIEWS.filter(([k]) => c.have[k]).length;
    const st = !c.slug ? ["Chưa có trong kênh", ""] : n === CAST_VIEWS.length ? [c.ok ? "Đủ ảnh, đã kiểm" : "Đủ ảnh", "ok"] : n ? [`${n}/${CAST_VIEWS.length} ảnh`, "warn"] : ["Chưa vẽ", ""];
    return `<li><div class="ep-head"><b>${esc(c.name)}</b><span class="badge ${st[1]}">${st[0]}</span></div>
      <div class="ep-views">${CAST_VIEWS.map(([k, l]) => `<figure>${c.have[k] ? `<a href="${src(c, k)}" target="_blank" rel="noopener"><img src="${src(c, k)}" alt="${esc(c.name)}, ${l.toLowerCase()}" loading="lazy" decoding="async"></a>` : '<div class="ep-empty" aria-hidden="true"></div>'}<figcaption>${l}</figcaption></figure>`).join("")}</div></li>`;
  }).join("")}</ul>` : '<div class="muted">Tập này chưa có nhân vật nào được vẽ.</div>';
}
async function loadSteps(id, v) {
  const el = $("#d-steps");
  if (!el) return;
  let s;
  try { s = await api(`/api/videos/${id}/steps`); } catch { el.innerHTML = ""; return; }
  if (!el.isConnected || !s.stepwise) { el.innerHTML = ""; return; }
  el.innerHTML = stepsPanel(s, v);
  const on = el.querySelector(".sp-rail .wait, .sp-rail .now");
  if (on) on.scrollIntoView({ block: "nearest", inline: "center" });
  const sm = s.waiting?.prev?.summary;
  if (sm?.step === "topic" && !sm.why && $("#rv-why-text")) {   // the director's reason, written once and kept
    api(`/api/videos/${id}/steps/why`).then((r) => { const t = $("#rv-why-text"); if (t) t.textContent = r.why || "Chưa có lý do."; })
      .catch((e) => { const t = $("#rv-why-text"); if (t) t.textContent = e.message; });
  }
  if ($("#st-ok")) $("#st-ok").onclick = (e) => act(async () => {
    const step = e.currentTarget.dataset.step;
    await api(`/api/videos/${id}/steps/approve`, "POST", { step });
    await drawDetail();
  });
  el.querySelectorAll('input[name="st-m"]').forEach((r) => { r.onchange = () => {   // the run button wakes once a machine is picked
    const b = $("#st-run"), o = r.closest(".sp-m")?.querySelector("b")?.firstChild?.textContent?.trim() || "";
    if (b) { b.disabled = false; b.textContent = `Chạy ${STEP_TITLE[b.dataset.step] || ""} trên ${o}`; }
  }; });
  if ($("#st-run")) $("#st-run").onclick = (e) => act(async () => {
    const step = e.currentTarget.dataset.step, machine = e.currentTarget.dataset.m || el.querySelector('input[name="st-m"]:checked')?.value;
    if (!machine) throw new Error("Chọn máy trước.");
    if (machine === "rent" && !(await sure(`Chạy ${STEP_TITLE[step]} trên GPU thuê? Tính tiền theo giờ, kể cả lúc khởi động máy.`, "Thuê và chạy"))) return;
    await api(`/api/videos/${id}/steps/run`, "POST", { step, machine });
    toast(`Đang chạy: ${STEP_TITLE[step]}.`);
    await pollVideos(); await drawDetail();
  });
  $("#st-auto").onchange = (e) => act(async () => {
    const on = e.target.checked, r = s.remaining;
    const cost = r ? `Ước tính ${fmtH(r.hours)}, GPU thuê ${estUsd(r.gpu_usd || 0)}, AI/API ${estUsd(r.api_usd || 0)}.` : "";
    if (on && !(await sure(`Các bước còn lại chạy liền, không ai duyệt ở giữa. ${cost}`, "Bật tự chạy", true))) { e.target.checked = false; return; }
    await api(`/api/videos/${id}/steps/auto`, "POST", { on });
    toast(on ? "Đã bật tự chạy." : "Đã tắt tự chạy.");
    await pollVideos(); await drawDetail();
  });
}
setInterval(() => document.querySelectorAll("[data-count-to]").forEach((el) => { el.textContent = mmssLeft(+el.dataset.countTo); }), 1000);
const langLabel = (code) => S.languages[code]?.label || code;
const fmtDur = (s) => { s = Math.round(s || 0); const m = Math.floor(s / 60); return m ? `${m} phút ${s % 60} giây` : `${s} giây`; };
const fmtTokens = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + " triệu" : n >= 1000 ? (n / 1000).toFixed(1) + "K" : String(n || 0));
// One small fact of a cost: an icon and a number; what it means shows on hover, on keyboard focus, or on a tap.
const CI = { time: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M9 2h6"/>', tin: '<path d="M12 4v13M6 12l6 6 6-6"/>', tout: '<path d="M12 20V7M6 12l6-6 6 6"/>', calls: '<path d="M4 12a8 8 0 0 1 14-5l2 2M20 4v5h-5M20 12a8 8 0 0 1-14 5l-2-2M4 20v-5h5"/>', usd: '<path d="M12 2v20M17 6.5C16 5 14.3 4.5 12 4.5c-2.8 0-4.5 1.3-4.5 3.4 0 5 9.5 2.6 9.5 7.9 0 2.2-2 3.7-5 3.7-2.5 0-4.3-.8-5.5-2.5"/>', sum: '<path d="M17 5H7l6 7-6 7h10"/>' };
const costChip = (icon, text, tip, cls = "") => `<span class="cost-chip ${cls}" tabindex="0" data-tip="${esc(tip)}" aria-label="${esc(tip)}"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${CI[icon]}</svg><b>${text}</b></span>`;
const costLine = (c) => {
  if (!c || (!c.work_sec && !c.ai_calls)) return "";
  const chips = [costChip("time", fmtDur(c.work_sec), `Thời gian máy xử lý: ${fmtDur(c.work_sec)}`)];
  if (c.ai_calls) {
    const tok = (c.tokens_in || 0) + (c.tokens_out || 0);
    if (tok) chips.push(costChip("sum", fmtTokens(tok), `Tổng token AI: ${fmtTokens(tok)} (chữ AI đọc vào và viết ra)`),
      costChip("tin", fmtTokens(c.tokens_in), `Token vào: ${fmtTokens(c.tokens_in)} — phần AI phải đọc`, "in"),
      costChip("tout", fmtTokens(c.tokens_out), `Token ra: ${fmtTokens(c.tokens_out)} — phần AI viết ra`, "out"));
    chips.push(costChip("calls", c.ai_calls, `${c.ai_calls} lượt gọi AI`));
    if (c.ai_cost_usd) chips.push(costChip("usd", c.ai_cost_usd.toFixed(3), `Tiền AI ước tính: $${c.ai_cost_usd.toFixed(3)}`, "money"));
  }
  return `<span class="cost-chips">${chips.join("")}</span>`;
};
const usd = (n) => (n ? "$" + (n < 0.1 ? n.toFixed(4) : n.toFixed(2)) : "—");
const provLabel = (pid) => S.spend?.providers.find((p) => p.id === pid)?.label || pid;
// The owner sees one plain line (time and money spent); tokens, calls and the step-by-step table stay folded away
// under "Chi tiết kỹ thuật" (owner, 2026-12-09: no token counts in the generation flow).
// est: a video still being made also gets the whole video's estimate on the same line (#d-est), its table in the same fold
const costSummary = (c, est = false) => {
  const has = c && (c.work_sec || c.ai_calls || Object.keys(c.steps || {}).length);
  if (!has && !est) return "";
  const money = has ? Object.values(c.steps || {}).reduce((a, s) => a + (s.ai_usd || 0) + (s.api_usd || 0), 0) || c.ai_cost_usd || 0 : 0;
  const said = has ? [c.work_sec ? `Máy đã làm ${fmtDur(c.work_sec)}` : "", money ? `tốn khoảng ${usd(money)}` : ""].filter(Boolean).join(" · ") : "";
  return `<div class="muted" style="margin-top:6px;border-top:1px solid var(--border);padding-top:8px">${said ? `${said[0].toUpperCase()}${said.slice(1)}` : ""}${est ? `<span id="d-est" data-after="${said ? 1 : ""}"></span>` : ""}${said && !est ? "." : ""}
    <details style="margin-top:4px"><summary>Chi tiết</summary>${has ? costLine(c) + costTable(c) : ""}${est ? '<div id="d-est-more"></div>' : ""}</details></div>`;
};
// Cost of one video, step by step: AI tokens and money, API units and money.
const costTable = (c) => {
  const steps = c?.steps || {};
  const all = [...new Set([...VORDER.slice(0, 3), ...ORDER])];
  const keys = [...all.filter((k) => steps[k]), ...Object.keys(steps).filter((k) => !all.includes(k))];
  if (!keys.length) return "";
  const row = (name, s, bold = false) => `<tr${bold ? ' class="cost-sum" style="font-weight:600"' : ""}><td>${name}</td>
    <td>${s.ai_calls ? `<span class="cost-chips"><b>${fmtTokens((s.tokens_in || 0) + (s.tokens_out || 0))}</b>${costChip("tin", fmtTokens(s.tokens_in), `Token vào: ${fmtTokens(s.tokens_in)} — phần AI phải đọc`, "in")}${costChip("tout", fmtTokens(s.tokens_out), `Token ra: ${fmtTokens(s.tokens_out)} — phần AI viết ra`, "out")}${costChip("calls", s.ai_calls, `${s.ai_calls} lượt gọi AI`)}</span>` : "—"}</td><td>${usd(s.ai_usd)}</td>
    <td>${Object.entries(s.api || {}).map(([pid, a]) => `${esc(provLabel(pid))} × ${a.calls}`).join("<br>") || "—"}</td><td>${usd(s.api_usd)}</td><td>${usd((s.ai_usd || 0) + (s.api_usd || 0))}</td></tr>`;
  const sum = { ai_calls: 0, tokens_in: 0, tokens_out: 0, ai_usd: 0, api_usd: 0, api: {} };
  for (const k of keys) { for (const f of ["ai_calls", "tokens_in", "tokens_out", "ai_usd", "api_usd"]) sum[f] += steps[k][f] || 0; for (const [pid, a] of Object.entries(steps[k].api || {})) { sum.api[pid] = sum.api[pid] || { calls: 0 }; sum.api[pid].calls += a.calls; } }
  return `<div class="table-wrap cost-table" style="margin-top:8px"><table><thead><tr><th>Bước</th><th>AI (token)</th><th>Tiền AI</th><th>API ảnh/giọng/nhạc</th><th>Tiền API</th><th>Cộng</th></tr></thead><tbody>
    ${keys.map((k) => row(esc(STAGE[k] || (k === "other" ? "khác" : k)), steps[k])).join("")}${row("Tổng video", sum, true)}</tbody></table></div>
    <div class="muted" style="margin-top:4px">Tiền là ước tính theo bảng giá (API ảnh/giọng/nhạc, Claude API) hoặc số do Claude Code báo; Claude Code/Codex dùng gói thuê bao thì không bị trừ thêm tiền này. Codex không báo số token.</div>`;
};
// Totals over a list of videos (for a channel).
const costTotals = (videos) => {
  const t = { videos: 0, tokens: 0, ai_usd: 0, api_usd: 0, work_sec: 0, api: {} };
  for (const v of videos) {
    const c = v.meta?.cost; if (!c) continue;
    t.videos++; t.tokens += (c.tokens_in || 0) + (c.tokens_out || 0); t.ai_usd += c.ai_cost_usd || 0; t.api_usd += c.api_cost_usd || 0; t.work_sec += c.work_sec || 0;
    for (const s of Object.values(c.steps || {})) for (const [pid, a] of Object.entries(s.api || {})) { t.api[pid] = t.api[pid] || { calls: 0, usd: 0 }; t.api[pid].calls += a.calls; t.api[pid].usd += a.usd; }
  }
  return t;
};
// Before a video is made (app/estimate.py): "Ước tính: ~8.6 giờ · GPU thuê ~$1.90 · API/AI ~$14" and, folded, step by step.
const EST_WHERE = { rent: "GPU thuê", peer: "máy phụ", local: "máy này", api: "API", ai: "AI", none: "—" };
const EST_BASIS = { price: "giá thuê", boot_s: "khởi động máy thuê", image_s: "vẽ ảnh", clip_fast_s: "clip nhanh", clip_mid_s: "clip trung gian",
  lipsync_window_s: "nhép miệng", tts_item_s: "đọc giọng", music_track_s: "nhạc", sfx_s: "tiếng động", ai_usd: "tiền AI" };
const estUsd = (n) => "$" + (n >= 10 ? n.toFixed(0) : n.toFixed(2));
const estLine = (e) => {
  const t = e?.total;
  if (!t) return "";
  const sub = e.ai_subscription && t.ai_usd ? ' <span title="Claude Code/Codex dùng gói thuê bao: tiền AI ở đây là giá tương đương API, không bị trừ thêm.">(ⓘ)</span>' : "";
  return `Ước tính: <b>~${t.hours} giờ</b> · GPU thuê <b>~${estUsd(t.gpu_usd)}</b> · API/AI <b>~${estUsd(t.api_usd + t.ai_usd)}</b>${sub}`;
};
const estDetails = (e) => {
  if (!e?.steps) return "";
  const p = e.plan, r = e.rent;
  const from = { storyboard: "kịch bản của video này", history: `${p.from} video gần nhất của kênh`, target: "độ dài đặt cho kênh" }[p.source] || "";
  const guess = [...new Set(Object.entries(e.basis).filter(([k, b]) => b.startsWith("mặc định") && EST_BASIS[k]).map(([k]) => EST_BASIS[k]))];
  const rows = e.steps.map((s) => `<tr><td>${esc(s.label)}</td><td>${EST_WHERE[s.where] || esc(s.where)}</td><td>${s.hours} giờ</td><td>${esc(s.units || "")}</td>
    <td>${s.gpu_usd ? estUsd(s.gpu_usd) : "—"}</td><td>${s.api_usd + s.ai_usd ? estUsd(s.api_usd + s.ai_usd) : "—"}</td></tr>`).join("");
  return `<details class="est-more"><summary>Chi tiết từng bước</summary>
    <div class="table-wrap cost-table" style="margin-top:6px"><table><thead><tr><th>Bước</th><th>Chạy ở</th><th>Thời gian</th><th>Khối lượng</th><th>GPU thuê</th><th>API/AI</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="muted" style="margin-top:4px">${p.scenes} cảnh, ${p.motion} clip động, ${p.lipsync} cảnh nhép miệng (theo ${from}).
    ${r.rentals ? `Máy thuê ~${r.hours} giờ × $${r.price.toFixed(2)}/giờ: khởi động ~${r.boot_min} phút${r.idle_h >= 0.1 ? `, chờ máy phụ ~${r.idle_h} giờ` : ""}, làm lại ${Math.round(e.redo.clip_redo * 100)}% clip.` : "Không thuê GPU."}
    ${guess.length ? `Chưa đo được, dùng số mặc định: ${guess.join(", ")}.` : ""} ${e.notes.map(esc).join(" ")}</div></details>`;
};
const estCache = {};
// fills el with the estimate at that address (asked at most once a minute: it reads every scene's voice length)
async function loadEstimate(el, path) {
  if (!el) return;
  try {
    let hit = estCache[path];
    if (!hit || Date.now() - hit.at > 60000) hit = estCache[path] = { at: Date.now(), e: await api(path) };
    const e = hit.e;
    if (el.id === "d-est") {   // the video page: one line with what was spent, the table inside its "Chi tiết"
      const t = e?.total; if (!t || !el.isConnected) return;
      el.innerHTML = `${el.dataset.after ? " · " : ""}cả video ước <b>~${t.hours} giờ</b>, GPU thuê ~${estUsd(t.gpu_usd)}, API/AI ~${estUsd(t.api_usd + t.ai_usd)}`;
      const more = $("#d-est-more"); if (more) more.innerHTML = estDetails(e).replace(/<details class="est-more"><summary>[^<]*<\/summary>/, "").replace(/<\/details>$/, "");
      return;
    }
    if (el.isConnected) el.innerHTML = `${estLine(e)}${e.spent && (e.spent.hours || e.spent.ai_usd) ? ` · đã làm ${e.spent.hours} giờ, API/AI đã tốn ${estUsd(e.spent.ai_usd + e.spent.api_usd)}` : ""}${estDetails(e)}`;
  } catch (err) { if (el.isConnected) el.textContent = ""; }
}
// "còn khoảng 6 phút (xong lúc 21:40)" for the running video, "khoảng 12 phút nữa tới lượt" for queued ones.
const progLabel = (v) => v.status === "uploading" && v.stage === "short" ? "Video đã lên YouTube; đang đăng Facebook và làm Short…"
  : v.status === "uploading" ? `Đang đăng lên YouTube… ${Math.round((v.progress || 0) * 100)}%`
  : v.step || `${(STAGE[v.stage] || "đang làm").replace(/^./, (c) => c.toUpperCase())}… ${Math.round((v.progress || 0) * 100)}%`;
const etaText = (v) => {
  const e = v.eta;
  if (!e) return "";
  if (e.wait == null && v.meta?.steps && typeof v.meta.steps === "object" && !v.meta.steps_auto) return "";
  const mins = (sec) => (sec < 90 ? "khoảng 1 phút" : `khoảng ${Math.round(sec / 60)} phút`);
  const at = (sec) => new Date(Date.now() + sec * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const rough = e.rough ? ' <span title="Máy này chưa có video nào làm xong để tính, đây là con số ước lượng chung. Sẽ chính xác dần sau vài video.">(ước lượng thô)</span>' : "";
  if (e.wait != null) return e.wait > 30 ? `${mins(e.wait)} nữa tới lượt${rough}` : "";
  const goal = { done: "xong", script_review: "tới bước bạn duyệt kịch bản", refs: "tới bước hỏi ảnh tham khảo" }[e.until] || "xong";
  return `⏳ còn ${mins(e.sec)} (${goal} lúc ${at(e.sec)})${rough}`;
};
const chOf = (v) => S.channels.find((c) => c.id === v.channel_id);
// the channels this machine runs: not the quiet copies a portal once left here (handed_over: another machine runs the
// channel; its old videos stay on this machine, the channel itself is not listed) - the owner, 2026-12-07
const myChannels = () => S.channels.filter((c) => !c.config.handed_over);
const chName = (id) => S.channels.find((c) => c.id === id)?.name || "(kênh đã xoá)";

// ---------------------------------------------------------------- navigation
// Layout follows a publishing console: "all channels" home, then a workspace per channel with its own menu.
const PAGES = { home: "Tất cả kênh", review: "Duyệt cảnh", queue: "Hàng đợi", setup: "Bắt đầu", system: "Hệ thống", connect: "Nhân sự", factory: "Xưởng", settings: "Cài đặt", selfheal: "Tự sửa lỗi", usage: "Mức dùng", cleanup: "Dọn dẹp" };
const SUBS = { overview: "Tổng quan", charts: "Biểu đồ", videos: "Video", shorts: "Tạo Short", posts: "Bài đăng", characters: "Nhân vật", content: "Nội dung kênh", comments: "Bình luận", sources: "Nguồn nội dung", staff: "Nhân sự", factory: "Xưởng", schedule: "Lịch đăng", outro: "Đoạn kết mời đăng ký", settings: "Thiết lập kênh" };
const curChannel = () => S.channels.find((c) => c.id === route.cid);
// A machine paired with a portal is a worker: channels, videos and keys are managed on the portal, and the
// machine's own screens show what it is doing (the videos it makes can still be opened to review them).
const isWorker = () => !!S.cloud?.locked;
const homeLabel = () => (isWorker() ? "Máy này" : PAGES.home);
// A worker's own screens: its state and its models. Everything else (channels, videos, keys, settings) is on
// the portal; a video to review is opened from the portal's video list ("Mở"), straight into its detail.
const WORKER_PAGES = { home: "Máy này", system: "Model & công cụ" };
const vidsOf = (cid) => S.videos.filter((v) => v.channel_id === cid);
const count = (list, ...st) => list.filter((v) => st.includes(v.status)).length;
const statSum = (list, key) => list.reduce((n, v) => n + (+v.meta?.stats?.[key] || 0), 0);
const views = (list) => statSum(list, "viewCount");
const likes = (list) => statSum(list, "likeCount");
const comments = (list) => statSum(list, "commentCount");
// A moment as "14:30 (còn 2 giờ 10 phút)", with the date when it is not today
const whenText = (t) => {
  const d = new Date(t * 1000), now = new Date(), mins = Math.max(0, Math.round((t * 1000 - now) / 60000));
  const day = d.toDateString() === now.toDateString() ? "" : ` ngày ${d.getDate()}/${d.getMonth() + 1}`;
  const left = mins >= 60 ? `${Math.floor(mins / 60)} giờ ${mins % 60} phút` : `${mins} phút`;
  return `${d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}${day} (còn ${left})`;
};
const nf = (n) => (+n || 0).toLocaleString("vi-VN");   // 9.756, like the channel page (the browser's own locale gave 9,756)
const statsAuto = new Set();  // channels whose stats we auto-refreshed this session (avoid repeat calls)
const ago = (t) => { if (!t) return "-"; const m = (Date.now() / 1000 - t) / 60; return m < 60 ? `${Math.max(1, Math.round(m))} phút trước` : m < 1440 ? `${Math.round(m / 60)} giờ trước` : `${Math.round(m / 1440)} ngày trước`; };

const hashOf = (page, cid = null, sub = "overview") => (page === "channel" ? `#/c/${cid ?? "new"}/${sub}` : page === "review" && route.sub === "deck" ? `#/duyet/${route.vid || ""}` : page === "review" ? `#/review/${route.vid || ""}${route.step ? `?step=${route.step}` : route.sub === "board" ? "/board" : ""}` : `#/${page}`);
function go(page, cid = null, sub = "overview") {
  const h = hashOf(page, cid, sub);
  if (location.hash === h) { route = { page, cid, sub }; render(); } else location.hash = h;  // hashchange does the rest
}
function show(t) { go(t); }  // used by links inside pages
function parseHash() {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const p = path.split("/"), step = new URLSearchParams(query || "").get("step");
  // the review of one step, scene by scene (scenes.js): #/review/<video>?step=voice|images|clips|sound|final
  if (p[0] === "review" && +p[1] && step) return { page: "review", cid: null, sub: "scenes", vid: +p[1], step };
  // the swipe review (deck.js): every item waiting for the owner, one card at a time - #/duyet/<video>
  if (p[0] === "duyet" && +p[1]) return { page: "review", cid: null, sub: "deck", vid: +p[1] };
  if (p[0] === "review" && +p[1]) return { page: "review", cid: null, sub: p[2] === "board" ? "board" : "overview", vid: +p[1] };   // the owner's review of a video's scenes
  if (p[0] === "c" && p[1]) return { page: "channel", cid: p[1] === "new" ? null : +p[1], sub: SUBS[p[2]] ? p[2] : "overview" };
  return { page: PAGES[p[0]] ? p[0] : "home", cid: null, sub: "overview" };
}
const PAGE_ICONS = { home: "grid", queue: "list", system: "cpu", settings: "gear", selfheal: "heal", usage: "chart", cleanup: "broom" };
const SUB_ICONS = { overview: "grid", charts: "chart", videos: "film", shorts: "play", posts: "image", characters: "users", content: "bulb", comments: "chat", sources: "link", staff: "users", factory: "cpu", schedule: "calendar", outro: "film", settings: "sliders" };
function drawSide() {
  const need = count(S.videos, "review", "script_review", "refs", "music", "gate"), busy = count(S.videos, "queued", "running");
  const item = (label, ic, href, on, badge = "") => `<a href="${href}" ${on ? 'aria-current="page"' : ""}>${icon(ic)}<span class="label">${label}</span>${badge}</a>`;
  let html = VFStudio.brand();
  const ch = route.page === "channel" ? curChannel() : null;
  if (route.page === "channel") {
    html += item("Tất cả kênh", "back", "#/home", false);
    // many channels: jump straight to another one, on the same tab (owner 2026-12-16: the list was hard to manage)
    if (myChannels().length > 1) html += `<label class="sr-only" for="side-switch">Chuyển kênh</label><select id="side-switch" class="side-switch">${chGroups().map(([g, cs]) => `<optgroup label="${esc(g)}">${cs.map((c) => `<option value="${c.id}" ${ch && c.id === ch.id ? "selected" : ""}>${esc(c.name)}${c.config?.name_vi ? ` (${esc(c.config.name_vi)})` : ""}</option>`).join("")}</optgroup>`).join("")}</select>`;
    html += `<div class="chan"><span class="avatar" aria-hidden="true">${ch ? `<img src="/api/channels/${ch.id}/yt/avatar.jpg" alt="" width="44" height="44" onerror="this.remove()">` : ""}${esc((ch?.name || "+").slice(0, 1).toUpperCase())}</span><div><b class="chan-name">${ch && window.VFLegacyPlus ? VFLegacyPlus.chanTitleHtml(ch) : esc(ch?.name || "Kênh mới")}${ch && !isAdmin() ? `<button type="button" class="chan-edit" aria-label="Đổi tên kênh" title="Đổi tên kênh">${icon("pencil")}</button>` : ""}</b><span class="muted">${ch ? esc(langLabel(ch.config.language)) : "Chưa lưu"}</span></div></div>`;
    if (ch) {
      const n = count(vidsOf(ch.id), "review", "script_review", "refs", "music", "gate");
      html += Object.entries(SUBS).filter(([k]) => k !== "sources" || hasSources(ch)).map(([k, label]) => item(label, SUB_ICONS[k], hashOf("channel", ch.id, k), route.sub === k, k === "videos" && n ? `<span class="badge warn" title="${n} video chờ bạn duyệt">${n}</span>` : "")).join("");
    }
  } else {
    if (isWorker()) html += item(WORKER_PAGES.home, "grid", "#/home", route.page === "home") + item(WORKER_PAGES.system, "cpu", "#/system", route.page === "system");
    else {
    html += item(homeLabel(), "grid", "#/home", route.page === "home", `<span class="badge">${myChannels().length}</span>`);
    html += item(PAGES.queue, "list", "#/queue", route.page === "queue", need ? `<span class="badge warn" title="${need} video chờ bạn duyệt">${need}</span>` : busy ? `<span class="badge run" title="${busy} video đang chạy">${busy}</span>` : "");
    if (S.settings.machine_mode === "rent" || isAdmin()) html += '<div class="sec">Chung</div>' + item(PAGES.usage, "chart", "#/usage", route.page === "usage") + item(PAGES.cleanup, "broom", "#/cleanup", route.page === "cleanup") + item(PAGES.settings, "gear", "#/settings", route.page === "settings");
    else html += '<div class="sec">Máy này</div>' + (S.channels.length ? "" : item(PAGES.setup, "down", "#/setup", route.page === "setup", S.settings.setup_done ? "" : '<span class="badge run">chưa xong</span>')) + item(PAGES.system, "cpu", "#/system", route.page === "system") + item(PAGES.settings, "gear", "#/settings", route.page === "settings") + item(PAGES.selfheal, "heal", "#/selfheal", route.page === "selfheal");
    if (myChannels().length) html += sideChannels();
    }
  }
  html += S.ai_pause?.until
    ? `<button class="btn small primary side-q" onclick="resumeQueue()">${icon("play")}<span class="label">Chạy tiếp hàng đợi</span></button>`
    : busy ? `<button class="btn small side-q" onclick="pauseQueue()" title="Dừng video đang làm (giữ phần đã xong) để cập nhật app hoặc dùng máy cho việc khác">${icon("pause")}<span class="label">Tạm dừng hàng đợi</span></button>` : "";
  const typing = document.activeElement?.id === "side-q";
  const sideEl = $("#side");
  const nextSideHtml = html + (VFStudio.companion?.() || "");
  if (sideEl._lastHtml !== nextSideHtml) {
    const prevSideScroll = sideEl.scrollTop;
    sideEl._lastHtml = nextSideHtml;
    sideEl.innerHTML = nextSideHtml;
    if ($("#side-q")?.value) sideFilter();
    sideEl.scrollTop = prevSideScroll;
    if (typing) { const i = $("#side-q"); i?.focus(); i?.setSelectionRange(i.value.length, i.value.length); }
  }
  const nextCrumbs = route.page === "channel" ? `<a href="#/home">Tất cả kênh</a> <span>/</span> ${ch ? `<a href="${hashOf("channel", ch.id)}">${window.VFLegacyPlus ? VFLegacyPlus.chanTitleHtml(ch) : esc(ch.name)}</a>` : "Kênh mới"} <span>/</span> ${SUBS[route.sub]}` : isWorker() ? WORKER_PAGES[route.page] || "" : PAGES[route.page];
  if ($("#crumbs").innerHTML !== nextCrumbs) $("#crumbs").innerHTML = nextCrumbs;
  document.title = (need ? `(${need}) ` : "") + "Khắm Studio";
}
// The channels by kind (stories, subtitles, the rest), each kind folded or open as the owner left it; a search box
// once there are many; per channel its waiting count and what it still lacks (YouTube, Facebook, phone verification).
const CH_KIND = { audiostory: "Truyện audio", story: "Truyện", book: "Truyện", vietsub: "Vietsub" };
function chGroups() {
  const by = {};
  for (const c of myChannels()) (by[CH_KIND[c.config.content_type] || "Kênh khác"] ||= []).push(c);
  const order = ["Truyện", "Truyện audio", "Vietsub", "Kênh khác"];
  return Object.entries(by).sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0])).map(([g, cs]) => [g, cs.sort((a, b) => a.name.localeCompare(b.name, "vi"))]);
}
function sideChannels() {
  const shut = JSON.parse(localStorage.getItem("side-shut") || "[]"), q = (sessionStorage.getItem("side-q") || "").toLowerCase();
  const row = (c) => {
    const n = count(vidsOf(c.id), "review", "script_review", "refs", "music", "gate");
    const lack = [!c.yt_connected && "chưa nối YouTube", !c.fb?.connected && "chưa nối Facebook", c.yt_connected && c.yt?.long_uploads && c.yt.long_uploads !== "allowed" && "YouTube chưa xác minh SĐT"].filter(Boolean);
    return `<a href="${hashOf("channel", c.id)}" class="side-ch" data-name="${esc((c.name + " " + (c.config?.name_vi || "")).toLowerCase())}"><span class="side-ava" aria-hidden="true"><img src="/api/channels/${c.id}/yt/avatar.jpg" alt="" width="22" height="22" loading="lazy" onerror="this.remove()">${esc(c.name.slice(0, 1))}</span><span class="label">${window.VFLegacyPlus ? VFLegacyPlus.chanTitleHtml(c) : esc(c.name)}</span>${lack.length ? `<span class="side-lack" title="${esc(lack.join(", "))}" aria-label="${esc(lack.join(", "))}">!</span>` : ""}${n ? `<span class="badge warn">${n}</span>` : ""}</a>`;
  };
  const search = myChannels().length > 6 ? `<input id="side-q" class="side-q-in" type="search" placeholder="Tìm kênh..." aria-label="Tìm kênh" value="${esc(q)}">` : "";
  return '<div class="sec">Kênh</div>' + search + chGroups().map(([g, cs]) => {
    const n = cs.reduce((a, c) => a + count(vidsOf(c.id), "review", "script_review", "refs", "music", "gate"), 0);
    return `<details class="side-grp" data-g="${esc(g)}" ${shut.includes(g) && !q ? "" : "open"}><summary>${esc(g)} <span class="muted">${cs.length}</span>${n ? ` <span class="badge warn">${n}</span>` : ""}</summary>${cs.map(row).join("")}</details>`;
  }).join("");
}
function sideFilter() {
  const q = ($("#side-q")?.value || "").trim().toLowerCase();
  sessionStorage.setItem("side-q", q);
  document.querySelectorAll("#side .side-grp").forEach((d) => {
    let any = 0;
    d.querySelectorAll(".side-ch").forEach((a) => { const on = !q || a.dataset.name.includes(q); a.hidden = !on; any += on; });
    d.hidden = !any; if (q && any) d.open = true;
  });
}
$("#side").addEventListener("input", (e) => { if (e.target.id === "side-q") sideFilter(); });
$("#side").addEventListener("change", (e) => { if (e.target.id === "side-switch") go("channel", +e.target.value, route.sub); });
$("#side").addEventListener("toggle", (e) => {
  const d = e.target.closest?.(".side-grp"); if (!d || $("#side-q")?.value) return;
  const shut = new Set(JSON.parse(localStorage.getItem("side-shut") || "[]"));
  d.open ? shut.delete(d.dataset.g) : shut.add(d.dataset.g);
  localStorage.setItem("side-shut", JSON.stringify([...shut]));
}, true);
$("#side").onclick = (e) => { if (e.target.closest("a")) document.body.classList.remove("menu"); };
// the channel's name is changed in place, from the pencil beside it
$("#side").addEventListener("click", (e) => {
  const b = e.target.closest(".chan-edit"); if (!b) return;
  const ch = curChannel(), box = b.closest(".chan-name"); if (!ch || !box) return;
  box.innerHTML = `<input class="chan-input" value="${esc(ch.name)}" aria-label="Tên kênh" maxlength="80" spellcheck="false">`;
  const inp = box.querySelector("input"); inp.focus(); inp.select();
  let done = false;
  const finish = async (save) => {
    if (done) return; done = true;
    const v = inp.value.trim();
    if (save && v && v !== ch.name) { try { await api("/api/channels", "POST", { id: ch.id, name: v, config: ch.config }); await loadState(); toast("Đã đổi tên kênh.", 1600); } catch (er) { toast(er.message, 5000, true); } }
    drawSide();
  };
  inp.onkeydown = (ev) => { if (ev.key === "Enter") finish(true); else if (ev.key === "Escape") finish(false); };
  inp.onblur = () => finish(true);
});
$("#menu-btn").innerHTML = icon("menu");
$("#menu-btn").onclick = () => document.body.classList.toggle("menu");
$("#scrim").onclick = () => document.body.classList.remove("menu");
$("#theme-btn").innerHTML = icon("theme");
$("#theme-btn").onclick = () => {
  const dark = (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  document.documentElement.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("vf-theme", document.documentElement.dataset.theme); } catch {}
};
let leaving = false;
window.onhashchange = async () => {
  const deep = /^#\/v\/(\d+)/.exec(location.hash);   // a notification's or another page's link to a video: its window opens over the page
  if (deep) { history.replaceState(history.state, "", hashOf(route.page, route.cid, route.sub)); openDetail(+deep[1]); return; }
  let r = parseHash();
  if (JSON.stringify(r) === JSON.stringify(route)) return;
  if (leaving) { history.replaceState(history.state, "", hashOf(route.page, route.cid, route.sub)); return; }  // the question is still open: stay put
  if (dirty) {  // the address goes back at once; the page asked for is opened only on a yes
    const want = location.hash;
    leaving = true;
    history.replaceState(history.state, "", hashOf(route.page, route.cid, route.sub));
    const ok = await leaveOk();
    leaving = false;
    if (!ok) return;
    dirty = false;
    history.replaceState(history.state, "", want);
    r = parseHash();
  }
  route = r;
  if (!$("#modal").hidden && r.page === "review") closeModal?.();   // a link inside the video's window to its review page
  render();
  $("#view").focus({ preventScroll: true });  // keyboard and screen-reader users land on the new page
};
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || document.querySelector("dialog:modal")) return;  // an open dialog takes Esc for itself
  if (!$("#bell-panel").hidden) return toggleBell(false);
  if (!$("#modal").hidden) return closeModal();
  document.body.classList.remove("menu");
});

// Back and Forward return to where that page was scrolled; a page opened anew starts at its top. The place is kept per
// history entry (Navigation API; without it the browser's own behaviour stays) and applied once the page has been drawn.
if (window.navigation?.currentEntry) {
  const at = new Map(), view = $("#view");
  let key = navigation.currentEntry.key, want = null, until = 0;
  try { history.scrollRestoration = "manual"; } catch {}
  addEventListener("scroll", () => { if (want === null) at.set(key, scrollY); }, { passive: true });
  addEventListener("wheel", () => { want = null; }, { passive: true });
  addEventListener("touchmove", () => { want = null; }, { passive: true });
  navigation.addEventListener("currententrychange", (e) => {
    const k = navigation.currentEntry?.key;
    if (!k || k === key) return;
    key = k; want = e.navigationType === "traverse" ? at.get(k) || 0 : 0; until = performance.now() + 1500;
    setTimeout(() => { want = null; }, 1600);  // no page was drawn (the reader chose to stay on a form): nothing moves
  });
  const place = () => {
    if (want === null) return;
    const y = want, max = document.documentElement.scrollHeight - innerHeight;
    scrollTo(0, Math.min(y, Math.max(0, max)));
    if (max >= y || performance.now() > until) { want = null; at.set(key, scrollY); }  // a page still filling in is tried again on its next change
  };
  new MutationObserver(() => requestAnimationFrame(place)).observe(view, { childList: true, subtree: true });
}

// ---------------------------------------------------------------- Ctrl+K: go anywhere by typing its name
// The list is what the menu offers, plus what the portal adds (every channel's pages, every machine) and a few actions.
const plain = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
function cmdItems() {
  const items = [], seen = new Set();
  // two channels or two machines may share a name: an entry is the same only if it also leads to the same place
  const add = (label, hint, run, to = "") => { const k = plain(label + "|" + hint) + "|" + to; if (label && !seen.has(k)) { seen.add(k); items.push({ label, hint, run, key: plain(label + " " + hint) }); } };
  let sec = "Trang";
  for (const n of $("#side").querySelectorAll(".sec, a[href^='#/']")) {
    if (n.classList.contains("sec")) { sec = n.textContent.trim(); continue; }
    const href = n.getAttribute("href");
    add((n.querySelector(".label") || n).textContent.trim(), sec, () => { location.hash = href; }, href);
  }
  for (const c of window.VF_HUB?.commands?.() || []) add(c.label, c.hint, c.href ? () => { location.hash = c.href; } : c.run, c.href || "");
  const back = document.querySelector("#vf-live button");  // a machine's pages opened from the portal
  if (back) add("Về trang Quản trị", "Portal", () => back.click());
  add("Đổi giao diện: sáng, tối, màu", "Giao diện", () => $("#theme-btn").click());
  for (const [k, l] of [["full", "Show (đủ hiệu ứng)"], ["calm", "Calm (ảnh tĩnh, không clip)"], ["none", "None (không ảnh, tập trung)"]]) add(`Mức trình diễn: ${l}`, "Giao diện · Ctrl+.", () => window.VFStudio?.show?.set(k));
  if (document.querySelector(".wf-pick")) add("Đổi nhân vật đồng hành", "Giao diện", () => document.querySelector(".wf-pick").click());
  add("Xem thông báo", "Thông báo", () => $("#bell-btn").click());
  return items;
}
function openCmd() {
  if (document.querySelector("dialog:modal")) return;
  const opener = document.activeElement, d = document.createElement("dialog"), all = cmdItems();
  d.className = "vf-cmd"; d.setAttribute("aria-label", "Đi tới một trang, kênh hoặc máy");
  d.innerHTML = `<div class="card"><input type="search" role="combobox" aria-expanded="true" aria-controls="vf-cmd-list" aria-autocomplete="list" aria-label="Gõ tên trang, kênh hoặc máy" placeholder="Gõ tên trang, kênh, máy…" autocomplete="off" spellcheck="false" enterkeyhint="go">
    <ul id="vf-cmd-list" role="listbox" aria-label="Kết quả"></ul><div class="vf-cmd-foot muted" aria-hidden="true"><span><kbd>↑</kbd><kbd>↓</kbd> chọn</span><span><kbd>Enter</kbd> mở</span><span><kbd>Esc</kbd> đóng</span></div></div>`;
  document.body.appendChild(d);
  const input = d.querySelector("input"), list = d.querySelector("ul");
  let shown = [], cur = 0, picked = null;
  const mark = () => { [...list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === cur))); const li = list.children[cur]; if (li?.id) { input.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); } else input.removeAttribute("aria-activedescendant"); };
  const draw = () => {
    const words = plain(input.value).split(/\s+/).filter(Boolean);
    // every word typed must be in the name; names that start with the first word come first
    shown = all.filter((it) => words.every((w) => it.key.includes(w))).map((it, i) => [words.length && plain(it.label).startsWith(words[0]) ? 0 : 1, i, it]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]).slice(0, 40);
    cur = 0;
    list.innerHTML = shown.length ? shown.map((it, i) => `<li role="option" id="vf-cmd-${i}" data-i="${i}"><span>${esc(it.label)}</span><small>${esc(it.hint || "")}</small></li>`).join("") : `<li class="vf-cmd-none" role="presentation">Không có gì khớp với “${esc(input.value)}”.</li>`;
    mark();
  };
  input.oninput = draw;
  input.onkeydown = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (shown.length) { cur = (cur + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % shown.length; mark(); } }
    else if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); if (shown[cur]) { picked = shown[cur]; d.close(); } }
  };
  list.onclick = (e) => { const li = e.target.closest("li[data-i]"); if (li) { picked = shown[+li.dataset.i]; d.close(); } };
  list.onmousemove = (e) => { const li = e.target.closest("li[data-i]"); if (li && +li.dataset.i !== cur) { cur = +li.dataset.i; mark(); } };
  d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  d.addEventListener("close", () => { d.remove(); if (picked) picked.run(); else if (opener?.isConnected) try { opener.focus({ preventScroll: true }); } catch {} });
  draw(); d.showModal(); input.focus();
}
$("#cmd-btn").innerHTML = icon("search");
$("#cmd-btn").onclick = openCmd;
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") { e.preventDefault(); if (document.querySelector("dialog.vf-cmd")) document.querySelector("dialog.vf-cmd").close(); else openCmd(); }
});

// The owner's theme library on this machine (data/media/media.json, served by /api/media): the same window.VFMedia the
// portal gives waifu.js, so the looks show the owner's pictures. The portal sets its own (hub.js) after this.
if (!window.VF_REMOTE) fetch("/api/media").then((r) => r.json()).then((m) => {
  const gone = new Set(Object.values(m._gone || {})), own = (t, s) => (m[t] && m[t][s]) || undefined;
  window.VFMedia = { own, list: (t, s) => (own(t, s)?.items || []).filter((x) => x && x.src && !gone.has(x.src)) };
  if (S.languages && document.documentElement.dataset.show !== "none") render();
}).catch(() => {});

function render() {
  if (!S.languages) return;  // state not loaded yet (a link opened before the first load finishes); loadState renders
  if (isWorker() && !WORKER_PAGES[route.page]) { route = { page: "home", cid: null, sub: "overview" }; history.replaceState(null, "", "#/home"); }  // the rest lives on the portal
  tab = route.page;
  if (!(route.page === "channel" && route.cid === null)) $("#wizard")?.remove();  // Back in the browser left the new-channel questions on top of another page
  editChannel = null;
  dirty = false;
  drawSide();
  const el = $("#view");
  el.onclick = null;
  if (route.page === "home") renderHome(el);
  else if (route.page === "review" && route.sub === "deck" && window.VFDeck) VFDeck.render(el, route.vid);
  else if (route.page === "review" && route.step && window.VFScenes) VFScenes.render(el, route.vid, route.step);
  else if (route.page === "review") { if (window.VFReview && route.vid) VFReview.render(el, route.vid, route.sub === "board" ? "board" : ""); else location.replace("#/home"); }
  else if (route.page === "queue") { listFilter = { cid: null, status: "work" }; renderQueue(el); }
  else if (route.page === "setup" && S.channels.length) { location.replace("#/home"); }   // the first-install guide: gone once there is a channel
  else if (route.page === "setup") { el.innerHTML = '<section id="tab-setup"><div class="skeleton" style="height:90px"></div><div class="skeleton" style="height:140px"></div><div class="skeleton" style="height:140px"></div></section>'; setupSig = ""; renderSetup(true); }
  else if (route.page === "system") { el.innerHTML = '<section id="tab-system"><div class="skeleton" style="height:220px"></div><div class="skeleton"></div><div class="skeleton"></div></section>'; renderSystem(); }
  else if (route.page === "settings") renderSettingsPage(el);
  else if (route.page === "usage") renderUsage(el);
  else if (route.page === "cleanup") renderCleanup(el);
  else if (route.page === "selfheal") { el.innerHTML = '<section id="tab-selfheal"><div class="skeleton" style="height:180px"></div></section>'; renderSelfheal(); }
  else renderChannel(el);
  // any edit inside a settings form marks the page as having unsaved changes
  const form = route.page === "settings" || (route.page === "channel" && (route.sub === "settings" || !curChannel()));
  el.oninput = form ? (e) => { if (!e.target.closest("#c-preview-text, .studio-config-nav")) dirty = true; } : null;
  drawLicenseBanner();
  if (!isWorker() || route.page === "system") {  // the recommended-setup banner: on every page; on a worker, with its models
    el.insertAdjacentHTML("afterbegin", '<div id="lf-card"></div>');
    drawLocalFaces();
  }
}
// A banner when the app has a time limit: a warning near the end, a block once expired.
function drawLicenseBanner() {
  const L = S.license;
  const el = $("#view");
  if (!el || !L || !L.limited) return;
  let msg = "", kind = "";
  if (!L.valid) { msg = `<b>App đã hết hạn sử dụng.</b> ${esc(L.reason)} Không tạo được video mới cho tới khi có mã bản quyền.`; kind = "warn"; }
  else if (L.trial) { msg = `${L.days_left <= 7 ? "<b>" : ""}Bản dùng thử còn ${L.days_left} ngày${L.days_left <= 7 ? "</b>" : ""} (đến ${esc(L.until)}). Hết hạn cần mã bản quyền để dùng tiếp.`; kind = L.days_left <= 7 ? "warn" : ""; }
  else if (L.days_left != null && L.days_left <= 14) { msg = `Bản quyền còn <b>${L.days_left} ngày</b> (đến ${esc(L.until)}). Có thể dán mã mới để gia hạn.`; kind = "warn"; }
  else return;
  const form = `<div style="margin-top:10px;display:flex;flex-wrap:wrap;gap:8px;align-items:center">
      ${L.machine ? `<span class="muted" style="white-space:nowrap">Mã máy: <b id="lic-mc">${esc(L.machine)}</b></span><button class="btn small" id="lic-copy">Chép mã máy</button>` : ""}
      <input id="lic-key" placeholder="Dán mã bản quyền vào đây rồi bấm Kích hoạt" style="flex:1;min-width:240px">
      <button class="btn small primary" id="lic-go">Kích hoạt</button>
    </div>
    <div class="muted" style="margin-top:4px">Gửi mã máy cho người cung cấp, nhận lại mã bản quyền (một dòng chữ) rồi dán vào ô trên — không cần chép file.</div>`;
  el.insertAdjacentHTML("afterbegin", note(msg + form, kind));
  if ($("#lic-copy")) $("#lic-copy").onclick = () => { navigator.clipboard?.writeText(L.machine); toast("Đã chép mã máy."); };
  if ($("#lic-go")) $("#lic-go").onclick = () => act(async () => {
    const key = $("#lic-key").value.trim();
    const st = await api("/api/license", "POST", { key });
    S.license = st;
    render();
    toast(st.valid ? (st.trial ? "Đã lưu." : `Đã kích hoạt bản quyền tới ${st.until}.`) : ("Mã chưa dùng được: " + st.reason), st.valid ? 4000 : 7000);
  });
}
// Redraw only the live parts (lists, counters) when the video list changes, never wiping whole pages to skeletons.
function refreshLive() {
  drawSide();
  const typing = document.activeElement?.closest?.("#view") && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
  const unsent = [...document.querySelectorAll("#view input, #view textarea")].some((e) => (e.type === "file" ? e.files.length : !["checkbox", "radio"].includes(e.type) && e.value !== e.defaultValue));
  if ((typing || unsent) && route.page !== "videos") return drawVideoList();
  if (route.page === "home" && !isWorker()) return updateHomeLive();
  if (route.page === "channel" && route.sub === "overview" && curChannel()) return updateChannelOverviewLive(curChannel());
  if (route.page === "channel" && route.sub === "schedule" && curChannel()) return updateChannelScheduleLive(curChannel());
  if (route.page === "queue") {
    const n = (st) => S.videos.filter((v) => st.includes(v.status)).length;
    const wBadge = document.querySelector('#vfilter [data-f="work"] .badge');
    const sBadge = document.querySelector('#vfilter [data-f="scheduled"] .badge');
    if (wBadge) wBadge.textContent = String(n(["review", "script_review", "refs", "music", "gate", "running", "uploading", "queued", "error"]));
    if (sBadge) sBadge.textContent = String(n(["scheduled"]));
    drawVideoList();
    window.VFLegacyPlus?.applyQueueMode?.();
    window.VFLegacyPlus?.refreshPicbatchBar?.();
    return;
  }
  drawVideoList();
}

// ---------------------------------------------------- machine recommendation
function recBody(rec) {
  const want = rec.settings;
  return `${rec.summary ? `<p style="margin:0 0 8px">${esc(rec.summary)}</p>` : ""}
    <div class="kpis"><div class="kpi"><div class="n text">${esc(rec.machine.gpu)}</div><div class="l">GPU</div></div><div class="kpi"><div class="n">${rec.machine.ram_gb} GB</div><div class="l">RAM</div></div><div class="kpi"><div class="n">${rec.machine.disk_free_gb} GB</div><div class="l">Ổ đĩa còn trống</div></div><div class="kpi"><div class="n text">${rec.by ? esc(rec.by) + " phân tích" : esc(rec.tier)}</div><div class="l">${rec.by ? "Nguồn đề xuất" : "Mức cấu hình (theo quy tắc)"}</div></div></div>
    <div class="table-wrap"><table><tbody>
      <tr><td>Ảnh</td><td><b>${want.image_workflow ? esc(want.image_workflow) : 'Dùng nhà cung cấp API</b> — chỉ cần nhập API key ở bước "Nhập API key" bên dưới (vd Replicate · FLUX schnell), chương trình tự chọn nguồn ảnh<b>'}</b>${want.image_workflow ? ` · ${want.image_long_edge === 1920 ? "1920 x 1088" : "1344 x 768"}` : ""}</td></tr>
      <tr><td>Giữ mặt nhân vật</td><td><b>${rec.faces === "local" ? "Trên máy, miễn phí" : "Không chạy trên máy được"}</b>${rec.faces === "local" ? " · model đọc ảnh chân dung từng nhân vật nên mặt, dáng, quần áo giống nhau ở mọi cảnh; app tự thiết lập (chỉ cần dán token Hugging Face)" : " · muốn giữ mặt thì dùng model qua API (fal.ai, Replicate) trong Thiết lập kênh"}</td></tr>
      <tr><td>Nhạc nền</td><td><b>${want.music_backend === "comfyui" ? "Sinh bằng AI (ACE-Step)" : want.image_workflow ? "Lấy từ thư mục data/music" : "Qua API (Replicate MusicGen, chung API key với ảnh)"}</b></td></tr>
      <tr><td>Clip video AI</td><td><b>${rec.ai_clips ? `Nên đặt ${rec.ai_clips} cảnh mỗi video (trong Thiết lập kênh, mục Hiệu ứng), clip ${want.clip_height}p` : "Tắt"}</b></td></tr>
      <tr><td>Model cần có</td><td>${rec.models.map((m) => `<div style="display:flex;gap:8px;align-items:center">${icon(m.installed ? "ok" : "down", m.installed ? "ok" : "off")}<span>${esc(m.title.split(" (")[0])} (~${m.size_gb} GB) · ${m.installed ? "đã có" : "chưa tải"}</span></div>`).join("") || "Không"}</td></tr></tbody></table></div>
    <div style="margin-top:8px">${rec.notes.map((n) => note(esc(n))).join("")}</div>`;
}
async function analyseMachine(redraw) {
  await act(async () => { toast("Claude Code đang xem cấu hình máy, mất khoảng nửa phút...", 8000); await api("/api/system/recommend/ai", "POST"); await redraw(); }, "Đã có đề xuất cho máy này.");
}
async function applyRec(download, redraw) {
  await act(async () => { await api("/api/system/recommend/apply", "POST", { download }); await loadState(); await redraw(); }, download ? "Đã áp dụng. Đang tải, xem tiến độ ở trang Hệ thống." : "Đã áp dụng cấu hình đề xuất.");
}

// --------------------------------------------------------------- setup guide
// Step-by-step first-time setup. Each step shows its state and a button that does the work.
let setupSig = "", setupTimer = null;
async function renderSetup(force = false) {
  let st;
  try { st = await api("/api/setup"); } catch { return; }
  if (tab !== "setup" || !$("#tab-setup")) return;
  const sig = JSON.stringify([st.steps, st.tasks.map((t) => [t.id, t.status, t.log.length, t.log.at(-1)]), st.rec.by, st.rec.need_gb, S.claude_cli]);
  if (!force && sig === setupSig) return;  // nothing changed: leave the page alone
  if (!force && $("#st-key")?.value) return;  // do not wipe an API key being typed
  setupSig = sig;
  const step = Object.fromEntries(st.steps.map((x) => [x.key, x]));
  const current = st.steps.find((x) => !x.done && !x.optional)?.key;
  const running = (key) => st.tasks.find((t) => t.key === key && t.status === "running");
  const taskLog = (key) => { const t = st.tasks.find((x) => x.key === key); return t ? `<div style="margin-top:8px"><span class="badge ${t.status === "done" ? "ok" : t.status === "error" ? "bad" : "run"}">${t.status === "done" ? "xong" : t.status === "error" ? "lỗi" : "đang chạy"}</span><pre class="log" style="max-height:130px;margin-top:6px">${esc(t.log.slice(-8).join("\n"))}</pre></div>` : ""; };
  const btn = (id, label, primary = false, busyKey = "") => `<button class="btn ${primary ? "primary" : ""} fit" id="${id}" ${busyKey && running(busyKey) ? 'disabled aria-busy="true"' : ""}>${label}</button>`;
  const body = {
    claude: () => {
      const c = step.claude;
      const useCodex = c.codex ? btn("st-codex", "Dùng Codex (đã có trên máy)") : "";
      const others = `<div class="muted" style="margin-top:8px">Không bắt buộc là Claude: máy đã có <b>Codex</b> thì dùng Codex, hoặc nhập Claude API key ở Cài đặt. Đổi AI và model bất cứ lúc nào ở <a href="#/settings">Cài đặt</a>.</div>`;
      if (c.state === "codex") return '<div class="muted">Đang dùng <b>Codex</b> để phân tích máy, viết và duyệt kịch bản. Muốn đổi sang AI khác thì vào <a href="#/settings">Cài đặt</a>.</div>';
      if (c.state === "ok") return '<div class="muted">Đã cài và đã đăng nhập. Chương trình dùng Claude Code để phân tích máy, viết và duyệt kịch bản mà không cần API key.</div>';
      if (c.state === "key") return '<div class="muted">Bạn đang dùng Claude API bằng API key. Vẫn có thể cài thêm Claude Code để không tốn phí API.</div><div class="row" style="margin-top:8px">' + btn("st-cc-install", "Cài Claude Code", false, "claude_code") + "<span></span></div>" + taskLog("claude_code");
      if (c.state === "login") return `<div class="muted">Đã cài. Giờ cần đăng nhập một lần: bấm <b>Mở cửa sổ đăng nhập</b>, trong cửa sổ đen vừa mở hãy làm theo hướng dẫn (trình duyệt sẽ mở để bạn đăng nhập tài khoản Claude), xong thì đóng cửa sổ đen đó và bấm <b>Kiểm tra đăng nhập</b>.</div>
        <div class="row" style="margin-top:8px">${btn("st-cc-login", "Mở cửa sổ đăng nhập", true)}${btn("st-cc-check", "Kiểm tra đăng nhập")}${useCodex}<span></span></div>${others}`;
      return `<div class="muted">Cần một AI để viết kịch bản. Cách dễ nhất là Claude Code: bấm nút dưới đây, chương trình tự cài Node.js (nếu thiếu) rồi cài Claude Code, mất vài phút. Windows có thể hỏi xin quyền cài đặt.</div>
        <div class="row" style="margin-top:8px">${btn("st-cc-install", "Cài Claude Code", true, "claude_code")}${useCodex}<a class="btn fit" href="#/settings">Tôi dùng API key thay thế</a><span></span></div>${others}${taskLog("claude_code")}`;
    },
    analyse: () => step.analyse.done
      ? `${recBody(st.rec)}<div class="row" style="margin-top:8px">${btn("st-analyse", "Phân tích lại")}<span></span></div>`
      : `<div class="muted">${step.claude.done ? "AI sẽ đọc GPU, VRAM, RAM, CPU và ổ đĩa trống của máy này, rồi chọn model ảnh, nhạc và clip AI phù hợp, kèm lý do. Mất khoảng nửa phút." : "Nên xong bước 1 trước để AI phân tích. Nếu không, chương trình dùng quy tắc có sẵn theo VRAM và RAM."}</div>
        <div class="row" style="margin-top:8px">${btn("st-analyse", step.claude.done ? "Nhờ AI phân tích máy" : "Đề xuất theo quy tắc có sẵn", true)}<span></span></div>`,
    install: () => {
      const i = step.install;
      if (!step.analyse.done) return '<div class="muted">Làm bước 2 trước để biết cần tải gì.</div>';
      if (i.done) return `<div class="muted">${step.apikey ? "Đã có FFmpeg. Máy này không cần ComfyUI hay model." : "Đã đủ: FFmpeg, ComfyUI và các model được chọn."}</div>`;
      if (!i.need_gb) return `<div class="muted">Còn thiếu: <b>${esc(i.missing.join(", "))}</b>. Chỉ là công cụ nhỏ, cài trong một hai phút.</div>
        <div class="row" style="margin-top:8px">${btn("st-install", `Cài ${esc(i.missing.join(", "))}`, true, "recommended")}<span></span></div>${taskLog("recommended")}`;
      return `<div class="muted">Còn thiếu: <b>${esc(i.missing.join(", "))}</b>. Một lần bấm sẽ cài và tải tất cả, khoảng ${i.need_gb} GB, có thể mất vài giờ tuỳ mạng. Bị ngắt giữa chừng thì bấm lại, nó tải tiếp.</div>
        <div class="row" style="margin-top:8px">${btn("st-install", `Cài và tải tất cả (~${i.need_gb} GB)`, true, "recommended")}<span></span></div>${taskLog("recommended")}`;
    },
    apikey: () => {
      const a = step.apikey;
      const done = a.done ? `<div class="muted">Đã xong. Ảnh: <b>${esc(a.image || "ComfyUI")}</b>${a.music ? ` · Nhạc nền: <b>${esc(a.music)}</b>` : ""}. Đổi nhà cung cấp ở <a href="#/settings">Cài đặt</a>.</div>` : `<div class="muted">Máy này tạo ảnh và nhạc qua API nên cần một API key. Gợi ý <b>replicate</b>: một key dùng cho cả ảnh (FLUX schnell, khoảng $0.003/ảnh) lẫn nhạc nền (MusicGen). Lấy key tại <a href="https://replicate.com/account/api-tokens" target="_blank" rel="noopener">replicate.com/account/api-tokens</a>, dán vào đây rồi bấm Lưu; chương trình tự chọn nguồn ảnh và nhạc.</div>`;
      return `${done}<div class="row" style="margin-top:8px;align-items:end"><div style="max-width:170px"><label>Nhà cung cấp</label><select id="st-key-name">${a.names.map((n) => `<option value="${esc(n)}">${esc(n)}${a.saved.includes(n) ? " (đã lưu)" : ""}</option>`).join("")}</select></div><div><label>API key</label><input id="st-key" type="password" autocomplete="off" placeholder="dán API key vào đây"></div>${btn("st-key-save", "Lưu", !a.done)}</div>`;
    },
    voice: () => {
      const v = step.voice.voices;
      const line = (ok, text, action) => `<div style="display:flex;gap:8px;align-items:center;padding:4px 0">${icon(ok ? "ok" : "off", ok ? "ok" : "off")}<span style="flex:1">${text}</span>${ok ? "" : action}</div>`;
      return `${line(v.vieneu, "<b>Tiếng Việt: VieNeu-TTS</b> (chạy CPU, 25 giọng có sẵn, nhân bản giọng)", btn("st-vieneu", "Cài", true, "tts_vieneu"))}
        ${line(v.aivis, "<b>Tiếng Nhật: AivisSpeech</b> (tải, cài rồi mở ứng dụng đó lên; chương trình tự nhận khi nó đang chạy)", '<a class="btn fit" href="https://aivis-project.com/" target="_blank" rel="noopener">Mở trang tải</a>')}
        <div class="muted">Chỉ cần ngôn ngữ bạn làm kênh. Các engine khác (F5-TTS, VOICEVOX) có ở trang Hệ thống.</div>${taskLog("tts_vieneu")}`;
    },
    youtube: () => step.youtube.done ? '<div class="muted">Đã có OAuth client. Kết nối từng kênh trong trang của kênh đó.</div>'
      : `<div class="muted">Cần một lần để chương trình được phép đăng video: (1) vào console.cloud.google.com tạo project; (2) bật YouTube Data API v3; (3) tạo màn hình đồng ý OAuth, thêm tài khoản của bạn vào Test users; (4) tạo OAuth client ID loại Desktop app và tải file JSON; (5) dán nội dung file đó vào trang Cài đặt, mục YouTube. Chưa cần đăng thì bỏ qua bước này.</div>
        <div class="row" style="margin-top:8px"><a class="btn fit" href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener">Mở Google Cloud</a><a class="btn fit" href="#/settings">Mở Cài đặt để dán</a><span></span></div>`,
    channel: () => step.channel.done ? '<div class="muted">Đã có kênh. Vào kênh để tạo video.</div><div class="row" style="margin-top:8px"><a class="btn primary fit" href="#/home">Mở danh sách kênh</a><span></span></div>'
      : '<div class="muted">Mỗi kênh có ngôn ngữ, giọng đọc, phong cách ảnh và tài khoản YouTube riêng.</div><div class="row" style="margin-top:8px"><a class="btn primary fit" href="#/c/new/settings">Tạo kênh</a><span></span></div>',
  };
  const doneCount = st.steps.filter((x) => x.done).length;
  $("#tab-setup").innerHTML = `<div class="card"><div class="head"><h2>Cài đặt ban đầu</h2><span class="badge ${doneCount === st.steps.length ? "ok" : "run"}">${doneCount}/${st.steps.length} bước xong</span></div>
      <div class="muted">Làm lần lượt từ trên xuống. Mỗi bước có nút bấm để chương trình tự làm; trang này tự cập nhật khi một bước xong.</div></div>
    ${st.steps.map((x, i) => `<div class="card" ${x.key === current ? 'style="border-color:var(--primary)"' : ""}>
      <div class="head"><h2>${icon(x.done ? "ok" : "off", x.done ? "ok" : "off")} <span style="vertical-align:3px">Bước ${i + 1}. ${esc(x.title)}</span></h2><span class="badge ${x.done ? "ok" : x.key === current ? "run" : ""}">${x.done ? "Xong" : x.key === current ? "Làm bước này" : x.optional ? "Tuỳ chọn" : "Chưa xong"}</span></div>
      ${body[x.key]()}</div>`).join("")}
    <div class="savebar"><button class="btn ${current ? "" : "primary"}" id="st-finish">${st.setup_done ? "Đã hoàn tất" : "Hoàn tất, ẩn hướng dẫn này"}</button><span class="muted">Mở lại bất cứ lúc nào ở menu bên trái, mục Bắt đầu.</span></div>`;
  const on = (id, fn) => { const e = $("#" + id); if (e) e.onclick = fn; };
  const again = () => renderSetup(true);
  const install = (key) => act(async () => { await api("/api/system/install/" + key, "POST"); await again(); });
  on("st-cc-install", () => install("claude_code"));
  on("st-cc-login", () => act(async () => { await api("/api/setup/claude/login", "POST"); }, "Đã mở cửa sổ đăng nhập. Đăng nhập xong thì bấm Kiểm tra đăng nhập."));
  on("st-cc-check", () => act(async () => { toast("Đang gọi thử Claude Code...", 5000); await api("/api/setup/claude/check", "POST"); await loadState(); await again(); }, "Claude Code đã sẵn sàng."));
  on("st-codex", () => act(async () => { await api("/api/settings", "POST", { writer_ai: "codex" }); await loadState(); await again(); }, "Đã chọn Codex."));
  on("st-key-save", () => act(async () => { const key = $("#st-key").value.trim(); if (!key) throw new Error("Chưa dán API key"); await api("/api/setup/apikey", "POST", { name: $("#st-key-name").value, key }); await loadState(); await again(); }, "Đã lưu API key và chọn nguồn ảnh, nhạc."));
  const useAI = step.claude.done || S.ai.writer.ready;
  on("st-analyse", () => act(async () => { toast(useAI ? "AI đang xem cấu hình máy, khoảng nửa phút..." : "Đang đọc cấu hình máy...", 8000); await api(useAI ? "/api/system/recommend/ai" : "/api/system/recommend/rule", "POST"); await loadState(); await again(); }, "Đã có đề xuất cho máy này."));
  on("st-install", async () => { if (!step.install.need_gb || await sure(`Cài và tải khoảng ${step.install.need_gb} GB về máy này?`)) act(async () => { await api("/api/system/recommend/apply", "POST", { download: true }); await loadState(); await again(); }, "Đang cài và tải. Bạn có thể làm bước 4 trong lúc chờ."); });
  on("st-vieneu", () => install("tts_vieneu"));
  on("st-finish", () => act(async () => { await api("/api/system/setup_done", "POST"); await loadState(); go("home"); }, "Đã xong phần cài đặt ban đầu."));
  clearInterval(setupTimer);
  setupTimer = setInterval(() => (tab === "setup" ? (window.VF_REMOTE && document.hidden ? null : renderSetup()) : clearInterval(setupTimer)), window.VF_REMOTE ? 5000 : 3000);
}

// ---------------------------------------------------------------------- home
function homeChannelMetrics(c, m) {
  const op = window.VFLegacyPlus?.getOpp?.(c.id);
  const ytV = c.yt?.views ?? views(m);
  const ytL = c.yt?.likes ?? likes(m);
  const ytC = c.yt?.comments ?? comments(m);
  const fbVids = m.filter((v) => v.meta?.fb);
  const fbV = op?.fb_views ?? fbVids.reduce((a, v) => a + (+(v.meta.fb.stats?.views ?? v.meta.fb.views ?? 0) || 0), 0);
  const fbL = op?.fb_likes ?? fbVids.reduce((a, v) => a + (+(v.meta.fb.stats?.likes ?? 0) || 0), 0);
  const fbC = op?.fb_comments ?? fbVids.reduce((a, v) => a + (+(v.meta.fb.stats?.comments ?? 0) || 0), 0);
  return { ytV, ytL, ytC, fbV, fbL, fbC, totV: ytV + fbV, totL: ytL + fbL, totC: ytC + fbC };
}
function buildHomeLiveParts() {
  const all = S.videos;
  const awaiting = all.filter((v) => ["review", "script_review", "refs", "music", "gate", "error"].includes(v.status));
  const reviewHtml = awaiting.length
    ? `<section class="card studio-review"><div class="head"><h2>Cần bạn quyết định</h2><span class="badge warn">${awaiting.length} video</span></div>${awaiting.slice(0, 3).map((v) => `<div class="studio-review-item"><div><strong>${esc(v.title || v.topic || "Video đang sản xuất")}</strong><span class="muted">${esc((STATUS[v.status] || [v.status])[0])} · ${esc(S.channels.find((c) => c.id === v.channel_id)?.name || "")}</span></div><button class="btn small primary" data-studio-review="${v.id}">Mở xử lý</button></div>`).join("")}${awaiting.length > 3 ? '<a class="btn small" href="#/queue">Xem toàn bộ hàng đợi</a>' : ""}</section>`
    : "";
  const kpi = (n, l) => `<div class="kpi"><div class="n">${n}</div><div class="l">${l}</div></div>`;
  const chans = myChannels();
  const totalAllViews = chans.reduce((sum, c) => sum + homeChannelMetrics(c, vidsOf(c.id)).totV, 0);
  const kpisHtml = `${kpi(chans.length, "Kênh")}${kpi(count(all, "queued", "running"), "Đang sản xuất")}${kpi(count(all, "review", "script_review", "refs", "music", "gate"), "Chờ bạn duyệt")}${kpi(count(all, "scheduled"), "Đã hẹn giờ")}${kpi(count(all, "published"), "Đã đăng")}${kpi(totalAllViews.toLocaleString("vi-VN"), "Lượt xem (YT + FB)")}`;
  const channelsHtml = chans.length
    ? `<div class="table-wrap"><table><thead><tr><th>Kênh</th><th>Tiềm năng</th><th>Kết nối</th><th class="num">Video</th><th class="num">Chờ duyệt</th><th class="num">Hẹn giờ</th><th class="num">Đã đăng</th><th class="num">Lượt xem</th><th class="num">Thích</th><th class="num">Bình luận</th><th>Hoạt động</th></tr></thead><tbody>
    ${chans.map((c) => {
      const m = vidsOf(c.id), n = count(m, "review", "script_review", "refs", "music", "gate");
      const mt = homeChannelMetrics(c, m);
      const titleHtml = window.VFLegacyPlus ? VFLegacyPlus.chanTitleHtml(c) : esc(c.name);
      const tierHtml = window.VFLegacyPlus ? VFLegacyPlus.oppBadgeHtml(c.id) : "—";
      const connHtml = `<div style="display:flex;gap:4px;flex-wrap:wrap">${c.yt_connected ? `<span class="badge ok" title="${esc(c.yt_title || "YouTube")}">YT</span>` : '<span class="badge" title="Chưa nối YouTube">YT –</span>'}${c.fb?.connected ? `<span class="badge ok" title="Trang ${esc(c.fb.page_name || "Facebook")}">FB</span>` : ""}${c.config?.explainer_graphics ? '<span class="badge run" title="Đồ hoạ Bản đồ & Dữ liệu 0 credit">Map</span>' : ""}</div>`;
      return `<tr class="click" data-cid="${c.id}">
      <td><div style="display:flex;gap:11px;align-items:center"><span class="avatar" aria-hidden="true">${esc(c.name.slice(0, 1).toUpperCase())}</span><div><a class="name" href="${hashOf("channel", c.id)}">${titleHtml}</a><div class="muted">${esc(langLabel(c.config.language))} · ${c.config.format === "short" ? "Short dọc" : "Video dài " + c.config.duration_min + " phút"}</div></div></div></td>
      <td>${tierHtml}</td>
      <td>${connHtml}</td>
      <td class="num">${m.length}</td><td class="num">${n ? `<span class="badge warn">${n}</span>` : 0}</td><td class="num">${count(m, "scheduled")}</td><td class="num">${count(m, "published")}</td>
      <td class="num" title="YouTube: ${nf(mt.ytV)} · Facebook: ${nf(mt.fbV)}">${nf(mt.totV)}${mt.fbV ? `<div class="muted" style="font-size:11px">FB ${nf(mt.fbV)}</div>` : ""}</td>
      <td class="num" title="YouTube: ${nf(mt.ytL)} · Facebook: ${nf(mt.fbL)}">${nf(mt.totL)}</td>
      <td class="num" title="YouTube: ${nf(mt.ytC)} · Facebook: ${nf(mt.fbC)}">${nf(mt.totC)}</td>
      <td class="muted">${ago(Math.max(0, ...m.map((v) => v.updated_at || 0)))}</td></tr>`;
    }).join("")}</tbody></table></div>`
    : emptyState("Chưa có kênh nào. Mỗi kênh có ngôn ngữ, giọng đọc, phong cách và tài khoản YouTube riêng.", "");
  return { kpisHtml, reviewHtml, channelsHtml };
}
function bindHomeReviewAndTable(root) {
  root.querySelectorAll("[data-studio-review]").forEach((b) => { b.onclick = () => openDetail(+b.dataset.studioReview); });
  const table = root.querySelector("#home-channels-wrap table");
  if (table) table.onclick = (e) => { const tr = e.target.closest("tr[data-cid]"); if (tr && !e.target.closest("a")) go("channel", +tr.dataset.cid); };
}
function updateHomeLive() {
  const kp = $("#home-kpis"), rv = $("#home-review"), cw = $("#home-channels-wrap");
  if (!kp || !cw) return renderHome($("#view"));
  const { kpisHtml, reviewHtml, channelsHtml } = buildHomeLiveParts();
  if (kp._lastHtml !== kpisHtml) { kp._lastHtml = kpisHtml; kp.innerHTML = kpisHtml; }
  if (rv && rv._lastHtml !== reviewHtml) { rv._lastHtml = reviewHtml; rv.innerHTML = reviewHtml; }
  if (cw._lastHtml !== channelsHtml) { cw._lastHtml = channelsHtml; cw.innerHTML = channelsHtml; }
  bindHomeReviewAndTable($("#view"));
}
function renderHome(el) {
  if (isWorker()) return renderWorkerHome(el);
  setTimeout(() => { if (boardRows.length) drawBoard(); loadBoard(); if (!boardTimer) boardTimer = setInterval(() => { if (!document.hidden) loadBoard(); }, 6000); });
  const { kpisHtml, reviewHtml, channelsHtml } = buildHomeLiveParts();
  const onboard = !S.settings.onboard_done && !S.channels.length ? `<div class="card"><h2>Bạn đã có bản cũ?</h2>
    <div class="muted">Nếu trước đây bạn đã dùng bản Python (hoặc một bản khác), nhập đường dẫn thư mục đó để chép <b>dữ liệu (kênh, cài đặt) và model</b> sang — khỏi tải lại vài GB. Nếu đây là máy mới hoàn toàn thì bấm "Bắt đầu mới".</div>
    <div class="row" style="margin-top:10px"><input id="ob-path" placeholder="Vd: D:\\video_factory" style="flex:1;min-width:240px"><button class="btn primary fit" id="ob-import">Chép sang</button><button class="btn fit" id="ob-skip">Bắt đầu mới</button></div>
    <div class="muted" id="ob-status" style="margin-top:6px"></div></div>` : "";
  const modeCard = !S.settings.machine_mode && !S.settings.gpu_rent ? `<div class="card"><h2>Máy này chạy model AI thế nào?</h2>
    <div class="muted">Chọn một lần, đổi lại được ở Cài đặt.</div>
    <div class="grid" style="margin-top:10px">
      <button class="btn" id="mode-local" style="text-align:left;padding:14px;height:auto"><b>Dùng card đồ hoạ của máy này</b><br><span class="muted">Ảnh, giọng, nhạc, clip chạy trên máy. Cần card mạnh (từ 12 GB VRAM), tải model vài chục GB.</span></button>
      <button class="btn primary" id="mode-rent" style="text-align:left;padding:14px;height:auto"><b>Thuê GPU ngoài theo giờ</b><br><span>Máy này chỉ viết kịch bản, dựng và đăng video; mọi model chạy trên GPU thuê (Vast.ai). Không cài model gì, giao diện chỉ còn kênh và cài đặt.</span></button>
    </div></div>` : "";
  el.innerHTML = `<section class="card mb" id="mach-board" aria-label="Máy của bạn"><div class="head"><h2>Máy của bạn</h2><span class="muted" id="mb-at"></span></div><div class="mb-grid">${boardRows.length ? "" : loading("Đang đọc thông số các máy…")}</div></section><dialog class="mb-dlg" aria-label="Máy"></dialog>${modeCard}${onboard}${S.settings.setup_done || S.settings.gpu_rent ? "" : note('Phần cài đặt ban đầu chưa xong. <a href="#/setup"><b>Mở hướng dẫn cài đặt từng bước</b></a> để chương trình tự cài những gì còn thiếu.')}
    <div class="kpis" id="home-kpis">${kpisHtml}</div>
    <div id="home-review">${reviewHtml}</div>
    <div class="card"><div class="head"><h2>Tất cả kênh</h2><button class="btn primary" id="ch-new">${icon("plus")}Tạo kênh</button></div><div id="home-channels-wrap">${channelsHtml}</div></div>
`;
  if (boardRows.length) drawBoard();
  if ($("#home-kpis")) $("#home-kpis")._lastHtml = kpisHtml;
  if ($("#home-review")) $("#home-review")._lastHtml = reviewHtml;
  if ($("#home-channels-wrap")) $("#home-channels-wrap")._lastHtml = channelsHtml;
  $("#ch-new").onclick = () => go("channel", null, "settings");
  bindHomeReviewAndTable(el);
  window.VFLegacyPlus?.ensureOpportunities?.().then(() => { if (route.page === "home" && !isWorker()) updateHomeLive(); });
  if ($("#ob-skip")) $("#ob-skip").onclick = () => act(async () => { await api("/api/onboard/skip", "POST"); await loadState(); render(); });
  if ($("#mode-local")) $("#mode-local").onclick = () => act(async () => { await api("/api/settings", "POST", { machine_mode: "local", gpu_rent: false }); await loadState(); go("setup"); });
  if ($("#mode-rent")) $("#mode-rent").onclick = () => act(async () => { await api("/api/settings", "POST", { machine_mode: "rent", gpu_rent: true, local_faces_auto: false, setup_done: true }); await loadState(); go("settings"); }, "Đã chọn thuê GPU. Nhập API key Vast.ai và khoá R2 ở mục GPU thuê.");
  if ($("#ob-import")) $("#ob-import").onclick = () => act(async () => {
    const path = $("#ob-path").value.trim();
    if (!path) { toast("Nhập đường dẫn thư mục cũ, hoặc bấm 'Bắt đầu mới'."); return; }
    await api("/api/onboard/import", "POST", { path });
    const st = $("#ob-status");
    const poll = setInterval(async () => {
      const s = await api("/api/onboard/status");
      const bar = s.running && s.percent != null ? `<div class="bar" style="margin-top:4px"><i style="width:${s.percent}%"></i></div>` : "";
      st.innerHTML = (s.error ? `<span class="err">Lỗi: ${esc(s.error)}</span>` : esc(s.step || "")) + bar;
      if (!s.running) { clearInterval(poll); if (s.done) { toast("Đã chép xong dữ liệu và model!"); await loadState(); render(); } }
    }, window.VF_REMOTE ? 5000 : 1200);
  });
}

// What a worker shows on its own screen: where it is managed, what it is doing, and the channels still kept
// only here (moved to the server in one click: channels, their logins, this machine's keys and AI sign-ins).
function renderWorkerHome(el) {
  const all = S.videos, C = S.cloud || {};
  const own = S.channels.filter((c) => !c.config.hub_key && !c.config.handed_over);
  const run = all.find((v) => v.status === "running");
  const portal = C.portal_url ? `<a href="${esc(C.portal_url)}" target="_blank" rel="noopener"><b>${esc(C.portal_url)}</b></a>` : "portal";
  const tone = !C.connected ? ["#ef4444", "MẤT KẾT NỐI"] : run ? ["#3b82f6", "ĐANG LÀM VIDEO"] : count(all, "queued") ? ["#f59e0b", "CÓ VIỆC ĐANG CHỜ"] : ["#22c55e", "SẴN SÀNG"];
  el.innerHTML = `<style>@keyframes wkpulse{0%{box-shadow:0 0 0 0 ${tone[0]}aa}70%{box-shadow:0 0 0 14px ${tone[0]}00}100%{box-shadow:0 0 0 0 ${tone[0]}00}}
      .wk-hero{position:relative;overflow:hidden;border-radius:18px;padding:26px 28px;margin-bottom:16px;color:#e5e7eb;background:radial-gradient(1200px 300px at 0% 0%,${tone[0]}33,transparent 60%),linear-gradient(135deg,#0b1020,#111827 55%,#0f172a);border:1px solid ${tone[0]}55;box-shadow:0 10px 40px rgba(0,0,0,.35)}
      .wk-hero a{color:#93c5fd}.wk-dot{width:14px;height:14px;border-radius:50%;background:${tone[0]};animation:wkpulse 1.8s infinite;flex:0 0 auto}
      .wk-tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-top:18px}
      .wk-tile{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.08);border-radius:12px;padding:10px 12px}
      .wk-tile .l{font-size:11px;letter-spacing:.08em;text-transform:uppercase;opacity:.65}.wk-tile .v{font-size:22px;font-weight:800;margin:2px 0}
      .wk-bar{height:5px;border-radius:9px;background:rgba(255,255,255,.1);overflow:hidden}.wk-bar i{display:block;height:100%;border-radius:9px}</style>
    <div class="wk-hero">
      <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
        <span class="wk-dot"></span><div style="flex:1;min-width:220px">
          <div style="font-size:12px;letter-spacing:.14em;opacity:.7">VIDEO FACTORY · WORKER</div>
          <div style="font-size:30px;font-weight:800;line-height:1.15">${esc(C.worker || "Máy này")}</div></div>
        <div style="text-align:right"><div style="font-weight:800;letter-spacing:.1em;color:${tone[0]}">${tone[1]}</div><div style="font-size:13px;opacity:.7">${C.connected ? "đã kết nối server" : "đang thử kết nối lại"}</div></div>
      </div>
      <div style="font-size:16px;margin-top:14px">${run ? `▶ <b>${esc(run.title || run.topic || "video")}</b> — ${esc(run.step || STAGE[run.stage] || run.stage || "bắt đầu")} · ${Math.round((run.progress || 0) * 100)}%` : count(all, "queued") ? `${count(all, "queued")} video đang chờ trên máy này.` : "Đang rảnh, chờ việc từ server."}</div>
      ${run ? `<div class="wk-bar" style="margin-top:8px;height:7px"><i style="width:${Math.round((run.progress || 0) * 100)}%;background:${tone[0]}"></i></div>` : ""}
      ${C.error && !C.connected ? `<div style="margin-top:8px;color:#fca5a5">${esc(C.error)}</div>` : ""}${C.round_error ? `<div style="margin-top:6px;font-size:13px;color:#fcd34d">${esc(C.round_error)}</div>` : ""}
      <div id="wk-tiles" class="wk-tiles"></div>
      <div style="margin-top:14px;font-size:13px;opacity:.75">Kênh, video, duyệt video và API key: quản lý trên portal ${portal}. Model của máy: trang <a href="#/system">Model &amp; công cụ</a>.</div></div>
    ${own.length ? `<div class="card" style="border-color:var(--warn,#d97706)"><h2>Còn ${own.length} kênh chỉ nằm trên máy này</h2>
      <div class="muted"><b>${own.map((c) => esc(c.name)).join(", ")}</b>. Đưa lên server để quản lý trên portal; máy nào rảnh cũng làm được video cho kênh.
      Đi kèm: thiết lập kênh, nhân vật và ảnh chân dung, trí nhớ series, kế hoạch sách, đăng nhập YouTube / Facebook của kênh, API key và đăng nhập Claude Code / Codex của máy này. Video đã làm vẫn ở máy này.</div>
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="wk-push">Đưa ${own.length} kênh lên server</button></div></div>` : ""}
    <div id="wk-act"></div>
    <details class="card"><summary class="muted" style="cursor:pointer">Đổi mã ghép nối</summary>
      <div class="muted" style="margin:8px 0">Chỉ khi máy bị thu hồi hoặc chuyển sang portal khác: dán mã mới do portal cấp (trang Máy → Thêm máy).</div>
      <div class="row"><input id="wk-code" placeholder="Mã ghép nối mới" autocomplete="off"><button class="btn fit" id="wk-pair">Lưu mã</button></div></details>`;
  if ($("#wk-push")) $("#wk-push").onclick = () => act(async () => {
    const r = await api("/api/cloud/push", "POST", { logins: true, hand_over: true });
    const k = await api("/api/cloud/push", "POST", { keys: true }).catch(() => ({}));
    await loadState(); render();
    toast(`Đã đưa lên server: ${(r.pushed || []).join(", ") || "không có kênh nào"}${(k.keys || []).length ? ` · ${k.keys.length} key` : ""}${(r.skipped_files || []).length ? ` · file quá lớn không gửi: ${r.skipped_files.join(", ")}` : ""}`, 8000);
  });
  drawActivity();
  $("#wk-pair").onclick = () => act(async () => {
    const code = $("#wk-code").value.trim();
    if (!code) throw new Error("Dán mã ghép nối trước.");
    await api("/api/settings", "POST", { cloud_pairing: code });
    $("#wk-code").value = "";
    setTimeout(async () => { await loadState(); render(); }, 4000);
  }, "Đã lưu mã ghép nối. Máy đang kết nối lại.");
}

// The worker's activity: videos in its queue, installs / downloads / AI tasks, and what happened lately
// (commands from the portal included). Refreshed every 5 s while "Máy này" is open.
const AUDIT_KIND = { command: "Lệnh từ portal", task: "Cài đặt / tải", video: "Video" };
async function drawActivity() {
  clearTimeout(drawActivity.t);
  const box = $("#wk-act");
  if (!box || !isWorker()) return;
  let a;
  try { a = await api("/api/worker/activity"); } catch { drawActivity.t = setTimeout(drawActivity, 10000); return; }
  if (!$("#wk-act")) return;
  const when = (ms) => new Date(ms).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
  const tiles = $("#wk-tiles"), m = a.m || {};
  if (tiles) {  // live load of the machine, coloured by how hard it is working
    const col = (p, hot) => (hot || p > 90 ? "#ef4444" : p > 70 ? "#f59e0b" : "#22c55e");
    const tile = (l, v, p, sub = "", hot = false) => `<div class="wk-tile"><div class="l">${l}</div><div class="v">${v}</div><div class="wk-bar"><i style="width:${Math.max(0, Math.min(100, p || 0))}%;background:${col(p || 0, hot)}"></i></div><div style="font-size:12px;opacity:.65;margin-top:4px">${sub}</div></div>`;
    const t = [];
    if (m.cpu != null) t.push(tile("CPU", `${Math.round(m.cpu)}%`, m.cpu, m.cpu_temp ? `${m.cpu_temp}°C` : "", m.cpu_temp >= 90));
    if (m.ram_total_gb) t.push(tile("RAM", `${Math.round((100 * m.ram_used_gb) / m.ram_total_gb)}%`, (100 * m.ram_used_gb) / m.ram_total_gb, `${m.ram_used_gb} / ${m.ram_total_gb} GB`));
    for (const g of m.gpus || []) {
      t.push(tile("GPU", `${g.util ?? "?"}%`, g.util, `${esc(g.name.replace("NVIDIA GeForce ", ""))}${g.power_w != null ? ` · ${Math.round(g.power_w)} W` : ""}`));
      if (g.temp != null) t.push(tile("Nhiệt độ GPU", `${g.temp}°C`, g.temp, g.fan != null ? `quạt ${g.fan}%` : "", g.temp >= 85));
      if (g.mem_total_gb) t.push(tile("VRAM", `${g.mem_used_gb} GB`, (100 * g.mem_used_gb) / g.mem_total_gb, `trên ${g.mem_total_gb} GB`));
    }
    if (m.disk_total_gb) t.push(tile("Ổ đĩa trống", `${Math.round(m.disk_free_gb)} GB`, (100 * (m.disk_total_gb - m.disk_free_gb)) / m.disk_total_gb, `trên ${Math.round(m.disk_total_gb)} GB`, m.disk_free_gb < 20));
    tiles.innerHTML = t.join("");
  }
  const running = a.tasks.filter((t) => t.status === "running");
  box.innerHTML = `<div class="card"><h2>Đang chạy</h2>
      ${a.videos.length ? `<div class="table-wrap"><table><tbody>${a.videos.map((v) => `<tr><td>${v.now ? '<span class="badge run">đang làm</span>' : `<span class="badge">${esc(STATUS[v.status]?.[0] || v.status)}</span>`}</td><td><b>${esc(v.title)}</b>${v.hub ? ' <span class="muted">(từ server)</span>' : ""}</td><td class="muted">${v.now || v.status === "running" ? `${esc(STAGE[v.stage] || v.stage || "bắt đầu")} ${Math.round(v.progress * 100)}%` : ""}</td></tr>`).join("")}</tbody></table></div>` : '<div class="muted">Không có video nào trong hàng đợi của máy.</div>'}
      ${running.length ? `<h3>Cài đặt, tải về, AI trên máy</h3>${running.map((t) => `<div style="margin-bottom:6px"><b>${esc(t.title)}</b> <span class="badge run">đang chạy</span><div class="muted" style="font-family:monospace;font-size:12px">${esc(t.last)}</div></div>`).join("")}` : ""}</div>
    <div class="card"><h2>Lịch sử</h2>${a.audit.length ? `<div class="table-wrap"><table><tbody>${a.audit.map((x) => `<tr><td class="muted" style="white-space:nowrap">${when(x.at)}</td><td style="white-space:nowrap">${esc(AUDIT_KIND[x.kind] || x.kind)}</td><td>${esc(x.text)}</td><td>${x.status ? `<span class="badge ${/lỗi|error/.test(x.status) ? "bad" : x.status === "running" ? "run" : "ok"}">${esc(x.status === "running" ? "bắt đầu" : x.status === "done" ? "xong" : x.status)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div>` : '<div class="muted">Chưa có gì.</div>'}</div>`;
  // through the portal each look is an answer billed by the database: every 30 s there (and not while the tab is hidden),
  // every 5 s on the machine itself
  drawActivity.t = setTimeout(function again() { if (window.VF_REMOTE && document.hidden) { drawActivity.t = setTimeout(again, 30000); return; } drawActivity(); }, window.VF_REMOTE ? 120000 : 5000);
}

// ------------------------------------------------------------- usage: AI tokens, API calls, GPU hours, money
async function renderUsage(el) {
  el.innerHTML = `<div class="card"><div class="head"><h2>Mức dùng</h2></div>${loading("Đang đọc mức dùng…")}</div>`;
  let d; try { d = await api("/api/usage"); } catch (e) { el.innerHTML = `<div class="card"><div class="head"><h2>Mức dùng</h2></div><p class="muted">${esc(e.message)}</p></div>`; return; }
  const usd = (n) => n ? `$${(+n).toFixed(n < 1 ? 3 : 2)}` : "$0";
  const since = (t) => t ? new Date(t * 1000).toLocaleDateString("vi-VN") : "";
  const rows = d.spend.providers, ai = rows.filter((r) => r.kind === "ai"), apis = rows.filter((r) => r.kind !== "ai" && (r.calls || r.usd));
  const KIND = { image: "Ảnh", voice: "Giọng", music: "Nhạc", sfx: "Tiếng động" };
  const U = d.summary || {}, sum = (b) => b ? `${fmtTokens(b.tokens)} token · ${b.videos} video · ${fmtDur(b.work_sec)}${b.cost_usd ? ` · ≈ ${usd(b.cost_usd)}` : ""}` : "—";
  const aiTotal = ai.reduce((a, r) => a + (r.usd || 0), 0), apiTotal = apis.reduce((a, r) => a + (r.usd || 0), 0), g = d.gpu || {};
  el.innerHTML = `<div class="card"><div class="head"><h2>Mức dùng</h2><span class="muted">Tiền là ước tính theo bảng giá; số thật nằm ở trang của từng nhà cung cấp</span></div>
      <div class="us-tot"><div><span class="eyebrow">AI</span><b>${usd(aiTotal)}</b></div><div><span class="eyebrow">API</span><b>${usd(apiTotal)}</b></div><div><span class="eyebrow">GPU thuê</span><b>${usd(g.all?.cost)}</b></div><div><span class="eyebrow">Tổng</span><b>${usd(aiTotal + apiTotal + (g.all?.cost || 0))}</b></div></div>
      <dl class="us-sum"><div><dt>Hôm nay</dt><dd>${sum(U.today)}</dd></div><div><dt>Tháng này</dt><dd>${sum(U.month)}</dd></div><div><dt>Tổng cộng</dt><dd>${sum(U.total)}</dd></div></dl></div>
    <div class="card"><div class="head"><h2>AI viết và duyệt</h2></div>
      <table class="list us-table"><thead><tr><th>AI</th><th class="num">Lượt gọi</th><th class="num">Token vào</th><th class="num">Token ra</th><th class="num">Tiền</th><th>Tính từ</th></tr></thead>
      <tbody>${ai.map((r) => `<tr><td><b>${esc(r.label)}</b></td><td class="num">${nf(r.calls)}</td><td class="num">${fmtTokens(r.tokens_in)}</td><td class="num">${fmtTokens(r.tokens_out)}</td><td class="num">${r.id === "anthropic" ? usd(r.usd) : r.usd ? usd(r.usd) : '<span class="muted">theo gói</span>'}</td><td class="muted">${since(r.since)}</td></tr>`).join("")}</tbody></table></div>
    <div class="card"><div class="head"><h2>API ảnh, giọng, nhạc</h2></div>
      ${apis.length ? `<table class="list us-table"><thead><tr><th>Dịch vụ</th><th>Loại</th><th class="num">Lượt gọi</th><th class="num">Khối lượng</th><th class="num">Tiền</th><th>Tính từ</th></tr></thead>
      <tbody>${apis.map((r) => `<tr><td><b>${esc(r.label)}</b></td><td>${esc(KIND[r.kind] || r.kind)}</td><td class="num">${nf(r.calls)}</td><td class="num">${(+r.units || 0).toLocaleString("vi-VN")} ${esc(r.unit || "")}</td><td class="num">${usd(r.usd)}</td><td class="muted">${since(r.since)}</td></tr>`).join("")}</tbody></table>` : '<p class="muted">Chưa gọi API nào.</p>'}</div>
    <div class="card"><div class="head"><h2>GPU thuê</h2></div>
      <table class="list us-table"><thead><tr><th></th><th class="num">Số lần thuê</th><th class="num">Giờ chạy</th><th class="num">Tiền</th></tr></thead>
      <tbody><tr><td><b>Tháng này</b></td><td class="num">${g.month?.n || 0}</td><td class="num">${(g.month?.hours || 0).toLocaleString("vi-VN")} giờ</td><td class="num">${usd(g.month?.cost)}</td></tr>
      <tr><td><b>Tổng cộng</b></td><td class="num">${g.all?.n || 0}</td><td class="num">${(g.all?.hours || 0).toLocaleString("vi-VN")} giờ</td><td class="num">${usd(g.all?.cost)}</td></tr></tbody></table></div>`;
}
// ------------------------------------------------------------- cleanup: heavy files of published videos
function renderCleanup(el) {
  const pub = S.videos.filter((v) => v.status === "published" && v.has_video).length;
  el.innerHTML = `<div class="card"><div class="head"><h2>Dọn dẹp</h2></div>
    <p class="muted">Xoá file nặng (video, ảnh, giọng) của các video đã đăng YouTube để nhẹ ổ. Video vẫn còn trên YouTube và vẫn nằm trong danh sách, thống kê. Muốn lấy lại file thì phải dựng lại.</p>
    <div class="row"><button class="btn primary fit" id="cleanup-pub" ${pub ? "" : "disabled"}>Dọn file ${pub} video đã đăng</button></div></div>`;
  if ($("#cleanup-pub")) $("#cleanup-pub").onclick = async () => { if (await sure("Xoá file nặng (video/ảnh/giọng) của các video ĐÃ ĐĂNG để nhẹ ổ? Video vẫn còn trên YouTube và vẫn hiện trong danh sách. Muốn tải lại file thì phải dựng lại.")) act(async () => { const r = await api("/api/cleanup/published", "POST"); await pollVideos(); toast(r.count ? `Đã dọn ${r.count} video, giải phóng ${r.freed_mb} MB.` : "Không có video đã đăng nào để dọn.", 5000); }); };
}
function usageCard() {
  const U = S.usage;
  if (!U) return "";
  const col = (b, label) => `<div class="kpi" style="text-align:left">
    <div class="l" style="font-weight:600;color:var(--text)">${label}</div>
    <div class="n" style="font-size:22px">${fmtTokens(b.tokens)} <span class="l" style="display:inline">token</span></div>
    <div class="l">${b.videos} video · ${fmtDur(b.work_sec)}${b.cost_usd ? ` · ≈ $${b.cost_usd.toFixed(2)}` : ""}</div></div>`;
  // Claude API returns the current rate-limit window in response headers (not a plan balance).
  const L = S.ai_limits || {};
  const rem = L.tokens_remaining ?? L.input_remaining, lim = L.tokens_limit ?? L.input_limit;
  let limHtml = "";
  if (rem != null && lim) {
    const pct = Math.max(0, Math.min(100, Math.round((rem / lim) * 100)));
    limHtml = `<div style="margin-top:12px">
      <div class="l" style="margin-bottom:4px">Giới hạn tốc độ Claude API — cửa sổ hiện tại còn <b>${pct}%</b> token (${fmtTokens(rem)}/${fmtTokens(lim)})${L.reset ? `, đặt lại sau ${esc(String(L.reset))}` : ""}</div>
      <div style="height:8px;border-radius:999px;background:var(--border);overflow:hidden"><div style="height:100%;width:${pct}%;background:${pct < 15 ? "var(--danger,#e5484d)" : "var(--accent,#3b82f6)"}"></div></div></div>`;
  }
  return `<div class="card"><div class="head"><h2>Mức dùng AI</h2><span class="muted">token và thời gian app đã dùng</span></div>
    <div class="kpis">${col(U.today, "Hôm nay")}${col(U.month, "Tháng này")}${col(U.total, "Tổng cộng")}</div>
    ${limHtml}
    
    <div class="row" style="margin-top:12px;border-top:1px solid var(--border);padding-top:12px"><button class="btn fit" id="cleanup-pub">Dọn file các video đã đăng (nhẹ ổ)</button><span class="muted">Xoá file nặng (video, ảnh, giọng) của các video đã đăng YouTube — vẫn giữ video trong danh sách và thống kê.</span></div></div>`;
}

// --------------------------------------------------------------------- queue
const FILTERS = [["", "Tất cả"], ["active", "Đang chạy"], ["need", "Chờ duyệt"], ["scheduled", "Đã hẹn giờ"], ["published", "Đã đăng"], ["error", "Lỗi"]];
function filterBar() { return `<div class="tabs" id="vfilter">${FILTERS.map(([k, l]) => `<button data-f="${k}" aria-pressed="${listFilter.status === k}">${l}</button>`).join("")}</div>`; }
function bindFilter() { $("#vfilter").onclick = (e) => { if (e.target.dataset.f !== undefined) { listFilter.status = e.target.dataset.f; document.querySelectorAll("#vfilter button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.f === listFilter.status)); drawVideoList(); } }; }
function renderQueue(el) {
  // two tabs: what is being made or waits for the owner, and what is scheduled to go public
  const n = (st) => S.videos.filter((v) => st.includes(v.status)).length;
  const work = n(["review", "script_review", "refs", "music", "gate", "running", "uploading", "queued", "error"]), sched = n(["scheduled"]);
  if (!["work", "scheduled"].includes(listFilter.status)) listFilter.status = "work";
  el.innerHTML = `<div class="card"><div class="head"><h2>Hàng đợi</h2></div>
    <div class="vf-tabs" id="vfilter" role="tablist" aria-label="Hàng đợi">
      <button type="button" role="tab" data-f="work" aria-pressed="${listFilter.status === "work"}" aria-selected="${listFilter.status === "work"}">Đang làm <span class="badge">${work}</span></button>
      <button type="button" role="tab" data-f="scheduled" aria-pressed="${listFilter.status === "scheduled"}" aria-selected="${listFilter.status === "scheduled"}">Hẹn giờ <span class="badge">${sched}</span></button>
    </div><div id="vlist"></div></div>`;
  $("#vfilter").onclick = (e) => { const b = e.target.closest("[data-f]"); if (!b) return; listFilter.status = b.dataset.f; document.querySelectorAll("#vfilter [data-f]").forEach((x) => { x.setAttribute("aria-pressed", x === b); x.setAttribute("aria-selected", x === b); }); drawVideoList(); };
  drawVideoList();
  window.VFLegacyPlus?.enhanceQueuePage?.(el);
}

// ------------------------------------------------------------------- channel
function connectYouTube(cid) {
  return act(async () => {
    const r = await api(`/api/youtube/connect/${cid}`);
    window.open(r.url, "_blank");
    toast("Đăng nhập Google ở tab mới, xong quay lại đây.", 8000);
    let shut = null;
    const t = setInterval(async () => { await loadState(); if (S.channels.find((c) => c.id === cid)?.yt_connected) { clearInterval(t); document.querySelector("dialog.vf-dlg[data-yt]")?.close("no"); if (route.page === "channel" && route.sub === "overview") render(); else drawSide(); } }, 3000);
    setTimeout(() => clearInterval(t), 300000);
    // the Google account may live in another machine's browser: Google then sends that browser to its own 127.0.0.1,
    // which cannot connect - the address it shows still holds the answer, pasted here
    setTimeout(() => { const d = [...document.querySelectorAll("dialog.vf-dlg")].pop(); if (d) d.dataset.yt = "1"; }, 0);
    const pasted = await vfDialog(`Đăng nhập trên <b>máy khác</b>? Mở link này ở trình duyệt máy đó:\n<input readonly value="${esc(r.url)}" onclick="this.select()" style="width:100%;font-size:12px">\nBấm Tiếp tục đến cuối; nếu trang cuối báo không vào được ${r.direct ? "trang (máy đó không có Tailscale)" : "127.0.0.1"}, chép cả địa chỉ trên thanh địa chỉ của trang đó, dán vào ô dưới.\n(${r.direct ? "Đăng nhập ở máy có Tailscale" : "Đăng nhập ngay trên máy này"} thì không cần: cửa sổ tự đóng, kênh tự kết nối.)`, "Kết nối", false, true, "", "Đóng");
    if (pasted && pasted.trim()) {
      const f = await api("/api/youtube/finish", "POST", { url: pasted.trim() });
      toast(`Đã kết nối kênh YouTube: ${f.title}`, 6000);
      clearInterval(t); await loadState(); render();
    }
  });
}
function renderChannel(el) {
  const ch = curChannel();
  if (!ch) {  // new channel, or one that no longer exists
    if (route.cid !== null) return go("home");
    editChannel = { id: null, name: wizardName, config: { ...S.channel_defaults, ...(wizardDraft || {}) } };
    if (!wizardDraft && route.sub !== "form") { el.innerHTML = '<div class="card"><h2>Kênh mới</h2><div class="muted">Trả lời vài câu hỏi để chương trình thiết lập kênh cho bạn.</div><div class="row" style="margin-top:10px"><button class="btn primary fit" id="wz-open">Bắt đầu thiết lập</button><button class="btn fit" id="wz-form">Tự điền form đầy đủ</button><span></span></div></div>'; $("#wz-open").onclick = () => channelWizard(); $("#wz-form").onclick = () => { wizardDraft = {}; render(); }; if (!$("#wizard")) channelWizard(); return; }
    wizardDraft = null;
    return renderChannelForm(el);
  }
  const mine = vidsOf(ch.id);
  if (route.sub === "settings") { editChannel = structuredClone(ch); renderChannelForm(el); return chAutoSave(el); }
  if (route.sub === "videos") { listFilter = { cid: ch.id, status: listFilter.cid === ch.id ? listFilter.status : "" }; return renderVideos(el, ch); }
  if (route.sub === "comments") { el.innerHTML = `<div class="cm-cols"><div class="card" id="cm-card"><div class="head"><h2>Bình luận</h2></div>${loading("Đang tải bình luận…")}</div><div class="card cm-auto"><div class="head"><h2>Kênh tự bình luận</h2></div><div id="cm-auto"></div></div></div>`; chPartInline($("#cm-auto"), "Bình luận tự động", ch); return drawChannelComments(ch); }
  if (route.sub === "posts") return renderPosts(el, ch);
  if (route.sub === "shorts") return renderShorts(el, ch);
  if (route.sub === "outro") return renderOutro(el, ch);
  if (route.sub === "charts") { el.innerHTML = `<div class="card"><div class="head"><h2>Biểu đồ</h2><span class="muted">28 ngày qua, từ YouTube Analytics</span></div><div id="ch-box">${loading("Đang lấy số liệu từ YouTube Analytics…")}</div></div>`; return drawCharts(ch); }
  if (route.sub === "content") { el.innerHTML = `<div class="card"><div class="head"><h2>Nội dung kênh</h2></div><p class="muted">AI đọc phần này để nghĩ chủ đề và viết mọi video của kênh.</p><div id="content-form"></div></div>${ch.config.content_type === "story" ? '<div class="card" id="facts-card"></div>' : ""}<div class="card" id="learned-card"></div>`; chPartInline($("#content-form"), "Nội dung kênh", ch); return contentMemory(ch); }
  if (route.sub === "sources") { el.innerHTML = `<div class="card"><div class="head"><h2>Nguồn nội dung</h2></div><p class="muted">${ch.config.content_type === "book" ? "Cuốn sách kênh chuyển thể và số tập." : "Các kênh, danh sách phát hoặc video kênh lấy về để dịch phụ đề."}</p><div id="src-form"></div></div>`; return chPartInline($("#src-form"), "Nguồn nội dung", ch); }
  if (route.sub === "staff") { el.innerHTML = '<section id="tab-connect"></section>'; return renderConnections(ch); }
  if (route.sub === "factory") { el.innerHTML = '<section id="tab-factory"></section><section class="card" id="ov-mp-section"></section><div id="ov-made"></div>'; drawMade(ch); renderFactory(ch); window.VFLegacyPlus?.loadAndRenderMultiPlatform?.(ch.id); return; }
  if (route.sub === "characters") {
    el.innerHTML = `<div class="card"><div class="head"><h2>Nhân vật lặp lại</h2></div><p class="muted">Nhân vật chính của kênh, mỗi dòng một người: tên, tính cách, ngoại hình. AI dùng lại họ ở mọi video; trang này chỉ hiện những người có tên ở đây.</p><div id="recur-form"></div></div>`;
    el.insertAdjacentHTML("beforeend", `<div class="card" id="cast-card"><h2>Nhân vật của kênh</h2>${loading("Đang tải nhân vật…")}</div><div class="card" id="perf-card" hidden></div>`);
    chPartInline($("#recur-form"), "Nhân vật lặp lại", ch);
    loadCast(ch);
    return;
  }
  if (route.sub === "schedule") {
    el.innerHTML = `<div class="card"><h2>Lịch đăng</h2>
      <div class="muted" style="margin-bottom:8px">${ch.config.publish_time ? `Kênh này tự xếp mỗi ngày một video vào lúc <b>${esc(ch.config.publish_time)}</b> (giờ máy), lấy ngày trống gần nhất.` : "Kênh này đăng ngay khi bạn duyệt. Đặt giờ công khai mỗi ngày ở Thiết lập kênh, mục YouTube."} ${ch.config.auto_publish ? "Video tự đăng không cần duyệt." : "Video chỉ được đăng sau khi bạn duyệt."}</div>
      <div class="table-wrap"><table class="list"><thead><tr><th>Thời điểm công khai</th><th>Video</th><th>Trạng thái</th><th class="num">Xem</th><th class="num">Thích</th><th class="num">Bình luận</th><th></th></tr></thead><tbody id="sched-tbody">${channelScheduleRowsHtml(ch)}</tbody></table></div></div>`;
    el.onclick = (e) => { if (e.target.dataset.open) openDetail(+e.target.dataset.open); };
    return;
  }
  el.innerHTML = `
    <div id="ov-hero"><div class="skeleton" style="height:220px"></div></div>
    <div class="ov-cols">
      <section class="ov-col yt"><header><span class="ov-pico yt">${OVI.yt}</span><div><b>YouTube</b><small class="muted" id="ov-yt-at">${ch.yt_connected ? "Đã kết nối" : "Chưa kết nối"}</small></div>
        <div class="ov-col-acts">${ch.yt_connected ? `<button class="btn small" id="yt-disc" type="button">Ngắt</button>` : `<button class="btn primary small" id="yt-conn" type="button" ${S.settings.youtube_client_secret_set ? "" : "disabled title=\"Cần nhập client_secret.json ở Cài đặt trước\""}>Kết nối YouTube</button>`}</div></header>
        <div id="ov-yt-kpis" class="ov-mlist">${ch.yt_connected || true ? '<div class="skeleton" style="height:150px"></div>' : ""}</div></section>
      <section class="ov-col fb${ch.fb?.connected ? "" : " slim"}"><header><span class="ov-pico fb">${OVI.fb}</span><div><b>Facebook</b><small class="muted">${ch.fb?.connected ? `Trang ${esc(ch.fb.page_name)}${ch.config.fb_publish !== false ? " · tự đăng" : " · tắt tự đăng"}` : "Chưa kết nối · nối để tự đăng video lên Trang"}</small></div>
        <div class="ov-col-acts">${ch.fb?.connected ? `<button class="btn small" id="fb-stats" type="button">Cập nhật số liệu</button><button class="btn small" id="fb-disc" type="button">Ngắt</button>`
            : S.settings.fb_app_id && S.settings.fb_app_secret_set ? '<button class="btn primary small" id="fb-conn" type="button">Đăng nhập & chọn Trang</button>' : '<span class="fb-wait" title="Cần nhập App ID và App Secret của ứng dụng Meta ở Cài đặt trước" tabindex="0"><button class="btn primary small" id="fb-conn" type="button" disabled>Đăng nhập & chọn Trang</button></span>'}</div></header>
        <div id="ov-fb-kpis" class="ov-mlist">${ch.fb?.connected ? '<div class="skeleton" style="height:150px"></div>' : `<details class="ov-conn-more"><summary>Hoặc dán token</summary><textarea id="fb-token" rows="2" placeholder="Token của Trang hoặc của tài khoản (Graph API Explorer)"></textarea><div id="fb-pages"></div><button class="btn small" id="fb-token-go" type="button">Kết nối bằng token</button></details>`}</div></section>
    </div>
    <section class="card" id="ov-mp-section">${loading("Đang tải cấu hình Đa nền tảng & Nhận diện kênh…")}</section>
    ${ch.yt_connected ? `<div class="card"><div class="head"><h2>Lượt xem</h2><a href="#/c/${ch.id}/charts" class="muted">28 ngày qua · mở trang Biểu đồ</a></div><div id="ch-box">${loading("Đang lấy số liệu từ YouTube Analytics…")}</div></div>` : ""}
    <div id="ov-vids"></div>
    <div id="ov-todo-wrap">${channelOverviewTodoHtml(ch)}</div>
`;
  drawOverview(ch);
  window.VFLegacyPlus?.loadAndRenderMultiPlatform?.(ch.id);
  window.VFLegacyPlus?.ensureOpportunities?.().then(() => {
    const opSlot = document.getElementById("ov-opp-slot");
    if (opSlot && curChannel()?.id === ch.id) opSlot.innerHTML = window.VFLegacyPlus.oppBadgeHtml(ch.id);
  });
  el.onclick = (e) => { const d = e.target.dataset; if (d.open) openDetail(+d.open); if (d.sub) { if (d.new) nvNext = true; go("channel", ch.id, d.sub); } };
  if ($("#yt-conn")) $("#yt-conn").onclick = () => connectYouTube(ch.id);
  if ($("#ch-box")) drawCharts(ch);   // the views of the last 28 days, on the overview too (the same chart as the Biểu đồ page)
  if ($("#fb-conn")) $("#fb-conn").onclick = () => act(async () => {
    const r = await api(`/api/facebook/connect/${ch.id}`);
    window.open(r.url, "_blank");
    const t = setInterval(async () => { await loadState(); if (S.channels.find((c) => c.id === ch.id)?.fb?.connected) { clearInterval(t); if (route.page === "channel" && route.sub === "overview") render(); toast("Đã kết nối Trang Facebook."); } }, 3000);
    setTimeout(() => clearInterval(t), 300000);
  });
  if ($("#fb-token-go")) $("#fb-token-go").onclick = () => act(async () => {
    const pick = document.querySelector('input[name="fb-page"]:checked')?.value || "";
    const r = await api(`/api/channels/${ch.id}/facebook/token`, "POST", { token: $("#fb-token").value, page_id: pick });
    if (r.choose) { $("#fb-pages").innerHTML = '<div class="muted" style="margin-top:8px">Tài khoản này quản lý nhiều Trang, chọn một rồi bấm lại:</div>' + r.choose.map((p) => `<label class="check"><input type="radio" name="fb-page" value="${esc(p.id)}"> ${esc(p.name)}</label>`).join(""); return; }
    await loadState(); render(); toast(`Đã kết nối Trang: ${r.connected}`);
  });
  if ($("#fb-disc")) $("#fb-disc").onclick = async () => { if (await sure("Ngắt kết nối Trang Facebook của kênh này? Quảng cáo đang chạy không bị ảnh hưởng.")) act(async () => { await api(`/api/channels/${ch.id}/facebook/disconnect`, "POST"); await loadState(); render(); }); };
  if ($("#fb-stats")) $("#fb-stats").onclick = () => act(async () => { await api(`/api/channels/${ch.id}/facebook/stats`, "POST"); await pollVideos(); refreshLive(); }, "Đã cập nhật số liệu Facebook.");
  if ($("#yt-disc")) $("#yt-disc").onclick = async () => { if (await sure("Ngắt kết nối YouTube của kênh này?")) act(async () => { await api(`/api/channels/${ch.id}/youtube/disconnect`, "POST"); await loadState(); render(); }); };
  // the card's numbers (subscribers, views today / this month) come from the channel's profile, not from the videos:
  // both are read again, then the card is drawn from what YouTube just said
  // First time you open a connected channel whose numbers are missing or over an hour old, fetch them in the background.
  if (ch.yt_connected && !statsAuto.has(ch.id)) {
    const published = mine.filter((v) => v.youtube_id);
    const newest = Math.max(0, ...published.map((v) => v.meta?.stats?.at || 0));
    if (published.length && Date.now() / 1000 - newest > 3600) {
      statsAuto.add(ch.id);
      api(`/api/channels/${ch.id}/youtube/stats`, "POST").then(pollVideos).then(() => { if (route.page === "channel" && route.sub === "overview" && curChannel()?.id === ch.id) refreshLive(); }).catch(() => {});
    }
  }
}


function channelScheduleRowsHtml(ch) {
  const rows = vidsOf(ch.id).filter((v) => v.publish_at || ["scheduled", "published", "uploading"].includes(v.status)).sort((a, b) => (b.publish_at || "").localeCompare(a.publish_at || ""));
  return rows.map((v) => `<tr><td>${v.publish_at ? new Date(v.publish_at).toLocaleString() : "Ngay khi đăng"}</td><td>${esc(v.title || v.topic || "(AI đang chọn chủ đề)")}</td><td><span class="badge ${(STATUS[v.status] || ["", ""])[1]}">${(STATUS[v.status] || [v.status])[0]}</span></td><td class="num">${v.meta.stats ? nf(v.meta.stats.viewCount) : "-"}</td><td class="num">${v.meta.stats ? nf(v.meta.stats.likeCount) : "-"}</td><td class="num">${v.meta.stats ? nf(v.meta.stats.commentCount) : "-"}</td>
    <td class="act">${v.youtube_id ? `<a class="btn small" href="https://youtu.be/${v.youtube_id}" target="_blank">YouTube</a> ` : ""}<button class="btn small" data-open="${v.id}">Chi tiết</button></td></tr>`).join("") || '<tr><td colspan="7" class="muted">Chưa có video nào được đăng hay hẹn giờ.</td></tr>';
}
function channelOverviewTodoHtml(ch) {
  const todo = vidsOf(ch.id).filter((v) => ["script_review", "refs", "music", "gate", "review", "error"].includes(v.status));
  if (!todo.length && !ch.config.handed_over) return "";
  return `<div class="two">
    ${todo.length ? `<div class="card"><h2>Cần bạn xử lý</h2>${todo.map((v) => `<div class="video"><div class="info"><div class="title">${esc(v.title || v.topic || "(AI đang chọn chủ đề)")}</div><div class="muted"><span class="badge ${(STATUS[v.status] || ["", ""])[1]}">${(STATUS[v.status] || [v.status])[0]}</span> ${esc((v.error || "").slice(0, 120))}</div></div><div class="acts"><button class="btn small primary" data-open="${v.id}">Mở</button></div></div>`).join("")}
      <div class="row" style="margin-top:12px"><button class="btn primary fit" data-sub="videos" data-new="1">Tạo video mới</button><span></span></div></div>` : ""}
    ${ch.config.handed_over ? `<div class="card">${note('Kênh này đã được <b>chuyển sang máy khác</b>: máy này không tạo video mới, không tự trả lời bình luận hay boost cho kênh nữa. Muốn chạy lại ở đây: <a href="#/settings">Cài đặt</a> → Portal trên cloud → "Chạy lại ở máy này".')}</div>` : ""}
  </div>`;
}
function updateChannelOverviewLive(ch) {
  const tw = $("#ov-todo-wrap");
  if (!tw) return renderChannel($("#view"));
  const nextTodo = channelOverviewTodoHtml(ch);
  if (tw._lastHtml !== nextTodo) { tw._lastHtml = nextTodo; tw.innerHTML = nextTodo; }
  const waitBtn = $("#ov-wait-btn");
  const waiting = count(vidsOf(ch.id), "review", "script_review", "refs", "music", "gate");
  if (waitBtn) {
    waitBtn.hidden = !waiting;
    if (waiting) waitBtn.textContent = `${waiting} chờ duyệt`;
  }
}
function updateChannelScheduleLive(ch) {
  const tb = $("#sched-tbody");
  if (!tb) return renderChannel($("#view"));
  const next = channelScheduleRowsHtml(ch);
  if (tb._lastHtml !== next) { tb._lastHtml = next; tb.innerHTML = next; }
}

// icons of the overview's numbers
const OVI = {
  yt: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M23 7.2a3 3 0 0 0-2.1-2.1C19 4.6 12 4.6 12 4.6s-7 0-8.9.5A3 3 0 0 0 1 7.2 31 31 0 0 0 .5 12 31 31 0 0 0 1 16.8a3 3 0 0 0 2.1 2.1c1.9.5 8.9.5 8.9.5s7 0 8.9-.5a3 3 0 0 0 2.1-2.1 31 31 0 0 0 .5-4.8 31 31 0 0 0-.5-4.8ZM9.8 15.1V8.9l5.4 3.1-5.4 3.1Z"/></svg>',
  sh: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 9.6 14 7.3l3.2-1.8a3.5 3.5 0 0 0-3.4-6.1L6.4 3.6a3.5 3.5 0 0 0 .1 6.2l.6.3-3.3 1.9a3.5 3.5 0 0 0 3.4 6.1l7.4-4.2a3.5 3.5 0 0 0-.1-6.2ZM10 15V9l5 3-5 3Z"/></svg>',
  fb: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M24 12a12 12 0 1 0-13.9 11.9v-8.4h-3V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.4l-.5 3.5h-2.9v8.4A12 12 0 0 0 24 12Z"/></svg>',
  eye: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12Z"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
  user: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/></svg>',
  up: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M12 19V5M5 12l7-7 7 7"/></svg>',
  like: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M7 10v11H3V10h4Zm0 0 4-8a3 3 0 0 1 3 3v4h5.5a2 2 0 0 1 2 2.3l-1.4 8A2 2 0 0 1 18.1 21H7"/></svg>',
  cmt: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-6.4A8 8 0 1 1 21 12Z"/></svg>',
};
// ---- a channel's overview: its YouTube face, this month's numbers, its videos and Shorts, how its videos get made
const ovDur = (s) => { s = Math.round(+s || 0); if (s < 60) return `${s} giây`; const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60); return h ? `${h} giờ${m ? ` ${m} phút` : ""}` : `${m} phút`; };
const ovNum = (n) => n == null ? "–" : new Intl.NumberFormat("vi-VN").format(+n);
const ovPlus = (n) => n == null ? "–" : `+${ovNum(n)}`;
// views, likes and comments on a video's picture, like YouTube shows them
const ytStats = (i) => `<span class="cv-stats"><i>${icon("eye")}${ovNum(i.views || 0)}</i>${i.likes != null ? `<i>${icon("like")}${ovNum(i.likes)}</i>` : ""}${i.comments != null ? `<i>${icon("comment")}${ovNum(i.comments)}</i>` : ""}</span>`;
// how far the channel is from YouTube's money: 1.000 subscribers and 4.000 public watch hours in 12 months, or
// 10 million Shorts views in 90 days (the first step, fan funding: 500 / 3.000 h / 3 million, 3 uploads in 90 days)
function yppCard(y) {
  if (y.subs == null) return "";
  const d90 = new Date(Date.now() - 90 * 864e5).toISOString(), pub = (i) => (i.privacy || "public") === "public";
  const shortViews = (y.all_shorts || y.shorts || []).filter((i) => pub(i) && (i.at || "") >= d90).reduce((a, i) => a + (+i.views || 0), 0);
  const ups90 = [...(y.all_shorts || []), ...(y.all_longs || [])].filter((i) => pub(i) && (i.at || "") >= d90).length;
  const wh = +y.watch_h365 || 0, subs = +y.subs || 0;
  const bar = (label, v, goal, fmt, note = "") => { const pc = Math.min(100, (v / goal) * 100), ok = v >= goal;
    return `<div class="ypp-row${ok ? " ok" : ""}"><div class="ypp-l"><span>${label}</span><b>${fmt(v)} / ${fmt(goal)}${ok ? " ✓" : ""}</b></div><div class="ypp-bar" role="progressbar" aria-label="${label}" aria-valuenow="${Math.round(pc)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${pc}%"></i></div>${note ? `<small class="muted">${note}</small>` : ""}</div>`; };
  const h = (x) => ovNum(Math.round(x * 10) / 10);
  const full = subs >= 1000 && (wh >= 4000 || shortViews >= 1e7), fan = subs >= 500 && ups90 >= 3 && (wh >= 3000 || shortViews >= 3e6);
  return `<section class="card ypp"><div class="head"><h2>${icon("bulb")} Bật kiếm tiền</h2><span class="ypp-st${full ? " ok" : ""}">${full ? "Đủ điều kiện, nộp đơn trong YouTube Studio" : fan ? "Đủ mức đầu (fan funding), chưa đủ quảng cáo" : "Chưa đủ điều kiện"}</span></div>
    <div class="ypp-grid">${bar("Người đăng ký", subs, 1000, ovNum)}
      ${bar("Giờ xem công khai · 12 tháng", wh, 4000, h, "Chỉ tính video dài công khai; Short không tính giờ xem.")}
      <div class="ypp-or">hoặc</div>
      ${bar("Lượt xem Short · 90 ngày", shortViews, 1e7, ovNum, "Ước tính: lượt xem của các Short đăng trong 90 ngày.")}</div></section>`;
}
// how videos get made: on the channel's Xưởng (owner, 2026-12-09), under its settings
async function drawMade(ch) {
  let st;
  try { st = (await api(`/api/channels/${ch.id}/overview`)).stats || {}; } catch { return; }
  const made = $("#ov-made");
  if (!made) return;
  const spread = (x) => x ? `<b>${ovDur(x.avg)}</b> <span class="muted">(nhanh nhất ${ovDur(x.min)}, lâu nhất ${ovDur(x.max)})</span>` : '<span class="muted">chưa đủ dữ liệu</span>';
  const maxAvg = Math.max(1, ...(st.steps || []).map((x) => x.avg));
  const steps = (st.steps || []).length ? `<table class="ov-steps"><thead><tr><th>Khâu</th><th class="num">Trung bình</th><th class="num">Nhanh nhất</th><th class="num">Lâu nhất</th><th aria-hidden="true"></th></tr></thead><tbody>${st.steps.map((x) => `<tr><td>${esc(x.name)}</td><td class="num">${ovDur(x.avg)}</td><td class="num">${ovDur(x.min)}</td><td class="num">${ovDur(x.max)}</td><td class="bar-cell"><span class="pm-bar" style="width:${Math.round((x.avg / maxAvg) * 100)}%"></span></td></tr>`).join("")}</tbody></table>` : '<div class="muted">Thời gian từng khâu được ghi từ video tiếp theo.</div>';
  const list = (rows, empty) => rows.length ? `<ol class="ov-rank">${rows.map((r) => `<li><span>${esc(r.name || r.text)}</span><b>${ovNum(r.n)}</b></li>`).join("")}</ol>` : `<div class="muted">${empty}</div>`;
  const sev = { high: "nặng", medium: "vừa", low: "nhẹ" };
  const nothing = !st.made && !(st.steps || []).length && !(st.fails || []).length && !(st.review?.groups || []).length && !(st.problems || []).length;
  if (nothing) { made.innerHTML = `<div class="card ov-empty"><h2>Sản xuất</h2><p class="ov-empty-note">Chưa có video nào làm xong. Sau video đầu tiên, ở đây sẽ có: một video mất bao lâu, từng khâu nhanh chậm ra sao, khâu hay lỗi, điều reviewer hay chê.</p></div>`; }
  else made.innerHTML = `<div class="card"><h2>Sản xuất</h2>
      <div class="ov-made-kpis"><div><span class="eyebrow">Một video mất</span><b>${st.total ? ovDur(st.total.avg) : "–"}</b><small class="muted">${st.total ? `nhanh nhất ${ovDur(st.total.min)} · lâu nhất ${ovDur(st.total.max)}` : "chưa đủ video có ghi giờ"}</small></div>
        <div><span class="eyebrow">Video đã làm</span><b>${ovNum((st.made || 0) + (st.earlier?.videos || 0))}</b><small class="muted">${st.earlier ? `${ovNum(st.earlier.videos)} trên máy ${esc(st.earlier.source)}` : "trên máy này"}</small></div>
        <div><span class="eyebrow">Khâu lâu nhất</span><b>${(st.steps || []).length ? esc([...st.steps].sort((a, b) => b.avg - a.avg)[0].name) : "–"}</b><small class="muted">${(st.steps || []).length ? `trung bình ${ovDur([...st.steps].sort((a, b) => b.avg - a.avg)[0].avg)}` : ""}</small></div></div>
      ${(st.steps || []).length ? `<div class="pm-bars">${st.steps.map((x) => `<div class="pm-bar"><span class="pm-bar-n">${esc(x.name)}</span><span class="pm-bar-t" title="nhanh nhất ${ovDur(x.min)} · lâu nhất ${ovDur(x.max)}"><i style="left:${Math.round((x.min / Math.max(1, ...st.steps.map((y) => y.max))) * 100)}%;width:${Math.max(1, Math.round(((x.max - x.min) / Math.max(1, ...st.steps.map((y) => y.max))) * 100))}%" class="rng"></i><i style="width:${Math.max(1, Math.round((x.avg / Math.max(1, ...st.steps.map((y) => y.max))) * 100))}%" class="avg"></i></span><span class="pm-bar-v"><b>${ovDur(x.avg)}</b><small class="muted">${ovDur(x.min)}–${ovDur(x.max)}</small></span></div>`).join("")}</div>` : ""}
      <div class="ov-three ov-lists">
        <div><h3>Hay lỗi ở khâu</h3>${list(st.fails || [], "Chưa có video nào lỗi.")}</div>
        <div><h3>Reviewer hay chê</h3>${list(st.review?.groups || [], "Chưa có nhận xét nào.")}</div>
        <div><h3>Vấn đề hay gặp</h3>${list(st.problems || [], "Chưa gặp sự cố nào.")}</div>
      </div>
      ${(st.review?.latest || []).length ? `<section class="rv-notes"><div class="rv-head"><h3>Nhận xét gần đây của reviewer</h3><button type="button" class="btn primary small" id="ov-ai">${icon("bulb")} AI tư vấn</button></div>
        <div id="rv-advice"></div>
        <ul>${st.review.latest.map((n) => `<li class="rv-${esc(n.severity)}"><span class="rv-sev">${sev[n.severity] || esc(n.severity)}</span><div><p>${esc(n.problem)}</p>${n.video ? `<button type="button" class="ov-link" data-open="${n.video}">${esc(n.title)}</button>` : n.title ? `<span class="muted">${esc(n.title)}</span>` : ""}</div></li>`).join("")}</ul></section>` : ""}
    </div>`;
  if ($("#ov-ai")) $("#ov-ai").onclick = () => reviewAdvise(ch);
}
async function drawOverview(ch, light = false) {
  let d;
  try { d = await api(`/api/channels/${ch.id}/overview`); } catch (e) { const t = $("#ov-hero"); if (t) t.innerHTML = note(esc(e.message), "warn"); return; }
  const top = $("#ov-hero"), made = $("#ov-made");
  if (!top || curChannel()?.id !== ch.id) return;
  const y = d.yt || {}, st = d.stats || {}, mine = vidsOf(ch.id);
  const month = new Date().toISOString().slice(0, 7);
  const ownMonth = mine.filter((v) => ["published", "scheduled"].includes(v.status) && (v.publish_at || "").slice(0, 7) === month).length;
  const ytLink = (i) => `https://www.youtube.com/${i.short ? "shorts/" : "watch?v="}${encodeURIComponent(i.id)}`;
  const topId = [y.top_long, y.top_short].filter(Boolean).sort((a, b) => (+b.views || 0) - (+a.views || 0))[0]?.id;   // the month's most watched, starred in its list
  const card = (i, wide) => `<a class="ov-vid${i.short ? " short" : ""}" href="${ytLink(i)}" target="_blank" rel="noopener"><span class="ov-pic">${i.id && i.id === topId ? '<span class="ov-star" title="Xem nhiều nhất tháng này">★ Tiêu biểu</span>' : ""}<img src="${esc(i.thumb || `https://i.ytimg.com/vi/${i.id}/hqdefault.jpg`)}" alt="" loading="lazy" width="${i.short ? 180 : 320}" height="${i.short ? 320 : 180}">${i.short ? `<span class="ov-kind sh" aria-label="Short">${OVI.sh}</span>` : ""}${ytStats(i)}</span><span class="t">${esc(i.title)}</span><span class="m">${i.at ? new Date(i.at).toLocaleDateString("vi-VN") : ""}</span></a>`;
  const fb = ch.fb?.connected ? ch.fb : null, onFb = mine.filter((v) => v.meta?.fb);
  const SVG_YT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M23 7.2a3 3 0 0 0-2.1-2.1C19 4.6 12 4.6 12 4.6s-7 0-8.9.5A3 3 0 0 0 1 7.2 31 31 0 0 0 .5 12 31 31 0 0 0 1 16.8a3 3 0 0 0 2.1 2.1c1.9.5 8.9.5 8.9.5s7 0 8.9-.5a3 3 0 0 0 2.1-2.1 31 31 0 0 0 .5-4.8 31 31 0 0 0-.5-4.8ZM9.8 15.1V8.9l5.4 3.1-5.4 3.1Z"/></svg>';
  const SVG_FB = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M24 12a12 12 0 1 0-13.9 11.9v-8.4h-3V12h3V9.4c0-3 1.8-4.7 4.5-4.7 1.3 0 2.7.2 2.7.2v3h-1.5c-1.5 0-2 .9-2 1.9V12h3.4l-.5 3.5h-2.9v8.4A12 12 0 0 0 24 12Z"/></svg>';
  const SVG_RE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M21 12a9 9 0 1 1-2.6-6.4M21 4v5h-5"/></svg>';
  const waiting = count(mine, "review", "script_review", "refs", "music", "gate");
  const hero = `<section class="ov-hero">
      <div class="ov-banner"${y.banner ? ` style="background-image:url('${esc(y.banner)}${y.banner.startsWith("/") ? `?t=${Math.round(y.at || 0)}` : ""}')"` : ""}>
        <details class="ov-banner-acts v-more"><summary class="btn small ov-bn-btn">${icon("image")} Ảnh bìa</summary><div class="v-more-menu"><label title="Chọn một ảnh trong máy làm ảnh bìa">Chọn ảnh trong máy<input type="file" accept="image/*" id="bn-file" hidden></label><button type="button" id="bn-ai">Vẽ bằng AI</button></div></details></div>
      <div class="ov-head">${y.avatar ? `<img class="ov-ava" src="${esc(y.avatar)}" alt="" width="96" height="96">` : `<span class="ov-ava ph" aria-hidden="true">${esc(ch.name.slice(0, 1))}</span>`}
        <div class="ov-name"><h1>${window.VFLegacyPlus ? VFLegacyPlus.flagHtml(ch) : ""}${esc(y.title || ch.name)}${ch.config?.name_vi && ch.config.name_vi.toLowerCase() !== (y.title || ch.name).toLowerCase() ? ` <span class="ch-vi-sub">(${esc(ch.config.name_vi)})</span>` : ""} <span id="ov-opp-slot">${window.VFLegacyPlus ? VFLegacyPlus.oppBadgeHtml(ch.id) : ""}</span></h1><div class="muted">${[y.handle, y.subs != null ? `${ovNum(y.subs)} người đăng ký` : y.subs_text, fb ? `Trang ${fb.page_name}` : ""].filter(Boolean).map(esc).join(" · ")}</div></div>
        <div class="ov-actions">${y.channel_id ? `<a class="ov-plat yt" href="https://www.youtube.com/channel/${esc(y.channel_id)}" target="_blank" rel="noopener" aria-label="Mở kênh YouTube" title="Mở kênh YouTube">${SVG_YT}</a>` : ""}${fb ? `<a class="ov-plat fb" href="https://www.facebook.com/${esc(fb.page_id || "")}" target="_blank" rel="noopener" aria-label="Mở Trang Facebook" title="Mở Trang Facebook">${SVG_FB}</a>` : ""}
          <button class="btn small" id="ov-wait-btn" data-sub="videos" type="button" ${waiting ? "" : "hidden"}>${waiting} chờ duyệt</button><button class="btn primary" data-sub="videos" data-new="1" type="button">Tạo video mới</button></div></div></section>`;
  // one number per line, its icon first; a rise in green
  const row = (ic, label, val, o = {}) => `<div class="ov-m${o.up ? " up" : ""}"><span class="ov-m-ic" aria-hidden="true">${ic}</span><span class="ov-m-l">${label}</span><b class="ov-m-v">${o.up && val !== "–" ? OVI.up : ""}${val}</b>${o.sub ? `<span class="ov-m-s${o.subUp ? " up" : ""}">${o.sub}</span>` : ""}</div>`;
  const mu = y.month_uploads || { long: ownMonth, short: 0 };
  const posted = (ic, cls, n, what) => `<span class="ov-m-k ${cls}" title="${n} ${what}"><span aria-hidden="true">${ic}</span>${ovNum(n)}<span class="sr-only"> ${what}</span></span>`;
  const ytRows = row(OVI.user, "Người đăng ký", ovNum(y.subs), y.subs_today ? { sub: `${y.subs_today > 0 ? "+" : ""}${ovNum(y.subs_today)} hôm nay`, subUp: y.subs_today > 0 } : {})
    + row(OVI.eye, "Tổng lượt xem", ovNum(y.views))
    + row(OVI.eye, "Lượt xem hôm nay", ovNum(y.today), { up: y.today > 0 })
    + row(OVI.eye, "Lượt xem tháng này", ovNum(y.month), { up: y.month > 0 })
    + (y.likes != null ? row(OVI.like, "Lượt thích", ovNum(y.likes)) : "")
    + (y.comments != null ? row(OVI.cmt, "Bình luận", ovNum(y.comments)) : "")
    + `<div class="ov-m"><span class="ov-m-ic" aria-hidden="true">${OVI.yt}</span><span class="ov-m-l">Đăng tháng này</span><b class="ov-m-v">${posted(OVI.yt, "yt", mu.long || 0, "video")}${posted(OVI.sh, "sh", mu.short || 0, "short")}</b></div>`
    + verifyRow(ch, y);
  const fbViews = onFb.reduce((a, v) => a + (+(v.meta.fb.stats?.views ?? v.meta.fb.views ?? 0) || 0), 0);
  const fbRows = fb ? (fb.followers != null ? row(OVI.user, "Người theo dõi", ovNum(fb.followers)) : "")
    + (fbViews ? row(OVI.eye, "Lượt xem video", ovNum(fbViews)) : "")
    + `<div class="ov-m"><span class="ov-m-ic" aria-hidden="true">${OVI.fb}</span><span class="ov-m-l">Đăng tháng này</span><b class="ov-m-v">${posted(OVI.fb, "fb", onFb.filter((v) => (v.meta.fb.at ? new Date(v.meta.fb.at * 1000).toISOString() : v.publish_at || "").slice(0, 7) === month).length, "video")}</b></div>`
    + row(OVI.fb, "Video trên Trang", ovNum(onFb.length)) : "";
  const SVG_SH = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 9.6 14 7.3l3.2-1.8a3.5 3.5 0 0 0-3.4-6.1L6.4 3.6a3.5 3.5 0 0 0 .1 6.2l.6.3-3.3 1.9a3.5 3.5 0 0 0 3.4 6.1l7.4-4.2a3.5 3.5 0 0 0-.1-6.2ZM10 15V9l5 3-5 3Z"/></svg>';
  const topOne = [y.top_long, y.top_short].filter(Boolean).sort((a, b) => (+b.views || 0) - (+a.views || 0))[0];
  const bests = "", _oldBests = topOne ? `<div class="card ov-topcard"><h2>Tiêu biểu tháng này</h2><div class="ov-top1">${card(topOne)}<span class="ov-kind ${topOne.short ? "sh" : "yt"}" title="${topOne.short ? "Short" : "Video YouTube"}" aria-label="${topOne.short ? "Short" : "Video YouTube"}">${topOne.short ? SVG_SH : SVG_YT}</span></div></div>` : "";
  const shorts = (y.shorts || []).length ? `<div class="card"><div class="head"><h2><span class="ov-hico sh" aria-hidden="true">${OVI.sh}</span>Short</h2><span class="badge">${y.shorts.length}</span></div><div class="ov-shorts" tabindex="0" aria-label="Short, kéo ngang để xem thêm">${y.shorts.map((i) => card(i)).join("")}</div></div>` : "";
  const longs = (y.longs || []).length ? `<div class="card"><div class="head"><h2><span class="ov-hico yt" aria-hidden="true">${OVI.yt}</span>Video</h2><span class="badge">${y.longs.length}</span></div><div class="ov-grid">${y.longs.slice(0, 9).map((i) => card(i)).join("")}</div>${y.longs.length > 9 ? `<button class="btn small" id="ov-more" type="button" style="margin-top:10px">Xem thêm ${y.longs.length - 9} video</button>` : ""}</div>` : "";
  // the owner's own: videos viewers cannot see yet (a channel that uploads private), each with a button that makes it
  // public at once (owner, 2026-12-20: "#138 was private and the page showed one video")
  const hid = [...(y.all_longs || []), ...(y.all_shorts || [])].filter((i) => (i.privacy || "public") !== "public");
  const priv = hid.length ? `<div class="card"><div class="head"><h2><span class="ov-hico yt" aria-hidden="true">${OVI.yt}</span>Chưa công khai</h2><span class="badge">${hid.length}</span></div><p class="muted" style="margin:0 0 10px">Người xem chưa thấy các video này (${hid.some((i) => i.privacy === "unlisted") ? "riêng tư hoặc không công khai" : "riêng tư"}).</p><div class="ov-grid">${hid.map((i) => `<div>${card(i)}<div class="row" style="justify-content:space-between;align-items:center;margin-top:6px"><span class="muted" style="font-size:12px">${i.privacy === "unlisted" ? "Không công khai" : "Riêng tư"}</span><button class="btn small primary" type="button" data-pub="${esc(i.id)}">Công khai ngay</button></div></div>`).join("")}</div></div>` : "";
  const noYt = !y.channel_id ? note('Chưa biết kênh YouTube của kênh này. Đăng nhập YouTube ở <a href="' + hashOf("channel", ch.id, "factory") + '">Xưởng</a> của kênh để thấy ảnh kênh, lượt xem và các video.') : "";
  if (!light) top.innerHTML = hero + (y.channel_id ? yppCard(y) : "") + noYt;
  const yk = $("#ov-yt-kpis"), ykNext = y.channel_id ? ytRows : '<p class="muted">Chưa có số liệu YouTube.</p>';
  if (yk && yk._lastHtml !== ykNext) { yk._lastHtml = ykNext; yk.innerHTML = ykNext; }
  const ya = $("#ov-yt-at"); if (ya && y.at) { const yaTxt = `${ch.yt_connected ? "Đã kết nối · " : ""}cập nhật ${ago(y.at)}`; if (ya.textContent !== yaTxt) ya.textContent = yaTxt; }
  const fk = $("#ov-fb-kpis"); if (fk && fb && fk._lastHtml !== fbRows) { fk._lastHtml = fbRows; fk.innerHTML = fbRows; }
  if (light) return;   // the 10-second tick: only the numbers, the rest (cards, lists, what was opened) stays
  const vb = $("#ov-vids"); if (vb) { vb.innerHTML = bests + priv + shorts + longs + '<div class="card" id="ov-assets"></div>'; drawAssets(ch); }
  document.querySelectorAll("[data-pub]").forEach((bt) => { bt.onclick = async () => {
    const it = hid.find((i) => i.id === bt.dataset.pub);
    if (!(await sure(`Công khai ngay video "${it?.title || bt.dataset.pub}" trên YouTube? Mọi người sẽ xem được.`, "Công khai ngay"))) return;
    act(async () => { bt.disabled = true; await api(`/api/channels/${ch.id}/yt/${encodeURIComponent(bt.dataset.pub)}/privacy`, "POST", { privacy: "public" }); toast("Đã công khai video."); drawOverview(ch); });
  }; });
  if ($("#bn-file")) $("#bn-file").onchange = (e) => { const f = e.target.files[0]; if (!f) return; const r = new FileReader();
    r.onload = () => act(async () => { const o = await api(`/api/channels/${ch.id}/banner`, "POST", { image: r.result }); toast(o.note); drawOverview(ch); }); r.readAsDataURL(f); };
  if ($("#bn-ai")) $("#bn-ai").onclick = () => (window.VFLegacyPlus ? VFLegacyPlus.openBrandArtModal(ch, "youtube", "cover") : bannerDraw(ch));
  if ($("#ov-more")) $("#ov-more").onclick = (e) => { const g = $("#ov-vids .ov-grid"); g.innerHTML = y.longs.map((i) => card(i)).join(""); e.target.remove(); };
  ovTick(ch);
}
// The channel's pictures and files (YouTube avatar and banner, logo, Facebook avatar and cover, the subscribe
// ending), each to download for posting by hand; on the machine running the app, a button opens their folder.
async function drawAssets(ch) {
  const box = $("#ov-assets"); if (!box) return;
  let d; try { d = await api(`/api/channels/${ch.id}/assets`); } catch (e) { box.remove(); return; }
  const kb = (n) => n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
  const url = (f, dl) => `/api/channels/${ch.id}/asset/${f.area}/${encodeURIComponent(f.name)}?t=${f.at}${dl ? "&dl=1" : ""}`;
  const tile = (f) => `<figure class="as-tile">${f.video ? `<video src="${url(f)}" preload="metadata" muted controls></video>` : `<a href="${url(f)}" target="_blank" rel="noopener"><img src="${url(f)}" alt="${esc(f.label)}" loading="lazy" decoding="async"></a>`}
    <figcaption><b>${esc(f.label)}</b><span class="muted">${esc(f.name)} · ${kb(f.size)}</span><a class="btn small" href="${url(f, 1)}" download>${icon("down")} Tải</a></figcaption></figure>`;
  const open = d.local ? `<button type="button" class="btn small" data-openfolder-cid="${ch.id}" data-area="brand">Mở thư mục ảnh Facebook</button><button type="button" class="btn small" data-openfolder-cid="${ch.id}" data-area="ch">Mở thư mục kênh</button>` : "";
  box.innerHTML = `<div class="head"><h2>Ảnh & file của kênh</h2><div class="as-acts">${open}</div></div>`
    + (d.files.length ? `<div class="as-grid">${d.files.map(tile).join("")}</div>` : '<p class="muted">Kênh này chưa có ảnh hay file nào trong app.</p>')
    + `<p class="muted as-path">Trên máy chạy app: ${esc(d.folders.ch)} · ${esc(d.folders.brand)}</p>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest?.("[data-openfolder-cid],[data-openfolder-vid]"); if (!b) return;
  act(async () => { const o = await api("/api/open_folder", "POST", b.dataset.openfolderVid ? { vid: +b.dataset.openfolderVid } : { cid: +b.dataset.openfolderCid, area: b.dataset.area }); toast(`Đã mở ${o.folder}`); });
});
// the overview's numbers every 10 s, from what the app keeps (app/ytwatch.py reads YouTube in the background)
function ovTick(ch) {
  clearInterval(window.ovTimer);
  window.ovTimer = setInterval(() => {
    if (route.page !== "channel" || route.sub !== "overview" || curChannel()?.id !== ch.id) return clearInterval(window.ovTimer);
    if (!document.hidden) drawOverview(ch, true);
  }, 10000);
}
// "Video của kênh": what is on YouTube (Shorts in a row that scrolls sideways, videos in a list), what is on Facebook,
// and what this machine is making (the list with its filters)
let cvTab = "", nvNext = false;   // nvNext: open "Tạo video mới" when the Video page shows
function chVideosCard(ch) {
  const here = vidsOf(ch.id), busy = here.some((v) => ["queued", "running", "review", "script_review", "refs", "music", "gate", "uploading"].includes(v.status));
  const tab = cvTab || (busy ? "here" : "yt");
  const t = (k, ic, label, n = "") => `<button type="button" role="tab" data-cv="${k}" aria-selected="${tab === k}" aria-pressed="${tab === k}">${ic}${label}${n !== "" ? ` <span class="badge">${n}</span>` : ""}</button>`;
  return `<div class="card" id="cv-card"><div class="head"><h2>Video của kênh</h2>${!["vietsub", "book", "audiostory"].includes(ch.config.content_type) ? `<button type="button" class="btn primary" id="nv-open">${icon("plus")} Tạo video mới</button>` : ""}</div>
    <div class="vf-tabs cv-tabs" role="tablist" aria-label="Video của kênh">${t("yt", `<span class="cv-ic yt" aria-hidden="true">${OVI.yt}</span>`, "YouTube")}${t("fb", `<span class="cv-ic fb" aria-hidden="true">${OVI.fb}</span>`, "Facebook", here.filter((v) => v.meta?.fb).length)}${t("here", icon("cpu"), "Làm trên máy này", here.length)}</div>
    <div id="cv-yt" ${tab === "yt" ? "" : "hidden"}>${loading("Đang đọc video trên YouTube…")}</div>
    <div id="cv-fb" ${tab === "fb" ? "" : "hidden"}></div>
    <div id="cv-here" ${tab === "here" ? "" : "hidden"}>${filterBar()}<div id="vlist"></div></div></div>`;
}
function chVideosTabs(ch) {
  const box = $("#cv-card"); if (!box) return;
  box.querySelectorAll("[data-cv]").forEach((b) => { b.onclick = () => { cvTab = b.dataset.cv;
    box.querySelectorAll("[data-cv]").forEach((x) => { x.setAttribute("aria-selected", x === b); x.setAttribute("aria-pressed", x === b); });
    ["yt", "fb", "here"].forEach((k) => { $("#cv-" + k).hidden = k !== cvTab; }); }; });
  const link = (i) => `https://www.youtube.com/${i.short ? "shorts/" : "watch?v="}${encodeURIComponent(i.id)}`;
  const thumb = (i) => esc(i.thumb || `https://i.ytimg.com/vi/${i.id}/hqdefault.jpg`);
  const date = (at) => at ? new Date(at).toLocaleDateString("vi-VN") : "";
  api(`/api/channels/${ch.id}/overview`).then((d) => {
    const y = d.yt || {}, el = $("#cv-yt"); if (!el) return;
    const keep = (i) => (i.privacy || "public") === "public" || (i.at || "") >= "2025";   // private ones only from 2025 on
    const sh = (y.all_shorts || y.shorts || []).filter(keep), lo = (y.all_longs || y.longs || []).filter(keep);
    const PRIV = { private: "Riêng tư", unlisted: "Không công khai" }, priv = (i) => PRIV[i.privacy] ? `<span class="cv-priv">${PRIV[i.privacy]}</span>` : "";
    const stats = ytStats;
    const ed = (i) => `<button type="button" class="cv-edit" data-ed="${esc(i.id)}" aria-label="Sửa video: ${esc(i.title)}" title="Sửa">${icon("pencil")}</button>`;
    const card = (i, cls, w, h) => `<div class="${cls}"><a class="cv-pic" href="${link(i)}" target="_blank" rel="noopener"><img src="${thumb(i)}" alt="" loading="lazy" width="${w}" height="${h}">${priv(i)}${stats(i)}</a>${ed(i)}
      <a class="cv-t" href="${link(i)}" target="_blank" rel="noopener">${esc(i.title)}</a><span class="cv-d">${date(i.at)}</span></div>`;
    if (!sh.length && !lo.length) { el.innerHTML = `<p class="muted">Chưa đọc được video nào trên YouTube${ch.yt_connected ? "" : `: kết nối YouTube ở <a href="${hashOf("channel", ch.id, "overview")}">Tổng quan</a>`}.</p>`; return; }
    el.innerHTML = `${sh.length ? `<section class="cv-sec"><h3><span class="ov-hico sh" aria-hidden="true">${OVI.sh}</span>Short <span class="badge">${sh.length}</span></h3>
        <div class="cv-shorts" tabindex="0" aria-label="Short, cuộn ngang">${sh.map((i) => card(i, "cv-short", 180, 320)).join("")}</div></section>` : ""}
      ${lo.length ? `<section class="cv-sec"><h3><span class="ov-hico yt" aria-hidden="true">${OVI.yt}</span>Video <span class="badge">${lo.length}</span></h3>
        <div class="cv-grid">${lo.map((i) => card(i, "cv-long", 320, 180)).join("")}</div></section>` : ""}`;
    el.querySelectorAll("[data-ed]").forEach((b) => { b.onclick = () => ytEdit(ch, [...sh, ...lo].find((i) => i.id === b.dataset.ed)); });
  }).catch((e) => { const el = $("#cv-yt"); if (el) el.innerHTML = note(esc(e.message), "warn"); });
  const fbBox = $("#cv-fb"), onFb = vidsOf(ch.id).filter((v) => v.meta?.fb);
  if (fbBox) fbBox.innerHTML = !ch.fb?.connected && !onFb.length ? `<p class="muted">Kênh chưa nối Trang Facebook. Nối ở <a href="${hashOf("channel", ch.id, "overview")}">Tổng quan</a> để tự đăng video lên Trang.</p>`
    : onFb.length ? `<ul class="cv-longs">${onFb.map((v) => `<li><a href="${esc(v.meta.fb.url || v.meta.fb.permalink || "#")}" target="_blank" rel="noopener">${v.has_thumb ? `<img src="${thumbOf(v.id, "thumbnail.jpg", v.stamp || "", 480)}" alt="" loading="lazy" decoding="async" width="240" height="135">` : '<span class="cv-noimg"></span>'}<span class="cv-l"><b>${esc(v.title || v.topic)}</b><span class="muted">${v.meta.fb.stats?.views != null ? `${ovNum(v.meta.fb.stats.views)} lượt xem · ` : ""}${date(v.publish_at)}</span></span></a></li>`).join("")}</ul>`
    : `<p class="muted">Trang ${esc(ch.fb.page_name || "")} đã nối, chưa có video nào máy này đăng lên Trang.</p>`;
}
// one video on the channel's YouTube: public / unlisted / private, post now, cut its Short, a new thumbnail, delete
function ytEdit(ch, i) {
  if (!i) return;
  let d = $("#yt-ed"); if (!d) { d = document.createElement("dialog"); d.id = "yt-ed"; d.className = "fl-drawer yt-ed"; document.body.append(d); }
  const mine = S.videos.find((v) => v.youtube_id === i.id), cid = ch.id, base = `/api/channels/${cid}/yt/${encodeURIComponent(i.id)}`;
  const P = S.api_providers || {}, apis = (P.image || []).filter((p) => p.key && apiReady(p)), rentOn = ["vast", "runpod"].some((id) => FLOW_PROVIDERS[id]?.on());
  const dp = drawPlaces("ye-place"), places = { length: dp.n };
  const PV = [["public", "Công khai"], ["unlisted", "Không công khai"], ["private", "Riêng tư"]], cur = i.privacy || "public";
  const short = !mine ? "Video này không làm trên máy này: máy không có file để cắt Short." : mine.meta?.teaser_id ? "Video này đã có Short." : "";
  const done = async (msg) => { toast(msg); d.close(); chVideosTabs(ch); };
  d.innerHTML = `<div class="fl-wide"><header><h2>${esc(i.title)}</h2><button type="button" class="btn icon-only" id="ye-x" aria-label="Đóng">×</button></header><div class="fl-body">
    ${ch.yt_connected ? "" : note(`Kênh chưa đăng nhập YouTube: đăng nhập ở <a href="${hashOf("channel", cid, "overview")}">Tổng quan</a> để sửa video.`, "warn")}
    <section class="ye-sec"><h3>Tiêu đề</h3><div class="ye-title"><input id="ye-t" maxlength="100" value="${esc(i.title)}" aria-label="Tiêu đề" ${ch.yt_connected ? "" : "disabled"}><span class="muted" id="ye-tn"></span>
      <button type="button" class="btn primary fit" id="ye-tsave" disabled>Lưu tiêu đề</button></div><small class="muted">Chỉ đổi tiêu đề trên YouTube; mô tả và tag giữ nguyên. Nên hé mâu thuẫn, đừng kể kết; ý chính trong ~60 ký tự đầu.</small></section>
    <section class="ye-sec"><h3>Ai xem được</h3><div class="ye-pv" role="radiogroup" aria-label="Ai xem được">${PV.map(([v, t]) => `<button type="button" data-pv="${v}" aria-pressed="${v === cur}" ${ch.yt_connected ? "" : "disabled"}>${t}</button>`).join("")}</div>
      <div class="row ye-pvrow"><button type="button" class="btn primary fit" id="ye-pvsave" hidden>Lưu</button><span class="muted" id="ye-pvnote"></span></div></section>
    ${i.short ? "" : `<section class="ye-sec"><h3>Short</h3><div class="row"><button type="button" class="btn fit" id="ye-short" ${short || !ch.yt_connected ? "disabled" : ""}>${icon("shorts")} Cắt Short</button>${short ? `<span class="muted">${short}</span>` : ""}</div></section>
    <section class="ye-sec"><h3>Thumbnail</h3>
      <label class="cast-f"><span>Muốn thumbnail thế nào <small class="muted">(để trống: AI tự xem tiêu đề và chọn cảnh gây tò mò nhất)</small></span><textarea id="ye-req" rows="2" placeholder="Vd: mặt người vợ hoảng hốt cầm cuốn sổ, nền nhà kho tối"></textarea></label>
      <label class="cast-f"><span>Chữ trên ảnh <small class="muted">(không bắt buộc · dùng / để xuống dòng · trống thì AI viết)</small></span><input id="ye-text" placeholder="Vd: 1.000 ĐIỂM / ĐI ĐÂU?"></label>
      ${places.length ? `${dp.html}` : note('Chưa có máy nào vẽ được: nối API ảnh hoặc GPU thuê ở <a href="#/settings">Cài đặt</a>.', "warn")}
      <div class="row"><button type="button" class="btn fit" id="ye-thumb" ${places.length && ch.yt_connected ? "" : "disabled"}>${icon("image")} Tạo lại thumbnail</button><span class="muted" id="ye-st"></span></div><div id="ye-out"></div></section>`}
    <section class="ye-sec ye-danger"><h3>Xoá khỏi YouTube</h3><p class="muted">Mất luôn lượt xem và bình luận, không lấy lại được.</p><button type="button" class="btn danger fit" id="ye-del" ${ch.yt_connected ? "" : "disabled"}>Xoá video</button></section>
  </div></div>`;
  d.showModal();
  $("#ye-x").onclick = () => d.close();
  const tIn = $("#ye-t"), tSync = () => { const v = tIn.value.trim(); $("#ye-tn").textContent = `${v.length}/100`; $("#ye-tsave").disabled = !v || v === i.title || !ch.yt_connected; };
  tIn.oninput = tSync; tSync();
  $("#ye-tsave").onclick = () => act(async () => { await api(`${base}/title`, "POST", { title: tIn.value.trim() }); i.title = tIn.value.trim(); d.querySelector("header h2").textContent = i.title; tSync(); await pollVideos(); chVideosTabs(ch); }, "Đã đổi tiêu đề trên YouTube.");
  // picking a choice only marks it; "Lưu" sends it, and the window stays open
  let pvNow = cur, pvPick = cur;
  const pvDraw = () => { d.querySelectorAll("[data-pv]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.pv === pvPick));
    const changed = pvPick !== pvNow, label = PV.find(([v]) => v === pvPick)[1];
    $("#ye-pvsave").hidden = !changed; $("#ye-pvsave").textContent = pvPick === "public" ? "Đăng ngay (công khai)" : `Chuyển sang ${label.toLowerCase()}`;
    $("#ye-pvnote").textContent = changed ? `Đang là ${PV.find(([v]) => v === pvNow)[1].toLowerCase()}.` : ""; };
  d.querySelectorAll("[data-pv]").forEach((b) => { b.onclick = () => { pvPick = b.dataset.pv; pvDraw(); }; });
  $("#ye-pvsave").onclick = () => act(async () => { await api(`${base}/privacy`, "POST", { privacy: pvPick }); pvNow = pvPick; i.privacy = pvPick; pvDraw(); chVideosTabs(ch); },
    "Đã đổi trên YouTube.");
  if ($("#ye-short")) $("#ye-short").onclick = () => act(async () => { await api(`/api/videos/${mine.id}/teaser`, "POST", {}); await done("Đang cắt Short: xong sẽ tự đăng."); });
  if ($("#ye-del")) $("#ye-del").onclick = () => act(async () => {
    if (!(await sure(`Xoá hẳn "${i.title}" khỏi YouTube? Lượt xem và bình luận mất luôn, không lấy lại được.`, "Xoá video", true))) return;
    await api(`${base}/delete`, "POST"); await done("Đã xoá video khỏi YouTube.");
  });
  if ($("#ye-thumb")) $("#ye-thumb").onclick = () => act(async () => {
    const req = $("#ye-req").value.trim(), text = $("#ye-text").value.trim(), place = d.querySelector("[name=ye-place]:checked")?.value;
    const { id: tid } = await api(`${base}/thumb/draw`, "POST", { req, place }); const t0 = Date.now();
    for (;;) {
      await new Promise((ok) => setTimeout(ok, 3000)); if (!d.open) return;
      const st = await api(`/api/channel/art/${tid}`);
      $("#ye-st").textContent = st.status === "running" ? `Đang vẽ nền… ${Math.round((Date.now() - t0) / 1000)} giây` : "";
      if (st.status === "running") continue;
      if (st.status !== "done") throw new Error(st.error || "Không vẽ được.");
      break;
    }
    $("#ye-st").textContent = "Đang ghép chữ…";
    const c = await api(`${base}/thumb/compose`, "POST", { art: tid, text, req }); $("#ye-st").textContent = "";
    $("#ye-out").innerHTML = `<img class="bn-prev" src="${c.image}" alt="Thumbnail mới"><div class="row"><button type="button" class="btn primary fit" id="ye-set">Đặt lên YouTube</button><span class="muted">Chưa ưng: sửa yêu cầu rồi bấm Tạo lại.</span></div>`;
    $("#ye-thumb").innerHTML = `${icon("image")} Tạo lại`;
    $("#ye-set").onclick = () => act(async () => { await api(`${base}/thumb/set`, "POST"); await done("Đã đổi thumbnail trên YouTube."); });
  });
}
// what the channel remembers: the story so far (a few points per episode) and the faults the agent learned from the
// picture reviews, which every later picture avoids (marked with a star: written by the agent, not by you)
function contentMemory(ch) {
  const fc = $("#facts-card");
  if (fc) api(`/api/channels/${ch.id}/cast`).then((d) => {
    const eps = {}; (d.facts || []).forEach((f) => { const m = f.match(/^(Tập \d+|Video \d+):\s*(.*)$/); (eps[m ? m[1] : "Chưa rõ tập"] ||= []).push(m ? m[2] : f); });
    fc.innerHTML = `<div class="head"><h2>Mạch truyện đến giờ</h2></div><p class="muted">Vài ý chính của mỗi tập, người viết tự ghi sau mỗi kịch bản và đọc lại trước khi viết tập mới để không viết ngược.</p>
      ${Object.keys(eps).length ? `<div class="facts">${Object.entries(eps).map(([k, xs]) => `<section><h4>${esc(k)}</h4><ul>${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></section>`).join("")}</div>` : '<p class="muted">Chưa có gì. Sẽ tự có sau tập đầu tiên.</p>'}
      <details class="facts-edit"><summary>Sửa mạch truyện</summary><p class="muted">Mỗi dòng một ý, bắt đầu bằng tập: "Tập 2: ...".</p><textarea id="facts-box" rows="${Math.min(10, Math.max(3, (d.facts || []).length + 1))}">${esc((d.facts || []).join("\n"))}</textarea>
      <div class="row" style="margin-top:6px"><button class="btn small fit" id="facts-save" type="button">Lưu</button></div></details>`;
    $("#facts-save").onclick = () => act(async () => { await api(`/api/channels/${ch.id}/facts`, "POST", { facts: $("#facts-box").value.split("\n") }); contentMemory(ch); }, "Đã lưu mạch truyện.");
  }).catch((e) => { fc.innerHTML = note(esc(e.message), "warn"); });
  const lc = $("#learned-card");
  if (lc) api(`/api/channels/${ch.id}/learned`).then((r) => {
    lc.innerHTML = `<div class="head"><h2><span class="lr-star" aria-hidden="true">★</span> Agent tự học từ review</h2><span class="muted">${r.rules.length} điều</span></div>
      <p class="muted">Lỗi mà khâu soát ảnh cứ bắt vẽ lại nhiều lần thì agent tự ghi thành luật của kênh: từ đó mỗi cảnh hợp ngữ cảnh được viết thêm cách vẽ đúng. Luật đã chắc (gặp ở 2 video, hoặc bị bắt nhiều lần) mới dùng cho mọi video sau.</p>
      ${r.rules.length ? `<ul class="lr-list">${r.rules.map((x) => `<li class="lr${x.settled ? " on" : ""}"><span class="lr-star" title="Agent tự học" aria-label="Agent tự học">★</span><div><p><b>Tránh:</b> ${esc(x.avoid)}</p>${x.instead ? `<p><b>Vẽ thay bằng:</b> ${esc(x.instead)}</p>` : ""}
        <small class="muted">${x.settled ? "Đang dùng cho mọi video" : "Mới thấy ở một video, chưa dùng chung"} · bị bắt ${x.hits || 0} lần${x.videos ? ` · ${x.videos} video` : ""}${(x.where || []).length ? ` · cảnh có: ${esc(x.where.join(", "))}` : " · mọi cảnh"}${x.period ? " · chỉ truyện xưa" : ""}</small></div></li>`).join("")}</ul>`
        : '<p class="muted">Chưa học được điều gì. Sẽ có khi khâu soát ảnh bắt vẽ lại nhiều lần cùng một lỗi.</p>'}`;
  }).catch((e) => { lc.innerHTML = note(esc(e.message), "warn"); });
}
// the channel's charts (after the portal's): each of the last 28 days as a column, one measure at a time; where the
// views came from; the countries
const CH_METRICS = [["views", "Lượt xem", (v) => ovNum(v)], ["min", "Giờ xem", (v) => `${ovNum(Math.round(v / 6) / 10)} giờ`], ["avd", "Xem TB / lượt", (v) => `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`], ["subs", "Người đăng ký mới", (v) => ovNum(v)]];
const CH_SOURCES = { YT_SEARCH: "Tìm kiếm YouTube", RELATED_VIDEO: "Video đề xuất", SUBSCRIBER: "Trang chủ / kênh đăng ký", YT_CHANNEL: "Trang kênh", SHORTS: "Bảng tin Shorts", EXT_URL: "Ngoài YouTube", NO_LINK_OTHER: "Trực tiếp / không rõ", PLAYLIST: "Danh sách phát", YT_OTHER_PAGE: "Trang khác của YouTube", NOTIFICATION: "Thông báo", END_SCREEN: "Màn hình kết thúc", HASHTAGS: "Hashtag" };
// the answer kept a while per channel: the overview redraws itself and asked YouTube Analytics again each time - a
// channel without the Analytics right filled the console with 400s (owner, 2026-12-18)
const CH_KEEP = {};
async function chartsData(cid) {
  const k = CH_KEEP[cid];
  if (k && Date.now() - k.at < (k.err ? 600000 : 300000)) { if (k.err) throw k.err; return k.data; }
  try { const data = await api(`/api/channels/${cid}/charts`); CH_KEEP[cid] = { at: Date.now(), data }; return data; }
  catch (e) { CH_KEEP[cid] = { at: Date.now(), err: e }; throw e; }
}
async function drawCharts(ch, metric = "views", data = null) {
  const box = $("#ch-box"); if (!box) return;
  if (!data) { try { data = await chartsData(ch.id); } catch (e) {
    if (/Analytics/.test(e.message)) {
      box.innerHTML = `<div class="ch-need"><p>Biểu đồ lấy từ YouTube Analytics, mà lần đăng nhập YouTube trước của kênh chưa cho phép xem số liệu này.</p><p class="muted">Bấm nút dưới, đăng nhập lại đúng tài khoản Google của kênh và đồng ý cho xem số liệu YouTube Analytics. Không cần ngắt kết nối trước.</p><button class="btn primary" type="button" id="ch-reconn">Kết nối lại YouTube</button></div>`;
      $("#ch-reconn").onclick = () => connectYouTube(ch.id);
    } else box.innerHTML = `<p class="muted">${esc(e.message)}</p>`;
    return; } }
  if (!$("#ch-box")) return;
  const [mk, , fmt] = CH_METRICS.find(([k]) => k === metric), days = data.days || [], max = Math.max(1, ...days.map((d) => d[mk] || 0));
  const had = days.filter((d) => d.views), sum = mk === "avd" ? had.reduce((a, d) => a + d.avd * d.views, 0) / Math.max(1, had.reduce((a, d) => a + d.views, 0)) : days.reduce((a, d) => a + (d[mk] || 0), 0);
  const dm = (d) => `${+d.slice(8)}/${+d.slice(5, 7)}`, two = mk === "views" && data.split;
  // a round top for the scale (1, 2, 5 x 10^n), four lines; each day a bar from the floor, Shorts stacked on top in red
  const nice = (v) => { const e = 10 ** Math.floor(Math.log10(v)), f = v / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * e; };
  const top = mk === "avd" ? Math.max(1, max) : nice(max / 4) * 4, W = 1000, H = 240, L = 44, B = 22, bw = (W - L) / Math.max(1, days.length);
  const y = (v) => H - B - ((H - B - 8) * v) / top;
  const grid = [0, .25, .5, .75, 1].map((f) => `<line x1="${L}" x2="${W}" y1="${y(top * f)}" y2="${y(top * f)}" class="${f ? "g" : "g0"}"/><text x="${L - 8}" y="${y(top * f) + 4}" text-anchor="end">${fmt(Math.round(top * f * 100) / 100)}</text>`).join("");
  const cols = days.map((d, i) => { const v = d[mk] || 0, x = L + i * bw + bw * .18, w = bw * .64, sh = two && d.views ? (d.shorts || 0) : 0, lo = v - sh;
    const r = (v0, v1, cls) => v1 > v0 ? `<rect class="${cls}" x="${x}" y="${y(v1)}" width="${w}" height="${Math.max(1.5, y(v0) - y(v1))}" rx="3"/>` : "";
    return `<g class="ch-col" data-i="${i}" tabindex="0" role="button" aria-label="${dm(d.d)}: ${fmt(v)}"><rect class="hit" x="${L + i * bw}" y="0" width="${bw}" height="${H - B}"/>${r(0, lo, "b")}${r(lo, v, "b sh")}</g>`; }).join("");
  const xs = [0, Math.floor(days.length / 2), days.length - 1].filter((v, i, a) => days[v] && a.indexOf(v) === i).map((i) => `<text x="${L + i * bw + bw / 2}" y="${H - 4}" text-anchor="middle">${dm(days[i].d)}</text>`).join("");
  const plot = `<svg class="ch-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Biểu đồ 28 ngày">${grid}${cols}${xs}</svg>`;
  const bars = (list, name) => { const tot = list.reduce((a, x) => a + x.views, 0) || 1, mx = Math.max(1, ...list.map((x) => x.views));
    return `<ol class="ch-geo">${list.map((x) => `<li><span>${esc(name(x))}</span><span class="ch-geo-bar"><i style="width:${Math.max(2, Math.round((x.views / mx) * 100))}%"></i></span><span class="num"><b>${ovNum(x.views)}</b> <small class="muted">${Math.round((x.views / tot) * 100)}%</small></span></li>`).join("")}</ol>`; };
  let region; const country = (c) => { try { region ||= new Intl.DisplayNames(["vi"], { type: "region" }); return region.of(c) || c; } catch { return c; } };
  const src = (data.sources || []).filter((x) => x.views > 0).slice(0, 8), geo = (data.countries || []).filter((x) => x.views > 0);
  box.innerHTML = `<div class="vf-tabs ch-tabs" role="group" aria-label="Chỉ số">${CH_METRICS.map(([k, t]) => `<button type="button" data-ch-m="${k}" aria-pressed="${k === mk}">${t}</button>`).join("")}</div>
    <div class="ch-read" aria-live="polite"><b>${fmt(sum)}</b> <span class="muted">${mk === "avd" ? "trung bình mỗi lượt xem" : "trong 28 ngày qua"}</span></div>
    ${two ? `<div class="ch-split"><span><i class="lg"></i>Video <b>${ovNum(days.reduce((a, d) => a + (d.long || 0), 0))}</b></span><span><i class="lg sh"></i>Shorts <b>${ovNum(days.reduce((a, d) => a + (d.shorts || 0), 0))}</b></span></div>` : ""}
    ${sum ? `<div class="ch-plot2">${plot}</div>`
      : '<p class="muted">YouTube chưa có số liệu cho 28 ngày qua (Analytics chậm 1–2 ngày).</p>'}
    <div class="ch-two"><section><h3>Nguồn lượt xem <small class="muted">28 ngày</small></h3>${src.length ? bars(src, (x) => CH_SOURCES[x.s] || x.s) : '<p class="muted">Chưa có số liệu.</p>'}</section>
    <section><h3>Quốc gia xem nhiều nhất <small class="muted">90 ngày</small></h3>${geo.length ? bars(geo, (x) => country(x.c)) : '<p class="muted">Chưa có số liệu.</p>'}</section></div>`;
  box.onclick = (e) => { const m = e.target.closest("[data-ch-m]"), col = e.target.closest(".ch-col");
    if (m) return drawCharts(ch, m.dataset.chM, data);
    if (col) { const d = days[+col.dataset.i]; box.querySelectorAll(".ch-col").forEach((x) => x.classList.toggle("on", x === col));
      box.querySelector(".ch-read").innerHTML = `<b>${fmt(d[mk] || 0)}</b> <span class="muted">ngày ${dm(d.d)}${mk === "views" && d.shorts != null ? ` · video ${ovNum(d.long)} · Shorts ${ovNum(d.shorts)}` : ""}</span>`; } };
  box.onmouseover = (e) => { const col = e.target.closest(".ch-col"); if (col) col.dispatchEvent(new MouseEvent("click", { bubbles: true })); };
}
// a line that says something is on its way (a spinner and words; screen readers hear it)
const loading = (text = "Đang tải…") => `<div class="vf-loading" role="status"><span class="vf-spin" aria-hidden="true"></span>${esc(text)}</div>`;
// the channel's comments: what viewers wrote under its videos and what the channel wrote itself
let cmFilter = "all";
async function drawChannelComments(ch, data) {
  const box = $("#cm-card"); if (!box) return;
  if (!data) { try { data = await api(`/api/channels/${ch.id}/comments`); } catch (e) { box.innerHTML = `<h2>Bình luận</h2>${note(esc(e.message), "warn")}`; return; } }
  if (!$("#cm-card")) return;
  const waiting = (c) => ["new", "draft"].includes(c.status) && !c.own;
  const num = (c) => typeof c.at === "number" ? c.at : (Date.parse(c.at) / 1000 || 0);
  // threads: a top comment with the whole conversation under it (oldest first); a reply the machine keeps on its own
  // (a viewer's latest line, to be answered) takes its place in its thread, with its status
  const byId = {}, threads = [];
  for (const c of data.items) if (!c.parent) { const t = { ...c, kids: (c.replies || []).map((r) => ({ ...r })) }; byId[c.id] = t; threads.push(t); }
  for (const c of data.items) if (c.parent) {
    const t = byId[c.parent];
    if (!t) { threads.push({ ...c, kids: [] }); continue; }
    const k = t.kids.find((r) => r.id === c.id); if (k) Object.assign(k, c); else t.kids.push({ ...c });
  }
  threads.forEach((t) => t.kids.sort((a, b) => num(a) - num(b)));
  const F = { all: ["Tất cả", () => true], viewers: ["Khán giả", (t) => !t.own], own: ["Của kênh", (t) => t.own || t.status === "sent" || t.kids.some((k) => k.own)], todo: ["Chờ trả lời", (t) => waiting(t) || t.kids.some(waiting)] };
  const shown = threads.filter(F[cmFilter][1]);
  const ST = { new: ["Chưa trả lời", "warn"], draft: ["AI viết sẵn, chờ bạn gửi", "warn"], sent: ["Kênh đã trả lời", "ok"], answered: ["Đã trả lời", "ok"], skipped: ["Bỏ qua", ""] };
  const when = (t) => { const d = new Date(num(t) * 1000); return num(t) ? d.toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : ""; };
  const one = (c, top) => `<li class="ct${c.own ? " own" : ""}">
      <div class="ct-head"><b>${esc(c.own ? ch.name + " (kênh)" : c.author || "Ẩn danh")}</b><span class="muted">${esc(when(c))}${c.likes ? ` · ${ovNum(c.likes)} thích` : ""}</span>${!c.own && c.status && (top || ST[c.status]?.[1] === "warn") ? `<span class="badge ${(ST[c.status] || ["", ""])[1]}">${esc((ST[c.status] || [c.status])[0])}</span>` : ""}</div>
      <p class="ct-text">${esc(c.text || "")}</p>
      ${c.reply && !c.own && c.status === "draft" ? `<div class="ct-draft"><span class="eyebrow">AI viết sẵn</span><p>${esc(c.reply)}</p></div>` : ""}
      ${top && c.kids.length ? `<ul class="ct-kids">${c.kids.map((k) => one(k, false)).join("")}</ul>` : ""}
      ${top && c.reply && c.status === "sent" && !c.kids.some((k) => k.own) ? `<ul class="ct-kids"><li class="ct own"><div class="ct-head"><b>${esc(ch.name)} (kênh)</b></div><p class="ct-text">${esc(c.reply)}</p></li></ul>` : ""}</li>`;
  // the videos, most recently commented first; inside each, the newest comments first
  const groups = {};
  for (const t of shown) { const g = (groups[t.youtube_id || t.video_title] ||= { title: t.video_title, yid: t.youtube_id, short: !!t.short, video: t.video, list: [], last: 0 }); g.list.push(t); g.last = Math.max(g.last, num(t), ...t.kids.map(num)); }
  const sec = (short) => { const gs = Object.values(groups).filter((g) => g.short === short).sort((a, b) => b.last - a.last); if (!gs.length) return "";
    return `<section class="ct-sec"><h3><span class="ov-hico ${short ? "sh" : "yt"}" aria-hidden="true">${short ? OVI.sh : OVI.yt}</span>${short ? "Short" : "Video"} <span class="badge">${gs.reduce((a, g) => a + g.list.length, 0)}</span></h3>
      ${gs.map((g) => `<details class="ct-video" open><summary><span class="ct-vt">${esc(g.title || "(không tên)")}</span><span class="muted">${g.list.length} bình luận</span>${g.yid ? `<a href="https://www.youtube.com/${short ? "shorts/" : "watch?v="}${esc(g.yid)}" target="_blank" rel="noopener">Mở trên YouTube</a>` : ""}${g.video ? `<button type="button" class="ov-link" data-open="${g.video}">Chi tiết video</button>` : ""}</summary>
        <ul class="ct-list">${g.list.sort((a, b) => num(b) - num(a)).map((t) => one(t, true)).join("")}</ul></details>`).join("")}</section>`; };
  box.innerHTML = `<div class="head"><h2>Bình luận</h2><button class="btn small" type="button" id="cm-scan" ${data.connected ? "" : "disabled"}>Đọc bình luận mới</button></div>
    ${data.connected ? "" : note(`Kênh chưa đăng nhập YouTube nên chưa đọc được bình luận. Đăng nhập ở <a href="${hashOf("channel", ch.id, "factory")}">Xưởng</a> của kênh.`)}
    <div class="vf-tabs" role="tablist" aria-label="Lọc bình luận">${Object.entries(F).map(([k, [t, f]]) => `<button type="button" role="tab" data-cm="${k}" aria-pressed="${k === cmFilter}">${t} <span class="badge">${threads.filter(f).length}</span></button>`).join("")}</div>
    ${shown.length ? sec(false) + sec(true) : `<div class="muted" style="padding:12px 0">${threads.length ? "Không có bình luận nào ở mục này." : "Chưa có bình luận nào."}</div>`}`;
  box.querySelectorAll("[data-cm]").forEach((b) => { b.onclick = () => { cmFilter = b.dataset.cm; drawChannelComments(ch, data); }; });
  box.onclick = (e) => { const o = e.target.closest("[data-open]"); if (o) openDetail(+o.dataset.open); };
  if ($("#cm-scan")) $("#cm-scan").onclick = () => act(async () => { const r = await api(`/api/channels/${ch.id}/comments/scan`, "POST"); drawChannelComments(ch, r); if (r.errors?.length) toast(r.errors[0], 8000); }, "Đã đọc bình luận mới.");
}
// the four turnaround views of each character (front, left, right, back)
async function drawAngles(ch) {
  let d; try { d = await api(`/api/channels/${ch.id}/cast`); } catch (e) { return; }
  mainCast(ch, d);
  if (!$("#cast-card")) return;
  const VIEWS = [["front", "Trước"], ["left", "Trái"], ["right", "Phải"], ["back", "Sau"]];
  const slug = (n) => (d.cast.find((c) => c.name === n) || {}).slug || encodeURIComponent(n);
  const states = await Promise.all(d.cast.map((c) => api(`/api/channels/${ch.id}/cast/${c.slug}/angles`).catch(() => ({ have: {} }))));
  const t = Date.now();
  d.cast.forEach((c, i) => { const s = states[i], has = Object.values(s.have || {}).some(Boolean);
    const slot = document.querySelector(`[data-angles-for="${CSS.escape(c.slug)}"]`); if (!slot) return;
    slot.innerHTML = `<div class="ch-views">${VIEWS.map(([v, l]) => `<figure>${s.have?.[v] ? `<img src="/api/channels/${ch.id}/cast/${esc(c.slug)}/view/${v}.jpg?t=${t}" alt="${esc(c.name)}, ${l.toLowerCase()}" width="208" height="304" loading="lazy">` : `<div class="ch-empty" aria-hidden="true"></div>`}<figcaption>${l}</figcaption></figure>`).join("")}</div>
      ${s.error ? note(esc(s.error), "warn") : ""}<button class="btn small${has ? "" : " primary"}" type="button" data-angles="${esc(c.slug)}" ${s.running ? "disabled" : ""}>${s.running ? `Đang vẽ ${esc(VIEWS.find((v) => v[0] === s.doing)?.[1] || "")}…` : has ? "Vẽ lại 4 góc" : "Vẽ 4 góc"}</button>`; });
  const box = $("#cast-card");
  box.querySelectorAll("[data-angles]").forEach((b) => { b.onclick = () => act(async () => {
    const again = b.textContent.includes("lại");
    await api(`/api/channels/${ch.id}/cast/${b.dataset.angles}/angles`, "POST", { again });
    drawAngles(ch);
    const poll = setInterval(async () => { const s = await api(`/api/channels/${ch.id}/cast/${b.dataset.angles}/angles`).catch(() => null); if (!s || !s.running || route.sub !== "characters") { clearInterval(poll); if (route.sub === "characters") drawAngles(ch); } }, 8000);
  }, "Đang vẽ 4 góc (dùng GPU)…"); });
}

// Only the channel's main characters: those named in its "recurring characters" setting (one per line, "Name: ...").
// The many side characters the writer met once stay in the data (the writer still uses them), just not listed here.
const vnKey = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase().trim();
function mainCast(ch, d) {
  const names = String(ch.config.characters || "").split(/\n+/).map((l) => vnKey(l.split(/[:(]/)[0])).filter(Boolean);
  const all = d.cast.length;
  // and every character whose pictures are drawn (the owner, 2026-12-07: "chưa đủ nhân vật đã vẽ")
  d.cast = d.cast.filter((c) => c.has_portrait || names.some((n) => vnKey(c.name) === n || vnKey(c.name).includes(n) || n.includes(vnKey(c.name))));
  const hidden = all - d.cast.length;
  return hidden ? `<p class="muted cast-note">${hidden} nhân vật phụ chưa được vẽ không hiện ở đây.</p>` : "";
}
// Fixed look + portrait of each recurring character, and the numbers the writer learns from.
async function loadCast(ch) {
  let d;
  try { d = await api(`/api/channels/${ch.id}/cast`); } catch { return; }
  const card = $("#cast-card");
  const extra = mainCast(ch, d);
  if (!card) return;
  const face = ch.config.face_provider;
  card.innerHTML = `<div class="cast-top"><h2>Nhân vật của kênh</h2><button type="button" class="btn primary small" id="cast-new" aria-expanded="false" aria-controls="cast-addf">${icon("plus")} Thêm nhân vật</button></div>
    <form class="cast-add" id="cast-addf" hidden><h3>Nhân vật mới</h3>
      <label class="cast-f"><span>Tên nhân vật</span><input id="cast-name" placeholder="Vd: Bà Tư" required></label>
      <label class="cast-f"><span>Ngoại hình (tiếng Anh: tuổi, tóc, quần áo)</span><textarea id="cast-look" rows="2" placeholder="a 65-year-old Vietnamese woman, short gray permed hair, brown floral blouse" required></textarea></label>
      <label class="cast-f"><span>Cách nói chuyện <small class="muted">(không bắt buộc)</small></span><input id="cast-talk" placeholder="Câu ngắn hay dài, câu cửa miệng, hay né chuyện gì..."></label>
      <div class="row"><button class="btn primary fit" id="cast-add" type="button">Thêm</button><button class="btn fit" type="button" id="cast-addx">Huỷ</button></div></form>${extra}
    <div class="vd-box" id="vd-box"><div class="row" style="align-items:center;gap:10px"><button class="btn primary fit" id="vd-run" title="AI nghe thử từng giọng rồi đề xuất giọng người kể và giọng từng nhân vật. Chưa đổi gì cho tới khi bạn bấm Áp dụng.">Chọn giọng cho nhân vật</button><button class="btn fit" id="vd-find" title="Tìm trong các kho giọng mở có giấy phép cho dùng lại, nghe và chọn giọng hay, nạp vào Fish">Tìm giọng trên kho mở</button></div><div id="vd-find-out"></div><div id="vd-out"></div></div>
    <p class="muted cast-note">Mỗi nhân vật giữ nguyên ngoại hình ở mọi video. Giữ mặt nhân vật: ${face ? '<b>đang bật</b>, cảnh được vẽ từ chân dung dưới đây.' : `tắt · <a href="${hashOf("channel", ch.id, "factory")}">bật ở Xưởng</a>`}</p>
    <label class="check big-opt cast-cv"><input type="checkbox" id="cast-cv" ${ch.config.character_voices !== false ? "checked" : ""}> Chọn giọng riêng cho từng nhân vật (câu thoại đọc bằng giọng của người nói; tắt thì người kể đọc hết)</label>
    <p class="muted cast-engine" id="cast-engine"></p>
    ${d.cast.length ? d.cast.map((c) => `<section class="cast-char">
      <header>${c.has_portrait ? `<img class="cast-face" src="/api/channels/${ch.id}/cast/${c.slug}.jpg?t=${Date.now()}" alt="" width="56" height="56">` : `<img class="cast-face body" src="/api/channels/${ch.id}/cast/${c.slug}/view/front.jpg?t=${Date.now()}" alt="" width="56" height="56" onerror="this.remove()">`}<h3>${esc(c.name)}</h3><button type="button" class="btn icon-only small cast-ren" data-cast-ren="${c.slug}" aria-label="Đổi tên ${esc(c.name)}" title="Đổi tên">${icon("edit")}</button>
        <span class="cast-acts"><button class="btn small" data-cast-save="${esc(c.name)}" hidden>Lưu</button><button class="btn small" data-cast-make="${c.slug}">${c.has_portrait ? "Vẽ lại chân dung" : "Vẽ chân dung"}</button><button class="btn small danger" data-cast-del="${c.slug}">Xoá</button></span></header>
      <div class="cast-angles" data-angles-for="${esc(c.slug)}"><div class="ch-views">${["Trước", "Trái", "Phải", "Sau"].map((l) => `<figure><div class="ch-empty" aria-hidden="true"></div><figcaption>${l}</figcaption></figure>`).join("")}</div></div>
      <div class="cast-hearrow"><button class="btn small fit" data-cast-hear="${c.slug}" title="Nghe người kể giới thiệu rồi nhân vật nói một câu, đúng như trong video">▶ Nghe giọng</button></div>
      <details class="cast-more"><summary>Ngoại hình, giọng nói</summary>
      <label class="cast-f"><span>Ngoại hình (tiếng Anh, cho model vẽ)</span><textarea rows="3" data-look="${esc(c.name)}">${esc(c.look)}</textarea></label>
      <label class="cast-f"><span>Cách nói chuyện</span><input data-voice="${esc(c.name)}" value="${esc(c.voice || "")}" placeholder="Câu ngắn hay dài, câu cửa miệng, hay né chuyện gì..."></label>
      <div class="cast-vrow cast-needs-cv"><label class="cast-f"><span>Tông giọng</span><select data-timbre="${esc(c.name)}">${[["", "Như người kể"], ["child", "Trẻ em"], ["young_woman", "Nữ trẻ"], ["woman", "Phụ nữ"], ["old_woman", "Bà cụ"], ["young_man", "Nam trẻ"], ["man", "Đàn ông"], ["old_man", "Ông cụ"]].map(([v, t]) => `<option value="${v}" ${v === (c.timbre || "") ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label class="cast-f"><span>Giọng</span><select data-ttsvoice="${esc(c.name)}"><option value="${esc(c.voice_auto ? "" : c.tts_voice || "")}" selected>${c.tts_voice && !c.voice_auto ? esc(c.tts_voice) : "Đang đọc danh sách giọng…"}</option></select></label>
        </div>
      </details>
      <div class="muted cast-recent" data-recent="${c.slug}"></div><audio data-cast-audio="${c.slug}" controls hidden></audio></section>`).join("") : '<div class="muted" style="margin-top:8px">Chưa có nhân vật nào. Sẽ tự có sau video đầu tiên, hoặc thêm tay bên dưới.</div>'}
`;
  const again = () => loadCast(ch);
  // the voice director's work: progress while it listens, then its proposal to hear and accept line by line
  const TONE = { child: "Trẻ em", young_woman: "Nữ trẻ", woman: "Phụ nữ", old_woman: "Bà cụ", young_man: "Nam trẻ", man: "Đàn ông", old_man: "Ông cụ" };
  const PACE = { calm: "chậm rãi", natural: "tự nhiên", brisk: "nhanh" };
  const directPoll = async () => {
    const out = $("#vd-out"); if (!out || !card.isConnected) return;
    let st; try { st = await api(`/api/channels/${ch.id}/cast/direct`); } catch { return; }
    if (st.running) { out.innerHTML = `<div class="muted" style="margin-top:10px">⏳ ${esc(st.log?.[st.log.length - 1] || "AI đang nghe các giọng và phân vai...")}</div>`; $("#vd-run").disabled = true; return setTimeout(directPoll, 2500); }
    $("#vd-run").disabled = false;
    if (st.error) { out.innerHTML = `<div class="err" style="margin-top:10px">${esc(st.error)}</div>`; return; }
    const r = st.result; if (!r) return;
    const row = (key, title, voice, vname, heard, extra, why, now, data) => `<div class="vd-row" data-vd="${esc(key)}" data-voice="${esc(voice)}" data-vname="${esc(vname)}" ${data}>
      <label class="check" style="margin:0"><input type="checkbox" ${now !== voice ? "checked" : ""}></label>
      <div style="flex:1;min-width:0"><b>${esc(title)}</b> → <b>${esc(vname)}</b> ${extra}<div class="muted">${esc(heard)}${now && now !== voice ? " · đang dùng: " + esc(now) : now === voice ? " · giữ nguyên" : ""}</div><div>${esc(why)}</div><audio controls hidden style="width:100%;height:34px;margin-top:4px"></audio></div>
      <button class="btn small fit" data-vd-hear>▶ Nghe thử</button></div>`;
    const n = r.narrator;
    out.innerHTML = `<div class="vd-list">${row("narrator", "Người kể", n.voice, n.name, n.heard, `· nhịp ${esc(PACE[n.pace] || n.pace)}`, n.why, n.now === n.voice && n.now_pace === n.pace ? n.voice : n.now, `data-pace="${esc(n.pace)}"`)}
      ${r.characters.map((c) => row(c.slug, c.name, c.voice, c.voice_name, c.heard, `· ${esc(TONE[c.timbre] || c.timbre)}`, c.why, c.now, `data-name="${esc(c.name)}" data-timbre="${esc(c.timbre)}"`)).join("")}</div>
      ${r.notes ? `<div class="note" style="margin-top:8px">${esc(r.notes)}</div>` : ""}
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="vd-apply">Áp dụng các mục đã chọn</button><span></span></div>`;
  };
  directPoll();
  drawAngles(ch);
  window.VFLegacyPlus?.enhanceCastCard?.(ch);
  // a character's look, way of talking, tone and voice: saved as soon as one is changed (no save button)
  card.addEventListener("change", (e) => { const f = e.target.closest("[data-look],[data-voice],[data-timbre],[data-ttsvoice]"); if (!f) return;
    const name = f.dataset.look ?? f.dataset.voice ?? f.dataset.timbre ?? f.dataset.ttsvoice; card.querySelector(`[data-cast-save="${CSS.escape(name)}"]`)?.click(); });
  card.querySelectorAll("[data-cast-ren]").forEach((b) => { b.onclick = () => {
    const h = b.previousElementSibling, old = h.textContent, f = document.createElement("form"); f.className = "cast-renf";
    f.innerHTML = `<input value="${esc(old)}" aria-label="Tên mới" maxlength="60"><button class="btn small primary">Lưu</button><button type="button" class="btn small">Huỷ</button>`;
    h.replaceWith(f); b.hidden = true; const inp = f.querySelector("input"); inp.focus(); inp.select();
    f.querySelector("button[type=button]").onclick = () => { f.replaceWith(h); b.hidden = false; };
    f.onsubmit = (e) => { e.preventDefault(); const v = inp.value.trim(); if (!v || v === old) return f.querySelector("button[type=button]").click();
      act(async () => { await api(`/api/channels/${ch.id}/cast/${b.dataset.castRen}/rename`, "POST", { name: v }); loadCast(ch); }, `Đã đổi tên thành ${v}.`); };
  }; });
  // the search in open speech collections: progress, then the voices added to Fish and where they come from
  const findPoll = async () => {
    const out = $("#vd-find-out"); if (!out || !card.isConnected) return;
    let st; try { st = await api(`/api/channels/${ch.id}/cast/find`); } catch { return; }
    if (st.running) { out.innerHTML = `<div class="muted" style="margin-top:10px">⏳ ${esc(st.log?.[st.log.length - 1] || "Đang tìm giọng trên kho mở...")}</div>`; $("#vd-find").disabled = true; return setTimeout(findPoll, 2500); }
    $("#vd-find").disabled = false;
    const credits = (st.credits || []).filter((c) => +c.channel === +ch.id);
    out.innerHTML = (st.error ? `<div class="err" style="margin-top:10px">${esc(st.error)}</div>` : "")
      + (st.result ? `<div class="note" style="margin-top:10px">${st.result.added.length ? `Đã thêm ${st.result.added.length} giọng mới vào Fish: ${st.result.added.map((a) => `<b>${esc(a.voice)}</b> (${esc(a.role)} · ${esc(a.heard)})`).join(", ")}. Bấm <b>🎧 AI đạo diễn lồng tiếng</b> để phân vai lại với các giọng này.` : "Chưa thêm được giọng nào."}${st.result.notes ? `<div class="muted" style="margin-top:4px">${esc(st.result.notes)}</div>` : ""}</div>` : "")
      + (credits.length ? `<details style="margin-top:8px"><summary class="muted">Nguồn các giọng lấy từ kho mở (${credits.length}) · cần ghi nguồn trong mô tả video</summary><div class="muted" style="margin-top:6px;line-height:1.6">${credits.map((c) => `${esc(c.voice)}: ${esc(c.dataset)} (${esc(c.licence)}) · <a href="${esc(c.source)}" target="_blank" rel="noopener">${esc(c.source)}</a>`).join("<br>")}</div></details>` : "");
  };
  findPoll();
  // the voices this channel's engine has, in each character's list; the one the casting used in the latest video beside it
  const cvSync = () => card.classList.toggle("no-cv", !$("#cast-cv")?.checked);
  cvSync();
  if ($("#cast-cv")) $("#cast-cv").onchange = (e) => { cvSync(); chSave(ch, { character_voices: e.target.checked }, e.target.checked ? "Nhân vật đọc bằng giọng riêng." : "Người kể đọc cả lời thoại."); };
  const eng = ch.config.tts_engine || S.languages?.[ch.config.language]?.default_engine || "";
  const engName = (S.api_providers?.voice || []).find((p) => p.id === eng)?.label || S.engines?.[eng]?.label || eng;
  api(`/api/channels/${ch.id}/cast/voices`).then((v) => {
    const list = v.voices || [];
    const ce = $("#cast-engine"); if (ce) ce.innerHTML = `Giọng lấy từ <b>${esc(engName || "chưa chọn")}</b>, nơi Xưởng đang đặt khâu Giọng đọc${eng === "voxcpm" ? " (giọng của bạn đã thu)" : ""} · ${list.length} giọng · <a href="${hashOf("channel", ch.id, "factory")}">đổi ở Xưởng</a>${v.error ? ` · <span class="err">${esc(v.error)}</span>` : ""}`;
    const label = (x) => { const tags = [{ female: "nữ", male: "nam" }[x.gender], { young: "trẻ", old: "già", child: "trẻ em" }[x.age]].filter(Boolean); return `${x.name}${tags.length ? " · " + tags.join(", ") : ""}${String(x.id) === v.narrator ? " · giọng người kể" : ""}`; };
    card.querySelectorAll("select[data-ttsvoice]").forEach((sel) => {
      const cur = sel.value;
      sel.innerHTML = `<option value="">Để AI chọn trong ${list.length} giọng của ${esc(engName || "engine")}</option>` + list.map((x) => `<option value="${esc(String(x.id))}" ${String(x.id) === cur ? "selected" : ""}>${esc(label(x))}</option>`).join("")
        + (cur && !list.some((x) => String(x.id) === cur) ? `<option value="${esc(cur)}" selected>${esc(cur)}</option>` : "");
    });
    card.querySelectorAll("[data-recent]").forEach((el) => { const n = (v.recent || {})[el.dataset.recent]; el.textContent = n ? `Video gần nhất AI cho đọc bằng giọng: ${n}` : ""; });
  }).catch(() => {});
  card.onclick = async (e) => {
    const t = e.target.dataset;
    if (t.castSave) act(async () => { await api(`/api/channels/${ch.id}/cast`, "POST", { name: t.castSave, look: card.querySelector(`[data-look="${CSS.escape(t.castSave)}"]`).value, voice: card.querySelector(`[data-voice="${CSS.escape(t.castSave)}"]`).value, timbre: card.querySelector(`[data-timbre="${CSS.escape(t.castSave)}"]`).value, tts_voice: card.querySelector(`[data-ttsvoice="${CSS.escape(t.castSave)}"]`).value }); await again(); }, "Đã tự lưu. Dùng từ video sau.");
    if (e.target.id === "vd-find") return act(async () => { await api(`/api/channels/${ch.id}/cast/find`, "POST"); findPoll(); });
    if (e.target.id === "vd-run") return act(async () => { await api(`/api/channels/${ch.id}/cast/direct`, "POST"); directPoll(); });
    if (t.vdHear !== undefined) {   // hear a proposal: the narrator says who speaks, then the character in the proposed voice and tone
      const row = e.target.closest("[data-vd]"), au = row.querySelector("audio");
      return act(async () => {
        toast("Đang đọc thử...", 20000);
        const r = row.dataset.vd === "narrator"
          ? await api("/api/voices/preview", "POST", { config: { ...ch.config, tts_voice: row.dataset.voice, voice_pace: row.dataset.pace }, b64: !!window.VF_REMOTE })
          : await api(`/api/channels/${ch.id}/cast/${row.dataset.vd}/preview`, "POST", { tts_voice: row.dataset.voice, timbre: row.dataset.timbre, b64: !!window.VF_REMOTE });
        au.src = r.audio || URL.createObjectURL(await r.blob()); au.hidden = false; au.play().catch(() => {});
      });
    }
    if (e.target.id === "vd-apply") {
      const rows = [...card.querySelectorAll("[data-vd]")].filter((r) => r.querySelector("input[type=checkbox]")?.checked);
      const nar = rows.find((r) => r.dataset.vd === "narrator");
      const characters = rows.filter((r) => r.dataset.vd !== "narrator").map((r) => ({ name: r.dataset.name, voice: r.dataset.voice, voice_name: r.dataset.vname, timbre: r.dataset.timbre }));
      if (!rows.length) return toast("Chưa chọn mục nào để áp dụng.");
      return act(async () => {
        await api(`/api/channels/${ch.id}/cast/direct/apply`, "POST", { characters, narrator: nar ? { voice: nar.dataset.voice, pace: nar.dataset.pace } : null });
        if (nar) { ch.config.tts_voice = nar.dataset.voice; ch.config.voice_pace = nar.dataset.pace; }
        await again();
      }, "Đã áp dụng. Video làm từ giờ dùng các giọng này.");
    }
    if (t.castHear) {
      const name = card.querySelector(`[data-cast-hear="${CSS.escape(t.castHear)}"]`).closest(".cast-char").querySelector("h3").textContent;
      const au = card.querySelector(`[data-cast-audio="${CSS.escape(t.castHear)}"]`);
      return act(async () => {
        toast("Đang đọc thử...", 20000);
        const r = await api(`/api/channels/${ch.id}/cast/${t.castHear}/preview`, "POST", { tts_voice: card.querySelector(`[data-ttsvoice="${CSS.escape(name)}"]`).value, timbre: card.querySelector(`[data-timbre="${CSS.escape(name)}"]`).value, b64: !!window.VF_REMOTE });
        au.src = r.audio || URL.createObjectURL(await r.blob());   // through the portal the sound comes back as text
        au.hidden = false; au.play().catch(() => {});
      });
    }
    if (t.castMake) act(async () => { toast("Đang vẽ chân dung...", 8000); await api(`/api/channels/${ch.id}/cast/${t.castMake}/portrait`, "POST"); await again(); }, "Đã có chân dung.");
    if (t.castDel && await sure("Xoá nhân vật này khỏi kênh?")) act(async () => { await api(`/api/channels/${ch.id}/cast/${t.castDel}/remove`, "POST"); await again(); });
    if (e.target.id === "cast-add") act(async () => { await api(`/api/channels/${ch.id}/cast`, "POST", { name: $("#cast-name").value.trim(), look: $("#cast-look").value.trim(), voice: $("#cast-talk").value.trim() }); await again(); }, "Đã thêm nhân vật.");
    if (e.target.closest("#cast-new")) { const f = $("#cast-addf"); f.hidden = !f.hidden; $("#cast-new").setAttribute("aria-expanded", !f.hidden); if (!f.hidden) $("#cast-name").focus(); }
    if (e.target.id === "cast-addx") { $("#cast-addf").hidden = true; $("#cast-new").setAttribute("aria-expanded", "false"); }
  };
  const perf = $("#perf-card");
  if (perf && d.performance.length) {
    const rows = d.performance, k = Math.min(5, rows.length);
    const tr = (r) => `<tr><td>${esc(r.title)}</td><td class="num">${r.views}</td><td class="num">${r.per_day}</td><td class="num">${r.like_rate}%</td><td class="num">${r.comments}</td></tr>`;
    perf.hidden = false;
    perf.innerHTML = `<h2>Số liệu AI đang học</h2><div class="muted">${rows.length >= 4 ? "Mỗi lần chọn chủ đề và viết tiêu đề, AI được đưa bảng này (video tốt nhất và yếu nhất theo lượt xem mỗi ngày) để nghiêng về kiểu nội dung khán giả chọn." : `Cần ít nhất 4 video đã đăng có số liệu thì AI mới bắt đầu rút kinh nghiệm (hiện có ${rows.length}).`} Số liệu tự cập nhật trước mỗi kịch bản mới.</div>
      <div class="table-wrap" style="margin-top:8px"><table><thead><tr><th>Video (tốt → yếu)</th><th class="num">Xem</th><th class="num">Xem/ngày</th><th class="num">Thích</th><th class="num">Bình luận</th></tr></thead><tbody>${rows.slice(0, k).map(tr).join("")}${rows.length > 2 * k ? '<tr><td colspan="5" class="muted">…</td></tr>' : ""}${rows.slice(Math.max(k, rows.length - k)).map(tr).join("")}</tbody></table></div>`;
  }
}
window.resumeQueue = () => act(async () => { await api("/api/queue/resume", "POST"); await loadState(); }, "Hàng đợi chạy tiếp.");
// A copy that is not paired with a portal yet shows only this: paste the code, wait for the server.
function pairScreen() {
  let o = $("#pair-screen");
  if (!S.cloud?.must_pair || window.VF_REMOTE) return o?.remove();
  if (!o) {
    o = document.createElement("div"); o.id = "pair-screen";
    o.style.cssText = "position:fixed;inset:0;z-index:9000;display:grid;place-items:center;background:var(--bg);padding:16px;overflow:auto";
    document.body.appendChild(o);
    o.innerHTML = `<div class="card" style="max-width:560px;width:100%"><h2 style="margin-top:0">Ghép máy này với portal</h2>
      <p>Trên portal, vào <b>Máy → Thêm máy</b> để lấy mã, rồi dán vào đây.</p>
      <label for="pair-code">Mã ghép nối</label><textarea id="pair-code" rows="4" placeholder="Dán nguyên mã do portal cấp" style="font-family:monospace;font-size:12px"></textarea>
      <div id="pair-msg" class="muted" style="margin-top:8px"></div>
      <div class="row" style="margin-top:12px"><button class="btn primary fit" id="pair-go">Ghép máy</button><button class="btn fit" id="pair-upd">Kiểm tra bản mới</button><span></span></div></div>`;
    $("#pair-go").onclick = () => act(async () => {
      const code = $("#pair-code").value.trim(), mode = "";   // every machine is a worker of the portal
      if (!code) throw new Error("Dán mã ghép nối trước.");
      await api("/api/settings", "POST", { cloud_pairing: code, cloud_enabled: true, cloud_mode: mode });
      $("#pair-msg").textContent = "Đang kết nối tới server...";
      for (let i = 0; i < 30; i++) { await new Promise((r) => setTimeout(r, 2000)); await loadState(); if (!S.cloud?.must_pair && (mode !== "sync" || S.cloud?.connected)) { toast(mode === "sync" ? "Đã ghép. Kênh của máy này sẽ được đồng bộ lên server." : "Đã ghép. Máy này giờ là worker của portal."); render(); return; } if (S.cloud?.error) $("#pair-msg").textContent = S.cloud.error; }
      throw new Error(S.cloud?.error || "Server chưa chấp nhận mã. Kiểm tra mạng và mã rồi thử lại.");
    });
    $("#pair-upd").onclick = () => act(async () => { const r = await api("/api/update/check"); $("#pair-msg").textContent = r.available ? `Có bản mới ${r.latest}.` : (r.note || "Đã là bản mới nhất."); if (r.available && await sure(`Cập nhật lên ${r.latest}?`)) await api("/api/update/apply", "POST", {}); });
  }
  if (S.cloud?.paired && $("#pair-msg") && !$("#pair-msg").textContent) $("#pair-msg").textContent = S.cloud.gate || "";
}
async function pauseQueue() {
  const busy = S.videos.filter((v) => v.status === "running").length;
  if (!(await sure(busy ? "Tạm dừng hàng đợi? Video đang làm sẽ dừng ngay và quay lại hàng đợi; phần đã làm xong được giữ, bấm Chạy tiếp là làm tiếp từ đó." : "Tạm dừng hàng đợi? Video mới sẽ chờ tới khi bạn bấm Chạy tiếp."))) return;
  await act(async () => { await api("/api/queue/pause", "POST"); await loadState(); await pollVideos(); stopTicker(); }, "Đã tạm dừng hàng đợi.");
}
async function updateNow() {
  if (!(await sure("Cập nhật ngay? Hàng đợi tạm dừng, video đang làm quay lại hàng đợi (giữ phần đã xong), app tự khởi động lại rồi làm tiếp."))) return;
  await act(async () => {
    await api("/api/update/apply", "POST", {});
    const poll = setInterval(async () => {
      let st; try { st = await api("/api/update/status"); } catch { clearInterval(poll); toast("Đang khởi động lại… chờ vài giây rồi mở lại app (Ctrl+F5).", 0); return; }
      if (st.error) { clearInterval(poll); toast("Cập nhật lỗi: " + st.error, 0, true); loadState(); } else if (!st.running && !st.done) clearInterval(poll); else toast(st.step, 2500);
    }, window.VF_REMOTE ? 5000 : 2000);
  });
}
async function loadState() {
  const st = await api("/api/state");
  Object.assign(S, st);
  window.VF_ME = S.me;   // studio.js shows only the themes this account may use
  pairScreen();
  const notes = [];
  if (S.ai_fallback?.active && !S.ai_pause?.until) notes.push(`<b>Đang dùng AI dự phòng:</b> ${esc(S.ai_fallback.note)} AI chính dùng lại được lúc <b>${whenText(S.ai_fallback.until)}</b>.`);
  if (S.update?.latest) notes.push(`<b>Có bản mới ${esc(S.update.latest)}</b> (đang dùng ${esc(S.update.current)}). ${S.update.mode === "now" ? "Chương trình sẽ tạm dừng hàng đợi và tự cập nhật ngay." : esc(S.update.note || "Sẽ tự cài khi chương trình rảnh.")} <button class="btn small" onclick="updateNow()">Cập nhật ngay</button>`);
  if (S.ai_pause?.gate) notes.push(`<b>Worker đang ngừng làm video:</b> ${esc(S.ai_pause.reason)}`);
  else if (S.ai_pause?.manual) notes.push(`<b>Hàng đợi đang tạm dừng</b> — ${esc(S.ai_pause.reason)} Video đang làm dở đã quay lại hàng đợi, phần đã xong được giữ nguyên. <button class="btn small primary" onclick="resumeQueue()">Chạy tiếp</button>`);
  else if (S.ai_pause?.until) notes.push(`<b>Hàng đợi đang tạm dừng:</b> ${esc(S.ai_pause.reason)} ${S.ai_pause.known ? "AI báo hạn mức phục hồi lúc" : "AI không báo giờ phục hồi; chương trình tự thử lại lúc"} <b>${whenText(S.ai_pause.until)}</b>${S.ai_pause.known ? ", hàng đợi tự chạy tiếp lúc đó" : " (nếu vẫn chưa được thì cứ 30 phút thử lại một lần)"}; video đang làm dở được giữ nguyên phần đã xong. Muốn chạy ngay: xử lý xong (nạp tiền, hoặc đổi nhà cung cấp/AI ở <a href="#/settings">Cài đặt</a>) rồi bấm <button class="btn small" onclick="resumeQueue()">Chạy tiếp ngay</button>`);
  if (!isWorker()) {  // a worker gets its AI and keys from the server; what it lacks per channel is shown on the portal
  if (!S.ai.writer.ready) notes.push(`Chưa cấu hình AI viết kịch bản (${esc(S.ai.writer.detail)}): đang dùng kịch bản mẫu. Chọn cách dùng AI ở trang <a href="#/settings">Cài đặt</a>.`);
  if (S.settings.image_backend === "comfyui" && !S.settings.gpu_rent && !(S.settings.comfy_helpers || "").trim() && !S.comfy_installed && S.settings.comfy_url.includes("127.0.0.1")) notes.push('Chưa có <b>nguồn ảnh</b> dùng được: đang chọn ComfyUI nhưng máy chưa cài. Máy card yếu thì vào <a href="#/connect">Kết nối</a> nhập API key rồi chọn "Nguồn ảnh" ở <a href="#/settings">Cài đặt</a>; muốn chạy trên máy thì cài ở trang <a href="#/system">Hệ thống</a>.');
  if (S.settings.image_backend === "placeholder") notes.push('Ảnh đang ở chế độ <b>giả lập</b> (không cần GPU). Đổi sang ComfyUI ở trang <b>Cài đặt</b> khi đã cài xong.');
  }
  $("#banner").innerHTML = notes.map((n) => note(n, "warn")).join("");
}


// ------------------------------------------------------- new channel wizard
// A few questions instead of the long form: what kind of channel, the basics, how it looks, how it
// sounds, who is in it (stories) or where the videos come from (Vietsub). Everything stays editable later.
let wizardDraft = null, wizardName = "";
const WZ_TYPES = [
  ["story", "Truyện kể", "Mỗi video là một câu chuyện hư cấu với nhân vật quen thuộc của kênh. AI tự nghĩ tình huống, viết thoại, vẽ cảnh.", "Mẹ chồng nàng dâu, chuyện công sở, truyện cổ tích..."],
  ["book", "Chuyển thể sách theo tập", "Tải lên một cuốn sách (file chữ, PDF, kể cả PDF quét hay ảnh chụp trang). AI đọc, chia thành các tập và kể lại từng tập, bám sát nguyên tác.", "Truyện cổ, tiểu thuyết kinh điển, sách của chính bạn..."],
  ["news", "Tin tức", "AI tìm tin mới nhất trong 2-3 ngày qua về lĩnh vực của kênh, viết bản tin có ngày tháng và ghi nguồn.", "Tin công nghệ, bóng đá, kinh tế, showbiz..."],
  ["facts", "Kiến thức", "AI tra cứu trên web rồi viết video giải thích, có nguồn cho từng số liệu.", "Sức khoẻ, lịch sử, khoa học, mẹo vặt..."],
  ["vietsub", "Sub video nước ngoài", "Lấy video hay từ nền tảng khác (Bilibili, Rutube, VK...), nhận dạng lời, dịch và gắn phụ đề bằng ngôn ngữ bạn chọn (tiếng Việt, Anh, Nhật...), ghi rõ nguồn.", "Phim tài liệu Nga, vlog Trung Quốc, bài giảng..."],
];
const WZ_ICONS = { story: "chat", book: "book", news: "news", facts: "bulb", vietsub: "subs", audiostory: "mic" };
const WZ_SHORT = { story: "Truyện kể", book: "Chuyển thể", news: "Tin tức", facts: "Kiến thức", vietsub: "Sub video", audiostory: "Truyện audio" };
// the channel types as five slanted tiles: a big icon and a short name; ⓘ tells what the type does
const typePick = (cur) => `<div class="wz-types" role="group" aria-label="Loại kênh">${WZ_TYPES.map(([v]) => `<div class="wz-type${cur === v ? " on" : ""}">
    <button type="button" class="wz-tile" data-pick="type" data-val="${v}" aria-pressed="${cur === v}"><span class="wz-big">${icon(WZ_ICONS[v])}</span><b>${esc(WZ_SHORT[v])}</b></button>
    <button type="button" class="wz-info" data-info="${v}" aria-label="Đọc thêm về ${esc(WZ_SHORT[v])}" aria-expanded="false">i</button></div>`).join("")}</div>
  <div class="wz-typeinfo" id="wz-typeinfo" aria-live="polite"></div>`;
const WZ_STYLES = [
  ["cinematic photo, realistic, natural light, shallow depth of field, subtle film grain", "Ảnh chân thực kiểu điện ảnh"],
  ["cinematic digital painting, dramatic lighting, rich colors, highly detailed", "Tranh kỹ thuật số"],
  ["3D animated film still, soft global illumination, expressive characters, vibrant colors", "Hoạt hình 3D"],
  ["anime illustration, clean line art, soft cel shading, detailed background", "Anime"],
  ["warm watercolor illustration, soft light, gentle colors, paper texture", "Màu nước ấm áp"],
  ["comic book illustration, bold ink lines, flat vivid colors, halftone shading", "Truyện tranh"],
];
function channelWizard() {
  const D = S.channel_defaults;
  const W = { step: 0, type: "", name: "", language: D.language, format: "long", duration_min: 5, duration_sec: 50, niche: "", topics: "",
    style_prompt: WZ_STYLES[1][0], look: "none", transition: "mix", tts_engine: "", tts_voice: "", character_voices: true, voice_direction: true, sfx: true, music: "",
    people: [{ name: "", about: "" }, { name: "", about: "" }], portraits: true,
    sources: "", source_lang: "", sub_lang: "vi", title_tag: "", crawl_count: 3, crawl_max_minutes: 20, credit_text: "", rights_ok: false, book_episodes: 0, files: [] };
  let box = $("#wizard");
  if (!box) { box = document.createElement("div"); box.id = "wizard"; box.className = "wz-overlay"; document.body.appendChild(box); }
  const stepsFor = () => W.type === "book" ? ["type", "basic", "look", "sound", "bookfile", "review"] : W.type === "vietsub" ? ["type", "basic", "sources", "review"] : W.type === "story" ? ["type", "basic", "look", "sound", "people", "review"] : ["type", "basic", "look", "sound", "review"];
  const TITLES = { type: "Kênh của bạn thuộc loại nào?", basic: "Thông tin cơ bản", look: "Hình ảnh và cảnh quay", sound: "Giọng đọc và âm thanh", people: "Nhân vật của kênh", sources: "Nguồn video và phụ đề", bookfile: "Cuốn sách cần chuyển thể", review: "Xem lại rồi tạo kênh" };
  const SHORT = { bookfile: "Sách", type: "Loại kênh", basic: "Cơ bản", look: "Hình ảnh", sound: "Âm thanh", people: "Nhân vật", sources: "Nguồn", review: "Xem lại" };
  const SUBS = { type: "Chọn một loại. Mỗi loại có cách làm video riêng; đổi được sau trong Thiết lập kênh.", basic: "Vài thông tin để AI hiểu kênh của bạn.", look: "Video sẽ trông như thế nào.", sound: "Video sẽ nghe như thế nào.", people: "Những người xuất hiện thường xuyên trong truyện.", sources: "Lấy video ở đâu và dịch sang tiếng gì.", bookfile: "Tải sách lên. Chương trình tự chuyển thành chữ, kể cả trang quét.", review: "Kiểm tra lại. Mọi thứ đều sửa được sau." };
  const inp = (key, label, attrs = "", hint = "") => `<div><label>${label}</label><input data-w="${key}" value="${esc(W[key])}" ${attrs}>${hint ? `<div class="muted">${hint}</div>` : ""}</div>`;
  const area = (key, label, rows, ph, hint = "") => `<div><label>${label}</label><textarea data-w="${key}" rows="${rows}" placeholder="${esc(ph)}">${esc(W[key])}</textarea>${hint ? `<div class="muted">${hint}</div>` : ""}</div>`;
  const sel = (key, label, opts) => `<div><label>${label}</label><select data-w="${key}">${opts.map(([v, t]) => `<option value="${esc(v)}" ${String(W[key]) === String(v) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></div>`;
  const chk = (key, label) => `<label class="check"><input type="checkbox" data-w="${key}" ${W[key] ? "checked" : ""}> ${label}</label>`;
  const cardPick = (key, items, cols = 2) => `<div class="wz-grid ${cols === 3 ? "three" : ""}">${items.map(([v, t, d, eg]) => `<button type="button" class="wz-pick ${W[key] === v ? "on" : ""}" data-pick="${key}" data-val="${esc(v)}" aria-pressed="${W[key] === v}">${key === "type" ? `<span class="wz-ico">${icon(WZ_ICONS[v])}</span>` : ""}<span><b>${esc(t)}</b>${d ? `<span class="wz-desc">${esc(d)}</span>` : ""}${eg ? `<span class="wz-eg">Vd: ${esc(eg)}</span>` : ""}</span></button>`).join("")}</div>`;
  const engines = () => { const lang = S.languages[W.language]; const local = lang.engines.filter((k) => S.engines[k]).map((k) => [k, S.engines[k].label]); const apis = (S.api_providers?.voice || []).map((p) => [p.id, p.label + " (API)"]); return [["", `Mặc định cho ${lang.label}`], ...local, ...apis]; };
  const body = {
    type: () => typePick(W.type),
    basic: () => `<div class="grid">${inp("name", "Tên kênh", 'placeholder="Vd: Chuyện Nhà Mình"')}${W.type === "vietsub" ? "" : sel("language", "Ngôn ngữ của video", Object.entries(S.languages).map(([k, l]) => [k, l.label]))}
        ${W.type === "vietsub" ? "" : sel("format", "Định dạng", [["long", "Video dài, ngang 16:9"], ["short", "Short dọc 9:16"]]) + (W.format === "short" ? inp("duration_sec", "Thời lượng (giây)", 'type="number" min="15" max="180"') : inp("duration_min", "Thời lượng (phút)", 'type="number" min="1" max="30"'))}</div>
      ${area("niche", W.type === "vietsub" ? "Kênh chuyên về mảng gì? (để AI đặt tiêu đề, mô tả cho hợp)" : "Kênh nói về gì? (một hai câu, càng cụ thể càng tốt)", 2, { story: "Vd: chuyện mẹ chồng nàng dâu ở một gia đình ba thế hệ tại Hà Nội, hài mà ấm", book: "Vd: kể lại các tác phẩm kinh điển thế giới cho người bận rộn", news: "Vd: tin công nghệ và AI mỗi ngày cho người Việt", facts: "Vd: kiến thức sức khoẻ dễ hiểu cho người trung niên", vietsub: "Vd: phim tài liệu thiên nhiên và du lịch Nga, sub cho người Việt" }[W.type] || "")}
      ${W.type === "vietsub" || W.type === "book" ? "" : area("topics", "Các mảng nội dung con (mỗi dòng một mảng, không bắt buộc)", 3, { story: "Chuyện bếp núc\nChuyện tiền bạc\nChuyện nuôi dạy cháu", news: "Sản phẩm mới\nChính sách\nPhỏng vấn", facts: "Dinh dưỡng\nGiấc ngủ\nVận động" }[W.type] || "", "AI chọn chủ đề trong các mảng này khi bạn để nó tự nghĩ.")}`,
    look: () => `<label>Phong cách hình ảnh</label>${cardPick("style_prompt", WZ_STYLES.map(([v, t]) => [v, t, v]), 3)}
      <div class="grid" style="margin-top:10px">${sel("look", "Tông màu toàn video", [["none", "Giữ nguyên"], ["cinematic", "Điện ảnh (tương phản, hạt phim)"], ["warm", "Ấm"], ["cool", "Lạnh"], ["vintage", "Hoài cổ"], ["bw", "Đen trắng"]])}${sel("transition", "Chuyển cảnh", [["mix", "Pha trộn nhiều kiểu"], ["fade", "Chỉ mờ dần"], ["slide", "Trượt ngang"], ["zoom", "Zoom vào"], ["cut", "Cắt thẳng"]])}</div>
      ${W.type === "news" ? note("Kênh tin tức không vẽ người thật có tên: ảnh sẽ là địa điểm, đồ vật, cảnh minh hoạ.") : ""}`,
    sound: () => `<div class="grid">${sel("tts_engine", "Giọng đọc (engine)", engines())}<div><label>Giọng</label><select data-w="tts_voice" id="wz-voice"><option value="">Mặc định</option></select><div class="muted" id="wz-voice-note"></div></div>
        ${sel("music", "Nhạc nền", [["", "Theo Cài đặt chung"], ["none", "Không nhạc"], ["library", "Thư mục data/music"], ...(S.api_providers?.music || []).map((m) => [m.id, m.label])])}</div>
      <div style="margin-top:8px;display:grid;gap:6px">${W.type === "story" || W.type === "book" ? chk("character_voices", "Lồng tiếng nhân vật: mỗi câu thoại đọc bằng giọng/tông riêng của người nói") : ""}${chk("voice_direction", "Đạo diễn giọng đọc: AI chỉnh nhịp nhanh chậm và quãng nghỉ theo từng cảnh")}${chk("sfx", "Tiếng động ở các khoảnh khắc chính (cần API key ElevenLabs hoặc file trong data/sfx)")}</div>`,
    people: () => `<div class="muted">Kể tên và vài nét về từng nhân vật xuất hiện thường xuyên (tối đa 6). AI sẽ chốt ngoại hình, cách nói và tông giọng cho từng người và giữ nguyên qua các tập. Bỏ trống cũng được: AI tự tạo nhân vật ở tập đầu.</div>
      ${W.people.map((q, i) => `<div class="row" style="margin-top:8px;align-items:end"><div style="max-width:190px"><label>Tên</label><input data-p="${i}" data-f="name" value="${esc(q.name)}" placeholder="Vd: Bà Tư"></div><div><label>Vài nét (tuổi, tính cách, quan hệ, ngoại hình nếu muốn)</label><input data-p="${i}" data-f="about" value="${esc(q.about)}" placeholder="Vd: mẹ chồng 65 tuổi, khó tính nhưng thương con, tóc bạc búi cao, hay mặc áo bà ba nâu"></div></div>`).join("")}
      <div class="row" style="margin-top:8px">${W.people.length < 6 ? '<button type="button" class="btn small fit" id="wz-addp">Thêm nhân vật</button>' : ""}<span></span></div>
      <div style="margin-top:8px">${chk("portraits", "Vẽ luôn ảnh chân dung cho từng nhân vật sau khi tạo kênh (dùng nguồn ảnh đang chọn)")}</div>`,
    bookfile: () => `<label class="wz-drop" for="wz-files">${icon("upload")}<b>Chọn file sách</b><span>.txt · .pdf (có chữ hoặc bản quét) · ảnh chụp từng trang (.jpg, .png). Chọn được nhiều file; thứ tự theo tên file.</span><input id="wz-files" type="file" multiple accept=".txt,.md,.pdf,image/*" hidden></label>
      <div id="wz-filelist" class="muted" style="margin-top:8px">${W.files.length ? W.files.map((f) => `· ${esc(f.name)} (${Math.max(1, Math.round(f.size / 1024))} KB)`).join("<br>") : "Chưa chọn file nào. Có thể bỏ qua và tải lên sau ở trang của kênh."}</div>
      <div class="grid" style="margin-top:10px">${inp("book_episodes", "Chia thành bao nhiêu tập", 'type="number" min="0" max="200"', "Để 0: AI tự quyết định theo độ dài và nhịp của sách.")}</div>
      ${note("PDF quét và ảnh trang được AI đọc từng trang nên tốn lượt AI (một lượt mỗi trang) và mất thời gian với sách dày. PDF có sẵn chữ và file .txt thì nhanh, không tốn lượt nào.")}
      <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px">${chk("rights_ok", "<b>Tôi xác nhận có quyền chuyển thể cuốn sách này</b> (sách đã hết hạn bảo hộ, sách của tôi, hoặc được tác giả / nhà xuất bản cho phép).")}
        <div class="muted" style="margin-top:4px">Ghi tên tác giả không thay cho quyền chuyển thể. Ở Việt Nam tác phẩm được bảo hộ tới 50 năm sau khi tác giả mất. Chương trình chỉ đọc sách khi bạn đã tích ô này.</div></div>`,
    sources: () => `${S.vietsub?.installed ? "" : note('Kênh sub cần <b>bộ tải video và nhận dạng lời nói</b> (khoảng 300 MB). Chương trình sẽ tự cài sau khi bạn tạo kênh; theo dõi ở trang <a href="#/system">Hệ thống</a>.')}
      ${area("sources", "Link cần quét: mỗi dòng một kênh, danh sách phát hoặc video", 4, "https://rutube.ru/channel/123456/\nhttps://space.bilibili.com/123456/video\nhttps://vk.com/video/@tenkenh", "Chương trình lấy video mới nhất của từng nguồn, bỏ qua video đã làm. Hỗ trợ các trang mà yt-dlp tải được (Bilibili, Rutube, VK, OK.ru, Douyin, Weibo...). Sửa danh sách bất cứ lúc nào trong Thiết lập kênh.")}
      <div class="grid" style="margin-top:8px">${sel("source_lang", "Ngôn ngữ của video nguồn", Object.entries(S.vietsub?.langs || { "": "Tự nhận dạng" }))}${inp("crawl_count", "Số video mới mỗi lần quét", 'type="number" min="1" max="20"')}${inp("crawl_max_minutes", "Bỏ qua video dài hơn (phút)", 'type="number" min="1" max="180"')}</div>
      <div class="grid" style="margin-top:8px">${sel("sub_lang", "Phụ đề dịch sang", Object.entries(S.vietsub?.targets || { vi: "Tiếng Việt" }))}${inp("title_tag", "Nhãn đầu tiêu đề", 'placeholder="Tự đặt theo ngôn ngữ, vd [Vietsub]"', "Để trống = tự đặt. Gõ dấu - nếu không muốn nhãn.")}</div>
      ${inp("credit_text", "Dòng ghi nguồn (hiện ở góc video và trong mô tả)", 'placeholder="Tự viết bằng ngôn ngữ phụ đề, vd: Nguồn: {uploader} ({platform})"', "Để trống = tự viết. Dùng được {uploader} (tên kênh gốc), {platform}, {url}, {title}. Link video gốc luôn có trong mô tả.")}
      <div style="margin-top:10px;padding:10px;border:1px solid var(--border);border-radius:8px">${chk("rights_ok", "<b>Tôi xác nhận có quyền đăng lại video từ các nguồn này</b> (video của tôi, có giấy phép dùng lại, hoặc chủ kênh gốc đồng ý).")}
        <div class="muted" style="margin-top:4px">Ghi nguồn không thay cho quyền đăng lại. Đăng lại video của người khác khi chưa được phép có thể bị gỡ, bị gậy bản quyền hoặc tắt kiếm tiền vì "nội dung dùng lại". Chương trình chỉ quét nguồn khi bạn đã tích ô này.</div></div>`,
    review: () => `<div class="table-wrap"><table><tbody>
        <tr><td>Loại kênh</td><td><b>${esc(WZ_TYPES.find(([k]) => k === W.type)?.[1] || "")}</b></td></tr><tr><td>Tên</td><td>${esc(W.name)}</td></tr><tr><td>${W.type === "vietsub" ? "Phụ đề" : "Ngôn ngữ"}</td><td>${esc(W.type === "vietsub" ? (S.vietsub?.targets?.[W.sub_lang] || W.sub_lang) : S.languages[W.language].label)}</td></tr>
        ${W.type === "vietsub" ? `<tr><td>Nguồn</td><td>${W.sources.split("\n").filter((x) => x.trim()).map(esc).join("<br>") || '<span class="muted">chưa có - thêm sau trong Thiết lập kênh</span>'}</td></tr><tr><td>Quyền đăng lại</td><td>${W.rights_ok ? "đã xác nhận" : '<b style="color:var(--danger)">chưa xác nhận - kênh sẽ chưa quét được nguồn</b>'}</td></tr>`
          : `<tr><td>Định dạng</td><td>${W.format === "short" ? `Short dọc ${W.duration_sec} giây` : `Video dài ${W.duration_min} phút`}</td></tr><tr><td>Nội dung</td><td>${esc(W.niche)}</td></tr><tr><td>Hình ảnh</td><td>${esc(WZ_STYLES.find(([v]) => v === W.style_prompt)?.[1] || "")}</td></tr>
             ${W.type === "book" ? `<tr><td>Sách</td><td>${W.files.length ? W.files.map((f) => esc(f.name)).join(", ") : '<span class="muted">tải lên sau</span>'} · ${+W.book_episodes ? W.book_episodes + " tập" : "AI tự chia tập"}</td></tr><tr><td>Quyền chuyển thể</td><td>${W.rights_ok ? "đã xác nhận" : '<b style="color:var(--danger)">chưa xác nhận - chưa tải sách lên được</b>'}</td></tr>` : ""}
             ${W.type === "story" ? `<tr><td>Nhân vật</td><td>${W.people.filter((q) => q.name.trim()).map((q) => esc(q.name)).join(", ") || '<span class="muted">AI tự tạo ở tập đầu</span>'}</td></tr>` : ""}`}
      </tbody></table></div><div class="muted" style="margin-top:8px">Mọi thứ sửa lại được trong Thiết lập kênh. Kết nối YouTube làm sau, ở trang của kênh.</div>`,
  };
  const need = { type: () => (W.type ? "" : "Hãy chọn một loại kênh."), basic: () => (!W.name.trim() ? "Hãy đặt tên kênh." : !W.niche.trim() ? "Hãy viết một hai câu về nội dung kênh." : ""), sources: () => "" };
  const read = () => {
    box.querySelectorAll("[data-w]").forEach((e) => { W[e.dataset.w] = e.type === "checkbox" ? e.checked : e.type === "number" ? +e.value : e.value; });
    box.querySelectorAll("[data-p]").forEach((e) => { W.people[+e.dataset.p][e.dataset.f] = e.value; });
  };
  const loadVoices = async () => {
    const selv = $("#wz-voice"); if (!selv) return;
    const eng = W.tts_engine || S.languages[W.language].default_engine;
    try { const r = await api(`/api/voices?engine=${encodeURIComponent(eng)}`); if (!$("#wz-voice")) return;
      selv.innerHTML = '<option value="">Mặc định</option>' + (r.voices || []).map((v) => `<option value="${esc(v.id)}" ${v.id === W.tts_voice ? "selected" : ""}>${esc(v.name || v.id)}</option>`).join("");
      $("#wz-voice-note").textContent = r.error ? "Engine này chưa chạy/chưa cài: cài ở trang Hệ thống, rồi chọn giọng trong Thiết lập kênh." : (r.voices || []).length ? "" : "Engine này chưa có danh sách giọng."; } catch { /* the list is optional */ }
  };
  const draw = () => {
    const steps = stepsFor(), key = steps[W.step];
    box.innerHTML = `<div class="wz-card" role="dialog" aria-modal="true" aria-label="Thiết lập kênh mới">
      <div class="wz-top"><ol class="wz-steps" aria-label="Các bước">${steps.map((k, i) => `<li class="${i < W.step ? "done" : i === W.step ? "now" : ""}" ${i === W.step ? 'aria-current="step"' : ""}><span class="dot">${i < W.step ? icon("ok") : i + 1}</span><span class="lbl">${SHORT[k]}</span></li>`).join("")}</ol><button class="btn small" id="wz-close" aria-label="Đóng">Đóng</button></div>
      <h2 class="wz-title">${TITLES[key]}</h2><p class="wz-sub">${SUBS[key]}</p>
      <div id="wz-body">${body[key]()}</div><div id="wz-err" role="alert"></div>
      <div class="wz-foot"><button class="btn" id="wz-back" ${W.step ? "" : "hidden"}>Quay lại</button><span class="spacer"></span><button class="btn link" id="wz-full">Tự điền form đầy đủ</button><button class="btn primary" id="wz-next" ${key === "type" && !W.type ? "disabled" : ""}>${key === "review" ? "Tạo kênh" : "Tiếp tục"}</button></div></div>`;
    box.querySelectorAll("[data-info]").forEach((b) => { b.onclick = () => {
      const t = WZ_TYPES.find(([v]) => v === b.dataset.info), out = $("#wz-typeinfo"), open = b.getAttribute("aria-expanded") === "true";
      box.querySelectorAll("[data-info]").forEach((x) => x.setAttribute("aria-expanded", "false"));
      if (open) { out.innerHTML = ""; return; }
      b.setAttribute("aria-expanded", "true");
      out.innerHTML = `<b>${esc(t[1])}</b><p>${esc(t[2])}</p>${t[3] ? `<p class="muted">Vd: ${esc(t[3])}</p>` : ""}`;
    }; });
    box.querySelectorAll("[data-pick]").forEach((b) => { b.onclick = () => { read(); W[b.dataset.pick] = b.dataset.val; if (b.dataset.pick === "type") { W.step = 1; if (W.type === "news" || W.format === "short") W.duration_min = 3; } draw(); }; });
    box.querySelectorAll('[data-w="format"], [data-w="language"], [data-w="tts_engine"]').forEach((e) => { e.onchange = () => { read(); if (e.dataset.w !== "format") W.tts_voice = ""; draw(); }; });
    if ($("#wz-files")) $("#wz-files").onchange = (e) => { read(); W.files = [...e.target.files]; draw(); };
    if ($("#wz-addp")) $("#wz-addp").onclick = () => { read(); W.people.push({ name: "", about: "" }); draw(); };
    $("#wz-back").onclick = () => { read(); W.step = Math.max(0, W.step - 1); draw(); };
    $("#wz-close").onclick = async () => { if (W.step > 1 && !(await sure("Bỏ các câu trả lời vừa nhập và đóng?", "Bỏ và đóng", true, "Trả lời tiếp"))) return; box.remove(); if (!S.channels.length) return; go("home"); };
    $("#wz-full").onclick = () => { read(); wizardDraft = toConfig(); wizardName = W.name.trim(); box.remove(); route = { ...route, sub: "form" }; render(); wizardName = ""; };
    $("#wz-next").onclick = () => { read(); const msg = (need[key] || (() => ""))(); if (msg) { $("#wz-err").textContent = msg; return; } if (key === "review") return finish(); W.step++; draw(); };
    if (key === "sound") loadVoices();
    box.onkeydown = (e) => { if (e.key === "Escape") $("#wz-close").click(); if (e.key === "Enter" && e.target.tagName === "INPUT" && !["file", "checkbox", "radio"].includes(e.target.type) && !e.isComposing) { e.preventDefault(); $("#wz-next").click(); }
      if (e.key === "Tab") {  // keep the keyboard inside the dialog
        const f = [...box.querySelectorAll("button, input, select, textarea, a[href]")].filter((x) => !x.disabled && !x.hidden && x.offsetParent);
        if (f.length && e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f.at(-1).focus(); }
        else if (f.length && !e.shiftKey && document.activeElement === f.at(-1)) { e.preventDefault(); f[0].focus(); }
      } };
    box.querySelector("#wz-body input, #wz-body textarea, #wz-body select, button[data-pick]")?.focus({ preventScroll: true });
  };
  const toConfig = () => {
    const c = { ...D, content_type: W.type || "facts", language: W.language, niche: W.niche.trim(), research: !["story", "book"].includes(W.type) };
    if (W.type === "book") Object.assign(c, { book_episodes: +W.book_episodes || 0, rights_ok: !!W.rights_ok });
    if (W.type === "vietsub") Object.assign(c, { language: S.languages[W.sub_lang] ? W.sub_lang : D.language, sources: W.sources.trim(), source_lang: W.source_lang, sub_lang: W.sub_lang, title_tag: W.title_tag.trim(), crawl_count: +W.crawl_count || 3, crawl_max_minutes: +W.crawl_max_minutes || 20, credit_text: W.credit_text.trim(), rights_ok: !!W.rights_ok, script_review: false, ask_refs: false });
    else Object.assign(c, { format: W.format, duration_min: +W.duration_min || 5, duration_sec: +W.duration_sec || 50, topics: W.topics.trim(), style_prompt: W.style_prompt, look: W.look, transition: W.transition, tts_engine: W.tts_engine, tts_voice: W.tts_voice,
      music_provider: W.music, character_voices: !!W.character_voices, voice_direction: !!W.voice_direction, sfx: !!W.sfx,
      characters: W.people.filter((q) => q.name.trim()).map((q) => `${q.name.trim()}: ${q.about.trim()}`).join("\n") });
    return c;
  };
  const finish = () => act(async () => {
    const r = await api("/api/channels", "POST", { id: null, name: W.name.trim(), config: toConfig() });
    const people = W.type === "story" ? W.people.filter((q) => q.name.trim()) : [];
    box.remove();
    await loadState();
    go("channel", r.id);
    if (people.length && S.ai.writer.ready) { toast("AI đang chốt ngoại hình và giọng cho nhân vật...", 8000); api(`/api/channels/${r.id}/cast/setup`, "POST", { people, portraits: !!W.portraits }).then(() => { if (route.cid === r.id) loadCast(curChannel()); }).catch((e) => toast("Chưa thiết lập được nhân vật: " + e.message, 8000)); }
    if (W.type === "vietsub" && !S.vietsub?.installed) api("/api/system/install/vietsub", "POST").catch(() => {});
    if (W.type === "book") {
      go("channel", r.id, "videos");
      if (W.files.length && W.rights_ok) { const fd = new FormData(); W.files.forEach((f) => fd.append("files", f)); toast("Đang tải sách lên...", 6000); api(`/api/channels/${r.id}/book/upload`, "POST", fd).then(() => { if (route.cid === r.id) render(); }).catch((e) => toast("Chưa tải được sách: " + e.message, 9000)); }
    }
  }, "Đã tạo kênh.");
  draw();
}

// -------------------------------------------------------------- book channel
// Upload -> text -> episode plan -> episodes. The page redraws itself while a background job runs.
let bookTimer = null, bookSig = "";
async function renderBook(el, ch) {
  clearInterval(bookTimer);
  if (!$("#bk-root")) el.innerHTML = `<div id="bk-root"><div class="card"><div class="skeleton" style="height:120px"></div></div></div><div class="card"><h2>Video của kênh</h2>${filterBar()}<div id="vlist"></div></div>`;
  listFilter = { cid: ch.id, status: listFilter.cid === ch.id ? listFilter.status : "" };
  bindFilter();
  drawVideoList();
  const load = async (force = false) => {
    if (route.cid !== ch.id || route.sub !== "videos" || !$("#bk-root")) return clearInterval(bookTimer);
    let d;
    try { d = await api(`/api/channels/${ch.id}/book`); } catch { return; }
    if (route.cid !== ch.id || route.sub !== "videos" || !$("#bk-root")) return clearInterval(bookTimer);  // left the page while waiting
    const running = d.task?.status === "running";
    const sig = JSON.stringify([d.files, d.info, d.plan?.episodes?.length, d.made, d.task?.status, d.task?.log?.length, d.task?.log?.at?.(-1)]);
    if (!force && sig === bookSig) return;
    if (!force && (document.activeElement?.closest?.("#bk-plan") || [...document.querySelectorAll("#bk-plan input, #bk-plan textarea")].some((e) => e.value !== e.defaultValue))) return;  // do not redraw under someone typing
    bookSig = sig;
    drawBook(ch, d, running);
  };
  await load(true);
  bookTimer = setInterval(() => { if (!(window.VF_REMOTE && document.hidden)) load(); }, window.VF_REMOTE ? 5000 : 3000);
}
function drawBook(ch, d, running) {
  const c = ch.config, info = d.info, plan = d.plan, kind = d.task?.title?.startsWith("Lập kế hoạch") ? "plan" : "convert";
  const taskBox = d.task && (running || d.task.status === "error") ? `<div class="bk-task ${d.task.status === "error" ? "bad" : ""}"><div class="row"><span class="badge ${d.task.status === "error" ? "bad" : "run"}">${d.task.status === "error" ? "lỗi" : "đang chạy"}</span><b>${esc(d.task.title)}</b><span></span></div><pre class="log" style="max-height:120px;margin-top:6px">${esc(d.task.log.slice(-6).join("\n"))}</pre></div>` : "";
  const step = (n, title, done, now) => `<div class="bk-step ${done ? "done" : now ? "now" : ""}"><span class="dot">${done ? icon("ok") : n}</span><span>${title}</span></div>`;
  const madeCount = Object.keys(d.made || {}).length, total = plan?.episodes?.length || 0;
  const upload = `<label class="wz-drop ${c.rights_ok ? "" : "off"}" for="bk-files">${icon("upload")}<b>${info ? "Tải thêm trang / file" : "Chọn file sách"}</b><span>.txt · .pdf (có chữ hoặc bản quét) · ảnh chụp từng trang. Chọn được nhiều file; thứ tự theo tên file.</span><input id="bk-files" type="file" multiple accept=".txt,.md,.pdf,image/*" hidden ${c.rights_ok && !running ? "" : "disabled"}></label>`;
  $("#bk-root").innerHTML = `<div class="card"><div class="head"><h2>${plan?.title ? esc(plan.title) + (plan.author ? ` <span class="muted" style="font-weight:400">· ${esc(plan.author)}</span>` : "") : "Chuyển thể sách"}</h2><span class="badge">${total ? `${madeCount}/${total} tập đã làm` : "Chưa có kế hoạch"}</span></div>
      <div class="bk-steps">${step(1, "Tải sách lên", !!d.files.length, !d.files.length)}${step(2, "Chuyển thành chữ", !!info, !!d.files.length && !info)}${step(3, "Lập kế hoạch các tập", !!plan, !!info && !plan)}${step(4, "Làm từng tập", total > 0 && madeCount >= total, !!plan && madeCount < total)}</div>
      ${c.rights_ok ? "" : note('Kênh chưa xác nhận quyền chuyển thể cuốn sách nên chưa tải sách lên được. Tích ô xác nhận ở <a href="#/c/' + ch.id + '/settings">Thiết lập kênh</a>, mục Nguồn nội dung.', "warn")}
      ${plan?.logline ? `<p style="margin:10px 0 0">${esc(plan.logline)}</p>` : ""}
      ${taskBox && kind === "convert" ? taskBox : ""}
      ${info ? `<div class="kpis" style="margin-top:12px"><div class="kpi"><div class="n">${nf(info.words)}</div><div class="l">từ</div></div><div class="kpi"><div class="n">${info.files}</div><div class="l">file${info.pages ? ` · ${info.pages} trang` : ""}</div></div>${info.ocr_pages ? `<div class="kpi"><div class="n">${info.ocr_pages}</div><div class="l">trang AI đọc từ ảnh</div></div>` : ""}<div class="kpi"><div class="n">${info.blocks}</div><div class="l">đoạn</div></div></div>
        <details style="margin-top:10px"><summary class="muted">File đã tải lên (${d.files.length}) · thêm trang hoặc thay sách khác</summary><div class="muted" style="margin:6px 0">${d.files.map((f) => `· ${esc(f.name)} (${f.kb} KB)`).join("<br>")}</div>${upload}<div class="row" style="margin-top:8px"><a class="btn small fit" href="/api/channels/${ch.id}/book/text" target="_blank">Xem chữ đã chuyển</a><button class="btn small fit" id="bk-reconvert" ${running ? "disabled" : ""}>Chuyển đổi lại</button><label class="check fit"><input type="checkbox" id="bk-replace"> File tải lên lần tới thay hẳn sách cũ</label><span></span></div></details>`
        : `<div style="margin-top:12px">${upload}</div>`}
    </div>
    ${info ? `<div class="card" id="bk-plan"><div class="head"><h2>Kế hoạch chuyển thể</h2><span class="muted">${plan ? `${total} tập · ${plan.cast?.length || 0} nhân vật` : ""}</span></div>
      ${taskBox && kind === "plan" ? taskBox : ""}
      ${plan ? `<div class="muted">${esc(plan.setting || "")} Sửa tiêu đề và nội dung từng tập nếu muốn rồi bấm Lưu; mỗi tập khi làm sẽ bám theo đúng phần sách của nó.</div>
        <div class="bk-eps">${plan.episodes.map((e, i) => { const m = d.made?.[i + 1]; const [lbl, cls] = m ? STATUS[m.status] || [m.status, ""] : ["chưa làm", ""]; return `<div class="bk-ep"><div class="bk-ep-n">${i + 1}</div><div class="bk-ep-main"><div class="row" style="align-items:center"><input data-ep="${i}" data-k="title" value="${esc(e.title)}" aria-label="Tiêu đề tập ${i + 1}"><span class="badge ${cls} fit">${lbl}</span>${m ? `<button class="btn small fit" data-open="${m.id}">Mở</button>` : ""}</div>
          <textarea data-ep="${i}" data-k="summary" rows="2" aria-label="Diễn biến tập ${i + 1}">${esc(e.summary)}</textarea><div class="muted bk-ep-end"><b>Kết tập:</b> ${esc(e.ending)}</div></div></div>`; }).join("")}</div>
        <div class="row" style="margin-top:12px"><button class="btn primary fit" id="bk-next" ${madeCount >= total || running ? "disabled" : ""}>${madeCount >= total ? "Đã làm hết các tập" : `Làm tập tiếp theo (tập ${nextEp(d, total)})`}</button>
          <span class="fit" style="display:flex;gap:6px;align-items:center"><label for="bk-n" style="margin:0;white-space:nowrap">Số tập:</label><input id="bk-n" type="number" min="1" max="20" value="1" style="width:72px"></span>
          <button class="btn fit" id="bk-save">Lưu chỉnh sửa</button><button class="btn fit" id="bk-replan" ${running ? "disabled" : ""}>Lập lại kế hoạch</button><span></span></div>`
        : `<div class="muted">AI đọc cả cuốn sách, chốt nhân vật và chia thành các tập: mỗi tập lấy từ phần nào của sách, giữ gì, lược gì, kết ở đâu. Bạn xem và sửa được trước khi làm video.</div>
        <div class="row" style="margin-top:10px"><button class="btn primary fit" id="bk-makeplan" ${running ? "disabled" : ""}>Lập kế hoạch chuyển thể</button><span class="fit" style="display:flex;gap:6px;align-items:center"><label for="bk-eps" style="margin:0;white-space:nowrap">Số tập (0 = AI tự quyết):</label><input id="bk-eps" type="number" min="0" max="200" value="${c.book_episodes || 0}" style="width:80px"></span><span></span></div>`}
    </div>` : ""}`;
  const again = () => { bookSig = ""; renderBook($("#view"), ch); };
  if ($("#bk-files")) $("#bk-files").onchange = (e) => act(async () => { const fd = new FormData(); [...e.target.files].forEach((f) => fd.append("files", f)); if ($("#bk-replace")?.checked) fd.append("replace", "1"); await api(`/api/channels/${ch.id}/book/upload`, "POST", fd); again(); }, "Đã tải lên. Đang chuyển thành chữ...");
  if ($("#bk-reconvert")) $("#bk-reconvert").onclick = () => act(async () => { await api(`/api/channels/${ch.id}/book/convert`, "POST"); again(); }, "Đang chuyển đổi lại.");
  const makePlan = (n) => act(async () => { await api(`/api/channels/${ch.id}/book/plan`, "POST", { episodes: n }); again(); }, "AI đang đọc sách và chia tập. Có thể mất vài phút.");
  if ($("#bk-makeplan")) $("#bk-makeplan").onclick = () => makePlan(+$("#bk-eps").value || 0);
  if ($("#bk-replan")) $("#bk-replan").onclick = async () => { if (await sure("Lập lại kế hoạch sẽ thay các tập hiện tại (video đã làm vẫn giữ, nhưng số tập có thể lệch). Tiếp tục?", "Lập lại kế hoạch", true)) makePlan(plan.episodes.length); };
  const edits = () => plan.episodes.map((_, i) => Object.fromEntries([...document.querySelectorAll(`[data-ep="${i}"]`)].map((x) => [x.dataset.k, x.value])));
  if ($("#bk-save")) $("#bk-save").onclick = () => act(async () => { await api(`/api/channels/${ch.id}/book/plan`, "PUT", { episodes: edits() }); again(); }, "Đã lưu kế hoạch.");
  if ($("#bk-next")) $("#bk-next").onclick = () => act(async () => { await api(`/api/channels/${ch.id}/book/plan`, "PUT", { episodes: edits() }); await api("/api/videos", "POST", { channel_id: ch.id, topics: [], notes: "", auto: Math.max(1, Math.min(20, +$("#bk-n").value || 1)) }); await pollVideos(); again(); }, "Đã đưa vào hàng đợi.");
  $("#bk-root").onclick = (e) => { if (e.target.dataset.open) openDetail(+e.target.dataset.open); };
}
const nextEp = (d, total) => { for (let i = 1; i <= total; i++) if (!d.made?.[i]) return i; return total; };

// ----------------------------------------------------------- Short ending (app/outro.py)
// The few seconds after every YouTube Short asking to subscribe, in the channel's own look: Google Flow makes the clip
// from the channel's art, the channel's voice says its line over it; each step waits for the owner's approval.
async function renderOutro(el, ch) {
  const o = await api(`/api/channels/${ch.id}/outro`).catch((e) => ({ error: e.message }));
  if (o.error) { el.innerHTML = `<div class="card">${note(esc(o.error), "warn")}</div>`; return; }
  const st = o.state || {}, clip = st.clip || {}, end = st.outro || {};
  const verdict = (s) => s.ok === true ? '<span class="badge ok">Đã duyệt</span>' : s.ok === false ? '<span class="badge warn">Không duyệt</span>' : s.at ? '<span class="badge">Chờ bạn duyệt</span>' : "";
  const vid = (k) => o.files[k] ? `<video src="${o.files[k]}" controls playsinline preload="metadata" style="width:100%;max-width:${/wide/.test(k) ? 480 : 300}px;aspect-ratio:${/wide/.test(k) ? "16/9" : "9/16"};background:#000;border-radius:10px"></video>` : '<div class="muted">Chưa có.</div>';
  el.innerHTML = `<div class="card"><div class="head"><h2>Đoạn kết mời đăng ký</h2>${o.ready ? '<span class="badge ok">Đang nối vào cuối mỗi video và Shorts</span>' : '<span class="badge">Chưa dùng</span>'}</div>
      <p class="muted">Vài giây cuối mỗi video (bản ngang) và mỗi Shorts (bản dọc) mời người xem đăng ký kênh, trên YouTube và Facebook: Google Flow làm clip theo hình của kênh${o.style ? ` (theo ${esc(o.style)})` : ""} (dấu ✦ của Flow được xoá), giọng của kênh đọc câu mời. Chỉ dùng khi bạn đã duyệt cả clip và đoạn kết. Shorts dài quá 3 phút hoặc Reels quá 90 giây sau khi nối thì đăng như cũ.</p>
      ${o.busy ? note(`Đang ${esc(o.busy)}… (trang tự cập nhật)`, "info") : ""}
      <label class="check"><input type="checkbox" id="oc-on" ${o.on ? "checked" : ""}> Nối đoạn kết vào video và Shorts của kênh (khi đã duyệt)</label>
      <label for="oc-line" style="margin-top:10px">Câu giọng đọc nói</label>
      <div class="row"><input id="oc-line" value="${esc(o.own_line)}" placeholder="${esc(o.line)}"><button class="btn fit" id="oc-line-save">Lưu câu</button></div></div>
    <div class="two">
      <div class="card"><div class="head"><h2>1. Clip (Google Flow)</h2>${verdict(clip)}</div>${vid("clip.mp4")}
        ${clip.error ? note(esc(clip.error), "warn") : ""}${clip.price ? `<div class="muted">Flow tính ${clip.price} credit.</div>` : ""}
        <div class="row" style="margin-top:10px">${o.files["clip.mp4"] ? '<button class="btn primary fit" data-ok="clip">Duyệt clip</button><button class="btn fit" data-no="clip">Không duyệt</button>' : ""}
          <button class="btn fit" id="oc-clip" ${o.busy ? "disabled" : ""}>${o.files["clip.mp4"] ? "Làm lại clip" : "Làm clip"} (~${o.credits} credit, ${o.secs} giây)</button></div></div>
      <div class="card"><div class="head"><h2>2. Đoạn kết (clip + giọng đọc)</h2>${verdict(end)}</div>${vid("outro.mp4")}${o.files["outro_wide.mp4"] ? `<p class="muted" style="margin:8px 0 4px">Bản ngang (cuối video dài):</p>${vid("outro_wide.mp4")}` : ""}
        ${end.error ? note(esc(end.error), "warn") : ""}
        <div class="row" style="margin-top:10px">${o.files["outro.mp4"] ? '<button class="btn primary fit" data-ok="outro">Duyệt đoạn kết</button><button class="btn fit" data-no="outro">Không duyệt</button>' : ""}
          <button class="btn fit" id="oc-build" ${o.busy || !o.files["clip.mp4"] ? "disabled" : ""}>Dựng lại đoạn kết</button>
          <button class="btn fit" id="oc-logo" ${o.busy ? "disabled" : ""} title="Logo và tên kênh hiện ra trên nền mờ, kèm nhạc (kênh có nhân vật dẫn: nhân vật cảm ơn người xem). Không tốn GPU hay credit.">Dựng đoạn kết logo</button></div></div></div>`;
  const go = (what, body) => act(async () => { await api(`/api/channels/${ch.id}/outro/${what}`, "POST", body); renderOutro(el, ch); });
  $("#oc-on").onchange = (e) => go("switch", { on: e.target.checked });
  $("#oc-line-save").onclick = () => go("line", { text: $("#oc-line").value });
  $("#oc-clip").onclick = async () => { if (await sure(`Google Flow sẽ làm một clip ${o.secs} giây, tốn khoảng ${o.credits} credit (tối đa ${Math.ceil(o.credits * 1.2)}). Làm không?`, "Làm clip")) go("clip"); };
  $("#oc-build").onclick = () => go("build");
  $("#oc-logo").onclick = () => go("logo");
  el.querySelectorAll("[data-ok]").forEach((b) => { b.onclick = () => go("ok", { step: b.dataset.ok, ok: true }); });
  el.querySelectorAll("[data-no]").forEach((b) => { b.onclick = () => go("ok", { step: b.dataset.no, ok: false }); });
  if (o.busy) setTimeout(() => { if (route.page === "channel" && route.sub === "outro" && route.cid === ch.id) renderOutro(el, ch); }, 5000);
}

// The channel's YouTube phone verification: YouTube's own answer (long videos and own thumbnails need it), and the
// owner's note of which phone number did it, so it is remembered (2026-12-16).
function verifyRow(ch, y) {
  const st = y.long_uploads || "", note = ch.config.yt_verify_note || "";
  const state = st === "allowed" ? '<b class="ov-m-v" style="color:var(--ok,#2a2)">Đã xác minh</b>'
    : st ? '<b class="ov-m-v" style="color:var(--warn,#d80)">Chưa xác minh</b>' : '<b class="ov-m-v muted">Chưa rõ</b>';
  const go = st && st !== "allowed" ? ' <a href="https://www.youtube.com/verify" target="_blank" rel="noopener" class="muted">xác minh</a>' : "";
  return `<div class="ov-m"><span class="ov-m-ic" aria-hidden="true">${icon("ok")}</span><span class="ov-m-l">Xác minh SĐT</span>${state}</div>`
    + `<div class="ov-m" style="flex-wrap:wrap"><span class="ov-m-ic" aria-hidden="true">${icon("pencil")}</span><span class="ov-m-l">Ghi chú xác minh</span>`
    + `<span class="ov-m-v" style="display:flex;gap:6px;align-items:center;flex:1;justify-content:flex-end">${go}<input id="yt-vnote" value="${esc(note)}" placeholder="vd: SĐT 09xx… của anh A, 16/12" aria-label="Ghi chú xác minh YouTube" style="max-width:260px"><button class="btn small" type="button" onclick="saveVerifyNote(${ch.id})">Lưu</button></span></div>`
    + `<div class="ov-m" style="flex-wrap:wrap"><span class="ov-m-ic" aria-hidden="true">${OVI.user}</span><span class="ov-m-l">Email đăng ký kênh</span>`
    + `<span class="ov-m-v" style="display:flex;gap:6px;align-items:center;flex:1;justify-content:flex-end"><input id="yt-vmail" type="email" value="${esc(ch.config.yt_account_email || "")}" placeholder="vd: tenkenh@gmail.com" aria-label="Email Google sở hữu kênh YouTube" style="max-width:260px"><button class="btn small" type="button" onclick="saveVerifyMail(${ch.id})">Lưu</button></span></div>`;
}
function saveVerifyMail(cid) {
  act(async () => {
    await api(`/api/channels/${cid}/yt_verify_note`, "POST", { email: $("#yt-vmail").value });
    const c = S.channels.find((x) => x.id === cid); if (c) c.config.yt_account_email = $("#yt-vmail").value.trim();
  }, "Đã lưu email của kênh.");
}
function saveVerifyNote(cid) {
  act(async () => {
    await api(`/api/channels/${cid}/yt_verify_note`, "POST", { note: $("#yt-vnote").value });
    const c = S.channels.find((x) => x.id === cid); if (c) c.config.yt_verify_note = $("#yt-vnote").value.trim();
  }, "Đã lưu ghi chú xác minh.");
}

// ----------------------------------------------------------- Vietsub channel
// The crawl card's choice: in order (default), the newest first, or one "#" group (a series, or a creator).
async function vsGroups(ch) {
  let r = await api(`/api/channels/${ch.id}/crawl/groups`).catch(() => null);
  const box = $("#vs-pickbox"), inp = $("#vs-pick");
  if (!box || !inp || !r || r.groups.length < 2) return;
  const key = `vs-pick-${ch.id}`;
  const n = (x) => Number(x || 0).toLocaleString("vi-VN");
  let opts = [];
  const fill = () => { opts = [{ v: "", name: r.series ? "Theo thứ tự trong danh sách" : "Lần lượt từng nguồn" }, { v: "newest", name: r.series ? "Bộ mới đăng nhất trên Douyin" : "Video mới đăng nhất trước" },
    ...r.groups.map((g) => ({ v: String(g.i), g }))]; };
  fill();
  const spent = (o) => !!(o.g && o.g.total && o.g.done >= o.g.total);   // every listed episode made: nothing left to take
  const usable = (v) => opts.some((o) => o.v === v && !spent(o));
  if (!usable(inp.value)) inp.value = usable(localStorage.getItem(key)) ? localStorage.getItem(key) : "";
  const card = (o) => {
    const g = o.g, on = inp.value === o.v, left = spent(o);
    const pic = g ? (g.thumb ? `<img src="${g.thumb}" alt="" loading="lazy" style="width:96px;height:54px;object-fit:cover;border-radius:6px;flex:none">` : '<div style="width:96px;height:54px;border-radius:6px;background:var(--line,#333);flex:none;display:grid;place-items:center" class="muted">chưa có</div>') : "";
    const nums = g ? (g.posted ? `▶ ${n(g.views)} lượt xem · 👍 ${n(g.likes)} · 💬 ${n(g.comments)} · ${g.posted} video đã đăng` : "Chưa đăng video nào từ đây") : "";
    const done = left ? `<small style="display:block">Đã làm hết ${g.done}/${g.total} ${r.series ? "tập" : "video"} có trong nguồn: thêm link mới ở Nguồn nội dung để làm tiếp.</small>` : "";
    // a series: its episodes go into their own YouTube playlist (the whole channel's choice wins when it is on)
    const ser = g ? `<label class="muted" style="display:flex;gap:6px;align-items:center;margin:-2px 0 12px 6px;font-size:.92em;cursor:pointer"><input type="checkbox" class="vs-ser" data-i="${g.i}" ${g.series ? "checked" : ""} ${r.series ? "disabled" : ""} style="width:auto;margin:0">Phim bộ: đăng YouTube vào danh sách phát riêng${g.series && g.playlist ? ` «${esc(g.playlist)}»` : ""}${r.series ? " (cả kênh đang là phim bộ, đổi trong Cài đặt kênh)" : ""}</label>` : "";
    return `<button type="button" class="vs-card" data-v="${o.v}" aria-pressed="${on}" ${left ? 'disabled aria-disabled="true"' : ""} style="opacity:${left ? 0.5 : 1};display:flex;gap:10px;align-items:center;width:100%;text-align:left;padding:8px;margin:0 0 6px;border-radius:10px;border:2px solid ${on ? "var(--accent,#e33)" : "var(--line,#333)"};background:transparent;color:inherit;cursor:pointer">
      ${pic}<span style="min-width:0"><b style="display:block">${esc(g ? g.name : o.name)}${g && g.total && !left ? ` <span class="muted">(đã làm ${g.done}/${g.total})</span>` : ""}</b>${g && g.note ? `<small style="display:block">${esc(g.note)}</small>` : ""}${g && g.names && g.names.length ? `<small style="display:block;color:var(--accent2,#7cc)">${g.names.map((x) => `${esc(x.zh)} = ${esc(x.hanviet)}${x.meaning ? ` (${esc(x.meaning)})` : ""}`).join(" · ")}</small>` : ""}${nums ? `<small class="muted">${nums}</small>` : ""}${done}</span></button>${ser}`;
  };
  const draw = () => { box.innerHTML = `<label style="margin:0 0 6px">${r.series ? "Lấy bộ nào:" : "Lấy từ nguồn nào:"}</label>` + opts.map(card).join(""); };
  box.onclick = (e) => { const b = e.target.closest(".vs-card"); if (!b || b.disabled) return; inp.value = b.dataset.v; localStorage.setItem(key, inp.value); draw(); };
  box.onchange = async (e) => {
    const c = e.target.closest(".vs-ser"); if (!c) return;
    c.disabled = true;
    const got = await api(`/api/channels/${ch.id}/crawl/series`, "POST", { i: Number(c.dataset.i), on: c.checked }).catch((err) => { toast(err.message || String(err)); return null; });
    if (got) { r = got; fill(); }
    draw();
  };
  draw();
  box.hidden = false;
  // Chinese names being said in Vietnamese in the background: look again a few times, then keep what came
  for (let k = 0; k < 4 && r.names_pending; k++) {
    await new Promise((ok) => setTimeout(ok, 8000));
    if (!document.body.contains(box)) return;
    const again = await api(`/api/channels/${ch.id}/crawl/groups`).catch(() => null);
    if (!again) return;
    r = again; fill(); draw();
  }
}
function renderVietsub(el, ch) {
  const c = ch.config, srcs = (c.sources || "").split("\n").map((x) => x.trim()).filter(Boolean);
  const tgt = S.vietsub?.targets?.[c.sub_lang || c.language] || langLabel(c.language);
  el.innerHTML = `<div class="card"><div class="head"><h2>Lấy video để làm phụ đề</h2><span class="badge">Dịch sang ${esc(tgt)}</span></div>
      ${S.vietsub?.installed ? "" : note('Chưa cài <b>bộ tải video và nhận dạng lời nói</b>. <button class="btn small" id="vs-install">Cài ngay</button> rồi theo dõi ở trang <a href="#/system">Hệ thống</a>.', "warn")}
      ${c.rights_ok ? "" : note('Kênh chưa xác nhận quyền đăng lại nội dung nguồn nên chưa lấy video được. Tích ô xác nhận ở <a href="#/c/' + ch.id + '/settings">Thiết lập kênh</a>, mục Nguồn nội dung.', "warn")}
      <div class="muted">Nguồn đang theo dõi (${srcs.length}): ${srcs.length ? srcs.map((u) => `<br>· ${esc(u)}`).join("") : 'chưa có - thêm ở <a href="#/c/' + ch.id + '/settings">Thiết lập kênh</a>'}</div>
      <input type="hidden" id="vs-pick" value=""><div id="vs-pickbox" hidden style="margin-top:12px"></div>
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="vs-crawl" ${srcs.length && c.rights_ok ? "" : "disabled"}>Quét nguồn, lấy video mới</button>
        <span class="fit" style="display:flex;gap:6px;align-items:center"><label for="vs-n" style="margin:0;white-space:nowrap">Số video:</label><input id="vs-n" type="number" min="1" max="20" value="${c.crawl_count || 3}" style="width:72px"></span><span class="muted" id="vs-msg"></span></div>
      <label for="vs-links" style="margin-top:12px">Hoặc dán link video cụ thể (mỗi dòng một video)</label>
      <textarea id="vs-links" rows="3" placeholder="https://rutube.ru/video/...&#10;https://www.bilibili.com/video/BV..."></textarea>
      <div class="row" style="margin-top:8px"><button class="btn fit" id="vs-add" ${c.rights_ok ? "" : "disabled"}>Làm phụ đề cho các link này</button><span></span></div>
      <div class="muted" style="margin-top:8px">Mỗi video: tải về → nhận dạng lời nói (${esc(S.vietsub?.langs?.[c.source_lang || ""] || "tự nhận dạng")}) → AI dịch sang ${esc(tgt)} → gắn phụ đề và dòng nguồn → chờ bạn duyệt rồi mới đăng. Link video gốc luôn nằm trong mô tả.</div></div>
    ${chVideosCard(ch)}`;
  listFilter = { cid: ch.id, status: listFilter.cid === ch.id ? listFilter.status : "" };
  bindFilter(); chVideosTabs(ch);
  if ($("#vs-install")) $("#vs-install").onclick = () => act(async () => { await api("/api/system/install/vietsub", "POST"); }, "Đang cài. Xem tiến độ ở trang Hệ thống.");
  vsGroups(ch);
  $("#vs-crawl").onclick = () => act(async () => {
    $("#vs-msg").textContent = "Đang xem các nguồn...";
    const pick = $("#vs-pick")?.value || "";
    const r = await api(`/api/channels/${ch.id}/crawl`, "POST", { limit: +$("#vs-n").value || 3, pick });
    if (!$("#vs-msg")) return;  // left the page while the sources were being read
    $("#vs-msg").textContent = r.added.length ? `Đã lấy ${r.added.length} video mới.` : (r.done_pick ? (c.crawl_series ? "Lựa chọn này đã làm hết tập." : "Lựa chọn này đã làm hết video.") : "Không có video mới ở các nguồn.") + (r.skipped_long ? ` (${r.skipped_long} video bị bỏ qua vì quá dài)` : "") + (r.skipped_off?.length ? ` (${r.skipped_off.length} video không đúng chủ đề, đã bỏ)` : "");
    if (r.skipped_off?.length) toast("Bỏ vì không đúng chủ đề: " + r.skipped_off.slice(0, 3).join(" · "), 12000);
    vsGroups(ch);
    if (r.errors.length) toast("Có nguồn không đọc được: " + r.errors[0], 9000);
    await pollVideos();
  });
  $("#vs-add").onclick = () => act(async () => {
    const topics = $("#vs-links").value.split("\n").map((t) => t.trim()).filter((t) => /^https?:\/\//.test(t));
    if (!topics.length) throw new Error("Hãy dán ít nhất một link video (bắt đầu bằng http).");
    await api("/api/videos", "POST", { channel_id: ch.id, topics, notes: "", auto: 0 });
    if ($("#vs-links")) $("#vs-links").value = "";
    await pollVideos();
  }, "Đã đưa vào hàng đợi.");
  drawVideoList();
  window.VFLegacyPlus?.injectSourceRecommender?.(el, ch);
}

// ------------------------------------------------------- Audio-story channel
// The approve button says where it posts: YouTube, the channel's Facebook Page too when it posts there (jobs.publish)
function pubLabel(ch, v) {
  const box = (k) => document.getElementById(k);   // the ticks next to the button, once drawn
  const yt = !!ch?.yt_connected && (box("d-to-yt") ? box("d-to-yt").checked : true);
  const fb = !!ch?.fb?.connected && !v?.meta?.fb?.video_id && (box("d-to-fb") ? box("d-to-fb").checked : ch.config?.fb_publish !== false);
  return "Duyệt & đăng " + (yt && fb ? "YouTube + Facebook" : fb ? "Facebook" : "YouTube");
}

function renderAudioStory(el, ch) {
  const c = ch.config, srcs = (c.sources || "").split("\n").map((x) => x.trim()).filter((x) => /^https?:\/\//.test(x));
  const pages = (c.sources || "").split("\n").map((x) => x.trim()).filter((x) => x.startsWith("#"));
  // the stories listed in the channel's sources (one "#" group a creator): the next ones not made yet, sound only
  const crawl = srcs.length ? `<div class="card"><div class="head"><h2>Lấy truyện từ nguồn</h2><span class="badge">Chỉ tải tiếng (mp3)</span></div>
      <div class="muted">${pages.length ? pages.map((p) => esc(p.replace(/^#\s*/, ""))).join("<br>") + "<br>" : ""}${srcs.length} link truyện trong <a href="#/c/${ch.id}/settings">Nguồn nội dung</a>: app lấy lần lượt những truyện chưa làm (không bao giờ làm trùng). Douyin không cho xem cả trang, nên truyện mới của trang thì dán link vào Nguồn nội dung.</div>
      <input type="hidden" id="vs-pick" value=""><div id="vs-pickbox" hidden style="margin-top:12px"></div>
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="as-crawl">Lấy truyện tiếp theo</button>
        <span class="fit" style="display:flex;gap:6px;align-items:center"><label for="as-n" style="margin:0;white-space:nowrap">Số truyện:</label><input id="as-n" type="number" min="1" max="20" value="${c.crawl_count || 1}" style="width:72px"></span><span class="muted" id="as-cmsg"></span></div></div>` : "";
  el.innerHTML = crawl + `<div class="card"><div class="head"><h2>Thêm truyện mới</h2><span class="badge">${c.auto_publish ? "Tự đăng công khai + Short" : "Chờ bạn duyệt rồi mới đăng"}</span></div>
      <label for="as-file">File âm thanh của truyện (mp3, m4a, wav)</label>
      <input id="as-file" type="file" accept="audio/*,.mp3,.m4a,.wav">
      <label for="as-path" style="margin-top:8px">Hoặc đường dẫn file trên máy này</label>
      <input id="as-path" placeholder="D:\\VF\\files\\truyen.mp3">
      <label for="as-url" style="margin-top:8px">Link bài gốc (Douyin...): chỉ cần link là đủ, app tự tải tiếng của truyện; có file thì chọn ở trên</label>
      <input id="as-url" placeholder="https://www.douyin.com/...">
      <label for="as-cap" style="margin-top:8px">Chú thích của bài gốc (không bắt buộc, để AI đặt tiêu đề theo ý đó)</label>
      <textarea id="as-cap" rows="2" placeholder="Dán chú thích / tiêu đề của video gốc nếu có"></textarea>
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="as-go">Làm video</button><span class="muted" id="as-msg"></span></div>
      <div class="muted" style="margin-top:8px">Mỗi truyện: Whisper nghe file → AI dịch cả truyện sang ${esc(langLabel(c.language))}, đặt tiêu đề, mô tả → Flow vẽ nền riêng cho truyện (miễn phí) → ElevenLabs đọc → dựng video (tuyết rơi, ánh đèn, chữ từng câu) → ${c.auto_publish ? "đăng YouTube công khai và cắt Short 60 giây đoạn hay nhất" : "chờ bạn duyệt"}.</div></div>
    ${chVideosCard(ch)}`;
  listFilter = { cid: ch.id, status: listFilter.cid === ch.id ? listFilter.status : "" };
  bindFilter(); chVideosTabs(ch);
  $("#as-go").onclick = () => act(async () => {
    const fd = new FormData(), f = $("#as-file").files[0], path = $("#as-path").value.trim();
    if (!f && !path && !$("#as-url").value.trim()) throw new Error("Dán link bài gốc (app tự tải tiếng), hoặc chọn file mp3 của truyện.");
    if (f) fd.append("file", f); else fd.append("path", path);
    fd.append("url", $("#as-url").value.trim()); fd.append("caption", $("#as-cap").value.trim());
    $("#as-msg").textContent = f ? "Đang tải file lên..." : "";
    await api(`/api/channels/${ch.id}/audiostory`, "POST", fd);
    ["#as-file", "#as-path", "#as-url", "#as-cap"].forEach((k) => { if ($(k)) $(k).value = ""; });
    if ($("#as-msg")) $("#as-msg").textContent = "";
    await pollVideos();
  }, "Đã đưa vào hàng đợi.");
  if ($("#as-crawl")) {
    vsGroups(ch);
    $("#as-crawl").onclick = () => act(async () => {
      $("#as-cmsg").textContent = "Đang xem các link truyện...";
      const r = await api(`/api/channels/${ch.id}/crawl`, "POST", { limit: +$("#as-n").value || 1, pick: $("#vs-pick")?.value || "" });
      if (!$("#as-cmsg")) return;
      $("#as-cmsg").textContent = r.added.length ? `Đã lấy ${r.added.length} truyện mới.` : "Đã làm hết các truyện có trong nguồn: thêm link truyện mới ở Nguồn nội dung.";
      if (r.errors.length) toast("Có link không đọc được: " + r.errors[0], 9000);
      await pollVideos();
    });
  }
  drawVideoList();
  window.VFLegacyPlus?.injectSourceRecommender?.(el, ch);
}

// -------------------------------------------------------------------- videos
function renderVideos(el, ch) {
  const opts = `<option value="${ch.id}">${esc(ch.name)}</option>`;
  const story = ch.config.content_type === "story";
  const pillars = (ch.config.topics || "").split("\n").map((t) => t.trim()).filter(Boolean);
  const topicPh = (pillars.length
    ? `Để trống: AI tự ${story ? "nghĩ một tập mới" : "chọn một chủ đề"} trong các tuyến của kênh (${pillars.slice(0, 4).join(", ")}${pillars.length > 4 ? "..." : ""}).`
    : `Để trống: AI tự ${story ? "nghĩ một tập mới" : "chọn chủ đề"} theo phần "Kênh nói về gì"${ch.config.niche ? " (" + ch.config.niche + ")" : ""}. Thêm các tuyến chủ đề trong Thiết lập kênh để AI chọn sát hơn.`)
    + `\nHoặc tự gõ chủ đề, mỗi dòng một video. Vd: ${story ? "Mẹ chồng giấu tiền chợ và cái kết" : "Vì sao người Nhật sống thọ nhất thế giới?"}`;
  if (ch.config.content_type === "vietsub") return renderVietsub(el, ch);
  if (ch.config.content_type === "audiostory") return renderAudioStory(el, ch);
  if (ch.config.content_type === "book") return renderBook(el, ch);
  el.innerHTML = `
    <dialog id="nv-dlg" class="fl-drawer nv-dlg" aria-label="Tạo video mới"><div class="fl-wide"><header><h2>Tạo video mới · ${esc(ch.name)}</h2><button type="button" class="btn icon-only" id="nv-x" aria-label="Đóng">×</button></header><div class="fl-body nv-body">
    <div>
      <div class="nv-spec" aria-label="Video được tạo theo thiết lập của kênh">
        ${nvSpec(ch)}
        <a class="nv-edit" href="${hashOf("channel", ch.id, "settings")}">Thiết lập khác của kênh</a>
        ${pillars.length ? `<div class="nv-pillars"><span class="eyebrow">Tuyến chủ đề</span>${pillars.map((p) => `<span class="nv-pillar" title="${esc(p)}">${esc(p.split(":")[0])}</span>`).join("")}</div>` : ""}
      </div>
      <section class="nv-dir" id="nv-dir" aria-label="Đạo diễn đề xuất chủ đề" aria-live="polite"></section>
      <select id="nv-ch" hidden>${opts}</select>
      <div class="nv-form">
        <label for="nv-title">Tiêu đề <span class="muted">(không bắt buộc · để trống thì AI đặt)</span></label>
        <input id="nv-title" maxlength="100" placeholder="${story ? "Vd: Mẹ chồng giấu tiền chợ và cái kết" : "Vd: Vì sao giá vàng tăng mạnh năm nay"}" autocomplete="off">
        <label for="nv-topics">Chủ đề cho người viết kịch bản <span class="muted">(mỗi dòng một video)</span></label>
        <textarea id="nv-topics" rows="6" placeholder="${esc(topicPh)}"></textarea>
        <label for="nv-notes">Ghi chú thêm cho lần này <span class="muted">(không bắt buộc)</span></label>
        <input id="nv-notes" placeholder="${story ? "Vd: tập này xoay quanh chuyện chuẩn bị mâm cỗ Tết" : "Vd: tập trung vào số liệu năm nay, tránh nói về giá cả"}">
        <div class="nv-go-row">
          <span class="nv-count"><label for="nv-auto">Số video</label><input id="nv-auto" type="number" min="1" max="20" value="1"></span>
          <span class="muted" id="nv-hint" aria-live="polite"></span>
          <button class="btn primary nv-go" type="button" id="nv-go">Tạo video</button>
        </div>
      </div>
    </div></div></div></dialog>
    ${chVideosCard(ch)}`;
  bindFilter(); chVideosTabs(ch);
  const nvd = $("#nv-dlg"); $("#nv-x").onclick = () => nvd.close();
  // The director's proposal: how the earlier videos did and 3-5 topics, loaded as the dialog opens (one AI call,
  // kept a few hours on the server). A proposal clicked goes into the topics; its "why" goes to the writer.
  const nvWhy = {};   // topic line -> why the director proposed it
  let nvAdvice = "";
  const drawDirector = (d) => {
    const box = $("#nv-dir"); if (!box || !box.isConnected) return;
    if (d.error) { box.innerHTML = `<p class="muted">${esc(d.error)}</p>`; return; }
    nvAdvice = [d.assessment, ...(d.keep || []).map((x) => "Giữ: " + x), ...(d.change || []).map((x) => "Đổi: " + x)].filter(Boolean).join(" ");
    const lines = $("#nv-topics").value.split("\n").map((t) => t.trim());
    box.innerHTML = `<div class="nv-dir-head"><span class="eyebrow">Đạo diễn xem các video trước</span><button type="button" class="btn small" id="nv-dir-again">Đề xuất lại</button></div>
      ${d.assessment ? `<p class="nv-dir-say">${esc(d.assessment)}</p>` : ""}
      ${(d.keep || []).length || (d.change || []).length ? `<div class="nv-dir-kc">${(d.keep || []).length ? `<div><b>Nên giữ</b><ul>${d.keep.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}${(d.change || []).length ? `<div><b>Nên đổi</b><ul>${d.change.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}</div>` : ""}
      <div class="nv-props">${(d.proposals || []).map((p, i) => `<button type="button" class="nv-prop" data-p="${i}" aria-pressed="${lines.includes(p.topic)}"><b>${esc(p.title || p.topic)}</b><span>${esc(p.topic)}</span><span class="muted">Vì sao: ${esc(p.why)}</span></button>`).join("")}</div>
      <p class="muted nv-dir-foot">Bấm một đề xuất để đưa vào ô chủ đề (sửa lại tuỳ ý). Dựa trên ${d.based_on || 0} video đã đăng${d.analytics ? ", có số liệu YouTube Analytics" : `; chưa có số liệu YouTube Analytics${d.analytics_note ? " (" + esc(d.analytics_note) + ")" : ""}`}.</p>`;
    $("#nv-dir-again").onclick = () => loadDirector(true);
    box.querySelector(".nv-props").onclick = (e) => {
      const b = e.target.closest(".nv-prop"); if (!b) return;
      const p = d.proposals[+b.dataset.p], ta = $("#nv-topics");
      const rows = ta.value.split("\n").map((t) => t.trim()).filter(Boolean);
      if (rows.includes(p.topic)) { ta.value = rows.filter((t) => t !== p.topic).join("\n"); delete nvWhy[p.topic]; b.setAttribute("aria-pressed", "false"); if ($("#nv-title").value === p.title) $("#nv-title").value = ""; }
      else { ta.value = [...rows, p.topic].join("\n"); nvWhy[p.topic] = p.why; b.setAttribute("aria-pressed", "true"); if (!rows.length && !$("#nv-title").value.trim()) $("#nv-title").value = p.title || ""; }
      syncCount();
    };
  };
  const loadDirector = async (fresh = false) => {
    const box = $("#nv-dir"); if (!box) return;
    box.innerHTML = loading("Đạo diễn đang xem các video trước của kênh để đề xuất chủ đề…");
    try { drawDirector(await api(`/api/channels/${ch.id}/director${fresh ? "?fresh=1" : ""}`)); }
    catch (err) { if (box.isConnected) box.innerHTML = `<p class="muted">Đạo diễn chưa đề xuất được: ${esc(err.message || err)}. Bạn vẫn tự gõ chủ đề được. <button type="button" class="btn small" id="nv-dir-again">Thử lại</button></p>`; const a = $("#nv-dir-again"); if (a) a.onclick = () => loadDirector(true); }
  };
  // the time and cost estimate is shown on the video's own page once it is made, not here (owner, 2026-12-09)
  const nvShow = () => { nvd.showModal(); loadDirector(); };
  // the three chips change the channel's own settings at once (the kind, the length, the language)
  nvd.querySelectorAll("[data-nv]").forEach((s) => { s.onchange = () => act(async () => {
    const k = s.dataset.nv, v = s.value, patch = k === "content_type" ? { content_type: v, research: v !== "story" } : { [k]: k.startsWith("duration") ? +v : v };
    await api("/api/channels", "POST", { id: ch.id, name: ch.name, config: { ...ch.config, ...patch } });
    Object.assign(ch.config, patch); await loadState();
  }, "Đã đổi thiết lập của kênh."); });
  if ($("#nv-open")) $("#nv-open").onclick = nvShow;
  if (nvNext) { nvNext = false; nvShow(); }
  const syncCount = () => {
    const n = $("#nv-topics").value.split("\n").map((t) => t.trim()).filter(Boolean).length;
    $("#nv-auto").disabled = n > 0;
    if (n) $("#nv-auto").value = n;
    $("#nv-hint").textContent = n ? `Sẽ tạo ${n} video theo ${n} chủ đề bạn gõ.` : `Chưa gõ chủ đề: AI tự ${story ? "nghĩ nội dung từng tập" : "chọn chủ đề"}. Muốn làm nhiều video một lúc thì tăng số video.`;
  };
  $("#nv-topics").oninput = syncCount;
  syncCount();
  $("#nv-go").onclick = () => act(async () => {
    const topics = $("#nv-topics").value.split("\n").map((t) => t.trim()).filter(Boolean);
    if (!$("#nv-ch").value) throw new Error("Hãy tạo kênh trước.");
    // Topics typed: one video per line. Nothing typed: the AI picks, as many videos as the counter says.
    const title = $("#nv-title").value.trim();
    const auto = topics.length || title ? 0 : Math.max(1, Math.min(20, +$("#nv-auto").value || 1));
    if (auto && !(await sure(`Bạn chưa nhập chủ đề. AI sẽ tự nghĩ chủ đề cho ${auto} video${pillars.length ? " trong các tuyến của kênh" : ""}. Tiếp tục?`, "Để AI nghĩ chủ đề"))) return;
    if (auto && !S.ai.writer.ready) throw new Error("Bạn chưa nhập chủ đề, và để AI tự chọn chủ đề thì cần cấu hình AI trước (trang Bắt đầu hoặc Cài đặt). Hãy nhập một chủ đề, hoặc cấu hình AI.");
    // the director's reasons for the proposals taken (one taken and its words edited: still that proposal's reason)
    const reasons = {}, whys = Object.values(nvWhy);
    topics.forEach((t) => { if (nvWhy[t]) reasons[t] = nvWhy[t]; else if (topics.length === 1 && whys.length === 1) reasons[t] = whys[0]; });
    await api("/api/videos", "POST", { channel_id: +$("#nv-ch").value, topics, notes: $("#nv-notes").value, auto, title, reasons, advice: Object.keys(reasons).length ? nvAdvice : "" });
    $("#nv-topics").value = ""; $("#nv-title").value = ""; $("#nv-auto").value = 1; syncCount();
    Object.keys(nvWhy).forEach((k) => delete nvWhy[k]);
    $("#nv-dlg")?.close(); cvTab = "here"; await pollVideos(); renderVideos(el, ch);
  }, "Đã đưa vào hàng đợi để viết kịch bản. Viết xong sẽ dừng chờ bạn duyệt.");
  drawVideoList();
}
// The new-video dialog's chips: the channel's kind, length and language, each a small picker (owner, 2026-12-09)
function nvSpec(ch) {
  const c = ch.config, short = c.format === "short";
  const opt = (v, t, cur) => `<option value="${esc(String(v))}"${String(v) === String(cur) ? " selected" : ""}>${esc(t)}</option>`;
  const kinds = [["story", "Truyện kể"], ["facts", "Kiến thức"], ["news", "Tin tức"]];
  const lens = short ? [30, 45, 50, 60, 90, 120, 180] : [3, 5, 8, 10, 12, 15, 20, 30];
  const cur = short ? +c.duration_sec || 50 : +c.duration_min || 5;
  if (!lens.includes(cur)) { lens.push(cur); lens.sort((x, y) => x - y); }
  const langs = Object.entries(S.languages || {});
  return `<label class="nv-chip nv-pick"><span class="sr-only">Kiểu video</span><select data-nv="content_type">${kinds.map(([v, t]) => opt(v, t, c.content_type)).join("")}</select></label>`
    + `<label class="nv-chip nv-pick"><span class="sr-only">Thời lượng</span><select data-nv="${short ? "duration_sec" : "duration_min"}">${lens.map((n) => opt(n, short ? `Short dọc ${n} giây` : `Video dài ${n} phút`, cur)).join("")}</select></label>`
    + `<label class="nv-chip nv-pick"><span class="sr-only">Ngôn ngữ</span><select data-nv="language">${langs.map(([k, l]) => opt(k, l.label || k, c.language)).join("")}</select></label>`;
}
function drawVideoList() {
  const el = $("#vlist");
  if (!el) return;
  const groups = { active: ["queued", "running", "uploading"], need: ["review", "script_review", "refs", "music", "gate"], scheduled: ["scheduled"], published: ["published"], error: ["error", "cancelled"],
    work: ["review", "script_review", "refs", "music", "gate", "running", "uploading", "queued", "error"] };
  // the queue's "Đang làm": what waits for the owner first, then what runs, then what waits its turn, then what failed
  const rank = { script_review: 0, refs: 0, music: 0, review: 0, running: 1, uploading: 1, queued: 2, error: 3 };
  let list = S.videos.filter((v) => (!listFilter.cid || v.channel_id === listFilter.cid) && (listFilter.status ? groups[listFilter.status].includes(v.status) : v.status !== "cancelled"));
  if (listFilter.status === "work") list = list.sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9) || b.id - a.id);
  if (listFilter.status === "scheduled") list = list.sort((a, b) => (a.publish_at || "").localeCompare(b.publish_at || ""));
  if (!list.length) {
    const emptyHtml = emptyState(listFilter.status ? "Không có video nào ở mục này." : "Chưa có video nào. Nhập chủ đề ở trên để tạo video đầu tiên.", "", "", "st_empty");
    if (el._lastHtml !== emptyHtml) { el._lastHtml = emptyHtml; el.innerHTML = emptyHtml; }
    window.VFLegacyPlus?.applyQueueMode?.();
    return;
  }
  const openMore = new Set([...el.querySelectorAll("details.v-more[open]")].map((d) => d.closest("[data-row]")?.dataset.row).filter(Boolean));
  const nextHtml = list.map((v) => {
    // a video waiting on the rented GPU it is booting is at work, not just waiting its turn
    const sw = v.status === "gate" && v.meta?.step_wait?.step;   // a per-step stop: the owner picks the machine and runs it
    const [label, cls] = sw ? [`Chờ bạn: bước ${STEP_TITLE[sw] || sw}`, "warn"] : v.status === "queued" && S.ai_pause?.manual ? ["Chờ: hàng đợi tạm dừng", "warn"]
      : v.status === "queued" && /^GPU thuê/.test(v.step || "") ? ["Đang thuê GPU", "run"]
      : v.status === "uploading" && v.stage === "short" ? ["Đã lên YouTube, đang đăng Facebook / Short", "run"] : STATUS[v.status] || [v.status, ""];
    const busy = v.status === "running" || v.status === "uploading";
    const pct = Math.round((v.progress || 0) * 100);
    const stage = v.status === "running" && v.stage ? ` · ${STAGE[v.stage] || v.stage}` : v.status === "uploading" && v.stage !== "short" ? ` ${pct}%` : "";
    const eta = etaText(v);
    const thumb = v.locked ? `<div class="ph ph-lock" title="Đã khoá: mở video và nhập mã PIN">${icon("lock")}</div>` : v.has_thumb ? `<img src="${thumbOf(v.id, "thumbnail.jpg", v.stamp)}" alt="" width="128" height="72" loading="lazy" decoding="async">` : `<div class="ph ph-art">${uiArt(sw ? "st_wait" : v.status === "error" ? "note_error" : v.status === "queued" && S.ai_pause?.manual ? "st_paused" : busy ? "st_working" : ["published", "scheduled"].includes(v.status) ? "note_published" : "st_empty")}</div>`;
    const yt = v.youtube_id ? ` · <a href="https://youtu.be/${v.youtube_id}" target="_blank">YouTube</a>${v.meta.stats ? ` · ${nf(v.meta.stats.viewCount)} xem · ${nf(v.meta.stats.likeCount)} thích · ${nf(v.meta.stats.commentCount)} bình luận` : ""}` : "";
    return `<div class="video click" data-row="${v.id}">${thumb}
      <div class="info"><div class="title"><span style="opacity:.6;font-weight:600">#${v.id}</span> ${esc(v.title || v.topic || "(AI đang chọn chủ đề)")}</div>
        <div class="muted">${esc(chName(v.channel_id))} · ${v.stopping ? `<span class="badge warn" data-stop-until="${v.stopping.since + v.stopping.wait}">Đang dừng…</span>` : `<span class="badge ${cls}">${label}${stage}</span>${eta ? ` · ${eta}` : ""}`}${v.meta.duration ? ` · ${mmss(v.meta.duration)}` : ""}${yt}</div>
        ${v.status === "running" ? `<div class="steps" role="img" aria-label="Bước ${Math.max(1, orderOf(v).indexOf(v.stage === "sheets" ? "images" : v.stage) + 1)} trên ${orderOf(v).length}: ${STAGE[v.stage] || ""}">${orderOf(v).map((st, i) => `<span class="${i < orderOf(v).indexOf(v.stage === "sheets" ? "images" : v.stage) ? "done" : i === orderOf(v).indexOf(v.stage === "sheets" ? "images" : v.stage) ? "now" : ""}"></span>`).join("")}</div>` : ""}
        ${gateLine(v) || (v.status === "queued" && S.ai_pause?.manual ? '<div class="vstep" role="status">Hàng đợi đang tạm dừng: bấm <b>Chạy tiếp</b> ở trên để video làm tiếp.</div>' : "") || (v.step && (busy || v.status === "queued") ? `<div class="vstep" role="status">${esc(v.step)}</div>` : "")}
        ${v.status === "running" ? `<div class="vlast" data-last="${v.id}" aria-live="polite">${lastLine(v.id)}</div>` : ""}
        ${v.status === "uploading" && v.stage !== "short" ? `<div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(v.progress * 100)}"><i style="width:${Math.round(v.progress * 100)}%"></i></div>` : ""}
        ${v.error ? `<div class="err">${esc(v.error.slice(0, 300))}</div>` : ""}</div>
      <div class="acts">
        ${["script_review", "refs", "gate", "review"].includes(v.status) ? `<button class="btn small primary" data-open="${v.id}">${sw ? "Chọn máy & chạy" : v.status === "gate" ? "Mở & duyệt" : v.status === "review" ? "Xem & duyệt" : v.status === "script_review" ? "Duyệt kịch bản" : "Ảnh tham khảo"}</button>` : ""}
        ${["error", "cancelled"].includes(v.status) ? `<button class="btn small" data-do="retry" data-id="${v.id}">Thử lại</button>` : ""}
        ${["queued", "running"].includes(v.status) ? `<button class="btn small" data-do="cancel" data-id="${v.id}" ${v.stopping ? "disabled" : ""}>${v.stopping ? "Đang dừng…" : "Huỷ"}</button>` : ""}
        ${v.has_thumb || !["running", "uploading"].includes(v.status) ? `<details class="v-more" ${openMore.has(String(v.id)) ? "open" : ""}><summary class="btn small" aria-label="Thêm">⋯</summary><div class="v-more-menu">${v.has_thumb ? `<a href="/files/${v.id}/thumbnail.jpg" download="banner_${v.id}.jpg">Tải ảnh bìa</a>` : ""}${["running", "uploading"].includes(v.status) ? "" : `<button type="button" class="danger" data-del="${v.id}">Xoá video</button>`}</div></details>` : ""}
      </div></div>`;
  }).join("");
  if (el._lastHtml !== nextHtml) {
    el._lastHtml = nextHtml;
    el.innerHTML = nextHtml;
  }
  window.VFLegacyPlus?.applyQueueMode?.();
  startLast();
  el.onclick = async (e) => {
    const d = e.target.dataset;
    if (!e.target.closest("button, a, summary, .v-more, select, input")) { const r = e.target.closest("[data-row]"); if (r) return openDetail(+r.dataset.row); }
    if (d.open) openDetail(+d.open);
    if (d.do) act(async () => {
      if (d.do === "cancel") { e.target.textContent = "Đang dừng…"; e.target.disabled = true; }  // answer the click before the server does
      await api(`/api/videos/${d.id}/${d.do}`, "POST");
      await pollVideos();
      if (d.do === "cancel") { stopTicker(); toast("Đã nhận lệnh huỷ. Bước đang chạy được dừng ngay; thường mất vài giây."); }
    });
    if (d.del && await sure(`Xoá video "${(S.videos.find((x) => x.id === +d.del) || {}).title || (S.videos.find((x) => x.id === +d.del) || {}).topic || "#" + d.del}" và toàn bộ file của nó trên máy này?\nBản đã đăng hoặc đã hẹn giờ trên YouTube/Facebook KHÔNG bị xoá theo.`, "Xoá video", true)) act(async () => { await api(`/api/videos/${d.del}`, "DELETE"); await pollVideos(); });
  };
}
// Counts down next to a video that is being stopped. The step in progress is killed, so it is normally a
// few seconds; only a request already sent to a web service has to answer first.
let stopTimer = null;
function stopTicker() {
  clearInterval(stopTimer);
  const tick = () => {
    const els = document.querySelectorAll("[data-stop-until]");
    if (!els.length) return clearInterval(stopTimer);
    els.forEach((e) => { const left = Math.round(+e.dataset.stopUntil - Date.now() / 1000); e.textContent = left > 0 ? `Đang dừng… còn khoảng ${left} giây` : "Đang dừng… đang chờ máy chủ AI/ảnh trả lời nốt yêu cầu cuối"; });
  };
  tick();
  stopTimer = setInterval(() => { tick(); pollVideos(); }, 1000);
}
// Through the portal the whole list (tens of KB) travels through the database, billed each time: every few seconds
// only the videos being made or waiting are asked (a few hundred bytes), the whole list every 3 minutes or as soon as
// one of them finishes or a new one appears.
let fullAt = 0;
// The queue's live line: the running video's newest log line, read every 4 s and blinked when it changes (owner,
// 2026-12-09: "Cụ thể đạo diễn đang làm gì, ghi ra đây đc k, nháy theo log cũng đc")
const LAST = {};   // video id -> {id, msg, ts}
let lastTimer = null;
const lastAgo = (ts) => { const s = Math.max(0, Math.round(Date.now() / 1000 - ts)); return s < 60 ? `${s} giây trước` : `${Math.floor(s / 60)} phút trước`; };
const lastLine = (vid) => { const l = LAST[vid]; return l ? `<i class="vlast-dot" aria-hidden="true"></i><span class="vlast-msg">${esc(l.msg)}</span><small class="muted"> · ${lastAgo(l.ts)}</small>` : ""; };
async function readLast(vid) {
  try { const r = await api(`/api/videos/${vid}/last`); return r.last; }
  catch {   // an app not yet restarted on this version: the video's log after the last line seen
    const after = +(localStorage.getItem("vf-last-" + vid) || 0);
    const r = await api(`/api/videos/${vid}?lite=1&after=${after}`); const l = (r.logs || []).at(-1);
    if (l) { try { localStorage.setItem("vf-last-" + vid, String(l.id - 1)); } catch {} }
    return l || LAST[vid] || null;
  }
}
async function tickLast() {
  const boxes = [...document.querySelectorAll("[data-last]")];
  if (!boxes.length) { clearInterval(lastTimer); lastTimer = null; return; }
  if (document.hidden) return;
  for (const b of boxes) {
    const vid = +b.dataset.last, l = await readLast(vid); if (!l) continue;
    const fresh = !LAST[vid] || LAST[vid].id !== l.id; LAST[vid] = l;
    const now = document.querySelector(`[data-last="${vid}"]`); if (!now) continue;
    now.innerHTML = lastLine(vid);
    if (fresh) { now.classList.remove("vlast-new"); void now.offsetWidth; now.classList.add("vlast-new"); }
  }
}
function startLast() { if (!lastTimer && document.querySelector("[data-last]")) { tickLast(); lastTimer = setInterval(tickLast, 4000); } }
async function pollVideos(full = false) {
  try {
    const sig = JSON.stringify(S.videos.map((v) => [v.id, v.status, v.stage, v.progress, v.stamp, !!v.stopping]));
    const ACT = ["queued", "running", "uploading"];
    let res;
    if (window.VF_REMOTE && !full && Date.now() - fullAt < 180000) {
      const part = await api("/api/videos?active=1");
      const now = new Map((part.videos || []).map((v) => [v.id, v]));
      const was = S.videos.filter((v) => ACT.includes(v.status)).map((v) => v.id);
      if (was.some((id) => !now.has(id)) || [...now.keys()].some((id) => !S.videos.some((v) => v.id === id))) return pollVideos(true);   // one finished or a new one: the whole list
      S.videos = S.videos.map((v) => now.get(v.id) || v);
      res = { videos: S.videos };
    } else {
      res = await api("/api/videos");
      fullAt = Date.now();
      S.videos = res.videos;
      onNotifications(res.notifications || []);
    }
    if (sig !== JSON.stringify(S.videos.map((v) => [v.id, v.status, v.stage, v.progress, v.stamp, !!v.stopping]))) refreshLive();
    if (S.videos.some((v) => v.stopping) && !document.querySelector("[data-stop-until]")?.dataset.ticking) { const e = document.querySelector("[data-stop-until]"); if (e) { e.dataset.ticking = 1; stopTicker(); } }
    if (openVideo) refreshDetail();
  } catch {}
}

// ------------------------------------------------------------- notifications
// The server records an event when a video finishes, needs review, fails or is published. New ones raise a
// toast, a desktop notification (if allowed) and a short chime; the bell keeps the recent history.
let notes = [], lastNote = null;
const NOTE_ICON = { done: ["ok", "ok"], review: ["info", ""], step: ["info", ""], published: ["ok", "ok"], error: ["bad", "bad"] };
// a cute voice says what happened (static/sounds/notify_<kind>.m4a, chosen by the owner, 2026-12-06); the two-note chime
// when there is none for that kind or the browser will not play it
// (notes.py's kinds: "step" = a step done, the next waits for its machine - "Xong một bước rồi, anh chọn máy cho bước
// tiếp theo nha!"; a repeat folded into a notification keeps its id: no second voice)
const VOICE_KIND = { review: "review", step: "step", warn: "review", info: "review", done: "done", published: "published", error: "error" };
function chime(kind) {
  const k = VOICE_KIND[kind] || "review";
  try {
    const a = new Audio(`/static/sounds/notify_${k}.m4a`);
    a.volume = 0.9;
    a.play().catch(() => beep());
  } catch { beep(); }
}
function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [880, 1175].forEach((f, i) => { const o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = f; o.connect(g); g.connect(ctx.destination); g.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.16); g.gain.exponentialRampToValueAtTime(0.12, ctx.currentTime + i * 0.16 + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.16 + 0.3); o.start(ctx.currentTime + i * 0.16); o.stop(ctx.currentTime + i * 0.16 + 0.32); });
    setTimeout(() => ctx.close(), 900);
  } catch {}
}
// a notification's page (notes.py gives each one): a review page, a video's window, the self-repair or system page
function openNote(n) {
  const link = n.link || (n.video_id ? `#/v/${n.video_id}` : "");
  if (!link) return;
  const v = /^#\/v\/(\d+)/.exec(link);
  if (v) openDetail(+v[1]); else location.hash = link;
}
// delete notifications: these ids, or every one (null)
async function clearNotes(ids) {
  try { await api("/api/notifications/clear", "POST", ids ? { ids } : {}); } catch { return; }
  notes = ids ? notes.filter((n) => !ids.includes(n.id)) : [];
  drawBell();
}
async function markNotes(ids, read = true) {
  try { await api("/api/notifications/read", "POST", ids ? { ids, read } : {}); } catch { return; }
  notes.forEach((n) => { if (!ids || ids.includes(n.id)) n.read = read ? 1 : 0; });
  drawBell();
}
function onNotifications(list) {
  notes = list;
  const newest = list.reduce((m, n) => Math.max(m, n.id), 0);   // (the list is newest-first by time: a folded repeat keeps its id)
  if (lastNote === null) { try { lastNote = +localStorage.getItem("vf-last-note") || 0; } catch { lastNote = 0; } if (!lastNote || lastNote > newest) lastNote = newest; }  // a stored id above the newest means the data folder was reset
  const fresh = list.filter((n) => n.id > lastNote).reverse();
  if (fresh.length) {
    lastNote = newest;
    try { localStorage.setItem("vf-last-note", String(newest)); } catch {}
    fresh.slice(-3).forEach((n) => {
      toast(n.text, 6000, n.kind === "error");
      if (window.Notification && Notification.permission === "granted") {
        const d = new Notification("Khắm Studio", { body: n.text, tag: `vf-${n.video_id || 0}-${n.kind}` });   // one per video and kind: a newer one replaces it
        d.onclick = () => { window.focus(); openNote(n); markNotes([n.id]); d.close(); };
      }
    });
    // one sound for the lot: the one that matters most
    const rank = ["error", "step", "review", "warn", "published", "done"], top = fresh.map((n) => n.kind).sort((a, b) => (rank.indexOf(a) + 1 || 9) - (rank.indexOf(b) + 1 || 9))[0];
    if (localStorage.getItem("vf-sound") !== "off") chime(top);
  }
  drawBell();
}
function drawBell() {
  const unread = notes.filter((n) => !n.read).length;
  $("#bell-btn").innerHTML = icon("bell") + (unread ? `<span class="count" aria-hidden="true">${unread > 9 ? "9+" : unread}</span>` : "");
  $("#bell-btn").setAttribute("aria-label", unread ? `Thông báo, ${unread} chưa đọc` : "Thông báo");
  if ($("#bell-panel").hidden) return;
  const perm = window.Notification ? Notification.permission : "unsupported";
  const sound = localStorage.getItem("vf-sound") !== "off";
  const ACT = { review: "Mở trang duyệt", step: "Chọn máy, chạy tiếp", error: "Xem lỗi", done: "Xem video", published: "Mở video", info: "Mở" };
  $("#bell-panel").innerHTML = `<div class="head bell-head"><b>Thông báo${unread ? ` · ${unread} chưa đọc` : ""}</b><span class="bell-tools">
      ${unread ? '<button class="btn small" id="bell-all">Đã đọc hết</button>' : ""}${notes.length ? '<button class="btn small" id="bell-clear">Xoá hết</button>' : ""}
      <button class="btn small" id="bell-sound" aria-pressed="${sound}">${sound ? "Âm báo: bật" : "Âm báo: tắt"}</button>
      ${perm === "default" ? '<button class="btn small" id="bell-allow">Bật thông báo màn hình</button>' : perm === "denied" ? '<span class="badge">Trình duyệt chặn thông báo</span>' : ""}</span></div>
    ${notes.map((n) => { const [head, ...why] = String(n.text || "").split("\n");   // "Video lỗi: <title>\n<what went wrong>"
      const link = n.link || (n.video_id ? `#/v/${n.video_id}` : "");
      return `<div class="item bell-item ${n.read ? "" : "unread"}" data-nid="${n.id}">${uiArt("note_" + (NOTE_ICON[n.kind] ? n.kind : "info"), "bell-art")}<span class="bell-txt"><span>${esc(head)}</span>${why.length ? `<span class="err note-why">${esc(why.join(" "))}</span>` : ""}
        <span class="muted">${ago(n.ts)}${n.count > 1 ? ` · ${n.count} lần${n.first_ts ? `, từ ${ago(n.first_ts)}` : ""}` : ""}</span>
        <span class="bell-acts">${link ? `<button type="button" class="btn small primary" data-open="${n.id}">${ACT[n.kind] || "Mở"}</button>` : ""}<button type="button" class="btn small bell-x" data-clear="${n.id}" aria-label="Xoá thông báo này" title="Xoá">✕</button></span></span></div>`; }).join("") || emptyState("Không có gì cần bạn làm.", "", "", "bell_empty")}`;
  if ($("#bell-allow")) $("#bell-allow").onclick = async () => { await Notification.requestPermission(); drawBell(); };
  if ($("#bell-all")) $("#bell-all").onclick = () => markNotes(null);
  if ($("#bell-clear")) $("#bell-clear").onclick = () => clearNotes(null);
  $("#bell-sound").onclick = () => { localStorage.setItem("vf-sound", sound ? "off" : "on"); if (!sound) chime("done"); drawBell(); };
}
function toggleBell(open) {
  $("#bell-panel").hidden = !open;
  $("#bell-btn").setAttribute("aria-expanded", String(open));
  if (open) drawBell();   // read one by one (opened, or "Đã đọc"), or all with "Đã đọc hết": opening the bell is not reading it
  else $("#bell-btn").focus();
}
// Home: the owner's machines (this one and those found on Tailscale), each with its card's temperature and load, its
// memory and disk (the owner, 2026-12-07: "phần banner to này thay bằng thông số máy và nhiệt độ máy"). A machine
// clicked asks: see its numbers, or open its own page.
// the last numbers seen are kept on the phone too, so the board shows at once on opening and is then refreshed
let boardTimer = null, boardRows = (() => { try { return JSON.parse(localStorage.getItem("vf-board") || "[]"); } catch { return []; } })();
const tempCls = (t) => t == null ? "" : t >= 83 ? "bad" : t >= 72 ? "warn" : "ok";
const gb = (a, b) => a == null ? "–" : `${a}${b ? ` / ${b}` : ""} GB`;
function machState(m) {
  if (m.held) return [`Tải cao (${m.held}): tạm chưa giao việc`, "bad"];
  if (m.working) return ["Đang làm video", "warn"];
  if (m.doing?.length && !m.lent_to) return ["Đang làm việc", "warn"];
  if (m.lent_to) return [`Đang cho ${m.lent_to} mượn`, "warn"];
  return [m.lend === false ? "Rảnh · không cho mượn" : "Rảnh", "ok"];
}
const secsVi = (n) => n == null ? "" : n < 60 ? `${n} giây` : `${Math.floor(n / 60)} phút`;
function doingHtml(list) {
  if (!list?.length) return "";
  return `<span class="mb-doing">${list.slice(0, 4).map((d) => `<span class="mb-job"><span class="mb-what">${esc(d.what)}</span>${d.pct != null
    ? `<span class="mb-bar" role="progressbar" aria-valuenow="${d.pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${Math.max(2, Math.min(100, d.pct))}%"></i></span><b>${d.pct}%</b>`
    : `<small class="muted">${d.secs != null ? "đã " + secsVi(d.secs) : "đang chạy"}</small>`}</span>`).join("")}${list.length > 4 ? `<small class="muted">và ${list.length - 4} việc khác</small>` : ""}</span>`;
}
function drawBoard() {
  const box = $("#mach-board .mb-grid"); if (!box) return;
  if (document.querySelector(".mb-dlg[open]") || box.matches(":active")) return;
  const nextHtml = boardRows.map((m, i) => { const st = m.stats || {}, g = (st.gpus || [])[0], [say, cls] = machState(m);
    return `<button type="button" class="mb-m" data-i="${i}" aria-label="${esc(m.name)}: ${esc(say)}${g?.temp != null ? `, card ${g.temp} độ` : ""}. Bấm để chọn xem thông số hoặc mở trang máy">
      <span class="mb-top"><b>${esc(m.name)}</b>${m.me ? '<small class="muted">máy này</small>' : ""}<span class="badge ${cls}">${esc(say)}</span></span>
      ${g ? `<span class="mb-gpu">${esc(g.name.replace(/^NVIDIA (GeForce )?/, ""))}</span>
      <span class="mb-nums"><span class="mb-temp ${tempCls(g.temp)}"><b>${g.temp != null ? Math.round(g.temp) : "–"}°C</b><small>nhiệt độ card</small></span><span><b>${g.util ?? "–"}%</b><small>card đang chạy</small></span><span><b>${g.mem_used_gb ?? "–"}/${g.mem_total_gb ?? "–"}</b><small>GB bộ nhớ card</small></span></span>`
        : `<span class="mb-gpu muted">${m.stats ? "Không đọc được card đồ hoạ" : "Online, chưa đọc được thông số (máy đang chạy bản cũ: cập nhật là có)"}</span>`}
      ${doingHtml(m.doing)}
      ${m.stats ? `<span class="mb-sub">CPU ${st.cpu ?? "–"}%${st.cpu_temp != null ? ` · ${st.cpu_temp}°C` : ""} · RAM ${gb(st.ram_used_gb, st.ram_total_gb)} · ổ trống ${gb(st.disk_free_gb)}</span>` : ""}
    </button>`; }).join("") || '<p class="muted">Chưa thấy máy nào.</p>';
  if (box._lastHtml === nextHtml) return;
  box._lastHtml = nextHtml;
  box.innerHTML = nextHtml;
  box.querySelectorAll(".mb-m").forEach((b) => { b.onclick = () => machAsk(boardRows[+b.dataset.i]); });
}
async function loadBoard() {
  if (!$("#mach-board")) { clearInterval(boardTimer); boardTimer = null; return; }
  try { boardRows = (await api("/api/peers/board")).machines || []; drawBoard(); try { localStorage.setItem("vf-board", JSON.stringify(boardRows)); } catch {} $("#mb-at").textContent = "cập nhật " + new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }); }
  catch (e) { const box = $("#mach-board .mb-grid"); if (box && !boardRows.length) box.innerHTML = note(esc(e.message), "warn"); }
}
function machAsk(m) {
  const d = $(".mb-dlg"); if (!d) return;
  const st = m.stats || {}, row = (k, v) => `<tr><th>${k}</th><td>${v}</td></tr>`;
  const details = () => `<table class="mb-tbl">${(st.gpus || []).map((g, i) => row(`Card ${(st.gpus.length > 1 ? i + 1 : "")}`, `${esc(g.name)}<br>${g.temp ?? "–"}°C · chạy ${g.util ?? "–"}% · bộ nhớ ${g.mem_used_gb}/${g.mem_total_gb} GB${g.power_w != null ? ` · ${g.power_w} W` : ""}${g.fan != null ? ` · quạt ${g.fan}%` : ""}`)).join("")}
    ${row("CPU", `${st.cpu ?? "–"}%${st.cpu_temp != null ? ` · ${st.cpu_temp}°C` : " · Windows không cho đọc nhiệt độ CPU"}`)}${row("RAM", gb(st.ram_used_gb, st.ram_total_gb))}${row("Ổ dữ liệu", `trống ${gb(st.disk_free_gb, st.disk_total_gb)}`)}
    ${row("Trạng thái", esc(machState(m)[0]))}${m.doing?.length ? row("Đang làm", (m.doing || []).map((d) => `${esc(d.what)}${d.pct != null ? ` — <b>${d.pct}%</b>` : d.secs != null ? ` — đã ${secsVi(d.secs)}` : ""}`).join("<br>")) : ""}${row("Phiên bản", esc(m.version || ""))}</table>`;
  const ask = () => { d.innerHTML = `<form method="dialog"><header><h2>${esc(m.name)}${m.me ? " (máy này)" : ""}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header>
    <div class="mb-btns"><button type="button" class="btn" id="mb-see" ${m.stats ? "" : "disabled"}>Xem thông số</button>${m.me ? `<button type="button" class="btn" id="mb-studio">🎨 Prompt vẽ ảnh</button><a class="btn primary" href="#/system">Mở trang Hệ thống</a>` : `<button type="button" class="btn primary" id="mb-borrow" ${m.lend === false ? "disabled" : ""}>⚡ Mượn GPU theo giờ</button><a class="btn" href="${esc(m.url)}" target="_blank" rel="noopener">Truy cập trang máy này</a>`}</div></form>`;
    $("#mb-see").onclick = () => { d.querySelector(".mb-btns").outerHTML = details(); };
    if ($("#mb-borrow")) $("#mb-borrow").onclick = () => { d.close(); window.VFLegacyPlus?.openBorrowModal?.(m); };
    if ($("#mb-studio")) $("#mb-studio").onclick = () => { d.close(); window.VFLegacyPlus?.togglePromptDock?.(true); };
    d.querySelectorAll("a").forEach((a) => { a.onclick = () => d.close(); }); };
  ask(); d.showModal();
}

// Góc phải: the owner's machines online now (this one and those found on Tailscale), each a link to its own page
let peersSeen = null;
async function loadPeers(fresh) {
  try { peersSeen = await api("/api/peers" + (fresh ? "?fresh=1" : "")); } catch { peersSeen = null; }
  const n = peersSeen ? peersSeen.machines.length + 1 : 0;
  $("#peers-btn").innerHTML = icon("laptop") + (n ? `<span class="count" aria-hidden="true">${n}</span>` : "");
  $("#peers-btn").setAttribute("aria-label", `Máy đang online: ${n}`);
  if (!$("#peers-panel").hidden) drawPeersPanel();
}
function drawPeersPanel() {
  if (window.VFLegacyPlus?.renderPeersPanel) return window.VFLegacyPlus.renderPeersPanel(peersSeen);
  const r = peersSeen, state = (m) => m.working ? "đang làm video" : m.lent_to ? `đang cho ${m.lent_to} mượn` : m.lend === false ? "không cho mượn" : "rảnh";
  const row = (m, me) => `<${me ? "div" : `a href="${esc(m.url)}" target="_blank" rel="noopener"`} class="pm"><span class="dot${m.working || m.lent_to ? " busy" : ""}"></span><span><b>${esc(m.name)}</b>${me ? " (máy này)" : ""}<small>${esc(state(m))} · bản ${esc(m.version || "")}</small></span></${me ? "div" : "a"}>`;
  $("#peers-panel").innerHTML = `<div class="head"><b>Máy đang online</b> <button class="btn small" id="peers-again" type="button">Tìm lại</button></div>`
    + (r ? row(r.me, true) + (r.note ? `<p class="muted">${esc(r.note)}</p>` : r.machines.map((m) => row(m, false)).join("") || '<p class="muted">Không thấy máy nào khác đang bật.</p>') : '<p class="muted">Chưa đọc được.</p>');
  $("#peers-again").onclick = (e) => { e.stopPropagation(); loadPeers(true); };
}
$("#peers-btn").onclick = (e) => { e.stopPropagation(); const open = $("#peers-panel").hidden; $("#peers-panel").hidden = !open; $("#peers-btn").setAttribute("aria-expanded", String(open)); if (open) { drawPeersPanel(); loadPeers(false); } };
$("#peers-panel").onclick = (e) => e.stopPropagation();
document.addEventListener("click", () => { if (!$("#peers-panel").hidden) { $("#peers-panel").hidden = true; $("#peers-btn").setAttribute("aria-expanded", "false"); } });
loadPeers(false); setInterval(() => { if (!document.hidden) loadPeers(false); }, 60000);
$("#bell-btn").onclick = (e) => { e.stopPropagation(); toggleBell($("#bell-panel").hidden); };
$("#bell-panel").onclick = (e) => {
  e.stopPropagation();
  const o = e.target.closest("[data-open]"), r = e.target.closest("[data-read]"), x = e.target.closest("[data-clear]");
  if (x) { clearNotes([+x.dataset.clear]); return; }
  if (r) { const n = notes.find((x) => x.id === +r.dataset.read); if (n) markNotes([n.id], !n.read); return; }
  if (o) { const n = notes.find((x) => x.id === +o.dataset.open); if (n) { toggleBell(false); if (!n.read) markNotes([n.id]); openNote(n); } }
};
document.addEventListener("click", () => { if (!$("#bell-panel").hidden) { $("#bell-panel").hidden = true; $("#bell-btn").setAttribute("aria-expanded", "false"); } });

// Subtitle editor of a subtitled video: time, what was heard, the translation (editable).
// A video on the Page: where it is, its numbers, and the boost (one per video, always under the channel's caps)
const BOOST = { active: ["Đang chạy", "run"], paused: ["Đã tạo, đang tạm dừng (chưa tiêu tiền)", "warn"], stopped: ["Đã dừng", ""], ended: ["Đã chạy xong", "ok"] };
async function loadFacebook(v, ch) {
  const box = $("#d-fb-body"), id = v.id, fb = v.meta.fb;
  if (!box) return;
  if (!fb) {
    box.innerHTML = `${v.meta.fb_error ? `<div class="err">Lần đăng trước lỗi: ${esc(v.meta.fb_error)}</div>` : '<div class="muted">Video này chưa có trên Trang Facebook.</div>'}<div class="row" style="margin-top:10px"><button class="btn primary fit" id="d-fb-pub">Đăng lên Trang ${esc(ch.fb.page_name)}</button><span></span></div>`;
    $("#d-fb-pub").onclick = () => act(async () => { await api(`/api/videos/${id}/facebook/publish`, "POST"); toast("Đang tải video lên Facebook, xem tiến độ ở Nhật ký.", 6000); setTimeout(() => openVideo === id && !modalDirty && !$("#f-text")?.value.trim() && drawDetail(), 8000); });
    return;
  }
  let b; try { b = await api(`/api/videos/${id}/boost`); } catch { return; }
  if (openVideo !== id || !$("#d-fb-body")) return;
  const st = fb.stats || {}, cur = b.boost?.currency || "";
  const nums = ["views", "likes", "comments"].filter((k) => st[k] != null).map((k) => `${nf(st[k])} ${{ views: "lượt xem", likes: "thích", comments: "bình luận" }[k]}`).join(" · ");
  const head = `<div><a href="${esc(fb.url)}" target="_blank" rel="noopener">Xem trên Facebook</a>${nums ? ` · ${nums}` : ""}${st.at ? ` <span class="muted">(cập nhật ${ago(st.at)})</span>` : ""}</div>`;
  let body;
  if (b.boost) {
    const [label, cls] = BOOST[b.boost.status] || [b.boost.status, ""], r = b.boost.results || {};
    body = `<h3>Boost quảng cáo</h3><div><span class="badge ${cls}">${label}</span> ${nf(b.boost.budget)} ${esc(cur)} trong ${b.boost.days} ngày${b.boost.auto ? " · tự boost" : ""} · đến ${new Date(b.boost.ends * 1000).toLocaleDateString()}</div>
      <div class="muted" style="margin-top:6px">Đã tiêu: <b>${nf(b.boost.spend)} ${esc(cur)}</b>${r.reach ? ` · tiếp cận ${nf(r.reach)} người · ${nf(r.engagement)} tương tác · ${nf(r.views)} lượt xem video` : ""}${b.boost.checked ? ` (cập nhật ${ago(b.boost.checked)})` : ""}</div>
      ${b.boost.status === "paused" ? note("Quảng cáo đã được tạo nhưng đang tạm dừng nên chưa tiêu tiền. Mở Trình quản lý quảng cáo của Facebook để xem lại rồi bật. Muốn các lần sau chạy ngay, tích \"Chạy thật\" ở Thiết lập kênh.") : ""}
      <div class="row" style="margin-top:10px"><button class="btn fit" id="d-boost-refresh">Cập nhật số liệu quảng cáo</button>${["active", "paused"].includes(b.boost.status) ? '<button class="btn danger fit" id="d-boost-stop">Dừng quảng cáo</button>' : ""}<span></span></div>`;
  } else {
    body = `<h3>Boost quảng cáo</h3>${b.cap > 0 ? `<div class="muted">Tháng này đã dành ${nf(b.month)} / trần ${nf(b.cap)}. ${b.live ? "Quảng cáo sẽ <b>chạy và tiêu tiền ngay</b>." : "Quảng cáo sẽ được tạo ở trạng thái <b>tạm dừng</b> (chưa tiêu tiền) để bạn xem lại."}</div>
      <div class="grid" style="margin-top:8px"><div><label for="d-boost-budget">Ngân sách (tổng, tiền của tài khoản quảng cáo)</label><input id="d-boost-budget" type="number" min="0" value="${ch.config.boost_budget || ""}"></div><div><label for="d-boost-days">Số ngày</label><input id="d-boost-days" type="number" min="2" max="30" value="${ch.config.boost_days || 3}"></div></div>
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="d-boost-go">Boost video này</button><span></span></div>`
      : note('Kênh chưa đặt trần ngân sách quảng cáo mỗi tháng nên chưa boost được. Đặt ở <a href="#/c/' + ch.id + '/settings">Thiết lập kênh</a>, mục Facebook.')}`;
  }
  box.innerHTML = head + body;
  if ($("#d-boost-go")) $("#d-boost-go").onclick = async () => {
    const budget = +$("#d-boost-budget").value, days = +$("#d-boost-days").value;
    if (!(budget > 0)) return toast("Nhập ngân sách.", 0, true);
    if (!(await sure(`Boost video này với ${nf(budget)} trong ${days} ngày?\n${b.live ? "Quảng cáo sẽ CHẠY NGAY và tiêu tiền thật từ tài khoản quảng cáo." : "Quảng cáo được tạo ở trạng thái tạm dừng, chưa tiêu tiền."}`, b.live ? "Chạy quảng cáo" : "Tạo quảng cáo", !!b.live))) return;
    act(async () => { await api(`/api/videos/${id}/boost`, "POST", { budget, days }); await loadState(); loadFacebook(v, ch); }, "Đã tạo quảng cáo.");
  };
  if ($("#d-boost-stop")) $("#d-boost-stop").onclick = async () => { if (await sure("Dừng quảng cáo của video này? Nó ngừng tiêu tiền ngay.")) act(async () => { await api(`/api/videos/${id}/boost/stop`, "POST"); loadFacebook(v, ch); }, "Đã dừng quảng cáo."); };
  if ($("#d-boost-refresh")) $("#d-boost-refresh").onclick = () => act(async () => { await api(`/api/videos/${id}/boost/refresh`, "POST"); loadFacebook(v, ch); }, "Đã cập nhật.");
}
// Comments under a published video: what viewers wrote, what the AI drafted, what was sent
const CMT = { draft: ["Chờ bạn duyệt", "warn"], new: ["Chưa trả lời", ""], sent: ["Đã trả lời", "ok"], answered: ["Đã trả lời trên YouTube", "ok"], skipped: ["Bỏ qua", ""] };
function drawComments(id, d, ch) {
  const box = $("#d-cmt-list");
  if (!box || openVideo !== id) return;
  const mode = ch?.config.auto_reply || "off";
  const n = (st) => d.items.filter((c) => c.status === st).length;
  $("#d-cmt-info").textContent = d.items.length ? `${d.items.length} bình luận · ${n("sent") + n("answered")} đã trả lời · ${n("draft")} chờ duyệt${d.scanned ? ` · đọc lúc ${new Date(d.scanned * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}` : "";
  const hint = mode === "off" ? note('Kênh đang tắt AI trả lời bình luận. Bật ở <a href="#/c/' + ch.id + '/settings">Thiết lập kênh</a>, mục "Trả lời bình luận trên YouTube". Bấm nút trên để đọc bình luận về.') : "";
  box.innerHTML = hint + (d.items.length ? d.items.map((c) => {
    const [label, cls] = CMT[c.status] || [c.status, ""];
    const open = c.status === "draft" || c.status === "new" || c.status === "skipped";
    return `<div class="cmt" data-cid="${esc(c.id)}"><div class="cmt-head"><b>${esc(c.author)}</b><span class="badge">${c.platform === "facebook" ? "Facebook" : "YouTube"}</span><span class="badge ${cls}">${label}</span>${c.likes ? `<span class="muted">${c.likes} thích</span>` : ""}</div>
      <div class="cmt-text">${esc(c.text)}</div>
      ${open ? `<textarea rows="2" class="cmt-reply" aria-label="Câu trả lời cho ${esc(c.author)}" placeholder="Viết câu trả lời...">${esc(c.reply || "")}</textarea>
        <div class="row cmt-acts">${c.why ? `<span class="muted">AI: ${esc(c.why)}</span>` : "<span></span>"}<button class="btn small primary fit" data-cmt="send">Gửi lên YouTube</button>${c.status !== "skipped" ? '<button class="btn small fit" data-cmt="skip">Bỏ qua</button>' : ""}</div>`
        : c.reply ? `<div class="cmt-sent">${icon("ok")} ${esc(c.reply)}</div>` : ""}</div>`;
  }).join("") : hint ? "" : '<div class="muted">Chưa có bình luận nào được đọc về. Bấm nút ở trên để đọc.</div>');
  box.querySelectorAll("[data-cmt]").forEach((b) => { b.onclick = () => act(async () => {
    const row = b.closest(".cmt"), cid = encodeURIComponent(row.dataset.cid);
    const r = b.dataset.cmt === "send" ? await api(`/api/videos/${id}/comments/${cid}/send`, "POST", { text: $(".cmt-reply", row).value }) : await api(`/api/videos/${id}/comments/${cid}/skip`, "POST");
    drawComments(id, r, ch);
  }, b.dataset.cmt === "send" ? "Đã gửi câu trả lời." : ""); });
}
async function loadComments(id, ch) {
  let d; try { d = await api(`/api/videos/${id}/comments`); } catch { return; }
  drawComments(id, d, ch);
  const scan = $("#d-cmt-scan");
  if (scan) scan.onclick = () => act(async () => {
    $("#d-cmt-info").textContent = "Đang đọc bình luận và viết câu trả lời...";
    const r = await api(`/api/videos/${id}/comments/scan`, "POST");
    drawComments(id, r, ch);
    toast(r.new ? `${r.new} bình luận mới: đã trả lời ${r.sent}, chờ bạn duyệt ${r.drafts}, bỏ qua ${r.skipped}.` : "Không có bình luận mới.");
  });
}
async function loadSubs(id) {
  let d;
  try { d = await api(`/api/videos/${id}/subs`); } catch { return; }
  const box = $("#d-subs-list");
  if (!box || openVideo !== id) return;
  const t = (x) => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}`;
  $("#d-subs-info").textContent = d.lines.length ? `${d.lines.length} dòng · nghe được: ${S.vietsub?.langs?.[d.language] || d.language || "?"}` : "";
  box.innerHTML = d.lines.length ? d.lines.map((l, i) => `<div class="sub-row"><span class="sub-time">${t(l.start)}</span><div class="sub-src">${esc(l.src)}</div><textarea rows="1" data-sub="${i}" aria-label="Bản dịch dòng ${i + 1}">${esc(l.text)}</textarea></div>`).join("") : '<div class="muted">Chưa có phụ đề (video chưa qua bước dịch).</div>';
  const fit = (e) => { e.style.height = "auto"; e.style.height = e.scrollHeight + 2 + "px"; };
  box.querySelectorAll("textarea").forEach((e) => { fit(e); e.oninput = () => fit(e); });
  $("#d-subs-save").onclick = () => act(async () => {
    await api(`/api/videos/${id}/subs`, "PUT", { lines: [...box.querySelectorAll("[data-sub]")].map((e) => e.value) });
    if ($("#d-title")) await api(`/api/videos/${id}`, "PUT", { title: $("#d-title").value, description: $("#d-desc").value, tags: $("#d-tags").value.split(","), publish_at: localToIso($("#d-when").value) });  // the title and description typed above are kept too
    modalDirty = false;
    await pollVideos(); await drawDetail();
  }, "Đã lưu. Đang ghép lại phụ đề.");
}

// -------------------------------------------------------------- video detail
let advOpen = null;  // the video whose "Nâng cao" part is open
let modalOpener = null, modalDirty = false;  // modalDirty: something was typed in the dialog and not saved yet
$("#modal-box").addEventListener("input", (e) => { if (!e.target.matches("[type=file], #f-text, .gnote")) modalDirty = true; });   // a review stop's notes: kept by refreshDetail itself
let closing = false;  // one question about unsaved edits at a time (the list refreshes every few seconds and would ask again)
async function closeModal() { if (closing) return; closing = true; try { await closeModalNow(); } finally { closing = false; } }
async function closeModalNow() { if ((modalDirty || $("#f-text")?.value.trim()) && !(await sure("Bạn có chỉnh sửa chưa lưu trong cửa sổ này. Đóng và bỏ chúng?", "Đóng và bỏ", true, "Sửa tiếp"))) return; modalDirty = false; $("#modal").hidden = true; openVideo = null; modalOpener?.focus?.(); modalOpener = null; }
let backdropDown = false;  // close on the backdrop only when the press started there, not when a text selection ends on it
$("#modal").onmousedown = (e) => { backdropDown = e.target.id === "modal"; };
$("#modal").onclick = (e) => { if (e.target.id === "modal" && backdropDown) closeModal(); };
// keep Tab inside the dialog while it is open
$("#modal").addEventListener("keydown", (e) => {
  if (e.key !== "Tab") return;
  const f = [...$("#modal-box").querySelectorAll("button:not([disabled]), a[href], input, select, textarea, video, audio, [tabindex]")].filter((x) => x.offsetParent !== null);
  if (!f.length) return;
  if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
  else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
});
async function openDetail(id) {
  // another video is open with edits not saved yet (a notice was clicked while editing): ask before it is replaced
  if (openVideo && openVideo !== id && !$("#modal").hidden && (modalDirty || $("#f-text")?.value.trim()) && !(await sure("Video đang mở có chỉnh sửa chưa lưu. Mở video khác và bỏ chúng?", "Mở và bỏ", true, "Sửa tiếp"))) return;
  modalOpener = document.activeElement;
  openVideo = id; lastLog = 0;
  $("#modal").hidden = false;
  $("#modal-box").innerHTML = '<div class="skeleton" style="height:300px"></div><div class="skeleton"></div>';
  $("#modal-box").focus();
  if (!(await unlockVideo(id))) { closeModal?.(); return; }
  await drawDetail();
}
// A video locked on this machine (each has a PIN, shown on the portal): asked once, then this browser may open it
// for 12 hours. true = it may be opened now.
async function unlockVideo(id) {
  if (window.VF_REMOTE) return true;
  try { await api(`/api/videos/${id}/manual`); return true; } catch (e) { if (e.status !== 423) return true; }
  for (let i = 0; i < 5; i++) {
    const pin = await vfDialog(i ? "Mã PIN không đúng. Nhập lại mã PIN của video này (xem trên portal, ở nút mở video trên máy):" : "Video này đã khoá. Nhập mã PIN của video (xem trên portal, ở nút mở video trên máy):", "Mở video", false, true, "");
    if (pin == null) return false;
    try { await api(`/api/videos/${id}/unlock`, "POST", { pin }); pollVideos?.(); return true; } catch (e) { if (e.status !== 403) { toast(e.message, 6000, true); return false; } }
  }
  return false;
}
function localToIso(v) { return v ? new Date(v).toISOString().replace(/\.\d+Z$/, "Z") : null; }
function isoToLocal(v) { if (!v) return ""; const d = new Date(v); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); }
// --- watching a rendered video and flagging the scenes that are wrong ("Xem & báo lỗi") ---------------------------
// The flags live in this browser (localStorage) until they are sent, so closing the window or a redraw loses none.
const FIX_LABEL = { clip: "Clip AI", image: "Ảnh", voice: "Giọng đọc" };
const mmss = (s) => { s = Math.max(0, Math.floor(s || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
// a small WebP of a project picture for the lists (thumbs.py): the full PNG (1-2 MB) only when one is opened
const thumbOf = (vid, rel, t = "", w = 320) => `/thumb/${vid}/${rel}?w=${w}${t ? `&t=${t}` : ""}`;
const thumbSet = (vid, rel, t = "") => `src="${thumbOf(vid, rel, t, 320)}" srcset="${thumbOf(vid, rel, t, 320)} 320w, ${thumbOf(vid, rel, t, 480)} 480w" loading="lazy" decoding="async"`;
function loadFlags(id) { try { return JSON.parse(localStorage.getItem(`vf-flags-${id}`) || "{}"); } catch { return {}; } }
function saveFlags(id, f) { Object.keys(f).length ? localStorage.setItem(`vf-flags-${id}`, JSON.stringify(f)) : localStorage.removeItem(`vf-flags-${id}`); }
function fixKinds(sc) { return [...(sc.has_clip || sc.video_prompt ? ["clip"] : []), "image", "voice"]; }
function reviewRow(v, sc, i, fl) {
  const f = fl[i];
  // what the viewer sees in this scene: an AI clip (the file is there) or the still picture with a camera move
  const clip = sc.has_clip || sc.clip_maybe;
  return `<div class="rv-row${f ? " flagged" : ""}${clip ? " is-clip" : ""}" data-i="${i}">
    <div class="rv-main">${sc.has_image ? `<button type="button" class="rv-zoom" data-zoom="${i}" title="Phóng to ${clip ? "clip" : "ảnh"} cảnh ${i + 1}"><img alt="" sizes="96px" ${thumbSet(v.id, `images/${String(i).padStart(3, "0")}.png`, v.stamp)}>${clip ? '<i aria-hidden="true">▶</i>' : ""}</button>` : '<span class="rv-ph"></span>'}
      <span class="rv-t">${sc.at != null ? mmss(sc.at) : ""}</span>
      <span class="rv-txt">${sc.has_clip ? '<span class="rv-kind clip">🎞 Clip AI</span>' : sc.clip_maybe ? '<span class="rv-kind clip" title="Video này dựng từ bản cũ, không ghi lại cảnh nào dùng clip và file clip đã bị dọn: cảnh này được lên kế hoạch làm clip AI, nhưng có thể đã thành ảnh tĩnh">🎞 Clip AI?</span>' : '<span class="rv-kind">🖼 Ảnh</span>'}<b>Cảnh ${i + 1}</b> ${esc(sc.narration || "")}</span>
      <button type="button" class="btn small rv-flag" data-flag="${i}" aria-pressed="${!!f}" title="${f ? "Bỏ đánh dấu" : "Đánh dấu cảnh này có lỗi"}">${f ? "Bỏ" : "⚑ Lỗi"}</button></div>
    ${f ? `<div class="rv-fix"><span class="muted">Làm lại:</span>${fixKinds(sc).map((k) => `<label><input type="checkbox" data-what="${k}" ${f.what.includes(k) ? "checked" : ""}> ${FIX_LABEL[k]}</label>`).join("")}
      <label class="rv-ask"><b>Yêu cầu sửa</b><textarea class="rv-note" data-note="${i}" rows="2" maxlength="500" placeholder="Sai gì và muốn sửa thế nào? (vd: có người lạ đi qua, bỏ người đó; mặt bé Na khác các cảnh trước; Thảo phải cầm bát cháo)">${esc(f.note || "")}</textarea></label></div>` : ""}
  </div>`;
}
// A scene seen large: its AI clip playing in a loop, or its picture; ← → (or the buttons) for the scenes around it.
function zoomScene(v, sb, i) {
  document.querySelector("#rv-zoom")?.remove();
  const box = document.createElement("div");
  box.id = "rv-zoom"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true");
  const only = document.querySelector("#rv-list")?.classList.contains("only-clips");
  const ok = (k) => sb.scenes[k]?.has_image && (!only || sb.scenes[k].has_clip || sb.scenes[k].clip_maybe);
  const step = (d) => { let k = i + d; while (k >= 0 && k < sb.scenes.length && !ok(k)) k += d; return k >= 0 && k < sb.scenes.length ? k : -1; };
  const draw = () => {
    const sc = sb.scenes[i], n = String(i).padStart(3, "0");
    const clip = sc.has_clip || sc.clip_maybe;
    // the clip's own file while it is kept; else the scene's stretch of the finished video (what the viewer sees)
    const media = clip && sc.clip_file ? `<video src="/files/${v.id}/motion/${n}.mp4?${v.stamp}" autoplay loop muted playsinline controls></video>`
      : clip && sc.at != null ? `<video data-from="${sc.at}" data-to="${sc.at + sc.dur}" src="/files/${v.id}/final.mp4?${v.stamp}#t=${sc.at.toFixed(2)},${(sc.at + sc.dur).toFixed(2)}" autoplay playsinline controls></video>`
      : `<img alt="Ảnh cảnh ${i + 1}" src="/files/${v.id}/images/${n}.png?${v.stamp}">`;
    box.innerHTML = `<div class="rz-in"><div class="rz-media">${media}</div>
      <div class="rz-cap"><button type="button" class="btn small" data-rz="-1" ${step(-1) < 0 ? "disabled" : ""}>←</button><span><b>Cảnh ${i + 1}</b> · ${sc.has_clip ? "clip AI" : sc.clip_maybe ? "clip AI?" : "ảnh"}${sc.at != null ? ` · ${mmss(sc.at)}` : ""} — ${esc(sc.narration || "")}</span>
      <button type="button" class="btn small" data-rz="1" ${step(1) < 0 ? "disabled" : ""}>→</button><button type="button" class="btn small" data-rz="flag">⚑ Lỗi cảnh này</button><button type="button" class="btn small" data-rz="x" aria-label="Đóng">✕</button></div></div>`;
  };
  const close = () => { box.remove(); document.removeEventListener("keydown", key, true); };
  const go = (d) => { const k = step(d); if (k >= 0) { i = k; draw(); seg(); } };
  const key = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } else if (e.key === "ArrowRight") go(1); else if (e.key === "ArrowLeft") go(-1); };
  box.onclick = (e) => {
    const b = e.target.closest("[data-rz]");
    if (!b) { if (e.target === box) close(); return; }
    const a = b.dataset.rz;
    if (a === "x") return close();
    if (a === "flag") { close(); const f = document.querySelector(`.rv-row[data-i="${i}"] .rv-flag`); if (f && f.getAttribute("aria-pressed") !== "true") f.click(); document.querySelector(`.rv-note[data-note="${i}"]`)?.focus(); return; }
    go(+a);
  };
  document.addEventListener("keydown", key, true);
  const seg = () => {   // a stretch of the finished video: played to its end and stopped
    const vd = box.querySelector("video[data-from]");
    if (!vd) return;
    const to = +vd.dataset.to;
    vd.ontimeupdate = () => { if (vd.currentTime >= to - 0.05) vd.pause(); };
    vd.onplay = () => { if (vd.currentTime >= to - 0.1 || vd.currentTime < +vd.dataset.from - 0.5) vd.currentTime = +vd.dataset.from; };
  };
  draw(); seg(); document.body.appendChild(box); box.querySelector("[data-rz='x']").focus();
}
function reviewPanel(v, sb) {
  const fl = loadFlags(v.id), timed = sb.scenes.some((s) => s.at != null), clips = sb.scenes.filter((s) => s.has_clip || s.clip_maybe).length;
  const only = clips > 0 && localStorage.getItem("vf-rv-only") !== "all";   // the owner reviews the clips first
  return `<div class="card rv" id="rv">
    <video id="rv-video" controls preload="metadata" src="/files/${v.id}/final.mp4?${v.stamp}"></video>
    ${v.status === "review" && v.has_video ? `<div class="rv-approve"><span class="muted">Xem xong, không còn cảnh lỗi?</span>
      ${chOf(v)?.yt_connected ? `<select id="rv-privacy" aria-label="Chế độ khi đăng">${[["private", "Riêng tư"], ["unlisted", "Không công khai"], ["public", "Công khai"]].map(([k, t]) => `<option value="${k}" ${(v.meta.privacy || chOf(v)?.config.privacy || "private") === k ? "selected" : ""}>${t}</option>`).join("")}</select>` : ""}
      <button type="button" class="btn primary" id="rv-approve">✓ Duyệt & đăng</button></div>` : ""}
    <p class="rv-scenes"><a class="btn small" href="#/review/${v.id}?step=final">Duyệt từng cảnh (ảnh lớn, nghe giọng và tiếng động, so với bản trước)</a></p>
    <div class="rv-tools">${timed ? `<span class="muted" id="rv-now"></span>` : '<span class="muted">Video này dựng từ bản cũ nên chưa có mốc giờ của từng cảnh: đánh dấu theo số cảnh bên dưới.</span>'}
      ${clips ? `<div class="seg" id="rv-only" role="group" aria-label="Lọc cảnh"><button type="button" data-only="clip" aria-pressed="${only}">🎞 Chỉ clip AI (${clips})</button><button type="button" data-only="all" aria-pressed="${!only}">Tất cả (${sb.scenes.length})</button></div>` : ""}
      ${timed ? `<button type="button" class="btn small" id="rv-flag-now">⚑ Cảnh đang phát có lỗi</button>` : ""}</div>
    ${timed ? `<div class="muted rv-hint">Bấm một dòng: video phát đúng đoạn của cảnh đó rồi dừng. Bấm ảnh nhỏ để phóng to.</div>` : ""}
    <div class="rv-list${only ? " only-clips" : ""}" id="rv-list">${sb.scenes.map((s, i) => reviewRow(v, s, i, fl)).join("")}</div>
    <div class="rv-bar" id="rv-bar"></div>
    ${chOf(v)?.config.shorts_teaser && chOf(v)?.config.format !== "short" && v.status === "review" ? `<div class="rv-short"><div class="rv-short-head"><b>Shorts của tập</b><span class="muted">${v.has_short ? `Cắt sẵn để bạn xem trước; đăng cùng video${v.meta.teaser_cut?.headline ? ` · hook: “${esc(v.meta.teaser_cut.headline)}”` : ""}` : "Đang cắt hoặc chưa cắt: bấm “Cắt Shorts” (AI chọn đoạn hay nhất)."}</span>
      <button type="button" class="btn small" id="rv-short-cut">${v.has_short ? "Cắt lại (đoạn khác)" : "Cắt Shorts"}</button></div>
      ${v.has_short ? `<video class="rv-short-v" controls preload="metadata" src="/files/${v.id}/teaser.mp4?${Math.round(v.meta.teaser_cut?.at || v.stamp)}"></video>` : ""}</div>` : ""}</div>`;
}
function bindReview(v, sb) {
  const id = v.id, video = $("#rv-video"), list = $("#rv-list");
  // the approve button at the top (the page's own one is below the whole scene list, far down on a phone)
  if ($("#rv-approve")) $("#rv-approve").onclick = () => {
    const pv = $("#rv-privacy"), dp = $("#d-privacy");
    if (pv && dp) dp.value = pv.value;
    $("#d-publish")?.click();
  };
  let fl = loadFlags(id), cur = -1, musicToo = !!localStorage.getItem(`vf-music-${id}`);
  const ok = ["review", "error", "cancelled", "published", "scheduled"].includes(v.status);
  const bar = () => {
    const items = Object.entries(fl).filter(([, f]) => f.what.length);
    const n = (k) => items.filter(([, f]) => f.what.includes(k)).length;
    const parts = ["clip", "image", "voice"].map((k) => n(k) ? `${n(k)} ${FIX_LABEL[k].toLowerCase()}` : "").filter(Boolean);
    const mus = `<label class="rv-rep"><input type="checkbox" id="rv-music" ${musicToo ? "checked" : ""}> Làm lại cả nhạc nền</label>`;
    $("#rv-bar").innerHTML = items.length || musicToo ? `<span><b>${items.length} cảnh đã đánh dấu</b>${parts.length ? ` · làm lại ${parts.join(", ")}` : ""}</span>${mus}
      ${v.youtube_id ? `<label class="rv-rep"><input type="checkbox" id="rv-replace" checked> Xoá bản cũ trên YouTube khi bản mới lên xong</label>` : ""}
      <button type="button" class="btn primary" id="rv-go" ${ok ? "" : "disabled"}>Làm lại các cảnh này</button>${ok ? "" : '<span class="muted">Chờ video chạy xong.</span>'}`
      : `<span class="muted">Xem video; cảnh nào sai thì bấm "⚑ Lỗi" ở cảnh đó (hoặc "Cảnh đang phát có lỗi" khi đang xem). Chỉ những cảnh đánh dấu được làm lại.</span>${mus}`;
    if ($("#rv-go")) $("#rv-go").onclick = send;
    $("#rv-music").onchange = (e) => { musicToo = e.target.checked; localStorage.setItem(`vf-music-${id}`, musicToo ? "1" : ""); bar(); };
  };
  const redraw = (i) => { const row = list.querySelector(`.rv-row[data-i="${i}"]`); row.outerHTML = reviewRow(v, sb.scenes[i], i, fl); if (i === cur) list.querySelector(`.rv-row[data-i="${i}"]`).classList.add("now"); saveFlags(id, fl); bar(); };
  const toggle = (i) => {
    if (fl[i]) delete fl[i];
    else fl[i] = { what: [sb.scenes[i].has_clip ? "clip" : "image"], note: "" };
    redraw(i);
    if (fl[i]) list.querySelector(`.rv-note[data-note="${i}"]`)?.focus();
  };
  const at = (t) => sb.scenes.findIndex((s) => s.at != null && t >= s.at && t < s.at + s.dur);
  if ($("#rv-only")) $("#rv-only").onclick = (e) => {
    const o = e.target.closest("[data-only]")?.dataset.only;
    if (!o) return;
    localStorage.setItem("vf-rv-only", o);
    list.classList.toggle("only-clips", o === "clip");
    $("#rv-only").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.only === o));
  };
  // a row pressed plays that scene's stretch alone and stops at its end (watched closely: a frame loop, not timeupdate)
  let stopAt = null;
  const watchEnd = () => {
    if (stopAt == null) return;
    if (video.paused) { stopAt = null; return; }
    if (video.currentTime >= stopAt) { video.pause(); video.currentTime = stopAt; stopAt = null; return; }
    requestAnimationFrame(watchEnd);
  };
  const playScene = (k) => {
    const sc = sb.scenes[k];
    if (sc?.at == null) return;
    stopAt = sc.at + Math.max(0.3, sc.dur - 0.06);
    video.currentTime = sc.at + 0.02;
    video.play().then(() => requestAnimationFrame(watchEnd)).catch(() => { stopAt = null; });
  };
  video.onseeking = () => { if (stopAt != null && (video.currentTime < stopAt - 30 || video.currentTime > stopAt + 1)) stopAt = null; };   // the owner moved the bar: free play again
  video.ontimeupdate = () => {
    const i = at(video.currentTime);
    if (i === cur) return;
    list.querySelector(".rv-row.now")?.classList.remove("now");
    cur = i;
    if (i < 0) { if ($("#rv-now")) $("#rv-now").textContent = ""; return; }
    const row = list.querySelector(`.rv-row[data-i="${i}"]`);
    row.classList.add("now");   // marked where it is; the list is not scrolled under the owner's eyes
    $("#rv-now").textContent = `Đang phát: cảnh ${i + 1} · ${sb.scenes[i].has_clip ? "clip AI" : sb.scenes[i].clip_maybe ? "clip AI?" : "ảnh"}`;
  };
  if ($("#rv-flag-now")) $("#rv-flag-now").onclick = () => { stopAt = null; const i = at(video.currentTime); if (i < 0) return toast("Chưa tới cảnh nào: bấm phát video trước."); if (!fl[i]) toggle(i); video.pause(); list.querySelector(`.rv-note[data-note="${i}"]`)?.focus(); };
  if ($("#rv-short-cut")) $("#rv-short-cut").onclick = () => act(async () => { await api(`/api/videos/${id}/short/cut`, "POST"); }, "Đang cắt Shorts: khoảng 1 phút, trang tự hiện khi xong.");
  list.onclick = (e) => {
    const z = e.target.closest("[data-zoom]");
    if (z) { video.pause(); return zoomScene(v, sb, +z.dataset.zoom); }
    if (e.target.dataset.flag !== undefined) return toggle(+e.target.dataset.flag);
    if (e.target.closest(".rv-fix")) return;
    const row = e.target.closest(".rv-row");
    if (row) playScene(+row.dataset.i);
  };
  list.onchange = (e) => {
    const row = e.target.closest(".rv-row"), i = row && +row.dataset.i;
    if (!fl[i]) return;
    if (e.target.dataset.what) { const w = new Set(fl[i].what); e.target.checked ? w.add(e.target.dataset.what) : w.delete(e.target.dataset.what); fl[i].what = [...w]; saveFlags(id, fl); bar(); }
  };
  list.oninput = (e) => { const i = e.target.dataset.note; if (i !== undefined && fl[i]) { fl[i].note = e.target.value; saveFlags(id, fl); } };
  async function send() {
    const items = Object.entries(fl).filter(([, f]) => f.what.length).map(([i, f]) => ({ i: +i, what: f.what, note: f.note || "" }));
    if (!items.length && !musicToo) return;
    const replace = !!$("#rv-replace")?.checked, ch = chOf(v);
    const rented = Object.values(ch?.config?.where || {}).includes("rent");
    if (!(await sure(`Làm lại ${[items.length ? `${items.length} cảnh đã đánh dấu` : "", musicToo ? "nhạc nền" : ""].filter(Boolean).join(" và ")} rồi dựng lại video?\n\n`
      + "• Chỉ những phần bạn tích được làm lại; cảnh có ghi chú thì AI viết lại mô tả theo ghi chú trước.\n"
      + (rented ? "• Kênh dùng máy GPU thuê: sẽ thuê máy cho các clip/ảnh/giọng này (khoảng 10 phút khởi động + vài phút mỗi clip).\n" : "")
      + (v.youtube_id ? `• YouTube không cho thay file của video đã đăng: bản mới được đăng thành video mới${replace ? ", bản cũ bị XOÁ sau khi bản mới lên xong (mất lượt xem và bình luận của bản cũ)" : ", bản cũ được giữ"}.` : "• Dựng xong video quay về chờ bạn xem lại."),
      "Làm lại", replace && !!v.youtube_id))) return;
    act(async () => {
      // the player lets go of final.mp4 first: Windows does not let it be deleted while it is being read
      try { video.pause(); video.removeAttribute("src"); video.load(); } catch {}
      await new Promise((ok) => setTimeout(ok, 400));
      await api(`/api/videos/${id}/fix`, "POST", { items, replace, music: musicToo });
      fl = {}; saveFlags(id, fl); localStorage.removeItem(`vf-music-${id}`);
      await pollVideos(); await drawDetail();
    }, "Đã đưa vào hàng đợi: làm lại các cảnh đã đánh dấu.");
  }
  bar();
}
// --- the AI clips while the video is still being made: each shown as it is done, flagged at once ------------------
// A clip flagged while the clip step runs is made again right away on the same machine (a rented GPU is still up); one
// flagged later is kept here for the finished video's review ("Xem & báo lỗi").
let clipsAt = 0, clipPick = null, clipPickVid = null;
const CLIP_STAGES = ["clips", "thumbnail", "sound", "render"];
function clipPanel(v) {
  return `<div class="card cl" id="cl"><div class="head"><h2>Clip AI đã làm <span class="muted" id="cl-n"></span></h2></div>
    <div class="muted" id="cl-hint"></div>
    <div id="cl-view" hidden><video id="cl-video" controls loop muted playsinline preload="auto"></video>
      <div class="cl-act"><b id="cl-title"></b><input id="cl-note" maxlength="300" placeholder="Lỗi gì? (vd: có người lạ đi qua, mặt khác đi)">
        <button type="button" class="btn danger" id="cl-flag">⚑ Clip này lỗi</button><button type="button" class="btn" id="cl-unflag" hidden>Bỏ đánh dấu</button></div></div>
    <div class="cl-grid" id="cl-grid"><div class="skeleton" style="height:70px"></div></div></div>`;
}
async function loadClips(id) {
  clipsAt = Date.now();
  let r;
  try { r = await api(`/api/videos/${id}/clips`); } catch { return; }
  if (openVideo !== id || !$("#cl")) return;
  const late = loadFlags(id);
  $("#cl-n").textContent = `(${r.clips.filter((c) => !c.redo).length}/${r.wanted})`;
  $("#cl-hint").textContent = r.open
    ? "Bấm vào clip để xem. Clip sai thì bấm ⚑: trong lúc còn đang làm clip, nó được làm lại ngay trên máy đang chạy (không phải thuê lại máy)."
    : "Bước làm clip đã xong: clip đánh dấu bây giờ được ghi lại, làm lại sau khi video dựng xong (ở phần Xem & báo lỗi).";
  $("#cl-grid").dataset.open = r.open ? "1" : "";
  $("#cl-grid").innerHTML = r.clips.length ? r.clips.map((c) => {
    const tag = c.redo ? '<span class="cl-tag busy">đang làm lại</span>' : c.flag != null ? '<span class="cl-tag bad">⚑ chờ làm lại</span>'
      : late[c.i]?.what?.includes("clip") ? '<span class="cl-tag bad">⚑ sửa sau khi dựng</span>' : c.remade ? '<span class="cl-tag ok">đã làm lại</span>' : "";
    return `<button type="button" class="cl-tile${clipPick === c.i ? " on" : ""}" data-ci="${c.i}" data-t="${c.t}" ${c.redo ? "disabled" : ""} title="${esc(c.narration)}">
      <img alt="" sizes="(max-width: 700px) 30vw, 160px" ${thumbSet(id, `images/${String(c.i).padStart(3, "0")}.png`, c.t)}><span class="cl-n">Cảnh ${c.i + 1}</span>${tag}</button>`;
  }).join("") : '<div class="muted">Chưa có clip nào xong.</div>';
  $("#cl-grid").onclick = (e) => { const b = e.target.closest(".cl-tile"); if (b && !b.disabled) pickClip(id, +b.dataset.ci, b.dataset.t, r.clips.find((c) => c.i === +b.dataset.ci)); };
}
function pickClip(id, i, t, c) {
  clipPick = i; clipPickVid = id;
  document.querySelectorAll(".cl-tile").forEach((b) => b.classList.toggle("on", +b.dataset.ci === i));
  $("#cl-view").hidden = false;
  const vEl = $("#cl-video");
  vEl.src = `/files/${id}/motion/${String(i).padStart(3, "0")}.mp4?${t}`;
  vEl.play().catch(() => {});
  $("#cl-title").textContent = `Cảnh ${i + 1}: ${c?.narration || ""}`;
  const late = loadFlags(id), flagged = c?.flag != null || late[i]?.what?.includes("clip");
  $("#cl-note").value = c?.flag || late[i]?.note || "";
  $("#cl-flag").textContent = flagged ? "Lưu ghi chú" : "⚑ Clip này lỗi";
  $("#cl-unflag").hidden = !flagged;
  const send = async (off) => {
    const note = $("#cl-note").value.trim();
    try {
      const r = await api(`/api/videos/${id}/clip_flag`, "POST", { i, note, off });
      const fl = loadFlags(id);
      if (off) { if (fl[i]) { fl[i].what = fl[i].what.filter((w) => w !== "clip"); if (!fl[i].what.length) delete fl[i]; } }
      else if (!r.now) fl[i] = { what: [...new Set([...(fl[i]?.what || []), "clip"])], note: note || fl[i]?.note || "" };
      saveFlags(id, fl);
      toast(off ? "Đã bỏ đánh dấu." : r.now ? `Cảnh ${i + 1}: sẽ làm lại ngay trên máy đang chạy.` : `Cảnh ${i + 1}: đã ghi lại, làm lại sau khi video dựng xong.`, 5000);
      loadClips(id);
      if (!off) { $("#cl-flag").textContent = "Lưu ghi chú"; $("#cl-unflag").hidden = false; }
      else { $("#cl-flag").textContent = "⚑ Clip này lỗi"; $("#cl-unflag").hidden = true; }
    } catch (e) { toast(e.message, 6000, true); }
  };
  $("#cl-flag").onclick = () => send(false);
  $("#cl-unflag").onclick = () => send(true);
}
async function drawDetail() {
  if (!openVideo) return;  // the dialog was closed while an action was still running
  const v = await api(`/api/videos/${openVideo}`);
  if (v.id !== openVideo) return;  // another video was opened (or the dialog closed) while this one loaded
  const ch = S.channels.find((c) => c.id === v.channel_id);
  const sb = v.storyboard;
  const [label, cls] = STATUS[v.status] || [v.status, ""];
  const editable = ["review", "error", "cancelled", "script_review", "refs"].includes(v.status);
  const isSub = !!(sb?.vietsub || v.meta.source);  // a subtitled foreign video: no script, scenes or music of its own
  const scriptStage = v.status === "script_review", refsStage = v.status === "refs", musicStage = v.status === "music";
  // a video already on air (or set to go on air): the window is its link; the rest is one click away, under "Nâng cao"
  const onAir = ["published", "scheduled"].includes(v.status) && !!(v.youtube_id || v.meta.fb);
  // a rendered video: the window opens on watching it and flagging the scenes that are wrong; the full editor is folded
  const review = v.has_video && !!sb && !isSub && !scriptStage && !refsStage && !musicStage;
  const fold = onAir || review;
  // a video stopped before a step: its approve / run card above the fold, never shut inside "Sửa chi tiết" (the owner,
  // 2026-12-14, on the 4090: "cuộn hết cỡ k thấy nút duyệt")
  const stopsUp = fold && v.status === "gate";
  // being made, with its AI clips under way or done: they are shown as they come, to be flagged before the render
  const clipStage = !review && !!sb && ["running", "queued"].includes(v.status) && CLIP_STAGES.includes(v.stage || "") && sb.scenes.some((s) => s.video_prompt);
  modalDirty = false;
  lastLog = v.logs.length ? v.logs[v.logs.length - 1].id : 0;
  const scenes = sb ? sb.scenes.map((s, i) => `
    <div class="scene" data-i="${i}">
      <div>${s.has_image ? `<img alt="" sizes="(max-width: 640px) 90vw, 240px" ${thumbSet(v.id, `images/${String(i).padStart(3, "0")}.png`, v.stamp)}>` : '<div class="ph"></div>'}
        ${s.has_audio ? `<audio controls preload="none" style="width:200px;margin-top:6px" src="/files/${v.id}/audio/${String(i).padStart(3, "0")}.wav?${v.stamp}"></audio>` : ""}</div>
      <div><label>Cảnh ${i + 1}${s.chapter ? " · " + esc(s.chapter) : ""}: lời hiện trên phụ đề</label><textarea class="s-narr" rows="2">${esc(s.narration)}</textarea>
        <label>Lời giọng đọc${s.has_clip ? ' <span class="badge ok">có clip</span>' : ""}</label><textarea class="s-spoken" rows="2">${esc(s.spoken)}</textarea>
        ${feelRow(s)}
        <textarea class="s-prompt" hidden>${esc(s.image_prompt)}</textarea><input class="s-video" hidden value="${esc(s.video_prompt || "")}">
        <div class="row" style="margin-top:6px"><select class="s-motion fit" aria-label="Chuyển động khung hình" title="Chuyển động khung hình">${MOTIONS.map((m) => `<option value="${m}" title="${MOTION_TIP[m]}" ${m === s.motion ? "selected" : ""}>${MOTION_ICON[m]}</option>`).join("")}</select>
          <button class="btn small fit" data-save="${i}" ${editable ? "" : "disabled"}>Lưu cảnh</button>
          ${scriptStage ? `<button class="btn small fit danger" data-drop="${i}">Xoá cảnh</button>` : `<button class="btn small fit" data-regen="${i}" ${editable ? "" : "disabled"}>Sinh lại ảnh</button>
          <label class="btn small fit" style="margin:0;color:var(--text)" ${editable ? "" : "hidden"}>Dùng ảnh của tôi<input type="file" accept="image/*" class="sr-only s-own" data-own="${i}"></label>`}<span></span></div></div>
    </div>`).join("") : '<div class="muted">Chưa có kịch bản.</div>';
  const sameModalVid = $("#modal-box").dataset.vid === String(v.id);
  const prevModalScroll = sameModalVid ? $("#modal").scrollTop : 0;
  const typedFb = sameModalVid ? $("#f-text")?.value || "" : "";
  $("#modal-box").dataset.vid = v.id;
  $("#modal-box").innerHTML = `
    <div class="d-xbar"><button class="btn d-x" id="d-close" aria-label="Đóng">✕</button></div>
    <div class="row d-head" style="margin-bottom:12px"><h2 style="margin:0">${esc(v.title || v.topic || "(AI đang chọn chủ đề)")}</h2>
      <span class="fit"><span class="badge ${cls}" id="d-status">${label}</span></span>
      <a class="btn small fit" href="#/duyet/${v.id}" title="Mọi ảnh và clip đang chờ bạn duyệt, từng cái một: vuốt trái duyệt, vuốt phải báo lỗi">Duyệt nhanh</a></div>
    ${v.error ? note(`<span class="err">${esc(v.error)}</span>`, "warn") : ""}
    ${onAir ? `<div class="card d-air"><div class="row" style="align-items:center;gap:12px">
        ${v.youtube_id ? `<a class="btn primary" href="https://youtu.be/${esc(v.youtube_id)}" target="_blank" rel="noopener">▶ Xem trên YouTube</a>` : ""}
        ${v.meta.fb?.url || v.meta.fb?.permalink ? `<a class="btn" href="${esc(v.meta.fb.url || v.meta.fb.permalink)}" target="_blank" rel="noopener">Xem trên Facebook</a>` : ""}
        ${v.youtube_id ? `<button type="button" class="btn" id="d-copy" data-link="https://youtu.be/${esc(v.youtube_id)}">Chép link</button>` : ""}
        <span class="muted">${v.status === "scheduled" ? `Đã hẹn giờ công khai${v.publish_at ? `: ${new Date(v.publish_at).toLocaleString()}` : ""}.` : "Video đã lên sóng."}${v.meta.stats ? ` ${nf(v.meta.stats.viewCount)} lượt xem · ${nf(v.meta.stats.likeCount)} thích · ${nf(v.meta.stats.commentCount)} bình luận.` : ""}</span></div>
        ${v.youtube_id ? `<div class="muted" style="margin-top:8px;user-select:all">https://youtu.be/${esc(v.youtube_id)}</div>` : ""}</div>` : ""}
    ${review ? reviewPanel(v, sb) : ""}
    ${clipStage ? clipPanel(v) : ""}
    ${stopsUp ? gateCard(v) + (!isSub && v.meta.steps ? '<div id="d-steps"></div>' : "") : ""}
    ${fold ? `<details class="d-adv" id="d-adv" ${advOpen === v.id ? "open" : ""}><summary>Sửa chi tiết: kịch bản từng cảnh, tiêu đề và mô tả, ảnh bìa, nhạc, đăng lại, bình luận, nhật ký</summary>` : ""}
    ${scriptStage ? `<div class="card"><b>Kịch bản đang chờ duyệt.</b> Đọc và sửa các cảnh bên dưới (nhớ bấm "Lưu cảnh"), rồi cho chạy tiếp. Chưa có giọng đọc hay ảnh nào được tạo.
      <div class="row" style="margin-top:8px"><button class="btn primary fit" id="d-approve">Duyệt kịch bản & chạy tiếp</button><button class="btn fit danger" id="d-rewrite2">Viết lại kịch bản khác</button><span></span></div>
${S.ai.writer.ready ? `      <h3>Hoặc trả lại cho AI viết lại theo ý bạn</h3>
      <label for="f-text">Góp ý (ví dụ: mở đầu mạnh hơn, bỏ đoạn về giá, thêm ví dụ ở Osaka)</label><textarea id="f-text" rows="3"></textarea>
      <label for="f-files" style="margin-top:8px">Ảnh đính kèm cho AI xem (tuỳ chọn, tối đa 6: ảnh sản phẩm, ảnh chụp tài liệu, ảnh mẫu...)</label><input id="f-files" type="file" accept="image/*" multiple>
      <div class="row" style="margin-top:8px"><button class="btn fit" id="f-send">Gửi góp ý, AI viết lại</button><span class="muted">Các chỉnh sửa tay chưa lưu ở các cảnh bên dưới sẽ được lưu trước khi gửi.</span></div>
      ` : `<div class="muted" style="margin-top:8px">Muốn gửi góp ý cho AI viết lại: hãy cấu hình AI viết kịch bản ở trang Cài đặt hoặc trang Bắt đầu. Hiện bạn vẫn sửa tay được từng cảnh bên dưới.</div>`}
      ${(v.meta.feedback_log || []).length ? `<div class="muted" style="margin-top:8px">Góp ý đã gửi: ${v.meta.feedback_log.map((f) => "“" + esc(f.slice(0, 120)) + "”").join(" · ")}</div>` : ""}</div>` : ""}
    ${stopsUp ? "" : gateCard(v) + (!isSub && v.meta.steps ? '<div id="d-steps"></div>' : "")}
    ${!isSub && sb ? `<details class="card dv-fold" data-fold="cast"><summary class="dv-sum"><span>${uiArt("note_info", "dv-art")}Nhân vật của tập</span><small class="muted" id="d-cast-n"></small></summary><div id="d-cast"></div></details>` : ""}
    ${musicStage ? `<div class="card"><b>Duyệt nhạc trước khi dựng</b>
      <div class="muted">Đoạn thử gồm 45 giây đầu và 40 giây giữa video: giọng, nhạc ở mức hiện tại (${(v.meta.music_db ?? 0) >= 0 ? "+" : ""}${v.meta.music_db ?? "mức kênh"}${v.meta.music_db != null ? " dB" : ""}) và tiếng động, như video sẽ dựng.</div>
      <audio controls preload="auto" style="width:100%;margin-top:10px" src="/files/${v.id}/music_check.mp3?${v.stamp}"></audio>
      <div class="row" style="margin-top:10px;gap:8px;flex-wrap:wrap"><button class="btn primary fit" data-mus="music_ok">Duyệt, dựng video</button><button class="btn fit" data-mus="music_up">Nhạc to hơn</button><button class="btn fit" data-mus="music_down">Nhạc nhỏ hơn</button><button class="btn fit" data-mus="new_music">Nhạc khác</button></div></div>` : ""}
    ${refsStage ? `<div class="card"><b>Trước khi sinh ảnh: bạn có muốn đưa ảnh tham khảo không?</b>
      <div class="muted">Giọng đọc đã xong. Có hai cách dùng ảnh của bạn: (1) tải ảnh tham khảo ở đây, AI sẽ xem và cho mọi ảnh sinh ra theo đúng phong cách, màu sắc, nhân vật đó; (2) ở từng cảnh bên dưới bấm "Dùng ảnh của tôi" để đặt thẳng ảnh của bạn vào cảnh đó.</div>
      <div id="r-list" style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">${(v.refs || []).map((n) => `<span style="position:relative"><img src="/files/${v.id}/refs/${encodeURIComponent(n)}" alt="Ảnh tham khảo" style="height:84px;border-radius:6px;display:block"><button class="btn small" data-rmref="${esc(n)}" aria-label="Bỏ ảnh tham khảo này" style="position:absolute;top:2px;right:2px;min-height:24px;padding:0 6px">×</button></span>`).join("")}</div>
      <label for="r-files" style="margin-top:8px">Thêm ảnh tham khảo (tối đa 6)</label><input id="r-files" type="file" accept="image/*" multiple>
      <div class="row" style="margin-top:10px"><button class="btn primary fit" id="r-go">${(v.refs || []).length ? "Dùng các ảnh này và sinh ảnh" : "Không cần, sinh ảnh luôn"}</button><span class="muted">Muốn bỏ qua bước hỏi này cho mọi video: tắt trong Thiết lập kênh.</span></div></div>` : ""}
    <div class="two">
      <div class="card">${review ? "" : v.has_video ? `<video controls src="/files/${v.id}/final.mp4?${v.stamp}"></video>` : v.meta.files_purged ? '<div class="muted">Đã dọn file để nhẹ ổ (video vẫn còn trên YouTube). Muốn có lại file thì bấm "Dựng lại".</div>' : ["running", "queued", "uploading"].includes(v.status) ? "" : '<div class="muted">Video chưa dựng xong.</div>'}
        ${["running", "uploading"].includes(v.status) ? `<div class="muted" id="d-prog-label" style="margin-top:8px">${progLabel(v)}</div><div class="bar"><i id="d-prog-bar" style="width:${Math.round((v.progress || 0) * 100)}%"></i></div>` : ""}
        <div class="row" style="margin-top:10px">
          <button class="btn primary fit" id="d-publish" ${v.status === "review" && v.has_video ? "" : "disabled"}>${pubLabel(ch, v)}</button>
          ${v.status === "review" && v.has_video && ch?.yt_connected && ch?.fb?.connected ? `<span class="row" style="gap:10px;flex:0 0 auto"><label class="fit" style="margin:0"><input type="checkbox" id="d-to-yt" checked> YouTube</label><label class="fit" style="margin:0"><input type="checkbox" id="d-to-fb" ${v.meta.fb?.video_id ? "disabled" : ch.config.fb_publish !== false ? "checked" : ""}> Facebook${v.meta.fb?.video_id ? " (đã đăng rồi)" : ""}</label></span>` : ""}
          ${v.status === "review" && v.has_video && ch?.yt_connected ? `<select id="d-privacy" class="fit" aria-label="Chế độ khi đăng">${[["private", "Riêng tư"], ["unlisted", "Không công khai"], ["public", "Công khai"]].map(([k, t]) => `<option value="${k}" ${(v.meta.privacy || ch.config.privacy || "private") === k ? "selected" : ""}>${t}</option>`).join("")}</select>` : ""}
          <button class="btn fit" id="d-rerender" ${isSub ? "hidden" : ""} ${editable && !scriptStage && !refsStage ? "" : "disabled"}>Dựng lại (áp dụng chỉnh sửa)</button>
          ${v.youtube_id || v.meta.fb || v.meta.youtube_before?.length || v.meta.fb_before?.length ? `<button class="btn fit" id="d-reup" ${["review", "published", "scheduled"].includes(v.status) && v.has_video ? "" : "disabled"} title="Tải bản dựng hiện tại lên thành video mới; có thể xoá bản cũ">Đăng lại</button>` : ""}
          <button class="btn fit" id="d-revoice" ${isSub || !sb ? "hidden" : ""} ${["review", "error", "cancelled", "published", "scheduled"].includes(v.status) ? "" : "disabled"} title="Đọc lại toàn bộ lời bằng engine và giọng đang đặt cho kênh; ảnh, nhạc, kịch bản giữ nguyên">Đọc lại giọng</button>
          <button class="btn fit" id="d-rebuild" ${isSub || !sb ? "hidden" : ""} ${["review", "error", "cancelled", "published", "scheduled"].includes(v.status) ? "" : "disabled"} title="Vẽ lại toàn bộ ảnh, clip và ảnh bìa theo phong cách hiện tại của kênh (khung gần, clip mọi cảnh, logo); kịch bản, giọng, tiếng động, nhạc giữ nguyên">Dựng lại hình</button>
          <button class="btn fit" id="d-music" ${isSub ? "hidden" : ""} ${editable && !scriptStage && !refsStage ? "" : "disabled"}>Đổi nhạc nền</button>
          <button class="btn fit danger" id="d-rewrite" ${isSub ? "hidden" : ""} ${editable ? "" : "disabled"}>Viết lại từ đầu</button>
          ${v.has_video && !["running", "uploading", "queued"].includes(v.status) ? `<button class="btn fit" id="d-purge" title="Xoá file nặng để nhẹ ổ, giữ video trong danh sách">Dọn file</button>` : ""}<span></span></div>
        <div class="muted" style="margin-top:8px">${ch?.yt_connected ? `Đăng lên: <b>${esc(ch.yt_title || "")}</b>${ch.fb?.connected && ch.config.fb_publish !== false ? ` và Trang Facebook <b>${esc(ch.fb.page_name || "")}</b>` : ""} · chế độ <b>${esc(({ private: "Riêng tư (chỉ bạn xem được)", unlisted: "Không công khai (ai có link mới xem được)", public: "Công khai" })[ch.config.privacy] || ch.config.privacy)}</b>` : "Kênh chưa kết nối YouTube: mở trang của kênh và bấm Kết nối YouTube. Bạn vẫn có thể tải file final.mp4 về."}
          ${v.meta.delete_old && (v.meta.youtube_before?.length || v.meta.fb_before?.length) ? ` · <b style="color:var(--danger,#e5484d)">Đăng xong sẽ xoá bản cũ</b> (muốn giữ: bấm "Đăng lại" và chọn giữ)` : ""}
          ${v.has_video ? ` · <a href="/files/${v.id}/final.mp4" download="video_${v.id}.mp4">Tải video</a> · <a href="/files/${v.id}/subs.srt" download>Tải phụ đề</a>` : ""}${v.has_thumb ? ` · <a href="/files/${v.id}/thumbnail.jpg" download="banner_${v.id}.jpg">Tải ảnh bìa</a>` : ""}${(v.short_files || []).map((n, i) => ` · <a href="/files/${v.id}/${n}" download="short${i + 1}_${v.id}.mp4">Tải Short ${i + 1}</a>`).join("")} · <button type="button" class="linkish" data-openfolder-vid="${v.id}">Mở thư mục</button></div>
        ${costSummary(v.meta.cost, !isSub && !["review", "scheduled", "published"].includes(v.status))}
      </div>
      <details class="card dv-fold" data-fold="title"><summary class="dv-sum"><span>${uiArt("fold_title", "dv-art")}Tiêu đề &amp; mô tả</span></summary>
        <label>Tiêu đề</label><input id="d-title" value="${esc(v.title)}" maxlength="100">
        ${sb?.title_options?.length ? `<div class="chips" id="d-titles">${[sb.title, ...sb.title_options].filter((t, i, a) => t && a.indexOf(t) === i).map((t) => `<div class="chip"><button class="btn small" data-title="${esc(t)}">Dùng</button><span>${esc(t)}</span></div>`).join("")}</div>` : ""}
        <label style="margin-top:8px">Mô tả</label><textarea id="d-desc" rows="5">${esc(v.meta.description || "")}</textarea>
        ${v.meta.chapters ? `<label style="margin-top:8px">Mốc chương (tự nối vào cuối mô tả khi đăng)</label><pre class="log" style="max-height:120px">${esc(v.meta.chapters)}</pre>` : ""}
        <label style="margin-top:8px">Từ khoá / tags (cách nhau bằng dấu phẩy)</label><textarea id="d-tags" rows="2">${esc((v.meta.tags || []).join(", "))}</textarea>
        <label style="margin-top:8px">Hẹn giờ công khai (để trống = theo cấu hình kênh)</label><input id="d-when" type="datetime-local" value="${isoToLocal(v.publish_at)}">
        <div class="row" style="margin-top:10px"><button class="btn fit" id="d-save">Lưu thông tin</button><button class="btn fit" id="d-seo" ${sb ? "" : "disabled"}>AI viết lại tiêu đề, mô tả, từ khoá</button>${v.youtube_id ? '<button class="btn fit" id="d-yt">Cập nhật lên YouTube</button>' : ""}<span></span></div>
      </details>
    </div>
    ${v.research ? `<div class="card"><h2>${v.research.startsWith("DÀN Ý") ? "Dàn ý AI nghĩ cho tập này" : "Tài liệu AI đã tìm hiểu"}</h2>
      <div class="muted">AI viết kịch bản dựa trên nội dung dưới đây. Bạn có thể sửa, bổ sung hoặc xoá bớt; bấm "Lưu thông tin" để lưu. Khi bạn gửi góp ý cho AI viết lại, nó dùng bản đã sửa này.</div>
      <label for="d-research" class="sr-only">Tài liệu nghiên cứu</label><textarea id="d-research" rows="9" style="margin-top:8px">${esc(v.research)}</textarea></div>` : ""}
    <details class="card dv-fold" data-fold="cover"><summary class="dv-sum"><span>${uiArt("fold_cover", "dv-art")}Ảnh bìa</span></summary>
      <div class="two">
      <div>${v.has_thumb ? `<img class="thumb" style="background:none" src="/files/${v.id}/thumbnail.jpg?${v.stamp}"><div style="margin-top:6px"><a class="btn small" href="/files/${v.id}/thumbnail.jpg" download="thumbnail_${v.id}.jpg">Tải ảnh bìa</a></div>` : '<div class="muted">Chưa có.</div>'}</div>
      <div><label>Chữ trên thumbnail (mỗi dòng một dòng chữ, tối đa 3)</label><textarea id="t-lines" rows="3">${esc((sb?.thumbnail_lines || []).join("\n"))}</textarea>
        <label style="margin-top:8px">Cụm từ tô màu nổi bật</label><input id="t-hl" value="${esc(sb?.thumbnail_highlight || "")}">
        <label style="margin-top:8px" hidden>Mô tả ảnh nền</label><textarea id="t-prompt" rows="2" hidden>${esc(sb?.thumbnail_prompt || "")}</textarea>
        <div class="row" style="margin-top:8px"><button class="btn fit" id="t-text" ${sb ? "" : "disabled"}>Cập nhật chữ</button><button class="btn fit" id="t-bg" ${sb ? "" : "disabled"}>${isSub ? "Lấy khung hình khác" : "Sinh lại ảnh nền"}</button><span></span></div>
        <div class="row" style="margin-top:6px"><button class="btn primary fit" id="t-redo" ${sb ? "" : "disabled"}>${isSub ? "Tạo lại thumbnail (chữ mới + khung hình khác)" : "Tạo lại thumbnail (AI thiết kế lại từ đầu)"}</button>${v.youtube_id && v.has_thumb ? '<button class="btn fit" id="t-yt">Cập nhật ảnh bìa lên YouTube</button>' : ""}<span></span></div>
        <div class="row" style="margin-top:6px"><span class="muted" style="flex:none">Vị trí chữ:</span>${(chOf(v)?.config.format === "short" ? [["top", "Trên"], ["bottom", "Dưới"]] : [["left", "Trái"], ["right", "Phải"], ["bottom", "Dưới"]]).map(([k, t]) => `<button class="btn small fit" data-tlayout="${k}" ${sb ? "" : "disabled"}>${t}</button>`).join("")}<span></span></div></div>
    </div></details>
    ${sb?.review ? `<details class="card dv-fold" data-fold="aireview"><summary class="dv-sum"><span>${uiArt("note_review", "dv-art")}AI chấm kịch bản <span class="badge ${sb.review.score >= 8 ? "ok" : sb.review.score >= 6 ? "warn" : "bad"}">${Number(sb.review.score) || 0}/10</span></span></summary>
      <div>${esc(sb.review.summary)}</div><div class="muted" style="margin-top:4px">${sb.review.revised ? "Người viết đã sửa theo các góp ý mức cao và vừa dưới đây." : sb.review.verdict === "approve" ? "Không cần sửa." : ""}</div>
      ${sb.review.issues.map((i) => `<div class="issue"><span class="badge ${i.severity === "high" ? "bad" : i.severity === "medium" ? "warn" : ""}">${i.severity === "high" ? "Nặng" : i.severity === "medium" ? "Vừa" : "Nhẹ"}</span> <b>${Number(i.scene) >= 0 ? "Cảnh " + (Number(i.scene) + 1) : "Tổng thể"}</b>: ${esc(i.problem)}<div class="muted">Cách sửa: ${esc(i.fix)}</div></div>`).join("")}
      ${sb.review.fact_checks?.length ? `<h3>Cần bạn kiểm chứng trước khi đăng</h3><ul style="margin:0;padding-left:20px">${sb.review.fact_checks.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>` : ""}</details>` : ""}
    ${isSub ? `<div class="card" id="d-subs"><div class="head"><h2>Phụ đề</h2><span class="muted" id="d-subs-info"></span></div><div class="muted">Sửa bản dịch từng dòng rồi bấm "Lưu và ghép lại phụ đề". Dòng chỉ có dấu <b>+</b> là phần tiếp của câu ở dòng trên (một câu dịch trọn, hiện và đọc liền qua các dòng đó); muốn tách ra thì gõ chữ vào dòng đó. Video nguồn và phần nhận dạng lời nói được giữ, chỉ ghép lại phụ đề.</div><div id="d-subs-list" class="subs-list"><div class="skeleton" style="height:80px"></div></div><div class="row" style="margin-top:10px"><button class="btn primary fit" id="d-subs-save" ${editable ? "" : "disabled"}>Lưu và ghép lại phụ đề</button>${v.meta.source?.url ? `<a class="btn fit" href="${esc(v.meta.source.url)}" target="_blank" rel="noopener">Mở video gốc</a>` : ""}<span></span></div></div><div id="d-scenes" hidden></div>`
      : `<div class="card"><h2>Kịch bản & cảnh ${sb ? `(${sb.scenes.length})` : ""}</h2><div class="muted">Sửa cảnh rồi bấm "Dựng lại": chỉ phần thay đổi được làm lại.</div><div id="d-scenes">${scenes}</div></div>`}
    ${ch?.fb?.connected && (v.has_video || v.meta.fb) ? `<div class="card" id="d-fb"><div class="head"><h2>Facebook</h2></div><div id="d-fb-body"><div class="skeleton" style="height:50px"></div></div></div>` : ""}
    ${v.youtube_id || v.meta.fb ? `<div class="card" id="d-cmt"><div class="head"><h2>Bình luận</h2><span class="muted" id="d-cmt-info"></span><span class="spacer"></span><button class="btn small" id="d-cmt-scan">Đọc bình luận & để AI trả lời</button></div><div id="d-cmt-list"><div class="skeleton" style="height:60px"></div></div></div>` : ""}
    <details class="card dv-fold" data-fold="log"><summary class="dv-sum"><span>${uiArt("fold_log", "dv-art")}Nhật ký</span></summary><pre class="log" id="d-log">${esc(v.logs.map((l) => l.msg).join("\n"))}</pre></details>${fold ? "</details>" : ""}`;
  const id = v.id;
  if (["running", "queued", "uploading"].includes(v.status)) $("#d-publish")?.closest(".row")?.querySelectorAll("button:disabled").forEach((b) => { b.hidden = true; });
  document.querySelectorAll("details.dv-fold").forEach((d) => {
    d.open = dvOpen.has(d.dataset.fold);
    d.ontoggle = () => { if (d.open) dvOpen.add(d.dataset.fold); else dvOpen.delete(d.dataset.fold); };
  });
  if (review) bindReview(v, sb);
  if (clipStage) { if (clipPickVid !== id) clipPick = null; loadClips(id); }
  if ($("#d-adv")) $("#d-adv").ontoggle = (e) => { advOpen = e.target.open ? v.id : advOpen === v.id ? null : advOpen; };  // stays as it was left when the window redraws
  if ($("#d-copy")) $("#d-copy").onclick = async (e) => { try { await navigator.clipboard.writeText(e.currentTarget.dataset.link); toast("Đã chép link YouTube."); } catch { toast("Không chép được: hãy bôi đen dòng link bên dưới.", 0, true); } };
  $("#d-close").onclick = closeModal;
  if (isSub) loadSubs(id);
  loadEstimate($("#d-est"), `/api/videos/${id}/estimate`);
  stepsShown = stepWaitKey(v);
  loadSteps(id, v);
  loadCast(id);
  if (v.youtube_id || v.meta.fb) loadComments(id, ch);
  if ($("#d-fb")) loadFacebook(v, ch);
  if (typedFb && $("#f-text")) $("#f-text").value = typedFb;
  const keep = async () => { if (editable) await saveAll(); else if ($("#d-title")) await saveMeta(); };  // nothing typed is lost by an action that redraws the window
  const saveMeta = () => api(`/api/videos/${id}`, "PUT", { title: $("#d-title").value, description: $("#d-desc").value, tags: $("#d-tags").value.split(","), publish_at: localToIso($("#d-when").value), ...($("#d-research") ? { research: $("#d-research").value } : {}) });
  $("#d-save").onclick = () => act(saveMeta, "Đã lưu.");
  $("#d-seo").onclick = async () => { if (await sure("AI sẽ viết lại tiêu đề, mô tả và từ khoá của video này (thay nội dung đang có). Tiếp tục?", "Viết lại", true)) act(async () => { toast("AI đang viết lại...", 8000); if (editable) { await saveSubs(); await saveAllScenes(); } await api(`/api/videos/${id}/metadata/redo`, "POST"); await pollVideos(); await drawDetail(); }, "Đã viết lại. Xem và sửa nếu cần."); };
  if ($("#d-yt")) $("#d-yt").onclick = () => act(async () => { await saveMeta(); await api(`/api/videos/${id}/metadata/youtube`, "POST"); }, "Đã cập nhật tiêu đề, mô tả, từ khoá trên YouTube.");
  if ($("#d-titles")) $("#d-titles").onclick = (e) => { if (e.target.dataset.title) $("#d-title").value = e.target.dataset.title; };
  ["#d-to-yt", "#d-to-fb"].forEach((k) => { if ($(k)) $(k).onchange = () => { $("#d-publish").textContent = pubLabel(ch, v); }; });
  $("#d-publish").onclick = () => act(async () => {
    // the question says everything this button will do: where, when, who can see it, and what it deletes
    const when = $("#d-when")?.value, pv = $("#d-privacy")?.value || ch?.config.privacy, boxes = !!$("#d-to-yt");
    const ytToo = boxes ? $("#d-to-yt").checked : !!ch?.yt_connected, fbToo = boxes ? $("#d-to-fb").checked : ch?.fb?.connected && ch.config.fb_publish !== false && !v.meta.fb?.video_id;
    if (!ytToo && !fbToo) throw new Error("Chọn ít nhất một nơi để đăng: YouTube hoặc Facebook.");
    const q = `Bạn đã xem video và muốn đăng lên ${[ytToo && "YouTube", fbToo && "Facebook"].filter(Boolean).join(" và ")}?\n\n`
      + (when ? `• Hẹn giờ công khai: ${new Date(when).toLocaleString()}.` : ch?.config.publish_time ? `• Công khai theo giờ của kênh (${ch.config.publish_time}).` : "• Đăng ngay.")
      + `\n• Chế độ: ${({ private: "Riêng tư (chỉ bạn xem được)", unlisted: "Không công khai (ai có link mới xem được)", public: "Công khai" })[pv] || pv || "theo kênh"}${v.has_short ? " (cả video và Shorts)" : ""}.`
      + (v.meta.delete_old ? "\n• Bản cũ trên YouTube/Facebook sẽ bị XOÁ VĨNH VIỄN sau khi bản này lên xong (bạn đã chọn vậy lúc đọc lại giọng / đăng lại)." : "");
    if (!(await sure(q, when ? "Hẹn giờ đăng" : "Đăng", !!v.meta.delete_old))) return;
    toast("Đang gửi lệnh đăng...", 6000);
    await keep(); await api(`/api/videos/${id}/publish`, "POST", { privacy: pv, ...(boxes ? { to: { youtube: ytToo, facebook: fbToo } } : {}) });
    toast(`Đã nhận lệnh: video đang được đăng lên ${[ytToo && "YouTube", fbToo && "Facebook"].filter(Boolean).join(" và ")}.`, 8000); await pollVideos(); await drawDetail();
  });
  async function saveAll() { await saveMeta(); await saveSubs(); return saveAllScenes(); }
  // Subtitle lines typed but not saved yet: kept before any other action redraws the dialog.
  async function saveSubs() {
    const rows = [...document.querySelectorAll("#d-subs-list [data-sub]")];
    if (rows.some((e) => e.value !== e.defaultValue)) await api(`/api/videos/${id}/subs`, "PUT", { lines: rows.map((e) => e.value), burn: false });
  }  // nothing typed in the dialog is lost by an action
  $("#d-rerender").onclick = () => act(async () => { await saveAll(); await api(`/api/videos/${id}/retry`, "POST"); await pollVideos(); await drawDetail(); }, "Đã đưa vào hàng đợi.");
  if ($("#d-reup")) $("#d-reup").onclick = async () => {
    const olds = [...new Set([...(v.meta.youtube_before || []), ...(["published", "scheduled"].includes(v.status) && v.youtube_id ? [v.youtube_id] : [])])];
    const fbOld = (v.meta.fb_before || []).length + (["published", "scheduled"].includes(v.status) && v.meta.fb ? 1 : 0);
    if (!(await sure("Đăng lại bản dựng hiện tại thành MỘT VIDEO MỚI trên YouTube" + (ch?.fb?.connected && ch.config.fb_publish !== false ? " và Facebook" : "") + "?" + (v.publish_at || $("#d-when")?.value ? "\n\nGiờ hẹn đang đặt cho video này sẽ bị bỏ: bản mới đăng " + (ch?.config.publish_time ? `theo giờ của kênh (${ch.config.publish_time}).` : "ngay.") : ""), "Đăng lại"))) return;
    const wipe = (olds.length || fbOld) ? await sure(`Có XOÁ bản cũ không?\n\nXoá bản cũ: xoá ${olds.length} video cũ trên YouTube${fbOld ? ` và ${fbOld} bài cũ trên Facebook` : ""} SAU KHI bản mới lên xong. Lượt xem, bình luận và đường link của bản cũ mất vĩnh viễn, không khôi phục được.\nGiữ bản cũ: chỉ đăng thêm bản mới.\n\n(Esc hoặc bấm ra ngoài: dừng lại, không đăng gì.)`, "Xoá bản cũ", true, "Giữ bản cũ", true) : false;
    if (wipe === null) return;
    if (wipe && !(await sure("Xác nhận lần cuối: xoá vĩnh viễn bản cũ sau khi đăng lại?", "Xoá vĩnh viễn", true))) return;
    act(async () => { if (editable) await saveAll(); await api(`/api/videos/${id}/${wipe ? "republish_replace" : "republish"}`, "POST"); await pollVideos(); await drawDetail(); }, wipe ? "Đang đăng lại; bản cũ sẽ bị xoá khi bản mới lên xong." : "Đang đăng lại; bản cũ được giữ.");
  };
  if ($("#d-rebuild")) $("#d-rebuild").onclick = async () => {
    const was = v.youtube_id || v.meta.fb;
    if (!(await sure("Dựng lại TOÀN BỘ hình của video này theo phong cách hiện tại của kênh?\nMọi cảnh được khuôn lại, vẽ lại ảnh, làm clip AI và ảnh bìa mới (thuê GPU vài giờ). Kịch bản, giọng, tiếng động, nhạc giữ nguyên."
      + (was ? "\n\nVideo này đã đăng: bản mới sẽ là MỘT VIDEO MỚI." : "")))) return;
    const had = was || v.meta.youtube_before?.length;
    const wipe = had ? await sure("Khi bản mới đăng xong, có XOÁ bản cũ không?\n\nXoá bản cũ: lượt xem, bình luận và link của bản cũ mất vĩnh viễn.\nGiữ bản cũ: bản mới đăng thêm bên cạnh.", "Xoá bản cũ", true, "Giữ bản cũ", true) : false;
    if (wipe === null) return;
    act(async () => { document.querySelectorAll("video").forEach((m) => { try { m.pause(); m.removeAttribute("src"); m.load(); } catch {} }); await new Promise((ok) => setTimeout(ok, 400)); await api(`/api/videos/${id}/${wipe ? "rebuild_replace" : "rebuild"}`, "POST"); await pollVideos(); await drawDetail(); }, "Đã đưa vào hàng đợi: dựng lại toàn bộ hình.");
  };
  if ($("#d-revoice")) $("#d-revoice").onclick = async () => {
    const was = v.youtube_id || v.meta.fb;
    const auto = ch?.config.auto_publish;
    if (!(await sure("Đọc lại toàn bộ giọng của video này bằng engine và giọng đang đặt cho kênh, rồi dựng lại?\nKịch bản, ảnh, nhạc, ảnh bìa giữ nguyên."
      + (was ? "\n\nVideo này đã đăng. YouTube và Facebook không cho thay file của video đã đăng, nên bản mới sẽ được đăng thành MỘT VIDEO MỚI." : "")
      + (auto ? "\nKênh đang bật tự đăng: dựng xong là đăng luôn." : "\nDựng xong video quay về chờ duyệt, bạn bấm Đăng để tải lên.")))) return;
    const had = was || v.meta.youtube_before?.length || v.meta.fb_before?.length;
    const wipe = had ? await sure("Khi bản mới đăng xong, có XOÁ bản cũ không?\n\nXoá bản cũ: xoá trên YouTube/Facebook SAU KHI bản mới lên xong. Lượt xem, bình luận và đường link của bản cũ mất vĩnh viễn.\nGiữ bản cũ: bản mới đăng thêm bên cạnh.\n\n(Esc hoặc bấm ra ngoài: dừng lại, không làm gì.)", "Xoá bản cũ", true, "Giữ bản cũ", true) : false;
    if (wipe === null) return;
    if (wipe && !(await sure("Xác nhận lần cuối: xoá vĩnh viễn bản cũ sau khi bản mới đăng xong?", "Xoá vĩnh viễn", true))) return;
    act(async () => { if (editable) await saveAll(); await api(`/api/videos/${id}/${wipe ? "revoice_replace" : "revoice"}`, "POST"); await pollVideos(); await drawDetail(); }, "Đã đưa vào hàng đợi: đọc lại giọng rồi dựng lại.");
  };
  $("#d-music").onclick = () => act(async () => { await saveAll(); await api(`/api/videos/${id}/new_music`, "POST"); await pollVideos(); await drawDetail(); }, "Sẽ sinh nhạc mới và dựng lại.");
  const rewrite = async () => { if (await sure("Xoá kịch bản, giọng, ảnh hiện tại và làm lại từ đầu?")) act(async () => { await api(`/api/videos/${id}/rewrite`, "POST"); await pollVideos(); await drawDetail(); }); };
  $("#d-rewrite").onclick = rewrite;
  if ($("#d-purge")) $("#d-purge").onclick = async () => { if (await sure("Xoá file nặng (video, ảnh, giọng) của video này để nhẹ ổ? Video vẫn hiện trong danh sách; muốn có lại file thì bấm \"Dựng lại\".")) act(async () => { await keep(); const r = await api(`/api/videos/${id}/purge`, "POST"); await pollVideos(); await drawDetail(); toast(`Đã giải phóng ${r.freed_mb} MB.`, 4000); }); };
  const sceneBody = (box, extra = {}) => ({ narration: $(".s-narr", box).value, spoken: $(".s-spoken", box).value, image_prompt: $(".s-prompt", box).value, video_prompt: $(".s-video", box).value, motion: $(".s-motion", box).value,
    delivery: $('.s-feel[data-k="-1"]', box)?.value ?? null, speech: [...box.querySelectorAll('.s-feel:not([data-k="-1"])')].map((x) => x.value),
    pace: $(".s-pace", box)?.value || null, ...extra });
  // Saves every scene as typed (the server ignores unchanged ones), so approving or sending back never drops an edit.
  // Returns how many scenes had their subtitle text changed while the voice text was left as it was.
  const saveAllScenes = async () => {
    let stale = 0;
    // only the scenes with something typed: 211 saves one after another over a phone's connection took minutes and
    // could break off half way, so "Duyệt & đăng" never got to post
    const typed = (box) => [...box.querySelectorAll("textarea, input:not([type=checkbox]):not([type=file]), select")].some((e) => e.tagName === "SELECT" ? e.selectedIndex !== Math.max(0, [...e.options].findIndex((o) => o.defaultSelected)) : e.value !== e.defaultValue);
    for (const box of document.querySelectorAll("#d-scenes .scene")) if (typed(box)) stale += (await api(`/api/videos/${id}/scenes/${box.dataset.i}`, "PUT", sceneBody(box))).stale_reading ? 1 : 0;
    modalDirty = false;
    return stale;
  };
  if (scriptStage) {
    $("#d-rewrite2").onclick = rewrite;
    $("#d-approve").onclick = () => act(async () => {
      const stale = await saveAll();
      if (stale && !(await sure(`${stale} cảnh đã đổi lời phụ đề nhưng lời cho giọng đọc vẫn như cũ, nên giọng sẽ đọc khác với phụ đề. Vẫn duyệt và chạy tiếp? (Chọn Huỷ để sửa ô "Lời đưa cho giọng đọc" của các cảnh đó.)`, "Vẫn duyệt"))) { await drawDetail(); return; }
      await api(`/api/videos/${id}/approve_script`, "POST"); await pollVideos(); await drawDetail(); toast("Đã duyệt, đang chạy tiếp."); });
    if ($("#f-send")) $("#f-send").onclick = () => act(async () => {
      const fd = new FormData();
      fd.append("feedback", $("#f-text").value);
      [...$("#f-files").files].slice(0, 6).forEach((f) => fd.append("files", f));
      if (!$("#f-text").value.trim() && !$("#f-files").files.length) throw new Error("Hãy viết góp ý hoặc đính kèm ảnh.");
      await saveAllScenes();
      await api(`/api/videos/${id}/feedback`, "POST", fd);
      await pollVideos(); await drawDetail();
    }, "Đã gửi. AI đang viết lại, bạn sẽ được báo khi xong.");
  }
  gateShown = v.meta?.gate ? `${v.meta.gate.step}:${v.meta.gate.opened}:${!!v.meta.gate.stopped}` : "";
  stepsShown = stepWaitKey(v);
  if (prevModalScroll) $("#modal").scrollTop = prevModalScroll;
  window.VFLegacyPlus?.enhanceVideoDetail?.(v, ch, sb);
  if ($("#g-go")) $("#g-go").onclick = () => act(() => gateSend(id, "go"));
  if ($("#g-stop")) $("#g-stop").onclick = () => act(() => gateSend(id, "stop"));
  if (musicStage) {
    document.querySelectorAll("[data-mus]").forEach((b) => { b.onclick = () => act(async () => { await api(`/api/videos/${id}/${b.dataset.mus}`, "POST"); await pollVideos(); await drawDetail(); },
      b.dataset.mus === "music_ok" ? "Đang dựng video." : b.dataset.mus === "new_music" ? "Đang làm bản nhạc khác, xong sẽ báo bạn nghe lại." : "Đang trộn thử lại, xong sẽ báo bạn nghe lại."); });
  }
  if (refsStage) {
    $("#r-files").onchange = (e) => act(async () => { const fd = new FormData(); [...e.target.files].forEach((f) => fd.append("files", f)); await saveAll(); await api(`/api/videos/${id}/refs`, "POST", fd); await drawDetail(); }, "Đã thêm ảnh tham khảo.");
    $("#r-list").onclick = (e) => { const n = e.target.dataset.rmref; if (n) act(async () => { await saveAll(); await api(`/api/videos/${id}/refs/${encodeURIComponent(n)}`, "DELETE"); await drawDetail(); }); };
    $("#r-go").onclick = () => act(async () => { await saveAllScenes(); await api(`/api/videos/${id}/refs_done`, "POST"); await pollVideos(); await drawDetail(); }, "Đang sinh ảnh.");
  }
  $("#d-scenes").onchange = (e) => {
    const i = e.target.dataset.own;
    if (i === undefined || !e.target.files[0]) return;
    act(async () => { const fd = new FormData(); fd.append("file", e.target.files[0]); await saveAll(); await api(`/api/videos/${id}/scenes/${i}/image`, "POST", fd); await drawDetail(); }, refsStage ? "Đã đặt ảnh của bạn cho cảnh này." : 'Đã đặt ảnh. Bấm "Dựng lại" để áp dụng.');
  };
  const thumb = (extra) => act(async () => {
    toast("Đang làm thumbnail...");
    await saveAll();
    await api(`/api/videos/${id}/thumbnail`, "POST", { lines: $("#t-lines").value.split("\n"), highlight: $("#t-hl").value, prompt: $("#t-prompt").value, ...extra });
    await pollVideos(); await drawDetail();
  });
  $("#t-text").onclick = () => thumb({});
  $("#t-bg").onclick = () => thumb({ regen_bg: true });
  $("#t-redo").onclick = async () => { if (await sure("AI sẽ nghĩ lại chữ và vẽ lại ảnh nền cho thumbnail này (tốn một lượt AI và một ảnh). Tiếp tục?", "Làm lại thumbnail")) thumb({ redesign: true }); };
  if ($("#t-yt")) $("#t-yt").onclick = () => act(async () => { await api(`/api/videos/${id}/thumbnail/youtube`, "POST"); }, "Đã cập nhật ảnh bìa trên YouTube.");
  document.querySelectorAll("[data-tlayout]").forEach((b) => { b.onclick = () => thumb({ layout: b.dataset.tlayout }); });
  $("#d-scenes").onclick = async (e) => {
    if (!e.target.closest(".feel-pop, .feel-btn")) document.querySelectorAll(".feel-pop").forEach((x) => x.remove());
    const fb = e.target.closest(".feel-btn, [data-feel], [data-pace]");
    if (fb) { feelClick(fb); return; }
    const d = e.target.dataset;
    if (d.drop !== undefined) {
      if (await sure(`Xoá cảnh ${+d.drop + 1}?`)) act(async () => { await saveAllScenes(); await api(`/api/videos/${id}/scenes/${d.drop}`, "DELETE"); await drawDetail(); });
      return;
    }
    const i = d.save ?? d.regen;
    if (i === undefined) return;
    const box = e.target.closest(".scene");
    act(async () => {
      const r = await api(`/api/videos/${id}/scenes/${i}`, "PUT", sceneBody(box, { regen_image: d.regen !== undefined }));
      if (r.stale_reading) toast("Bạn đã đổi lời phụ đề nhưng chưa đổi lời cho giọng đọc: giọng vẫn đọc theo lời cũ. Sửa ô thứ hai nếu muốn giọng đọc theo.", 9000);
      await saveAll();  // the other scenes and the title too, so "saved" really means saved
    }, scriptStage ? "Đã lưu cảnh." : d.regen !== undefined ? 'Ảnh sẽ được sinh lại khi bấm "Dựng lại".' : 'Đã lưu. Bấm "Dựng lại" để áp dụng.');
  };
}
async function refreshDetail() {
  const v = S.videos.find((x) => x.id === openVideo);
  if (!v) return closeModal();
  const badge = $("#d-status");
  const [label] = STATUS[v.status] || [v.status];
  if (badge && badge.textContent !== label) {
    if (!modalDirty && !$("#f-text")?.value.trim()) return drawDetail();
    badge.textContent = label;  // keep what is being typed; the rest refreshes when the dialog is reopened
    toast("Trạng thái video vừa đổi. Lưu chỉnh sửa của bạn, rồi đóng và mở lại cửa sổ để thấy bản mới.", 8000);
  }
  const gNow = v.meta?.gate ? `${v.meta.gate.step}:${v.meta.gate.opened}:${!!v.meta.gate.stopped}` : "";
  if (gNow !== gateShown && ![...document.querySelectorAll(".gnote")].some((el) => el.value.trim()) && !modalDirty) return drawDetail();   // a review stop opened or closed
  if (stepWaitKey(v) !== stepsShown && !modalDirty && !$("#f-text")?.value.trim()) return drawDetail();   // a step's stop opened or closed
  if ($("#cl") && Date.now() - clipsAt > (window.VF_REMOTE ? 30000 : 12000)) loadClips(openVideo);
  if (["running", "uploading", "queued"].includes(v.status)) {
    const r = await api(`/api/videos/${openVideo}?after=${lastLog}&lite=1`);
    if (r.logs.length && $("#d-log")) { lastLog = r.logs[r.logs.length - 1].id; const el = $("#d-log"); el.textContent += "\n" + r.logs.map((l) => l.msg).join("\n"); el.scrollTop = el.scrollHeight; }
    const bar = $("#d-prog-bar"), plabel = $("#d-prog-label");
    if (bar && r.status === v.status) {
      const p = Math.round((r.progress || 0) * 100);
      bar.style.width = p + "%";
      if (plabel) plabel.textContent = progLabel(r);
    }
  }
}

// ------------------------------------------------------------------ channels
const F = (key, label, type = "text", extra = "") => ({ key, label, type, extra });
// Example text shown in empty fields so it is clear what to type.
const PH = {
  niche: "Vd: chuyện mẹ chồng nàng dâu  /  khám phá văn hoá Nhật Bản",
  audience: "Vd: phụ nữ 30-55 tuổi, thích chuyện gia đình",
  tone: "Vd: gần gũi, hài hước nhẹ, không lên lớp",
  topics: "Mỗi dòng một mảng. Vd:\nchuyện ăn uống trong nhà\nchuyện tiền bạc, mua sắm\nchuyện chăm con cháu",
  script_rules: "Vd: Mỗi tập là một câu chuyện trọn vẹn. Mẹ chồng hay bắt bẻ, nàng dâu khéo léo đáp lại, chồng đứng giữa khó xử. Kết có hậu. Không nói tục, không bôi xấu ai.",
  characters: "Vd: Bà Tư (mẹ chồng): 65 tuổi, khó tính, lưng hơi còng, tóc búi, áo bà ba nâu. Lan (con dâu): 28 tuổi, khéo léo, tóc dài buộc thấp, áo vàng nhạt. Hùng (chồng): 32 tuổi, hiền, đeo kính, sơ mi trắng.",
  style_prompt: "Vd: warm watercolor illustration, soft light, cozy Vietnamese home  (hoặc: cinematic photo, realistic)",
  negative_prompt: "Vd: text, watermark, blurry, deformed hands",
  subtitle_font: "Để trống = tự chọn theo ngôn ngữ",
  music_mood: "Vd: calm, upbeat, emotional (để trống = AI chọn theo nội dung)",
  publish_time: "Vd: 19:30 (để trống = đăng ngay khi duyệt)",
  title_rules: "Vd: luôn có tên nhân vật chính; không quá 50 ký tự; kết thúc bằng | Rơm Vàng",
  category_id: "Vd: 24",
};
const CH_FIELDS = [
  ["Các bước duyệt", [F("ai_review", "AI thứ hai duyệt kịch bản và yêu cầu người viết sửa", "check"),
    F("script_review_passes", "Số lượt AI duyệt kịch bản (1–5, mặc định 3). Mỗi lượt AI duyệt tự sửa luôn những lỗi nó thấy; hết số lượt là xong, không chấm điểm để chặn video", "number"),
    F("script_first", "Viết kịch bản ngay khi tạo video: máy đang bận vẽ video khác thì vẫn viết trước kịch bản của các video vừa tạo, lần lượt từng cái (không dùng card đồ hoạ). Chỉ áp dụng cho video đã giao cho một máy (gắn máy hoặc kênh chỉ cho một máy làm)", "check"),
    F("director", "Ai đạo diễn kênh này", "select", "ai:AI đạo diễn: tự làm từ đầu tới cuối và tự đăng, không hỏi tôi|human:Người đạo diễn: tôi duyệt kịch bản, ảnh tham khảo và video trước khi đăng"),
    F("owner_gates", "Dừng cho tôi duyệt từng bước khi đang thuê GPU: bộ ảnh nhân vật, địa điểm và đồ vật chính, ảnh các cảnh cùng giọng, 2 clip đầu. Máy GPU chờ tối đa 10 phút; góp ý thì app sửa rồi tự đi tiếp", "check"),
    F("video_check", "Kiểm tra file video cuối trước khi đăng (đoạn hình đen, mất tiếng, âm lượng quá nhỏ hoặc quá to, video bị cắt cụt); có vấn đề thì không tự đăng mà chờ tôi xem", "check")]],
  ["Nội dung kênh (AI dựa vào đây để chọn chủ đề, tìm hiểu và viết)", [F("content_type", "Loại nội dung của kênh", "select", "facts:Kiến thức, thông tin (AI tìm hiểu trên web, có nguồn)|story:Truyện kể, tình huống hư cấu (mỗi video một câu chuyện)|news:Tin tức (tin mới trong 2-3 ngày, có ngày và nguồn)|book:Chuyển thể sách theo tập (tải sách lên, AI chia tập và kể lại)|vietsub:Sub video nước ngoài (dịch và gắn phụ đề, ghi nguồn)|audiostory:Truyện audio kể lại (mp3 + link gốc: AI dịch, đọc, vẽ nền, tự đăng)"), F("niche", "① Chủ đề chính của kênh (bắt buộc, một câu)", "area"), F("audience", "Khán giả mục tiêu (không bắt buộc)", "area"), F("tone", "Giọng văn (không bắt buộc)"),
    F("topics", "② Các mảng nội dung con của chủ đề chính (không bắt buộc, mỗi dòng một mảng)", "area"),
    F("script_rules", "③ Yêu cầu riêng cho AI khi viết (không bắt buộc)", "area"),
    F("research", "Kênh kiến thức: AI tự tìm hiểu trên web trước khi viết mỗi video (kèm nguồn, bạn xem và sửa được). Kênh truyện kể không dùng mục này: AI nghĩ dàn ý cho từng tập.", "check"), F("characters", "④ Nhân vật xuất hiện lặp lại (không bắt buộc)", "area")]],
  ["Tiêu đề video", [F("title_style", "Kiểu đặt tiêu đề", "select", ":Tự chọn (kênh chuyển thể sách: theo tập; kênh khác: hút click)|episode:Theo tập (Tập 12: tên tập)|chapter:Theo chương (Chương 3: tên chương)|free:Tự do, đặt như tên truyện|hook:Hút click có kiểm soát (gây tò mò, đúng nội dung)|clickbait:Giật tít mạnh|question:Câu hỏi gợi tò mò|emotional:Cảm xúc, hoài niệm|quote:Trích câu thoại nhân vật|number:Con số, danh sách (5 trò chơi...)|seo:Theo từ khoá tìm kiếm"),
    F("title_rules", "Quy tắc tiêu đề riêng (không bắt buộc, thắng mọi quy tắc khác)", "area")]],
  ["Hiệu ứng", [F("transition", "Chuyển cảnh", "select", "mix:Pha trộn (mờ, trượt, zoom, tròn)|fade:Chỉ mờ dần|slide:Trượt ngang|zoom:Zoom vào|cut:Cắt thẳng"),
    F("edit_rhythm", "Nhịp dựng theo câu chuyện (video dài): máy quay nhẹ ở đoạn kể, đẩy mạnh ở cao trào; cảnh căng nhất có thêm góc máy thứ hai; số liệu và hành trình hiện trên màn hình (cần bật đồ hoạ chuyển động)", "check"),
    F("motion_graphics", "Đồ hoạ chuyển động: câu mở đầu, thẻ mở chương, tên nhân vật, bản đồ và mốc thời gian động (máy tự cài lần đầu)", "check"),
    F("explainer_graphics", "Đồ hoạ bản đồ & dữ liệu toàn màn hình (Explainer): tự dựng cảnh bản đồ tuyến đường, biểu đồ cột, sơ đồ chuỗi cung ứng, so sánh số liệu", "check"),
    F("map_look", "Kiểu của bản đồ, biểu đồ và thẻ chương", "select", ":Tối, hiện đại|paper:Bản đồ giấy kiểu Vox (giấy in, mực đen, một màu vàng)"),
    F("parallax", "Hiệu ứng chiều sâu 2.5D: lia và zoom làm vật ở gần trượt nhiều hơn vật ở xa, như camera thật (máy tự cài lần đầu)", "check"),
    F("history_marks", "Kênh lịch sử: hiện năm, địa danh và bản đồ nhỏ khi câu chuyện chuyển thời điểm hoặc nơi chốn", "check"),
    F("look", "Tông màu toàn video", "select", "none:Giữ nguyên|cinematic:Điện ảnh (tương phản, tối góc, hạt phim)|warm:Ấm|cool:Lạnh|vintage:Hoài cổ|bw:Đen trắng"),
    F("motion_strength", "Độ mạnh zoom/pan trên ảnh", "select", "subtle:Nhẹ|normal:Vừa|strong:Mạnh"),
    F("subtitle_style", "Kiểu phụ đề", "select", "page:Từng dòng|karaoke:Chạy màu theo lời đọc|word:Vài chữ một, cỡ lớn"),
    F("subtitle_highlight", "Màu nhấn của phụ đề (chữ chạy kiểu karaoke, con số được tô)", "color"),
    F("sub_numbers", "Tô màu con số trong phụ đề: số tiền, phần trăm, tuổi, ngày tháng (vd 5 triệu đồng, 40%), luôn giữ nguyên một dòng", "check"),
    F("thumb_font", "Font chữ thumbnail", "select", ":Mặc định (Anton)|" + "anton:Anton - cao, đặc, kiểu giật tít YouTube|barlow:Barlow Condensed Black - gọn, hiện đại|bevietnam:Be Vietnam Pro Black - tròn, dễ đọc|paytone:Paytone One - mập, thân thiện|bangers:Bangers - nghiêng, kiểu truyện tranh|baloo:Baloo 2 - mập, tròn, dễ thương"),
    F("thumb_style", "Kiểu chữ thumbnail", "select", ":Giật tít (chữ hoa, viền đen, khối màu)|cute:Dễ thương (chữ thường, viền màu, ô bo tròn pastel, có icon)|poster:Áp phích phim (tên phim chữ viết tay, ô TẬP 01, nhãn VIETSUB)"),
    F("thumb_outline", "Kiểu dễ thương: màu viền chữ, mã màu vd #D63F7A (trống = đậm hơn màu nhấn)"), F("thumb_icon", "Kiểu dễ thương: icon ở góc thumbnail (vd 💗)"),
    F("thumb_template", "Mẫu thumbnail của kênh (AI luôn theo, để mọi thumbnail nhận ra ngay), vd: mặt Tèo cận cảnh bên phải, một đồ vật to, tối đa 4 chữ", "area"),
    F("thumb_face", "Nhân vật luôn có mặt trên thumbnail (đúng tên trong dàn nhân vật, vẽ theo ảnh chân dung của nhân vật đó)"),
    F("thumb_layout", "Vị trí chữ trên thumbnail (giữ một kiểu cho cả kênh để dễ nhận diện)", "select", ":Để nhà thiết kế AI chọn theo từng ảnh|left:Luôn bên trái|right:Luôn bên phải|bottom:Luôn ở dưới"),
    F("marketing", "Đội marketing: viết lại tiêu đề theo kiểu đã chọn (6 phương án, chọn 1), thiết kế và soát thumbnail", "check"),
    F("character_voices", "Lồng tiếng nhân vật: câu thoại được đọc bằng giọng riêng của người nói (hoặc giọng người kể đổi tông)", "check"),
    F("voice_direction", "Đạo diễn âm thanh: AI chỉnh nhịp nhanh/chậm, quãng nghỉ sau mỗi câu và sắc thái giọng (thì thầm, thở dài...) theo từng cảnh", "check"),
    F("voice_pace", "Nhịp đọc", "select", ":Tự chọn (truyện thì chậm rãi, còn lại tự nhiên)|calm:Chậm rãi, kể chuyện|natural:Tự nhiên|brisk:Nhanh, dồn dập (tin nhanh, video ngắn)"),
    F("voice_master", "Xử lý giọng kiểu phòng thu: lọc ù, làm rõ tiếng, giữ âm lượng đều trên nền nhạc", "check"),
    F("sfx", "Tiếng động và nền âm không gian: lấy từ thư viện trên máy (kể cả tiếng đã tải hoặc đã tạo cho video trước) và thư viện miễn phí (CC0) trên mạng, AI biên tập âm thanh duyệt từng tiếng; tiếng nào không có thì máy tự tạo nếu đã cài model Stable Audio Open (trang Hệ thống)", "check"),
    F("sound_on_peer", "Làm nhạc và tiếng động trên máy mượn (máy khác của bạn, ví dụ 4090): ACE-Step, MMAudio và tai nghe CLAP chạy ở đó, máy này không cần cài", "check"),
    F("sfx_api", "Tạo tiếng động bằng ElevenLabs theo mô tả thay vì tìm trong thư viện (cần API key ElevenLabs; tốn 40 credit cho mỗi giây tiếng động)", "check"),
    F("ai_clips", "Số cảnh nhấn dùng clip video AI mỗi video (0 = tắt; chỉ chạy khi ảnh làm bằng ComfyUI trên máy, cần model Wan 2.2)", "number"),
    F("dialogue_drama", "Nhân vật tự nói: thoại khoảng một nửa thời lượng, mỗi nhân vật đọc bằng giọng riêng, không dùng “X nói:”, người kể chỉ dẫn chuyện (dùng cùng “Giọng riêng cho nhân vật”)", "check"),
    F("lip_sync", "Nhân vật nói thì nhép miệng theo lời (chỉ câu thoại, không phải lời dẫn; cần GPU thuê, tải thêm ~21 GB model)", "check"),
    F("clip_quality", "Chất lượng clip AI", "select", ":Nhanh (480p, 4 bước)|mid:Trung gian (720p, 2 bước đầu không LoRA tăng tốc: chuyển động rõ hơn, tốn ~3 lần giờ GPU)"),
    F("image_qa", "AI duyệt từng ảnh và clip, cái hỏng thì làm lại (tốn thêm giờ GPU; tắt thì ảnh và clip đầu tiên được dùng luôn)", "select", ":Theo cài đặt của máy|on:Bật|off:Tắt"),
    F("scene_specs", "Đạo diễn viết bản mô tả riêng cho từng cảnh (ai ở đâu, ngồi trên gì, cầm gì, cỡ đồ vật); code soát rồi dịch ra lệnh vẽ - một sự thật mỗi cảnh, không ô bố cục", "check"),
    F("layout_sketch", "Đạo diễn phác bố cục từng cảnh (người que: bao nhiêu người, đứng đâu, tư thế) gửi kèm cho máy vẽ - đang thử nghiệm", "check"),
    F("close_framing", "Khung hình gần, ít người: hầu hết cảnh là cận mặt, cận tay, 1-2 người (hợp với kênh làm clip mọi cảnh; ít lỗi tay chân và người lạ)", "check"),
    F("watermark", "Đóng logo tròn của kênh (từ ảnh đại diện YouTube) ở góc trên bên trái video", "check")]],
  ["Facebook: đăng lên Trang và boost quảng cáo", [
    F("fb_publish", "Đăng mỗi video lên Trang Facebook đã kết nối (cùng lúc với YouTube)", "check"),
    F("fb_boost", "Tự boost bằng Facebook Ads", "select", "off:Tắt (tôi tự bấm Boost ở từng video)|auto:Tự boost video đang tốt (đạt ngưỡng lượt xem bên dưới)"),
    F("boost_live", "Chạy thật: quảng cáo tiêu tiền ngay khi tạo. Bỏ tích: quảng cáo được tạo ở trạng thái TẠM DỪNG, bạn xem rồi tự bật trong Trình quản lý quảng cáo", "check"),
    F("fb_ad_account", "Mã tài khoản quảng cáo (dãy số trong Trình quản lý quảng cáo)"),
    F("boost_monthly_cap", "Trần ngân sách boost mỗi tháng của kênh, theo tiền của tài khoản quảng cáo (0 = không boost)", "number"),
    F("boost_budget", "Ngân sách cho một lần boost (tổng, không phải mỗi ngày)", "number"),
    F("boost_days", "Chạy trong bao nhiêu ngày (2-30)", "number"),
    F("boost_min_views", "Tự boost khi video đạt bao nhiêu lượt xem trên Facebook", "number"),
    F("boost_window_hours", "...trong bao nhiêu giờ đầu sau khi đăng", "number"),
    F("boost_countries", "Quốc gia nhắm tới (mã 2 chữ, cách nhau dấu phẩy: VN, US)"),
    F("boost_age_min", "Tuổi từ", "number"), F("boost_age_max", "Tuổi đến", "number")]],
  ["Bình luận tự động trên YouTube và Facebook", [
    F("video_comment", "Kênh tự bình luận dưới mỗi video mới", "select", "off:Tắt|ai:AI viết một câu cảm ơn + câu hỏi về tập đó|text:Dùng câu tôi viết sẵn"),
    F("video_comment_text", "Câu bình luận viết sẵn ({title} = tên video, {link} = link video)", "area"),
    F("teaser_comment", "Dưới mỗi Shorts cắt từ tập: tự bình luận dẫn về tập đầy đủ (link trong bình luận bấm được)", "check"),
    F("teaser_comment_text", "Câu bình luận dưới Shorts (để trống = “Cảm ơn bạn đã xem! Tập đầy đủ ở đây nhé 👉 link”; {link} = link tập)", "area"),
    F("ai_note_comment", "Tự đăng 1 bình luận giải thích dưới mỗi video: hình ảnh dựng lại bằng AI theo tư liệu, chi tiết có thể chưa chuẩn, mời góp ý (kèm nguồn)", "check"),
    F("auto_reply", "AI trả lời bình luận dưới từng video", "select", "off:Tắt|draft:AI viết sẵn, tôi duyệt rồi mới gửi (nên dùng lúc đầu)|auto:Tự gửi luôn (bình luận nhạy cảm, spam, gây gổ thì AI bỏ qua)"),
    F("reply_style", "Dặn AI cách trả lời (xưng hô, giọng điệu, điều không được nói...)", "area"),
    F("reply_daily", "Tối đa bao nhiêu câu trả lời mỗi ngày", "number"),
    F("reply_days", "Theo dõi bình luận trong bao nhiêu ngày sau khi đăng", "number"),
    F("comment_every", "Đọc bình luận mỗi bao nhiêu phút (0 = tự động: video mới mỗi giờ, cũ thưa dần)", "number")]],
  ["Nguồn nội dung", [F("sources", "Nguồn cần quét: mỗi dòng một link kênh, danh sách phát hoặc video (Bilibili, Rutube, VK...; Douyin: link từng video hoặc cả đoạn chữ chia sẻ, làm lần lượt từ trên xuống; nhiều tác giả: thêm một dòng “# tên tác giả” trước link của từng người, mỗi lần quét lấy lần lượt từng người, video đã làm không lấy lại), hoặc một thư mục / file video trên máy (vd video Douyin tác giả gửi: D:\\Douyin\\ten_ban)", "area"),
    F("sub_style", "Kiểu phụ đề dịch", "select", ":Thường|cute:Dễ thương - cùng font và màu với thumbnail kiểu dễ thương, icon có màu"),
    F("sub_emoji", "AI gắn icon hợp nội dung vào cuối câu phụ đề (câu khóc, cười, suỵt...)", "check"),
    F("sub_icon", "Icon cố định của kênh cho câu phụ đề không có icon (vd 🐾; chỉ với phụ đề dễ thương)"),
    F("hardsub_cover", "Video nguồn có sẵn phụ đề trên hình (vd Douyin): đọc phụ đề đó thay cho nghe lời nói, che chỗ đó và đặt phụ đề dịch đè đúng chỗ", "check"),
    F("sub_cover", "Che phụ đề gốc bằng", "select", "solid:Nền đặc (ô tối vừa khít từng câu, che kín chữ gốc)|text:Nền đặc vừa đủ chữ Việt (không cố che chữ gốc)|under:Không nền, chữ Việt ngay dưới chữ gốc, cùng màu chữ gốc|blur:Làm mờ chỗ chữ gốc"),
    F("sub_plate_color", "Màu nền đặc che phụ đề gốc (vd #111318)"),
    F("dub", "Lồng tiếng: đọc bản dịch bằng giọng Việt (miễn phí) khớp thời gian từng câu", "check"),
    F("dub_voice", "Giọng lồng tiếng (VieNeu đọc ngay trên máy, không cần mạng; Edge là dịch vụ của Microsoft, hay bị nghẽn)", "select", "vieneu/Adam bựa:VieNeu Adam bựa (Nam · Bắc · tự nhiên) - đọc trên máy|vieneu/Trúc Ly:VieNeu Trúc Ly (Nữ · Bắc · tự nhiên) - đọc trên máy|vieneu/Thiện Minh:VieNeu Thiện Minh (Nam · Bắc · kể chuyện) - đọc trên máy|vieneu/Mai Anh:VieNeu Mai Anh (Nữ · Bắc · tin tức) - đọc trên máy|vieneu/Hải Đăng:VieNeu Hải Đăng (Nam · Bắc · tự nhiên) - đọc trên máy|vieneu/Thùy Dung:VieNeu Thùy Dung (Nữ · Nam · tin tức) - đọc trên máy|vieneu/Thiền Tâm Đức:VieNeu Thiền Tâm Đức (Nam · Bắc · kể chuyện) - đọc trên máy|vieneu/Ngọc Huyền:VieNeu Ngọc Huyền (Nữ · Bắc · tự nhiên) - đọc trên máy|vieneu/Quang Sơn:VieNeu Quang Sơn (Nam · Trung · tự nhiên) - đọc trên máy|vieneu/Ngọc Trân:VieNeu Ngọc Trân (Nữ · Trung · tự nhiên) - đọc trên máy|vieneu/Minh Đức:VieNeu Minh Đức (Nam · Bắc · tin tức) - đọc trên máy|vieneu/Phạm Tuyên:VieNeu Phạm Tuyên (Nam · Bắc · tự nhiên) - đọc trên máy|vieneu/Thái Sơn:VieNeu Thái Sơn (Nam · Nam · kể chuyện) - đọc trên máy|vieneu/Xuân Vĩnh:VieNeu Xuân Vĩnh (Nam · Bắc · tự nhiên) - đọc trên máy|vieneu/Thanh Bình:VieNeu Thanh Bình (Nam · Bắc · kể chuyện) - đọc trên máy|vieneu/Ngọc Linh:VieNeu Ngọc Linh (Nữ · Bắc · kể chuyện) - đọc trên máy|vieneu/Đoan Trang:VieNeu Đoan Trang (Nữ · Bắc · tự nhiên) - đọc trên máy|vieneu/Thục Đoan:VieNeu Thục Đoan (Nữ · Nam · kể chuyện) - đọc trên máy|vieneu/Minh Triết:VieNeu Minh Triết (Nam · Nam · tin tức) - đọc trên máy|vieneu/Mỹ Duyên:VieNeu Mỹ Duyên (Nữ · Nam · đọc truyện) - đọc trên máy|vieneu/Quỳnh Anh:VieNeu Quỳnh Anh (Nữ · Bắc · đọc truyện) - đọc trên máy|vieneu/Đức Trí:VieNeu Đức Trí (Nam · Nam · đọc truyện) - đọc trên máy|vieneu/Kim Thanh:VieNeu Kim Thanh (Nữ · Nam · đọc truyện) - đọc trên máy|vieneu/Adam:VieNeu Adam (Nam · Nam · tự nhiên) - đọc trên máy|vieneu/Quốc Tuấn:VieNeu Quốc Tuấn (Nam · Bắc · tự nhiên) - đọc trên máy|vi-VN-HoaiMyNeural:Edge Hoài My (nữ)|vi-VN-NamMinhNeural:Edge Nam Minh (nam)"),
    F("dub_rate", "Tốc độ đọc lồng tiếng (%, vd 10 = nhanh hơn 10%, -10 = chậm hơn)", "number"),
    F("source_audio", "Tiếng gốc khi lồng tiếng", "select", "separate:Tách bỏ giọng nói gốc, giữ nhạc nền và tiếng động|check:Tự kiểm tra nhạc bản quyền: chỉ đoạn nhạc dính bản quyền mới tắt hoặc thay|speech:Chỉ giữ giọng nói gốc thật nhỏ, bỏ nhạc nền (tránh nhạc bản quyền)|duck:Giảm nhỏ tiếng gốc (kiểu thuyết minh)|mute:Tắt hẳn tiếng gốc"),
    F("music_claim", "Đoạn nhạc dính bản quyền (khi tự kiểm tra)", "select", "mute:Tắt nhạc đoạn đó, giữ giọng nói gốc|replace:Thay bằng nhạc khác trong thư viện nhạc (data/music)"),
    F("source_volume", "Âm lượng tiếng gốc dưới giọng lồng (%, để trống = mặc định 10%)", "number"),
    F("source_speech", "Tiếng nhân vật gốc so với nhạc phim (%, chỉ khi giữ tiếng gốc trừ nhạc bản quyền; để trống = 100%)", "number"),
    F("music_bed", "Nhạc nền khi tắt hẳn tiếng gốc: tên thư mục trong data/music (vd upbeat, calm; để trống = không nhạc)"),
    F("music_bed_volume", "Âm lượng nhạc nền dưới giọng lồng (%, để trống = 12%)", "number"),
    F("fb_music", "Nhạc riêng cho bản đăng Facebook: tên thư mục trong data/music_fb (nhạc Meta Sound Collection, chỉ được dùng trên Facebook/Instagram; thư mục con như cong-so, do-ngu, gym thì AI chọn theo video; để trống = như YouTube)"),
    F("source_lang", "Ngôn ngữ của video nguồn", "select", ":Tự nhận dạng|zh:Tiếng Trung|ru:Tiếng Nga|en:Tiếng Anh|ja:Tiếng Nhật|ko:Tiếng Hàn|th:Tiếng Thái|es:Tiếng Tây Ban Nha|fr:Tiếng Pháp|de:Tiếng Đức"),
    F("sub_lang", "Phụ đề dịch sang", "select", ":Theo ngôn ngữ của kênh|vi:Tiếng Việt|en:Tiếng Anh|id:Tiếng Indonesia|es:Tiếng Tây Ban Nha|pt:Tiếng Bồ Đào Nha|fr:Tiếng Pháp|de:Tiếng Đức|ja:Tiếng Nhật|zh:Tiếng Trung|ko:Tiếng Hàn|ru:Tiếng Nga|th:Tiếng Thái|ar:Tiếng Ả Rập|hi:Tiếng Hindi"),
    F("title_tag", "Nhãn đầu tiêu đề (trống = tự đặt như [Vietsub], [Eng Sub]; gõ - để bỏ)"),
    F("crawl_count", "Số video mới lấy mỗi lần quét", "number"), F("crawl_max_minutes", "Bỏ qua video nguồn dài hơn (phút)", "number"),
    F("crawl_filter", "Lọc theo chủ đề: AI đọc tiêu đề, hashtag của video nguồn, chỉ làm video đúng chủ đề kênh (mục ① ở trên), bỏ video bán hàng, livestream chốt đơn", "check"),
    F("keep_ads", "Giữ đoạn quảng cáo trong video gốc (mặc định máy tự tìm đoạn người làm video bán hàng, quảng cáo nhãn hàng rồi cắt khỏi hình, tiếng và phụ đề)", "check"),
    F("crawl_series", "Nguồn là phim bộ: mỗi nhóm # là một bộ, làm hết bộ này (đúng thứ tự tập) rồi mới sang bộ sau; trên YouTube mỗi bộ vào một danh sách phát riêng (tên sau dấu ·)", "check"),
    F("credit_text", "Dòng ghi nguồn trên video và trong mô tả (trống = tự viết bằng ngôn ngữ phụ đề; dùng được {uploader}, {platform}, {url}, {title})"),
    F("rights_ok", "Tôi xác nhận có quyền dùng nội dung nguồn của kênh này: đăng lại video từ các nguồn trên, hoặc chuyển thể cuốn sách đã tải lên (của tôi, hết hạn bảo hộ, có giấy phép hoặc được chủ sở hữu đồng ý)", "check"),
    F("book_episodes", "Kênh chuyển thể sách: số tập khi lập kế hoạch (0 = AI tự quyết)", "number")]],
  ["Hình ảnh", [F("picture_source", "Hình của video lấy từ đâu", "select", ":AI vẽ / tạo clip|footage:Video tôi tự quay (thư viện cảnh của kênh)"),
    F("footage_dirs", "Thư mục video tự quay, mỗi dòng một thư mục (vd F:\\CAM_001). Máy 360 DJI (.OSV) được tự chuyển sang khung 16:9; bấm Quét thư viện cảnh ở trang kênh sau khi thêm video", "area"),
    F("scene_refs", "Khi giữ mặt nhân vật bằng ComfyUI trên máy: vẽ thêm ảnh toàn thân của từng nhân vật và ảnh các bối cảnh lặp lại (căn bếp, sân nhà…) làm mẫu, để dáng người, quần áo và nơi chốn giống nhau giữa các cảnh", "check"),
    F("image_learn", "Tự rút kinh nghiệm khi duyệt ảnh: lỗi máy vẽ lặp lại (đồng hồ treo tường, cửa kính, mái ngói cong…) thành quy tắc của kênh, dùng ngay cho các ảnh còn lại và mọi video sau", "check"),
    F("style_prompt", "Phong cách ảnh (tiếng Anh, tự nối vào mọi prompt)", "area"), F("negative_prompt", "Không muốn thấy trong ảnh"),
    F("picture_reuse", "Dùng chung ảnh: vài câu liền nhau cùng chỗ cùng lúc dùng một ảnh gốc, mỗi câu một khung cắt khác (toàn, trung, cận), vẽ ít ảnh hơn 3–5 lần", "check"),
    F("picture_hold", "Nhịp ảnh", "select", ":Theo từng câu (hoặc dùng chung ảnh vài câu)|chapter:Ảnh theo chương: mỗi đoạn 3–4 phút giữ một ảnh nền, zoom chậm, cộng vài cảnh chính"),
    F("chapter_keys", "Số cảnh chính mỗi đoạn (Ảnh theo chương)", "number"),
    F("hook_pictures", "Số ảnh trong phút mở đầu (Ảnh theo chương)", "number"),
    F("figure_style", "Cách vẽ người", "select", ":Như bình thường|silhouette:Người dạng bóng đen, ngược sáng, nhìn từ sau (ít lỗi mặt, tay, nhân vật)|painterly:Kiểu tranh vẽ, người ở khoảng trung, mặt mềm nét|distant:Ảnh thật như khung phim, người ở xa / quay lưng / nghiêng, nhận ra nhờ quần áo; phần lớn là đồ vật và nơi chốn"), F("thumb_color", "Màu chữ nhấn trên thumbnail", "color")]],
  ["Phụ đề & nhạc", [F("subtitle_enabled", "Chèn phụ đề vào video", "check"), F("subtitle_font", "Font phụ đề (để trống = tự chọn theo ngôn ngữ)"), F("subtitle_size", "Cỡ chữ (0 = tự động)", "number"),
    F("subtitle_color", "Màu chữ phụ đề", "color"), F("music_mood", "Thư mục nhạc trong data/music (để trống = Claude chọn mood)")]],
  ["YouTube", [F("steps_auto", "Tự chạy hết các bước: video mới không dừng trước từng bước (giọng, ảnh, clip...), chạy liền trên máy của kênh tới khi xong", "check"), F("hold_for_review", "Dừng chờ tôi duyệt trước khi đăng: video và Shorts làm xong thì lưu trên máy, tôi xem, đánh dấu cảnh lỗi, rồi tự bấm đăng và chọn chế độ", "check"), F("privacy", "Chế độ khi đăng", "select", "private:Riêng tư|unlisted:Không công khai|public:Công khai"), F("publish_time", "Giờ công khai mỗi ngày (HH:MM, để trống = đăng ngay)"), F("publish_days", "Đăng vào các thứ (vd 3,5,7 = thứ Ba, Năm, Bảy; CN = Chủ nhật; để trống = mỗi ngày)"),
    F("keep_ready", "Giữ sẵn bao nhiêu video (server tự tạo thêm khi số video đã làm hoặc đang làm chờ đăng ít hơn số này; 0 = tắt)", "number"),
    F("shorts_teaser", "Mỗi tập dài tự cắt một Shorts dọc, phụ đề chữ lớn chạy theo lời đọc, đăng kèm link về tập đầy đủ", "check"), F("shorts_seconds", "Độ dài Shorts tối đa (20–59 giây)", "number"),
    F("teaser_pick", "Shorts cắt từ đoạn nào", "select", "best:Đoạn hay nhất (AI đọc cả tập, chọn đoạn mở đầu cuốn, có cảm xúc, dừng ở chỗ còn bỏ ngỏ; không lộ kết)|opening:Đoạn mở đầu tập"),
    F("compile_day", "Bản gộp hằng tuần vào thứ (vd CN; để trống = không gộp): máy ghép các tập mới trong tuần thành một video dài, có chương mục"),
    F("compile_count", "Bản gộp lấy tối đa bao nhiêu tập (2–10)", "number"), F("compile_time", "Giờ đăng bản gộp (HH:MM)"),
    F("viewer_story_day", "“Chuyện bạn kể” mỗi tuần vào thứ (vd 6; để trống = tắt): máy đọc bình luận, AI chọn một ký ức người xem kể, làm thành tập có ghi tên người gửi"),
    F("viewer_story_name", "Tên mục (vd Chuyện bạn kể)"),
    F("category_id", "Mã danh mục (27 = Giáo dục, 24 = Giải trí, 22 = Con người & Blog)"), F("made_for_kids", "Nội dung dành cho trẻ em", "check")]],
];
// One small group per thing (language, format, length, Short, subtitles...): the owner found the big groups hard to read
(() => {
  const RULES = [
    ["Tiêu đề video", ["title_style", "title_rules"]],
    ["Duyệt kịch bản", ["ai_review", "script_review_passes"]],
    ["Nội quy xưởng", ["script_first", "video_check", "director"]],
    ["Đội marketing", ["marketing"]],
    ["Thumbnail", ["thumb_font", "thumb_template", "thumb_face", "thumb_layout", "thumb_color"]],
    ["Dựng & hiệu ứng", ["transition", "edit_rhythm", "motion_graphics", "explainer_graphics", "map_look", "parallax", "history_marks", "look", "motion_strength", "ai_clips"]],
    ["Hình ảnh", ["style_prompt", "negative_prompt", "picture_reuse", "picture_hold", "chapter_keys", "hook_pictures", "figure_style", "image_learn", "scene_refs"]],
    ["Phụ đề", ["subtitle_enabled", "subtitle_font", "subtitle_size", "subtitle_color", "subtitle_style", "subtitle_highlight", "sub_numbers"]],
    ["Âm thanh & nhạc", ["character_voices", "voice_direction", "voice_pace", "voice_master", "sfx", "sound_on_peer", "music_mood"]],
    ["Cách kể", ["tone", "narrator"]],
    ["Tiếng động ElevenLabs", ["sfx_api"]],
    ["Short", ["shorts_teaser", "shorts_seconds", "teaser_pick"]],
    ["Khán giả mục tiêu", ["audience"]],
    ["Nhân vật lặp lại", ["characters"]],
  ];
  CH_FIELDS.find(([t]) => t.startsWith("Nội dung kênh"))?.[1].push(F("narrator", "Ngôi kể", "select", ":AI tự chọn hợp với kênh|first:Ngôi thứ nhất: người kể xưng tôi|third:Ngôi thứ ba: người dẫn chuyện đứng ngoài|host:Người dẫn nói chuyện trực tiếp với khán giả"));
  const byKey = Object.fromEntries(CH_FIELDS.flatMap(([, fs]) => fs).map((f) => [f.key, f])), taken = new Set(RULES.flatMap(([, ks]) => ks));
  if (byKey.title_style) byKey.title_style.wide = true;
  const out = [];
  for (const [t, fs] of CH_FIELDS) {
    for (const f of fs) { const r = RULES.find(([, ks]) => ks.includes(f.key)); if (r && !out.some(([x]) => x === r[0])) out.push([r[0], r[1].map((k) => byKey[k]).filter(Boolean)]); }
    const rest = fs.filter((f) => !taken.has(f.key));
    if (rest.length) out.push([t.startsWith("Facebook") ? "Facebook" : t, rest]);
  }
  CH_FIELDS.splice(0, CH_FIELDS.length, ...out);
})();
const HINT = {
  niche: "Kênh làm về cái gì. AI đọc dòng này để hiểu kênh. Vd: chuyện mẹ chồng nàng dâu.",
  topics: "Chia chủ đề chính thành vài mảng nhỏ để video không trùng lặp. Khi bạn bấm Tạo video mà không gõ chủ đề, AI chọn một mảng ở đây rồi tự nghĩ nội dung. Để trống = AI tự nghĩ theo chủ đề chính.",
  audience: "Ai xem kênh này. Giúp AI chọn cách nói phù hợp.",
  tone: "Cách kể chuyện. Vd: gần gũi, hài hước.",
  script_rules: "Điều AI luôn phải làm hoặc tránh trong mọi video. Vd: kết có hậu, không nói tục.",
  characters: "Tên + tính cách + ngoại hình từng người, để các video dùng chung nhân vật và ảnh vẽ giống nhau.",
  content_type: "Kiến thức = AI tra cứu trên web rồi viết. Truyện kể = AI tự sáng tác câu chuyện.",
  style_prompt: "Phong cách vẽ áp cho mọi ảnh (viết tiếng Anh). Không rành thì để nguyên.",
  ai_clips: "Số cảnh được làm thành clip chuyển động bằng AI. Cần GPU mạnh; máy yếu để 0.",
  publish_time: "Vd 19:30 = mỗi ngày tự công khai một video lúc 19:30.",
  title_style: "Theo tập / theo chương: app tự đánh số (Tập 1, Tập 2...), AI chỉ đặt tên. Các kiểu khác: AI viết 6 tiêu đề theo kiểu đó rồi chọn 1; mọi kiểu đều phải đúng nội dung video.",
};
function field(f, val) {
  const id = "c-" + f.key;
  if (f.type === "check") return `<label class="check"><input type="checkbox" id="${id}" ${val ? "checked" : ""}> ${f.label}</label>`;
  const ph = PH[f.key] ? ` placeholder="${esc(PH[f.key])}"` : "";
  const hint = HINT[f.key] ? `<div class="muted" style="margin-top:3px">${HINT[f.key]}</div>` : "";
  if (f.type === "area") return `<div class="wide"><label for="${id}">${f.label}</label><textarea id="${id}" rows="3"${ph}>${esc(val)}</textarea>${hint}</div>`;
  if (f.type === "select") return `<div${f.wide ? ' class="wide"' : ""}><label>${f.label}</label><select id="${id}">${f.extra.split("|").map((o) => { const i = o.indexOf(":"), v = o.slice(0, i), t = o.slice(i + 1); return `<option value="${v}" ${v === String(val) ? "selected" : ""}>${t}</option>`; }).join("")}</select>${hint}</div>`;
  return `<div><label for="${id}">${f.label}</label><input id="${id}" type="${f.type}" value="${esc(val)}"${ph}>${hint}</div>`;
}
// small changes to the drawn form: a list editor for the line-per-item fields, the research switch, the narrator labels
function chFormTouches(el, cfg) {
  chFormPictures(el);
  setTimeout(() => window.VFStylePicker?.(), 0);   // the ready-made picture styles, wherever the style field is drawn (a drawer too)
  const story = ["story", "book"].includes(cfg.content_type);
  const r = el.querySelector("#c-research")?.closest("label");
  if (r) { r.classList.add("big-opt"); r.closest(".grid")?.prepend(r);
    r.innerHTML = r.innerHTML.replace(/Kênh kiến thức: |\. Kênh truyện kể không dùng mục này: AI nghĩ dàn ý cho từng tập\./g, "").replace("AI tự tìm hiểu", "AI tự tìm hiểu");
    if (story) r.style.display = "none"; }
  const tone = el.querySelector("#c-tone")?.closest("div"); if (tone) tone.querySelector("label").textContent = story ? "Phong cách kể chuyện" : "Giọng văn";
  const who = el.querySelector("#c-narrator")?.closest("div"); if (who && story) who.style.display = "none";
  for (const [key, ph, add] of [["script_rules", "Vd: kết có hậu, không nói tục", "Thêm điều"], ["topics", "Vd: chuyện mẹ chồng nàng dâu", "Thêm mảng"], ["title_rules", "Vd: 30–55 ký tự, viết hoa chữ cái đầu mỗi từ", "Thêm quy tắc"]]) {
    const ta = el.querySelector("#c-" + key); if (!ta || ta.dataset.list) continue;
    ta.dataset.list = "1"; ta.hidden = true;
    const box = document.createElement("div"); box.className = "line-list"; ta.after(box);
    const sync = () => { ta.value = [...box.querySelectorAll("input")].map((i) => i.value.trim()).filter(Boolean).join("\n"); ta.dispatchEvent(new Event("input", { bubbles: true })); };
    const row = (v = "") => { const d = document.createElement("div"); d.className = "line-row";
      d.innerHTML = `<button type="button" class="line-del" aria-label="Xoá dòng này" title="Xoá dòng này">×</button><input value="${esc(v)}" placeholder="${esc(ph)}" aria-label="${esc(add)}">`;
      d.querySelector("input").oninput = sync; d.querySelector("button").onclick = () => { d.remove(); sync(); }; return d; };
    String(ta.value || "").split("\n").map((x) => x.trim().replace(/^[-•*]\s*/, "")).filter(Boolean).forEach((v) => box.append(row(v)));
    const more = document.createElement("button"); more.type = "button"; more.className = "btn small line-add"; more.textContent = "+ " + add;
    more.onclick = () => { const d = row(); box.insertBefore(d, more); d.querySelector("input").focus(); };
    box.append(more);
  }
}
// the channel form's controls that read better as pictures and notes than as bare inputs
function chFormPictures(el) {
  const fmt = el.querySelector("#c-format");
  if (fmt && !fmt.dataset.tiles) {
    fmt.dataset.tiles = "1"; fmt.hidden = true;
    const box = document.createElement("div"); box.className = "fmt-pick"; box.setAttribute("role", "radiogroup"); box.setAttribute("aria-label", "Khung hình");
    box.innerHTML = [["long", "Video dài", "Ngang 16:9 · xem trên máy tính, TV, YouTube thường", "h"], ["short", "Short", "Dọc 9:16 · xem trên điện thoại, YouTube Shorts", "v"]].map(([v, t, sub, o]) =>
      `<button type="button" role="radio" class="fmt-tile" data-fmt="${v}" aria-checked="${fmt.value === v}"><span class="fmt-shape ${o}" aria-hidden="true"></span><b>${t}</b><small>${sub}</small></button>`).join("");
    fmt.after(box);
    box.onclick = (e) => { const b = e.target.closest("[data-fmt]"); if (!b) return; fmt.value = b.dataset.fmt; fmt.dispatchEvent(new Event("change", { bubbles: true })); box.querySelectorAll("[data-fmt]").forEach((x) => x.setAttribute("aria-checked", x === b)); };
  }
  const dur = el.querySelector("#c-duration_min");
  if (dur && !dur.dataset.note) {
    dur.dataset.note = "1";
    const n = document.createElement("small"); n.className = "muted dur-note";
    n.innerHTML = "Muốn bật kiếm tiền: YouTube cần 1.000 người đăng ký và 4.000 giờ xem công khai trong 12 tháng; video dài <b>8 phút trở lên</b> mới đặt được quảng cáo giữa video, <b>10–20 phút</b> tích giờ xem nhanh nhất. Video càng dài thì càng nhiều cảnh, giọng và ảnh, nên <b>làm càng lâu</b> (gần như tỉ lệ với số phút).";
    dur.after(n);
  }
  const col = el.querySelector("#c-subtitle_color");
  if (col && !el.querySelector(".sub-preview")) {
    const grid = col.closest(".grid"), pv = document.createElement("div");
    pv.className = "sub-preview wide"; pv.setAttribute("aria-label", "Xem trước phụ đề");
    grid.append(pv);
    const draw = () => {
      const v = (k) => el.querySelector("#c-" + k), on = v("subtitle_enabled")?.checked !== false, style = v("subtitle_style")?.value || "page";
      const size = +(v("subtitle_size")?.value || 0) || 0, color = v("subtitle_color")?.value || "#ffffff", hi = v("subtitle_highlight")?.value || "#ffd400";
      const font = (v("subtitle_font")?.value || "").trim(), nums = v("sub_numbers")?.checked !== false;
      const vert = (el.querySelector("#c-format")?.value || "long") === "short";
      const words = ["Bà", "Mận", "đã", "đợi", "suốt", nums ? "<span class=hi>30 năm</span>" : "30 năm", "ở", "đầu", "làng."];
      const text = style === "word" ? `<span class="hi">đợi suốt</span>` : style === "karaoke" ? words.map((w, i) => i < 4 ? `<span class="hi">${w}</span>` : w).join(" ") : words.join(" ");
      pv.innerHTML = `<span class="eyebrow">Xem trước</span><div class="sub-frame ${vert ? "v" : "h"}">${on ? `<div class="sub-line ${style}" style="color:${esc(color)};--hi:${esc(hi)};${font ? `font-family:${esc(font)},var(--ui);` : ""}font-size:${size ? Math.max(10, Math.min(40, size / (vert ? 3.2 : 2.6))) : style === "word" ? 26 : vert ? 15 : 17}px">${text}</div>` : '<div class="sub-off">Không chèn phụ đề</div>'}</div>`;
    };
    grid.addEventListener("input", draw); grid.addEventListener("change", draw); el.querySelector("#c-format")?.addEventListener("change", draw);
    draw();
  }
}
const LANG_FLAG = { vi: "vn", ja: "jp", en: "us", es: "es", pt: "br", fr: "fr", de: "de", it: "it", pl: "pl", ro: "ro", id: "id", ko: "kr", zh: "cn", th: "th" };
function renderChannelForm(el) {
  const c = editChannel, cfg = c.config, part = chPart;
  // one channel form at a time: a form drawn in a drawer or a tab would share its field ids with one already on the
  // page, and saving reads fields by id. The other form goes; the page is drawn again when the drawer closes.
  document.querySelectorAll('[id^="c-"]').forEach((n) => { if (!el.contains(n)) n.removeAttribute("id"); });
  const dlg = el.closest("dialog");
  if (dlg && !dlg.dataset.redraw) { dlg.dataset.redraw = "1"; dlg.addEventListener("close", () => { delete dlg.dataset.redraw; setTimeout(render, 0); }, { once: true }); }
  el.innerHTML = `<div class="card">${c.id ? "" : "<h2>Kênh mới</h2>"}
    ${c.id ? "" : `${note("Chỉ cần điền 3 thứ: <b>Tên kênh</b>, <b>Ngôn ngữ</b> và <b>① Chủ đề chính</b>. Mọi mục khác đã có mặc định dùng được ngay — chỉnh sau cũng được.")}
    <div class="grid"><div><label for="c-name">Tên kênh</label><input id="c-name" value="${esc(c.name)}" placeholder="Vd: Chuyện Nhà Mình"></div></div>`}
    <h3>Nhận diện &amp; thị trường</h3>
    <div class="grid">
      <div><label for="c-name_vi">Tên tiếng Việt hiển thị trong ngoặc <span class="muted">(cho kênh ngoại ngữ)</span></label><input id="c-name_vi" value="${esc(cfg.name_vi || "")}" placeholder="Vd: Sự Thật Nước Đức"></div>
      <div><label for="c-country">Quốc gia khán giả mục tiêu (cờ hiển thị)</label><select id="c-country">${(window.VFLegacyPlus?.COUNTRIES || [["", "Tự theo ngôn ngữ kênh"]]).map(([v, t]) => `<option value="${esc(v)}" ${v === (cfg.country || "") ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></div>
      <div class="wide"><label for="c-flow_url">Link dự án Google Flow <span class="muted">(tuỳ chọn · để mở đúng dự án Flow 0 credit của kênh)</span></label><input id="c-flow_url" value="${esc(cfg.flow_url || "")}" placeholder="https://labs.google/fx/vi/tools/flow/project/..."></div>
    </div>
    <h3>Ngôn ngữ</h3>
    <div class="wide lang-pick" role="radiogroup" aria-label="Ngôn ngữ của kênh">${Object.entries(S.languages).map(([k, l]) => `<button type="button" role="radio" class="lang-tile" data-lang="${k}" aria-checked="${cfg.language === k}"><img src="https://flagcdn.com/w80/${LANG_FLAG[k] || "un"}.png" alt="" width="40" height="30" loading="lazy"><span>${esc(l.label)}</span></button>`).join("")}
      <select id="c-language" hidden>${Object.entries(S.languages).map(([k, l]) => `<option value="${k}" ${cfg.language === k ? "selected" : ""}>${esc(l.label)}</option>`).join("")}</select></div>
    <h3>Định dạng</h3>
    <div class="grid"><div><label>Khung hình</label><select id="c-format"><option value="long" ${cfg.format === "long" ? "selected" : ""}>Video dài 16:9</option><option value="short" ${cfg.format === "short" ? "selected" : ""}>Short dọc 9:16</option></select></div></div>
    <h3>Thời lượng</h3>
    <div class="grid"><div><label>Video dài (phút)</label><input id="c-duration_min" type="number" min="1" max="30" value="${cfg.duration_min}"></div></div>
    ${(([title, fs]) => `<h3>Nội dung kênh</h3><div class="grid">${fs.map((f) => field(f, cfg[f.key])).join("")}</div>`)(CH_FIELDS.find(([t]) => t.startsWith("Nội dung kênh")))}
    ${S.settings.machine_mode ? "" : `    <h3>AI & nguồn gen cho kênh này <span class="muted" style="font-weight:400">(để trống = theo mặc định ở Cài đặt)</span></h3>
    <div class="grid">
      ${(() => {
        const sel = (key, label, opts, cur) => `<div><label>${label}</label><select id="c-${key}">${opts.map(([v, t]) => `<option value="${v}" ${v === (cur || "") ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></div>`;
        const imgP = (S.api_providers?.image || []).map((p) => [p.id, `${p.label} — ${ptag(p)}`]);
        const musP = (S.api_providers?.music || []).map((p) => [p.id, `${p.label} — ${ptag(p)}`]);
        return [
          `<div><label>AI viết kịch bản (chọn kèm model)</label>${aiSelect("c-writer_ai", cfg.writer_ai, [["", "Mặc định (theo Cài đặt)"]])}</div>`,
          `<div><label>AI duyệt kịch bản</label>${aiSelect("c-reviewer_ai", cfg.reviewer_ai, [["", "Mặc định (theo Cài đặt)"]])}</div>`,
          sel("image_provider", "Nguồn ảnh", [["", "Mặc định (theo Cài đặt)"], ["flow", "Google Flow · Prompt thủ công / Chrome Extension (0 credit)"], ["comfyui", "ComfyUI (local / máy phụ / GPU thuê)"], ["placeholder", "Giả lập (không GPU)"], ...imgP], cfg.image_provider),
          sel("face_provider", "Giữ mặt nhân vật (vẽ từ ảnh chân dung)", [["", "Tắt (vẽ theo mô tả chữ, rẻ nhất)"], ["comfyui", "ComfyUI trên máy (miễn phí; cần workflow FLUX 3 Klein, card ≥ 20 GB)"], ...(S.api_providers?.image || []).filter((p) => p.ref).map((p) => [p.id, `${p.label} — ${ptag(p)}`])], cfg.face_provider),
          sel("music_provider", "Nguồn nhạc", [["", "Mặc định (theo Cài đặt)"], ["comfyui", "ACE-Step (ComfyUI)"], ["library", "Thư mục data/music"], ["none", "Không nhạc"], ...musP], cfg.music_provider),
        ].join("");
      })()}
    </div>
    <div class="muted" style="margin-top:4px">API key nhập ở trang <a href="#/connect">Kết nối</a>. Giọng đọc chọn ở mục "Giọng đọc" bên dưới (có các engine API).</div>`}
    <h3>Giọng đọc</h3>
    <div class="grid">
      <div><label>Engine</label><select id="c-tts_engine"></select></div>
      <div><label>Giọng</label><select id="c-tts_voice"></select><div class="muted" id="c-voice-note"></div></div>
      <div><label>Tinh chỉnh tốc độ (1 = theo "Nhịp đọc" ở mục Hiệu ứng)</label><input id="c-tts_speed" type="number" step="0.05" min="0.5" max="2" value="${cfg.tts_speed}"></div>
      <div class="wide" id="c-clone">
        <label>Giọng mẫu để nhân bản (5-10 giây, sạch, một người nói). VieNeu: tuỳ chọn, thay cho giọng có sẵn. F5-TTS: bắt buộc.</label>
        <div class="row"><input id="c-ref-file" type="file" accept="audio/*"><span class="muted fit" id="c-ref-name">${esc(cfg.tts_ref_audio || "chưa chọn")}</span><button class="btn small fit" id="c-ref-clear">Bỏ giọng mẫu</button></div>
        <label style="margin-top:6px">Lời thoại chính xác của đoạn giọng mẫu (F5-TTS cần)</label><input id="c-tts_ref_text" value="${esc(cfg.tts_ref_text)}" placeholder="Vd: xin chào các bạn, hôm nay mình kể một câu chuyện nhỏ">
        <div class="muted">Chỉ dùng giọng của chính bạn hoặc giọng bạn được phép dùng.</div>
      </div>
      <div class="wide"><label>Cách đọc riêng (mỗi dòng: từ=cách đọc). Claude sẽ dùng khi viết lời cho giọng đọc.</label><textarea id="c-pronunciations" rows="2" placeholder="YouTube=diu túp">${esc(cfg.pronunciations)}</textarea></div>
      <div class="wide row"><input id="c-preview-text" placeholder="Câu đọc thử (để trống = câu mặc định)"><button class="btn fit" id="c-preview">Nghe thử giọng</button><audio id="c-audio" controls class="fit" style="height:34px"></audio></div>
    </div>
    ${CH_FIELDS.filter(([t]) => !t.startsWith("Nội dung kênh")).map(([title, fs]) => `<h3>${title}</h3><div class="grid">${title === "Short" ? `<div><label>Thời lượng Short (giây)</label><input id="c-duration_sec" type="number" min="15" max="180" value="${cfg.duration_sec}"></div>` : ""}${fs.map((f) => field(f, cfg[f.key])).join("")}</div>`).join("")}
    </div><div class="savebar">${c.id ? `<input type="hidden" id="c-name" value="${esc(c.name)}">` : ""}<button class="btn primary" id="c-save">Lưu kênh</button><button class="btn" id="c-cancel">Huỷ</button><span class="spacer"></span>${c.id ? '<button class="btn danger" id="c-delete">Xoá kênh</button>' : ""}</div>`;
  chFormTouches(el, cfg);
  el.querySelectorAll(".lang-tile").forEach((b) => { b.onclick = () => {
    const sel = $("#c-language"); sel.value = b.dataset.lang; sel.dispatchEvent(new Event("change", { bubbles: true }));
    el.querySelectorAll(".lang-tile").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
  }; });
  VFStudio.organize(el.querySelector(":scope > .card"), "Thiết lập kênh");
  chFormParts(el);
  VFStudio.dirtyStatus(el);
  const read = () => {
    const out = { ...cfg };
    for (const k of ["name_vi", "country", "flow_url", "language", "format", "tts_engine", "tts_voice", "tts_ref_text", "pronunciations", "writer_ai", "reviewer_ai", "image_provider", "music_provider", "face_provider"]) out[k] = $("#c-" + k) ? $("#c-" + k).value : cfg[k] ?? "";
    if (S.settings.machine_mode) out.tts_engine = cfg.tts_engine;   // the engine is Xưởng's: never taken from this form
    for (const k of ["duration_min", "duration_sec", "tts_speed"]) out[k] = +$("#c-" + k).value;
    for (const [, fs] of CH_FIELDS) for (const f of fs) { const e = $("#c-" + f.key); out[f.key] = f.type === "check" ? e.checked : f.type === "number" ? +e.value : e.value; }
    return out;
  };
  const vprov = (id) => (S.api_providers?.voice || []).find((p) => p.id === id);
  const fillEngines = () => {
    const lang = $("#c-language").value;
    const cur = cfg.tts_engine || (S.settings.machine_mode ? S.settings.voice_backend : "") || S.languages[lang].default_engine;   // the channel's own engine (Xưởng sets it)
    const local = S.languages[lang].engines.filter((k) => S.engines[k]).map((k) => [k, S.engines[k].label]);
    const apiOpts = (S.api_providers?.voice || []).map((p) => [p.id, `${p.label} — API ${p.price != null ? "$" + p.price + "/" + p.unit : ""}`]);
    $("#c-tts_engine").innerHTML = [...local, ...apiOpts].map(([k, label]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${esc(label)}</option>`).join("");
    if (S.settings.machine_mode) { const w = $("#c-tts_engine").closest("div"); w.hidden = true; w.insertAdjacentHTML("afterend", `<div class="muted fl-engine">Đọc bằng <b>${esc(($("#c-tts_engine").selectedOptions[0]?.textContent || cur).split(" — ")[0])}</b> (chọn ở <a href="#/factory">Xưởng</a>)</div>`); }
    fillVoices();
  };
  const fillVoices = async () => {
    const eng = $("#c-tts_engine").value, sel = $("#c-tts_voice"), note = $("#c-voice-note");
    sel.innerHTML = `<option value="${esc(cfg.tts_voice)}">${esc(cfg.tts_voice || "(mặc định)")}</option>`;
    note.textContent = "";
    $("#c-clone").style.display = ["vieneu", "f5vi"].includes(eng) ? "" : "none";
    const p = vprov(eng);
    if (p) {  // an API voice provider: use its preset voice list (no local engine call)
      const voices = p.voices || [];
      sel.innerHTML = (voices.length ? voices : [{ id: p.voice || "", name: p.voice || "(mặc định)" }]).map((v) => { const id = v.id ?? v, name = v.name ?? v; return `<option value="${esc(id)}" ${id === cfg.tts_voice ? "selected" : ""}>${esc(name)}</option>`; }).join("");
      note.innerHTML = `Cần API key <b>${esc(p.key)}</b> (trang Cài đặt). ${p.driver === "elevenlabs" ? "Đây là vài giọng có sẵn; dùng Voice ID riêng thì thêm vào providers.json." : ""} <a href="${p.pricing_url}" target="_blank">Bảng giá</a>`;
      return;
    }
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
  $("#c-cancel").onclick = async () => { if (part) return el.closest("dialog")?.close(); if (await leaveOk()) { dirty = false; c.id ? go("channel", c.id) : go("home"); } };
  if ($("#c-delete")) $("#c-delete").onclick = async () => { if (await sure(`Xoá kênh "${c.name}"?\nNhân vật, chân dung và sách của kênh bị xoá theo; kết nối Facebook bị ngắt. Video đã tạo vẫn giữ file.`, "Xoá kênh", true)) act(async () => { await api(`/api/channels/${c.id}`, "DELETE"); dirty = false; await loadState(); go("home"); }); };
  el._chRead = read;
  $("#c-save").onclick = () => act(async () => { const r = await api("/api/channels", "POST", { id: c.id, name: $("#c-name").value, config: read() }); dirty = false; await loadState(); if (part) el.closest("dialog")?.close(); else go("channel", r.id); }, "Đã lưu kênh.");
  fillEngines();
}

// -------------------------------------------------------------------- system
let sysTimer = null;
// --- free local face keeping: the app sets it up by itself; the owner only pastes the token ---------
let lfTimer = null;
const SKIP_WORDS = "tôi chấp nhận";
// The configuration recommended for this machine (best quality it runs, faces kept where the card allows,
// the tokens / keys it needs) is not optional: a big banner on top of every page until the machine is on it.
// Skipping it takes typing "tôi chấp nhận".
async function drawLocalFaces() {
  const box = $("#lf-card");
  if (!box) return;
  let f; try { f = await api("/api/faces"); } catch { return; }
  if (!$("#lf-card")) return;
  const onSystem = route.page === "system";
  const banner = f.pending && !f.skipped;
  if (!banner && !(onSystem && (f.skipped || f.faces))) { box.innerHTML = ""; return; }
  const ico = (ok) => ok === true ? icon("ok", "ok") : ok === false ? icon("bad", "bad") : icon("off", "off");
  if (!banner) {  // System page, after it is done or skipped: one quiet card with a way back
    box.innerHTML = `<div class="card"><div class="head"><h2>Cấu hình đề xuất cho máy này: ${esc(f.plan.label)}</h2><span class="badge ${f.skipped ? "warn" : "ok"}">${f.skipped ? "Đã bỏ qua" : "Đang dùng"}</span></div>
      <div class="muted">${f.skipped ? "Bạn đã chọn bỏ qua: máy không chạy cấu hình cho chất lượng tốt nhất" + (f.faces ? " và nhân vật không giữ được mặt." : ".") : "Máy đang dùng đúng cấu hình đề xuất" + (f.faces ? ", nhân vật giữ đúng mặt ở mọi cảnh." : ".")}</div>
      <div class="row" style="margin-top:8px"><button class="btn small fit" id="lf-go">${f.skipped ? "Bật lại và thiết lập ngay" : "Kiểm tra lại"}</button></div></div>`;
    $("#lf-go").onclick = () => act(async () => { await api("/api/faces/start", "POST"); drawLocalFaces(); }, "Đang kiểm tra...");
    return;
  }
  const tokenNeeded = ["token_none", "token_bad", "token_terms"].includes(f.state);
  const keyNeeded = f.state === "apikey" || f.plan.api_needed;
  const done = f.steps.filter((s) => s.ok === true).length, total = f.steps.length;
  const box2 = (color, inner) => `<div style="margin-top:18px;padding:18px;border-radius:12px;background:rgba(${color},.12);border:1px solid rgba(${color},.5)">${inner}</div>`;
  const big = "font-size:17px;padding:12px";
  const guide = tokenNeeded ? box2("255,190,60", `<div style="font-size:20px;font-weight:700;margin-bottom:8px">${icon("warn")} Việc bạn cần làm: ${esc(f.msg)}</div>
      <ol style="margin:6px 0 12px 22px;padding:0;font-size:16px;line-height:1.7">
      <li>Đăng nhập (hoặc đăng ký miễn phí) <a href="https://huggingface.co/join" target="_blank">huggingface.co</a>.</li>
      ${f.token_link ? `<li>Mở <a href="${f.token_link}" target="_blank"><b>trang model</b></a>, bấm <b>Agree and access repository</b> (đồng ý điều khoản).</li>` : ""}
      <li>Mở <a href="${f.tokens_link}" target="_blank"><b>trang token</b></a>, bấm <b>Create new token</b>, chọn loại <b>Read</b>, bấm Create, chép token (bắt đầu bằng hf_).</li>
      <li>Dán vào ô dưới, bấm <b>Lưu token và làm tiếp</b>. Token chỉ lưu trên máy này; đừng gửi cho ai.</li></ol>
      <div class="row"><input id="lf-token" type="password" placeholder="hf_..." autocomplete="off" style="flex:1;min-width:260px;${big}"><button class="btn primary fit" id="lf-save" style="${big} 22px">Lưu token và làm tiếp</button></div>`) : "";
  const keyForm = keyNeeded && f.api_names.length ? box2("255,190,60", `<div style="font-size:20px;font-weight:700;margin-bottom:8px">${icon("warn")} Việc bạn cần làm: nhập API key để tạo ảnh</div>
      <div style="font-size:16px;line-height:1.6;margin-bottom:10px">Card đồ họa máy này không đủ vẽ ảnh trên máy, nên ảnh (và nhạc) lấy qua nhà cung cấp API. Tạo API key ở trang của nhà cung cấp (vd <a href="https://replicate.com/account/api-tokens" target="_blank">Replicate</a>, ảnh FLUX schnell khoảng $0.003/ảnh), dán vào đây. Key chỉ lưu trên máy này.</div>
      <div class="row"><select id="lf-kname" style="${big}">${f.api_names.map((n) => `<option>${esc(n)}</option>`).join("")}</select><input id="lf-key" type="password" placeholder="API key" autocomplete="off" style="flex:1;min-width:240px;${big}"><button class="btn primary fit" id="lf-ksave" style="${big} 22px">Lưu key và làm tiếp</button></div>`) : "";
  // A worker types no key: the token / API key it is waiting for is set on the portal and arrives within 5 minutes
  const onPortal = (what) => box2("255,190,60", `<div style="font-size:20px;font-weight:700;margin-bottom:8px">${icon("warn")} Đang chờ ${what} từ server</div>
      <div style="font-size:16px;line-height:1.6">Máy này lấy ${what} từ server. Nhập ở portal ${S.cloud?.portal_url ? `<a href="${esc(S.cloud.portal_url)}" target="_blank" rel="noopener"><b>${esc(S.cloud.portal_url)}</b></a>` : ""} → <b>Tài khoản &amp; dịch vụ AI</b>; máy nhận trong vòng 5 phút rồi tự thiết lập tiếp.</div>`);
  const other = !tokenNeeded && !keyNeeded && ["disk", "comfy_busy", "comfy_unknown", "error"].includes(f.state) && !f.running
    ? box2("255,90,90", `<div style="font-size:16px"><b>${f.state === "error" ? "Lỗi" : "Đang chờ bạn"}:</b> ${esc(f.msg)}</div><div style="margin-top:10px"><button class="btn primary fit" id="lf-go" style="font-size:16px;padding:10px 20px">Làm tiếp</button></div>`) : "";
  const changes = f.changes.length ? `<div class="table-wrap" style="margin-top:14px"><table style="font-size:15px"><thead><tr><th>Cài đặt</th><th>Đang dùng</th><th>Đề xuất</th></tr></thead><tbody>${f.changes.map((c) => `<tr><td>${esc(c.what)}</td><td class="muted">${esc(c.now)}</td><td><b>${esc(c.new)}</b></td></tr>`).join("")}</tbody></table></div>` : "";
  const imgs = f.test_images.length ? `<div class="row" style="margin-top:14px;gap:10px">${f.test_images.map((n) => `<a href="/api/faces/test/${n}" target="_blank"><img src="/api/faces/test/${n}?t=${Date.now()}" alt="${esc(n)}" style="height:140px;border-radius:8px"></a>`).join("")}<span class="muted">Ảnh chạy thử: chân dung, rồi cảnh vẽ theo đúng khuôn mặt đó.</span></div>` : "";
  const headline = f.faces ? `Cấu hình đề xuất: ${esc(f.plan.label)} + giữ mặt nhân vật` : `Cấu hình đề xuất cho máy này: ${esc(f.plan.label)}`;
  const why = f.faces
    ? `Máy <b>${esc(f.plan.gpu)}</b> (RAM ${f.plan.ram_gb} GB) chạy được cấu hình tốt hơn đang dùng. App <b>tự cài đặt, tải model, chạy thử rồi áp dụng</b>: ảnh đẹp nhất máy chạy được, nhân vật giữ đúng khuôn mặt, dáng người, quần áo ở mọi cảnh, không tốn tiền API.`
    : `Theo cấu hình máy <b>${esc(f.plan.gpu)}</b> (RAM ${f.plan.ram_gb} GB), app <b>tự cài đặt và áp dụng</b> cấu hình cho chất lượng tốt nhất máy này chạy được.`;
  box.innerHTML = `<section style="margin:0 0 18px;padding:28px 30px;border-radius:16px;border:3px solid var(--primary);background:linear-gradient(135deg, rgba(59,130,246,.22), rgba(168,85,247,.16));box-shadow:0 8px 30px rgba(0,0,0,.25)">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap">
      <div style="flex:1;min-width:300px">
        <div style="font-size:14px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;opacity:.8">Bắt buộc · cập nhật cấu hình cho máy này</div>
        <div style="font-size:32px;font-weight:800;line-height:1.2;margin:6px 0 10px">${headline}</div>
        <div style="font-size:17px;line-height:1.55">${why}${f.plan.need_gb ? ` Cần tải khoảng <b>${f.plan.need_gb} GB</b>.` : ""}</div>
      </div>
      <div style="text-align:center;min-width:150px"><div style="font-size:44px;font-weight:800">${done}/${total}</div><div class="muted">bước đã xong</div>
        <div style="margin-top:6px;font-weight:700">${f.running ? "Đang tự thiết lập..." : tokenNeeded ? "Đang chờ token" : keyNeeded ? "Đang chờ API key" : "Chưa xong"}</div></div>
    </div>
    <div class="bar" style="margin:16px 0 6px;height:10px"><i style="width:${Math.round(100 * done / total)}%"></i></div>
    ${isWorker() ? (tokenNeeded ? onPortal("token Hugging Face") : keyNeeded ? onPortal("API key nhà cung cấp ảnh") : "") : guide + keyForm}${other}${changes}
    <table style="margin-top:10px;font-size:15px">${f.steps.map((s) => `<tr><td class="st">${ico(s.ok)}</td><td><b>${esc(s.title)}</b><div class="muted">${esc(s.detail || "")}</div></td></tr>`).join("")}</table>
    ${imgs}
    ${f.log.length ? `<details ${f.running ? "open" : ""} style="margin-top:12px"><summary class="muted">Nhật ký thiết lập</summary><pre class="log" style="max-height:200px;overflow:auto;white-space:pre-wrap">${esc(f.log.join("\n"))}</pre></details>` : ""}
    <div class="row" style="margin-top:16px;gap:10px;align-items:center">
      ${!f.running && !tokenNeeded && !keyNeeded && !other ? `<button class="btn primary fit" id="lf-go" style="font-size:18px;padding:12px 26px">Thiết lập ngay</button>` : ""}
      <span style="flex:1"></span><button class="btn small fit" id="lf-skip" title="Giữ cấu hình hiện tại">Bỏ qua…</button></div>
  </section>`;
  if ($("#lf-save")) $("#lf-save").onclick = () => act(async () => {
    const r = await api("/api/faces/token", "POST", { token: $("#lf-token").value });
    if (!r.ok) toast(r.msg, 8000, true);
    drawLocalFaces();
  });
  if ($("#lf-ksave")) $("#lf-ksave").onclick = () => act(async () => {
    const key = $("#lf-key").value.trim();
    if (!key) { toast("Dán API key vào ô trước.", 5000, true); return; }
    await api("/api/setup/apikey", "POST", { name: $("#lf-kname").value, key });
    await api("/api/faces/start", "POST");
    await loadState();
    drawLocalFaces();
  }, "Đã lưu API key, đang thiết lập tiếp.");
  if ($("#lf-go")) $("#lf-go").onclick = () => act(async () => { await api("/api/faces/start", "POST"); drawLocalFaces(); }, "Đang thiết lập...");
  $("#lf-skip").onclick = async () => {
    const typed = await vfDialog(esc(`Bỏ qua cấu hình đề xuất nghĩa là:\n- máy không chạy cấu hình cho chất lượng tốt nhất nó chạy được${f.faces ? "\n- nhân vật KHÔNG giữ được mặt, dáng, quần áo giữa các cảnh" : ""}\n\nGõ đúng "${SKIP_WORDS}" để xác nhận bỏ qua:`), "Bỏ qua", true, true);
    if (typed === null) return;
    if (typed.normalize("NFC").trim().toLowerCase() !== SKIP_WORDS.normalize("NFC")) { toast(`Chưa bỏ qua: cần gõ đúng "${SKIP_WORDS}".`, 6000, true); return; }
    act(async () => { await api("/api/faces/skip", "POST", { confirm: typed.trim() }); clearTimeout(lfTimer); drawLocalFaces(); }, "Đã bỏ qua. Có thể bật lại ở trang Hệ thống.");
  };
  clearTimeout(lfTimer);
  if (f.running) lfTimer = setTimeout(drawLocalFaces, 3000);
}
async function renderSystem() {
  const [r, rec] = await Promise.all([api("/api/system"), api("/api/system/recommend")]);
  if (tab !== "system" || !$("#tab-system")) return;  // the user moved on while this was loading
  const el = $("#tab-system");
  const groups = {};
  r.rows.forEach((x) => (groups[x.group] ||= []).push(x));
  const running = new Set(r.tasks.filter((t) => t.status === "running").map((t) => t.key));
  const cur = S.settings, want = rec.settings;
  const same = Object.entries(want).every(([k, v]) => String(cur[k]) === String(v));
  const recCard = `<div class="card"><div class="head"><h2>Đề xuất cho máy này</h2><span class="badge ${same ? "ok" : "warn"}">${same ? "Đang dùng cấu hình đề xuất" : "Khác cấu hình hiện tại"}</span></div>
    ${recBody(rec)}
    <div class="row" style="margin-top:10px"><button class="btn primary fit" id="rec-apply">Áp dụng cấu hình đề xuất</button>${rec.missing.length ? `<button class="btn fit" id="rec-dl">Áp dụng và tải phần còn thiếu (~${rec.need_gb} GB)</button>` : ""}
      <button class="btn fit" id="rec-ai" ${S.claude_cli || S.ai.writer.ready ? "" : "disabled"}>${rec.by ? "Nhờ AI phân tích lại" : "Nhờ AI phân tích máy"}</button>
      <span class="muted">${rec.by ? "Đề xuất do AI đưa ra từ thông số máy và danh mục model của chương trình; tốc độ thực tế chưa đo." : "Đây là gợi ý theo mức VRAM và RAM, chưa đo trên máy bạn."} Mỗi máy chạy bản sao riêng nên có cấu hình riêng.</span></div></div>`;
  const updateCard = `<div class="card"><div class="head"><h2>Cập nhật app</h2></div>
    <div class="muted">Tải và cài bản mới nhất bằng một nút — giữ nguyên kênh, cài đặt và model. Chỉ áp dụng cho bản .exe.</div>
    <div class="row" style="margin-top:10px"><button class="btn primary fit" id="upd-check">Kiểm tra bản mới</button><span class="muted" id="upd-status"></span></div>
    <div style="margin-top:12px;max-width:520px"><label for="upd-mode">Tự cập nhật</label><select id="upd-mode">${[["idle", "Tự cài khi rảnh (không có video đang làm hay chờ, không ai thao tác 10 phút)"], ["now", "Có bản mới là tạm dừng hàng đợi và cài ngay, xong tự làm tiếp"], ["off", "Tắt, tôi tự bấm cập nhật"]].map(([k, l]) => `<option value="${k}" ${(S.settings.auto_update || "idle") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div></div>`;
  el.innerHTML = updateCard + recCard + note("Bên dưới là từng thành phần máy cần có. Mọi thứ được tải vào thư mục <b>tools/</b> và <b>data/</b> cạnh chương trình.") +
    Object.entries(groups).map(([g, rows]) => `<div class="card"><h2>${g}</h2><table>${rows.map((x) => `<tr>
      <td class="st">${x.ok === true ? icon("ok", "ok") + '<span class="sr-only">Đã có</span>' : x.ok === false && !x.optional ? icon("bad", "bad") + '<span class="sr-only">Còn thiếu</span>' : icon("off", "off") + '<span class="sr-only">Tuỳ chọn</span>'}</td>
      <td><b>${esc(x.title)}</b><div class="muted">${esc(x.detail)}${x.hint ? " · " + esc(x.hint) : ""}</div>${x.guide && x.ok !== true ? `<div style="margin-top:6px">${note(esc(x.guide))}</div>` : ""}</td>
      <td class="act">${x.install && x.ok !== true ? `<button class="btn small primary" data-inst="${x.key}" ${running.has(x.key) ? "disabled" : ""}>${running.has(x.key) ? "Đang cài..." : "Cài / tải"}</button>` : ""}
        ${x.link ? `<a class="btn small" href="${x.link}" target="_blank">${x.link_text || "Trang tải"}</a>` : ""}${x.settings ? '<button class="btn small" data-goto="settings">Mở Cài đặt</button>' : ""}
        ${x.key === "comfyui" && x.ok ? '<button class="btn small" data-comfy="start">Bật</button> <button class="btn small" data-comfy="stop">Tắt</button>' : ""}</td></tr>`).join("")}</table></div>`).join("") +
    `<div class="card"><div class="row"><h2 style="margin:0">Tiến trình cài đặt</h2><button class="btn small fit" id="sys-refresh">Kiểm tra lại</button></div><div id="sys-tasks"></div></div>`;
  drawTasks(r.tasks);
  window.VFLegacyPlus?.enhanceSystemPage?.(el);
  $("#sys-refresh").onclick = renderSystem;
  $("#upd-mode").onchange = (e) => act(async () => { await api("/api/settings", "POST", { auto_update: e.target.value }); await loadState(); }, "Đã lưu cách cập nhật.");
  $("#upd-check").onclick = () => act(async () => {
    const st = $("#upd-status"); st.textContent = "Đang kiểm tra...";
    const r = await api("/api/update/check");
    if (!r.available) { st.textContent = r.latest === r.current && !/^(Chỉ|Không)/.test(r.note || "") ? `Đã là bản mới nhất (${r.current}).` : r.note || `Đã là bản mới nhất (${r.current}).`; return; }
    st.innerHTML = `Có bản mới <b>${esc(r.latest)}</b> (đang dùng ${esc(r.current)}). <button class="btn small primary" id="upd-go">Cập nhật ngay</button>`;
    $("#upd-go").onclick = async () => { if (!(await sure("Tải và cài bản mới? Hàng đợi tạm dừng, video đang làm quay lại hàng đợi (giữ phần đã xong); app tự khởi động lại rồi làm tiếp. Kênh và model giữ nguyên."))) return; act(async () => {
      await api("/api/update/apply", "POST", { url: r.url });
      const poll = setInterval(async () => {
        let s; try { s = await api("/api/update/status"); } catch { clearInterval(poll); st.innerHTML = "<b>Đang khởi động lại…</b> chờ vài giây rồi mở lại app (Ctrl+F5)."; return; }
        st.textContent = s.error ? "Lỗi: " + s.error : s.step;
        if (s.error || (!s.running && !s.done && s.step === "")) clearInterval(poll);
      }, window.VF_REMOTE ? 5000 : 1500);
    }); };
  });
  $("#rec-apply").onclick = () => applyRec(false, renderSystem);
  if ($("#rec-dl")) $("#rec-dl").onclick = async () => { if (await sure(`Tải khoảng ${rec.need_gb} GB về máy này?`)) applyRec(true, renderSystem); };
  $("#rec-ai").onclick = () => analyseMachine(renderSystem);
  el.onclick = (e) => {
    const d = e.target.dataset;
    if (d.inst) act(async () => { await api("/api/system/install/" + d.inst, "POST"); renderSystem(); });
    if (d.goto) show(d.goto);
    if (d.comfy) act(async () => { await api("/api/system/comfy/" + d.comfy, "POST"); setTimeout(renderSystem, 4000); }, d.comfy === "start" ? "Đang bật ComfyUI (mất khoảng một phút)..." : "Đã tắt ComfyUI.");
  };
  clearInterval(sysTimer);
  let sysLast = 0;
  sysTimer = setInterval(async () => {
    if (tab !== "system") return clearInterval(sysTimer);
    if (window.VF_REMOTE && (document.hidden || Date.now() - sysLast < 5000)) return;
    sysLast = Date.now();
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
const ptag = (p) => (p.price != null ? `$${p.price}/${p.unit}` : "xem bảng giá");
// Combined AI choice = provider + model in one value "provider/model". Codex: "codex" (its own default),
// "codex/<model>" or "codex/<model>@<effort>", listed from the models the Codex CLI on this machine reports.
const codexOpts = () => {
  const out = [["codex", "Codex · model mặc định của Codex"]];
  const models = S.codex_models || [];
  for (const m of models) {
    out.push([`codex/${m.model}`, `Codex · ${m.model}`]);
    for (const e of m.efforts.length ? m.efforts : ["low", "high"]) out.push([`codex/${m.model}@${e}`, `Codex · ${m.model} · ${e}`]);
  }
  if (!models.length) for (const e of ["low", "medium", "high"]) out.push([`codex/@${e}`, `Codex · model mặc định · ${e}`]);
  return out;
};
const AI_BASE = [
  ["anthropic/claude-opus-5-5", "Claude API · Opus 5.5"],
  ["anthropic/claude-sonnet-5-5", "Claude API · Sonnet 5.5"],
  ["anthropic/claude-haiku-5-5", "Claude API · Haiku 5.5"],
  ["claude_code/claude-opus-5-5", "Claude Code · Opus 5.5"],
  ["claude_code/claude-sonnet-5-5", "Claude Code · Sonnet 5.5"],
  ["claude_code/claude-haiku-5-5", "Claude Code · Haiku 5.5"],
];
const aiSelect = (id, val, extra = []) => {
  const opts = [...extra, ...AI_BASE, ...codexOpts()];
  if (val && !opts.some(([v]) => v === val)) opts.push([val, val]);
  return `<select id="${id}">${opts.map(([v, t]) => `<option value="${v}" ${v === (val || "") ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
};
// --------------------------------------------------------------- connections
const KIND = { ai: "AI viết/duyệt", image: "Ảnh", voice: "Giọng", music: "Nhạc", sfx: "Tiếng động", key: "đã nhập API key" };
function spendTable() {
  const sp = S.spend || { providers: [], accounts: {} };
  const byAcc = {};
  // Providers that have been used, plus one line per account that has an API key (or a budget) but no use yet.
  const keyed = (acc) => acc === "anthropic" ? S.settings.anthropic_api_key_set : S.settings.provider_keys_set?.[acc];
  for (const r of sp.providers) {
    const used = sp.providers.some((x) => x.account === r.account && x.calls);
    if (r.calls) (byAcc[r.account] = byAcc[r.account] || []).push(r);
    else if (!used && !byAcc[r.account] && (keyed(r.account) || sp.accounts[r.account]?.budget)) byAcc[r.account] = [{ ...r, label: r.kind === "ai" ? r.label : r.account, kind: r.kind === "ai" ? "ai" : "key" }];
  }
  if (!Object.keys(byAcc).length) return '<div class="muted">Chưa có gì để hiện. Nhà cung cấp sẽ có ở đây khi bạn nhập API key cho nó hoặc sau lượt gọi đầu tiên.</div>';
  return `<div class="table-wrap"><table><thead><tr><th>Nhà cung cấp</th><th>Loại</th><th>Đã dùng</th><th>Đã tiêu</th><th>Ngân sách ($)</th><th>Còn lại</th><th></th></tr></thead><tbody>${Object.entries(byAcc).map(([acc, rows]) => {
    const a = sp.accounts[acc] || {};
    const left = a.remaining == null ? "—" : `<b style="color:${a.remaining < 0 ? "var(--danger)" : a.remaining < a.budget * 0.15 ? "var(--warning)" : "inherit"}">$${a.remaining.toFixed(2)}</b>`;
    return rows.map((r, i) => `<tr><td>${esc(r.label)}</td><td>${KIND[r.kind]}</td>
      <td>${r.calls ? (r.kind === "ai" ? `${fmtTokens((r.tokens_in || 0) + (r.tokens_out || 0))} token · ${r.calls} lượt` : `${r.calls} lượt${r.kind === "voice" ? ` · ${Math.round(r.units * 1000)} ký tự` : ""}`) : "chưa dùng"}</td><td>${usd(r.usd)}</td>
      ${i ? "" : `<td rowspan="${rows.length}">${["claude_code", "codex"].includes(acc) ? '<span class="muted">dùng gói thuê bao<br>(tiền chỉ để tham khảo)</span>' : `<input data-budget="${esc(acc)}" type="number" min="0" step="1" style="width:90px" value="${a.budget || ""}" placeholder="chưa đặt"><div class="muted">${esc(acc)} · tiêu ${usd(a.spent)}</div>`}</td><td rowspan="${rows.length}">${left}</td><td rowspan="${rows.length}">${a.spent ? `<button class="btn small" data-reset="${esc(acc)}">Đặt lại</button>` : ""}</td>`}</tr>`).join("");
  }).join("")}</tbody></table></div>`;
}
// The new app moves parts of a channel's settings out of its form: who directs and who reviews (Nhân sự), the
// YouTube and voice groups (opened from Xưởng, one channel at a time). Hidden, not removed: the form still reads them.
let chPart = "";   // "" = the whole form; else the one group shown (inside a Xưởng side panel)
const CH_MOVED = ["YouTube", "Giọng đọc", "Bình luận tự động", "Nguồn nội dung", "Duyệt kịch bản", "Nội quy xưởng", "Đội marketing", "Tiêu đề video", "Nội dung kênh", "Nhân vật lặp lại", "Facebook", "Short", "Âm thanh & nhạc", "Cách kể", "Tiếng động ElevenLabs", "Dựng & hiệu ứng", "Hình ảnh", "Thumbnail"];   // Bình luận / Nguồn nội dung: their own tabs
const hasSources = (ch) => ["vietsub", "book"].includes(ch?.config?.content_type);
// one group of a channel's settings drawn inside a tab of its own (it saves like the full form)
function chPartInline(box, title, ch) { if (!box) return; box.classList.add("ch-inline"); chPart = title; editChannel = structuredClone(ch); try { renderChannelForm(box); } finally { chPart = ""; } chSaveTop(box); }
// a part of the channel form shown on its own: its save bar goes to the top right of the card or the drawer it is in
function chSaveTop(box) {
  const bar = box.querySelector(".savebar"); if (!bar) return;
  const head = box.closest(".card")?.querySelector(":scope > .head") || box.closest("dialog")?.querySelector("header");
  if (!head) return;
  bar.classList.add("savebar-top", "savebar-auto"); bar.querySelectorAll("#c-cancel, #c-delete").forEach((b) => b.remove());   // deleting the channel stays on its settings page
  const close = head.querySelector("button[value=x]"); close ? head.insertBefore(bar, close) : head.append(bar);
  chAutoSave(box, bar);   // the bar now sits in the header, outside the box
}
// a channel's settings saved by themselves: a moment after a change (a text while it rests), no save or cancel button;
// a quiet word where the buttons were says how it went. A new channel still has its button (saving creates it).
function chAutoSave(box, bar0) {
  const bar = bar0 || box.querySelector(".savebar"), btn = bar?.querySelector("#c-save"), id = editChannel?.id;
  if (!bar || !btn || !id || box.dataset.auto) return;
  box.dataset.auto = "1"; bar.classList.add("savebar-auto"); box.querySelector("#c-cancel")?.remove(); bar.querySelector(".studio-unsaved")?.remove();
  const say = document.createElement("span"); say.className = "muted save-say"; say.setAttribute("role", "status"); say.textContent = "Tự lưu khi sửa"; bar.prepend(say);
  // only the fields the person changed are sent, over the channel's settings as they are now: a control that shows a
  // default (an engine list without the channel's API voice) never writes that default back
  const base = box._chRead(), same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  let t = 0;
  const save = (e, wait) => { if (e?.target?.closest?.(".studio-config-nav, #c-preview-text")) return; dirty = false; clearTimeout(t); say.textContent = "Có thay đổi…";
    t = setTimeout(async () => { say.textContent = "Đang lưu…";
      try {
        const now = box._chRead(), changed = Object.fromEntries(Object.entries(now).filter(([k, v]) => !same(v, base[k])));
        if (!Object.keys(changed).length) { say.textContent = "Không có gì thay đổi"; return; }
        const cur = S.channels.find((x) => x.id === id);
        await api("/api/channels", "POST", { id, name: bar.querySelector("#c-name")?.value || box.querySelector("#c-name")?.value || cur?.name, config: { ...(cur?.config || {}), ...changed } });
        Object.assign(base, changed); dirty = false; say.textContent = "Đã lưu"; await loadState(); }
      catch (err) { say.textContent = "Chưa lưu được: " + err.message; } }, wait); };
  box.addEventListener("change", (e) => save(e, 400));
  box.addEventListener("input", (e) => { if (e.target.matches("input[type=text], input:not([type]), textarea, input[type=number]")) save(e, 1500); });
}
function chFormParts(el) {
  if (!S.settings.machine_mode && !chPart) return;
  ["c-director", "c-ai_review"].forEach((id) => { const w = document.getElementById(id)?.closest("label, div"); if (w && S.settings.machine_mode) w.style.display = "none"; });
  const nav = el.querySelector(".studio-config-nav");
  el.querySelectorAll(".studio-section").forEach((g) => {
    const t = (g.dataset.title || "").trim(), show = chPart ? [].concat(chPart).some((m) => t.startsWith(m)) : !CH_MOVED.some((m) => t.startsWith(m));
    if (show && chPart) g.hidden = false;
    if (!show) { g.style.display = "none"; g.hidden = true; const b = nav?.querySelector(`[aria-controls="${g.id}"]`); if (b) b.hidden = true; }
  });
  if (chPart) { nav?.remove(); el.querySelector(":scope > .card > h2")?.remove(); el.querySelector(":scope > .card > .note")?.remove(); }
}

// ------------------------------------------------------------------ accounts, Nhân sự, Xưởng
// Cài đặt holds the accounts: every provider the app can use, shown first; click one to give it its key.
// Nhân sự: the staff (writer, script reviewer, sound / picture / overall director), each an AI among those connected.
// Xưởng: where the work runs (this machine or a rented GPU) and, step by step, a connected API or the machine itself;
// the finished video goes out to YouTube / Facebook, outside the factory.
const FLOW_SLOTS = [
  { id: "ai", title: "AI (nhân sự)" },
  { id: "image", title: "Ảnh & clip" },
  { id: "voice", title: "Giọng đọc" },
  { id: "music", title: "Nhạc & tiếng động" },
  { id: "gpu", title: "GPU thuê" },
  { id: "storage", title: "Kho model & sao lưu" },
  { id: "publish", title: "Đăng video" },
];
const flSec = (k, label, ph = "", help = "") => ({ k, label, ph, help, type: "password" });
const flTxt = (k, label, type = "text", help = "") => ({ k, label, type, help });
const FLOW_PROVIDERS = {
  claude_code: { slot: "ai", name: "Claude Code", color: "#d97757", fields: [flSec("claude_code_token", "Token (để trống nếu máy đã đăng nhập Claude Code)", "sk-ant-oat…", "Lấy bằng lệnh <code>claude setup-token</code>.")],
    on: () => !!S.connections?.claude_code?.ready, clear: ["claude_code_token"], state: () => S.connections?.claude_code?.detail, ai: "claude_code/claude-opus-5-5" },
  anthropic: { slot: "ai", name: "Claude API", color: "#d97757", fields: [flSec("anthropic_api_key", "API key", "sk-ant-…")],
    on: () => !!S.connections?.anthropic?.ready, clear: ["anthropic_api_key"], state: () => S.connections?.anthropic?.detail, ai: "anthropic/claude-opus-5-5" },
  codex: { slot: "ai", name: "Codex", color: "#10a37f", fields: [flSec("codex_api_key", "API key (để trống nếu máy đã đăng nhập Codex)", "sk-…")],
    on: () => !!S.connections?.codex?.ready, clear: ["codex_api_key"], state: () => S.connections?.codex?.detail, ai: "codex" },
  vast: { slot: "gpu", name: "Vast.ai", color: "#4f46e5", fields: [flSec("gpu_vast_key", "API key"), flTxt("gpu_max_price", "Giá tối đa (USD/giờ)", "number"), flTxt("gpu_type", "Loại card, rẻ nhất trước")],
    adv: [flTxt("gpu_min_ram_gb", "RAM tối thiểu (GB)", "number"), flTxt("gpu_min_reliability", "Độ tin cậy tối thiểu (0–1)", "number"), flTxt("gpu_min_inet_mbps", "Mạng tối thiểu (Mbit/s)", "number"), flTxt("gpu_disk_gb", "Ổ đĩa (GB)", "number"), flTxt("gpu_image", "Image"), flTxt("gpu_boot_minutes", "Chờ máy sẵn sàng tối đa (phút)", "number")],
    on: () => !!S.settings.gpu_vast_key_set, clear: ["gpu_vast_key"], state: () => S.settings.gpu_vast_key_set ? "Đã có API key" : "Chưa có API key", rent: true },
  runpod: { slot: "gpu", name: "RunPod", color: "#673ab7", fields: [flSec("gpu_runpod_key", "API key", "rpa_…"), flTxt("gpu_max_price", "Giá tối đa (USD/giờ)", "number"), flTxt("gpu_type", "Loại card, rẻ nhất trước")],
    adv: [flTxt("gpu_registry_auth", "Registry auth (image để riêng tư)"), flTxt("gpu_disk_gb", "Ổ đĩa (GB)", "number"), flTxt("gpu_image", "Image")],
    on: () => !!S.settings.gpu_runpod_key_set, clear: ["gpu_runpod_key"], state: () => S.settings.gpu_runpod_key_set ? "Đã có API key" : "Chưa có API key", rent: true },
  r2: { slot: "storage", name: "Cloudflare R2", color: "#f38020", fields: [flTxt("gpu_r2_endpoint", "Endpoint", "text", "https://&lt;account&gt;.r2.cloudflarestorage.com"), flSec("gpu_r2_key_id", "Key ID · vf-models (chỉ đọc)"), flSec("gpu_r2_secret", "Secret · vf-models"), flSec("gpu_r2_work_key_id", "Key ID · vf-work (đọc + ghi)"), flSec("gpu_r2_work_secret", "Secret · vf-work")],
    adv: [flTxt("gpu_r2_work_bucket", "Bucket sao lưu"), flTxt("gpu_r2_work_endpoint", "Endpoint vf-work (trống = như trên)"), flSec("gpu_cf_api_token", "Cloudflare API token (khoá tạm cho mỗi lượt thuê)")],
    on: () => !!(S.settings.gpu_r2_endpoint || S.settings.gpu_r2_key_id_set), clear: ["gpu_r2_endpoint", "gpu_r2_key_id", "gpu_r2_secret", "gpu_r2_work_key_id", "gpu_r2_work_secret"],
    state: () => S.settings.gpu_r2_key_id_set && S.settings.gpu_r2_work_key_id_set ? "Đủ khoá model + sao lưu" : S.settings.gpu_r2_key_id_set ? "Thiếu khoá vf-work" : "Chưa có khoá" },
  hf: { slot: "image", slots: ["image", "storage"], name: "Hugging Face (HF Token)", color: "#f59e0b", fields: [flSec("hf_token", "Token chính (loại Read / Inference)", "hf_…"),
    { k: "hf_trial_tokens", label: "Danh sách HF Token phụ xoay vòng (mỗi dòng một token, bao nhiêu cũng được)", ph: "mỗi dòng một token hf_…", type: "area",
      help: "Vẽ FLUX 3 Klein (ZeroGPU) & FLUX.1 schnell/dev qua HF Token: hết quota miễn phí của token này app tự xoay sang token kế tiếp." }],
    on: () => !!(S.settings.hf_token_set || S.settings.hf_trial_tokens_set || S.settings.provider_keys_set?.hf_token), clear: ["hf_token", "hf_trial_tokens"], state: () => "Vẽ FLUX bằng HF Token & tải model" },
  flow: { slot: "image", name: "Google Flow (0 credit)", color: "#4f46e5", fields: [],
    on: () => true, state: () => "Prompt thủ công / Chrome Extension · 0 credit" },
  audd: { slot: "music", name: "AudD", color: "#0ea5e9", fields: [flSec("audd_token", "API token", "", "Lấy ở dashboard.audd.io. Dùng để kiểm tra nhạc bản quyền trong phim gốc của các kênh lồng tiếng: chỉ đoạn nhạc khớp bài có bản quyền mới bị tắt.")],
    on: () => !!S.settings.audd_token_set, clear: ["audd_token"], state: () => "Kiểm tra nhạc bản quyền" },
  youtube: { slot: "publish", name: "YouTube", color: "#ff0000", fields: [{ k: "youtube_client_secret", label: "Nội dung file client_secret.json (OAuth client loại Desktop)", type: "area", ph: '{"installed": {…}}' }],
    on: () => !!S.settings.youtube_client_secret_set, clear: ["youtube_client_secret"], state: () => "Mỗi kênh đăng nhập ở trang kênh" },
  facebook: { slot: "publish", name: "Facebook", color: "#1877f2", fields: [flTxt("fb_app_id", "App ID"), flSec("fb_app_secret", "App Secret")],
    on: () => !!(S.settings.fb_app_id || S.settings.fb_app_secret_set), clear: ["fb_app_id", "fb_app_secret"], state: () => "Đăng lên Trang" },
};
// this machine's own models, one switch per kind: off, Xưởng does not offer "Máy này" for that kind's steps
// (never set: on unless the machine was set up to rent its GPU work)
const localOn = (kind) => { const v = S.settings["local_" + (kind === "clip" ? "image" : kind)]; return v == null ? S.settings.machine_mode !== "rent" : !!v; };
// what this machine has installed for a kind, from the System page's checks: {ok, have: [names], lack}
async function localHas(kind) {
  const rows = (await api("/api/system")).rows || [], on = (k) => rows.find((r) => (r.key || r.id) === k)?.ok === true;
  const label = (k) => (rows.find((r) => (r.key || r.id) === k)?.title || k).replace(/^(Model|Engine giọng|Giọng)\s*/i, "");
  if (kind === "image") { const models = rows.filter((r) => /^model_(qwen|flux|z_image|wan)/.test(r.key || r.id || "") && r.ok === true).map((r) => label(r.key || r.id));
    return { ok: on("comfyui") && models.length > 0, have: [...(on("comfyui") ? ["ComfyUI"] : []), ...models], lack: !on("comfyui") ? "ComfyUI chưa cài" : "chưa có model ảnh nào (FLUX, Qwen, Z-Image)" }; }
  if (kind === "voice") { const t = rows.filter((r) => /^tts_/.test(r.key || r.id || "") && !/voices$/.test(r.key || r.id) && r.ok === true).map((r) => label(r.key || r.id));
    return { ok: t.length > 0, have: t, lack: "chưa cài engine giọng nào (VoxCPM, VieNeu, F5…)" }; }
  const m = [...(on("comfyui") && on("model_ace_step") ? ["ACE-Step"] : []), ...(on("music_local") ? [label("music_local")] : []), ...rows.filter((r) => /mmaudio|sfx/.test(r.key || r.id || "") && r.ok === true).map((r) => label(r.key || r.id))];
  return { ok: m.length > 0, have: m, lack: "chưa cài ACE-Step (cần ComfyUI) hay model tiếng động nào" };
}
const LOCAL_WHAT = { image: "ComfyUI: FLUX vẽ ảnh, Wan làm clip, trên card của máy này", voice: "Các engine giọng cài trên máy (VoxCPM, F5, Piper…)", music: "ACE-Step làm nhạc, MMAudio làm tiếng động, trên card của máy này" };
for (const kind of ["image", "voice", "music"]) FLOW_PROVIDERS["local_" + kind] = { slot: kind, name: "Máy này (local)", color: "#334155", local: kind, fields: [],
  on: () => localOn(kind), state: () => LOCAL_WHAT[kind] };
// one account per API key the image / voice / music / sound providers use (Replicate, fal.ai, ElevenLabs…)
const API_ACCOUNTS = { replicate: ["Replicate", "#111827"], fal: ["fal.ai", "#7c3aed"], bfl: ["Black Forest Labs", "#0f172a"], openai: ["OpenAI", "#10a37f"], elevenlabs: ["ElevenLabs", "#1f2937"], freesound: ["Freesound", "#e85d04"] };
function flowApis() {
  FLOW_PROVIDERS["pk-hf_token"] = FLOW_PROVIDERS.hf;
  const keys = [...new Set(["image", "voice", "music", "sfx"].flatMap((k) => S.api_providers?.[k] || []).map((p) => p.key).filter(Boolean))];
  for (const k of keys) if (!FLOW_PROVIDERS["pk-" + k]) {
    const [name, color] = API_ACCOUNTS[k] || [k, "#475569"];
    const kinds = ["image", "voice", "music", "sfx"].filter((kind) => (S.api_providers?.[kind] || []).some((p) => p.key === k));
    FLOW_PROVIDERS["pk-" + k] = { slot: kinds[0] === "sfx" ? "music" : kinds[0], slots: [...new Set(kinds.map((x) => x === "sfx" ? "music" : x))], name, color, pk: k, fields: [{ k: "pk-" + k, label: "API key", type: "password" }], on: () => !!S.settings.provider_keys_set?.[k],
      state: () => ["image", "voice", "music", "sfx"].filter((kind) => (S.api_providers?.[kind] || []).some((p) => p.key === k)).map((kind) => KIND[kind]).join(" · ") };
  }
}
// an API provider can be picked in Xưởng only once its account has a key (a provider without a key runs locally)
const apiReady = (p) => !p.key || !!S.settings.provider_keys_set?.[p.key];
const flowSet = (f) => f.k.startsWith("pk-") ? !!S.settings.provider_keys_set?.[f.k.slice(3)] : !!(S.settings[f.k + "_set"] || (f.type !== "password" && S.settings[f.k]));
const flUsd = (n) => new Intl.NumberFormat("vi-VN", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(+n || 0);
const flHrs = (h) => new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(+h || 0) + " giờ";
// the provider's own mark (Simple Icons, drawn white on its colour); its initial stays underneath when the mark cannot load
const BRAND = { claude_code: "claude", anthropic: "claude", r2: "cloudflare", hf: "huggingface", youtube: "youtube", facebook: "facebook", "pk-elevenlabs": "elevenlabs", "pk-replicate": "replicate" };
const flLogo = (p, big = "") => { if (p.local) return `<span class="fl-logo fl-local${big}" style="background:${p.color}" aria-hidden="true">${icon("laptop")}</span>`;
  const slug = BRAND[Object.keys(FLOW_PROVIDERS).find((k) => FLOW_PROVIDERS[k] === p)];
  return `<span class="fl-logo${big}" style="background:${p.color}" aria-hidden="true">${esc(p.name.slice(0, 1))}${slug ? `<img src="https://cdn.simpleicons.org/${slug}/ffffff" alt="" loading="lazy" onerror="this.remove()">` : ""}</span>`; };
const flRerender = async () => { await loadState(); render(); };
// one change to a channel's own settings (its staff, its factory), saved at once
const chSave = (ch, patch, msg = "Đã lưu.") => act(async () => { await api("/api/channels", "POST", { id: ch.id, name: ch.name, config: { ...ch.config, ...patch } }); await flRerender(); }, msg);

// Cài đặt: the accounts, provider first
function renderAccounts() {
  flowApis();
  const el = $("#tab-accounts"); if (!el) return;
  const chip = (id) => { const p = FLOW_PROVIDERS[id], on = p.on();
    return `<span class="fl-chipwrap"><button type="button" class="fl-chip${on ? " on" : ""}" data-open="${id}" aria-label="${esc(p.name)}: ${on ? "đã nối, bấm để sửa" : "chưa nối, bấm để nối"}">${flLogo(p)}<span>${esc(p.name)}</span><small>${on ? "đã nối" : "+ Nối"}</small></button>${on && (p.clear || p.pk || p.local) ? `<button type="button" class="fl-x" data-leave="${id}" aria-label="Bỏ ${esc(p.name)}">×</button>` : ""}</span>`; };
  el.innerHTML = `<div class="card fl-bar"><div class="head"><h2>Tài khoản dịch vụ</h2></div>${FLOW_SLOTS.map((s) => `<div class="fl-group"><span>${esc(s.title)}</span>${Object.keys(FLOW_PROVIDERS).filter((id, i, all) => all.findIndex((j) => FLOW_PROVIDERS[j] === FLOW_PROVIDERS[id]) === i).filter((id) => (FLOW_PROVIDERS[id].slots || [FLOW_PROVIDERS[id].slot]).includes(s.id)).map(chip).join("")}</div>`).join("")}</div><dialog class="fl-drawer" aria-label="Cấu hình"></dialog>`;
  el.querySelectorAll("[data-open]").forEach((b) => { b.onclick = () => { const p = FLOW_PROVIDERS[b.dataset.open];
    if (!p.local) return flowOpen(b.dataset.open);
    const mine = ++flSeq, d0 = $(".fl-drawer");
    d0.innerHTML = `<form method="dialog"><header><h2>${flLogo(p)} Máy này</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header><div class="fl-body">${loading("Đang xem máy đã cài gì…")}</div></form>`;
    if (!d0.open) d0.showModal();
    act(async () => {
      const h = await localHas(p.local); if (mine !== flSeq || !d0.open) return;
      const d = d0, what = { image: "Ảnh & clip", voice: "Giọng đọc", music: "Nhạc & tiếng động" }[p.local];
      d.innerHTML = `<form method="dialog"><header><h2>${flLogo(p)} Máy này · ${what}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header><div class="fl-body">
        ${h.ok ? `<p>Máy này đã cài: <b>${esc(h.have.join(", "))}</b>.</p><p class="muted">Nối thì ở Xưởng kéo được công đoạn ${what.toLowerCase()} vào "Máy này".</p>`
          : note(`<b>Chưa nối được:</b> máy này ${esc(h.lack)}.${h.have.length ? ` Đang có: ${esc(h.have.join(", "))}.` : ""} Cài ở trang <a href="#/system">Hệ thống</a> rồi quay lại nối.`, "warn")}
        <div class="row" style="margin-top:12px">${p.on() ? `<button type="button" class="btn fit" id="lc-off">Thôi dùng máy này</button>` : `<button type="button" class="btn primary fit" id="lc-on" ${h.ok ? "" : "disabled"}>Nối</button>`}</div></div></form>`;
      if (!d.open) d.showModal();
      if ($("#lc-on")) $("#lc-on").onclick = () => act(async () => { await api("/api/settings", "POST", { ["local_" + p.local]: true }); d.close(); await flRerender(); }, `Đã nối máy này cho ${what.toLowerCase()}.`);
      if ($("#lc-off")) $("#lc-off").onclick = () => act(async () => { await api("/api/settings", "POST", { ["local_" + p.local]: false }); d.close(); await flRerender(); }, "Đã thôi dùng máy này.");
    }); }; });
  // a local kind switched on but not installed: a warning on its chip
  el.querySelectorAll('[data-open^="local_"]').forEach(async (b) => { const p = FLOW_PROVIDERS[b.dataset.open]; if (!p.on()) return;
    try { const h = await localHas(p.local); if (!h.ok) { b.classList.add("warn"); const sm = b.querySelector("small"); if (sm) sm.textContent = "⚠ chưa cài"; b.title = "Máy này " + h.lack; } } catch {} });
  el.querySelectorAll("[data-leave]").forEach((b) => { b.onclick = async () => { const p = FLOW_PROVIDERS[b.dataset.leave];
    if (p.local) return act(async () => { await api("/api/settings", "POST", { ["local_" + p.local]: false }); await flRerender(); }, "Xưởng sẽ không làm nhóm này trên máy này nữa.");
    if (await sure(`Bỏ ${p.name}? Khoá đã lưu của nó sẽ bị xoá khỏi máy này.`, "Bỏ", true)) act(async () => {
      await api("/api/settings", "POST", p.pk ? { provider_keys: { [p.pk]: "" }, _clear: [p.pk] } : { _clear: p.clear || [] }); await flRerender(); }, `Đã bỏ ${p.name}.`); }; });
}

// Cài đặt, the rest: how the app looks (colours, the anime look, the font) and the notifications
// --- Google accounts: the sign-in screen, who is signed in, and the owner's page of accounts --------------------
const isAdmin = () => S.me?.role === "admin";
let _loginOpen = false;   // set before the await: two 401s at once opened two gates, the form read the hidden one
async function loginScreen(info) {
  if (_loginOpen || document.querySelector(".login-gate")) return;
  _loginOpen = true;
  info = info || await api("/api/auth/me").catch(() => ({}));
  const err = decodeURIComponent((/[?&]err=([^&]*)/.exec(location.hash) || [])[1] || "");
  const g = document.createElement("div"); g.className = "login-gate";
  g.innerHTML = `<div class="login-card"><span class="login-mark logo-pic" aria-hidden="true"><img src="/static/art/logo.png" alt=""></span><h1>Khắm Studio</h1>
    <p class="muted">Đăng nhập bằng tài khoản Google đã được admin tổng cấp quyền.</p>
    ${err ? `<p class="login-err" role="alert">${esc(err)}</p>` : ""}
    ${info.client ? `<a class="btn primary login-go" href="/api/auth/google"><img src="https://cdn.simpleicons.org/google/ffffff" alt="" width="18" height="18">Đăng nhập bằng Google</a>` : '<p class="login-err">Máy này chưa có Google OAuth client. Mở app trên chính máy chủ và dán client ở Cài đặt › Tài khoản & quyền.</p>'}</div>`;
  g.querySelector(".login-card").insertAdjacentHTML("beforeend", `<form class="login-pw" autocomplete="on"><p class="muted">Hoặc đăng nhập bằng tên và mật khẩu</p>
      <label class="sr-only" for="lg-user">Tên đăng nhập</label><input id="lg-user" name="username" autocomplete="username" placeholder="Tên đăng nhập" required>
      <label class="sr-only" for="lg-pw">Mật khẩu</label><input id="lg-pw" name="password" type="password" autocomplete="current-password" placeholder="Mật khẩu" required>
      <button class="btn" type="submit">Đăng nhập</button><p class="login-err" id="lg-err" role="alert" hidden></p></form>`);
  g.querySelector(".login-pw").onsubmit = async (e) => {
    e.preventDefault(); const er = g.querySelector("#lg-err"); er.hidden = true;
    try { await api("/api/auth/password", "POST", { user: g.querySelector("#lg-user").value, password: g.querySelector("#lg-pw").value }); location.replace("/"); }
    catch (x) { er.textContent = x.message; er.hidden = false; }
  };
  document.body.append(g);
}
async function signOut() { await api("/api/auth/logout", "POST", {}).catch(() => {}); location.replace("/"); }
async function renderUsers() {
  const el = $("#tab-users"); if (!el || window.VF_REMOTE) return;
  const me = S.me, row = (title, sub, ctl) => `<div class="pref"><div><b>${title}</b><small>${sub}</small></div>${ctl}</div>`;
  if (!me) {   // nobody has signed in yet: the app is open; the first account to sign in becomes the owner
    el.innerHTML = `<div class="card"><div class="head"><h2>Người dùng & quyền</h2><span class="badge">Chưa bật</span></div><div class="prefs">
      ${row("Đăng nhập bằng Google", "Tài khoản đăng nhập đầu tiên thành <b>admin tổng</b>. Sau đó mọi trình duyệt phải đăng nhập; admin tổng cấp kênh, theme và chế độ xưởng cho từng admin.", `<a class="btn primary" href="/api/auth/google">Đăng nhập và bật</a>`)}
      ${row("Google OAuth client", S.settings.google_login_client_set ? "Đang dùng client riêng đã dán." : S.settings.youtube_client_secret_set ? "Đang dùng client YouTube lấy từ portal (loại Desktop: đăng nhập trên chính máy này)." : "Chưa có: dán client_secret.json.", `<button type="button" class="btn small" id="us-client">Dán client khác…</button>`)}
    </div></div>`;
    $("#us-client").onclick = pasteClient; return;
  }
  const head = `<div class="card"><div class="head"><h2>Người dùng & quyền</h2><button type="button" class="btn small" id="us-out">Đăng xuất</button></div>
    ${me.role === "owner" ? "" : `<div class="us-me">${me.picture ? `<img src="${esc(me.picture)}" alt="" width="44" height="44" referrerpolicy="no-referrer">` : `<span class="avatar">${esc((me.name || me.email).slice(0, 1))}</span>`}<div><b>${esc(me.name || me.email)}</b><small>${esc(me.email)} · Admin</small></div></div>`}`;   // the owner is first in the list below: not shown twice
  if (me.role !== "owner") {
    const names = (me.channels || []).map((id) => S.channels.find((c) => c.id === id)?.name).filter(Boolean);
    el.innerHTML = head + `<div class="prefs">${row("Kênh được cấp", names.length ? esc(names.join(", ")) : "Chưa có kênh nào: hỏi admin tổng.", "")}</div></div>`;
    $("#us-out").onclick = signOut; return;
  }
  const data = await api("/api/accounts"), chans = S.channels;
  const TH = { full: "Gợi cảm", calm: "Êm dịu", funny: "Hài hước", none: "Tập trung" }, MO = { local: "Cây nhà lá vườn", rent: "Thuê GPU" };
  const checks = (u, key, opts) => `<div class="us-checks">${opts.map(([v, t]) => `<label class="check"><input type="checkbox" data-u="${esc(u.email)}" data-k="${key}" value="${v}" ${(u[key] || []).includes(v) ? "checked" : ""}> ${esc(t)}</label>`).join("")}</div>`;
  const ago = (t) => !t ? "chưa đăng nhập" : whenText ? "lần cuối " + whenText(t * 1000) : "";
  el.innerHTML = head + `<ul class="us-list">${data.users.map((u) => `<li class="us${u.disabled ? " off" : ""}">
      <div class="us-id">${u.picture ? `<img src="${esc(u.picture)}" alt="" width="36" height="36" referrerpolicy="no-referrer">` : `<span class="avatar">${esc((u.name || u.email).slice(0, 1))}</span>`}
        <div><b>${esc(u.name || u.email)}</b><small>${esc(u.email)}</small></div>
        <span class="us-dot${u.online ? " on" : ""}" title="${u.online ? "Đang online" : esc(ago(u.seen))}"></span><span class="badge${u.role === "owner" ? " ok" : ""}">${u.role === "owner" ? "Admin tổng" : u.disabled ? "Đã khoá" : "Admin"}</span></div>
      ${u.role === "owner" ? '<p class="muted us-all">Toàn quyền: mọi kênh, mọi theme, mọi chế độ, cài đặt máy và tài khoản.</p>' : `
      <div class="us-grid"><span class="fl-label">Kênh</span>${chans.length ? checks(u, "channels", chans.map((c) => [String(c.id), c.name])) : '<span class="muted">Chưa có kênh</span>'}
        <span class="fl-label">Theme</span>${checks(u, "themes", Object.entries(TH))}
        <span class="fl-label">Chế độ xưởng</span>${checks(u, "modes", Object.entries(MO))}</div>
      <div class="us-actions"><button type="button" class="btn small" data-lock="${esc(u.email)}">${u.disabled ? "Mở khoá" : "Khoá"}</button><button type="button" class="btn small danger" data-del="${esc(u.email)}">Xoá</button></div>`}</li>`).join("")}</ul>
    <form class="us-add" id="us-add"><label for="us-email">Thêm admin</label><input id="us-email" type="email" placeholder="email@gmail.com" autocomplete="off" spellcheck="false" required><button class="btn primary">Thêm</button>
      <small class="muted">Người đó đăng nhập bằng đúng tài khoản Google này. Cấp kênh, theme, chế độ ngay sau khi thêm.</small></form>
    <div class="prefs">${row("Google OAuth client", S.settings.google_login_client_set ? "Client riêng đã dán." : "Client YouTube lấy từ portal.", `<button type="button" class="btn small" id="us-client">Dán client khác…</button>`)}</div></div>`;
  $("#us-out").onclick = signOut; $("#us-client").onclick = pasteClient;
  el.querySelectorAll("input[data-k]").forEach((i) => { i.onchange = async () => {
    const email = i.dataset.u, k = i.dataset.k, vals = [...el.querySelectorAll(`input[data-k="${k}"]`)].filter((x) => x.dataset.u === email && x.checked).map((x) => k === "channels" ? +x.value : x.value);
    try { await api("/api/accounts/" + encodeURIComponent(email), "PUT", { [k]: vals }); toast("Đã lưu quyền.", 1500); } catch (e) { toast(e.message, 5000, true); renderUsers(); }
  }; });
  el.querySelectorAll("[data-lock]").forEach((b) => { b.onclick = async () => { const u = data.users.find((x) => x.email === b.dataset.lock); await api("/api/accounts/" + encodeURIComponent(u.email), "PUT", { disabled: !u.disabled }).catch((e) => toast(e.message, 5000, true)); renderUsers(); }; });
  el.querySelectorAll("[data-del]").forEach((b) => { b.onclick = async () => {
    if (b.dataset.sure !== "1") { b.dataset.sure = "1"; b.textContent = "Bấm lần nữa để xoá"; return; }
    await api("/api/accounts/" + encodeURIComponent(b.dataset.del), "DELETE").catch((e) => toast(e.message, 5000, true)); renderUsers();
  }; });
  $("#us-add").onsubmit = async (e) => { e.preventDefault(); const v = $("#us-email").value.trim();
    try { await api("/api/accounts/" + encodeURIComponent(v), "PUT", {}); toast("Đã thêm " + v + ".", 2000); renderUsers(); } catch (er) { toast(er.message, 5000, true); } };
}
function pasteClient() {
  const d = document.createElement("dialog"); d.className = "fl-drawer";
  d.innerHTML = `<form method="dialog" class="fl-wide"><header><h2>Google OAuth client</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header><div class="fl-body">
    <p class="muted">Dán nội dung client_secret.json (loại Web hoặc Desktop) dùng để đăng nhập app. Để trống: dùng client YouTube lấy từ portal.</p>
    <textarea id="us-json" rows="8" spellcheck="false" placeholder='{"installed":{"client_id":"…"}}'></textarea>
    <div class="row"><button class="btn primary" value="save">Lưu</button></div></div></form>`;
  document.body.append(d); d.showModal();
  d.addEventListener("close", async () => { if (d.returnValue === "save") { const v = $("#us-json").value.trim();
    try { if (v) JSON.parse(v); await api("/api/settings", "POST", { google_login_client: v }); await loadState(); renderUsers(); toast("Đã lưu client.", 1800); } catch (e) { toast("JSON không hợp lệ hoặc chưa lưu được: " + e.message, 6000, true); } }
    d.remove(); });
}
// Cài đặt in tabs: the providers' accounts, the people who may use the app, how it looks
let setTab = (() => { try { return localStorage.getItem("vf-settab") || "accounts"; } catch { return "accounts"; } })();
function renderSettingsPage(el) {
  const tabs = [...(isAdmin() ? [] : [["accounts", "Tài khoản dịch vụ"]]), ["users", "Người dùng & quyền"], ["prefs", "Giao diện & thông báo"], ["fb", "Facebook"], ...(S.settings.machine_mode || isAdmin() ? [] : [["machine", "Máy này"]])];
  if (!tabs.some(([k]) => k === setTab)) setTab = tabs[0][0];
  el.innerHTML = `<div class="vf-tabs set-tabs" role="tablist" aria-label="Cài đặt">${tabs.map(([k, t]) => `<button type="button" role="tab" data-st="${k}" aria-selected="${k === setTab}" aria-pressed="${k === setTab}">${t}</button>`).join("")}</div>
    <section id="tab-${{ accounts: "accounts", users: "users", prefs: "prefs", fb: "fb", machine: "settings" }[setTab]}"></section>`;
  el.querySelectorAll("[data-st]").forEach((b) => { b.onclick = () => { setTab = b.dataset.st; try { localStorage.setItem("vf-settab", setTab); } catch {} renderSettingsPage(el); }; });
  ({ accounts: renderAccounts, users: renderUsers, prefs: renderPrefs, fb: renderFbGuard, machine: renderSettings })[setTab]();
}
// Facebook guard (2026-12-15, after the owner's account was suspended): the brake, today's counts against the limits, the log
async function renderFbGuard() {
  const el = $("#tab-fb"); if (!el) return;
  el.innerHTML = loading("Đang đọc…");
  let g; try { g = await api("/api/facebook/guard"); } catch (e) { el.innerHTML = `<div class="err">${esc(e.message || e)}</div>`; return; }
  const t = (x) => new Date(x * 1000).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
  const name = (cid) => cid == null ? "Tài khoản" : esc((S.channels.find((c) => c.id === +cid) || {}).name || "#" + cid);
  const state = g.stop ? `<div class="err"><b>Đã dừng mọi việc trên Facebook</b> từ ${t(g.stop.at)}: ${esc(g.stop.reason)}</div>`
    : g.pause ? `<div class="err">Tạm nghỉ đến ${t(g.pause.until)}: ${esc(g.pause.reason)}</div>`
    : `<div class="muted">Đang chạy bình thường${g.active ? "" : " (đang trỏ tới máy chủ thử, không giới hạn)"}.</div>`;
  const pages = Object.entries(g.pages || {}).map(([cid, p]) => `<div class="err">Trang của kênh ${name(cid)} bị dừng: ${esc(p.reason)}</div>`).join("");
  const lim = (k) => { const l = g.limits[k] || {}, c = g.counts[k] || {}, bits = [];
    if (l.all_day) bits.push(`${c.day}/${l.all_day} trong 24 giờ`); if (l.page_day) bits.push(`tối đa ${l.page_day}/Trang/24 giờ`);
    if (l.all_hour) bits.push(`${c.hour}/${l.all_hour} trong 1 giờ`); if (l.page_hour) bits.push(`tối đa ${l.page_hour}/Trang/giờ`);
    if (l.gap) bits.push(`cách nhau ≥ ${l.gap} giây`);
    return `<tr><td>${esc(g.labels[k] || k)}</td><td>${bits.join(" · ")}</td></tr>`; };
  const log = (g.log || []).map((r) => `<tr><td>${t(r.at)}</td><td>${name(r.cid)}</td><td>${esc(g.labels[r.kind] || r.kind)}</td><td>${esc(r.what)}</td><td>${r.ok ? '<span class="badge ok">xong</span>' : `<span class="badge err" title="${esc(r.err)}">không</span> <small class="muted">${esc(r.err)}</small>`}</td></tr>`).join("");
  el.innerHTML = `<div class="card"><div class="head"><h2>Facebook: an toàn tài khoản</h2></div>
      ${state}${pages}
      <p class="muted">Mọi lần app gọi Facebook đều qua đây: giới hạn số lượt, giãn cách giữa hai lần, và tự dừng hẳn khi Facebook báo chặn tài khoản (cần bạn mở lại sau khi tài khoản ổn). Đổi con số bằng khoá <code>fb_limits</code> trong file cài đặt.</p>
      <table class="list"><tbody>${Object.keys(g.limits).map(lim).join("")}</tbody></table>
      <div class="row" style="margin-top:10px">${g.stop || g.pause || pages ? '<button class="btn primary fit" id="fbg-clear" type="button">Tài khoản đã ổn: chạy lại Facebook</button>' : '<button class="btn fit" id="fbg-stop" type="button">Tạm dừng mọi việc trên Facebook</button>'}<span></span></div></div>
    <div class="card"><div class="head"><h2>Nhật ký thao tác</h2></div>${log ? `<table class="list"><tbody>${log}</tbody></table>` : '<div class="muted">Chưa có thao tác nào.</div>'}</div>`;
  if ($("#fbg-clear")) $("#fbg-clear").onclick = async () => { if (await sure("Chỉ chạy lại khi Facebook đã mở lại tài khoản (kháng nghị xong, đăng nhập facebook.com bình thường). Chạy lại?", "Chạy lại")) act(async () => { await api("/api/facebook/guard/clear", "POST"); renderFbGuard(); }, "Đã mở lại Facebook."); };
  if ($("#fbg-stop")) $("#fbg-stop").onclick = () => act(async () => { await api("/api/facebook/guard/stop", "POST"); renderFbGuard(); }, "Đã dừng mọi việc trên Facebook.");
}
function renderPrefs() {
  const el = $("#tab-prefs"); if (!el) return;
  const root = document.documentElement, perm = "Notification" in window ? Notification.permission : "unsupported";
  const seg = (name, cur, opts) => `<div class="fl-seg" role="group" data-pref="${name}">${opts.map(([v, t]) => `<button type="button" data-v="${v}" aria-pressed="${v === cur}">${esc(t)}</button>`).join("")}</div>`;
  const row = (title, sub, ctl) => `<div class="pref"><div><b>${title}</b><small>${sub}</small></div>${ctl}</div>`;
  el.innerHTML = `<div class="card"><div class="head"><h2>Giao diện</h2></div><div class="prefs">
      ${row("Màu", "Nền tối, sáng, hoặc theo giờ (sáng ban ngày, tối từ 18 giờ)", seg("night", VFStudio.night.get(), [["dark", "Tối"], ["light", "Sáng"], ["auto", "Theo giờ"]]))}
      ${row("Font chữ", "Chữ của cả app", seg("font", root.dataset.font || "bevietnam", [["bevietnam", "Be Vietnam Pro"], ["source", "Source Sans"], ["segoe", "Segoe UI"], ["system", "Của máy"]]))}
    </div></div>
    <div class="card"><div class="head"><h2>Thông báo</h2></div><div class="prefs">
      ${row("Thông báo trên màn hình", "Báo khi một video chờ bạn duyệt, làm xong, hoặc bị lỗi", perm === "granted" ? '<span class="badge ok">Đang bật</span>' : perm === "denied" ? '<span class="muted">Trình duyệt đang chặn: mở quyền thông báo của trang này trong trình duyệt</span>' : perm === "unsupported" ? '<span class="muted">Trình duyệt này không hỗ trợ</span>' : '<button class="btn small" type="button" id="pf-notify">Bật thông báo</button>')}
    </div></div>`;
  el.querySelectorAll("[data-pref]").forEach((g) => g.querySelectorAll("[data-v]").forEach((b) => { b.onclick = () => {
    const k = g.dataset.pref, v = b.dataset.v;
    if (k === "show") VFStudio.show.set(v);
    else if (k === "night") VFStudio.night.set(v);
    else { root.dataset[k] = v; try { localStorage.setItem("vf-" + k, v); } catch {} }
    g.querySelectorAll("[data-v]").forEach((x) => x.setAttribute("aria-pressed", x === b));
  }; }));
  if ($("#pf-notify")) $("#pf-notify").onclick = async () => { await Notification.requestPermission(); renderPrefs(); drawBell?.(); };
}

// Nhân sự: five roles on the left, the connected AIs on the right, a wire from each role to its AI
const STAFF = [
  { role: "writer", title: "Người viết kịch bản", does: "Nghĩ chủ đề, viết kịch bản, sửa theo góp ý" },
  { role: "reviewer", title: "Người review kịch bản", does: "Chấm kịch bản, soát sự thật và bối cảnh, bắt viết lại khi chưa đạt", human: "Bạn đọc và duyệt từng kịch bản trước khi máy làm tiếp (không có AI chấm)", parts: ["Duyệt kịch bản"] },
  { role: "sound", title: "Đạo diễn âm thanh", does: "Chọn giọng cho nhân vật, nhạc, tiếng động", parts: ["Âm thanh & nhạc"] },
  { role: "visual", title: "Đạo diễn hình ảnh", does: "Chia cảnh, viết lệnh vẽ, soát ảnh, dựng phim", parts: ["Hình ảnh", "Dựng & hiệu ứng"] },
  { role: "marketing", title: "Đội marketing", does: "Viết lại tiêu đề, thiết kế và soát thumbnail (dùng AI của người viết kịch bản)", parts: ["Đội marketing", "Tiêu đề video", "Thumbnail"], noai: true },
  { role: "director", title: "Đạo diễn tổng", does: "Nhịp dựng, đoạn mở màn, mốc thời gian trên hình", human: "Bạn duyệt kịch bản, đưa ảnh tham khảo và duyệt video trước khi đăng" },
];
function renderConnections(ch) {
  flowApis();
  const el = $("#tab-connect");
  const ais = ["claude_code", "anthropic", "codex"].filter((id) => FLOW_PROVIDERS[id].on());
  const HUMAN = { name: "Bạn", color: "#0ea5e9" };
  const own = (role) => ch.config[role + "_ai"];
  // the AI a role ends up with: its own pick, else the writer's, else the machine's; one not usable here falls back to the machine's writer
  const pickOf = (role) => own(role) || (role !== "writer" && own("writer")) || S.settings.writer_ai || "";
  const who = (role) => { const v = own(role) === "human" ? "human" : pickOf(role); if (v === "human") return v; const p = (v || "").split("/")[0]; return ais.includes(p) ? p : S.ai?.writer?.provider || ""; };
  const label = (role) => { const v = pickOf(role), o = [...AI_BASE, ...codexOpts()].find(([x]) => x === v); return o ? o[1] : FLOW_PROVIDERS[who(role)]?.name || "chưa có AI"; };
  const card = (s) => { const h = who(s.role) === "human", p = h ? HUMAN : FLOW_PROVIDERS[who(s.role)], ok = h || ais.includes(who(s.role));
    return `<div class="fl-node${ok ? "" : " need"}" data-role="${s.role}" data-to="${esc(who(s.role))}"><button type="button" class="fl-gear" data-staff="${s.role}" aria-label="Cài đặt ${esc(s.title)}" title="Cài đặt ${esc(s.title)}">${icon("gear")}</button><button type="button" class="fl-open" data-staff="${s.role}" title="${esc(s.title)}: ${esc(s.does)}" aria-label="${esc(s.title)}: ${esc(s.does)}. Bấm để chọn AI và cài đặt">${p ? flLogo(p) : '<span class="fl-logo" aria-hidden="true">?</span>'}<span><b>${esc(s.title)}</b><small class="fl-does">${esc(h && s.human ? s.human : s.does)}</small><small>${h ? "Bạn tự duyệt" : esc(label(s.role))}${s.role !== "writer" && !own(s.role) ? " · như người viết" : ""}</small></span></button></div>`; };
  const aiNode = (id) => { const p = FLOW_PROVIDERS[id];
    return `<div class="fl-node fl-ai" data-ai="${id}" draggable="true" aria-label="${esc(p.name)}: kéo vào một vai"><span class="fl-open">${flLogo(p)}<span><b>${esc(p.name)}</b><small>${esc(p.state?.() || "")}</small></span></span></div>`; };
  el.innerHTML = `<div class="card fl-canvas fl-staff"><svg class="fl-wires" aria-hidden="true"></svg>
      <div class="fl-col"><h3 class="fl-coltitle">Nhân sự</h3>${STAFF.map(card).join("")}</div>
      <div class="fl-col"><h3 class="fl-coltitle">AI đã nối</h3>${ais.map(aiNode).join("") || ""}<a class="fl-empty" href="#/settings">+ Nối thêm AI ở Cài đặt</a>
        <h3 class="fl-coltitle">Người</h3><div class="fl-node fl-ai" data-ai="human" draggable="true" aria-label="Bạn: kéo vào Người review hoặc Đạo diễn tổng"><span class="fl-open">${flLogo(HUMAN)}<span><b>Bạn</b><small>Duyệt kịch bản, video</small></span></span></div></div>
    </div><dialog class="fl-drawer" aria-label="Chọn AI"></dialog>`;
  staffWires();
  el.querySelectorAll("[data-staff]").forEach((b) => { b.onclick = () => staffOpen(b.dataset.staff, ais, ch); });
  // drag an AI onto a role: that role takes the AI (its best model)
  el.querySelectorAll("[data-ai]").forEach((n) => { n.ondragstart = (e) => e.dataTransfer.setData("text/plain", n.dataset.ai); });
  el.querySelectorAll("[data-role]").forEach((z) => { if (STAFF.find((x) => x.role === z.dataset.role)?.noai) return;
    z.ondragover = (e) => { e.preventDefault(); z.classList.add("hot"); };
    z.ondragleave = () => z.classList.remove("hot");
    z.ondrop = (e) => { e.preventDefault(); z.classList.remove("hot"); const id = e.dataTransfer.getData("text/plain"), p = id === "human" ? { ai: "human", name: "Bạn" } : FLOW_PROVIDERS[id];
      if (id === "human" && !STAFF.find((s) => s.role === z.dataset.role).human) return toast("Bạn chỉ thay được Người review kịch bản hoặc Đạo diễn tổng.");
      if (p?.ai) chSave(ch, { [z.dataset.role + "_ai"]: p.ai }, `${STAFF.find((s) => s.role === z.dataset.role).title}: ${p.name}.`); };
  });
  addEventListener("resize", staffWires, { once: true });
}
function staffWires() {
  const c = $(".fl-staff"), svg = c?.querySelector(".fl-wires");
  if (!svg) return;
  const R = c.getBoundingClientRect();
  svg.setAttribute("viewBox", `0 0 ${R.width} ${R.height}`);
  svg.innerHTML = [...c.querySelectorAll("[data-role]")].map((n) => {
    const t = c.querySelector(`[data-ai="${n.dataset.to}"]`); if (!t) return "";
    const a = n.getBoundingClientRect(), b = t.getBoundingClientRect(), x1 = a.right - R.left, y1 = a.top + a.height / 2 - R.top, x2 = b.left - R.left, y2 = b.top + b.height / 2 - R.top, mx = (x1 + x2) / 2;
    return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}"/>`;
  }).join("");
}
function staffOpen(role, ais, ch) {
  const d = $(".fl-drawer"), s = STAFF.find((x) => x.role === role);
  const opts = [...AI_BASE, ...codexOpts()].filter(([v]) => ais.includes(v.split("/")[0]));
  const cur = ch.config[role + "_ai"] || "";
  const sel = `<select id="st-ai">${s.human ? `<option value="human" ${cur === "human" ? "selected" : ""}>Bạn (người thật)</option>` : ""}${role === "writer" ? "" : `<option value="" ${cur ? "" : "selected"}>Như người viết kịch bản</option>`}${opts.map(([v, t]) => `<option value="${v}" ${v === cur ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  d.innerHTML = s.noai ? `<form method="dialog" class="fl-wide"><header><h2>${esc(s.title)}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header><div class="fl-body"><p class="muted">${esc(s.does)}</p><div id="st-parts"></div></div></form>`
    : `<form method="dialog"${s.parts ? ' class="fl-wide"' : ""}><header><h2>${esc(s.title)}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header>
    <div class="fl-body"><p class="muted">${esc(s.does)}${s.human ? `<br>Chọn <b>Bạn</b>: ${esc(s.human)}.` : ""}</p><label class="fl-field"><span>AI và model</span>${opts.length || s.human ? sel : '<span class="muted">Chưa có AI nào. <a href="#/settings">Nối ở Cài đặt</a>.</span>'}</label></div>
    <footer><button class="btn primary" type="button" id="st-save" ${opts.length || s.human ? "" : "disabled"}>Lưu AI</button></footer>${s.parts ? `<div class="fl-body"><div id="st-parts"></div></div>` : ""}</form>`;
  d.showModal();
  if (s.parts) { chPartInline($("#st-parts"), s.parts, ch); d.addEventListener("close", () => { editChannel = null; }, { once: true }); }
  if ($("#st-save")) $("#st-save").onclick = () => { d.close(); chSave(ch, { [role + "_ai"]: $("#st-ai").value }, `Đã lưu ${s.title}.`); };
}

// Xưởng (one channel's): where its work runs (this machine or a rented GPU, which provider), then each step: a
// connected API or the machine itself. The finished video goes out to YouTube / Facebook, outside the factory.
function renderFactory(ch) {
  flowApis();
  const el = $("#tab-factory"), s = S.settings, c = ch.config, P = S.api_providers || {};
  const rent = (c.factory || (s.machine_mode === "rent" ? "rent" : "local")) === "rent";   // the channel's preset for every step
  const whereOf = (kind) => kind === "music" && c.sound_on_peer ? "peer" : ["local", "rent", "peer"].includes((c.where || {})[kind]) ? c.where[kind] : rent ? "rent" : "local";   // peer: the owner's other machines (set by hand for now)
  const whereAll = () => Object.fromEntries(["voice", "image", "clip", "music"].map((k) => [k, whereOf(k)]));
  const may = (mode) => !isAdmin() || (S.me.modes || []).includes(mode);
  const prov = (id) => FLOW_PROVIDERS[id];
  const pick = (id, label, on, dis = false, note = "") => `<button type="button" class="fl-pick${on ? " on" : ""}" data-pick="${id}" aria-pressed="${on}" ${dis ? "disabled" : ""}>${prov(id) ? flLogo(prov(id)) : ""}<span><b>${esc(label)}</b>${note ? `<small>${note}</small>` : ""}</span></button>`;
  const lang = S.languages?.[c.language] || { engines: [], default_engine: "" };
  const gpus = ["vast", "runpod"], gp = c.gpu_provider || s.gpu_provider || "vast";
  // the steps a video goes through; each runs on this machine, on the rented GPU, or at a connected API, step by step
  const voiceHere = lang.engines.filter((k) => S.engines?.[k] && !(P.voice || []).some((p) => p.id === k && p.key)).map((k) => [k, S.engines[k].label]);
  const STEPS = [
    { key: "tts_engine", kind: "voice", title: "Giọng đọc", ic: "mic", local: voiceHere, rent: voiceHere.filter(([k]) => k === "voxcpm"), cur: c.tts_engine || lang.default_engine },
    { key: "image_provider", kind: "image", title: "Ảnh", ic: "image", local: [["comfyui", "ComfyUI"]], rent: [["comfyui", "FLUX Klein"]], cur: c.image_provider || s.image_backend || "comfyui" },
    { key: "ai_clips", kind: "clip", title: "Clip", ic: "film", local: [["local", "Wan"]], rent: [["local", "Wan 2.2"]], cur: "local" },
    { key: "music_provider", kind: "music", title: "Nhạc", ic: "music", local: [["comfyui", "ACE-Step"], ["library", "Thư viện nhạc"], ["none", "Không nhạc"]], rent: [["comfyui", "ACE-Step"]], cur: c.music_provider || s.music_backend || "comfyui" },
    // the character sheets, places and props (sets.py) are drawn where the pictures are; lip sync is made where the clips are
    { key: "sets", kind: "image", title: "Nhân vật & dàn cảnh", ic: "image", local: [["comfyui", "ComfyUI"]], rent: [["comfyui", "FLUX Klein"]], cur: "comfyui", part: true, off: !(c.owner_gates || c.gates_auto) },
    { key: "lip_sync", kind: "clip", title: "Nhép miệng", ic: "film", local: [["local", "Wan"]], rent: [["local", "Wan 2.2"]], cur: "local", part: true, off: !c.lip_sync },
  ];
  // a step taken out of the pipeline (dragged to "Không dùng"): no clips, no sets, no lip sync, no music
  // what the owner's other machines take (app/peers.py): the pictures through their ComfyUI, the music and the sound
  // effects as jobs (app/peerjob.py; owner 2026-12-19: "Phải có option làm nhạc trên máy mượn")
  const PEER_KINDS = ["image", "music"];
  const isOff = (st) => st.off || (st.key === "ai_clips" && !(+c.ai_clips > 0)) || (st.key === "music_provider" && st.cur === "none");
  const canOff = (st) => ["ai_clips", "sets", "lip_sync", "music_provider"].includes(st.key);
  const apisOf = (kind) => (P[kind] || []).filter((p) => p.key && apiReady(p));
  const gpuOn = gpus.some((id) => prov(id).on());
  // where a step is: its API, else the place its machine work runs (a step whose choice needs no GPU stays here)
  const at = (st) => { if (isOff(st)) return "off";
    if (st.kind === "image" && st.cur === "flow") return "flow";
    const p = apisOf(st.kind).find((x) => x.id === st.cur); if (p) return "pk-" + p.key;
    if (whereOf(st.kind) === "peer" && PEER_KINDS.includes(st.kind)) return "peer";
    return whereOf(st.kind) === "rent" && st.rent.some(([v]) => v === st.cur) ? "rent" : "local"; };
  const NODES = ["local", "peer", "rent", "flow", ...new Set(["image", "voice", "music"].flatMap((k) => apisOf(k).map((p) => "pk-" + p.key))), "off"];
  const optsAt = (node, st) => node === "flow" ? [["flow", "Google Flow (Prompt thủ công / Extension · 0 credit)"]] : node === "local" || node === "peer" ? st.local : node === "rent" ? st.rent : node === "off" ? [] : apisOf(st.kind).filter((p) => "pk-" + p.key === node).map((p) => [p.id, p.label]);
  // "peer": the owner's other machines draw the pictures and the sets (app/peers.py); "off": the step is not done
  const accepts = (node, st) => node === "off" ? canOff(st) : node === "flow" ? st.kind === "image" && !st.part : node === "peer" ? PEER_KINDS.includes(st.kind) && may("local")
    : node === "local" ? st.local.length > 0 && may("local") && localOn(st.kind) : node === "rent" ? gpuOn && st.rent.length > 0 && may("rent") : st.kind !== "clip" && !st.part && optsAt(node, st).length > 0;
  const nodeName = (id) => id === "local" ? "Máy này" : id === "peer" ? "Máy khác của bạn" : id === "off" ? "Không dùng" : id === "rent" ? `GPU thuê${gpuOn ? " · " + (prov(gp)?.name || "") : ""}` : prov(id)?.name || id;
  const nodeLogo = (id) => id === "local" ? `<span class="fl-logo fx-here" aria-hidden="true">${icon("cpu")}</span>` : id === "peer" ? `<span class="fl-logo fx-here" aria-hidden="true">${icon("users")}</span>` : id === "off" ? `<span class="fl-logo fx-here" aria-hidden="true">${icon("off")}</span>` : id === "rent" ? (prov(gp) ? flLogo(prov(gp)) : `<span class="fl-logo fx-here" aria-hidden="true">${icon("cloud")}</span>`) : flLogo(prov(id));
  const label = (st) => { const where = at(st);
    if (where === "off") return "không làm";
    if (st.key === "sets") return `ảnh mẫu nhân vật, địa điểm, đồ vật · cùng nơi với Ảnh${c.gates_auto ? " · tự duyệt" : ""}`;
    if (st.key === "lip_sync") return "cảnh nói có nhép miệng · cùng nơi với Clip";
    if (where === "peer") return "Klein int8 trên máy rảnh trong mạng";
    if (st.kind === "clip") return `${+c.ai_clips || 0} cảnh động mỗi video · ${where === "rent" ? "Wan 2.2" : "Wan"}`;
    return optsAt(where, st).find(([v]) => v === st.cur)?.[1] || "chưa chọn"; };
  // a step given to a place that cannot run it (not connected): the video would stop at that step
  const why = (st) => { const n = at(st);
    if (n === "off" || n === "peer") return "";
    if (n === "local" && !localOn(st.kind)) return `Máy này chưa nối ${st.kind === "voice" ? "giọng đọc" : st.kind === "music" ? "nhạc" : "ảnh & clip"}`;
    if (n === "rent" && !gpuOn) return "GPU thuê chưa nối Vast.ai / RunPod";
    if (n.startsWith("pk-") && !prov(n)?.on()) return `${prov(n)?.name || n} chưa có khoá`;
    return ""; };
  const bad = STEPS.filter((st) => why(st));
  const anyRent = STEPS.some((st) => at(st) === "rent");
  const preset = (mode) => STEPS.every((st) => at(st) === mode || at(st).startsWith("pk-") || (mode === "rent" && !st.rent.length));
  // templates: one click wires the whole pipeline (the owner, 2026-12-07: "pipeline cơ bản, bấm vào ra luôn luồng, đấu dây")
  const TEMPLATES = [
    { id: "slide", name: "Slide ảnh (cơ bản)", sub: "Ảnh tĩnh, giọng và nhạc chạy trên máy này; không nhân vật, không clip, không nhép miệng",
      patch: { factory: "local", where: { voice: "local", image: "local", clip: "local", music: "local" }, ai_clips: 0, lip_sync: false, owner_gates: false, gates_auto: false },
      is: () => !(+c.ai_clips > 0) && !c.lip_sync && !(c.owner_gates || c.gates_auto) && ["voice", "image", "music"].every((k) => whereOf(k) === "local") },
    { id: "film", name: "Phim nhân vật", sub: "Nhân vật, dàn cảnh và ảnh trên máy khác của bạn; giọng, clip, nhạc, nhép miệng trên GPU thuê; dựng phim ở đây",
      patch: { factory: "rent", where: { voice: "rent", image: "peer", clip: "rent", music: "rent" }, ai_clips: Math.max(+c.ai_clips || 0, 10), lip_sync: true, gates_auto: true,
               ...(c.music_provider === "none" ? { music_provider: "comfyui" } : {}) },
      is: () => +c.ai_clips > 0 && !!c.lip_sync && !!(c.owner_gates || c.gates_auto) && whereOf("image") === "peer" && ["voice", "clip", "music"].every((k) => whereOf(k) === "rent") },
  ];
  const out = (id, part, name, sub) => { const p = prov(id), on = p.on();
    return `<div class="fl-node${on ? "" : " off"}" data-out="${id}"><button type="button" class="fl-open" data-part="${part}">${flLogo(p)}<span><b>${esc(name)}</b><small>${sub}</small></span></button></div>`; };
  el.innerHTML = `<div class="card"><div class="head"><h2>Xưởng của ${esc(ch.name)} chạy ở đâu?</h2></div>
      <div class="fl-modes">
        <button type="button" class="fl-mode${preset("local") ? " on" : ""}" data-mode-set="local" aria-pressed="${preset("local")}"><b>Cây nhà lá vườn</b><small>Mọi công đoạn chạy trên card của máy này</small></button>
        <button type="button" class="fl-mode${preset("rent") ? " on" : ""}" data-mode-set="rent" aria-pressed="${preset("rent")}"><b>Thuê GPU</b><small>Mọi việc nặng chạy trên GPU thuê theo giờ; máy này điều phối và dựng phim</small></button>
      </div>
      ${!preset("local") && !preset("rent") ? `<p class="muted fx-mixed">Đang kết hợp: ${STEPS.map((st) => `${esc(st.title)} ở ${esc(nodeName(at(st)).split(" · ")[0])}`).join(" · ")}. Bấm một ô trên để đưa mọi công đoạn về một chỗ, hoặc kéo từng công đoạn ở dưới.</p>` : ""}
      ${anyRent || preset("rent") ? `<div class="fl-picks"><span class="fl-label">Dịch vụ GPU</span>${gpus.map((id) => pick(id, prov(id).name, prov(id).on() && gp === id, !prov(id).on(), prov(id).on() ? "" : "chưa nối · Cài đặt")).join("")}
        <span class="fl-label">Kho model</span>${pick("r2", "Cloudflare R2", prov("r2").on(), !prov("r2").on(), prov("r2").on() ? esc(prov("r2").state()) : "chưa nối · Cài đặt")}
        <button type="button" class="btn small" id="fl-auto">Tự trả máy…</button></div><div id="fl-rent" class="fl-rent fl-rent-wide"></div>` : ""}
    </div>
    <div class="card"><div class="head"><h2>Mẫu xưởng</h2></div><p class="muted">Bấm một mẫu để đấu sẵn cả luồng bên dưới; sau đó vẫn đổi từng công đoạn được.</p>
      <div class="fl-modes">${TEMPLATES.map((t) => `<button type="button" class="fl-mode${t.is() ? " on" : ""}" data-tpl="${t.id}" aria-pressed="${t.is()}"><b>${esc(t.name)}</b><small>${esc(t.sub)}</small></button>`).join("")}</div>
      <details class="fx-sendbox"><summary>Chép kênh này (tên, cài đặt, xưởng) sang máy khác của bạn</summary><div class="row" style="gap:6px;margin-top:8px"><select id="fx-send-to" class="fit" aria-label="Máy nhận"><option value="">Đang tìm máy…</option></select><button type="button" class="btn small" id="fx-send">Chép sang</button></div></details></div>
    <div class="card fx-map"><svg class="fx-wires" aria-hidden="true"></svg>
      ${bad.length ? `<div class="note">${icon("info")}<div><b>${bad.map((st) => esc(st.title)).join(", ")}</b> chưa có nơi làm sẵn (${bad.map((st) => esc(why(st))).join("; ")}). Tới bước đó app dừng hỏi bạn chọn máy, như 4090 hay 5070; chỉ khi bật <b>Tự chạy</b> thì bước đó mới lỗi.</div></div>` : ""}
      <p class="muted fx-tip">Kéo một công đoạn thả vào nơi làm (thả gần là được), hoặc bấm vào công đoạn để chọn. Bấm vào nơi làm để chỉnh chi tiết.</p>
      <div class="fx-list">${STEPS.map((st) => `<label class="fx-li${why(st) ? " bad" : ""}"><span class="fx-li-t">${icon(st.ic)}<b>${esc(st.title)}</b><small>${esc(label(st))}</small></span>
        <select data-list-step="${st.key}" aria-label="${esc(st.title)} làm ở đâu">${NODES.filter((n) => n === at(st) || accepts(n, st)).map((n) => `<option value="${n}" ${n === at(st) ? "selected" : ""}>${esc(nodeName(n).split(" · ")[0])}</option>`).join("")}</select></label>`).join("")}
        <div class="fx-li fixed"><span class="fx-li-t">${icon("film")}<b>Dựng phim</b><small>luôn trên máy này</small></span></div></div>
      <div class="fx-cols">
        <div class="fx-col"><h3 class="fl-coltitle">Công đoạn</h3>
          ${STEPS.map((st) => `<div class="fx-step${why(st) ? " bad" : ""}" data-step="${st.key}" data-at="${at(st)}"><button type="button" class="fx-step-main" aria-label="${esc(st.title)}: làm ở ${esc(nodeName(at(st)))}, ${esc(label(st))}${why(st) ? ". Lỗi: " + esc(why(st)) : ""}. Bấm để đổi nơi làm">${icon(st.ic)}<span><b>${esc(st.title)}</b><small>${why(st) ? `<span class="fx-err">${esc(why(st))}</span>` : esc(label(st))}</small></span></button><span class="fx-handle" title="Kéo sang nơi làm"></span></div>`).join("")}
          <div class="fx-step fixed" data-step="render"><span class="fx-step-main">${icon("film")}<span><b>Dựng phim</b><small>FFmpeg · luôn trên máy này</small></span></span><span class="fx-handle fixed"></span></div>
        </div>
        <div class="fx-col"><h3 class="fl-coltitle">Làm ở đâu</h3>
          ${NODES.map((id) => { const mine = STEPS.filter((st) => at(st) === id);
            const offNode = (name, what) => `<div class="fx-node off${mine.length ? " has-bad" : ""}" data-node="${id}"><span class="fx-port" aria-hidden="true"></span>${nodeLogo(id)}<span><b>${name}</b><small><span class="fx-no">Chưa nối</span> · ${what}</small></span><a class="btn small fx-connect" href="#/settings">Nối</a></div>`;
            if (id === "peer" || id === "off") return `<div class="fx-node${id === "off" ? " fx-off" : ""}" data-node="${id}"><span class="fx-port" aria-hidden="true"></span>${nodeLogo(id)}<span><b>${nodeName(id)}</b><small>${mine.length ? mine.map((x) => esc(x.title)).join(" · ") : id === "peer" ? "máy 4090/5070… đang bật, rảnh và cho mượn (Cài đặt › Máy xung quanh)" : "kéo công đoạn vào đây để bỏ nó khỏi xưởng"}</small></span></div>`;
            if (id === "local" && !["image", "voice", "music"].some(localOn)) return offNode("Máy này", "model chạy trên card máy này");
            if (id === "rent" && !gpuOn) return offNode("GPU thuê", "Vast.ai hoặc RunPod");
            return `<button type="button" class="fx-node" data-node="${id}" aria-label="${esc(nodeName(id))}: ${mine.length ? mine.map((x) => x.title).join(", ") : "đã nối, chưa giao công đoạn nào"}. Bấm để chỉnh"><span class="fx-port" aria-hidden="true"></span>${nodeLogo(id)}<span><b>${esc(nodeName(id))}</b><small>${mine.length ? `<span class="fx-ok">Đã nối</span> · ${mine.map((x) => esc(x.title)).join(" · ")}` : id === "local" && !["image", "voice", "music"].some(localOn) ? "chưa nối · bật ở Cài đặt › Tài khoản dịch vụ" : '<span class="fx-ok">Đã nối</span> · chưa giao công đoạn nào'}</small></span></button>`; }).join("")}
          <a class="fx-more" href="#/settings">+ Nối thêm API ở Cài đặt</a>
        </div>
        <div class="fx-col fx-outs"><h3 class="fl-coltitle">Đăng video</h3>${out("youtube", "YouTube", "YouTube", prov("youtube").on() ? (ch.yt_connected ? "Đã đăng nhập kênh · cài đặt đăng" : "Chưa đăng nhập kênh · cài đặt đăng") : "chưa nối · cài đặt đăng")}${out("youtube", "Short", "Short", c.shorts_teaser ? `Cắt Short ${+c.shorts_seconds || c.duration_sec || 50} giây từ mỗi tập` : "Không cắt Short · cài đặt")}${out("facebook", "Facebook", "Facebook", prov("facebook").on() ? (c.fb_publish ? "Đăng lên Trang · boost" : "Không đăng · cài đặt") : "chưa nối · đăng lên Trang, boost")}</div>
      </div>
    </div><div class="card"><div class="head"><h2>Nội quy xưởng</h2></div><div id="fx-rules"></div></div><dialog class="fl-drawer" aria-label="Cấu hình"></dialog><div class="fx-menu" role="menu" hidden></div>`;
  const map = $(".fx-map"), stepOf = (k) => STEPS.find((x) => x.key === k);
  factoryWires(); if (anyRent || preset("rent")) flowRent();
  factoryRules($("#fx-rules"), ch);
  el.querySelectorAll("[data-mode-set]").forEach((b) => { if (isAdmin() && !(S.me.modes || []).includes(b.dataset.modeSet)) { b.disabled = true; b.title = "Admin tổng chưa cho tài khoản này dùng chế độ này"; } });
  el.querySelectorAll("[data-mode-set]").forEach((b) => { b.onclick = () => {
    const r = b.dataset.modeSet === "rent", mode = r ? "rent" : "local";
    if (preset(mode)) return;
    chSave(ch, { factory: mode, where: { voice: mode, image: mode, clip: mode, music: mode }, ...(r ? { gpu_provider: gpus.find((id) => prov(id).on() && id === gp) || gpus.find((id) => prov(id).on()) || gp } : {}) },
      r ? "Xưởng: mọi công đoạn trên GPU thuê." : "Xưởng: mọi công đoạn trên máy này.");
  }; });
  api("/api/peers").then((r) => { const sel = $("#fx-send-to"); if (!sel) return;
    sel.innerHTML = r.machines.filter((m) => m.commands).map((m) => `<option value="${esc(m.url)}">${esc(m.name)}</option>`).join("") || `<option value="">${esc(r.note || "Chưa thấy máy nào khác")}</option>`; }).catch(() => {});
  $("#fx-send").onclick = () => act(async () => { const url = $("#fx-send-to").value; if (!url) throw new Error("Chưa thấy máy nào khác của bạn để gửi.");
    const r = await api("/api/peers/send", "POST", { channel_id: ch.id, url }); toast(`${r.updated ? "Đã cập nhật" : "Đã tạo"} kênh ${r.name} trên ${r.to}.`); });
  el.querySelectorAll("[data-tpl]").forEach((b) => { b.onclick = () => { const t = TEMPLATES.find((x) => x.id === b.dataset.tpl); if (!t || t.is()) return;
    chSave(ch, t.patch, `Xưởng: mẫu ${t.name}.`); }; });
  el.querySelectorAll("[data-pick=vast],[data-pick=runpod]").forEach((b) => { b.onclick = () => chSave(ch, { gpu_provider: b.dataset.pick }, `GPU thuê: ${prov(b.dataset.pick).name}.`); });
  if ($("[data-pick=r2]")) $("[data-pick=r2]").onclick = () => flowOpen("r2");
  if ($("#fl-auto")) $("#fl-auto").onclick = () => flowOpen("_me");
  el.querySelectorAll("[data-part]").forEach((b) => { b.onclick = (e) => { e.preventDefault(); factoryChannel(b.dataset.part, ch); }; });
  // a step moved to another place: it keeps its current choice if that place has it, else takes the place's first
  const connect = (st, node) => {
    if (!st || at(st) === node || !accepts(node, st)) return;
    if (node === "off") {
      const off = { ai_clips: { ai_clips: 0, lip_sync: false }, sets: { owner_gates: false, gates_auto: false }, lip_sync: { lip_sync: false }, music_provider: { music_provider: "none" } }[st.key];
      return chSave(ch, off, `${st.title}: không dùng.`);
    }
    const on = at(st) === "off" ? ({ ai_clips: { ai_clips: 10 }, sets: { gates_auto: true }, lip_sync: { lip_sync: true, ai_clips: Math.max(+c.ai_clips || 0, 10) }, music_provider: { music_provider: "comfyui" } }[st.key] || {}) : {};
    if (node === "peer") return chSave(ch, { ...on, where: { ...whereAll(), [st.kind]: "peer" }, ...(st.kind === "image" ? { image_provider: "comfyui" } : {}), ...(st.kind === "music" ? { sound_on_peer: true } : {}) }, `${st.title}: máy khác của bạn.`);
    if (st.kind === "music" && c.sound_on_peer) on.sound_on_peer = false;
    const opts = optsAt(node, st), v = opts.some(([x]) => x === st.cur) ? st.cur : opts[0][0];
    const patch = { ...on, ...(node === "local" || node === "rent" ? { where: { ...whereAll(), [st.kind]: node } } : {}) };
    if (st.part) return chSave(ch, patch, `${st.title}: ${nodeName(node)}.`);
    if (st.kind !== "clip" && v !== st.cur) { patch[st.key] = v; if (st.kind === "voice") patch.tts_voice = ""; }
    if (node === "rent" && !c.gpu_provider) patch.gpu_provider = gpus.find((id) => prov(id).on()) || gp;
    chSave(ch, patch, `${st.title}: ${nodeName(node)}.`);
  };
  el.querySelectorAll("[data-list-step]").forEach((s) => { s.onchange = () => connect(stepOf(s.dataset.listStep), s.value); });
  // drag a wire from a step (its dot or the card) onto a place: past the middle of the map, the nearest place that takes it
  let drag = null;
  const snap = (e, st) => { const col = map.querySelector(".fx-cols > .fx-col:nth-child(2)").getBoundingClientRect();
    if (e.clientX < col.left - 90 || e.clientX > col.right + 40) return null;
    let best = null, bd = 1e9;
    map.querySelectorAll("[data-node]").forEach((n) => { if (!accepts(n.dataset.node, st)) return; const b = n.getBoundingClientRect(), d = Math.abs(e.clientY - (b.top + b.height / 2)); if (d < bd) { bd = d; best = n; } });
    return bd < 90 ? best : null; };
  map.querySelectorAll(".fx-step:not(.fixed)").forEach((row) => {
    row.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      drag = { st: stepOf(row.dataset.step), row, x: e.clientX, y: e.clientY, on: false };
      row.setPointerCapture(e.pointerId);
    });
    row.addEventListener("pointermove", (e) => {
      if (!drag || drag.row !== row) return;
      if (!drag.on && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
      if (!drag.on) { drag.on = true; map.classList.add("dragging"); row.classList.add("drag");
        map.querySelectorAll("[data-node]").forEach((n) => n.classList.add(accepts(n.dataset.node, drag.st) ? "can" : "no")); }
      const hit = snap(e, drag.st);
      map.querySelectorAll("[data-node]").forEach((n) => n.classList.toggle("hot", n === hit));
      const port = hit?.querySelector(".fx-port")?.getBoundingClientRect();
      factoryWires({ key: drag.st.key, x: port ? port.left + port.width / 2 : e.clientX, y: port ? port.top + port.height / 2 : e.clientY });
    });
    const end = (e) => {
      if (!drag || drag.row !== row) return;
      const d = drag; drag = null;
      map.classList.remove("dragging"); row.classList.remove("drag");
      map.querySelectorAll("[data-node]").forEach((n) => n.classList.remove("can", "no", "hot"));
      if (!d.on) return stepMenu(d.st, row);
      const hit = e.type === "pointerup" ? snap(e, d.st) : null;
      factoryWires();
      if (hit) connect(d.st, hit.dataset.node);
    };
    row.addEventListener("pointerup", end); row.addEventListener("pointercancel", end);
    row.querySelector(".fx-step-main").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); stepMenu(stepOf(row.dataset.step), row); } });
  });
  // without dragging: a short list of the places the step can go
  const menu = $(".fx-menu");
  function stepMenu(st, row) {
    const r = row.getBoundingClientRect(), M = map.getBoundingClientRect();
    menu.innerHTML = `<div class="fx-menu-h">${esc(st.title)} làm ở</div>${NODES.filter((n) => accepts(n, st)).map((n) => `<button type="button" role="menuitemradio" aria-checked="${at(st) === n}" data-to="${n}">${nodeLogo(n)}<span>${esc(nodeName(n))}</span></button>`).join("")}`;
    menu.style.left = `${r.right - M.left + 8}px`; menu.style.top = `${r.top - M.top}px`; menu.hidden = false; map.append(menu);
    menu.querySelector("[aria-checked=true], button")?.focus();
    menu.onclick = (e) => { const b = e.target.closest("[data-to]"); if (b) { menu.hidden = true; connect(st, b.dataset.to); } };
    const away = (e) => { if (!menu.contains(e.target)) { menu.hidden = true; document.removeEventListener("pointerdown", away, true); } };
    setTimeout(() => document.addEventListener("pointerdown", away, true));
    menu.onkeydown = (e) => { if (e.key === "Escape") { menu.hidden = true; row.querySelector("button")?.focus(); } };
  }
  // a place clicked: the settings of every step that runs there
  map.querySelectorAll("[data-node]:not(.off)").forEach((n) => { n.onclick = () => placeDrawer(n.dataset.node); });
  function placeDrawer(node) {
    const d = $(".fl-drawer"), mine = STEPS.filter((st) => at(st) === node);
    const opts = (st) => optsAt(node, st);
    const part = (st) => {
      if (st.kind === "clip") return `<section class="fx-part"><h3>${icon(st.ic)} Clip</h3><label class="fl-field"><span>Số cảnh động mỗi video (0 = chỉ ảnh tĩnh có chuyển động)</span><input type="number" min="0" max="200" id="fx-clips" value="${+c.ai_clips || 0}"></label></section>`;
      return `<section class="fx-part"><h3>${icon(st.ic)} ${esc(st.title)}</h3><label class="fl-field"><span>${st.kind === "voice" ? "Engine / model giọng" : "Model"}</span><select data-set="${st.key}">${opts(st).map(([v, t]) => `<option value="${esc(v)}" ${v === st.cur ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
        ${st.kind === "image" ? `<label class="check"><input type="checkbox" id="fx-face" ${c.face_provider ? "checked" : ""}> Giữ mặt nhân vật (vẽ từ ảnh chân dung)</label>` : ""}
        ${st.kind === "voice" ? `<div class="fx-btns"><button type="button" class="btn small" id="fx-voices">Chọn giọng · nghe thử</button></div>` : ""}</section>`;
    };
    d.innerHTML = `<form method="dialog"><header><h2>${nodeLogo(node)} ${esc(nodeName(node))}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header>
      <div class="fl-body">${mine.length ? mine.map(part).join("") : `<p class="muted">Chưa có công đoạn nào làm ở đây. Kéo dây từ một công đoạn sang để nối.</p>`}
        ${/eleven/i.test(nodeName(node)) ? `<section class="fx-part"><h3>${icon("music")} Tiếng động</h3><label class="check"><input type="checkbox" id="fx-sfxapi" ${c.sfx_api ? "checked" : ""}> Tạo tiếng động bằng ElevenLabs theo mô tả thay vì tìm trong thư viện (40 credit mỗi giây)</label></section>` : ""}
        ${node === "flow" ? `<section class="fx-part"><h3>🌐 Dự án Google Flow của kênh</h3><label class="fl-field"><span>Link dự án Flow (tuỳ chọn · để mở thẳng dự án của kênh)</span><input id="fx-flowurl" value="${esc(c.flow_url || "")}" placeholder="https://labs.google/fx/vi/tools/flow/project/..."></label><div class="row" style="gap:6px"><button type="button" class="btn small primary" id="fx-flowsave">Lưu link Flow</button><button type="button" class="btn small" id="fx-flowdock">🎨 Mở khung Prompt vẽ Flow</button></div></section>` : ""}
        ${node !== "local" && node !== "flow" && prov(node) ? `<button type="button" class="btn small" id="fx-key">Khoá API của ${esc(nodeName(node))}…</button>` : ""}
        ${node === "local" || node === "rent" ? `<section class="fx-part"><h3>${icon("disk")} ${node === "rent" ? "Model trên R2 (máy thuê tải về)" : "Model có trên máy này"}</h3><div id="fx-models">${loading("Đang đọc danh sách model…")}</div></section>` : ""}</div></form>`;
    d.showModal();
    if (node === "local" || node === "rent") api(`/api/models?where=${node}`).then((m) => {
      const box = $("#fx-models"); if (!box) return;
      if (m.error) { box.innerHTML = `<p class="muted">${esc(m.error)}</p>`; return; }
      const gb = (n) => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`;
      const groups = {}; m.files.forEach((f) => (groups[f.group || "khác"] ||= []).push(f));
      box.innerHTML = `<p class="muted">${m.files.length} file · ${gb(m.files.reduce((a, f) => a + f.size, 0))}</p>` + Object.entries(groups).map(([g, fs]) =>
        `<details class="fx-models"><summary><b>${esc(g)}</b> <span class="muted">${fs.length} file · ${gb(fs.reduce((a, f) => a + f.size, 0))}</span></summary><ul>${fs.map((f) => `<li><span>${esc(f.key.slice(g === "khác" ? 0 : g.length + 1))}</span><small>${gb(f.size)}</small></li>`).join("")}</ul></details>`).join("");
    }).catch((e) => { const box = $("#fx-models"); if (box) box.innerHTML = `<p class="muted">${esc(e.message)}</p>`; });
    d.querySelectorAll("[data-set]").forEach((sel) => { sel.onchange = () => { d.close(); chSave(ch, { [sel.dataset.set]: sel.value, ...(sel.dataset.set === "tts_engine" ? { tts_voice: "" } : {}) }); }; });
    if ($("#fx-clips")) $("#fx-clips").onchange = (e) => chSave(ch, { ai_clips: Math.max(0, +e.target.value || 0) });
    if ($("#fx-face")) $("#fx-face").onchange = (e) => {
      const img = stepOf("image_provider").cur, refs = (P.image || []).filter((p) => p.ref && apiReady(p));
      const v = !e.target.checked ? "" : img === "comfyui" ? "comfyui" : refs.some((p) => p.id === img) ? img : refs[0]?.id || "comfyui";
      chSave(ch, { face_provider: v }, e.target.checked ? "Đã bật giữ mặt nhân vật." : "Đã tắt giữ mặt nhân vật.");
    };
    if ($("#fx-voices")) $("#fx-voices").onclick = () => { d.close(); setTimeout(() => factoryChannel(["Giọng đọc", "Cách kể"], ch), 30); };   // after the click and the close event are done with this panel
    d.querySelectorAll("[data-chpart]").forEach((b) => { b.onclick = () => { d.close(); setTimeout(() => factoryChannel(b.dataset.chpart, ch), 30); }; });
    if ($("#fx-sfxapi")) $("#fx-sfxapi").onchange = (e) => chSave(ch, { sfx_api: e.target.checked }, e.target.checked ? "Tiếng động: ElevenLabs tạo theo mô tả." : "Tiếng động: tìm trong thư viện.");
    if ($("#fx-key")) $("#fx-key").onclick = () => { d.close(); setTimeout(() => flowOpen(node), 30); };
    if ($("#fx-flowsave")) $("#fx-flowsave").onclick = () => { const u = $("#fx-flowurl").value.trim(); d.close(); chSave(ch, { flow_url: u }, "Đã lưu link dự án Google Flow."); };
    if ($("#fx-flowdock")) $("#fx-flowdock").onclick = () => { d.close(); window.VFLegacyPlus?.togglePromptDock?.(true); };
  }
  clearInterval(window.flTimer); window.flTimer = setInterval(() => (route.sub === "factory" && !document.hidden ? flowRent() : null), 10000);
  addEventListener("resize", () => factoryWires(), { once: true });
}
// Nội quy xưởng: a few switches, each a short name and one line of why, saved as soon as it is flipped
function factoryRules(box, ch) {
  if (!box) return;
  const c = ch.config, R = [
    ["script_first", "Viết kịch bản trước", "Máy đang bận vẽ video khác thì vẫn viết trước kịch bản các video mới tạo, để bạn duyệt sớm.", c.script_first],
    ["video_check", "Kiểm tra video trước khi đăng", "Soát đoạn đen, mất tiếng, âm lượng lệch, video cụt; có lỗi thì giữ lại chờ bạn xem.", c.video_check !== false],
    ["explainer_graphics", "Đồ hoạ Bản đồ & Dữ liệu (0 credit)", "Tự dựng cảnh bản đồ tuyến đường, biểu đồ cột, sơ đồ so sánh số liệu cho kênh kiến thức/tin tức không tốn credit vẽ ảnh.", !!c.explainer_graphics],
    ...(S.settings.machine_mode ? [] : [["director", "Đạo diễn tổng xem lại", "Một AI xem cả video lần cuối và sửa cảnh chưa ổn trước khi đăng.", c.director]]),
  ];
  box.innerHTML = `<div class="fx-rules">${R.map(([k, t, d, on]) => `<label class="fx-rule"><input type="checkbox" role="switch" data-rule="${k}" ${on ? "checked" : ""}><span class="fx-sw" aria-hidden="true"></span><span><b>${t}</b><small>${d}</small></span></label>`).join("")}</div>`;
  box.querySelectorAll("[data-rule]").forEach((x) => { x.onchange = () => chSave(ch, { [x.dataset.rule]: x.checked }, `${x.closest(".fx-rule").querySelector("b").textContent}: ${x.checked ? "bật" : "tắt"}.`); });
}
// the banner drawn by AI: which machine draws it (this one, the rented GPU, a connected image API), then a look, then use it
// where a picture can be drawn (this machine, a rented GPU, each image API with a key), as cards with the provider's logo
function drawPlaces(name) {
  flowApis();
  const apis = (S.api_providers?.image || []).filter((p) => p.key && apiReady(p)), gp = ["vast", "runpod"].find((id) => FLOW_PROVIDERS[id]?.on());
  // Google Flow first: it paints from the channel's own art, its name in the picture, for 0 credits (owner 2026-12-17)
  const L = [["flow", null, "Google Flow", "Nano Banana · 0 credit · vẽ theo ảnh của kênh"],
    ...(S.settings.machine_mode === "rent" || !localOn("image") ? [] : [["local", FLOW_PROVIDERS.local_image, "Máy này", "ComfyUI trên card của máy"]]),
    ...(gp ? [["rent", FLOW_PROVIDERS[gp], "GPU thuê", `${FLOW_PROVIDERS[gp].name} · vài phút khởi động`]] : []),
    ...apis.map((p) => { const [b, m] = p.label.split(" · "); return [p.id, FLOW_PROVIDERS["pk-" + p.key], m || b, `${m ? b + " · " : ""}${ptag(p)}`]; })];
  return { n: L.length, html: L.length ? `<div class="bn-places" role="radiogroup" aria-label="Máy vẽ">${L.map(([v, fp, t, sub], i) => `<label class="bn-place"><input type="radio" name="${name}" value="${esc(v)}" ${i ? "" : "checked"}>${fp ? flLogo(fp) : ""}<span><b>${esc(t)}</b><small>${esc(sub)}</small></span></label>`).join("")}</div>` : "" };
}
function bannerDraw(ch) {
  const P = S.api_providers || {}, apis = (P.image || []).filter((p) => p.key && apiReady(p));
  const rentOn = ["vast", "runpod"].some((id) => FLOW_PROVIDERS[id]?.on());
  const dp = drawPlaces("bn-place"), opts = { length: dp.n };
  let d = $("#bn-dlg"); if (!d) { d = document.createElement("dialog"); d.id = "bn-dlg"; d.className = "fl-drawer bn-dlg"; document.body.append(d); }
  d.innerHTML = `<form method="dialog" class="fl-wide"><header><h2>Vẽ ảnh bìa bằng AI · ${esc(ch.name)}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header><div class="fl-body">
    ${opts.length ? `<span class="eyebrow">Máy vẽ</span>${dp.html}`
      : note('Chưa có máy nào vẽ được: nối một API ảnh (Replicate...) hoặc GPU thuê ở <a href="#/settings">Cài đặt</a>.', "warn")}
    <label class="cast-f"><span>Muốn ảnh bìa thế nào <small class="muted">(không bắt buộc · để trống thì AI tự nghĩ theo chủ đề và phong cách kênh)</small></span><textarea id="bn-idea" rows="3" placeholder="Vd: làng quê Bắc Bộ thập niên 90, đồng lúa vàng, đống rơm, buổi chiều"></textarea></label>
    <label class="cast-f"><span>Dòng chữ dưới tên kênh <small class="muted">(không bắt buộc · chỉ Google Flow vẽ chữ; tên kênh luôn có)</small></span><input id="bn-tag" maxlength="60" placeholder="Vd: Phim hoạt hình làng quê Việt"></label>
    <div class="row"><button type="button" class="btn primary fit" id="bn-go" ${opts.length ? "" : "disabled"}>Vẽ</button><span id="bn-st" class="muted"></span></div>
    <div id="bn-out"></div></div></form>`;
  d.showModal();
  let tid = "";
  $("#bn-go").onclick = () => act(async () => {
    const place = d.querySelector("[name=bn-place]:checked")?.value;
    const r = await api(`/api/channels/${ch.id}/banner/draw`, "POST", { place, idea: $("#bn-idea").value.trim(), tagline: $("#bn-tag").value.trim() }); tid = r.id;
    $("#bn-go").disabled = true; const t0 = Date.now();
    for (;;) {
      await new Promise((ok) => setTimeout(ok, 3000)); if (!d.open) return;
      const st = await api(`/api/channel/art/${tid}`);
      $("#bn-st").textContent = st.status === "running" ? `Đang vẽ… ${Math.round((Date.now() - t0) / 1000)} giây` : "";
      if (st.status === "running") continue;
      $("#bn-go").disabled = false; $("#bn-go").textContent = "Vẽ lại";
      if (st.status !== "done") { $("#bn-out").innerHTML = note(esc(st.error || "Không vẽ được."), "warn"); return; }
      $("#bn-out").innerHTML = `<img class="bn-prev" src="${st.image}" alt="Ảnh bìa vừa vẽ"><div class="row"><button type="button" class="btn primary fit" id="bn-use">Đặt làm ảnh bìa${ch.yt_connected ? " trên YouTube" : ""}</button><span class="muted">Vẽ bởi ${esc(st.by)}</span></div>`;
      $("#bn-use").onclick = () => act(async () => { const o = await api(`/api/channels/${ch.id}/banner`, "POST", { art: tid }); toast(o.note); d.close(); drawOverview(ch); });
      return;
    }
  });
}
// the reviewer's notes read by an adviser: why they keep coming and where to change what
function reviewAdvise(ch) {
  const box = $("#rv-advice"); if (!box) return;
  box.innerHTML = loading("AI đang đọc các nhận xét…");
  api(`/api/channels/${ch.id}/review/advise`, "POST").then((r) => {
    const go = { "Nhân vật": "characters", "Thiết lập kênh": "settings", "Nhân sự": "staff", "Xưởng": "factory" };
    box.innerHTML = `<div class="rv-adv"><p>${esc(r.summary)}</p><ol>${r.tips.map((t) => `<li><b>${esc(t.problem)}</b><span>${esc(t.fix)}</span>${go[t.where] ? `<a href="${hashOf("channel", ch.id, go[t.where])}">Sửa ở ${esc(t.where)} →</a>` : `<small class="muted">${esc(t.where)}</small>`}</li>`).join("")}</ol></div>`;
  }).catch((e) => { box.innerHTML = note(esc(e.message), "warn"); });
}
// one group of the channel's settings (its voice, its YouTube) in the side panel
function factoryChannel(title, ch, heading = "") {
  const d = $(".fl-drawer"); if (!d) return;
  d.innerHTML = `<form method="dialog" class="fl-wide"><header><h2>${esc(heading || [].concat(title)[0])} · ${esc(ch.name)}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header><div class="fl-body"><div id="fl-chform"></div></div></form>`;
  d.addEventListener("close", () => { editChannel = null; }, { once: true });
  d.showModal();
  chPart = title; editChannel = structuredClone(ch);
  try { $("#fl-chform").classList.add("ch-inline"); renderChannelForm($("#fl-chform")); } finally { chPart = ""; }
  chSaveTop($("#fl-chform"));
}
// the steps in a chain, and from the last one (the edit) out to the publishing accounts
function factoryWires(live) {
  const c = $(".fx-map"), svg = c?.querySelector(".fx-wires");
  if (!svg) return;
  const R = c.getBoundingClientRect();
  svg.setAttribute("viewBox", `0 0 ${R.width} ${R.height}`);
  const pt = (el, side) => { const b = el.getBoundingClientRect(); return [side === "l" ? b.left - R.left : b.right - R.left, b.top + b.height / 2 - R.top]; };
  const curve = ([x1, y1], [x2, y2], cls = "") => { const mx = (x1 + x2) / 2; return `<path class="${cls}" d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}"/>`; };
  let html = "";
  c.querySelectorAll(".fx-step:not(.fixed)").forEach((row) => {
    const h = row.querySelector(".fx-handle"), from = pt(h, "r");
    if (live && live.key === row.dataset.step) { html += curve(from, [live.x - R.left, live.y - R.top], "live"); return; }
    const n = c.querySelector(`[data-node="${row.dataset.at}"] .fx-port`); if (n) html += curve(from, pt(n, "l"), row.classList.contains("bad") ? "bad" : "");
  });
  const r = c.querySelector('.fx-step.fixed .fx-handle'), places = c.querySelector(".fx-cols > .fx-col:nth-child(2)");
  if (r && places) {
    const [x1, y1] = pt(r, "r"), P = places.getBoundingClientRect(), lane = P.bottom - R.top + 18, left = P.left - R.left - 24, right = P.right - R.left + 24;
    c.querySelectorAll("[data-out]").forEach((n) => { const [x2, y2] = pt(n, "l"), rr = 14;
      html += `<path class="${n.classList.contains("off") ? "off" : "out"}" d="M${x1},${y1} C${left},${y1} ${left - 10},${lane} ${left + 30},${lane} H${right - 30} C${right + 10},${lane} ${right},${y2} ${x2},${y2}"/>`; });
  }
  svg.innerHTML = html;
}
// what the rented GPU is doing, what it cost, the credit left, the hours so far
async function flowRent() {
  const box = $("#fl-rent"); if (!box) return;
  if (!S.settings.gpu_rent) { box.innerHTML = ""; return; }
  let r; try { r = await api("/api/rent"); } catch (e) { box.innerHTML = `<small class="err">${esc(e.message)}</small>`; return; }
  if (!$("#fl-rent")) return;
  const idleLeft = r.phase === "idle" && r.idle_since ? Math.max(0, Math.round((r.grace_s - (Date.now() / 1000 - r.idle_since)) / 60)) : null;
  const now = r.phase === "off" ? (r.leftover ? `Còn máy ${esc(r.leftover.pod)} từ lần trước: sẽ nối lại và lấy nốt kết quả` : "Không thuê máy nào")
    : r.phase === "boot" ? `Đang khởi động ${esc(r.gpu || "máy")}…` : r.phase === "work" ? r.doing.map((d) => esc(d.label)).join(" · ") : `Rảnh${idleLeft != null ? `, tự trả máy sau ~${idleLeft} phút` : ""}`;
  box.innerHTML = `<div class="fl-pill ${r.phase}"><i aria-hidden="true"></i>${now}</div>
    <dl class="fl-stats">${r.phase !== "off" ? `<div><dt>Lượt này</dt><dd>${flUsd(r.cost_so_far)} · ${esc(r.gpu || "")} ${flUsd(r.price)}/giờ</dd></div>` : ""}
      <div><dt>Tháng này</dt><dd>${flHrs(r.totals?.month?.hours)} · ${flUsd(r.totals?.month?.cost)}</dd></div>
      <div><dt>Tổng đã thuê</dt><dd>${flHrs(r.totals?.all?.hours)} · ${flUsd(r.totals?.all?.cost)}</dd></div>
      <div><dt>Credit còn</dt><dd>${r.balance == null ? "chưa rõ" : flUsd(r.balance)}</dd></div></dl>
    <small class="muted">Tự trả máy sau ${esc(r.idle_minutes)} phút rảnh (tối đa ${esc(r.max_hours)} giờ) · ${r.shutdown_when_done ? "tắt máy này khi xong video" : "máy này chạy liên tục"} · mất điện giữa chừng thì làm tiếp từ bước dở</small>`;
}
// the side panel: one provider's settings (or the rented GPU's own: when to give it back)
let flSeq = 0;   // which panel is wanted now: a slow check for an earlier one must not draw over it
function flowOpen(id) {
  flSeq++;
  const d = $(".fl-drawer"); if (!d) return;
  const s = S.settings, me = id === "_me", p = me ? { name: "Tự trả máy", fields: [], adv: [] } : FLOW_PROVIDERS[id];
  const field = (f) => {
    const set = flowSet(f), name = f.k;
    const input = f.type === "area" ? `<textarea id="fl-${name}" rows="4" placeholder="${set ? "(để trống = giữ nguyên)" : esc(f.ph || "")}" spellcheck="false"></textarea>`
      : `<input id="fl-${name}" type="${f.type}" ${f.type === "password" ? `placeholder="${set ? "(để trống = giữ nguyên)" : esc(f.ph || "")}"` : `value="${esc(s[f.k] ?? "")}"`} autocomplete="off" spellcheck="false">`;
    return `<label class="fl-field"><span>${esc(f.label)} ${set && f.type !== "text" && f.type !== "number" ? '<b class="badge ok">đã lưu</b>' : ""}</span>${input}${f.help ? `<small class="muted">${f.help}</small>` : ""}</label>`;
  };
  const chk = (k, label) => `<label class="check"><input type="checkbox" id="fl-${k}" ${s[k] ? "checked" : ""}> ${label}</label>`;
  const body = me ? `${chk("shutdown_when_done", "Tắt máy này khi xong video")}${chk("autostart", "Tự chạy app khi bật Windows")}
      <div class="fl-two">${field(flTxt("gpu_idle_minutes", "Trả máy khi rảnh (phút)", "number"))}${field(flTxt("gpu_max_hours", "Tối đa mỗi lượt (giờ)", "number"))}</div>`
    : (p.fields || []).map(field).join("") + (p.adv?.length ? `<details><summary class="muted">Nâng cao</summary>${p.adv.map(field).join("")}</details>` : "")
      + (p.rent ? `<div class="row" style="margin-top:8px"><button class="btn small" type="button" id="fl-prices">Xem giá</button><button class="btn small" type="button" id="fl-trial">Thử thuê (~$1)</button><button class="btn small" type="button" id="fl-stop">Trả máy ngay</button></div><div id="fl-msg" class="muted" aria-live="polite"></div>` : "");
  d.innerHTML = `<form method="dialog"><header><h2>${me ? "" : flLogo(p)}${esc(p.name)}</h2><button class="btn icon-only" value="x" aria-label="Đóng">×</button></header>
    <div class="fl-body">${body}</div><footer><button class="btn primary" type="button" id="fl-save">Lưu</button></footer></form>`;
  d.showModal();
  const msg = (t) => { const m = $("#fl-msg"); if (m) m.innerHTML = t; };
  if ($("#fl-prices")) $("#fl-prices").onclick = () => act(async () => { const r = await api("/api/rent/prices"); msg(Object.entries(r).map(([k, v]) => `${esc(k)}: ${typeof v === "number" ? flUsd(v) + "/giờ" : esc(v ?? "không rõ")}`).join(" · ")); });
  if ($("#fl-trial")) $("#fl-trial").onclick = () => act(async () => { await api("/api/rent/trial", "POST"); msg("Đang thử thuê… xem trạng thái ở trang Xưởng."); });
  if ($("#fl-stop")) $("#fl-stop").onclick = () => act(async () => { await api("/api/rent/stop", "POST"); flowRent(); }, "Đã trả máy.");
  $("#fl-save").onclick = () => act(async () => {
    const patch = {};
    d.querySelectorAll("[id^=fl-]").forEach((e) => {
      if (!["INPUT", "TEXTAREA"].includes(e.tagName)) return;
      const k = e.id.slice(3);
      if (e.type === "checkbox") { patch[k] = e.checked; return; }
      const v = e.value.trim();
      if (k.startsWith("pk-")) { if (v) (patch.provider_keys ||= {})[k.slice(3)] = v; return; }
      if (e.type === "password" || e.tagName === "TEXTAREA") { if (v) patch[k] = v; return; }
      patch[k] = e.type === "number" ? +v : v;
    });
    await api("/api/settings", "POST", patch);
    d.close(); await flRerender();
  }, `Đã lưu ${p.name}.`);
}
// --------------------------------------------------------------- self-heal
const HEAL_STATUS = {
  new: ["Mới", ""], working: ["Đang sửa", "run"], open: ["Chưa sửa được", "warn"], reported: ["Đã gửi báo lỗi", ""], account: ["Cần nạp tiền / kiểm tra key", "warn"],
  transient: ["Lỗi tạm thời", ""], worked_around: ["Đã khắc phục", "ok"], not_code: ["Không phải lỗi code", ""], pr_open: ["Chờ bạn duyệt PR", "warn"],
  building: ["Đang build bản sửa", "run"], updating: ["Đang cập nhật", "run"], fixed: ["Đã sửa", "ok"], rejected: ["PR bị đóng", ""], ignored: ["Đã bỏ qua", ""],
};
const HEAL_ACT = {
  seen: (a) => `Gặp ở video #${a.video ?? "?"}`,
  retry: (a) => `Chạy lại video #${a.video} (${esc(a.why || "")})`,
  install: (a) => `Cài lại ${esc(a.tool)}: ${a.ok ? "xong" : "lỗi " + esc(a.error || "")}`,
  ai_decision: (a) => `AI chọn <b>${esc(a.action)}</b>${a.target ? " → " + esc(a.target) : ""}: ${esc(a.reason || "")}${a.code_bug ? " <i>(lỗi trong code)</i>" : ""}`,
  ai_unavailable: () => "Chưa có AI dùng được để chẩn đoán",
  ai_error: (a) => `AI lỗi: ${esc(a.error)}`,
  switch_image_provider: (a) => `Đổi nguồn ảnh của kênh sang ${esc(a.target)}`,
  setting_changed: (a) => `Đổi cài đặt${a.scope === "channel" ? " của kênh" : " chung"}: <b>${esc(a.label)}</b> <span class="muted">(${esc(a.key)}: ${esc(JSON.stringify(a.old))} → ${esc(JSON.stringify(a.new))})</span>${a.reverted ? " · <i>đã hoàn tác</i>" : ""}`,
  rule_decision: (a) => `Không có AI chẩn đoán: chọn theo loại lỗi → ${esc(a.target)}`,
  reverted: (a) => `Đã hoàn tác ${a.count} thay đổi cài đặt`,
  account: (a) => esc(a.why),
  reported: () => "Đã gửi email báo lỗi cho nhà phát triển",
  report_error: (a) => `Gửi email lỗi: ${esc(a.error)}`,
  fix_started: (a) => `Claude (${esc(a.model)}) đang sửa code trên nhánh ${esc(a.branch)}`,
  fix_skipped: (a) => `Không sửa code: ${esc(a.why)}`,
  fix_error: (a) => `Sửa code lỗi: ${esc(a.error)}`,
  fix_rejected: (a) => `Bỏ bản sửa: ${esc(a.why)}`,
  no_code_change: (a) => `Claude không sửa gì: ${esc(a.summary || "")}`,
  pr_opened: (a) => `Đã mở <a href="${esc(a.url)}" target="_blank" rel="noopener">Pull Request</a>`,
  pr_closed: () => "PR bị đóng không merge",
  build_started: () => "PR đã merge: đang build bản mới",
  updating: (a) => `Cập nhật lên ${esc(a.to || "")}`,
  fixed: (a) => `Đã chạy bản ${esc(a.version || "")}`,
};
async function renderSelfheal() {
  let d;
  try { d = await api("/api/selfheal"); } catch (e) { $("#tab-selfheal").innerHTML = `<div class="card">Không tải được: ${esc(e.message)}</div>`; return; }
  const chk = (id, on, label) => `<label class="check"><input type="checkbox" id="${id}" ${on ? "checked" : ""}> ${label}</label>`;
  const rows = d.incidents.map((i) => {
    const [label, cls] = HEAL_STATUS[i.status] || [i.status, ""];
    const seen = i.actions.filter((a) => a.what === "seen");
    const steps = i.actions.filter((a) => a.what !== "seen").map((a) => `<li>${(HEAL_ACT[a.what] || ((x) => esc(x.what)))(a)}</li>`).join("");
    const vids = [...new Set(seen.map((a) => a.video).filter(Boolean))];
    const canRevert = i.actions.some((a) => a.what === "setting_changed" && !a.reverted);
    const btns = [
      canRevert ? `<button class="btn small" data-heal="${i.id}/revert">Hoàn tác cài đặt</button>` : "",
      i.status !== "ignored" ? `<button class="btn small" data-heal="${i.id}/ignore">Bỏ qua</button>` : `<button class="btn small" data-heal="${i.id}/reopen">Mở lại</button>`,
      d.dev.ready && !["pr_open", "building", "updating", "working", "fixed", "ignored"].includes(i.status) ? `<button class="btn small" data-heal="${i.id}/fix">Sửa code ngay</button>` : "",
    ].join(" ");
    return `<tr><td>#${i.id}<div class="muted">${ago(i.ts)}</div></td>
      <td><span class="badge ${cls}">${label}</span><div class="muted">${i.kind === "error" ? "Video lỗi" : "Cảnh báo"}${vids.length ? ` · video ${vids.map((v) => "#" + v).join(", ")}` : ""}</div></td>
      <td><div style="max-width:520px;word-break:break-word">${esc(i.message.slice(0, 300))}</div><ul class="muted" style="margin:6px 0 0 16px;padding:0">${steps}</ul></td><td>${btns}</td></tr>`;
  }).join("");
  const devOn = d.dev.detail !== "Chế độ nhà phát triển đang tắt.";
  $("#tab-selfheal").innerHTML = `<div class="card">
    <h3 style="margin-top:0">Tự sửa lỗi</h3>
    <div class="muted" style="margin-bottom:8px">Chương trình theo dõi các video đang làm. Khi một bước lỗi, nó tự khắc phục an toàn: chạy lại khi lỗi mạng, cài lại FFmpeg/font, hoặc chuyển sang phương án dự phòng trong cài đặt: nhà cung cấp ảnh/nhạc/giọng khác đã có API key, AI khác đã đăng nhập, hoặc tắt bước không bắt buộc. AI chỉ được chọn trong các phương án máy này dùng được; mọi thay đổi cài đặt đều hoàn tác được. AI không chạy lệnh tuỳ ý và không đụng tới tiền hay API key. Mỗi video chỉ được chạy lại một lần cho mỗi lỗi.</div>
    <div class="grid">
      <div>${chk("h-enabled", d.enabled, "Bật tự sửa lỗi")}</div>
      <div><label for="h-ai">AI chẩn đoán lỗi</label>${aiSelect("h-ai", d.ai)}${d.ai_ready ? "" : '<div class="muted">AI này chưa dùng được trên máy (chưa cài/đăng nhập hoặc chưa có API key).</div>'}</div>
      <div>${d.report_available ? chk("h-report", d.report, "Gửi email báo lỗi cho nhà phát triển (đã xoá API key, email và tên người dùng)") : '<span class="muted">Bản này chưa có kênh gửi báo lỗi.</span>'}</div>
    </div>
    <details style="margin-top:12px" ${devOn ? "open" : ""}><summary><b>Chế độ nhà phát triển</b>: Claude tự sửa code và mở Pull Request</summary>
      <div class="muted" style="margin:8px 0">Chỉ dành cho máy của người phát triển: cần bản clone git của mã nguồn, lệnh <code>git</code>, <code>gh</code> (đã đăng nhập GitHub) và <code>claude</code>. Claude chỉ được sửa file trong <code>video_factory/</code> trên một nhánh <code>autofix/…</code>; chương trình kiểm tra code còn biên dịch được rồi mở Pull Request. <b>Không có gì lên main hay tới khách hàng trước khi bạn merge.</b> Merge xong, chương trình tự build, tự cập nhật khi rảnh rồi chạy lại video bị lỗi.</div>
      <div class="grid">
        <div>${chk("h-dev", devOn, "Máy này là máy nhà phát triển")}</div>
        <div><label for="h-repo">Thư mục bản clone git</label><input id="h-repo" value="${esc(d.repo || "")}" placeholder="vd D:\\code\\video_factory"></div>
        <div><label for="h-max">Số lần sửa code tối đa mỗi ngày</label><input id="h-max" type="number" min="0" value="${esc(d.max_fixes)}"><div class="muted">Hôm nay đã sửa: ${d.fixes_today}</div></div>
      </div>
      <div class="muted">Trạng thái: <b>${d.dev.ready ? "sẵn sàng" : esc(d.dev.detail)}</b></div>
    </details>
    <div class="row" style="margin-top:12px"><button class="btn" id="h-save">Lưu</button><span></span></div>
  </div>
  <div class="card"><h3 style="margin-top:0">Sự cố gần đây</h3>
    ${rows ? `<div class="table-wrap"><table><thead><tr><th>#</th><th>Trạng thái</th><th>Lỗi và các bước đã làm</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : '<div class="muted">Chưa có sự cố nào.</div>'}
  </div>`;
  $("#h-save").onclick = () => act(async () => {
    const patch = { selfheal_enabled: $("#h-enabled").checked, selfheal_ai: $("#h-ai").value, selfheal_dev: $("#h-dev").checked, selfheal_repo: $("#h-repo").value.trim(), selfheal_max_fixes: +$("#h-max").value || 0 };
    if ($("#h-report")) patch.selfheal_report = $("#h-report").checked;
    await api("/api/settings", "POST", patch);
    renderSelfheal();
  }, "Đã lưu");
  $("#tab-selfheal").onclick = (e) => {
    const b = e.target.closest("[data-heal]");
    if (b) act(async () => { await api(`/api/selfheal/${b.dataset.heal}`, "POST"); renderSelfheal(); }, b.dataset.heal.endsWith("/fix") ? "Đã bắt đầu sửa code (vài phút)" : b.dataset.heal.endsWith("/revert") ? "Đã hoàn tác" : "");
  };
}
function renderSettings() {
  const s = S.settings;
  const P = S.api_providers || { image: [], voice: [], music: [] };
  const keyNames = [...new Set(["image", "voice", "music", "sfx"].flatMap((k) => P[k] || []).map((p) => p.key).filter(Boolean))];  // local engines need no key; freesound (free key) only raises the sound-effect search allowance
  const keyInput = (name) => `<div><label>API key: <b>${esc(name)}</b> ${s.provider_keys_set?.[name] ? '<span class="badge ok">đã lưu</span>' : ""}</label><input id="s-pk-${esc(name)}" type="password" placeholder="${s.provider_keys_set?.[name] ? "(để trống = giữ nguyên)" : "nhập API key " + esc(name)}" autocomplete="off"></div>`;
  const priceRow = (kind, label) => `<div><b>${label}</b> (rẻ → đắt): ${(P[kind] || []).map((p) => `<a href="${p.pricing_url}" target="_blank" rel="noopener">${esc(p.label)}</a> ${esc(ptag(p))}`).join(" · ") || "chưa có"}</div>`;
  const secret = (k, label, ph = "") => `<div><label>${label} ${s[k + "_set"] ? '<span class="badge ok">đã lưu</span>' : ""}</label><input id="s-${k}" type="password" placeholder="${s[k + "_set"] ? "(để trống = giữ nguyên)" : ph}" autocomplete="off"></div>`;
  const txt = (k, label, type = "text") => `<div><label>${label}</label><input id="s-${k}" type="${type}" value="${esc(s[k])}"></div>`;
  const chk = (k, label) => `<label class="check"><input type="checkbox" id="s-${k}" ${s[k] ? "checked" : ""}> ${label}</label>`;
  const llmSel = (id, val, withSame) => `<select id="s-${id}">${withSame ? `<option value="same" ${val === "same" ? "selected" : ""}>Giống AI viết kịch bản</option>` : ""}${Object.entries(S.providers).map(([k, l]) => `<option value="${k}" ${k === val ? "selected" : ""}>${esc(l.split(" (")[0])}</option>`).join("")}</select>`;
  $("#tab-settings").innerHTML = `<div class="card vf-cfg">
    <h3 style="margin-top:0">AI viết kịch bản</h3>
    <div class="grid">
      <div><label for="s-writer_ai">AI viết kịch bản (chọn kèm model)</label>${aiSelect("s-writer_ai", s.writer_ai || "anthropic/claude-opus-5-5")}</div>
      <div><label for="s-reviewer_ai">AI duyệt kịch bản (agent thứ hai)</label>${aiSelect("s-reviewer_ai", s.reviewer_ai, [["", "Giống AI viết kịch bản"]])}</div>
      <div><label for="s-fallback_ai">AI dự phòng khi AI chính hết hạn mức</label>${aiSelect("s-fallback_ai", s.fallback_ai, [["", "Không dùng (hàng đợi chờ tới khi có lại)"]])}</div>
      <div><label>Số lượt duyệt & sửa tối đa</label><input id="s-review_rounds" type="number" value="${esc(s.review_rounds)}"></div>
    </div>
    <div class="grid" style="margin-top:8px">
      <div><label>Mức suy nghĩ <span class="muted">(Claude)</span></label><select id="s-claude_effort">${["low", "medium", "high"].map((m) => `<option ${m === s.claude_effort ? "selected" : ""}>${m}</option>`).join("")}</select></div>
    </div>
    <h4 style="margin:12px 0 4px">Kiểm ảnh</h4>
    <div class="grid">${chk("image_qa", "Cho AI xem từng ảnh và sinh lại ảnh hỏng (tốn thêm lượt gọi AI)")}${txt("image_qa_retries", "Số lần sinh lại tối đa mỗi ảnh", "number")}</div>
    <div class="muted" style="margin-top:8px">Đang dùng: <b>${esc(S.ai.writer.label)}</b>${S.ai.writer.ready ? "" : ` <span class="badge warn">${esc(S.ai.writer.detail)}</span>`}</div>
    <h3>Hình ảnh (mặc định)</h3><div class="grid">
      <div><label>Nguồn ảnh</label><select id="s-image_backend"><option value="comfyui" ${s.image_backend === "comfyui" ? "selected" : ""}>ComfyUI (model local / máy mượn / GPU thuê)</option><option value="flow" ${s.image_backend === "flow" ? "selected" : ""}>Google Flow · Prompt thủ công / Chrome Extension (0 credit)</option><option value="placeholder" ${s.image_backend === "placeholder" ? "selected" : ""}>Giả lập (chạy thử không cần GPU)</option>${(S.api_providers?.image || []).map((p) => `<option value="${p.id}" ${s.image_backend === p.id ? "selected" : ""}>${esc(p.label)} — ${esc(ptag(p))}</option>`).join("")}</select></div>
      <div data-only="img"><label>Workflow (file trong thư mục workflows/)</label><select id="s-image_workflow">${S.workflows.map((w) => `<option ${w === s.image_workflow ? "selected" : ""}>${esc(w)}</option>`).join("")}</select></div>
      <div><label>Độ phân giải ảnh</label><select id="s-image_long_edge">${[[1344, "1344 x 768 (nhanh)"], [1920, "1920 x 1088 (nét hơn, chậm hơn khoảng 2 lần)"]].map(([v, t]) => `<option value="${v}" ${v === +s.image_long_edge ? "selected" : ""}>${t}</option>`).join("")}</select></div></div>
    <div class="grid" style="margin-top:8px">
      ${secret("hf_token", "Hugging Face Token (vẽ ảnh FLUX miễn phí theo quota & tải model)", "hf_...")}
      <div><label>HF Token phụ xoay vòng (mỗi dòng 1 token hf_...) ${s.hf_trial_tokens_set ? '<span class="badge ok">đã lưu</span>' : ""}</label><textarea id="s-hf_trial_tokens" rows="2" placeholder="${s.hf_trial_tokens_set ? "(để trống = giữ nguyên)" : "hf_token_2\nhf_token_3"}"></textarea></div>
    </div>
    <div style="margin-top:6px">${chk("help_hf_space", "Vẽ ảnh cảnh song song trên Hugging Face Space (FLUX 3 Klein ZeroGPU · dùng HF Token để tăng tốc song song với GPU)")}</div>
    <div class="muted" data-only="api" style="margin-top:6px">Ảnh đang lấy qua API / Hugging Face / Google Flow nên không cần ComfyUI hay model trên máy này.</div>
    <div data-only="comfy"><h3>ComfyUI (chỉ dùng khi ảnh hoặc nhạc chạy trên máy)</h3><div class="grid">
      ${txt("comfy_url", "Địa chỉ ComfyUI")}${txt("comfy_dir", "Thư mục ComfyUI có sẵn (trống = tools/ComfyUI)")}${txt("comfy_extra_args", "Tham số thêm khi bật ComfyUI (vd --lowvram)")}
      ${chk("comfy_autostart", "Tự bật ComfyUI khi cần")}${txt("torch_index", "Bản PyTorch CUDA khi cài (cu128, cu126...)")}</div></div>
    <h3>GPU thuê</h3>
    <div class="grid">
      ${secret("gpu_vast_key", "API key Vast.ai")}${txt("gpu_max_price", "Giá tối đa (USD/giờ)", "number")}
      ${txt("gpu_r2_endpoint", "R2 endpoint")}${secret("gpu_r2_key_id", "R2 key ID (vf-models, chỉ đọc)")}${secret("gpu_r2_secret", "R2 secret (vf-models)")}
      ${secret("gpu_r2_work_key_id", "R2 key ID (vf-work)")}${secret("gpu_r2_work_secret", "R2 secret (vf-work)")}
    </div>
    <div class="grid">${chk("shutdown_when_done", "Tắt máy khi xong video")}${chk("autostart", "Tự chạy app khi bật Windows")}</div>
    <div id="shutdown-box" class="muted"></div>
    <details style="margin-top:6px"><summary class="muted">Nâng cao</summary><div class="grid">
      <div><label>Nhà cung cấp</label><select id="s-gpu_provider">${[["vast", "Vast.ai"], ["runpod", "RunPod"]].map(([v, t]) => `<option value="${v}" ${v === s.gpu_provider ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      ${chk("gpu_fallback", "Hết máy thì thử nhà cung cấp còn lại")}${secret("gpu_runpod_key", "API key RunPod", "rpa_...")}
      ${txt("gpu_type", "Loại card")}${txt("gpu_image", "Image")}${txt("gpu_disk_gb", "Ổ đĩa (GB)", "number")}
      ${txt("gpu_idle_minutes", "Tự xoá sau khi rảnh (phút)", "number")}${txt("gpu_max_hours", "Tự xoá sau tối đa (giờ)", "number")}${txt("gpu_r2_work_bucket", "Bucket sao lưu")}
      ${txt("gpu_boot_minutes", "Chờ máy sẵn sàng tối đa (phút)", "number")}${txt("gpu_registry_auth", "RunPod registry auth")}${secret("gpu_destroy_key", "Khoá tự xoá")}
      ${txt("gpu_min_ram_gb", "RAM tối thiểu (GB)", "number")}${txt("gpu_min_reliability", "Độ tin cậy tối thiểu (0-1)", "number")}${txt("gpu_min_inet_mbps", "Mạng tối thiểu (Mbit/s)", "number")}
      ${txt("gpu_r2_work_endpoint", "R2 endpoint vf-work (trống = như trên)")}${secret("gpu_cf_api_token", "Cloudflare API token (khoá R2 tạm)")}
    </div></details>
    <div class="row" style="margin-top:6px"><button class="btn small" id="rent-prices" type="button">Xem giá</button><button class="btn small" id="rent-trial" type="button">Thử thuê (đo tốc độ, ~$1)</button><button class="btn small" id="rent-stop" type="button">Trả máy ngay</button><button class="btn small" id="rent-cleanup" type="button">Dọn máy thuê còn sót</button></div>
    <div id="rent-status" class="muted" style="margin-top:6px"></div>
    <h3>Máy phụ</h3>
    <div class="muted" style="margin-bottom:6px">Các máy khác của bạn đang rảnh làm cùng video của máy này, qua portal (không cần chung mạng). Trong lúc làm giúp, máy phụ không nhận video khác; xong lại là máy bình thường.</div>
    <div class="grid">${chk("helpers_on", "Dùng máy phụ cho video của máy này")}${chk("lend_gpu", "Cho máy khác mượn máy này khi nó rảnh")}</div>
    <div class="grid">${chk("help_images", "Vẽ ảnh và thumbnail")}<label class="check muted"><input type="checkbox" disabled> Đọc giọng (sắp có)</label>${chk("help_clips", "Clip AI (máy phụ có model clip làm hộ)")}<label class="check muted"><input type="checkbox" disabled> Viết kịch bản (sắp có)</label></div>
    <div style="margin-top:8px"><label>Mã mượn máy — cho máy chạy riêng, không ghép với portal (tạo ở portal → Máy → Thêm máy) ${s.borrow_pairing_set ? '<span class="badge ok">đã lưu</span>' : ""}</label>
      <textarea id="s-borrow_pairing" rows="2" spellcheck="false" placeholder='${s.borrow_pairing_set ? "(để trống = giữ nguyên)" : "Dán mã vào đây: máy này chỉ dùng nó để nhờ máy khác vẽ, không thành worker, GPU thuê vẫn chạy"}'></textarea></div>
    <div class="grid">${txt("helper_machines", "Chỉ dùng các máy này (id, cách nhau dấu phẩy; trống = máy nào rảnh)")}${txt("comfy_helpers", "Hoặc ComfyUI trong cùng mạng LAN (vd http://192.168.1.20:8188)")}</div>
    <div class="row" style="margin-top:6px"><button class="btn small" id="helpers-scan" type="button">Quét máy phụ (qua portal)</button><span id="helpers-list" class="muted"></span></div>
    <h3>Máy xung quanh</h3>
    <div class="muted" style="margin-bottom:6px">Các máy khác của bạn đang bật trong mạng Tailscale và đang chạy app này. Mỗi máy tự quản hàng đợi của nó; máy nào rảnh và cho mượn thì vẽ giúp máy này khi bật "Dùng máy phụ". Không qua portal.</div>
    <div class="grid">${chk("peer_commands", "Nhận lệnh từ máy khác của bạn")}</div>
    <div class="row" style="margin-top:6px"><button class="btn small" id="peers-scan" type="button">Tìm lại</button></div>
    <div style="margin-top:8px"><label>Gửi lệnh cho AI trên một máy khác (vd: tải lại model bị thiếu, sửa file lỗi)</label>
      <div class="row" style="gap:8px;align-items:center"><select id="peer-to" class="fit" style="max-width:260px"></select></div>
      <textarea id="peer-prompt" rows="2" style="margin-top:6px" placeholder="Vd: kiểm tra model FLUX 3 Klein trong ComfyUI, thiếu hay hỏng thì tải lại"></textarea>
      <div class="row" style="margin-top:6px"><button class="btn small" id="peer-tell" type="button">Gửi lệnh</button><span id="peer-told" class="muted"></span></div></div>
    <div style="margin-top:10px"><label>Gửi kênh cho máy khác (cấu hình, nhân vật, dàn ý sách; không gửi video, không gửi đăng nhập YouTube/Facebook)</label>
      <div class="row" style="gap:8px;align-items:center"><select id="peer-ch" class="fit" style="max-width:260px">${myChannels().map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select>
        <select id="peer-ch-to" class="fit" style="max-width:260px"></select><button class="btn small" id="peer-send" type="button">Gửi kênh</button><span id="peer-sent" class="muted"></span></div></div>
    <div id="peers-list" class="muted" style="margin-top:6px">Đang tìm…</div>
    <div class="muted" data-only="img" style="margin-top:6px">Workflow có sẵn: <b>qwen_image_2_1</b> (25 bước), <b>qwen_image_2_1_turbo</b> (8 bước), <b>qwen_image_2_1_bf16</b> (đủ độ chính xác, cần 24 GB), <b>flux3_klein</b> (16 bước) và <b>flux3_klein_base</b> (50 bước), <b>z_image_turbo</b> (card 12-16 GB). Tải model tương ứng ở tab Hệ thống. Muốn dùng model khác: dựng workflow trong ComfyUI, đặt <code>%PROMPT%</code> vào ô prompt, chọn Export (API) và lưu file .json vào thư mục <b>workflows/</b>.</div>
    <h3>Giọng đọc</h3><div class="grid">${txt("aivis_url", "AivisSpeech (tiếng Nhật)")}${txt("fish_url", "Máy chủ Fish Audio S2 Pro (WSL/Docker)")}${txt("voicevox_url", "VOICEVOX (tiếng Nhật)")}${txt("openai_tts_url", "Server TTS OpenAI-compatible tuỳ chọn (vd http://127.0.0.1:8000/v1)")}${secret("openai_tts_key", "API key của server đó (nếu có)")}</div>
    <h3>Kiểm tra nhạc bản quyền</h3><div class="grid">${secret("audd_token", "AudD API token (dashboard.audd.io) - có thì dùng AudD")}${txt("acr_host", "Host (vd identify-ap-southeast-1.acrcloud.com)")}${secret("acr_key", "Access key")}${secret("acr_secret", "Access secret")}</div>
    <h3>Dựng video</h3><div class="grid">
      <div><label>Bộ mã hoá</label><select id="s-video_encoder">${[["auto", "Tự chọn (ưu tiên GPU)"], ["h264_nvenc", "GPU NVIDIA (NVENC)"], ["libx264", "CPU (x264)"]].map(([v, t]) => `<option value="${v}" ${v === s.video_encoder ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      ${txt("fps", "Khung hình/giây", "number")}${txt("crossfade", "Chuyển cảnh mờ (giây, 0 = cắt thẳng)", "number")}</div>
    <div data-only="clip"><h3>Clip video AI cho cảnh nhấn</h3><div class="grid">
      <div><label>Workflow ảnh thành video</label><select id="s-video_workflow">${S.video_workflows.map((w) => `<option ${w === s.video_workflow ? "selected" : ""}>${esc(w)}</option>`).join("")}</select></div>
      <div><label>Độ phân giải clip</label><select id="s-clip_height">${[[480, "480p (nhanh)"], [720, "720p (nét hơn, chậm hơn nhiều)"]].map(([v, t]) => `<option value="${v}" ${v === +s.clip_height ? "selected" : ""}>${t}</option>`).join("")}</select></div></div>
    <div class="muted" style="margin-top:6px">Bật cho từng kênh ở mục Hiệu ứng (số cảnh nhấn mỗi video). AI chọn cảnh và viết mô tả chuyển động.</div></div>
    <h3>Nhạc nền</h3><div class="grid">
      <div><label>Nguồn nhạc</label><select id="s-music_backend">${[["comfyui", "Sinh bằng AI (ACE-Step qua ComfyUI)"], ["library", "Lấy từ thư mục data/music"], ["none", "Không dùng nhạc"]].map(([v, t]) => `<option value="${v}" ${v === s.music_backend ? "selected" : ""}>${t}</option>`).join("")}${(S.api_providers?.music || []).map((p) => `<option value="${p.id}" ${s.music_backend === p.id ? "selected" : ""}>${esc(p.label)} — ${esc(ptag(p))}</option>`).join("")}</select></div>
      <div data-only="mus"><label>Workflow nhạc</label><select id="s-music_workflow">${S.music_workflows.map((w) => `<option ${w === s.music_workflow ? "selected" : ""}>${esc(w)}</option>`).join("")}</select></div>
      ${txt("music_volume", "Âm lượng nhạc nền (0-1)", "number")}</div>
    ${window.VF_REMOTE ? "" : `<h3>Portal trên cloud (điều khiển máy này từ xa)</h3>
    <div class="muted">Máy này làm worker: nó tự kết nối ra Firebase để nhận lệnh từ trang portal của bạn, không cần mở cổng. API key, đăng nhập AI, YouTube, Facebook vẫn nằm trên máy này. Trạng thái: ${S.cloud?.enabled ? (S.cloud.connected ? '<span class="badge ok">đã kết nối</span>' : `<span class="badge warn">chưa kết nối</span> ${esc(S.cloud.error || "")}`) : '<span class="badge">đang tắt</span>'}</div>
    <div style="margin-top:8px"><label>Mã ghép nối của máy này (portal cấp ở mục "Quản lý máy") ${s.cloud_pairing_set ? '<span class="badge ok">đã lưu</span>' : ""}</label>
      <textarea id="s-cloud_pairing" rows="2" placeholder='${s.cloud_pairing_set ? "(để trống = giữ nguyên)" : "Dán mã ghép nối vào đây rồi tích Bật kết nối"}'></textarea>
      <div class="muted">Mã này chứa khoá riêng của máy do server tạo. Có mã rồi thì tên máy, vai trò, địa chỉ cơ sở dữ liệu và kho file đều lấy từ mã; API key và đăng nhập kênh máy này cần sẽ được đọc từ server (không lưu xuống máy). Chủ sở hữu thu hồi máy trên portal là máy mất quyền ngay.</div></div>
    ${S.cloud?.locked ? note("<b>Máy này đã là worker của portal</b> và không quay lại chế độ chạy độc lập được: kết nối luôn bật, API key và đăng nhập lấy từ server. Nếu chủ sở hữu thu hồi máy trên portal, máy ngừng làm video cho tới khi được dán mã ghép nối mới." + (S.cloud.gate ? `<br><b>${esc(S.cloud.gate)}</b>` : "")) : note("Lưu ý: ngay khi máy kết nối thành công bằng mã ghép nối, nó <b>trở thành worker vĩnh viễn</b> — không tắt kết nối được nữa, và chỉ làm video khi server còn chấp nhận nó. Chỉ dán mã khi bạn đã quyết định chuyển máy này sang mô hình worker.")}
    <div class="grid" style="margin-top:8px">${S.cloud?.locked ? "" : chk("cloud_enabled", "Bật kết nối tới portal")}${txt("cloud_worker_name", "Tên máy này trong portal (vd: may-4090)")}${txt("cloud_db_url", "Địa chỉ Realtime Database (https://...firebasedatabase.app)")}${txt("cloud_owner_uid", "Mã chủ sở hữu (portal hiện mã này sau khi bạn đăng nhập)")}${txt("cloud_bucket", "Bucket của Firebase Storage (để xem video trong portal)")}</div>
    <details style="margin-top:8px" ${S.cloud?.locked ? "hidden" : ""}><summary class="muted">Cách ghép cũ, không qua server cấp khoá (không khuyên dùng: khoá service account có toàn quyền trên dự án)</summary>
    <div><label>Khoá service account của dự án Firebase (nội dung file JSON) ${s.cloud_service_account_set ? '<span class="badge ok">đã lưu</span>' : ""}</label>
      <textarea id="s-cloud_service_account" rows="3" placeholder='${s.cloud_service_account_set ? "(để trống = giữ nguyên)" : '{"type": "service_account", ...}'}'></textarea>
      <div class="muted">Lấy ở Firebase console → Project settings → Service accounts → Generate new private key. Khoá này chỉ lưu trên máy worker.</div></div></details>
    <div id="s-handover" style="margin-top:12px"></div>`}
    <h3>Đăng nhập AI cho máy không ai ngồi đăng nhập</h3>
    <div class="muted">Thường để trống: máy đã ghép với portal sẽ lấy các giá trị này từ server. Nhập ở đây khi máy này là nơi bạn đưa chúng lên server (Chuyển kênh giữa các máy → Gửi kèm API key).</div>
    <div class="grid" style="margin-top:8px">${secret("claude_code_token", "Token Claude Code (chạy lệnh <code>claude setup-token</code> trên máy có trình duyệt, dán dòng nó in ra; dùng được một năm)")}${secret("codex_api_key", "API key cho Codex")}</div>
    <div><label>Hoặc nội dung file <code>~/.codex/auth.json</code> của máy đã đăng nhập Codex bằng ChatGPT ${s.codex_auth_json_set ? '<span class="badge ok">đã lưu</span>' : ""}</label>
      <textarea id="s-codex_auth_json" rows="2" placeholder='${s.codex_auth_json_set ? "(để trống = giữ nguyên)" : '{"tokens": {...}}'}'></textarea></div>
    <h3>Facebook</h3>
    <div class="grid">${txt("fb_app_id", "App ID của ứng dụng Meta")}${secret("fb_app_secret", "App Secret")}</div>
    <div class="muted">Tạo một ứng dụng ở developers.facebook.com (loại Business), để ở chế độ Development, thêm sản phẩm "Facebook Login" và nhập <b>http://localhost:${location.port}/api/facebook/callback</b> vào "Valid OAuth Redirect URIs". Mỗi kênh đăng nhập và chọn Trang ở trang của kênh. Không có ứng dụng thì vẫn kết nối được bằng cách dán token, nhưng không chạy được quảng cáo.</div>
    <h3>YouTube</h3>
    <div><label>Nội dung file client_secret.json (OAuth client loại "Desktop app" trong Google Cloud, bật YouTube Data API v3) ${s.youtube_client_secret_set ? '<span class="badge ok">đã lưu</span>' : ""}</label>
      <textarea id="s-youtube_client_secret" rows="3" placeholder='${s.youtube_client_secret_set ? "(để trống = giữ nguyên)" : '{"installed": {...}}'}'></textarea>
      <div class="muted">Dùng một project Google Cloud duy nhất cho mọi kênh; mỗi kênh đăng nhập riêng ở tab Kênh. Hạn mức mặc định khoảng 100 lượt upload mỗi ngày cho cả project.</div></div>
    </div><div class="savebar"><button class="btn primary" id="s-save">Lưu cài đặt</button><span class="muted">Áp dụng cho các video tạo sau khi lưu.</span></div>`;
  if (s.gpu_rent) {   // rented GPU: every model runs on the rented machine, nothing to set up about this one
    const card = $("#tab-settings > .vf-cfg"), local = /^(Hình ảnh|ComfyUI|Máy phụ|Giọng đọc|Clip video AI|Portal trên cloud|Đăng nhập AI cho máy)/;
    let drop = false;
    [...card.children].forEach((n) => {
      if (n.matches("h3")) drop = local.test(n.textContent.trim());
      if (drop || n.matches("[data-only]")) n.remove();
    });
  }
  {   // the providers (GPU, R2, YouTube, Facebook, AI sign-ins) are set up on Nhân sự, as a diagram
    const card = $("#tab-settings > .vf-cfg"), there = /^(GPU thuê|Facebook|YouTube|Đăng nhập AI cho máy)/;
    let drop = false;
    [...card.children].forEach((n) => { if (n.matches("h3")) drop = there.test(n.textContent.trim()); if (drop) n.remove(); });
  }
  VFStudio.organize($("#tab-settings > .vf-cfg"), "Cấu hình studio");
  VFStudio.dirtyStatus($("#tab-settings"));
  // Show ComfyUI-only fields only when something actually runs through ComfyUI.
  const syncSources = () => {
    if (!$("#s-image_backend")) return;
    const img = $("#s-image_backend").value, mus = $("#s-music_backend").value;
    const show = { img: img === "comfyui", mus: mus === "comfyui", comfy: img === "comfyui" || mus === "comfyui", clip: img === "comfyui" || mus === "comfyui" || S.comfy_installed, api: !["comfyui", "placeholder"].includes(img) };
    document.querySelectorAll("[data-only]").forEach((e) => { e.style.display = show[e.dataset.only] ? "" : "none"; });
  };
  if ($("#s-image_backend")) $("#s-image_backend").onchange = syncSources;
  if ($("#s-music_backend")) $("#s-music_backend").onchange = syncSources;
  const rentShow = async () => {
    const box = $("#rent-status"); if (!box) return;
    let r; try { r = await api("/api/rent"); } catch (e) { box.textContent = e.message; return; }
    const now = r.live ? `<b>Đang thuê</b> ${esc(r.gpu || "")} trên ${esc(r.provider)} (${esc(r.pod)}), $${(+r.price || 0).toFixed(2)}/giờ, đã tốn khoảng $${(+r.cost_so_far || 0).toFixed(2)}.` : r.pod ? `Đang khởi động máy ${esc(r.pod)} trên ${esc(r.provider)}...` : "Không thuê máy nào.";
    const left = r.leftover ? ` <span class="badge warn">còn ghi nhận máy ${esc(r.leftover.pod)} (${esc(r.leftover.provider)}): đang làm nốt việc hoặc chưa xoá được</span>` : "";
    const hist = (r.history || []).filter((h) => h.pod).slice(0, 5).map((h) => `${new Date(h.since * 1000).toLocaleString()}: ${esc(h.gpu || h.provider)} ${Math.round((h.hours || 0) * 60)} phút ~$${(+h.cost || 0).toFixed(2)}${h.boot_s ? `, sẵn sàng sau ${Math.round(h.boot_s / 60)} phút` : ""}${h.destroyed ? "" : " <b>(chưa xoá được!)</b>"}`).join("<br>");
    box.innerHTML = now + left + (hist ? `<br>${hist}` : "");
  };
  rentShow();
  const offShow = async () => {
    const box = $("#shutdown-box"); if (!box) return;
    let r; try { r = await api("/api/shutdown"); } catch { return; }
    box.innerHTML = r.pending ? `<b>Máy sẽ tắt lúc ${new Date(r.at * 1000).toLocaleTimeString()}</b> <button class="btn small" id="shutdown-cancel" type="button">Huỷ tắt máy</button>` : "";
    const b = $("#shutdown-cancel"); if (b) b.onclick = () => act(async () => { await api("/api/shutdown/cancel", "POST"); await offShow(); }, "Đã huỷ tắt máy.");
  };
  offShow();
  if ($("#rent-prices")) $("#rent-prices").onclick = () => act(async () => { const p = await api("/api/rent/prices"); $("#rent-status").innerHTML = Object.entries(p).map(([k, v]) => `${esc(k)}: ${typeof v === "number" ? "$" + v.toFixed(2) + "/giờ" : esc(v ?? "không rõ")}`).join(" · "); });
  if ($("#rent-trial")) $("#rent-trial").onclick = () => act(async () => { await api("/api/rent/trial", "POST"); }, "Đã bắt đầu thử thuê.");
  if ($("#rent-stop")) $("#rent-stop").onclick = () => act(async () => { await api("/api/rent/stop", "POST"); await rentShow(); }, "Đã trả máy.");
  if ($("#rent-cleanup")) $("#rent-cleanup").onclick = () => act(async () => { await api("/api/rent/cleanup", "POST"); }, "Đang dọn máy thuê còn sót (xem tab Hệ thống).");
  document.querySelectorAll("#tab-settings [data-mode]").forEach((b) => { b.onclick = () => act(async () => {
    const rent = b.dataset.mode === "rent";
    if (rent === !!S.settings.gpu_rent) return;
    await api("/api/settings", "POST", rent ? { machine_mode: "rent", gpu_rent: true, local_faces_auto: false, setup_done: true } : { machine_mode: "local", gpu_rent: false });
    await loadState(); render();
  }); });
  const drawPeers = async (fresh) => {
    const box = $("#peers-list"); if (!box) return;
    try {
      const r = await api("/api/peers" + (fresh ? "?fresh=1" : ""));
      const me = `<div>Máy này: <b>${esc(r.me.name)}</b>${r.me.dns ? ` · ${esc(r.me.dns)}` : ""} · bản ${esc(r.me.version)}</div>`;
      box.innerHTML = me + (r.note ? `<div>${esc(r.note)}</div>` : r.machines.length ? r.machines.map((m) =>
        `<div><a href="${esc(m.url)}" target="_blank" rel="noopener"><b>${esc(m.name)}</b></a> (${esc(m.host)}) · bản ${esc(m.version)} · ${m.free ? '<span class="badge ok">rảnh, nhờ được</span>' : `<span class="badge warn">${esc(m.why)}</span>`}${m.commands ? "" : ' · <span class="muted">không nhận lệnh</span>'}</div>`).join("") : "<div>Không thấy máy nào khác đang chạy app.</div>");
      if ($("#peer-ch-to")) $("#peer-ch-to").innerHTML = r.machines.filter((m) => m.commands).map((m) => `<option value="${esc(m.url)}">${esc(m.name)}</option>`).join("") || '<option value="">(chưa thấy máy nào nhận)</option>';
      if ($("#peer-to")) $("#peer-to").innerHTML = r.machines.filter((m) => m.commands).map((m) => `<option value="${esc(m.url)}">${esc(m.name)}</option>`).join("") || '<option value="">(chưa thấy máy nào nhận lệnh)</option>';
    } catch (err) { box.textContent = err.message || String(err); }
  };
  if ($("#peer-tell")) $("#peer-tell").onclick = () => act(async () => {
    const url = $("#peer-to").value, prompt = $("#peer-prompt").value.trim();
    if (!url) throw new Error("Chưa có máy nào để gửi.");
    if (!prompt) throw new Error("Viết yêu cầu trước.");
    await api("/api/peers/tell", "POST", { url, prompt });
    $("#peer-prompt").value = ""; $("#peer-told").innerHTML = `Đã gửi. Xem tiến độ ở <a href="${esc(url)}" target="_blank" rel="noopener">trang của máy đó</a> (Cài đặt → Trạng thái).`;
  });
  if ($("#peer-send")) $("#peer-send").onclick = () => act(async () => {
    const url = $("#peer-ch-to").value; if (!url) throw new Error("Chưa có máy nào để gửi.");
    $("#peer-sent").textContent = "Đang gửi…";
    const r = await api("/api/peers/send", "POST", { channel_id: +$("#peer-ch").value, url });
    $("#peer-sent").textContent = `${r.updated ? "Đã cập nhật" : "Đã tạo"} kênh ${r.name} trên ${r.to}.`;
  });
  if ($("#peers-scan")) { $("#peers-scan").onclick = () => act(() => drawPeers(true)); drawPeers(false); }
  if ($("#helpers-scan")) $("#helpers-scan").onclick = () => act(async () => {
    const r = await api("/api/helpers");
    $("#helpers-list").innerHTML = r.note ? esc(r.note) : r.machines.length ? r.machines.map((m) => `<b>${esc(m.name)}</b> (${esc(m.id)}): ${m.helping_me ? "đang vẽ cùng máy này" : m.free ? "rảnh, dùng được" : esc(m.why)}`).join(" · ") : "Không thấy máy nào khác của bạn.";
  });
  syncSources();
  drawHandover();
  $("#s-save").onclick = () => act(async () => {
    const patch = { provider_keys: {} };
    document.querySelectorAll("#tab-settings input[id^=s-], #tab-settings select[id^=s-], #tab-settings textarea[id^=s-]").forEach((e) => {
      const k = e.id.slice(2);
      if (k === "save") return;
      if (k.startsWith("pk-")) { const v = e.value.trim(); if (v) patch.provider_keys[k.slice(3)] = v; return; }
      patch[k] = e.type === "checkbox" ? e.checked : e.type === "number" || ["image_long_edge", "clip_height"].includes(k) ? +e.value : e.value.trim();
    });
    if (!Object.keys(patch.provider_keys).length) delete patch.provider_keys;
    await api("/api/settings", "POST", patch);
    dirty = false;
    await loadState(); if (tab === "settings") renderSettings();
  }, "Đã lưu.");
}

// Moving channels between machines: put this machine's channels on the server, take a channel from it
async function drawHandover() {
  const box = $("#s-handover");
  if (!box) return;
  if (!S.cloud?.connected) { box.innerHTML = '<div class="muted">Kết nối tới portal xong thì ở đây có phần chuyển kênh giữa các máy.</div>'; return; }
  let d; try { d = await api("/api/cloud/channels"); } catch (e) { box.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  if (!$("#s-handover")) return;
  const local = S.channels;
  box.innerHTML = `<h3>Chuyển kênh giữa các máy</h3>
    <div class="muted">Máy đang chạy đầy đủ có thể đưa cấu hình các kênh lên server (thiết lập, dàn nhân vật, trí nhớ series, nội dung và kế hoạch sách), rồi máy khác nhận về để chạy tiếp. Video đã làm vẫn nằm ở máy cũ.</div>
    <div style="margin-top:8px;display:grid;gap:6px">${local.map((c) => `<label class="check"><input type="checkbox" data-push="${c.id}" checked> ${esc(c.name)}${c.config.handed_over ? ' <span class="badge warn">đã chuyển đi, không chạy ở máy này</span> <button class="btn small" data-back="' + c.id + '">Chạy lại ở máy này</button>' : ""}</label>`).join("") || '<span class="muted">Máy này chưa có kênh nào.</span>'}</div>
    <div style="margin-top:8px;display:grid;gap:6px">
      <label class="check"><input type="checkbox" id="ho-stop"> Sau khi đẩy, <b>ngừng chạy các kênh đó ở máy này</b> (không tạo video mới, không tự trả lời bình luận, không tự boost) để máy khác tiếp quản</label>
      <label class="check"><input type="checkbox" id="ho-logins"> Gửi kèm đăng nhập YouTube và Facebook của kênh, để máy nhận không phải đăng nhập lại</label>
      <label class="check"><input type="checkbox" id="ho-keys"> Gửi kèm <b>API key của máy này và file client_secret của YouTube</b> (Claude API, Replicate, ElevenLabs, Freesound, Hugging Face, ứng dụng Meta...)</label>
      <div class="muted">Đăng nhập và API key được lưu ở một nhánh riêng trên Firebase mà trang portal không đọc được: chỉ máy worker (có khoá service account của dự án) mới lấy được.</div></div>
    <div class="row" style="margin-top:10px"><button class="btn primary fit" id="ho-push">Đẩy lên server</button><span class="muted" id="ho-msg"></span></div>
    <h3>API key trên server</h3>
    ${d.keys ? `<div>Từ máy <b>${esc(d.keys.from)}</b>, ${ago(d.keys.at / 1000)}: <span class="muted">${d.keys.names.map((n) => esc(n.replace("provider:", "").replace("youtube_client_secret", "file client_secret YouTube").replace(/_/g, " "))).join(" · ") || "trống"}</span></div>
      <div class="row" style="margin-top:8px"><button class="btn fit" id="ho-keys-pull">Lấy API key về máy này</button><span class="muted">Key có trên server sẽ thay key cùng tên ở máy này; key chỉ máy này có thì giữ nguyên.</span></div>` : '<div class="muted">Chưa có. Tích ô "Gửi kèm API key" ở trên rồi bấm Đẩy lên server.</div>'}
    <h3>Kênh đang có trên server</h3>
    ${d.channels.length ? `<div class="table-wrap"><table><thead><tr><th>Kênh</th><th>Đẩy lên từ</th><th>Đang chạy ở</th><th></th></tr></thead><tbody>${d.channels.map((c) => `<tr><td><b>${esc(c.name)}</b>${c.youtube ? `<div class="muted">YouTube: ${esc(c.youtube)}</div>` : ""}${c.has_logins ? '<div class="muted">có kèm đăng nhập</div>' : ""}</td><td>${esc(c.from)}<div class="muted">${ago(c.at / 1000)}</div></td><td>${c.owner ? esc(c.owner) + (c.owner === d.worker ? " (máy này)" : "") : '<span class="badge warn">chưa máy nào</span>'}</td><td>${c.owner === d.worker && c.running_here ? "" : `<button class="btn small" data-pull="${esc(c.key)}" data-owner="${esc(c.owner)}">Lấy về máy này</button>`}</td></tr>`).join("")}</tbody></table></div>` : '<div class="muted">Chưa có kênh nào trên server.</div>'}`;
  $("#ho-push").onclick = async () => {
    const only = [...box.querySelectorAll("[data-push]:checked")].map((e) => +e.dataset.push), stop = $("#ho-stop").checked, logins = $("#ho-logins").checked, keys = $("#ho-keys").checked;
    if (!only.length && !keys) return toast("Chọn ít nhất một kênh, hoặc tích gửi API key.", 0, true);
    if (stop && !(await sure(`Đẩy ${only.length} kênh lên server và NGỪNG chạy chúng ở máy này?\nVideo đang có vẫn giữ nguyên; máy này sẽ không tạo video mới, không tự trả lời bình luận hay boost cho các kênh đó nữa.`))) return;
    act(async () => { const r = await api("/api/cloud/push", "POST", { only, hand_over: stop, logins, keys }); await loadState(); await drawHandover(); toast(`Đã đẩy ${r.pushed.length} kênh lên server.` + (r.keys ? ` Đã gửi ${r.keys.length} API key/thiết lập đăng nhập.` : "") + (r.skipped_files.length ? ` Bỏ qua ${r.skipped_files.length} file quá lớn.` : ""), 7000); });
  };
  if ($("#ho-keys-pull")) $("#ho-keys-pull").onclick = async () => { if (!(await leaveOk())) return; dirty = false; if (await sure("Lấy API key và file client_secret YouTube từ server về máy này?")) act(async () => { const r = await api("/api/cloud/pull_keys", "POST"); await loadState(); renderSettings(); toast(`Đã nhận ${r.keys.length} API key/thiết lập.`, 6000); }); };
  box.querySelectorAll("[data-pull]").forEach((b) => { b.onclick = async () => {
    const o = b.dataset.owner;
    if (o && o !== d.worker && !(await sure(`Kênh này đang chạy ở máy "${o}". Lấy về máy này thì hai máy sẽ cùng chạy một kênh trừ khi bạn ngừng nó ở máy kia trước. Vẫn lấy về?`))) return;
    act(async () => { const r = await api("/api/cloud/pull", "POST", { key: b.dataset.pull }); await loadState(); await drawHandover(); toast(`Đã nhận kênh "${r.name}" về máy này.` + (r.logins ? " Đăng nhập YouTube/Facebook đã có sẵn." : " Hãy kết nối YouTube/Facebook cho kênh ở trang của kênh."), 8000); });
  }; });
  box.querySelectorAll("[data-back]").forEach((b) => { b.onclick = async (e) => { e.preventDefault(); if (await sure("Chạy lại kênh này ở máy này? Nếu máy khác cũng đang chạy nó, hãy ngừng ở máy kia trước.")) act(async () => { await api(`/api/channels/${b.dataset.back}/handover`, "POST", { back: true }); await loadState(); await drawHandover(); }, "Kênh chạy lại ở máy này."); }; });
}

// ---------------------------------------------------------------------- boot
// ---------------------------------------------------------------- "Đăng tay": a finished video put up by hand in YouTube Studio
// Opened by the portal's "Đăng tay" (http://127.0.0.1:8765/#/v/<id>/up) when YouTube took no more uploads from the app
// today: only what is needed, each with a Copy button, the two files to pick, and where to paste the link afterwards.
// What the app's own upload would choose, to pick the same by hand in YouTube Studio. The AI label comes first:
// YouTube asks it of realistic altered or synthetic content, and the app always declares it.
const YT_CATS = { 1: "Phim và hoạt hình", 2: "Ô tô và xe cộ", 10: "Âm nhạc", 15: "Thú cưng và động vật", 17: "Thể thao", 19: "Du lịch và sự kiện", 20: "Trò chơi", 22: "Mọi người và blog", 23: "Hài kịch", 24: "Giải trí", 25: "Tin tức và chính trị", 26: "Hướng dẫn và phong cách", 27: "Giáo dục", 28: "Khoa học và công nghệ", 29: "Tổ chức phi lợi nhuận" };
const YT_LANGS = { vi: "Tiếng Việt", en: "Tiếng Anh", ja: "Tiếng Nhật", ko: "Tiếng Hàn", zh: "Tiếng Trung", es: "Tiếng Tây Ban Nha", fr: "Tiếng Pháp", de: "Tiếng Đức", it: "Tiếng Ý", pl: "Tiếng Ba Lan", ro: "Tiếng Romania", pt: "Tiếng Bồ Đào Nha", th: "Tiếng Thái", id: "Tiếng Indonesia" };
const YT_SEEN = { public: "Công khai", unlisted: "Không công khai", private: "Riêng tư" };
function studioList(s, id) {
  const li = (k, v) => `<li><span>${k}</span><b>${v}</b></li>`;
  return `<div class="mu-row mu-studio"><b>Chọn trong YouTube Studio</b><ul>
    ${li("Nội dung bị thay đổi / tạo bằng AI (phần Hiện thêm)", "Có")}
    ${li("Dành cho trẻ em", s.kids ? "Có, nội dung dành cho trẻ em" : "Không, nội dung này không dành cho trẻ em")}
    ${li("Danh mục", esc(YT_CATS[s.category] || s.category || "Giáo dục"))}
    ${s.language ? li("Ngôn ngữ video và ngôn ngữ tiêu đề", esc(YT_LANGS[s.language] || s.language)) : ""}
    ${s.playlist ? li("Danh sách phát", esc(s.playlist)) : ""}
    ${s.srt ? li("Phụ đề", `<a href="/files/${id}/subs.srt" download>Tải file phụ đề</a> rồi tải lên ở bước Phần tử video`) : ""}
    ${li("Chế độ hiển thị", s.publish_time ? `Lên lịch, giờ đăng của kênh ${esc(s.publish_time)}` : esc(YT_SEEN[s.privacy] || s.privacy || "Riêng tư"))}
  </ul></div>`;
}
async function openManual(id) {
  if (!(await unlockVideo(id))) return;
  let m;
  try { m = await api(`/api/videos/${id}/manual`); } catch (e) { toast(e.message || "Không mở được video này.", 6000, true); return; }
  const tags = (m.tags || []).join(", ");
  const row = (label, key, val, rows) => `<div class="mu-row"><div class="mu-h"><b>${label}</b><button type="button" class="btn small" data-mu-copy="${key}">Copy</button></div>
    ${rows ? `<textarea readonly rows="${rows}" data-mu="${key}">${esc(val)}</textarea>` : `<input readonly data-mu="${key}" value="${esc(val)}">`}</div>`;
  const d = document.createElement("dialog");
  d.className = "vf-dlg mu-dlg";
  d.innerHTML = `<form method="dialog" class="mu-in">
    <div class="mu-top"><h2 style="margin:0">Đăng tay lên YouTube</h2><button class="btn small" value="x" aria-label="Đóng">×</button></div>
    <div class="muted" style="margin:4px 0 12px">${m.yt_channel ? `Kênh YouTube: <b>${esc(m.yt_channel)}</b> · ` : ""}YouTube Studio → <b>Tạo</b> → <b>Tải video lên</b>, rồi dán từng mục dưới đây.</div>
    <div class="mu-files">
      ${m.has_video ? `<a class="btn primary" href="/files/${id}/final.mp4" download="video_${id}.mp4">Tải video</a>` : `<span class="err">Chưa có file video</span>`}
      ${m.has_thumb ? `<a class="btn" href="/files/${id}/thumbnail.jpg" download="thumbnail_${id}.jpg">Tải thumbnail</a>` : ""}
    </div>
    ${row("File video trên máy", "video", m.video)}
    ${m.has_thumb ? row("File thumbnail trên máy", "thumb", m.thumb) : ""}
    ${row(`Tiêu đề <small class="muted">(${(m.title || "").length}/100)</small>`, "title", m.title)}
    ${row("Mô tả (đã kèm mốc chương)", "desc", m.description, 7)}
    ${row("Từ khoá (ô Thẻ, phần Hiện thêm)", "tags", tags, 2)}
    ${studioList(m.studio || {}, id)}
    <div class="mu-row mu-done"><b>Đăng xong: dán link video YouTube</b>
      <div class="mu-h"><input id="mu-url" placeholder="https://youtu.be/…" value="${esc(m.youtube_id ? `https://youtu.be/${m.youtube_id}` : "")}"><button type="button" class="btn primary" id="mu-ok">Đã đăng</button></div>
      <div class="muted" style="font-size:12.5px">App ghi nhận video đã lên và không tự đăng lại nữa.</div></div>
  </form>`;
  document.body.appendChild(d);
  d.addEventListener("close", () => d.remove());
  d.addEventListener("click", async (ev) => {
    const c = ev.target.closest("[data-mu-copy]");
    if (c) {
      const f = d.querySelector(`[data-mu="${c.dataset.muCopy}"]`);
      try { await navigator.clipboard.writeText(f.value); } catch { f.select(); document.execCommand("copy"); }
      c.textContent = "Đã copy"; setTimeout(() => { c.textContent = "Copy"; }, 1500);
      return;
    }
    if (ev.target.id === "mu-ok") {
      const b = ev.target; b.disabled = true;
      try {
        const r = await api(`/api/videos/${id}/manual_done`, "POST", { url: d.querySelector("#mu-url").value });
        toast(`Đã ghi nhận: https://youtu.be/${r.youtube_id}`); d.close(); pollVideos?.();
      } catch (e) { toast(e.message || "Chưa ghi nhận được.", 6000, true); b.disabled = false; }
    }
  });
  d.showModal();
}

(async () => {
  if (!window.VF_REMOTE) { const a = await api("/api/auth/me").catch(() => null); if (a?.enabled && !a.me) return loginScreen(a); }
  drawBell();
  await loadState();
  const res = await api("/api/videos");
  S.videos = res.videos;
  // a link given by the portal to an admin, opened on this machine: http://127.0.0.1:8765/#/v/<video id>
  const deep = +((/^#\/v\/(\d+)/.exec(location.hash) || [])[1] || 0), up = /^#\/v\/\d+\/up/.test(location.hash);
  if (deep) history.replaceState(null, "", "#/queue");
  route = parseHash();
  if (!S.settings.setup_done && !location.hash && !S.channels.length) { location.hash = "#/setup"; route = parseHash(); }  // first launch starts with the guide
  render();
  const asked = window.VF_REMOTE?.takeOpen?.() || deep;  // the portal's video list sent us here to look at one video
  if (asked && S.videos.some((v) => v.id === asked)) (up ? openManual : openDetail)(asked);
  onNotifications(res.notifications || []);
  // through the portal every poll is a round trip to the worker: slower, and not while the tab is hidden
  // (unchanged lists cost almost nothing there, but each question is still a round trip: ask less when nothing is running)
  let lastPoll = Date.now();
  setInterval(() => {
    if (document.hidden) return;
    const busy = S.videos.some((v) => ["queued", "running", "uploading"].includes(v.status));
    const gap = window.VF_REMOTE ? (busy ? 8000 : 20000) : (busy ? 4000 : 8000);
    if (Date.now() - lastPoll >= gap) { lastPoll = Date.now(); pollVideos(); }
  }, 2000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && Date.now() - lastPoll >= 3000) { lastPoll = Date.now(); pollVideos(); }
  });
})();
window.pauseQueue = pauseQueue; window.updateNow = updateNow;
Object.assign(window, { S, api, icon, toast, STATUS, curChannel, openDetail, drawDetail, drawOverview, pollVideos, loadState, loadPeers, loadBoard, render });
Object.defineProperty(window, "route", { get: () => route, configurable: true });
Object.defineProperty(window, "openVideo", { get: () => openVideo, configurable: true });
