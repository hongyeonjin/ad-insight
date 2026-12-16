"""Weekly beauty ad collector.

Collects popular Korean beauty ads from YouTube (Data API v3) and keyword
search trends from the Naver Cloud API HUB (optional), then writes data/latest.json for the board.
Uses only the Python standard library. Keys come from environment variables:
YOUTUBE_API_KEY, NAVER_CLIENT_ID, NAVER_CLIENT_SECRET, IG_TOKEN, IG_USER_ID.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
TODAY = NOW.strftime("%Y-%m-%d")
DATA = Path(__file__).parent / "data"
HISTORY = DATA / "history"

QUERIES = [
    "스킨케어 광고", "화장품 광고", "세럼 광고", "선크림 광고",
    "쿠션 광고", "립 광고", "올리브영 광고",
]

KEYWORDS = [
    "PDRN", "엑소좀", "선세럼", "레티놀", "세라마이드",
    "글로우 쿠션", "립글로스", "톤업크림", "콜라겐", "올리브영 세일",
]

# Style rules: a video gets every tag whose words appear in its title or description.
STYLE_RULES = {
    "스타 모델": ["×", " x ", " X ", "와 함께", "앰버서더", "모델 ", "의 PICK", "추천하는"],
    "제약·더마": ["약국", "제약", "더마", "의약품", "피부과", "임상", "derma"],
    "성분·기술": ["PDRN", "세라마이드", "레티놀", "펩타이드", "콜라겐", "엑소좀",
               "나이아신", "시카", "히알루론", "비타민", "테크놀로지", "특허"],
    "제형·무드": ["광채", "물광", "윤광", "꿀광", "엔젤링", "글로우", "제형", "텍스처", "발색", "촉촉", "물광", "윤기"],
    "혜택·세일": ["세일", "할인", "특가", "증정", "1+1", "기획", "혜택"],
}
# Product group: what kind of product the ad sells.
PRODUCT_RULES = {
    "선케어": ["선크림", "선세럼", "선스틱", "선쿠션", "자외선", "SPF"],
    "베이스": ["쿠션", "파운데이션", "파데", "프라이머", "컨실러", "톤업"],
    "립·색조": ["립", "틴트", "블러셔", "아이섀도", "섀도우", "마스카라", "글로스", "아이라이너"],
    "바디·헤어": ["바디", "헤어", "샴푸", "트리트먼트", "향수", "핸드크림"],
    "스킨케어": ["세럼", "앰플", "토너", "크림", "에센스", "패드", "마스크팩", "클렌징", "로션", "스킨케어"],
}
NOT_AD = ["광고❌", "광고 ❌", "광고없", "광고 X", "광고X", "광고 x", "내돈내산", "광고아님", "노광고", "NO광고", "No 광고"]
AD_MAX_SECONDS = 75
# Beauty check. One loose word (e.g. "피부", "크림") used to be enough, so food and travel
# videos slipped in. Now a video must clearly be about cosmetics and must not be about food/travel.
BEAUTY_STRONG = ["화장품", "메이크업", "세럼", "선크림", "선세럼", "선스틱", "쿠션", "앰플", "토너", "클렌징", "클렌저",
                 "마스크팩", "블러셔", "파운데이션", "파데", "에센스", "스킨케어", "뷰티", "립스틱", "틴트", "립밤",
                 "올리브영", "올영", "코스메틱", "아이섀도", "마스카라", "컨실러", "프라이머", "수분크림", "로션",
                 "cosmetic", "skincare", "makeup", "beauty", "serum", "cushion"]
BEAUTY_WEAK = ["피부", "크림", "립", "스킨", "보습", "모공", "각질", "광채", "물광", "향수"]
NOT_BEAUTY = ["먹방", "맥주", "안주", "과자", "음식", "맛집", "요리", "레시피", "기내식", "비행기", "여행", "디저트",
              "라면", "치킨", "소주", "와인", "술안주", "편의점", "mukbang", "food", "asmr 먹", "카페투어", "빵"]


def is_beauty(title, desc, channel):
    t, d, c = title.lower(), desc.lower(), channel.lower()
    if any(w in t or w in c for w in NOT_BEAUTY):
        return False
    strong_t = sum(w in t for w in BEAUTY_STRONG)
    strong_all = sum(w in t or w in d for w in BEAUTY_STRONG)
    weak_t = sum(w in t for w in BEAUTY_WEAK)
    return strong_t >= 1 or strong_all >= 2 or (strong_all >= 1 and weak_t >= 1)
# Words counted inside ad titles/descriptions (free keyword signal, no Naver needed).
AD_WORDS = ["PDRN", "엑소좀", "레티놀", "세라마이드", "콜라겐", "펩타이드", "나이아신", "시카", "히알루론",
            "비타민", "어성초", "병풀", "선세럼", "톤업", "물광", "글로우", "진정", "미백", "주름", "모공",
            "수분", "탄력", "쿨링", "올리브영", "1+1"]
HANGUL = re.compile(r"[\uac00-\ud7a3]")


def get_json(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def seconds(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def tags_for(text):
    return [name for name, words in STYLE_RULES.items() if any(w in text for w in words)]


# ---------------- YouTube ----------------
def yt_search(key, query, after):
    params = {
        "part": "snippet", "type": "video", "q": query, "order": "viewCount",
        "regionCode": "KR", "relevanceLanguage": "ko", "maxResults": 25,
        "publishedAfter": after.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "key": key,
    }
    res = get_json("https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode(params))
    return [it["id"]["videoId"] for it in res.get("items", []) if it.get("id", {}).get("videoId")]


def yt_videos(key, ids):
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        params = {"part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50]), "key": key}
        res = get_json("https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode(params))
        for v in res.get("items", []):
            sn, st = v["snippet"], v.get("statistics", {})
            text = sn.get("title", "") + "\n" + sn.get("description", "")
            dur = seconds(v.get("contentDetails", {}).get("duration"))
            # Korean-market only: keep videos whose title or channel has Hangul.
            if not HANGUL.search(sn.get("title", "") + sn.get("channelTitle", "")):
                continue
            if not is_beauty(sn.get("title", ""), sn.get("description", ""), sn.get("channelTitle", "")):
                continue
            is_ad = dur <= AD_MAX_SECONDS and not any(w in text for w in NOT_AD)
            out[v["id"]] = {
                "id": v["id"],
                "title": sn.get("title", ""),
                "channel": sn.get("channelTitle", ""),
                "channel_id": sn.get("channelId", ""),
                "published": sn.get("publishedAt", "")[:10],
                "seconds": dur,
                "views": int(st.get("viewCount", 0)),
                "likes": int(st["likeCount"]) if "likeCount" in st else None,
                "type": "ad" if is_ad else "creator",
                "tags": tags_for(text),
                "product": [n for n, ws in PRODUCT_RULES.items() if any(w.lower() in text.lower() for w in ws)][:2],
                "words": [w for w in AD_WORDS if w.lower() in text.lower()],
            }
    return out


def load_previous():
    if not HISTORY.exists():
        return None
    files = sorted(p for p in HISTORY.glob("*.json") if p.stem < TODAY)
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))


def collect_youtube(key, previous):
    week_ago = NOW - timedelta(days=7)
    quarter_ago = NOW - timedelta(days=90)
    ids = []
    for q in QUERIES:
        ids += yt_search(key, q, week_ago)
        ids += yt_search(key, q, quarter_ago)
    # Keep tracking last week's videos so growth can be measured.
    if previous:
        ids += list(previous.get("videos", {}).keys())[:150]
    videos = yt_videos(key, ids)

    prev_videos = (previous or {}).get("videos", {})
    for vid, v in videos.items():
        p = prev_videos.get(vid)
        v["views_gain"] = v["views"] - p["views"] if p else None
        if p and v["likes"] is not None and p.get("likes") is not None:
            v["likes_gain"] = v["likes"] - p["likes"]
        else:
            v["likes_gain"] = None
        v["like_rate"] = round(v["likes"] / v["views"] * 100, 4) if v["likes"] is not None and v["views"] else None
        v["new_this_week"] = v["published"] >= week_ago.strftime("%Y-%m-%d")
    return videos


def ad_keywords(videos, previous):
    """How many of this week's ads mention each word, versus the last snapshot."""
    def count(vs):
        c = {}
        for v in vs:
            if v.get("type") != "ad":
                continue
            for w in v.get("words", []):
                c.setdefault(w, {"count": 0, "views": 0})
                c[w]["count"] += 1
                c[w]["views"] += v.get("views", 0)
        return c
    now = count(videos.values())
    prev_videos = (previous or {}).get("videos", {})
    has_prev = any("words" in v for v in prev_videos.values())
    before = count(prev_videos.values()) if has_prev else {}
    rows = [{"keyword": w, "count": c["count"], "views": c["views"],
             "prev": before.get(w, {}).get("count", 0) if has_prev else None}
            for w, c in now.items()]
    rows.sort(key=lambda r: (-r["count"], -r["views"]))
    return rows


# ---------------- Brand watch (competitor creative library) ----------------
BRANDS = ["메디큐브", "달바", "토리든", "아누아", "라운드랩", "닥터지", "에스트라", "클리오", "롬앤", "마녀공장"]
BRAND_EN = {"메디큐브": "medicube", "달바": "d'Alba", "토리든": "Torriden", "아누아": "ANUA", "라운드랩": "ROUND LAB",
            "닥터지": "Dr.G", "에스트라": "AESTURA", "클리오": "CLIO", "롬앤": "rom&nd", "마녀공장": "ma:nyo"}


def is_brand_channel(b, channel):
    c = channel.lower().replace(" ", "")
    return b in channel or BRAND_EN.get(b, b).lower().replace(" ", "") in c


def collect_brands(key):
    month_ago = NOW - timedelta(days=30)
    out = []
    for b in BRANDS:
        ids = yt_search(key, f"{b} 광고", month_ago)
        vids = yt_videos(key, ids)
        # Keep real ads only: short ads that mention the brand, or anything from the brand's own channel.
        mine = [v for v in vids.values()
                if (v["type"] == "ad" and b in v["title"]) or is_brand_channel(b, v["channel"])]
        for v in mine:
            v["like_rate"] = round(v["likes"] / v["views"] * 100, 4) if v["likes"] is not None and v["views"] else None
        mine.sort(key=lambda v: -v["views"])
        # Official channel = the channel named after the brand (used for its logo).
        official = next((v["channel_id"] for v in vids.values() if is_brand_channel(b, v["channel"]) and v.get("channel_id")), None)
        if not official:
            q = urllib.parse.urlencode({"part": "snippet", "type": "channel", "q": BRAND_EN.get(b, b), "maxResults": 5, "key": key})
            for it in get_json("https://www.googleapis.com/youtube/v3/search?" + q).get("items", []):
                if is_brand_channel(b, it["snippet"].get("channelTitle", "")):
                    official = it["id"]["channelId"]
                    break
        out.append({"brand": b, "count": len(mine), "views": sum(v["views"] for v in mine),
                    "channel_id": official, "videos": mine[:8]})
    ids = [b["channel_id"] for b in out if b["channel_id"]]
    if ids:
        q = urllib.parse.urlencode({"part": "snippet", "id": ",".join(ids), "key": key})
        logos = {c["id"]: c["snippet"]["thumbnails"].get("medium", c["snippet"]["thumbnails"].get("default", {})).get("url")
                 for c in get_json("https://www.googleapis.com/youtube/v3/channels?" + q).get("items", [])}
        for b in out:
            b["logo"] = logos.get(b["channel_id"])
    return out


# ---------------- Instagram (Graph API hashtag search, free) ----------------
# Instagram allows 30 different hashtags per 7 days, so keep this list short.
IG_HASHTAGS = ["스킨케어추천", "화장품추천", "선크림추천", "쿠션추천", "올리브영추천", "립추천"]
GRAPH = "https://graph.facebook.com/v21.0/"


def collect_instagram(token, ig_user):
    posts = {}
    for tag in IG_HASHTAGS:
        q = urllib.parse.urlencode({"user_id": ig_user, "q": tag, "access_token": token})
        found = get_json(GRAPH + "ig_hashtag_search?" + q).get("data", [])
        if not found:
            continue
        q = urllib.parse.urlencode({
            "user_id": ig_user, "limit": 50, "access_token": token,
            "fields": "id,caption,media_type,media_url,permalink,timestamp,like_count,comments_count",
        })
        for m in get_json(GRAPH + found[0]["id"] + "/top_media?" + q).get("data", []):
            cap = m.get("caption", "")
            if not HANGUL.search(cap):
                continue
            p = posts.setdefault(m["id"], {
                "id": m["id"], "caption": cap[:200], "type": m.get("media_type"),
                "image": m.get("media_url") if m.get("media_type") != "VIDEO" else None,
                "link": m.get("permalink"), "published": m.get("timestamp", "")[:10],
                "likes": m.get("like_count"), "comments": m.get("comments_count", 0),
                "hashtags": [], "tags": tags_for(cap),
            })
            p["hashtags"].append(tag)
    return sorted(posts.values(), key=lambda p: -((p["likes"] or 0) + (p["comments"] or 0) * 3))


# ---------------- Instagram brand accounts (Graph API Business Discovery, free) ----------------
# Brand -> candidate official handles, tried in order; the first business account found is used.
# The board shows the handle that matched, so a wrong one is easy to spot and fix here.
IG_ACCOUNTS = {
    "메디큐브": ["medicube_korea", "medicube_official_kr", "medicube_officialkorea", "medicube_global"],
    "달바": ["dalba_kr", "dalba.official", "dalba_official", "dalba_global"],
    "토리든": ["torriden_official", "torriden_global"],
    "아누아": ["anua_kr", "anua.global", "anua_official"],
    "라운드랩": ["roundlab.global", "roundlab_official", "roundlab.official"],
    "닥터지": ["drg_official", "dr.g_official", "drg_global"],
    "에스트라": ["aestura.official", "aestura", "aestura_korea", "aestura_global"],
    "클리오": ["clio_official", "clio_global_official"],
    "롬앤": ["romandyou", "romand_official"],
    "마녀공장": ["manyo_global", "manyo_official", "manyofactory_official", "manyo.official", "manyo_korea"],
}
IG_MEDIA_FIELDS = "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count,view_count"


HASHTAG = re.compile(r"#([0-9A-Za-z_\uac00-\ud7a3]+)")
# Hashtags that say nothing about the product or message.
HASHTAG_SKIP = {"광고", "협찬", "이벤트", "event", "giveaway", "shorts", "reels", "릴스", "인스타그램", "instagram"}


def hashtags(caption):
    out = []
    for t in HASHTAG.findall(caption):
        t = t.lower()
        if t not in HASHTAG_SKIP and t not in out and len(t) > 1:
            out.append(t)
    return out


def ig_discover(token, ig_user, handle):
    fields = (f"business_discovery.username({handle})"
              f"{{username,name,profile_picture_url,followers_count,media_count,media.limit(30){{{IG_MEDIA_FIELDS}}}}}")
    q = urllib.parse.urlencode({"fields": fields, "access_token": token})
    return get_json(GRAPH + ig_user + "?" + q).get("business_discovery")


def collect_ig_brands(token, ig_user):
    """Last 30 days of posts and reels from each brand's official account (views only where Instagram returns view_count)."""
    since = (NOW - timedelta(days=30)).strftime("%Y-%m-%d")
    out = []
    for brand, handles in IG_ACCOUNTS.items():
        acc = None
        for h in handles:
            try:
                acc = ig_discover(token, ig_user, h)
            except urllib.error.HTTPError as e:
                try:
                    msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
                except Exception:
                    msg = ""
                print(f"Instagram @{h}: {e.code} {msg}")
            except Exception as e:
                print(f"Instagram @{h}: {e}")
            if acc and (acc.get("followers_count") or 0) < 5000:  # tiny look-alike account, not the brand
                print(f"Instagram @{h}: skipped, only {acc.get('followers_count')} followers")
                acc = None
            if acc:
                break
        if not acc:
            continue
        followers = acc.get("followers_count") or 0
        posts = []
        for m in acc.get("media", {}).get("data", []):
            day = m.get("timestamp", "")[:10]
            if day < since:
                continue
            likes, comments = m.get("like_count"), m.get("comments_count", 0)
            reel = m.get("media_product_type") == "REELS"
            fmt = "릴스" if reel else {"CAROUSEL_ALBUM": "캐러셀", "IMAGE": "이미지", "VIDEO": "동영상"}.get(m.get("media_type"), "게시물")
            posts.append({
                "id": m["id"], "brand": brand, "username": acc.get("username"),
                "caption": (m.get("caption") or "")[:200], "kind": "릴스" if reel else "게시물",
                "image": m.get("thumbnail_url") or (m.get("media_url") if m.get("media_type") != "VIDEO" else None),
                "link": m.get("permalink"), "published": day, "likes": likes, "comments": comments, "views": m.get("view_count"),
                "eng_rate": round(((likes or 0) + comments) / followers * 100, 3) if followers else None,
                "tags": tags_for(m.get("caption") or ""),
                "format": fmt, "hashtags": hashtags(m.get("caption") or ""),
                "words": [w for w in AD_WORDS if w.lower() in (m.get("caption") or "").lower()],
            })
        out.append({
            "brand": brand, "username": acc.get("username"), "name": acc.get("name"),
            "picture": acc.get("profile_picture_url"), "followers": followers,
            "posts_30d": len(posts),
            "avg_likes": round(sum(p["likes"] or 0 for p in posts) / len(posts)) if posts else 0,
            "avg_comments": round(sum(p["comments"] for p in posts) / len(posts)) if posts else 0,
            "avg_eng": round(sum(p["eng_rate"] or 0 for p in posts) / len(posts), 3) if posts else None,
            "posts": posts,
        })
    return out


# ---------------- Naver blog mentions (NAVER Cloud API HUB, same keys as search trend) ----------------
def naver_blog_mentions(cid, secret, previous):
    """Blog posts written in the last 7 days that mention each keyword."""
    since = (NOW - timedelta(days=7)).strftime("%Y%m%d")
    headers = {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": secret}
    prev = {r["keyword"]: r["week"] for r in (previous or {}).get("blog", [])}
    rows = []
    for k in KEYWORDS:
        week, total, capped, oldest = 0, 0, True, None
        for start in range(1, 1000, 100):
            q = urllib.parse.urlencode({"query": k, "display": 100, "start": start, "sort": "date"})
            res = get_json("https://naverapihub.apigw.ntruss.com/search/v1/blog?" + q, headers=headers)
            total = res.get("total", 0)
            items = res.get("items", [])
            fresh = [it for it in items if it.get("postdate", "") >= since]
            week += len(fresh)
            if fresh:
                oldest = min(it["postdate"] for it in fresh)
            if len(fresh) < len(items) or len(items) < 100:
                capped = False
                break
        if capped and oldest:
            # Search only returns 1,000 posts. If all are from this week, estimate the
            # weekly count from how many days those 1,000 posts cover.
            days = (NOW.date() - datetime.strptime(oldest, "%Y%m%d").date()).days + 1
            week = round(week / days * 7)
        rows.append({"keyword": k, "week": week, "estimated": capped, "total": total, "prev": prev.get(k)})
    rows.sort(key=lambda r: -r["week"])
    return rows


# ---------------- Naver search trend (NAVER Cloud API HUB) ----------------
NAVER_URL = "https://naverapihub.apigw.ntruss.com/search-trend/v1/search"
def collect_naver(cid, secret):
    end = NOW.date()
    start = end - timedelta(weeks=12)
    series = {}
    # DataLab takes up to 5 keyword groups per request; values are relative within a request.
    for i in range(0, len(KEYWORDS), 5):
        body = {
            "startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "week",
            "keywordGroups": [{"groupName": k, "keywords": [k]} for k in KEYWORDS[i:i + 5]],
        }
        res = get_json(
            NAVER_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": secret,
                     "Content-Type": "application/json"},
        )
        for r in res.get("results", []):
            series[r["title"]] = [{"week": d["period"], "value": d["ratio"]} for d in r["data"]]
    trends = []
    for k, pts in series.items():
        # The current week is partial, so compare the last two full weeks.
        full = pts[:-1] if len(pts) > 2 else pts
        change = None
        if len(full) >= 2 and full[-2]["value"]:
            change = round((full[-1]["value"] - full[-2]["value"]) / full[-2]["value"] * 100, 1)
        trends.append({"keyword": k, "points": full, "change": change})
    trends.sort(key=lambda t: (t["change"] is None, -(t["change"] or 0)))
    return trends


# ---------------- Brand search trend (same Naver API, brands on one shared scale) ----------------
def naver_series(cid, secret, words, weeks=12):
    """Weekly Naver search trend for any words. Up to 5 per request, so every request after the first
    repeats words[0] as an anchor and is rescaled to it: all words end up on one comparable scale."""
    end = NOW.date()
    start = end - timedelta(weeks=weeks)
    headers = {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": secret, "Content-Type": "application/json"}
    anchor, rest = words[0], words[1:]
    out, anchor_pts = {}, None
    chunks = [rest[i:i + 4] for i in range(0, len(rest), 4)] or [[]]
    for chunk in chunks:
        group = [anchor] + chunk
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "week",
                "keywordGroups": [{"groupName": k, "keywords": [k]} for k in group]}
        res = get_json(NAVER_URL, data=json.dumps(body).encode("utf-8"), headers=headers)
        got = {r["title"]: [d["ratio"] for d in r["data"]] for r in res.get("results", [])}
        weeks_ = [d["period"] for d in (res.get("results") or [{"data": []}])[0]["data"]]
        a = got.get(anchor) or []
        scale = 1.0
        if anchor_pts is None:
            anchor_pts = a
        elif sum(a):
            scale = sum(anchor_pts) / sum(a)
        for k, vals in got.items():
            if k == anchor and anchor in out:
                continue
            out[k] = [{"week": w, "value": round(v * scale, 3)} for w, v in zip(weeks_, vals)]
    rows = {}
    for k, pts in out.items():
        full = pts[:-1] if len(pts) > 2 else pts  # current week is partial
        change = None
        if len(full) >= 2 and full[-2]["value"]:
            change = round((full[-1]["value"] - full[-2]["value"]) / full[-2]["value"] * 100, 1)
        rows[k] = {"points": full, "change": change}
    return rows


# ---------------- Brand ad archive (90 days, built up week by week, no extra quota) ----------------
ARCHIVE = DATA / "brand_archive.json"


def update_archive(brands):
    try:
        arc = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    except Exception:
        arc = {}
    cutoff = (NOW - timedelta(days=90)).strftime("%Y-%m-%d")
    for b in brands:
        keep = {v["id"]: v for v in arc.get(b["brand"], [])}
        for v in b.get("videos", []):
            keep[v["id"]] = {k: v.get(k) for k in ("id", "title", "channel", "published", "seconds", "views", "likes",
                                                   "like_rate", "type", "tags", "product", "words")}
        arc[b["brand"]] = sorted((v for v in keep.values() if v["published"] >= cutoff), key=lambda v: -v["views"])
    ARCHIVE.write_text(json.dumps(arc, ensure_ascii=False), encoding="utf-8")
    return arc


# ---------------- Ad words vs search words ----------------
def word_watch(videos, ig_brands, prev_latest, word_trends):
    """Words brands push (YouTube ad copy + Instagram captions in the last 7 days) next to Naver search."""
    week_ago = (NOW - timedelta(days=7)).strftime("%Y-%m-%d")
    yt = {}
    for v in videos.values():
        if v.get("type") == "ad":
            for w in v.get("words", []):
                yt[w] = yt.get(w, 0) + 1
    ig, tags = {}, {}
    alnum = lambda x: re.sub(r"[^0-9a-z\uac00-\ud7a3]", "", x.lower())
    brand_names = {alnum(b) for b in BRANDS} | {alnum(e) for e in BRAND_EN.values()}
    for a in ig_brands:
        for p in a.get("posts", []):
            if p.get("published", "") < week_ago:
                continue
            for w in p.get("words", []):
                ig[w] = ig.get(w, 0) + 1
            for t in p.get("hashtags", []):
                u = alnum(a["username"])
                if not any(alnum(t).startswith(n) for n in brand_names) and alnum(t) not in u and u not in alnum(t):
                    tags[t] = tags.get(t, 0) + 1
    prev = (prev_latest or {}).get("word_watch") or {}
    prev_words = {r["word"]: r for r in prev.get("words", [])}
    prev_tags = {r["tag"]: r["count"] for r in prev.get("hashtags", [])}
    has_prev = bool(prev_words)
    words = []
    for w in set(yt) | set(ig):
        p = prev_words.get(w)
        t = word_trends.get(w) or {}
        words.append({"word": w, "yt": yt.get(w, 0), "ig": ig.get(w, 0),
                      "yt_prev": p["yt"] if p else (0 if has_prev else None),
                      "ig_prev": p["ig"] if p else (0 if has_prev else None),
                      "new": has_prev and not p,
                      "search_change": t.get("change"), "search": [x["value"] for x in t.get("points", [])]})
    words.sort(key=lambda r: -(r["yt"] + r["ig"]))
    htags = [{"tag": t, "count": c, "prev": prev_tags.get(t, 0) if prev_tags else None, "new": bool(prev_tags) and t not in prev_tags}
             for t, c in sorted(tags.items(), key=lambda x: -x[1]) if c >= 2][:30]
    return {"words": words, "hashtags": htags}


# ---------------- Change alerts for watched brands ----------------
ALERT_VIEW_GAIN = 50000      # a brand ad gained this many views since the last run ...
ALERT_VIEW_RATIO = 0.3       # ... and at least 30% more than before
ALERT_ENG_RATIO = 0.3        # brand's average Instagram engagement rate up 30%+
ALERT_POST_X = 2.0           # a new Instagram post at 2x the brand's average engagement


def make_alerts(brands, ig_brands, prev_latest):
    if not prev_latest:
        return []
    alerts = []
    prev_vid = {v["id"]: v for b in prev_latest.get("brands", []) for v in b.get("videos", [])}
    try:
        seen = {v["id"] for vs in json.loads(ARCHIVE.read_text(encoding="utf-8")).values() for v in vs}
    except Exception:
        seen = set()
    seen |= set(prev_vid)
    have_prev_brands = bool(prev_latest.get("brands"))
    for b in brands:
        for v in b.get("videos", []):
            p = prev_vid.get(v["id"])
            if have_prev_brands and v["id"] not in seen:
                alerts.append({"brand": b["brand"], "kind": "new_ad", "platform": "YouTube",
                               "text": f"새 유튜브 광고: {v['title'][:60]}", "views": v["views"],
                               "link": f"https://www.youtube.com/watch?v={v['id']}"})
            elif p and p.get("views"):
                gain = v["views"] - p["views"]
                if gain >= ALERT_VIEW_GAIN and gain >= p["views"] * ALERT_VIEW_RATIO:
                    alerts.append({"brand": b["brand"], "kind": "views_jump", "platform": "YouTube",
                                   "text": f"조회수 급증 +{gain:,}회 ({round(gain / p['views'] * 100)}%): {v['title'][:50]}",
                                   "views": v["views"], "link": f"https://www.youtube.com/watch?v={v['id']}"})
    prev_ig = {a["brand"]: a for a in prev_latest.get("ig_brands", [])}
    for a in ig_brands:
        p = prev_ig.get(a["brand"])
        if not p:
            continue
        old_ids = {x["id"] for x in p.get("posts", [])}
        avg = a.get("avg_eng") or 0
        prev_avg = p.get("avg_eng")
        if prev_avg is None and p.get("posts"):
            prev_avg = sum(x.get("eng_rate") or 0 for x in p["posts"]) / len(p["posts"])
        if avg and prev_avg and len(a.get("posts", [])) >= 3 and avg >= prev_avg * (1 + ALERT_ENG_RATIO):
            alerts.append({"brand": a["brand"], "kind": "eng_jump", "platform": "Instagram",
                           "text": f"인스타 평균 참여율 {prev_avg:.2f}% → {avg:.2f}%", "link": f"https://www.instagram.com/{a['username']}/"})
        for x in a.get("posts", []):
            if x["id"] not in old_ids and avg and (x.get("eng_rate") or 0) >= avg * ALERT_POST_X and len(a["posts"]) >= 3:
                alerts.append({"brand": a["brand"], "kind": "post_hot", "platform": "Instagram",
                               "text": f"새 {x.get('format') or x['kind']} 반응 높음: 참여율 {x['eng_rate']}% (평균의 {x['eng_rate'] / avg:.1f}배)",
                               "link": x.get("link")})
    return alerts


def main():
    yt_key = os.environ.get("YOUTUBE_API_KEY")
    if not yt_key:
        sys.exit("YOUTUBE_API_KEY is not set")
    previous = load_previous()
    try:
        prev_latest = json.loads((DATA / "latest.json").read_text(encoding="utf-8"))
    except Exception:
        prev_latest = None
    videos = collect_youtube(yt_key, previous)

    trends = []
    if os.environ.get("NAVER_CLIENT_ID") and os.environ.get("NAVER_CLIENT_SECRET"):
        try:
            trends = collect_naver(os.environ["NAVER_CLIENT_ID"], os.environ["NAVER_CLIENT_SECRET"])
        except Exception as e:  # keep the YouTube half even if Naver fails
            print("Naver search trend failed:", e)

    blog = []
    if os.environ.get("NAVER_CLIENT_ID") and os.environ.get("NAVER_CLIENT_SECRET"):
        try:
            blog = naver_blog_mentions(os.environ["NAVER_CLIENT_ID"], os.environ["NAVER_CLIENT_SECRET"], previous)
        except Exception as e:
            print("Naver blog search failed:", e)

    brands = []
    try:
        brands = collect_brands(yt_key)
    except Exception as e:
        print("Brand watch failed:", e)

    instagram, ig_brands = [], []
    if os.environ.get("IG_TOKEN") and os.environ.get("IG_USER_ID"):
        try:
            ig_brands = collect_ig_brands(os.environ["IG_TOKEN"], os.environ["IG_USER_ID"])
        except Exception as e:
            print("Instagram brand accounts failed:", e)
        try:
            # Hashtag search needs Meta's "Instagram Public Content Access" approval; skipped quietly without it.
            instagram = collect_instagram(os.environ["IG_TOKEN"], os.environ["IG_USER_ID"])
        except Exception as e:
            print("Instagram hashtags failed:", e)

    if not ig_brands:  # token expired or API down: keep last good Instagram ranking instead of blanking the board
        try:
            ig_brands = json.loads((DATA / "latest.json").read_text(encoding="utf-8")).get("ig_brands") or []
            if ig_brands:
                print("Instagram: kept the previous ranking (" + str(len(ig_brands)) + " brands)")
        except Exception:
            pass

    naver_ok = os.environ.get("NAVER_CLIENT_ID") and os.environ.get("NAVER_CLIENT_SECRET")
    brand_trends, word_trends = {}, {t["keyword"]: t for t in trends}
    if naver_ok:
        try:
            brand_trends = naver_series(os.environ["NAVER_CLIENT_ID"], os.environ["NAVER_CLIENT_SECRET"], BRANDS)
        except Exception as e:
            print("Naver brand trend failed:", e)
        # Search trend for the words ads push most (skip ones the keyword list already covers).
        top = sorted({w for v in videos.values() if v.get("type") == "ad" for w in v.get("words", [])} |
                     {w for a in ig_brands for p in a.get("posts", []) for w in p.get("words", [])},
                     key=lambda w: -sum(w in v.get("words", []) for v in videos.values()))
        need = [w for w in top if w not in word_trends and w not in ("1+1",)][:12]
        if need:
            try:
                word_trends.update(naver_series(os.environ["NAVER_CLIENT_ID"], os.environ["NAVER_CLIENT_SECRET"], need))
            except Exception as e:
                print("Naver word trend failed:", e)

    alerts = make_alerts(brands, ig_brands, prev_latest)
    archive = update_archive(brands) if brands else {}
    if alerts:
        print(f"{len(alerts)} alerts")
        # The workflow turns this file into a GitHub issue, so the repo owner gets an email.
        KIND = {"new_ad": "새 광고", "views_jump": "조회수 급증", "eng_jump": "참여율 상승", "post_hot": "반응 높은 새 게시물"}
        lines = [f"이번 수집({NOW.strftime('%Y-%m-%d %H:%M')} KST)에서 지켜보는 브랜드에 변화가 {len(alerts)}건 있어요.", ""]
        for b in BRANDS:
            mine = [x for x in alerts if x["brand"] == b]
            if mine:
                lines.append(f"### {b}")
                lines += [f"- **{KIND[x['kind']]}** · {x['platform']} · {x['text']}" + (f" ([보기]({x['link']}))" if x.get("link") else "") for x in mine]
                lines.append("")
        lines.append("보드에서 보기: https://hongyeonjin.github.io/ad-insight/#alerts-sec")
        (Path(__file__).parent / "alerts_issue.md").write_text("\n".join(lines), encoding="utf-8")

    HISTORY.mkdir(parents=True, exist_ok=True)
    snapshot = {"date": TODAY, "videos": videos, "blog": blog}
    (HISTORY / f"{TODAY}.json").write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")

    latest = {
        "updated": NOW.strftime("%Y-%m-%d %H:%M KST"),
        "previous": previous["date"] if previous else None,
        "videos": sorted(videos.values(), key=lambda v: -v["views"]),
        "trends": trends,
        "ad_keywords": ad_keywords(videos, previous),
        "blog": blog,
        "instagram": instagram[:24],
        "ig_brands": ig_brands,
        "brands": brands,
        "brand_ads": archive,
        "brand_trends": brand_trends,
        "word_watch": word_watch(videos, ig_brands, prev_latest, word_trends),
        "alerts": alerts,
        "queries": QUERIES,
    }
    (DATA / "latest.json").write_text(json.dumps(latest, ensure_ascii=False, indent=1), encoding="utf-8")
    ads = sum(1 for v in videos.values() if v["type"] == "ad")
    print(f"Saved {len(videos)} videos ({ads} ads), {len(trends)} keywords")


if __name__ == "__main__":
    main()
