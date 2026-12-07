// News pushed to the owner's phone or computer, even with the portal closed (standard Web Push, our own VAPID keys).
//
//   pushKey     (owner / member, signed in)  -> {key}: the public key a browser subscribes with
//   pushTest    (owner / member)             -> a test notification to this person's own devices
//   pushOnJob       a video's status changed -> "chờ bạn duyệt", "đã đăng", "bị lỗi" to the owner and the channel's managers
//   pushOnMachine   a machine paused itself  -> to the owner
//   pushOnNotice    the owner posted a warning (hub/notices) -> the owner and the managers of its channels, kept on screen
//   pushWatch       every 5 minutes          -> a machine that fell silent (once per outage), runs hot, or is short of disk
//
// Data:
//   vfpush/vapid                      {publicKey, privateKey, at}   made here at first use; no rule lets a client read it
//   vfpush/sent/<uid>/<job id>        {s, e, at}   the last status pushed for a video, and the event that caused it
//   vfpush/n/<uid>/<notice id>        {e, at}   a posted warning was pushed (once)
//   vfpush/m/<uid>/<worker id>        {alert: {t, e, at}, off, hot, disk, key: {t, at}}   what was already said about a machine
//   vfsub/<owner uid>/<who>/<device>  {endpoint, p256dh, auth, at, ua}   written by the browser itself (database.rules.json);
//                                     who = "owner" or a member's email key, device = first 32 hex of sha256(endpoint)
//
// The database lives in asia-southeast1 and a database trigger must run where its database is; the two callables
// stay in the default region with the rest, where the portal page already calls them.
const { onCall, HttpsError } = require("firebase-functions/v2/https");
const { onValueWritten } = require("firebase-functions/v2/database");
const { onSchedule } = require("firebase-functions/v2/scheduler");
const admin = require("firebase-admin");
const { actingOwner, emailKey } = require("./access");

const REGION = process.env.VF_DB_REGION || "asia-southeast1";  // where the Realtime Database is (the local emulator's is us-central1)
const SMALL = { memory: "256MiB", timeoutSeconds: 30, maxInstances: 2 };
const db = () => admin.database();
const now = () => Date.now();

const REVIEW = ["script_review", "refs", "review"], DONE = ["published", "scheduled", "done"];
const OFF_MS = 10 * 60000;       // silent this long = off (heavy work can hold a heartbeat back a few minutes) (a heartbeat comes every 30 s; the portal page says "offline" after 5 minutes too)
const OFF_NEWS_MS = 20 * 60000;  // an outage older than this is no longer news (the first run after deploy, a long stop of the schedule)
const HOT_AGAIN_MS = 3 * 3600000, DISK_AGAIN_MS = 24 * 3600000, ALERT_AGAIN_MS = 6 * 3600000, SAME_STATUS_MS = 60000;
// only the browsers' own push services are ever called: an address stored by a client is not trusted to be one
const PUSH_HOST = /(^|\.)(fcm\.googleapis\.com|push\.services\.mozilla\.com|notify\.windows\.com|push\.apple\.com)$/;

// ---------------------------------------------------------------- pure parts (tested in push.test.js)
const cut = (s, n) => { s = String(s || "").replace(/\s+/g, " ").trim(); return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s; };
const hubLink = (...parts) => "#/" + ["hub", ...parts].map(encodeURIComponent).join("/");  // as hub.js builds them

function endpointOk(u) {
  try { const x = new URL(String(u)); return x.protocol === "https:" && PUSH_HOST.test(x.hostname); } catch { return false; }
}

// Is this change of status worth a notification? Only a move INTO a state the owner waits for.
// A record that appears already finished (a machine listing its old videos) is not news; one that appears waiting for review is.
function jobNews(before, after) {
  if (!after || before === after) return "";
  if (REVIEW.includes(after)) return "review";
  if (before == null) return "";
  return DONE.includes(after) ? "done" : after === "error" ? "error" : "";
}

function jobMessage(id, job, channelName) {
  const s = job.status, name = cut(job.title || job.topic || "", 90), ch = cut(channelName || "", 60);
  const what = [name ? `“${name}”` : "Video chưa có tên", ch ? `kênh ${ch}` : ""].filter(Boolean).join(" · ");
  const base = { tag: `job-${id}`, at: now() };
  if (REVIEW.includes(s)) return { ...base, title: s === "script_review" ? "Kịch bản chờ bạn duyệt" : s === "refs" ? "Video chờ bạn chọn ảnh tham khảo" : "Video chờ bạn duyệt", body: what, url: hubLink("queue") + "?f=review" };
  if (s === "error") return { ...base, title: "Video bị lỗi", body: what + (job.error ? ` — ${cut(job.error, 160)}` : ""), url: hubLink("queue") + "?f=bad" };
  return { ...base, title: s === "scheduled" ? "Video đã hẹn giờ đăng" : s === "done" ? "Video đã xong" : "Video đã đăng", body: what, url: job.channel ? hubLink("c", job.channel, "videos") : hubLink("queue") };
}

const clock = (t) => new Date(t).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Ho_Chi_Minh" });

// What the 5-minute look finds for one machine: [{key, mark, msg}], given its heartbeat and what was already said.
// `mark` is what to remember (merged into vfpush/m/<uid>/<id>) so that the same trouble is said once.
function machineNews(id, name, info, marks, t = now()) {
  const out = [], i = info || {}, m = i.m || {}, k = marks || {}, n = cut(name || id, 60), url = hubLink("m", id);
  if (!i.at) return out;  // never connected: nothing to miss
  const silent = t - i.at;
  // its last word was "updating": the silence is the app restarting into the new build, not a machine gone (said
  // only if it stays away past 20 minutes)
  const updating = !!(i.update && i.update.step && !i.update.error) && silent < 20 * 60000;
  if (silent > OFF_MS) {
    if (k.off !== i.at && !updating) out.push({ key: "off", mark: { off: i.at }, msg: silent < OFF_NEWS_MS ? { title: `Máy ${n} mất kết nối`, body: `Không còn tín hiệu từ ${clock(i.at)} — máy tắt hoặc mất mạng.`, tag: `m-${id}-off`, url, at: t } : null });
    return out;  // a machine that is off says nothing else
  }
  const hot = [...(m.gpus || []).filter((g) => g && g.temp >= 85).map((g) => `GPU ${g.temp}°C`), ...(m.cpu_temp >= 90 ? [`CPU ${m.cpu_temp}°C`] : [])];
  if (hot.length && t - (k.hot || 0) > HOT_AGAIN_MS) out.push({ key: "hot", mark: { hot: t }, msg: { title: `Máy ${n} đang nóng`, body: hot.join(" · "), tag: `m-${id}-hot`, url, at: t } });
  if (typeof m.disk_free_gb === "number" && m.disk_free_gb < 20 && t - (k.disk || 0) > DISK_AGAIN_MS) out.push({ key: "disk", mark: { disk: t }, msg: { title: `Máy ${n} sắp đầy ổ đĩa`, body: `Chỉ còn ${m.disk_free_gb} GB trống.`, tag: `m-${id}-disk`, url, at: t } });
  const re = String(i.round_error || "");
  if (re && /Key|Đăng nhập/.test(re) && (k.key?.t !== re.slice(0, 80) || t - (k.key?.at || 0) > DISK_AGAIN_MS)) out.push({ key: "key", mark: { key: { t: re.slice(0, 80), at: t } }, msg: { title: `Máy ${n} không lấy được key / đăng nhập`, body: cut(re, 200), tag: `m-${id}-key`, url, at: t } });
  return out;
}

// Whose devices: the owner's, and (for a channel's news) those of the members who manage that channel and are still members.
function pickTargets(subs, managers, members, ownerOnly) {
  const out = [];
  for (const [who, devs] of Object.entries(subs || {})) {
    if (who !== "owner" && (ownerOnly || !managers?.[who] || !members?.[who])) continue;
    for (const [dev, s] of Object.entries(devs || {})) if (s && endpointOk(s.endpoint) && s.p256dh && s.auth) out.push({ who, dev, sub: { endpoint: s.endpoint, keys: { p256dh: String(s.p256dh), auth: String(s.auth) } } });
  }
  return out.slice(0, 40);
}

// ---------------------------------------------------------------- keys and sending
let keys = null;
async function vapid() {
  if (keys) return keys;
  const ref = db().ref("vfpush/vapid");
  let v = (await ref.get()).val();
  if (!v?.publicKey || !v?.privateKey) {
    const fresh = require("web-push").generateVAPIDKeys();
    // two first uses at the same moment must end with the same pair: the one that lands first stays
    v = (await ref.transaction((cur) => (cur?.publicKey && cur?.privateKey ? undefined : { ...fresh, at: now() }))).snapshot.val();
  }
  return (keys = v);
}

async function send(uid, targets, msg, ttl = 86400) {
  if (!targets.length) return { sent: 0, gone: 0, failed: 0 };
  const v = await vapid(), webpush = require("web-push");
  const details = { subject: `https://${process.env.GCLOUD_PROJECT || "video-factory"}.web.app`, publicKey: v.publicKey, privateKey: v.privateKey };
  const body = JSON.stringify({ ...msg, title: cut(msg.title, 80), body: cut(msg.body, 300) });
  const res = { sent: 0, gone: 0, failed: 0 };
  await Promise.all(targets.map(async (t) => {
    try { await webpush.sendNotification(t.sub, body, { vapidDetails: details, TTL: ttl, urgency: "high", timeout: 10000 }); res.sent++; }
    catch (err) {
      if (err?.statusCode === 404 || err?.statusCode === 410) {  // the browser dropped this subscription: forget it
        res.gone++;
        await db().ref(`vfsub/${uid}/${t.who}/${t.dev}`).remove().catch(() => {});
      } else { res.failed++; console.warn("push failed", err?.statusCode || err?.message); }
    }
  }));
  return res;
}

// Remember that this event was said, or learn that it already was (an event can be delivered twice).
// Also quiet: the very same status again within a minute (a record written back and forth).
async function firstTime(ref, eventId, same, quietMs) {
  const r = await ref.transaction((cur) => {
    if (cur && (cur.e === eventId || (same(cur) && now() - (cur.at || 0) < quietMs))) return;
    return { ...(cur || {}), e: eventId, at: now(), ...same.mark };
  });
  return r.committed;
}

// ---------------------------------------------------------------- a video's status
exports.pushOnJob = onValueWritten({ ref: "/vf/{uid}/hub/jobs/{id}/status", region: REGION, ...SMALL }, async (event) => {
  const { uid, id } = event.params, before = event.data.before.val(), after = event.data.after.val();
  if (after == null) return db().ref(`vfpush/sent/${uid}/${id}`).remove();  // the video is gone: so is its marker
  if (!jobNews(before, after)) return;
  const subs = (await db().ref(`vfsub/${uid}`).get()).val();
  if (!subs) return;  // nobody asked for push: nothing more is read
  const job = (await db().ref(`vf/${uid}/hub/jobs/${id}`).get()).val();
  if (!job || job.status !== after || job.hidden || job.moved || (job.kind === "crawl" && after !== "error")) return;
  const key = /^[\w-]{1,80}$/.test(String(job.channel || "")) ? job.channel : "";
  const chan = key ? (await db().ref(`vf/${uid}/channels/${key}`).get()).val() || {} : {};
  const members = Object.keys(subs).some((w) => w !== "owner") ? (await db().ref(`vfm/${uid}`).get()).val() || {} : {};
  const targets = pickTargets(subs, chan.managers, members, false);
  if (!targets.length) return;
  const same = Object.assign((cur) => cur.s === after, { mark: { s: after } });
  if (!(await firstTime(db().ref(`vfpush/sent/${uid}/${id}`), event.id, same, SAME_STATUS_MS))) return;
  const r = await send(uid, targets, jobMessage(id, job, chan.name));
  console.log(`job ${id} -> ${after}:`, JSON.stringify(r));
});

// ---------------------------------------------------------------- a machine that paused itself (out of AI credit, refused by the server…)
exports.pushOnMachine = onValueWritten({ ref: "/vf/{uid}/workers/{worker}/info/alert", region: REGION, ...SMALL }, async (event) => {
  const { uid, worker } = event.params, before = String(event.data.before.val() || ""), after = String(event.data.after.val() || "");
  if (!after || after === before) return;
  const subs = (await db().ref(`vfsub/${uid}/owner`).get()).val();  // machines are the owner's alone
  if (!subs) return;
  const reg = (await db().ref(`vfk/${uid}/${worker}`).get()).val();
  if (!reg || reg.revoked) return;
  const text = after.slice(0, 80), same = Object.assign((cur) => cur.t === text, { mark: { t: text } });
  if (!(await firstTime(db().ref(`vfpush/m/${uid}/${worker}/alert`), event.id, same, ALERT_AGAIN_MS))) return;
  const r = await send(uid, pickTargets({ owner: subs }, null, null, true), { title: `Máy ${cut(reg.name || worker, 60)} tạm dừng`, body: cut(after, 240), tag: `m-${worker}-alert`, url: hubLink("m", worker), at: now() }, 6 * 3600);
  console.log(`machine ${worker} paused:`, JSON.stringify(r));
});

// ---------------------------------------------------------------- a warning the owner posted (hub/notices/<id>)
// {title, body, channels: {key: true}, link}: to the owner and the managers of those channels (no channels: every
// member). It stays on their screen until tapped (sticky) and shows even with the admin pages open (force).
function noticeMessage(id, n) {
  const link = String(n.link || ""), url = /^#\/hub(\/[\w%,.-]*)*(\?[\w=&%-]*)?$/.test(link) ? link : hubLink();
  return { title: cut(`⚠ ${n.title}`, 80), body: cut(n.body || "", 300), tag: `notice-${id}`, url, at: now(), force: true, sticky: true };
}
exports.pushOnNotice = onValueWritten({ ref: "/vf/{uid}/hub/notices/{id}", region: REGION, ...SMALL }, async (event) => {
  const { uid, id } = event.params, before = event.data.before.val(), n = event.data.after.val();
  if (n == null) return db().ref(`vfpush/n/${uid}/${id}`).remove();  // taken down: so is its marker
  if (before != null || typeof n !== "object" || !n.title) return;   // said once, when it is posted; an edit is not news
  const subs = (await db().ref(`vfsub/${uid}`).get()).val();
  if (!subs) return;
  let managers = null, members = null;
  if (Object.keys(subs).some((w) => w !== "owner")) {
    members = (await db().ref(`vfm/${uid}`).get()).val() || {};
    const keys = Object.keys(n.channels || {}).filter((k) => /^[\w-]{1,80}$/.test(k)).slice(0, 20);
    if (!keys.length) managers = members;
    else {
      managers = {};
      for (const k of keys) Object.assign(managers, (await db().ref(`vf/${uid}/channels/${k}/managers`).get()).val() || {});
    }
  }
  const targets = pickTargets(subs, managers, members, false);
  if (!targets.length) return;
  const once = Object.assign(() => true, { mark: {} });
  if (!(await firstTime(db().ref(`vfpush/n/${uid}/${id}`), event.id, once, 365 * 86400000))) return;
  const r = await send(uid, targets, noticeMessage(id, n), 3 * 86400);
  console.log(`notice ${id}:`, JSON.stringify(r));
});

// ---------------------------------------------------------------- machines that fell silent, run hot, are short of disk
// A machine that is off writes nothing, so nothing can trigger on it: this looks every 5 minutes instead.
// Only owners with a device subscribed are looked at; a quiet round reads a few small records and writes nothing.
async function watchAll() {
  const subs = (await db().ref("vfsub").get()).val() || {};
  let said = 0;
  for (const [uid, people] of Object.entries(subs)) {
    if (!people?.owner) continue;
    const [regSnap, markSnap] = await Promise.all([db().ref(`vfk/${uid}`).get(), db().ref(`vfpush/m/${uid}`).get()]);
    const reg = regSnap.val() || {}, marks = markSnap.val() || {}, targets = pickTargets({ owner: people.owner }, null, null, true);
    for (const [id, r] of Object.entries(reg)) {
      if (!r || r.revoked) continue;
      const info = (await db().ref(`vf/${uid}/workers/${id}/info`).get()).val();
      for (const news of machineNews(id, r.name || info?.name, info, marks[id])) {
        await db().ref(`vfpush/m/${uid}/${id}`).update(news.mark);  // remembered first: better one notice missed than the same one every 5 minutes
        if (news.msg) { await send(uid, targets, news.msg, 3600); said++; }
      }
    }
  }
  return said;
}
exports.pushWatch = onSchedule({ schedule: "every 5 minutes", region: REGION, memory: "256MiB", timeoutSeconds: 60, maxInstances: 1, retryCount: 0 }, async () => {
  const said = await watchAll();
  if (said) console.log(`machines: ${said} notice(s) sent`);
});

// ---------------------------------------------------------------- from the portal page
exports.pushKey = onCall(SMALL, async (req) => {
  await actingOwner(req);
  return { key: (await vapid()).publicKey };
});

exports.pushTest = onCall(SMALL, async (req) => {
  const uid = await actingOwner(req);
  const who = req.auth.uid === uid ? "owner" : emailKey(req.auth.token.email);
  const mine = (await db().ref(`vfsub/${uid}/${who}`).get()).val();
  const targets = pickTargets({ owner: mine }, null, null, true).map((t) => ({ ...t, who }));
  if (!targets.length) throw new HttpsError("failed-precondition", "Chưa có thiết bị nào của bạn bật thông báo đẩy.");
  const r = await send(uid, targets, { title: "Video Factory báo thử", body: "Thông báo đẩy đang hoạt động trên thiết bị này. Có video chờ duyệt là báo ngay nhé, đạo diễn.", tag: "vf-test", url: hubLink(), force: true, at: now() }, 600);
  if (!r.sent) throw new HttpsError("unavailable", r.gone ? "Đăng ký thông báo trên thiết bị này đã hết hạn. Tắt rồi bật lại thông báo đẩy." : "Dịch vụ thông báo của trình duyệt chưa nhận. Thử lại sau ít phút.");
  return r;
});

exports._test = { jobNews, jobMessage, noticeMessage, machineNews, pickTargets, endpointOk, hubLink, cut, firstTime, send, vapid, watchAll };
