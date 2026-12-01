// "AI tìm thêm" in the theme library (Admin tổng): raw previews from open image sites for one place of one theme, nothing
// imported. The owner ticks what they like; those go in through mediaFromLink (art.js), into the library and the place.
//
//   mediaSearch {theme, slot, prompt?, model?: "haiku" | "sonnet" | "none", page?}
//     -> {items: [{src, preview, kind, w, h, site, page, tags}], queries: [...], note, by}
//
// A small, cheap model (Claude Haiku or Sonnet, the owner's own API key from the vault) only turns the place and the
// owner's words into search terms for each site; the search itself is the sites' own public APIs:
//   danbooru.donmai.us  anime art (tags), GIFs and short animations; only "general" and (for セクシー) "sensitive" ratings
//   safebooru.org       anime art, safe only
//   wallhaven.cc        wallpapers, SFW only
// Without a key (or with "none") the owner's words and the place's usual terms are searched as they are.
const { onCall, onRequest, HttpsError } = require("firebase-functions/v2/https");
const crypto = require("crypto");
const admin = require("firebase-admin");
const { ownerOnly } = require("./access");

const THEMES = {
  full: "セクシー (sexy): alluring adult anime women, fan-service and pin-up style; suggestive is wanted (curves, thighs, hips, butt, cleavage, swimsuits, tight or revealing outfits, poses from behind), never nude or explicit",
  calm: "まったり (calm): chill, pretty and cute: cozy everyday scenes, cute girls in casual or cosy clothes, smiles, pets, cafes, rain, pastel colours; wholesome, no fan service",
  funny: "おもしろ (funny): comedic anime moments in good quality: smug, surprised, crying, laughing or panicking faces, chibi, parody, gag scenes",
};
const SLOTS = {
  anh: ["pictures behind the video cards (wide, landscape)", ["img", "gif"]],
  loading: ["the picture in the loading screen frame (portrait or square)", ["img", "gif"]],
  opening: ["the big clip of the opening screen (landscape, 5-10 s, loops)", ["clip"]],
  gif: ["moving pictures for cut-ins and the cover", ["gif", "img"]],
  sleep: ["the machines page when every machine is off: sleeping, resting, night (clip or picture)", ["clip", "img", "gif"]],
  nhanvat: ["character pictures (one character, upper body, clear face)", ["img", "gif"]],
  lounge: ["a wide film strip at the foot of a page (landscape)", ["clip", "img", "gif"]],
  cutin: ["a character dashing across the screen: action, guns, racing, swords", ["clip", "img", "gif"]],
};
// a value of the vault's AI shelf (as links.js reads it): the portal's own entry wins over the machines' copy
async function secret(uid, name) {
  const db = admin.database(), set = (await db.ref(`vfs/${uid}/ai/set/${name}`).get()).val();
  if (set && typeof set === "object" && "v" in set) return String(set.v || "");
  try { return String(JSON.parse((await db.ref(`vfs/${uid}/ai/settings/data`).get()).val() || "{}")[name] || ""); } catch { return ""; }
}
const MODELS = { haiku: "claude-haiku-5-5", sonnet: "claude-sonnet-5-5" };
// left out whatever the rating says: anything sexual, and anything with a child in it
const BLOCK = /(^|\s)(loli|shota|child|toddler|young|aged_down|petite|flat_chest|nude|completely_nude|nipples|areolae|pussy|penis|sex|cum|censored|uncensored|topless|bottomless|nsfw|underwear_only|groping|bdsm|bondage|lingerie_only|guro|blood|gore|vore|scat)(\s|$)/;
const UA = "video-factory-portal/1.0 (personal studio picture library)";
// Low quality is left out at once: what the sites tag as poor, pictures that are too small for where they go (a picture is
// at least 1000 px on its short side and 1.2 megapixels; a GIF 360 px; a clip 480 px), and on Danbooru the
// ones nobody voted for. The rest come best first.
const POOR = /(^|\s)(lowres|jpeg_artifacts|blurry|bad_anatomy|bad_hands|bad_proportions|bad_perspective|ai-generated|ai_generated|watermark|web_address|upscaled|image_macro|low_quality|thumbnail|duplicate|md5_mismatch|scan_artifacts|crease|traced|tracing|unfinished|sketch|rough|doodle|paint_\(medium\)|oekaki)(\s|$)/;
const MIN = { img: { side: 1000, px: 1.2e6, score: 3 }, gif: { side: 360, px: 0, score: 2 }, clip: { side: 480, px: 0, score: 2 } };
const SITES = ["danbooru", "safebooru", "wallhaven", "konachan", "yandere", "openverse"];
function filterOf(raw) {
  const f = raw && typeof raw === "object" ? raw : {};
  const sites = Array.isArray(f.sites) ? f.sites.filter((x) => SITES.includes(x)) : SITES;
  return { sites: sites.length ? sites : SITES, small: f.small !== false, minSide: [600, 1000, 1500, 2000].includes(+f.minSide) ? +f.minSide : 1000, poor: f.poor !== false, votes: f.votes !== false, bg: ["alpha", "opaque"].includes(f.bg) ? f.bg : "" };
}
function good(it, f = filterOf()) {
  const m = MIN[it.kind]; if (!m) return false;
  const w = +it.w || 0, h = +it.h || 0;
  if (f.small) {
    const side = it.kind === "img" ? f.minSide : m.side;
    if (!w || !h || Math.min(w, h) < side || (it.kind === "img" && w * h < side * side * 1.2)) return false;
  }
  if (f.poor && it.poor) return false;
  if (f.bg === "alpha" && !it.alpha) return false;          // a place for cut-out pictures only
  if (f.bg === "opaque" && it.alpha) return false;          // a place that wants a picture filling its frame
  // votes: Danbooru, Konachan and yande.re have enough of them to go by (Safebooru too few; Wallhaven sorts by its own)
  if (f.votes && ["Danbooru", "Konachan", "yande.re"].includes(it.site) && (it.score || 0) < m.score) return false;
  return true;
}

async function getJson(url, ms = 15000) {
  const r = await fetch(url, { headers: { "User-Agent": UA, Accept: "application/json" }, signal: AbortSignal.timeout(ms) });
  if (!r.ok) throw new Error(`${new URL(url).hostname} ${r.status}`);
  return r.json();
}
const kindOfExt = (ext) => (/^(mp4|webm)$/i.test(ext) ? "clip" : /^gif$/i.test(ext) ? "gif" : /^(jpe?g|png|webp|avif)$/i.test(ext) ? "img" : "");

async function danbooru(tags, theme, kinds, page) {
  const t = String(tags || "").trim().split(/\s+/).filter(Boolean).slice(0, 2);   // an anonymous search takes two tags
  if (kinds.length === 1 && kinds[0] === "gif" && !t.includes("animated_gif")) t.splice(1, 1, "animated_gif");
  if (kinds.length === 1 && kinds[0] === "clip" && !t.includes("animated")) t.splice(1, 1, "animated");
  const rows = await getJson(`https://danbooru.donmai.us/posts.json?limit=80&page=${page}&tags=${encodeURIComponent(t.join(" "))}`);
  const ok = theme === "full" ? ["g", "s"] : ["g"];
  return (Array.isArray(rows) ? rows : []).filter((p) => p && p.file_url && ok.includes(p.rating) && !BLOCK.test(` ${p.tag_string} `))
    .map((p) => ({ src: p.file_url, preview: p.preview_file_url || p.large_file_url, sample: p.large_file_url || p.file_url, kind: kindOfExt(p.file_ext), w: p.image_width, h: p.image_height, site: "Danbooru", pid: p.id, sim: { artist: String(p.tag_string_artist || "").slice(0, 80), character: String(p.tag_string_character || "").slice(0, 120), copyright: String(p.tag_string_copyright || "").slice(0, 120), general: String(p.tag_string_general || "").slice(0, 400) }, page: `https://danbooru.donmai.us/posts/${p.id}`, tags: String(p.tag_string_character || p.tag_string_copyright || "").slice(0, 120), bytes: p.file_size, score: +p.score || 0, poor: POOR.test(` ${p.tag_string} `), alpha: /(^|\s)transparent_background(\s|$)/.test(p.tag_string || "") }));
}
async function safebooru(tags, kinds, page) {
  let t = String(tags || "").trim().split(/\s+/).filter(Boolean).slice(0, 4);
  if (kinds.length === 1 && kinds[0] === "gif") t = [...t, "animated_gif"];
  const rows = await getJson(`https://safebooru.org/index.php?page=dapi&s=post&q=index&json=1&limit=60&pid=${page - 1}&tags=${encodeURIComponent([...t, "-rating:questionable", "-rating:explicit"].join(" "))}`);
  return (Array.isArray(rows) ? rows : []).filter((p) => p && p.image && !BLOCK.test(` ${p.tags} `)).map((p) => {
    const ext = String(p.image).split(".").pop(), file = p.file_url || `https://safebooru.org/images/${p.directory}/${p.image}`;
    return { score: +p.score || 0, poor: POOR.test(` ${p.tags} `), alpha: /(^|\s)transparent_background(\s|$)/.test(p.tags || ""), pid: p.id, sim: { tags: String(p.tags || "").trim().slice(0, 400) }, src: file, preview: p.preview_url || `https://safebooru.org/thumbnails/${p.directory}/thumbnail_${p.image.replace(/\.\w+$/, ".jpg")}`, kind: kindOfExt(ext), w: p.width, h: p.height, site: "Safebooru", page: `https://safebooru.org/index.php?page=post&s=view&id=${p.id}`, tags: "" };
  }).filter(Boolean);
}
// Konachan (.net: its safe half) and yande.re: anime wallpapers and scans, Moebooru boards that take Danbooru's tags; only
// the safe rating. A file too heavy to bring in is taken in its large JPEG instead.
// Their tags are not quite Danbooru's: the head counts (1girl, solo...) are not there, "scenery" is "scenic" or "landscape". When
// the words together find nothing, each is tried alone.
const MOE_SKIP = new Set(["1girl", "1boy", "2girls", "3girls", "multiple_girls", "solo", "solo_focus", "looking_at_viewer"]);
async function moebooru(host, tags, kinds, page) {
  const words = String(tags || "").trim().split(/\s+/).filter((w) => w && !MOE_SKIP.has(w)).map((w) => (w === "scenery" ? (host === "yande.re" ? "landscape" : "scenic") : w)).slice(0, 4);
  const extra = [...(kinds.length === 1 && kinds[0] === "gif" ? ["animated_gif"] : []), ...(kinds.length === 1 && kinds[0] === "clip" ? ["animated"] : []), ...(host === "yande.re" ? ["rating:s"] : [])];
  const tries = words.length > 1 ? [words, ...words.map((w) => [w])] : [words];
  let rows = [];
  for (const t of tries) {
    rows = await getJson(`https://${host}/post.json?limit=60&page=${page}&tags=${encodeURIComponent([...t, ...extra].join(" "))}`);
    if (Array.isArray(rows) && rows.length) break;
  }
  const name = host === "yande.re" ? "yande.re" : "Konachan";
  return (Array.isArray(rows) ? rows : []).filter((p) => p && p.file_url && p.rating === "s" && !BLOCK.test(` ${p.tags} `)).map((p) => {
    const heavy = (+p.file_size || 0) > 12 * 1048576 && p.jpeg_url;
    const src = heavy ? p.jpeg_url : p.file_url;
    return { src, preview: p.preview_url, sample: p.sample_url || src, kind: kindOfExt(String(p.file_ext || src.split("?")[0].split(".").pop())), w: p.width, h: p.height,
      site: name, pid: p.id, sim: { tags: String(p.tags || "").slice(0, 400) }, page: `https://${host}/post/show/${p.id}`, tags: "", bytes: heavy ? +p.jpeg_file_size || 0 : +p.file_size || 0, score: +p.score || 0, poor: POOR.test(` ${p.tags} `), alpha: /(^|\s)(transparent_png|transparent_background|transparent)(\s|$)/.test(p.tags || "") };
  });
}
// Openverse: pictures under free licences (photos mostly: scenery, nature, cosy rooms), the licence shown with each
async function openverse(q, page) {
  const d = await getJson(`https://api.openverse.org/v1/images/?q=${encodeURIComponent(String(q || "").slice(0, 100))}&page=${page}&page_size=20&mature=false&size=large`);
  return (d?.results || []).filter((p) => p.url && p.thumbnail).map((p) => ({ src: p.url, preview: p.thumbnail, kind: kindOfExt(String(p.filetype || p.url.split("?")[0].split(".").pop() || "jpg")) || "img",
    w: p.width, h: p.height, site: "Openverse", pid: p.id, page: p.foreign_landing_url || p.url, tags: `${p.license ? `CC ${String(p.license).toUpperCase()}` : ""}${p.creator ? ` · ${p.creator}` : ""}`.trim(), bytes: +p.filesize || 0, score: 0, poor: false }));
}
async function wallhaven(q, page, big = true) {
  const d = await getJson(`https://wallhaven.cc/api/v1/search?q=${encodeURIComponent(String(q || "").slice(0, 100))}&categories=110&purity=100&sorting=relevance${big ? "&atleast=1600x900" : ""}&page=${page}`);
  return (d?.data || []).filter((p) => p.purity === "sfw").map((p) => ({ src: p.path, preview: p.thumbs?.large || p.thumbs?.small, kind: kindOfExt(String(p.file_type || "").split("/")[1] || "jpg"), w: p.dimension_x, h: p.dimension_y, site: "Wallhaven", pid: p.id, page: p.url, tags: "", bytes: p.file_size, score: Math.round((+p.favorites || 0) / 5) }));
}

// how the search terms are written (the same text on the machines: main.py /api/media/plan)
const PLAN_SYSTEM = "You turn a request for pictures into search terms for image sites. danbooru: exactly one or two real danbooru tags separated by a space "
  + "(underscores inside a tag, e.g. 'thick_thighs ass' or 'hatsune_miku smile'); safebooru: up to three danbooru-style tags; wallhaven: a short English keyword phrase. "
  + "Follow the owner's words closely: translate each wish (often Vietnamese) into the nearest real tags and keep its intent and strength; do not soften it, do not swap "
  + "in a different subject. Never add rating:, order: or score: terms: the server filters ratings by the theme itself. Give 4 to 6 queries, varied, the closest first; "
  + "prefer danbooru for GIFs and clips (animated_gif, animated). Never ask for nudity, sex or anyone who looks underage. `note`: one short sentence in Vietnamese saying what you searched for.";
const PLAN = {
  type: "object",
  properties: {
    queries: { type: "array", items: { type: "object", properties: {
      site: { type: "string", enum: ["danbooru", "safebooru", "wallhaven"] },
      terms: { type: "string" },
    }, required: ["site", "terms"], additionalProperties: false } },
    note: { type: "string" },
  },
  required: ["queries", "note"], additionalProperties: false,
};
async function plan(key, model, theme, slot, prompt) {
  const SDK = require("@anthropic-ai/sdk"), Anthropic = SDK.default || SDK;
  const client = new Anthropic({ apiKey: key, timeout: 40000, maxRetries: 1 });
  const [where, kinds] = SLOTS[slot];
  const res = await client.messages.create({
    model, max_tokens: 2000,
    output_config: { effort: "low", format: { type: "json_schema", schema: PLAN } },
    system: PLAN_SYSTEM,
    messages: [{ role: "user", content: `Theme: ${THEMES[theme]}\nPlace: ${where}\nKinds wanted: ${kinds.join(", ")}\nThe owner's words (may be Vietnamese, may be empty): ${String(prompt || "").slice(0, 400) || "(none)"}` }],
  });
  if (res.stop_reason === "refusal") throw new Error("refused");
  const text = (res.content || []).filter((b) => b.type === "text").map((b) => b.text).join("");
  const out = JSON.parse(text);
  return { queries: (out.queries || []).slice(0, 6), note: String(out.note || "").slice(0, 300) };
}
function fallback(theme, slot, prompt) {
  const words = String(prompt || "").trim();
  const base = { full: ["1girl swimsuit", "1girl dress"], calm: ["scenery sky", "1girl sleeping"], funny: ["chibi", "parody", "smug", "surprised", "laughing", "crying"] }[theme];
  const anim = SLOTS[slot][1][0] === "clip" ? "animated" : SLOTS[slot][1][0] === "gif" ? "animated_gif" : "";
  const tag = words.toLowerCase().replace(/[^\p{L}\p{N}\s_]/gu, "").trim().replace(/\s+/g, "_");
  return { queries: [...(tag ? [{ site: "danbooru", terms: [tag, anim].filter(Boolean).join(" ") }, { site: "wallhaven", terms: words }] : []),
    ...base.map((b) => ({ site: "danbooru", terms: anim ? `${b.split(" ")[0]} ${anim}` : b })), { site: "wallhaven", terms: `anime ${theme === "funny" ? "funny" : theme === "calm" ? "cozy" : "girl"}` }], note: "" };
}

const SHUT = /^https:\/\/(cdn\.donmai\.us|danbooru\.donmai\.us|safebooru\.org)\//;
let peekKey = null;
async function peekSecret() {
  if (peekKey) return peekKey;
  const ref = admin.database().ref("vfpush/peek");
  let v = (await ref.get()).val();
  if (!v) v = (await ref.transaction((cur) => cur || crypto.randomBytes(32).toString("hex"))).snapshot.val();
  return (peekKey = v);
}
const sign = (u, key) => crypto.createHmac("sha256", key).update(u).digest("hex").slice(0, 32);
const peekUrl = (u, key) => `https://us-central1-${process.env.GCLOUD_PROJECT}.cloudfunctions.net/mediaPeek?u=${encodeURIComponent(u)}&s=${sign(u, key)}`;
async function inline(url) {
  try {
    const r = await fetch(url, { headers: { "User-Agent": UA }, signal: AbortSignal.timeout(8000) });
    const t = (r.headers.get("content-type") || "").split(";")[0];
    if (!r.ok || !/^image\//.test(t)) return "";
    const b = Buffer.from(await r.arrayBuffer());
    return b.length < 200000 ? `data:${t};base64,${b.toString("base64")}` : "";
  } catch { return ""; }
}
async function forBrowser(items) {
  const key = await peekSecret(), shut = items.filter((x) => SHUT.test(x.preview));
  for (let i = 0; i < shut.length; i += 16) await Promise.all(shut.slice(i, i + 16).map(async (x) => { x.preview = await inline(x.preview); }));
  for (const x of items) if (SHUT.test(x.src)) x.view = peekUrl(x.kind === "clip" ? x.src : x.sample || x.src, key);
  return items.filter((x) => x.preview);
}

exports.mediaPeek = onRequest({ memory: "256MiB", timeoutSeconds: 60, maxInstances: 4 }, async (req, res) => {
  const u = String(req.query.u || ""), s = String(req.query.s || "");
  if (!SHUT.test(u) || u.length > 600 || !s || sign(u, await peekSecret()) !== s) return void res.status(403).send("no");
  try {
    const r = await fetch(u, { headers: { "User-Agent": UA }, signal: AbortSignal.timeout(50000) });
    const t = (r.headers.get("content-type") || "").split(";")[0];
    if (!r.ok || !/^(image|video)\//.test(t)) return void res.status(502).send("no");
    const b = Buffer.from(await r.arrayBuffer());
    if (b.length > 30 * 1048576) return void res.status(413).send("too big");
    res.set("Content-Type", t).set("Cache-Control", "public, max-age=86400").send(b);
  } catch { res.status(504).send("no"); }
});

// "Tìm ảnh giống": what makes a picture itself on its site. Danbooru: its artist, its character, its series with a
// telling tag; the other boards: their telling tags (not the head counts, hair colours and the like that every picture has);
// Wallhaven and Openverse: their own "similar" and "related".
const COMMON = new Set(("1girl 1boy 2girls 3girls multiple_girls solo solo_focus long_hair short_hair medium_hair very_long_hair looking_at_viewer blush smile open_mouth closed_mouth "
  + "breasts small_breasts medium_breasts large_breasts huge_breasts simple_background white_background highres absurdres commentary_request commentary english_commentary bangs "
  + "blue_eyes brown_eyes red_eyes green_eyes purple_eyes yellow_eyes black_hair brown_hair blonde_hair white_hair grey_hair pink_hair red_hair blue_hair silver_hair hair_ornament "
  + "shirt skirt dress long_sleeves jewelry earrings holding standing sitting cowboy_shot full_body upper_body day outdoors indoors tagme translated translation_request "
  + "navel cleavage collarbone thighs bare_shoulders gloves hat ribbon bow animal_ears tail wings").split(" "));
const telling = (tags) => String(tags || "").split(/\s+/).filter((t) => t && !COMMON.has(t) && !/^(rating|order|score|width|height|user):/.test(t) && !/_request$|^highres|^absurdres|resolution/.test(t));
function similarJobs(like, theme, kinds, page, on) {
  const jobs = [], q = [], add = (site, name, go) => { if (on(site)) jobs.push([name, go]); };
  const first = (str) => String(str || "").split(/\s+/).filter(Boolean)[0] || "";
  if (like.site === "Wallhaven" && like.pid) { add("wallhaven", "Wallhaven", () => wallhaven(`like:${like.pid}`, page, false)); q.push({ site: "wallhaven", terms: `like:${like.pid}` }); }
  else if (like.site === "Openverse" && like.pid) {
    add("openverse", "Openverse", async () => { const d = await getJson(`https://api.openverse.org/v1/images/${encodeURIComponent(like.pid)}/related/?page_size=20`); return (d?.results || []).filter((p) => p.url && p.thumbnail).map((p) => ({ src: p.url, preview: p.thumbnail, kind: "img", w: p.width, h: p.height, site: "Openverse", pid: p.id, page: p.foreign_landing_url || p.url, tags: p.license ? `CC ${String(p.license).toUpperCase()}` : "", bytes: +p.filesize || 0, score: 0, poor: false })); });
    q.push({ site: "openverse", terms: "related" });
  } else {
    const sim = like.sim || {};
    const artist = first(sim.artist), character = first(sim.character), copyright = first(sim.copyright);
    const general = telling(sim.general || sim.tags).filter((t) => t !== artist && t !== character && t !== copyright);
    const named = telling(sim.tags).filter((t) => /_\(/.test(t));   // other boards: "name_(series)" tags are characters and series
    const sets = [];
    if (artist) sets.push(artist);                                  // the same hand: the closest likeness
    if (character) sets.push(character + (general[0] ? ` ${general[0]}` : ""));
    if (copyright && copyright !== "original") sets.push(copyright + (general[1] ? ` ${general[1]}` : general[0] ? ` ${general[0]}` : ""));
    named.slice(0, 2).forEach((t) => sets.push(t));
    if (sets.length < 3) sets.push(general.slice(0, 2).join(" "), general.slice(2, 4).join(" "));
    for (const t of [...new Set(sets.filter(Boolean))].slice(0, 4)) {
      q.push({ site: "danbooru", terms: t });
      add("danbooru", "Danbooru", () => danbooru(t, theme, kinds, page));
      add("konachan", "Konachan", () => moebooru("konachan.net", t, kinds, page));
      add("yandere", "yande.re", () => moebooru("yande.re", t, kinds, page));
    }
    if (general.length) { const t = general.slice(0, 3).join(" "); q.push({ site: "safebooru", terms: t }); add("safebooru", "Safebooru", () => safebooru(t, kinds, page)); }
  }
  return { jobs, queries: q };
}

exports.mediaSearch = onCall({ memory: "512MiB", timeoutSeconds: 90 }, async (req) => {
  const uid = await ownerOnly(req);
  const { theme, slot } = req.data || {};
  if (!THEMES[theme] || !SLOTS[slot]) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const prompt = String(req.data?.prompt || "").slice(0, 400), page = Math.max(1, Math.min(20, parseInt(req.data?.page, 10) || 1));
  const kinds = SLOTS[slot][1], want = MODELS[req.data?.model];
  let p = null, by = "";
  // the search terms may come already written by a machine's own AI (Claude Code / Codex on its subscription: main.py /api/media/plan)
  const clean = (t) => String(t || "").split(/\s+/).filter((w) => w && !/^-?(rating|order|score|limit):/i.test(w)).join(" ").slice(0, 100);
  const given = Array.isArray(req.data?.queries) ? req.data.queries.filter((x) => x && ["danbooru", "safebooru", "wallhaven"].includes(x.site) && typeof x.terms === "string").slice(0, 6).map((x) => ({ site: x.site, terms: clean(x.terms) })).filter((x) => x.terms) : [];
  if (given.length) { p = { queries: given, note: String(req.data?.note || "").slice(0, 300) }; by = String(req.data?.by || "máy").slice(0, 80); }
  else if (want) {
    const key = await secret(uid, "anthropic_api_key").catch(() => "");
    if (key) { try { p = await plan(key, want, theme, slot, prompt); by = want; } catch (err) { console.warn("mediaSearch plan", err?.message); by = "keywords (AI lỗi)"; } }
    else by = "keywords (chưa có Claude API key)";
  }
  const like = req.data?.like && typeof req.data.like === "object" ? { site: String(req.data.like.site || "").slice(0, 20), pid: String(req.data.like.pid ?? "").slice(0, 60), sim: req.data.like.sim && typeof req.data.like.sim === "object" ? Object.fromEntries(Object.entries(req.data.like.sim).map(([k, v]) => [k, String(v || "").slice(0, 400)])) : {} } : null;
  if (like) p = { queries: [], note: "" };
  if (p) p.queries = p.queries.map((x) => ({ ...x, terms: clean(x.terms) })).filter((x) => x.terms);
  if (!like && (!p || !p.queries.length)) p = fallback(theme, slot, prompt);
  // every query goes to the sites that read it: Danbooru's tags also to Konachan and yande.re, Wallhaven's words also to Openverse
  const f = filterOf(req.data?.filters), on = (k) => f.sites.includes(k);
  let jobs = [];
  if (like) { const sj = similarJobs(like, theme, kinds, page, on); jobs = sj.jobs; p.queries = sj.queries; p.note = "Ảnh giống ảnh bạn chọn: cùng họa sĩ, nhân vật, bộ truyện hoặc nhãn đặc trưng."; by = "tìm ảnh giống"; }
  const cutOnly = f.bg === "alpha";
  const withTag = (t, tag) => [tag, ...String(t).split(/\s+/).filter(Boolean)].slice(0, 2).join(" ");   // Danbooru takes two tags: the transparent one first
  for (const x of like ? [] : p.queries) {
    if (cutOnly && x.site === "danbooru") {
      if (on("danbooru")) jobs.push(["Danbooru", () => danbooru(withTag(x.terms, "transparent_background"), theme, kinds, page)]);
      if (on("konachan")) jobs.push(["Konachan", () => moebooru("konachan.net", `${x.terms} transparent`, kinds, page)]);   // its tag is "transparent"
      if (on("yandere")) jobs.push(["yande.re", () => moebooru("yande.re", `${x.terms} transparent_png`, kinds, page)]);
      continue;
    }
    if (cutOnly && x.site !== "safebooru") continue;
    if (cutOnly) { if (on("safebooru")) jobs.push(["Safebooru", () => safebooru(`${x.terms} transparent_background`, kinds, page)]); continue; }
    if (x.site === "danbooru") {
      if (on("danbooru")) jobs.push(["Danbooru", () => danbooru(x.terms, theme, kinds, page)]);
      if (on("konachan")) jobs.push(["Konachan", () => moebooru("konachan.net", x.terms, kinds, page)]);
      if (on("yandere")) jobs.push(["yande.re", () => moebooru("yande.re", x.terms, kinds, page)]);
    } else if (x.site === "safebooru") { if (on("safebooru")) jobs.push(["Safebooru", () => safebooru(x.terms, kinds, page)]); }
    else {
      if (on("wallhaven")) jobs.push(["Wallhaven", () => wallhaven(x.terms, page, f.small)]);
      if (on("openverse") && kinds.includes("img")) jobs.push(["Openverse", () => openverse(x.terms, page)]);
    }
  }
  const runs = await Promise.allSettled(jobs.map(([, go]) => go()));
  const seen = new Set(), items = [];
  let dropped = 0;
  for (const r of runs) for (const it of r.status === "fulfilled" ? r.value : []) {
    if (!it.src || !it.preview || !kinds.includes(it.kind) || seen.has(it.src) || (like && it.site === like.site && String(it.pid) === like.pid)) continue;
    if (it.kind === "clip" ? it.bytes > 30 * 1048576 : it.bytes > 12 * 1048576) continue;
    if (!good(it, f)) { dropped++; continue; }
    seen.add(it.src); items.push(it);
  }
  const failed = runs.map((r, i) => (r.status === "rejected" ? `${jobs[i][0]}: ${String(r.reason?.message || r.reason).slice(0, 80)}` : "")).filter(Boolean);
  // best first within each site, the sites taking turns: one site with many votes does not push the others out of the 160
  const bySite = {};
  for (const it of items) (bySite[it.site] ||= []).push(it);
  Object.values(bySite).forEach((l) => l.sort((a, b) => (b.score || 0) - (a.score || 0) || (+b.w * +b.h) - (+a.w * +a.h)));
  const lists = Object.values(bySite), mixed = [];
  for (let i = 0; mixed.length < 160 && lists.some((l) => l[i]); i++) for (const l of lists) if (l[i] && mixed.length < 160) mixed.push(l[i]);
  return { items: await forBrowser(mixed), queries: p.queries, note: p.note, by: by || "keywords", failed, dropped };
});

exports._find = { danbooru, safebooru, wallhaven, moebooru, openverse, fallback, plan, good, filterOf, similarJobs };
