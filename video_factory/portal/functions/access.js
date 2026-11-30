// Who may use the portal's server functions, and for whose data.
//
//   owner   a portal account registered by the project's admin: vfo/<uid> = true (set from the CLI / console)
//   member  a Google account (verified email) the owner added: vfm/<owner uid>/<email key>; it manages only the
//           channels that list it, and leaves machines, keys and people to the owner
//
// A member's calls carry the owner's uid ({owner: ...}); they act on the owner's data. Anyone else is refused.
const { HttpsError } = require("firebase-functions/v2/https");
const admin = require("firebase-admin");

const emailKey = (e) => String(e || "").toLowerCase().replace(/\./g, ",");

async function actingOwner(req) {
  if (!req.auth || req.auth.token.worker) throw new HttpsError("unauthenticated", "Đăng nhập portal bằng tài khoản chủ sở hữu hoặc người quản trị.");
  const uid = req.auth.uid;
  const asked = String(req.data?.owner || uid);
  const db = admin.database();
  if (asked === uid) {
    if ((await db.ref(`vfo/${uid}`).get()).val() !== true) throw new HttpsError("permission-denied", "Tài khoản này chưa được cấp quyền dùng portal.");
    return uid;
  }
  const t = req.auth.token;
  if (!t.email || t.email_verified !== true || !/^[\w-]{1,128}$/.test(asked)) throw new HttpsError("permission-denied", "Tài khoản này chưa được cấp quyền dùng portal.");
  if (!(await db.ref(`vfm/${asked}/${emailKey(t.email)}`).get()).exists()) throw new HttpsError("permission-denied", "Tài khoản này không còn là người quản trị của portal này.");
  // signed out by the owner (vfkick) after this sign-in: refused until they sign in again
  const kick = (await db.ref(`vfkick/${asked}/${emailKey(t.email)}`).get()).val();
  if (typeof kick === "number" && !((t.auth_time || 0) * 1000 > kick)) throw new HttpsError("unauthenticated", "Chủ portal đã đăng xuất tài khoản này. Đăng nhập lại để tiếp tục.");
  return asked;
}

// Only the owner itself (the main admin): machines, keys, people
async function ownerOnly(req) {
  const uid = await actingOwner(req);
  if (req.auth.uid !== uid) throw new HttpsError("permission-denied", "Chỉ Admin tổng làm được việc này.");
  return uid;
}

// The owner, or a member who manages this channel (channels/<key>/managers/<email key>)
async function channelOwner(req, channel) {
  const uid = await actingOwner(req);
  if (req.auth.uid === uid) return uid;
  const ok = (await admin.database().ref(`vf/${uid}/channels/${channel}/managers/${emailKey(req.auth.token.email)}`).get()).exists();
  if (!ok) throw new HttpsError("permission-denied", "Bạn không quản trị kênh này. Nhờ Admin tổng giao kênh cho bạn.");
  return uid;
}

module.exports = { actingOwner, ownerOnly, channelOwner, emailKey };
