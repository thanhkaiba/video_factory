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
async function yt(token, method, path, body) {
  const r = await fetch(`https://www.googleapis.com/youtube/v3/${path}`, { method, headers: { Authorization: `Bearer ${token}`, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`YouTube: ${d.error?.message || r.status}`);
  return d;
}

// words without accents, for matching a video to its pillar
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

async function ensure(token, have, title, desc) {
  if (have) return have;
  const d = await yt(token, "POST", "playlists?part=snippet,status", { snippet: { title: title.slice(0, 150), description: desc.slice(0, 4000) }, status: { privacyStatus: "public" } });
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
  const made = [];
  for (const p of pillars) { const id = await ensure(token, out.pillars[p], p, `${ch.name}: ${p}`); if (id !== out.pillars[p]) made.push(p); out.pillars[p] = id; }
  for (const [s] of SEASONS) { const id = await ensure(token, out.seasons[s], `${ch.name} · ${s}`, `Các tập của ${ch.name} đăng vào ${s.toLowerCase()}.`); if (id !== out.seasons[s]) made.push(s); out.seasons[s] = id; }
  await db().ref(`vf/${uid}/channels/${channel}/playlists`).set(out);
  // the videos already posted: filed too (the latest 40, the allowance is shared with the uploads)
  let filed = 0, failed = "";
  if (req.data?.backfill !== false) {
    try {
      const me = await yt(token, "GET", "channels?part=contentDetails&mine=true");
      const uploads = me.items?.[0]?.contentDetails?.relatedPlaylists?.uploads;
      const pl = uploads ? await yt(token, "GET", `playlistItems?part=snippet,contentDetails&maxResults=40&playlistId=${uploads}`) : { items: [] };
      for (const it of pl.items || []) {
        const vid = it.contentDetails?.videoId, title = it.snippet?.title || "", at = Date.parse(it.contentDetails?.videoPublishedAt || it.snippet?.publishedAt || "") || now();
        if (!vid) continue;
        const p = pillarOf(pillars, `${title} ${it.snippet?.description || ""}`);
        if (p && out.pillars[p]) await file(token, out.pillars[p], vid);
        await file(token, out.seasons[seasonOf(at)], vid);
        filed++;
      }
    } catch (e) { failed = String(e.message || e).slice(0, 200); }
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
    const p = pillarOf(pillarsOf(cfg).filter((x) => pls.pillars?.[x]), `${job.title || ""} ${job.topic || ""} ${job.notes || ""}`);
    if (p) await file(token, pls.pillars[p], job.youtube_id);
    const s = seasonOf(job.publish_at ? Date.parse(job.publish_at) : now());
    if (pls.seasons?.[s]) await file(token, pls.seasons[s], job.youtube_id);
    await db().ref(`vf/${uid}/hub/jobs/${id}/playlisted`).set(true);
  } catch (e) { console.warn("playlist", job.channel, String(e.message || e).slice(0, 200)); }
});

exports._pl = { pillarOf, seasonOf, pillarsOf, plain };
