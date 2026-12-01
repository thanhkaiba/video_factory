// What the portal costs, on the portal itself (Admin tổng only).
//
//   costNow      (owner)            -> the Realtime Database's downloads this month and today, from Cloud Monitoring
//                                     (a few minutes behind), priced at what the invoice charged per GB; plus the
//                                     last figure Google Billing sent for the whole project (vfcost/bill)
//   costTick     every hour         -> the same estimate kept in vfcost/est; a push to the owner when the month heads
//                                     past the target (once a day)
//   costBudget   Pub/Sub "billing-budget" -> the budget's own messages (Google sends them several times a day with
//                                     the month's cost so far): kept in vfcost/bill, a push when a threshold is crossed
//
// Data (read by owners only, written only here):
//   vfcost/est   {month_b, today_b, month_vnd, today_vnd, projected_vnd, target_vnd, at}
//   vfcost/bill  {cost, budget, currency, start, threshold, at}
const { onCall, HttpsError } = require("firebase-functions/v2/https");
const { onSchedule } = require("firebase-functions/v2/scheduler");
const { onMessagePublished } = require("firebase-functions/v2/pubsub");
const admin = require("firebase-admin");
const { actingOwner } = require("./access");

const db = () => admin.database();
const now = () => Date.now();
const PROJECT = process.env.GCLOUD_PROJECT || process.env.GCP_PROJECT || "video-factory-portal-4343";
// What the November 2026 invoice charged: ₫234,419 for 9.77 GiB of Realtime Database downloads.
const VND_PER_GIB = 23993;
const TARGET_VND = 20000;   // what the owner wants the database to stay under in a month
const LOCK_VND = 70000;     // past this in a month, the database is locked (Google's spend caps do not cover the Realtime Database)
const GIB = 1024 ** 3;

async function token() {
  const r = await fetch("http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token", { headers: { "Metadata-Flavor": "Google" } });
  if (!r.ok) throw new Error(`metadata ${r.status}`);
  return (await r.json()).access_token;
}

// Bytes the database sent between two times (payload, protocol and encryption: what is billed), summed over the span.
async function sentBytes(access, start, end) {
  const step = end - start > 6 * 3600000 ? 3600 : 300;
  const q = new URLSearchParams({
    filter: 'metric.type="firebasedatabase.googleapis.com/network/sent_bytes_count"',
    "interval.startTime": new Date(start).toISOString(), "interval.endTime": new Date(end).toISOString(),
    // small buckets, then only the ones that lie inside the span: one bucket as long as the whole span reached back
    // before it (a day counted part of the day before, a month part of the month before)
    "aggregation.alignmentPeriod": `${step}s`, "aggregation.perSeriesAligner": "ALIGN_SUM",
    "aggregation.crossSeriesReducer": "REDUCE_SUM",
  });
  const r = await fetch(`https://monitoring.googleapis.com/v3/projects/${PROJECT}/timeSeries?${q}`, { headers: { Authorization: `Bearer ${access}` } });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`Cloud Monitoring: ${d.error?.message || r.status}`);
  let sum = 0;
  for (const ts of d.timeSeries || []) for (const p of ts.points || []) {
    const e = Date.parse(p.interval?.endTime || "");
    if (e - step * 1000 >= start - 1000 && e <= end + 1000) sum += +(p.value?.int64Value ?? p.value?.doubleValue ?? 0);
  }
  return sum;
}

// Vietnam's day and month (UTC+7): what "today" and "this month" mean on the invoice
function spans(t = now()) {
  const vn = new Date(t + 7 * 3600000);
  const y = vn.getUTCFullYear(), m = vn.getUTCMonth(), d = vn.getUTCDate();
  const monthStart = Date.UTC(y, m, 1) - 7 * 3600000, dayStart = Date.UTC(y, m, d) - 7 * 3600000;
  const days = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
  return { monthStart, dayStart, days, elapsed: Math.max(1 / 24, (t - monthStart) / 86400000) };
}

async function estimate() {
  const t = now(), s = spans(t), access = await token();
  const [month_b, today_b, recent_b] = await Promise.all([sentBytes(access, s.monthStart, t), sentBytes(access, s.dayStart, t), sentBytes(access, t - 65 * 60000, t - 5 * 60000)]);
  const month_vnd = Math.round((month_b / GIB) * VND_PER_GIB), today_vnd = Math.round((today_b / GIB) * VND_PER_GIB);
  const per_hour_b = recent_b, left_h = Math.max(0, s.days * 24 - s.elapsed * 24);
  const day_vnd = Math.round(((per_hour_b * 24) / GIB) * VND_PER_GIB);   // at the pace of the last 6 hours
  const est = { month_b, today_b, month_vnd, today_vnd, recent_b, per_hour_b, day_vnd,
    projected_vnd: Math.round(month_vnd + ((per_hour_b * left_h) / GIB) * VND_PER_GIB), target_vnd: TARGET_VND, rate: VND_PER_GIB, at: t };
  await db().ref("vfcost/est").set(est);
  return est;
}

async function pushOwners(msg, key) {
  // once per key (a day, a threshold): told once, not every hour
  const mark = db().ref(`vfcost/said/${key}`);
  if ((await mark.get()).exists()) return;
  await mark.set(now());
  const { _test } = require("./push");
  const subs = (await db().ref("vfsub").get()).val() || {};
  for (const [uid, people] of Object.entries(subs)) {
    if (!people?.owner || (await db().ref(`vfo/${uid}`).get()).val() !== true) continue;
    await _test.send(uid, _test.pickTargets({ owner: people.owner }, null, null, true), { ...msg, url: "/#/hub", tag: "vf-cost" }, 86400).catch(() => {});
  }
}

exports.costNow = onCall({ memory: "256MiB", timeoutSeconds: 30, maxInstances: 2 }, async (req) => {
  const uid = await actingOwner(req);
  if (uid !== req.auth.uid) throw new HttpsError("permission-denied", "Chỉ Admin tổng xem được chi phí.");
  const [cur, bill] = await Promise.all([db().ref("vfcost/est").get(), db().ref("vfcost/bill").get()]);
  let est = cur.val();
  if (!est || now() - (est.at || 0) > 10 * 60000 || req.data?.fresh) {
    try { est = await estimate(); } catch (e) { if (!est) throw new HttpsError("unavailable", String(e.message || e).slice(0, 300)); est = { ...est, stale: String(e.message || e).slice(0, 200) }; }
  }
  return { est, bill: bill.val() || null };
});

// ---------------------------------------------------------------- the lock
// Past LOCK_VND of database downloads in a month, its rules are replaced by rules that let nobody read or write anything
// (the portal and the machines stop), but vflock, which the portal reads to say why. The rules in force are kept in
// vfcost/rules to be put back by costUnlock (Admin tổng), or by themselves on the first of the next month.
const LOCKED_RULES = { rules: { ".read": false, ".write": false, vflock: { ".read": "auth != null" } } };
async function lock(est) {
  const cur = await db().ref("vflock").get();
  if (cur.exists()) return false;
  const rules = await db().getRules();
  await db().ref("vfcost/rules").set({ json: rules, at: now() });
  await db().ref("vflock").set({ at: now(), month_vnd: est.month_vnd, limit: LOCK_VND, month: new Date(now() + 7 * 3600000).toISOString().slice(0, 7) });
  await db().setRules(JSON.stringify(LOCKED_RULES));
  return true;
}
async function unlock() {
  const kept = (await db().ref("vfcost/rules").get()).val();
  if (!kept?.json) throw new HttpsError("failed-precondition", "Không thấy bản luật cũ để mở lại: deploy lại luật Database từ máy (firebase deploy --only database).");
  await db().setRules(kept.json);
  await db().ref("vflock").remove();
  return true;
}
exports.costUnlock = onCall({ memory: "256MiB", timeoutSeconds: 30, maxInstances: 1 }, async (req) => {
  if (!req.auth || (await db().ref(`vfo/${req.auth.uid}`).get()).val() !== true) throw new HttpsError("permission-denied", "Chỉ Admin tổng mở khoá được.");
  await unlock();
  return { ok: true };
});

exports.costTick = onSchedule({ schedule: "every 60 minutes", memory: "256MiB", timeoutSeconds: 60, maxInstances: 1, retryCount: 0 }, async () => {
  const locked = (await db().ref("vflock").get()).val();
  if (locked?.month && locked.month !== new Date(now() + 7 * 3600000).toISOString().slice(0, 7)) await unlock();   // a new month: open again
  const est = await estimate();
  if (est.month_vnd >= LOCK_VND && await lock(est)) {
    await pushOwners({ title: `Đã khoá Database: vượt ${LOCK_VND.toLocaleString("vi-VN")} ₫ tháng này`, body: `Database tháng này ~${est.month_vnd.toLocaleString("vi-VN")} ₫. Portal và các máy tạm ngừng. Mở lại ở portal (nút Mở khoá) hoặc tự mở ngày 1 tháng sau.` }, `lock-${new Date().toISOString().slice(0, 7)}`);
    return;
  }
  if (est.projected_vnd > TARGET_VND && est.month_vnd > 2000) {
    const day = new Date(now() + 7 * 3600000).toISOString().slice(0, 10);
    await pushOwners({ title: "Chi phí Firebase đang vượt mục tiêu", body: `Database tháng này ~${est.month_vnd.toLocaleString("vi-VN")} ₫, theo đà này cả tháng ~${est.projected_vnd.toLocaleString("vi-VN")} ₫ (mục tiêu dưới ${TARGET_VND.toLocaleString("vi-VN")} ₫). Hôm nay ${(est.today_b / 1e6).toFixed(0)} MB.` }, `over-${day}`);
  }
});

// The budget's own messages: https://cloud.google.com/billing/docs/how-to/budgets-programmatic-notifications
exports.costBudget = onMessagePublished({ topic: "billing-budget", memory: "256MiB", timeoutSeconds: 30, maxInstances: 1, retryCount: 0 }, async (ev) => {
  const m = ev.data?.message?.json || {};
  if (typeof m.costAmount !== "number") return;
  const bill = { cost: m.costAmount, budget: m.budgetAmount ?? null, currency: m.currencyCode || "", start: m.costIntervalStart || "", threshold: m.alertThresholdExceeded ?? null, name: m.budgetDisplayName || "", at: now() };
  await db().ref("vfcost/bill").set(bill);
  if (bill.threshold != null) {
    const pct = Math.round(bill.threshold * 100);
    await pushOwners({ title: `Firebase đã tiêu ${pct}% ngân sách tháng`, body: `${Math.round(bill.cost).toLocaleString("vi-VN")} ${bill.currency} / ${Math.round(bill.budget || 0).toLocaleString("vi-VN")} ${bill.currency} (${bill.name || "ngân sách"}).` }, `budget-${(bill.start || "").slice(0, 7)}-${pct}`);
  }
});

// ---------------------------------------------------------------- videos kept ready ahead of the posting days
// A channel with keep_ready = N (set from the adviser's road or the channel's settings) always has N videos made or being
// made that are not public yet: made ahead, then posted on its days. Fewer, and the server adds the missing ones (the AI
// picks each topic), at most 3 per channel each look (every 2 hours: each look reads every channel) so a fault never
// floods the queue.
const NOT_OUT = ["queued", "claimed", "waiting", "running", "uploading", "script_review", "refs", "review", "done"];
async function keepReady() {
  const owners = Object.entries((await db().ref("vfo").get()).val() || {}).filter(([, v]) => v === true).map(([k]) => k);
  let made = 0;
  for (const uid of owners) {
    const chans = (await db().ref(`vf/${uid}/channels`).get()).val() || {};
    const want = Object.entries(chans).map(([key, c]) => { let cfg = {}; try { cfg = JSON.parse(c?.config || "{}"); } catch { /* unreadable: skipped */ } return [key, Math.min(20, Math.max(0, +cfg.keep_ready || 0)), c]; }).filter(([, n]) => n > 0);
    if (!want.length) continue;
    const jobs = (await db().ref(`vf/${uid}/hub/jobs`).orderByKey().limitToLast(400).get()).val() || {};
    for (const [key, n] of want) {
      const t = now();
      const mine = Object.values(jobs).filter((j) => j && j.channel === key);
      const ready = mine.filter((j) => !j.hidden && !j.moved && (NOT_OUT.includes(j.status) || (j.status === "scheduled" && (!j.publish_at || Date.parse(j.publish_at) > t)))).length;
      // videos that keep failing (a machine off its AI, a broken setting): nothing more is added until someone looks
      const failing = mine.filter((j) => j.status === "error" && t - (+j.updated || 0) < 12 * 3600000).length;
      if (failing >= 2) { console.warn(`keep_ready ${key}: ${failing} failed in 12 h, nothing added`); continue; }
      const add = Math.min(3, n - ready);
      for (let i = 0; i < add; i++) {
        await db().ref(`vf/${uid}/hub/jobs`).push({ channel: key, q: key, notes: "", status: "queued", by: "keep_ready", kind: "video", topic: "", created: t, updated: t });
        made++;
      }
      if (add > 0) await db().ref(`vf/${uid}/hub/qrev`).set(t);
    }
  }
  return made;
}
exports.keepReadyTick = onSchedule({ schedule: "every 120 minutes", region: "asia-southeast1", memory: "256MiB", timeoutSeconds: 60, maxInstances: 1, retryCount: 0 }, async () => {
  const n = await keepReady();
  if (n) console.log(`keep_ready: ${n} video(s) queued`);
});

exports._cost = { spans, VND_PER_GIB, keepReady };
