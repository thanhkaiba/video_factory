// Who may use the portal's server functions, and for whose data.
//
//   owner   a portal account registered by the project's admin: vfo/<uid> = true (set from the CLI / console)
//   member  a Google account (verified email) the owner added: vfm/<owner uid>/<email key>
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
  return asked;
}

module.exports = { actingOwner, emailKey };
