// node --test ytlogin.test.js      (no Firebase, no Google: the database and the token endpoint are stand-ins)
const test = require("node:test");
const assert = require("node:assert");
const admin = require("firebase-admin");

// ---- a database in memory, with the few calls links.js / playlists.js / ytlogin.js use
const tree = {};
const walk = (path, make) => { let n = tree; const parts = path.split("/").filter(Boolean), last = parts.pop(); for (const p of parts) { if (n[p] == null || typeof n[p] !== "object") { if (!make) return [null, last]; n[p] = {}; } n = n[p]; } return [n, last]; };
const read = (path) => { const [n, k] = walk(path); const v = n ? n[k] : null; return v === undefined ? null : JSON.parse(JSON.stringify(v)); };
const write = (path, v) => { const [n, k] = walk(path, true); if (v == null) delete n[k]; else n[k] = JSON.parse(JSON.stringify(v)); };
const ref = (path) => ({
  child: (p) => ref(`${path}/${p}`),
  get: async () => ({ val: () => read(path), exists: () => read(path) != null }),
  set: async (v) => write(path, v),
  update: async (v) => { for (const [k, x] of Object.entries(v)) write(`${path}/${k}`, x); },
  remove: async () => write(path, null),
  push: async (v) => write(`${path}/p${Math.random().toString(36).slice(2)}`, v),
});
Object.defineProperty(admin, "database", { value: () => ({ ref }), configurable: true });

// ---- Google's token endpoint (and YouTube) as stand-ins
let google = { status: 200, body: { access_token: "AT" } };
const calls = [];
global.fetch = async (url, opt) => {
  calls.push(String(url));
  if (String(url).startsWith("https://oauth2.googleapis.com/token")) return { ok: google.status < 400, status: google.status, json: async () => google.body };
  if (String(url).includes("/youtube/v3/channels")) return { ok: true, status: 200, json: async () => ({ items: [{ id: "UCx", snippet: { title: "Kênh", thumbnails: {} }, statistics: {}, contentDetails: { relatedPlaylists: {} } }] }) };
  return { ok: true, status: 200, json: async () => ({ items: [] }) };
};

const ytlogin = require("./ytlogin");
const links = require("./links");
const playlists = require("./playlists");
const TOKEN = JSON.stringify({ refresh_token: "RT", client_id: "c", client_secret: "s" });
const reset = () => { for (const k of Object.keys(tree)) delete tree[k]; calls.length = 0; google = { status: 200, body: { access_token: "AT" } }; };
const setup = () => {
  reset();
  write("vfo/U", true);
  write("vf/U/channels/rom", { name: "Rơm Vàng", config: JSON.stringify({ topics: "Chuyện làng" }), has_logins: true, youtube: { title: "Rơm Vàng" } });
  write("vfs/U/ai/channels/rom", { logins: JSON.stringify({ youtube: TOKEN }) });
};
const owner = (data) => ({ auth: { uid: "U", token: {} }, data });
const DEAD = { status: 400, body: { error: "invalid_grant", error_description: "Token has been expired or revoked." } };

test("which answers of the token endpoint mean only a new sign-in helps", () => {
  assert.ok(ytlogin.dead(400, { error: "invalid_grant" }));
  assert.ok(ytlogin.dead(401, { error: "unauthorized_client" }));
  assert.ok(!ytlogin.dead(500, { error: "invalid_grant" }));
  assert.ok(!ytlogin.dead(401, { error: "invalid_client" }));   // the OAuth client itself: the Key & provider page's matter
  assert.ok(!ytlogin.dead(429, {}));
});

test("an expired login marks the channel once and says so in a way the portal recognises", async () => {
  setup();
  google = DEAD;
  await assert.rejects(ytlogin.access(TOKEN, "U", "rom"), (e) => e.code === "failed-precondition" && e.details?.yt_expired === true && e.details.channel === "rom" && /Kết nối lại YouTube/.test(e.message));
  const m = read("vf/U/channels/rom/yt_expired");
  assert.ok(m && typeof m.at === "number" && /expired or revoked/.test(m.why));
  assert.equal(typeof read("vf/U/hub/rev"), "number");   // the pages read the channels again
  write("vf/U/channels/rom/yt_expired/at", 1);
  write("vf/U/hub/rev", 7);
  await assert.rejects(ytlogin.access(TOKEN, "U", "rom"));
  assert.equal(read("vf/U/channels/rom/yt_expired/at"), 1);   // not written again
  assert.equal(read("vf/U/hub/rev"), 7);                      // nothing changed: the revision stays
  // a channel the server does not have is never made by the mark
  await assert.rejects(ytlogin.access(TOKEN, "U", "gone"));
  assert.equal(read("vf/U/channels/gone"), null);
  await assert.rejects(ytlogin.access(TOKEN, "U", "../x"));
});

test("other failures are not an expiry; a login that works again takes the mark away", async () => {
  setup();
  google = { status: 503, body: { error: "backendError" } };
  await assert.rejects(ytlogin.access(TOKEN, "U", "rom"), (e) => e.code === "unavailable" && !e.details?.yt_expired);
  assert.equal(read("vf/U/channels/rom/yt_expired"), null);
  assert.equal(read("vf/U/hub/rev"), null);
  google = { status: 401, body: { error: "invalid_client" } };   // the OAuth client itself: not the channel's expiry
  await assert.rejects(ytlogin.access(TOKEN, "U", "rom"), (e) => e.code === "unavailable");
  assert.equal(read("vf/U/channels/rom/yt_expired"), null);
  google = { status: 400, body: { error: "unauthorized_client" } };   // a token of another client: a new sign-in replaces it
  await assert.rejects(ytlogin.access(TOKEN, "U", "rom"), (e) => e.details?.yt_expired === true);
  google = { status: 200, body: { access_token: "AT2" } };
  write("vf/U/hub/rev", 7);
  assert.equal(await ytlogin.access(TOKEN, "U", "rom"), "AT2");
  assert.equal(read("vf/U/channels/rom/yt_expired"), null);
  assert.notEqual(read("vf/U/hub/rev"), 7);                   // taken away: the pages read the channels again
  write("vf/U/hub/rev", 8);
  assert.equal(await ytlogin.access(TOKEN, "U", "rom"), "AT2");
  assert.equal(read("vf/U/hub/rev"), 8);                      // no mark, nothing moved
  await assert.rejects(ytlogin.access("{}", "U", "rom"), (e) => e.code === "failed-precondition" && !e.details?.yt_expired);   // no login at all
});

test("every function that refreshes a channel's login marks it", async () => {
  for (const [name, fn, data] of [["linkVideos", links.linkVideos, {}], ["linkCharts", links.linkCharts, {}], ["linkComments", links.linkComments, {}],
    ["linkReply", links.linkReply, { parent: "Ugabcdefghij", text: "cảm ơn" }], ["linkChannelText", links.linkChannelText, {}],
    ["linkVideoDelete", links.linkVideoDelete, { ids: ["abcdefghijk"] }], ["linkPlaylists", playlists.linkPlaylists, {}], ["linkPlaylistsTidy", playlists.linkPlaylistsTidy, {}]]) {
    setup(); google = DEAD;
    await assert.rejects(fn.run(owner({ channel: "rom", ...data })), (e) => e.details?.yt_expired === true, name);
    assert.ok(read("vf/U/channels/rom/yt_expired"), name);
  }
  setup(); google = DEAD;
  const big = "data:image/png;base64," + Buffer.alloc(20000, 1).toString("base64");
  await assert.rejects(links.linkChannelBanner.run(owner({ channel: "rom", image: big })), (e) => e.details?.yt_expired === true);
  // the stats keep their old way (errors in the answer) and say it too
  setup(); google = DEAD;
  const r = await links.linkStats.run(owner({ channel: "rom" }));
  assert.equal(r.yt_expired, true);
  assert.equal(r.errors.length, 1);
  assert.ok(read("vf/U/channels/rom/yt_expired"));
  assert.equal(read("vf/U/channels/rom/youtube/title"), "Rơm Vàng");   // the numbers shown before stay
  // a video going out: filed in its playlist; the expiry is marked, the trigger does not fail
  setup(); google = DEAD;
  write("vf/U/channels/rom/playlists", { on: true });
  write("vf/U/hub/jobs/J1", { status: "published", youtube_id: "abcdefghijk", channel: "rom", title: "Chuyện làng" });
  await playlists.playlistOnJob.run({ params: { uid: "U", id: "J1" }, data: { before: { val: () => "uploading" }, after: { val: () => "published" } } });
  assert.ok(read("vf/U/channels/rom/yt_expired"));
});

test("unlinking YouTube takes the mark away; Facebook leaves it", async () => {
  setup();
  write("vf/U/channels/rom/yt_expired", { at: 1, why: "invalid_grant" });
  await links.linkRemove.run(owner({ channel: "rom", provider: "facebook" }));
  assert.ok(read("vf/U/channels/rom/yt_expired"));
  write("vf/U/hub/rev", 1);
  await links.linkRemove.run(owner({ channel: "rom", provider: "youtube" }));
  assert.equal(read("vf/U/channels/rom/yt_expired"), null);
  assert.ok(read("vf/U/hub/rev") > 1);
});

test("a new sign-in (the callback) takes the mark away", async () => {
  setup();
  write("vf/U/channels/rom/yt_expired", { at: 1, why: "invalid_grant" });
  write("vfs/U/ai/set/youtube_web_client", { v: JSON.stringify({ web: { client_id: "c", client_secret: "s" } }) });
  write("vf/U/hub/rev", 1);
  write("oauth/ST", { uid: "U", channel: "rom", provider: "youtube", at: Date.now() });
  google = { status: 200, body: { access_token: "AT", refresh_token: "RT2" } };
  const res = { code: 200, body: "", set() { return this; }, status(c) { this.code = c; return this; }, send(b) { this.body = b; return this; } };
  await links.linkCallback({ query: { state: "ST", code: "x" }, method: "GET", headers: {}, get: () => "" }, res);
  assert.equal(res.code, 200, res.body);
  assert.equal(read("vf/U/channels/rom/yt_expired"), null);
  assert.ok(read("vf/U/hub/rev") > 1);
  assert.equal(JSON.parse(JSON.parse(read("vfs/U/ai/channels/rom/logins")).youtube).refresh_token, "RT2");
});
