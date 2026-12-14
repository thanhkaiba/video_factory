// "Bài đăng": picture posts of a channel (app/posts.py). The AI writes the lines and the status, Flow draws the
// scene (Google's marks are taken off by themselves), the owner drags the bubbles if they are off and approves:
// the post goes to the channel's Facebook Page. Nothing is posted without the owner's click.
const POST_W = 1080, POST_H = 1350;
const POST_STATE = { draft: "Chưa có ảnh", drawing: "Flow đang vẽ…", ready: "Chờ bạn duyệt", posted: "Đã đăng Facebook" };
let postsTimer = null;

function renderPosts(el, ch) {
  el.innerHTML = `<div class="card"><div class="head"><h2>Tạo bài đăng</h2></div>
      <p class="muted">Một ảnh chuyện ngày xưa có hai nhân vật của kênh nói với nhau, kèm status. AI viết lời và status → Flow vẽ (khoảng 3 phút, miễn phí) → tự xoá dấu Google → bạn kéo bong bóng nếu lệch, sửa chữ → bấm Đăng Facebook.</p>
      <label for="ps-idea">Ý tưởng (không bắt buộc)</label>
      <textarea id="ps-idea" rows="2" placeholder="Để trống: AI tự chọn một kỷ niệm chưa dùng. Hoặc gõ ý, vd: Bà Sửu ngồi xem ti vi, ông Khoát trên mái xoay ăng-ten hỏi 'lét chưa'"></textarea>
      <div class="row" style="margin-top:10px"><button type="button" class="btn primary fit" id="ps-go">${icon("plus")} AI viết và vẽ bài mới</button><span></span></div></div>
    <div id="ps-list">${loading("Đang tải bài đăng…")}</div>`;
  $("#ps-go").onclick = () => act(async () => {
    await api(`/api/channels/${ch.id}/posts`, "POST", { idea: $("#ps-idea").value.trim() });
    $("#ps-idea").value = "";
    await drawPosts(ch);
  }, "AI đã viết xong, Flow đang vẽ.");
  drawPosts(ch);
}

async function drawPosts(ch) {
  const box = $("#ps-list"); if (!box) return;
  const d = await api(`/api/channels/${ch.id}/posts`);
  const people = d.people || [];
  box.innerHTML = d.posts.length ? d.posts.map((p) => postCard(p, people)).join("") : '<div class="card muted">Chưa có bài đăng nào.</div>';
  d.posts.forEach((p) => bindPost(ch, p));
  clearTimeout(postsTimer);
  if (d.posts.some((p) => p.busy || p.state === "drawing"))
    postsTimer = setTimeout(() => { if (route.page === "channel" && route.sub === "posts" && curChannel()?.id === ch.id) drawPosts(ch); }, 5000);
}

function postCard(p, people) {
  const pic = p.state === "ready" || p.state === "posted";
  const who = (sel) => `<select class="ps-who">${[...new Set([...(p.people || []), ...people])].map((n) => `<option ${n === sel ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
  const lines = (p.lines || []).map((l, k) => `<div class="ps-line" style="display:flex;gap:6px;margin-top:6px"><span class="badge">${k + 1}</span>${who(l.who)}<input class="ps-said" value="${esc(l.said)}" style="flex:1"></div>`).join("");
  return `<div class="card ps-card" data-pid="${esc(p.id)}">
    <div class="head"><h2>${esc(p.topic || "Bài đăng")}</h2><span class="badge ${p.state === "posted" ? "" : "warn"}">${p.busy ? "Flow đang vẽ…" : POST_STATE[p.state] || p.state}</span></div>
    ${p.error ? `<div class="muted" role="alert" style="color:var(--danger,#c33)">Lỗi: ${esc(p.error)}</div>` : ""}
    <div style="display:flex;gap:16px;flex-wrap:wrap;align-items:flex-start">
      <div class="ps-pic" style="position:relative;width:min(432px,100%);aspect-ratio:${POST_W}/${POST_H};background:#0003;border-radius:8px;overflow:hidden;touch-action:none">
        ${pic ? `<img src="/api/channels/${encodeURIComponent(curChannel().id)}/posts/${encodeURIComponent(p.id)}/picture?t=${Date.now()}" alt="Ảnh bài đăng: ${esc(p.topic)}" style="width:100%;height:100%;display:block" draggable="false">${p.state === "ready" ? postHandles(p) : ""}`
              : `<div class="muted" style="padding:20px">${p.busy || p.state === "drawing" ? "Flow đang vẽ, khoảng 3 phút…" : "Chưa có ảnh."}</div>`}
      </div>
      <div style="flex:1;min-width:280px">
        ${p.state === "ready" ? '<p class="muted" style="margin:0 0 6px">Kéo chấm số để dời bong bóng, chấm ▾ để chỉ đuôi vào miệng người nói, chấm Logo để dời logo.</p>' : ""}
        <label>Lời thoại (theo thứ tự nói)</label>${lines}
        <label style="margin-top:10px">Status</label><textarea class="ps-status" rows="6">${esc(p.status)}</textarea>
        <details style="margin-top:8px"><summary>Cảnh gửi Flow</summary><textarea class="ps-scene" rows="5">${esc(p.scene)}</textarea></details>
        <div class="row" style="margin-top:10px;flex-wrap:wrap;gap:8px">
          ${p.state !== "posted" ? `<button type="button" class="btn fit" data-ps="save">Lưu chữ</button>
          <button type="button" class="btn fit" data-ps="draw" ${p.busy ? "disabled" : ""}>${pic ? "Vẽ lại ảnh" : "Vẽ ảnh"}</button>
          ${p.state === "ready" ? `<button type="button" class="btn primary fit" data-ps="publish">Đăng Facebook</button>` : ""}
          <button type="button" class="btn fit" data-ps="remove" ${p.busy ? "disabled" : ""}>Bỏ bài</button>`
          : `<a class="btn fit" href="${esc(p.fb?.url || "#")}" target="_blank" rel="noopener">Xem trên Facebook</a>`}
        </div>
      </div>
    </div></div>`;
}

function postHandles(p) {
  const pct = (x, y) => `left:${(x / POST_W) * 100}%;top:${(y / POST_H) * 100}%`;
  const dot = "position:absolute;transform:translate(-50%,-50%);cursor:grab;border-radius:50%;display:grid;place-items:center;font:700 12px/1 sans-serif;user-select:none;";
  let h = "";
  (p.layout || []).forEach((s, k) => {
    h += `<div class="ps-h" data-k="${k}" data-part="b" role="slider" aria-label="Bong bóng ${k + 1}" style="${dot}${pct(s[0], s[1])};width:26px;height:26px;background:#f5b400;color:#000;border:2px solid #000">${k + 1}</div>`;
    h += `<div class="ps-h" data-k="${k}" data-part="t" role="slider" aria-label="Đuôi bong bóng ${k + 1}" style="${dot}${pct(s[2], s[3])};width:20px;height:20px;background:#fff;color:#000;border:2px solid #f5b400">▾</div>`;
  });
  const m = p.mark || [POST_W - 100, POST_H - 100];
  h += `<div class="ps-h" data-part="m" role="slider" aria-label="Logo" style="${dot}${pct(m[0], m[1])};width:40px;height:22px;border-radius:6px;background:#000a;color:#fff;border:1px solid #fff">Logo</div>`;
  return h;
}

function bindPost(ch, p) {
  const card = document.querySelector(`.ps-card[data-pid="${CSS.escape(p.id)}"]`); if (!card) return;
  const url = `/api/channels/${ch.id}/posts/${encodeURIComponent(p.id)}`;
  const texts = () => ({
    lines: [...card.querySelectorAll(".ps-line")].map((r) => ({ who: r.querySelector(".ps-who").value, said: r.querySelector(".ps-said").value })),
    status: card.querySelector(".ps-status").value, scene: card.querySelector(".ps-scene").value });
  const on = (k, fn, msg) => { const b = card.querySelector(`[data-ps="${k}"]`); if (b) b.onclick = () => act(fn, msg); };
  on("save", async () => { await api(url, "POST", texts()); await drawPosts(ch); }, "Đã lưu và dựng lại chữ.");
  on("draw", async () => {
    if (p.state === "ready" && !(await vfDialog("Vẽ lại ảnh này bằng Flow? Ảnh cũ vẫn được giữ trong thư mục bài.", "Vẽ lại"))) return;
    await api(url, "POST", texts()); await api(url + "/draw", "POST"); await drawPosts(ch);
  }, "Flow đang vẽ.");
  on("publish", async () => {
    if (!(await vfDialog("Đăng ảnh này kèm status lên Facebook Page của kênh?", "Đăng"))) return;
    await api(url, "POST", texts()); const r = await api(url + "/publish", "POST"); await drawPosts(ch);
    if (r.fb?.url) toast("Đã đăng Facebook.");
  });
  on("remove", async () => { if (!(await vfDialog("Bỏ bài này? (chuyển vào thùng posts/_bin, không xoá hẳn)", "Bỏ bài", true))) return; await api(url + "/remove", "POST"); await drawPosts(ch); });
  // dragging the bubbles, their tails and the logo; each drop re-makes the picture on the server
  const pic = card.querySelector(".ps-pic"); if (!pic || p.state !== "ready") return;
  let layout = structuredClone(p.layout || []), mark = [...(p.mark || [POST_W - 100, POST_H - 100])];
  pic.querySelectorAll(".ps-h").forEach((h) => {
    h.onpointerdown = (e) => {
      e.preventDefault(); h.setPointerCapture(e.pointerId); h.style.cursor = "grabbing";
      const r = pic.getBoundingClientRect();
      const at = (ev) => [Math.round(Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)) * POST_W), Math.round(Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height)) * POST_H)];
      h.onpointermove = (ev) => { const [x, y] = at(ev); h.style.left = `${(x / POST_W) * 100}%`; h.style.top = `${(y / POST_H) * 100}%`; };
      h.onpointerup = async (ev) => {
        h.onpointermove = h.onpointerup = null; h.style.cursor = "grab";
        const [x, y] = at(ev), k = +h.dataset.k;
        if (h.dataset.part === "b") { layout[k][0] = x; layout[k][1] = y; }
        else if (h.dataset.part === "t") { layout[k][2] = x; layout[k][3] = y; }
        else mark = [x, y];
        try { await api(url, "POST", { layout, mark }); pic.querySelector("img").src = `${url}/picture?t=${Date.now()}`; }
        catch (err) { toast("Lỗi: " + err.message, 0, true); }
      };
    };
  });
}
