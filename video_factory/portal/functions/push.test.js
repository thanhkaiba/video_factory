// node --test push.test.js      (no Firebase needed: the database and the push service are stand-ins)
const test = require("node:test");
const assert = require("node:assert");
const admin = require("firebase-admin");
const webpush = require("web-push");

// ---- a database in memory, with the few calls push.js uses
const tree = {};
const walk = (path, make) => { let n = tree; const parts = path.split("/").filter(Boolean), last = parts.pop(); for (const p of parts) { if (n[p] == null || typeof n[p] !== "object") { if (!make) return [null, last]; n[p] = {}; } n = n[p]; } return [n, last]; };
const read = (path) => { const [n, k] = walk(path); const v = n ? n[k] : null; return v === undefined ? null : JSON.parse(JSON.stringify(v)); };
const write = (path, v) => { const [n, k] = walk(path, true); if (v == null) delete n[k]; else n[k] = JSON.parse(JSON.stringify(v)); };
const ref = (path) => ({
  get: async () => ({ val: () => read(path), exists: () => read(path) != null }),
  set: async (v) => write(path, v),
  update: async (v) => write(path, { ...(read(path) || {}), ...v }),
  remove: async () => write(path, null),
  transaction: async (fn) => { const next = fn(read(path)); if (next === undefined) return { committed: false, snapshot: { val: () => read(path) } }; write(path, next); return { committed: true, snapshot: { val: () => read(path) } }; },
});
Object.defineProperty(admin, "database", { value: () => ({ ref }), configurable: true });

const sent = [];
let fail = {};
webpush.sendNotification = async (sub, body) => { if (fail[sub.endpoint]) throw Object.assign(new Error("gone"), { statusCode: fail[sub.endpoint] }); sent.push({ to: sub.endpoint, ...JSON.parse(body) }); };

const push = require("./push");
const T = push._test;
const reset = () => { for (const k of Object.keys(tree)) delete tree[k]; sent.length = 0; fail = {}; };
const dev = (n) => ({ endpoint: `https://fcm.googleapis.com/fcm/send/${n}`, p256dh: "k", auth: "a", at: 1 });
const change = (before, after) => ({ before: { val: () => before }, after: { val: () => after } });
const jobEvent = (id, before, after, eid = "e" + Math.random()) => push.pushOnJob.run({ id: eid, params: { uid: "U", id }, data: change(before, after) });

test("the key pair is made once and kept", async () => {
  const a = await T.vapid();
  assert.ok(a.publicKey.length > 80 && a.privateKey.length > 40);
  assert.equal(read("vfpush/vapid").publicKey, a.publicKey);
});

test("which changes of status are news", () => {
  assert.equal(T.jobNews("running", "review"), "review");
  assert.equal(T.jobNews(null, "script_review"), "review");
  assert.equal(T.jobNews("uploading", "published"), "done");
  assert.equal(T.jobNews("running", "error"), "error");
  assert.equal(T.jobNews("review", "review"), "");
  assert.equal(T.jobNews(null, "published"), "");   // an old video listed for the first time
  assert.equal(T.jobNews(null, "error"), "");
  assert.equal(T.jobNews("review", "running"), "");
  assert.equal(T.jobNews("review", null), "");
});

test("wording and where a click leads", () => {
  const m = T.jobMessage("J1", { status: "review", title: "Tèo giấu bí mật", channel: "rom-vang" }, "Rơm Vàng");
  assert.deepEqual([m.title, m.body, m.url, m.tag], ["Video chờ bạn duyệt", "“Tèo giấu bí mật” · kênh Rơm Vàng", "#/hub/queue?f=review", "job-J1"]);
  const e = T.jobMessage("J1", { status: "error", topic: "Chuyện làng", channel: "rom-vang", error: "Hết credit" }, "Rơm Vàng");
  assert.deepEqual([e.title, e.body, e.url], ["Video bị lỗi", "“Chuyện làng” · kênh Rơm Vàng — Hết credit", "#/hub/queue?f=bad"]);
  assert.equal(T.jobMessage("J1", { status: "published", title: "A", channel: "rom-vang" }, "Rơm Vàng").url, "#/hub/c/rom-vang/videos");
  assert.equal(T.jobMessage("J1", { status: "script_review", title: "A" }, "").title, "Kịch bản chờ bạn duyệt");
});

test("only the browsers' push services are called", () => {
  assert.ok(T.endpointOk("https://fcm.googleapis.com/fcm/send/x"));
  assert.ok(T.endpointOk("https://web.push.apple.com/abc"));
  assert.ok(T.endpointOk("https://updates.push.services.mozilla.com/wpush/v2/x"));
  assert.ok(T.endpointOk("https://wns2-sg2p.notify.windows.com/w/?token=x"));
  for (const bad of ["http://fcm.googleapis.com/x", "https://evil.example/fcm.googleapis.com", "https://fcm.googleapis.com.evil.example/x", "https://169.254.169.254/", "nope"]) assert.ok(!T.endpointOk(bad), bad);
});

test("a video to review goes to the owner and the channel's managers, once", async () => {
  reset();
  write("vfsub/U", { owner: { d1: dev("owner") }, "an@x,com": { d2: dev("an") }, "binh@x,com": { d3: dev("binh") }, "cu@x,com": { d4: dev("cu") } });
  write("vfm/U", { "an@x,com": { email: "an@x.com", at: 1 }, "binh@x,com": { email: "binh@x.com", at: 1 } });  // cu was removed as a member
  write("vf/U/channels/rom", { name: "Rơm Vàng", managers: { "an@x,com": true, "cu@x,com": true } });       // binh does not manage this channel
  write("vf/U/hub/jobs/J1", { status: "review", title: "Tèo giấu bí mật", channel: "rom" });
  await jobEvent("J1", "running", "review", "ev1");
  assert.deepEqual(sent.map((s) => s.to.split("/").pop()).sort(), ["an", "owner"]);
  assert.equal(sent[0].title, "Video chờ bạn duyệt");
  await jobEvent("J1", "running", "review", "ev1");   // the same event delivered again
  await jobEvent("J1", "running", "review", "ev2");   // written back and forth within a minute
  assert.equal(sent.length, 2);
  write("vfpush/sent/U/J1/at", Date.now() - 5 * 60000);  // sent back for changes, and in review again later: news again
  await jobEvent("J1", "running", "review", "ev3");
  assert.equal(sent.length, 4);
  write("vf/U/hub/jobs/J1/status", "published");
  await jobEvent("J1", "uploading", "published", "ev4");
  assert.equal(sent.length, 6);
  assert.equal(sent[5].title, "Video đã đăng");
});

test("no news for hidden videos, source scans that finished, a status already left behind, or when nobody subscribed", async () => {
  reset();
  write("vf/U/hub/jobs/J1", { status: "review", title: "A", channel: "rom" });
  await jobEvent("J1", "running", "review");            // nobody subscribed
  assert.equal(read("vfpush/sent/U/J1"), null);
  write("vfsub/U", { owner: { d1: dev("owner") } });
  write("vf/U/hub/jobs/J2", { status: "published", title: "A", channel: "rom", hidden: true });
  write("vf/U/hub/jobs/J3", { status: "done", title: "Quét nguồn", channel: "rom", kind: "crawl" });
  write("vf/U/hub/jobs/J4", { status: "running", title: "A", channel: "rom" });
  await jobEvent("J2", "uploading", "published");
  await jobEvent("J3", "running", "done");
  await jobEvent("J4", "running", "review");            // already moved on when the function ran
  assert.equal(sent.length, 0);
  write("vfpush/sent/U/J2", { s: "review", e: "x", at: 1 });
  await jobEvent("J2", "published", null);              // deleted: the marker goes too
  assert.equal(read("vfpush/sent/U/J2"), null);
});

test("a subscription the push service calls gone is removed", async () => {
  reset();
  write("vfsub/U", { owner: { d1: dev("old"), d2: dev("live") } });
  write("vf/U/hub/jobs/J1", { status: "error", title: "A", channel: "rom", error: "Hết credit" });
  fail[dev("old").endpoint] = 410;
  await jobEvent("J1", "running", "error");
  assert.deepEqual(Object.keys(read("vfsub/U/owner")), ["d2"]);
  assert.equal(sent.length, 1);
});

test("a machine that pauses: once per reason, to the owner only", async () => {
  reset();
  write("vfsub/U", { owner: { d1: dev("owner") }, "an@x,com": { d2: dev("an") } });
  write("vfk/U/pc1", { name: "PC 4090", revoked: false });
  const ev = (b, a, id) => push.pushOnMachine.run({ id, params: { uid: "U", worker: "pc1" }, data: change(b, a) });
  await ev("", "Hết credit Claude", "m1");
  await ev("", "Hết credit Claude", "m1");
  await ev("", "Hết credit Claude", "m2");   // the pause ran out and came back with the same reason
  await ev("Hết credit Claude", "", "m3");
  assert.equal(sent.length, 1);
  assert.deepEqual([sent[0].title, sent[0].body, sent[0].url, sent[0].to.split("/").pop()], ["Máy PC 4090 tạm dừng", "Hết credit Claude", "#/hub/m/pc1", "owner"]);
  await ev("", "Server từ chối máy này", "m4");
  assert.equal(sent.length, 2);
});

test("the 5-minute look: silent once per outage, hot and disk not more than now and then", async () => {
  const t = 1e12, min = 60000;
  assert.deepEqual(T.machineNews("pc1", "PC", { at: t - 1 * min, m: { gpus: [{ temp: 60 }], disk_free_gb: 200 } }, {}, t), []);
  const off = T.machineNews("pc1", "PC", { at: t - 4 * min }, {}, t);
  assert.equal(off.length, 1);
  assert.equal(off[0].msg.title, "Máy PC mất kết nối");
  assert.deepEqual(T.machineNews("pc1", "PC", { at: t - 4 * min }, off[0].mark, t), []);          // said already
  assert.equal(T.machineNews("pc1", "PC", { at: t - 3 * 24 * 60 * min }, {}, t)[0].msg, null);     // off for days: remembered, not news
  assert.deepEqual(T.machineNews("pc1", "PC", {}, {}, t), []);                                     // never connected
  const hot = T.machineNews("pc1", "PC", { at: t, m: { gpus: [{ temp: 88 }], cpu_temp: 95, disk_free_gb: 12 } }, {}, t);
  assert.deepEqual(hot.map((n) => n.key), ["hot", "disk"]);
  assert.equal(hot[0].msg.body, "GPU 88°C · CPU 95°C");
  assert.equal(hot[1].msg.body, "Chỉ còn 12 GB trống.");
  assert.deepEqual(T.machineNews("pc1", "PC", { at: t, m: { gpus: [{ temp: 88 }], disk_free_gb: 12 } }, { hot: t - 60 * min, disk: t - 60 * min }, t), []);

  reset();
  write("vfsub/U", { owner: { d1: dev("owner") } });
  write("vfsub/V", { "an@x,com": { d2: dev("an") } });   // a member only: machines are not theirs
  write("vfk/U", { pc1: { name: "PC 4090" }, pc2: { name: "Cũ", revoked: true }, pc3: { name: "Mini" } });
  write("vf/U/workers/pc1/info", { at: Date.now() - 5 * min });
  write("vf/U/workers/pc2/info", { at: Date.now() - 5 * min });
  write("vf/U/workers/pc3/info", { at: Date.now() - 1000, m: { disk_free_gb: 300 } });
  assert.equal(await T.watchAll(), 1);
  assert.equal(await T.watchAll(), 0);
  assert.equal(sent.length, 1);
  assert.equal(sent[0].title, "Máy PC 4090 mất kết nối");
  write("vf/U/workers/pc1/info/at", Date.now());          // back, then off again: a new outage
  await T.watchAll();
  write("vf/U/workers/pc1/info/at", Date.now() - 4 * min);
  assert.equal(await T.watchAll(), 1);
});

test("an owner's warning: once, to the owner and the managers of its channels, kept on screen", async () => {
  reset();
  write("vfsub/U", { owner: { d1: dev("owner") }, "an@x,com": { d2: dev("an") }, "bo@x,com": { d3: dev("bo") }, "cu@x,com": { d4: dev("cu") } });
  write("vfm/U", { "an@x,com": { email: "an@x.com" }, "bo@x,com": { email: "bo@x.com" } });   // cu is no longer a member
  write("vf/U/channels/c1/managers", { "an@x,com": true, "cu@x,com": true });
  write("vf/U/channels/c2/managers", { "bo@x,com": true });
  const n = { title: "Claude cần đăng nhập lại", body: "Máy 4090 và 5070", channels: { c1: true }, link: "#/hub/queue", at: 1 };
  const ev = (before, after, eid = "e" + Math.random()) => push.pushOnNotice.run({ id: eid, params: { uid: "U", id: "-N1" }, data: change(before, after) });
  await ev(null, n, "same");
  await ev(null, n, "same");                     // delivered twice
  await ev(n, { ...n, body: "sửa" });            // an edit is not news
  assert.deepEqual(sent.map((s) => s.to.split("/").pop()).sort(), ["an", "owner"]);
  assert.equal(sent[0].title, "⚠ Claude cần đăng nhập lại");
  assert.equal(sent[0].sticky, true); assert.equal(sent[0].force, true); assert.equal(sent[0].url, "#/hub/queue");
  await ev(n, null);                             // taken down: its marker goes too
  assert.equal(read("vfpush/n/U/-N1"), null);
  sent.length = 0;
  await push.pushOnNotice.run({ id: "x", params: { uid: "U", id: "-N2" }, data: change(null, { title: "Mọi người", link: "https://evil.example" }) });
  assert.deepEqual(sent.map((s) => s.to.split("/").pop()).sort(), ["an", "bo", "owner"]);   // no channels: every member
  assert.equal(sent[0].url, "#/hub");            // a link off the portal is not followed
});
