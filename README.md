# Comet

A small, monochrome search engine that searches many of the web's biggest
information hubs at once, plus a built-in translator.

Comet has no database and needs no API keys or accounts. Every search asks its
sources live, merges the answers and credits each result to where it came from.

## Features

- **One search box, 40+ sources.** Results from every source are interleaved,
  so no single site fills the page.
- **Comet Translate** (`/translate`). 40 languages, auto-detect, swap and copy.
  It tries Google and MyMemory from your browser first, then falls back to the
  server, which tries Google, Microsoft, MyMemory and Lingva in turn.
- **Top headlines** on the home page.
- **Works on phones.** The layout adapts down to very small screens.
- **Polite by design.** Web results are cached for 30 minutes, requests are
  rate-limited per visitor, and every source fails quietly so one outage never
  breaks a search.

## What it searches

| Group | Sources |
| --- | --- |
| Reference | Wikipedia, Wiktionary, Wikibooks, Wikivoyage, Wikiquote, Wikisource, Wikiversity, Wikinews, Wikidata, Fandom, Britannica |
| Science and research | NASA (images and Technical Reports), arXiv, OpenAlex, Crossref, Europe PMC |
| Books and archives | Open Library, Project Gutenberg, Internet Archive, Library of Congress |
| Culture and data | Art Institute of Chicago, Smithsonian, Data.gov |
| Developers | GitHub, Stack Overflow, Hacker News, MDN, npm |
| News and independent web | GDELT, Marginalia |
| Social and video | Reddit, YouTube, Quora, Instagram, Facebook, X, TikTok, Pinterest, LinkedIn, Twitch, Medium, Discord servers (via Disboard) |

Most sources use their own free public APIs. Reddit is read from its public
search and may be blocked on some hosts. The sites with no public search API
(Quora, Instagram, Facebook, X, TikTok, Pinterest, LinkedIn, Twitch, Medium,
Britannica, Disboard, YouTube and Smithsonian) are found by reading DuckDuckGo's
plain-HTML results for pages on those sites. That route is unofficial: if
DuckDuckGo blocks a server, those sites are skipped for that search and
everything else carries on.

## Run it locally

```
py -m pip install -r requirements.txt
py app.py
```

Then open http://127.0.0.1:5000. On macOS or Linux, use `python3` instead of `py`.

## Deploy on Render

1. Put this folder in a GitHub repository.
2. In Render, choose **New +** then **Blueprint** and select the repository.
3. Accept the `comet-search` web service, pick an always-on instance and deploy.

See `DEPLOYMENT.md` for details. No disk or database is needed.

## Optional environment variables

| Variable | What it does |
| --- | --- |
| `MYMEMORY_EMAIL` | Raises the translator's MyMemory backup limit |
| `MARGINALIA_KEY` | Your own Marginalia key (defaults to the public one) |
| `OPENALEX_MAILTO` | Your email, for OpenAlex's faster "polite" pool |
| `PORT` | Port to listen on (set by Render) |

## Files

| File | Purpose |
| --- | --- |
| `app.py` | The whole app: pages, sources, translator |
| `start.sh` | Starts gunicorn |
| `Dockerfile` | Container build for Render |
| `render.yaml` | Render Blueprint |
| `requirements.txt` | Python packages |
| `crawl.py` | Optional crawler for a personal local index (off by default, see `SHOW_INDEX` in `app.py`) |

## Good to know

- **Unofficial endpoints.** The translator's Google and Microsoft engines and the
  DuckDuckGo-based site search are not official APIs. They may change or be
  throttled without notice.
- **Content belongs to its sources.** Comet shows short snippets and links back.
  Many sources require credit, and Comet shows each result's source and licence
  under the results. Marginalia content is licensed CC BY-NC-SA, so keep Comet
  non-commercial if you leave it enabled.
- **Machine translation can be wrong.**

## License

MIT. See `LICENSE`.
