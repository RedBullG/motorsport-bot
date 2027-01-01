"""Candidați foto (Wikimedia Commons, licențe libere) pentru reelul de început de an 2027."""
import json, time
from pathlib import Path
import requests

UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
CATS = {
    "lemans": ["Category:2025 24 Hours of Le Mans", "Category:2024 24 Hours of Le Mans"],
    "buriram": ["Category:Chang International Circuit", "Category:2025 Thailand motorcycle Grand Prix"],
    "bahrain": ["Category:Bahrain International Circuit", "Category:2024 Bahrain Grand Prix"],
    "motogp": ["Category:2025 MotoGP season"],
}
OK = ("CC BY", "CC0", "Public domain", "PD")
out = Path("assets/longform/candidates_ny"); out.mkdir(parents=True, exist_ok=True)
meta = {}
for tag, cats in CATS.items():
    n = 0
    for cat in cats:
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
            "action": "query", "format": "json", "generator": "categorymembers", "gcmtitle": cat, "gcmtype": "file",
            "gcmlimit": 60, "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 640}).json()
        for p in (r.get("query", {}).get("pages", {}) or {}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {})
            lic = em.get("LicenseShortName", {}).get("value", "")
            if not lic.startswith(OK) or ii.get("width", 0) < 1600 or ii.get("width", 0) < ii.get("height", 1):
                continue
            t = p["title"].lower()
            if any(w in t for w in ("portrait", "podium", "driver", "interview", "logo", "map", ".svg", ".png")):
                continue
            if n >= 14:
                break
            img = requests.get(ii["thumburl"], headers=UA, timeout=60)
            time.sleep(0.5)
            if img.status_code != 200:
                continue
            name = f"{tag}_{n:02d}.jpg"
            (out / name).write_bytes(img.content)
            import re
            meta[name] = {"title": p["title"], "license": lic,
                          "author": re.sub("<[^>]+>", "", em.get("Artist", {}).get("value", ""))[:80].strip()}
            n += 1
        time.sleep(1)
    print(tag, n)
json.dump(meta, open(out / "meta.json", "w"), indent=1, ensure_ascii=False)
