from flask import Flask, request, render_template_string
import os
import sqlite3
import re
import html
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import feedparser
import requests

# Set COMET_DB to a path on the host's persistent disk in production.  Leaving
# it unset preserves the existing local-file behaviour for development.
DB = Path(os.environ.get("COMET_DB", Path(__file__).with_name("comet.db")))
app = Flask(__name__)

PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{% if query %}{{ query }} — {% endif %}Comet</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#fff;color:#292929;font:15px Arial,Helvetica,sans-serif}
.home{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:28px 20px 12vh}
.brand{font:700 clamp(58px,11vw,88px) Georgia,"Times New Roman",serif;letter-spacing:-6px;color:#111;line-height:1;margin:0 0 34px}
.brand span,.small-brand span{color:#777}
.search-form{display:flex;width:min(590px,92vw);height:46px;border:1px solid #999;background:#fff}
.search-form:focus-within{border-color:#222;box-shadow:0 0 0 1px #222}
.search-form input{flex:1;min-width:0;border:0;outline:0;padding:0 15px;font-size:16px;color:#111;background:transparent}
button{border:0;border-left:1px solid #aaa;background:#eee;color:#222;padding:0 20px;font-size:13px;cursor:pointer}
button:hover{background:#ddd}
.footer{position:fixed;bottom:0;left:0;right:0;padding:13px 20px;border-top:1px solid #eee;color:#999;font-size:11px;display:flex;justify-content:space-between;background:#fff}
.news{width:min(590px,92vw);margin-top:36px}
.news h2{font:700 clamp(24px,4vw,34px) Georgia,"Times New Roman",serif;letter-spacing:-1.5px;color:#111;line-height:1.1;margin:0 0 16px}
.headlines{list-style:none;margin:0;padding:0}
.headlines li{margin:0 0 14px}
.headlines a{color:#222;font-size:15px;line-height:1.4;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:2px}
.headlines a:visited{color:#555}
.headlines a:hover{color:#000}
.headlines span{display:block;margin-top:3px;color:#999;font-size:11px;letter-spacing:.5px;text-transform:uppercase}
.results-header{border-bottom:1px solid #dedede;padding:17px max(22px,calc((100vw - 1050px)/2));display:flex;align-items:center;gap:28px}
.small-brand{color:#111;text-decoration:none;font:700 30px Georgia,serif;letter-spacing:-2px;white-space:nowrap}
.results-header .search-form{width:min(590px,70vw);height:40px}
.results-header input{font-size:15px}
.results{width:min(650px,calc(100% - 42px));margin:0 auto 80px;transform:translateX(-190px)}
.meta{color:#888;font-size:12px;margin:20px 0 22px}
.result{margin:0 0 25px}
.result-title{color:#222;font-size:18px;line-height:1.35;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:2px}
.result-title:visited{color:#555}
.result-title:hover{color:#000}
.result-url{color:#777;font-size:12px;margin:4px 0;overflow-wrap:anywhere}
.snippet{color:#555;font-size:14px;line-height:1.5}
.empty{color:#555;line-height:1.6;padding:8px 0}
@media(max-width:850px){.results{transform:none}.results-header{gap:15px;padding:14px 16px}.small-brand{font-size:25px}.results-header .search-form{width:auto;flex:1}.footer{position:static}}
@media(max-width:430px){.results-header{flex-wrap:wrap}.results-header .search-form{flex-basis:100%}.brand{letter-spacing:-4px}}
</style>
</head>
<body>
{% if not query %}
<main class="home">
<h1 class="brand">Comet<span>.</span></h1>
<form class="search-form" action="/search" method="get">
<input name="q" type="search" autofocus autocomplete="off" aria-label="Search Comet">
<button type="submit">Search</button>
</form>
{% if headlines %}
<section class="news">
<h2>Top headlines</h2>
<ul class="headlines">
{% for h in headlines %}
<li><a href="{{ h.url }}" target="_blank" rel="noopener noreferrer">{{ h.title }}</a><span>{{ h.source }}</span></li>
{% endfor %}
</ul>
</section>
{% endif %}
</main>
<footer class="footer"><span>COMET SEARCH</span><span>MONOCHROME BY DESIGN</span></footer>
{% else %}
<header class="results-header">
<a class="small-brand" href="/">Comet<span>.</span></a>
<form class="search-form" action="/search" method="get">
<input name="q" type="search" value="{{ query|e }}" aria-label="Search Comet">
<button type="submit">Search</button>
</form>
</header>
<main class="results">
<div class="meta">Results for <strong>{{ query }}</strong> · {{ local_count }} from Comet's index</div>
{% for item in results %}
<article class="result">
<a class="result-title" href="{{ item.url }}" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
<div class="result-url">{{ item.url }}</div>
<div class="snippet">{{ item.snippet }}</div>
</article>
{% endfor %}
{% if web_pending %}
<div id="web" data-q="{{ query }}">
<div class="empty" id="web-status">Looking across the wider web...</div>
<noscript>JavaScript is needed to load results from the wider web.</noscript>
</div>
{% endif %}
</main>
<script>
(function () {
  var box = document.getElementById("web");
  if (!box) return;
  var status = document.getElementById("web-status");
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  fetch("/api/web?q=" + encodeURIComponent(box.dataset.q))
    .then(function (r) {
      if (!r.ok) throw new Error("status " + r.status);
      return r.json();
    })
    .then(function (d) {
      var seen = new Set(Array.prototype.map.call(
        document.querySelectorAll(".result-title"), function (a) { return a.href; }));
      var items = d.results.filter(function (i) {
        try { return !seen.has(new URL(i.url).href); } catch (e) { return false; }
      });
      if (!items.length) { status.textContent = "No more results found. Try different words."; return; }
      status.remove();
      var meta = el("div", "meta", items.length + " from the wider web via ");
      d.credits.forEach(function (c, n) {
        if (n) meta.append(n === d.credits.length - 1 ? " and " : ", ");
        var a = el("a", "", c.name);
        a.href = c.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        meta.append(a);
        if (c.license) meta.append(" (" + c.license + ")");
      });
      box.append(meta);
      items.forEach(function (i) {
        var article = el("article", "result");
        var a = el("a", "result-title", i.title);
        a.href = i.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        article.append(a, el("div", "result-url", i.url + " · " + i.source), el("div", "snippet", i.snippet));
        box.append(article);
      });
    })
    .catch(function () {
      status.textContent = "Could not load results from the wider web right now. Try again in a minute.";
    });
})();
</script>
<footer class="footer"><span>COMET SEARCH</span><span>INDEPENDENT LOCAL INDEX</span></footer>
{% endif %}
</body>
</html>
"""

def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS pages (
        url TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL
    )""")
    return conn

def fts_search(conn, words):
    """Fast ranked search using the pages_fts index built by crawl_top.py."""
    for joiner in (" ", " OR "):  # every word first, then any word
        match = joiner.join(f'"{word}"' for word in words)
        rows = conn.execute(
            """SELECT p.title, p.url, snippet(pages_fts, 1, '', '', ' ... ', 40) AS snip
               FROM pages_fts JOIN pages p ON p.id = pages_fts.rowid
               WHERE pages_fts MATCH ?
               ORDER BY bm25(pages_fts, 5.0, 1.0)
               LIMIT 10""",
            (match,),
        ).fetchall()
        if rows:
            return [{"title": r["title"], "url": r["url"], "snippet": r["snip"]} for r in rows]
    return []

def search_index(query):
    words = [word.lower() for word in re.findall(r"[A-Za-z0-9]{2,}", query)][:8]
    if not words:
        return []
    conn = connect()
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='pages_fts'").fetchone():
        results = fts_search(conn, words)
        conn.close()
        return results
    # Older databases without the fast index: scan every page (fine for small indexes).
    rows = conn.execute("SELECT title,url,content FROM pages").fetchall()
    conn.close()
    ranked = []
    for row in rows:
        title = (row["title"] or "").lower()
        content = (row["content"] or "").lower()
        score = sum(title.count(word) * 5 + content.count(word) for word in words)
        if score:
            positions = [content.find(word) for word in words if word in content]
            start = max(0, min(positions or [0]) - 85)
            snippet = re.sub(r"\s+", " ", row["content"][start:start + 260]).strip()
            ranked.append((score, {
                "title": row["title"], "url": row["url"], "snippet": snippet
            }))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in ranked[:10]]

# Wider-web results. The search page appears instantly with Comet's own results;
# when the index has fewer than FALLBACK_BELOW results, the page's script asks
# /api/web, which queries these free sources in parallel. No keys are needed.
# Keep the attribution the page shows: Wikipedia and Stack Overflow content is
# CC BY-SA, and Marginalia's is CC BY-NC-SA (non-commercial use only).
# Set MARGINALIA_KEY to a personal key to avoid the shared public key's rate limit.
MARGINALIA_KEY = os.environ.get("MARGINALIA_KEY", "public")
BOT_UA = "CometSearch/1.0 (https://comet-qrmb.onrender.com)"  # Wikimedia and Open Library ask for a descriptive User-Agent
FALLBACK_BELOW = 5
WEB_TTL = 600  # seconds to cache a query's web results
_web_cache = {}
CREDITS = {
    "Wikipedia": ("https://www.wikipedia.org", "CC BY-SA 4.0"),
    "Marginalia": ("https://marginalia-search.com", "CC BY-NC-SA 4.0"),
    "Hacker News": ("https://news.ycombinator.com", ""),
    "Stack Overflow": ("https://stackoverflow.com", "CC BY-SA"),
    "Open Library": ("https://openlibrary.org", ""),
    "Internet Archive": ("https://archive.org", ""),
}

def _get_json(url, params, headers=None):
    try:
        r = requests.get(url, params=params, headers={"User-Agent": BOT_UA, **(headers or {})}, timeout=4)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def _http(url):
    return isinstance(url, str) and url.startswith(("http://", "https://"))

def _wikipedia(query, count=3):
    data = _get_json("https://en.wikipedia.org/w/api.php", {
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": count, "srprop": "snippet", "format": "json", "utf8": 1})
    out = []
    for item in ((data or {}).get("query") or {}).get("search", []):
        title = item.get("title") or ""
        if title:
            snippet = html.unescape(re.sub(r"<[^>]+>", "", item.get("snippet") or ""))
            out.append({"title": title, "snippet": snippet + "...", "source": "Wikipedia",
                        "url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))})
    return out

def _marginalia(query, count=6):
    data = _get_json("https://api2.marginalia-search.com/search",
                     {"query": query, "count": count}, {"API-Key": MARGINALIA_KEY})
    return [{"title": i.get("title") or i["url"], "url": i["url"],
             "snippet": i.get("description") or "", "source": "Marginalia"}
            for i in (data or {}).get("results", []) if _http(i.get("url"))]

def _hackernews(query, count=3):
    data = _get_json("https://hn.algolia.com/api/v1/search",
                     {"query": query, "tags": "story", "hitsPerPage": count})
    out = []
    for hit in (data or {}).get("hits", []):
        title, oid = hit.get("title"), hit.get("objectID")
        if title and oid:
            discussion = f"https://news.ycombinator.com/item?id={oid}"
            out.append({"title": title, "source": "Hacker News",
                        "url": hit["url"] if _http(hit.get("url")) else discussion,
                        "snippet": f"{hit.get('points') or 0} points, {hit.get('num_comments') or 0} comments on Hacker News"})
    return out

def _stackoverflow(query, count=3):
    data = _get_json("https://api.stackexchange.com/2.3/search/advanced", {
        "q": query, "site": "stackoverflow", "pagesize": count, "sort": "relevance", "order": "desc"})
    return [{"title": html.unescape(i.get("title") or ""), "url": i["link"], "source": "Stack Overflow",
             "snippet": f"{i.get('answer_count', 0)} answers, score {i.get('score', 0)}"}
            for i in (data or {}).get("items", []) if _http(i.get("link")) and i.get("title")]

def _openlibrary(query, count=3):
    data = _get_json("https://openlibrary.org/search.json", {
        "q": query, "limit": count, "fields": "key,title,author_name,first_publish_year"})
    out = []
    for d in (data or {}).get("docs", []):
        if d.get("key") and d.get("title"):
            by = ", ".join((d.get("author_name") or [])[:2])
            year = d.get("first_publish_year")
            out.append({"title": d["title"], "url": "https://openlibrary.org" + d["key"], "source": "Open Library",
                        "snippet": " · ".join(x for x in (f"by {by}" if by else "", str(year) if year else "") if x) or "Book"})
    return out

def _archive(query, count=3):
    words = " ".join(re.findall(r"\w+", query))
    if not words:
        return []
    data = _get_json("https://archive.org/advancedsearch.php", {
        "q": words, "fl[]": ["identifier", "title"], "rows": count, "output": "json", "sort[]": "downloads desc"})
    out = []
    for d in ((data or {}).get("response") or {}).get("docs", []):
        title = d.get("title")
        title = title[0] if isinstance(title, list) and title else title
        if d.get("identifier") and title:
            out.append({"title": title, "url": "https://archive.org/details/" + quote(d["identifier"]),
                        "snippet": "Free books, video, audio and web archives on the Internet Archive", "source": "Internet Archive"})
    return out

WEB_SOURCES = (_wikipedia, _marginalia, _hackernews, _stackoverflow, _openlibrary, _archive)

def web_fallback(query):
    key = query.lower()
    hit = _web_cache.get(key)
    if hit and time.time() - hit[0] < WEB_TTL:
        return hit[1]
    with ThreadPoolExecutor(max_workers=len(WEB_SOURCES)) as pool:
        batches = list(pool.map(lambda fetch: fetch(query), WEB_SOURCES))
    results = [item for batch in batches for item in batch]
    if results:  # never cache a failure
        if len(_web_cache) > 500:
            _web_cache.clear()
        _web_cache[key] = (time.time(), results)
    return results

_hits = {}

def rate_limited(limit=20, window=60):
    """At most `limit` web lookups per visitor per minute, to protect the free APIs' quotas."""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    now = time.time()
    if len(_hits) > 5000:
        _hits.clear()
    recent = [t for t in _hits.get(ip, []) if now - t < window] + [now]
    _hits[ip] = recent
    return len(recent) > limit

# Home page headlines. Feeds are listed in priority order; each feed's first
# story is its lead story, and the first HEADLINE_COUNT leads are shown.
NEWS_FEEDS = [
    ("BBC", "https://feeds.bbci.co.uk/news/rss.xml"),
    ("NDTV", "https://feeds.feedburner.com/ndtvnews-top-stories"),
    ("NY Times", "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"),
    ("The Telegraph", "https://www.telegraph.co.uk/rss.xml"),
]
HEADLINE_COUNT = 3
NEWS_TTL = 600  # seconds between refreshes
_news = {"ts": 0.0, "items": []}
_news_lock = threading.Lock()

def _lead_story(feed):
    name, url = feed
    try:
        r = requests.get(url, timeout=3, headers={"User-Agent": "CometSearch/1.0"})
        r.raise_for_status()
        for entry in feedparser.parse(r.content).entries[:3]:
            title = (entry.get("title") or "").strip()
            link = entry.get("link") or ""
            if title and link.startswith(("http://", "https://")):
                return {"source": name, "title": title, "url": link}
    except Exception:
        pass
    return None

def top_headlines():
    with _news_lock:
        if time.time() - _news["ts"] > NEWS_TTL:
            with ThreadPoolExecutor(max_workers=len(NEWS_FEEDS)) as pool:
                stories = [s for s in pool.map(_lead_story, NEWS_FEEDS) if s]
            if stories:
                _news["items"] = stories[:HEADLINE_COUNT]
                _news["ts"] = time.time()
            else:
                # Every feed failed: keep the old headlines and retry in a minute.
                _news["ts"] = time.time() - NEWS_TTL + 60
        return list(_news["items"])

@app.get("/")
def home():
    return render_template_string(PAGE, query="", results=[], headlines=top_headlines())

@app.get("/bot")
def bot_info():
    text = (
        "CometBot is the crawler for Comet, a small independent search engine.\n"
        "It reads robots.txt, then fetches at most the home page of a site.\n"
        "To block it, add these two lines to your robots.txt:\n"
        "User-agent: CometBot\n"
        "Disallow: /\n"
    )
    return text, 200, {"Content-Type": "text/plain; charset=utf-8"}

@app.get("/status")
def status():
    conn = connect()
    count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    conn.close()
    return {"database": str(DB), "exists": DB.exists(), "pages": count}

@app.get("/search")
def search():
    query = request.args.get("q", "").strip()
    local = search_index(query) if query else []
    return render_template_string(
        PAGE, query=query, results=local, local_count=len(local),
        web_pending=bool(query) and len(local) < FALLBACK_BELOW,
    )

@app.get("/api/web")
def api_web():
    query = request.args.get("q", "").strip()[:200]
    if not query:
        return {"results": [], "credits": []}
    if rate_limited():
        return {"results": [], "credits": []}, 429
    results = web_fallback(query)
    names = list(dict.fromkeys(item["source"] for item in results))
    credits = [{"name": n, "url": CREDITS[n][0], "license": CREDITS[n][1]} for n in names]
    return {"results": results, "credits": credits}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print(f"Comet is running at http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
