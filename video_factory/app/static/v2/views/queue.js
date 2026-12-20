/* Kanban Production Queue: 4 clear columns (Needs Action | Running | Queued | Scheduled) */
import { $, $$, S, WAITING_STATUSES, ACTIVE_STATUSES, STATUS_META, STAGE_LABELS, api, runAction, refreshLive, esc, ago, myChannels, channelById, pushToFlowExtension } from "../api.js";

const qState = { cid: 0, q: "" };

function cardHtml(v) {
  const [stLbl, stCls] = STATUS_META[v.status] || [v.status, ""];
  const ch = channelById(v.channel_id);
  const pct = Math.max(0, Math.min(100, Math.round((v.progress || 0) * 100)));
  const isRun = ACTIVE_STATUSES.has(v.status);
  const isErr = v.status === "error";
  const isWait = WAITING_STATUSES.has(v.status);
  const fw = v.meta?.flow_wait;
  return `<article class="k-card" data-vid="${v.id}">
    <div class="between" style="gap:6px">
      <span class="tiny">#${v.id} · ${esc(ch?.name || "")}</span>
      <span class="badge ${fw ? "primary" : stCls}">${fw ? `Flow ${fw.done ?? 0}/${fw.total ?? 0}` : esc(stLbl)}</span>
    </div>
    <div class="k-title"><span style="opacity:.6">#${v.id}</span> ${esc(v.title || v.topic || "Chưa đặt tiêu đề")}</div>
    ${isRun ? `<div><div class="tiny" style="margin-bottom:4px">${esc(v.step || STAGE_LABELS[v.stage] || "Đang xử lý…")} (${pct}%)</div><div class="prog"><i style="width:${pct}%"></i></div></div>` : ""}
    ${isErr && v.error ? `<div class="tiny" style="color:var(--danger);word-break:break-word">${esc(String(v.error).slice(0, 120))}</div>` : ""}
    ${v.publish_at && v.status === "scheduled" ? `<div class="tiny">🕒 Hẹn đăng: <b>${esc(String(v.publish_at).replace("T", " ").slice(0, 16))}</b></div>` : ""}
    <div class="between" style="margin-top:2px">
      <span class="tiny">${ago(v.updated_at)}</span>
      <div class="row" style="gap:4px">
        ${fw ? `<button class="btn small primary" data-flow-v="${v.id}">⚡ Flow</button>` : ""}
        ${isErr ? `<button class="btn small warn" data-retry="${v.id}">Thử lại</button>` : ""}
        ${isWait && !isErr && !fw ? `<button class="btn small primary" data-open="${v.id}">Duyệt</button>` : `<button class="btn small" data-open="${v.id}">Mở</button>`}
        ${(isRun || v.status === "queued") ? `<button class="btn small danger" data-cancel="${v.id}" title="Huỷ tác vụ">×</button>` : ""}
      </div>
    </div>
  </article>`;
}

export function renderQueue(root, nav) {
  const chans = myChannels();
  root.innerHTML = `
    <div class="between" style="margin-bottom:14px">
      <div>
        <h1>Bảng Hàng đợi Sản xuất</h1>
        <div class="muted">Tách rõ việc cần bạn duyệt, video đang chạy, chờ lượt và lịch hẹn giờ.</div>
      </div>
      <div class="row">
        <button class="btn small primary" id="q-batch-btn" title="Chọn nhiều video, chọn bước và máy: chạy cả lô một lần">🖼 Chạy theo lô</button>
        <button class="btn small" id="q-refresh">↻ Làm mới</button>
      </div>
    </div>
    <div class="card" id="q-batch" hidden></div>

    <div class="toolbar">
      <input class="grow" id="q-search" value="${esc(qState.q)}" placeholder="Tìm theo tên video, chủ đề, mã #ID…">
      <select id="q-ch">
        <option value="0">Tất cả kênh (${chans.length})</option>
        ${chans.map((c) => `<option value="${c.id}" ${qState.cid === c.id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}
      </select>
    </div>

    <div class="kanban" id="kanban"></div>
  `;

  const draw = () => {
    const q = qState.q.trim().toLowerCase();
    let vids = (S.videos || []).filter((v) => v.status !== "published" && v.status !== "cancelled");
    if (qState.cid) vids = vids.filter((v) => v.channel_id === qState.cid);
    if (q) vids = vids.filter((v) => (`#${v.id} ${v.title || ""} ${v.topic || ""} ${channelById(v.channel_id)?.name || ""}`).toLowerCase().includes(q));

    const cols = [
      { key: "wait", title: "Cần bạn xử lý", hot: true, badge: "warn", items: vids.filter((v) => WAITING_STATUSES.has(v.status)) },
      { key: "run", title: "Đang chạy", hot: false, badge: "info", items: vids.filter((v) => ACTIVE_STATUSES.has(v.status)) },
      { key: "queued", title: "Chờ lượt", hot: false, badge: "", items: vids.filter((v) => v.status === "queued") },
      { key: "sched", title: "Đã hẹn giờ", hot: false, badge: "primary", items: vids.filter((v) => v.status === "scheduled") },
    ];

    const host = $("#kanban", root);
    host.innerHTML = cols.map((col) => `
      <section class="k-col ${col.hot && col.items.length ? "hot" : ""}">
        <div class="k-head">
          <strong style="font-size:13.5px">${col.title}</strong>
          <span class="badge ${col.items.length ? col.badge : ""}">${col.items.length}</span>
        </div>
        ${col.items.length ? col.items.map(cardHtml).join("") : '<div class="tiny" style="text-align:center;padding:24px 8px">Trống</div>'}
      </section>`).join("");

    $$("[data-open]", host).forEach((b) => { b.onclick = (e) => { e.stopPropagation(); nav(`#/v/${b.dataset.open}`); }; });
    $$("[data-flow-v]", host).forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        const vid = Number(b.dataset.flowV);
        const v = (S.videos || []).find((x) => x.id === vid);
        const fw = v?.meta?.flow_wait || {};
        pushToFlowExtension({
          cid: v?.channel_id || 0,
          vid,
          tab: fw.stage === "clips" ? "clips" : "scenes",
          scene_index: Array.isArray(fw.missing) && fw.missing.length ? fw.missing[0] : 0,
          auto_inject: true,
        });
      };
    });
    $$(".k-card", host).forEach((c) => { c.onclick = (e) => { if (!e.target.closest("button")) nav(`#/v/${c.dataset.vid}`); }; });
    $$("[data-retry]", host).forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        runAction(async () => { await api(`/api/videos/${b.dataset.retry}/retry`, "POST"); await refreshLive(); draw(); }, "Đã đưa video chạy lại.");
      };
    });
    $$("[data-cancel]", host).forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        runAction(async () => { await api(`/api/videos/${b.dataset.cancel}/cancel`, "POST"); await refreshLive(); draw(); }, "Đã huỷ video.");
      };
    });
  };

  draw();
  $("#q-batch-btn", root).onclick = () => { const p = $("#q-batch", root); p.hidden = !p.hidden; if (!p.hidden) drawBatch(p); };
  $("#q-search", root).oninput = (e) => { qState.q = e.target.value; draw(); };
  $("#q-ch", root).onchange = (e) => { qState.cid = Number(e.target.value); draw(); };
  $("#q-refresh", root).onclick = () => runAction(async () => { await refreshLive(); draw(); }, "Đã cập nhật hàng đợi.");
}

/* Lô (app/picbatch.py; owner, 2026-12-19): several videos of the queue, the steps to run for all of them (Ảnh,
   Giọng, Tiếng động, Nhạc nền, Dựng phim) and one machine for the GPU ones. Pictures are drawn in turns (one picture
   of each video, then the next round); the sound effects and music run one video after the other once every video is
   there; a rented machine is taken once and never waits for a voice. */
const BATCH_STATE = { waiting: "Chờ video đầu tiên tới bước ảnh", preparing: "Đang chuẩn bị (chưa dùng máy)", drawing: "Đang vẽ (video tới sau vào vẽ cùng)", done: "Đã vẽ xong ảnh", none: "", cancelled: "Đã huỷ" };
const AUDIO_STATE = { waiting: "Chờ đủ video tới bước tiếng động/nhạc", running: "Đang làm tiếng động/nhạc lần lượt", cancelled: "Đã huỷ", none: "" };
const STEP_KEYS = ["images", "voice", "sfx", "sound", "render"];
const STEP_NAMES = { images: "Ảnh", voice: "Giọng", sfx: "Tiếng động", sound: "Nhạc nền", render: "Dựng phim" };
const machineName = (m) => (m === "rent" ? "GPU thuê" : m === "local" ? "Máy này" : String(m || "").replace(/^peer:/, ""));
const batchSteps = new Set(["images"]);

async function drawBatch(p) {
  p.innerHTML = '<div class="tiny">Đang tải…</div>';
  let b = {}, peers = null;
  try { b = await api("/api/picbatch"); } catch { b = {}; }
  if (b.active) {
    const a = b.audio || {};
    const st = [BATCH_STATE[b.state], AUDIO_STATE[a.state]].filter(Boolean).join(" · ");
    p.innerHTML = `<div class="between"><h3 style="margin:0">Lô · ${esc(st)}</h3>
        <div class="row"><button class="btn small" id="qb-reload">↻</button><button class="btn small danger" id="qb-cancel">Huỷ lô</button></div></div>
      <div class="tiny" style="margin:6px 0">Máy: <b>${esc(machineName(b.machine))}</b> · bước: ${(b.steps || []).map((k) => esc(STEP_NAMES[k] || k)).join(", ")}</div>
      ${(b.rows || []).map((r) => {
        const tag = r.drawn ? ["Đã vẽ xong", "ok"] : b.state === "drawing" && r.steps.includes("images") ? ["Đang vẽ", "info"]
          : r.arrived ? ["Đã tới bước ảnh", "info"] : r.audio_arrived ? ["Đã tới bước âm thanh", "info"] : ["Chưa tới nơi", "warn"];
        return `<div class="between" style="padding:4px 0;border-top:1px solid var(--line, #2a2f3a)"><span>#${r.id} ${esc(String(r.title).slice(0, 60))}
          <span class="tiny">(${r.steps.map((k) => esc(STEP_NAMES[k] || k)).join(", ")})</span></span><span class="badge ${tag[1]}">${tag[0]}</span></div>`;
      }).join("")}`;
    $("#qb-reload", p).onclick = () => drawBatch(p);
    $("#qb-cancel", p).onclick = () => runAction(async () => { await api("/api/picbatch", "DELETE"); await refreshLive(); await drawBatch(p); }, "Đã huỷ lô.");
    return;
  }
  try { peers = await api("/api/peers"); } catch { peers = null; }
  const all = (b.choices || []).sort((x, y) => x.id - y.id);
  const others = (peers?.machines || []).filter((m) => m.lend !== false);
  const chName = (c) => esc(channelById(c.channel_id)?.name || "");
  const render = () => {
    const sel = [...batchSteps];
    const rows = all.map((c) => {
      const can = sel.filter((k) => !c.fits[k]);
      const no = sel.filter((k) => c.fits[k]).map((k) => `${STEP_NAMES[k]}: ${c.fits[k]}`);
      return { c, can, no };
    }).filter((r) => r.can.length);
    $("#qb-list", p).innerHTML = rows.length ? rows.map(({ c, can, no }) => `<label class="between" style="padding:4px 0;cursor:pointer;gap:8px">
        <span><input type="checkbox" name="qb-v" value="${c.id}"> #${c.id} · ${chName(c)} · ${esc(String(c.title).slice(0, 55))}</span>
        <span class="tiny" style="text-align:right">${can.map((k) => STEP_NAMES[k]).join(", ")}${no.length ? ` <span class="muted">(không: ${esc(no.join("; "))})</span>` : ""}${c.wait ? ` · đang chờ bước ${esc(STEP_NAMES[c.wait] || c.wait)}` : c.status === "script_review" ? " · chờ duyệt kịch bản" : ""}</span></label>`).join("")
      : '<div class="tiny">Không có video nào chạy được các bước đã chọn.</div>';
    $("#qb-go", p).disabled = !rows.length;
  };
  p.innerHTML = `<h3 style="margin:0 0 4px">Chạy nhiều video theo lô</h3>
    <div class="tiny" style="margin-bottom:8px">Chọn bước, chọn video, chọn máy. Ảnh: video nào tới bước ảnh là vẽ ngay, video tới sau vẽ xen kẽ cùng (mỗi video một ảnh); kịch bản video khác vẫn viết song song. Tiếng động / Nhạc: chờ đủ video rồi làm lần lượt trên cùng một máy.
      Giọng là bước riêng, không giữ máy GPU. Video dừng ở bước đầu tiên không chọn. Video chưa tới nơi sẽ vào lô khi tới.</div>
    <div class="row" style="gap:14px;flex-wrap:wrap;margin-bottom:6px">${STEP_KEYS.map((k) => `<label><input type="checkbox" name="qb-s" value="${k}" ${batchSteps.has(k) ? "checked" : ""}> ${STEP_NAMES[k]}</label>`).join("")}</div>
    <div id="qb-list"></div>
    <div class="row" style="margin:10px 0 6px;gap:14px;flex-wrap:wrap">
      <span class="tiny">Máy cho Ảnh / Tiếng động / Nhạc:</span>
      <label><input type="radio" name="qb-m" value="rent" checked> GPU thuê</label>
      <label><input type="radio" name="qb-m" value="local"> Máy này${peers?.me?.name ? ` (${esc(peers.me.name)})` : ""}</label>
      ${others.map((m) => `<label><input type="radio" name="qb-m" value="peer:${esc(m.name)}"> ${esc(m.name)}${m.working ? " (đang bận)" : ""}</label>`).join("")}
    </div>
    <button class="btn primary" id="qb-go">Chạy lô</button>`;
  p.querySelectorAll('input[name="qb-s"]').forEach((x) => { x.onchange = () => { x.checked ? batchSteps.add(x.value) : batchSteps.delete(x.value); render(); }; });
  render();
  $("#qb-go", p).onclick = () => runAction(async () => {
    const videos = [...p.querySelectorAll('input[name="qb-v"]:checked')].map((x) => Number(x.value));
    const steps = STEP_KEYS.filter((k) => batchSteps.has(k));
    const machine = p.querySelector('input[name="qb-m"]:checked')?.value || "rent";
    if (!steps.length) throw new Error("Chọn ít nhất một bước.");
    if (!videos.length) throw new Error("Chọn ít nhất một video.");
    const gpu = steps.some((k) => ["images", "sfx", "sound"].includes(k));
    if (gpu && machine === "rent" && !window.confirm(`Thuê GPU một lần cho ${videos.length} video (${steps.map((k) => STEP_NAMES[k]).join(", ")})? Tính tiền theo giờ, kể cả lúc khởi động máy.`)) return;
    await api("/api/picbatch", "POST", { videos, machine, steps });
    await refreshLive();
    await drawBatch(p);
  }, "Đã lập lô.");
}
