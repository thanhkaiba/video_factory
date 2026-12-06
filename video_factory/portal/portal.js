// Video Factory portal: the same screens as the local app, talking to a worker through Firebase.
// The page writes each request into the owner's branch of the Realtime Database; the worker answers there.
// Loaded before app.js, which calls window.VF_REMOTE.api() instead of its own server when this is present.
(() => {
  const C = window.VF_PORTAL || {};
  const st = { token: "", uid: "", worker: "", pending: new Map(), es: null, files: new Map(), seen: new Map(), skew: 0 };
  let readyOk;
  const ready = new Promise((r) => (readyOk = r));
  const $ = (s) => document.querySelector(s);
  // the database address may name its instance (?ns=...), as the local emulator's does
  const dbBase = () => C.databaseURL.split("?")[0].replace(/\/$/, ""), dbQuery = () => (C.databaseURL.split("?")[1] ? C.databaseURL.split("?")[1] + "&" : "");
  const root = (p) => `${dbBase()}/${p}.json?${dbQuery()}auth=${encodeURIComponent(st.token)}`;
  const url = (p) => root(`vf/${encodeURIComponent(st.uid)}/${p}`);
  const fnBase = () => (C.functionsURL || `https://us-central1-${C.firebase?.projectId}.cloudfunctions.net`).replace(/\/$/, "");
  // Every request to the database gives up after a while and says so in plain words: a request that waits for ever
  // is a blank page. (Reads 8 s; writes 20 s, as a write cut short may or may not have landed.)
  // The sign-in token lasts an hour. A page left open (a tab in the background does not run its timers on time) could ask
  // with an old one and be told "the session ran out": every request takes the current token first (Firebase keeps it,
  // and renews it when it is about to run out), and one refused as unauthorised is asked again with a new one.
  async function tok(force = false) {
    const u = !C.test && window.firebase?.auth?.().currentUser;
    if (!u) return;
    try { st.token = await u.getIdToken(force); } catch { /* offline: the request says so */ }
  }
  const withTok = (u) => (u.includes("auth=") ? u.replace(/auth=[^&]*/, `auth=${encodeURIComponent(st.token)}`) : u);
  async function net(u, opt = {}, ms, again = true) {
    await tok();
    u = withTok(u);
    const c = new AbortController(), wait = ms || (opt.method && opt.method !== "GET" ? 20000 : 8000);
    const t = setTimeout(() => c.abort(), wait);
    try {
      const r = await fetch(u, { ...opt, signal: c.signal });
      if (r.status === 401 && again && u.includes("auth=")) { clearTimeout(t); await tok(true); return net(u, opt, ms, false); }
      return r;
    }
    catch (e) { throw new Error(c.signal.aborted ? `Server chưa trả lời sau ${Math.round(wait / 1000)} giây. Kiểm tra mạng; nếu đang mở nhiều tab portal, hãy đóng bớt rồi thử lại.` : "Không kết nối được tới server. Kiểm tra mạng rồi thử lại."); }
    finally { clearTimeout(t); }
  }
  async function fn(name, data) {
    await tok();
    const r = await fetch(`${fnBase()}/${name}`, { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${st.token}` }, body: JSON.stringify({ data: { ...(data || {}), owner: st.uid } }) });  // a member acts for the owner
    const d = await r.json().catch(() => ({}));
    // a channel whose YouTube login Google no longer takes (functions/ytlogin.js): the admin pages are told at once,
    // whichever call found it, so they can ask for a new sign-in (hub.js, "vf-yt-expired")
    const expired = d.error?.details?.yt_expired || d.result?.yt_expired;
    if (expired && data?.channel) try { window.dispatchEvent(new CustomEvent("vf-yt-expired", { detail: { channel: String(data.channel), why: d.error?.message || "" } })); } catch {}
    if (!r.ok || d.error) throw Object.assign(new Error(d.error?.message || `Server từ chối (${r.status}).`), { code: d.error?.status || "", details: d.error?.details || null });
    return d.result;
  }
  // A file in Firebase Storage, as the signed-in owner (storage.rules: vf/<uid>/voices/...).
  const stUrl = () => `https://firebasestorage.googleapis.com/v0/b/${C.firebase?.storageBucket}/o`;
  async function storagePut(name, data, ctype) {
    await tok();
    const r = await fetch(`${stUrl()}?name=${encodeURIComponent(name)}`, { method: "POST", headers: { "Content-Type": ctype || "application/octet-stream", Authorization: `Firebase ${st.token}` }, body: data });
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Storage từ chối (phiên đăng nhập hết hạn, hoặc luật Storage chưa cập nhật)." : `Không tải được file lên Storage (lỗi ${r.status}).`);
    return r.json();
  }
  async function storageDel(name) {
    await tok();
    const r = await fetch(`${stUrl()}/${encodeURIComponent(name)}`, { method: "DELETE", headers: { Authorization: `Firebase ${st.token}` } });
    if (!r.ok && r.status !== 404) throw new Error(`Không xoá được file trên Storage (lỗi ${r.status}).`);
  }
  async function rest(method, p, data) {
    const r = await net(url(p), { method, body: data === undefined ? undefined : JSON.stringify(data) });
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Phiên đăng nhập hết hạn hoặc tài khoản này không có quyền." : `${method === "GET" ? "Không đọc được dữ liệu" : "Không ghi được yêu cầu"} (${r.status}).`);
    return r.json();
  }
  const base = () => `workers/${st.worker}`;
  // The machines, light: their ids (shallow), then only the parts asked for (default: heartbeat, abilities, channel fit).
  // Reading "workers" whole also pulled every pending answer (pictures inline), every log list and history, each time.
  async function workersLite(parts = ["info", "caps", "fit"]) {
    const r = await net(url("workers") + "&shallow=true");
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Phiên đăng nhập hết hạn hoặc tài khoản này không có quyền." : `Không đọc được danh sách máy (lỗi ${r.status}).`);
    const ids = Object.keys((await r.json()) || {}), out = {};
    await Promise.all(ids.map(async (id) => {
      out[id] = {};
      await Promise.all(parts.map(async (p) => { const v = await rest("GET", `workers/${encodeURIComponent(id)}/${p}`).catch(() => null); if (v != null) out[id][p] = v; }));
    }));
    return out;
  }
  // The clock of this phone or computer can be minutes off, and so can a machine's. So every time that two sides compare
  // is the server's: a request and a machine's heartbeat are stamped by the database itself ({".sv": "timestamp"}), and
  // "now" here is counted from the server's clock. To learn it the page has the server write its time at vf/<uid>/clock
  // (the database answers with what it wrote). No answer, or rules that do not allow it yet: this device's own clock, as before.
  const SERVER_TIME = { ".sv": "timestamp" };
  const now = () => Date.now() + st.skew;
  async function syncClock() {
    try {
      const sent = Date.now();
      const r = await net(url("clock"), { method: "PUT", body: JSON.stringify(SERVER_TIME) }, 5000);
      if (!r.ok) return;
      let t = await r.json();
      if (typeof t === "number") { st.skew = Math.round(t - (sent + Date.now()) / 2); return; }
      t = await (await net(url("clock"), {}, 5000)).json();  // a server that answers with the request as it was sent: read what it wrote
      if (typeof t === "number") st.skew = t - Date.now();
    } catch {}
  }

  // The database answers over HTTP/1.1, where a browser gives ALL its tabs together six connections to one site, and an
  // open stream keeps one of them: with six tabs each holding a stream, a seventh could not load at all. So a tab that
  // is not being looked at and waits for no answer gives its stream back, and takes it again when needed.
  const rest_ = () => { if (document.hidden && !st.pending.size && st.es) { st.es.close(); st.es = null; } };
  document.addEventListener("visibilitychange", () => { if (!st.worker) return; if (document.hidden) rest_(); else if (!st.es) listen(); });
  function listen() {
    st.es?.close(); st.es = null;
    if (document.hidden && !st.pending.size) return;  // opened at the next request, or when the tab is looked at again
    st.es = new EventSource(url(`${base()}/res`));
    // a stream that starts sends everything waiting in the answer box first, so an answer that came while it was closed is not lost
    const take = (id, r) => { const p = st.pending.get(id); if (p && r && r.status) { st.pending.delete(id); p(r); rest("DELETE", `${base()}/res/${id}`).catch(() => {}); rest_(); } };
    const on = (e) => {
      const m = JSON.parse(e.data);
      if (!m || m.data == null) return;
      if (m.path === "/") Object.entries(m.data).forEach(([id, r]) => take(id, r));
      else if (m.path.split("/").length === 2) take(m.path.slice(1), m.data);
    };
    st.es.addEventListener("put", on);
    st.es.addEventListener("patch", on);
    st.es.onerror = () => banner("Mất kết nối tới Firebase, đang thử lại…");
    st.es.onopen = () => banner("");
  }

  // A channel manager's request carries who sent it: the database accepts it only from that account, and the machine
  // runs a video's command only for someone who manages that video's channel
  const whoSent = () => (st.role === "member" && st.email ? { who: st.email.trim().toLowerCase().replace(/\./g, ",") } : {});

  async function call(req, waitMs = 150000) {
    // The id is made here and the answer is awaited before the request is written: a fast worker can
    // answer before the write call itself returns.
    const name = "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    const answer = new Promise((resolve, reject) => {
      const t = setTimeout(() => { st.pending.delete(name); rest_(); rest("DELETE", `${base()}/req/${name}`).catch(() => {}); reject(new Error("Worker không trả lời. Kiểm tra máy worker còn bật và còn mạng.")); }, waitMs);
      st.pending.set(name, (r) => { clearTimeout(t); resolve(r); });
    });
    if (!st.es) listen();  // the stream was given back while the tab was hidden
    try { await rest("PUT", `${base()}/req/${name}`, { ...req, ...whoSent(), at: SERVER_TIME }); } catch (e) { st.pending.delete(name); rest_(); throw e; }
    return answer;
  }

  const b64 = (file) => new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result).split(",")[1]); fr.onerror = rej; fr.readAsDataURL(file); });
  const GAP = (path) => (/^\/api\/worker\/activity/.test(path) ? 120000 : 5000);
  const lastAns = new Map();   // GET path -> {at, data}
  async function api(path, method = "GET", body) {
    await ready;
    if (method === "GET") {
      const was = lastAns.get(path);
      if (was && Date.now() - was.at < GAP(path)) return was.data;
    } else lastAns.clear();   // something changed on the machine: the next looks ask again
    const req = { method, path };
    if (body instanceof FormData) {
      req.body = {}; req.files = []; let size = 0;
      for (const [k, v] of body.entries()) {
        if (v instanceof File) { size += v.size; if (size > 6e6) throw new Error("File quá lớn để gửi qua portal (tối đa khoảng 6 MB). Thao tác này hãy làm trên máy worker."); req.files.push({ field: k, name: v.name, type: v.type, data: await b64(v) }); }
        else req.body[k] = v;
      }
    } else if (body !== undefined) req.body = body;
    // A list asked for again travels only if it changed: the worker answers "same as you have" in a few bytes.
    const held = method === "GET" ? st.seen.get(path) : null;
    if (held) req.etag = held.etag;
    const r = await call(req);
    if (r.status === 304 && held) { const d0 = JSON.parse(held.body); lastAns.set(path, { at: Date.now(), data: d0 }); return d0; }
    if (method === "GET" && r.etag) { st.seen.set(path, { etag: r.etag, body: r.body }); if (st.seen.size > 60) st.seen.delete(st.seen.keys().next().value); }
    let data; try { data = JSON.parse(r.body); } catch { data = {}; }
    if (r.status >= 400) { const d = data.detail; throw new Error(typeof d === "string" ? d : d ? JSON.stringify(d).slice(0, 200) : `Lỗi ${r.status}`); }
    if (method === "GET") { lastAns.set(path, { at: Date.now(), data }); if (lastAns.size > 80) lastAns.delete(lastAns.keys().next().value); }
    return data;
  }

  // Pictures, sounds and videos live on the worker: every /files/... address on the page is swapped for one that works here.
  function fileUrl(path, small) {
    const k = (small ? "s:" : "f:") + path;
    if (!st.files.has(k)) st.files.set(k, ready.then(() => call({ method: "GET", path, want: "file", small: !!small }, 900000)).then((r) => { const d = JSON.parse(r.body); if (r.status >= 400) throw new Error(d.detail); return d.url; }).catch((e) => { st.files.delete(k); throw e; }));
    return st.files.get(k);
  }
  function swap(el) {
    for (const attr of ["src", "poster"]) {  // links to files are fetched only when clicked (below): a download nobody asks for costs nothing
      const v = el.getAttribute?.(attr);
      if (v && v.startsWith("/files/") && el.dataset.vfFrom !== v) {
        el.dataset.vfFrom = v;
        if (attr === "src" && el.tagName === "VIDEO") el.removeAttribute("src");
        // what is only looked at (a picture in a list, a video in the player) comes small
        const small = true;
        if (el.tagName === "IMG" && !el.loading) el.loading = "lazy";
        fileUrl(v, small).then((u) => { if (el.dataset.vfFrom === v) el.setAttribute(attr, u); }).catch(() => {});
      }
    }
  }
  // A link to a file on the worker: the real, full-size file is fetched at the moment it is clicked.
  document.addEventListener("click", (e) => {
    const a = e.target.closest?.("a[href^='/files/']");
    if (!a) return;
    e.preventDefault();
    const name = a.getAttribute("download") || a.getAttribute("href").split("?")[0].split("/").pop();
    banner("Đang lấy file từ máy worker…");
    fileUrl(a.getAttribute("href"), false).then((u) => { banner(""); const x = document.createElement("a"); x.href = u; x.download = name; x.target = "_blank"; x.rel = "noopener"; document.body.appendChild(x); x.click(); x.remove(); })
      .catch((err) => banner("Không lấy được file: " + err.message));
  }, true);
  new MutationObserver((muts) => { for (const m of muts) { if (m.type === "attributes") swap(m.target); m.addedNodes?.forEach((n) => { if (n.nodeType === 1) { swap(n); n.querySelectorAll?.("[src^='/files/'],[poster^='/files/']").forEach(swap); } }); } })
    .observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["src", "poster"] });

  // ---- sign-in and choosing the worker
  function overlay(html) {
    let o = $("#vf-portal");
    if (!o) { o = document.createElement("div"); o.id = "vf-portal"; o.style.cssText = "position:fixed;inset:0;z-index:9999;display:grid;place-items:center;background:var(--bg,#f6f6f7);padding:16px"; document.body.appendChild(o); }
    if (html === null) return o.remove();
    o.innerHTML = `<div class="card" style="max-width:460px;width:100%"><h2 style="margin-top:0">Video Factory · Portal</h2>${html}</div>`;
    return o;
  }
  function banner(text) {
    let b = $("#vf-portal-bar");
    if (!text) return b?.remove();
    if (!b) { b = document.createElement("div"); b.id = "vf-portal-bar"; b.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:9998;padding:8px 12px;text-align:center;background:#b45309;color:#fff;font-size:14px"; document.body.appendChild(b); }
    b.textContent = text;
  }
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // heard from within 5 minutes, by the server's clock. A heartbeat comes every 30 s, but a machine busy drawing pictures
  // or rendering can miss a few: "offline" only after 5 minutes of silence, so a busy machine is not called lost.
  const online = (w) => now() - ((w.info || {}).at || 0) < 300000;

  async function chooseWorker() {
    const all = (await workersLite(["info"])) || {};
    const list = Object.entries(all).map(([id, w]) => ({ id, ...(w.info || {}), on: online(w) }));
    const saved = localStorage.getItem("vf-worker");
    const pick = list.find((w) => w.id === saved && w.on) || (list.filter((w) => w.on).length === 1 ? list.find((w) => w.on) : null);
    if (pick && !chooseWorker.manual) return use(pick.id, pick.name);
    chooseWorker.manual = false;
    overlay(list.length ? `<div class="muted">Chọn máy worker để điều khiển:</div>${list.map((w) => `<button class="btn ${w.on ? "primary" : ""}" data-w="${esc(w.id)}" ${w.on ? "" : "disabled"} style="display:block;width:100%;margin-top:8px;text-align:left">${esc(w.name || w.id)} — ${w.on ? `đang bật${w.working ? ", đang dựng video" : ""}${w.queued ? `, ${w.queued} video chờ` : ""}` : "đang tắt"}</button>`).join("")}<div class="row" style="margin-top:12px"><button class="btn small" id="vf-again">Tải lại</button><button class="btn small" id="vf-machines">Quản lý máy</button><span></span></div>`
      : `<div class="muted">Chưa có máy worker nào đang kết nối với tài khoản này.</div><p>Bấm <b>Quản lý máy</b> để tạo mã ghép nối cho một máy, rồi dán mã đó vào Video Factory trên máy ấy (Cài đặt → Portal trên cloud).</p><div class="row"><button class="btn primary small" id="vf-machines">Quản lý máy</button><button class="btn small" id="vf-again">Tải lại</button><span></span></div>`);
    $("#vf-portal").onclick = (e) => { const w = e.target.closest("[data-w]"); if (w) use(w.dataset.w, w.textContent); if (e.target.id === "vf-again") chooseWorker(); if (e.target.id === "vf-machines") machines(); };
  }
  // Machines: the server makes a key for each one; a machine without a valid key gets nothing.
  const ROLE = { both: "Worker đầy đủ", gpu: "Chỉ dựng (GPU)", ai: "Chỉ AI và đăng video" };
  async function machines(fresh) {
    let reg = {}, live = {}, bad = "";  // a list that could not be read says so: it is not "no machines"
    try {
      const r = await net(root(`vfk/${encodeURIComponent(st.uid)}`));
      if (!r.ok) throw new Error(`Lỗi ${r.status}`);
      reg = (await r.json()) || {}; live = (await workersLite(["info"])) || {};
    } catch (e) { bad = e.message; }
    if (bad) {
      overlay(`<div class="err" role="alert">Chưa tải được danh sách máy. ${esc(bad)}</div><div class="row" style="margin-top:12px"><button class="btn primary small" id="vf-mretry">Thử lại</button><button class="btn small" id="vf-mback">Quay lại</button><span></span></div>`);
      $("#vf-portal").onclick = (e) => { if (e.target.id === "vf-mretry") machines(fresh); if (e.target.id === "vf-mback") chooseWorker(); };
      return;
    }
    const rows = Object.entries(reg).map(([id, m]) => `<tr><td><b>${esc(m.name || id)}</b><div class="muted">${esc(ROLE[m.roles] || m.roles)}</div></td><td>${m.revoked ? '<span class="badge bad">đã thu hồi</span>' : online(live[id] || {}) ? '<span class="badge ok">đang bật</span>' : `<span class="badge">đang tắt</span>${m.seen ? "" : '<div class="muted">chưa từng kết nối</div>'}`}</td><td>${m.revoked ? "" : `<button class="btn small danger" data-revoke="${esc(id)}">Thu hồi</button>`}</td></tr>`).join("");
    overlay(`${fresh ? `<div class="card" style="border-color:var(--primary,#2563eb)"><b>Mã ghép nối cho máy "${esc(fresh.id)}"</b> — chỉ hiện một lần. Dán vào Video Factory trên máy đó: Cài đặt → Portal trên cloud → Mã ghép nối.<textarea id="vf-code" rows="4" readonly style="margin-top:8px;font-family:monospace;font-size:12px">${esc(fresh.code)}</textarea><div class="row" style="margin-top:8px"><button class="btn small primary" id="vf-copy">Chép mã</button><span class="muted">Ai có mã này là điều khiển được như máy đó: đừng gửi qua nơi công khai. Lộ thì bấm Thu hồi.</span></div></div>` : ""}
      <div class="table-wrap"><table><thead><tr><th>Máy</th><th>Trạng thái</th><th></th></tr></thead><tbody>${rows || '<tr><td colspan="3" class="muted">Chưa có máy nào.</td></tr>'}</tbody></table></div>
      <h3>Thêm máy</h3><div><label for="vf-mname">Tên máy</label><input id="vf-mname" placeholder="vd: may-4090"></div><div class="muted" style="margin-top:6px">Mỗi máy là một worker đầy đủ: viết kịch bản, dựng và đăng video. API key, file YouTube, đăng nhập Claude Code / Codex và đăng nhập kênh nó lấy từ server.</div>
      <div id="vf-merr" class="err"></div><div class="row" style="margin-top:10px"><button class="btn primary small" id="vf-madd">Tạo mã kết nối máy</button><button class="btn small" id="vf-mback">Quay lại</button><span></span></div>`);
    $("#vf-portal").onclick = async (e) => {
      const t = e.target;
      try {
        if (t.id === "vf-mback") return chooseWorker();
        if (t.id === "vf-copy") { await navigator.clipboard?.writeText($("#vf-code").value).catch(() => {}); $("#vf-code").select(); t.textContent = "Đã chép"; return; }
        if (t.dataset.revoke && confirm(`Thu hồi máy "${t.dataset.revoke}"? Nó mất quyền ngay: không nhận lệnh, không đọc được key nào nữa.`)) { await fn("revokeWorker", { id: t.dataset.revoke }); return machines(); }
        if (t.id === "vf-madd") {
          t.disabled = true;
          return machines(await pair($("#vf-mname").value));
        }
      } catch (err) { if ($("#vf-merr")) $("#vf-merr").textContent = err.message; t.disabled = false; }
    };
  }
  // A new machine: the server makes its key; the pairing code (shown once) carries everything the machine needs.
  async function pair(name) {
    const r = await fn("createWorker", { name, roles: "both" });
    const code = { db: C.databaseURL, bucket: C.firebase?.storageBucket || "", api_key: C.firebase?.apiKey || "", fn: fnBase(), uid: st.uid, worker: r.id, key: r.key, roles: r.roles, ...(C.pairingExtra || {}) };
    return { id: r.id, code: btoa(unescape(encodeURIComponent(JSON.stringify(code)))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "") };
  }
  function use(id, name) {
    st.worker = id; localStorage.setItem("vf-worker", id); localStorage.setItem("vf-mode", "remote");
    listen(); overlay(null); document.getElementById("vf-hub")?.remove(); readyOk();
    const view = $("#view");  // the loading state set at start ends when the app draws its first page
    if (view?.getAttribute("aria-busy")) { const mo = new MutationObserver(() => { mo.disconnect(); view.removeAttribute("aria-busy"); }); mo.observe(view, { childList: true }); }
    document.title = `${name || id} · Video Factory`;
    // A bar on top, in the middle: this is a machine being controlled live, and the way back to the admin pages
    const bar = document.createElement("div");
    bar.id = "vf-live";
    bar.style.cssText = "position:fixed;top:8px;left:50%;transform:translateX(-50%);z-index:9997;display:flex;align-items:center;gap:10px;padding:6px 8px 6px 14px;border-radius:999px;background:rgba(17,17,20,.92);color:#fff;box-shadow:0 4px 18px rgba(0,0,0,.35);border:1px solid rgba(239,68,68,.6);font-size:14px;backdrop-filter:blur(6px);max-width:calc(100vw - 16px);box-sizing:border-box;white-space:nowrap";
    bar.innerHTML = `<style>@keyframes vfpulse{0%{box-shadow:0 0 0 0 rgba(239,68,68,.7)}70%{box-shadow:0 0 0 8px rgba(239,68,68,0)}100%{box-shadow:0 0 0 0 rgba(239,68,68,0)}}#vf-live>*{flex:0 0 auto}#vf-live .vf-live-name{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis}@media(max-width:640px){#vf-live .vf-live-pre{display:none}#vf-live .vf-live-long{display:none}#vf-live{gap:8px;font-size:13px}}</style>
      <span style="width:9px;height:9px;border-radius:50%;background:#ef4444;animation:vfpulse 1.6s infinite"></span><b style="letter-spacing:.08em;color:#ef4444">LIVE</b>
      <span class="vf-live-name"><span class="vf-live-pre">Đang điều khiển máy </span><b>${esc(name || id)}</b></span>
      <button class="btn small primary" style="border-radius:999px">← <span class="vf-live-long">Về trang </span>Quản trị</button>`;
    const leaveLive = () => { localStorage.setItem("vf-mode", "hub"); let back = ""; try { back = sessionStorage.getItem("vf-back") || ""; sessionStorage.removeItem("vf-back"); } catch {} location.hash = back.startsWith("#/hub") ? back : ""; location.reload(); };
    bar.querySelector("button").onclick = leaveLive;
    // a hidden tab left on a machine's screen keeps costing: after 5 minutes hidden it goes back to the admin pages
    let hiddenAt = 0;
    document.addEventListener("visibilitychange", () => { hiddenAt = document.hidden ? Date.now() : 0; });
    setInterval(() => { if (hiddenAt && Date.now() - hiddenAt > 300000) leaveLive(); }, 30000);
    document.body.appendChild(bar);
    document.body.style.paddingTop = "44px";  // the app's own header stays visible under the bar
    setInterval(async () => { try { const w = await rest("GET", `${base()}/info`); banner(w && online({ info: w }) ? "" : "Máy worker đang tắt hoặc mất mạng. Các thao tác sẽ không được thực hiện cho tới khi nó bật lại."); } catch {} }, 45000);
  }
  // Ask one machine's own API (any machine, not only the one being controlled): the request goes into its
  // inbox and the answer is read back. Used by the admin pages for installs and a machine's task log.
  async function ask(worker, path, method = "GET", body, waitMs = 60000, extra = {}) {
    const id = "h" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
    const at = `workers/${encodeURIComponent(worker)}`;
    await rest("PUT", `${at}/req/${id}`, { method, path, ...(body === undefined ? {} : { body }), ...extra, ...whoSent(), at: SERVER_TIME });
    const end = Date.now() + waitMs;
    for (let wait = 400, failed = 0; Date.now() < end; wait = Math.min(2000, wait * 1.5)) {
      await new Promise((r) => setTimeout(r, wait));
      let r;  // one slow or dropped look is not the end of the wait; three in a row is
      try { r = await rest("GET", `${at}/res/${id}`); failed = 0; } catch (err) { if (++failed >= 3) throw err; continue; }
      if (r && r.status) {
        rest("DELETE", `${at}/res/${id}`).catch(() => {});
        let data; try { data = JSON.parse(r.body); } catch { data = {}; }
        if (r.status >= 400) throw new Error(typeof data.detail === "string" ? data.detail : `Lỗi ${r.status}`);
        return data;
      }
    }
    rest("DELETE", `${at}/req/${id}`).catch(() => {});
    throw new Error("Máy không trả lời. Kiểm tra máy còn bật và còn mạng.");
  }

  // The database locked for its cost (functions/cost.js): reads are refused everywhere; this says why, and opens it again.
  async function lockedNote() {
    try {
      const r = await net(root("vflock"));
      const l = r.ok ? await r.json() : null;
      if (!l) return false;
      overlay(`<div class="err" role="alert"><b>Database đang bị khoá</b> vì chi phí tháng ${esc(l.month)} đã tới ~${Number(l.month_vnd || 0).toLocaleString("vi-VN")} ₫ (giới hạn ${Number(l.limit || 0).toLocaleString("vi-VN")} ₫). Portal và các máy tạm ngừng; ngày 1 tháng sau tự mở lại.</div>
        <div class="row" style="margin-top:12px"><button class="btn primary" id="vf-unlock">Mở khoá ngay (Admin tổng)</button></div>`);
      $("#vf-unlock").onclick = async () => { try { await fn("costUnlock", {}); location.reload(); } catch (e) { alert(e.message); } };
      return true;
    } catch { return false; }
  }
  // ---------------------------------------------------------------- a tab nobody uses lets the database go
  // Every open tab keeps streams on the database (the jobs, the machines' heartbeats), and the database bills every byte
  // it sends. A tab hidden for 3 minutes, or left in view with nobody touching it for 15, goes to sleep: the page is
  // reloaded into a screen that opens no connection at all, and "Tiếp tục" brings it back. Never with a form being
  // filled or a dialog open (nothing typed is lost). Hidden: 3 minutes; in view with nobody touching it: 5.
  const SLEEP_HIDDEN = 3 * 60000, SLEEP_IDLE = 5 * 60000;
  let lastInput = Date.now(), hiddenSince = document.hidden ? Date.now() : 0;
  for (const ev of ["pointerdown", "keydown", "wheel", "touchstart", "scroll"]) addEventListener(ev, () => { lastInput = Date.now(); }, { passive: true, capture: true });
  document.addEventListener("visibilitychange", () => { hiddenSince = document.hidden ? Date.now() : 0; if (!document.hidden) lastInput = Date.now(); });
  const asleepNow = () => { try { return sessionStorage.getItem("vf-sleep") || ""; } catch { return ""; } };
  function goSleep(why) { try { sessionStorage.setItem("vf-sleep", why); } catch { return; } location.reload(); }
  setInterval(() => {
    if (!st.token || asleepNow()) return;
    const shown = (el) => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";   // on screen, not a hidden container
    const busyNow = (typeof window.VF_HUB?.dirty === "function" && window.VF_HUB.dirty()) || [...document.querySelectorAll("dialog[open], #vf-gate, [role=dialog][aria-modal=true], [role=alertdialog]")].some(shown);
    if (busyNow) return;
    if (hiddenSince && Date.now() - hiddenSince > SLEEP_HIDDEN) return goSleep("hidden");
    if (!hiddenSince && Date.now() - lastInput > SLEEP_IDLE) return goSleep("idle");
  }, 20000);
  function asleep(why) {
    document.title = "😤 Video Factory";
    document.getElementById("vf-splash")?.remove();   // the opening screen waits for a page that a sleeping tab never draws
    // the owner's companion, sulking because she was left alone (a picture of the portal itself: nothing is read from
    // the database while the tab sleeps)
    let pic = "";
    try { const m = window.VFWaifu?.current?.(); pic = m ? window.VFWaifu.srcOf(m) : ""; } catch { pic = ""; }
    const o = overlay(`<style>
        .vf-zz{display:flex;gap:18px;align-items:flex-end}
        .vf-zz-art{position:relative;flex:0 0 200px;height:310px;display:flex;align-items:flex-end;justify-content:center}
        .vf-zz-art img{max-height:100%;max-width:100%;object-fit:contain;filter:drop-shadow(0 0 14px rgba(239,68,68,.55)) drop-shadow(0 10px 20px rgba(0,0,0,.45));animation:vfmad 3.2s ease-in-out infinite;transform-origin:50% 100%}
        .vf-zz-art b{position:absolute;font-weight:900;line-height:1;pointer-events:none}
        .vf-zz-art .v1{left:18px;top:30px;font-size:38px;animation:vfvein 1.1s ease-in-out infinite}
        .vf-zz-art .v2{right:14px;top:62px;font-size:26px;animation:vfvein 1.1s ease-in-out .5s infinite}
        .vf-zz-art .p1{left:-6px;top:120px;font-size:26px;opacity:0;animation:vfpuff 2.6s ease-out infinite}
        .vf-zz-art .p2{right:-8px;top:128px;font-size:26px;opacity:0;animation:vfpuff 2.6s ease-out 1.3s infinite;transform:scaleX(-1)}
        @keyframes vfvein{0%,100%{transform:scale(.85);opacity:.75}50%{transform:scale(1.15);opacity:1}}
        @keyframes vfpuff{0%{opacity:0;translate:0 0}25%{opacity:1}100%{opacity:0;translate:0 -18px}}
        @keyframes vfmad{0%,82%,100%{transform:rotate(0)}85%{transform:rotate(-1.4deg)}88%{transform:rotate(1.4deg)}91%{transform:rotate(-1deg)}94%{transform:rotate(.8deg)}}
        .vf-zz-say{flex:1;min-width:0}
        .vf-zz-bubble{background:rgba(239,68,68,.12);border:2px solid rgba(239,68,68,.55);border-radius:18px;padding:14px 16px;margin-bottom:16px;font-size:17px;line-height:1.45}
        @media (max-width:560px){.vf-zz{flex-direction:column;align-items:center;text-align:center}.vf-zz-art{flex-basis:auto;height:240px;width:180px}}
        @media (prefers-reduced-motion:reduce){.vf-zz-art img,.vf-zz-art b{animation:none}.vf-zz-art .p1,.vf-zz-art .p2{opacity:.8}}
      </style>
      <div class="vf-zz">
        ${pic ? `<div class="vf-zz-art" aria-hidden="true"><img src="${esc(pic)}" alt=""><b class="v1">💢</b><b class="v2">💢</b><b class="p1">💨</b><b class="p2">💨</b></div>` : ""}
        <div class="vf-zz-say">
          <div class="vf-zz-bubble"><b>Hứ! Đạo diễn bỏ em một mình lâu thế à? 💢</b><br>Em tắt hết rồi đấy, không thèm chạy nữa!</div>
          <button class="btn primary" id="vf-wake">Dỗ em làm tiếp 🥺</button>
        </div>
      </div>`);
    // a plain dark room over the whole page, centred (the studio theme styles this box for its sign-in screen)
    o.style.setProperty("background", "radial-gradient(1100px 560px at 50% 110%, rgba(239,68,68,.18), transparent 60%), #0b0712", "important");
    o.style.setProperty("place-items", "center", "important");
    const card = o.querySelector(".card"); if (card) { card.style.maxWidth = "600px"; card.querySelector("h2")?.remove(); }
    $("#vf-wake").onclick = () => { try { sessionStorage.removeItem("vf-sleep"); } catch {} location.reload(); };
    $("#vf-wake").focus();
  }

  async function start() {
    if (!C.databaseURL) return overlay('<div class="err">Thiếu cấu hình: sửa file portal-config.js (xem hướng dẫn trong portal/README.md).</div>');
    if (asleepNow()) return asleep(asleepNow());   // asleep: no sign-in, no stream, no read
    busy();  // the page's own frame shows it is loading from the first moment, whatever the network does
    if (C.test) { st.uid = C.test.uid; st.token = C.test.token; return goHome(); }  // local testing without Firebase sign-in
    firebase.initializeApp(C.firebase);
    firebase.auth().onAuthStateChanged((user) => {
      if (!user) {
        // signed out (by hand or by the owner): the session is over. The day's robot check and its look are forgotten, so the
        // next sign-in plays it again; the opening screen and the other once-a-session things come back too.
        try { for (let i = localStorage.length - 1; i >= 0; i--) { const k = localStorage.key(i); if (k && k.startsWith("vf-gate1-")) localStorage.removeItem(k); } sessionStorage.clear(); } catch (e) {}
        overlay('<div class="muted">Đăng nhập để điều khiển các máy worker của bạn.</div><div class="row" style="margin-top:12px"><button class="btn primary" id="vf-login">Đăng nhập bằng Google</button><span></span></div><div id="vf-login-err" class="err"></div>');
        $("#vf-login").onclick = () => firebase.auth().signInWithPopup(new firebase.auth.GoogleAuthProvider()).catch((e) => { $("#vf-login-err").textContent = e.message; });
        return;
      }
      enter(user);
    });
    document.addEventListener("click", (e) => { if (e.target.id === "vf-out") firebase.auth().signOut(); });
  }
  const SKEL = '<div class="ld-tag" role="status">Đang tải…</div><div class="ld-skel skeleton" style="height:120px"></div><div class="ld-skel skeleton" style="height:240px"></div>';
  function busy() { const v = $("#view"); if (v && !v.children.length) { v.setAttribute("aria-busy", "true"); v.innerHTML = SKEL; } }
  // Something failed before the first page could be drawn: say what in plain words and offer another try (never a blank page).
  function failed(msg, again, extra = "") {
    overlay(`<div class="err" role="alert">${esc(msg || "Không mở được portal.")}</div>${extra}<div class="row" style="margin-top:12px"><button class="btn primary small" id="vf-retry">Thử lại</button>${window.firebase ? '<button class="btn small" id="vf-out">Đăng xuất</button>' : ""}<span></span></div>`);
    $("#vf-retry").onclick = () => { overlay('<div class="muted" role="status">Đang thử lại…</div>'); again(); };
    $("#vf-retry").focus();
  }
  const goHome = async () => { if (await lockedNote()) return; return home().catch((e) => failed(e.message, goHome)); };   // a locked database says so first
  async function enter(user) {
      let who;
      // Whose portal this is: the owner's own, or (for a member) the owner who added this email. Anyone else: nothing.
      // A network failure is not "no access": it is said as such, with a way to try again.
      try { st.token = await user.getIdToken(); who = await access(user); }
      catch (e) { return failed(e.message, () => enter(user)); }
      if (!who) {
        overlay(`<div class="err" style="font-size:16px">Tài khoản <b>${esc(user.email || user.uid)}</b> chưa được cấp quyền dùng portal này.</div><p class="muted">Nhờ chủ portal thêm email này vào trang <b>Người quản trị</b>, rồi tải lại trang.</p><div class="row"><button class="btn small" id="vf-out">Đăng xuất</button><span></span></div>`);
        return;
      }
      st.uid = who.uid; st.role = who.role; st.email = user.email || "";
      clearInterval(enter.timer);
      enter.timer = setInterval(async () => { try { st.token = await user.getIdToken(true); } catch { return; } if (st.worker) listen(); window.VF_HUB?.retoken?.(); syncClock(); }, 45 * 60000);  // sign-in tokens last an hour: open streams start again with the new one
      const open = () => home().catch((e) => failed(e.message, open, `<p class="muted">Mã chủ sở hữu của bạn: <span style="user-select:all">${esc(user.uid)}</span></p>`));
      open();
  }
  async function access(user) {
    // "not allowed" (401 / 403) is an answer; anything else that is not a clean answer is a failure to be shown, not a refusal
    const get = async (path) => { const r = await net(root(path)); if (r.ok) return r.json(); if (r.status === 401 || r.status === 403) return null; throw new Error(`Server trả lời lỗi ${r.status}. Thử lại sau ít phút.`); };
    if ((await get(`vfo/${encodeURIComponent(user.uid)}`)) === true) return { uid: user.uid, role: "owner" };
    const ek = String(user.email || "").toLowerCase().replace(/\./g, ",");
    const owner = ek ? await get(`vfmember/${encodeURIComponent(ek)}`) : null;
    return typeof owner === "string" && owner ? { uid: owner, role: "member" } : null;
  }
  // Where a signed-in owner lands: back on the machine they were controlling (if it is still on), else the admin pages.
  async function home() {
    await syncClock();  // before the first "is this machine on?"
    // a machine's own screen is never reopened by itself (after a reload or a new portal version): it costs database
    // money for as long as it is open, so it is opened only when the owner asks
    localStorage.setItem("vf-mode", "hub");
    overlay(null);
    if (window.VF_HUB) return window.VF_HUB.open();
    return chooseWorker();
  }
  window.VF_REMOTE = {
    api, ready, fileUrl, uid: () => st.uid, switchWorker: () => { chooseWorker.manual = true; chooseWorker(); }, machines, signOut: () => window.firebase?.auth().signOut(),
    takeOpen: () => { const v = +localStorage.getItem("vf-open") || 0; localStorage.removeItem("vf-open"); return v; },
    // for the admin pages (hub.js)
    rest, storagePut, storageDel, db: (method, path, data, ms) => net(root(path), { method, body: data === undefined ? undefined : JSON.stringify(data) }, ms).then(async (r) => { if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Không có quyền (phiên đăng nhập hết hạn?)" : `Lỗi ${r.status}`); return r.json(); }),
    stream: (path, query = "") => new EventSource(url(path) + (query ? "&" + query : "")),
    fn, fnBase, pair, ask, online, now, banner, workersLite,
    // a picture of a machine's video for the admin pages: a link that works here (a small copy inline, or Storage)
    askFile: (worker, path, small = true) => ask(worker, path, "GET", undefined, 180000, { want: "file", small: !!small, inline: !!small }).then((d) => d.url), role: () => st.role || "owner", email: () => st.email || "",
    enter: (worker, name, openVideo) => {
      return banner("Màn hình của máy chỉ mở trên chính máy đó (bấm Xem để lấy link).");   // never through the portal any more
      if (openVideo) localStorage.setItem("vf-open", String(openVideo));
      use(worker, name);
    },
    test: !!C.test,
  };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", start) : start();

  // A new portal was deployed: this page reloads itself (build.py writes /version.json and the page's own mark). Never in the
  // middle of something: with a form half filled, a dialog open or the robot check on screen it asks with a bar instead.
  const BUILD = document.querySelector('meta[name="vf-build"]')?.content || "";
  let buildAt = 0, buildBar = null;
  async function checkBuild() {
    if (!BUILD || document.hidden || Date.now() - buildAt < 120000) return;
    buildAt = Date.now();
    let next = "";
    try { next = (await (await fetch(`/version.json?t=${Date.now()}`, { cache: "no-store" })).json()).build || ""; } catch { return; }
    if (!next || next === BUILD) return;
    const busy = (typeof window.VF_HUB?.dirty === "function" && window.VF_HUB.dirty()) || document.querySelector("dialog[open], #vf-gate, #md-modal, #av-pick, #vf-pick, .op");
    if (!busy) { try { sessionStorage.setItem("vf-splash-seen", "1"); } catch {} location.reload(); return; }
    if (buildBar) return;
    buildBar = document.createElement("div");
    buildBar.setAttribute("role", "status");
    buildBar.style.cssText = "position:fixed;left:50%;bottom:16px;translate:-50% 0;z-index:10002;display:flex;gap:10px;align-items:center;padding:10px 14px;border-radius:12px;background:#17111f;color:#fff;border:2px solid #ff4fa3;box-shadow:4px 4px 0 #ff4fa3;font:600 14px system-ui,sans-serif";
    buildBar.innerHTML = 'Đã có bản portal mới. <button type="button" class="btn small primary">Tải lại</button>';
    buildBar.querySelector("button").onclick = () => location.reload();
    document.body.append(buildBar);
  }
  document.addEventListener("visibilitychange", checkBuild);
  addEventListener("focus", checkBuild);
  setInterval(checkBuild, 180000);
})();
