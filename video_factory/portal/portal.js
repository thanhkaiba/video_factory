// Video Factory portal: the same screens as the local app, talking to a worker through Firebase.
// The page writes each request into the owner's branch of the Realtime Database; the worker answers there.
// Loaded before app.js, which calls window.VF_REMOTE.api() instead of its own server when this is present.
(() => {
  const C = window.VF_PORTAL || {};
  const st = { token: "", uid: "", worker: "", pending: new Map(), es: null, files: new Map() };
  let readyOk;
  const ready = new Promise((r) => (readyOk = r));
  const $ = (s) => document.querySelector(s);
  const url = (p) => `${C.databaseURL.replace(/\/$/, "")}/vf/${encodeURIComponent(st.uid)}/${p}.json?auth=${encodeURIComponent(st.token)}`;
  async function rest(method, p, data) {
    const r = await fetch(url(p), { method, body: data === undefined ? undefined : JSON.stringify(data) });
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Phiên đăng nhập hết hạn hoặc tài khoản này không có quyền." : `Không ghi được yêu cầu (${r.status}).`);
    return r.json();
  }
  const base = () => `workers/${st.worker}`;

  function listen() {
    st.es?.close();
    st.es = new EventSource(url(`${base()}/res`));
    const take = (id, r) => { const p = st.pending.get(id); if (p && r && r.status) { st.pending.delete(id); p(r); rest("DELETE", `${base()}/res/${id}`).catch(() => {}); } };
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

  async function call(req, waitMs = 150000) {
    // The id is made here and the answer is awaited before the request is written: a fast worker can
    // answer before the write call itself returns.
    const name = "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    const answer = new Promise((resolve, reject) => {
      const t = setTimeout(() => { st.pending.delete(name); rest("DELETE", `${base()}/req/${name}`).catch(() => {}); reject(new Error("Worker không trả lời. Kiểm tra máy worker còn bật và còn mạng.")); }, waitMs);
      st.pending.set(name, (r) => { clearTimeout(t); resolve(r); });
    });
    try { await rest("PUT", `${base()}/req/${name}`, { ...req, at: Date.now() }); } catch (e) { st.pending.delete(name); throw e; }
    return answer;
  }

  const b64 = (file) => new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result).split(",")[1]); fr.onerror = rej; fr.readAsDataURL(file); });
  async function api(path, method = "GET", body) {
    await ready;
    const req = { method, path };
    if (body instanceof FormData) {
      req.body = {}; req.files = []; let size = 0;
      for (const [k, v] of body.entries()) {
        if (v instanceof File) { size += v.size; if (size > 6e6) throw new Error("File quá lớn để gửi qua portal (tối đa khoảng 6 MB). Thao tác này hãy làm trên máy worker."); req.files.push({ field: k, name: v.name, type: v.type, data: await b64(v) }); }
        else req.body[k] = v;
      }
    } else if (body !== undefined) req.body = body;
    const r = await call(req);
    let data; try { data = JSON.parse(r.body); } catch { data = {}; }
    if (r.status >= 400) { const d = data.detail; throw new Error(typeof d === "string" ? d : d ? JSON.stringify(d).slice(0, 200) : `Lỗi ${r.status}`); }
    return data;
  }

  // Pictures, sounds and videos live on the worker: every /files/... address on the page is swapped for one that works here.
  function fileUrl(path) {
    if (!st.files.has(path)) st.files.set(path, ready.then(() => call({ method: "GET", path, want: "file" }, 900000)).then((r) => { const d = JSON.parse(r.body); if (r.status >= 400) throw new Error(d.detail); return d.url; }).catch((e) => { st.files.delete(path); throw e; }));
    return st.files.get(path);
  }
  function swap(el) {
    for (const attr of ["src", "href", "poster"]) {
      const v = el.getAttribute?.(attr);
      if (v && v.startsWith("/files/") && el.dataset.vfFrom !== v) {
        el.dataset.vfFrom = v;
        if (attr === "src" && el.tagName === "VIDEO") el.removeAttribute("src");
        fileUrl(v).then((u) => { if (el.dataset.vfFrom === v) el.setAttribute(attr, u); }).catch(() => {});
      }
    }
  }
  new MutationObserver((muts) => { for (const m of muts) { if (m.type === "attributes") swap(m.target); m.addedNodes?.forEach((n) => { if (n.nodeType === 1) { swap(n); n.querySelectorAll?.("[src^='/files/'],[href^='/files/'],[poster^='/files/']").forEach(swap); } }); } })
    .observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["src", "href", "poster"] });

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
  const online = (w) => Date.now() - ((w.info || {}).at || 0) < 100000;

  async function chooseWorker() {
    const all = (await rest("GET", "workers")) || {};
    const list = Object.entries(all).map(([id, w]) => ({ id, ...(w.info || {}), on: online(w) }));
    const saved = localStorage.getItem("vf-worker");
    const pick = list.find((w) => w.id === saved && w.on) || (list.filter((w) => w.on).length === 1 ? list.find((w) => w.on) : null);
    if (pick && !chooseWorker.manual) return use(pick.id, pick.name);
    chooseWorker.manual = false;
    overlay(list.length ? `<div class="muted">Chọn máy worker để điều khiển:</div>${list.map((w) => `<button class="btn ${w.on ? "primary" : ""}" data-w="${esc(w.id)}" ${w.on ? "" : "disabled"} style="display:block;width:100%;margin-top:8px;text-align:left">${esc(w.name || w.id)} — ${w.on ? `đang bật${w.working ? ", đang dựng video" : ""}${w.queued ? `, ${w.queued} video chờ` : ""}` : "đang tắt"}</button>`).join("")}<div class="row" style="margin-top:12px"><button class="btn small" id="vf-again">Tải lại</button><span></span></div>`
      : `<div class="muted">Chưa có máy worker nào kết nối với tài khoản này.</div><p>Trên máy worker, mở Video Factory → Cài đặt → mục <b>Portal trên cloud</b>, nhập mã chủ sở hữu sau rồi bật kết nối:</p><pre class="log" style="user-select:all">${esc(st.uid)}</pre><div class="row"><button class="btn small" id="vf-again">Tải lại</button><span></span></div>`);
    $("#vf-portal").onclick = (e) => { const w = e.target.closest("[data-w]"); if (w) use(w.dataset.w, w.textContent); if (e.target.id === "vf-again") chooseWorker(); };
  }
  function use(id, name) {
    st.worker = id; localStorage.setItem("vf-worker", id);
    listen(); overlay(null); readyOk();
    document.title = `${name || id} · Video Factory`;
    setInterval(async () => { try { const w = await rest("GET", `${base()}/info`); banner(w && Date.now() - (w.at || 0) < 100000 ? "" : "Máy worker đang tắt hoặc mất mạng. Các thao tác sẽ không được thực hiện cho tới khi nó bật lại."); } catch {} }, 45000);
  }

  async function start() {
    if (!C.databaseURL) return overlay('<div class="err">Thiếu cấu hình: sửa file portal-config.js (xem hướng dẫn trong portal/README.md).</div>');
    if (C.test) { st.uid = C.test.uid; st.token = C.test.token; return chooseWorker(); }  // local testing without Firebase sign-in
    firebase.initializeApp(C.firebase);
    firebase.auth().onAuthStateChanged(async (user) => {
      if (!user) {
        overlay('<div class="muted">Đăng nhập để điều khiển các máy worker của bạn.</div><div class="row" style="margin-top:12px"><button class="btn primary" id="vf-login">Đăng nhập bằng Google</button><span></span></div><div id="vf-login-err" class="err"></div>');
        $("#vf-login").onclick = () => firebase.auth().signInWithPopup(new firebase.auth.GoogleAuthProvider()).catch((e) => { $("#vf-login-err").textContent = e.message; });
        return;
      }
      st.uid = user.uid; st.token = await user.getIdToken();
      setInterval(async () => { st.token = await user.getIdToken(true); if (st.worker) listen(); }, 45 * 60000);  // sign-in tokens last an hour
      chooseWorker().catch((e) => overlay(`<div class="err">${esc(e.message)}</div><p class="muted">Mã chủ sở hữu của bạn: <span style="user-select:all">${esc(user.uid)}</span></p><div class="row"><button class="btn small" id="vf-out">Đăng xuất</button><span></span></div>`));
    });
    document.addEventListener("click", (e) => { if (e.target.id === "vf-out") firebase.auth().signOut(); });
  }
  window.VF_REMOTE = { api, ready, fileUrl, uid: () => st.uid, switchWorker: () => { chooseWorker.manual = true; chooseWorker(); }, signOut: () => window.firebase?.auth().signOut() };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", start) : start();
})();
