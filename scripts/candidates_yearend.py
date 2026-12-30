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
    "f1start": ["Category:2025 Formula One races", "Formula One race start 2025", "Formula 1 start grid 2024"],
    "nascar": ["Category:NASCAR Cup Series cars", "NASCAR Next Gen car 2024", "NASCAR burnout"],
    "ferrari": ["Category:Ferrari SF-25", "Category:Ferrari SF-24", "Ferrari SF-24 Formula One"],
    "wrc": ["Category:Toyota GR Yaris Rally1", "Toyota GR Yaris Rally1 Hybrid", "Rally Italia Sardegna"],
    "mercedes": ["Category:Mercedes-AMG F1 W16", "Category:Mercedes-AMG F1 W15", "Mercedes W15 Formula One"],
    "ducati": ["Category:Ducati Desmosedici GP24", "Category:Ducati Desmosedici GP25", "Ducati MotoGP 2024"],
    "redbull": ["Category:Red Bull RB21", "Category:Red Bull RB20", "Red Bull RB20 Formula One"],
    "abudhabi": ["Category:Yas Marina Circuit", "Yas Marina Circuit night", "Abu Dhabi Grand Prix"],
}
out = Path("assets/longform/candidates_ye")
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
                if not FREE.match(lic) or info.get("mime") != "image/jpeg" or info.get("width", 0) < 1600:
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
