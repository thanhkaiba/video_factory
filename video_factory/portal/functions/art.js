// The studio's own character pictures, added by the owner from a link (Admin tổng only).
//
//   artFetch   {url}                         -> {type, data: base64}: the picture, fetched here (a browser cannot
//                                                read most image sites directly); private addresses are refused
//   artSave    {name, series, source, color, cut, data: base64 webp (cropped here) or gif (kept moving)} -> {id, url}: kept in Storage, listed at
//                                                vf/<uid>/art/<id>, shown in the character picker for everyone on the portal
//   artDelete  {id}                          -> gone from the list and from Storage
//
// The clips of the opening screen (the big moving picture shown while the portal loads), Admin tổng only:
//   clipSave   {name, data: base64 mp4 or webm, up to 7 MB} -> {id, url}: kept in Storage, listed at vf/<uid>/clip/<id>
//   clipDelete {id}                          -> gone from the list and from Storage
//   clipHide   {n, hide}                     -> a clip that comes with the portal (number n) is left out, or shown again
const { onCall, HttpsError } = require("firebase-functions/v2/https");
const admin = require("firebase-admin");
const crypto = require("crypto");
const dns = require("dns").promises;
const net = require("net");
const { ownerOnly } = require("./access");

const MAX = 12 * 1024 * 1024;
const now = () => Date.now();

function privateIp(ip) {
  if (net.isIPv4(ip)) {
    const [a, b] = ip.split(".").map(Number);
    return a === 10 || a === 127 || a === 0 || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 100 && b >= 64 && b <= 127) || a >= 224;
  }
  const v = ip.toLowerCase();
  if (v.startsWith("::ffff:")) return privateIp(v.slice(7));
  return v === "::1" || v === "::" || v.startsWith("fc") || v.startsWith("fd") || v.startsWith("fe80");
}

async function safeUrl(raw) {
  let u;
  try { u = new URL(String(raw || "").trim()); } catch { throw new HttpsError("invalid-argument", "Link không đúng dạng."); }
  if (!["http:", "https:"].includes(u.protocol)) throw new HttpsError("invalid-argument", "Chỉ nhận link http:// hoặc https://");
  const host = u.hostname.replace(/^\[|\]$/g, "");
  if (/^(localhost|metadata(\.google\.internal)?)$/i.test(host) || host.endsWith(".internal")) throw new HttpsError("invalid-argument", "Link này không được phép.");
  const addrs = net.isIP(host) ? [{ address: host }] : await dns.lookup(host, { all: true }).catch(() => []);
  if (!addrs.length) throw new HttpsError("invalid-argument", "Không tìm thấy trang này.");
  if (addrs.some((a) => privateIp(a.address))) throw new HttpsError("invalid-argument", "Link này không được phép.");
  return u;
}

exports.artFetch = onCall({ memory: "512MiB", timeoutSeconds: 60 }, async (req) => {
  await ownerOnly(req);
  let url = await safeUrl(req.data?.url), r;
  for (let hop = 0; ; hop++) {  // follow redirects by hand, checking every address
    r = await fetch(url, { redirect: "manual", headers: { "User-Agent": "Mozilla/5.0 (video-factory portal)", Accept: "image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8" }, signal: AbortSignal.timeout(30000) })
      .catch((e) => { throw new HttpsError("unavailable", `Không tải được ảnh: ${e.message}`); });
    if (r.status >= 300 && r.status < 400 && r.headers.get("location") && hop < 4) { url = await safeUrl(new URL(r.headers.get("location"), url).href); continue; }
    break;
  }
  if (!r.ok) throw new HttpsError("unavailable", `Trang ảnh trả về ${r.status}.`);
  const type = (r.headers.get("content-type") || "").split(";")[0].trim();
  if (!/^image\/(jpeg|png|webp|gif|avif)$/.test(type)) throw new HttpsError("invalid-argument", `Link này không phải ảnh (${type || "không rõ loại"}). Bấm chuột phải vào ảnh → "Sao chép địa chỉ hình ảnh".`);
  const len = +(r.headers.get("content-length") || 0);
  if (len > MAX) throw new HttpsError("invalid-argument", "Ảnh lớn quá (tối đa 12 MB).");
  const buf = Buffer.from(await r.arrayBuffer());
  if (buf.length > MAX) throw new HttpsError("invalid-argument", "Ảnh lớn quá (tối đa 12 MB).");
  return { type, data: buf.toString("base64") };
});

exports.artSave = onCall({ memory: "512MiB" }, async (req) => {
  const uid = await ownerOnly(req);
  const d = req.data || {};
  const name = String(d.name || "").trim().slice(0, 60), series = String(d.series || "").trim().slice(0, 60);
  if (!name) throw new HttpsError("invalid-argument", "Đặt tên nhân vật.");
  const buf = Buffer.from(String(d.data || ""), "base64");
  const gif = buf.slice(0, 4).toString() === "GIF8", webp = buf.slice(0, 4).toString() === "RIFF" && buf.slice(8, 12).toString() === "WEBP";
  if (buf.length < 100 || buf.length > (gif ? 12 : 6) * 1024 * 1024 || !(gif || webp)) throw new HttpsError("invalid-argument", "Ảnh không hợp lệ (nhận WebP đã cắt hoặc GIF).");
  const ext = gif ? "gif" : "webp";
  let source = "";
  try { const s = new URL(String(d.source || "")); if (["http:", "https:"].includes(s.protocol)) source = s.href.slice(0, 500); } catch {}
  const id = crypto.randomBytes(6).toString("hex"), token = crypto.randomUUID();
  const bucket = admin.storage().bucket(), path = `art/${uid}/${id}.${ext}`;
  await bucket.file(path).save(buf, { contentType: `image/${ext}`, resumable: false, metadata: { cacheControl: "public, max-age=31536000", metadata: { firebaseStorageDownloadTokens: token } } });
  const url = `https://firebasestorage.googleapis.com/v0/b/${bucket.name}/o/${encodeURIComponent(path)}?alt=media&token=${token}`;
  const color = /^#[0-9a-f]{6}$/i.test(d.color || "") ? d.color : "#ff4fa3";
  await admin.database().ref(`vf/${uid}/art/${id}`).set({ name, series, source, url, color, cut: !!d.cut, path, at: now() });
  return { id, url };
});

exports.artDelete = onCall(async (req) => {
  const uid = await ownerOnly(req);
  const id = String(req.data?.id || "");
  if (!/^[0-9a-f]{12}$/.test(id)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const ref = admin.database().ref(`vf/${uid}/art/${id}`), cur = (await ref.get()).val();
  if (cur?.path) await admin.storage().bucket().file(cur.path).delete().catch(() => {});
  await ref.remove();
  return { ok: true };
});

const CLIP_MAX = 7 * 1024 * 1024;  // a call carries 10 MB at most, and the clip travels as base64
exports.clipSave = onCall({ memory: "512MiB" }, async (req) => {
  const uid = await ownerOnly(req);
  const d = req.data || {};
  const buf = Buffer.from(String(d.data || ""), "base64");
  const mp4 = buf.slice(4, 8).toString() === "ftyp", webm = buf.length > 4 && buf.readUInt32BE(0) === 0x1a45dfa3;
  if (buf.length < 1000 || !(mp4 || webm)) throw new HttpsError("invalid-argument", "Chỉ nhận video MP4 hoặc WebM.");
  if (buf.length > CLIP_MAX) throw new HttpsError("invalid-argument", "Clip lớn quá (tối đa 7 MB).");
  const count = (await admin.database().ref(`vf/${uid}/clip`).get()).numChildren();
  if (count >= 60) throw new HttpsError("resource-exhausted", "Đã có 60 clip. Xoá bớt rồi thêm.");
  const ext = mp4 ? "mp4" : "webm";
  const id = crypto.randomBytes(6).toString("hex"), token = crypto.randomUUID();
  const bucket = admin.storage().bucket(), path = `art/${uid}/clip-${id}.${ext}`;
  await bucket.file(path).save(buf, { contentType: `video/${ext}`, resumable: false, metadata: { cacheControl: "public, max-age=31536000", metadata: { firebaseStorageDownloadTokens: token } } });
  const url = `https://firebasestorage.googleapis.com/v0/b/${bucket.name}/o/${encodeURIComponent(path)}?alt=media&token=${token}`;
  await admin.database().ref(`vf/${uid}/clip/${id}`).set({ name: String(d.name || "").trim().slice(0, 80), url, path, size: buf.length, at: now() });
  return { id, url };
});

exports.clipDelete = onCall(async (req) => {
  const uid = await ownerOnly(req);
  const id = String(req.data?.id || "");
  if (!/^[0-9a-f]{12}$/.test(id)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const ref = admin.database().ref(`vf/${uid}/clip/${id}`), cur = (await ref.get()).val();
  if (cur?.path) await admin.storage().bucket().file(cur.path).delete().catch(() => {});
  await ref.remove();
  return { ok: true };
});

exports.clipHide = onCall(async (req) => {
  const uid = await ownerOnly(req);
  const n = Number(req.data?.n);
  if (!Number.isInteger(n) || n < 1 || n > 500) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const ref = admin.database().ref(`vf/${uid}/cliphide/${n}`);
  if (req.data?.hide === false) await ref.remove(); else await ref.set(true);
  return { ok: true };
});

// The theme library (the portal's "Kho hình theo theme" page), Admin tổng only. For each look of the robot check (full =
// セクシー, calm = まったり, funny = おもしろ) and each place a picture is shown (anh = the pictures on the video cards and the
// queue, loading = the loading screen, opening = the clips of the opening screen, gif = the moving pictures), the owner's
// own list is kept at vf/<uid>/media/<theme>/<slot> (a place with no list shows what comes with the portal).
//   mediaUpload {data: base64 webp/png/jpeg/gif (6 MB) or mp4/webm (7 MB)} -> {url, kind}: the file, kept in Storage
//   mediaSet    {theme, slot, items: [{src, kind, poster?, name?}]}           -> the list of that place, replaced
const THEMES = ["full", "calm", "funny"], SLOTS = ["anh", "loading", "opening", "gif", "sleep", "nhanvat", "lounge", "cutin"];
// The library (vf/<uid>/medialib/<id> = {src, kind, name, at, from: upload | link, link?}): every file the owner brought in,
// whichever place it is used in. The places only point at files of the library (or at the ones that come with the portal).
//   mediaUpload   {data: base64, name?}  -> {url, kind, id}: from the computer (image 6 MB, video 7 MB: a call carries 10 MB)
//   mediaFromLink {url, name?}           -> {url, kind, id}: fetched here from a link (image 12 MB, video 30 MB)
const LINK_IMG_MAX = 12 * 1024 * 1024, LINK_CLIP_MAX = 30 * 1024 * 1024;
function sniff(buf) {
  const head = buf.slice(0, 12);
  return head.slice(0, 4).toString() === "GIF8" ? ["gif", "image/gif", "gif"]
    : head.slice(0, 4).toString() === "RIFF" && head.slice(8, 12).toString() === "WEBP" ? ["webp", "image/webp", "img"]
    : head[0] === 0x89 && head.slice(1, 4).toString() === "PNG" ? ["png", "image/png", "img"]
    : head[0] === 0xff && head[1] === 0xd8 ? ["jpg", "image/jpeg", "img"]
    : head.slice(4, 12).toString() === "ftypavif" ? ["avif", "image/avif", "img"]
    : head.slice(4, 8).toString() === "ftyp" ? ["mp4", "video/mp4", "clip"]
    : buf.length > 4 && buf.readUInt32BE(0) === 0x1a45dfa3 ? ["webm", "video/webm", "clip"] : null;
}
// A picture with see-through parts (a character cut out of its background): PNG with an alpha channel, WebP whose header
// says so, GIF with a transparent colour. JPEG, AVIF (not read here) and clips: solid.
function hasAlpha(buf, ext) {
  try {
    if (ext === "png") return [4, 6].includes(buf[25]) || buf.includes(Buffer.from("tRNS"));
    if (ext === "webp") {
      const chunk = buf.slice(12, 16).toString();
      if (chunk === "VP8X") return (buf[20] & 0x10) !== 0;
      if (chunk === "VP8L") return ((buf[24] >> 4) & 1) === 1;   // the alpha_is_used bit of the lossless header
      return false;
    }
    if (ext === "gif") { for (let i = 13; i < Math.min(buf.length - 3, 2000); i++) if (buf[i] === 0x21 && buf[i + 1] === 0xf9) return (buf[i + 3] & 1) === 1; }
  } catch { /* unreadable: solid */ }
  return false;
}
async function keepInLibrary(uid, buf, type, extra) {
  const id = crypto.randomBytes(6).toString("hex"), token = crypto.randomUUID();
  const bucket = admin.storage().bucket(), path = `art/${uid}/media-${id}.${type[0]}`;
  await bucket.file(path).save(buf, { contentType: type[1], resumable: false, metadata: { cacheControl: "public, max-age=31536000", metadata: { firebaseStorageDownloadTokens: token } } });
  const url = `https://firebasestorage.googleapis.com/v0/b/${bucket.name}/o/${encodeURIComponent(path)}?alt=media&token=${token}`;
  const alpha = type[2] !== "clip" && hasAlpha(buf, type[0]);
  await admin.database().ref(`vf/${uid}/medialib/${id}`).set({ src: url, kind: type[2], at: now(), bytes: buf.length, alpha, ...extra });
  return { url, kind: type[2], id, alpha };
}
const fileName = (x) => String(x || "").replace(/[\u0000-\u001f]/g, " ").trim().slice(0, 80);

exports.mediaUpload = onCall({ memory: "512MiB" }, async (req) => {
  const uid = await ownerOnly(req);
  const buf = Buffer.from(String(req.data?.data || ""), "base64");
  const type = sniff(buf);
  if (!type || buf.length < 100) throw new HttpsError("invalid-argument", "Chỉ nhận ảnh WebP, PNG, JPEG, GIF, AVIF hoặc video MP4, WebM.");
  if (buf.length > (type[2] === "clip" ? CLIP_MAX : 6 * 1024 * 1024)) throw new HttpsError("invalid-argument", type[2] === "clip" ? "Video lớn quá (tối đa 7 MB khi tải từ máy; video to hơn thì đưa lên mạng rồi dùng “Từ link”)." : "Ảnh lớn quá (tối đa 6 MB).");
  return keepInLibrary(uid, buf, type, { name: fileName(req.data?.name), from: "upload" });
});

exports.mediaFromLink = onCall({ memory: "1GiB", timeoutSeconds: 120 }, async (req) => {
  const uid = await ownerOnly(req);
  let url = await safeUrl(req.data?.url), r;
  const first = url.href;
  for (let hop = 0; ; hop++) {  // follow redirects by hand, checking every address
    r = await fetch(url, { redirect: "manual", headers: { "User-Agent": "Mozilla/5.0 (video-factory portal)", Accept: "image/*,video/mp4,video/webm;q=0.9,*/*;q=0.5" }, signal: AbortSignal.timeout(90000) })
      .catch((e) => { throw new HttpsError("unavailable", `Không tải được: ${e.message}`); });
    if (r.status >= 300 && r.status < 400 && r.headers.get("location") && hop < 4) { url = await safeUrl(new URL(r.headers.get("location"), url).href); continue; }
    break;
  }
  if (!r.ok) throw new HttpsError("unavailable", `Trang đó trả về ${r.status}.`);
  const ctype = (r.headers.get("content-type") || "").split(";")[0].trim();
  if (/^text\/html/.test(ctype)) throw new HttpsError("invalid-argument", "Link này là một trang web, không phải file ảnh hay video. Bấm chuột phải (hoặc giữ tay) vào ảnh → “Sao chép địa chỉ hình ảnh”, rồi dán link đó.");
  const len = +(r.headers.get("content-length") || 0);
  if (len > LINK_CLIP_MAX) throw new HttpsError("invalid-argument", "File lớn quá (tối đa 30 MB).");
  const buf = Buffer.from(await r.arrayBuffer());
  const type = sniff(buf);
  if (!type || buf.length < 100) throw new HttpsError("invalid-argument", `Link này không phải ảnh hay video dùng được (${ctype || "không rõ loại"}). Nhận WebP, PNG, JPEG, GIF, AVIF, MP4, WebM.`);
  if (buf.length > (type[2] === "clip" ? LINK_CLIP_MAX : LINK_IMG_MAX)) throw new HttpsError("invalid-argument", type[2] === "clip" ? "Video lớn quá (tối đa 30 MB)." : "Ảnh lớn quá (tối đa 12 MB).");
  const name = fileName(req.data?.name) || fileName(decodeURIComponent(new URL(first).pathname.split("/").pop() || "")) || new URL(first).hostname;
  return keepInLibrary(uid, buf, type, { name, from: "link", link: first.slice(0, 500) });
});

exports.mediaSet = onCall(async (req) => {
  const uid = await ownerOnly(req);
  const { theme, slot } = req.data || {};
  if (!THEMES.includes(theme) || !SLOTS.includes(slot)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const bucket = admin.storage().bucket().name;
  const ok = (u) => typeof u === "string" && u.length < 600 && (/^\/static\/art\/[\w./-]+$/.test(u) || u.startsWith(`https://firebasestorage.googleapis.com/v0/b/${bucket}/o/`));
  const items = (Array.isArray(req.data?.items) ? req.data.items : []).slice(0, 300).filter((x) => x && ok(x.src) && ["img", "gif", "clip"].includes(x.kind))
    .map((x) => ({ src: x.src, kind: x.kind, ...(ok(x.poster) ? { poster: x.poster } : {}), ...(x.name ? { name: String(x.name).slice(0, 80) } : {}), ...(x.alpha ? { alpha: true } : {}) }));
  await admin.database().ref(`vf/${uid}/media/${theme}/${slot}`).set(req.data?.reset ? null : { at: now(), items });   // kept even when empty: an emptied place stays empty
  return { ok: true, count: items.length };
});

//   mediaDelete {src} -> the picture or clip is gone for good: out of every theme and place, out of the old clip list,
//                        its file deleted from Storage (the owner's own), or (one that comes with the portal) never offered again
exports.mediaDelete = onCall(async (req) => {
  const uid = await ownerOnly(req);
  const src = String(req.data?.src || "");
  const bucket = admin.storage().bucket();
  const mine = src.startsWith(`https://firebasestorage.googleapis.com/v0/b/${bucket.name}/o/`);
  if (!(mine || /^\/static\/art\/[\w./-]+$/.test(src)) || src.length > 600) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const db = admin.database(), root = db.ref(`vf/${uid}/media`);
  const places = Array.isArray(req.data?.places) ? req.data.places.filter((p) => Array.isArray(p) && THEMES.includes(p[0]) && SLOTS.includes(p[1])).slice(0, 80) : null;
  const all = {};
  if (places) {   // only where the page says it is (each place a few KB), not the whole library
    await Promise.all(places.map(async ([t, s]) => { const items = (await root.child(`${t}/${s}/items`).get()).val(); (all[t] ||= {})[s] = { items }; }));
  } else Object.assign(all, (await root.get()).val() || {});
  const up = {};
  for (const t of THEMES) for (const s of SLOTS) {
    const items = all?.[t]?.[s]?.items;
    if (Array.isArray(items) && items.some((x) => x && (x.src === src || x.poster === src))) up[`${t}/${s}/items`] = items.filter((x) => x && x.src !== src && x.poster !== src);
  }
  if (!mine) up[`_gone/${Buffer.from(src).toString("base64").replace(/[/+=]/g, "_")}`] = src;   // a built-in one: left out of every list and the picker
  if (Object.keys(up).length) await root.update(up);
  // out of the library: the entries the page names (each checked), or all of it read when it names none
  const ids = Array.isArray(req.data?.lib) ? req.data.lib.filter((i) => typeof i === "string" && /^[\w-]{1,64}$/.test(i)).slice(0, 20) : null;
  if (ids) { for (const id of ids) { const r = db.ref(`vf/${uid}/medialib/${id}`); if ((await r.child("src").get()).val() === src) await r.remove(); } }
  else { const lib = (await db.ref(`vf/${uid}/medialib`).get()).val() || {}; for (const [id, x] of Object.entries(lib)) if (x?.src === src) await db.ref(`vf/${uid}/medialib/${id}`).remove(); }
  const clips = (await db.ref(`vf/${uid}/clip`).get()).val() || {};   // a clip of the old opening-screen list
  for (const [id, c] of Object.entries(clips)) if (c?.url === src) await db.ref(`vf/${uid}/clip/${id}`).remove();
  const n = /^\/static\/art\/clip\/c(\d+)\.mp4$/.exec(src)?.[1];
  if (n) await db.ref(`vf/${uid}/cliphide/${n}`).set(true);
  if (mine) {
    const path = decodeURIComponent(src.split("/o/")[1].split("?")[0]);
    if (path.startsWith(`art/${uid}/`)) await bucket.file(path).delete().catch(() => {});
  }
  return { ok: true };
});

