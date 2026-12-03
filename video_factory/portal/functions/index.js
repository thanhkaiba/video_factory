// The server side of pairing: every worker machine gets its own key, made here.
//
//   createWorker  (owner, signed in to the portal)  -> a new machine id and its key, shown once
//   revokeWorker  (owner)                           -> that machine can no longer sign in or read anything
//   workerToken   (a worker, with its id and key)   -> a sign-in token that says whose worker it is and what it may do
//
// Only the SHA-256 of a key is stored, so the database never holds anything a copy of which would let
// someone pose as a machine. A worker's sign-in carries claims the database and storage rules check:
// owner (whose machine), worker (which one), ai / gpu (what it may read from the vault).
const { onCall, onRequest, HttpsError } = require("firebase-functions/v2/https");
const admin = require("firebase-admin");
const crypto = require("crypto");

admin.initializeApp();
const sha = (s) => crypto.createHash("sha256").update(String(s)).digest("hex");
const slug = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
const ROLES = ["both", "gpu", "ai"];

const { ownerOnly, actingOwner, emailKey } = require("./access");  // taking machines away stays the owner's alone

// A new machine: Admin tổng, or a channel manager (the machine is then in their charge from the start)
exports.createWorker = onCall(async (req) => {
  const uid = await actingOwner(req);
  const member = req.auth.uid !== uid ? emailKey(req.auth.token.email) : "";
  const name = String(req.data?.name || "").trim().slice(0, 60);
  // Every machine is a full worker (writes, makes the video, uploads it). The narrower roles stay possible
  // for a set-up that wants them, but the portal no longer offers the choice.
  const roles = ROLES.includes(req.data?.roles) ? req.data.roles : "both";
  const id = slug(name);
  if (!id) throw new HttpsError("invalid-argument", "Đặt tên cho máy (chữ và số).");
  const ref = admin.database().ref(`vfk/${uid}/${id}`);
  const old = (await ref.get()).val();
  if (old && !old.revoked) throw new HttpsError("already-exists", "Đã có máy tên này. Thu hồi nó trước, hoặc đặt tên khác.");
  const key = crypto.randomBytes(32).toString("base64url");
  await ref.set({ name, roles, hash: sha(key), created: Date.now(), revoked: false, ...(member ? { admin: String(req.auth.token.email).toLowerCase().slice(0, 120), by: member } : {}) });
  return { id, key, roles };
});

exports.revokeWorker = onCall(async (req) => {
  const uid = await ownerOnly(req);
  const id = slug(req.data?.id);
  const ref = admin.database().ref(`vfk/${uid}/${id}`);
  if (!(await ref.get()).exists()) throw new HttpsError("not-found", "Không có máy này.");
  await ref.update({ revoked: true, revoked_at: Date.now() });
  // what the machine left in the open branch goes too, so the portal stops listing it as a live worker
  await admin.database().ref(`vf/${uid}/workers/${id}`).remove();
  return { ok: true };
});

exports.workerToken = onRequest(async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  const { uid, worker, key } = req.body || {};
  if (typeof uid !== "string" || typeof worker !== "string" || typeof key !== "string" || !/^[\w-]{1,128}$/.test(uid) || slug(worker) !== worker) return res.status(400).json({ error: "bad request" });
  const ref = admin.database().ref(`vfk/${uid}/${worker}`);
  const rec = (await ref.get()).val();
  const a = Buffer.from(sha(key)), b = Buffer.from(String(rec?.hash || "").padEnd(64, "0").slice(0, 64));
  if (!rec || !crypto.timingSafeEqual(a, b)) return res.status(403).json({ error: "Khoá của máy không đúng." });
  if (rec.revoked) return res.status(403).json({ error: "Máy này đã bị thu hồi quyền trên portal." });
  const token = await admin.auth().createCustomToken(`w:${uid}:${worker}`, { owner: uid, worker, ai: rec.roles !== "gpu", gpu: rec.roles !== "ai" });
  await ref.update({ seen: Date.now() });
  res.json({ token, roles: rec.roles, name: rec.name });
});

// Connecting a channel's YouTube / Facebook from the portal, its avatar and stats (see links.js)
Object.assign(exports, require("./links"));

// The studio's own character pictures, added by the owner from a link (see art.js)
Object.assign(exports, require("./art"));

// "AI tìm thêm" in the theme library: previews from open image sites, nothing imported (see finder.js)
const { _find, ...finder } = require("./finder");
Object.assign(exports, finder);

// Each person's picture, and each sign-in: how, from which IP, device and place (see people.js)
const { _parseUA, ...people } = require("./people");
Object.assign(exports, people);

// News pushed to the owner's devices even with the portal closed: a video to review, done, failed; a machine in trouble (see push.js)
const { _test, ...push } = require("./push");
Object.assign(exports, push);

// What the portal costs, on the portal (Admin tổng): the database's downloads now, the budget's own figures
const { _cost, ...cost } = require("./cost");
Object.assign(exports, cost);

// A channel's playlists by pillar and by season, kept by the server; each video it posts filed in them
const { _pl, ...playlists } = require("./playlists");
Object.assign(exports, playlists);
