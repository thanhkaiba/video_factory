// The people of a portal: each one's picture, and each sign-in with where it came from.
//
//   sessionLog  (owner / member, signed in)  {dev, hints}  -> this sign-in written down (again: "still here"), once per page
//               open and every ten minutes while it is in view. The server reads the IP and the browser line itself;
//               the page adds what only it knows (the phone's model, the screen, its time zone).
//   avatarSet   (owner for anyone; a member for itself)  {who, src | data | remove}  -> the picture beside the name
//
// Data (database.rules.json: read by the owner, written only here):
//   vfsess/<owner uid>/<who>/<session>  {at, seen, provider, email, ip, ua, os, browser, model, mobile, screen, tz, lang, app,
//                                        city, region, country, isp}
//                                       who = "owner" or a member's email key; session = the sign-in time + this device's id
//   vfav/<owner uid>/<who>              {src, at}   (read by the owner and the members too: the side bar shows it)
//
// A member signing in on a device or at a time not seen before: the owner's devices are told (Web Push, push.js).
const { onCall, HttpsError } = require("firebase-functions/v2/https");
const admin = require("firebase-admin");
const crypto = require("crypto");
const { actingOwner, emailKey } = require("./access");

const KEEP = 40;   // sessions kept per person
const cut = (s, n) => String(s ?? "").replace(/[\u0000-\u001f]/g, " ").trim().slice(0, n);
const PROVIDERS = { "google.com": "Google", password: "Email & mật khẩu", emailLink: "Link gửi qua email", phone: "Số điện thoại", "facebook.com": "Facebook", "apple.com": "Apple", "github.com": "GitHub", "microsoft.com": "Microsoft", anonymous: "Ẩn danh", custom: "Token riêng" };

// What a browser line says: the system, the browser, the device
function parseUA(ua, hints = {}) {
  let os = "", browser = "", model = cut(hints.model, 60);
  let m;
  if ((m = /Android (\d+(?:\.\d+)?)/.exec(ua))) os = `Android ${hints.platformVersion ? hints.platformVersion.split(".")[0] : m[1]}`;
  else if ((m = /(iPhone|iPad|iPod).*? OS (\d+)[_.](\d+)/.exec(ua))) { os = `${m[1] === "iPad" ? "iPadOS" : "iOS"} ${m[2]}.${m[3]}`; model ||= m[1]; }
  else if (/Windows NT 10/.test(ua)) os = hints.platformVersion ? (parseInt(hints.platformVersion, 10) >= 13 ? "Windows 11" : "Windows 10") : "Windows 10/11";
  else if ((m = /Windows NT ([\d.]+)/.exec(ua))) os = `Windows NT ${m[1]}`;
  else if (/Macintosh|Mac OS X/.test(ua)) { os = "macOS"; model ||= "Mac"; }
  else if (/CrOS/.test(ua)) os = "ChromeOS";
  else if (/Linux/.test(ua)) os = "Linux";
  if (!model && (m = /Android [\d.]+; (?:[a-z]{2}[-_][a-z]{2}; )?([^;)]+?)(?: Build|\))/i.exec(ua)) && m[1] !== "K") model = cut(m[1], 60);
  const v = (re) => (re.exec(ua) || [])[1] || "";
  if (/Zalo/i.test(ua)) browser = "Zalo (trình duyệt trong app)";
  else if (/FBAN|FBAV|FB_IAB/.test(ua)) browser = "Facebook (trình duyệt trong app)";
  else if (/Instagram/.test(ua)) browser = "Instagram (trình duyệt trong app)";
  else if (/coc_coc|CocCoc/i.test(ua)) browser = `Cốc Cốc ${v(/coc_coc_browser\/(\d+)/i)}`;
  else if (/Edg(A|iOS)?\//.test(ua)) browser = `Edge ${v(/Edg(?:A|iOS)?\/(\d+)/)}`;
  else if (/OPR\/|Opera/.test(ua)) browser = `Opera ${v(/OPR\/(\d+)/)}`;
  else if (/SamsungBrowser/.test(ua)) browser = `Samsung Internet ${v(/SamsungBrowser\/(\d+)/)}`;
  else if (/Firefox|FxiOS/.test(ua)) browser = `Firefox ${v(/(?:Firefox|FxiOS)\/(\d+)/)}`;
  else if (/CriOS/.test(ua)) browser = `Chrome ${v(/CriOS\/(\d+)/)}`;
  else if (/Chrome\//.test(ua)) browser = `Chrome ${v(/Chrome\/(\d+)/)}`;
  else if (/Safari/.test(ua)) browser = `Safari ${v(/Version\/(\d+(?:\.\d+)?)/)}`;
  return { os: os || "Không rõ", browser: browser.trim() || "Không rõ", model, mobile: hints.mobile === true || /Mobi|iPhone|Android/.test(ua) };
}

// Where an IP is (city, region, country, network): two free services, the second when the first does not answer
async function whereIs(ip) {
  if (!ip || /^(10\.|127\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|::1|fc|fd)/i.test(ip)) return {};
  const tries = [
    [`https://ipinfo.io/${encodeURIComponent(ip)}/json`, (d) => ({ city: d.city, region: d.region, country: d.country, isp: d.org })],
    [`https://ipapi.co/${encodeURIComponent(ip)}/json/`, (d) => ({ city: d.city, region: d.region, country: d.country_name, isp: d.org })],
  ];
  for (const [url, pick] of tries) {
    try {
      const c = new AbortController(), t = setTimeout(() => c.abort(), 4000);
      const r = await fetch(url, { signal: c.signal, headers: { Accept: "application/json" } }).finally(() => clearTimeout(t));
      if (!r.ok) continue;
      const d = await r.json();
      if (d.error || d.bogon) continue;
      const g = pick(d);
      return Object.fromEntries(Object.entries(g).map(([k, x]) => [k, cut(x, 80)]).filter(([, x]) => x));
    } catch { /* the next one */ }
  }
  return {};
}

exports.sessionLog = onCall({ memory: "256MiB", timeoutSeconds: 20, maxInstances: 4 }, async (req) => {
  const uid = await actingOwner(req);
  const t = req.auth.token, who = req.auth.uid === uid ? "owner" : emailKey(t.email);
  const dev = String(req.data?.dev || "");
  if (!/^[\w-]{6,32}$/.test(dev)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const h = req.data?.hints && typeof req.data.hints === "object" ? req.data.hints : {};
  const hints = { model: cut(h.model, 60), platformVersion: cut(h.platformVersion, 20), mobile: h.mobile === true, screen: cut(h.screen, 30), tz: cut(h.tz, 60), lang: cut(h.lang, 30), app: h.app === true };
  const head = req.rawRequest?.headers || {};
  const ip = cut(String(head["x-forwarded-for"] || "").split(",")[0] || req.rawRequest?.ip || "", 64);
  const ua = cut(head["user-agent"], 400);
  const at = (t.auth_time || 0) * 1000;
  const sid = `${t.auth_time || 0}-${dev}`;
  const db = admin.database(), ref = db.ref(`vfsess/${uid}/${who}/${sid}`);
  const old = (await ref.get()).val();
  const geo = old && old.ip === ip ? { city: old.city || "", region: old.region || "", country: old.country || "", isp: old.isp || "" } : await whereIs(ip);
  const rec = {
    at, seen: admin.database.ServerValue.TIMESTAMP, provider: cut(t.firebase?.sign_in_provider, 40), email: cut(t.email, 120),
    ip, ua, ...parseUA(ua, hints), screen: hints.screen, tz: hints.tz, lang: hints.lang, app: hints.app,
    city: geo.city || "", region: geo.region || "", country: geo.country || "", isp: geo.isp || "",
    ips: { ...(old?.ips || {}), [crypto.createHash("sha1").update(ip || "-").digest("hex").slice(0, 10)]: ip || "-" },
  };
  await ref.set(rec);
  // keep the latest ones: looked at only when a new sign-in was added (every read here is billed by the database)
  if (!old) {
    const all = (await db.ref(`vfsess/${uid}/${who}`).orderByChild("seen").get()).val() || {};
    const ids = Object.entries(all).sort((a, b) => (b[1]?.seen || 0) - (a[1]?.seen || 0)).map(([k]) => k);
    if (ids.length > KEEP) await db.ref(`vfsess/${uid}/${who}`).update(Object.fromEntries(ids.slice(KEEP).map((k) => [k, null])));
  }
  // a member's new sign-in: the owner hears of it
  if (!old && who !== "owner") {
    try {
      const { _test: P } = require("./push");
      const subs = (await db.ref(`vfsub/${uid}`).get()).val();
      const where = [rec.city, rec.country].filter(Boolean).join(", ");
      await P.send(uid, P.pickTargets(subs, null, null, true), {
        title: `${rec.email} vừa đăng nhập`,
        body: `${PROVIDERS[rec.provider] || rec.provider || "?"} · ${[rec.model, rec.os, rec.browser].filter(Boolean).join(" · ")}${where ? ` · ${where}` : ""} · IP ${ip || "?"}`,
        url: "#/hub/admins", tag: `signin-${who}`,
      }, 3600);
    } catch (err) { console.warn("sign-in push", err?.message); }
  }
  return { ok: true, sid };
});

// ---------------------------------------------------------------- pictures beside the names
exports.avatarSet = onCall({ memory: "256MiB" }, async (req) => {
  const uid = await actingOwner(req);
  const t = req.auth.token, me = req.auth.uid === uid ? "owner" : emailKey(t.email);
  const who = String(req.data?.who || me);
  if (who !== me && req.auth.uid !== uid) throw new HttpsError("permission-denied", "Bạn chỉ đổi được ảnh của chính mình.");
  const db = admin.database();
  if (who !== "owner" && !(await db.ref(`vfm/${uid}/${who}`).get()).exists()) throw new HttpsError("not-found", "Không có người này.");
  const ref = db.ref(`vfav/${uid}/${who}`), bucket = admin.storage().bucket();
  const old = (await ref.get()).val();
  const dropOld = async () => {   // the picture this one replaces, when it was an uploaded file
    const s = String(old?.src || "");
    if (!s.startsWith(`https://firebasestorage.googleapis.com/v0/b/${bucket.name}/o/`)) return;
    const path = decodeURIComponent(s.split("/o/")[1].split("?")[0]);
    if (path.startsWith(`art/${uid}/avatar-`)) await bucket.file(path).delete().catch(() => {});
  };
  if (req.data?.remove) { await ref.remove(); await dropOld(); return { src: "" }; }
  let src = String(req.data?.src || "");
  if (req.data?.data) {
    const buf = Buffer.from(String(req.data.data), "base64"), head = buf.slice(0, 12);
    const type = head.slice(0, 4).toString() === "GIF8" ? ["gif", "image/gif"]
      : head.slice(0, 4).toString() === "RIFF" && head.slice(8, 12).toString() === "WEBP" ? ["webp", "image/webp"]
      : head[0] === 0x89 && head.slice(1, 4).toString() === "PNG" ? ["png", "image/png"]
      : head[0] === 0xff && head[1] === 0xd8 ? ["jpg", "image/jpeg"] : null;
    if (!type || buf.length < 100) throw new HttpsError("invalid-argument", "Chỉ nhận ảnh WebP, PNG, JPEG hoặc GIF.");
    if (buf.length > 3 * 1024 * 1024) throw new HttpsError("invalid-argument", "Ảnh lớn quá (tối đa 3 MB).");
    const token = crypto.randomUUID(), path = `art/${uid}/avatar-${crypto.randomBytes(6).toString("hex")}.${type[0]}`;
    await bucket.file(path).save(buf, { contentType: type[1], resumable: false, metadata: { cacheControl: "public, max-age=31536000", metadata: { firebaseStorageDownloadTokens: token } } });
    src = `https://firebasestorage.googleapis.com/v0/b/${bucket.name}/o/${encodeURIComponent(path)}?alt=media&token=${token}`;
  } else if (!/^\/static\/art\/[\w./-]+$/.test(src) || src.length > 300) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  await ref.set({ src, at: Date.now() });
  if (old?.src !== src) await dropOld();
  return { src };
});

exports._parseUA = parseUA;
