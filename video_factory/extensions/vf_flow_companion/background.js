/* Service worker: opens Side Panel, relays deep-links from Video Factory, and fetches assets without CORS limits. */
chrome.runtime.onInstalled.addListener(() => {
  if (chrome.sidePanel?.setPanelBehavior) {
    chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
  }
});

function parseDeepLink(urlStr) {
  if (!urlStr || !urlStr.includes("#")) return null;
  const hash = urlStr.split("#").slice(1).join("#");
  if (!hash.includes("vf_")) return null;
  const qs = new URLSearchParams(hash);
  const cid = Number(qs.get("vf_cid") || 0);
  const vid = Number(qs.get("vf_vid") || 0);
  const tab = qs.get("vf_tab") || "";
  const scene_index = qs.has("vf_idx") ? Number(qs.get("vf_idx")) : -1;
  const slug = qs.get("vf_slug") || "";
  const clip_id = qs.get("vf_clip") || "";
  const nonce = Number(qs.get("vf_t") || Date.now());
  if (!cid && !vid) return null;
  return { cid, vid, tab, scene_index, slug, clip_id, nonce, auto_inject: true };
}

chrome.tabs.onUpdated.addListener((_tabId, info, tab) => {
  const targetUrl = info.url || (info.status === "complete" ? tab?.url : "");
  if (!targetUrl || !targetUrl.startsWith("https://labs.google/")) return;
  const dl = parseDeepLink(targetUrl);
  if (!dl) return;
  chrome.storage.local.set({ pendingFocus: dl }).catch(() => {});
  chrome.runtime.sendMessage({ type: "VF_FOCUS", payload: dl }).catch(() => {});
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "VF_DEEP_LINK" && msg.payload) {
    chrome.storage.local.set({ pendingFocus: msg.payload }).catch(() => {});
    chrome.runtime.sendMessage({ type: "VF_FOCUS", payload: msg.payload }).catch(() => {});
    sendResponse({ ok: true });
    return false;
  }
  if (msg?.type === "FETCH_AS_DATAURL" && msg.url) {
    fetch(msg.url, { credentials: "include" })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        const buf = await blob.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i += 0x8000) {
          bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        }
        const b64 = btoa(bin);
        sendResponse({ ok: true, mime: blob.type || "image/png", dataUrl: `data:${blob.type || "image/png"};base64,${b64}` });
      })
      .catch((err) => sendResponse({ ok: false, error: String(err) }));
    return true;
  }
  return false;
});
