/* Studio presentation shared by the local app and the Firebase portal. */
(() => {
  'use strict';
  const escape = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const remembered = new Map();
  const muses = {};  // the characters live in waifu.js
  function museId() { return ''; }
  function art(id) {
    const m = muses[id];
    return `<img src="/static/art/${id}.jpg" alt="${m.name}, ${m.series}" width="64" height="64"><figcaption><span>STUDIO MUSE</span><strong>${m.name}</strong></figcaption>`;
  }
  const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').toLowerCase();
  function hero(hub = false) {
    return `<section class="studio-welcome" aria-labelledby="studio-title"><div class="welcome-copy"><span class="studio-eyebrow">監督のアトリエ / YOUR CREATIVE WORLD</span><h1 id="studio-title">Hôm nay, mình tạo gì nhỉ?</h1><p>Một ý tưởng nhỏ. Một thế giới của riêng bạn.</p></div><div class="studio-actions"><a class="btn primary" href="${hub ? '#/hub/new' : '#/c/new/settings'}">＋ Tạo kênh</a><a class="btn" href="${hub ? '#/hub/queue' : '#/queue'}">Hàng đợi</a></div></section>`;
  }
  function brand() {
    return '<div class="brand"><span class="logo" aria-hidden="true">✦</span><div>Video Factory<small>監督のアトリエ · YOUR STUDIO</small></div></div>';
  }
  function companion() { return ''; }
  // Move existing nodes, never clone/recreate inputs: values, files and listeners survive navigation.
  function organize(container, title = 'Cấu hình studio') {
    if (!container || container.dataset.organized) return;
    const children = [...container.children];
    if (children.filter(n => n.matches('h3')).length < 2) return;
    container.dataset.organized = 'true';
    const groups = [];
    let group;
    for (const node of children) {
      if (!group || node.matches('h3')) {
        const label = node.matches('h3') ? node.textContent : 'Thông tin cơ bản';
        group = document.createElement('section'); group.className = 'studio-section';
        group.dataset.title = label;
        groups.push(group);
      }
      group.append(node);
    }
    const layout = document.createElement('div'); layout.className = 'studio-settings';
    const content = document.createElement('div'); content.className = 'studio-settings-content';
    groups.forEach(g => content.append(g));
    container.append(layout); layout.append(content);
    attachNavigation(layout, content, groups, title);
    labels(container);
  }
  function attachNavigation(layout, content, groups, title) {
    const key = location.hash + '|' + title;
    const nav = document.createElement('nav'); nav.className = 'studio-config-nav'; nav.setAttribute('aria-label', title);
    nav.innerHTML = `<div class="studio-eyebrow">CÁC NHÓM THIẾT LẬP</div><h2>${escape(title)}</h2><label>Tìm cấu hình<input type="search" placeholder="Ví dụ: giọng, nhạc, GPU…" autocomplete="off"></label><div class="studio-config-list"></div><button type="button" class="studio-all">Hiện tất cả nhóm</button><p class="studio-search-status" role="status" aria-live="polite"></p>`;
    layout.prepend(nav);
    const list = nav.querySelector('.studio-config-list'), search = nav.querySelector('input');
    const all = nav.querySelector('.studio-all'), status = nav.querySelector('[role=status]');
    let selected = Math.min(remembered.get(key) || 0, groups.length - 1), showAll = false;
    const buttons = groups.map((g, i) => {
      g.id ||= 'studio-group-' + i;
      const title = (g.dataset.title || g.querySelector('h2,h3')?.textContent || 'Cấu hình').trim();
      const button = document.createElement('button'); button.type = 'button';
      button.setAttribute('aria-controls', g.id); button.title = title;
      if (g.id.startsWith('sec-')) button.dataset.sec = g.id.slice(4);
      const short = title.replace(/\s*[—(].*$/, '').replace('AI viết & duyệt kịch bản', 'AI & kịch bản').replace('Đăng nhập AI cho máy không ai ngồi đăng nhập', 'Đăng nhập AI').replace('Portal trên cloud', 'Kết nối máy & cloud');
      button.innerHTML = `<span>${escape(short)}</span><small>${g.querySelectorAll('input,select,textarea').length}</small>`;
      button.onclick = () => {
        selected = i; showAll = false; search.value = ''; remembered.set(key, i); update();
        if (matchMedia('(max-width:900px)').matches || content.getBoundingClientRect().top < 76) content.scrollIntoView({ block: 'start', behavior: 'auto' });
      };
      list.append(button); return button;
    });
    function update() {
      const query = normalize(search.value.trim());
      if (groups[selected].style.display === 'none') selected = Math.max(0, groups.findIndex(g => g.style.display !== 'none'));
      let visible = 0;
      groups.forEach((g, i) => {
        // Search labels/help, not user values (especially passwords and API tokens).
        const match = g.style.display !== 'none' && (!query || normalize(g.textContent).includes(query));
        g.hidden = query ? !match : !showAll && i !== selected;
        buttons[i].hidden = !match;
        buttons[i].setAttribute('aria-pressed', String(!query && !showAll && i === selected));
        if (!g.hidden) visible++;
        if (!g.hidden) g.querySelectorAll('textarea').forEach(t => { if (t.style.height && t.value) { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight + 2, 640) + 'px'; } });
      });
      all.textContent = showAll ? 'Trở về từng nhóm' : 'Hiện tất cả nhóm';
      all.setAttribute('aria-pressed', String(showAll));
      status.textContent = query ? (visible ? `${visible} nhóm phù hợp` : 'Không tìm thấy. Thử từ khoá khác.') : `${groups.length} nhóm · Chuyển nhóm vẫn giữ thay đổi`;
      let empty = content.querySelector('.studio-no-results');
      if (!empty) { empty = document.createElement('p'); empty.className = 'studio-no-results empty'; empty.textContent = 'Chưa tìm thấy cấu hình. Hãy thử từ khoá khác hoặc xoá tìm kiếm.'; content.append(empty); }
      empty.hidden = visible > 0;
    }
    search.oninput = ev => { ev.stopPropagation(); update(); };
    layout.addEventListener('change', update);
    all.onclick = () => { showAll = !showAll; search.value = ''; update(); };
    update();
  }
  function portalSettings(layout) {
    if (!layout || layout.dataset.organized) return;
    layout.dataset.organized = 'true';
    const content = layout.lastElementChild;
    const groups = [...content.querySelectorAll(':scope > section.card')];
    if (!groups.length) return;
    layout.querySelector(':scope > nav')?.remove();
    layout.classList.add('studio-settings'); content.classList.add('studio-settings-content');
    attachNavigation(layout, content, groups, 'Thiết lập kênh'); labels(layout);
  }
  function labels(root) {
    root.querySelectorAll('label:not([for])').forEach(label => {
      if (label.querySelector('input,select,textarea')) return;
      const input = label.nextElementSibling;
      if (input?.matches('input[id],select[id],textarea[id]')) label.htmlFor = input.id;
    });
  }
  function reveal(element) {
    if (!element) return;
    const section = element.closest('.studio-section, .vf-set section.card');
    if (section?.hidden) document.querySelector(`.studio-config-list button[aria-controls="${section.id}"]`)?.click();
    element.scrollIntoView({ block: 'center', behavior: 'auto' });
  }
  function dirtyStatus(root) {
    const bar = root.querySelector('.savebar');
    if (!bar || bar.querySelector('.studio-unsaved')) return;
    const label = document.createElement('span'); label.className = 'studio-unsaved'; label.role = 'status'; label.textContent = 'Đã đồng bộ cấu hình'; bar.append(label);
    if (!root.dataset.studioDirtyBound) {
      root.dataset.studioDirtyBound = 'true';
      root.addEventListener('input', ev => { const current = root.querySelector('.studio-unsaved'); if (current && !ev.target.closest('.studio-config-nav') && ev.target.id !== 'c-preview-text') { current.textContent = 'Có thay đổi chưa lưu'; current.classList.add('changed'); } });
    }
  }
  // The browser's own bar (phone, installed app) takes the page's colour, also after the look is changed.
  const themeColor = () => { const m = document.querySelector('meta[name="theme-color"]'), bg = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(); if (m && bg) m.content = bg; };
  // Three levels of show, one button in the header and Ctrl+. from anywhere: "full" the whole show, "calm" her pictures
  // with nothing moving and no clips, "none" no art at all (the old focus mode, whose rules it still switches on).
  // Kept per device: an office machine and a home machine want different answers.
  const LEVELS = { full: ['✦', 'Show: đủ hiệu ứng và clip'], funny: ['☺', 'Funny: ảnh anime hài thay cho ảnh nhân vật'], calm: ['◐', 'Calm: ảnh tĩnh, không clip, không chuyển động'], none: ['○', 'None: không ảnh nào (tập trung)'] };
  const showNow = () => (LEVELS[document.documentElement.dataset.show] ? document.documentElement.dataset.show : 'full');
  // The app on a machine has the same looks as the portal (the owner's theme library comes from data/media, see app.js).
  function setShow(level, quiet) {
    if (!LEVELS[level]) level = 'full';
    const el = document.documentElement, was = showNow();
    el.dataset.show = level; el.dataset.focus = String(level === 'none');
    try { localStorage.setItem('vf-show', level); localStorage.setItem('vf-focus', String(level === 'none')); if (level !== 'none') localStorage.setItem('vf-show-prev', level); } catch {}
    const b = document.querySelector('#show-btn');
    if (b) { b.textContent = LEVELS[level][0]; b.dataset.level = level; b.title = `Mức trình diễn — ${LEVELS[level][1]}. Bấm để đổi; Ctrl+. ẩn hết ngay.`; b.setAttribute('aria-label', `Mức trình diễn: ${LEVELS[level][1]}`); }
    dispatchEvent(new Event('vf-show'));
    if ((was === 'funny') !== (level === 'funny') && !quiet) return void location.reload();   // every picture changes: draw the page again
    if (!quiet && was !== level && typeof toast === 'function') toast(LEVELS[level][1] + (level === 'none' ? ' — Ctrl+. để hiện lại.' : ''), 2600);
  }
  // the "boss key": straight to none, and back to where it was
  document.addEventListener('keydown', (ev) => {
    if (!(ev.ctrlKey || ev.metaKey) || ev.altKey || ev.key !== '.' || document.documentElement.classList.contains('gate-lock')) return;   // the day's card holds
    ev.preventDefault();
    let back = 'full'; try { back = localStorage.getItem('vf-show-prev') || 'full'; } catch {}
    setShow(showNow() === 'none' ? back : 'none');
  }, true);
  // The portal by day and by night: light from 6 in the morning, dark from 6 in the evening, by the clock of the
  // device it is read on ("auto", the default); or always light, or always dark - remembered by this browser.
  const nightMode = () => { try { return localStorage.getItem('vf-night') || 'auto'; } catch { return 'auto'; } };   // dark | light | auto (by the clock)
  const isNight = () => { const m = nightMode(), h = new Date().getHours(); return m === 'dark' || (m === 'auto' && (h >= 18 || h < 6)); };
  function applyNight() {
    const el = document.documentElement, look = isNight() ? 'dark' : 'light';
    if (el.dataset.theme === look && el.dataset.palette === look) return;
    el.dataset.theme = look; el.dataset.palette = look;
    try { localStorage.setItem('vf-theme', look); localStorage.setItem('vf-palette', look); } catch {}
    themeColor();
    dispatchEvent(new Event('vf-night'));
  }
  const setNight = (m) => { try { localStorage.setItem('vf-night', m); } catch {} applyNight(); };
  function initAppearance() {
    { applyNight(); setInterval(applyNight, 5 * 60000); document.addEventListener('visibilitychange', () => { if (!document.hidden) applyNight(); }); }   // the portal is Sakura for everyone
    themeColor();
    const theme = document.querySelector('#theme-btn');
    // no button for the look in the top bar any more: the day's look comes from the robot check (hub.js gate)
    if (theme) setShow(showNow(), true);
    const button = document.querySelector('#theme-btn');
    if (!button) return;
    button.setAttribute('aria-label', 'Theme & không gian làm việc'); button.title = 'Theme & không gian làm việc';
    const dialog = document.createElement('dialog'); dialog.className = 'studio-appearance';
    // two choices: the colours (dark, light, by the hour) and the theme pictures (three looks of the anime library, or none)
    const pic = (t) => { for (const slot of ['anh', 'gif', 'hero', 'bg']) { const it = (window.VFMedia?.list?.(t, slot) || []).find(x => x.kind !== 'clip'); if (it) return it.src; } return ''; };
    const THEMES = [['full', 'Gợi cảm', 'セクシー'], ['calm', 'Êm dịu', 'まったり'], ['funny', 'Hài hước', 'おもしろ'], ['none', 'Tập trung', 'Không ảnh nhân vật']];
    const draw = () => {
      dialog.innerHTML = `<div class="head"><h2>Giao diện</h2><button type="button" class="btn icon-only" aria-label="Đóng">×</button></div>
        <h3 class="ap-h">Màu</h3><div class="ap-colors">${[['dark', 'Tối', 'Nền đen đỏ'], ['light', 'Sáng', 'Nền kem'], ['auto', 'Theo giờ', 'Sáng ban ngày, tối từ 18 giờ']].map(([id, name, sub]) => `<button type="button" class="ap-color ${id}" data-night="${id}" aria-pressed="false"><span class="ap-sw" aria-hidden="true"></span><b>${name}</b><small>${sub}</small></button>`).join('')}</div>
        <h3 class="ap-h">Theme ảnh</h3><div class="ap-themes">${THEMES.filter(([id]) => !window.VF_ME?.themes || window.VF_ME.themes.includes(id)).map(([id, name, jp]) => { const p = id === 'none' ? '' : pic(id);
          return `<button type="button" class="ap-theme" data-show="${id}" aria-pressed="false"><span class="ap-pic"${p ? ` style="background-image:url('${escape(p)}')"` : ''}>${p ? '' : `<span>${id === 'none' ? '—' : jp}</span>`}</span><b>${name}</b>${id === 'none' ? `<small>${jp}</small>` : ''}</button>`; }).join('')}</div>`;
      dialog.querySelector('.icon-only').onclick = () => dialog.close();
      dialog.querySelectorAll('[data-show]').forEach(b => b.onclick = () => { setShow(b.dataset.show); sync(); });
      dialog.querySelectorAll('[data-night]').forEach(b => b.onclick = () => { setNight(b.dataset.night); sync(); });
    };
    function sync() {
      dialog.querySelectorAll('[data-night]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.night === nightMode())));
      dialog.querySelectorAll('[data-show]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.show === showNow())));
    }
    document.body.append(dialog);
    button.onclick = () => { draw(); sync(); dialog.showModal(); };
    dialog.addEventListener('click', ev => { if (ev.target === dialog) { const r = dialog.getBoundingClientRect(); if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) dialog.close(); } });
  }
  window.VFStudio = { hero, brand, companion, organize, portalSettings, labels, dirtyStatus, reveal, show: { get: showNow, set: setShow }, night: { get: nightMode, set: setNight, on: isNight } };
  document.addEventListener('invalid', ev => reveal(ev.target), true);
  document.addEventListener('DOMContentLoaded', initAppearance);
  // Phones show a table as a stack of cards, one line per cell: every cell carries its column's name so the stack still reads.
  const labelTables = (root) => root.querySelectorAll?.('table').forEach(t => {
    const heads = [...t.querySelectorAll('thead th')].map(th => th.textContent.trim());
    if (!heads.length) return;
    t.querySelectorAll('tbody tr').forEach(tr => [...tr.children].forEach((td, i) => { if (!td.dataset.l && heads[i]) td.dataset.l = heads[i]; }));
  });
  document.addEventListener('DOMContentLoaded', () => {
    let due = 0; const run = () => { due = 0; labelTables(document.body); };
    new MutationObserver(() => { if (!due) due = setTimeout(run, 120); }).observe(document.body, { childList: true, subtree: true });
    run();
  });
})();
