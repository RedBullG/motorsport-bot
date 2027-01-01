"""Testează site-urile echipelor: ce linkuri de știri se văd în HTML (fără JavaScript) și ce sitemap-uri există."""
import re
import sys
from urllib.parse import urljoin, urlparse

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36", "Accept-Language": "en-GB,en;q=0.9"}
SITES = {
    "Ferrari": "https://www.ferrari.com/en-EN/formula1",
    "Mercedes": "https://www.mercedesamgf1.com/",
    "Alpine": "https://www.alpinef1.com/coming-soon",
    "Audi": "https://audi.com/en/formula-1r-17158",
    "Ducati": "https://www.ducati.com/ww/en/racing/motogp/home",
    "Honda MotoGP": "https://honda.racing/motogp",
    "Honda F1": "https://honda.racing/f1/",
    "McLaren": "https://www.mclaren.com/racing/",
    "Aston Martin": "https://www.astonmartinf1.com/en-GB",
    "KTM (motogp.com)": "https://www.motogp.com/en/teams/motogp/red-bull-ktm-factory-racing/0b6cc118-a286-4343-9020-fb53c6f77c1a?tab=news",
    "Aprilia": "https://www.aprilia.com/ro_RO/aprilia-racing/moto-gp/",
    "Trackhouse": "https://www.trackhouse.com/superfile-trackhouse-motogp",
}
WORDS = re.compile(r"/(news|article|articles|stories|story|latest|press|media|blog|post)/", re.I)

for name, url in SITES.items():
    print(f"\n===== {name}: {url}")
    try:
        r = requests.get(url, headers=UA, timeout=20)
        print(f"HTTP {r.status_code}, {len(r.text)} bytes, final {r.url}")
        links = {}
        for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', r.text, re.S | re.I):
            href = urljoin(r.url, m.group(1))
            text = re.sub(r"<[^>]+>", " ", m.group(2))
            text = re.sub(r"\s+", " ", text).strip()
            if urlparse(href).netloc.endswith(urlparse(r.url).netloc.split(".", 1)[-1]) and WORDS.search(href) \
                    and len(text) > 15:
                links[href] = text[:100]
        print(f"linkuri de știri în HTML: {len(links)}")
        for h, t in list(links.items())[:6]:
            print("   ", t, "->", h)
        nxt = "__NEXT_DATA__" in r.text
        print("Next.js data:", nxt, "| json-ld:", r.text.count("application/ld+json"))
    except Exception as e:
        print("EROARE", e)
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    for sm in ("/sitemap.xml", "/news-sitemap.xml", "/sitemap_index.xml", "/feed/", "/rss", "/robots.txt"):
        try:
            s = requests.get(base + sm, headers=UA, timeout=15)
            if s.status_code == 200 and len(s.text) > 200:
                extra = ""
                if sm == "/robots.txt":
                    extra = " | " + ", ".join(re.findall(r"(?im)^sitemap:\s*(\S+)", s.text))[:300]
                print(f"  {sm}: OK {len(s.text)} bytes{extra}")
        except Exception:
            pass
