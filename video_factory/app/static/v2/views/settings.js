/* Searchable Settings Hub (Channel Parameters + Global System & Chrome Extension Guide) */
import { $, $$, S, api, runAction, loadAll, esc, toast } from "../api.js";

// Structured parameter catalog: every channel parameter searchable by keyword, grouped cleanly into Basic vs Advanced
export const SETTING_GROUPS = [
  {
    id: "core", title: "Cơ bản & Nội dung", icon: "📝",
    fields: [
      { key: "language", label: "Ngôn ngữ kênh", type: "lang", basic: true, kw: "ngon ngu thi truong rpm quoc gia ja de fr en vi" },
      { key: "country", label: "Quốc gia khán giả (cờ trên trang)", type: "select", basic: true, kw: "quoc gia co nuoc khan gia country flag",
        opts: [["", "Theo ngôn ngữ kênh"], ["VN", "Việt Nam"], ["JP", "Nhật Bản"], ["DE", "Đức"], ["RO", "Rumani"], ["PL", "Ba Lan"], ["KR", "Hàn Quốc"], ["CN", "Trung Quốc"], ["US", "Mỹ"], ["GB", "Anh"], ["FR", "Pháp"], ["ES", "Tây Ban Nha"], ["IT", "Ý"], ["BR", "Brazil"], ["RU", "Nga"], ["TH", "Thái Lan"], ["ID", "Indonesia"], ["NL", "Hà Lan"], ["HU", "Hungary"], ["CZ", "Séc"], ["TR", "Thổ Nhĩ Kỳ"]] },
      { key: "name_vi", label: "Tên kênh dịch tiếng Việt (hiện trong ngoặc)", type: "text", basic: true, kw: "ten kenh tieng viet dich nghia" },
      { key: "content_type", label: "Loại kênh", type: "select", basic: true, kw: "loai noi dung facts story news vietsub audiostory book",
        opts: [["facts", "Kiến thức / Explainer"], ["story", "Phim truyện AI nhiều tập"], ["news", "Tin tức"], ["vietsub", "Vietsub / Douyin"], ["audiostory", "Truyện Audio"], ["book", "Chuyển thể sách"]] },
      { key: "format", label: "Khung hình", type: "select", basic: true, kw: "khung hinh 16:9 9:16 short dai doc ngang",
        opts: [["long", "Video dài 16:9"], ["short", "Short dọc 9:16"]] },
      { key: "duration_min", label: "Độ dài mục tiêu (phút)", type: "number", basic: true, min: 1, max: 60, kw: "thoi luong phut mid-roll" },
      { key: "duration_max", label: "Độ dài tối đa (phút, 0 = cố định)", type: "number", basic: false, min: 0, max: 60, kw: "thoi luong toi da" },
      { key: "niche", label: "Chủ đề chính / Ngách", type: "text", wide: true, basic: true, kw: "ngach chu de chinh niche" },
      { key: "topics", label: "Các tuyến chủ đề (mỗi dòng 1 tuyến)", type: "textarea", wide: true, basic: true, kw: "tuyen chu de pillars content" },
      { key: "audience", label: "Khán giả mục tiêu", type: "text", wide: true, basic: false, kw: "khan gia nguoi xem doi tuong" },
      { key: "tone", label: "Giọng điệu & phong cách kể", type: "text", wide: true, basic: false, kw: "giong dieu van phong tone" },
      { key: "script_rules", label: "Quy tắc viết kịch bản riêng", type: "textarea", wide: true, basic: false, kw: "quy tac kich ban script rules dsgvo" },
      { key: "research", label: "AI tự tìm nguồn trên Web trước khi viết", type: "check", basic: true, kw: "research tim web nguon su that" },
      { key: "cite_sources", label: "Ghi nguồn tham khảo vào mô tả", type: "check", basic: false, kw: "nguon trich dan mo ta cite" },
      { key: "dialogue_drama", label: "Phim thoại trực tiếp (nhân vật tự nói, không 'X nói:')", type: "check", basic: false, kw: "thoai phim drama nhan vat" },
    ],
  },
  {
    id: "visual", title: "Hình ảnh, Đồ hoạ & Google Flow", icon: "🎨",
    fields: [
      { key: "explainer_graphics", label: "Đồ hoạ Bản đồ & Dữ liệu toàn màn hình (Explainer)", type: "check", basic: true, kw: "ban do bieu do chuoi cung ung explainer map chart 0 credit" },
      { key: "motion_graphics", label: "Đồ hoạ chuyển động (Hook, thẻ chương, số liệu)", type: "check", basic: true, kw: "motion graphics hyperframes chuyen dong the chuong" },
      { key: "edit_rhythm", label: "Nhịp dựng theo độ căng câu chuyện", type: "check", basic: false, kw: "nhip dung camera rhythm" },
      { key: "image_provider", label: "Nguồn vẽ ảnh", type: "select", basic: true, kw: "nguon anh comfyui flow api",
        opts: [["", "Mặc định hệ thống"], ["comfyui", "ComfyUI (GPU máy này)"], ["flow", "Google Flow (Thủ công qua Chrome Extension)"], ["placeholder", "Giả lập (không GPU)"]] },
      { key: "flow_url", label: "Link dự án Google Flow (dùng cho Chrome Extension)", type: "text", wide: true, basic: true, kw: "google flow url project extension chrome" },
      { key: "ai_clips", label: "Số clip AI tối đa mỗi video (0 = tắt)", type: "number", basic: false, min: 0, max: 200, kw: "clip video ai flow wan" },
      { key: "picture_hold", label: "Nhịp ảnh", type: "select", basic: true, kw: "nhip anh theo chuong canh chinh giu anh zoom cham",
        opts: [["", "Theo từng câu (hoặc dùng chung ảnh vài câu)"], ["chapter", "Ảnh theo chương: mỗi đoạn 3–4 phút giữ một ảnh nền, zoom chậm, cộng vài cảnh chính"]] },
      { key: "chapter_keys", label: "Số cảnh chính mỗi đoạn (Ảnh theo chương)", type: "number", basic: false, min: 0, max: 12, kw: "canh chinh moi doan chuong" },
      { key: "hook_pictures", label: "Số ảnh trong phút mở đầu (Ảnh theo chương)", type: "number", basic: false, min: 0, max: 15, kw: "anh mo dau hook" },
      { key: "picture_reuse", label: "Dùng chung ảnh: vài câu liền nhau cùng chỗ cùng lúc dùng một ảnh gốc, mỗi câu một khung cắt khác", type: "check", basic: false, kw: "dung chung anh cat khung reuse" },
      { key: "figure_style", label: "Cách vẽ người", type: "select", basic: true, kw: "cach ve nguoi bong den silhouette tranh ve xa",
        opts: [["", "Như bình thường"], ["silhouette", "Người dạng bóng đen, ngược sáng"], ["painterly", "Kiểu tranh vẽ, mặt mềm nét"], ["distant", "Ảnh thật, người ở xa / quay lưng / nghiêng"]] },
      { key: "style_prompt", label: "Prompt phong cách hình ảnh", type: "textarea", wide: true, basic: true, kw: "style prompt phong cach hinh anh" },
      { key: "negative_prompt", label: "Tránh vẽ (Negative prompt)", type: "text", wide: true, basic: false, kw: "negative prompt tranh ve" },
      { key: "look", label: "Tông màu tổng thể", type: "select", basic: false, kw: "mau sac cinematic warm vintage",
        opts: [["none", "Giữ nguyên"], ["cinematic", "Điện ảnh"], ["warm", "Ấm"], ["cool", "Lạnh"], ["vintage", "Hoài cổ"], ["bw", "Đen trắng"]] },
      { key: "transition", label: "Kiểu chuyển cảnh", type: "select", basic: false, kw: "chuyen canh cut fade slide",
        opts: [["cut", "Cắt thẳng"], ["mix", "Pha trộn"], ["fade", "Mờ dần"], ["slide", "Trượt"], ["zoom", "Zoom"]] },
      { key: "parallax", label: "Hiệu ứng chiều sâu 2.5D", type: "check", basic: false, kw: "parallax 2.5d chieu sau" },
      { key: "history_marks", label: "Hiện mốc năm & bản đồ nhỏ cho kênh lịch sử", type: "check", basic: false, kw: "lich su moc nam ban do" },
    ],
  },
  {
    id: "voice", title: "Giọng đọc, Nhạc & Phụ đề", icon: "🎙️",
    fields: [
      { key: "tts_engine", label: "Engine giọng đọc", type: "text", basic: true, kw: "giong doc tts aivis voicevox vieneu elevenlabs openai" },
      { key: "tts_voice", label: "Mã giọng đọc (Voice ID)", type: "text", basic: true, kw: "voice id giong doc" },
      { key: "tts_speed", label: "Tốc độ đọc (0.7–1.5)", type: "number", step: "0.05", min: 0.5, max: 2, basic: false, kw: "toc do doc speed" },
      { key: "voice_pace", label: "Nhịp đọc", type: "select", basic: false, kw: "nhip doc cham vua nhanh",
        opts: [["", "Mặc định"], ["calm", "Chậm rãi"], ["natural", "Tự nhiên"], ["brisk", "Nhanh gọn"]] },
      { key: "music_mood", label: "Tâm trạng nhạc nền", type: "select", basic: false, kw: "nhac nen music mood",
        opts: [["", "Tự chọn"], ["calm", "Êm dịu"], ["mysterious", "Bí ẩn / Phân tích"], ["dramatic", "Kịch tính"], ["epic", "Hùng tráng"], ["emotional", "Cảm xúc"]] },
      { key: "subtitle_enabled", label: "Bật phụ đề trên video", type: "check", basic: true, kw: "phu de subtitle sub" },
      { key: "subtitle_style", label: "Kiểu phụ đề", type: "select", basic: false, kw: "kieu phu de page karaoke word",
        opts: [["page", "Từng dòng rõ ràng"], ["karaoke", "Chạy màu theo chữ"], ["word", "Vài chữ cỡ lớn"]] },
      { key: "sub_numbers", label: "Tô nổi con số trong phụ đề", type: "check", basic: false, kw: "con so phu de highlight" },
      { key: "subtitle_highlight", label: "Màu nhấn phụ đề", type: "color", basic: false, kw: "mau phu de" },
    ],
  },
  {
    id: "thumb", title: "Tiêu đề, Thumbnail & Marketing", icon: "🖼️",
    fields: [
      { key: "marketing", label: "Bật đội Marketing AI (chọn tiêu đề & 3 mẫu thumbnail A/B)", type: "check", basic: true, kw: "marketing ab thumbnail tieu de" },
      { key: "title_style", label: "Kiểu đặt tiêu đề", type: "select", basic: false, kw: "tieu de title hook seo",
        opts: [["", "Tự chọn"], ["hook", "Hút click có kiểm soát"], ["seo", "Theo từ khoá tìm kiếm"], ["question", "Câu hỏi tò mò"], ["episode", "Theo tập"], ["emotional", "Cảm xúc"]] },
      { key: "title_rules", label: "Quy tắc tiêu đề riêng", type: "textarea", wide: true, basic: false, kw: "quy tac tieu de title rules" },
      { key: "thumb_color", label: "Màu nhấn Thumbnail", type: "color", basic: true, kw: "mau thumbnail accent" },
      { key: "thumb_layout", label: "Vị trí chữ Thumbnail", type: "select", basic: false, kw: "vi tri chu thumbnail left right bottom",
        opts: [["", "AI tự đặt né mặt"], ["left", "Bên trái"], ["right", "Bên phải"], ["bottom", "Phía dưới"]] },
      { key: "thumb_style", label: "Phong cách chữ Thumbnail", type: "select", basic: false, kw: "phong cach thumbnail bold poster cute",
        opts: [["", "Đậm nổi bật (Mặc định)"], ["poster", "Áp phích phim (có nhãn Tập)"], ["cute", "Dễ thương (viền tròn + icon)"]] },
      { key: "thumb_template", label: "Chỉ dẫn riêng cho Thumbnail", type: "textarea", wide: true, basic: false, kw: "mau thumbnail template" },
    ],
  },
  {
    id: "workflow", title: "Duyệt, Lịch đăng & Nguồn Douyin", icon: "⚙️",
    fields: [
      { key: "script_review", label: "Dừng chờ bạn duyệt kịch bản trước khi vẽ", type: "check", basic: true, kw: "duyet kich ban script review" },
      { key: "hold_for_review", label: "Giữ video xong để bạn duyệt trước khi đăng", type: "check", basic: true, kw: "duyet video truoc khi dang" },
      { key: "auto_publish", label: "Tự động đăng khi xong", type: "check", basic: false, kw: "tu dang auto publish" },
      { key: "privacy", label: "Chế độ hiển thị khi đăng YouTube", type: "select", basic: true, kw: "rieng tu cong khai private public unlisted",
        opts: [["private", "Riêng tư (Private)"], ["unlisted", "Không công khai (Unlisted)"], ["public", "Công khai (Public)"]] },
      { key: "publish_days", label: "Các thứ đăng trong tuần (vd: 3,5,7 hoặc CN)", type: "text", basic: false, kw: "lich dang ngay thu schedule" },
      { key: "publish_time", label: "Giờ đăng (HH:MM)", type: "text", basic: false, kw: "gio dang publish time" },
      { key: "keep_ready", label: "Số video luôn làm sẵn trước lịch (0 = tắt)", type: "number", min: 0, max: 20, basic: false, kw: "lam san keep ready" },
      { key: "shorts_teaser", label: "Tự cắt Short quảng bá từ video dài", type: "check", basic: false, kw: "short teaser cat video ngan" },
      { key: "sources", label: "Danh sách link nguồn (Douyin / Bilibili / Audio — nhóm bằng dòng # Tên nhóm)", type: "textarea", wide: true, basic: false, kw: "douyin bilibili nguon link crawl" },
      { key: "rights_ok", label: "Xác nhận quyền đăng lại nguồn Vietsub", type: "check", basic: false, kw: "ban quyen vietsub rights" },
    ],
  },
];

function renderField(f, val, defVal) {
  const changed = JSON.stringify(val ?? "") !== JSON.stringify(defVal ?? "");
  const cls = changed ? "field-changed" : "";
  const badge = changed ? '<span class="badge primary" style="margin-left:6px;font-size:10px">Đã đổi</span>' : "";
  if (f.type === "check") {
    return `<div class="${f.wide ? "wide" : ""}" data-fkey="${f.key}">
      <label class="toggle ${cls}">
        <input type="checkbox" data-k="${f.key}" ${val ? "checked" : ""}>
        <div><div style="font-weight:600;font-size:13px">${esc(f.label)}${badge}</div></div>
      </label>
    </div>`;
  }
  if (f.type === "lang") {
    const opts = Object.entries(S.languages || {}).map(([k, l]) => `<option value="${esc(k)}" ${val === k ? "selected" : ""}>${esc(l.label || k)} (${esc(k)})</option>`).join("");
    return `<div data-fkey="${f.key}"><label class="lbl">${esc(f.label)}${badge}</label><select class="${cls}" data-k="${f.key}">${opts}</select></div>`;
  }
  if (f.type === "select") {
    const opts = (f.opts || []).map(([v, t]) => `<option value="${esc(v)}" ${String(val ?? "") === String(v) ? "selected" : ""}>${esc(t)}</option>`).join("");
    return `<div data-fkey="${f.key}"><label class="lbl">${esc(f.label)}${badge}</label><select class="${cls}" data-k="${f.key}">${opts}</select></div>`;
  }
  if (f.type === "textarea") {
    return `<div class="${f.wide ? "wide" : ""}" data-fkey="${f.key}"><label class="lbl">${esc(f.label)}${badge}</label><textarea class="${cls}" rows="3" data-k="${f.key}">${esc(val ?? "")}</textarea></div>`;
  }
  if (f.type === "color") {
    return `<div data-fkey="${f.key}"><label class="lbl">${esc(f.label)}${badge}</label><div class="row" style="gap:8px"><input type="color" style="width:52px;height:36px;padding:2px" data-k="${f.key}" value="${esc(val || "#FFD23F")}"><span class="mono tiny">${esc(val || "")}</span></div></div>`;
  }
  return `<div class="${f.wide ? "wide" : ""}" data-fkey="${f.key}"><label class="lbl">${esc(f.label)}${badge}</label><input class="${cls}" type="${f.type || "text"}" data-k="${f.key}" value="${esc(val ?? "")}" ${f.min != null ? `min="${f.min}"` : ""} ${f.max != null ? `max="${f.max}"` : ""} ${f.step ? `step="${f.step}"` : ""}></div>`;
}

export function renderChannelSettings(host, ch, onSaved) {
  const cfg = { ...(S.channel_defaults || {}), ...(ch.config || {}) };
  const preQ = window.__settingSearch || "";
  window.__settingSearch = "";
  const state = { q: preQ, mode: "all", group: "" };

  host.innerHTML = `
    <div class="card" style="margin-bottom:14px">
      <div class="toolbar" style="margin-bottom:0">
        <input class="grow" id="set-q" value="${esc(preQ)}" placeholder="🔍 Tìm thông số tức thì (vd: giọng, thumbnail, lịch đăng, flow, đồ hoạ, phụ đề, douyin)…">
        <div class="row" style="gap:6px">
          <button class="btn small" id="set-mode-basic">Chỉ mục hay dùng</button>
          <button class="btn small primary" id="set-mode-all">Tất cả thông số</button>
          <button class="btn primary" id="set-save">Lưu thay đổi</button>
        </div>
      </div>
    </div>
    <div class="set-layout">
      <aside class="set-nav" id="set-nav"></aside>
      <div id="set-body"></div>
    </div>
  `;

  const draft = { ...cfg };
  let nameVal = ch.name;

  const capture = () => {
    const nm = $("#set-ch-name", host);
    if (nm) nameVal = nm.value.trim() || ch.name;
    $$("[data-k]", host).forEach((el) => {
      const k = el.dataset.k;
      if (el.type === "checkbox") draft[k] = el.checked;
      else if (el.type === "number") draft[k] = Number(el.value || 0);
      else draft[k] = el.value;
    });
  };

  const draw = () => {
    const q = state.q.trim().toLowerCase();
    const groups = SETTING_GROUPS.map((g) => {
      const fs = g.fields.filter((f) => {
        if (state.mode === "basic" && !f.basic && !q) return false;
        if (!q) return true;
        return (`${g.title} ${f.label} ${f.key} ${f.kw || ""}`).toLowerCase().includes(q);
      });
      return { ...g, fields: fs };
    }).filter((g) => g.fields.length);

    $("#set-nav", host).innerHTML = groups.map((g) =>
      `<button class="nav-item" style="border:none;background:${state.group === g.id ? "var(--primary-soft)" : "transparent"};text-align:left;width:100%" data-sg="${g.id}"><span>${g.icon}</span><span class="nav-lbl">${esc(g.title)}</span><span class="nav-badge">${g.fields.length}</span></button>`
    ).join("");

    const body = $("#set-body", host);
    if (!groups.length) {
      body.innerHTML = '<div class="empty card">Không tìm thấy thông số nào khớp từ khoá.</div>';
      return;
    }

    const nameBox = !q ? `<section class="set-group"><h3>Định danh kênh</h3><div class="set-grid"><div class="wide"><label class="lbl">Tên hiển thị của kênh</label><input id="set-ch-name" value="${esc(nameVal)}"></div></div></section>` : "";
    body.innerHTML = nameBox + groups.map((g) => `
      <section class="set-group" id="sg-${g.id}">
        <div class="card-head" style="margin-bottom:12px"><h2>${g.icon} ${esc(g.title)}</h2><span class="tiny">${g.fields.length} thông số</span></div>
        <div class="set-grid">${g.fields.map((f) => renderField(f, draft[f.key], S.channel_defaults?.[f.key])).join("")}</div>
      </section>`).join("");

    $$("[data-sg]", host).forEach((b) => {
      b.onclick = () => {
        state.group = b.dataset.sg;
        $(`#sg-${b.dataset.sg}`, host)?.scrollIntoView({ behavior: "smooth", block: "start" });
      };
    });
  };

  draw();
  $("#set-q", host).oninput = (e) => { capture(); state.q = e.target.value; draw(); };
  $("#set-mode-basic", host).onclick = () => {
    capture(); state.mode = "basic";
    $("#set-mode-basic", host).classList.add("primary");
    $("#set-mode-all", host).classList.remove("primary");
    draw();
  };
  $("#set-mode-all", host).onclick = () => {
    capture(); state.mode = "all";
    $("#set-mode-all", host).classList.add("primary");
    $("#set-mode-basic", host).classList.remove("primary");
    draw();
  };
  $("#set-save", host).onclick = () => runAction(async () => {
    capture();
    await api("/api/channels", "POST", { id: ch.id, name: nameVal, config: draft });
    await loadAll();
    if (onSaved) onSaved();
  }, "Đã lưu toàn bộ thông số kênh.");
}

export function renderSystemPage(root) {
  const s = S.settings || {};
  const aiReady = S.connections || {};
  const fields = [
    { key: "writer_ai", label: "AI viết kịch bản mặc định (vd: claude_code/claude-opus-5-5)", type: "text", kw: "ai claude codex writer" },
    { key: "reviewer_ai", label: "AI duyệt kịch bản mặc định", type: "text", kw: "ai reviewer" },
    { key: "fallback_ai", label: "AI dự phòng khi hết quota", type: "text", kw: "ai fallback quota" },
    { key: "image_backend", label: "Nguồn ảnh mặc định (comfyui / flow / api)", type: "text", kw: "anh comfyui flow" },
    { key: "gpu_rent", label: "Dùng GPU thuê ngoài (Vast.ai / RunPod)", type: "check", kw: "gpu thue vast runpod" },
    { key: "anthropic_api_key", label: "Anthropic API Key", type: "password", kw: "key anthropic claude" },
    { key: "codex_api_key", label: "OpenAI / Codex API Key", type: "password", kw: "key openai codex" },
    { key: "openai_tts_key", label: "OpenAI TTS / ElevenLabs Key", type: "password", kw: "key tts voice" },
  ];

  root.innerHTML = `
    <div class="between" style="margin-bottom:16px">
      <div>
        <h1>Hệ thống, AI & Chrome Extension</h1>
        <div class="muted">Quản lý cài đặt toàn xưởng, trạng thái kết nối AI và tiện ích Chrome cho Google Flow.</div>
      </div>
      <div class="row">
        <a class="btn small" href="/legacy">Mở giao diện cũ (/legacy)</a>
      </div>
    </div>

    <section class="card" style="border-color:rgba(99,102,241,.45);margin-bottom:16px">
      <div class="card-head">
        <div>
          <h2>🧩 Chrome Extension · Google Flow Studio Companion</h2>
          <div class="muted">Duyệt & bấm prompt từng Nhân vật / Ảnh cảnh / Clip ngay trên Chrome thật của bạn — không còn phụ thuộc auto Playwright.</div>
        </div>
        <span class="badge ok">Sẵn sàng cài</span>
      </div>
      <div class="grid-3">
        <div class="card" style="background:var(--surface-2);margin:0">
          <h3>Bước 1 · Mở Chrome</h3>
          <div class="muted">Mở <span class="mono">chrome://extensions</span> và bật công tắc <b>Developer mode</b> ở góc trên bên phải.</div>
        </div>
        <div class="card" style="background:var(--surface-2);margin:0">
          <h3>Bước 2 · Nạp tiện ích</h3>
          <div class="muted">Bấm <b>Load unpacked</b> rồi chọn thư mục:<br><code style="display:inline-block;margin-top:4px;word-break:break-all">extensions/vf_flow_companion</code></div>
        </div>
        <div class="card" style="background:var(--surface-2);margin:0">
          <h3>Bước 3 · Dùng cùng Google Flow</h3>
          <div class="muted">Mở tab <b>labs.google</b> → bấm icon Extension mở <b>Side Panel</b> → chọn Kênh/Video → duyệt prompt → <b>Nạp vào Flow</b> → <b>Lưu về Xưởng</b>.</div>
        </div>
      </div>
    </section>

    <section class="card" style="margin-bottom:16px">
      <div class="card-head"><h2>Trạng thái Nhà cung cấp AI</h2></div>
      <div class="row">
        ${Object.entries(aiReady).map(([k, v]) => `<span class="badge ${v.ready ? "ok" : ""}">${esc(v.label || k)}: ${v.ready ? "Sẵn sàng" : "Chưa nối"}</span>`).join("")}
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2>Cài đặt Xưởng (tìm nhanh)</h2>
        <div class="row">
          <input id="sys-q" style="width:240px" placeholder="🔍 Lọc thông số hệ thống…">
          <button class="btn primary" id="sys-save">Lưu cài đặt</button>
        </div>
      </div>
      <div class="set-grid" id="sys-grid"></div>
    </section>
  `;

  const draft = { ...s };
  const drawSys = (q = "") => {
    const low = q.trim().toLowerCase();
    const list = fields.filter((f) => !low || (`${f.label} ${f.key} ${f.kw}`).toLowerCase().includes(low));
    $("#sys-grid", root).innerHTML = list.map((f) => {
      if (f.type === "check") {
        return `<label class="toggle"><input type="checkbox" data-sk="${f.key}" ${draft[f.key] ? "checked" : ""}><div><b>${esc(f.label)}</b></div></label>`;
      }
      return `<div><label class="lbl">${esc(f.label)}</label><input type="${f.type}" data-sk="${f.key}" value="${esc(draft[f.key] ?? "")}" placeholder="${f.type === "password" ? "Để trống để giữ nguyên key cũ" : ""}"></div>`;
    }).join("");
  };
  drawSys();
  $("#sys-q", root).oninput = (e) => drawSys(e.target.value);
  $("#sys-save", root).onclick = () => runAction(async () => {
    const patch = {};
    $$("[data-sk]", root).forEach((el) => {
      const k = el.dataset.sk;
      if (el.type === "checkbox") patch[k] = el.checked;
      else if (el.type === "password") { if (el.value.trim()) patch[k] = el.value.trim(); }
      else patch[k] = el.value.trim();
    });
    await api("/api/settings", "POST", patch);
    await loadAll();
  }, "Đã lưu cài đặt hệ thống.");
}
