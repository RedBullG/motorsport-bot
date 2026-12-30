"""Candidați foto (licență liberă) pentru reelul de final de an: miniaturi + meta, ca să alegem manual."""
import json
import re
import time
from pathlib import Path

import requests

UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
API = "https://commons.wikimedia.org/w/api.php"
FREE = re.compile(r"^(CC0|CC BY(-SA)? [0-9.]+|Public domain|PD|CC BY [0-9.]+)", re.I)
GROUPS = {
    "ferrari": ["Formel 1 Ferrari 2024 Stepro", "Ferrari Formula One 2025 car", "Scuderia Ferrari SF-24 Grand Prix", "Ferrari SF-25"],
    "mercedes": ["Formel 1 Mercedes 2024 Stepro", "Mercedes-AMG W15 Grand Prix", "Mercedes W16 Formula One", "Mercedes F1 2025 car"],
    "redbull": ["Formel 1 Red Bull 2024 Stepro", "Red Bull RB20 Grand Prix", "Red Bull RB21", "Oracle Red Bull Racing car 2024"],
    "f1start": ["Formel 1 Start Großer Preis 2024", "Formula One race start 2024", "Formula 1 grid start lights"],
}
out = Path("assets/longform/candidates_ye2")
out.mkdir(parents=True, exist_ok=True)
meta = {}


def titles(q):
    if q.startswith("Category:"):
        r = requests.get(API, headers=UA, timeout=30, params={"action": "query", "format": "json", "list": "categorymembers",
                         "cmtitle": q, "cmtype": "file", "cmlimit": 40}).json()
        return [m["title"] for m in r.get("query", {}).get("categorymembers", [])]
    r = requests.get(API, headers=UA, timeout=30, params={"action": "query", "format": "json", "list": "search",
                     "srsearch": q + " filetype:bitmap", "srnamespace": 6, "srlimit": 25}).json()
    return [m["title"] for m in r.get("query", {}).get("search", [])]


for g, qs in GROUPS.items():
    n = 0
    seen = set()
    for q in qs:
        try:
            ts = [t for t in titles(q) if t not in seen][:30]
        except Exception as e:
            print("ERR", q, e)
            continue
        for i in range(0, len(ts), 20):
            chunk = ts[i:i + 20]
            r = requests.get(API, headers=UA, timeout=30, params={"action": "query", "format": "json",
                             "titles": "|".join(chunk), "prop": "imageinfo",
                             "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 480}).json()
            for p in r.get("query", {}).get("pages", {}).values():
                info = (p.get("imageinfo") or [{}])[0]
                em = info.get("extmetadata") or {}
                lic = re.sub("<[^>]+>", "", (em.get("LicenseShortName") or {}).get("value", ""))
                if not FREE.match(lic) or info.get("mime") != "image/jpeg" or info.get("width", 0) < 1400:
                    continue
                if info.get("width", 0) < info.get("height", 1):
                    continue
                if n >= 24 or p["title"] in seen:
                    continue
                seen.add(p["title"])
                key = f"{g}_{n:02d}"
                try:
                    img = requests.get(info["thumburl"], headers=UA, timeout=30)
                    (out / f"{key}.jpg").write_bytes(img.content)
                except Exception:
                    continue
                meta[key + ".jpg"] = {"title": p["title"], "license": lic, "query": q,
                                      "artist": re.sub("<[^>]+>", "", (em.get("Artist") or {}).get("value", ""))[:80]}
                n += 1
                time.sleep(0.2)
    print(g, n)
json.dump(meta, open(out / "meta.json", "w"), indent=1)
