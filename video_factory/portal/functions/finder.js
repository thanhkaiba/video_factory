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
  full: "セクシー (sexy): glamorous, alluring anime women, pin-up style, elegant poses, swimsuits and dresses; tasteful, never nude",
  calm: "まったり (calm): gentle, cozy, soft-coloured anime scenes, relaxing, quiet, pastel",
  funny: "おもしろ (funny): funny anime reaction faces, chibi, comedic expressions, meme-like moments",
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
function good(it) {
  const m = MIN[it.kind]; if (!m) return false;
  const w = +it.w || 0, h = +it.h || 0;
  if (!w || !h || Math.min(w, h) < m.side || w * h < m.px) return false;
  if (it.site === "Danbooru" && (it.score || 0) < m.score) return false;   // Safebooru's votes are too few to go by; Wallhaven sorts by its own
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
  return (Array.isArray(rows) ? rows : []).filter((p) => p && p.file_url && ok.includes(p.rating) && !BLOCK.test(` ${p.tag_string} `) && !POOR.test(` ${p.tag_string} `))
    .map((p) => ({ src: p.file_url, preview: p.preview_file_url || p.large_file_url, sample: p.large_file_url || p.file_url, kind: kindOfExt(p.file_ext), w: p.image_width, h: p.image_height, site: "Danbooru", page: `https://danbooru.donmai.us/posts/${p.id}`, tags: String(p.tag_string_character || p.tag_string_copyright || "").slice(0, 120), bytes: p.file_size, score: +p.score || 0 }));
}
async function safebooru(tags, kinds, page) {
  let t = String(tags || "").trim().split(/\s+/).filter(Boolean).slice(0, 4);
  if (kinds.length === 1 && kinds[0] === "gif") t = [...t, "animated_gif"];
  const rows = await getJson(`https://safebooru.org/index.php?page=dapi&s=post&q=index&json=1&limit=60&pid=${page - 1}&tags=${encodeURIComponent([...t, "-rating:questionable", "-rating:explicit"].join(" "))}`);
  return (Array.isArray(rows) ? rows : []).filter((p) => p && p.image && !BLOCK.test(` ${p.tags} `)).map((p) => {
    const ext = String(p.image).split(".").pop(), file = p.file_url || `https://safebooru.org/images/${p.directory}/${p.image}`;
    if (POOR.test(` ${p.tags} `)) return null;
    return { score: +p.score || 0, src: file, preview: p.preview_url || `https://safebooru.org/thumbnails/${p.directory}/thumbnail_${p.image.replace(/\.\w+$/, ".jpg")}`, kind: kindOfExt(ext), w: p.width, h: p.height, site: "Safebooru", page: `https://safebooru.org/index.php?page=post&s=view&id=${p.id}`, tags: "" };
  }).filter(Boolean);
}
async function wallhaven(q, page) {
  const d = await getJson(`https://wallhaven.cc/api/v1/search?q=${encodeURIComponent(String(q || "").slice(0, 100))}&categories=110&purity=100&sorting=relevance&atleast=1600x900&page=${page}`);
  return (d?.data || []).filter((p) => p.purity === "sfw").map((p) => ({ src: p.path, preview: p.thumbs?.large || p.thumbs?.small, kind: kindOfExt(String(p.file_type || "").split("/")[1] || "jpg"), w: p.dimension_x, h: p.dimension_y, site: "Wallhaven", page: p.url, tags: "", bytes: p.file_size, score: Math.round((+p.favorites || 0) / 5) }));
}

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
    system: "You turn a request for pictures into search terms for three image sites. danbooru: exactly one or two danbooru tags separated by a space (underscores inside a tag, e.g. 'hatsune_miku smile' or 'sleeping night'); "
      + "safebooru: up to three danbooru-style tags; wallhaven: a short English keyword phrase. Give 3 to 6 queries, varied, most promising first; prefer danbooru for animated "
      + "GIFs and clips (tags like animated_gif, animated). Never ask for nudity, sexual content or anyone who looks underage. `note`: one short sentence in Vietnamese saying what you searched for.",
    messages: [{ role: "user", content: `Theme: ${THEMES[theme]}\nPlace: ${where}\nKinds wanted: ${kinds.join(", ")}\nThe owner's words (may be Vietnamese, may be empty): ${String(prompt || "").slice(0, 400) || "(none)"}` }],
  });
  if (res.stop_reason === "refusal") throw new Error("refused");
  const text = (res.content || []).filter((b) => b.type === "text").map((b) => b.text).join("");
  const out = JSON.parse(text);
  return { queries: (out.queries || []).slice(0, 6), note: String(out.note || "").slice(0, 300) };
}
function fallback(theme, slot, prompt) {
  const words = String(prompt || "").trim();
  const base = { full: ["1girl swimsuit", "1girl dress"], calm: ["scenery sky", "1girl sleeping"], funny: ["chibi", "comic reaction"] }[theme];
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

exports.mediaSearch = onCall({ memory: "512MiB", timeoutSeconds: 90 }, async (req) => {
  const uid = await ownerOnly(req);
  const { theme, slot } = req.data || {};
  if (!THEMES[theme] || !SLOTS[slot]) throw new HttpsError("invalid-argument", "Yêu cầu không hợp lệ.");
  const prompt = String(req.data?.prompt || "").slice(0, 400), page = Math.max(1, Math.min(20, parseInt(req.data?.page, 10) || 1));
  const kinds = SLOTS[slot][1], want = MODELS[req.data?.model];
  let p = null, by = "";
  // the search terms may come already written by a machine's own AI (Claude Code / Codex on its subscription: main.py /api/media/plan)
  const given = Array.isArray(req.data?.queries) ? req.data.queries.filter((x) => x && ["danbooru", "safebooru", "wallhaven"].includes(x.site) && typeof x.terms === "string").slice(0, 6).map((x) => ({ site: x.site, terms: x.terms.slice(0, 100) })) : [];
  if (given.length) { p = { queries: given, note: String(req.data?.note || "").slice(0, 300) }; by = String(req.data?.by || "máy").slice(0, 80); }
  else if (want) {
    const key = await secret(uid, "anthropic_api_key").catch(() => "");
    if (key) { try { p = await plan(key, want, theme, slot, prompt); by = want; } catch (err) { console.warn("mediaSearch plan", err?.message); by = "keywords (AI lỗi)"; } }
    else by = "keywords (chưa có Claude API key)";
  }
  if (!p || !p.queries.length) p = fallback(theme, slot, prompt);
  const runs = await Promise.allSettled(p.queries.map((x) => x.site === "danbooru" ? danbooru(x.terms, theme, kinds, page) : x.site === "safebooru" ? safebooru(x.terms, kinds, page) : wallhaven(x.terms, page)));
  const seen = new Set(), items = [];
  let dropped = 0;
  for (const r of runs) for (const it of r.status === "fulfilled" ? r.value : []) {
    if (!it.src || !it.preview || !kinds.includes(it.kind) || seen.has(it.src)) continue;
    if (it.kind === "clip" ? it.bytes > 30 * 1048576 : it.bytes > 12 * 1048576) continue;
    if (!good(it)) { dropped++; continue; }
    seen.add(it.src); items.push(it);
  }
  const failed = runs.map((r, i) => (r.status === "rejected" ? `${p.queries[i].site}: ${String(r.reason?.message || r.reason).slice(0, 80)}` : "")).filter(Boolean);
  items.sort((a, b) => (b.score || 0) - (a.score || 0) || (+b.w * +b.h) - (+a.w * +a.h));   // best first
  return { items: await forBrowser(items.slice(0, 160)), queries: p.queries, note: p.note, by: by || "keywords", failed, dropped };
});

exports._find = { danbooru, safebooru, wallhaven, fallback, plan, good };
