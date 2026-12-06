// Connecting a channel's YouTube / Facebook from the portal, and reading its avatar and stats.
//
//   linkStart     (owner / channel's manager)            -> the Google / Facebook sign-in address for one channel
//   linkCallback  (the browser)      -> where Google / Facebook send the sign-in back; the token goes to the vault
//   linkStats     (owner / channel's manager)            -> the channel's avatar, subscribers / followers, views, videos, read now
//   linkRemove    (owner / channel's manager)            -> forget the channel's YouTube or Facebook sign-in
//
// The tokens and the app secrets never reach the portal page: they are read and written here, in the vault
//   vfs/<uid>/ai/settings  {data: "<json>"} (+ vfs/<uid>/ai/set/<name> {v} typed on the portal)
//   vfs/<uid>/ai/channels/<key>  {logins: "<json {youtube: '<google authorized-user json>', facebook: {...}}>"}
// in the same shape the machines use, so a worker reads them exactly as before.
// A YouTube login Google no longer takes is marked on the channel (vf/<uid>/channels/<key>/yt_expired, see ytlogin.js);
// a new sign-in (linkCallback) or unlinking takes the mark away.
const { onCall, onRequest, HttpsError } = require("firebase-functions/v2/https");
const admin = require("firebase-admin");
const crypto = require("crypto");

const YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/youtube.force-ssl"];
const FB_VERSION = "v27.0";
const FB_SCOPES = ["pages_show_list", "pages_read_engagement", "pages_manage_posts", "pages_read_user_content", "pages_manage_engagement", "business_management", "ads_management", "ads_read"];
const db = () => admin.database();
const now = () => Date.now();
const callbackUrl = () => `https://us-central1-${process.env.GCLOUD_PROJECT}.cloudfunctions.net/linkCallback`;

const { channelOwner } = require("./access");  // the owner, or a member who manages the channel
const ytlogin = require("./ytlogin");          // refreshing a channel's YouTube login, and marking one that expired
const keyOk = (k) => typeof k === "string" && /^[a-z0-9-]{1,60}$/.test(k);

// A value of the vault's AI shelf: the portal's own entry wins over the machines' copy ("" = removed there).
async function secret(uid, name) {
  const set = (await db().ref(`vfs/${uid}/ai/set/${name}`).get()).val();
  if (set && typeof set === "object" && "v" in set) return String(set.v || "");
  const s = (await db().ref(`vfs/${uid}/ai/settings/data`).get()).val();
  try { return String(JSON.parse(s || "{}")[name] || ""); } catch { return ""; }
}
async function logins(uid, key) {
  const v = (await db().ref(`vfs/${uid}/ai/channels/${key}/logins`).get()).val();
  try { return JSON.parse(v || "{}") || {}; } catch { return {}; }
}
async function saveLogins(uid, key, data) {
  const has = !!(data.youtube || data.facebook);
  await db().ref(`vfs/${uid}/ai/channels/${key}`).set(has ? { logins: JSON.stringify(data) } : null);
  // machines take the channel's copy again (with the new sign-in) when the channel and the revision change
  await db().ref(`vf/${uid}/channels/${key}`).update({ has_logins: has, at: now() });
  await db().ref(`vf/${uid}/hub/rev`).set(now());
}
async function googleClient(uid) {
  // the portal's own Web client (machines keep their Desktop client in youtube_client_secret)
  const raw = (await secret(uid, "youtube_web_client")) || (await secret(uid, "youtube_client_secret"));
  if (!raw) throw new Error("Chưa có OAuth client loại Web application của Google. Dán file JSON của nó ở trang Key & provider → YouTube.");
  let c;
  try { c = JSON.parse(raw); } catch { throw new Error("client_secret.json không phải JSON hợp lệ."); }
  const web = c.web;
  if (!web) throw new Error(`Chưa có OAuth client loại Web application (file đang có là loại "${Object.keys(c)[0] || "?"}", dành cho các máy). Tạo thêm một client loại Web application với Authorized redirect URI ${callbackUrl()}, rồi dán file JSON của nó vào ô "OAuth client Web" ở trang Key & provider → YouTube.`);
  return web;
}
async function fbApp(uid) {
  const id = await secret(uid, "fb_app_id"), sec = await secret(uid, "fb_app_secret");
  if (!id || !sec) throw new Error("Chưa có Facebook App ID / App Secret. Nhập ở trang Key & provider.");
  return { id, secret: sec };
}
async function fb(path, params) {
  const r = await fetch(`https://graph.facebook.com/${FB_VERSION}/${path}?${new URLSearchParams(params)}`);
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.error) throw new Error(`Facebook: ${d.error?.message || r.status}`);
  return d;
}
// the channel's stored login -> an access token; a login Google refuses for good marks the channel (ytlogin.js)
const googleAccess = (token, uid, key) => ytlogin.access(token, uid, key);
async function ytChannel(access) {
  const r = await fetch("https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics,contentDetails,brandingSettings,status&mine=true", { headers: { Authorization: `Bearer ${access}` } });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`YouTube: ${d.error?.message || r.status}`);
  const c = (d.items || [])[0];
  if (!c) throw new Error("Tài khoản Google này chưa có kênh YouTube.");
  const st = c.statistics || {}, th = c.snippet?.thumbnails || {};
  // The channel's own total lags by a day or two: the videos' own counters are fresher, so the views shown are
  // the larger of the two; comments and likes only exist per video (the latest 200 are added up).
  const sum = { views: 0, comments: 0, likes: 0, n: 0 };
  try {
    const uploads = c.contentDetails?.relatedPlaylists?.uploads, get = async (u) => { const x = await fetch(u, { headers: { Authorization: `Bearer ${access}` } }); return x.ok ? x.json() : {}; };
    let page = "";
    for (let i = 0; uploads && i < 4; i++) {
      const pl = await get(`https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&maxResults=50&playlistId=${uploads}${page ? `&pageToken=${page}` : ""}`);
      if (!i) sum.last = (pl.items || []).map((x) => x.contentDetails?.videoPublishedAt).filter(Boolean).sort().pop() || "";   // the latest upload
      const ids = (pl.items || []).map((x) => x.contentDetails?.videoId).filter(Boolean);
      if (!ids.length) break;
      const vs = await get(`https://www.googleapis.com/youtube/v3/videos?part=statistics&id=${ids.join(",")}`);
      for (const v of vs.items || []) { sum.views += +v.statistics?.viewCount || 0; sum.comments += +v.statistics?.commentCount || 0; sum.likes += +v.statistics?.likeCount || 0; sum.n++; }
      page = pl.nextPageToken || ""; if (!page) break;
    }
  } catch { /* the channel's own numbers still go */ }
  // Hours watched (YouTube Analytics, a day or two behind): all time, and the last 365 days (what the Partner Programme
  // counts, 4,000 hours). Never fatal: without them the other numbers still go, with the reason kept for the page.
  const watch = {};
  try {
    const day = (t) => new Date(t).toISOString().slice(0, 10), end = day(Date.now());
    const q = async (start, metrics = "estimatedMinutesWatched") => {
      const r = await fetch(`https://youtubeanalytics.googleapis.com/v2/reports?ids=channel%3D%3DMINE&startDate=${start}&endDate=${end}&metrics=${metrics}`, { headers: { Authorization: `Bearer ${access}` } });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error?.message || `YouTube Analytics ${r.status}`);
      return (d.rows?.[0] || []).map((x) => +x || 0);
    };
    const [[all], [year], m28] = await Promise.all([q("2005-04-23"), q(day(Date.now() - 365 * 86400000)),
      q(day(Date.now() - 28 * 86400000), "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost")]);
    const [v28 = 0, min28 = 0, avd = 0, gain = 0, lost = 0] = m28;
    Object.assign(watch, { watch_h: Math.round((all || 0) / 6) / 10, watch_h365: Math.round((year || 0) / 6) / 10,
      d28: { views: v28, watch_h: Math.round(min28 / 6) / 10, avg_view_s: Math.round(avd), subs_net: gain - lost, subs_gained: gain, subs_lost: lost }, watch_err: null });
  } catch (e) { watch.watch_err = String(e.message || e).slice(0, 200); }
  return { title: c.snippet?.title || "", channel_id: c.id, ...watch, avatar: (th.medium || th.default || {}).url || "", handle: c.snippet?.customUrl || "",
    banner: c.brandingSettings?.image?.bannerExternalUrl || "",   // the channel's banner as it is on YouTube now
    // may it upload videos over 15 minutes ("allowed" once the owner verified a phone number at youtube.com/verify)
    long_uploads: c.status?.longUploadsStatus || "",
    subs: st.hiddenSubscriberCount ? null : +st.subscriberCount || 0, views: Math.max(+st.viewCount || 0, sum.views), videos: +st.videoCount || 0,
    ...(sum.n ? { comments: sum.comments, likes: sum.likes } : {}), ...(sum.last ? { last_upload: Date.parse(sum.last) || null } : {}), stats_at: now() };
}
// A channel's public face (avatar, name) from its public page, for a channel whose login is not on the server yet
async function ytPublic(channelId) {
  const r = await fetch(`https://www.youtube.com/channel/${encodeURIComponent(channelId)}`, { headers: { "Accept-Language": "vi,en;q=0.8", "User-Agent": "Mozilla/5.0" } });
  if (!r.ok) throw new Error(`YouTube: trang kênh trả về ${r.status}`);
  const html = await r.text();
  const meta = (p) => (html.match(new RegExp(`<meta property="${p}" content="([^"]+)"`)) || [])[1] || "";
  const avatar = meta("og:image").replace(/&amp;/g, "&"), title = meta("og:title").replace(/&amp;/g, "&");
  if (!avatar) throw new Error("Không đọc được ảnh đại diện từ trang kênh YouTube.");
  // the banner: the first picture of the page's "banner" block (on yt3.googleusercontent.com)
  const bm = /"banner":\{[^]{0,600}?"url":"(https:\/\/yt3\.(?:googleusercontent|ggpht)\.com\/[^"]+)"/.exec(html);
  const banner = bm ? bm[1].replace(/\\u0026/g, "&").replace(/=w\d+.*$/, "") : "";
  return { avatar, title, banner, public_at: now() };
}
async function fbPage(page) {
  const d = await fb(page.page_id, { fields: "name,picture.type(large){url},followers_count,fan_count,link", access_token: page.token });
  return { page_id: page.page_id, name: d.name || page.page_name, avatar: d.picture?.data?.url || "", followers: d.followers_count ?? null, fans: d.fan_count ?? null, link: d.link || "", stats_at: now() };
}

exports.linkStart = onCall(async (req) => {
  const uid = await channelOwner(req, String(req.data?.channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  const { channel, provider } = req.data || {};
  if (!keyOk(channel) || !["youtube", "facebook"].includes(provider)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  if (!(await db().ref(`vf/${uid}/channels/${channel}/name`).get()).exists()) throw new HttpsError("not-found", "Không có kênh này trên server.");
  const state = crypto.randomBytes(24).toString("base64url");
  try {
    let url;
    if (provider === "youtube") {
      const c = await googleClient(uid);
      url = "https://accounts.google.com/o/oauth2/v2/auth?" + new URLSearchParams({ client_id: c.client_id, redirect_uri: callbackUrl(), response_type: "code", scope: YT_SCOPES.join(" "), access_type: "offline", prompt: "consent select_account", include_granted_scopes: "true", state });
    } else {
      const a = await fbApp(uid);
      url = `https://www.facebook.com/${FB_VERSION}/dialog/oauth?` + new URLSearchParams({ client_id: a.id, redirect_uri: callbackUrl(), state, scope: FB_SCOPES.join(","), response_type: "code" });
    }
    await db().ref(`oauth/${state}`).set({ uid, channel, provider, at: now() });  // closed to every client by the rules
    return { url, redirect: callbackUrl() };
  } catch (e) { throw new HttpsError("failed-precondition", e.message); }
});

const page = (title, body, msg) => `<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${title}</title>
<style>body{font-family:system-ui,sans-serif;max-width:560px;margin:40px auto;padding:0 16px;line-height:1.5}a.b{display:block;padding:12px;margin:8px 0;border:1px solid #ccc;border-radius:8px;text-decoration:none;color:inherit}</style></head>
<body><h2>${title}</h2>${body}<script>try{window.opener&&window.opener.postMessage(${JSON.stringify(msg || null)},"*")}catch(e){}</script></body></html>`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

exports.linkCallback = onRequest(async (req, res) => {
  const { state, code, error, page: pick } = req.query;
  const ref = db().ref(`oauth/${String(state || "").replace(/[^A-Za-z0-9_-]/g, "")}`);
  const st = state ? (await ref.get()).val() : null;
  res.set("Cache-Control", "no-store");
  if (!st || now() - st.at > 30 * 60000) return res.status(400).send(page("Phiên kết nối đã hết hạn", "<p>Đóng cửa sổ này và bấm Kết nối lại trên portal.</p>"));
  if (error) { await ref.remove(); return res.send(page("Đã huỷ kết nối", `<p>${esc(req.query.error_description || error)}</p><p>Có thể đóng cửa sổ này.</p>`, { vf: "link", ok: false })); }
  try {
    const { uid, channel } = st;
    const cur = await logins(uid, channel);
    if (st.provider === "youtube") {
      const c = await googleClient(uid);
      const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", body: new URLSearchParams({ code, client_id: c.client_id, client_secret: c.client_secret, redirect_uri: callbackUrl(), grant_type: "authorization_code" }) });
      const t = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(`Google: ${t.error_description || t.error || r.status}`);
      if (!t.refresh_token) throw new Error("Google không trả refresh token. Vào myaccount.google.com/permissions gỡ quyền của ứng dụng rồi kết nối lại.");
      const yt = await ytChannel(t.access_token);
      // the same JSON google-auth writes (Credentials.to_json): a worker refreshes and uses it as is
      cur.youtube = JSON.stringify({ token: t.access_token, refresh_token: t.refresh_token, token_uri: "https://oauth2.googleapis.com/token", client_id: c.client_id, client_secret: c.client_secret, scopes: YT_SCOPES });
      await saveLogins(uid, channel, cur);
      await db().ref(`vf/${uid}/channels/${channel}`).update({ youtube: yt, "unlinked/youtube": null, yt_expired: null });   // a new sign-in: no longer expired
      await ytlogin.bump(uid);   // the pages' copy of the channels is read again: the mark is gone, the new face is there
      await ref.remove();
      return res.send(page("Đã kết nối YouTube", `<p>Kênh <b>${esc(yt.title)}</b> đã gắn với kênh trên portal. Có thể đóng cửa sổ này.</p>`, { vf: "link", ok: true, provider: "youtube", channel }));
    }
    // Facebook: the sign-in, a long-lived token, then the Page (asked when the account has several)
    const a = await fbApp(uid);
    if (!pick) {
      const t = await fb("oauth/access_token", { client_id: a.id, client_secret: a.secret, redirect_uri: callbackUrl(), code });
      const long = await fb("oauth/access_token", { grant_type: "fb_exchange_token", client_id: a.id, client_secret: a.secret, fb_exchange_token: t.access_token });
      const pages = ((await fb("me/accounts", { fields: "id,name,access_token", limit: 100, access_token: long.access_token })).data || []).filter((p) => p.access_token);
      if (!pages.length) throw new Error("Tài khoản này không quản lý Trang nào (hoặc chưa chọn Trang ở bước cấp quyền).");
      await ref.update({ user_token: long.access_token, user_expires: Math.floor(now() / 1000) + (+long.expires_in || 60 * 86400), pages: pages.map((p) => ({ id: p.id, name: p.name, token: p.access_token })) });
      if (pages.length > 1) {
        const self = `${callbackUrl()}?state=${encodeURIComponent(state)}&page=`;
        return res.send(page("Chọn Trang Facebook cho kênh", pages.map((p) => `<a class="b" href="${self}${encodeURIComponent(p.id)}">${esc(p.name)}</a>`).join("")));
      }
    }
    const fresh = (await ref.get()).val() || {};
    const p = (fresh.pages || []).find((x) => !pick || x.id === pick);
    if (!p) throw new Error("Không tìm thấy Trang đã chọn, hãy kết nối lại.");
    cur.facebook = { page_id: p.id, page_name: p.name, token: p.token, user_token: fresh.user_token, user_expires: fresh.user_expires };
    await saveLogins(uid, channel, cur);
    const info = await fbPage(cur.facebook).catch(() => ({ page_id: p.id, name: p.name, stats_at: now() }));
    await db().ref(`vf/${uid}/channels/${channel}`).update({ facebook: p.name, fb: info, "unlinked/facebook": null });
    await ref.remove();
    return res.send(page("Đã kết nối Facebook", `<p>Trang <b>${esc(p.name)}</b> đã gắn với kênh trên portal. Có thể đóng cửa sổ này.</p>`, { vf: "link", ok: true, provider: "facebook", channel }));
  } catch (e) {
    return res.status(400).send(page("Chưa kết nối được", `<p>${esc(e.message)}</p><p>Đóng cửa sổ này và thử lại trên portal.</p>`, { vf: "link", ok: false, error: e.message }));
  }
});

// Every video on the channel's YouTube (newest first, up to 200), with its numbers: also the ones not made here
exports.linkVideos = onCall(async (req) => {
  const { channel } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (!keyOk(channel)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const access = await googleAccess(cur.youtube, uid, channel);
  const get = async (u) => { const x = await fetch(u, { headers: { Authorization: `Bearer ${access}` } }); const d = await x.json().catch(() => ({})); if (!x.ok) throw new HttpsError("unavailable", `YouTube: ${d.error?.message || x.status}`); return d; };
  const ch = await get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true");
  const uploads = ch.items?.[0]?.contentDetails?.relatedPlaylists?.uploads, out = [];
  let page = "";
  for (let i = 0; uploads && i < 4; i++) {
    const pl = await get(`https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&maxResults=50&playlistId=${uploads}${page ? `&pageToken=${page}` : ""}`);
    const ids = (pl.items || []).map((x) => x.contentDetails?.videoId).filter(Boolean);
    if (!ids.length) break;
    const vs = await get(`https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics,status,contentDetails&id=${ids.join(",")}`);
    for (const v of vs.items || []) out.push({ id: v.id, title: v.snippet?.title || "", at: v.snippet?.publishedAt || "", thumb: v.snippet?.thumbnails?.medium?.url || v.snippet?.thumbnails?.default?.url || "",
      privacy: v.status?.privacyStatus || "", publish_at: v.status?.publishAt || "", duration: v.contentDetails?.duration || "", views: +v.statistics?.viewCount || 0, likes: +v.statistics?.likeCount || 0, comments: +v.statistics?.commentCount || 0 });
    page = pl.nextPageToken || ""; if (!page) break;
  }
  // shares exist only in YouTube Analytics (a day or two behind): one report, every video of the channel
  try {
    const u = "https://youtubeanalytics.googleapis.com/v2/reports?" + new URLSearchParams({ ids: "channel==MINE", startDate: "2005-04-23", endDate: new Date().toISOString().slice(0, 10), dimensions: "video", metrics: "shares", sort: "-shares", maxResults: "200" });
    const r = await fetch(u, { headers: { Authorization: `Bearer ${access}` } }), d = await r.json().catch(() => ({}));
    if (r.ok) { const by = Object.fromEntries((d.rows || []).map((x) => [x[0], +x[1] || 0])); for (const v of out) v.shares = by[v.id] || 0; }
  } catch { /* the other numbers still go */ }
  return { videos: out };
});

// What a chart needs, for the channel or for one of its videos: each of the last 28 days (views, minutes watched,
// subscribers gained) and the countries it was watched from in the last 90 days (the ten with the most views).
// YouTube Analytics runs a day or two behind; a new or small channel may have no rows at all.
exports.linkCharts = onCall(async (req) => {
  const { channel, video } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (!keyOk(channel) || (video && !/^[A-Za-z0-9_-]{11}$/.test(String(video)))) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const access = await googleAccess(cur.youtube, uid, channel);
  const day = (t) => new Date(t).toISOString().slice(0, 10), end = day(Date.now()), DAYS = 28;
  const rep = async (params) => {
    const u = "https://youtubeanalytics.googleapis.com/v2/reports?" + new URLSearchParams({ ids: "channel==MINE", endDate: end, ...(video ? { filters: `video==${video}` } : {}), ...params });
    const r = await fetch(u, { headers: { Authorization: `Bearer ${access}` } }), d = await r.json().catch(() => ({}));
    if (!r.ok) throw new HttpsError("unavailable", `YouTube Analytics: ${d.error?.message || r.status}`);
    return d.rows || [];
  };
  const from28 = day(Date.now() - (DAYS - 1) * 86400000);
  // the days again, long videos and Shorts apart (channel only; a dimension older accounts may not have)
  const split = video ? [] : await rep({ startDate: from28, dimensions: "day,creatorContentType", metrics: "views", sort: "day" }).catch(() => []);
  const [byDay, byCountry, bySource, curve] = await Promise.all([
    rep({ startDate: from28, dimensions: "day", metrics: "views,estimatedMinutesWatched,subscribersGained,averageViewDuration", sort: "day" }),
    rep({ startDate: day(Date.now() - 89 * 86400000), dimensions: "country", metrics: "views,estimatedMinutesWatched", sort: "-views", maxResults: "10" }).catch(() => []),
    // where the views came from (search, suggested, browse, Shorts feed, outside YouTube…)
    rep({ startDate: from28, dimensions: "insightTrafficSourceType", metrics: "views", sort: "-views" }).catch(() => []),
    // one video: how many of its viewers are still watching at each point of it
    video ? rep({ startDate: "2005-04-23", dimensions: "elapsedVideoTimeRatio", metrics: "audienceWatchRatio", sort: "elapsedVideoTimeRatio" }).catch(() => []) : Promise.resolve([]),
  ]);
  const got = Object.fromEntries(byDay.map((r) => [r[0], r])), days = [];
  for (let i = DAYS - 1; i >= 0; i--) { const d = day(Date.now() - i * 86400000), r = got[d] || []; days.push({ d, views: +r[1] || 0, min: +r[2] || 0, subs: +r[3] || 0, avd: +r[4] || 0 }); }
  if (split.length) {
    const sh = {}; for (const r of split) if (String(r[1]).toUpperCase() === "SHORTS") sh[r[0]] = (sh[r[0]] || 0) + (+r[2] || 0);
    for (const d of days) { d.shorts = sh[d.d] || 0; d.long = Math.max(0, d.views - d.shorts); }
  }
  return { days, split: !!split.length, sources: bySource.map((r) => ({ s: String(r[0] || ""), views: +r[1] || 0 })), retention: curve.map((r) => [+r[0] || 0, +r[1] || 0]), countries: byCountry.map((r) => ({ c: String(r[0] || ""), views: +r[1] || 0, min: +r[2] || 0 })), at: now() };
});

// A reply from the portal, as the channel, under one comment thread (what the owner typed there)
exports.linkReply = onCall(async (req) => {
  const { channel, parent, text } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  const body = String(text || "").trim();
  if (!keyOk(channel) || !/^[A-Za-z0-9_.-]{10,80}$/.test(String(parent || "")) || !body || body.length > 1500) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const access = await googleAccess(cur.youtube, uid, channel);
  const r = await fetch("https://www.googleapis.com/youtube/v3/comments?part=snippet", { method: "POST", headers: { Authorization: `Bearer ${access}`, "Content-Type": "application/json" },
    body: JSON.stringify({ snippet: { parentId: String(parent).split(".")[0], textOriginal: body } }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new HttpsError("unavailable", `YouTube: ${d.error?.message || r.status}`);
  return { id: d.id || "" };
});

// The newest comments under any of the channel's videos (Shorts too), newest first: one call to YouTube
exports.linkComments = onCall(async (req) => {
  const { channel } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (!keyOk(channel)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const access = await googleAccess(cur.youtube, uid, channel);
  const get = async (u) => { const x = await fetch(u, { headers: { Authorization: `Bearer ${access}` } }); const d = await x.json().catch(() => ({})); if (!x.ok) throw new HttpsError("unavailable", `YouTube: ${d.error?.message || x.status}`); return d; };
  const me = (await get("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true")).items?.[0]?.id;
  if (!me) return { comments: [] };
  const r = await get(`https://www.googleapis.com/youtube/v3/commentThreads?part=snippet,replies&allThreadsRelatedToChannelId=${me}&order=time&maxResults=30&textFormat=plainText`);
  const one = (id, s) => ({ id, author: s.authorDisplayName || "", avatar: s.authorProfileImageUrl || "", own: s.authorChannelId?.value === me, text: String(s.textDisplay || "").slice(0, 600), at: s.publishedAt || "", likes: +s.likeCount || 0 });
  const list = (r.items || []).map((t) => { const s = t.snippet?.topLevelComment?.snippet || {};
    // the replies YouTube sends with the thread (the latest five), oldest first
    const thread = (t.replies?.comments || []).map((c) => one(c.id, c.snippet || {})).sort((a, b) => String(a.at).localeCompare(String(b.at)));
    const last = [s.publishedAt || "", ...thread.map((x) => x.at)].sort().pop() || "";
    return { ...one(t.id, s), video: t.snippet?.videoId || s.videoId || "", replies: +t.snippet?.totalReplyCount || 0, thread, last }; });
  list.sort((a, b) => String(b.last).localeCompare(String(a.last)));   // a thread someone just answered in comes first
  // the names of the videos they are under (also the ones this portal did not make), for the page to group them by
  const ids = [...new Set(list.map((x) => x.video).filter(Boolean))].slice(0, 50), titles = {};
  if (ids.length) {
    try { for (const v of (await get(`https://www.googleapis.com/youtube/v3/videos?part=snippet&id=${ids.join(",")}`)).items || []) titles[v.id] = v.snippet?.title || ""; } catch { /* the page falls back to its own names */ }
  }
  return { comments: list, titles };
});

// The channel's own words on YouTube: read (no `description` given) or written. Only the description and the keywords
// change; everything else in the channel's branding goes back exactly as it was read.
exports.linkChannelText = onCall(async (req) => {
  const { channel, description, keywords } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (!keyOk(channel)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const access = await googleAccess(cur.youtube, uid, channel), auth = { Authorization: `Bearer ${access}` };
  const r = await fetch("https://www.googleapis.com/youtube/v3/channels?part=brandingSettings&mine=true", { headers: auth });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new HttpsError("unavailable", `YouTube: ${d.error?.message || r.status}`);
  const c = (d.items || [])[0];
  if (!c) throw new HttpsError("not-found", "Tài khoản Google này chưa có kênh YouTube.");
  const b = c.brandingSettings?.channel || {};
  if (description === undefined) return { channel_id: c.id, description: b.description || "", keywords: b.keywords || "" };
  const text = String(description || "").trim().slice(0, 1000);
  // YouTube keeps keywords as one line, a phrase of several words in quotes
  const words = (Array.isArray(keywords) ? keywords : String(keywords || "").split(",")).map((k) => String(k).replace(/["\n]/g, " ").trim()).filter(Boolean).slice(0, 30);
  const line = words.map((k) => (/\s/.test(k) ? `"${k}"` : k)).join(" ").slice(0, 500);
  const put = await fetch("https://www.googleapis.com/youtube/v3/channels?part=brandingSettings", { method: "PUT", headers: { ...auth, "Content-Type": "application/json" },
    body: JSON.stringify({ id: c.id, brandingSettings: { ...c.brandingSettings, channel: { ...b, description: text, keywords: line } } }) });
  const out = await put.json().catch(() => ({}));
  if (!put.ok) throw new HttpsError("unavailable", `YouTube: ${out.error?.message || put.status}`);
  return { channel_id: c.id, description: out.brandingSettings?.channel?.description ?? text, keywords: out.brandingSettings?.channel?.keywords ?? line };
});

// A new banner for the channel on YouTube (YouTube lets an application set the banner, not the profile picture).
// The picture arrives as base64 JPEG or PNG, at least 2048 x 1152 and at most 6 MB: YouTube's own limits.
exports.linkChannelBanner = onCall({ timeoutSeconds: 120, memory: "512MiB" }, async (req) => {
  const { channel, image } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  const m = /^data:(image\/(?:jpeg|png));base64,([A-Za-z0-9+/=]+)$/.exec(String(image || ""));
  if (!keyOk(channel) || !m) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const raw = Buffer.from(m[2], "base64");
  if (raw.length < 10000 || raw.length > 6 * 1024 * 1024) throw new HttpsError("invalid-argument", "Ảnh bìa phải nhỏ hơn 6 MB.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const access = await googleAccess(cur.youtube, uid, channel), auth = { Authorization: `Bearer ${access}` };
  const r = await fetch("https://www.googleapis.com/youtube/v3/channels?part=brandingSettings&mine=true", { headers: auth });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new HttpsError("unavailable", `YouTube: ${d.error?.message || r.status}`);
  const c = (d.items || [])[0];
  if (!c) throw new HttpsError("not-found", "Tài khoản Google này chưa có kênh YouTube.");
  const up = await fetch("https://www.googleapis.com/upload/youtube/v3/channelBanners/insert?uploadType=media", { method: "POST", headers: { ...auth, "Content-Type": m[1] }, body: raw });
  const got = await up.json().catch(() => ({}));
  if (!up.ok || !got.url) throw new HttpsError("unavailable", `YouTube không nhận ảnh bìa: ${got.error?.message || up.status}`);
  const put = await fetch("https://www.googleapis.com/youtube/v3/channels?part=brandingSettings", { method: "PUT", headers: { ...auth, "Content-Type": "application/json" },
    body: JSON.stringify({ id: c.id, brandingSettings: { ...c.brandingSettings, image: { ...(c.brandingSettings?.image || {}), bannerExternalUrl: got.url } } }) });
  const out = await put.json().catch(() => ({}));
  if (!put.ok) throw new HttpsError("unavailable", `YouTube: ${out.error?.message || put.status}`);
  await db().ref(`vf/${uid}/channels/${channel}/youtube/banner`).set(out.brandingSettings?.image?.bannerExternalUrl || got.url).catch(() => {});   // the overview shows the new one
  return { channel_id: c.id };
});

// Videos taken off the channel's YouTube for good. The owner only (a channel's manager cannot), a few at a time, and
// each one must be on this very channel: an id from anywhere else is refused before anything is deleted.
exports.linkVideoDelete = onCall({ timeoutSeconds: 120 }, async (req) => {
  const { channel } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (req.auth.uid !== uid) throw new HttpsError("permission-denied", "Chỉ Admin tổng xoá được video trên YouTube.");
  const ids = [...new Set((Array.isArray(req.data?.ids) ? req.data.ids : []).map(String))].filter((x) => /^[\w-]{6,20}$/.test(x));
  if (!keyOk(channel) || !ids.length || ids.length > 25) throw new HttpsError("invalid-argument", "Chọn từ 1 tới 25 video.");
  const cur = await logins(uid, channel);
  if (!cur.youtube) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server.");
  const access = await googleAccess(cur.youtube, uid, channel), auth = { Authorization: `Bearer ${access}` };
  const me = await (await fetch("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", { headers: auth })).json().catch(() => ({}));
  const mine = me.items?.[0]?.id;
  if (!mine) throw new HttpsError("unavailable", "Không đọc được kênh YouTube của đăng nhập này.");
  const vs = await (await fetch(`https://www.googleapis.com/youtube/v3/videos?part=snippet&id=${ids.join(",")}`, { headers: auth })).json().catch(() => ({}));
  const own = new Set((vs.items || []).filter((v) => v.snippet?.channelId === mine).map((v) => v.id));
  const foreign = ids.filter((x) => !own.has(x));
  if (foreign.length) throw new HttpsError("failed-precondition", `${foreign.length} video không thuộc kênh này (hoặc đã bị xoá): không xoá gì cả. Tải lại danh sách rồi chọn lại.`);
  const deleted = [], failed = [];
  for (const id of ids) {
    const x = await fetch(`https://www.googleapis.com/youtube/v3/videos?id=${encodeURIComponent(id)}`, { method: "DELETE", headers: auth });
    if (x.ok || x.status === 404) deleted.push(id);
    else { const e = await x.json().catch(() => ({})); failed.push({ id, error: e.error?.message || String(x.status) }); }
  }
  await db().ref(`vf/${uid}/channels/${channel}/yt_deleted`).push({ at: now(), by: req.auth.token?.email || "", ids: deleted }).catch(() => {});
  return { deleted, failed };
});

exports.linkStats = onCall(async (req) => {
  const uid = await channelOwner(req, String(req.data?.channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  const { channel } = req.data || {};
  if (!keyOk(channel)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel), out = {}, errors = [];
  if (cur.youtube) {
    try {
      out.youtube = await ytChannel(await googleAccess(cur.youtube, uid, channel));
      // "hôm nay +N": the first reading of each day (Vietnam time) is kept; today's gain is now minus that
      const ref = db().ref(`vf/${uid}/channels/${channel}/youtube`), prev = (await ref.get()).val() || {};
      const today = new Date(Date.now() + 7 * 3600000).toISOString().slice(0, 10);
      // the base is a reading made today: the last one kept if it was taken today, else this one (an older reading
      // would count days of growth as today's - the first version did, and said +894 for a day of a few dozen)
      const dayOf = (t) => new Date((+t || 0) + 7 * 3600000).toISOString().slice(0, 10);
      const keep = prev.day0 === today && prev.day0_at;   // a base made by this rule
      const fromPrev = !keep && dayOf(prev.stats_at) === today && prev.views != null;
      const base = keep ? prev : fromPrev ? { day0_views: prev.views, day0_subs: prev.subs, day0_at: prev.stats_at } : { day0_views: out.youtube.views, day0_subs: out.youtube.subs, day0_at: now() };
      Object.assign(out.youtube, { day0: today, day0_views: base.day0_views ?? out.youtube.views, day0_subs: base.day0_subs ?? out.youtube.subs, day0_at: base.day0_at || now() });
      await ref.set(out.youtube);
    } catch (e) { errors.push(e.message); if (ytlogin.isExpired(e)) out.yt_expired = true; }   // the page asks for a new sign-in
  } else {  // no login on the server yet: at least the avatar and name, from the channel's public page
    const known = (await db().ref(`vf/${uid}/channels/${channel}/youtube`).get()).val() || {};
    if (known.channel_id && /^UC[\w-]{20,}$/.test(known.channel_id)) {
      try { const pub = await ytPublic(known.channel_id); out.youtube = { ...known, avatar: pub.avatar, title: known.title || pub.title, public_at: pub.public_at }; await db().ref(`vf/${uid}/channels/${channel}/youtube`).update({ avatar: pub.avatar, public_at: pub.public_at, ...(pub.banner ? { banner: pub.banner } : {}), ...(known.title ? {} : { title: pub.title }) }); } catch (e) { errors.push(e.message); }
    }
  }
  if (cur.facebook?.token) {
    try { out.fb = await fbPage(cur.facebook); await db().ref(`vf/${uid}/channels/${channel}`).update({ fb: out.fb, facebook: out.fb.name }); } catch (e) { errors.push(e.message); }
  }
  return { ...out, errors };
});

exports.linkRemove = onCall(async (req) => {
  const uid = await channelOwner(req, String(req.data?.channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  const { channel, provider } = req.data || {};
  if (!keyOk(channel) || !["youtube", "facebook"].includes(provider)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const cur = await logins(uid, channel);
  delete cur[provider];
  await saveLogins(uid, channel, cur);
  // machines holding this login drop it when they see this (a login the server just lacks is never dropped)
  await db().ref(`vf/${uid}/channels/${channel}`).update({ ...(provider === "youtube" ? { youtube: null, yt_expired: null } : { facebook: "", fb: null }), [`unlinked/${provider}`]: now() });
  await ytlogin.bump(uid);   // after the channel changed (saveLogins moved it before): no page keeps the old copy
  return { ok: true };
});
