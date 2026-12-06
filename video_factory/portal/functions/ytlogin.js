// A channel's YouTube sign-in, refreshed for one call to YouTube (links.js, playlists.js).
//
// When Google no longer takes the channel's refresh token (revoked, expired, the account's password changed: the token
// endpoint answers 400 {"error": "invalid_grant"}), the channel is marked once, where the portal already reads it:
//   vf/<uid>/channels/<key>/yt_expired  {at, why}
// and the call fails with failed-precondition + details {yt_expired: true, channel}: the portal then asks the owner to
// connect the channel's YouTube again. A refresh that works again (a new sign-in) takes the mark away.
const { HttpsError } = require("firebase-functions/v2/https");
const admin = require("firebase-admin");

const db = () => admin.database();
const keyOk = (k) => typeof k === "string" && /^[a-z0-9-]{1,60}$/.test(k);

// what the token endpoint says when only a new sign-in helps: invalid_grant (the refresh token is revoked or expired) and
// unauthorized_client (the token belongs to another OAuth client than the one stored with it). Both are expiries: a new
// sign-in stores a fresh token with the portal's current client. invalid_client (the client itself is wrong or deleted)
// is not: the Key & provider page is where that is fixed, and a reconnect cannot help before it is.
const DEAD = new Set(["invalid_grant", "unauthorized_client"]);
const dead = (status, d) => (status === 400 || status === 401) && DEAD.has(String(d?.error || ""));

const MSG = "Đăng nhập YouTube của kênh đã hết hạn hoặc bị thu hồi. Bấm “Kết nối lại YouTube” để kết nối lại.";
const expiredError = (key, why) => new HttpsError("failed-precondition", `${MSG}${why ? ` (Google: ${String(why).slice(0, 160)})` : ""}`, { yt_expired: true, channel: key });
const isExpired = (err) => !!err?.details?.yt_expired;

// The portal keeps its copy of the channels until hub/rev moves: a mark set or taken away moves it (only then).
const bump = (uid) => db().ref(`vf/${uid}/hub/rev`).set(Date.now());

// once per expiry: a mark already there is left as it is; a channel the server does not have is never made
async function mark(uid, key, why) {
  if (!uid || !keyOk(key)) return false;
  try {
    const ch = db().ref(`vf/${uid}/channels/${key}`);
    if ((await ch.child("yt_expired/at").get()).exists()) return false;
    if (!(await ch.child("name").get()).exists()) return false;
    await ch.child("yt_expired").set({ at: Date.now(), why: String(why || "invalid_grant").slice(0, 200) });
    await bump(uid);
    return true;
  } catch (e) { console.warn("yt_expired mark", key, String(e?.message || e).slice(0, 200)); return false; }
}
async function clear(uid, key) {
  if (!uid || !keyOk(key)) return false;
  try {
    const ref = db().ref(`vf/${uid}/channels/${key}/yt_expired`);
    if (!(await ref.get()).exists()) return false;
    await ref.remove();
    await bump(uid);
    return true;
  } catch (e) { console.warn("yt_expired clear", key, String(e?.message || e).slice(0, 200)); return false; }
}

// An access token from the channel's stored login (the JSON google-auth writes). `uid` and `key` name the channel, so a
// login Google refuses for good is marked on it.
async function access(token, uid, key) {
  let t;
  try { t = typeof token === "string" ? JSON.parse(token) : token; } catch { t = null; }
  if (!t?.refresh_token) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", body: new URLSearchParams({ client_id: t.client_id, client_secret: t.client_secret, refresh_token: t.refresh_token, grant_type: "refresh_token" }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    const why = d.error_description || d.error || String(r.status);
    if (dead(r.status, d)) { await mark(uid, key, why); throw expiredError(key, why); }
    throw new HttpsError("unavailable", `Google: ${why} (kết nối lại YouTube cho kênh nếu lỗi còn lặp lại)`);
  }
  await clear(uid, key);   // a channel marked earlier (e.g. by a machine) whose login works again
  return d.access_token;
}

module.exports = { access, mark, clear, bump, dead, expiredError, isExpired, MSG };
