// "Tạo Short": the app finds the idea and writes the prompts (app/shortmaker.py); the owner makes the pictures and the
// clips on Flow by hand and drops them here; the app joins, reads, subtitles. Nothing is posted without the owner's click.
const SM_OPEN = new Set();   // the Shorts whose steps are unfolded
let smTimer = null, smOpened = null, smKinds = [];

const smUrl = (ch, s, rest = "") => `/api/channels/${ch.id}/shorts/${encodeURIComponent(s.id)}${rest}`;
const smFile = (ch, s, name, at, dl) => `${smUrl(ch, s, `/file/${name}`)}?t=${at || 0}${dl ? "&download=1" : ""}`;
const smViews = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + " triệu" : n >= 1e3 ? Math.round(n / 1e3) + " nghìn" : n);

function renderShorts(el, ch) {
  el.innerHTML = `<div class="card"><div class="head"><h2>1. Tìm ý tưởng</h2></div>
      <p class="muted">App xem Short nào 30 ngày qua có lượt xem vượt xa cỡ kênh và người xem đang gõ gì, rồi đưa 10 ý hợp kênh này.</p>
      <label for="sm-kind">Thể loại</label><select id="sm-kind" style="max-width:340px"></select>
      <p class="muted" id="sm-kind-note" style="margin:4px 0 10px"></p>
      <div id="sm-goods" hidden style="border:1px solid var(--line,#8884);border-radius:10px;padding:12px;margin-bottom:10px">
        <label for="sm-g-name">Tên sản phẩm</label><input id="sm-g-name" maxlength="120" placeholder="Vd: Bàn chải cọ khe đa năng">
        <label for="sm-g-facts" style="margin-top:8px">Sản phẩm làm được gì (app chỉ nói đúng những điều bạn ghi)</label>
        <textarea id="sm-g-facts" rows="2" placeholder="Vd: đầu chải cứng, cọ được khe gạch và chân vòi nước, cán dài 20 cm"></textarea>
        <label for="sm-g-link" style="margin-top:8px">Link bán hàng (không bắt buộc, tự gắn vào mô tả)</label><input id="sm-g-link" type="url" placeholder="https://">
        <label for="sm-g-pics" style="margin-top:8px">Ảnh sản phẩm, 1 đến 3 ảnh, ảnh đầu tiên rõ nhất</label><input id="sm-g-pics" type="file" accept="image/*" multiple></div>
      <label for="sm-wish">Bạn muốn làm về gì (không bắt buộc)</label>
      <textarea id="sm-wish" rows="2" placeholder="Để trống: app tự tìm. Hoặc gõ, vd: chuyện trẻ con trốn ngủ trưa"></textarea>
      <div class="row" style="margin-top:10px;flex-wrap:wrap;gap:8px">
        <button type="button" class="btn primary fit" id="sm-find">Tìm ý tưởng hot</button>
        <button type="button" class="btn fit" id="sm-own">Viết luôn theo ý tôi gõ</button></div>
      <div style="display:flex;gap:16px;flex-wrap:wrap;margin-top:12px">
        <label>Số đoạn <select id="sm-count">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<option ${n === 6 ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <label>Mỗi đoạn <select id="sm-sec">${[6, 8, 10, 15].map((n) => `<option value="${n}" ${n === 10 ? "selected" : ""}>${n} giây</option>`).join("")}</select></label>
        <label>Tiếng <select id="sm-voice"><option value="narrator">Giọng kể của kênh</option><option value="talk">Nhân vật tự nói</option><option value="none">Chỉ tiếng động</option></select></label></div>
      <div id="sm-ideas" style="margin-top:12px"></div></div>
    <div id="sm-list">${loading("Đang tải Short…")}</div>`;
  $("#sm-find").onclick = () => act(async () => { await api(`/api/channels/${ch.id}/shorts/ideas`, "POST", { wish: $("#sm-wish").value.trim(), kind: $("#sm-kind").value, product: smGoods() }); await drawShorts(ch); });
  $("#sm-kind").onchange = () => smKind(true);
  $("#sm-own").onclick = () => act(async () => {
    const t = $("#sm-wish").value.trim(); if (!t) throw new Error("Gõ ý của bạn trước.");
    await smNew(ch, { title: t.split("\n")[0].slice(0, 60), story: t });
  });
  drawShorts(ch).catch((e) => { const b = $("#sm-list"); if (b) b.innerHTML = `<div class="card muted" role="alert">Lỗi: ${esc(e.message)}</div>`; });
}

const smGoods = () => ({ name: $("#sm-g-name").value.trim(), facts: $("#sm-g-facts").value.trim(), link: $("#sm-g-link").value.trim() });

function smKind(voice) {   // the kind chosen: what it is, the product's fields, and who is heard in it by default
  const k = smKinds.find((x) => x.key === $("#sm-kind").value) || smKinds[0]; if (!k) return;
  $("#sm-kind-note").textContent = k.note;
  $("#sm-goods").hidden = !k.product;
  if (voice) { $("#sm-voice").value = k.voice; $("#sm-count").value = k.count; }
}

async function smNew(ch, idea) {
  const kind = $("#sm-kind").value, goods = smKinds.find((k) => k.key === kind)?.product, pics = goods ? [...$("#sm-g-pics").files].slice(0, 3) : [];
  if (goods && !pics.length) throw new Error("Chọn ít nhất một ảnh sản phẩm trước.");
  let s = await api(`/api/channels/${ch.id}/shorts`, "POST", { idea, count: +$("#sm-count").value, seconds: +$("#sm-sec").value, voice: $("#sm-voice").value, kind, product: smGoods() });
  if (goods) {   // the photos first: the AI looks at them when it writes
    for (const [k, p] of pics.entries()) { const form = new FormData(); form.append("file", p); await api(smUrl(ch, s, `/picture/g${k + 1}`), "POST", form); }
    s = await api(smUrl(ch, s, "/rewrite"), "POST");
  }
  SM_OPEN.add(s.id);
  toast("AI đang viết kịch bản và prompt.");
  await drawShorts(ch);
  document.querySelector(`.sm-card[data-sid="${CSS.escape(s.id)}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

const smHere = (ch) => route.page === "channel" && route.sub === "shorts" && curChannel()?.id === ch.id;

async function drawShorts(ch) {
  const d = await api(`/api/channels/${ch.id}/shorts`);
  const box = $("#sm-list"); if (!box || !smHere(ch)) return;
  if (!$("#sm-kind").options.length) {   // once a visit: the kinds, and what the last search was for
    smKinds = d.kinds;
    $("#sm-kind").innerHTML = [...new Set(smKinds.map((k) => k.group))].map((g) => `<optgroup label="${esc(g)}">${smKinds.filter((k) => k.group === g).map((k) => `<option value="${esc(k.key)}">${esc(k.label)}</option>`).join("")}</optgroup>`).join("");
    if (d.ideas.kind) $("#sm-kind").value = d.ideas.kind;
    const p = d.ideas.product || {};
    $("#sm-g-name").value = p.name || ""; $("#sm-g-facts").value = p.facts || ""; $("#sm-g-link").value = p.link || "";
    smKind(true);
  }
  if (smOpened !== ch.id) { smOpened = ch.id; const s = d.shorts.find((x) => x.state !== "posted"); if (s) SM_OPEN.add(s.id); }   // the one in hand
  drawIdeas(ch, d.ideas);
  box.innerHTML = d.shorts.length ? d.shorts.map((s) => smCard(ch, s)).join("") : '<div class="card muted">Chưa có Short nào. Chọn một ý tưởng ở trên.</div>';
  d.shorts.forEach((s) => smBind(ch, s));
  clearTimeout(smTimer);
  if (d.ideas.busy || d.shorts.some((s) => s.busy)) smTimer = setTimeout(() => smPoll(ch), 4000);
}

// While a step runs only the running parts are looked at again: words being typed elsewhere on the page stay
async function smPoll(ch) {
  if (!smHere(ch)) return;
  try {
    const d = await api(`/api/channels/${ch.id}/shorts`);
    if (!smHere(ch)) return;
    drawIdeas(ch, d.ideas);
    let more = !!d.ideas.busy;
    d.shorts.forEach((s) => {
      const card = document.querySelector(`.sm-card[data-sid="${CSS.escape(s.id)}"]`);
      if (s.busy) more = true;
      if (card && (card.dataset.busy || "") !== (s.busy || "")) smReplace(ch, s);
    });
    if (more) smTimer = setTimeout(() => smPoll(ch), 4000);
  } catch { smTimer = setTimeout(() => smPoll(ch), 8000); }
}

function smReplace(ch, s) {
  const card = document.querySelector(`.sm-card[data-sid="${CSS.escape(s.id)}"]`); if (!card) return;
  card.outerHTML = smCard(ch, s);
  smBind(ch, s);
  clearTimeout(smTimer);
  smTimer = setTimeout(() => smPoll(ch), 4000);
}

function drawIdeas(ch, d) {
  const box = $("#sm-ideas"); if (!box) return;
  const sig = JSON.stringify([d.at, d.busy, d.error]); if (box.dataset.sig === sig) return;
  box.dataset.sig = sig;
  const src = (x) => (x ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">Học từ Short ${smViews(x.views)} lượt xem của kênh ${smViews(x.subs)} người theo dõi</a>` : "");
  box.innerHTML = (d.busy ? loading("Đang tìm ý tưởng, khoảng 1-2 phút…") : "")
    + (d.error ? `<p role="alert" style="color:var(--danger,#c33)">Lỗi: ${esc(d.error)}</p>` : "")
    + (d.notes || []).map((n) => `<p class="muted">${esc(n)}</p>`).join("")
    + (d.ideas.length && !d.busy ? `<details ${SM_OPEN.size && !box.dataset.found ? "" : "open"}><summary style="cursor:pointer;margin-bottom:8px">${d.ideas.length} ý tưởng${d.kind ? " · " + esc(smKinds.find((k) => k.key === d.kind)?.label || "") : ""}, tìm ${ago(d.at)}</summary><div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr));gap:12px">${d.ideas.map((i, k) => `<div style="border:1px solid var(--line,#8884);border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:6px">
        <b>${esc(i.title)}</b><span><b>3 giây đầu:</b> ${esc(i.hook)}</span><span>${esc(i.story)}</span><span><b>Kết:</b> ${esc(i.twist)}</span>
        <span class="muted">${esc(i.why)}</span>${src(i.source)}
        <button type="button" class="btn fit" data-idea="${k}" style="margin-top:auto">Làm ý này</button></div>`).join("")}</div></details>` : "");
  if (d.busy) box.dataset.found = "1";   // looked for on this visit: shown unfolded when they come
  box.querySelectorAll("[data-idea]").forEach((b) => { b.onclick = () => act(() => { if (d.kind) { $("#sm-kind").value = d.kind; smKind(false); } return smNew(ch, d.ideas[+b.dataset.idea]); }); });   // an idea is made as the kind it was found for
}

function smState(s) {
  if (s.busy) return s.busy + "…";
  if (s.state === "posted") return "Đã đăng";
  if (s.state === "writing") return "Chưa viết xong";
  const left = s.clips.filter((c) => !c.have).length;
  if (left) return `Còn ${left}/${s.clips.length} đoạn`;
  return s.film && !s.old_film ? "Chờ bạn duyệt" : "Đủ đoạn, chờ ghép";
}

function smDrop(slot, label, kind) {   // a drop place that is also a file button (keyboard and touch)
  return `<label class="btn fit sm-drop" data-slot="${slot}" style="cursor:pointer">${label}<input type="file" accept="${kind}" class="sr-only" data-up="${slot}"></label>`;
}

function smCard(ch, s) {
  const open = SM_OPEN.has(s.id), dis = s.busy ? "disabled" : "";
  const pic = (kind, x, k) => {
    const slot = `${kind}${k + 1}`;
    return `<div class="sm-zone" data-zone="${slot}" style="border:1px solid var(--line,#8884);border-radius:10px;padding:12px;display:flex;gap:12px;flex-wrap:wrap">
      ${x.have ? `<img src="${smFile(ch, s, slot + ".png", x.have)}" alt="${esc(x.name)}" style="width:96px;max-height:170px;object-fit:contain;border-radius:6px">` : '<div class="muted" style="width:96px;min-height:120px;border:1px dashed currentColor;border-radius:6px;display:grid;place-items:center;text-align:center">Chưa có ảnh</div>'}
      <div style="flex:1;min-width:min(240px,100%)"><b>${kind === "p" ? "Nhân vật" : "Bối cảnh"}: ${esc(x.name)}</b>${x.own ? ' <span class="badge">ảnh có sẵn của kênh</span>' : ""}
        <details style="margin:6px 0"><summary>Xem prompt, sửa mô tả</summary><textarea rows="4" data-look="${kind}${k + 1}" aria-label="Mô tả ${esc(x.name)}">${esc(x.look)}</textarea><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(x.prompt)}</pre></details>
        <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="button" class="btn fit" data-copy="${slot}">Copy prompt ảnh</button>${smDrop(slot, x.have ? "Thay ảnh" : "Thả ảnh vào đây", "image/*")}
        ${x.have ? `<a class="btn fit" href="${smFile(ch, s, slot + ".png", x.have, 1)}">Tải ảnh</a>` : ""}</div></div></div>`;
  };
  const clip = (c, k) => {
    const n = k + 1;
    return `<div class="sm-zone" data-zone="c${n}" style="border:1px solid var(--line,#8884);border-radius:10px;padding:12px;display:flex;gap:12px;flex-wrap:wrap">
      ${c.have ? `<video src="${smFile(ch, s, `c${n}.mp4`, c.have)}" controls preload="metadata" playsinline style="width:150px;border-radius:6px" aria-label="Đoạn ${n}"></video>` : `<div class="muted" style="width:150px;min-height:180px;border:1px dashed currentColor;border-radius:6px;display:grid;place-items:center;text-align:center">Chưa có đoạn ${n}</div>`}
      <div style="flex:1;min-width:min(260px,100%)"><b>Đoạn ${n}</b>${c.continues ? ` <span class="badge">nối tiếp đoạn ${n - 1}</span>` : ""}<div>${esc(c.about)}</div>
        ${c.stale ? `<div role="alert" style="color:var(--danger,#c33)">Đoạn ${n - 1} đã được thay sau khi làm đoạn này: xem lại chỗ nối.</div>` : ""}
        <div class="muted" style="margin-top:6px">Ảnh gắn vào Flow, theo thứ tự:</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin:4px 0">${c.attach.map((a, i) => (a.ready
          ? `<a href="${smFile(ch, s, a.file + ".png", Date.now(), 1)}" title="Tải ảnh này" style="width:110px;text-align:center"><img src="${smFile(ch, s, a.file + ".png", Date.now())}" alt="" style="width:64px;height:84px;object-fit:cover;border-radius:6px;display:block;margin:auto">${i + 1}. ${esc(a.say)}</a>`
          : `<span class="muted" style="width:110px;text-align:center">${i + 1}. ${esc(a.say)}<br>(chưa có)</span>`)).join("") || '<span class="muted">Không cần ảnh nào.</span>'}</div>
        ${s.voice === "none" ? '<div class="muted">Không lời, chỉ tiếng động.</div>' : s.voice === "talk" ? (c.speaker ? `<label>${esc(c.speaker)} nói <textarea rows="2" data-clip="${n}" data-f="line">${esc(c.line)}</textarea></label><label>Phụ đề hiện từ giây <input type="number" min="0" max="${s.seconds}" step="0.1" value="${c.line_at}" data-clip="${n}" data-f="line_at" style="width:90px"></label>` : '<div class="muted">Đoạn này không có lời.</div>')
          : `<label>Lời kể <textarea rows="2" data-clip="${n}" data-f="narration">${esc(c.narration)}</textarea></label>`}
        <details style="margin:6px 0"><summary>Xem prompt JSON</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(c.json)}</pre></details>
        <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="button" class="btn primary fit" data-copy="j${n}">Copy JSON</button><button type="button" class="btn fit" data-copy="w${n}">Copy dạng câu</button>
          ${smDrop(`c${n}`, c.have ? "Thay đoạn" : "Thả video vào đây", "video/*")}</div></div></div>`;
  };
  const all = s.clips.length && s.clips.every((c) => c.have), film = s.film && !s.busy;
  const grid = "display:grid;gap:12px;margin:8px 0 16px";
  return `<div class="card sm-card" data-sid="${esc(s.id)}" data-busy="${esc(s.busy || "")}">
    <div class="head"><h2>${esc(s.title || "Short mới")}</h2><span class="badge">${esc(s.kind_label)}</span><span class="badge ${s.state === "posted" ? "" : "warn"}">${esc(smState(s))}</span></div>
    ${s.error ? `<p role="alert" style="color:var(--danger,#c33)">Lỗi: ${esc(s.error)}</p>` : ""}
    <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="button" class="btn fit" data-sm="fold" aria-expanded="${open}">${open ? "Thu gọn" : "Mở các bước"}</button>
      ${!s.clips.some((c) => c.have) ? `<button type="button" class="btn fit" data-sm="rewrite" ${dis}>Viết lại</button>` : ""}
      ${s.yt ? `<a class="btn fit" href="${esc(s.yt.url)}" target="_blank" rel="noopener">Xem trên YouTube</a>` : ""}${s.fb ? `<a class="btn fit" href="${esc(s.fb.url)}" target="_blank" rel="noopener">Xem trên Facebook</a>` : ""}
      <button type="button" class="btn fit" data-sm="remove" ${dis}>Bỏ Short này</button></div>
    ${s.needs_photo && (open || !s.photos.length) ? `<div class="sm-zone" data-zone="g1" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:12px">${s.photos.map((p) => `<img src="${smFile(ch, s, p.slot + ".png", p.have)}" alt="Ảnh sản phẩm" style="width:80px;height:80px;object-fit:contain;border-radius:6px;background:#fff">`).join("")}
      <div><b>Sản phẩm: ${esc(s.product?.name || "")}</b><div style="margin-top:6px">${smDrop("g1", s.photos.length ? "Thay ảnh chính" : "Thả ảnh sản phẩm", "image/*")}</div></div></div>` : ""}
    ${open && s.clips.length ? `<div style="margin-top:14px">
      <h3>2. Ảnh nhân vật và bối cảnh</h3><p class="muted">Copy prompt, tạo ảnh trên Flow, Gemini hoặc ChatGPT, chọn ảnh ưng rồi thả vào.</p>
      <div style="${grid}">${s.people.map((x, k) => pic("p", x, k)).join("")}${s.places.map((x, k) => pic("s", x, k)).join("")}</div>
      <h3>3. Tạo từng đoạn trên Flow</h3><p class="muted">Làm lần lượt từ đoạn 1, khung dọc 9:16, ${s.seconds} giây. Thả video vào là app cắt sẵn khung hình cuối cho đoạn nối tiếp.</p>
      <div style="${grid}">${s.clips.map(clip).join("")}</div>
      <h3>4. Ghép và đăng</h3>
      <div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-start">
        ${film ? `<video src="${smFile(ch, s, "short.mp4", s.film)}" controls preload="metadata" playsinline style="width:min(270px,100%);border-radius:8px" aria-label="Short đã ghép"></video>` : ""}
        <div style="flex:1;min-width:min(280px,100%)">
          <label>Chữ lớn 3 giây đầu <input data-f="hook" value="${esc(s.hook)}"></label>
          <label>Tiêu đề <input data-f="title" value="${esc(s.title)}" maxlength="91"></label>
          <label>Mô tả <textarea data-f="description" rows="4">${esc(s.description)}</textarea></label>
          ${s.needs_photo ? `<label>Link bán hàng <input type="url" data-f="link" value="${esc(s.product?.link || "")}" placeholder="https://"></label><p class="muted">Có link thì app thêm câu báo là link tiếp thị liên kết.</p>` : ""}
          <p class="muted">Hashtag từ khoá hot được app tự thêm lúc đăng.</p>
          ${s.old_film ? '<p role="alert">Có đoạn hoặc lời đã đổi sau lần ghép này: bấm Ghép lại.</p>' : ""}
          <div style="display:flex;gap:8px;flex-wrap:wrap"><button type="button" class="btn fit" data-sm="save" ${dis}>Lưu chữ</button>
            <button type="button" class="btn ${film && !s.old_film ? "" : "primary"} fit" data-sm="make" ${dis || (all ? "" : "disabled")}>${s.film ? "Ghép lại" : "Ghép Short"}</button>
            ${film && !s.old_film ? `<a class="btn fit" href="${smFile(ch, s, "short.mp4", s.film, 1)}">Tải Short</a>
              ${s.yt ? "" : `<button type="button" class="btn primary fit" data-sm="youtube">Đăng YouTube Shorts</button>`}${s.fb ? "" : `<button type="button" class="btn primary fit" data-sm="facebook">Đăng Facebook Reels</button>`}` : ""}</div>
        </div></div></div>` : ""}</div>`;
}

function smBind(ch, s) {
  const card = document.querySelector(`.sm-card[data-sid="${CSS.escape(s.id)}"]`); if (!card) return;
  const on = (k, fn) => { const b = card.querySelector(`[data-sm="${k}"]`); if (b) b.onclick = () => act(fn); };
  const words = () => {   // everything typed on the card
    const out = { people: {}, places: {}, clips: {} };
    card.querySelectorAll("[data-look]").forEach((t) => { out[t.dataset.look[0] === "p" ? "people" : "places"][t.dataset.look.slice(1)] = t.value; });
    card.querySelectorAll("[data-f]").forEach((t) => {
      if (t.dataset.clip) (out.clips[t.dataset.clip] ||= {})[t.dataset.f] = t.type === "number" ? +t.value : t.value;
      else out[t.dataset.f] = t.value;
    });
    return out;
  };
  const keep = async () => (card.querySelector("[data-f]") ? (s = await api(smUrl(ch, s), "POST", words())) : s);
  const step = async (path, body) => { await keep(); smReplace(ch, await api(smUrl(ch, s, path), "POST", body)); };
  on("fold", async () => { const now = SM_OPEN.has(s.id) ? await keep() : s; SM_OPEN.has(s.id) ? SM_OPEN.delete(s.id) : SM_OPEN.add(s.id); smReplace(ch, now); });
  on("save", async () => { smReplace(ch, await keep()); toast("Đã lưu."); });
  on("rewrite", async () => { if (s.clips.length && !(await vfDialog("Viết lại kịch bản và mọi prompt của Short này?", "Viết lại"))) return; smReplace(ch, await api(smUrl(ch, s, "/rewrite"), "POST")); });
  on("make", () => step("/make"));
  for (const [k, where] of [["youtube", "YouTube Shorts"], ["facebook", "Facebook Reels của Page"]]) on(k, async () => {
    if (await vfDialog(`Đăng công khai Short này lên ${where}?`, "Đăng")) await step("/publish", { where: [k] });
  });
  on("remove", async () => {
    if (!(await vfDialog("Bỏ Short này? (chuyển vào thùng shorts/_bin, không xoá hẳn)", "Bỏ Short", true))) return;
    await api(smUrl(ch, s, "/remove"), "POST"); await drawShorts(ch);
  });
  card.querySelectorAll("[data-copy]").forEach((b) => { b.onclick = () => act(async () => {
    const id = b.dataset.copy, k = +id.slice(1) - 1;
    const now = await keep();   // a look or line just changed is in the prompt that is copied
    const text = { p: () => now.people[k].prompt, s: () => now.places[k].prompt, j: () => now.clips[k].json, w: () => now.clips[k].words }[id[0]]();
    await smCopy(text); toast("Đã copy, dán vào Flow.");
  }); });
  const send = (slot, file) => act(async () => {
    if (!file) return;
    const isClip = slot[0] === "c";
    if (!file.type.startsWith(isClip ? "video/" : "image/")) throw new Error(isClip ? "Ô này cần file video." : "Ô này cần file ảnh.");
    await keep();
    toast("Đang nhận file…");
    const form = new FormData(); form.append("file", file);
    smReplace(ch, await api(smUrl(ch, s, isClip ? `/clip/${slot.slice(1)}` : `/picture/${slot}`), "POST", form));
    toast(isClip ? "Đã nhận đoạn, đã cắt khung hình cuối." : "Đã nhận ảnh.");
  });
  card.querySelectorAll("[data-up]").forEach((i) => { i.onchange = () => send(i.dataset.up, i.files[0]); });
  card.querySelectorAll(".sm-zone").forEach((z) => {
    z.ondragover = (e) => { e.preventDefault(); z.style.outline = "2px solid currentColor"; };
    z.ondragleave = () => { z.style.outline = ""; };
    z.ondrop = (e) => { e.preventDefault(); z.style.outline = ""; send(z.dataset.zone, e.dataTransfer.files[0]); };
  });
}

async function smCopy(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const t = document.createElement("textarea");   // the app opened by another machine's address: no clipboard API there
  t.value = text; t.style.cssText = "position:fixed;opacity:0"; document.body.append(t); t.select();
  const ok = document.execCommand("copy"); t.remove();
  if (!ok) throw new Error("Trình duyệt không cho copy: mở phần Xem prompt rồi chép tay.");
}
