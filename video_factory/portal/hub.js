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
  const now = () => R()?.now?.() ?? Date.now();  // by the server's clock (portal.js): the machines' times are compared with it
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
  // A real <dialog>: the keyboard stays inside it, Esc (or a click outside) means no, and the keyboard goes back to the
  // button that asked. A question about deleting or cancelling starts on the safe answer and paints the other one red.
  const dialog = (...a) => vfDialog(...a);  // app.js draws it: one dialog for the portal and for a machine's own pages
  const sure = (text, okLabel, danger = true, noLabel = "") => dialog(e(text), okLabel, danger, false, "", noLabel);
  const askText = (text, value) => dialog(e(text), "Lưu", false, true, value);
  // A notice with one way back ("Hoàn tác"), there for a few seconds.
  function undoToast(msg, undo, ms = 7000) {
    const box = q("#toasts"); if (!box) return say(msg);
    const el = document.createElement("div");
    el.className = "toast vf-undo";
    el.innerHTML = `<span>${e(msg)}</span><button type="button" class="vf-undo-btn" style="font-size:14px;font-weight:700;text-decoration:underline;min-height:40px;padding:0 6px;width:auto">Hoàn tác</button>`;
    const t = setTimeout(() => el.remove(), ms);
    el.querySelector("button").onclick = () => { clearTimeout(t); el.remove(); Promise.resolve().then(undo).catch((err) => say(err.message || String(err), true)); };
    while (box.children.length > 3) box.firstChild.remove();
    box.appendChild(el);
  }
  // Loading and failing, said in the page: grey blocks while a page's data is on its way, and a plain message with
  // "Thử lại" when it did not come. A page never stays blank and never keeps showing the page before it.
  const SKEL = '<div class="ld-tag" role="status">Đang tải…</div><div class="ld-skel skeleton" style="height:120px"></div><div class="ld-skel skeleton" style="height:240px"></div>';
  function busy(on) { const v = $v(); if (!v) return; if (on) { v.setAttribute("aria-busy", "true"); v.innerHTML = SKEL; } else v.removeAttribute("aria-busy"); }
  function failView(err, again, what = "trang này", home = true) {
    const v = $v(); if (!v) return;
    v.removeAttribute("aria-busy");
    const authBad = /hết hạn|không có quyền|đăng xuất tài khoản này/i.test(err?.message || "");   // a sign-in the server no longer takes: only signing in again helps
    v.innerHTML = `<div class="card vf-fail" role="alert"><h2>Chưa tải được ${e(what)}</h2><p>${e(err?.message || String(err || "Có lỗi không rõ."))}</p><div class="row" style="gap:8px">${authBad ? '<button class="btn primary fit" id="vf-relogin">Đăng xuất rồi đăng nhập lại</button><button class="btn fit" id="vf-again">Thử lại</button>' : '<button class="btn primary fit" id="vf-again">Thử lại</button>'}${home && H.route.page !== "dash" ? `<a class="btn fit" href="${href()}">Về tổng quan</a>` : ""}</div></div>`;
    v.onclick = (ev) => { if (ev.target.closest("#vf-again")) again(); if (ev.target.closest("#vf-relogin")) Promise.resolve(R().signOut()).catch(() => {}); };
  }
  const nf = (n) => (n == null ? "—" : (+n).toLocaleString("vi-VN"));
  // who directs the channel decides the owner's stops, as on the machine (db.directed): a channel saved before the
  // choice existed is AI-directed when it already published by itself
  const directed = (cfg) => { const who = ["ai", "human"].includes(cfg.director) ? cfg.director : cfg.auto_publish ? "ai" : "human"; return { ...cfg, director: who, script_review: who === "human", ask_refs: who === "human", auto_publish: who === "ai" }; };
  const cfgOf = (c) => { let x; try { x = { ...(H.cat?.channel_defaults || {}), ...JSON.parse(c?.config || "{}") }; } catch { x = { ...(H.cat?.channel_defaults || {}) }; } return directed(x); };
  // Admin tổng (the owner) sees and runs everything; a channel manager (member) only the channels that list it
  const boss = () => R().role() !== "member";
  const myKey = () => String(R().email() || "").trim().toLowerCase().replace(/\./g, ",");
  const mine = (c) => boss() || !!c?.managers?.[myKey()];
  const chans = () => Object.entries(H.channels).filter(([, c]) => c && c.name && mine(c)).sort((a, b) => a[1].name.localeCompare(b[1].name, "vi"));
  // A channel manager also sees that other channels have videos waiting or being made (the real length of the line), but
  // never whose or what: no title, no channel name, and a masked stranger for a picture.
  const foreign = (j) => !boss() && !!j && !mine(H.channels[j.channel]);
  // a video handed to another machine is left out, unless its first machine came back and is still making it (two copies then:
  // both are shown, so either can be cancelled)
  const gone = (j) => j.moved && !(j.worker && ["running", "waiting", "uploading", "claimed"].includes(j.status));
  const othersJobs = () => (boss() ? [] : Object.entries(H.jobs).filter(([, j]) => j && !j.hidden && !gone(j) && j.kind !== "crawl" && GROUPS.active.includes(j.status) && foreign(j)).sort((a, b) => (b[1].created || 0) - (a[1].created || 0)));
  const X_NAME = "Video của kênh khác", xAvatar = (size = 26) => `<img class="x-ava" src="/static/art/thumb/2b.webp" alt="" style="width:${size}px;height:${size}px">`;
  const jobsOf = (key) => Object.entries(H.jobs).filter(([, j]) => j && !j.hidden && !gone(j) && (!key || j.channel === key) && mine(H.channels[j.channel])).sort((a, b) => (b[1].created || 0) - (a[1].created || 0));

  // ---------------------------------------------------------------- data
  const live = (id) => { const w = H.workers[id]; return !!w && R().online(w); };
  const wname = (id) => H.reg[id]?.name || H.workers[id]?.info?.name || id || "";
  const machines = () => Object.keys({ ...H.reg, ...H.workers }).filter((id) => !H.reg[id]?.revoked && (H.reg[id] || H.workers[id]?.info)).sort();
  const fitOf = (wid, key) => H.workers[wid]?.fit?.[key];
  const runners = (key) => { const c = H.channels[key]; if (c?.owner) return [c.owner]; return machines().filter((id) => (!c?.workers || c.workers[id]) && fitOf(id, key)?.ok); };
  const ownNote = (c) => (c?.owner ? note(`Kênh này do máy <b>${e(wname(c.owner))}</b> tự chạy và chỉ đồng bộ lên server: video thêm ở đây do máy đó làm; thiết lập kênh, nhân vật, sách sửa trên máy đó.`) : "");
  // a machine whose ComfyUI draws the pictures of another machine's video (that machine's comfy_helpers): which video,
  // for which machine; the machine making the video says who draws with it
  const helpersOf = (id) => Object.keys(H.workers).filter((w) => w !== id && live(w) && H.workers[w]?.info?.helping?.worker === id && !H.workers[w]?.info?.doing);
  function helpLabel(h) {
    const j = H.jobs[h.hub], no = j?.local_id || h.vid;
    const what = !boss() && !(j && !foreign(j)) ? "video của kênh khác" : `${no ? `#${no} ` : ""}${j ? `${H.channels[j.channel]?.name ? `${H.channels[j.channel].name} · ` : ""}${jobName(j)}` : "video"}`;
    return `Đang vẽ ảnh giúp ${wname(h.worker)}: ${what}`;
  }
  function stateOf(id) {
    if (H.reg[id]?.revoked) return ["Đã thu hồi", "bad"];
    const w = H.workers[id];
    if (!w || !live(id)) return [w?.info?.at ? "Offline · mất liên lạc" : "Chưa kết nối", ""];
    const i = w.info || {};
    // a video being made comes first: an install waiting in the background for it to end is not what the machine does now
    if (i.state === "setup" && !i.doing) return [`Đang cài đặt${i.task ? ": " + i.task : ""}`, "warn"];
    if (i.update && !i.update.error || /^Đang cập nhật chương trình/.test(i.alert || "")) return [`Đang cập nhật${i.update?.percent ? ` · ${Math.round(i.update.percent)}%` : ""}`, "warn"];
    if (i.alert) return [`Tạm dừng: ${i.alert}`, "warn"];
    if (i.helping && !i.doing) return [helpLabel(i.helping), "run"];
    if (i.state === "busy" && !i.doing) return ["Online · chờ xử lý hàng đợi", "warn"];
    const hs = helpersOf(id);
    if (["busy", "running", "setup"].includes(i.state)) return [i.doing ? `Đang làm: ${!boss() && !(H.jobs[i.doing.hub] && !foreign(H.jobs[i.doing.hub])) ? "video của kênh khác" : i.doing.title || "video"} (${(boss() || (H.jobs[i.doing.hub] && !foreign(H.jobs[i.doing.hub]))) && i.doing.step ? i.doing.step : STAGE[i.doing.stage] || i.doing.stage || "bắt đầu"} · ${Math.round((i.doing.progress || 0) * 100)}%)${hs.length ? ` · ${hs.map(wname).join(", ")} vẽ ảnh cùng` : ""}` : `Bận (${i.queued || 0} video chờ)`, "run"];
    return ["Sẵn sàng", "ok"];
  }
  const shortState = (t) => { const s = String(t || ""), cut = /^(Tạm dừng|Đang cài đặt)/.test(s) ? s.split(":")[0] : s; return cut.length > 42 ? cut.slice(0, 40) + "…" : cut; };
  async function loadWorkers() {
    try {
      const [reg, workers] = await Promise.all([R().db("GET", `vfk/${encodeURIComponent(R().uid())}`), R().workersLite()]);
      // a machine's page also shows its log files and history: read for that machine only, when it is open
      const open = H.route?.page === "machine" && H.route.id && workers[H.route.id] ? H.route.id : "";
      if (open) {
        const at = `workers/${encodeURIComponent(open)}`;
        const [logs, audit] = await Promise.all([R().rest("GET", `${at}/logs`).catch(() => null), R().rest("GET", `${at}/audit`).catch(() => null)]);
        Object.assign(workers[open], logs ? { logs } : {}, audit ? { audit } : {});
      }
      H.reg = reg || {}; H.workers = workers || {}; H.workerReadError = false;
    } catch {
      // Preserve the last snapshot on a failed request; a network error is not an empty fleet.
      H.workerReadError = true;
    }
  }
  function workerMood(id) {
    if (H.reg[id]?.revoked || !live(id)) return "offline";
    const info = H.workers[id]?.info || {};
    return info.state === "setup" || (!info.alert && !!(info.doing || info.helping) && ["busy", "running", "setup"].includes(info.state)) ? "running" : "online";
  }
  function workerPortrait(id) {
    const mood = workerMood(id);
    return mood ? "" : "";  // no picture: the cards say the state in words
  }
  // a machine's battery, mains and sleep, and its line speed, in one short line each (what the machine's app reports)
  const dur = (s) => { s = Math.max(0, Math.round(s / 60)); return s >= 60 ? `${Math.floor(s / 60)} giờ${s % 60 ? ` ${s % 60} phút` : ""}` : `${s} phút`; };
  const KWH_VND = 3000;   // about EVN's middle household tier, VAT included
  const powerLines = (m) => {
    if (!m) return [];
    const out = [];
    if (m.battery_pct != null) out.push(`<span class="${m.plugged ? "" : m.battery_pct <= 20 ? "pw-low" : "pw-bat"}">${m.plugged ? "🔌" : "🔋"} Pin ${m.battery_pct}% · ${m.plugged ? "đang cắm nguồn" : `<b>đang dùng pin</b>${m.battery_left_s ? `, còn ~${dur(m.battery_left_s)}` : ""}`}</span>`);
    else if (m.awake_hold) out.push("<span>🔌 Máy bàn / không có pin</span>");
    if (m.sleep_s != null) {
      const left = m.sleep_s && m.idle_s != null ? m.sleep_s - m.idle_s : null;
      out.push(`<span title="Thời gian Windows cho máy ngồi không trước khi ngủ, theo nguồn đang dùng${m.idle_s != null ? `; máy không ai dùng ${dur(m.idle_s)}` : ""}">😴 ${!m.sleep_s ? "Windows: không bao giờ tự ngủ" : `Windows ngủ sau ${dur(m.sleep_s)} không dùng${left != null ? ` (còn ${dur(Math.max(0, left))})` : ""}`}${m.awake_hold && m.sleep_s ? " · <b>app đang giữ máy thức</b>, không tự ngủ" : ""}</span>`);
    }
    if (m.kwh_month != null) {
      const vnd = (k) => `${Math.round((+k || 0) * KWH_VND).toLocaleString("vi-VN")} ₫`, kw = (k, d) => (+k || 0).toLocaleString("vi-VN", { maximumFractionDigits: d });
      out.push(`<span class="pw-kwh" title="Ước tính: công suất card đồ hoạ do card tự báo + phần còn lại của máy theo tải CPU (nền ${25} W + tới 45 W). Giá điện tính ${KWH_VND.toLocaleString("vi-VN")} ₫/kWh (giá sinh hoạt bậc giữa của EVN). Đếm từ lúc máy chạy bản app có tính năng này.">⚡ Điện: đang dùng ~${m.power_w ?? "?"} W${m.gpu_w ? ` (card ${m.gpu_w} W)` : ""} · hôm nay <b>${kw(m.kwh_day, 2)} kWh ≈ ${vnd(m.kwh_day)}</b> · tháng này <b>${kw(m.kwh_month, 1)} kWh ≈ ${vnd(m.kwh_month)}</b>${m.kwh_total ? ` · tổng ${kw(m.kwh_total, 1)} kWh` : ""}</span>`);
    }
    if (m.speed_down_mbps != null) out.push(`<span>🚀 Mạng ↓ ${mbps(m.speed_down_mbps)} · ↑ ${mbps(m.speed_up_mbps)} Mbps${m.speed_ping_ms != null ? ` · ping ${m.speed_ping_ms} ms` : ""}</span>`);
    return out;
  };
  function workerCards(ids) {
    const warning = H.workerReadError ? '<p class="note warn" role="status">Chưa tải được trạng thái mới. Đang giữ thông tin lần gần nhất; hãy kiểm tra kết nối mạng.</p>' : "";
    return warning + `<div class="worker-cards">${ids.map(id => {
      const mood = workerMood(id), w = H.workers[id] || {}, info = w.info || {}, [label, cls] = stateOf(id);
      const doing = info.doing, raw = Number(doing?.progress), progress = Number.isFinite(raw) ? Math.max(0, Math.min(100, Math.round(raw * 100))) : 0;
      const caption = info.alert && live(id) ? "Đợi bạn xử lý để tiếp tục nhé." : mood === "offline" ? (info.at ? "Ngủ một chút… chờ tín hiệu trở lại." : "Chờ lần chào đầu tiên của bạn.") : info.state === "setup" ? "Đang chuẩn bị đồ nghề cho studio!" : mood === "running" ? "Đang biến ý tưởng thành thước phim ✦" : "Mình sẵn sàng rồi, cùng sáng tạo nhé!";
      return `<article class="worker-card" data-worker="${e(id)}" data-mood="${mood}"><div class="worker-card-art">${workerPortrait(id)}<span class="worker-kana" aria-hidden="true">${mood === "offline" ? "おやすみ" : mood === "running" ? "がんばる" : "準備OK"}</span></div><div class="worker-card-copy"><div class="head"><h3><a href="${href("m", id)}">${e(wname(id))}</a></h3><span class="badge ${cls}">${mood === "running" ? info.state === "setup" ? "Đang cài đặt" : "Đang chạy" : mood === "online" ? "Online" : "Offline"}</span></div><p class="worker-caption">${caption}</p><div class="worker-current">${e(label)}</div>${mood === "running" && doing ? `<progress max="100" value="${progress}" aria-label="Tiến độ video">${progress}%</progress>` : ""}${live(id) ? nextSlot(id) : ""}<div class="worker-meta">${live(id) ? `${Number(info.queued) || 0} video chờ${info.m?.cpu != null ? ` · CPU ${Math.round(info.m.cpu)}%` : ""}` : info.at ? `Liên lạc cuối: ${ago(info.at)}` : "Chưa từng kết nối"}</div>${powerLines(info.m).length ? `<div class="worker-power">${powerLines(info.m).join("")}</div>` : ""}</div></article>`;
    }).join("")}</div>`;
  }
  const museKey = (key) => String(key || "").replace(/[.#$\[\]\/]/g, "_");
  // The database bills every byte it sends. Opening the portal (a reload, a new tab, a phone waking up) used to read
  // the whole channel list and the catalogue each time; both change rarely, so this browser keeps the last copy and
  // reads them again only when they changed (hub/rev, the catalogue's hash: a few bytes each) - or, for the channels,
  // when the copy is older than half an hour (their YouTube numbers move without hub/rev). Every action that changes a
  // channel still reads it fresh (loadChannels() with no argument).
  const LS = { get: (k) => { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };
  const chKey = () => `vf-cache-ch-${R().uid()}`, catKey = () => `vf-cache-cat-${R().uid()}`;
  async function loadChannels(cached = false) {
    if (cached) {
      const keep = LS.get(chKey());
      if (keep && now() - (keep.at || 0) < 1800000) {
        const rev = await R().rest("GET", "hub/rev").catch(() => undefined);
        if (rev !== undefined && rev === keep.rev) { H.channels = keep.c || {}; H.muse = keep.m || {}; return; }
      }
    }
    const [rev, c, m] = await Promise.all([R().rest("GET", "hub/rev").catch(() => null), R().rest("GET", "channels"), R().rest("GET", "hub/muse").catch(() => null)]);
    H.channels = c || {}; if (m !== null || !H.muse) H.muse = m || {};
    LS.set(chKey(), { rev, at: now(), c: H.channels, m: H.muse });
  }
  // The owner gives a channel or a machine its own character; her face is then on its card, its page and its news.
  async function giveMuse(key, title) {
    if (!window.VFWaifu?.choose) return;
    const id = await window.VFWaifu.choose(title, H.muse?.[museKey(key)] || window.VFPageArt?.hostOf?.(key, key[0] === "m")?.id);
    if (!id) return;
    try { await R().rest("PUT", `hub/muse/${encodeURIComponent(museKey(key))}`, id); H.muse = { ...(H.muse || {}), [museKey(key)]: id }; say("Đã giao nhân vật. Từ giờ tin về đây do cô ấy báo!"); render(); }
    catch (err) { say(err.message || "Chưa lưu được. Thử lại sau ít phút.", true); }
  }
  async function loadCatalog() {
    const hash = await R().rest("GET", "hub/catalog/hash").catch(() => undefined), keep = LS.get(catKey());
    let c;
    if (hash && keep?.hash === hash) c = keep;   // the same catalogue as last time: not read again
    else { c = await R().rest("GET", "hub/catalog"); if (c?.hash && c?.data) LS.set(catKey(), { hash: c.hash, data: c.data }); }  // a failed read is the caller's to show; "no catalogue yet" is a clean null
    const hadCat = !!H.cat;
    try { H.cat = c?.data ? JSON.parse(c.data) : null; } catch { H.cat = null; }
    if (!hadCat && H.cat && H.active && H.started && ["dash", "new"].includes(H.route?.page)) setTimeout(() => { if (!isDirty()) render(); }, 0);
  }
  async function bump() { await R().rest("PUT", "hub/rev", now()); }
  const qbump = () => R().rest("PUT", "hub/qrev", now()).catch(() => {});   // machines look for new videos only when this moves
  // One live connection for every tab of this browser. The database answers over HTTP/1.1, where a browser allows
  // six connections to one site for ALL its tabs together, and an open stream keeps one for as long as it lives: six
  // tabs, six streams, and a seventh tab could not even start (it stayed blank until another tab closed). So one tab
  // holds the stream (the first one; when it closes, the next in line takes over by itself) and tells the others what
  // changed. A browser without the two features this needs falls back to a stream per tab, closed while the tab is hidden.
  let bc = null, lead = null, soloTimer = 0, heard = 0;
  // the list goes with the moment the stream last heard the server: a tab that holds a dead stream (a phone tab asleep)
  // must not pass its old list off as fresh
  function shareJobs() { if (bc && H.es && H.jobsReady) try { bc.postMessage({ t: "jobs", jobs: H.jobs, beat: H.jobsBeat || 0 }); } catch {} }
  function joinJobs() {  // a tab that does not hold the stream asks for the list; if nobody answers it opens its own
    if (lead) return;
    if (!bc) return listenJobs();
    const asked = now();
    try { bc.postMessage({ t: "hello" }); } catch {}
    clearTimeout(soloTimer);
    soloTimer = setTimeout(() => { if (H.active && !lead && !H.es && heard < asked && !document.hidden) listenJobs(); }, 5000);
  }
  function startJobs() {
    const name = "vf-jobs-" + R().uid();
    if (!navigator.locks?.request || !window.BroadcastChannel) return listenJobs();
    bc = new BroadcastChannel(name);
    bc.onmessage = (ev) => {
      const m = ev.data || {};
      if (m.t === "hello") return shareJobs();
      if (m.t === "beat") { if (now() - (m.beat || 0) < 75000) heard = now(); return; }   // the holder is alive and hears the server
      if (m.t !== "jobs" || H.es || !H.active) return;  // a tab with its own stream already knows
      if (m.beat && now() - m.beat > 75000) { if (!document.hidden) listenJobs(); return; }   // an old list from a dead stream: its own
      heard = now(); H.jobs = m.jobs || {}; H.jobsReady = true;
      watchJobs(); jobsChanged();
    };
    // the lock is held until this tab closes (or leaves the admin pages): whoever holds it holds the stream
    navigator.locks.request(name, () => new Promise((free) => { if (!H.active) return free(); lead = free; clearTimeout(soloTimer); listenJobs(); })).catch(() => { if (H.active && !H.es) listenJobs(); });
    joinJobs();
  }
  function stopJobs() { clearTimeout(soloTimer); H.es?.close(); H.es = null; lead?.(); lead = null; bc?.close(); bc = null; }
  // A tab hidden for a moment (a phone switching to another app and back) keeps its stream: closing it at once meant the
  // whole list of jobs was read again on every return. Hidden for 2 minutes, it lets the connection go.
  // A phone that slept or switched to another app keeps streams that look open but hear nothing (the system cut them
  // without telling the page): a card stayed at 74% for half an hour. Silent past the server's keep-alive (every ~30 s),
  // a stream is opened again - checked every 20 s and as soon as the tab is looked at again.
  function reviveStreams() {
    if (document.hidden || !H.active) return;
    const quiet = 75000;
    if (H.es && now() - (H.jobsBeat || 0) > quiet) listenJobs();
    // the tab holding the shared stream says it is alive; a tab that hears nothing from it (it sleeps hidden, or its
    // stream died) opens its own
    if (lead && H.es && bc) try { bc.postMessage({ t: "beat", beat: H.jobsBeat || 0 }); } catch {}
    if (!H.es && !lead && bc && H.started && now() - heard > quiet) listenJobs();
    for (const [id, es] of Object.entries(H.beatEs || {})) if (now() - (es._beat || 0) > quiet) { es.close(); delete H.beatEs[id]; }
    if (H.beatEs && Object.keys(H.workers || {}).some((id) => !H.beatEs[id])) watchBeats();
  }
  setInterval(reviveStreams, 20000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) setTimeout(reviveStreams, 300); });
  // A tab left open on a screen nobody looks at (no mouse, key or touch for 10 minutes, or another window in front of
  // it for 10 minutes) counts as hidden: every stream and poll that stops for a hidden tab stops for it too, so a page
  // left on overnight downloads nothing. The tab holding the stream the other tabs share lets it go as well (after 10
  // minutes hidden or away): a tab still in use opens its own. Touched again, it all comes back at once.
  const AWAY_MS = 600000;
  const docHidden = Object.getOwnPropertyDescriptor(Document.prototype, "hidden");
  const docState = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState");
  const reallyHidden = () => !!docHidden?.get?.call(document);
  let away = false, lastUse = now(), blurAt = document.hasFocus() ? 0 : now(), hiddenAt = reallyHidden() ? now() : 0;
  if (docHidden?.get && docState?.get) try {
    Object.defineProperty(document, "hidden", { configurable: true, get: () => reallyHidden() || away });
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => (reallyHidden() || away ? "hidden" : docState.get.call(document)) });
  } catch { /* an old browser: only a really hidden tab rests */ }
  const playing = () => [...document.querySelectorAll("video,audio")].some((m) => !m.paused && !m.ended);
  const restLead = () => { if (lead && H.es) { H.es.close(); H.es = null; } };
  const wakeLead = () => { if (lead && !H.es && H.active) listenJobs(); };
  const setAway = (v) => {
    if (v === away) return;
    away = v;
    if (v) restLead();
    document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
    if (!v) wakeLead();
  };
  const used = () => { lastUse = now(); if (away && !reallyHidden()) setAway(false); };
  for (const t of ["pointerdown", "pointermove", "keydown", "wheel", "touchstart", "scroll"]) addEventListener(t, used, { passive: true, capture: true });
  addEventListener("focus", () => { blurAt = 0; used(); });
  addEventListener("blur", () => { blurAt = now(); });
  // runs before every other listener (window, capture): a tab really shown again is in use again
  addEventListener("visibilitychange", (ev) => {
    if (!ev.isTrusted) return;
    if (reallyHidden()) { hiddenAt = now(); return; }
    hiddenAt = 0; lastUse = now(); away = false; wakeLead();
  }, true);
  setInterval(() => {
    if (reallyHidden()) { if (hiddenAt && now() - hiddenAt > AWAY_MS) restLead(); return; }
    if (away) return;
    if (playing()) { lastUse = now(); return; }
    if (now() - lastUse > AWAY_MS || (blurAt && now() - blurAt > AWAY_MS)) setAway(true);
  }, 30000);
  let hideTimer = 0;
  document.addEventListener("visibilitychange", () => {
    if (!H.active || !H.started || lead) return;  // the tab holding the shared stream keeps it for the others
    clearTimeout(hideTimer);
    if (document.hidden) { clearTimeout(soloTimer); hideTimer = setTimeout(() => { if (document.hidden && !lead) { H.es?.close(); H.es = null; } }, 120000); }
    else if (!H.es) joinJobs();
  });
  function listenJobs() {
    H.es?.close(); H.es = null;
    if (document.hidden && !lead) return;  // taken again when the tab is looked at
    const es = (H.es = R().stream("hub/jobs", 'orderBy="$key"&limitToLast=800'));
    const on = (ev) => {
      const m = JSON.parse(ev.data);
      if (!m) return;
      const parts = m.path.split("/").filter(Boolean);
      if (!parts.length) H.jobs = ev.type === "patch" ? { ...H.jobs, ...(m.data || {}) } : m.data || {};
      else if (parts.length === 1) { if (m.data === null) delete H.jobs[parts[0]]; else H.jobs[parts[0]] = ev.type === "patch" ? { ...(H.jobs[parts[0]] || {}), ...m.data } : m.data; }
      else { const j = (H.jobs[parts[0]] = H.jobs[parts[0]] || {}); if (m.data === null) delete j[parts[1]]; else j[parts[1]] = m.data; }
      for (const k of Object.keys(H.jobs)) if (!H.jobs[k]) delete H.jobs[k];
      H.jobsReady = true;
      watchJobs();
      jobsChanged();
    };
    es.addEventListener("put", on); es.addEventListener("patch", on);
    H.jobsBeat = now();
    for (const t of ["put", "patch", "keep-alive"]) es.addEventListener(t, () => { if (H.es === es) H.jobsBeat = now(); });
    es.onerror = () => {
      if (H.es !== es) return;  // an old stream, closed on purpose
      R().banner("Mất kết nối tới server, đang thử lại…");
      if (es.readyState === 2) setTimeout(() => { if (H.es === es && es.readyState === 2) listenJobs(); }, 5000);
    };
    es.onopen = () => R().banner("");
  }
  let jobsTimer = 0;
  function jobsChanged() {  // many small changes arrive together: draw once
    clearTimeout(jobsTimer);
    jobsTimer = setTimeout(() => { shareJobs(); if (!H.active) return; drawSide(); qa("[data-jobs]").forEach((box) => drawJobList(box)); qa("[data-factory]").forEach((box) => drawFactory(box)); qa("[data-next]").forEach((x) => { const h = nextHtml(x.dataset.next); x.hidden = !h; if (x._h !== h) { x._h = h; x.innerHTML = h; } }); drawTurns(); if (H.route.page === "dash") (simple() ? simpleHome : drawDash)(); }, 120);
  }

  // ---------------------------------------------------------------- statuses
  const JOB = { handoff: ["Đã có kịch bản, giọng, ảnh: chờ máy làm tiếp", "run"], queued: ["Chờ máy nhận", ""], claimed: ["Máy vừa nhận", "run"], waiting: ["Trong hàng đợi của máy", "run"], done: ["Xong", "ok"] };
  const GROUPS = { active: ["handoff", "queued", "claimed", "waiting", "running", "uploading"], review: ["script_review", "refs", "music", "review"], done: ["scheduled", "published", "done"], bad: ["error", "cancelled"] };
  GROUPS.now = [...GROUPS.active, ...GROUPS.review];   // the queue opens on what is still to do: being made, waiting for a machine, waiting for the owner
  // a finished video YouTube would not take today (its daily upload limit): the machine posts it again by itself at the
  // time it said, so it is not waiting for anybody
  const quotaWait = (j) => (j?.status === "review" || (j?.status === "error" && j.stage === "short")) && /Hết hạn mức YouTube/.test(j.error || "");
  const isReview = (j) => GROUPS.review.includes(j.status) && !quotaWait(j);
  const jobLabel = (j) => { if (quotaWait(j)) { const at = /lúc (\d{1,2}:\d{2})/.exec(j.error || "")?.[1]; return `<span class="badge run">Chờ đăng lại${at ? ` ${at}` : ""}</span>`; }
    const [t, c] = JOB[j.status] || STATUS[j.status] || [j.status || "?", ""]; return `<span class="badge ${c}">${e(t)}${j.later ? " · ⏸ tạm dừng" : ""}${j.status === "running" && j.stage ? ` · ${e(STAGE[j.stage] || j.stage)} ${Math.round((j.progress || 0) * 100)}%` : ""}</span>`; };
  // ---------------------------------------------------------------- one family of drawn icons instead of emoji
  // Labels all over these pages were written with an emoji in front ("👁 1.204", "🌐 IP công cộng"): each system draws
  // those its own way, in its own colours. A label that starts with one of them gets the drawn icon of the same meaning
  // (ICONS in app.js: one stroke, the colour of the text around it). What viewers and owners wrote themselves - titles,
  // comments, names, anything typed into a field - is never touched.
  const EMO = { "👁": "eye", "👍": "like", "💬": "comment", "🖼": "image", "🌐": "globe", "🏠": "home", "📍": "pin", "📡": "tower", "🚀": "speed", "📶": "signal", "🧠": "cpu", "🧩": "ram",
    "💾": "disk", "🎮": "gpu", "⚡": "zap", "🤖": "bot", "🔌": "plug", "🔋": "battery", "😴": "moon", "🎬": "film", "🔎": "search", "🔔": "bell", "🔑": "key", "🔒": "lock", "⏸": "pause",
    "⚠": "warn", "✅": "ok", "📝": "edit", "⛔": "bad", "🔥": "flame", "📱": "phone", "💻": "laptop", "📦": "box", "🎨": "palette", "↻": "refresh", "↺": "refresh" };
  const EMO_RE = new RegExp(`^(\\s*)(${Object.keys(EMO).join("|")})\\uFE0F?(\\s?)`, "u");
  const EMO_SKIP = "input,textarea,select,option,script,style,[contenteditable],.cm-t,.cm-h,.sh-t,.vc-t,.gv-say,.sp-ref-art,.vft-card,h3,[data-raw]";
  function iconize(root) {
    if (!root || root.nodeType !== 1 || root.closest?.(EMO_SKIP)) return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), found = [];
    for (let n = w.nextNode(); n; n = w.nextNode()) if (n.nodeValue.length < 400 && EMO_RE.test(n.nodeValue) && !n.parentElement?.closest(EMO_SKIP)) found.push(n);
    for (const n of found) {
      const m = n.nodeValue.match(EMO_RE), t = document.createElement("template");
      t.innerHTML = icon(EMO[m[2]], "ic");
      n.nodeValue = n.nodeValue.slice(m[0].length);
      n.parentNode.insertBefore(t.content, n);
      if (n.nodeValue && m[3]) n.parentNode.insertBefore(document.createTextNode(" "), n);
    }
  }
  let iconizeDue = false;
  new MutationObserver((list) => {
    if (iconizeDue) return;
    if (!list.some((m) => m.addedNodes.length || m.type === "characterData")) return;
    iconizeDue = true;
    requestAnimationFrame(() => { iconizeDue = false; iconize(document.body); });
  }).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  const jobName = (j) => j.title || j.topic || (j.kind === "crawl" ? "Quét nguồn" : j.status === "queued" ? "AI sẽ tự chọn chủ đề" : "AI đang chọn chủ đề…");

  // A channel's numbers, by where they come from: YouTube (all time, the last 28 days, the Partner Programme's 12 months),
  // its Facebook page if it has one, and the studio's own work on it
  // today's gain since the first reading of the day (the server keeps it): "+12 hôm nay"
  const todayGain = (yt, k) => { const day = new Date(now() + 7 * 3600000).toISOString().slice(0, 10), base = yt?.[k === "subs" ? "day0_subs" : "day0_views"];
    return yt?.day0 === day && base != null && yt[k] != null ? Math.max(0, yt[k] - base) : null; };
  const todayUp = (yt, k) => { const g = todayGain(yt, k); return g == null ? "" : `<small class="up-today">+${nf(g)} hôm nay</small>`; };
  function chanStats(c, key, yt, f, js) {
    const sec = (cls, title, sub, body, act = "") => `<section class="cs-sec ${cls}"><h3 class="cs-h" data-raw><span class="cs-h-t">${title}${sub ? ` <small class="muted">${sub}</small>` : ""}</span>${act}</h3><div class="kpis cs-kpis">${body}</div></section>`;
    const again = c.has_logins ? `<button type="button" class="btn small cs-again" data-stats="1" title="Lấy số liệu mới nhất từ YouTube và Facebook">${icon("refresh", "ic")} Cập nhật</button>` : "";
    const dash = (label, why) => `<div class="kpi" title="${e(why)}"><div class="n">—</div><div class="l">${label}</div></div>`;
    const sgn = (n) => (n > 0 ? `+${nf(n)}` : nf(n));
    const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
    const d = yt.d28, pct = Math.min(100, Math.round(((yt.watch_h365 || 0) / 4000) * 100));
    const ypp = yt.watch_h365 != null ? `<div class="kpi cs-ypp" title="YouTube Partner Program cần 1.000 người đăng ký và 4.000 giờ xem công khai trong 12 tháng (hoặc 10 triệu lượt xem Shorts trong 90 ngày)"><div class="n">${nf(Math.round(yt.watch_h365))}<small>/4.000 giờ</small></div><div class="l">Giờ xem 12 tháng (bật kiếm tiền)</div><div class="cs-bar"><i style="width:${pct}%"></i></div><div class="l">${nf(yt.subs)}/1.000 người đăng ký</div></div>` : "";
    const why = yt.watch_err ? `YouTube chưa trả số liệu Analytics: ${yt.watch_err}` : "Bấm “Cập nhật thông số” để lấy";
    const ytBody = !yt.title ? '<div class="muted">Chưa kết nối YouTube.</div>'
      : kpi(nf(yt.subs) + todayUp(yt, "subs"), "Người đăng ký") + kpi(nf(yt.views) + todayUp(yt, "views"), "Lượt xem (tổng)") + (yt.watch_h != null ? kpi(`${nf(Math.round(yt.watch_h))} giờ`, "Giờ xem (tổng)") : dash("Giờ xem (tổng)", why))
        + kpi(nf(yt.videos), "Video trên YouTube") + (yt.videos ? kpi(nf(Math.round((yt.views || 0) / yt.videos)), "Lượt xem TB / video") : "")
        + kpi(nf(yt.likes), "Lượt thích") + kpi(nf(yt.comments), "Bình luận")
        + (yt.last_upload ? kpi(ago(yt.last_upload), "Video mới nhất đăng") : "") + ypp;
    const d28 = d ? kpi(nf(d.views), "Lượt xem") + kpi(`${nf(d.watch_h)} giờ`, "Giờ xem") + kpi(sgn(d.subs_net), `Người đăng ký mới (+${nf(d.subs_gained)} / −${nf(d.subs_lost)})`) + kpi(mmss(d.avg_view_s || 0), "Thời gian xem TB mỗi lượt")
      : dash("28 ngày qua", why);
    const fbBody = kpi(nf(f.followers), "Người theo dõi") + (f.fans != null ? kpi(nf(f.fans), "Lượt thích Trang") : "") + (f.stats_at ? kpi(ago(f.stats_at), "Cập nhật") : "");
    const vids = href("c", key, "videos");
    const studio = kpi(js.filter((j) => GROUPS.active.includes(j.status)).length, "Đang làm", vids) + kpi(js.filter(isReview).length, "Chờ duyệt", withFilter(vids, "review"))
      + kpi(js.filter((j) => GROUPS.done.includes(j.status)).length, "Đã đăng / xong", withFilter(vids, "done")) + kpi(js.filter((j) => j.status === "error").length, "Lỗi", withFilter(vids, "bad"));
    return `<div class="cs-wrap">${sec("cs-yt", `${SVC.yt} YouTube`, yt.stats_at ? `cập nhật ${ago(yt.stats_at)}` : "", ytBody, again)}
      ${yt.title ? sec("cs-yt cs-28", `${SVC.yt} 28 ngày qua`, "YouTube Analytics, chậm 1–2 ngày", d28) : ""}
      ${c.facebook ? sec("cs-fb", `${SVC.fb} Facebook`, e(c.facebook), fbBody) : ""}
      ${sec("cs-st", `${icon("film", "ic")} Trong studio`, "video portal đang làm cho kênh", studio)}</div>`;
  }
  // ---------------------------------------------------------------- the simple face of the portal
  // Two faces of the same pages: "Đơn giản" for someone who only wants their YouTube / Facebook channels to get videos
  // (their channels, make videos, views, how busy the machines are), "Chuyên gia" for everything. Chosen on the first
  // visit, remembered by this browser, switched any time from the menu. Same theme, same pictures.
  const UI_KEY = () => `vf-ui-${R().uid()}-${myKey() || "owner"}`;
  // What Admin tổng allows a channel manager (admins page): the themes they may use and the face of the portal, kept
  // on their entry vfm/<owner>/<key> ({themes: {full: true, ...}, ui: "simple" | "pro"}). No entry, no limit; never the owner.
  const myRules = () => (R().role() === "member" ? (H.members || {})[myKey()] || {} : {});
  const lockedUi = () => (["simple", "pro"].includes(myRules().ui) ? myRules().ui : "");
  const allowedThemes = () => { const t = myRules().themes || null, all = GATE_THEMES.map((x) => x.id), ok = t ? all.filter((id) => t[id]) : []; return ok.length ? ok : all; };
  const themeOk = (id) => allowedThemes().includes(id);
  const uiMode = () => "pro";   // one face, the local app's: the "Đơn giản / Chuyên gia" choice is gone
  const simple = () => uiMode() === "simple";
  // what a simple settings page shows; everything else stays as it is, under "Hiện tất cả thiết lập"
  const LITE_KEYS = new Set(["name", "language", "niche", "topics", "tts_engine", "tts_voice", "format", "duration_min", "duration_sec", "publish_days", "publish_time", "look", "style_prompt"]);
  function setUi(m) {
    try { localStorage.setItem(UI_KEY(), m); } catch {}
    q("#vf-uipick")?.remove();
    document.body.classList.toggle("vf-simple", m === "simple");
    render();
  }
  function uiChooser() {
    if (q("#vf-uipick")) return;
    const all = window.VFWaifu?.all?.() || [], pic = (i) => (all.length ? `<img src="${e(window.VFWaifu.srcOf(all[i % all.length]))}" alt="" aria-hidden="true">` : "");
    const box = document.createElement("div");
    box.id = "vf-uipick"; box.className = "vf-uipick";
    box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-labelledby", "uip-h");
    box.innerHTML = `<div class="uip-in"><p class="uip-hi" lang="ja" aria-hidden="true">ようこそ</p><h2 id="uip-h">Bạn muốn dùng giao diện nào?</h2>
      <p class="muted">Chọn một lần, trình duyệt này nhớ luôn. Đổi lại bất cứ lúc nào bằng nút ở menu bên trái.</p>
      <div class="uip-cards">
        <button type="button" class="uip-card" data-ui="simple">${pic(1)}<span class="uip-jp" lang="ja" aria-hidden="true">シンプル</span><b>Đơn giản</b><small>Kênh YouTube và Facebook của bạn, tạo video, xem lượt xem. Không cần hiểu kỹ thuật.</small></button>
        <button type="button" class="uip-card" data-ui="pro">${pic(4)}<span class="uip-jp" lang="ja" aria-hidden="true">プロ</span><b>Chuyên gia</b><small>Đầy đủ mọi thứ: hàng đợi chi tiết, từng bước thiết lập, quản lý máy, chi phí.</small></button>
      </div></div>`;
    document.body.append(box);
    box.onclick = (ev) => { const b = ev.target.closest("[data-ui]"); if (b) setUi(b.dataset.ui); };
    box.querySelector("[data-ui]").focus();
  }
  const UI_CSS = `
    .vf-uipick{position:fixed;inset:0;z-index:9990;display:grid;place-items:center;padding:18px;background:rgba(8,5,18,.82);backdrop-filter:blur(6px)}
    .uip-in{width:min(860px,100%);max-height:calc(100dvh - 24px);overflow:auto;text-align:center;padding:22px 20px;border-radius:24px;color:var(--text);
      background:radial-gradient(circle at 12% 8%,rgba(255,79,163,.16),transparent 42%),radial-gradient(circle at 92% 96%,rgba(122,92,255,.16),transparent 45%),var(--surface,#fff);
      border:3px solid var(--text,#2a1838);box-shadow:8px 8px 0 var(--primary,#ff4fa3)}
    .uip-in h2{color:var(--text)}
    .uip-hi{margin:0;font-size:clamp(28px,6vw,52px);font-weight:900;letter-spacing:.08em;color:var(--primary,#ff4fa3);text-shadow:3px 3px 0 rgba(0,0,0,.4)}
    .uip-in h2{margin:4px 0 6px}
    .uip-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;margin-top:18px}
    .uip-card{position:relative;overflow:hidden;display:grid;gap:6px;justify-items:start;text-align:left;min-height:300px;padding:22px;border-radius:18px;border:2px solid var(--border,#3b2f5c);background:var(--surface,#160f2a);color:var(--text,#fff);cursor:pointer;transition:transform .15s,border-color .15s}
    .uip-card:hover,.uip-card:focus-visible{transform:translateY(-3px);border-color:var(--primary,#ff4fa3)}
    .uip-card img{position:absolute;right:-8px;bottom:0;height:92%;max-width:44%;object-fit:contain;object-position:bottom right;opacity:.95;pointer-events:none}
    .uip-card b{font-size:26px;position:relative}.uip-card small{max-width:54%;color:var(--muted,#b9b0d6);position:relative;line-height:1.45}
    .uip-jp{font-size:40px;font-weight:900;line-height:1;color:var(--primary,#ff4fa3);opacity:.85;position:relative}
    .side-segs{display:grid;gap:10px;margin:12px 8px 6px}.side-seg .seg-h{display:block;font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0 0 4px 4px}
    .seg-b{display:grid;grid-template-columns:1fr 1fr;padding:3px;border-radius:12px;background:var(--surface-2,rgba(255,255,255,.06));box-shadow:inset 0 0 0 1px var(--border,#3b2f5c)}
    .seg-b button{padding:8px 6px;border:0;border-radius:9px;background:transparent;color:var(--muted);font:inherit;font-weight:700;cursor:pointer}
    .seg-b button[aria-pressed=true]{background:linear-gradient(135deg,var(--primary,#ff4fa3),#7a5cff);color:#fff;cursor:default}
    .side-sws{display:flex;gap:10px;justify-content:center;margin:12px 8px 6px}
    .side-sw{display:flex;align-items:center;gap:6px;padding:6px 8px;border-radius:999px;border:1px solid var(--border,#3b2f5c);background:var(--surface,transparent);color:var(--text);cursor:pointer;font:inherit}
    .side-sw:hover{border-color:var(--primary,#ff4fa3)}.side-sw .sw-l,.side-sw .sw-r{font-size:13px;font-weight:800;opacity:.45}
    .side-sw[aria-checked=false] .sw-l,.side-sw[aria-checked=true] .sw-r{opacity:1;color:var(--primary,#ff4fa3)}
    .sw-track{position:relative;width:42px;height:24px;border-radius:999px;background:var(--surface-2,rgba(255,255,255,.1));box-shadow:inset 0 0 0 1px var(--border,#3b2f5c)}
    .sw-knob{position:absolute;top:2px;left:2px;width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:900;background:linear-gradient(135deg,var(--primary,#ff4fa3),#7a5cff);color:#fff;transition:left .2s}
    .side-sw[aria-checked=true] .sw-knob{left:20px}
    .side-ui{display:flex;align-items:center;gap:8px;width:calc(100% - 16px);margin:10px 8px 4px;padding:9px 12px;border-radius:10px;border:1px dashed var(--border,#3b2f5c);background:transparent;color:var(--text);cursor:pointer;font:inherit}
    .side-ui:hover{border-color:var(--primary,#ff4fa3)}.side-ui i{margin-left:auto;font-style:normal;opacity:.7}
    .sp-svc{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin-bottom:18px}
    .sp-tile{display:flex;align-items:center;gap:14px;padding:22px;border-radius:16px;border:2px solid var(--border);background:var(--surface);color:var(--text);text-decoration:none;transition:transform .15s,border-color .15s}
    .sp-tile:hover{transform:translateY(-2px);border-color:var(--primary,#ff4fa3)}
    .sp-tile svg{width:44px;height:44px;flex:0 0 auto}.sp-tile b{display:block;font-size:22px}.sp-tile small{color:var(--muted)}
    .sp-chans{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
    .sp-chan{display:flex;gap:12px;align-items:center;padding:14px;border-radius:14px;border:1px solid var(--border);background:var(--surface);color:var(--text);text-decoration:none}
    .sp-chan:hover{border-color:var(--primary,#ff4fa3)}.sp-chan b{display:block}.sp-chan small{color:var(--muted)}
    .sp-tabs{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 4px}
    .sp-tabs a{padding:8px 16px;border-radius:999px;border:1px solid var(--border);color:var(--text);text-decoration:none}
    .sp-tabs a[aria-current]{background:var(--primary,#ff4fa3);border-color:transparent;color:#fff;font-weight:700}
    .sp-make .row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
    .sp-make input[type=number]{width:90px}
    .sp-make details{margin-top:12px}.sp-make summary{cursor:pointer;color:var(--muted)}
    .vf-lite [data-lite]{display:none !important}
    .nw-in{width:min(720px,100%)}.nw-opts{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-top:14px}
    .nw-opt{display:grid;gap:4px;justify-items:start;text-align:left;padding:16px;border-radius:16px;border:2px solid var(--border,#3b2f5c);background:var(--surface,#160f2a);color:var(--text,#fff);cursor:pointer;font:inherit;transition:transform .15s,border-color .15s}
    .nw-opt:hover,.nw-opt:focus-visible{transform:translateY(-2px);border-color:var(--primary,#ff4fa3)}.nw-ic{font-size:30px;line-height:1}.nw-opt b{font-size:17px}.nw-opt small{color:var(--muted,#b9b0d6)}
    .nw-foot{display:flex;gap:8px;justify-content:center;margin-top:16px}
    .nw-in{position:relative}.nw-in.has-muse{display:grid;grid-template-columns:minmax(96px,34%) 1fr;gap:14px;align-items:end;text-align:left}
    .nw-main{min-width:0}.nw-in.has-muse .nw-opts{grid-template-columns:1fr}.nw-in.has-muse .nw-foot{justify-content:flex-start}
    .nw-muse{margin:0;display:grid;justify-items:center;align-self:stretch;align-content:end;gap:8px;pointer-events:none}
    .nw-muse img{width:100%;max-height:min(58vh,440px);object-fit:contain;object-position:bottom;filter:drop-shadow(0 10px 22px rgba(0,0,0,.35));animation:nw-in .45s cubic-bezier(.2,.9,.3,1.3) both}
    .nw-muse figcaption{order:-1;padding:8px 12px;border-radius:14px 14px 14px 4px;background:#fff;color:#2a1838;font-weight:700;font-size:13px;text-align:left;box-shadow:3px 3px 0 var(--primary,#ff4fa3)}
    .nw-in .uip-hi{font-size:clamp(22px,5vw,34px)}.nw-in h2{font-size:18px;margin:2px 0 0}
    .nw-opt{grid-template-columns:auto 1fr;align-items:center;gap:10px;padding:12px 14px}.nw-opt .nw-ic{font-size:24px}.nw-opt b{font-size:16px}
    @keyframes nw-in{from{transform:translateY(24px) scale(.92);opacity:0}to{transform:none;opacity:1}}
    @media (prefers-reduced-motion:reduce){.nw-muse img{animation:none}}
    .vf-ai-only section.card:not(:has(#niche)),.vf-ai-only .savebar{display:none !important}
    .sp-mach{display:grid;gap:8px;padding:16px;border-radius:14px;border:1px solid var(--border);background:var(--surface)}
    .sp-mach-h{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
    .sp-home{display:grid;gap:18px}
    .sp-theme{position:relative;display:flex;align-items:center;gap:12px;padding:10px 12px 10px 16px;border-radius:16px;background:linear-gradient(100deg,color-mix(in srgb,var(--primary,#ff4fa3) 16%,var(--surface)),var(--surface) 70%);border:2px solid var(--ink,#1a1423);box-shadow:4px 4px 0 var(--hard,#ff4fa3);cursor:pointer;overflow:visible;margin-top:26px}
    .sp-th-jp{grid-area:jp;font-weight:900;color:var(--primary,#ff4fa3)}.sp-th-n{grid-area:n;white-space:nowrap}.sp-th-bar{grid-area:bar;margin:0 8px 0 16px}.sp-theme>.btn{grid-area:btn}
    .sp-th-t{grid-area:t;font-size:12px;color:var(--muted)}
    .sp-sec-h{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px}.sp-sec-h h2{margin:0;font-size:20px}
    .sp-link{font-weight:700;text-decoration:none;color:var(--primary,#ff4fa3)}
    .sp-kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:10px}
    .sp-kpis>div{padding:10px 12px;border-radius:14px;background:var(--surface);border:1px solid var(--border)}.sp-kpis b{display:block;font-size:20px;font-variant-numeric:tabular-nums}.sp-kpis small{color:var(--muted);font-size:12px}
    .sp-rows{display:grid;gap:6px}
    .sp-row{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:10px;padding:10px 12px;border-radius:14px;background:var(--surface);border:1px solid var(--border);color:var(--text);text-decoration:none}
    .sp-row:hover{border-color:var(--primary,#ff4fa3)}.sp-row-n{min-width:0}.sp-row-n b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .sp-row small{display:block;color:var(--muted);font-size:12px}.sp-row-v{text-align:right}.sp-row-v b{font-variant-numeric:tabular-nums}
    .sp-more{margin-top:10px}.sp-more>summary{cursor:pointer;padding:10px 14px;border-radius:12px;border:1px dashed var(--border);color:var(--text);font-weight:700}.sp-more[open]>summary{margin-bottom:10px}
    .sp-ref{display:inline-flex;align-items:center;gap:6px;border-radius:999px}.sp-ref.busy>span:first-child:not(.sp-ref-art){animation:sp-spin 1s linear infinite}
    .sp-ref-art{position:relative;display:inline-block;width:30px;height:22px}.sp-ref-art i,.sp-ref-art b{position:absolute;font-style:normal;font-weight:400;line-height:1}
    .sp-ref-art i{left:2px;bottom:0;font-size:18px}.sp-ref-art b{right:-2px;top:-4px;font-size:15px;transform-origin:80% 90%}
    .sp-ref:hover .sp-ref-art.slap b,.sp-ref.busy .sp-ref-art.slap b{animation:sp-slap .45s ease-in-out infinite}
    .sp-ref:hover .sp-ref-art.pat b,.sp-ref.busy .sp-ref-art.pat b{animation:sp-pat .7s ease-in-out infinite}
    .sp-ref:hover .sp-ref-art.wipe b,.sp-ref.busy .sp-ref-art.wipe b{animation:sp-wipe .5s ease-in-out infinite}
    @keyframes sp-spin{to{transform:rotate(360deg)}}
    @keyframes sp-slap{0%,100%{transform:rotate(-30deg) translate(4px,-4px)}50%{transform:rotate(10deg) translate(-3px,5px)}}
    @keyframes sp-pat{0%,100%{transform:translateY(-3px)}50%{transform:translateY(3px)}}
    @keyframes sp-wipe{0%,100%{transform:translate(-5px,6px) rotate(-12deg)}50%{transform:translate(3px,6px) rotate(12deg)}}
    @media (prefers-reduced-motion:reduce){.sp-ref-art b{animation:none!important}}`;
  // "Cập nhật chỉ số": a small scene that follows the running theme; under "Tối giản" (or the focus theme) a plain ↻
  const REFRESH_ART = { full: ["🍑", "👋", "slap"], calm: ["🙂", "🤚", "pat"], funny: ["🍑", "🧻", "wipe"] };
  function refreshBtn(id, label = "Cập nhật chỉ số") {
    const show = document.documentElement.dataset.show, a = REFRESH_ART[show];
    return `<button type="button" class="btn small sp-ref" id="${id}" title="${e(label)}">${icon("refresh", "ic")}<span>${e(label)}</span></button>`;
  }
  async function refreshStats(keys, btn) {
    btn?.classList.add("busy"); if (btn) btn.disabled = true;
    try {
      const errs = [];
      for (const k of keys) { if (!H.channels[k]?.has_logins) continue; const r = await R().fn("linkStats", { channel: k }).catch((err) => ({ errors: [err.message] })); if (r?.errors?.length) errs.push(`${H.channels[k].name}: ${r.errors[0]}`); }
      await loadChannels(); render();
      say(errs.length ? `Chưa cập nhật được: ${errs.join("; ")}` : "Đã cập nhật chỉ số.", !!errs.length);
    } finally { btn?.classList.remove("busy"); if (btn) btn.disabled = false; }
  }
  // the home page: YouTube and Facebook first, the queue, and each channel's views
  function simpleHome() {
    const cs = chans();
    const rows = cs.map(([k, c]) => ({ k, c, v: +c.youtube?.views || 0, d: +c.youtube?.d28?.views || 0, s: +c.youtube?.subs || 0, f: +c.fb?.followers || 0 })).sort((a, b) => b.d - a.d || b.v - a.v);   // the channel growing most first
    const sum = (x) => rows.reduce((n, r) => n + r[x], 0);
    $v().innerHTML = `<div id="dash-body" class="sp-home">${noCat()}
      ${GC.on ? '<div class="sp-theme" data-theme-strip></div>' : ""}
      <section class="sp-sec"><div class="sp-sec-h"><h2>Đang làm</h2><a class="sp-link" href="${href("queue")}">Tất cả ▸</a></div><div data-jobs="all"></div></section>
      <section class="sp-sec"><div class="sp-sec-h"><h2>Lượt xem</h2>${refreshBtn("sp-ref-all", "Cập nhật")}</div>
        <div class="sp-kpis"><div>${cn(sum("v"), "all:views")}<small>lượt xem${rows.some((r) => todayGain(r.c.youtube, "views") != null) ? ` · <span class="up-inline">+${nf(rows.reduce((n, r) => n + (todayGain(r.c.youtube, "views") || 0), 0))} hôm nay</span>` : ""}</small></div><div><b>${nf(sum("d"))}</b><small>28 ngày qua</small></div><div><b>${nf(sum("s"))}</b><small>người đăng ký</small></div></div>
        ${rows.length ? `<div class="sp-rows">${rows.map((r) => `<a class="sp-row" href="${href("c", r.k, "videos")}">${avatar(r.c, 34)}<span class="sp-row-n"><b>${e(r.c.name)}${ytExpBadge(r.c)}</b><small>${r.c.youtube?.title ? `${nf(r.s)} người đăng ký` : r.c.facebook ? `${nf(r.f)} theo dõi Facebook` : "chưa liên kết"}</small></span>
            <span class="sp-row-v"><b class="sp-up${r.d > 0 ? "" : " zero"}">${r.c.youtube?.d28 ? `+${nf(r.d)}` : "—"}</b><small>${r.c.youtube?.d28 ? "28 ngày" : r.c.youtube?.title ? "chưa có số" : ""}${todayGain(r.c.youtube, "views") ? ` · <span class="up-inline">+${nf(todayGain(r.c.youtube, "views"))} hôm nay</span>` : ""}</small></span></a>`).join("")}</div>`
          : emptyState("Chưa có kênh nào.", `<a class="btn primary" href="${href("new")}">✚ Tạo kênh</a>`, "noChannels")}</section></div>`;
    q("#sp-ref-all")?.addEventListener("click", (ev) => refreshStats(cs.map(([k]) => k), ev.currentTarget));
    themeNews();
    drawJobList(q("[data-jobs]"));
  }
  // YouTube or Facebook: the channels linked to it, and the ones that are not yet
  function simplePlatform(kind) {
    const yt = kind === "yt", cs = chans(), on = cs.filter(([, c]) => (yt ? c.youtube?.title : c.facebook)), off = cs.filter(([, c]) => !(yt ? c.youtube?.title : c.facebook));
    const card = ([k, c]) => `<a class="sp-chan" href="${href("c", k, "videos")}">${avatar(c, 44)}<span><b>${e(c.name)}${ytExpBadge(c)}</b><small>${yt
      ? `${e(c.youtube.title)} · ${nf(c.youtube.subs)} người đăng ký · ${nf(c.youtube.views)} lượt xem` : `${e(c.facebook)} · ${nf(c.fb?.followers)} người theo dõi`}</small></span></a>`;
    $v().innerHTML = `${noCat()}<section class="mg-sec">${secHead(yt ? SVC.yt : SVC.fb, yt ? "Kênh YouTube" : "Trang Facebook", yt ? "ユーチューブ" : "フェイスブック", `<a class="btn primary small" href="${href("new")}">✚ Kênh mới</a>`)}
        ${on.length ? `<div class="sp-chans">${on.map(card).join("")}</div>` : emptyState(yt ? `Chưa kênh nào liên kết YouTube.${off.length ? " Bấm Liên kết ở dưới." : ""}` : `Chưa kênh nào liên kết Trang Facebook.${off.length ? " Bấm Liên kết ở dưới." : ""}`, "", off.length ? "noLinked" : "noChannels")}</section>
      ${off.length ? `<section class="mg-sec">${secHead("+", "Chưa liên kết", "未接続")}<div class="sp-chans">${off.map(([k, c]) => `<div class="sp-chan">${avatar(c, 44)}<span style="flex:1"><b>${e(c.name)}</b><small>Chưa liên kết ${yt ? "YouTube" : "Facebook"}</small></span><button class="btn small primary" data-link="${yt ? "youtube" : "facebook"}" data-key="${e(k)}">Liên kết</button></div>`).join("")}</div></section>` : ""}`;
    $v().onclick = (ev) => { const b = ev.target.closest("[data-link]"); if (b) link(b.dataset.key, b.dataset.link); };
  }
  // one channel on one page: its numbers, make videos, its videos (folded), a few settings drawn as pictures (folded)
  const STYLES = [
    ["oil", "Tranh sơn dầu", "🎨", "linear-gradient(135deg,#3b2414,#b8862d 55%,#f1d48a)", "classical oil painting, rich warm palette, visible brushwork, dramatic light"],
    ["anime", "Anime", "🌸", "linear-gradient(135deg,#ff7eb3,#7a5cff 60%,#5ad1ff)", "anime illustration, clean line art, vibrant colors, soft cel shading"],
    ["water", "Màu nước", "💧", "linear-gradient(135deg,#bfe3f2,#f6d6e4 50%,#fff3c4)", "soft watercolor illustration, paper texture, gentle pastel colors"],
    ["film", "Điện ảnh, ảnh thật", "🎬", "linear-gradient(135deg,#0d1b2a,#415a77 55%,#e0a96d)", "cinematic photorealistic film still, natural lighting, shallow depth of field, 35mm"],
    ["comic", "Truyện tranh", "💥", "linear-gradient(135deg,#ffd23f,#ee4266 55%,#3bceac)", "comic book illustration, bold ink outlines, halftone shading, vivid colors"],
    ["retro", "Hoài cổ 8x 9x", "📻", "linear-gradient(135deg,#6b4f3a,#c9a27e 55%,#efe1c6)", "nostalgic 1990s illustration, warm faded colors, soft film grain"],
  ];
  // ---------------------------------------------------------------- settings that show what they choose
  // A channel's picture style, the tone of the whole video and where the words sit on its thumbnail were chosen from
  // bare lists and a text box: each now carries a small picture of the choice, drawn beside the field and following it.
  const LOOK_FX = { none: "none", cinematic: "contrast(1.18) saturate(.92) brightness(.94)", warm: "sepia(.28) saturate(1.2) hue-rotate(-8deg)", cool: "saturate(.95) hue-rotate(14deg) brightness(1.02) contrast(1.05)", vintage: "sepia(.55) contrast(.92) saturate(.85)", bw: "grayscale(1) contrast(1.1)" };
  function formPreviews(root) {
    if (!root) return;
    const sp = root.querySelector("#c-style_prompt");
    if (sp && !sp._prev) {
      sp._prev = true;
      const row = document.createElement("div"); row.className = "pv-styles"; row.setAttribute("role", "group"); row.setAttribute("aria-label", "Kiểu ảnh có sẵn");
      const paint = () => { const cur = STYLES.find((x) => x[4] === sp.value.trim())?.[0] || ""; row.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.pvStyle === cur))); };
      row.innerHTML = `<span class="pv-l">Chọn nhanh một kiểu (điền sẵn ô bên dưới, sửa thêm được):</span><div class="pv-row">${STYLES.map(([id, label, , bg]) => `<button type="button" class="pv-style" data-pv-style="${id}"><span class="pv-sw" style="background:${bg}"><img src="/static/art/style/${id}.webp" alt="" loading="lazy" onerror="this.remove()"></span><span data-raw>${label}</span></button>`).join("")}</div>`;
      row.onclick = (ev) => { const b = ev.target.closest("[data-pv-style]"); if (!b) return; sp.value = STYLES.find((x) => x[0] === b.dataset.pvStyle)[4]; sp.dispatchEvent(new Event("input", { bubbles: true })); sp.dispatchEvent(new Event("change", { bubbles: true })); paint(); };
      (sp.previousElementSibling || sp).after(row); sp.addEventListener("input", paint); paint();
    }
    const tl = root.querySelector("#c-thumb_layout");
    if (tl && !tl._prev) {
      tl._prev = true;
      const box = document.createElement("div"); box.className = "pv-thumb";
      const paint = () => { const v = tl.value || "auto"; box.dataset.pos = v; box.innerHTML = `<div class="pv-tb"><i class="pv-face"></i><b class="pv-words"><u></u><u></u><u class="hot"></u></b></div><small class="muted">${{ auto: "AI tự chọn chỗ đặt chữ theo từng ảnh (ví dụ minh hoạ)", left: "Chữ luôn nằm bên trái, hình bên phải", right: "Chữ luôn nằm bên phải, hình bên trái", bottom: "Chữ luôn nằm ở dưới, hình phía trên" }[v] || ""}</small>`; };
      tl.after(box); tl.addEventListener("change", paint); paint();
    }
    const lk = root.querySelector("#c-look");
    if (lk && !lk._prev) {
      lk._prev = true;
      const box = document.createElement("div"); box.className = "pv-look";
      box.innerHTML = Object.keys(LOOK_FX).map((k) => `<button type="button" data-pv-look="${k}" title="${e([...lk.options].find((o) => o.value === k)?.textContent || k)}"><span style="filter:${LOOK_FX[k]}"><img src="/static/art/style/film.webp" alt="" loading="lazy" onerror="this.remove()"></span><small data-raw>${e(([...lk.options].find((o) => o.value === k)?.textContent || k).split(" (")[0])}</small></button>`).join("");
      const paint = () => box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.pvLook === (lk.value || "none"))));
      box.onclick = (ev) => { const b = ev.target.closest("[data-pv-look]"); if (!b) return; lk.value = b.dataset.pvLook; lk.dispatchEvent(new Event("change", { bubbles: true })); paint(); };
      lk.after(box); lk.addEventListener("change", paint); paint();
    }
  }
  const DAYS = [["2", "T2"], ["3", "T3"], ["4", "T4"], ["5", "T5"], ["6", "T6"], ["7", "T7"], ["CN", "CN"]];
  const SP_CSS = `.sp-one .sp-chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.sp-one .sp-chips>span{padding:6px 12px;border-radius:999px;background:var(--surface-2,rgba(255,255,255,.06));font-size:13px}.sp-one .sp-chips>span b{margin-right:4px}.sp-one .sp-chips{align-items:center}
    .sp-fold{margin-top:14px}.sp-fold>summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;align-items:center;gap:2px 10px;font-weight:800;font-size:18px;padding:4px 0}.sp-fold>summary small{flex-basis:100%;padding-left:22px;font-size:13px}.sp-dot{display:inline-block;width:30px;height:30px;border-radius:50%;object-fit:cover;object-position:50% 12%;border:2px solid var(--primary,#ff4fa3);background:linear-gradient(135deg,var(--primary,#ff4fa3),#7a5cff);flex:0 0 auto}.sp-fold>summary::-webkit-details-marker{display:none}
    .sp-fold>summary::before{content:"▸";transition:transform .15s;color:var(--primary,#ff4fa3)}.sp-fold[open]>summary::before{transform:rotate(90deg)}.sp-fold>summary small{font-weight:400;color:var(--muted)}
    .sp-pick{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:10px;margin:8px 0 4px}
    .sp-opt{position:relative;display:grid;gap:6px;justify-items:center;padding:10px;border-radius:14px;border:2px solid var(--border);background:var(--surface);color:var(--text);cursor:pointer;font:inherit;text-align:center}
    .sp-opt[aria-pressed=true]{border-color:var(--primary,#ff4fa3);box-shadow:0 0 0 3px rgba(255,79,163,.25)}.sp-opt[aria-pressed=true]::after{content:"✓";position:absolute;top:6px;right:8px;color:var(--primary,#ff4fa3);font-weight:900}
    .sp-sw{width:100%;aspect-ratio:16/10;border-radius:10px;display:grid;place-items:center;font-size:30px;box-shadow:inset 0 0 0 1px rgba(255,255,255,.12)}
    .sp-shape{display:grid;place-items:center;border-radius:8px;background:linear-gradient(135deg,#7a5cff,#ff4fa3);color:#fff;font-size:18px}
    .sp-days{display:flex;gap:6px;flex-wrap:wrap}.sp-days button{min-width:44px;padding:8px 10px;border-radius:10px;border:2px solid var(--border);background:var(--surface);color:var(--text);cursor:pointer;font:inherit}.sp-days button{border-style:dashed;opacity:.55;text-decoration:line-through}.sp-days button[aria-pressed=true]{background:var(--primary,#ff4fa3);border-style:solid;border-color:transparent;color:#fff;font-weight:700;opacity:1;text-decoration:none}.sp-days button[aria-pressed=true]::before{content:"✓ "}.sp-dsum{margin-top:8px;font-size:13px;color:var(--muted)}.sp-dsum b{color:var(--text)}
    .sp-set label.sp-l{display:block;font-weight:700;margin:16px 0 6px}
    .sp-ypp{margin-top:12px;padding:10px 12px;border-radius:12px;border:1px dashed var(--border);display:grid;gap:8px}.sp-ypp-h{font-weight:800;font-size:14px}.sp-ypp .ok{color:#16a34a}
    .sp-ypp-row{display:grid;grid-template-columns:minmax(150px,auto) 1fr auto;gap:10px;align-items:center;font-size:13px}.sp-ypp-row small{color:var(--muted);white-space:nowrap}
    .sp-ypp-bar{height:8px;border-radius:99px;background:var(--surface-2,rgba(127,127,127,.18));overflow:hidden}.sp-ypp-bar i{display:block;height:100%;border-radius:inherit;background:linear-gradient(90deg,#ff4fa3,#7a5cff)}
    @media (max-width:520px){.sp-ypp-row{grid-template-columns:1fr auto}.sp-ypp-row .sp-ypp-bar{grid-column:1/-1;grid-row:2}}
    .sp-line{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.sp-line>*{flex:0 0 auto;width:auto}.sp-line input[type=number]{width:84px}.sp-line input[type=time]{width:130px}`;
  // a small round face of the theme's character, as the icon of an AI's part of the page (a plain dot under "Tối giản")
  const museDot = () => {
    try { const m = document.documentElement.dataset.show !== "none" && window.VFWaifu?.current?.(); if (m) return `<img class="sp-dot" src="${e(window.VFWaifu.srcOf(m))}" alt="" aria-hidden="true">`; } catch {}
    return '<span class="sp-dot" aria-hidden="true"></span>';
  };
  // iPhone and iPad play sound only from a tap: a voice fetched first and played after the wait is refused ("not
  // allowed by the user agent"). So the player is started INSIDE the tap on a silent sound, and the voice that comes
  // back later plays on that same, already allowed player.
  const SILENT = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=";
  const hearPlayer = () => {
    if (!H.hear) H.hear = new Audio();
    const a = H.hear;
    a.pause(); a.src = SILENT; a.play().catch(() => {});
    return a;
  };
  function simpleChannel(key, part = "") {
    const c = H.channels[key], cfg = cfgOf(c), yt = c.youtube || {}, type = cfg.content_type, cat = H.cat || {};
    const js = jobsOf(key).map(([, j]) => j), act = js.filter((j) => GROUPS.active.includes(j.status)).length, aired = js.filter((j) => GROUPS.done.includes(j.status)).length;
    const style = STYLES.find((x) => x[4] === String(cfg.style_prompt || "").trim())?.[0] || (cfg.style_prompt ? "own" : "");
    const days = new Set(String(cfg.publish_days || "").toUpperCase().split(/[,\s;/]+/).map((d) => d.replace(/^T/, "").replace(/^[18]$/, "CN")).filter(Boolean));
    const L = cat.languages?.[cfg.language] || { engines: [], default_engine: "" }, eng = cfg.tts_engine || L.default_engine;
    const engines = [...L.engines.filter((k) => cat.engines?.[k]).map((k) => [k, cat.engines[k].label]), ...(cat.api_providers?.voice || []).map((p) => [p.id, `${p.label} (API)`])];
    $v().innerHTML = `<style>${SP_CSS}</style>${noCat()}<div class="sp-one">
      <div class="card"><div class="muted" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">${yt.title ? `${SVC.yt} ${e(yt.title)}` : `<button class="btn small primary" data-link="youtube" data-key="${e(key)}">Liên kết YouTube</button>`}${c.facebook ? ` · ${SVC.fb} ${e(c.facebook)}` : ""}</div>
        ${c.has_logins ? `<div style="margin:10px 0 2px">${refreshBtn("sp-ref")}</div>` : ""}
        <div class="sp-tiles">${yt.title ? `<div class="sp-tile">${cn(yt.subs, `${key}:subs`)}<small>đăng ký</small></div><div class="sp-tile">${cn(yt.views, `${key}:views`)}<small>lượt xem</small></div>${yt.d28 ? `<div class="sp-tile">${cn(yt.d28.views, `${key}:d28`)}<small>28 ngày</small></div>` : ""}${todayGain(yt, "views") != null ? `<div class="sp-tile up">${cn(todayGain(yt, "views"), `${key}:today:${new Date(now() + 7 * 3600000).toISOString().slice(0, 10)}`, "+")}<small>hôm nay</small></div>` : ""}` : ""}<div class="sp-tile"><b id="sp-n-act">${act}</b><small>đang làm</small></div><div class="sp-tile"><b id="sp-n-air">${aired}</b><small>đã đăng</small></div></div>${ytLongNote(c)}${yppBox(c)}</div>
      <div class="card sp-make"><div class="sp-line"><b style="font-size:18px">Tạo</b><input id="sp-n" type="number" min="1" max="20" value="1" aria-label="Số video"><b style="font-size:18px">video</b><button class="btn primary" id="sp-go">Tạo</button>
          ${type === "vietsub" ? "" : '<button type="button" class="btn small" id="sp-own">Tự nhập chủ đề</button>'}</div>
        <div id="sp-ownbox" hidden><textarea id="sp-topics" rows="3" placeholder="Mỗi dòng một video" style="margin-top:10px"></textarea><button class="btn" id="sp-go2" style="margin-top:8px">Tạo theo chủ đề</button></div></div>
      ${yt.title && c.has_logins ? `<div class="card"><details class="sp-fold ch-fold" id="ch-fold"><summary>${museDot()}Biểu đồ <small>lượt xem từng ngày, video và Shorts, nguồn, quốc gia</small></summary><div class="ch-box" id="ch-chan" style="margin-top:10px"></div></details></div>` : ""}
      <div class="card" id="sp-shorts" hidden><div class="sp-sec-h" style="margin:0 0 10px"><h2 style="margin:0;font-size:1.05rem"><span class="vsec-tag"><b lang="ja">ショート</b>Shorts</span> <small id="sp-shn" class="muted"></small></h2></div><div id="sp-upl"></div><div class="shcards" id="sp-shbox"></div></div>
      <div class="card"><details class="sp-fold" id="sp-vids"><summary>Video của kênh <small id="sp-vsum">${act} đang làm · ${aired} đã đăng · ${js.length} tất cả</small></summary><div data-jobs="channel" data-key="${e(key)}" style="margin-top:10px"></div></details></div>
      <div class="card" id="sp-cmts" hidden><div class="sp-sec-h" style="margin:0 0 12px;display:flex;align-items:center;gap:10px;flex-wrap:nowrap"><h2 style="margin:0;font-size:1.05rem;min-width:0"><span class="vsec-tag"><b lang="ja">コメント</b>Bình luận</span> <small id="sp-cmn" class="muted"></small></h2><button class="btn small icon-only" id="sp-cmre" style="margin-left:auto" title="Đọc lại bình luận" aria-label="Đọc lại bình luận">${icon("refresh")}</button></div><div class="cmlist" id="sp-cmbox"></div></div>
      <div class="card"><details class="sp-fold sp-set" id="sp-set"><summary>Cài đặt <small>giọng, chủ đề, dạng video, kiểu ảnh, lịch đăng</small></summary>
        <label class="sp-l" for="sp-voice"><img class="sp-ic" src="/static/art/sticker/voice.webp" alt="">Giọng đọc</label>
        <div class="row" style="gap:8px;flex-wrap:wrap">${engines.length > 1 ? `<select id="sp-eng" style="max-width:220px">${engines.map(([k, t]) => `<option value="${e(k)}" ${k === eng ? "selected" : ""}>${e(t)}</option>`).join("")}</select>` : `<input type="hidden" id="sp-eng" value="${e(eng)}">`}
          <select id="sp-voice" style="flex:1;min-width:180px"><option value="${e(cfg.tts_voice || "")}">${e(cfg.tts_voice || "Giọng mặc định")}</option></select><button type="button" class="btn small" id="sp-hear">▶ Nghe thử</button></div>
        <label class="sp-l" for="sp-niche"><img class="sp-ic" src="/static/art/sticker/topic.webp" alt="">Kênh nói về gì</label><textarea id="sp-niche" rows="2" placeholder="Vd: Truyện tuổi thơ làng quê Việt thập niên 8x 9x">${e(cfg.niche || "")}</textarea>
        <label class="sp-l"><img class="sp-ic" src="/static/art/sticker/format.webp" alt="">Dạng video</label><div class="sp-pick" role="group" aria-label="Dạng video" style="grid-template-columns:repeat(2,minmax(0,170px))">
          <button type="button" class="sp-opt" data-fmt="long" aria-pressed="${cfg.format !== "short"}"><span class="sp-shape" style="width:96px;height:54px">▶</span>Video dài 16:9</button>
          <button type="button" class="sp-opt" data-fmt="short" aria-pressed="${cfg.format === "short"}"><span class="sp-shape" style="width:34px;height:60px">▶</span>Short dọc 9:16</button></div>
        <div class="sp-line"><span>Dài</span><input id="sp-dur" type="number" style="width:90px" value="${e(cfg.format === "short" ? cfg.duration_sec : cfg.duration_min)}"><span id="sp-unit">${cfg.format === "short" ? "giây" : "phút"}</span></div>
        <label class="sp-l"><img class="sp-ic" src="/static/art/sticker/style.webp" alt="">Kiểu ảnh</label><div class="sp-pick" role="group" aria-label="Kiểu ảnh">${STYLES.map(([id, label, ic, bg]) => `<button type="button" class="sp-opt" data-style="${id}" aria-pressed="${style === id}"><span class="sp-sw" style="background:${bg}"><img src="/static/art/style/${id}.webp" alt="" loading="lazy" onerror="this.remove()"></span>${label}</button>`).join("")}
          ${style === "own" ? `<button type="button" class="sp-opt" data-style="own" aria-pressed="true" title="${e(cfg.style_prompt)}"><span class="sp-sw" style="background:linear-gradient(135deg,#222,#555)">✨</span>Kiểu riêng của kênh</button>` : ""}</div>
        <label class="sp-l"><img class="sp-ic" src="/static/art/sticker/days.webp" alt="">Cách đăng</label><div class="sp-pick" role="group" aria-label="Cách đăng" style="grid-template-columns:repeat(2,minmax(0,1fr))">
          <button type="button" class="sp-opt sp-pub" data-pub="ai" aria-pressed="${directed(cfg).director === "ai"}"><b>Tự đăng theo lịch</b><small class="muted">AI làm và đăng, không hỏi</small></button>
          <button type="button" class="sp-opt sp-pub" data-pub="human" aria-pressed="${directed(cfg).director === "human"}"><b>Đăng thủ công</b><small class="muted">mỗi video chờ bạn duyệt rồi mới đăng</small></button></div>
        <div id="sp-sched" ${directed(cfg).director === "human" ? "hidden" : ""}>
        <label class="sp-l"><img class="sp-ic" src="/static/art/sticker/days.webp" alt="">Ngày đăng</label><div class="sp-days" role="group" aria-label="Ngày đăng">${DAYS.map(([v, l]) => `<button type="button" data-day="${v}" aria-pressed="${days.size === 0 || days.has(v)}">${l}</button>`).join("")}</div>
        <div class="sp-line" style="margin-top:8px"><label for="sp-time" style="margin:0">Giờ đăng</label><input id="sp-time" type="time" value="${e(cfg.publish_time || "19:00")}" style="width:130px"></div>
        <div class="sp-dsum" id="sp-dsum" role="status"></div></div>
        <div class="sp-line" style="margin-top:18px"><button class="btn primary" id="sp-save">Lưu cài đặt</button><a class="btn small" href="#" id="sp-full">Mọi thiết lập</a></div></details></div>
      <div class="card sp-advc"><div class="sp-advr"><span>${museDot()}<b>AI tư vấn kênh</b><small class="muted">điểm tiềm năng, lộ trình, mô tả, ảnh đại diện, ảnh bìa</small></span>${adviceBtn(key, "btn primary small")}</div></div></div>`;
    // a tab shows its own card (the rest stays in the page, hidden, so every handler below finds its element)
    if (part) {
      const mine = { comments: "#sp-cmts", settings: "#sp-set" }[part];
      $v().querySelectorAll(".sp-one > .card").forEach((x) => { x.hidden = !(x.matches(mine) || x.querySelector(mine)); });
      q("#sp-shorts")?.remove();   // the Shorts are the Video tab's (their row fills itself in wherever it is)
      if (part === "settings") { const d = q("#sp-set"); d.open = true; d.querySelector("summary").hidden = true; }
      if (part === "comments" && !(c.has_logins && yt.title)) { const card = q("#sp-cmts"); card.hidden = false; q("#sp-cmbox").innerHTML = '<div class="muted">Liên kết YouTube để đọc và trả lời bình luận ở đây.</div>'; }
    }
    // making videos
    const add = (x) => R().rest("POST", "hub/jobs", { channel: key, q: key, notes: "", status: "queued", by: "portal", kind: "video", topic: "", created: now(), updated: now(), ...x }).then((r) => { qbump(); return r; });
    const done = (n) => { const can = runners(key); say(!can.length ? `Đã đưa ${n} video vào hàng đợi, nhưng chưa có máy nào làm được kênh này.` : !can.some(live) ? `Đã đưa ${n} video vào hàng đợi. Máy đang tắt: bật máy để bắt đầu.` : `Đã đưa ${n} video vào hàng đợi.`, !can.length); };
    q("#sp-go").onclick = () => run(async () => { const n = Math.max(1, Math.min(20, +q("#sp-n").value || 1)); for (let i = 0; i < n; i++) await (type === "vietsub" ? add({ kind: "crawl", count: 1, topic: "Quét nguồn lấy video mới" }) : add({})); q("#sp-n").value = 1; done(n); });
    q("#sp-ref")?.addEventListener("click", (ev) => refreshStats([key], ev.currentTarget));
    { const fold = !part && q("#ch-fold"); if (fold) { try { fold.open = sessionStorage.getItem("vf-ch-fold") === "1"; } catch {} if (fold.open) chartInto(q("#ch-chan"), key, ""); fold.addEventListener("toggle", () => { try { sessionStorage.setItem("vf-ch-fold", fold.open ? "1" : "0"); } catch {} if (fold.open) chartInto(q("#ch-chan"), key, ""); }); } }
    q("#sp-own")?.addEventListener("click", () => { const b = q("#sp-ownbox"); b.hidden = !b.hidden; if (!b.hidden) q("#sp-topics").focus(); });
    q("#sp-go2")?.addEventListener("click", () => run(async () => { const ts = q("#sp-topics").value.split("\n").map((t) => t.trim()).filter(Boolean); if (!ts.length) throw new Error("Gõ ít nhất một chủ đề, mỗi dòng một video."); for (const t of ts) await add({ topic: t }); q("#sp-topics").value = ""; done(ts.length); }));
    // the folds stay as they were left
    const ytNums = async () => {
      if (!c.has_logins || !yt.title) return;
      H.vstats ||= {}; H.vstatsAt ||= {};
      if (now() - (H.vstatsAt[key] || 0) < 600000) return;
      H.vstatsAt[key] = now();
      try { for (const v of (await R().fn("linkVideos", { channel: key })).videos || []) H.vstats[v.id] = { views: v.views, likes: v.likes, comments: v.comments, shares: v.shares }; (H.vup ||= {})[v.id] = { at: Date.parse(v.at) || 0, ch: key, short: /^PT(?:[0-5]?\d)S$|^PT1M$/.test(v.duration || "") }; (H.vstatsGot ||= {})[key] = now(); } catch { H.vstatsAt[key] = 0; return; }
      const box = q("[data-jobs]"); if (box) { box._html = ""; drawJobList(box); }
    };
    // the newest comments under the channel's videos and Shorts, read from YouTube (kept ten minutes)
    const ytCmts = async (again) => {
      const card = q("#sp-cmts"), box = q("#sp-cmbox");
      if (!card || !box || !c.has_logins || !yt.title) return;
      H.cmts ||= {};
      let got = H.cmts[key];
      if (again || !got || now() - got.at > 600000) {
        card.hidden = false; if (!got) box.innerHTML = '<div class="muted">Đang đọc bình luận…</div>';
        try { const r = await R().fn("linkComments", { channel: key }); got = H.cmts[key] = { at: now(), list: r.comments || [], titles: r.titles || {} }; }
        catch (err) { if (!got) box.innerHTML = `<div class="muted">Chưa đọc được bình luận: ${e(err.message || "")}</div>`; return; }
      }
      if (!q("#sp-cmbox")) return;
      const of = (id) => jobsOf(key).map(([, j]) => j).find((j) => j.youtube_id === id || j.teaser === id);
      card.hidden = false; q("#sp-cmn").textContent = got.list.length ? String(got.list.length) : "";
      const face = (m) => (m.avatar ? `<img class="cm-ava" src="${e(m.avatar)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '<span class="cm-ava"></span>');
      const head = (m) => `<div class="cm-h"><b>${e(m.author)}</b>${m.own ? '<span class="cm-own">kênh</span>' : ""}<span class="cm-when">${e(ago(Date.parse(m.at)))}</span></div>`;
      // by video, as YouTube Studio lays them out: the video (its picture and name), then the threads under it, each
      // with its replies; the video with the newest word comes first
      const groups = new Map();
      for (const m of got.list) { if (!groups.has(m.video)) groups.set(m.video, []); groups.get(m.video).push(m); }
      const thread = (m) => { const more = Math.max(0, (m.replies || 0) - (m.thread || []).length);
        return `<article class="cm">${face(m)}<div class="cm-b">${head(m)}<div class="cm-t">${e(m.text)}</div>
          ${(m.thread || []).length ? `<div class="cm-thread">${more ? `<div class="cm-more">… ${more} trả lời trước đó</div>` : ""}${m.thread.map((x) => `<div class="cm cm-re">${face(x)}<div class="cm-b">${head(x)}<div class="cm-t">${e(x.text)}</div></div></div>`).join("")}</div>` : ""}
          <div class="cm-f">${m.likes ? `<span class="cm-n">${icon("like", "ic")}${nf(m.likes)}</span>` : ""}<button type="button" class="cm-vid cm-rep" data-rep="${e(m.id)}" data-who="${e(m.thread?.length ? m.thread[m.thread.length - 1].author : m.author)}">${icon("comment", "ic")}<span>Trả lời</span></button><a class="cm-vid" href="https://www.youtube.com/watch?v=${e(m.video)}&lc=${e(m.id)}" target="_blank" rel="noopener" title="Mở trên YouTube">${icon("play", "ic")}<span>YouTube</span></a></div><div class="cm-box" data-box="${e(m.id)}" hidden></div></div></article>`; };
      box.innerHTML = got.list.length ? [...groups].map(([vid, list]) => { const j = of(vid), short = j && j.teaser === vid, name = got.titles?.[vid] || (j ? jobName(j) : "Video trên YouTube"), n = list.reduce((a, m) => a + 1 + (m.replies || 0), 0);
        return `<section class="cm-g"><a class="cm-gh" href="https://www.youtube.com/watch?v=${e(vid)}" target="_blank" rel="noopener"><span class="cm-gp${short ? " up" : ""}"><img src="https://i.ytimg.com/vi/${e(vid)}/mqdefault.jpg" alt="" loading="lazy" onerror="this.style.visibility='hidden'"></span><span class="cm-gt"><b data-raw>${e(name)}</b><small>${short ? "Shorts · " : ""}${n} bình luận</small></span></a>${list.map(thread).join("")}</section>`; }).join("")
        : '<div class="muted">Chưa có bình luận nào.</div>';
    };
    // answering right here, as the channel: a box under the thread, sent through the server's YouTube login
    q("#sp-cmbox")?.addEventListener("click", (ev) => {
      const open = ev.target.closest("[data-rep]"), send = ev.target.closest("[data-rep-send]"), shut = ev.target.closest("[data-rep-x]");
      if (open) {
        const box = q(`[data-box="${CSS.escape(open.dataset.rep)}"]`); if (!box) return;
        if (!box.hidden) { box.hidden = true; return; }
        const who = open.dataset.who || "";
        box.innerHTML = `<textarea rows="2" maxlength="1500" placeholder="Trả lời với tư cách kênh…">${who && who.startsWith("@") ? e(who) + " " : ""}</textarea><div class="cm-box-a"><button type="button" class="btn small" data-rep-ai="${e(open.dataset.rep)}">${icon("bulb", "ic")} AI viết</button><span style="flex:1"></span><button type="button" class="btn small" data-rep-x>Thôi</button><button type="button" class="btn small primary" data-rep-send="${e(open.dataset.rep)}">Gửi</button></div>`;
        box.hidden = false; const t = box.querySelector("textarea"); t.focus(); t.setSelectionRange(t.value.length, t.value.length);
        return;
      }
      if (shut) { const box = shut.closest(".cm-box"); box.hidden = true; box.innerHTML = ""; return; }
      const ai = ev.target.closest("[data-rep-ai]");
      if (ai) {
        const m = (H.cmts[key]?.list || []).find((x) => x.id === ai.dataset.repAi); if (!m) return;
        const w = machines().find((id) => live(id) && (H.workers[id]?.info?.roles || []).includes("ai"));
        if (!w) return say("Cần một máy có AI đang bật để viết câu trả lời.", true);
        const last = m.thread?.length ? m.thread[m.thread.length - 1] : m, said = [m, ...(m.thread || []).slice(0, -1)].map((x) => `${x.author}: ${x.text}`).join(" | ");
        const box = ai.closest(".cm-box"), t = box.querySelector("textarea");
        run(async () => { ai.disabled = true; ai.classList.add("busy");
          try { const r = await R().ask(w, "/api/comments/draft", "POST", { channel: key, video: m.video, title: H.cmts[key]?.titles?.[m.video] || "", author: last.author, text: last.text, context: m.thread?.length ? said : "" }, 120000);
            if (r.skip && !r.reply) throw new Error(`AI khuyên không trả lời: ${r.why || ""}`);
            t.value = (last.author && last.author.startsWith("@") && last !== m && !r.reply.startsWith("@") ? `${last.author} ` : "") + r.reply; t.focus(); }
          catch (err) { throw new Error(/404|Not Found/i.test(err.message || "") ? "Máy chưa có bản mới để AI viết trả lời (cần build)." : err.message); }
          finally { ai.disabled = false; ai.classList.remove("busy"); } }, "AI đã viết, sửa nếu cần rồi bấm Gửi.");
        return;
      }
      if (send) {
        const box = send.closest(".cm-box"), text = box.querySelector("textarea").value.trim();
        if (!text) return say("Câu trả lời đang trống.", true);
        run(async () => { send.disabled = true; try { await R().fn("linkReply", { channel: key, parent: send.dataset.repSend, text }); box.hidden = true; box.innerHTML = ""; await ytCmts(true); } finally { send.disabled = false; } }, "Đã gửi trả lời lên YouTube.");
      }
    });
    q("#sp-cmre")?.addEventListener("click", (ev) => run(async () => { ev.target.disabled = true; try { await ytCmts(true); } finally { ev.target.disabled = false; } }));
    if (!part || part === "comments") ytCmts();
    for (const id of ["sp-vids", "sp-set"]) { const d = q("#" + id); if (part === "settings" && id === "sp-set") continue; try { d.open = sessionStorage.getItem(`vf-${id}`) === "1"; } catch {} d.addEventListener("toggle", () => { try { sessionStorage.setItem(`vf-${id}`, d.open ? "1" : "0"); } catch {} if (id === "sp-vids" && d.open) { drawJobList(q("[data-jobs]")); ytNums(); } if (id === "sp-set" && d.open) voices(); if (id === "sp-adv" && d.open && !q("#adv").childElementCount) advisorBox(key); }); }
    // settings drawn as choices
    let fmt = cfg.format === "short" ? "short" : "long", sty = style;
    $v().onclick = (ev) => {
      const t = ev.target.closest("[data-fmt],[data-style],[data-day],[data-pub],[data-link],#sp-full");
      if (!t) return;
      if (t.dataset.link) return link(t.dataset.key, t.dataset.link);
      if (t.id === "sp-full") { ev.preventDefault(); return go("c", key, "form"); }
      if (t.dataset.fmt) { fmt = t.dataset.fmt; qa("[data-fmt]").forEach((b) => b.setAttribute("aria-pressed", b === t)); q("#sp-unit").textContent = fmt === "short" ? "giây" : "phút"; q("#sp-dur").value = fmt === "short" ? cfg.duration_sec || 50 : cfg.duration_min || 8; }
      if (t.dataset.style) { sty = t.dataset.style; qa("[data-style]").forEach((b) => b.setAttribute("aria-pressed", b === t)); }
      if (t.dataset.day) { t.setAttribute("aria-pressed", t.getAttribute("aria-pressed") !== "true"); daySum(); }
      if (t.dataset.pub) { qa("[data-pub]").forEach((b) => b.setAttribute("aria-pressed", String(b === t))); q("#sp-sched").hidden = t.dataset.pub === "human"; }
    };
    // the days and the hour said in words, so which days are on is never a guess
    const daySum = () => {
      const on = qa("[data-day]").filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.textContent.replace(/^✓\s*/, ""));
      const at = q("#sp-time").value || "19:00";
      q("#sp-dsum").innerHTML = !on.length ? "Chọn ít nhất một ngày đăng." : on.length === 7 ? `Đăng <b>mỗi ngày</b> lúc <b>${e(at)}</b>.` : `Đăng <b>${e(on.join(", "))}</b> lúc <b>${e(at)}</b>.`;
    };
    daySum(); q("#sp-time").addEventListener("input", daySum);
    const vprov = (id) => (cat.api_providers?.voice || []).find((p) => p.id === id);
    const voices = async () => {
      const en = q("#sp-eng").value, sel = q("#sp-voice"), keep = sel.value, p = vprov(en);
      let list = p ? (p.voices || [p.voice]).filter(Boolean).map((v) => ({ id: v.id ?? v, name: v.name ?? v })) : null;
      if (!list && en === "voxcpm") list = await MV.list().catch(() => null);
      if (!list) { const w = machines().find((id) => live(id) && H.workers[id]?.caps?.voices?.[en]); if (w) try { list = (await R().ask(w, `/api/voices?engine=${encodeURIComponent(en)}`, "GET", undefined, 30000)).voices || []; } catch { list = null; } }
      if (!list?.length) return;
      sel.innerHTML = `<option value="">Giọng mặc định</option>` + list.map((v) => `<option value="${e(v.id)}" ${v.id === keep ? "selected" : ""}>${e(v.name || v.id)}</option>`).join("");
    };
    q("#sp-eng").onchange = () => { q("#sp-voice").innerHTML = '<option value="">Giọng mặc định</option>'; voices(); };
    const conf = () => {
      const picked = qa("[data-day]").filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.day), dur = Math.max(1, +q("#sp-dur").value || 0);
      return { ...cfg, tts_engine: q("#sp-eng").value, tts_voice: q("#sp-voice").value, niche: q("#sp-niche").value.trim(), format: fmt, ...(fmt === "short" ? { duration_sec: Math.min(180, Math.max(15, dur)) } : { duration_min: Math.min(30, dur) }),
        style_prompt: sty === "own" ? cfg.style_prompt : STYLES.find((x) => x[0] === sty)?.[4] ?? cfg.style_prompt, publish_days: picked.length === DAYS.length ? "" : picked.join(","), publish_time: q("#sp-time").value,
        ...directed({ ...cfg, director: q("[data-pub][aria-pressed=true]")?.dataset.pub || directed(cfg).director }) };
    };
    q("#sp-hear").onclick = () => run(async () => {
      const player = hearPlayer();   // first, while the tap is still going on
      const en = q("#sp-eng").value, btn = q("#sp-hear"), wid = machines().find((id) => live(id) && (vprov(en) || H.workers[id]?.caps?.voices?.[en]));
      if (!wid) throw new Error("Cần một máy đang bật có giọng này để nghe thử.");
      btn.disabled = true; btn.textContent = "Đang đọc…";
      try { const r = await R().ask(wid, "/api/voices/preview", "POST", { config: conf(), b64: true }, 120000); player.pause(); player.src = r.audio; await player.play(); }
      finally { btn.disabled = false; btn.textContent = "▶ Nghe thử"; }
    }, "");
    q("#sp-save").onclick = () => run(async () => {
      const x = conf();
      if (!x.niche) throw new Error("Viết một câu kênh nói về gì.");
      if (x.director === "ai" && !x.publish_days && qa("[data-day]").every((b) => b.getAttribute("aria-pressed") !== "true")) throw new Error("Chọn ít nhất một ngày đăng.");
      await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify(x), at: now(), from: "portal" });
      await bump(); await loadChannels();
    }, "Đã lưu. Video làm từ giờ theo cài đặt mới.");
    if (part) { /* a tab: the list is the Video tab's */ }
    else if (q("#sp-vids").open) { drawJobList(q("[data-jobs]")); ytNums(); }
    else if (jobsOf(key).some(([, j]) => j.teaser)) ytNums();   // the Shorts card shows its numbers without the list open
    if (q("#sp-set").open) voices();

  }
  // the machines: on or off, what they are doing, and how much of the computer they use
  function simpleMachines() {
    const ids = machines();
    $v().innerHTML = `<section class="mg-sec">${secHead("01", "Máy làm video", "マシン")}${ids.length ? `<div class="sp-chans">${ids.map((id) => {
      const w = H.workers[id] || {}, info = w.info || {}, on = live(id), doing = info.doing;
      return `<div class="sp-mach"><div class="sp-mach-h"><b>${e(wname(id))}</b><span class="badge ${on ? (doing || info.helping ? "run" : "ok") : ""}">${on ? (doing ? "Đang làm video" : info.helping ? "Đang vẽ giúp" : "Rảnh") : "Tắt"}</span></div>
        ${on && doing ? `<small class="worker-next">Đang làm: <b>${e(stateOf(id)[0].replace(/^Đang làm: /, ""))}</b></small>` : on && info.helping ? `<small class="worker-next">${e(helpLabel(info.helping))}</small>` : ""}
        ${on ? nextSlot(id) : ""}
        ${on ? miniLoad(info.m) : `<span class="muted">${info.at ? `Tắt từ ${ago(info.at)}` : "Chưa từng kết nối"}</span>`}</div>`;
    }).join("")}</div>` : emptyState("Chưa có máy nào làm video.", "", "noMachines")}</section>`;
  }
  // ---------------------------------------------------------------- routes: #/hub, #/hub/queue, #/hub/machines, #/hub/m/<id>,
  // #/hub/c/<key>/<overview|videos|settings|machines>, #/hub/new, #/hub/import, #/hub/keys, #/hub/admins
  function parse() {
    // after "?": the video list's filter (f=review…), so going back or reloading keeps it
    const [path, query = ""] = location.hash.replace(/^#\/?/, "").split("?");
    const safe = (s) => { try { return decodeURIComponent(s); } catch { return s; } };
    const p = path.split("/").map(safe), f0 = new URLSearchParams(query).get("f") || "", f = GROUPS[f0] || ["hidden", "all"].includes(f0) ? f0 : "";
    if (p[0] !== "hub") return { page: "dash" };
    if (p[1] === "c" && p[2]) return { page: "channel", key: p[2], tab: chanTab(["overview", "videos", "staff", "factory", "settings", "machines", "stats", "comments", "form"].includes(p[3]) ? p[3] : "videos"), f };
    if (p[1] === "m" && p[2]) return { page: "machine", id: p[2], tab: p[3] === "advanced" ? "adv" : "status" };
    if (!p[1]) return { page: "dash" };
    // an address that is no page says so (it used to show the home page as if nothing was wrong)
    return { page: ["queue", "machines", "new", "import", "keys", "admins", "games", "opening", "yt", "fb", "voices"].includes(p[1]) && !p[2] ? p[1] : "notfound", f };
  }
  const href = (...parts) => "#/" + ["hub", ...parts].map(encodeURIComponent).join("/");
  const go = (...parts) => { location.hash = href(...parts); };
  const withFilter = (link, f) => link + (f ? `?f=${f}` : "");
  // "Tạo video" from anywhere: with one channel straight to its form, with several a short list to pick from
  const newVideoBtn = (cls = "btn primary", label = "✚ Tạo video") => { const cs = chans(); return cs.length ? `<a class="${cls}" data-newvideo href="${cs.length === 1 ? href("c", cs[0][0], "videos") : href()}">${label}</a>` : ""; };
  const heroCta = () => (chans().length ? `${newVideoBtn("btn primary kv-cta")}<a class="btn kv-cta2" href="${href("new")}">✚ Tạo kênh mới</a>` : `<a class="btn primary kv-cta" href="${href("new")}">✚ Tạo kênh mới</a>`);
  function pickChannel(from) {
    const cs = chans();
    if (!cs.length) return go("new");
    if (cs.length === 1) return go("c", cs[0][0], "videos");
    q("#vf-pick")?.remove();
    const back = document.createElement("div");
    back.id = "vf-pick"; back.className = "vf-pick";
    back.innerHTML = `<div class="card vf-pick-box" role="dialog" aria-modal="true" aria-labelledby="vf-pick-h"><div class="head"><h2 id="vf-pick-h" style="margin:0">Tạo video cho kênh nào?</h2><button type="button" class="btn small" data-x aria-label="Đóng">✕</button></div>
      <div class="vf-pick-list">${cs.map(([k, c]) => { const cfg = cfgOf(c); return `<a href="${href("c", k, "videos")}">${avatar(c, 32)}<span class="vf-pick-name"><b>${e(c.name)}</b><small>${e(H.cat?.languages?.[cfg.language]?.label || cfg.language || "")} · ${cfg.format === "short" ? "Short dọc" : "Video dài"}</small></span><span aria-hidden="true">▸</span></a>`; }).join("")}</div></div>`;
    document.body.appendChild(back);
    const end = () => { back.remove(); document.removeEventListener("keydown", key, true); if (from?.isConnected) from.focus(); };
    const key = (ev) => {
      if (ev.key === "Escape") { ev.stopPropagation(); return end(); }
      if (ev.key !== "Tab") return;  // Tab stays inside the list while it is open
      const f = [...back.querySelectorAll("a,button")], i = f.indexOf(document.activeElement);
      ev.preventDefault(); f[(i + (ev.shiftKey ? -1 : 1) + f.length) % f.length].focus();
    };
    document.addEventListener("keydown", key, true);
    back.onclick = (ev) => { if (ev.target === back || ev.target.closest("[data-x]")) end(); else if (ev.target.closest("a")) { back.remove(); document.removeEventListener("keydown", key, true); } };
    back.querySelector("a").focus();
  }
  document.addEventListener("click", (ev) => {
    if (!H.active) return;
    const card = ev.target.closest("[data-newvid]");  // the button on a channel's card (the card itself is a link)
    if (card) { ev.preventDefault(); return go("c", card.dataset.newvid, "videos"); }
    const a = ev.target.closest("[data-newvideo]");
    if (a && chans().length > 1) { ev.preventDefault(); pickChannel(a); }
    const row = !a && !ev.target.closest("a,button,input,select,label") && ev.target.closest("tr[data-href]");   // a table row opens its channel or machine
    if (row) location.hash = row.dataset.href;
  });
  document.addEventListener("keydown", (ev) => {
    const card = H.active && (ev.key === "Enter" || ev.key === " ") && ev.target.closest?.("[data-newvid]");
    if (card) { ev.preventDefault(); go("c", card.dataset.newvid, "videos"); }
  });
  // Work typed into a form and not saved yet is never thrown away without asking. A page sets H.dirty (true, or a
  // function that looks at its fields); leaving it inside the portal asks first, and closing the tab makes the browser ask.
  const isDirty = () => { try { return !!(typeof H.dirty === "function" ? H.dirty() : H.dirty); } catch { return false; } };
  const redraw = () => { if (isDirty()) drawSide(); else render(); };  // fresh data arrived by itself: never over a form being filled in
  let leaving = false;
  window.addEventListener("hashchange", async (ev) => {
    if (!H.active || !H.started) return;  // before the first data has come there is nothing to draw (boot() draws the page of the address)
    const was = (() => { try { return new URL(ev.oldURL).hash; } catch { return ""; } })(), want = location.hash;
    if (leaving) { history.replaceState(null, "", H.stayAt || was); return; }  // the question is still open: stay put
    if (!isDirty() || !was || was === want) return render();
    leaving = true; H.stayAt = was;
    history.replaceState(null, "", was);  // the address goes back to the form while the question is asked
    const ok = await sure("Bạn có thay đổi chưa lưu. Rời trang?", "Rời trang", true, "Ở lại");
    leaving = false;
    if (!ok) return;
    H.dirty = false;
    history.replaceState(null, "", want);
    render();
  });
  window.addEventListener("beforeunload", (ev) => { if (H.active && isDirty()) { ev.preventDefault(); ev.returnValue = ""; } });

  // ---------------------------------------------------------------- frame (the app's own menu and header)
  // a channel without its own picture gets a chibi face (always the same one for the same name); a letter under "Tối giản"
  const chibiOf = (name) => { let h = 0; for (const ch of String(name || "")) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return `/static/art/sticker/face${1 + (h % 8)}.webp`; };
  const noArt = () => true;   // letters for channels without a picture, as in the local app
  // A YouTube channel that has not verified a phone number may not upload videos over 15 minutes: YouTube takes the
  // whole file and then refuses it ("Upload failed: Video too long"). Said on the channel's status, loud when its
  // videos are that long.
  // a channel whose YouTube login Google no longer takes (functions/ytlogin.js): a red mark wherever it is listed
  const ytExpired = (c) => !!c?.yt_expired;
  const ytExpBadge = (c, short = false) => (ytExpired(c) ? ` <span class="badge bad" title="Đăng nhập YouTube của kênh đã hết hạn: cần kết nối lại"${short ? ' style="color:#ff5a5f;font-weight:800"' : ""}>${short ? "⚠" : "⚠ YouTube hết hạn"}</span>` : "");
  const ytLong = (c) => {
    const st = c?.youtube?.title ? c.youtube.long_uploads : "";
    if (!st || st === "allowed") return null;
    const cfg = cfgOf(c), mins = cfg.format === "short" ? 0 : Number(cfg.duration_min) || 0;
    return { over: mins >= 15, mins };
  };
  // How far a channel is from YouTube's Partner Programme (ads): 1,000 subscribers and 4,000 public watch hours in
  // the last 12 months (the other way in, 10 million Shorts views in 90 days, is not counted here: YouTube does not give
  // that number to the API). The numbers come with "Cập nhật chỉ số".
  const yppBox = (c) => {
    const yt = c?.youtube || {};
    if (!yt.title) return "";
    const subs = Number(yt.subs) || 0, hours = yt.watch_h365 == null ? null : Number(yt.watch_h365) || 0;
    const bar = (v, max) => `<span class="sp-ypp-bar"><i style="width:${Math.min(100, (v / max) * 100).toFixed(1)}%"></i></span>`;
    const left = (v, max, unit) => (v >= max ? `<b class="ok">đủ</b>` : `còn <b>${nf(Math.ceil(max - v))}</b> ${unit}`);
    const done = subs >= 1000 && hours != null && hours >= 4000;
    return `<div class="sp-ypp"><div class="sp-ypp-h"><img class="sp-ic" src="/static/art/sticker/face8.webp" alt="">Bật kiếm tiền${done ? ' <b class="ok">· đủ điều kiện, đăng ký trong YouTube Studio → Kiếm tiền</b>' : ""}</div>
      <div class="sp-ypp-row"><span>Người đăng ký <b>${nf(subs)}</b>/1.000</span>${bar(subs, 1000)}<small>${left(subs, 1000, "người")}</small></div>
      <div class="sp-ypp-row"><span>Giờ xem 12 tháng <b>${hours == null ? "—" : nf(Math.round(hours))}</b>/4.000</span>${hours == null ? '<span class="sp-ypp-bar"></span>' : bar(hours, 4000)}<small>${hours == null ? (yt.watch_err ? "YouTube chưa trả số giờ xem" : "bấm “Cập nhật chỉ số”") : left(hours, 4000, "giờ")}</small></div></div>`;
  };
  const ytLongNote = (c) => {
    const w = ytLong(c); if (!w) return "";
    return w.over ? `<div class="job-off" role="alert" style="margin-top:10px">⚠ <b>Kênh YouTube chưa xác minh số điện thoại</b>: video dài ${w.mins} phút sẽ bị YouTube từ chối (chưa xác minh chỉ được tối đa 15 phút). Xác minh ở <a href="https://www.youtube.com/verify" target="_blank" rel="noopener">youtube.com/verify</a> rồi bấm “Cập nhật chỉ số”.</div>`
      : `<div class="muted" style="margin-top:8px;font-size:13px">Kênh YouTube chưa xác minh số điện thoại: chỉ đăng được video tối đa 15 phút. <a href="https://www.youtube.com/verify" target="_blank" rel="noopener">Xác minh</a></div>`;
  };
  const avatar = (c, size = 32) => {
    const pic = c?.youtube?.avatar || c?.fb?.avatar;
    if (pic) return `<img src="${e(pic)}" alt="" onerror="this.style.visibility='hidden'" style="width:${size}px;height:${size}px;border-radius:50%;object-fit:cover;flex:0 0 auto">`;
    return noArt() ? `<span class="avatar" aria-hidden="true">${e((c?.name || "+").slice(0, 1).toUpperCase())}</span>`
      : `<span class="avatar ch-chibi" aria-hidden="true" style="background:#fff url('${chibiOf(c?.name)}') center/cover"></span>`;
  };
  function drawSide() {
    const r = H.route, item = (label, ic, link, on, badge = "") => `<a href="${link}" ${on ? 'aria-current="page"' : ""}>${icon(ic)}<span class="label">${label}</span>${badge}</a>`;
    const all = jobsOf(), need = all.filter(([, j]) => isReview(j)).length, busy = all.filter(([, j]) => GROUPS.active.includes(j.status)).length;
    let html = VFStudio.brand();
    // the whole menu stays on every page; the channel being worked on opens its own pages right under its name
    onlineBtn();
    const on = machines().filter(live).length;
    const svc = (kind, label, link, onp) => `<a href="${link}" ${onp ? 'aria-current="page"' : ""}><span class="icon" style="display:inline-flex" aria-hidden="true">${SVC[kind]}</span><span class="label">${label}</span></a>`;
    // two plain choices, each in words: the one in use is lit, the other is pressed to change
    const seg = (label, attr, opts) => `<div class="side-seg" role="group" aria-label="${label}"><span class="seg-h">${label}</span><div class="seg-b">${opts.map(([v, t, on]) => `<button type="button" ${attr}="${v}" aria-pressed="${on}">${t}</button>`).join("")}</div></div>`;
    const uiSwitch = `<div class="side-segs">${GC.on && themeOk("none") ? seg("Hình ảnh", "data-minimal-set", [["0", "Anime", !minimal()], ["1", "Tối giản", minimal()]]) : ""}${lockedUi() ? "" : seg("Giao diện", "data-ui-set", [["simple", "Đơn giản", simple()], ["pro", "Chuyên gia", !simple()]])}</div>`;
    if (simple()) {
      html += item("Trang chủ", "grid", href(), r.page === "dash", busy ? `<span class="badge run" title="${busy} video đang làm" aria-label="${busy} video đang làm">${busy}</span>` : "") + svc("yt", "YouTube", href("yt"), r.page === "yt") + svc("fb", "Facebook", href("fb"), r.page === "fb");
      html += '<div class="sec">Kênh</div>' + chans().map(([k, c]) => `<a href="${href("c", k, "videos")}" ${r.page === "channel" && r.key === k ? 'aria-current="page"' : ""}>${avatar(c, 20)}<span class="label">${e(c.name)}</span>${ytExpBadge(c, true)}</a>`).join("") + item("Kênh mới", "plus", href("new"), r.page === "new");
      html += '<div class="sec">Máy</div>' + item("Máy làm video", "cpu", href("machines"), r.page === "machines" || r.page === "machine", `<span class="badge ${on ? "ok" : ""}">${on}/${machines().length}</span>`) + (boss() ? item("Giọng của tôi", "play", href("voices"), r.page === "voices") : "") + uiSwitch;
    } else {
    html += item("Tổng quan", "grid", href(), r.page === "dash", need ? `<span class="badge warn">${need} chờ duyệt</span>` : "");
    html += item("Hàng đợi", "list", href("queue"), r.page === "queue", busy ? `<span class="badge run">${busy} đang chạy</span>` : "");
    html += item("Máy", "cpu", href("machines"), r.page === "machines" || r.page === "machine", `<span class="badge ${on ? "ok" : ""}">${on}/${machines().length}</span>`);
    html += '<div class="sec">Kênh</div>' + chans().map(([k, c]) => {
      const n = jobsOf(k).filter(([, j]) => isReview(j)).length, open = r.page === "channel" && r.key === k;
      const row = `<a href="${href("c", k, "videos")}" class="${open ? "side-open" : ""}" ${open ? 'aria-expanded="true"' : ""}>${avatar(c, 20)}<span class="label">${e(c.name)}</span>${ytExpBadge(c, true)}${n && !open ? `<span class="badge warn">${n}</span>` : ""}</a>`;
      return open ? `${row}<div class="side-sub" role="group" aria-label="Các trang của kênh ${e(c.name)}">${CH_TABS.map(([t, label, ic]) => item(label, ic, href("c", k, t), chanTab(r.tab) === t, t === "videos" && n ? `<span class="badge warn">${n}</span>` : "")).join("")}</div>` : row;
    }).join("") + item("Kênh mới", "plus", href("new"), r.page === "new");
    if (boss()) html += '<div class="sec">Cài đặt</div>' + item("Tài khoản & dịch vụ AI", "gear", href("keys"), r.page === "keys") + item("Người quản trị", "heal", href("admins"), r.page === "admins") + item("Giọng của tôi", "play", href("voices"), r.page === "voices");
    }
    // who is signed in (with the studio's character beside the name) and the way out, drawn as a manga button
    html += `<div class="side-me"><div class="side-me-who">${avatarOf(meWho()) ? `<button type="button" class="av-me" data-av-pick="${e(meWho())}" title="Đổi ảnh đại diện">${avatarImg(meWho(), 40)}</button>` : `<button type="button" class="av-me av-face" data-av-pick="${e(meWho())}" title="Đặt ảnh đại diện">${window.VFVoice?.face?.("") || ""}</button>`}<span><b title="${e(R().email())}">${e(R().email())}</b><small>${boss() ? "Admin tổng" : "Quản trị kênh"}</small></span></div>
      <button type="button" id="vf-out" class="side-out"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4H5v16h5M14 8l4 4-4 4M18 12H9"/></svg><span>Đăng xuất</span><i aria-hidden="true" lang="ja">またね</i></button></div>`;
    q("#side").innerHTML = html + (VFStudio.companion?.() || "");
    q("#crumbs").innerHTML = r.page === "channel"
      ? `<a href="${href()}">Kênh</a> <span>/</span> <a href="${href("c", r.key, "videos")}">${e(H.channels[r.key]?.name || r.key)}</a> <span>/</span> ${CHAN_TAB[r.tab]}`
      : r.page === "machine" ? `<a href="${href("machines")}">Máy</a> <span>/</span> ${e(wname(r.id))}` : PAGE_NAME[r.page] || "";
    // the browser tab says which page this is (and how many videos wait for you)
    document.title = `${need ? `(${need}) ` : ""}${pageTitle(r)} · Video Factory`;
    // installed as an app: the same count sits on its icon (where the system has such a badge)
    if (navigator.setAppBadge) (need ? navigator.setAppBadge(need) : navigator.clearAppBadge()).catch(() => {});
  }
  const PAGE_NAME = { yt: "YouTube", fb: "Facebook", dash: "Tổng quan", queue: "Hàng đợi", machines: "Máy", machine: "Máy", new: "Kênh mới", import: "Lấy kênh từ một máy", keys: "Tài khoản & dịch vụ AI", admins: "Người quản trị", voices: "Giọng của tôi", games: "Trò chơi & theme", opening: "Kho hình theo theme", notfound: "Không tìm thấy trang" };
  const CHAN_TAB = { overview: "Video", videos: "Video", stats: "Tổng quan", staff: "Nhân sự", factory: "Xưởng", comments: "Bình luận", settings: "Thiết lập kênh", form: "Mọi thiết lập", machines: "Máy chạy kênh" };
  const pageTitle = (r) => (r.page === "channel" ? `${CHAN_TAB[r.tab]} · ${H.channels[r.key]?.name || "Kênh"}` : r.page === "machine" ? `Máy ${wname(r.id)}` : PAGE_NAME[r.page] || "Tổng quan");
  // every page has one real heading (the home page has its own on the cover); the look belongs to the theme (.pg-h1)
  function pageHead() {
    const v = $v(), r = H.route;
    if (!v || r.page === "dash" || v.querySelector("h1")) return;
    v.insertAdjacentHTML("afterbegin", `<h1 class="pg-h1">${e(pageTitle(r))}</h1>`);
  }
  function render() {
    q("#vf-pick [data-x]")?.click();
    H.route = parse();
    // the "YouTube expired" question belongs to its channel's pages (the browser's Back can leave them under it)
    const gate = q("dialog[data-yt-gate]");
    if (gate && !(H.route.page === "channel" && H.route.key === gate.dataset.ytGate && ytExpired(H.channels[gate.dataset.ytGate]))) gate.close("away");
    clearTimeout(pollLive.t);
    drawSide();
    const v = $v();
    v.onclick = null; v.oninput = null; v.onchange = null;
    v.removeAttribute("aria-busy");
    H.dirty = false;
    const tok = (H.tok = (H.tok || 0) + 1);  // a page that finishes loading after the user moved on must not paint (see fresh())
    const r = H.route;
    // the list's filter lives in the address (#/hub/queue?f=review); the search box is the queue's alone
    H.filter.st = r.page === "queue" ? r.f || "now" : r.page === "channel" && r.tab === "videos" ? r.f || "all" : simple() && r.page === "dash" ? "now" : "";
    if (r.page !== "queue") H.filter.q = "";
    if (["games", "opening"].includes(r.page)) { location.replace(href()); return; }   // the theme game and its picture library are gone
    if (r.page === "notfound") { v.innerHTML = `<div class="card">${emptyState("Không tìm thấy trang này. Có thể đường dẫn đã cũ hoặc gõ nhầm.", `<a class="btn primary" href="${href()}">Về Tổng quan</a>`)}</div>`; pageHead(); return; }
    if (r.page === "channel" && !H.channels[r.key]) { v.innerHTML = `<div class="card">${emptyState("Không có kênh này trên server.", `<a class="btn" href="${href()}">Về tổng quan</a>`)}</div>`; return; }
    if (r.page === "channel" && !mine(H.channels[r.key])) { v.innerHTML = `<div class="card">${emptyState("Bạn không quản trị kênh này. Nhờ Admin tổng giao kênh cho bạn.", `<a class="btn" href="${href()}">Về tổng quan</a>`)}</div>`; return; }
    if ((!boss() && ["keys", "admins", "import", "voices"].includes(r.page)) || (["opening", "games"].includes(r.page) && R().role() !== "owner")) { v.innerHTML = `<div class="card">${emptyState("Trang này chỉ Admin tổng dùng được.", `<a class="btn" href="${href()}">Về tổng quan</a>`)}</div>`; return; }
    // The page before is cleared at once and the loading blocks shown; a page that draws from what is already here
    // replaces them in the same instant, one that must ask the server first (keys, admins) when its answer comes.
    busy(true);
    v.scrollTop = 0;
    const done = () => { if (tok !== H.tok) return; busy(false); if (r.page === "machines" || r.page === "machine") viewOnly(); pageHead(); formPreviews($v()); };
    const fail = (err) => { if (tok === H.tok) failView(err, render, PAGE_NAME[r.page] ? `trang ${PAGE_NAME[r.page]}` : "trang này"); };
    try {
      const lite = simple(), page = { dash: lite ? simpleHome : drawDash, queue: drawQueue, machines: lite ? simpleMachines : drawMachines, machine: () => machineDetail(r.id),
        channel: drawChannel, new: () => channelForm("", lite), import: importFrom, keys: drawKeys,
        games: drawGames, admins: drawAdmins, voices: drawVoices, opening: drawMedia, yt: () => simplePlatform("yt"), fb: () => simplePlatform("fb") };
      const out = page[r.page]();
      if (r.page === "channel") setTimeout(() => fillPoll(r.key), 0);
      if (out?.then) out.then(done, fail); else done();
    } catch (err) { console.error(err); fail(err); }
  }
  // inside a page that waits for the server: fresh(tok) is false once the user has gone to another page
  const fresh = (tok) => tok === H.tok && H.active;
  // a channel manager looks at the machines but does not control them
  function viewOnly() {
    if (boss()) return;
    qa("#view button:not([data-mt]), #view input, #view select, #view textarea").forEach((x) => { x.disabled = true; x.title = "Chỉ Admin tổng điều khiển máy"; });
    if (!q("#view-only")) $v().insertAdjacentHTML("afterbegin", `<div id="view-only">${note("Bạn đang xem với quyền Quản trị kênh: chỉ Admin tổng thêm, đổi tên, cài đặt hay điều khiển máy.")}</div>`);
  }
  const noCat = () => (H.cat || !(["new", "import"].includes(H.route?.page) || (H.route?.page === "channel" && H.route.tab === "settings")) ? ""
    : note(`Chưa có máy nào đang bật để lấy danh sách giọng đọc và model. <a class="btn small primary" style="margin-left:6px" href="${href("machines")}">Thêm máy</a>`, "warn"));
  // (a long value - a date, "1.350 giờ" - is set smaller so it stays inside its tile)
  const kpi = (n, l, link) => {
    // a number on its own (with a "+" and a small note after it, at most) counts up; its key is the page and the label
    const m = /^([+]?)([\d.]+)(?=$|<)/.exec(String(n)), num = m ? +m[2].replace(/\./g, "") : NaN;
    const big = Number.isFinite(num) ? String(n).replace(m[0], `<span data-count="${num}" data-ck="${e(`${location.hash}|${String(l).replace(/<[^>]*>/g, "")}`)}" data-pre="${m[1]}">${m[0]}</span>`) : n;
    return `<${link ? `a href="${link}"` : "div"} class="kpi" style="text-decoration:none;color:inherit"><div class="n${String(n).replace(/<[^>]*>/g, "").length > 7 ? " n-long" : ""}">${big}</div><div class="l">${l}</div></${link ? "a" : "div"}>`;
  };

  // ---------------------------------------------------------------- dashboard: a manga page
  // The cover (waifu.js), a slanted strip of numbers, then one panel per channel and per machine.
  const secHead = (n, title, jp, actions = "") => `<header class="mg-sec-h"><span class="mg-num">${n}</span><h2>${title}</h2><span class="mg-jp" aria-hidden="true">${jp}</span><div class="mg-sec-act">${actions}</div></header>`;
  // every channel and machine has its own host character (the same one each time, picked from its name)
  const host = (key, machine = false) => {
    if (window.VFPageArt?.host) return window.VFPageArt.host(key, machine);  // cropped on her face (waifu.js); a machine never looks like the companion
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
        <span class="mg-ava">${pic ? `<img src="${e(pic)}" alt="" onerror="this.remove()">` : noArt() ? e((c.name || "?").slice(0, 1)) : `<img src="${chibiOf(c.name)}" alt="">`}</span>
        <span class="mg-chan-copy"><b>${e(c.name)}</b><small>${e(H.cat?.languages?.[cfg.language]?.label || cfg.language || "")} · ${cfg.format === "short" ? `Short ${cfg.duration_sec}s` : `${cfg.duration_min} phút`}${c.youtube?.title ? ` · ${e(c.youtube.title)}` : ""}</small></span>
        <span class="mg-chips">
          <span><b>${nf(c.youtube?.subs)}</b>người đăng ký</span><span><b>${nf(c.youtube?.views)}</b>lượt xem</span><span><b>${nf(c.youtube?.comments)}</b>bình luận</span>
          ${ytExpired(c) ? '<span class="warn" title="Đăng nhập YouTube của kênh đã hết hạn: cần kết nối lại"><b>⚠</b>YouTube hết hạn</span>' : ""}${ytLong(c)?.over ? '<span class="warn" title="Kênh YouTube chưa xác minh số điện thoại: video dài hơn 15 phút sẽ bị từ chối"><b>⚠</b>chưa xác minh</span>' : ""}<span class="${active ? "hot" : ""}"><b>${active}</b>đang làm</span><span class="${review ? "warn" : ""}"><b>${review}</b>chờ duyệt</span><span><b>${js.filter((j) => GROUPS.done.includes(j.status)).length}</b>đã đăng</span>
        </span>
        <span class="mg-chan-foot"><span class="mg-chan-run">${able.length ? `▸ ${e(able.map(wname).join(", "))}` : '<span class="badge bad">chưa có máy chạy được</span>'}</span><span class="btn small primary mg-chan-new" role="link" tabindex="0" data-newvid="${e(k)}" aria-label="Tạo video cho kênh ${e(c.name)}">✚ Tạo video</span></span>
      </span></a>`;
  }
  // The newest build of the app (the tag of the latest release on GitHub, a commit's short name), so a machine's own
  // version can be read against it. Asked at most every ten minutes; with no answer the pages simply do not compare.
  const verOf = (id) => H.workers[id]?.caps?.version || H.workers[id]?.info?.version || "";
  const behind = (id) => { const v = verOf(id); return !!(H.latest && v && v !== "dev" && v !== H.latest.tag); };
  async function latestBuild() {
    try { const c = JSON.parse(sessionStorage.getItem("vf-latest") || "null"); if (c && now() - c.at < 600000) { H.latest = c; return c; } } catch {}
    try {
      const r = await fetch("https://api.github.com/repos/thanhkaiba/video_factory/releases/latest", { headers: { Accept: "application/vnd.github+json" } });
      if (!r.ok) return H.latest || null;
      const d = await r.json(), c = { tag: String(d.tag_name || ""), when: Date.parse(d.published_at || "") || 0, url: String(d.html_url || ""), at: now() };
      if (!c.tag) return H.latest || null;
      const fresh = !H.latest || H.latest.tag !== c.tag;
      H.latest = c; try { sessionStorage.setItem("vf-latest", JSON.stringify(c)); } catch {}
      if (fresh && H.active && ["machines", "machine", "dash"].includes(H.route?.page) && !isDirty()) render();  // the comparison appears on the page that is open
      return c;
    } catch { return H.latest || null; }
  }
  function machinePanel(id, i) {
    const w = H.workers[id] || {}, info = w.info || {}, [label, cls] = stateOf(id), on = live(id), doing = info.doing;
    const pct = doing ? Math.max(0, Math.min(100, Math.round((Number(doing.progress) || 0) * 100))) : 0;
    // the art shows the state: is-run glows, is-hot (too warm, or stopped on a problem) gets a red rim, off is grey with a "đã về" tag
    const hot = on && (!!info.alert || info.m?.cpu_temp >= 90 || (info.m?.gpus || []).some((g) => g.temp >= 85));
    return `<a class="mg-mach ${on ? (hot ? "is-hot" : doing || info.helping ? "is-run" : "is-idle") : "off"}" href="${href("m", id)}" style="--i:${i}">${host("m" + id, true)}<span class="mg-chan-in">
      <span class="mg-mach-h"><b>${e(wname(id))}</b><span class="badge ${cls}">${on ? (doing ? "Đang chạy" : info.helping ? "Đang vẽ giúp" : info.state === "setup" ? "Đang cài đặt" : "Sẵn sàng") : "Tắt"}</span>${behind(id) ? `<span class="badge warn" title="Máy chạy bản ${e(verOf(id))}; bản mới nhất là ${e(H.latest.tag)}">Có bản mới</span>` : ""}</span>${moodLine(id)}
      <small class="mg-mach-doing">${e(label)}</small>
      ${on && doing ? `<span class="mg-bar"><i style="width:${pct}%"></i></span>` : ""}
      ${on ? nextSlot(id) : ""}
      <span class="mg-mach-foot">${on ? miniLoad(info.m) : `<span class="muted">${info.at ? `Liên lạc cuối ${ago(info.at)}` : "Chưa từng kết nối"}</span>`}</span>
    </span></a>`;
  }
  function drawDash() {
    const cs = chans();
    // the local app's overview: plain number tiles, what waits for the owner, one table of channels and one of machines
    const body = `${noCat()}
      <div class="kpis" id="dash-kpi"></div>
      <div id="dash-review"></div>
      <div class="card"><div class="head"><h2>Tất cả kênh</h2><div class="row" style="gap:8px">${boss() ? `<a class="btn" href="${href("import")}">Lấy kênh từ một máy</a>` : ""}<a class="btn primary" href="${href("new")}">${icon("plus")}Tạo kênh</a></div></div>
        ${cs.length ? `<div class="table-wrap"><table class="pt-table"><thead><tr><th>Kênh</th><th>YouTube</th><th class="num">Người đăng ký</th><th class="num">Lượt xem</th><th class="num">Đang làm</th><th class="num">Chờ duyệt</th><th class="num">Đã đăng</th><th>Máy chạy được</th><th></th></tr></thead><tbody>${cs.map(chanRow).join("")}</tbody></table></div>`
          : emptyState(H.cat ? "Chưa có kênh nào trên server. Tạo kênh mới, hoặc đưa các kênh đang có trên một máy cũ lên server." : "Chưa có kênh nào. Trước hết cần một máy làm video đang bật, rồi mới tạo kênh.", `<a class="btn primary" href="${href("new")}">Tạo kênh</a>`, "noChannels")}</div>
      <div class="card"><div class="head"><h2>Máy làm video</h2><a class="btn" href="${href("machines")}">Quản lý máy</a></div><div id="dash-machines"></div></div>
      ${R().role() === "owner" ? `<div class="card"><div class="head"><h2>Chi phí Firebase</h2><button type="button" class="btn" id="cost-fresh">Cập nhật</button></div><div id="dash-cost" class="muted">Đang tính…</div></div>` : ""}`;
    if (q("#view > .kv") && q("#dash-body")) q("#dash-body").innerHTML = body;
    else $v().innerHTML = `${VFStudio.hero(true)}<div id="dash-body" style="display:contents">${body}</div>`;
    drawDashLive();
    if (R().role() === "owner") { drawCost(); q("#cost-fresh")?.addEventListener("click", () => drawCost(true)); }
  }
  // one channel's row in the overview's table (the local app's "Tất cả kênh")
  function chanRow([k, c]) {
    const js = jobsOf(k).map(([, j]) => j), cfg = cfgOf(c), able = runners(k), review = js.filter(isReview).length, active = js.filter((j) => GROUPS.active.includes(j.status)).length;
    const pic = c?.youtube?.avatar || c?.fb?.avatar, link = href("c", k, "overview");
    return `<tr class="click" data-href="${link}">
      <td><div style="display:flex;gap:12px;align-items:center"><span class="avatar" aria-hidden="true">${pic ? `<img src="${e(pic)}" alt="" onerror="this.remove()">` : e((c.name || "?").slice(0, 1).toUpperCase())}</span><div><a class="name" href="${link}">${e(c.name)}</a><div class="muted">${e(H.cat?.languages?.[cfg.language]?.label || cfg.language || "")} · ${cfg.format === "short" ? `Short ${cfg.duration_sec}s` : `Video dài ${cfg.duration_min} phút`}</div></div></div></td>
      <td>${c.youtube?.title ? `<span class="badge ${ytExpired(c) ? "bad" : "ok"}">${e(c.youtube.title)}</span>` : '<span class="badge">Chưa kết nối</span>'}${ytExpBadge(c)}${ytLong(c)?.over ? ' <span class="badge warn" title="Kênh YouTube chưa xác minh số điện thoại: video dài hơn 15 phút sẽ bị từ chối">Chưa xác minh</span>' : ""}</td>
      <td class="num">${nf(c.youtube?.subs)}</td><td class="num">${nf(c.youtube?.views)}</td>
      <td class="num">${active ? `<span class="badge run">${active}</span>` : 0}</td><td class="num">${review ? `<span class="badge warn">${review}</span>` : 0}</td><td class="num">${js.filter((j) => GROUPS.done.includes(j.status)).length}</td>
      <td class="muted">${able.length ? e(able.map(wname).join(", ")) : '<span class="badge bad">Chưa có máy</span>'}</td>
      <td style="text-align:right"><span class="btn small" role="link" tabindex="0" data-newvid="${e(k)}" aria-label="Tạo video cho kênh ${e(c.name)}">${icon("plus")}Tạo video</span></td></tr>`;
  }
  // one machine's row in the overview
  function machRow(id) {
    const w = H.workers[id] || {}, info = w.info || {}, [label, cls] = stateOf(id), on = live(id), doing = info.doing;
    const pct = doing ? Math.max(0, Math.min(100, Math.round((Number(doing.progress) || 0) * 100))) : 0;
    return `<tr class="click" data-href="${href("m", id)}"><td><a class="name" href="${href("m", id)}">${e(wname(id))}</a>${behind(id) ? ` <span class="badge warn" title="Máy chạy bản ${e(verOf(id))}; bản mới nhất là ${e(H.latest.tag)}">Có bản mới</span>` : ""}</td>
      <td><span class="badge ${on ? cls : ""}">${on ? (doing ? "Đang chạy" : info.helping ? "Đang vẽ giúp" : info.state === "setup" ? "Đang cài đặt" : "Sẵn sàng") : "Tắt"}</span></td>
      <td>${on ? `<div>${e(label)}</div>${doing ? `<div class="bar" style="margin-top:4px"><i style="width:${pct}%"></i></div>` : ""}` : `<span class="muted">${info.at ? `Liên lạc cuối ${ago(info.at)}` : "Chưa từng kết nối"}</span>`}</td>
      <td class="muted">${on ? miniLoad(info.m) : ""}</td></tr>`;
  }
  // What the portal costs: the database's downloads (a few minutes behind) and the budget's own figure (a few hours behind)
  async function drawCost(fresh = false) {
    const box = q("#dash-cost"); if (!box) return;
    // the overview is drawn again at every job update: the figures are asked for at most every 5 minutes, else the last ones shown
    let r = H.cost;
    if (fresh || !r || Date.now() - (H.costAt || 0) > 300000) {
      if (fresh || !r) box.innerHTML = '<span class="muted">Đang tính…</span>';
      if (H.costBusy) return; H.costBusy = true;
      try { r = H.cost = await R().fn("costNow", fresh ? { fresh: true } : {}); H.costAt = Date.now(); }
      catch (err) { if (q("#dash-cost") === box && !H.cost) box.innerHTML = `<span class="err">Chưa tính được: ${e(err.message || "")}</span>`; H.costAt = Date.now(); if (!H.cost) return; r = H.cost; }
      finally { H.costBusy = false; }
    }
    if (!q("#dash-cost")) return;
    const cbox = q("#dash-cost");
    const x = r.est || {}, b = r.bill, vnd = (n) => `${Math.round(n || 0).toLocaleString("vi-VN")} ₫`, mb = (n) => (n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : `${Math.round((n || 0) / 1e6)} MB`);
    const tgt = x.target_vnd || 20000, pct = Math.min(100, Math.round(((x.projected_vnd || 0) / tgt) * 100)), tone = x.projected_vnd > tgt ? "bad" : x.projected_vnd > tgt * 0.7 ? "warn" : "ok";
    cbox.innerHTML = `<div class="cost-grid">
      <div class="kpi cost-k ${tone}"><div class="n">${vnd(x.projected_vnd)}</div><div class="l">Database cả tháng (dự đoán: đã tiêu + phần còn lại theo tốc độ 1 giờ qua) · mục tiêu dưới ${vnd(tgt)}</div><div class="cs-bar"><i style="width:${pct}%"></i></div></div>
      ${x.per_hour_b != null ? `<div class="kpi"><div class="n">${vnd(x.day_vnd)}<small>/ngày</small></div><div class="l">Tốc độ hiện tại (1 giờ qua) · ${mb(x.per_hour_b)}/giờ</div></div>` : ""}
      <div class="kpi"><div class="n">${vnd(x.month_vnd)}</div><div class="l">Database từ đầu tháng · ${mb(x.month_b)} tải xuống</div></div>
      <div class="kpi"><div class="n">${vnd(x.today_vnd)}</div><div class="l">Hôm nay · ${mb(x.today_b)}</div></div>
      <div class="kpi" title="Con số Google Billing gửi cho ngân sách (cả dự án, mọi dịch vụ), cập nhật vài lần mỗi ngày">${b ? `<div class="n">${Math.round(b.cost).toLocaleString("vi-VN")} ${e(b.currency)}</div><div class="l">Google Billing ${b.start && new Date(b.start).getMonth() !== new Date().getMonth() ? `kỳ ${new Date(b.start).getMonth() + 1}/${new Date(b.start).getFullYear()} (Google chưa gửi số tháng này)` : "tháng này"} / ngân sách ${Math.round(b.budget || 0).toLocaleString("vi-VN")} ${e(b.currency)} · ${ago(b.at)}</div>` : '<div class="n">—</div><div class="l">Google Billing: chưa nhận số nào (Google gửi vài lần mỗi ngày)</div>'}</div></div>
      <div class="muted" style="font-size:12px;margin-top:6px">Database tính ${vnd(x.rate)}/GB tải xuống (giá trên hoá đơn tháng 11). Số Database cập nhật ${x.at ? ago(x.at) : "?"}${x.stale ? ` · lần đo mới lỗi: ${e(x.stale)}` : ""}.</div>`;
  }
  const setHtml = (el, html) => { if (el.__html === html && el.firstChild) return false; el.__html = html; el.innerHTML = html; return true; };
  // The cover's own words are news: its headline is the most pressing thing, its running tape the rest. Written into the
  // cover that is already there (no redraw, so nothing plays again); with nothing to say it asks its old question.
  function coverNews() {
    if (!H.active || !q(".kv")) return;
    const all = jobsOf(), ids = machines(), n = (g) => all.filter(([, j]) => GROUPS[g].includes(j.status)).length;
    const rev = n("review"), act = n("active"), offs = ids.filter((id) => !live(id)), week = now() - 7 * 864e5;
    const aired = all.filter(([, j]) => GROUPS.done.includes(j.status) && (j.updated || 0) >= week).length, bad = all.filter(([, j]) => j.status === "error").length;
    const [l1, l2, ask] = rev ? [`${rev} video`, "chờ bạn duyệt", false] : bad ? [`${bad} video`, "đang bị lỗi", false] : offs.length && ids.length ? [`${offs.length} máy`, "đang tắt", false] : act ? [`${act} video`, "đang quay", false] : ["Hôm nay mình", "quay gì đây", true];
    const lines = [rev && `${rev} video chờ duyệt`, act && `đang quay ${act}`, `7 ngày qua lên sóng ${aired}`, bad && `${bad} video lỗi`, ...offs.slice(0, 2).map((id) => `máy ${wname(id)} đang tắt`), ids.length && !offs.length && `${ids.length}/${ids.length} máy đang bật`, `${chans().length} kênh`].filter(Boolean);
    qa(".kv").forEach((x) => x.classList.toggle("news", !ask));
    qa(".kv .kv-l1").forEach((x) => { if (x.textContent !== l1) x.textContent = l1; });
    qa(".kv .kv-l2").forEach((x) => { const h = `<em>${e(l2)}</em>${ask ? "?" : ""}`; if (x.dataset.t !== h) { x.dataset.t = h; x.innerHTML = h; } });
    const tape = (lines.join(" ✦ ") + " ✦ ").toUpperCase().repeat(Math.max(2, Math.ceil(260 / (lines.join(" ✦ ").length + 3))));
    qa(".kv .kv-tape span").forEach((x) => { if (x.textContent !== tape) x.textContent = tape; });
  }
  function drawDashLive() {
    coverNews();
    const rv = q("#dash-review"), mb = q("#dash-machines"), kp = q("#dash-kpi");
    if (kp) {
      const all = jobsOf(), ids = machines(), count = (g) => all.filter(([, j]) => GROUPS[g].includes(j.status)).length;
      const tile = (n, l, link) => `<${link ? `a href="${link}"` : "div"} class="kpi"><div class="n">${n}</div><div class="l">${l}</div></${link ? "a" : "div"}>`;
      setHtml(kp, tile(chans().length, "Kênh") + tile(count("active"), "Đang sản xuất", withFilter(href("queue"), "active")) + tile(count("review"), "Chờ bạn duyệt", withFilter(href("queue"), "review")) + tile(count("done"), "Đã đăng / xong", withFilter(href("queue"), "done")) + tile(all.filter(([, j]) => j.status === "error").length, "Lỗi", withFilter(href("queue"), "bad")) + tile(`${ids.filter(live).length}/${ids.length}`, "Máy đang bật", href("machines")));
    }
    if (rv) {
      const need = jobsOf().filter(([, j]) => isReview(j));
      rv.innerHTML = need.length ? `<section class="card"><div class="head"><h2>Cần bạn quyết định</h2><span class="badge warn">${need.length} video</span></div><div data-jobs="review"></div></section>` : "";
      if (need.length) drawJobList(rv.querySelector("[data-jobs]"));
    }
    if (mb) {
      const ids = machines();
      setHtml(mb, ids.length ? `<div class="table-wrap"><table class="pt-table"><thead><tr><th>Máy</th><th>Trạng thái</th><th>Đang làm</th><th>Tải máy</th></tr></thead><tbody>${ids.map(machRow).join("")}</tbody></table></div>` : emptyState("Chưa có máy nào làm video.", `<a class="btn primary" href="${href("machines")}">Thêm máy</a>`, "noMachines"));
    }
  }

  // ---------------------------------------------------------------- the video list (everywhere: queue, a channel, the dashboard)
  const FILTERS = [["now", "Đang làm"], ["review", "Chờ duyệt"], ["done", "Đã đăng"], ["bad", "Lỗi"], ["hidden", "Đã ẩn"]];   // the few tabs of the local app's queue
  // Hidden videos are not gone: the "Đã ẩn" list shows them, each with "Hiện lại".
  const hiddenOf = (key) => Object.entries(H.jobs).filter(([, j]) => j && j.hidden && !gone(j) && (!key || j.channel === key) && mine(H.channels[j.channel])).sort((a, b) => (b[1].created || 0) - (a[1].created || 0));
  // Hiding (or showing again) is seen at once and written at once, a few rows at a time: closing the tab loses nothing,
  // and what could not be written goes back to how it was, with a message.
  async function setHidden(ids, on) {
    const was = new Map(ids.map((id) => [id, H.jobs[id]?.hidden]));
    const put = (id, h) => { const j = H.jobs[id]; if (!j) return; if (h) j.hidden = h; else delete j.hidden; };
    ids.forEach((id) => put(id, on));
    jobsChanged();
    const bad = [];
    for (let i = 0; i < ids.length; i += 4) await Promise.all(ids.slice(i, i + 4).map((id) => R().rest("PATCH", `hub/jobs/${id}`, { hidden: on ? true : null }).catch((err) => bad.push([id, err]))));
    if (!bad.length) return;
    bad.forEach(([id]) => put(id, was.get(id)));
    jobsChanged();
    throw new Error(bad.length === ids.length ? bad[0][1].message : `Còn ${bad.length} video chưa ${on ? "ẩn" : "hiện lại"} được. Thử lại sau ít phút.`);
  }
  const hideJobs = (ids, btn) => run(async () => {
    await setHidden(ids, true);
    undoToast(ids.length === 1 ? `Đã ẩn “${jobName(H.jobs[ids[0]] || {}).slice(0, 60)}”. Xem lại ở mục Đã ẩn.` : `Đã ẩn ${ids.length} video. Xem lại ở mục Đã ẩn.`, () => setHidden(ids, false).then(() => say(ids.length === 1 ? "Đã hiện lại video." : `Đã hiện lại ${ids.length} video.`)));
  });
  const filterTabs = () => `<div class="tabs" id="jf">${FILTERS.map(([k, l]) => `<button data-f="${k}" aria-pressed="${H.filter.st === k}">${l}</button>`).join("")}</div>`;
  // the chosen filter goes into the address without adding a step to "back": reloading or coming back keeps it
  const keepFilter = () => { const r = H.route; if (r.page !== "queue" && !(r.page === "channel" && r.tab === "videos")) return; r.f = H.filter.st; history.replaceState(null, "", withFilter(r.page === "queue" ? href("queue") : href("c", r.key, "videos"), r.f)); };
  const plain = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();
  function bindFilter() { const t = q("#jf"); if (t) t.onclick = (ev) => { const b = ev.target.closest("[data-f]"); if (!b) return; H.filter.st = b.dataset.f; keepFilter(); qa("#jf button").forEach((x) => x.setAttribute("aria-pressed", x.dataset.f === H.filter.st)); qa("[data-jobs]").forEach(drawJobList); }; }
  // The order of a list of videos: those being made first, then those on a machine's own line (in its order), then the
  // ones waiting for a machine in the order they will be taken (the "Thứ tự làm tiếp" rule), then those waiting for a
  // review, then the finished ones and the failed ones, the latest finished first.
  const byTurn = (list) => {
    const turns = new Map(turnOrder().map(([id], i) => [id, i]));
    const rank = (id, j) => {
      const s = j.status, at = +j.updated || +j.created || 0, lid = +j.local_id || 0;
      if (["running", "uploading"].includes(s)) return [0, +j.claimed || at, 0];
      if (["claimed", "waiting"].includes(s)) return [1, lid || +j.claimed || at, 0];
      if (s === "queued") return [2, turns.has(id) ? turns.get(id) : 1e6, +j.created || 0];
      if (GROUPS.review.includes(s)) return [3, -at, -lid];
      return [4, -at, -lid];
    };
    return list.map(([id, j]) => [id, j, rank(id, j)]).sort((a, b) => a[2][0] - b[2][0] || a[2][1] - b[2][1] || a[2][2] - b[2][2]).map(([id, j]) => [id, j]);
  };
  // The three thumbnails a machine made for a video (the best in use, the others for a Test & Compare in YouTube
  // Studio): seen here, downloaded, one picked as the thumbnail (sent to YouTube at once when the video is there),
  // or three new ones asked for.
  async function thumbsBox(j) {
    if (!j?.worker || !j.local_id) return;
    let d = q("#vf-thumbs");
    if (!d) { d = document.createElement("dialog"); d.id = "vf-thumbs"; d.className = "vf-tv"; d.addEventListener("click", (ev) => { if (ev.target === d || ev.target.closest("[data-tv-x]")) d.close(); }); document.body.append(d); }
    const base = `/files/${j.local_id}`;
    d.innerHTML = `<div class="vf-tv-in"><div class="vf-tv-head"><b>Thumbnail · ${e(jobName(j))}</b><button type="button" class="btn icon-only" data-tv-x aria-label="Đóng">×</button></div>
      <div class="vf-th-grid">${[1, 2, 3].map((n) => `<figure class="vf-th" data-n="${n}"><div class="vf-th-img muted">Đang tải…</div><figcaption>${n === 1 ? "Bản đang dùng (AI chấm cao nhất)" : `Phương án ${n}`}</figcaption>
        <div class="vf-th-acts"><button class="btn small" data-th-dl="${n}">Tải về</button>${n > 1 ? `<button class="btn small primary" data-th-pick="${n}">Dùng bản này</button>` : ""}</div></figure>`).join("")}</div>
      <div class="vf-tv-foot" style="justify-content:space-between;gap:8px;flex-wrap:wrap"><span class="muted" style="font-size:12px">Tải cả 3 bản lên YouTube Studio → Thumbnail → <b>Test &amp; compare</b> để YouTube tự thử A/B.</span>
        <button class="btn small" data-th-new>Làm 3 phương án mới</button></div></div>`;
    d.showModal();
    let have = 0;
    for (const n of [1, 2, 3]) {
      const box = d.querySelector(`.vf-th[data-n="${n}"] .vf-th-img`);
      R().askFile(j.worker, `${base}/thumb_ab_${n}.jpg`).then((url) => { have++; box.innerHTML = `<img src="${e(url)}" alt="Phương án ${n}">`; box.classList.remove("muted"); })
        .catch(() => { box.textContent = n === 1 ? "Chưa có 3 phương án cho video này." : "—"; d.querySelector(`.vf-th[data-n="${n}"] .vf-th-acts`).hidden = true; });
    }
    d.onclick = (ev) => {
      if (ev.target === d || ev.target.closest("[data-tv-x]")) return d.close();
      const b = ev.target.closest("button"); if (!b) return;
      if (b.dataset.thDl) return run(async () => { const url = await R().askFile(j.worker, `${base}/thumb_ab_${b.dataset.thDl}.jpg`, false); window.open(url, "_blank", "noopener"); });
      if (b.dataset.thPick) return run(async () => {
        const r = await R().ask(j.worker, `/api/videos/${j.local_id}/thumbnail/pick`, "POST", { n: +b.dataset.thPick }, 120000);
        d.close(); say(r?.sent ? "Đã đổi thumbnail và gửi lên YouTube." : "Đã đổi thumbnail của video.");
      });
      if ("thNew" in b.dataset) return run(async () => {
        await R().ask(j.worker, `/api/videos/${j.local_id}/thumbnail/variants`, "POST", {}, 60000);
        d.close(); say("Máy đang làm 3 phương án thumbnail mới (vài phút). Mở lại nút Thumbnail để xem.");
      });
    };
  }
  function playYT(j) {
    if (!j?.youtube_id) return;
    let d = q("#vf-tv");
    if (!d) {
      d = document.createElement("dialog"); d.id = "vf-tv"; d.className = "vf-tv";
      d.addEventListener("close", () => { d.querySelector(".vf-tv-box").innerHTML = ""; });   // the sound stops with the window
      d.addEventListener("click", (ev) => { if (ev.target === d || ev.target.closest("[data-tv-x]")) d.close(); });
      document.body.append(d);
    }
    d.innerHTML = `<div class="vf-tv-in"><div class="vf-tv-head"><b>${e(jobName(j))}</b><button type="button" class="btn icon-only" data-tv-x aria-label="Đóng">×</button></div>
      <div class="vf-tv-box"><iframe src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(j.youtube_id)}?autoplay=1&rel=0&playsinline=1&origin=${encodeURIComponent(location.origin)}" title="${e(jobName(j))}" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin"></iframe></div>
      <div class="vf-tv-foot"><a class="btn small" href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener">Mở trên YouTube</a></div></div>`;
    d.showModal();
  }
  function drawJobList(box) {
    if (!box) return;
    const mode = box.dataset.jobs, key = box.dataset.key || "";
    // before the first answer from the server an empty list would say "no videos": it says it is loading instead
    if (!H.jobsReady) {
      box.innerHTML = mode === "review" ? "" : '<div class="muted ld-tag" role="status" style="padding:8px 0">Đang tải danh sách video…</div>';
      const card = mode === "channel" && q("#sp-shorts"), row = card && q("#sp-shbox");
      if (row) { card.hidden = false; const h = '<div class="muted ld-tag" role="status" style="padding:8px 0">Đang tải danh sách Shorts…</div>'; if (row._html !== h) { row._html = h; row.innerHTML = h; } }
      return;
    }
    const hid = H.filter.st === "hidden" && (mode === "all" || mode === "channel");  // the "Đã ẩn" list
    let list = hid ? hiddenOf(key) : jobsOf(key);
    if (mode === "one") list = [...jobsOf(), ...othersJobs()].filter(([id]) => id === box.dataset.id);
    else if (mode === "review") list = list.filter(([, j]) => isReview(j));
    else if (GROUPS[H.filter.st] && mode !== "one") list = list.filter(([, j]) => GROUPS[H.filter.st].includes(j.status));
    const find = mode === "all" ? plain(H.filter.q).trim() : "";  // the queue's search box: by video title or channel name, accents or not
    if (find) {
      list = list.filter(([, j]) => plain(`${jobName(j)} ${j.topic || ""} ${H.channels[j.channel]?.name || ""}`).includes(find));
      if (!list.length) { box.innerHTML = `<div class="muted" style="padding:8px 0">Không có video nào khớp với “${e(H.filter.q.trim())}”. Thử từ khác, hoặc xoá ô tìm.</div>`; return; }
    }
    // the whole queue, for a channel manager: other channels' videos in the line, masked
    if (mode === "all" && !key && !hid && !find && ["", "now", "active", "all"].includes(H.filter.st || "")) list = [...list, ...othersJobs()];   // ordered below with the rest
    if (mode === "all" || mode === "channel") list = byTurn(list);
    if (!list.length && hid) { box.innerHTML = '<div class="muted" style="padding:8px 0">Chưa ẩn video nào. Video bạn ẩn khỏi danh sách sẽ nằm ở đây và hiện lại được bất cứ lúc nào.</div>'; return; }
    if (!list.length) {
      // an empty list, said by the character, with the next thing to do (without her: the plain line as before)
      box.innerHTML = mode !== "review" && window.VFVoice
        ? emptyState(H.filter.st ? "Chưa có video nào ở mục này." : "Chưa có video nào.", key ? "" : newVideoBtn("btn primary small") || `<a class="btn primary small" href="${href("new")}">✚ Tạo kênh đầu tiên</a>`, H.filter.st === "review" ? "noReview" : H.filter.st ? "filterEmpty" : "queueEmpty")
        : `<div class="muted" style="padding:8px 0">${mode === "review" ? "" : "Chưa có video nào."}</div>`;
      return;
    }
    // "Video gần đây" on a channel's overview: the newest few as plain rows (state, title, when, its numbers, the way
    // to it) - the full cards with every button are one tap away, on the channel's Video page
    // the numbers of a channel's videos on YouTube (read once, kept ten minutes): the cards show "…" until they come
    const statsFor = key && (mode === "channel" || mode === "recent") && H.channels[key]?.has_logins;
    if (statsFor && !(now() - (H.vstatsGot?.[key] || 0) < 600000) && !H.vstatsBusy) {
      H.vstatsBusy = true;
      R().fn("linkVideos", { channel: key }).then((r) => { H.vstats ||= {}; for (const v of r.videos || []) H.vstats[v.id] = { views: v.views, likes: v.likes, comments: v.comments, shares: v.shares }; (H.vup ||= {})[v.id] = { at: Date.parse(v.at) || 0, ch: key, short: /^PT(?:[0-5]?\d)S$|^PT1M$/.test(v.duration || "") }; (H.vstatsGot ||= {})[key] = now(); })
        .catch((err) => { (H.vstatsGot ||= {})[key] = now() - 480000; if (H.vsort) { H.vsort = ""; say(`Chưa lấy được số liệu YouTube: ${err.message || ""}`); } })
        .finally(() => { H.vstatsBusy = false; if (box.isConnected) { box._html = ""; drawJobList(box); } });
    }
    if (mode === "recent") {
      const rows = [...list].sort((x, y) => (y[1].updated || y[1].created || 0) - (x[1].updated || x[1].created || 0)).slice(0, box._all ? 200 : 8);
      const html = `<ul class="vrecent">${rows.map(([, j]) => { const vs = j.youtube_id && H.vstats?.[j.youtube_id], on = j.youtube_id && GROUPS.done.includes(j.status);
        return `<li class="vrc"><div class="vrc-b"><span class="vrc-t" title="${e(jobName(j))}">${e(jobName(j))}</span><div class="vrc-m">${jobLabel(j)}<span class="muted">${ago(j.updated || j.created)}</span>${GROUPS.active.includes(j.status) && workedTxt(j) ? `<span class="vc-worked">${icon("clock", "ic")} ${workedTxt(j)}</span>` : ""}${vs ? `<span class="vr-n">${icon("eye", "ic")}<b>${nf(vs.views)}</b></span><span class="vr-n">${icon("like", "ic")}<b>${nf(vs.likes)}</b></span><span class="vr-n">${icon("comment", "ic")}<b>${nf(vs.comments)}</b></span><span class="vr-n">${icon("share", "ic")}<b>${vs.shares == null ? "—" : nf(vs.shares)}</b></span>` : j.youtube_id && GROUPS.done.includes(j.status) ? `<span class="vr-n loading">${icon("eye", "ic")}<b>…</b></span><span class="vr-n loading">${icon("like", "ic")}<b>…</b></span><span class="vr-n loading">${icon("comment", "ic")}<b>…</b></span><span class="vr-n loading">${icon("share", "ic")}<b>…</b></span>` : ""}</div></div>${on ? `<a class="btn small" href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener">${icon("play", "ic")} YouTube</a>` : ""}</li>`; }).join("")}</ul>${list.length > rows.length ? `<button type="button" class="btn small" style="margin-top:10px" data-rec-all>Xem cả ${list.length} video</button>` : ""}`;
      if (box._html !== html) { box._html = html; box.innerHTML = html; }
      box.onclick = (ev) => { if (ev.target.closest("[data-rec-all]")) { box._all = true; box._html = ""; drawJobList(box); } };
      return;
    }
const held = box.contains(document.activeElement) && document.activeElement.tagName === "BUTTON" ? Object.entries(document.activeElement.dataset)[0] : null;
    givePics(list);
        const notes = [], note = (h) => (h ? (notes.push(h), `\x01${notes.length - 1}\x01`) : "");
        const cardOf = ([id, j]) => {
      const name = jobName(j), chName = H.channels[j.channel]?.name || j.channel || "(không rõ)";
      const [art, kind, col, p, was] = vcArt(j, id), st = `--p:${was};${col ? `--m:${e(col)};` : ""}`, dp = was !== p ? ` data-p="${p}"` : "";
      const worked = (GROUPS.active.includes(j.status) || isReview(j)) && !foreign(j) ? workedTxt(j) : "";   // another channel's video: its hours are not said
      const fin = !foreign(j) && j.status === "running" ? finishTxt(finishOf(id, j)) : "";
      const when = `<span class="vc-when">· ${ago(j.updated || j.created)}</span>${worked ? `<span class="vc-worked" title="Thời gian máy đã làm video này (không tính lúc chờ)">${icon("clock", "ic")} ${worked}</span>` : ""}${fin ? `<span class="vc-eta" title="Ước tính theo tốc độ của máy ở các video trước, chưa tính video khác xếp chen vào">${e(fin)}</span>` : ""}`;
      if (foreign(j)) return `<article class="vcard x k-${kind}" style="${st}"${dp}>${art}<div class="vc-body"><div class="vc-who">${xAvatar(40)}<span>Kênh khác</span>${when}</div>
        <h3 class="vc-title">${X_NAME}</h3><div class="vc-x-step">${["running", "uploading"].includes(j.status) ? `Đang ${e((STAGE[j.stage] || j.stage || "làm").toLowerCase())} · <b>${p}%</b>` : j.worker ? "Máy đã nhận, chờ tới lượt" : "Chờ máy nhận"}</div><div class="vc-bar" aria-hidden="true"><i></i></div></div><div class="vc-side">${jobLabel(j)}${j.worker ? `<div class="vc-mach">${e(wname(j.worker))}</div>` : ""}</div></article>`;
      const where = j.worker && !simple() ? `<div class="vc-mach" title="${e(wname(j.worker))}">${e(wname(j.worker))}${live(j.worker) ? "" : " (đang tắt)"}</div>` : "";
      const twin = j.moved ? H.jobs[j.moved] : null;   // handed to another machine, but its first machine still makes it
      const twinNote = j.moved && !simple() ? `<div class="vc-mach" style="color:var(--warn,#fbbf24)" title="Video này từng được giao cho máy khác làm lại; máy cũ bật lại và vẫn làm bản của nó">Bản cũ vẫn chạy · đã có bản giao lại${twin ? ` (“${e(jobName(twin).slice(0, 30))}”)` : ""}: huỷ một bản nếu không cần hai video</div>` : "";
      // a video kept on a machine that is off: the row says why its button is grey and what to do
      // a video whose machine is off, or that no machine can take: the row says so, and what to do
      const dead = j.worker && !live(j.worker), able = j.status === "queued" ? runners(j.channel) : null;
      const mName = (w) => (simple() ? "" : ` <b>${e(wname(w))}</b>`);
      const offWhy = dead && j.local_id && isReview(j) ? `<div class="job-off" role="note">Máy${mName(j.worker)} đang tắt — bật máy để duyệt</div>`
        : dead && ["running", "waiting", "uploading", "claimed"].includes(j.status) ? `<div class="job-off" role="note">Máy${mName(j.worker)} đang tắt — video chờ máy bật lại${now() - (j.updated || 0) > 15 * 60000 ? ", hoặc giao máy khác làm lại từ đầu" : ""}</div>`
        : able && !able.length ? `<div class="job-off" role="note">Chưa có máy nào chạy được kênh này — <a href="${href("c", j.channel, "machines")}">xem thiếu gì</a></div>`
        : able && !able.some(live) ? `<div class="job-off" role="note">Máy${simple() ? "" : " " + able.map((w) => `<b>${e(wname(w))}</b>`).join(", ")} đang tắt — bật máy để bắt đầu</div>` : "";
      // stuck: claimed and never started, or being made on a machine that has been off for a quarter of an hour
      const stuck = (j.status === "claimed" && now() - (j.claimed || j.updated || 0) > 15 * 60000) || (dead && ["running", "waiting", "uploading"].includes(j.status) && now() - (j.updated || 0) > 15 * 60000);
      const acts = [];
      // YouTube took no more today: "Đăng tay" opens the video on its machine's own page (title, description, tags,
      // the video and thumbnail to download) to put it up by hand in YouTube Studio
      if (j.worker && j.local_id && quotaWait(j)) acts.push(`<button class="btn small primary" data-open="${e(id)}" title="Mở video trên máy ${e(wname(j.worker))} (localhost): tiêu đề, mô tả, từ khoá, tải video và thumbnail để đăng tay">${icon("upload", "ic")} Đăng tay</button>`);
      if (j.worker && j.local_id && quotaWait(j)) acts.push(`<button class="btn small" data-mdone="${e(id)}" ${live(j.worker) ? "" : 'disabled title="Máy đang tắt"'} title="Đã tự đăng video này trong YouTube Studio: dán link để máy ghi nhận và không tự đăng lại">Đã đăng tay</button>`);
      if (j.worker && j.local_id && !quotaWait(j)) acts.push(`<button class="btn small ${isReview(j) ? "primary" : ""}" data-open="${e(id)}" ${live(j.worker) ? `title="Mở màn hình của máy ${e(wname(j.worker))} để ${isReview(j) ? "xem và duyệt" : "xem"} video này"` : `disabled title="Máy ${e(wname(j.worker))} đang tắt — bật máy để ${isReview(j) ? "duyệt" : "xem"}"`}>${isReview(j) ? "Xem &amp; duyệt" : "Xem"}</button>`);
      if (j.youtube_id && ["published", "scheduled", "done"].includes(j.status)) { for (let i = 0; i < acts.length; i++) acts[i] = acts[i].replace(/>Xem<\/button>$/, ">Chi tiết</button>"); acts.unshift(`<a class="btn small primary" href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener">▶ YouTube</a>`); }
      if (j.status === "queued") acts.push(`<button class="btn small" data-del="${e(id)}">Huỷ</button>`);
      if (["error", "cancelled"].includes(j.status) || stuck) {
        if (j.worker && j.local_id && !stuck) acts.push(`<button class="btn small" data-retry="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Thử lại trên máy đó</button>`);
        if (j.kind !== "crawl") acts.push(`<button class="btn small" data-move="${e(id)}">Giao máy khác</button>`);
      }
      // approved from here without opening the machine; paused apart: a paused video is made only once the other
      // channels have nothing waiting for that machine
      if (j.worker && j.local_id) {
        const off = live(j.worker) ? "" : "disabled";
        if (["script_review", "refs"].includes(j.status)) acts.push(`<button class="btn small primary" data-go="${e(id)}" data-act="${j.status === "script_review" ? "approve_script" : "refs_done"}" ${off}>Duyệt</button>`);
        if (["script_review", "refs", "waiting"].includes(j.status)) acts.push(j.later
          ? `<button class="btn small" data-go="${e(id)}" data-act="now" ${off}>▶ Tiếp tục</button>`
          : `<button class="btn small" data-go="${e(id)}" data-act="later" ${off} title="Máy làm video này sau khi các kênh khác hết video chờ">⏸ Pause</button>`);
      }
      if (["running", "waiting", "claimed", "script_review", "refs"].includes(j.status) && j.worker && j.local_id) acts.push(`<button class="btn small danger" data-cancel="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Huỷ</button>`);
      if (["published", "scheduled"].includes(j.status) && j.worker && j.local_id) acts.push(`<button class="btn small" data-cmt="${e(id)}" ${live(j.worker) ? "" : 'disabled title="Máy đang tắt"'}>Bình luận</button>`);
      if ([...GROUPS.done, ...GROUPS.bad].includes(j.status)) acts.push(`<button class="btn small" data-hide="${e(id)}" title="Chỉ ẩn dòng này trên portal; video vẫn nằm trên máy">Ẩn khỏi danh sách</button>`);
      if (boss() && j.worker && j.local_id && [...GROUPS.done, "review"].includes(j.status)) acts.push(`<button class="btn small" data-thumbs="${e(id)}" ${live(j.worker) ? "" : 'disabled title="Máy đang tắt"'}>🖼 Thumbnail</button>`);
      if (false) acts.push(`<button class="btn small" data-chart="${e(id)}" title="Lượt xem từng ngày và quốc gia xem video này">${icon("chart", "ic")} Biểu đồ</button>`);
      if (boss() && j.youtube_id && ["published", "scheduled"].includes(j.status)) acts.push(`<button class="btn small danger" data-ytrm="${e(id)}" title="Xoá hẳn video này khỏi kênh YouTube">Xoá khỏi YouTube</button>`);
      if (j.teaser) acts.push(`<a class="btn small" href="https://youtube.com/shorts/${e(j.teaser)}" target="_blank" rel="noopener" title="Shorts cắt từ video này">▶ Shorts</a>`);
      else if (j.youtube_id && j.worker && j.local_id && ["published", "scheduled"].includes(j.status) && cfgOf(H.channels[j.channel] || {}).format !== "short")
        acts.push(`<button class="btn small" data-teaser="${e(id)}" ${!live(j.worker) ? 'disabled title="Máy đang tắt"' : cutWhy(j.channel) ? `disabled title="${e(cutWhy(j.channel))}"` : ""} title="Cắt một Short từ video này và đăng kèm link về video">${icon("shorts", "ic")} Cắt Short</button>`);
      if (!j.hidden) {   // the lean set of the local app's rows: YouTube, what the video waits for, and a way to take it away
        // fewer words, not fewer jobs: what the video waits for (approve, post by hand, try again, another machine,
        // pause) and its chart stay, so nothing has to be done on the expert face
        const keep = acts.filter((a) => /data-(go|mdone|retry|move|chart)=/.test(a) || (/data-open=/.test(a) && (isReview(j) || quotaWait(j))));
        acts.length = 0;
        if (j.youtube_id && ["published", "scheduled", "done"].includes(j.status)) acts.push(`<a class="btn small primary" href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener">▶ YouTube</a>`);
        if (j.teaser && !(mode === "channel" && !hid && !find)) acts.push(`<a class="btn small" href="https://youtube.com/shorts/${e(j.teaser)}" target="_blank" rel="noopener" title="Shorts cắt từ video này">▶ Shorts</a>`);
        else if (!j.teaser && j.youtube_id && j.worker && j.local_id && ["published", "scheduled"].includes(j.status) && cfgOf(H.channels[j.channel] || {}).format !== "short")
          acts.push(`<button class="btn small" data-teaser="${e(id)}" ${!live(j.worker) ? 'disabled title="Máy đang tắt"' : cutWhy(j.channel) ? `disabled title="${e(cutWhy(j.channel))}"` : ""}>${icon("shorts", "ic")} Cắt Short</button>`);
        acts.push(...keep);
        if (boss() && j.worker && j.local_id && [...GROUPS.done, "review"].includes(j.status)) acts.push(`<button class="btn small" data-thumbs="${e(id)}" ${live(j.worker) ? "" : 'disabled title="Máy đang tắt"'}>🖼 Thumbnail</button>`);
        if (boss() && j.youtube_id && ["published", "scheduled"].includes(j.status)) acts.push(`<button class="btn small danger" data-ytrm="${e(id)}" title="Xoá hẳn video này khỏi kênh YouTube">Xoá</button>`);
        else if (j.status === "queued") acts.push(`<button class="btn small" data-del="${e(id)}">Huỷ</button>`);
        else if (["running", "waiting", "claimed", "script_review", "refs"].includes(j.status) && j.worker && j.local_id) acts.push(`<button class="btn small danger" data-cancel="${e(id)}" ${live(j.worker) ? "" : "disabled"}>Huỷ</button>`);
        else if ([...GROUPS.done, ...GROUPS.bad].includes(j.status)) acts.push(`<button class="btn small" data-hide="${e(id)}" title="Bỏ khỏi danh sách (video vẫn nằm trên máy)">Xoá</button>`);
      }
      if (j.hidden) acts.splice(0, acts.length, `<button class="btn small primary" data-show="${e(id)}" title="Đưa video này trở lại danh sách">Hiện lại</button>`);  // a hidden row has one thing to do
      const V = window.VFVoice, d = { t: name, c: chName };
      // her words, only when there is news: being made, waiting for the owner, stopped, just on air
      const line = !V?.balloon ? "" : kind === "run" ? [V.machineLine?.("work", { stage: j.stage, n: Math.round((+j.progress || 0) * 100) }, id), "quiet"]
        : kind === "review" ? [voice(j.status === "script_review" ? "scriptReview" : j.status === "refs" ? "refs" : "review", d, id), "ask"]
        : j.status === "error" ? [voice("failed", d, id), "bad"]
        : j.status === "published" && now() - (j.updated || 0) < 86400000 ? [voice("published", d, id), "good"] : "";
      const fuki = line && false ? V.balloon(line[0], line[1]) : "";   // no speech bubbles: the plain rows of the local app   // the simple face: no speech bubbles
      // on air: its picture on YouTube, played right here with a tap (in a window over the page, so the list
      // redrawing as other videos move on never stops it)
      const tv = simple() && j.youtube_id && GROUPS.done.includes(j.status) ? `<button type="button" class="vc-tv" data-play="${e(id)}" aria-label="Xem video ngay tại đây"><img src="https://i.ytimg.com/vi/${e(j.youtube_id)}/hqdefault.jpg" alt="" loading="lazy" onerror="this.parentNode.remove()" onload="if (this.naturalWidth <= 120) this.parentNode.remove()"><span class="vc-play" aria-hidden="true">▶</span></button>` : "";
      // a video on YouTube always shows its four numbers; "…" while they are being read
      const vs = j.youtube_id && H.vstats?.[j.youtube_id], onYt = j.youtube_id && ["published", "scheduled"].includes(j.status) && H.channels[j.channel]?.has_logins;
      const n4 = (ic, t, v) => `<span title="${t}">${icon(ic, "ic")} <b>${vs ? (v == null ? "—" : nf(v)) : "…"}</b></span>`;
      const nums = onYt || vs ? `<div class="vc-nums${vs ? "" : " loading"}" style="display:flex;gap:12px;flex-wrap:wrap;font-size:13px;margin:6px 0">${n4("eye", "Lượt xem", vs?.views)}${n4("like", "Lượt thích", vs?.likes)}${n4("comment", "Bình luận", vs?.comments)}${n4("share", "Lượt chia sẻ", vs?.shares)}</div>` : "";
      // on YouTube: the video on the left (its picture, played here with a tap), its numbers under it; the buttons on
      // the right; no speech bubble
      if (j.youtube_id && GROUPS.done.includes(j.status) && !j.hidden) {
        const pic = `<button type="button" class="vd-tv" data-play="${e(id)}" aria-label="Xem video ngay tại đây"><img src="https://i.ytimg.com/vi/${e(j.youtube_id)}/mqdefault.jpg" alt="" loading="lazy"><span class="vd-play" aria-hidden="true">▶</span></button>`;
        return `<article class="vcard vdone k-${kind}"><div class="vd-l">${pic}<div class="vd-meta"><div class="vc-who vd-who">${key ? "" : `<a href="${href("c", j.channel, "videos")}" title="${e(chName)}">${e(chName)}</a>`}${jobLabel(j)}${when}</div>
          <h3 class="vc-title" title="${e(name)}">${e(name)}</h3>${nums}</div></div><div class="vd-r">${acts.filter((a) => !a.includes("data-hide=")).map((a) => a.replace(">Xoá khỏi YouTube<", ">Xoá<").replace(">Ẩn khỏi danh sách<", ">Ẩn<")).join("")}</div></article>`;
      }
      return `<article class="vcard k-${kind}" style="${st}"${dp}><div class="vc-body">
        <div class="vc-who">${avatar(H.channels[j.channel] || {}, 28)}${key ? "" : `<a href="${href("c", j.channel, "videos")}" title="${e(chName)}">${e(chName)}</a>`}${when}</div>
        ${tv}<h3 class="vc-title" title="${e(name)}">${e(name)}</h3>${nums}${fuki}${j.error ? `<div class="${quotaWait(j) ? "muted" : "err"}" style="font-size:12px">${e(j.error.slice(0, 200))}</div>` : ""}${note(offWhy)}
        ${j.step && !foreign(j) && GROUPS.active.includes(j.status) ? `<div class="vstep" role="status">${e(j.step)}</div>` : ""}<div class="vc-bar" aria-hidden="true"><i></i></div></div>
        <div class="vc-side">${jobLabel(j)}${where}${twinNote}<div class="vc-acts">${acts.join("")}</div></div></article>`;
    };
    // the simple face: what is being made in view, the videos waiting folded under "Xem thêm"
    const fold = simple() && mode === "all" && !find && !hid ? list.filter(([, j]) => !["running", "uploading"].includes(j.status)) : [];
    const top = fold.length ? list.filter((x) => !fold.includes(x)) : list;
    // a channel's videos on the simple pages: in sections (being made, on air, failed), the state said once on the
    // section and not on every card; the finished and failed ones plain, without a picture behind each
    const secs = mode === "channel" && !hid && !find && (simple() || !H.filter.st || H.filter.st === "all");
    if (mode === "channel" && key) {
      const all = jobsOf(key).map(([, j]) => j), a = all.filter((j) => GROUPS.active.includes(j.status)).length, d = all.filter((j) => GROUPS.done.includes(j.status)).length;
      const set = (sel, t) => { const el = q(sel); if (el && el.textContent !== t) el.textContent = t; };
      set("#sp-n-act", String(a)); set("#sp-n-air", String(d)); set("#sp-vsum", `${a} đang làm · ${d} đã đăng · ${all.length} tất cả`);
    }
    const needs = (j) => isReview(j) || quotaWait(j) || j.status === "error";
    const SECS = [["need", "要対応", "Cần bạn", (j) => needs(j)], ["run", "作業中", "Đang làm", (j) => !needs(j) && [...GROUPS.active, ...GROUPS.review].includes(j.status)], ["done", "放送", "Đã đăng", (j) => GROUPS.done.includes(j.status)], ["bad", "失敗", "Đã huỷ", (j) => !needs(j) && GROUPS.bad.includes(j.status)]];
    // the Shorts cut from the channel's videos: a section of their own (upright pictures, each opening its Short),
    // after the videos that are on air
    // the Shorts cut from the channel's videos: a card of their own on the channel page, outside the video list -
    // one row that scrolls sideways, upright pictures, each opening its Short
    if (mode === "channel" && key) {
      const card = q("#sp-shorts"), row = q("#sp-shbox");
      if (card && row) {
        const items = jobsOf(key).filter(([, j]) => j.teaser && !j.hidden);
        const html = items.map(([, j]) => {
          const vs = H.vstats?.[j.teaser];
          return `<a class="shcard" href="https://youtube.com/shorts/${e(j.teaser)}" target="_blank" rel="noopener" title="Mở Shorts này trên YouTube"><span class="sh-pic"><img src="https://i.ytimg.com/vi/${e(j.teaser)}/oar2.jpg" alt="" loading="lazy" onerror="if (!this.dataset.b) { this.dataset.b = 1; this.src = 'https://i.ytimg.com/vi/${e(j.teaser)}/hqdefault.jpg'; }"><span class="sh-side${vs ? "" : " loading"}" ${vs ? "" : 'aria-label="Đang lấy số liệu"'}><span title="Lượt thích"><i>${icon("like", "ic")}</i>${vs ? nf(vs.likes) : "…"}</span><span title="Bình luận"><i>${icon("comment", "ic")}</i>${vs ? nf(vs.comments) : "…"}</span><span title="Lượt chia sẻ"><i>${icon("share", "ic")}</i>${vs ? (vs.shares == null ? "—" : nf(vs.shares)) : "…"}</span><span title="Lượt xem"><i>${icon("eye", "ic")}</i>${vs ? nf(vs.views) : "…"}</span></span></span><span class="sh-t">${e(jobName(j))}</span></a>`;
        }).join("");
        const wants = !!cfgOf(H.channels[key] || {}).shorts_teaser, shown = html || (wants ? '<div class="muted" style="padding:8px 0">Kênh chưa có Short nào. Mỗi video đăng xong sẽ tự có một Short ở đây.</div>' : "");
        card.hidden = !shown;
        if (row._html !== shown) { row._html = shown; row.innerHTML = shown; }
        const ul = q("#sp-upl"); if (ul) { const t = uploadLine(key); if (ul._t !== t) { ul._t = t; ul.innerHTML = t; } }
        const n = q("#sp-shn"); if (n) n.textContent = items.length ? String(items.length) : "";
      }
    }
    if (mode === "channel" && key) pulseInto(key);
    const secHtml = () => SECS.map(([k, jp, vn, sts]) => {
      const items = list.filter(([, j]) => sts(j));
      if (!items.length) return "";
      const pic = k === "done" && !noArt() ? '<img class="vsec-pic" src="/static/art/sticker/onair.webp" alt="" aria-hidden="true">' : "";
      return `<section class="vsec vsec-${k}"><h4 class="vsec-h">${pic}<span class="vsec-tag"><b lang="ja">${jp}</b>${vn}</span><small>${items.length}</small></h4><div class="vcards">${items.map(cardOf).join("")}</div></section>`;
    }).join("");
    // a channel's videos by their numbers on YouTube: which one has the most views, likes, comments. A plain ranked
    // list (place, title, the three numbers, the way to YouTube) instead of the cards; "Mới nhất" brings the cards back.
    const SORTS = [["", "Mới nhất"], ["views", "Lượt xem"], ["likes", "Lượt thích"], ["comments", "Bình luận"], ["shares", "Chia sẻ"]];
    const canSort = mode === "channel" && key && !hid && H.channels[key]?.has_logins;
    const sortKey = canSort ? H.vsort || "" : "";
    const sortBar = canSort ? `<div class="vsort" role="group" aria-label="Sắp xếp video"><span class="vsort-l">${icon("sort", "ic")} Sắp xếp</span>${SORTS.map(([k, t]) => `<button type="button" class="vsort-b" data-vsort="${k}" aria-pressed="${k === sortKey}">${t}</button>`).join("")}</div>` : "";
    const ranked = () => {
      if (!H.vstats || !H.vstatsGot?.[key]) return '<div class="muted ld-tag" role="status" style="padding:8px 0">Đang lấy số liệu từ YouTube…</div>';
      const rows = jobsOf(key).map(([id, j]) => [id, j, H.vstats[j.youtube_id]]).filter(([, j, vs]) => j.youtube_id && vs && !j.hidden).sort((a, b) => (b[2][sortKey] || 0) - (a[2][sortKey] || 0));
      if (!rows.length) return '<div class="muted" style="padding:8px 0">Chưa có video nào của kênh trên YouTube.</div>';
      const cell = (k, ic, title, vs) => `<span class="vr-n${k === sortKey ? " on" : ""}" title="${title}">${icon(ic, "ic")}<b>${nf(vs[k] || 0)}</b></span>`;
      return `<ol class="vrank">${rows.map(([id, j, vs], i) => `<li class="vr${i < 3 ? " top" : ""}"><span class="vr-i">${i + 1}</span><a class="vr-pic" href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true"><img src="https://i.ytimg.com/vi/${e(j.youtube_id)}/mqdefault.jpg" alt="" loading="lazy" onerror="this.style.visibility='hidden'"></a>
        <div class="vr-b"><a class="vr-t" href="https://youtu.be/${e(j.youtube_id)}" target="_blank" rel="noopener" title="${e(jobName(j))}">${e(jobName(j))}</a><div class="vr-nums">${cell("views", "eye", "Lượt xem", vs)}${cell("likes", "like", "Lượt thích", vs)}${cell("comments", "comment", "Bình luận", vs)}${cell("shares", "share", "Lượt chia sẻ", vs)}<span class="vr-when muted">${ago(j.updated || j.created)}</span></div></div></li>`).join("")}</ol>`;
    };
    const raw = sortBar + (sortKey ? ranked() : secs ? secHtml() : (top.length ? `<div class="vcards">${top.map(cardOf).join("")}</div>` : '<div class="vcards"></div><div class="muted" style="padding:6px 0">Chưa có video nào đang chạy.</div>')
      + (fold.length ? `<details class="sp-more"${H.moreOpen ? " open" : ""}><summary>Xem thêm ${fold.length} video đang chờ</summary><div class="vcards">${fold.map(cardOf).join("")}</div></details>` : ""));
    if (!box._moreBound) { box._moreBound = true; box.addEventListener("toggle", (ev) => { if (ev.target.matches?.(".sp-more")) H.moreOpen = ev.target.open; }, true); }
    // the moving edges keep their place in time when the list is drawn again; a list that did not change is left alone
    const said = {}; notes.forEach((n) => { said[n] = (said[n] || 0) + 1; });
    const shared = Object.keys(said).filter((n) => said[n] >= 3);
    const html = shared.map((n) => n.replace('class="job-off"', 'class="job-off job-off-all"').replace(/<\/div>$/, ` <span class="muted">· ${said[n]} video</span></div>`)).join("")
      + raw.replace(/\x01(\d+)\x01/g, (_, i) => (shared.includes(notes[i]) ? "" : notes[i]));
    box.style.setProperty("--t", `${(-((Date.now() / 1000) % 3600)).toFixed(2)}s`);
    if (box._html !== html || !box.querySelector(".vcards, .vrank, .ld-tag")) box.innerHTML = html;
    box._html = html;
    const moved = box.querySelectorAll(".vcard[data-p]");
    if (moved.length) { void box.offsetWidth; moved.forEach((el) => { el.style.setProperty("--p", el.dataset.p); el.removeAttribute("data-p"); }); }
    if (held) [...box.querySelectorAll("button")].find((b) => b.dataset[held[0]] === held[1])?.focus({ preventScroll: true });
    box.onclick = (ev) => {
      const t = ev.target.closest("button"); if (!t) return;
      if (t.dataset.vsort != null) { H.vsort = t.dataset.vsort; box._html = ""; return void drawJobList(box); }
      if (t.dataset.chart) return void chartBox(H.jobs[t.dataset.chart]);
      if (t.dataset.teaser) { const j = H.jobs[t.dataset.teaser]; if (!j) return;
        const why = cutWhy(j.channel); if (why) return void say(why, true);
        return void sure(`Cắt một Short từ “${jobName(j)}” và đăng lên kênh (kèm link về video)?`, "Cắt và đăng Short").then((y) => y && run(async () => {
          t.disabled = true;
          try { await R().ask(j.worker, `/api/videos/${j.local_id}/teaser`, "POST", {}, 60000); const at = now(); await R().rest("PATCH", `channels/${j.channel}/short_cuts`, { [at]: true }).catch(() => {}); ((H.channels[j.channel] ||= {}).short_cuts ||= {})[at] = true; }
          catch (err) { throw new Error(/404|Not Found/i.test(err.message || "") ? "Máy chưa có bản mới để cắt Short lại (cần build)." : err.message); }
        }, "Máy đang cắt Short (vài phút). Xong sẽ hiện ở hàng Shorts.")); }
      if (t.dataset.play) return void playYT(H.jobs[t.dataset.play]);
      if (t.dataset.thumbs) return void thumbsBox(H.jobs[t.dataset.thumbs]);
      // put up by hand in YouTube Studio: its link makes the machine take the video as published and stop uploading it
      if (t.dataset.mdone) { const j = H.jobs[t.dataset.mdone]; if (!j) return;
        return void dialog(e(`Dán link YouTube của “${jobName(j).slice(0, 80)}” bạn vừa đăng tay. Máy ghi nhận video đã lên và không tự đăng lại nữa.`), "Xác nhận đã đăng", false, true, "").then((url) => url && run(async () => {
          try { await R().ask(j.worker, `/api/videos/${j.local_id}/manual_done`, "POST", { url: url.trim() }, 60000); }
          catch (err) { throw new Error(/404|Not Found/i.test(err.message || "") ? "Máy chưa có bản mới để ghi nhận đăng tay (cần build)." : err.message); }
        }, "Đã ghi nhận: video đã lên YouTube, máy không tự đăng lại nữa.")); }
      const id = t.dataset.open || t.dataset.go || t.dataset.del || t.dataset.retry || t.dataset.move || t.dataset.cancel || t.dataset.hide || t.dataset.show || t.dataset.cmt || t.dataset.ytrm, j = H.jobs[id];
      if (!j) return;
      if (t.dataset.cmt) return commentsBox(j);
      if (t.dataset.open) return void enterMachine(j.worker, quotaWait(j) ? `${j.local_id}/up` : j.local_id, quotaWait(j) ? " để lấy tiêu đề, mô tả, từ khoá, tải video và thumbnail rồi đăng tay trên YouTube Studio" : "");
      if (t.dataset.go) {
        const a = t.dataset.act;
        return run(() => R().ask(j.worker, `/api/videos/${j.local_id}/${a}`, "POST", {}),
          a === "now" ? "Đã bỏ tạm dừng." : a === "later" ? "Đã tạm dừng: máy làm video này sau khi các kênh khác hết video chờ." : "Đã duyệt.");
      }
      // cancelling a waiting video removes it for good: asked first, by name, with "keep it" as the answer under the cursor
      if (t.dataset.del) return sure(`Huỷ video “${jobName(j).slice(0, 80)}”? Video đang chờ này sẽ bị xoá khỏi hàng đợi và không lấy lại được.`, "Huỷ video").then((y) => y && run(() => R().rest("DELETE", `hub/jobs/${id}`), "Đã huỷ video."));
      if (t.dataset.hide) return hideJobs([id]);
      // the video taken off YouTube for good (Admin tổng), then the card hidden from the list
      if (t.dataset.ytrm) return sure(`Xoá VĨNH VIỄN video “${jobName(j).slice(0, 80)}” khỏi YouTube?

Lượt xem, bình luận và đường link của video mất hẳn, không khôi phục được.`, "Xoá khỏi YouTube", true, "Không, giữ lại").then((y) => y && run(async () => {
        const res = await R().fn("linkVideoDelete", { channel: j.channel, ids: [j.youtube_id] });
        if (res.failed?.length) throw new Error(`Chưa xoá được: ${res.failed[0].error}`);
        await R().rest("PATCH", `hub/jobs/${id}`, { status: "cancelled", error: "Đã xoá khỏi YouTube", updated: now() }).catch(() => {});
        await setHidden([id], true).catch(() => {});
      }, "Đã xoá video khỏi YouTube."));
      if (t.dataset.show) return run(() => setHidden([id], false), "Đã hiện lại video.");
      if (t.dataset.retry) return run(() => R().ask(j.worker, `/api/videos/${j.local_id}/retry`, "POST", {}), "Máy đó làm lại video (giữ phần đã xong).");
      if (t.dataset.cancel) {
        // a video going fine is not something to throw away by a slip of the finger: said plainly, "keep it" first
        const fine = !j.error && live(j.worker), worked = workedTxt(j);
        const ask = fine
          ? `Video “${jobName(j).slice(0, 80)}” đang chạy bình thường${worked ? ` (máy đã làm ${worked})` : ""}, không có lỗi gì.
Huỷ là dừng hẳn và bỏ phần máy đang làm dở. Bạn chắc chắn muốn huỷ?`
          : `Huỷ video “${jobName(j).slice(0, 80)}” trên máy ${wname(j.worker)}? Máy dừng làm video này; phần đã làm vẫn nằm trên máy.`;
        return sure(ask, fine ? "Vẫn huỷ" : "Huỷ video", true, "Không, để máy làm tiếp").then((y) => y && run(() => R().ask(j.worker, `/api/videos/${j.local_id}/cancel`, "POST", {}), "Đã gửi lệnh huỷ."));
      }
      if (t.dataset.move) return (async () => {
        // the machine holding it is only off, not gone: when it comes back it will carry on with its own copy
        const half = ["running", "waiting", "uploading"].includes(j.status);
        if (half && !(await sure(`Giao “${jobName(j).slice(0, 80)}” cho máy khác làm lại từ đầu?\nMáy ${wname(j.worker)} đang giữ bản làm dở. Nếu máy đó bật lại, nó có thể làm tiếp bản của nó và ra hai video: khi ấy hãy huỷ một bản.`, "Giao máy khác", false))) return;
        return run(async () => {
        const r = await R().rest("POST", "hub/jobs", { channel: j.channel, q: j.channel, topic: j.topic || "", notes: j.notes || "", kind: j.kind || "video", status: "queued", by: "portal", created: now(), updated: now(), ...(j.source ? { source: j.source } : {}), ...(j.episode ? { episode: j.episode } : {}) });
        await R().rest("PATCH", `hub/jobs/${id}`, { moved: r.name }); qbump();
      }, "Đã đưa lại vào hàng đợi chung."); })();
    };
  }
  // ---------------------------------------------------------------- the waiting line, put in order by hand
  // The videos that wait, in the order machines will take them (the same rule as the worker's hub.turn_key: the ones
  // placed by hand first, then channel by channel in turn). Dragging one to a place fixes it and everything above it
  // in the order shown; what is below keeps taking turns by itself. Arrow keys on the handle do the same.
  const DEMO = {};  // made-up waiting videos for a rehearsal (address ends in ?demo=turns): shown, never written
  const waitJob = (id) => H.jobs[id] || DEMO[id];
  const turnOrder = () => {
    const left = new Map([...[...jobsOf(), ...othersJobs()].filter(([, j]) => j.status === "queued" && !j.worker && !j.hidden), ...Object.entries(DEMO)]), served = { ...(H.served || {}) }, out = [];
    const key = (j) => { const p = +j.prio || 0; return p > 0 ? [0, -p, 0, j.created || 0] : p < 0 ? [2, 0, 0, j.created || 0] : [1, 0, +served[j.channel] || 0, j.created || 0]; };
    const less = (x, y) => { for (let i = 0; i < 4; i++) if (x[i] !== y[i]) return x[i] < y[i]; return false; };
    for (let t = now(); left.size; t++) {
      let best = null, bk = null;
      for (const [id, j] of left) { const k = key(j); if (best === null || less(k, bk)) { best = id; bk = k; } }
      out.push([best, left.get(best)]); served[left.get(best).channel] = t; left.delete(best);
    }
    return out;
  };
  async function setTurns(ids, upto) {  // the first upto+1 videos, in this order, are placed by hand
    const base = now(), ch = ids.slice(0, upto + 1).map((id, i) => [id, base + (upto - i)]).filter(([id]) => waitJob(id) && !foreign(waitJob(id)));  // another channel's video is not mine to place
    ch.forEach(([id, p]) => { waitJob(id).prio = p; });
    drawTurns(); qa("[data-jobs]").forEach((box) => drawJobList(box)); qa("[data-factory]").forEach((box) => { const p = box.querySelector("[data-pile]"); if (p) p._html = ""; drawFactory(box); });
    const real = ch.filter(([id]) => !id.startsWith("demo-"));
    try { for (let i = 0; i < real.length; i += 4) await Promise.all(real.slice(i, i + 4).map(([id, p]) => R().rest("PATCH", `hub/jobs/${id}`, { prio: p, updated: now() }))); say("Đã đổi thứ tự làm."); }
    catch (err) { say(err.message || "Chưa đổi được thứ tự. Thử lại sau ít phút.", true); }
  }
  // the empty right side of a waiting row: the channel's own character (2B, masked, for another channel's video)
  // Pictures drawn lying down (from the studio's own set). For each, two crops as parts of the picture: for the panel beside
  // the waiting line, then for the wide window in a row: [the point kept in the middle x, y, how much of the picture's width fills the frame].
  const LIE = { "al-amagi": [.52, .41, .55, .47, .45, .45], "al-yorktownii": [.45, .42, .6, .45, .42, .5], "al-friedrichdergrosse-2": [.55, .48, .62, .55, .48, .5],
    "al-prinzeugen-2": [.43, .47, .7, .45, .45, .5], "al-taihou-3": [.5, .5, .6, .47, .48, .45], "al-grafzeppelin": [.52, .43, .55, .45, .5, .5] };
  const LIE_POOL = Object.keys(LIE).filter((k) => k !== "al-grafzeppelin");  // she, in black, is kept for another channel's video
  // every channel has its own picture, always the same one; [the picture's <img>, the channel's colour]
  const artPool = (theme) => { const p = mediaList(theme, "anh").filter((m) => m.kind !== "clip"); return p.length ? p : mediaDefault(theme, "anh"); };
  // The pictures of a list of videos: each keeps the one it had, unless one of the few cards just above has the same; then
  // the next picture of the theme that none of them has. A small theme (few pictures) still never shows two alike side by side.
  const picOf = new Map();
  const givePics = (list) => {
    const look = document.documentElement.dataset.show, theme = ["full", "calm", "funny"].includes(look) ? look : "full", pool = artPool(theme).map((m) => m.src);
    if (pool.length < 2) return;
    const near = Math.min(pool.length - 1, 3), recent = [];
    for (const [id, j] of list) {
      if (foreign(j) && theme === "full") { recent.push(""); continue; }
      let at = pool.indexOf(picOf.get(id));
      if (at < 0) { let h = 7; for (const ch of String(id)) h = (h * 31 + ch.charCodeAt(0)) >>> 0; at = h % pool.length; }
      for (let n = 0; n < pool.length && recent.slice(-near).includes(pool[at]); n++) at = (at + 1) % pool.length;
      picOf.set(id, pool[at]); recent.push(pool[at]);
    }
  };
  const artOf = (j, row = false, vid = "") => {
    const x = foreign(j), col = x ? "#94a3b8" : window.VFPageArt?.hostOf?.(j.channel || "x")?.color || "";
    const look = document.documentElement.dataset.show, theme = ["full", "calm", "funny"].includes(look) ? look : "full";
    const pool = artPool(theme);
    // the same picture for the same video (or channel); another channel's video in セクシー keeps the masked stranger
    const key = vid || (x ? "x" : j.channel || "x");
    let h = 7; for (const ch of String(key)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const given = vid && picOf.get(vid), mine_ = given && pool.find((m) => m.src === given);   // the picture the list gave it (no two neighbours alike)
    const pick = x && theme === "full" ? { src: "/static/art/waifu/al-grafzeppelin.webp" } : mine_ || pool[h % pool.length] || { src: "/static/art/waifu/al-amagi.webp" };
    const lie = /\/static\/art\/waifu\/([\w-]+)\.webp$/.exec(pick.src)?.[1], crop = LIE[lie];
    const [cx, cy, w] = crop ? crop.slice(row ? 3 : 0) : [0.5, 0.42, 0.75];
    return [`<img class="lie" src="${e(pick.src)}" alt="" decoding="sync" style="--cx:${cx};--cy:${cy};--w:${w}">`, col];
  };

  // one picture in a panel beside the waiting line: the channel of the video that is next
  const turnArt = (j) => { const [img, col] = artOf(j); return `<span class="turn-art" aria-hidden="true" style="${col ? `--muse:${e(col)}` : ""}"><span class="turn-art-bg">${img}</span>${img}<i class="turn-chip">つぎ · NEXT</i></span>`; };
  // How far a video is on its way, 0..100, over the six steps of the storyboard (script, voice, pictures, edit, review, on air).
  const SB_AT = { download: 0, transcribe: 0, translate: 0, research: 0, script: 0, voice: 1, images: 2, sheets: 2, clips: 2, thumbnail: 3, sound: 3, render: 3, check: 3 };
  const jobPct = (j) => {
    const s = j.status, at = SB_AT[j.stage] ?? 0, part = Math.max(0, Math.min(1, +j.progress || 0));
    const n = s === "running" || s === "error" ? at + (s === "running" ? part : 0) : { script_review: 1, refs: 2.5, review: 4.5, uploading: 5.5, scheduled: 6, published: 6, done: 6 }[s] || 0;
    return Math.round((n / 6) * 100);
  };
  // A card's picture: she is in colour as far as the video has got and in black and white beyond (the edge is soft), with a sticker
  // for where the video is and, once it has started, a big number for how far. [html, kind, colour, how far now, how far last time]
  const STK = { handoff: ["引継", "CHỜ LÀM TIẾP"], queued: ["待機", "CHỜ MÁY"], claimed: ["受付", "MÁY NHẬN"], waiting: ["順番", "ĐỢI LƯỢT"], running: ["作業中", "ĐANG LÀM"], uploading: ["送信", "ĐANG ĐĂNG"],
    script_review: ["確認", "DUYỆT KỊCH BẢN"], refs: ["確認", "CHỌN ẢNH"], review: ["確認", "CHỜ DUYỆT"], scheduled: ["予約", "HẸN GIỜ"], published: ["放送", "ĐÃ ĐĂNG"],
    done: ["完成", "XONG"], error: ["エラー", "LỖI"], cancelled: ["中止", "ĐÃ HUỶ"] };
  const lastP = {};  // how far each video was the last time its card was drawn: the colour then glides to the new place
  const vcArt = (j, id) => {
    // being made: the number (and the colour) is the machine's own progress on the step in hand, the same as its badge says
    const run = ["running", "uploading"].includes(j.status) && j.progress != null;
    const [img, col] = artOf(j, false, id), p = run ? Math.max(0, Math.min(100, Math.round((+j.progress || 0) * 100))) : jobPct(j), was = lastP[id] ?? p; lastP[id] = p;
    const kind = ["error", "cancelled"].includes(j.status) ? "err" : isReview(j) ? "review" : ["running", "uploading"].includes(j.status) ? "run" : p >= 100 ? "done" : "idle";
    const [jp, vn] = STK[j.status] || ["", String(j.status || "")];
    return [`<div class="vc-art" aria-hidden="true"><span class="vc-l b">${img}</span><span class="vc-l g">${img}</span><span class="vc-l c">${img}</span></div><span class="vc-stk" aria-hidden="true">${jp ? `<b lang="ja">${jp}</b>` : ""}${e(vn)}</span>${kind === "run" ? `<span class="vc-pct" aria-hidden="true">${p}<small>%</small></span>` : ""}`, kind, col, p, was];
  };
  function drawTurns() {
    const box = q("#turns"); if (!box || box.dataset.drag) return;  // never redrawn under the finger
    const list = turnOrder(), had = document.activeElement?.closest?.("#turns li")?.dataset.id;
    // the videos a machine already took: first in the line, in the order the machines make them, sealed with a key (a
    // machine makes its own line in its own order: they cannot be moved from here)
    // (a video being made is not "next" any more: it is on the line below, not here)
    const taken = byTurn([...jobsOf(), ...othersJobs()].filter(([, j]) => j.worker && ["claimed", "waiting"].includes(j.status))), off = taken.length;
    box.hidden = !list.length && !off; if (box.hidden) { box.innerHTML = ""; return; }
    // a big padlock, hung on the chain that runs across the row: the line of a machine, not to be moved from here
    // a big padlock where the two chains cross: the line of a machine, not to be moved from here
    const KEY = '<svg viewBox="0 0 80 92" class="turn-lockbig" aria-hidden="true"><defs><linearGradient id="lkS" x1="0" x2="1"><stop offset="0" stop-color="#6b7280"/><stop offset=".35" stop-color="#f3f4f6"/><stop offset=".6" stop-color="#9ca3af"/><stop offset="1" stop-color="#4b5563"/></linearGradient><linearGradient id="lkB" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe9a3"/><stop offset=".45" stop-color="#f5b82e"/><stop offset="1" stop-color="#b7791f"/></linearGradient><radialGradient id="lkH" cx=".5" cy=".4" r=".6"><stop offset="0" stop-color="#3b2a10"/><stop offset="1" stop-color="#111"/></radialGradient></defs><path d="M22 40 V26 a18 18 0 0 1 36 0 V40" fill="none" stroke="#111" stroke-width="13" stroke-linecap="round"/><path d="M22 40 V26 a18 18 0 0 1 36 0 V40" fill="none" stroke="url(#lkS)" stroke-width="8" stroke-linecap="round"/><path d="M27 30 a13 13 0 0 1 10 -15" fill="none" stroke="#fff" stroke-opacity=".8" stroke-width="2.2" stroke-linecap="round"/><rect x="7" y="36" width="66" height="50" rx="11" fill="url(#lkB)" stroke="#111" stroke-width="4"/><rect x="12" y="41" width="56" height="9" rx="4.5" fill="#fff" fill-opacity=".5"/><rect x="9" y="74" width="62" height="10" rx="5" fill="#8a5a12" fill-opacity=".35"/><circle cx="15" cy="78" r="2.4" fill="#7c4a0a"/><circle cx="65" cy="78" r="2.4" fill="#7c4a0a"/><circle cx="15" cy="45" r="2.4" fill="#fff6" /><circle cx="65" cy="45" r="2.4" fill="#fff6"/><circle cx="40" cy="59" r="8" fill="url(#lkH)" stroke="#5c3a06" stroke-width="2"/><path d="M36.5 62 h7 l-1.8 12 h-3.4z" fill="#111"/><path d="M66 18 l2.2 5 5 2.2 -5 2.2 -2.2 5 -2.2 -5 -5 -2.2 5 -2.2z" fill="#fff"/></svg>';
    const CHAINS = '<svg class="turn-chains" viewBox="0 0 440 104" width="440" height="104" aria-hidden="true"><defs><linearGradient id="cgR" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset=".3" stop-color="#cfd5de"/><stop offset=".62" stop-color="#7b8494"/><stop offset="1" stop-color="#3a404b"/></linearGradient><linearGradient id="cgS" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f4f6f9"/><stop offset=".5" stop-color="#9aa3b1"/><stop offset="1" stop-color="#454b57"/></linearGradient><filter id="cgB" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="3"/></filter><clipPath id="cgO"><rect x="0" y="0" width="440" height="20"/><rect x="0" y="84" width="440" height="20"/></clipPath><clipPath id="cgI"><rect x="0" y="20" width="440" height="64"/></clipPath></defs><g clip-path="url(#cgO)" style="filter:brightness(.42)"><g transform="translate(395.5 10.0) rotate(33.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(416.5 24.0) rotate(33.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(55.0 3.0) rotate(146.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(34.0 17.0) rotate(146.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(13.0 31.0) rotate(146.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(44.5 94.0) rotate(-146.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(23.5 80.0) rotate(-146.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(385.0 101.0) rotate(-33.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(406.0 87.0) rotate(-33.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(427.0 73.0) rotate(-33.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(385.0 3.0) rotate(33.7)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(406.0 17.0) rotate(33.7)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(427.0 31.0) rotate(33.7)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(44.5 10.0) rotate(146.3)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(23.5 24.0) rotate(146.3)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(55.0 101.0) rotate(-146.3)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(34.0 87.0) rotate(-146.3)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(13.0 73.0) rotate(-146.3)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(395.5 94.0) rotate(-33.7)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(416.5 80.0) rotate(-33.7)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g></g><g clip-path="url(#cgI)" filter="url(#cgB)" opacity=".7" transform="translate(3 6)"><path d="M55.0 101.0 Q220.0 61.0 385.0 3.0" fill="none" stroke="#000" stroke-width="13"/><path d="M55.0 3.0 Q220.0 61.0 385.0 101.0" fill="none" stroke="#000" stroke-width="13"/></g><g transform="translate(55.0 3.0) rotate(19.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(79.8 11.6) rotate(18.8)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(104.5 20.0) rotate(18.4)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(129.2 28.2) rotate(18.0)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(154.0 36.2) rotate(17.6)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(178.8 44.0) rotate(17.1)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(203.5 51.6) rotate(16.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(228.2 58.9) rotate(16.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(253.0 66.1) rotate(15.9)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(277.8 73.1) rotate(15.4)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(302.5 79.9) rotate(15.0)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(327.2 86.4) rotate(14.5)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(352.0 92.8) rotate(14.1)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(376.8 99.0) rotate(13.9)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(67.4 7.3) rotate(19.1)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(92.1 15.8) rotate(18.6)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(116.9 24.1) rotate(18.2)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(141.6 32.2) rotate(17.8)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(166.4 40.1) rotate(17.4)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(191.1 47.8) rotate(16.9)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(215.9 55.3) rotate(16.5)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(240.6 62.6) rotate(16.1)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(265.4 69.6) rotate(15.6)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(290.1 76.5) rotate(15.2)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(314.9 83.2) rotate(14.8)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(339.6 89.7) rotate(14.3)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(364.4 95.9) rotate(13.9)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(67.4 98.0) rotate(-14.0)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(92.1 91.8) rotate(-14.4)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(116.9 85.4) rotate(-14.8)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(141.6 78.8) rotate(-15.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(166.4 71.9) rotate(-15.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(191.1 64.9) rotate(-16.1)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(215.9 57.7) rotate(-16.6)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(240.6 50.3) rotate(-17.0)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(265.4 42.7) rotate(-17.4)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(290.1 34.9) rotate(-17.9)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(314.9 26.8) rotate(-18.3)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(339.6 18.6) rotate(-18.7)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(364.4 10.2) rotate(-19.1)"><ellipse rx="10.5" ry="6.6" fill="none" stroke="#07070a" stroke-width="6"/><ellipse rx="10.5" ry="6.6" fill="none" stroke="url(#cgR)" stroke-width="3.8"/><path d="M-6 -4.6 Q0 -7.4 6 -4.6" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width="1.2" stroke-linecap="round"/></g><g transform="translate(55.0 101.0) rotate(-13.7)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(79.8 94.9) rotate(-14.2)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(104.5 88.6) rotate(-14.6)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(129.2 82.1) rotate(-15.1)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(154.0 75.4) rotate(-15.5)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(178.8 68.5) rotate(-15.9)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(203.5 61.4) rotate(-16.4)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(228.2 54.0) rotate(-16.8)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(253.0 46.5) rotate(-17.2)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(277.8 38.8) rotate(-17.6)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(302.5 30.9) rotate(-18.1)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(327.2 22.7) rotate(-18.5)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(352.0 14.4) rotate(-18.9)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g><g transform="translate(376.8 5.9) rotate(-19.1)"><rect x="-12" y="-3.2" width="24" height="6.4" rx="3.2" fill="url(#cgS)" stroke="#07070a" stroke-width="1.8"/><path d="M-8 -1.4 H8" stroke="#fff" stroke-opacity=".75" stroke-width="1" stroke-linecap="round"/></g></svg>';   // two chains crossed over the card and looped round its edges (the back of each loop shows past the edge)
    const takenRow = ([id, j], i) => { const run = ["running", "uploading"].includes(j.status), x = foreign(j);
      return `<li data-id="${e(id)}" class="turn-taken ${run ? "run" : ""}" title="${run ? "Máy đang làm video này" : "Máy đã nhận video này vào hàng đợi riêng của máy: không đổi chỗ được"}">${CHAINS}<span class="turn-n" aria-hidden="true">${i + 1}</span>${x ? xAvatar(26) : avatar(H.channels[j.channel] || {}, 26)}<span class="turn-t"><b>${x ? X_NAME : e(jobName(j))}</b><small>${x ? "Kênh khác" : e(H.channels[j.channel]?.name || j.channel || "")}</small></span><span class="turn-seal"><b lang="ja">${run ? "作業中" : "受付済"}</b><i>${run ? `Đang làm${j.progress != null ? ` ${Math.round((+j.progress || 0) * 100)}%` : ""}` : "Máy đã nhận"} · ${e(wname(j.worker))}</i></span></li>`; };
    box.innerHTML = `<div class="head"><h2 style="margin:0">Thứ tự làm tiếp <span class="badge">${off ? `${off} máy đã nhận · ` : ""}${list.length} video chờ</span></h2>${list.some(([, j]) => j.prio) ? '<button type="button" class="btn small" id="turns-auto" title="Bỏ mọi chỗ đã xếp tay: các kênh lại thay phiên nhau">↺ Về thứ tự tự động</button>' : ""}</div>
      <div class="muted" style="margin-bottom:10px">${off ? "Video bị xích: máy đã nhận vào hàng đợi riêng của máy (受付済), không đổi chỗ được. " : ""}${list.length ? "Bấm <b>▲ ▼</b> để đổi chỗ các video chờ (<b>⤒</b>: lên đầu), hoặc kéo <b>≡</b>." : ""}</div>
      <div class="turns-wrap"><div class="turns-col">${off ? `<ol class="turns turns-locked">${taken.map(takenRow).join("")}</ol>` : ""}<ol class="turns turns-free">${list.map(([id, j], i0) => { const i = i0 + off; return ( foreign(j) ? `<li data-id="${e(id)}" class="x-turn"><span class="turn-lock" aria-hidden="true">🔒</span><span class="turn-n" aria-hidden="true">${i + 1}</span>${xAvatar(26)}<span class="turn-t"><b>${X_NAME}</b><small>Kênh khác</small></span></li>` : `<li data-id="${e(id)}" class="${j.prio > 0 ? "hand" : ""}"><button type="button" class="turn-grip" aria-label="Đổi chỗ “${e(jobName(j).slice(0, 60))}”, đang ở vị trí ${i + 1}: kéo, hoặc bấm mũi tên lên, xuống" title="Kéo để đổi chỗ">≡</button><span class="turn-n" aria-hidden="true">${i + 1}</span>${avatar(H.channels[j.channel] || {}, 26)}<span class="turn-t"><b>${e(jobName(j))}</b><small>${e(H.channels[j.channel]?.name || j.channel || "")}</small></span><span class="turn-mv"><button type="button" data-mv="-1" ${i0 ? "" : "disabled"} aria-label="Lên một bậc" title="Lên một bậc">▲</button><button type="button" data-mv="1" ${i0 < list.length - 1 ? "" : "disabled"} aria-label="Xuống một bậc" title="Xuống một bậc">▼</button>${i0 > 1 ? '<button type="button" data-mv="top" aria-label="Lên đầu" title="Lên đầu">⤒</button>' : ""}</span></li>`); }).join("")}</ol></div>${turnArt((list[0] || taken[0])[1])}</div>`;
    const ol = box.querySelector("ol.turns-free"), ids = () => [...ol.children].map((li) => li.dataset.id), before = ids().join();
    const renumber = () => [...ol.children].forEach((li, i) => { li.querySelector(".turn-n").textContent = i + 1 + off; });
    if (had) ol.querySelector(`li[data-id="${CSS.escape(had)}"] .turn-grip`)?.focus({ preventScroll: true });
    q("#turns-auto")?.addEventListener("click", async () => {
      const set = jobsOf().filter(([, j]) => j.status === "queued" && j.prio); Object.values(DEMO).forEach((j) => { delete j.prio; });
      set.forEach(([, j]) => { delete j.prio; }); drawTurns(); qa("[data-jobs]").forEach((b) => drawJobList(b));
      try { for (let i = 0; i < set.length; i += 4) await Promise.all(set.slice(i, i + 4).map(([id]) => R().rest("PATCH", `hub/jobs/${id}`, { prio: null, updated: now() }))); say("Các kênh lại thay phiên nhau."); }
      catch (err) { say(err.message || "Chưa đổi được. Thử lại sau ít phút.", true); }
    });
    // one tap: up, down, to the top (dragging is hard on a phone)
    ol.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-mv]"); if (!b || b.disabled) return;
      const li = b.closest("li"), d = b.dataset.mv;
      if (d === "top") ol.prepend(li);
      else { const other = d === "-1" ? li.previousElementSibling : li.nextElementSibling; if (!other) return; if (d === "-1") other.before(li); else other.after(li); }
      const now_ = ids(); setTurns(now_, now_.indexOf(li.dataset.id));
    });
    ol.addEventListener("keydown", (ev) => {
      const li = ev.target.closest(".turn-grip")?.parentElement; if (!li || !["ArrowUp", "ArrowDown"].includes(ev.key)) return;
      ev.preventDefault();
      const other = ev.key === "ArrowUp" ? li.previousElementSibling : li.nextElementSibling; if (!other) return;
      if (ev.key === "ArrowUp") other.before(li); else other.after(li);
      const now_ = ids(); setTurns(now_, now_.indexOf(li.dataset.id));
    });
    ol.addEventListener("pointerdown", (ev) => {
      const grip = ev.target.closest(".turn-grip"); if (!grip || (ev.pointerType === "mouse" && ev.button !== 0)) return;
      const li = grip.parentElement; ev.preventDefault();
      box.dataset.drag = "1"; li.classList.add("drag"); try { grip.setPointerCapture(ev.pointerId); } catch {}
      const move = (m) => {
        const y = m.clientY, prev = li.previousElementSibling, next = li.nextElementSibling;
        if (prev && y < prev.getBoundingClientRect().top + prev.offsetHeight / 2) { prev.before(li); renumber(); }
        else if (next && y > next.getBoundingClientRect().top + next.offsetHeight / 2) { next.after(li); renumber(); }
        const edge = 70; if (y < edge) scrollBy(0, -12); else if (y > innerHeight - edge) scrollBy(0, 12);  // a long line scrolls under the finger
      };
      const end = () => {
        grip.removeEventListener("pointermove", move); grip.removeEventListener("pointerup", end); grip.removeEventListener("pointercancel", end);
        li.classList.remove("drag"); delete box.dataset.drag;
        const now_ = ids(); if (now_.join() !== before) setTurns(now_, now_.indexOf(li.dataset.id)); else drawTurns();
      };
      grip.addEventListener("pointermove", move); grip.addEventListener("pointerup", end); grip.addEventListener("pointercancel", end);
    });
  }
  // ---------------------------------------------------------------- the queue: what waits, and the pipeline machine by machine
  // Two parts. "Chưa vào dây chuyền": the videos nobody has started, those a machine has already taken (it makes them
  // next, in its own order) and the shared line (put in order here: ⤒ to the front, ▲ ▼ one place). Then "Dây chuyền":
  // one lane per machine, one column per step (script, voice, pictures, editing, review and posting); each video a card
  // in its machine's lane, in the column of the step it is in. Failed videos are a red strip, the last day's videos on
  // air a strip below. The full list with its filters and buttons stays at the end, folded.
  const PIPE = [["script", "脚本", "Kịch bản", "edit"], ["voice", "声", "Giọng đọc", "chat"], ["pics", "絵", "Hình ảnh", "image"], ["cut", "編集", "Dựng", "film"], ["post", "公開", "Duyệt & đăng", "upload"]];
  const PIPE_STAGE = { download: "script", transcribe: "script", translate: "script", research: "script", script: "script", voice: "voice", images: "pics", sheets: "pics", clips: "pics", thumbnail: "cut", sound: "cut", render: "cut", check: "cut", short: "short" };
  function pipeOf(j) {
    if (j.hidden) return "";
    if (j.status === "error") return "err";
    if (["queued", "claimed", "waiting"].includes(j.status)) return "wait";
    if (j.status === "script_review") return "script";
    if (j.status === "refs") return "pics";
    if (j.status === "music") return "cut";   // the music heard before the render
    if (j.status === "uploading" && j.stage === "short") return "short";   // the episode is up; its Short is being made
    if (["review", "uploading"].includes(j.status)) return "post";
    if (GROUPS.done.includes(j.status)) return now() - (+j.updated || 0) < 86400000 ? "air" : "";
    if (j.status === "running") return PIPE_STAGE[j.stage] || "script";
    return "";
  }
  const pipeMine = (j) => !foreign(j) || boss();
  function pipeCard(id, j, opt = {}) {
    const c = H.channels[j.channel] || {}, mine = pipeMine(j), p = Math.max(0, Math.min(100, Math.round((Number(j.progress) || 0) * 100))), k = pipeOf(j);
    const name = mine ? jobName(j) : "Video của kênh khác";
    const flag = quotaWait(j) ? `<span class="pp-flag info">${icon("clock", "ic")} Chờ đăng lại ${e(/lúc (\d{1,2}:\d{2})/.exec(j.error || "")?.[1] || "")}</span>`
      : isReview(j) ? `<span class="pp-flag warn">${icon("edit", "ic")} Chờ bạn duyệt</span>`
      : j.status === "error" ? `<span class="pp-flag bad">${e(String(j.error || "Lỗi").slice(0, 90))}</span>`
      : j.status === "uploading" ? `<span class="pp-flag info">${icon("upload", "ic")} Đang đăng</span>` : "";
    const worked = mine ? workedTxt(j) : "", run = j.status === "running" || j.status === "uploading";
    const steps = PIPE.findIndex(([x]) => x === k);
    return `<a class="pp-card pp-k-${k} ${run ? "pp-run" : ""}" href="${mine ? href("c", j.channel, "videos") : "#"}" ${mine ? "" : 'aria-disabled="true"'}>
      <span class="pp-ch">${mine ? avatar(c, 18) : ""}<span>${e(mine ? c.name || j.channel : "Kênh khác")}</span>${opt.machine && j.worker ? `<em>${e(wname(j.worker))}</em>` : ""}</span>
      <b class="pp-t">${e(name)}</b>${flag}
      ${steps >= 0 ? `<span class="pp-steps" aria-hidden="true">${PIPE.map((_, x) => `<i class="${x < steps ? "done" : x === steps ? "now" : ""}"></i>`).join("")}</span>` : ""}
      ${run ? `<span class="pp-bar"><i style="width:${p}%"></i></span>` : ""}
      <span class="pp-m">${j.status === "running" ? `<span>${e(STAGE[j.stage] || j.stage || "bắt đầu")} · ${p}%</span>` : ""}${worked ? `<span>${icon("clock", "ic")} ${e(worked)}</span>` : ""}${mine && j.status === "running" && finishOf(id, j) ? `<span>${e(finishTxt(finishOf(id, j)))}</span>` : ""}</span></a>`;
  }
  function drawPipe(box) {
    const all = jobsOf().filter(([, j]) => !j.hidden), by = {};
    for (const [id, j] of all) { const k = pipeOf(j); if (k) (by[k] ||= []).push([id, j]); }
    const err = by.err || [], air = (by.air || []).sort(([, a], [, b]) => (+b.updated || 0) - (+a.updated || 0));
    const need = all.filter(([, j]) => isReview(j)).length, making = all.filter(([, j]) => ["running", "uploading"].includes(j.status)).length;
    // the lanes: every machine, then (rarely) videos in the pipeline with no machine named
    const inPipe = all.filter(([, j]) => PIPE.some(([x]) => x === pipeOf(j)));
    const ids = machines(), lost = inPipe.filter(([, j]) => !ids.includes(j.worker));
    const lane = (id) => {
      const mine = inPipe.filter(([, j]) => (id ? j.worker === id : !ids.includes(j.worker)));
      const i = id ? H.workers[id]?.info || {} : {}, on = id ? live(id) : true, g = i.m?.gpus?.[0];
      const st = !id ? "" : !on ? "Tắt" : mine.some(([, j]) => j.status === "running") ? "Đang làm" : i.state === "setup" ? "Đang cài đặt" : mine.length ? "Chờ" : "Rảnh";
      const cls = !id ? "" : !on ? "off" : st === "Đang làm" ? "run" : "ok";
      return `<div class="pp-lane ${cls}"><div class="pp-lh"><i class="pp-dot"></i><b>${id ? e(wname(id)) : "Chưa rõ máy"}</b><small>${e(st)}${on && g?.temp != null ? ` · ${Math.round(g.temp)}°C` : ""}</small></div>
        ${PIPE.map(([k]) => { const here = mine.filter(([, j]) => pipeOf(j) === k); return `<div class="pp-cell" data-k="${k}">${here.map(([jid, j]) => pipeCard(jid, j)).join("")}</div>`; }).join("")}</div>`;
    };
    const html = `<div class="pp-sum"><span class="run"><b>${making}</b> đang làm</span>${need ? `<a href="${href("queue")}?f=review" class="warn"><b>${need}</b> chờ bạn duyệt</a>` : ""}${err.length ? `<span class="bad"><b>${err.length}</b> lỗi</span>` : ""}<span><b>${air.length}</b> lên sóng 24 giờ</span></div>
      ${err.length ? `<div class="pp-strip pp-errs"><span class="pp-k bad">${icon("bad", "ic")} Lỗi</span><div class="pp-row">${err.map(([id, j]) => pipeCard(id, j, { machine: true })).join("")}</div></div>` : ""}
      <div class="pp-grid"><div class="pp-head"><span></span>${PIPE.map(([, jp, vn, ic]) => `<span class="pp-hc">${icon(ic, "ic")}<b>${vn}</b><small lang="ja">${jp}</small></span>`).join("")}</div>
        ${ids.map(lane).join("")}${lost.length ? lane("") : ""}${ids.length ? "" : '<div class="muted" style="padding:12px">Chưa có máy nào.</div>'}</div>
      ${air.length ? `<div class="pp-strip pp-airs"><span class="pp-k ok">${icon("play", "ic")} Lên sóng 24 giờ</span><div class="pp-row">${air.map(([id, j]) => pipeCard(id, j)).join("")}</div></div>` : ""}`;
    if (box._html !== html) { box._html = html; box.innerHTML = html; }
  }
  // ---- what has not started yet: taken by a machine (it makes them next) and the shared line, in order
  function drawWaits(box) {
    if (!box) return;
    const taken = [...jobsOf(), ...othersJobs()].filter(([, j]) => !j.hidden && j.worker && ["claimed", "waiting"].includes(j.status)).sort(([, a], [, b]) => (+a.claimed || +a.created || 0) - (+b.claimed || +b.created || 0));
    const line = turnOrder(), mineCount = line.filter(([, j]) => pipeMine(j)).length;
    const row = (id, j, n, where, move) => { const c = H.channels[j.channel] || {}, mine = pipeMine(j);
      return `<li class="pw-row" data-id="${e(id)}"><span class="pw-n">${n}</span>${mine ? avatar(c, 26) : '<span class="pw-x"></span>'}<span class="pw-txt"><b>${e(mine ? jobName(j) : "Video của kênh khác")}</b><small>${e(mine ? c.name || j.channel : "Kênh khác")} · ${where} · chờ ${e(ago(+j.created || now()).replace(/ trước$/, ""))}</small></span>
        ${move && mine ? `<span class="pw-acts"><button type="button" class="btn small icon-only" data-pw="top" title="Lên đầu">⤒</button><button type="button" class="btn small icon-only" data-pw="up" title="Lên một chỗ">▲</button><button type="button" class="btn small icon-only" data-pw="down" title="Xuống một chỗ">▼</button></span>` : ""}</li>`; };
    const byMach = {}; for (const [id, j] of taken) (byMach[j.worker] ||= []).push([id, j]);
    const html = !taken.length && !line.length ? '<div class="muted pw-empty">Không có video nào đang chờ: máy nào rảnh sẽ nhận ngay khi bạn tạo video.</div>'
      : `${Object.entries(byMach).map(([w, list]) => `<div class="pw-g"><div class="pw-gh">${icon("cpu", "ic")} <b>${e(wname(w))}</b> sẽ làm tiếp <small>(máy đã nhận, làm theo thứ tự của máy)</small></div><ol class="pw-list">${list.map(([id, j], n) => row(id, j, n + 1, "máy đã nhận", false)).join("")}</ol></div>`).join("")}
        ${line.length ? `<div class="pw-g"><div class="pw-gh">${icon("list", "ic")} <b>Hàng đợi chung</b> <small>máy rảnh nhận từ trên xuống${mineCount > 1 ? " · ⤒ ▲ ▼ để đổi chỗ" : ""}</small></div><ol class="pw-list" data-line>${line.map(([id, j], n) => row(id, j, n + 1, "chờ máy rảnh", true)).join("")}</ol></div>` : ""}`;
    if (box._html !== html) { box._html = html; box.innerHTML = html; }
    const card = box.closest(".card"); if (card) card.querySelector(".pw-count").textContent = String(taken.length + line.length);
    box.onclick = (ev) => {
      const b = ev.target.closest("[data-pw]"); if (!b) return;
      const order = line.map(([id]) => id), id = b.closest("li").dataset.id, i = order.indexOf(id); if (i < 0) return;
      if (b.dataset.pw === "top") { order.splice(i, 1); order.unshift(id); setTurns(order, 0); }
      else if (b.dataset.pw === "up" && i > 0) { [order[i - 1], order[i]] = [order[i], order[i - 1]]; setTurns(order, i); }
      else if (b.dataset.pw === "down" && i < order.length - 1) { [order[i + 1], order[i]] = [order[i], order[i + 1]]; setTurns(order, i + 1); }
    };
  }
  // ---------------------------------------------------------------- the queue as a factory floor
  // Each machine is a conveyor belt. Its stations, left to right: script, voice, pictures, editing, packing (thumbnail
  // and the last check), and at the end YouTube. A video is a box with its channel's face on it: it rides the belt to
  // the station it is at, as far along as it has got; at packing it waits for the person if it must; posting, it flies
  // into YouTube. Boxes not started stand in front of their machine (taken by it) or in the shared store on top, whose
  // order is changed by dragging a box (or with its menu). A failed box has fallen off the belt under its station.
  // Few words: a tap on a box tells its name, its step, how long it has been worked on, and what can be done.
  // The stations, left to right, each with its operator and her machine (drawn for the studio in the 2077 anime style):
  // script, voice, pictures, editing, posting to YouTube (YouTube's sign above it), cutting the Short (the Shorts sign).
  // [key, name, x (% of the hall), the share of the video's progress the step covers]
  const FX_ST = [["script", "Kịch bản", 8, [0, .15]], ["voice", "Giọng", 24.5, [.15, .25]], ["pics", "Hình ảnh", 41, [.25, .7]], ["cut", "Dựng", 57.5, [.7, .95]], ["post", "Đăng YouTube", 75, [.95, 1]], ["short", "Cắt Short", 91.5, [1, 1]]];
  const FX_PIC = { script: "script", voice: "voice", pics: "images", cut: "edit", post: "upload", short: "shorts" };
  const FX_ART = "/static/art/factory3/";
  const FX_V = "?v=8";   // the pictures are kept a week by browsers: a new number when the crews are redrawn
  // each workshop has its own crew: the 4090 the bikini set, the 5070 the qipao set ("2"); another machine takes turns
  const fxSet = (id) => ({ "5090-12g": "2", "may-anh-hung-4090": "" })[id] ?? (machines().indexOf(id) % 2 ? "2" : "");
  const fxSt = (k) => FX_ST.find(([x]) => x === k);
  // where a video is in the factory: its station (a video on air the last 6 hours whose Short is still being cut is at the last one)
  const fxStage = (j) => { const k = pipeOf(j); return k === "air" ? "" : k; };   // the Short is a step of the video itself (status uploading, stage short)   // a Short is cut and posted in a few minutes: one not there after 20 is not being made (YouTube's limit, a failure), and the box leaves
  function fxPos(j) {
    const st = fxSt(fxStage(j)); if (!st) return null;
    if (j.status === "uploading") return st[2] + 4;
    return st[2];
  }
  // the box: a crate that gets finer at every step (drawn too), the video's number on it, a small tag for what it waits for
  // the box: a flat 2D cyberpunk crate seen from the front (gunmetal, neon edges), finer and more alluring at every
  // step: unlit, a cyan strip lit, a holo photo, a neon film strip, glossy black with magenta neon and a kiss mark,
  // chrome red with gold and a glow for YouTube; a failed one cracked with a warning light
  const FX_BOX = {
    wait: ["#2a2633", "#1f1b29", "#4b4560", ""],
    voice: ["#2c2838", "#211d2e", "#22d3ee", '<rect x="8" y="27" width="48" height="4" rx="2" fill="#22d3ee"/>'],
    pics: ["#2e2a3c", "#231f31", "#22d3ee", '<rect x="8" y="27" width="48" height="4" rx="2" fill="#22d3ee"/><rect x="36" y="35" width="17" height="14" rx="2" fill="#a5f3fc" opacity=".9" stroke="#e0f2fe" stroke-width="1"/><path d="M38 47l4-5 3 3 2-2 4 4z" fill="#f0abfc"/>'],
    cut: ["#18141f", "#100d16", "#f472b6", '<rect x="7" y="34" width="50" height="10" fill="#f472b6"/><path d="M9 36h3v6H9zM16 36h3v6h-3zM23 36h3v6h-3zM30 36h3v6h-3zM37 36h3v6h-3zM44 36h3v6h-3zM51 36h3v6h-3z" fill="#100d16"/>'],
    post: ["#1a0f1f", "#120a17", "#ff2bd6", '<path d="M8 50l10-10M14 54l14-14" stroke="#ff2bd6" stroke-width="1.5" opacity=".7"/><path d="M38 33c2-3 7-3 7 1 0 3-4 4-5 6-1-2-5-3-5-6 0-4 4-3 3-1z" fill="#ff2bd6"/><path d="M41 46c2-1 4-1 5 0-1 2-4 2-5 0zm0 0c1-1 3-2 5-1" fill="#fb7185" stroke="#be123c" stroke-width=".8"/>'],
    short: ["#b91c1c", "#7f1d1d", "#fbbf24", '<rect x="28" y="12" width="8" height="42" fill="#fbbf24"/><path d="M32 12c-9-9-15-3-9 1 3 2 9 0 9-1zm0 0c9-9 15-3 9 1-3 2-9 0-9-1z" fill="#fbbf24" stroke="#0b0716" stroke-width="1.5"/><path d="M50 18l1.5 3 3 1.5-3 1.5L50 27l-1.5-3-3-1.5 3-1.5z" fill="#fff"/>'],
    err: ["#3a1a1f", "#2a1216", "#ef4444", '<path d="M20 22l8 10-4 6 10 12" stroke="#ef4444" stroke-width="2" fill="none"/><circle cx="46" cy="26" r="4" fill="#ef4444"/>'],
  };
  FX_BOX.script = FX_BOX.wait; FX_BOX.air = FX_BOX.short;
  // the boxes are drawn (1920s steam factory): a rusty iron box at first, finer at each step, a worn 1930s red tin
  // box for YouTube and the Short; a failed one is the rusty box, cracked by the page (fx-k-err)
  const FX_BOXPIC = { wait: "wait", script: "wait", voice: "voice", pics: "pics", cut: "cut", post: "post", short: "short", air: "short", err: "wait" };
  const fxCarton = (k) => `<img class="fx-crate" src="${FX_ART}box_${FX_BOXPIC[k] || "wait"}.webp${FX_V}" alt="" draggable="false">`;
  const fxCartonSvg = (k) => { const [lid, body, neon, deco] = FX_BOX[k] || FX_BOX.wait;
    return `<svg class="fx-crate" viewBox="0 0 64 60" aria-hidden="true"><rect x="6" y="18" width="52" height="38" rx="3" fill="${body}" stroke="${neon}" stroke-width="2.5"/><path d="M4 12h56v8H4z" fill="${lid}" stroke="${neon}" stroke-width="2.5" stroke-linejoin="round"/><path d="M9 21h46" stroke="#fff1" stroke-width="2"/><path d="M8 52h6M50 52h6" stroke="${neon}" stroke-width="2" stroke-linecap="round" opacity=".8"/>${deco}</svg>`; };
  // the video a machine makes after the one it is on: one it has already taken and keeps waiting, else the first
  // package on its own rail or on the shared rail that it can make
  // the "Tiếp theo" line of a machine card; filled again whenever the job list changes
  const nextHtml = (id) => { const t = nextFor(id); return t ? `Tiếp theo: <b>${e(t)}</b>` : ""; };
  const nextSlot = (id) => { const h = nextHtml(id); return `<small class="worker-next" data-next="${e(id)}"${h ? "" : " hidden"}>${h}</small>`; };
  function nextFor(id) {
    const cur = H.workers[id]?.info?.doing?.hub;
    const name = ([jid, j]) => `${j.local_id ? `#${j.local_id}` : `#${fxNo(jid, j)}`} ${pipeMine(j) ? `${H.channels[j.channel]?.name ? `${H.channels[j.channel].name} · ` : ""}${jobName(j)}` : "video của kênh khác"}`;
    const held = jobsOf().find(([jid, j]) => jid !== cur && j.worker === id && ["claimed", "waiting"].includes(j.status));
    if (held) return name(held);
    const up = turnOrder().find(([, j]) => { const l = fxLane(j); return l === id || (!l && runners(j.channel).includes(id)); });
    return up ? name(up) : "";
  }
  // a box not yet taken by a machine has no machine number: it is numbered by its place among its channel's videos
  // (the 1st, 2nd... made for that channel), which does not change while it waits
  function fxNo(id, j) {
    const at = (x) => +x.created || +x.updated || 0, mine = at(j);
    return 1 + jobsOf().filter(([oid, x]) => x.channel === j.channel && oid !== id && (at(x) < mine || (at(x) === mine && oid < id))).length;
  }
  function fxBox(id, j, cls = "", style = "") {
    const mine = pipeMine(j), p = Math.round((Number(j.progress) || 0) * 100), k = fxStage(j) || (j.status === "error" ? "err" : "wait");
    const tag = quotaWait(j) ? "⏰" : isReview(j) ? "✋" : j.status === "error" ? "✕" : j.status === "running" ? `${p}%` : j.status === "uploading" ? "↑" : "";
    const num = j.local_id ? `#${j.local_id}` : `#${fxNo(id, j)}`, ch = mine ? H.channels[j.channel] : null;
    return `<button type="button" class="fx-box fx-k-${k} ${cls}" data-fx="${e(id)}" style="${style}" title="${e(`${num} · ${mine ? `${ch?.name || ""} · ${jobName(j)}` : "Video của kênh khác"}`)}">${fxCarton(k)}<span class="fx-cart" aria-hidden="true"></span><b class="fx-num">${e(num)}</b>${ch ? `<span class="fx-ch">${avatar(ch, 20)}</span>` : ""}${tag ? `<i>${tag}</i>` : ""}</button>`;
  }
  const fxSign = (k) => ({ post: SVC.yt, short: '<svg class="fx-sh" viewBox="0 0 24 24" aria-hidden="true"><path fill="#ff0033" d="M17.8 9.6 14 7.3l3.2-1.8a3.5 3.5 0 0 0-3.4-6.1L6.4 3.6a3.5 3.5 0 0 0 .2 6.2l1.2.6-3.2 1.8a3.5 3.5 0 0 0 3.4 6.1l7.4-4.2a3.5 3.5 0 0 0 2.4-4.5z" transform="translate(2 3)"/><path fill="#fff" d="m10 9.5 5 2.8-5 2.8z"/></svg>' })[k] || "";
  // Where a waiting package stands: on a machine's own rail when that machine has taken it, when it was pinned to that
  // machine here (j.pin), when its channel names that machine as its main one, or when only that machine can make it;
  // otherwise on the shared rail, for whichever machine is free first.
  function fxLane(j) {
    const ids = machines();
    if (j.worker && ids.includes(j.worker)) return j.worker;
    if (j.pin && ids.includes(j.pin)) return j.pin;
    const c = H.channels[j.channel] || {}, pref = c.prefer || cfgOf(c).prefer;
    if (pref && ids.includes(pref)) return pref;
    const can = runners(j.channel);
    return can.length === 1 ? can[0] : "";
  }
  // a rail: numbered dashed slots with a package in each, and one free slot at the end to drop into
  const fxRail = (lane, list) => `<div class="fx-rail" data-lane="${e(lane)}">${list.map(([id, j], n) => `<div class="fx-slot" data-slot="${n}"><span class="fx-slot-n">${n + 1}</span>${fxBox(id, j, pipeMine(j) && j.status === "queued" ? "fx-drag" : "fx-wait")}</div>`).join("")}<div class="fx-slot fx-slot-free" data-slot="${list.length}"></div></div>`;
  const fxOpen = () => (H.shopOpen ? [H.shopOpen] : []);
  function fxShop(box, id) {   // a workshop opened over the whole screen (null: closed)
    H.shopOpen = id || null;
    document.documentElement.classList.toggle("fx-noscroll", !!H.shopOpen);
    const pan = box.querySelector(`[data-pan="${CSS.escape(id || "")}"]`); if (pan) pan._at = "";
    drawFactory(box);
    if (id) requestAnimationFrame(() => box.querySelector(`[data-pan="${CSS.escape(id)}"] .fx-close`)?.focus());
  }
  // Inside a workshop the rail wanders through the hall: it comes in at the bottom, passes the six stations over little
  // rises and dips, swings out to climb and leaves at the top (never the same bend twice; a workshop's neighbour is
  // laid out the other way round). The route is a smooth curve through hand-placed points; the stations stand behind it
  // where it passes them; the boxes ride it (CSS offset-path), --d being how far along they are.
  // points: [x, y, station?] - wide screens in shares of the hall (y from the top), a phone held upright in screen
  // widths (y from the bottom, a station every 0.8 of a width)
  const FX_ROUTE = {
    wide: [[-0.06, 0.93], [0.07, 0.905], [0.19, 0.885, 1], [0.33, 0.945], [0.47, 0.9, 1], [0.6, 0.845], [0.735, 0.885, 1], [0.87, 0.9], [0.955, 0.78], [0.965, 0.6], [0.9, 0.47],
      [0.775, 0.445, 1], [0.635, 0.5], [0.495, 0.43, 1], [0.36, 0.385], [0.215, 0.45, 1], [0.09, 0.5], [-0.06, 0.4]],
    tall: [[-0.1, 0.16], [0.12, 0.2], [0.4, 0.22, 1], [0.66, 0.27], [0.86, 0.36], [0.93, 0.6], [0.84, 0.9], [0.6, 1.02, 1], [0.36, 0.98], [0.14, 1.06], [0.07, 1.32], [0.1, 1.62], [0.22, 1.8],
      [0.42, 1.82, 1], [0.62, 1.78], [0.8, 1.86], [0.94, 2.06], [0.9, 2.38], [0.78, 2.58], [0.58, 2.62, 1], [0.38, 2.68], [0.18, 2.62], [0.06, 2.8], [0.08, 3.12], [0.2, 3.36],
      [0.4, 3.42, 1], [0.6, 3.46], [0.82, 3.42], [0.94, 3.62], [0.92, 3.92], [0.8, 4.16], [0.6, 4.22, 1], [0.38, 4.26], [0.16, 4.2], [-0.12, 4.34]],
  };
  function fxLayout(hall, W, Hh, up, flip) {
    const P = FX_ROUTE[up ? "tall" : "wide"].map(([x, y, st]) => [(flip ? 1 - x : x) * W, up ? (y + 0.62) * W : (1.345 - y) * Hh, st]);   // the rail comes in at the top and works its way down
    const f = (n) => n.toFixed(1), segs = [];
    for (let i = 0; i < P.length - 1; i++) {   // a smooth curve through the points (Catmull-Rom as Béziers)
      const p0 = P[i - 1] || P[i], p1 = P[i], p2 = P[i + 1], p3 = P[i + 2] || p2;
      segs.push(`C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`);
    }
    const head = `M${f(P[0][0])} ${f(P[0][1])}`, d = head + segs.join("");
    const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg"), path = document.createElementNS(NS, "path");
    svg.style.cssText = "position:absolute;width:0;height:0;visibility:hidden"; svg.append(path); hall.append(svg);
    const lenOf = (dd) => { path.setAttribute("d", dd); return path.getTotalLength(); };
    const len = lenOf(d), st = [], pts = [], tags = [];
    P.forEach((q, i) => { if (q[2]) { st.push(lenOf(head + segs.slice(0, i).join(""))); pts.push([q[0], q[1]]); } });
    path.setAttribute("d", d);
    for (const at of st) { const q = path.getPointAtLength(Math.min(len, at + (up ? W * 0.21 : 132))); tags.push([q.x, q.y]); }   // where each station's name plate lies on the rail
    svg.remove();
    const pc = (x) => (x / len) * 100;
    return { d, len, pts, tags, mh: up ? W * 0.56 : Hh * 0.33, marks: [[0, pc(Math.min(st[0] * 0.5, 90))], ...FX_ST.map(([, , x], i) => [x, pc(st[i])]), [100, pc(len - 50)]] };
  }
  // how far along the rail (in % of its length) a place of the old straight line (0..100) is
  function fxD(hall, p) {
    const mk = hall._lay?.marks; if (!mk || p == null) return p ?? 0;
    if (p <= 0) return 0;
    for (let i = 1; i < mk.length; i++) if (p <= mk[i][0]) { const [p0, d0] = mk[i - 1], [p1, d1] = mk[i]; return +(d0 + ((p - p0) / (p1 - p0 || 1)) * (d1 - d0)).toFixed(2); }
    return 100;
  }
  function fxTrack(hall) {
    const W = hall.clientWidth, Hh = hall.clientHeight, el = hall.querySelector(".fx-track"); if (!W || !Hh || !el) return;
    const up = matchMedia("(orientation:portrait) and (max-width:820px)").matches, key = `${W}x${Hh}${up}`;
    if (el._key === key) return; el._key = key;
    const flip = machines().indexOf(hall.dataset.m) % 2 === 1;
    const L = (hall._lay = fxLayout(hall, W, Hh, up, flip)), d = L.d, g = up ? 21 : 20, wide = up ? 66 : 62, ey = 5, id = `fxg${Math.random().toString(36).slice(2, 8)}`;
    hall.style.setProperty("--path", `path("${d}")`); hall.style.setProperty("--mh", `${Math.round(L.mh)}px`); hall.style.setProperty("--tw", `${wide}px`);
    hall.querySelectorAll(".fx-mc").forEach((m, i) => {
      const [x, y] = L.pts[i] || [0, 0], [tx, ty] = L.tags[i] || [x, y], cx = up ? W * 0.53 : x + W * 0.03, sy = y - wide / 2 + 6;
      m.style.cssText = `--sx:${cx.toFixed(0)}px;--sy:${sy.toFixed(0)}px;--bx:${(x - cx).toFixed(0)}px;--lx:${(tx - cx).toFixed(0)}px;--lb:${(sy - ty - 12).toFixed(0)}px;--p:${FX_ST[i]?.[2] ?? 0}`; });
    // a heavy track seen a little from above: a gravel bed, thick wooden sleepers (lit top, dark side) and two steel
    // rails standing on them (shadow, foot, web, worn bright head): each rail is a band of the path's stroke, the
    // middle masked away
    const ring = (out, inn, color, dy, op = 1) => { const mid = `${id}m${Math.round(inn * 10)}`;
      return `<mask id="${mid}" maskUnits="userSpaceOnUse" x="-100" y="-100" width="${W + 200}" height="${Hh + 200}"><rect x="-100" y="-100" width="${W + 200}" height="${Hh + 200}" fill="#fff"/><path d="${d}" stroke="#000" stroke-width="${inn}"/></mask><g transform="translate(0 ${dy})" mask="url(#${mid})"><path d="${d}" stroke="${color}" stroke-opacity="${op}" stroke-width="${out}"/></g>`; };
    el.innerHTML = `<svg width="${W}" height="${Hh}" viewBox="0 0 ${W} ${Hh}" aria-hidden="true" fill="none">
      <defs><pattern id="${id}" width="14" height="14" patternUnits="userSpaceOnUse"><rect width="14" height="14" fill="#231710"/><circle cx="3" cy="4" r="1.6" fill="#5a4a3c"/><circle cx="10" cy="2" r="1.2" fill="#3d3027"/><circle cx="7" cy="9" r="1.8" fill="#4a3b30"/><circle cx="12" cy="12" r="1.3" fill="#6a584a"/><circle cx="2" cy="12" r="1" fill="#3a2d24"/></pattern></defs>
      <path d="${d}" transform="translate(0 10)" stroke="#000" stroke-opacity=".45" stroke-width="${wide + 22}"/>
      <path d="${d}" stroke="url(#${id})" stroke-width="${wide + 18}"/>
      <path d="${d}" transform="translate(0 ${ey})" stroke="#24150c" stroke-width="${wide}" stroke-dasharray="12 16"/>
      <path d="${d}" stroke="#7a5236" stroke-width="${wide}" stroke-dasharray="12 16"/>
      <path d="${d}" stroke="#a37752" stroke-opacity=".7" stroke-width="${wide}" stroke-dasharray="2.5 25.5"/>
      ${ring(2 * g + 11, 2 * g - 11.2, "#000", ey * 1.6, 0.55)}${ring(2 * g + 12, 2 * g - 12, "#2a1a12", ey)}${ring(2 * g + 8, 2 * g - 8.2, "#5b3a28", ey * 0.5)}${ring(2 * g + 7, 2 * g - 7, "#b07a55", 0)}${ring(2 * g + 2.2, 2 * g - 2.4, "#f3d2ad", -1.2, 0.85)}</svg>`;
  }
  // the open workshop shows the station at work (the start of the rail, at the bottom, when none is)
  function fxFocus(hall, p) {
    const pan = hall.parentElement, L = hall._lay; if (!pan || !L || pan.scrollHeight <= pan.clientHeight + 4) return;
    const k = FX_ST.findIndex(([, , x]) => x >= (p ?? 0) - 5), y = L.pts[Math.max(0, k)]?.[1] ?? hall.clientHeight;
    pan.scrollTop = Math.max(0, y - pan.clientHeight * 0.62);
  }
  function drawFactory(box) {
    const all = jobsOf().filter(([, j]) => !j.hidden), ids = machines();
    const taken = [...all, ...othersJobs()].filter(([, j]) => j.worker && ["claimed", "waiting"].includes(j.status));
    const line = turnOrder();
    const lanes = { "": [] }; ids.forEach((id) => { lanes[id] = []; });
    for (const [id, j] of [...taken, ...line]) (lanes[fxLane(j)] || lanes[""]).push([id, j]);
    // the yard, made once for these machines: the shared rail on top, a trunk rail down the side, a branch into each
    // machine's workshop: its own rail, then the hall
    const skel = "v7|" + ids.join("|");
    if (box._skel !== skel) {
      box._skel = skel;
      box.innerHTML = `<div class="fx-yard">
        <div class="fx-shared"><img class="fx-store-art" src="${FX_ART}store.webp${FX_V}" alt=""><div class="fx-rail-box"><span class="fx-lbl">${icon("box", "ic")} Ray chung <b data-fx-n>0</b> <small>máy nào rảnh trước nhận trước · giữ hộp rồi kéo</small></span><div data-lane-box=""></div></div></div>
        <div class="fx-floor">${ids.map((id) => `<section class="fx-shop" data-shop="${e(id)}">
          <div class="fx-branch"><div data-lane-box="${e(id)}"></div></div>
          <button type="button" class="fx-house" data-house="${e(id)}" aria-expanded="false"><span class="fx-roof" aria-hidden="true"></span><img class="fx-house-girl" src="${FX_ART}dock${fxSet(id)}.webp${FX_V}" alt="" aria-hidden="true" draggable="false">
            <span class="fx-house-h"><b>Xưởng ${e(wname(id))}</b><small data-fx-st2></small></span>
            <span class="fx-house-now" data-now></span><span class="fx-house-go" aria-hidden="true">${icon("down", "ic")}</span></button>
          <div class="fx-pan" data-pan="${e(id)}" hidden role="dialog" aria-modal="true" aria-label="Xưởng ${e(wname(id))}"><button type="button" class="fx-close" data-close-shop aria-label="Đóng xưởng">✕</button><section class="fx-hall" data-m="${e(id)}" style="--hall:url('${FX_ART}hall.webp')">
            <div class="fx-plate"><b>${e(wname(id))}</b><small data-fx-st></small></div>
            ${FX_ST.map(([k, label, x]) => `<div class="fx-mc" data-k="${k}" style="left:${x}%;--p:${x}">${fxSign(k) ? `<span class="fx-sign">${fxSign(k)}</span>` : ""}<img class="fx-girl" src="${FX_ART}${FX_PIC[k]}${fxSet(id)}.webp${FX_V}" alt="" loading="lazy" draggable="false"><span class="fx-st-n">${label}</span></div>`).join("")}
            <div class="fx-belt"></div><div class="fx-track"></div><div class="fx-boxes" data-boxes></div></section></div></section>`).join("") || '<div class="muted">Chưa có máy nào.</div>'}</div>
        <div class="fx-bad" data-bad><img class="fx-bad-art" src="${FX_ART}inspect.webp${FX_V}" alt="" draggable="false" onerror="this.hidden=true"><div class="fx-bad-in"><span class="fx-lbl bad">✕ Kho lỗi <b data-bad-n>0</b> <small>hộp hỏng của mọi máy nằm đây · chạm vào hộp để xem lỗi và thử lại</small></span><div class="fx-bad-list" data-bad-list></div></div></div></div>`;
    }
    if (!box.dataset.drag) {
      for (const el of box.querySelectorAll("[data-lane-box]")) {
        const lane = el.dataset.laneBox, list = lanes[lane] || [], h = fxRail(lane, list);
        if (el._html !== h) { el._html = h; el.innerHTML = h; }
      }
      box.querySelector("[data-fx-n]").textContent = String(lanes[""].length);
    }
    for (const hall of box.querySelectorAll(".fx-hall")) {
      const id = hall.dataset.m, on = live(id), i = H.workers[id]?.info || {}, g = i.m?.gpus?.[0];
      const mine = all.filter(([, j]) => j.worker === id), belt = mine.filter(([, j]) => fxSt(fxStage(j))), err = mine.filter(([, j]) => j.status === "error");
      const busy = belt.some(([, j]) => ["running", "uploading"].includes(j.status)), at = new Set(belt.map(([, j]) => fxStage(j)));
      hall.className = `fx-hall ${!on ? "off" : busy ? "run" : "idle"}`;
      const stTxt = `${!on ? "tắt" : busy ? "đang chạy" : i.state === "setup" ? "cài đặt" : "rảnh"}${on && g?.temp != null ? ` · ${Math.round(g.temp)}°C` : ""}`;
      hall.querySelector("[data-fx-st]").textContent = stTxt;
      const shop = box.querySelector(`[data-shop="${CSS.escape(id)}"]`);
      if (shop) {
        const open = fxOpen().includes(id);
        shop.className = `fx-shop ${!on ? "off" : busy ? "run" : "idle"}${open ? " open" : ""}`; shop.querySelector("[data-fx-st2]").textContent = stTxt;
        shop.querySelector(".fx-pan").hidden = !open; shop.querySelector("[data-house]").setAttribute("aria-expanded", String(open));
        if (open) fxTrack(hall);
        const cur = belt.find(([, j]) => ["running", "uploading"].includes(j.status)) || belt[0];
        const nowH = cur ? `${fxBox(cur[0], cur[1], "fx-mini")}<span><b>${e(fxSt(fxStage(cur[1]))?.[1] || "")}</b><small>${cur[1].status === "running" ? `${Math.round((Number(cur[1].progress) || 0) * 100)}%` : isReview(cur[1]) ? "chờ duyệt" : quotaWait(cur[1]) ? "chờ đăng lại" : cur[1].status === "uploading" ? "đang đăng" : ""}${belt.length > 1 ? ` · +${belt.length - 1} hộp` : ""}</small></span>` : `<span class="muted">${on ? "chưa có hộp nào" : "máy tắt"}</span>`;
        const nw = shop.querySelector("[data-now]"); if (nw._html !== nowH) { nw._html = nowH; nw.innerHTML = nowH; }
      }
      hall.querySelectorAll(".fx-mc").forEach((m) => m.classList.toggle("on", on && at.has(m.dataset.k)));
      // boxes keyed by video: one that moves travels; a new one rolls in from the rail; one that is done flies off
      const bl = hall.querySelector("[data-boxes]"), had = new Map([...bl.children].map((b) => [b.dataset.fx, b]));
      const errAt = err.length ? fxSt(PIPE_STAGE[err[0][1].stage] || "script")?.[2] ?? 8 : 0;
      const want = [...belt.map(([jid, j]) => [jid, j, `fx-ride${j.status === "uploading" ? " fx-up" : j.status === "running" ? " fx-work" : ""}${isReview(j) ? " fx-need" : ""}${quotaWait(j) ? " fx-hold" : ""}`, `left:${fxPos(j)}%;--p:${fxPos(j)};--d:${fxD(hall, fxPos(j))}`]),
];
      for (const [jid, j, cls, sty, many] of want) {
        let html = fxBox(jid, j, cls, sty); if (many > 1) html = html.replace("<i>✕</i>", `<i>✕${many}</i>`);
        const b = had.get(jid); had.delete(jid);
        if (b?._html === html) continue;
        const t = document.createElement("template"); t.innerHTML = html; const n = t.content.firstElementChild;
        if (b) { b._html = html; b.className = n.className; b.title = n.title; b.innerHTML = n.innerHTML; b.style.cssText = n.style.cssText; }
        else { n._html = html; n.style.left = "-4%"; n.style.setProperty("--p", "-4"); n.style.setProperty("--d", "0"); bl.append(n); requestAnimationFrame(() => requestAnimationFrame(() => { n.style.cssText = sty; })); }
      }
      for (const b of had.values()) { if (!fxCalm()) { b.classList.add("fx-fly"); setTimeout(() => b.remove(), 1200); } else b.remove(); }
      const pan = hall.parentElement, first = belt.find(([, j]) => j.status === "running") || belt[0], seen = `${first ? fxStage(first[1]) : "-"}|${hall.querySelector(".fx-track")?._key}`;
      if (hall._lay && H.shopOpen === id && pan._at !== seen) { pan._at = seen; requestAnimationFrame(() => fxFocus(hall, first ? fxPos(first[1]) : 0)); }
    }
    const bad = all.filter(([, j]) => j.status === "error" && !quotaWait(j)), bl2 = box.querySelector("[data-bad-list]");
    if (bl2) {
      const h = bad.length ? bad.map(([id, j]) => `<span class="fx-bad-it">${fxBox(id, j, "fx-fall-x")}${ids.length > 1 && ids.includes(j.worker) ? `<small>${e(wname(j.worker))}</small>` : ""}</span>`).join("") : '<span class="muted">Không có hộp lỗi nào.</span>';
      if (bl2._html !== h) { bl2._html = h; bl2.innerHTML = h; }
      box.querySelector("[data-bad-n]").textContent = String(bad.length); box.querySelector("[data-bad]").classList.toggle("empty", !bad.length);
    }
    const openHall = H.shopOpen && box.querySelector(`.fx-shop.open .fx-hall`); if (openHall) fxTrack(openHall);
    fxWire(box);
  }
  const fxCalm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  // a tap on a box: the video's own window, its number and what it is, and its card with every button it has
  function fxPop(btn) {
    const id = btn.dataset.fx, j = H.jobs[id] || waitJob(id); if (!j) return;
    q("#fx-detail")?.remove();
    const mine = pipeMine(j), c = H.channels[j.channel] || {}, st = fxSt(pipeOf(j));
    const where = j.status === "queued" ? "Kho chờ · máy rảnh sẽ nhận" : ["claimed", "waiting"].includes(j.status) ? `Trước máy ${wname(j.worker)}` : j.status === "error" ? "Lỗi" : quotaWait(j) ? `Chờ đăng lại ${/lúc (\d{1,2}:\d{2})/.exec(j.error || "")?.[1] || ""}` : isReview(j) ? "Chờ bạn duyệt" : j.status === "uploading" ? "Đang đăng lên YouTube" : st ? `${STAGE[j.stage] || st[1]} · ${Math.round((Number(j.progress) || 0) * 100)}%` : (STATUS[j.status]?.[0] || j.status || "");
    const line = j.status === "queued" && !j.worker ? turnOrder().map(([x]) => x) : null, pos = line ? line.indexOf(id) : -1;
    const d = document.createElement("dialog"); d.id = "fx-detail"; d.className = "fx-detail";
    d.innerHTML = `<div class="fxd-head"><b class="fxd-num">${e(j.local_id ? `#${j.local_id}` : "Video mới")}</b><div class="fxd-t"><b>${e(mine ? jobName(j) : "Video của kênh khác")}</b><small>${e(mine ? c.name || j.channel : "Kênh khác")}${j.worker ? ` · ${e(wname(j.worker))}` : ""}${mine && workedTxt(j) ? ` · ⏱ ${e(workedTxt(j))}` : ""}</small></div><button type="button" class="btn small icon-only" data-x aria-label="Đóng">×</button></div>
      <div class="fxd-where">${e(where)}</div>
      ${line && mine && pos > 0 ? '<div class="fxd-acts"><button type="button" class="btn small" data-fxa="top">⤒ Lên đầu kho chờ</button></div>' : ""}
      <div data-jobs="one" data-id="${e(id)}"></div>
      ${mine ? `<div class="fxd-foot"><a class="btn small" href="${href("c", j.channel, "videos")}">Mở kênh</a></div>` : ""}`;
    document.body.append(d);
    drawJobList(d.querySelector("[data-jobs]"));
    d.addEventListener("click", (ev) => {
      if (ev.target === d || ev.target.closest("[data-x]") || ev.target.closest(".fxd-foot a")) return d.close();
      if (ev.target.closest("[data-fxa]") && line) { const o = line.filter((x) => x !== id); o.unshift(id); setTurns(o, 0); d.close(); }
    });
    d.addEventListener("close", () => d.remove());
    d.showModal();
  }
  // The store's order: hold a box (a short press) to lift it, move it over a slot of the rail (the slot lights up),
  // let go to put it there - the machines take the boxes in the rail's order. A quick tap opens the video.
  // Arrow keys move a focused box one slot.
  function fxWire(box) {
    if (box._wired) return; box._wired = true;
    let drag = null;
    const slots = () => [...box.querySelectorAll(".fx-slot")];
    const over = (x, y) => slots().find((s) => { const r = s.getBoundingClientRect(); return x >= r.left - 6 && x <= r.right + 6 && y >= r.top - 10 && y <= r.bottom + 10; });
    const drop = () => { box.querySelectorAll(".fx-slot.hot").forEach((s) => s.classList.remove("hot")); box.classList.remove("fx-lifting"); delete box.dataset.drag; };
    box.addEventListener("pointerdown", (ev) => {
      const b = ev.target.closest(".fx-box"); if (!b) return;
      drag = { b, x: ev.clientX, y: ev.clientY, on: false, id: ev.pointerId, movable: b.classList.contains("fx-drag") };
      if (!drag.movable) return;
      clearTimeout(box._hold);
      box._hold = setTimeout(() => {   // held: the box is picked up
        if (!drag || drag.b !== b) return;
        drag.on = true; box.dataset.drag = "1"; box.classList.add("fx-lifting");
        try { b.setPointerCapture(drag.id); } catch {}
        const r = b.getBoundingClientRect(); drag.dx = drag.x - (r.left + r.width / 2); drag.dy = drag.y - (r.top + r.height / 2);
        // lifted out of its slot the box keeps the size it had there (its size in the slot is a share of the slot)
        b.style.setProperty("width", `${r.width}px`, "important"); b.style.setProperty("height", `${r.height}px`, "important");
        b.classList.add("fx-lift"); b.style.position = "fixed"; b.style.left = `${r.left + r.width / 2}px`; b.style.top = `${r.top + r.height / 2}px`; b.style.zIndex = "9999";
        navigator.vibrate?.(25);
      }, 280);
    });
    box.addEventListener("pointermove", (ev) => {
      if (!drag) return;
      if (!drag.on) { if (Math.hypot(ev.clientX - drag.x, ev.clientY - drag.y) > 10) { clearTimeout(box._hold); drag = null; } return; }   // moved before the hold: it was a scroll
      ev.preventDefault();
      drag.b.style.left = `${ev.clientX - drag.dx}px`; drag.b.style.top = `${ev.clientY - drag.dy}px`;
      const s = over(ev.clientX, ev.clientY); slots().forEach((x) => x.classList.toggle("hot", x === s));
    });
    const end = (ev) => {
      clearTimeout(box._hold);
      if (!drag) return; const d = drag; drag = null;
      if (!d.on) { if (ev.type === "pointerup") fxPop(d.b); return; }
      const s = over(ev.clientX, ev.clientY); drop();
      d.b.classList.remove("fx-lift"); d.b.style.cssText = "";
      box.querySelectorAll("[data-lane-box]").forEach((x) => { x._html = ""; });
      const id = d.b.dataset.fx, j = H.jobs[id] || waitJob(id), from = d.b.closest(".fx-rail")?.dataset.lane ?? "", rail = s?.closest(".fx-rail"), to = rail?.dataset.lane;
      if (!j || !s || to == null) return drawFactory(box);
      const laneIds = (lane) => [...box.querySelectorAll(`.fx-rail[data-lane="${CSS.escape(lane)}"] .fx-box`)].map((x) => x.dataset.fx).filter((x) => x !== id);
      const order = laneIds(to); order.splice(Math.min(+s.dataset.slot, order.length), 0, id);
      if (to !== from) {
        if (to && !runners(j.channel).includes(to)) { say(`Máy ${wname(to)} chưa chạy được kênh ${H.channels[j.channel]?.name || j.channel}.`, true); return drawFactory(box); }
        const pin = to || null; j.pin = pin || undefined;
        if (!id.startsWith("demo-")) R().rest("PATCH", `hub/jobs/${id}`, { pin, updated: now() }).then(qbump).catch((err) => say(err.message || "Chưa đổi được.", true));
      }
      setTurns(order, order.indexOf(id));
    };
    box.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-close-shop]")) return fxShop(box, null);
      const h = ev.target.closest("[data-house]"); if (!h || ev.target.closest(".fx-box")) return;
      fxShop(box, h.dataset.house);
    });
    document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && H.shopOpen && box.isConnected) fxShop(box, null); });
    addEventListener("resize", () => { if (H.shopOpen && box.isConnected) drawFactory(box); });
    box.addEventListener("pointerup", end);
    box.addEventListener("pointercancel", (ev) => { if (drag?.on) { drag.b.classList.remove("fx-lift"); drag.b.style.cssText = ""; drop(); const pile = box.querySelector("[data-pile]"); if (pile) pile._html = ""; drawFactory(box); } clearTimeout(box._hold); drag = null; });
    box.addEventListener("contextmenu", (ev) => { if (ev.target.closest(".fx-drag")) ev.preventDefault(); });   // a long press does not open the phone's menu
    box.addEventListener("keydown", (ev) => { const b = ev.target.closest(".fx-drag"); if (!b || !["ArrowLeft", "ArrowRight"].includes(ev.key)) return; ev.preventDefault();
      const order = turnOrder().map(([x]) => x), i = order.indexOf(b.dataset.fx), k = ev.key === "ArrowLeft" ? i - 1 : i + 1; if (i < 0 || k < 0 || k >= order.length) return;
      [order[i], order[k]] = [order[k], order[i]]; const pile = box.querySelector("[data-pile]"); if (pile) pile._html = ""; setTurns(order, Math.max(i, k)); });
  }
  function drawQueue() {
    // the factory is the owner's view; other admins and members get the full list of cards, open
    const yard = false;   // one plain list, as in the local app (the factory yard with its rails is gone)
    // one card as in the local app: a few tabs, a search, the rows (the factory yard and its long intro are gone; the
    // two clean-up buttons stay in the head)
    $v().innerHTML = `<div class="card" id="pp-list"><div class="head"><h2>Hàng đợi</h2><div class="row" style="gap:6px">${newVideoBtn("btn primary small") || `<a class="btn primary small" href="${href("new")}">${icon("plus")}Tạo kênh đầu tiên</a>`}<button class="btn small" id="jf-retry" title="Mọi video lỗi nằm trên một máy đang bật được làm lại, giữ phần đã xong">Thử lại video lỗi</button><button class="btn small" id="jf-clean">Ẩn video đã xong</button></div></div>
      <div class="jq-bar">${filterTabs()}<input type="search" id="jq" class="jq" value="${e(H.filter.q || "")}" placeholder="Tìm video hoặc kênh…" aria-label="Tìm video theo tên video hoặc tên kênh" autocomplete="off"></div><div data-jobs="all"></div></div>`;
    bindFilter(); drawJobList(q("[data-jobs]")); if (yard) drawFactory(q("[data-factory]"));
    // (the list is always open now: no folding to remember)
    if (/[?&]demo=turns\b/.test(location.search) && !DEMO["demo-1"]) chans().slice(0, 3).forEach(([k], c) => { for (let i = 0; i < (c ? 2 : 5); i++) DEMO[`demo-${c * 10 + i + 1}`] = { channel: k, status: "queued", topic: `Video thử ${"ABC"[c]}${i + 1} (không có thật)`, created: now() - 100000 + c * 1000 + i, kind: "video" }; });
    drawTurns();
    R().rest("GET", "hub/served").then((v) => { H.served = v || {}; drawTurns(); }).catch(() => {});  // which channel had its turn last
    q("#jq").oninput = (ev) => { H.filter.q = ev.target.value; drawJobList(q("[data-jobs]")); };
    q("#jf-retry").onclick = async () => {
      const list = jobsOf().filter(([, j]) => !j.hidden && j.status === "error" && j.worker && j.local_id && live(j.worker));
      if (!list.length) return say("Không có video lỗi nào nằm trên một máy đang bật để thử lại.");
      if (!(await sure(`Thử lại ${list.length} video lỗi trên chính máy đang giữ chúng? Phần đã làm xong được giữ.`, `Thử lại ${list.length} video`, false))) return;
      run(async () => {
        let bad = 0;
        for (let i = 0; i < list.length; i += 4) await Promise.all(list.slice(i, i + 4).map(([, j]) => R().ask(j.worker, `/api/videos/${j.local_id}/retry`, "POST", {}).catch(() => { bad++; })));
        if (bad) throw new Error(`${bad}/${list.length} video chưa thử lại được (máy không trả lời). Thử lại sau ít phút.`);
      }, `Đã cho ${list.length} video làm lại.`);
    };
    q("#jf-clean").onclick = () => {
      const ids = jobsOf().filter(([, j]) => !j.hidden && ["published", "cancelled", "done"].includes(j.status)).map(([id]) => id);
      if (!ids.length) return say("Không có video đã đăng hay đã huỷ nào để ẩn.");
      hideJobs(ids);
    };
  }

  // ---------------------------------------------------------------- a channel's workspace
  // ---------------------------------------------------------------- the channel's pulse, as the person running it looks
  // Opening a channel, a creator asks four things, in this order: is anything waiting for me (an open task nags until it
  // is closed, so "nothing waits" is said too), what is doing well (the win of the week), what comes next (the next
  // video on air, the ones being made, the run of days with a new video), and how far the goal is (the monetisation
  // bar: the nearer it is, the harder people push). One card, on top of the Video tab, filled again as numbers arrive.
  function pulseHtml(key) {
    const c = H.channels[key] || {}, yt = c.youtube || {}, js = jobsOf(key).map(([, j]) => j), vid = href("c", key, "videos");
    const chip = (n, label, to, cls) => (n ? `<a class="pl-chip ${cls}" href="${to}"><b>${n}</b> ${label}</a>` : "");
    const rev = js.filter((j) => isReview(j)).length, quota = js.filter((j) => quotaWait(j)).length, err = js.filter((j) => j.status === "error").length;
    const cm = H.cmts?.[key]?.list || [], unans = cm.filter((m) => !m.own && !(m.thread || []).some((x) => x.own)).length;
    const need = chip(rev, "chờ duyệt", `${vid}?f=review`, "warn") + chip(quota, "chờ đăng lại", `${vid}?f=review`, "info") + chip(err, "lỗi", `${vid}?f=bad`, "bad") + chip(unans, "bình luận chưa trả lời", href("c", key, "comments"), "info");
    // the win: the most watched video put up in the last 7 days (its numbers come with the list)
    let top = null;
    for (const j of js) {
      if (!j.youtube_id || !GROUPS.done.includes(j.status)) continue;
      const at = H.vup?.[j.youtube_id]?.at || 0, v = H.vstats?.[j.youtube_id]?.views;
      if (v == null || !at || now() - at > 7 * 86400000) continue;
      if (!top || v > top.v) top = { j, v, at };
    }
    // what comes next
    const next = js.filter((j) => j.status === "scheduled" && Date.parse(j.publish_at || "") > now()).sort((a, b) => Date.parse(a.publish_at) - Date.parse(b.publish_at))[0];
    const making = js.filter((j) => GROUPS.active.includes(j.status)).length;
    const days = new Set(Object.values(H.vup || {}).filter((v) => v.ch === key && v.at).map((v) => dayOf(v.at)));
    let streak = 0;
    for (let d = 0; d < 90; d++) { if (days.has(dayOf(now() - d * 86400000))) streak++; else if (d) break; }
    const when = (t) => { const x = new Date(t), today = dayOf(now()) === dayOf(t), tom = dayOf(now() + 86400000) === dayOf(t); return `${x.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })} ${today ? "hôm nay" : tom ? "mai" : x.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" })}`; };
    // the goal
    const subs = Number(yt.subs) || 0, hours = yt.watch_h365 == null ? null : Number(yt.watch_h365) || 0;
    const bar = (v, max) => `<span class="pl-bar"><i style="width:${Math.min(100, (v / max) * 100).toFixed(1)}%"></i></span>`;
    const goal = yt.title && !(subs >= 1000 && hours != null && hours >= 4000) ? `<div class="pl-goal"><span class="pl-k">${icon("flame", "ic")} Tới bật kiếm tiền</span>
        <span class="pl-g"><small>Đăng ký <b>${nf(subs)}</b>/1.000</small>${bar(subs, 1000)}</span>${hours != null ? `<span class="pl-g"><small>Giờ xem <b>${nf(Math.round(hours))}</b>/4.000</small>${bar(hours, 4000)}</span>` : ""}</div>` : "";
    return `<div class="pl-col pl-needs"><span class="pl-k">${icon("bell", "ic")} Cần bạn</span>${need ? `<div class="pl-chips">${need}</div>` : `<div class="pl-ok">${icon("ok", "ic")} Không có việc gì cần bạn</div>`}</div>
      <div class="pl-col"><span class="pl-k">${icon("speed", "ic")} Đang lên</span>${top ? `<a class="pl-top" href="https://youtu.be/${e(top.j.youtube_id)}" target="_blank" rel="noopener"><img src="https://i.ytimg.com/vi/${e(top.j.youtube_id)}/mqdefault.jpg" alt="" loading="lazy"><span><b>${e(jobName(top.j))}</b><small>${nf(top.v)} lượt xem · ${ago(top.at)}</small></span></a>`
        : `<div class="muted pl-none">${H.vstatsGot?.[key] ? "Chưa có video nào lên trong 7 ngày" : yt.title ? "Đang lấy số liệu…" : "Liên kết YouTube để xem"}</div>`}</div>
      <div class="pl-col"><span class="pl-k">${icon("calendar", "ic")} Sắp tới</span><div class="pl-next">${next ? `<div><b>Lên sóng ${e(when(Date.parse(next.publish_at)))}</b><small>${e(jobName(next))}</small></div>` : ""}
        <div class="pl-line">${making ? `<span><b>${making}</b> video đang làm</span>` : `<span class="muted">Không có video nào đang làm</span>`}${streak > 1 ? `<span class="pl-streak">${icon("flame", "ic")} ${streak} ngày liền có video mới</span>` : ""}</div></div></div>
      ${goal}`;
  }
  function pulseInto(key) {
    // the frame's counts follow the list too (videos start and finish while the page is open)
    const js = jobsOf(key).map(([, j]) => j), n = { act: js.filter((j) => GROUPS.active.includes(j.status)).length, wait: js.filter((j) => isReview(j)).length, air: js.filter((j) => GROUPS.done.includes(j.status)).length };
    for (const [k, v] of Object.entries(n)) { const el = q(`[data-chf="${k}"]`); if (el && el.textContent !== String(v)) { el.textContent = String(v); if (k === "wait") el.closest(".sp-tile")?.classList.toggle("chf-0", !v); } }
    const box = q("#ch-pulse"); if (!box) return;
    const html = pulseHtml(key); if (box._html !== html) { box._html = html; box.innerHTML = html; }
  }
  // ---------------------------------------------------------------- one channel page for both faces
  // On top of every tab: the channel (picture, name, where it posts), its numbers counting up, the buttons used every
  // day (numbers again, make videos, the AI's advice) and the tabs. Each tab is one job: the videos, the numbers, the
  // comments, the settings, the machines. The simple face has the same tabs; only its settings tab is the short one.
  const CH_TABS = [["stats", "Tổng quan", "chart"], ["videos", "Video", "film"], ["staff", "Nhân sự", "users"], ["factory", "Xưởng", "box"], ["comments", "Bình luận", "comment"], ["settings", "Thiết lập kênh", "sliders"], ["machines", "Máy", "cpu"]];
  const chanTab = (t) => (t === "overview" || !t ? "videos" : t);
  function chanFrame(key, tab) {
    const v = $v(), c = H.channels[key]; if (!v || !c) return;
    v.querySelector(":scope > #ch-frame")?.remove();
    const yt = c.youtube || {}, js = jobsOf(key).map(([, j]) => j);
    const act = js.filter((j) => GROUPS.active.includes(j.status)).length, aired = js.filter((j) => GROUPS.done.includes(j.status)).length, wait = js.filter((j) => isReview(j)).length;
    const tile = (inner, label, cls = "") => `<div class="sp-tile ${cls}">${inner}<small>${label}</small></div>`;
    const today = todayGain(yt, "views");
    const head = document.createElement("div"); head.id = "ch-frame"; head.className = "card ch-frame";
    // (the page's banner above already shows the channel's picture and name)
    head.innerHTML = `<div class="chf-top"><div class="chf-name"><div class="muted chf-where">${yt.title ? `<a href="https://www.youtube.com/${yt.handle ? e(yt.handle) : `channel/${e(yt.id || "")}`}" target="_blank" rel="noopener">${SVC.yt} ${e(yt.handle || yt.title)}</a>` : `<button class="btn small primary" type="button" data-chf-link="youtube">Liên kết YouTube</button>`}${ytExpired(c) ? ` <button class="btn small primary" type="button" data-chf-link="youtube" title="Đăng nhập YouTube của kênh đã hết hạn">⚠ Kết nối lại YouTube</button>` : ""}${c.facebook ? ` · ${SVC.fb} ${e(c.facebook)}` : ""}</div></div>
        <div class="chf-acts">${c.has_logins && yt.title ? refreshBtn("chf-ref", "Cập nhật số") : ""}${adviceBtn(key, "btn small")}${boss() ? `<button type="button" class="btn small" id="chf-muse" title="Chọn nhân vật phụ trách kênh này">✦</button>` : ""}<a class="btn small primary" href="${href("c", key, "videos")}" data-chf-make>${icon("plus", "ic")} Tạo video</a></div></div>
      <div class="sp-tiles chf-tiles">${yt.title ? tile(cn(yt.subs, `${key}:subs`), "đăng ký") + tile(cn(yt.views, `${key}:views`), "lượt xem") + (yt.d28 ? tile(cn(yt.d28.views, `${key}:d28`), "28 ngày") : "") + (today != null ? tile(cn(today, `${key}:today:${new Date(now() + 7 * 3600000).toISOString().slice(0, 10)}`, "+"), "hôm nay", "up") : "") : ""}${yt.title ? "" : tile(`<b data-chf="air">${aired}</b>`, "đã đăng")}</div>
      <div class="pl-card chf-pulse" id="ch-pulse"></div>
      <nav class="chf-tabs" aria-label="Các trang của kênh">${CH_TABS.map(([t, label, ic]) => `<a href="${href("c", key, t)}" ${t === tab ? 'aria-current="page"' : ""}>${icon(ic, "ic")}<span>${label}</span>${t === "videos" && wait ? `<i class="chf-n">${wait}</i>` : ""}</a>`).join("")}</nav>`;
    v.prepend(head);
    head.addEventListener("click", (ev) => {
      const b = ev.target.closest("#chf-ref, #chf-muse, [data-chf-link], [data-chf-make]"); if (!b) return;
      if (b.id === "chf-ref") return refreshStats([key], b);
      if (b.id === "chf-muse") return giveMuse(key, `Chọn nhân vật phụ trách kênh ${c.name}`);
      if (b.dataset.chfLink) return link(key, b.dataset.chfLink);
      if (b.hasAttribute("data-chf-make") && tab === "videos") { ev.preventDefault(); const n = q("#nv-auto") || q("#nv-go"); q(".nv-card")?.scrollIntoView({ block: "start", behavior: "smooth" }); n?.focus({ preventScroll: true }); }
    });
  }
  function drawChannel() {
    const r = H.route, key = r.key, tab = chanTab(r.tab), lite = simple();
    const page = { videos: chanVideos, stats: chanOverview, comments: (k) => simpleChannel(k, "comments"), staff: (k) => channelForm(k, false, ["review", "comments"], "Nhân sự"), factory: (k) => channelForm(k, false, ["gen", "voice", "look", "subs"], "Xưởng"),
      settings: (k) => channelForm(k, false, ["basic", "content", "title", "youtube", "facebook", "source"], "Thiết lập kênh"), form: (k) => channelForm(k, true), machines: chanMachines }[tab] || chanVideos;
    const out = page(key);
    chanFrame(key, tab);
    pulseInto(key);
    if (ytExpired(H.channels[key])) setTimeout(() => ytGate(key), 0);   // its YouTube login expired: connect again first
    if (out?.then) return out.then((x) => { chanFrame(key, tab); pulseInto(key); return x; });
    return out;
  }
  function chanOverview(key) {
    const c = H.channels[key], cfg = cfgOf(c), yt = c.youtube || {}, f = c.fb || {}, js = jobsOf(key).map(([, j]) => j), able = runners(key);
    $v().innerHTML = `${noCat()}${ownNote(c)}<div class="card"><h2 style="margin:0 0 6px">Số liệu chi tiết</h2>${ytLongNote(c)}${yppBox(c)}<div hidden>${avatar(c, 64)}
        <div style="flex:1;min-width:220px"><h2 style="margin:0">${e(c.name)}${boss() ? ' <button type="button" class="btn small" id="ch-muse" style="vertical-align:middle;margin-left:8px" title="Chọn nhân vật phụ trách kênh này: mặt cô ấy trên thẻ kênh, banner và mọi thông báo về kênh">✦ Nhân vật phụ trách</button>' : ""}</h2><div class="muted">${e(H.cat?.languages?.[cfg.language]?.label || cfg.language)} · ${cfg.format === "short" ? `Short dọc ${cfg.duration_sec} giây` : `Video dài ${cfg.duration_min} phút`}${cfg.niche ? ` · ${e(cfg.niche)}` : ""}</div></div>
        </div>
      ${chanStats(c, key, yt, f, js)}</div>
      ${yt.title && c.has_logins ? `<div class="card"><details class="sp-fold ch-fold" id="ch-fold"><summary>${icon("chart", "ic")} Biểu đồ kênh <small>lượt xem từng ngày, video và Shorts, nguồn, quốc gia</small></summary><div class="ch-box" id="ch-chan" style="margin-top:10px"></div></details></div>` : ""}
      <div class="card"><div class="head"><h2><span class="svc-pair">${SVC.yt}${SVC.fb}</span> YouTube &amp; Facebook</h2></div>
        <div class="grid">
          <div><label class="svc-lbl">${SVC.yt} YouTube</label>${yt.title ? `<div class="yt-face">${yt.avatar ? `<img class="yt-ava" src="${e(yt.avatar)}" alt="" referrerpolicy="no-referrer" loading="lazy">` : ""}<div><b>${e(yt.title)}</b>${yt.handle ? ` <span class="muted">${e(yt.handle)}</span>` : ""}</div></div>
            ${yt.banner ? `<a class="yt-banner" href="${e(yt.banner)}=w2560" target="_blank" rel="noopener noreferrer" title="Ảnh bìa đang dùng trên YouTube (bấm để xem cỡ lớn)"><img src="${e(yt.banner)}=w1280" alt="Ảnh bìa YouTube hiện tại" referrerpolicy="no-referrer" loading="lazy"><i>Ảnh bìa hiện tại</i></a>` : `<div class="muted" style="font-size:12px;margin-top:4px">Chưa có ảnh bìa: bấm “Cập nhật thông số” để lấy từ YouTube.</div>`}` : '<div class="muted">Chưa kết nối</div>'}
            ${ytExpired(c) ? `<div class="job-off" role="alert" style="margin-top:8px">⚠ <b>Đăng nhập YouTube đã hết hạn</b>${c.yt_expired.at ? ` (${e(ago(c.yt_expired.at))})` : ""}: các máy không đăng được video lên kênh này cho tới khi kết nối lại.</div>` : ""}
            <div class="row" style="gap:6px;margin-top:6px"><button class="btn small ${yt.title && !ytExpired(c) ? "" : "primary"}" data-link="youtube">${ytExpired(c) ? "Kết nối lại YouTube" : yt.title ? "Đổi tài khoản" : "Kết nối YouTube"}</button>${yt.title ? '<button class="btn small" data-unlink="youtube">Ngắt</button>' : ""}</div></div>
          <div><label class="svc-lbl">${SVC.fb} Trang Facebook</label>${c.facebook ? `<div><b>${e(c.facebook)}</b></div>` : '<div class="muted">Chưa kết nối</div>'}
            <div class="row" style="gap:6px;margin-top:6px"><button class="btn small ${c.facebook ? "" : "primary"}" data-link="facebook">${c.facebook ? "Đổi Trang" : "Kết nối Facebook"}</button>${c.facebook ? '<button class="btn small" data-unlink="facebook">Ngắt</button>' : ""}</div></div>
        </div>
        ${yt.stats_at || f.stats_at ? `<div class="muted" style="margin-top:8px;font-size:12.5px">Cập nhật ${ago(Math.max(yt.stats_at || 0, f.stats_at || 0))}</div>` : ""}</div>
      <div class="card"><div class="head"><h2>Máy chạy kênh</h2><a class="btn small" href="${href("c", key, "machines")}">Chọn máy</a></div>
        ${able.length ? `<div>${able.map((id) => `<span class="badge ${live(id) ? "ok" : ""}">${e(wname(id))}${live(id) ? "" : " (tắt)"}</span>`).join(" ")}</div>` : note("Chưa có máy nào đủ điều kiện chạy kênh này. Xem trang <b>Máy chạy kênh</b> để biết máy thiếu gì.", "warn")}</div>`;
    const fold = q("#ch-fold"); if (fold) { try { fold.open = sessionStorage.getItem("vf-ch-fold") !== "0"; } catch { fold.open = true; } if (fold.open) chartInto(q("#ch-chan"), key, ""); fold.addEventListener("toggle", () => { try { sessionStorage.setItem("vf-ch-fold", fold.open ? "1" : "0"); } catch {} if (fold.open) chartInto(q("#ch-chan"), key, ""); }); }
    const box = q("[data-jobs]");
    if (box) drawJobList(box);
    q("#ch-muse")?.addEventListener("click", () => giveMuse(key, `Chọn nhân vật phụ trách kênh ${c.name}`));
    // The name, picture and numbers are a copy taken from YouTube / Facebook. A copy older than ten minutes is taken
    // again when the page opens, and one older than a minute when the person comes back to this tab (from YouTube
    // Studio, say): a new profile picture shows without pressing anything. The page is redrawn only if it changed.
    const fresh = (maxAge) => {
      const ch = H.channels[key], at = Math.max(ch?.youtube?.stats_at || 0, ch?.fb?.stats_at || 0);
      H.statsTried = H.statsTried || {};
      if (!ch?.has_logins || now() - at < maxAge || now() - (H.statsTried[key] || 0) < 60000) return;
      H.statsTried[key] = now();
      const seen = (x) => JSON.stringify([x?.youtube?.avatar, x?.youtube?.title, x?.youtube?.handle, x?.facebook, x?.fb?.avatar]), before = seen(ch);
      R().fn("linkStats", { channel: key }).then(loadChannels).then(() => { if (seen(H.channels[key]) !== before && !q("#modal-box:not(:empty)") && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) render(); }).catch(() => {});
    };
    fresh(600000);
    if (H.statsWake) document.removeEventListener("visibilitychange", H.statsWake);
    H.statsWake = () => { if (!document.hidden && H.route.page === "channel" && H.route.key === key) fresh(60000); };
    document.addEventListener("visibilitychange", H.statsWake);
    $v().onclick = (ev) => {
      const b = ev.target.closest("[data-link],[data-unlink],[data-stats]");
      if (!b) return;
      if (b.dataset.link) return link(key, b.dataset.link);
      if (b.dataset.unlink) { unlinkAsk(key, b.dataset.unlink, b); return; }
      run(async () => { const r = await R().fn("linkStats", { channel: key }); await loadChannels(); render(); if (r.errors?.length) throw new Error(r.errors.join("; ")); }, "Đã cập nhật thông số.");
    };
  }
  // ---------------------------------------------------------------- a channel that already exists: Claude's advice
  // Claude (on a machine that has it) searches the market, reads the numbers of the channel's own videos and answers
  // with: how promising the direction is, the settings to change, a new description and avatar, videos to take down,
  // videos to make next. Nothing changes until the owner presses the button of that very item.
  // the two services' marks, beside their names
  const SVC = {
    yt: '<svg class="svc yt" viewBox="0 0 28 20" aria-hidden="true"><rect width="28" height="20" rx="5" fill="#ff0033"/><path d="M11 5.5v9l8-4.5z" fill="#fff"/></svg>',
    fb: '<svg class="svc fb" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="12" fill="#0866ff"/><path d="M13.3 24v-8.6h2.9l.45-3.4H13.3V9.85c0-.98.28-1.65 1.68-1.65h1.8V5.17A24 24 0 0 0 14.15 5C11.6 5 9.86 6.56 9.86 9.42V12H7v3.4h2.86V24z" fill="#fff"/></svg>',
  };
  const AKEY = (key) => `vf-advise-${R().uid()}-${key}`;
  // advice is for now, not to keep: a day later the answer is forgotten (with the pictures drawn for it); what was
  // typed in the form and the machine chosen stay. It lives in this browser only.
  const ADVICE_DAYS = 1;
  const adviceFresh = (saved) => {
    if (saved.task || (saved.at ? now() - saved.at < ADVICE_DAYS * 86400000 : !saved.result)) return saved;   // an answer of unknown age (older pages) goes too
    const { result, at, by, gone, sent, art, ...rest } = saved;   // eslint-disable-line no-unused-vars
    return rest;
  };
  function advisorBox(key) {
    const box = q("#adv"); if (!box) return;
    const c = H.channels[key] || {}, yt = c.youtube || {};
    let saved = {}; try { saved = adviceFresh(JSON.parse(localStorage.getItem(AKEY(key)) || "{}") || {}); localStorage.setItem(AKEY(key), JSON.stringify(saved)); } catch {}
    const store = (x) => { saved = { ...saved, ...x }; try { localStorage.setItem(AKEY(key), JSON.stringify(saved)); } catch {} };
    const can = machines().filter(nicheCan), pick = can.includes(saved.machine) ? saved.machine : can[0] || "";
    // the simple pages: the fold is the title, one line says what it does, the machine/model/target are chosen by themselves
    const lite = simple(), hide = lite ? ' hidden' : "";
    box.innerHTML = `${lite ? '<span id="av-state" role="status" style="font-size:13px"></span>' : `<div class="head"><h2 style="margin:0">AI tư vấn kênh</h2><span id="av-state" role="status" style="font-size:13px"></span></div>`}
      <div class="muted">${lite ? "AI xem số liệu kênh rồi đề xuất cách làm tốt hơn. Không có gì thay đổi cho tới khi bạn bấm áp dụng." : "AI tra cứu thị trường, đọc số liệu từng video của kênh rồi đề xuất: tiềm năng của hướng đi, thiết lập nên chỉnh, mô tả và ảnh đại diện mới, video nên gỡ, video nên làm tiếp. <b>Không có gì thay đổi</b> cho tới khi bạn bấm áp dụng từng mục."}</div>
      <div class="row" style="margin-top:10px;align-items:end;gap:10px">
        <div style="flex:1;min-width:220px"><label for="av-hint">Muốn AI xem kỹ điều gì? (không bắt buộc)</label><input id="av-hint" value="${e(saved.hint || "")}" placeholder="Vd: view giảm một tháng nay; có nên chuyển sang Shorts?"></div>
        <div class="fit" style="min-width:180px"${hide}><label for="av-machine">Máy chạy AI</label><select id="av-machine">${can.length ? can.map((id) => `<option value="${e(id)}" ${id === pick ? "selected" : ""}>${e(wname(id))}</option>`).join("") : '<option value="">Chưa có máy nào đang bật có AI</option>'}</select></div>
        <div class="fit" style="min-width:200px"${hide}><label for="av-ai">AI và model</label><select id="av-ai">${aiChoices(pick, saved.ai)}</select></div>
        <div class="fit" style="min-width:150px"${hide}><label for="av-target">Mục tiêu điểm</label><select id="av-target">${[0, 70, 80, 90, 100].map((t) => `<option value="${t}" ${(saved.target ?? 80) === t ? "selected" : ""}>${t ? `Lên ${t}/100` : "Không đặt"}</option>`).join("")}</select></div>
        <button class="btn primary fit" id="av-go" ${can.length ? "" : "disabled"}>${saved.result ? "Tư vấn lại" : "Xin tư vấn"}</button></div>
      ${can.length ? "" : lite ? `<div class="job-off" role="note" style="margin-top:8px">Máy đang tắt: bật máy rồi bấm lại.</div>` : `<div class="job-off" role="note" style="margin-top:8px">Chưa tư vấn lại được: không có máy nào đang bật có AI${machines().length ? ` (máy ${machines().map((id) => `<b>${e(wname(id))}</b>`).join(", ")} đang tắt)` : ""}. Bật máy rồi bấm lại.${saved.result ? ` Kết quả bên dưới là của lần tư vấn trước (${saved.at ? new Date(saved.at).toLocaleString("vi-VN") : "cũ"}), chưa theo thông số mới.` : ""}</div>`}
      ${yt.title ? "" : lite ? `<div class="muted" style="margin-top:8px;font-size:13px">Liên kết YouTube để AI đọc được số liệu video.</div>` : `<div class="job-off" role="note" style="margin-top:8px">Kênh chưa kết nối YouTube: AI chỉ nhận xét được hướng đi và thiết lập, không đọc được video, mô tả hay số liệu.</div>`}
      ${pick && behind(pick) ? `<div class="job-off" role="note" style="margin-top:8px">Máy <b>${e(wname(pick))}</b> đang chạy bản app ${e(verOf(pick))}; tư vấn kênh cần bản mới (${e(H.latest.tag)}). <a href="${href("m", pick)}">Cập nhật máy</a> rồi quay lại đây.</div>` : ""}
      <div id="av-out" style="margin-top:14px"></div>`;
    const state = q("#av-state"), out = q("#av-out"), ask = q("#av-go");
    q("#av-machine").onchange = (ev) => { q("#av-ai").innerHTML = aiChoices(ev.target.value, saved.ai); };
    const mmss = (sec) => `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
    const cfgNow = () => cfgOf(H.channels[key]);
    const FIELDS = [["niche", "Chủ đề chính"], ["audience", "Khán giả"], ["tone", "Giọng kể"], ["topics", "Các tuyến chủ đề"]];
    const asText = (k, v) => (k === "topics" ? (Array.isArray(v) ? v : String(v || "").split("\n")).map((t) => String(t).trim()).filter(Boolean).join("\n") : String(v || "").trim());
    // a picture drawn on a machine: its button, its state, the picture and what can be done with it
    const ART = { avatar: "ảnh đại diện", banner: "ảnh bìa" };
    const artBox = (kind, can) => { const a = saved.art?.[kind]; return `<div class="av-art" data-art="${kind}">
      ${a?.image ? `<img class="av-art-img ${kind}" src="${e(a.image)}" alt="${ART[kind]} máy vừa vẽ">` : ""}
      <div class="row" style="gap:8px;margin-top:8px;align-items:center;flex-wrap:wrap">
        <button class="btn small ${a?.image ? "" : "primary"}" data-art-go="${kind}" ${can && !a?.task ? "" : "disabled"}>🎨 ${a?.image ? "Vẽ lại" : `Vẽ ${ART[kind]} trên máy`}</button>
        ${a?.image ? `<button class="btn small" data-art-save="${kind}">Tải ảnh về</button>${kind === "banner" ? `<button class="btn small primary" data-art-put="banner" ${yt.title ? "" : 'disabled title="Kênh chưa kết nối YouTube"'}>Đặt làm ảnh bìa trên YouTube</button>` : ""}` : ""}
        <span class="muted" data-art-state="${kind}">${a?.task ? '<span class="badge run">Máy đang vẽ…</span>' : kind === "banner" && saved.sent?.banner && a?.image ? `<span class="badge ok">✓ Đã đặt làm ảnh bìa</span> ${ago(saved.sent.banner)}` : a?.image ? `vẽ trên ${e(wname(a.wid))}` : ""}</span></div></div>`; };
    const artSet = (kind, x) => store({ art: { ...(saved.art || {}), [kind]: x } });
    const artFull = async (kind) => { const a = saved.art?.[kind]; const r = await R().ask(a.wid, `/api/channel/art/${a.id}?full=1`, "GET", undefined, 90000); if (r?.status !== "done" || !r.image) throw new Error("Máy không còn giữ ảnh này (máy đã khởi động lại hoặc quá một giờ). Bấm Vẽ lại."); return r.image; };
    const artPoll = async (kind) => {
      for (;;) {
        const a = saved.art?.[kind]; if (!a?.task || !q("#av-state") || q("#av-state") !== state) return;
        await new Promise((z) => setTimeout(z, 5000));
        let r; try { r = await R().ask(a.wid, `/api/channel/art/${a.id}`, "GET", undefined, 30000); } catch { continue; }
        const st = q(`[data-art-state="${kind}"]`);
        if (r?.status === "running") { if (st) st.innerHTML = `<span class="badge run">Máy đang vẽ… ${mmss(r.elapsed || 0)}</span>`; continue; }
        if (r?.status === "done") { artSet(kind, { wid: a.wid, id: a.id, image: r.image }); draw(saved.result); say(`Đã vẽ xong ${ART[kind]}.`); return; }
        artSet(kind, null); draw(saved.result);
        const s2 = q(`[data-art-state="${kind}"]`); if (s2) s2.innerHTML = `<span class="err">${e(r?.status === "missing" ? "Máy đã khởi động lại giữa chừng; bấm vẽ lại." : r?.error || "Lỗi")}</span>`;
        return;
      }
    };
    // One step of the road to the target. What applying it means, said honestly: a step the advice below carries out
    // (settings, description, pictures, removals, next videos) leads there and shows when it is done; a step about how
    // the videos are written is added to the channel's script rules, so every new video follows it; a step only the owner
    // can do outside (a playlist, a post elsewhere) says so and can be ticked off.
    const SECT = { settings: ["Thiết lập kênh nên chỉnh", "settings"], description: ["Mô tả kênh trên YouTube", "desc"], avatar: ["Ảnh đại diện", "avatar"], banner: ["Ảnh bìa kênh", "banner"], remove: ["Video nên gỡ khỏi kênh", "gone"], videos: ["Video nên làm tiếp", ""] };
    const DAYN = { 2: "Hai", 3: "Ba", 4: "Tư", 5: "Năm", 6: "Sáu", 7: "Bảy", CN: "CN" };
    // What a step is, also for advice written before the AI said it: read from its words
    const kindOf = (x) => {
      const t = `${x.step || ""} ${x.how || ""}`;
      if (["settings", "description", "avatar", "banner", "remove", "rules", "titles", "schedule", "manual"].includes(x.apply) && !(x.apply === "rules" && /hẹn giờ|lịch đăng|bản gộp|shorts?\b/i.test(t))) return x.apply;
      if (/hẹn giờ|lịch đăng|đăng đều|làm sẵn|giữ đều|mỗi tuần \d|\b\d+\s*(tập|video)\s*\/\s*tuần|thứ (hai|ba|tư|năm|sáu|bảy)|chủ nhật/i.test(t) && !/bản gộp/i.test(t)) return "schedule";
      if (/bản gộp|gộp \d|tổng hợp|shorts?\b|cắt .*(clip|đoạn)|danh sách phát|playlist|cộng đồng|community|tiktok|facebook/i.test(t)) return "manual";
      if (/tiêu đề|title/i.test(t) && !/mô tả/i.test(t)) return "titles";
      return x.apply === "videos" ? "videos" : "rules";
    };
    // the posting days and time a step names (its own `schedule`, else its words: "Ba, Năm, Bảy", "20h", "6–9 tập")
    const schedOf = (x) => {
      const t = `${x.step || ""} ${x.how || ""}`, s0 = x.schedule || {};
      let days = String(s0.days || "");
      if (!days) { const m = [...t.matchAll(/\b(Hai|Ba|Tư|Năm|Sáu|Bảy|CN|Chủ nhật)\b/gi)].map((z) => z[1].toLowerCase()); const map = { hai: 2, ba: 3, "tư": 4, "năm": 5, "sáu": 6, "bảy": 7, cn: "CN", "chủ nhật": "CN" }; days = [...new Set(m.map((z) => map[z]).filter(Boolean))].join(","); }
      let time = String(s0.time || ""); if (!time) { const m = t.match(/\b(\d{1,2})\s*(?:h|giờ|:)(\d{2})?/i); if (m && +m[1] < 24) time = `${String(m[1]).padStart(2, "0")}:${m[2] || "00"}`; }
      let keep = +s0.keep_ready || 0; if (!keep) { const m = t.match(/(\d+)\s*[–-]\s*(\d+)\s*(tập|video)/i) || t.match(/(\d+)\s*(tập|video)\b/i); if (m) keep = Math.min(20, +(m[2] && /\d/.test(m[2]) ? m[2] : m[1]) || 0); }
      return { days, time: time || cfgNow().publish_time || "19:00", keep: keep || 6 };
    };
    // the concrete steps for what needs a person, when the advice did not write them
    const GUIDE = {
      shorts: ["Mở video tập dài trên YouTube Studio → Nội dung → chọn video → Chỉnh sửa → Cắt (hoặc dùng CapCut).", "Chọn 40–60 giây hài nhất ở đầu tập, xuất dạng dọc 9:16.", "Đăng làm Shorts: tiêu đề có tên nhân vật và câu hỏi gợi tò mò, thêm chữ “Xem tập đầy đủ” trên video.", "Trong Shorts → chọn “Video liên quan” trỏ về tập dài (YouTube Studio → Chi tiết → Video liên quan)."],
      gop: ["Chọn 4–6 tập cùng chủ đề đã đăng (mục Video của kênh → Tất cả video trên YouTube).", "Tải các tập đó từ máy làm video (trang video → Xem → Tải) hoặc YouTube Studio → Tải xuống.", "Ghép nối tiếp trong CapCut / Clipchamp, chèn tiêu đề từng tập ở đầu mỗi phần, xuất 16:9.", "Đăng Chủ nhật, tiêu đề dạng “Mùa rét ở làng – Trọn bộ 5 tập”, thêm chương (00:00 Tập 1 …) trong mô tả."],
      playlist: ["YouTube Studio → Danh sách phát → Danh sách phát mới.", "Đặt tên theo trụ cột / mùa (vd “Tết ở làng”), chế độ Công khai.", "Thêm các tập cùng chủ đề, sắp xếp theo thứ tự xem.", "Ở trang Tuỳ chỉnh kênh → Bố cục, thêm mục danh sách phát này lên trang chủ kênh."],
      groups: ["Facebook không cho ứng dụng nào đăng vào nhóm (đã bỏ từ 2024), nên việc này cần người.", "Vào 3–5 nhóm hoài niệm / đồng hương đúng khán giả, đọc luật nhóm (nhiều nhóm cấm link).", "Mỗi tuần 2–3 bài: kể một đoạn truyện bằng chữ, kèm 1 tranh trong tập, link tập để ở bình luận đầu tiên.", "Trả lời bình luận trong ngày đầu; không đăng một bài vào nhiều nhóm cùng lúc (dễ bị coi là spam)."],
      tiktok: ["TikTok chỉ cho đăng tự động với ứng dụng đã được TikTok duyệt, nên việc này cần người.", "Lấy file Shorts máy đã cắt (trang video → Xem → Tải) hoặc tải từ YouTube Studio.", "Đăng lên TikTok với 3–5 hashtag đúng chủ đề, ghi “tập đầy đủ trên YouTube: tên kênh” ở mô tả."],
      other: ["Làm theo mô tả của bước này.", "Xong thì bấm “Đánh dấu đã làm” để lần Tư vấn lại AI tính điểm cho bước này."],
    };
    const guideOf = (x) => (Array.isArray(x.guide) && x.guide.length ? x.guide : GUIDE[/nhóm|group/i.test(`${x.step} ${x.how}`) ? "groups" : /tiktok/i.test(`${x.step} ${x.how}`) ? "tiktok" : /shorts?\b|cắt/i.test(`${x.step} ${x.how}`) ? "shorts" : /bản gộp|gộp|tổng hợp/i.test(`${x.step} ${x.how}`) ? "gop" : /danh sách phát|playlist/i.test(`${x.step} ${x.how}`) ? "playlist" : "other"]);
    const roadStep = (x, i) => {
      const t0 = `${x.step || ""} ${x.how || ""}`, pl = /danh sách phát|playlist/i.test(t0);
      let k = kindOf(x);
      if (pl && k === "manual") k = /nhân vật|thế giới|cố định/i.test(t0) ? "rules" : "playlists";   // the playlist half has its own button below
      if (/thumbnail|hình thu nhỏ|ảnh thu nhỏ/i.test(t0)) k = "thumbs";
      if (/người xem (gửi|kể)|bạn kể|ký ức người xem|chuyện (của )?khán giả/i.test(t0)) k = "viewer";
      // what the system now does by itself: the weekly compilation and the Shorts cut from each episode
      if (k === "manual" && /bản gộp|gộp \d|tổng hợp|trọn bộ/i.test(t0)) k = "compile";
      else if (k === "manual" && /shorts?\b|reels?\b|cắt .*(clip|dọc)/i.test(t0) && !/nhóm|group/i.test(t0)) k = "shorts";
      const road = saved.road || {}, sec = SECT[k];
      const done = road[i] || (sec && sec[1] && (sec[1] === "gone" ? (saved.gone || []).length : saved.sent?.[sec[1]]));
      let acts = "", extra = "";
      if (sec) acts = `<button type="button" class="btn small primary" data-road-go="${e(sec[0])}">↓ ${k === "videos" ? "Tạo video" : "Làm"} ở mục “${e(sec[0])}”</button>`;
      else if (k === "rules" || k === "titles") {
        const line = String(x.rule || `${x.step}${x.how ? `: ${x.how}` : ""}`).replace(/\s+/g, " ").trim();
        extra = `<div class="av-rule">Sẽ thêm vào ô “${k === "titles" ? "Quy tắc đặt tiêu đề" : "Yêu cầu riêng cho AI khi viết"}”: “${e(line)}”. Mọi video làm sau sẽ theo.</div>`;
        acts = `<button type="button" class="btn small ${road[i] ? "" : "primary"}" data-road-rule="${i}">${road[i] ? "Thêm lại" : k === "titles" ? "Áp dụng vào tiêu đề các video sau" : "Áp dụng vào kịch bản các video sau"}</button>`;
      } else if (k === "playlists") {
        acts = "";
      } else if (k === "viewer") {
        const cfg = cfgNow(), nm = cfg.viewer_story_name && cfg.viewer_story_name !== "Chuyện bạn kể" ? cfg.viewer_story_name : (t0.match(/['‘“"]([^'’”"]{3,40})['’”"]/)?.[1] || "Chuyện bạn kể");
        extra = `<div class="av-sched" data-vs="${i}"><label>Mỗi tuần vào thứ <input data-vd value="${e(cfg.viewer_story_day || "6")}" style="width:60px"></label><label>Tên mục <input data-vn value="${e(nm)}" style="width:180px"></label>
          <div class="muted" style="font-size:12px">Tới ngày đó, máy đọc bình luận dưới 15 video gần nhất, AI chọn một ký ức người xem kể (dài, có thật, không có thông tin riêng tư) và xếp một tập mới kể lại ký ức đó, cảm ơn người gửi theo tên hiển thị. Kênh bật trả lời bình luận tự động thì máy còn cảm ơn ngay dưới bình luận. Nên nhắc người xem kể ký ức ở cuối mỗi tập (thêm vào “Yêu cầu riêng cho AI khi viết”).${cfg.viewer_story_day ? ` Đang bật: thứ ${e(cfg.viewer_story_day)}.` : ""}</div></div>`;
        acts = `<button type="button" class="btn small ${road[i] ? "" : "primary"}" data-road-vs="${i}">${cfg.viewer_story_day ? "Lưu mục người xem kể" : "Bật mục người xem kể mỗi tuần"}</button>`;
      } else if (k === "thumbs") {
        const cfg = cfgNow(), face = cfg.thumb_face || (t0.match(/mặt (?:thằng |cô |bé |ông |bà )?([A-ZĐ][\p{L}]+)/u)?.[1] || "");
        extra = `<div class="av-sched" data-thumb="${i}"><label style="flex:1 1 100%">Mẫu thumbnail <textarea data-tt rows="2" style="width:100%">${e(cfg.thumb_template || `${x.step}${x.how ? `. ${x.how}` : ""}`)}</textarea></label>
          <label>Nhân vật luôn có mặt <input data-tf value="${e(face)}" placeholder="tên trong dàn nhân vật" style="width:140px"></label>
          <div class="muted" style="font-size:12px">Áp dụng: AI vẽ mọi thumbnail theo mẫu này${face ? `, có mặt ${e(face)} vẽ theo ảnh chân dung của nhân vật (cần “Giữ mặt nhân vật” bật ở kênh)` : ""}; chữ trên thumbnail vốn đã giới hạn 2–4 chữ.${cfg.thumb_template ? " Đang có mẫu: sửa rồi bấm lưu." : ""}</div></div>`;
        acts = `<button type="button" class="btn small ${road[i] ? "" : "primary"}" data-road-thumb="${i}">${cfg.thumb_template ? "Lưu mẫu thumbnail" : "Áp dụng mẫu thumbnail cho mọi video sau"}</button>`;
      } else if (k === "compile") {
        const cfg = cfgNow(), day = (t0.match(/chủ nhật|\bCN\b/i) ? "CN" : (t0.match(/thứ (hai|ba|tư|năm|sáu|bảy)/i)?.[1] ? { hai: 2, ba: 3, "tư": 4, "năm": 5, "sáu": 6, "bảy": 7 }[t0.match(/thứ (hai|ba|tư|năm|sáu|bảy)/i)[1].toLowerCase()] : "CN"));
        const cnt = Math.min(10, Math.max(2, +(t0.match(/(\d+)\s*[–-]\s*(\d+)\s*tập/)?.[2] || t0.match(/(\d+)\s*tập/)?.[1] || 5)));
        const tm = (t0.match(/\b(\d{1,2})\s*(?:h|giờ)\b/i)?.[1] ? `${t0.match(/\b(\d{1,2})\s*(?:h|giờ)\b/i)[1].padStart(2, "0")}:00` : cfg.publish_time || "20:00");
        extra = `<div class="av-sched" data-comp="${i}"><label>Gộp vào <input data-cd value="${e(cfg.compile_day || day)}" style="width:60px"></label><label>tối đa <input data-cn type="number" min="2" max="10" value="${+cfg.compile_count || cnt}" style="width:60px"> tập</label><label>đăng lúc <input data-ct value="${e(cfg.compile_time || tm)}" style="width:80px"></label>
          <div class="muted" style="font-size:12px">Máy tự ghép các tập mới đăng trong tuần thành một video dài (có chương mục, ảnh bìa của tập đầu) và hẹn giờ đăng vào ngày đó.${cfg.compile_day ? ` Đang bật: ${e(cfg.compile_day)} lúc ${e(cfg.compile_time || "20:00")}.` : ""}</div></div>`;
        acts = `<button type="button" class="btn small ${road[i] ? "" : "primary"}" data-road-comp="${i}">${cfg.compile_day ? "Lưu bản gộp hằng tuần" : "Bật bản gộp hằng tuần"}</button>`;
      } else if (k === "shorts") {
        const cfg = cfgNow();
        extra = `<div class="av-rule">${cfg.shorts_teaser ? "✓ Đang bật: mỗi tập dài tự có một Shorts dọc cắt từ đoạn hay nhất AI chọn, phụ đề chữ lớn chạy theo lời đọc, đăng cùng giờ, mô tả có link về tập." : "Bật lên: mỗi tập dài tự cắt một Shorts dọc từ đoạn hay nhất AI chọn trong tập (khung 9:16, tên tập ở trên, phụ đề chữ lớn chạy theo lời đọc, “Xem tập đầy đủ” ở dưới), đăng cùng giờ với tập, mô tả có link về tập."}${/tiktok|reels?|facebook/i.test(t0) ? " Đăng lại lên TikTok / Facebook Reels: làm tay bằng file Shorts (TikTok và Reels chưa cho đăng tự động từ ứng dụng ngoài)." : ""}</div>`;
        acts = `<button type="button" class="btn small ${cfg.shorts_teaser ? "" : "primary"}" data-road-shorts="${i}" ${cfg.shorts_teaser ? "disabled" : ""}>${cfg.shorts_teaser ? "Đã bật tự cắt Shorts" : "Bật tự cắt Shorts từ mỗi tập"}</button>`;
      } else if (k === "schedule") {
        const sc = schedOf(x), cfg = cfgNow();
        extra = `<div class="av-sched" data-sched="${i}"><label>Đăng vào các thứ <input data-sd value="${e(sc.days)}" placeholder="vd 3,5,7 · để trống = mỗi ngày" style="width:180px"></label>
          <label>lúc <input data-st value="${e(sc.time)}" style="width:80px"></label><label>giữ sẵn <input data-sk type="number" min="0" max="20" value="${sc.keep}" style="width:70px"> video</label>
          <div class="muted" style="font-size:12px">Bấm áp dụng: kênh bật hẹn giờ đăng vào ${e(sc.days ? sc.days.split(",").map((d) => `thứ ${DAYN[d.trim()] || d}`).join(", ") : "mỗi ngày")} lúc ${e(sc.time)}; server luôn giữ ${sc.keep} video đã làm hoặc đang làm, thiếu thì tự tạo thêm (AI chọn chủ đề). Đang đặt: ${cfg.publish_time ? `${e(cfg.publish_time)}${cfg.publish_days ? ` vào ${e(cfg.publish_days)}` : " mỗi ngày"}` : "đăng ngay khi duyệt"}${+cfg.keep_ready ? `, giữ sẵn ${+cfg.keep_ready}` : ""}.</div></div>`;
        acts = `<button type="button" class="btn small ${road[i] ? "" : "primary"}" data-road-sched="${i}">${road[i] ? "Áp dụng lại lịch này" : "Áp dụng lịch đăng và giữ sẵn video"}</button>`;
      } else {
        extra = `<div class="av-guide"><b>Hệ thống chưa tự làm được việc này. Cách làm:</b><ol>${guideOf(x).map((g) => `<li>${e(g)}</li>`).join("")}</ol></div>`;
        acts = `<span class="badge">Việc làm tay</span><button type="button" class="btn small" data-road-done="${i}">${road[i] ? "Bỏ đánh dấu" : "Đánh dấu đã làm"}</button>`;
      }
      if (pl) {   // playlists by pillar and by season, made and kept by the server
        const P = (H.channels[key] || {}).playlists;   // read fresh: the channel was loaded again after the button
        extra += `<div class="av-rule">${P?.on ? `✓ Đang bật: mỗi video đăng tự vào danh sách phát của trụ cột của nó (${Object.keys(P.pillars || {}).length} danh sách đã có). Danh sách của trụ cột chỉ được tạo khi trụ cột đó có video đầu tiên, không tạo danh sách rỗng.` : "Bật lên: mỗi video đăng tự vào danh sách phát của trụ cột (Các tuyến chủ đề của kênh); danh sách của trụ cột chỉ được tạo khi có video đầu tiên, không tạo danh sách rỗng. 40 video gần nhất cũng được xếp vào."}</div>`;
        acts += `<button type="button" class="btn small ${P?.on ? "" : "primary"}" data-road-pl="${i}" ${yt.title ? "" : 'disabled title="Kênh chưa kết nối YouTube"'}>${P?.on ? "Xếp lại các video gần đây" : "Bật tự xếp video vào danh sách phát"}</button>`;
      }
      return `<li class="${done ? "done" : ""}"><span class="av-gain">+${+x.gain || 0}</span><div><b>${e(x.step || "")}</b>${x.when ? ` <span class="badge">${e(x.when)}</span>` : ""}${done ? ' <span class="badge ok">✓ Đã áp dụng</span>' : ""}
        <div class="muted">${e(x.how || "")}</div>${extra}<div class="row av-acts">${acts}</div></div></li>`;
    };
    const draw = (r) => {
      if (!r) { out.innerHTML = ""; return; }
      const cfg = cfgNow(), pot = r.potential || {}, set = r.settings || {}, why = r.settings_why || {}, vids = saved.vids || {};
      const changed = FIELDS.filter(([k]) => set[k] && asText(k, set[k]) !== asText(k, cfg[k]));
      const sc = Math.max(0, Math.min(100, +pot.score || 0)), tone = sc >= 70 ? "ok" : sc >= 45 ? "warn" : "bad";
      const lock = c.owner ? `disabled title="Kênh này chạy trên máy ${e(wname(c.owner))}: sửa thiết lập trên máy đó"` : "";
      const rm = (r.remove || []).filter((x) => !(saved.gone || []).includes(x.id));
      out.innerHTML = `
        <div class="vf-adv-top"><div class="vf-adv-score ${tone}"><b>${sc}</b><small>/100</small></div>
          <div><div><span class="badge ${tone}">${e(pot.verdict || "")}</span> <span class="badge">cạnh tranh ${e(pot.competition || "?")}</span> <span class="muted" style="font-size:12px">${saved.at ? `tư vấn lúc ${new Date(saved.at).toLocaleString("vi-VN")}` : ""}${saved.by ? ` · ${e(saved.by)}` : ""}</span></div>
            ${(() => {   // changes made after this score: it was given to the channel as it was then
              const done = [saved.sent?.desc && "mô tả", saved.sent?.avatar && "ảnh đại diện", saved.sent?.banner && "ảnh bìa", (saved.gone || []).length && `gỡ ${(saved.gone || []).length} video`].filter(Boolean);
              const made = jobsOf(key).filter(([, j]) => (+j.created || 0) > (saved.at || 0)).length;
              if (made) done.push(`${made} video mới`);
              return done.length ? `<div class="job-off" style="margin:8px 0 0;max-width:900px">Điểm này chấm cho kênh <b>lúc ${saved.at ? new Date(saved.at).toLocaleString("vi-VN") : "trước"}</b>. Sau đó đã có: ${e(done.join(", "))}. Điểm không tự đổi: bấm <b>Tư vấn lại</b> để AI chấm theo kênh bây giờ. Mô tả và ảnh đổi ngay; lượt xem và người đăng ký thì cần vài ngày mới lên.</div>` : "";
            })()}
            <p style="margin:8px 0 0;max-width:900px">${e(r.summary || "")}</p>
            ${(() => {   // the five parts of the score, the same rubric every time
              const P = r.score_parts; if (!P) return "";
              const parts = [["demand", "Nhu cầu", 25], ["gap", "Khoảng trống", 20], ["fit", "Độ khớp", 20], ["packaging", "Đóng gói", 15], ["traction", "Sức kéo", 20]];
              return `<div class="av-parts">${parts.map(([k, l, max]) => `<div class="av-part" title="${l}: ${+P[k] || 0}/${max}"><span>${l}</span><i><b style="width:${Math.round(((+P[k] || 0) / max) * 100)}%"></b></i><em>${+P[k] || 0}/${max}</em></div>`).join("")}</div>`;
            })()}
            ${pot.demand ? `<p class="muted" style="margin:6px 0 0;max-width:900px"><b>Nhu cầu:</b> ${e(pot.demand)}</p>` : ""}${pot.note ? `<p class="muted" style="margin:4px 0 0;max-width:900px"><b>Đối thủ:</b> ${e(pot.note)}</p>` : ""}</div></div>

        ${(r.roadmap || []).length ? `<h3 class="vf-adv-h">Lộ trình${saved.target ? ` lên ${saved.target}/100` : " tăng điểm"} <small class="muted">${sc} → ${Math.min(100, sc + (r.roadmap || []).reduce((n, x) => n + (+x.gain || 0), 0))} nếu làm hết</small></h3>
          ${r.target_note ? `<div class="muted" style="margin-bottom:8px;max-width:900px">${e(r.target_note)}</div>` : ""}
          <ol class="av-road">${(r.roadmap || []).map((x, i) => roadStep(x, i)).join("")}</ol>` : ""}

        <h3 class="vf-adv-h">Thiết lập kênh nên chỉnh</h3>
        ${changed.length ? `<div class="table-wrap"><table class="av-set"><thead><tr><th>Mục</th><th>Đang đặt</th><th>AI đề xuất</th><th></th></tr></thead><tbody>${changed.map(([k, label]) => `<tr><td><b>${label}</b></td>
            <td class="muted" style="white-space:pre-line">${e(asText(k, cfg[k]) || "(trống)")}</td><td><div style="white-space:pre-line">${e(asText(k, set[k]))}</div>${why[k] ? `<div class="muted" style="font-size:12px;margin-top:4px">Vì: ${e(why[k])}</div>` : ""}</td>
            <td><button class="btn small" data-av-set="${k}" ${lock}>Áp dụng</button></td></tr>`).join("")}</tbody></table></div>
          ${changed.length > 1 ? `<div style="margin-top:8px"><button class="btn small primary" data-av-set="*" ${lock}>Áp dụng cả ${changed.length} mục</button></div>` : ""}`
          : '<div class="muted">Các thiết lập chủ đề, khán giả, giọng kể và tuyến chủ đề đã khớp với đề xuất.</div>'}

        ${r.voice?.id ? (() => {
          const cfg = cfgNow(), same = r.voice.id === cfg.tts_voice && (!r.voice.pace || r.voice.pace === (cfg.voice_pace || ""));
          const PACE = { calm: "chậm rãi", natural: "tự nhiên", brisk: "nhanh" };
          return `<h3 class="vf-adv-h">Giọng đọc</h3>
            <div class="av-voice"><div><span class="muted">Đang dùng:</span> <b>${e(cfg.tts_voice || "giọng mặc định")}</b>${cfg.voice_pace ? ` · ${e(PACE[cfg.voice_pace] || cfg.voice_pace)}` : ""}</div>
            <div><span class="muted">AI đề xuất:</span> <b>${e(r.voice.id)}</b>${r.voice.accent ? ` <span class="badge">giọng ${e(r.voice.accent)}</span>` : ""}${r.voice.pace ? ` <span class="badge">${e(PACE[r.voice.pace] || r.voice.pace)}</span>` : ""}</div>
            ${r.voice.why ? `<div class="muted" style="max-width:900px">${e(r.voice.why)}</div>` : ""}
            <div class="row av-acts"><button type="button" class="btn small" id="av-voice-try">▶ Nghe thử</button><button type="button" class="btn small ${same ? "" : "primary"}" id="av-voice-go" ${same ? "disabled" : ""} ${c.owner ? `disabled title="Kênh này chạy trên máy ${e(wname(c.owner))}: đổi giọng trên máy đó"` : ""}>${same ? "✓ Đang dùng giọng này" : "Dùng giọng này cho các video sau"}</button><audio id="av-voice-audio" controls hidden style="height:32px"></audio></div></div>`;
        })() : ""}

        <h3 class="vf-adv-h">Mô tả kênh trên YouTube</h3>
        ${saved.sent?.desc ? `<div class="av-done"><span class="badge ok">✓ Đã cập nhật lên YouTube</span> <span class="muted">${ago(saved.sent.desc)}</span></div><details class="vf-more" style="margin-top:6px"><summary>Xem hoặc sửa rồi gửi lại</summary><div style="margin-top:8px">` : ""}
        ${r.description_why ? `<div class="muted" style="margin-bottom:6px">${e(r.description_why)}</div>` : ""}
        <label for="av-desc">Mô tả mới (sửa được trước khi gửi)</label><textarea id="av-desc" rows="6" maxlength="1000">${e(r.description || "")}</textarea>
        <label for="av-kw" style="margin-top:8px">Từ khoá kênh (cách nhau bằng dấu phẩy)</label><input id="av-kw" value="${e((r.keywords || []).join(", "))}">
        ${saved.cur?.description !== undefined ? `<details class="vf-more" style="margin-top:6px"><summary>Mô tả đang có trên YouTube</summary><div style="white-space:pre-line;margin-top:6px">${e(saved.cur.description || "(trống)")}</div><div class="muted" style="margin-top:6px">Từ khoá: ${e(saved.cur.keywords || "(không có)")}</div></details>` : ""}
        <div style="margin-top:8px"><button class="btn small primary" id="av-desc-go" ${yt.title ? "" : 'disabled title="Kênh chưa kết nối YouTube"'}>Cập nhật mô tả và từ khoá lên YouTube</button></div>
        ${saved.sent?.desc ? "</div></details>" : ""}

        <h3 class="vf-adv-h">Ảnh đại diện</h3>
        <div>${e(r.avatar?.idea || "")}</div>
        ${r.avatar?.prompt ? `<details class="av-pr"><summary>Câu lệnh vẽ ảnh</summary><pre class="log" id="av-prompt" style="white-space:pre-wrap;max-height:140px">${e(r.avatar.prompt)}</pre><button class="btn small" id="av-copy" style="margin-top:6px">Chép câu lệnh</button></details>` : ""}
        ${artBox("avatar", !!(r.avatar?.prompt || r.avatar?.idea))}
        <div class="muted" style="margin-top:6px">YouTube không cho ứng dụng đổi ảnh đại diện thay bạn: vẽ xong, tải ảnh về rồi đặt trong YouTube Studio.${yt.channel_id ? ` <a href="https://studio.youtube.com/channel/${e(yt.channel_id)}/editing/profile" target="_blank" rel="noopener">Mở YouTube Studio ↗</a>` : ""}</div>

        ${r.banner?.idea ? `<h3 class="vf-adv-h">Ảnh bìa kênh</h3><div>${e(r.banner.idea)}</div>${artBox("banner", true)}
          <div class="muted" style="margin-top:6px">Máy vẽ tranh nền không có chữ (máy vẽ viết chữ hay sai); ảnh bìa đặt được thẳng lên YouTube từ đây. Trên điện thoại YouTube chỉ hiện dải giữa của ảnh.</div>` : ""}

        <h3 class="vf-adv-h">Video nên gỡ khỏi kênh${rm.length ? ` (${rm.length})` : ""}</h3>
        ${rm.length ? `<div class="table-wrap"><table class="av-set av-rm"><thead><tr><th>Gỡ</th><th>Video</th><th class="num">Lượt xem</th><th>Đăng lúc</th><th>Vì sao</th></tr></thead><tbody>${rm.map((x) => { const v = vids[x.id] || []; return `<tr><td><label class="av-tick"><input type="checkbox" data-av-rm="${e(x.id)}" aria-label="Chọn video ${e(v[2] || x.title || x.id)}"><span>Gỡ video này</span></label></td>
            <td><a href="https://youtu.be/${e(x.id)}" target="_blank" rel="noopener">${e(v[2] || x.title || x.id)}</a></td><td class="num">${v.length ? nf(v[0]) : "—"}</td><td class="muted">${e(v[1] || "")}</td><td>${e(x.why || "")}</td></tr>`; }).join("")}</tbody></table></div>
          <div class="row" style="gap:10px;margin-top:8px;align-items:center"><button class="btn small danger" id="av-rm-go" ${boss() ? "" : 'disabled title="Chỉ Admin tổng xoá được video trên YouTube"'}>Xoá các video đã tích trên YouTube</button><span class="muted">Chưa tích video nào thì không có gì bị xoá. Xoá trên YouTube là vĩnh viễn: mất lượt xem, bình luận và đường link.</span></div>`
          : '<div class="muted">AI không thấy video nào đáng gỡ.</div>'}

        <h3 class="vf-adv-h">Video nên làm tiếp</h3>
        ${(r.next_videos || []).length ? `<ol style="margin:0;padding-left:22px;line-height:1.7">${r.next_videos.map((t) => `<li>${e(t)}</li>`).join("")}</ol><div style="margin-top:8px"><button class="btn small" id="av-next">Đưa ${r.next_videos.length} tiêu đề này vào ô tạo video</button></div>` : '<div class="muted">Không có gợi ý.</div>'}
        ${(r.sources || []).length ? `<details class="vf-more" style="margin-top:12px"><summary>Nguồn AI đã đọc (${r.sources.length})</summary><ul style="margin:6px 0 0;padding-left:20px">${r.sources.slice(0, 20).map((x) => `<li>${/^https?:\/\//.test(x.url || "") ? `<a href="${e(x.url)}" target="_blank" rel="noopener noreferrer">${e(x.title || x.url)}</a>` : e(x.title || "")}</li>`).join("")}</ul></details>` : ""}`;
    };
    out.onclick = (ev) => {
      const r = saved.result; if (!r) return;
      if (ev.target.closest("#av-voice-try")) {
        const wid = q("#av-machine")?.value, btn = ev.target.closest("#av-voice-try");
        if (!wid || !live(wid)) return void say("Chọn một máy đang bật ở ô “Máy chạy AI” phía trên để đọc thử.", true);
        btn.disabled = true; btn.textContent = "Đang đọc thử…";
        return void R().ask(wid, "/api/voices/preview", "POST", { config: { ...cfgNow(), tts_voice: r.voice.id, ...(r.voice.pace ? { voice_pace: r.voice.pace } : {}) }, b64: true }, 120000)
          .then((res) => { const a = q("#av-voice-audio"); if (a && res?.audio) { a.src = res.audio; a.hidden = false; a.play().catch(() => {}); } })
          .catch((err) => say(err.message || "Chưa đọc thử được.", true)).finally(() => { btn.disabled = false; btn.textContent = "▶ Nghe thử"; });
      }
      if (ev.target.closest("#av-voice-go")) return run(async () => {
        await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgNow(), tts_voice: r.voice.id, ...(r.voice.pace ? { voice_pace: r.voice.pace } : {}) }), at: now(), from: "portal" });
        await bump().catch(() => {});
        store({ sent: { ...(saved.sent || {}), voice: now() } });
        await loadChannels(); draw(saved.result);
      }, `Đã đổi giọng đọc sang ${r.voice.id}: các video làm từ giờ dùng giọng này.`);
      const rgo = ev.target.closest("[data-road-go]");   // (not "go": that is the page's own go() used below)
      if (rgo) { const h = [...out.querySelectorAll("h3.vf-adv-h")].find((x) => x.textContent.trim().startsWith(rgo.dataset.roadGo)); h?.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
      const rr = ev.target.closest("[data-road-rule]"), rd = ev.target.closest("[data-road-done]");
      if (rd) { const k = rd.dataset.roadDone, road = { ...(saved.road || {}) }; if (road[k]) delete road[k]; else road[k] = now(); store({ road }); return void draw(saved.result); }
      const rp = ev.target.closest("[data-road-pl]");
      if (rp) {
        rp.disabled = true;
        return run(async () => {
          const res = await R().fn("linkPlaylists", { channel: key });
          store({ road: { ...(saved.road || {}), [rp.dataset.roadPl]: now() }, sent: { ...(saved.sent || {}), playlists: now() } });
          await loadChannels(); draw(saved.result);
          if (res.failed) say(`Đã tạo danh sách phát; xếp video cũ chưa xong: ${res.failed}`, true);
        }, "Đã bật: video đăng từ giờ tự vào danh sách phát của trụ cột (danh sách tạo khi có video đầu tiên).").finally(() => { rp.disabled = false; });
      }
      const rvs = ev.target.closest("[data-road-vs]");
      if (rvs) {
        const b4 = out.querySelector(`[data-vs="${rvs.dataset.roadVs}"]`), day = b4.querySelector("[data-vd]").value.trim(), nm = b4.querySelector("[data-vn]").value.trim().slice(0, 40) || "Chuyện bạn kể";
        if (!/^[\s\d,CNcn]+$/.test(day)) return void say("Thứ ghi bằng số 2–7 hoặc CN, vd 6 = thứ Sáu.", true);
        return run(async () => {
          const cfg = cfgNow(), ask = `- Cuối mỗi tập mời người xem kể ký ức của họ trong phần bình luận để lên mục “${nm}”.`;
          await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfg, viewer_story_day: day, viewer_story_name: nm, script_rules: String(cfg.script_rules || "").includes(ask) ? cfg.script_rules : (cfg.script_rules ? String(cfg.script_rules).replace(/\s+$/, "") + "\n" : "") + ask }), at: now(), from: "portal" });
          await bump().catch(() => {});
          store({ road: { ...(saved.road || {}), [rvs.dataset.roadVs]: now() }, sent: { ...(saved.sent || {}), viewer: now() } });
          await loadChannels(); draw(saved.result);
        }, `Đã bật “${nm}” vào thứ ${day} mỗi tuần, và thêm lời mời người xem kể ký ức ở cuối mỗi tập (cần bản app mới trên máy).`);
      }
      const rth = ev.target.closest("[data-road-thumb]");
      if (rth) {
        const b3 = out.querySelector(`[data-thumb="${rth.dataset.roadThumb}"]`), tpl = b3.querySelector("[data-tt]").value.trim().slice(0, 600), face = b3.querySelector("[data-tf]").value.trim().slice(0, 60);
        return run(async () => {
          await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgNow(), thumb_template: tpl, thumb_face: face }), at: now(), from: "portal" });
          await bump().catch(() => {});
          store({ road: { ...(saved.road || {}), [rth.dataset.roadThumb]: now() }, sent: { ...(saved.sent || {}), thumbs: now() } });
          await loadChannels(); draw(saved.result);
        }, `Đã lưu mẫu thumbnail${face ? ` (luôn có ${face})` : ""}: mọi video làm từ giờ theo mẫu này (cần bản app mới trên máy).`);
      }
      const rcm = ev.target.closest("[data-road-comp]"), rsh = ev.target.closest("[data-road-shorts]");
      if (rcm) {
        const b2 = out.querySelector(`[data-comp="${rcm.dataset.roadComp}"]`), day = b2.querySelector("[data-cd]").value.trim(), cnt = Math.max(2, Math.min(10, Math.round(+b2.querySelector("[data-cn]").value || 5))), tm = b2.querySelector("[data-ct]").value.trim();
        if (!/^\d{1,2}:\d{2}$/.test(tm)) return void say("Giờ đăng dạng HH:MM, vd 20:00.", true);
        return run(async () => {
          await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgNow(), compile_day: day, compile_count: cnt, compile_time: tm.padStart(5, "0") }), at: now(), from: "portal" });
          await bump().catch(() => {});
          store({ road: { ...(saved.road || {}), [rcm.dataset.roadComp]: now() }, sent: { ...(saved.sent || {}), compile: now() } });
          await loadChannels(); draw(saved.result);
        }, `Đã bật bản gộp: ${day || "—"} lúc ${tm}, tối đa ${cnt} tập. Máy làm bản gộp vào ngày đó (cần bản app mới).`);
      }
      if (rsh) return run(async () => {
        await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgNow(), shorts_teaser: true, shorts_seconds: +cfgNow().shorts_seconds || 50 }), at: now(), from: "portal" });
        await bump().catch(() => {});
        store({ road: { ...(saved.road || {}), [rsh.dataset.roadShorts]: now() }, sent: { ...(saved.sent || {}), shorts: now() } });
        await loadChannels(); draw(saved.result);
      }, "Đã bật: mỗi tập dài từ giờ tự có một Shorts dẫn về tập (cần bản app mới trên máy).");
      const rs = ev.target.closest("[data-road-sched]");
      if (rs) {
        const box = out.querySelector(`[data-sched="${rs.dataset.roadSched}"]`), days = box.querySelector("[data-sd]").value.trim(), time = box.querySelector("[data-st]").value.trim(), keep = Math.max(0, Math.min(20, Math.round(+box.querySelector("[data-sk]").value || 0)));
        if (!/^\d{1,2}:\d{2}$/.test(time)) return void say("Giờ đăng dạng HH:MM, vd 20:00.", true);
        if (days && !/^[\s\d,CNcn]+$/.test(days)) return void say("Các thứ ghi bằng số, cách nhau dấu phẩy: 2–7 là thứ Hai–Bảy, CN là Chủ nhật. Vd 3,5,7.", true);
        return run(async () => {
          await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgNow(), publish_time: time.padStart(5, "0"), publish_days: days, keep_ready: keep }), at: now(), from: "portal" });
          await bump().catch(() => {});
          store({ road: { ...(saved.road || {}), [rs.dataset.roadSched]: now() }, sent: { ...(saved.sent || {}), schedule: now() } });
          await loadChannels(); draw(saved.result);
        }, `Đã đặt lịch: ${days ? `thứ ${days}` : "mỗi ngày"} lúc ${time}${keep ? `, server giữ sẵn ${keep} video` : ""}. Video làm xong tự hẹn giờ vào khung trống kế tiếp.`);
      }
      if (rr) {
        const x = (r.roadmap || [])[+rr.dataset.roadRule]; if (!x) return;
        const field = kindOf(x) === "titles" ? "title_rules" : "script_rules";
        const line = `- ${String(x.rule || `${x.step}${x.how ? `: ${x.how}` : ""}`).replace(/\s+/g, " ").trim()}`;
        return run(async () => {
          const cfg = cfgNow(), cur = String(cfg[field] || "");
          if (!cur.includes(line)) await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfg, [field]: (cur ? cur.replace(/\s+$/, "") + "\n" : "") + line }), at: now(), from: "portal" });
          store({ road: { ...(saved.road || {}), [rr.dataset.roadRule]: now() }, sent: { ...(saved.sent || {}), rules: now() } });
          await loadChannels(); draw(saved.result);
        }, field === "title_rules" ? "Đã thêm vào “Quy tắc đặt tiêu đề” của kênh: các video làm từ giờ sẽ theo." : "Đã thêm vào “Yêu cầu riêng cho AI khi viết” của kênh: các video làm từ giờ sẽ theo. Xem hoặc sửa ở Thiết lập kênh.");
      }
      const setB = ev.target.closest("[data-av-set]");
      if (setB) {
        const cfg = cfgNow(), ks = setB.dataset.avSet === "*" ? FIELDS.map(([k]) => k).filter((k) => r.settings?.[k] && asText(k, r.settings[k]) !== asText(k, cfg[k])) : [setB.dataset.avSet];
        const change = Object.fromEntries(ks.map((k) => [k, asText(k, r.settings[k])]));
        return run(async () => { await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfgNow(), ...change }), at: now(), from: "portal" }); store({ sent: { ...(saved.sent || {}), settings: now() } }); await loadChannels(); draw(saved.result); }, ks.length > 1 ? `Đã áp dụng ${ks.length} mục vào thiết lập kênh.` : "Đã áp dụng vào thiết lập kênh. Video làm từ giờ sẽ theo thiết lập mới.");
      }
      const artGo = ev.target.closest("[data-art-go]"), artSave = ev.target.closest("[data-art-save]"), artPut = ev.target.closest("[data-art-put]");
      if (artGo) {
        const kind = artGo.dataset.artGo, wid = q("#av-machine")?.value;
        if (!wid || !live(wid)) return void say("Chọn một máy đang bật ở ô “Máy chạy AI” phía trên.", true);
        artGo.disabled = true;
        return void R().ask(wid, "/api/channel/art", "POST", { kind, prompt: r[kind]?.prompt || "", idea: r[kind]?.idea || "", provider: cfgNow().image_provider || "" }, 60000)
          .then((x) => { artSet(kind, { wid, id: x.id, task: true }); if (kind === "banner") store({ sent: { ...(saved.sent || {}), banner: 0 } }); draw(saved.result); artPoll(kind); })
          .catch((err) => { artGo.disabled = false; say(/404|not found|10053|10054|aborted|connection|reset/i.test(err.message) ? `Máy ${wname(wid)} đang chạy bản app cũ chưa biết vẽ ảnh kênh: cập nhật máy rồi bấm lại.` : err.message, true); });
      }
      if (artSave) return void run(async () => { const kind = artSave.dataset.artSave, url = await artFull(kind), a = document.createElement("a"); a.href = url; a.download = `${key}-${kind === "avatar" ? "anh-dai-dien" : "anh-bia"}.jpg`; document.body.append(a); a.click(); a.remove(); }, "Đã tải ảnh về máy bạn.");
      if (artPut) return void sure(`Đặt ảnh này làm <b>ảnh bìa</b> của kênh “${e(c.name)}” trên YouTube? Ảnh bìa hiện tại bị thay ngay; muốn lấy lại phải tải ảnh cũ lên trong YouTube Studio.`, "Đặt làm ảnh bìa")
        .then((y) => y && run(async () => { await R().fn("linkChannelBanner", { channel: key, image: await artFull("banner") }); store({ sent: { ...(saved.sent || {}), banner: now() } }); draw(saved.result); }, "Đã đổi ảnh bìa của kênh trên YouTube. YouTube có thể mất vài phút mới hiện ảnh mới."));
      if (ev.target.closest("#av-copy")) return void navigator.clipboard.writeText(r.avatar?.prompt || "").then(() => say("Đã chép câu lệnh vẽ ảnh."), () => say("Không chép được: hãy bôi đen đoạn chữ rồi chép tay.", true));
      if (ev.target.closest("#av-next")) { try { sessionStorage.setItem(`vf-topics-${key}`, (r.next_videos || []).join("\n")); } catch {} return go("c", key, "videos"); }
      if (ev.target.closest("#av-desc-go")) {
        const description = q("#av-desc").value.trim(), keywords = q("#av-kw").value.split(",").map((k) => k.trim()).filter(Boolean);
        if (!description) return say("Mô tả đang trống.", true);
        return void sure(`Thay mô tả và từ khoá của kênh “${yt.title}” trên YouTube bằng bản này? Mô tả cũ bị ghi đè (bản cũ vẫn xem được ở mục “Mô tả đang có” bên trên cho tới lần tư vấn sau).`, "Cập nhật lên YouTube", false)
          .then((y) => y && run(async () => { await R().fn("linkChannelText", { channel: key, description, keywords }); store({ sent: { ...(saved.sent || {}), desc: now() }, result: { ...saved.result, description, keywords } }); draw(saved.result); }, "Đã cập nhật mô tả và từ khoá của kênh trên YouTube."));
      }
      if (ev.target.closest("#av-rm-go")) {
        const ids = [...out.querySelectorAll("[data-av-rm]:checked")].map((x) => x.dataset.avRm);
        if (!ids.length) return say("Chưa tích video nào để xoá.", true);
        const names = ids.map((id) => `• ${(saved.vids?.[id] || [])[2] || (r.remove || []).find((x) => x.id === id)?.title || id}`).join("\n");
        return void sure(`Xoá VĨNH VIỄN ${ids.length} video này khỏi YouTube?\n${names}\n\nLượt xem, bình luận và đường link của chúng mất hẳn, không khôi phục được.`, `Xoá ${ids.length} video`, true, "Không, giữ lại")
          .then((y) => y && run(async () => {
            const res = await R().fn("linkVideoDelete", { channel: key, ids });
            store({ gone: [...(saved.gone || []), ...(res.deleted || [])] }); draw(saved.result);
            if (res.failed?.length) throw new Error(`Đã xoá ${res.deleted.length}, còn ${res.failed.length} video chưa xoá được: ${res.failed[0].error}`);
          }, `Đã xoá ${ids.length} video khỏi YouTube.`));
      }
    };
    let polling = false;
    const poll = async (wid, id) => {
      if (polling) return; polling = true; ask.disabled = true;
      try {
        for (;;) {
          if (!q("#av-state") || q("#av-state") !== state) return;  // left the page: the research keeps running, it is picked up on return
          let r; try { r = await R().ask(wid, `/api/research/niche/${encodeURIComponent(id)}`, "GET", undefined, 30000); } catch { r = null; }
          if (!q("#av-state") || q("#av-state") !== state) return;
          if (r && r.params?.channel && r.params.channel !== key) { store({ task: null }); state.innerHTML = '<span class="err">Máy trả về kết quả của một kênh khác (bản app cũ chạy chung một lượt tư vấn). Bấm Tư vấn lại sau khi máy cập nhật.</span>'; return; }
          if (r?.status === "done") { store({ result: r.result, task: null, at: now(), by: r.by || "", gone: [], sent: {}, art: {} }); state.innerHTML = `<span class="badge ok">Xong</span> sau ${mmss(r.elapsed || 0)}`; ask.textContent = "Tư vấn lại"; draw(r.result); return; }
          if (r?.status === "error") { store({ task: null }); state.innerHTML = `<span class="err">${e(r.error || "Lỗi")}</span>`; return; }
          if (r?.status === "missing") { store({ task: null }); state.textContent = "Máy đã khởi động lại giữa chừng; bấm Xin tư vấn để chạy lại."; return; }
          state.innerHTML = `<span class="badge run">AI đang nghiên cứu</span> trên máy <b>${e(wname(wid))}</b>${r ? ` · ${mmss(r.elapsed || 0)}` : ""} — thường 5–15 phút; rời trang vẫn chạy tiếp.`;
          await new Promise((ok) => setTimeout(ok, 8000));
        }
      } finally { polling = false; if (q("#av-go") === ask) ask.disabled = false; }
    };
    ask.onclick = () => run(async () => {
      const wid = q("#av-machine").value;
      if (!wid || !nicheCan(wid)) throw new Error("Cần một máy đang bật có AI (Claude Code, Claude API hoặc Codex) để tư vấn.");
      const cfg = cfgNow(), hint = q("#av-hint").value.trim(), ai = q("#av-ai")?.value || "", target = +(q("#av-target")?.value || 0);
      let videos = [], cur = {};
      if (yt.title) {
        state.innerHTML = '<span class="badge run">Đang đọc video và mô tả của kênh trên YouTube…</span>';
        videos = (await R().fn("linkVideos", { channel: key })).videos || [];
        cur = await R().fn("linkChannelText", { channel: key }).catch(() => ({}));
      }
      const body = { channel: key, name: c.name, language: cfg.language, format: cfg.format, duration_min: cfg.duration_min, content_type: cfg.content_type, niche: cfg.niche, audience: cfg.audience, tone: cfg.tone, topics: cfg.topics,
        youtube: { subs: yt.subs, views: yt.views, videos: yt.videos }, description: cur.description || "", keywords: cur.keywords || "", hint,
        tts_engine: cfg.tts_engine || "", tts_voice: cfg.tts_voice || "", voice_pace: cfg.voice_pace || "",
        videos: videos.map((v) => ({ id: v.id, at: (v.at || "").slice(0, 10), privacy: v.privacy, views: v.views, likes: v.likes, comments: v.comments, duration: v.duration, title: v.title })) };
      body.ai = ai; body.target = target;
      // the last score is the anchor: the AI moves only the parts something changed, so the score does not wander from run to run
      if (saved.result?.potential?.score != null) {
        const done = [saved.sent?.settings && "chỉnh thiết lập kênh", saved.sent?.desc && "cập nhật mô tả và từ khoá", saved.sent?.avatar && "đổi ảnh đại diện", saved.sent?.banner && "đổi ảnh bìa", saved.sent?.rules && "thêm quy tắc kịch bản/tiêu đề theo lộ trình", saved.sent?.schedule && "đặt lịch đăng và giữ sẵn video", saved.sent?.playlists && "tạo danh sách phát theo trụ cột và mùa, tự xếp video", saved.sent?.compile && "bật bản gộp hằng tuần", saved.sent?.thumbs && "đặt mẫu thumbnail nhận diện", saved.sent?.viewer && "bật mục người xem kể mỗi tuần", saved.sent?.voice && "đổi giọng đọc theo đề xuất", saved.sent?.shorts && "bật tự cắt Shorts từ mỗi tập", (saved.gone || []).length && `gỡ ${(saved.gone || []).length} video`].filter(Boolean);
        const made = jobsOf(key).filter(([, j]) => (+j.created || 0) > (saved.at || 0)).length; if (made) done.push(`${made} video mới`);
        body.prev = { score: saved.result.potential.score, parts: saved.result.score_parts || null, at: saved.at ? new Date(saved.at).toISOString() : "", changes: done.join(", ") };
      }
      store({ hint, ai, target, machine: wid, vids: Object.fromEntries(videos.map((v) => [v.id, [v.views, (v.at || "").slice(0, 10), v.title]])), cur: cur.description !== undefined ? { description: cur.description, keywords: cur.keywords } : undefined });
      const r = await R().ask(wid, "/api/research/channel", "POST", body, 60000).catch((err) => {
        state.textContent = "";
        throw /404|not found|10053|10054|aborted|connection|reset/i.test(err.message) ? new Error(`Máy ${wname(wid)} chưa nhận được yêu cầu: nó đang chạy bản app cũ chưa có tính năng tư vấn kênh${behind(wid) ? ` (bản ${verOf(wid)}, mới nhất là ${H.latest.tag})` : ""}, hoặc đang khởi động lại. Mở trang Máy → Cập nhật máy này, chờ vài phút rồi thử lại.`) : err;
      });
      store({ task: { wid, id: r.id } });
      poll(wid, r.id);
    });
    draw(saved.result);
    for (const kind of ["avatar", "banner"]) if (saved.art?.[kind]?.task) artPoll(kind);
    if (saved.task?.wid && saved.task.id) poll(saved.task.wid, saved.task.id);
  }
  function chanVideos(key) {
    const c = H.channels[key], cfg = cfgOf(c), type = cfg.content_type, story = type === "story";
    const pillars = String(cfg.topics || "").split("\n").map((t) => t.trim()).filter(Boolean), able = runners(key);
    const ph = type === "vietsub" ? "Dán link video nguồn, mỗi dòng một video.\nĐể trống: quét các nguồn của kênh để lấy video mới."
      : type === "book" ? "Để trống: làm các tập tiếp theo trong kế hoạch chuyển thể.\nHoặc gõ chủ đề, mỗi dòng một video."
      : (pillars.length ? `Để trống: AI tự ${story ? "nghĩ một tập mới" : "chọn một chủ đề"} trong các tuyến của kênh (${pillars.slice(0, 4).join(", ")}${pillars.length > 4 ? "..." : ""}).`
        : `Để trống: AI tự ${story ? "nghĩ một tập mới" : "chọn chủ đề"} theo chủ đề chính của kênh${cfg.niche ? ` (${cfg.niche})` : ""}. Thêm các tuyến chủ đề trong Thiết lập kênh để AI chọn sát hơn.`)
        + `\nHoặc tự gõ chủ đề, mỗi dòng một video. Vd: ${story ? "Mẹ chồng giấu tiền chợ và cái kết" : "Vì sao người Nhật sống thọ nhất thế giới?"}`;
    // make videos: what the channel makes in one line of chips, how many (the AI picks the topics) or the topics typed,
    // and the rest folded: the channel's topic lines, a note for this time, which machines will take it
    const KIND = { facts: "Kiến thức", story: "Truyện kể", news: "Tin tức", book: "Chuyển thể sách", vietsub: "Sub video" };
    const chip = (t) => `<span class="nv-chip">${t}</span>`;
    $v().innerHTML = `${noCat()}<div class="card" id="sp-shorts" hidden><div class="sp-sec-h" style="margin:0 0 10px"><h2 style="margin:0;font-size:1.05rem"><span class="vsec-tag"><b lang="ja">ショート</b>Shorts</span> <small id="sp-shn" class="muted"></small></h2></div><div id="sp-upl"></div><div class="shcards" id="sp-shbox"></div></div><div class="card nv-card"><div class="nv-head"><b class="nv-h">${icon("plus", "ic")} Tạo video</b>
        <div class="nv-chips">${type ? chip(e(KIND[type] || type)) : ""}${cfg.format === "short" ? (cfg.duration_sec ? chip(`Short ${cfg.duration_sec}s`) : "") : cfg.duration_min ? chip(`${cfg.duration_min} phút`) : ""}${cfg.language ? chip(e(H.cat?.languages?.[cfg.language]?.label || cfg.language)) : ""}${pillars.length ? chip(`${pillars.length} tuyến chủ đề`) : ""}</div><a class="btn small nv-set" href="${href("c", key, "settings")}" title="Cài đặt kênh">${icon("sliders", "ic")}</a></div>
        <div class="nv-go-row"><span class="fit" id="nv-auto-box" style="display:flex;gap:8px;align-items:center"><label for="nv-auto" style="margin:0;white-space:nowrap">${type === "vietsub" ? "Quét thêm" : type === "book" ? "Làm" : "Tạo"}</label><input id="nv-auto" type="number" min="1" max="20" value="1" style="width:68px"><span>${type === "book" ? "tập" : "video"}</span></span>
          <button class="btn primary fit" id="nv-go">${type === "vietsub" ? "Thêm video" : "Tạo video"}</button></div>
        <div class="muted nv-hint" id="nv-hint"></div>
        <div class="muted nv-eta" id="nv-eta" aria-live="polite"></div>
        <details class="nv-more" id="nv-more"><summary>${type === "vietsub" ? "Dán link video nguồn" : "Tự nhập chủ đề, ghi chú cho AI"}</summary>
          <label for="nv-topics" style="margin-top:10px">${type === "vietsub" ? "Link video nguồn, mỗi dòng một video" : "Chủ đề, mỗi dòng một video"}</label>
          <textarea id="nv-topics" rows="6" style="min-height:150px;font-size:16px;line-height:1.5" placeholder="${e(ph)}"></textarea>
          <div id="nv-list" hidden></div>
          <label for="nv-notes" style="margin-top:10px">Ghi chú cho AI lần này</label><textarea id="nv-notes" rows="3" style="min-height:84px;font-size:16px;line-height:1.5" placeholder="${story ? "Vd: tập này xoay quanh chuyện chuẩn bị mâm cỗ Tết" : "Vd: tập trung vào số liệu năm nay"}"></textarea>
          ${pillars.length ? `<div class="nv-pillars"><span class="muted">Tuyến chủ đề của kênh (AI chọn trong đây khi bạn không gõ):</span><ul>${pillars.map((t) => `<li>${e(t)}</li>`).join("")}</ul></div>` : ""}
          <div class="muted" style="margin-top:8px;font-size:12.5px">Ctrl+Enter trong ô chủ đề để tạo.</div></details>
        ${c.youtube?.title ? "" : `<div class="job-off" role="note" style="margin-top:10px">Kênh chưa kết nối YouTube: video làm xong sẽ chưa đăng được. <a href="${href("c", key, "overview")}">Kết nối</a></div>`}
        <div class="nv-mach">${able.length ? `${icon("cpu", "ic")} ${able.map((id) => `<span class="badge ${live(id) ? "ok" : ""}">${e(wname(id))}${live(id) ? "" : " · tắt"}</span>`).join(" ")}` : `<span class="err">Chưa có máy nào chạy được kênh này</span> · <a href="${href("c", key, "machines")}">xem</a>`}</div></div>
      <div class="card"><h2>Video của kênh</h2>${filterTabs()}<div data-jobs="channel" data-key="${e(key)}"></div></div>
      <div class="card"><details class="sp-fold"><summary>Tất cả video trên YouTube <small>kể cả video không làm từ server</small></summary><div class="head" style="margin-top:8px"><span></span><button class="btn small" id="yt-load">Tải danh sách từ YouTube</button></div>
        <div id="yt-list" style="margin-top:10px"></div></details></div>`;
    q("#yt-load").onclick = () => run(async () => {
      const r = await R().fn("linkVideos", { channel: key }), mine = new Set(jobsOf(key).map(([, j]) => j.youtube_id).filter(Boolean));
      const dur = (d) => { const m = /PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/.exec(d || "") || []; const h = +m[1] || 0, mi = +m[2] || 0, s = +m[3] || 0; return `${h ? h + ":" : ""}${h ? String(mi).padStart(2, "0") : mi}:${String(s).padStart(2, "0")}`; };
      const PR = { public: ["Công khai", "ok"], private: ["Riêng tư", ""], unlisted: ["Không công khai", "warn"] };
      const vs = r.videos || [], tot = vs.reduce((a, v) => ({ views: a.views + v.views, likes: a.likes + v.likes, comments: a.comments + v.comments }), { views: 0, likes: 0, comments: 0 });
      q("#yt-list").innerHTML = vs.length ? `<div class="muted" style="margin-bottom:8px"><b>${vs.length}</b> video · <b>${nf(tot.views)}</b> lượt xem · <b>${nf(tot.likes)}</b> thích · <b>${nf(tot.comments)}</b> bình luận · ${vs.filter((v) => !mine.has(v.id)).length} video ngoài server</div>
        <div class="table-wrap"><table><thead><tr><th>Video</th><th>Trạng thái</th><th class="num">Lượt xem</th><th class="num">Thích</th><th class="num">Bình luận</th><th>Đăng lúc</th>${boss() ? "<th></th>" : ""}</tr></thead><tbody>${vs.map((v) => {
          const [pl, pc] = v.privacy === "private" && v.publish_at ? [`Hẹn giờ ${new Date(v.publish_at).toLocaleString("vi-VN")}`, "run"] : PR[v.privacy] || [v.privacy, ""];
          return `<tr><td><div style="display:flex;gap:10px;align-items:center">${v.thumb ? `<img src="${e(v.thumb)}" alt="" loading="lazy" style="width:96px;aspect-ratio:16/9;object-fit:cover;border-radius:6px;flex:0 0 auto">` : ""}<div><a href="https://youtu.be/${e(v.id)}" target="_blank" rel="noopener"><b>${e(v.title)}</b></a><div class="muted" style="font-size:12px">${dur(v.duration)}${mine.has(v.id) ? "" : ' · <span class="badge">ngoài server</span>'}</div></div></div></td>
            <td><span class="badge ${pc}">${e(pl)}</span></td><td class="num">${nf(v.views)}</td><td class="num">${nf(v.likes)}</td><td class="num">${nf(v.comments)}</td><td class="muted" style="white-space:nowrap">${v.at ? new Date(v.at).toLocaleDateString("vi-VN") : ""}</td>${boss() ? `<td><button type="button" class="btn small danger" data-yt-del="${e(v.id)}" data-yt-title="${e(v.title)}">Xoá khỏi YouTube</button></td>` : ""}</tr>`; }).join("")}</tbody></table></div>` : '<div class="muted">Kênh chưa có video nào trên YouTube.</div>';
    }, "");
    // a video of the channel deleted from YouTube for good (Admin tổng), after saying plainly what goes with it
    q("#yt-list").onclick = (ev) => {
      const b = ev.target.closest("[data-yt-del]"); if (!b) return;
      sure(`Xoá VĨNH VIỄN video “${b.dataset.ytTitle}” khỏi YouTube?

Lượt xem, bình luận và đường link của video mất hẳn, không khôi phục được.`, "Xoá khỏi YouTube", true, "Không, giữ lại").then((y) => y && run(async () => {
        const res = await R().fn("linkVideoDelete", { channel: key, ids: [b.dataset.ytDel] });
        if (res.failed?.length) throw new Error(`Chưa xoá được: ${res.failed[0].error}`);
        b.closest("tr")?.remove();
      }, "Đã xoá video khỏi YouTube."));
    };
    bindFilter(); drawJobList(q("[data-jobs]"));
    const lines = () => q("#nv-topics").value.split("\n").map((t) => t.trim()).filter(Boolean);
    const sync = () => {
      const n = lines().length;
      // with topics typed the number is simply how many lines there are: the "how many" box is for when the AI chooses
      q("#nv-auto").disabled = n > 0; q("#nv-auto-box").hidden = n > 0;
      const go = q("#nv-go"), ta = q("#nv-topics"), list = q("#nv-list");
      go.textContent = n > 1 ? `Tạo ${n} video` : type === "vietsub" ? "Thêm video" : "Tạo video";
      ta.rows = Math.max(6, Math.min(16, ta.value.split(String.fromCharCode(10)).length + 2));
      list.hidden = n < 2;
      list.innerHTML = n < 2 ? "" : `<div class="nv-list-h">Sẽ tạo <b>${n} video riêng</b>, mỗi dòng một video:</div><ol>${lines().map((t, i) => `<li><span>${e(t)}</span><button type="button" class="nv-del" data-nv-del="${i}" aria-label="Bỏ video ${i + 1}: ${e(t.slice(0, 60))}" title="Bỏ video này khỏi danh sách">✕</button></li>`).join("")}</ol>`;
      q("#nv-hint").textContent = n ? (n > 1 ? "" : "Sẽ tạo 1 video theo dòng bạn gõ.") : type === "vietsub" ? "Chưa dán link: máy quét các nguồn của kênh." : type === "book" ? "Chưa gõ chủ đề: làm các tập tiếp theo." : `Chưa gõ chủ đề: AI tự ${story ? "nghĩ nội dung từng tập" : "chọn chủ đề"}.`;
      // how long each video takes with the channel's settings now, on the machines that can make it, and when the ones
      // asked for would be done if nothing else were put in front of them (each goes to the machine free first)
      const per = able.filter((id) => live(id) && Number(H.workers[id]?.info?.est?.[key]) > 0).map((id) => [id, Number(H.workers[id].info.est[key])]);
      const box = q("#nv-eta");
      if (!per.length) { box.textContent = ""; return; }
      const count = n || Math.max(1, Math.min(20, +q("#nv-auto").value || 1)), free = Object.fromEntries(per.map(([id]) => [id, busyUntil(id)]));
      let end = 0;
      for (let k = 0; k < count; k++) {
        const [id, sec] = per.reduce((a, b) => (free[a[0]] + a[1] * 1000 <= free[b[0]] + b[1] * 1000 ? a : b));
        free[id] += sec * 1000; end = Math.max(end, free[id]);
      }
      const each = per.sort((a, b) => a[1] - b[1]).map(([id, sec]) => `${durTxt(sec)} trên ${wname(id)}`).join(", ");
      const stop = cfg.script_review || cfg.director === "human" ? " (chưa tính lúc chờ bạn duyệt)" : "";
      box.textContent = `Mỗi video mất khoảng ${each} với cài đặt hiện tại. ${count > 1 ? `${count} video` : "Video này"} xong khoảng ${atTxt(end)}${stop}, nếu không có video khác xếp trước.`;
    };
    q("#nv-auto").addEventListener("input", () => sync());
    // before anything goes in the queue: with no topic, the AI choosing is said and agreed; with topics, they are shown as they will be sent
    const nvConfirm = async () => {
      const topics = lines(), n = Math.max(1, Math.min(20, +q("#nv-auto").value || 1)), notes = q("#nv-notes").value.trim();
      if (type === "vietsub") return true;
      if (!topics.length) {
        const what = type === "book" ? `làm ${n} tập tiếp theo trong kế hoạch chuyển thể` : `tự ${story ? "nghĩ nội dung" : "chọn chủ đề"} cho ${n} video${pillars.length ? " trong các tuyến chủ đề của kênh" : ""}`;
        const ok = await dialog(`<p><b>Bạn chưa nhập chủ đề.</b></p><p>AI sẽ ${e(what)}.${notes ? `<br>Ghi chú cho AI: <i>${e(notes)}</i>` : ""}</p><p>Tiếp tục?</p>`, "Để AI tự làm", false, false, "", "Tôi sẽ nhập chủ đề");
        if (!ok) { q("#nv-more").open = true; q("#nv-topics").focus(); }
        return ok;
      }
      const ok = await dialog(`<p><b>Sẽ tạo ${topics.length} video:</b></p><ol style="margin:6px 0 10px 20px;max-height:46vh;overflow:auto">${topics.map((t) => `<li style="margin:4px 0">${e(t)}</li>`).join("")}</ol>${notes ? `<p>Ghi chú cho AI: <i>${e(notes)}</i></p>` : ""}`, `Tạo ${topics.length} video`, false, false, "", "Sửa lại");
      if (!ok) { q("#nv-more").open = true; q("#nv-topics").focus(); }
      return ok;
    };
    try { const k = `vf-topics-${key}`, t = sessionStorage.getItem(k); if (t) { q("#nv-topics").value = t; q("#nv-more").open = true; sessionStorage.removeItem(k); } } catch {}
    q("#nv-topics").oninput = sync; sync();
    q("#nv-list").onclick = (ev) => {  // a video not wanted is taken out of the list (and out of the box above)
      const b = ev.target.closest("[data-nv-del]"); if (!b) return;
      const keep = lines(); keep.splice(+b.dataset.nvDel, 1);
      q("#nv-topics").value = keep.join(String.fromCharCode(10)); sync();
      (q(`[data-nv-del="${Math.min(+b.dataset.nvDel, keep.length - 1)}"]`) || q("#nv-topics")).focus();
    };
    H.dirty = () => H.route.page === "channel" && H.route.tab === "videos" && !!(q("#nv-topics")?.value.trim() || q("#nv-notes")?.value.trim());  // topics typed and not sent yet
    q("#nv-topics").addEventListener("keydown", (ev) => { if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); q("#nv-go").click(); } });
    if (matchMedia("(hover:hover) and (pointer:fine)").matches) q("#nv-topics").focus({ preventScroll: true });  // a keyboard is there: type at once (a phone would pop its keyboard up)
    q("#nv-go").onclick = async () => { const spot = q("#nv-go").getBoundingClientRect(), go = q("#nv-go");
      go.disabled = true; let ok = false; try { ok = await nvConfirm(); } finally { go.disabled = false; }
      if (!ok) return;
      return run(async () => {
      const topics = lines(), n = Math.max(1, Math.min(20, +q("#nv-auto").value || 1)), notes = q("#nv-notes").value.trim();
      const add = (x) => R().rest("POST", "hub/jobs", { channel: key, q: key, notes, status: "queued", by: "portal", kind: "video", topic: "", created: now(), updated: now(), ...x }).then((r) => { qbump(); return r; });
      // a line leaves the box as soon as its video is in the queue: if one fails half way, pressing again sends only the rest
      if (topics.length) for (const t of topics) { await add({ topic: t }); const box = q("#nv-topics"); if (box) { const rest = box.value.split("\n"); const at = rest.findIndex((l) => l.trim() === t); if (at >= 0) { rest.splice(at, 1); box.value = rest.join("\n"); } } }
      else if (type === "vietsub") await add({ kind: "crawl", count: n, topic: `Quét nguồn lấy ${n} video mới` });
      else for (let i = 0; i < n; i++) await add({});
      q("#nv-topics").value = ""; q("#nv-notes").value = ""; q("#nv-auto").value = 1; sync();
      window.VFShow?.launch(spot.left + spot.width / 2, spot.top + spot.height / 2, "Vào hàng đợi!");  // the scene plays for a video that really is in the queue
      const can = runners(key), cf = cfgOf(H.channels[key]);
      say((!can.length ? "Đã đưa vào hàng đợi, nhưng CHƯA có máy nào chạy được kênh này: mở Máy chạy kênh để xem thiếu gì."
        : !can.some(live) ? `Đã đưa vào hàng đợi. Máy ${can.map(wname).join(", ")} đang tắt: bật máy để bắt đầu.` : "Đã đưa vào hàng đợi. Máy rảnh sẽ tự nhận.")
        + (cf.director === "human" ? " Bạn sẽ được gọi để duyệt trước khi video lên sóng." : ""), !can.length);
    }); };
  }
  function chanMachines(key) {
    const c = H.channels[key], allowed = c.workers ? Object.keys(c.workers) : null;
    if (c.owner) { $v().innerHTML = ownNote(c); return; }
    $v().innerHTML = `<div class="card"><h2>Máy được chạy kênh này</h2>
      <div class="muted" style="margin-bottom:8px">Mỗi máy tự kiểm tra nó có đủ model, giọng đọc, API key và AI mà kênh cần không. Máy thiếu điều kiện không nhận video của kênh dù được chọn.</div>
      <select id="c-wmode" style="max-width:640px"><option value="auto" ${allowed ? "" : "selected"}>Mọi máy đủ điều kiện</option><option value="pick" ${allowed ? "selected" : ""}>Chỉ các máy tôi tích dưới đây</option></select>
      <div class="table-wrap" style="margin-top:10px"><table><thead><tr><th>Máy</th><th>Trạng thái</th><th>Đủ điều kiện cho kênh?</th></tr></thead><tbody>${machines().map((id) => {
        const f = fitOf(id, key), [st, cls] = stateOf(id);
        const fit = !f ? '<span class="muted">Chưa kiểm tra (máy tắt hoặc chạy bản cũ)</span>' : staleFit(f, key) ? fixList(id, f, key) : f.ok ? '<span class="badge ok">Đủ</span>' : fixList(id, f, key);
        return `<tr><td><label class="check" style="margin:0;align-items:center"><input type="checkbox" data-w="${e(id)}" ${allowed?.includes(id) ? "checked" : ""} aria-label="Cho ${e(wname(id))} chạy kênh này"> <a href="${href("m", id)}"><b>${e(wname(id))}</b></a></label></td><td><span class="badge ${cls}">${e(st)}</span></td><td>${fit}</td></tr>`;
      }).join("") || `<tr><td colspan="3">${emptyState("Chưa có máy nào.", `<a class="btn primary" href="${href("machines")}">Thêm máy</a>`)}</td></tr>`}</tbody></table></div>
      <div class="cm-main" style="margin-top:14px;display:grid;gap:8px;max-width:640px">
        <label for="c-prefer" style="margin:0"><b>Máy chính</b> <span class="muted">— các máy khác chỉ làm kênh này khi máy chính tắt quá lâu</span></label>
        <select id="c-prefer"><option value="">Không có máy chính (máy nào rảnh thì làm)</option>${machines().map((id) => `<option value="${e(id)}" ${c.prefer === id ? "selected" : ""}>${e(wname(id))}</option>`).join("")}</select>
        <div class="sp-line" style="gap:8px;flex-wrap:wrap"><span>Máy khác thay khi máy chính tắt quá</span><input id="c-standby" type="number" min="5" max="1440" value="${e(c.standby_min || 60)}" style="width:90px"><span>phút</span></div></div>
      <div class="savebar"><button class="btn primary" id="cm-save">Lưu</button></div></div>`;
    $v().onclick = (ev) => onFix(ev, key);
    q("#cm-save").onclick = () => run(async () => {
      const pick = q("#c-wmode").value === "pick", ws = Object.fromEntries(qa("[data-w]").filter((b) => b.checked).map((b) => [b.dataset.w, true]));
      if (pick && !Object.keys(ws).length) throw new Error("Tích ít nhất một máy, hoặc chọn \"Mọi máy đủ điều kiện\".");
      const prefer = q("#c-prefer").value, standby = Math.min(1440, Math.max(5, +q("#c-standby").value || 60));
      await R().rest("PATCH", `channels/${key}`, { workers: pick ? ws : null, prefer: prefer || null, standby_min: prefer ? standby : null, at: now() });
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
  const staleFit = (f, key) => f && key && (f.rev || 0) < (H.channels[key]?.at || 0) && now() - (H.channels[key]?.at || 0) < 120000;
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
        await new Promise((r) => setTimeout(r, 5000));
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
    ["basic", "Cơ bản", "Tên, ngôn ngữ, độ dài video, loại nội dung và chủ đề chính của kênh. Ô có dấu <b class=\"req\">*</b> là bắt buộc."],
    ["content", "Nội dung", "AI dựa vào đây để chọn chủ đề, tìm hiểu và viết."],
    ["review", "Ai làm gì", "AI đạo diễn: video tự làm và tự đăng, không hỏi bạn. Người đạo diễn: bạn duyệt kịch bản, ảnh tham khảo và video trước khi đăng."],
    ["gen", "Nguồn tạo ảnh, nhạc","Máy nào làm video của kênh cũng dùng các lựa chọn này. \"Theo máy\" = cài đặt riêng của máy đó."],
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
    content_type: "basic", niche: "basic", audience: "content", tone: "content", topics: "content", script_rules: "content", research: "content", characters: "content",
    ai_review: "review", script_min_score: "review", script_first: "review", image_learn: "look", director: "review", script_review: "review", ask_refs: "review", auto_publish: "review", video_check: "review", scene_refs: "look", sub_numbers: "subs", teaser_pick: "youtube",
    title_style: "title", title_rules: "title",
    transition: "look", look: "look", history_marks: "look", parallax: "look", motion_graphics: "look", motion_strength: "look", thumb_font: "look", thumb_layout: "look", thumb_template: "look", thumb_face: "look", marketing: "look", ai_clips: "look", style_prompt: "look", negative_prompt: "look", thumb_color: "look",
    subtitle_style: "subs", subtitle_highlight: "subs", subtitle_enabled: "subs", subtitle_font: "subs", subtitle_size: "subs", subtitle_color: "subs", music_mood: "subs", sfx: "subs", sfx_api: "subs",
    character_voices: "voice", voice_direction: "voice", voice_pace: "voice", voice_master: "voice",
    privacy: "youtube", publish_time: "youtube", publish_days: "youtube", keep_ready: "youtube", shorts_teaser: "youtube", shorts_seconds: "youtube", compile_day: "youtube", compile_count: "youtube", compile_time: "youtube", viewer_story_day: "youtube", viewer_story_name: "youtube", category_id: "youtube", made_for_kids: "youtube",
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
  // the AIs this machine can search the web with, each with its models; the first is what the machine uses when nothing is chosen
  const aiChoices = (wid, cur) => {
    const llm = H.workers[wid]?.caps?.llm || {}, out = [];
    const claude = [["claude-opus-5-5", "Opus 5.5 (kỹ nhất)"], ["claude-fable-5-2", "Fable 5.2"], ["claude-sonnet-5-5", "Sonnet 5.5 (nhanh hơn)"], ["claude-haiku-5-5", "Haiku 5.5 (nhanh nhất)"]];
    if (llm.claude_code) for (const [m, n] of claude) out.push([`claude_code/${m}`, `Claude Code · ${n}`]);
    if (llm.anthropic) for (const [m, n] of claude) out.push([`anthropic/${m}`, `Claude API · ${n}`]);
    if (llm.codex) out.push(["codex/", "Codex CLI · model mặc định"]);
    if (!out.length) return '<option value="">Chưa có AI nào trên máy</option>';
    const sel = out.some(([v]) => v === cur) ? cur : out[0][0];
    return out.map(([v, n]) => `<option value="${e(v)}" ${v === sel ? "selected" : ""}>${e(n)}</option>`).join("");
  };
  const nicheCan = (id) => live(id) && !!(H.workers[id]?.caps?.llm?.claude_code || H.workers[id]?.caps?.llm?.anthropic || H.workers[id]?.caps?.llm?.codex);
  function nicheBox() {
    const box = q("#niche"); if (!box) return;
    let saved = {}; try { saved = adviceFresh(JSON.parse(localStorage.getItem(NKEY_R()) || "{}") || {}); localStorage.setItem(NKEY_R(), JSON.stringify(saved)); } catch {}
    const marketOf = (l) => (l === "auto" ? "Để trống: AI tự chọn thị trường và ngôn ngữ" : ({ vi: "Việt Nam", ja: "Nhật Bản", en: "Hoa Kỳ", ko: "Hàn Quốc", es: "Mexico, Tây Ban Nha…", pt: "Brazil", fr: "Pháp", de: "Đức", id: "Indonesia", zh: "Đài Loan, Singapore…", th: "Thái Lan" })[l] || "");
    box.innerHTML = `<section class="vf-niche" id="sec-niche" aria-labelledby="niche-h"><div class="head">${window.VFPageArt?.portrait?.() || ""}<h3 id="niche-h" style="margin:0">✨ Chưa biết làm kênh gì? Để AI tìm ý tưởng</h3><details class="vf-more"><summary>Chi tiết</summary><div class="muted">Chạy bằng Claude Opus 5.5 (mức suy nghĩ cao), có tìm trên web, trên một máy của bạn đang bật.</div></details></div>
      <div class="lead">AI tìm trên YouTube và web: nội dung khán giả ở thị trường này đang xem nhiều nhưng <b>ít kênh làm, hoặc làm chưa tốt</b>, hợp với kênh làm bằng AI. Mỗi ý tưởng có bằng chứng, mức cạnh tranh và điểm khả năng thành công; bấm <b>Dùng ý tưởng này</b> để điền sẵn form. Mất khoảng 5–15 phút.</div>
      <div class="grid">
        <div class="wide"><label for="n-machine">Máy chạy AI tìm ý tưởng <span class="req" aria-hidden="true">*</span></label><select id="n-machine" required>${(() => {
          const ids = machines(), can = ids.filter(nicheCan), pick = can.includes(saved.machine) ? saved.machine : can.length === 1 ? can[0] : "";
          return `<option value="" ${pick ? "" : "selected"} disabled>${can.length ? "— Chọn máy —" : "Chưa có máy nào chạy được"}</option>` + ids.map((id) => `<option value="${e(id)}" ${nicheCan(id) ? "" : "disabled"} ${id === pick ? "selected" : ""}>${e(wname(id))} — ${nicheCan(id) ? "đang bật, có Claude" : !live(id) ? "đang tắt" : "chưa có Claude Code / Claude API"}</option>`).join("");
        })()}</select><div class="muted" style="font-size:12px;margin-top:3px">Việc tìm ý tưởng chạy trên máy bạn chọn (cần đang bật và có Claude Code, Claude API hoặc Codex).</div></div>
        <div class="wide"><label for="n-ai">AI và model</label><select id="n-ai">${aiChoices(saved.machine || machines().filter(nicheCan)[0] || "", saved.ai)}</select></div>
        <div><label for="n-market">Thị trường (quốc gia)</label><input id="n-market" value="${e(saved.market || "")}" placeholder="${e(marketOf(q("#c-language").value) || "Việt Nam")}"></div>
        <div><label for="n-format">Định dạng</label><select id="n-format"><option value="">AI tự chọn</option><option value="long">Video dài 16:9</option><option value="short">Short dọc 9:16</option></select></div>
        <div class="wide"><label for="n-hint">Bạn muốn hướng về đâu? (không bắt buộc)</label><textarea id="n-hint" rows="2" placeholder="Vd: chuyện gia đình, lịch sử, tâm linh… hoặc để trống cho AI tự tìm">${e(saved.hint || "")}</textarea></div></div>
      <div class="row" style="margin-top:10px;align-items:center;gap:10px"><button class="btn primary fit" id="n-go">Tìm ý tưởng</button><span class="muted" id="n-state"></span></div>
      <div id="n-out" style="margin-top:12px"></div></section>`;
    if (saved.format) q("#n-format").value = saved.format;
    q("#c-language").addEventListener("change", () => {
      q("#n-market").placeholder = marketOf(q("#c-language").value) || "Việt Nam";
      if (q("#c-language").value === "auto") { VFStudio.reveal?.(q("#sec-niche")); toast("Bấm ✨ Tìm ý tưởng: AI chọn thị trường và ngôn ngữ cho từng ý tưởng."); }
    });
    const state = q("#n-state"), out = q("#n-out"), go = q("#n-go");
    const store = (x) => { saved = { ...saved, ...x }; try { localStorage.setItem(NKEY_R(), JSON.stringify(saved)); } catch {} };
    const comp = { "thấp": "ok", "vừa": "warn", "cao": "bad" };
    const draw = (res) => {
      const ideas = res.ideas || [];
      out.innerHTML = `${res.summary ? `<div class="note" style="margin-bottom:10px"><b>${e(res.market || "")}</b> — ${e(res.summary)}</div>` : ""}
        <div style="display:grid;gap:12px">${ideas.map((x, i) => `<div class="card" style="margin:0">
          <div class="head"><div><h2 style="margin:0">${i + 1}. ${e(x.name || x.niche || "Ý tưởng")}</h2><div class="muted" style="margin-top:2px">${e(x.niche || "")}</div></div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${x.language && H.cat?.languages?.[x.language] ? `<span class="badge run" title="${e(x.market || "")}">${e(H.cat.languages[x.language].label)}${x.market ? ` · ${e(x.market)}` : ""}</span>` : ""}${x.score != null ? `<span class="badge ${x.score >= 70 ? "ok" : x.score >= 50 ? "warn" : ""}">Khả năng ${e(x.score)}/100</span>` : ""}${x.competition ? `<span class="badge ${comp[x.competition] || ""}">Cạnh tranh ${e(x.competition)}</span>` : ""}<span class="badge">${x.format === "short" ? "Short" : `Video dài${x.duration_min ? ` ~${e(x.duration_min)} phút` : ""}`}</span>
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
        if (x.language && H.cat?.languages?.[x.language]) set("language", x.language);   // the language the AI chose for this idea
        set("name", x.name); set("niche", x.niche); set("audience", x.audience); set("tone", x.tone);
        set("topics", (x.pillars || []).join("\n"));
        if (x.format === "long" || x.format === "short") set("format", x.format);
        if (x.format !== "short" && x.duration_min) set("duration_min", Math.max(1, Math.min(30, Math.round(+x.duration_min) || 8)));
        if (x.angle) { const r = q("#c-script_rules"); if (r && !r.value.trim()) set("script_rules", `Góc riêng của kênh: ${x.angle}`); }
        q(".vf-ai-only")?.classList.remove("vf-ai-only");   // the AI's way in: the form shows once an idea is taken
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
          if (r?.status === "done") { store({ result: r.result, task: null, at: now() }); state.innerHTML = `<span class="badge ok">Xong</span> sau ${mmss(r.elapsed || 0)} · ${e(r.by || "")}`; draw(r.result); return; }
          if (r?.status === "error") { store({ task: null }); state.innerHTML = `<span class="err">${e(r.error || "Lỗi")}</span>`; return; }
          if (r?.status === "missing") { store({ task: null }); state.textContent = "Máy đã khởi động lại giữa chừng; bấm Tìm ý tưởng để chạy lại."; return; }
          state.innerHTML = `<span class="badge run">Đang nghiên cứu</span> trên máy <b>${e(wname(wid))}</b>${r ? ` · ${mmss(r.elapsed || 0)}` : ""} — thường 5–15 phút; rời trang vẫn chạy tiếp.`;
          await new Promise((ok) => setTimeout(ok, 8000));
        }
      } finally { polling = false; if (q("#n-go")) go.disabled = false; }
    };
    if (q("#n-machine")) q("#n-machine").addEventListener("change", (ev) => { q("#n-ai").innerHTML = aiChoices(ev.target.value, saved.ai); });
    go.onclick = () => run(async () => {
      const wid = q("#n-machine")?.value || "";
      if (!wid) { q("#n-machine")?.focus(); throw new Error(machines().some(nicheCan) ? "Chọn máy chạy AI tìm ý tưởng trước đã." : "Cần một máy đang bật có AI (Claude Code, Claude API hoặc Codex) để tìm ý tưởng."); }
      if (!nicheCan(wid)) throw new Error(`Máy ${wname(wid)} vừa tắt hoặc không còn AI. Chọn máy khác.`);
      const p = { language: q("#c-language").value, market: q("#n-market").value.trim(), format: q("#n-format").value, hint: q("#n-hint").value.trim(), ai: q("#n-ai")?.value || "" };
      store({ market: p.market, format: p.format, hint: p.hint, machine: wid, ai: p.ai });
      out.innerHTML = "";
      const r = await R().ask(wid, "/api/research/niche", "POST", p, 60000).catch((err) => {
        throw /404|not found/i.test(err.message) ? new Error(`Máy ${wname(wid)} đang chạy bản cũ, chưa có tính năng này. Máy tự cập nhật khi rảnh (hoặc mở app trên máy và cập nhật).`) : err;
      });
      store({ task: { wid, id: r.id } });
      poll(wid, r.id);
    });
    if (saved.task?.wid && saved.task?.id) poll(saved.task.wid, saved.task.id);
    else if (saved.result) { draw(saved.result); state.innerHTML = '<span class="muted">Kết quả lần trước. Bấm Tìm ý tưởng để tìm lại.</span>'; }
  }
  function channelForm(key, lite = false, only = null, title = "") {
    const c = key ? H.channels[key] : { name: "" }, cat = H.cat || {};
    // a new channel is directed by the AI (made and published with nobody asked); only the expert face offers the other way
    const cfg = key ? cfgOf(c) : { ...cfgOf(c), director: "ai", script_review: false, ask_refs: false, auto_publish: true };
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
          <div><label for="c-name">Tên kênh <span class="req" aria-hidden="true">*</span></label><input id="c-name" aria-required="true" value="${e(c.name)}" placeholder="Vd: Chuyện Nhà Mình">${key ? '<div class="muted" style="margin-top:4px;font-size:.85rem">Tên này là tên trong Video Factory. Tên trên YouTube / Facebook đổi ở mục ngay dưới.</div>' : ""}</div>
          ${key && (c.youtube?.title || c.facebook) ? `<div class="c-rename" style="grid-column:1/-1"><label>Tên trên YouTube / Facebook</label>
            <div class="muted" style="margin-bottom:6px">YouTube và Facebook không cho ứng dụng đổi tên kênh hay tên Trang thay bạn: tên chỉ đổi được trên trang của chính họ. Bấm nút để mở đúng chỗ, đổi xong bấm <b>Cập nhật thông số</b> ở Tổng quan kênh để portal lấy tên mới.</div>
            <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center">
              ${c.youtube?.title ? `<span><b>${e(c.youtube.title)}</b> <span class="muted">YouTube</span></span><a class="btn small" href="https://studio.youtube.com/channel/${e(c.youtube.channel_id || "")}/editing/profile" target="_blank" rel="noopener">Đổi tên trên YouTube Studio ↗</a>` : ""}
              ${c.facebook ? `<span><b>${e(c.facebook)}</b> <span class="muted">Facebook</span></span><a class="btn small" href="${e(c.fb?.page_id ? `https://www.facebook.com/${c.fb.page_id}/settings/?tab=page_info` : c.fb?.link || "https://www.facebook.com/pages/?category=your_pages")}" target="_blank" rel="noopener">Đổi tên Trang trên Facebook ↗</a>` : ""}
            </div>
            <div class="muted" style="margin-top:6px;font-size:.85rem">YouTube: Tuỳ chỉnh kênh → Hồ sơ → Tên (tối đa 2 lần trong 14 ngày). Facebook: Cài đặt → Thiết lập Trang → Tên (Facebook duyệt, có thể mất vài ngày).</div></div>` : ""}
          ${sel("language", "Ngôn ngữ", [...Object.entries(cat.languages || {}).map(([k, l]) => [k, l.label]), ...(key ? [] : [["auto", "Chưa biết — để AI gợi ý"]])], key ? "" : "Chưa biết thì chọn “Chưa biết — để AI gợi ý”, rồi bấm ✨ Tìm ý tưởng ở dưới: AI chọn thị trường và ngôn ngữ hợp nhất cho từng ý tưởng, bấm Dùng ý tưởng này là điền sẵn.")}
          ${sel("format", "Định dạng", [["long", "Video dài 16:9"], ["short", "Short dọc 9:16"]])}
          <div data-when-format="long"><label for="c-duration_min">Thời lượng (phút)</label><input id="c-duration_min" type="number" min="1" max="30" value="${e(cfg.duration_min)}"></div>
          <div data-when-format="short"><label for="c-duration_sec">Thời lượng (giây)</label><input id="c-duration_sec" type="number" min="15" max="180" value="${e(cfg.duration_sec)}"></div></div>
          <!--basic-more-->
          ${boss() && Object.values(H.members || {}).some((m) => m?.email) ? `<div style="margin-top:16px"><label>Người quản trị kênh</label><div class="muted" style="margin:-2px 0 4px">Người được tích thấy và quản trị kênh này: video, thiết lập, kết nối YouTube / Facebook. Admin tổng luôn có toàn quyền.</div>
            <div class="vf-mgr" id="vf-mgr"><input type="search" id="mgr-q" placeholder="Tìm theo email để thêm…" autocomplete="off" aria-label="Tìm người quản trị theo email"><div class="muted vf-mgr-n" id="mgr-n"></div>
            <div class="vf-checks">${Object.entries(H.members).filter(([, m]) => m?.email).sort((a, b) => a[1].email.localeCompare(b[1].email)).map(([k, m]) => `<label class="check" data-mail="${e(m.email.toLowerCase())}"><input type="checkbox" data-mgr="${e(k)}" ${c.managers?.[k] ? "checked" : ""}> ${e(m.email)}</label>`).join("")}</div></div></div>` : ""}`,
      gen: `<div class="grid">
          ${sel("quality", "Chất lượng", Object.entries(cat.quality || { "": "Theo máy" }))}
          ${sel("image_provider", "Nguồn ảnh", [["", "Theo máy"], ["comfyui", "ComfyUI trên máy (miễn phí, cần GPU và model)"], ["placeholder", "Giả lập (không GPU)"], ...prov("image")])}
          ${sel("image_workflow", "Model ảnh (khi dùng ComfyUI)", [["", "Theo máy"], ...(cat.workflows || []).map((w) => [w, `${w}${(Object.values(cat.model_sets || {}).find((m) => m.workflow === w)?.title || "").replace(/^(.+)$/, " — $1")}`])])}
          ${sel("face_provider", "Giữ mặt nhân vật", [["", "Tắt"], ["comfyui", "ComfyUI (FLUX 3 Klein, card ≥ 20 GB)"], ...prov("image", true)])}
          ${sel("music_provider", "Nguồn nhạc", [["", "Theo máy"], ["comfyui", "ACE-Step (ComfyUI)"], ["library", "Thư mục data/music của máy"], ["none", "Không nhạc"], ...(cat.api_providers?.music || []).map((p) => [p.id, p.label])])}
</div>`,
      review: `<div class="grid">
          <div><label for="c-writer_ai">AI viết kịch bản</label><select id="c-writer_ai">${aiOptions(cfg.writer_ai)}</select></div>
          <div><label for="c-reviewer_ai">AI duyệt kịch bản</label><select id="c-reviewer_ai">${aiOptions(cfg.reviewer_ai)}</select></div></div>`,
      voice: `<div class="grid">
          <div><label for="c-tts_engine">Engine</label><select id="c-tts_engine"></select></div>
          <div><label for="c-tts_voice">Giọng</label><input id="c-tts_voice" list="c-voices" value="${e(cfg.tts_voice)}" placeholder="(mặc định)"><datalist id="c-voices"></datalist><button type="button" class="btn small" id="c-hear" style="margin-top:6px">▶ Nghe thử</button><div class="muted" id="c-vnote" style="margin-top:3px"></div></div>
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
      ${key ? "" : `<div class="row" style="margin-bottom:10px"><button type="button" class="btn small" id="nw-again">↺ Hỏi lại từ đầu</button></div>`}
      <div class="vf-set"><nav aria-label="Các mục thiết lập">${sections.map(([id, t], i) => `<a href="#" data-sec="${id}" class="${i ? "" : "on"}">${e(t)}</a>`).join("")}</nav>
      <div><div class="card" style="margin-bottom:14px" ${lite && key ? "hidden" : ""}><h2 style="margin:0">${key ? `Thiết lập kênh · ${e(c.name)}` : "Kênh mới"}</h2>
        ${key ? "" : `<div class="muted" style="margin-top:6px">Để tạo kênh chỉ cần điền <b>Tên kênh</b>, <b>Ngôn ngữ</b> và <b>Chủ đề chính</b> trong mục <b>Cơ bản</b>. Các mục khác nằm trong <b>Nâng cao</b> và đã có mặc định dùng được ngay.</div>`}</div>
        ${sections.map(([id, t, lead]) => `<section class="card" id="sec-${id}"><h2>${e(t)}</h2><div class="lead">${lead}</div>${id === "basic"
          ? extra.basic.replace("<!--basic-more-->", () => (bySection.basic ? grid(bySection.basic) : "")) + (key ? "" : '<div id="niche"></div>')
          : `${extra[id] || ""}${bySection[id] ? grid(bySection[id]) : ""}`}</section>`).join("")}
        <div class="savebar"><button class="btn primary" id="c-save" ${c.owner ? 'disabled title="Sửa trên máy chạy kênh này"' : ""}>${key ? "Lưu thiết lập" : "Tạo kênh"}</button>${lite ? '<button type="button" class="btn" id="c-all">Hiện tất cả thiết lập</button>' : ""}<a class="btn" href="${key ? href("c", key, "overview") : href()}">Huỷ</a><span class="muted" id="c-dirty">${key ? "Chưa có thay đổi" : ""}</span><span class="spacer"></span>${key && !c.owner ? '<button class="btn danger" id="c-delete">Xoá kênh khỏi server</button>' : ""}</div>
      </div></div>`;
    const view = $v();
    // one of the channel's pages as in the local app (Nhân sự, Xưởng, Thiết lập kênh): the other groups stay in the
    // form out of sight, so saving keeps their values as they are
    if (only && key) {
      const content = q(".vf-set")?.lastElementChild, park = document.createElement("div");
      park.className = "vf-off"; park.hidden = true;
      content?.querySelectorAll(":scope > section.card").forEach((s) => { if (!only.includes(s.id.slice(4))) park.append(s); });
      content?.insertBefore(park, content.querySelector(".savebar"));
      const h = content?.querySelector(":scope > .card h2"); if (h && title) h.textContent = `${title} · ${c.name}`;
    }
    if (lite) {
      // the simple face: a few fields in one column; the rest is still there (and saved as it was) behind "Hiện tất cả thiết lập"
      const set = q(".vf-set"); set.classList.add("vf-lite"); set.style.gridTemplateColumns = "1fr";
      const nav = set.querySelector(":scope > nav"); if (nav) nav.style.display = "none";   // one column: no list of groups to jump between
      q("#vf-mgr")?.parentElement?.setAttribute("data-lite", ""); q(".c-rename")?.setAttribute("data-lite", "");
      qa(".vf-set section.card").forEach((sec) => {
        let shown = 0;
        sec.querySelectorAll("input[id^='c-'],select[id^='c-'],textarea[id^='c-']").forEach((el) => {
          const k = el.id.slice(2);
          if (LITE_KEYS.has(k)) { shown++; return; }
          if (!el.closest("#vf-mgr")) (el.closest(".grid > div, .vf-checks > label, .wide, [data-when-format]") || el.parentElement).setAttribute("data-lite", "");
        });
        if (!shown && !sec.querySelector("#niche")) sec.setAttribute("data-lite", "");
      });
      q("#c-all").onclick = () => { const on = set.classList.toggle("vf-lite"); set.style.gridTemplateColumns = "1fr"; q("#c-all").textContent = on ? "Hiện tất cả thiết lập" : "Thu gọn"; };   // (the list of groups stays hidden here: the form keeps its one full column, or it would fall into the list's narrow one)
    } else VFStudio.portalSettings(q(".vf-set"));
    // the rail: "Cơ bản" on top, every other group folded under "Nâng cao" (closed for a new channel, open when editing one)
    const rail = q(".vf-set .studio-config-list"), advBtns = rail ? [...rail.querySelectorAll("button[data-sec]")].filter((b) => b.dataset.sec !== "basic") : [];
    if (advBtns.length && !only) {
      const d = document.createElement("details");
      d.className = "vf-adv"; d.open = !!key;
      d.innerHTML = "<summary>Nâng cao</summary>";
      rail.append(d); advBtns.forEach((b) => d.append(b));
      q(".vf-set .studio-config-nav input[type=search]")?.addEventListener("input", (ev) => { if (ev.target.value.trim()) d.open = true; });  // a search may find a folded group
    }
    // she keeps the form company, under the list of groups
    const cfNav = q(".vf-set .studio-config-nav");
    if (cfNav && !cfNav.querySelector(".cf-muse")) { const art = standArt(); if (art) cfNav.insertAdjacentHTML("beforeend", `<figure class="cf-muse" aria-hidden="true">${art}</figure>`); }
    // managers: the ticked ones stay in view; typing finds the others (at most eight at a time)
    const mgrBox = q("#vf-mgr");
    if (mgrBox) {
      const mq = q("#mgr-q"), rows = [...mgrBox.querySelectorAll("label.check")], note = q("#mgr-n");
      const show = () => {
        const t = mq.value.trim().toLowerCase(); let hits = 0, more = 0;
        rows.forEach((r) => { const on = r.querySelector("input").checked, hit = !!t && r.dataset.mail.includes(t); const vis = on || (hit && ++hits <= 8); if (hit && !on && hits > 8) more++; r.hidden = !vis; });
        const picked = rows.filter((r) => r.querySelector("input").checked).length;
        note.textContent = `${picked ? `Đã chọn ${picked}` : "Chưa chọn ai"} · ${rows.length} người quản trị${t ? (hits ? (more ? ` · còn ${more} kết quả nữa, gõ thêm để lọc` : "") : " · không tìm thấy email nào khớp") : rows.length > picked ? " · gõ vào ô trên để tìm và thêm" : ""}`;
      };
      mq.addEventListener("input", (ev) => { ev.stopPropagation(); show(); });
      mq.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ev.preventDefault(); });
      mgrBox.addEventListener("change", (ev) => { if (ev.target.matches("[data-mgr]")) show(); });
      show();
    }
    // the fields a channel cannot do without are marked, and a save that misses one jumps to it
    const nicheEl = q("#c-niche");
    if (nicheEl) { nicheEl.setAttribute("aria-required", "true"); const l = q('label[for="c-niche"]'); if (l && !l.querySelector(".req")) l.insertAdjacentHTML("beforeend", ' <span class="req" aria-hidden="true">*</span>'); }
    const missing = (el, msg) => {
      VFStudio.reveal?.(el); el.setAttribute("aria-invalid", "true"); el.classList.add("vf-miss");
      el.addEventListener("input", () => { el.removeAttribute("aria-invalid"); el.classList.remove("vf-miss"); }, { once: true });
      try { el.focus({ preventScroll: true }); } catch {}
      throw new Error(msg);
    };
    const showFormat =() => qa("[data-when-format]").forEach((d) => (d.style.display = d.dataset.whenFormat === q("#c-format").value ? "" : "none"));
    const showSource = () => { const t = q("#c-content_type")?.value; const s = q("#sec-source"); if (s) s.style.display = ["vietsub", "book"].includes(t) ? "" : "none"; const n = q('[data-sec="source"]'); if (n) n.style.display = s?.style.display || ""; };
    // long answers get room: bigger boxes for the long ones, and every box grows with what is typed
    const ROWS = { topics: 7, characters: 7, script_rules: 5, sources: 5, reply_style: 4, title_rules: 4, pronunciations: 3, style_prompt: 3 };
    const grow = (t) => { t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight + 2, 640) + "px"; };
    qa(".vf-set textarea").forEach((t) => { const k = t.id.replace(/^c-/, ""); if (ROWS[k]) t.rows = ROWS[k]; t.style.resize = "vertical"; t.addEventListener("input", () => grow(t)); if (t.value) grow(t); });
    q("#c-format").addEventListener("change", showFormat); showFormat();
    q("#c-content_type")?.addEventListener("change", showSource); showSource();
    // unsaved changes: the save bar says so
    let dirty = false;
    view.oninput = view.onchange = (ev) => { if (!ev.target.closest(".vf-set section, .vf-set .card")) return; if (!dirty) { dirty = H.dirty = true;  /* H.dirty: leaving the page or closing the tab asks first (see the hashchange guard) */ const d = q("#c-dirty"); if (d) { d.textContent = "● Có thay đổi chưa lưu"; d.className = "vf-dirty"; } } };
    const vprov = (id) => (cat.api_providers?.voice || []).find((p) => p.id === id);
    const voices = async () => {
      const eng = q("#c-tts_engine").value, dl = q("#c-voices"), hint = q("#c-vnote");
      dl.innerHTML = ""; hint.textContent = "";
      const p = vprov(eng);
      if (p) { dl.innerHTML = (p.voices || [p.voice]).filter(Boolean).map((v) => `<option value="${e(v.id ?? v)}">${e(v.name ?? v)}</option>`).join(""); return; }
      if (eng === "voxcpm") {  // the owner's own voices: listed from the portal itself, no machine needed
        const list = await MV.list().catch(() => []);
        if (q("#c-tts_engine")?.value !== eng) return;
        dl.innerHTML = list.map((v) => `<option value="${e(v.id)}">${e(v.name)}</option>`).join("");
        hint.innerHTML = list.length ? "Gõ hoặc chọn tên một giọng ở trang Giọng của tôi." : `Chưa có giọng nào: tải bộ giọng ở trang <a href="${href("voices")}">Giọng của tôi</a>.`;
        return;
      }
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
    q("#nw-again")?.addEventListener("click", () => newWizard(1));
    if (!key) newWizard(1);
    // a voice heard before it is chosen: read on a machine that has it (or through its API), played here
    q("#c-hear").onclick = () => run(async () => {
      const player = hearPlayer();   // first, while the tap is still going on
      const eng = q("#c-tts_engine").value, btn = q("#c-hear"), api = !!vprov(eng);
      const wid = machines().find((id) => live(id) && (api || H.workers[id]?.caps?.voices?.[eng]));
      if (!wid) throw new Error("Cần một máy đang bật có giọng này để nghe thử.");
      btn.disabled = true; btn.textContent = "Đang đọc…";
      try {
        const r = await R().ask(wid, "/api/voices/preview", "POST", { config: { ...read(), tts_engine: eng, tts_voice: q("#c-tts_voice").value.trim() }, b64: true }, 120000);
        player.pause(); player.src = r.audio; await player.play();
      } finally { btn.disabled = false; btn.textContent = "▶ Nghe thử"; }
    }, "");
    q("#c-delete")?.addEventListener("click", async () => { if (await sure(`Xoá kênh "${c.name}" khỏi server? Video đã làm vẫn nằm trên các máy; máy sẽ không nhận video mới của kênh này nữa.`, "Xoá kênh")) run(async () => { await R().rest("DELETE", `chfiles/${key}`).catch(() => {}); await R().rest("DELETE", `channels/${key}`); await bump(); await loadChannels(); H.dirty = false; go(); }, "Đã xoá kênh."); });
    q("#c-save").onclick = () => run(async () => {
      const name = q("#c-name").value.trim();
      if (!name) missing(q("#c-name"), "Còn thiếu Tên kênh: đặt tên cho kênh rồi bấm lại.");
      if (q("#c-language")?.value === "auto") missing(q("#c-language"), "Chưa chọn ngôn ngữ: chọn một ngôn ngữ, hoặc bấm ✨ Tìm ý tưởng ở dưới rồi Dùng ý tưởng này để AI điền ngôn ngữ.");
      if (!key && nicheEl && !nicheEl.value.trim()) missing(nicheEl, "Còn thiếu Chủ đề chính của kênh: viết một câu kênh làm về cái gì (mục Cơ bản).");
      const slot = String(q("#c-publish_time")?.value || "").trim();
      if (slot && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(slot)) { VFStudio.reveal(q("#sec-youtube")); throw new Error("Giờ công khai phải có dạng HH:MM, ví dụ 19:30."); }
      let k = key;
      if (!k) { k = slug(name); for (let i = 2; H.channels[k]; i++) k = `${slug(name)}-${i}`; }
      const mgr = Object.fromEntries(qa("[data-mgr]").filter((b) => b.checked).map((b) => [b.dataset.mgr, true]));
      const managers = boss() ? (qa("[data-mgr]").length ? { managers: Object.keys(mgr).length ? mgr : null } : {}) : key ? {} : { managers: { [myKey()]: true } };
      await R().rest("PATCH", `channels/${k}`, { name, config: JSON.stringify(read()), at: now(), from: "portal", ...(key ? {} : { owner: "" }), ...managers });
      await bump(); await loadChannels();
      dirty = H.dirty = false;  // saved: nothing left to lose, so no question on the way out
      if (key) { const d = q("#c-dirty"); if (d) { d.textContent = "Đã lưu"; d.className = "muted"; } drawSide(); } else go("c", k, "overview");
    }, key ? "Đã lưu. Các máy kiểm tra lại điều kiện trong khoảng 30 giây." : "Đã tạo kênh.");
  }
  // Sign-in in a small window: opened at the click (so no pop-up blocker), pointed to Google / Facebook once the server answers
  function link(key, provider) {
    const w = window.open("about:blank", "vf-link", "width=560,height=720");
    run(async () => {
      try { const r = await R().fn("linkStart", { channel: key, provider }); if (w) w.location = r.url; else location.href = r.url; } catch (err) { w?.close(); throw err; }
    });
    return w;
  }
  // ---------------------------------------------------------------- a channel whose YouTube login expired
  // Google no longer takes the channel's login (revoked, expired: "invalid_grant"). The server marks the channel
  // (channels/<key>/yt_expired, functions/ytlogin.js) and any call that meets it says so (portal.js: "vf-yt-expired").
  // The channel's pages then wait behind one question: connect YouTube again, unlink it, or go back to the list.
  // The mark is only ever the server's: before the question it is read again (a few bytes), so a copy of the channels
  // kept in this browser can neither invent a mark nor keep one the server has taken away.
  const ytMarkAsk = {};
  const onChan = (key) => H.active && H.route.page === "channel" && H.route.key === key;
  function ytMarkFresh(key, maxAge = 0) {
    const a = ytMarkAsk[key];
    if (a && (a.pending || now() - a.at < maxAge)) return a.p;
    const rec = { at: now(), pending: true };
    rec.p = R().rest("GET", `channels/${key}/yt_expired`).then((m) => {
      rec.pending = false;
      const c = H.channels[key]; if (!c) return m || null;
      const had = ytExpired(c);
      if (m) c.yt_expired = m; else delete c.yt_expired;
      const keep = LS.get(chKey()); if (keep?.c?.[key]) { if (m) keep.c[key].yt_expired = m; else delete keep.c[key].yt_expired; LS.set(chKey(), keep); }
      if (had !== !!m && H.active && H.started) {
        // the lists show the change at once; a channel's own page is drawn again only when the mark went away (a mark
        // that came brings the question, over a reply being typed)
        if (onChan(key)) { if (!m) redraw(); } else if (["dash", "yt"].includes(H.route.page) && !isDirty()) render(); else drawSide();
      }
      return m || null;
    }, (err) => { rec.pending = false; delete ytMarkAsk[key]; throw err; });
    ytMarkAsk[key] = rec;
    return rec.p;
  }
  // a call just met the expiry (portal.js): the server marked the channel before answering, so the mark is read now
  function markYtExpired(key) {
    const c = H.channels[key];
    if (!c || !mine(c)) return;
    ytMarkFresh(key).then((m) => { if (m && onChan(key)) ytGate(key); }, () => {});
  }
  window.addEventListener("vf-yt-expired", (ev) => markYtExpired(ev.detail?.channel));
  function ytGate(key) {
    if (!H.active || !ytExpired(H.channels[key]) || q("dialog[data-yt-gate]")) return;
    // unreadable now (offline): the mark of the copy stands
    ytMarkFresh(key, 30000).catch(() => true).then((m) => { if (m && onChan(key) && ytExpired(H.channels[key])) ytAsk(key); });
  }
  function ytAsk(key) {
    const c = H.channels[key];
    if (q("dialog[data-yt-gate]")) return;
    const re = H.ytRelink;
    if (re?.key === key && re.w && !re.w.closed) return;   // the sign-in window is open: its answer is awaited
    const asked = dialog(`<p style="margin:0 0 8px"><b>Đăng nhập YouTube của kênh “${e(c.name)}” đã hết hạn</b></p><p style="margin:0 0 8px">YouTube báo phiên đăng nhập của kênh đã hết hạn hoặc bị thu hồi. Các máy không đăng được video, không đọc được số liệu và bình luận của kênh cho tới khi kết nối lại.</p><p style="margin:0">Bấm <b>Kết nối lại YouTube</b> và chọn đúng tài khoản Google đang giữ kênh.</p>`,
      "Kết nối lại YouTube", false, false, "", "Về danh sách kênh", true);
    const d = [...document.querySelectorAll("dialog.vf-dlg")].pop();   // the one just opened (app.js adds it at once)
    if (d) {
      d.dataset.ytGate = key;
      // the third way out: no longer post this channel on YouTube (the overview's "Ngắt", with its own question)
      const un = document.createElement("button");
      un.type = "button"; un.className = "btn"; un.style.marginRight = "auto"; un.textContent = "Ngắt YouTube khỏi kênh";
      un.addEventListener("click", () => d.close("unlink"));
      d.querySelector(".vf-dlg-act")?.prepend(un);
    }
    asked.then((yes) => {
      const why = d?.returnValue;
      if (why === "away") return;   // closed by the page itself (left the channel, or signed in again)
      if (why === "unlink") return void unlinkAsk(key, "youtube").then((done) => { if (!done && onChan(key) && ytExpired(H.channels[key])) ytGate(key); });
      if (yes) {
        const w = link(key, "youtube");
        H.ytRelink = { key, w };
        if (!w) return;   // no window allowed: this page itself goes to Google
        // the window's own answer reloads the channels (the "message" below); closed without a new sign-in, the
        // question comes back (ytGate reads the mark again first)
        const t = setInterval(() => {
          if (w && !w.closed) return;
          clearInterval(t);
          setTimeout(() => { if (H.ytRelink?.w === w) H.ytRelink = null; delete ytMarkAsk[key]; if (onChan(key) && ytExpired(H.channels[key])) ytGate(key); }, 2500);
        }, 1000);
        return;
      }
      if (onChan(key)) location.hash = href();   // only the list of channels: the channel's pages wait for the new sign-in (unsaved work is still asked about)
    });
  }
  // "Ngắt": a channel's YouTube / Facebook forgotten by the server (after its question). True once it is done.
  function unlinkAsk(key, provider, b) {
    const what = provider === "youtube" ? "YouTube" : "Facebook";
    return sure(`Ngắt ${what} khỏi kênh này? Các máy sẽ không đăng được lên đó nữa (kết nối lại được bất cứ lúc nào).`, `Ngắt ${what}`).then((y) => {
      if (!y) return false;
      let done = false;
      b?.focus();
      return run(async () => { await R().fn("linkRemove", { channel: key, provider }); done = true; delete ytMarkAsk[key]; await loadChannels(); render(); }, `Đã ngắt ${what}.`).then(() => done);
    });
  }
  // A channel that already exists on YouTube / Facebook: an empty channel here first (signing in needs one to attach
  // to), the sign-in, then its name and settings from what it already is. Cancelled sign-in: the empty one goes.
  const FKEY = (key) => `vf-fill-${R().uid()}-${key}`;
  async function linkExisting(provider) {
    const w = window.open("about:blank", "vf-link", "width=560,height=720");
    const key = `${provider === "youtube" ? "yt" : "fb"}-${Date.now().toString(36)}`;
    const cfg = { ...cfgOf({}), director: "ai", auto_publish: true, script_review: false, ask_refs: false };
    H.linkNew = { key, provider, got: false };
    run(async () => {
      try {
        await R().rest("PATCH", `channels/${key}`, { name: "Đang liên kết…", config: JSON.stringify(cfg), at: now(), from: "portal", owner: "", ...(boss() ? {} : { managers: { [myKey()]: true } }) });
        await bump();
        const r = await R().fn("linkStart", { channel: key, provider });
        if (w) w.location = r.url; else location.href = r.url;
      } catch (err) { w?.close(); dropShell(key); throw err; }
      const t = setInterval(() => { if (!w || w.closed) { clearInterval(t); setTimeout(() => { if (H.linkNew?.key === key && !H.linkNew.got) dropShell(key); }, 3000); } }, 1000);
    }, "");
  }
  async function dropShell(key) {
    if (H.linkNew?.key === key) H.linkNew = null;
    await R().rest("DELETE", `channels/${key}`).catch(() => {});
    await bump().catch(() => {}); await loadChannels().catch(() => {});
    if (H.active && !isDirty()) render();
  }
  async function afterLink(key, provider) {
    await loadChannels();
    const c = H.channels[key] || {}, name = (provider === "youtube" ? c.youtube?.title : c.facebook) || "Kênh mới";
    await R().rest("PATCH", `channels/${key}`, { name, at: now() });
    await bump(); await loadChannels();
    go("c", key, "settings");
    const wid = machines().find(nicheCan);
    if (!wid) return say(`Đã liên kết “${name}”. Chưa có máy nào đang bật có AI để tự điền thiết lập: điền vài mục ở đây, hoặc bật máy rồi liên kết lại.`, true);
    const body = { channel: key, name, platform: provider };
    if (provider === "youtube") {
      const vs = (await R().fn("linkVideos", { channel: key }).catch(() => ({}))).videos || [], cur = await R().fn("linkChannelText", { channel: key }).catch(() => ({}));
      Object.assign(body, { description: cur.description || "", keywords: cur.keywords || "", subs: c.youtube?.subs || 0, views: c.youtube?.views || 0, videos: vs.slice(0, 40).map((v) => ({ title: v.title, duration: v.duration, views: v.views })) });
    }
    const r = await R().ask(wid, "/api/research/fill", "POST", body, 60000);
    try { localStorage.setItem(FKEY(key), JSON.stringify({ wid, id: r.id, at: now() })); } catch {}
    say(`Đã liên kết “${name}”. AI đang đọc kênh để tự điền thiết lập (khoảng 1 phút).`);
    fillPoll(key);
  }
  // the AI's answer for a just-linked channel, waited for while its pages are open; its settings go in at once
  async function fillPoll(key) {
    let job; try { job = JSON.parse(localStorage.getItem(FKEY(key)) || "null"); } catch { job = null; }
    H.filling ||= {};
    if (!job || H.filling[key]) return;
    if (now() - job.at > 30 * 60000) { try { localStorage.removeItem(FKEY(key)); } catch {} return; }
    H.filling[key] = true;
    const banner = (html) => { if (H.route?.page !== "channel" || H.route.key !== key) return; let b = q("#fill-note"); if (!b) { $v().insertAdjacentHTML("afterbegin", '<div id="fill-note" class="note" role="status" style="margin-bottom:12px"></div>'); b = q("#fill-note"); } b.innerHTML = html; };
    try {
      for (let i = 0; i < 100; i++) {
        let r; try { r = await R().ask(job.wid, `/api/research/niche/${encodeURIComponent(job.id)}`, "GET", undefined, 30000); } catch { r = null; }
        if (r?.status === "done" && r.result) {
          const x = r.result, cfg = cfgOf(H.channels[key]);
          const change = Object.fromEntries(["language", "content_type", "format", "duration_min", "duration_sec", "niche", "audience", "tone", "topics", "style_prompt", "look"].filter((k) => x[k] != null && x[k] !== "").map((k) => [k, x[k]]));
          if (change.language && change.language !== cfg.language) Object.assign(change, { tts_engine: "", tts_voice: "" });
          await R().rest("PATCH", `channels/${key}`, { config: JSON.stringify({ ...cfg, ...change }), at: now(), from: "portal" });
          await bump(); await loadChannels();
          try { localStorage.removeItem(FKEY(key)); } catch {}
          if (H.route?.page === "channel" && H.route.key === key && !isDirty()) render();
          say(`AI đã điền thiết lập theo kênh${x.why ? `: ${x.why}` : ""}. Xem và chỉnh ở Cài đặt nếu cần.`);
          return;
        }
        if (r?.status === "error" || r?.status === "missing") { try { localStorage.removeItem(FKEY(key)); } catch {} banner(`<span class="err">AI chưa tự điền được thiết lập${r.error ? `: ${e(r.error)}` : ""}. Bạn điền vài mục ở đây là dùng được.</span>`); return; }
        banner(`<span class="badge run">AI đang đọc kênh</span> để tự điền thiết lập${r?.elapsed ? ` · ${r.elapsed}s` : ""}. Bạn có thể chờ hoặc tự chỉnh luôn.`);
        await new Promise((ok) => setTimeout(ok, 6000));
      }
    } finally { H.filling[key] = false; }
  }
  window.addEventListener("message", (ev) => {
    if (ev.data?.vf !== "link") return;
    const nw = H.linkNew;
    if (nw && (!ev.data.channel || ev.data.channel === nw.key)) {   // the sign-in of a channel being linked from "Kênh mới"
      nw.got = true;
      if (ev.data.ok) { H.linkNew = null; run(() => afterLink(nw.key, nw.provider), ""); } else dropShell(nw.key);
      return;
    }
    if (ev.data.ok) say(ev.data.provider === "youtube" ? "Đã kết nối YouTube." : "Đã kết nối Facebook.");
    loadChannels().then(() => { if (H.active) redraw(); }).catch(() => {});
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
      if (changed) { await loadChannels(); if (H.active && ["dash", "channel"].includes(H.route.page)) redraw(); }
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
      let r;
      try { r = await R().ask(wid, "/api/cloud/push", "POST", { logins: true, hand_over: true }, 240000); }
      catch (err) { const o = q("#im-out"); if (o) o.innerHTML = `<span class="err">Chưa đưa được kênh lên: ${e(err.message)}</span>`; throw err; }
      // the keys are a second step: when it fails the channels are already up, and the page says the keys are not
      let keyErr = "";
      const k = (await R().ask(wid, "/api/cloud/push", "POST", { keys: true }, 120000).catch((err) => { keyErr = err.message || String(err); return {}; })).keys || [];
      const out = q("#im-out");  // gone if the user moved to another page meanwhile
      if (out) out.innerHTML = `Đã đưa: ${e((r.pushed || []).join(", ") || "không có kênh nào")}${k.length ? `<br>Key đã đưa lên: ${e(k.join(", "))}` : ""}${keyErr ? `<br><span class="err">Chưa đưa được API key của máy lên: ${e(keyErr)} Bấm lại để thử lần nữa, hoặc nhập key ở trang Tài khoản &amp; dịch vụ AI.</span>` : ""}${(r.skipped_files || []).length ? `<br>File quá lớn, không gửi: ${e(r.skipped_files.join(", "))}` : ""}`;
      await loadChannels(); drawSide();
    }));
  }

  // ---------------------------------------------------------------- machines
  function machineOverview() {
    const ids = machines();
    return `<div class="card"><div class="head"><h2>Máy làm video</h2><div class="row" style="gap:8px"><span class="badge ${ids.some(live) ? "ok" : ""}">${ids.filter(live).length}/${ids.length} đang bật</span><button type="button" class="btn primary" data-mk-open>${icon("plus")}Thêm máy</button></div></div>
      ${ids.length ? `<div class="table-wrap"><table class="pt-table"><thead><tr><th>Máy</th><th>Trạng thái</th><th>Đang làm</th><th>Tải máy</th></tr></thead><tbody>${ids.map(machRow).join("")}</tbody></table></div>` : emptyState("Chưa có máy nào làm video. Bấm Thêm máy để ghép một máy vào portal.", "", "noMachines")}</div>`;
  }
  // ---- the art of the machines pages: she stands huge when a machine is on; when all are off she sleeps (a quiet clip)
  const sleepArt = (key) => {
    let h = 7; for (const ch of String(key)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const look = document.documentElement.dataset.show, theme = ["full", "calm", "funny"].includes(look) ? look : "full";
    const list = typeof mediaList === "function" ? mediaList(theme, "sleep") : [];
    const n = 1 + (h % 4), x = list.length ? list[h % list.length] : { src: `/static/art/mood/s${n}.mp4`, kind: "clip", poster: `/static/art/mood/s${n}.jpg` };
    const pos = /\/mood\/s(\d)\./.exec(x.src)?.[1], at = pos ? `${[24, 68, 74, 66][pos - 1]}% 50%` : "50% 40%";
    const zzz = '<span class="mx-zzz"><i>Z</i><i>z</i><i>z</i></span>';
    return (x.kind === "clip" ? `<video src="${e(x.src)}" ${x.poster ? `poster="${e(x.poster)}"` : ""} style="object-position:${at}" autoplay muted loop playsinline disablepictureinpicture></video>`
      : `<img class="mx-photo" src="${e(x.src)}" alt="">`) + zzz;   // a picture with its own background: a framed photo, not the whole area
  };
  function standArt() {
    const W = window.VFWaifu, l = (W?.all?.() || []).filter((m) => m.cut && !m.fx && !m.wide && !m.own);
    if (!l.length) return "";
    const cur = W.current(), m = l.includes(cur) ? cur : l[new Date().getDate() % l.length];
    const src = W.srcOf(m), cut = src === (m.src || `/static/art/waifu/${m.id}.webp`);
    // a clean cut-out stands full height; any other picture (おもしろ, the owner's own) is a framed card that fits
    return `<img src="${e(src)}" alt="" decoding="async" class="${cut ? "" : "mx-card"}" style="--muse:${e(m.color)}">`;
  }
  function stageArt() {
    const box = q("#mx-fig"); if (!box) return;
    const ids = machines(), mood = !ids.length || ids.some(live) ? "on" : "off";
    if (box.dataset.mood === mood) { box.dataset.next = ""; return; }
    // a heartbeat that comes late must not swap the whole picture back and forth: the new mood has to hold for a minute
    if (box.dataset.mood && box.dataset.next !== mood) { box.dataset.next = mood; box.dataset.since = String(Date.now()); return; }
    if (box.dataset.mood && Date.now() - Number(box.dataset.since || 0) < 60000) return;
    box.dataset.next = "";
    box.dataset.mood = mood;
    box.innerHTML = mood === "off" ? sleepArt("fleet" + new Date().getDate()) + '<b class="mx-cap"><i lang="ja">おやすみ</i>Cả xưởng đang ngủ… bật một máy là dậy ngay.</b>' : standArt();
  }
  function refreshMachineOverview() {
    const box = q("#worker-overview");
    if (!box) return;
    box.innerHTML = machineOverview();
    stageArt();
  }
  function addMachineBox() {   // Admin tổng or a channel manager (the server checks)
    const d = document.createElement("dialog");
    if (!d.showModal) return;
    d.className = "vf-dlg"; d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(540px,calc(100vw - 32px));max-width:none";
    d.setAttribute("aria-label", "Thêm máy");
    d.innerHTML = `<div class="card" style="margin:0"><div class="head"><h2 style="margin:0">Thêm máy</h2><span class="spacer"></span><button type="button" class="btn small" data-x>Đóng</button></div>
      <div class="row" style="align-items:end;margin-top:10px"><div style="flex:1;min-width:180px"><label for="mk-name">Tên máy</label><input id="mk-name" placeholder="vd: may-4090"></div><button type="button" class="btn primary fit" id="mk-add">Tạo mã kết nối máy</button></div>
      <ol class="muted" style="margin:10px 0 0;padding-left:20px;line-height:1.7"><li>Trên máy tính Windows sẽ làm video: tải <a href="https://github.com/thanhkaiba/video_factory/releases/latest" target="_blank" rel="noopener">Video Factory</a> về và mở lên.</li><li>Ở đây: đặt tên máy rồi bấm <b>Tạo mã kết nối máy</b>.</li><li>Dán mã vào ô “Mã ghép nối” (màn hình đầu tiên của chương trình). Máy tự lấy API key và đăng nhập từ server, tự chạy cùng Windows.</li></ol><div id="mk-out" role="status"></div></div>`;
    document.body.appendChild(d);
    const out = d.querySelector("#mk-out"), name = d.querySelector("#mk-name"), go = d.querySelector("#mk-add");
    d.addEventListener("click", (ev) => { if (ev.target === d || ev.target.closest("[data-x]")) d.close(); });
    d.addEventListener("close", () => d.remove());
    go.onclick = async () => {
      go.disabled = true; out.innerHTML = '<div class="muted" style="margin-top:10px">Đang tạo mã…</div>';
      try {
        const r = await R().pair(name.value);
        out.innerHTML = `<div class="card" style="border-color:var(--primary,#2563eb);margin:10px 0 0"><b>Mã kết nối cho máy "${e(r.id)}"</b> — chỉ hiện một lần. Chép rồi dán vào ô “Mã ghép nối” trên máy đó.<textarea id="mk-code" rows="4" readonly style="margin-top:8px;font-family:monospace;font-size:12px">${e(r.code)}</textarea><div class="row" style="margin-top:6px"><button type="button" class="btn small primary fit" id="mk-copy">Chép mã</button><span class="muted">Ai có mã này là dùng được như máy đó: đừng gửi qua nơi công khai. Lộ thì Thu hồi máy.</span></div></div>`;
        const code = out.querySelector("#mk-code");
        out.querySelector("#mk-copy").onclick = (ev) => { navigator.clipboard?.writeText(code.value).catch(() => {}); code.select(); ev.currentTarget.textContent = "Đã chép"; };
        await loadWorkers(); drawSide(); refreshMachineOverview();
      } catch (err) { out.innerHTML = `<div class="err" style="margin-top:10px">${e(err.message || String(err))}</div>`; }
      finally { go.disabled = false; }
    };
    d.showModal(); name.focus();
  }
  function drawMachines() {
    $v().innerHTML = `<div id="worker-overview">${machineOverview()}</div>`;
    $v().onclick = (ev) => {
      if (ev.target.closest("[data-mk-open]")) return addMachineBox();
      const t = ev.target.closest("[data-go]"); if (t) location.hash = t.dataset.go;
    };
  }
  // ---- one machine: what it is doing in plain words, then what it is made of
  function statusView(id) {
    const i = H.workers[id]?.info || {}, on = live(id), [st, cls] = stateOf(id), d = i.doing, mood = workerMood(id);
    const pct = d ? Math.max(0, Math.min(100, Math.round((Number(d.progress) || 0) * 100))) : 0;
    const big = H.reg[id]?.revoked ? "Đã thu hồi" : on ? (i.state === "setup" && !i.doing ? "Đang cài đặt" : i.alert ? "Tạm dừng · cần bạn xem" : mood === "running" ? (i.helping && !i.doing ? `Đang vẽ ảnh giúp ${wname(i.helping.worker)}` : "Đang làm video") : "Online · sẵn sàng") : i.at ? "Offline · đang ngủ" : "Chưa kết nối lần nào";
    const small = on ? st : i.at ? `Liên lạc cuối ${ago(i.at)}` : "Chờ dán mã ghép nối trên máy";
    return `<div class="md-status ${on ? cls || "ok" : "off"}"><span class="md-dot" aria-hidden="true"></span><div class="md-status-t"><b>${e(big)}</b><small>${e(small)}</small>${on && d ? `<span class="mg-bar"><i style="width:${pct}%"></i></span>` : ""}</div>${on ? `<span class="md-q"><b>${Number(i.queued) || 0}</b> video chờ</span>` : ""}</div>`;
  }
  function specView(id) {
    const w = H.workers[id] || {}, c = w.caps || {}, m = w.info?.m || {}, g = (m.gpus || [])[0] || {};
    const ver = c.version || w.info?.version || "", gpu = String(g.name || c.gpu || "").replace(/NVIDIA GeForce /, ""), vram = g.mem_total_gb || c.vram;
    const free = m.disk_free_gb ?? c.disk_free_gb;
    const all = chans().filter(([, ch]) => !ch.workers || ch.workers[id]), ok = all.filter(([k]) => w.fit?.[k]?.ok).length;
    const tile = (k, v, sub = "") => `<div class="md-spec"><small>${k}</small><b>${v}</b>${sub ? `<i>${sub}</i>` : ""}</div>`;
    // the app's version and the way to the newest one: a strip of its own above the tiles
    const behindNow = H.latest && ver && ver !== "dev" && ver !== H.latest.tag, u = live(id) ? w.info?.update : null;
    if (u && (u.step || u.error)) return `<div class="md-upd ${u.error ? "bad" : "warn"}"><span class="md-upd-ico" aria-hidden="true">${u.error ? "!" : "⬇"}</span>
      <div class="md-upd-t"><b>${u.error ? "Cập nhật không thành công" : "Đang cập nhật lên bản mới"}</b><small>${e(u.error || u.step)}${u.since ? ` · bắt đầu ${ago(u.since)}` : ""}</small>${!u.error && u.percent ? `<span class="mg-bar"><i style="width:${Math.min(100, Number(u.percent) || 0)}%"></i></span>` : ""}</div>
      ${u.error && boss() ? `<button type="button" class="btn primary md-upd-btn" data-update="${e(id)}">Thử cập nhật lại</button>` : ""}</div>` + specTiles();
    const upd = !H.latest ? "" : `<div class="md-upd ${behindNow ? "warn" : "ok"}"><span class="md-upd-ico" aria-hidden="true">${behindNow ? "⬆" : "✓"}</span>
      <div class="md-upd-t"><b>${behindNow ? `Có bản mới: ${e(H.latest.tag)}` : ver === H.latest.tag ? "Đang chạy bản mới nhất" : `Bản mới nhất: ${e(H.latest.tag)}`}</b>
        <small>Máy đang chạy bản ${ver ? e(ver) : "chưa rõ"}${H.latest.when ? ` · bản mới nhất ra ${ago(H.latest.when)}` : ""}${behindNow && !live(id) ? " · bật máy lên rồi bấm cập nhật" : ""}</small></div>
      ${behindNow && boss() ? `<button type="button" class="btn primary md-upd-btn" data-update="${e(id)}" ${live(id) ? "" : 'disabled title="Máy đang tắt"'}>Cập nhật máy này</button>` : ""}</div>`;
    return upd + specTiles();
    function specTiles() { return `<h3 class="md-h3">Cấu hình máy</h3><div class="md-specs">
      ${tile("Card đồ hoạ", gpu ? e(gpu) : "Chưa rõ", vram ? `${Math.round(vram)} GB VRAM` : "")}
      ${m.ram_total_gb ? tile("RAM", `${Math.round(m.ram_total_gb)} GB`) : ""}
      ${free != null ? tile("Ổ đĩa trống", `${Math.round(free)} GB`, m.disk_total_gb ? `trên ${Math.round(m.disk_total_gb)} GB` : "") : ""}
      ${tile("Phiên bản", ver ? e(ver) : "Chưa rõ", !H.latest || !ver || ver === "dev" ? "" : ver === H.latest.tag ? '<span class="badge ok">mới nhất</span>' : '<span class="badge warn">có bản mới</span>')}
      ${tile("IP công cộng", m.public_ip ? e(m.public_ip) : "Chưa đo", m.lan_ip ? `LAN ${e(m.lan_ip)}` : "")}
      ${tile("Vị trí", m.location ? e(m.location) : "Chưa rõ", m.isp ? e(m.isp) : "")}
      ${tile("Vai trò", w.info?.mode === "sync" ? "Chỉ đồng bộ kênh" : "Làm video")}
      ${tile("Kênh chạy được", `${ok}/${all.length}`)}
      ${tile("Phụ trách", H.reg[id]?.admin ? e(H.reg[id].admin) : "Chưa giao")}</div>`; }
  }
  function machineArt(id, mood) {
    if (mood === "offline") return sleepArt("m" + id) + '<b class="md-art-tag"><i lang="ja">おやすみ</i>đang ngủ</b>';
    const A = window.VFPageArt, m = A?.hostOf?.("m" + id, true);
    if (!m) return "";
    return `<span class="md-pa" style="--muse:${e(m.color)}">${A.face(m, false)}</span><b class="md-art-tag"><i lang="ja">${mood === "running" ? "がんばる" : "準備OK"}</i>${mood === "running" ? "đang làm" : "sẵn sàng"}</b>`;
  }
  const INSTALL = { comfyui: "ComfyUI", tts_vieneu: "Giọng VieNeu-TTS", tts_f5vi: "Giọng F5-TTS", tts_fish: "Giọng Fish Audio S2 Pro (thử nghiệm)", tts_fish_voices: "Giọng mẫu cho Fish", tts_aivis: "Giọng tiếng Nhật AivisSpeech", tts_voicevox: "Giọng tiếng Nhật VOICEVOX", music_local: "MusicGen", vietsub: "Sub video (yt-dlp + faster-whisper)", claude_code: "Claude Code (lệnh claude)", codex: "Codex CLI (lệnh codex)", ffmpeg: "FFmpeg" };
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
    // two parts: "Trạng thái" (what the machine is doing; the default) and "Cài đặt nâng cao" (control, AI, installs, revoke)
    const tab = H.route.tab === "adv" ? "adv" : "status";
    const yes = (b) => (b ? '<span class="badge ok">Có</span>' : '<span class="badge">Chưa</span>');
    const btn = (key, label = "Cài") => `<button class="btn small" data-install="${e(key)}" ${on ? "" : 'disabled title="Máy đang tắt"'}>${label}</button>`;
    $v().innerHTML = `<div class="card md-hero" id="md-hero"><div class="md-hero-main"><div class="head"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><h2 style="margin:0">${e(wname(id))}</h2><button class="btn small fit" id="md-rename" title="Đổi tên máy">Đổi tên</button>${boss() ? '<button class="btn small fit" id="md-muse" title="Chọn nhân vật đại diện cho máy này: mặt cô ấy trên thẻ máy, trang máy và mọi thông báo về máy">✦ Nhân vật của máy</button>' : ""}<span class="badge ${cls}" id="md-state" title="${e(st)}">${e(shortState(st))}</span></div></div>
      <div id="md-live"></div><div id="md-tasks"></div></div><div class="md-hero-art" id="md-character" aria-hidden="true"></div></div>
      <div class="tabs vf-mtabs" role="group" aria-label="Các phần của trang máy"><button type="button" data-mt="status" aria-controls="mt-status" aria-pressed="${tab === "status"}">Trạng thái</button><button type="button" data-mt="adv" aria-controls="mt-adv" aria-pressed="${tab === "adv"}">Cài đặt nâng cao</button></div>
      <div id="mt-adv" ${tab === "adv" ? "" : "hidden"}>
      <div class="card"><h2>Điều khiển &amp; người phụ trách</h2><div class="muted">Mở màn hình của chính máy này để làm việc trực tiếp trên máy: xem video nó giữ, sửa cài đặt riêng của máy.</div>
        <div class="row" style="margin-top:8px"><button class="btn primary small fit" id="md-enter">Lấy link mở trên máy này</button></div>
        <div class="row" style="margin:12px 0 0;align-items:center;gap:8px"><label for="md-admin" style="margin:0" class="fit">Người phụ trách</label><select id="md-admin" class="fit" style="max-width:280px">${adminOptions(H.reg[id]?.admin)}</select><span class="muted fit">(chỉ để biết ai lo máy này)</span></div></div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:14px;align-items:start">
        <div class="card" style="margin:0"><h2>AI phân tích máy</h2><div class="muted">AI trên máy đọc phần cứng, model đã có và lịch sử làm video (bước nào chậm, lỗi gì) rồi đề xuất cấu hình nên dùng.</div>
          <div class="row" style="margin-top:8px"><button class="btn primary small fit" id="md-ai" ${on ? "" : "disabled"}>AI phân tích</button><span class="muted" id="md-ai-note"></span></div><div id="md-ai-out"></div></div>
        <div class="card" style="margin:0"><h2>Yêu cầu AI trên máy</h2><div class="muted">Claude Code / Codex trên máy tự đọc và làm (cài thư viện, tải model, sửa cấu hình ComfyUI…). AI có quyền chạy lệnh trên máy; mọi bước hiện trong Lịch sử ở phần Trạng thái.</div>
          <textarea id="md-prompt" rows="3" style="margin-top:6px" placeholder="Vd: cài custom node ComfyUI-GGUF và tải bản Q8 của Wan 2.2 cho card 16 GB"></textarea>
          <div class="row" style="margin-top:8px"><button class="btn small fit" id="md-agent" ${on ? "" : "disabled"}>Gửi cho AI trên máy</button></div></div>
        <div class="card" style="margin:0"><h2>Tailscale</h2><div class="muted">Nối máy này vào mạng Tailscale của bạn để các máy gọi thẳng nhau (vẽ giúp không qua Firebase). Tạo khoá ở trang quản trị Tailscale → Settings → Keys (nên chọn loại dùng một lần). Khoá chỉ dùng một lần trên máy, không lưu ở đâu.</div>
          <input id="md-ts-key" type="password" autocomplete="off" spellcheck="false" style="margin-top:6px" placeholder="tskey-auth-…">
          <div class="row" style="margin-top:8px"><button class="btn small fit" id="md-ts" ${on ? "" : "disabled"}>Nối Tailscale</button><button class="btn small fit" id="md-ts-look" ${on ? "" : "disabled"}>Xem trạng thái</button></div>
          <div class="muted" id="md-ts-out" style="margin-top:6px"></div></div>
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
        ${Object.entries(c.voices || {}).map(([k, ok]) => (k === "fish"
          // Fish S2 Pro: installed by the machine itself (about 22 GB, an NVIDIA card); it has no voices of its own, so the samples are a second step
          ? `<tr><td>Giọng: Fish Audio S2 Pro <span class="badge">thử nghiệm</span><div class="muted" style="font-size:12px">Diễn cảm xúc theo chỉ dẫn. Khoảng 22 GB ổ đĩa, cần card NVIDIA (ghi cần 24 GB VRAM); chỉ dùng cá nhân.</div></td><td>${yes(ok)}</td><td>${ok ? btn("tts_fish_voices", "Tạo giọng mẫu") : btn("tts_fish")}</td></tr>`
          : `<tr><td>Giọng: ${e(cat.engines?.[k]?.label || k)}</td><td>${yes(ok)}</td><td>${!ok && INSTALL["tts_" + k] ? btn("tts_" + k) : ""}</td></tr>`)).join("")}
        ${c.voices && !("fish" in c.voices) ? `<tr><td>Giọng: Fish Audio S2 Pro <span class="badge">thử nghiệm</span></td><td><span class="muted">—</span></td><td><span class="muted">Máy này chạy bản app cũ: cập nhật app rồi cài được ở đây</span></td></tr>` : ""}
        <tr><td>MusicGen (nhạc nền trên máy)</td><td>${yes(c.musicgen)}</td><td>${c.musicgen ? "" : btn("music_local")}</td></tr>
        <tr><td>Sub video nước ngoài (yt-dlp + faster-whisper)</td><td>${yes(c.vietsub)}</td><td>${c.vietsub ? "" : btn("vietsub")}</td></tr>
        ${Object.entries(c.llm || {}).map(([p, ok]) => `<tr><td>AI: ${e(cat.llm?.[p] || p)}</td><td>${yes(ok)}</td><td>${["claude_code", "codex"].includes(p) ? btn(p, ok ? "Cài lại" : "Cài") : ""}</td></tr>`).join("")}
        <tr><td>API dùng được (có key)</td><td colspan="2">${(c.providers || []).map((p) => `<span class="badge ok">${e(p)}</span>`).join(" ") || `<span class="muted">Chưa có — nhập ở <a href="${href("keys")}">Tài khoản &amp; dịch vụ AI</a></span>`}</td></tr>
      </tbody></table></div></div>
      ${H.reg[id] && !H.reg[id].revoked ? `<div class="card vf-danger"><h2>Vùng nguy hiểm</h2><div class="muted"><b>Thu hồi máy</b>: máy mất quyền ngay, không nhận việc và không đọc được key nào nữa. Muốn dùng lại phải tạo mã kết nối mới cho máy.</div>
        <div class="row" style="margin-top:10px"><button class="btn small danger fit" id="md-revoke">Thu hồi máy này</button></div></div>` : ""}
      </div>
      <div id="mt-status" ${tab === "status" ? "" : "hidden"}>
      <details class="card md-fold"><summary><h2>Kênh máy này chạy được</h2><span class="badge">${chans().filter(([k, ch]) => (!ch.workers || ch.workers[id]) && w.fit?.[k]?.ok).length}/${chans().length}</span></summary><div class="table-wrap"><table><tbody>${chans().map(([k, ch]) => {
        const f = w.fit?.[k], allowed = !ch.workers || ch.workers[id];
        return `<tr><td><a href="${href("c", k, "machines")}">${e(ch.name)}</a></td><td data-fix-ch="${e(k)}">${!allowed ? '<span class="badge">Không được chọn cho kênh</span>' : !f ? '<span class="muted">Chưa kiểm tra</span>' : staleFit(f, k) ? fixList(id, f, k) : f.ok ? '<span class="badge ok">Chạy được</span>' : fixList(id, f, k)}</td></tr>`;
      }).join("") || '<tr><td class="muted">Chưa có kênh.</td></tr>'}</tbody></table></div></details>
      <details class="card md-fold"><summary><h2>Lịch sử lệnh và việc trên máy</h2></summary><div class="row" style="margin-bottom:8px"><button class="btn small fit" id="md-logs">Lấy gói nhật ký mới</button></div>
        <div class="muted">Gói nhật ký là một file zip đầy đủ: mọi lệnh và việc đã làm, nhật ký và lỗi của các video gần đây, tiến trình cài đặt, vài dòng cuối của ComfyUI và Fish, cấu hình máy. Không chứa API key, token hay đăng nhập. Máy tự gửi một gói mỗi ngày và sau khi có lỗi; các gói đã gửi tải được cả khi máy đang tắt.</div>
        <div id="md-logfiles" style="margin:8px 0"></div><div id="md-audit"></div></details>
      </div>`;
    drawLive(id); pollLive();
    const logsBtn = q("#md-logs");
    if (logsBtn) logsBtn.onclick = async (ev) => {
      const b = ev.currentTarget, old = b.textContent;
      b.disabled = true; b.textContent = "Đang lấy từ máy…";
      try { const r = await R().ask(id, "/api/logs/send", "POST", {}, 180000); await loadWorkers().catch(() => {}); drawLive(id); if (r?.url) window.open(r.url, "_blank", "noopener"); }
      catch (err) { const f = q("#md-logfiles"); if (f) f.innerHTML = note("Chưa lấy được gói nhật ký: " + e(err.message) + " Máy phải đang bật; các gói đã gửi trước đó vẫn tải được ở dưới.", "warn"); }
      b.disabled = false; b.textContent = old;
    };
    drawMachineDefaults(id);
    if (q("#md-enter")) q("#md-enter").onclick = () => enterMachine(id);
    q("#md-muse")?.addEventListener("click", () => giveMuse("m" + id, `Chọn nhân vật cho máy ${wname(id)}`));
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
    const tsShow = (r) => { q("#md-ts-out").textContent = !r?.installed ? "Máy này chưa cài Tailscale (bấm Nối Tailscale với một khoá: máy tự cài)." : r.online ? `Đã vào mạng: ${r.ip}${r.name ? " · " + r.name : ""}` : "Đã cài Tailscale nhưng chưa đăng nhập."; };
    const tsOld = (err) => { throw new Error(/Not Found|404/.test(err.message || "") ? "Máy này chạy bản cũ, chưa biết nối Tailscale. Cập nhật máy lên bản mới rồi thử lại." : err.message); };
    q("#md-ts").onclick = () => run(async () => {
      const k = q("#md-ts-key").value.trim();
      if (!k) throw new Error("Dán khoá Tailscale trước.");
      q("#md-ts-key").value = "";   // the key leaves the page at once
      tsShow(await R().ask(id, "/api/system/tailscale", "POST", { key: k }, 700000).catch(tsOld));
    }, "Máy đã vào mạng Tailscale.");
    q("#md-ts-look").onclick = () => run(async () => tsShow(await R().ask(id, "/api/system/tailscale", "GET").catch(tsOld)), "");
    q("#md-agent").onclick = () => run(async () => {
      const p = q("#md-prompt").value.trim();
      if (!p) throw new Error("Viết yêu cầu trước.");
      if (!(await sure("AI trên máy sẽ được chạy lệnh trên máy này để làm yêu cầu. Gửi?", "Gửi cho AI", false))) return;
      await R().ask(id, "/api/system/agent", "POST", { prompt: p });
      q("#md-prompt").value = ""; H.tasks[id] = now(); pollTasks(id);
    }, "Đã gửi, AI trên máy bắt đầu làm.");
    $v().onclick = (ev) => {
      const mt = ev.target.closest("[data-mt]");
      if (mt) {  // switch part without redrawing (what is being typed stays); the address remembers it for a reload
        const adv = mt.dataset.mt === "adv";
        q("#mt-adv").hidden = !adv; q("#mt-status").hidden = adv;
        qa("[data-mt]").forEach((b) => b.setAttribute("aria-pressed", String(b === mt)));
        H.route.tab = adv ? "adv" : "status";
        history.replaceState(null, "", adv ? href("m", id, "advanced") : href("m", id));
        return;
      }
      const ch = ev.target.closest("[data-fix-ch]"); if (ch) return onFix(ev, ch.dataset.fixCh);
      const up = ev.target.closest("[data-update]");
      const doing = H.workers[id]?.info?.doing;
      if (up) return void sure(`Cập nhật máy “${wname(id)}” lên bản ${H.latest?.tag || "mới nhất"}?${doing ? `\nMáy đang làm “${String(doing.title || "video").slice(0, 70)}” (${STAGE[doing.stage] || doing.stage || ""} ${Math.round((+doing.progress || 0) * 100)}%): video dừng lại, khởi động xong làm tiếp đúng video này từ bước đang dở. Không gấp thì để máy tự cập nhật ngay sau khi xong video.` : ""}\nMáy đang đăng video lên YouTube thì phải chờ đăng xong.`, "Cập nhật", false)
        .then((y) => y && (up.focus(), run(async () => { await R().ask(id, "/api/update/apply", "POST", { by: "portal" }, 60000); }, "Máy đang tải bản mới và sẽ tự khởi động lại. Phiên bản trên trang này đổi sau vài phút.")));
      const b = ev.target.closest("[data-install]"); if (!b) return;
      const k = b.dataset.install;
      (async () => {
      if (k === "tts_fish" && !(await sure(`Cài Fish Audio S2 Pro lên máy này?\nTải khoảng 22 GB (mã nguồn, PyTorch và model), mất khá lâu; máy không nhận video mới cho tới khi xong.${c.vram && c.vram < 24 ? `\nCard của máy có ${c.vram} GB VRAM, ít hơn mức 24 GB dự án ghi: có thể không chạy được.` : ""}`, "Cài Fish S2 Pro", false))) return;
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
      ${row(`🚀 Tốc độ mạng${m.net_at ? ` <span style="font-size:11px">(đo ${ago(m.net_at)})</span>` : ""}`, speed)}${row("📶 Đang dùng", now.replace("đang dùng ", ""))}</div>
      ${powerLines(m).length ? `<div class="worker-power" style="margin-top:8px">${powerLines(m).filter((x) => !x.includes("🚀")).join("")}</div>` : ""}`;
  }
  // the list's view of a machine's load: small bars, one per resource
  function miniLoad(m) {
    if (!m) return '<span class="muted">—</span>';
    const g = (m.gpus || [])[0], one = (label, pct, text, hot) => `<div class="ml-row"><span class="muted">${label}</span><span style="height:6px;border-radius:99px;background:var(--border,#333);overflow:hidden"><span style="display:block;height:100%;width:${Math.max(0, Math.min(100, pct || 0))}%;background:${hot || pct >= 90 ? "var(--bad,#dc2626)" : pct >= 70 ? "var(--warn,#d97706)" : "var(--ok,#16a34a)"}"></span></span><span>${text}</span></div>`;
    const rows = [];
    if (m.cpu != null) rows.push(one("CPU", m.cpu, `${Math.round(m.cpu)}%${m.cpu_temp ? ` · ${m.cpu_temp}°C` : ""}`, m.cpu_temp >= 90));
    if (m.ram_total_gb) rows.push(one("RAM", (100 * m.ram_used_gb) / m.ram_total_gb, `${m.ram_used_gb}/${m.ram_total_gb} GB`));
    if (g) rows.push(one("GPU", g.util, `${g.util ?? "?"}%${g.temp != null ? ` · ${g.temp}°C` : ""}`, g.temp >= 85));
    if (g?.mem_total_gb) rows.push(one("VRAM", (100 * g.mem_used_gb) / g.mem_total_gb, `${g.mem_used_gb}/${g.mem_total_gb} GB`));
    if (m.disk_total_gb) rows.push(one("Ổ đĩa", (100 * (m.disk_total_gb - m.disk_free_gb)) / m.disk_total_gb, `trống ${m.disk_free_gb} GB`, m.disk_free_gb < 20));
    return `<div class="ml">${rows.join("")}</div>`;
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
    return `<div style="display:flex;gap:14px;flex-wrap:wrap;margin:12px 0 4px">${parts.join("")}</div>`;
  }
  // the AI a machine works with: which writes, which reviews, which takes over; whose account; out of quota or not
  // "Giữ mát": the card rests between pictures once it is hot (a laptop drawing for hours runs at its limit)
  const held = (id, name) => { const h = H.capHold?.[id]?.[name]; return h && now() - h.at < 360000 ? h : null; };
  const hold = (id, name, v) => { (((H.capHold ||= {})[id] ||= {})[name] = { v, at: now() }); };
  function coolView(id) {
    const k0 = H.workers[id]?.caps?.keep_cool; if (!k0) return "";
    const k = held(id, "cool") ? { ...k0, on: held(id, "cool").v } : k0;
    const t = H.workers[id]?.info?.m?.gpus?.[0]?.temp;
    const one = held(id, "one") ? held(id, "one").v : H.workers[id]?.caps?.one_job;
    const solo = one == null ? "" : `<div class="md-cool"><div><b>${icon("cpu", "ic")} Mỗi lần một video</b> <span class="muted">${one ? "bật · máy làm xong video này mới bắt đầu video sau" : "tắt · máy viết trước / dựng song song video sau"}</span></div>
      ${boss() ? `<button type="button" class="btn small ${one ? "" : "primary"}" data-solo="${e(id)}" data-solo-on="${one ? 0 : 1}" ${live(id) ? "" : "disabled"}>${one ? "Tắt" : "Bật"}</button>` : ""}</div>`;
    return solo + `<div class="md-cool"><div><b>${icon("flame", "ic")} Giữ mát</b> <span class="muted">${k.on ? `bật · nghỉ khi card ${k.hot}°C, vẽ tiếp khi xuống ${k.ok}°C` : "tắt · card chạy hết sức"}${t != null ? ` · bây giờ ${Math.round(t)}°C` : ""}</span></div>
      ${boss() ? `<button type="button" class="btn small ${k.on ? "" : "primary"}" data-cool="${e(id)}" data-cool-on="${k.on ? 0 : 1}" ${live(id) ? "" : "disabled"}>${k.on ? "Tắt" : "Bật"}</button>` : ""}</div>`;
  }
  document.addEventListener("click", (ev) => { const b = ev.target.closest?.("[data-solo]"); if (!b) return;
    const on = b.dataset.soloOn === "1", id = b.dataset.solo;
    run(async () => { b.disabled = true; await R().ask(id, "/api/settings", "POST", { overlap_jobs: !on, write_ahead: !on }, 60000); hold(id, "one", on); redrawCool(id); }, on ? "Máy sẽ làm mỗi lần một video." : "Máy làm song song như trước."); });
  document.addEventListener("click", (ev) => { const b = ev.target.closest?.("[data-cool]"); if (!b) return;
    const on = b.dataset.coolOn === "1", id = b.dataset.cool;
    run(async () => { b.disabled = true; await R().ask(id, "/api/settings", "POST", { keep_cool: on }, 60000); hold(id, "cool", on); redrawCool(id); }, on ? "Đã bật giữ mát: card nghỉ khi quá nóng." : "Đã tắt giữ mát."); });
  // both switch boxes drawn again in place
  function redrawCool(id) {
    const boxes = [...document.querySelectorAll(".md-cool")]; if (!boxes.length) return;
    const t = document.createElement("div"); t.innerHTML = coolView(id);
    boxes[0].before(...t.children); boxes.forEach((b) => b.remove());
  }
  function aiView(a) {
    if (!a || !a.ais) return "";
    const hm = (t) => new Date(t).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    // "Claude Code · claude-opus-5-5" -> "Claude Code · Opus 5.5"
    const nice = (s) => e(String(s || "—").replace(/claude-([a-z]+)-(\d+)-(\d+)/i, (_, m, x, y) => `${m[0].toUpperCase()}${m.slice(1)} ${x}.${y}`));
    const who = (x) => x.via === "token" ? `token dán trong Cài đặt` : x.via === "login" ? `đăng nhập trên máy${x.name ? ` (${e(String(x.name).split("@")[0])})` : ""}` : x.via === "key" ? "API key" : "chưa đăng nhập";
    const state = (x) => !x.ok ? '<span class="badge bad">Chưa dùng được</span>' : x.out_until > now() ? `<span class="badge bad">Hết hạn mức · ${hm(x.out_until)}</span>` : '<span class="badge ok">Dùng được</span>';
    const row = (k, v) => `<div class="ai-k">${k}</div><div class="ai-v">${v}</div>`;
    return `<div class="md-ai"><h3 class="md-h3" data-raw>${icon("bot", "ic")} AI của máy${a.on_fallback ? ' <span class="badge warn">đang dùng dự phòng</span>' : ""}</h3>
      <div class="ai-grid">${row("Viết kịch bản", `<b>${nice(a.writer)}</b>`)}${row("Duyệt / chấm", `<b>${nice(a.reviewer)}</b>`)}${row("Dự phòng", a.fallback ? `${nice(a.fallback)}${a.fallback_same ? '<div class="ai-warn">Trùng AI chính: hết hạn mức thì không thay được</div>' : ""}` : '<span class="muted">Không đặt</span>')}
      ${Object.values(a.ais).map((x) => row(e(x.label), `${state(x)} <span class="muted">${who(x)}</span>`)).join("")}</div>
      ${a.on_fallback && a.note ? `<div class="ai-warn" style="margin-top:8px">${e(a.note)}</div>` : ""}</div>`;
  }
  // what only matters when something is wrong (hardware name, app version, addresses, line speed): folded away
  function techView(id, open) {
    const w = H.workers[id] || {}, c = w.caps || {}, ver = c.version || w.info?.version || "";
    return `<details class="vf-tech"${open ? " open" : ""}><summary>Chi tiết kỹ thuật</summary><div style="margin-top:8px">${e(c.gpu || "Chưa có thông tin phần cứng (máy chưa chạy bản mới hoặc chưa kết nối).")}${c.disk_free_gb ? ` · ổ đĩa trống ${c.disk_free_gb} GB` : ""}${ver ? ` · phiên bản ${e(ver)}` : ""}</div>${live(id) ? netView(w.info?.m) : ""}</details>`;
  }
  // ---------------------------------------------------------------- charts: a channel's days and countries, a video's too
  // Each of the last 28 days as a thin column (one measure at a time: views, hours watched, new subscribers), and the
  // countries it was watched from as ranked bars. One hue for the marks; every number is written in the text colour.
  const CH_METRICS = [["views", "Lượt xem", (v) => nf(v)], ["min", "Giờ xem", (v) => `${nf(Math.round(v / 6) / 10)} giờ`], ["avd", "Xem TB / lượt", (v) => `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`], ["subs", "Người đăng ký mới", (v) => nf(v)]];
  const flagOf = (c) => /^[A-Z]{2}$/.test(c || "") ? String.fromCodePoint(...[...c].map((x) => 0x1f1e6 + x.charCodeAt(0) - 65)) : "🌐";
  const SOURCES = { YT_SEARCH: "Tìm kiếm YouTube", RELATED_VIDEO: "Video đề xuất", SUBSCRIBER: "Trang chủ / Kênh đăng ký", YT_CHANNEL: "Trang kênh", SHORTS: "Bảng tin Shorts", EXT_URL: "Ngoài YouTube", NO_LINK_OTHER: "Trực tiếp / không rõ", PLAYLIST: "Danh sách phát", YT_OTHER_PAGE: "Trang khác của YouTube", NOTIFICATION: "Thông báo", END_SCREEN: "Màn hình kết thúc", ANNOTATION: "Thẻ", HASHTAGS: "Hashtag", YT_PLAYLIST_PAGE: "Trang danh sách phát", SOUND_PAGE: "Trang âm thanh", CAMPAIGN_CARD: "Chiến dịch", PRODUCT_PAGE: "Trang sản phẩm", ADVERTISING: "Quảng cáo", LIVE_REDIRECT: "Chuyển từ live" };
  let regionName = null;
  const countryName = (c) => { try { regionName ||= new Intl.DisplayNames(["vi"], { type: "region" }); return regionName.of(c) || c; } catch { return c; } };
  function chartHtml(data, metric, video) {
    const ms = CH_METRICS.filter(([k]) => !(video && k === "subs")), [mk, , fmt] = ms.find(([k]) => k === metric) || ms[0];
    const days = data.days || [], max = Math.max(1, ...days.map((d) => d[mk] || 0)), had = days.filter((d) => d.views), sum = mk === "avd" ? (had.reduce((a, d) => a + d.avd * d.views, 0) / Math.max(1, had.reduce((a, d) => a + d.views, 0))) : days.reduce((a, d) => a + (d[mk] || 0), 0);
    const dm = (d) => `${+d.slice(8)}/${+d.slice(5, 7)}`;
    const two = mk === "views" && data.split;   // views: long videos and Shorts stacked
    const cols = days.map((d, i) => { const h = Math.max(d[mk] ? 3 : 0, Math.round(((d[mk] || 0) / max) * 100));
      return `<button type="button" class="ch-col" data-i="${i}" aria-label="${dm(d.d)}: ${fmt(d[mk] || 0)}">${two ? `<i class="sh" style="height:${d.views ? Math.round((h * d.shorts) / d.views) : 0}%"></i><i style="height:${d.views ? h - Math.round((h * d.shorts) / d.views) : 0}%"></i>` : `<i style="height:${h}%"></i>`}</button>`; }).join("");
    const sums = two ? `<div class="ch-split"><span><i class="lg"></i>Video <b>${nf(days.reduce((a, d) => a + (d.long || 0), 0))}</b></span><span><i class="lg sh"></i>Shorts <b>${nf(days.reduce((a, d) => a + (d.shorts || 0), 0))}</b></span></div>` : "";
    const cs = (data.countries || []).filter((c) => c.views > 0), ctot = cs.reduce((a, c) => a + c.views, 0) || 1, cmax = Math.max(1, ...cs.map((c) => c.views));
    return `<div class="ch-tabs" role="group" aria-label="Chỉ số">${ms.map(([k, t]) => `<button type="button" class="vsort-b" data-ch-m="${k}" aria-pressed="${k === mk}">${t}</button>`).join("")}</div>
      <div class="ch-read" aria-live="polite"><b>${fmt(sum)}</b> <span class="muted">${mk === "avd" ? "trung bình mỗi lượt xem, 28 ngày qua" : "trong 28 ngày qua"}</span></div>
      ${sums}${sum ? `<div class="ch-plot"><span class="ch-max">${fmt(max)}</span><div class="ch-cols">${cols}</div><div class="ch-x"><span>${days.length ? dm(days[0].d) : ""}</span><span>${days.length ? dm(days[Math.floor(days.length / 2)].d) : ""}</span><span>${days.length ? dm(days[days.length - 1].d) : ""}</span></div></div>`
        : '<div class="muted" style="padding:14px 0">YouTube chưa có số liệu cho 28 ngày qua (Analytics chậm 1–2 ngày, video hay kênh mới cần thêm thời gian).</div>'}
      ${retentionHtml(data.retention)}${sourcesHtml(data.sources)}
      <h3 class="ch-h" data-raw>${icon("globe", "ic")} Quốc gia xem nhiều nhất <small class="muted">90 ngày qua, theo lượt xem</small></h3>
      ${cs.length ? `<ol class="ch-geo">${cs.map((c) => `<li><span class="ch-geo-n" data-raw><span class="ch-flag" aria-hidden="true">${flagOf(c.c)}</span>${e(countryName(c.c))}</span><span class="ch-geo-bar"><i style="width:${Math.max(2, Math.round((c.views / cmax) * 100))}%"></i></span><span class="ch-geo-v"><b>${nf(c.views)}</b> <small class="muted">${Math.round((c.views / ctot) * 100)}%</small></span></li>`).join("")}</ol>`
        : '<div class="muted">YouTube chưa cho biết quốc gia (cần đủ lượt xem; số liệu chậm 1–2 ngày).</div>'}`;
  }
  // a video's retention: how many of its viewers are still there at each point (YouTube Studio's most read chart)
  function retentionHtml(pts) {
    if (!pts?.length) return "";
    const W = 300, Hh = 100, top = Math.max(1, ...pts.map((p) => p[1])), x = (r) => (r * W).toFixed(1), y = (v) => (Hh - (v / top) * Hh).toFixed(1);
    const line = pts.map((p, i) => `${i ? "L" : "M"}${x(p[0])} ${y(p[1])}`).join(" "), at = (r) => { const p = pts.reduce((a, b) => (Math.abs(b[0] - r) < Math.abs(a[0] - r) ? b : a)); return Math.round(p[1] * 100); };
    return `<h3 class="ch-h" data-raw>${icon("eye", "ic")} Giữ chân người xem <small class="muted">% người xem còn ở lại theo thời lượng video</small></h3>
      <div class="ch-ret"><svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" role="img" aria-label="Còn ${at(0.3)}% ở 30% video, ${at(0.5)}% ở giữa, ${at(0.9)}% gần cuối"><path d="${line} L${W} ${Hh} L0 ${Hh} Z" class="ch-ret-a"/><path d="${line}" class="ch-ret-l" vector-effect="non-scaling-stroke"/></svg>
      <div class="ch-x"><span>Đầu</span><span>Giữa</span><span>Cuối</span></div>
      <div class="ch-ret-k"><span>30% video: <b>${at(0.3)}%</b></span><span>Giữa: <b>${at(0.5)}%</b></span><span>Gần cuối: <b>${at(0.9)}%</b></span></div></div>`;
  }
  // where the views came from in the last 28 days
  function sourcesHtml(list) {
    const ls = (list || []).filter((x) => x.views > 0); if (!ls.length) return "";
    const tot = ls.reduce((a, x) => a + x.views, 0), max = Math.max(...ls.map((x) => x.views));
    return `<h3 class="ch-h" data-raw>${icon("share", "ic")} Nguồn lượt xem <small class="muted">28 ngày qua</small></h3><ol class="ch-geo">${ls.slice(0, 8).map((x) => `<li><span class="ch-geo-n" data-raw>${e(SOURCES[x.s] || x.s)}</span><span class="ch-geo-bar"><i style="width:${Math.max(2, Math.round((x.views / max) * 100))}%"></i></span><span class="ch-geo-v"><b>${nf(x.views)}</b> <small class="muted">${Math.round((x.views / tot) * 100)}%</small></span></li>`).join("")}</ol>`;
  }
  // draws into `box` and keeps it alive: the measure switched, a day touched to read its number
  function chartInto(box, key, video) {
    if (!box) return;
    H.charts ||= {};
    const id = `${key}|${video || ""}`, st = (box._ch ||= { metric: "views" });
    const paint = () => { const d = H.charts[id]?.data; if (!d) return; box.innerHTML = chartHtml(d, st.metric, video); };
    box.onclick = (ev) => {
      const m = ev.target.closest("[data-ch-m]"), col = ev.target.closest(".ch-col");
      if (m) { st.metric = m.dataset.chM; return paint(); }
      if (col) { const d = H.charts[id].data.days[+col.dataset.i], [, name, fmt] = CH_METRICS.find(([k]) => k === st.metric) || CH_METRICS[0];
        box.querySelectorAll(".ch-col").forEach((x) => x.classList.toggle("on", x === col));
        box.querySelector(".ch-read").innerHTML = `<b>${fmt(d[st.metric] || 0)}</b> <span class="muted">${name.toLowerCase()} · ngày ${+d.d.slice(8)}/${+d.d.slice(5, 7)}${st.metric === "views" && d.shorts != null ? ` · video ${nf(d.long)} · Shorts ${nf(d.shorts)}` : ""}</span>`; }
    };
    box.onmouseover = (ev) => { const col = ev.target.closest(".ch-col"); if (col) col.click(); };
    const got = H.charts[id];
    if (got && now() - got.at < 600000) return paint();
    if (!got) box.innerHTML = '<div class="muted ld-tag" role="status" style="padding:10px 0">Đang lấy số liệu từ YouTube Analytics…</div>';
    R().fn("linkCharts", { channel: key, ...(video ? { video } : {}) }).then((data) => { H.charts[id] = { at: now(), data }; if (box.isConnected) paint(); })
      .catch((err) => { if (box.isConnected && !H.charts[id]) box.innerHTML = `<div class="muted" style="padding:10px 0">Chưa lấy được biểu đồ: ${e(err.message || "")}</div>`; });
  }
  function chartBox(j) {
    let d = q("#vf-chart");
    if (!d) { d = document.createElement("dialog"); d.id = "vf-chart"; d.className = "vf-tv vf-chart"; d.addEventListener("click", (ev) => { if (ev.target === d || ev.target.closest("[data-tv-x]")) d.close(); }); document.body.append(d); }
    d.innerHTML = `<div class="vf-tv-head"><b data-raw>${e(jobName(j))}</b><button type="button" class="btn small" data-tv-x>Đóng</button></div><div class="ch-body"><div class="ch-box"></div></div>`;
    d.showModal();
    chartInto(d.querySelector(".ch-box"), j.channel, j.youtube_id);
  }
  // how long the machine has worked on a video so far (the stretches done, plus the one running now)
  const workedMs = (j) => (j.work_s || 0) * 1000 + (j.work_at && ["running", "uploading"].includes(j.status) ? Math.max(0, now() - j.work_at) : 0);
  const workedTxt = (j) => { const ms = workedMs(j); if (ms < 60000) return ""; const m = Math.round(ms / 60000); return m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? String(m % 60).padStart(2, "0") : ""}` : `${m}p`; };   // "2h41", "37p"
  // ---------------------------------------------------------------- when things will be done (the machines' own estimates)
  // A machine says in its heartbeat how many seconds are left on the video it is making (doing.eta, from the time of
  // that heartbeat) and where it stops (until: done, or waiting for the owner), and how long a new video of each of its
  // channels takes with the channel's settings now (est: {channel: seconds}).
  const durTxt = (sec) => { const m = Math.max(1, Math.round(sec / 60)); return m >= 60 ? `${Math.floor(m / 60)} giờ${m % 60 ? ` ${m % 60} phút` : ""}` : `${m} phút`; };
  const atTxt = (ms) => {
    const d = new Date(ms), t = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    const day = (x) => new Date(x).toDateString(), today = now();
    return day(ms) === day(today) ? t : day(ms) === day(today + 86400000) ? `${t} mai` : `${t} ${d.getDate()}/${d.getMonth() + 1}`;
  };
  function finishOf(id, j) {   // {at, until} for a video being made, or null
    const info = H.workers[j?.worker]?.info, d = info?.doing;
    if (!d || d.hub !== id || !Number.isFinite(Number(d.eta)) || !live(j.worker)) return null;
    return { at: (Number(info.at) || now()) + Number(d.eta) * 1000, until: d.until || "done" };
  }
  const finishTxt = (f) => !f ? "" : f.until === "script_review" ? `chờ duyệt kịch bản ~${atTxt(f.at)}` : f.until === "refs" ? `chờ ảnh tham khảo ~${atTxt(f.at)}` : `xong ~${atTxt(f.at)}`;
  function busyUntil(id) {   // when a machine is free for a new video (its current one done), by its own estimate
    const info = H.workers[id]?.info, d = info?.doing;
    return d && Number.isFinite(Number(d.eta)) ? Math.max(now(), (Number(info.at) || now()) + Number(d.eta) * 1000) : now();
  }
  // ---------------------------------------------------------------- the channel's AI advice: one button, its own window
  function adviceOpen(key) {
    let d = q("#vf-adv");
    if (!d) { d = document.createElement("dialog"); d.id = "vf-adv"; d.className = "vf-tv vf-advd"; d.addEventListener("click", (ev) => { if (ev.target === d || ev.target.closest("[data-tv-x]")) d.close(); }); document.body.append(d); }
    q("#adv")?.removeAttribute("id");   // one box of that name in the page: the window's
    d.innerHTML = `<div class="vf-tv-head"><b>AI tư vấn kênh</b><button type="button" class="btn small" data-tv-x>Đóng</button></div><div class="adv-body"><div id="adv"></div></div>`;
    if (!d.open) d.showModal();
    advisorBox(key);
  }
  const adviceBtn = (key, cls = "btn small") => `<button type="button" class="${cls}" data-adv-open="${e(key)}" title="AI tư vấn kênh">${icon("bulb", "ic")}<span>AI tư vấn</span></button>`;
  document.addEventListener("click", (ev) => { const b = ev.target.closest?.("[data-adv-open]"); if (b) adviceOpen(b.dataset.advOpen); });
  // ---------------------------------------------------------------- numbers that count up, paper that flies when they grow
  // A number written with data-count="N" (data-ck = which number it is) runs up to N the first time it is seen in this
  // session, and from the last value seen after that; when it is higher than last time, a little confetti goes up from it.
  const CK = "vf-counts";
  const counts = (() => { try { return JSON.parse(localStorage.getItem(CK) || "{}"); } catch { return {}; } })();
  const seenNow = new Set();
  let countSave = 0;
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  // the confetti comes out of the number itself: put inside its tile (it moves with it), fired once the number is on
  // screen (a number further down the page waits until it is scrolled to)
  function confetti(el) {
    if (calm() || !el.isConnected) return;
    const fire = () => {
      const host = el.closest(".sp-tile, .kpi, .sp-kpis > div") || el.parentElement;
      if (!host) return;
      if (getComputedStyle(host).position === "static") host.style.position = "relative";
      host.style.overflow = "visible";
      const hr = host.getBoundingClientRect(), r = el.getBoundingClientRect();
      const box = document.createElement("span"); box.className = "cf-box"; box.setAttribute("aria-hidden", "true");
      box.style.left = `${r.left - hr.left + r.width / 2}px`; box.style.top = `${r.top - hr.top + r.height / 2}px`;
      const cols = ["#ff4fa3", "#ffd23f", "#38bdf8", "#4ade80", "#a78bfa", "#fb923c"];
      box.innerHTML = Array.from({ length: 26 }, (_, i) => { const a = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 1.6, d = 40 + Math.random() * 80;
        return `<i style="--x:${(Math.cos(a) * d).toFixed(0)}px;--y:${(Math.sin(a) * d).toFixed(0)}px;--r:${(Math.random() * 720 - 360).toFixed(0)}deg;background:${cols[i % cols.length]};animation-delay:${(Math.random() * 0.12).toFixed(2)}s"></i>`; }).join("");
      host.append(box); setTimeout(() => box.remove(), 1600);
    };
    const io = new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) { io.disconnect(); fire(); } }, { threshold: 0.6 });
    io.observe(el);
  }
  function countUp(el) {
    if (el.dataset.cdone) return;
    el.dataset.cdone = "1";
    const to = +el.dataset.count, key = el.dataset.ck || "", pre = el.dataset.pre || "", suf = el.dataset.suf || "";
    if (!Number.isFinite(to)) return;
    const had = key in counts ? +counts[key] : null, from = key && seenNow.has(key) ? to : had == null ? 0 : had;
    if (key) { counts[key] = to; seenNow.add(key); clearTimeout(countSave); countSave = setTimeout(() => { try { localStorage.setItem(CK, JSON.stringify(counts)); } catch {} }, 500); }
    if (had != null && to > had && !(key && el.dataset.quiet)) setTimeout(() => confetti(el), 650);
    if (from === to || calm()) { el.textContent = pre + nf(to) + suf; return; }
    const t0 = performance.now(), dur = 900;
    const step = (t) => { const k = Math.min(1, (t - t0) / dur), v = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))); el.textContent = pre + nf(v) + suf; if (k < 1 && el.isConnected) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }
  let countDue = false;
  new MutationObserver(() => { if (countDue) return; countDue = true; requestAnimationFrame(() => { countDue = false; document.querySelectorAll("[data-count]:not([data-cdone])").forEach(countUp); }); })
    .observe(document.documentElement, { childList: true, subtree: true });
  const cn = (n, ck, pre = "") => `<b data-count="${Math.round(+n || 0)}" data-ck="${e(ck)}" data-pre="${e(pre)}">${pre}${nf(n)}</b>`;
  // ---------------------------------------------------------------- a channel's uploads in the last 24 hours
  // YouTube lets a channel upload only so many videos a day (a Short counts as one). The portal counts what went up in
  // the last 24 hours, knows when YouTube last said "no more today" (a video waiting with that note) and keeps the
  // Shorts cut by hand to SHORT_CUTS a day, so a long episode always finds a slot.
  const SHORT_CUTS = 2;
  function uploadsOf(key) {
    const since = now() - 86400000, list = Object.values(H.vup || {}).filter((v) => v.ch === key && v.at > since);
    const blocked = jobsOf(key).map(([, j]) => j).filter((j) => quotaWait(j)).map((j) => /lúc (\d{1,2}:\d{2})/.exec(j.error || "")?.[1]).filter(Boolean)[0] || "";
    const cuts = Object.keys(H.channels[key]?.short_cuts || {}).map(Number).filter((t) => t > since);
    return { n: list.length, shorts: list.filter((v) => v.short).length, known: !!H.vstatsGot?.[key], blocked, cuts: cuts.length, cutsLeft: Math.max(0, SHORT_CUTS - cuts.length), nextCut: cuts.length >= SHORT_CUTS ? Math.min(...cuts) + 86400000 : 0 };
  }
  const hm2 = (t) => new Date(t).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
  // why "Cắt Short" cannot be pressed now ("" = it can)
  function cutWhy(key) {
    const u = uploadsOf(key);
    if (u.blocked) return `YouTube đã hết lượt tải lên hôm nay, mở lại lúc ${u.blocked}`;
    if (!u.cutsLeft) return `Đã cắt tay ${SHORT_CUTS} Short trong 24 giờ, cắt tiếp được lúc ${hm2(u.nextCut)}`;
    return "";
  }
  function uploadLine(key) {
    const u = uploadsOf(key);
    if (!u.known && !u.blocked) return "";
    return `<div class="up-line${u.blocked ? " bad" : ""}">${icon("upload", "ic")} ${u.known ? `Tải lên 24 giờ: <b>${u.n}</b> video${u.shorts ? ` (trong đó ${u.shorts} Short)` : ""}` : "Tải lên"}${u.blocked ? ` · <b>hết lượt hôm nay, mở lại ${u.blocked}</b>` : ""} · cắt Short tay còn <b>${u.cutsLeft}/${SHORT_CUTS}</b></div>`;
  }
  // ---------------------------------------------------------------- who and what is on right now
  // One button in the top bar, on both faces of the portal: the machines that are on (and what each is doing) and,
  // for Admin tổng, the people signed in (the same records the "Người quản trị" page reads, without going there).
  // what a machine is making, as this viewer may see it: a channel manager sees "video của kênh khác" for a channel
  // that is not theirs (the same rule as the machine's state line)
  const doingName = (d) => (!boss() && !(H.jobs[d.hub] && !foreign(H.jobs[d.hub])) ? "video của kênh khác" : e(String(d.title || "video")));
  // the theme someone is in (セクシー Gợi cảm…) and whether they laid "Tối giản" over it
  const SHOW_NAME = { full: "Gợi cảm", calm: "Êm dịu", funny: "Hài hước", none: "Tập trung" };
  function lookName(v) {
    const id = v?.look || "", t = themeOf(id), name = t ? `${t.jp} ${t.vn.split(" · ")[0]}` : id === "minimal" ? "" : SHOW_NAME[id] || id;
    const min = v?.min || id === "minimal";
    return name ? `${name}${min ? " (đang tối giản)" : ""}` : min ? "Tối giản" : "";
  }
  function onlineBtn() {
    const bar = q("#bell-btn")?.parentElement?.parentElement; if (!bar) return;
    let b = q("#online-btn");
    if (!b) {
      b = document.createElement("button"); b.id = "online-btn"; b.type = "button"; b.className = "btn icon-only online-btn";
      b.setAttribute("aria-label", "Đang online"); b.title = "Máy và người đang online";
      q("#bell-btn").parentElement.before(b);
      b.onclick = () => onlineBox();
    }
    // two counts: the machines that are on (top) and the people signed in now (bottom)
    const n = machines().filter(live).length, p = H.peopleOn;
    const html = `${icon("users")}<i class="on-n on-m${n ? " ok" : ""}" title="Máy đang bật">${icon("cpu", "ic")}${n}</i>${p != null ? `<i class="on-n on-p${p ? " ok" : ""}" title="Người đang online">${icon("users", "ic")}${p}</i>` : ""}`;
    if (b._html !== html) { b._html = html; b.innerHTML = html; }
    if (!H.peopleAt || now() - H.peopleAt > 120000) { H.peopleAt = now(); peopleOnline().then((c) => { H.peopleOn = c; onlineBtn(); }).catch(() => {}); }
  }
  // how many people are on the portal now (Admin tổng: everyone; a channel manager: the other managers)
  async function peopleOnline() {
    const uid = encodeURIComponent(R().uid()), on = (v) => !!v && !(v.out && v.out >= v.seen - 5000) && now() - v.seen < 150000;
    if (R().role() === "owner") return Object.values((await R().db("GET", `vfseen/${uid}`)) || {}).filter(on).length;
    const list = Object.keys((await R().db("GET", `vfm/${uid}`)) || {});
    const seen = await Promise.all(list.map((k) => R().db("GET", `vfseen/${uid}/${encodeURIComponent(k)}`).catch(() => null)));
    return seen.filter(on).length;
  }
  async function onlineBox() {
    let d = q("#vf-online");
    if (!d) { d = document.createElement("dialog"); d.id = "vf-online"; d.className = "vf-tv vf-online"; d.addEventListener("click", (ev) => { if (ev.target === d || ev.target.closest("[data-tv-x]")) d.close(); }); document.body.append(d); }
    const owner = R().role() === "owner", uid = encodeURIComponent(R().uid());
    const mach = () => machines().map((id) => { const w = H.workers[id] || {}, on = live(id), doing = w.info?.doing;
      return `<a class="on-row" href="${href("m", id)}" data-tv-x><span class="on-dot${on ? " ok" : ""}"></span><span class="on-b"><b>${e(wname(id))}</b><small>${on ? (doing?.title ? `Đang làm: ${doingName(doing)} · ${Math.round((doing.progress || 0) * 100)}%` : "Đang bật · rảnh") : `Tắt${w.info?.at ? ` · thấy lần cuối ${ago(w.info.at)}` : ""}`}</small></span></a>`; }).join("") || '<div class="muted">Chưa có máy nào.</div>';
    const draw = (people) => { d.innerHTML = `<div class="vf-tv-head"><b>Đang online</b><button type="button" class="btn small" data-tv-x>Đóng</button></div><div class="on-body">
      <h3 class="on-h">${icon("cpu", "ic")} Máy làm video <small class="muted">${machines().filter(live).length}/${machines().length} đang bật</small></h3>${mach()}
      ${owner ? `<h3 class="on-h">${icon("users", "ic")} Người dùng portal</h3>${people}` : ""}</div>`; };
    draw('<div class="muted ld-tag" role="status">Đang đọc…</div>');
    if (!d.open) d.showModal();
    if (!owner) {
      try {
        const list = Object.entries((await R().db("GET", `vfm/${uid}`)) || {}).filter(([, m]) => m && m.email);
        const seen = await Promise.all(list.map(([k]) => R().db("GET", `vfseen/${uid}/${encodeURIComponent(k)}`).catch(() => null)));
        const rows = list.map(([k, m], i) => { const v = seen[i], on = !!v && !(v.out && v.out >= v.seen - 5000) && now() - v.seen < 150000;
          return [on, `<div class="on-row"><span class="on-dot${on ? " ok" : ""}"></span><span class="on-b"><b data-raw>${e(String(m.email).split("@")[0])}</b><small>${on ? "đang online" : v?.seen ? `offline · thấy lần cuối ${ago(v.seen)}` : "chưa có ghi nhận"}</small></span></div>`]; })
          .sort((a, b) => b[0] - a[0]).map((x) => x[1]).join("");
        if (d.open) { const body = d.querySelector(".on-body"); body.insertAdjacentHTML("beforeend", `<h3 class="on-h">${icon("users", "ic")} Quản trị viên</h3>${rows || '<div class="muted">Chưa có ai khác.</div>'}`); }
      } catch { /* the machines are still shown */ }
      return;
    }
    try {
      const [list, seens, sess, kicks] = await Promise.all([R().db("GET", `vfm/${uid}`).catch(() => null), R().db("GET", `vfseen/${uid}`).catch(() => null), R().db("GET", `vfsess/${uid}`).catch(() => null), R().db("GET", `vfkick/${uid}`).catch(() => null)]);
      const people = [["owner", R().email(), "Admin tổng"], ...Object.entries(list || {}).filter(([, m]) => m && m.email).map(([k, m]) => [k, m.email, "Quản trị kênh"])];
      const rows = people.map(([k, mail, role]) => {
        const v = (seens || {})[k], kicked = (kicks || {})[k] && v && kicks[k] > (v.login || 0);
        const on = !!v && !kicked && !(v.out && v.out >= v.seen - 5000) && now() - v.seen < 150000;
        const devs = Object.values((sess || {})[k] || {}).filter((x) => x && now() - (x.seen || 0) < 180000);
        // how long this visit has lasted: from the start of the oldest session still alive (failing that, the sign-in)
        const from = +v?.since || 0, mins = from ? Math.max(0, Math.round((now() - from) / 60000)) : 0;
        const since = !from ? "" : mins >= 1 ? `từ ${mins >= 60 ? `${Math.floor(mins / 60)} giờ${mins % 60 ? ` ${mins % 60} phút` : ""}` : `${mins} phút`} trước` : "· vừa vào";
        const where = devs.map((x) => `${x.mobile ? "điện thoại" : "máy tính"}${x.city ? ` · ${x.city}` : ""}`).filter((x, i, a) => a.indexOf(x) === i).slice(0, 3).join("; ");
        const uses = v && (v.ui || v.look) ? ` · ${v.ui === "simple" ? "Đơn giản" : "Chuyên gia"}${lookName(v) ? ` · ${e(lookName(v))}` : ""}` : "";
        return [on, `<div class="on-row"><span class="on-dot${on ? " ok" : ""}"></span><span class="on-b"><b data-raw>${e(String(mail).split("@")[0])}</b><small>${role} · ${on ? `đang online${since ? ` ${since}` : ""}${where ? ` (${e(where)})` : ""}` : kicked ? "đã bị buộc đăng xuất" : v?.seen ? `offline · thấy lần cuối ${ago(v.seen)}` : "chưa có ghi nhận"}${uses}</small></span></div>`];
      }).sort((a, b) => b[0] - a[0]).map((x) => x[1]).join("");
      if (d.open) draw(rows + (boss() ? `<a class="btn small" style="margin-top:10px" href="${href("admins")}" data-tv-x>Xem phiên đăng nhập chi tiết</a>` : ""));
    } catch (err) { if (d.open) draw(`<div class="muted">Chưa đọc được danh sách: ${e(err.message || "")}</div>`); }
  }
  const KIND = { command: "Lệnh từ portal", task: "Cài đặt / tải / AI", video: "Video" };
  function drawLive(id) {
    const w = H.workers[id] || {}, box = q("#md-live"), au = q("#md-audit"), st = q("#md-state");
    const portrait = q("#md-character");
    if (portrait) { const mood = workerMood(id); if (portrait.dataset.mood !== mood) { portrait.dataset.mood = mood; portrait.innerHTML = machineArt(id, mood); q("#md-hero")?.classList.toggle("asleep", mood === "offline"); } }
    const enabled = live(id) && !H.workerReadError && !H.reg[id]?.revoked;
    ["md-enter", "md-ai", "md-agent", "md-fetch", "md-ts", "md-ts-look"].forEach(key => { const b = q("#" + key); if (b && !b.hasAttribute("aria-busy")) b.disabled = !enabled || !boss(); });
    qa("[data-install]").forEach(b => { if (!b.hasAttribute("aria-busy")) b.disabled = !enabled || !boss(); });
    if (st) { const [t, cls] = stateOf(id); st.className = `badge ${cls}`; st.textContent = shortState(t); st.title = t; }
    if (box) {
      const had = box.querySelector("details.vf-tech"), techOpen = had ? had.open : false;  // folded at first, then as the owner left it across the refresh
      const offHelp = H.reg[id]?.revoked ? '<p class="muted">Máy này đã bị thu hồi quyền.</p>'
        : !w.info?.at ? note("<b>Máy này chưa kết nối lần nào.</b> Mở Video Factory trên máy đó và dán mã kết nối vào ô “Mã ghép nối”; mất mã thì thu hồi máy rồi tạo mã mới.", "warn")
        : note(`<b>Máy đang mất liên lạc.</b> Cách xử lý: mở Video Factory trên máy đó, hoặc kiểm tra mạng của máy. Khi máy kết nối lại, trang này tự cập nhật và các nút điều khiển mở lại.${w.info?.at ? ` Liên lạc cuối: ${ago(w.info.at)}.` : ""}`, "warn");
      // what the machine is doing first, how loaded it is, the AI it works with, what it is made of; the line, the
      // battery and the electricity last, folded
      box.innerHTML = (H.workerReadError ? note("Chưa tải được trạng thái mới. Các thao tác từ xa tạm khoá cho tới khi kết nối trở lại.", "warn") : statusView(id) + (live(id) ? loadView(w.info?.m) + coolView(id) : offHelp)) + aiView((H.workers[id]?.caps || {}).ai) + specView(id) + techView(id, techOpen);
    }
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
    // the heartbeat arrives by its stream (watchBeats): here only the page is drawn again; the machine's logs and history
    // are read every 2 minutes by refresh(). Reading everything every 10 s cost megabytes an hour of database downloads.
    if (!document.hidden && H.route.page === "machine") drawLive(H.route.id);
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
        await new Promise((res) => setTimeout(res, 5000));
      }
    } finally { pollTasks.on = ""; }
  }

  // The machine's own screen through the portal (the owner only): everything on it travels through the database, which
  // bills every byte, so it is said before it opens
  // For an admin who is not the owner: the machine's screen is opened on the machine itself, from a link (free: nothing
  // goes through the database)
  function localLink(id, video = 0, why = "") {
    const port = +(H.workers[id]?.info?.port || 8765);   // the machine says which port its screen answers on
    const url = `http://127.0.0.1:${port}/${video ? `#/v/${video}` : ""}`;
    // always the same character here: Noir, in her black bunny suit (the owner's choice)
    let pic = "/static/art/waifu/nk-noir.webp";
    try { const m = window.VFWaifu?.all?.().find((x) => x.id === "nk-noir"); if (m) pic = window.VFWaifu.srcOf(m); } catch { /* the plain path */ }
    const box = document.createElement("div");
    box.style.cssText = "position:fixed;inset:0;z-index:9995;background:rgba(0,0,0,.6);display:grid;place-items:center;padding:16px";
    box.innerHTML = `<div class="card" role="dialog" aria-modal="true" aria-labelledby="ll-h" style="width:min(600px,100%);margin:0;overflow:hidden">
      <div style="display:flex;gap:16px;align-items:flex-end">
        ${pic ? `<img src="${e(pic)}" alt="" aria-hidden="true" style="flex:0 0 auto;width:min(36%,190px);max-height:280px;object-fit:contain;align-self:flex-end;filter:drop-shadow(0 8px 18px rgba(0,0,0,.45))">` : ""}
        <div style="flex:1;min-width:0">
          <h2 id="ll-h" style="margin-top:0">Mở trên máy ${e(wname(id))}</h2>
          <p style="margin:0 0 12px">Mở link này ngay trên máy ${e(wname(id))}${video ? (why || " để xem và duyệt video") : ""} nha~</p>
          <input id="ll-url" readonly value="${e(url)}" style="width:100%;margin-bottom:10px" aria-label="Link mở trên máy">
          ${video ? `<div class="ll-pin" id="ll-pin" hidden>Mã PIN mở video: <b id="ll-pin-n"></b><button type="button" class="btn small" id="ll-pin-c">Copy</button></div>` : ""}
          <div class="row" style="gap:8px;justify-content:flex-end"><button class="btn small fit" id="ll-close">Đóng</button><button class="btn primary small fit" id="ll-open">Mở link</button></div>
        </div>
      </div></div>`;
    document.body.appendChild(box);
    const close = () => box.remove();
    if (video) R().ask(id, `/api/videos/${parseInt(video, 10)}/pin`).then((r) => {
      if (!r?.pin || !r.on || !box.isConnected) return;
      box.querySelector("#ll-pin-n").textContent = r.pin; box.querySelector("#ll-pin").hidden = false;
      box.querySelector("#ll-pin-c").onclick = () => { navigator.clipboard?.writeText(r.pin); say("Đã chép mã PIN."); };
    }).catch(() => {});
    box.onclick = (ev) => { if (ev.target === box) close(); };
    box.querySelector("#ll-close").onclick = close;
    box.addEventListener("keydown", (ev) => { if (ev.key === "Escape") close(); });
    box.querySelector("#ll-open").onclick = () => { window.open(url, "_blank", "noopener"); close(); };
    box.querySelector("#ll-open").focus();
  }

  // The machine's own screen is never opened through the portal (every picture and list of it went through the
  // database): everyone, the owner too, gets the link to open it on the machine itself.
  function enterMachine(id, video = 0, why = "") { return localLink(id, video, why); }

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

  // ---------------------------------------------------------------- the studio's voice
  // What the chosen character says (waifu.js: window.VFVoice). Everything here is extra: without her the plain
  // text, the badge and the icons are shown exactly as before.
  const voice = (kind, d, seed) => window.VFVoice?.say?.(kind, d, seed) || "";
  // the studio's own word for a page, as a small second line beside its plain name
  const lingo = (k) => { const t = window.VFVoice?.lingo?.[k]; return t ? ` <small class="gv-lingo">${e(t)}</small>` : ""; };
  // A video's road as a storyboard strip: kịch bản → giọng → ảnh → dựng → duyệt → lên sóng (the order the machines
  // work in). Done steps are lit, the one in hand opens up with its name and percentage, and the usual badge stays
  // underneath. A status that has no place on the road (cancelled, a source scan, something new) gets null: the badge alone.
  const SB = [["kịch bản", "✎"], ["giọng", "♪"], ["ảnh", "▣"], ["dựng", "✂︎"], ["duyệt", "◉"], ["lên sóng", "▶︎"]];
  const SB_STAGE = { download: 0, transcribe: 0, translate: 0, research: 0, script: 0, voice: 1, images: 2, sheets: 2, clips: 2, thumbnail: 3, sound: 3, render: 3, check: 3 };
  function storyboard(j) {
    if (!window.VFVoice || j.kind === "crawl") return null;
    const s = j.status, at = SB_STAGE[j.stage];
    let cur, mode;  // cur: the step in hand; mode: run (a machine is on it), wait (the owner's turn), sched, bad, done, idle (no step in hand)
    if (["queued", "claimed", "waiting"].includes(s)) [cur, mode] = [-1, "idle"];
    else if (s === "running") [cur, mode] = [at ?? 0, "run"];
    else if (s === "script_review") [cur, mode] = [0, "wait"];
    else if (s === "refs") [cur, mode] = [2, "wait"];
    else if (s === "review") [cur, mode] = [4, "wait"];
    else if (s === "uploading") [cur, mode] = [5, "run"];
    else if (s === "scheduled") [cur, mode] = [5, "sched"];
    else if (s === "published") [cur, mode] = [6, "done"];
    else if (s === "done") [cur, mode] = [5, "idle"];  // finished, but not known to be on air
    else if (s === "error" && at != null) [cur, mode] = [at, "bad"];
    else return null;
    const pct = s === "running" && j.stage ? ` <b>${Math.round((j.progress || 0) * 100)}%</b>` : "";
    return `<div class="gv-sb" data-mode="${mode}"><ol class="gv-steps" aria-hidden="true">${SB.map(([l, g], i) => {
      const here = i === cur && mode !== "idle";
      return `<li class="${i < cur ? "on" : here ? "cur" : ""}" title="${l}"><i>${g}</i>${here ? `<span>${mode === "sched" ? "hẹn giờ" : mode === "bad" ? `${l} · lỗi` : l}${pct}</span>` : ""}</li>`;
    }).join("")}</ol>${jobLabel(j)}</div>`;
  }
  // one line under a machine's name, in her words, from the same state the card shows
  function moodLine(id) {
    const v = window.VFVoice;
    if (!v?.machineLine || H.reg[id]?.revoked) return "";
    const i = H.workers[id]?.info || {}, d = i.doing, busy = ["busy", "running"].includes(i.state) || (i.state === "setup" && !!i.doing);
    const st = !live(id) ? (i.at ? "off" : "never") : i.state === "setup" && !i.doing ? "setup" : i.alert ? "paused" : busy && d ? "work" : busy ? "busy" : "idle";
    const line = v.machineLine(st, { stage: d?.stage, n: st === "work" ? Math.max(0, Math.min(100, Math.round((Number(d.progress) || 0) * 100))) : Number(i.queued) || 0, ago: ago(i.at) }, id);
    return line ? `<small class="gv-mood" aria-hidden="true">${e(line)}</small>` : "";
  }

  // ---------------------------------------------------------------- notifications (the bell, top right)
  const NKEY = () => `vf-alerts-${R().uid()}`;
  H.alerts = [];
  // text: the plain fact (kept for screen readers and desktop notices). say: the same news in the character's words;
  // detail: a line worth reading in full under it (an error, the reason a machine paused).
  // who tells a piece of news: the character of the channel the video belongs to, or of the machine it is about
  const teller = (id) => { const jm = /^(?:r|d|e):([^:]+)/.exec(id), mm = /^(?:off|on|p|k|h|dk|ram):(.+?):[^:]*$/.exec(id); return jm ? H.jobs[jm[1]]?.channel || "" : mm ? "m" + mm[1] : ""; };
  function notify(id, text, kind, link, say = "", detail = "") {
    if (H.alerts.some((a) => a.id === id)) return;
    const who = teller(id);
    H.alerts.unshift({ id, at: now(), text, kind, link, read: false, ...(who ? { who } : {}), ...(say ? { say, detail } : {}) });
    H.alerts = H.alerts.slice(0, 60);
    try { localStorage.setItem(NKEY(), JSON.stringify(H.alerts)); } catch {}
    drawBellHub();
    // she also says it at the bottom of the screen, but only for news that arrives while the page is open and in view
    // news goes to the bell only: nothing pops up over the page (the owner asked for a quiet screen)
    if (window.Notification?.permission === "granted" && document.hidden && !pushFlag() /* with push on, the server's notice is the one shown */) try { new Notification("Video Factory", { body: text }); } catch {}
  }
  function drawBellHub() {
    const b = q("#bell-btn"); if (!b) return;
    const unread = H.alerts.filter((a) => !a.read).length;
    b.innerHTML = icon("bell") + (unread ? `<span class="count" aria-hidden="true">${unread > 9 ? "9+" : unread}</span>` : "");
    b.setAttribute("aria-label", unread ? `Thông báo, ${unread} chưa đọc` : "Thông báo");
  }
  function openBellHub() {
    // a plain notification list, the way apps show one: a header with the count and "clear", the ask to get news on
    // this device as one slim line, then the news newest first, the unread ones grouped on top. Each row: a small face
    // with the kind of news on it, the fact in words (two lines at most), its kind and when. A tap goes to it.
    const panel = q("#bell-panel");
    const KIND = { done: ["Đã xong", "ok", "ok"], review: ["Chờ duyệt", "warn", "edit"], error: ["Lỗi", "bad", "bad"], off: ["Máy tắt", "bad", "plug"], hot: ["Máy nóng", "bad", "flame"], warn: ["Chú ý", "warn", "warn"] };
    const V = window.VFVoice, desk = !simple() && !pushCan() && window.Notification && Notification.permission === "default" ? '<button class="btn small" id="bn-desk">Báo cả khi tab ẩn</button>' : "";
    const face = (a) => { const k = KIND[a.kind] || ["", "", "bell"]; return `<span class="bn-face">${V?.face && !noArt() ? V.face("", a.who || teller(a.id)) : `<span class="bn-dot ${k[1]}">${icon(k[2], "ic")}</span>`}<i class="bn-kind ${k[1]}" aria-hidden="true">${icon(k[2], "ic")}</i></span>`; };
    const row = (a, i) => { const k = KIND[a.kind] || ["Tin", "", "bell"];
      return `<button class="bn-row ${a.read ? "" : "unread"}" data-i="${i}">${face(a)}<span class="bn-txt"><span class="bn-t">${e(String(a.text || a.say || "").replace(/\s+/g, " "))}</span><span class="bn-m"><span class="bn-tag ${k[1]}">${k[0]}</span>${e(ago(a.at))}${times[`${a.kind}|${a.text}`] > 1 ? `<span class="bn-x">×${times[`${a.kind}|${a.text}`]}</span>` : ""}</span></span>${a.read ? "" : '<span class="bn-new" aria-label="chưa đọc"></span>'}</button>`; };
    // the same news again and again (a machine dropping off several times) is one row with how many times
    const times = {}, firstOf = new Set();
    H.alerts.forEach((a, i) => { const k = `${a.kind}|${a.text}`; if (!(k in times)) { times[k] = 0; firstOf.add(i); } times[k]++; });
    const once = H.alerts.map((a, i) => [a, i]).filter(([, i]) => firstOf.has(i));
    const unread = once.filter(([a]) => !a.read), seen = once.filter(([a]) => a.read);
    const pushBox = `<div id="bn-push" class="bn-push" style="${pushBoxCss(pushTop())}"></div>`, askFirst = pushTop();
    panel.innerHTML = `<div class="bn-head"><b>Thông báo</b>${unread.length ? `<span class="bn-count">${unread.length} mới</span>` : ""}<span style="flex:1"></span>${H.alerts.length ? '<button class="btn small" id="bn-clear" title="Xoá hết thông báo">Xoá hết</button>' : ""}</div>`
      + (askFirst ? pushBox : "")
      + (H.alerts.length
        ? (unread.length ? `<div class="bn-sec">Mới</div>${unread.map(([a, i]) => row(a, i)).join("")}` : "") + (seen.length ? `<div class="bn-sec">Trước đó</div>${seen.map(([a, i]) => row(a, i)).join("")}` : "") + (desk ? `<div class="bn-foot">${desk}</div>` : "")
        : `<div class="bn-empty">${icon("bell", "ic")}<span>Chưa có thông báo nào</span>${desk}</div>`)
      + (askFirst ? "" : pushBox);  // push to this device (drawPush)
    drawPush();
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
      pushClick(ev.target.closest("button")?.id || "");
    };
  }

  // ---------------------------------------------------------------- the opening game: win it and pick the look, lose it and the look is drawn by lot
  // Once a day for each account on this device, after the opening screen: swat flies or shoot birds, chosen at random. It is meant to be
  // fair but not easy (about two wins in five; the numbers are in GAME). The look it gives holds for a day; a channel manager cannot change it meanwhile
  // (the show button is hidden). Only the portal's owner may skip it. The four looks are the show levels of studio.js.
  addEventListener("vf-muse-picked", (ev) => {
    if (!H.active || R().test) return;
    R().db("POST", `vfgate/${encodeURIComponent(R().uid())}/${encodeURIComponent(boss() ? "owner" : myKey())}`,
      { won: true, mode: "char", theme: document.documentElement.dataset.show || "", char: String(ev.detail || "").slice(0, 60), at: now() }).catch(() => {});
  });
  const GATE_THEMES = [
    { id: "full", jp: "セクシー", sub: "全力ショー", vn: "Gợi cảm · đủ hiệu ứng", pic: "/static/art/waifu/al-unzen.webp" },
    { id: "calm", jp: "まったり", sub: "ほっこり", vn: "Êm dịu · chill, xinh, cute", pic: "/static/art/funny/f31.webp" },
    { id: "none", jp: "集中", sub: "絵なし", vn: "Tập trung · không ảnh", pic: "" },
    { id: "funny", jp: "おもしろ", sub: "ネタ画像", vn: "Hài hước · ảnh anime hài", pic: "/static/art/funny/f01.webp" },
  ];
  // when the check is lost (or given up) the card is drawn with these odds, in GATE_THEMES order: sexy 1%, calm 5%, focus 24%, funny 70%
  const GATE_ODDS = [0.01, 0.05, 0.24, 0.7];
  const gateDraw = () => { let r = Math.random(); for (let i = 0; i < GATE_ODDS.length; i++) { if ((r -= GATE_ODDS[i]) < 0) return i; } return GATE_ODDS.length - 1; };
  const GAME = {
    secs: 10,
    flies: { need: 5, alive: 5, speed: [200, 340], turn: [0.14, 0.4], dodge: 90, flee: 1.15, hit: 28 },
    birds: { need: 4, shots: 10, speed: [260, 420], every: [0.35, 0.65], hit: 25 },
  };
  const gateKey = () => `vf-gate1-${R().uid()}-${boss() ? "owner" : myKey()}`;
  const DAY = 86400000;
  const signInAt = () => { try { return Date.parse(window.firebase?.auth?.().currentUser?.metadata?.lastSignInTime || "") || 0; } catch { return 0; } };
  const gateHeld = () => { try { const g = JSON.parse(localStorage.getItem(gateKey()) || "null"); return g && g.until > Date.now() && (!g.login || !signInAt() || g.login === signInAt()) ? g : null; } catch { return null; } };
  const dayOf = (t = Date.now()) => { const x = new Date(t); return `${x.getFullYear()}-${x.getMonth() + 1}-${x.getDate()}`; };
  // "pick" way in: a theme holds one day at most (24 hours from the choice); then the day's question comes again and the
  // theme that just ran out is sealed for a 4-hour cool-down (a key on its card, the time left counting down). To take it
  // again before that, the game has to be passed.
  // kept on the server (vfgatelast/<owner>/<who>), so another phone or computer knows it too; this browser's copy if the server does not answer
  const lastPath = () => `vfgatelast/${encodeURIComponent(R().uid())}/${encodeURIComponent(boss() ? "owner" : myKey())}`;
  // The rules of the way in, set by Admin tổng on the "Trò chơi & theme" page (vfgatecfg/<owner>); these are the defaults
  const GATE_DEF = { mode: "pick", on: true, skip: false, hold: 8, cool: 4, unlock: true, keep: true };
  const gateCfgOf = (c) => {
    const x = { ...GATE_DEF, ...(c || {}) }, num = (v, lo, hi, d) => (Number.isFinite(+v) ? Math.min(hi, Math.max(lo, +v)) : d);
    return { mode: "pick", on: false, skip: !!x.skip, hold: num(x.hold, 1, 168, 24), cool: 0, unlock: false, keep: x.keep !== false };
  };
  let GC = gateCfgOf(null);
  const gateCfg = async () => (GC = gateCfgOf(await R().db("GET", `vfgatecfg/${encodeURIComponent(R().uid())}`).catch(() => null)));
  const sealedTheme = async () => {   // {theme, open}: the theme that ran out and when it opens again; null when none is sealed
    let l = await R().db("GET", lastPath()).catch(() => undefined);
    if (l === undefined) try { l = JSON.parse(localStorage.getItem(gateKey() + "-last") || "null"); } catch { l = null; }
    if (!l?.theme) return null;
    const ended = +l.until || (() => { const [y, m, d] = String(l.day || "").split("-").map(Number); return y ? new Date(y, m - 1, d + 1).getTime() : 0; })();   // an older record: its day's end
    if (Date.now() < ended) return { cur: { theme: l.theme, until: ended }, ...(l.sealed?.open > Date.now() ? { theme: l.sealed.theme, open: l.sealed.open } : {}) };   // its day still runs: free to keep (until that day ends); the one before it may still be sealed
    if (!GC.cool) return null;   // no cool-down: every theme free again at once
    const open = ended + GC.cool * 3600000;
    return Date.now() < open ? { theme: l.theme, open } : null;
  };
  const gateLock = (on) => document.documentElement.classList.toggle("gate-lock", !!on);
  // ---- the themes take turns: each runs GC.hold hours (4), then the next one in GATE_THEMES order starts by itself and
  // the one that ended is sealed for GC.cool hours. Any other theme can be taken from "Góc sáng tạo" meanwhile, except
  // the sealed one. "Tối giản" lays over every theme: no anime anywhere, the plain look, while the turns go on underneath.
  const MIN_KEY = () => `vf-minimal-${R().uid()}`;
  const minimal = () => true;   // the plain look of the local app, always
  addEventListener("vf-show", () => { const cur = document.documentElement.dataset.show; if (R().role() === "member" && cur && !themeOk(cur) && window.VFStudio?.show) window.VFStudio.show.set(allowedThemes()[0], true); });
  const themeRec = () => { try { return JSON.parse(localStorage.getItem(gateKey()) || "null"); } catch { return null; } };
  const themeOf = (id) => GATE_THEMES.find((t) => t.id === id);
  const nextTheme = (id, sealed = "") => { const i = GATE_THEMES.findIndex((t) => t.id === id); for (let k = 1; k <= GATE_THEMES.length; k++) { const t = GATE_THEMES[(i + k) % GATE_THEMES.length]; if (t.id !== sealed && t.id !== id) return t.id; } return GATE_THEMES[0].id; };
  const showTheme = (id) => { if (id && id !== "skip" && !themeOk(id)) id = allowedThemes()[0]; if (id && id !== "skip") document.documentElement.dataset.vt = id; const want = minimal() ? "none" : id; if (window.VFStudio?.show && window.VFStudio.show.get() !== want) window.VFStudio.show.set(want); };
  function takeTheme(id, sealed) {   // a theme runs from now for GC.hold hours (sealed: {theme, open} carried along)
    const until = Date.now() + GC.hold * 3600000, rec = { theme: id, until, login: signInAt(), ...(sealed?.open > Date.now() ? { sealed } : {}) };
    try { localStorage.setItem(gateKey(), JSON.stringify(rec)); localStorage.setItem(gateKey() + "-last", JSON.stringify({ theme: id, day: dayOf(), until, ...(rec.sealed ? { sealed } : {}) })); } catch {}
    R().db("PUT", lastPath(), { theme: id, day: dayOf(), until, ...(rec.sealed ? { sealed } : {}) }).catch(() => {});
    gateLock(true); showTheme(id); armTheme(); themeNews();
  }
  function rotateTheme() {   // the running theme ended: the next one starts, the ended one is sealed
    const r = themeRec(); if (!r?.theme || r.theme === "skip") return false;
    const sealed = GC.cool ? { theme: r.theme, open: (+r.until || Date.now()) + GC.cool * 3600000 } : null, next = nextTheme(r.theme, sealed?.theme);
    takeTheme(next, sealed);
    if (H.active) say(`Đã sang theme ${themeOf(next)?.vn.split(" · ")[0] || next} · chạy ${GC.hold} giờ.`);
    return true;
  }
  function armTheme() {
    clearTimeout(armTheme.t);
    return;   // a theme stays until its person changes it (it used to hand over to the next one by itself)
    const r = themeRec(); if (!r?.until || r.theme === "skip" || GC.mode !== "pick") return;
    armTheme.t = setTimeout(() => { rotateTheme(); }, Math.min(2 ** 31 - 1, Math.max(1000, r.until - Date.now())));
  }
  const hm = (ms) => { const m = Math.max(0, Math.round(ms / 60000)); return m >= 60 ? `${Math.floor(m / 60)} giờ ${m % 60} phút` : `${m} phút`; };
  // "Theme Êm dịu · còn 2 giờ 13 phút · tiếp theo: Tập trung" (the simple face shows it; "" when no turns run)
  function themeLine() {
    const r = themeRec(); if (!r?.theme || r.theme === "skip" || !(r.until > Date.now()) || !GC.on) return "";
    const nm = (id) => e(themeOf(id)?.vn.split(" · ")[0] || id), nx = nextTheme(r.theme, r.theme);
    return `${minimal() ? "Tối giản · " : ""}Theme <b>${nm(r.theme)}</b>${nx ? "" : ""}`;
  }
  function themeStrip() {
    const r = themeRec(), on = r?.theme && r.theme !== "skip" && r.until > Date.now(), t = on && themeOf(r.theme);
    if (!t) return `<span class="sp-th-n">Chưa chọn theme</span><button type="button" class="btn small primary" data-theme-open>Chọn theme</button>`;
    const pct = Math.max(0, Math.min(1, 1 - (r.until - Date.now()) / (GC.hold * 3600000))), nx = themeOf(nextTheme(r.theme, r.theme));
    const left = r.until - Date.now(), hh = Math.floor(left / 3600000), mm = Math.floor((left % 3600000) / 60000);
    return `<span class="th-l"><b class="th-jp" lang="ja">${t.jp}</b><span class="th-n">${e(t.vn.split(" · ")[0])}${minimal() ? " · tối giản" : ""}</span></span>
      ${pct > 2 || nx === 0 || hh < 0 || mm < 0 ? "" : ""}<button type="button" class="btn small icon-only th-btn" data-theme-open title="Đổi theme" aria-label="Đổi theme">${icon("palette")}</button>`;
  }
  function themeNews() {
    qa("[data-theme-line]").forEach((x) => { x.innerHTML = themeLine(); x.hidden = !x.innerHTML; });
    qa("[data-theme-strip]").forEach((x) => { x.innerHTML = themeStrip(); });
  }
  document.addEventListener("click", (ev) => { if (ev.target.closest?.("[data-theme-open]")) q("#theme-btn")?.click(); });
  setInterval(() => { if (!document.hidden && !H.snailDrag) themeNews(); }, 60000);
  // ---- someone peeks over the theme strip: a character cut out of her picture (no background), now and then, and at
  // once when the strip is tapped; a different one each time
  const PEEKERS = "2b,aerith,aglaea,albedo,astra,beidou,burnice,caesar,camellya,candace,chiori,dehya,emilie,escoffier,eula,evelyn,jane,jean,lisa,makima,mitsuri,miyabi,rina,rosaria,sara,tifa,trigger,xilonen,yanagi,yixuan,yor,zhuyuan".split(",");
  let peekLast = "", peekBusy = false;
  // she leans out from behind the side menu's right edge, looks, and goes back: when the menu is opened, and now and
  // then while it stays open (a phone shows the menu over the page; a wide screen keeps it open)
  function peek() {
    const side = q("#side");
    if (!side || peekBusy || noArt() || document.hidden || !side.getClientRects().length) return;   // (asked for less motion: she still looks, without sliding)
    const r = side.getBoundingClientRect(); if (r.right < 40 || r.width < 120) return;
    peekBusy = true;
    let who; do { who = PEEKERS[Math.floor(Math.random() * PEEKERS.length)]; } while (who === peekLast && PEEKERS.length > 1);
    peekLast = who;
    const box = document.createElement("span"); box.className = "th-peek side-peek"; box.setAttribute("aria-hidden", "true");
    box.style.left = `${Math.round(r.right - 2)}px`; box.style.top = `${Math.round(Math.max(90, Math.min(innerHeight - 160, 120 + Math.random() * (innerHeight - 300))))}px`;
    box.style.setProperty("--tilt", `${(Math.random() * 10 - 5).toFixed(1)}deg`);
    box.innerHTML = `<img src="/static/art/thumb/${who}.webp" alt="">`;
    const img = box.firstChild;
    img.onload = () => { document.body.append(box); requestAnimationFrame(() => requestAnimationFrame(() => box.classList.add("on"))); setTimeout(() => box.classList.remove("on"), 2600); setTimeout(() => { box.remove(); peekBusy = false; }, 3300); };
    img.onerror = () => { peekBusy = false; };
  }
  // the menu opening (however it was opened), and a tap on the menu anywhere but a link
  let menuWas = document.body.classList.contains("menu");
  new MutationObserver(() => { const on = document.body.classList.contains("menu"); if (on && !menuWas) setTimeout(peek, 380); menuWas = on; }).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  document.addEventListener("click", (ev) => { if (ev.target.closest?.("#side") && !ev.target.closest("a,button,input,select,label")) peek(); });
  (function peekLater() { setTimeout(() => { const side = q("#side"); if (H.active && side && (document.body.classList.contains("menu") || innerWidth > 1000)) peek(); peekLater(); }, 20000 + Math.random() * 40000); })();
  // the snail of the running theme: a cartoon with goggly eyes that can be dragged back to the start of its bar; it
  // yells, then crawls back where it belongs (only for fun: the theme's time does not change)
  const SNAIL = `<span class="vft-snail" title="Kéo thử mình về đầu xem"><svg viewBox="0 0 48 34" width="34" height="24" aria-hidden="true">
    <path d="M3 30 Q2 24 10 23 L30 23 Q40 23 44 30 Q46 33 40 33 L8 33 Q3 33 3 30Z" fill="#9be06b" stroke="#2a1838" stroke-width="1.6"/>
    <circle cx="24" cy="17" r="11" fill="#ff8fc1" stroke="#2a1838" stroke-width="1.6"/>
    <path d="M24 17 m-1 0 a1 1 0 1 1 2 0 a3 3 0 1 1 -6 0 a5 5 0 1 1 10 0 a7 7 0 1 1 -14 0" fill="none" stroke="#2a1838" stroke-width="1.4"/>
    <path d="M39 25 L41 13 M43 26 L47 15" stroke="#2a1838" stroke-width="1.6" stroke-linecap="round"/>
    <g class="eye"><circle cx="41" cy="11" r="3.4" fill="#fff" stroke="#2a1838" stroke-width="1.2"/><circle class="pupil" cx="41.8" cy="11.4" r="1.5" fill="#2a1838"/></g>
    <g class="eye"><circle cx="47" cy="13" r="3.4" fill="#fff" stroke="#2a1838" stroke-width="1.2"/><circle class="pupil" cx="47.6" cy="13.4" r="1.5" fill="#2a1838"/></g>
    <path d="M40 29 Q42 31 44 29" fill="none" stroke="#2a1838" stroke-width="1.2" stroke-linecap="round"/></svg></span>`;
  document.addEventListener("pointerdown", (ev) => {
    const sn = ev.target.closest?.(".vft-snail"), bar = sn?.closest(".vft-bar");
    if (!sn || !bar) return;
    ev.preventDefault();
    H.snailDrag = true;
    const r = bar.getBoundingClientRect(), home = parseFloat(bar.style.getPropertyValue("--vp")) || 0;
    sn.classList.remove("back"); sn.classList.add("drag"); sn.style.transition = "none";
    const move = (e2) => { sn.style.left = `${Math.max(0, Math.min(home, ((e2.clientX - r.left) / r.width) * 100))}%`; };
    const up = () => {
      removeEventListener("pointermove", move); removeEventListener("pointerup", up); removeEventListener("pointercancel", up);
      sn.classList.remove("drag"); sn.classList.add("back");
      sn.style.transition = "left 2.4s cubic-bezier(.45,0,.25,1)";
      requestAnimationFrame(() => { sn.style.left = `${home}%`; });
      setTimeout(() => { sn.classList.remove("back"); sn.style.transition = ""; sn.style.left = ""; H.snailDrag = false; }, 2500);
    };
    addEventListener("pointermove", move); addEventListener("pointerup", up); addEventListener("pointercancel", up);
  });
  addEventListener("vf-show", () => { if (H.active && simple() && !isDirty() && q(".sp-ref")) render(); });   // the refresh button's little scene follows the theme
  function setMinimal(on) {
    try { localStorage.setItem(MIN_KEY(), on ? "1" : "0"); } catch {}
    const r = themeRec(); showTheme(r?.theme && r.theme !== "skip" ? r.theme : "calm");
    if (!r?.theme && window.VFStudio?.show) window.VFStudio.show.set(on ? "none" : "full");
    if (H.active) { drawSide(); themeNews(); }
  }
  // A new channel, asked step by step: 1) is it already on YouTube / Facebook (then it is linked and read), 2) set it up
  // yourself or let the AI find an idea (then only the idea finder shows, the form once an idea is taken), 3) what kind
  // of channel (the form then starts from that kind)
  const KINDS = [["facts", "📚", "Kiến thức", ""], ["story", "📖", "Truyện kể", ""], ["news", "📰", "Tin tức", ""], ["book", "📕", "Chuyển thể sách", ""], ["vietsub", "🎞️", "Reup / Sub video", ""]];
  function newWizard(step) {
    q("#vf-new")?.remove();
    const box = document.createElement("div");
    box.id = "vf-new"; box.className = "vf-uipick"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-labelledby", "nw-h");
    const opt = (attr, icon_, title, sub) => `<button type="button" class="nw-opt" ${attr}><span class="nw-ic" aria-hidden="true">${icon_}</span><b>${title}</b>${sub ? `<small>${sub}</small>` : ""}</button>`;
    const body = step === 1 ? `<p class="uip-hi" lang="ja" aria-hidden="true">チャンネル</p><h2 id="nw-h">Kênh đã có trên YouTube hay Facebook chưa?</h2>
        <div class="nw-opts">${opt('data-nw="yt"', `<span style="display:inline-flex;width:34px">${SVC.yt}</span>`, "Có, YouTube", "")}${opt('data-nw="fb"', `<span style="display:inline-flex;width:34px">${SVC.fb}</span>`, "Có, Facebook", "")}${opt('data-nw="none"', "🌱", "Chưa có", "")}</div>`
      : step === 2 ? `<p class="uip-hi" lang="ja" aria-hidden="true">どうする?</p><h2 id="nw-h">Tự thiết lập hay để AI gợi ý?</h2>
        <div class="nw-opts">${opt('data-nw="self"', "✍️", "Tự thiết lập", "")}${opt('data-nw="ai"', "💡", "AI gợi ý", "")}</div>`
      : `<p class="uip-hi" lang="ja" aria-hidden="true">ジャンル</p><h2 id="nw-h">Kênh loại gì?</h2>
        <div class="nw-opts">${KINDS.map(([k, ic, t, sub]) => opt(`data-kind="${k}"`, ic, t, sub)).join("")}</div>`;
    // the theme's character asks the question (none under "Tối giản" or the focus theme)
    let muse = "";
    try { const m = document.documentElement.dataset.show !== "none" && window.VFWaifu?.current?.(); if (m) muse = `<figure class="nw-muse" aria-hidden="true"><img src="${e(window.VFWaifu.srcOf(m))}" alt=""><figcaption>${["", "Kênh của đạo diễn đã có sẵn chưa nè?", "Đạo diễn tự lo hay để em tìm ý tưởng?", "Kênh mình làm thể loại gì đây?"][step]}</figcaption></figure>`; } catch {}
    box.innerHTML = `<div class="uip-in nw-in ${muse ? "has-muse" : ""}">${muse}<div class="nw-main">${body}<div class="nw-foot">${step > 1 ? '<button type="button" class="btn small" data-nw="back">‹ Quay lại</button>' : ""}<a class="btn small" href="${href()}">Huỷ</a></div></div></div>`;
    document.body.append(box);
    addEventListener("hashchange", () => box.remove(), { once: true });   // another page: the questions go with it
    const set = q(".vf-set"), nicheSec = q("#niche")?.closest("section") || q("#niche");
    box.onclick = (ev) => {
      const b = ev.target.closest("[data-nw],[data-kind]"); if (!b) return;
      const w = b.dataset.nw;
      if (w === "back") return newWizard(step - 1);
      if (w === "yt" || w === "fb") { box.remove(); return linkExisting(w === "yt" ? "youtube" : "facebook"); }
      if (w === "none") return newWizard(2);
      if (w === "self") return newWizard(3);
      if (w === "ai") {   // only the idea finder, on top; the form once an idea is taken
        box.remove();
        if (q("#niche") && set) { set.classList.add("vf-ai-only"); const n = q("#niche"); n.hidden = false; set.querySelector(".studio-settings-content, :scope > div:last-child")?.prepend(n); n.scrollIntoView({ block: "start" }); }
        return;
      }
      if (b.dataset.kind) {   // set up by hand: that kind of channel, no idea finder
        box.remove();
        const ct = q("#c-content_type"); if (ct) { ct.value = b.dataset.kind; ct.dispatchEvent(new Event("change", { bubbles: true })); }
        if (q("#niche")) q("#niche").hidden = true;
        set?.classList.remove("vf-ai-only");
        q("#c-name")?.focus();
      }
    };
    box.querySelector("button")?.focus();
  }
  // the themes inside "Góc sáng tạo": the running one with its time left, the sealed one locked with its count-down
  async function themePicker(dialog) {
    if (!dialog || !GC.on) return;
    let box = dialog.querySelector(".vf-themes");
    if (!box) { box = document.createElement("div"); box.className = "vf-themes"; (dialog.querySelector(".studio-themes") || dialog.lastElementChild).after(box); }
    dialog.querySelector(".studio-focus")?.setAttribute("hidden", "");   // "Tối giản" below takes its place
    const r = themeRec(), cur = r?.until > Date.now() ? r.theme : "", seal = null, H_MS = GC.hold * 3600000;   // no theme is ever sealed now
    // when each theme's turn comes: the running one ends at r.until, the others follow it in turn order, the sealed one opens
    const order = []; if (cur) { let id = cur; for (let k = 0; k < GATE_THEMES.length - 1; k++) { id = nextTheme(id, k === 0 ? seal?.theme : ""); if (!order.includes(id) && id !== cur) order.push(id); } }
    const clock = (ms) => { const m = Math.max(0, Math.ceil(ms / 60000)); return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`; };
    // each theme as a picture: the running one lit with the snail on its time, the sealed one chained (the chain runs
    // past the card's edge) with a key to when it opens, the others free to take
    const card = (t) => {
      const sealed = seal?.theme === t.id, on = t.id === cur, now_ = Date.now(), nm = e(t.vn.split(" · ")[0]);
      const left = on ? r.until - now_ : sealed ? seal.open - now_ : 0;
      const art = t.pic && !minimal(), pic = art ? `background-image:url('${e(t.pic)}')` : "background:linear-gradient(135deg,#2a2440,#5b4f7d)";   // no anime under "Tối giản"
      const foot = on ? `<small class="vft-wait">▶ đang dùng</small>`   // the snail lives on the home page's strip only
        : sealed ? `<small class="vft-wait">🔑 mở lại sau <b>${clock(left)}</b></small>` : "";
      if (!themeOk(t.id)) return `<div class="vft sealed" title="Admin tổng chưa cho tài khoản này dùng theme này"><span class="vft-pic" style="background:linear-gradient(135deg,#2a2440,#5b4f7d)"><span lang="ja" class="vft-pic-jp">${t.jp}</span><span class="vft-lock" aria-hidden="true">🔒</span></span><span class="vft-h"><span lang="ja">${t.jp}</span></span><small class="vft-wait">🔒 chưa được mở</small></div>`;
      const tag = on || sealed ? "div" : "button";
      return `<${tag} ${tag === "button" ? `type="button" data-take="${t.id}"` : ""} class="vft ${on ? "on" : ""} ${sealed ? "sealed" : ""}" aria-label="${nm}${on ? `: đang chạy, còn ${clock(left)}` : sealed ? `: đang khoá, mở lại sau ${clock(left)}` : ""}">
        <span class="vft-pic" style="${pic}">${art ? "" : `<span lang="ja" class="vft-pic-jp">${t.jp}</span>`}${sealed ? '<span class="vft-lock" aria-hidden="true">🔑</span>' : ""}</span>
        <span class="vft-h"><span lang="ja">${t.jp}</span></span>${foot}${sealed ? '<span class="vft-chain" aria-hidden="true"></span>' : ""}</${tag}>`;
    };
    box.innerHTML = `<h3 style="margin:18px 0 8px">Theme ảnh <small class="muted" style="font-weight:400">chọn theme nào cũng được, giữ tới khi bạn đổi</small></h3>
      <div class="vft-grid">${GATE_THEMES.map(card).join("")}</div>
      ${themeOk("none") ? `<label class="vft-min"><input type="checkbox" ${minimal() ? "checked" : ""}><span><b>Tối giản</b></span></label>` : ""}`;
    clearInterval(themePicker.t);
    themePicker.t = setInterval(() => { if (!dialog.open || !dialog.isConnected) return clearInterval(themePicker.t); if (H.snailDrag) return; const keep = box.querySelector(".vft-min input")?.checked; themePicker(dialog).then(() => { const x = box.querySelector(".vft-min input"); if (x) x.checked = keep; }); }, 1000);
    box.onclick = (ev) => { const b = ev.target.closest("[data-take]"); if (!b) return; takeTheme(b.dataset.take, seal); themePicker(dialog); };
    box.querySelector(".vft-min input").onchange = (ev) => setMinimal(ev.target.checked);
  }
  document.addEventListener("click", (ev) => { if (ev.target.closest?.("#theme-btn") && H.active) setTimeout(() => themePicker(q("dialog.studio-appearance")), 0); }, true);
  const THEME_CSS = `.vf-themes .vft-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
    .vft{display:grid;gap:6px;padding:8px 8px 10px;border-radius:14px;border:2px solid var(--border);background:var(--surface);color:var(--text);font:inherit;text-align:left}
    .vft-pic{position:relative;display:grid;place-items:center;height:92px;border-radius:10px;background-size:cover;background-position:50% 20%;overflow:hidden}
    .vft-pic-jp{font-size:30px;font-weight:900;color:#fff;opacity:.85}
    .vft{position:relative;overflow:visible}.vft.sealed .vft-pic{filter:grayscale(.85) brightness(.7)}button.vft{cursor:pointer}button.vft:hover{border-color:var(--primary,#ff4fa3)}
    .vft-chain{position:absolute;top:-14px;left:-12px;right:-12px;height:128px;pointer-events:none;z-index:3;border-radius:18px;
      background:repeating-linear-gradient(35deg,transparent 0 22px,rgba(120,118,132,.9) 22px 26px,rgba(210,208,220,.95) 26px 28px,transparent 28px 48px),
        repeating-linear-gradient(-35deg,transparent 0 22px,rgba(120,118,132,.9) 22px 26px,rgba(210,208,220,.95) 26px 28px,transparent 28px 48px);
      -webkit-mask:radial-gradient(closest-side,#000 78%,transparent);mask:radial-gradient(closest-side,#000 78%,transparent);filter:drop-shadow(0 2px 2px rgba(0,0,0,.45))}
    .vft-lock{position:relative;font-size:28px;filter:drop-shadow(0 2px 4px rgba(0,0,0,.6))}
    .vft-wait{display:block;font-size:12px}.vft-wait b{font-variant-numeric:tabular-nums}
    .vft-h{display:flex;align-items:baseline;gap:8px;min-width:0}.vft-h span{font-size:15px;font-weight:900;color:var(--primary,#ff4fa3);white-space:nowrap}.vft-h b{font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .vft small{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
    .vft-bar{position:relative;height:8px;border-radius:999px;background:var(--surface-2,rgba(255,255,255,.08));margin:8px 10px 2px 0}
    .vft-bar i{position:absolute;inset:0 auto 0 0;width:var(--vp);border-radius:inherit;background:linear-gradient(90deg,#7a5cff,var(--primary,#ff4fa3));transition:width 1s linear}
    .vft.sealed .vft-bar i{background:repeating-linear-gradient(45deg,#8a7a9a 0 6px,#5c4f6b 6px 12px)}
    .vft-snail{position:absolute;left:var(--vp);bottom:-4px;line-height:0;transform:translateX(-50%);transition:left 1s linear;cursor:grab;touch-action:none;z-index:2;animation:vft-crawl 1.4s ease-in-out infinite}
    .vft-snail svg{display:block;overflow:visible}.vft-snail .pupil{animation:vft-look 3s ease-in-out infinite}
    .vft-snail.drag{cursor:grabbing;animation:vft-shake .12s linear infinite}.vft-snail.drag .pupil{animation:vft-dizzy .4s linear infinite}
    .vft-snail.drag::after,.vft-snail.back::after{position:absolute;bottom:30px;left:50%;transform:translateX(-50%);white-space:nowrap;padding:3px 8px;border-radius:10px;background:#fff;color:#2a1838;font:700 11px/1.2 system-ui,sans-serif;box-shadow:2px 2px 0 var(--primary,#ff4fa3)}
    .vft-snail.drag::after{content:"Á á á! 💦"}.vft-snail.back::after{content:"😤 bò lại..."}
    @keyframes vft-look{0%,40%{transform:translate(0,0)}50%,70%{transform:translate(-1.2px,.6px)}80%,100%{transform:translate(.8px,-.4px)}}
    @keyframes vft-dizzy{0%{transform:translate(1px,0)}25%{transform:translate(0,1px)}50%{transform:translate(-1px,0)}75%{transform:translate(0,-1px)}}
    @keyframes vft-shake{0%,100%{transform:translateX(-50%) rotate(-6deg)}50%{transform:translateX(-50%) rotate(6deg)}}
    .vft.sealed .vft-snail{animation:none;filter:grayscale(1)}
    @keyframes vft-crawl{0%,100%{transform:translateX(-50%) scale(1,1)}50%{transform:translateX(-47%) scale(1.07,.93)}}
    @media (prefers-reduced-motion:reduce){.vft-snail{animation:none}}.vft.on{border-color:var(--primary,#ff4fa3);box-shadow:0 0 0 3px rgba(255,79,163,.2)}.vft:disabled{cursor:default}.vft:disabled:not(.on){opacity:.55}
    .vft-min{display:flex;gap:10px;align-items:flex-start;margin-top:12px;padding:12px;border-radius:12px;border:1px dashed var(--border)}.vft-min small{display:block;color:var(--muted)}
    [data-theme-line]{font-size:13px;color:var(--muted);padding:8px 12px;border-radius:10px;background:var(--surface-2,rgba(255,255,255,.05));margin-bottom:12px}`;   // the day's card holds for everyone, owner too (the owner may skip the check instead)
  async function gate() {
    if (H.gate || R().test) return; H.gate = true;
    await gateCfg();
    if (!GC.on) { gateLock(false); return; }   // Admin tổng turned the day's question off: the look stays as each person set it
    const held = gateHeld();
    if (held) {   // played today: the look it gave stays
      // a theme taken under a longer hold than today's rule (36 hours, before the turns of 4) runs only that long from now
      if (held.until > Date.now() + GC.hold * 3600000) { held.until = Date.now() + GC.hold * 3600000; try { localStorage.setItem(gateKey(), JSON.stringify(held)); } catch {} }
      if (held.theme !== "skip") showTheme(held.theme);
      gateLock(held.theme !== "skip");
      armTheme(); themeNews();
      return;
    }
    // a theme that ran out in this same sign-in: the next one runs, nobody asked. A new sign-in (or the first visit)
    // chooses its theme on the card screen below, the running one still marked with its time left.
    const last = themeRec();
    if (GC.mode === "pick" && last?.theme && last.theme !== "skip" && (!last.login || !signInAt() || last.login === signInAt()) && rotateTheme()) return;
    // asked at once: the opening screen gives way, and the page behind shows nothing of a look until one is chosen
    document.getElementById("vf-splash")?.remove();
    document.documentElement.classList.remove("vf-sp-hold");
    const was = document.documentElement.dataset.show;
    document.documentElement.dataset.show = "none"; document.documentElement.dataset.focus = "true";
    H.gateAt = Date.now();
    // the way in, set by Admin tổng on the people page: the robot check (a game), or simply picking the look
    const pickOnly = GC.mode !== "game";   // picking is the default; the game only when Admin tổng chose it
    const owner = R().role() === "owner", game = Math.random() < 0.5 ? "flies" : "birds", mode = pickOnly ? "pick" : game, G = GAME[game];
    const d = document.createElement("dialog");
    d.id = "vf-gate"; d.className = "gt"; d.dataset.mode = mode; d.dataset.game = game; d.setAttribute("aria-labelledby", "gt-h");
    const rules = game === "flies"
      ? ["Đập ruồi", `Đập trúng ${G.need} con ruồi trong ${GAME.secs} giây!`, "Ruồi biết né vợt đấy, nhanh tay lên."]
      : ["Bắn chim", `Bắn rơi ${G.need} con chim trong ${GAME.secs} giây!`, `Chỉ có ${G.shots} viên đạn, bắn trượt là mất.`];
    d.innerHTML = `<div class="gt-panel">
      <div class="gt-head"><span class="gt-eyebrow">XÁC THỰC ROBOT · <span lang="ja">ロボット認証</span></span><h2 id="gt-h">Xác thực: ${rules[0]}</h2>
</div>
      <div class="gt-stage"><canvas class="gt-cv" aria-label="${e(rules[2])}"></canvas>
        <div class="gt-cover"><p class="gt-note">Chứng minh bạn không phải robot để vào portal</p><p class="gt-rule">${e(rules[1])}</p><p class="gt-vn">${e(rules[2])}</p>
          <div class="gt-btns"><button type="button" class="btn primary gt-go">Bắt đầu</button><button type="button" class="btn gt-quit">Chịu thua, mở thẻ luôn</button></div></div></div>
      <div class="gt-result" hidden></div></div>`;
    document.body.appendChild(d);
    d.addEventListener("cancel", (ev) => { if (!GC.skip) ev.preventDefault(); else { ev.preventDefault(); done(""); } });   // no theme, no way in: unless Admin tổng allows skipping
    let cur = null;   // the theme of the running day, if one runs
    const done = (id) => {
      document.documentElement.dataset.show = was || "full"; document.documentElement.dataset.focus = String(was === "none");   // the look of before, then the one chosen
      // the same theme again while its day still runs (a new sign-in): its day keeps its end; any other choice starts a new day
      const until = id && GC.keep && cur?.theme === id && cur.until > Date.now() ? cur.until : Date.now() + GC.hold * 3600000;
      try { localStorage.setItem(gateKey(), JSON.stringify({ theme: id || "skip", until, login: signInAt() })); } catch {}
      if (id) { const rec = { theme: id, day: dayOf(), until }; try { localStorage.setItem(gateKey() + "-last", JSON.stringify(rec)); } catch {} R().db("PUT", lastPath(), rec).catch(() => {}); }
      d.close(); d.remove();
      gateLock(!!id);
      if (id) { showTheme(id); armTheme(); themeNews(); }
    };
    d.showModal();
    if (GC.skip) { const b = document.createElement("button"); b.type = "button"; b.className = "btn small gt-skip"; b.textContent = "Bỏ qua"; b.title = "Vào portal không chọn theme (giữ giao diện như cũ)"; b.onclick = () => done(""); d.querySelector(".gt-head").appendChild(b); }
    if (pickOnly) {   // no game: the four looks face up at once
      d.querySelector("#gt-h").textContent = "Chọn theme hôm nay";
      d.querySelector(".gt-eyebrow").textContent = "THEME · テーマ";
      const sealed = await sealedTheme(); cur = sealed?.cur || null;
      result(d, true, done, { lock: sealed?.theme || "", open: sealed?.open || 0 });
      return;
    }
    d.querySelector(".gt-go").focus();
    d.querySelector(".gt-go").addEventListener("click", () => { d.querySelector(".gt-cover").hidden = true; play(d, game, (won) => result(d, won, done)); }, { once: true });
    d.querySelector(".gt-quit").addEventListener("click", () => { d.dataset.mode = "giveup"; result(d, false, done); }, { once: true });   // no game: straight to the draw, as a loss
  }
  // The game itself, on a canvas: the pointer is a fly swatter or a gun sight. cb(won) at the end.
  function play(d, mode, cb) {
    const run_ = (d._play = (d._play || 0) + 1);   // a newer game on this canvas ends the drawing of this one
    const G = GAME[mode], cv = d.querySelector(".gt-cv"), cx = cv.getContext("2d"), dpr = Math.min(2, window.devicePixelRatio || 1);
    const W = cv.clientWidth, Hh = cv.clientHeight; cv.width = W * dpr; cv.height = Hh * dpr; cx.scale(dpr, dpr);
    const rnd = (a, b) => a + Math.random() * (b - a);
    const ptr = { x: W / 2, y: Hh / 2, on: false }, marks = [], pops = [];
    let left = GAME.secs, score = 0, shots = G.shots || 0, slap = 0, flash = 0, startIn = 3, over = false, t0 = 0, nextBird = 0;
    const flies = [], birds = [];
    const newFly = () => ({ x: rnd(40, W - 40), y: rnd(60, Hh - 40), vx: 0, vy: 0, turn: 0, flap: rnd(0, 6) });
    const newBird = () => { const fromLeft = Math.random() < 0.5, sp = rnd(...G.speed); return { x: fromLeft ? -30 : W + 30, y: rnd(60, Hh - 90), base: 0, vx: fromLeft ? sp : -sp, amp: rnd(14, 42), fq: rnd(2.5, 5), t: 0, flap: rnd(0, 6), fall: 0, rot: 0 }; };
    if (mode === "flies") for (let i = 0; i < G.alive; i++) flies.push(newFly());
    const at = (ev) => { const r = cv.getBoundingClientRect(); ptr.x = ev.clientX - r.left; ptr.y = ev.clientY - r.top; ptr.on = true; };
    cv.onpointermove = at;
    cv.onpointerdown = (ev) => {
      at(ev); ev.preventDefault();
      if (startIn > 0 || over) return;
      if (mode === "flies") {
        slap = 0.14;
        const hit = flies.findIndex((f) => Math.hypot(f.x - ptr.x, f.y - ptr.y) < G.hit);
        if (hit >= 0) { const f = flies[hit]; marks.push({ x: f.x, y: f.y, a: 1 }); pops.push({ x: f.x, y: f.y, t: 0, s: "Bốp!" }); flies.splice(hit, 1); score++; setTimeout(() => { if (!over) flies.push(newFly()); }, 260); }
      } else {
        if (shots <= 0) return;
        shots--; flash = 0.12;
        const hit = birds.find((b) => !b.fall && Math.hypot(b.x - ptr.x, b.y - ptr.y) < G.hit);
        if (hit) { hit.fall = 1; score++; pops.push({ x: hit.x, y: hit.y, t: 0, s: "Đoàng!" }); }
      }
    };
    const drawFly = (f, t) => {
      cx.save(); cx.translate(f.x, f.y); cx.rotate(Math.atan2(f.vy, f.vx));
      const w = 0.6 + 0.4 * Math.abs(Math.sin(t * 60 + f.flap));
      cx.fillStyle = "rgba(220,235,255,.65)"; cx.strokeStyle = "#17111f"; cx.lineWidth = 1;
      cx.beginPath(); cx.ellipse(-2, -7 * w, 7, 4, -0.5, 0, 7); cx.fill(); cx.stroke();
      cx.beginPath(); cx.ellipse(-2, 7 * w, 7, 4, 0.5, 0, 7); cx.fill(); cx.stroke();
      cx.fillStyle = "#1f1a24"; cx.beginPath(); cx.ellipse(0, 0, 9, 5.5, 0, 0, 7); cx.fill();
      cx.beginPath(); cx.arc(8, 0, 4, 0, 7); cx.fill();
      cx.fillStyle = "#e11d48"; cx.beginPath(); cx.arc(9.5, -2, 1.6, 0, 7); cx.arc(9.5, 2, 1.6, 0, 7); cx.fill();
      cx.restore();
    };
    const drawBird = (b, t) => {
      cx.save(); cx.translate(b.x, b.y); if (b.vx < 0) cx.scale(-1, 1); cx.rotate(b.rot);
      const w = Math.sin(t * 18 + b.flap);
      cx.lineWidth = 2; cx.strokeStyle = "#17111f";
      cx.fillStyle = b.fall ? "#9ca3af" : "#ff8fc7"; cx.beginPath(); cx.ellipse(0, 0, 17, 13, 0, 0, 7); cx.fill(); cx.stroke();
      cx.fillStyle = "#ffd36e"; cx.beginPath(); cx.moveTo(15, -3); cx.lineTo(25, 1); cx.lineTo(15, 5); cx.closePath(); cx.fill(); cx.stroke();
      cx.fillStyle = "#fff"; cx.beginPath(); cx.arc(8, -4, 4.2, 0, 7); cx.fill(); cx.stroke();
      cx.fillStyle = "#17111f"; cx.beginPath(); if (b.fall) { cx.moveTo(6, -6); cx.lineTo(10, -2); cx.moveTo(10, -6); cx.lineTo(6, -2); cx.stroke(); } else { cx.arc(9, -4, 1.8, 0, 7); cx.fill(); }
      cx.fillStyle = b.fall ? "#6b7280" : "#ff4fa3"; cx.beginPath(); cx.moveTo(-4, -2); cx.lineTo(-16, -2 - 16 * w); cx.lineTo(4, 2); cx.closePath(); cx.fill(); cx.stroke();
      cx.restore();
    };
    const drawCursor = () => {
      if (!ptr.on) return;
      cx.save(); cx.translate(ptr.x, ptr.y);
      if (mode === "flies") {
        const s = slap > 0 ? 0.82 : 1; cx.scale(s, s); cx.rotate(-0.35);
        cx.fillStyle = "#8b5e3c"; cx.fillRect(-3, 18, 6, 46);
        cx.fillStyle = "rgba(255,79,163,.85)"; cx.strokeStyle = "#17111f"; cx.lineWidth = 2.5; cx.beginPath(); cx.roundRect(-22, -22, 44, 42, 8); cx.fill(); cx.stroke();
        cx.strokeStyle = "rgba(23,17,31,.45)"; cx.lineWidth = 1; for (let i = -14; i <= 14; i += 7) { cx.beginPath(); cx.moveTo(i, -20); cx.lineTo(i, 18); cx.moveTo(-20, i); cx.lineTo(20, i); cx.stroke(); }
      } else {
        cx.strokeStyle = "#ff2e88"; cx.lineWidth = 2.5; cx.beginPath(); cx.arc(0, 0, 16, 0, 7); cx.moveTo(-26, 0); cx.lineTo(-8, 0); cx.moveTo(8, 0); cx.lineTo(26, 0); cx.moveTo(0, -26); cx.lineTo(0, -8); cx.moveTo(0, 8); cx.lineTo(0, 26); cx.stroke();
        if (flash > 0) { cx.fillStyle = `rgba(255,240,180,${flash * 6})`; cx.beginPath(); cx.arc(0, 0, 30, 0, 7); cx.fill(); }
      }
      cx.restore();
    };
    const hud = () => {
      cx.save(); cx.font = "900 15px 'Be Vietnam Pro', system-ui, sans-serif"; cx.textBaseline = "top";
      cx.fillStyle = "#ffffffdd"; cx.fillText(`Còn ${Math.max(0, left).toFixed(1)} giây`, 14, 12);
      const label = mode === "flies" ? `Đã đập ${score}/${G.need}` : `Đã bắn rơi ${score}/${G.need} · còn ${shots} viên`;
      cx.textAlign = "right"; cx.fillText(label, W - 14, 12);
      cx.fillStyle = "#ffffff22"; cx.fillRect(14, 34, W - 28, 6); cx.fillStyle = left < 3 ? "#ff5d7a" : "#3ee6ff"; cx.fillRect(14, 34, (W - 28) * Math.max(0, left / GAME.secs), 6);
      cx.restore();
    };
    const end = (won) => { over = true; cv.onpointermove = cv.onpointerdown = null; setTimeout(() => cb(won), 700); };
    let last = performance.now();
    const frame = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now; t0 += dt;
      cx.clearRect(0, 0, W, Hh);
      if (startIn > 0) {
        startIn -= dt;
        cx.save(); cx.fillStyle = "#fff"; cx.font = "italic 900 84px 'Barlow Condensed', system-ui, sans-serif"; cx.textAlign = "center"; cx.textBaseline = "middle";
        cx.strokeStyle = "#17111f"; cx.lineWidth = 8; const txt = startIn > 0.15 ? String(Math.ceil(startIn)) : "Bắt đầu!"; cx.strokeText(txt, W / 2, Hh / 2); cx.fillText(txt, W / 2, Hh / 2); cx.restore();
        drawCursor(); return requestAnimationFrame(frame);
      }
      if (!over) left -= dt;
      slap = Math.max(0, slap - dt); flash = Math.max(0, flash - dt);
      for (const m of marks) { m.a -= dt * 0.6; cx.fillStyle = `rgba(120,20,40,${Math.max(0, m.a) * 0.7})`; cx.beginPath(); cx.arc(m.x, m.y, 9, 0, 7); cx.fill(); }
      if (mode === "flies") {
        for (const f of flies) {
          f.turn -= dt;
          if (f.turn <= 0) { const a = rnd(0, Math.PI * 2), sp = rnd(...G.speed); f.vx = Math.cos(a) * sp; f.vy = Math.sin(a) * sp; f.turn = rnd(...G.turn); }
          const dx = f.x - ptr.x, dy = f.y - ptr.y, dist = Math.hypot(dx, dy);
          if (ptr.on && dist < G.dodge && dist > 0) { const sp = G.speed[1] * G.flee; f.vx = (dx / dist) * sp; f.vy = (dy / dist) * sp; }   // it feels the swatter coming
          f.x += f.vx * dt; f.y += f.vy * dt;
          if (f.x < 16 || f.x > W - 16) { f.vx *= -1; f.x = Math.max(16, Math.min(W - 16, f.x)); }
          if (f.y < 50 || f.y > Hh - 16) { f.vy *= -1; f.y = Math.max(50, Math.min(Hh - 16, f.y)); }
          drawFly(f, t0);
        }
      } else {
        nextBird -= dt;
        if (nextBird <= 0 && !over) { birds.push(newBird()); nextBird = rnd(...G.every); }
        for (let i = birds.length - 1; i >= 0; i--) {
          const b = birds[i];
          if (b.fall) { b.y += 320 * dt * b.fall; b.fall += dt * 3; b.rot += dt * 9; } else { b.t += dt; b.x += b.vx * dt; if (!b.base) b.base = b.y; b.y = b.base + Math.sin(b.t * b.fq) * b.amp; }
          if (b.x < -60 || b.x > W + 60 || b.y > Hh + 60) { birds.splice(i, 1); continue; }
          drawBird(b, t0);
        }
      }
      for (let i = pops.length - 1; i >= 0; i--) {
        const p = pops[i]; p.t += dt; if (p.t > 0.6) { pops.splice(i, 1); continue; }
        cx.save(); cx.globalAlpha = 1 - p.t / 0.6; cx.font = "italic 900 26px 'Barlow Condensed', system-ui, sans-serif"; cx.textAlign = "center"; cx.lineWidth = 5; cx.strokeStyle = "#17111f"; cx.fillStyle = "#ffd36e";
        cx.strokeText(p.s, p.x, p.y - 20 - p.t * 30); cx.fillText(p.s, p.x, p.y - 20 - p.t * 30); cx.restore();
      }
      drawCursor(); hud();
      if (!over) {
        if (score >= G.need) end(true);
        else if (left <= 0 || (mode === "birds" && shots <= 0 && !birds.some((b) => b.fall && b.y < Hh))) end(false);
      }
      if (d.open && d._play === run_) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }
  // Won: the four looks face up, pick one. Lost: face down, the cards are dealt and one turns over by lot.
  function result(d, won, done, opt = {}) {
    const beat = won, played = d.dataset.mode !== "pick" && !opt.note;
    won = true;   // the theme is chosen by its person either way; the game only adds a little celebration
    if (played) opt = { ...opt, note: beat ? "Thắng rồi! Chọn theme bạn thích cho hôm nay." : "Chưa qua lần này, không sao: vẫn chọn theme bạn thích nhé." };
    const box = d.querySelector(".gt-result"), stage = d.querySelector(".gt-stage"), pick = true;
    stage.hidden = true; box.hidden = false;
    const lock = "", opensAt = 0;
    const left = () => { const ms = Math.max(0, opensAt - Date.now()), h = Math.floor(ms / 3600000), m = Math.floor((ms % 3600000) / 60000), sec = Math.floor((ms % 60000) / 1000); return `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`; };
    const seal = `<span class="gt-seal" aria-hidden="true"><svg viewBox="0 0 64 64" class="gt-key"><circle cx="20" cy="22" r="12" fill="none" stroke="currentColor" stroke-width="6"/><circle cx="20" cy="22" r="4" fill="currentColor"/><path d="M29 30 L52 53 M44 45 L50 39 M49 50 L55 44" stroke="currentColor" stroke-width="6" stroke-linecap="round"/><path d="M8 6 l3 6 6 3 -6 3 -3 6 -3 -6 -6 -3 6 -3z M54 10 l2 4 4 2 -4 2 -2 4 -2 -4 -4 -2 4 -2z" fill="#fff"/></svg><b lang="ja">封印中</b><span>Hồi chiêu · mở sau <i data-cd>${left()}</i></span>${GC.unlock ? "<small>hoặc bấm để chơi, mở ngay</small>" : ""}</span>`;
    const card = (t, i) => `<button type="button" class="gt-card t-${t.id} ${t.id === lock ? "gt-locked" : ""}" data-i="${i}" ${won && !(t.id === lock && !GC.unlock) && themeOk(t.id) ? "" : `disabled title="Admin tổng chưa cho tài khoản này dùng theme này"`} ${t.id === lock ? `title="Theme này vừa hết hạn: hồi ${GC.cool} giờ${GC.unlock ? ", hoặc chơi qua trò chơi để mở ngay" : ""}"` : ""}>${t.id === lock ? seal : ""}
      <span class="gt-face">${t.pic ? `<img src="${e(t.pic)}" alt="" decoding="async">` : '<span class="gt-enso" aria-hidden="true" lang="ja">集</span>'}<b lang="ja">${t.jp}</b><small lang="ja">${t.sub}</small><i>${e(t.vn)}</i></span>
      <span class="gt-back" aria-hidden="true"><b lang="ja">運</b></span></button>`;
    box.innerHTML = `<p class="gt-say ${won ? "win" : "lose"}">${pick ? (opt.note || (lock ? `Hôm nay bạn muốn portal trông thế nào? Theme <b lang="ja">${GATE_THEMES.find((x) => x.id === lock)?.jp || ""}</b> vừa hết hạn nên đang <b>hồi chiêu ${GC.cool} giờ</b> (mở lúc ${new Date(opensAt).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}).${GC.unlock ? " Muốn dùng ngay thì phải qua trò chơi." : " Chọn theme khác trong lúc chờ."}` : "Hôm nay bạn muốn portal trông thế nào?")) : won ? "Xác thực thành công! Chọn theme bạn thích" : "Xác thực thất bại… theme do may rủi chọn!"}</p>
      <div class="gt-cards ${won ? "" : "down"}">${GATE_THEMES.map(card).join("")}</div><div class="gt-end"></div>`;
    const cards = [...box.querySelectorAll(".gt-card")];
    // the cool-down counts down on the card; at zero the seal comes off
    if (lock && opensAt) {
      clearInterval(d._cd);
      d._cd = setInterval(() => {
        if (!d.isConnected || !box.querySelector("[data-cd]")) return clearInterval(d._cd);
        if (Date.now() >= opensAt) { clearInterval(d._cd); return result(d, true, done, { note: "Theme đã hết hồi chiêu: chọn lại được rồi." }); }
        box.querySelectorAll("[data-cd]").forEach((x) => (x.textContent = left()));
      }, 1000);
    }
    // the sealed theme: the same game as the robot check; passed, it is taken; not passed, another theme or another go
    const unlock = (i) => {
      const t = GATE_THEMES[i], cover = d.querySelector(".gt-cover");
      box.hidden = true; stage.hidden = false; cover.hidden = false;
      cover.querySelector(".gt-note").innerHTML = `Theme <b lang="ja">${t.jp}</b> đang hồi chiêu (còn ${left()}). Qua trò chơi để mở ngay.`;
      const go = cover.querySelector(".gt-go"), quit = cover.querySelector(".gt-quit");
      quit.textContent = "Thôi, chọn theme khác";
      go.onclick = () => { cover.hidden = true; play(d, d.dataset.game || "flies", (ok) => {
        if (ok) return result(d, true, done, { pre: i, unlocked: t.id, note: `Qua rồi! Theme <b lang="ja">${t.jp}</b> dùng tiếp hôm nay.` });
        R().db("POST", `vfgate/${encodeURIComponent(R().uid())}/${encodeURIComponent(boss() ? "owner" : myKey())}`, { won: false, mode: d.dataset.game || "", theme: t.id, at: now() }).catch(() => {});
        result(d, true, done, { lock: t.id, open: opensAt, note: `Chưa qua… Chọn một theme khác, hoặc bấm lại <b lang="ja">${t.jp}</b> để chơi lần nữa.` });
      }); };
      quit.onclick = () => result(d, true, done, { lock: t.id, open: opensAt });
      go.focus();
    };
    const settle = (i, how = "") => {
      const t = GATE_THEMES[i];
      R().db("POST", `vfgate/${encodeURIComponent(R().uid())}/${encodeURIComponent(boss() ? "owner" : myKey())}`, { won: beat, mode: how || d.dataset.mode || "", theme: t.id, char: String(window.VFWaifu?.current?.()?.id || "").slice(0, 60), at: now() }).catch(() => {});   // the owner reads these on the admins page
      cards.forEach((c, k) => c.classList.toggle("picked", k === i));
      box.querySelector(".gt-end").innerHTML = `<p class="gt-today">Theme hôm nay: <b lang="ja">${t.jp}</b> · ${e(t.vn)}</p><button type="button" class="btn primary gt-enter">Vào portal</button>`;
      const go = box.querySelector(".gt-enter"); go.focus(); go.onclick = () => done(t.id);
    };
    if (won) {
      cards.forEach((c, i) => { c.onclick = () => {
        if (GATE_THEMES[i].id === lock) return GC.unlock ? unlock(i) : undefined;   // the sealed theme: the game first (or not at all, when Admin tổng turned that off)
        cards.forEach((x) => (x.disabled = true)); settle(i, opt.unlocked === GATE_THEMES[i].id ? "unlock" : "");
      }; });
      if (opt.pre != null) { cards.forEach((x) => (x.disabled = true)); settle(opt.pre, "unlock"); }
      else { const was = themeRec()?.theme, pref = was && was !== "skip" && themeOk(was) ? was : themeOk("calm") ? "calm" : allowedThemes()[0], i = Math.max(0, GATE_THEMES.findIndex((t) => t.id === pref)); cards[i]?.focus(); cards[i]?.classList.add("gt-last"); }
      if (played && beat) setTimeout(() => { try { confetti(box.querySelector(".gt-say")); } catch {} }, 250);
      return;
    }
    // lost: the cards lie face down and the player opens one ("Mở thẻ", or a card itself); a light runs over them, slowing down,
    // and stops on the card drawn by the odds (GATE_ODDS); that one turns over
    const end = box.querySelector(".gt-end");
    end.innerHTML = '<button type="button" class="btn primary gt-open">Mở thẻ theme</button>';
    const open = () => {
      if (end.dataset.busy) return; end.dataset.busy = "1"; end.innerHTML = "";
      cards.forEach((c) => (c.disabled = true));
      const pick = gateDraw();
      let k = 0, wait = 70; const steps = 14;
      const tick = () => {
        cards.forEach((c, i) => c.classList.toggle("lit", i === k % cards.length));
        if (k >= steps && k % cards.length === pick) { setTimeout(() => { cards[pick].classList.add("open"); settle(pick); }, 350); return; }
        k++; wait *= 1.13; setTimeout(tick, wait);
      };
      tick();
    };
    end.querySelector(".gt-open").onclick = open;
    end.querySelector(".gt-open").focus();
    cards.forEach((c) => { c.disabled = false; c.onclick = open; });
  }

  // ---------------------------------------------------------------- push: the news on this device even with the portal closed
  // Standard Web Push: the service worker (/sw.js) shows what the server sends (functions/push.js). This device's
  // subscription is kept at vfsub/<owner uid>/<"owner" | my email key>/<hash of its address>, written by its own user.
  const P = { install: null, busy: false };
  const PKEY = () => `vf-push-${R().uid()}-${pushWho()}`;  // when this device's subscription was last saved for this account
  const pushWho = () => (boss() ? "owner" : myKey());
  // a page opened from a file, a blob: address or plain http has no service worker: say "not supported" and stay quiet
  const pushCan = () => { try { return !R().test && window.isSecureContext && /^https?:$/.test(location.protocol) && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window; } catch { return false; } };
  const isIOS = () => /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const isApp = () => navigator.standalone === true || !!window.matchMedia?.("(display-mode: standalone)").matches;
  const pushFlag = () => { try { return +localStorage.getItem(PKEY()) || 0; } catch { return 0; } };
  const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const b64uBytes = (s) => Uint8Array.from(atob(String(s).replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  async function pushPath(endpoint) {
    const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(endpoint));
    const hash = [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
    return `vfsub/${encodeURIComponent(R().uid())}/${encodeURIComponent(pushWho())}/${hash}`;
  }
  async function pushSub() {  // this browser's subscription, if it has one
    if (!pushCan()) return null;
    try { const reg = await navigator.serviceWorker.getRegistration("/"); return (reg && (await reg.pushManager.getSubscription())) || null; } catch { return null; }
  }
  async function pushSave(sub) {
    const k = sub.toJSON().keys || {};
    await R().db("PUT", await pushPath(sub.endpoint), { endpoint: sub.endpoint, p256dh: k.p256dh, auth: k.auth, at: now(), ua: navigator.userAgent.slice(0, 160) });
    try { localStorage.setItem(PKEY(), String(now())); } catch {}
  }
  async function pushSubscribe() {  // permission is already given
    const reg = await navigator.serviceWorker.register("/sw.js");
    await navigator.serviceWorker.ready;
    const { key } = await R().fn("pushKey");
    let sub = await reg.pushManager.getSubscription();
    // a subscription made for another server key (an older set-up) cannot be used: make a new one
    if (sub && (!sub.options?.applicationServerKey || b64u(sub.options.applicationServerKey) !== key)) { await sub.unsubscribe().catch(() => {}); sub = null; }
    sub = sub || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64uBytes(key) }));
    await pushSave(sub);
  }
  async function pushOn() {
    if (!pushCan()) throw new Error("Trình duyệt này chưa hỗ trợ thông báo đẩy.");
    const perm = await Notification.requestPermission();  // asked first, straight from the click: a browser refuses to ask later
    if (perm !== "granted") throw new Error(perm === "denied" ? "Trình duyệt đang chặn thông báo của trang này. Cho phép lại trong cài đặt trang rồi bật lần nữa." : "Bạn chưa cho phép thông báo.");
    await pushSubscribe();
  }
  async function pushOff() {
    const sub = await pushSub();
    try { localStorage.removeItem(PKEY()); } catch {}
    if (!sub) return;
    await R().db("DELETE", await pushPath(sub.endpoint)).catch(() => {});
    await sub.unsubscribe().catch(() => {});
  }
  // Each time the portal opens on a device where push is on: keep the worker and the saved subscription fresh
  // (a browser may replace a subscription by itself; the server drops one it is told is gone).
  async function pushKeep() {
    if (!pushCan() || !pushFlag() || Notification.permission !== "granted") return;
    try {
      const sub = await pushSub();
      if (!sub) await pushSubscribe();
      else { navigator.serviceWorker.register("/sw.js").catch(() => {}); if (now() - pushFlag() > 86400000) await pushSave(sub); }
    } catch {}
  }
  async function pushState() {
    if (!pushCan()) return isIOS() && !isApp() ? "ios" : "none";
    if (Notification.permission === "denied") return "blocked";
    return (await pushSub()) && pushFlag() ? "on" : "off";
  }
  // where the push box sits in the bell panel: on top, as a question, while this device could get the news but does not yet
  const pushBoxCss = (top) => (top ? "border-bottom:1px solid var(--border);margin-bottom:6px;padding:6px 6px 10px" : "border-top:1px solid var(--border);margin-top:6px;padding:10px 6px 6px");
  const pushTop = () => { try { return pushCan() ? Notification.permission !== "granted" || !pushFlag() : isIOS() && !isApp(); } catch { return false; } };  // the guess before pushState answers
  async function drawPush() {
    if (!q("#bn-push")) return;
    const st = await pushState(), box = q("#bn-push");
    if (!box) return;
    const top = st !== "on" && st !== "none", panel = box.parentNode;
    box.style.cssText = pushBoxCss(top);
    const head = panel.querySelector(".bn-head");   // asked right under the panel's header, else at its foot
    if (top) { if (box.previousElementSibling !== head) (head ? head.after(box) : panel.prepend(box)); } else if (panel.lastElementChild !== box) panel.append(box);
    const line = {
      on: "<b>Thông báo đẩy đang bật</b> trên máy này.",
      off: "<b>Nhận thông báo trên máy này</b>, kể cả khi đã đóng portal.",
      blocked: "Thông báo đang <b>bị chặn trong trình duyệt</b>. Mở cài đặt của trang (biểu tượng cạnh ô địa chỉ) → Thông báo → Cho phép, rồi tải lại trang.",
      ios: "Trên iPhone / iPad, thông báo đẩy chỉ chạy sau khi bấm <b>Chia sẻ → Thêm vào Màn hình chính</b> và mở Video Factory từ biểu tượng đó.",
      none: "Trình duyệt này <b>chưa hỗ trợ</b> thông báo đẩy.",
    }[st];
    const dis = P.busy ? " disabled" : "";
    const btns = (st === "on" ? `<button class="btn small" id="bn-push-test"${dis}>Gửi thử</button><button class="btn small" id="bn-push-off"${dis}>Tắt trên máy này</button>` : st === "off" ? `<button class="btn small primary" id="bn-push-on"${dis}>Bật thông báo</button>` : "")
      + (st === "blocked" || st === "ios" ? '<button class="btn small primary" id="bn-push-how">Xem cách bật trên máy này</button>' : "")
      + (P.install && !isApp() && !simple() ? '<button class="btn small" id="bn-install">Cài làm ứng dụng</button>' : "");
    // the simple pages say nothing about a browser that cannot be helped
    if (simple() && st === "none") { box.remove(); return; }
    box.innerHTML = `<div class="muted" style="font-size:13px;font-weight:400">${line}</div>${btns ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">${btns}</div>` : ""}`;
  }
  function pushClick(id) {
    if (id === "bn-push-how") return void pushAsk(true);
    if (id === "bn-install" && P.install) { const ev = P.install; P.install = null; Promise.resolve(ev.prompt()).catch(() => {}).finally(drawPush); return; }
    const act = { "bn-push-on": [pushOn, "Đã bật thông báo đẩy trên máy này. Bấm “Gửi thử” để xem nó tới thế nào."], "bn-push-off": [pushOff, "Đã tắt thông báo đẩy trên máy này."], "bn-push-test": [() => R().fn("pushTest"), "Đã gửi. Thông báo sẽ hiện trong vài giây."] }[id];
    if (!act || P.busy) return;
    P.busy = true;
    const done = act[0]();  // started inside the click itself, so the browser lets it ask for permission
    drawPush();
    done.then(() => say(act[1]), (err) => say(err?.message || "Chưa làm được. Thử lại sau ít phút.", true)).finally(() => { P.busy = false; drawPush(); });
  }
  window.addEventListener("beforeinstallprompt", (ev) => { ev.preventDefault(); P.install = ev; drawPush(); });  // the browser offers to install the portal as an app
  window.addEventListener("appinstalled", () => { P.install = null; drawPush(); });
  // Arriving on a device that does not get the news yet: the portal asks, once, and shows the way for that very device
  // (a phone that must install first, a browser that blocked it, a plain "allow"). The browser's own question comes only
  // after "Bật thông báo" is pressed. "Để sau" asks again in three days; "Đừng hỏi lại" never, on this device.
  const ASK = () => `vf-push-ask-${R().uid()}-${pushWho()}`;
  const device = () => {
    const ua = navigator.userAgent, ios = isIOS(), android = /Android/.test(ua);
    const inApp = /FBAN|FBAV|Instagram|Zalo|Line\/|MicroMessenger|; wv\)/.test(ua);  // a page opened inside another app's own browser
    const br = /Edg\//.test(ua) ? "Edge" : /OPR\//.test(ua) ? "Opera" : /Firefox|FxiOS/.test(ua) ? "Firefox" : /CriOS|Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "trình duyệt";
    return { ios, android, inApp, br, mac: /Macintosh/.test(ua) && !ios, app: isApp(), iosSafari: ios && !/CriOS|FxiOS|EdgiOS/.test(ua) };
  };
  const steps = (...l) => `<ol style="margin:10px 0 0;padding-left:22px;line-height:1.7">${l.map((x) => `<li>${x}</li>`).join("")}</ol>`;
  function pushGuide(st) {  // [what to read, the label of the main button or "" when there is nothing to press here]
    const d = device();
    if (st === "off") return [d.android ? `Trên điện thoại Android này: bấm <b>Bật thông báo</b>, rồi chọn <b>Cho phép</b> khi ${e(d.br)} hỏi. Không cần cài gì thêm.`
      : d.ios ? "Bấm <b>Bật thông báo</b>, rồi chọn <b>Cho phép</b> khi iPhone hỏi."
      : `Bấm <b>Bật thông báo</b>, rồi chọn <b>Cho phép</b> trong ô ${e(d.br)} hiện ra gần thanh địa chỉ. Máy tính nhận tin khi ${e(d.br)} còn chạy, kể cả khi đã đóng tab này.`, "Bật thông báo"];
    if (st === "ios") return [(d.iosSafari ? "iPhone và iPad chỉ nhận thông báo từ ứng dụng nằm trên Màn hình chính. Làm một lần:" + steps("Bấm nút <b>Chia sẻ</b> (ô vuông có mũi tên lên) trên thanh công cụ của Safari.", "Kéo xuống, chọn <b>Thêm vào Màn hình chính</b>, rồi bấm <b>Thêm</b>.", "Mở <b>Video Factory</b> từ biểu tượng vừa có: portal sẽ hỏi bật thông báo ngay.")
      : "iPhone và iPad chỉ nhận thông báo từ ứng dụng nằm trên Màn hình chính, và việc đó làm từ Safari:" + steps("Mở trang này bằng <b>Safari</b> (chép địa chỉ rồi dán vào Safari).", "Bấm nút <b>Chia sẻ</b> → <b>Thêm vào Màn hình chính</b>.", "Mở <b>Video Factory</b> từ biểu tượng vừa có rồi bật thông báo.")) + '<div class="muted" style="margin-top:8px">Cần iOS 16.4 trở lên.</div>', ""];
    if (st === "blocked") return ["Thông báo của trang này đang bị <b>chặn</b> trên thiết bị này. Mở lại như sau:" + (d.ios ? steps("Mở <b>Cài đặt</b> của iPhone → <b>Thông báo</b>.", "Chọn <b>Video Factory</b> → bật <b>Cho phép thông báo</b>.", "Quay lại đây và bấm <b>Thử lại</b>.")
      : d.android ? steps(`Bấm biểu tượng <b>ổ khoá</b> (hoặc nút tuỳ chỉnh) bên trái thanh địa chỉ của ${e(d.br)}.`, "Chọn <b>Quyền</b> → <b>Thông báo</b> → <b>Cho phép</b>.", "Bấm <b>Thử lại</b> bên dưới.")
      : d.br === "Safari" ? steps("Mở menu <b>Safari</b> → <b>Cài đặt</b> → <b>Trang web</b> → <b>Thông báo</b>.", "Tìm trang này trong danh sách và đổi thành <b>Cho phép</b>.", "Bấm <b>Thử lại</b> bên dưới.")
      : d.br === "Firefox" ? steps("Bấm biểu tượng <b>ổ khoá</b> bên trái thanh địa chỉ.", "Ở dòng <b>Gửi thông báo</b>, bấm dấu <b>✕</b> cạnh chữ “Đã chặn”.", "Bấm <b>Thử lại</b> bên dưới rồi chọn Cho phép.")
      : steps(`Bấm biểu tượng <b>ổ khoá</b> (hoặc nút tuỳ chỉnh) bên trái thanh địa chỉ của ${e(d.br)}.`, "Ở dòng <b>Thông báo</b>, chọn <b>Cho phép</b>.", "Bấm <b>Thử lại</b> bên dưới.")), "Thử lại"];
    if (d.inApp) return ["Bạn đang mở portal bên trong một ứng dụng khác (Zalo, Facebook…), nơi không nhận được thông báo." + steps("Bấm nút <b>⋯</b> hoặc <b>⋮</b> ở góc màn hình.", `Chọn <b>Mở bằng trình duyệt</b> (${d.ios ? "Safari" : "Chrome"}).`, "Portal sẽ hỏi bật thông báo ở đó."), ""];
    return ["", ""];  // a browser with no push at all: nothing useful to say on arrival (the bell still says so)
  }
  async function pushAsk(force) {
    if (!H.active || q("#vf-push-ask")) return;
    let snooze = 0; try { snooze = +localStorage.getItem(ASK()) || 0; } catch {}
    if (!force && (snooze === -1 || now() < snooze)) return;
    const st = await pushState();
    if (st === "on") return;
    const [html, label] = pushGuide(st);
    if (!html) return;
    // not on top of another question, the opening screen or a form being filled in: a little later instead
    if (!force && (document.querySelector("dialog:modal, #vf-splash, .op, .fxl, #vf-pick") || isDirty())) return void setTimeout(pushAsk, 20000);
    const d = document.createElement("dialog");
    d.id = "vf-push-ask"; d.className = "vf-dlg"; d.setAttribute("aria-labelledby", "vf-push-h");
    d.style.cssText = "border:0;padding:0;background:transparent;color:inherit;width:min(520px,calc(100vw - 32px));max-width:none";
    d.innerHTML = `<div class="card" style="margin:0"><h2 id="vf-push-h" style="margin:0 0 6px">🔔 Nhận thông báo trên ${device().ios ? "iPhone / iPad" : device().android ? "điện thoại" : "máy"} này?</h2>
      <div class="muted" style="margin-bottom:10px">Video chờ bạn duyệt, video đã đăng, video lỗi, máy mất kết nối: báo ngay, kể cả khi đã đóng portal.</div>
      <div id="vf-push-body" style="font-size:15px;line-height:1.55">${html}</div><div id="vf-push-msg" class="err" role="status" style="margin-top:8px"></div>
      <div class="vf-dlg-act" style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;margin-top:14px"><button type="button" class="btn small" data-never>Đừng hỏi lại</button><button type="button" class="btn" data-later>Để sau</button>${label ? `<button type="button" class="btn primary" data-go>${e(label)}</button>` : ""}</div></div>`;
    document.body.appendChild(d);
    const keep = (v) => { try { localStorage.setItem(ASK(), v); } catch {} };
    d.addEventListener("close", () => d.remove());
    d.addEventListener("cancel", () => keep(now() + 3 * 86400000));  // Esc: the same as "Để sau"
    d.onclick = async (ev) => {
      if (ev.target.closest("[data-never]")) { keep(-1); d.close(); return say("Được. Khi nào cần, bật thông báo trong bảng chuông ở góc trên."); }
      if (ev.target.closest("[data-later]")) { keep(now() + 3 * 86400000); return d.close(); }
      const go = ev.target.closest("[data-go]"); if (!go || P.busy) return;
      if (Notification.permission === "denied") {  // "Thử lại" after the reader says the block was lifted
        const again = await pushState();
        if (again === "blocked") { d.querySelector("#vf-push-msg").textContent = "Trình duyệt vẫn đang chặn thông báo của trang này. Làm theo các bước trên rồi bấm Thử lại (có khi phải tải lại trang)."; return; }
      }
      P.busy = true; go.disabled = true; go.setAttribute("aria-busy", "true");
      try {
        await pushOn();  // started inside the click, so the browser lets it ask
        d.close(); say("Đã bật thông báo trên máy này. Một thông báo thử đang được gửi tới.");
        R().fn("pushTest").catch(() => {});
      } catch (err) {
        const after = await pushState().catch(() => "off"), [h2, l2] = pushGuide(after);
        if (after === "blocked" && h2) { d.querySelector("#vf-push-body").innerHTML = h2; go.textContent = l2; d.querySelector("#vf-push-msg").textContent = ""; }
        else d.querySelector("#vf-push-msg").textContent = err?.message || "Chưa bật được. Thử lại sau ít phút.";
      } finally { P.busy = false; go.disabled = false; go.removeAttribute("aria-busy"); drawPush(); }
    };
    d.showModal();
    (d.querySelector("[data-go]") || d.querySelector("[data-later]")).focus();
  }
  // A notification was clicked (sw.js): go to the page it speaks of. From a machine's own screens that means back to the admin pages.
  const pushGo = (url) => { if (H.active) { location.hash = url; return; } try { localStorage.setItem("vf-mode", "hub"); } catch {} location.hash = url; location.reload(); };
  try {
    if (/^https?:$/.test(location.protocol) && navigator.serviceWorker) navigator.serviceWorker.addEventListener("message", (ev) => { const m = ev.data || {}; if (m.t === "vf-go" && typeof m.url === "string" && m.url.startsWith("#/hub")) pushGo(m.url); });
    // opened by a click on a notification while no portal window was open (/?push=1#/hub/…): land on the admin pages
    if (new URLSearchParams(location.search).has("push") && location.hash.startsWith("#/hub")) { localStorage.setItem("vf-mode", "hub"); history.replaceState(null, "", location.pathname + location.hash); }
  } catch {}
  const seenStatus = {};
  let jobsBaseline = false;
  function watchJobs() {  // a video that finished, waits for the owner, or failed
    // videos already on air when the page opens are remembered, so only one that goes live from now on is celebrated
    if (!jobsBaseline) window.VFVoice?.markAired?.(Object.entries(H.jobs).filter(([, j]) => j?.status === "published").map(([id]) => id));
    for (const [id, j] of Object.entries(H.jobs)) {
      if (!mine(H.channels[j?.channel])) continue;
      const prev = seenStatus[id];
      seenStatus[id] = j.status;
      if (!jobsBaseline || prev === j.status || !j.status) continue;
      // old news is not news: a video that changed long ago (copied again after a machine restarted) says nothing
      if (now() - (j.updated || 0) > 30 * 60000) continue;
      const ch = H.channels[j.channel]?.name || "", name = jobName(j), link = isReview(j) ? withFilter(href("queue"), "review") : j.status === "error" ? withFilter(href("queue"), "bad") : href("c", j.channel, "videos"), d = { t: name, c: ch };
      if (isReview(j)) notify(`r:${id}:${j.status}`, `Chờ bạn duyệt: ${name} · ${ch}`, "review", link, voice(j.status === "script_review" ? "scriptReview" : j.status === "refs" ? "refs" : "review", d, id));
      else if (["published", "scheduled", "done"].includes(j.status)) {
        notify(`d:${id}:${j.status}`, `${j.status === "scheduled" ? "Đã hẹn giờ đăng" : j.status === "done" ? "Xong" : "Đã đăng"}: ${name} · ${ch}`, "done", link, voice(j.status, d, id));
        if (j.status === "published") window.VFVoice?.celebrate?.(id, name);  // 放送開始！ once ever for this video
      }
      else if (j.status === "error") notify(`e:${id}:${j.updated}`, `Video lỗi: ${name} · ${ch} — ${(j.error || "").slice(0, 120)}`, "error", link, voice("failed", d, id), (j.error || "").slice(0, 160));
    }
    jobsBaseline = true;
  }
  const wasLive = {};
  document.addEventListener("visibilitychange", () => { if (!document.hidden) H.wakeAt = now(); });
  function watchMachines() {  // off, out of AI / credit / refused, hot, short of disk or memory
    for (const id of machines()) {
      const w = H.workers[id] || {}, i = w.info || {}, m = i.m || {}, on = live(id), n = wname(id), link = href("m", id);
      // a machine restarting into a new build (its last heartbeat said "updating") is not said to be gone, nor back
      const updating = !!(i.update && i.update.step && !i.update.error) && now() - (i.at || 0) < 20 * 60000;
      // said only when it is really gone: silent 10 minutes, and this page awake for 2 minutes (a page that slept or was
      // hidden reads old heartbeats first); "back" only for a machine that was said to be gone
      H.saidOff ||= {};
      const awake = now() - Math.max(H.wakeAt || 0, PAGE_AT) > 120000, gone = !on && now() - (i.at || 0) > 600000;
      if (gone && awake && !updating && !H.saidOff[id]) { H.saidOff[id] = true; notify(`off:${id}:${i.at}`, `Máy ${n} mất kết nối (tắt hoặc mất mạng)`, "off", link, voice("machineOff", { m: n }, id + i.at)); }
      if (on && i.update?.step) H.wasUpdating = { ...(H.wasUpdating || {}), [id]: now() };
      const back = on && H.saidOff[id]; if (on) H.saidOff[id] = false;
      if (back && !(now() - (H.wasUpdating?.[id] || 0) < 20 * 60000)) notify(`on:${id}:${Math.floor(now() / 60000)}`, `Máy ${n} đã kết nối lại`, "done", link, voice("machineBack", { m: n }, id));
      wasLive[id] = on;
      if (!on) continue;
      if (i.alert) notify(`p:${id}:${i.alert.slice(0, 80)}`, `Máy ${n} tạm dừng: ${i.alert}`, "warn", link, voice("machinePaused", { m: n }, id), i.alert);
      if (i.round_error && /Key|Đăng nhập/.test(i.round_error)) notify(`k:${id}:${i.round_error.slice(0, 60)}`, `Máy ${n} không lấy được key / đăng nhập từ server: ${i.round_error}`, "warn", link);
      const hour = Math.floor(now() / 3600000);
      for (const g of m.gpus || []) if (g.temp >= 85) notify(`h:${id}:${hour}`, `Máy ${n} nóng: GPU ${g.temp}°C`, "hot", link, voice("machineHot", { m: n, n: g.temp }, id + hour));
      if (m.disk_free_gb != null && m.disk_free_gb < 20) notify(`dk:${id}:${Math.floor(hour / 24)}`, `Máy ${n} sắp đầy ổ đĩa: còn ${m.disk_free_gb} GB`, "warn", link, voice("diskLow", { m: n, n: m.disk_free_gb }, id));
      if (m.ram_total_gb && m.ram_used_gb / m.ram_total_gb > 0.95) notify(`ram:${id}:${hour}`, `Máy ${n} gần hết RAM: ${m.ram_used_gb}/${m.ram_total_gb} GB`, "hot", link, voice("ramHigh", { m: n, n: `${m.ram_used_gb}/${m.ram_total_gb}` }, id));
    }
  }

  // ---------------------------------------------------------------- warnings the owner posts (hub/notices)
  // {title, body, kind: "warn", channels: {key: true} (none = every manager), link, at, until}: e.g. "Claude must be
  // signed in again on the machines". A red bar on every admin page until the reader taps "Đã hiểu" (remembered on this
  // device), one line in the bell, and pushed to their phones by the server (pushOnNotice in functions/push.js).
  const OKKEY = () => `vf-notice-ok-${R().uid()}-${myKey() || "owner"}`;
  const noticeFor = (n) => boss() || !n.channels || Object.keys(n.channels).some((k) => H.channels?.[k]?.managers?.[myKey()]);
  async function loadNotices() {
    const all = (await R().rest("GET", "hub/notices").catch(() => null)) || {};
    const t = now(), live = {};
    for (const [id, n] of Object.entries(all)) {
      if (!n || typeof n !== "object" || !n.title) continue;
      const gone = (n.until || (n.at || 0) + 14 * 86400000) < t;
      if (gone) { if (boss()) R().rest("DELETE", `hub/notices/${encodeURIComponent(id)}`).catch(() => {}); continue; }  // old ones leave by themselves
      if (noticeFor(n)) live[id] = n;
    }
    H.notices = live;
    for (const [id, n] of Object.entries(live)) notify(`n:${id}`, `${n.title}${n.body ? " — " + n.body : ""}`, n.kind === "info" ? "done" : "warn", n.link || "", "", n.body || "");
    drawNotices();
  }
  function drawNotices() {
    let ok = {}; try { ok = JSON.parse(localStorage.getItem(OKKEY()) || "{}"); } catch {}
    const show = Object.entries(H.notices || {}).filter(([id]) => !ok[id]).sort((a, b) => (b[1].at || 0) - (a[1].at || 0));
    let bar = q("#vf-notice");
    if (!show.length || !H.active) { bar?.remove(); return; }
    if (!bar) {
      bar = document.createElement("div"); bar.id = "vf-notice"; bar.setAttribute("role", "alert");
      bar.style.cssText = "position:sticky;top:0;z-index:9990;background:#b91c1c;color:#fff;padding:10px 14px;margin:0 0 8px;border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,.25);font-size:14px;line-height:1.45";
      const v = q("#view"); if (v?.parentElement) v.parentElement.insertBefore(bar, v); else document.body.prepend(bar);  // above the page, under its header
      bar.addEventListener("click", (ev) => {
        const b = ev.target.closest("[data-notice-ok],[data-notice-del]"); if (!b) return;
        const id = b.dataset.noticeOk || b.dataset.noticeDel;
        if (b.dataset.noticeOk) { let o = {}; try { o = JSON.parse(localStorage.getItem(OKKEY()) || "{}"); } catch {} o[id] = now(); try { localStorage.setItem(OKKEY(), JSON.stringify(o)); } catch {} drawNotices(); return; }
        sure("Gỡ thông báo này cho mọi người?", "Gỡ").then((y) => y && run(async () => { await R().rest("DELETE", `hub/notices/${encodeURIComponent(id)}`); delete H.notices[id]; drawNotices(); }, "Đã gỡ thông báo."));
      });
    }
    bar.innerHTML = show.map(([id, n]) => `<div style="display:flex;gap:10px;align-items:flex-start;flex-wrap:wrap;max-width:1100px;margin:0 auto${show.length > 1 ? ";padding:4px 0" : ""}">`
      + `<span aria-hidden="true" style="font-size:20px;line-height:1">⚠</span><div style="flex:1;min-width:220px"><b style="font-size:15px">${e(n.title)}</b>${n.body ? `<div style="white-space:pre-line;opacity:.95">${e(n.body)}</div>` : ""}</div>`
      + `<span style="display:flex;gap:6px;flex:0 0 auto">${n.link ? `<a class="btn small" style="background:#fff;color:#b91c1c;border-color:#fff" href="${e(n.link)}">Xem</a>` : ""}<button type="button" class="btn small" style="background:#fff;color:#b91c1c;border-color:#fff" data-notice-ok="${e(id)}">Đã hiểu</button>${boss() ? `<button type="button" class="btn small" style="background:transparent;color:#fff;border-color:rgba(255,255,255,.7)" data-notice-del="${e(id)}" title="Gỡ thông báo khỏi portal của mọi người">Gỡ</button>` : ""}</span></div>`).join("");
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
      { id: "youtube", title: "YouTube", note: `Đăng video và đọc số liệu kênh. Để bấm <b>Kết nối YouTube</b> ngay trên portal, cần khai báo portal với Google một lần (tạo OAuth client loại <b>Web application</b>), điền địa chỉ quay về (Authorized redirect URI) <code style="user-select:all">${e(R().fnBase())}/linkCallback</code>, trong dự án đã bật YouTube Data API v3.`, fields: [
        { id: "youtube_web_client", shelf: "ai", brand: "google", label: "Giấy phép cho nút Kết nối YouTube trên portal (OAuth client Web — dán nội dung file JSON)", type: "area",
          help: `Loại <b>Web application</b>, Authorized redirect URI <code style="user-select:all">${e(R().fnBase())}/linkCallback</code>.` },
        { id: "youtube_client_secret", shelf: "ai", brand: "google", label: "Giấy phép cho các máy đăng nhập YouTube (OAuth client Desktop — dán nội dung file client_secret.json)", type: "area", help: "Các máy dùng khi đăng nhập YouTube ngay trên máy." }] },
      { id: "facebook", title: "Facebook", note: `Đăng lên Trang và boost. Để kết nối Trang từ portal: thêm <code style="user-select:all">${e(R().fnBase())}/linkCallback</code> vào Valid OAuth Redirect URIs của ứng dụng.`, fields: [
        { id: "fb_app_id", shelf: "ai", brand: "meta", label: "App ID", type: "text" }, { id: "fb_app_secret", shelf: "ai", brand: "meta", label: "App Secret", type: "password" }] },
      { id: "models", title: "Tải model", fields: [{ id: "hf_token", shelf: "gpu", brand: "huggingface", label: "Token (loại Read)", type: "password", help: "Cần cho model FLUX 3 Klein (giữ mặt nhân vật): mở trang model, bấm Agree, rồi tạo token." },
        { id: "hf_trial_tokens", shelf: "gpu", brand: "huggingface", label: "Token của cả nhóm để vẽ thử miễn phí (loại Read) — mỗi dòng một token, bao nhiêu cũng được", type: "area",
          help: "Chỉ dùng để vẽ thử trên bản demo FLUX 3 Klein của Hugging Face trước khi thuê máy: mỗi tài khoản có một ít lượt miễn phí mỗi ngày, hết lượt token này thì dùng token kế. Dán lại cả danh sách khi thêm hay bớt. Các token này không bao giờ được gửi lên máy GPU thuê." }] },
    ];
    return groups.filter((g) => g.fields.length);
  }
  const USE = { image: "Ảnh", voice: "Giọng", music: "Nhạc", sfx: "Tiếng động" };
  async function drawKeys() {
    const tok = H.tok;
    // a list that cannot be read is an error to show (render() does, with "Thử lại"), not a page saying no key is set
    const keys = (await R().rest("GET", "keys")) || {}, names = new Set(keys.names || []), mine = keys.portal || {};
    if (!fresh(tok) || H.route.page !== "keys") return;  // the user went elsewhere while this was loading
    // keys typed into other rows and not saved yet survive the redraw that follows a save
    const typed = Object.fromEntries(qa("#view [data-keyfield]").filter((x) => x.value).map((x) => [x.id, x.value]));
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
      // every box and button says whose key it is (a screen reader used to hear sixteen unnamed boxes and a dozen "Lưu")
      const who = e(`${B.name || f.id}${f.label && f.label !== "API key" ? " — " + f.label : ""}`);
      return `<div style="display:grid;grid-template-columns:36px minmax(220px,1.2fr) minmax(260px,1.4fr);gap:14px;align-items:start;padding:12px 0;border-top:1px solid var(--border)">
        ${brandIcon(f.brand)}
        <div><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><b>${e(B.name || f.id)}</b>${ok ? '<span class="badge ok">Đã có trên server</span>' : '<span class="badge">Chưa có</span>'}</div>
          <div class="muted" style="margin-top:2px">${e(f.label)}${mine[f.id]?.at ? ` · sửa ${ago(mine[f.id].at)}` : ""}</div>
          ${uses ? `<div style="margin-top:6px;display:flex;gap:4px;flex-wrap:wrap">${uses}</div>` : ""}
          ${f.help ? `<div class="muted" style="margin-top:6px;font-size:12px">${f.help}</div>` : ""}
          ${B.get ? `<a href="${e(B.get)}" target="_blank" rel="noopener" style="font-size:13px;display:inline-block;margin-top:6px">Lấy key ở ${e(B.name.split(" · ")[0])} ↗</a>` : ""}</div>
        <div>${f.type === "area" ? `<textarea id="${id}" data-keyfield aria-label="Key ${who}" rows="3" placeholder="${ok ? "Dán để thay" : "Dán vào đây"}" style="font-family:monospace;font-size:12px"></textarea>` : `<input id="${id}" data-keyfield aria-label="Key ${who}" type="${f.type}" placeholder="${ok ? "Gõ để thay key đang có" : "Dán key vào đây"}" autocomplete="off">`}
          <div style="display:flex;gap:6px;margin-top:6px"><button class="btn small primary" data-save="${e(f.id)}" data-shelf="${f.shelf}" data-id="${id}" data-who="${who}" aria-label="Lưu key ${who}">Lưu</button>${ok ? `<button class="btn small" data-clear="${e(f.id)}" data-shelf="${f.shelf}" data-who="${who}" aria-label="Xoá key ${who}">Xoá</button>` : ""}</div></div></div>`;
    };
    // as on a machine's own page: one card, a row of services per group, "đã nối" or "+ Nối" on each; a tap opens the
    // service's key boxes in a drawer (the boxes wait out of sight, so a key typed and not saved is kept)
    const chipsOf = (g) => {
      const by = new Map(); g.fields.forEach((f) => { const k = f.brand || f.id; if (!by.has(k)) by.set(k, []); by.get(k).push(f); });
      return [...by].map(([brand, fs]) => { const B = BRAND[brand] || {}, on = fs.some((f) => has(f.id));
        return `<span class="fl-chipwrap"><button type="button" class="fl-chip${on ? " on" : ""}" data-kopen="${e(fs.map((f) => f.id).join("|"))}" data-kname="${e(B.name || brand)}" data-kbrand="${e(brand)}" aria-label="${e(B.name || brand)}: ${on ? "đã nối, bấm để sửa" : "chưa nối, bấm để nối"}">${brandIcon(brand)}<span>${e((B.name || brand).split(" · ")[0])}</span><small>${on ? "đã nối" : "+ Nối"}</small></button></span>`; }).join("");
    };
    $v().innerHTML = `${noCat()}<div class="card fl-bar"><div class="head"><h2>Tài khoản dịch vụ</h2><span class="badge ${set ? "ok" : ""}">${set}/${all.length} đã nối</span></div>
        ${groups.map((g) => `<div class="fl-group"><span>${e(g.title)}</span>${chipsOf(g)}</div>`).join("")}
        <div class="muted" style="margin-top:10px;font-size:12.5px">Máy đã ghép đọc key từ server khi cần và chỉ giữ trong bộ nhớ; sửa ở đây thì các máy nhận key mới trong vòng 5 phút. Trang này chỉ ghi, không đọc lại được key.</div></div>
      <div id="k-store" hidden>${all.map((f) => `<div data-krow="${e(f.id)}">${row(f)}</div>`).join("")}</div>
      <dialog class="fl-drawer" id="k-dlg" aria-label="Key dịch vụ"><div class="k-dlg-in"><header style="display:flex;align-items:center;gap:10px;justify-content:space-between"><h2 style="display:flex;align-items:center;gap:10px;margin:0" id="k-dlg-t"></h2><button type="button" class="btn icon-only" id="k-dlg-x" aria-label="Đóng">×</button></header><div class="fl-body" id="k-dlg-b"></div></div></dialog>`;
    pageHead();
    {
      const dlg = q("#k-dlg"), store = q("#k-store"), body = q("#k-dlg-b");
      const back = () => [...body.querySelectorAll("[data-krow]")].forEach((x) => store.append(x));
      dlg.addEventListener("close", back);
      q("#k-dlg-x").onclick = () => dlg.close();
      qa("#view [data-kopen]").forEach((b) => { b.onclick = () => {
        back();
        q("#k-dlg-t").innerHTML = `${brandIcon(b.dataset.kbrand)} ${e(b.dataset.kname)}`;
        b.dataset.kopen.split("|").forEach((id) => { const r = store.querySelector(`[data-krow="${CSS.escape(id)}"]`); if (r) body.append(r); });
        body.firstElementChild?.firstElementChild?.style.setProperty("border-top", "0");
        if (!dlg.open) dlg.showModal();
        body.querySelector("[data-keyfield]")?.focus();
      }; });
    }
    for (const [id, val] of Object.entries(typed)) { const x = document.getElementById(id); if (x) x.value = val; }
    H.dirty = () => H.route.page === "keys" && qa("#view [data-keyfield]").some((x) => x.value.trim());  // a key typed and not saved: leaving asks first
    $v().onclick = (ev) => {
      const j = ev.target.closest("[data-jump]");
      if (j) { ev.preventDefault(); q(`#kg-${j.dataset.jump}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
      const b = ev.target.closest("[data-save],[data-clear]"); if (!b) return;
      const name = b.dataset.save || b.dataset.clear, shelf = b.dataset.shelf, v = b.dataset.save ? q("#" + b.dataset.id).value.trim() : "";
      if (b.dataset.save && !v) return say("Dán key trước khi lưu.", true);
      (async () => {
        if (b.dataset.clear && !(await sure(`Xoá key ${b.dataset.who || "này"} khỏi server? Các máy sẽ không dùng được nó nữa.`, "Xoá key"))) return;
        b.focus();
        run(async () => {
          await R().db("PUT", `vfs/${encodeURIComponent(R().uid())}/${shelf}/set/${encodeURIComponent(name)}`, { v, at: now() });
          await R().rest("PATCH", "keys/portal", { [name]: { at: now(), cleared: !v } });
          const box = b.dataset.id && document.getElementById(b.dataset.id); if (box) box.value = "";  // saved: no longer "typed and not saved"
          // the save is done; if only the fresh list fails to load, the page stays as it is rather than reporting the save as failed
          await drawKeys().catch(() => say("Đã lưu, nhưng chưa tải lại được danh sách. Tải lại trang để xem trạng thái mới.", true));
        }, v ? "Đã lưu lên server. Các máy nhận trong vòng 5 phút." : "Đã xoá.");
      })();
    };
  }

  // ---------------------------------------------------------------- people who manage this portal
  const emailKey = (m) => String(m || "").trim().toLowerCase().replace(/\./g, ",");
  // ---- The opening screen's clips (portal/splash.html). The clips that come with the portal are numbered
  // files; the owner's own are in Storage, listed at vf/<uid>/clip; numbers left out are at vf/<uid>/cliphide.
  // The opening screen runs before sign-in, so the list is also kept in this browser (localStorage).
  const CLIP_MAX = 7 * 1024 * 1024;
  const clipBuilt = () => +window.VF_SPLASH_CLIPS || 0;
  async function clipLoad() {
    const [own, hide] = await Promise.all([R().rest("GET", "clip"), R().rest("GET", "cliphide")]);
    const list = Object.entries(own || {}).filter(([, c]) => c && /^https:\/\/firebasestorage\.googleapis\.com\//.test(c.url || "")).sort((a, b) => (b[1].at || 0) - (a[1].at || 0));
    const hidden = Object.keys(hide || {}).map(Number).filter((n) => n > 0);
    try { localStorage.setItem("vf-splash-list", JSON.stringify({ own: list.map(([, c]) => c.url), hide: hidden })); } catch {}
    return { list, hidden };
  }
  // ---------------------------------------------------------------- the theme library ("Kho hình theo theme", Admin tổng)
  // For each look of the robot check (full = セクシー, calm = まったり, funny = おもしろ) and each place a picture is shown:
  //   anh      the pictures behind the video cards and beside the waiting line (おもしろ: every character picture)
  //   loading  the picture of the loading screen
  //   opening  the clips of the opening screen
  //   gif      the moving pictures (cut-ins, the cover); empty = each character's own
  // The owner's list of a place is at vf/<uid>/media/<theme>/<slot> ({at, items}); a place without one shows what comes
  // with the portal (MEDIA_DEFAULT). The lists are also kept in this browser, for the loading screen that runs before sign-in.
  const MEDIA_THEMES = [["full", "セクシー", "Gợi cảm"], ["calm", "まったり", "Êm dịu"], ["funny", "おもしろ", "Hài hước"]];
  const MEDIA_SLOTS = [["anh", "Ảnh", "Ảnh nền thẻ video và khung hàng chờ (theme おもしろ: mọi ảnh nhân vật)", ["img", "gif"]],
    ["loading", "Ảnh màn tải", "Ảnh trong khung tranh của màn hình tải lúc mở portal", ["img", "gif"]],
    ["opening", "Video mở màn", "Clip chạy to giữa màn hình lúc mở portal (chỉ theme セクシー có clip)", ["clip"]],
    ["gif", "GIF", "Ảnh động ở các cảnh cut-in và trang bìa; để trống = GIF riêng của từng nhân vật", ["gif", "img"]],
    ["sleep", "Máy đang ngủ", "Cảnh to ở trang Máy khi mọi máy đều tắt (“Cả xưởng đang ngủ”); clip hoặc ảnh", ["clip", "img", "gif"]],
    ["nhanvat", "Ảnh nhân vật", "Ảnh nhân vật ở banner đầu mỗi trang, nhân vật đứng ở trang Máy, ảnh của kênh và máy, bìa trang Tổng quan; để trống = dàn nhân vật có sẵn (nút “Đổi nhân vật”)", ["img", "gif"]],
    ["lounge", "Khung phim cuối trang", "Dải phim “休憩中” ở cuối các trang Tổng quan; clip hoặc ảnh", ["clip", "img", "gif"]],
    ["cutin", "Cảnh cắt ngang", "Cảnh nhân vật lướt ngang màn hình (bắn súng, đua xe, chém) khi có tin; để trống = các clip có sẵn", ["clip", "img", "gif"]]];
  const CUTE_LOADING = [3, 16, 22, 24, 25, 31, 2, 15, 26, 18, 39, 17, 7, 29, 30];
  let MANIFEST = null;
  const manifest = async () => (MANIFEST ||= await fetch("/static/art/manifest.json").then((r) => r.json()).catch(() => ({ funny: [], gif: [], waifu: [], clips: 0 })));
  const img = (src, name = "") => ({ src, kind: /\.gif(\?|$)/i.test(src) ? "gif" : "img", ...(name ? { name } : {}) });
  function mediaDefault(theme, slot, own = [], hidden = []) {
    const m = MANIFEST || { funny: [], gif: [], waifu: [], clips: 0 };
    const lie = Object.keys(LIE).map((id) => img(`/static/art/waifu/${id}.webp`));
    // the reaction pictures that come with the portal are small; the smallest (under 250 px on the short side) are left out
    const big = (f) => { const z = m.funnySize?.[f]; return !z || Math.min(z[0], z[1]) >= 250; };
    const funny = m.funny.filter(big).map((f) => img(`/static/art/funny/${f}`));
    const cute = CUTE_LOADING.map((n) => img(`/static/art/funny/f${String(n).padStart(2, "0")}.webp`));
    // she sleeps: the four quiet clips (セクシー), their stills (まったり: nothing moves)
    const wide = [2, 11, 37, 27, 20, 22, 41, 3, 32, 7, 19], cuts = [25, 26, 22, 19, 20, 38];
    const clipN = (n, moving) => (moving ? { src: `/static/art/clip/c${n}.mp4`, kind: "clip", poster: `/static/art/clip/c${n}.jpg` } : img(`/static/art/clip/c${n}.jpg`));
    const cast = (window.VFWaifu?.all?.() || []).filter((x) => !x.src).map((x) => img(`/static/art/waifu/${x.id}.webp`, x.name));
    const sleeps = (moving) => [1, 2, 3, 4].map((n) => (moving ? { src: `/static/art/mood/s${n}.mp4`, kind: "clip", poster: `/static/art/mood/s${n}.jpg` } : img(`/static/art/mood/s${n}.jpg`)));
    return {
      full: { anh: lie, loading: [], gif: [], sleep: sleeps(true), nhanvat: [], lounge: wide.map((n) => clipN(n, true)), cutin: [], opening: [...own.map((u) => ({ src: u, kind: "clip" })), ...Array.from({ length: m.clips }, (_, i) => i + 1).filter((i) => !hidden.includes(i)).map((i) => ({ src: `/static/art/clip/c${i}.mp4`, kind: "clip", poster: `/static/art/clip/c${i}.jpg` }))] },
      // まったり: chill, pretty and cute, nothing of fan service: the quiet sleeping stills and the cute chibi pictures
      calm: { anh: [...sleeps(false), ...cute], loading: cute, gif: [], opening: [], sleep: sleeps(false), nhanvat: [], lounge: [...sleeps(false), ...cute.slice(0, 6)], cutin: [] },
      funny: { anh: funny, loading: cute, gif: [], opening: [], sleep: cute.slice(0, 4), nhanvat: [], lounge: funny.slice(0, 12), cutin: funny.slice(12, 24) },
    }[theme]?.[slot] || [];
  }
  H.media = {}; H.mediaOld = { own: [], hidden: [] };
  const mediaOwn = (theme, slot) => H.media?.[theme]?.[slot];   // the owner's list, or undefined
  const mediaGone = () => new Set(Object.values(H.media?._gone || {}));   // deleted for good (the ones that come with the portal)
  const mediaList = (theme, slot) => { const o = mediaOwn(theme, slot), gone = mediaGone(); return (o ? o.items || [] : mediaDefault(theme, slot, H.mediaOld.own, H.mediaOld.hidden)).filter((x) => !gone.has(x.src)); };
  async function mediaLoad() {
    await manifest();
    const [media, own, hide, lib] = await Promise.all([R().rest("GET", "media").catch(() => null), R().rest("GET", "clip").catch(() => null), R().rest("GET", "cliphide").catch(() => null),
      R().role() === "owner" ? R().rest("GET", "medialib").catch(() => null) : null]);
    H.media = media || {}; H.mediaLib = lib || {};
    H.mediaOld = { own: Object.values(own || {}).filter((c) => c && /^https:\/\/firebasestorage\.googleapis\.com\//.test(c.url || "")).sort((a, b) => (b.at || 0) - (a.at || 0)).map((c) => c.url),
                   hidden: Object.keys(hide || {}).map(Number).filter((n) => n > 0) };
    // what the loading screen needs, for the next visit (it runs before sign-in)
    const keep = {}; for (const [t] of MEDIA_THEMES) keep[t] = { loading: mediaList(t, "loading").map((x) => x.src), opening: mediaList(t, "opening").map((x) => x.src) };
    try { localStorage.setItem("vf-media", JSON.stringify(keep)); } catch {}
    window.VFMedia = { list: (t, s) => mediaList(t, s), own: (t, s) => mediaOwn(t, s) };
    return H.media;
  }
  // a picture deleted for good: where it is (for the server to read only there), and taken out of what this page holds
  async function mediaDel(src) {
    const places = [];
    for (const [t, slots] of Object.entries(H.media || {})) if (t !== "_gone" && slots) for (const [s, sl] of Object.entries(slots)) if ((sl?.items || []).some((x) => x && (x.src === src || x.poster === src))) places.push([t, s]);
    const lib = Object.entries(H.mediaLib || {}).filter(([, x]) => x?.src === src).map(([id]) => id);
    await R().fn("mediaDelete", { src, places, lib });
    for (const [t, s] of places) H.media[t][s].items = H.media[t][s].items.filter((x) => x && x.src !== src && x.poster !== src);
    for (const id of lib) delete H.mediaLib[id];
    if (!/^https:\/\/firebasestorage\.googleapis\.com\//.test(src)) (H.media._gone ||= {})[`l${Date.now()}${Math.random().toString(36).slice(2, 6)}`] = src;
    if (H.mediaOld) H.mediaOld.own = (H.mediaOld.own || []).filter((u) => u !== src);
  }
  async function mediaSave(theme, slot, items) {
    await R().fn("mediaSet", { theme, slot, items });
    H.media[theme] = { ...(H.media[theme] || {}), [slot]: { at: now(), items } };
  }

  // ---- the library: every picture, GIF and clip there is (the ones that come with the portal, and the owner's own), once.
  // A place of a theme only points at files of the library; a file brought in from the computer or a link joins the library.
  const LIB_GROUPS = [["own", "Của bạn"], ["waifu", "Nhân vật"], ["funny", "Ảnh hài"], ["gif", "GIF có sẵn"], ["clip", "Clip có sẵn"], ["mood", "Clip ngủ"]];
  const KIND_NAME = { img: "Ảnh", gif: "GIF", clip: "Video" };
  const kindOf = (src) => (/\.gif(\?|$)/i.test(src) ? "gif" : /\.(mp4|webm)(\?|$)/i.test(src) ? "clip" : "img");
  function mediaLibrary() {
    const m = MANIFEST || { funny: [], gif: [], waifu: [], clips: 0 }, gone = mediaGone(), out = new Map();
    const names = Object.fromEntries((window.VFWaifu?.all?.() || []).map((x) => [x.id, x.name]));
    const add = (x, group) => { if (x?.src && !gone.has(x.src) && !out.has(x.src)) out.set(x.src, { kind: kindOf(x.src), ...x, group }); };
    Object.entries(H.mediaLib || {}).sort((a, b) => (b[1]?.at || 0) - (a[1]?.at || 0)).forEach(([id, x]) => x && add({ src: x.src, kind: x.kind, name: x.name || "", from: x.from, link: x.link, id, alpha: !!x.alpha }, "own"));
    H.mediaOld.own.forEach((u) => add({ src: u, kind: "clip" }, "own"));   // clips of the old opening-screen list
    for (const [t, slots] of Object.entries(H.media || {})) if (t !== "_gone" && slots) for (const sl of Object.values(slots)) for (const x of sl?.items || []) if (x?.src && !x.src.startsWith("/static/")) add(x, "own");
    m.waifu.forEach((f) => add({ src: `/static/art/waifu/${f}`, name: names[f.replace(/\.\w+$/, "")] || "" }, "waifu"));
    m.funny.forEach((f) => add({ src: `/static/art/funny/${f}` }, "funny"));
    m.gif.forEach((f) => add({ src: `/static/art/gif/${f}`, kind: "gif" }, "gif"));   // moving WebP: GIFs all the same
    for (let i = 1; i <= m.clips; i++) add({ src: `/static/art/clip/c${i}.mp4`, kind: "clip", poster: `/static/art/clip/c${i}.jpg` }, "clip");
    for (let i = 1; i <= 4; i++) add({ src: `/static/art/mood/s${i}.mp4`, kind: "clip", poster: `/static/art/mood/s${i}.jpg` }, "mood");
    return [...out.values()];
  }
  const placeName = (t, sl) => `${MEDIA_THEMES.find((z) => z[0] === t)?.[1]} · ${MEDIA_SLOTS.find((z) => z[0] === sl)?.[1]}`;
  function mediaUsage() {   // src -> the places that show it
    const use = new Map();
    for (const [t] of MEDIA_THEMES) for (const [sl] of MEDIA_SLOTS) for (const x of mediaList(t, sl)) { if (!use.has(x.src)) use.set(x.src, []); use.get(x.src).push([t, sl]); }
    return use;
  }
  const zoomBtn = (src, kind, poster = "") => `<button type="button" class="md-zoom" data-zoom="${e(src)}" data-zkind="${e(kind)}" ${poster ? `data-zposter="${e(poster)}"` : ""} title="Xem cả ảnh" aria-label="Xem cả ảnh">⛶</button>`;
  const thumb = (x, cls = "") => (x.kind === "clip"
    ? `<video class="${cls}" ${x.poster ? `poster="${e(x.poster)}" preload="none"` : 'preload="metadata"'} src="${e(x.src)}" muted loop playsinline disablepictureinpicture></video><span class="md-play" aria-hidden="true">▶</span>`
    : `<img class="${cls}" src="${e(x.src)}" alt="" loading="lazy" decoding="async">`) + zoomBtn(x.src, x.kind, x.poster);
  // the whole picture (or the clip with its controls) over the page: ‹ › (or the arrow keys, or a swipe) for the others in
  // the same list, Esc or a tap outside to close
  function mediaView(btn) {
    const all = [...(btn.closest(".md-grid, .md-pick, .md-modal-in, #view") || document).querySelectorAll("[data-zoom]")];
    let i = Math.max(0, all.indexOf(btn));
    q("#md-view")?.remove();
    const v = document.createElement("div");
    v.id = "md-view"; v.className = "md-view"; v.setAttribute("role", "dialog"); v.setAttribute("aria-modal", "true"); v.setAttribute("aria-label", "Xem cả ảnh");
    // a picture with a tick in its list (the search results, the library picker) can be picked from here too
    const tickOf = (b) => b.closest(".md-pk")?.querySelector('input[type="checkbox"]');
    const likeOf = (b) => b.closest(".md-pk")?.querySelector("[data-like]");
    const pickBtn = (b) => { const l = likeOf(b), c = tickOf(b); return (l ? '<button type="button" class="md-view-like" data-vlike>≈ Tìm ảnh giống</button>' : "") + pickOne(c); };
    const pickOne = (c) => { if (!c) return ""; return c.disabled ? '<span class="md-view-pick off">Đã có trong mục</span>'
      : `<button type="button" class="md-view-pick ${c.checked ? "on" : ""}" data-vpick aria-pressed="${c.checked}">${c.checked ? "✓ Đã chọn · bấm để bỏ" : "＋ Chọn ảnh này"}</button>`; };
    const show = () => {
      const b = all[i], src = b.dataset.zoom, kind = b.dataset.zkind;
      v.innerHTML = `${kind === "clip" ? `<video src="${e(src)}" ${b.dataset.zposter ? `poster="${e(b.dataset.zposter)}"` : ""} controls autoplay loop playsinline></video>` : `<img class="md-zoom-img" src="${e(src)}" alt="" referrerpolicy="no-referrer">`}
        <button type="button" class="md-view-x" data-vx aria-label="Đóng">✕</button>${all.length > 1 ? `<button type="button" class="md-view-nav prev" data-vp aria-label="Ảnh trước">‹</button><button type="button" class="md-view-nav next" data-vn aria-label="Ảnh sau">›</button><span class="md-view-n">${i + 1}/${all.length}</span>` : ""}${pickBtn(b)}`;
    };
    const toggle = () => { const c = tickOf(all[i]); if (!c || c.disabled) return; c.checked = !c.checked; c.dispatchEvent(new Event("change", { bubbles: true })); show(); };
    const close = () => { v.remove(); removeEventListener("keydown", key); };
    const step = (d) => { i = (i + d + all.length) % all.length; show(); };
    function key(ev) { if (ev.key === "Escape") close(); else if (ev.key === "ArrowRight") step(1); else if (ev.key === "ArrowLeft") step(-1); else if (ev.key === " " || ev.key === "Enter") { if (tickOf(all[i])) { ev.preventDefault(); toggle(); } } }
    addEventListener("keydown", key);
    v.onclick = (ev) => { if (ev.target.closest("[data-vlike]")) { const l = likeOf(all[i]); close(); l?.click(); return; } if (ev.target.closest("[data-vpick]")) return toggle(); if (ev.target.closest("[data-vp]")) return step(-1); if (ev.target.closest("[data-vn]")) return step(1); if (ev.target === v || ev.target.closest("[data-vx]")) close(); };
    let x0 = null;
    v.addEventListener("touchstart", (ev) => { x0 = ev.touches[0].clientX; }, { passive: true });
    v.addEventListener("touchend", (ev) => { if (x0 == null) return; const dx = ev.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1); });
    show(); document.body.append(v); v.querySelector("[data-vx]").focus();
  }
  document.addEventListener("click", (ev) => { const b = ev.target.closest?.("[data-zoom]"); if (!b) return; ev.preventDefault(); ev.stopPropagation(); mediaView(b); }, true);
  const asItem = (x) => ({ src: x.src, kind: x.kind, ...(x.poster ? { poster: x.poster } : {}), ...(x.name ? { name: x.name } : {}), ...(isAlpha(x) ? { alpha: true } : {}) });
  // Where a picture goes by its background: the character places want a figure cut out of its background (it stands on the
  // page), the card and frame places a picture that fills its frame. "" = either.
  const BG_RULE = {
    full: { nhanvat: "alpha", cutin: "alpha", loading: "alpha", anh: "opaque", lounge: "opaque", sleep: "opaque" },
    calm: { nhanvat: "alpha", cutin: "alpha", anh: "opaque", lounge: "opaque", sleep: "opaque" },
    funny: { anh: "opaque", lounge: "opaque", sleep: "opaque" },
  };
  const bgRule = (theme, slot) => BG_RULE[theme]?.[slot] || "";
  const BG_NAME = { alpha: "ảnh nền trong suốt (nhân vật tách nền)", opaque: "ảnh có nền (lấp đầy khung)" };
  const cutIds = () => (H.cutIds ||= new Set((window.VFWaifu?.all?.() || []).filter((m) => m.cut && !m.src).map((m) => m.id)));
  const isAlpha = (x) => {
    if (!x || x.kind === "clip") return false;
    if (x.alpha != null) return !!x.alpha;
    const w = /^\/static\/art\/waifu\/([\w-]+)\.webp$/.exec(x.src || "");
    return !!(w && cutIds().has(w[1]));
  };
  const fits = (x, theme, slot) => {
    const k = MEDIA_SLOTS.find((z) => z[0] === slot)?.[3] || [], r = bgRule(theme, slot);
    return k.includes(x.kind) && (r === "alpha" ? isAlpha(x) : r === "opaque" ? !isAlpha(x) : true);
  };
  const readB64 = (f) => new Promise((ok, no) => { const fr = new FileReader(); fr.onload = () => ok(String(fr.result).split(",")[1]); fr.onerror = () => no(new Error("Không đọc được file.")); fr.readAsDataURL(f); });
  // files from the computer -> the library; each one's new item
  async function libUpload(files, kinds, tell) {
    const added = [];
    for (const [n, f] of files.entries()) {
      const k = f.type.startsWith("video/") ? "clip" : f.type === "image/gif" ? "gif" : "img";
      if (kinds && !kinds.includes(k)) throw new Error(`${f.name}: mục này không nhận ${KIND_NAME[k].toLowerCase()}.`);
      const max = k === "clip" ? 7 : 6;
      if (f.size > max * 1048576) throw new Error(`${f.name} nặng ${(f.size / 1048576).toFixed(1)} MB; tải từ máy tối đa ${max} MB${k === "clip" ? " (video to hơn: đưa lên mạng rồi dùng “Từ link”, tối đa 30 MB)" : ""}.`);
      tell?.(`Đang tải lên ${n + 1}/${files.length}: ${f.name}`);
      const r = await R().fn("mediaUpload", { data: await readB64(f), name: f.name.slice(0, 80) }); H.mediaAt = 0;   // the library changed on the server: read again
      added.push({ src: r.url, kind: r.kind, name: f.name.slice(0, 80), alpha: !!r.alpha });
    }
    return added;
  }
  async function libFromLink(url, kinds) {
    const r = await R().fn("mediaFromLink", { url }); H.mediaAt = 0;

    return { src: r.url, kind: r.kind, alpha: !!r.alpha };
  }

  // "＋ Thêm": from the library, from the computer, from a link. Whatever is new joins the library; the picked ones join the place.
  // libOnly: "🔎 AI tìm ảnh" on the library page: the search alone, for a theme and a kind of file; what is picked joins the
  // library and no place (it is put in places from the library afterwards)
  const AI_KIND_SLOT = { img: "anh", gif: "gif", clip: "opening" };
  // the search's filter, ticked on the panel and kept in this browser (functions/finder.js filterOf: all on by default)
  const FIND_SITES = [["danbooru", "Danbooru", "tranh anime, có GIF/clip"], ["konachan", "Konachan", "hình nền anime"], ["yandere", "yande.re", "tranh và scan chất lượng cao"],
    ["safebooru", "Safebooru", "tranh anime an toàn"], ["wallhaven", "Wallhaven", "hình nền lớn"], ["openverse", "Openverse", "ảnh chụp giấy phép mở (phong cảnh, đồ vật)"]];
  const findFilters = () => { try { return { sites: FIND_SITES.map(([k]) => k), small: true, minSide: 1000, poor: true, votes: true, ...JSON.parse(localStorage.getItem("vf-find-filters") || "{}") }; } catch { return { sites: FIND_SITES.map(([k]) => k), small: true, minSide: 1000, poor: true, votes: true }; } };
  // who writes the search terms: the AI on a machine that is on (Claude Code / Codex: its subscription, no API cost), the
  // portal's Claude API key, or nobody (the words as typed)
  function findChoices() {
    const out = [];
    for (const id of machines().filter(live)) {
      const llm = H.workers[id]?.caps?.llm || {}, n = wname(id);
      if (llm.claude_code) out.push([`w:${id}:claude_code/claude-haiku-5-5`, `Claude Code trên ${n} · Haiku 5.5`], [`w:${id}:claude_code/claude-sonnet-5-5`, `Claude Code trên ${n} · Sonnet 5.5`]);
      if (llm.codex) out.push([`w:${id}:codex/`, `Codex trên ${n}`]);
    }
    out.push(["haiku", "Claude API · Haiku 5.5 (cần API key)"], ["sonnet", "Claude API · Sonnet 5.5 (cần API key)"], ["none", "Không dùng AI (tìm đúng chữ bạn gõ)"]);
    return out;
  }
  function mediaAdder(theme, slot, opt = {}) {
    const libOnly = !!opt.libOnly;
    let [, slotName, , kinds] = MEDIA_SLOTS.find((x) => x[0] === slot);
    if (libOnly) kinds = [opt.kind || "img"];
    const have = new Set(libOnly ? mediaLibrary().map((x) => x.src) : mediaList(theme, slot).map((x) => x.src));
    const rule = libOnly ? "" : bgRule(theme, slot);
    const pool = mediaLibrary().filter((x) => (libOnly ? kinds.includes(x.kind) : fits(x, theme, slot)));
    const groups = LIB_GROUPS.filter(([g]) => pool.some((x) => x.group === g));
    let tab = libOnly ? "ai" : opt.tab || "lib", group = groups[0]?.[0] || "own", shown = 120;
    const picked = new Set();
    // "AI tìm thêm": previews straight from the image sites (functions/finder.js), nothing kept until ticked and added
    const F = { prompt: "", model: (() => { const was = localStorage.getItem("vf-find-model"), ok = findChoices().map(([v]) => v); return ok.includes(was) ? was : ok[0]; })(), page: 1, items: [], note: "", by: "", failed: [], busy: false, picked: new Set(), asked: false };
    q("#md-modal")?.remove();
    const box = document.createElement("div");
    box.id = "md-modal"; box.className = "md-modal"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", `Thêm vào ${placeName(theme, slot)}`);
    document.body.append(box);
    const close = () => { box.remove(); removeEventListener("keydown", esc); };
    function esc(ev) { if (ev.key === "Escape") close(); }
    addEventListener("keydown", esc);
    const accept = [kinds.includes("clip") ? "video/mp4,video/webm" : "", kinds.includes("img") ? "image/webp,image/png,image/jpeg,image/avif" : "", kinds.includes("gif") || kinds.includes("img") ? "image/gif" : ""].filter(Boolean).join(",");
    const finish = async (items, msg) => {
      const off = libOnly ? [] : items.filter((x) => !fits(x, theme, slot));
      items = items.filter((x) => !off.includes(x));
      if (off.length) msg = `${msg || ""} ${off.length} file không hợp mục này (${rule ? `mục chỉ nhận ${BG_NAME[rule]}` : "sai loại"}): đã vào kho, chưa vào mục.`.trim();
      const fresh = items.filter((x) => !have.has(x.src));
      if (fresh.length && !libOnly) await mediaSave(theme, slot, [...fresh.map(asItem), ...mediaList(theme, slot)]);
      close(); await drawMedia(); say(msg || `Đã thêm ${fresh.length} vào ${placeName(theme, slot)}.`);
    };
    const draw = () => {
      const list = pool.filter((x) => x.group === group);
      box.innerHTML = `<div class="md-modal-in"><div class="md-modal-head"><div>${libOnly ? `<b>🔎 AI tìm ảnh cho kho</b><div class="row" style="gap:8px;margin-top:6px;flex-wrap:wrap">
          <select id="ai-theme" aria-label="Theme">${MEDIA_THEMES.map(([t, jp, vn]) => `<option value="${t}" ${t === theme ? "selected" : ""}>${jp} ${vn}</option>`).join("")}</select>
          <select id="ai-kind" aria-label="Loại">${["img", "gif", "clip"].map((k) => `<option value="${k}" ${kinds[0] === k ? "selected" : ""}>${KIND_NAME[k]}</option>`).join("")}</select></div>`
          : `<b>Thêm vào ${e(placeName(theme, slot))}</b><div class="muted">Mục này nhận: ${kinds.map((k) => KIND_NAME[k]).join(", ")}${rule ? ` · <b>chỉ ${BG_NAME[rule]}</b>` : ""}</div>`}</div><button type="button" class="btn small" data-x aria-label="Đóng">✕</button></div>
        <div class="md-tabs" role="tablist" ${libOnly ? "hidden" : ""}>${[["lib", "Từ kho"], ["ai", "🔎 AI tìm thêm"], ["pc", "Từ máy tính"], ["link", "Từ link"]].map(([k, n]) => `<button role="tab" data-tab="${k}" aria-selected="${k === tab}">${n}</button>`).join("")}</div>
        ${tab === "lib" ? `<div class="md-tabs md-sub">${groups.map(([g, n]) => `<button data-group="${g}" aria-selected="${g === group}">${n} <span class="badge">${pool.filter((x) => x.group === g).length}</span></button>`).join("")}</div>
          <div class="md-pick md-pick-lg">${list.slice(0, shown).map((x) => `<label class="md-pk ${have.has(x.src) ? "on" : ""}" title="${e(x.name || "")}${have.has(x.src) ? " (đã có trong mục)" : ""}"><input type="checkbox" value="${e(x.src)}" ${have.has(x.src) ? "checked disabled" : picked.has(x.src) ? "checked" : ""}>${thumb(x)}${x.kind !== "img" ? `<i class="md-kind">${KIND_NAME[x.kind]}</i>` : ""}</label>`).join("") || '<p class="muted">Nhóm này trống.</p>'}</div>
          ${list.length > shown ? `<button type="button" class="btn small" data-more style="margin-top:8px">Xem thêm (${list.length - shown})</button>` : ""}
          <div class="md-modal-foot"><button type="button" class="btn primary" data-ok ${picked.size ? "" : "disabled"}>Thêm ${picked.size || ""} mục đã chọn</button></div>`
        : tab === "ai" ? `<div class="md-drop">
            <label for="md-ask">Muốn tìm gì? (để trống: AI tự tìm theo theme và mục này)</label>
            <textarea id="md-ask" rows="2" placeholder="Ví dụ: cô gái mặc kimono dưới hoa anh đào, ánh đèn đêm…">${e(F.prompt)}</textarea>
            <div class="row" style="gap:8px;flex-wrap:wrap;align-items:end">
              <div style="max-width:340px"><label for="md-ai-model">AI đặt từ khoá</label><select id="md-ai-model">${findChoices().map(([v, n]) => `<option value="${e(v)}" ${F.model === v ? "selected" : ""}>${e(n)}</option>`).join("")}</select></div>
              <button type="button" class="btn primary fit" data-find ${F.busy ? "disabled" : ""}>${F.busy ? "Đang tìm…" : F.asked ? "Tìm lại" : "Tìm"}</button></div>
            <p class="muted" style="margin:0">Ảnh xem trước lấy thẳng từ Danbooru, Safebooru, Wallhaven (chỉ ảnh an toàn; theme セクシー thêm ảnh gợi cảm, không ảnh khoả thân). Chưa có gì vào kho cho tới khi bạn tích chọn và bấm Thêm. AI trên máy (Claude Code / Codex) dùng gói của máy đó, máy phải đang bật; Claude API cần key ở trang Tài khoản & dịch vụ AI.</p>
            <details class="md-filter" ${F.filterOpen ? "open" : ""}><summary>Bộ lọc & nguồn ảnh <span class="muted">(${(() => { const ff = findFilters(); return `${ff.sites.length}/${FIND_SITES.length} nguồn${ff.small ? ` · từ ${ff.minSide}px` : ""}${ff.poor ? " · bỏ ảnh kém" : ""}${ff.votes ? " · bỏ ảnh ít thích" : ""}`; })()})</span></summary>
              ${(() => { const ff = findFilters(); return `<div class="md-filter-in">
                <div><b>Nguồn</b>${FIND_SITES.map(([k, n, d]) => `<label class="check"><input type="checkbox" data-fsite="${k}" ${ff.sites.includes(k) ? "checked" : ""}> ${n} <span class="muted">· ${d}</span></label>`).join("")}</div>
                <div><b>Lọc chất lượng</b>
                  <label class="check"><input type="checkbox" data-fopt="small" ${ff.small ? "checked" : ""}> Bỏ ảnh nhỏ: cạnh ngắn dưới <select data-fmin>${[600, 1000, 1500, 2000].map((n) => `<option value="${n}" ${ff.minSide === n ? "selected" : ""}>${n} px</option>`).join("")}</select> <span class="muted">(GIF dưới 360 px, video dưới 480 px)</span></label>
                  <label class="check"><input type="checkbox" data-fopt="poor" ${ff.poor ? "checked" : ""}> Bỏ ảnh bị gắn nhãn kém <span class="muted">(mờ, độ phân giải thấp, vỡ nét, lỗi tay chân, ảnh AI, watermark, phóng to, phác thảo, vẽ dở)</span></label>
                  <label class="check"><input type="checkbox" data-fopt="votes" ${ff.votes ? "checked" : ""}> Bỏ ảnh ít người thích <span class="muted">(Danbooru, Konachan, yande.re: dưới 3 điểm; GIF/video dưới 2)</span></label>
                  <div><b>Nền ảnh</b> ${rule ? `<span class="muted">mục này chỉ nhận ${BG_NAME[rule]}</span>` : `<select data-fbg><option value="" ${!ff.bg ? "selected" : ""}>Bất kỳ</option><option value="alpha" ${ff.bg === "alpha" ? "selected" : ""}>Chỉ nền trong suốt (nhân vật tách nền)</option><option value="opaque" ${ff.bg === "opaque" ? "selected" : ""}>Chỉ ảnh có nền</option></select>`}</div>
                  <div class="muted">Luôn bỏ: ảnh khoả thân / 18+, ảnh trông như trẻ em, máu me.</div></div></div>`; })()}
            </details>
            ${F.warn ? `<div class="job-off" role="alert" style="margin:0">${e(F.warn)}</div>` : ""}
            ${F.like ? `<div class="md-like-bar"><img src="${e(F.like.preview || "")}" alt="" referrerpolicy="no-referrer"><span>Đang tìm <b>ảnh giống</b> ảnh này (${e(F.like.site)})</span><button type="button" class="btn small" data-unlike>Bỏ, tìm theo chữ</button></div>` : ""}
            ${F.asked ? `<p class="muted" style="margin:0">${F.note ? e(F.note) + " · " : ""}${F.items.length} kết quả${F.dropped ? ` (đã lọc bỏ ${F.dropped} ảnh nhỏ, mờ hoặc ít người thích)` : ""} · từ khoá: ${(F.queries || []).map((x) => `<code>${e(x.site)}: ${e(x.terms)}</code>`).join(" ")}${F.by ? ` · ${e(F.by)}` : ""}${F.failed?.length ? ` · <span title="${e(F.failed.join("\n"))}">${F.failed.length} trang không trả lời</span>` : ""}</p>` : ""}
            </div>
          ${F.items.length ? `<div class="row md-ai-sel" style="gap:6px;margin-top:8px;flex-wrap:wrap;align-items:center"><span class="muted">Bấm vào ảnh để chọn, ⛶ để xem to.</span><button type="button" class="btn small" data-fi-all>Chọn tất cả</button><button type="button" class="btn small" data-fi-none>Bỏ chọn</button></div>` : ""}
          <div class="md-pick md-pick-lg md-pick-ai">${F.items.map((x, i) => `<label class="md-pk ${have.has(x.src) ? "on" : ""}" title="${e([x.site, x.tags, x.w && `${x.w}×${x.h}`].filter(Boolean).join(" · "))}"><input type="checkbox" value="${i}" data-fi ${have.has(x.src) ? "checked disabled" : F.picked.has(i) ? "checked" : ""}><img src="${e(x.preview)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">${zoomBtn(x.view || x.src, x.kind)}<i class="md-kind">${e(x.site)}${x.w ? ` · ${x.w}×${x.h}` : ""}${x.kind !== "img" ? ` · ${KIND_NAME[x.kind]}` : ""}${x.alpha ? " · tách nền" : ""}</i><b class="md-tick" aria-hidden="true">✓</b><button type="button" class="md-like" data-like="${i}" title="Tìm ảnh giống ảnh này" aria-label="Tìm ảnh giống ảnh này">≈</button><a class="md-src" href="${e(x.page)}" target="_blank" rel="noopener noreferrer" title="Mở trang gốc" aria-label="Mở trang gốc">↗</a></label>`).join("") || (F.asked && !F.busy ? '<p class="muted">Không tìm thấy gì hợp. Thử chữ khác, hoặc đổi AI.</p>' : "")}</div>
          ${F.asked && F.items.length ? `<button type="button" class="btn small" data-find-more style="margin-top:8px" ${F.busy ? "disabled" : ""}>Tìm thêm (trang ${F.page + 1})</button>` : ""}
          <div class="md-modal-foot"><span class="muted" data-status role="status" style="flex:1;align-self:center"></span><button type="button" class="btn primary" data-fi-ok ${F.picked.size ? "" : "disabled"}>Lấy ${F.picked.size || ""} ảnh đã chọn về kho${libOnly ? "" : " và thêm vào mục"}</button></div>`
        : tab === "pc" ? `<div class="md-drop"><p>Chọn ${kinds.map((k) => KIND_NAME[k].toLowerCase()).join(", ")} trên máy. File sẽ vào kho, rồi vào mục này.</p><button type="button" class="btn primary" data-pc>Chọn file…</button><input type="file" accept="${accept}" multiple hidden data-file>
            <p class="muted">Ảnh WebP, PNG, JPEG, AVIF, GIF tối đa 6 MB${kinds.includes("clip") ? "; video MP4, WebM tối đa 7 MB, 5–10 giây, không tiếng (to hơn: dùng “Từ link”)" : ""}.</p><p class="muted" data-status role="status"></p></div>`
        : `<div class="md-drop"><label for="md-url">Link trực tiếp tới file ảnh, GIF hoặc video</label><input id="md-url" type="url" placeholder="https://…/anh.webp" autocomplete="off">
            <div class="row" style="gap:8px;margin-top:8px"><button type="button" class="btn primary fit" data-link>Lấy về</button></div>
            <p class="muted">Cần link tới chính file (giữ tay hoặc bấm chuột phải vào ảnh → “Sao chép địa chỉ hình ảnh”), không phải link trang web. Ảnh tối đa 12 MB, video tối đa 30 MB.</p><p class="muted" data-status role="status"></p></div>`}</div>`;
      box.querySelector("[data-x]").focus();
    };
    const status = (t) => { const el = box.querySelector("[data-status]"); if (el) el.textContent = t; };
    const busyBox = (on) => box.classList.toggle("busy", on);
    box.onclick = (ev) => {
      if (ev.target === box || ev.target.closest("[data-x]")) return void close();
      const t = ev.target.closest("[data-tab]"); if (t) { tab = t.dataset.tab; return void draw(); }
      const g = ev.target.closest("[data-group]"); if (g) { group = g.dataset.group; shown = 120; return void draw(); }
      if (ev.target.closest("[data-more]")) { shown += 240; return void draw(); }
      const likeBtn = ev.target.closest("[data-like]");
      if (likeBtn) { const it = F.items[+likeBtn.dataset.like]; if (!it) return; F.like = { site: it.site, pid: it.pid, sim: it.sim, preview: it.preview }; return void box.querySelector("[data-find]")?.click(); }
      if (ev.target.closest("[data-unlike]")) { F.like = null; return void box.querySelector("[data-find]")?.click(); }
      const findBtn = ev.target.closest("[data-find], [data-find-more]");
      if (findBtn) {
        const more = findBtn.hasAttribute("data-find-more");
        F.prompt = box.querySelector("#md-ask")?.value.trim() || ""; F.model = box.querySelector("#md-ai-model")?.value || F.model;
        try { localStorage.setItem("vf-find-model", F.model); } catch {}
        F.page = more ? F.page + 1 : 1; F.busy = true; F.asked = true; if (!more) { F.items = []; F.picked.clear(); F.planned = null; } draw();
        return void (async () => {
          // a machine's own AI writes the search terms (once; "Tìm thêm" reuses them), else the server's (API key) or none
          const m = /^w:([^:]+):(.+)$/.exec(F.model);
          let extra = {};
          F.warn = "";
          if (F.like) return R().fn("mediaSearch", { theme, slot, page: F.page, filters: { ...findFilters(), bg: rule || findFilters().bg || "" }, like: { site: F.like.site, pid: F.like.pid, sim: F.like.sim } });   // "≈": the picture is the question
          if (m && !(more && F.planned)) {
            // the machine could not write the terms (an older app, Claude Code signed out, the machine just went off):
            // the search still runs, on the words as typed, and the panel says why
            try { F.planned = await R().ask(m[1], "/api/media/plan", "POST", { theme, where: MEDIA_SLOTS.find((x) => x[0] === slot)?.[2] || "", kinds, prompt: F.prompt, ai: m[2] }, 180000); }
            catch (err) {
              F.planned = null;
              F.warn = /404|not found/i.test(err.message) ? `Máy ${wname(m[1])} đang chạy bản app cũ (${H.workers[m[1]]?.info?.version || "?"}), chưa đặt được từ khoá: vào trang Máy bấm “Cập nhật máy này”. Tạm tìm theo đúng chữ bạn gõ.`
                : `AI trên máy ${wname(m[1])} chưa trả lời được (${err.message}). Tạm tìm theo đúng chữ bạn gõ.`;
            }
          }
          if (m && F.planned?.queries?.length) extra = { queries: F.planned.queries, note: F.planned.note || "", by: `${wname(m[1])} · ${F.planned.by || ""}` };
          return R().fn("mediaSearch", { theme, slot, prompt: F.prompt, model: m ? "none" : F.model, page: F.page, filters: { ...findFilters(), bg: rule || findFilters().bg || "" }, ...extra });
        })().then((r) => {
          const known = new Set(F.items.map((x) => x.src));
          F.items.push(...(r.items || []).filter((x) => !known.has(x.src)));
          F.note = r.note || ""; F.by = r.by || ""; F.failed = r.failed || []; F.queries = r.queries || []; F.dropped = (more ? F.dropped || 0 : 0) + (r.dropped || 0);
        }).catch((err) => { F.warn = `Chưa tìm được: ${err.message}`; say(err.message, true); }).finally(() => { F.busy = false; if (box.isConnected) draw(); });
      }
      const sel = ev.target.closest("[data-fi-all], [data-fi-none]");
      if (sel) {   // all of what is shown (except what is already in the place), or none
        const all = sel.hasAttribute("data-fi-all");
        box.querySelectorAll("input[data-fi]:not(:disabled)").forEach((c) => { c.checked = all; all ? F.picked.add(+c.value) : F.picked.delete(+c.value); });
        const ok = box.querySelector("[data-fi-ok]"); if (ok) { ok.disabled = !F.picked.size; ok.textContent = `Lấy ${F.picked.size || ""} ảnh đã chọn về kho${libOnly ? "" : " và thêm vào mục"}`; }
        return;
      }
      if (ev.target.closest("[data-fi-ok]")) {
        const list = [...F.picked].map((i) => F.items[i]).filter(Boolean);
        busyBox(true);
        return void (async () => {
          const got = [], bad = [];
          for (const [n, x] of list.entries()) {
            status(`Đang lấy về kho ${n + 1}/${list.length}…`);
            try { got.push(await libFromLink(x.src, libOnly ? null : kinds)); } catch (err) { bad.push(err.message); }
          }
          if (!got.length) { busyBox(false); status(""); return say(bad[0] || "Không lấy được ảnh nào.", true); }
          await finish(got, `Đã lấy ${got.length} về kho${libOnly ? " (mục Của bạn)" : ` và thêm vào ${placeName(theme, slot)}`}${bad.length ? `; ${bad.length} cái không lấy được` : ""}.`);
        })().catch((err) => { busyBox(false); status(""); say(err.message, true); });
      }
      if (ev.target.closest("[data-pc]")) return void box.querySelector("[data-file]").click();
      if (ev.target.closest("[data-ok]")) { const items = pool.filter((x) => picked.has(x.src)); busyBox(true); return void finish(items).catch((err) => { busyBox(false); say(err.message, true); }); }
      if (ev.target.closest("[data-link]")) {
        const url = box.querySelector("#md-url").value.trim(); if (!url) return say("Dán link vào ô trên.", true);
        busyBox(true); status("Đang lấy file về kho…");
        return void libFromLink(url, kinds).then((x) => finish([x], `Đã lấy về kho và thêm vào ${placeName(theme, slot)}.`)).catch((err) => { busyBox(false); status(""); say(err.message, true); H.mediaLib = H.mediaLib || {}; });
      }
    };
    box.onchange = (ev) => {
      const fi = ev.target.closest("input[data-fi]");
      if (fi) { fi.checked ? F.picked.add(+fi.value) : F.picked.delete(+fi.value); const ok = box.querySelector("[data-fi-ok]"); if (ok) { ok.disabled = !F.picked.size; ok.textContent = `Lấy ${F.picked.size || ""} ảnh đã chọn về kho${libOnly ? "" : " và thêm vào mục"}`; } return; }
      if (ev.target.matches("[data-fsite], [data-fopt], [data-fmin], [data-fbg]")) {   // the filter: kept for next time, used at the next search
        const ff = findFilters();
        if (ev.target.dataset.fsite) ff.sites = [...box.querySelectorAll("[data-fsite]")].filter((x) => x.checked).map((x) => x.dataset.fsite);
        if (ev.target.dataset.fopt) ff[ev.target.dataset.fopt] = ev.target.checked;
        if (ev.target.matches("[data-fmin]")) ff.minSide = +ev.target.value;
        if (ev.target.matches("[data-fbg]")) ff.bg = ev.target.value;
        if (!ff.sites.length) { ev.target.checked = true; return say("Để lại ít nhất một nguồn.", true); }
        try { localStorage.setItem("vf-find-filters", JSON.stringify(ff)); } catch {}
        F.filterOpen = true; return void draw();
      }
      if (ev.target.matches("#ai-theme, #ai-kind")) {   // the library's search: another theme or kind starts over
        theme = box.querySelector("#ai-theme").value; kinds = [box.querySelector("#ai-kind").value]; slot = AI_KIND_SLOT[kinds[0]];
        F.items = []; F.picked.clear(); F.asked = false; return void draw();
      }
      const c = ev.target.closest(".md-pk input");
      if (c) { c.checked ? picked.add(c.value) : picked.delete(c.value); const ok = box.querySelector("[data-ok]"); if (ok) { ok.disabled = !picked.size; ok.textContent = `Thêm ${picked.size || ""} mục đã chọn`; } return; }
      const f = ev.target.closest("[data-file]");
      if (f) { const files = [...f.files]; f.value = ""; if (!files.length) return; busyBox(true);
        libUpload(files, kinds, status).then((items) => finish(items, `Đã tải ${items.length} file vào kho và thêm vào ${placeName(theme, slot)}.`)).catch((err) => { busyBox(false); status(""); say(err.message, true); }); }
    };
    box.onpointerover = (ev) => { const m = ev.target.closest?.(".md-pk")?.querySelector("video"); if (m) m.play().catch(() => {}); };
    box.onpointerout = (ev) => { const m = ev.target.closest?.(".md-pk")?.querySelector("video"); if (m && !m.parentNode.contains(ev.relatedTarget)) m.pause(); };
    draw();
  }

  function drawLibrary(tok) {
    const use = mediaUsage(), all = mediaLibrary();
    const f = H.libFilter || (H.libFilter = { kind: "", group: "", bg: "", use: "", shown: 120 });
    const used = (x) => (use.get(x.src) || []).length > 0;
    const list = all.filter((x) => (!f.kind || x.kind === f.kind) && (!f.group || x.group === f.group) && (!f.bg || (f.bg === "alpha") === isAlpha(x)) && (!f.use || (f.use === "used") === used(x)));
    const targets = (x) => MEDIA_THEMES.flatMap(([t, jp]) => MEDIA_SLOTS.filter(([sl]) => fits(x, t, sl)).map(([sl, name]) => `<option value="${t}:${sl}">${jp} · ${name}</option>`)).join("");
    const chip = (key, val, label, n) => `<button data-lf="${key}" data-lv="${val}" aria-selected="${f[key] === val}">${label}${n != null ? ` <span class="badge">${n}</span>` : ""}</button>`;
    const card = (x, i) => { const u = use.get(x.src) || [];
      return `<figure class="md-card lib" data-i="${i}">${thumb(x)}<figcaption>
        <span class="row" style="gap:6px;flex-wrap:wrap"><span class="badge">${KIND_NAME[x.kind]}</span><span class="badge">${LIB_GROUPS.find((g) => g[0] === x.group)?.[1]}</span>${isAlpha(x) ? '<span class="badge ok">Tách nền</span>' : ""}${x.from === "link" ? '<span class="badge" title="' + e(x.link || "") + '">từ link</span>' : ""}</span>
        ${x.name ? `<b class="md-name" title="${e(x.name)}">${e(x.name)}</b>` : ""}
        <span class="muted md-used">${u.length ? `Dùng ở ${u.length} mục: ${u.map(([t, sl]) => e(placeName(t, sl))).join(", ")}` : "Chưa dùng ở mục nào"}</span>
        <select class="md-to" aria-label="Thêm vào mục"><option value="">Thêm vào mục…</option>${targets(x)}</select>
        <span class="md-acts"><button class="btn small" data-lib-add="${i}">Thêm vào mục</button><button class="btn small danger" data-lib-del="${i}" title="Xoá vĩnh viễn khỏi kho và mọi mục">Xoá khỏi kho</button></span></figcaption></figure>`; };
    return { html: `<div class="muted" style="margin:10px 0">Mọi ảnh, GIF và video của portal ở một chỗ. Các theme chỉ dùng lại ảnh trong kho: thêm một ảnh vào mục nào cũng không tạo bản sao, xoá khỏi kho là mất ở mọi mục.</div>
      <div class="row" style="gap:8px;flex-wrap:wrap;margin:8px 0"><button class="btn primary fit" id="lib-pc">＋ Tải từ máy tính</button><input type="file" id="lib-file" accept="image/webp,image/png,image/jpeg,image/gif,image/avif,video/mp4,video/webm" multiple hidden><button class="btn fit" id="lib-ai">🔎 AI tìm ảnh</button>
        <span class="row" style="gap:6px;flex:1;min-width:240px"><input id="lib-url" type="url" placeholder="Dán link ảnh, GIF hoặc video…" autocomplete="off" style="flex:1"><button class="btn fit" id="lib-link">Lấy về kho</button></span></div>
      <p class="muted" id="lib-status" role="status" style="margin:0"></p>
      <div class="md-tabs md-sub">${chip("kind", "", "Tất cả", all.length)}${["img", "gif", "clip"].map((k) => chip("kind", k, KIND_NAME[k], all.filter((x) => x.kind === k).length)).join("")}</div>
      <div class="md-tabs md-sub">${chip("use", "", "Dùng hay chưa")}${chip("use", "used", "Đang dùng", all.filter(used).length)}${chip("use", "unused", "Chưa dùng ở mục nào", all.filter((x) => !used(x)).length)}</div>
      ${f.use === "unused" && list.length ? `<div class="row" style="gap:8px;align-items:center;margin:6px 0"><button class="btn small primary" id="lib-auto">Tự xếp ${list.length} mục chưa dùng vào mục phù hợp</button><button class="btn small danger" id="lib-del-all">Xoá vĩnh viễn ${list.length} ảnh đang hiện</button><span class="muted">Chỉ những ảnh đang lọc ở dưới (chưa dùng ở mục nào). Ảnh “Của bạn” bị xoá cả file; ảnh có sẵn sẽ không hiện lại nữa.</span></div>` : ""}
      <div class="md-tabs md-sub">${chip("bg", "", "Mọi nền")}${chip("bg", "alpha", "Nền trong suốt", all.filter(isAlpha).length)}${chip("bg", "opaque", "Có nền", all.filter((x) => !isAlpha(x)).length)}</div>
      <div class="md-tabs md-sub">${chip("group", "", "Mọi nguồn")}${LIB_GROUPS.map(([g, n]) => chip("group", g, n, all.filter((x) => x.group === g).length)).join("")}</div>
      <div class="md-grid md-lib" style="margin-top:10px">${list.slice(0, f.shown).map(card).join("") || '<p class="muted">Không có gì ở đây.</p>'}</div>
      ${list.length > f.shown ? `<button class="btn" id="lib-more" style="margin-top:10px">Xem thêm (${list.length - f.shown})</button>` : ""}`,
    wire: () => {
      const v = $v(), st = (t) => { const el = q("#lib-status"); if (el) el.textContent = t; };
      q("#lib-pc").onclick = () => q("#lib-file").click();
      q("#lib-ai").onclick = () => mediaAdder("full", "anh", { libOnly: true, kind: f.kind || "img" });
      q("#lib-file").onchange = (ev) => { const files = [...ev.target.files]; ev.target.value = ""; if (files.length) run(async () => { await libUpload(files, null, st); await drawMedia(); }, `Đã thêm ${files.length} file vào kho.`); };
      q("#lib-link").onclick = () => { const url = q("#lib-url").value.trim(); if (!url) return say("Dán link vào ô bên cạnh.", true); st("Đang lấy file về kho…"); run(async () => { await libFromLink(url); await drawMedia(); }, "Đã lấy về kho."); };
      if (q("#lib-more")) q("#lib-more").onclick = () => { f.shown += 240; drawMedia(); };
      // every file the "unused" filter shows, put into the places that suit it: the theme by where it comes from (the
      // characters, their GIFs and clips to セクシー, the funny pictures to おもしろ, the sleeping clips to まったり), the
      // place by kind and background (a cut-out figure where a figure stands, a full picture where a frame is filled),
      // spread over the places of that theme that have the fewest. The owner's own files say no theme: left to choose.
      if (q("#lib-auto")) q("#lib-auto").onclick = () => {
        const THEME_OF = { waifu: "full", gif: "full", clip: "full", funny: "funny", mood: "calm" };
        const plan = new Map(), skipped = [];
        const size = (t, sl) => mediaList(t, sl).length + (plan.get(`${t}:${sl}`)?.length || 0);
        for (const x of list) {
          const t = THEME_OF[x.group];
          const slots = t ? MEDIA_SLOTS.map(([sl]) => sl).filter((sl) => fits(x, t, sl) && !(t === "full" && sl === "sleep")) : [];
          if (!slots.length) { skipped.push(x); continue; }
          const sl = slots.sort((a, b) => size(t, a) - size(t, b))[0];
          const k = `${t}:${sl}`; if (!plan.has(k)) plan.set(k, []); plan.get(k).push(x);
        }
        if (!plan.size) return void say(skipped.length ? `${skipped.length} mục là ảnh của bạn, chưa biết thuộc theme nào: chọn mục cho từng ảnh ở ô “Thêm vào mục…”.` : "Không có gì để xếp.", true);
        const lines = [...plan].map(([k, xs]) => `• ${placeName(...k.split(":"))}: ${xs.length}`).join("\n");
        sure(`Xếp ${[...plan.values()].reduce((n, xs) => n + xs.length, 0)} mục chưa dùng vào:\n${lines}${skipped.length ? `\n\n${skipped.length} ảnh của bạn chưa rõ theme: để bạn tự chọn.` : ""}\n\nMục nào đang dùng danh sách có sẵn sẽ thành danh sách riêng (giữ các ảnh đang có, thêm ảnh mới). Bỏ ra lúc nào cũng được.`, "Xếp vào mục", false).then((y) => y && run(async () => {
          let n = 0;
          for (const [k, xs] of plan) {
            const [t, sl] = k.split(":"), have = mediaList(t, sl);
            st(`Đang xếp ${++n}/${plan.size}: ${placeName(t, sl)}…`);
            await mediaSave(t, sl, [...have.map(asItem), ...xs.filter((x) => !have.some((h) => h.src === x.src)).map(asItem)]);
          }
          st(""); await drawMedia();
        }, "Đã xếp các mục chưa dùng vào mục phù hợp."));
      };
      // every picture shown by the "unused" filter, deleted for good in one go (asked first, with the count)
      if (q("#lib-del-all")) q("#lib-del-all").onclick = () => sure(`Xoá VĨNH VIỄN ${list.length} ảnh/GIF/video chưa dùng ở mục nào? Ảnh của bạn bị xoá cả file khỏi kho lưu trữ, ảnh có sẵn sẽ không hiện lại. Không lấy lại được.`, `Xoá ${list.length} mục`).then((y) => y && run(async () => {
        let n = 0; for (const x of list) { st(`Đang xoá ${++n}/${list.length}…`); await mediaDel(x.src); }
        st(""); await drawMedia();
      }, `Đã xoá ${list.length} mục chưa dùng.`));
      v.onclick = (ev) => {
        const tabB = ev.target.closest("[data-md-top]"); if (tabB) { H.mediaTab = tabB.dataset.mdTop === "lib" ? "lib" : `${tabB.dataset.mdTop}:anh`; return void drawMedia(); }
        const c = ev.target.closest("[data-lf]"); if (c) { f[c.dataset.lf] = c.dataset.lv; f.shown = 120; return void drawMedia(); }
        const del = ev.target.closest("[data-lib-del]");
        if (del) { const x = list[+del.dataset.libDel], u = use.get(x.src) || [];
          return void sure(`Xoá vĩnh viễn ${KIND_NAME[x.kind].toLowerCase()} này khỏi kho? ${u.length ? `Nó đang dùng ở ${u.length} mục và sẽ bị bỏ khỏi cả ${u.length} mục. ` : ""}${x.group === "own" ? "File cũng bị xoá khỏi kho lưu trữ." : "Ảnh có sẵn này sẽ không hiện lại nữa."} Không lấy lại được.`, "Xoá vĩnh viễn").then((y) => y && run(async () => { await R().fn("mediaDelete", { src: x.src }); await drawMedia(true); }, "Đã xoá khỏi kho.")); }
        const add = ev.target.closest("[data-lib-add]");
        if (add) { const x = list[+add.dataset.libAdd], to = add.closest(".md-card").querySelector(".md-to").value;
          if (!to) return say("Chọn mục ở ô “Thêm vào mục…” trước.", true);
          const [t2, s2] = to.split(":"), there = mediaList(t2, s2);
          if (there.some((y) => y.src === x.src)) return say(`Đã có trong ${placeName(t2, s2)}.`);
          run(async () => { await mediaSave(t2, s2, [asItem(x), ...there]); await drawMedia(); }, `Đã thêm vào ${placeName(t2, s2)}.`); }
      };
    } };
  }

  async function drawMedia(fresh_ = false) {
    const tok = H.tok;
    // the library is read once (about 50 KB) and kept: clicking a tab or a filter no longer reads it all again
    if (fresh_ || !H.mediaAt || Date.now() - H.mediaAt > 600000) { await mediaLoad(); H.mediaAt = Date.now(); }
    if (!fresh(tok) || H.route.page !== "opening") return;
    const top = H.mediaTab === "lib" || !H.mediaTab ? "lib" : "";
    let [theme, slot] = (top ? "full:anh" : H.mediaTab).split(":");
    if (!MEDIA_THEMES.some(([t]) => t === theme)) theme = "full";
    if (!MEDIA_SLOTS.some(([x]) => x === slot)) slot = "anh";
    const head = `<div class="card"><h2>Kho hình theo theme</h2>
      <div class="md-tabs" role="tablist"><button role="tab" data-md-top="lib" aria-selected="${!!top}"><b>📦 Kho tài nguyên</b> <span class="badge">${mediaLibrary().length}</span></button>${MEDIA_THEMES.map(([t, jp, vn]) => `<button role="tab" data-md-top="${t}" aria-selected="${!top && t === theme}"><b lang="ja">${jp}</b> ${vn}</button>`).join("")}</div>`;
    if (top) {
      const L = drawLibrary(tok);
      $v().innerHTML = `${head}${L.html}</div>`;
      pageHead(); L.wire(); hoverPlay(); return;
    }
    const [, , what, kinds] = MEDIA_SLOTS.find((x) => x[0] === slot);
    const list = mediaList(theme, slot), mine = !!mediaOwn(theme, slot);
    const targets = (x) => MEDIA_THEMES.flatMap(([t, jp]) => MEDIA_SLOTS.filter(([sl]) => fits(x, t, sl) && !(t === theme && sl === slot)).map(([sl, name]) => `<option value="${t}:${sl}">${jp} · ${name}</option>`)).join("");
    const card = (x, i) => `<figure class="md-card" data-i="${i}">${thumb(x)}
      <figcaption><span class="row" style="gap:6px;flex-wrap:wrap"><span class="badge">${KIND_NAME[x.kind] || "Ảnh"}</span><span class="badge">${x.src.startsWith("/static/") ? "Có sẵn" : "Của bạn"}</span></span>
        <select class="md-to" aria-label="Chép hoặc chuyển sang"><option value="">Sang mục khác…</option>${targets(x)}</select>
        <span class="md-acts"><button class="btn small" data-copy="${i}" title="Mục kia cũng dùng ảnh này, ở đây vẫn giữ">Chép sang</button><button class="btn small" data-move="${i}" title="Đưa sang mục đã chọn, bỏ khỏi đây">Chuyển</button><button class="btn small" data-drop="${i}" title="Chỉ bỏ khỏi mục này; ảnh vẫn ở trong kho">Bỏ khỏi mục</button>${R().role() === "owner" ? `<button class="btn small danger" data-kill="${i}" title="Xoá hẳn khỏi kho và khỏi mọi mục đang dùng">Xoá vĩnh viễn</button>` : ""}</span></figcaption></figure>`;
    $v().innerHTML = `${head}
      <div class="md-tabs md-sub" role="tablist">${MEDIA_SLOTS.map(([sl, name]) => `<button role="tab" data-md-slot="${sl}" aria-selected="${sl === slot}">${name} <span class="badge">${mediaList(theme, sl).length}</span></button>`).join("")}</div>
      <div class="muted" style="margin:8px 0">${what}. Mục này nhận: ${kinds.map((k) => KIND_NAME[k]).join(", ")}${bgRule(theme, slot) ? ` · <b>chỉ ${BG_NAME[bgRule(theme, slot)]}</b>` : ""}. ${mine ? "Đây là danh sách bạn đã chỉnh." : "Đang dùng danh sách có sẵn của portal; sửa gì ở đây là thành danh sách riêng của bạn."}</div>
      <div class="row" style="margin:10px 0;gap:10px;flex-wrap:wrap;align-items:center">
        <button class="btn primary fit" id="md-add">＋ Thêm vào mục này</button><button class="btn fit" id="md-ai">🔎 AI tìm thêm</button>
        ${mine ? '<button class="btn fit" id="md-reset">Về danh sách có sẵn</button>' : ""}
        ${slot === "opening" || slot === "loading" ? '<button class="btn fit" id="md-try">Xem thử màn hình mở web</button>' : ""}</div>
      <div class="md-grid">${list.map(card).join("") || `<div class="muted" style="padding:14px 0">${slot === "loading" && theme === "full" ? "Trống: màn tải dùng ảnh của nhân vật đang chọn." : slot === "gif" ? "Trống: mỗi nhân vật dùng GIF riêng của mình." : slot === "cutin" ? "Trống: dùng các clip cắt cảnh có sẵn của app. Thêm ảnh nhân vật tách nền vào đây để thay bằng ảnh của bạn." : slot === "nhanvat" ? (theme === "funny" ? "Trống: theme おもしろ dùng ảnh ở mục Ảnh cho mọi nhân vật." : "Trống: dùng dàn nhân vật có sẵn (nút “Đổi nhân vật”). Thêm ảnh vào đây thì mỗi nhân vật nhận một ảnh trong danh sách này.") : "Mục này trống."}</div>`}</div></div>`;
    pageHead(); hoverPlay();
    q("#md-add").onclick = () => mediaAdder(theme, slot);
    q("#md-ai").onclick = () => mediaAdder(theme, slot, { tab: "ai" });
    if (q("#md-try")) q("#md-try").onclick = () => { try { sessionStorage.removeItem("vf-splash-seen"); } catch {} location.reload(); };
    if (q("#md-reset")) q("#md-reset").onclick = () => sure("Bỏ danh sách bạn đã chỉnh ở mục này và dùng lại danh sách có sẵn của portal? Ảnh vẫn ở trong kho.", "Về danh sách có sẵn", false).then((y) => y && run(async () => {
      await R().fn("mediaSet", { theme, slot, reset: true }); delete (H.media[theme] || {})[slot]; await drawMedia(); }, "Đã về danh sách có sẵn."));
    $v().onclick = (ev) => {
      const topB = ev.target.closest("[data-md-top]"); if (topB) { H.mediaTab = topB.dataset.mdTop === "lib" ? "lib" : `${topB.dataset.mdTop}:${slot}`; return void drawMedia(); }
      const tab = ev.target.closest("[data-md-slot]"); if (tab) { H.mediaTab = `${theme}:${tab.dataset.mdSlot}`; return void drawMedia(); }
      const kill = ev.target.closest("[data-kill]");
      if (kill) {   // out of the library for good, and out of every place that uses it
        const x = list[+kill.dataset.kill]; if (!x) return;
        const u = (mediaUsage().get(x.src) || []).length, own = /^https:\/\/firebasestorage\.googleapis\.com\//.test(x.src);
        return void sure(`Xoá VĨNH VIỄN ${KIND_NAME[x.kind].toLowerCase()} này?${u > 1 ? ` Nó đang dùng ở ${u} mục và sẽ bị bỏ khỏi cả ${u} mục.` : ""} ${own ? "File của bạn bị xoá khỏi kho lưu trữ, không lấy lại được." : "Ảnh có sẵn này sẽ không hiện lại ở đâu nữa."}`, "Xoá vĩnh viễn")
          .then((y) => y && run(async () => { await mediaDel(x.src); await drawMedia(); }, "Đã xoá vĩnh viễn."));
      }
      const b = ev.target.closest("[data-copy], [data-move], [data-drop]"); if (!b) return;
      const i = +(b.dataset.copy ?? b.dataset.move ?? b.dataset.drop), x = list[i];
      if (b.dataset.drop !== undefined) return void run(async () => { await mediaSave(theme, slot, list.filter((_, k) => k !== i)); await drawMedia(); }, "Đã bỏ khỏi mục này (vẫn còn trong kho).");
      const to = b.closest(".md-card").querySelector(".md-to").value;
      if (!to) return say("Chọn mục muốn chép hoặc chuyển sang ở ô bên cạnh.", true);
      const [t2, s2] = to.split(":"), there = mediaList(t2, s2);
      run(async () => {
        if (!there.some((y) => y.src === x.src)) await mediaSave(t2, s2, [x, ...there]);
        if (b.dataset.move !== undefined) await mediaSave(theme, slot, list.filter((_, k) => k !== i));
        await drawMedia();
      }, b.dataset.move !== undefined ? `Đã chuyển sang ${placeName(t2, s2)}.` : `Đã chép sang ${placeName(t2, s2)}.`);
    };
  }
  function hoverPlay() {   // a clip plays while the pointer is on it
    const v = $v(), vid = (ev) => ev.target.closest?.(".md-card")?.querySelector("video");
    v.onpointerover = (ev) => { const m = vid(ev); if (m) m.play().catch(() => {}); };
    v.onpointerout = (ev) => { const m = vid(ev); if (m && !m.parentNode.contains(ev.relatedTarget)) m.pause(); };
  }

  // A box with a list of choices (<input list>, the voice of a channel): the browser shows only the choices that match what
  // is in the box, so with a voice chosen there was nothing else to pick. On the way in the box is emptied (the choice stays
  // as its grey hint) and the whole list shows; leaving it without a new choice puts the old one back.
  document.addEventListener("focusin", (ev) => {
    const t = ev.target; if (!(t instanceof HTMLInputElement) || !t.list || !t.value || t.dataset.prev != null) return;
    t.dataset.prev = t.value; t.dataset.hint = t.placeholder; t.placeholder = t.value; t.value = "";
  });
  document.addEventListener("focusout", (ev) => {
    const t = ev.target; if (!(t instanceof HTMLInputElement) || t.dataset.prev == null) return;
    if (!t.value.trim()) t.value = t.dataset.prev;
    t.placeholder = t.dataset.hint || ""; delete t.dataset.prev; delete t.dataset.hint;
  });

  // ---------------------------------------------------------------- each person's picture (functions/people.js avatarSet)
  const meWho = () => (R().role() === "owner" ? "owner" : myKey());
  async function loadAvatars() { H.avatars = (await R().db("GET", `vfav/${encodeURIComponent(R().uid())}`).catch(() => null)) || {}; }
  const avatarOf = (who) => H.avatars?.[who]?.src || "";
  const avatarImg = (who, size = 40, label = "") => {
    const src = avatarOf(who);
    if (src) return `<img class="av-img" src="${e(src)}" alt="${e(label)}" width="${size}" height="${size}" style="width:${size}px;height:${size}px" loading="lazy" decoding="async">`;
    const letter = (label || (who === "owner" ? R().email() : who) || "?").trim()[0]?.toUpperCase() || "?";
    return `<span class="av-img av-none" style="width:${size}px;height:${size}px;font-size:${Math.round(size * 0.45)}px" aria-hidden="true">${e(letter)}</span>`;
  };
  async function avatarPick(who, label) {
    q("#av-pick")?.remove();
    const cast = (window.VFWaifu?.all?.() || []).filter((m) => !m.src && !m.own).slice(0, 120);
    const box = document.createElement("div");
    box.id = "av-pick"; box.className = "av-pick"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", "Ảnh đại diện");
    box.innerHTML = `<div class="av-pick-in"><div class="av-pick-head">${avatarImg(who, 64, label)}<div><b>Ảnh đại diện</b><div class="muted">${e(label)}</div></div><button type="button" class="btn small" data-av-close aria-label="Đóng">✕</button></div>
      <div class="row" style="gap:8px;margin:10px 0"><button type="button" class="btn primary fit" data-av-up>＋ Tải ảnh lên</button>${avatarOf(who) ? '<button type="button" class="btn fit" data-av-rm>Bỏ ảnh</button>' : ""}<input type="file" accept="image/webp,image/png,image/jpeg,image/gif" hidden data-av-file></div>
      <div class="muted" style="margin-bottom:6px">Hoặc chọn một nhân vật có sẵn. Ảnh tải lên: WebP, PNG, JPEG hoặc GIF, tối đa 3 MB.</div>
      <div class="av-grid">${cast.map((m) => `<button type="button" data-av-src="/static/art/waifu/${e(m.id)}.webp" title="${e(m.name || m.id)}"><img src="/static/art/waifu/${e(m.id)}.webp" alt="" loading="lazy" decoding="async"></button>`).join("")}</div></div>`;
    document.body.append(box);
    const close = () => { box.remove(); removeEventListener("keydown", esc); };
    function esc(ev) { if (ev.key === "Escape") close(); }
    addEventListener("keydown", esc);
    const done = async (data) => {
      box.classList.add("busy");
      try { await R().fn("avatarSet", { who, ...data }); await loadAvatars(); close(); drawSide(); if (H.route.page === "admins") await drawAdmins(); say(data.remove ? "Đã bỏ ảnh đại diện." : "Đã đổi ảnh đại diện."); }
      catch (err) { box.classList.remove("busy"); say(err.message || String(err), true); }
    };
    box.onclick = (ev) => {
      if (ev.target === box || ev.target.closest("[data-av-close]")) return void close();
      if (ev.target.closest("[data-av-up]")) return void box.querySelector("[data-av-file]").click();
      if (ev.target.closest("[data-av-rm]")) return void done({ remove: true });
      const b = ev.target.closest("[data-av-src]"); if (b) done({ src: b.dataset.avSrc });
    };
    box.querySelector("[data-av-file]").onchange = (ev) => {
      const f = ev.target.files?.[0]; if (!f) return;
      if (f.size > 3 * 1024 * 1024) return say("Ảnh lớn quá (tối đa 3 MB).", true);
      const fr = new FileReader(); fr.onload = () => done({ data: String(fr.result).split(",")[1] }); fr.onerror = () => say("Không đọc được file.", true); fr.readAsDataURL(f);
    };
    box.querySelector("[data-av-close]").focus();
  }
  document.addEventListener("click", (ev) => { const b = ev.target.closest?.("#side [data-av-pick]"); if (b && H.active) avatarPick(b.dataset.avPick, R().email()); });

  // ---------------------------------------------------------------- sign-ins (functions/people.js sessionLog), read by the owner
  const PROVIDER_NAME = { "google.com": "Google", password: "Email & mật khẩu", emailLink: "Link qua email", phone: "Số điện thoại", "facebook.com": "Facebook", "apple.com": "Apple", "github.com": "GitHub", "microsoft.com": "Microsoft", custom: "Token riêng" };
  function sessionsHtml(who, list, kick) {
    const rows = Object.entries(list || {}).filter(([, x]) => x).sort((a, b) => (b[1].seen || 0) - (a[1].seen || 0));
    if (!rows.length) return '<p class="muted">Chưa có phiên nào được ghi lại. Ghi từ hôm nay, lần tới người này mở portal.</p>';
    const mine = who === meWho();
    return `<div class="ss-list">${rows.map(([sid, x]) => {
      const out = kick && kick > (x.at || 0), live = now() - (x.seen || 0) < 180000 && !out, here = mine && sid.endsWith("-" + devId());
      const where = [x.city, x.region, x.country].filter(Boolean).filter((v, i, a) => a.indexOf(v) === i).join(", ");
      const ips = Object.values(x.ips || {}).filter((v) => v && v !== "-" && v !== x.ip);
      return `<div class="ss-row${live ? " live" : ""}">
        <div class="ss-dev"><span class="ss-ico" aria-hidden="true">${x.mobile ? "📱" : "💻"}</span><div class="ss-name"><b>${e([x.model, x.os].filter(Boolean).join(" · ") || "Thiết bị không rõ")}</b><div class="muted">${e(x.browser || "")}${x.app ? " · app đã cài" : ""}${x.screen ? ` · màn ${e(x.screen)}` : ""}</div></div>
          <span class="badge ${live ? "ok" : out ? "bad" : ""}">${live ? "● Đang online" : out ? "Đã bị buộc đăng xuất" : "Offline"}</span>${here ? '<span class="badge">Thiết bị này</span>' : ""}</div>
        <dl class="ss-kv">
          <dt>Đăng nhập bằng</dt><dd>${e(PROVIDER_NAME[x.provider] || x.provider || "?")}${x.email ? ` · ${e(x.email)}` : ""}</dd>
          <dt>Online lần cuối</dt><dd><b>${x.seen ? new Date(x.seen).toLocaleString("vi-VN") : "?"}</b> (${ago(x.seen)})</dd>
          <dt>Đăng nhập lúc</dt><dd>${x.at ? new Date(x.at).toLocaleString("vi-VN") : "?"}</dd>
          <dt>IP</dt><dd><code>${e(x.ip || "?")}</code>${ips.length ? ` <span class="muted">(trước đó: ${ips.map((v) => `<code>${e(v)}</code>`).join(", ")})</span>` : ""}</dd>
          <dt>Ở đâu</dt><dd>${e(where || "Không rõ")}${x.isp ? ` <span class="muted">· ${e(x.isp)}</span>` : ""}${x.tz ? ` <span class="muted">· giờ ${e(x.tz)}</span>` : ""}</dd>
        </dl>${x.ua ? `<details class="ss-ua"><summary>Chuỗi trình duyệt</summary><code>${e(x.ua)}</code></details>` : ""}</div>`;
    }).join("")}</div><p class="muted" style="font-size:12px">Vị trí đoán theo IP: thường đúng tới tỉnh/thành, có thể lệch. Giữ 40 phiên gần nhất mỗi người.</p>`;
  }

  const gameRecord = (games, k) => {
    if (!games) return "";
    const every = Object.values(games[k] || {}).filter(Boolean);
    const chars = every.filter((g) => g.mode === "char"), picks = every.filter((g) => g.mode === "pick" || g.mode === "unlock");
    const name = (id) => (window.VFWaifu?.all?.() || []).find((m) => m.id === id)?.name || id;
    const top = (list, key, label) => { const n = {}; list.forEach((g) => { if (g[key]) n[g[key]] = (n[g[key]] || 0) + 1; }); return Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([v, c]) => `${e(label(v))} ×${c}`).join(" · "); };
    const lastChar = chars.sort((a, b) => (b.at || 0) - (a.at || 0))[0];
    const pickLine = picks.length || chars.length ? `<div class="gt-stats"><span class="badge">Tự chọn: ${picks.length} lần${picks.length ? ` · ${top(picks, "theme", (t) => GATE_THEMES.find((x) => x.id === t)?.jp || t)}` : ""}</span>${chars.length ? `<span class="badge">Nhân vật chính: ${e(name(lastChar.char))} (đổi lúc ${new Date(lastChar.at).toLocaleString("vi-VN")}) · đã chọn ${top(chars, "char", name)}</span>` : ""}</div>` : "";
    const all = every.filter((g) => g.mode !== "char" && g.mode !== "pick"), w = all.filter((g) => g.won).length, l = all.length - w, gave = all.filter((g) => g.mode === "giveup").length;
    if (!all.length) return pickLine + '<div class="gt-stats"><span class="muted">Xác thực robot: chưa chơi</span></div>';
    const pct = (n) => `${Math.round((n / all.length) * 100)}%`;
    const looks = GATE_THEMES.map((t) => { const n = all.filter((g) => g.theme === t.id).length; return `<span class="gt-stat t-${t.id}" title="${e(t.vn)}"><b lang="ja">${t.jp}</b> ${n} · ${pct(n)}</span>`; }).join("");
    return pickLine + `<div class="gt-stats"><span class="badge ${w ? "ok" : ""}" title="Màn xác thực robot lúc vào portal">Xác thực robot: thắng ${w} · thua ${l} (${pct(w)})${gave ? ` · chịu thua ${gave}` : ""}</span><div class="gt-looks">${looks}</div></div>`;
  };

  // Trò chơi & theme (Admin tổng): how everyone comes in each day, the rules of the day's theme, and each person's theme now,
  // its cool-down, and what they chose and played
  async function drawGames() {
    const uid = encodeURIComponent(R().uid()), tok = H.tok;
    const [list, games, cfg, last] = await Promise.all([R().db("GET", `vfm/${uid}`), R().db("GET", `vfgate/${uid}`).catch(() => null), R().db("GET", `vfgatecfg/${uid}`).catch(() => null), R().db("GET", `vfgatelast/${uid}`).catch(() => null)]);
    await loadAvatars();
    if (!fresh(tok) || H.route.page !== "games") return;
    const gateMode = (cfg || {}).mode || "pick", people = [["owner", R().email(), "Admin tổng"], ...Object.entries(list || {}).filter(([, m]) => m && m.email).sort((a, b) => (a[1].at || 0) - (b[1].at || 0)).map(([k, m]) => [k, m.email, "Quản trị kênh"])];
    const tm = (t) => new Date(t).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
    const theme = (id) => GATE_THEMES.find((x) => x.id === id);
    const nowTheme = (k) => {
      const l = (last || {})[k];
      if (!l?.theme) return '<span class="muted">Chưa chọn lần nào</span>';
      const t = theme(l.theme), until = +l.until || 0, name = `<b lang="ja" class="gm-th t-${e(l.theme)}">${t?.jp || e(l.theme)}</b> <span class="muted">${e(t?.vn || "")}</span>`;
      if (!until) return `${name}<div class="muted">chọn ngày ${e(l.day || "")}</div>`;
      if (now() < until) return `${name}<div><span class="badge ok">Đang dùng</span> <span class="muted">tới ${tm(until)} (còn ${Math.ceil((until - now()) / 3600000)} giờ)</span></div>`;
      if (C.cool && now() < until + C.cool * 3600000) return `${name}<div><span class="badge warn">🔑 封印中 · hồi chiêu</span> <span class="muted">mở lại lúc ${tm(until + C.cool * 3600000)}</span></div>`;
      return `${name}<div class="muted">hết hạn ${tm(until)} · đã hết hồi chiêu</div>`;
    };
    const C = gateCfgOf(cfg);
    const at = (h) => { const d = Math.floor(h / 24), hh = h % 24; return `${hh}:00 ${["hôm nay", "ngày mai", "ngày kia"][d] || `sau ${d} ngày`}`; };   // an hour of the example, from today's midnight
    const sw = (k, label, hint) => `<label class="gm-sw"><input type="checkbox" data-gc="${k}" ${C[k] ? "checked" : ""}><span class="gm-tog" aria-hidden="true"></span><span><b>${label}</b><small class="muted">${hint}</small></span></label>`;
    const nb = (k, label, min, max, hint) => `<label class="gm-num"><span><b>${label}</b><small class="muted">${hint}</small></span><span class="gm-in"><input type="number" data-gn="${k}" min="${min}" max="${max}" step="1" value="${C[k]}"> giờ</span></label>`;
    $v().innerHTML = `<div class="card"><h2>Cách vào portal mỗi ngày</h2>
        <div class="muted" style="margin-bottom:10px">Áp dụng từ lần vào portal tiếp theo của mỗi người. Mỗi thay đổi được lưu ngay.</div>
        <div class="gm-set">
          ${sw("on", "Hỏi chọn theme khi vào portal", "Tắt: không hiện bảng chọn theme, ai cũng vào thẳng và giữ giao diện đang dùng.")}
          <label class="gm-num"><span><b>Cách chọn</b><small class="muted">Chọn luôn, hoặc phải chơi xác thực robot trước (thắng thì chọn, thua thì bốc thăm).</small></span><select id="ad-gate" style="max-width:320px"><option value="pick" ${C.mode === "pick" ? "selected" : ""}>Chọn theme luôn (mặc định)</option><option value="game" ${C.mode === "game" ? "selected" : ""}>Trò chơi xác thực robot trước</option></select></label>
          ${sw("skip", "Cho phép bỏ qua", "Bật: bảng chọn có nút “Bỏ qua” (và phím Esc), vào portal không cần chọn theme.")}
          ${nb("hold", "Một theme dùng tối đa", 1, 168, "Hết hạn thì bảng chọn hiện lại (1–168 giờ).")}
          ${nb("cool", "Hồi chiêu sau khi hết hạn", 0, 72, "Theme vừa hết hạn bị niêm phong 🔑 封印中 trong chừng ấy giờ. 0 = không hồi chiêu.")}
          ${sw("unlock", "Qua trò chơi để mở theme đang hồi chiêu", "Tắt: theme đang hồi chiêu không mở sớm được, phải chờ hết giờ.")}
          ${sw("keep", "Vào lại giữa chừng không làm theme dùng lâu hơn", `Khi một người đăng nhập lại (máy khác, trình duyệt khác) mà chọn lại đúng theme đang dùng. Ví dụ (một theme dùng ${C.hold} giờ): chọn セクシー lúc 8:00 hôm nay, hạn tới ${at(8 + C.hold)}. Cùng ngày, 15:00 vào lại trên điện thoại và chọn セクシー. <b>Bật:</b> vẫn hết hạn lúc ${at(8 + C.hold)}. <b>Tắt:</b> hạn tính lại từ 15:00, tới ${at(15 + C.hold)}, nên theme dùng được lâu hơn.`)}
        </div></div>
      <div class="card"><h2>Theme và trò chơi của từng người</h2>
        <div class="ad-list">${people.map(([k, mail, role]) => `<article class="ad-card"><div class="ad-top">${avatarImg(k, 44, mail)}<div class="ad-id"><b data-raw>${e(String(mail).split("@")[0])}</b><small class="muted">${role}</small></div></div>
          <div class="ad-sec">Theme hiện tại</div><div class="gm-now">${nowTheme(k)}</div>
          <div class="ad-sec">Lựa chọn và trò chơi</div><div class="gm-rec">${gameRecord(games || {}, k)}</div></article>`).join("")}</div></div>`;
    pageHead();
    const save = (patch, msg) => run(async () => { Object.assign(C, patch); await R().db("PUT", `vfgatecfg/${uid}`, { ...C }); GC = gateCfgOf(C); }, msg);
    q("#ad-gate").addEventListener("change", (ev) => save({ mode: ev.target.value }, ev.target.value === "pick" ? "Từ lần vào sau: chọn theme luôn, không chơi." : "Từ lần vào sau: trò chơi xác thực robot."));
    $v().onchange = (ev) => {
      const b = ev.target.closest("[data-gc]"), n = ev.target.closest("[data-gn]");
      if (b) save({ [b.dataset.gc]: b.checked }, b.checked ? "Đã bật." : "Đã tắt.");
      if (n) { const v = Math.round(+n.value); if (!Number.isFinite(v) || v < +n.min || v > +n.max) { n.value = C[n.dataset.gn]; return say(`Nhập số từ ${n.min} tới ${n.max}.`, true); } save({ [n.dataset.gn]: v }, "Đã lưu."); }
    };
  }
  // ---- "Giọng của tôi": the owner's own voice, one recording per feeling, read by VoxCPM2 on the machines.
  // The zip is opened and checked here in the browser (nothing is sent anywhere before the owner approves the
  // table); then the voice is written ONCE to the database (vfv/<uid>/<name>, in parts), and each machine fetches
  // it once (it compares hashes first, see app/myvoice.py). Never through Storage.
  const MV = {
    EMOS: ["ke_thuong", "buon", "so_hai", "cang_thang", "vui", "diu_dang", "gian", "thi_tham", "khoc"],
    LABEL: { ke_thuong: "Kể thường", buon: "Buồn", so_hai: "Sợ hãi", cang_thang: "Căng thẳng", vui: "Vui", diu_dang: "Dịu dàng", gian: "Giận", thi_tham: "Thì thầm", khoc: "Khóc" },
    AUDIO: [".mp3", ".wav", ".m4a", ".flac"], MAX: 30 * 1024 * 1024, MIN_S: 5, MAX_S: 30, CLIP_DB: -0.5, PART: 512 * 1024,
    NAME: /^[a-z0-9_-]{1,40}$/,
    path: (p = "") => `vfv/${encodeURIComponent(R().uid())}${p ? "/" + p : ""}`,
    index: async () => (await R().db("GET", MV.path("_i"))) || {},
    ext: (n) => { const m = /\.[^./]+$/.exec(n); return m ? m[0].toLowerCase() : ""; },
    stem: (n) => n.replace(/\.[^./]+$/, ""),
    emotionOf(name) {
      const s = MV.stem(name).toLowerCase().replace(/[-\s]/g, "_");
      return [...MV.EMOS].sort((a, b) => b.length - a.length).find((k) => s === k || s.endsWith("_" + k)) || "";
    },
    async hash(buf) { return [...new Uint8Array(await crypto.subtle.digest("SHA-256", buf))].map((b) => b.toString(16).padStart(2, "0")).join(""); },
    async voiceHash(files) {  // the same as myvoice.voice_hash on the machines
      const s = Object.keys(files).sort().map((k) => `${k}|${files[k].hash}|${files[k].text}`).join("\n");
      return MV.hash(new TextEncoder().encode(s));
    },
    text(bytes) {
      const b = new Uint8Array(bytes), le = b[0] === 0xff && b[1] === 0xfe, be = b[0] === 0xfe && b[1] === 0xff;
      try { return new TextDecoder(le ? "utf-16le" : be ? "utf-16be" : "utf-8", { fatal: true }).decode(b).replace(/\s+/g, " ").trim(); }
      catch { throw new Error("không đọc được chữ (hãy lưu file .txt dạng UTF-8)"); }
    },
    // the files of a zip: only at its top (or the top of its one folder), no path that climbs out, 30 MB at most
    async unzip(buf) {
      if (buf.byteLength > MV.MAX) throw new Error(`File zip ${(buf.byteLength / 1e6).toFixed(1)} MB, tối đa 30 MB.`);
      const v = new DataView(buf), u8 = new Uint8Array(buf);
      let end = -1;
      for (let i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) if (v.getUint32(i, true) === 0x06054b50) { end = i; break; }
      if (end < 0) throw new Error("Đây không phải file zip hợp lệ.");
      const count = v.getUint16(end + 10, true);
      let p = v.getUint32(end + 16, true);
      const all = [], skipped = [];
      for (let k = 0; k < count; k++) {
        if (p + 46 > buf.byteLength || v.getUint32(p, true) !== 0x02014b50) throw new Error("File zip bị hỏng.");
        const flags = v.getUint16(p + 8, true), method = v.getUint16(p + 10, true), csize = v.getUint32(p + 20, true), usize = v.getUint32(p + 24, true);
        const nlen = v.getUint16(p + 28, true), xlen = v.getUint16(p + 30, true), clen = v.getUint16(p + 32, true), off = v.getUint32(p + 42, true);
        const raw = new TextDecoder("utf-8").decode(u8.subarray(p + 46, p + 46 + nlen)), name = raw.replace(/\\/g, "/");
        p += 46 + nlen + xlen + clen;
        const base = name.split("/").pop();
        if (name.endsWith("/") || name.startsWith("__MACOSX/") || base.startsWith("._") || [".DS_Store", "Thumbs.db"].includes(base)) continue;
        const parts = name.split("/").filter(Boolean);
        if (!parts.length || name.startsWith("/") || parts.includes("..") || /^[A-Za-z]:/.test(parts[0])) { skipped.push(`${raw}: đường dẫn lạ, bỏ qua`); continue; }
        if (flags & 1) { skipped.push(`${raw}: file có mật khẩu, bỏ qua`); continue; }
        all.push({ parts, method, csize, usize, off });
      }
      const tops = new Set(all.map((f) => f.parts.slice(0, -1).join("/")));
      const root = tops.has("") || tops.size !== 1 ? "" : [...tops][0];
      let total = 0;
      const out = [];
      for (const f of all) {
        if (f.parts.slice(0, -1).join("/") !== root || root.includes("/")) { skipped.push(`${f.parts.join("/")}: nằm trong thư mục con, bỏ qua`); continue; }
        const name = f.parts[f.parts.length - 1], ext = MV.ext(name);
        if (!MV.AUDIO.includes(ext) && ext !== ".txt") { skipped.push(`${name}: không phải file âm thanh hay .txt, bỏ qua`); continue; }
        if (v.getUint32(f.off, true) !== 0x04034b50) throw new Error("File zip bị hỏng.");
        const start = f.off + 30 + v.getUint16(f.off + 26, true) + v.getUint16(f.off + 28, true), packed = u8.subarray(start, start + f.csize);
        let data;
        if (f.method === 0) data = packed.slice();
        else if (f.method === 8) {  // read with a limit: the sizes written in a zip can lie
          const rd = new Blob([packed]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader(), bits = [];
          let n = 0;
          for (;;) { const { done, value } = await rd.read(); if (done) break; n += value.length; if (total + n > MV.MAX) { rd.cancel(); throw new Error("Giải nén ra quá 30 MB."); } bits.push(value); }
          data = new Uint8Array(n); let at = 0; for (const b of bits) { data.set(b, at); at += b.length; }
        } else { skipped.push(`${name}: kiểu nén không hỗ trợ, bỏ qua`); continue; }
        total += data.length;
        if (total > MV.MAX) throw new Error("Giải nén ra quá 30 MB.");
        out.push({ name, ext, data });
      }
      return { files: out, skipped };
    },
    async measure(data) {  // seconds and the loudest peak (dB), as the browser decodes it
      const ctx = MV.ctx || (MV.ctx = new (window.AudioContext || window.webkitAudioContext)());
      const a = await ctx.decodeAudioData(data.slice().buffer);
      let peak = 0;
      for (let c = 0; c < a.numberOfChannels; c++) { const d = a.getChannelData(c); for (let i = 0; i < d.length; i++) { const x = d[i] < 0 ? -d[i] : d[i]; if (x > peak) peak = x; } }
      return { dur: Math.round(a.duration * 100) / 100, peak: peak > 0 ? Math.round(200 * Math.log10(peak)) / 10 : -99 };
    },
    // the zip checked file by file, as the machines check it (app/myvoice.py read_zip)
    async check(buf) {
      const { files, skipped } = await MV.unzip(buf), texts = {}, rows = [], seen = {};
      for (const f of files) if (f.ext === ".txt") texts[MV.stem(f.name).toLowerCase()] = f.data;
      const audios = files.filter((f) => f.ext !== ".txt").sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
      for (const f of audios) {
        const st = MV.stem(f.name).toLowerCase(), emo = MV.emotionOf(f.name), r = { file: f.name, ext: f.ext, emotion: emo, text: "", dur: 0, peak: 0, size: f.data.length, data: f.data, problems: [] };
        r.hash = await MV.hash(f.data);
        if (!emo) r.problems.push("tên file không kết thúc bằng một cảm xúc (" + MV.EMOS.join(", ") + ")");
        else if (seen[emo]) r.problems.push(`trùng cảm xúc với ${seen[emo]}`);
        else seen[emo] = f.name;
        if (!(st in texts)) r.problems.push(`thiếu file lời ${MV.stem(f.name)}.txt`);
        else { try { r.text = MV.text(texts[st]); if (!r.text) r.problems.push("file .txt trống"); else if (r.text.length > 2000) r.problems.push("lời dài quá 2000 ký tự"); } catch (err) { r.problems.push(err.message); } delete texts[st]; }
        try {
          Object.assign(r, await MV.measure(f.data));
          if (r.dur < MV.MIN_S) r.problems.push(`ngắn quá (${r.dur.toFixed(1)} s, cần ít nhất 5 s)`);
          else if (r.dur > MV.MAX_S) r.problems.push(`dài quá (${r.dur.toFixed(1)} s, tối đa 30 s)`);
          if (r.peak >= MV.CLIP_DB) r.problems.push(`bị rè: đỉnh ${r.peak.toFixed(1)} dB chạm trần (cần dưới -0,5 dB, thu nhỏ âm lượng lại)`);
        } catch { r.problems.push("không đọc được âm thanh"); }
        r.ok = !r.problems.length;
        r.url = URL.createObjectURL(new Blob([f.data], { type: { ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".flac": "audio/flac" }[f.ext] }));
        rows.push(r);
      }
      for (const st of Object.keys(texts)) skipped.push(`${st}.txt: không có file âm thanh cùng tên, bỏ qua`);
      const problems = [];
      if (!audios.length) problems.push("Trong zip không có file âm thanh nào (.mp3, .wav, .m4a, .flac) ở cấp gốc.");
      else if (!rows.some((r) => r.ok && r.emotion === "ke_thuong")) problems.push("Bắt buộc có một file kể thường hợp lệ (tên kết thúc bằng _ke_thuong, kèm .txt).");
      return { ok: !problems.length, problems, skipped, files: rows };
    },
    b64(u8) { let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); },
    // the recording's file in Storage (the database keeps only the manifest and the index: a few KB a voice)
    file: (name, r) => `vf/${R().uid()}/voices/${name}/${r.emotion}-${r.hash.slice(0, 16)}${r.ext}`,
    TYPE: { ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".flac": "audio/flac" },
    // written once: the recordings to Storage, then the manifest, then the index entry the machines look at (last, so
    // a machine never sees a voice half-written); the files of the voice's earlier version that are not used any more go
    async upload(name, gender, age, report, progress) {
      const rows = report.files.filter((r) => r.ok), files = {};
      for (const r of rows) files[r.emotion] = { ext: r.ext, orig: r.file, text: r.text, dur: r.dur, peak: r.peak, size: r.size, hash: r.hash, path: MV.file(name, r) };
      const hash = await MV.voiceHash(files), total = rows.reduce((n, r) => n + r.size, 0);
      const before = (await R().db("GET", MV.path(`${name}/m`)).catch(() => null))?.files || {};
      let sent = 0;
      for (const r of rows) {
        await R().storagePut(files[r.emotion].path, r.data, MV.TYPE[r.ext]);
        sent += r.size; progress?.(sent / total);
      }
      const at = Date.now();
      await R().db("DELETE", MV.path(name));   // (and the recordings of a voice saved before, kept in the database)
      await R().db("PUT", MV.path(`${name}/m`), { name, gender, age, hash, at, files });
      await R().db("PUT", MV.path(`_i/${name}`), { hash, at, gender, age, emos: Object.keys(files).join(","), size: total });
      const keep = new Set(Object.values(files).map((f) => f.path));
      for (const f of Object.values(before)) if (f.path && !keep.has(f.path)) await R().storageDel(f.path).catch(() => {});
      return hash;
    },
    async remove(name) {
      const m = await R().db("GET", MV.path(`${name}/m`)).catch(() => null);
      await R().db("DELETE", MV.path(`_i/${name}`)); await R().db("DELETE", MV.path(name));
      for (const f of Object.values(m?.files || {})) if (f.path) await R().storageDel(f.path).catch(() => {});
    },
    // for the channel's voice list when the engine is VoxCPM2: straight from the index, no machine needed
    async list() { return Object.entries(await MV.index()).sort().map(([id, v]) => ({ id, name: `${id} (${String(v.emos || "").split(",").filter(Boolean).length} cảm xúc)` })); },
  };
  async function drawVoices() {
    const tok = H.tok, idx = await MV.index();
    if (!fresh(tok) || H.route.page !== "voices") return;
    const GEN = { "": "Không rõ", male: "Nam", female: "Nữ" }, AGE = { "": "Không rõ", child: "Trẻ con", young: "Trẻ", adult: "Trung niên", old: "Già" };
    const has = (name, h) => machines().filter((id) => H.workers[id]?.caps?.myvoices?.[name] === String(h || "").slice(0, 12));
    const vrow = ([n, v]) => { const on = has(n, v.hash), emos = String(v.emos || "").split(",").filter(Boolean);
      return `<tr><td><b>${e(n)}</b><div class="muted">${e(GEN[v.gender] || "")}${v.age ? " · " + e(AGE[v.age] || "") : ""}</div></td>
        <td>${emos.map((k) => `<span class="ad-chip">${e(MV.LABEL[k] || k)}</span>`).join(" ")}</td>
        <td class="muted">${ago(v.at)}${v.size ? ` · ${(v.size / 1e6).toFixed(1)} MB` : ""}</td>
        <td>${on.length ? on.map((id) => `<span class="badge ok">${e(wname(id))}</span>`).join(" ") : '<span class="muted">chưa máy nào nhận (máy nhận trong ~10 phút khi bật)</span>'}</td>
        <td><button class="btn small danger" data-mv-rm="${e(n)}">Xoá</button></td></tr>`; };
    $v().innerHTML = `<div class="card"><h2>Giọng của tôi</h2>
      <p class="muted">Bộ giọng mẫu của bạn, mỗi cảm xúc một đoạn thu. Đọc bằng engine <b>VoxCPM2</b> trên máy đã cài nó (trang Máy → Cài đặt). Mỗi câu trong video dùng đoạn thu đúng cảm xúc đạo diễn gắn cho câu đó; cảm xúc nào không có đoạn thu thì dùng đoạn kể thường.</p>
      ${Object.keys(idx).length ? `<div class="table-wrap"><table><thead><tr><th>Giọng</th><th>Cảm xúc</th><th>Cập nhật</th><th>Máy đã nhận</th><th></th></tr></thead><tbody>${Object.entries(idx).sort().map(vrow).join("")}</tbody></table></div>` : '<div class="muted">Chưa có giọng nào.</div>'}
      </div>
      <div class="card"><h2>Tải bộ giọng mới</h2>
      <div class="muted" style="margin-bottom:8px">File zip gồm các file âm thanh (.mp3, .wav, .m4a, .flac) dài 5–30 giây, mỗi file kèm một file .txt cùng tên ghi <b>đúng</b> lời nói trong đó. Cảm xúc lấy từ đuôi tên file: ${MV.EMOS.map((k) => `<code>_${k}</code>`).join(", ")}. Bắt buộc có <code>_ke_thuong</code>. Ví dụ: <code>nam_ke_thuong.mp3</code> + <code>nam_ke_thuong.txt</code>, <code>nam_buon.mp3</code> + <code>nam_buon.txt</code>.</div>
      <div class="row" style="gap:10px;align-items:end;flex-wrap:wrap">
        <div style="max-width:220px"><label for="mv-name">Tên giọng</label><input id="mv-name" placeholder="anh_nam" maxlength="40" autocomplete="off"></div>
        <div style="max-width:150px"><label for="mv-gender">Giới tính</label><select id="mv-gender">${Object.entries(GEN).map(([k, t]) => `<option value="${k}">${t}</option>`).join("")}</select></div>
        <div style="max-width:150px"><label for="mv-age">Tuổi</label><select id="mv-age">${Object.entries(AGE).map(([k, t]) => `<option value="${k}">${t}</option>`).join("")}</select></div>
        <div style="max-width:320px"><label for="mv-zip">File zip (tối đa 30 MB)</label><input id="mv-zip" type="file" accept=".zip,application/zip"></div>
      </div>
      <div id="mv-report" style="margin-top:12px"></div></div>`;
    pageHead();
    let report = null;
    const draw = () => {
      const box = q("#mv-report");
      if (!report) { box.innerHTML = ""; return; }
      const good = report.files.filter((r) => r.ok);
      box.innerHTML = `${report.problems.map((p) => `<div class="note warn" role="alert">${e(p)}</div>`).join("")}
        <div class="table-wrap"><table id="mv-table"><thead><tr><th>File</th><th>Cảm xúc</th><th>Kết quả</th><th>Độ dài</th><th>Đỉnh</th><th>Lời</th><th>Nghe thử</th></tr></thead><tbody>
        ${report.files.map((r) => `<tr class="${r.ok ? "" : "mv-bad"}"><td>${e(r.file)}</td><td style="white-space:nowrap">${e(MV.LABEL[r.emotion] || "—")}</td>
          <td style="min-width:180px">${r.ok ? '<span class="badge ok">Dùng được</span>' : r.problems.map((p) => `<div class="badge bad" style="white-space:normal;margin:2px 0">${e(p)}</div>`).join("")}</td>
          <td style="white-space:nowrap">${r.dur ? r.dur.toFixed(1) + " s" : "—"}</td><td style="white-space:nowrap">${r.dur ? r.peak.toFixed(1) + " dB" : "—"}</td>
          <td style="min-width:200px;max-width:340px">${e(r.text || "—")}</td><td><audio controls preload="none" src="${r.url}" style="width:200px;height:34px"></audio></td></tr>`).join("")}
        </tbody></table></div>
        ${report.skipped.length ? `<details style="margin-top:8px"><summary>${report.skipped.length} file bị bỏ qua</summary><ul>${report.skipped.map((s) => `<li>${e(s)}</li>`).join("")}</ul></details>` : ""}
        <div class="row" style="gap:10px;margin-top:12px;align-items:center"><button class="btn primary fit" id="mv-save" ${report.ok ? "" : "disabled"}>Lưu giọng (${good.length} cảm xúc)</button>
        <span class="muted" id="mv-prog">${report.ok && good.length < report.files.length ? `${report.files.length - good.length} file lỗi sẽ không được lưu.` : ""}</span></div>`;
    };
    q("#mv-zip").onchange = async (ev) => {
      const f = ev.target.files?.[0];
      report?.files.forEach((r) => URL.revokeObjectURL(r.url)); report = null; draw();
      if (!f) return;
      q("#mv-report").innerHTML = '<div class="muted">Đang mở và kiểm tra từng file…</div>';
      if (!q("#mv-name").value.trim()) q("#mv-name").value = slug(f.name.replace(/\.zip$/i, "")).replace(/-/g, "_").slice(0, 40);
      try { report = await MV.check(await f.arrayBuffer()); draw(); }
      catch (err) { q("#mv-report").innerHTML = `<div class="note warn" role="alert">${e(err.message || String(err))}</div>`; }
    };
    $v().onclick = async (ev) => {
      const rm = ev.target.closest("[data-mv-rm]");
      if (rm) {
        const n = rm.dataset.mvRm;
        if (!(await sure(`Xoá giọng "${n}" khỏi portal? Các máy sẽ tự xoá bản của chúng ở lần đồng bộ sau. Kênh nào đang dùng giọng này sẽ không đọc được nữa.`, "Xoá giọng"))) return;
        return run(async () => { await MV.remove(n); drawVoices(); }, `Đã xoá giọng ${n}.`);
      }
      if (ev.target.closest("#mv-save")) {
        const name = q("#mv-name").value.trim().toLowerCase();
        if (!MV.NAME.test(name)) return say("Tên giọng chỉ gồm chữ thường không dấu, số, _ và - (tối đa 40 ký tự), ví dụ anh_nam.", true);
        if (idx[name] && !(await sure(`Đã có giọng "${name}". Thay bằng bộ mới này? Các máy sẽ nhận lại những file đã đổi.`, "Thay giọng", false))) return;
        return run(async () => {
          const pr = q("#mv-prog");
          await MV.upload(name, q("#mv-gender").value, q("#mv-age").value, report, (x) => { if (pr) pr.textContent = `Đang tải lên ${Math.round(x * 100)}%…`; });
          report.files.forEach((r) => URL.revokeObjectURL(r.url)); report = null;
          await drawVoices();
        }, `Đã lưu giọng ${name}. Các máy đang bật sẽ nhận về trong khoảng 10 phút.`);
      }
    };
  }
  async function drawAdmins() {
    const owner = R().role() === "owner", uid = encodeURIComponent(R().uid()), tok = H.tok;
    // a list that cannot be read is an error to show (render() does, with "Thử lại"), not "nobody but the owner"
    // read side by side (one after another they added up past the wait on a phone); the list is the page, given 25 s,
    // the rest only adds to it and a slow one is left out
    const extra = (path) => (owner ? R().db("GET", path, undefined, 15000).catch(() => null) : Promise.resolve(null));
    const [members, kick0, seen0, sess0] = await Promise.all([R().db("GET", `vfm/${uid}`, undefined, 25000), extra(`vfkick/${uid}`), extra(`vfseen/${uid}`), extra(`vfsess/${uid}`), loadAvatars()]);
    const list = Object.entries(members || {}).filter(([, m]) => m && m.email).sort((a, b) => (a[1].at || 0) - (b[1].at || 0));
    const kicks = kick0 || {}, seens = seen0 || {}, sess = sess0 || {};
    H.ssOpen = H.ssOpen || {};
    const sessBox = (k) => {
      if (!owner) return "";
      const all = Object.values(sess[k] || {}).filter(Boolean), live = all.filter((x) => now() - (x.seen || 0) < 180000 && !(kicks[k] && kicks[k] > (x.at || 0))).length;
      return `<div class="ss-wrap"><button type="button" class="btn small" data-ss="${e(k)}" aria-expanded="${!!H.ssOpen[k]}">${H.ssOpen[k] ? "▾" : "▸"} Phiên đăng nhập (${all.length}${live ? ` · ${live} đang online` : ""})</button>${H.ssOpen[k] ? sessionsHtml(k, sess[k], kicks[k]) : ""}</div>`;
    };
    const avBtn = (k, label) => `<button type="button" class="av-btn" data-av="${e(k)}" data-av-label="${e(label)}" title="Đổi ảnh đại diện">${avatarImg(k, 48, label)}<span>Đổi ảnh</span></button>`;
    const state = (k, v) => {
      if (!v) return ["", "Chưa có ghi nhận"];
      if (kicks[k] && kicks[k] > v.login) return ["bad", v.seen > kicks[k] + 60000 ? "Đã bị buộc đăng xuất · trang cũ còn mở, chưa đăng nhập lại" : "Đã bị buộc đăng xuất"];
      if (v.out && v.out >= v.seen - 5000) return ["", "Đã đăng xuất"];
      return now() - v.seen < 150000 ? ["ok", "● Đang online"] : ["", "Offline"];
    };
    // the face and the look someone is using, as their page last said
    const usesOf = (v) => { if (!v || (!v.ui && !v.look)) return "";
      const t = lookName(v);
      return `<span class="ad-chip">${v.ui === "simple" ? "Đơn giản" : "Chuyên gia"}</span>${t ? `<span class="ad-chip">${icon("palette", "ic")} ${e(t)}</span>` : ""}`; };
    const nameOf = (mail) => e(String(mail || "").split("@")[0]);
    const lastIn = (k) => {
      if (!owner) return "";
      const v = seens[k], [cls, label] = state(k, v);
      return `<div class="ad-seen"><span class="badge ${cls}">${label}</span>${v ? `<small class="muted">${cls === "ok" ? `vào từ ${ago(v.login)}` : `thấy lần cuối ${ago(v.seen)}`} · đăng nhập ${new Date(v.login).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" })}</small>` : ""}</div>`;
    };   // when the owner last signed each one out
    if (!fresh(tok) || H.route.page !== "admins") return;  // the user went elsewhere while this was loading
    $v().innerHTML = `<div class="card"><h2>Người quản trị</h2>
      ${owner ? `<div class="muted" style="margin:4px 0 10px">Cách vào portal, theme từng người đang dùng và kết quả trò chơi: ở trang <a href="${href("games")}">Trò chơi &amp; theme</a>.</div>` : ""}
      <div class="boss-card" aria-label="Admin tổng"><img src="/static/art/boss/lust.webp" alt="" width="720" height="998" decoding="async"><span class="boss-tag"><i>ボス</i><b>BOSS</b></span></div>
      <div class="ad-list">
        ${owner ? `<article class="ad-card"><div class="ad-top">${avBtn("owner", R().email())}<div class="ad-id"><b data-raw>${nameOf(R().email())}</b><small class="muted">Admin tổng · mọi kênh</small><div class="ad-chips">${usesOf(seens.owner)}</div></div></div>${lastIn("owner")}${sessBox("owner")}</article>` : ""}
        ${list.map(([k, m]) => `<article class="ad-card"><div class="ad-top">${owner ? avBtn(k, m.email) : avatarImg(k, 48, m.email)}<div class="ad-id"><b data-raw title="${e(m.email)}">${nameOf(m.email)}</b><small class="muted">Quản trị kênh · thêm ${m.at ? new Date(m.at).toLocaleDateString("vi-VN") : ""}</small><div class="ad-chips">${owner ? usesOf(seens[k]) : ""}</div></div></div>
          ${lastIn(k)}${sessBox(k)}
          ${owner ? `<div class="ad-sec">Theme được dùng</div>
          <div class="ad-chans">${GATE_THEMES.map((t) => `<label class="ad-ch" title="${e(t.vn)}"><input type="checkbox" data-th="${e(k)}" data-id="${t.id}" ${!m.themes || m.themes[t.id] ? "checked" : ""}><span><b lang="ja">${t.jp}</b> ${e(t.vn.split(" · ")[0])}</span></label>`).join("")}</div>
          <div class="ad-sec">Giao diện</div>
          <div class="ad-chans">${[["", "Người đó tự chọn"], ["simple", "Luôn Đơn giản"], ["pro", "Luôn Chuyên gia"]].map(([v, l]) => `<label class="ad-ch"><input type="radio" name="ui-${e(k)}" data-uiof="${e(k)}" value="${v}" ${(m.ui || "") === v ? "checked" : ""}><span>${l}</span></label>`).join("")}</div>` : ""}
          <div class="ad-sec">Kênh được giao</div>
          <div class="ad-chans">${chans().map(([ck, c]) => `<label class="ad-ch"><input type="checkbox" data-assign="${e(k)}" data-ch="${e(ck)}" ${c.managers?.[k] ? "checked" : ""}><span>${e(c.name)}</span></label>`).join("") || '<span class="muted">Chưa có kênh.</span>'}</div>
          ${owner ? `<div class="ad-acts"><button class="btn small" data-kick="${e(k)}" title="Đăng xuất người này khỏi mọi thiết bị ngay; họ đăng nhập lại được">Buộc đăng xuất</button><button class="btn small danger" data-rm="${e(k)}">Gỡ</button>${kicks[k] ? `<small class="muted">đã buộc đăng xuất ${ago(kicks[k])}</small>` : ""}</div>` : ""}</article>`).join("") || '<div class="muted">Chưa có ai ngoài Admin tổng.</div>'}
      </div>
      ${owner ? `<div class="row" style="margin-top:10px;align-items:end"><div style="max-width:340px"><label for="ad-email">Thêm email</label><input id="ad-email" type="email" placeholder="email@gmail.com"></div><button class="btn primary fit" id="ad-add">Thêm người quản trị</button></div>` : note("Bạn là người quản trị; chỉ chủ sở hữu sửa được danh sách này.")}</div>`;
    pageHead();
    if (!owner) return;
    q("#ad-add").onclick = () => run(async () => {
      const email = q("#ad-email").value.trim().toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Error("Email không đúng dạng.");
      if (email === R().email().toLowerCase()) throw new Error("Đây là tài khoản Admin tổng.");
      const k = encodeURIComponent(emailKey(email));
      await R().db("PUT", `vfm/${uid}/${k}`, { email, at: now() });
      await R().db("PUT", `vfmember/${k}`, R().uid()).catch(async (err) => { await R().db("DELETE", `vfm/${uid}/${k}`).catch(() => {}); throw new Error(/quyền/.test(err?.message || "") ? "Email này đã là người quản trị của một portal khác." : err.message); });  // a refusal means the email is taken; a network failure is said as what it is
      await drawAdmins();
    }, "Đã thêm. Giao kênh cho họ ở bảng trên; họ đăng nhập portal bằng email này.");
    $v().onchange = (ev) => {  // hand a channel to a manager, or take it back
      const th = ev.target.closest("[data-th]"), uo = ev.target.closest("[data-uiof]");
      if (th) {   // the themes this manager may use: at least one
        const k = th.dataset.th, boxes = [...$v().querySelectorAll(`[data-th="${CSS.escape(k)}"]`)], on = Object.fromEntries(boxes.filter((x) => x.checked).map((x) => [x.dataset.id, true]));
        if (!Object.keys(on).length) { th.checked = true; return void say("Phải để ít nhất một theme.", true); }
        const all = boxes.every((x) => x.checked);
        return void run(async () => { await R().db(all ? "DELETE" : "PUT", `vfm/${uid}/${encodeURIComponent(k)}/themes`, all ? undefined : on); H.members = (await R().db("GET", `vfm/${uid}`).catch(() => null)) || H.members; }, "Đã lưu theme. Người đó thấy thay đổi khi mở lại portal.");
      }
      if (uo) return void run(async () => { const path = `vfm/${uid}/${encodeURIComponent(uo.dataset.uiof)}/ui`; await (uo.value ? R().db("PUT", path, uo.value) : R().db("DELETE", path)); H.members = (await R().db("GET", `vfm/${uid}`).catch(() => null)) || H.members; }, "Đã lưu giao diện. Người đó thấy thay đổi khi mở lại portal.");
      const b = ev.target.closest("[data-assign]"); if (!b) return;
      const path = `channels/${b.dataset.ch}/managers/${b.dataset.assign}`, on = b.checked;
      Promise.resolve(run(async () => { try { await (on ? R().rest("PUT", path, true) : R().rest("DELETE", path)); } catch (err) { b.checked = !on; throw err; }  /* not saved: the tick goes back to what the server has */ await loadChannels(); drawSide(); }, on ? "Đã giao kênh." : "Đã thu lại kênh."));
    };
    $v().onclick = (ev) => {
      const ss = ev.target.closest("[data-ss]");
      if (ss) { H.ssOpen[ss.dataset.ss] = !H.ssOpen[ss.dataset.ss]; return void drawAdmins(); }
      const av = ev.target.closest("[data-av]");
      if (av) return void avatarPick(av.dataset.av, av.dataset.avLabel);
      const kb = ev.target.closest("[data-kick]");
      if (kb) {   // force sign-out: every session of this person older than now is refused by the database rules, and their open pages sign out
        const m = list.find(([k]) => k === kb.dataset.kick)?.[1];
        return void sure(`Buộc ${m?.email} đăng xuất khỏi mọi thiết bị? Họ vẫn là người quản trị và đăng nhập lại được.`, "Buộc đăng xuất").then((y) => y && run(async () => {
          await R().db("PUT", `vfkick/${uid}/${encodeURIComponent(kb.dataset.kick)}`, { ".sv": "timestamp" });
          await drawAdmins();
        }, "Đã buộc đăng xuất. Trang của họ sẽ tự thoát trong vòng nửa phút."));
      }
      const b = ev.target.closest("[data-rm]"); if (!b) return;
      const m = list.find(([k]) => k === b.dataset.rm)?.[1];
      sure(`Gỡ quyền quản trị của ${m?.email}? Người đó mất quyền ngay.`, "Gỡ quyền").then((y) => y && run(async () => { const k = encodeURIComponent(b.dataset.rm); await R().db("DELETE", `vfmember/${k}`); await R().db("DELETE", `vfm/${uid}/${k}`); for (const [ck, c] of chans()) if (c.managers?.[b.dataset.rm]) await R().rest("DELETE", `channels/${ck}/managers/${k}`).catch(() => {}); await loadChannels(); await drawAdmins(); }, "Đã gỡ."));
    };
  }

  // ---------------------------------------------------------------- start
  // A channel manager whom the owner signed out (admins page, "Buộc đăng xuất"): leave at once if that came after this sign-in.
  // when this account signed in last, was last seen (every minute while the portal is open and in view) and signed out:
  // the owner reads it on the admins page as a status (online, offline, signed out, signed out by the owner)
  let seenAt = 0;
  const seenPath = () => `vfseen/${encodeURIComponent(R().uid())}/${encodeURIComponent(R().role() === "owner" ? "owner" : myKey())}`;
  const PAGE_AT = Date.now();
  const loginAt = () => Date.parse(window.firebase?.auth?.().currentUser?.metadata?.lastSignInTime || "") || Date.now();
  function seen() {
    logSession();
    if (Date.now() - seenAt < 60000 || document.hidden || R().test) return;
    seenAt = Date.now();
    R().db("PUT", seenPath(), { login: loginAt(), since: PAGE_AT, seen: { ".sv": "timestamp" }, ui: simple() ? "simple" : "pro", look: (themeRec()?.theme && themeRec().theme !== "skip" ? themeRec().theme : "") || document.documentElement.dataset.show || "", min: minimal() }).catch(() => {});
  }
  // each sign-in is written down by the server (functions/people.js): how, from which IP, which device and where;
  // the page adds what only it knows. Once when the portal opens, then every ten minutes while it is looked at.
  let sessAt = 0;
  const devId = () => { let d = localStorage.getItem("vf-dev"); if (!d) { d = Math.random().toString(36).slice(2, 12) + Date.now().toString(36); localStorage.setItem("vf-dev", d); } return d; };
  async function logSession() {
    if (Date.now() - sessAt < 600000 || document.hidden || R().test) return;
    sessAt = Date.now();
    const hints = { screen: `${screen.width}×${screen.height}`, tz: Intl.DateTimeFormat().resolvedOptions().timeZone || "", lang: navigator.language || "", mobile: !!navigator.userAgentData?.mobile, app: matchMedia("(display-mode: standalone)").matches };
    try { const h = await navigator.userAgentData?.getHighEntropyValues?.(["model", "platformVersion"]); if (h) { hints.model = h.model || ""; hints.platformVersion = h.platformVersion || ""; } } catch {}
    await R().fn("sessionLog", { dev: devId(), hints }).catch(() => { sessAt = Date.now() - 300000; });   // failed: again in 5 minutes
  }
  const signedOut = () => R().db("PUT", seenPath(), { login: loginAt(), seen: { ".sv": "timestamp" }, out: { ".sv": "timestamp" } }).catch(() => {});
  addEventListener("visibilitychange", () => { if (!document.hidden && H.active) seen(); });
  async function kicked() {
    if (R().role() !== "member" || !myKey()) return;
    const at = await R().db("GET", `vfkick/${encodeURIComponent(R().uid())}/${encodeURIComponent(myKey())}`).catch(() => null);
    const since = Date.parse(window.firebase?.auth?.().currentUser?.metadata?.lastSignInTime || "") || 0;
    if (typeof at === "number" && at > since) { say("Chủ portal đã đăng xuất tài khoản này. Đăng nhập lại để tiếp tục.", true); setTimeout(() => R().signOut(), 1500); }
  }
  // Each machine's heartbeat as a stream: the database sends only what changed (about 1 KB every 30 s), instead of
  // the page reading every machine every 20 s. Closed while the tab is hidden.
  function closeBeats() { Object.values(H.beatEs || {}).forEach((x) => x.close()); H.beatEs = {}; }
  function watchBeats() {
    if (document.hidden || !H.active) return;
    H.beatEs = H.beatEs || {};
    for (const id of Object.keys(H.workers || {})) {
      if (H.beatEs[id]) continue;
      const es = (H.beatEs[id] = R().stream(`workers/${encodeURIComponent(id)}/info`));
      const on = (ev) => {
        const m = JSON.parse(ev.data || "null"); if (!m) return;
        const w = (H.workers[id] = H.workers[id] || {}), parts = String(m.path || "/").split("/").filter(Boolean);
        if (!parts.length) w.info = ev.type === "patch" ? { ...(w.info || {}), ...(m.data || {}) } : m.data;
        else { w.info = w.info || {}; let o = w.info; for (const k of parts.slice(0, -1)) o = o[k] = o[k] || {}; o[parts[parts.length - 1]] = m.data; }
        clearTimeout(H.beatT); H.beatT = setTimeout(() => { if (!H.active) return; watchMachines(); drawSide(); if (H.route.page === "machines") { refreshMachineOverview(); viewOnly(); } if (H.route.page === "dash") drawDashLive(); }, 400);
      };
      es.addEventListener("put", on); es.addEventListener("patch", on);
      es._beat = now();
      for (const t of ["put", "patch", "keep-alive"]) es.addEventListener(t, () => { es._beat = now(); });
      es.onerror = () => { if (es.readyState === 2 && H.beatEs[id] === es) { delete H.beatEs[id]; setTimeout(watchBeats, 10000); } };
    }
  }
  // the channels change rarely: a stream on hub/rev (a few bytes) says when to read them again
  function watchRev() {
    if (document.hidden || !H.active || H.revEs) return;
    let first = true;
    const es = (H.revEs = R().stream("hub/rev"));
    es.addEventListener("put", () => { if (first) { first = false; return; } loadChannels().then(() => { drawSide(); if (!isDirty() && ["channel", "dash"].includes(H.route.page)) render(); }).catch(() => {}); });
    es.onerror = () => { if (es.readyState === 2 && H.revEs === es) { H.revEs = null; setTimeout(watchRev, 15000); } };
  }
  // The character on a channel's or a machine's card, the same size on every card: the figure itself (what is not
  // transparent in the picture, found once on a small canvas) fills the card's height from head to feet, at its right
  // edge. A picture with a background (nothing transparent) fills the card from the top instead.
  const FIG = new Map();
  function figBox(img) {
    const key = img.currentSrc || img.src;
    if (FIG.has(key)) return FIG.get(key);
    let box = null;
    try {
      const w = 64, h = Math.max(8, Math.round((img.naturalHeight / img.naturalWidth) * 64));
      const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
      const cx = cv.getContext("2d", { willReadFrequently: true }); cx.drawImage(img, 0, 0, w, h);
      const d = cx.getImageData(0, 0, w, h).data;
      let t = h, b = -1, l = w, r = -1, clear = 0;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const a = d[(y * w + x) * 4 + 3];
        if (a < 200) clear++;
        if (a > 40) { if (y < t) t = y; if (y > b) b = y; if (x < l) l = x; if (x > r) r = x; }
      }
      if (b >= 0 && clear > w * h * 0.08) box = { t: t / h, b: (b + 1) / h, l: l / w, r: (r + 1) / w };   // a cut-out figure
    } catch { box = null; }   // a picture from elsewhere that cannot be read: left as it is
    FIG.set(key, box);
    return box;
  }
  function fitFigures(root = document) {
    // two cards on one page never show the same character: a later one takes the next one nobody shows
    const PA0 = window.VFPageArt, seen = new Set();
    for (const img of document.querySelectorAll(".mg-host.pa img")) {
      const host = img.closest(".mg-host"), src = img.getAttribute("src");
      if (seen.has(src) && host?.dataset.paKey && PA0?.host) {
        const shown = new Set([...document.querySelectorAll(".mg-host.pa img")].map((x) => x.getAttribute("src")));
        const n = document.createElement("span"); n.innerHTML = PA0.host(host.dataset.paKey, !!host.dataset.paM, shown);
        const repl = n.firstElementChild; if (repl && !shown.has(repl.querySelector("img")?.getAttribute("src"))) { host.replaceWith(repl); seen.add(repl.querySelector("img").getAttribute("src")); continue; }
      }
      seen.add(src);
    }
    for (const img of root.querySelectorAll(".mg-host.pa img")) {
      const go = () => {
        const host = img.closest(".mg-host"), H0 = host?.clientHeight || 0, W0 = host?.clientWidth || 0;
        if (!H0 || !img.naturalWidth) return;
        const box = figBox(img);
        img.classList.add("fig");
        if (!box) { Object.assign(img.style, { height: "100%", width: "100%", objectFit: "cover", objectPosition: "center top", left: "0", top: "0" }); return; }
        const fh = (box.b - box.t) || 1, fw = (box.r - box.l) || 1, ar = img.naturalWidth / img.naturalHeight;
        // not a standing figure (lying, flying, a wide scene): kept for the banner, the card takes the next standing one
        const PA = window.VFPageArt;
        if ((fw * ar) / fh > 0.9 && host.dataset.paKey && PA?.markWide) {
          PA.markWide(img.getAttribute("src"));
          const shown = new Set([...document.querySelectorAll(".mg-host.pa img")].map((x) => x.getAttribute("src")));   // not one another card already shows
          const n = document.createElement("span"); n.innerHTML = PA.host(host.dataset.paKey, !!host.dataset.paM, shown);
          const repl = n.firstElementChild; if (repl && repl.querySelector("img")?.getAttribute("src") !== img.getAttribute("src")) { host.replaceWith(repl); fitFigures(repl.parentElement || document); }
          return;
        }
        let hpx = (H0 * 0.94) / fh, wpx = hpx * ar;
        // every figure the same height; a wide one (a sword held out) reaches left, behind the card's numbers, instead of
        // being made smaller: only one wider than most of the card is brought down to fit
        const room = (host.parentElement?.clientWidth || W0) * 0.72;
        if (fw * wpx > room) { wpx = room / fw; hpx = wpx / ar; }
        // the figure's feet on the card's bottom edge, its right side a little in from the card's right edge
        Object.assign(img.style, { height: `${hpx}px`, width: `${wpx}px`, objectFit: "fill", top: `${H0 - box.b * hpx}px`, left: `${W0 - box.r * wpx - 6}px`, right: "auto", bottom: "auto" });
      };
      if (img.complete) go(); else img.addEventListener("load", go, { once: true });
    }
  }
  new MutationObserver(() => { clearTimeout(fitFigures.t); fitFigures.t = setTimeout(() => fitFigures(), 150); }).observe(document.body, { childList: true, subtree: true });
  addEventListener("resize", () => fitFigures());
  // A bar on every page for Admin tổng when the database is on its way past the month's target (or the budget sent an
  // alert): what it costs, and a link to the overview's cost card. Read from vfcost every 10 minutes (a few hundred bytes).
  async function costWarn() {
    if (R().role() !== "owner" || Date.now() - (H.costWarnAt || 0) < 600000) return;
    H.costWarnAt = Date.now();
    const est = await R().db("GET", "vfcost/est").catch(() => null), bill = await R().db("GET", "vfcost/bill").catch(() => null);
    let bar = document.getElementById("vf-cost-bar");
    const thisMonth = bill?.start && new Date(bill.start).getMonth() === new Date().getMonth();
    const over = est && est.target_vnd && est.projected_vnd > est.target_vnd, billOver = thisMonth && bill.budget && bill.cost >= bill.budget * 0.9;
    if (!over && !billOver) { bar?.remove(); return; }
    if (sessionStorage.getItem("vf-cost-hide") === String(Math.round((est?.projected_vnd || 0) / 10000))) return;
    if (!bar) { bar = document.createElement("div"); bar.id = "vf-cost-bar"; document.body.appendChild(bar); }
    const vnd = (n) => `${Math.round(n || 0).toLocaleString("vi-VN")} ₫`;
    bar.innerHTML = `<b>⚠ Chi phí Firebase:</b> ${billOver ? `Google tính ${vnd(bill.cost)} / ngân sách ${vnd(bill.budget)}.` : ""} ${over ? `Database theo đà hiện tại sẽ ~${vnd(est.projected_vnd)} tháng này (mục tiêu dưới ${vnd(est.target_vnd)}), đang ${vnd(est.day_vnd)}/ngày.` : ""} <a href="${href()}">Xem thẻ chi phí</a> <button type="button" aria-label="Ẩn">✕</button>`;
    bar.querySelector("button").onclick = () => { sessionStorage.setItem("vf-cost-hide", String(Math.round((est?.projected_vnd || 0) / 10000))); bar.remove(); };
  }
  async function refresh() {  // the rest of the pages: what the streams do not carry
    kicked().catch(() => {}); seen();
    if (H.gate && !gateHeld() && !document.getElementById("vf-gate") && !document.hidden && Date.now() - (H.gateAt || 0) > 3600000) { H.gate = false; gate().catch(() => {}); }   // a page left open: the next day's check
    if (document.hidden || !H.active) return;
    latestBuild();
    costWarn();
    // the whole machine list (abilities, channel fit, a new machine) only every 10 minutes, or on a machine's own page every 2
    const every = H.route.page === "machine" ? 120000 : 600000;
    if (Date.now() - (H.workersAt || 0) > every) { H.workersAt = Date.now(); await loadWorkers().catch(() => {}); watchBeats(); }
    if (Date.now() - (H.noticesAt || 0) > 600000) { H.noticesAt = Date.now(); loadNotices().catch(() => {}); }
    if (!H.active) return;
    watchMachines();
    drawSide();
    if (H.route.page === "machines") { refreshMachineOverview(); viewOnly(); }
    if (H.route.page === "dash") drawDashLive();
  }
  function leave() { H.active = false; H.dirty = false; stopJobs(); q("#vf-notice")?.remove(); $v()?.removeAttribute("aria-busy"); document.body.classList.remove("vf-hub"); const b = q("#bell-btn"); if (b) b.onclick = (ev) => { ev.stopPropagation(); toggleBell(q("#bell-panel").hidden); }; }
  async function open() {
    H.active = true;
    document.body.classList.add("vf-hub");
    const css = document.createElement("style");
    css.textContent = ".vf-hub #view .row>.btn,.vf-hub #view .row>a.btn,.vf-hub #view .head .btn{flex:0 0 auto}.vf-hub #view .head{gap:8px;flex-wrap:wrap}.vf-hub #view tr.click{cursor:pointer}" + UI_CSS + THEME_CSS;
    document.head.appendChild(css);
    q("#toasts") && (q("#toasts").style.zIndex = 10000);
    try { H.alerts = JSON.parse(localStorage.getItem(NKEY()) || "[]"); } catch { H.alerts = []; }
    q("#bell-btn").onclick = (ev) => { ev.stopPropagation(); if (q("#bell-panel").hidden) openBellHub(); else q("#bell-panel").hidden = true; };  // the portal's own notifications
    drawBellHub();
    document.addEventListener("click", (ev) => { const u = ev.target.closest?.("[data-ui-set]"), m = ev.target.closest?.("[data-minimal-set]"); if (u && (u.dataset.uiSet === "simple") !== simple()) setUi(u.dataset.uiSet); if (m && (m.dataset.minimalSet === "1") !== minimal()) setMinimal(m.dataset.minimalSet === "1"); });
    document.addEventListener("click", (ev) => { if (ev.target.closest?.("#vf-out")) { pushOff().catch(() => {}); Promise.race([signedOut(), new Promise((ok) => setTimeout(ok, 1500))]).finally(() => R().signOut()); } });  // signed out: this device stops getting this account's news
    pushKeep();
    q("#side").innerHTML = `<div class="brand"><span class="logo">${icon("play")}</span>Video Factory</div>`;
    if (!location.hash.startsWith("#/hub")) history.replaceState(null, "", href());
    return boot();
  }
  // The first data. Without the lists of channels and machines nothing drawn here would be true, so when they do not
  // come (each request gives up after 8 s) the page says so, with "Thử lại", instead of a portal that looks empty.
  async function boot() {
    busy(true);
    kicked().catch(() => {});   // signed out by the owner since this sign-in: back to the sign-in screen, whatever else fails
    if (!H.gate) (R().role() === "member" && !H.members ? R().db("GET", `vfm/${encodeURIComponent(R().uid())}`).then((m) => { H.members = m || {}; }).catch(() => {}) : Promise.resolve()).then(() => gate()).catch(() => {});   // the day's theme: asked at once, before the first page (a manager's allowed themes known first)
    try {
      await Promise.all([loadWorkers(), loadChannels(true), loadCatalog(), R().db("GET", `vfm/${encodeURIComponent(R().uid())}`).then((m) => { H.members = m || {}; }).catch(() => { H.members = H.members || {}; }), loadAvatars()]);
      if (H.workerReadError) throw new Error("Chưa đọc được danh sách máy. Kiểm tra mạng; nếu đang mở nhiều tab portal, hãy đóng bớt rồi thử lại.");
    } catch (err) {
      if (!H.active) return;
      let why = err;
      if (R().role() === "member" && /hết hạn|không có quyền/i.test(err?.message || "")) {
        const at = await R().db("GET", `vfkick/${encodeURIComponent(R().uid())}/${encodeURIComponent(myKey())}`).catch(() => null);
        if (typeof at === "number" && at > signInAt()) why = new Error(`Chủ portal đã đăng xuất tài khoản này khỏi mọi thiết bị lúc ${new Date(at).toLocaleString("vi-VN")}. Bấm “Đăng xuất rồi đăng nhập lại” để vào tiếp.`);
      }
      failView(why, boot, "dữ liệu của portal", false); return;
    }
    if (!H.active) return;
    { const cur = document.documentElement.dataset.show; if (R().role() === "member" && cur && !themeOk(cur)) window.VFStudio?.show?.set(allowedThemes()[0], true); }   // a theme Admin tổng has since taken away
    watchMachines();
    H.noticesAt = Date.now(); loadNotices().catch(() => {});
    if (!H.started) {
      H.started = true;
      kicked().catch(() => {}); seen();
      gate().catch(() => {});  // the opening game, once a session
      setTimeout(() => pushAsk().catch(() => {}), 7000);  // after the opening screen and the first page have settled
      mediaLoad().then(() => qa("[data-jobs]").forEach((b) => drawJobList(b))).catch(() => {});  // the theme library: pictures for the cards, and the loading screen's lists for the next visit
      startJobs();
      setInterval(refresh, 20000);
      watchBeats(); watchRev();
      document.addEventListener("visibilitychange", () => { if (document.hidden) { closeBeats(); H.revEs?.close(); H.revEs = null; } else if (H.active) { watchBeats(); watchRev(); } });
      setInterval(() => { if (!document.hidden && H.active) loadChannels().then(drawSide).catch(() => {}); }, 900000);   // the stream on hub/rev says when; this is only a safety net
    }
    document.body.classList.toggle("vf-simple", simple());
    render();
    freshStats();
  }
  // Ctrl+K (app.js): every channel's pages and every machine, by name, also when the menu does not show them
  const commands = () => {
    if (!H.active) return [];
    const out = [];
    for (const [k, c] of chans()) {
      out.push({ label: `Tạo video cho ${c.name}`, hint: "Kênh", href: href("c", k, "videos") });
      for (const [tab, name] of Object.entries(CHAN_TAB)) out.push({ label: `${c.name} › ${name}`, hint: "Kênh", href: href("c", k, tab) });
    }
    for (const id of machines()) { out.push({ label: wname(id), hint: live(id) ? "Máy · đang bật" : "Máy · tắt", href: href("m", id) }); if (boss()) out.push({ label: `${wname(id)} › Cài đặt nâng cao`, hint: "Máy", href: href("m", id, "advanced") }); }
    for (const [k, l] of FILTERS) if (k) out.push({ label: `Hàng đợi › ${l}`, hint: "Hàng đợi", href: withFilter(href("queue"), k) });
    out.push({ label: "Bật thông báo trên máy này (cách làm cho thiết bị này)", hint: "Thông báo", run: () => pushAsk(true) });
    return out;
  };
  // A channel or machine card grows into its page: the card and the page's banner are one picture to the browser
  // (view transitions; without them, or when less motion is asked for, the link opens as any other).
  document.addEventListener("click", (ev) => {
    const card = H.active && !ev.defaultPrevented && ev.button === 0 && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey && ev.target.closest?.("a.mg-chan, a.mg-mach");
    if (!card || ev.target.closest("[data-newvid]") || !document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.focus === "true" || isDirty()) return;
    ev.preventDefault();
    const root = document.documentElement, to = card.getAttribute("href");
    card.style.viewTransitionName = "vf-morph"; root.classList.add("vt-morph");
    const t = document.startViewTransition(async () => {
      const drawn = new Promise((r) => { addEventListener("hashchange", r, { once: true }); setTimeout(r, 400); });
      location.hash = to;
      await drawn; await new Promise((r) => setTimeout(r, 40));  // the page, then its banner (drawn a moment later)
      const ban = q("#pa-ban"); if (ban) ban.style.viewTransitionName = "vf-morph";
    });
    t.finished.catch(() => {}).finally(() => { $v()?.classList.remove("mg-turn"); root.classList.remove("vt-morph"); const ban = q("#pa-ban"); if (ban) ban.style.viewTransitionName = ""; });
  });
  window.VF_HUB = { previews: formPreviews, open, commands, dirty: () => !!isDirty(), muse: (key) => H.muse?.[museKey(key)] || "", cover: () => coverNews(), askPush: (f = true) => pushAsk(f), go: (...p) => go(...p), cta: () => (H.active ? heroCta() : `<a class="btn primary kv-cta" href="${href("new")}">✚ Tạo kênh mới</a>`), retoken: () => { if (H.es) listenJobs(); if (H.active && !document.hidden) { closeBeats(); H.revEs?.close(); H.revEs = null; watchBeats(); watchRev(); } } };   // the streams carry the sign-in in their address: opened again with the fresh one
})();
