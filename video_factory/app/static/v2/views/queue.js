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
    <div class="k-title">${esc(v.title || v.topic || "Chưa đặt tiêu đề")}</div>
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
        <button class="btn small" id="q-refresh">↻ Làm mới</button>
      </div>
    </div>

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
  $("#q-search", root).oninput = (e) => { qState.q = e.target.value; draw(); };
  $("#q-ch", root).onchange = (e) => { qState.cid = Number(e.target.value); draw(); };
  $("#q-refresh", root).onclick = () => runAction(async () => { await refreshLive(); draw(); }, "Đã cập nhật hàng đợi.");
}
