// The portal page's side of the link (portal/portal.js) and the database rules it relies on, run for real: the page's
// own script in Node, with just enough of a browser around it, against the Firebase database emulator loaded with
// portal/database.rules.json. Nothing but that local emulator is touched (a namespace of its own).
//
//     firebase emulators:start --only database --project demo-vf        (in portal/; it listens on 127.0.0.1:9000)
//     VF_TEST_DB=http://127.0.0.1:9000 node tests/portal_link.mjs
import fs from "node:fs";
import vm from "node:vm";
import path from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), ".."), EMU = (process.env.VF_TEST_DB || "http://127.0.0.1:9000").replace(/\/$/, "");
const NS = "demo-h" + Math.random().toString(36).slice(2, 8), UID = "owner1", SKEW = 7 * 60000;
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
const jwt = (claims) => `${b64({ alg: "none", typ: "JWT" })}.${b64({ iss: "https://securetoken.google.com/" + NS, aud: NS, iat: 1, exp: 4102444800, ...claims })}.`;
const owner = jwt({ sub: UID, user_id: UID }), member = jwt({ sub: "m1", user_id: "m1", email: "a.b@x.com", email_verified: true }), stranger = jwt({ sub: "s1", user_id: "s1", email: "z@x.com", email_verified: true });
const worker = jwt({ sub: "w:me", user_id: "w:me", owner: UID, worker: "me" });
const admin = (m, p, d) => fetch(`${EMU}/${p}.json?ns=${NS}`, { method: m, headers: { Authorization: "Bearer owner" }, body: d === undefined ? undefined : JSON.stringify(d) }).then((r) => r.json());
const as = (tok, m, p, d) => fetch(`${EMU}/${p}.json?ns=${NS}&auth=${tok}`, { method: m, body: d === undefined ? undefined : JSON.stringify(d) });

await fetch(`${EMU}/.settings/rules.json?ns=${NS}`, { method: "PUT", headers: { Authorization: "Bearer owner" }, body: fs.readFileSync(`${repo}/portal/database.rules.json`) }).then((r) => assert.equal(r.status, 200));
await admin("PUT", `vfo/${UID}`, true);
await admin("PUT", `vfm/${UID}/a,b@x,com`, { email: "a.b@x.com", at: 1 });
await admin("PUT", `vfk/${UID}/me`, { revoked: false });

// ---- the rules
let r = await as(owner, "PUT", `vf/${UID}/clock`, { ".sv": "timestamp" });
assert.equal(r.status, 200); const t = await r.json(); assert.equal(typeof t, "number"); assert.ok(Math.abs(t - Date.now()) < 5000);
console.log("rules: owner may have the server write its time at clock; the answer is that time:", t);
assert.equal((await as(member, "PUT", `vf/${UID}/clock`, { ".sv": "timestamp" })).status, 200); console.log("rules: a member may too");
r = await as(stranger, "PUT", `vf/${UID}/clock`, { ".sv": "timestamp" }); assert.ok([401, 403].includes(r.status)); console.log("rules: a stranger may not:", r.status);
r = await as(owner, "PUT", `vf/${UID}/clock`, 12345); assert.ok([401, 403].includes(r.status));
r = await as(owner, "PUT", `vf/${UID}/clock`, { a: "junk" }); assert.ok([401, 403].includes(r.status)); console.log("rules: nothing but the server's time can be written there:", r.status);
assert.equal((await as(owner, "PUT", `vf/${UID}/workers/me/req/x1`, { method: "GET", path: "/api/state", at: { ".sv": "timestamp" } })).status, 200); console.log("rules: a request stamped by the server is accepted (owner)");
assert.equal((await as(member, "PUT", `vf/${UID}/workers/me/req/x2`, { method: "GET", path: "/api/state", at: { ".sv": "timestamp" } })).status, 200); console.log("rules: ... and from a member");
r = await as(worker, "PATCH", `vf/${UID}/workers/me/info`, { name: "me", at: { ".sv": "timestamp" } }); assert.equal(r.status, 200); assert.equal(typeof (await r.json()).at, "number"); console.log("rules: a worker's heartbeat stamped by the server is accepted, and answered with the time");
r = await as(worker, "POST", `vf/${UID}/hub/jobs`, { channel: "k", status: "scheduled", youtube_id: "abc", publish_at: "2026-12-01T10:00:00Z", worker: "me" }); assert.equal(r.status, 200);
const jid = (await r.json()).name;
assert.equal((await as(worker, "PATCH", `vf/${UID}/hub/jobs/${jid}`, { youtube_id: "abc2", publish_at: null })).status, 200);
assert.deepEqual(await admin("GET", `vf/${UID}/hub/jobs/${jid}`), { channel: "k", status: "scheduled", youtube_id: "abc2", worker: "me" }); console.log("rules: a worker may write youtube_id / publish_at on a job; null removes");
await admin("DELETE", `vf/${UID}/workers/me/req`);

// ---- portal.js itself, in a browser whose clock differs from the server's
const hole = () => new Proxy(function () {}, { get: (_, k) => (k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : k === "length" ? 0 : hole()), apply: () => hole(), construct: () => hole(), set: () => true });
const store = new Map();
const realFetch = fetch;
const src = fs.readFileSync(`${repo}/portal/portal.js`, "utf8");
// the server as a browser sees it whose clock is `skew` ms behind: the time the server answers with is that much later
const seenBy = (skew) => async (u, opt) => {
  const res = await realFetch(u, opt), text = await res.text();
  return new Response((opt?.method || "GET") === "PUT" && /\/clock\.json/.test(u) ? String(JSON.parse(text) + skew) : text, { status: res.status });
};
const load = async (fetchFn) => {
  const ctx = {
    window: { VF_PORTAL: { databaseURL: `${EMU}?ns=${NS}`, test: { uid: UID, token: owner } } },
    document: Object.assign(hole(), { readyState: "complete", hidden: false, addEventListener() {}, querySelector: () => null, getElementById: () => null, createElement: () => hole(), body: hole(), documentElement: hole() }),
    localStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) },
    MutationObserver: class { observe() {} disconnect() {} }, EventSource: class { addEventListener() {} close() {} }, FormData: class {}, File: class {}, FileReader: class {},
    fetch: fetchFn, AbortController, setTimeout, clearTimeout, setInterval: () => 0, clearInterval() {}, console, navigator: {}, location: { hash: "" },
  };
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  await new Promise((res) => setTimeout(res, 1500));  // start() -> home() -> syncClock()
  return ctx.window.VF_REMOTE;
};

let R = await load(seenBy(SKEW));
let off = R.now() - Date.now();
assert.ok(Math.abs(off - SKEW) < 3000, `skew learnt: ${off}`);
console.log(`portal.js: learnt that the server is ${Math.round(off / 1000)} s ahead of this browser`);
let serverNow = Date.now() + SKEW;
assert.equal(R.online({ info: { at: serverNow - 40000 } }), true);    // a heartbeat 40 s old by the server's clock: on
assert.equal(R.online({ info: { at: serverNow - 200000 } }), false);  // 200 s old: off (the old code said ON: it saw a heartbeat from the future)

R = await load(seenBy(-SKEW));  // a browser 7 minutes AHEAD: the old code showed every machine as off
off = R.now() - Date.now();
assert.ok(Math.abs(off + SKEW) < 3000, `skew learnt: ${off}`);
serverNow = Date.now() - SKEW;
assert.equal(R.online({ info: { at: serverNow - 40000 } }), true);
assert.equal(Date.now() - (serverNow - 40000) < 100000, false);  // what the old comparison gave for the same machine
assert.equal(R.online({ info: { at: serverNow - 200000 } }), false);
console.log("portal.js: online() is right with the browser's clock 7 minutes behind and 7 minutes ahead");

// a request written by the page is stamped by the server
const p = R.ask("me", "/api/state", "GET", undefined, 1200).catch((e) => e.message);
await new Promise((res) => setTimeout(res, 500));
const reqs = Object.values((await admin("GET", `vf/${UID}/workers/me/req`)) || {});
assert.equal(reqs.length, 1); assert.equal(typeof reqs[0].at, "number"); assert.ok(Math.abs(reqs[0].at - Date.now()) < 5000);
console.log("portal.js: ask() wrote a request whose `at` is the server's time:", JSON.stringify(reqs[0]));
console.log("           (no worker answering) ask() ended with:", await p);

// a server that answers a write with the request as it was sent: the page reads the value back
R = await load(async (u, opt) => {
  const res = await realFetch(u, opt), text = await res.text(), clock = /\/clock\.json/.test(u);
  return new Response(clock && opt?.method === "PUT" ? '{".sv":"timestamp"}' : clock ? String(JSON.parse(text) + SKEW) : text, { status: res.status });
});
assert.ok(Math.abs(R.now() - Date.now() - SKEW) < 3000);
console.log("portal.js: also learns the clock by reading it back when the write's answer does not carry it");

// rules that do not know the clock node yet (hosting deployed before the rules): the page still works, on its own clock
R = await load(async (u, opt) => (/\/clock\.json/.test(u) ? new Response('{"error":"Permission denied"}', { status: 401 }) : realFetch(u, opt)));
assert.equal(Math.abs(R.now() - Date.now()) < 50, true);
assert.equal(R.online({ info: { at: Date.now() - 40000 } }), true);
console.log("portal.js: without the clock rule it falls back to the browser's own clock");
console.log("ALL OK");
process.exit(0);
