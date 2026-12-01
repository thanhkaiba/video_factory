// A channel's playlists, kept by the server through the YouTube API: one per content pillar (the channel's topics) and
// one per season of the year, and every video the channel posts added to its pillar's and its season's.
//
//   linkPlaylists   (owner / channel's manager)  {channel, backfill}  -> makes the playlists that are missing, turns the
//                                                 automatic filing on (vf/<uid>/channels/<key>/playlists), and files the
//                                                 videos already on the channel (the latest 40)
//   playlistOnJob   a server video is scheduled or published -> filed in its pillar's and its season's playlist
//
//   vf/<uid>/channels/<key>/playlists  {on, pillars: {<pillar>: <playlist id>}, seasons: {<season>: <playlist id>}, at}
//   vf/<uid>/hub/jobs/<id>/playlisted  true once filed
//
// YouTube's daily allowance is shared with the uploads (a playlist or an item costs 50 units, an upload 1,600): the
// backfill files at most 40 videos.
const { onCall, HttpsError } = require("firebase-functions/v2/https");
const { onValueWritten } = require("firebase-functions/v2/database");
const admin = require("firebase-admin");
const { channelOwner } = require("./access");

const db = () => admin.database();
const now = () => Date.now();
const REGION = process.env.VF_DB_REGION || "asia-southeast1";
const keyOk = (k) => typeof k === "string" && /^[a-z0-9-]{1,60}$/.test(k);
const SEASONS = [["Mùa xuân", [2, 3, 4]], ["Mùa hè", [5, 6, 7]], ["Mùa thu", [8, 9, 10]], ["Mùa đông", [11, 12, 1]]];

async function access(uid, key) {
  const v = (await db().ref(`vfs/${uid}/ai/channels/${key}/logins`).get()).val();
  let t; try { t = JSON.parse(JSON.parse(v || "{}").youtube || "null"); } catch { t = null; }
  if (!t?.refresh_token) throw new HttpsError("failed-precondition", "Kênh chưa có đăng nhập YouTube trên server. Bấm Kết nối YouTube ở trang Tổng quan của kênh.");
  const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", body: new URLSearchParams({ client_id: t.client_id, client_secret: t.client_secret, refresh_token: t.refresh_token, grant_type: "refresh_token" }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new HttpsError("unavailable", `Google: ${d.error_description || d.error || r.status}`);
  return d.access_token;
}
const QUOTA = "Hết hạn mức YouTube API của hôm nay (10.000 đơn vị/ngày, dùng chung với việc đăng video: mỗi video đăng tốn 1.600). Hạn mức đặt lại lúc 15:00 giờ Việt Nam: bấm lại sau giờ đó, các danh sách đã tạo được giữ, không tạo trùng.";
async function yt(token, method, path, body) {
  const r = await fetch(`https://www.googleapis.com/youtube/v3/${path}`, { method, headers: { Authorization: `Bearer ${token}`, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    const why = d.error?.errors?.[0]?.reason || "";
    const e = new Error(/quota|exhausted|rateLimit/i.test(`${why} ${d.error?.message || ""}`) ? QUOTA : `YouTube: ${d.error?.message || r.status}`);
    e.quota = /quota|exhausted|rateLimit/i.test(`${why} ${d.error?.message || ""}`);
    throw e;
  }
  return d;
}

// words without accents, for matching a video to its pillar
const pk = (p) => String(p).replace(/[.#$/\[\]]/g, "_").slice(0, 300);   // a pillar as a database key
const plain = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();
const words = (s) => new Set(plain(s).split(/[^a-z0-9]+/).filter((w) => w.length > 2));
function pillarOf(pillars, text) {
  const have = words(text);
  let best = "", score = 0;
  for (const p of pillars) {
    let n = 0; for (const w of words(p)) if (have.has(w)) n++;
    if (n > score) { best = p; score = n; }
  }
  return best;
}
const seasonOf = (t) => { const m = new Date(t + 7 * 3600000).getUTCMonth() + 1; return SEASONS.find(([, ms]) => ms.includes(m))[0]; };
const pillarsOf = (cfg) => (Array.isArray(cfg.topics) ? cfg.topics : String(cfg.topics || "").split(/\n|;/)).map((x) => String(x).replace(/^[-•\s]+/, "").trim()).filter(Boolean).slice(0, 8);

async function existing(token) {
  const out = {};
  let page = "";
  for (let i = 0; i < 4; i++) {
    const d = await yt(token, "GET", `playlists?part=snippet&mine=true&maxResults=50${page ? `&pageToken=${page}` : ""}`);
    for (const it of d.items || []) out[it.snippet?.title || ""] = it.id;
    page = d.nextPageToken || ""; if (!page) break;
  }
  return out;
}
async function ensure(token, have, title, desc, onTube) {
  if (have) return have;
  const t = title.slice(0, 150);
  if (onTube[t]) return onTube[t];   // made by an earlier click that stopped half way
  const d = await yt(token, "POST", "playlists?part=snippet,status", { snippet: { title: t, description: desc.slice(0, 4000) }, status: { privacyStatus: "public" } });
  onTube[t] = d.id;
  return d.id;
}
async function file(token, playlistId, videoId) {
  try { await yt(token, "POST", "playlistItems?part=snippet", { snippet: { playlistId, resourceId: { kind: "youtube#video", videoId } } }); return true; }
  catch (e) { if (/duplicate|already/i.test(e.message)) return true; throw e; }
}

exports.linkPlaylists = onCall({ timeoutSeconds: 300, memory: "256MiB" }, async (req) => {
  const { channel } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (!keyOk(channel)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const ch = (await db().ref(`vf/${uid}/channels/${channel}`).get()).val();
  if (!ch) throw new HttpsError("not-found", "Không có kênh này.");
  let cfg = {}; try { cfg = JSON.parse(ch.config || "{}"); } catch { /* empty */ }
  const pillars = pillarsOf(cfg);
  if (!pillars.length) throw new HttpsError("failed-precondition", "Kênh chưa có “Các tuyến chủ đề” (trụ cột) trong Thiết lập kênh: điền trước rồi bấm lại.");
  const token = await access(uid, channel);
  const cur = (await db().ref(`vf/${uid}/channels/${channel}/playlists`).get()).val() || {};
  const out = { on: true, pillars: { ...(cur.pillars || {}) }, seasons: { ...(cur.seasons || {}) }, at: now() };
  const made = [], ref = db().ref(`vf/${uid}/channels/${channel}/playlists`);
  try {
    const onTube = await existing(token);
    // each playlist kept as soon as it exists: a stop half way (the daily allowance) loses nothing and makes nothing twice
    await ref.set(out);   // turned on: each pillar gets its playlist when its first video is filed (none made empty)
    void onTube;
  } catch (e) {
    await ref.set(out);
    throw new HttpsError(e.quota ? "resource-exhausted" : "unavailable", `${e.message}${made.length ? ` (Lần này đã tạo được ${made.length} danh sách.)` : ""}`);
  }
  await ref.set(out);
  // the videos already posted: filed too (the latest 40, the allowance is shared with the uploads)
  let filed = 0, failed = "";
  if (req.data?.backfill !== false) {
    try {
      const onTube2 = await existing(token);
      const me = await yt(token, "GET", "channels?part=contentDetails&mine=true");
      const uploads = me.items?.[0]?.contentDetails?.relatedPlaylists?.uploads;
      const pl = uploads ? await yt(token, "GET", `playlistItems?part=snippet,contentDetails&maxResults=40&playlistId=${uploads}`) : { items: [] };
      for (const it of pl.items || []) {
        const vid = it.contentDetails?.videoId, title = it.snippet?.title || "", at = Date.parse(it.contentDetails?.videoPublishedAt || it.snippet?.publishedAt || "") || now();
        if (!vid) continue;
        const p = pillarOf(pillars, `${title} ${it.snippet?.description || ""}`);
        if (!p) continue;
        out.pillars[pk(p)] = await ensure(token, out.pillars[pk(p)], p, `${ch.name}: ${p}`, onTube2);
        await ref.set(out);
        await file(token, out.pillars[pk(p)], vid);
        void at;
        filed++;
      }
    } catch (e) { failed = String(e.message || e).slice(0, 300); }
  }
  return { made, filed, pillars: Object.keys(out.pillars), failed };
});

// a server video that goes out (scheduled or published) is filed once
exports.playlistOnJob = onValueWritten({ ref: "/vf/{uid}/hub/jobs/{id}/status", region: REGION, memory: "256MiB", timeoutSeconds: 60, maxInstances: 2 }, async (event) => {
  const st = event.data.after.val();
  if (!["scheduled", "published"].includes(st)) return;
  const { uid, id } = event.params;
  const job = (await db().ref(`vf/${uid}/hub/jobs/${id}`).get()).val();
  if (!job?.youtube_id || job.playlisted || !keyOk(job.channel)) return;
  const pls = (await db().ref(`vf/${uid}/channels/${job.channel}/playlists`).get()).val();
  if (!pls?.on) return;
  let cfg = {}; try { cfg = JSON.parse((await db().ref(`vf/${uid}/channels/${job.channel}/config`).get()).val() || "{}"); } catch { /* empty */ }
  try {
    const token = await access(uid, job.channel);
    const pls_ = pillarsOf(cfg);
    // the director chose the pillar when it wrote the video; the words of the title only for a video made before that
    const p = (job.pillar && (pls_.find((x) => x === job.pillar) || pls_.find((x) => plain(x) === plain(job.pillar)))) || pillarOf(pls_, `${job.title || ""} ${job.topic || ""} ${job.notes || ""}`);
    if (p) {   // the pillar's playlist, made now if this is its first video
      if (!pls.pillars?.[pk(p)]) {
        const name = (await db().ref(`vf/${uid}/channels/${job.channel}/name`).get()).val() || "";
        const id = await ensure(token, "", p, `${name}: ${p}`, await existing(token));
        await db().ref(`vf/${uid}/channels/${job.channel}/playlists/pillars/${pk(p)}`).set(id);
        pls.pillars = { ...(pls.pillars || {}), [pk(p)]: id };
      }
      await file(token, pls.pillars[pk(p)], job.youtube_id);
    }
    await db().ref(`vf/${uid}/hub/jobs/${id}/playlisted`).set(true);
  } catch (e) { console.warn("playlist", job.channel, String(e.message || e).slice(0, 200)); }
});

exports._pl = { pillarOf, seasonOf, pillarsOf, plain };

// The playlists the server made that are of no use: the season ones (no longer made) and a second copy of the same
// title, and only when empty. The owner only; returns what was deleted.
exports.linkPlaylistsTidy = onCall({ timeoutSeconds: 120, memory: "256MiB" }, async (req) => {
  const { channel } = req.data || {};
  const uid = await channelOwner(req, String(channel || "").replace(/[.#$/\[\]]/g, "") || "-");
  if (req.auth.uid !== uid) throw new HttpsError("permission-denied", "Chỉ Admin tổng dọn được danh sách phát.");
  if (!keyOk(channel)) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const token = await access(uid, channel);
  const ref = db().ref(`vf/${uid}/channels/${channel}/playlists`);
  const mine = (await ref.get()).val() || {};
  const keep = new Set(Object.values(mine.pillars || {}));
  const seasons = new Set(Object.values(mine.seasons || {}));
  const all = [];
  let page = "";
  for (let i = 0; i < 4; i++) {
    const d = await yt(token, "GET", `playlists?part=snippet,contentDetails&mine=true&maxResults=50${page ? `&pageToken=${page}` : ""}`);
    all.push(...(d.items || []));
    page = d.nextPageToken || ""; if (!page) break;
  }
  const byTitle = {};
  for (const p of all) (byTitle[p.snippet?.title || ""] ||= []).push(p);
  const gone = [];
  try {
    for (const p of all) {
      if (+(p.contentDetails?.itemCount || 0) > 0) continue;   // never one with videos in it
      const twins = byTitle[p.snippet?.title || ""] || [];
      const dup = twins.length > 1 && !keep.has(p.id) && twins.some((x) => x.id !== p.id && (keep.has(x.id) || twins.indexOf(x) < twins.indexOf(p)));
      const seasonTitle = SEASONS.some(([n]) => (p.snippet?.title || "").endsWith(` · ${n}`));   // made by an earlier click and not recorded
      if (!(seasons.has(p.id) || seasonTitle || dup)) continue;
      await yt(token, "DELETE", `playlists?id=${p.id}`).catch((e) => { if (!/did not return|Unexpected end/i.test(e.message)) throw e; });
      gone.push(p.snippet?.title || p.id);
    }
  } catch (e) {
    throw new HttpsError(e.quota ? "resource-exhausted" : "unavailable", `${e.message}${gone.length ? ` (Đã xoá ${gone.length}: ${gone.join(", ")})` : ""}`);
  }
  await ref.update({ seasons: null });
  return { gone };
});
