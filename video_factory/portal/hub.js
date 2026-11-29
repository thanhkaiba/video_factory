// Video Factory portal: the admin pages. Channels, the video queue and the API keys live on the server, so
// these pages work with no machine switched on. Machines (workers) take the videos of the channels they are
// allowed and able to make; a machine's own screens (review a script, approve a video) are one click away.
//
// Loaded after app.js: it reuses that file's form fields (CH_FIELDS, field) and status names (STATUS, STAGE).
(() => {
  const R = () => window.VF_REMOTE;
  const H = { page: "videos", reg: {}, workers: {}, channels: {}, jobs: {}, cat: null, keys: {}, detail: "", edit: null, es: null, busy: false, filter: { ch: "", st: "" }, tasks: {} };
  const q = (s) => document.querySelector("#vf-hub " + s);
  const qa = (s) => [...document.querySelectorAll("#vf-hub " + s)];
  const e = (s) => esc(s);  // app.js
  const now = () => Date.now();
  const ago = (t) => { if (!t) return ""; const s = Math.max(0, Math.round((now() - t) / 1000)); return s < 5 ? "vừa xong" : s < 60 ? `${s} giây trước` : s < 3600 ? `${Math.round(s / 60)} phút trước` : s < 86400 ? `${Math.round(s / 3600)} giờ trước` : new Date(t).toLocaleDateString("vi-VN"); };
  const slug = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "kenh";
  const say = (msg, bad) => (typeof toast === "function" ? toast(msg, 4000, bad) : alert(msg));
  const run = async (f, ok) => { try { await f(); if (ok) say(ok); } catch (err) { say(err.message || String(err), true); } };
  const cfgOf = (c) => { try { return { ...(H.cat?.channel_defaults || {}), ...JSON.parse(c.config || "{}") }; } catch { return { ...(H.cat?.channel_defaults || {}) }; } };

  // ---------------------------------------------------------------- data
  const live = (id) => { const w = H.workers[id]; return !!w && R().online(w); };
  const wname = (id) => H.reg[id]?.name || H.workers[id]?.info?.name || id || "";
  const machines = () => Object.keys({ ...H.reg, ...H.workers }).filter((id) => !H.reg[id]?.revoked && (H.reg[id] || H.workers[id]?.info)).sort();
  const fitOf = (wid, key) => H.workers[wid]?.fit?.[key];
  function stateOf(id) {
    if (H.reg[id]?.revoked) return ["Đã thu hồi", "bad"];
    const w = H.workers[id];
    if (!w || !live(id)) return ["Tắt", ""];
    const i = w.info || {};
    if (i.state === "setup") return [`Đang cài đặt${i.task ? ": " + i.task : ""}`, "warn"];
    if (i.state === "busy") return [i.doing ? `Đang làm: ${i.doing.title || "video"} (${STAGE[i.doing.stage] || i.doing.stage || "bắt đầu"} ${Math.round((i.doing.progress || 0) * 100)}%)` : `Bận (${i.queued || 0} video chờ)`, "run"];
    return ["Sẵn sàng", "ok"];
  }
  async function loadWorkers() {
    const [reg, workers] = await Promise.all([R().db("GET", `vfk/${encodeURIComponent(R().uid())}`).catch(() => ({})), R().rest("GET", "workers").catch(() => ({}))]);
    H.reg = reg || {}; H.workers = workers || {};
  }
  async function loadChannels() { H.channels = (await R().rest("GET", "channels")) || {}; }
  async function loadCatalog() {
    const c = await R().rest("GET", "hub/catalog").catch(() => null);
    try { H.cat = c?.data ? JSON.parse(c.data) : null; } catch { H.cat = null; }
  }
  async function bump() { await R().rest("PUT", "hub/rev", now()); }
  function listenJobs() {
    H.es?.close();
    H.es = R().stream("hub/jobs", 'orderBy="$key"&limitToLast=300');
    const on = (ev) => {
      const m = JSON.parse(ev.data);
      if (!m) return;
      const parts = m.path.split("/").filter(Boolean);
      if (!parts.length) H.jobs = ev.type === "patch" ? { ...H.jobs, ...(m.data || {}) } : m.data || {};
      else if (parts.length === 1) { if (m.data === null) delete H.jobs[parts[0]]; else H.jobs[parts[0]] = ev.type === "patch" ? { ...(H.jobs[parts[0]] || {}), ...m.data } : m.data; }
      else { const j = (H.jobs[parts[0]] = H.jobs[parts[0]] || {}); if (m.data === null) delete j[parts[1]]; else j[parts[1]] = m.data; }
      for (const k of Object.keys(H.jobs)) if (!H.jobs[k]) delete H.jobs[k];
      if (H.page === "videos") drawJobs();
    };
    H.es.addEventListener("put", on); H.es.addEventListener("patch", on);
    H.es.onerror = () => {
      R().banner("Mất kết nối tới server, đang thử lại…");
      if (H.es.readyState === 2) setTimeout(() => { if (H.es?.readyState === 2) listenJobs(); }, 5000);  // closed for good (sign-in refused): open again
    };
    H.es.onopen = () => R().banner("");
  }

  // ---------------------------------------------------------------- frame
  const PAGES = { videos: "Video", channels: "Kênh", machines: "Máy", keys: "Key & provider", admins: "Người quản trị" };
  function frame() {
    let box = document.getElementById("vf-hub");
    if (!box) {
      box = document.createElement("div"); box.id = "vf-hub";
      box.style.cssText = "position:fixed;inset:0;z-index:9990;overflow:auto;background:var(--bg,#f6f6f7)";
      document.body.appendChild(box);
      const css = document.createElement("style");  // the app's rows stretch every child; here buttons and titles keep their size
      css.textContent = "#vf-hub .row>.btn,#vf-hub .row>select,#vf-hub .row>h2,#vf-hub .row>h3,#vf-hub .row>.badge,#vf-hub .row>input[type=checkbox]{flex:0 0 auto}#vf-hub .row>.muted{flex:1 1 220px}#vf-hub tr.click{cursor:pointer}";
      document.head.appendChild(css);
    }
    box.innerHTML = `<div style="max-width:1200px;margin:0 auto;padding:14px 16px 60px">
      <div class="row" style="align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px"><h2 style="margin:0 12px 0 0">Video Factory · Quản trị</h2>
        ${Object.entries(PAGES).map(([k, t]) => `<button class="btn small ${H.page === k ? "primary" : ""}" data-page="${k}">${t}</button>`).join("")}
        <span class="spacer" style="flex:1"></span><span class="muted" id="hub-sum"></span><span class="muted" title="Tài khoản đang đăng nhập">${e(R().email())}${R().role() === "member" ? ' <span class="badge">người quản trị</span>' : ""}</span><button class="btn small" id="vf-out">Đăng xuất</button></div>
      <div id="hub-main"></div></div>`;
    box.onclick = (ev) => { const p = ev.target.closest("[data-page]"); if (p) go(p.dataset.page); };
    summary();
  }
  function summary() {
    const ids = machines(), on = ids.filter(live);
    const el = q("#hub-sum"); if (el) el.textContent = `${on.length}/${ids.length} máy đang bật · ${on.filter((id) => H.workers[id]?.info?.state === "available").length} rảnh`;
  }
  function go(page, arg) { H.page = page; H.detail = page === "machines" ? arg || "" : ""; H.edit = page === "channels" ? arg ?? null : null; frame(); draw(); }
  function draw() { ({ videos: drawVideos, channels: drawChannels, machines: drawMachines, keys: drawKeys, admins: drawAdmins })[H.page](); }
  const main = () => q("#hub-main");
  const noCat = () => (H.cat ? "" : `<div class="card"><b>Chưa có danh mục lựa chọn.</b> <span class="muted">Danh sách ngôn ngữ, giọng đọc, model ảnh... do máy worker gửi lên lần đầu nó kết nối. Ghép và bật ít nhất một máy (trang Máy), chờ khoảng một phút rồi tải lại.</span></div>`);

  // ---------------------------------------------------------------- videos
  const JOB = { queued: ["Chờ máy nhận", ""], claimed: ["Máy vừa nhận", "run"], waiting: ["Trong hàng đợi của máy", "run"], done: ["Xong", "ok"] };
  const jobLabel = (j) => { const [t, c] = JOB[j.status] || STATUS[j.status] || [j.status || "?", ""]; return `<span class="badge ${c}">${e(t)}${j.status === "running" && j.stage ? ` · ${e(STAGE[j.stage] || j.stage)} ${Math.round((j.progress || 0) * 100)}%` : ""}</span>`; };
  const GROUPS = { active: ["queued", "claimed", "waiting", "running", "uploading"], review: ["script_review", "refs", "review"], done: ["scheduled", "published", "done"], bad: ["error", "cancelled"] };
  function drawVideos() {
    const chans = Object.entries(H.channels).filter(([, c]) => c && c.name).sort((a, b) => a[1].name.localeCompare(b[1].name));
    main().innerHTML = `${noCat()}<div class="card"><h3 style="margin-top:0">Thêm video</h3>
      ${chans.length ? `<div class="grid">
        <div><label>Kênh</label><select id="nv-ch">${chans.map(([k, c]) => `<option value="${e(k)}" ${H.filter.ch === k ? "selected" : ""}>${e(c.name)}</option>`).join("")}</select><div class="muted" id="nv-fit"></div></div>
        <div class="wide"><label id="nv-tl">Chủ đề (mỗi dòng một video)</label><textarea id="nv-topics" rows="3" placeholder="Để trống và điền số bên dưới để AI tự chọn chủ đề theo kênh"></textarea></div>
        <div><label id="nv-al">Thêm video AI tự chọn chủ đề</label><input id="nv-auto" type="number" min="0" max="20" value="0"></div>
        <div><label>Ghi chú cho AI (không bắt buộc)</label><input id="nv-notes"></div></div>
        <div class="row" style="margin-top:10px"><button class="btn primary" id="nv-add">Đưa vào hàng đợi</button><span class="muted">Máy nào được phép chạy kênh, đủ điều kiện và đang rảnh sẽ tự nhận.</span></div>`
        : `<div class="row"><span class="muted">Chưa có kênh nào trên server.</span><button class="btn small primary" data-page="channels">Tạo hoặc lấy kênh</button></div>`}</div>
      <div class="card"><div class="row" style="gap:8px;flex-wrap:wrap;align-items:center"><h3 style="margin:0">Hàng đợi chung</h3>
        <select id="jf-ch" style="max-width:220px"><option value="">Mọi kênh</option>${chans.map(([k, c]) => `<option value="${e(k)}" ${H.filter.ch === k ? "selected" : ""}>${e(c.name)}</option>`).join("")}</select>
        <select id="jf-st" style="max-width:200px">${[["", "Mọi trạng thái"], ["active", "Đang chờ / đang làm"], ["review", "Chờ bạn duyệt"], ["done", "Đã đăng / xong"], ["bad", "Lỗi / đã huỷ"]].map(([v, t]) => `<option value="${v}" ${H.filter.st === v ? "selected" : ""}>${t}</option>`).join("")}</select>
        <span style="flex:1"></span><button class="btn small" id="jf-clean">Ẩn video đã đăng / đã huỷ</button></div><div id="jobs" style="margin-top:8px"></div></div>`;
    const sel = q("#nv-ch");
    const hint = () => {
      if (!sel) return;
      const c = H.channels[sel.value], cfg = cfgOf(c || {}), type = cfg.content_type;
      q("#nv-tl").textContent = type === "vietsub" ? "Link video nguồn (mỗi dòng một video; để trống = quét nguồn của kênh)" : type === "book" ? "Chủ đề (để trống: lấy các tập tiếp theo trong kế hoạch)" : "Chủ đề (mỗi dòng một video)";
      q("#nv-al").textContent = type === "vietsub" ? "Quét nguồn, lấy thêm bao nhiêu video mới" : type === "book" ? "Thêm bao nhiêu tập tiếp theo" : "Thêm video AI tự chọn chủ đề";
      const ok = machines().filter((id) => (!c?.workers || c.workers[id]) && fitOf(id, sel.value)?.ok);
      q("#nv-fit").innerHTML = ok.length ? `Máy chạy được: ${ok.map((id) => `${e(wname(id))}${live(id) ? "" : " (tắt)"}`).join(", ")}` : '<span class="err">Chưa có máy nào đủ điều kiện chạy kênh này (xem trang Máy).</span>';
    };
    if (sel) { sel.onchange = hint; hint(); }
    q("#nv-add")?.addEventListener("click", () => run(async () => {
      const key = sel.value, c = H.channels[key], type = cfgOf(c).content_type;
      const topics = q("#nv-topics").value.split("\n").map((s) => s.trim()).filter(Boolean), auto = Math.max(0, Math.min(20, +q("#nv-auto").value || 0)), notes = q("#nv-notes").value.trim();
      const base = { channel: key, q: key, notes, status: "queued", by: "portal" };
      const add = (x) => R().rest("POST", "hub/jobs", { ...base, kind: "video", topic: "", created: now(), updated: now(), ...x });
      for (const t of topics) await add({ topic: t });
      if (auto && type === "vietsub") await add({ kind: "crawl", count: auto, topic: `Quét nguồn lấy ${auto} video mới` });
      else for (let i = 0; i < auto; i++) await add({});
      if (!topics.length && !auto) throw new Error(type === "vietsub" ? "Dán link video, hoặc điền số video cần quét." : "Gõ chủ đề, hoặc điền số video để AI tự chọn.");
      q("#nv-topics").value = ""; q("#nv-auto").value = 0;
    }, "Đã đưa vào hàng đợi."));
    q("#jf-ch").onchange = (ev) => { H.filter.ch = ev.target.value; drawJobs(); };
    q("#jf-st").onchange = (ev) => { H.filter.st = ev.target.value; drawJobs(); };
    q("#jf-clean").onclick = () => run(async () => { for (const [id, j] of Object.entries(H.jobs)) if (!j.hidden && ["published", "cancelled", "done"].includes(j.status)) await R().rest("PATCH", `hub/jobs/${id}`, { hidden: true }); });
    drawJobs();
  }
  function drawJobs() {
    const box = q("#jobs");
    if (!box) return;
    summary();
    const list = Object.entries(H.jobs).filter(([, j]) => j && !j.hidden && !j.moved && (!H.filter.ch || j.channel === H.filter.ch) && (!H.filter.st || GROUPS[H.filter.st].includes(j.status)))
      .sort((a, b) => (b[1].created || 0) - (a[1].created || 0));
    if (!list.length) { box.innerHTML = '<div class="muted">Không có video nào.</div>'; return; }
    box.innerHTML = `<div class="table-wrap"><table><thead><tr><th>Video</th><th>Kênh</th><th>Trạng thái</th><th>Máy</th><th>Cập nhật</th><th></th></tr></thead><tbody>${list.map(([id, j]) => {
      const where = j.worker ? `${e(wname(j.worker))}${live(j.worker) ? "" : ' <span class="muted">(tắt)</span>'}` : '<span class="muted">—</span>';
      const acts = [];
      if (j.worker && j.local_id) acts.push(`<button class="btn small ${["script_review", "refs", "review"].includes(j.status) ? "primary" : ""}" data-open="${e(id)}" ${live(j.worker) ? "" : "disabled title=\"Máy đang tắt\""}>Mở</button>`);
      if (j.status === "queued") acts.push(`<button class="btn small" data-del="${e(id)}">Huỷ</button>`);
      const stuck = j.status === "claimed" && now() - (j.claimed || j.updated || 0) > 15 * 60000;
      if (["error", "cancelled"].includes(j.status) || stuck) {
        if (j.worker && j.local_id && !stuck) acts.push(`<button class="btn small" data-retry="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Thử lại trên máy đó</button>`);
        if (j.kind !== "crawl") acts.push(`<button class="btn small" data-move="${e(id)}">Giao máy khác</button>`);
      }
      if (["running", "waiting", "claimed"].includes(j.status) && j.worker && j.local_id) acts.push(`<button class="btn small danger" data-cancel="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Huỷ</button>`);
      if (j.status !== "queued") acts.push(`<button class="btn small" data-hide="${e(id)}" title="Ẩn khỏi danh sách (video vẫn nằm trên máy)">Ẩn</button>`);
      return `<tr><td><b>${e(j.title || j.topic || (j.kind === "crawl" ? "Quét nguồn" : "(AI tự chọn chủ đề)"))}</b>${j.error ? `<div class="err" style="font-size:12px">${e(j.error.slice(0, 200))}</div>` : ""}${j.youtube_id ? `<div><a href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener">YouTube</a></div>` : ""}</td>
        <td>${e(H.channels[j.channel]?.name || j.channel || "(không rõ)")}</td><td>${jobLabel(j)}</td><td>${where}</td><td class="muted">${ago(j.updated || j.created)}</td><td><div class="row" style="gap:4px;flex-wrap:wrap">${acts.join("")}</div></td></tr>`;
    }).join("")}</tbody></table></div>`;
    box.onclick = (ev) => {
      const t = ev.target.closest("button"); if (!t) return;
      const id = t.dataset.open || t.dataset.del || t.dataset.retry || t.dataset.move || t.dataset.cancel || t.dataset.hide, j = H.jobs[id];
      if (!j) return;
      if (t.dataset.open) return R().enter(j.worker, wname(j.worker), j.local_id);
      if (t.dataset.del) return run(() => R().rest("DELETE", `hub/jobs/${id}`), "Đã huỷ.");
      if (t.dataset.hide) return run(() => R().rest("PATCH", `hub/jobs/${id}`, { hidden: true }));
      if (t.dataset.retry) return run(() => R().ask(j.worker, `/api/videos/${j.local_id}/retry`, "POST", {}), "Máy đó làm lại video (giữ phần đã xong).");
      if (t.dataset.cancel && confirm("Huỷ video này trên máy đang làm?")) return run(() => R().ask(j.worker, `/api/videos/${j.local_id}/cancel`, "POST", {}), "Đã gửi lệnh huỷ.");
      if (t.dataset.move) return run(async () => {  // a fresh job any allowed machine can take; the old one stays on its machine, out of the list
        const r = await R().rest("POST", "hub/jobs", { channel: j.channel, q: j.channel, topic: j.topic || "", notes: j.notes || "", kind: j.kind || "video", status: "queued", by: "portal", created: now(), updated: now(),
          ...(j.source ? { source: j.source } : {}), ...(j.episode ? { episode: j.episode } : {}) });
        await R().rest("PATCH", `hub/jobs/${id}`, { moved: r.name });
      }, "Đã đưa lại vào hàng đợi chung.");
    };
  }

  // ---------------------------------------------------------------- channels
  function drawChannels() {
    if (H.edit !== null) return channelForm(H.edit);
    const list = Object.entries(H.channels).filter(([, c]) => c && c.name).sort((a, b) => a[1].name.localeCompare(b[1].name));
    const label = (sel, v) => (sel.split("|").map((o) => o.split(":")).find(([k]) => k === String(v)) || [, v])[1];
    main().innerHTML = `${noCat()}<div class="card"><div class="row" style="align-items:center"><h3 style="margin:0">Kênh trên server</h3><span style="flex:1"></span>
      <button class="btn small" id="ch-import">Lấy kênh từ một máy</button><button class="btn primary small" id="ch-new" ${H.cat ? "" : "disabled"}>Kênh mới</button></div>
      ${list.length ? `<div class="table-wrap" style="margin-top:8px"><table><thead><tr><th>Kênh</th><th>Loại · ngôn ngữ</th><th>Chất lượng · ảnh</th><th>Máy được chạy</th><th></th></tr></thead><tbody>${list.map(([k, c]) => {
        const cfg = cfgOf(c), allowed = c.workers ? Object.keys(c.workers) : null;
        const ok = machines().filter((id) => (!allowed || allowed.includes(id)) && fitOf(id, k)?.ok);
        const ct = CH_FIELDS.flatMap(([, fs]) => fs).find((f) => f.key === "content_type");
        return `<tr><td>${chanHead(c)}</td>
          <td>${e(label(ct?.extra || "", cfg.content_type).split("(")[0])} · ${e(H.cat?.languages?.[cfg.language]?.label || cfg.language)} · ${cfg.format === "short" ? `Short ${cfg.duration_sec}s` : `${cfg.duration_min} phút`}</td>
          <td>${e(H.cat?.quality?.[cfg.quality || ""]?.split(" —")[0] || "Theo máy")} · ${e(cfg.image_provider || "theo máy")}${cfg.image_workflow ? ` (${e(cfg.image_workflow)})` : ""}</td>
          <td>${allowed ? `${allowed.length} máy được chọn` : "Mọi máy đủ điều kiện"}<div class="${ok.length ? "muted" : "err"}">${ok.length ? `Chạy được: ${ok.map((id) => e(wname(id))).join(", ")}` : "Chưa máy nào đủ điều kiện"}</div></td>
          <td><button class="btn small" data-edit="${e(k)}">Sửa</button></td></tr>`;
      }).join("")}</tbody></table></div>` : '<p class="muted">Chưa có kênh nào. Tạo kênh mới, hoặc lấy các kênh đang có trên một máy cũ lên server.</p>'}</div>`;
    q("#ch-new").onclick = () => go("channels", "");
    main().onclick = (ev) => { const b = ev.target.closest("[data-edit]"); if (b) go("channels", b.dataset.edit); };
    q("#ch-import").onclick = () => importFrom();
    freshStats();
  }
  const nf = (n) => (n == null ? "—" : (+n).toLocaleString("vi-VN"));
  // A channel's face: its YouTube avatar (or Facebook Page picture), name, and what each side counts
  function chanHead(c) {
    const yt = c.youtube || {}, f = c.fb || {}, pic = yt.avatar || f.avatar;
    return `<div style="display:flex;gap:10px;align-items:center">${pic ? `<img src="${e(pic)}" alt="" style="width:40px;height:40px;border-radius:50%;object-fit:cover">` : `<span class="avatar">${e((c.name || "?").slice(0, 1).toUpperCase())}</span>`}
      <div><b>${e(c.name)}</b>${yt.title ? `<div class="muted">YouTube: ${e(yt.title)}${yt.subs != null || yt.views ? ` · ${nf(yt.subs)} người đăng ký · ${nf(yt.views)} lượt xem · ${nf(yt.videos)} video` : ""}</div>` : '<div class="muted">YouTube: chưa kết nối</div>'}
      ${c.facebook ? `<div class="muted">Facebook: ${e(c.facebook)}${f.followers != null ? ` · ${nf(f.followers)} người theo dõi` : ""}</div>` : ""}</div></div>`;
  }
  // Read every connected channel's numbers again when they are older than 6 hours (one call per channel)
  async function freshStats() {
    if (freshStats.busy) return;
    freshStats.busy = true;
    try {
      let changed = false;
      for (const [k, c] of Object.entries(H.channels)) {
        if (!c?.has_logins) continue;
        const at = Math.min(...[c.youtube?.stats_at, c.fb?.stats_at].filter(Boolean), Infinity);
        if (at !== Infinity && now() - at < 6 * 3600000) continue;
        await R().fn("linkStats", { channel: k }).then(() => { changed = true; }).catch(() => {});
      }
      if (changed) { await loadChannels(); if (H.page === "channels" && H.edit === null) drawChannels(); }
    } finally { freshStats.busy = false; }
  }
  // Sign-in in a small window: opened at the click (so no pop-up blocker), pointed to Google / Facebook once the server answers
  function link(key, provider) {
    const w = window.open("about:blank", "vf-link", "width=560,height=720");
    run(async () => {
      try {
        const r = await R().fn("linkStart", { channel: key, provider });
        if (w) w.location = r.url; else location.href = r.url;
      } catch (err) { w?.close(); throw err; }
    });
  }
  window.addEventListener("message", (ev) => {
    if (ev.data?.vf !== "link") return;
    if (ev.data.ok) say(ev.data.provider === "youtube" ? "Đã kết nối YouTube." : "Đã kết nối Facebook.");
    loadChannels().then(() => { if (H.page === "channels") draw(); });
  });
  function importFrom() {
    const on = machines().filter(live);
    main().innerHTML = `<div class="card"><h3 style="margin-top:0">Lấy kênh từ một máy</h3>
      <p>Máy được chọn đưa <b>mọi kênh của nó</b> lên server: thiết lập, nhân vật và ảnh chân dung, trí nhớ series, kế hoạch sách, đăng nhập YouTube / Facebook của kênh, cùng <b>API key, token Claude Code / Codex, file client_secret YouTube</b> của máy đó. Từ đó kênh chạy theo hàng đợi chung; máy cũ ngừng tự động làm gì cho các kênh ấy (video đã làm vẫn nằm trên máy cũ).</p>
      ${on.length ? `<div class="row" style="gap:8px"><select id="im-w" style="max-width:260px">${on.map((id) => `<option value="${e(id)}">${e(wname(id))}</option>`).join("")}</select><button class="btn primary" id="im-go">Đưa kênh lên server</button><button class="btn" data-page="channels">Quay lại</button></div>`
        : '<p class="err">Không có máy nào đang bật.</p><button class="btn" data-page="channels">Quay lại</button>'}<div id="im-out" class="muted" style="margin-top:8px"></div></div>`;
    q("#im-go")?.addEventListener("click", (ev) => run(async () => {
      ev.target.disabled = true; q("#im-out").textContent = "Đang đưa lên…";
      const wid = q("#im-w").value;
      const r = await R().ask(wid, "/api/cloud/push", "POST", { logins: true, hand_over: true }, 240000);  // the channels (with their logins)
      r.keys = (await R().ask(wid, "/api/cloud/push", "POST", { keys: true }, 120000).catch(() => ({}))).keys || [];  // then the machine's keys
      q("#im-out").innerHTML = `Đã đưa: ${e((r.pushed || []).join(", ") || "không có kênh nào")}${(r.keys || []).length ? `<br>Key đã đưa lên: ${e(r.keys.join(", "))}` : ""}${(r.skipped_files || []).length ? `<br>File quá lớn, không gửi: ${e(r.skipped_files.join(", "))}` : ""}`;
      await loadChannels();
    }));
  }
  function aiOptions(cur) {
    const opts = [["", "Mặc định của máy"]];
    for (const [p, t] of Object.entries(H.cat?.llm || {})) opts.push([p, t]);
    for (const m of H.cat?.codex_models || []) opts.push([`codex/${m.model}`, `Codex · ${m.model}`]);
    if (cur && !opts.some(([v]) => v === cur)) opts.push([cur, cur]);
    return opts.map(([v, t]) => `<option value="${e(v)}" ${v === (cur || "") ? "selected" : ""}>${e(t)}</option>`).join("");
  }
  function channelForm(key) {
    const c = key ? H.channels[key] || { name: key } : { name: "" }, cfg = cfgOf(c), cat = H.cat || {};
    const sel = (k, label, opts, hint = "") => `<div><label>${label}</label><select id="c-${k}">${opts.map(([v, t]) => `<option value="${e(v)}" ${String(v) === String(cfg[k] ?? "") ? "selected" : ""}>${e(t)}</option>`).join("")}</select>${hint ? `<div class="muted" style="margin-top:3px">${hint}</div>` : ""}</div>`;
    const prov = (kind, ref) => (cat.api_providers?.[kind] || []).filter((p) => !ref || p.ref).map((p) => [p.id, `${p.label} — API`]);
    const allowed = c.workers ? Object.keys(c.workers) : null;
    main().innerHTML = `<div class="card"><h2 style="margin-top:0">${key ? "Sửa kênh" : "Kênh mới"}</h2>
      <div class="grid">
        <div><label for="c-name">Tên kênh</label><input id="c-name" value="${e(c.name)}" placeholder="Vd: Chuyện Nhà Mình"></div>
        ${sel("language", "Ngôn ngữ", Object.entries(cat.languages || {}).map(([k, l]) => [k, l.label]))}
        ${sel("format", "Định dạng", [["long", "Video dài 16:9"], ["short", "Short dọc 9:16"]])}
        <div><label>Thời lượng video dài (phút)</label><input id="c-duration_min" type="number" min="1" max="30" value="${e(cfg.duration_min)}"></div>
        <div><label>Thời lượng Short (giây)</label><input id="c-duration_sec" type="number" min="15" max="180" value="${e(cfg.duration_sec)}"></div>
      </div>
      <h3>Chất lượng và nguồn gen mặc định của kênh</h3>
      <div class="muted">Máy nào làm video của kênh cũng dùng các lựa chọn này. Để "theo máy" thì mỗi máy dùng cài đặt riêng của nó. Máy thiếu model hay API key cần cho kênh sẽ không nhận video của kênh.</div>
      <div class="grid">
        ${sel("quality", "Chất lượng", Object.entries(cat.quality || { "": "Theo máy" }))}
        ${sel("image_provider", "Nguồn ảnh", [["", "Theo máy"], ["comfyui", "ComfyUI trên máy (miễn phí, cần GPU và model)"], ["placeholder", "Giả lập (không GPU)"], ...prov("image")])}
        ${sel("image_workflow", "Model ảnh (khi dùng ComfyUI)", [["", "Theo máy"], ...(cat.workflows || []).map((w) => [w, `${w}${(Object.values(cat.model_sets || {}).find((m) => m.workflow === w)?.title || "").replace(/^/, " — ").replace(/ — $/, "")}`])])}
        ${sel("face_provider", "Giữ mặt nhân vật", [["", "Tắt"], ["comfyui", "ComfyUI (FLUX 3 Klein, card ≥ 20 GB)"], ...prov("image", true)])}
        ${sel("music_provider", "Nguồn nhạc", [["", "Theo máy"], ["comfyui", "ACE-Step (ComfyUI)"], ["library", "Thư mục data/music của máy"], ["none", "Không nhạc"], ...(cat.api_providers?.music || []).map((p) => [p.id, p.label])])}
        <div><label>AI viết kịch bản</label><select id="c-writer_ai">${aiOptions(cfg.writer_ai)}</select></div>
        <div><label>AI duyệt kịch bản</label><select id="c-reviewer_ai">${aiOptions(cfg.reviewer_ai)}</select></div>
      </div>
      <h3>Giọng đọc</h3><div class="grid">
        <div><label>Engine</label><select id="c-tts_engine"></select></div>
        <div><label>Giọng</label><input id="c-tts_voice" list="c-voices" value="${e(cfg.tts_voice)}" placeholder="(mặc định)"><datalist id="c-voices"></datalist><div class="muted" id="c-vnote"></div></div>
        <div><label>Tốc độ</label><input id="c-tts_speed" type="number" step="0.05" min="0.5" max="2" value="${e(cfg.tts_speed)}"></div>
        <div class="wide"><label>Cách đọc riêng (mỗi dòng: từ=cách đọc)</label><textarea id="c-pronunciations" rows="2">${e(cfg.pronunciations)}</textarea></div>
      </div>
      ${key ? (() => {
        const yt = c.youtube || {}, f = c.fb || {};
        return `<h3>YouTube &amp; Facebook</h3><div class="grid">
          <div><div style="margin-bottom:6px">${chanHead(c)}</div>${yt.stats_at || f.stats_at ? `<div class="muted">Số liệu lúc ${new Date(Math.max(yt.stats_at || 0, f.stats_at || 0)).toLocaleString("vi-VN")}</div>` : ""}</div>
          <div><div class="row" style="gap:6px;flex-wrap:wrap">
            <button class="btn small ${yt.title ? "" : "primary"}" data-link="youtube">${yt.title ? "Đổi tài khoản YouTube" : "Kết nối YouTube"}</button>${yt.title ? '<button class="btn small" data-unlink="youtube">Ngắt YouTube</button>' : ""}
            <button class="btn small ${c.facebook ? "" : "primary"}" data-link="facebook">${c.facebook ? "Đổi Trang Facebook" : "Kết nối Facebook"}</button>${c.facebook ? '<button class="btn small" data-unlink="facebook">Ngắt Facebook</button>' : ""}
            ${c.has_logins ? '<button class="btn small" data-stats="1">Cập nhật thông số</button>' : ""}</div>
            <div class="muted" style="margin-top:6px">Đăng nhập lưu trên server; máy worker nhận khi làm video của kênh. Lần đầu cần OAuth client loại Web của Google và địa chỉ chuyển hướng (trang Key &amp; provider).</div></div></div>`;
      })() : ""}
      <h3>Máy được chạy kênh này</h3>
      <div class="grid"><div class="wide"><select id="c-wmode"><option value="auto" ${allowed ? "" : "selected"}>Mọi máy đủ điều kiện (tự lọc theo model, giọng, API key, AI có trên máy)</option><option value="pick" ${allowed ? "selected" : ""}>Chỉ các máy tôi tích dưới đây (trong số đó, máy thiếu điều kiện vẫn không nhận)</option></select></div></div>
      <div class="table-wrap" style="margin-top:6px"><table><thead><tr><th></th><th>Máy</th><th>Trạng thái</th><th>Đủ điều kiện cho kênh?</th></tr></thead><tbody>${machines().map((id) => {
        const f = key ? fitOf(id, key) : null, [st, cls] = stateOf(id);
        const fit = !key ? '<span class="muted">Lưu kênh để các máy tự kiểm tra (khoảng 30 giây)</span>' : !f ? '<span class="muted">Chưa kiểm tra (máy tắt hoặc chưa cập nhật)</span>'
          : f.ok ? '<span class="badge ok">Đủ</span>' : `<span class="badge bad">Thiếu</span> <span class="muted">${e((f.missing || []).join("; "))}</span>`;
        return `<tr><td><input type="checkbox" data-w="${e(id)}" ${allowed?.includes(id) ? "checked" : ""}></td><td style="white-space:nowrap"><b>${e(wname(id))}</b></td><td><span class="badge ${cls}">${e(st)}</span></td><td>${fit}</td></tr>`;
      }).join("") || '<tr><td colspan="4" class="muted">Chưa có máy nào.</td></tr>'}</tbody></table></div>
      <div class="muted" style="margin-top:6px">Nhân vật, ảnh chân dung, sách và giọng mẫu được đưa lên cùng kênh khi lấy kênh từ một máy. Muốn sửa chúng: điều khiển một máy (trang Máy), sửa ở đó, rồi trong Cài đặt của máy đó đẩy kênh lên server lần nữa.</div>
      ${CH_FIELDS.map(([title, fs]) => `<h3>${title}</h3><div class="grid">${fs.map((f) => field(f, cfg[f.key])).join("")}</div>`).join("")}
      <div class="savebar"><button class="btn primary" id="c-save">Lưu kênh</button><button class="btn" id="c-cancel">Huỷ</button><span class="spacer" style="flex:1"></span>${key ? '<button class="btn danger" id="c-delete">Xoá kênh khỏi server</button>' : ""}</div></div>`;
    const vprov = (id) => (cat.api_providers?.voice || []).find((p) => p.id === id);
    const engines = () => {
      const lang = q("#c-language").value, L = cat.languages?.[lang] || { engines: [], default_engine: "" };
      const cur = cfg.tts_engine || L.default_engine;
      const opts = [...L.engines.filter((k) => cat.engines?.[k]).map((k) => [k, cat.engines[k].label]), ...(cat.api_providers?.voice || []).map((p) => [p.id, `${p.label} — API`])];
      q("#c-tts_engine").innerHTML = opts.map(([k, t]) => `<option value="${e(k)}" ${k === cur ? "selected" : ""}>${e(t)}</option>`).join("");
      voices();
    };
    const voices = async () => {
      const eng = q("#c-tts_engine").value, dl = q("#c-voices"), note = q("#c-vnote");
      dl.innerHTML = ""; note.textContent = "";
      const p = vprov(eng);
      if (p) { dl.innerHTML = (p.voices || [p.voice]).filter(Boolean).map((v) => `<option value="${e(v.id ?? v)}">${e(v.name ?? v)}</option>`).join(""); return; }
      const w = machines().find((id) => live(id) && H.workers[id]?.caps?.voices?.[eng]);
      if (!w) { note.textContent = "Bật một máy có engine này để chọn từ danh sách giọng; hoặc gõ tên giọng."; return; }
      try { const r = await R().ask(w, `/api/voices?engine=${encodeURIComponent(eng)}`, "GET", undefined, 30000); if (q("#c-tts_engine")?.value === eng) dl.innerHTML = (r.voices || []).map((v) => `<option value="${e(v.id)}">${e(v.name)}</option>`).join(""); } catch {}
    };
    q("#c-language").onchange = () => { cfg.tts_engine = ""; q("#c-tts_voice").value = ""; engines(); };
    q("#c-tts_engine").onchange = () => { q("#c-tts_voice").value = ""; voices(); };
    engines();
    const read = () => {
      const out = { ...cfg };
      for (const k of ["language", "format", "quality", "image_provider", "image_workflow", "face_provider", "music_provider", "writer_ai", "reviewer_ai", "tts_engine", "tts_voice", "pronunciations"]) out[k] = q("#c-" + k)?.value ?? "";
      for (const k of ["duration_min", "duration_sec", "tts_speed"]) out[k] = +q("#c-" + k).value;
      for (const [, fs] of CH_FIELDS) for (const f of fs) { const el = q("#c-" + f.key); if (el) out[f.key] = f.type === "check" ? el.checked : f.type === "number" ? +el.value : el.value; }
      for (const k of ["handed_over", "hub_key", "hub_at"]) delete out[k];
      return out;
    };
    q("#c-cancel").onclick = () => go("channels");
    main().onclick = (ev) => {
      const b = ev.target.closest("[data-link],[data-unlink],[data-stats]");
      if (!b || !key) return;
      if (b.dataset.link) return link(key, b.dataset.link);
      if (b.dataset.unlink) { if (confirm(`Ngắt ${b.dataset.unlink === "youtube" ? "YouTube" : "Facebook"} khỏi kênh này? Các máy sẽ không đăng được lên đó nữa.`)) run(async () => { await R().fn("linkRemove", { channel: key, provider: b.dataset.unlink }); await loadChannels(); go("channels", key); }, "Đã ngắt."); return; }
      run(async () => { const r = await R().fn("linkStats", { channel: key }); await loadChannels(); go("channels", key); if (r.errors?.length) throw new Error(r.errors.join("; ")); }, "Đã cập nhật thông số.");
    };
    q("#c-delete")?.addEventListener("click", () => { if (confirm(`Xoá kênh "${c.name}" khỏi server? Video đã làm vẫn nằm trên các máy; máy sẽ không nhận video mới của kênh này nữa.`)) run(async () => { await R().rest("DELETE", `channels/${key}`); await R().rest("DELETE", `chfiles/${key}`).catch(() => {}); await bump(); await loadChannels(); go("channels"); }, "Đã xoá kênh."); });
    q("#c-save").onclick = () => run(async () => {
      const name = q("#c-name").value.trim();
      if (!name) throw new Error("Đặt tên kênh.");
      const slot = String(q("#c-publish_time")?.value || "").trim();
      if (slot && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(slot)) throw new Error("Giờ công khai phải có dạng HH:MM, ví dụ 19:30.");
      let k = key;
      if (!k) { k = slug(name); for (let i = 2; H.channels[k]; i++) k = `${slug(name)}-${i}`; }
      const pick = q("#c-wmode").value === "pick";
      const ws = Object.fromEntries(qa("[data-w]").filter((b) => b.checked).map((b) => [b.dataset.w, true]));
      if (pick && !Object.keys(ws).length) throw new Error("Chọn ít nhất một máy, hoặc chọn \"Mọi máy đủ điều kiện\".");
      const at = now();
      await R().rest("PATCH", `channels/${k}`, { name, config: JSON.stringify(read()), workers: pick ? ws : null, at, from: "portal", ...(key ? {} : { owner: "" }) });
      await bump(); await loadChannels();
      go("channels", k);
    }, "Đã lưu kênh. Các máy kiểm tra lại điều kiện trong khoảng 30 giây.");
  }

  // ---------------------------------------------------------------- machines
  function drawMachines() {
    if (H.detail) return machineDetail(H.detail);
    const ids = machines();
    main().innerHTML = `<div class="card"><h3 style="margin-top:0">Máy (worker)</h3>${ids.length ? `<div class="table-wrap"><table><thead><tr><th>Máy</th><th>Trạng thái</th><th>Phần cứng</th><th>Kênh chạy được</th><th>Liên lạc</th><th></th></tr></thead><tbody>${ids.map((id) => {
      const w = H.workers[id] || {}, c = w.caps || {}, [st, cls] = stateOf(id);
      const fits = Object.entries(w.fit || {}).filter(([k, f]) => f.ok && H.channels[k] && (!H.channels[k].workers || H.channels[k].workers[id]));
      return `<tr class="click" data-m="${e(id)}"><td><b>${e(wname(id))}</b><div class="muted">${e(c.version || w.info?.version || "")}</div></td><td><span class="badge ${cls}">${e(st)}</span>${live(id) && w.info?.m ? (() => { const m = w.info.m, g = (m.gpus || [])[0]; return `<div class="muted" style="font-size:12px;margin-top:3px">CPU ${Math.round(m.cpu ?? 0)}% · RAM ${m.ram_used_gb ?? "?"}/${m.ram_total_gb ?? "?"} GB${g ? ` · GPU ${g.util ?? "?"}%${g.temp != null ? ` ${g.temp}°C` : ""}` : ""}</div>`; })() : ""}</td>
        <td>${e(c.gpu || "—")}${c.disk_free_gb ? `<div class="muted">Ổ đĩa trống ${c.disk_free_gb} GB</div>` : ""}</td><td>${fits.length ? fits.map(([k]) => e(H.channels[k].name)).join(", ") : '<span class="muted">—</span>'}</td>
        <td class="muted">${H.reg[id]?.seen || w.info?.at ? ago(w.info?.at || H.reg[id]?.seen) : "chưa từng kết nối"}</td><td><button class="btn small" data-m="${e(id)}">Chi tiết</button></td></tr>`;
    }).join("")}</tbody></table></div>` : '<p class="muted">Chưa có máy nào. Thêm máy bên dưới.</p>'}</div>
      <div class="card"><h3 style="margin-top:0">Thêm máy</h3><div class="grid"><div><label for="mk-name">Tên máy</label><input id="mk-name" placeholder="vd: may-4090"></div></div>
        <div class="row" style="margin-top:8px"><button class="btn primary small" id="mk-add">Tạo mã ghép nối</button><span class="muted">Dán mã vào Video Factory trên máy đó (Cài đặt → Portal trên cloud → Mã ghép nối). Máy tự lấy API key và đăng nhập từ server.</span></div><div id="mk-out"></div></div>`;
    main().onclick = (ev) => { const r = ev.target.closest("[data-m]"); if (r) go("machines", r.dataset.m); };
    q("#mk-add").onclick = (ev) => run(async () => {
      ev.target.disabled = true;
      try {
        const r = await R().pair(q("#mk-name").value);
        q("#mk-out").innerHTML = `<div class="card" style="border-color:var(--primary,#2563eb);margin-top:10px"><b>Mã ghép nối cho máy "${e(r.id)}"</b> — chỉ hiện một lần.<textarea id="mk-code" rows="4" readonly style="margin-top:8px;font-family:monospace;font-size:12px">${e(r.code)}</textarea><div class="row" style="margin-top:6px"><button class="btn small primary" id="mk-copy">Chép mã</button><span class="muted">Ai có mã này là dùng được như máy đó: đừng gửi qua nơi công khai. Lộ thì Thu hồi máy.</span></div></div>`;
        q("#mk-copy").onclick = () => { navigator.clipboard?.writeText(q("#mk-code").value).catch(() => {}); q("#mk-code").select(); };
        await loadWorkers();
      } finally { ev.target.disabled = false; }
    });
  }
  const INSTALL = { comfyui: "ComfyUI", tts_vieneu: "Giọng VieNeu-TTS", tts_f5vi: "Giọng F5-TTS", music_local: "MusicGen", vietsub: "Sub video (yt-dlp + faster-whisper)", claude_code: "Claude Code (lệnh claude)", ffmpeg: "FFmpeg" };
  function machineDetail(id) {
    const w = H.workers[id] || {}, c = w.caps || {}, on = live(id), [st, cls] = stateOf(id), cat = H.cat || {};
    const yes = (b) => (b ? '<span class="badge ok">Có</span>' : '<span class="badge">Chưa</span>');
    const btn = (key, label = "Cài") => `<button class="btn small" data-install="${e(key)}" ${on ? "" : "disabled title=\"Máy đang tắt\""}>${label}</button>`;
    const sets = Object.entries(cat.model_sets || {});
    main().innerHTML = `<div class="card"><div class="row" style="align-items:center;gap:8px;flex-wrap:wrap"><button class="btn small" data-page="machines">← Danh sách máy</button><h2 style="margin:0">${e(wname(id))}</h2><span class="badge ${cls}">${e(st)}</span><span style="flex:1"></span>
        <button class="btn small primary" id="md-enter" ${on ? "" : "disabled"}>Điều khiển máy này</button>${H.reg[id] && !H.reg[id].revoked ? '<button class="btn small danger" id="md-revoke">Thu hồi</button>' : ""}</div>
      <p class="muted">${e(c.gpu || "Chưa có thông tin phần cứng (máy chưa chạy bản mới hoặc chưa kết nối).")}${c.disk_free_gb ? ` · ổ đĩa trống ${c.disk_free_gb} GB` : ""}${c.version ? ` · bản ${e(c.version)}` : ""}${c.at ? ` · cập nhật ${ago(c.at)}` : ""}</p>
      <div id="md-live"></div><div id="md-tasks"></div></div>
      <div class="card"><h3 style="margin-top:0">AI phân tích máy này</h3>
        <div class="muted">AI trên máy đọc phần cứng, model đã có và lịch sử làm video (bước nào chậm, lỗi gì) rồi đề xuất cấu hình nên dùng.</div>
        <div class="row" style="margin-top:8px"><button class="btn primary small" id="md-ai" ${on ? "" : "disabled"}>AI phân tích</button><span class="muted" id="md-ai-note"></span></div><div id="md-ai-out"></div></div>
      <div class="card"><h3 style="margin-top:0">Tải model / file từ link</h3>
        <div class="grid"><div class="wide"><label>Link tải (Hugging Face, Civitai…)</label><input id="md-url" placeholder="https://huggingface.co/.../resolve/main/model.safetensors"></div>
          <div><label>Thư mục trong ComfyUI</label><select id="md-folder">${["diffusion_models", "checkpoints", "loras", "vae", "text_encoders", "clip", "clip_vision", "unet", "upscale_models", "controlnet", "embeddings", "workflows"].map((f) => `<option value="${f}">${f === "workflows" ? "workflows (workflow .json của app)" : f}</option>`).join("")}</select></div>
          <div><label>Tên file (để trống = lấy từ link)</label><input id="md-fname"></div></div>
        <div class="row" style="margin-top:8px"><button class="btn small" id="md-fetch" ${on ? "" : "disabled"}>Tải về máy</button></div></div>
      <div class="card"><h3 style="margin-top:0">Yêu cầu AI trên máy</h3>
        <div class="muted">Viết việc cần làm, Claude Code / Codex trên máy tự đọc và làm (cài thư viện, tải model, sửa cấu hình ComfyUI…). AI có quyền chạy lệnh trên máy này; mọi bước hiện trong nhật ký bên trên.</div>
        <textarea id="md-prompt" rows="3" style="margin-top:6px" placeholder="Vd: cài custom node ComfyUI-GGUF và tải bản Q8 của Wan 2.2 cho card 16 GB"></textarea>
        <div class="row" style="margin-top:8px"><button class="btn small" id="md-agent" ${on ? "" : "disabled"}>Gửi cho AI trên máy</button></div></div>
      <div class="card"><h3 style="margin-top:0">Model ComfyUI</h3><div class="muted">Bấm Cài: máy chuyển sang trạng thái <b>đang cài đặt</b> và không nhận video mới cho tới khi cài xong.</div>
        <div class="table-wrap"><table><thead><tr><th>Model</th><th>Cần VRAM</th><th>Có trên máy</th><th></th></tr></thead><tbody>
        <tr><td>ComfyUI (chương trình chạy model)</td><td></td><td>${yes(c.comfy)}</td><td>${c.comfy ? "" : btn("comfyui")}</td></tr>
        ${sets.map(([k, m]) => `<tr><td>${e(m.title)}</td><td>${m.min_vram ? `${m.min_vram} GB${c.vram && c.vram < m.min_vram ? ' <span class="badge warn">máy yếu hơn</span>' : ""}` : "—"}</td><td>${yes(c.models?.[k])}</td><td>${c.models?.[k] ? "" : btn("model_" + k, "Tải")}</td></tr>`).join("")}
        </tbody></table></div></div>
      <div class="card"><h3 style="margin-top:0">Giọng đọc, nhạc, công cụ</h3><div class="table-wrap"><table><tbody>
        ${Object.entries(c.voices || {}).map(([k, ok]) => `<tr><td>Giọng: ${e(cat.engines?.[k]?.label || k)}</td><td>${yes(ok)}</td><td>${!ok && INSTALL["tts_" + k] ? btn("tts_" + k) : ""}</td></tr>`).join("")}
        <tr><td>MusicGen (nhạc nền trên máy)</td><td>${yes(c.musicgen)}</td><td>${c.musicgen ? "" : btn("music_local")}</td></tr>
        <tr><td>Sub video nước ngoài (yt-dlp + faster-whisper)</td><td>${yes(c.vietsub)}</td><td>${c.vietsub ? "" : btn("vietsub")}</td></tr>
        ${Object.entries(c.llm || {}).map(([p, ok]) => `<tr><td>AI: ${e(cat.llm?.[p] || p)}</td><td>${yes(ok)}</td><td>${!ok && p === "claude_code" ? btn("claude_code") : ""}</td></tr>`).join("")}
        <tr><td>API dùng được (có key)</td><td colspan="2">${(c.providers || []).map((p) => `<span class="badge ok">${e(p)}</span>`).join(" ") || '<span class="muted">Chưa có — nhập ở trang Key & provider</span>'}</td></tr>
      </tbody></table></div></div>
      <div class="card"><h3 style="margin-top:0">Kênh</h3><div class="table-wrap"><table><tbody>${Object.entries(H.channels).filter(([, ch]) => ch && ch.name).map(([k, ch]) => {
        const f = w.fit?.[k], allowed = !ch.workers || ch.workers[id];
        return `<tr><td>${e(ch.name)}</td><td>${!allowed ? '<span class="badge">Không được chọn cho kênh</span>' : !f ? '<span class="muted">Chưa kiểm tra</span>' : f.ok ? '<span class="badge ok">Chạy được</span>' : `<span class="badge bad">Thiếu</span> <span class="muted">${e((f.missing || []).join("; "))}</span>`}</td></tr>`;
      }).join("") || '<tr><td class="muted">Chưa có kênh.</td></tr>'}</tbody></table></div></div>`;
    main().insertAdjacentHTML("beforeend", '<div class="card"><h3 style="margin-top:0">Lịch sử lệnh và việc trên máy</h3><div id="md-audit"></div></div>');
    drawLive(id);
    q("#md-enter").onclick = () => R().enter(id, wname(id));
    q("#md-ai").onclick = (ev) => run(async () => {
      ev.target.disabled = true; q("#md-ai-note").textContent = "AI đang phân tích (khoảng 1 phút)…";
      try {
        const r = await R().ask(id, "/api/system/recommend/ai", "POST", {}, 300000);
        q("#md-ai-out").innerHTML = `<div style="margin-top:10px"><b>${e(r.summary || "")}</b>${r.by ? ` <span class="muted">(${e(r.by)})</span>` : ""}
          <ul style="margin:6px 0 0 18px">${(r.notes || []).map((n) => `<li>${e(n)}</li>`).join("")}</ul>
          ${(r.models || []).length ? `<div style="margin-top:6px">Model: ${r.models.map((m) => `${e(m.title.split(" (")[0])} ${m.installed ? '<span class="badge ok">có</span>' : `<span class="badge warn">cần tải ${m.size_gb} GB</span>`}`).join(" · ")}</div>` : '<div style="margin-top:6px">Không dùng model trên máy (ảnh qua API).</div>'}
          ${r.need_gb ? `<div class="muted">Cần tải khoảng ${r.need_gb} GB.</div>` : ""}
          <div class="row" style="margin-top:8px"><button class="btn primary small" id="md-apply">Áp dụng${(r.missing || []).length ? " và tải model còn thiếu" : ""}</button></div></div>`;
        q("#md-apply").onclick = () => run(async () => { await R().ask(id, "/api/system/recommend/apply", "POST", { download: true }, 120000); H.tasks[id] = now(); pollTasks(id); }, "Máy áp dụng cấu hình đề xuất.");
      } finally { ev.target.disabled = false; q("#md-ai-note").textContent = ""; }
    });
    q("#md-fetch").onclick = () => run(async () => {
      await R().ask(id, "/api/system/fetch", "POST", { url: q("#md-url").value.trim(), folder: q("#md-folder").value, name: q("#md-fname").value.trim() });
      q("#md-url").value = ""; q("#md-fname").value = ""; H.tasks[id] = now(); pollTasks(id);
    }, "Máy bắt đầu tải.");
    q("#md-agent").onclick = () => run(async () => {
      const p = q("#md-prompt").value.trim();
      if (!p) throw new Error("Viết yêu cầu trước.");
      if (!confirm("AI trên máy sẽ được chạy lệnh trên máy này để làm yêu cầu. Gửi?")) return;
      await R().ask(id, "/api/system/agent", "POST", { prompt: p });
      q("#md-prompt").value = ""; H.tasks[id] = now(); pollTasks(id);
    }, "Đã gửi, AI trên máy bắt đầu làm.");
    q("#md-revoke")?.addEventListener("click", () => { if (confirm(`Thu hồi máy "${wname(id)}"? Nó mất quyền ngay: không nhận việc, không đọc được key nào nữa.`)) run(async () => { await R().fn("revokeWorker", { id }); await loadWorkers(); go("machines"); }, "Đã thu hồi."); });
    main().onclick = (ev) => {
      const b = ev.target.closest("[data-install]"); if (!b) return;
      const k = b.dataset.install;
      if (k.startsWith("model_") && c.vram && c.vram < (cat.model_sets?.[k.slice(6)]?.min_vram || 0) && !confirm("Card của máy này yếu hơn mức model cần. Vẫn tải?")) return;
      run(async () => { b.disabled = true; await R().ask(id, `/api/system/install/${encodeURIComponent(k)}`, "POST", {}); H.tasks[id] = now(); pollTasks(id); }, "Máy bắt đầu cài đặt.");
    };
    if (on && (w.info?.state === "setup" || H.tasks[id])) pollTasks(id);
  }
  // The parts of a machine's page that change on their own: its load and temperatures, and its history
  const bar = (label, pct, text, hot) => `<div style="min-width:150px;flex:1"><div class="muted" style="font-size:12px">${label}</div><div style="height:8px;border-radius:99px;background:var(--border,#333);overflow:hidden;margin:3px 0"><div style="height:100%;width:${Math.max(0, Math.min(100, pct || 0))}%;background:${hot ? "var(--danger,#e5484d)" : (pct || 0) > 85 ? "#d97706" : "var(--primary,#3b82f6)"}"></div></div><div style="font-size:13px">${text}</div></div>`;
  function loadView(m) {
    if (!m) return '<span class="muted">Chưa có số liệu (máy tắt hoặc chạy bản cũ).</span>';
    const parts = [];
    if (m.cpu != null) parts.push(bar("CPU", m.cpu, `${Math.round(m.cpu)}%${m.cpu_temp ? ` · ${m.cpu_temp}°C` : ""}`, m.cpu_temp >= 90));
    if (m.ram_total_gb) parts.push(bar("RAM", (100 * m.ram_used_gb) / m.ram_total_gb, `${m.ram_used_gb} / ${m.ram_total_gb} GB`));
    if (m.disk_total_gb) parts.push(bar("Ổ đĩa", (100 * (m.disk_total_gb - m.disk_free_gb)) / m.disk_total_gb, `trống ${m.disk_free_gb} GB / ${m.disk_total_gb} GB`, m.disk_free_gb < 20));
    for (const g of m.gpus || []) {
      parts.push(bar(`GPU ${e(g.name.replace(/NVIDIA GeForce /, ""))}`, g.util, `${g.util ?? "?"}%${g.temp != null ? ` · ${g.temp}°C` : ""}${g.power_w != null ? ` · ${Math.round(g.power_w)} W` : ""}${g.fan != null ? ` · quạt ${g.fan}%` : ""}`, g.temp >= 85));
      if (g.mem_total_gb) parts.push(bar("VRAM", (100 * g.mem_used_gb) / g.mem_total_gb, `${g.mem_used_gb} / ${g.mem_total_gb} GB`));
    }
    return `<div style="display:flex;gap:14px;flex-wrap:wrap;margin:8px 0">${parts.join("")}</div>`;
  }
  const KIND = { command: "Lệnh từ portal", task: "Cài đặt / tải / AI", video: "Video" };
  function drawLive(id) {
    const w = H.workers[id] || {}, box = q("#md-live"), au = q("#md-audit");
    if (box) box.innerHTML = live(id) ? loadView(w.info?.m) : "";
    if (au) {
      const list = Array.isArray(w.audit) ? w.audit : Object.values(w.audit || {});
      au.innerHTML = list.length ? `<div class="table-wrap"><table><tbody>${list.map((x) => `<tr><td class="muted" style="white-space:nowrap">${new Date(x.at).toLocaleString("vi-VN")}</td><td style="white-space:nowrap">${e(KIND[x.kind] || x.kind)}</td><td>${e(x.text)}</td><td>${x.status ? `<span class="badge ${/lỗi|error/.test(x.status) ? "bad" : x.status === "running" ? "run" : "ok"}">${e(x.status === "running" ? "bắt đầu" : x.status === "done" ? "xong" : x.status)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div>` : '<div class="muted">Chưa có (máy chạy bản mới mới ghi lịch sử).</div>';
    }
  }
  async function pollTasks(id) {
    if (H.page !== "machines" || H.detail !== id || pollTasks.on === id) return;
    pollTasks.on = id;
    try {
      while (H.page === "machines" && H.detail === id && !document.hidden) {
        let r; try { r = await R().ask(id, "/api/system/tasks", "GET", undefined, 20000); } catch { break; }
        const list = (r.tasks || r || []).slice?.(0, 4) || [];
        const box = q("#md-tasks"); if (!box) break;
        box.innerHTML = list.length ? `<h3>Việc cài đặt</h3>${list.map((t) => `<div style="margin-bottom:8px"><b>${e(t.title)}</b> <span class="badge ${t.status === "running" ? "run" : t.status === "done" ? "ok" : "bad"}">${t.status === "running" ? "đang chạy" : t.status === "done" ? "xong" : "lỗi"}</span><pre style="white-space:pre-wrap;max-height:120px;overflow:auto;font-size:12px;margin:4px 0 0">${e((t.log || []).slice(-6).join("\n"))}</pre></div>`).join("")}` : "";
        if (!list.some((t) => t.status === "running")) { if (now() - (H.tasks[id] || 0) > 15000) break; }
        await new Promise((res) => setTimeout(res, 3000));
      }
    } finally { pollTasks.on = ""; }
  }

  // ---------------------------------------------------------------- keys
  const SECRETS = [
    ["ai", "anthropic_api_key", "Claude API key", "password"], ["ai", "claude_code_token", "Token Claude Code (chạy `claude setup-token` trên một máy có trình duyệt)", "password"],
    ["ai", "codex_api_key", "API key cho Codex", "password"], ["ai", "codex_auth_json", "Nội dung ~/.codex/auth.json (Codex đăng nhập bằng ChatGPT)", "area"],
    ["ai", "youtube_client_secret", "File client_secret.json của YouTube (dán nội dung)", "area"], ["ai", "fb_app_id", "Facebook App ID", "text"], ["ai", "fb_app_secret", "Facebook App Secret", "password"],
    ["gpu", "hf_token", "Hugging Face token (tải model)", "password"], ["gpu", "openai_tts_key", "Key cho máy chủ TTS kiểu OpenAI", "password"],
  ];
  async function drawKeys() {
    H.keys = (await R().rest("GET", "keys").catch(() => ({}))) || {};
    const names = new Set(H.keys.names || []), mine = H.keys.portal || {};
    const has = (n) => (mine[n] ? !mine[n].cleared : names.has(n));
    const pkeys = {};
    for (const kind of ["image", "voice", "music", "sfx"]) for (const p of H.cat?.api_providers?.[kind] || []) if (p.key) (pkeys[p.key] = pkeys[p.key] || []).push(p.label);
    const row = (shelf, name, label, type) => {
      const id = "k-" + name.replace(/[^a-z0-9]/gi, "_");
      return `<tr><td style="width:38%"><b>${e(label)}</b><div class="muted">${e(name)}</div></td><td>${has(name) ? '<span class="badge ok">Đã có trên server</span>' : '<span class="badge">Chưa có</span>'}${mine[name]?.at ? `<div class="muted">sửa ${ago(mine[name].at)}</div>` : ""}</td>
        <td>${type === "area" ? `<textarea id="${id}" rows="2" placeholder="Dán để thay"></textarea>` : `<input id="${id}" type="${type}" placeholder="${has(name) ? "Gõ để thay" : "Gõ để thêm"}" autocomplete="off">`}</td>
        <td><div class="row" style="gap:4px"><button class="btn small primary" data-save="${e(name)}" data-shelf="${shelf}" data-id="${id}">Lưu</button>${has(name) ? `<button class="btn small" data-clear="${e(name)}" data-shelf="${shelf}">Xoá</button>` : ""}</div></td></tr>`;
    };
    main().innerHTML = `${noCat()}<div class="card"><h3 style="margin-top:0">Key & provider trên server</h3>
      <p class="muted">Máy đã ghép đọc key từ server khi cần và chỉ giữ trong bộ nhớ. Sửa ở đây thì các máy nhận key mới trong vòng 5 phút. Trang này chỉ ghi được, không đọc lại giá trị key.</p>
      <h3>API nhà cung cấp ảnh, giọng, nhạc, tiếng động</h3><div class="table-wrap"><table><tbody>${Object.entries(pkeys).map(([k, labels]) => row("gpu", "provider:" + k, `${k} — dùng cho ${labels.join(", ")}`, "password")).join("") || '<tr><td class="muted">Chưa có danh mục provider (cần một máy kết nối).</td></tr>'}</tbody></table></div>
      <h3>AI, YouTube, Facebook, công cụ</h3>
      <div class="card" style="margin:6px 0"><b>Kết nối YouTube / Facebook từ portal</b> cần một lần thiết lập:
        <ul style="margin:6px 0 0 18px"><li>Google Cloud console → APIs &amp; Services → Credentials: tạo <b>OAuth client ID loại Web application</b> (cùng dự án đã bật YouTube Data API v3), thêm <b>Authorized redirect URI</b>:<br><code style="user-select:all">${e(R().fnBase())}/linkCallback</code><br>rồi tải file JSON của client đó, dán vào ô <b>File client_secret.json của YouTube</b> bên dưới.</li>
        <li>Ứng dụng Meta → Facebook Login → Settings: thêm cùng địa chỉ trên vào <b>Valid OAuth Redirect URIs</b>.</li></ul></div><div class="table-wrap"><table><tbody>${SECRETS.map(([s, n, l, t]) => row(s, n, l, t)).join("")}</tbody></table></div></div>`;
    main().onclick = (ev) => {
      const b = ev.target.closest("[data-save],[data-clear]"); if (!b) return;
      const name = b.dataset.save || b.dataset.clear, shelf = b.dataset.shelf, v = b.dataset.save ? q("#" + b.dataset.id).value.trim() : "";
      if (b.dataset.save && !v) return say("Gõ giá trị trước khi lưu.", true);
      if (b.dataset.clear && !confirm(`Xoá ${name} khỏi server? Các máy sẽ không dùng được key này nữa.`)) return;
      run(async () => {
        await R().db("PUT", `vfs/${encodeURIComponent(R().uid())}/${shelf}/set/${encodeURIComponent(name)}`, { v, at: now() });
        await R().rest("PATCH", "keys/portal", { [name]: { at: now(), cleared: !v } });
        drawKeys();
      }, v ? "Đã lưu lên server." : "Đã xoá.");
    };
  }

  // ---------------------------------------------------------------- people who manage this portal
  const emailKey = (m) => String(m || "").trim().toLowerCase().replace(/\./g, ",");
  async function drawAdmins() {
    const owner = R().role() === "owner", uid = encodeURIComponent(R().uid());
    const list = Object.entries((await R().db("GET", `vfm/${uid}`).catch(() => ({}))) || {}).filter(([, m]) => m && m.email).sort((a, b) => (a[1].at || 0) - (b[1].at || 0));
    main().innerHTML = `<div class="card"><h3 style="margin-top:0">Người quản trị</h3>
      <p class="muted">Người quản trị đăng nhập portal bằng tài khoản Google của họ và thấy, điều khiển đúng các máy, kênh, video và key như chủ sở hữu. Chỉ chủ sở hữu thêm hoặc gỡ được người quản trị. Tài khoản không có trong danh sách sẽ không vào được portal.</p>
      <div class="table-wrap"><table><thead><tr><th>Email</th><th>Thêm lúc</th><th></th></tr></thead><tbody>
        ${list.map(([k, m]) => `<tr><td><b>${e(m.email)}</b></td><td class="muted">${m.at ? new Date(m.at).toLocaleString("vi-VN") : ""}</td><td>${owner ? `<button class="btn small danger" data-rm="${e(k)}">Gỡ</button>` : ""}</td></tr>`).join("") || '<tr><td colspan="3" class="muted">Chưa có ai ngoài chủ sở hữu.</td></tr>'}
      </tbody></table></div>
      ${owner ? `<div class="row" style="margin-top:10px"><input id="ad-email" type="email" placeholder="email@gmail.com" style="max-width:320px"><button class="btn primary small" id="ad-add">Thêm người quản trị</button></div>` : '<p class="muted" style="margin-top:8px">Bạn là người quản trị; chỉ chủ sở hữu sửa được danh sách này.</p>'}</div>`;
    if (!owner) return;
    q("#ad-add").onclick = () => run(async () => {
      const email = q("#ad-email").value.trim().toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error("Email không đúng dạng.");
      if (email === R().email().toLowerCase()) throw new Error("Đây là tài khoản chủ sở hữu.");
      const k = encodeURIComponent(emailKey(email));
      await R().db("PUT", `vfm/${uid}/${k}`, { email, at: Date.now() });
      await R().db("PUT", `vfmember/${k}`, R().uid()).catch(async (err) => { await R().db("DELETE", `vfm/${uid}/${k}`); throw new Error("Email này đã là người quản trị của một portal khác."); });
      drawAdmins();
    }, "Đã thêm. Người đó đăng nhập portal bằng email này là dùng được.");
    main().onclick = (ev) => {
      const b = ev.target.closest("[data-rm]"); if (!b) return;
      const m = list.find(([k]) => k === b.dataset.rm)?.[1];
      if (!confirm(`Gỡ quyền quản trị của ${m?.email}? Người đó mất quyền ngay.`)) return;
      run(async () => { const k = encodeURIComponent(b.dataset.rm); await R().db("DELETE", `vfmember/${k}`); await R().db("DELETE", `vfm/${uid}/${k}`); drawAdmins(); }, "Đã gỡ.");
    };
  }

  // ---------------------------------------------------------------- start
  async function refresh() {
    if (document.hidden || !document.getElementById("vf-hub")) return;
    await loadWorkers();
    summary();
    if (H.page === "machines") { if (!H.detail) drawMachines(); else drawLive(H.detail); }  // a machine's page: only its live parts (forms being typed stay)
    if (H.page === "videos") { drawJobs(); const s = q("#nv-ch"); s?.onchange?.(); }
  }
  async function open() {
    const t = document.getElementById("toasts"); if (t) t.style.zIndex = 10000;  // the app's notices show above these pages
    frame();
    main().innerHTML = '<div class="card muted">Đang tải…</div>';
    await Promise.all([loadWorkers(), loadChannels().catch(() => {}), loadCatalog()]);
    listenJobs();
    draw();
    setInterval(refresh, 20000);
    setInterval(() => { if (!document.hidden) loadChannels().catch(() => {}); }, 60000);
  }
  window.VF_HUB = { open, go, retoken: () => { if (H.es) listenJobs(); } };
})();
