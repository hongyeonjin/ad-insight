// Live brand search for the Beauty Ad Insight board (Cloudflare Worker, free plan).
// Keys live only here, as Worker secrets: IG_TOKEN, IG_USER_ID, YOUTUBE_API_KEY.
// GET ?q=<brand or instagram handle>[&ig=<verified handle from the board's suggestions>]  ->  { q, instagram: {...} | null, youtube: [...] }
// Results are cached for 6 hours per query so repeated searches cost no API quota.

const ALLOWED = ["https://hongyeonjin.github.io"];
const GRAPH = "https://graph.facebook.com/v21.0/";
const MEDIA = "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count,view_count";
const KNOWN = { // brand name -> official handle (same as collect.py, verified ones first)
  "롬앤": "romandyou", "romand": "romandyou", "클리오": "clio_official", "clio": "clio_official",
  "달바": "dalba_global", "dalba": "dalba_global", "아누아": "anua_kr", "anua": "anua_kr",
  "토리든": "torriden_official", "torriden": "torriden_official", "닥터지": "dr.g_official", "drg": "dr.g_official",
};

export default {
  async fetch(req, env, ctx) {
    const origin = req.headers.get("Origin") || "";
    const cors = {
      "Access-Control-Allow-Origin": ALLOWED.includes(origin) ? origin : ALLOWED[0],
      "Access-Control-Allow-Methods": "GET", "Vary": "Origin",
    };
    if (req.method === "OPTIONS") return new Response(null, { headers: cors });
    const url = new URL(req.url);
    const q = (url.searchParams.get("q") || "").trim().slice(0, 40);
    const ig = (url.searchParams.get("ig") || "").trim().toLowerCase();
    const igHandle = /^[a-z0-9._]{1,30}$/.test(ig) ? ig : "";
    if (!q) return json({ error: "q is required" }, 400, cors);
    if (origin && !ALLOWED.includes(origin)) return json({ error: "origin not allowed" }, 403, cors);

    const cacheKey = new Request("https://cache.local/v2?q=" + encodeURIComponent(q.toLowerCase()) + "&ig=" + igHandle);
    const cache = caches.default;
    const hit = await cache.match(cacheKey);
    if (hit) return new Response(hit.body, { headers: { ...Object.fromEntries(hit.headers), ...cors } });

    const [instagram, youtube] = await Promise.all([
      igSearch(q, env, igHandle).catch(e => ({ error: String(e.message || e) })),
      ytSearch(q, env).catch(e => ({ error: String(e.message || e) })),
    ]);
    const body = { q, at: new Date().toISOString(), instagram, youtube };
    const failed = (instagram && instagram.error) || (youtube && youtube.error);
    const res = json(body, 200, { ...cors, "Cache-Control": failed ? "no-store" : "public, max-age=21600" });
    if (!failed) ctx.waitUntil(cache.put(cacheKey, res.clone()));  // don't keep errors (e.g. YouTube quota) for 6h
    return res;
  },
};

function json(obj, status, headers) {
  return new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...headers } });
}

// Instagram: Business Discovery needs an exact handle, so try the known handle, then common patterns.
function handles(q) {
  const k = q.toLowerCase().replace(/[\s'&:.-]/g, "");
  const base = q.replace(/^@/, "").toLowerCase().replace(/\s+/g, "");
  const list = [KNOWN[q] || KNOWN[k], base];
  if (/^[a-z0-9._]+$/.test(base)) list.push(base + "_official", base + ".official", base + "_kr", base + "_korea", base + "_global", base + "official");
  return [...new Set(list.filter(h => h && /^[a-z0-9._]+$/.test(h)))].slice(0, 6);
}

async function igSearch(q, env, first = "") {
  if (!env.IG_TOKEN || !env.IG_USER_ID) return null;
  const since = Date.now() - 30 * 864e5;
  for (const h of [...new Set([first, ...handles(q)].filter(Boolean))].slice(0, 6)) {
    const fields = `business_discovery.username(${h}){username,name,profile_picture_url,followers_count,media_count,media.limit(30){${MEDIA}}}`;
    const r = await fetch(GRAPH + env.IG_USER_ID + "?" + new URLSearchParams({ fields, access_token: env.IG_TOKEN }));
    if (!r.ok) continue;
    const acc = (await r.json()).business_discovery;
    if (!acc) continue;
    const f = acc.followers_count || 0;
    const posts = (acc.media?.data || []).filter(m => Date.parse(m.timestamp) >= since).map(m => ({
      caption: (m.caption || "").slice(0, 160), link: m.permalink, published: (m.timestamp || "").slice(0, 10),
      kind: m.media_product_type === "REELS" ? "릴스" : "게시물",
      image: m.thumbnail_url || (m.media_type !== "VIDEO" ? m.media_url : null),
      likes: m.like_count ?? null, comments: m.comments_count || 0, views: m.view_count ?? null,
      eng_rate: f ? +(((m.like_count || 0) + (m.comments_count || 0)) / f * 100).toFixed(3) : null,
    })).sort((a, b) => (b.likes || 0) - (a.likes || 0));
    return { username: acc.username, name: acc.name, picture: acc.profile_picture_url, followers: f, posts };
  }
  return { notFound: true, tried: handles(q) };
}

// YouTube: most viewed videos about "<q> 광고" in the last 30 days (101 quota units per new query).
async function ytSearch(q, env) {
  if (!env.YOUTUBE_API_KEY) return null;
  const after = new Date(Date.now() - 30 * 864e5).toISOString();
  const s = await fetch("https://www.googleapis.com/youtube/v3/search?" + new URLSearchParams({
    part: "snippet", type: "video", q: q + " 광고", order: "viewCount", publishedAfter: after,
    regionCode: "KR", relevanceLanguage: "ko", maxResults: "12", key: env.YOUTUBE_API_KEY,
  }));
  if (!s.ok) throw new Error("youtube search " + s.status);
  const ids = (await s.json()).items.map(i => i.id.videoId).filter(Boolean);
  if (!ids.length) return [];
  const v = await fetch("https://www.googleapis.com/youtube/v3/videos?" + new URLSearchParams({
    part: "snippet,statistics", id: ids.join(","), key: env.YOUTUBE_API_KEY,
  }));
  if (!v.ok) throw new Error("youtube videos " + v.status);
  return (await v.json()).items.map(it => ({
    id: it.id, title: it.snippet.title, channel: it.snippet.channelTitle, published: it.snippet.publishedAt.slice(0, 10),
    views: +(it.statistics.viewCount || 0), likes: it.statistics.likeCount ? +it.statistics.likeCount : null,
  })).sort((a, b) => b.views - a.views);
}
