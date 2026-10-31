import argparse
import re
import sqlite3
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

DB = Path(__file__).with_name("comet.db")
USER_AGENT = "CometResearchBot/0.1 (+local educational search project)"
DELAY_SECONDS = 1.5          # pause each worker takes after every request
MAX_BYTES = 1_500_000
MAX_PAGES_LIMIT = 1000
MAX_WORKERS_LIMIT = 10

_local = threading.local()


def get_session():
    """One requests.Session per worker thread (sessions are not guaranteed thread-safe)."""
    session = getattr(_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT})
        _local.session = session
    return session


def clean_url(url):
    url, _ = urldefrag(url)
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.username or parsed.password:
        return None
    return url


def site_key(hostname):
    """Normalize a hostname so example.com and www.example.com count as one site."""
    hostname = (hostname or "").lower()
    return hostname[4:] if hostname.startswith("www.") else hostname


def open_database():
    conn = sqlite3.connect(DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS pages (
        url TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        content TEXT NOT NULL
    )""")
    conn.commit()
    return conn


def read_robots(session, origin):
    parser = RobotFileParser()
    parser.set_url(urljoin(origin, "/robots.txt"))
    try:
        response = session.get(parser.url, timeout=10)
        if response.status_code == 200:
            parser.parse(response.text.splitlines())
        elif response.status_code in (401, 403):
            parser.parse(["User-agent: *", "Disallow: /"])
        else:
            parser.parse(["User-agent: *", "Disallow:"])
    except requests.RequestException:
        parser.parse(["User-agent: *", "Disallow: /"])
    return parser


def fetch_page(url, hostname):
    """Runs in a worker thread. Downloads and parses one page.

    Returns a dict with title, content and links, or None if the page
    should be skipped. Never touches the database or shared state.
    """
    session = get_session()
    try:
        response = session.get(url, timeout=15, stream=True, allow_redirects=True)
        try:
            # A redirect may have sent us to another site; skip it if so.
            if site_key(urlparse(response.url).hostname) != hostname:
                print("Skipped (redirected to another site):", url, "->", response.url)
                return None
            content_type = response.headers.get("Content-Type", "").lower()
            if response.status_code != 200:
                print(f"Skipped (HTTP {response.status_code}):", url)
                return None
            if "text/html" not in content_type:
                print("Skipped (not HTML):", url)
                return None
            chunks, size = [], 0
            for chunk in response.iter_content(16384):
                size += len(chunk)
                if size > MAX_BYTES:
                    break
                chunks.append(chunk)
        finally:
            response.close()

        soup = BeautifulSoup(b"".join(chunks), "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()
        title_tag = soup.find("title")
        title = title_tag.get_text(" ", strip=True) if title_tag else url
        content = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()

        links = []
        for link in soup.find_all("a", href=True):
            target = clean_url(urljoin(url, link["href"]))
            if target and site_key(urlparse(target).hostname) == hostname:
                links.append(target)

        return {"title": title, "content": content, "links": links}
    except requests.RequestException as error:
        print("Could not fetch", url, "-", error)
        return None
    finally:
        time.sleep(DELAY_SECONDS)


def crawl(seed, max_pages, max_depth, workers):
    seed = clean_url(seed)
    if not seed:
        raise SystemExit("Enter a valid http:// or https:// URL.")
    parsed_seed = urlparse(seed)
    hostname = site_key(parsed_seed.hostname)
    origin = f"{parsed_seed.scheme}://{parsed_seed.netloc}"

    with requests.Session() as robots_session:
        robots_session.headers.update({"User-Agent": USER_AGENT})
        robots = read_robots(robots_session, origin)

    conn = open_database()  # only the main thread writes to the database
    queue = deque([(seed, 0)])
    seen = set()
    indexed = 0
    pending = {}  # future -> (url, depth)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        while (queue or pending) and indexed < max_pages:
            # Fill every free worker slot, without scheduling more pages than we still need.
            while queue and len(pending) < workers and indexed + len(pending) < max_pages:
                url, depth = queue.popleft()
                url = clean_url(url)
                if not url or url in seen:
                    continue
                seen.add(url)
                if site_key(urlparse(url).hostname) != hostname:
                    continue
                if not robots.can_fetch(USER_AGENT, url):
                    print("Blocked by robots.txt:", url)
                    continue
                pending[pool.submit(fetch_page, url, hostname)] = (url, depth)

            if not pending:
                break

            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                url, depth = pending.pop(future)
                try:
                    result = future.result()
                except Exception as error:
                    print("Error processing", url, "-", error)
                    continue
                if not result:
                    continue

                if result["content"] and indexed < max_pages:
                    conn.execute(
                        "INSERT OR REPLACE INTO pages(url,title,content) VALUES(?,?,?)",
                        (url, result["title"][:300], result["content"][:100000]),
                    )
                    conn.commit()
                    indexed += 1
                    print(f"[{indexed}/{max_pages}] {result['title'][:90]}")

                if depth < max_depth:
                    for target in result["links"]:
                        if target not in seen:
                            queue.append((target, depth + 1))

    conn.close()
    print(f"Finished. Indexed {indexed} page(s).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add one website to Comet's local index.")
    parser.add_argument("url", help="Starting website URL")
    parser.add_argument("--max-pages", type=int, default=25)
    parser.add_argument("--max-depth", type=int, default=1)
    parser.add_argument("--workers", type=int, default=MAX_WORKERS_LIMIT,
                        help="Number of concurrent crawlers (1-10, default 10)")
    args = parser.parse_args()
    if not 1 <= args.max_pages <= MAX_PAGES_LIMIT:
        raise SystemExit(f"--max-pages must be between 1 and {MAX_PAGES_LIMIT}.")
    if not 0 <= args.max_depth <= 3:
        raise SystemExit("--max-depth must be between 0 and 3.")
    if not 1 <= args.workers <= MAX_WORKERS_LIMIT:
        raise SystemExit(f"--workers must be between 1 and {MAX_WORKERS_LIMIT}.")
    crawl(args.url, args.max_pages, args.max_depth, args.workers)
