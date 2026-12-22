// "Tạo Short": the app finds the idea and writes the prompts (app/shortmaker.py); the owner makes the pictures and the
// clips on Flow by hand and drops them here; the app joins, reads, subtitles. Nothing is posted without the owner's click.
//
// Three screens, one thing at a time (the owner, 2026-12-22, saw ten folded ideas over a Short he had not asked for and
// could not tell how they belonged together): the list of Shorts, a new one (kind, then idea), and one Short
// (pictures, then clips one by one, then join and post). The five steps stand on top of the last two.
const SM = { cid: null, view: "list", sid: "", step: 1, clip: 1, kind: "", kinds: [], ideas: null, shorts: [], timer: null };
const SM_STEPS = ["Thể loại", "Ý tưởng", "Ảnh", "Video", "Đăng"];

const smUrl = (ch, s, rest = "") => `/api/channels/${ch.id}/shorts/${encodeURIComponent(s.id)}${rest}`;
const smFile = (ch, s, name, at, dl) => `${smUrl(ch, s, `/file/${name}`)}?t=${at || 0}${dl ? "&download=1" : ""}`;
const smViews = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1).replace(".", ",") + " triệu" : n >= 1e3 ? Math.round(n / 1e3) + " nghìn" : n);
const smHere = (ch) => route.page === "channel" && route.sub === "shorts" && curChannel()?.id === ch.id;
const smKindOf = (key) => SM.kinds.find((k) => k.key === key) || SM.kinds[0] || { key: "story", label: "Kể chuyện", note: "", voice: "narrator", count: 6 };
const smPics = (s) => [...(s.people || []), ...(s.places || [])];
const smLack = (s) => smPics(s).filter((x) => !x.have && !x.onflow).length;   // (one that is in the Flow project is not missing)
// Flow's own page: its tabs have no address of their own, so the project is opened and the settings are shown as they must stand
const smFlow = (label = "Mở Flow") => `<a class="btn primary fit" href="${esc(SM.flow || "https://flow.google.com/")}" target="vf_flow" rel="noopener">${label} ↗</a>`;
const smFlowLink = () => `<details class="sm-opts"><summary>${/project\//.test(SM.flow || "") ? "Nút Mở Flow đang mở dự án của bạn, đổi dự án khác" : "Cho nút Mở Flow vào thẳng dự án của bạn"}</summary><div class="sm-line">
  <label class="sr-only" for="sm-flow">Link dự án Flow</label><input id="sm-flow" type="url" value="${esc(/project\//.test(SM.flow || "") ? SM.flow : "")}" placeholder="https://flow.google.com/project/…"><button type="button" class="btn small fit" data-sm="flow">Lưu</button></div></details>`;
const smErr = (t) => (t ? `<p class="sm-err" role="alert">Lỗi: ${esc(t)}</p>` : "");

function renderShorts(el, ch) {
  if (SM.cid !== ch.id) Object.assign(SM, { cid: ch.id, view: "list", sid: "", step: 1, clip: 1, kind: "", ideas: null, shorts: [] });
  el.innerHTML = `<div id="sm-root">${loading("Đang tải Short…")}</div>`;
  smLoad(ch).then(() => smDraw(ch)).catch((e) => { const b = $("#sm-root"); if (b) b.innerHTML = `<div class="card">${smErr(e.message)}</div>`; });
}

async function smLoad(ch) {
  const d = await api(`/api/channels/${ch.id}/shorts`);
  if (SM.cid !== ch.id) return;
  Object.assign(SM, { kinds: d.kinds, ideas: d.ideas, shorts: d.shorts, flow: d.flow });
}

const smShort = () => SM.shorts.find((s) => s.id === SM.sid);
function smKeep(s) { const i = SM.shorts.findIndex((x) => x.id === s.id); if (i < 0) SM.shorts.unshift(s); else SM.shorts[i] = s; }
function smOpen(ch, view, more = {}) { Object.assign(SM, { view }, more); smDraw(ch); window.scrollTo({ top: 0 }); }

// While a step runs the server is asked again; the screen is drawn again only when something it shows has changed, so
// words being typed stay
function smWatch(ch) {
  clearTimeout(SM.timer);
  const busy = SM.ideas?.busy || SM.shorts.some((s) => s.busy); if (!busy) return;
  const sig = () => JSON.stringify([SM.ideas?.busy, SM.ideas?.at, SM.ideas?.error, SM.shorts.map((s) => [s.id, s.busy])]);
  SM.timer = setTimeout(async () => {
    if (!smHere(ch)) return;
    const was = sig();
    try { await smLoad(ch); } catch { /* asked again */ }
    if (smHere(ch) && sig() !== was) smDraw(ch); else smWatch(ch);
  }, 4000);
}

function smDraw(ch) {
  const el = $("#sm-root"); if (!el || !smHere(ch)) return;
  if (SM.view === "one" && !smShort()) SM.view = "list";
  if (SM.view === "list") smList(el, ch); else if (SM.view === "new") smNew(el, ch); else smOne(el, ch);
  smWatch(ch);
}

// ---------------------------------------------------------------- the steps on top
function smSteps(now, done, go) {
  return `<ol class="sm-steps">${SM_STEPS.map((t, i) => {
    const n = i + 1, cls = n === now ? "now" : done(n) ? "done" : "", can = go(n) && n !== now;
    return `<li class="${cls}" ${n === now ? 'aria-current="step"' : ""}><button type="button" data-go="${n}" ${can ? "" : "disabled"}><i>${done(n) && n !== now ? "✓" : n}</i><span>${t}</span></button></li>`;
  }).join("")}</ol>`;
}
const smBack = `<button type="button" class="btn small fit" data-sm="list">← Tất cả Short</button>`;

// ---------------------------------------------------------------- 1. the list
function smStage(s) {   // where a Short stands: the step to go on with, and in words
  if (s.busy) return [s.clips.length ? 5 : 3, s.busy + "…", "run"];
  if (!s.clips.length) return [3, "Chưa viết xong", "bad"];
  const pics = smLack(s), clips = s.clips.filter((c) => !c.have).length;
  if (s.state === "posted") return [5, "Đã đăng", "ok"];
  if (clips === s.clips.length && pics) return [3, `Bước 3: còn thiếu ${pics} ảnh`, "warn"];
  if (clips) return [4, `Bước 4: còn thiếu ${clips}/${s.clips.length} video`, "warn"];
  return s.film && !s.old_film ? [5, "Chờ bạn xem và đăng", "ok"] : [5, "Bước 5: đủ video, chờ ghép", "warn"];
}

function smList(el, ch) {
  const rows = SM.shorts.map((s) => {
    const [, say, tone] = smStage(s), p = smPics(s), c = s.clips.findIndex((x) => x.last), k = p.findIndex((x) => x.have);
    const src = c >= 0 ? smFile(ch, s, `c${c + 1}_last.png`, s.clips[c].last) : k >= 0 ? smFile(ch, s, k < s.people.length ? `p${k + 1}.png` : `s${k + 1 - s.people.length}.png`, p[k].have) : "";
    return `<li class="sm-row"><span class="sm-thumb">${src ? `<img src="${src}" alt="">` : ""}</span>
      <div class="sm-main"><b>${esc(s.title || "Short mới")}</b><div><span class="badge">${esc(s.kind_label)}</span> <span class="badge ${tone}">${esc(say)}</span></div></div>
      <button type="button" class="btn fit ${s.state === "posted" ? "" : "primary"}" data-open="${esc(s.id)}">${s.state === "posted" ? "Xem" : "Làm tiếp"}</button></li>`;
  }).join("");
  el.innerHTML = `<div class="card"><div class="head"><h2>Short của kênh</h2><button type="button" class="btn primary fit" data-sm="new">${icon("plus")} Tạo Short mới</button></div>
    ${rows ? `<ul class="sm-list">${rows}</ul>` : `<p>Chưa có Short nào. Bấm <b>Tạo Short mới</b>, app dẫn bạn qua 5 bước:</p>
      <ol class="sm-how"><li>Chọn thể loại.</li><li>Chọn một ý tưởng app tìm được, hoặc gõ ý của bạn.</li><li>Tạo ảnh nhân vật, bối cảnh bằng prompt có sẵn.</li><li>Tạo từng đoạn video trên Flow bằng prompt có sẵn.</li><li>App ghép, đọc lời, thêm phụ đề. Bạn xem rồi đăng.</li></ol>`}</div>`;
  $("[data-sm=new]", el).onclick = () => smOpen(ch, "new", { step: 1 });
  el.querySelectorAll("[data-open]").forEach((b) => { b.onclick = () => smGoOn(ch, SM.shorts.find((s) => s.id === b.dataset.open)); });
}

function smGoOn(ch, s) {
  const first = s.clips.findIndex((c) => !c.have);
  smOpen(ch, "one", { sid: s.id, step: smStage(s)[0], clip: first < 0 ? 1 : first + 1 });
}

// ---------------------------------------------------------------- 2. a new one: the kind, then the idea
function smNew(el, ch) {
  const k = smKindOf(SM.kind);
  const steps = smSteps(SM.step, (n) => n === 1 && SM.step > 1, (n) => n === 1 || (n === 2 && !!SM.kind));
  if (SM.step === 1) {
    el.innerHTML = `<div class="card">${smBack}${steps}<h2>Bạn muốn làm Short kiểu gì?</h2>
      ${[...new Set(SM.kinds.map((x) => x.group))].map((g) => `<h3>${esc(g)}</h3><div class="sm-kinds">${SM.kinds.filter((x) => x.group === g).map((x) =>
        `<button type="button" class="sm-kind ${x.key === SM.kind ? "on" : ""}" data-kind="${esc(x.key)}"><b>${esc(x.label)}</b><span>${esc(x.note)}</span></button>`).join("")}</div>`).join("")}</div>`;
    el.querySelectorAll("[data-kind]").forEach((b) => { b.onclick = () => smOpen(ch, "new", { step: 2, kind: b.dataset.kind }); });
  } else {
    const d = SM.ideas || { ideas: [] }, mine = d.kind === k.key || (!d.kind && k.key === "story"), p = (mine && d.product) || {};
    const opt = (v, now, t) => `<option value="${v}" ${String(v) === String(now) ? "selected" : ""}>${t}</option>`;
    el.innerHTML = `<div class="card">${smBack}${steps}
      <div class="head"><h2>${esc(k.label)}: chọn ý tưởng</h2><button type="button" class="btn small fit" data-go="1">Đổi thể loại</button></div>
      <p class="muted">${esc(k.note)}</p>
      ${k.product ? `<fieldset class="sm-box"><legend>Sản phẩm</legend>
        <label for="sm-g-name">Tên sản phẩm</label><input id="sm-g-name" maxlength="120" value="${esc(p.name || "")}" placeholder="Vd: Bàn chải cọ khe đa năng">
        <label for="sm-g-facts">Sản phẩm làm được gì (app chỉ nói đúng những điều bạn ghi)</label>
        <textarea id="sm-g-facts" rows="2" placeholder="Vd: đầu chải cứng, cọ được khe gạch, cán dài 20 cm">${esc(p.facts || "")}</textarea>
        <label for="sm-g-link">Link bán hàng (không bắt buộc, tự gắn vào mô tả)</label><input id="sm-g-link" type="url" value="${esc(p.link || "")}" placeholder="https://">
        <label for="sm-g-pics">Ảnh sản phẩm, 1 đến 3 ảnh, ảnh đầu tiên rõ nhất</label><input id="sm-g-pics" type="file" accept="image/*" multiple></fieldset>` : ""}
      <div class="sm-two">
        <section class="sm-box"><h3>Để app tìm</h3><p class="muted">App xem Short nào 30 ngày qua có lượt xem vượt xa cỡ kênh và người xem đang gõ gì, rồi đưa 10 ý để bạn chọn.</p>
          <button type="button" class="btn primary fit" data-sm="find" ${d.busy ? "disabled" : ""}>${mine && d.ideas.length ? "Tìm 10 ý khác" : "Tìm 10 ý tưởng hot"}</button></section>
        <section class="sm-box"><h3>Hoặc tôi có ý rồi</h3><label class="sr-only" for="sm-wish">Ý của bạn</label>
          <textarea id="sm-wish" rows="3" placeholder="Vd: hai đứa trẻ trốn ngủ trưa đi bắt cá, bị bà bắt gặp">${esc(SM.wish || "")}</textarea>
          <button type="button" class="btn fit" data-sm="own">Viết theo ý này</button></section></div>
      <details class="sm-opts"><summary>Tuỳ chọn: số đoạn, độ dài, tiếng</summary><div class="sm-line">
        <label>Số đoạn <select id="sm-count">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => opt(n, k.count, n)).join("")}</select></label>
        <label>Mỗi đoạn <select id="sm-sec">${[6, 8, 10, 15].map((n) => opt(n, 10, n + " giây")).join("")}</select></label>
        <label>Tiếng <select id="sm-voice">${opt("narrator", k.voice, "Giọng kể của kênh")}${opt("talk", k.voice, "Nhân vật tự nói")}${opt("none", k.voice, "Chỉ tiếng động")}</select></label></div></details>
      ${mine || d.busy ? smErr(d.error) : ""}
      ${d.busy ? loading("Đang tìm ý tưởng, khoảng 1-2 phút…") : mine && d.ideas.length ? smIdeas(d) : ""}</div>`;
    const goods = () => (k.product ? { name: $("#sm-g-name").value.trim(), facts: $("#sm-g-facts").value.trim(), link: $("#sm-g-link").value.trim() } : null);
    $("#sm-wish").oninput = (e) => { SM.wish = e.target.value; };
    $("[data-sm=find]", el).onclick = () => act(async () => { SM.ideas = await api(`/api/channels/${ch.id}/shorts/ideas`, "POST", { wish: SM.wish || "", kind: k.key, product: goods() }); smDraw(ch); });
    $("[data-sm=own]", el).onclick = () => act(async () => {
      const t = (SM.wish || "").trim(); if (!t) throw new Error("Gõ ý của bạn vào ô bên trên trước.");
      await smMake(ch, k, { title: t.split("\n")[0].slice(0, 60), story: t }, goods()); SM.wish = "";
    });
    el.querySelectorAll("[data-idea]").forEach((b) => { b.onclick = () => act(() => smMake(ch, k, d.ideas[+b.dataset.idea], goods())); });
  }
  smCommon(el, ch);
}

function smIdeas(d) {
  const src = (x) => (x ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">Học từ Short ${smViews(x.views)} lượt xem của kênh ${smViews(x.subs)} người theo dõi</a>` : "");
  return `<h3>${d.ideas.length} ý tưởng app tìm được <span class="muted">(${ago(d.at)})</span></h3><p class="muted">Bấm "Làm ý này", app viết kịch bản và mọi prompt cho bạn.</p>
    ${(d.notes || []).map((n) => `<p class="muted">${esc(n)}</p>`).join("")}
    <div class="sm-ideas">${d.ideas.map((i, n) => `<article class="sm-box"><h4>${n + 1}. ${esc(i.title)}</h4><p><b>3 giây đầu:</b> ${esc(i.hook)}</p><p>${esc(i.story)}</p><p><b>Kết:</b> ${esc(i.twist)}</p>
      <p class="muted">${esc(i.why)}</p>${src(i.source)}<button type="button" class="btn primary fit" data-idea="${n}">Làm ý này</button></article>`).join("")}</div>`;
}

async function smMake(ch, k, idea, goods) {
  const pics = k.product ? [...$("#sm-g-pics").files].slice(0, 3) : [];
  if (k.product && !pics.length) throw new Error("Chọn ít nhất một ảnh sản phẩm trước.");
  let s = await api(`/api/channels/${ch.id}/shorts`, "POST", { idea, count: +$("#sm-count").value, seconds: +$("#sm-sec").value, voice: $("#sm-voice").value, kind: k.key, product: goods });
  if (k.product) {   // the photos first: the AI looks at them when it writes
    for (const [n, p] of pics.entries()) { const form = new FormData(); form.append("file", p); await api(smUrl(ch, s, `/picture/g${n + 1}`), "POST", form); }
    s = await api(smUrl(ch, s, "/rewrite"), "POST");
  }
  smKeep(s);
  smOpen(ch, "one", { sid: s.id, step: 3, clip: 1 });
}

// ---------------------------------------------------------------- 3-5. one Short
function smDrop(slot, label, kind, cls = "") {   // a drop place that is also a file button (keyboard and touch)
  return `<label class="btn fit ${cls}">${label}<input type="file" accept="${kind}" ${/^[ps]/.test(slot) ? "multiple" : ""} class="sr-only" data-up="${slot}"></label>`;
}

function smOne(el, ch) {
  const s = smShort(), dis = s.busy ? "disabled" : "", noPic = smLack(s), noClip = s.clips.filter((c) => !c.have).length;
  const written = s.clips.length > 0;
  const done = (n) => n < 3 || (n === 3 ? written && !noPic : n === 4 ? written && !noClip : s.state === "posted");
  const body = !written ? (s.busy ? loading("AI đang viết kịch bản và prompt, khoảng 1 phút…") : `<p>Chưa có kịch bản.</p><button type="button" class="btn primary fit" data-sm="rewrite">Viết lại</button>`)
    : s.busy && SM.step === 3 ? loading(esc(s.busy) + "…") + smPictures(ch, s, noPic) : SM.step === 4 ? smClips(ch, s) : SM.step === 5 ? smFilm(ch, s, noClip, dis) : smPictures(ch, s, noPic);
  el.innerHTML = `<div class="card">${smBack}${smSteps(SM.step, done, (n) => written && n >= 3)}
    <div class="head"><h2>${esc(s.title || "Short mới")}</h2><span class="badge">${esc(s.kind_label)}</span></div>
    ${smErr(s.error)}
    ${s.needs_photo ? `<div class="sm-zone sm-line" data-zone="g1">${s.photos.map((p) => `<img class="sm-photo" src="${smFile(ch, s, p.slot + ".png", p.have)}" alt="Ảnh sản phẩm">`).join("")}<b>Sản phẩm: ${esc(s.product?.name || "")}</b>${smDrop("g1", s.photos.length ? "Thay ảnh chính" : "Thả ảnh sản phẩm", "image/*")}</div>` : ""}
    ${body}
    <details class="sm-opts"><summary>Khác</summary><div class="sm-line">${s.clips.some((c) => c.have) || !written ? "" : `<button type="button" class="btn small fit" data-sm="rewrite" ${dis}>Viết lại kịch bản</button>`}
      <button type="button" class="btn small fit" data-sm="remove" ${dis}>Bỏ Short này</button></div></details></div>`;
  smBind(el, ch, s);
  smCommon(el, ch);
}

function smPictures(ch, s, left) {
  const pic = (kind, x, k) => {
    const slot = `${kind}${k + 1}`;
    const ok = x.have || x.onflow;
    return `<article class="sm-box sm-zone sm-pic" data-zone="${slot}">
      ${x.have ? `<img src="${smFile(ch, s, slot + ".png", x.have)}" alt="${esc(x.name)}">` : `<div class="sm-empty">${x.onflow ? "Ảnh đang ở trong Flow" : "Chưa có ảnh"}</div>`}
      <div><h4>${ok ? '<span class="badge ok">Xong</span> ' : ""}${kind === "p" ? "Nhân vật" : "Bối cảnh"}: ${esc(x.name)}</h4>${x.own ? '<p class="muted">Ảnh có sẵn của kênh. Đưa lên Flow một lần ở bước sau, dùng cho mọi đoạn.</p>' : ""}
        <div class="sm-line">${ok ? "" : `<button type="button" class="btn primary fit" data-copy="${slot}">1. Copy prompt</button><button type="button" class="btn fit" data-onflow="${slot}">2. Đã tạo xong trên Flow</button>`}
          ${x.onflow && !x.have ? `<button type="button" class="btn small fit" data-onflow="${slot}" data-off="1">Chưa xong</button>` : ""}${x.have ? smDrop(slot, "Thay ảnh", "image/*") : ""}</div>
        ${x.have ? "" : `<p class="muted">Flow ra 2 ảnh, chưa biết chọn ảnh nào? ${smDrop(slot, "Thả cả 2 vào đây để app chọn", "image/*", "small")}</p>`}
        ${x.why ? `<p class="muted">${esc(x.why)}</p>` : ""}
        ${x.alts?.length ? `<div class="sm-alts"><span class="muted">Ảnh khác, bấm để đổi:</span>${x.alts.map((a) => `<button type="button" data-use="${slot}/use/${a.n}" aria-label="Dùng ảnh khác số ${a.n}"><img src="${smFile(ch, s, `${slot}_alt${a.n}.png`, a.have)}" alt=""></button>`).join("")}</div>` : ""}
        <details><summary>Xem prompt, sửa mô tả</summary><textarea rows="4" data-look="${slot}" aria-label="Mô tả ${esc(x.name)}">${esc(x.look)}</textarea><pre>${esc(x.prompt)}</pre>
          ${x.have ? `<button type="button" class="btn small fit" data-copy="${slot}">Copy prompt</button>` : ""}</details></div></article>`;
  };
  return `<p class="sm-do"><b>Việc của bạn:</b> ${left ? `tạo ${left} ảnh còn thiếu. Copy prompt, tạo ảnh trên Flow, rồi bấm "Đã tạo xong trên Flow". Ảnh cứ để trong Flow, không phải tải về.` : "đã đủ ảnh, sang bước tạo video."}</p>
    ${left ? `<div class="sm-line">${smFlow("Mở Flow để tạo ảnh")}<span class="muted">Trong Flow: nút cạnh công tắc ngôi sao phải là <b>Image</b>, khung <b>9:16</b>. Tạo ảnh không tốn credit.</span></div>${smFlowLink()}` : ""}
    <div class="sm-pics">${s.people.map((x, k) => pic("p", x, k)).join("")}${s.places.map((x, k) => pic("s", x, k)).join("")}</div>
    <div class="sm-foot"><button type="button" class="btn ${left ? "" : "primary"} fit" data-go="4">${left ? "Để sau, sang bước video" : "Tiếp: tạo video"} →</button></div>`;
}

function smClips(ch, s) {
  const n = Math.min(Math.max(1, SM.clip), s.clips.length), c = s.clips[n - 1], left = s.clips.filter((x) => !x.have).length;
  const need = c.attach.filter((a) => !a.ready && !a.onflow), ready = c.attach.filter((a) => a.ready).length, frames = !!(c.opening || c.continues);
  const refs = `<div class="sm-refs">${c.attach.map((a, i) => (a.ready ? `<a href="${smFile(ch, s, a.file + ".png", s.at || 0, 1)}" title="Tải ảnh này"><img src="${smFile(ch, s, a.file + ".png", c.have + i + (s.clips[n - 2]?.have || 0))}" alt="">${i + 1}. ${esc(a.say)}${a.name ? `<br><small>${esc(a.name)}.png</small>` : ""}</a>` : `<span class="muted"><i class="sm-empty">${a.onflow || /_last$/.test(a.file) ? "Trong Flow" : ""}</i>${i + 1}. ${esc(a.say)}${a.onflow || /_last$/.test(a.file) ? "" : "<br>(chưa có)"}</span>`)).join("") || '<span class="muted">Đoạn này không cần ảnh.</span>'}</div>
    ${ready > 1 ? `<button type="button" class="btn small fit" data-sm="pics">Tải cả ${ready} ảnh</button>` : ""}
    ${need.length ? `<p class="muted">${need.some((a) => /_last$/.test(a.file)) ? `Khung hình cuối đoạn ${n - 1}: thả video đoạn ${n - 1} vào app để app cắt cho, rồi bấm hình ở đây để tải về.` : "Quay lại bước Ảnh để thêm ảnh còn thiếu."}</p>` : ""}`;
  return `<p class="sm-do"><b>Việc của bạn:</b> ${left ? `tạo ${left} đoạn còn thiếu trên Flow, làm lần lượt từ đoạn 1. Có thể để tới khi xong hết rồi thả cả ${left} video vào một lần.` : "đã đủ video, sang bước ghép."}</p>
    <div class="sm-tabs" role="tablist" aria-label="Các đoạn">${s.clips.map((x, k) => `<button type="button" role="tab" aria-selected="${k + 1 === n}" class="${x.have ? "done" : ""}" data-clip-tab="${k + 1}">${x.have ? "✓ " : ""}Đoạn ${k + 1}</button>`).join("")}</div>
    <article class="sm-box sm-clip"><div class="sm-zone sm-screen" data-zone="c${n}">${c.have ? `<video src="${smFile(ch, s, `c${n}.mp4`, c.have)}" controls preload="metadata" playsinline aria-label="Đoạn ${n}"></video>` : `<div class="sm-empty">Kéo thả<br>video đoạn ${n}<br>vào đây</div>`}</div>
      <div><h4>Đoạn ${n}${c.continues ? ` <span class="badge">nối tiếp đoạn ${n - 1}</span>` : ""}</h4><p>${esc(c.about)}</p>
        ${c.stale ? `<p class="sm-err" role="alert">Đoạn ${n - 1} đã được thay sau khi làm đoạn này: xem lại chỗ nối.</p>` : ""}
        <ol class="sm-how">
          ${c.opening ? `<li><b>Làm ảnh mở đầu trước, không tốn credit.</b> Ảnh này có sẵn đủ người đúng chỗ, video chỉ việc cho ảnh chuyển động nên không tự lòi thêm người.
            <div class="sm-line">${smFlow()}<span class="muted">Tắt công tắc ngôi sao, nút cạnh nó để <b>Image</b>, khung <b>9:16</b>.</span></div>
            <p>Gắn các ảnh dưới đây đúng thứ tự (nút + hoặc gõ @), rồi dán prompt ảnh và gửi:</p>${refs}
            <div class="sm-line"><button type="button" class="btn primary fit" data-copy="o${n}">Copy prompt ảnh mở đầu</button></div>
            <p>Chọn ảnh ${c.people.length ? `có đủ <b>${c.people.map(esc).join(", ")}</b>, không thừa ai, mặt và quần áo đúng` : "đúng cảnh"}. Chưa đúng thì tạo lại ảnh, đừng làm video vội.</p></li>` : ""}
          <li><b>${c.opening ? "Chuyển sang phần Video." : "Mở Flow và đặt đúng chế độ."}</b> ${c.opening ? "" : `<div class="sm-line">${smFlow()}</div>`}
            <p>Tắt công tắc ngôi sao (Agent). Bấm nút ngay cạnh nó, chọn <b>Video → ${frames ? "Frames" : "Ingredients"} → 9:16 → 720p → ${s.seconds} giây → x1</b>, đúng như hình:</p>
            <img class="sm-guide" src="/static/art/flow/${frames ? "frames" : "ingredients"}.png" alt="Bảng chọn của Flow: Video, ${frames ? "Frames" : "Ingredients"}, 9:16, 720p, x1">
            <p class="muted">Nút phải hiện chữ <b>Video</b>. Nếu hiện Nano Banana là đang ở phần làm ảnh. Xem số credit ở cuối bảng trước khi gửi: 10 giây 720p là 30 credit, 360p để làm nháp là 10 credit (giá ngày 22/12/2026).</p></li>
          <li>${c.opening ? "<b>Đặt ảnh mở đầu vừa chọn vào ô Start.</b> Ô End để trống. Không gắn thêm ảnh nào khác." : c.continues ? `<b>Đặt khung hình cuối đoạn ${n - 1} vào ô Start.</b> Ô End để trống. Không cần gắn thêm ảnh nào, người và bối cảnh đã có trong khung hình đó.${refs}` : `<b>Gắn ảnh vào ô nhập, đúng thứ tự này.</b> Bấm nút + ở góc trái ô (hoặc gõ @) rồi chọn ảnh. Ảnh nào chưa có trong Flow thì bấm vào hình dưới đây để tải về rồi kéo thả lên, chỉ cần làm một lần.${refs}`}</li>
          <li><b>Copy prompt video, dán vào cùng ô đó, rồi gửi.</b>
            <div class="sm-line"><button type="button" class="btn primary fit" data-copy="j${n}">Copy prompt (JSON)</button><button type="button" class="btn fit" data-copy="w${n}">Copy dạng câu</button></div></li>
          <li><b>Đưa video đã tạo vào đây:</b><div class="sm-line">${smDrop(`c${n}`, c.have ? "Thay video" : "Chọn video", "video/*", c.have ? "" : "primary")}${left > 1 ? `<label class="btn fit">Thả nhiều video một lần<input type="file" accept="video/*" multiple class="sr-only" data-many></label>` : ""}</div>
            ${left > 1 ? '<p class="muted">Nhiều video thì app xếp theo thứ tự bạn tải về, vào các đoạn còn trống. Xem lại từng đoạn cho đúng.</p>' : ""}</li></ol>
        ${s.voice === "none" ? '<p class="muted">Đoạn này không có lời đọc, chỉ tiếng động.</p>' : s.voice === "talk" ? (c.speaker ? `<label>${esc(c.speaker)} nói <textarea rows="2" data-clip="${n}" data-f="line">${esc(c.line)}</textarea></label><label>Phụ đề hiện từ giây <input type="number" min="0" max="${s.seconds}" step="0.1" value="${c.line_at}" data-clip="${n}" data-f="line_at" class="sm-num"></label>` : '<p class="muted">Đoạn này không có lời.</p>')
          : `<label>Lời kể app sẽ đọc (sửa được) <textarea rows="2" data-clip="${n}" data-f="narration">${esc(c.narration)}</textarea></label>`}
        <details><summary>Xem prompt</summary>${c.opening ? `<p class="muted">Ảnh mở đầu</p><pre>${esc(c.opening)}</pre><p class="muted">Video</p>` : ""}<pre>${esc(c.json)}</pre></details></div></article>
    ${smFlowLink()}
    <div class="sm-foot">${n > 1 ? `<button type="button" class="btn fit" data-clip-tab="${n - 1}">← Đoạn ${n - 1}</button>` : ""}
      ${n < s.clips.length ? `<button type="button" class="btn ${c.have ? "primary" : ""} fit" data-clip-tab="${n + 1}">Đoạn ${n + 1} →</button>` : `<button type="button" class="btn ${left ? "" : "primary"} fit" data-go="5">Tiếp: ghép và đăng →</button>`}</div>`;
}

function smFilm(ch, s, left, dis) {
  const film = s.film && !s.busy, fresh = film && !s.old_film;
  return `<p class="sm-do"><b>Việc của bạn:</b> ${s.busy ? esc(s.busy) + "…" : left ? `còn thiếu ${left} đoạn video, quay lại bước 4.` : !film ? "bấm Ghép Short, app đọc lời, thêm phụ đề và ghép." : s.old_film ? "có đoạn hoặc lời đã đổi, bấm Ghép lại." : s.yt && s.fb ? "xong rồi." : "xem lại Short, ưng thì đăng."}</p>
    ${s.busy ? loading(esc(s.busy) + "…") : ""}
    <div class="sm-clip">${film ? `<div class="sm-screen"><video src="${smFile(ch, s, "short.mp4", s.film)}" controls preload="metadata" playsinline aria-label="Short đã ghép"></video></div>` : ""}
      <div><label>Chữ lớn 3 giây đầu <input data-f="hook" value="${esc(s.hook)}"></label>
        <label>Tiêu đề <input data-f="title" value="${esc(s.title)}" maxlength="91"></label>
        <label>Mô tả <textarea data-f="description" rows="4">${esc(s.description)}</textarea></label>
        ${s.needs_photo ? `<label>Link bán hàng <input type="url" data-f="link" value="${esc(s.product?.link || "")}" placeholder="https://"></label><p class="muted">Có link thì app thêm câu báo là link tiếp thị liên kết.</p>` : ""}
        <p class="muted">Hashtag từ khoá hot được app tự thêm lúc đăng.</p>
        <div class="sm-line"><button type="button" class="btn ${fresh ? "" : "primary"} fit" data-sm="make" ${dis || (left ? "disabled" : "")}>${s.film ? "Ghép lại" : "Ghép Short"}</button>
          <button type="button" class="btn fit" data-sm="save" ${dis}>Lưu chữ</button>${fresh ? `<a class="btn fit" href="${smFile(ch, s, "short.mp4", s.film, 1)}">Tải về máy</a>` : ""}</div>
        ${fresh || s.yt || s.fb ? `<div class="sm-line">${s.yt ? `<a class="btn fit" href="${esc(s.yt.url)}" target="_blank" rel="noopener">Xem trên YouTube</a>` : `<button type="button" class="btn primary fit" data-sm="youtube">Đăng YouTube Shorts</button>`}
          ${s.fb ? `<a class="btn fit" href="${esc(s.fb.url)}" target="_blank" rel="noopener">Xem trên Facebook</a>` : `<button type="button" class="btn primary fit" data-sm="facebook">Đăng Facebook Reels</button>`}</div>` : ""}</div></div>`;
}

// ---------------------------------------------------------------- what the buttons do
function smCommon(el, ch) {
  $("[data-sm=flow]", el)?.addEventListener("click", () => act(async () => { SM.flow = (await api(`/api/channels/${ch.id}/shorts/flow`, "POST", { url: $("#sm-flow").value.trim() })).flow; smDraw(ch); toast("Đã lưu, nút Mở Flow vào thẳng dự án này."); }));
  $("[data-sm=list]", el)?.addEventListener("click", () => act(async () => { await SM.keep?.(); smOpen(ch, "list"); }));
  el.querySelectorAll("[data-go]").forEach((b) => { b.onclick = () => act(async () => { await SM.keep?.(); smOpen(ch, SM.view, { step: +b.dataset.go }); }); });
  if (SM.view !== "one") SM.keep = null;
}

function smBind(el, ch, s) {
  const on = (k, fn) => el.querySelectorAll(`[data-sm="${k}"]`).forEach((b) => { b.onclick = () => act(fn); });
  const show = (x) => { smKeep(x); smDraw(ch); };
  const words = () => {   // everything typed on the screen
    const out = { people: {}, places: {}, clips: {} };
    el.querySelectorAll("[data-look]").forEach((t) => { out[t.dataset.look[0] === "p" ? "people" : "places"][t.dataset.look.slice(1)] = t.value; });
    el.querySelectorAll("[data-f]").forEach((t) => {
      if (t.dataset.clip) (out.clips[t.dataset.clip] ||= {})[t.dataset.f] = t.type === "number" ? +t.value : t.value;
      else out[t.dataset.f] = t.value;
    });
    return out;
  };
  const typed = JSON.stringify(words());
  const keep = SM.keep = async () => { if (!s.busy && JSON.stringify(words()) !== typed) smKeep(s = await api(smUrl(ch, s), "POST", words())); return s; };
  const step = async (path, body) => { await keep(); show(await api(smUrl(ch, s, path), "POST", body)); };
  on("save", async () => { await keep(); show(s); toast("Đã lưu."); });
  on("rewrite", async () => { if (s.clips.length && !(await vfDialog("Viết lại kịch bản và mọi prompt của Short này?", "Viết lại"))) return; SM.step = 3; show(await api(smUrl(ch, s, "/rewrite"), "POST")); });
  on("pics", async () => {   // one after another, in their order (a browser drops downloads started together)
    for (const a of s.clips[Math.max(1, Math.min(SM.clip, s.clips.length)) - 1].attach.filter((x) => x.ready)) {
      const l = document.createElement("a"); l.href = smFile(ch, s, a.file + ".png", Date.now(), 1); l.download = ""; document.body.append(l); l.click(); l.remove();
      await new Promise((r) => setTimeout(r, 700));
    }
    toast("Đã tải ảnh về máy, kéo thả vào Flow theo thứ tự.");
  });
  on("make", () => step("/make"));
  for (const [k, where] of [["youtube", "YouTube Shorts"], ["facebook", "Facebook Reels của Page"]]) on(k, async () => {
    if (await vfDialog(`Đăng công khai Short này lên ${where}?`, "Đăng")) await step("/publish", { where: [k] });
  });
  on("remove", async () => {
    if (!(await vfDialog("Bỏ Short này? (chuyển vào thùng shorts/_bin, không xoá hẳn)", "Bỏ Short", true))) return;
    await api(smUrl(ch, s, "/remove"), "POST"); SM.keep = null; await smLoad(ch); smOpen(ch, "list");
  });
  el.querySelectorAll("[data-clip-tab]").forEach((b) => { b.onclick = () => act(async () => { await keep(); SM.clip = +b.dataset.clipTab; smDraw(ch); }); });
  el.querySelectorAll("[data-copy]").forEach((b) => { b.onclick = () => act(async () => {
    const id = b.dataset.copy, k = +id.slice(1) - 1, now = await keep();   // a look or line just changed is in the prompt that is copied
    await smCopy({ p: () => now.people[k].prompt, s: () => now.places[k].prompt, j: () => now.clips[k].json, w: () => now.clips[k].words, o: () => now.clips[k].opening }[id[0]]());
    toast("Đã copy, dán vào Flow.");
  }); });
  el.querySelectorAll("[data-use]").forEach((b) => { b.onclick = () => act(async () => { await keep(); show(await api(smUrl(ch, s, `/picture/${b.dataset.use}`), "POST")); toast("Đã đổi ảnh."); }); });
  el.querySelectorAll("[data-onflow]").forEach((b) => { b.onclick = () => act(async () => { await keep(); show(await api(smUrl(ch, s), "POST", { onflow: { [b.dataset.onflow]: !b.dataset.off } })); }); });
  const many = (list) => act(async () => {   // the clips brought in together, oldest download first, into the empty places
    const free = s.clips.map((c, k) => (c.have ? 0 : k + 1)).filter(Boolean), files = [...list].filter((f) => f.type.startsWith("video/")).sort((a, b) => a.lastModified - b.lastModified);
    if (!files.length) return;
    if (files.length > free.length) throw new Error(`Chỉ còn ${free.length} đoạn trống, bạn chọn ${files.length} video.`);
    await keep();
    for (const [k, f] of files.entries()) {
      toast(`Đang nhận video ${k + 1}/${files.length}…`);
      const form = new FormData(); form.append("file", f); smKeep(s = await api(smUrl(ch, s, `/clip/${free[k]}`), "POST", form));
    }
    SM.clip = free[0]; smDraw(ch); toast(`Đã nhận ${files.length} video. Xem lại từng đoạn cho đúng thứ tự.`);
  });
  el.querySelectorAll("[data-many]").forEach((i) => { i.onchange = () => many(i.files); });
  const send = (slot, list) => act(async () => {
    const files = [...list].slice(0, slot[0] === "c" || slot[0] === "g" ? 1 : 4), file = files[0];
    if (!file) return;
    const isClip = slot[0] === "c";
    if (isClip && list.length > 1) return setTimeout(() => many(list));
    if (!files.every((f) => f.type.startsWith(isClip ? "video/" : "image/"))) throw new Error(isClip ? "Ô này cần file video." : "Ô này cần file ảnh.");
    await keep();
    toast("Đang nhận file…");
    const form = new FormData(); files.forEach((f) => form.append("file", f));
    show(await api(smUrl(ch, s, isClip ? `/clip/${slot.slice(1)}` : `/picture/${slot}`), "POST", form));
    toast(isClip ? "Đã nhận video, đã cắt khung hình cuối." : files.length > 1 ? `Đã nhận ${files.length} ảnh, app đang so để chọn.` : "Đã nhận ảnh.");
  });
  el.querySelectorAll("[data-up]").forEach((i) => { i.onchange = () => send(i.dataset.up, i.files); });
  el.querySelectorAll(".sm-zone").forEach((z) => {
    z.ondragover = (e) => { e.preventDefault(); z.classList.add("over"); };
    z.ondragleave = () => z.classList.remove("over");
    z.ondrop = (e) => { e.preventDefault(); z.classList.remove("over"); send(z.dataset.zone, e.dataTransfer.files); };
  });
}

async function smCopy(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const t = document.createElement("textarea");   // the app opened by another machine's address: no clipboard API there
  t.value = text; t.style.cssText = "position:fixed;opacity:0"; document.body.append(t); t.select();
  const ok = document.execCommand("copy"); t.remove();
  if (!ok) throw new Error("Trình duyệt không cho copy: mở phần Xem prompt rồi chép tay.");
}
