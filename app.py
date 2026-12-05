from flask import Flask, request, render_template_string
import os
import sqlite3
import re
import html
import time
import threading
from functools import partial
from itertools import zip_longest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlparse

import feedparser
import requests

# Set COMET_DB to a path on the host's persistent disk in production.  Leaving
# it unset preserves the existing local-file behaviour for development.
SHOW_INDEX = False  # False: the results page shows only web results. True: Comet's own crawled pages appear first.
LOCAL_FIRST = 2  # Comet's own results shown before the wider web; the rest are tucked under "More"
DB = Path(os.environ.get("COMET_DB", Path(__file__).with_name("comet.db")))
app = Flask(__name__)

STYLE = r"""*{box-sizing:border-box}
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
.results{width:min(650px,calc(100% - 42px));margin:26px auto 80px;transform:translateX(-190px)}
.meta{color:#888;font-size:12px;margin:20px 0 22px}
.result{margin:0 0 25px}
.result-title{color:#222;font-size:18px;line-height:1.35;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:2px}
.result-title:visited{color:#555}
.result-title:hover{color:#000}
.result-url{color:#777;font-size:12px;margin:4px 0;overflow-wrap:anywhere}
.snippet{color:#555;font-size:14px;line-height:1.5}
.empty{color:#555;line-height:1.6;padding:8px 0}
.empty:empty{display:none}
.credits{color:#999;font-size:11px;line-height:1.5;margin:4px 0 24px}
.credits a{color:#999}
.more{margin:8px 0 25px}
.more summary{cursor:pointer;color:#555;font-size:13px;margin:0 0 20px}
.hubs{color:#888;font-size:12px;line-height:1.9;margin:0 0 6px}
.hubs a{color:#555;margin-right:12px;white-space:nowrap}
.hubs a:hover{color:#000}
.hub-row{margin:0 0 6px}
.hub-label{color:#aaa;margin-right:10px;font-size:10px;text-transform:uppercase;letter-spacing:1px}
.home-hubs{width:min(590px,92vw);margin-top:16px;text-align:center}
.tool{width:min(590px,92vw);margin-top:36px;border:1px solid #ddd;padding:18px 18px 16px}
.tool h2{font:700 clamp(22px,4vw,28px) Georgia,"Times New Roman",serif;letter-spacing:-1.2px;color:#111;line-height:1.1;margin:0 0 14px}
.tr-bar{display:flex;gap:8px;align-items:center;margin:0 0 10px}
.tr-bar select{flex:1;min-width:0;height:38px;border:1px solid #999;background:#fff;color:#222;font-size:16px;padding:0 6px;text-overflow:ellipsis}
.tr-bar button{height:38px;border:1px solid #999;padding:0 12px;font-size:16px}
.tr-box{width:100%;min-height:96px;resize:vertical;border:1px solid #999;padding:10px 12px;font:16px Arial,Helvetica,sans-serif;color:#111;background:#fff}
.tr-box:focus{outline:0;border-color:#222;box-shadow:0 0 0 1px #222}
.tr-out{background:#f7f7f7;margin-top:10px}
.tr-actions{display:flex;gap:8px;align-items:center;margin-top:10px}
.tr-actions button{height:38px;border:1px solid #999;padding:0 16px}
.tr-status{color:#888;font-size:12px;flex:1}
.tr-note{color:#aaa;font-size:11px;margin-top:10px}
.tr-note a{color:#aaa}
@media(max-width:850px){.results{transform:none}.results-header{gap:15px;padding:14px 16px}.small-brand{font-size:25px}.results-header .search-form{width:auto;flex:1}.footer{position:static}}
@media(max-width:430px){.results-header{flex-wrap:wrap}.results-header .search-form{flex-basis:100%}.brand{letter-spacing:-4px}}
@media(max-width:600px){
html{-webkit-text-size-adjust:100%}
.home{min-height:0;justify-content:flex-start;padding:22px 14px 28px}
.brand{margin:6px 0 22px}
.search-form{width:100%;height:48px}
.search-form,.results-header .search-form{min-width:0}
.search-form input,.results-header input{font-size:16px;width:0}
.search-form button{padding:0 18px;font-size:14px}
.home-hubs,.news,.tool{width:100%}
.home-hubs{margin-top:14px}
.tool{margin-top:26px;padding:14px 12px}
.tr-bar{gap:6px}
.tr-bar select,.tr-bar button{height:44px}
.tr-box{min-height:120px}
.tr-actions{flex-wrap:wrap}
.tr-actions button{flex:1;height:44px}
.tr-status{flex-basis:100%;order:3;line-height:1.4;overflow-wrap:anywhere}
.news{margin-top:28px}
.headlines a{display:inline-block;padding:2px 0}
.results{width:calc(100% - 32px);margin:18px auto 40px}
.result-title{font-size:17px}
.result-url{font-size:11px}
.footer{padding:12px 14px calc(12px + env(safe-area-inset-bottom,0px))}
}
.tr-link{display:inline-block;margin-top:22px;background:#111;color:#fff;text-decoration:none;font-size:14px;letter-spacing:.4px;padding:14px 24px;border:1px solid #111}
.tr-link:hover{background:#333;border-color:#333}
.tr-link:focus-visible{outline:2px solid #111;outline-offset:3px}
.tool.page{border:0;padding:0;margin-top:0;width:min(640px,92vw)}
.tool.page .tr-box{min-height:140px}
.back{margin-top:22px;color:#777;font-size:13px}
.back a{color:#555}
@media(max-width:600px){.tr-link{display:block;width:100%;text-align:center;padding:15px 24px}.tool.page{width:100%;margin-top:0}.tool.page .tr-box{min-height:130px}}
"""

PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{% if query %}{{ query }} — {% endif %}Comet</title>
<style>
{{ style|safe }}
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
<div class="hubs home-hubs">
{% for g in hubs %}<div class="hub-row"><span class="hub-label">{{ g.label }}</span>
{% for h in g.links %}<a href="{{ h.home }}" target="_blank" rel="noopener noreferrer">{{ h.name }}</a>
{% endfor %}</div>
{% endfor %}
</div>
<a class="tr-link" href="/translate">Comet Translate &gt;</a>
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
<div class="hubs">
<div class="hub-row"><span class="hub-label">Also search on</span></div>
{% for g in hubs %}<div class="hub-row"><span class="hub-label">{{ g.label }}</span>
{% for h in g.links %}<a href="{{ h.search }}" target="_blank" rel="noopener noreferrer">{{ h.name }}</a>
{% endfor %}</div>
{% endfor %}
</div>
{% for item in results[:first_n] %}
<article class="result">
<a class="result-title" href="{{ item.url }}" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
<div class="result-url">{{ item.url }}</div>
<div class="snippet">{{ item.snippet }}</div>
</article>
{% endfor %}
{% if web_pending %}
<div id="web" data-q="{{ query }}">
<div class="empty" id="web-status">{% if not results %}Searching...{% endif %}</div>
</div>
{% endif %}
{% if results|length > first_n %}
<details class="more">
<summary>More results ({{ results|length - first_n }})</summary>
{% for item in results[first_n:] %}
<article class="result">
<a class="result-title" href="{{ item.url }}" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
<div class="result-url">{{ item.url }}</div>
<div class="snippet">{{ item.snippet }}</div>
</article>
{% endfor %}
</details>
{% endif %}
</main>
<script>
(function () {
  var SHOW = 8;
  var box = document.getElementById("web");
  if (!box) return;
  var status = document.getElementById("web-status");
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function card(i) {
    var article = el("article", "result");
    var a = el("a", "result-title", i.title);
    a.href = i.url; a.target = "_blank"; a.rel = "noopener noreferrer";
    article.append(a, el("div", "result-url", i.url + " · " + i.source), el("div", "snippet", i.snippet));
    return article;
  }
  fetch("/api/web?q=" + encodeURIComponent(box.dataset.q))
    .then(function (r) {
      if (!r.ok) throw new Error("status " + r.status);
      return r.json();
    })
    .then(function (d) {
      var seen = new Set(Array.prototype.map.call(
        document.querySelectorAll(".result-title"), function (a) { return a.href; }));
      var hasLocal = seen.size > 0;
      var items = d.results.filter(function (i) {
        try {
          var href = new URL(i.url).href;
          if (seen.has(href)) return false;
          seen.add(href);
          return true;
        } catch (e) { return false; }
      });
      if (!items.length) {
        if (hasLocal) { status.remove(); } else { status.textContent = "No results found."; }
        return;
      }
      status.remove();
      items.slice(0, SHOW).forEach(function (i) { box.append(card(i)); });
      if (items.length > SHOW) {
        var more = el("details", "more");
        more.append(el("summary", "", "More results (" + (items.length - SHOW) + ")"));
        items.slice(SHOW).forEach(function (i) { more.append(card(i)); });
        box.append(more);
      }
      var credits = el("div", "credits", "Sources: ");
      d.credits.forEach(function (c, n) {
        if (n) credits.append(", ");
        var a = el("a", "", c.name);
        a.href = c.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        credits.append(a);
        if (c.license) credits.append(" (" + c.license + ")");
      });
      box.append(credits);
    })
    .catch(function () {
      if (document.querySelector(".result-title")) { status.remove(); }
      else { status.textContent = "No results right now. Try again in a minute."; }
    });
})();
</script>
<footer class="footer"><span>COMET SEARCH</span><span>MONOCHROME BY DESIGN</span></footer>
{% endif %}
</body>
</html>
"""

TRANSLATE_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Translate — Comet</title>
<style>
{{ style|safe }}
</style>
</head>
<body>
<main class="home">
<h1 class="brand"><a href="/" style="color:inherit;text-decoration:none">Comet<span>.</span></a></h1>
<section class="tool page" id="translator">
<h2>Translate</h2>
<div class="tr-bar">
<select id="tr-from" aria-label="Translate from">
<option value="auto">Auto-detect</option>
{% for code, name in langs %}<option value="{{ code }}">{{ name }}</option>{% endfor %}
</select>
<button type="button" id="tr-swap" title="Swap languages" aria-label="Swap languages">&#8644;</button>
<select id="tr-to" aria-label="Translate to">
{% for code, name in langs %}<option value="{{ code }}"{% if code == 'es' %} selected{% endif %}>{{ name }}</option>{% endfor %}
</select>
</div>
<textarea class="tr-box" id="tr-in" maxlength="1500" placeholder="Type or paste text to translate" aria-label="Text to translate"></textarea>
<textarea class="tr-box tr-out" id="tr-out" readonly placeholder="Translation" aria-label="Translation"></textarea>
<div class="tr-actions">
<button type="button" id="tr-go">Translate</button>
<button type="button" id="tr-copy">Copy</button>
<span class="tr-status" id="tr-status" role="status"></span>
</div>
<div class="tr-note">Machine translation can be wrong.</div>
</section>
<div class="back"><a href="/">&larr; Back to search</a></div>
</main>
<script>
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var from = $("tr-from"), to = $("tr-to"), input = $("tr-in"), out = $("tr-out"),
      status = $("tr-status"), go = $("tr-go"), busy = false;
  var decoder = document.createElement("textarea");
  function decode(t) { decoder.innerHTML = t; return decoder.value; }
  function langName(code) {
    if (!code) return null;
    var opts = from.options, short = String(code).split("-")[0].toLowerCase();
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].value === "auto") continue;
      if (opts[i].value.toLowerCase() === String(code).toLowerCase()) return opts[i].text;
    }
    for (var j = 0; j < opts.length; j++) {
      if (opts[j].value.split("-")[0].toLowerCase() === short && opts[j].value !== "auto") return opts[j].text;
    }
    return code;
  }
  // Break text into pieces of at most `limit` characters; "\n" pieces keep the line breaks.
  function chunks(text, limit) {
    var pieces = [];
    var lines = text.split("\n");
    lines.forEach(function (line, i) {
      if (line.trim()) {
        var cur = "";
        (line.match(/[^.!?。！？]+[.!?。！？]*\s*/g) || [line]).forEach(function (s) {
          while (s.length > limit) {
            var cut = s.lastIndexOf(" ", limit);
            if (cut < 1) cut = limit;
            if (cur.trim()) { pieces.push(cur.trim()); cur = ""; }
            pieces.push(s.slice(0, cut).trim());
            s = s.slice(cut).replace(/^\s+/, "");
          }
          if (cur && cur.length + s.length > limit) { pieces.push(cur.trim()); cur = s; }
          else { cur += s; }
        });
        if (cur.trim()) pieces.push(cur.trim());
      }
      if (i < lines.length - 1) pieces.push("\n");
    });
    return pieces;
  }
  function translateAll(text, limit, one) {
    var pieces = chunks(text, limit), jobs = [];
    pieces.forEach(function (p) { if (p !== "\n") jobs.push(one(p)); });
    if (jobs.length > 10) return Promise.reject(new Error("That text is too long."));
    return Promise.all(jobs).then(function (res) {
      var k = 0, result = "", prevText = false, detected = null;
      pieces.forEach(function (p) {
        if (p === "\n") { result += "\n"; prevText = false; return; }
        var r = res[k++];
        detected = detected || r.detected;
        result += (prevText ? " " : "") + r.text;
        prevText = true;
      });
      return {text: result.trim(), detected: langName(detected)};
    });
  }
  // Engine 1: Google, called from the visitor's own browser.
  function google(p) {
    var url = "https://translate.googleapis.com/translate_a/single?client=gtx&dt=t&sl=" +
      encodeURIComponent(from.value) + "&tl=" + encodeURIComponent(to.value) + "&q=" + encodeURIComponent(p);
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error("google " + r.status);
      return r.json();
    }).then(function (d) {
      var t = (d[0] || []).map(function (x) { return (x && x[0]) || ""; }).join("");
      if (!t) throw new Error("google empty");
      return {text: t, detected: typeof d[2] === "string" ? d[2] : null};
    });
  }
  // Engine 2: MyMemory, also from the visitor's browser (so the daily limit is per visitor).
  function mymemory(p) {
    var pair = (from.value === "auto" ? "Autodetect" : from.value) + "|" + to.value;
    return fetch("https://api.mymemory.translated.net/get?q=" + encodeURIComponent(p) +
      "&langpair=" + encodeURIComponent(pair)).then(function (r) { return r.json(); }).then(function (d) {
      var t = (d && d.responseData && d.responseData.translatedText) || "";
      if (!t || String(d.responseStatus) !== "200" || /MYMEMORY WARNING/i.test(t)) throw new Error("mymemory limit");
      return {text: decode(t), detected: d.responseData.detectedLanguage || null};
    });
  }
  // Engine 3: Comet's own server, which tries Google, MyMemory and Lingva in turn.
  function server(text) {
    return fetch("/api/translate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: text, from: from.value, to: to.value})
    }).then(function (r) {
      return r.json().then(function (d) {
        if (!r.ok || d.error) throw new Error(d.error || "server error");
        return {text: d.translation, detected: d.detected};
      });
    });
  }
  function translate(text) {
    var errors = [];
    return translateAll(text, 900, google)
      .catch(function (e) { errors.push("browser google: " + e.message); return translateAll(text, 450, mymemory); })
      .catch(function (e) { errors.push("browser mymemory: " + e.message); return server(text); })
      .catch(function (e) { errors.push(e.message); throw new Error(errors.join(" | ")); });
  }
  function run() {
    var text = input.value.trim();
    if (!text || busy) { if (!text) { out.value = ""; status.textContent = ""; } return; }
    busy = true; go.disabled = true; status.textContent = "Translating...";
    translate(text)
      .then(function (r) {
        out.value = r.text;
        status.textContent = r.detected ? "Detected: " + r.detected : "";
      })
      .catch(function (e) { out.value = ""; status.textContent = e.message; })
      .then(function () { busy = false; go.disabled = false; });
  }
  go.addEventListener("click", run);
  input.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run(); }
  });
  $("tr-swap").addEventListener("click", function () {
    var newTo = from.value === "auto" ? "en" : from.value;
    from.value = to.value; to.value = newTo;
    if (out.value) { input.value = out.value; out.value = ""; run(); }
  });
  $("tr-copy").addEventListener("click", function () {
    if (!out.value) return;
    var done = function () { status.textContent = "Copied."; };
    if (navigator.clipboard) { navigator.clipboard.writeText(out.value).then(done, function () { out.select(); document.execCommand("copy"); done(); }); }
    else { out.select(); document.execCommand("copy"); done(); }
  });
})();
</script>
<footer class="footer"><span>COMET SEARCH</span><span>MONOCHROME BY DESIGN</span></footer>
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
# then the page's script asks /api/web for every search, which queries these
# free, keyless sources in parallel. Keep the attribution the page shows:
# Wikimedia and Stack Overflow content is CC BY-SA, and Marginalia's is CC BY-NC-SA
# (non-commercial use only).
# Optional settings (environment variables):
#   MARGINALIA_KEY    personal Marginalia key, avoids the shared public key's rate limit
#   OPENALEX_MAILTO   your email, puts OpenAlex requests in its faster "polite pool"
MARGINALIA_KEY = os.environ.get("MARGINALIA_KEY", "public")
OPENALEX_MAILTO = os.environ.get("OPENALEX_MAILTO", "")
YOUTUBE_KEY = os.environ.get("YOUTUBE_API_KEY", "")  # free from Google Cloud (YouTube Data API v3); YouTube is skipped without it
SMITHSONIAN_KEY = os.environ.get("SMITHSONIAN_KEY", "")  # free from api.data.gov; Smithsonian is skipped without it
BOT_UA = "CometSearch/1.0 (https://comet-qrmb.onrender.com)"  # Wikimedia and Open Library ask for a descriptive User-Agent
WEB_TTL = 1800  # seconds to cache a query's web results (saves the free APIs' quotas)
_web_cache = {}
CREDITS = {
    "Wikipedia": ("https://www.wikipedia.org", "CC BY-SA 4.0"),
    "Marginalia": ("https://marginalia-search.com", "CC BY-NC-SA 4.0"),
    "GDELT News": ("https://www.gdeltproject.org", ""),
    "Wiktionary": ("https://www.wiktionary.org", "CC BY-SA 4.0"),
    "Hacker News": ("https://news.ycombinator.com", ""),
    "Stack Overflow": ("https://stackoverflow.com", "CC BY-SA"),
    "OpenAlex": ("https://openalex.org", "CC0"),
    "Open Library": ("https://openlibrary.org", ""),
    "Internet Archive": ("https://archive.org", ""),
    "Project Gutenberg": ("https://www.gutenberg.org", ""),
    "Wikibooks": ("https://www.wikibooks.org", "CC BY-SA 4.0"),
    "Wikivoyage": ("https://www.wikivoyage.org", "CC BY-SA 4.0"),
    "Europe PMC": ("https://europepmc.org", ""),
    "MDN": ("https://developer.mozilla.org", "CC BY-SA"),
    "npm": ("https://www.npmjs.com", ""),
    "NASA": ("https://images.nasa.gov", ""),
    "Library of Congress": ("https://www.loc.gov", ""),
    "Fandom": ("https://www.fandom.com", "CC BY-SA"),
    "NASA Technical Reports": ("https://ntrs.nasa.gov", ""),
    "arXiv": ("https://arxiv.org", ""),
    "Wikiquote": ("https://www.wikiquote.org", "CC BY-SA 4.0"),
    "Wikisource": ("https://wikisource.org", "CC BY-SA 4.0"),
    "Wikiversity": ("https://www.wikiversity.org", "CC BY-SA 4.0"),
    "Wikinews": ("https://www.wikinews.org", "CC BY 2.5"),
    "Crossref": ("https://www.crossref.org", ""),
    "GitHub": ("https://github.com", ""),
    "Wikidata": ("https://www.wikidata.org", "CC0"),
    "Art Institute of Chicago": ("https://www.artic.edu", "CC0"),
    "Data.gov": ("https://data.gov", ""),
    "Smithsonian": ("https://www.si.edu", "CC0"),
    "Reddit": ("https://www.reddit.com", ""),
    "YouTube": ("https://www.youtube.com", ""),
}

def _get_json(url, params, headers=None, timeout=4):
    try:
        r = requests.get(url, params=params, headers={"User-Agent": BOT_UA, **(headers or {})}, timeout=timeout)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def _http(url):
    return isinstance(url, str) and url.startswith(("http://", "https://"))

def _text(value, limit=240):
    """Plain text from API fields that may hold HTML, entities or a list."""
    if isinstance(value, list):
        value = value[0] if value else ""
    value = html.unescape(re.sub(r"<[^>]+>", "", value or ""))
    return re.sub(r"\s+", " ", value).strip()[:limit]

def _mediawiki(host, label, query, count):
    """Wikipedia and its sister sites share one search API."""
    data = _get_json(f"https://{host}/w/api.php", {
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": count, "srprop": "snippet", "format": "json", "utf8": 1})
    out = []
    for item in ((data or {}).get("query") or {}).get("search", []):
        title = item.get("title") or ""
        if title:
            out.append({"title": title, "source": label,
                        "snippet": _text(item.get("snippet")) + "...",
                        "url": f"https://{host}/wiki/" + quote(title.replace(" ", "_"))})
    return out

def _marginalia(query, count=5):
    data = _get_json("https://api2.marginalia-search.com/search",
                     {"query": query, "count": count}, {"API-Key": MARGINALIA_KEY})
    return [{"title": i.get("title") or i["url"], "url": i["url"],
             "snippet": _text(i.get("description")), "source": "Marginalia"}
            for i in (data or {}).get("results", []) if _http(i.get("url"))]

_gdelt_last = [0.0]

def _gdelt(query, count=2):
    """Recent news from around the world. GDELT asks for about one request per 5 seconds."""
    words = " ".join(re.findall(r"\w+", query))
    if len(words) < 3 or time.time() - _gdelt_last[0] < 5:
        return []
    _gdelt_last[0] = time.time()
    data = _get_json("https://api.gdeltproject.org/api/v2/doc/doc", {
        "query": words + " sourcelang:english", "mode": "artlist", "format": "json",
        "maxrecords": count, "sort": "hybridrel"})
    return [{"title": _text(a.get("title")), "url": a["url"], "source": "GDELT News",
             "snippet": f"News from {a.get('domain') or 'the web'}"}
            for a in (data or {}).get("articles", []) if _http(a.get("url")) and a.get("title")]

def _hackernews(query, count=2):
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

def _stackoverflow(query, count=2):
    data = _get_json("https://api.stackexchange.com/2.3/search/advanced", {
        "q": query, "site": "stackoverflow", "pagesize": count, "sort": "relevance", "order": "desc"})
    return [{"title": _text(i.get("title")), "url": i["link"], "source": "Stack Overflow",
             "snippet": f"{i.get('answer_count', 0)} answers, score {i.get('score', 0)}"}
            for i in (data or {}).get("items", []) if _http(i.get("link")) and i.get("title")]

def _openalex(query, count=2):
    params = {"search": query, "per_page": count, "select": "id,display_name,doi,publication_year,cited_by_count"}
    if OPENALEX_MAILTO:
        params["mailto"] = OPENALEX_MAILTO
    data = _get_json("https://api.openalex.org/works", params)
    out = []
    for w in (data or {}).get("results", []):
        url = w.get("doi") if _http(w.get("doi")) else w.get("id")
        if _http(url) and w.get("display_name"):
            out.append({"title": _text(w["display_name"]), "url": url, "source": "OpenAlex",
                        "snippet": f"Research paper, {w.get('publication_year') or 'n.d.'}, cited {w.get('cited_by_count') or 0} times"})
    return out

def _openlibrary(query, count=2):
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

def _archive(query, count=2):
    words = " ".join(re.findall(r"\w+", query))
    if not words:
        return []
    data = _get_json("https://archive.org/advancedsearch.php", {
        "q": words, "fl[]": ["identifier", "title"], "rows": count, "output": "json", "sort[]": "downloads desc"})
    out = []
    for d in ((data or {}).get("response") or {}).get("docs", []):
        title = _text(d.get("title"))
        if d.get("identifier") and title:
            out.append({"title": title, "url": "https://archive.org/details/" + quote(d["identifier"]),
                        "snippet": "Free books, video, audio and web archives on the Internet Archive", "source": "Internet Archive"})
    return out

def _gutenberg(query, count=2):
    data = _get_json("https://gutendex.com/books", {"search": query})
    out = []
    for b in ((data or {}).get("results") or [])[:count]:
        if b.get("id") and b.get("title"):
            names = ", ".join(a.get("name", "") for a in (b.get("authors") or [])[:2] if a.get("name"))
            out.append({"title": _text(b["title"]), "url": f"https://www.gutenberg.org/ebooks/{b['id']}",
                        "source": "Project Gutenberg",
                        "snippet": (f"by {names} · " if names else "") + "Free public-domain e-book"})
    return out

def _europepmc(query, count=2):
    data = _get_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search", {
        "query": query, "format": "json", "pageSize": count, "resultType": "lite"})
    out = []
    for r in ((data or {}).get("resultList") or {}).get("result", []):
        if r.get("id") and r.get("source") and r.get("title"):
            out.append({"title": _text(r["title"]), "source": "Europe PMC",
                        "url": f"https://europepmc.org/article/{quote(r['source'])}/{quote(r['id'])}",
                        "snippet": _text(" · ".join(x for x in (r.get("authorString"), r.get("journalTitle"), str(r.get("pubYear") or "")) if x))})
    return out

def _mdn(query, count=2):
    data = _get_json("https://developer.mozilla.org/api/v1/search", {"q": query, "locale": "en-US"})
    return [{"title": _text(d.get("title")), "url": "https://developer.mozilla.org" + d["mdn_url"], "source": "MDN",
             "snippet": _text(d.get("summary"))}
            for d in ((data or {}).get("documents") or [])[:count] if str(d.get("mdn_url", "")).startswith("/") and d.get("title")]

def _npm(query, count=2):
    data = _get_json("https://registry.npmjs.org/-/v1/search", {"text": query, "size": count})
    out = []
    for o in (data or {}).get("objects", []):
        pkg = o.get("package") or {}
        if pkg.get("name"):
            out.append({"title": pkg["name"], "url": "https://www.npmjs.com/package/" + quote(pkg["name"], safe="@/"),
                        "source": "npm", "snippet": _text(pkg.get("description")) or "npm package"})
    return out

def _nasa(query, count=2):
    data = _get_json("https://images-api.nasa.gov/search", {"q": query, "media_type": "image,video"})
    out = []
    for item in (((data or {}).get("collection") or {}).get("items") or [])[:count]:
        meta = (item.get("data") or [{}])[0]
        if meta.get("nasa_id") and meta.get("title"):
            out.append({"title": _text(meta["title"]), "source": "NASA",
                        "url": "https://images.nasa.gov/details/" + quote(meta["nasa_id"]),
                        "snippet": _text(meta.get("description")) or "NASA image and video library"})
    return out

def _loc(query, count=2):
    data = _get_json("https://www.loc.gov/search/", {"q": query, "fo": "json", "c": count})
    out = []
    for r in ((data or {}).get("results") or [])[:count]:
        url = (r.get("url") or r.get("id") or "").replace("http://", "https://", 1)
        if _http(url) and r.get("title"):
            out.append({"title": _text(r["title"]), "url": url, "source": "Library of Congress",
                        "snippet": _text(r.get("description")) or "Library of Congress collections"})
    return out

def _fandom(query, count=2):
    """Fandom: find the best-matching wiki, then search for articles inside it."""
    data = _get_json("https://community.fandom.com/api/v1/Search/CrossWiki",
                     {"query": query, "lang": "en", "limit": 3, "expand": 1}, timeout=3)
    wikis = []
    for w in (data or {}).get("items", []):
        url = w.get("url") or ""
        host = (urlparse(url).hostname or "") if _http(url) else ""
        if host.endswith(".fandom.com") and (w.get("name") or w.get("title")):
            wikis.append((w, host))
    if not wikis:
        return []
    top, host = wikis[0]
    out = [{"title": _text(top.get("name") or top.get("title")) + " (Fandom wiki)",
            "url": f"https://{host}/", "source": "Fandom",
            "snippet": _text(top.get("desc") or top.get("headline")) or "Community wiki on Fandom"}]
    found = _get_json(f"https://{host}/api.php", {
        "action": "query", "list": "search", "srsearch": query, "srlimit": count,
        "srprop": "snippet", "format": "json", "utf8": 1}, timeout=3)
    for item in ((found or {}).get("query") or {}).get("search", []):
        title = item.get("title") or ""
        if title:
            out.append({"title": title, "source": "Fandom",
                        "snippet": _text(item.get("snippet")) + "...",
                        "url": f"https://{host}/wiki/" + quote(title.replace(" ", "_"))})
    return out

def _ntrs(query, count=2):
    """NASA Technical Reports Server: NASA's own papers and reports."""
    data = _get_json("https://ntrs.nasa.gov/api/citations/search", {"q": query, "page.size": count})
    out = []
    for r in (data or {}).get("results", []):
        if r.get("id") and r.get("title"):
            out.append({"title": _text(r["title"]), "source": "NASA Technical Reports",
                        "url": f"https://ntrs.nasa.gov/citations/{quote(str(r['id']))}",
                        "snippet": _text(r.get("abstract")) or "NASA technical report"})
    return out

def _arxiv(query, count=2):
    words = re.findall(r"\w+", query)[:8]
    if not words:
        return []
    try:
        r = requests.get("https://export.arxiv.org/api/query", timeout=4, headers={"User-Agent": BOT_UA},
                         params={"search_query": "all:" + " AND all:".join(words), "max_results": count})
        entries = feedparser.parse(r.content).entries if r.status_code == 200 else []
    except Exception:
        return []
    return [{"title": _text(e.get("title")), "url": e["link"], "source": "arXiv",
             "snippet": _text(e.get("summary"))}
            for e in entries[:count] if _http(e.get("link")) and e.get("title")]

def _crossref(query, count=2):
    data = _get_json("https://api.crossref.org/works", {
        "query": query, "rows": count, "select": "title,URL,container-title,issued"})
    out = []
    for w in ((data or {}).get("message") or {}).get("items", []):
        title = _text(w.get("title"))
        if title and _http(w.get("URL")):
            year = (((w.get("issued") or {}).get("date-parts") or [[None]])[0] or [None])[0]
            journal = _text(w.get("container-title"))
            out.append({"title": title, "url": w["URL"], "source": "Crossref",
                        "snippet": " · ".join(x for x in (journal, str(year) if year else "") if x) or "Scholarly work"})
    return out

def _github(query, count=2):
    data = _get_json("https://api.github.com/search/repositories",
                     {"q": query, "per_page": count, "sort": "stars"},
                     {"Accept": "application/vnd.github+json"})
    return [{"title": r["full_name"], "url": r["html_url"], "source": "GitHub",
             "snippet": (_text(r.get("description")) + " · " if r.get("description") else "") + f"{r.get('stargazers_count', 0)} stars"}
            for r in (data or {}).get("items", []) if r.get("full_name") and _http(r.get("html_url"))]

def _wikidata(query, count=2):
    data = _get_json("https://www.wikidata.org/w/api.php", {
        "action": "wbsearchentities", "search": query, "language": "en",
        "limit": count, "format": "json", "uselang": "en"})
    return [{"title": _text(e.get("label")), "source": "Wikidata",
             "url": "https://www.wikidata.org/wiki/" + quote(e["id"]),
             "snippet": _text(e.get("description")) or "Wikidata item"}
            for e in (data or {}).get("search", []) if e.get("id") and e.get("label")]

def _artic(query, count=2):
    data = _get_json("https://api.artic.edu/api/v1/artworks/search", {
        "q": query, "limit": count, "fields": "id,title,artist_display,date_display"})
    return [{"title": _text(a.get("title")), "source": "Art Institute of Chicago",
             "url": f"https://www.artic.edu/artworks/{a['id']}",
             "snippet": _text(a.get("artist_display")) or "Artwork in the Art Institute of Chicago collection"}
            for a in (data or {}).get("data", []) if a.get("id") and a.get("title")]

def _datagov(query, count=2):
    data = _get_json("https://catalog.data.gov/api/3/action/package_search", {"q": query, "rows": count})
    return [{"title": _text(d.get("title")), "source": "Data.gov",
             "url": "https://catalog.data.gov/dataset/" + quote(d["name"]),
             "snippet": _text(d.get("notes")) or "U.S. government dataset"}
            for d in ((data or {}).get("result") or {}).get("results", []) if d.get("name") and d.get("title")]

def _smithsonian(query, count=2):
    if not SMITHSONIAN_KEY:
        return []
    data = _get_json("https://api.si.edu/openaccess/api/v1.0/search",
                     {"q": query, "rows": count, "api_key": SMITHSONIAN_KEY})
    out = []
    for row in ((data or {}).get("response") or {}).get("rows", []):
        link = (((row.get("content") or {}).get("descriptiveNonRepeating") or {}).get("record_link"))
        if row.get("title") and _http(link):
            out.append({"title": _text(row["title"]), "url": link, "source": "Smithsonian",
                        "snippet": "Smithsonian Open Access collection"})
    return out

def _reddit(query, count=2):
    """Reddit's public search. Best effort: Reddit sometimes refuses cloud servers, and then this stays empty."""
    data = _get_json("https://www.reddit.com/search.json",
                     {"q": query, "limit": count * 3, "sort": "relevance", "raw_json": 1}, timeout=3)
    out = []
    for child in ((data or {}).get("data") or {}).get("children", []):
        d = child.get("data") or {}
        if d.get("title") and d.get("permalink") and not d.get("over_18"):
            body = _text(d.get("selftext"))[:200]
            out.append({"title": _text(d["title"]), "source": "Reddit",
                        "url": "https://www.reddit.com" + d["permalink"],
                        "snippet": f"r/{d.get('subreddit', '')} · {d.get('score', 0)} points · {d.get('num_comments', 0)} comments"
                                   + (" · " + body if body else "")})
        if len(out) >= count:
            break
    return out

def _youtube(query, count=2):
    if not YOUTUBE_KEY:
        return []
    data = _get_json("https://www.googleapis.com/youtube/v3/search", {
        "part": "snippet", "type": "video", "maxResults": count, "safeSearch": "moderate",
        "q": query, "key": YOUTUBE_KEY})
    out = []
    for item in (data or {}).get("items", []):
        vid, sn = (item.get("id") or {}).get("videoId"), item.get("snippet") or {}
        if vid and sn.get("title"):
            channel = _text(sn.get("channelTitle"))
            out.append({"title": _text(sn["title"]), "source": "YouTube",
                        "url": "https://www.youtube.com/watch?v=" + quote(vid),
                        "snippet": (channel + " · " if channel else "") + (_text(sn.get("description")) or "Video")})
    return out

# Priority order: the first results of each source are interleaved, so the top of the
# list mixes every source that found something before any source gives a second result.
WEB_SOURCES = (
    partial(_mediawiki, "en.wikipedia.org", "Wikipedia", count=3),
    _fandom, _nasa, _ntrs,
    _marginalia, _gdelt,
    partial(_mediawiki, "en.wiktionary.org", "Wiktionary", count=2),
    _hackernews, _stackoverflow, _openalex, _openlibrary, _archive, _gutenberg,
    partial(_mediawiki, "en.wikibooks.org", "Wikibooks", count=2),
    partial(_mediawiki, "en.wikivoyage.org", "Wikivoyage", count=2),
    _europepmc, _arxiv, _mdn, _npm, _loc,
    partial(_mediawiki, "en.wikiquote.org", "Wikiquote", count=2),
    partial(_mediawiki, "en.wikisource.org", "Wikisource", count=2),
    partial(_mediawiki, "en.wikiversity.org", "Wikiversity", count=2),
    partial(_mediawiki, "en.wikinews.org", "Wikinews", count=2),
    _crossref, _github, _reddit, _youtube, _wikidata, _artic, _datagov, _smithsonian,
)

MAX_PER_SOURCE = {"Wikipedia": 3, "Marginalia": 5}  # every other source: 2 results

def web_fallback(query):
    key = query.lower()
    hit = _web_cache.get(key)
    if hit and time.time() - hit[0] < WEB_TTL:
        return hit[1]
    with ThreadPoolExecutor(max_workers=len(WEB_SOURCES)) as pool:
        batches = list(pool.map(lambda fetch: fetch(query), WEB_SOURCES))
    batches = [b[:MAX_PER_SOURCE.get(b[0]["source"], 2)] for b in batches if b]  # never trust a source's own limit
    results = [item for round_ in zip_longest(*batches) for item in round_ if item]
    if results:  # never cache a failure
        if len(_web_cache) > 500:
            _web_cache.clear()
        _web_cache[key] = (time.time(), results)
    return results

_hits = {}

def rate_limited(limit=20, window=60, bucket="web"):
    """At most `limit` lookups per visitor per window, to protect the free APIs' quotas."""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    key = (bucket, ip)
    now = time.time()
    if len(_hits) > 5000:
        _hits.clear()
    recent = [t for t in _hits.get(key, []) if now - t < window] + [now]
    _hits[key] = recent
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

# Major resource hubs. "home" is shown on the home page. "search" is a link to the hub's own
# search page for the visitor's query; it is a plain outbound link, so nothing is scraped.
# Britannica has no public API and its terms don't allow scraping, so it is link-only.
# {q} = the visitor's query, URL-encoded. {tag} = the query as one lowercase word (for hashtag pages).
# Links only: Comet never scrapes these sites. Most have no public search API, and their terms forbid it.
HUBS = [
    ("Reference", [
        ("Wikipedia", "https://www.wikipedia.org", "https://en.wikipedia.org/w/index.php?search={q}"),
        ("Britannica", "https://www.britannica.com", "https://www.britannica.com/search?query={q}"),
        ("Fandom", "https://www.fandom.com", "https://www.fandom.com/search?q={q}"),
        ("NASA", "https://www.nasa.gov", "https://search.nasa.gov/search?query={q}"),
        ("Smithsonian", "https://www.si.edu", "https://www.si.edu/search?edan_q={q}"),
        ("Library of Congress", "https://www.loc.gov", "https://www.loc.gov/search/?q={q}"),
        ("Khan Academy", "https://www.khanacademy.org", "https://www.khanacademy.org/search?page_search_query={q}"),
        ("Internet Archive", "https://archive.org", "https://archive.org/search?query={q}"),
    ]),
    ("Social and video", [
        ("Reddit", "https://www.reddit.com", "https://www.reddit.com/search/?q={q}"),
        ("Quora", "https://www.quora.com", "https://www.quora.com/search?q={q}"),
        ("YouTube", "https://www.youtube.com", "https://www.youtube.com/results?search_query={q}"),
        ("X", "https://x.com", "https://x.com/search?q={q}"),
        ("Instagram", "https://www.instagram.com", "https://www.instagram.com/explore/tags/{tag}/"),
        ("Facebook", "https://www.facebook.com", "https://www.facebook.com/search/top?q={q}"),
        ("TikTok", "https://www.tiktok.com", "https://www.tiktok.com/search?q={q}"),
        ("Discord", "https://discord.com", "https://disboard.org/search?keyword={q}"),
        ("Pinterest", "https://www.pinterest.com", "https://www.pinterest.com/search/pins/?q={q}"),
        ("Twitch", "https://www.twitch.tv", "https://www.twitch.tv/search?term={q}"),
        ("LinkedIn", "https://www.linkedin.com", "https://www.linkedin.com/search/results/all/?keywords={q}"),
    ]),
    ("Developers", [
        ("GitHub", "https://github.com", "https://github.com/search?q={q}"),
        ("Stack Overflow", "https://stackoverflow.com", "https://stackoverflow.com/search?q={q}"),
        ("Hacker News", "https://news.ycombinator.com", "https://hn.algolia.com/?q={q}"),
        ("Medium", "https://medium.com", "https://medium.com/search?q={q}"),
    ]),
]

def hub_links(query=""):
    q = quote(query)
    tag = quote(re.sub(r"\W+", "", query.lower()))
    groups = []
    for label, hubs in HUBS:
        links = []
        for name, home, search in hubs:
            # Discord has no search page of its own; its search link goes to the Disboard server list.
            url = search.format(q=q, tag=tag) if (tag or "{tag}" not in search) else home
            links.append({"name": name, "home": home, "search": url})
        groups.append({"label": label, "links": links})
    return groups

# Translator. The main engine is Google Translate's free web endpoint (no key, no published
# daily quota). It is unofficial, so Google could throttle it; MyMemory is the backup
# (free, but its daily quota is per IP and shared hosts like Render often exhaust it).
# Setting MYMEMORY_EMAIL raises the backup's limit.
MYMEMORY_EMAIL = os.environ.get("MYMEMORY_EMAIL", "")
TR_MAX_CHARS = 1500
TR_CHUNK = 1000
MM_CHUNK = 450  # MyMemory accepts at most ~500 bytes per request
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
LANGS = [
    ("en", "English"), ("es", "Spanish"), ("fr", "French"), ("de", "German"), ("it", "Italian"),
    ("pt", "Portuguese"), ("nl", "Dutch"), ("ru", "Russian"), ("uk", "Ukrainian"), ("pl", "Polish"),
    ("tr", "Turkish"), ("ar", "Arabic"), ("he", "Hebrew"), ("fa", "Persian"),
    ("hi", "Hindi"), ("bn", "Bengali"), ("ur", "Urdu"), ("ta", "Tamil"), ("te", "Telugu"),
    ("mr", "Marathi"), ("gu", "Gujarati"), ("pa", "Punjabi"), ("ne", "Nepali"),
    ("zh-CN", "Chinese (Simplified)"), ("zh-TW", "Chinese (Traditional)"), ("ja", "Japanese"),
    ("ko", "Korean"), ("th", "Thai"), ("vi", "Vietnamese"), ("id", "Indonesian"), ("ms", "Malay"),
    ("sv", "Swedish"), ("da", "Danish"), ("no", "Norwegian"), ("fi", "Finnish"), ("el", "Greek"),
    ("cs", "Czech"), ("ro", "Romanian"), ("hu", "Hungarian"), ("sw", "Swahili"),
]
LANG_CODES = {code for code, _ in LANGS}
LANG_NAMES = dict(LANGS)

def _split_text(text, limit=TR_CHUNK):
    """Break text into pieces of at most `limit` characters: by line, then sentence, then hard cut."""
    pieces = []
    for line in text.split("\n"):
        if not line.strip():
            pieces.append("\n")
            continue
        current = ""
        for sentence in re.split(r"(?<=[.!?。！？])\s+", line.strip()):
            while len(sentence) > limit:
                cut = sentence.rfind(" ", 0, limit)
                cut = cut if cut > 0 else limit
                if current:
                    pieces.append(current)
                    current = ""
                pieces.append(sentence[:cut])
                sentence = sentence[cut:].lstrip()
            if current and len(current) + 1 + len(sentence) > limit:
                pieces.append(current)
                current = sentence
            else:
                current = f"{current} {sentence}".strip()
        if current:
            pieces.append(current)
        pieces.append("\n")  # marks the end of a source line
    return pieces[:-1] if pieces else pieces

def _google_chunk(chunk, src, dst):
    r = requests.get("https://translate.googleapis.com/translate_a/single",
                     params={"client": "gtx", "sl": src, "tl": dst, "dt": "t", "q": chunk},
                     headers={"User-Agent": BROWSER_UA}, timeout=8)
    if r.status_code != 200:
        raise ValueError(f"google status {r.status_code}")
    data = r.json()
    text = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
    if not text:
        raise ValueError("empty google reply")
    detected = data[2] if len(data) > 2 and isinstance(data[2], str) else None
    return text, detected

def _mymemory_chunk(chunk, src, dst):
    params = {"q": chunk, "langpair": f"{'Autodetect' if src == 'auto' else src}|{dst}"}
    if MYMEMORY_EMAIL:
        params["de"] = MYMEMORY_EMAIL
    r = requests.get("https://api.mymemory.translated.net/get", params=params,
                     headers={"User-Agent": BOT_UA}, timeout=8)
    data = r.json()
    text = ((data.get("responseData") or {}).get("translatedText")) or ""
    if "MYMEMORY WARNING" in text.upper() or str(data.get("responseStatus")) != "200" or not text:
        raise ValueError("mymemory refused")
    return html.unescape(text), (data.get("responseData") or {}).get("detectedLanguage")

_ms_token = {"v": "", "ts": 0.0}
MS_CODES = {"zh-CN": "zh-Hans", "zh-TW": "zh-Hant", "no": "nb"}

def _microsoft_chunk(chunk, src, dst):
    """Microsoft Edge's free translator: a separate provider from Google."""
    if not _ms_token["v"] or time.time() - _ms_token["ts"] > 480:
        r = requests.get("https://edge.microsoft.com/translate/auth",
                         headers={"User-Agent": BROWSER_UA}, timeout=5)
        if r.status_code != 200 or not r.text.strip():
            raise ValueError(f"auth {r.status_code}")
        _ms_token["v"], _ms_token["ts"] = r.text.strip(), time.time()
    params = {"api-version": "3.0", "to": MS_CODES.get(dst, dst)}
    if src != "auto":
        params["from"] = MS_CODES.get(src, src)
    r = requests.post("https://api-edge.cognitive.microsofttranslator.com/translate", params=params,
                      json=[{"Text": chunk}], timeout=8,
                      headers={"Authorization": "Bearer " + _ms_token["v"], "User-Agent": BROWSER_UA})
    if r.status_code != 200:
        _ms_token["ts"] = 0.0  # get a fresh token next time
        raise ValueError(f"status {r.status_code}")
    item = r.json()[0]
    text = item["translations"][0]["text"]
    if not text:
        raise ValueError("empty")
    return text, (item.get("detectedLanguage") or {}).get("language")

def _lingva_chunk(chunk, src, dst):
    for host in ("lingva.ml", "lingva.lunar.icu"):
        try:
            r = requests.get(f"https://{host}/api/v1/{src}/{dst}/{quote(chunk, safe='')}",
                             headers={"User-Agent": BROWSER_UA}, timeout=6)
            text = r.json().get("translation") if r.status_code == 200 else None
            if text:
                return text, None
        except Exception:
            pass
    raise ValueError("unavailable")

def _why(error):
    return str(error)[:60] if isinstance(error, ValueError) else type(error).__name__

def _translate_chunk(chunk, src, dst):
    """Returns (translated, detected_language_or_None). Raises RuntimeError naming each engine's failure."""
    reasons = []
    try:
        return _google_chunk(chunk, src, dst)
    except Exception as error:
        reasons.append("google: " + _why(error))
    try:
        return _microsoft_chunk(chunk, src, dst)
    except Exception as error:
        reasons.append("microsoft: " + _why(error))
    pieces = [p for p in _split_text(chunk, MM_CHUNK) if p.strip()]
    try:
        parts = [_mymemory_chunk(p, src, dst) for p in pieces]
        return " ".join(t for t, _ in parts), next((d for _, d in parts if d), None)
    except Exception as error:
        reasons.append("mymemory: " + _why(error))
    try:
        parts = [_lingva_chunk(p, src, dst) for p in pieces]
        return " ".join(t for t, _ in parts), None
    except Exception as error:
        reasons.append("lingva: " + _why(error))
    raise RuntimeError("Translation failed on the server (" + "; ".join(reasons) + ").")

def translate_text(text, src, dst):
    pieces = _split_text(text)
    jobs = [p for p in pieces if p not in ("", "\n")]
    if len(jobs) > 8:
        raise RuntimeError("That text is too long. Translate a shorter passage.")
    with ThreadPoolExecutor(max_workers=max(1, len(jobs))) as pool:
        done = list(pool.map(lambda p: _translate_chunk(p, src, dst), jobs))
    results = iter(done)
    out, detected, last_was_text = [], None, False
    for p in pieces:
        if p == "\n":
            out.append("\n")
            last_was_text = False
        elif p == "":
            continue
        else:
            t, d = next(results)
            detected = detected or d
            out.append((" " if last_was_text else "") + t)
            last_was_text = True
    return "".join(out).strip(), detected

_tr_cache = {}

@app.post("/api/translate")
def api_translate():
    body = request.get_json(silent=True) or {}
    text = str(body.get("text") or "").strip()
    src, dst = str(body.get("from") or "auto"), str(body.get("to") or "")
    if not text:
        return {"error": "Enter some text to translate."}, 400
    if len(text) > TR_MAX_CHARS:
        return {"error": f"Please keep it under {TR_MAX_CHARS} characters."}, 400
    if dst not in LANG_CODES or (src != "auto" and src not in LANG_CODES):
        return {"error": "Choose a supported language."}, 400
    if src == dst:
        return {"translation": text, "detected": None}
    key = (text, src, dst)
    if key in _tr_cache:  # repeat requests never touch an engine or the rate limit
        return _tr_cache[key]
    if rate_limited(limit=30, window=60, bucket="translate"):
        return {"error": "Too many translations. Wait a minute and try again."}, 429
    try:
        translation, detected = translate_text(text, src, dst)
    except RuntimeError as error:
        return {"error": str(error)}, 502
    code = (detected or "").split("-")[0].lower()
    name = next((n for c, n in LANGS if c.lower() == (detected or "").lower() or c.lower() == code), None)
    result = {"translation": translation, "detected": name or (detected or None)}
    if len(_tr_cache) > 500:
        _tr_cache.clear()
    _tr_cache[key] = result
    return result

@app.get("/")
def home():
    return render_template_string(PAGE, style=STYLE, query="", results=[], headlines=top_headlines(),
                                  hubs=hub_links(), langs=LANGS)

@app.get("/translate")
def translate_page():
    return render_template_string(TRANSLATE_PAGE, langs=LANGS, style=STYLE)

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
    local = search_index(query) if (query and SHOW_INDEX) else []
    return render_template_string(
        PAGE, style=STYLE, query=query, results=local, local_count=len(local), first_n=LOCAL_FIRST,
        web_pending=bool(query), hubs=hub_links(query), langs=LANGS,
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
