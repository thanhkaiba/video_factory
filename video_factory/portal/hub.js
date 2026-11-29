// Video Factory portal: the admin pages, laid out like the app itself (menu on the left, a workspace per
// channel). Channels, the video queue and the API keys live on the server, so these pages work with no
// machine switched on. Machines (workers) take the videos of the channels they are allowed and able to make;
// a machine's own screens (review a script, approve a video) are one click away ("Mở").
//
// Loaded after app.js: it draws into the app's own frame (#side, #crumbs, #view) and reuses its helpers
// (esc, icon, note, toast), its form fields (CH_FIELDS, field) and its status names (STATUS, STAGE).
(() => {
  // the studio look (studio.js); a page cached from before it, or a browser that could not run it, still works
  const VFStudio = window.VFStudio || { brand: () => '<div class="brand">Video Factory</div>', hero: () => "", portalSettings: () => {}, organize: () => {}, dirtyStatus: () => {} };
  const R = () => window.VF_REMOTE;
  const H = { active: false, route: {}, reg: {}, workers: {}, channels: {}, jobs: {}, cat: null, es: null, tasks: {}, filter: { st: "" } };
  const $v = () => document.getElementById("view");
  const q = (s) => document.querySelector(s);
  const qa = (s) => [...document.querySelectorAll(s)];
  const e = (s) => esc(s);
  const now = () => Date.now();
  const ago = (t) => { if (!t) return ""; const s = Math.max(0, Math.round((now() - t) / 1000)); return s < 5 ? "vừa xong" : s < 60 ? `${s} giây trước` : s < 3600 ? `${Math.round(s / 60)} phút trước` : s < 86400 ? `${Math.round(s / 3600)} giờ trước` : new Date(t).toLocaleDateString("vi-VN"); };
  const slug = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "kenh";
  const say = (msg, bad) => toast(msg, bad ? 8000 : 4000, bad);
  // An action started by a click: its button shows it is working until it is done, then a notice says how it went.
  const run = async (f, ok) => {
    const b = document.activeElement?.closest?.("button.btn");
    const was = b?.innerHTML;
    if (b) { b.disabled = true; b.setAttribute("aria-busy", "true"); b.innerHTML = "Đang xử lý…"; }
    try { await f(); if (ok) say(ok); } catch (err) { say(err.message || String(err), true); }
    finally { if (b?.isConnected) { b.disabled = false; b.removeAttribute("aria-busy"); b.innerHTML = was; } }
  };
  // A question in the page itself. sure(text, okLabel) -> true / false; askText(title, value) -> the text, or null.
  function dialog(html, okLabel, danger, withInput, value = "") {
    return new Promise((done) => {
      const back = document.createElement("div");
      back.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.55);display:grid;place-items:center;padding:16px";
      back.innerHTML = `<div class="card" role="dialog" aria-modal="true" style="width:min(460px,100%);margin:0"><div style="font-size:15px;line-height:1.5">${html}</div>
        ${withInput ? `<input id="dlg-in" style="margin-top:10px" value="${e(value)}">` : ""}
        <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px"><button class="btn" data-no>Huỷ</button><button class="btn ${danger ? "danger" : "primary"}" data-yes>${e(okLabel || "Đồng ý")}</button></div></div>`;
      document.body.appendChild(back);
      const input = back.querySelector("#dlg-in"), yes = back.querySelector("[data-yes]");
      (input || yes).focus(); if (input) input.select();
      const end = (v) => { back.remove(); document.removeEventListener("keydown", key, true); done(v); };
      const key = (ev) => { if (ev.key === "Escape") { ev.stopPropagation(); end(withInput ? null : false); } if (ev.key === "Enter" && withInput) end(input.value); };
      document.addEventListener("keydown", key, true);
      back.onclick = (ev) => { if (ev.target === back || ev.target.closest("[data-no]")) end(withInput ? null : false); else if (ev.target.closest("[data-yes]")) end(withInput ? input.value : true); };
    });
  }
  const sure = (text, okLabel, danger = true) => dialog(e(text), okLabel, danger, false);
  const askText = (text, value) => dialog(e(text), "Lưu", false, true, value);
  const nf = (n) => (n == null ? "—" : (+n).toLocaleString("vi-VN"));
  const cfgOf = (c) => { try { return { ...(H.cat?.channel_defaults || {}), ...JSON.parse(c?.config || "{}") }; } catch { return { ...(H.cat?.channel_defaults || {}) }; } };
  // Admin tổng (the owner) sees and runs everything; a channel manager (member) only the channels that list it
  const boss = () => R().role() !== "member";
  const myKey = () => String(R().email() || "").trim().toLowerCase().replace(/\./g, ",");
  const mine = (c) => boss() || !!c?.managers?.[myKey()];
  const chans = () => Object.entries(H.channels).filter(([, c]) => c && c.name && mine(c)).sort((a, b) => a[1].name.localeCompare(b[1].name, "vi"));
  const jobsOf = (key) => Object.entries(H.jobs).filter(([, j]) => j && !j.hidden && !j.moved && (!key || j.channel === key) && mine(H.channels[j.channel])).sort((a, b) => (b[1].created || 0) - (a[1].created || 0));

  // ---------------------------------------------------------------- data
  const live = (id) => { const w = H.workers[id]; return !!w && R().online(w); };
  const wname = (id) => H.reg[id]?.name || H.workers[id]?.info?.name || id || "";
  const machines = () => Object.keys({ ...H.reg, ...H.workers }).filter((id) => !H.reg[id]?.revoked && (H.reg[id] || H.workers[id]?.info)).sort();
  const fitOf = (wid, key) => H.workers[wid]?.fit?.[key];
  const runners = (key) => { const c = H.channels[key]; if (c?.owner) return [c.owner]; return machines().filter((id) => (!c?.workers || c.workers[id]) && fitOf(id, key)?.ok); };
  const ownNote = (c) => (c?.owner ? note(`Kênh này do máy <b>${e(wname(c.owner))}</b> tự chạy và chỉ đồng bộ lên server: video thêm ở đây do máy đó làm; thiết lập kênh, nhân vật, sách sửa trên máy đó.`) : "");
  function stateOf(id) {
    if (H.reg[id]?.revoked) return ["Đã thu hồi", "bad"];
    const w = H.workers[id];
    if (!w || !live(id)) return [w?.info?.at ? "Offline · mất liên lạc" : "Chưa kết nối", ""];
    const i = w.info || {};
    if (i.state === "setup") return [`Đang cài đặt${i.task ? ": " + i.task : ""}`, "warn"];
    if (i.alert) return [`Tạm dừng: ${i.alert}`, "warn"];
    if (i.state === "busy" && !i.doing) return ["Online · chờ xử lý hàng đợi", "warn"];
    if (["busy", "running"].includes(i.state)) return [i.doing ? `Đang làm: ${i.doing.title || "video"} (${STAGE[i.doing.stage] || i.doing.stage || "bắt đầu"} ${Math.round((i.doing.progress || 0) * 100)}%)` : `Bận (${i.queued || 0} video chờ)`, "run"];
    return ["Sẵn sàng", "ok"];
  }
  async function loadWorkers() {
    try {
      const [reg, workers] = await Promise.all([R().db("GET", `vfk/${encodeURIComponent(R().uid())}`), R().rest("GET", "workers")]);
      H.reg = reg || {}; H.workers = workers || {}; H.workerReadError = false;
    } catch {
      // Preserve the last snapshot on a failed request; a network error is not an empty fleet.
      H.workerReadError = true;
    }
  }
  function workerMood(id) {
    if (H.reg[id]?.revoked || !live(id)) return "offline";
    const info = H.workers[id]?.info || {};
    return info.state === "setup" || (!info.alert && !!info.doing && ["busy", "running"].includes(info.state)) ? "running" : "online";
  }
  function workerPortrait(id) {
    const mood = workerMood(id);
    return mood ? "" : "";  // no picture: the cards say the state in words
  }
  function workerCards(ids) {
    const warning = H.workerReadError ? '<p class="note warn" role="status">Chưa tải được trạng thái mới. Đang giữ thông tin lần gần nhất; hãy kiểm tra kết nối mạng.</p>' : "";
    return warning + `<div class="worker-cards">${ids.map(id => {
      const mood = workerMood(id), w = H.workers[id] || {}, info = w.info || {}, [label, cls] = stateOf(id);
      const doing = info.doing, raw = Number(doing?.progress), progress = Number.isFinite(raw) ? Math.max(0, Math.min(100, Math.round(raw * 100))) : 0;
      const caption = info.alert && live(id) ? "Đợi bạn xử lý để tiếp tục nhé." : mood === "offline" ? (info.at ? "Ngủ một chút… chờ tín hiệu trở lại." : "Chờ lần chào đầu tiên của bạn.") : info.state === "setup" ? "Đang chuẩn bị đồ nghề cho studio!" : mood === "running" ? "Đang biến ý tưởng thành thước phim ✦" : "Mình sẵn sàng rồi, cùng sáng tạo nhé!";
      return `<article class="worker-card" data-worker="${e(id)}" data-mood="${mood}"><div class="worker-card-art">${workerPortrait(id)}<span class="worker-kana" aria-hidden="true">${mood === "offline" ? "おやすみ" : mood === "running" ? "がんばる" : "準備OK"}</span></div><div class="worker-card-copy"><div class="head"><h3><a href="${href("m", id)}">${e(wname(id))}</a></h3><span class="badge ${cls}">${mood === "running" ? info.state === "setup" ? "Đang cài đặt" : "Đang chạy" : mood === "online" ? "Online" : "Offline"}</span></div><p class="worker-caption">${caption}</p><div class="worker-current">${e(label)}</div>${mood === "running" && doing ? `<progress max="100" value="${progress}" aria-label="Tiến độ video">${progress}%</progress>` : ""}<div class="worker-meta">${live(id) ? `${Number(info.queued) || 0} video chờ${info.m?.cpu != null ? ` · CPU ${Math.round(info.m.cpu)}%` : ""}` : info.at ? `Liên lạc cuối: ${ago(info.at)}` : "Chưa từng kết nối"}</div></div></article>`;
    }).join("")}</div>`;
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
      watchJobs();
      jobsChanged();
    };
    H.es.addEventListener("put", on); H.es.addEventListener("patch", on);
    H.es.onerror = () => {
      R().banner("Mất kết nối tới server, đang thử lại…");
      if (H.es.readyState === 2) setTimeout(() => { if (H.es?.readyState === 2) listenJobs(); }, 5000);
    };
    H.es.onopen = () => R().banner("");
  }
  let jobsTimer = 0;
  function jobsChanged() {  // many small changes arrive together: draw once
    clearTimeout(jobsTimer);
    jobsTimer = setTimeout(() => { if (!H.active) return; drawSide(); qa("[data-jobs]").forEach((box) => drawJobList(box)); if (H.route.page === "dash") drawDash(); }, 120);
  }

  // ---------------------------------------------------------------- statuses
  const JOB = { queued: ["Chờ máy nhận", ""], claimed: ["Máy vừa nhận", "run"], waiting: ["Trong hàng đợi của máy", "run"], done: ["Xong", "ok"] };
  const GROUPS = { active: ["queued", "claimed", "waiting", "running", "uploading"], review: ["script_review", "refs", "review"], done: ["scheduled", "published", "done"], bad: ["error", "cancelled"] };
  const isReview = (j) => GROUPS.review.includes(j.status);
  const jobLabel = (j) => { const [t, c] = JOB[j.status] || STATUS[j.status] || [j.status || "?", ""]; return `<span class="badge ${c}">${e(t)}${j.status === "running" && j.stage ? ` · ${e(STAGE[j.stage] || j.stage)} ${Math.round((j.progress || 0) * 100)}%` : ""}</span>`; };
  const jobName = (j) => j.title || j.topic || (j.kind === "crawl" ? "Quét nguồn" : j.status === "queued" ? "AI sẽ tự chọn chủ đề" : "AI đang chọn chủ đề…");

  // ---------------------------------------------------------------- routes: #/hub, #/hub/queue, #/hub/machines, #/hub/m/<id>,
  // #/hub/c/<key>/<overview|videos|settings|machines>, #/hub/new, #/hub/import, #/hub/keys, #/hub/admins
  function parse() {
    const p = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
    if (p[0] !== "hub") return { page: "dash" };
    if (p[1] === "c" && p[2]) return { page: "channel", key: p[2], tab: ["overview", "videos", "settings", "machines"].includes(p[3]) ? p[3] : "overview" };
    if (p[1] === "m" && p[2]) return { page: "machine", id: p[2] };
    return { page: ["queue", "machines", "new", "import", "keys", "admins"].includes(p[1]) ? p[1] : "dash" };
  }
  const href = (...parts) => "#/" + ["hub", ...parts].map(encodeURIComponent).join("/");
  const go = (...parts) => { location.hash = href(...parts); };
  window.addEventListener("hashchange", () => { if (H.active) render(); });

  // ---------------------------------------------------------------- frame (the app's own menu and header)
  const avatar = (c, size = 32) => {
    const pic = c?.youtube?.avatar || c?.fb?.avatar;
    return pic ? `<img src="${e(pic)}" alt="" onerror="this.style.visibility='hidden'" style="width:${size}px;height:${size}px;border-radius:50%;object-fit:cover;flex:0 0 auto">` : `<span class="avatar" aria-hidden="true">${e((c?.name || "+").slice(0, 1).toUpperCase())}</span>`;
  };
  function drawSide() {
    const r = H.route, item = (label, ic, link, on, badge = "") => `<a href="${link}" ${on ? 'aria-current="page"' : ""}>${icon(ic)}<span class="label">${label}</span>${badge}</a>`;
    const all = jobsOf(), need = all.filter(([, j]) => isReview(j)).length, busy = all.filter(([, j]) => GROUPS.active.includes(j.status)).length;
    let html = VFStudio.brand();
    if (r.page === "channel") {
      const c = H.channels[r.key] || {}, n = jobsOf(r.key).filter(([, j]) => isReview(j)).length;
      html += item("Tất cả kênh", "back", href(), false);
      html += `<div class="chan">${avatar(c)}<div><b>${e(c.name || "Kênh")}</b><span class="muted">${e(H.cat?.languages?.[cfgOf(c).language]?.label || "")}</span></div></div>`;
      html += item("Tổng quan", "chart", href("c", r.key, "overview"), r.tab === "overview") + item("Video", "film", href("c", r.key, "videos"), r.tab === "videos", n ? `<span class="badge warn">${n} chờ duyệt</span>` : "")
        + item("Thiết lập kênh", "sliders", href("c", r.key, "settings"), r.tab === "settings") + item("Máy chạy kênh", "cpu", href("c", r.key, "machines"), r.tab === "machines");
    } else {
      const on = machines().filter(live).length;
      html += item("Tổng quan", "grid", href(), r.page === "dash", need ? `<span class="badge warn">${need} chờ duyệt</span>` : "");
      html += item("Hàng đợi", "list", href("queue"), r.page === "queue", busy ? `<span class="badge run">${busy} đang chạy</span>` : "");
      html += item("Máy", "cpu", href("machines"), r.page === "machines" || r.page === "machine", `<span class="badge ${on ? "ok" : ""}">${on}/${machines().length}</span>`);
      html += '<div class="sec">Kênh</div>' + chans().map(([k, c]) => { const n = jobsOf(k).filter(([, j]) => isReview(j)).length; return `<a href="${href("c", k, "overview")}">${avatar(c, 20)}<span class="label">${e(c.name)}</span>${n ? `<span class="badge warn">${n}</span>` : ""}</a>`; }).join("")
        + item("Kênh mới", "plus", href("new"), r.page === "new");
      if (boss()) html += '<div class="sec">Cài đặt</div>' + item("Key & provider", "gear", href("keys"), r.page === "keys") + item("Người quản trị", "heal", href("admins"), r.page === "admins");
      html += `<div style="margin-top:auto;padding:10px 12px;font-size:12px" class="muted">${e(R().email())}${boss() ? " · Admin tổng" : " · Quản trị kênh"}<br><a href="#" id="vf-out" onclick="return false">Đăng xuất</a></div>`;
    }
    q("#side").innerHTML = html + (VFStudio.companion?.() || "");
    const C = { dash: "Tổng quan", queue: "Hàng đợi", machines: "Máy", machine: "Máy", new: "Kênh mới", import: "Lấy kênh từ một máy", keys: "Key & provider", admins: "Người quản trị" };
    q("#crumbs").innerHTML = r.page === "channel"
      ? `<a href="${href()}">Tổng quan</a> <span>/</span> ${e(H.channels[r.key]?.name || r.key)} <span>/</span> ${{ overview: "Tổng quan", videos: "Video", settings: "Thiết lập kênh", machines: "Máy chạy kênh" }[r.tab]}`
      : r.page === "machine" ? `<a href="${href("machines")}">Máy</a> <span>/</span> ${e(wname(r.id))}` : C[r.page];
    const need2 = need ? `(${need}) ` : "";
    document.title = `${need2}Video Factory · Quản trị`;
  }
  function render() {
    H.route = parse();
    clearTimeout(pollLive.t);
    drawSide();
    const v = $v();
    v.onclick = null; v.oninput = null;
    const r = H.route;
    if (r.page === "channel" && !H.channels[r.key]) { v.innerHTML = `<div class="card">${emptyState("Không có kênh này trên server.", `<a class="btn" href="${href()}">Về tổng quan</a>`)}</div>`; return; }
    if (r.page === "channel" && !mine(H.channels[r.key])) { v.innerHTML = `<div class="card">${emptyState("Bạn không quản trị kênh này. Nhờ Admin tổng giao kênh cho bạn.", `<a class="btn" href="${href()}">Về tổng quan</a>`)}</div>`; return; }
    if (!boss() && ["keys", "admins", "import"].includes(r.page)) { v.innerHTML = `<div class="card">${emptyState("Trang này chỉ Admin tổng dùng được.", `<a class="btn" href="${href()}">Về tổng quan</a>`)}</div>`; return; }
    ({ dash: drawDash, queue: drawQueue, machines: drawMachines, machine: () => machineDetail(r.id), channel: drawChannel, new: () => channelForm(""), import: importFrom, keys: drawKeys, admins: drawAdmins })[r.page]();
    if (r.page === "machines" || r.page === "machine") viewOnly();
    v.scrollTop = 0;
  }
  // a channel manager looks at the machines but does not control them
  function viewOnly() {
    if (boss()) return;
    qa("#view button, #view input, #view select, #view textarea").forEach((x) => { x.disabled = true; x.title = "Chỉ Admin tổng điều khiển máy"; });
    if (!q("#view-only")) $v().insertAdjacentHTML("afterbegin", `<div id="view-only">${note("Bạn đang xem với quyền Quản trị kênh: chỉ Admin tổng thêm, đổi tên, cài đặt hay điều khiển máy.")}</div>`);
  }
  const noCat = () => (H.cat ? "" : note("Chưa có danh mục lựa chọn (ngôn ngữ, giọng đọc, model…). Danh sách này do máy worker gửi lên khi kết nối: ghép và bật ít nhất một máy (trang <b>Máy</b>), chờ khoảng một phút rồi tải lại trang.", "warn"));
  const kpi = (n, l, link) => `<${link ? `a href="${link}"` : "div"} class="kpi" style="text-decoration:none;color:inherit"><div class="n">${n}</div><div class="l">${l}</div></${link ? "a" : "div"}>`;

  // ---------------------------------------------------------------- dashboard: a manga page
  // The cover (waifu.js), a slanted strip of numbers, then one panel per channel and per machine.
  const secHead = (n, title, jp, actions = "") => `<header class="mg-sec-h"><span class="mg-num">${n}</span><h2>${title}</h2><span class="mg-jp" aria-hidden="true">${jp}</span><div class="mg-sec-act">${actions}</div></header>`;
  // every channel and machine has its own host character (the same one each time, picked from its name)
  const host = (key) => {
    const l = window.VFWaifu?.all?.() || [];
    if (!l.length) return "";
    let h = 7; for (const ch of String(key)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const m = l[h % l.length];
    return `<span class="mg-host ${m.cut ? "cut" : ""}" title="${e(m.name)}" style="--muse:${m.color}"><img src="${e(window.VFWaifu.srcOf(m))}" alt="" loading="lazy"></span>`;
  };
  function chanPanel([k, c], i) {
    const js = jobsOf(k).map(([, j]) => j), cfg = cfgOf(c), able = runners(k), review = js.filter(isReview).length, active = js.filter((j) => GROUPS.active.includes(j.status)).length;
    const pic = c?.youtube?.avatar || c?.fb?.avatar;
    return `<a class="mg-chan" href="${href("c", k, "overview")}" style="--i:${i}">${host(k)}
      <span class="mg-chan-in">
        <span class="mg-ava">${pic ? `<img src="${e(pic)}" alt="" onerror="this.remove()">` : e((c.name || "?").slice(0, 1))}</span>
        <span class="mg-chan-copy"><b>${e(c.name)}</b><small>${e(H.cat?.languages?.[cfg.language]?.label || cfg.language || "")} · ${cfg.format === "short" ? `Short ${cfg.duration_sec}s` : `${cfg.duration_min} phút`}${c.youtube?.title ? ` · ${e(c.youtube.title)}` : ""}</small></span>
        <span class="mg-chips">
          <span><b>${nf(c.youtube?.subs)}</b>người đăng ký</span><span><b>${nf(c.youtube?.views)}</b>lượt xem</span><span><b>${nf(c.youtube?.comments)}</b>bình luận</span>
          <span class="${active ? "hot" : ""}"><b>${active}</b>đang làm</span><span class="${review ? "warn" : ""}"><b>${review}</b>chờ duyệt</span><span><b>${js.filter((j) => GROUPS.done.includes(j.status)).length}</b>đã đăng</span>
        </span>
        <span class="mg-chan-foot">${able.length ? `▸ ${e(able.map(wname).join(", "))}` : '<span class="badge bad">chưa có máy chạy được</span>'}</span>
      </span></a>`;
  }
  function machinePanel(id, i) {
    const w = H.workers[id] || {}, info = w.info || {}, [label, cls] = stateOf(id), on = live(id), doing = info.doing;
    const pct = doing ? Math.max(0, Math.min(100, Math.round((Number(doing.progress) || 0) * 100))) : 0;
    return `<a class="mg-mach ${on ? "" : "off"}" href="${href("m", id)}" style="--i:${i}">${host("m" + id)}<span class="mg-chan-in">
      <span class="mg-mach-h"><b>${e(wname(id))}</b><span class="badge ${cls}">${on ? (doing ? "Đang chạy" : info.state === "setup" ? "Đang cài đặt" : "Sẵn sàng") : "Tắt"}</span></span>
      <small class="mg-mach-doing">${e(label)}</small>
      ${on && doing ? `<span class="mg-bar"><i style="width:${pct}%"></i></span>` : ""}
      <span class="mg-mach-foot">${on ? miniLoad(info.m) : `<span class="muted">${info.at ? `Liên lạc cuối ${ago(info.at)}` : "Chưa từng kết nối"}</span>`}</span>
    </span></a>`;
  }
  function drawDash() {
    const cs = chans();
    $v().innerHTML = `${VFStudio.hero(true)}${noCat()}
      <div class="mg-strip" id="dash-kpi"></div>
      <div id="dash-review"></div>
      <section class="mg-sec">${secHead("01", "Kênh của bạn", "チャンネル", `${boss() ? `<a class="btn small" href="${href("import")}">Lấy kênh từ một máy</a>` : ""}<a class="btn primary small" href="${href("new")}">✚ Kênh mới</a>`)}
        ${cs.length ? `<div class="mg-chans">${cs.map(chanPanel).join("")}</div>` : emptyState("Chưa có kênh nào trên server. Tạo kênh mới, hoặc đưa các kênh đang có trên một máy cũ lên server.", `<a class="btn primary" href="${href("new")}">Tạo kênh</a>`)}</section>
      <section class="mg-sec">${secHead("02", "Máy làm video", "マシン", `<a class="btn small" href="${href("machines")}">Quản lý máy ▸</a>`)}<div id="dash-machines"></div></section>`;
    drawDashLive();
  }
  function drawDashLive() {
    const rv = q("#dash-review"), mb = q("#dash-machines"), kp = q("#dash-kpi");
    if (kp) {
      const all = jobsOf(), ids = machines(), count = (g) => all.filter(([, j]) => GROUPS[g].includes(j.status)).length;
      const tile = (n, l, jp, link, hot) => `<${link ? `a href="${link}"` : "div"} class="mg-kpi ${hot ? "hot" : ""}"><span class="mg-chan-in"><b>${n}</b><small>${l}</small><i aria-hidden="true">${jp}</i></span></${link ? "a" : "div"}>`;
      kp.innerHTML = tile(chans().length, "Kênh", "道") + tile(count("active"), "Đang sản xuất", "作", href("queue")) + tile(count("review"), "Chờ bạn duyệt", "待", href("queue"), count("review") > 0) + tile(count("done"), "Đã đăng / xong", "済", href("queue")) + tile(`${ids.filter(live).length}/${ids.length}`, "Máy đang bật", "機", href("machines"));
    }
    if (rv) {
      const need = jobsOf().filter(([, j]) => isReview(j));
      rv.innerHTML = need.length ? `<section class="mg-sec mg-alert">${secHead("!!", "Chờ bạn duyệt", "チェック", '<span class="muted">bấm Mở để vào màn hình duyệt trên máy giữ video</span>')}<div data-jobs="review"></div></section>` : "";
      if (need.length) drawJobList(rv.querySelector("[data-jobs]"));
    }
    if (mb) {
      const ids = machines();
      mb.innerHTML = ids.length ? `<div class="mg-machs">${ids.map(machinePanel).join("")}</div>` : emptyState("Chưa có máy nào làm video.", `<a class="btn primary" href="${href("machines")}">Thêm máy</a>`);
    }
  }

  // ---------------------------------------------------------------- the video list (everywhere: queue, a channel, the dashboard)
  const FILTERS = [["", "Tất cả"], ["active", "Đang làm"], ["review", "Chờ duyệt"], ["done", "Đã đăng / xong"], ["bad", "Lỗi / đã huỷ"]];
  const filterTabs = () => `<div class="tabs" id="jf">${FILTERS.map(([k, l]) => `<button data-f="${k}" aria-pressed="${H.filter.st === k}">${l}</button>`).join("")}</div>`;
  function bindFilter() { const t = q("#jf"); if (t) t.onclick = (ev) => { const b = ev.target.closest("[data-f]"); if (!b) return; H.filter.st = b.dataset.f; qa("#jf button").forEach((x) => x.setAttribute("aria-pressed", x.dataset.f === H.filter.st)); qa("[data-jobs]").forEach(drawJobList); }; }
  function drawJobList(box) {
    if (!box) return;
    const mode = box.dataset.jobs, key = box.dataset.key || "";
    let list = jobsOf(key);
    if (mode === "review") list = list.filter(([, j]) => isReview(j));
    else if (H.filter.st) list = list.filter(([, j]) => GROUPS[H.filter.st].includes(j.status));
    if (!list.length) { box.innerHTML = `<div class="muted" style="padding:8px 0">${mode === "review" ? "" : "Chưa có video nào."}</div>`; return; }
    box.innerHTML = `<div class="table-wrap"><table><thead><tr><th>Video</th>${key ? "" : "<th>Kênh</th>"}<th>Trạng thái</th><th>Máy</th><th>Cập nhật</th><th></th></tr></thead><tbody>${list.map(([id, j]) => {
      const where = j.worker ? `${e(wname(j.worker))}${live(j.worker) ? "" : ' <span class="muted">(tắt)</span>'}` : '<span class="muted">—</span>';
      const stuck = j.status === "claimed" && now() - (j.claimed || j.updated || 0) > 15 * 60000;
      const acts = [];
      if (j.worker && j.local_id) acts.push(`<button class="btn small ${isReview(j) ? "primary" : ""}" data-open="${e(id)}" ${live(j.worker) ? "" : 'disabled title="Máy đang tắt"'}>${isReview(j) ? "Mở để duyệt" : "Mở"}</button>`);
      if (j.status === "queued") acts.push(`<button class="btn small" data-del="${e(id)}">Huỷ</button>`);
      if (["error", "cancelled"].includes(j.status) || stuck) {
        if (j.worker && j.local_id && !stuck) acts.push(`<button class="btn small" data-retry="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Thử lại trên máy đó</button>`);
        if (j.kind !== "crawl") acts.push(`<button class="btn small" data-move="${e(id)}">Giao máy khác</button>`);
      }
      if (["running", "waiting", "claimed"].includes(j.status) && j.worker && j.local_id) acts.push(`<button class="btn small danger" data-cancel="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Huỷ</button>`);
      if (["published", "scheduled"].includes(j.status) && j.worker && j.local_id) acts.push(`<button class="btn small" data-cmt="${e(id)}" ${live(j.worker) ? "" : 'disabled title="Máy đang tắt"'}>Bình luận</button>`);
      if ([...GROUPS.done, ...GROUPS.bad].includes(j.status)) acts.push(`<button class="btn small" data-hide="${e(id)}" title="Chỉ ẩn dòng này trên portal; video vẫn nằm trên máy">Ẩn khỏi danh sách</button>`);
      const bar = j.status === "running" ? `<div class="bar" style="margin-top:4px;height:5px"><i style="width:${Math.round((j.progress || 0) * 100)}%"></i></div>` : "";
      return `<tr><td><b>${e(jobName(j))}</b>${j.title && j.topic && j.title !== j.topic ? `<div class="muted" style="font-size:12px">${e(j.topic)}</div>` : ""}${j.error ? `<div class="err" style="font-size:12px">${e(j.error.slice(0, 200))}</div>` : ""}${j.youtube_id ? `<div><a href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener">Xem trên YouTube</a></div>` : ""}</td>
        ${key ? "" : `<td><a href="${href("c", j.channel, "videos")}">${e(H.channels[j.channel]?.name || j.channel || "(không rõ)")}</a></td>`}<td>${jobLabel(j)}${bar}</td><td>${where}</td><td class="muted" style="white-space:nowrap">${ago(j.updated || j.created)}</td><td><div class="row" style="gap:4px;flex-wrap:nowrap;justify-content:flex-end">${acts.join("")}</div></td></tr>`;
    }).join("")}</tbody></table></div>`;
    box.onclick = (ev) => {
      const t = ev.target.closest("button"); if (!t) return;
      const id = t.dataset.open || t.dataset.del || t.dataset.retry || t.dataset.move || t.dataset.cancel || t.dataset.hide || t.dataset.cmt, j = H.jobs[id];
      if (!j) return;
      if (t.dataset.cmt) return commentsBox(j);
      if (t.dataset.open) { leave(); return R().enter(j.worker, wname(j.worker), j.local_id); }
      if (t.dataset.del) return run(() => R().rest("DELETE", `hub/jobs/${id}`), "Đã huỷ.");
      if (t.dataset.hide) return run(() => R().rest("PATCH", `hub/jobs/${id}`, { hidden: true }));
      if (t.dataset.retry) return run(() => R().ask(j.worker, `/api/videos/${j.local_id}/retry`, "POST", {}), "Máy đó làm lại video (giữ phần đã xong).");
      if (t.dataset.cancel) return sure("Huỷ video này trên máy đang làm?", "Huỷ video").then((y) => y && run(() => R().ask(j.worker, `/api/videos/${j.local_id}/cancel`, "POST", {}), "Đã gửi lệnh huỷ."));
      if (t.dataset.move) return run(async () => {
        const r = await R().rest("POST", "hub/jobs", { channel: j.channel, q: j.channel, topic: j.topic || "", notes: j.notes || "", kind: j.kind || "video", status: "queued", by: "portal", created: now(), updated: now(), ...(j.source ? { source: j.source } : {}), ...(j.episode ? { episode: j.episode } : {}) });
        await R().rest("PATCH", `hub/jobs/${id}`, { moved: r.name });
      }, "Đã đưa lại vào hàng đợi chung.");
    };
  }
  function drawQueue() {
    $v().innerHTML = `<div class="card"><div class="head"><h2>Hàng đợi chung</h2><button class="btn small" id="jf-clean">Ẩn video đã đăng / đã huỷ</button></div>
      <div class="muted" style="margin-bottom:8px">Video của mọi kênh. Máy nào được phép chạy kênh, đủ điều kiện và đang rảnh sẽ tự nhận. Thêm video trong trang của từng kênh.</div>${filterTabs()}<div data-jobs="all"></div></div>`;
    bindFilter(); drawJobList(q("[data-jobs]"));
    q("#jf-clean").onclick = () => run(async () => { for (const [id, j] of jobsOf()) if (!j.hidden && ["published", "cancelled", "done"].includes(j.status)) await R().rest("PATCH", `hub/jobs/${id}`, { hidden: true }); });
  }

  // ---------------------------------------------------------------- a channel's workspace
  function drawChannel() {
    const r = H.route;
    ({ overview: chanOverview, videos: chanVideos, settings: () => channelForm(r.key), machines: chanMachines })[r.tab](r.key);
  }
  function chanOverview(key) {
    const c = H.channels[key], cfg = cfgOf(c), yt = c.youtube || {}, f = c.fb || {}, js = jobsOf(key).map(([, j]) => j), able = runners(key);
    $v().innerHTML = `${noCat()}${ownNote(c)}<div class="card"><div style="display:flex;gap:16px;align-items:center;flex-wrap:wrap">${avatar(c, 64)}
        <div style="flex:1;min-width:220px"><h2 style="margin:0">${e(c.name)}</h2><div class="muted">${e(H.cat?.languages?.[cfg.language]?.label || cfg.language)} · ${cfg.format === "short" ? `Short dọc ${cfg.duration_sec} giây` : `Video dài ${cfg.duration_min} phút`}${cfg.niche ? ` · ${e(cfg.niche)}` : ""}</div></div>
        <a class="btn primary" href="${href("c", key, "videos")}">${icon("plus")}Tạo video</a></div>
      <div class="kpis" style="margin-top:14px">${kpi(nf(yt.subs), "Người đăng ký")}${kpi(nf(yt.views), "Lượt xem")}${kpi(nf(yt.likes), "Lượt thích")}${kpi(nf(yt.comments), "Bình luận")}${kpi(nf(yt.videos), "Video trên YouTube")}${c.facebook ? kpi(nf(f.followers), "Theo dõi Facebook") : ""}${kpi(js.filter((j) => GROUPS.active.includes(j.status)).length, "Đang làm", href("c", key, "videos"))}${kpi(js.filter(isReview).length, "Chờ duyệt", href("c", key, "videos"))}</div></div>
      <div class="card"><div class="head"><h2>YouTube &amp; Facebook</h2>${c.has_logins ? '<button class="btn small" data-stats="1">Cập nhật thông số</button>' : ""}</div>
        <div class="grid">
          <div><label>YouTube</label>${yt.title ? `<div><b>${e(yt.title)}</b>${yt.handle ? ` <span class="muted">${e(yt.handle)}</span>` : ""}</div>` : '<div class="muted">Chưa kết nối</div>'}
            <div class="row" style="gap:6px;margin-top:6px"><button class="btn small ${yt.title ? "" : "primary"}" data-link="youtube">${yt.title ? "Đổi tài khoản" : "Kết nối YouTube"}</button>${yt.title ? '<button class="btn small" data-unlink="youtube">Ngắt</button>' : ""}</div></div>
          <div><label>Trang Facebook</label>${c.facebook ? `<div><b>${e(c.facebook)}</b></div>` : '<div class="muted">Chưa kết nối</div>'}
            <div class="row" style="gap:6px;margin-top:6px"><button class="btn small ${c.facebook ? "" : "primary"}" data-link="facebook">${c.facebook ? "Đổi Trang" : "Kết nối Facebook"}</button>${c.facebook ? '<button class="btn small" data-unlink="facebook">Ngắt</button>' : ""}</div></div>
        </div>
        <div class="muted" style="margin-top:8px">${yt.stats_at || f.stats_at ? `Số liệu lúc ${new Date(Math.max(yt.stats_at || 0, f.stats_at || 0)).toLocaleString("vi-VN")} · ` : ""}Đăng nhập lưu trên server; máy nhận khi làm video của kênh. Lần đầu cần OAuth client loại Web của Google (trang <a href="${href("keys")}">Key &amp; provider</a>).</div></div>
      <div class="card"><div class="head"><h2>Máy chạy kênh</h2><a class="btn small" href="${href("c", key, "machines")}">Chọn máy</a></div>
        ${able.length ? `<div>${able.map((id) => `<span class="badge ${live(id) ? "ok" : ""}">${e(wname(id))}${live(id) ? "" : " (tắt)"}</span>`).join(" ")}</div>` : note("Chưa có máy nào đủ điều kiện chạy kênh này. Xem trang <b>Máy chạy kênh</b> để biết máy thiếu gì.", "warn")}</div>
      <div class="card"><div class="head"><h2>Video gần đây</h2><a class="btn small" href="${href("c", key, "videos")}">Tất cả video</a></div><div data-jobs="recent" data-key="${e(key)}"></div></div>`;
    const box = q("[data-jobs]");
    drawJobList(box);
    $v().onclick = (ev) => {
      const b = ev.target.closest("[data-link],[data-unlink],[data-stats]");
      if (!b) return;
      if (b.dataset.link) return link(key, b.dataset.link);
      if (b.dataset.unlink) { const what = b.dataset.unlink === "youtube" ? "YouTube" : "Facebook"; sure(`Ngắt ${what} khỏi kênh này? Các máy sẽ không đăng được lên đó nữa (kết nối lại được bất cứ lúc nào).`, `Ngắt ${what}`).then((y) => y && (b.focus(), run(async () => { await R().fn("linkRemove", { channel: key, provider: b.dataset.unlink }); await loadChannels(); render(); }, `Đã ngắt ${what}.`))); return; }
      run(async () => { const r = await R().fn("linkStats", { channel: key }); await loadChannels(); render(); if (r.errors?.length) throw new Error(r.errors.join("; ")); }, "Đã cập nhật thông số.");
    };
  }
  function chanVideos(key) {
    const c = H.channels[key], cfg = cfgOf(c), type = cfg.content_type, story = type === "story";
    const pillars = String(cfg.topics || "").split("\n").map((t) => t.trim()).filter(Boolean), able = runners(key);
    const ph = type === "vietsub" ? "Dán link video nguồn, mỗi dòng một video.\nĐể trống: quét các nguồn của kênh để lấy video mới."
      : type === "book" ? "Để trống: làm các tập tiếp theo trong kế hoạch chuyển thể.\nHoặc gõ chủ đề, mỗi dòng một video."
      : (pillars.length ? `Để trống: AI tự ${story ? "nghĩ một tập mới" : "chọn một chủ đề"} trong các tuyến của kênh (${pillars.slice(0, 4).join(", ")}${pillars.length > 4 ? "..." : ""}).`
        : `Để trống: AI tự ${story ? "nghĩ một tập mới" : "chọn chủ đề"} theo chủ đề chính của kênh${cfg.niche ? ` (${cfg.niche})` : ""}. Thêm các tuyến chủ đề trong Thiết lập kênh để AI chọn sát hơn.`)
        + `\nHoặc tự gõ chủ đề, mỗi dòng một video. Vd: ${story ? "Mẹ chồng giấu tiền chợ và cái kết" : "Vì sao người Nhật sống thọ nhất thế giới?"}`;
    $v().innerHTML = `${noCat()}<div class="card"><h2>Tạo video mới</h2>
        ${note(`Video được tạo theo thiết lập của kênh: <b>${e({ facts: "kiến thức", story: "truyện kể", news: "tin tức", book: "chuyển thể sách", vietsub: "sub video nước ngoài" }[type] || type)}</b> · ${cfg.format === "short" ? `Short dọc ${cfg.duration_sec} giây` : `video dài ${cfg.duration_min} phút`} · ${e(H.cat?.languages?.[cfg.language]?.label || cfg.language)}${pillars.length ? ` · tuyến chủ đề: <b>${e(pillars.join(", "))}</b>` : ""}. <a href="${href("c", key, "settings")}">Sửa thiết lập kênh</a>`)}
        <label for="nv-topics">${type === "vietsub" ? "Link video nguồn (không bắt buộc)" : "Chủ đề (không bắt buộc)"}</label>
        <textarea id="nv-topics" rows="3" placeholder="${e(ph)}"></textarea>
        <div class="row" style="margin-top:10px;align-items:center">
          <button class="btn primary fit" id="nv-go">${type === "vietsub" ? "Thêm video" : "Tạo video"}</button>
          <span class="fit" style="display:flex;gap:6px;align-items:center"><label for="nv-auto" style="margin:0;white-space:nowrap">${type === "vietsub" ? "Số video quét thêm:" : type === "book" ? "Số tập:" : "Số video:"}</label><input id="nv-auto" type="number" min="1" max="20" value="1" style="width:72px"></span>
          <span class="muted" id="nv-hint"></span></div>
        <div style="margin-top:10px"><label for="nv-notes">Ghi chú thêm cho AI ở lần này (không bắt buộc)</label><input id="nv-notes" placeholder="${story ? "Vd: tập này xoay quanh chuyện chuẩn bị mâm cỗ Tết" : "Vd: tập trung vào số liệu năm nay"}"></div>
        <div class="muted" style="margin-top:8px">${able.length ? `Máy làm được kênh này: ${able.map((id) => `<b>${e(wname(id))}</b>${live(id) ? "" : " (tắt)"}`).join(", ")}. Máy rảnh sẽ tự nhận.` : `<span class="err">Chưa có máy nào đủ điều kiện chạy kênh này</span> — xem <a href="${href("c", key, "machines")}">Máy chạy kênh</a>.`}</div></div>
      <div class="card"><h2>Video của kênh</h2>${filterTabs()}<div data-jobs="channel" data-key="${e(key)}"></div></div>
      <div class="card"><div class="head"><h2 style="margin:0">Tất cả video trên YouTube</h2><button class="btn small" id="yt-load">Tải danh sách từ YouTube</button></div>
        <div class="muted">Mọi video đang có trên kênh YouTube, kể cả video không làm từ server (ghi "ngoài server").</div><div id="yt-list" style="margin-top:10px"></div></div>`;
    q("#yt-load").onclick = () => run(async () => {
      const r = await R().fn("linkVideos", { channel: key }), mine = new Set(jobsOf(key).map(([, j]) => j.youtube_id).filter(Boolean));
      const dur = (d) => { const m = /PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/.exec(d || "") || []; const h = +m[1] || 0, mi = +m[2] || 0, s = +m[3] || 0; return `${h ? h + ":" : ""}${h ? String(mi).padStart(2, "0") : mi}:${String(s).padStart(2, "0")}`; };
      const PR = { public: ["Công khai", "ok"], private: ["Riêng tư", ""], unlisted: ["Không công khai", "warn"] };
      const vs = r.videos || [], tot = vs.reduce((a, v) => ({ views: a.views + v.views, likes: a.likes + v.likes, comments: a.comments + v.comments }), { views: 0, likes: 0, comments: 0 });
      q("#yt-list").innerHTML = vs.length ? `<div class="muted" style="margin-bottom:8px"><b>${vs.length}</b> video · <b>${nf(tot.views)}</b> lượt xem · <b>${nf(tot.likes)}</b> thích · <b>${nf(tot.comments)}</b> bình luận · ${vs.filter((v) => !mine.has(v.id)).length} video ngoài server</div>
        <div class="table-wrap"><table><thead><tr><th>Video</th><th>Trạng thái</th><th class="num">Lượt xem</th><th class="num">Thích</th><th class="num">Bình luận</th><th>Đăng lúc</th></tr></thead><tbody>${vs.map((v) => {
          const [pl, pc] = v.privacy === "private" && v.publish_at ? [`Hẹn giờ ${new Date(v.publish_at).toLocaleString("vi-VN")}`, "run"] : PR[v.privacy] || [v.privacy, ""];
          return `<tr><td><div style="display:flex;gap:10px;align-items:center">${v.thumb ? `<img src="${e(v.thumb)}" alt="" loading="lazy" style="width:96px;aspect-ratio:16/9;object-fit:cover;border-radius:6px;flex:0 0 auto">` : ""}<div><a href="https://youtu.be/${e(v.id)}" target="_blank" rel="noopener"><b>${e(v.title)}</b></a><div class="muted" style="font-size:12px">${dur(v.duration)}${mine.has(v.id) ? "" : ' · <span class="badge">ngoài server</span>'}</div></div></div></td>
            <td><span class="badge ${pc}">${e(pl)}</span></td><td class="num">${nf(v.views)}</td><td class="num">${nf(v.likes)}</td><td class="num">${nf(v.comments)}</td><td class="muted" style="white-space:nowrap">${v.at ? new Date(v.at).toLocaleDateString("vi-VN") : ""}</td></tr>`; }).join("")}</tbody></table></div>` : '<div class="muted">Kênh chưa có video nào trên YouTube.</div>';
    }, "");
    bindFilter(); drawJobList(q("[data-jobs]"));
    const lines = () => q("#nv-topics").value.split("\n").map((t) => t.trim()).filter(Boolean);
    const sync = () => {
      const n = lines().length;
      q("#nv-auto").disabled = n > 0;
      if (n) q("#nv-auto").value = n;
      q("#nv-hint").textContent = n ? `Sẽ tạo ${n} video theo ${n} dòng bạn gõ.` : type === "vietsub" ? "Chưa dán link: máy quét các nguồn của kênh." : type === "book" ? "Chưa gõ chủ đề: làm các tập tiếp theo." : `Chưa gõ chủ đề: AI tự ${story ? "nghĩ nội dung từng tập" : "chọn chủ đề"}.`;
    };
    q("#nv-topics").oninput = sync; sync();
    q("#nv-go").onclick = () => run(async () => {
      const topics = lines(), n = Math.max(1, Math.min(20, +q("#nv-auto").value || 1)), notes = q("#nv-notes").value.trim();
      const add = (x) => R().rest("POST", "hub/jobs", { channel: key, q: key, notes, status: "queued", by: "portal", kind: "video", topic: "", created: now(), updated: now(), ...x });
      if (topics.length) for (const t of topics) await add({ topic: t });
      else if (type === "vietsub") await add({ kind: "crawl", count: n, topic: `Quét nguồn lấy ${n} video mới` });
      else for (let i = 0; i < n; i++) await add({});
      q("#nv-topics").value = ""; q("#nv-notes").value = ""; q("#nv-auto").value = 1; sync();
    }, "Đã đưa vào hàng đợi. Máy rảnh sẽ tự nhận.");
  }
  function chanMachines(key) {
    const c = H.channels[key], allowed = c.workers ? Object.keys(c.workers) : null;
    if (c.owner) { $v().innerHTML = ownNote(c); return; }
    $v().innerHTML = `<div class="card"><h2>Máy được chạy kênh này</h2>
      <div class="muted" style="margin-bottom:8px">Mỗi máy tự kiểm tra nó có đủ model, giọng đọc, API key và AI mà kênh cần không. Máy thiếu điều kiện không nhận video của kênh dù được chọn.</div>
      <select id="c-wmode" style="max-width:640px"><option value="auto" ${allowed ? "" : "selected"}>Mọi máy đủ điều kiện</option><option value="pick" ${allowed ? "selected" : ""}>Chỉ các máy tôi tích dưới đây</option></select>
      <div class="table-wrap" style="margin-top:10px"><table><thead><tr><th></th><th>Máy</th><th>Trạng thái</th><th>Đủ điều kiện cho kênh?</th></tr></thead><tbody>${machines().map((id) => {
        const f = fitOf(id, key), [st, cls] = stateOf(id);
        const fit = !f ? '<span class="muted">Chưa kiểm tra (máy tắt hoặc chạy bản cũ)</span>' : staleFit(f, key) ? fixList(id, f, key) : f.ok ? '<span class="badge ok">Đủ</span>' : fixList(id, f, key);
        return `<tr><td><input type="checkbox" data-w="${e(id)}" ${allowed?.includes(id) ? "checked" : ""}></td><td style="white-space:nowrap"><a href="${href("m", id)}"><b>${e(wname(id))}</b></a></td><td><span class="badge ${cls}">${e(st)}</span></td><td>${fit}</td></tr>`;
      }).join("") || `<tr><td colspan="4">${emptyState("Chưa có máy nào.", `<a class="btn primary" href="${href("machines")}">Thêm máy</a>`)}</td></tr>`}</tbody></table></div>
      <div class="savebar"><button class="btn primary" id="cm-save">Lưu</button></div></div>`;
    $v().onclick = (ev) => onFix(ev, key);
    q("#cm-save").onclick = () => run(async () => {
      const pick = q("#c-wmode").value === "pick", ws = Object.fromEntries(qa("[data-w]").filter((b) => b.checked).map((b) => [b.dataset.w, true]));
      if (pick && !Object.keys(ws).length) throw new Error("Tích ít nhất một máy, hoặc chọn \"Mọi máy đủ điều kiện\".");
      await R().rest("PATCH", `channels/${key}`, { workers: pick ? ws : null, at: now() });
      await bump(); await loadChannels(); render();
    }, "Đã lưu.");
  }
  // What a machine lacks for a channel, each with its fixes: install it on that machine, or switch the channel
  // to something the machine already has. (A machine on an older app sends only the text.)
  const installLabel = (k) => (k.startsWith("model_") ? (H.cat?.model_sets?.[k.slice(6)]?.title || k).split(" (")[0] : INSTALL[k] || k);
  // A machine on an older app sends only the text: the channel switches that answer it, worked out here
  const OLD_FIX = [
    [/^Giữ mặt nhân vật/, { face_provider: "" }, "Tắt giữ mặt nhân vật"],
    [/^Clip AI/, { ai_clips: 0 }, "Tắt clip AI"],
    [/^Chất lượng 1920/, { quality: "hd" }, "Hạ xuống 1280 px"],
    [/^Nhạc:/, { music_provider: "library" }, "Dùng nhạc trong thư mục data/music của máy"],
  ];
  const oldFix = (text) => { const m = OLD_FIX.find(([re]) => re.test(text)); return m ? { text, set: m[1], set_label: m[2] } : { text }; };
  // the machine's answer predates the channel's last change: it is checking again
  const staleFit = (f, key) => f && key && (f.rev || 0) < (H.channels[key]?.at || 0);
  function fixList(wid, f, key) {
    if (staleFit(f, key)) return '<span class="badge run">Đang kiểm tra lại…</span> <span class="muted">máy trả lời trong khoảng 30 giây</span>';
    const items = f.fixes?.length ? f.fixes : (f.missing || []).map(oldFix);
    return `<div style="display:grid;gap:6px">${items.map((x, i) => `<div><span class="badge bad">Thiếu</span> ${e(x.text)}
      ${x.install || x.set_label ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">${x.install && boss() ? `<button class="btn small" data-fix-install="${e(x.install)}" data-wid="${e(wid)}" ${live(wid) ? "" : 'disabled title="Máy đang tắt"'}>Cài ${e(installLabel(x.install))} trên máy</button>` : ""}${x.set_label ? `<button class="btn small" data-fix-set="${e(JSON.stringify(x.set))}" data-label="${e(x.set_label)}">${e(x.set_label)}</button>` : ""}</div>` : ""}</div>`).join("")}</div>`;
  }
  function onFix(ev, key) {
    const inst = ev.target.closest("[data-fix-install]"), set = ev.target.closest("[data-fix-set]");
    if (inst) return installBox(inst.dataset.wid, inst.dataset.fixInstall);
    if (!set) return;
    const change = JSON.parse(set.dataset.fixSet || "{}"), label = set.dataset.label;
    sure(`Đổi thiết lập kênh: ${label}? Mọi máy làm video của kênh sẽ dùng thiết lập mới.`, "Đổi thiết lập", false).then((y) => y && (set.focus(), run(async () => {
      const c = H.channels[key];
      await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgOf(c), ...change }), at: now() });
      await bump(); await loadChannels(); render();
    }, `Đã đổi: ${label}. Các máy kiểm tra lại trong khoảng 30 giây.`)));
  }
  // Install on one machine, in a window that shows the machine's own install log until it is done
  async function installBox(wid, k) {
    const ok = await sure(`Cài ${installLabel(k)} trên máy ${wname(wid)}? Trong lúc cài, máy không nhận video mới.`, "Cài", false);
    if (!ok) return;
    const box = document.createElement("div");
    box.style.cssText = "position:fixed;inset:0;z-index:9995;background:rgba(0,0,0,.55);display:grid;place-items:center;padding:16px";
    box.innerHTML = `<div class="card" style="width:min(680px,100%);margin:0"><div class="head"><h2 style="margin:0">Cài ${e(installLabel(k))} · ${e(wname(wid))}</h2><button class="btn small" id="ib-close">Đóng</button></div>
      <div id="ib-state" class="muted">Đang gửi lệnh cài tới máy…</div><pre id="ib-log" style="white-space:pre-wrap;max-height:300px;overflow:auto;font-size:12px;margin-top:8px"></pre>
      <div class="muted" style="margin-top:6px">Đóng cửa sổ này không dừng việc cài; xem tiếp ở trang máy.</div></div>`;
    document.body.appendChild(box);
    let open = true;
    box.querySelector("#ib-close").onclick = () => { open = false; box.remove(); };
    try {
      await R().ask(wid, `/api/system/install/${encodeURIComponent(k)}`, "POST", {});
      const started = now();
      while (open) {
        await new Promise((r) => setTimeout(r, 3000));
        let r; try { r = await R().ask(wid, "/api/system/tasks", "GET", undefined, 20000); } catch { continue; }
        const t = (r.tasks || []).find((x) => x.status === "running") || (r.tasks || [])[0];
        if (!open) break;
        if (t) {
          box.querySelector("#ib-state").innerHTML = `<b>${e(t.title)}</b> — ${t.status === "running" ? '<span class="badge run">đang cài</span>' : t.status === "done" ? '<span class="badge ok">xong</span>' : '<span class="badge bad">lỗi</span>'}`;
          box.querySelector("#ib-log").textContent = (t.log || []).slice(-14).join("\n");
        }
        if (t && t.status !== "running" && now() - started > 5000) {
          if (t.status === "done") box.querySelector("#ib-state").insertAdjacentHTML("beforeend", " · máy kiểm tra lại điều kiện của các kênh trong khoảng 30 giây");
          break;
        }
      }
    } catch (err) { box.querySelector("#ib-state").innerHTML = `<span class="err">${e(err.message)}</span>`; }
  }
  function aiOptions(cur) {
    const opts = [["", "Mặc định của máy"]];
    for (const [p, t] of Object.entries(H.cat?.llm || {})) opts.push([p, t]);
    for (const m of H.cat?.codex_models || []) opts.push([`codex/${m.model}`, `Codex · ${m.model}`]);
    if (cur && !opts.some(([v]) => v === cur)) opts.push([cur, cur]);
    return opts.map(([v, t]) => `<option value="${e(v)}" ${v === (cur || "") ? "selected" : ""}>${e(t)}</option>`).join("");
  }
  // The channel's settings: a menu of sections on the left, one card per section, a save bar that wakes up
  // when something changed. Field definitions (labels, choices, hints) are the app's own (CH_FIELDS, field).
  const SECTIONS = [
    ["basic", "Cơ bản", "Tên, ngôn ngữ, loại nội dung và độ dài video."],
    ["content", "Nội dung", "AI dựa vào đây để chọn chủ đề, tìm hiểu và viết."],
    ["review", "Các bước duyệt", "Bước nào bạn muốn tự xem; bỏ chọn thì bước đó tự chạy qua."],
    ["gen", "Chất lượng & nguồn gen", "Máy nào làm video của kênh cũng dùng các lựa chọn này. \"Theo máy\" = cài đặt riêng của máy đó."],
    ["voice", "Giọng đọc", "Engine, giọng và cách đọc."],
    ["look", "Hình ảnh & hiệu ứng", "Phong cách ảnh, chuyển cảnh, tông màu, thumbnail."],
    ["subs", "Phụ đề & âm thanh", "Phụ đề chèn vào video, nhạc nền, tiếng động."],
    ["title", "Tiêu đề", "Cách AI đặt tiêu đề video."],
    ["youtube", "YouTube", "Chế độ đăng, giờ công khai, danh mục."],
    ["facebook", "Facebook", "Đăng lên Trang và boost quảng cáo."],
    ["comments", "Bình luận", "AI trả lời bình luận dưới video."],
    ["source", "Nguồn nội dung", "Kênh Sub video và kênh Chuyển thể sách."],
  ];
  const SECTION_OF = {
    content_type: "basic", niche: "content", audience: "content", tone: "content", topics: "content", script_rules: "content", research: "content", characters: "content",
    ai_review: "review", script_review: "review", ask_refs: "review", auto_publish: "review",
    title_style: "title", title_rules: "title",
    transition: "look", look: "look", motion_strength: "look", thumb_font: "look", thumb_layout: "look", marketing: "look", ai_clips: "look", style_prompt: "look", negative_prompt: "look", thumb_color: "look",
    subtitle_style: "subs", subtitle_highlight: "subs", subtitle_enabled: "subs", subtitle_font: "subs", subtitle_size: "subs", subtitle_color: "subs", music_mood: "subs", sfx: "subs",
    character_voices: "voice", voice_direction: "voice", voice_pace: "voice", voice_master: "voice",
    privacy: "youtube", publish_time: "youtube", category_id: "youtube", made_for_kids: "youtube",
    auto_reply: "comments", reply_style: "comments", reply_daily: "comments", reply_days: "comments", comment_every: "comments",
  };
  // "Theo máy" says what that is: each machine that may make the channel reports its own defaults
  function machineDefaults(c) {
    const cat = H.cat || {}, ids = machines().filter((id) => H.workers[id]?.caps && (!c?.workers || c.workers[id]));
    if (!ids.length) return;
    const apiLabel = (kind, id) => (cat.api_providers?.[kind] || []).find((p) => p.id === id)?.label;
    const wfLabel = (w) => { const m = Object.values(cat.model_sets || {}).find((x) => x.workflow === w); return m ? `${m.title.split(" (")[0]} · ${w}` : w; };
    const IMG = { comfyui: "ComfyUI trên máy", placeholder: "Giả lập (không GPU)" }, MUS = { comfyui: "ACE-Step (ComfyUI)", local_musicgen: "MusicGen trên máy", library: "Thư mục data/music", none: "Không nhạc" };
    const what = {
      quality: (d) => (d.image_long_edge ? (+d.image_long_edge >= 1920 ? `Full HD · ảnh ${d.image_long_edge} px` : `HD · ảnh ${d.image_long_edge} px`) : ""),
      image_provider: (d) => (d.image_backend ? IMG[d.image_backend] || apiLabel("image", d.image_backend) || d.image_backend : ""),
      image_workflow: (d) => (d.image_workflow ? wfLabel(d.image_workflow) : ""),
      music_provider: (d) => (d.music_backend ? MUS[d.music_backend] || apiLabel("music", d.music_backend) || d.music_backend : ""),
      // a machine on an older app does not say its default AI: the first one it can use, in the app's own order
      writer_ai: (d, c) => { const p = d.writer || ["claude_code", "codex", "anthropic"].find((k) => c.llm?.[k]); return p ? cat.llm?.[p] || p : ""; },
      reviewer_ai: (d, c) => { const p = d.reviewer || d.writer || ["claude_code", "codex", "anthropic"].find((k) => c.llm?.[k]); return p ? `${cat.llm?.[p] || p}${d.reviewer ? "" : " (giống AI viết)"}` : ""; },
    };
    for (const [k, fn] of Object.entries(what)) {
      const sel = q("#c-" + k), opt = sel?.querySelector('option[value=""]');
      if (!sel || !opt) continue;
      const vals = ids.map((id) => [wname(id), fn(H.workers[id].caps.defaults || {}, H.workers[id].caps), id]).filter(([, v]) => v);
      if (!vals.length) continue;
      const kinds = [...new Set(vals.map(([, v]) => v))], base = opt.textContent.split(":")[0].split(" (")[0];
      opt.textContent = kinds.length === 1 ? `${base}: ${kinds[0]}` : `${base} (mỗi máy một khác)`;
      sel.parentElement.querySelector(".vf-mdef")?.remove();
      sel.insertAdjacentHTML("afterend", `<div class="muted vf-mdef" style="font-size:12px;margin-top:4px">${vals.map(([n, v, id]) => `<a href="${href("m", id)}" title="Đổi mặc định của máy này">${e(n)}</a>: <b>${e(v)}</b>`).join(" · ")}</div>`);
    }
  }
  // ---------------------------------------------------------------- a new channel: let AI find a niche worth making
  // Claude Opus 5.5 (high effort) on a machine searches the web for what this market watches but few make well, and
  // answers with ideas; one click fills the form. The research runs on the machine; this page asks for it until done.
  const NKEY_R = () => `vf-niche-${R().uid()}`;
  const nicheMachine = () => machines().find((id) => live(id) && H.workers[id]?.caps?.llm?.claude_code) || machines().find((id) => live(id) && H.workers[id]?.caps?.llm?.anthropic);
  function nicheBox() {
    const box = q("#niche"); if (!box) return;
    let saved = {}; try { saved = JSON.parse(localStorage.getItem(NKEY_R()) || "{}"); } catch {}
    const marketOf = (l) => ({ vi: "Việt Nam", ja: "Nhật Bản", en: "Hoa Kỳ", ko: "Hàn Quốc" })[l] || "";
    box.innerHTML = `<section class="card" id="sec-niche" style="border-color:var(--primary,#7c5cff)"><div class="head"><h2 style="margin:0">✨ Tìm ngách kênh bằng AI</h2><span class="badge">Claude Opus 5.5 · effort high · tìm trên web</span></div>
      <div class="lead">AI tìm trên YouTube và web: nội dung khán giả ở thị trường này đang xem nhiều nhưng <b>ít kênh làm, hoặc làm chưa tốt</b>, hợp với kênh làm bằng AI. Mỗi ý tưởng có bằng chứng, mức cạnh tranh và điểm khả năng thành công; bấm <b>Dùng ý tưởng này</b> để điền sẵn form. Mất khoảng 5–15 phút.</div>
      <div class="grid">
        <div><label for="n-market">Thị trường (quốc gia)</label><input id="n-market" value="${e(saved.market || "")}" placeholder="${e(marketOf(q("#c-language").value) || "Việt Nam")}"></div>
        <div><label for="n-format">Định dạng</label><select id="n-format"><option value="">AI tự chọn</option><option value="long">Video dài 16:9</option><option value="short">Short dọc 9:16</option></select></div>
        <div class="wide"><label for="n-hint">Bạn muốn hướng về đâu? (không bắt buộc)</label><textarea id="n-hint" rows="2" placeholder="Vd: chuyện gia đình, lịch sử, tâm linh… hoặc để trống cho AI tự tìm">${e(saved.hint || "")}</textarea></div></div>
      <div class="row" style="margin-top:10px;align-items:center;gap:10px"><button class="btn primary fit" id="n-go">Research</button><span class="muted" id="n-state"></span></div>
      <div id="n-out" style="margin-top:12px"></div></section>`;
    if (saved.format) q("#n-format").value = saved.format;
    q("#c-language").addEventListener("change", () => { q("#n-market").placeholder = marketOf(q("#c-language").value) || "Việt Nam"; });
    const state = q("#n-state"), out = q("#n-out"), go = q("#n-go");
    const store = (x) => { saved = { ...saved, ...x }; try { localStorage.setItem(NKEY_R(), JSON.stringify(saved)); } catch {} };
    const comp = { "thấp": "ok", "vừa": "warn", "cao": "bad" };
    const draw = (res) => {
      const ideas = res.ideas || [];
      out.innerHTML = `${res.summary ? `<div class="note" style="margin-bottom:10px"><b>${e(res.market || "")}</b> — ${e(res.summary)}</div>` : ""}
        <div style="display:grid;gap:12px">${ideas.map((x, i) => `<div class="card" style="margin:0">
          <div class="head"><div><h2 style="margin:0">${i + 1}. ${e(x.name || x.niche || "Ý tưởng")}</h2><div class="muted" style="margin-top:2px">${e(x.niche || "")}</div></div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${x.score != null ? `<span class="badge ${x.score >= 70 ? "ok" : x.score >= 50 ? "warn" : ""}">Khả năng ${e(x.score)}/100</span>` : ""}${x.competition ? `<span class="badge ${comp[x.competition] || ""}">Cạnh tranh ${e(x.competition)}</span>` : ""}<span class="badge">${x.format === "short" ? "Short" : `Video dài${x.duration_min ? ` ~${e(x.duration_min)} phút` : ""}`}</span>
            <button class="btn primary small" data-use="${i}">Dùng ý tưởng này</button></div></div>
          <div class="grid" style="margin-top:8px">
            ${[["Góc riêng", x.angle], ["Khán giả", x.audience], ["Nhu cầu", x.demand], ["Đối thủ", x.competition_note], ["Vì sao kênh mới thắng được", x.why_win], ["Rủi ro", x.risks]].filter(([, v]) => v).map(([t, v]) => `<div><div class="muted" style="font-size:12px">${t}</div><div>${e(v)}</div></div>`).join("")}</div>
          ${(x.pillars || []).length ? `<div style="margin-top:8px;display:flex;gap:4px;flex-wrap:wrap">${x.pillars.map((p) => `<span class="badge">${e(p)}</span>`).join("")}</div>` : ""}
          ${(x.first_videos || []).length ? `<details style="margin-top:8px"><summary>5 video đầu tiên</summary><ol style="margin:6px 0 0 18px">${x.first_videos.map((t) => `<li>${e(t)}</li>`).join("")}</ol></details>` : ""}
          ${(x.sources || []).length ? `<details style="margin-top:4px"><summary>Nguồn (${x.sources.length})</summary><ul style="margin:6px 0 0 18px">${x.sources.filter((s) => /^https?:\/\//.test(s?.url || "")).map((s) => `<li><a href="${e(s.url)}" target="_blank" rel="noopener noreferrer">${e(s.title || s.url)}</a></li>`).join("")}</ul></details>` : ""}
        </div>`).join("")}</div>`;
      out.onclick = (ev) => {
        const b = ev.target.closest("[data-use]"); if (!b) return;
        const x = ideas[+b.dataset.use] || {}, set = (id, v) => { const el = q("#c-" + id); if (el && v != null && v !== "") { el.value = v; el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true })); } };
        set("name", x.name); set("niche", x.niche); set("audience", x.audience); set("tone", x.tone);
        set("topics", (x.pillars || []).join("\n"));
        if (x.format === "long" || x.format === "short") set("format", x.format);
        if (x.format !== "short" && x.duration_min) set("duration_min", Math.max(1, Math.min(30, Math.round(+x.duration_min) || 8)));
        if (x.angle) { const r = q("#c-script_rules"); if (r && !r.value.trim()) set("script_rules", `Góc riêng của kênh: ${x.angle}`); }
        VFStudio.reveal(q("#sec-basic"));
        toast(`Đã điền theo ý tưởng "${x.name || x.niche}". Xem lại rồi bấm Tạo kênh.`);
      };
    };
    const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    let polling = false;
    const poll = async (wid, id) => {
      if (polling) return; polling = true; go.disabled = true;
      try {
        for (;;) {
          if (!q("#n-state")) return;  // left the page: the research keeps running, it is picked up on return
          let r; try { r = await R().ask(wid, `/api/research/niche/${encodeURIComponent(id)}`, "GET", undefined, 30000); } catch { r = null; }
          if (!q("#n-state")) return;
          if (r?.status === "done") { store({ result: r.result, task: null }); state.innerHTML = `<span class="badge ok">Xong</span> sau ${mmss(r.elapsed || 0)} · ${e(r.by || "")}`; draw(r.result); return; }
          if (r?.status === "error") { store({ task: null }); state.innerHTML = `<span class="err">${e(r.error || "Lỗi")}</span>`; return; }
          if (r?.status === "missing") { store({ task: null }); state.textContent = "Máy đã khởi động lại giữa chừng; bấm Research để chạy lại."; return; }
          state.innerHTML = `<span class="badge run">Đang nghiên cứu</span> trên máy <b>${e(wname(wid))}</b>${r ? ` · ${mmss(r.elapsed || 0)}` : ""} — thường 5–15 phút; rời trang vẫn chạy tiếp.`;
          await new Promise((ok) => setTimeout(ok, 8000));
        }
      } finally { polling = false; if (q("#n-go")) go.disabled = false; }
    };
    go.onclick = () => run(async () => {
      const wid = nicheMachine();
      if (!wid) throw new Error("Cần một máy đang bật có Claude Code (hoặc Claude API) để nghiên cứu.");
      const p = { language: q("#c-language").value, market: q("#n-market").value.trim(), format: q("#n-format").value, hint: q("#n-hint").value.trim() };
      store({ market: p.market, format: p.format, hint: p.hint });
      out.innerHTML = "";
      const r = await R().ask(wid, "/api/research/niche", "POST", p, 60000).catch((err) => {
        throw /404|not found/i.test(err.message) ? new Error(`Máy ${wname(wid)} đang chạy bản cũ, chưa có tính năng này. Máy tự cập nhật khi rảnh (hoặc mở app trên máy và cập nhật).`) : err;
      });
      store({ task: { wid, id: r.id } });
      poll(wid, r.id);
    });
    if (saved.task?.wid && saved.task?.id) poll(saved.task.wid, saved.task.id);
    else if (saved.result) { draw(saved.result); state.innerHTML = '<span class="muted">Kết quả lần trước. Bấm Research để tìm lại.</span>'; }
  }
  function channelForm(key) {
    const c = key ? H.channels[key] : { name: "" }, cfg = cfgOf(c), cat = H.cat || {};
    if (!H.cat) { $v().innerHTML = noCat(); return; }
    const sel = (k, label, opts, hint = "") => `<div><label for="c-${k}">${label}</label><select id="c-${k}">${opts.map(([v, t]) => `<option value="${e(v)}" ${String(v) === String(cfg[k] ?? "") ? "selected" : ""}>${e(t)}</option>`).join("")}</select>${hint ? `<div class="muted" style="margin-top:3px">${hint}</div>` : ""}</div>`;
    const prov = (kind, ref) => (cat.api_providers?.[kind] || []).filter((p) => !ref || p.ref).map((p) => [p.id, `${p.label} — API`]);
    const defs = CH_FIELDS.flatMap(([, fs]) => fs), bySection = {};
    for (const f of defs) (bySection[SECTION_OF[f.key] || (f.key.startsWith("boost") || f.key.startsWith("fb_") ? "facebook" : "source")] ||= []).push(f);
    const grid = (fs) => {  // checkboxes as a list of switches, the rest in a two-column grid
      const checks = fs.filter((f) => f.type === "check"), other = fs.filter((f) => f.type !== "check");
      return `${other.length ? `<div class="grid">${other.map((f) => field(f, cfg[f.key])).join("")}</div>` : ""}${checks.length ? `<div class="vf-checks">${checks.map((f) => field(f, cfg[f.key])).join("")}</div>` : ""}`;
    };
    const extra = {
      basic: `<div class="grid">
          <div><label for="c-name">Tên kênh</label><input id="c-name" value="${e(c.name)}" placeholder="Vd: Chuyện Nhà Mình"></div>
          ${sel("language", "Ngôn ngữ", Object.entries(cat.languages || {}).map(([k, l]) => [k, l.label]))}
          ${sel("format", "Định dạng", [["long", "Video dài 16:9"], ["short", "Short dọc 9:16"]])}
          <div data-when-format="long"><label for="c-duration_min">Thời lượng (phút)</label><input id="c-duration_min" type="number" min="1" max="30" value="${e(cfg.duration_min)}"></div>
          <div data-when-format="short"><label for="c-duration_sec">Thời lượng (giây)</label><input id="c-duration_sec" type="number" min="15" max="180" value="${e(cfg.duration_sec)}"></div></div>
          ${boss() && Object.values(H.members || {}).some((m) => m?.email) ? `<div style="margin-top:16px"><label>Người quản trị kênh</label><div class="muted" style="margin:-2px 0 4px">Người được tích thấy và quản trị kênh này: video, thiết lập, kết nối YouTube / Facebook. Admin tổng luôn có toàn quyền.</div>
            <div class="vf-checks">${Object.entries(H.members).filter(([, m]) => m?.email).map(([k, m]) => `<label class="check"><input type="checkbox" data-mgr="${e(k)}" ${c.managers?.[k] ? "checked" : ""}> ${e(m.email)}</label>`).join("")}</div></div>` : ""}`,
      gen: `<div class="grid">
          ${sel("quality", "Chất lượng", Object.entries(cat.quality || { "": "Theo máy" }))}
          ${sel("image_provider", "Nguồn ảnh", [["", "Theo máy"], ["comfyui", "ComfyUI trên máy (miễn phí, cần GPU và model)"], ["placeholder", "Giả lập (không GPU)"], ...prov("image")])}
          ${sel("image_workflow", "Model ảnh (khi dùng ComfyUI)", [["", "Theo máy"], ...(cat.workflows || []).map((w) => [w, `${w}${(Object.values(cat.model_sets || {}).find((m) => m.workflow === w)?.title || "").replace(/^(.+)$/, " — $1")}`])])}
          ${sel("face_provider", "Giữ mặt nhân vật", [["", "Tắt"], ["comfyui", "ComfyUI (FLUX 3 Klein, card ≥ 20 GB)"], ...prov("image", true)])}
          ${sel("music_provider", "Nguồn nhạc", [["", "Theo máy"], ["comfyui", "ACE-Step (ComfyUI)"], ["library", "Thư mục data/music của máy"], ["none", "Không nhạc"], ...(cat.api_providers?.music || []).map((p) => [p.id, p.label])])}
          <div><label for="c-writer_ai">AI viết kịch bản</label><select id="c-writer_ai">${aiOptions(cfg.writer_ai)}</select></div>
          <div><label for="c-reviewer_ai">AI duyệt kịch bản</label><select id="c-reviewer_ai">${aiOptions(cfg.reviewer_ai)}</select></div></div>`,
      voice: `<div class="grid">
          <div><label for="c-tts_engine">Engine</label><select id="c-tts_engine"></select></div>
          <div><label for="c-tts_voice">Giọng</label><input id="c-tts_voice" list="c-voices" value="${e(cfg.tts_voice)}" placeholder="(mặc định)"><datalist id="c-voices"></datalist><div class="muted" id="c-vnote" style="margin-top:3px"></div></div>
          <div><label for="c-tts_speed">Tốc độ</label><input id="c-tts_speed" type="number" step="0.05" min="0.5" max="2" value="${e(cfg.tts_speed)}"></div>
          <div class="wide"><label for="c-pronunciations">Cách đọc riêng (mỗi dòng: từ=cách đọc)</label><textarea id="c-pronunciations" rows="2" placeholder="YouTube=diu túp">${e(cfg.pronunciations)}</textarea></div></div>`,
    };
    const sections = SECTIONS.filter(([id]) => extra[id] || bySection[id]?.length);
    $v().innerHTML = `${ownNote(c)}<style>
        .vf-set{display:grid;grid-template-columns:210px minmax(0,1fr);gap:20px;align-items:start}
        .vf-set nav{position:sticky;top:12px;display:grid;gap:2px}
        .vf-set nav a{padding:8px 12px;border-radius:8px;color:var(--muted,#9ca3af);text-decoration:none;font-size:14px}
        .vf-set nav a:hover{background:var(--surface-2,rgba(255,255,255,.04));color:var(--text)}
        .vf-set nav a.on{background:var(--surface-2,rgba(255,255,255,.06));color:var(--text);font-weight:600;box-shadow:inset 3px 0 0 var(--primary,#3b82f6)}
        .vf-set section.card{scroll-margin-top:12px}
        .vf-set section .lead{color:var(--muted,#9ca3af);margin:-4px 0 14px;font-size:14px}
        .vf-set .grid{gap:14px 18px}
        .vf-checks{display:grid;gap:10px;margin-top:14px}
        .vf-checks label.check{padding:10px 12px;border:1px solid var(--border);border-radius:10px;align-items:flex-start;line-height:1.45}
        .vf-set .savebar{position:sticky;bottom:0;z-index:5}
        .vf-dirty{color:#f59e0b;font-weight:600}
        @media (max-width:900px){.vf-set{grid-template-columns:1fr}.vf-set nav{position:static;display:flex;flex-wrap:wrap}}
      </style>
      <div class="vf-set"><nav aria-label="Các mục thiết lập">${sections.map(([id, t], i) => `<a href="#" data-sec="${id}" class="${i ? "" : "on"}">${e(t)}</a>`).join("")}</nav>
      <div><div class="card" style="margin-bottom:14px"><h2 style="margin:0">${key ? `Thiết lập kênh · ${e(c.name)}` : "Kênh mới"}</h2>
        ${key ? "" : `<div class="muted" style="margin-top:6px">Chỉ cần điền <b>Tên kênh</b>, <b>Ngôn ngữ</b> và <b>Chủ đề chính</b> (mục Nội dung). Mọi mục khác đã có mặc định dùng được ngay.</div>`}</div>
        ${key ? "" : '<div id="niche"></div>'}
        ${sections.map(([id, t, lead]) => `<section class="card" id="sec-${id}"><h2>${e(t)}</h2><div class="lead">${lead}</div>${extra[id] || ""}${bySection[id] ? grid(bySection[id]) : ""}</section>`).join("")}
        <div class="savebar"><button class="btn primary" id="c-save" ${c.owner ? 'disabled title="Sửa trên máy chạy kênh này"' : ""}>${key ? "Lưu thiết lập" : "Tạo kênh"}</button><a class="btn" href="${key ? href("c", key, "overview") : href()}">Huỷ</a><span class="muted" id="c-dirty">${key ? "Chưa có thay đổi" : ""}</span><span class="spacer"></span>${key && !c.owner ? '<button class="btn danger" id="c-delete">Xoá kênh khỏi server</button>' : ""}</div>
      </div></div>`;
    const view = $v();
    VFStudio.portalSettings(q(".vf-set"));
    const showFormat = () => qa("[data-when-format]").forEach((d) => (d.style.display = d.dataset.whenFormat === q("#c-format").value ? "" : "none"));
    const showSource = () => { const t = q("#c-content_type")?.value; const s = q("#sec-source"); if (s) s.style.display = ["vietsub", "book"].includes(t) ? "" : "none"; const n = q('[data-sec="source"]'); if (n) n.style.display = s?.style.display || ""; };
    // long answers get room: bigger boxes for the long ones, and every box grows with what is typed
    const ROWS = { topics: 7, characters: 7, script_rules: 5, sources: 5, reply_style: 4, title_rules: 4, pronunciations: 3, style_prompt: 3 };
    const grow = (t) => { t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight + 2, 640) + "px"; };
    qa(".vf-set textarea").forEach((t) => { const k = t.id.replace(/^c-/, ""); if (ROWS[k]) t.rows = ROWS[k]; t.style.resize = "vertical"; t.addEventListener("input", () => grow(t)); if (t.value) grow(t); });
    q("#c-format").addEventListener("change", showFormat); showFormat();
    q("#c-content_type")?.addEventListener("change", showSource); showSource();
    // unsaved changes: the save bar says so
    let dirty = false;
    view.oninput = view.onchange = (ev) => { if (!ev.target.closest(".vf-set section, .vf-set .card")) return; if (!dirty) { dirty = true; const d = q("#c-dirty"); if (d) { d.textContent = "● Có thay đổi chưa lưu"; d.className = "vf-dirty"; } } };
    const vprov = (id) => (cat.api_providers?.voice || []).find((p) => p.id === id);
    const voices = async () => {
      const eng = q("#c-tts_engine").value, dl = q("#c-voices"), hint = q("#c-vnote");
      dl.innerHTML = ""; hint.textContent = "";
      const p = vprov(eng);
      if (p) { dl.innerHTML = (p.voices || [p.voice]).filter(Boolean).map((v) => `<option value="${e(v.id ?? v)}">${e(v.name ?? v)}</option>`).join(""); return; }
      const w = machines().find((id) => live(id) && H.workers[id]?.caps?.voices?.[eng]);
      if (!w) { hint.textContent = "Bật một máy có engine này để chọn từ danh sách giọng; hoặc gõ tên giọng."; return; }
      try { const r = await R().ask(w, `/api/voices?engine=${encodeURIComponent(eng)}`, "GET", undefined, 30000); if (q("#c-tts_engine")?.value === eng) dl.innerHTML = (r.voices || []).map((v) => `<option value="${e(v.id)}">${e(v.name)}</option>`).join(""); } catch {}
    };
    const engines = () => {
      const L = cat.languages?.[q("#c-language").value] || { engines: [], default_engine: "" }, cur = cfg.tts_engine || L.default_engine;
      const opts = [...L.engines.filter((k) => cat.engines?.[k]).map((k) => [k, cat.engines[k].label]), ...(cat.api_providers?.voice || []).map((p) => [p.id, `${p.label} — API`])];
      q("#c-tts_engine").innerHTML = opts.map(([k, t]) => `<option value="${e(k)}" ${k === cur ? "selected" : ""}>${e(t)}</option>`).join("");
      voices();
    };
    q("#c-language").addEventListener("change", () => { cfg.tts_engine = ""; q("#c-tts_voice").value = ""; engines(); });
    q("#c-tts_engine").addEventListener("change", () => { q("#c-tts_voice").value = ""; voices(); });
    engines();
    if (!key) nicheBox();
    machineDefaults(c);
    const read = () => {
      const out = { ...cfg };
      for (const k of ["language", "format", "quality", "image_provider", "image_workflow", "face_provider", "music_provider", "writer_ai", "reviewer_ai", "tts_engine", "tts_voice", "pronunciations"]) out[k] = q("#c-" + k)?.value ?? "";
      for (const k of ["duration_min", "duration_sec", "tts_speed"]) out[k] = +q("#c-" + k).value;
      for (const f of defs) { const el = q("#c-" + f.key); if (el) out[f.key] = f.type === "check" ? el.checked : f.type === "number" ? +el.value : el.value; }
      for (const k of ["handed_over", "hub_key", "hub_at", "hub_files_at", "hub_unlinked"]) delete out[k];
      return out;
    };
    q("#c-delete")?.addEventListener("click", async () => { if (await sure(`Xoá kênh "${c.name}" khỏi server? Video đã làm vẫn nằm trên các máy; máy sẽ không nhận video mới của kênh này nữa.`, "Xoá kênh")) run(async () => { await R().rest("DELETE", `chfiles/${key}`).catch(() => {}); await R().rest("DELETE", `channels/${key}`); await bump(); await loadChannels(); go(); }, "Đã xoá kênh."); });
    q("#c-save").onclick = () => run(async () => {
      const name = q("#c-name").value.trim();
      if (!name) { VFStudio.reveal(q("#c-name")); throw new Error("Đặt tên kênh."); }
      const slot = String(q("#c-publish_time")?.value || "").trim();
      if (slot && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(slot)) { VFStudio.reveal(q("#sec-youtube")); throw new Error("Giờ công khai phải có dạng HH:MM, ví dụ 19:30."); }
      let k = key;
      if (!k) { k = slug(name); for (let i = 2; H.channels[k]; i++) k = `${slug(name)}-${i}`; }
      const mgr = Object.fromEntries(qa("[data-mgr]").filter((b) => b.checked).map((b) => [b.dataset.mgr, true]));
      const managers = boss() ? (qa("[data-mgr]").length ? { managers: Object.keys(mgr).length ? mgr : null } : {}) : key ? {} : { managers: { [myKey()]: true } };
      await R().rest("PATCH", `channels/${k}`, { name, config: JSON.stringify(read()), at: now(), from: "portal", ...(key ? {} : { owner: "" }), ...managers });
      await bump(); await loadChannels();
      if (key) { dirty = false; const d = q("#c-dirty"); if (d) { d.textContent = "Đã lưu"; d.className = "muted"; } drawSide(); } else go("c", k, "overview");
    }, key ? "Đã lưu. Các máy kiểm tra lại điều kiện trong khoảng 30 giây." : "Đã tạo kênh.");
  }
  // Sign-in in a small window: opened at the click (so no pop-up blocker), pointed to Google / Facebook once the server answers
  function link(key, provider) {
    const w = window.open("about:blank", "vf-link", "width=560,height=720");
    run(async () => {
      try { const r = await R().fn("linkStart", { channel: key, provider }); if (w) w.location = r.url; else location.href = r.url; } catch (err) { w?.close(); throw err; }
    });
  }
  window.addEventListener("message", (ev) => {
    if (ev.data?.vf !== "link") return;
    if (ev.data.ok) say(ev.data.provider === "youtube" ? "Đã kết nối YouTube." : "Đã kết nối Facebook.");
    loadChannels().then(() => { if (H.active) render(); });
  });
  async function freshStats() {  // every connected channel's numbers again when older than 6 hours (one call per channel)
    if (freshStats.busy) return;
    freshStats.busy = true;
    try {
      let changed = false;
      for (const [k, c] of chans()) {
        const publicOnly = !c?.has_logins && c?.youtube?.channel_id;  // no login on the server yet: the public avatar at least
        if (!c?.has_logins && !publicOnly) continue;
        const at = publicOnly ? (c.youtube.public_at || 0) : Math.min(...[c.youtube?.stats_at, c.fb?.stats_at].filter(Boolean), Infinity);
        if (at && at !== Infinity && now() - at < 6 * 3600000) continue;
        await R().fn("linkStats", { channel: k }).then(() => { changed = true; }).catch(() => {});
      }
      if (changed) { await loadChannels(); if (H.active && ["dash", "channel"].includes(H.route.page)) render(); }
    } finally { freshStats.busy = false; }
  }
  function importFrom() {
    const on = machines().filter(live);
    $v().innerHTML = `<div class="card"><h2>Lấy kênh từ một máy</h2>
      <p>Máy được chọn đưa <b>mọi kênh của nó</b> lên server: thiết lập, nhân vật và ảnh chân dung, trí nhớ series, kế hoạch sách, đăng nhập YouTube / Facebook của kênh, cùng <b>API key, token Claude Code / Codex, file client_secret YouTube</b> của máy đó. Từ đó kênh chạy theo hàng đợi chung; video đã làm vẫn nằm trên máy cũ.</p>
      ${on.length ? `<div class="row" style="gap:8px"><select id="im-w" style="max-width:260px">${on.map((id) => `<option value="${e(id)}">${e(wname(id))}</option>`).join("")}</select><button class="btn primary fit" id="im-go">Đưa kênh lên server</button></div>`
        : note("Không có máy nào đang bật.", "warn")}<div id="im-out" class="muted" style="margin-top:8px"></div></div>`;
    q("#im-go")?.addEventListener("click", (ev) => run(async () => {
      ev.target.disabled = true; q("#im-out").textContent = "Đang đưa lên…";
      const wid = q("#im-w").value;
      const r = await R().ask(wid, "/api/cloud/push", "POST", { logins: true, hand_over: true }, 240000);
      const k = (await R().ask(wid, "/api/cloud/push", "POST", { keys: true }, 120000).catch(() => ({}))).keys || [];
      q("#im-out").innerHTML = `Đã đưa: ${e((r.pushed || []).join(", ") || "không có kênh nào")}${k.length ? `<br>Key đã đưa lên: ${e(k.join(", "))}` : ""}${(r.skipped_files || []).length ? `<br>File quá lớn, không gửi: ${e(r.skipped_files.join(", "))}` : ""}`;
      await loadChannels(); drawSide();
    }));
  }

  // ---------------------------------------------------------------- machines
  function machineOverview() {
    const ids = machines();
    return `<section class="mg-sec">${secHead("01", "Máy làm video", "マシン", `<span class="badge ${ids.some(live) ? "ok" : ""}">${ids.filter(live).length}/${ids.length} đang bật</span>`)}${ids.length ? `<div class="mg-machs">${ids.map(machinePanel).join("")}</div>` : ""}</section>${ids.length ? `<section class="mg-sec">${secHead("02", "Thông số & khả năng chạy kênh", "スペック")}<div class="table-wrap"><table><thead><tr><th>Máy</th><th>Trạng thái</th><th>Tải máy</th><th>Mạng</th><th>Phần cứng</th><th>Kênh chạy được</th><th>Phụ trách</th><th>Liên lạc</th></tr></thead><tbody>${ids.map((id) => {
      const w = H.workers[id] || {}, c = w.caps || {}, [st, cls] = stateOf(id), m = w.info?.m;
      const fits = Object.entries(w.fit || {}).filter(([k, f]) => f.ok && H.channels[k] && (!H.channels[k].workers || H.channels[k].workers[id]));
      return `<tr class="click" data-go="${e(href("m", id))}"><td><b>${e(wname(id))}</b>${w.info?.mode === "sync" ? ' <span class="badge">chỉ đồng bộ kênh</span>' : ""}<div class="muted">${e(c.version || w.info?.version || "")}</div></td>
        <td><span class="badge ${cls}">${e(st)}</span></td><td>${live(id) ? miniLoad(m) : '<span class="muted">—</span>'}</td><td>${live(id) ? netView(m, true) : '<span class="muted">—</span>'}</td>
        <td>${e(c.gpu || "—")}</td><td>${fits.length ? fits.map(([k]) => e(H.channels[k].name)).join(", ") : '<span class="muted">—</span>'}</td>
        <td>${H.reg[id]?.admin ? e(H.reg[id].admin) : '<span class="muted">—</span>'}</td>
        <td class="muted">${w.info?.at || H.reg[id]?.seen ? ago(w.info?.at || H.reg[id]?.seen) : "chưa từng kết nối"}</td></tr>`;
    }).join("")}</tbody></table></div></section>` : emptyState("Chưa có máy nào. Thêm máy bên dưới rồi dán mã vào Video Factory trên máy đó.", "")}</div>`;
  }
  function refreshMachineOverview() {
    const box = q("#worker-overview");
    if (!box) return;
    const expanded = box.querySelector("details")?.open;
    box.innerHTML = machineOverview();
    if (expanded && box.querySelector("details")) box.querySelector("details").open = true;
  }
  function drawMachines() {
    $v().innerHTML = `<div id="worker-overview">${machineOverview()}</div>
      <div class="card"><h2>Thêm máy</h2><div class="row" style="align-items:end"><div style="max-width:320px"><label for="mk-name">Tên máy</label><input id="mk-name" placeholder="vd: may-4090"></div><button class="btn primary fit" id="mk-add">Tạo mã ghép nối</button></div>
        <div class="muted" style="margin-top:6px">Dán mã vào Video Factory trên máy đó (màn hình đầu tiên của bản exe). Máy tự lấy API key và đăng nhập từ server, tự chạy cùng Windows.</div><div id="mk-out"></div></div>`;
    $v().onclick = (ev) => { const t = ev.target.closest("[data-go]"); if (t) location.hash = t.dataset.go; };
    q("#mk-add").onclick = (ev) => run(async () => {
      ev.target.disabled = true;
      try {
        const r = await R().pair(q("#mk-name").value);
        q("#mk-out").innerHTML = `<div class="card" style="border-color:var(--primary,#2563eb);margin-top:10px"><b>Mã ghép nối cho máy "${e(r.id)}"</b> — chỉ hiện một lần.<textarea id="mk-code" rows="4" readonly style="margin-top:8px;font-family:monospace;font-size:12px">${e(r.code)}</textarea><div class="row" style="margin-top:6px"><button class="btn small primary fit" id="mk-copy">Chép mã</button><span class="muted">Ai có mã này là dùng được như máy đó: đừng gửi qua nơi công khai. Lộ thì Thu hồi máy.</span></div></div>`;
        q("#mk-copy").onclick = () => { navigator.clipboard?.writeText(q("#mk-code").value).catch(() => {}); q("#mk-code").select(); };
        await loadWorkers(); drawSide(); refreshMachineOverview();
      } finally { ev.target.disabled = false; }
    });
  }
  const INSTALL = { comfyui: "ComfyUI", tts_vieneu: "Giọng VieNeu-TTS", tts_f5vi: "Giọng F5-TTS", music_local: "MusicGen", vietsub: "Sub video (yt-dlp + faster-whisper)", claude_code: "Claude Code (lệnh claude)", ffmpeg: "FFmpeg" };
  // What a machine does when a channel says "Theo máy": its own defaults, changed from here
  function drawMachineDefaults(id) {
    const box = q("#md-defaults"); if (!box) return;
    const w = H.workers[id] || {}, d = w.caps?.defaults || {}, cat = H.cat || {}, on = live(id);
    const opts = (list, cur) => list.map(([v, t]) => `<option value="${e(v)}" ${String(v) === String(cur ?? "") ? "selected" : ""}>${e(t)}</option>`).join("");
    const api = (kind) => (cat.api_providers?.[kind] || []).map((p) => [p.id, `${p.label} — API`]);
    const sel = (k, label, list, cur, hint = "") => `<div><label for="md-${k}">${label}</label><select id="md-${k}">${opts(list, cur)}</select>${hint ? `<div class="muted" style="font-size:12px;margin-top:3px">${hint}</div>` : ""}</div>`;
    const wfs = (cat.workflows || []).map((x) => { const m = Object.values(cat.model_sets || {}).find((y) => y.workflow === x); return [x, m ? `${m.title.split(" (")[0]} · ${x}` : x]; });
    const users = chans().filter(([k, c]) => (!c.workers || c.workers[id]) && w.fit?.[k]?.ok).map(([, c]) => c.name);
    box.innerHTML = `<div class="head"><h2 style="margin:0">Mặc định của máy</h2><span class="muted">dùng khi thiết lập kênh để "Theo máy"</span></div>
      ${w.caps ? `<div class="grid">
        ${sel("image_long_edge", "Chất lượng", [[1344, "HD · ảnh 1344 px"], [1920, "Full HD · ảnh 1920 px (card ≥ 24 GB)"]], d.image_long_edge || 1344)}
        ${sel("image_backend", "Nguồn ảnh", [["comfyui", "ComfyUI trên máy"], ["placeholder", "Giả lập (không GPU)"], ...api("image")], d.image_backend || "comfyui")}
        ${sel("image_workflow", "Model ảnh (ComfyUI)", wfs.length ? wfs : [[d.image_workflow || "", d.image_workflow || "(chưa có danh sách)"]], d.image_workflow)}
        ${sel("music_backend", "Nguồn nhạc", [["comfyui", "ACE-Step (ComfyUI)"], ["local_musicgen", "MusicGen trên máy"], ["library", "Thư mục data/music"], ["none", "Không nhạc"], ...(cat.api_providers?.music || []).map((p) => [p.id, p.label])], d.music_backend || "comfyui")}
        <div><label for="md-writer_ai">AI viết kịch bản</label><select id="md-writer_ai">${aiOptions(d.writer || "")}</select></div>
        <div><label for="md-reviewer_ai">AI duyệt kịch bản</label><select id="md-reviewer_ai">${aiOptions(d.reviewer || "")}</select></div></div>
        <div class="row" style="margin-top:12px;align-items:center;gap:10px"><button class="btn primary fit" id="md-def-save" ${on ? "" : 'disabled title="Máy đang tắt"'}>Lưu lên máy</button>
          <span class="muted">${users.length ? `Ảnh hưởng tới kênh để "Theo máy": ${users.map(e).join(", ")}.` : ""} Máy kiểm tra lại điều kiện các kênh trong khoảng 30 giây.</span></div>`
      : '<div class="muted">Máy chưa gửi thông tin (tắt hoặc chạy bản cũ).</div>'}`;
    const save = q("#md-def-save"); if (!save) return;
    save.onclick = () => run(async () => {
      const patch = {};
      for (const k of ["image_long_edge", "image_backend", "image_workflow", "music_backend", "writer_ai", "reviewer_ai"]) { const v = q("#md-" + k)?.value; if (v != null && v !== "") patch[k] = k === "image_long_edge" ? +v : v; }
      await R().ask(id, "/api/settings", "POST", patch, 60000);
      w.caps.defaults = { ...d, ...patch, writer: patch.writer_ai?.split("/")[0] || d.writer, reviewer: patch.reviewer_ai?.split("/")[0] || d.reviewer };
    }, "Đã lưu lên máy.");
  }
  function machineDetail(id) {
    const w = H.workers[id] || {}, c = w.caps || {}, on = live(id), [st, cls] = stateOf(id), cat = H.cat || {};
    const yes = (b) => (b ? '<span class="badge ok">Có</span>' : '<span class="badge">Chưa</span>');
    const btn = (key, label = "Cài") => `<button class="btn small" data-install="${e(key)}" ${on ? "" : 'disabled title="Máy đang tắt"'}>${label}</button>`;
    $v().innerHTML = `<div class="card"><div class="head"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><span id="md-character" class="worker-detail-character">${workerPortrait(id)}</span><h2 style="margin:0">${e(wname(id))}</h2><button class="btn small fit" id="md-rename" title="Đổi tên máy">Đổi tên</button><span class="badge ${cls}" id="md-state">${e(st)}</span></div>
        <div class="row" style="gap:6px"><button class="btn primary small fit" id="md-enter" ${on ? "" : "disabled"}>Điều khiển máy này</button>${H.reg[id] && !H.reg[id].revoked ? '<button class="btn small danger fit" id="md-revoke">Thu hồi</button>' : ""}</div></div>
      <div class="row" style="margin:6px 0;align-items:center;gap:8px"><label for="md-admin" style="margin:0" class="fit">Người phụ trách</label><select id="md-admin" class="fit" style="max-width:280px">${adminOptions(H.reg[id]?.admin)}</select><span class="muted fit">(chỉ để biết ai lo máy này)</span></div>
      <div class="muted">${e(c.gpu || "Chưa có thông tin phần cứng (máy chưa chạy bản mới hoặc chưa kết nối).")}${c.disk_free_gb ? ` · ổ đĩa trống ${c.disk_free_gb} GB` : ""}${c.version ? ` · bản ${e(c.version)}` : ""}</div>
      <div id="md-live"></div><div id="md-tasks"></div></div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;align-items:start">
        <div class="card" style="margin:0"><h2>AI phân tích máy</h2><div class="muted">AI trên máy đọc phần cứng, model đã có và lịch sử làm video (bước nào chậm, lỗi gì) rồi đề xuất cấu hình nên dùng.</div>
          <div class="row" style="margin-top:8px"><button class="btn primary small fit" id="md-ai" ${on ? "" : "disabled"}>AI phân tích</button><span class="muted" id="md-ai-note"></span></div><div id="md-ai-out"></div></div>
        <div class="card" style="margin:0"><h2>Yêu cầu AI trên máy</h2><div class="muted">Claude Code / Codex trên máy tự đọc và làm (cài thư viện, tải model, sửa cấu hình ComfyUI…). AI có quyền chạy lệnh trên máy; mọi bước hiện trong nhật ký ở trên.</div>
          <textarea id="md-prompt" rows="3" style="margin-top:6px" placeholder="Vd: cài custom node ComfyUI-GGUF và tải bản Q8 của Wan 2.2 cho card 16 GB"></textarea>
          <div class="row" style="margin-top:8px"><button class="btn small fit" id="md-agent" ${on ? "" : "disabled"}>Gửi cho AI trên máy</button></div></div>
      </div>
      <div class="card" id="md-defaults"></div>
      <div class="card"><h2>Tải model / file từ link</h2>
        <div class="grid"><div class="wide"><label>Link tải (Hugging Face, Civitai…)</label><input id="md-url" placeholder="https://huggingface.co/.../resolve/main/model.safetensors"></div>
          <div><label>Thư mục trong ComfyUI</label><select id="md-folder">${["diffusion_models", "checkpoints", "loras", "vae", "text_encoders", "clip", "clip_vision", "unet", "upscale_models", "controlnet", "embeddings", "workflows"].map((f) => `<option value="${f}">${f === "workflows" ? "workflows (workflow .json của app)" : f}</option>`).join("")}</select></div>
          <div><label>Tên file (để trống = lấy từ link)</label><input id="md-fname"></div></div>
        <div class="row" style="margin-top:8px"><button class="btn small fit" id="md-fetch" ${on ? "" : "disabled"}>Tải về máy</button></div></div>
      <div class="card"><h2>Model ComfyUI</h2><div class="muted">Bấm Cài/Tải: máy chuyển sang <b>đang cài đặt</b> và không nhận video mới cho tới khi xong.</div>
        <div class="table-wrap"><table><thead><tr><th>Model</th><th>Cần VRAM</th><th>Có trên máy</th><th></th></tr></thead><tbody>
        <tr><td>ComfyUI (chương trình chạy model)</td><td></td><td>${yes(c.comfy)}</td><td>${c.comfy ? "" : btn("comfyui")}</td></tr>
        ${Object.entries(cat.model_sets || {}).map(([k, m]) => `<tr><td>${e(m.title)}</td><td>${m.min_vram ? `${m.min_vram} GB${c.vram && c.vram < m.min_vram ? ` <span class="badge warn" title="Card của máy có ít VRAM hơn mức model cần: có thể rất chậm hoặc không chạy được">máy chỉ có ${Math.round(c.vram)} GB</span>` : ""}` : "—"}</td><td>${yes(c.models?.[k])}</td><td>${c.models?.[k] ? "" : btn("model_" + k, "Tải")}</td></tr>`).join("")}
        </tbody></table></div></div>
      <div class="card"><h2>Giọng đọc, nhạc, AI, công cụ</h2><div class="table-wrap"><table><tbody>
        ${Object.entries(c.voices || {}).map(([k, ok]) => `<tr><td>Giọng: ${e(cat.engines?.[k]?.label || k)}</td><td>${yes(ok)}</td><td>${!ok && INSTALL["tts_" + k] ? btn("tts_" + k) : ""}</td></tr>`).join("")}
        <tr><td>MusicGen (nhạc nền trên máy)</td><td>${yes(c.musicgen)}</td><td>${c.musicgen ? "" : btn("music_local")}</td></tr>
        <tr><td>Sub video nước ngoài (yt-dlp + faster-whisper)</td><td>${yes(c.vietsub)}</td><td>${c.vietsub ? "" : btn("vietsub")}</td></tr>
        ${Object.entries(c.llm || {}).map(([p, ok]) => `<tr><td>AI: ${e(cat.llm?.[p] || p)}</td><td>${yes(ok)}</td><td>${!ok && p === "claude_code" ? btn("claude_code") : ""}</td></tr>`).join("")}
        <tr><td>API dùng được (có key)</td><td colspan="2">${(c.providers || []).map((p) => `<span class="badge ok">${e(p)}</span>`).join(" ") || `<span class="muted">Chưa có — nhập ở <a href="${href("keys")}">Key &amp; provider</a></span>`}</td></tr>
      </tbody></table></div></div>
      <div class="card"><h2>Kênh</h2><div class="table-wrap"><table><tbody>${chans().map(([k, ch]) => {
        const f = w.fit?.[k], allowed = !ch.workers || ch.workers[id];
        return `<tr><td><a href="${href("c", k, "machines")}">${e(ch.name)}</a></td><td data-fix-ch="${e(k)}">${!allowed ? '<span class="badge">Không được chọn cho kênh</span>' : !f ? '<span class="muted">Chưa kiểm tra</span>' : staleFit(f, k) ? fixList(id, f, k) : f.ok ? '<span class="badge ok">Chạy được</span>' : fixList(id, f, k)}</td></tr>`;
      }).join("") || '<tr><td class="muted">Chưa có kênh.</td></tr>'}</tbody></table></div></div>
      <div class="card"><div class="head"><h2>Lịch sử lệnh và việc trên máy</h2><span class="spacer"></span><button class="btn small" id="md-logs">Lấy gói nhật ký mới</button></div>
        <div class="muted">Gói nhật ký là một file zip đầy đủ: mọi lệnh và việc đã làm, nhật ký và lỗi của các video gần đây, tiến trình cài đặt, vài dòng cuối của ComfyUI và Fish, cấu hình máy. Không chứa API key, token hay đăng nhập. Máy tự gửi một gói mỗi ngày và sau khi có lỗi; các gói đã gửi tải được cả khi máy đang tắt.</div>
        <div id="md-logfiles" style="margin:8px 0"></div><div id="md-audit"></div></div>`;
    drawLive(id); pollLive();
    q("#md-logs").onclick = async (ev) => {
      const b = ev.currentTarget, old = b.textContent;
      b.disabled = true; b.textContent = "Đang lấy từ máy…";
      try { const r = await R().ask(id, "/api/logs/send", "POST", {}, 180000); await loadWorkers().catch(() => {}); drawLive(id); if (r?.url) window.open(r.url, "_blank", "noopener"); }
      catch (err) { const f = q("#md-logfiles"); if (f) f.innerHTML = note("Chưa lấy được gói nhật ký: " + e(err.message) + " Máy phải đang bật; các gói đã gửi trước đó vẫn tải được ở dưới.", "warn"); }
      b.disabled = false; b.textContent = old;
    };
    drawMachineDefaults(id);
    q("#md-enter").onclick = () => { leave(); R().enter(id, wname(id)); };
    q("#md-rename").onclick = () => {
      askText("Tên mới của máy", wname(id)).then((name) => {
      if (name === null || !name.trim()) return;
      run(async () => { await R().db("PUT", `vfk/${encodeURIComponent(R().uid())}/${encodeURIComponent(id)}/name`, name.trim().slice(0, 60)); await loadWorkers(); render(); }, "Đã đổi tên.");
      });
    };
    q("#md-admin").onchange = (ev) => run(async () => {
      const v = ev.target.value, path = `vfk/${encodeURIComponent(R().uid())}/${encodeURIComponent(id)}/admin`;
      await (v ? R().db("PUT", path, v) : R().db("DELETE", path)); await loadWorkers();
    }, "Đã lưu người phụ trách.");
    q("#md-revoke")?.addEventListener("click", async () => { if (await sure(`Thu hồi máy "${wname(id)}"? Nó mất quyền ngay: không nhận việc, không đọc được key nào nữa.`, "Thu hồi")) run(async () => { await R().fn("revokeWorker", { id }); await loadWorkers(); go("machines"); }, "Đã thu hồi."); });
    q("#md-ai").onclick = (ev) => run(async () => {
      ev.target.disabled = true; q("#md-ai-note").textContent = "AI đang phân tích (khoảng 1 phút)…";
      try {
        const r = await R().ask(id, "/api/system/recommend/ai", "POST", {}, 300000);
        q("#md-ai-out").innerHTML = `<div style="margin-top:10px"><b>${e(r.summary || "")}</b>${r.by ? ` <span class="muted">(${e(r.by)})</span>` : ""}
          <ul style="margin:6px 0 0 18px">${(r.notes || []).map((n) => `<li>${e(n)}</li>`).join("")}</ul>
          ${(r.models || []).length ? `<div style="margin-top:6px">Model: ${r.models.map((m) => `${e(m.title.split(" (")[0])} ${m.installed ? '<span class="badge ok">có</span>' : `<span class="badge warn">cần tải ${m.size_gb} GB</span>`}`).join(" · ")}</div>` : '<div style="margin-top:6px">Không dùng model trên máy (ảnh qua API).</div>'}
          <div class="row" style="margin-top:8px"><button class="btn primary small fit" id="md-apply">Áp dụng${(r.missing || []).length ? " và tải model còn thiếu" : ""}</button></div></div>`;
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
      if (!(await sure("AI trên máy sẽ được chạy lệnh trên máy này để làm yêu cầu. Gửi?", "Gửi cho AI", false))) return;
      await R().ask(id, "/api/system/agent", "POST", { prompt: p });
      q("#md-prompt").value = ""; H.tasks[id] = now(); pollTasks(id);
    }, "Đã gửi, AI trên máy bắt đầu làm.");
    $v().onclick = (ev) => {
      const ch = ev.target.closest("[data-fix-ch]"); if (ch) return onFix(ev, ch.dataset.fixCh);
      const b = ev.target.closest("[data-install]"); if (!b) return;
      const k = b.dataset.install;
      (async () => {
      if (k.startsWith("model_") && c.vram && c.vram < (cat.model_sets?.[k.slice(6)]?.min_vram || 0) && !(await sure("Card của máy này có ít VRAM hơn mức model cần: có thể rất chậm hoặc không chạy. Vẫn tải?", "Vẫn tải", false))) return;
      b.focus();
      run(async () => { await R().ask(id, `/api/system/install/${encodeURIComponent(k)}`, "POST", {}); H.tasks[id] = now(); pollTasks(id); }, "Máy bắt đầu cài đặt.");
      })();
    };
    if (on && (w.info?.state === "setup" || H.tasks[id])) pollTasks(id);
  }
  const bar = (label, pct, text, hot) => `<div style="min-width:150px;flex:1"><div class="muted" style="font-size:12px">${label}</div><div style="height:8px;border-radius:99px;background:var(--border,#333);overflow:hidden;margin:3px 0"><div style="height:100%;width:${Math.max(0, Math.min(100, pct || 0))}%;background:${hot ? "var(--danger,#e5484d)" : (pct || 0) > 85 ? "#d97706" : "var(--primary,#3b82f6)"}"></div></div><div style="font-size:13px">${text}</div></div>`;
  const mbps = (v) => (v == null ? "?" : v >= 100 ? Math.round(v) : v >= 10 ? v.toFixed(0) : (+v).toFixed(1));
  // where the machine is and how fast its line is (measured by the machine every few hours, plus what it moves now)
  function netView(m, short = false) {
    if (!m || !(m.lan_ip || m.public_ip || m.speed_down_mbps != null)) return short ? '<span class="muted">—</span>' : "";
    const speed = m.speed_down_mbps != null ? `↓ ${mbps(m.speed_down_mbps)} · ↑ ${mbps(m.speed_up_mbps)} Mbps${m.speed_ping_ms != null ? ` · ping ${m.speed_ping_ms} ms` : ""}` : "đang đo…";
    const now = m.net_down_mbps != null ? `đang dùng ↓ ${mbps(m.net_down_mbps)} · ↑ ${mbps(m.net_up_mbps)} Mbps` : "";
    if (short) return `<div style="font-size:12px;line-height:1.5;min-width:210px;white-space:nowrap"><div><b>${e(m.public_ip || "?")}</b>${m.lan_ip ? ` <span class="muted">· LAN ${e(m.lan_ip)}</span>` : ""}</div><div class="muted">${e(m.location || "")}</div><div>${speed}</div>${now ? `<div class="muted">${now}</div>` : ""}</div>`;
    const row = (k, v) => (v ? `<div><div class="muted" style="font-size:12px">${k}</div><div>${v}</div></div>` : "");
    return `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px 16px;margin:10px 0 4px;padding-top:10px;border-top:1px solid var(--border)">
      ${row("🌐 IP công cộng", e(m.public_ip || ""))}${row("🏠 IP trong mạng (LAN)", e(m.lan_ip || ""))}${row("📍 Vị trí", e(m.location || ""))}${row("📡 Nhà mạng", e(m.isp || ""))}
      ${row(`🚀 Tốc độ mạng${m.net_at ? ` <span style="font-size:11px">(đo ${ago(m.net_at)})</span>` : ""}`, speed)}${row("📶 Đang dùng", now.replace("đang dùng ", ""))}</div>`;
  }
  // the list's view of a machine's load: small bars, one per resource
  function miniLoad(m) {
    if (!m) return '<span class="muted">—</span>';
    const g = (m.gpus || [])[0], one = (label, pct, text, hot) => `<div style="display:grid;grid-template-columns:42px 70px auto;gap:6px;align-items:center;font-size:12px;white-space:nowrap"><span class="muted">${label}</span><span style="height:6px;border-radius:99px;background:var(--border,#333);overflow:hidden"><span style="display:block;height:100%;width:${Math.max(0, Math.min(100, pct || 0))}%;background:${hot || pct >= 90 ? "var(--bad,#dc2626)" : pct >= 70 ? "var(--warn,#d97706)" : "var(--ok,#16a34a)"}"></span></span><span>${text}</span></div>`;
    const rows = [];
    if (m.cpu != null) rows.push(one("CPU", m.cpu, `${Math.round(m.cpu)}%${m.cpu_temp ? ` · ${m.cpu_temp}°C` : ""}`, m.cpu_temp >= 90));
    if (m.ram_total_gb) rows.push(one("RAM", (100 * m.ram_used_gb) / m.ram_total_gb, `${m.ram_used_gb}/${m.ram_total_gb} GB`));
    if (g) rows.push(one("GPU", g.util, `${g.util ?? "?"}%${g.temp != null ? ` · ${g.temp}°C` : ""}`, g.temp >= 85));
    if (g?.mem_total_gb) rows.push(one("VRAM", (100 * g.mem_used_gb) / g.mem_total_gb, `${g.mem_used_gb}/${g.mem_total_gb} GB`));
    if (m.disk_total_gb) rows.push(one("Ổ đĩa", (100 * (m.disk_total_gb - m.disk_free_gb)) / m.disk_total_gb, `trống ${m.disk_free_gb} GB`, m.disk_free_gb < 20));
    return `<div style="display:grid;gap:3px">${rows.join("")}</div>`;
  }
  function loadView(m) {
    if (!m) return '<div class="muted" style="margin-top:8px">Chưa có số liệu tải máy (máy tắt hoặc chạy bản cũ).</div>';
    const parts = [];
    if (m.cpu != null) parts.push(bar("🧠 CPU", m.cpu, `${Math.round(m.cpu)}%${m.cpu_temp ? ` · ${m.cpu_temp}°C` : ""}`, m.cpu_temp >= 90));
    if (m.ram_total_gb) parts.push(bar("🧩 RAM", (100 * m.ram_used_gb) / m.ram_total_gb, `${m.ram_used_gb} / ${m.ram_total_gb} GB`));
    if (m.disk_total_gb) parts.push(bar("💾 Ổ đĩa", (100 * (m.disk_total_gb - m.disk_free_gb)) / m.disk_total_gb, `trống ${m.disk_free_gb} / ${m.disk_total_gb} GB`, m.disk_free_gb < 20));
    for (const g of m.gpus || []) {
      parts.push(bar(`🎮 GPU ${e(g.name.replace(/NVIDIA GeForce /, ""))}`, g.util, `${g.util ?? "?"}%${g.temp != null ? ` · ${g.temp}°C` : ""}${g.power_w != null ? ` · ${Math.round(g.power_w)} W` : ""}${g.fan != null ? ` · quạt ${g.fan}%` : ""}`, g.temp >= 85));
      if (g.mem_total_gb) parts.push(bar("⚡ VRAM", (100 * g.mem_used_gb) / g.mem_total_gb, `${g.mem_used_gb} / ${g.mem_total_gb} GB`));
    }
    return `<div style="display:flex;gap:14px;flex-wrap:wrap;margin:12px 0 4px">${parts.join("")}</div>${netView(m)}`;
  }
  const KIND = { command: "Lệnh từ portal", task: "Cài đặt / tải / AI", video: "Video" };
  function drawLive(id) {
    const w = H.workers[id] || {}, box = q("#md-live"), au = q("#md-audit"), st = q("#md-state");
    const portrait = q("#md-character");
    if (portrait) portrait.innerHTML = workerPortrait(id);
    const enabled = live(id) && !H.workerReadError && !H.reg[id]?.revoked;
    ["md-enter", "md-ai", "md-agent", "md-fetch"].forEach(key => { const b = q("#" + key); if (b && !b.hasAttribute("aria-busy")) b.disabled = !enabled || !boss(); });
    qa("[data-install]").forEach(b => { if (!b.hasAttribute("aria-busy")) b.disabled = !enabled || !boss(); });
    if (st) { const [t, cls] = stateOf(id); st.className = `badge ${cls}`; st.textContent = t; }
    if (box) box.innerHTML = H.workerReadError ? note("Chưa tải được trạng thái mới. Các thao tác từ xa tạm khoá cho tới khi kết nối trở lại.", "warn") : live(id) ? loadView(w.info?.m) : '<p class="muted">Máy đang mất liên lạc. Số liệu tải cũ được ẩn; điều khiển sẽ mở lại khi máy online.</p>';
    const lf = q("#md-logfiles");
    if (lf && !lf.querySelector(".note, [role=alert]")) {
      const files = Object.values(w.logs || {}).sort((a, b) => b.at - a.at);
      lf.innerHTML = files.length ? `<div class="table-wrap"><table><tbody>${files.map((x) => `<tr><td class="muted" style="white-space:nowrap">${new Date(x.at).toLocaleString("vi-VN")}</td><td>${e(x.reason || "")}</td><td class="muted">${Math.round((x.bytes || 0) / 1024)} KB</td><td><a class="btn small" href="${e(x.url)}" target="_blank" rel="noopener" download>Tải về</a></td></tr>`).join("")}</tbody></table></div>` : '<div class="muted">Chưa có gói nhật ký nào được gửi lên.</div>';
    }
    if (au) {
      const list = Array.isArray(w.audit) ? w.audit : Object.values(w.audit || {});
      au.innerHTML = list.length ? `<div class="table-wrap"><table><tbody>${list.map((x) => `<tr><td class="muted" style="white-space:nowrap">${new Date(x.at).toLocaleString("vi-VN")}</td><td style="white-space:nowrap">${e(KIND[x.kind] || x.kind)}</td><td>${e(x.text)}</td><td>${x.status ? `<span class="badge ${/lỗi|error/.test(x.status) ? "bad" : x.status === "running" ? "run" : "ok"}">${e(x.status === "running" ? "bắt đầu" : x.status === "done" ? "xong" : x.status)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div>` : '<div class="muted">Chưa có (máy chạy bản mới mới ghi lịch sử).</div>';
    }
  }
  async function pollLive() {  // a machine's page: its load, state and history every 10 s (forms being typed stay)
    clearTimeout(pollLive.t);
    if (!H.active || H.route.page !== "machine") return;
    if (!document.hidden) { await loadWorkers().catch(() => {}); if (H.route.page === "machine") drawLive(H.route.id); }
    pollLive.t = setTimeout(pollLive, 10000);
  }
  async function pollTasks(id) {
    if (H.route.page !== "machine" || H.route.id !== id || pollTasks.on === id) return;
    pollTasks.on = id;
    try {
      while (H.active && H.route.page === "machine" && H.route.id === id && !document.hidden) {
        let r; try { r = await R().ask(id, "/api/system/tasks", "GET", undefined, 20000); } catch { break; }
        const list = (r.tasks || []).slice(0, 4), box = q("#md-tasks"); if (!box) break;
        box.innerHTML = list.length ? `<h3>Việc cài đặt</h3>${list.map((t) => `<div style="margin-bottom:8px"><b>${e(t.title)}</b> <span class="badge ${t.status === "running" ? "run" : t.status === "done" ? "ok" : "bad"}">${t.status === "running" ? "đang chạy" : t.status === "done" ? "xong" : "lỗi"}</span><pre style="white-space:pre-wrap;max-height:120px;overflow:auto;font-size:12px;margin:4px 0 0">${e((t.log || []).slice(-6).join("\n"))}</pre></div>`).join("")}` : "";
        if (!list.some((t) => t.status === "running") && now() - (H.tasks[id] || 0) > 15000) break;
        await new Promise((res) => setTimeout(res, 3000));
      }
    } finally { pollTasks.on = ""; }
  }

  function adminOptions(cur) {
    const people = [["", "— Chưa giao —"], ...(R().role() === "owner" && R().email() ? [[R().email(), `${R().email()} (chủ sở hữu)`]] : []), ...Object.values(H.members || {}).filter((m) => m?.email).map((m) => [m.email, m.email])];
    if (cur && !people.some(([v]) => v === cur)) people.push([cur, cur]);
    return people.map(([v, t]) => `<option value="${e(v)}" ${v === (cur || "") ? "selected" : ""}>${e(t)}</option>`).join("");
  }

  // ---------------------------------------------------------------- comments of one video (read on the machine that made it)
  async function commentsBox(j) {
    const box = document.createElement("div");
    box.style.cssText = "position:fixed;inset:0;z-index:9995;background:rgba(0,0,0,.55);display:grid;place-items:center;padding:16px";
    box.innerHTML = `<div class="card" style="width:min(760px,100%);max-height:86vh;overflow:auto;margin:0"><div class="head"><h2 style="margin:0">Bình luận · ${e(jobName(j))}</h2><div style="display:flex;gap:6px"><button class="btn small" id="cm-scan">Quét ngay</button><button class="btn small" id="cm-close">Đóng</button></div></div><div id="cm-list" class="muted">Đang lấy bình luận từ máy ${e(wname(j.worker))}…</div></div>`;
    document.body.appendChild(box);
    const close = () => box.remove();
    box.onclick = (ev) => { if (ev.target === box) close(); };
    box.querySelector("#cm-close").onclick = close;
    const LABEL = { draft: ["AI đã soạn, chờ bạn duyệt", "warn"], new: ["Mới", "run"], sent: ["Đã trả lời", "ok"], answered: ["Đã trả lời", "ok"], skipped: ["Bỏ qua", ""] };
    const draw = (d) => {
      const items = d.items || [];
      box.querySelector("#cm-list").innerHTML = items.length ? items.map((c) => { const [t, cls] = LABEL[c.status] || [c.status, ""]; return `<div style="padding:10px 0;border-bottom:1px solid var(--border)">
          <div><b>${e(c.author || "")}</b> <span class="badge ${cls}">${e(t)}</span></div><div style="margin:4px 0">${e(c.text || "")}</div>
          ${c.status === "draft" ? `<textarea rows="2" data-reply="${e(c.id)}">${e(c.reply || "")}</textarea><div class="row" style="margin-top:6px;gap:6px"><button class="btn small primary fit" data-send="${e(c.id)}">Gửi trả lời</button><button class="btn small fit" data-skip="${e(c.id)}">Bỏ qua</button>${c.why ? `<span class="muted fit">${e(c.why)}</span>` : ""}</div>` : c.reply ? `<div class="muted">↳ ${e(c.reply)}</div>` : ""}</div>`; }).join("")
        : `<div class="muted">Chưa có bình luận${d.scanned ? ` (đọc lần cuối ${ago(d.scanned * 1000)})` : ""}.</div>`;
    };
    const api = (path, method = "GET", body) => R().ask(j.worker, `/api/videos/${j.local_id}/comments${path}`, method, body, method === "GET" ? 30000 : 180000);
    try { draw(await api("")); } catch (err) { box.querySelector("#cm-list").innerHTML = `<span class="err">${e(err.message)}</span>`; }
    box.querySelector("#cm-scan").onclick = (ev) => run(async () => { ev.target.disabled = true; try { draw(await api("/scan", "POST", {})); } finally { ev.target.disabled = false; } }, "Đã đọc bình luận.");
    box.querySelector("#cm-list").onclick = (ev) => {
      const b = ev.target.closest("[data-send],[data-skip]"); if (!b) return;
      if (b.dataset.send) return run(async () => draw(await api(`/${encodeURIComponent(b.dataset.send)}/send`, "POST", { text: box.querySelector(`[data-reply="${CSS.escape(b.dataset.send)}"]`).value })), "Đã gửi trả lời.");
      run(async () => draw(await api(`/${encodeURIComponent(b.dataset.skip)}/skip`, "POST", {})));
    };
  }

  // ---------------------------------------------------------------- notifications (the bell, top right)
  const NKEY = () => `vf-alerts-${R().uid()}`;
  H.alerts = [];
  function notify(id, text, kind, link) {
    if (H.alerts.some((a) => a.id === id)) return;
    H.alerts.unshift({ id, at: now(), text, kind, link, read: false });
    H.alerts = H.alerts.slice(0, 60);
    try { localStorage.setItem(NKEY(), JSON.stringify(H.alerts)); } catch {}
    drawBellHub();
    if (window.Notification?.permission === "granted" && document.hidden) try { new Notification("Video Factory", { body: text }); } catch {}
  }
  function drawBellHub() {
    const b = q("#bell-btn"); if (!b) return;
    const unread = H.alerts.filter((a) => !a.read).length;
    b.innerHTML = icon("bell") + (unread ? `<span class="count" aria-hidden="true">${unread > 9 ? "9+" : unread}</span>` : "");
    b.setAttribute("aria-label", unread ? `Thông báo, ${unread} chưa đọc` : "Thông báo");
  }
  function openBellHub() {
    const panel = q("#bell-panel"), ICON = { done: "✅", review: "📝", error: "⛔", off: "🔌", hot: "🔥", warn: "⚠️" };
    panel.innerHTML = H.alerts.length ? H.alerts.map((a, i) => `<button class="item ${a.read ? "" : "unread"}" data-i="${i}"><span>${ICON[a.kind] || "•"}</span><span style="flex:1">${e(a.text)}<div class="muted" style="font-weight:400;font-size:12px">${ago(a.at)}</div></span></button>`).join("")
      + `<div style="display:flex;gap:6px;padding:6px"><button class="btn small" id="bn-clear">Xoá hết</button>${window.Notification && Notification.permission === "default" ? '<button class="btn small" id="bn-desk">Báo cả khi tab ẩn</button>' : ""}</div>`
      : '<div class="muted" style="padding:10px">Chưa có thông báo.</div>';
    panel.hidden = false;
    q("#bell-btn").setAttribute("aria-expanded", "true");
    H.alerts.forEach((a) => (a.read = true));
    try { localStorage.setItem(NKEY(), JSON.stringify(H.alerts)); } catch {}
    drawBellHub();
    panel.onclick = (ev) => {
      ev.stopPropagation();
      const it = ev.target.closest("[data-i]");
      if (it) { const a = H.alerts[+it.dataset.i]; panel.hidden = true; if (a?.link) location.hash = a.link; return; }
      if (ev.target.id === "bn-clear") { H.alerts = []; try { localStorage.removeItem(NKEY()); } catch {} panel.hidden = true; drawBellHub(); }
      if (ev.target.id === "bn-desk") Notification.requestPermission().then(() => openBellHub());
    };
  }
  const seenStatus = {};
  let jobsBaseline = false;
  function watchJobs() {  // a video that finished, waits for the owner, or failed
    for (const [id, j] of Object.entries(H.jobs)) {
      if (!mine(H.channels[j?.channel])) continue;
      const prev = seenStatus[id];
      seenStatus[id] = j.status;
      if (!jobsBaseline || prev === j.status || !j.status) continue;
      const ch = H.channels[j.channel]?.name || "", name = jobName(j), link = href("c", j.channel, "videos");
      if (isReview(j)) notify(`r:${id}:${j.status}`, `Chờ bạn duyệt: ${name} · ${ch}`, "review", link);
      else if (["published", "scheduled", "done"].includes(j.status)) notify(`d:${id}:${j.status}`, `${j.status === "scheduled" ? "Đã hẹn giờ đăng" : j.status === "done" ? "Xong" : "Đã đăng"}: ${name} · ${ch}`, "done", link);
      else if (j.status === "error") notify(`e:${id}:${j.updated}`, `Video lỗi: ${name} · ${ch} — ${(j.error || "").slice(0, 120)}`, "error", link);
    }
    jobsBaseline = true;
  }
  const wasLive = {};
  function watchMachines() {  // off, out of AI / credit / refused, hot, short of disk or memory
    for (const id of machines()) {
      const w = H.workers[id] || {}, i = w.info || {}, m = i.m || {}, on = live(id), n = wname(id), link = href("m", id);
      if (wasLive[id] && !on) notify(`off:${id}:${i.at}`, `Máy ${n} mất kết nối (tắt hoặc mất mạng)`, "off", link);
      wasLive[id] = on;
      if (!on) continue;
      if (i.alert) notify(`p:${id}:${i.alert.slice(0, 80)}`, `Máy ${n} tạm dừng: ${i.alert}`, "warn", link);
      if (i.round_error && /Key|Đăng nhập/.test(i.round_error)) notify(`k:${id}:${i.round_error.slice(0, 60)}`, `Máy ${n} không lấy được key / đăng nhập từ server: ${i.round_error}`, "warn", link);
      const hour = Math.floor(now() / 3600000);
      for (const g of m.gpus || []) if (g.temp >= 85) notify(`h:${id}:${hour}`, `Máy ${n} nóng: GPU ${g.temp}°C`, "hot", link);
      if (m.disk_free_gb != null && m.disk_free_gb < 20) notify(`dk:${id}:${Math.floor(hour / 24)}`, `Máy ${n} sắp đầy ổ đĩa: còn ${m.disk_free_gb} GB`, "warn", link);
      if (m.ram_total_gb && m.ram_used_gb / m.ram_total_gb > 0.95) notify(`ram:${id}:${hour}`, `Máy ${n} gần hết RAM: ${m.ram_used_gb}/${m.ram_total_gb} GB`, "hot", link);
    }
  }

  // ---------------------------------------------------------------- keys, by what they are for and who provides them
  const BRAND = {
    anthropic: { name: "Anthropic · Claude API", domain: "anthropic.com", color: "#d97757", get: "https://console.anthropic.com/settings/keys" },
    claude: { name: "Claude Code", domain: "claude.ai", color: "#d97757", get: "https://docs.claude.com/en/docs/claude-code/setup" },
    openai: { name: "OpenAI", domain: "openai.com", color: "#10a37f", get: "https://platform.openai.com/api-keys" },
    replicate: { name: "Replicate", domain: "replicate.com", color: "#ea2804", get: "https://replicate.com/account/api-tokens" },
    fal: { name: "fal.ai", domain: "fal.ai", color: "#7c3aed", get: "https://fal.ai/dashboard/keys" },
    bfl: { name: "Black Forest Labs", domain: "bfl.ai", color: "#111827", get: "https://api.bfl.ai/" },
    elevenlabs: { name: "ElevenLabs", domain: "elevenlabs.io", color: "#000000", get: "https://elevenlabs.io/app/settings/api-keys" },
    freesound: { name: "Freesound", domain: "freesound.org", color: "#ff6600", get: "https://freesound.org/apiv2/apply" },
    google: { name: "Google Cloud · YouTube Data API", domain: "youtube.com", color: "#ff0000", get: "https://console.cloud.google.com/apis/credentials" },
    meta: { name: "Meta for Developers", domain: "facebook.com", color: "#1877f2", get: "https://developers.facebook.com/apps" },
    huggingface: { name: "Hugging Face", domain: "huggingface.co", color: "#ffcc4d", get: "https://huggingface.co/settings/tokens" },
    selfhost: { name: "Máy chủ TTS tự dựng", domain: "", color: "#64748b", get: "" },
  };
  const brandIcon = (b) => {
    const B = BRAND[b] || { name: b, color: "#64748b" }, letter = e((B.name || "?").slice(0, 1).toUpperCase());
    const mono = `<span style="width:36px;height:36px;border-radius:9px;display:grid;place-items:center;font-weight:800;color:#fff;background:${B.color}">${letter}</span>`;
    return B.domain ? `<span style="width:36px;height:36px;border-radius:9px;display:grid;place-items:center;background:#fff;flex:0 0 auto;overflow:hidden"><img src="https://www.google.com/s2/favicons?domain=${B.domain}&sz=64" alt="" width="24" height="24" onerror="this.parentNode.outerHTML='${mono.replace(/'/g, "&#39;").replace(/"/g, "&quot;")}'"></span>` : mono;
  };
  // the settings each provider needs, and which shelf of the vault holds them (ai: only machines that write; gpu: every machine)
  function keyFields() {
    const cat = H.cat || {}, kinds = cat.api_providers || {};
    const byKey = {};  // provider key name -> {brand, uses: {kind: [labels]}}
    for (const [kind, list] of Object.entries(kinds)) for (const p of list || []) if (p.key) {
      const k = (byKey[p.key] = byKey[p.key] || { uses: {} });
      (k.uses[kind] = k.uses[kind] || []).push(String(p.label || p.id).split(" · ").slice(1).join(" · ") || p.label);
    }
    const prov = (key, kind) => ({ id: `provider:${key}`, shelf: "gpu", brand: BRAND[key] ? key : "", label: "API key", type: "password", uses: byKey[key]?.uses || {}, kind });
    const groups = [
      { id: "ai", title: "AI viết và duyệt kịch bản", note: "Dùng một trong ba cách. Claude Code / Codex chạy bằng gói thuê bao (không tính tiền theo lượt); Claude API tính tiền theo token.", fields: [
        { id: "claude_code_token", shelf: "ai", brand: "claude", label: "Token Claude Code", type: "password", help: "Chạy <code>claude setup-token</code> trên một máy có trình duyệt, dán dòng nó in ra (dùng được một năm)." },
        { id: "anthropic_api_key", shelf: "ai", brand: "anthropic", label: "API key", type: "password" },
        { id: "codex_api_key", shelf: "ai", brand: "openai", label: "Codex · API key", type: "password" },
        { id: "codex_auth_json", shelf: "ai", brand: "openai", label: "Codex · đăng nhập ChatGPT (nội dung ~/.codex/auth.json)", type: "area" },
      ] },
      { id: "image", title: "Ảnh", note: "Cho máy không đủ VRAM vẽ ảnh bằng ComfyUI, hoặc để giữ mặt nhân vật qua API.", fields: Object.keys(byKey).filter((k) => byKey[k].uses.image).map((k) => prov(k, "image")) },
      { id: "voice", title: "Giọng đọc", fields: [...Object.keys(byKey).filter((k) => byKey[k].uses.voice).map((k) => prov(k, "voice")),
        { id: "openai_tts_key", shelf: "gpu", brand: "selfhost", label: "Key của máy chủ TTS kiểu OpenAI (nếu có)", type: "password", help: "Chỉ khi bạn tự dựng máy chủ đọc giọng theo chuẩn OpenAI." }] },
      { id: "music", title: "Nhạc nền", fields: Object.keys(byKey).filter((k) => byKey[k].uses.music).map((k) => prov(k, "music")) },
      { id: "sfx", title: "Tiếng động", fields: Object.keys(byKey).filter((k) => byKey[k].uses.sfx).map((k) => prov(k, "sfx")) },
      { id: "youtube", title: "YouTube", note: `Đăng video và đọc số liệu kênh. Để bấm <b>Kết nối YouTube</b> ngay trên portal: OAuth client loại <b>Web application</b>, Authorized redirect URI <code style="user-select:all">${e(R().fnBase())}/linkCallback</code>, trong dự án đã bật YouTube Data API v3.`, fields: [
        { id: "youtube_web_client", shelf: "ai", brand: "google", label: "OAuth client Web — cho nút Kết nối YouTube trên portal (dán nội dung file JSON)", type: "area",
          help: `Loại <b>Web application</b>, Authorized redirect URI <code style="user-select:all">${e(R().fnBase())}/linkCallback</code>.` },
        { id: "youtube_client_secret", shelf: "ai", brand: "google", label: "OAuth client Desktop — file client_secret.json cho các máy (dán nội dung)", type: "area", help: "Các máy dùng khi đăng nhập YouTube ngay trên máy." }] },
      { id: "facebook", title: "Facebook", note: `Đăng lên Trang và boost. Để kết nối Trang từ portal: thêm <code style="user-select:all">${e(R().fnBase())}/linkCallback</code> vào Valid OAuth Redirect URIs của ứng dụng.`, fields: [
        { id: "fb_app_id", shelf: "ai", brand: "meta", label: "App ID", type: "text" }, { id: "fb_app_secret", shelf: "ai", brand: "meta", label: "App Secret", type: "password" }] },
      { id: "models", title: "Tải model", fields: [{ id: "hf_token", shelf: "gpu", brand: "huggingface", label: "Token (loại Read)", type: "password", help: "Cần cho model FLUX 3 Klein (giữ mặt nhân vật): mở trang model, bấm Agree, rồi tạo token." }] },
    ];
    return groups.filter((g) => g.fields.length);
  }
  const USE = { image: "Ảnh", voice: "Giọng", music: "Nhạc", sfx: "Tiếng động" };
  async function drawKeys() {
    const keys = (await R().rest("GET", "keys").catch(() => ({}))) || {}, names = new Set(keys.names || []), mine = keys.portal || {};
    const has = (n) => (mine[n] ? !mine[n].cleared : names.has(n));
    const groups = keyFields(), shown = new Set();
    const all = groups.flatMap((g) => g.fields).filter((f, i, a) => a.findIndex((x) => x.id === f.id) === i), set = all.filter((f) => has(f.id)).length;
    const row = (f) => {
      const B = BRAND[f.brand] || {}, id = "k-" + f.id.replace(/[^a-z0-9]/gi, "_"), ok = has(f.id);
      if (shown.has(f.id)) {  // the same key, already shown in an earlier group
        return `<div style="display:flex;gap:12px;align-items:center;padding:10px 0;border-top:1px solid var(--border)">${brandIcon(f.brand)}<div style="flex:1"><b>${e(B.name || f.id)}</b> <span class="muted">— dùng chung key đã nhập ở trên</span></div>${ok ? '<span class="badge ok">Đã có</span>' : '<span class="badge">Chưa có</span>'}</div>`;
      }
      shown.add(f.id);
      const uses = Object.entries(f.uses || {}).map(([k, l]) => `<span class="badge" title="${e(l.join(", "))}">${USE[k] || k}: ${e(l.join(", "))}</span>`).join(" ");
      return `<div style="display:grid;grid-template-columns:36px minmax(220px,1.2fr) minmax(260px,1.4fr);gap:14px;align-items:start;padding:12px 0;border-top:1px solid var(--border)">
        ${brandIcon(f.brand)}
        <div><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><b>${e(B.name || f.id)}</b>${ok ? '<span class="badge ok">Đã có trên server</span>' : '<span class="badge">Chưa có</span>'}</div>
          <div class="muted" style="margin-top:2px">${e(f.label)}${mine[f.id]?.at ? ` · sửa ${ago(mine[f.id].at)}` : ""}</div>
          ${uses ? `<div style="margin-top:6px;display:flex;gap:4px;flex-wrap:wrap">${uses}</div>` : ""}
          ${f.help ? `<div class="muted" style="margin-top:6px;font-size:12px">${f.help}</div>` : ""}
          ${B.get ? `<a href="${e(B.get)}" target="_blank" rel="noopener" style="font-size:13px;display:inline-block;margin-top:6px">Lấy key ở ${e(B.name.split(" · ")[0])} ↗</a>` : ""}</div>
        <div>${f.type === "area" ? `<textarea id="${id}" rows="3" placeholder="${ok ? "Dán để thay" : "Dán vào đây"}" style="font-family:monospace;font-size:12px"></textarea>` : `<input id="${id}" type="${f.type}" placeholder="${ok ? "Gõ để thay key đang có" : "Dán key vào đây"}" autocomplete="off">`}
          <div style="display:flex;gap:6px;margin-top:6px"><button class="btn small primary" data-save="${e(f.id)}" data-shelf="${f.shelf}" data-id="${id}">Lưu</button>${ok ? `<button class="btn small" data-clear="${e(f.id)}" data-shelf="${f.shelf}">Xoá</button>` : ""}</div></div></div>`;
    };
    $v().innerHTML = `${noCat()}<div class="card"><div class="head"><h2>Key &amp; provider</h2><span class="badge ${set ? "ok" : ""}">${set}/${all.length} đã có</span></div>
        <div class="muted">Máy đã ghép đọc key từ server khi cần và chỉ giữ trong bộ nhớ; sửa ở đây thì các máy nhận key mới trong vòng 5 phút. Trang này chỉ ghi, không đọc lại được giá trị key.</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">${groups.map((g) => `<a class="btn small" href="#" data-jump="${g.id}">${e(g.title)}</a>`).join("")}</div></div>
      ${groups.map((g) => `<div class="card" id="kg-${g.id}"><h2>${e(g.title)}</h2>${g.note ? `<div class="muted" style="margin-bottom:4px">${g.note}</div>` : ""}${g.fields.map(row).join("")}</div>`).join("")}`;
    $v().onclick = (ev) => {
      const j = ev.target.closest("[data-jump]");
      if (j) { ev.preventDefault(); q(`#kg-${j.dataset.jump}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
      const b = ev.target.closest("[data-save],[data-clear]"); if (!b) return;
      const name = b.dataset.save || b.dataset.clear, shelf = b.dataset.shelf, v = b.dataset.save ? q("#" + b.dataset.id).value.trim() : "";
      if (b.dataset.save && !v) return say("Dán key trước khi lưu.", true);
      (async () => {
        if (b.dataset.clear && !(await sure(`Xoá key này khỏi server? Các máy sẽ không dùng được nó nữa.`, "Xoá key"))) return;
        b.focus();
        run(async () => {
          await R().db("PUT", `vfs/${encodeURIComponent(R().uid())}/${shelf}/set/${encodeURIComponent(name)}`, { v, at: now() });
          await R().rest("PATCH", "keys/portal", { [name]: { at: now(), cleared: !v } });
          drawKeys();
        }, v ? "Đã lưu lên server. Các máy nhận trong vòng 5 phút." : "Đã xoá.");
      })();
    };
  }

  // ---------------------------------------------------------------- people who manage this portal
  const emailKey = (m) => String(m || "").trim().toLowerCase().replace(/\./g, ",");
  async function drawAdmins() {
    const owner = R().role() === "owner", uid = encodeURIComponent(R().uid());
    const list = Object.entries((await R().db("GET", `vfm/${uid}`).catch(() => ({}))) || {}).filter(([, m]) => m && m.email).sort((a, b) => (a[1].at || 0) - (b[1].at || 0));
    $v().innerHTML = `<div class="card"><h2>Người quản trị</h2>
      <div class="muted"><b>Admin tổng</b> (${e(R().email())}) có toàn quyền: máy, key &amp; provider, người quản trị và mọi kênh.
        <b>Quản trị kênh</b> đăng nhập bằng tài khoản Google của họ và chỉ thấy, quản trị các kênh được giao dưới đây hoặc kênh họ tự tạo; họ xem được danh sách máy nhưng không điều khiển máy, không sửa key.</div>
      <div class="table-wrap" style="margin-top:10px"><table><thead><tr><th>Quản trị kênh</th><th>Kênh được giao</th><th></th></tr></thead><tbody>
        ${list.map(([k, m]) => `<tr><td><b>${e(m.email)}</b><div class="muted">thêm ${m.at ? new Date(m.at).toLocaleString("vi-VN") : ""}</div></td>
          <td><div style="display:flex;flex-wrap:wrap;gap:4px 14px">${chans().map(([ck, c]) => `<label class="check" style="margin:0"><input type="checkbox" data-assign="${e(k)}" data-ch="${e(ck)}" ${c.managers?.[k] ? "checked" : ""}> ${e(c.name)}</label>`).join("") || '<span class="muted">Chưa có kênh.</span>'}</div></td>
          <td>${owner ? `<button class="btn small danger" data-rm="${e(k)}">Gỡ</button>` : ""}</td></tr>`).join("") || '<tr><td colspan="3" class="muted">Chưa có ai ngoài Admin tổng.</td></tr>'}
      </tbody></table></div>
      ${owner ? `<div class="row" style="margin-top:10px;align-items:end"><div style="max-width:340px"><label for="ad-email">Thêm email</label><input id="ad-email" type="email" placeholder="email@gmail.com"></div><button class="btn primary fit" id="ad-add">Thêm người quản trị</button></div>` : note("Bạn là người quản trị; chỉ chủ sở hữu sửa được danh sách này.")}</div>`;
    if (!owner) return;
    q("#ad-add").onclick = () => run(async () => {
      const email = q("#ad-email").value.trim().toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error("Email không đúng dạng.");
      if (email === R().email().toLowerCase()) throw new Error("Đây là tài khoản Admin tổng.");
      const k = encodeURIComponent(emailKey(email));
      await R().db("PUT", `vfm/${uid}/${k}`, { email, at: now() });
      await R().db("PUT", `vfmember/${k}`, R().uid()).catch(async () => { await R().db("DELETE", `vfm/${uid}/${k}`); throw new Error("Email này đã là người quản trị của một portal khác."); });
      drawAdmins();
    }, "Đã thêm. Giao kênh cho họ ở bảng trên; họ đăng nhập portal bằng email này.");
    $v().onchange = (ev) => {  // hand a channel to a manager, or take it back
      const b = ev.target.closest("[data-assign]"); if (!b) return;
      const path = `channels/${b.dataset.ch}/managers/${b.dataset.assign}`, on = b.checked;
      Promise.resolve(run(async () => { await (on ? R().rest("PUT", path, true) : R().rest("DELETE", path)); await loadChannels(); drawSide(); }, on ? "Đã giao kênh." : "Đã thu lại kênh."));
    };
    $v().onclick = (ev) => {
      const b = ev.target.closest("[data-rm]"); if (!b) return;
      const m = list.find(([k]) => k === b.dataset.rm)?.[1];
      sure(`Gỡ quyền quản trị của ${m?.email}? Người đó mất quyền ngay.`, "Gỡ quyền").then((y) => y && run(async () => { const k = encodeURIComponent(b.dataset.rm); await R().db("DELETE", `vfmember/${k}`); await R().db("DELETE", `vfm/${uid}/${k}`); for (const [ck, c] of chans()) if (c.managers?.[b.dataset.rm]) await R().rest("DELETE", `channels/${ck}/managers/${k}`).catch(() => {}); await loadChannels(); drawAdmins(); }, "Đã gỡ."));
    };
  }

  // ---------------------------------------------------------------- start
  async function refresh() {  // the rest of the pages: machines and their state every 20 s
    if (document.hidden || !H.active) return;
    await loadWorkers().catch(() => {});
    if (!H.active) return;
    watchMachines();
    drawSide();
    if (H.route.page === "machines") { refreshMachineOverview(); viewOnly(); }
    if (H.route.page === "dash") drawDashLive();
  }
  function leave() { H.active = false; document.body.classList.remove("vf-hub"); const b = q("#bell-btn"); if (b) b.onclick = (ev) => { ev.stopPropagation(); toggleBell(q("#bell-panel").hidden); }; }
  async function open() {
    H.active = true;
    document.body.classList.add("vf-hub");
    const css = document.createElement("style");
    css.textContent = ".vf-hub #view .row>.btn,.vf-hub #view .row>a.btn,.vf-hub #view .head .btn{flex:0 0 auto}.vf-hub #view .head{gap:8px;flex-wrap:wrap}.vf-hub #view tr.click{cursor:pointer}";
    document.head.appendChild(css);
    q("#toasts") && (q("#toasts").style.zIndex = 10000);
    try { H.alerts = JSON.parse(localStorage.getItem(NKEY()) || "[]"); } catch { H.alerts = []; }
    q("#bell-btn").onclick = (ev) => { ev.stopPropagation(); if (q("#bell-panel").hidden) openBellHub(); else q("#bell-panel").hidden = true; };  // the portal's own notifications
    drawBellHub();
    document.addEventListener("click", (ev) => { if (ev.target.id === "vf-out") R().signOut(); });
    q("#side").innerHTML = `<div class="brand"><span class="logo">${icon("play")}</span>Video Factory</div>`;
    $v().innerHTML = '<div class="skeleton" style="height:120px"></div><div class="skeleton" style="height:240px"></div>';
    await Promise.all([loadWorkers(), loadChannels().catch(() => {}), loadCatalog(), R().db("GET", `vfm/${encodeURIComponent(R().uid())}`).then((m) => { H.members = m || {}; }).catch(() => { H.members = {}; })]);
    watchMachines();
    if (!location.hash.startsWith("#/hub")) history.replaceState(null, "", href());
    listenJobs();
    render();
    freshStats();
    setInterval(refresh, 20000);
    setInterval(() => { if (!document.hidden && H.active) loadChannels().then(drawSide).catch(() => {}); }, 60000);
  }
  window.VF_HUB = { open, go: (...p) => go(...p), retoken: () => { if (H.es) listenJobs(); } };
})();
