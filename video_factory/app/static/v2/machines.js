/* Máy online: this machine and the owner's others found on Tailscale (/api/peers), with their card numbers
   (/api/peers/board) - the old page's laptop button, in the v2 top bar (owner, 2026-12-19). */
import { $, api, esc } from "./api.js";

let seen = null;
let board = [];

const state = (m) => (m.working ? "đang làm video" : m.lent_to ? `đang cho ${m.lent_to} mượn` : m.lend === false ? "không cho mượn" : "rảnh");

function gpuLine(name) {
  const b = board.find((x) => x.name === name);
  const g = b?.stats?.gpus?.[0];
  if (!g) return "";
  const card = String(g.name || "").replace(/^NVIDIA (GeForce )?/, "");
  const doing = (b.doing || []).map((d) => d.what + (d.pct != null ? ` ${d.pct}%` : "")).join(" · ");
  return `<small class="pm-gpu">${esc(card)} · ${g.temp != null ? Math.round(g.temp) + "°C" : "–"} · chạy ${g.util ?? "–"}% · ${g.mem_used_gb ?? "–"}/${g.mem_total_gb ?? "–"} GB${doing ? ` · ${esc(doing)}` : ""}</small>`;
}

function row(m, me) {
  const tag = me ? "div" : `a href="${esc(m.url)}" target="_blank" rel="noopener"`;
  const end = me ? "div" : "a";
  return `<${tag} class="pm"><span class="pm-dot${m.working || m.lent_to ? " busy" : ""}"></span>
    <span class="pm-body"><b>${esc(m.name)}</b>${me ? ' <small class="muted">(máy này)</small>' : ""}
    <small>${esc(state(m))} · bản ${esc(m.version || "")}${m.dns || m.ip ? ` · ${esc(m.ip || "")}` : ""}</small>${gpuLine(m.name)}</span>
    ${me ? "" : '<span class="pm-go">Mở ↗</span>'}</${end}>`;
}

function draw() {
  const p = $("#mach-panel");
  if (!p) return;
  const r = seen;
  p.innerHTML = `<div class="pm-head"><b>Máy đang online</b><button class="btn small" id="mach-again" type="button">Tìm lại</button></div>`
    + (r ? row(r.me, true) + (r.note ? `<p class="muted pm-note">${esc(r.note)}</p>`
      : (r.machines || []).map((m) => row(m, false)).join("") || '<p class="muted pm-note">Không thấy máy nào khác đang bật.</p>')
      : '<p class="muted pm-note">Đang tìm…</p>');
  $("#mach-again").onclick = (e) => { e.stopPropagation(); load(true); };
}

async function load(fresh) {
  if (fresh && seen) { seen = { ...seen, machines: [], note: "" }; draw(); $("#mach-panel .pm-head b").textContent = "Đang tìm lại…"; }
  try { seen = await api("/api/peers" + (fresh ? "?fresh=1" : "")); } catch { seen = null; }
  try { board = (await api("/api/peers/board")).machines || []; } catch { board = []; }
  const n = seen ? (seen.machines || []).length + 1 : 0;
  const btn = $("#mach-btn");
  if (btn) btn.innerHTML = `🖥️ <span class="mach-lbl">Máy online</span>${n ? ` <span class="kbd">${n}</span>` : ""}`;
  if (!$("#mach-panel").hidden) draw();
}

export function initMachines() {
  const bar = $(".topbar");
  if (!bar || $("#mach-btn")) return;
  const wrap = document.createElement("div");
  wrap.className = "mach-wrap";
  wrap.innerHTML = '<button class="cmd-trigger" id="mach-btn" type="button" aria-haspopup="true" aria-expanded="false" title="Máy của bạn đang bật (Tailscale)">🖥️ <span class="mach-lbl">Máy online</span></button><div class="mach-panel" id="mach-panel" hidden></div>';
  bar.insertBefore(wrap, $("#cmd-trigger"));
  const panel = $("#mach-panel");
  $("#mach-btn").onclick = (e) => {
    e.stopPropagation();
    const open = panel.hidden;
    panel.hidden = !open;
    $("#mach-btn").setAttribute("aria-expanded", String(open));
    if (open) { draw(); load(false); }
  };
  panel.onclick = (e) => e.stopPropagation();
  document.addEventListener("click", () => { if (!panel.hidden) { panel.hidden = true; $("#mach-btn").setAttribute("aria-expanded", "false"); } });
  load(false);
  setInterval(() => { if (!document.hidden) load(false); }, 60000);
}
