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
