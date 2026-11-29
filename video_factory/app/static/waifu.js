/* Neon Idol Studio: the characters who keep the studio company, and the manga-page cover of the overview.
   Loaded after studio.js, before app.js / hub.js. Built-in pictures are official character art from each series'
   Fandom wiki; the owner can add more (still or GIF) from a link on the portal. Credits sit at the bottom of every
   page; this is a personal, non-commercial studio. Only adult characters are built in. */
(() => {
  'use strict';
  const W = '/static/art/waifu/';
  // cut: a render on a transparent background (stands free); otherwise shown inside a slanted frame
  const G = '/static/art/gif/';
  const BUILT = [
    { id: 'raiden', name: 'Raiden Shogun', jp: '雷電将軍', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Raiden_Shogun', cut: true, fx: true, line: 'Vĩnh hằng là… lịch đăng đều đặn.', color: '#8b5cf6', gif: 'raiden2' },
    { id: 'rosaria', name: 'Rosaria', jp: 'ロサリア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Rosaria', cut: true, fx: true, line: 'Tăng ca à? …Chỉ lần này thôi đấy.', color: '#be123c' },
    { id: 'yae', name: 'Yae Miko', jp: '八重神子', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Yae_Miko', cut: true, fx: true, line: 'Một câu chuyện hay… ta thích lắm đó.', color: '#ec4899', gif: 'yae1' },
    { id: 'shenhe', name: 'Shenhe', jp: '申鶴', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Shenhe', cut: true, fx: true, line: 'Ta sẽ trông chừng hàng đợi giúp ngươi.', color: '#60a5fa' },
    { id: 'eula', name: 'Eula', jp: 'エウルア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Eula', cut: true, fx: true, line: 'Mối thù này… ta sẽ ghi nhớ. Làm video đi.', color: '#38bdf8' },
    { id: 'yelan', name: 'Yelan', jp: '夜蘭', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Yelan', cut: true, fx: true, line: 'Thông tin là vũ khí. Kịch bản đâu?', color: '#3b82f6' },
    { id: 'clorinde', name: 'Clorinde', jp: 'クロリンデ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Clorinde', cut: true, fx: true, line: 'Một phát, trúng đích. Như tiêu đề hay.', color: '#6366f1' },
    { id: 'arlecchino', name: 'Arlecchino', jp: 'アルレッキーノ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Arlecchino', cut: true, fx: true, line: 'Đúng hạn. Không ngoại lệ.', color: '#dc2626' },
    { id: 'navia', name: 'Navia', jp: 'ナヴィア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Navia', cut: true, fx: true, line: 'Lên sóng thật lộng lẫy nào!', color: '#eab308' },
    { id: 'dehya', name: 'Dehya', jp: 'ディシア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Dehya', cut: true, fx: true, line: 'Việc khó cứ để tôi lo.', color: '#ea580c' },
    { id: 'mavuika', name: 'Mavuika', jp: 'マーヴィカ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Mavuika', cut: true, fx: true, line: 'Đốt cháy bảng xếp hạng nào!', color: '#f97316' },
    { id: 'xilonen', name: 'Xilonen', jp: 'シロネン', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Xilonen', cut: true, fx: true, line: 'Rèn xong rồi. Bản dựng đẹp chứ?', color: '#f59e0b' },
    { id: 'jingliu', name: 'Jingliu', jp: '鏡流', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Jingliu', cut: true, fx: true, line: 'Trăng lên rồi. Xuất bản thôi.', color: '#60a5fa' },
    { id: 'acheron', name: 'Acheron', jp: '黄泉', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Acheron', cut: true, wide: true, line: 'Một nhát kiếm, một video hoàn hảo.', color: '#a855f7' },
    { id: 'tifa', name: 'Tifa Lockhart', jp: 'ティファ・ロックハート', series: 'Final Fantasy VII', wiki: 'https://finalfantasy.fandom.com/wiki/Tifa_Lockhart', cut: true, line: 'Sẵn sàng tung cú đấm vào thuật toán chưa?', color: '#c2410c', gif: 'tifa1' },
    { id: '2b', name: '2B', jp: 'ヨルハ二号B型', series: 'NieR:Automata', wiki: 'https://nier.fandom.com/wiki/YoRHa_No.2_Type_B', cut: true, line: 'Nhiệm vụ: xuất bản. Vinh quang cho kênh.', color: '#94a3b8', gif: '2b1' },
    { id: 'lisa', name: 'Lisa Minci', jp: 'リサ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Lisa', cut: true, fx: true, line: 'Tài liệu đủ rồi, cưng ơi. Viết đi.', color: '#9333ea' },
    { id: 'ningguang', name: 'Ningguang', jp: '凝光', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Ningguang', cut: true, fx: true, line: 'Mỗi lượt xem đều là lợi nhuận.', color: '#ca8a04' },
    { id: 'jean', name: 'Jean', jp: 'ジン', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Jean', cut: true, fx: true, line: 'Việc hôm nay không để ngày mai.', color: '#2dd4bf' },
    { id: 'beidou', name: 'Beidou', jp: '北斗', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Beidou', cut: true, fx: true, line: 'Giương buồm! Video này ra khơi!', color: '#b91c1c' },
    { id: 'candace', name: 'Candace', jp: 'キャンディス', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Candace', cut: true, fx: true, line: 'Ta sẽ canh giữ kênh này.', color: '#0ea5e9' },
    { id: 'jade', name: 'Jade', jp: 'ジェイド', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Jade', cut: true, fx: true, line: 'Mọi thứ đều có giá. Kể cả lượt xem.', color: '#a855f7' },
    { id: 'ruanmei', name: 'Ruan Mei', jp: 'ルアン・メェイ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Ruan_Mei', cut: true, fx: true, line: 'Thử nghiệm thêm một tập nữa nhé.', color: '#14b8a6' },
    { id: 'aglaea', name: 'Aglaea', jp: 'アグライア', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Aglaea', cut: true, fx: true, line: 'Dệt câu chuyện bằng sợi vàng.', color: '#d4a017' },
    { id: 'yor', name: 'Yor Forger', jp: 'ヨル・フォージャー', series: 'SPY×FAMILY', wiki: 'https://spy-x-family.fandom.com/wiki/Yor_Forger', cut: true, line: 'Hôm nay ta "xử lý" kịch bản nào đây?', color: '#e0354f', gif: 'yor1' },
    { id: 'albedo', name: 'Albedo', jp: 'アルベド', series: 'Overlord', wiki: 'https://overlordmaruyama.fandom.com/wiki/Albedo', cut: true, line: 'Mọi video đều thuộc về ngài, đạo diễn ♡', color: '#a78bfa' },
    { id: 'makima', name: 'Makima', jp: 'マキマ', series: 'Chainsaw Man', wiki: 'https://chainsaw-man.fandom.com/wiki/Makima', cut: true, line: 'Ngoan nào. Bấm Tạo video đi.', color: '#ef4444', gif: 'makima1' },
    { id: 'aerith', name: 'Aerith Gainsborough', jp: 'エアリス', series: 'Final Fantasy VII', wiki: 'https://finalfantasy.fandom.com/wiki/Aerith_Gainsborough', cut: true, line: 'Ý tưởng nở hoa rồi kìa!', color: '#f472b6' },
    { id: 'mitsuri', name: 'Mitsuri Kanroji', jp: '甘露寺蜜璃', series: 'Demon Slayer', wiki: 'https://kimetsu-no-yaiba.fandom.com/wiki/Mitsuri_Kanroji', cut: true, line: 'Kênh mới hả? Tim mình đập thình thịch luôn!', color: '#f472b6' },
    { id: 'kafka', name: 'Kafka', jp: 'カフカ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Kafka', cut: true, wide: true, line: 'Nghe lời tôi nhé… bấm Tạo video.', color: '#be185d' },
    { id: 'blackswan', name: 'Black Swan', jp: 'ブラックスワン', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Black_Swan', cut: true, wide: true, line: 'Ký ức của khán giả… để tôi giữ giúp.', color: '#7c3aed' },
    { id: 'himeko', name: 'Himeko', jp: '姫子', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Himeko', cut: true, wide: true, line: 'Cà phê pha rồi. Làm việc thôi!', color: '#dc2626' },
    { id: 'hancock', name: 'Boa Hancock', jp: 'ボア・ハンコック', series: 'One Piece', wiki: 'https://onepiece.fandom.com/wiki/Boa_Hancock', cut: false, line: 'Video của ta đương nhiên phải triệu view.', color: '#dc2626', gif: 'hancock1' },
    { id: 'robin', name: 'Nico Robin', jp: 'ニコ・ロビン', series: 'One Piece', wiki: 'https://onepiece.fandom.com/wiki/Nico_Robin', cut: false, line: 'Mình đã đọc hết nguồn rồi. Viết thôi.', color: '#6366f1' },
    { id: 'nami', name: 'Nami', jp: 'ナミ', series: 'One Piece', wiki: 'https://onepiece.fandom.com/wiki/Nami', cut: false, line: 'Lượt xem là kho báu. Đi săn thôi!', color: '#fb923c' },
  ];
  // animated pictures (Tenor), shown on the cover's little screen and by the guide
  const GIFS = {
    yor1: 'https://tenor.com/search/yor-forger-gifs', tifa1: 'https://tenor.com/search/tifa-lockhart-gifs', yae1: 'https://tenor.com/search/yae-miko-gifs', yae2: 'https://tenor.com/search/yae-miko-gifs',
    raiden2: 'https://tenor.com/search/raiden-shogun-gifs', hancock1: 'https://tenor.com/search/boa-hancock-gifs', '2b1': 'https://tenor.com/search/2b-nier-gifs', makima1: 'https://tenor.com/search/makima-gifs',
  };
  // more than one picture of the same character: the cover shows a different one on each page
  const ALTS = { yae: ['yae-2'], raiden: ['raiden-2'], shenhe: ['shenhe-2'], ningguang: ['ningguang-2'], lisa: ['lisa-2'], beidou: ['beidou-2'] };
  let turn = Math.floor(Math.random() * 6);
  addEventListener('hashchange', () => { turn++; });
  const look = (m) => {
    const alts = ALTS[m.id] || [], i = turn % (alts.length + 1);
    return i ? { src: `${W}${alts[i - 1]}.webp`, cut: false, fx: false, wide: false } : { src: srcOf(m), cut: m.cut, fx: m.fx, wide: m.wide };
  };
  const gifOf = (m) => (m.gif ? `${G}${m.gif}.webp` : m.kind === 'gif' ? m.src : '');
  const LINES = ['Hôm nay mình làm gì đây?', 'Một video nữa nhé, đạo diễn ♡', 'Mình sẵn sàng rồi!', 'Lên sóng thôi!'];
  let custom = [];  // the owner's own pictures, from the portal (vf/<uid>/art)
  const all = () => [...custom, ...BUILT];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const KEY = 'vf-waifu';
  const current = () => { const l = all(); try { return l.find((m) => m.id === localStorage.getItem(KEY)) || l[0]; } catch { return l[0]; } };
  const srcOf = (m) => m.src || `${W}${m.id}.webp`;
  const pick = (id) => { try { localStorage.setItem(KEY, id); } catch {} paint(); };
  const step = (d) => { const l = all(), i = l.indexOf(current()); pick(l[(i + d + l.length) % l.length].id); };
  const R = () => window.VF_REMOTE;
  const owner = () => !!R()?.uid?.() && R().role?.() === 'owner';

  function figure(m, cls = '') {
    return `<figure class="wf-muse ${m.cut ? 'cut' : 'framed'} ${cls}" style="--muse:${m.color}"><img src="${esc(srcOf(m))}" alt="${esc(m.name)}${m.series ? ` (${esc(m.series)})` : ''}" decoding="async"></figure>`;
  }

  // ---------------------------------------------------------------- the overview's cover: a key visual
  // A still, cinematic splash like a game's character screen: she stands large on the right, rim-lit in her
  // colour, her name in giant outline letters behind her, two slashes of colour, a HUD frame; the words sit on
  // the dark left side where they stay readable. Nothing moves.
  function hero(hub = false) {
    const m = current(), v = look(m);
    return `<section class="kv ${v.cut ? 'cut' : 'framed'} ${v.wide ? 'wide' : ''} ${v.fx ? 'fx' : ''}" style="--muse:${m.color}" aria-labelledby="kv-title" data-hub="${hub ? 1 : ''}">
      <figure class="kv-char"><img src="${esc(v.src)}" alt="${esc(m.name)}${m.series ? ` (${esc(m.series)})` : ''}"></figure>
      <div class="kv-copy">
        <h1 id="kv-title">Hôm nay mình<br><em>quay gì đây</em>?</h1>
        <div class="kv-actions"><a class="btn primary kv-cta" href="${hub ? '#/hub/new' : '#/c/new/settings'}">✚ Tạo kênh mới</a><a class="btn" href="${hub ? '#/hub/queue' : '#/queue'}">Hàng đợi ▸</a><button type="button" class="btn" data-tour-replay>？</button></div>
      </div>
      <div class="kv-switch"><button type="button" class="wf-prev" aria-label="Nhân vật trước">‹</button><button type="button" class="wf-pick" aria-label="Chọn nhân vật">✦</button><button type="button" class="wf-next" aria-label="Nhân vật sau">›</button></div>
    </section>`;
  }
  function brand() {
    return `<div class="brand wf-brand"><span class="logo" aria-hidden="true">✦</span><div>Video Factory<small>NEON IDOL STUDIO</small></div></div>`;
  }
  function sideCard() {
    const m = current();
    return `<button type="button" class="wf-card" style="--muse:${m.color}" aria-label="Đổi nhân vật đồng hành (${esc(m.name)})">${figure(m, 'mini')}<span class="wf-card-info"><span class="wf-stars" aria-hidden="true">★★★★★</span><strong>${esc(m.name)}</strong><small>${esc(m.series)}</small></span></button>`;
  }

  // ---------------------------------------------------------------- picker (and the owner's "add from a link")
  function dialog() {
    let d = document.getElementById('wf-picker');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'wf-picker'; d.className = 'wf-picker';
      document.body.append(d);
      d.addEventListener('click', (ev) => {
        const del = ev.target.closest('[data-wf-del]');
        if (del) { ev.stopPropagation(); return remove(del.dataset.wfDel); }
        if (ev.target.closest('[data-wf-add]')) return importer();
        if (ev.target.closest('[data-wf-back]')) return picker();
        const b = ev.target.closest('[data-wf]');
        if (b) { pick(b.dataset.wf); d.close(); return; }
        if (ev.target === d || ev.target.closest('[data-close]')) d.close();
      });
    }
    return d;
  }
  function picker() {
    const d = dialog(), cur = current();
    d.innerHTML = `<div class="wf-picker-head"><div><span class="mg-eyebrow">GACHA · 推しを選んで</span><h2>Chọn nhân vật đồng hành</h2></div><button type="button" class="btn icon-only" data-close aria-label="Đóng">×</button></div>
      <div class="wf-grid">${owner() ? '<button type="button" class="wf-add" data-wf-add><span>＋</span><strong>Thêm từ link</strong><small>ảnh hoặc GIF</small></button>' : ''}
      ${all().map((m) => `<button type="button" data-wf="${esc(m.id)}" aria-pressed="${m.id === cur.id}" style="--muse:${m.color}"><img src="${esc(srcOf(m))}" alt="" loading="lazy">${gifOf(m) ? '<em class="wf-gif">GIF</em>' : ''}<span><strong>${esc(m.name)}</strong><small>${esc(m.series)}</small></span>${m.own && owner() ? `<i data-wf-del="${esc(m.id.slice(2))}" role="button" aria-label="Xoá ${esc(m.name)}" title="Xoá ảnh này">×</i>` : ''}</button>`).join('')}</div>`;
    if (!d.open) d.showModal();
  }
  async function remove(id) {
    const m = custom.find((x) => x.id === 'c_' + id);
    if (!m || !confirmInline(`Xoá ảnh "${m.name}" khỏi studio?`)) return;
    try { await R().fn('artDelete', { id }); await loadCustom(); picker(); } catch (e) { alertInline(e.message); }
  }
  const confirmInline = (t) => window.confirm(t);
  const alertInline = (t) => { const n = document.querySelector('#wf-picker .wf-err'); if (n) n.textContent = t; else window.alert(t); };

  // The owner pastes a link: the server fetches the picture, this page finds the character in it (skin, faces,
  // detail, colour; upper part favoured) and proposes a 3:4 frame that can be dragged and zoomed. A picture with a
  // transparent background is kept whole (it stands free); a GIF is kept as it is, so it still moves.
  function importer() {
    const d = dialog();
    d.innerHTML = `<div class="wf-picker-head"><div><span class="mg-eyebrow">新キャラ · THÊM NHÂN VẬT</span><h2>Thêm ảnh từ link</h2></div><button type="button" class="btn icon-only" data-close aria-label="Đóng">×</button></div>
      <div class="wf-import">
        <div class="wf-url"><input id="wf-url" type="url" placeholder="Dán link ảnh (.jpg .png .webp .gif): chuột phải vào ảnh → Sao chép địa chỉ hình ảnh"><button type="button" class="btn primary" id="wf-load">Tải ảnh</button></div>
        <p class="wf-err" role="alert"></p>
        <div class="wf-work" hidden>
          <div class="wf-stagebox"><canvas id="wf-canvas"></canvas><div class="wf-crop" id="wf-crop"><span>kéo để chỉnh</span></div></div>
          <div class="wf-form">
            <p class="wf-found" id="wf-found"></p>
            <label>Phóng to / thu nhỏ khung<input id="wf-zoom" type="range" min="35" max="100" value="100"></label>
            <label>Tên nhân vật<input id="wf-name" placeholder="Vd: Yor Forger"></label>
            <label>Bộ truyện / game<input id="wf-series" placeholder="Vd: SPY×FAMILY"></label>
            <label>Nguồn (ghi ở cuối trang)<input id="wf-source" type="url"></label>
            <label class="check"><input type="checkbox" id="wf-cut"> Nền trong suốt: đứng tự do, không cắt khung</label>
            <div class="wf-actions"><button type="button" class="btn" data-wf-back>‹ Quay lại</button><button type="button" class="btn primary" id="wf-save">Lưu vào studio</button></div>
          </div>
        </div>
      </div>`;
    if (!d.open) d.showModal();
    const $ = (s) => d.querySelector(s), err = $('.wf-err');
    let img = null, type = '', crop = null, base = null, color = '#ff4fa3';
    const canvas = $('#wf-canvas'), box = $('#wf-crop');
    const draw = () => {
      const k = canvas.clientWidth / img.width;
      if ($('#wf-cut').checked || type === 'image/gif') { box.hidden = true; return; }
      box.hidden = false;
      Object.assign(box.style, { left: `${crop.x * k}px`, top: `${crop.y * k}px`, width: `${crop.w * k}px`, height: `${crop.h * k}px` });
    };
    const clamp = () => { crop.x = Math.max(0, Math.min(img.width - crop.w, crop.x)); crop.y = Math.max(0, Math.min(img.height - crop.h, crop.y)); };
    $('#wf-load').onclick = async () => {
      err.textContent = ''; const url = $('#wf-url').value.trim();
      if (!/^https?:\/\//.test(url)) { err.textContent = 'Dán một link bắt đầu bằng http:// hoặc https://'; return; }
      $('#wf-load').disabled = true; $('#wf-load').textContent = 'Đang tải…';
      try {
        const r = await R().fn('artFetch', { url });
        type = r.type;
        img = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error('Trình duyệt không đọc được ảnh này.')); i.src = `data:${r.type};base64,${r.data}`; });
        img._data = r.data;
        canvas.width = img.width; canvas.height = img.height; canvas.getContext('2d').drawImage(img, 0, 0);
        const found = analyse(img);
        crop = found.crop; base = { ...crop }; color = found.color;
        $('#wf-cut').checked = found.alpha;
        $('#wf-source').value = url;
        $('#wf-found').innerHTML = type === 'image/gif' ? '🎞️ Ảnh GIF: giữ nguyên chuyển động, không cắt khung.' : found.alpha ? '✦ Ảnh nền trong suốt: nhân vật sẽ đứng tự do trên trang.' : `✦ Đã tìm vùng có nhân vật (khung vàng). Kéo khung hoặc phóng to / thu nhỏ để chỉnh.`;
        $('.wf-work').hidden = false; $('#wf-zoom').value = 100;
        requestAnimationFrame(draw);
      } catch (e) { err.textContent = e.message; } finally { $('#wf-load').disabled = false; $('#wf-load').textContent = 'Tải ảnh'; }
    };
    $('#wf-cut').onchange = draw;
    $('#wf-zoom').oninput = (ev) => { const f = ev.target.value / 100, cx = crop.x + crop.w / 2, cy = crop.y + crop.h / 2; crop.w = base.w * f; crop.h = base.h * f; crop.x = cx - crop.w / 2; crop.y = cy - crop.h / 2; clamp(); draw(); };
    box.onpointerdown = (ev) => {
      ev.preventDefault(); box.setPointerCapture(ev.pointerId);
      const k = canvas.clientWidth / img.width, sx = ev.clientX, sy = ev.clientY, ox = crop.x, oy = crop.y;
      box.onpointermove = (e) => { crop.x = ox + (e.clientX - sx) / k; crop.y = oy + (e.clientY - sy) / k; clamp(); draw(); };
      box.onpointerup = () => { box.onpointermove = null; };
    };
    $('#wf-save').onclick = async () => {
      err.textContent = ''; const name = $('#wf-name').value.trim();
      if (!img) return; if (!name) { err.textContent = 'Đặt tên nhân vật.'; $('#wf-name').focus(); return; }
      $('#wf-save').disabled = true; $('#wf-save').textContent = 'Đang lưu…';
      try {
        let data, kind;
        if (type === 'image/gif') { data = img._data; kind = 'gif'; }
        else {
          const cut = $('#wf-cut').checked, src = cut ? alphaBox(img) : crop;
          const scale = Math.min(1, 1400 / src.h), out = document.createElement('canvas');
          out.width = Math.round(src.w * scale); out.height = Math.round(src.h * scale);
          const g = out.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(img, src.x, src.y, src.w, src.h, 0, 0, out.width, out.height);
          const blob = await new Promise((ok) => out.toBlob(ok, 'image/webp', 0.9));
          data = await new Promise((ok) => { const fr = new FileReader(); fr.onload = () => ok(String(fr.result).split(',')[1]); fr.readAsDataURL(blob); });
          kind = 'webp';
        }
        const r = await R().fn('artSave', { name, series: $('#wf-series').value.trim(), source: $('#wf-source').value.trim(), color, cut: type === 'image/gif' ? false : $('#wf-cut').checked, kind, data });
        await loadCustom(); pick('c_' + r.id); picker();
      } catch (e) { err.textContent = e.message; } finally { const b = $('#wf-save'); if (b) { b.disabled = false; b.textContent = 'Lưu vào studio'; } }
    };
  }
  // where the character is: a small copy scored for skin, detail (edges) and colour, the upper part weighted
  // more (faces); the best 3:4 window by how much of that it holds against how big it is
  function analyse(img) {
    const w = Math.min(180, img.width), h = Math.max(1, Math.round(img.height * w / img.width));
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0, w, h);
    const px = g.getImageData(0, 0, w, h).data, score = new Float32Array(w * h), luma = new Float32Array(w * h);
    let alpha = false, hueX = 0, hueY = 0, hueN = 0;
    for (let i = 0; i < w * h; i++) { const r = px[i * 4], gg = px[i * 4 + 1], b = px[i * 4 + 2]; luma[i] = 0.3 * r + 0.59 * gg + 0.11 * b; if (px[i * 4 + 3] < 245) alpha = true; }
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = y * w + x, r = px[i * 4], gg = px[i * 4 + 1], b = px[i * 4 + 2], a = px[i * 4 + 3];
      if (a < 20) continue;
      const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b), sat = mx ? (mx - mn) / mx : 0;
      const skin = r > 95 && gg > 40 && b > 20 && r > gg && r > b && r - gg > 15 && mx - mn > 15 ? 1 : 0;
      const edge = (x + 1 < w ? Math.abs(luma[i] - luma[i + 1]) : 0) + (y + 1 < h ? Math.abs(luma[i] - luma[i + w]) : 0);
      score[i] = (skin * 2.2 + sat * 0.6 + Math.min(edge, 80) / 40) * (1.25 - 0.5 * y / h);
      if (sat > 0.45 && mx > 90 && !skin) { const hh = hue(r, gg, b); hueX += Math.cos(hh); hueY += Math.sin(hh); hueN++; }
    }
    const I = new Float64Array((w + 1) * (h + 1));
    for (let y = 1; y <= h; y++) for (let x = 1; x <= w; x++) I[y * (w + 1) + x] = score[(y - 1) * w + x - 1] + I[(y - 1) * (w + 1) + x] + I[y * (w + 1) + x - 1] - I[(y - 1) * (w + 1) + x - 1];
    const sum = (x, y, cw, ch) => I[(y + ch) * (w + 1) + x + cw] - I[y * (w + 1) + x + cw] - I[(y + ch) * (w + 1) + x] + I[y * (w + 1) + x];
    const total = sum(0, 0, w, h) || 1;
    let best = null;
    const fullH = Math.min(h, w / 0.75);
    for (const s of [1, 0.9, 0.8, 0.7, 0.6, 0.5]) {
      const ch = Math.max(8, Math.floor(fullH * s)), cw = Math.max(6, Math.floor(ch * 0.75));
      for (let y = 0; y + ch <= h; y += 2) for (let x = 0; x + cw <= w; x += 2) {
        const v = sum(x, y, cw, ch) / total - 0.3 * (cw * ch) / (w * h);
        if (!best || v > best.v) best = { v, x, y, cw, ch };
      }
    }
    const k = img.width / w;
    const crop = { x: best.x * k, y: best.y * k, w: best.cw * k, h: best.ch * k };
    const hh = hueN ? Math.atan2(hueY, hueX) : 5.6;
    return { crop, alpha, color: hslHex(((hh * 180) / Math.PI + 360) % 360, 80, 60) };
  }
  function alphaBox(img) {  // the visible part of a transparent picture
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, img.width, img.height).data;
    let x0 = img.width, y0 = img.height, x1 = 0, y1 = 0;
    for (let y = 0; y < img.height; y += 2) for (let x = 0; x < img.width; x += 2) if (d[(y * img.width + x) * 4 + 3] > 20) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    return x1 > x0 && y1 > y0 ? { x: x0, y: y0, w: x1 - x0 + 2, h: y1 - y0 + 2 } : { x: 0, y: 0, w: img.width, h: img.height };
  }
  const hue = (r, g, b) => { r /= 255; g /= 255; b /= 255; const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn; if (!d) return 0; const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; return (h * Math.PI) / 3; };
  const hslHex = (h, s, l) => { s /= 100; l /= 100; const k = (n) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l), f = (n) => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1))))); return '#' + [f(0), f(8), f(4)].map((v) => v.toString(16).padStart(2, '0')).join(''); };

  async function loadCustom() {
    if (!R()?.uid?.()) return;
    try {
      const list = (await R().rest('GET', 'art')) || {};
      custom = Object.entries(list).filter(([, a]) => a && a.url).sort((a, b) => (b[1].at || 0) - (a[1].at || 0))
        .map(([id, a]) => ({ id: 'c_' + id, own: true, name: a.name, series: a.series || '', wiki: a.source || '', src: a.url, kind: /\.gif\?/.test(a.url) ? 'gif' : '', cut: !!a.cut, color: a.color || '#ff4fa3', line: LINES[id.charCodeAt(0) % LINES.length] }));
    } catch { /* not signed in yet, or no access */ }
    credits(); paint();
  }


  // ---------------------------------------------------------------- the guide
  // On pages that have one (making videos, a new channel), the chosen character walks you through each part:
  // a spotlight on the part, her picture (or GIF) beside it pointing, a bubble saying what it is for.
  // It runs by itself the first time; "？ Hướng dẫn" plays it again.
  const TOURS = {
    video: { when: '#nv-topics', steps: [
      ['#nv-topics', 'Gõ chủ đề ở đây, <b>mỗi dòng một video</b>. Để trống thì mình tự chọn chủ đề theo thiết lập kênh.'],
      ['#nv-auto', 'Muốn làm mấy video? Gõ số ở đây (khi bạn không gõ chủ đề).'],
      ['#nv-notes', 'Dặn riêng cho lần này: vd "tập này nói về Tết". Không bắt buộc đâu.'],
      ['#nv-go', 'Bấm đây là xong! Máy rảnh sẽ tự nhận và làm ngay.'],
      ['[data-jobs]', 'Video đang làm, chờ duyệt, đã đăng… đều hiện ở đây. Bấm <b>Mở để duyệt</b> khi mình gọi nhé ♡'],
    ] },
    channel: { when: '#c-save', steps: [
      ['#sec-niche', 'Chưa biết làm kênh gì? Bấm <b>Research</b>: mình tìm trên mạng những ngách ít người làm mà dễ thắng.'],
      ['#c-name', 'Đặt tên kênh thật kêu vào nhé.'],
      ['#c-language', 'Ngôn ngữ của video: giọng đọc và chữ đều theo cái này.'],
      ['#c-format', 'Video dài 16:9 hay Short dọc 9:16?'],
      ['.studio-config-nav, .vf-set nav', 'Các phần thiết lập ở đây. Mục nào cũng có sẵn mặc định, không cần sửa hết đâu.'],
      ['#c-save', 'Xong thì bấm đây. Thế là có kênh mới!'],
    ] },
  };
  let tourBusy = false;
  function tourHere(force = false) {
    const t = Object.entries(TOURS).find(([, x]) => document.querySelector(x.when));
    if (!t || tourBusy) return;
    const [id, def] = t, key = `vf-tour-${id}`;
    try { if (!force && localStorage.getItem(key)) return; localStorage.setItem(key, '1'); } catch {}
    const steps = def.steps.map(([sel, text]) => [document.querySelector(sel), text]).filter(([el]) => el && el.offsetParent !== null);
    if (steps.length) runTour(steps);
  }
  function runTour(steps) {
    tourBusy = true;
    const m = current(), pic = gifOf(m) || srcOf(m);
    const box = document.createElement('div'); box.className = 'tg'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Hướng dẫn');
    box.innerHTML = `<div class="tg-hole"></div><div class="tg-guide" style="--muse:${m.color}"><figure class="tg-pic ${gifOf(m) ? 'gif' : m.cut ? 'cut' : 'framed'}"><img src="${esc(pic)}" alt=""></figure>
      <div class="tg-bubble"><b>${esc(m.name)}</b><p></p><div class="tg-nav"><span class="tg-count"></span><button type="button" class="btn small" data-tg="skip">Bỏ qua</button><button type="button" class="btn small" data-tg="back">‹</button><button type="button" class="btn small primary" data-tg="next">Tiếp ▸</button></div></div>
      <span class="tg-hand" aria-hidden="true">👉</span></div>`;
    document.body.append(box);
    let i = 0;
    const hole = box.querySelector('.tg-hole'), guide = box.querySelector('.tg-guide'), hand = box.querySelector('.tg-hand');
    const place = () => {
      const [el, text] = steps[i];
      const r = el.getBoundingClientRect(), pad = 8;
      Object.assign(hole.style, { left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + pad * 2}px`, height: `${r.height + pad * 2}px` });
      guide.querySelector('p').innerHTML = text;
      box.querySelector('.tg-count').textContent = `${i + 1}/${steps.length}`;
      box.querySelector('[data-tg="back"]').disabled = i === 0;
      box.querySelector('[data-tg="next"]').textContent = i === steps.length - 1 ? 'Xong ♡' : 'Tiếp ▸';
      const gw = Math.min(420, innerWidth - 24), below = r.bottom + 16 + 220 < innerHeight;
      const left = Math.max(12, Math.min(innerWidth - gw - 12, r.left + r.width / 2 - gw / 2));
      Object.assign(guide.style, { width: `${gw}px`, left: `${left}px`, top: below ? `${r.bottom + 18}px` : 'auto', bottom: below ? 'auto' : `${innerHeight - r.top + 18}px` });
      guide.classList.toggle('above', !below);
      Object.assign(hand.style, { left: `${Math.max(4, r.left - 44)}px`, top: `${r.top + Math.min(r.height / 2, 40) - 18}px` });
    };
    const show = () => { steps[i][0].scrollIntoView({ block: 'center', behavior: 'smooth' }); setTimeout(place, 380); };
    const end = () => { box.remove(); tourBusy = false; removeEventListener('resize', place); removeEventListener('keydown', key, true); };
    const key = (ev) => { if (ev.key === 'Escape') end(); else if (ev.key === 'ArrowRight') go(1); else if (ev.key === 'ArrowLeft') go(-1); };
    const go = (d) => { if (i + d >= steps.length) return end(); i = Math.max(0, i + d); show(); };
    box.addEventListener('click', (ev) => { const b = ev.target.closest('[data-tg]'); if (!b) return; if (b.dataset.tg === 'skip') end(); else go(b.dataset.tg === 'next' ? 1 : -1); });
    addEventListener('resize', place); addEventListener('keydown', key, true);
    show();
  }
  // a choice box whose chosen text does not fit gets two columns (and always says the whole text on hover)
  let fitCtx = null;
  function fitSelects() {
    fitCtx = fitCtx || document.createElement('canvas').getContext('2d');
    document.querySelectorAll('#view .grid > div > select, #view .grid > div > input:not([type]), #view .grid > div > input[type="text"], #view .grid > div > input[type="url"]').forEach((el) => {
      const cell = el.parentElement, text = el.matches('select') ? el.selectedOptions[0]?.textContent || '' : el.value || el.placeholder || '';
      el.title = text;
      if (!el.clientWidth || cell.classList.contains('wide')) return;
      cell.style.gridColumn = '';
      const cs = getComputedStyle(el); fitCtx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      if (fitCtx.measureText(text).width + (el.matches('select') ? 64 : 34) > el.clientWidth) cell.style.gridColumn = 'span 2';
    });
    stylePicker();
  }
  // the picture style: ready-made styles to pick from, the character pointing at them
  const STYLES = [
    ['🎬 Điện ảnh chân thực', 'cinematic photo, realistic, natural light, shallow depth of field, subtle film grain'],
    ['🎨 Tranh kỹ thuật số', 'cinematic digital painting, dramatic lighting, rich colors, highly detailed'],
    ['🌸 Anime', 'anime illustration, clean line art, soft cel shading, detailed background'],
    ['✨ Anime điện ảnh', 'anime key visual, cinematic composition, volumetric light, vivid colors, detailed background, sharp line art'],
    ['🧸 Hoạt hình 3D', '3D animated film still, soft global illumination, expressive characters, vibrant colors'],
    ['💧 Màu nước ấm', 'warm watercolor illustration, soft light, gentle colors, paper texture'],
    ['💥 Truyện tranh', 'comic book illustration, bold ink lines, flat vivid colors, halftone shading'],
    ['🏮 Tranh Á Đông', 'traditional East Asian ink and color painting, soft brush strokes, muted earthy palette, rice paper texture'],
    ['🌆 Neon đêm', 'neon-lit night scene, cyberpunk color palette, wet reflections, cinematic lighting, high contrast'],
    ['📷 Hoài cổ', 'vintage 1990s film photo, warm faded colors, soft grain, nostalgic mood'],
  ];
  function stylePicker() {
    const ta = document.querySelector('#c-style_prompt');
    if (!ta || ta.dataset.picker) return;
    ta.dataset.picker = '1';
    const m = current(), box = document.createElement('div');
    box.className = 'sp'; box.style.setProperty('--muse', m.color);
    box.innerHTML = `<figure class="sp-guide"><img src="${esc(gifOf(m) || srcOf(m))}" alt=""><span aria-hidden="true">👉</span></figure>
      <div class="sp-body"><p><b>${esc(m.name)}:</b> Chọn một phong cách có sẵn, hoặc tự viết bên dưới nhé.</p>
      <div class="sp-chips">${STYLES.map(([n, v], i) => `<button type="button" data-sp="${i}" aria-pressed="${ta.value.trim() === v}">${n}</button>`).join('')}</div></div>`;
    ta.before(box);
    box.onclick = (ev) => {
      const b = ev.target.closest('[data-sp]'); if (!b) return;
      ta.value = STYLES[+b.dataset.sp][1];
      ta.dispatchEvent(new Event('input', { bubbles: true })); ta.dispatchEvent(new Event('change', { bubbles: true }));
      box.querySelectorAll('[data-sp]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    };
  }
  document.addEventListener('change', (ev) => { if (ev.target.matches?.('#view select')) setTimeout(fitSelects, 30); });
  document.addEventListener('click', (ev) => { if (ev.target.closest('.studio-config-list button, .studio-all')) setTimeout(fitSelects, 60); });
  addEventListener('resize', () => { clearTimeout(fitSelects.t); fitSelects.t = setTimeout(fitSelects, 200); });
  // a page is drawn: start its guide (once), and offer to play it again
  let tourTimer = 0;
  function watchPages() {
    const view = document.getElementById('view'); if (!view) return;
    new MutationObserver(() => {
      clearTimeout(tourTimer);
      tourTimer = setTimeout(() => {
        fitSelects();
        const has = Object.values(TOURS).some((x) => document.querySelector(x.when));
        let b = document.getElementById('tg-replay');
        if (has && !b) { b = document.createElement('button'); b.id = 'tg-replay'; b.type = 'button'; b.className = 'tg-replay'; b.innerHTML = '？<span>Hướng dẫn</span>'; b.onclick = () => tourHere(true); document.body.append(b); }
        if (!has && b) b.remove();
        if (has) tourHere(false);
      }, 700);
    }).observe(view, { childList: true });
  }

  // ---------------------------------------------------------------- the opening, and the cut-in when work starts
  // Opening (once per browser session): two slanted shutters carry the chosen character and the studio's name,
  // then slide apart onto the app. A click skips it.
  function opening() {
    try { if (sessionStorage.getItem('vf-opened')) return; sessionStorage.setItem('vf-opened', '1'); } catch { return; }
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const m = current(), o = document.createElement('div');
    o.className = 'op'; o.style.setProperty('--muse', m.color);
    o.innerHTML = `<div class="op-a"></div><div class="op-b"></div><img class="op-char" src="${esc(srcOf(m))}" alt="">
      <div class="op-text"><small>おかえりなさい、監督</small><strong>NEON IDOL<br>STUDIO</strong><span>${esc(m.name)} đang mở studio…</span></div>`;
    document.body.append(o);
    const close = () => { o.classList.add('out'); setTimeout(() => o.remove(), 750); };
    o.onclick = close; setTimeout(close, 2100);
  }
  // Cut-in (like a skill cut-in in a game): a slanted band crosses the screen with her face and what she is doing
  const CUTS = [
    ['#nv-go', 'シナリオ執筆！', 'Đang phác kịch bản…', '✍'],
    ['#n-go', 'リサーチ開始！', 'Đi săn ngách ngon đây…', '🔍'],
    ['#c-save', 'セーブ完了！', 'Ghi lại thiết lập kênh…', '💾'],
    ['[data-open]', 'チェックタイム！', 'Mở phòng duyệt video…', '🎬'],
    ['#md-ai', 'システム解析！', 'Đang soi cấu hình máy…', '🧠'],
  ];
  function cutIn(jp, text, icon) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || document.querySelector('.cutin')) return;
    const m = current(), c = document.createElement('div');
    c.className = 'cutin'; c.style.setProperty('--muse', m.color); c.setAttribute('aria-hidden', 'true');
    c.innerHTML = `<div class="cutin-band"><img src="${esc(gifOf(m) || srcOf(m))}" class="${gifOf(m) ? 'gif' : m.cut ? 'cut' : ''}" alt=""><div class="cutin-text"><small lang="ja">${jp}</small><strong>${icon} ${esc(text)}</strong><span>${esc(m.name)}</span></div><i></i></div>`;
    document.body.append(c);
    setTimeout(() => c.remove(), 1900);
  }
  document.addEventListener('click', (ev) => {
    const hit = CUTS.find(([sel]) => ev.target.closest(sel));
    if (hit && !ev.target.closest(hit[0]).disabled) cutIn(hit[1], hit[2], hit[3]);
  }, true);

  // ---------------------------------------------------------------- a little life: page turns, sparkles
  function fx() {
    const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
    // a page turns like a manga page: the new one wipes in on a slant
    addEventListener('hashchange', () => {
      if (still()) return;
      const v = document.getElementById('view'); if (!v) return;
      v.classList.remove('mg-turn'); void v.offsetWidth; v.classList.add('mg-turn');
    });
    // the menu is redrawn on every page: keep the thanks item
    const side = document.getElementById('side');
    if (side) new MutationObserver(placeThanks).observe(side, { childList: true });
    // sparkles follow the mouse (not on touch screens)
    let last = 0;
    document.addEventListener('pointermove', (ev) => {
      if (ev.pointerType !== 'mouse' || still() || ev.timeStamp - last < 45) return;
      last = ev.timeStamp;
      const sp = document.createElement('i'); sp.className = 'mg-spark'; sp.textContent = ['✦', '♡', '✧', '★'][Math.floor(Math.random() * 4)];
      sp.style.cssText = `left:${ev.clientX}px;top:${ev.clientY}px;--dx:${(Math.random() - 0.5) * 40}px;--c:${['#ff4fa3', '#8b5cff', '#3ee6ff', '#ffd36e'][Math.floor(Math.random() * 4)]}`;
      document.body.append(sp); setTimeout(() => sp.remove(), 900);
    }, { passive: true });
  }

  // ---------------------------------------------------------------- every page: credits, sakura, the card
  // the credits live on their own page ("♡ Thanks to"), opened from the menu and from a small link at the bottom
  function credits() {
    let f = document.getElementById('wf-credits');
    if (!f) { f = document.createElement('footer'); f.id = 'wf-credits'; document.getElementById('page')?.append(f); }
    f.innerHTML = `<button type="button" class="wf-thanks-link" data-thanks>♡ Thanks to</button><span>Trang cá nhân, phi thương mại · ảnh nhân vật thuộc về tác giả và nhà phát hành</span>`;
    placeThanks();
  }
  function thanks() {
    const d = dialog();
    const card = (m) => `<a class="wf-thx" href="${esc(m.wiki || '#')}" target="_blank" rel="noopener noreferrer" style="--muse:${m.color}"><img src="${esc(srcOf(m))}" alt="" loading="lazy"><span><strong>${esc(m.name)}</strong><small>${esc(m.series || '')}</small></span></a>`;
    d.innerHTML = `<div class="wf-picker-head"><div><span class="mg-eyebrow">スペシャルサンクス · SPECIAL THANKS</span><h2>♡ Thanks to</h2></div><button type="button" class="btn icon-only" data-close aria-label="Đóng">×</button></div>
      <p class="wf-thx-lead">Studio này có các cô ấy bầu bạn. Cảm ơn tác giả, hoạ sĩ và nhà phát hành của từng bộ truyện, game; ảnh lấy từ các wiki Fandom (bấm vào ảnh để mở trang nguồn). Bản quyền nhân vật và hình ảnh thuộc về họ. Đây là trang cá nhân, phi thương mại.</p>
      <div class="wf-thx-grid">${BUILT.map(card).join('')}</div>
      <h3 class="wf-thx-h">Ảnh động (GIF) · <a href="https://tenor.com" target="_blank" rel="noopener noreferrer">Tenor</a></h3>
      <div class="wf-thx-gifs">${Object.keys(GIFS).map((g) => `<a href="${GIFS[g]}" target="_blank" rel="noopener noreferrer"><img src="${G}${g}.webp" alt="" loading="lazy"><small>${esc(BUILT.find((m) => m.gif === g)?.name || g)}</small></a>`).join('')}</div>
      ${custom.length ? `<h3 class="wf-thx-h">Ảnh bạn thêm từ link</h3><div class="wf-thx-grid">${custom.map(card).join('')}</div>` : ''}
      <p class="wf-thx-lead">Phông chữ: Be Vietnam Pro, Baloo 2, Zen Maru Gothic (Google Fonts).</p>`;
    if (!d.open) d.showModal();
  }
  function placeThanks() {  // a menu item at the bottom of the menu, put back whenever the menu is redrawn
    const side = document.getElementById('side');
    if (!side || side.querySelector('.wf-thanks-item')) return;
    const b = document.createElement('button'); b.type = 'button'; b.className = 'wf-thanks-item'; b.dataset.thanks = '1'; b.innerHTML = '<span aria-hidden="true">♡</span> Thanks to';
    side.append(b);
  }
  function petals() {
    if (document.querySelector('.wf-sakura') || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const box = document.createElement('div'); box.className = 'wf-sakura'; box.setAttribute('aria-hidden', 'true');
    for (let i = 0; i < 14; i++) {
      const p = document.createElement('i');
      p.style.cssText = `left:${Math.random() * 100}%;animation-delay:${-Math.random() * 18}s;animation-duration:${12 + Math.random() * 12}s;--s:${0.5 + Math.random() * 0.8};--x:${-60 + Math.random() * 120}px`;
      box.append(p);
    }
    document.body.append(box);
  }
  function paint() {
    const m = current();
    document.documentElement.style.setProperty('--muse', m.color);
    document.documentElement.style.setProperty('--muse-img', `url("${srcOf(m)}")`);
    document.querySelectorAll('.kv').forEach((h) => { const t = document.createElement('div'); t.innerHTML = hero(!!h.dataset.hub); h.replaceWith(t.firstElementChild); });
    document.querySelectorAll('.worker-character.wf-worker').forEach((i) => { i.src = srcOf(m); i.classList.toggle('cut', !!m.cut); i.classList.toggle('framed', !m.cut); });
  }
  function placeCard() {
    const side = document.getElementById('side');
    if (!side) return;
    let slot = side.querySelector('.wf-card-slot');
    if (!slot) { slot = document.createElement('div'); slot.className = 'wf-card-slot'; side.append(slot); }
    slot.innerHTML = sideCard();
  }
  document.addEventListener('click', (ev) => {
    if (ev.target.closest('.wf-prev')) return step(-1);
    if (ev.target.closest('.wf-next')) return step(1);
    if (ev.target.closest('[data-tour-replay]')) return tourHere(true);
    if (ev.target.closest('[data-thanks]')) return thanks();
    if (ev.target.closest('.wf-pick')) return picker();
  });
  function watchSide() {
    const side = document.getElementById('side');
    if (!side) return;
    new MutationObserver(() => { if (!side.querySelector('.wf-card-slot')) placeCard(); }).observe(side, { childList: true });
    placeCard();
  }
  if (window.VFStudio) Object.assign(window.VFStudio, { hero, brand });
  window.VFWaifu = { current, pick, picker, srcOf, all };
  document.addEventListener('DOMContentLoaded', () => {
    document.documentElement.style.setProperty('--muse-img', `url("${srcOf(current())}")`);
    opening(); credits(); petals(); watchPages(); fx(); document.documentElement.style.setProperty('--muse', current().color);
    let tries = 0; const wait = setInterval(() => { if (R()?.uid?.() || ++tries > 40) { clearInterval(wait); loadCustom(); } }, 1500);  // the portal signs in a moment later
  });
})();
