/* Content script injected into Google Flow (https://labs.google/*).
 * Human-in-the-loop helper:
 *  - Receives deep-links (#vf_vid=...) from Video Factory Web App
 *  - Fills prompt box + attaches up to 3 reference images via DataTransfer (NEVER auto-clicks Generate)
 *  - Scans generated output images/videos on Flow so the owner picks the approved output & pushes it straight back to Video Factory
 */
(() => {
  function reportDeepLink() {
    const hash = (location.hash || "").replace(/^#/, "");
    if (!hash.includes("vf_")) return;
    const qs = new URLSearchParams(hash);
    const cid = Number(qs.get("vf_cid") || 0);
    const vid = Number(qs.get("vf_vid") || 0);
    if (!cid && !vid) return;
    chrome.runtime.sendMessage({
      type: "VF_DEEP_LINK",
      payload: {
        cid,
        vid,
        tab: qs.get("vf_tab") || "scenes",
        scene_index: qs.has("vf_idx") ? Number(qs.get("vf_idx")) : -1,
        slug: qs.get("vf_slug") || "",
        clip_id: qs.get("vf_clip") || "",
        nonce: Number(qs.get("vf_t") || Date.now()),
        auto_inject: true,
      },
    }).catch(() => {});
  }
  window.addEventListener("hashchange", reportDeepLink);
  setTimeout(reportDeepLink, 500);

  function findPromptInput() {
    const selectors = [
      'textarea[placeholder*="prompt" i]',
      'textarea[aria-label*="prompt" i]',
      'textarea[placeholder*="describe" i]',
      'textarea[placeholder*="describe what" i]',
      'div[contenteditable="true"][role="textbox"]',
      'div[contenteditable="true"][data-slate-editor="true"]',
      'textarea:not([disabled])',
    ];
    for (const sel of selectors) {
      const nodes = [...document.querySelectorAll(sel)].filter((el) => {
        const r = el.getBoundingClientRect();
        return r.width > 120 && r.height > 20 && getComputedStyle(el).visibility !== "hidden";
      });
      if (nodes.length) return nodes[nodes.length - 1];
    }
    return null;
  }

  function setPromptText(el, text) {
    el.focus();
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value")?.set
        || Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
      if (setter) setter.call(el, text);
      else el.value = text;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    }
    // Contenteditable / Slate / ProseMirror
    document.execCommand("selectAll", false, null);
    document.execCommand("insertText", false, text);
    el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    return true;
  }

  async function dataUrlToFile(dataUrl, filename) {
    const res = await fetch(dataUrl);
    const blob = await res.blob();
    return new File([blob], filename, { type: blob.type || "image/png" });
  }

  async function attachReferenceFiles(filesData) {
    if (!filesData || !filesData.length) return { attached: 0 };
    const inputs = [...document.querySelectorAll('input[type="file"]')];
    if (!inputs.length) return { attached: 0, note: "Hãy bấm nút '+' / Upload trên Flow để mở ô nạp ảnh mẫu nếu cần." };
    const target = inputs.find((i) => !i.disabled && (!i.accept || i.accept.includes("image"))) || inputs[0];
    const dt = new DataTransfer();
    for (let k = 0; k < filesData.length; k++) {
      const item = filesData[k];
      const file = await dataUrlToFile(item.dataUrl, item.name || `ref_${k + 1}.png`);
      dt.items.add(file);
    }
    target.files = dt.files;
    target.dispatchEvent(new Event("change", { bubbles: true }));
    return { attached: filesData.length };
  }

  function scanMedia() {
    const imgs = [];
    const seen = new Set();
    document.querySelectorAll("img").forEach((img, order) => {
      const r = img.getBoundingClientRect();
      const src = img.currentSrc || img.src || "";
      if (!src || seen.has(src)) return;
      if (r.width >= 150 && r.height >= 100 && (img.naturalWidth >= 320 || src.startsWith("blob:") || src.startsWith("data:"))) {
        seen.add(src);
        imgs.push({
          kind: "image",
          src,
          w: img.naturalWidth || Math.round(r.width),
          h: img.naturalHeight || Math.round(r.height),
          area: (img.naturalWidth || r.width) * (img.naturalHeight || r.height),
          order,
        });
      }
    });
    // Prefer newest generated items on Flow (usually rendered lower or first in grid; sort newest/largest first)
    imgs.sort((a, b) => (b.order - a.order) || (b.area - a.area));

    const vids = [];
    document.querySelectorAll("video").forEach((v, order) => {
      const src = v.currentSrc || v.src || v.querySelector("source")?.src || "";
      if (src && !seen.has(src)) {
        seen.add(src);
        vids.push({ kind: "video", src, poster: v.poster || "", duration: Math.round(v.duration || 0), order });
      }
    });
    vids.sort((a, b) => b.order - a.order);
    return { images: imgs.slice(0, 16), videos: vids.slice(0, 10) };
  }

  async function captureBlobToDataUrl(url) {
    try {
      const res = await fetch(url, { credentials: "include" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      return await new Promise((resolve, reject) => {
        const fr = new FileReader();
        fr.onload = () => resolve({ ok: true, dataUrl: fr.result, mime: blob.type });
        fr.onerror = () => reject(new Error("Không đọc được file từ trình duyệt."));
        fr.readAsDataURL(blob);
      });
    } catch (err) {
      // Fallback: try drawing same-origin/CORS-clean <img> to canvas; otherwise let background.js fetch with host_permissions
      const img = [...document.querySelectorAll("img")].find((i) => (i.currentSrc || i.src) === url);
      if (img && img.naturalWidth > 0) {
        try {
          const c = document.createElement("canvas");
          c.width = img.naturalWidth;
          c.height = img.naturalHeight;
          c.getContext("2d").drawImage(img, 0, 0);
          return { ok: true, dataUrl: c.toDataURL("image/png"), mime: "image/png" };
        } catch {}
      }
      return { ok: false, needBgFetch: true, error: String(err) };
    }
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    (async () => {
      if (msg?.type === "INJECT_PROMPT") {
        const el = findPromptInput();
        if (!el) {
          try { await navigator.clipboard.writeText(msg.prompt || ""); } catch {}
          return sendResponse({ ok: false, copied: true, error: "Chưa thấy ô nhập prompt trên tab Flow (đã tự copy vào Clipboard để bạn Ctrl+V)." });
        }
        setPromptText(el, msg.prompt || "");
        let attachRes = { attached: 0 };
        if (msg.refs?.length) attachRes = await attachReferenceFiles(msg.refs);
        el.scrollIntoView({ block: "center", behavior: "smooth" });
        return sendResponse({ ok: true, ...attachRes });
      }
      if (msg?.type === "SCAN_MEDIA") {
        return sendResponse({ ok: true, ...scanMedia() });
      }
      if (msg?.type === "GRAB_MEDIA") {
        const out = await captureBlobToDataUrl(msg.src);
        return sendResponse(out);
      }
      sendResponse({ ok: false, error: "Unknown message" });
    })().catch((err) => sendResponse({ ok: false, error: String(err) }));
    return true;
  });
})();
