// Video Factory portal: the service worker. It does one thing: show the news the server pushes to this device
// (functions/push.js) and, when a notification is clicked, bring the portal to the page it speaks of.
// It keeps NO copy of the site and answers no request: every page load takes fresh code from the server.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (ev) => ev.waitUntil(self.clients.claim()));

const UA = (self.navigator && self.navigator.userAgent) || "";
// Safari (iPhone, iPad, Mac) takes a subscription away from a site whose pushes show nothing, so there every push is shown.
const APPLE = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && /AppleWebKit/.test(UA) && !/Chrom|Edg\//.test(UA));
const hubHash = (u) => { try { return new URL(u).hash.startsWith("#/hub"); } catch { return false; } };
const windows = () => self.clients.matchAll({ type: "window", includeUncontrolled: true });

self.addEventListener("push", (ev) => {
  let d = {};
  try { d = ev.data ? ev.data.json() : {}; } catch { try { d = { body: ev.data.text() }; } catch {} }
  if (!d || typeof d !== "object") d = {};
  ev.waitUntil((async () => {
    // the admin pages, open and in front, already say this news themselves (a toast and the bell)
    const watching = (await windows()).some((c) => c.focused && c.visibilityState === "visible" && hubHash(c.url));
    if (watching && !d.force && !APPLE) return;
    const opt = { body: String(d.body || ""), icon: "/icons/icon-192.png", badge: "/icons/badge-96.png", data: { url: String(d.url || "#/hub") } };
    if (d.tag) { opt.tag = String(d.tag); opt.renotify = true; }  // a newer state of the same video or machine takes the older notice's place
    if (d.at) opt.timestamp = +d.at;
    if (d.sticky) { opt.requireInteraction = true; opt.vibrate = [300, 150, 300, 150, 300]; }  // an owner's warning stays on screen until tapped
    await self.registration.showNotification(String(d.title || "Video Factory"), opt);
  })());
});

self.addEventListener("notificationclick", (ev) => {
  ev.notification.close();
  const asked = String((ev.notification.data && ev.notification.data.url) || ""), url = asked.startsWith("#/hub") ? asked : "#/hub";
  ev.waitUntil((async () => {
    const all = await windows(), w = all.find((c) => c.focused) || all.find((c) => c.visibilityState === "visible") || all[0];
    if (w) {
      // the pages live after the "#": the open window is told where to go (hub.js) instead of being loaded again
      try { await w.focus(); } catch {}
      w.postMessage({ t: "vf-go", url });
      return;
    }
    await self.clients.openWindow("/?push=1" + url);
  })());
});
