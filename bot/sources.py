"""Colectarea știrilor din RSS, gruparea aceleiași știri din surse diferite
și extragerea textului complet al articolului."""
import calendar
import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import feedparser
import requests

from . import config

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

STOP = set("""a an the and or of to in on at for with from by is are was were be been as it its
this that after before over into new says said will can could would how why what who
f1 motogp wrc wec grand prix gp race racing formula""".split())


def display_source(a):
    """Numele publicației pentru „Source:”: la Google News e după ultimul „ - ” din titlu."""
    if a.source.startswith("Google News"):
        return a.title.rsplit(" - ", 1)[1].strip() if " - " in a.title else ""
    return a.source.split(" ")[0]


@dataclass
class Article:
    title: str
    summary: str
    link: str
    source: str
    series: str
    published: float

    @property
    def tokens(self):
        words = re.findall(r"[a-z0-9']+", self.title.lower())
        return {w for w in words if w not in STOP and len(w) > 2}


@dataclass
class Story:
    """Aceeași știre, eventual raportată de mai multe surse."""
    articles: list = field(default_factory=list)

    @property
    def main(self):
        return self.articles[0]

    @property
    def n_sources(self):
        return len({a.source.split()[0] for a in self.articles})

    @property
    def newest(self):
        return max(a.published for a in self.articles)

    def score(self):
        age_h = (time.time() - self.newest) / 3600
        official = any(a.source.startswith("Official") or a.source == "Formula1.com" for a in self.articles)
        return self.n_sources * 3 + max(0, 6 - age_h) + (2 if official else 0)


def clean_text(text):
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"(?i)(keep reading|read more|click here|continue reading|the post .* appeared first on).*$", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_title(title, source):
    t = clean_text(title)
    if source.startswith("Google News"):
        t = re.sub(r"\s+-\s+[^-]+$", "", t)  # Google News pune " - Sursa" la final
    return t


def _fetch_bsky(name, handle, series):
    """Postările unui cont oficial de Bluesky (API public, fără cont)."""
    try:
        r = requests.get("https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed", headers=UA, timeout=15,
                         params={"actor": handle, "limit": 25, "filter": "posts_no_replies"})
        r.raise_for_status()
        feed = r.json().get("feed", [])
    except Exception as e:
        print(f"  [!] {name}: {e}")
        return []
    out, now = [], time.time()
    for it in feed:
        if it.get("reason"):                       # repostări: nu sunt ale lor
            continue
        post = it.get("post", {})
        rec = post.get("record", {})
        text = clean_text(rec.get("text", ""))
        if len(text) < 40:
            continue
        try:
            published = calendar.timegm(time.strptime(rec.get("createdAt", "")[:19], "%Y-%m-%dT%H:%M:%S"))
        except Exception:
            published = now
        if now - published > config.MAX_ARTICLE_AGE_HOURS * 3600:
            continue
        ext = (post.get("embed") or {}).get("external") or {}
        rkey = post.get("uri", "").rsplit("/", 1)[-1]
        link = ext.get("uri") or f"https://bsky.app/profile/{handle}/post/{rkey}"
        title = re.split(r"(?<=[.!?])\s", text)[0][:140]
        out.append(Article(title=title, summary=(text + " " + clean_text(ext.get("description", "")))[:1200],
                           link=link, source=name, series=series, published=published))
    print(f"  [ok] {name}: {len(out)} postări recente")
    return out


HTML_SEEN = config.ROOT / "data" / "html_seen.json"
import threading  # noqa: E402
_HTML_LOCK = threading.Lock()


def _fetch_html(name, spec, series):
    """Pagina de știri a unei echipe: linkurile noi (nevăzute la rulările trecute) devin articole.
    spec = "URL|fragment-de-link". Data: din link (/2026/11/28/) sau momentul în care le-am văzut prima dată."""
    import json
    from urllib.parse import urljoin
    url, pat = spec.split("|", 1)
    try:
        r = requests.get(url, headers={**UA, "Accept-Language": "en-GB,en;q=0.9"}, timeout=20)
        r.raise_for_status()
    except Exception as e:
        print(f"  [!] {name}: {e}")
        return []
    links = {}
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', r.text, re.S | re.I):
        href = urljoin(r.url, html.unescape(m.group(1)))
        text = clean_text(m.group(2)).lstrip("-> ").strip()
        if pat in href and len(text) > 15 and href not in links:
            links[href] = text
    _HTML_LOCK.acquire()
    try:
        seen = json.loads(HTML_SEEN.read_text()) if HTML_SEEN.exists() else {}
    except Exception:
        seen = {}
    now = time.time()
    first_run = name not in seen
    known = seen.setdefault(name, {})
    out = []
    for href, text in links.items():
        m = re.search(r"/(20\d\d)/(\d\d)/(\d\d)/", href)
        if m:
            published = calendar.timegm((int(m.group(1)), int(m.group(2)), int(m.group(3)), 12, 0, 0))
        elif href in known:
            published = known[href]
        else:
            published = now
        if href not in known:
            known[href] = published
            if first_run and not m:
                continue                           # prima citire: doar memorăm ce există deja
        if now - published > config.MAX_ARTICLE_AGE_HOURS * 3600:
            continue
        # la motogp.com textul linkului = titlu + rezumat lipite; titlul e până la prima frază scurtă
        title = text[:140]
        out.append(Article(title=title, summary=text[:1200], link=href, source=name, series=series,
                           published=published))
    if len(known) > 300:
        for k in sorted(known, key=known.get)[:len(known) - 300]:
            known.pop(k)
    try:
        HTML_SEEN.write_text(json.dumps(seen, indent=0))
    except Exception:
        pass
    finally:
        _HTML_LOCK.release()
    print(f"  [ok] {name}: {len(links)} linkuri, {len(out)} noi/recente")
    return out


def _fetch_feed(item):
    name, (url, series) = item
    if url.startswith("html:"):
        return _fetch_html(name, url[5:], series)
    if url.startswith("bsky:"):
        return _fetch_bsky(name, url[5:], series)
    feed = None
    for attempt in range(3):                     # Google News răspunde uneori 429/503: mai încercăm
        try:
            r = requests.get(url, headers=UA, timeout=15)
            if r.status_code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(3 + 4 * attempt)
                continue
            r.raise_for_status()
            feed = feedparser.parse(r.content)
            break
        except Exception as e:
            if attempt == 2:
                print(f"  [!] {name}: {e}")
                return []
            time.sleep(2)
    if feed is None:
        return []
    out, now = [], time.time()
    for e in feed.entries[:25]:
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = calendar.timegm(ts) if ts else now
        if now - published > config.MAX_ARTICLE_AGE_HOURS * 3600:
            continue
        link = e.get("link")
        if not link:
            continue
        out.append(Article(
            title=_clean_title(e.get("title", ""), name),
            summary=clean_text(e.get("summary", ""))[:1200],
            link=link, source=name, series=series, published=published,
        ))
    print(f"  [ok] {name}: {len(out)} articole recente")
    return out


def fetch_all():
    items = list(config.FEEDS.items())
    gn = [i for i in items if "news.google.com" in i[1][0]]
    rest = [i for i in items if "news.google.com" not in i[1][0]]
    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(_fetch_feed, rest))
    with ThreadPoolExecutor(max_workers=2) as ex:      # Google News: puține cereri deodată (altfel 429/503)
        results += list(ex.map(_fetch_feed, gn))
    return [a for lst in results for a in lst if a.title]


def check_feeds():
    """Diagnostic: pentru fiecare sursă -> (nume, status, total articole, articole recente, cel mai nou titlu)."""
    def one(item):
        name, (url, _series) = item
        if url.startswith("html:"):
            arts = _fetch_html(name, url[5:], _series)
            return name, "OK", len(arts), len(arts), arts[0].title[:60] if arts else ""
        if url.startswith("bsky:"):
            arts = _fetch_bsky(name, url[5:], _series)
            return name, "OK", len(arts), len(arts), arts[0].title[:60] if arts else ""
        try:
            r = requests.get(url, headers=UA, timeout=15)
            if r.status_code != 200:
                return name, f"HTTP {r.status_code}", 0, 0, ""
            feed = feedparser.parse(r.content)
            now, recent = time.time(), 0
            for e in feed.entries:
                ts = e.get("published_parsed") or e.get("updated_parsed")
                if ts and now - calendar.timegm(ts) < 24 * 3600:
                    recent += 1
            title = clean_text(feed.entries[0].get("title", ""))[:60] if feed.entries else ""
            return name, "OK" if feed.entries else "GOL", len(feed.entries), recent, title
        except Exception as e:
            return name, f"EROARE {type(e).__name__}", 0, 0, ""
    with ThreadPoolExecutor(max_workers=8) as ex:
        return list(ex.map(one, config.FEEDS.items()))


def cluster(articles, threshold=0.34):
    """Grupează articolele care vorbesc despre același subiect (similaritate de titlu)."""
    stories = []
    for a in sorted(articles, key=lambda x: -x.published):
        best, best_sim = None, 0
        for s in stories:
            for b in s.articles:
                ta, tb = a.tokens, b.tokens
                if not ta or not tb:
                    continue
                sim = len(ta & tb) / len(ta | tb)
                if sim > best_sim:
                    best, best_sim = s, sim
        if best and best_sim >= threshold:
            best.articles.append(a)
        else:
            stories.append(Story([a]))
    return sorted(stories, key=lambda s: -s.score())


def resolve_url(url):
    """Linkurile Google News nu duc direct la articol: aflăm adresa reală (pachetul googlenewsdecoder, MIT)."""
    if "news.google.com" not in url:
        return url
    try:
        from googlenewsdecoder import gnewsdecoder
        res = gnewsdecoder(url, interval=None)
        if res.get("success") and res.get("decoded_url"):
            return res["decoded_url"]
    except Exception as e:
        print(f"  [GN] nu pot decoda linkul: {e}")
    return url


def fetch_article(url, max_chars=6000):
    """(text, data publicării 'YYYY-MM-DD' sau None, adresa reală) pentru un articol."""
    real = resolve_url(url)
    try:
        import trafilatura
        r = requests.get(real, headers=UA, timeout=15, allow_redirects=True)
        if r.status_code != 200 or "news.google.com" in r.url:
            return "", None, real
        text = trafilatura.extract(r.text, include_comments=False, include_tables=False) or ""
        date = None
        try:
            from htmldate import find_date
            date = find_date(r.text, original_date=True, outputformat="%Y-%m-%d", url=r.url)
        except Exception:
            pass
        return text[:max_chars], date, r.url
    except Exception:
        return "", None, real


def fetch_article_text(url, max_chars=6000):
    return fetch_article(url, max_chars)[0]
